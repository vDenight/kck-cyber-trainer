"""Logika interakcji tłumacza głosowego PL <-> EN.

Moduł nie zna bibliotek audio ani sieciowych - dostaje adaptery (patrz services.py),
dzięki czemu można go testować na atrapach (test_lab3.py).

Stany: WYBÓR JĘZYKA -> SŁUCHANIE -> ROZPOZNAWANIE -> TŁUMACZENIE -> ODCZYT
       -> (powrót do SŁUCHANIA); BŁĄD wraca do SŁUCHANIA (poza błędem mikrofonu);
       komenda "bywaj" / błąd mikrofonu / Ctrl+C -> KONIEC.
"""
import logging
import time
from enum import Enum, auto
from kck_cyber_trainer.commands import normalize, parse_command
from kck_cyber_trainer.errors import (ListenTimeout, UnknownSpeech, MicrophoneError,
                    RecognitionError, TranslationError, SpeechError)

log = logging.getLogger(__name__)


class State(Enum):
    LANGUAGE_SELECT = auto()
    LISTENING = auto()
    RECOGNIZING = auto()
    TRANSLATING = auto()
    SPEAKING = auto()
    ERROR = auto()
    END = auto()


OTHER = {"pl": "en", "en": "pl"}

INSTRUCTION = ("Wybierz język wejściowy. Powiedz „polski”, aby tłumaczyć z polskiego "
               "na angielski, albo „angielski”, aby tłumaczyć z angielskiego na polski. "
               "Powiedz „bywaj”, aby zakończyć.")

CONFIRM_TEXT = {"pl": "Kierunek tłumaczenia: PL → EN",
                "en": "Kierunek tłumaczenia: EN → PL"}
CONFIRM_SPOKEN = {"pl": "Tłumaczę z polskiego na angielski.",
                  "en": "Translating from English to Polish."}
GOODBYE = {"pl": "Bywaj!", "en": "Goodbye!"}

MSG_TIMEOUT = "Nie usłyszałem wypowiedzi. Spróbuj jeszcze raz."
MSG_UNCLEAR = "Nie zrozumiałem wypowiedzi. Powtórz, proszę."
MSG_RECOGNITION = ("Rozpoznawanie mowy nie powiodło się (usługa lub sieć). "
                   "Sprawdź połączenie i powtórz wypowiedź.")
MSG_TRANSLATION = ("Tłumaczenie nie powiodło się (usługa lub sieć). "
                   "Sprawdź połączenie i powtórz zdanie.")
MSG_SPEECH = ("Nie mogę odczytać wyniku (błąd syntezy lub brak głosu). "
              "Tłumaczenie jest widoczne na ekranie.")
MSG_MICROPHONE = ("Mikrofon jest niedostępny. Sprawdź podłączenie, wybór urządzenia "
                  "i uprawnienia aplikacji. Kończę pracę.")
MSG_CHOOSE_FIRST = "Najpierw wybierz język: powiedz „polski” lub „angielski”."


class App:
    def __init__(self, listener, recognizer, translator, speaker, ui):
        self.listener = listener
        self.recognizer = recognizer
        self.translator = translator
        self.speaker = speaker
        self.ui = ui
        self.direction = None       # język WEJŚCIOWY: None / "pl" / "en"
        self.last_timings = {}      # ostatnie pomiary czasu (do raportu)

    # ------------------------------------------------------------------ główna pętla
    def run(self):
        try:
            self._set_state(State.LANGUAGE_SELECT)
            self.ui.info(INSTRUCTION)
            self._say(INSTRUCTION, "pl")
            while self._step():
                pass
        except KeyboardInterrupt:
            self.ui.info("Przerwano z klawiatury (Ctrl+C).")
        finally:
            self._set_state(State.END)
            try:
                self.listener.close()
            except Exception:                       # zwolnienie zasobów nie może się wywrócić
                log.exception("Błąd przy zamykaniu mikrofonu")

    def _step(self) -> bool:
        """Jeden obieg pętli. Zwraca False, gdy aplikacja ma się zakończyć."""
        self._set_state(State.LANGUAGE_SELECT if self.direction is None
                        else State.LISTENING)
        rec_lang = self.direction or "pl"

        # 1. słuchanie
        try:
            audio = self.listener.listen()
        except ListenTimeout:
            self._error("listening", MSG_TIMEOUT)
            return True
        except MicrophoneError as e:
            log.error("Mikrofon: %s", e)
            self._error("microphone", MSG_MICROPHONE)
            return False
        t_heard = time.perf_counter()

        # 2. rozpoznawanie
        self._set_state(State.RECOGNIZING)
        try:
            text = self.recognizer.recognize(audio, rec_lang)
        except UnknownSpeech:
            self._error("unclear", MSG_UNCLEAR)
            return True
        except RecognitionError as e:
            log.error("Rozpoznawanie: %s", e)
            self._error("recognition", MSG_RECOGNITION)
            return True
        t_recognized = time.perf_counter()

        text = text.strip()
        if not normalize(text):                     # pusty tekst nigdy nie idzie do tłumaczenia
            self._error("unclear", MSG_UNCLEAR)
            return True
        self.ui.info(f"Rozpoznano: {text}")

        # 3. komenda ma pierwszeństwo przed tłumaczeniem
        command = parse_command(text)
        if command == "quit":
            self._goodbye()
            return False
        if command in ("pl", "en"):
            self._set_direction(command)
            return True
        if self.direction is None:
            self.ui.info(MSG_CHOOSE_FIRST)
            return True

        # 4. zwykły tekst -> tłumaczenie i odczyt
        self._translate_and_speak(text, t_heard, t_recognized)
        return True

    # ------------------------------------------------------------------ elementy
    def _set_direction(self, direction):
        self.direction = direction
        self.ui.info(CONFIRM_TEXT[direction])
        self._say(CONFIRM_SPOKEN[direction], direction)

    def _goodbye(self):
        lang = self.direction or "pl"
        self.ui.info(GOODBYE[lang])
        self._say(GOODBYE[lang], lang)

    def _translate_and_speak(self, text, t_heard, t_recognized):
        src = self.direction
        dst = OTHER[src]
        self._set_state(State.TRANSLATING)
        try:
            result = self.translator.translate(text, src, dst)
        except TranslationError as e:
            log.error("Tłumaczenie: %s", e)
            self._error("translation", MSG_TRANSLATION)
            return
        if not result or not result.strip():
            log.error("Tłumaczenie: pusty wynik dla %r", text)
            self._error("translation", MSG_TRANSLATION)
            return
        t_translated = time.perf_counter()

        self.ui.result(text, result, src)
        self.last_timings = {
            "rozpoznanie_s": t_recognized - t_heard,
            "tlumaczenie_s": t_translated - t_recognized,
        }
        log.info("Czasy: rozpoznanie %.2f s, tłumaczenie %.2f s (słowa: %d)",
                 self.last_timings["rozpoznanie_s"],
                 self.last_timings["tlumaczenie_s"], len(text.split()))
        self._say(result, dst)

    def _say(self, text, lang) -> bool:
        """Odczyt blokujący - słuchanie wznawiamy dopiero po jego zakończeniu."""
        self._set_state(State.SPEAKING)
        try:
            self.speaker.speak(text, lang)
            return True
        except SpeechError as e:
            log.error("Synteza (%s): %s", lang, e)
            self._error("speech", MSG_SPEECH)
            return False

    def _set_state(self, state):
        self.ui.state(state, self.direction)

    def _error(self, stage, message):
        self._set_state(State.ERROR)
        self.ui.error(stage, message)

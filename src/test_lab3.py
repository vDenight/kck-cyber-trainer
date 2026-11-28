"""
KCK Lab 3 - testy automatyczne T1..T11 (z atrapami mikrofonu, tłumacza i syntezy).

Uruchomienie:   python -m pip install pytest
                pytest -v test_lab3.py

Oczekiwana struktura projektu (kontrakt, który musi spełnić Twój kod):

  errors.py    - wyjątki: ListenTimeout, UnknownSpeech, MicrophoneError,
                 RecognitionError, TranslationError, SpeechError
  commands.py  - normalize(text) -> str
                 parse_command(text) -> "pl" | "en" | "quit" | None
  app.py       - enum State: LANGUAGE_SELECT, LISTENING, RECOGNIZING,
                 TRANSLATING, SPEAKING, ERROR, END
                 class App(listener, recognizer, translator, speaker, ui)
                   .direction -> None | "pl" | "en"   (język WEJŚCIOWY)
                   .run()  - pętla główna; kończy się po komendzie "quit",
                             błędzie mikrofonu lub KeyboardInterrupt;
                             zawsze woła listener.close()

Adaptery (w wersji produkcyjnej opakowują SpeechRecognition / translate / pyttsx3):
  listener.listen()                  -> audio | ListenTimeout | MicrophoneError
  listener.close()
  recognizer.recognize(audio, lang)  -> str  | UnknownSpeech | RecognitionError
  translator.translate(text, src, dst) -> str | TranslationError
  speaker.speak(text, lang)          -> None | SpeechError   (BLOKUJĄCE)
  ui.state(state, direction)
  ui.info(text)                      (potwierdzenie kierunku zawiera "PL" i "EN")
  ui.result(src_text, translation, direction)
  ui.error(stage, text)              stage: "microphone" | "recognition"
                                            | "translation" | "speech" | "listening"
                                     (cisza/timeout -> "listening", niezrozumiała mowa -> "unclear")
"""
import time
from types import SimpleNamespace

import pytest

from errors import (ListenTimeout, UnknownSpeech, MicrophoneError,
                    RecognitionError, TranslationError, SpeechError)
from commands import normalize, parse_command
from app import App, State


# --------------------------------------------------------------------------
# Skrypt wejścia: elementy "nagrań" podawanych aplikacji
# --------------------------------------------------------------------------
def say(text):
    return ("say", text)

TIMEOUT = ("timeout",)
UNKNOWN = ("unknown",)
REC_ERROR = ("rec_error",)
MIC_ERROR = ("mic_error",)


# --------------------------------------------------------------------------
# Atrapy
# --------------------------------------------------------------------------
class FakeListener:
    def __init__(self, script, events):
        self.script = list(script)
        self.events = events
        self.exhausted = False   # True = pętla działała aż do końca skryptu
        self.closed = False
        self.listen_calls = 0
        self.violations = 0      # słuchanie w trakcie mówienia
        self.speaker = None

    def listen(self):
        self.listen_calls += 1
        self.events.append("listen")
        if self.speaker is not None and self.speaker.speaking:
            self.violations += 1
        if not self.script:
            self.exhausted = True
            raise KeyboardInterrupt      # symulacja Ctrl+C po zakończeniu skryptu
        item = self.script.pop(0)
        if item == TIMEOUT:
            raise ListenTimeout()
        if item == MIC_ERROR:
            raise MicrophoneError("brak mikrofonu")
        return item

    def close(self):
        self.closed = True


class FakeRecognizer:
    def __init__(self):
        self.langs = []

    def recognize(self, audio, lang):
        self.langs.append(lang)
        if audio == UNKNOWN:
            raise UnknownSpeech()
        if audio == REC_ERROR:
            raise RecognitionError("usługa niedostępna")
        return audio[1]


class FakeTranslator:
    def __init__(self, fail_times=0):
        self.calls = []
        self.fail_times = fail_times

    def translate(self, text, src, dst):
        self.calls.append((text, src, dst))
        if self.fail_times > 0:
            self.fail_times -= 1
            raise TranslationError("brak sieci")
        return f"<{dst}>{text}"


class FakeSpeaker:
    def __init__(self, events, fail_langs=()):
        self.events = events
        self.calls = []                  # (tekst, język)
        self.fail_langs = set(fail_langs)
        self.speaking = False

    def speak(self, text, lang):
        self.events.append("speak_start")
        self.speaking = True
        time.sleep(0.02)                 # symulacja czasu odczytu
        self.speaking = False
        self.events.append("speak_end")
        if lang in self.fail_langs:
            raise SpeechError(f"brak głosu {lang}")
        self.calls.append((text, lang))


class FakeUI:
    def __init__(self):
        self.states, self.infos, self.results, self.errors = [], [], [], []

    def state(self, state, direction):
        self.states.append((state, direction))

    def info(self, text):
        self.infos.append(text)

    def result(self, src, dst, direction):
        self.results.append((src, dst, direction))

    def error(self, stage, text):
        self.errors.append((stage, text))


def run_app(script, translator=None, speaker_fail=()):
    events = []
    listener = FakeListener(script, events)
    recognizer = FakeRecognizer()
    translator = translator or FakeTranslator()
    speaker = FakeSpeaker(events, speaker_fail)
    listener.speaker = speaker
    ui = FakeUI()
    app = App(listener, recognizer, translator, speaker, ui)
    app.run()
    return SimpleNamespace(app=app, listener=listener, recognizer=recognizer,
                           translator=translator, speaker=speaker, ui=ui,
                           events=events)


def stages(ctx):
    return [s for s, _ in ctx.ui.errors]


# --------------------------------------------------------------------------
# Testy jednostkowe: normalizacja i komendy
# --------------------------------------------------------------------------
def test_normalize():
    assert normalize("  Good   Bye?! ") == "good bye"
    assert normalize("Polski.") == "polski"
    assert normalize("") == ""


@pytest.mark.parametrize("text, expected", [
    ("polski", "pl"), ("Polski.", "pl"), ("  POLISH  ", "pl"), ("polish!", "pl"),
    ("angielski", "en"), ("English", "en"),
    ("bywaj", "quit"), ("goodbye", "quit"), ("Good bye", "quit"),
    ("good   bye?", "quit"),
    ("Język polski jest ciekawy", None),
    ("I said good bye to my friend", None),
    ("polski angielski", None),
    ("", None),
])
def test_parse_command(text, expected):
    assert parse_command(text) == expected


# --------------------------------------------------------------------------
# T1 - uruchomienie i wybór "polski"
# --------------------------------------------------------------------------
def test_T1_start_and_choose_polish():
    c = run_app([say("polski")])
    assert c.ui.states[0][0] == State.LANGUAGE_SELECT
    assert c.speaker.calls[0][1] == "pl"             # instrukcja odczytana po polsku
    assert c.app.direction == "pl"
    assert any("PL" in t and "EN" in t for t in c.ui.infos)   # potwierdzenie PL -> EN
    assert len(c.speaker.calls) >= 2                  # instrukcja + potwierdzenie głosem
    assert State.LISTENING in [s for s, _ in c.ui.states]
    assert c.recognizer.langs[0] == "pl"


def test_T1_text_before_language_choice_is_not_translated():
    c = run_app([say("Dzień dobry"), say("polski")])
    assert c.translator.calls == []
    assert c.app.direction == "pl"


# --------------------------------------------------------------------------
# T2 - dwie wypowiedzi po polsku
# --------------------------------------------------------------------------
def test_T2_two_polish_sentences():
    s1, s2 = "Dzisiaj jest ładna pogoda", "Poproszę szklankę wody"
    c = run_app([say("polski"), say(s1), say(s2)])
    assert c.translator.calls == [(s1, "pl", "en"), (s2, "pl", "en")]
    assert [(r[0], r[1]) for r in c.ui.results] == [(s1, f"<en>{s1}"), (s2, f"<en>{s2}")]
    spoken_en = [x for x in c.speaker.calls if x[1] == "en"]
    assert spoken_en == [(f"<en>{s1}", "en"), (f"<en>{s2}", "en")]
    assert c.listener.exhausted                        # wrócił do słuchania po odczycie
    assert State.RECOGNIZING in [s for s, _ in c.ui.states]
    assert State.TRANSLATING in [s for s, _ in c.ui.states]
    assert State.SPEAKING in [s for s, _ in c.ui.states]


# --------------------------------------------------------------------------
# T3 - komenda "angielski" i zdanie po angielsku
# --------------------------------------------------------------------------
def test_T3_switch_to_english():
    s = "I would like a glass of water"
    c = run_app([say("polski"), say("angielski"), say(s)])
    assert c.app.direction == "en"
    assert c.translator.calls == [(s, "en", "pl")]
    assert c.speaker.calls[-1] == (f"<pl>{s}", "pl")
    assert "polski" not in [x[0] for x in c.translator.calls]   # komenda nie jest tłumaczona


# --------------------------------------------------------------------------
# T4 - w trybie angielskim "polish", potem zdanie po polsku
# --------------------------------------------------------------------------
def test_T4_back_to_polish():
    s = "Dzień dobry wszystkim"
    c = run_app([say("polski"), say("angielski"), say("polish"), say(s)])
    assert c.app.direction == "pl"
    assert c.translator.calls == [(s, "pl", "en")]
    assert c.speaker.calls[-1][1] == "en"


# --------------------------------------------------------------------------
# T5 - zdanie zawierające komendę pozostaje tekstem do tłumaczenia
# --------------------------------------------------------------------------
@pytest.mark.parametrize("script, text, src, dst", [
    ([say("polski"), say("Język polski jest ciekawy")],
     "Język polski jest ciekawy", "pl", "en"),
    ([say("polski"), say("angielski"), say("I said good bye to my friend")],
     "I said good bye to my friend", "en", "pl"),
])
def test_T5_sentence_with_command_word(script, text, src, dst):
    c = run_app(script)
    assert c.translator.calls == [(text, src, dst)]
    assert c.listener.exhausted            # program NIE zakończył się komendą
    assert c.app.direction == src          # kierunek niezmieniony


# --------------------------------------------------------------------------
# T6 - cisza / przekroczenie czasu
# --------------------------------------------------------------------------
def test_T6_silence_timeout_keeps_language_and_retries():
    c = run_app([say("polski"), TIMEOUT, say("Dzień dobry")])
    assert "listening" in stages(c)
    assert c.app.direction == "pl"
    assert c.translator.calls == [("Dzień dobry", "pl", "en")]   # kolejna próba działa
    assert len(c.ui.errors) == 1                                  # bez zalewu komunikatów


# --------------------------------------------------------------------------
# T7 - niezrozumiała mowa (część automatyczna; hałas oceń ręcznie)
# --------------------------------------------------------------------------
def test_T7_unknown_speech_asks_to_repeat():
    c = run_app([say("polski"), UNKNOWN, say("Dzień dobry")])
    assert "unclear" in stages(c)
    assert c.translator.calls == [("Dzień dobry", "pl", "en")]


@pytest.mark.parametrize("empty", ["", "   ", "..."])
def test_T7_empty_text_is_not_translated(empty):
    c = run_app([say("polski"), say(empty)])
    assert c.translator.calls == []


# --------------------------------------------------------------------------
# T8 - awaria rozpoznawania oraz osobna awaria tłumaczenia
# --------------------------------------------------------------------------
def test_T8_recognition_service_failure_then_recovery():
    c = run_app([say("polski"), REC_ERROR, say("Dzień dobry")])
    assert stages(c) == ["recognition"]
    assert c.translator.calls == [("Dzień dobry", "pl", "en")]


def test_T8_translation_failure_then_recovery():
    c = run_app([say("polski"), say("Pierwsze zdanie"), say("Drugie zdanie")],
                translator=FakeTranslator(fail_times=1))
    assert stages(c) == ["translation"]
    assert len(c.translator.calls) == 2
    assert [r[0] for r in c.ui.results] == ["Drugie zdanie"]       # sukces dopiero za 2. razem
    # komunikat błędu nie może zostać odczytany jako tłumaczenie
    assert all(not t.startswith("<en>Pierwsze") for t, _ in c.speaker.calls)


# --------------------------------------------------------------------------
# T9 - brak mikrofonu oraz awaria syntezy
# --------------------------------------------------------------------------
def test_T9_microphone_unavailable_controlled_exit():
    c = run_app([MIC_ERROR])
    assert stages(c) == ["microphone"]
    assert c.listener.listen_calls == 1          # brak pętli w nieskończoność
    assert c.listener.closed
    assert c.ui.states[-1][0] == State.END


def test_T9_speech_failure_keeps_text_on_screen():
    s = "Dzień dobry"
    c = run_app([say("polski"), say(s)], speaker_fail={"en"})
    assert c.ui.results == [(s, f"<en>{s}", "pl")]   # wynik na ekranie mimo błędu
    assert "speech" in stages(c)
    assert c.listener.exhausted                      # aplikacja działa dalej


# --------------------------------------------------------------------------
# T10 - mikrofon nie słucha podczas odczytu (część automatyczna)
# --------------------------------------------------------------------------
def test_T10_no_listening_while_speaking():
    c = run_app([say("polski"), say("Dzień dobry"), say("Do widzenia")])
    assert c.listener.violations == 0
    # po każdym zakończonym odczycie najpierw speak_end, dopiero potem listen
    ev = c.events
    for i, e in enumerate(ev):
        if e == "speak_start":
            assert ev[i + 1] == "speak_end"


# --------------------------------------------------------------------------
# T11 - pożegnanie i zakończenie
# --------------------------------------------------------------------------
@pytest.mark.parametrize("script, lang", [
    ([say("polski"), say("bywaj")], "pl"),
    ([say("polski"), say("angielski"), say("good bye")], "en"),
    ([say("polski"), say("angielski"), say("goodbye")], "en"),
    ([say("polski"), say("angielski"), say("Goodbye!")], "en"),
])
def test_T11_goodbye(script, lang):
    c = run_app(script)
    assert not c.listener.exhausted             # zakończone komendą, nie Ctrl+C
    assert c.listener.closed                    # zwolnione zasoby
    assert c.ui.states[-1][0] == State.END
    assert c.speaker.calls[-1][1] == lang       # pożegnanie w języku trybu
    assert c.translator.calls == []


def test_ctrl_c_closes_resources():
    c = run_app([say("polski")])
    assert c.listener.closed
    assert c.ui.states[-1][0] == State.END

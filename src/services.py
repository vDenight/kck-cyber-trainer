"""Adaptery bibliotek zewnętrznych.

Każdy adapter zamienia wyjątki biblioteki na własne wyjątki z errors.py,
a szczegóły techniczne zapisuje w logu.
"""
import html
import logging
import threading

import pyttsx3
import speech_recognition as sr
from translate import Translator

from errors import (ListenTimeout, UnknownSpeech, MicrophoneError,
                    RecognitionError, TranslationError, SpeechError)

log = logging.getLogger(__name__)

SR_LANG = {"pl": "pl-PL", "en": "en-US"}


def call_with_timeout(func, timeout):
    """Wywołuje func() z limitem czasu.

    Biblioteka `translate` nie udostępnia parametru timeout, więc wywołanie idzie do
    wątku-demona. Po przekroczeniu limitu wątek może jeszcze chwilę działać w tle,
    ale aplikacja nie zawiesza się i może przyjąć kolejną wypowiedź.
    """
    box = {}

    def worker():
        try:
            box["value"] = func()
        except Exception as e:                      # przekazujemy do wątku głównego
            box["error"] = e

    thread = threading.Thread(target=worker, daemon=True)
    thread.start()
    thread.join(timeout)
    if thread.is_alive():
        raise TimeoutError(f"przekroczono limit {timeout} s")
    if "error" in box:
        raise box["error"]
    return box["value"]


# --------------------------------------------------------------------------- mikrofon
class MicListener:
    """Nagrywa jedną wypowiedź. Strumień audio jest otwarty tylko na czas słuchania,
    więc mikrofon nie nagrywa podczas komunikatów i odczytu tłumaczenia."""

    def __init__(self, recognizer, timeout=5, phrase_time_limit=8,
                 calibration_s=1.0, device_index=None,
                 on_calibrating=None, on_ready=None):
        self.recognizer = recognizer
        self.timeout = timeout
        self.phrase_time_limit = phrase_time_limit
        self.calibration_s = calibration_s
        self.device_index = device_index
        self.on_calibrating = on_calibrating or (lambda: None)
        self.on_ready = on_ready or (lambda: None)
        self._needs_calibration = True              # kalibracja: start i po ciszy

    def listen(self):
        try:
            with sr.Microphone(device_index=self.device_index) as source:
                if self._needs_calibration:
                    self.on_calibrating()
                    self.recognizer.adjust_for_ambient_noise(
                        source, duration=self.calibration_s)
                    self._needs_calibration = False
                self.on_ready()                     # od tej chwili można mówić
                return self.recognizer.listen(
                    source, timeout=self.timeout,
                    phrase_time_limit=self.phrase_time_limit)
        except sr.WaitTimeoutError:
            self._needs_calibration = True          # po ciszy tło mogło się zmienić
            raise ListenTimeout() from None
        except (OSError, AttributeError, ValueError) as e:
            # OSError - brak urządzenia/uprawnień, AttributeError - brak PyAudio
            raise MicrophoneError(f"{type(e).__name__}: {e}") from e

    def close(self):
        # Strumień jest zamykany po każdym słuchaniu (instrukcja `with`),
        # więc nie ma nic otwartego do zwolnienia.
        log.info("Mikrofon: brak otwartych strumieni")


# --------------------------------------------------------------------------- rozpoznawanie
class GoogleRecognizer:
    """recognize_google - wariant do prób i testów (audio trafia do usługi sieciowej)."""

    def __init__(self, recognizer):
        self.recognizer = recognizer

    def recognize(self, audio, lang):
        try:
            return self.recognizer.recognize_google(audio, language=SR_LANG[lang])
        except sr.UnknownValueError:
            raise UnknownSpeech() from None
        except (sr.RequestError, OSError) as e:     # OSError obejmuje TimeoutError
            raise RecognitionError(f"{type(e).__name__}: {e}") from e


# --------------------------------------------------------------------------- tłumaczenie
class MyMemoryTranslator:
    """Biblioteka `translate` z domyślnym dostawcą MyMemory (limit dzienny, sieć)."""

    def __init__(self, timeout=10):
        self.timeout = timeout

    def translate(self, text, src, dst):
        try:
            translator = Translator(from_lang=src, to_lang=dst)
            result = call_with_timeout(lambda: translator.translate(text), self.timeout)
        except Exception as e:
            raise TranslationError(f"{type(e).__name__}: {e}") from e
        # MyMemory przy limicie zwraca komunikat błędu JAKO tłumaczenie - nie odczytujemy go.
        if not result or "MYMEMORY WARNING" in result.upper() \
                or "QUERY LENGTH LIMIT" in result.upper():
            raise TranslationError(f"usługa zwróciła błąd: {result!r}")
        return html.unescape(result)


# --------------------------------------------------------------------------- synteza mowy
_VOICE_MARKERS = {
    "pl": ("pl-pl", "pl_pl", "polish", "polski", "paulina", "adam", "\\pl", "/pl"),
    "en": ("en-us", "en_us", "en-gb", "en_gb", "english", "zira", "david", "hazel",
           "\\en", "/en"),
}


def _voice_description(voice):
    langs = []
    for item in getattr(voice, "languages", None) or []:
        if isinstance(item, bytes):
            item = item.decode("utf-8", errors="ignore")
        langs.append(str(item))
    return f"{voice.id} {voice.name} {' '.join(langs)}".lower()


class Pyttsx3Speaker:
    """Lokalna synteza mowy. Silnik tworzymy przy każdym odczycie - omija to znane
    problemy `runAndWait()` przy wielokrotnym użyciu tego samego silnika."""

    def __init__(self, rate=150, voice_ids=None):
        self.rate = rate
        self.voice_ids = voice_ids or {}            # np. {"pl": "<id>", "en": "<id>"}

    def _find_voice(self, engine, lang):
        if self.voice_ids.get(lang):
            return self.voice_ids[lang]
        for voice in engine.getProperty("voices"):
            description = _voice_description(voice)
            if any(marker in description for marker in _VOICE_MARKERS[lang]):
                return voice.id
        raise SpeechError(f"brak zainstalowanego głosu dla języka '{lang}'")

    def speak(self, text, lang):
        try:
            engine = pyttsx3.init()
        except Exception as e:
            raise SpeechError(f"nie można uruchomić silnika mowy: {e}") from e
        try:
            engine.setProperty("voice", self._find_voice(engine, lang))
            engine.setProperty("rate", self.rate)
            engine.say(text)
            engine.runAndWait()
        except SpeechError:
            raise
        except Exception as e:
            raise SpeechError(f"{type(e).__name__}: {e}") from e
        finally:
            try:
                engine.stop()
            except Exception:
                pass


def list_voices():
    """Pomocniczo: wypisuje głosy systemu (identyfikatory zapisz w raporcie)."""
    engine = pyttsx3.init()
    for voice in engine.getProperty("voices"):
        print(f"id={voice.id}\n   nazwa={voice.name}\n   języki={voice.languages}")

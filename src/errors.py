"""Własne wyjątki aplikacji - niezależne od użytych bibliotek.

Adaptery (services.py) zamieniają błędy SpeechRecognition, translate i pyttsx3
na poniższe wyjątki, dzięki czemu logika (app.py) nie zna szczegółów bibliotek.
"""


class AppError(Exception):
    """Bazowy wyjątek aplikacji."""


class ListenTimeout(AppError):
    """Nie wykryto początku wypowiedzi w zadanym czasie."""


class UnknownSpeech(AppError):
    """Nagranie istnieje, ale nie udało się go rozpoznać."""


class MicrophoneError(AppError):
    """Mikrofon niedostępny (brak urządzenia, brak uprawnień, brak PyAudio)."""


class RecognitionError(AppError):
    """Awaria usługi rozpoznawania mowy (brak sieci, limit, błąd usługi)."""


class TranslationError(AppError):
    """Awaria usługi tłumaczenia (brak sieci, limit, błąd usługi)."""


class SpeechError(AppError):
    """Błąd syntezy mowy lub brak głosu dla danego języka."""

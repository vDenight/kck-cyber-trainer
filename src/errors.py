


class AppError(Exception):
 """Bazowy blad"""

class ListenTimeout(AppError):
    """Nie wykryto początku wypowiedzi w zadanym czasie."""


class UnknownSpeech(AppError):
    """Nagranie istnieje, ale nie udało się go rozpoznać."""


class MicrophoneError(AppError):
    """Mikrofon niedostępny"""


class RecognitionError(AppError):
    """Awaria usługi rozpoznawania mowy (brak sieci, limit, błąd usługi)."""


class TranslationError(AppError):
    """Awaria usługi tłumaczenia (brak sieci, limit, błąd usługi)."""


class SpeechError(AppError):
    """Błąd syntezy mowy lub brak głosu dla danego języka."""

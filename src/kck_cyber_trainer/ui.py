"""Interfejs tekstowy (konsola): bieżący kierunek, stan, tekst źródłowy i tłumaczenie."""
from kck_cyber_trainer.app import State

STATE_TEXT = {
    State.LANGUAGE_SELECT: "WYBÓR JĘZYKA - słucham komendy",
    State.LISTENING: "SŁUCHANIE",
    State.RECOGNIZING: "Rozpoznaję mowę...",
    State.TRANSLATING: "Tłumaczę...",
    State.SPEAKING: "Czytam...",
    State.END: "KONIEC PRACY",
}

DIRECTION_TEXT = {"pl": "PL → EN", "en": "EN → PL", None: "nie wybrano"}

STAGE_TEXT = {
    "listening": "brak wypowiedzi",
    "unclear": "niezrozumiała mowa",
    "recognition": "rozpoznawanie mowy",
    "translation": "tłumaczenie",
    "speech": "synteza mowy",
    "microphone": "mikrofon",
}


class ConsoleUI:
    def __init__(self, beep=False):
        self.beep = beep

    # --- kontrakt używany przez App
    def state(self, state, direction):
        if state == State.ERROR:                    # błąd opisuje osobny komunikat
            return
        print(f"\n[{STATE_TEXT[state]}]  kierunek: {DIRECTION_TEXT[direction]}")

    def info(self, text):
        print(f"  {text}")

    def result(self, src_text, translation, direction):
        src, dst = ("PL", "EN") if direction == "pl" else ("EN", "PL")
        print(f"  Źródło ({src}):       {src_text}")
        print(f"  Tłumaczenie ({dst}):  {translation}")

    def error(self, stage, text):
        print(f"  [BŁĄD - {STAGE_TEXT.get(stage, stage)}] {text}")

    # --- wywoływane przez MicListener
    def calibrating(self):
        print("  Kalibracja tła - zachowaj ciszę przez chwilę...")

    def ready(self):
        if self.beep:
            print("\a", end="")
        print("  >>> Mów teraz")

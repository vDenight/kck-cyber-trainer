"""Tłumacz głosowy PL <-> EN - plik startowy.

Przykłady:
    python main.py
    python main.py --list-mics
    python main.py --list-voices
    python main.py --pause 1.2 --rate 180      (strojenie parametrów)
"""
import argparse
import logging
import sys

try:
    import speech_recognition as sr
    from kck_cyber_trainer.services import (MicListener, GoogleRecognizer, MyMemoryTranslator,
                          Pyttsx3Speaker, list_voices)
except ImportError as e:
    sys.exit(f"Brak wymaganej biblioteki: {e}\n"
             "Zainstaluj zależności: python -m pip install -r requirements.txt")

from kck_cyber_trainer.app import App
from kck_cyber_trainer.ui import ConsoleUI


def parse_args():
    p = argparse.ArgumentParser(description="Tłumacz głosowy PL <-> EN")
    p.add_argument("--timeout", type=float, default=5, help="czas oczekiwania na początek wypowiedzi [s]")
    p.add_argument("--phrase-limit", type=float, default=8, help="maksymalna długość wypowiedzi [s]")
    p.add_argument("--pause", type=float, default=0.8, help="cisza kończąca wypowiedź [s]")
    p.add_argument("--calibration", type=float, default=1.0, help="czas kalibracji tła [s]")
    p.add_argument("--rate", type=int, default=150, help="[słowa/min]")
    p.add_argument("--net-timeout", type=float, default=10, help="limit czasu usług sieciowych [s]")
    p.add_argument("--mic-index", type=int, default=None, help="numer urządzenia wejściowego")
    p.add_argument("--beep", action="store_true", help="sygnał dźwiękowy przy gotowości")
    p.add_argument("--list-mics", action="store_true", help="wypisz mikrofony i zakończ")
    p.add_argument("--list-voices", action="store_true", help="wypisz głosy syntezy i zakończ")
    return p.parse_args()


def main():
    args = parse_args()
    logging.basicConfig(filename="../app.log", level=logging.INFO, encoding="utf-8",
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    if args.list_mics:
        for i, name in enumerate(sr.Microphone.list_microphone_names()):
            print(f"{i}: {name}")
        return
    if args.list_voices:
        list_voices()
        return

    recognizer = sr.Recognizer()
    recognizer.pause_threshold = args.pause
    recognizer.operation_timeout = args.net_timeout   # limit czasu dla recognize_google

    ui = ConsoleUI(beep=args.beep)
    listener = MicListener(recognizer, timeout=args.timeout,
                           phrase_time_limit=args.phrase_limit,
                           calibration_s=args.calibration,
                           device_index=args.mic_index,
                           on_calibrating=ui.calibrating, on_ready=ui.ready)
    app = App(listener,
              GoogleRecognizer(recognizer),
              MyMemoryTranslator(timeout=args.net_timeout),
              Pyttsx3Speaker(rate=args.rate),
              ui)
    app.run()


if __name__ == "__main__":
    main()

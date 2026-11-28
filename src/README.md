# Tłumacz głosowy PL <-> EN (KCK, Laboratorium 3)

Aplikacja rozpoznaje wypowiedź, tłumaczy ją między polskim a angielskim i odczytuje wynik.
Wybrany język oznacza język **wejściowy**.

## Instalacja

```
python -m venv .venv
.venv\Scripts\activate          (Linux/macOS: source .venv/bin/activate)
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Linux/macOS mogą wymagać PortAudio oraz silnika mowy (np. `espeak`).

## Uruchomienie

```
python main.py                    # zwykłe uruchomienie
python main.py --list-mics        # numery mikrofonów (potem --mic-index N)
python main.py --list-voices      # identyfikatory głosów (zapisz w raporcie)
python main.py --pause 1.2 --rate 180 --timeout 5 --phrase-limit 8
```

Szczegóły techniczne i błędy trafiają do pliku `app.log`.

## Komendy głosowe (cała wypowiedź)

| Komenda | Działanie |
|---|---|
| „polski”, „polish” | kierunek PL -> EN |
| „angielski”, „english” | kierunek EN -> PL |
| „bywaj”, „goodbye”, „good bye” | pożegnanie i zakończenie |

Zdanie zawierające słowo komendy („Język polski jest ciekawy”) jest tłumaczone.
Awaryjne przerwanie: Ctrl+C.

## Pliki

- `main.py` - start, parametry, składanie komponentów
- `app.py` - logika interakcji i stany
- `commands.py` - normalizacja i komendy
- `services.py` - adaptery: SpeechRecognition, translate (MyMemory), pyttsx3
- `ui.py` - interfejs konsolowy
- `errors.py` - własne wyjątki
- `test_lab3.py` - testy automatyczne T1-T11 (`pytest -v`)

## Wymagania i usługi

- mikrofon, głośniki, Internet; zainstalowane głosy systemowe PL i EN,
- rozpoznawanie: `recognize_google` (usługa sieciowa, audio jest wysyłane),
- tłumaczenie: MyMemory (usługa sieciowa, limit dzienny),
- synteza: pyttsx3 (lokalnie).

## Znane ograniczenia

- `translate` nie ma parametru timeout - limit realizuje wątek w `services.py`.
- MyMemory przy przekroczeniu limitu zwraca komunikat jako tekst; aplikacja traktuje to jako błąd.
- Dobór głosu opiera się na nazwach/identyfikatorach głosów systemu; w razie potrzeby wpisz
  identyfikatory ręcznie w `Pyttsx3Speaker(voice_ids=...)`.
- Kolejne testy ręczne (hałas, głośniki, odłączony mikrofon) opisz w raporcie.

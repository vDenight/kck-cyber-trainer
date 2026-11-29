"""Komendy głosowe - oddzielone od tłumaczenia.

Komenda jest CAŁĄ wypowiedzią po normalizacji. Zdanie, które tylko zawiera słowo
komendy ("Język polski jest ciekawy"), nie jest komendą i trafia do tłumaczenia.
"""

_TRAILING_PUNCTUATION = ".,!?;:…"

# Wariant podstawowy: polskie komendy w trybie PL -> EN, angielskie w EN -> PL.
# Rozszerzenie: oba zestawy są rozpoznawane w każdym trybie.
COMMANDS = {
    "polski": "pl",
    "polish": "pl",
    "angielski": "en",
    "english": "en",
    "zakoncz": "quit",
    "bywaj": "quit",
    "goodbye": "quit",
    "good bye": "quit",
}


def normalize(text: str) -> str:
    """Zamiana na male litery bez duzych ilosci odstepow, """
    text = " ".join(text.lower().split())
    return text.rstrip(_TRAILING_PUNCTUATION + " ")


def parse_command(text: str):
    """Zwraca "pl", "en", "quit" albo None, gdy tekst nie jest komendą."""
    return COMMANDS.get(normalize(text))

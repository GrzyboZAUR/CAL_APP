"""Rejestr scraperów. Dodanie nowego CAL-a = dopisanie tu jednej linii."""

import sys
from pathlib import Path

# Dodaj katalog nadrzędny (CAL_APP) do sys.path, żeby scrapery mogły robić `from db import ...`
_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

SCRAPERS = [
    # (nazwa do logów, ścieżka modułu, nazwa funkcji)
    ("Jagodno",      "scrapers.jagodno",     "run"),
    ("CAL Widawa",   "scrapers.widawa", "run"),
    ("CAL Maślice",  "scrapers.maslice",     "run"),
    ("CAL Plac Grunwaldzki", "scrapers.grunwaldzki", "run"),
    ("CAL Kowale", "scrapers.kowale", "run"),
    ("CAL Zakrzów", "scrapers.zakrzow", "run"),
    ("CAL Strachocin-Swojczyce-Wojnów", "scrapers.strachocin", "run"),
    # ("CAL Brochów", "scrapers.brochow",    "run"),   ← tak dodasz nowy
]
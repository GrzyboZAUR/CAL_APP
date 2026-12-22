#!/usr/bin/env python3
"""Centrum dowodzenia: odpala wszystkie scrapery po kolei."""

import argparse
import importlib
import traceback
from datetime import date, timedelta

from skrypty.db import get_connection
from scrapers import SCRAPERS

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

def main():
    ap = argparse.ArgumentParser(description="Uruchom scrapery CAL-i")
    ap.add_argument("--tylko", help="uruchom tylko wybrany scraper (nazwa z rejestru)")
    ap.add_argument("--tydzien", help="konkretny tydzień w formacie YYYY-MM-DD (domyślnie bieżący)")
    args = ap.parse_args()

    # Zakres tygodnia
    if args.tydzien:
        ref = date.fromisoformat(args.tydzien)
    else:
        ref = date.today()
    tydzien_od = ref - timedelta(days=ref.weekday())
    tydzien_do = tydzien_od + timedelta(days=6)
    print(f"📅 Tydzień: {tydzien_od} – {tydzien_do}\n")

    # Wybór scraperów do uruchomienia – częściowe dopasowanie (nazwa lub moduł)
    if args.tylko:
        q = args.tylko.lower()
        do_uruchomienia = [
            s for s in SCRAPERS
            if q in s[0].lower() or q in s[1].lower()
        ]
    else:
        do_uruchomienia = SCRAPERS

    if not do_uruchomienia:
        print(f"❌ Brak scrapera '{args.tylko}'. Dostępne: {[s[0] for s in SCRAPERS]}")
        return

    wyniki = []
    conn = get_connection()
    try:
        for nazwa, mod_path, func_name in do_uruchomienia:
            print(f"=== {nazwa} ===")
            try:
                mod = importlib.import_module(mod_path)
                func = getattr(mod, func_name)
                nowe, akt = func(conn, tydzien_od, tydzien_do)
                wyniki.append((nazwa, nowe, akt, None))
                print(f"✅ {nazwa}: +{nowe} nowych, ~{akt} zaktualizowanych\n")
            except Exception as e:
                wyniki.append((nazwa, 0, 0, str(e)))
                print(f"❌ {nazwa}: {e}\n")
                traceback.print_exc()
    finally:
        conn.close()

    # Podsumowanie
    print("=" * 55)
    print("PODSUMOWANIE")
    print("=" * 55)
    total_nowe = sum(w[1] for w in wyniki)
    total_akt = sum(w[2] for w in wyniki)
    for nazwa, nowe, akt, err in wyniki:
        if err:
            print(f"  ❌ {nazwa:15s}  {err[:55]}")
        else:
            print(f"  ✅ {nazwa:15s}  +{nowe} nowych, ~{akt} zaktualizowanych")
    print("-" * 55)
    print(f"  RAZEM: {total_nowe} nowych, {total_akt} zaktualizowanych")

    if any(w[3] for w in wyniki):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
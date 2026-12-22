#!/usr/bin/env python3
"""Uzupełnia dane kontaktowe CALi w tabeli `cale` na podstawie dane/cale_info.json."""

import json
from pathlib import Path
import sys


_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))
from skrypty.db import get_connection

DANE = Path(__file__).parent.parent / "dane" / "cale_info.json"


def main():
    if not DANE.exists():
        raise SystemExit(f"Brak {DANE}")

    info = json.loads(DANE.read_text(encoding="utf-8"))

    conn = get_connection()
    try:
        with conn.cursor() as cur:
            for nazwa, d in info.items():
                cur.execute("""
                    INSERT INTO cale (nazwa, adres, email, telefon, www_url, facebook_url, opis)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    ON DUPLICATE KEY UPDATE
                        adres = COALESCE(VALUES(adres), adres),
                        email = COALESCE(VALUES(email), email),
                        telefon = COALESCE(VALUES(telefon), telefon),
                        www_url = COALESCE(VALUES(www_url), www_url),
                        facebook_url = COALESCE(VALUES(facebook_url), facebook_url),
                        opis = COALESCE(VALUES(opis), opis)
                """, (
                    nazwa,
                    d.get("adres"),
                    d.get("email"),
                    d.get("telefon"),
                    d.get("www_url"),
                    d.get("facebook_url"),
                    d.get("opis"),
                ))
        conn.commit()
        print(f"✅ Zaktualizowano {len(info)} CAL-i.")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
"""Połączenie z bazą MySQL (XAMPP) i zapis wydarzeń."""

import os
from datetime import datetime, timedelta

import mysql.connector
from mysql.connector import Error
from dotenv import load_dotenv

load_dotenv()

# ============================================================
# KONFIGURACJA – dopasuj do siebie lub przenieś do .env
# ============================================================
DB_CONFIG = {
    "host":     os.getenv("DB_HOST", "127.0.0.1"),
    "port":     int(os.getenv("DB_PORT", "3306")),
    "user":     os.getenv("DB_USER", "root"),
    "password": os.getenv("DB_PASSWORD", ""),
    "database": os.getenv("DB_NAME", "cal_app"),
    "charset":  "utf8mb4",
}


def get_connection():
    """Zwraca nowe połączenie do bazy."""
    try:
        conn = mysql.connector.connect(**DB_CONFIG)
        return conn
    except Error as e:
        raise SystemExit(f"❌ Nie mogę połączyć się z MySQL: {e}\n"
                         f"   Sprawdź, czy XAMPP MySQL działa i dane w DB_CONFIG są OK.")


def get_cal_id(conn, nazwa: str) -> int:
    """Zwraca id CALu po nazwie (i tworzy, jeśli nie ma)."""
    with conn.cursor() as cur:
        cur.execute("SELECT id FROM cale WHERE nazwa = %s", (nazwa,))
        row = cur.fetchone()
        if row:
            return row[0]
        cur.execute("INSERT INTO cale (nazwa) VALUES (%s)", (nazwa,))
        conn.commit()
        return cur.lastrowid

def zapisz_wydarzenia(conn, wydarzenia: list, tydzien_od=None, tydzien_do=None):
    """Wstawia lub aktualizuje wydarzenia. Zwraca (ile_nowych, ile_aktualizowanych)."""
    if not wydarzenia:
        return 0, 0

    sql = """
        INSERT INTO wydarzenia
            (cal_id, tytul, opis, kategoria, dzien_tygodnia,
             godzina_startu, godzina_konca, zrodlo_url, tydzien_od, tydzien_do, data_start)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE
            opis = VALUES(opis),
            kategoria = VALUES(kategoria),
            godzina_konca = VALUES(godzina_konca),
            zrodlo_url = VALUES(zrodlo_url),
            tydzien_od = VALUES(tydzien_od),
            tydzien_do = VALUES(tydzien_do),
            data_start = VALUES(data_start),
            data_scrapowania = CURRENT_TIMESTAMP
    """

    nowe, aktualizowane = 0, 0
    with conn.cursor() as cur:
        for w in wydarzenia:
            cal_id = get_cal_id(conn, w["cal"])
            cur.execute(sql, (
                cal_id,
                w["tytul"][:255],
                w.get("opis", ""),
                w.get("kategoria", "inne"),
                w.get("dzien_tygodnia"),
                w.get("godzina_startu"),
                w.get("godzina_konca"),
                w.get("zrodlo_url"),
                w.get("data_start"),
                tydzien_od,
                tydzien_do,
                w.get("data_start"),
            ))
            # rowcount: 1 = insert, 2 = update (MySQL)
            if cur.rowcount == 1:
                nowe += 1
            elif cur.rowcount == 2:
                aktualizowane += 1

    conn.commit()
    return nowe, aktualizowane


def pokaz_harmonogram(conn, nazwa_cal: str):
    """Wypisuje harmonogram wybranego CALu w konsoli."""
    dni_kolejnosc = {
        "poniedziałek": 1, "wtorek": 2, "środa": 3, "czwartek": 4,
        "piątek": 5, "sobota": 6, "niedziela": 7,
    }
    with conn.cursor(dictionary=True) as cur:
        cur.execute("""
            SELECT w.tytul, w.kategoria, w.dzien_tygodnia,
                   w.godzina_startu, w.godzina_konca
            FROM wydarzenia w
            JOIN cale c ON c.id = w.cal_id
            WHERE c.nazwa = %s
            ORDER BY FIELD(w.dzien_tygodnia,
                'poniedziałek','wtorek','środa','czwartek','piątek','sobota','niedziela'),
                w.godzina_startu
        """, (nazwa_cal,))
        rows = cur.fetchall()

    if not rows:
        print(f"Brak wydarzeń dla {nazwa_cal}.")
        return

    aktualny_dzien = None
    for r in rows:
        if r["dzien_tygodnia"] != aktualny_dzien:
            aktualny_dzien = r["dzien_tygodnia"]
            print(f"\n📅 {aktualny_dzien.upper()}")
        gs = str(r["godzina_startu"])[:5] if r["godzina_startu"] else "??:??"
        gk = str(r["godzina_konca"])[:5] if r["godzina_konca"] else "??:??"
        print(f"   {gs}–{gk}  {r['tytul']}  [{r['kategoria']}]")
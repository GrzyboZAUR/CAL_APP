import re
import html
import requests
from datetime import datetime, date, timedelta

from db import get_connection, zapisz_wydarzenia

BASE_URL = "https://wspolnyczas.org/wp-admin/admin-ajax.php"
API_ACTION = "wpamelia_api"
CALL_ENTITIES = "/entities"

PARAMS = {
    "action": API_ACTION,
    "call": CALL_ENTITIES,
    "types": "events,locations",
    "lite": "true",
}

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Referer": "https://wspolnyczas.org/wydarzenia/",
    "Origin": "https://wspolnyczas.org",
}

DNI_PL = {
    "monday": "poniedziałek", "tuesday": "wtorek", "wednesday": "środa",
    "thursday": "czwartek", "friday": "piątek", "saturday": "sobota", "sunday": "niedziela",
}


def czysc_html(tekst):
    """Usuwa tagi HTML i zamienia encje na normalne znaki."""
    if not tekst:
        return ""
    tekst = re.sub(r"<[^>]+>", " ", tekst)
    tekst = html.unescape(tekst)
    tekst = re.sub(r"[\u200b\u200e\u200f]", "", tekst)
    tekst = re.sub(r"\s+", " ", tekst).strip()
    return tekst


def pobierz_encje():
    """Pobiera encje (wydarzenia + lokalizacje) z API Amelia."""
    r = requests.get(BASE_URL, params=PARAMS, headers=HEADERS, timeout=30)
    r.raise_for_status()
    dane = r.json()
    if not dane.get("data"):
        raise ValueError(f"Brak danych w odpowiedzi: {dane}")
    return dane["data"]


def parsuj_wydarzenia(encje):
    """Z encji Amelia tworzy listę słowników gotowych do zapisu."""
    lokalizacje = {loc["id"]: loc["name"] for loc in encje.get("locations", [])}
    wydarzenia = []

    for ev in encje.get("events", []):
        for period in ev.get("periods", []):
            start_str = period.get("periodStart")
            end_str = period.get("periodEnd")
            if not start_str or not end_str:
                continue

            start = datetime.strptime(start_str, "%Y-%m-%d %H:%M:%S")
            end = datetime.strptime(end_str, "%Y-%m-%d %H:%M:%S")

            dzien_en = start.strftime("%A").lower()
            dzien_pl = DNI_PL.get(dzien_en, dzien_en)

            # Wszystko z tej strony traktujemy jako jeden CAL
            nazwa_cal = "CAL Widawa"

            wydarzenia.append({
                "cal": nazwa_cal,
                "tytul": czysc_html(ev.get("name", "Bez nazwy")),
                "opis": czysc_html(ev.get("description", "")),
                "kategoria": "inne",
                "dzien_tygodnia": dzien_pl,
                "godzina_startu": start.strftime("%H:%M"),
                "godzina_konca": end.strftime("%H:%M"),
                "zrodlo_url": "https://wspolnyczas.org/wydarzenia/",
            })

    return wydarzenia


if __name__ == "__main__":
    try:
        print("⏳ Pobieram dane z API Amelia...")
        encje = pobierz_encje()
        wydarzenia = parsuj_wydarzenia(encje)
        print(f"📥 Pobrano {len(wydarzenia)} wystąpień wydarzeń (z uwzględnieniem powtórzeń).")

        unikalne = {}
        for w in wydarzenia:
            klucz = (w["cal"], w["tytul"], w["dzien_tygodnia"], w["godzina_startu"], w["godzina_konca"])
            if klucz not in unikalne:
                unikalne[klucz] = w

        wydarzenia_unikalne = list(unikalne.values())
        print(f"🧹 Po usunięciu cotygodniowych powtórzeń zostało: {len(wydarzenia_unikalne)} unikalnych zajęć.\n")

        conn = get_connection()
        try:
            dzisiaj = date.today()
            poniedzialek = dzisiaj - timedelta(days=dzisiaj.weekday())
            niedziela = poniedzialek + timedelta(days=6)

            nowe, akt = zapisz_wydarzenia(conn, wydarzenia_unikalne, poniedzialek, niedziela)
            print(f"✅ Zapisano do bazy: {nowe} nowych, {akt} zaktualizowanych.")
        finally:
            conn.close()

        print("\nPrzykładowe zajęcia zapisane w bazie:")
        for w in wydarzenia_unikalne[:10]:
            print(f"[{w['dzien_tygodnia']:>12}] {w['godzina_startu']}–{w['godzina_konca']} | {w['tytul'][:40]} ({w['cal']})")

    except Exception as e:
        print(f"❌ Błąd: {e}")
"""Scraper: CAL Widawa (Fundacja Wspólny Czas) – API Amelia."""

import html
import re
from datetime import datetime

import requests

from skrypty.db import zapisz_wydarzenia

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
    "thursday": "czwartek", "friday": "piątek", "saturday": "sobota",
    "sunday": "niedziela",
}


def czysc_html(tekst: str) -> str:
    """Usuwa tagi HTML i zamienia encje na znaki."""
    if not tekst:
        return ""
    tekst = re.sub(r"<[^>]+>", " ", tekst)
    tekst = html.unescape(tekst)
    tekst = re.sub(r"[\u200b\u200e\u200f]", "", tekst)
    tekst = re.sub(r"\s+", " ", tekst).strip()
    return tekst


def okresl_kategorie(tytul: str) -> str:
    """Kategoria po słowach kluczowych (Amelia nie ma własnych kategorii)."""
    t = tytul.lower()
    if "joga" in t or "jogi" in t:
        return "joga"
    if "taniec" in t or "balet" in t or "zumba" in t:
        return "taniec"
    if "senior" in t:
        return "seniorzy"
    if "dzieci" in t or "maluch" in t or "mini" in t:
        return "dzieci"
    if "ciąż" in t or "mata" in t:
        return "ciąża"
    if "chór" in t or "śpiew" in t:
        return "chór"
    if "stretching" in t or "trening" in t or "tai chi" in t:
        return "sport"
    return "inne"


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

            tytul = czysc_html(ev.get("name", "Bez nazwy"))

            wydarzenia.append({
                "cal": "CAL Widawa",
                "tytul": tytul,
                "opis": czysc_html(ev.get("description", "")),
                "kategoria": okresl_kategorie(tytul),
                "dzien_tygodnia": dzien_pl,
                "godzina_startu": start.strftime("%H:%M"),
                "godzina_konca": end.strftime("%H:%M"),
                "zrodlo_url": "https://wspolnyczas.org/wydarzenia/",
            })

    return wydarzenia


def run(conn, tydzien_od, tydzien_do):
    """Pobiera wydarzenia z API Amelia i zapisuje do bazy.
    Zwraca (nowe, zaktualizowane)."""
    encje = pobierz_encje()
    wydarzenia = parsuj_wydarzenia(encje)

    if not wydarzenia:
        raise RuntimeError("Nie znaleziono wydarzeń w odpowiedzi API")

    # Deduplikacja: Amelia zwraca każde wystąpienie tygodniowe osobno,
    # a nasza aplikacja pokazuje szablon tygodniowy.
    unikalne = {}
    for w in wydarzenia:
        klucz = (w["cal"], w["tytul"], w["dzien_tygodnia"],
                 w["godzina_startu"], w["godzina_konca"])
        if klucz not in unikalne:
            unikalne[klucz] = w

    return zapisz_wydarzenia(conn, list(unikalne.values()), tydzien_od, tydzien_do)


if __name__ == "__main__":
    from datetime import date, timedelta
    from skrypty.db import get_connection

    ref = date.today()
    od = ref - timedelta(days=ref.weekday())
    do = od + timedelta(days=6)
    print(f"Tydzień: {od} – {do}")

    conn = get_connection()
    try:
        nowe, akt = run(conn, od, do)
        print(f"✅ +{nowe} nowych, ~{akt} zaktualizowanych")
    finally:
        conn.close()
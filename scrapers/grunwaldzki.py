"""Scraper: CAL Plac Grunwaldzki – endpoint JSON z Event Organiser."""

import html
import re
from datetime import datetime

import requests

from skrypty.db import zapisz_wydarzenia

BASE = "https://placgrunwaldzki.com"
AJAX_URL = f"{BASE}/wp-admin/admin-ajax.php"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Referer": f"{BASE}/kalendarz/",
}

DNI_PL = {
    0: "poniedziałek", 1: "wtorek", 2: "środa",
    3: "czwartek", 4: "piątek", 5: "sobota", 6: "niedziela",
}


def czysc_html(tekst: str) -> str:
    """Usuwa tagi HTML i encje."""
    if not tekst:
        return ""
    tekst = re.sub(r"<[^>]+>", " ", tekst)
    tekst = html.unescape(tekst)
    tekst = re.sub(r"\s+", " ", tekst).strip()
    return tekst


def okresl_kategorie(tytul: str, kategorie_api: list) -> str:
    """Kategoria na podstawie tytułu i kategorii z API."""
    t = tytul.lower()
    if "joga" in t:
        return "joga"
    if "taniec" in t or "tango" in t:
        return "taniec"
    if "senior" in t:
        return "seniorzy"
    if "dzieci" in t or "maluch" in t:
        return "dzieci"
    if "wokal" in t or "chór" in t:
        return "muzyka"
    if "warsztat" in t or "rękodzie" in t:
        return "warsztaty"
    if "angielski" in t or "język" in t:
        return "języki"
    # fallback: pierwsza kategoria z API
    if kategorie_api:
        return kategorie_api[0].replace("-", " ")
    return "inne"


def pobierz_wydarzenia(tydzien_od, tydzien_do):
    """Pobiera JSON z endpointu Event Organiser dla zakresu dat."""
    params = {
        "action": "eventorganiser-fullcal",
        "start": tydzien_od.isoformat(),
        "end": tydzien_do.isoformat(),
    }
    r = requests.get(AJAX_URL, params=params, headers=HEADERS, timeout=30)
    r.raise_for_status()
    return r.json()


def parsuj_wydarzenia(dane_json):
    """Z JSON-a tworzy listę słowników gotowych do zapisu."""
    wydarzenia = []

    for ev in dane_json:
        start_str = ev.get("start")
        end_str = ev.get("end")
        if not start_str or not end_str:
            continue

        # Format ISO: "2026-12-01T10:00:00"
        try:
            start = datetime.fromisoformat(start_str)
            end = datetime.fromisoformat(end_str)
        except ValueError:
            continue

        tytul = czysc_html(ev.get("title", "Bez nazwy"))
        opis = czysc_html(ev.get("description", ""))
        kategorie_api = ev.get("category", [])

        wydarzenia.append({
            "cal": "CAL Plac Grunwaldzki",
            "tytul": tytul,
            "opis": opis,
            "kategoria": okresl_kategorie(tytul, kategorie_api),
            "dzien_tygodnia": DNI_PL[start.weekday()],
            "godzina_startu": start.strftime("%H:%M"),
            "godzina_konca": end.strftime("%H:%M"),
            "zrodlo_url": ev.get("url", ""),
        })

    return wydarzenia


def run(conn, tydzien_od, tydzien_do):
    """Pobiera wydarzenia i zapisuje do bazy. Zwraca (nowe, zaktualizowane)."""
    dane = pobierz_wydarzenia(tydzien_od, tydzien_do)
    wydarzenia = parsuj_wydarzenia(dane)

    if not wydarzenia:
        raise RuntimeError("Brak wydarzeń w odpowiedzi JSON – sprawdź endpoint")

    # Deduplikacja: to samo wydarzenie może wystąpić wielokrotnie (cykliczne)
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
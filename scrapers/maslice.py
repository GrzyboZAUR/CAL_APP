"""Scraper: CAL Maślice – harmonogram z suwalska11.pl/grafik/."""

import re

import requests
from bs4 import BeautifulSoup

from skrypty.db import zapisz_wydarzenia

URL = "https://suwalska11.pl/grafik/"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36",
}

DNI_PL = ["poniedziałek", "wtorek", "środa", "czwartek", "piątek", "sobota", "niedziela"]


def pobierz_tekst_grafiku():
    session = requests.Session()
    session.headers.update({
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                      "AppleWebKit/537.36 (KHTML, like Gecko) "
                      "Chrome/120.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "pl-PL,pl;q=0.9,en;q=0.8",
        "Referer": "https://suwalska11.pl/",
        "Connection": "keep-alive",
        "Upgrade-Insecure-Requests": "1",
    })
    r = session.get(URL, timeout=30)
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")
    content = soup.find("div", class_="entry-content") or soup.find("main") or soup.body
    return content.get_text(separator="\n", strip=True)

    r = session.get(URL, timeout=30)
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")
    content = soup.find("div", class_="entry-content") or soup.find("main") or soup.body
    return content.get_text(separator="\n", strip=True)


def okresl_kategorie(tytul: str) -> str:
    """Przypisuje kategorię na podstawie słów kluczowych w tytule."""
    t = tytul.lower()
    if "senior" in t or "kawiarenka" in t:
        return "seniorzy"
    if "dzieci" in t or "bawim" in t:
        return "dzieci"
    if "młodzież" in t or "młodziez" in t or "programowanie" in t:
        return "młodzież"
    if "taniec" in t:
        return "taniec"
    return "inne"


def parsuj_grafik(tekst: str):
    wydarzenia = []
    aktualny_dzien = None

    for linia in tekst.splitlines():
        linia = linia.strip()
        if not linia:
            continue

        # Nagłówek dnia
        pierwsze_slowo = linia.split()[0].lower().strip(",.")
        if pierwsze_slowo in DNI_PL:
            aktualny_dzien = pierwsze_slowo
            continue

        # Wydarzenie: [emoji]? HH:MM-HH:MM tytuł
        m = re.match(r"^([^\w\s]*)\s*(\d{1,2}:\d{2})\s*[-–—]\s*(\d{1,2}:\d{2})\s*(.*)", linia)
        if m and aktualny_dzien:
            godz_od = m.group(2)
            godz_do = m.group(3)
            tytul = m.group(4).strip()

            # Odrzucamy śmieci (godziny otwarcia budynku, średniki, krótkie tytuły)
            if len(tytul) < 3 or tytul.startswith(";") or tytul.startswith("-"):
                continue

            wydarzenia.append({
                "cal": "CAL Maślice",
                "tytul": tytul,
                "opis": "",
                "kategoria": okresl_kategorie(tytul),
                "dzien_tygodnia": aktualny_dzien,
                "godzina_startu": godz_od,
                "godzina_konca": godz_do,
                "zrodlo_url": URL,
            })

    return wydarzenia


def run(conn, tydzien_od, tydzien_do):
    """Pobiera grafik i zapisuje do bazy. Zwraca (nowe, zaktualizowane)."""
    tekst = pobierz_tekst_grafiku()
    wydarzenia = parsuj_grafik(tekst)

    if not wydarzenia:
        raise RuntimeError(
            "Nie znaleziono wydarzeń – sprawdź, czy format strony się nie zmienił"
        )

    # Deduplikacja (przydatna, gdy w tekście powtarzają się te same zajęcia)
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
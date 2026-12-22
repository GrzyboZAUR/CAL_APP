"""Scraper: CAL Zakrzów – harmonogram z WP REST API (zmieniajzakrzow.org.pl)."""

import html
import re
from datetime import date

import requests
from bs4 import BeautifulSoup

from db import zapisz_wydarzenia

API_URL = "https://zmieniajzakrzow.org.pl/wp-json/wp/v2/posts"
PARAMS = {
    "search": "harmonogram",
    "per_page": 5,
    "orderby": "date",
    "order": "desc",
}
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36",
}

DNI_PL = ["poniedziałek", "wtorek", "środa", "czwartek", "piątek", "sobota", "niedziela"]

# Kategorie – można rozbudować
KATEGORIE = {
    "joga": ["joga", "jogi"],
    "taniec": ["taniec", "tańcu", "zumba", "latino"],
    "seniorzy": ["senior", "seniorzy"],
    "dzieci": ["dzieci", "młodzież", "maluch"],
    "warsztaty": ["warsztat", "warsztaty", "rękodzie", "makrama"],
    "sport": ["kręgosłup", "trening", "stretching", "tai chi"],
    "języki": ["angielski", "język"],
}


def czysc_html(tekst: str) -> str:
    if not tekst:
        return ""
    tekst = re.sub(r"<[^>]+>", " ", tekst)
    tekst = html.unescape(tekst)
    tekst = re.sub(r"\s+", " ", tekst).strip()
    return tekst


def okresl_kategorie(tekst: str) -> str:
    t = tekst.lower()
    for kat, slowa in KATEGORIE.items():
        if any(s in t for s in slowa):
            return kat
    return "inne"


def pobierz_najnowszy_harmonogram():
    """Zwraca (content_html, link_postu) najnowszego posta z 'harmonogram'."""
    r = requests.get(API_URL, params=PARAMS, headers=HEADERS, timeout=30)
    r.raise_for_status()
    posty = r.json()
    if not posty:
        raise RuntimeError("Brak postów z 'harmonogram' w WP REST API")

    # Bierzemy pierwszy (najnowszy) – zakładamy, że to bieżący harmonogram
    post = posty[0]
    tytul = czysc_html(post.get("title", {}).get("rendered", ""))
    link = post.get("link", "")
    content = post.get("content", {}).get("rendered", "")
    print(f"   📡 Post: {tytul} ({link})")
    return content, link


def parsuj_harmonogram(html_content: str, zrodlo_url: str):
    """Parsuje treść posta: dni + linie z godzinami."""
    soup = BeautifulSoup(html_content, "html.parser")
    tekst = soup.get_text("\n", strip=True)

    wydarzenia = []
    aktualny_dzien = None

    for linia in tekst.splitlines():
        linia = linia.strip()
        if not linia:
            continue

        # Usuń emoji i znaki specjalne z początku, żeby wykryć nazwę dnia
        linia_czysta = re.sub(r'^[^\w]+', '', linia).strip()
        pierwsze = linia_czysta.split()[0].lower() if linia_czysta else ""
        if pierwsze in DNI_PL:
            aktualny_dzien = pierwsze
            continue

        # Wydarzenie: "16:15-17:00 – tytuł" lub "17:00 – tytuł"
        m = re.match(
            r"^(\d{1,2}:\d{2})(?:\s*[-–—]\s*(\d{1,2}:\d{2}))?\s*[-–—]\s*(.+)$",
            linia,
        )
        if m and aktualny_dzien:
            godz_od = m.group(1)
            godz_do = m.group(2)  # może być None
            tytul = m.group(3).strip()
            if len(tytul) < 3:
                continue

            wydarzenia.append({
                "cal": "CAL Zakrzów",
                "tytul": tytul,
                "opis": "",
                "kategoria": okresl_kategorie(tytul),
                "dzien_tygodnia": aktualny_dzien,
                "godzina_startu": godz_od,
                "godzina_konca": godz_do,   # może być None
                "zrodlo_url": zrodlo_url,
                "data_start": None,
            })

    return wydarzenia


def run(conn, tydzien_od, tydzien_do):
    """Pobiera najnowszy harmonogram i zapisuje do bazy. Zwraca (nowe, zaktualizowane)."""
    html_content, link = pobierz_najnowszy_harmonogram()
    wydarzenia = parsuj_harmonogram(html_content, link)

    if not wydarzenia:
        raise RuntimeError("Nie znaleziono wydarzeń w treści harmonogramu")

    # Deduplikacja
    unikalne = {}
    for w in wydarzenia:
        klucz = (w["cal"], w["tytul"], w["dzien_tygodnia"],
                 w["godzina_startu"], w["godzina_konca"])
        if klucz not in unikalne:
            unikalne[klucz] = w

    return zapisz_wydarzenia(conn, list(unikalne.values()), tydzien_od, tydzien_do)


if __name__ == "__main__":
    from datetime import date, timedelta
    from db import get_connection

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
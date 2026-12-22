"""Scraper: CAL Jagodno – harmonogram tygodniowy ze strony biblioteki.

Automatycznie znajduje URL aktualnego tygodnia (WP REST API lub konstrukcja z dat).
"""

import re
from datetime import date, timedelta

import requests
from bs4 import BeautifulSoup

from skrypty.db import zapisz_wydarzenia

BASE = "https://biblioteka.wroc.pl"
INDEX_URL = f"{BASE}/harmonogram-dzialan/"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "pl-PL,pl;q=0.9",
    "Referer": "https://biblioteka.wroc.pl/",
}

DNI = {
    "poniedziałek": 0, "wtorek": 1, "środa": 2, "czwartek": 3,
    "piątek": 4, "sobota": 5, "niedziela": 6,
}

# Kolejność ma znaczenie – pierwsza pasująca kategoria wygrywa.
KATEGORIE = {
    "joga":         ["joga", "jogi"],
    "taniec":       ["zumba", "taniec", "latino", "salsa", "bachata"],
    "dzieci":       ["dzieci", "mini", "maluch", "sensomaluch", "gordonki"],
    "seniorzy":     ["senior", "seniorzy"],
    "ciąża":        ["ciąż", "ciąża", "po porodzie", "mata"],
    "chór":         ["chór", "śpiew", "cantare"],
    "sport":        ["stretching", "tai chi", "trening", "sztuki walki", "kręgosłup", "fitness"],
    "rękodzieło":   ["szydełk", "robótki", "haft"],
    "gry":          ["plansz", "planszy", "szachy"],
}

MIESIACE = {
    1: "stycznia", 2: "lutego", 3: "marca", 4: "kwietnia",
    5: "maja", 6: "czerwca", 7: "lipca", 8: "sierpnia",
    9: "września", 10: "października", 11: "listopada", 12: "grudnia",
}
MIESIACE_INV = {v: k for k, v in MIESIACE.items()}


# ------------------------------------------------------------
# Parsowanie
# ------------------------------------------------------------

def _kategoria(tekst: str) -> str:
    t = tekst.lower()
    for kat, slowa in KATEGORIE.items():
        if any(s in t for s in slowa):
            return kat
    return "inne"


def _godziny(tekst: str):
    t = tekst.replace("–", "-").replace("—", "-").replace("−", "-")
    m = re.search(r"(\d{1,2}:\d{2})\s*-\s*(\d{1,2}:\d{2})", t)
    if m:
        return m.group(1).zfill(5), m.group(2).zfill(5)
    return None, None


def _dzien_z_tekstu(tekst: str):
    t = tekst.lower()
    for dzien in DNI:
        if dzien in t:
            return dzien
    return None


def _parsuj_tytul_opis(opis: str):
    """Dzieli na tytuł i resztę: | → ' – ' → pierwsza kropka."""
    if "|" in opis:
        c = re.split(r"\s*\|\s*", opis, maxsplit=1)
        return c[0].strip(), c[1].strip() if len(c) > 1 else ""
    if " – " in opis:
        c = opis.split(" – ", 1)
        return c[0].strip(), c[1].strip()
    m = re.match(r"^(.{10,80}?[.!?])\s*(.*)$", opis)
    if m:
        return m.group(1).rstrip(".!?").strip(), m.group(2).strip()
    return opis.strip(), ""


def _tydzien_z_html(soup):
    """Szuka nagłówka 'Harmonogram działań 04-10 sierpnia' → (od, do)."""
    for elem in soup.find_all(["h1", "h2", "h3", "p"]):
        tekst = elem.get_text(" ", strip=True).lower()
        m = re.search(r"(\d{1,2})\s*[-–]\s*(\d{1,2})\s+([a-ząćęłńóśźż]+)", tekst)
        if not m:
            continue
        mies = MIESIACE_INV.get(m.group(3))
        if not mies:
            continue
        rok = date.today().year
        try:
            return date(rok, mies, int(m.group(1))), date(rok, mies, int(m.group(2)))
        except ValueError:
            continue
    return None, None


# ------------------------------------------------------------
# Pobieranie i parsowanie HTML
# ------------------------------------------------------------

def pobierz_html(url: str):
    """GET z pełnymi nagłówkami. Zwraca (html, finalny_url po przekierowaniu)."""
    r = requests.get(url, headers=HEADERS, timeout=30, allow_redirects=True)
    r.raise_for_status()
    return r.text, r.url


def parsuj_z_soup(soup, zrodlo_url: str):
    """Iteruje po nagłówkach i listach, przypisuje wydarzenia do dni."""
    wydarzenia = []
    aktualny_dzien = None

    for elem in soup.find_all(["h2", "h3", "h4", "p", "ul"]):
        if elem.name != "ul":
            dzien = _dzien_z_tekstu(elem.get_text(" ", strip=True))
            if dzien:
                aktualny_dzien = dzien
            continue

        if not aktualny_dzien:
            continue

        for li in elem.find_all("li", recursive=False):
            strong = li.find("strong")
            if not strong:
                continue
            g1, g2 = _godziny(strong.get_text(" ", strip=True))
            if not g1:
                continue

            strong.extract()  # usuń <strong> z godzinami – nie chcemy go w opisie
            opis = li.get_text(" ", strip=True)
            opis = re.sub(r"^[\s–—-]+", "", opis).strip()
            tytul, reszta = _parsuj_tytul_opis(opis)

            wydarzenia.append({
                "cal": "CAL Jagodno",
                "tytul": tytul,
                "opis": reszta,
                "kategoria": _kategoria(tytul + " " + reszta),
                "dzien_tygodnia": aktualny_dzien,
                "godzina_startu": g1,
                "godzina_konca": g2,
                "zrodlo_url": zrodlo_url,
            })

    return wydarzenia


# ------------------------------------------------------------
# Znajdowanie URL aktualnego tygodnia
# ------------------------------------------------------------

def _wp_api_latest_harmonogram():
    """Próbuje znaleźć najnowszy harmonogram przez WP REST API."""
    for kind, params in [
        ("posts", {"search": "harmonogram", "per_page": 10, "orderby": "date", "order": "desc"}),
        ("posts", {"per_page": 20, "orderby": "date", "order": "desc"}),
        ("pages", {"search": "harmonogram", "per_page": 10, "orderby": "modified", "order": "desc"}),
    ]:
        try:
            r = requests.get(f"{BASE}/wp-json/wp/v2/{kind}", params=params,
                             headers=HEADERS, timeout=15)
            if r.status_code != 200:
                continue
            for item in r.json():
                link = item.get("link", "")
                if "harmonogram-dzialan-" in link:
                    return link
        except Exception:
            continue
    return None


def _konstruuj_url(tydzien_od: date, tydzien_do: date):
    """Buduje URL z zakresu tygodnia (tylko gdy tydzień w jednym miesiącu)."""
    if tydzien_od.month != tydzien_do.month:
        return None
    mies = MIESIACE[tydzien_od.month]
    return f"{BASE}/harmonogram-dzialan-{tydzien_od.day}-{tydzien_do.day}-{mies}/"


def _czy_wlasciwy_tydzien(html: str, tydzien_od: date, tydzien_do: date) -> bool:
    """Porównuje tydzień wyciągnięty z treści strony z oczekiwanym."""
    soup = BeautifulSoup(html, "html.parser")
    od, do = _tydzien_z_html(soup)
    return od == tydzien_od and do == tydzien_do


def znajdz_aktualny_url(tydzien_od: date, tydzien_do: date):
    """Zwraca (url, html) dla danego tygodnia. Kolejność: WP API → konstrukcja."""
    kandydaci = []
    api_url = _wp_api_latest_harmonogram()
    if api_url:
        kandydaci.append(api_url)
    sk = _konstruuj_url(tydzien_od, tydzien_do)
    if sk and sk not in kandydaci:
        kandydaci.append(sk)

    for url in kandydaci:
        try:
            html, final_url = pobierz_html(url)
        except Exception as e:
            print(f"   ⚠️  {url}: {e}")
            continue
        if _czy_wlasciwy_tydzien(html, tydzien_od, tydzien_do):
            return final_url, html
        print(f"   ⚠️  {url}: inny tydzień w treści")

    raise RuntimeError(
        f"Nie znalazłem harmonogramu na {tydzien_od}–{tydzien_do}. "
        f"Sprawdź ręcznie: {INDEX_URL}"
    )


# ------------------------------------------------------------
# Główna funkcja dla rejestru
# ------------------------------------------------------------

def run(conn, tydzien_od: date, tydzien_do: date):
    """Pobiera aktualny harmonogram i zapisuje do bazy. Zwraca (nowe, aktualizowane)."""
    url, html = znajdz_aktualny_url(tydzien_od, tydzien_do)
    print(f"   📡 URL: {url}")
    soup = BeautifulSoup(html, "html.parser")
    wydarzenia = parsuj_z_soup(soup, url)
    if not wydarzenia:
        raise RuntimeError("Nie znaleziono wydarzeń w HTML")
    return zapisz_wydarzenia(conn, wydarzenia, tydzien_od, tydzien_do)


# ------------------------------------------------------------
# Test standalone
# ------------------------------------------------------------

if __name__ == "__main__":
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
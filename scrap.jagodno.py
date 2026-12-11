import re
import requests
from bs4 import BeautifulSoup
from datetime import datetime, timedelta

URL = "https://biblioteka.wroc.pl/harmonogram-dzialan-7-13-grudnia/"

# Mapowanie polskich dni na numer dnia tygodnia (0=poniedziałek)
DNI = {
    "poniedziałek": 0, "wtorek": 1, "środa": 2, "czwartek": 3,
    "piątek": 4, "sobota": 5, "niedziela": 6,
}

# Heurystyka: słowa kluczowe do kategorii (rozszerzaj w miarę potrzeb)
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

def kategoria_ze_zdania(tekst):
    tekst_low = tekst.lower()
    for kategoria, slowa in KATEGORIE.items():
        if any(s in tekst_low for s in slowa):
            return kategoria
    return "inne"

def parsuj_godziny(tekst_godzin):
    """'09:50–10:50' -> ('09:50', '10:50'); '16:45-17:15 –' -> ('16:45', '17:15')"""
    # Normalizuj różne myślniki
    tekst = tekst_godzin.replace("–", "-").replace("—", "-").replace("−", "-")
    m = re.search(r"(\d{1,2}:\d{2})\s*-\s*(\d{1,2}:\d{2})", tekst)
    if m:
        return m.group(1).zfill(5), m.group(2).zfill(5)
    return None, None

def znajdz_dzien_w_tekscie(tekst):
    """Szuka nazwy dnia tygodnia w tekście nagłówka."""
    tekst_low = tekst.lower()
    for dzien, numer in DNI.items():
        if dzien in tekst_low:
            return dzien, numer
    return None, None

def parsuj_tytul_opis(opis):
    """Dzieli na tytuł i resztę: po |, potem po ' – ', potem po pierwszej kropce."""
    if "|" in opis:
        czesci = re.split(r"\s*\|\s*", opis, maxsplit=1)
        return czesci[0].strip(), czesci[1].strip() if len(czesci) > 1 else ""

    if " – " in opis:
        czesci = opis.split(" – ", 1)
        return czesci[0].strip(), czesci[1].strip()

    # Nowy format: tytuł kończy się kropką, dalej szczegóły
    m = re.match(r"^(.{10,80}?[.!?])\s*(.*)$", opis)
    if m:
        return m.group(1).rstrip(".!?").strip(), m.group(2).strip()

    return opis.strip(), ""

def wyciagnij_tydzien_z_html(soup):
    """Szuka nagłówka typu 'Harmonogram działań 04-10 sierpnia' w HTML."""
    import re
    from datetime import date

    miesiace = {
        "stycznia": 1, "lutego": 2, "marca": 3, "kwietnia": 4,
        "maja": 5, "czerwca": 6, "lipca": 7, "sierpnia": 8,
        "września": 9, "wrzesnia": 9, "października": 10, "pazdziernika": 10,
        "listopada": 11, "grudnia": 12,
    }

    for elem in soup.find_all(["h1", "h2", "h3", "p"]):
        tekst = elem.get_text(" ", strip=True).lower()
        m = re.search(r"(\d{1,2})\s*[-–]\s*(\d{1,2})\s+([a-ząćęłńóśźż]+)", tekst)
        if not m:
            continue
        m_nr = miesiace.get(m.group(3))
        if not m_nr:
            continue
        rok = date.today().year
        try:
            od = date(rok, m_nr, int(m.group(1)))
            do = date(rok, m_nr, int(m.group(2)))
            return od, do
        except ValueError:
            continue

    return None, None

def pobierz_harmonogram(url=URL):
    r = requests.get(url, headers={
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                      "AppleWebKit/537.36 (KHTML, like Gecko) "
                      "Chrome/120.0 Safari/537.36"
    }, timeout=20)
    r.raise_for_status()
    print(f"📡 Finalny URL: {r.url}")
    soup = BeautifulSoup(r.text, "html.parser")

    # Wyciągnij tydzień z treści strony
    tydzien_od, tydzien_do = wyciagnij_tydzien_z_html(soup)
    if tydzien_od:
        print(f"📅 Tydzień (z treści strony): {tydzien_od} → {tydzien_do}")
    else:
        print("⚠️  Nie udało się wyciągnąć tygodnia z treści strony.")

    wydarzenia = []
    aktualny_dzien = None
    aktualny_numer = None

    # Przechodzimy przez wszystkie elementy w kolejności dokumentu
    # (nagłówki i listy), żeby wiedzieć, do którego dnia przypisać listę.
    for elem in soup.find_all(["h2", "h3", "h4", "p", "ul"]):
        if elem.name in ("h2", "h3", "h4", "p"):
            dzien, numer = znajdz_dzien_w_tekscie(elem.get_text(" ", strip=True))
            if dzien:
                aktualny_dzien, aktualny_numer = dzien, numer
            continue

        # elem to <ul> – przypisujemy do aktualnego dnia
        if not aktualny_dzien:
            continue

        for li in elem.find_all("li", recursive=False):
            strong = li.find("strong")
            if not strong:
                continue
            tekst_godzin = strong.get_text(" ", strip=True)
            godz_start, godz_koniec = parsuj_godziny(tekst_godzin)
            if not godz_start:
                continue

            # Opis to cały <li> bez samego strong z godzinami
            strong.extract()
            opis = li.get_text(" ", strip=True)
            # Usuń wiodące myślniki/spacje
            opis = re.sub(r"^[\s–—-]+", "", opis).strip()
            # Podziel na tytuł i resztę (nowa, mądrzejsza funkcja)
            tytul, reszta = parsuj_tytul_opis(opis)

            wydarzenia.append({
                "cal": "Jagodno",
                "dzien_tygodnia": aktualny_dzien,
                "dzien_numer": aktualny_numer,
                "godzina_startu": godz_start,
                "godzina_konca": godz_koniec,
                "tytul": tytul,
                "opis": reszta,
                "kategoria": kategoria_ze_zdania(tytul + " " + reszta),
                "zrodlo_url": url,
                "data_scrapowania": datetime.now().isoformat(timespec="seconds"),
            })

    return wydarzenia, tydzien_od, tydzien_do

if __name__ == "__main__":
    from db import get_connection, zapisz_wydarzenia, pokaz_harmonogram

    wydarzenia, tydzien_od, tydzien_do = pobierz_harmonogram()
    print(f"Znaleziono {len(wydarzenia)} wydarzeń.\n")

    conn = get_connection()
    try:
        nowe, akt = zapisz_wydarzenia(conn, wydarzenia, tydzien_od, tydzien_do)
        print(f"\n✅ Zapisano: {nowe} nowych, {akt} zaktualizowanych.\n")
        pokaz_harmonogram(conn, "Jagodno")
    finally:
        conn.close()
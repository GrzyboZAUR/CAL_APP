import re
import requests
from bs4 import BeautifulSoup
from datetime import date, timedelta

from db import get_connection, zapisz_wydarzenia

URL = "https://suwalska11.pl/grafik/"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
}

DNI_PL = ["poniedziałek", "wtorek", "środa", "czwartek", "piątek", "sobota", "niedziela"]


def okresl_kategorie(tytul):
    """Przypisuje kategorię na podstawie słów kluczowych w tytule."""
    tytul_low = tytul.lower()

    if "senior" in tytul_low or "kawiarenka" in tytul_low:
        return "seniorzy"
    if "dzieci" in tytul_low or "bawim" in tytul_low:
        return "dzieci"
    if "młodzież" in tytul_low or "młodziez" in tytul_low or "programowanie" in tytul_low:
        return "młodzież"
    if "taniec" in tytul_low:
        return "taniec"

    return "inne"

def pobierz_tekst_grafiku():
    """Pobiera stronę i wyciąga z niej tekst grafiku."""
    r = requests.get(URL, headers=HEADERS, timeout=20)
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")

    # Próbujemy znaleźć główny kontener treści
    content = soup.find("div", class_="entry-content") or soup.find("main") or soup.body
    # separator="\n" sprawia, że tagi blokowe (np. <p>, <br>) zamieniają się na nowe linie
    return content.get_text(separator="\n", strip=True)


def parsuj_grafik(tekst):
    wydarzenia = []
    aktualny_dzien = None

    # --- DIAGNOSTYKA ---
    print("\n--- POCZĄTEK POBRANEGO TEKSTU ---")
    print(tekst[:800])  # Pokaż pierwsze 800 znaków
    print("--- KONIEC POCZĄTKU ---\n")
    # -------------------

    for linia in tekst.splitlines():
        linia = linia.strip()
        if not linia:
            continue

        # 1. Nagłówek dnia (np. "Poniedziałek 30.11" lub "Poniedziałek")
        pierwsze_slowo = linia.split()[0].lower().strip(',.')
        if pierwsze_slowo in DNI_PL:
            aktualny_dzien = pierwsze_slowo
            continue

        # 2. Wydarzenie (np. "🟡 09:30-10:30 Gimnastyka..." lub "09:30-10:30 Gimnastyka...")
        # Emoji jest opcjonalne, myślnik może być różny (-, –, —), spacje dowolne
        m_wyd = re.match(r"^([^\w\s]*)\s*(\d{1,2}:\d{2})\s*[-–—]\s*(\d{1,2}:\d{2})\s*(.*)", linia)
        if m_wyd and aktualny_dzien:
            emoji = m_wyd.group(1)
            godz_od = m_wyd.group(2)
            godz_do = m_wyd.group(3)
            tytul = m_wyd.group(4).strip()

            # NOWY WARUNEK: Odrzucamy śmieci (np. godziny otwarcia budynku)
            if len(tytul) < 3 or tytul.startswith(";") or tytul.startswith("-"):
                continue

            kategoria = okresl_kategorie(tytul)

            wydarzenia.append({
                "cal": "CAL Maślice",
                "tytul": tytul,
                "opis": "",
                "kategoria": kategoria,
                "dzien_tygodnia": aktualny_dzien,
                "godzina_startu": godz_od,
                "godzina_konca": godz_do,
                "zrodlo_url": URL,
            })

    return wydarzenia


if __name__ == "__main__":
    try:
        print("⏳ Pobieram dane z CAL Maślice...")
        tekst = pobierz_tekst_grafiku()
        wydarzenia = parsuj_grafik(tekst)
        print(f"📥 Znaleziono {len(wydarzenia)} wydarzeń.\n")

        if not wydarzenia:
            print("⚠️  Nie udało się sparsować żadnych wydarzeń. Sprawdź diagnostykę powyżej.")
        else:
            conn = get_connection()
            try:
                dzisiaj = date.today()
                poniedzialek = dzisiaj - timedelta(days=dzisiaj.weekday())
                niedziela = poniedzialek + timedelta(days=6)

                nowe, akt = zapisz_wydarzenia(conn, wydarzenia, poniedzialek, niedziela)
                print(f"✅ Zapisano do bazy: {nowe} nowych, {akt} zaktualizowanych.\n")
            finally:
                conn.close()

            for w in wydarzenia[:5]:
                print(
                    f"[{w['dzien_tygodnia']:>12}] {w['godzina_startu']}–{w['godzina_konca']} | {w['tytul'][:40]} [{w['kategoria']}]")

    except Exception as e:
        print(f"❌ Błąd: {e}")
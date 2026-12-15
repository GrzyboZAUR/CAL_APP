#!/usr/bin/env python3
"""Prosta strona z harmonogramami CALi – demo dla CALi."""

from datetime import date
from io import BytesIO

from flask import Flask, render_template_string, request, send_file, abort
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill
from datetime import timedelta, time as dt_time, date


from db import get_connection

app = Flask(__name__)


def format_czas(v):
    """Formatuje timedelta/time/str do 'HH:MM'."""
    if v is None:
        return ""
    if isinstance(v, timedelta):
        sekundy = int(v.total_seconds())
        h, m = divmod(sekundy // 60, 60)
        return f"{h:02d}:{m:02d}"
    if isinstance(v, dt_time):
        return v.strftime("%H:%M")
    return str(v)[:5]

# ============================================================
# Szablony (wbudowane, żeby nie tworzyć folderu templates/)
# ============================================================
BAZA = """
<!doctype html>
<html lang="pl">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>CAL-e Wrocław – harmonogramy</title>
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.2/dist/css/bootstrap.min.css" rel="stylesheet">
    <style>
        body { background: #f5f7fa; }
        .cal-card { transition: transform .15s; cursor: pointer; }
        .cal-card:hover { transform: translateY(-3px); box-shadow: 0 6px 20px rgba(0,0,0,.1); }
        .day-header { background: #e7f0ff; padding: .5rem 1rem; border-radius: .5rem; margin-top: 1.5rem; }
        .event { padding: .5rem 0; border-bottom: 1px solid #eee; }
        .event:last-child { border-bottom: none; }
        .time { font-weight: 600; color: #0d6efd; white-space: nowrap; }
        .badge-kat { font-size: .75rem; }
    </style>
</head>
<body>
<nav class="navbar navbar-dark bg-primary mb-4">
    <div class="container">
        <a class="navbar-brand" href="/">🏘️ CAL-e Wrocław</a>
        <form class="d-flex" action="/szukaj" method="get">
            <input class="form-control me-2" name="q" placeholder="np. joga, taniec, dzieci…" value="{{ q or '' }}">
            <button class="btn btn-light" type="submit">Szukaj</button>
        </form>
    </div>
</nav>
<div class="container pb-5">
{{ content|safe }}
</div>
</body>
</html>
"""

STRONA_GLOWNA = """
<h2 class="mb-4">Wybierz centrum</h2>
<div class="row g-3">
{% for c in cale %}
    <div class="col-md-4">
        <a href="/cal/{{ c.nazwa }}" class="text-decoration-none">
            <div class="card cal-card h-100">
                <div class="card-body">
                    <h5 class="card-title">{{ c.nazwa }}</h5>
                    <p class="card-text text-muted small mb-1">
                        {% if c.osiedle %}Osiedle: {{ c.osiedle }}{% endif %}
                    </p>
                    <p class="card-text small">
                        📅 {{ c.liczba_wydarzen }} wydarzeń
                        {% if c.tydzien_od %}
                        <br>🗓️ {{ c.tydzien_od }} – {{ c.tydzien_do }}
                        {% endif %}
                    </p>
                </div>
            </div>
        </a>
    </div>
{% endfor %}
</div>
{% if not cale %}
<div class="alert alert-warning">Brak CALi w bazie. Uruchom scraper.</div>
{% endif %}
"""

WIDOK_CALU = """
<div class="d-flex justify-content-between align-items-center mb-3">
    <div>
        <a href="/" class="btn btn-sm btn-outline-secondary">← Wróć</a>
        <h2 class="d-inline ms-2">{{ nazwa }}</h2>
    </div>
    <a href="/eksport/{{ nazwa }}.xlsx" class="btn btn-success">⬇️ Pobierz Excel</a>
</div>

{% if tydzien_od %}
<p class="text-muted">Tydzień: <strong>{{ tydzien_od }} – {{ tydzien_do }}</strong></p>
{% endif %}

<div class="mb-3">
    <a href="/cal/{{ nazwa }}" class="btn btn-sm {{ 'btn-primary' if not kategoria else 'btn-outline-primary' }}">Wszystkie</a>
    {% for k in kategorie %}
    <a href="/cal/{{ nazwa }}?kategoria={{ k }}"
       class="btn btn-sm {{ 'btn-primary' if kategoria == k else 'btn-outline-primary' }}">
        {{ k }}
    </a>
    {% endfor %}
</div>

{% for dzien, wydarzenia in dni.items() %}
<h4 class="day-header">{{ dzien|upper }}</h4>
{% for w in wydarzenia %}
<div class="event">
    <span class="time">{{ w.godzina_startu }}–{{ w.godzina_konca }}</span>
    <strong class="ms-2">{{ w.tytul }}</strong>
    <span class="badge bg-secondary badge-kat ms-2">{{ w.kategoria }}</span>
    {% if w.opis %}
    <div class="text-muted small ms-4">{{ w.opis }}</div>
    {% endif %}
</div>
{% endfor %}
{% endfor %}

{% if not dni %}
<div class="alert alert-info">Brak wydarzeń w tej kategorii.</div>
{% endif %}
"""

SZUKAJ = """
<h2 class="mb-3">Wyniki dla: „{{ q }}”</h2>
<p class="text-muted">Znaleziono {{ wyniki|length }} wydarzeń</p>

{% if not wyniki %}
<div class="alert alert-info">Nic nie znaleziono. Spróbuj innego słowa.</div>
{% else %}
<table class="table table-striped">
    <thead>
        <tr>
            <th>CAL</th>
            <th>Dzień</th>
            <th>Godzina</th>
            <th>Tytuł</th>
            <th>Kategoria</th>
        </tr>
    </thead>
    <tbody>
    {% for w in wyniki %}
        <tr>
            <td>{{ w.cal }}</td>
            <td>{{ w.dzien_tygodnia }}</td>
            <td>{{ w.godzina_startu }}–{{ w.godzina_konca }}</td>
            <td><a href="/cal/{{ w.cal }}">{{ w.tytul }}</a></td>
            <td><span class="badge bg-secondary">{{ w.kategoria }}</span></td>
        </tr>
    {% endfor %}
    </tbody>
</table>
{% endif %}
"""

KOLEJNOSC_DNI = ["poniedziałek", "wtorek", "środa", "czwartek", "piątek", "sobota", "niedziela"]


# ============================================================
# Endpointy
# ============================================================


@app.route("/")
def index():
    with get_connection() as conn:
        with conn.cursor(dictionary=True) as cur:
            cur.execute("""
                SELECT c.nazwa, c.osiedle,
                       COUNT(w.id) AS liczba_wydarzen,
                       MIN(w.tydzien_od) AS tydzien_od,
                       MAX(w.tydzien_do) AS tydzien_do
                FROM cale c
                LEFT JOIN wydarzenia w ON w.cal_id = c.id
                GROUP BY c.id, c.nazwa, c.osiedle
                ORDER BY c.nazwa
            """)
            cale = cur.fetchall()

    tresc = render_template_string(STRONA_GLOWNA, cale=cale)
    return render_template_string(BAZA, content=tresc)


@app.route("/cal/<nazwa>")
def widok_calu(nazwa):
    kategoria = request.args.get("kategoria")

    tydzien_od = date.today() - timedelta(days=date.today().weekday())
    tydzien_do = tydzien_od + timedelta(days=6)

    with get_connection() as conn:
        with conn.cursor(dictionary=True) as cur:
            cur.execute("SELECT id FROM cale WHERE nazwa = %s", (nazwa,))
            row = cur.fetchone()
            if not row:
                abort(404)
            cal_id = row["id"]

            sql = """
                SELECT tytul, opis, kategoria, dzien_tygodnia,
                       godzina_startu, godzina_konca,
                       tydzien_od, tydzien_do, data_start
                FROM wydarzenia
                WHERE cal_id = %s
                  AND (data_start IS NULL OR data_start BETWEEN %s AND %s)
            """
            params = [cal_id, tydzien_od, tydzien_do]
            if kategoria:
                sql += " AND kategoria = %s"
                params.append(kategoria)
            sql += """
                ORDER BY FIELD(dzien_tygodnia,
                    'poniedziałek','wtorek','środa','czwartek','piątek','sobota','niedziela'),
                    godzina_startu
            """
            cur.execute(sql, params)
            wydarzenia = cur.fetchall()

            cur.execute("""
                SELECT DISTINCT kategoria FROM wydarzenia
                WHERE cal_id = %s AND kategoria IS NOT NULL
                ORDER BY kategoria
            """, (cal_id,))
            kategorie = [r["kategoria"] for r in cur.fetchall()]

        dni = {}
        tydzien_od = tydzien_do = None

        for w in wydarzenia:
            w["godzina_startu"] = format_czas(w["godzina_startu"])
            w["godzina_konca"] = format_czas(w["godzina_konca"])
            dni.setdefault(w["dzien_tygodnia"], []).append(w)
            tydzien_od = w["tydzien_od"]
            tydzien_do = w["tydzien_do"]


    # Grupowanie po dniach
    dni = {}
    tydzien_od = tydzien_do = None
    for w in wydarzenia:
        dni.setdefault(w["dzien_tygodnia"], []).append(w)
        tydzien_od = w["tydzien_od"]
        tydzien_do = w["tydzien_do"]

    # Sortowanie dni wg kolejności
    dni = {d: dni[d] for d in KOLEJNOSC_DNI if d in dni}

    tresc = render_template_string(
        WIDOK_CALU,
        nazwa=nazwa, dni=dni, kategorie=kategorie,
        kategoria=kategoria,
        tydzien_od=tydzien_od, tydzien_do=tydzien_do,
    )
    return render_template_string(BAZA, content=tresc, q=None)


@app.route("/szukaj")
def szukaj():
    q = request.args.get("q", "").strip()
    if len(q) < 2:
        return render_template_string(BAZA, content="<div class='alert alert-info'>Wpisz min. 2 znaki.</div>", q=q)

    with get_connection() as conn:
        with conn.cursor(dictionary=True) as cur:
            # USUWAMY TIME_FORMAT, pobieramy surowe wartości
            cur.execute("""
                SELECT c.nazwa AS cal, w.tytul, w.dzien_tygodnia,
                       w.kategoria,
                       w.godzina_startu, w.godzina_konca
                FROM wydarzenia w
                JOIN cale c ON c.id = w.cal_id
                WHERE w.tytul LIKE %s OR w.opis LIKE %s OR w.kategoria LIKE %s
                ORDER BY FIELD(w.dzien_tygodnia,
                    'poniedziałek','wtorek','środa','czwartek','piątek','sobota','niedziela'),
                    w.godzina_startu
            """, (f"%{q}%", f"%{q}%", f"%{q}%"))
            wyniki = cur.fetchall()

    # FORMATOWANIE W PYTHONIE
    for w in wyniki:
        w["godzina_startu"] = format_czas(w["godzina_startu"])
        w["godzina_konca"] = format_czas(w["godzina_konca"])

    tresc = render_template_string(SZUKAJ, q=q, wyniki=wyniki)
    return render_template_string(BAZA, content=tresc, q=q)


@app.route("/eksport/<nazwa>.xlsx")
def eksport_excel(nazwa):
    with get_connection() as conn:
        with conn.cursor(dictionary=True) as cur:
            cur.execute("SELECT id FROM cale WHERE nazwa = %s", (nazwa,))
            row = cur.fetchone()
            if not row:
                abort(404)
            cal_id = row["id"]

            # USUWAMY TIME_FORMAT
            cur.execute("""
                SELECT tytul, opis, kategoria, dzien_tygodnia,
                       godzina_startu, godzina_konca
                FROM wydarzenia
                WHERE cal_id = %s
                ORDER BY FIELD(dzien_tygodnia,
                    'poniedziałek','wtorek','środa','czwartek','piątek','sobota','niedziela'),
                    godzina_startu
            """, (cal_id,))
            wydarzenia = cur.fetchall()

    # FORMATOWANIE W PYTHONIE
    for w in wydarzenia:
        w["godzina_startu"] = format_czas(w["godzina_startu"])
        w["godzina_konca"] = format_czas(w["godzina_konca"])

    wb = Workbook()
    ws = wb.active
    ws.title = "Harmonogram"

    naglowki = ["Dzień", "Godzina od", "Godzina do", "Tytuł", "Kategoria", "Opis"]
    ws.append(naglowki)
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="0D6EFD")
        cell.alignment = Alignment(horizontal="center")

    for w in wydarzenia:
        ws.append([
            w["dzien_tygodnia"], w["godzina_startu"], w["godzina_konca"],
            w["tytul"], w["kategoria"], w["opis"] or ""
        ])

    # Szerokości kolumn
    for col, szer in zip("ABCDEF", [15, 12, 12, 40, 15, 60]):
        ws.column_dimensions[col].width = szer

    bufor = BytesIO()
    wb.save(bufor)
    bufor.seek(0)

    nazwa_pliku = f"{nazwa}_harmonogram_{date.today().isoformat()}.xlsx"
    return send_file(
        bufor,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        as_attachment=True,
        download_name=nazwa_pliku,
    )


if __name__ == "__main__":
    print("🌐 Uruchamiam serwer na http://127.0.0.1:5000")
    app.run(host="127.0.0.1", port=5000, debug=True)
#!/usr/bin/env python3
"""Strona z harmonogramami CALi – wersja 2.0 (filtry, kontakty, wyszukiwarka PL)."""

from datetime import date, timedelta, time as dt_time
from io import BytesIO

from flask import Flask, render_template_string, request, send_file, abort
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent  # CAL_APP
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from skrypty.db import get_connection

app = Flask(__name__)

DNI = ["poniedziałek", "wtorek", "środa", "czwartek", "piątek", "sobota", "niedziela"]
KATEGORIE = ["joga", "taniec", "dzieci", "seniorzy", "warsztaty", "języki", "muzyka", "sport", "gry", "inne"]

PL_REPL = str.maketrans({
    "ą": "a", "ć": "c", "ę": "e", "ł": "l", "ń": "n",
    "ó": "o", "ś": "s", "ź": "z", "ż": "z",
    "Ą": "a", "Ć": "c", "Ę": "e", "Ł": "l", "Ń": "n",
    "Ó": "o", "Ś": "s", "Ź": "z", "Ż": "z",
})


def norm_pl(text: str) -> str:
    """Normalizuje polskie znaki do ASCII, małe litery. Do porównań."""
    return (text or "").lower().translate(PL_REPL)


def format_czas(v):
    if v is None:
        return ""
    if isinstance(v, timedelta):
        sekundy = int(v.total_seconds())
        h, m = divmod(sekundy // 60, 60)
        return f"{h:02d}:{m:02d}"
    if isinstance(v, dt_time):
        return v.strftime("%H:%M")
    return str(v)[:5]


def biezacy_tydzien():
    dzis = date.today()
    od = dzis - timedelta(days=dzis.weekday())
    return od, od + timedelta(days=6)


# ============================================================
# Szablony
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
        .cal-card { transition: transform .15s; }
        .cal-card:hover { transform: translateY(-2px); box-shadow: 0 6px 20px rgba(0,0,0,.1); }
        .cal-card .contact { font-size: .85rem; color: #555; }
        .cal-card .contact div { margin-bottom: .15rem; }
        .day-header { background: #e7f0ff; padding: .5rem 1rem; border-radius: .5rem; margin-top: 1.5rem; }
        .event { padding: .5rem 0; border-bottom: 1px solid #eee; }
        .event:last-child { border-bottom: none; }
        .time { font-weight: 600; color: #0d6efd; white-space: nowrap; }
        .badge-kat { font-size: .75rem; }
        .filter-bar { background: white; padding: 1rem; border-radius: .5rem; box-shadow: 0 2px 8px rgba(0,0,0,.05); }
        .filter-bar label { font-size: .85rem; font-weight: 600; color: #444; }
    </style>
</head>
<body>
<nav class="navbar navbar-dark bg-primary mb-4">
    <div class="container">
        <a class="navbar-brand" href="/">🏘️ CAL-e Wrocław</a>
        <div class="d-flex gap-2">
            <form class="d-flex" action="/szukaj" method="get">
                <input class="form-control me-2" name="q" placeholder="np. joga, taniec, dzieci…" value="{{ q or '' }}">
                <button class="btn btn-light" type="submit">Szukaj</button>
            </form>
        </div>
    </div>
</nav>
<div class="container pb-5">
{{ content|safe }}
</div>
<script>
const KEY = 'moje_cale';
function getMoje() { try { return JSON.parse(localStorage.getItem(KEY) || '[]'); } catch(e) { return []; } }
function setMoje(arr) { localStorage.setItem(KEY, JSON.stringify(arr)); }
</script>
</body>
</html>
"""

GLOWNA = """
<div class="d-flex justify-content-between align-items-center mb-3">
    <h2>Wybierz centrum</h2>
    <a href="/szukaj" class="btn btn-outline-primary">🔍 Wszystkie wydarzenia z filtrami</a>
</div>

<div class="mb-4">
    <span class="text-muted me-2">Szukaj po kategorii:</span>
    {% for k in kategorie %}
    <a href="/szukaj?kategoria={{ k }}" class="btn btn-sm btn-outline-secondary">{{ k }}</a>
    {% endfor %}
</div>

<div class="row g-3">
{% for c in cale %}
    <div class="col-md-4">
        <div class="card cal-card h-100">
            <div class="card-body">
                <h5 class="card-title">{{ c.nazwa }}</h5>
                <div class="contact">
                    {% if c.adres %}<div>📍 {{ c.adres }}</div>{% endif %}
                    {% if c.telefon %}<div>📞 {{ c.telefon }}</div>{% endif %}
                    {% if c.email %}<div>✉️ <a href="mailto:{{ c.email }}">{{ c.email }}</a></div>{% endif %}
                    {% if c.www_url %}<div>🌐 <a href="{{ c.www_url }}" target="_blank">strona</a></div>{% endif %}
                </div>
                {% if c.opis %}<p class="card-text text-muted small mt-2">{{ c.opis }}</p>{% endif %}
            </div>
            <div class="card-footer bg-transparent">
                <a href="/cal/{{ c.nazwa }}" class="btn btn-sm btn-primary">
                    📅 Harmonogram ({{ c.liczba_wydarzen }})
                </a>
                <a href="/eksport_cal/{{ c.nazwa }}.xlsx" class="btn btn-sm btn-outline-success">
                    ⬇️ Excel
                </a>
            </div>
        </div>
    </div>
{% endfor %}
</div>

{% if not cale %}
<div class="alert alert-warning">Brak CALi w bazie.</div>
{% endif %}
"""

WIDOK_CALU = """
<div class="d-flex justify-content-between align-items-start mb-3">
    <div>
        <a href="/" class="btn btn-sm btn-outline-secondary">← Wróć</a>
        <h2 class="d-inline ms-2">{{ nazwa }}</h2>
    </div>
    <a href="/eksport_cal/{{ nazwa }}.xlsx" class="btn btn-success">⬇️ Pobierz Excel</a>
</div>

{% if info %}
<div class="card mb-3">
    <div class="card-body py-2">
        <div class="row small">
            {% if info.adres %}<div class="col-md-6">📍 {{ info.adres }}</div>{% endif %}
            {% if info.telefon %}<div class="col-md-3">📞 {{ info.telefon }}</div>{% endif %}
            {% if info.email %}<div class="col-md-3">✉️ <a href="mailto:{{ info.email }}">{{ info.email }}</a></div>{% endif %}
        </div>
        {% if info.opis %}<p class="text-muted small mt-1 mb-0">{{ info.opis }}</p>{% endif %}
    </div>
</div>
{% endif %}

{% if tydzien_od %}
<p class="text-muted">Tydzień: <strong>{{ tydzien_od }} – {{ tydzien_do }}</strong></p>
{% endif %}

<div class="mb-3">
    <a href="/cal/{{ nazwa }}" class="btn btn-sm {{ 'btn-primary' if not kategoria else 'btn-outline-primary' }}">Wszystkie</a>
    {% for k in kategorie %}
    <a href="/cal/{{ nazwa }}?kategoria={{ k }}"
       class="btn btn-sm {{ 'btn-primary' if kategoria == k else 'btn-outline-primary' }}">{{ k }}</a>
    {% endfor %}
</div>

{% for dzien, wydarzenia in dni.items() %}
<h4 class="day-header">{{ dzien|upper }}</h4>
{% for w in wydarzenia %}
<div class="event">
    <span class="time">{{ w.godzina_startu }}–{{ w.godzina_konca or '?' }}</span>
    <strong class="ms-2">{{ w.tytul }}</strong>
    <span class="badge bg-secondary badge-kat ms-2">{{ w.kategoria }}</span>
    {% if w.opis %}<div class="text-muted small ms-4">{{ w.opis }}</div>{% endif %}
</div>
{% endfor %}
{% endfor %}

{% if not dni %}
<div class="alert alert-info">Brak wydarzeń w tej kategorii.</div>
{% endif %}
"""

SZUKAJ = """
<h2 class="mb-3">Wydarzenia</h2>

<form method="get" action="/szukaj" class="filter-bar mb-4">
    <div class="row g-2 mb-3">
        <div class="col-md-6">
            <label>Szukaj (ignoruje polskie znaki)</label>
            <input class="form-control" name="q" value="{{ q or '' }}" placeholder="np. joga, angielski, angielski…">
        </div>
        <div class="col-md-3">
            <label>Dzień tygodnia</label>
            <select class="form-select" name="dzien">
                <option value="">— dowolny —</option>
                {% for d in dni %}
                <option value="{{ d }}" {{ 'selected' if d == dzien else '' }}>{{ d }}</option>
                {% endfor %}
            </select>
        </div>
        <div class="col-md-3">
            <label>Kategoria</label>
            <select class="form-select" name="kategoria">
                <option value="">— dowolna —</option>
                {% for k in kategorie %}
                <option value="{{ k }}" {{ 'selected' if k == kategoria else '' }}>{{ k }}</option>
                {% endfor %}
            </select>
        </div>
    </div>

    <label>Centra (zaznacz interesujące):</label>
    <div class="d-flex flex-wrap gap-2 mb-3">
        {% for c in cale_lista %}
        <label class="form-check-label border rounded px-2 py-1" style="cursor:pointer;">
            <input type="checkbox" name="cale" value="{{ c.nazwa }}" 
                   class="form-check-input me-1 js-cal-check"
                   {{ 'checked' if c.nazwa in cale_wybrane else '' }}>
            {{ c.nazwa }}
        </label>
        {% endfor %}
    </div>

    <div class="d-flex gap-2">
        <button type="submit" class="btn btn-primary">🔍 Szukaj</button>
        <button type="button" class="btn btn-outline-secondary" id="zapamietaj">⭐ Zapamiętaj wybrane</button>
        <button type="button" class="btn btn-outline-secondary" id="moje">⭐ Tylko moje</button>
        <a href="/szukaj" class="btn btn-outline-danger">✖ Wyczyść</a>
        <a href="/eksport_szukaj.xlsx?{{ query_string }}" class="btn btn-success ms-auto">⬇️ Excel (te wyniki)</a>
    </div>
</form>

<p class="text-muted">Znaleziono <strong>{{ wyniki|length }}</strong> wydarzeń{% if q %} dla „{{ q }}”{% endif %}.</p>

{% if wyniki %}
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
            <td>{{ w.godzina_startu }}–{{ w.godzina_konca or '?' }}</td>
            <td>
                <a href="/cal/{{ w.cal }}">{{ w.tytul }}</a>
                {% if w.data_start %}<span class="badge bg-info text-dark ms-1">{{ w.data_start }}</span>{% endif %}
            </td>
            <td><span class="badge bg-secondary">{{ w.kategoria }}</span></td>
        </tr>
    {% endfor %}
    </tbody>
</table>
{% else %}
<div class="alert alert-info">Brak wyników.</div>
{% endif %}

<script>
// Ładowanie zapamiętanych CALi
document.getElementById('moje').addEventListener('click', function() {
    const moje = JSON.parse(localStorage.getItem('moje_cale') || '[]');
    if (!moje.length) { alert('Nie masz jeszcze zapamiętanych CALi.'); return; }
    document.querySelectorAll('.js-cal-check').forEach(cb => {
        cb.checked = moje.includes(cb.value);
    });
});

document.getElementById('zapamietaj').addEventListener('click', function() {
    const zaznaczone = Array.from(document.querySelectorAll('.js-cal-check:checked')).map(cb => cb.value);
    if (!zaznaczone.length) { alert('Zaznacz najpierw co najmniej jedno centrum.'); return; }
    localStorage.setItem('moje_cale', JSON.stringify(zaznaczone));
    alert('Zapamiętano: ' + zaznaczone.length + ' CALi. Następnym razem kliknij "Tylko moje".');
});
</script>
"""


def _szukaj_wyniki(q=None, kategoria=None, dzien=None, cale_wybrane=None):
    """Wspólna funkcja: pobiera wydarzenia z bazy + filtruje po tekście (PL-aware)."""
    tydzien_od, tydzien_do = biezacy_tydzien()

    with get_connection() as conn:
        with conn.cursor(dictionary=True) as cur:
            sql = """
                SELECT c.nazwa AS cal, w.tytul, w.opis, w.kategoria,
                       w.dzien_tygodnia, w.godzina_startu, w.godzina_konca,
                       w.data_start
                FROM wydarzenia w
                JOIN cale c ON c.id = w.cal_id
                WHERE (w.data_start IS NULL OR w.data_start BETWEEN %s AND %s)
            """
            params = [tydzien_od, tydzien_do]
            if kategoria:
                sql += " AND w.kategoria = %s"
                params.append(kategoria)
            if dzien:
                sql += " AND w.dzien_tygodnia = %s"
                params.append(dzien)
            if cale_wybrane:
                placeholders = ",".join(["%s"] * len(cale_wybrane))
                sql += f" AND c.nazwa IN ({placeholders})"
                params.extend(cale_wybrane)
            sql += " ORDER BY FIELD(w.dzien_tygodnia, 'poniedziałek','wtorek','środa','czwartek','piątek','sobota','niedziela'), w.godzina_startu"
            cur.execute(sql, params)
            wyniki = cur.fetchall()

    if q:
        q_norm = norm_pl(q)
        wyniki = [w for w in wyniki
                  if q_norm in norm_pl(w.get("tytul", ""))
                  or q_norm in norm_pl(w.get("opis", ""))
                  or q_norm in norm_pl(w.get("kategoria", ""))
                  or q_norm in norm_pl(w.get("cal", ""))]

    for w in wyniki:
        w["godzina_startu"] = format_czas(w["godzina_startu"])
        w["godzina_konca"] = format_czas(w["godzina_konca"])

    return wyniki


# ============================================================
# Endpointy
# ============================================================
@app.route("/")
def index():
    with get_connection() as conn:
        with conn.cursor(dictionary=True) as cur:
            cur.execute("""
                SELECT c.nazwa, c.adres, c.email, c.telefon, c.www_url, c.opis,
                       COUNT(w.id) AS liczba_wydarzen
                FROM cale c
                LEFT JOIN wydarzenia w ON w.cal_id = c.id
                GROUP BY c.id
                ORDER BY c.nazwa
            """)
            cale = cur.fetchall()

    tresc = render_template_string(GLOWNA, cale=cale, kategorie=KATEGORIE)
    return render_template_string(BAZA, content=tresc, q=None)


@app.route("/cal/<nazwa>")
def widok_calu(nazwa):
    kategoria = request.args.get("kategoria") or None
    tydzien_od, tydzien_do = biezacy_tydzien()

    with get_connection() as conn:
        with conn.cursor(dictionary=True) as cur:
            cur.execute("SELECT * FROM cale WHERE nazwa = %s", (nazwa,))
            info = cur.fetchone()
            if not info:
                abort(404)
            cal_id = info["id"]

            sql = """
                SELECT tytul, opis, kategoria, dzien_tygodnia,
                       godzina_startu, godzina_konca
                FROM wydarzenia
                WHERE cal_id = %s
                  AND (data_start IS NULL OR data_start BETWEEN %s AND %s)
            """
            params = [cal_id, tydzien_od, tydzien_do]
            if kategoria:
                sql += " AND kategoria = %s"
                params.append(kategoria)
            sql += " ORDER BY FIELD(dzien_tygodnia, 'poniedziałek','wtorek','środa','czwartek','piątek','sobota','niedziela'), godzina_startu"
            cur.execute(sql, params)
            wydarzenia = cur.fetchall()

            cur.execute("""
                SELECT DISTINCT kategoria FROM wydarzenia
                WHERE cal_id = %s AND kategoria IS NOT NULL
                ORDER BY kategoria
            """, (cal_id,))
            kategorie = [r["kategoria"] for r in cur.fetchall()]

    dni = {}
    for w in wydarzenia:
        w["godzina_startu"] = format_czas(w["godzina_startu"])
        w["godzina_konca"] = format_czas(w["godzina_konca"])
        dni.setdefault(w["dzien_tygodnia"], []).append(w)

    dni = {d: dni[d] for d in DNI if d in dni}

    tresc = render_template_string(
        WIDOK_CALU,
        nazwa=nazwa, info=info, dni=dni, kategorie=kategorie,
        kategoria=kategoria, tydzien_od=tydzien_od, tydzien_do=tydzien_do,
    )
    return render_template_string(BAZA, content=tresc, q=None)


@app.route("/szukaj")
def szukaj():
    q = request.args.get("q", "").strip() or None
    kategoria = request.args.get("kategoria", "").strip() or None
    dzien = request.args.get("dzien", "").strip() or None
    cale_wybrane = [c.strip() for c in request.args.getlist("cale") if c.strip()]

    wyniki = _szukaj_wyniki(q, kategoria, dzien, cale_wybrane)

    with get_connection() as conn:
        with conn.cursor(dictionary=True) as cur:
            cur.execute("SELECT nazwa FROM cale ORDER BY nazwa")
            cale_lista = cur.fetchall()

    # query_string do eksportu
    qs = []
    if q: qs.append(f"q={q}")
    if kategoria: qs.append(f"kategoria={kategoria}")
    if dzien: qs.append(f"dzien={dzien}")
    for c in cale_wybrane:
        qs.append(f"cale={c}")
    query_string = "&".join(qs)

    tresc = render_template_string(
        SZUKAJ,
        q=q, kategoria=kategoria, dzien=dzien, cale_wybrane=cale_wybrane,
        wyniki=wyniki, dni=DNI, kategorie=KATEGORIE, cale_lista=cale_lista,
        query_string=query_string,
    )
    return render_template_string(BAZA, content=tresc, q=q)


@app.route("/eksport_cal/<nazwa>.xlsx")
def eksport_cal(nazwa):
    tydzien_od, tydzien_do = biezacy_tydzien()
    with get_connection() as conn:
        with conn.cursor(dictionary=True) as cur:
            cur.execute("SELECT id FROM cale WHERE nazwa = %s", (nazwa,))
            row = cur.fetchone()
            if not row:
                abort(404)
            cal_id = row["id"]

            cur.execute("""
                SELECT tytul, opis, kategoria, dzien_tygodnia,
                       godzina_startu, godzina_konca
                FROM wydarzenia
                WHERE cal_id = %s
                  AND (data_start IS NULL OR data_start BETWEEN %s AND %s)
                ORDER BY FIELD(dzien_tygodnia, 'poniedziałek','wtorek','środa','czwartek','piątek','sobota','niedziela'),
                         godzina_startu
            """, (cal_id, tydzien_od, tydzien_do))
            wydarzenia = cur.fetchall()

    return _xlsx(wydarzenia, f"{nazwa.replace(' ', '_')}_harmonogram.xlsx")


@app.route("/eksport_szukaj.xlsx")
def eksport_szukaj():
    q = request.args.get("q", "").strip() or None
    kategoria = request.args.get("kategoria", "").strip() or None
    dzien = request.args.get("dzien", "").strip() or None
    cale_wybrane = [c.strip() for c in request.args.getlist("cale") if c.strip()]

    wyniki = _szukaj_wyniki(q, kategoria, dzien, cale_wybrane)
    return _xlsx(wyniki, f"cal_wydarzenia_{date.today().isoformat()}.xlsx")


def _xlsx(wydarzenia, nazwa_pliku):
    wb = Workbook()
    ws = wb.active
    ws.title = "Wydarzenia"

    naglowki = ["CAL", "Dzień", "Godzina od", "Godzina do", "Tytuł", "Kategoria", "Opis"]
    ws.append(naglowki)
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="0D6EFD")
        cell.alignment = Alignment(horizontal="center")

    for w in wydarzenia:
        ws.append([
            w.get("cal", ""), w.get("dzien_tygodnia", ""),
            w.get("godzina_startu", ""), w.get("godzina_konca", ""),
            w.get("tytul", ""), w.get("kategoria", ""), w.get("opis", "") or "",
        ])

    for col, szer in zip("ABCDEFG", [22, 15, 12, 12, 45, 15, 60]):
        ws.column_dimensions[col].width = szer

    bufor = BytesIO()
    wb.save(bufor)
    bufor.seek(0)
    return send_file(
        bufor,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        as_attachment=True,
        download_name=nazwa_pliku,
    )


if __name__ == "__main__":
    print("🌐 http://127.0.0.1:5000")
    app.run(host="127.0.0.1", port=5000, debug=True)
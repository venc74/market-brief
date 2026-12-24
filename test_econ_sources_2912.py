"""
24.12.2026 (dates-2912, т. 5): бележката под карето в 15:05 — истинският източник на всяко число и на консенсуса / предишното (econ_actuals.sources_note), от редовете.
До 24.12 текстът беше неизменен („консенсус и предишно — календарът на Nasdaq …; молбите — фактът от Nasdaq“), а на 24.12 числото на молбите беше от FRED (ICSA),
консенсусът — от ForexFactory (пренесен от брифа на 23.12).

РЕАЛНО: tests/fixtures/dates_2912_briefs.json (карето от 24.12, календарите от 23.12 и 24.12); tests/fixtures/econ_preopen_2026-12-23.json (карето от 23.12);
        tests/fixtures/econ_actuals_2026-12.json (BLS — отговорът от 05.12,
        Nasdaq — 04.12, сутрешният календар на 04.12; бележката е във файла); FRED ICSA — преписан ръчно от fred.stlouisfed.org/series/ICSA на 24.12.2026.
СИНТЕТИЧНО — само там, където е казано. Без мрежа, без data/. Пускане: python test_econ_sources_2912.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, re, pathlib, datetime as dt, html as _h

ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import config  # noqa: E402
from src import econ_actuals as ea, econ_calendar as ec, render  # noqa: E402

FX = ROOT / "tests" / "fixtures"
briefs = json.loads((FX / "dates_2912_briefs.json").read_text(encoding="utf-8"))
A = json.loads((FX / "econ_actuals_2026-12.json").read_text(encoding="utf-8"))
ICSA = {"ICSA": [("2026-12-12", 181000.0), ("2026-12-19", 181000.0)]}

print("── 24.12 (РЕАЛНО): числото — FRED, консенсусът — ForexFactory от 23.12 ──")
m24 = next(d for d in briefs["brief_2026-12-24"]["week_calendar"]["days"] if d["date"] == "2026-12-24")["econ"]
r = ea.collect(dt.date(2026, 12, 24), "09:05", m24, fred_fn=lambda ids, d: ICSA)
note = ea.sources_note(r)
assert note == ("Източници — числата: FRED — Initial Jobless Claims; консенсус и предишно: ForexFactory, сутрешният календар, от 23.12; изданието на DoL не е достъпно "
                "за скрипт. Без AI."), note
assert "Nasdaq" not in note
old = ea.sources_note(briefs["preopen_2026-12-24"]["econ_today"])                   # записът от 24.12 — без източника на консенсуса
assert old == ("Източници — числата: FRED — Initial Jobless Claims; консенсус и предишно: календарът (сутрешният бриф); изданието на DoL не е достъпно за скрипт. Без AI."), old
print("  ", note)

print("── 04.12 (РЕАЛНО): числата — BLS, консенсусът — Nasdaq в 09:05 ──")
r4 = ea.collect(dt.date(2026, 12, 4), "09:05", A["morning"]["2026-12-04"]["econ"], calendar_fn=lambda d: ec.parse_econ(A["nasdaq"]["2026-12-04"], dt.date(2026, 12, 4)),
                bls_fn=lambda s: A["bls"])
n4 = ea.sources_note(r4)
assert n4 == "Източници — числата: BLS — Average Hourly Earnings, Nonfarm Payrolls, Unemployment Rate; консенсус и предишно: Nasdaq в 09:05. Без AI.", n4
assert all(x["cons_source"] == "Nasdaq в 09:05" for x in r4["released"] if x.get("consensus")), [x.get("cons_source") for x in r4["released"]]
print("  ", n4)

print("── смесено (РЕАЛЕН сутрешен календар от 23.12 + СИНТЕТИЧЕН свеж ред за New Home Sales) — всеки източник с имената си ──")
m23 = next(d for d in briefs["brief_2026-12-23"]["week_calendar"]["days"] if d["date"] == "2026-12-23")["econ"]
r23 = ea.collect(dt.date(2026, 12, 23), "11:00", m23, calendar_fn=lambda d: [{"time_ny": "10:00", "event": "New Home Sales", "actual": "562K", "consensus": "655K", "previous": "632K"}])
n23 = ea.sources_note(r23)
assert n23 == ("Източници — числата: Nasdaq — New Home Sales (без число: Core PCE Price Index, GDP, GDP Price Index, Core Durable Goods Orders, Durable Goods Orders "
               "— причината е на реда); консенсус и предишно: ForexFactory, сутрешният календар — Core PCE Price Index, GDP, GDP Price Index, "
               "Core Durable Goods Orders, Durable Goods Orders; Nasdaq в 11:00 — New Home Sales. Без AI."), n23
assert ea.sources_note({"released": [], "upcoming": []}) == "Източници — числата: още няма излезли. Без AI."
print("── 23.12 (РЕАЛНО — записаното каре, FRED без ключ в 15:05): без число ≠ „още няма“ ──")
p23 = json.loads((FX / "econ_preopen_2026-12-23.json").read_text(encoding="utf-8"))
et23 = p23.get("econ_today") or p23
n = ea.sources_note(et23)
assert n.startswith("Източници — числата: няма (без число: Core PCE Price Index, GDP, GDP Price Index, Core Durable Goods Orders, Durable Goods Orders — причината е на реда)"), n
print("  ", n)
print("  ✓")

print("── одитът: бележката под карето ──")
assert 'econ_sources_note(et)' in (ROOT / "templates" / "dashboard.html.j2").read_text(encoding="utf-8")
assert "молбите за помощ — фактът от Nasdaq" not in (ROOT / "templates" / "dashboard.html.j2").read_text(encoding="utf-8")
assert render.env.globals["econ_sources_note"] is ea.sources_note
print("  ✓")
print("OK: test_econ_sources_2912")

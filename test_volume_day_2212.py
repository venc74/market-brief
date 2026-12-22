"""
22.12.2026 (пакет 22.12, Е5): обемът в деня на тримесечния падеж / ребалансирането — етикет до обема на пробива (като при съкратената сесия), без промяна
на правилата. 18.12.2026 — CSCO 3.8× (GLB Momentum), LYV 1.8×.

Измерване 22.12 (Yahoo, дневен обем на универса 918, 250 сесии; само в коментара на config.VOLUME_DAY_*): тримесечен падеж — медианата 1.73–2.06× средния за 50
сесии; Russell 26.06 — 1.54×; месечен падеж — 0.98× (затова без етикет). Тук — календарът (sessions.volume_day) и местата, където етикетът излиза.
СИНТЕТИЧНО (означено): картата на CANSLIM в т. 2 (цена / pivot / обем), записите на книгите в т. 3 — само датите са реални.
Без мрежа, без data/. Пускане: python test_volume_day_2212.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, pathlib, datetime as dt
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
from src import sessions, setup_rules, backtest, render

print("── 1. календарът: тримесечният падеж (при празник — сесията преди него) и Russell; месечният — не ──")
d, got = dt.date(2026, 1, 1), []
while d <= dt.date(2026, 12, 31):
    v = sessions.volume_day(d)
    if v:
        got.append((d.isoformat(), v["kind"]))
    d += dt.timedelta(days=1)
assert got == [("2026-03-20", "quarter"), ("2026-06-18", "quarter"), ("2026-06-26", "russell"), ("2026-09-18", "quarter"), ("2026-12-18", "quarter")], got
assert sessions.volume_day("2026-11-20") is None and sessions.volume_day("2026-12-17") is None   # месечен падеж; обикновен ден
assert sessions.volume_day("2027-06-17") and sessions.volume_day("2027-06-18") is None           # 18.06.2027 — Juneteenth (петък) → четвъртък
print("  ✓ 2026: 20.03, 18.06 (19.06 — празник), 26.06 Russell, 18.09, 18.12; 20.11 (месечен) — без етикет")

print("── 2. картата: потвърден пробив с обем в деня на падежа → предупреждение до „купува се“ (СИНТЕТИЧНА карта) ──")
c = {"ticker": "TEST", "price": 102.0, "pivot": 100.0, "volume_ratio": 3.8, "struct_low": 96.0, "bar_date": "2026-12-18"}
s = setup_rules.classify_setup(c, dt.date(2026, 12, 21))
assert s["kind"] == "confirmed" and s["volume_day"]["kind"] == "quarter", s
assert "⚠ 18.12 е тримесечен падеж (опции и фючърси) и ребалансиране на индексите — тогава обемът е надут" in s["trigger_text"], s["trigger_text"]
s2 = setup_rules.classify_setup(dict(c, bar_date="2026-12-17"), dt.date(2026, 12, 18))
assert s2["kind"] == "confirmed" and "volume_day" not in s2 and "падеж" not in s2["trigger_text"]
s3 = setup_rules.classify_setup(dict(c, volume_ratio=1.2), dt.date(2026, 12, 21))                # без обем — правилото не се пипа
assert s3["kind"] == "no_volume" and "volume_day" not in s3
print("  ✓ „Потвърден пробив … купува се до $105.00. ⚠ 18.12 е тримесечен падеж …“; 17.12 — без; правилото (1.5×) — непроменено")

print("── 3. книгите и редът над секциите ──")
assert backtest.volume_day("2026-12-18") == "тримесечен падеж" and backtest.volume_day("2026-06-26") == "Russell"
assert backtest.volume_day("2026-12-17") is None and backtest.volume_day(None) is None
assert render.volume_day_prev("2026-12-21") == {"date": "2026-12-18", "kind": "quarter", "text": config.VOLUME_DAY_TEXT["quarter"]}
assert render.volume_day_prev("2026-12-22") is None and render.volume_day_prev(None) is None
print("  ✓ GLB книга „3.8× · тримесечен падеж — обемът е надут“ (CSCO 18.12); бриф 21.12 — „⚠ Последната сесия (18.12) беше тримесечен падеж …“")
print("OK")

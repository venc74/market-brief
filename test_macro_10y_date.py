"""
23.12.2026 (пакет 28.12, Г1): 10-годишната доходност в „Макро бриф“ — от завършените сесии, с датата на стойността, когато не е от сесията на брифа.
РЕАЛНО: tests/fixtures/tnx_2026-12-23.json — Yahoo ^TNX (без бар за 22.12; 23.12 — частичен) и преизчисленият бриф в 15:05 на 23.12 („10Y 5.02%“ без дата).
СИНТЕТИЧНО (означено): т. 3 — стойност от сесията на брифа (без етикет) и VIX с по-нова дата.
Пускане: python test_macro_10y_date.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib, datetime as dt
import pandas as pd
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
from src import macro_layer, macro_template

FX = json.loads((ROOT / "tests" / "fixtures" / "tnx_2026-12-23.json").read_text(encoding="utf-8"))
S = pd.Series([v for _, v in FX["tnx"]], index=pd.to_datetime([d for d, _ in FX["tnx"]]))

print("── 1. РЕАЛНО: в 15:05 на 23.12 — само завършените сесии (22.12 липсва в Yahoo) ──")
y = macro_layer.yield_signal(S, dt.date(2026, 12, 23))
assert (y["value"], y["bar_date"], y["chg_1d_date"]) == (5.01, "2026-12-21", "2026-12-21"), y
assert FX["global_signals"]["US10Y"]["value"] == 5.02                              # живото в 15:05 — частичната стойност за 23.12
print("   ", y)

print("── 2. РЕАЛНО: макро редът — „10Y 5.01% (към 21.12)“ вместо „10Y 5.02%“ без дата ──")
before = "".join(p[0] for p in FX["lines_1505"])
assert before == "VIX 17.26 (−2.2%) · 10Y 5.02% (+12.5 б.п. за 5 сесии)", before
g = {"VIX": {k: v for k, v in FX["global_signals"]["VIX"].items() if k != "bar_date"}, "US10Y": y}
after = "".join(p[0] for p in macro_template.lines(FX["market_day"], None, {"global_signals": g}, today="2026-12-23")[-1])
assert after == "VIX 17.26 (−2.2%) · 10Y 5.01% (към 21.12) (+15.1 б.п. за 5 сесии)", after   # = сутрешният бриф (5.01, +15.1)
print("    преди:", before, "\n    след: ", after)

print("── 3. СИНТЕТИЧНО: стойност от сесията на брифа — без етикет; VIX с по-нова дата — с етикет ──")
y24 = macro_layer.yield_signal(S, dt.date(2026, 12, 24))
assert y24["bar_date"] == "2026-12-23"
md = dict(FX["market_day"], as_of="2026-12-23")
ln = "".join(p[0] for p in macro_template.lines(md, None, {"global_signals": {"US10Y": y24, "VIX": {"value": 17.0, "bar_date": "2026-12-24"}}}, today="2026-12-24")[-1])
assert ln.startswith("VIX 17.00 (към 24.12) · 10Y ") and "към 23.12" not in ln, ln
assert macro_layer.yield_signal(S.iloc[:3], dt.date(2026, 12, 23)) == {} and macro_layer.yield_signal(None) == {}
print("   ", ln)
print("OK")

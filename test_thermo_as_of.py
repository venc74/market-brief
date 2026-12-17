"""
17.12.2026 (пакет 17.12, А2): всяка карта в термометъра показва датата на стойността си. На 16.12 Yahoo не обнови дневния бар за 15.12: VIX, MOVE, VIX TS, breadth и RSP
бяха от 14.12 без етикет, а P/C, 2Y/10Y, SOFR и OAS — пресни. Сега: VIX, VIX TS и breadth записват as_of (датата на последния бар); thermometer.as_of_notes — „към ДД.ММ“,
а дневен уред от бари на Yahoo (config.THERMO_DAILY_BAR_NAMES), по-стар от последната сесия преди брифа — жълто „⚠ стойността е от 14.12 — последната сесия е 15.12“.

РЕАЛНО: tests/fixtures/thermo_stale_2026-12-15_16.json (термометрите от 15.12 и 16.12), tests/fixtures/ohlc_*.csv (бари на Yahoo, за breadth).
СИНТЕТИЧНО (означено): т. 2 — подмененият yf (VIX, VIX9D, VIX3M) и универсът; т. 3 — рамката на страницата (tests/fixtures/brief_2026-10-19.json).
Пускане: python test_thermo_as_of.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib, tempfile, io, contextlib
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import numpy as np, pandas as pd
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_asof_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import thermometer as th, render

FX = json.loads((ROOT / "tests" / "fixtures" / "thermo_stale_2026-12-15_16.json").read_text(encoding="utf-8"))

print("── 1. РЕАЛНО: 16.12 — MOVE и RSP от 14.12, OAS / SOFR / 2Y10Y — обичайното закъснение ──")
n16 = {i["name"]: i.get("as_of_note") for i in th.as_of_notes(FX["t16"]["indicators"], "2026-12-16")}
STALE = {"text": "⚠ стойността е от 14.12 — последната сесия е 15.12 (дневният бар не е обновен)", "stale": True}
assert n16["MOVE (Bond Vol)"] == STALE and n16["RSP спрямо SPY (широчина)"] == STALE, n16
assert n16["2Y/10Y спред"] == {"text": "към 15.12", "stale": False} and n16["HY / IG OAS (кредитни спредове)"] == {"text": "към 14.12", "stale": False}
assert n16["SOFR − IORB (финансиране)"] == {"text": "към 14.12", "stale": False} and n16["SPY тренд"] is None        # скрит — без бележка (А1 казва „без данни“)
n15 = {i["name"]: i.get("as_of_note") for i in th.as_of_notes(FX["t15"]["indicators"], "2026-12-15")}
assert n15["MOVE (Bond Vol)"] == {"text": "към 14.12", "stale": False} and n15["SPY тренд"] == {"text": "към 14.12", "stale": False}
assert all("as_of_note" not in i for i in FX["t16"]["indicators"])                  # входът не се мени
print("  ✓ 16.12: MOVE, RSP — „⚠ стойността е от 14.12 — последната сесия е 15.12“; 15.12 — „към 14.12“")

print("── 2. СИНТЕТИЧНО (подменен Yahoo): VIX, VIX TS и breadth записват датата на последния бар ──")
REAL = {t: pd.read_csv(ROOT / "tests" / "fixtures" / f"ohlc_{t}.csv", index_col=0, parse_dates=True) for t in ("AMD", "TWLO", "EXEL", "LNTH", "SPY")}
last = REAL["SPY"].index[-1].date().isoformat()
class _T:
    def __init__(self, s): self.s = s
    def history(self, **k):
        return REAL["SPY"][["Close"]].iloc[-25:] * (0.03 if self.s != "^VIX3M" else 0.035)
th.yf = type("Y", (), {"Ticker": _T, "download": staticmethod(lambda batch, **k: pd.concat({t: REAL[t] for t in batch}, axis=1))})
th._sessions.cut_today = lambda df: df
th._is_stale = lambda d: False
th.build_universe = th.day_universe = lambda *a, **k: list(REAL)
th.time.sleep = lambda s: None
config.BREADTH_MIN_VALID_TICKERS = 1
with contextlib.redirect_stdout(io.StringIO()):
    v, ts, br = th.vix_level(), th.vix_term_structure(), th.market_breadth()
assert v["as_of"] == ts["as_of"] == br["as_of"] == last, (v.get("as_of"), ts.get("as_of"), br.get("as_of"), last)
print(f"  ✓ as_of = {last} (последният бар на fixture-а) за VIX, VIX TS и breadth")

print("── 3. СИНТЕТИЧНО (рамка): картата на страницата ──")
fr = json.loads((ROOT / "tests" / "fixtures" / "brief_2026-10-19.json").read_text(encoding="utf-8"))
fr["date"] = "2026-12-16"
fr["thermometer"] = dict(fr["thermometer"], indicators=copy.deepcopy(FX["t16"]["indicators"]))
html = render.render_dashboard(fr, publish=False)
assert "⚠ стойността е от 14.12 — последната сесия е 15.12 (дневният бар не е обновен)" in html and "към 15.12" in html
print("  ✓ жълтият ред и „към ДД.ММ“ — на картите")
print("ВСИЧКО МИНА")

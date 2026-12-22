"""
22.12.2026 (пакет 22.12, Е2): движението за деня и за 5 сесии — по суровата цена; коригираната (с дивидентите) — само за RS, с етикет. На 18.12 (ex-дивидент
на SPY $2.337) секторната карта и макрото казваха SPY +1.48% (коригирано), а груповото движение — +1.15% (по цената); за 5 сесии +3.5% / +3.1%.

РЕАЛНО: tests/fixtures/spy_dividend_2026-12-18.json — дневните бари на SPY / RSP / QQQ от Yahoo (Close, Adj Close, Dividends), свалени на 22.12.
СИНТЕТИЧНО (означено): секторите в sector_board (11 ETF-а с цената на SPY) — само за да мине таблицата; distribution days — изкуствен спад в ден на дивидент.
Без мрежа, без data/. Пускане: python test_spy_dividend_2212.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import pandas as pd
import config
from src import sector_layer as sl, macro_template as mt, entry_timing as et

FX = json.loads((ROOT / "tests" / "fixtures" / "spy_dividend_2026-12-18.json").read_text())
ix = pd.to_datetime(FX["dates"])
frame = lambda k: pd.DataFrame({s: FX[k][s] for s in ("SPY", "RSP", "QQQ")}, index=ix)
close, adj, divs = frame("Close"), frame("Adj Close"), frame("Dividends")

print("── 1. РЕАЛНО: SPY 18.12 — по цената и с дивидента ──")
dv = sl.dividend_note(divs, "SPY", close["SPY"], adj["SPY"])
assert dv["date"] == "2026-12-18" and dv["amount"] == 2.337 and dv["last_day"] and dv["chg_1d_total_pct"] == 1.48 and dv["chg_5d_total_pct"] == 3.47, dv
raw1 = round((close["SPY"].iloc[-1] / close["SPY"].iloc[-2] - 1) * 100, 2)
assert raw1 == 1.15 and sl._chg_n(close["SPY"], 5) == 3.13
assert sl.div_label(dv) == "ex-дивидент $2.34 на 18.12 — с него +1.48%" and sl.div_label(dv, "5d").endswith("с него +3.47%")
assert sl.dividend_note(divs, "QQQ", close["QQQ"], adj["QQQ"]) is None                          # QQQ — без дивидент в тези 5 сесии
print(f"  ✓ по цената +{raw1}% (5 сесии +3.13%); с дивидента +1.48% (+3.47%) — само в етикета")

print("── 2. денят на пазара и макрото — по цената, с етикета ──")
dl = lambda syms: close[[s for s in syms if s in close.columns]]
day = sl.market_day({"as_of": "2026-12-18", "sectors": []}, download=dl)
assert day["indexes"]["SPY"]["chg_1d_pct"] == 1.15, day
day["indexes"]["SPY"]["div"] = dv                                                             # production: от „Dividends“ (download=None)
s0 = mt.sentences(day, {}, {})[0]
assert s0.startswith("На 18.12 SPY +1.15% (ex-дивидент $2.34 на 18.12 — с него +1.48%), QQQ +1.57% за сесията"), s0
ln = [x for x in mt.lines(day, {}, {}) if isinstance(x, list) and x and x[0][0] == "SPY "][0]
assert "".join(t for t, _ in ln).startswith("SPY +1.15% (ex-дивидент $2.34 на 18.12 — с него +1.48%)"), ln
print("  ✓ „На 18.12 SPY +1.15% (ex-дивидент $2.34 на 18.12 — с него +1.48%)“ (до 22.12 — „SPY +1.48%“)")

print("── 3. секторната карта — денят и седмицата по цената, RS по коригираната (СИНТЕТИЧНИ сектори) ──")
etf_raw = pd.concat([close["SPY"].rename(e) for e in config.SECTOR_BOARD_ETFS] + [close["SPY"].rename(e) for e in config.SUBSECTOR_ETFS] + [close["SPY"], close["RSP"]], axis=1)
etf_adj = pd.concat([adj["SPY"].rename(e) for e in config.SECTOR_BOARD_ETFS] + [adj["SPY"].rename(e) for e in config.SUBSECTOR_ETFS] + [adj["SPY"], adj["RSP"]], axis=1)
long_ix = pd.bdate_range(end=ix[-1], periods=130)
pad = lambda f: f.reindex(long_ix).bfill()
board = sl.sector_board(download=lambda syms: pad(etf_adj)[syms], download_raw=lambda syms: pad(etf_raw)[syms], earnings_fn=lambda *a: {}, today=pd.Timestamp("2026-12-21").date())
assert board["spy_1d_pct"] == 1.15 and board["spy_5d_pct"] == 3.13, (board.get("spy_1d_pct"), board.get("spy_5d_pct"))
assert all(r["chg_1d_pct"] == 1.15 for r in board["sectors"]) and all(r["rs_4w"] == 0 for r in board["sectors"])
print("  ✓ SPY ден +1.15%, 5 сесии +3.13%; „Днес“ на секторите — по цената; RS — по коригираните (0 за копията на SPY)")

print("── 4. distribution days — по коригираната; в ден на дивидент — етикет (СИНТЕТИЧЕН спад) ──")
c = pd.Series([100.0] * 30 + [99.5]); v = pd.Series([1.0] * 30 + [2.0]); d = pd.Series([0.0] * 30 + [2.3])
w = et.dd_window(c, v, 25, divs=d)
assert w["last"]["dd"] and w["last"]["div"]
assert "−0.50% с дивидента" in et.dd_change_text({"SPY": w}).replace("-", "−") or "-0.50% с дивидента" in et.dd_change_text({"SPY": w}), et.dd_change_text({"SPY": w})
assert "div" not in et.dd_window(c, v, 25)["last"]
print("  ✓ „+1 (−0.50% с дивидента (ex-дивидент) при по-висок обем)“")
print("OK")

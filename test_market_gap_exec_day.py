"""
17.12.2026 (пакет 17.12, В1): „ден на пазарен гап“ — едно определение във всички книги: денят на ИЗПЪЛНЕНИЕТО (fill_exec_date, иначе fill_date).
РЕАЛНО: tests/fixtures/market_gap_books_2026-12-17.json — 15-те записа с етикета към 17.12 (NDAQ / USFD с вход 01.12 / 27.11 при гап 25.11, LIVN — 30.11 при гап 23.11 …).
Дните с гап — 23.11 и 25.11 с числата от етикетите (QQQ / SPY по отварянето).
Пускане: python test_market_gap_exec_day.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib, tempfile, io, contextlib
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_mg_exec_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import backtest as bt
bt._TRACKER_PATH = config.DATA_DIR / "backtest_tracker.json"
FX = json.loads((ROOT / "tests" / "fixtures" / "market_gap_books_2026-12-17.json").read_text(encoding="utf-8"))["records"]
bt._TRACKER_PATH.write_text(json.dumps(FX), encoding="utf-8")
gaps = {"2026-11-23": {"gap": True, "qqq": 7.81, "spy": 5.0}, "2026-11-25": {"gap": True, "qqq": -3.29, "spy": -2.17}}
for d in ("2026-11-20", "2026-11-24", "2026-11-27", "2026-11-30", "2026-12-01"):
    gaps[d] = {"gap": False}
with contextlib.redirect_stdout(io.StringIO()):
    res = bt.apply_market_gap_labels(gaps=gaps)
tr = json.loads(bt._TRACKER_PATH.read_text(encoding="utf-8"))
left = sorted(k for k, r in tr.items() if r.get("market_gap"))
assert left == sorted(["GKOS_2026-11-20_qm", "WMG_2026-11-23_buystop", "COST_2026-11-23_gwh", "SN_2026-11-25_buystop", "AHR_2026-11-25_gwh", "GHC_2026-11-25_gwh",
                       "TNL_2026-11-25_gwh"]), left
assert res["removed"] == 8
for k in ("NDAQ_2026-11-25_buystop", "USFD_2026-11-25_buystop", "LIVN_2026-11-24_qm", "MAR_2026-11-24_gwh", "GME_2026-11-23_qm"):
    assert not tr[k].get("market_gap"), k
assert bt.market_gap_dates({"fill_date": "2026-11-20", "fill_exec_date": "2026-11-23", "entry_date": "2026-11-23", "signal_date": "2026-11-20"}) == ["2026-11-23"]
assert bt.market_gap_dates({"entry_date": "2026-11-23"}) == []
print(f"  ✓ 15 → 7 етикета (входът в деня на гапа); падат NDAQ, USFD, LIVN, MAR, GME (без вход) …")
print("ВСИЧКО МИНА")

"""
19.12.2026 (пакет 19.12, А1): книгата по Уиш след застоялия ден — както върви НА ЖИВО, не по части.
Пакет 17.12 мина тестовете си, а на 18.12 YUM беше два пъти, LSCC липсваше. Причините:
  1) ранната резолюция (resolve_positions_only) минава преди ingest-а и даде на фантома числата на оригинала; защитата махаше само запис без цена;
  2) наваксването гледаше само предишния бриф — 15.12 беше „пропусната“ единствено на 17.12, а кодът тръгна на 18.12;
Тестът пуска истинския ред: ранна резолюция → сигналите → update_backtest_tracker, върху записите от 18.12.

РЕАЛНО: tests/fixtures/books_repair_2026-12-18.json (записите на YUM след брифа от 18.12, откъси от брифовете 14–18.12, дневни бари на Yahoo до 18.12),
tests/fixtures/ohlc_LSCC_2026-12-16.csv. СИНТЕТИЧНО (означено): т. 4 — двоен вход.
Пускане: python test_books_repair_1912.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib, tempfile, io, contextlib, datetime as dt
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import pandas as pd
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_repair_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import backtest as bt, glb_screener as gs, bar_freshness as bfm
bt._TRACKER_PATH = config.DATA_DIR / "backtest_tracker.json"
FX = json.loads((ROOT / "tests" / "fixtures" / "books_repair_2026-12-18.json").read_text(encoding="utf-8"))
GWH = bt.CATEGORY_GLB_WISH_HIGH
q = lambda: contextlib.redirect_stdout(io.StringIO())
for b in FX["briefs"]:
    (config.DATA_DIR / f"{b['date']}.json").write_text(json.dumps(b, ensure_ascii=False), encoding="utf-8")
B = FX["bars"]
idx = pd.to_datetime(B["dates"])


def fake_download(tickers, **kw):
    ts = [tickers] if isinstance(tickers, str) else list(tickers)
    cols = {(c, t): B[t][c] for c in ("Open", "High", "Low", "Close", "Volume") for t in ts if t in B}
    df = pd.DataFrame(cols, index=idx)
    return df[df.index >= pd.Timestamp(kw.get("start") or "2000-01-01")]


class _Day(dt.date):
    @classmethod
    def today(cls):
        return cls(2026, 12, 21)


bt.yf = type("Y", (), {"download": staticmethod(fake_download)})
_real_dt = bt.dt
bt.dt = type("D", (), {**{k: getattr(_real_dt, k) for k in ("timedelta", "datetime", "timezone")}, "date": _Day})

print("── 1. РЕАЛНО: непокритите сесии към 21.12 ──")
assert bfm.uncovered_sessions("2026-12-21") == ["2026-12-15"] and bfm.uncovered_sessions("2026-12-18") == ["2026-12-15"]
assert bfm.uncovered_sessions("2026-12-16") == []                                       # 16.12 (застоял): бриф за 15.12 още няма как да има — последната сесия не се брои
assert bfm.missed_sessions(FX["briefs"][-1], "2026-12-21") == []                        # старото правило (само предишният бриф) вече не я вижда
assert bfm.uncovered_sessions("2026-12-21", briefs=[]) == []                            # без история — нищо
print("  ✓ [15.12]; по предишния бриф — []")

print("── 2. РЕАЛНО: истинският ред на пускането — ранна резолюция, после ingest ──")
assert sorted(FX["tracker18"]) == ["YUM_2026-12-15_gwh", "YUM_2026-12-16_gwh"] and all(r["status"] == "line_exit" for r in FX["tracker18"].values())
assert bt.duplicate_signals(FX["tracker18"]) == ["YUM 14.12 (glb_wish_high, сигнал) ×2"]           # предпазителят вижда точно живото състояние от 18.12
bt._TRACKER_PATH.write_text(json.dumps(FX["tracker18"], ensure_ascii=False), encoding="utf-8")
h = pd.read_csv(ROOT / "tests" / "fixtures" / "ohlc_LSCC_2026-12-16.csv", comment="#", index_col=0, parse_dates=True)
with q():
    bt.resolve_positions_only()
    sig = [{"ticker": "LSCC", **x} for x in gs.catchup_signals(h, bfm.uncovered_sessions("2026-12-21"), kind="high")]
    bt.update_backtest_tracker([], "2026-12-21", [], "Offensive", [], [], sig, today_context={"hy_oas": {"value": 9.99}})
tr = json.loads(bt._TRACKER_PATH.read_text(encoding="utf-8"))
assert sorted(tr) == ["LSCC_2026-12-16_gwh", "YUM_2026-12-15_gwh"], sorted(tr)
y, l = tr["YUM_2026-12-15_gwh"], tr["LSCC_2026-12-16_gwh"]
assert (y["status"], y["return_pct"], y["return_pct_exec"]) == ("line_exit", -1.23, -3.49) and y["phantom_removed"] == [{"key": "YUM_2026-12-16_gwh", "status": "line_exit", "entry_date": "2026-12-16"}]
assert (l["signal_date"], l["fill_date"], l["fill_price"], l["fill_exec_date"], l["fill_exec_price"]) == ("2026-12-15", "2026-12-15", 157.19, "2026-12-16", 164.44), l
assert l["status"] == "open" and l["last_close"] == 185.09 and l["current_return_pct"] == 17.75, (l["status"], l["last_close"], l["current_return_pct"])     # с цените още в същото пускане
assert l["regime"] == "Defensive" and l["hy_oas"]["value"] == 3.85                     # режимът и HY OAS — от брифа на 16.12, не от днешния (Offensive / 9.99)
assert bt.duplicate_signals() == []
print("  ✓ YUM — един запис (−3.49% exec), LSCC 16.12 — 157.19, изпълнение 164.44, +17.75%")

print("── 3. РЕАЛНО: второ пускане не добавя и не връща нищо ──")
with q():
    bt._RESOLVED_THIS_RUN = None
    bt.resolve_positions_only()
    bt.update_backtest_tracker([], "2026-12-21", [], "Defensive", [], [], sig)
    s = bt.get_glb_wish_summary(GWH)
assert sorted(json.loads(bt._TRACKER_PATH.read_text(encoding="utf-8"))) == ["LSCC_2026-12-16_gwh", "YUM_2026-12-15_gwh"]
assert s["records"] == 2 and not any(r["ticker"] == "YUM" for r in (s.get("first_breakout") or {}).get("repeats") or [])
print("  ✓ 2 записа; YUM не е сред повторните")

print("── 4. СИНТЕТИЧНО: предпазителят — два входа в един ден; отбелязан дубликат не се брои ──")
two = {"A": {"ticker": "X", "category": "qm_breakout", "fill_date": "2026-12-10"}, "B": {"ticker": "X", "category": "qm_breakout", "fill_date": "2026-12-10"}}
assert bt.duplicate_signals(two) == ["X 10.12 (qm_breakout, вход) ×2"]
two["B"]["duplicate_of"] = "A"
assert bt.duplicate_signals(two) == []
from src import health_monitor as hm
bt._TRACKER_PATH.write_text(json.dumps(FX["tracker18"], ensure_ascii=False), encoding="utf-8")
src = (ROOT / "src" / "health_monitor.py").read_text(encoding="utf-8")
assert "books_duplicates" in src and "backtest.duplicate_signals()" in src
print("  ✓ банер „двоен запис в книгите“")

print("ВСИЧКО МИНА")

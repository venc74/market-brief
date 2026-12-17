"""
17.12.2026 (пакет 17.12, А6): наваксване в книгите, когато дневният бар се появи със закъснение (16.12 нямаше бара за 15.12; на 17.12 се появи).
  1) фантомът „YUM · 14.12 · № 2 (първият 14.12) · чака първата цена“ — снимката от 16.12 повтори сигнала от 14.12, а записът от 15.12 вече беше затворен → втори запис;
     сега: същият сигнал (тикър, книга, ден на сигнала) не прави втори запис (backtest.same_signal_record), фантомът без цена се маха (drop_same_signal_phantoms),
     „повторни“ се броят по различен сигнал (repeat_marks);
  2) YUM с вход 15.12 на 16.12 — „отворен“ без цена на входа → „вход 15.12 — чака данни“, извън броя (awaiting_data, обобщението — "awaiting");
  3) пробивът на LSCC от 15.12 липсваше — книгата записваше само пробив на последния цял бар; сега пропуснатите сесии (bar_freshness.missed_sessions) се проверяват
     (glb_screener.catchup_signals) и пробивът влиза със своя вход (16.12) и бележка „наваксан“.

РЕАЛНО: tests/fixtures/books_catchup_yum_2026-12.json (записите на YUM след 16.12 и 17.12, сигналът в снимката от 16.12), tests/fixtures/ohlc_LSCC_2026-12-16.csv (бари на Yahoo).
СИНТЕТИЧНО (означено): т. 2 — временният tracker само със записа на YUM; т. 4 — предишният бриф като {date, bar_freshness}.
Пускане: python test_books_catchup.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib, tempfile, io, contextlib
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import pandas as pd
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_catchup_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import backtest as bt, glb_screener as gs, bar_freshness as bfm
bt._TRACKER_PATH = config.DATA_DIR / "backtest_tracker.json"
q = lambda: contextlib.redirect_stdout(io.StringIO())
FX = json.loads((ROOT / "tests" / "fixtures" / "books_catchup_yum_2026-12.json").read_text(encoding="utf-8"))
GWH = bt.CATEGORY_GLB_WISH_HIGH

print("── 1. РЕАЛНО: фантомът YUM 16.12 ──")
t17 = copy.deepcopy(FX["tracker17"])
assert sorted(t17) == ["YUM_2026-12-15_gwh", "YUM_2026-12-16_gwh"]
assert len(bt.repeat_marks(list(t17.values()))) == 0                                   # същият сигнал — не е „№ 2“
with q():
    assert bt.drop_same_signal_phantoms(t17) == ["YUM_2026-12-16_gwh"] and list(t17) == ["YUM_2026-12-15_gwh"]
    bt._ingest_glb_wish_list(t17, "2026-12-16", FX["wish_high16"], "Defensive", GWH)    # снимката от 16.12 отново — не се записва
assert list(t17) == ["YUM_2026-12-15_gwh"]
assert bt.same_signal_record(t17, "YUM", "2026-12-14", GWH) == "YUM_2026-12-15_gwh" and bt.same_signal_record(t17, "YUM", "2026-12-15", GWH) is None
print("  ✓ махнат; снимката от 16.12 не го записва наново; „повторни“ — 0")

print("── 2. РЕАЛНО: 16.12 — YUM с вход 15.12 „чака данни“, извън отворените ──")
y16 = FX["tracker16"]["YUM_2026-12-15_gwh"]
assert y16["status"] == "open" and y16["fill_exec_price"] is None and y16["last_close_date"] == "2026-12-14" and bt.awaiting_data(y16, "2026-12-16")
assert not bt.awaiting_data(y16, "2026-12-15")                                        # входът днес (по отварянето след брифа) — обичайното „чака първата цена“
assert not bt.awaiting_data(FX["tracker17"]["YUM_2026-12-15_gwh"], "2026-12-17")
t16 = copy.deepcopy(FX["tracker16"]); t16["YUM_2026-12-15_gwh"]["awaiting_data"] = True     # белегът, който резолюцията на 16.12 слага
bt._TRACKER_PATH.write_text(json.dumps(t16), encoding="utf-8")
with q():
    s = bt.get_glb_wish_summary(GWH)
assert s["awaiting"] == [{"ticker": "YUM", "entry_date": "2026-12-15"}] and s["open"] == 0 and s["records"] == 0, (s["awaiting"], s["open"], s["records"])
print("  ✓ „YUM — вход 15.12, чака данни (извън броя)“; отворени 0")

print("── 3. РЕАЛНО (бари): LSCC — пробивът на 15.12 се наваксва на 17.12 ──")
h = pd.read_csv(ROOT / "tests" / "fixtures" / "ohlc_LSCC_2026-12-16.csv", comment="#", index_col=0, parse_dates=True)
with q():
    assert gs.wish_signal(h, "2026-12-17", kind="high") is None                     # последният цял бар (16.12) не е свеж пробив
    c = gs.catchup_signals(h, ["2026-12-15"], kind="high")
assert len(c) == 1 and c[0]["signal_date"] == "2026-12-15" and c[0]["catchup_entry_date"] == "2026-12-16" and c[0]["close"] == 157.19 and c[0]["line"] == 157.01, c
tr = {}
with q():
    bt._ingest_glb_wish_list(tr, "2026-12-17", [{"ticker": "LSCC", **c[0]}], "Defensive", GWH)
assert list(tr) == ["LSCC_2026-12-16_gwh"] and tr["LSCC_2026-12-16_gwh"]["entry_date"] == "2026-12-16"
assert tr["LSCC_2026-12-16_gwh"]["catchup"]["note"] == "пробив на 15.12 — бар, който брифът от 16.12 нямаше (наваксан)"
print("  ✓ LSCC_2026-12-16_gwh — сигнал 15.12, вход 16.12, „наваксан“")

print("── 4. СИНТЕТИЧНО (предишният бриф): пропуснатите сесии ──")
assert bfm.missed_sessions({"date": "2026-12-16", "bar_freshness": {"ok": False, "data_from": "2026-12-14"}}, "2026-12-17") == ["2026-12-15"]
assert bfm.missed_sessions({"date": "2026-12-15"}, "2026-12-16", "2026-12-14") == []
assert bfm.missed_sessions({"date": "2026-12-11"}, "2026-12-14") == []
print("  ✓ 17.12 → [15.12]; 16.12 (застоял) и обикновен понеделник → []")
print("── 5. РЕАЛНО (бари SPY / QQQ): пропуснатата сесия в distribution days и в макрото ──")
from src import entry_timing as et, macro_template as mt, sector_layer as sl
SQ = json.loads((ROOT / "tests" / "fixtures" / "spy_qqq_2026-12-16.json").read_text(encoding="utf-8"))
ser = lambda s, k: pd.Series(SQ[s][k], index=pd.to_datetime(SQ[s]["dates"]))
ch = {s: et.dd_window(ser(s, "close"), ser(s, "volume"), config.DISTRIBUTION_DAYS_LOOKBACK, missed=["2026-12-15"]) for s in ("SPY", "QQQ")}
assert ch["SPY"]["count"] == 9 and ch["SPY"]["missed"][0] == {"date": "2026-12-15", "pct": -1.27, "vol_up": True, "dd": True, "dropped": None}
txt = et.dd_change_text(ch)
assert txt.startswith("SPY 15.12 (пропусната сесия — брифът след нея нямаше бара): +1 (-1.27% при по-висок обем); 16.12: без промяна") and "QQQ 15.12" in txt, txt
assert "missed" not in et.dd_window(ser("SPY", "close"), ser("SPY", "volume"), config.DISTRIBUTION_DAYS_LOOKBACK)       # обикновен ден — както досега
closes = pd.DataFrame({s: ser(s, "close") for s in ("SPY", "QQQ")})
md = sl.market_day({"sectors": []}, download=lambda syms: closes, missed=["2026-12-15"])
assert md["missed"] == [{"date": "2026-12-15", "indexes": {"SPY": -1.27, "QQQ": -0.83}}], md.get("missed")
ln = ["".join(p[0] for p in l) for l in mt.lines(md, None, None, "2026-12-17")]
assert ln[0] == "Вчера (16.12)" and ln[1] == "Пропусната сесия (15.12, вторник — предишният бриф нямаше бара): SPY −1.27% · QQQ −0.83%", ln[:3]
print(f"  ✓ DD: «{txt[:95]}…»; макро: «{ln[1]}»")
print("ВСИЧКО МИНА")

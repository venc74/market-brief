"""
23.11.2026 (пакет 23.11, т. 4): ден на пазарен гап — NQ ≥ ±3% или ES ≥ ±2% в 08:55 Ню Йорк (фючърсите в карето преди отварянето спрямо 16:00 на предишната сесия). Тогава: етикет в EP,
„Нови днес“ и книгите; EP гапът без собствена новина / 8-K — „пазарен ход“, не индивидуален сетъп; записите в книгите с вход или сигнал в такъв ден — етикет и статистиката с и без тях.

РЕАЛНО: tests/fixtures/market_gap_2026-11-23.json — карето от 23.11 (NQ +5.08%, ES +3.40%; 10 гапа с 8-K и заглавията) и фючърсите от всички карета 13.11–23.11;
tests/fixtures/gw_book_2026-11-23.json — записите на „GLB по Уиш“. СИНТЕТИЧНО (означено): датите на вход 23.11 върху два реални записа (книгите се резолвират на следващата сутрин).
Пускане: python run_tests.py test_market_gap
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, re, io, contextlib, pathlib, tempfile
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_mgap_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import market_gap as mg, backtest, render, preopen
backtest._TRACKER_PATH = config.DATA_DIR / "backtest_tracker.json"

FX = json.loads((ROOT / "tests" / "fixtures" / "market_gap_2026-11-23.json").read_text(encoding="utf-8"))
P = FX["preopen_2311"]

print("── 1. РЕАЛНО: кой ден е ден на пазарен гап ──")
assert (config.MARKET_GAP_NQ_PCT, config.MARKET_GAP_ES_PCT) == (3.0, 2.0)
m = mg.classify(P["market"]["futures"])
assert m["gap"] and (m["nq"], m["es"], m["time_ny"]) == (5.08, 3.4, "08:55")
assert m["text"] == "фючърсите сочат ден на пазарен гап: NQ +5.08%, ES +3.40% в 08:55 Ню Йорк (спрямо затварянето на предишната сесия; етикетът в книгите и дневника — по отварянето на SPY / QQQ)"         # 27.11.2026 (т. 5): фючърсите само „сочат“
hist = {d: mg.classify(f) for d, f in FX["futures_by_day"].items()}
assert [d for d, v in hist.items() if v and v["gap"]] == ["2026-11-23"] and sum(1 for v in hist.values() if v) == 7      # 7 дни с фючърси; преди 13.11 — неизвестни
assert mg.classify([{"symbol": "ES=F", "chg_pct": -2.1}])["gap"] and not mg.classify([{"symbol": "NQ=F", "chg_pct": 2.9}])["gap"]    # СИНТЕТИЧНО: праговете
assert mg.classify([]) is None
print(f"  ✓ 23.11 — {m['text'][:60]}…; 13.11–20.11 — не (най-много NQ +1.84% на 19.11)")

print("── 2. РЕАЛНО (23.11): EP гаповете без собствена новина / 8-K — пазарен ход ──")
gaps = copy.deepcopy(P["gaps"])
assert mg.mark_rows(gaps, m) == 8
assert [g["ticker"] for g in gaps if not g.get("market_move")] == ["NVDA", "DELL"]                     # NVDA — 8-K т. 5.02; DELL — заглавие за компанията
assert mg.mark_rows(copy.deepcopy(P["gaps"]), {**m, "gap": False}) == 0                                # не е ден на гап → нищо
print("  ✓ пазарен ход: " + ", ".join(g["ticker"] for g in gaps if g.get("market_move")) + " · собствена новина: NVDA (8-K), DELL")

print("── 3. карето, имейлът му и страницата в 15:05 ──")
res = {**copy.deepcopy(P), "gaps": gaps, "market_gap": m, "market_moves": 8}
em = preopen.email_html(res)
assert "⚠ фючърсите сочат ден на пазарен гап: NQ +5.08%" in em and em.count("(пазарен ход)") == 8
B = json.loads((ROOT / "tests" / "fixtures" / "brief_2026-10-19.json").read_text(encoding="utf-8"))
b = copy.deepcopy(B); b["preopen"] = res
EPF = json.loads((ROOT / "tests" / "fixtures" / "ep_facts_2026-11-23.json").read_text(encoding="utf-8"))
ep_row = copy.deepcopy(EPF["rows"]["ABNB"]["row"])                                                     # РЕАЛНИЯТ EP ред на ABNB (06.11) като основа
ep_row.update(ticker="SMCI", company="Super Micro Computer", filings_8k=[], headlines=[{"title": "Nasdaq's Worst Week Since 2020: 5 AI Tech Stocks to Buy on the Dip"}])   # СИНТЕТИЧНО: заглавието на SMCI от карето, без 8-K
b["qm_ep"] = {**(b.get("qm_ep") or {}), "rows": [ep_row]}
with contextlib.redirect_stdout(io.StringIO()):
    html = render.render_dashboard(b, publish=False)
t = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))
assert "⚠ фючърсите сочат ден на пазарен гап: NQ +5.08%, ES +3.40% в 08:55 Ню Йорк (спрямо затварянето на предишната сесия; етикетът в книгите и дневника — по отварянето на SPY / QQQ) — гаповете без собствена новина или 8-K са пазарен ход, не индивидуален сетъп (8 от 10)." in t
assert t.count("пазарен ход") >= 9 and "гаповете без собствена новина или 8-K са пазарен ход, не индивидуален сетъп: SMCI." in t
assert render.market_gap_day({"preopen": {"market_gap": {**m, "gap": False}}}) is None and render.market_gap_day({}) is None      # сутрин / ден без гап
print("  ✓ карето: ред и 8 белега; EP: ред и белег на SMCI; имейлът на карето — същото")

print("── 4. книгите: етикетът по РЕАЛНОТО отваряне на QQQ / SPY и статистиката с и без (СИНТЕТИЧНО: вход 23.11 на два реални записа) ──")
import pandas as pd
DFX = json.loads((ROOT / "tests" / "fixtures" / "spy_qqq_daily_2026-11-27.json").read_text(encoding="utf-8"))      # РЕАЛНО: дневните бари SPY / QQQ 01.07–27.11
GAPS = mg.open_gaps({s: pd.DataFrame({"Open": DFX[s]["Open"], "Close": DFX[s]["Close"]}, index=pd.to_datetime(DFX[s]["index"])) for s in ("SPY", "QQQ")})
assert [d for d, v in sorted(GAPS.items()) if v["gap"]] == ["2026-11-23", "2026-11-25"]
assert (GAPS["2026-11-23"]["qqq"], GAPS["2026-11-23"]["spy"]) == (7.81, 5.0) and (GAPS["2026-11-25"]["qqq"], GAPS["2026-11-25"]["spy"]) == (-3.29, -2.17)
assert not GAPS["2026-11-24"]["gap"] and not GAPS["2026-11-20"]["gap"]                                  # 20.11: QQQ −0.96% на отварянето (затваряне −5.67%) — не
REC = copy.deepcopy(json.loads((ROOT / "tests" / "fixtures" / "gw_book_2026-11-23.json").read_text(encoding="utf-8"))["records"])
keys = sorted(k for k, v in REC.items() if v.get("return_pct_exec") is not None and not v.get("deal"))[:2]
real = sorted(k for k, v in REC.items() if "2026-11-23" in backtest.market_gap_dates(v))                  # 17.12.2026 (В1): само денят на изпълнението — записът със сигнал на 23.11 (вход 24.11) вече не е тук
for k in keys:
    REC[k]["fill_exec_date"] = "2026-11-23"
backtest._TRACKER_PATH.write_text(json.dumps(REC), encoding="utf-8")
REC["SYN_2026-11-24_gwh"] = {**copy.deepcopy(REC[keys[0]]), "fill_exec_date": "2026-11-24", "entry_date": "2026-11-24", "signal_date": "2026-11-24",
                              "market_gap": {"date": "2026-11-24", "nq": -3.5, "es": -2.4}}                 # СИНТЕТИЧНО: стар етикет по фючърсите в ден, който не е гап по отварянето
backtest._TRACKER_PATH.write_text(json.dumps(REC), encoding="utf-8")
with contextlib.redirect_stdout(io.StringIO()):
    st = backtest.apply_market_gap_labels("2026-11-30", gaps=GAPS)
    st_none = backtest.apply_market_gap_labels("2026-11-30", gaps={})                                    # без дневни бари — нищо не се пипа
assert len(real) == 0 and st["ok"] and st["labelled"] == 2 + len(real) and st["removed"] == 1 and st["gap_days"] == ["2026-11-23", "2026-11-25"], (real, st)
assert st_none["ok"] is False
tr = json.loads(backtest._TRACKER_PATH.read_text(encoding="utf-8"))
assert all(tr[k]["market_gap"] == {"date": "2026-11-23", "qqq": 7.81, "spy": 5.0, "rule": "open"} for k in keys)
assert "market_gap" not in tr["SYN_2026-11-24_gwh"]
assert sum(1 for v in tr.values() if v.get("market_gap")) == 2                                            # 17.12.2026 (В1): записът с вход 24.11 — без етикет
with contextlib.redirect_stdout(io.StringIO()):
    s = backtest.get_glb_wish_summary(backtest.CATEGORY_GLB_WISH_HIGH)
blk = s["market_gap"]
assert blk["n"] == 2 and blk["n_all"] - blk["n_rest"] == 2 and blk["avg_all"] is not None and blk["avg_rest"] is not None    # COST (реалният) — чака, още без резултат
b2 = copy.deepcopy(B); b2.setdefault("backtest", {})["glb_wish_high"] = s
with contextlib.redirect_stdout(io.StringIO()):
    t2 = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", render.render_dashboard(b2, publish=False)))
assert "Ден на пазарен гап (2):" in t2 and "(QQQ +7.8% на отварянето)" in t2 and "Среден резултат: с тях" in t2 and "ден на пазарен гап (23.11, QQQ +7.8% на отварянето)" in t2
print(f"  ✓ 2 етикета (синтетични, вход 23.11, с резултат; реалният със сигнал 23.11 и вход 24.11 — без етикет от 17.12, В1); средно с тях {blk['avg_all']:+.2f}% ({blk['n_all']}) · без тях {blk['avg_rest']:+.2f}% ({blk['n_rest']})")

print("── 5. main: стъпката ──")
src = (ROOT / "src" / "main.py").read_text(encoding="utf-8")
assert 'steps.step("market_gap_labels", lambda: backtest.apply_market_gap_labels(today)' in src
print("  ✓")
print("\n✅ test_market_gap: всичко мина")

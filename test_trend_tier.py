"""
04.12.2026 (пакет 30.11–04.12, А2): „Тренд без ръст“ (решено) — никога „Купува се днес“ и никога Action; само наблюдение, книгите го пазят с нивото.
  • 01.12: OMC („EPS от отчета +22% г/г — под 25%“) беше в „Купува се днес“ и влезе в Action v2 (вход $89.79) → от 04.12 — Watchlist „пробив — само наблюдение, не е вход“;
    записът остава в книгата, извън статистиката на Action, с ред „Извън статистиката“;
  • „Нови днес · CANSLIM“ — само нивото CANSLIM (на 01–03.12 там бяха OMC и LLY);
  • ръстът на OMC (+59% приходи, Yahoo) е от Interpublic: 8-K т. 2.01 на 26.11.2025 — „ръстът вероятно е от придобиване (Interpublic Group of Companies, 26.11.2025)“.

РЕАЛНО: tests/fixtures/trend_tier_2026-12.json — картата на OMC (01.12, Action), на LLY (03.12, Watchlist) и записът OMC_2026-12-01; tests/fixtures/omc_submissions_2026-12-04.json —
списъкът с подавания на Omnicom (EDGAR, 04.12); tests/fixtures/edgar_8k/OMC_2025-11-26_8k_201_excerpt.txt — 8-K от 26.11.2025 (извадка).
СИНТЕТИЧНО (означено): т. 5 — EPS +30% (над прага) с придобиване; т. 4 — записът с ниво CANSLIM до OMC (копие на OMC с друг тикър и ниво).
Пускане: python run_tests.py test_trend_tier
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, io, contextlib, pathlib, tempfile
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_trend_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
config.ENABLE_BACKTEST = 0
from src import main, render, novelty, backtest, setup_rules, inorganic

FX = json.loads((ROOT / "tests" / "fixtures" / "trend_tier_2026-12.json").read_text(encoding="utf-8"))
SUB = json.loads((ROOT / "tests" / "fixtures" / "omc_submissions_2026-12-04.json").read_text(encoding="utf-8"))["sub"]
DOC = (ROOT / "tests" / "fixtures" / "edgar_8k" / "OMC_2025-11-26_8k_201_excerpt.txt").read_text(encoding="utf-8")

print("── 1. РЕАЛНО 01.12: OMC (Тренд без ръст, потвърден пробив) — Watchlist, не Action ──")
omc = copy.deepcopy(FX["omc_card_0112"])
omc.pop("plan", None); omc.pop("levels", None); omc["ai"] = {}
assert omc["tier"] == {"tier": "trend", "label": "EPS от отчета +22% г/г — под 25%"} and omc["setup"]["kind"] == "confirmed" and omc["setup"]["eligible"]
with contextlib.redirect_stdout(io.StringIO()):
    act, wl = main.apply_hard_rules([omc], 0.5, "Offensive")
assert act == [] and [c["ticker"] for c in wl] == ["OMC"] and wl[0]["ai"]["watchlist_reason_type"] == "trend_tier", (act, wl[0]["ai"])
assert "plan" not in wl[0] and render.radar_reason(wl[0]) == "пробив — само наблюдение, не е вход"
tr = render.trend_rows([], wl)
assert tr[0]["state"] == "пробив — само наблюдение, не е вход" and "Купува се" not in json.dumps(tr, ensure_ascii=False)
can = copy.deepcopy(omc); can["tier"] = {"tier": "canslim", "label": "EPS от отчета +30% г/г"}; can["ai"] = {}; can.pop("setup", None); can["setup"] = copy.deepcopy(FX["omc_card_0112"]["setup"])
with contextlib.redirect_stdout(io.StringIO()):
    act2, _ = main.apply_hard_rules([can], 0.5, "Offensive")
assert [c["ticker"] for c in act2] == ["OMC"]                                 # СИНТЕТИЧНО: същата карта с ниво CANSLIM — Action, както досега
print("  ✓ OMC → Watchlist „пробив — само наблюдение, не е вход“; със CANSLIM — Action (както досега)")

print("── 2. стар бриф (01.12, OMC в action): никога „Купува се днес“ ──")
old = render.trend_rows([FX["omc_card_0112"]], [])
assert old[0]["state"] == "пробив — само наблюдение, не е вход", old
print(f"  ✓ {old[0]['ticker']}: {old[0]['state']}")

print("── 3. „Нови днес · CANSLIM“ — само нивото CANSLIM (РЕАЛНО: OMC 01.12, LLY 03.12) ──")
st = novelty.statuses({"action": [FX["omc_card_0112"]], "watchlist": [FX["lly_card_0312"]]})
assert st["canslim"] == {}, st["canslim"]
lly_c = copy.deepcopy(FX["lly_card_0312"]); lly_c["tier"] = {"tier": "canslim", "label": "x"}
assert "LLY" in novelty.statuses({"watchlist": [lly_c]})["canslim"]                  # СИНТЕТИЧНО: със CANSLIM — вътре
print("  ✓ OMC и LLY не са в слота; със CANSLIM — са")

print("── 4. книгата: OMC_2026-12-01 остава, извън статистиката на Action, с ред ──")
rec = FX["omc_rec"]
assert rec["tier"] == "trend" and rec["fill_price"] == 89.79 and rec["status"] == "open"
txt = backtest.trend_excluded_text(backtest.trend_excluded_rows([rec]))
assert txt == "Извън статистиката на Action — ниво „Тренд без ръст“ (от 04.12 не е Action, само наблюдение): OMC · вход 01.12 $89.79 · отворен, +0.4R.", txt
config.ENABLE_BACKTEST = 1
other = {**copy.deepcopy(rec), "ticker": "ZZZ", "tier": "canslim", "status": "stopped_out", "realized_r": -1.0, "resolution_date": "2026-12-03"}
(config.DATA_DIR / "backtest_tracker.json").write_text(json.dumps({"OMC_2026-12-01": rec, "ZZZ_2026-12-01": other}), encoding="utf-8")
backtest._fetch_current_prices = lambda ts: {}
with contextlib.redirect_stdout(io.StringIO()):
    sm = backtest.get_backtest_summary()
assert sm["action_signals"] == 1 and sm["total_resolved"] == 1 and [r["ticker"] for r in sm["trend_excluded"]] == ["OMC"] and sm.get("open_positions") == [], sm.get("open_positions")
assert render.backtest_mod_trend_text({"trend_excluded": sm["trend_excluded"]}) == txt and render.backtest_mod_trend_text({}) is None
config.ENABLE_BACKTEST = 0
print(f"  ✓ «{txt}»")

print("── 5. ръстът от придобиване: РЕАЛНО — Omnicom / Interpublic, 8-K т. 2.01 на 26.11.2025 ──")
assert inorganic.last_quarter_end(SUB, "2026-12-01") == "2026-09-30"
asked = []
hit = inorganic.check("OMC", SUB, "2026-12-01", get=lambda u: (asked.append(u), DOC)[1], cache={})
assert hit["text"] == "ръстът вероятно е от придобиване (Interpublic Group of Companies, 26.11.2025)" and asked == [
    "https://www.sec.gov/Archives/edgar/data/29989/000119312525300788/d24786d8k.htm"], (hit, asked)
assert inorganic.check("OMC", SUB, "2025-11-20") is None                             # преди приключването — няма
assert inorganic.target_name("On May 1, 2026, the Company completed the sale of its Widgets segment to Buyer LLC.")[1] == "sale"     # СИНТЕТИЧНО: продажба ≠ придобиване
c5 = copy.deepcopy(FX["omc_card_0112"]); c5["inorganic"] = {k: hit[k] for k in ("date", "acc", "target", "q_end", "text")}
assert setup_rules.canslim_tier(c5) == {"tier": "trend", "label": "EPS от отчета +22% г/г — под 25% · ръстът вероятно е от придобиване (Interpublic Group of Companies, 26.11.2025)"}
c5["earnings"]["eps_report_yoy"]["pct"] = 30.0                                       # СИНТЕТИЧНО: над прага — придобиването го сваля до „Тренд без ръст“
assert setup_rules.canslim_tier(c5)["tier"] == "trend" and setup_rules.canslim_tier(c5)["inorganic"]
c5.pop("inorganic")
assert setup_rules.canslim_tier(c5) == {"tier": "canslim", "label": "EPS от отчета +30% г/г"}
cards = [copy.deepcopy(FX["omc_card_0112"]), {"ticker": "AAPL"}]
n = inorganic.annotate(cards, {"https://data.sec.gov/submissions/CIK0000029989.json": SUB}, "2026-12-01", get=lambda u: DOC, cik_map={"OMC": 29989, "AAPL": 320193})
assert n == 1 and cards[0]["inorganic"]["target"] == "Interpublic Group of Companies" and "inorganic" not in cards[1]
assert json.loads((config.DATA_DIR / config.INORGANIC_CACHE_NAME).read_text(encoding="utf-8")) == {"0001193125-25-300788": {"target": "Interpublic Group of Companies", "kind": "acquisition"}}
print(f"  ✓ «{hit['text']}»; над прага — пак „Тренд без ръст“; AAPL без списък — не се проверява")
print("\n✅ test_trend_tier: всичко мина")

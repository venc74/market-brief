"""
11.12.2026 (пакет 11.12, А2): режимът при входа и в книгата buy-stop. CSX (картата 27.11 в Cash, вход 02.12 в Defensive) се четеше само „Cash“ в „Последни затворени“
и се броеше към Cash в „По режим на деня на картата“. Сега затворените карти (и тези на Kullamägi) — „Cash → Defensive при входа (02.12)“, както в таблицата на живите
(regime_cell), и нов ред „По режим при входа (с вход / затворени)“ (backtest.fill_regime_groups).

РЕАЛНО: tests/fixtures/buystop_exits_2026-12-11.json — 9-те затворени записа (CSX: Cash → Defensive; WSM: Defensive → Offensive). СИНТЕТИЧНО: рамката (brief_2026-10-19.json).
Пускане: python test_buystop_fill_regime.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib, tempfile, io, contextlib, re, html as _h
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_bs_fill_regime_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import backtest, render

FX = json.loads((ROOT / "tests" / "fixtures" / "buystop_exits_2026-12-11.json").read_text(encoding="utf-8"))
recs = list(FX["records"].values())

print("── 1. fill_regime_groups (РЕАЛНО) ──")
g = backtest.fill_regime_groups(recs, visible=True)
assert g == {"Defensive": {"filled": 8, "closed": 8, "avg_r": -1.0}, "Offensive": {"filled": 1, "closed": 1, "avg_r": -1.0}}, g
assert backtest.fill_regime_groups(recs, visible=False)["Defensive"]["avg_r"] is None
assert backtest.fill_regime_groups([{"fill_date": None, "fill_regime": "Cash"}]) == {}
assert backtest.fill_regime_groups([{"fill_date": "2026-12-01"}]) == {"н/д": {"filled": 1, "closed": 0, "avg_r": None}}
print("  ✓ Defensive 8 / 8, Offensive 1 / 1 (WSM); CSX — към Defensive, не към Cash")
# 17.12.2026 (пакет 17.12, В2): РЕАЛНО — записът на ROKU в buy-stop книгата към 17.12 (сделка с Fox, приключила по 8-K) — извън реда, както „обемът потвърди“ (16 → 15)
ROKU = {"ticker": "ROKU", "category": "buystop", "status": "deal_closed", "entry_date": "2026-10-20", "fill_date": "2026-10-22", "fill_price": 159.89, "fill_regime": "Defensive", "deal": {"buyer": "Fox Corporation", "announced": "2026-06-14", "filing_date": "2026-06-15", "seen": "2026-10-27"}, "realized_r": None}
assert backtest.fill_regime_groups(recs + [ROKU], visible=True) == g
assert backtest.entry_volume_groups(recs + [ROKU], True)["excluded"] == 1
print("  ✓ ROKU (сделка) — извън „По режим при входа“, както в „обемът потвърди“")

print("── 2. Страницата (СИНТЕТИЧНО: рамката от 19.10 с реалните записи) ──")
path = config.DATA_DIR / "backtest_tracker.json"
path.write_text(json.dumps(FX["records"], ensure_ascii=False), encoding="utf-8")
backtest._TRACKER_PATH = path
b = copy.deepcopy(json.loads((ROOT / "tests" / "fixtures" / "brief_2026-10-19.json").read_text(encoding="utf-8")))
b.setdefault("backtest", {})["buystop"] = backtest.get_buystop_summary()
assert b["backtest"]["buystop"]["needs_review"] == 0 and "by_fill_regime" in b["backtest"]["buystop"]          # ключът за ръчния преглед остава до новия
with contextlib.redirect_stdout(io.StringIO()):
    page = re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", render.render_dashboard(b, publish=False))))
assert re.search(r"CSX .{0,40}2026-11-27 → 2026-12-10 · стоп · изход \$48\.67 на 10\.12 [^·]*· R=-1\.0 · Cash → Defensive при входа \(02\.12\)", page), page[page.find("CSX"):page.find("CSX") + 300]
assert re.search(r"RGA .{0,40}2026-11-09 → 2026-12-10 · стоп · изход \$255\.73 на 10\.12 [^·]*· R=-1\.0 · Defensive ", page)
assert "По режим при входа (с вход / затворени): Defensive 8 / 8 · Offensive 1 / 1" in page, page[page.find("По режим"):page.find("По режим") + 300]
print("  ✓ «… · R=-1.0 · Cash → Defensive при входа (02.12)»; RGA — само «Defensive»; «По режим при входа (с вход / затворени): Defensive 8 / 8 · Offensive 1 / 1»")
print("\n✅ test_buystop_fill_regime: всичко мина")

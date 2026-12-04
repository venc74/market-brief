"""
04.12.2026 (пакет 30.11–04.12, Б4): GLB по Уиш — втора статистика „първи пробив на тикър“. Тикърите се връщат: пробив → затваряне под линията → нов пробив над същата линия
(COST 13.11 / 20.11 / 27.11, GHC 16.11 / 24.11 / 27.11, GWW 04.11 / 27.11 …), и повторните тежат в средното колкото първите.

РЕАЛНО: tests/fixtures/glb_first_breakout_2026-12-04.json — всичките 73 записа на двете книги по Уиш от tracker-а след 15:05 на 04.12 (непроменени);
         tests/fixtures/brief_2026-10-19.json — рамката на страницата.
СИНТЕТИЧНО (означено на реда): книгата без повторни (само първите записи), датата на рамката.
Пускане: python test_glb_first_breakout.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib, tempfile, io, contextlib, re, html as _h
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_glb_first_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
config.BACKTEST_FILE = config.DATA_DIR / "backtest_tracker.json"
from src import backtest, render

FX = json.loads((ROOT / "tests" / "fixtures" / "glb_first_breakout_2026-12-04.json").read_text(encoding="utf-8"))["records"]
B19 = json.loads((ROOT / "tests" / "fixtures" / "brief_2026-10-19.json").read_text(encoding="utf-8"))
flat = lambda s: re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", s)))
HIGH = [r for r in FX.values() if r["category"] == "glb_wish_high"]
assert len(FX) == 73 and len(HIGH) == 46 and [r["ticker"] for r in HIGH if r["status"] == "invalid_signal"] == ["BKH"]

print("── 1. повторните пробиви в книгата „GLB по Уиш“ ──")
marks = backtest.repeat_marks(HIGH)
rep = sorted((r["ticker"], r["signal_date"], marks[id(r)]["n"], marks[id(r)]["first"]) for r in HIGH if id(r) in marks)
assert len(rep) == 12 and ("COST", "2026-11-27", 3, "2026-11-13") in rep and ("GWW", "2026-11-27", 2, "2026-11-04") in rep and ("GHC", "2026-11-24", 2, "2026-11-16") in rep
fb = backtest.first_breakout_block(HIGH, "return_pct_exec", [r for r in HIGH if r.get("status") in ("open", "line_exit", "expired") and r.get("return_pct") is not None])
assert fb["n_records"] == 45 and fb["n_first"] == 33 and fb["n_repeat"] == 12                                  # BKH (invalid_signal) — не се брои
assert [(x["ticker"], len(x["dates"])) for x in fb["repeats"]] == [("BLK", 3), ("COST", 3), ("GHC", 3), ("AHR", 2), ("ECL", 2), ("EG", 2), ("GWW", 2), ("MAR", 2), ("MAS", 2)]
assert (fb["avg_first"], fb["n_first_res"], fb["avg_rep"], fb["n_rep_res"], fb["avg_all"], fb["n_all"]) == (-0.71, 30, -0.53, 11, -0.66, 41), fb
first_only = [r for r in HIGH if id(r) not in marks]                                                          # СИНТЕТИЧНО: книга без повторни
assert backtest.first_breakout_block(first_only, "return_pct_exec") is None and backtest.repeat_marks([]) == {}
print(f"  ✓ 45 записа (без BKH — невалиден сигнал): 33 първи, 12 повторни при 9 тикъра; exec: първите {fb['avg_first']:+.2f}% (30) · повторните {fb['avg_rep']:+.2f}% (11) · всички {fb['avg_all']:+.2f}% (41)")

print("── 2. обобщението на книгите и страницата ──")
backtest._save_tracker(copy.deepcopy(FX))
with contextlib.redirect_stdout(io.StringIO()):
    W = backtest.get_glb_wish_summary(backtest.CATEGORY_GLB_WISH_HIGH)
    A = backtest.get_glb_wish_summary(backtest.CATEGORY_GLB_WISH)
assert W["first_breakout"] == fb
rows = {(r["ticker"], r["signal_date"]): r.get("repeat") for r in W["rows"]}
assert rows[("COST", "2026-11-13")] is None and rows[("COST", "2026-11-20")] == {"n": 2, "first": "2026-11-13"} and rows[("COST", "2026-11-27")] == {"n": 3, "first": "2026-11-13"}
fa = A["first_breakout"]                                                                                      # архивът по close: A, MSFT, PLTR, QLYS — по 2
assert (fa["n_first"], fa["n_repeat"], fa["avg_first"], fa["avg_rep"]) == (23, 4, 0.71, -2.23), fa
b = copy.deepcopy(B19)
b["date"] = "2026-12-04"                                                                                      # СИНТЕТИЧНО: рамката от 19.10 с датата на 04.12
b.setdefault("backtest", {})["glb_wish_high"] = W
b["backtest"]["glb_wish"] = A
with contextlib.redirect_stdout(io.StringIO()):
    t = flat(render.render_dashboard(b, publish=False)).replace("( ", "(")                         # <b> в скоба → интервал при махането на таговете
assert "Първи пробив на тикър: 33 от 45 записа; повторни 12 (BLK ×3, COST ×3, GHC ×3, AHR ×2, ECL ×2, EG ×2, GWW ×2, MAR ×2, MAS ×2)." in t
assert "Средна доходност (exec): само първите -0.71% (30) · повторните -0.53% (11) · всички -0.66% (41)." in t
assert "№ 3 (първият 13.11)" in t and "№ 2 (първият 04.11)" in t
print("  ✓ ред под книгата; „№ 3 (първият 13.11)“ в таблицата; архивът по close: първите +0.71% (22) · повторните −2.23% (4)")
i = t.find("Първи пробив на тикър: 33")
print(f"    (РЕАЛНИ записи, рамката — синтетична) «{t[i:i + 260]}…»")
print("\n✅ test_glb_first_breakout: всичко мина")

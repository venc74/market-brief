"""
10.12.2026 (пакет 10.12, Б7): хистерезис и за „най-много 5% под pivot“ и за RS rating 70 — тикър от предишния технически списък (същото състояние като RS линията, базата и дъното)
остава до 7% под pivot и до RS rating 68; нов влиза само от 5% / 70. Измерено върху 917 тикъра × 125 сесии (12.06–09.12): миганията (излизане и връщане до 5 сесии) 231 → 131,
по pivot 135 → 27, по RS rating 34 → 20 (docs/HISTORY.md, 10.12).

РЕАЛНО: tests/fixtures/pivot_rs_hysteresis_2026-12-10.json — бари на LLY до 03.12 и SPY; RS оценките на 913 тикъра за 09.12; публикуваните причини (LLY 04.12, WELL 09.12).
СИНТЕТИЧНО (означено): редовете за apply_rs_rating — само тикър и флаг (рейтингът — от реалните оценки); ключът TT_BASE_HYSTERESIS=0 в т. 1 (старите прагове).
Пускане: python test_pivot_rs_hysteresis.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib, tempfile, io, contextlib, re, html as _h
import pandas as pd
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_pivot_rs_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import screener, render

FX = json.loads((ROOT / "tests" / "fixtures" / "pivot_rs_hysteresis_2026-12-10.json").read_text(encoding="utf-8"))
lly = pd.DataFrame.from_dict(FX["lly"], orient="index", columns=["Open", "High", "Low", "Close", "Volume"]); lly.index = pd.to_datetime(lly.index)
spy = pd.Series(FX["spy"]); spy.index = pd.to_datetime(spy.index)
assert config.MAX_PCT_BELOW_PIVOT == 5 and config.MAX_PCT_BELOW_PIVOT_STAY == 7 and config.RS_RATING_MIN == 70 and config.RS_RATING_STAY == 68

print("── 1. РЕАЛНО: LLY 03.12 — 5.7% под pivot (в списъка по хистерезиса на RS линията) ──")
assert screener.explain_exclusion("LLY", lly, spy) == "RS линия 96.1% от 52-седмичния максимум < 97%"          # нов не влиза и без pivot
config.TT_BASE_HYSTERESIS = False                                                                             # СИНТЕТИЧНО: старите единни прагове — както на 04.12
try:
    assert screener._evaluate_technicals("LLY", lly, spy, held=True) is None
    assert screener.explain_exclusion("LLY", lly, spy, held=True) == FX["published"]["LLY_2026-12-04"]        # дословно публикуваното на 04.12
    assert screener.pivot_limit(True) == 5 and screener.rs_min(True) == 70
finally:
    config.TT_BASE_HYSTERESIS = True
row = screener._evaluate_technicals("LLY", lly, spy, held=True)
assert row and row["pivot_held"] and row["tech_held"] and row["pct_from_pivot"] == -5.71 and row["pivot"] == 1475.25, row and {k: row[k] for k in ("pivot", "pct_from_pivot", "pivot_held")}
print(f"  ✓ до 10.12: «{FX['published']['LLY_2026-12-04']}»; сега от вчерашния списък остава (−5.71%, задържан до {config.MAX_PCT_BELOW_PIVOT_STAY:g}%)")

print("── 2. РЕАЛНО (оценките) / СИНТЕТИЧНО (редовете): RS rating 09.12 ──")
sc = FX["scores_2026-12-09"]
rt = screener.rs_ratings(sc)
assert rt["WELL"] == 68, rt["WELL"]
with contextlib.redirect_stdout(io.StringIO()):
    kept = screener.apply_rs_rating([{"ticker": "WELL", "tech_held": True}, {"ticker": "MMM", "tech_held": False}], sc)
    new = screener.apply_rs_rating([{"ticker": "WELL", "tech_held": False}], sc)
assert [r["ticker"] for r in kept] == ["WELL", "MMM"] and kept[0]["rs_rating_held"] and not kept[1]["rs_rating_held"], kept
assert new == []
low = min((t for t in rt if rt[t] == 67), default=None)
with contextlib.redirect_stdout(io.StringIO()):
    assert low and screener.apply_rs_rating([{"ticker": low, "tech_held": True}], sc) == []              # под 68 — излиза и от списъка
print(f"  ✓ WELL ({rt['WELL']}) от вчерашния списък остава (задържан), нов с {rt['WELL']} не влиза; MMM ({rt['MMM']}) — без отметка; {low} (67) излиза")

print("── 3. Страницата (СИНТЕТИЧНО: рамката на брифа от 19.10, реалният ред на LLY) ──")
B19 = json.loads((ROOT / "tests" / "fixtures" / "brief_2026-10-19.json").read_text(encoding="utf-8"))
b = copy.deepcopy(B19)
card = next(c for c in (b.get("watchlist") or []) if c.get("pivot"))
card.update({k: row[k] for k in ("price", "pivot", "pct_from_pivot", "pivot_held")}, rs_rating=68, rs_rating_held=True)
with contextlib.redirect_stdout(io.StringIO()):
    page = re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", render.render_dashboard(b, publish=False))))
assert "pivot $1475.25 (-5.7%) · задържан (вход ≤ 5% под pivot)" in page and "RS 68 · задържан (вход ≥ 70)" in page, page[page.find("1475.25") - 200:page.find("1475.25") + 200]
print("  ✓ «pivot $1475.25 (-5.7%) · задържан (вход ≤ 5% под pivot)» и «RS 68 · задържан (вход ≥ 70)» (картата в „Чака пробив“)")
print("\n✅ test_pivot_rs_hysteresis: всичко мина")

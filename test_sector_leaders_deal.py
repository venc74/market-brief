"""
17.12.2026 (пакет 17.12, Д5): висяща M&A сделка не е сред лидерите на сектора — както не е в скенерите. Реално 17.12: CART (Maplebear, целта на DoorDash) — трети
лидер на своя сектор. sector_leaders(…, exclude=…) — main подава spinoff_watch.pending_tickers().
РЕАЛНО: tests/fixtures/sector_leaders_deal_2026-12-17.json (редът и лидерите му, висящите сделки). Производно (означено): универсът / трендът / рейтингът — от лидерите на реда.
Пускане: python test_sector_leaders_deal.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, ast, pathlib
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
from src import sector_layer
FX = json.loads((ROOT / "tests" / "fixtures" / "sector_leaders_deal_2026-12-17.json").read_text(encoding="utf-8"))
row = FX["row"]
sec = next(s for s, e in config.GICS_SECTOR_ETF.items() if e == row["etf"])
L = row["leaders"]
uni = {l["ticker"]: sec for l in L}
trend = {l["ticker"]: {"above_50": l["above_50"], "above_200": l["above_200"], "chg_1m_pct": l["chg_1m_pct"]} for l in L}
rat = {l["ticker"]: l["rs_rating"] for l in L}
before = [x["ticker"] for x in sector_layer.sector_leaders(row["etf"], uni, trend, rat, n=len(L))]
assert before == [l["ticker"] for l in L] and "CART" in before, before
pend = {d["ticker"] for d in FX["pending"]}
after = [x["ticker"] for x in sector_layer.sector_leaders(row["etf"], uni, trend, rat, n=len(L), exclude=pend)]
assert "CART" not in after and after == [t for t in before if t not in pend], after
src = (ROOT / "src" / "main.py").read_text(encoding="utf-8")
assert "exclude=set(spinoff_watch.pending_tickers())" in src[src.index('steps.step("sector_board"'):][:600]
print(f"  ✓ {row['etf']}: {before} → {after}")
print("ВСИЧКО МИНА")

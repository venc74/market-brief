"""
17.12.2026 (пакет 17.12, Б3): „водещ сектор“ — ЕДНО правило (is_leader) за секторната карта, SECT✓ и „Защо е тук“. До 17.12 leading_sectors режеше първите 6
по реда на ротацията → SECT✓ мигаше: 14.12 XLI 6-и (GWW, EXPD — да), XLY 7-и (HAS, ABNB — не); 15.12 обратно. И двата дни картата ги показваше като водещи.
РЕАЛНО: tests/fixtures/sector_leaders_2026-12-14_15.json (ротацията и редовете на четирите карти от брифовете на 14 и 15.12).
Пускане: python test_sector_leader_rule.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
from src import sector_layer as sl, sector_claims as sc
FX = json.loads((ROOT / "tests" / "fixtures" / "sector_leaders_2026-12-14_15.json").read_text(encoding="utf-8"))
for d in ("2026-12-14", "2026-12-15"):
    rot, cards = FX[d]["rotation"], FX[d]["cards"]
    lead = sl.leading_sectors(rot)
    board = sl.mark_leaders([{"etf": r["etf"]} for r in rot], rot)
    assert [r["etf"] for r in lead] == [r["etf"] for r in board if r["leader"]], d             # SECT✓ = знакът „водещ“ на картата
    assert [r["etf"] for r in sc.sector_card([], rot)["rows"]] == [r["etf"] for r in lead]
    got = {t: [x["etf"] for x in sl.tailwind_leaders(c, lead)] for t, c in cards.items()}
    assert got == {"GWW": ["XLI"], "EXPD": ["XLI"], "HAS": ["XLY"], "ABNB": ["XLY"]}, (d, got)
    print(f"  ✓ {d}: водещи {len(lead)} ({', '.join(r['etf'] for r in lead)}); GWW / EXPD — XLI, HAS / ABNB — XLY и двата дни")
assert sl.leading_sectors([{"etf": "XLK", "leading": False}]) == []                         # без водещ — без SECT✓ (както картата)
print("ВСИЧКО МИНА")

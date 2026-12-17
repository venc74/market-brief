"""
17.12.2026 (пакет 17.12, Д3): GLB плочката — „пробив ДД.ММ, вход днес“ вместо „пробив днес“: пробивът е при затварянето на предишната сесия (YUM 15.12: пробив 14.12).
РЕАЛНО: tests/fixtures/glb_card_yum_2026-12-15.json. СИНТЕТИЧНО (означено): същата карта на втората сесия над линията.
Пускане: python test_glb_breakout_date.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
from src import novelty, render
FX = json.loads((ROOT / "tests" / "fixtures" / "glb_card_yum_2026-12-15.json").read_text(encoding="utf-8"))
st = novelty.statuses({"glb_candidates": [FX["card"]]})
assert st["glb_momentum"]["YUM"]["status"] == "пробив 14.12, вход днес", st
c2 = copy.deepcopy(FX["card"]); c2["sessions"] = 2                                                     # СИНТЕТИЧНО
assert novelty.statuses({"glb_candidates": [c2]})["glb_momentum"]["YUM"]["status"] == "над линията"
c = copy.deepcopy(FX["card"]); c["novelty"] = {**st["glb_momentum"]["YUM"], "new": True, "changed": False, "first_seen": FX["date"], "prev_status": None, "label": None}
tile = render.novelty_tile("glb_momentum", c, {})
assert tile["status"] == "пробив 14.12, вход днес" and "пробив днес" not in json.dumps(tile, ensure_ascii=False), tile
print("  ✓", tile["status"])
print("ВСИЧКО МИНА")

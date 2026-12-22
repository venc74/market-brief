"""
22.12.2026 (пакет 22.12, Е4): „отбранителна ротация“ / „растежът води“ гледат вида на сектора (config.SECTOR_KIND) — в скобите са само секторите от групата,
третият сред първите по RS — отделно, с вида си. Правилото за групата (поне 2 от първите 3) — непроменено.

РЕАЛНО: tests/fixtures/sector_board_2026-12-21_22.json — секторните редове (RS 4 / 12 седм.) от брифовете на 21.12 и 22.12 (data/, извлечено на 22.12).
Без мрежа, без data/. Пускане: python test_sector_kind_2212.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
from src import sector_layer as sl

FX = json.loads((ROOT / "tests" / "fixtures" / "sector_board_2026-12-21_22.json").read_text(encoding="utf-8"))
assert set(config.SECTOR_KIND) == set(config.GICS_SECTOR_ETF.values()), "всеки от 11-те сектора — с вид"
r21, r22 = sl.rotation_basis(FX["2026-12-21"]), sl.rotation_basis(FX["2026-12-22"])
print("21.12:", r21)
print("22.12:", r22)
assert "растежът води — апетит за риск (XLC +8.8, XLK +2.7; сред първите три и XLRE +1.3 — недвижими имоти, извън групите)" in r21
assert "отбранителна ротация — парите търсят сигурност (XLP +14.2, XLU +12.4, XLV +11.1)" in r21          # трите — отбранителни, без промяна
assert "отбранителна ротация — парите търсят сигурност (XLU +13.7, XLP +11.9; сред първите три и XLY +11.4 — растеж)" in r22
assert "растежът води — апетит за риск (XLC +8.6, XLK +6.5; сред първите три и XLI +0.6 — цикличен)" in r22
print("  ✓ до 22.12: „(XLU +13.7, XLP +11.9, XLY +11.4)“ и „(XLC +8.8, XLK +2.7, XLRE +1.3)“ → само групата в скобите, третият — с вида си")
print("OK")

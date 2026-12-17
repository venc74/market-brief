"""
17.12.2026 (пакет 17.12, Г1): „Man“ направи футбола топ тема (14.12): „Man City held in 3-3 thriller …“, „Man killed …“, „Six Million Dollar Man“ — и „City“
(Man City, New York City, Mexico City). Правило: дума, която в пула се среща и с малка буква („man“, „city“), сама не е тема.
РЕАЛНО: tests/fixtures/themes_pool_2026-12-14.json (412 заглавия от сутрешния бриф на 14.12).
Пускане: python test_themes_common_word.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
from src import top_themes as tt
RAW = json.loads((ROOT / "tests" / "fixtures" / "themes_pool_2026-12-14.json").read_text(encoding="utf-8"))["raw"]
th = tt.themes(RAW, max_n=config.THEME_MAX + config.THEME_MORE_MAX)
keys = [t["key"] for t in th]
print("  теми:", " · ".join(keys))
assert "Man" not in keys and "City" not in keys and not any("Man" in t["names"] or "MAN" in t["names"] for t in th), keys
assert keys[0] == "Putin–Ukraine–Burnham" and "Xi–G20–China–Trump" in keys[:3]
assert not any("thriller" in t["headline"] for t in th)
# правилото е само за единичната тема — „Fed“ / „Nvidia“ остават (не се срещат с малка буква)
assert "Nvidia" in keys
print("ВСИЧКО МИНА")

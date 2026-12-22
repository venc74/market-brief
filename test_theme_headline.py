"""
17.12.2026 (пакет 17.12, Г4): топ темата — с най-важното заглавие (историята с най-много издатели в темата, после „EXCLUSIVE“), не с най-новото от
първата страница. Реално 15.12: темата Nvidia се представяше с „Nvidia invests $24 million in … L&T“ (Reuters World), а „EXCLUSIVE: Nvidia halts China
shipments …“ е и при Reuters, и при CNBC. По 54 теми 08–17.12: сменени 13 (напр. 14.12 Senate — „US Senate passes stopgap bill …“ вместо перуанския сенат).
РЕАЛНО: tests/fixtures/themes_pool_2026-12-15.json, tests/fixtures/themes_pool_2026-12-14.json.
Пускане: python test_theme_headline.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
from src import top_themes as tt
P15 = json.loads((ROOT / "tests" / "fixtures" / "themes_pool_2026-12-15.json").read_text(encoding="utf-8"))["raw"]
P14 = json.loads((ROOT / "tests" / "fixtures" / "themes_pool_2026-12-14.json").read_text(encoding="utf-8"))["raw"]
t15 = {t["key"]: t for t in tt.themes(P15, max_n=config.THEME_MAX + config.THEME_MORE_MAX)}
assert t15["Nvidia"]["headline"].startswith("EXCLUSIVE: Nvidia halts China shipments of AI chips"), t15["Nvidia"]["headline"]
t14 = {t["key"]: t for t in tt.themes(P14, max_n=config.THEME_MAX + config.THEME_MORE_MAX)}
assert "Senate" not in t14, "22.12.2026 (Г1): институция сама не е тема — до 22.12 тук беше „US Senate passes stopgap bill …“"
print("  ✓ 15.12 Nvidia:", t15["Nvidia"]["headline"][:90])
print("  ✓ 14.12: „Senate“ сам — не е тема (Г1, 22.12)")
print("ВСИЧКО МИНА")

"""
17.12.2026 (пакет 17.12, Г5): броят заглавия — една основа „без дубликати“.
  • 16.12: „Към подбора: 96 от 94“ — знаменателят беше само основните фийдове, а темите влизат в пула и от първата страница (FT World 2, Reuters World 3);
  • 14.12: „300 от 337“, а сборът по източници е 341 — 4 заглавия са в два фийда.
РЕАЛНО: tests/fixtures/news_counts_2026-12-14_16.json. Производно (означено): pool_total за 16.12 по новото правило = 94 + 5 от първата страница.
Пускане: python test_news_counts.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
from src import render
FX = json.loads((ROOT / "tests" / "fixtures" / "news_counts_2026-12-14_16.json").read_text(encoding="utf-8"))
t14 = render.news_pool_note(FX["2026-12-14"]["news_window"], FX["2026-12-14"]["news_diag"])
assert t14.startswith("Към подбора: 300 от 337 заглавия без дубликати (") and "; по източници 341 — 4 са едно и също заглавие в два фийда" in t14, t14
w16 = copy.deepcopy(FX["2026-12-16"]["news_window"]); w16["pool_total"] = 94 + 5                     # производно: + първата страница (FT World 2, Reuters World 3)
t16 = render.news_pool_note(w16, FX["2026-12-16"]["news_diag"])
assert t16.startswith("Към подбора: 96 от 99 заглавия без дубликати (") and "по източници 100 — 1 са едно и също заглавие" in t16, t16
print("  ✓", t14[:130]); print("  ✓", t16[:130])
print("ВСИЧКО МИНА")

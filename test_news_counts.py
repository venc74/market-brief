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
# 19.12.2026 (Б7): производният пример „94 + 5“ от 17.12 е махнат — броеше от първата страница само заглавията, влезли в пула; точно така сборът на живо излезе 141 при 189
print("  ✓", t14[:130])
print("── 19.12.2026 (пакет 19.12, Б7): една основа — и първата страница е в сбора ──")
# РЕАЛНО: news_window от брифа на 18.12.2026 (data/2026-12-18.json): „100 от 189“, а сборът по показаните източници беше 141 (FT World 2 и Reuters World 2 — без техните 25 и 50)
nw18 = {"since": "2026-12-17T06:30:00+00:00", "pool_total": 189, "pool_used": 100,
        "sources": {"Reuters Business": {"count": 51}, "CNBC": {"count": 27}, "Financial Times": {"count": 9}, "AP Business": {"count": 50}},
        "fetched": {"Reuters Business": 51, "CNBC": 27, "Financial Times": 9, "AP Business": 50}, "front": {"FT World": 25, "Reuters World": 50},
        "to_model": {"Financial Times": 9, "AP Business": 28, "CNBC": 27, "Reuters Business": 32, "Reuters World": 2, "FT World": 2}}
t18 = render.news_pool_note(nw18, {})
assert t18 == ("Към подбора: 100 от 189 заглавия без дубликати (Financial Times 9, AP Business 28 от 50, CNBC 27, Reuters Business 32 от 51, Reuters World 2 от 50, FT World 2 от 25); "
               "по източници 212 — 23 са едно и също заглавие в два фийда."), t18
assert 9 + 50 + 27 + 51 + 50 + 25 == 212 == 189 + 23
no_ftw = {**nw18, "to_model": {k: v for k, v in nw18["to_model"].items() if k != "FT World"}}         # СИНТЕТИЧНО: източник без нито едно заглавие в пула — пак в сбора
assert "FT World 0 от 25" in render.news_pool_note(no_ftw, {}) and "по източници 212" in render.news_pool_note(no_ftw, {})
old = {**nw18, "pool_total": 94, "pool_used": 94}                                                   # СИНТЕТИЧНО: брифовете до 17.12 — pool_total без първата страница
assert "от 50, FT World" not in render.news_pool_note(old, {})
print("  ✓", t18)
print("ВСИЧКО МИНА")

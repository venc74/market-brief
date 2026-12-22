"""
22.12.2026 (пакет 22.12, Г1 — вариант „една история“, решение на Венци): самотно име (човек, държава, народност, институция) е тема, когато група от заглавията му
споделя ≥ 2 смислени думи освен името; групата — ≥ 3 издателя ИЛИ ≥ 6 заглавия, но винаги ≥ 2 издателя; смесено име — само групата с една история. „election“ — дума
за събитие. Правилото е зад config.THEME_LONE_NAME_RULE (по подразбиране 0 — изключено); тук се пуска изрично.

РЕАЛНО: tests/fixtures/themes_pool_2026-12-10.json (суровият пул на 10.12), themes_pool_2026-12-14.json (14.12), themes_pool_2026-12-21_22.json (21–22.12);
         заглавията в т. 4 — дословно от пуловете на 10.12 (Рубио) и 30.11 (Дутерте), data/.
СИНТЕТИЧНО (означено на реда): заглавията за events() в т. 5.
Без мрежа. Пускане: python test_themes_story_2212.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при пускане директно
import sys, json, pathlib
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
from src import top_themes as tt

N = config.THEME_MAX + config.THEME_MORE_MAX
FX = lambda name: json.loads((ROOT / "tests" / "fixtures" / name).read_text(encoding="utf-8"))
P10, P14, P21 = FX("themes_pool_2026-12-10.json")["raw"], FX("themes_pool_2026-12-14.json")["raw"], FX("themes_pool_2026-12-21_22.json")
assert config.THEME_LONE_NAME_RULE == 0 and config.THEME_LONE_STORY == 1
config.THEME_LONE_NAME_RULE = 1

print("── 1. РЕАЛНО 10.12: „Senate“ — тема по историята funding / shutdown (3 издателя), не по всичките заглавия с името ──")
s = next(t for t in tt.themes(P10, max_n=N) if t["key"] == "Senate")
assert s["n_publishers"] == 3 and s["n_headlines"] == 3, s
assert all("shutdown" in x["title"].lower() and "funding" in x["title"].lower() for x in s["items"]), [x["title"] for x in s["items"]]
assert not any("Chinese car ban" in x["title"] for x in s["items"])                        # 4-тото заглавие със „Senate“ — друга история
print(f"  ✓ «{s['headline']}» — 3 изд., 3 загл.")

print("── 2. РЕАЛНО 14.12: временният бюджет (AP + Reuters, 4 заглавия) — под прага (≥ 3 издателя ИЛИ ≥ 6 заглавия); Serbia–explosion — тема ──")
th14 = tt.themes(P14, max_n=N)
assert not any(t["names"] == ["SENATE"] for t in th14), [t["key"] for t in th14]
assert any(t["key"] == "Serbia–explosion" for t in th14)
print("  ✓ " + " | ".join(t["key"] for t in th14[:8]))

print("── 3. РЕАЛНО 21.12: самотните Israeli / Congress / Vance — не (несвързани или 2 издателя) ──")
th21 = tt.themes(P21["raw21"], max_n=N)
assert not any(len(t["names"]) == 1 and t["names"][0] in {"ISRAELI", "CONGRESS", "VANCE", "EISENKOT", "TRUMP"} for t in th21), [t["key"] for t in th21]
print("  ✓ " + " | ".join(t["key"] for t in th21[:8]))

print("── 4. story_group — РЕАЛНИ заглавия ──")
row = lambda src, title: {"source": src, "title": title}
rubio = [row("Financial Times", "Rubio calls Zelenskyy ‘ungrateful’ as he downplays peace deal"),                                    # 10.12
         row("AP Business", "Rubio calls Zelenskyy ‘ungrateful’ and offers a grim view of talks on the Russia-Ukraine war - AP News"),
         row("Reuters Business", "Top US diplomat Rubio raps Ukraine's Zelenskiy for \"ungrateful\" comment, urges gratitude - Reuters")]
assert tt.story_group([0, 1, 2], rubio, {"RUBIO"}) is None              # Reuters пише „Zelenskiy“ — с FT / AP споделя само „ungrateful“ → 2 издателя
duterte = [row("Financial Times", "Philippines’ Duterte faces trial on crimes against humanity charges"),                              # 30.11
           row("Reuters Business", "Ex-Philippine leader Duterte faces ICC murder trial - Reuters"),
           row("AP Business", "Ex-Philippine President Duterte faces ICC trial over drug war killings as families seek justice - AP News"),
           row("Reuters Business", "Philippines' VP Duterte to testify in her impeachment trial, lawyer says - Reuters")]
assert tt.story_group([0, 1, 2, 3], duterte, {"DUTERTE"}) == [0, 1, 2]  # „faces … trial“ — 3 издателя; дъщерята (impeachment) — извън групата
print("  ✓ Рубио — няма група (Zelenskiy / Zelenskyy); Дутерте — 3 издателя, без заглавието за импийчмънта")

print("── 5. „election“ — дума за събитие ──")
assert tt.events("New Zealand election leaves PM’s fate in hands of ex-KPMG consultant") == {"ELECTION"}                            # РЕАЛНО (27.11)
assert tt.events("Senate votes to avert shutdown") == set()                                                                         # СИНТЕТИЧНО: „votes“ не е избори
print("  ✓")
config.THEME_LONE_NAME_RULE = 0
print("ВСИЧКО МИНА")

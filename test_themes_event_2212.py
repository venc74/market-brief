"""
22.12.2026 (пакет 22.12, Г1 — допълнение по решение на Венци): държава / народност + обща дума за събитието е тема (експлозията в Сърбия, 14.12); самотна народност или
институция с несвързани заглавия — не (Israeli 21.12). Близките думи са една (explosion / blast / bomb …); държавата и народността ѝ — едно място (Serbia / Serbian).

РЕАЛНО: tests/fixtures/themes_pool_2026-12-14.json — суровият пул на 14.12 (412 заглавия; от пакет 17.12); tests/fixtures/themes_pool_2026-12-21_22.json — пуловете на 21–22.12.
СИНТЕТИЧНО (означено на реда): отделни заглавия за events() и за двойка без място.
Без мрежа. Пускане: python test_themes_event_2212.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при пускане директно
import sys, json, pathlib
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
from src import top_themes as tt
for _k in ("THEME_WORD_GROUPS_ON", "THEME_COMPOUND_ON", "THEME_PLACE_MERGE", "THEME_UNRELATED_FILTER"):   # 02.01.2027 (news-0201 д): темите по думи, едното място, т. 12 —
    setattr(config, _k, 0)                                                                                 # изключени; тук — правилата от 17.12 / 22.12 (новите — test_themes_0201)

N = config.THEME_MAX + config.THEME_MORE_MAX
P14 = json.loads((ROOT / "tests" / "fixtures" / "themes_pool_2026-12-14.json").read_text(encoding="utf-8"))["raw"]
P21 = json.loads((ROOT / "tests" / "fixtures" / "themes_pool_2026-12-21_22.json").read_text(encoding="utf-8"))

print("── 0. по подразбиране (правилото изключено, 22.12) — 14.12 както в стария код: „Serbian“ и „Serbia“ сами, без двойка със събитие ──")
assert config.THEME_LONE_NAME_RULE == 0
k0 = [t["key"] for t in tt.themes(P14, max_n=N)]
assert {"Serbian", "Serbia"} <= set(k0) and not any("explosion" in k for k in k0), k0
print("  ✓ " + " | ".join(k0[:6]))
config.THEME_LONE_NAME_RULE = 1                                                   # т. 1–3 — правилото, пуснато изрично (за варианта с една история)

print("── 1. РЕАЛНО 14.12: „Serbia–explosion“ — тема (Serbia и Serbian — едно място) ──")
th = tt.themes(P14, max_n=N)
s = next(t for t in th if t["key"] == "Serbia–explosion")
assert s["n_headlines"] >= 10 and set(s["publishers"]) >= {"Reuters", "AP"}, s
assert any("Serbian" in x["title"] for x in s["items"]) and any("Serbia " in x["title"] or "Serbia's" in x["title"] for x in s["items"])
assert not any(t["key"] in ("Serbia", "Serbian", "explosion") for t in th)
print(f"  ✓ {s['key']} — {s['n_publishers']} изд., {s['n_headlines']} загл.: «{s['headline'][:70]}»")

print("── 2. РЕАЛНО 21.12: самотна народност (Israeli) — пак не е тема; връзката GRU — Сърбия — тема ──")
pool21 = P21["raw21"]
th21 = tt.themes(pool21, max_n=N)
assert not any(t["names"] == ["ISRAELI"] or t["key"] == "Israeli" for t in th21), [t["key"] for t in th21]
assert any(set(t["names"]) >= {"SERBIA", "EXPLOSION"} for t in th21), [t["key"] for t in th21]
print("  ✓ " + " | ".join(t["key"] for t in th21[:6]))

print("── 3. events(): близките думи — една група; без място — няма двойка ──")
assert tt.events("Blasts at Serbian explosives plant kill 11") == {"EXPLOSION"}                     # РЕАЛНО заглавие (14.12)
assert tt.events("Explosion at Serbia defence facility injures 700") == {"EXPLOSION"}              # РЕАЛНО заглавие (14.12)
assert tt.events("Nvidia shares rise on AI demand") == set()                                      # СИНТЕТИЧНО
syn = [{"title": f"Trump attacks Fed over rates, part {i}", "source": src, "published": "2026-12-22T10:00Z"}       # СИНТЕТИЧНО: дума за събитие без място
       for i, src in enumerate(["Reuters Business", "AP Business", "CNBC", "Financial Times", "Reuters World", "AP Business", "CNBC"])]
assert not any("ATTACK" in t["names"] for t in tt.themes(syn, max_n=N))
print("  ✓ blast / explosion → EXPLOSION; „Trump attacks Fed“ без място — не")
print("ВСИЧКО МИНА")

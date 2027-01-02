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
for _k in ("THEME_WORD_GROUPS_ON", "THEME_COMPOUND_ON", "THEME_PLACE_MERGE", "THEME_UNRELATED_FILTER"):   # 02.01.2027 (news-0201 д): темите по думи, едното място, т. 12 —
    setattr(config, _k, 0)                                                                                 # изключени; тук — правилата от 17.12 / 22.12 (новите — test_themes_0201)
RAW = json.loads((ROOT / "tests" / "fixtures" / "themes_pool_2026-12-14.json").read_text(encoding="utf-8"))["raw"]
th = tt.themes(RAW, max_n=config.THEME_MAX + config.THEME_MORE_MAX)
keys = [t["key"] for t in th]
print("  теми:", " · ".join(keys))
assert "Man" not in keys and "City" not in keys and not any("Man" in t["names"] or "MAN" in t["names"] for t in th), keys
assert keys[0] == "Putin–Ukraine–Burnham" and "Xi–G20–China–Trump" in keys[:3]
assert not any("thriller" in t["headline"] for t in th)
# правилото е само за единичната тема — „Fed“ / „Nvidia“ остават (не се срещат с малка буква)
assert "Nvidia" in keys

# 19.12.2026 (пакет 19.12, В2) — РЕАЛНО: tests/fixtures/themes_pool_2026-12-18_1505.json (карето в 15:05 на 18.12). „Department“ (Justice / State / Labor Department — 4 несвързани заглавия)
# беше отделна тема, а едно от четирите („US Justice Department sought to question Lutnick lieutenant over role in Nvidia chip smuggling probe“) — от историята Lutnick – Nvidia.
P18 = json.loads((ROOT / "tests" / "fixtures" / "themes_pool_2026-12-18_1505.json").read_text(encoding="utf-8"))["raw"]
t18 = tt.themes(P18, max_n=config.THEME_MAX + config.THEME_MORE_MAX)
k18 = [t["key"] for t in t18]
print("  теми (18.12, 15:05):", " · ".join(k18))
assert "Department" not in k18 and k18[:3] == ["Epstein–Trump–Congress", "Burnham–House of Lords", "Lutnick–Nvidia–Senate"], k18
doj = [t["key"] for t in t18 if any("Justice Department sought to question Lutnick" in i["title"] for i in t["items"])]
assert doj == ["Lutnick–Nvidia–Senate"], doj                                                     # едно заглавие — една тема
assert not any(set(t["names"]) <= tt._EMPTY | tt._PLACES_BASE for t in th + t18)                # никоя тема не е само от празни думи / места (22.12: новите места на Г1 — само с правилото; „Serbia“ сама остава тема)
# СИНТЕТИЧНО: две празни думи заедно („Court–Supreme“) — не; с име — да
syn = [["Reuters Business", None, "Supreme Court rejects appeal on tariffs"], ["CNBC", None, "Why the Supreme Court matters for retailers"], ["AP Business", None, "Lawyers head to Supreme Court over housing"]]
assert tt.themes(syn, max_n=5) == []
assert tt.themes([[s, d, t + " as Lutnick watches"] for s, d, t in syn], max_n=5)[0]["names"].count("LUTNICK") == 1
print("ВСИЧКО МИНА")

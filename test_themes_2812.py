"""
fixes-2812, т. 3 (24.12.2026): темите на деня.
1) „Clint Eastwood“ беше тема (24.12 — № 2, 3 издателя; 23.12 — в „Още теми“) и заглавието ѝ влезе в „Значими новини“ като „добавено от кода — тема на деня“. Кино, спорт и
   личности без връзка с пазара, икономиката или наш тикър — не са тема (top_themes.soft_theme); смърт на шеф на компания или държавен глава — остава.
2) Примирието САЩ–Китай (24.12: AP, Reuters, FT, CNBC — 4 издателя) не стана тема: „US“ беше в _STOP (служебна дума) и двойката „China–US“ не се образуваше.
   Сега US е място (и „U.S.“ / „USA“) — тема само в двойка с друго място.
РЕАЛНО: tests/fixtures/news_raw_2026-12-23_24.json (news_diag.raw и темите от живите брифове на 23.12 и 24.12).
СИНТЕТИЧНО (означено на реда): заглавията за смъртта на държавен глава и за спорта с наш тикър.
Без мрежа, без data/. Пускане: python test_themes_2812.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
from src import top_themes as tt, news_aggregator as na

FX = json.loads((ROOT / "tests" / "fixtures" / "news_raw_2026-12-23_24.json").read_text(encoding="utf-8"))["days"]
N = config.THEME_MAX + config.THEME_MORE_MAX


def names(day, **cfg):
    old = {k: getattr(config, k) for k in cfg}
    try:
        for k, v in cfg.items():
            setattr(config, k, v)
        return [t["names"] for t in tt.themes(list(FX[day]["raw"]), max_n=N)]
    finally:
        for k, v in old.items():
            setattr(config, k, v)


print("── 0. изключено (THEME_SOFT_FILTER = 0, THEME_US_PLACE = 0) → темите както в живия бриф ──")
for d in FX:
    got = names(d, THEME_SOFT_FILTER=0, THEME_US_PLACE=0, THEME_WORD_GROUPS_ON=0, THEME_COMPOUND_ON=0, THEME_PLACE_MERGE=0, THEME_UNRELATED_FILTER=0)   # + 02.01.2027 (д)
    assert got[:config.THEME_MAX] == FX[d]["top_themes"], (d, got[:3], FX[d]["top_themes"])
    assert [t["names"] for t in FX[d]["top_themes_more"]] == got[config.THEME_MAX:], (d, got[config.THEME_MAX:])
print("  ✓ 23.12 и 24.12 — същите теми и „Още теми“ като на живо")

print("── 1. 24.12: Clint Eastwood — не е тема; примирието САЩ–Китай — тема № 1 (РЕАЛНО) ──")
th = tt.themes(list(FX["2026-12-24"]["raw"]), max_n=N)
keys = [t["names"] for t in th]
assert not any("EASTWOOD" in k for k in keys), keys
assert tt.SOFT_DROPPED.get("Clint–Eastwood") == 6, tt.SOFT_DROPPED
us = th[0]
assert set(us["names"][:2]) == {"CHINA", "US"} and us["n_publishers"] >= 4, us
assert "truce" in us["headline"].lower() and sum("truce" in it["title"].lower() for it in us["items"]) == 5, [it["title"] for it in us["items"]]   # + 4 други за САЩ–Китай (редкоземни, СТО)
assert keys[1:3] == [["DEMOCRATS", "TRUMP"], ["SPACEX", "UKRAINE"]], keys
print(f"  ✓ {us['headline'][:60]}… — {us['n_publishers']} издателя ({', '.join(us['publishers'])}); Clint–Eastwood — в SOFT_DROPPED (6 заглавия)")

print("── 2. 23.12: Clint Eastwood вън и от „Още теми“; останалите — без промяна (РЕАЛНО) ──")
got = names("2026-12-23")
live = FX["2026-12-23"]["top_themes"] + [t["names"] for t in FX["2026-12-23"]["top_themes_more"]]
assert [k for k in live if k not in got] == [["CLINT", "EASTWOOD"]] and [k for k in got if k not in live] == [["#ЧИПОВЕ: КОНТРОЛ НА ИЗНОСА"]], (live, got)   # 02.01.2027 (д, т. 44)
print("  ✓ отпада само Clint–Eastwood")

print("── 3. „добавено от кода — тема на деня“ — без заглавието на Clint Eastwood (РЕАЛНО) ──")
first = tt.pool_items(th[:config.THEME_MAX])
assert not any("Eastwood" in (it.get("title") or "") for it in first), [it["title"] for it in first]
print("  ✓ заглавията на темите (първи в пула) — без Eastwood")

print("── 4. правилото (СИНТЕТИЧНИ заглавия) ──")
assert tt.soft_theme(["Clint Eastwood, actor and director, 1930-2026", "Clint Eastwood rode alone in American movies: An appreciation"])
assert not tt.soft_theme(["Former Japanese prime minister Taro Aso dies at 86", "Taro Aso, former prime minister, has died"]), "смърт на държавен глава / премиер — остава"
assert not tt.soft_theme(["Ralph Lauren founder dies at 87", "Fashion icon and Ralph Lauren founder dead at 87"]), "смърт на основател — остава"
assert not tt.soft_theme(["World Cup broadcast rights sold for $4 billion", "FIFA World Cup rights go to streaming"]), "спорт с пари / права — пазар"
m = na.priority_matchers([{"ticker": "NKE", "name": "Nike Inc"}])
assert not tt.soft_theme(["Nike kits for the World Cup final", "World Cup final: Argentina wins in Nike"], m), "наш тикър — остава"
assert tt.soft_theme(["Real Madrid beat Barcelona in La Liga clasico", "La Liga: Real Madrid win 3-1"])
print("  ✓ кино / спорт — вън; смърт на премиер / основател, пари, наш тикър — остават")

print("── 5. US — само в двойка с място (СИНТЕТИЧНО) ──")
rows = [{"title": t, "source": s, "published": "2026-12-24T08:00Z"} for t, s in [
    ("US Treasury yields rise as Democrats push budget", "Reuters Business"), ("Democrats unveil US budget plan", "AP Business"),
    ("US budget: Democrats set vote", "CNBC"), ("Democrats and US budget talks", "Financial Times")]]
assert not any("US" in t["names"] for t in tt.themes(rows, max_n=N)), [t["names"] for t in tt.themes(rows, max_n=N)]
assert tt.tokens("U.S., China extend trade truce by six months") >= {"US", "CHINA"}
print("  ✓ „Democrats–US“ не е тема; „U.S.“ = US")
print("OK")

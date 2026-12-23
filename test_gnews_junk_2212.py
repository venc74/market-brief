"""
22.12.2026 (пакет 22.12, Г6): Google News — без YouTube, страници с котировки и рейтинги (6324.T, 21.12: Barron's „Harmonic Drive Systems Inc. Stock Grades | HSYDF“
и YouTube „You Look Happier Without Me - Harmonic Drive Gameplay“).

РЕАЛНО: tests/fixtures/watch_foreign_gnews_harmonic_2026-12-22.xml — Google News RSS за "Harmonic Drive" (when:4d), свален на 22.12.2026;
         tests/fixtures/robotics_list_pool_2026-12-22.json — пулът на роботиката 21–22.12; заглавията на реда на 6324.T от брифа на 21.12 (дословно в теста).
Без мрежа, без data/. Пускане: python test_gnews_junk_2212.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, time, pathlib
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
from src import news_aggregator as na, watch_monitor as wm

print("── 1. РЕАЛНО 21.12: двата реда на 6324.T ──")
assert na.is_junk("Harmonic Drive Systems Inc. Stock Grades | HSYDF", "Barron's")
assert na.is_junk("You Look Happier Without Me - Harmonic Drive Gameplay", "YouTube")
assert not na.is_junk("Dexterity, HIWIN partner to build smart robot arms for warehouses", "The Robot Report")
print("  ✓ Barron's „Stock Grades“ и YouTube — вън; The Robot Report за 2049.TW — остава")

print("── 2. РЕАЛНО 22.12: Google News за „Harmonic Drive“ ──")
raw = (ROOT / "tests" / "fixtures" / "watch_foreign_gnews_harmonic_2026-12-22.xml").read_bytes()
now = time.mktime(time.strptime("2026-12-22 16:00", "%Y-%m-%d %H:%M"))
after = wm._gnews_news("6324.T", 96, {"Harmonic Drive"}, fetch=lambda u: raw, now=now)
saved = wm._na_junk
wm._na_junk = lambda t, s: False
try:
    before = wm._gnews_news("6324.T", 96, {"Harmonic Drive"}, fetch=lambda u: raw, now=now)
finally:
    wm._na_junk = saved
print("  преди:", [(n["publisher"], n["title"]) for n in before or []])
print("  след: ", [(n["publisher"], n["title"]) for n in after or []])
assert [n["title"] for n in before or []] == ["Harmonic Drive Systems Inc. Stock Grades | HSYDF"] and after == []
print("  ✓ страницата с рейтинги — вън; „recent insider transactions“ (Yahoo) — вън и преди (is_foreign_page)")

print("── 3. РЕАЛНО: пулът на роботиката 21–22.12 ──")
d = json.loads((ROOT / "tests" / "fixtures" / "robotics_list_pool_2026-12-22.json").read_text(encoding="utf-8"))
rows = [x for v in d["by_day"].values() for x in v] + d["feeds"]
junk = sorted({r["title"] for r in rows if na.is_junk(r["title"], r.get("source"))})
print("  вън:", junk)
assert junk == sorted(["Agility Robotics Inc. Wt Stock Grades | AGLTW", "Agility Robotics, Inc. (AGLT) Stock Price, News, Quote & History",
                       "Agility Robotics, Inc. (AGLT) stock price, news, quote and history", "FF EAI Robotics Ecosystem Inc. (FFR) stock price, news, quote and history",
                       "Kraken Robotics (CVE:PNG) Stock Price Down 2.9% - Here's Why", "Top XTEND AI Robotics (XTND) Competitors 2026",
                       # 23.12.2026 (пакет 23.12, В5): страниците с данни на TradingView („… Market Cap – БОРСА:ТИКЪР“) — 3 в същия реален пул
                       "Humanoid Global Holdings Corp. Market Cap – HAN:0XM1", "Hyulim ROBOT Co., Ltd. Market Cap – KRX:090710", "Kraken Robotics Inc Market Cap – TSXV:PNG"]), junk
for t in ("What’s Behind Agility Robotics’ (AGLT) Eye-Popping 57% Rally in Just 3 Days?", "Is a Short Squeeze Brewing in Agility Robotics Stock?",
          "DCVC funds sell $5.03 million in Agility Robotics stock By Investing.com", "Agility Robotics Stock Hits New High as Morgan Stanley Puts Humanoids in Focus: What's Going On?"):
    assert t in {r["title"] for r in rows} and not na.is_junk(t, "Yahoo Finance"), t
print(f"  ✓ {len(junk)} от {len(rows)} — котировки, рейтинги, „конкуренти“, „Stock Price Down 2.9% - Here's Why“; новините за AGLT (57% ръст, short squeeze, DCVC) — остават")
print("OK")

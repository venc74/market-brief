"""
22.12.2026 (пакет 22.12, В1): видимият списък с новини в блока „Роботика“, както при крипто — по една на ред, с превод, до 10, без дубликати, от специализираните
фийдове + Google News; The Robot Report — през Google News (директният фийд дава HTTP 403 на скрипт).

РЕАЛНО: tests/fixtures/robotics_list_pool_2026-12-22.json — robotics.collect за 21–22.12 (Google News по дни + четирите фийда), свалено 22.12.
СИНТЕТИЧНО (означено): преводът (функция, която връща „[bg] …“), брифът около блока.
Без мрежа, без data/. Пускане: python test_robotics_list_2212.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib, tempfile, re
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_rob_list_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import robotics as rb, news_aggregator as na, render

d = json.loads((ROOT / "tests" / "fixtures" / "robotics_list_pool_2026-12-22.json").read_text(encoding="utf-8"))
assert config.ROBOTICS_FEEDS["The Robot Report"].startswith("https://news.google.com/rss/search?q=site:therobotreport.com")
assert {r["source"] for r in d["feeds"]} == {"The Robot Report", "TechCrunch Robotics", "Robotics & Automation News", "IEEE Spectrum Robotics"} and not d["errors"]
assert all(" - The Robot Report" not in r["title"] for r in d["feeds"]), "издателят накрая на заглавието от Google News — вън"
lo, hi = "2026-12-21T06:30Z", "2026-12-22T06:30Z"
pool = [r for r in [x for v in d["by_day"].values() for x in v] + d["feeds"] if lo <= (r.get("published") or "") <= hi
        and (rb.is_theme(r.get("title")) or (r.get("feed") and not rb._NOT.search(r["title"]) and not na.is_quote_page(r["title"])))]
names = na.priority_matchers([{"ticker": "AGLT", "name": "Agility Robotics"}, {"ticker": "XTND", "name": "XTEND AI Robotics"}, {"ticker": "HSAI", "name": "Hesai"}])
L = rb.news_list(pool, [], names)
print("── РЕАЛНО 22.12 (прозорецът 21.12 06:30 → 22.12 06:30 UTC):", len(pool), "заглавия →", len(L), "реда ──")
for n in L:
    print("  ", n["source"][:26].ljust(26), "|", n["headline"][:100])
assert len(L) == 10 and len({n["headline"] for n in L}) == 10
assert L[0].get("source") in config.ROBOTICS_FEEDS and L[1]["source"] not in config.ROBOTICS_FEEDS, "поред: специализиран фийд, Google News с име от кошницата"
assert "Sherpa Mobile Robotics" not in [n["headline"] for n in L], "под 4 думи — страница на компания"
# една история от два източника — един ред (СИНТЕТИЧНО: второ заглавие от друг издател)
twin = [{"title": "Agility Robotics raises $400 million to scale humanoid Digit", "source": "A", "published": "2026-12-22T01:00Z"},
        {"title": "Agility Robotics raises $400 million to scale its humanoid robot Digit", "source": "B", "published": "2026-12-22T02:00Z"}]
T = rb.news_list(twin, [], names)
assert len(T) == 1 and T[0]["also"] == [{"source": "A", "headline": twin[0]["title"]}], T
# темата в новините — първа
F = rb.news_list(pool, [L[5]["headline"]], names)
assert F[0]["headline"] == L[5]["headline"]
print("  ✓ до 10, без дубликати, поред фийд / Google News, една история — един ред, темата — първа")

print("── преводът и блокът (СИНТЕТИЧЕН превод) ──")
rows = copy.deepcopy(L)
def fake(system, user):                                                        # СИНТЕТИЧНО: „преводът“ връща оригинала — минава проверката на числата и имената
    items = json.loads(user[user.index("ЗАГЛАВИЯ:") + len("ЗАГЛАВИЯ:"):])
    return json.dumps({"bg": [x["t"] for x in items]}, ensure_ascii=False)
rep = rb.finish_list(rows, names, translate_fn=fake)
assert rep["ok"] + len(rep["skipped"]) == 10 and rep["ok"] >= 5, rep          # синтетичният „превод“ (оригиналът) не минава проверката на мащаба при „million“
assert all("headline_bg" in r or "translation_note" in r for r in rows) and any(r.get("ours") == ["AGLT"] for r in rows)
brief = {"robotics": {"members": [], "news": {"ok": True, "stories": [], "list": rows, "list_pool": len(pool)}, "basket": {}}}
c = render.robotics_ctx(brief)
assert c["open"] and len(c["list"]) == 10
e = render._robotics_email(brief)
assert e.count("наши тикъри") == 10 and rows[0]["headline"].replace("’", "&#x27;")[:20] in e or rows[0]["headline"][:20] in e
print("  ✓ блокът е отворен; в имейла — 10 реда с превода / бележката")
print("OK")

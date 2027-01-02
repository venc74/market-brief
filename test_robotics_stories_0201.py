"""
02.01.2027 (news-0201 т. 6): историите в роботиката на главната (robotics.stories — 28.12: BYD / Horizon, 13 изд.; Agility, 9 изд.) — във вида на другите новини:
точка, заглавие, превод, „издател · +N издателя (…)“, час; най-отгоре, в общия таван ROBOTICS_MAIN_ROWS; в одита — и „история: N издателя, M заглавия“.
Стар бриф (историята без „also“) — сбитият ред, както до 02.01.
РЕАЛНО: tests/fixtures/robotics_stories_news0201_2026-12-28.json.gz — brief["robotics"] от 28.12 07:30 и издателите на двете истории от паметта (бележката е във файла);
        tests/fixtures/brief_2026-12-23.json.gz — рамката на страницата (истинският бриф от 23.12; „Роботика“ се заменя с тази от 28.12).
СИНТЕТИЧНО — означено на реда: „преводът“ (връща оригинала), два реда от един издател.
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, gzip, copy, io, contextlib, pathlib, tempfile
ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory()
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import robotics as rb, render
sys.path.insert(0, str(ROOT / "tools"))
import page_text

FX = ROOT / "tests" / "fixtures"
R = json.loads(gzip.decompress((FX / "robotics_stories_news0201_2026-12-28.json.gz").read_bytes()))
FRAME = json.loads(gzip.decompress((FX / "brief_2026-12-23.json.gz").read_bytes()))


def with_rows(s):
    """Редовете на историята: представителното + 3-те записани + останалите издатели от паметта (без заглавие)."""
    rows = [{"title": s["headline"], "source": s["source"], "published": s["published"]}] + [dict(x) for x in s.get("items") or []]
    for d0, by in sorted(R["story_publishers"][s["key"]].items()):
        for ps in by.values():
            rows += [{"title": None, "source": p, "published": d0 + "T23:59Z"} for p in ps or []]
    return {**s, "rows": rows}


print("── 1. story_also: другите издатели — по един, без представителния; броят = n_publishers − 1 (РЕАЛНО) ──")
st = [with_rows(s) for s in copy.deepcopy(R["robotics"]["news"]["stories"])]
for s in st:
    s["also"] = rb.story_also(s)
    s.pop("rows")
byd, agl = st
assert [s["key"] for s in st] == ["Horizon–BYD", "Agility"] and (byd["n_publishers"], agl["n_publishers"]) == (13, 9)
assert len(byd["also"]) == 12 and len(agl["also"]) == 8, (len(byd["also"]), len(agl["also"]))
assert "AutoNext.co" not in [a["source"] for a in byd["also"]] and len({a["source"] for a in byd["also"]}) == 12
assert byd["also"][0] == {"source": "GlobalChinaEV", "headline": "BYD to raise Horizon Robotics stake with HK$390 million subscription", "published": "2026-12-27T13:44Z"}, byd["also"][0]
two = rb.story_also({"source": "Reuters", "rows": [{"title": "a", "source": "Reuters", "published": "1"}, {"title": "b", "source": "Bloomberg", "published": "2"},
                                                   {"title": "c", "source": "Bloomberg", "published": "3"}]})   # СИНТЕТИЧНО: два реда от един издател
assert [a["headline"] for a in two] == ["b"], two
print(f"  ✓ BYD / Horizon: +{len(byd['also'])} издателя (първият — GlobalChinaEV, със заглавието); Agility: +{len(agl['also'])}")

print("── 2. преводът — и на историите, заедно със списъка (СИНТЕТИЧЕН превод) ──")
def fake(system, user):                                                        # СИНТЕТИЧНО: „преводът“ връща оригинала
    items = json.loads(user[user.index("ЗАГЛАВИЯ:") + len("ЗАГЛАВИЯ:"):])
    return json.dumps({"bg": ["[BG] " + x["t"] for x in items]}, ensure_ascii=False)
rob = copy.deepcopy(R["robotics"])
rob["news"]["stories"] = st
rep = rb.finish_list(list(rob["news"]["stories"]), [], translate_fn=fake)
assert all("ours" in s for s in st) and all(s.get("headline_bg") == "[BG] " + s["headline"] for s in st), [(s.get("headline_bg"), s.get("translation_note")) for s in st]
print(f"  ✓ {rep['ok']} от {rep['n']} истории — с превода")

print("── 3. главната и одитът (РЕАЛНО 28.12 в рамката от 23.12) ──")
br = copy.deepcopy(FRAME); br["robotics"] = rob
with contextlib.redirect_stdout(io.StringIO()):
    audit = render.render_dashboard(br, publish=False)
main = (config.DOCS_DIR / "index.html").read_text(encoding="utf-8")
c = render.robotics_ctx(br)
assert [s["key"] for s in c["main_stories"]] == ["Horizon–BYD", "Agility"] and len(c["main_list"]) == config.ROBOTICS_MAIN_ROWS - 2 and c["main_more"] == 4


def block(page):
    i = page.index("Тема: Роботика")
    return page[i:page.index("</section>", i)]


bm, ba = block(main), block(audit)
assert bm.count('class="news-item"') == config.ROBOTICS_MAIN_ROWS, bm.count('class="news-item"')
assert 'class="news-list robotics-stories"' in bm and bm.index("robotics-stories") < bm.index("Ново име в темата") < bm.index("Doosan Robotics")
assert "BYD buys more of Horizon Robotics, the chipmaker Volkswagen backs</a>" in bm and "· +12 издателя (GlobalChinaEV, Finimize" in bm and "· +8 издателя (" in bm
assert "[BG] BYD buys more of Horizon Robotics" in bm and "AutoNext.co · 27.12 12:31 UTC" in bm
assert "13 издателя, 19 заглавия" not in bm and "„BYD buys more" not in bm, "главната — без сбития ред"
assert "история: 13 издателя, 19 заглавия" in ba and "история: 9 издателя, 12 заглавия" in ba
lm, la = page_text.lines(bm), set(page_text.lines(ba))
assert [x for x in lm if x not in la and not x.startswith("още ")] == [], [x for x in lm if x not in la]
print("  ✓ главната: 2 истории най-отгоре (точка, заглавие, превод, +N издателя, час) + 3 новини = 5; одитът — и „история: N издателя, M заглавия“; главната ⊆ одит")

print("── 4. имейлът — като главната ──")
e = render._robotics_email(br)
assert "BYD buys more of Horizon Robotics" in e and "+12 издателя" in e and "[BG] BYD buys more" in e and "(AutoNext.co · 13 издателя" not in e, e[:600]
assert e.index("BYD buys more") < e.index("Ново име в темата") < e.index("Doosan Robotics")
print("  ✓ историята — с превода и „+12 издателя“, преди новите имена и новините")

print("── 5. стар бриф (историята без „also“) — сбитият ред, както до 02.01 (РЕАЛНО 28.12 както е записан) ──")
old = copy.deepcopy(FRAME); old["robotics"] = copy.deepcopy(R["robotics"])
for f in config.DOCS_DIR.glob("*.html"):
    f.unlink()
with contextlib.redirect_stdout(io.StringIO()):
    render.render_dashboard(old, publish=False)
om = block((config.DOCS_DIR / "index.html").read_text(encoding="utf-8"))
assert "robotics-stories" not in om and "(AutoNext.co, 27.12 12:31 UTC · 13 издателя, 19 заглавия)" in om and om.count('class="news-item"') == config.ROBOTICS_MAIN_ROWS - 2
eo = render._robotics_email(old)
assert "(AutoNext.co · 13 издателя)" in eo
print("  ✓ „„BYD buys more …“ (AutoNext.co, 27.12 12:31 UTC · 13 издателя, 19 заглавия)“ — и в имейла")
print("OK")

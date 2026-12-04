"""
04.12.2026 (пакет 30.11–04.12, А4): Топ темите и заглавията за нашите тикъри ВИНАГИ са сред показаните новини. Случаят Бъфет: на 02.12 темата „Warren–Buffett“ и на 03.12
„Buffett–Berkshire–Warren“ бяха в „Топ теми“, но не и сред 8-те новини, а BRK-B е наш. Сега кодът добавя пропуснатото (news_aggregator.must_show) с етикет „добавено от кода — …“.
Попътно: „Watson“ (WTW — Willis Towers Watson) — 2 от 2 фалшиви по историята (NFL, 01.12) → общите думи.

РЕАЛНО: tests/fixtures/news_force_2026-12-02.json — показаните новини, темите, пулът към модела (100 заглавия) и тикърите с попадения от брифовете на 02.12 и 03.12; заглавията
с „Watson“ от пула на 01.12 и името на WTW.
Измерване (04.12, брифовете 20.11–04.12, записаните пулове): кодът би добавил 3–5 реда на ден — 13 за теми, 23 за тикъри за 9 брифа; таванът (8) не се достига.
СИНТЕТИЧНО (означено): т. 4 — отговорът на модела (индексите на реално показаните 8 заглавия) и „преводът“ (оригиналът); т. 5 — рамката на брифа от 19.10; таванът 2 в т. 3.
Пускане: python run_tests.py test_news_force
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, re, io, contextlib, pathlib, tempfile, html as _h
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_newsforce_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
config.NEWS_AI_WHY, config.NEWS_TRANSLATE = 0, 1
from src import news_aggregator as na, ai_brief, translate as tr, render

FX = json.loads((ROOT / "tests" / "fixtures" / "news_force_2026-12-02.json").read_text(encoding="utf-8"))
D2, D3 = FX["days"]["2026-12-02"], FX["days"]["2026-12-03"]
pool = lambda d: [{"source": p[0], "published": p[1], "title": p[2]} for p in d["pool"]]

print("── 1. РЕАЛНО 02.12: темата за Бъфет — добавена; BRK-B — покрит от „също“ на темата ──")
assert config.NEWS_FORCE_SHOWN == 1 and config.NEWS_FORCE_MAX == 8
m2 = na.priority_matchers(D2["priority"])
shown2 = [n["headline"] for n in D2["news"]]
assert not any("Buffett" in h or "Berkshire" in h for h in shown2)                                   # до 04.12: нито дума за Бъфет сред 8-те
rows, left = na.must_show(D2["news"], D2["top_themes"], pool(D2), m2)
got = [(r["forced"], r.get("forced_theme"), na.priority_hits(r["headline"], m2)) for r in rows]
assert got == [("theme", "Warren–Buffett", []), ("ours", None, ["ANT"]), ("ours", None, ["CRM"]), ("ours", None, ["MRVL"])] and left == [], got
assert rows[0]["headline"] == "Warren Buffett, the billionaire sage of investing, dies at age 96"
assert any("Berkshire" in a["headline"] for a in rows[0]["also"])                                     # BRK-B — в „също“ на темата → без втори ред
print(f"  ✓ „{rows[0]['headline']}“ (тема „Warren–Buffett“) + ANT, CRM, MRVL; BRK-B — в „също“ на темата")

print("── 2. РЕАЛНО 03.12: темата „Buffett–Berkshire–Warren“; нашите — по един ред ──")
m3 = na.priority_matchers(D3["priority"])
rows3, left3 = na.must_show(D3["news"], D3["top_themes"], pool(D3), m3)
got3 = [(r["forced"], r.get("forced_theme") or na.priority_hits(r["headline"], m3)[0]) for r in rows3]
assert got3 == [("theme", "Buffett–Berkshire–Warren"), ("ours", "AAPL"), ("ours", "ACN"), ("ours", "ANT"), ("ours", "EG")], got3
ant = next(r for r in rows3 if na.priority_hits(r["headline"], m3) == ["ANT"])
assert ant["headline"] == "Anthropic, others support US post-quantum encryption guidance - Reuters"
eg = next(r for r in rows3 if na.priority_hits(r["headline"], m3) == ["EG"])
assert eg["headline"].startswith("India to add 800 tech centres") and "Everest Group says" in eg["headline"]      # известен омоним (консултантската Everest Group) — в доклада
print(f"  ✓ {len(rows3)} реда; ANT — „{ant['headline']}“; EG — омоним („Everest Group says“), остава")

print("── 3. „Watson“ вече не е WTW (РЕАЛНО 01.12); таванът (СИНТЕТИЧНО: 2) ──")
mw = na.priority_matchers([{"ticker": "WTW", "name": FX["wtw_name_0112"]}])
assert [na.priority_hits(p[2], mw) for p in FX["watson_0112"]] == [[], []]
assert na.priority_hits("Willis Towers Watson to buy broker", mw) == ["WTW"]                          # СИНТЕТИЧНО: пълното име — както досега
r2, l2 = na.must_show(D3["news"], D3["top_themes"], pool(D3), m3, max_extra=2)
assert [r["forced"] for r in r2] == ["theme", "ours"] and l2 == ["ACN", "ANT", "EG"], l2
print("  ✓ „Browns' Deshaun Watson …“ — без WTW; над тавана → „без място: ACN, ANT, EG“")

print("── 4. select(): 8-те на модела + добавените от кода (СИНТЕТИЧЕН отговор — индексите на реално показаните на 02.12) ──")
P2 = pool(D2)
idx = [next(i for i, p in enumerate(P2) if p["title"] == h) for h in shown2]


def fake(system, user, max_tokens=4000, **k):
    if system == tr.SYSTEM:
        items = json.loads(user.split("ЗАГЛАВИЯ:\n", 1)[1])
        return json.dumps({"bg": [x["t"] for x in items]}, ensure_ascii=False)
    return json.dumps({"news": [{"i": i, "h": " ".join(P2[i]["title"].split()[:6])} for i in idx]}, ensure_ascii=False)


na.LAST_THEMES.clear(); na.LAST_THEMES.extend(D2["top_themes"]); na.LAST_FRONT.clear()
orig = ai_brief._call_claude
ai_brief._call_claude = fake
try:
    with contextlib.redirect_stdout(io.StringIO()):
        out = na.select(P2, P2, m2, 8)
finally:
    ai_brief._call_claude = orig
DIAG = copy.deepcopy(na.LAST_DIAG)
assert out["path"] == "ai" and len(out["news"]) == 12 and [n.get("forced") for n in out["news"][8:]] == ["theme", "ours", "ours", "ours"], [n.get("forced") for n in out["news"]]
assert na.LAST_DIAG["forced"] == {"theme": 1, "ours": 3} and na.LAST_DIAG["forced_left"] == [] and na.LAST_DIAG["kept"] == 12
assert out["news"][8]["ours"] == ["BRK-B"] or "BRK-B" in out["news"][8]["ours"], out["news"][8]["ours"]   # „наши тикъри“ под реда на темата — BRK-B (от „също“)
config.NEWS_FORCE_SHOWN = 0
ai_brief._call_claude = fake
try:
    with contextlib.redirect_stdout(io.StringIO()):
        off = na.select(P2, P2, m2, 8)
finally:
    ai_brief._call_claude = orig
    config.NEWS_FORCE_SHOWN = 1
assert len(off["news"]) == 8 and "forced" not in json.dumps(off["news"])
print("  ✓ 8 + 4 (тема, ANT, CRM, MRVL); LAST_DIAG[\"forced\"] = {theme: 1, ours: 3}; с NEWS_FORCE_SHOWN=0 — 8, както досега")

print("── 5. страницата и имейлът: етикетът и редът под новините (СИНТЕТИЧНО: рамката от 19.10) ──")
B = json.loads((ROOT / "tests" / "fixtures" / "brief_2026-10-19.json").read_text(encoding="utf-8"))
br = copy.deepcopy(B)
br["news"] = out["news"]
br["news_diag"] = DIAG
with contextlib.redirect_stdout(io.StringIO()):
    page = render.render_dashboard(br, publish=False)
txt = re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", page)))
assert "Warren Buffett, the billionaire sage of investing, dies at age 96" in txt and "добавено от кода — тема на деня „Warren–Buffett“" in txt, txt[:200]
assert txt.count("добавено от кода — наш тикър") == 3
note = render.news_pool_note({"to_model": {"Reuters": 50}, "pool_used": 100, "pool_total": 214}, DIAG)
assert "кодът добави 1 за темите на деня, 3 за нашите тикъри (моделът ги пропусна)" in note and "показани 12" in note, note
assert "без място (таванът 8): ACN, ANT" in render.news_pool_note({"to_model": {"Reuters": 50}}, {**DIAG, "forced_left": ["ACN", "ANT"]})
mail = render.news_meta_email(out["news"][8])
assert "добавено от кода — тема на деня „Warren–Buffett“" in _h.unescape(mail)
assert render.news_meta({"headline": "x", "ours": []})["forced"] is None                                # стар ред — без етикет
print(f"  ✓ етикетът на страницата и в имейла; «…{note[note.find('кодът добави'):]}»")
print("\n✅ test_news_force: всичко мина")

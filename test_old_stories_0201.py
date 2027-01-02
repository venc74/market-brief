"""
02.01.2027 (news-0201 г): стари и повторени истории — т. 4 (събитие, показано на главната в предишен бриф; датата на решението на FDA от openFDA), т. 28 (същата компания
набира пари — една история, независимо от сумата), т. 29 (общите думи — само при същата компания), т. 20 (звеното на майката = дъщерното ѝ дружество).
РЕАЛНО: tests/fixtures/old_stories_news0201_2026-12-31.json.gz — отговорите на openFDA drugsfda (свалени на 02.01.2027, данните — към 29.12.2026), брифовете 24.12 и
28–31.12.2026 (биотехът, заглавията за Robbyant / Ant Group / Physical Intelligence от роботиката) и съставът на KOID / BOTZ / ROBO от test_robotics.
СИНТЕТИЧНО — означено на място: различен рунд, инвеститор вместо компанията, която набира пари, друго лекарство на същото дружество, openFDA с по-стари данни / без отговор.
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import copy, datetime as dt, gzip, json, pathlib, sys, tempfile
ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_old_stories_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import biotech, fda_dates, news_quality as nq, render, robotics as rb
FX = ROOT / "tests" / "fixtures"
D = json.loads(gzip.decompress((FX / "old_stories_news0201_2026-12-31.json.gz").read_bytes()))
OF = D["openfda"]


def rec_fetch(name):
    if name in OF:
        return OF[name]
    return {"error": {"code": "NOT_FOUND"}}


# 1. т. 29 — Physical Intelligence ≠ „Ant Group's robot-brain firm …“ (РЕАЛНО: 29.12 на главната, 30.12 — отхвърлена като „показана на 29.12“)
ant = D["rob_list_2026-12-29"][0]["headline"]
story = D["rob_story_2026-12-29"][0]["headline"]
legacy = [{"date": "2026-12-29", "w": sorted(nq.words(ant)), "n": sorted(nq.nums(ant))}, {"date": "2026-12-29", "w": sorted(nq.words(story)), "n": sorted(nq.nums(story))}]
mem = nq.remember([], [{"headline": ant}, {"headline": story}], "2026-12-29", co_fn=nq.co_pair())
pi = next(h for s, p, h in D["rob_rows"] if h.startswith("Physical Intelligence"))
kw = lambda h: {"cos": nq.story_cos(h), "fund": nq.funding_of(h)}
assert nq.repeat_of(pi, legacy, "2026-12-30") == "2026-12-29", "до 02.01: 4 общи думи — „стара история“"
assert nq.repeat_of(pi, legacy, "2026-12-30", **kw(pi)) is None and nq.repeat_of(pi, mem, "2026-12-30", **kw(pi)) is None, "т. 29: друга компания — не е стара"
config.NEWS_STORY_SAME_CO_ONLY = 0
assert nq.repeat_of(pi, mem, "2026-12-30", **kw(pi)) == "2026-12-29", "0 — както до 02.01"
config.NEWS_STORY_SAME_CO_ONLY = 1
print("  ✓ т. 29: „Physical Intelligence Raises $1.5 Billion …“ (30.12) — нова; до 02.01 — „стара история — показана на 29.12“ по думите „raises / billion / robot / intelligence“")

# 2. т. 28 — Robbyant с друга сума (РЕАЛНО: 30.12 — $898M, $890M, $896M; 31.12 — $900M, „Ant Group Firm“), срещу паметта от 29.12 — и стара, и нова
rob = {h: (s, p) for s, p, h in D["rob_rows"]}
old30 = ["Ant-linked Robbyant Raises $898M for Robot AI", "Robbyant raises $890M to build a general-purpose robot ‘brain’",
         "Alibaba’s (BABA) Robotics Unit Robbyant Raises $896M to Develop Humanoid Brains", "Alibaba-Backed Ant Unit Raises RMB 6 Billion for Humanoid Expansion"]
for h in old30:
    assert h in rob, h
    assert nq.repeat_of(h, mem, "2026-12-30", **kw(h)) == "2026-12-29", h
    assert nq.repeat_of(h, legacy, "2026-12-30", **kw(h)) == "2026-12-29", ("стар запис (само думите)", h)
config.NEWS_STORY_SAME_CO_DAYS = 0
miss = [h for h in old30 if not nq.repeat_of(h, mem, "2026-12-30", cos=nq.story_cos(h))]
config.NEWS_STORY_SAME_CO_DAYS = 7
assert miss, "0 — само думите и числата, както до 02.01 — поне едно от тях минава като ново"
ant31 = "China Robot AI Funding: Ant Group Firm Raises $900M; Fridge Success Is 13% in Unfamiliar Tests"
assert ant31 in rob and nq.repeat_of(ant31, mem, "2026-12-31", **kw(ant31)) == "2026-12-29", "звеното на Ant Group — същата сделка"
# СИНТЕТИЧНО: нов рунд; инвеститорът не е компанията, която набира пари; след 7 дни
assert nq.repeat_of("Robbyant Raises $300 Million Series B for Humanoid Robots", nq.remember([], [{"headline": story}], "2026-12-29", co_fn=nq.co_pair()), "2026-12-31",
                    **kw("Robbyant Raises $300 Million Series B for Humanoid Robots")) is None, "Series A ≠ Series B — нов рунд"
inv = nq.remember([], [{"headline": "Nvidia invests in Figure AI's $1B funding round"}], "2026-12-29", co_fn=nq.co_pair())
h_inv = "Nvidia leads €2 billion financing of French lab Mistral"
assert not nq.funding_of(h_inv)[0] and nq.repeat_of(h_inv, inv, "2026-12-30", **kw(h_inv)) is None, "инвеститорът не е компанията, която набира пари — т. 28 не важи"
assert nq.repeat_of(old30[0], mem, "2027-01-07", **kw(old30[0])) is None, "след NEWS_QUALITY_REPEAT_DAYS — паметта е изтекла"
# в деня: трите реда на 30.12 — един ред (judge, без памет)
rows30 = [{"headline": h, "source": rob[h][0], "published": rob[h][1]} for h in old30[:3]]
q = nq.judge(rows30, today="2026-12-30", on_topic=lambda t: True)
assert len(q["list"]) == 1 and len(q["list"][0]["also"]) == 2, [(x["headline"], len(x.get("also") or [])) for x in q["list"]]
config.NEWS_STORY_SAME_CO_DAYS = 0
q0 = nq.judge(copy.deepcopy(rows30), today="2026-12-30", on_topic=lambda t: True)
config.NEWS_STORY_SAME_CO_DAYS = 7
assert len(q0["list"]) == 3, "0 — три реда, както на 30.12"
print("  ✓ т. 28: Robbyant $898M / $890M / $896M / RMB 6 млрд (30.12) и „Ant Group Firm Raises $900M“ (31.12) — стара история от 29.12; в деня — един ред; Series B — нов рунд")

# 3. т. 20 — историята и редът в списъка: „Ant Group's robot-brain firm raises 6 billion yuan“ ≈ „Robbyant Raises $840 Million“ (РЕАЛНО, 29.12 — два реда на главната)
assert nq.same_funding(nq.funding_of(ant), nq.funding_of(story)), (nq.funding_of(ant), nq.funding_of(story))
assert not nq.same_funding(nq.funding_of(ant), nq.funding_of("Ant Group raises $2B in bond sale")), "СИНТЕТИЧНО: самата майка набира пари — не е звеното"
TXT = {"KOID": (FX / "robotics_koid_2026-12-18.csv").read_text(encoding="utf-8"), "BOTZ": (FX / "robotics_botz_2026-12-18.csv").read_text(encoding="utf-8"),
       "ROBO": (FX / "robotics_robo_2026-12-19.html").read_text(encoding="utf-8")}
MOV = json.loads((FX / "robotics_moves_2026-12.json").read_text(encoding="utf-8"))
KNOWN = set(MOV["2026-12-18"]) | {"NVDA", "TSLA"}
FF = {f: rb.PARSERS[f](TXT[f], KNOWN) for f in TXT}
fnd = lambda f, day, known: {"as_of": FF[f][0], "rows": FF[f][1]}
items = [{"title": h, "source": s, "published": p} for s, p, h in D["rob_rows"] if "2026-12-29T06:30Z" <= p < "2026-12-30T06:30Z"]
col = lambda days: ({d.isoformat(): [r for r in items if r["published"][:10] == d.isoformat()] for d in days}, [], {})
NOW, SINCE = dt.datetime(2026, 12, 30, 6, 30, tzinfo=dt.timezone.utc), dt.datetime(2026, 12, 29, 6, 30, tzinfo=dt.timezone.utc)
r = rb.build("2026-12-30", SINCE, {}, [], now=NOW, collect_fn=col, fund_fn=fnd, yahoo_fn=lambda s: {x: False for x in s}, cap_fn=False)
nw = r["news"]
sts = [s for s in nw.get("stories") or [] if s.get("why_in")]
assert len(sts) == 1 and "Robbyant" in sts[0]["headline"], [s.get("headline") for s in nw.get("stories") or []]
assert not any("Ant Unit" in x["headline"] or "Ant Group-Founded" in x["headline"] for x in nw["list"]), [x["headline"] for x in nw["list"]]
same = [x for x in nw["rejected"] if x["why"].startswith("същата история като")]
assert {x["headline"] for x in same} == {"Alibaba-Backed Ant Unit Raises RMB 6 Billion for Humanoid Expansion", "Ant Group-Founded AI Startup Raises $840M for Robot Model Development"}, same
assert [x["headline"] for x in nw["list"]] == ["Physical Intelligence Raises $1.5 Billion for Robot AI: Reports"], [x["headline"] for x in nw["list"]]
print(f"  ✓ т. 20: историята „{sts[0]['headline'][:50]} …“ — и звеното на Ant в другите заглавия („Alibaba-Backed Ant Unit …“) е същата сделка (в одита); Physical Intelligence — в списъка")

# 4. т. 4 — събитие, показано на главната в предишен бриф (РЕАЛНО: Viatris — 24.12 и 28.12 на главната)
b24 = D["brief_2026-12-24"]
(config.DATA_DIR / "2026-12-24.json").write_text(json.dumps(b24, ensure_ascii=False), encoding="utf-8")
seed = nq.seed_from_briefs("biotech", "2026-12-28")
assert any(s.get("t") == "ev" and s.get("ek") == "VTRS" and s.get("kind") == "approval" for s in seed), [s for s in seed if s.get("t") == "ev"][:3]
ev28 = {e["ticker"]: e for e in D["ev_2026-12-28"]}
assert nq.event_repeat(ev28["VTRS"], seed, "2026-12-28", nq.story_keys) == "2026-12-24", "Viatris — втори ден"
assert nq.event_repeat(ev28["GILD"], seed, "2026-12-28", nq.story_keys) is None, "Zenddmya — не е показано"
other = {**ev28["VTRS"], "headline": "FDA approves Viatris' Tyrvaya for dry eye", "all": ["FDA approves Viatris' Tyrvaya for dry eye"]}    # СИНТЕТИЧНО: друго лекарство
assert nq.event_repeat(other, seed, "2026-12-28", nq.story_keys) is None, "друго лекарство на същото дружество — ново"
e = {**ev28["VTRS"], "repeat_ev": "2026-12-24"}
assert biotech.main_candidates([e, ev28["GILD"]]) == [ev28["GILD"]]
ctx = render.biotech_ctx({"biotech": {"events": [e], "news": {"list": []}}, "names": {}})
assert "вече показано на 24.12 — само в одита" in json.dumps(ctx, ensure_ascii=False), ctx
config.NEWS_EVENT_REPEAT = 0
assert nq.event_repeat(ev28["VTRS"], seed, "2026-12-28", nq.story_keys) is None
config.NEWS_EVENT_REPEAT = 1
print("  ✓ т. 4: „US FDA approves Viatris' non-opioid pain treatment“ (28.12) — вече показано на 24.12, само в одита; Zenddmya — остава")

# 5. т. 4 — датата на решението на FDA (РЕАЛНО: openFDA към 29.12 — amivantamab: 05.11 и 22.12; Zenddmya / Carvykti / Casgevy / Kladglo — няма запис)
since29 = dt.datetime.fromisoformat(D["since_2026-12-29"])
amiv = copy.deepcopy(D["news_2026-12-29"])
keep, rej = biotech.fda_check([], amiv, "2026-12-29", since29, nq.story_keys, rec_fetch)
assert not keep and rej and "22.12" in rej[0]["why"] and "към 29.12" in rej[0]["why"] and rej[0]["why"].startswith("стара история"), rej
FCACHE = config.DATA_DIR / fda_dates.CACHE_NAME
assert FCACHE.exists() and "AMIVANTAMAB" in FCACHE.read_text(encoding="utf-8"), "кешът за деня (повторно пускане — без нова заявка)"
evs = copy.deepcopy(D["ev_2026-12-28"])
biotech.fda_check(evs, [], "2026-12-28", dt.datetime.fromisoformat(D["since_2026-12-28"]), nq.story_keys, rec_fetch)
z = next(x for x in evs if x["ticker"] == "GILD"); v = next(x for x in evs if x["ticker"] == "VTRS")
assert z.get("fda_note") == "датата не е сверена — няма запис в openFDA" and not z.get("fda_old"), z.get("fda_note")
assert v.get("fda_note") == "датата не е сверена — в заглавието няма име на лекарство", v.get("fda_note")
# СИНТЕТИЧНО: openFDA с данни отпреди новината — не се сверява; без отговор — „не отговори“, брифът продължава
FCACHE.unlink(missing_ok=True)
stale = copy.deepcopy(OF["AMIVANTAMAB"]); stale["meta"]["last_updated"] = "2026-12-20"
k2, r2 = biotech.fda_check([], copy.deepcopy(D["news_2026-12-29"]), "2026-12-29", since29, nq.story_keys, lambda n: stale if n == "AMIVANTAMAB" else rec_fetch(n))
assert not r2 and k2[0]["fda_note"].startswith("датата не е сверена — данните на openFDA са към 20.12"), k2[0].get("fda_note")

def boom(n):
    raise TimeoutError("timed out")
FCACHE.unlink()
k3, r3 = biotech.fda_check([], copy.deepcopy(D["news_2026-12-29"]), "2026-12-29", since29, nq.story_keys, boom)
assert not r3 and k3[0]["fda_note"].startswith("датата не е сверена — openFDA не отговори"), k3[0].get("fda_note")
# СИНТЕТИЧНО: прясно решение (бриф на 23.12 — решението от 22.12 е в деня преди предишния бриф) — остава без бележка
FCACHE.unlink(missing_ok=True)
k4, r4 = biotech.fda_check([], copy.deepcopy(D["news_2026-12-29"]), "2026-12-23", dt.datetime(2026, 12, 22, 6, 30, tzinfo=dt.timezone.utc), nq.story_keys, rec_fetch)
assert not r4 and not k4[0].get("fda_note") and k4[0].get("fda_checked") == "2026-12-22", k4[0]
# таванът на заявките
calls = []
chk = fda_dates.Checker("2026-12-29", fetch_fn=lambda n: calls.append(n) or rec_fetch(n))
config.NEWS_FDA_MAX_NAMES = 1
vv = chk.verdict(["FDA approves Zenddmya for certain myeloma patients", "FDA Approves Casgevy"], None, since29, nq.story_keys)
config.NEWS_FDA_MAX_NAMES = 12
assert len(calls) == 1 and vv["note"].startswith("датата не е сверена"), (calls, vv)
# на страницата: бележката до реда (одит и главна)
page = render.biotech_ctx({"biotech": {"events": [z], "news": {"list": []}}, "names": {}})
assert "датата не е сверена — няма запис в openFDA" in json.dumps(page, ensure_ascii=False), page
print("  ✓ т. 4: „FDA Approves Amivantamab-Hyaluronidase for Advanced HNSCC“ (29.12) — стара история (решение 22.12, openFDA към 29.12); Zenddmya — „датата не е сверена — няма запис“")
print("OK")

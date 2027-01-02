"""
02.01.2027 (news-0201 в), т. 27 / 38 / 39 / 40 / 43): изпуснатите новини.

РЕАЛНО: tests/fixtures/missed_news_news0201_2026-12-31.json.gz — заглавията и дневните бари от брифовете 30–31.12.2026 (бележката е във файла).
СИНТЕТИЧНО (означено на място): отделни заглавия за границите на правилата.
Пускане: python test_missed_news_0201.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — без мрежа и без тайни и при „python test_x.py“
import gzip, json, pathlib, sys, tempfile
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_missed_")
config.DATA_DIR = config.DOCS_DIR = pathlib.Path(_tmp.name)
from src import biotech, company_tickers as ct, news_aggregator as na, news_quality as nq

FX = json.loads(gzip.decompress((ROOT / "tests" / "fixtures" / "missed_news_news0201_2026-12-31.json.gz").read_bytes()))
D30 = FX["2026-12-30"]


def pct(raw):
    return {"pct": (raw[3] / raw[5] - 1) * 100, "date": "2026-12-29"}


print("── 1. т. 27: Moderna / Arbutus (30.12) — трите заглавия са една история, съдът е събитие, ходът в деня на новината се брои (РЕАЛНИ заглавия и бари) ──")
rows = [{k: x[k] for k in ("headline", "source", "published")} for x in D30["bio_rejected"]]
assert len(rows) == 3 and all(x["why"] for x in D30["bio_rejected"])          # в брифа от 30.12 — и трите в одита, поотделно
moves = {t: pct(D30["bar_raw_2026-12-29"][t]) for t in ("MRNA", "ABUS")}
assert round(moves["MRNA"]["pct"], 1) == 6.9 and round(moves["ABUS"]["pct"], 1) == -18.2
m = na.priority_matchers([{"ticker": "MRNA", "name": "Moderna"}, {"ticker": "ABUS", "name": "Arbutus Biopharma"}])
q = nq.judge(rows, today="2026-12-30", on_topic=lambda h: True, matchers=m, moves=moves, event_fn=lambda t: (biotech.classify(t) or {}).get("kind"), skip_fn=biotech.news_skip)
assert len(q["list"]) == 1 and not q["rejected"], (q["list"], q["rejected"])
r = q["list"][0]
assert {a["source"] for a in r["also"]} | {r["source"]} == {"Endpoints News", "Business Standard", "Quantisnow"}
assert r["big"].startswith("съдебно решение ≥ $100 млн"), r
assert any("в деня на новината" in w for w in r["why_in"]) and r["move"]["same_day"]
assert {t: x["when"] for t, x in r["moves_seen"].items()} == {"MRNA": "same_day", "ABUS": "same_day"}   # първото заглавие — 19:25 UTC, преди затварянето
print(f"  ✓ един ред, 3 издателя · {r['why_in'][0]} · {[w for w in r['why_in'] if '%' in w][0]}")

print("── 2. т. 27г / 27в: „… after … ruling“ — факт; искът не е голяма новина; „could“ в началото / въпрос — мнение (РЕАЛНО + СИНТЕТИЧНИ) ──")
assert not nq.opinion(rows[0]["headline"]) and nq._OPINION.search(rows[0]["headline"])       # до 02.01 — „мнение или обща статия“
assert nq.opinion("Could Moderna gain after the patent ruling?") and nq.opinion("Could Acme be next after FDA approval")       # СИНТЕТИЧНИ
assert nq.big_kind("Acme sues Beta for $2 billion over patent infringement") is None                                       # СИНТЕТИЧНО: искът
assert nq.big_kind("Jury orders Beta to pay Acme $2 billion in patent infringement verdict").startswith("съдебно решение")  # СИНТЕТИЧНО: присъдата
assert nq._LEGAL.search(rows[2]["headline"]) and "legal" in nq.cats(rows[2]["headline"])
print("  ✓ Endpoints — вече не е „мнение“; иск $2 млрд — не е голям, присъда $2 млрд — голяма")

print("── 3. т. 27а: тикърите на реда — и от другите заглавия на историята; две РАЗЛИЧНИ компании, не две имена на една (РЕАЛНИ заглавия) ──")
grp = [("biotech", [r], "Healthcare", "headline")]
ct.annotate(grp, "2026-12-30", names={"MRNA": "Moderna", "ABUS": "Arbutus Biopharma"}, search=lambda n, timeout=None: [], save=False, sec={})
tk = [c.get("ticker") for c in r["companies"]]
assert tk[:2] == ["MRNA", "ABUS"], r["companies"]
old = config.COMPANY_TICKERS_FROM_ALSO
config.COMPANY_TICKERS_FROM_ALSO = 0
ct.annotate(grp, "2026-12-30", names={"MRNA": "Moderna", "ABUS": "Arbutus Biopharma"}, search=lambda n, timeout=None: [], save=False, sec={})
assert [c.get("ticker") for c in r["companies"]] == ["MRNA"]                                       # както до 02.01 — само показаното заглавие
config.COMPANY_TICKERS_FROM_ALSO = old
agl = D30["rob_agility_more"]
loses = next(x for x in agl if "Loses Big" in x["headline"])
mf = next(x for x in agl if "Only 1 Humanoid" in x["headline"])
cb = {k: D30["rob_agility"][0][k] for k in ("headline", "source", "published")}
ma = na.priority_matchers([{"ticker": "AGLT", "name": "Agility Robotics"}, {"ticker": "TSLA", "name": "Tesla"}])
q = nq.judge([cb, {k: loses[k] for k in ("headline", "source", "published")}, {k: mf[k] for k in ("headline", "source", "published")}], today="2026-12-30",
             on_topic=lambda h: True, matchers=ma, moves={"AGLT": pct(D30["bar_raw_2026-12-29"]["AGLT"])})
grp_of = {x["headline"]: {a["headline"] for a in x.get("also") or []} for x in q["list"]} | {x["headline"]: set() for x in q["rejected"]}
assert loses["headline"] not in {h for v in grp_of.values() for h in v} and all(loses["headline"] not in v for v in grp_of.values()), grp_of   # „Agility Robotics (AGLT)“ — една компания
assert mf["headline"] in grp_of.get(cb["headline"], set()), grp_of                                  # Agility + Tesla в двете — една история (сравнението)
print("  ✓ MRNA · ABUS на реда (с 0 — само MRNA); „Agility Robotics (AGLT) Loses Big …“ не се слепва; Agility + Tesla — една история")

print("── 4. т. 27а: две компании без общ вид събитие — до NEWS_MERGE_NAMES_DAYS дни; с 0 — както до 02.01 (РЕАЛНИ заглавия; СИНТЕТИЧЕН час в „далече“) ──")
assert not (nq.cats(mf["headline"]) & nq.cats(cb["headline"]))                                    # общ вид няма — само правилото за двете компании
pair = lambda p2: nq.judge([cb, {"headline": mf["headline"], "source": mf["source"], "published": p2}], today="2026-12-30", on_topic=lambda h: True, matchers=ma)
merged = lambda q: any(mf["headline"] in {a["headline"] for a in x.get("also") or []} for x in q["list"])
assert merged(pair(mf["published"])) and not merged(pair("2026-12-25T20:16Z"))
old = config.NEWS_MERGE_NAMES_DAYS, config.NEWS_QUALITY_SAME_DAY_MOVE
config.NEWS_MERGE_NAMES_DAYS, config.NEWS_QUALITY_SAME_DAY_MOVE = 0, 0
assert not merged(pair(mf["published"]))
q0 = nq.judge(rows, today="2026-12-30", on_topic=lambda h: True, matchers=m, moves=moves, event_fn=lambda t: (biotech.classify(t) or {}).get("kind"))
config.NEWS_MERGE_NAMES_DAYS, config.NEWS_QUALITY_SAME_DAY_MOVE = old
assert not any("в деня на новината" in w for x in q0["list"] for w in x.get("why_in") or [])
print("  ✓ Motley Fool + Crypto Briefing (4 мин. разлика) — една история; 5 дни разлика — не; с 0 — не, и без хода в деня на новината")
print("── 5. т. 38: сутрешната дупка на 31.12 — от карето в 15:05 на 30.12, без дубликати, преди темите (РЕАЛНИ: пулът на брифа и снимката на карето) ──")
import datetime as dt
from src import news_aggregator as na2, render, top_themes as tt
D31 = FX["2026-12-31"]
since, now = dt.datetime.fromisoformat(D31["since"]), dt.datetime.fromisoformat(D31["generated_utc"])
assert D31["reach"]["Reuters Business"]["oldest"] == "2026-12-30T12:00Z"                      # фийдът стига до 12:00 при начало 06:30
mk = lambda: ([{"source": x[0], "published": x[1], "title": x[2], "summary": ""} for x in D31["morning_pool"] if x[0] not in config.NEWS_FRONT_FEEDS],
              [{"source": x[0], "published": x[1], "title": x[2], "summary": ""} for x in D31["morning_pool"] if x[0] in config.NEWS_FRONT_FEEDS])
pre = pathlib.Path(_tmp.name) / "preopen"
pre.mkdir(exist_ok=True)
(pre / "2026-12-30.json").write_text(json.dumps(D31["box_2026-12-30"], ensure_ascii=False), encoding="utf-8")
raw, front = mk()
n0 = len(raw) + len(front)
gf = na2.gap_fill(raw, front, since, now=now)
assert gf["Reuters Business"]["n"] == 25 and gf["Reuters Business"]["reach"] == "2026-12-30T12:00Z" and gf["Reuters Business"]["box"] == "2026-12-30", gf
assert "CNBC" not in gf                                                                           # CNBC стига до 06:44 — в допуска от 60 мин.
filled = [r for r in raw + front if r.get("gap_fill")]
fk = [r["title"].lower()[:90] for r in filled]
orig = {x[2].lower()[:90] for x in D31["morning_pool"]}                                           # пулът сам има повтори между FT и FT World — отпреди
assert len(fk) == len(set(fk)) == sum(v["n"] for v in gf.values()) and not set(fk) & orig and len(raw) + len(front) == n0 + len(fk)
assert all(D31["since"][:16].replace("T", " ") <= r["published"].replace("T", " ") for r in filled)
assert all(r["published"] < (gf[r["source"]]["reach"] or "9") for r in filled)
assert all(r["source"] in config.NEWS_FRONT_FEEDS for r in front if r.get("gap_fill"))
cyber = [r["title"] for r in filled if "cyber" in r["title"].lower()]
assert len(cyber) >= 4, cyber                                                                     # „France facing wave of cyberattacks …“, „Chinese banks …“ — изгубени сутринта
note = render.news_gap_note({"gap_fill": gf})
assert note.startswith("Дупката в началото на прозореца — попълнена от карето в 15:05 (30.12)") and "Reuters Business +25 (фийдът стига до" in note, note
th_old = [t["key"] for t in tt.themes(mk()[0] + mk()[1], max_n=config.THEME_MAX)]
th_new = [t["key"] for t in tt.themes(raw + front, max_n=config.THEME_MAX)]
print(f"  ✓ {', '.join(f'{k} +{v['n']}' for k, v in gf.items())}; кибер: {len(cyber)}; топ 3: {th_old} → {th_new}")
old = config.NEWS_GAP_FILL
config.NEWS_GAP_FILL = 0
r2, f2 = mk()
assert na2.gap_fill(r2, f2, since, now=now) == {} and len(r2) + len(f2) == n0
config.NEWS_GAP_FILL = old
(pre / "2026-12-30.json").unlink()
r2, f2 = mk()
assert na2.gap_fill(r2, f2, since, now=now) == {} and render.news_gap_note({}) is None          # без каре — без попълване, без бележка
print("  ✓ NEWS_GAP_FILL = 0 и без каре — нищо не се добавя")
print("── 6. т. 39: кошниците — „наши компании“ в подбора, до 2 места, само събитие (РЕАЛНИ: пулът, показаните новини и кошниците от брифа на 30.12) ──")
pool30 = [{"source": x[0], "published": x[1], "title": x[2]} for x in D30["morning_pool"]]
mv_titles = [x["title"] for x in pool30 if "Moderna" in x["title"]]
assert "Moderna wins U.S. appeal, avoids $1.3 billion payment in Arbutus patent settlement" in mv_titles and not any("Moderna" in n["headline"] for n in D30["news"])
ours30 = {t for n in D30["news"] for t in n["ours"]}
bm = na.priority_matchers([e for e in D30["bio_members"] + D30["rob_members"] if e["ticker"] not in ours30])
picks = na.basket_pick(D30["news"], pool30, bm)
assert [p["headline"] for p in picks] == ["Moderna wins U.S. appeal, avoids $1.3 billion payment in Arbutus patent settlement"], picks
assert picks[0]["forced"] == "basket" and picks[0]["source"] == "CNBC"
assert not any("biggest moves" in p["headline"] for p in picks)                                  # „Stocks making the biggest moves Tuesday: Moderna, …“ — списък
from src import render as rnd
assert rnd.news_meta({**picks[0], "ours": []})["forced"] == "добавено от кода — компания от кошниците"
# таванът: СИНТЕТИЧНИ три събития за три имена от кошницата — само 2
syn = [{"source": "CNBC", "published": "2026-12-29T1%d:00Z" % i, "title": t} for i, t in enumerate(
    ["Arbutus wins FDA approval for imdusiran", "Moderna to acquire small biotech in $2 billion deal", "Vertex Pharmaceuticals reports positive Phase 3 results"])]
bm3 = na.priority_matchers([{"ticker": "ABUS", "name": "Arbutus Biopharma"}, {"ticker": "MRNA", "name": "Moderna"}, {"ticker": "VRTX", "name": "Vertex Pharmaceuticals"}])
assert len(na.basket_pick([], syn, bm3)) == 2 and na.basket_pick([], syn, bm3, max_n=0) == []
# показан тикър не се добавя отново
assert na.basket_pick([{"headline": "Moderna shares climb after court win", "source": "X"}], pool30, bm) == []
old = config.NEWS_BASKET_FORCE_MAX
config.NEWS_BASKET_FORCE_MAX = 0
assert na.basket_pick(D30["news"], pool30, bm) == []
config.NEWS_BASKET_FORCE_MAX = old
# basket_entries — от файловете на кошниците (СИНТЕТИЧНИ минимални файлове; истинските се пишат от robotics / biotech)
(pathlib.Path(_tmp.name) / "biotech_basket.json").write_text(json.dumps({"funds": {"XBI": {"rows": [{"ticker": "MRNA", "name": "Moderna"}, {"ticker": "ABUS", "name": "Arbutus Biopharma"}]}},
                                                                         "profiles": {"MRNA": {"industry": "Biotechnology", "cap_usd": 9e9, "price": 250},
                                                                                      "ABUS": {"industry": "Biotechnology", "cap_usd": 6e8, "price": 3.1}}}), encoding="utf-8")
ents = na.basket_entries(exclude={"ABUS"})
assert [e["ticker"] for e in ents] == ["MRNA"] and ents[0]["why"] == "кошница: Биотехнологии", ents
print("  ✓ 30.12: CNBC „Moderna wins U.S. appeal …“ — добавено (моделът го пропусна); списъкът „biggest moves“ — не; таванът 2; 0 — нищо")
print("── 7. т. 40: насроченото събитие — винаги заглавие (РЕАЛНИ: 31.12 — протоколите на Fed от 30.12; 24.12 — базовият PCE, преместен на 23.12) ──")
ev31 = na.scheduled_events({"week_calendar": {"days": D31["prev_calendar"]}}, dt.datetime.fromisoformat(D31["since"]), now=dt.datetime.fromisoformat(D31["generated_utc"]))
assert [e["kind"] for e in ev31] == ["minutes"] and ev31[0]["at_utc"] == "2026-12-30T19:00Z", ev31
pool31 = [{"source": x[0], "published": x[1], "title": x[2]} for x in D31["morning_pool"]]
assert any("assess Fed minutes" in n["headline"] for n in D31["news"])                       # само споменаване — не е събитието
rows, miss = na.scheduled_pick(D31["news"], pool31, ev31)
assert [r["headline"] for r in rows] == ["Fed December meeting minutes show strong lean to more rate hikes, heightened inflation concern - Reuters"] and not miss, rows
assert rows[0]["forced"] == "calendar" and rows[0]["forced_event"] == "FOMC — протоколи от заседанието 08–09.12 (30.12)"
assert rnd.news_meta({**rows[0], "ours": []})["forced"] == "добавено от кода — насрочено събитие: FOMC — протоколи от заседанието 08–09.12 (30.12)"
assert {a["source"] for a in rows[0].get("also") or []} <= {"CNBC", "Reuters World"} and "Reuters Business" not in {a["source"] for a in rows[0].get("also") or []}
# показано заглавие с подлога — нищо
assert na.scheduled_pick(D31["news"] + [{"headline": rows[0]["headline"], "source": "Reuters Business"}], pool31, ev31) == ([], [])
# преди 30.12 19:00 UTC (14:00 Ню Йорк) събитието не е станало
assert na.scheduled_events({"week_calendar": {"days": D31["prev_calendar"]}}, dt.datetime.fromisoformat(D31["since"]), now=dt.datetime(2026, 12, 30, 18, 0, tzinfo=dt.timezone.utc)) == []
D24 = FX["2026-12-24"]
ev24 = na.scheduled_events({"week_calendar": {"days": D24["prev_calendar"]}}, dt.datetime.fromisoformat(D24["since"]), now=dt.datetime.fromisoformat(D24["generated_utc"]))
assert [e["kind"] for e in ev24] == ["PCE"], ev24
pool24 = [{"source": x[0], "published": x[1], "title": x[2]} for x in D24["pool_sched"]]
rows24, _ = na.scheduled_pick(D24["news"], pool24, ev24)
assert [r["headline"][:46] for r in rows24] == ["Fed's favored inflation measure shows prices c"], rows24
assert not any("Bank of Canada" in a["headline"] for r in rows24 for a in r.get("also") or [])
assert not na._SCHED_FOREIGN.search(rows24[0]["headline"]) and na._SCHED_FOREIGN.search("Bank of Canada reached a clear consensus to raise interest rate to reduce inflation")
# СИНТЕТИЧНО: без заглавие в пула → бележката в одита
assert na.scheduled_pick(D31["news"], [], ev31) == ([], [])                                   # в пула нищо по-добро от споменаването на показаните
rows0, miss0 = na.scheduled_pick([], [], ev31)
assert rows0 == [] and miss0 == ["FOMC — протоколи от заседанието 08–09.12 (30.12)"]
assert "насрочено събитие без заглавие в пула: FOMC — протоколи от заседанието 08–09.12 (30.12)" in rnd.news_pool_note({"to_model": {"Reuters Business": 50}}, {"scheduled_missing": miss0})
old = config.NEWS_SCHEDULED_FORCE
config.NEWS_SCHEDULED_FORCE = 0
assert na.scheduled_pick(D31["news"], pool31, ev31) == ([], [])
config.NEWS_SCHEDULED_FORCE = old
print("  ✓ 31.12: „Fed December meeting minutes show strong lean …“ (Reuters) — добавено; „assess Fed minutes“ не е събитието; 24.12: PCE; без пул — ред в одита; 0 — нищо")
print("── 8. т. 43: причината за гапа (РЕАЛНИ: карето в 15:05 на 31.12 — FCX +11.2%, заглавията от снимката и сутрешния пул, подиндустрията от универса) ──")
from src import gap_cause as gcz, main_page as mpz, preopen as pz
BX = D31["box_1505"]
g0 = BX["gap_fcx"]
assert g0["headline"]["title"] == "What's The One Risk Freeport-McMoRan Investors Should Know?" and gcz.evergreen(g0["headline"]["title"])
pool31b = list(D31["morning_pool"]) + list(BX["items"])
now31 = dt.datetime(2026, 12, 31, 14, 5, tzinfo=dt.timezone.utc)
c = gcz.pick("FCX", "Freeport-McMoRan", pool=pool31b, ticker_headlines=[g0["headline"]], industry=BX["industry"]["FCX"], session=g0["session"], now_utc=now31)
assert c["kind"] == "theme" and c["title"] == "Copper miners rise as Trump announces tariffs on refined copper imports - Reuters" and c["n_publishers"] == 3, c
assert gcz.note(c) == "по темата: „Copper miners rise as Trump announces tariffs on refined copper imports“ (Reuters · +2 издателя — FT, CNBC)", gcz.note(c)
assert "причина" not in gcz.note(c)
# CNBC „Stocks making the biggest moves premarket: Freeport-McMoRan, …“ назовава компанията, но е списък — не е причина
assert any("biggest moves premarket: Freeport" in x[2] for x in BX["items"]) and gcz.not_news("Stocks making the biggest moves premarket: Freeport-McMoRan, ConocoPhillips, United Airlines & more")
# през preopen.ep_rows → главната / имейлът (main_page.gap_rows — и за имейла в 15:05)
rows = pz.ep_rows([{k: g0[k] for k in ("ticker", "session", "prev_close", "pm_price", "pm_bars", "pm_volume", "pm_last_ny", "gap_pct")}], daily_fn=lambda ts: {},
                  filings_fn=lambda t, s, now_utc=None: [], headlines_fn=lambda t, s: [g0["headline"]], name_lookup=lambda t: "Freeport-McMoRan", now_utc=now31,
                  pool=pool31b, industry=BX["industry"])
assert rows[0]["headline"] is None and rows[0]["cause"]["kind"] == "theme"
notes = mpz.gap_rows({"gaps": rows})[0]["notes"]
assert any(n.startswith("по темата: „Copper miners rise") for n in notes) and not any("One Risk" in n for n in notes), notes
# без групата (подиндустрия, която не е в GROUP_WORDS) → „причина: не е намерена“ (вечнозеленото — никога)
c0 = gcz.pick("FCX", "Freeport-McMoRan", pool=pool31b, ticker_headlines=[g0["headline"]], industry="Gold", session=g0["session"], now_utc=now31)
assert c0 is None and gcz.note(c0) == "причина: не е намерена" and gcz.note(None, checked=False) == "причина: заглавията не се провериха"
rows0 = pz.ep_rows([{k: g0[k] for k in ("ticker", "session", "prev_close", "pm_price", "pm_bars", "pm_volume", "pm_last_ny", "gap_pct")}], daily_fn=lambda ts: {},
                   filings_fn=lambda t, s, now_utc=None: [], headlines_fn=lambda t, s: [g0["headline"]], name_lookup=lambda t: "Freeport-McMoRan", now_utc=now31, pool=[], industry={})
assert "причина: не е намерена" in mpz.gap_rows({"gaps": rows0})[0]["notes"]
# СИНТЕТИЧНО: темата у 1 издател — не стига; чужда назована компания — не е за групата; собствено заглавие-събитие от фийдовете — първо
one = [["Financial Times", "2026-12-31T09:49Z", "Copper surges after Trump imposes new tariff"], ["Financial Times", "2026-12-31T10:49Z", "Copper miners gain on tariff"]]
assert gcz.pick("FCX", "Freeport-McMoRan", pool=one, industry="Copper", session=g0["session"], now_utc=now31) is None
tesla = [["Reuters Business", "2026-12-31T09:00Z", "Tesla scraps AI4.5 chip over memory bandwidth issues"], ["CNBC", "2026-12-31T09:10Z", "Tesla scraps chip plan, report says"]]
assert gcz.pick("LSCC", "Lattice Semiconductor", pool=tesla, industry="Semiconductors", session=g0["session"], now_utc=now31) is None
own = one + [["Reuters Business", "2026-12-31T11:00Z", "Freeport-McMoRan raises copper price for US customers after tariff"]]
co = gcz.pick("FCX", "Freeport-McMoRan", pool=own, industry="Copper", session=g0["session"], now_utc=now31)
assert co["kind"] == "own" and co["title"].startswith("Freeport-McMoRan raises copper price")
# по тикъра: новина от последните 24 ч (СИНТЕТИЧНО: 25 ч назад — не, освен ако е след затварянето на сесията)
old_h = [{"title": "Freeport-McMoRan announces $2 billion buyback", "published": "2026-12-30 12:00"}]
assert gcz.pick("FCX", "Freeport-McMoRan", ticker_headlines=old_h, session=g0["session"], now_utc=now31) is None
new_h = [{"title": "Freeport-McMoRan announces $2 billion buyback", "published": "2026-12-30 22:00"}]
assert gcz.pick("FCX", "Freeport-McMoRan", ticker_headlines=new_h, session=g0["session"], now_utc=now31)["kind"] == "ticker"
old = config.ENABLE_GAP_CAUSE
config.ENABLE_GAP_CAUSE = 0
rows_off = pz.ep_rows([{k: g0[k] for k in ("ticker", "session", "prev_close", "pm_price", "pm_bars", "pm_volume", "pm_last_ny", "gap_pct")}], daily_fn=lambda ts: {},
                      filings_fn=lambda t, s, now_utc=None: [], headlines_fn=lambda t, s: [g0["headline"]], name_lookup=lambda t: "Freeport-McMoRan", now_utc=now31, pool=pool31b, industry=BX["industry"])
config.ENABLE_GAP_CAUSE = old
assert rows_off[0]["headline"]["title"] == g0["headline"]["title"] and "cause" not in rows_off[0]
print("  ✓ FCX 31.12: вместо „What's The One Risk …“ — по темата: „Copper miners rise …“ (Reuters +FT, CNBC); без темата — „причина: не е намерена“; 0 — както до 02.01")
print("\nOK")

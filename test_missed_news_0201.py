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
print("\nOK")

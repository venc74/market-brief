"""
02.01.2027 (news-0201, т. 35 / 36 / 7 / 32): тикърът до името във всяка новина за компания — един модул (src/company_tickers.py).

РЕАЛНО: tests/fixtures/yahoo_search_2027-01-02.json.gz — отговорите на търсачката на Yahoo (свалени на 02.01.2027; бележката е във файла);
        tests/fixtures/sec_names_news0201_2027-01-02.json.gz — извадка от картата на SEC (всички записи с първа дума от заглавията по-долу);
        заглавията — от брифовете 28–31.12.2026 (Значими новини, Топ теми, Роботика, Биотехнологии, Крипто); ходовете на AGLT / MRNA / ABUS — от data/bar_record
        (29.12: AGLT 14.71 при предишно 15.86 = −7.3%; MRNA 251.00 / 234.82 = +6.9%; ABUS 3.15 / 3.85 = −18.2%).
СИНТЕТИЧНО (означено): имената в name_match, провалът / таванът на търсачката, часовете на заглавията в т. 32, „LDRobot“ като ново име (заглавие за него в брифовете няма —
        примерът е от опашката; отговорът на Yahoo е реален).
Пускане: python test_company_tickers_0201.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — без мрежа и без тайни и при „python test_x.py“
import gzip, json, pathlib, sys, tempfile
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_ct_")
config.DATA_DIR = config.DOCS_DIR = pathlib.Path(_tmp.name)
from src import company_tickers as ct, biotech, news_aggregator as na, news_quality as nq, render

FX = ROOT / "tests" / "fixtures"
Y = json.loads(gzip.decompress((FX / "yahoo_search_2027-01-02.json.gz").read_bytes()))["responses"]
SEC = json.loads(gzip.decompress((FX / "sec_names_news0201_2027-01-02.json.gz").read_bytes()))["map"]
asked = []


def search(name, timeout=None):
    asked.append(name)
    if name not in Y:
        raise KeyError(f"няма реален отговор за „{name}“ във fixture-а")
    return Y[name]["quotes"]


def one(headline: str, sector=None, day="2026-12-31", ours=None, evidence=None, names=None, extra=None, cache=None, **kw) -> str:
    r = {"headline": headline, **({"ours": ours} if ours else {})}
    ct.annotate([("x", [r], sector, "headline")], day, names=names if names is not None else NAMES, extra=EXTRA if extra is None else extra,
                pool_titles=evidence or EVIDENCE, search=kw.pop("search", search), cache={} if cache is None else cache, save=False, sec=SEC, **kw)
    return ct.text(r["companies"])


NAMES = {"ANF": "Abercrombie & Fitch", "CNM": "Core & Main"}
EXTRA = [{"ticker": "ANF", "name": "Abercrombie & Fitch"}, {"ticker": "AGLT", "name": "Agility Robotics"}, {"ticker": "AZN", "name": "AstraZeneca"},
         {"ticker": "9660.HK", "name": "Horizon Robotics"}]
EVIDENCE = ["Meituan, HSG to trim stakes in IPO-aspirant Pudu Robotics"]          # РЕАЛНО: data/robotics_news.json (заглавие от 29.12)

print("── 1. името в заглавието срещу името на записа — цялото име (т. 36; имената — СИНТЕТИЧНИ двойки) ──")
assert ct.name_match("Meta", "Meta Platforms, Inc.") and ct.name_match("LDRobot", "Shenzhen Ldrobot Co., Ltd")
assert not ct.name_match("Prestige Biopharma", "Prestige Consumer Healthcare Inc.")
assert not ct.name_match("Seer", "Shanghai Seer Intelligent Technology Corporation") and ct.name_match("Seer", "Seer, Inc.")
assert not ct.name_match("Google", "Alphabet Inc.")                                  # за това са фактите в config.COMPANY_FACTS
assert ct.name_match("Arrowhead Pharma", "Arrowhead Pharmaceuticals") and ct.name_match("Prestige Biopharma", "Prestige BioPharma Limited")
print("  ✓ Meta ↔ Meta Platforms, LDRobot ↔ Shenzhen Ldrobot — да; Prestige Biopharma ↔ Prestige Consumer Healthcare, Seer ↔ Shanghai Seer — не")

print("── 2. изборът на записа в реалните отговори на Yahoo ──")
pk = lambda n, sector=None, ind=None: ct.pick(Y[n]["quotes"], n, sector, industry=ind)
assert pk("LDRobot")["ticker"] == "1236.HK"
assert pk("Prestige Biopharma", "Healthcare", "Healthcare")["ticker"] == "950210.KS"
assert pk("BYD")["ticker"] == "1211.HK"                                              # не Boyd Gaming (BYD) и не извънборсовите BYDDY / BYDDF
assert pk("Agility Robotics", ind="robotics")["ticker"] == "AGLT"                    # не варантът AGLTW
assert pk("Volkswagen")["ticker"] == "VOW3.DE" and pk("Harmonic Drive")["ticker"] == "6324.T" and pk("Horizon Robotics", ind="robotics")["ticker"] == "9660.HK"
assert pk("Physical Intelligence")["status"] == "private" and pk("Pudu Robotics", ind="robotics") is None
print("  ✓ LDRobot 1236.HK · Prestige Biopharma 950210.KS · BYD 1211.HK · Agility AGLT · Volkswagen VOW3.DE · Physical Intelligence — частна · Pudu — нищо")
rec = pk("Recordati", "Healthcare", "Healthcare")                                    # реален отговор: Yahoo дава само извънборсовия RICFY (PNK), без REC.MI
assert rec["ticker"] == "RICFY" and rec["exchange"] == "PNK"
assert ct.tick({"status": "listed", "ticker": "RICFY", "exchange": "PNK", "name": "Recordati"}) == "RICFY, OTC"
assert ct.tick({"status": "listed", "ticker": "AGLT", "exchange": "NMS", "name": "Agility Robotics"}) == "AGLT"
print("  ✓ Recordati — само извънборсов запис в Yahoo → „RICFY, OTC“ (казва се, не се гадае REC.MI)")

print("── 3. реалните заглавия 28–31.12 → текстът до тях ──")
CASES = [
    ("Judge rejects Google, Meta, TikTok bid to block California youth social media law - Reuters", None, "Google (GOOGL) · Meta (META) · TikTok (част от ByteDance, не се търгува)"),
    ("From Gucci to Abercrombie, corporate bosses' remarks that backfired - Reuters", None, "Gucci (част от Kering, KER.PA) · Abercrombie (ANF, наш)"),
    ("Trump imposes 15% tariff on refined copper imports from January 1 - Reuters", None, ""),
    ("He is Elon Musk’s favourite UK politician. Can Rupert Lowe have an influence?", None, ""),
    ("Core inflation in Japan's capital hits 1-1/2 year high, cements case for more BOJ hikes - Reuters", None, ""),     # не Core & Main (CNM)
    ("Micropolis Robotics acquires $20 million Orbital Gridworks stake through share exchange and launches power technology partnership", "robotics", "Micropolis Robotics (MCRP)"),
    ("Pudu Robotics Secures US$150 Million to Expand Global Robotics Operations", "robotics", "Pudu Robotics (без тикър)"),
    ("Tiger Robot raises $150M to scale humanoid joint-module output", "robotics", "Tiger Robot (тикър: не е намерен)"),
    ("Robbyant raises about $900 million to fund more AI models for robots", "robotics", "Robbyant (част от Ant Group, не се търгува)"),
    ("Korean biotech Prestige Biopharma seeks FDA approval for Avastin biosimilar", "Healthcare", "Prestige Biopharma (950210.KS)"),
    ("Seer, Inc. Announces Preliminary Results of Modified Dutch Auction Tender Offer", "Healthcare", "Seer (SEER)"),
    ("AstraZeneca turns to Israeli biotech in deal worth up to $440m", "Healthcare", "AstraZeneca (AZN)"),
    ("US judge freezes approvals for stock perps on Coinbase and Kalshi", None, "Coinbase (COIN) · Kalshi (без тикър)"),
    ("BYD buys more of Horizon Robotics, the chipmaker Volkswagen backs", "robotics", "BYD (1211.HK) · Horizon Robotics (9660.HK) · Volkswagen (VOW3.DE)"),
    ("AGLT Stock Jumps on $300M Digit 5 Robot Orders", "robotics", "Agility Robotics (AGLT)"),
    ("Ant Group's robot-brain firm raises 6 billion yuan to sell intelligence, not humanoids", "robotics", "Ant Group (без тикър)"),
    ("China's Robbyant Raises $840 Million in Series A to Develop Robot AI", "robotics", "Robbyant (част от Ant Group, не се търгува)"),
    ("Nomura agrees to sell crypto subsidiary Laser Digital to Marex", None, "Nomura (NMR) · Laser Digital (част от Nomura, NMR) · Marex (MRX)"),
    ("Alibaba’s (BABA) Robotics Unit Robbyant Raises $896M to Develop Humanoid Brains", "robotics", "Alibaba (BABA) · Robbyant (част от Ant Group, не се търгува)"),
    ("Salubris inks $825M oral IBD deal with Campfield", "Healthcare", "Salubris (002294.SZ)"),
]
bad = [(h, got, exp) for h, sector, exp in CASES for got in [one(h, sector, ours=["ANF"] if "Abercrombie" in h else None)] if got != exp]
assert not bad, "\n".join(f"{h}\n   → {g}\n   чакано: {e}" for h, g, e in bad)
print(f"  ✓ {len(CASES)} заглавия: борсова → тикър на която и борса да е; дъщерна → майката (само установено); частна → „без тикър“; неясно → „не е намерен“; без компания → нищо")

print("── 4. „без тикър“ — само с доказателство; без него — „не е намерен“ ──")
assert one("Pudu Robotics Secures US$150 Million to Expand Global Robotics Operations", "robotics", evidence=["unrelated"]) == "Pudu Robotics (тикър: не е намерен)"
print("  ✓ Pudu Robotics без заглавието „IPO-aspirant“ → „тикър: не е намерен“ (никога не се гадае)")

print("── 5. т. 7: „Ново име в темата“ — самото име ──")
rows = [{"name": "LDRobot"}, {"name": "Pudu Robotics"}, {"name": "Agility Robotics"}]      # СИНТЕТИЧНО: „LDRobot“ като ново име (отговорът на Yahoo — реален)
ct.annotate([("robotics_names", rows, "robotics", "name")], "2026-12-31", names={}, extra=EXTRA, pool_titles=EVIDENCE, search=search, cache={}, save=False, sec=SEC)
assert [render.new_name_tick(x) for x in rows] == ["1236.HK", "без тикър", "AGLT"], [render.new_name_tick(x) for x in rows]
assert render.new_name_tick({"name": "Aktoria Robotics", "ticker": None}) == "без тикър"          # стар бриф — както до 02.01
print("  ✓ LDRobot (1236.HK) · Pudu Robotics (без тикър) · Agility Robotics (AGLT); стар бриф без полето — както до 02.01")

print("── 6. провал и таван: новината излиза без тикър, брифът не спира (СИНТЕТИЧНО) ──")
def boom(name, timeout=None):
    raise TimeoutError("таймаут")
r = {"headline": "Tiger Robot raises $150M to scale humanoid joint-module output"}
d = ct.annotate([("x", [r], "robotics", "headline")], "2026-12-31", names={}, extra=[], pool_titles=[], search=boom, cache={}, save=False, sec=SEC)
assert ct.text(r["companies"]) == "" and d["unchecked"] == ["Tiger Robot"] and "Tiger Robot" in d["errors"], d
r = {"headline": "Tiger Robot raises $150M to scale humanoid joint-module output"}
d = ct.annotate([("x", [r], "robotics", "headline")], "2026-12-31", names={}, extra=[], pool_titles=[], search=search, budget_sec=0, cache={}, save=False, sec=SEC)
assert ct.text(r["companies"]) == "" and d["unchecked"] == ["Tiger Robot"], d
cache, asked[:] = {}, []
one("Tiger Robot raises $150M to scale humanoid joint-module output", "robotics", cache=cache)
one("Tiger Robot raises $150M to scale humanoid joint-module output", "robotics", cache=cache)
assert asked == ["Tiger Robot"], asked                                              # второто — от кеша
print("  ✓ таймаут → без тикър, „непроверено“ в диагностиката; таван 0 → същото; повторно име — от кеша, без заявка")

print("── 7. т. 36: биотехът — частичното име „Prestige“ не е PBH ──")
ents = biotech.sec_biotech(SEC)
m = na.priority_matchers(ents)
biotech._LISTED.clear(); biotech._LISTED.update({e["ticker"]: e["name"] for e in ents})
assert biotech.mentions("Korean biotech Prestige Biopharma seeks FDA approval for Avastin biosimilar", m) == []
assert [x[1] for x in biotech.mentions("Arrowhead Pharma's plozasiran wins FDA approval", m)] == ["ARWR"]
assert [x[1] for x in biotech.mentions("Xenon Pharma: X-TOLE2 data", m)] == ["XENE"]
print("  ✓ „Prestige Biopharma“ ≠ Prestige Consumer Healthcare (PBH); „Arrowhead Pharma“ = ARWR, „Xenon Pharma“ = XENE")

print("── 8. т. 32: ходът с дата — факт, не причина (ходовете — РЕАЛНИ; часовете на заглавията — СИНТЕТИЧНИ) ──")
aglt = {"pct": (14.71 / 15.86 - 1) * 100, "date": "2026-12-29"}
assert nq.day_move_text(nq.day_move(aglt, "2026-12-28T20:00Z", "AGLT")) == "−7.3% (29.12)"
assert nq.day_move_text(nq.day_move({"pct": (251.0 / 234.82 - 1) * 100, "date": "2026-12-29"}, "2026-12-29T15:10Z", "MRNA")) == "+6.9% (29.12, в деня на новината)"
assert nq.day_move_text(nq.day_move(aglt, "2026-12-29T22:00Z", "AGLT")) == "няма сесия след новината"
assert nq.day_move({"pct": 2.0, "date": "2026-12-31"}, "2026-12-31T01:00Z", "9660.HK")["when"] == "same_day"      # 09:00 Хонконг — преди затварянето
row = {"headline": "AGLT Stock Jumps on $300M Digit 5 Robot Orders", "companies": [{"name": "Agility Robotics", "ticker": "AGLT", "status": "listed"}],
       "moves_seen": {"AGLT": nq.day_move(aglt, "2026-12-28T20:00Z", "AGLT")}}
assert render.companies_text(row) == "Agility Robotics (AGLT) −7.3% (29.12)"
print("  ✓ „Agility Robotics (AGLT) −7.3% (29.12)“; „+6.9% (29.12, в деня на новината)“; „няма сесия след новината“")

print("── 9. страницата и имейлът: „наши тикъри: няма“ отпада; старият бриф — както до 02.01 ──")
old = {"headline": "X", "source": "Reuters", "published": "2026-12-31T06:00Z", "ours": []}
new = {**old, "companies": []}
assert "наши тикъри: няма" in render.news_meta_email(old) and "наши тикъри" not in render.news_meta_email(new)
g = {**old, "ours": ["ANF"], "companies": [{"name": "Abercrombie", "ticker": "ANF", "status": "listed", "ours": True}]}
assert "Abercrombie (ANF, наш)" in render.news_meta_email(g) and render.news_meta(new)["cos"] == "" and render.news_meta(old)["cos"] is None
print("  ✓ нов ред — тикърите от заглавието (или нищо); стар ред — „наши тикъри: …“")

print("── 10. определението пред името не е име (РЕАЛНИ заглавия: 29.12 Роботика и пулът; 11.12; 22.12 карето) ──")
nm = lambda t: [(c["name"], c.get("status"), c.get("parent")) for c in ct.companies_of(t, sec=SEC)]
assert nm("China's Ant-founded Robbyant raises $840M for robot AI models") == [("Robbyant", "part", "Ant Group")]     # реплеят на 29.12 — две имена за една компания
assert nm("Ant-linked Robbyant Raises $898M for Robot AI") == [("Robbyant", "part", "Ant Group")]
assert [c[0] for c in nm("US-based Virtus secures $475 million financing for Congo copper, cobalt mines - Reuters")] == ["Virtus"]
assert [c[0] for c in nm("GIC-backed Bandhan Financial Services eyes 2027 IPO after shelving stake sale plans, sources say - Reuters")] == ["Bandhan Financial"]
assert not ct.name_match("Virtus", "Virtus Investment Partners, Inc.")                                              # сверката по цялото име остава
_q = config.COMPANY_LEAD_QUALIFIER_RE
config.COMPANY_LEAD_QUALIFIER_RE = ""
try:
    assert [c[0] for c in nm("China's Ant-founded Robbyant raises $840M for robot AI models")] == ["Ant-founded Robbyant", "Robbyant"]   # както до 02.01
finally:
    config.COMPANY_LEAD_QUALIFIER_RE = _q
# РЕАЛНИ: AP News в карето на 30.12 (Кибератаки); Quantisnow в Роботика 31.12 (отхвърлените)
assert [c[0] for c in nm("Hacker stole Gemini 4 AI code in Christmas intrusion, Google says - AP News")] == ["Google"]       # „Gemini 4“ — моделът, не борсата
assert [c[0] for c in nm("MCRP: SEC Form 6-K filed by Micropolis AI Robotics")] == ["Micropolis AI Robotics"]
_v, _f = config.COMPANY_PRODUCT_VERSION_RE, config.COMPANY_SEC_FORM_RE
config.COMPANY_PRODUCT_VERSION_RE = config.COMPANY_SEC_FORM_RE = ""
try:
    assert [c[0] for c in nm("Hacker stole Gemini 4 AI code in Christmas intrusion, Google says - AP News")] == ["Gemini", "Google"]     # както до 02.01
    assert [c[0] for c in nm("MCRP: SEC Form 6-K filed by Micropolis AI Robotics")] == ["Form 6-K", "Micropolis AI Robotics"]
finally:
    config.COMPANY_PRODUCT_VERSION_RE, config.COMPANY_SEC_FORM_RE = _v, _f
# карето в 15:05: „наш“ — както сутринта (ours_extra — сутрешните новини и наблюдаваните; заглавието — РЕАЛНО, темата „Gucci“ на 31.12)
def _theme(**kw):
    r = {"headline": "From Gucci to Abercrombie, corporate bosses' remarks that backfired"}
    ct.annotate_brief("2026-12-31", themes=[r], names={"ANF": "Abercrombie & Fitch"}, search=search, **kw)
    return {c.get("ticker"): c.get("ours") for c in r.get("companies") or []}
assert _theme(ours_extra={"ANF"}).get("ANF") is True and not _theme().get("ANF"), (_theme(ours_extra={"ANF"}), _theme())
print("  ✓ „Ant-founded Robbyant“ → Robbyant (част от Ant Group) веднъж; „US-based Virtus“ → Virtus (≠ VRTS); „Gemini 4“ — продукт; „Form 6-K“ — не е компания;"
      " с \"\" — както до 02.01")
print("\nOK")

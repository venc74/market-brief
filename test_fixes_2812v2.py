"""
24.12.2026 — три поправки след прегледа на fixes-2812-v (главната на „Роботика“ и „Биотехнологии“).
т. 1 — „вече показано“ / „стара история“ броят само редовете, стигнали до главната (biotech.main_candidates + main_order, robotics.main_split — едно правило с render);
       ред само в одита не прави историята стара (Hansa — „Imlifidase’s FDA approval is on hold“ беше в одитния списък на 21.12, не на главната).
т. 2 — биотех: одобрение на тест / диагностика или на продукт без рецепта не е събитие по темата — в одита (Augtyro companion test, Haleon); BIOTECH_BIG_FDA_SKIP — и за новините.
т. 3 — роботика и биотех: финансиране, инвестиция или сделка с обявена сума под NEWS_QUALITY_SMALL_USD ($20 млн) — в одита, освен за компания от кошницата или наш тикър
       с ход ≥ 5% след новината; сума без мащаб („deal worth over $250“, „$2.2 Bln“) — не се знае, правилото не важи.

РЕАЛНО: tests/fixtures/biotech_main_rows_2026-12-21_22.json — изходът на biotech.build в реплея върху новините, изтеглени на 24.12 (бележката е във файла);
        заглавията в т. 2 и т. 3 — от новините на роботиката и биотеха, изтеглени на 24.12 ~09:05 CET за реплея (източникът и часът — до всяко).
СИНТЕТИЧНО — само там, където е казано. Без мрежа, без data/. Пускане: python test_fixes_2812v2.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib

ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import config  # noqa: E402
from src import biotech as bt, news_quality as nq, render, robotics  # noqa: E402

FX = ROOT / "tests" / "fixtures"
rows = json.loads((FX / "biotech_main_rows_2026-12-21_22.json").read_text(encoding="utf-8"))

print("── т. 1: „вече показано“ — само редовете от главната (РЕАЛНИ редове от 21–22.12) ──")
d21 = rows["2026-12-21"]
m21 = bt.main_order(bt.main_candidates(d21["events"]), d21["news"])
on_main = [x["row"]["headline"] for x in m21]
iml = next(n["headline"] for n in d21["news"] if n["headline"].startswith("Imlifidase"))
assert len(m21) == config.BIOTECH_MAIN_ROWS and iml not in on_main, on_main
mem_main = nq.remember([], [x["row"] for x in m21 if x["type"] == "news"], "2026-12-21", events=[x["row"] for x in m21 if x["type"] == "event"], keys_fn=nq.story_keys)
mem_all = nq.remember([], d21["news"], "2026-12-21", events=d21["events"], keys_fn=nq.story_keys)       # както до днес — целият одитен списък
han = next(e for e in rows["2026-12-22"]["events"] if e["headline"].startswith("Hansa Biopharma"))
news_of = lambda mem: [m for m in mem if (m.get("t") or "news") != "ev"]
assert nq.repeat_of(han["headline"], news_of(mem_all), "2026-12-22", keys=nq.story_keys(han["headline"]), key_types={"news"}) == "2026-12-21"
assert nq.repeat_of(han["headline"], news_of(mem_main), "2026-12-22", keys=nq.story_keys(han["headline"]), key_types={"news"}) is None
print("  ✓ 21.12: „Imlifidase’s FDA approval is on hold“ — само в одита → на 22.12 отказът за Hansa не е „вече показано“ (до днес — беше)")
# събитие с белег repeat — не е кандидат за главната (същото правило в render и в паметта)
evs = [{**e} for e in rows["2026-12-22"]["events"]]
evs[2]["repeat"] = "2026-12-21"
assert evs[2] not in bt.main_candidates(evs) and len(bt.main_candidates(evs)) == len(evs) - 1
# роботиката: историите първи, после списъкът, общо до ROBOTICS_MAIN_ROWS (СИНТЕТИЧНИ редове — само броят)
st, ls = [{"headline": f"S{i}"} for i in range(2)], [{"headline": f"N{i}"} for i in range(8)]
a, b = robotics.main_split(st, ls)
assert [x["headline"] for x in a + b] == ["S0", "S1", "N0", "N1", "N2"] and config.ROBOTICS_MAIN_ROWS == 5
a, b = robotics.main_split([{"headline": f"S{i}"} for i in range(7)], ls)
assert len(a) == 5 and b == []
c = render.robotics_ctx({"robotics": {"news": {"stories": st, "list": ls, "rejected": []}, "members": []}})
assert [x["headline"] for x in c["main_stories"] + c["main_list"]] == ["S0", "S1", "N0", "N1", "N2"], c["main_list"]
print("  ✓ роботика: паметта и главната — едно правило (историите първи, до 5 реда)")

print("── т. 2: тест / диагностика, без рецепта, Haleon / Kenvue — вън от темата (РЕАЛНИ заглавия, 15–23.12) ──")
assert config.BIOTECH_DX_OTC_SKIP == 1
OUT = [("FDA approves first U.S. companion test for BMS lung cancer drug Augtyro", "더파마뉴스", "2026-12-23T19:00Z", "тест"),
       ("FDA approves FoundationOne CDx for Bristol Myers Squibb’s Augtyro companion diagnostic", "Fierce Biotech", "2026-12-23T07:43Z", "тест"),
       ("FDA approves first blood test to detect over 50 cancers – but caveats about its effectiveness remain", "PhillyVoice", "2026-12-19T10:01Z", "тест"),
       ("FDA approves Galleri blood test for dozens of cancers. But does it save lives?", "DW.com", "2026-12-19T15:42Z", "тест"),
       ("STAT+: FDA grants broad approval to Grail’s cancer detection blood test", "STAT", "2026-12-15T16:45Z", "тест"),
       ("FDA Approves First Multi-Cancer Blood Test Covering 100 Cancer Signals", "Seoul Economic Daily", "2026-12-18T01:56Z", "тест"),
       ("The FDA-Approved Cancer Test Leaves a Big Question Unanswered", "Bloomberg", "2026-12-17T12:51Z", "тест"),
       ("Haleon (LSE:HLN) Wins FDA Approval For Two New OTC Pain Relief Products", "Simply Wall St", "2026-12-23T12:11Z", "Haleon")]
for h, src, pub, k in OUT:
    w = bt.news_skip(h)
    assert w and k in w, (h, w)
assert bt.dx_otc("Haleon (LSE:HLN) Wins FDA Approval For Two New OTC Pain Relief Products") == "одобрение на продукт без рецепта — не е събитие по темата"
IN = ["FDA approves Viatris' non-opioid Kladglo", "FDA Approves Zenddmya, Entyvio | PharmExec", "Novavax stock rises 6.2% after FDA approves updated 2026-2027 vaccine",
      "Mineralys' blood pressure drug wins approval but chasing AstraZeneca won’t be easy", "STAT+: FDA approves Gilead’s multiple myeloma cell therapy Zenddmya",
      "Novartis immune drug inherited in buyout deal stumbles in latest key test"]
for h in IN:
    assert bt.news_skip(h) is None, (h, bt.news_skip(h))
# (СИНТЕТИЧНИ) пациентите „test positive“ и изпитването „key test“ — не са тест за одобрение; Kenvue — само при решение на регулатор
for h in ("FDA approves Keytruda for patients who test positive for PD-L1", "Drug passes pivotal test ahead of FDA approval decision", "Kenvue names new chief executive"):
    assert bt.news_skip(h) is None, (h, bt.news_skip(h))
assert bt.news_skip("FDA approves Kenvue's new allergy spray")
print(f"  ✓ вън: {len(OUT)} заглавия (7 одобрения на тест / диагностика, Haleon); остават: Viatris, Takeda / Gilead, Novavax, Mineralys; „key test“, „test positive“ — не")
# новините: в одита с причината; събитията: не е събитие (skipped)
q = nq.judge([{"headline": h, "source": s_, "published": p_, "link": "", "also": []} for h, s_, p_, _ in OUT[:1] + OUT[-1:]], today="2026-12-24", on_topic=lambda t: True,
             matchers=[], moves={}, shown=[], event_fn=lambda t: (bt.classify(t) or {}).get("kind"), skip_fn=bt.news_skip)
assert not q["list"] and [x["why"] for x in q["rejected"]] == ["одобрение на тест / диагностика — не е събитие по темата",
                                                               "Haleon — решение на регулатор за потребителски продукти, не е по темата"], q["rejected"]
na_ = __import__("src.news_aggregator", fromlist=["x"])
ev = bt.events([{"title": OUT[4][0], "source": OUT[4][1], "published": OUT[4][2]}], na_.priority_matchers([{"ticker": "GRAL", "name": "Grail"}]), {}, {}, {"GRAL"})
assert not ev["rows"] and ev["skipped"].get("одобрение на тест / диагностика или продукт без рецепта") == 1, ev
print("  ✓ новините — в одита с причината; събитието (Grail) — не е събитие по темата")

print("── т. 3: финансиране / сделка под $20 млн — в одита (РЕАЛНИ заглавия, 18–24.12) ──")
assert config.NEWS_QUALITY_SMALL_USD == 20e6
SMALL = [("DI Dong-il Invests $15 Million in Aniai, Establishes Cooking Robot Joint Venture 'DI Robotics'", "BigGo Finance", "2026-12-21T03:05Z", "$15 Million"),
         ("Bengaluru startup Epicure Robotics raises $1 million for kiosk expansion", "NewsBytes", "2026-12-21T00:59Z", "$1 million"),
         ("AIFU signs $11.93 million stock deal to enter mobile charging robotics", "Superpower Daily", "2026-12-18T13:35Z", "$11.93 million"),
         ("Italian startup BionIT raises $7.2M to adapt its bionic hands for robotics", "SiliconANGLE", "2026-12-23T17:15Z", "$7.2M"),
         ("Saudi robotics startup Robots raises $95,800 pre-seed", "Dealroom", "2026-12-22", "$95,800"),
         ("Keli Sensing takes $4.47M strategic stake in Pudu Robotics", "Dealroom", "2026-12-24", "$4.47M"),
         ("Arch Biopartners raises $663K to fund US kidney trial expansion", "Dealroom", "2026-12-18", "$663K"),
         ("JS Link Secures 10 Billion Won Humanoid Robot Magnet Deal in North America", "Businesskorea", "2026-12-23", "10 Billion Won"),
         ("Amazon backs Filics $15.8M round for warehouse automation", "The Robot Report", "2026-12-24", "$15.8M")]
for h, _, _, a in SMALL:
    sm = nq.small_money([h])
    assert sm and sm[1] == a and sm[0] < 20e6, (h, sm)
BIG_OR_UNKNOWN = ["Foundry Robotics borrows $40M from Palmer Luckey's Erebor Bank", "Slip Robotics Raises USD 60 Million in Series C to Scale Autonomous Material Handling",
                  "Pfizer and China’s HitGen to discover induced-proximity drugs in deal worth over $250",          # орязано — сумата не се знае
                  "AbbVie Signs $2.2 Bln Licensing Deal With Raynovent To Expand Obesity Pipeline",               # „Bln“ — мащабът не се чете
                  "Champions (CSBR) Surges Over 75% In Pre-Market On $880 Mln Ipsen Deal Via Subsidiary Corellia AI",
                  "Ubtech Charts a Busy Week: Shareholder Resolutions, a 50 Million RMB Robot Order and a National Stan",   # поръчка — не
                  "FDA approves Gilead CAR-T blood cancer therapy priced at $618,000"]                                # цена — не
for h in BIG_OR_UNKNOWN:
    assert nq.small_money([h]) is None, (h, nq.small_money([h]))
# история: едно заглавие ≥ прага → не е малка (СИНТЕТИЧНОТО — второто заглавие)
assert nq.small_money(["Aniai raises $15M Series A to mass-produce cooking robots with DI Dong Il", "Aniai raises $25M in total funding"]) is None
print(f"  ✓ под прага: {len(SMALL)} (DI Dong-il, Epicure, AIFU, BionIT, …); не: Foundry $40M, Slip $60M, „over $250“, „$2.2 Bln“, „$880 Mln“, поръчка, цена")
# judge: вън с причината; изключението — компания от кошницата И ход ≥ 5% след новината (ходът — СИНТЕТИЧЕН)
row = lambda h, s_, p_: {"headline": h, "source": s_, "published": p_, "link": "", "also": [{"source": "Dealroom", "headline": "", "published": p_}]}
na_ = __import__("src.news_aggregator", fromlist=["x"])
q = nq.judge([row(*SMALL[2][:3])], today="2026-12-21", on_topic=lambda t: True, matchers=[], moves={}, shown=[])
assert not q["list"] and q["rejected"][0]["why"].startswith("финансиране / сделка под $20 млн ($11.93 million) — без компания от кошницата"), q["rejected"]
m = na_.priority_matchers([{"ticker": "AIFU", "name": "AIFU"}])
q = nq.judge([row(*SMALL[2][:3])], today="2026-12-21", on_topic=lambda t: True, matchers=m, moves={"AIFU": {"pct": 12.0, "date": "2026-12-18"}}, shown=[])
assert q["list"] and q["list"][0]["move"]["ticker"] == "AIFU", q
q = nq.judge([row(*SMALL[2][:3])], today="2026-12-21", on_topic=lambda t: True, matchers=m, moves={"AIFU": {"pct": 2.0, "date": "2026-12-18"}}, shown=[])
assert not q["list"], "кошницата без ход ≥ 5% — пак в одита"
print("  ✓ в одита с причината; от кошницата с ход ≥ 5% след новината — остава")
# събитие „емисия“ / „сделка“ под прага — само в одита (белег small), с ход ≥ 5% — не (РЕАЛНО заглавие, СИНТЕТИЧЕН ход)
gl = "Greenwich LifeSciences Announces $1.0 Million Private Placement with Lock Up"
assert (bt.classify(gl) or {}).get("kind") == "offering"
e = {"kind": "offering", "headline": gl, "all": [gl], "small": nq.small_money([gl])[1]}
assert bt.main_candidates([e]) == [] and e["small"] == "$1.0 Million"
c = render.biotech_ctx({"biotech": {"events": [{**e, "text": "емисия на акции (разводняване)", "ticker": "GLSI", "publishers": ["BioSpace"]}], "news": {"list": [], "rejected": []}}})
assert c["main_rows"] == [] and c["events"][0]["repeat_txt"].startswith("сума под $20 млн ($1.0 Million) без ход ≥ 5% след новината — само в одита"), c["events"][0]["repeat_txt"]
print("  ✓ събитие „емисия“ $1.0 млн — не на главната, в одита с белега")

print("OK")

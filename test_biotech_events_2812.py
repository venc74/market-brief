"""
23.12.2026 (пакет 28.12, В2–В4): събитията на темата „Биотехнологии“ — стълбата (фаза 2 / 3, заявление до FDA, одобрение, отказ, спряно изпитване / програма, пускане,
придобиване или лиценз, емисия на акции), посоката само при ясно заглавие (с пазене от отрицания), чие е събитието (подлогът; големият фармацевт — само партньор),
„Предстои решение на FDA“ — само с дата в заглавието (В3), белегът „ИИ“ (В4).

РЕАЛНО: tests/fixtures/biotech_news_2026-12-23.json — новините 16–23.12.2026 (STAT и BioPharma Dive RSS, Google News по ден: Fierce Biotech, BioSpace, Endpoints News и двете
        общи търсения), свалени 23.12 последователно (SHA-256 ac2e5f4a883e7650…); tests/fixtures/biotech_profiles_2026-12-23.json — профилите от Yahoo (23.12);
        tests/fixtures/biotech_sec_names_2026-12-23.json — извадка от картата на SEC „име → тикър“ (с шума); заглавията в проверките по-долу — дословно от fixture-а.
СИНТЕТИЧНО (означено): отрицанието „did not meet“, датите PDUFA, движенията до имената.
Без мрежа, без data/. Пускане: python test_biotech_events_2812.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib, tempfile, datetime as dt, collections
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_bio_events_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import biotech as bt, news_aggregator as na

FX = ROOT / "tests" / "fixtures"
news = json.loads((FX / "biotech_news_2026-12-23.json").read_text(encoding="utf-8"))
prof = json.loads((FX / "biotech_profiles_2026-12-23.json").read_text(encoding="utf-8"))["profiles"]
sec = json.loads((FX / "biotech_sec_names_2026-12-23.json").read_text(encoding="utf-8"))["map"]
titles = {r["title"] for v in news["feeds"].values() for r in v} | {r["title"] for g in news["google"].values() for v in g.values() for r in v}

print("── стълбата и посоката (РЕАЛНИ заглавия) ──")
C = lambda t: (bt.classify(t) or {}).get("kind"), lambda t: (bt.classify(t) or {}).get("dir")
kind, dirn = C
cases = [  # (заглавие, вид, посока) — дословно от fixture-а
    ("ANNX Stock Falls 37% as Eye Drug Misses Goal in Phase III Study", "phase3", "провал"),
    ("Xenon Pharma: X-NOVA2 Phase 3 Trial For Azetukalner Meets Primary Endpoint", "phase3", "успех"),
    ("Incyte’s Opzelura meets primary endpoint in one of two HS Phase 3 trials", "phase3", "смесен"),           # 28.12-б (т. 1): „Фаза 3 — смесен резултат“
    ("BioAge answers ‘key question’ in mid-stage NLRP3 inhibitor trial win", "trial", "успех"),                   # 28.12-б (т. 2): без номер → „резултат от изпитване“
    ("Alkermes scores mid-stage sleep disorder win for OX2R agonist", "trial", "успех"),
    ("BioAge meets cardio endpoint but stock falls; Incyte skin data are uneven", "trial", "смесен"),          # цялото заглавие („uneven“ е за Incyte); event_of — по клаузи
    ("Vir Biotech ECLIPSE 1 meets primary endpoint in hepatitis delta trial", "trial", "успех"),
    ("Daré Bioscience Expects Topline Results from Pivotal Phase 3 Study of Ovaprene® in Summer 2027 as Enrollment Completes by Year-End", None, None),   # очаквано, не резултат
    ("Praxis ‘deeply disappointed’ as FDA rejects epilepsy drug over trial design", "crl", "провал"),
    ("Novavax stock rises 6.2% after FDA approves updated 2026-2027 vaccine", "approval", "успех"),
    ("Amylyx Pharmaceuticals Announces Submission of New Drug Application to the U.S. FDA for Avexitide for Adults with Post-Bariatric Hypoglycemia", "filing", None),
    ("MacroGenics Discontinues Lorigerlimab Development in Clear Cell Gynecologic Cancer", "stop", "провал"),
    ("GSK pauses enrollment in all trials of much-hyped ADC to investigate cases of fatal sepsis", "hold", "провал"),
    ("J&J taps antibody biotech Veraxa in $1.1B deal to develop differentiated TCEs", "deal", None),
    ("Sana Biotechnology Announces Execution of $100 Million Equity Financing", "offering", None),
    ("Kodiak Sciences Announces Pricing of Upsized Public Offering of Common Stock", "offering", None),
    # не са събитие / не са този вид
    ("Legend Biotech plunges after FDA approves rival Gilead’s Arcellx-developed therapy", None, None),        # одобрението е на конкурента
    ("Merck, Moderna could get first mRNA cancer vaccine approval next summer", None, None),
    ("Aura Biosciences (AURA) Names Michael Goldstein To Board Ahead Of Bel-Sar Phase 3 Readout", None, None),
    ("Zenas to present obexelimab Phase 3 data at IgG4-RD symposium and ACR", None, None),
    ("Praxis stopped a trial early for efficacy. The FDA says the call was ripe for bias", None, None),          # спиране за ефикасност — не „спряно изпитване“
    ("Pfizer’s Elrexfio cuts progression or death risk 59% in myeloma trial", None, None),                        # „cuts … risk“ — не спряна програма
    ("Viking stock plummets 28%. The market no longer believes AbbVie will acquire it", None, None),             # слух, не сделка
    ("Billionaire Carlos Slim's family buys $10m of ProKidney", None, None),                                      # дял, не придобиване
    ("JJP Biologics Receives Clinical Trial Approval for Phase 2a Basket Trial of Nebaprubart for Immune-Mediated Kidney Diseases", None, None),
    ("Ionis Pharmaceuticals (IONS) Could Be 58% Undervalued Following Positive Phase 3 ALS Data", None, None),   # мнение за оценката
    ("VKTX, ABBV Stocks In Focus: Analysts Weigh Obesity Drug Deal As Drugmaker Resubmits TrenibotE To FDA", None, None),
    ("Nektar (NKTR) Initiates Phase 3 Study ZENITH AA For Rezpegaldesleukin In Alopecia Areata", None, None),    # начало, не резултат
]
for t, k, d in cases:
    assert t in titles or t.startswith("Amylyx") or t.startswith("JJP"), f"не е от fixture-а: {t}"
    assert (kind(t), dirn(t)) == (k, d), (t, bt.classify(t), k, d)
print(f"  ✓ {len(cases)} реални заглавия: вид и посока")
# СИНТЕТИЧНО: отрицание и „и двете“
assert bt.classify("Acme did not meet primary endpoint in Phase 3 trial")["dir"] == "провал", "„did not meet“ съдържа „meet“ — провалът първи"
assert bt.classify("Acme Phase 3 trial fails to show benefit")["dir"] == "провал"
assert bt.classify("Acme Phase 3 trial results announced")["text"] == "резултат от фаза 3"
assert bt.classify("Acme reports positive preclinical data") is not None and bt.classify("Acme reports positive preclinical data")["kind"] == "early"
print("  ✓ СИНТЕТИЧНО: отрицание, неясно → „резултат от фаза 3“, ранна фаза")
# 28.12-б (т. 1): смесен резултат (СИНТЕТИЧНО — в реалните заглавия от 16–23.12 „continues“ след провал няма; ANNX има само „Misses Goal in Phase III“)
for t in ("Acme misses primary endpoint in Phase 3 trial, continues development", "Acme misses one of two co-primary endpoints in phase 3",
          "Acme Phase 3 study meets one co-primary endpoint"):
    assert bt.classify(t)["text"] == "Фаза 3 — смесен резултат", (t, bt.classify(t))
assert bt.classify("Acme meets both co-primary endpoints in Phase 3 study")["text"] == "Фаза 3 — успех", "и двете — успех"
assert bt.classify("BioAge answers ‘key question’ in mid-stage NLRP3 inhibitor trial win")["text"] == "резултат от изпитване"
print("  ✓ 28.12-б: смесен резултат; изпитване без номер — „резултат от изпитване“")

print("── чие е събитието (РЕАЛНИ заглавия; картата на SEC — извадката) ──")
basket = {t for t, p in prof.items() if p.get("src") and not bt.exclusion(p) and not bt.size_cut(t, p)}
entries = [{"ticker": t, "name": p.get("name") or t} for t, p in prof.items()] + bt.sec_biotech(sec)
seen, ue = set(), []
for e in entries:
    if e["ticker"] not in seen and e["ticker"] not in {v for v in config.BIOTECH_BIG_PHARMA.values() if v}:
        seen.add(e["ticker"]); ue.append(e)
M = na.priority_matchers(ue)
big = bt.big_matchers()
S = lambda t: bt.event_of(t, M, big, basket)[1:3]
assert S("AstraZeneca: Company to Acquire Rhythm Pharmaceuticals for up to $11.3 Billion") == ("RYTM", ["AstraZeneca"])
# fixes-2812 (т. 7): всяка клауза със събитие — events_of; първата („Safety debate overshadows Cullinan data“) вече е събитие сама
assert next((r[1:3] for r in bt.events_of("Safety debate overshadows Cullinan data; FDA begins review of Merck, Moderna vaccine", M, big, basket) if r[1] == "MRNA"), None) == ("MRNA", ["Merck"]), "партньорът до големия"
assert S("Gilead scores ‘unprecedented’ CAR T approval for Zenddmya in multiple myeloma")[0] is None, "голям фармацевт като подлог — не е темата"
assert S("Mineralys' blood pressure drug wins approval but chasing AstraZeneca won’t be easy") == ("MLYS", []), "конкурентът не е партньор"
assert S("Compass CEO Says Firm Is ‘Launch-Ready’ After FDA Accepts Application For Depression Treatment")[0] == "CMPS", "„Launch-Ready“ ≠ Ready Capital"
assert S("Gilead shares gain as FDA approves CAR-T therapy for blood cancer")[0] is None, "„shares gain“ ≠ Gain Therapeutics"
assert S("Arrowhead Pharma's Plozasiran SNDA Gets FDA Acceptance For Severe Hypertriglyceridemia Treatment")[0] == "ARWR"
assert S("Zealand halts an obesity trial; Tenaya stops gene therapies; antimicrobial data and deals")[0] in (None, "ZLDPF"), "обзор — първата клауза"
print("  ✓ сделка — целта; подлогът; партньорът до големия; без шума от картата на SEC")

print("── седемте дни (РЕАЛНО 16–23.12) ──")
rows = [dict(r, feed=True) for v in news["feeds"].values() for r in v] + [dict(r, query=k) for k, g in news["google"].items() for d, v in g.items() for r in v]
rows = [r for r in bt._uniq(rows) if "2026-12-16" <= (r.get("published") or "")]
moves = {"ANNX": {"pct": -37.0, "date": "2026-12-22"}, "XENE": {"pct": 21.0, "date": "2026-12-22"}}      # СИНТЕТИЧНО: движенията до имената
ev = bt.events(rows, M, prof, moves, basket, dt.date(2026, 12, 16), strong=basket)
got = {(e["ticker"], e["kind"]) for e in ev["rows"]}
print(f"  заглавия {len(rows)} → събития {len(ev['rows'])}: {dict(collections.Counter(e['kind'] for e in ev['rows']))}; вън: {ev['skipped']}")
for e in ev["rows"]:
    print("   ", bt.event_line(e)[:150])
want = {("PRAX", "crl"), ("ANNX", "phase3"), ("XENE", "phase3"), ("RYTM", "deal"), ("VRXA", "deal"), ("MGNX", "stop"), ("AMLX", "filing"), ("KOD", "offering"),
        ("ARWR", "filing"), ("NVAX", "approval"), ("BIOA", "trial"), ("MRNA", "accepted"), ("GILD", "approval"), ("INCY", "phase3")}   # fixes-2812 (т. 7): „FDA begins review“ — приета
assert want <= got, want - got
for t in ("GRAL", "IVBXF", "HLN", "LEGN", "MDT", "TXG", "CSBR", "FCUV", "OPCH", "RC", "GANX", "BMY"):
    assert t not in {x for x, _ in got}, f"{t} — не е събитие на темата"
assert ("VKTX", "deal") not in got and ("PROK", "deal") not in got
assert 20 <= len(ev["rows"]) <= 45
# 28.12-б: т. 12 — Gilead (решение на FDA за голям фармацевт) с партньора от „Arcellx-developed“; т. 6 — без тикър в САЩ; т. 10 — „MSD“ и „Merck“ — един партньор
gi = next(e for e in ev["rows"] if e.get("ticker") == "GILD")
assert gi["big"] and "Arcellx" in " ".join(gi["partners"]) and bt.event_line(gi).startswith("Одобрение · Gilead (GILD)"), bt.event_line(gi)
no_us = {e["name"] for e in ev["rows"] if e["no_us"]}
assert {"Zealand", "Camurus"} <= no_us and any(n.startswith("Hansa") for n in no_us), no_us
assert not {"Zenddmya", "Issues", "Approval", "VENCLEXTA", "JW Pharmaceutical"} & no_us, no_us
assert all(bt.event_line(e).endswith("без тикър в САЩ") or " · без тикър в САЩ" in bt.event_line(e) for e in ev["rows"] if e["no_us"])
mr = [e for e in ev["rows"] if e.get("ticker") == "MRNA" and e["kind"] == "phase2"]
assert mr and len([x for x in mr[0]["partners"] if x in ("MSD", "Merck")]) == 1, mr
inc = next(e for e in ev["rows"] if e.get("ticker") == "INCY")
assert inc["text"] == "Фаза 3 — смесен резултат", inc["text"]
assert len({(e.get("ticker") or e["name"]) for e in ev["rows"] if e["kind"] in bt.RESULT_KINDS}) == sum(1 for e in ev["rows"] if e["kind"] in bt.RESULT_KINDS), "една история — един ред"
assert ev["skipped"].get("само голям фармацевт", 0) >= 40 and ev["skipped"].get("индустрия извън темата", 0) >= 3
an = next(e for e in ev["rows"] if e["ticker"] == "ANNX")
assert bt.event_line(an).startswith("Фаза 3 — провал · ") and "−37% (22.12)" in bt.event_line(an), bt.event_line(an)
assert sum(1 for e in ev["rows"] if e["dir"] == "провал") >= 3 and sum(1 for e in ev["rows"] if e["dir"] == "успех") >= 3, "провалите — наравно с успехите"
assert ev["rows"][0]["kind"] in ("approval", "crl"), "редът по стълбата"
kinds = [e["kind"] for e in ev["rows"]]
assert kinds == sorted(kinds, key=bt.ORDER.index) and bt.ORDER.index("phase3") < bt.ORDER.index("filing") < bt.ORDER.index("deal") < bt.ORDER.index("offering"), "т. 3: FDA → резултати → заявления → сделки → емисии"
print("  ✓ хванати: " + ", ".join(sorted(f"{t} {k}" for t, k in want)))

print("── В3: „Предстои решение на FDA“ — само с дата в заглавието ──")
fd = lambda t: bt.fda_date(t, dt.date(2026, 12, 23))
assert fd("Acme announces FDA acceptance of NDA with PDUFA date of March 15, 2027") == "2027-03-15"          # СИНТЕТИЧНО
assert fd("Acme: PDUFA target action date set for Jan. 9") == "2027-01-09", "без година — най-близката бъдеща"
assert fd("Acme PDUFA date of December 1, 2026") is None and fd("Palvella (PVLA) Delivers 660% Gain In 21 Months As FDA Decision Nears") is None
real = [t for t in titles if fd(t)]
print(f"  в 873-те реални заглавия — дата за решение на FDA: {len(real)}" + (f" ({real[:2]})" if real else " — затова редът липсва, без календар"))

print("── В4: белегът „ИИ“ ──")
ai = lambda t: bool(bt._AI.search(t))
assert ai("Champions Oncology Announces Corellia AI's Exclusive Licensing Agreement with Ipsen in a Deal Worth up to $880 Million")
assert ai("Noetik Expands Patient Biology AI Platform Beyond Oncology Through Collaboration with Intermountain Health")
assert not ai("Neurodegenerative disease biotech raises $50M") and not ai("Aires Pharmaceuticals") and not ai("said the chair")
for e in ev["rows"]:
    assert e["ai"] == (any(ai(h) for h in e["all"]) or bool((prof.get(e["ticker"]) or {}).get("ai"))), e        # по заглавието ИЛИ по описанието в Yahoo
syn = [{"title": "Acme Therapeutics' AI-designed antibody meets primary endpoint in Phase 2 trial", "source": "X", "published": "2026-12-22T10:00Z"}]     # СИНТЕТИЧНО
e1 = bt.events(syn, na.priority_matchers([{"ticker": "ACME", "name": "Acme Therapeutics"}]), {"ACME": {"industry": "Biotechnology", "price": 10, "cap_usd": 5e8}}, {}, {"ACME"})["rows"]
assert e1 and e1[0]["ai"] and bt.event_line(e1[0]).endswith(" · ИИ"), e1
print("  ✓ ИИ — от заглавието или от описанието; „neurodegenerative“, „Aires“ — не")
print("OK")

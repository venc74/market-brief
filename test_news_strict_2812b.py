"""
fixes-2812-б (24.12.2026, решение на Венци след прегледа на т. 4): „поне едно от трите“ беше твърде меко — таванът от 10 се пълнеше всеки ден. Сега:
  т. 1 — сама минава САМО голямата новина (решение на регулатор, резултат от фаза 2 / 3, придобиване, поръчка / договор / финансиране ≥ $100 млн, забрана / изтегляне);
         всичко друго — две от трите (издатели / събитие при назована компания / движение ≥ 5% след новината); движението само — не; вън — коментарите за цената на
         акцията и сделките с дялове на фондове; на главната — до 5 реда в „Роботика“ и до 5 в „Биотехнологии“ (събитията включително);
  т. 2 — The Robot Report (връща стари статии с нова дата; датата на статията не е достъпна без заобикаляне — Cloudflare / страницата за съгласие на Google) — само с втори издател.
РЕАЛНО: tests/fixtures/news_lists_2026-12-23_24.json (видимите списъци от живите брифове на 23.12 и 24.12) и заглавията от пула 18–24.12 (изтеглени наново на 24.12 ~09:05 CET,
дословно, с издателите им). СИНТЕТИЧНО (означено на реда): движенията на акциите, вторият издател на Teradyne, редовете за тавана на главната, тикърите XYZ / BSK в т. 9.
Без мрежа, без data/. Пускане: python test_news_strict_2812b.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
from src import news_quality as nq, robotics, biotech, news_aggregator as na, render

assert config.NEWS_QUALITY_STRICT == 1 and config.NEWS_QUALITY_NEED == 2 and config.NEWS_QUALITY_BIG_USD == 100e6 and config.NEWS_REPRINT_SOURCES == "The Robot Report"
assert config.ROBOTICS_MAIN_ROWS == 5 and config.BIOTECH_MAIN_ROWS == 5
FX = json.loads((ROOT / "tests" / "fixtures" / "news_lists_2026-12-23_24.json").read_text(encoding="utf-8"))["days"]
BM = {k: na.priority_matchers([{"ticker": m.get("ticker") or m.get("yahoo"), "name": m["name"]} for m in FX["2026-12-24"][k]["members"] if m.get("ticker") or m.get("yahoo")])
      for k in ("robotics", "biotech")}


def run(rows, today="2026-12-24", kind="robotics", moves=None):
    bm = BM[kind]
    if kind == "robotics":
        return nq.judge(rows, today=today, on_topic=lambda t: robotics.is_theme(t) or bool(na.priority_hits(t or "", bm)), matchers=bm, moves=moves,
                        max_n=config.ROBOTICS_LIST_MAX, topic_rx=robotics._RX)
    return nq.judge(rows, today=today, on_topic=lambda t: bool(biotech._BIO_WORDS.search(t or "")) or bool(na.priority_hits(t or "", bm)) or biotech.classify(t) is not None,
                    matchers=bm, moves=moves, max_n=config.BIOTECH_LIST_MAX, event_fn=lambda t: (biotech.classify(t) or {}).get("kind"), extra_skip=biotech._LIST_SKIP)


def why(q, start):
    return next(x["why"] for x in q["rejected"] if x["headline"].startswith(start))


def row(h, src, pub="2026-12-23T12:00Z", also=()):
    return {"headline": h, "source": src, "published": pub, "link": "https://example.invalid/x", "also": [{"source": a, "headline": h, "published": pub} for a in also]}


print("── 1. роботиката на 24.12 (РЕАЛНО): от 10 реда на живата страница не остава нито един ──")
q = run(FX["2026-12-24"]["robotics"]["list"])
assert q["list"] == [], [x["headline"] for x in q["list"]]
assert why(q, "Magazino is ready").startswith("The Robot Report връща и стари статии с нова дата") and why(q, "WINIT partners").startswith("The Robot Report връща")
assert why(q, "China's A-shares pare gains") == "коментар за цената на акцията"
assert why(q, "Edge computing brings AI").startswith("не е по темата") and why(q, "Finding tiny lung tumors") == "мнение или обща статия"   # другите на The Robot Report
assert nq.view(q)["none"] == "Новини: няма съществени"
print("  ✓ Magazino, WINIT (The Robot Report, един издател) — „без втори издател не се брои за нова“; „pare gains“ — коментар за цената; → „Новини: няма съществени“")

print("── 2. биотехът на 24.12 (РЕАЛНО) ──")
qb = run(FX["2026-12-24"]["biotech"]["list"], kind="biotech")
assert qb["list"] == [], [x["headline"] for x in qb["list"]]
assert why(qb, "STAT+: AstraZeneca licenses").startswith("само едно от трите (събитие при назована компания) — нужни са 2"), why(qb, "STAT+: AstraZeneca")
assert why(qb, "Nxera Pharma’s Partner").startswith("финансиране / сделка под $20 млн (US$12.5 Million)")                   # 24.12 (след fixes-2812-v, т. 3): плащането $12.5 млн —
#   под прага (до т. 3 — „само едно от трите (2 издателя)“: „Doses First Patient“ — не е резултат)
assert why(qb, "Viking shares fell 28%") == "коментар за цената на акцията"                                                # „fell 28% in one session“ — без събитие
print("  ✓ AstraZeneca (лиценз без сума, 1 издател) — едно от трите; Nxera — плащане $12.5 млн, под прага; Viking −28% — коментар за цената")

print("── 3. заглавията от пула 18–24.12 (РЕАЛНИ заглавия и издатели) ──")
rows = [row("Italian startup BionIT raises $7.2M to adapt its bionic hands for robotics", "SiliconANGLE", also=("Unite.AI", "EU-Startups")),
        row("Foundry Robotics borrows $40M from Palmer Luckey's Erebor Bank", "Dealroom", also=("Business Wire",)),
        row("Agility Robotics Targets 2027 Digit 5 Deliveries With $300 Million in Committed Orders", "TradingView", pub="2026-12-18T13:00Z"),
        row("Germany Clears Tesla's EMAG Buy, Says the Machines Make Robot Parts", "EVXL.co"),
        row("Kraken Robotics Cools Off After Surge of Naval Orders and Acquisition Activity", "kalkine.ca"),
        row("KIDZ AI Inc. (KIDZ) Stock: Rebounds as KIDZBOT Commercial Launch Targets Physical AI Market", "Blockonomi"),
        row("DCVC VI Sells 400,000 Agility Robotics Shares at $12.57", "kalkine.com"),
        row("Michael Klein Reports 5.19% Agility Robotics Stake After Dec 23 Distribution", "TipRanks"),
        row("Agility Robotics Soars 24% on Upbeat Update Touting $9 Billion Humanoid Robot Opportunity", "Investing.com"),
        row("HII Deploys AI-Powered Blasting Robot at Ingalls Shipbuilding", "StockTitan")]
q3 = run(rows)
kept = {x["headline"][:28]: x["why_in"] for x in q3["list"]}
assert set(kept) == {"Foundry Robotics borrows $40", "Agility Robotics Targets 202", "Germany Clears Tesla's EMAG "}, kept
assert kept["Agility Robotics Targets 202"][0] == "поръчка ≥ $100 млн ($300 Million)" and kept["Germany Clears Tesla's EMAG "][0] == "решение на регулатор"
assert why(q3, "Italian startup BionIT").startswith("финансиране / сделка под $20 млн ($7.2M)")                              # 24.12 (след fixes-2812-v, т. 3); до т. 3 — две от трите
assert why(q3, "Kraken Robotics Cools Off") == why(q3, "KIDZ AI Inc. (KIDZ) Stock") == why(q3, "Agility Robotics Soars 24%") == "коментар за цената на акцията"
assert why(q3, "DCVC VI Sells") == why(q3, "Michael Klein Reports") == "сделка с дялове на фонд / акционер — не е събитие за дружеството"
assert why(q3, "HII Deploys").startswith("само едно от трите (събитие при назована компания)")
print(f"  ✓ минават: Foundry (2 изд. + заем), Agility $300 млн поръчки (сама), Германия одобрява EMAG (сама); вън: BionIT $7.2M (под $20 млн), Cools Off, Rebounds, Soars 24%, DCVC, Klein, HII (1 от 3)")

print("── 4. движението само не стига; движение + събитие — да (СИНТЕТИЧНИ движения) ──")
mv = {"AGLT": {"pct": 7.0, "date": "2026-12-23"}}                                                           # СИНТЕТИЧНО: сесия, отворила след заглавието (12:00Z)
q4 = run([row("Agility Robotics surges after Morgan Stanley humanoid robot listing", "JournalArta", pub="2026-12-23T09:00Z"),
          row("Agility Robotics Shares Rise 21.55% on Digit Deployment Deals", "www.tokenpost.com", pub="2026-12-23T09:00Z")], moves=mv)
assert [x["headline"][:30] for x in q4["list"]] == ["Agility Robotics Shares Rise 2"], q4
assert q4["list"][0]["why_in"] == ["събитие при назована компания", "AGLT +7.0% (23.12)"]
assert why(q4, "Agility Robotics surges after").startswith("само едно от трите (AGLT +7.0% (23.12)); движението само по себе си не стига"), why(q4, "Agility Robotics surges")
print("  ✓ „surges after Morgan Stanley listing“ + 7% — „движението само по себе си не стига“; „Rise 21.55% on Digit Deployment Deals“ + 7% — събитие + движение")

print("── 5. The Robot Report — стара статия с нова дата (РЕАЛНО заглавие от 22.12; движението TER и вторият издател — СИНТЕТИЧНИ) ──")
ter = {"TER": {"pct": -8.3, "date": "2026-12-22"}}
bm_ter = na.priority_matchers([{"ticker": "TER", "name": "Teradyne"}])
j = lambda rs: nq.judge(rs, today="2026-12-23", on_topic=lambda t: robotics.is_theme(t) or bool(na.priority_hits(t or "", bm_ter)), matchers=bm_ter, moves=ter,
                        max_n=10, topic_rx=robotics._RX)
q5 = j([row("Teradyne merges AMR subsidiaries AutoGuide & MIR", "The Robot Report", pub="2026-12-22T10:21Z")])
assert not q5["list"] and q5["rejected"][0]["why"].startswith("The Robot Report връща и стари статии с нова дата"), q5
q5b = j([row("Teradyne merges AMR subsidiaries AutoGuide & MIR", "The Robot Report", pub="2026-12-22T10:21Z", also=("Business Wire",))])
assert q5b["list"] and q5b["list"][0]["why_in"][0] == "2 издателя", q5b
print("  ✓ сама — „без втори издател не се брои за нова“ (въпреки TER −8.3%); с втори издател — по правилото")

print("── 6. голямата новина и сумите (РЕАЛНИ заглавия; последните три — СИНТЕТИЧНИ) ──")
assert nq.big_kind("Regeneron plans 2027 US filing after PNH combination meets Phase III endpoints") == "резултат от фаза 2 / 3"
assert nq.big_kind("Innovent To Acquire Puhe Biopharma") == "придобиване"
assert nq.big_kind("MediciNova’s stock falls on ALS result; Grail offering raises $403M") == "финансиране ≥ $100 млн ($403M)"
assert nq.big_kind("Quantum Systems reaches $11 billion valuation in Series D extension") is None                        # оценката не е сумата на кръга
assert nq.big_kind("Agility Robotics (AGLT) Shares On Fire After $9B Market Opportunity") is None and nq.price_talk("Agility Robotics (AGLT) Shares On Fire After $9B Market Opportunity")
assert nq.big_kind("Company to present Phase 3 data at ASH") is None and nq.big_kind("Biotech seeks FDA approval for lead drug") is None   # СИНТЕТИЧНО: бъдещото — не
assert nq.big_kind("Startup raises RMB 1 billion in Series B") == "финансиране ≥ $100 млн (RMB 1 billion)"                 # СИНТЕТИЧНО: ≈ $140 млн по NEWS_QUALITY_FX
assert not nq.stake_deal("Company sells 5,000,000 shares in public offering")                                              # СИНТЕТИЧНО: емисия на дружеството — не дял на фонд
print("  ✓ фаза III, придобиване, $403M, „$11 billion valuation“ — не, „$9B Market Opportunity“ — не (и коментар), бъдещото — не, RMB 1 млрд ≈ $140 млн")

print("── 7. главната — до 5 реда (СИНТЕТИЧНИ редове) ──")
lst = [{"headline": f"новина {i}", "source": "S", "published": "2026-12-23T10:00Z"} for i in range(8)]
r = {"news": {"ok": True, "list": lst, "rejected": [], "stories": [{"headline": "история 1", "source": "A", "n_publishers": 6}, {"headline": "история 2", "source": "B", "n_publishers": 5}]},
     "basket": {"n": 1}, "members": []}
c = render.robotics_ctx({"robotics": r, "date": "2026-12-24"})
assert len(c["main_stories"]) == 2 and len(c["main_list"]) == 3 and c["main_more"] == 5 and len(c["list"]) == 8, (len(c["main_list"]), c["main_more"])
mk_e = lambda k, t: {"kind": k, "ticker": t, "name": t, "text": biotech.LABELS[k], "headline": f"{t} {k}", "published": "2026-12-22T10:00Z", "partners": [], "publishers": ["X"],
                     "all": [f"{t} {k}"], "dir": None}
evs = [mk_e("approval", "A1"), mk_e("phase3", "B1"), mk_e("offering", "O1"), mk_e("offering", "O2"), mk_e("offering", "O3"), mk_e("filing", "C1"), mk_e("deal", "D1")]
cb = render.biotech_ctx({"biotech": {"members": [], "events": evs, "news": {"ok": True, "list": lst[:3]}, "basket": {}, "move": {"text": None, "n": 1, "of": 1}}, "date": "2026-12-24"})
assert [e["ticker"] for e in cb["main_events"]] == ["A1", "B1", "D1", "C1", "O1"] and cb["main_list"] == [] and cb["main_more"] == 2 + 3, (cb["main_events"], cb["main_more"])   # fixes-2812-v (т. 1): по вида
print("  ✓ роботика: 2 истории + 3 новини = 5, „още 5 — в одита“; биотех: 5 събития (до 2 емисии), новините — в одита")

print("── 9. реплеят на 18–24.12 — фалшиви „големи“ и попадения по място (РЕАЛНИ заглавия от пула, изтеглени на 24.12) ──")
ek = lambda t: (biotech.classify(t) or {}).get("kind")
NOT_BIG = [
    "Zealand halts an obesity trial; Tenaya stops gene therapies; antimicrobial data and deals",          # компанията спира, не регулатор
    "GSK halts enrollment for 5 ADC trials amid safety review",
    "Racura Oncology Receives Final Ethics Approval for Seamless Phase 2b/3 EMILI Trial of RC220 in Relapsed or Refractory Acute Myeloid Leukemia and Selects PSI as Global CRO",
    "Korean biotech AimedBio wins U.S. trial clearance for ROR1 ADC AMB303",                              # разрешение да започне изпитване
    "Coultreon Gains EU Clearance to Expand COL-5671 Psoriasis Trial",
    "NeOnc Receives Official FDA Minutes Confirming NEO212 Study Design and Accelerated Approval Pathway",
    "Cambridge biotech plans move to Broad Institute building after first FDA approval",
    "Ian Mortimer on Xenon Pharmaceuticals’ push for FDA approval",
    "Zealand Pharma's dasiglucagon gets new chance at FDA approval",
    "Viking stock plummets 28%. The market no longer believes AbbVie will acquire it",
    "Jyong Biotech cites shareholder funding and ban...",                                                 # орязано заглавие
    "Transfer of Marketing Authorisation for Allergen Immunotherapy Tablet Actair® in Japan to CEOLIA Pharma",
    "JPM: Successful Mid-stage Phase II Trial of mRNA Vaccine in New Cancer Indication May Benefit China's CXO and Biopharma Sectors",
    "RZRA IPO News - Inflammatory diseases biotech Rezera submits new blank filing ahead of $200 million IPO",
]
for t in NOT_BIG:
    assert nq.big_kind(t, ek(t)) is None, (t, nq.big_kind(t, ek(t)))
STILL_BIG = {
    "Novartis misses main goal in Phase 3 blood disorder trial": "резултат от фаза 2 / 3",
    "Saphnelo LAVENDER Phase III trial meets endpoints": "резултат от фаза 2 / 3",
    "Updated: Novo wins approval for CagriSema, gets aggressive on pricing": "решение на регулатор",
    "FDA rejects Camurus’ acromegaly drug for the third time": "решение на регулатор",
    "MIMEDX Announces FDA 510(k) Clearance for AXIOFILL® NXT": "решение на регулатор",
    "Germany Clears Tesla's EMAG Buy, Says the Machines Make Robot Parts": "решение на регулатор",
    "Mujin Raises $168 Million In Series D Extension To Expand Physical AI And Robotics": "финансиране ≥ $100 млн ($168 Million)",
}
for t, k in STILL_BIG.items():
    assert nq.big_kind(t, ek(t)) == k, (t, nq.big_kind(t, ek(t)))
# „China’s …“ — място, не China Leadshine (002979.SZ, +5.4% на 21.12 — движението не е на дружеството от новината); UBTECH — по името (РЕАЛНИ имена от KOID)
mz = na.priority_matchers([{"ticker": "002979.SZ", "name": "China Leadshine Technology"}, {"ticker": "9880.HK", "name": "UBTECH Robotics"}])
hz = 'China\'s Zhongke Fifth Era raises back-to-back rounds as UBTECH, CICC back robot "brains'
assert "002979.SZ" in na.priority_hits(hz, mz) and nq.place_free(hz, mz) == {"9880.HK"}, nq.place_free(hz, mz)
qz = run([row(hz, "Dealroom", "2026-12-21T13:18Z")], today="2026-12-22", moves={"002979.SZ": {"pct": 5.4, "date": "2026-12-21"}})
assert not qz["list"] and "002979" not in why(qz, "China"), why(qz, "China")
# същата история с други думи на следващия ден — по общото число и името (Mujin $168M — 23.12 и 24.12)
sh = nq.remember([], [{"headline": "Mujin Raises $168 Million In Series D Extension To Expand Physical AI And Robotics"}], "2026-12-23")
qm = run([row("Mujin Raises $168M to Scale Its Robot Operating System", "Wowtale", "2026-12-23T16:15Z")], today="2026-12-24")
assert qm["list"], qm["rejected"]                                                        # без паметта — голяма новина (сама)
qm2 = nq.judge([row("Mujin Raises $168M to Scale Its Robot Operating System", "Wowtale", "2026-12-23T16:15Z")], today="2026-12-24", on_topic=lambda t: True, shown=sh,
               max_n=10)
assert not qm2["list"], qm2["list"]
# мнението около сделка — вън („spotlights interest“)
qr = run([row("Rhythm’s $10.1B deal spotlights interest in once ‘blackballed’ MC4R", "Endpoints News")], kind="biotech")
assert not qr["list"], qr["list"]
# изключените от темата (ANT — вън от биотеха по индустрията) не дават движение до новината в биотеха
mu = biotech.move_universe_entries({"ANT": "Anthropic", "XYZ": "Xyz Bio", "BSK": "Basket Co"}, {"BSK"}, [{"ticker": "ANT", "why": "индустрия"}])
assert [e["ticker"] for e in mu] == ["XYZ"], mu
config.NEWS_QUALITY_STRICT = 0
assert [e["ticker"] for e in biotech.move_universe_entries({"ANT": "Anthropic", "BSK": "Basket Co"}, {"BSK"}, [{"ticker": "ANT"}])] == ["ANT"]
config.NEWS_QUALITY_STRICT = 1
print("  ✓ 14 фалшиви „големи“ — вън (компанията спира, етична комисия / разрешение за изпитване, бъдещо, прехвърляне, орязано); 7 истински — остават;")
print("    „China’s …“ ≠ China Leadshine; Mujin $168M на 24.12 — стара история; „spotlights interest“ — мнение; ANT — без движение в биотеха")

print("── 8. описанието на правилото (одитът) ──")
t = nq.rules_text(10, 5)
assert "сама минава само голямата новина" in t and "2 от трите" in t and "$100 млн" in t and "The Robot Report — само с втори издател" in t and "движението само по себе си не стига" in t
assert "до 5 на главната" in t
config.NEWS_QUALITY_STRICT = 0
assert "поне едно от трите" in nq.rules_text(10)
config.NEWS_QUALITY_STRICT = 1
print("  ✓ „сама минава само голямата новина …; всичко друго — 2 от трите …“; при NEWS_QUALITY_STRICT=0 — правилото на т. 4")
print("OK")

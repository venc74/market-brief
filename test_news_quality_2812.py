"""
fixes-2812, т. 4 (24.12.2026): новините в „Роботика“ и „Биотехнологии“ — качество, не бройка (src/news_quality.py). До 24.12 списъкът беше първите 10 — таванът беше и цел:
„Stock in Focus“ (Kalkine), две раздавания на RSU (Kalkine Media и kalkine.com — един издател, брояха се за два), „Canopy Compute and the AI revolution“, „… explains Toyota“.
РЕАЛНО: tests/fixtures/news_lists_2026-12-23_24.json (видимите списъци и кошниците от живите брифове на 23.12 и 24.12).
СИНТЕТИЧНО (означено на реда): движението на акцията, паметта за „стара история“, редът без нищо минало, двата реда за подредбата.
Без мрежа, без data/. Пускане: python test_news_quality_2812.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
from src import news_quality as nq, robotics, biotech, news_aggregator as na, render
config.NEWS_QUALITY_STRICT, config.NEWS_REPRINT_SOURCES = 0, ""      # правилото на т. 4 („поне едно от трите“); строгото (fixes-2812-б) — test_news_strict_2812b.py
config.NEWS_QUALITY_SMALL_USD = 0                                      # сумите под $20 млн (24.12, след fixes-2812-v т. 3) — test_fixes_2812v2.py

FX = json.loads((ROOT / "tests" / "fixtures" / "news_lists_2026-12-23_24.json").read_text(encoding="utf-8"))["days"]


def run(day, kind, moves=None, shown=None, rows=None):
    d = FX[day][kind]
    bm = na.priority_matchers([{"ticker": m.get("ticker") or m.get("yahoo"), "name": m["name"]} for m in d["members"] if m.get("ticker") or m.get("yahoo")])
    if kind == "robotics":
        return nq.judge(rows or d["list"], today=day, on_topic=lambda t: robotics.is_theme(t) or bool(na.priority_hits(t or "", bm)), matchers=bm, moves=moves, shown=shown,
                        max_n=config.ROBOTICS_LIST_MAX, topic_rx=robotics._RX)
    return nq.judge(rows or d["list"], today=day, on_topic=lambda t: bool(biotech._BIO_WORDS.search(t or "")) or bool(na.priority_hits(t or "", bm)) or biotech.classify(t) is not None,
                    matchers=bm, moves=moves, shown=shown, max_n=config.BIOTECH_LIST_MAX, event_fn=lambda t: (biotech.classify(t) or {}).get("kind"), extra_skip=biotech._LIST_SKIP)


def why(q, start):
    return next(x["why"] for x in q["rejected"] if x["headline"].startswith(start))


print("── 1. роботиката на 24.12 (РЕАЛНО): от 10 остават 2 ──")
q = run("2026-12-24", "robotics")
kept = [x["headline"][:40] for x in q["list"]]
assert kept == ["Magazino is ready to deliver largest rob", "WINIT partners with HAI Robotics to mode"], kept
assert why(q, "Nasdaq Composite Stock in Focus") == "мнение или обща статия"
assert why(q, "Agility Robotics' General Counsel") == why(q, "Agility Robotics CEO Johnson") == "раздаване на акции на мениджъри (RSU / опции)"
assert why(q, "Trains, brains").startswith("не е по темата")                                                     # Canopy Compute — и в специализиран сайт
assert why(q, "Finding tiny lung tumors") == "мнение или обща статия"
assert why(q, "China's A-shares pare gains").startswith("един издател; събитие без назована компания") or why(q, "China's A-shares").startswith("един издател")
print(f"  ✓ {kept}; RSU ×2, „in focus“, Canopy Compute, „is just the beginning“ — в одита с причината")

print("── 2. роботиката на 23.12 и биотехът на 24.12 (РЕАЛНО) ──")
q23 = run("2026-12-23", "robotics")
assert {x["headline"][:30] for x in q23["list"]} == {"RoboSense to unveil 3D spatial", "Amazon backs Filics $15.8M rou"}, [x["headline"] for x in q23["list"]]
assert why(q23, "China’s Robot Export Controls") == "мнение или обща статия"                                    # „Could Shift Orders“ — предположение
assert why(q23, "Interview: NODAL founder") == "мнение или обща статия"
qb = run("2026-12-24", "biotech")
assert [x["headline"][:22] for x in qb["list"]] == ["Nxera Pharma’s Partner", "STAT+: AstraZeneca lic"], [x["headline"] for x in qb["list"]]
assert qb["list"][0]["why_in"] == ["2 издателя"] and qb["list"][1]["why_in"] == ["събитие при назована компания"]
assert why(qb, "Where does Duchenne") == why(qb, "Viking Therapeutics Just Crashed") == "мнение или обща статия"
print("  ✓ 23.12: RoboSense (нов продукт), Filics (финансиране); биотех: Neurocrine (2 издателя), AstraZeneca (лиценз)")

print("── 3. издателите: Kalkine Media и kalkine.com — един ──")
assert nq.pub_key("Kalkine Media") == nq.pub_key("kalkine.com") == nq.pub_key("Kalkine")
assert nq.pub_key("The Robot Report") == nq.pub_key("therobotreport.com") and nq.pub_key("Reuters World") == nq.pub_key("Reuters")
row = next(r for r in FX["2026-12-24"]["robotics"]["list"] if r["headline"].startswith("Agility Robotics' General Counsel"))
assert nq.publishers(row) == ["Kalkine Media"], nq.publishers(row)                                               # до 24.12: „+1 издател (kalkine.com)“
print("  ✓ „Kalkine Media“ + „kalkine.com“ → 1 издател")

print("── 4. движението след новината (СИНТЕТИЧНО: +7% за AGLT в сесия след заглавието) ──")
r23 = FX["2026-12-23"]["robotics"]
agl = next(r for r in r23["list"] if r["headline"].startswith("Agility Robotics surges"))
assert why(q23, "Agility Robotics surges").startswith("един издател")
mem = r23["members"]
tk = na.priority_hits(agl["headline"], na.priority_matchers([{"ticker": m.get("ticker") or m.get("yahoo"), "name": m["name"]} for m in mem if m.get("ticker") or m.get("yahoo")]))
assert tk, "Agility Robotics — в кошницата"
t = sorted(tk)[0]
pub = agl["published"]
day_after = "2026-12-23" if pub < "2026-12-23T14:30" else "2026-12-24"
q4 = run("2026-12-23", "robotics", moves={t: {"pct": 7.2, "date": day_after}})                                   # СИНТЕТИЧНО
hit = next(x for x in q4["list"] if x["headline"].startswith("Agility Robotics surges"))
assert hit["move"]["ticker"] == t and q4["list"][0] is hit, [x["headline"] for x in q4["list"]]                 # движението — първо
q4b = run("2026-12-23", "robotics", moves={t: {"pct": 7.2, "date": "2026-12-19"}})                               # сесия ПРЕДИ новината — не (biotech.move_after)
assert why(q4b, "Agility Robotics surges").startswith("един издател")
assert nq.view({"list": [hit], "rejected": []})["rows"][0]["move_txt"] == f"{t} +7.2% ({day_after[8:10]}.{day_after[5:7]})"
print(f"  ✓ {t} +7.2% в сесия след заглавието → минава, първи ред; сесия преди него → не")

print("── 5. стара история (СИНТЕТИЧНО: паметта от 23.12) ──")
shown = nq.remember([], [{"headline": "Magazino is ready to deliver largest robot order to Zalando logistics centers"}], "2026-12-23")
q5 = run("2026-12-24", "robotics", shown=shown)
assert why(q5, "Magazino is ready") == "стара история — показана на 23.12" and len(q5["list"]) == 1
assert nq.remember(shown, [], "2026-12-31") == []                                                                # след NEWS_QUALITY_REPEAT_DAYS — забравя
print("  ✓ същата история в нова статия → „стара история — показана на 23.12“")

print("── 6. нищо не минава (СИНТЕТИЧНО: само мненията) → „няма съществени новини“; одитът — с причините ──")
only = [r for r in FX["2026-12-24"]["robotics"]["list"] if "RSU" in r["headline"] or "in Focus" in r["headline"]]
q6 = run("2026-12-24", "robotics", rows=only)
assert q6["list"] == [] and len(q6["rejected"]) == 3
v = nq.view({"list": q6["list"], "rejected": q6["rejected"]})
assert v["none"] == "Новини: няма съществени" and "3 заглавия по темата не минаха правилата" in v["none_audit"]
assert nq.view({"list": [{"headline": "x"}]})["quality"] is False                                                # стар бриф (без проверката) — както до 24.12
brief = {"robotics": {"members": [], "basket": {"n": 170, "n_us": 80}, "news": {"ok": True, "list": [], "rejected": q6["rejected"], "stories": []}}, "watch": []}
c = render.robotics_ctx(brief)
assert c["open"] is False and c["line"].startswith("Роботика: нищо ново — няма съществени новини") and len(c["rejected"]) == 3
print(f"  ✓ «{c['line']}»; в одита — {len(c['rejected'])} с причината")

print("── 7. подредбата: движение → издатели → най-новото (СИНТЕТИЧНО) ──")
rows = [{"headline": "Acme Robotics wins $5M robot order from Zalando", "source": "A", "published": "2026-12-23T10:00Z", "also": []},
        {"headline": "Beta Robotics raises $20M Series B for humanoid robots", "source": "B", "published": "2026-12-23T12:00Z", "also": [{"source": "C", "headline": "Beta Robotics raises $20M"}]},
        {"headline": "Gamma Robotics unveils new humanoid robot hand", "source": "D", "published": "2026-12-23T13:00Z", "also": []}]
q7 = nq.judge(rows, today="2026-12-24", on_topic=robotics.is_theme, matchers=[], moves={}, shown=[], max_n=2)
assert [x["source"] for x in q7["list"]] == ["B", "D"] and why(q7, "Acme Robotics") == "над тавана от 2 реда", q7
print("  ✓ 2 издателя първи, после най-новото; над тавана — в одита")
print("── 8. една история — един ред (РЕАЛНИ заглавия от пула на 18.12 и 21–22.12, събрани наново на 24.12; датите и издателите — СИНТЕТИЧНО подредени) ──")
R = [{"headline": h, "source": src, "published": f"2026-12-22T{9 + k:02d}:00Z"} for k, (h, src) in enumerate([
    ("AbbVie signs $2.2B deal for Raynovent’s biweekly obesity drug RAY1225", "MLQ.ai"),
    ("AbbVie Enters into Exclusive Licensing Agreement with Raynovent, Expanding Obesity Pipeline", "BioSpace"),
    ("Bengaluru startup Epicure Robotics raises $1 million for kiosk expansion", "NewsBytes"),
    ("Epicure Robotics raises $1M seed to scale automated smoothie kiosks", "Dealroom"),
    ("AstraZeneca scraps volrustomig—once billed as a $5B opportunity—after Phase 3 setbacks", "BioSpace"),
    ("AstraZeneca licenses inhaled ASO program from Israeli biotech SpliSense", "더파마뉴스")])]
M = nq.merge_stories(R, lambda h: set(nq.named(h, [], set(), {})) | nq.lead_name(h, set()))
heads = [x["headline"][:20] for x in M]
assert len(M) == 4, [(x["headline"], [a["headline"] for a in x["also"]]) for x in M]
assert heads == ["AbbVie signs $2.2B d", "Bengaluru startup Ep", "AstraZeneca scraps v", "AstraZeneca licenses"], heads
assert [len(x["also"]) for x in M] == [1, 1, 0, 0]
print("  ✓ AbbVie – Raynovent ×2 → 1 ред (+1 издател); Epicure ×2 → 1; двете различни истории на AstraZeneca остават отделни")

print("── 9. вън по правилото (РЕАЛНИ заглавия от пула 21–24.12) ──")
J = lambda h, src="X": nq.judge([{"headline": h, "source": src, "published": "2026-12-23T10:00Z"}], today="2026-12-24", on_topic=lambda t: True, matchers=[], topic_rx=robotics._RX)
for h, w in [("Xtend AI Robotics (XTND) Stock Looks Reasonable On New Defense Contract", "мнение или обща статия"),
             ("Morgan Stanley sees SpaceX launch surge, robotaxi boom, robot disappointment in 2027 (SPCX)", "мнение или обща статия"),
             ("NeOnc, Jupiter, Biodexa, Serina, Merck and Moderna Highlight Biotech Catalysts Across Regulatory and Clinical Fronts", "мнение или обща статия"),
             ("Aytu BioPharma Deregisters Unsold Securities After Merger | AYTU SEC Filing - Form POS AM", "резюме на подаване в SEC — без самото събитие"),
             ("Keenon launches new T8 delivery robot at IREX2022", "стара история (2022)"),
             ("Indian Ambassador Seeks U.S. Investment and Partnerships for Biotech Startups", "обща статия — без назована компания и без събитие")]:
    q = J(h)
    assert not q["list"] and q["rejected"][0]["why"] == w, (h, q)
q = J("Amazon founder Jeff Bezos-backed robot startup raises $1.5 billion at $20.6 billion valuation")
assert q["list"], q["rejected"]                                                            # „valuation“ до набиране на пари — не е мнение (21.12)
assert nq.pub_key("kalkine.ca") == nq.pub_key("Kalkine Media") == nq.pub_key("kalkine.com") and nq.pub_key("Investing.com Nigeria") == nq.pub_key("Investing.com")
print("  ✓ мнение / обзор / SEC резюме / изложение от 2022 / обща статия — в одита с причината; набиране „at $20.6 billion valuation“ остава; Kalkine (.ca / .com / Media) — един издател")

print("── 10. движението — по име с главна буква (РЕАЛНИ заглавия; матчерите — СИНТЕТИЧНИ) ──")
U = na.priority_matchers([{"ticker": "RPAY", "name": "Repay Holdings"}, {"ticker": "AGEN", "name": "Agenus Inc"}])
assert nq.cap_hits("Lunit leaders plan $31.2 billion-won share sale to repay personal debts", U) == set()
assert nq.cap_hits("Agenus adds former Replimune exec as BOT+BAL advances in Phase III", U) == {"AGEN"}
print("  ✓ „to repay personal debts“ не е RPAY; „Agenus adds …“ е AGEN")

print("OK")

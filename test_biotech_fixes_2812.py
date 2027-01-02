"""
fixes-2812, т. 7 (24.12.2026): „Биотехнологии“ — кошницата и събитията.
1) ANT, инструментите и диагностиката (GRAL, ILMN, PACB, TXG, QSI, GH, NTRA …) бяха в кошницата: правилото по индустрията в Yahoo (BIOTECH_EXCLUDE_INDUSTRIES) е вярно,
   но профилите не дойдоха НИТО веднъж в Actions (data/biotech_basket.json: 0 профила; quoteSummary — „празен отговор“ 23.12, HTTP 401 24.12 — т. 9). С реалните профили
   правилото ги маха: ANT = Anthropic, PBC (Software - Application), диагностиката — Diagnostics & Research, секвенаторите — Medical Devices.
2) „CMPS (CMPS)“ — без профил името падаше на тикъра; сега — от кошницата / картата на SEC.
3) Второ събитие в същото заглавие („A …; B …“) се губеше (MediciNova, Cullinan — 24.12).
4) „FDA прие заявлението за преглед“ ≠ „Заявление до FDA“ (подадено).
4б) „Not Met“ — провал (до 24.12 „met“ в „Not Met“ даваше успех); клауза без подлог с изхода („…; Primary Endpoint Not Met“) — към предишната.
5) Едно правило за движението (28.12-б, т. 11 — и в news_quality): сесия, отворила след ПЪРВОТО заглавие. CMPS имаше ход, GRAL — не, макар и двете заглавия на реда да са от ~16:00 UTC:
   ходът на CMPS е по първото заглавие (13:53 UTC, преди отварянето). Сега редът казва часа на първото заглавие, а без ход — „ходът — още няма цяла сесия след новината“.
РЕАЛНО: tests/fixtures/biotech_profiles_2026-12-24.json (Yahoo quoteSummary от компютъра, 24.12 ~10:00 CET); заглавията — от живия бриф на 24.12 (data/2026-12-24.json → biotech.events).
СИНТЕТИЧНО (означено на реда): матчерите, движенията, профилът на MediciNova, кошницата.
Без мрежа, без data/. Пускане: python test_biotech_fixes_2812.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
from src import biotech as bt, news_aggregator as na, render

PR = json.loads((ROOT / "tests" / "fixtures" / "biotech_profiles_2026-12-24.json").read_text(encoding="utf-8"))["tickers"]
prof = {t: bt.profile_from(j, "2026-12-24") for t, j in PR.items() if "quoteSummary" in j}

print("── 1. кошницата с реалните профили: ANT, диагностиката и инструментите — вън (РЕАЛНИ профили; кошницата — СИНТЕТИЧНА) ──")
basket = {"funds": {"ARKG": {"rows": [{"ticker": t, "name": t} for t in ["ANT", "ILMN", "PACB", "TXG", "QSI", "GH", "CMPS", "SDGR"]]},
                    "XBI": {"rows": [{"ticker": t, "name": t} for t in ["GRAL", "NTRA", "CDNA", "TWST", "CGEM", "CRSP"]]}}, "profiles": prof}
keep, cut = bt.members(basket)
why = {m["ticker"]: m["reason"] for m in cut}
assert set(why) == {"ANT", "ILMN", "PACB", "TXG", "QSI", "GH", "GRAL", "NTRA", "CDNA"}, why
assert {m["ticker"] for m in keep} == {"CMPS", "SDGR", "TWST", "CGEM", "CRSP"}, [m["ticker"] for m in keep]
assert prof["ANT"]["industry"] == "Software - Application" and "Software - Application" in why["ANT"], why["ANT"]
assert prof["CMPS"]["industry"] == "Medical Care Facilities"                        # остава: собствен кандидат в клиниката по описанието (BIOTECH_KEEP_RE)
print("  ✓ вън: " + "; ".join(f"{t} — {why[t]}" for t in ("ANT", "GRAL", "PACB")) + " …; остават CMPS, SDGR (собствен кандидат), TWST, CGEM, CRSP")
print("  ✓ без профил (както в Actions до 24.12) — не се изключва на сляпо:", bt.members({"funds": basket["funds"]})[1] == [])

print("── 2. второто събитие в заглавието (РЕАЛНИ заглавия от 24.12; матчерите, профилите и движенията — СИНТЕТИЧНИ) ──")
m = na.priority_matchers([{"ticker": "MNOV", "name": "MEDICINOVA"}, {"ticker": "GRAL", "name": "Grail Inc"}, {"ticker": "CGEM", "name": "Cullinan Therapeutics"},
                          {"ticker": "MRNA", "name": "Moderna"}])
items = [{"title": "MediciNova’s stock falls on ALS result; Grail offering raises $403M", "source": "Endpoints News", "published": "2026-12-23T16:03Z"},
         {"title": "Safety debate overshadows Cullinan data; FDA begins review of Merck, Moderna vaccine", "source": "BioPharma Dive", "published": "2026-12-23T12:42Z"}]
pr2 = {"MNOV": {"industry": "Biotechnology", "cap_usd": 2e8, "price": 2.5}}
ev = bt.events(items, m, pr2, {"GRAL": {"pct": -4.0, "date": "2026-12-23"}}, {"GRAL", "CGEM", "MRNA"})
got = {(e["ticker"], e["kind"]) for e in ev["rows"]}
assert got == {("MNOV", "trial"), ("GRAL", "offering"), ("CGEM", "trial"), ("MRNA", "accepted")}, got
old = config.BIOTECH_ALL_CLAUSES
config.BIOTECH_ALL_CLAUSES = 0
assert {(e["ticker"], e["kind"]) for e in bt.events(items, m, pr2, {}, {"GRAL", "CGEM", "MRNA"})["rows"]} == {("GRAL", "offering"), ("MRNA", "accepted")}   # както до 24.12
config.BIOTECH_ALL_CLAUSES = old
t = ("MediciNova Announces Topline Results from the COMBAT-ALS Phase 2b/3 Clinical Trial of MN-166 (ibudilast) in Amyotrophic Lateral Sclerosis; "
     "Primary Endpoint Not Met in the Overall Studied ALS Population")                                  # РЕАЛНО (GlobeNewswire, 23.12)
e = bt.events([{"title": t, "source": "GlobeNewswire", "published": "2026-12-23T12:00Z"}], m, pr2, {}, set())["rows"]
assert [(x["ticker"], x["kind"], x["text"]) for x in e] == [("MNOV", "phase3", "Фаза 3 — провал")], e      # до 24.12 — „Фаза 3 — успех“ („met“ в „Not Met“); на живо не стигна (без профил)
assert bt.classify("SAP stock drops after ServiceNow, Fortinet results weigh") is None                    # РЕАЛНО: отчети, не изпитване
print("  ✓ MediciNova (резултат) и Grail (емисия); Cullinan (резултат) и Moderna (FDA прие); с BIOTECH_ALL_CLAUSES = 0 — само по едно, както до 24.12")
print("  ✓ „…; Primary Endpoint Not Met …“ — изходът на същото изпитване: „Фаза 3 — провал“ (до 24.12 — „успех“); „SAP … results“ — не е събитие")

print("── 3. приета ≠ подадена (РЕАЛНИ заглавия от 23–24.12) ──")
for t, k in [("Compass’ closely watched psychedelic medicine to get speedy FDA review", "accepted"),
             ("Compass CEO Says Firm Is ‘Launch-Ready’ After FDA Accepts Application For Depression Treatment – Retail Sees FDA Decision By February", "accepted"),
             ("FDA Accepts Clene’s New Drug Application for CNM-Au8 in ALS and Grants Priority Review", "accepted"),
             ("Disc Medicine (IRON) Resubmits FDA Application For Bitopertin In Rare Blood Disorders", "filing")]:
    c = bt.classify(t)
    assert c and c["kind"] == k, (t, c)
# 02.01.2027 (news-0201 т. 30 / 37): планът за подаване е намерение, не заявление — без етикет (до 02.01 — „Заявление до FDA“, както „Immix Eyes … BLA“)
assert bt.classify("Celltrion plans January FDA filing for obesity candidate CT-G32") is None
assert bt.LABELS["accepted"] == "FDA прие заявлението за преглед" and bt.LABELS["filing"] == "Заявление до FDA"
print("  ✓ „FDA прие заявлението за преглед“ — Compass ×2, Clene; „Заявление до FDA“ — Disc Medicine (повторно подаване); Celltrion (план) — без етикет (т. 30)")

print("── 4. едно правило за движението — сесия, отворила след ПЪРВОТО заглавие; на реда — часът му (часовете — РЕАЛНИ от брифа на 24.12; движенията — СИНТЕТИЧНИ) ──")
mv = {"pct": 3.0, "date": "2026-12-23"}
assert bt.move_after(mv, "2026-12-23T13:53Z") == mv                                   # CMPS: първото заглавие — преди отварянето (14:30 UTC)
assert bt.move_after(mv, "2026-12-23T16:03Z") is None                                 # GRAL: в сесията — още няма цяла сесия след новината (28.12-б, т. 11)
assert bt.move_after({"pct": 8.4, "date": "2026-12-21"}, "2026-12-22T09:00Z") is None # BIOA: ходът преди новината — не
cm = {"kind": "accepted", "text": "FDA прие заявлението за преглед", "ticker": "CMPS", "name": None, "move": mv, "move_before": False, "headline": "Compass’ … speedy FDA review",
      "published": "2026-12-23T16:01Z", "first_published": "2026-12-23T13:53Z"}
gr = {"kind": "offering", "text": "Емисия на акции (разводняване)", "ticker": "GRAL", "name": None, "move": None, "move_before": True, "move_seen": "2026-12-23", "headline": "… Grail offering raises $403M",
      "published": "2026-12-23T16:03Z", "first_published": "2026-12-23T16:03Z"}
c = render.biotech_ctx({"biotech": {"members": [], "events": [cm, gr], "news": {"ok": True, "list": []}, "basket": {}}})
e1, e2 = c["events"]
assert e1["move_txt"] == "+3.0% (23.12)" and e1["first_txt"] == "първо заглавие 23.12 13:53 UTC", e1
assert e2["move_txt"] == "ходът — няма сесия след новината в данните (последната — 23.12)" and e2["first_txt"] == "", e2
ev = bt.events([{"title": "Grail offering raises $403M", "source": "Endpoints News", "published": "2026-12-23T16:03Z"}], na.priority_matchers([{"ticker": "GRAL", "name": "Grail Inc"}]),
               {}, {"GRAL": {"pct": -4.0, "date": "2026-12-23"}}, {"GRAL"})["rows"][0]
assert ev["move"] is None and ev["move_before"] and ev["move_seen"] == "2026-12-23", ev
print("  ✓ CMPS: „+3.0% (23.12)“ · „първо заглавие 23.12 13:53 UTC“ (показаното е от 16:01); GRAL: „ходът — няма сесия след новината в данните (последната — 23.12)“")

print("── 5. името вместо „CMPS (CMPS)“ (името — от кошницата; СИНТЕТИЧНО) ──")
br = {"biotech": {"members": [{"ticker": "CMPS", "name": "Compass Pathways", "src": ["ARKG"]}],
                  "events": [{"kind": "accepted", "text": "FDA прие заявлението за преглед", "ticker": "CMPS", "name": None, "move": None, "headline": "y"}],
                  "news": {"ok": True, "list": []}, "basket": {}}}
assert render.biotech_ctx(br)["events"][0]["name"] == "Compass Pathways"
print("  ✓ „Compass Pathways (CMPS)“")
print("OK")

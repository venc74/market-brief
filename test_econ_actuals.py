"""
04.12.2026 (пакет 30.11–04.12, Б8): данните след 08:30 Ню Йорк в карето в 15:05 — числата (BLS; молбите за помощ — фактът от Nasdaq, DoL не е достъпен за скрипт), консенсус и
предишно (календарът на Nasdaq — консенсусът в 09:05, предишното от сутринта), и кои предстоят и кога. На 04.12 NFP беше −6K при консенсус 92K, а карето каза „заглавия в източниците няма, а календарът очаква днес … Michigan
Consumer Sentiment (10:00) — празното НЕ значи, че не са излезли“; на 01.12 — същото за ISM и JOLTS в 10:00, които в 09:05 още не бяха излезли.

РЕАЛНО: tests/fixtures/econ_actuals_2026-12.json — отговорът на BLS (11 серии, 05.12), календарът на Nasdaq за 01.12, 03.12 и 04.12 (05.12, с факта), календарът на деня от
         сутрешните брифове и полетата за данните от карето в 15:05 на същите дни; tests/fixtures/ep_aaon_sanm_2026-11-10.json и brief_2026-10-19.json — рамката на карето и страницата.
СИНТЕТИЧНО (означено на реда): денят на изданието на CPI / PPI за октомври (датата не е в историята — календарът е от 16.11), фактът за молбите на 03.12, провалите.
Пускане: python test_econ_actuals.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib, tempfile, io, contextlib, re, html as _h, datetime as dt
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_econ_act_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import econ_actuals as ea, econ_calendar as ec, preopen, render

FX = json.loads((ROOT / "tests" / "fixtures" / "econ_actuals_2026-12.json").read_text(encoding="utf-8"))
FRAME = json.loads((ROOT / "tests" / "fixtures" / "ep_aaon_sanm_2026-11-10.json").read_text(encoding="utf-8"))["preopen"]
B19 = json.loads((ROOT / "tests" / "fixtures" / "brief_2026-10-19.json").read_text(encoding="utf-8"))
flat = lambda s: re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", s)))
BLS = ea.parse_bls(FX["bls"])
nasdaq = lambda d: ec.parse_econ(FX["nasdaq"][d], dt.date.fromisoformat(d))
morning = lambda d: FX["morning"][d]["econ"]
D04, D03, D01 = dt.date(2026, 12, 4), dt.date(2026, 12, 3), dt.date(2026, 12, 1)
assert "Michigan Consumer Sentiment (10:00)" in FX["boxes"]["2026-12-04"]["econ_expected"] and FX["boxes"]["2026-12-04"]["econ"] == []   # РЕАЛНО: така излезе на 04.12

print("── 1. 04.12, 09:05 Ню Йорк: числата от BLS, консенсусът — календарът в 09:05, предишното — сутрешният (преди изданието); 10:00 — „предстоят“ ──")
asked = []
r = ea.collect(D04, "09:05", morning("2026-12-04"), calendar_fn=lambda d: nasdaq("2026-12-04"), bls_fn=lambda s: (asked.append(list(s)), FX["bls"])[1])
assert asked == [["CES0500000003", "CES0000000001", "LNS14000000"]]                                         # една заявка, само излезлите ключови
L = [ea.line(x) for x in r["released"]]
assert L == ["08:30 · Average Hourly Earnings (ноември 2026): +0.2% м/м · консенсус 0.3% · предишно 0.4% — под консенсуса · BLS CES0500000003",
             "08:30 · Average Hourly Earnings (ноември 2026): +3.0% г/г · консенсус 3.0% · предишно 3.1% — колкото консенсуса · BLS CES0500000003",
             "08:30 · Nonfarm Payrolls (ноември 2026): −6K · консенсус 92K · предишно 165K (ревизирано +144K) — под консенсуса · BLS CES0000000001",
             "08:30 · Unemployment Rate (ноември 2026): 4.0% · консенсус 4.1% · предишно 4.1% — под консенсуса · BLS LNS14000000"], L
# консенсусът 3.5% за Michigan 1-Year — от календара на Nasdaq (свален на 05.12; сутрешният го нямаше); пускането в 09:05 чете календара в този момент
assert ea.upcoming_line(r["upcoming"]) == "Предстоят днес: 10:00 Ню Йорк (16:00 Берлин) — Michigan 1-Year Inflation Expectations (консенсус 3.5%), Michigan Consumer Sentiment (консенсус 53.4)"
assert r["calendar_source"] == "Nasdaq в 09:05" and r["bls_error"] is None
nas = {(x["event"], x["actual"]) for x in nasdaq("2026-12-04")}
assert ("Nonfarm Payrolls", "-6K") in nas and ("Unemployment Rate", "4.0%") in nas                         # BLS = фактът на Nasdaq след изданието
for x in L:
    print("    (РЕАЛНО) " + x)
print("    (РЕАЛНО) " + ea.upcoming_line(r["upcoming"]))

print("── 2. 01.12, 09:05: ISM и JOLTS са в 10:00 — само „предстоят“, без заявка към BLS ──")
asked.clear()
r1 = ea.collect(D01, "09:05", morning("2026-12-01"), calendar_fn=lambda d: nasdaq("2026-12-01"), bls_fn=lambda s: asked.append(s))
assert r1["released"] == [] and asked == []
assert ea.upcoming_line(r1["upcoming"]) == ("Предстоят днес: 10:00 Ню Йорк (16:00 Берлин) — ISM Manufacturing PMI (консенсус 55.0), JOLTS Job Openings (консенсус 7.440M), "
                                            "FOMC Member Bowman Speaks")      # 10.12.2026 (пакет 10.12, А4): и Fed — речта е в календара на Nasdaq в 09:05 (сутрешният бриф я нямаше)
assert FX["boxes"]["2026-12-01"]["econ_expected"] == ["ISM Manufacturing PMI (10:00)", "JOLTS Job Openings (10:00)"]       # до 04.12 — „очаква днес … празното НЕ значи, че не са излезли“
assert morning("2026-12-01")[0]["consensus"] == "55.2"                                                     # сутрешният — пренесен от 30.11; в 09:05 Nasdaq — 55.0
r1b = ea.collect(D01, "10:20", morning("2026-12-01"), calendar_fn=lambda d: nasdaq("2026-12-01"))       # закъсняло пускане (СИНТЕТИЧНО: 10:20) — фактът от Nasdaq
assert [ea.line(x) for x in r1b["released"]][0] == "10:00 · ISM Manufacturing PMI: 55.4 · консенсус 55.0 · предишно 55.5 — над консенсуса · Nasdaq"
print(f"  ✓ «{ea.upcoming_line(r1['upcoming'])}»")

print("── 3. 03.12: молбите за помощ — DoL не е достъпен; без факт в календара — казва го ──")
r3 = ea.collect(D03, "09:05", morning("2026-12-03"), calendar_fn=lambda d: nasdaq("2026-12-03"), bls_fn=lambda s: 1 / 0)
assert nasdaq("2026-12-03") == [] and [x["event"] for x in r3["released"]] == ["Initial Jobless Claims"]                     # РЕАЛНО: Nasdaq върна празно
assert ea.line(r3["released"][0]) == ("08:30 · Initial Jobless Claims: няма число · консенсус 188K · предишно 189K · "
                                      "DoL: изданието не е достъпно за скрипт, а календарът още няма факта — виж заглавията"), ea.line(r3["released"][0])
fresh = [{**morning("2026-12-03")[0], "actual": "201K"}]                                                    # СИНТЕТИЧНО: фактът в календара
r3b = ea.collect(D03, "09:05", morning("2026-12-03"), calendar_fn=lambda d: fresh)
assert ea.line(r3b["released"][0]).startswith("08:30 · Initial Jobless Claims: 201K · консенсус 188K · предишно 189K — над консенсуса · Nasdaq · DoL: изданието не е достъпно")
print(f"  ✓ «{ea.line(r3['released'][0])}»")

print("── 4. BLS не стига / месецът още не е излязъл — изрично, фактът от Nasdaq като резерва ──")
rf = ea.collect(D04, "09:05", morning("2026-12-04"), calendar_fn=lambda d: nasdaq("2026-12-04"), bls_fn=lambda s: 1 / 0)       # СИНТЕТИЧНО: провал
nfp = next(x for x in rf["released"] if x["event"] == "Nonfarm Payrolls")
assert rf["bls_error"].startswith("ZeroDivisionError") and nfp["actual"] == "-6K" and nfp["source"] == "Nasdaq" and nfp["note"].startswith("BLS: не се провери (ZeroDivisionError")
cpi_row = {"event": "CPI", "time_ny": "08:30", "consensus": "0.3%", "previous": "0.3%"}                   # СИНТЕТИЧНО: CPI за ноември на 10.12
v = ea.bls_value("CPI", cpi_row, BLS, dt.date(2026, 12, 10))
assert v == {"stale": "BLS още не е публикувал ноември 2026 (последното — октомври 2026)", "period": "ноември 2026"}
oct_day = dt.date(2026, 11, 13)                                                                             # СИНТЕТИЧНО: денят на изданието за октомври
got = {ev: ea.bls_value(ev, {"event": ev, "consensus": c}, BLS, oct_day)["actual"] for ev, c in (("CPI", "0.3%"), ("Core CPI", "0.3%"), ("PPI", "0.4%"), ("Core PPI", "0.3%"))}
assert got == {"CPI": "+0.4% м/м", "Core CPI": "+0.3% м/м", "PPI": "+0.3% м/м", "Core PPI": "+0.3% м/м"}, got                      # от РЕАЛНИТЕ индекси (СА)
# РЕАЛНО: BLS няма октомври 2025 за CPI (CUUR0000SA0) и за домакинското проучване (LNS14000000) — спирането на правителството през 2025; г/г за октомври 2026 не се смята,
# и редът с консенсус за г/г (3.0%) не се сравнява с м/м (+0.4%) — бележка и фактът от календара
assert (2025, 10) not in BLS["CUUR0000SA0"] and (2025, 10) not in BLS["LNS14000000"] and (2025, 9) in BLS["CUUR0000SA0"]
assert ea.bls_value("CPI", {"event": "CPI", "consensus": "3.0%"}, BLS, oct_day) == {"missing": "CUUR0000SA0", "gap": "BLS няма октомври 2025 — г/г не се смята"}
yy = ea.build(oct_day, "09:05", [{"event": "CPI", "time_ny": "08:30", "consensus": "0.3%", "previous": "0.3%"},
                                 {"event": "CPI", "time_ny": "08:30", "consensus": "3.0%", "previous": "3.0%", "actual": "3.1%"}], BLS)     # СИНТЕТИЧНО: редовете и фактът 3.1%
assert [ea.line(x) for x in yy["released"]] == ["08:30 · CPI (октомври 2026): +0.4% м/м · консенсус 0.3% · предишно 0.3% — над консенсуса · BLS CUSR0000SA0",
                                                "08:30 · CPI: 3.1% · консенсус 3.0% · предишно 3.0% — над консенсуса · Nasdaq · BLS няма октомври 2025 — г/г не се смята"], yy
assert ea.bls_value("Average Hourly Earnings", {"consensus": "3.0%"}, BLS, D04)["actual"] == "+3.0% г/г"                          # двойката с едно име — по консенсуса
assert ea.versus(-6, "92K") == "под консенсуса" and ea.versus(4.1, "4.1%") == "колкото консенсуса" and ea.versus(1, "") is None
print(f"  ✓ провал на BLS → фактът от Nasdaq с етикет; CPI на 10.12 — «{v['stale']}»; октомври от индексите: {got}")

print("── 5. preopen.run, карето и имейлът (СИНТЕТИЧНО: рамката на карето от 10.11 с данните на 04.12) ──")
NOW = dt.datetime(2026, 12, 4, 14, 5, tzinfo=dt.timezone.utc)                                               # 09:05 Ню Йорк
with contextlib.redirect_stdout(io.StringIO()):
    res = preopen.run(NOW, frames5={}, brief={"week_calendar": {"days": [FX["morning"]["2026-12-04"]]}}, records=[], watched=[], universe=[],
                      calendar_fn=lambda d: nasdaq("2026-12-04"), bls_fn=lambda s: FX["bls"])
assert [ea.line(x) for x in res["econ_today"]["released"]] == L
box = {**FRAME, "date": "2026-12-04", "time_ny": "09:05", "time_berlin": "15:05", "gaps": [], "levels": [], "watch": [], "econ": [],
       "econ_expected": FX["boxes"]["2026-12-04"]["econ_expected"], "econ_today": res["econ_today"]}
b = copy.deepcopy(B19)
b["preopen"] = box
with contextlib.redirect_stdout(io.StringIO()):
    page = flat(render.render_dashboard(b, publish=False))
    mail = flat(preopen.email_html(box))
assert "Икономически данни днес · часът — Ню Йорк" in page and L[2] in page and "Предстоят днес: 10:00 Ню Йорк (16:00 Берлин)" in page
assert "заглавия в източниците няма, а календарът очаква днес" not in page                               # подвеждащият ред — само за стари карета
assert "Данни днес" in mail and "Nonfarm Payrolls −6K срещу 92K" in mail and "16:00 · " in mail                                  # 20.12.2026: числото срещу консенсуса, предстоящите — с часа в Берлин
old = {**box}
old.pop("econ_today")
b["preopen"] = old
with contextlib.redirect_stdout(io.StringIO()):
    page_old = flat(render.render_dashboard(b, publish=False))
assert "заглавия в източниците няма, а календарът очаква днес Average Hourly Earnings (08:30)" in page_old                      # старото каре — както беше
src = (ROOT / "src" / "preopen.py").read_text(encoding="utf-8")
assert "calendar_fn=_calendar_fn(), bls_fn=_bls_fn()," in src
print("  ✓ run() → econ_today; карето и имейлът — числата и „Предстоят“; старото каре (без econ_today) — както досега")
print("\n✅ test_econ_actuals: всичко мина")

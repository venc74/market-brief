"""
24.12.2026 (dates-2912, т. 1): официалната дата на публикуване — BEA, Census, Fed (затворените федерални служби, G.17) и правилото за молбите (src/release_dates.py);
календарът на седмицата — по официалната дата, с бележка в одита (apply_week, audit_lines); пазачът на датите приема сряда, когато федералните служби са затворени в четвъртък.

РЕАЛНО:
  • tests/fixtures/bea_release_dates_2026-12-24.json — https://apps.bea.gov/API/signup/release_dates.json, свален на 24.12.2026 (целият файл, без промени);
  • tests/fixtures/census_listview_2026-12-24.html.gz — https://www.census.gov/economic-indicators/calendar-listview.html (графикът за 2027), свален на 24.12.2026;
  • tests/fixtures/census_listview_2026_2026-12-24.html.gz — https://www.census.gov/economic-indicators/calendar-listview-2026.html, свален на 24.12.2026;
  • tests/fixtures/fed_calendar_2026-12-24.json.gz — https://www.federalreserve.gov/json/calendar.json, свален на 24.12.2026 (целият файл; обявата
    „Federal government offices will be closed on December 24, 2026“ — в "announcement");
  • tests/fixtures/dates_2912_briefs.json — календарите на брифовете от 24.12, 23.12 и 23.11 и карето в 15:05 на 24.12 (бележката е във файла).
  Датата на DOL (сряда, 23.12) — преписана ръчно от изданието https://www.dol.gov/ui/data.pdf (видяно в браузъра на 24.12.2026: „EMBARGOED UNTIL 8:30 A.M. (Eastern)
  Wednesday, December 23, 2026“) — DOL отказва на скрипт (403), затова не е файл.
СИНТЕТИЧНО — само там, където е казано. Без мрежа, без data/. Пускане: python test_release_dates_2912.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, gzip, copy, pathlib, datetime as dt

ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import config  # noqa: E402
from src import release_dates as rd, econ_calendar, render  # noqa: E402

FX = ROOT / "tests" / "fixtures"
bea_raw = (FX / "bea_release_dates_2026-12-24.json").read_bytes()
cen_2027 = gzip.decompress((FX / "census_listview_2026-12-24.html.gz").read_bytes())
cen_2026 = gzip.decompress((FX / "census_listview_2026_2026-12-24.html.gz").read_bytes())
fed_raw = gzip.decompress((FX / "fed_calendar_2026-12-24.json.gz").read_bytes())      # суровите байтове, както ги дава сървърът (с BOM)
briefs = json.loads((FX / "dates_2912_briefs.json").read_text(encoding="utf-8"))
URLS = {config.RELEASE_DATES_BEA_URL: bea_raw, config.RELEASE_DATES_FED_URL: fed_raw,
        config.RELEASE_DATES_CENSUS_URLS[0]: cen_2027, config.RELEASE_DATES_CENSUS_URLS[1].format(year=2026): cen_2026}

print("── разборът на официалните графици (РЕАЛНИ файлове от 24.12) ──")
bea = rd.parse_bea(json.loads(rd._text(bea_raw)))
assert "2026-12-23" in bea["Gross Domestic Product"] and "2027-01-28" in bea["Gross Domestic Product"], bea["Gross Domestic Product"]
assert "2026-12-23" in bea["Personal Income and Outlays"] and "2027-01-28" in bea["Personal Income and Outlays"]
c26, c27 = rd.parse_census(rd._text(cen_2026)), rd.parse_census(rd._text(cen_2027))
dur = next(v for k, v in c26.items() if k.startswith("Advance Report on Durable Goods"))
assert "2026-12-23" in dur and "2026-11-25" in dur, dur
assert "2026-12-23" in next(v for k, v in c26.items() if k.startswith("New Residential Sales"))
assert "2026-12-17" in next(v for k, v in c26.items() if k.startswith("New Residential Construction"))
assert "2026-12-16" in next(v for k, v in c26.items() if k.startswith("Advance Monthly Sales for Retail"))
assert "2027-01-27" in next(v for k, v in c27.items() if k.startswith("Advance Report on Durable Goods"))
assert "2027-01-07" in next(v for k, v in c27.items() if k.startswith("Full Report - Manufacturers"))
assert fed_raw[:3] == b"\xef\xbb\xbf"                                                      # РЕАЛНО: файлът на Fed започва с BOM — 24.12 на живо r.text → JSONDecodeError
try:
    json.loads(fed_raw.decode("latin-1")); raise AssertionError("без BOM ли е вече?")
except json.JSONDecodeError:
    pass
fed = rd.parse_fed(json.loads(rd._text(fed_raw)))
assert "2026-12-24" in fed["closures"] and fed["closures"]["2026-12-24"].startswith("обява на Fed: Federal government offices will be closed on December 24, 2026"), fed["closures"].get("2026-12-24")
assert "2025-01-09" in fed["closures"]                                       # денят на траур (09.01.2025) — „All previously scheduled releases … postponed“
assert "2026-01-27" not in fed["closures"] and "2026-01-26" not in fed["closures"]   # времето — „all releases as scheduled“: изданията излизат
assert "2026-12-16" in fed["G.17"] and "2027-01-15" in fed["G.17"], fed["G.17"][-6:]
print("  BEA, Census (2026 и 2027), Fed — датите и обявата за 24.12 ✓")

print("── федералните празници по закона = празниците в календара на Fed (РЕАЛНО, 2026 и 2027) ──")
for y in (2026, 2027):
    fed_h = {k for k, v in fed["closures"].items() if k.startswith(str(y)) and v.startswith("Fed: ")}
    ours = set(rd.federal_holidays(y))
    assert fed_h == ours, (y, sorted(fed_h ^ ours))
assert rd.federal_holidays(2027)["2027-12-31"] == "New Year's Day" and "2027-12-24" in rd.federal_holidays(2027)    # 25.12 и 01.01.2028 — в събота
print("  2026 и 2027 — същите дни ✓")

print("── правилото за молбите ──")
off = rd.fetch_official(dt.date(2026, 12, 24), get=lambda url: URLS[url])
assert not off["errors"], off["errors"]
c = rd.claims_date("2026-12-24", off)
assert c["date"] == "2026-12-23" and c["note"].startswith("по правило: федералните служби са затворени в четвъртък 24.12"), c        # DOL: сряда 23.12
saved = dict(config.FEDERAL_OFFICE_CLOSURES)
assert rd.claims_date("2026-12-24", None)["date"] == "2026-12-23"                       # календарът на Fed не се изтегли — резервата от config.py
config.FEDERAL_OFFICE_CLOSURES = {}
assert rd.claims_date("2026-12-24", None)["date"] == "2026-12-24"                       # без обявата — правилото не знае (затова резервата)
config.FEDERAL_OFFICE_CLOSURES = saved
assert rd.claims_date("2026-11-26", None)["date"] == "2026-11-25"                       # Thanksgiving → сряда
assert rd.claims_date("2026-12-31", off) == {"date": "2026-12-31", "note": None, "confirmed": False}     # обикновен четвъртък (01.01 е петък)
assert rd.claims_date("2027-01-07", off)["date"] == "2027-01-07"
syn = {"closures": {"2026-12-23": "СИНТЕТИЧНО — затворено и в сряда"}}
c = rd.claims_date("2026-12-24", syn)
assert c["date"] == "2026-12-22" and c["note"].endswith("предишният работен ден, вторник 22.12 — непотвърдено"), c
print("  24.12 → 23.12, Thanksgiving → сряда, 31.12 и 07.01 — без промяна, и сряда затворена → предишният работен ден, „непотвърдено“ ✓")

print("── сверката по събитие (РЕАЛНИ графици) ──")
o = rd.official("Initial Jobless Claims", "2026-12-24", off)
assert o["status"] == "moved" and o["date"] == "2026-12-23" and o["basis"] == "правило", o
assert rd.official("GDP", "2026-12-23", off)["status"] == "same"
assert rd.official("Core PCE Price Index", "2026-12-23", off)["status"] == "same"
assert rd.official("Durable Goods Orders", "2026-12-23", off)["status"] == "same"
assert rd.official("New Home Sales", "2026-12-23", off)["status"] == "same"
assert rd.official("Industrial Production", "2026-12-16", off)["status"] == "same"
o = rd.official("Building Permits", "2026-11-25", rd.fetch_official(dt.date(2026, 11, 23), get=lambda url: URLS.get(url, cen_2026)))
assert o["status"] == "unchecked" and "до ±3 дни" in o["reason"], o           # Nasdaq на 25.11, Census — 18.11: друго издание, не преместване
o = rd.official("ISM Manufacturing PMI", "2027-01-04", off)
assert o["status"] == "unchecked" and o["reason"] == "няма официален график, който се чете от скрипт", o
o = rd.official("GDP", "2026-12-23", {**off, "errors": {"BEA": "HTTP 503"}})
assert o["status"] == "unchecked" and o["reason"] == "графикът на BEA не се изтегли (HTTP 503)", o
print("  молбите → 23.12; БВП, PCE, поръчките, новите жилища, G.17 — същата дата; Building Permits 25.11 — не е сверена; ISM — без график ✓")

print("── календарът на брифа от 24.12 (РЕАЛЕН) — молбите са излезли на 23.12 ──")
w24 = copy.deepcopy(briefs["brief_2026-12-24"]["week_calendar"])
rd.apply_week(w24, dt.date(2026, 12, 24), off)
d24 = next(d for d in w24["days"] if d["date"] == "2026-12-24")
assert d24["econ"] == [], d24["econ"]
assert [(x["event"], x["date"], x["cal_date"], x["source"]) for x in w24["released_early"]] == [("Initial Jobless Claims", "2026-12-23", "2026-12-24", "ForexFactory")], w24["released_early"]
m = w24["official_moves"]
assert m == ["Initial Jobless Claims — по официалния график сряда 23.12, не 24.12 (ForexFactory, от 23.12); по правило: федералните служби са затворени в четвъртък 24.12 "
             "(обява на Fed: Federal government offices will be closed on December 24, 2026) → сряда 23.12 — излязло преди днес"], m
assert w24["official"]["closures"]["2026-12-24"] and not w24["official"]["errors"]
print("  ", m[0])

print("── календарът на брифа от 23.12 (РЕАЛЕН) — молбите идват днес ──")
w23 = copy.deepcopy(briefs["brief_2026-12-23"]["week_calendar"])
rd.apply_week(w23, dt.date(2026, 12, 23), rd.fetch_official(dt.date(2026, 12, 23), get=lambda url: URLS.get(url, cen_2026)))
d23 = next(d for d in w23["days"] if d["date"] == "2026-12-23")
cl = [x for x in d23["econ"] if x["event"] == "Initial Jobless Claims"]
assert len(cl) == 1 and cl[0]["moved_from"] == "2026-12-24" and cl[0]["consensus"] == "190K", cl
assert not next(d for d in w23["days"] if d["date"] == "2026-12-24")["econ"]
assert "released_early" not in w23
print("  молбите — в 23.12 (от 24.12), консенсус 190K ✓")

print("── пазачът на датите: Thanksgiving (РЕАЛНО — брифът от 23.11) ──")
w11 = briefs["brief_2026-11-23"]["week_calendar"]
assert w11["errors"] == ["Initial Jobless Claims е на сряда 25.11 — датите на източника не съвпадат"]      # така беше на 23.11
by_day = {d["date"]: d.get("econ") or [] for d in w11["days"]}
assert econ_calendar.dates_ok(by_day) is None                                    # сряда 25.11 — по правило (Thanksgiving)
bad = econ_calendar.dates_ok({"2026-11-27": [{"event": "Initial Jobless Claims"}]})       # СИНТЕТИЧНО: петък
assert bad == "Initial Jobless Claims е на петък 27.11, а по правило — сряда 25.11 — датите на източника не съвпадат", bad
w11c = copy.deepcopy(w11)
rd.apply_week(w11c, dt.date(2026, 11, 23), None)
assert any(x["event"] == "Initial Jobless Claims" for x in next(d for d in w11c["days"] if d["date"] == "2026-11-25")["econ"]) and not w11c["official_moves"]
print("  сряда 25.11 — без грешка и без преместване ✓")

print("── одитът ──")
lines = rd.audit_lines(w24, "2026-12-24")
assert lines[0].startswith("Официална дата: Initial Jobless Claims — по официалния график сряда 23.12"), lines
assert lines[1] == ("Датите на данните — сверени с официалните графици: BEA, Census, Fed, графикът на BLS (config.py); молбите — по правило (четвъртък; при затворени "
                    "федерални служби — сряда)."), lines[1]
assert rd.audit_lines({"days": []}, "2026-12-24") == []                           # стар бриф — без сверката
w_err = copy.deepcopy(briefs["brief_2026-12-23"]["week_calendar"])
rd.apply_week(w_err, dt.date(2026, 12, 23), {"errors": {"BEA": "HTTP 503", "Census": "ReadTimeout", "Fed": "HTTP 403"}})
la = rd.audit_lines(w_err, "2026-12-23")
assert "BEA (не се изтегли: HTTP 503), Census (не се изтегли: ReadTimeout), Fed (не се изтегли: HTTP 403)" in la[1], la
assert any(x.startswith("Не са сверени: ") and "Core PCE Price Index" in x and "графикът на BEA не се изтегли (HTTP 503)" in x for x in la), la
assert any("Initial Jobless Claims" in x for x in w_err["official_moves"])        # молбите — по правило и без Fed (резервата в config.py)
wb = {"days": [{"date": "2026-12-24", "econ": "СИНТЕТИЧНО — счупено"}]}
rd.apply_week_safe(wb, dt.date(2026, 12, 24), off)                                 # не вдига; одитът казва, че сверката пропадна
assert rd.audit_lines(wb, "2026-12-24") == [f"⚠ Сверката на датите с официалните графици пропадна ({wb['official_error']}) — датите са по календара"], wb
ctx = render._week_calendar_ctx(w24, "2026-12-24")
assert ctx["official"][0] == lines[0], ctx["official"]
print("  ", lines[0][:110], "…")
print("OK: test_release_dates_2912")

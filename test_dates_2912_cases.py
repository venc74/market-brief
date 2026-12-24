"""
24.12.2026 (dates-2912, т. 4): трите случая, поискани от Венци, през цялата верига — календарът (carry_forward → apply_week) → карето в 15:05 (econ_actuals.collect)
→ имейлът (preopen.has_news) → главната („Данни днес“) → одитът.
  1. 23.12 вечер → 24.12: календарът от 23.12 държи молбите за 24.12 (ForexFactory); на 24.12 — „излезе на 23.12“, не „днес“, без имейл.
  2. Обикновен четвъртък (31.12, 07.01) — без промяна: молбите излизат в деня, „Данни днес“, повод за имейл.
  3. Thanksgiving (26.11) → сряда 25.11: календарът на Nasdaq — сряда (вярно), пазачът на датите вече не го брои за грешка, карето на 25.11 — „днес“.

РЕАЛНО: tests/fixtures/dates_2912_briefs.json (календарите на брифовете от 23.12, 24.12 и 23.11); tests/fixtures/fed_calendar_2026-12-24.json.gz (обявата за 24.12);
        FRED ICSA — преписан ръчно от fred.stlouisfed.org/series/ICSA на 24.12.2026 (12.12: 181,000; 19.12: 181,000).
СИНТЕТИЧНО: редовете за 31.12 и 07.01 (календарът на брифа от 24.12 няма данни за 28–31.12 — Nasdaq не е питан, ForexFactory дава само текущата седмица) — датите
        и часът са реалните (четвъртък, 08:30 Ню Йорк), консенсусът — изкуствен; както и FRED за 26.12 / 02.01 в случай 2.
Без мрежа, без data/. Пускане: python test_dates_2912_cases.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, gzip, copy, pathlib, datetime as dt

ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import config  # noqa: E402
from src import econ_calendar, econ_actuals as ea, release_dates as rd, preopen, main_page, render  # noqa: E402

FX = ROOT / "tests" / "fixtures"
briefs = json.loads((FX / "dates_2912_briefs.json").read_text(encoding="utf-8"))
fed_raw = gzip.decompress((FX / "fed_calendar_2026-12-24.json.gz").read_bytes())      # суровите байтове, както ги дава сървърът (с BOM)
off_live = rd.fetch_official(dt.date(2026, 12, 24), get=lambda url: fed_raw if url == config.RELEASE_DATES_FED_URL else (_ for _ in ()).throw(ConnectionError("СИНТЕТИЧНО: без мрежа")))
assert set(off_live["errors"]) == {"BEA", "Census"} and "2026-12-24" in off_live["closures"]
fred = lambda data: (lambda ids, d: {k: v for k, v in data.items() if k in ids})
ICSA = {"ICSA": [("2026-12-05", 195000.0), ("2026-12-12", 181000.0), ("2026-12-19", 181000.0)]}
day = lambda w, iso: next(d for d in w["days"] if d["date"] == iso)

print("── 1. 23.12 вечер → 24.12 (РЕАЛНО) ──")
w23 = copy.deepcopy(briefs["brief_2026-12-23"]["week_calendar"])          # така е било в брифа от 23.12 (преди сверката): молбите — 24.12, ForexFactory
assert [e["event"] for e in day(w23, "2026-12-24")["econ"]] == ["Initial Jobless Claims"]
# сутринта на 24.12: Nasdaq не е питан, ForexFactory вече няма молбите → денят е празен; carry_forward ги пренася от брифа на 23.12 — както на живо
w24 = {"days": [{"date": "2026-12-24", "weekday": "четвъртък", "earnings": [], "fed": [], "econ": [], "econ_error": "не е питан (2 таймаута по-рано)"},
                {"date": "2026-12-28", "weekday": "понеделник", "earnings": [], "fed": [], "econ": [], "econ_error": "не е питан (2 таймаута по-рано)"}], "errors": []}
econ_calendar.carry_forward(w24, w23, "2026-12-23", dt.date(2026, 12, 24))
assert day(w24, "2026-12-24")["econ"][0]["stale_from"] == "2026-12-23"
assert day(w24, "2026-12-24")["econ"] == day(briefs["brief_2026-12-24"]["week_calendar"], "2026-12-24")["econ"]       # = истинският календар от 24.12
rd.apply_week(w24, dt.date(2026, 12, 24), off_live)
assert day(w24, "2026-12-24")["econ"] == [] and w24["released_early"][0]["date"] == "2026-12-23"
res = ea.collect(dt.date(2026, 12, 24), "09:05", day(w24, "2026-12-24")["econ"], fred_fn=fred(ICSA), official=w24["official"], early_rows=w24["released_early"])
assert res["released"] == [] and len(res["earlier"]) == 1, res
assert ea.earlier_line(res["earlier"][0]).startswith("излезе на 23.12, не днес · Initial Jobless Claims (седмицата до 19.12): 181K"), ea.earlier_line(res["earlier"][0])
assert not preopen.has_news({"econ_today": res}) and main_page.data_today({"econ_today": res})["rows"] == []
cal = main_page.calendar({"date": "2026-12-24", "week_calendar": w24})
assert not any("Jobless" in l for d in cal["days"] for l in d["lines"]), cal                # и в календара на главната — не за 24.12
aud = render._week_calendar_ctx(w24, "2026-12-24")["official"]
assert aud[0].startswith("Официална дата: Initial Jobless Claims — по официалния график сряда 23.12, не 24.12 (ForexFactory, от 23.12); по правило: федералните служби "
                         "са затворени в четвъртък 24.12 (обява на Fed: Federal government offices will be closed on December 24, 2026) → сряда 23.12 — излязло преди днес"), aud
print("  24.12: „излезе на 23.12, не днес“, без имейл, без „Данни днес“; в одита —", aud[0][:80], "…")
# и самият 23.12 по новия ред: сутрешният календар ги слага в 23.12 → карето на 23.12 — „днес“ и повод за имейл
w23n = copy.deepcopy(briefs["brief_2026-12-23"]["week_calendar"])
rd.apply_week(w23n, dt.date(2026, 12, 23), off_live)
r23 = ea.collect(dt.date(2026, 12, 23), "09:05", day(w23n, "2026-12-23")["econ"], fred_fn=fred({"ICSA": ICSA["ICSA"][:2]}), official=w23n["official"])
cl = [x for x in r23["released"] if x["event"] == "Initial Jobless Claims"]
assert len(cl) == 1 and cl[0]["missing"] == "late" and r23["earlier"] == [] and preopen.has_news({"econ_today": r23}), r23   # FRED на 23.12 още няма 19.12 — „още не е налично“
print("  23.12 (по новия ред): молбите — „Данни днес“ в 08:30, числото „още не е налично“ (FRED — до 12.12), повод за имейл ✓")

print("── 2. обикновен четвъртък — 31.12 и 07.01 (СИНТЕТИЧНИ редове, реални дати) ──")
for today, thu, sat, prev_sat in (("2026-12-28", "2026-12-31", "2026-12-26", "2026-12-19"), ("2027-01-04", "2027-01-07", "2027-01-02", "2026-12-26")):
    row = {"date": thu, "time_ny": "08:30", "event": "Initial Jobless Claims", "actual": "", "consensus": "185K", "previous": "181K", "source": "ForexFactory"}
    w = {"days": [{"date": today, "econ": []}, {"date": thu, "econ": [dict(row)]}], "errors": []}
    rd.apply_week(w, dt.date.fromisoformat(today), off_live)
    assert w["official_moves"] == [] and "released_early" not in w and day(w, thu)["econ"] == [row], w
    assert econ_calendar.dates_ok({thu: [row]}, off_live) is None
    data = {"ICSA": ICSA["ICSA"] + ([(prev_sat, 181000.0)] if prev_sat > "2026-12-19" else []) + [(sat, 184000.0)]}      # СИНТЕТИЧНО: седмиците след 19.12
    r = ea.collect(dt.date.fromisoformat(thu), "09:05", day(w, thu)["econ"], fred_fn=fred(data), official=w["official"])
    assert [x["event"] for x in r["released"]] == ["Initial Jobless Claims"] and r["released"][0]["actual"] == "184K" and r["earlier"] == [] and r["later"] == [], r
    assert preopen.has_news({"econ_today": r}) and main_page.data_today({"econ_today": r})["rows"][0]["name"] == "Initial Jobless Claims"
    print(f"  {thu[8:10]}.{thu[5:7]}: без преместване, „Данни днес“ 184K, повод за имейл ✓")

print("── 3. Thanksgiving (26.11) → сряда 25.11 (РЕАЛНО — брифът от 23.11) ──")
assert rd.claims_date("2026-11-26")["date"] == "2026-11-25"
assert "сряда 25.11" in rd.claims_date("2026-11-26")["note"] and "Thanksgiving Day" in rd.claims_date("2026-11-26")["note"]
w11 = copy.deepcopy(briefs["brief_2026-11-23"]["week_calendar"])
assert econ_calendar.dates_ok({d["date"]: d.get("econ") or [] for d in w11["days"]}) is None      # на 23.11 — „датите на източника не съвпадат“
rd.apply_week(w11, dt.date(2026, 11, 23), None)
assert w11["official_moves"] == [] and any(e["event"] == "Initial Jobless Claims" for e in day(w11, "2026-11-25")["econ"])
r25 = ea.collect(dt.date(2026, 11, 25), "09:05", day(w11, "2026-11-25")["econ"], official=w11["official"])
assert any(x["event"] == "Initial Jobless Claims" for x in r25["released"]) and r25["earlier"] == [] and r25["later"] == [], r25
print("  25.11: по правило (Thanksgiving на 26.11) — сряда; без грешка в календара; карето — „днес“ ✓")
print("OK: test_dates_2912_cases")

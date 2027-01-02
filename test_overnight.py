"""
18.11.2026 (спешно, т. 2): блокът „Нощта“ (src/overnight.py) — от кода, без AI, в началото на брифа: отчетите след затварянето на предишната сесия (EPS факт срещу очаквана —
Nasdaq; приходи — Yahoo срещу очакваните, записани сутринта преди отчета; прогноза — само дословно заглавие; движението след затварянето) и ES / NQ / доларът спрямо 16:00 Ню Йорк,
10Y (затварянето) и ZN=F. Всеки ред с източника; липсва → „няма данни“.

РЕАЛНО: tests/fixtures/overnight_2026-11-18.json.gz — календарът за 17.11 от брифа на 17.11 (NVDA след затварянето), Nasdaq за 17.11 след отчетите (NVDA EPS $2.68 срещу $2.47),
Yahoo quoteSummary NVDA (приходи $115.84 млрд за 3Q2026, earningsDate 17.11 21:00 UTC), 5-мин. бари NVDA / ES=F / NQ=F / DX-Y.NYB / ZN=F / ^TNX до 18.11 01:35 Ню Йорк и заглавията
на четирите източника до 18.11 06:43 UTC (свалени на 18.11 следобед — НЕ точният пул на брифа). СИНТЕТИЧНО (означено): записаното очакване за приходите (т. 2), отговорът на
Yahoo за capture_estimates (т. 3), заглавието с прогноза (т. 4), празните входове (т. 5).
Пускане: python test_overnight.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, gzip, copy, pathlib, tempfile, io, contextlib, re, datetime as dt
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_night_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
import pandas as pd
from src import overnight as ov, render

FX = json.loads(gzip.decompress((ROOT / "tests" / "fixtures" / "overnight_2026-11-18.json.gz").read_bytes()))
frame = lambda d: pd.DataFrame(list(d.values()), index=pd.to_datetime(list(d.keys()), utc=True), columns=["Open", "High", "Low", "Close", "Volume"])
FR = {k: frame(v) for k, v in FX["frames"].items()}
NOW = dt.datetime(2026, 11, 18, 6, 35, tzinfo=dt.timezone.utc)                     # 07:35 Берлин — часът на брифа
PREV = {"week_calendar": {"days": [FX["calendar_2026_11_17"]]}}

print("── 1. РЕАЛНО: 18.11 — NVDA и пазарът през нощта ──")
r = ov.build("2026-11-18", PREV, frames=FR, now_utc=NOW, nasdaq_rows=FX["nasdaq_2026_11_17"], qs=FX["qs"], pool=FX["pool"])
assert r["session"] == "2026-11-17" and [c["ticker"] for c in r["companies"]] == ["NVDA"]
L = r["companies"][0]["lines"]
assert L == ["EPS $2.68 срещу $2.47 очаквана (Nasdaq)",
             "приходи $115.84 млрд (Yahoo; очакване: няма данни — не е записано преди отчета)",
             "прогноза: няма заглавие в източниците на новините",
             "след затварянето +3.9% ($161.46 в 18:55 Ню Йорк срещу $155.46; Yahoo)"], L
M = [m["text"] for m in r["market"]]
assert M[0] == "ES (S&P 500 фючърс) +0.19% (7 377.25 в 01:30 Ню Йорк спрямо 16:00 на 17.11; Yahoo)" and M[1].startswith("NQ (Nasdaq-100 фючърс) +0.55%"), M
assert M[2].startswith("долар (DXY) +0.19%") and M[3] == "10Y 5.10% (затваряне 17.11, Yahoo ^TNX — нощем няма котировка)" and M[4].startswith("фючърсът на 10-годишните (ZN=F) +0.03%")
assert ov.yahoo_when(FX["qs"]["NVDA"], "2026-11-17") == "след затварянето"
assert ov.guidance_headline("NVIDIA Corporation", "NVDA", FX["pool"]) is None                  # „… swing lower“ (AP) не е прогноза
print("  ✓ " + " · ".join(L)[:150] + "…")

print("── 2. СИНТЕТИЧНО: очакването за приходите, записано сутринта преди отчета ──")
P2 = copy.deepcopy(PREV); P2["week_calendar"]["days"][0]["earnings"][0].update(revenue_estimate=112.1e9, estimate_as_of="2026-11-17")
r2 = ov.build("2026-11-18", P2, frames=FR, now_utc=NOW, nasdaq_rows=FX["nasdaq_2026_11_17"], qs=FX["qs"], pool=FX["pool"])
assert r2["companies"][0]["lines"][1] == "приходи $115.84 млрд срещу $112.10 млрд очаквани (Yahoo, записани 17.11 преди отчета)", r2["companies"][0]["lines"][1]
print("  ✓ „приходи $115.84 млрд срещу $112.10 млрд очаквани …“")

print("── 3. СИНТЕТИЧНО: capture_estimates — само днешните след затварянето / с неизвестен час ──")
W = {"days": [{"date": "2026-11-18", "earnings": [{"ticker": "PANW", "when": "след затварянето"}, {"ticker": "LOW", "when": "преди отварянето"}]},
              {"date": "2026-11-19", "earnings": [{"ticker": "WMT", "when": "преди отварянето"}]}]}
ce = lambda t: {"calendarEvents": {"earnings": {"earningsDate": [{"fmt": "2026-11-18"}], "revenueAverage": {"raw": 2.6e9}, "earningsAverage": {"raw": 0.52}}}}
assert ov.capture_estimates(W, "2026-11-18", qs_fn=ce) == 1
assert W["days"][0]["earnings"][0]["revenue_estimate"] == 2.6e9 and "revenue_estimate" not in W["days"][0]["earnings"][1]
other = lambda t: {"calendarEvents": {"earnings": {"earningsDate": [{"fmt": "2027-02-01"}], "revenueAverage": {"raw": 3e9}}}}
W2 = {"days": [{"date": "2026-11-18", "earnings": [{"ticker": "PANW", "when": "след затварянето"}]}]}
assert ov.capture_estimates(W2, "2026-11-18", qs_fn=other) == 0                                 # Yahoo вижда друга дата — не се записва
print("  ✓ PANW записан; LOW (преди отварянето) — не; друга дата в Yahoo — не")

print("── 4. СИНТЕТИЧНО: заглавие с прогноза ──")
pool = FX["pool"] + [{"source": "Reuters Business", "published": "2026-11-17T21:31Z", "title": "Nvidia forecasts fourth-quarter revenue above estimates - Reuters"}]
g = ov.guidance_headline("NVIDIA Corporation", "NVDA", pool)
assert g["title"].startswith("Nvidia forecasts fourth-quarter revenue") and g["source"] == "Reuters Business"
assert ov.name_keys("Walt Disney Company (The)", "DIS") == ["Walt Disney", "Disney", "DIS"]
print("  ✓ „Nvidia forecasts fourth-quarter revenue above estimates“ (Reuters)")

print("── 5. СИНТЕТИЧНО: липсващи данни — „няма данни“, не тишина ──")
r5 = ov.build("2026-11-18", PREV, frames={}, now_utc=NOW, nasdaq_rows=[], qs={}, pool=[], pool_checked=False)
assert r5["companies"][0]["lines"] == ["EPS: няма данни (отчетът още не е в Nasdaq / Yahoo)", "приходи: няма данни (Yahoo още не дава тримесечието)",
                                      "прогноза: заглавията не се провериха", "след затварянето: няма данни (Yahoo без post-market бари)"]
assert all("няма данни" in m["text"] for m in r5["market"])
r6 = ov.build("2026-11-18", {}, frames=FR, now_utc=NOW)
assert r6["companies"] == [] and r6["notes"][0].startswith("отчети след затварянето на 17.11 от следените компании няма")
print("  ✓ празните входове — всеки ред казва „няма данни“")

print("── 6. страницата и имейлът ──")
B = json.loads((ROOT / "tests" / "fixtures" / "brief_2026-10-19.json").read_text(encoding="utf-8"))
b = copy.deepcopy(B); b["overnight"] = r
with contextlib.redirect_stdout(io.StringIO()):
    page = render.render_dashboard(b, publish=False)
    mail = render.render_email(b)
txt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", page))
assert "Нощта · отчетите след затварянето на 17.11 и фючърсите" in txt and "NVDA · NVIDIA" in txt and "EPS $2.68 срещу $2.47 очаквана (Nasdaq)" in txt
assert txt.index("Нощта · отчетите") < txt.index("Пазарен термометър")
mt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", mail))                                             # 20.12.2026: кратко, движението първо
assert "Нощта" in mt and "S&amp;P +0.19%" in mt and "EPS $2.68 срещу $2.47" in mt and "Източник" not in mt
b2 = copy.deepcopy(B); b2.pop("overnight", None)
with contextlib.redirect_stdout(io.StringIO()):
    assert "Нощта · отчетите" not in render.render_dashboard(b2, publish=False)
print("  ✓ в началото на страницата и в имейла; стар бриф — без блока")
print("── 7. run_for_brief: предишният бриф с календар отпреди 18.11 (РЕАЛНИ отговори, СИНТЕТИЧНО подменена мрежа) ──")
from src import econ_calendar as ec, preopen as po
orig = (ec.fetch_earnings, ov.fetch_quote_summary, po.fetch_market)
ec.fetch_earnings = lambda d: [dict(r) for r in FX["nasdaq_2026_11_17"]]
ov.fetch_quote_summary = lambda t, modules="": FX["qs"].get(t, {})
po.fetch_market = lambda syms: {k: v for k, v in FR.items() if k in syms}
try:
    with contextlib.redirect_stdout(io.StringIO()):
        rr = ov.run_for_brief("2026-11-18", PREV, ours={}, pool=FX["pool"], now_utc=NOW)
finally:
    ec.fetch_earnings, ov.fetch_quote_summary, po.fetch_market = orig
tk = [c["ticker"] for c in rr["companies"]]
assert tk[0] == "NVDA" and "HD" not in tk and set(tk) == {"NVDA", "DIS", "BHP"}, tk      # HD — преди отварянето по Yahoo (13:30 UTC); DIS, BHP — Yahoo без часа за 17.11
assert any("по Yahoo (Nasdaq го губи след отчета)" in n for n in rr["notes"])
print(f"  ✓ {tk}: HD (преди отварянето) — вън; DIS, BHP — с бележка за часа")
print("── 8. 19.12.2026 (пакет 19.12, Б8): Micron на 18.12 — името, прогнозата, очакването ──")
assert ov.name_keys("Micron Technology, Inc.", "MU") == ["Micron Technology", "Micron", "MU"] and ov.name_keys("Royal Bank Of Canada", "RY") == ["Royal Bank Of Canada", "RY"]      # до 19.12: „Technology“, „Canada“
assert ov.name_keys("Palo Alto Networks, Inc.", "PANW") == ["Palo Alto Networks", "Palo", "PANW"] and ov.name_keys("Dell Technologies Inc.", "DELL") == ["Dell Technologies", "Dell", "DELL"]
# РЕАЛНО: заглавията за Micron в пула на брифа от 18.12.2026 (news_diag.raw, дословно)
MU = [["CNBC", "2026-12-18T06:26Z", "Nasdaq-100 futures slide, dragged lower by Micron’s post-earnings slump: Live updates"],
      ["CNBC", "2026-12-17T23:21Z", "Micron beats on earnings as revenue more than quadruples. Stock still drops"],
      ["Reuters Business", "2026-12-17T23:39Z", "Micron flags pressure on chip demand from export controls, China weakness - Reuters"],
      ["CNBC", "2026-12-18T01:48Z", "Micron's beat-and-raise wasn't enough. What's hitting the stock and how we feel about it"],
      ["Reuters Business", "2026-12-18T02:10Z", "Sembcorp signs power supply deal with Micron, announces $1.9 billion project - Reuters"],
      ["Reuters Business", "2026-12-17T16:39Z", "Micron deepens US chipmaking push with $25 billion New York investment - Reuters"]]
g = ov.guidance_headline("Micron Technology, Inc.", "MU", MU)
assert g["title"].startswith("Micron flags pressure on chip demand") and ov.guidance_headline("Micron Technology, Inc.", "MU", [MU[0], MU[1], MU[4], MU[5]]) is None
# РЕАЛНИ заглавия от Google News за същата вечер (18.11–17.12): не са прогноза на компанията
for bad in ("Micron fiscal Q1 2027 earnings: record revenue tops guidance", "Oracle announces Strong Q2 Results, beating revenue guidance by nearly $1 billion", "Costco Stock Forecast 2027 amid Strong Q1 2027 Report",
            "Micron Just Blew Past Its Forecast. Wall Street Still Wanted More.", "Salesforce and Snowflake earnings: AI metrics and guidance in focus"):
    nm = bad.split()[0]
    assert ov.guidance_headline(nm, "ZZZZ", [["x", None, bad]]) is None, bad
assert ov.guidance_headline("Oracle Corporation", "ORCL", [["CNBC", None, "Oracle beats on earnings and guidance as cloud revenue jumps 80%"]])       # РЕАЛНО (брифът от 15.12) — остава
raw = (ROOT / "tests" / "fixtures" / "overnight_gnews_micron_2026-12-17.xml").read_bytes()             # РЕАЛНО: Google News RSS за вечерта на 17.12 (свален на 19.12.2026)
gg = ov.google_guidance("Micron Technology, Inc.", "MU", "2026-12-17", dt.datetime(2026, 12, 18, 6, 30, tzinfo=dt.timezone.utc), fetch=lambda u: raw)
assert (gg["source"], gg["title"]) == ("Investing.com", "Micron shares drop despite record quarter, strong outlook") and gg["published"].startswith("2026-12-17T21:14"), gg
assert ov.google_guidance("Micron Technology, Inc.", "MU", "2026-12-17", dt.datetime(2026, 12, 17, 20, 0, tzinfo=dt.timezone.utc), fetch=lambda u: raw) is None            # преди 16:00 Ню Йорк — нищо
def _boom(u):
    raise TimeoutError("x")
assert ov.google_guidance("Micron Technology, Inc.", "MU", "2026-12-17", dt.datetime(2026, 12, 18, 6, 30, tzinfo=dt.timezone.utc), fetch=_boom) == {"error": "TimeoutError"}
print("  ✓ „Micron flags pressure …“ от нашия пул; без него — Google News с издателя; „tops guidance“ / „Stock Forecast“ — не")

print("── 9. Б8: паднала заявка към Yahoo — втори опит с нов crumb и причина (СИНТЕТИЧНО) ──")
class _401(Exception):
    pass
calls = []
def flaky(url, params=None):
    calls.append(url)
    if len(calls) == 1:
        raise _401("HTTP Error 401: Invalid Crumb")
    return {"quoteSummary": {"result": [{"calendarEvents": {"earnings": {}}}]}}
fresh = []
config.YAHOO_QS_YF_FORMAT = 0                                                    # пакет 2, т. 5 (02.01.2027): тук — старият вид (ръчно нулиране на crumb); новият — по-долу
assert ov.fetch_quote_summary("MU", get=flaky, fresh_crumb=lambda: fresh.append(1)) == {"calendarEvents": {"earnings": {}}} and fresh == [1] and "MU" not in ov.QS_FAIL
config.YAHOO_QS_YF_FORMAT = 1                                                    # като yfinance: вторият опит — без ръчно нулиране (yfinance сам сменя cookie стратегията)
calls.clear(); fresh.clear()
assert ov.fetch_quote_summary("MU", get=flaky, fresh_crumb=lambda: fresh.append(1)) == {"calendarEvents": {"earnings": {}}} and fresh == [] and len(calls) == 2
def dead(url, params=None):
    raise _401("HTTP Error 401: Invalid Crumb")
assert ov.fetch_quote_summary("MU", get=dead, fresh_crumb=lambda: None) == {} and ov.QS_FAIL["MU"] == "HTTP 401"
assert ov.company_row({"ticker": "MU", "name": "Micron Technology, Inc."}, None, None, None, MU, "2026-12-17")["lines"][1] == "приходи: не се изтеглиха (Yahoo: HTTP 401)"
W9 = {"days": [{"date": "2026-12-17", "earnings": [{"ticker": "MU", "when": "след затварянето"}]}, {"date": "2026-12-18", "earnings": [{"ticker": "FDX", "when": "след затварянето"}]}]}
ok9 = lambda t: {"calendarEvents": {"earnings": {"earningsDate": [{"fmt": {"MU": "2026-12-17", "FDX": "2026-12-18"}[t]}], "revenueAverage": {"raw": 6.1e10}, "earningsAverage": {"raw": 38.2}}}}
assert ov.capture_estimates(W9, "2026-12-16", qs_fn=ok9) == 0 and W9["days"][0]["earnings"][0]["estimate_as_of"] == "2026-12-16" and W9["days"][1]["earnings"][0]["revenue_estimate"] == 6.1e10     # и следващите дни
W10 = {"days": [{"date": "2026-12-17", "earnings": [{"ticker": "MU", "when": "след затварянето"}, {"ticker": "ZZ", "when": "след затварянето"}]}]}
assert ov.capture_estimates(W10, "2026-12-17", qs_fn=lambda t: {}, prev_week=W9) == 1                                                      # днес падна → вчерашното, с датата му
a9, z9 = W10["days"][0]["earnings"]
assert (a9["revenue_estimate"], a9["estimate_as_of"]) == (6.1e10, "2026-12-16") and z9["estimate_error"].startswith("Yahoo:") and "revenue_estimate" not in z9
ov.QS_FAIL.clear()
ln = ov.company_row({**z9, "name": "Zeta Corp"}, None, {"earnings": {"earningsChart": {"quarterly": [{"date": "4Q2026", "reportedDate": {"fmt": "2026-12-17"}}]},
                                                                      "financialsChart": {"quarterly": [{"date": "4Q2026", "revenue": {"raw": 5e9}}]}}}, None, MU, "2026-12-17")["lines"][1]
assert ln.startswith("приходи $5.00 млрд (Yahoo; очакване: не се записа преди отчета (Yahoo:"), ln
print("  ✓ 401 → нов crumb → данните; две поредни 401 → „не се изтеглиха (Yahoo: HTTP 401)“; очакването — от предишния бриф, ако днес падне")

print("\n✅ test_overnight: всичко мина")

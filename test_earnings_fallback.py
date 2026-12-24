"""
22.12.2026 (пакет 22.12, А2): резервата за отчетите — Yahoo, когато api.nasdaq.com не отговаря (18, 21, 22.12 — ReadTimeout на всяка заявка).
РЕАЛНО: tests/fixtures/yahoo_qs_earnings_2026-12-22.json — quoteSummary (price, calendarEvents) на 12 тикъра, свалени на 22.12.2026, и денят 22.12 от календара в брифа от 22.12.
СИНТЕТИЧНО (означено на място): провалът на Nasdaq (подаден като изключение — на живо е същото) и пропадналата резерва.
Пускане: python test_earnings_fallback.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib, tempfile, datetime as dt
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import requests
import config
TMP = pathlib.Path(tempfile.mkdtemp())
config.DATA_DIR = TMP                                                          # кешът — във временна папка, никога в data/
from src import earnings_fallback as ef, econ_calendar as ec, main_page, overnight, preopen
FX = json.loads((ROOT / "tests" / "fixtures" / "yahoo_qs_earnings_2026-12-22.json").read_text(encoding="utf-8"))
QS = FX["qs"]
qs_fn = lambda t: QS[t] if t in QS else (_ for _ in ()).throw(KeyError(t))
TIMEOUT = lambda d: (_ for _ in ()).throw(requests.exceptions.ReadTimeout("Read timed out. (read timeout=20)"))

print("── 1. РЕАЛНО: записът от quoteSummary — дата, час, прогнозна дата, разговор, капитализация, EPS ──")
mu = ef.entry(QS["MU"], "2026-12-22")
assert (mu["next"], mu["next_when"], mu["estimate"], mu["last_call"], mu["last_when"]) == ("2027-03-24", "след затварянето", True, "2026-12-17", "след затварянето"), mu
assert round(mu["cap"] / 1e9) == 866 and mu["name"] == "Micron Technology, Inc."
jpm = ef.entry(QS["JPM"], "2026-12-22")
assert (jpm["next"], jpm["next_when"], jpm["estimate"]) == ("2027-01-14", "преди отварянето", False) and jpm["eps_avg"] == 5.81466
assert ef.entry({}, "2026-12-22") is None
print("  ✓ MU: следващ 24.03.2027 (прогнозна), разговор 17.12 след затварянето, $866 млрд; JPM: 14.01.2027 преди отварянето, потвърдена")

print("── 2. Кандидатите и прагът: тегло > 2%, нашите, ≥ $100 млрд по Yahoo; BNY ($94 млрд) — само ако е наш ──")
cache = ef.load()
st = ef.refresh(cache, ef.candidates({"AAPL": "тегло 6.6% в S&P 500"}, {"BNY": "наблюдаван"}, ["JPM", "BLK", "BNY", "PAYX"], {"TSM": "2026-10-15"}), "2026-12-22", qs_fn)
assert st["fetched"] == 6 and not st["failed"], st
r14 = ef.rows_for("2027-01-14", cache, {"AAPL": "тегло 6.6% в S&P 500"}, {})
assert [r["ticker"] for r in r14] == ["BLK", "JPM", "TSM"], r14
blk = r14[0]
assert blk["estimate"] is True and blk["why"] == "капитализация $173 млрд (Yahoo, 22.12)" and blk["source"] == "Yahoo" and blk["eps_forecast"] == "$15.28", blk
assert ef.rows_for("2027-01-15", cache, {}, {}) == [] and [r["ticker"] for r in ef.rows_for("2027-01-15", cache, {}, {"BNY": "наблюдаван"})] == ["BNY"]
assert ef.rows_for("2026-12-22", cache, {}, {}) == []                         # PAYX — $40 млрд, не е наш
print("  ✓ 14.01.2027: BLK (прогнозна), JPM, TSM; 15.01: BNY — само като наблюдаван")

print("── 3. Кога се тегли наново ──")
assert ef.needs_refresh(None, "2026-12-22") and not ef.needs_refresh(mu, "2026-12-22")
assert not ef.needs_refresh(mu, "2026-12-23")                                  # следващият — след 3 месеца; теглен вчера
assert ef.needs_refresh(mu, "2026-12-29")                                      # 7 дни
assert ef.needs_refresh(jpm, "2027-01-05") and ef.needs_refresh(dict(jpm, fetched="2027-01-13"), "2027-01-15")   # до 10 дни напред; мина
print("  ✓ днес — не; седмица — да; дата до 10 дни или минала — всеки ден")

print("── 4. Календарът: Nasdaq не отговаря → отчетите по Yahoo (РЕАЛНИ отговори; провалът на Nasdaq — подаден) ──")
config.DATA_DIR = pathlib.Path(tempfile.mkdtemp())
fb = ef.Fallback("2027-01-11", {}, {"BNY": "наблюдаван"}, heavy=["JPM", "BLK", "BNY", "PAYX", "TSM"], qs_fn=qs_fn)
w = ec.build_week(dt.date(2027, 1, 11), {}, {"BNY": "наблюдаван"}, econ_fn=TIMEOUT, earnings_fn=TIMEOUT,
                  ff_fn=lambda: (_ for _ in ()).throw(requests.exceptions.ConnectionError("без ForexFactory")), earnings_fallback=fb.day)
by = {d["date"]: d for d in w["days"]}
d14, d15, d11 = by["2027-01-14"], by["2027-01-15"], by["2027-01-11"]
assert d14["earnings_source"] == "Yahoo" and "earnings_error" not in d14 and [e["ticker"] for e in d14["earnings"]] == ["BLK", "JPM", "TSM"]
L14 = ec.day_lines(d14)
assert "отчет: BLK · BlackRock, Inc. — преди отварянето (EPS очаквана $15.28, Yahoo) · прогнозна дата (Yahoo) · капитализация $173 млрд (Yahoo, 11.01)" in L14, L14         # датата — на тегленето (тук пускането на 11.01)
assert "източник: Nasdaq не се изтегли (ReadTimeout) — отчетите са по Yahoo (датата, часът, очакваната EPS и капитализацията)" in L14, L14
assert "източник: Nasdaq не се изтегли (ReadTimeout) — отчетите са по Yahoo (датата, часът, очакваната EPS и капитализацията) — от следените няма отчет в този ден" in ec.day_lines(d11)
assert [e["ticker"] for e in d15["earnings"]] == ["BNY"] and d15["earnings"][0]["why"] == "наблюдаван"
assert not any(e.startswith("отчети") for e in w["errors"]) and w["earnings_fallback_days"][0] == "2027-01-11", w["errors"]
mp = main_page.calendar({"date": "2027-01-11", "week_calendar": w})
m14 = [x for x in mp["days"] if x["date"] == "2027-01-14"][0]
assert "отчет BLK · BlackRock, Inc. — преди отварянето (очаквана EPS $15.28) · прогнозна дата" in m14["lines"] and m14["missing"] in (None, "данните не се изтеглиха"), m14
assert all(x["missing"] != "не се изтегли" and x["missing"] != "отчетите не се изтеглиха" for x in mp["days"]), [x["missing"] for x in mp["days"]]
assert json.loads((config.DATA_DIR / config.EARNINGS_CACHE_NAME).read_text(encoding="utf-8"))["tickers"]["JPM"]["next"] == "2027-01-14"
fb.after_week(w)
assert w["earnings_fallback"]["fetched"] == 5
# Nasdaq отговорил (РЕАЛЕН ред от брифа на 10.12 — COST, $481 млрд) → COST остава известен голям
nasdaq_week = {"days": [{"date": "2026-12-10", "earnings": [{"date": "2026-12-10", "ticker": "COST", "name": "Costco Wholesale Corporation", "when": "след затварянето",
                                                         "eps_forecast": "$4.90", "market_cap": 481176420000.0, "why": "капитализация $481 млрд (Nasdaq, 10.12)"}]}]}
f2 = ef.Fallback("2026-12-10", {}, {}, qs_fn=qs_fn)
f2.after_week(nasdaq_week)
assert ef.load()["known_big"].get("COST") == "2026-12-10" and "earnings_fallback" not in nasdaq_week
for l in L14[:3]:
    print("   ", l)

print("── 5. И резервата падне → както досега: „отчетите не се изтеглиха“ (СИНТЕТИЧНО) ──")
config.DATA_DIR = pathlib.Path(tempfile.mkdtemp())
bad = ef.Fallback("2027-01-11", {}, {}, heavy=["JPM"], qs_fn=lambda t: (_ for _ in ()).throw(requests.exceptions.ConnectionError("Yahoo")))
w2 = ec.build_week(dt.date(2027, 1, 11), {}, {}, econ_fn=TIMEOUT, earnings_fn=TIMEOUT, ff_fn=lambda: [], earnings_fallback=bad.day)
d = [x for x in w2["days"] if x["date"] == "2027-01-14"][0]
assert d["earnings_error"] == "ReadTimeout" and "⚠ отчетите не се изтеглиха (ReadTimeout)" in ec.day_lines(d)
assert any(e.startswith("отчети 14.01: ReadTimeout (резервата Yahoo: Yahoo: нито един тикър не се изтегли (ConnectionError — 1 от 1))") for e in w2["errors"]), w2["errors"]   # 23.12 (Б): с причината
print("  ✓", [e for e in w2["errors"] if e.startswith("отчети 14.01")][0])

print("── 6. 23.12 (Б): истинската причина, не „празен отговор“ за всичко (РЕАЛНО: отговорът на Yahoo без crumb — HTTP 401) ──")
from src import overnight
Q401 = json.loads((ROOT / "tests" / "fixtures" / "yahoo_qs_401_2026-12-23.json").read_text(encoding="utf-8"))
class _R:
    status_code = Q401["status"]
    def json(self): return Q401["body"]
def get401(url, params=None):
    e = requests.exceptions.HTTPError(f"{Q401['status']} Client Error: Unauthorized for url: {url}")
    e.response = _R()
    raise e
assert overnight.fetch_quote_summary("AAPL", "price,calendarEvents", get=get401, fresh_crumb=lambda: None) == {}
assert overnight.QS_FAIL["AAPL"] == "HTTP 401 (Unauthorized: Invalid Crumb)", overnight.QS_FAIL["AAPL"]   # fixes-2812 (т. 9): и текстът от тялото (до 24.12 — само „HTTP 401“)
assert overnight.fetch_quote_summary("AAPL", "price", get=lambda u, params=None: Q401["body"], fresh_crumb=lambda: None) == {}
assert overnight.QS_FAIL["AAPL"] == "празен отговор (Unauthorized: Invalid Crumb)", overnight.QS_FAIL["AAPL"]       # същото тяло при 200 — грешката от отговора
config.DATA_DIR = pathlib.Path(tempfile.mkdtemp())
c0 = ef.load()
st = ef.refresh(c0, ["AAPL", "MSFT", "NVDA"], "2026-12-23", qs_fn=lambda t: {}, why_fn=lambda t: "HTTP 401")
assert st["failed"] == {"AAPL": "HTTP 401", "MSFT": "HTTP 401", "NVDA": "HTTP 401"} and st["reasons"] == {"HTTP 401": 3}, st      # до 23.12: „празен отговор“ ×3
assert ef.error_text(st) == "нито един тикър не се изтегли (HTTP 401 — 3 от 3)"
st2 = ef.refresh(ef.load(), ["AAPL"], "2026-12-23", qs_fn=lambda t: {"price": {}}, why_fn=lambda t: None)
assert st2["failed"] == {"AAPL": "без дата и без капитализация в отговора"}, st2
print("  ✓", ef.error_text(st))

print("OK")

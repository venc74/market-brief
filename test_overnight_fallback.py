"""
22.12.2026 (пакет 22.12, А3): „Нощта“ — отчетите на сесията, когато календарът на предишния бриф не се изтегли (22.12: одитът казваше „няма“, главната мълчеше).
РЕАЛНО: tests/fixtures/yahoo_qs_earnings_2026-12-22.json — quoteSummary (price, calendarEvents) на 12 тикъра, свалени на 22.12.2026, и денят 22.12 от календара в брифа от 22.12.
СИНТЕТИЧНО (означено на място): провалът на Nasdaq (подаден като изключение — на живо е същото), „предишният бриф“ за „Нощта“ на 18.12 (денят 17.12 без отчетите)
и пропадналата резерва.
Пускане: python test_overnight_fallback.py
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

print("── 6. „Нощта“ (А3) ──")
saved = (overnight.fetch_quote_summary, ec.fetch_earnings, preopen.fetch_market, preopen.fetch_quotes)
overnight.fetch_quote_summary = lambda t, modules="earnings,calendarEvents", **k: QS.get(t) or {}
ec.fetch_earnings = TIMEOUT
preopen.fetch_market = lambda syms: {}
preopen.fetch_quotes = lambda syms: {}
try:
    now = dt.datetime(2026, 12, 23, 6, 30, tzinfo=dt.timezone.utc)
    prev = {"date": "2026-12-22", "week_calendar": {"cap_min_bn": 100, "days": [FX["week_day_2026-12-22"]]}}      # РЕАЛНО: денят 22.12 — отчетите ReadTimeout
    # (а) РЕАЛНО 23.12 сутрин: календарът на 22.12 не се изтегли; Yahoo — никой от следените не е отчел на 22.12 (PAYX — $40 млрд) → проверено, „няма (Yahoo …)“
    config.DATA_DIR = pathlib.Path(tempfile.mkdtemp())
    fb = ef.Fallback("2026-12-23", {"AAPL": "тегло 6.6% в S&P 500"}, {}, heavy=list(QS), qs_fn=qs_fn)
    o = overnight.run_for_brief("2026-12-23", prev, ours={}, pool=None, now_utc=now, fallback=fb)
    assert o["companies"] == [] and "companies_unchecked" not in o
    assert any(n.startswith("отчети след затварянето на 22.12 от следените компании няма (Yahoo — календарът на предишния бриф не се изтегли)") for n in o["notes"]), o["notes"]
    assert "отчетите снощи: не се изтеглиха" not in main_page.overnight({"date": "2026-12-23", "overnight": o})["warn"]
    # (б) същото, PAYX — наш (СИНТЕТИЧНО: етикетът) → ред в „Нощта“ от Yahoo
    o = overnight.run_for_brief("2026-12-23", prev, ours={"PAYX": "наблюдаван"}, pool=None, now_utc=now, fallback=ef.Fallback("2026-12-23", {}, {}, heavy=list(QS), qs_fn=qs_fn))
    assert [c["ticker"] for c in o["companies"]] == [], o["companies"]          # PAYX отчете ПРЕДИ отварянето на 22.12 — не е „нощен“
    # (в) СИНТЕТИЧНО: „Нощта“ на 18.12, денят 17.12 в предишния бриф без отчетите → MU (разговорът 17.12 след затварянето, по Yahoo)
    prev17 = {"date": "2026-12-17", "week_calendar": {"cap_min_bn": 100, "days": [dict(FX["week_day_2026-12-22"], date="2026-12-17", weekday="четвъртък")]}}
    o = overnight.run_for_brief("2026-12-18", prev17, ours={}, pool=None, now_utc=dt.datetime(2026, 12, 18, 6, 30, tzinfo=dt.timezone.utc),
                                fallback=ef.Fallback("2026-12-18", {}, {}, heavy=list(QS), qs_fn=qs_fn))
    assert [c["ticker"] for c in o["companies"]] == ["MU"] and "companies_unchecked" not in o, (o["companies"], o["notes"])
    assert "компаниите — Yahoo — календарът на предишния бриф не се изтегли" in o["source"], o["source"]
    # (г) СИНТЕТИЧНО: и Yahoo не отговаря → „отчетите снощи: не се изтеглиха“ на двете страници; „няма“ — никъде
    config.DATA_DIR = pathlib.Path(tempfile.mkdtemp())                         # без кеша от (а) — иначе днешните записи вършат работа (както на живо)
    o = overnight.run_for_brief("2026-12-23", prev, ours={}, pool=None, now_utc=now,
                                fallback=ef.Fallback("2026-12-23", {}, {}, heavy=["JPM"], qs_fn=lambda t: (_ for _ in ()).throw(requests.exceptions.ConnectionError("Yahoo"))))
    assert o["companies_unchecked"].startswith("календарът на предишния бриф: Nasdaq — ReadTimeout; Yahoo: нито един тикър не се изтегли"), o.get("companies_unchecked")
    assert "отчетите снощи: не се изтеглиха (календарът на предишния бриф: Nasdaq — ReadTimeout; Yahoo: нито един тикър не се изтегли (ConnectionError — 1 от 1))" in o["notes"], o["notes"]
    assert not any("от следените компании няма" in n for n in o["notes"])
    assert main_page.overnight({"date": "2026-12-23", "overnight": o})["warn"][0] == "отчетите снощи: не се изтеглиха"
    # (д) без резерва (стъпката на календара пропадна) — пак „не се изтеглиха“
    o = overnight.run_for_brief("2026-12-23", prev, ours={}, pool=None, now_utc=now, fallback=None)
    assert o["companies_unchecked"] == "календарът на предишния бриф: Nasdaq — ReadTimeout"
    # (е) проверен ден (календарът се изтегли, нищо) — „няма“, както досега
    ok = {"date": "2026-12-22", "week_calendar": {"cap_min_bn": 100, "days": [{"date": "2026-12-22", "earnings": [], "fed": [], "econ": []}]}}
    o = overnight.run_for_brief("2026-12-23", ok, ours={}, pool=None, now_utc=now, fallback=None)
    assert "companies_unchecked" not in o and any(n.startswith("отчети след затварянето на 22.12 от следените компании няма (календарът на предишния бриф)") for n in o["notes"])
    print("  ✓ проверено и празно → „няма (Yahoo …)“; MU от Yahoo; без източник → „отчетите снощи: не се изтеглиха“ и на главната")
finally:
    overnight.fetch_quote_summary, ec.fetch_earnings, preopen.fetch_market, preopen.fetch_quotes = saved
print("OK")

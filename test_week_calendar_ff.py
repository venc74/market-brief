"""
04.12.2026 (пакет 30.11–04.12, А9): календарът на седмицата — защо CRWD липсва и какво стана с „Nasdaq не върна данните за деня“ на 01.12 и 03.12.
  • CRWD: Nasdaq го показваше за 01.12 („EPS $0“) в брифа от 24.11 и го махна на 25.11; отчетът беше на 23.11 (Yahoo — EPS 0.34 при 0.31, заедно със сделката за Zscaler).
    Правилото от 27.11 пренасяше само от предишния бриф — на 30.11 (първото пускане) предишният (27.11) вече го нямаше. Сега: от последните config.WEEK_CAL_CARRY_BRIEFS брифа и
    сверено с Yahoo — минал отчет → ред „Махнат от Nasdaq: … по Yahoo отчетът вече е бил на 23.11“, не предстоящ отчет.
  • Данните: на 01.12 и 03.12 Nasdaq върна редове за деня, но без основните (ISM Manufacturing / JOLTS; Claims / ISM Non-Manufacturing, NFP), които предишният бриф имаше;
    страницата казваше „не върна данните“. Суровият отговор не е записан в брифа — кой ден е бил, не се чете; на 04.12 следобед същите заявки връщат правилните дни.
    Сега: броят на редовете (econ_n), точният текст и резервата — седмичният календар на ForexFactory (изрична дата; прогноза и предишно, без факта).

РЕАЛНО: tests/fixtures/nasdaq_econ_q2026-12-02/04/05.json.gz (api.nasdaq.com, изтеглено 04.12.2026 ~19:50 UTC — събитията на 01, 03 и 04.12),
tests/fixtures/nasdaq_earnings_2026-12-01.json.gz (отчетите на 01.12, 04.12.2026 — MRVL е, CRWD няма), tests/fixtures/ff_calendar_week_2026-11-30.json.gz
(nfs.faireconomy.media/ff_calendar_thisweek.json, 04.12.2026), tests/fixtures/yahoo_earnings_dates_2026-12-04.json (CRWD, MRVL),
tests/fixtures/week_calendar_2026-11-23_25.json (календарите от брифовете на 23–25.11).
СИНТЕТИЧНО (означено): т. 3 — Nasdaq подава на 01.12 редовете на друг ден (реалните редове на 02.12 / 04.12); т. 5 — „днешният“ календар (25.11, повторен) с по-стар бриф в историята.
Пускане: python run_tests.py test_week_calendar_ff
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, gzip, copy, re, io, contextlib, pathlib, tempfile, datetime as dt, html as _h
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_weekff_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import econ_calendar as ec, render

FXD = ROOT / "tests" / "fixtures"
gz = lambda name: json.loads(gzip.decompress((FXD / name).read_bytes()))
NQ = {q: gz(f"nasdaq_econ_q{q}.json.gz") for q in ("2026-12-02", "2026-12-04", "2026-12-05")}
FF = gz("ff_calendar_week_2026-11-30.json.gz")
YE = json.loads((FXD / "yahoo_earnings_dates_2026-12-04.json").read_text(encoding="utf-8"))["tickers"]
W = json.loads((FXD / "week_calendar_2026-11-23_25.json").read_text(encoding="utf-8"))["weeks"]
q = lambda: contextlib.redirect_stdout(io.StringIO())
day = lambda w, d: next(x for x in w["days"] if x["date"] == d)
D = dt.date

print("── 1. РЕАЛНО: ForexFactory — изрични дати, имената → имената на Nasdaq, само основните ──")
ff = ec.parse_ff(FF)
got = {d: [(r["time_ny"], r["event"], r["consensus"], r["previous"]) for r in rows] for d, rows in sorted(ff.items())}
assert got["2026-12-01"] == [("10:00", "ISM Manufacturing PMI", "55.0", "55.5"), ("10:00", "JOLTS Job Openings", "7.44M", "7.52M")], got["2026-12-01"]
assert got["2026-12-03"] == [("08:30", "Initial Jobless Claims", "192K", "189K"), ("10:00", "ISM Non-Manufacturing PMI", "54.6", "54.5")], got["2026-12-03"]
assert ("08:30", "Nonfarm Payrolls", "92K", "165K") in got["2026-12-04"] and ("10:00", "Michigan Consumer Sentiment", "53.4", "51.0") in got["2026-12-04"]
assert "2026-11-30" not in got and "2026-12-02" not in got                                  # Chicago PMI, ADP — не са основните
assert ec.ff_event_name("Core CPI m/m") == "Core CPI" and ec.key_kind(ec.ff_event_name("Prelim GDP q/q")) == "БВП"
print(f"  ✓ 01.12 ISM / JOLTS, 03.12 Claims / ISM Non-Manufacturing, 04.12 NFP 92K (предишно 165K) …; Chicago PMI, ADP — не")

print("── 2. РЕАЛНО: Nasdaq с правилните дни (04.12 следобед) — ForexFactory само сверява ──")
REAL = {D(2026, 12, 1): ec.parse_econ(NQ["2026-12-02"], D(2026, 12, 1)), D(2026, 12, 3): ec.parse_econ(NQ["2026-12-04"], D(2026, 12, 3)),
        D(2026, 12, 4): ec.parse_econ(NQ["2026-12-05"], D(2026, 12, 4))}
econ_real = lambda d: REAL.get(d, [])
with q():
    w = ec.build_week(D(2026, 12, 1), {}, {}, econ_fn=econ_real, earnings_fn=lambda d: [], ff_fn=lambda: ec.parse_ff(FF))
assert w["ff"] == {"ok": True, "days": 3} and not w["errors"]
d1 = day(w, "2026-12-01")
assert "econ_source" not in d1 and {e["event"] for e in d1["econ"]} >= {"ISM Manufacturing PMI", "JOLTS Job Openings"} and d1["econ_n"] == 14
assert [e["actual"] for e in d1["econ"] if e["event"] == "ISM Manufacturing PMI"] == ["55.4"]                       # фактът — само от Nasdaq
d4 = day(w, "2026-12-04")
assert "econ_source" not in d4 and [(e["actual"], e["consensus"]) for e in d4["econ"] if e["event"] == "Nonfarm Payrolls"] == [("-6K", "92K")]
print("  ✓ 01.12 ISM 55.4 (консенсус 55.0), 04.12 NFP −6K (консенсус 92K) — от Nasdaq; ForexFactory не подменя")

print("── 3. СИНТЕТИЧНО: Nasdaq подава на 01.12 редове от друг ден, на 03.12 — тези на 04.12 → ForexFactory ──")
# 01.12 — реални редове на Nasdaq от друг ден, без основните (Challenger, Continuing Claims, Factory Orders от отговора за 03.12); 03.12 — целият реален отговор за 04.12 (NFP)
OTHER = {"data": {"rows": [r for r in NQ["2026-12-04"]["data"]["rows"] if r.get("eventName") in ("Challenger Job Cuts", "Continuing Jobless Claims", "Factory Orders")]}}
WRONG = {D(2026, 12, 1): ec.parse_econ(OTHER, D(2026, 12, 1)), D(2026, 12, 3): ec.parse_econ(NQ["2026-12-05"], D(2026, 12, 3))}
with q():
    w3 = ec.build_week(D(2026, 12, 1), {}, {}, econ_fn=lambda d: WRONG.get(d, []), earnings_fn=lambda d: [], ff_fn=lambda: ec.parse_ff(FF))
a, c = day(w3, "2026-12-01"), day(w3, "2026-12-03")
assert a["econ_source"] == "ForexFactory" and a["econ_n"] == 4 and [e["event"] for e in a["econ"]] == ["ISM Manufacturing PMI", "JOLTS Job Openings"]
assert a["econ_note"] == "Nasdaq върна 4 реда за деня, но без основните — основните данни са по ForexFactory (прогноза и предишно, без факта)", a["econ_note"]
assert c["econ_source"] == "ForexFactory" and [e["event"] for e in c["econ"]] == ["Initial Jobless Claims", "ISM Non-Manufacturing PMI"]
assert c["econ_note"].startswith("Nasdaq даде за деня Average Hourly Earnings, Michigan 1-Year Inflation Expectations, Michigan Consumer Sentiment, Nonfarm Payrolls, Unemployment Rate, "
                                 "а ForexFactory — ISM Non-Manufacturing PMI, Initial Jobless Claims"), c["econ_note"]
L = ec.day_lines(a)
assert L[0].startswith("източник: Nasdaq върна 4 реда") and L[1] == "ISM Manufacturing PMI — 10:00 Ню Йорк: консенсус 55.0 (предишно 55.5) (ForexFactory)", L
print(f"  ✓ 01.12: «{L[1]}»; 03.12 — конфликт (NFP на 03.12) → Claims / ISM по ForexFactory")

print("── 4. ForexFactory не се изтегли → както досега, с точния текст при пренасянето ──")
def boom():
    raise ConnectionError("x")
with q():
    w4 = ec.build_week(D(2026, 12, 1), {}, {}, econ_fn=lambda d: WRONG.get(d, []), earnings_fn=lambda d: [], ff_fn=boom)
assert w4["ff"] == {"ok": False, "error": "ConnectionError"} and not day(w4, "2026-12-01")["econ"]
prev = {"days": [{"date": "2026-12-01", "econ": [{"event": "ISM Manufacturing PMI", "time_ny": "10:00", "consensus": "55.2", "previous": "55.5", "kind": "ISM"},
                                                  {"event": "JOLTS Job Openings", "time_ny": "10:00", "consensus": "7.490M", "previous": "7.523M", "kind": "JOLTS"}]}]}   # РЕАЛНО: брифът от 30.11
with q():
    ec.carry_forward(w4, prev, "2026-11-30", D(2026, 12, 1))
assert day(w4, "2026-12-01")["stale_note"] == "Nasdaq днес върна 4 реда за деня, но без основните (ISM Manufacturing PMI, JOLTS Job Openings) — последните известни от 30.11"
print(f"  ✓ «{day(w4, '2026-12-01')['stale_note']}» (до 04.12: „Nasdaq днес не върна данните за деня …“)")

print("── 5. CRWD: от по-старите брифове и сверено с Yahoo (РЕАЛНИ календари 24–25.11 и датите на Yahoo) ──")
E1 = [r["ticker"] for r in ec.parse_earnings(gz("nasdaq_earnings_2026-12-01.json.gz"), D(2026, 12, 1))]          # РЕАЛНО: Nasdaq за 01.12, изтеглено 04.12
assert "MRVL" in E1 and "CRWD" not in E1
assert ec.earnings_from_rows(YE["CRWD"], D(2026, 11, 30)) == {"last": "2026-11-23", "next": "2027-03-02"}
assert ec.earnings_from_rows(YE["MRVL"], D(2026, 11, 30)) == {"last": "2026-08-27", "next": "2026-12-01"}
ver = lambda t: ec.earnings_from_rows(YE.get(t), D(2026, 11, 25))
today_w = copy.deepcopy(W["2026-11-25"])                                                    # СИНТЕТИЧНО: „днешният“ календар — този от 25.11, предишният — пак 25.11
with q():
    ec.carry_forward(today_w, W["2026-11-25"], "2026-11-25", D(2026, 11, 25), history=[("2026-11-24", W["2026-11-24"])])
crwd = next(e for e in day(today_w, "2026-12-01")["earnings"] if e["ticker"] == "CRWD")
assert crwd["date_note"] == "от 24.11 — днес Nasdaq не го показва" and crwd["carried_from"] == "2026-11-24"    # до 04.12: предишният бриф го нямаше → изчезваше
v_w = copy.deepcopy(W["2026-11-25"])
with q():
    ec.carry_forward(v_w, W["2026-11-25"], "2026-11-25", D(2026, 11, 25), history=[("2026-11-24", W["2026-11-24"])], verify_fn=ver)
assert "CRWD" not in [e["ticker"] for e in day(v_w, "2026-12-01")["earnings"]]
assert v_w["carried_dropped"] == [{"ticker": "CRWD", "name": "CrowdStrike Holdings, Inc.", "nasdaq_date": "2026-12-01", "from": "2026-11-24", "reported": "2026-11-23"}]
assert ec.dropped_lines(v_w) == ["CRWD · CrowdStrike Holdings, Inc. — Nasdaq го показваше за 01.12 (до 24.11); по Yahoo отчетът вече е бил на 23.11"]
m_w = copy.deepcopy(W["2026-11-25"])                                                       # СИНТЕТИЧНО: MRVL изчезва от днешния — Yahoo потвърждава 01.12
for x in m_w["days"]:
    x["earnings"] = [e for e in x.get("earnings") or [] if e["ticker"] != "MRVL"]
with q():
    ec.carry_forward(m_w, W["2026-11-25"], "2026-11-25", D(2026, 11, 25), verify_fn=ver)
mr = next(e for e in day(m_w, "2026-12-01")["earnings"] if e["ticker"] == "MRVL")
assert mr["date_note"] == "от 25.11 — днес Nasdaq не го показва; Yahoo — също 01.12", mr
with q():
    ec.carry_forward(copy.deepcopy(m_w), W["2026-11-25"], "2026-11-25", D(2026, 11, 25), verify_fn=lambda t: (_ for _ in ()).throw(TimeoutError()))
print("  ✓ CRWD — от брифа на 24.11; с Yahoo → „Махнат от Nasdaq: … отчетът вече е бил на 23.11“; MRVL — „Yahoo — също 01.12“")

print("── 6. страницата и имейлът (СИНТЕТИЧНО: рамката от 19.10) ──")
B = json.loads((FXD / "brief_2026-10-19.json").read_text(encoding="utf-8"))
b = copy.deepcopy(B); b["date"] = "2026-12-01"; b["week_calendar"] = {**w3, "carried_dropped": v_w["carried_dropped"]}
with q():
    page = render.render_dashboard(b, publish=False)
t = re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", page)))
assert "Махнат от Nasdaq: CRWD · CrowdStrike Holdings, Inc. — Nasdaq го показваше за 01.12 (до 24.11); по Yahoo отчетът вече е бил на 23.11" in t
assert "ISM Manufacturing PMI — 10:00 Ню Йорк: консенсус 55.0 (предишно 55.5) (ForexFactory)" in t
main = _h.unescape(re.sub(r"<[^>]+>", " ", (config.DOCS_DIR / "index.html").read_text(encoding="utf-8")))          # 20.12.2026: главната и имейлът — без източниците
assert "ISM Manufacturing PMI" in main and "Махнат от Nasdaq" not in main and "ForexFactory" not in main
print("  ✓ „Махнат от Nasdaq: CRWD …“ и редовете „(ForexFactory)“ — на одитната страница; на главната — само данните")
print("── 7. 19.12.2026 (пакет 19.12, Б5): неизтегленият ден не е „нищо от следените“ ──")
# РЕАЛНО: брифът от 18.12 — ReadTimeout за данните 18, 21–24.12 и отчетите 18–24.12; страницата показа 21.12 и 23.12 като „нищо от следените“, а „данни 18.12“ липсваше
# в списъка (замени го ForexFactory). Редът от ForexFactory за 18.12 — от същия бриф.
class ReadTimeout(Exception): pass
def _boom(d): raise ReadTimeout("read timed out")
_ff18 = {"2026-12-18": [{"date": "2026-12-18", "time_ny": "10:00", "event": "Michigan Consumer Sentiment", "actual": "", "consensus": "55.8", "previous": "55.7", "source": "ForexFactory"}]}
import datetime as _dt, io as _io, contextlib as _cl
with _cl.redirect_stdout(_io.StringIO()):
    w7 = ec.build_week(_dt.date(2026, 12, 18), {}, {}, econ_fn=_boom, earnings_fn=_boom, ff_fn=lambda: _ff18)
assert w7["errors"][0] == "данни 18.12: ReadTimeout (основните — по ForexFactory)" and len(w7["errors"]) == 10 and not w7["ok"]
L7 = {d["date"]: ec.day_lines(d) for d in w7["days"]}
assert L7["2026-12-21"] == ["⚠ данните не се изтеглиха (ReadTimeout)", "⚠ отчетите не се изтеглиха (ReadTimeout)"] == L7["2026-12-23"], L7
assert "⚠ данните не се изтеглиха (ReadTimeout)" not in L7["2026-12-18"] and any(l.startswith("Michigan Consumer Sentiment") for l in L7["2026-12-18"])
with _cl.redirect_stdout(_io.StringIO()):
    ok7 = ec.build_week(_dt.date(2026, 12, 18), {}, {}, econ_fn=lambda d: [{"event": "Baker Hughes Oil Rig Count", "time_ny": "13:00"}], earnings_fn=lambda d: [], ff_fn=lambda: {})
assert ec.day_lines(ok7["days"][1]) == [] and ok7["ok"]                        # изтеглен ден без наши събития — „нищо от следените“, както досега
print("  ✓ 21.12 и 23.12 — „не се изтеглиха (ReadTimeout)“; „данни 18.12“ е в списъка")

print("\n✅ test_week_calendar_ff: всичко мина")

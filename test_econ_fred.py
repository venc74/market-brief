"""
17.12.2026 (пакет 17.12, Б8): числата в 15:05 при празен календар — трети източник FRED; едно събитие — един ред; „предишно“ с мярката (м/м).
РЕАЛНО: tests/fixtures/econ_fred_2026-12-16_17.json — календарът за 16.12 (Nasdaq: Retail Sales ×2, Industrial Production ×2) и 17.12 (ForexFactory, без факта)
и fredgraph.csv на FRED (ICSA, HOUST, PERMIT, RSAFS, INDPRO, Philly Fed; свалени на 17.12).
СИНТЕТИЧНО (означено): т. 3 — FRED без новото наблюдение (махнат последният ред).
Пускане: python test_econ_fred.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib, datetime as dt
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
from src import econ_actuals as ea
FX = json.loads((ROOT / "tests" / "fixtures" / "econ_fred_2026-12-16_17.json").read_text(encoding="utf-8"))
get = lambda url: FX["fred_csv"][url.split("id=")[1].split("&")[0]]
D16, D17 = dt.date(2026, 12, 16), dt.date(2026, 12, 17)

print("── 1. РЕАЛНО 17.12: Philly Fed, Permits, Starts, Claims — от FRED ──")
calls = []
fred_fn = lambda ids, day: (calls.append(list(ids)), ea.fetch_fred(ids, day, get=get))[1]
r = ea.collect(D17, "09:05", FX["cal17"], None, None, fred_fn=fred_fn)
L = [ea.line(x) for x in r["released"]]
assert calls == [["GACDFSA066MSFRBPHI", "PERMIT", "HOUST", "ICSA"]], calls
assert L[0] == "08:30 · Philadelphia Fed Manufacturing Index (декември 2026): 2.3 · консенсус 12.3 · предишно 6.3 — под консенсуса · FRED GACDFSA066MSFRBPHI", L[0]
assert L[1] == "08:30 · Building Permits (ноември 2026): 1.191 млн. годишно (−8.2% м/м) · консенсус 1.31 млн. годишно · предишно 1.30 млн. годишно — под консенсуса · FRED PERMIT", L[1]   # без „1.31M млн.“ (реплеят)
assert L[2].startswith("08:30 · Housing Starts (ноември 2026): 1.191 млн. годишно (−7.1% м/м) · консенсус 1.26 млн. годишно") and "под консенсуса" in L[2]
# 23.12.2026 (пакет 23.12-б, т. 1): ревизираното предишно — РЕАЛНО: Census 17.12 — октомври 1,309K → 1,282K (FRED HOUST); молбите 193K → 195K (FRED ICSA);
# разрешителните 1.30M → 1.297 — в точността на календара същото, без „ревизирано“
assert "· предишно 1.28 млн. годишно, ревизирано от 1.31 —" in L[2], L[2]
assert L[3] == "08:30 · Initial Jobless Claims (седмицата до 12.12): 181K · консенсус 195K · предишно 195K, ревизирано от 193 — под консенсуса · FRED ICSA", L[3]
for l in L:
    print("   ", l)

print("── 2. РЕАЛНО 16.12: Retail Sales и Industrial Production — по един ред, „предишно“ с м/м (и г/г) ──")
r = ea.collect(D16, "09:05", FX["cal16"], None, None, fred_fn=lambda ids, day: ea.fetch_fred(ids, day, get=get))
ev = [x["event"] for x in r["released"]] + [x["event"] for x in r["upcoming"]]
assert ev.count("Retail Sales") == 1 and ev.count("Industrial Production") == 1, ev
rs = [x for x in r["released"] if x["event"] == "Retail Sales"][0]
# 23.12.2026 (пакет 23.12-б, т. 1): РЕАЛНО — Census 16.12: октомври ревизиран от +0.2% на +0.3% (FRED RSAFS: +0.29%)
assert ea.line(rs) == "08:30 · Retail Sales (ноември 2026): +0.0% м/м · консенсус 0.0% м/м · предишно 0.3% м/м, ревизирано от 0.2% (г/г 6.82%) — колкото консенсуса · FRED RSAFS (м/м от нивото)", ea.line(rs)
print("   ", ea.line(rs))

print("── 3. СИНТЕТИЧНО: FRED още без новото наблюдение ──")
fx = copy.deepcopy(FX["fred_csv"]); fx["ICSA"] = "\n".join(fx["ICSA"].strip().splitlines()[:-1])
r = ea.collect(D17, "09:05", FX["cal17"], None, None, fred_fn=lambda ids, day: ea.fetch_fred(ids, day, get=lambda u: fx[u.split("id=")[1].split("&")[0]]))
c = [x for x in r["released"] if x["event"] == "Initial Jobless Claims"][0]
assert c["actual"] is None and c["note"] == "излезе в 14:30, числото още не е налично (FRED ICSA: последното е за седмицата до 05.12)", c      # 22.12.2026 (А4): новият текст
assert ea.collect(D17, "09:05", FX["cal17"], None, None)["released"][0]["actual"] is None      # без fred_fn — както досега
# 17.12.2026 (реплеят): мярката — веднъж; календарът на седмицата — същото (РЕАЛНО: Nasdaq 18.11 — Building Permits консенсус 1.380M, предишно 1.398M)
from src import econ_actuals as _ea, econ_calendar as _ec
assert _ea.with_unit("1.380M", "млн. годишно") == "1.380 млн. годишно" and _ea.with_unit("0.2%", "м/м") == "0.2% м/м" and _ea.with_unit("181K", None) == "181K"
assert _ec.econ_value_text([{"event": "Building Permits", "consensus": "1.380M", "previous": "1.398M"}]) == "консенсус 1.380 млн. годишно (предишно 1.398 млн. годишно)"
assert _ec.econ_value_text([{"event": "Building Permits", "consensus": "1.295M", "previous": "1.398M"}, {"event": "Building Permits", "consensus": "-7.4%", "previous": "-0.4%"}]) \
    == "консенсус 1.295 млн. годишно (предишно 1.398 млн. годишно) · консенсус -7.4% (предишно -0.4%)"          # РЕАЛНО: Nasdaq 23.11 — нивото и процентът
print("  ✓ „консенсус 1.380 млн. годишно (предишно 1.398 млн. годишно)“; процентът — без мярката за ниво")
print("── 19.12.2026 (пакет 19.12, Б6): Building Permits — ниво и % м/м ──")
# РЕАЛНО: двата реда на Nasdaq за 18.11 (data/2026-11-18.json — нивото с консенсус, процентът без); СИНТЕТИЧНИ са само фактите в тях (1.297M / -7.2%)
two = [{"event": "Building Permits", "time_ny": "08:30", "actual": "-7.2%", "consensus": "", "previous": "-0.4%"},
       {"event": "Building Permits", "time_ny": "08:30", "actual": "1.297M", "consensus": "1.380M", "previous": "1.398M"}]
for rows in (two, two[::-1]):
    o = ea.build(__import__("datetime").date(2026, 11, 18), "09:05", rows)["released"]
    assert len(o) == 1 and ea.line(o[0]) == ("08:30 · Building Permits: 1.297 млн. годишно (−7.2% м/м) · консенсус 1.380 млн. годишно · предишно 1.398 млн. годишно — под консенсуса · Nasdaq"), ea.line(o[0])
one = [{"event": "Building Permits", "time_ny": "08:30", "actual": "1.191M", "consensus": "1.31M", "previous": "1.30M"}]        # нивото — от календара, процентът — от FRED (РЕАЛЕН)
o = ea.collect(D17, "09:05", one, None, None, fred_fn=lambda ids, day: ea.fetch_fred(ids, day, get=get))["released"][0]
assert (o["actual"], o["mom"], o["source"]) == ("1.191M", "−8.2% м/м", "Nasdaq")
assert "mom" not in ea.collect(D17, "09:05", one, None, None)["released"][0]                                                   # без FRED — само нивото
print("  ✓ 1.191 млн. годишно (−8.2% м/м)")
print("ВСИЧКО МИНА")

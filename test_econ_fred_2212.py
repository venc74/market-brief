"""
22.12.2026 (пакет 22.12, А4): числата в 15:05 за данните от 23.12 — БВП, ценовият индекс на БВП, базовият PCE, поръчките на дълготрайни стоки (общо и базово), продажбите на нови жилища.
РЕАЛНО: tests/fixtures/econ_fred_bea_2026-12-22.json — календарът за 23.12 от брифа на 22.12 (ForexFactory, без факта) и стойностите на BEA (DBnomics, 22.12) за A191RL1Q225SBEA,
GDPCTPI, PCEPILFE във формата на fredgraph.csv.
СИНТЕТИЧНО (означено на място): датата на обновяване на тримесечната серия, ноемврийските точки (още не са излезли на 22.12) и сериите DGORDER / ADXTNO / HSN1F (FRED не отговаря оттук,
Census иска ключ) — само за мярката, не за числата.
Пускане: python test_econ_fred_2212.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib, datetime as dt
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
from src import econ_actuals as ea
FX = json.loads((ROOT / "tests" / "fixtures" / "econ_fred_bea_2026-12-22.json").read_text(encoding="utf-8"))
D23 = dt.date(2026, 12, 23)


def fred_from(csvs: dict, extra: dict | None = None):
    def fn(ids, day):
        out = ea.fetch_fred([i for i in ids if i in csvs], day, get=lambda url: csvs[url.split("id=")[1].split("&")[0]])
        out.update(extra or {})
        return out
    return fn


print("── 0. Сериите и мярката (config.ECON_FRED_SERIES) ──")
S = config.ECON_FRED_SERIES
assert S["GDP"] == ("A191RL1Q225SBEA", "prev_quarter", "pct") and S["GDP Price Index"] == ("GDPCTPI", "prev_quarter", "saar_q")
assert S["Core PCE Price Index"] == ("PCEPILFE", "prev_month", "mom") and S["Durable Goods Orders"][0] == "DGORDER" and S["Core Durable Goods Orders"][0] == "ADXTNO"
assert S["New Home Sales"] == ("HSN1F", "prev_month", "k_saar") and "Michigan Consumer Sentiment" not in S        # FRED — със закъснение от месец по искане на източника
assert ea._expected_obs("prev_quarter", D23) == "2026-07-01" and ea._expected_obs("prev_quarter", dt.date(2027, 1, 28)) == "2026-10-01"
print("  ✓ шест нови серии; Michigan — не; 23.12 → Q3, 28.01 → Q4")

print("── 1. РЕАЛНО 22.12 като утрото на 23.12: ноември още го няма, Q3 — без потвърдено обновяване → „излезе в 14:30, числото още не е налично“ ──")
calls = []
fn = fred_from(FX["fred_csv"])
r = ea.collect(D23, "09:05", FX["cal23"], None, None, fred_fn=lambda ids, day: (calls.append(list(ids)), fn(ids, day))[1])
assert calls == [["PCEPILFE", "A191RL1Q225SBEA", "GDPCTPI", "ADXTNO", "DGORDER"]], calls        # New Home Sales е в 10:00 — още предстои
by = {x["event"]: x for x in r["released"]}
assert by["Core PCE Price Index"]["actual"] is None and by["Core PCE Price Index"]["note"] == "излезе в 14:30, числото още не е налично (FRED PCEPILFE: последното е за октомври 2026)", by["Core PCE Price Index"]
assert by["GDP"]["actual"] is None and by["GDP"]["note"] == ("излезе в 14:30, числото още не е налично (FRED A191RL1Q225SBEA: не се потвърди, че е обновена днес — Q3 2026 още е "
                                                             "предишното издание)"), by["GDP"]["note"]     # 4.3% е второто издание — не се показва като днешното
assert by["Durable Goods Orders"]["note"] == "FRED DGORDER: не се изтегли"
assert [x["event"] for x in r["upcoming"]] == ["New Home Sales"]
for x in r["released"]:
    print("   ", ea.line(x))

print("── 2. СИНТЕТИЧНО: серията на БВП обновена на 23.12 (стойностите — реалните от 22.12) ──")
r = ea.collect(D23, "09:05", FX["cal23"], None, None, fred_fn=fred_from(FX["fred_csv"], {"A191RL1Q225SBEA@updated": "2026-12-23", "GDPCTPI@updated": "2026-12-23"}))
by = {x["event"]: x for x in r["released"]}
assert ea.line(by["GDP"]) == "08:30 · GDP (Q3 2026): 4.3% · консенсус 4.3% · предишно 4.3% — колкото консенсуса · FRED A191RL1Q225SBEA (к/к, годишен темп)", ea.line(by["GDP"])
assert ea.line(by["GDP Price Index"]) == ("08:30 · GDP Price Index (Q3 2026): 1.9% · консенсус 1.9% · предишно 1.9% — колкото консенсуса · FRED GDPCTPI (к/к, годишен темп от индекса)"), ea.line(by["GDP Price Index"])
old = ea.collect(D23, "09:05", FX["cal23"], None, None, fred_fn=fred_from(FX["fred_csv"], {"A191RL1Q225SBEA@updated": "2026-11-25"}))
g = [x for x in old["released"] if x["event"] == "GDP"][0]
assert g["actual"] is None and "последно обновена на 25.11 — Q3 2026 още е предишното издание" in g["note"], g["note"]
print("   ", ea.line(by["GDP"]))
print("   ", ea.line(by["GDP Price Index"]))

print("── 3. СИНТЕТИЧНО: ноемврийските точки (PCEPILFE +0.2%; DGORDER / ADXTNO / HSN1F — изкуствени нива) — мярката ──")
cs = copy.deepcopy(FX["fred_csv"])
cs["PCEPILFE"] += "2026-11-01,131.575\n"                                                    # +0.20% м/м — изкуствено
cs["DGORDER"] = "observation_date,DGORDER\n2026-09-01,310000\n2026-10-01,310620\n2026-11-01,309000\n"     # −0.52% — изкуствено
cs["ADXTNO"] = "observation_date,ADXTNO\n2026-09-01,199005\n2026-10-01,200000\n2026-11-01,200900\n"     # окт. +0.50% (като „предишно“ 0.5%), ноем. +0.45% — изкуствено
cs["HSN1F"] = "observation_date,HSN1F\n2026-10-01,701\n2026-11-01,662\n"                     # изкуствено
r = ea.collect(D23, "10:05", FX["cal23"], None, None, fred_fn=fred_from(cs))
by = {x["event"]: x for x in r["released"]}
assert ea.line(by["Core PCE Price Index"]) == "08:30 · Core PCE Price Index (ноември 2026): +0.2% м/м · консенсус 0.2% · предишно 0.3% — колкото консенсуса · FRED PCEPILFE (м/м от нивото)", ea.line(by["Core PCE Price Index"])
assert by["Durable Goods Orders"]["actual"] == "−0.5% м/м" and by["Durable Goods Orders"]["vs"] == "колкото консенсуса"
assert by["Core Durable Goods Orders"]["actual"] == "+0.4% м/м" and by["Core Durable Goods Orders"]["vs"] == "колкото консенсуса"
nh = by["New Home Sales"]
assert (nh["actual"], nh["mom"], nh["vs"], nh["period"]) == ("662K", "−5.6% м/м", "над консенсуса", "ноември 2026"), nh
assert ea.line(nh) == ("10:00 · New Home Sales (ноември 2026): 662 хил. годишно (−5.6% м/м) · консенсус 655 хил. годишно · предишно 701 хил. годишно — над консенсуса · FRED HSN1F"), ea.line(nh)
# Е6 (22.12): РЕАЛНО — календарът за 23.12 (ForexFactory: консенсус 655K, предишно 701K) → без „655K млн. годишно“
from src import econ_calendar as _ec, main_page as _mp
nh_cal = [x for x in FX["cal23"] if x["event"] == "New Home Sales"]
assert _ec.econ_value_text(nh_cal) == "консенсус 655 хил. годишно (предишно 701 хил. годишно)", _ec.econ_value_text(nh_cal)
assert _mp._event_text(nh_cal, config.ECON_EVENT_PERIOD["New Home Sales"]) == "консенсус 655 хил. годишно (предишно 701 хил. годишно)"
assert ea.with_unit("1.380M", "млн. годишно") == "1.380 млн. годишно" and ea.with_unit("-7.4%", "млн. годишно") == "-7.4%"
for e in ("Core PCE Price Index", "Durable Goods Orders", "Core Durable Goods Orders", "New Home Sales"):
    print("   ", ea.line(by[e]))

print("── 3б. Механизмът на проверката (prev_check) — за нова непроверена серия; от 23.12 config.ECON_FRED_CHECK_PREV е празно (тук — временно старият списък; СИНТЕТИЧНИ нива, РЕАЛЕН календар) ──")
assert config.ECON_FRED_CHECK_PREV == (), config.ECON_FRED_CHECK_PREV            # 23.12.2026 (пакет 23.12-б, т. 1): трите серии съвпаднаха с Census — проверката е махната
_old_check = config.ECON_FRED_CHECK_PREV
config.ECON_FRED_CHECK_PREV = ("Durable Goods Orders", "Core Durable Goods Orders", "New Home Sales")
bad = copy.deepcopy(cs)
bad["DGORDER"] = "observation_date,DGORDER\n2026-09-01,300000\n2026-10-01,309000\n2026-11-01,309000\n"    # окт. +3.0% ≠ „предишно“ 0.2% — друга мярка
bad["ADXTNO"] = "observation_date,ADXTNO\n2026-10-01,200000\n2026-11-01,200900\n"                         # няма септември — не може да се сравни
bad["HSN1F"] = "observation_date,HSN1F\n2026-10-01,0.701\n2026-11-01,0.662\n"                              # милиони вместо хиляди
r = ea.collect(D23, "10:05", FX["cal23"], None, None, fred_fn=fred_from(bad))
b2 = {x["event"]: x for x in r["released"]}
assert b2["Durable Goods Orders"]["actual"] is None and b2["Durable Goods Orders"]["note"] == (
    "излезе в 14:30, числото още не е налично (FRED DGORDER: предишният месец по FRED +3.0% м/м ≠ „предишно“ в календара 0.2% — мярката не е потвърдена)"), b2["Durable Goods Orders"]["note"]
assert b2["Core Durable Goods Orders"]["actual"] is None and "FRED няма месеца преди предишния — мярката не е потвърдена" in b2["Core Durable Goods Orders"]["note"]
assert b2["New Home Sales"]["actual"] is None and "предишният месец по FRED 1K ≠ „предишно“ в календара 701K" in b2["New Home Sales"]["note"], b2["New Home Sales"]["note"]
nocal = [dict(x, previous="") if x["event"] == "Durable Goods Orders" else x for x in FX["cal23"]]
n = [x for x in ea.collect(D23, "10:05", nocal, None, None, fred_fn=fred_from(cs))["released"] if x["event"] == "Durable Goods Orders"][0]
assert n["actual"] is None and "без „предишно“ в календара — мярката не е потвърдена" in n["note"]
# ревизията на предишния месец в допуска (≤ 1 п.п. / ≤ 8%) — числото се показва
rev = copy.deepcopy(cs); rev["HSN1F"] = "observation_date,HSN1F\n2026-10-01,690\n2026-11-01,662\n"          # 701K → ревизирано 690K (−1.6%)
assert [x for x in ea.collect(D23, "10:05", FX["cal23"], None, None, fred_fn=fred_from(rev))["released"] if x["event"] == "New Home Sales"][0]["actual"] == "662K"
# проверените (GDP, Core PCE и старите) — без тази проверка
assert ea.prev_check("Core PCE Price Index", "mom", [], "") is None and ea.prev_check("Initial Jobless Claims", "k", [], None) is None
config.ECON_FRED_CHECK_PREV = _old_check
assert ea.prev_check("New Home Sales", "k_saar", [], "701K") is None             # без проверката — нищо не спира числото
for e in ("Durable Goods Orders", "Core Durable Goods Orders", "New Home Sales"):
    print("   ", ea.line(by[e]))

print("── 4. Датата на обновяване от API-то (СИНТЕТИЧЕН отговор във формата на документацията на FRED: fred/series → seriess[0].last_updated) ──")
assert ea.parse_updated({"seriess": [{"id": "A191RL1Q225SBEA", "last_updated": "2026-12-23 07:31:05-06"}]}) == "2026-12-23"
assert ea.parse_updated({"seriess": []}) is None and ea.parse_updated(None) is None and ea.parse_updated({"seriess": [{"last_updated": ""}]}) is None
assert ea.fred_updated("X", get=lambda s: (_ for _ in ()).throw(TimeoutError())) is None
print("  ✓ „2026-12-23 07:31:05-06“ → 2026-12-23; празно / провал → None (числото не се показва)")
print("OK")

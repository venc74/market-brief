"""
24.12.2026 (dates-2912, т. 3): число, излязло преди днес по официалния график — в карето в 15:05 „излезе на ДД.ММ, не днес“ (econ_today["earlier"]), не „Данни днес“
и не повод за имейл (preopen.has_news); влиза в „Данни вчера“ на следващия бриф, когато е от предишната сесия; „Данни от последната сесия“ не брои число, излязло
в друг ден (карето от 24.12 записа молбите като излезли на 24.12).

РЕАЛНО: tests/fixtures/dates_2912_briefs.json — календарите на брифовете от 24.12 и 23.12 и карето в 15:05 на 24.12 (бележката е във файла).
        FRED ICSA — стойностите, преписани ръчно от fred.stlouisfed.org/series/ICSA на 24.12.2026 (05.12: 195,000; 12.12: 181,000; 19.12: 181,000 — „Updated Dec 24, 2026
        7:34 AM CST“, т.е. 14:34 Берлин; в 07:30 Берлин на 24.12 последното беше за 12.12). Оттук fred.stlouisfed.org не отговаря на скрипт — затова не е файл.
СИНТЕТИЧНО — само там, където е казано. Без мрежа, без data/. Пускане: python test_econ_early_2912.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib, tempfile, datetime as dt

ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import config  # noqa: E402
_tmp = tempfile.TemporaryDirectory()
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
(config.DATA_DIR / "preopen").mkdir(parents=True); config.DOCS_DIR.mkdir()
from src import econ_actuals as ea, econ_yesterday as ey, release_dates as rd, preopen, main_page  # noqa: E402

FX = ROOT / "tests" / "fixtures"
briefs = json.loads((FX / "dates_2912_briefs.json").read_text(encoding="utf-8"))
FRED_AM = {"ICSA": [("2026-12-05", 195000.0), ("2026-12-12", 181000.0)]}                          # 24.12, 07:30 Берлин
FRED_PM = {"ICSA": [("2026-12-05", 195000.0), ("2026-12-12", 181000.0), ("2026-12-19", 181000.0)]}  # 24.12, след 14:34 Берлин
fred = lambda data: (lambda ids, d: {k: v for k, v in data.items() if k in ids})
day24 = lambda w: next(d for d in w["days"] if d["date"] == "2026-12-24")

print("── карето в 15:05 на 24.12 (РЕАЛЕН сутрешен календар — молбите за 24.12, ForexFactory) ──")
morning = day24(briefs["brief_2026-12-24"]["week_calendar"])["econ"]
res = ea.collect(dt.date(2026, 12, 24), "09:05", morning, fred_fn=fred(FRED_PM))
assert res["released"] == [] and res["later"] == [], res
x = res["earlier"][0]
assert (x["event"], x["released_on"], x["actual"], x["period"], x["source"], x["consensus"], x["previous"]) == \
       ("Initial Jobless Claims", "2026-12-23", "181K", "седмицата до 19.12", "FRED ICSA", "190K", "181K"), x
assert x["date_note"].startswith("по правило: федералните служби са затворени в четвъртък 24.12"), x["date_note"]
line = ea.earlier_line(x)
assert line.startswith("излезе на 23.12, не днес · Initial Jobless Claims (седмицата до 19.12): 181K · консенсус 190K · предишно 181K — под консенсуса · FRED ICSA · датата — по правило"), line
print("  ", line)

print("── имейлът и „Данни днес“ ──")
assert preopen.has_news({"econ_today": briefs["preopen_2026-12-24"]["econ_today"]})            # РЕАЛНО: така беше на 24.12 — повод за имейл
assert not preopen.has_news({"econ_today": res})                                                # сега — не
dt_ = main_page.data_today({"econ_today": res})
assert dt_["rows"] == [] and dt_["warn"] == [], dt_
print("  карето от 24.12 даваше повод за имейл; сега — не, и „Данни днес“ е празно ✓")

print("── сутрешният календар вече ги е махнал (apply_week → released_early) ──")
w = copy.deepcopy(briefs["brief_2026-12-24"]["week_calendar"])
rd.apply_week(w, dt.date(2026, 12, 24), None)
res2 = ea.collect(dt.date(2026, 12, 24), "09:05", day24(w)["econ"], fred_fn=fred(FRED_PM), official=w["official"], early_rows=w.get("released_early"))
assert res2["released"] == [] and [(e["event"], e["released_on"], e["actual"]) for e in res2["earlier"]] == [("Initial Jobless Claims", "2026-12-23", "181K")], res2
nas = [{"date": "2026-12-24", "time_ny": "08:30", "event": "Initial Jobless Claims", "actual": "181K", "consensus": "190K", "previous": "181K"}]   # СИНТЕТИЧНО: Nasdaq в 09:05
res3 = ea.collect(dt.date(2026, 12, 24), "09:05", day24(w)["econ"], calendar_fn=lambda d: nas, official=w["official"], early_rows=w.get("released_early"))
assert res3["released"] == [] and len(res3["earlier"]) == 1 and res3["earlier"][0]["source"] == "Nasdaq", res3          # един ред, не два
print("  и от released_early, и от свежия календар — един ред „излезе на 23.12“ ✓")

print("── по графика — по-късно (СИНТЕТИЧНО: календарът — NFP в четвъртък 07.01) ──")
res4 = ea.collect(dt.date(2027, 1, 7), "09:05", [{"time_ny": "08:30", "event": "Nonfarm Payrolls", "consensus": "50K", "previous": "64K"}])
assert res4["released"] == [] and res4["upcoming"] == [] and res4["later"][0]["date"] == "2027-01-08", res4
assert ea.later_line(res4["later"]) == "По официалния график — не днес: Nonfarm Payrolls (08.01; по графика на BLS (Employment Situation, config.py): петък 08.01)"
assert not preopen.has_news({"econ_today": res4})
print("  ✓")

print("── обикновен ден — без промяна (РЕАЛНО: брифът от 23.12, данните за 23.12) ──")
w23 = briefs["brief_2026-12-23"]["week_calendar"]
m23 = next(d for d in w23["days"] if d["date"] == "2026-12-23")["econ"]
res5 = ea.collect(dt.date(2026, 12, 23), "09:05", m23)
assert [r["event"] for r in res5["released"]] == ["Core PCE Price Index", "GDP", "GDP Price Index", "Core Durable Goods Orders", "Durable Goods Orders"] and res5["earlier"] == []
assert [u["event"] for u in res5["upcoming"]] == ["New Home Sales"] and preopen.has_news({"econ_today": res5})
print("  23.12: пет излезли в 08:30, New Home Sales предстои, повод за имейл — както досега ✓")

print("── „Данни вчера“ (РЕАЛНИ брифове от 23.12 и 24.12, карето от 24.12) ──")
(config.DATA_DIR / "2026-12-23.json").write_text(json.dumps(briefs["brief_2026-12-23"], ensure_ascii=False), encoding="utf-8")
(config.DATA_DIR / "2026-12-24.json").write_text(json.dumps(briefs["brief_2026-12-24"], ensure_ascii=False), encoding="utf-8")
(config.DATA_DIR / "preopen" / "2026-12-24.json").write_text(json.dumps(briefs["preopen_2026-12-24"], ensure_ascii=False), encoding="utf-8")
assert [r["event"] for r in ey.expected_rows("2026-12-23")][-1] == "Initial Jobless Claims"        # от 24.12 в календара на 23.12 → излиза на 23.12
assert all(r["event"] != "Initial Jobless Claims" for r in ey.expected_rows("2026-12-24"))           # от 24.12 — махнато (излезе на 23.12)
y24 = ey.collect("2026-12-24", fred_fn=fred(FRED_AM))
assert "Initial Jobless Claims" in y24["missing"] and "FRED още не е обновил серията за" in y24["text"] and "Initial Jobless Claims" in y24["text"], y24["text"]
y24pm = ey.collect("2026-12-24", fred_fn=fred(FRED_PM))                                             # ако FRED вече ги имаше
assert any(r["event"] == "Initial Jobless Claims" and r["actual"] == "181K" for r in y24pm["rows"]), y24pm["rows"]
assert ey.from_preopen(briefs["preopen_2026-12-24"], "2026-12-24") == []                             # карето ги записа за 24.12 — не са от 24.12
y28 = ey.collect("2026-12-28", fred_fn=fred(FRED_PM))
assert y28["text"] == "Данни от последната сесия (24.12, четвъртък): без излезли ключови данни с число", y28["text"]
config.ENABLE_RELEASE_DATES = 0                                                                     # както до 24.12 — за сравнение
old28 = ey.collect("2026-12-28", fred_fn=fred(FRED_PM))["text"]
config.ENABLE_RELEASE_DATES = 1
assert old28 == "Данни от последната сесия (24.12, четвъртък): Initial Jobless Claims 181K (консенсус 190K) — FRED", old28
print("  24.12 („Данни вчера (23.12)“): молбите са в очакваните; 28.12: преди —", old28)
print("                                          сега —", y28["text"])
print("OK: test_econ_early_2912")

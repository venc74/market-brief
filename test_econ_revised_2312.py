"""
23.12.2026 (пакет 23.12-б, т. 1): без проверката срещу „предишно“ за HSN1F / DGORDER / ADXTNO (съвпаднаха с Census) и ревизираното предишно на реда.
РЕАЛНО: tests/fixtures/econ_fred_2026-12-23_1630.json — FRED в 16:30 Берлин (HSN1F: ноември 562, октомври 632, ревизиран от 701), календарът за 23.12 (ForexFactory)
и карето в 15:05 (без числата). Проверката „Данни вчера“ в брифа от 24.12 — същите входове, Nasdaq не отговаря (СИНТЕТИЧНО: таймаутът).
СИНТЕТИЧНО (означено): т. 4 — мярката се различава (процент срещу ниво) и тримесечна серия.
Пускане: python test_econ_revised_2312.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib, datetime as dt
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
from src import econ_actuals as ea, econ_yesterday as ey, main_page as mp

FX = json.loads((ROOT / "tests" / "fixtures" / "econ_fred_2026-12-23_1630.json").read_text(encoding="utf-8"))
config.ECON_FRED_UNREVISED = 0                                                    # fixes-2812 (т. 8): тук — правилото за БВП до 24.12; новото — test_econ_gdp_2812.py
D23 = dt.date(2026, 12, 23)


def fred_fn(ids, day):
    out = ea.fetch_fred(ids, day, get=lambda url: FX["fred_csv"][url.split("id=")[1].split("&")[0]])
    out.update({f"{s}@updated": v for s, v in FX["updated"].items()})                 # API-то дава датата; тук — от страниците на FRED (16:17)
    return out


print("── 0. Конфигурацията: без проверката срещу „предишно“ ──")
assert config.ECON_FRED_CHECK_PREV == ()
print("  ✓ ECON_FRED_CHECK_PREV = ()")

print("── 1. РЕАЛНО: карето, ако беше след 16:00 Берлин — числата и ревизираното предишно ──")
r = ea.collect(D23, "10:05", FX["cal23"], None, None, fred_fn=fred_fn)
by = {x["event"]: x for x in r["released"]}
nh = by["New Home Sales"]
assert (nh["actual"], nh["mom"], nh["previous"], nh["previous_from"]) == ("562K", "−11.1% м/м", "632K", "701K"), nh
assert ea.line(nh) == ("10:00 · New Home Sales (ноември 2026): 562 хил. годишно (−11.1% м/м) · консенсус 655 хил. годишно · предишно 632 хил. годишно, ревизирано от 701"
                       " — под консенсуса · FRED HSN1F"), ea.line(nh)
dg = by["Durable Goods Orders"]
assert (dg["actual"], dg["previous"], dg["previous_from"]) == ("−1.6% м/м", "0.1%", "0.2%"), dg            # FRED DGORDER октомври: 346,022 → 346,253 = +0.07%
assert by["Core Durable Goods Orders"]["actual"] == "−0.2% м/м" and not by["Core Durable Goods Orders"].get("previous_from")   # окт. +0.51% = „0.5%“ в календара
assert by["Core PCE Price Index"]["actual"] == "+0.2% м/м" and not by["Core PCE Price Index"].get("previous_from")            # окт. +0.31% = „0.3%“
assert by["GDP Price Index"]["actual"] == "2.1%" and not by["GDP Price Index"].get("previous_from")                            # тримесечна — не се сравнява
assert by["GDP"]["actual"] is None and "последно обновена на 25.11" in by["GDP"]["note"] and by["GDP"]["missing"] == "late"    # FRED още не е обновил серията
for e in ("Durable Goods Orders", "Core Durable Goods Orders", "New Home Sales"):
    print("   ", ea.line(by[e]))

print("── 2. Главната (и имейлът в 15:05 — същите редове) ──")
rows = {x["name"]: x["text"] for x in mp.data_today({"econ_today": r})["rows"] if x.get("out")}
assert rows["New Home Sales"] == "562 хил. годишно (−11.1% м/м) срещу 655 хил. годишно · предишно 632, ревизирано от 701", rows["New Home Sales"]
assert rows["Durable Goods Orders"].endswith("· предишно 0.1%, ревизирано от 0.2%"), rows["Durable Goods Orders"]
assert "ревизирано" not in rows["Core Durable Goods Orders"]
print("   ", rows["New Home Sales"])

print("── 3. РЕАЛНО: „Данни вчера“ в брифа от 24.12 — 562 хил., не „още не е налично“ ──")
assert str(config.DATA_DIR) != str(ROOT / "data"), config.DATA_DIR                  # временната папка от nonet_guard
(config.DATA_DIR / "preopen").mkdir(parents=True, exist_ok=True)
(config.DATA_DIR / "preopen" / "2026-12-23.json").write_text(json.dumps({"econ_today": FX["econ_today_1505"]}, ensure_ascii=False), encoding="utf-8")
assert not any(x.get("actual") for x in FX["econ_today_1505"]["released"])          # карето в 15:05 — без числата (реалното)


def nasdaq_down(d):
    raise TimeoutError("ReadTimeout")                                              # СИНТЕТИЧНО: Nasdaq не отговаря (както на 23.12)


y = ey.collect("2026-12-24", calendar_fn=nasdaq_down, fred_fn=fred_fn, bls_fn=None, rows=FX["cal23"])
assert "New Home Sales 562 хил. годишно, −11.1% м/м (консенсус 655 хил. годишно; предишно 632, ревизирано от 701)" in y["text"], y["text"]
assert "Durable Goods Orders −1.6% м/м (консенсус -0.7%; предишно 0.1%, ревизирано от 0.2%)" in y["text"], y["text"]
assert "Core PCE Price Index +0.2% м/м (консенсус 0.2%)" in y["text"] and "GDP Price Index 2.1% (консенсус 1.9%)" in y["text"]
assert "още не е налично" not in y["text"] and y["missing"] == ["GDP"], (y["missing"], y["text"])
print("   ", y["text"])
# 23.12.2026 (пакет 28.12, Г2): причината за GDP — закъснението на FRED, първо (преди: „без число: GDP (Nasdaq: TimeoutError)“)
assert y["text"].endswith("· без число: GDP (FRED още не е обновил серията за GDP (последно 25.11); Nasdaq: TimeoutError)"), y["text"]
from src import econ_yesterday as _ey
only = _ey.build("2026-12-23", None, None, missing=[{"event": "GDP", "note": by["GDP"]["note"]}], errors=["Nasdaq: ReadTimeout"], today="2026-12-24")
assert only["text"] == "Данни вчера (23.12): без число: GDP (FRED още не е обновил серията за GDP (последно 25.11); Nasdaq: ReadTimeout)", only["text"]   # не „не се изтеглиха“
assert _ey.fred_late([{"event": "X", "note": "BLS: не се провери"}]) is None

print("── 4. СИНТЕТИЧНО: revised_from — мярката, точността, тримесечните ──")
assert ea.revised_from("k_saar", "prev_month", [("2026-10-01", 632.0), ("2026-11-01", 562.0)], "701K") == "632K"
assert ea.revised_from("k_saar", "prev_month", [("2026-10-01", 700.6), ("2026-11-01", 562.0)], "701K") is None          # закръглено — същото
assert ea.revised_from("m_saar", "prev_month", [("2026-10-01", 1297.0), ("2026-11-01", 1191.0)], "1.30M") is None       # точността на календара — 2 знака
assert ea.revised_from("m_saar", "prev_month", [("2026-10-01", 1282.0), ("2026-11-01", 1191.0)], "1.31M") == "1.28M"
assert ea.revised_from("mom", "prev_month", [("a", 100.0), ("b", 100.0), ("c", 99.0)], "0.0%") is None                    # −0.0 = 0.0
assert ea.revised_from("mom", "prev_month", [("a", 100.0), ("b", 99.96), ("c", 99.0)], "0.2%") == "0.0%"                  # без „−0.0%“
assert ea.revised_from("k_saar", "prev_month", [("a", 632.0), ("b", 562.0)], "-7.4%") is None                             # процент срещу ниво — не се сравнява
assert ea.revised_from("pct", "prev_quarter", [("a", 2.2), ("b", 4.3)], "4.3%") is None                                  # тримесечна — „предишно“ е изданието
assert ea.revised_from("k_saar", "prev_month", [("b", 562.0)], "701K") is None and ea.revised_from("k_saar", "prev_month", [], "") is None
assert ea.bare("701K") == "701" and ea.bare("1.31M") == "1.31" and ea.bare("0.2%") == "0.2%" and ea.bare(None) == ""
print("  ✓ мярка, точност, −0.0, тримесечни, празно")
print("OK")

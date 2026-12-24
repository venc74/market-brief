"""
fixes-2812, т. 8 (24.12.2026): „GDP — FRED още не е обновил серията (последно 25.11)“ на 23.12 — не закъснение, а наша грешка.
На 23.12 BEA публикува ТРЕТАТА оценка за Q3 2026: реален БВП +4.3% — колкото втората (25.11; bea.gov → GDP, „Current release: December 23, 2026“). Стойностите на
A191RL1Q225SBEA не са се променили, затова FRED не е сменил датата на серията (25.11), а ценовият индекс от същото издание (GDPCTPI — ревизиран) е с дата 23.12.
Правилото „тримесечното — само ако серията е обновена в деня“ не знаеше този случай. Сега: серия от същото издание е обновена днес (ECON_FRED_SAME_RELEASE) и стойността
= „предишно“ от календара → числото с бележката „без промяна от предишната оценка“; иначе — „още не е налично“, както досега.
РЕАЛНО: tests/fixtures/econ_fred_2026-12-23_1630.json (fredgraph.csv в 16:30 Берлин на 23.12; датите на обновяване от страниците на FRED в 16:17: GDPCTPI — 23.12,
A191RL1Q225SBEA — 25.11; календарът за 23.12 — ForexFactory: GDP консенсус 4.3%, предишно 4.3%).
СИНТЕТИЧНО (означено на реда): датите / „предишно“ в отрицателните случаи, таймаутът на Nasdaq.
Без мрежа, без data/. Пускане: python test_econ_gdp_2812.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib, datetime as dt
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
from src import econ_actuals as ea, econ_yesterday as ey, main_page as mp

FX = json.loads((ROOT / "tests" / "fixtures" / "econ_fred_2026-12-23_1630.json").read_text(encoding="utf-8"))
D23 = dt.date(2026, 12, 23)
assert FX["updated"] == {"GDPCTPI": "2026-12-23", "A191RL1Q225SBEA": "2026-11-25"}


def fred_fn_with(updated: dict):
    def fn(ids, day):
        out = ea.fetch_fred(ids, day, get=lambda url: FX["fred_csv"][url.split("id=")[1].split("&")[0]])
        out.update({f"{s}@updated": v for s, v in updated.items()})
        return out
    return fn


print("── 1. РЕАЛНО: карето на 23.12 (след 16:00 Берлин) — БВП 4.3% с бележката ──")
assert config.ECON_FRED_UNREVISED == 1 and config.ECON_FRED_SAME_RELEASE["A191RL1Q225SBEA"] == ("GDPCTPI",)
r = ea.collect(D23, "10:05", FX["cal23"], None, None, fred_fn=fred_fn_with(FX["updated"]))
by = {x["event"]: x for x in r["released"]}
g = by["GDP"]
assert g["actual"] == "4.3%" and g["period"] == "Q3 2026" and "missing" not in g, g
assert "без промяна от предишната оценка" in g["source"] and "(25.11)" in g["source"] and "GDPCTPI от същото издание е обновен днес" in g["source"], g["source"]
assert by["GDP Price Index"]["actual"] == "2.1%"                                     # без промяна — обновената серия
print("   ", ea.line(g))
rows = {x["name"]: x["text"] for x in mp.data_today({"econ_today": r})["rows"] if x.get("out")}
assert rows["GDP"].startswith("4.3%"), rows["GDP"]
assert not mp.data_today({"econ_today": r})["warn"], mp.data_today({"econ_today": r})["warn"]
print("    главната:", rows["GDP"])

print("── 2. РЕАЛНО: „Данни вчера“ в брифа от 24.12 — GDP с числото, без „FRED още не е обновил“ ──")
assert str(config.DATA_DIR) != str(ROOT / "data"), config.DATA_DIR                  # временната папка от nonet_guard
(config.DATA_DIR / "preopen").mkdir(parents=True, exist_ok=True)
(config.DATA_DIR / "preopen" / "2026-12-23.json").write_text(json.dumps({"econ_today": FX["econ_today_1505"]}, ensure_ascii=False), encoding="utf-8")


def nasdaq_down(d):
    raise TimeoutError("ReadTimeout")                                              # СИНТЕТИЧНО: Nasdaq не отговаря (както на 23.12)


y = ey.collect("2026-12-24", calendar_fn=nasdaq_down, fred_fn=fred_fn_with(FX["updated"]), bls_fn=None, rows=FX["cal23"])
assert "GDP 4.3% (консенсус 4.3%)" in y["text"] and y["missing"] == [] and "FRED още не е обновил" not in y["text"], (y["missing"], y["text"])
print("   ", y["text"][:160], "…")

print("── 3. СИНТЕТИЧНО: без доказателство, че изданието е обработено — както до 24.12 („още не е налично“) ──")
for upd, prev, why in [({"GDPCTPI": "2026-11-25", "A191RL1Q225SBEA": "2026-11-25"}, None, "и ценовият индекс не е обновен — FRED още не е обработил изданието"),
                       ({"A191RL1Q225SBEA": "2026-11-25"}, None, "датата на ценовия индекс липсва"),
                       (FX["updated"], "4.4%", "стойността ≠ „предишно“ — не е непроменена оценка")]:
    cal = copy.deepcopy(FX["cal23"])
    if prev:
        for x in cal:
            if x.get("event") == "GDP":
                x["previous"] = prev
    rr = {x["event"]: x for x in ea.collect(D23, "10:05", cal, None, None, fred_fn=fred_fn_with(upd))["released"]}
    assert rr["GDP"]["actual"] is None and rr["GDP"]["missing"] == "late" and "последно обновена на 25.11" in rr["GDP"]["note"], (why, rr["GDP"])
    print("  ✓", why)
config.ECON_FRED_UNREVISED = 0
rr = {x["event"]: x for x in ea.collect(D23, "10:05", FX["cal23"], None, None, fred_fn=fred_fn_with(FX["updated"]))["released"]}
assert rr["GDP"]["actual"] is None and rr["GDP"]["missing"] == "late"
config.ECON_FRED_UNREVISED = 1
print("  ✓ ECON_FRED_UNREVISED = 0 — както до 24.12")
print("OK")

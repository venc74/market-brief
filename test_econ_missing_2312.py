"""
23.12.2026 (пакет 23.12-б, т. 2): излязло число, което липсва — грешка („не се изтегли“: източникът не отговори) ≠ закъснение („още не е налично“: отговори, но
числото още го няма); „очаквания: не се провериха (Nasdaq)“ не излиза, когато сутрешният календар (ForexFactory) има консенсуса.

РЕАЛНО: tests/fixtures/econ_preopen_2026-12-23.json — карето в 15:05 на 23.12 (живото пускане, commit 0c60259: FRED без ключа → „FRED …: не се изтегли“ за петте),
днешните редове на календара от сутрешния бриф (ForexFactory), fredgraph.csv за шестте серии, свалено в 15:2x Берлин, и „Updated:“ от страниците във FRED.
СИНТЕТИЧНО (означено на място): празният отговор на FRED, бележката за липсващ месец на BLS.
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib, datetime as dt

ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from src import econ_actuals as ea, main_page as mp, preopen  # noqa: E402

FX = json.loads((ROOT / "tests" / "fixtures" / "econ_preopen_2026-12-23.json").read_text(encoding="utf-8"))
DAY = dt.date(2026, 12, 23)

# 1. Живото каре от 23.12 (записите — без x["missing"]; по бележката): FRED не отговори → грешка, не закъснение
et = FX["econ_today"]
assert all(ea.missing_kind(x) == "error" for x in et["released"]), [(x["event"], x["note"]) for x in et["released"]]
w = mp.data_today({"econ_today": et})["warn"]
assert w == ["Core PCE Price Index, GDP, GDP Price Index, Core Durable Goods Orders, Durable Goods Orders — излезли, числото не се изтегли (източникът не отговори)"], w

# 2. Същите редове с реалните числа от FRED (свалени в 15:2x): четири числа; БВП — последно обновена на 25.11 → закъснение („още не е налично“), не грешка
fred = {sid: [(d, float(v)) for d, v in rows] for sid, rows in FX["fred"].items()}
fred.update({f"{sid}@updated": d for sid, d in FX["fred_updated"].items() if sid in ("GDPCTPI", "A191RL1Q225SBEA")})
import config                                                                     # fixes-2812 (т. 8): тук — правилото, както до 24.12; новото — test_econ_gdp_2812.py
_unrev = config.ECON_FRED_UNREVISED
config.ECON_FRED_UNREVISED = 0
res = ea.build(DAY, "09:05", FX["week_econ"], bls={}, rows_source="ForexFactory", fred=fred)
config.ECON_FRED_UNREVISED = _unrev
got = {x["event"]: x for x in res["released"]}
assert got["Core PCE Price Index"]["actual"] == "+0.2% м/м" and got["GDP Price Index"]["actual"] == "2.1%", got
assert got["Durable Goods Orders"]["actual"] == "−1.6% м/м" and got["Core Durable Goods Orders"]["actual"] == "−0.2% м/м", got
assert got["GDP"]["actual"] is None and got["GDP"]["missing"] == "late" and "още не е налично" in got["GDP"]["note"], got["GDP"]
assert all("missing" not in x for x in res["released"] if x.get("actual"))
w2 = mp.data_today({"econ_today": res})["warn"]
assert w2 == ["GDP — излязло, числото още не е налично"], w2

# 3. СИНТЕТИЧНО: празен отговор на FRED (заявката падна) → грешка; без първоизточник (FRED не е питан) → закъснение
r0 = ea.build(DAY, "09:05", FX["week_econ"], bls={}, rows_source="ForexFactory", fred={})
assert {x["missing"] for x in r0["released"]} == {"error"} and all("не се изтегли" in x["note"] for x in r0["released"]), r0["released"]
r1 = ea.build(DAY, "09:05", FX["week_econ"], bls={}, rows_source="ForexFactory", fred=None)
assert {x["missing"] for x in r1["released"]} == {"late"}, r1["released"]
mix = {"released": [r0["released"][0], r1["released"][1]], "upcoming": []}
assert mp.data_today({"econ_today": mix})["warn"] == ["Core PCE Price Index — излязло, числото не се изтегли (източникът не отговори)",
                                                      "GDP — излязло, числото още не е налично"]
# СИНТЕТИЧНО: BLS без месеца (октомври 2025 — спирането) — нито грешка, нито закъснение: бележката както е
gap = {"event": "CPI", "actual": None, "note": "BLS няма октомври 2025 — г/г не се смята"}
assert ea.missing_kind(gap) == "gap" and mp.data_today({"econ_today": {"released": [gap]}})["warn"] == ["CPI — BLS няма октомври 2025 — г/г не се смята"]

# 4. Заглавието на CNBC (реално, 15:10 Берлин) — PCE, не CPI; Nasdaq не отговори → очакванията от сутрешния календар (ForexFactory)
h = copy.deepcopy(FX["econ"][0])
assert h["expectations"] == "очаквания: не се провериха (Nasdaq: ReadTimeout)" and h["kind"] == "CPI"          # преди: живото каре
assert preopen.econ_kind(h["title"]) == "PCE"
rows = [{"title": h["title"], "kind": preopen.econ_kind(h["title"])}]
def boom(d):
    raise TimeoutError("ReadTimeout")
preopen.attach_expectations(rows, boom, DAY, fallback=FX["week_econ"])
assert rows[0]["expectations"] == "очаквания (ForexFactory): Core PCE Price Index — консенсус 0.2% (предишно 0.3%)", rows[0]
rows = [{"title": "x", "kind": "ISM"}]                                                    # видът го няма в сутрешния календар → както досега
preopen.attach_expectations(rows, boom, DAY, fallback=FX["week_econ"])
assert rows[0]["expectations"] == "очаквания: не се провериха (Nasdaq: TimeoutError)", rows[0]
rows = [{"title": "x", "kind": "PCE"}]                                                    # Nasdaq отговори без PCE → сутрешният
preopen.attach_expectations(rows, lambda d: [], DAY, fallback=FX["week_econ"])
assert rows[0]["expectations"].startswith("очаквания (ForexFactory): Core PCE"), rows[0]
src = (ROOT / "src" / "preopen.py").read_text(encoding="utf-8")
assert 'attach_expectations(res["econ"], calendar_fn, now.date(), fallback=today_day.get("econ"))' in src

# 5. Новите видове заглавия — чуждите БВП остават вън (измерено върху 5 190 записани заглавия, 23.12)
for t, k in [("US economy grew a solid 2.2% in the second quarter, government says, upgrading previous estimate", "БВП"),
             ("US third-quarter GDP growth revised sharply higher - Reuters", "БВП"),
             ("Japan Q2 GDP grows 1.1% annualized, misses 2% estimate", None), ("China posts slowest quarterly GDP growth since 2022, misses annual target", None),
             ("Taiwan прогнозира 11% GDP ръст, но икономистите предупреждават за неустойчивост", None),
             ("The Federal Reserve updates its interest rate policy amid inflation and home sales reports this week - AP News", None),
             ("Fed’s preferred inflation gauge lands with a December rate increase already priced in", "PCE")]:
    assert preopen.econ_kind(t) == k, (t, preopen.econ_kind(t), k)

# 6. (т. 5) Числото липсва → на главната и в имейла заглавието за събитието (реално: CNBC в 15:10 за базовия PCE; видът — по заглавието наново, записът е „CPI“)
from src import main_page as _mp                                                         # noqa: E402
P = {"econ_today": FX["econ_today"], "econ": FX["econ"]}
hd = _mp.data_today(P)["heads"]
assert hd == [{"title": "Core inflation accelerated to a three-year high, Fed’s preferred measure shows", "source": "CNBC", "time": "15:10",
               "link": "https://www.cnbc.com/2026/12/23/pce-inflation-november.html", "events": ["Core PCE Price Index"]}], hd
assert _mp.data_today({"econ_today": res, "econ": FX["econ"]})["heads"] == []                         # с числата от FRED — PCE го има, заглавие няма; БВП — без заглавие
assert _mp.data_today({"econ_today": FX["econ_today"]})["heads"] == []                                 # без заглавия — нищо
two = {"econ_today": {"released": [{"event": "CPI", "actual": None}, {"event": "Core CPI", "actual": None}]},
       "econ": [{"title": "U.S. consumer prices dip in November, but annual rate still 3.7%", "source": "AP", "time_berlin": "14:45", "kind": "CPI"}]}   # СИНТЕТИЧНО (заглавието — реално, 10.12)
assert _mp.data_today(two)["heads"][0]["events"] == ["CPI", "Core CPI"]
bx = _mp.box({**P, "ok": True})
assert bx["data_heads"] == hd
html = preopen.email_html({"date": "2026-12-23", "time_berlin": "15:05", "gaps": [], "watch": [], "levels": [], "held": [], "cards": [], "ep_morning": [], **P, "ok": True})
assert "„Core inflation accelerated to a three-year high, Fed’s preferred measure shows“" in html and "за Core PCE Price Index" in html
tpl = (ROOT / "templates" / "main" / "preopen.html.j2").read_text(encoding="utf-8")
assert "mp.preopen.data_heads" in tpl and "{% if mp.preopen.data or mp.preopen.data_heads %}" in tpl

print("test_econ_missing_2312: OK — грешка ≠ закъснение (реалното каре от 23.12 и числата от FRED), очакванията от ForexFactory, PCE / БВП в заглавията")

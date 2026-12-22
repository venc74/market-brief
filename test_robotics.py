"""
19.12.2026 (пакет 19.12, Д): темата „Роботика“ — кошницата от ETF-ите, речникът, темите в новините, новите имена, груповото движение, белегът и блокът.
РЕАЛНО: съставът на KOID (kraneshares.com, csv към 18.12.2026), BOTZ (globalxetfs.com, csv към 18.12.2026) и ROBO (roboglobaletfs.com, таблицата към 17.12.2026 — само
заглавието и блокът с данните от страницата); заглавията на Google News за 14, 16, 17 и 18.12.2026; дневните промени на кошницата за 24.11 и 18.12.2026 (Yahoo). Всичко свалено на 19.12.2026.
СИНТЕТИЧНО: брифът около блока (картите, наблюдаваните), падналите източници и датите на повторните пускания — означени на място.
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import contextlib, copy, datetime as dt, html, io, json, pathlib, re, sys, tempfile
ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_robotics_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import recompute, render, robotics as rb
FX = ROOT / "tests" / "fixtures"
rd = lambda n: (FX / n).read_text(encoding="utf-8")
TXT = {"KOID": rd("robotics_koid_2026-12-18.csv"), "BOTZ": rd("robotics_botz_2026-12-18.csv"), "ROBO": rd("robotics_robo_2026-12-19.html")}
DAYS = json.loads(rd("robotics_news_2026-12-14_18.json"))["days"]
MOV = json.loads(rd("robotics_moves_2026-12.json"))
D18, D24 = "2026-12-18", "2026-11-24"
YCHECK = json.loads(rd("robotics_yahoo_check_2026-12-22.json"))["check"]                    # 22.12.2026 (В2): РЕАЛНАТА проверка срещу Yahoo
YCHK = lambda syms: {x: YCHECK.get(x, False) for x in syms}
KNOWN = set(MOV[D18]) | {"NVDA", "TSLA"}                                                     # търгуваните в САЩ (живо — картата на SEC и универсът)

# 1. съставът (РЕАЛНО)
F = {f: rb.PARSERS[f](TXT[f], KNOWN) for f in TXT}
assert {f: (a, len(r)) for f, (a, r) in F.items()} == {"KOID": ("2026-12-18", 50), "BOTZ": ("2026-12-18", 80), "ROBO": ("2026-12-17", 79)}, {f: (a, len(r)) for f, (a, r) in F.items()}   # 22.12.2026 (В2): BOTZ без „Nasdaq 100 E-mini Mar27“
koid = {r["name"]: r for r in F["KOID"][1]}
assert koid["COGNEX CORP"]["ticker"] == "CGNX" and koid["HARMONIC DRIVE SYSTEMS INC"] == {"name": "HARMONIC DRIVE SYSTEMS INC", "weight": 1.97, "local": "6324", "isin": "JP3765150002"}
assert koid["INFINEON TECHNOLOGIES AG"].get("local") == "IFX" and koid["MOOG INC-CLASS A"]["ticker"] == "MOG-A", "голият европейски символ не е американски тикър"
assert not any(re.search(r"\b(?:YEN|RENMINBI|DOLLAR|EURO|KRONE|CASH)\b", r["name"].upper()) for f in F for r in F[f][1]), "парите и валутите не са в кошницата"
B = {"updated": "2026-12-19", "funds": {f: {"as_of": a, "fetched": "2026-12-19", "rows": r, "schema": 2} for f, (a, r) in F.items()}}   # 22.12.2026 (В2): schema 2 — с ISIN
M = rb.members(B); by = {m["name"]: m for m in M}
us = [m["ticker"] for m in M if m.get("ticker")]
assert len(us) == 59 and set(us) == set(MOV[D18]) - {"SPY"} and not {"NVDA", "TSLA"} & set(us) and not any(m["name"] in ("Nvidia", "Tesla") for m in M)
assert by["Cognex"]["src"] == ["KOID", "BOTZ", "ROBO"] and by["Harmonic Drive Systems"]["src"] == ["KOID", "BOTZ", "ROBO"], "едно дружество от три фонда — един ред"
print(f"  ✓ кошница: {len(M)} дружества, {len(us)} в САЩ, без NVDA / TSLA")

# 2. месечното опресняване и паднал фонд (СИНТЕТИЧНО — датите и отказът)
calls = []
def fund(f, day, known):
    calls.append(f)
    return {"error": "HTTP 403"} if f == "ROBO" else {"as_of": F[f][0], "rows": F[f][1]}
b = rb.refresh_funds(copy.deepcopy(B), dt.date(2026, 12, 21), KNOWN, fund)
assert not calls, "същият месец — без теглене"
b = rb.refresh_funds(copy.deepcopy(B), dt.date(2027, 1, 4), KNOWN, fund)
assert calls == ["KOID", "BOTZ", "ROBO"] and b["funds"]["KOID"]["fetched"] == "2027-01-04" and len(b["funds"]["ROBO"]["rows"]) == 79 and b["funds"]["ROBO"]["error"] == "HTTP 403"
seen = []
def get(u):
    seen.append(u)
    if "12_18_2026" not in u:
        raise RuntimeError("HTTP 404")
    return TXT["KOID"]
assert rb.fetch_fund("KOID", dt.date(2026, 12, 21), KNOWN, get)["as_of"] == D18 and len(seen) == 2, "понеделник: файлът от петък"
print("  ✓ опресняване веднъж месечно; паднал фонд — старият състав с датата и причината")

# 3. речникът (РЕАЛНИ заглавия; трите „не“ — реални от същия ден)
ok = ["Boston Dynamics targets 2x speed improvement after Atlas robot pilot", "Hai Robotics marks 10 years in warehouse automation", "Rockwell Automation Acquires AGILOX for AMR Leadership",
      "Humanoid robot soldier wows China air show, but combat use may be years away - Reuters"]
no = ["Amazon SLASHES Roomba robot vac to LOWEST PRICE all year, now £399 from £999", "Xtend AI Robotics (XTND) Stock Price, News & Analysis", "BOJ raises interest rates to 31-year high - Reuters"]
assert all(rb.is_theme(t) for t in ok) and not any(rb.is_theme(t) for t in no), ([t for t in ok if not rb.is_theme(t)], [t for t in no if rb.is_theme(t)])
assert rb.is_theme("Pentagon cancels $200M humanoid order after failed pilot") and rb.is_theme("US weighs export ban on harmonic drives"), "СИНТЕТИЧНО: лошите новини влизат"

# 4. темите в новините (РЕАЛНО: прозорецът на брифа от 18.12 — 17.12 06:30 до 18.12 06:30 UTC)
rows = {d: [{"title": rb._clean(t, s), "source": s, "published": p} for s, p, t in v] for d, v in DAYS.items()}
win = [r for v in rows.values() for r in v if "2026-12-17T06:30Z" <= r["published"] < "2026-12-18T06:30Z"]
st = rb.stories(win)
assert [s["key"] for s in st] == ["Agility"] and st[0]["n_publishers"] >= config.ROBOTICS_STORY_PUBLISHERS, [(s["key"], s["n_publishers"]) for s in st]
st16 = rb.stories([r for v in rows.values() for r in v if "2026-12-14T06:30Z" <= r["published"] < "2026-12-15T06:30Z"])
assert any("T-Mobile" in s["headline"] and "Serve" in s["headline"] for s in st16), [s["headline"] for s in st16]
print(f"  ✓ теми: 18.12 «{st[0]['headline']}» ({st[0]['n_publishers']} издателя)")

n1, r1, mem1 = rb.split_repeats(st16, [], "2026-12-15")
n2, r2_, _ = rb.split_repeats(copy.deepcopy(st16), mem1, "2026-12-16")
assert n1 == st16 and not r1 and not n2 and len(r2_) == len(st16), "същата история на другия ден не отваря блока пак"
assert rb.split_repeats(st, mem1, "2026-12-18")[0] == st and rb.split_repeats(copy.deepcopy(st16), mem1, "2026-12-15")[0] and rb.split_repeats(copy.deepcopy(st16), mem1, "2026-12-28")[0], "друга история; повторно пускане; след 5 дни"

# 5. новите имена (РЕАЛНО: четирите дни; живо — 14)
hist = {d: rb.day_names(v) for d, v in rows.items()}
known = {rb.name_key(r["name"]) for f in F for r in F[f][1]}
nn = {x["name"]: x for x in rb.new_names(hist, dt.date(2026, 12, 19), known, set(us))}
assert nn["Agility Robotics"]["ticker"] == "AGLT" and nn["Agility Robotics"]["days"] >= 3 and "Serve Robotics" not in nn and "Ubtech Robotics" not in nn, sorted(nn)
assert rb.new_names(hist, dt.date(2026, 12, 19), known | {rb.name_key("Agility Robotics")}, set(us)) == [x for x in nn.values() if x["name"] != "Agility Robotics"]
assert rb.names_in("Kraken Robotics (TSXV:PNG) wins order") == {"Kraken Robotics": "TSXV:PNG"} and rb.names_in("Industrial Automation grows") == {}                 # СИНТЕТИЧНО
print(f"  ✓ нови имена: {', '.join(nn)}; Serve и Ubtech са в кошницата")

# 6. build: състояние, повторно пускане, вече познато име, изтичане
NOW = dt.datetime(2026, 12, 19, 6, 30, tzinfo=dt.timezone.utc); SINCE = dt.datetime(2026, 12, 18, 6, 30, tzinfo=dt.timezone.utc)
asked = []
def col(days):
    asked.append(sorted(days))
    return {d.isoformat(): rows.get(d.isoformat(), []) for d in days}, [], {}
fnd = lambda f, day, known: {"as_of": F[f][0], "rows": F[f][1]}
r = rb.build("2026-12-19", SINCE, {}, [], now=NOW, collect_fn=col, fund_fn=fnd, yahoo_fn=YCHK, cap_fn=False)
assert len(asked[0]) == 15 and r["history_days"] == 14 and not r["history_missing"] and "Agility Robotics" in [x["name"] for x in r["new_names"]]
assert next(m for m in r["members"] if m["name"] == "Agility Robotics") == {"name": "Agility Robotics", "src": ["новини"], "ticker": "AGLT"} and "AGLT" in rb.us_tickers()
r2 = rb.build("2026-12-19", SINCE, {}, [], now=NOW, collect_fn=col, fund_fn=fnd, yahoo_fn=YCHK, cap_fn=False)
assert [s["key"] for s in r2["news"]["stories"]] == [s["key"] for s in r["news"]["stories"]] and "words" not in json.dumps(r["news"])
assert [x["name"] for x in r2["new_names"]] == [x["name"] for x in r["new_names"]] and len(asked[1]) == 2, "повторното пускане: същите нови; теглят се само дните от прозореца"
r3 = rb.build("2026-12-21", NOW, {}, [], now=NOW + dt.timedelta(days=2), collect_fn=col, fund_fn=fnd, yahoo_fn=YCHK, cap_fn=False)
assert not [x for x in r3["new_names"] if x["name"] == "Agility Robotics"] and "AGLT" in rb.us_tickers(), "на другия ден името вече е в кошницата"
late = rb.build("2027-03-15", dt.datetime(2027, 3, 12, 6, tzinfo=dt.timezone.utc), {}, [], now=dt.datetime(2027, 3, 15, 6, tzinfo=dt.timezone.utc), collect_fn=col, fund_fn=fnd, yahoo_fn=YCHK, cap_fn=False)
assert "AGLT" not in rb.us_tickers() and late["basket"]["n_us"] == 59, "45 дни без повторение — излиза"
bad = rb.build("2026-12-22", SINCE, {}, [], now=dt.datetime(2026, 12, 22, 6, tzinfo=dt.timezone.utc), collect_fn=lambda d: ({}, [], {**{f"Google News {x:%d.%m}": "ReadTimeout" for x in d}, **{f: "HTTP 503" for f in config.ROBOTICS_FEEDS}}), fund_fn=fnd, yahoo_fn=YCHK, cap_fn=False)
assert bad["news"]["ok"] is False and bad["history_missing"]

# 7. груповото движение (РЕАЛНО)
m24, m18 = rb.move(MOV[D24], us, MOV[D24]["SPY"], "day", D24), rb.move(MOV[D18], us, MOV[D18]["SPY"], "day", D18)
assert m24["text"].startswith("Движение на предишната сесия: Роботика — ") and m24["sign"] in (1, -1) and m18["text"] is None and m18["n"] == 59, (m24, m18)
print(f"  ✓ движение: {m24['text'][:110]}…; 18.12 — под прага")

# 8. блокът и белегът (СИНТЕТИЧЕН бриф около реалните данни)
BR = json.loads(rd("brief_2026-10-19.json"))
def page(**kw):
    b = copy.deepcopy(BR); b.update(kw)
    with contextlib.redirect_stdout(io.StringIO()):
        p, m = render.render_dashboard(copy.deepcopy(b), publish=False), render.render_email(copy.deepcopy(b))
    return b, *(re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", x))) for x in (p, m))
_, p0, _ = page()
assert "Роботика" not in p0, "стар бриф — без блок"
full = {**r, "move": m24}
b, p1, e1 = page(robotics=full)
assert "Slip Robotics без тикър" in p1 or "Slip Robotics (без тикър)" in p1, "частна компания — с белег „без тикър“"
assert "Slip Robotics (без тикър)" in e1 and "Agility Robotics (AGLT)" in e1
assert "Тема: Роботика" in p1 and "Движение: Роботика — " in p1 and "Ново име в темата:" in p1 and "Agility Robotics (AGLT)" in p1 and "KOID 18.12, BOTZ 18.12, ROBO 17.12" in p1 and "Тема: Роботика" in e1
quiet = {**r, "new_names": [], "move": m18, "news": {**r["news"], "stories": [], "list": []}, "members": [m for m in r["members"] if m.get("ticker") == "CGNX"]}   # 22.12.2026 (В1): и без списък
_, p2, e2 = page(robotics=quiet)
assert "Роботика: нищо ново" in p2 and "Тема: Роботика" not in p2 and "Роботика" not in e2
_, p3, _ = page(robotics={**quiet, "news": bad["news"]})
assert "Роботика: новините не се изтеглиха" in p3 and "нищо ново" not in p3[p3.find("Роботика:"):][:40]
_, p4, _ = page(robotics=None)
assert "Роботика: не се провери днес" in p4
t = (b.get("watchlist") or b.get("action"))[0]["ticker"]                                      # тикър от картите на брифа, сложен в кошницата
hit = {**quiet, "members": [{"name": "X", "ticker": t, "src": ["KOID"]}]}
_, p5, _ = page(robotics=hit)
assert f"В скенерите днес: {t} · X — CANSLIM (в KOID)" in p5 and "Тема „Роботика“ — в кошницата от KOID" in p5, p5[p5.find("Тема: Роботика"):][:300]
_, p6, _ = page(robotics=hit, watch=[{"ticker": t, "news": []}])
assert "Роботика: нищо ново" in p6, "ръчно наблюдаваният не се дублира"
assert recompute.KEEP_STEPS["robotics"] == "robotics" and "robotics" not in recompute.KEEP_KEYS, "в 15:05 новините са сутрешните, движението се смята наново"
print("  ✓ блокът: разгърнат само когато има нещо; иначе един ред; паднали новини ≠ „нищо ново“; белегът е на картата")

# 9. карето в 15:05 (РЕАЛНО: 5-мин. бари от 25 и 27.11.2026 за кошницата и SPY, Yahoo)
import pandas as pd
from src import preopen
PM = json.loads(rd("robotics_premarket_2026-11-27.json"))["bars"]
fr = {t: pd.DataFrame({"Close": [x[1] for x in v], "Volume": [x[2] for x in v]}, index=pd.DatetimeIndex([x[0] for x in v])) for t, v in PM.items() if v}
rb._save(rb.BASKET_NAME, B)
asked = []
with contextlib.redirect_stdout(io.StringIO()):
    res = preopen.run(dt.datetime(2026, 11, 27, 14, 5, tzinfo=dt.timezone.utc), brief={}, universe=["CGNX"], fetch5=lambda ts: {t: fr[t] for t in ts if t in fr}, industry={},
                      fetch_add=lambda ts: (asked.extend(ts), {t: fr[t] for t in ts if t in fr})[1])
rm = res["robotics_move"]
assert {"SERV", "TER", "SPY"} <= set(asked) and "CGNX" not in asked and len(asked) == len(set(asked)), "извън универса — отделно, всеки веднъж"
assert rm["text"].startswith("Движение на деня: Роботика — ") and "в премаркета" in rm["text"] and rm["sign"] == 1, rm
_, p7, _ = page(robotics=quiet, preopen=res)
assert "Тема: Роботика" in p7 and "Движение: Роботика — " in p7
print(f"  ✓ 15:05: {rm['text'][:120]}…")

# 10. име, което идва само през Tesla / Nvidia, не е на темата (РЕАЛНИ заглавия)
from src import news_aggregator as na
mt = na.priority_matchers([{"ticker": "SPCX", "name": "SpaceX"}, {"ticker": "AMD", "name": "Advanced Micro Devices"}])
assert rb.names_in("Musk touts Tesla’s robot future while skirting SpaceX deal talk", mt) == {} and rb.names_in("AMD Acquires Robotec.ai to Advance Physical AI and Robotics Simulation", mt) == {"$AMD": "AMD"}
print("\n✅ test_robotics: всичко мина")

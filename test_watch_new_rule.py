"""
04.12.2026 (пакет 30.11–04.12, Б5): наблюдаваните — „ново“ по ЕДНО правило: публикуваното / подаденото след часа на предишния бриф; часовете се показват; без противоречия.
Реално 02.12 (DOCU): на реда „1 новини“, а вътре „Form 4: нищо ново от 01.12.“ — така в 41 от 101 реда (16.11–04.12). „Ново“ се мереше по дата (Form 4) и по прозорец (заглавията).

РЕАЛНО: tests/fixtures/watch_new_rule_2026-12.json — редовете на наблюдаваните и началото на прозореца на новините от всеки бриф 16.11–04.12 (14 брифа, 101 реда);
         tests/fixtures/brief_2026-10-19.json — рамката на страницата.
СИНТЕТИЧНО (означено на реда): часът на предишния бриф 03.12 07:38 Берлин (брифовете до 04.12 не го пазят), по-късният праг в т. 2, функциите на мрежата в т. 3, датата на рамката.
Пускане: python test_watch_new_rule.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib, tempfile, io, contextlib, re, html as _h, datetime as dt
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_watch_new_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import watch_monitor as wm, render, insider_buying

FX = json.loads((ROOT / "tests" / "fixtures" / "watch_new_rule_2026-12.json").read_text(encoding="utf-8"))["days"]
B19 = json.loads((ROOT / "tests" / "fixtures" / "brief_2026-10-19.json").read_text(encoding="utf-8"))
flat = lambda s: re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", s)))
assert len(FX) == 14 and sum(len(d["watch"]) for d in FX.values()) == 101

print("── 1. прагът: часът на предишния бриф; по-старите — 07:30 Берлин по график ──")
sched = dt.datetime.fromisoformat(FX["2026-12-02"]["news_since"])                                  # РЕАЛНО: 01.12 06:30 UTC
assert wm.since_previous({"date": "2026-12-01"}, sched) == ("2026-12-01T06:30:00+00:00", "schedule")
assert wm.since_previous({"generated_utc": "2026-12-03T06:38:12+00:00"}, sched) == ("2026-12-03T06:38:12+00:00", "brief")   # СИНТЕТИЧНО: часът на брифа
assert wm.since_previous(None, None) == (None, None)
assert wm.since_label("2026-12-01T06:30:00+00:00", "schedule") == "01.12 06:30 UTC (07:30 Берлин — по график; предишният бриф не пази часа си)"
assert wm.since_label("2026-12-03T06:38:12+00:00", "brief") == "03.12 06:38 UTC (07:38 Берлин)" and wm.since_berlin("2026-12-03T06:38:12+00:00") == "03.12 07:38 Берлин"
assert wm.since_day_ny("2026-12-03T06:38:12+00:00") == "2026-12-03"                          # 01:38 Ню Йорк — Form 4 от 03.12 е след брифа
src = (ROOT / "src" / "main.py").read_text(encoding="utf-8")
assert '"generated_utc": run_started_utc.isoformat(timespec="seconds")' in src and "watch_monitor.since_previous(prev_for_regime, news_since)" in src
print("  ✓ brief[\"generated_utc\"] от 04.12; 02.12 ← 01.12 06:30 UTC (07:30 Берлин — по график)")

print("── 2. заглавията: след прага — нови; до него — вече показани ──")
docu04 = next(r for r in FX["2026-12-04"]["watch"] if r["ticker"] == "DOCU")
new, old = wm.split_news(docu04["news"], FX["2026-12-04"]["news_since"])
assert len(new) == 6 and old == []                                                                  # РЕАЛНО: всичките 6 — след 03.12 06:30 UTC
new, old = wm.split_news(docu04["news"], "2026-12-04T00:15:00+00:00")                               # СИНТЕТИЧНО: по-късен праг
assert [n["when"][:16] for n in new] == ["2026-12-04T06:18", "2026-12-04T00:20"] and len(old) == 4
assert wm.split_news([{"title": "x"}], "2026-12-04T00:15:00+00:00") == ([{"title": "x"}], [])    # без час — не може да се докаже, че е старо
allnews = [(d, n) for d, x in FX.items() for r in x["watch"] for n in r.get("news") or []]
assert len(allnews) == 143 and all(not wm.split_news([n], FX[d]["news_since"])[1] for d, n in allnews)
print("  ✓ DOCU 04.12: 6 нови; с праг 04.12 00:15 UTC — 2 нови, 4 вече показани; историята 16.11–04.12: 143 заглавия, всичките след прага на своя бриф")

print("── 3. collect: един праг за заглавията и Form 4 (СИНТЕТИЧНИ функции на мрежата, РЕАЛНИТЕ данни на DOCU от 02.12) ──")
docu = next(r for r in FX["2026-12-02"]["watch"] if r["ticker"] == "DOCU")
txns = [{**t, "date": dt.date.fromisoformat(t["date"])} for t in docu["insider"]]
orig = (insider_buying.fetch_insider_transactions, wm._rss_news, wm._other_names, wm.load_watch_names)
insider_buying.fetch_insider_transactions = lambda tickers: {"DOCU": txns}
wm._rss_news = lambda t, h, k: list(docu["news"])
wm._other_names = lambda t, w=None: []
wm.load_watch_names = lambda: {"DOCU": docu["name"]}
try:
    with contextlib.redirect_stdout(io.StringIO()):
        rows = wm.collect(["DOCU"], facts_fn=lambda ts: {"DOCU": {"name": docu["name"], **docu["facts"]}}, window_hours=24,
                          since_utc="2026-12-01T06:30:00+00:00", since_src="schedule")
finally:
    insider_buying.fetch_insider_transactions, wm._rss_news, wm._other_names, wm.load_watch_names = orig
r = rows[0]
assert len(r["news"]) == 1 and r["news_old"] == [] and r["insider_days"] == [] and len(r["insider_days_old"]) == 1 and r["since"] == "2026-12-01"
assert r["since_utc"] == "2026-12-01T06:30:00+00:00" and r["since_bg"] == "01.12 07:30 Берлин" and r["event"] and not r["quiet"]
print("  ✓ DOCU 02.12: 1 ново заглавие, Form 4 — само по-старият (02.11), прагът 01.12 07:30 Берлин")

print("── 4. страницата: без „нищо ново“ в ред с нови заглавия; часовете ──")
def with_rule(day):                                                                                 # РЕАЛНИТЕ редове + прагът на брифа (по график — брифовете до 04.12 не пазят часа си)
    s = FX[day]["news_since"]
    return [{**copy.deepcopy(x), "since_utc": s, "since_src": "schedule", "since_bg": wm.since_berlin(s), "news_old": []} for x in FX[day]["watch"]]
def rows_text(watch, day):
    b = copy.deepcopy(B19); b["date"] = day; b["watch"] = watch                                    # СИНТЕТИЧНО: рамката от 19.10 с датата на брифа
    with contextlib.redirect_stdout(io.StringIO()):
        page = render.render_dashboard(b, publish=False)
    i = page.find("Наблюдавани тикъри · последните")
    sec = page[i:page.find("RS 4 / 12 седм. — ръстът", i)]
    return flat(sec).replace(" .", "."), [flat(x).replace("( ", "(") for x in re.split(r'<(?:details class="wt-item"|div class="wt-row wt-plain")', sec)[1:]]
sec, items = rows_text(with_rule("2026-12-02"), "2026-12-02")
assert "„Ново“ = публикувано или подадено след предишния бриф: 01.12 06:30 UTC (07:30 Берлин — по график; предишният бриф не пази часа си)." in sec
d = next(x for x in items if x.lstrip(" >").startswith("DOCU"))
assert "1 ново заглавие" in d and "нищо ново" not in d and "▸ вече показано · Form 4 до 01.12 07:30 Берлин (1)" in d and "01.12 13:47 UTC" in d
c = next(x for x in items if x.lstrip(" >").startswith("CRBG"))
assert "нищо ново след 01.12 07:30 Берлин" in c and "Form 4: нищо ново" not in c
print(f"  ✓ DOCU 02.12 — «1 ново заглавие», без „нищо ново“; CRBG — «нищо ново след 01.12 07:30 Берлин»")
before = after = 0
for day in FX:
    _, old_items = rows_text(copy.deepcopy(FX[day]["watch"]), day)
    _, new_items = rows_text(with_rule(day), day)
    before += sum(1 for x in old_items if " новини " in x and "нищо ново" in x)
    after += sum(1 for x in new_items if re.search(r"\d+ нов(о|и) заглави", x) and "нищо ново" in x)
assert (before, after) == (41, 0), (before, after)
print(f"  ✓ историята 16.11–04.12 (101 реда): с „N новини“ и „нищо ново“ в един ред — {before} → {after}")
print("\n✅ test_watch_new_rule: всичко мина")

"""
11.12.2026 (пакет 11.12, А4): тихата дупка в карето в 15:05. KLAR (наблюдаван) нямаше ред на 11.12 — нито премаркет цена, нито в „без премаркет“. Причината: KLAR
ИМАШЕ цена ($14.99, +1.6% спрямо $14.76) — под прага ±3% за наблюдаваните, а редовете показват само гапове / пресичания; „без премаркет“ е само за тези без цена.
Като него на 11.12 — 21 от 38 ключови имена (картите, книгите, наблюдаваните): 17 — в „без премаркет“, 21 — с цена, но никъде. Сега — един сив ред:
„С премаркет цена, без събитие в карето: N — наблюдаваните (под ±3%): KLAR +1.6% ($14.99), …; картите и книгите (без пресичане на нивото / стопа): LLY, …“
(и в имейла, но не е повод за имейл сам).

РЕАЛНО: tests/fixtures/preopen_5m_quiet_2026-12-11.json — 5-мин. бари на Yahoo с премаркет (10.12 края на сесията и 11.12 до 09:30 Ню Йорк) за наблюдаваните, LLY и MORN.
СИНТЕТИЧНО (означено): брифът и записът в книгата около тях (картата MORN без нива, записът LLY със стоп далеч под цената); рамката на страницата.
Пускане: python test_preopen_quiet.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib, tempfile, io, contextlib, re, html as _h
import pandas as pd
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_preopen_quiet_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
config.PREOPEN_RECHECK = 0
from src import preopen, render

FX = json.loads((ROOT / "tests" / "fixtures" / "preopen_5m_quiet_2026-12-11.json").read_text(encoding="utf-8"))
def frame(rows):
    df = pd.DataFrame.from_dict(rows, orient="index", columns=["Open", "High", "Low", "Close", "Volume"])
    df.index = pd.to_datetime(df.index, utc=True)
    return df
FR = {t: frame(r) for t, r in FX["bars"].items()}
NOW = pd.Timestamp("2026-12-11 14:05", tz="UTC")                   # 09:05 Ню Йорк — часът на карето
WATCHED = ["DOCU", "ACN", "HONA", "ANT", "KLAR", "TYL"]

print("── 1. РЕАЛНО: KLAR има премаркет цена под прага → не е в гаповете на наблюдаваните, нито в „без премаркет“ ──")
pts, _, _ = preopen.scan(FR, NOW)
k = pts["KLAR"]
assert (round(k["prev_close"], 2), round(k["pm_price"], 2), k["pm_volume"]) == (14.76, 14.99, None), k
assert preopen.watch_gaps(pts, WATCHED) == [] or all(x["ticker"] != "KLAR" for x in preopen.watch_gaps(pts, WATCHED))
miss = preopen.missing_block(list(FR), FR, pts, NOW, important=list(FR))
assert "KLAR" not in miss["tickers"] and {"TYL", "MORN"} <= set(miss["tickers"]), miss["tickers"]
print(f"  ✓ KLAR ${k['prev_close']:.2f} → ${k['pm_price']:.2f} ({(k['pm_price'] / k['prev_close'] - 1) * 100:+.1f}%, обемът на Yahoo — 0); без премаркет: {miss['tickers']}")

print("── 2. quiet_block: наблюдаваните под прага с %; картите и книгите — с цена, без пресичане ──")
q = preopen.quiet_block(pts, WATCHED, WATCHED + ["LLY", "MORN"], shown=set())
assert any(x["ticker"] == "KLAR" and x["gap_pct"] == 1.56 and x["pm_price"] == 14.99 for x in q["watch"]), q
assert "TYL" not in [x["ticker"] for x in q["watch"]] and q["others"] == ["LLY"] and q["n"] == len(q["watch"]) + 1
txt = preopen.quiet_text(q)
assert txt.startswith(f"С премаркет цена, без събитие в карето: {q['n']} — наблюдаваните (под ±3%): ") and "KLAR +1.6% ($14.99)" in txt and txt.endswith("картите и книгите (без пресичане на нивото / стопа): LLY."), txt
q2 = preopen.quiet_block(pts, WATCHED, WATCHED + ["LLY"], shown={"KLAR", "LLY"})
assert "KLAR" not in [x["ticker"] for x in q2["watch"]] and q2["others"] == []
assert preopen.quiet_text({"n": 0}) is None and preopen.quiet_block({}, WATCHED, WATCHED) == {"watch": [], "others": [], "n": 0}
print(f"  ✓ {txt}")

print("── 3. run(): редът в резултата, на страницата и в имейла (СИНТЕТИЧНО: брифът и записът около реалните бари) ──")
brief = {"date": "2026-12-11", "watchlist": [{"ticker": "MORN", "setup": {"kind": "buy_stop", "buy_stop": 999.0}, "status": "watch"}]}
recs = [{"ticker": "LLY", "category": "buystop", "status": "open", "stop_loss": 1.0, "entry_date": "2026-12-03", "fill_date": "2026-12-04"}]
with contextlib.redirect_stdout(io.StringIO()):
    res = preopen.run(NOW, frames5=FR, brief=brief, records=recs, watched=WATCHED, universe=[])
assert res["quiet"]["text"] and "KLAR +1.6% ($14.99)" in res["quiet"]["text"] and "LLY" in res["quiet"]["others"], res.get("quiet")
assert "MORN" not in res["quiet"]["others"] and "TYL" not in res["quiet"]["text"]
mail = re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", preopen.email_html(res))))
assert "без събитие в карето" not in mail and "KLAR" not in mail      # 20.12.2026 (пакет 20.12): подробностите са в одитната страница
assert res["quiet"]["n"] and not preopen.has_news({**res, "gaps": [], "levels": [], "watch": [], "ep_morning": [], "econ": [], "group_moves": None})   # не е повод за имейл сам
b = copy.deepcopy(json.loads((ROOT / "tests" / "fixtures" / "brief_2026-10-19.json").read_text(encoding="utf-8")))
b["preopen"] = res
with contextlib.redirect_stdout(io.StringIO()):
    page = re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", render.render_dashboard(b, publish=False))))
assert res["quiet"]["text"] in page, page[page.find("Преди отварянето"):page.find("Преди отварянето") + 1500]
print(f"  ✓ карето: «{res['quiet']['text'][:110]}…»; имейлът — същият ред")
print("\n✅ test_preopen_quiet: всичко мина")

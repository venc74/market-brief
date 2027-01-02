"""
04.12.2026 (пакет 30.11–04.12, А1в): карето в 15:05 обновява новините и Топ темите — без AI (в options_record.yml няма ключ за модела; заглавията са дословни, без превод).
На 03.12 сутрешният бриф нямаше нито дума за изявлението за post-quantum криптиране, а карето в 15:05 не теглеше новини.

РЕАЛНО: tests/fixtures/preopen_news_2026-12-03.json — извадка от брифа на 03.12 (прозорецът, сутрешните теми, тикърите и имената, които чете priority_entries), тикърите на живите
записи в книгите и наблюдаваните (04.12); tests/fixtures/group_moves_2026-12-03.json — пулът на 03.12 (сутрешният) и на 04.12 (заглавията 03.12 06:30 – 04.12 06:35 UTC);
tests/fixtures/brief_2026-10-19.json — рамката за страницата.
СИНТЕТИЧНО (означено): в т. 2 прозорецът е изкуствен (03.12 14:05 – 04.12 06:35 UTC вместо 06:35 – 14:05) — заглавията са реални, но в 15:05 на 03.12 те още не са били излезли;
поставянето на карето в рамката от 19.10; провалът на тегленето.
Пускане: python run_tests.py test_preopen_news
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, re, io, contextlib, pathlib, tempfile, html as _h
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_pnews_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
import pandas as pd
from src import preopen, render, group_moves as gm

FX = json.loads((ROOT / "tests" / "fixtures" / "group_moves_2026-12-03.json").read_text(encoding="utf-8"))
NF = json.loads((ROOT / "tests" / "fixtures" / "preopen_news_2026-12-03.json").read_text(encoding="utf-8"))
B03 = {**NF["brief_0312"], "news_diag": {"pool": FX["pool_0312"]}}
BOOKS = [{"ticker": t} for t in NF["books"]]
asked = []


def gather(since):
    asked.append(since)
    return {"items": FX["pool_0412"], "window": {"dead": [], "front_dead": []}}


print("── 1. РЕАЛНО 03.12 в 15:05 Берлин: новите заглавия след сутрешния бриф, темите наново ──")
nr = preopen.news_refresh(B03, pd.Timestamp("2026-12-03T14:05Z"), records=BOOKS, watched=NF["watched"], gather=gather)
assert str(asked[-1]) == "2026-12-03 06:34:48+00:00" and nr["since"] == "2026-12-03T06:34Z", (asked[-1], nr["since"])     # краят на сутрешния прозорец: 02.12 06:30 + 24.08 ч
assert nr["n_new"] == 9 and nr["by_source"] == {"AP Business": 7, "CNBC": 2}, (nr["n_new"], nr["by_source"])
assert [t["key"] for t in nr["themes"]] == ["Nvidia", "China–Kim–North", "Warren–Buffett–Berkshire"] and not any(t["new_theme"] for t in nr["themes"])
assert nr["ours"] == [] and len(nr["items"]) == 9 and all("06:34Z" < x[1] <= "2026-12-03T14:05Z" for x in nr["items"])
ln = preopen.news_refresh_lines(nr)
assert ln == ["Новините след сутрешния бриф (от 03.12 06:34 UTC): 9 нови заглавия (AP Business 7, CNBC 2). Дословно, без превод — обновяването в 15:05 е без AI."], ln
print(f"  ✓ {ln[0]}")
print("    (в записания пул на 04.12 Reuters и CNBC започват след 12:38Z / 10:51Z — пулът е 100 от 214; от 04.12 се пазят всички заглавия, news_diag[\"raw\"])")

print("── 2. РЕАЛНИ заглавия, ИЗКУСТВЕН прозорец (03.12 14:05 – 04.12 06:35 UTC): ANT и темата Anthropic ──")
b2 = {**B03, "news_window": {"since": "2026-12-02T14:05:00+00:00", "hours": 24}}
nr2 = preopen.news_refresh(b2, pd.Timestamp("2026-12-04T06:35Z"), records=BOOKS, watched=NF["watched"], gather=gather)
assert nr2["n_new"] == 91, nr2["n_new"]
th = {t["key"]: t for t in nr2["themes"]}
assert th["Anthropic"]["new_theme"] and th["Anthropic"]["n_new"] == 6 and not th["Huang–Jensen–Nvidia–Senate"]["new_theme"], [(t["key"], t["new_theme"]) for t in nr2["themes"]]
ours = [(x["tickers"], x["title"]) for x in nr2["ours"]]
assert all(t == ["ANT"] for t, _ in ours) and len(ours) == 6 and ("ANT", "OpenAI and Anthropic disclosures triggered US encryption warning") in [(t[0], x) for t, x in ours], ours
print(f"  ✓ ANT: {len(ours)} заглавия (FT „OpenAI and Anthropic disclosures triggered US encryption warning“); тема „Anthropic“ — нова, 6 заглавия")

print("── 2б. тикърите в карето: „наш“ — както сутринта (СИНТЕТИЧНО: сутрешна новина с ANF и наблюдаван ANT) ──")
from src import company_tickers as _ct
_seen = {}
_orig = _ct.annotate_brief
_ct.annotate_brief = lambda *a, **k: (_seen.update(k), {"rows": 0})[1]
try:
    preopen.news_refresh({**b2, "news": [{"headline": "x", "ours": ["ANF"]}], "watch": [{"ticker": "ANT"}]}, pd.Timestamp("2026-12-04T06:35Z"), records=BOOKS,
                         watched=NF["watched"], gather=gather)
finally:
    _ct.annotate_brief = _orig
assert config.ENABLE_COMPANY_TICKERS and _seen.get("ours_extra") == {"ANF", "ANT"}, _seen.get("ours_extra")
print("  ✓ ours_extra = сутрешните новини (ANF) + наблюдаваните (ANT)")

print("── 3. страницата: редът „Топ теми“ — обновени в 15:05; в карето — новините и заглавията за нашите тикъри (СИНТЕТИЧНО: рамката от 19.10) ──")
B = json.loads((ROOT / "tests" / "fixtures" / "brief_2026-10-19.json").read_text(encoding="utf-8"))
br = copy.deepcopy(B)
br["top_themes"] = NF["brief_0312"]["top_themes"]
mv = dict(FX["pm"]["2026-12-03"]); spy = mv.pop("SPY")
br["preopen"] = {"date": "2026-12-03", "time_ny": "09:05", "time_berlin": "15:05", "ok": True, "gaps": [], "levels": [], "watch": [], "notes": [], "news": nr2,
                 "group_moves": gm.build(mv, "pm", spy=spy, industry=FX["industry"], universe=FX["universe"], pool=FX["pool_0312"] + nr2["items"], names=FX["names"], day="2026-12-03")}
with contextlib.redirect_stdout(io.StringIO()):
    page = render.render_dashboard(br, publish=False)
txt = re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", page)))
assert "Топ теми · обновени в 15:05 Берлин (с новите заглавия след сутрешния бриф)" in txt
assert "„Anthropic secures Nasdaq 100 spot after volatile post-IPO ride - Reuters“" in txt and "нова от сутринта" in txt and "+9 след сутринта" in txt
assert "Нови заглавия за нашите тикъри · 6" in txt and "ANT „OpenAI and Anthropic disclosures triggered US encryption warning“ — Financial Times, 04.12 00:15 UTC" in txt
assert "Новините след сутрешния бриф (от 03.12 14:05 UTC): 91 нови заглавия" in txt
print("  ✓ темите горе — обновени; в карето — 91 нови заглавия и 6 за ANT")
br0 = copy.deepcopy(B); br0["top_themes"] = NF["brief_0312"]["top_themes"]
with contextlib.redirect_stdout(io.StringIO()):
    p0 = render.render_dashboard(br0, publish=False)
t0 = re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", p0)))
assert "обновени в" not in t0 and "след сутринта" not in t0 and "Takeaways from a combative" not in t0
print("  ✓ сутрешният бриф (без карето) — темите както досега")

print("── 4. имейлът в 15:05: груповото движение е повод; новините — вътре, но сами не са ──")
res = dict(br["preopen"])
assert preopen.has_news(res) and not preopen.has_news({**res, "group_moves": {"rows": []}})
mail = re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", preopen.email_html(res))))
assert "Движение на деня: Киберсигурност — 8 от 15 имена" in mail and "Нови заглавия за нашите тикъри" in mail and "Топ темите сега" not in mail
assert "ANT Anthropic hits record high as post-IPO slump fades · Reuters Business" in mail          # 20.12.2026: без опашката и часа
print("  ✓ имейлът: движението, темите, заглавията за ANT")

print("── 5. провал на тегленето → ред „не се провериха“, не тишина (СИНТЕТИЧНО) ──")
def boom(since):
    raise TimeoutError("feeds")
with contextlib.redirect_stdout(io.StringIO()):
    nr5 = preopen.news_refresh(B03, pd.Timestamp("2026-12-03T14:05Z"), gather=boom)
assert nr5["error"] == "TimeoutError" and preopen.news_refresh_lines(nr5) == ["Новините след сутрешния бриф не се провериха (TimeoutError) — празното НЕ значи, че няма."]
assert render.themes_now({"top_themes": [1], "preopen": {"news": nr5}}) == ([1], None)
assert preopen.morning_end({}) is None
nr6 = preopen.news_refresh({}, pd.Timestamp("2026-12-03T14:05Z"), gather=lambda s: (asked.append(s), {"items": []})[1])
assert str(asked[-1]) == "2026-12-03 05:05:00+00:00" and nr6["n_new"] == 0                   # без прозорец на сутрешния бриф — последните 9 часа
print("  ✓ провал → ред; без сутрешен прозорец — последните 9 ч")

print("── 6. preopen.run: новините преди груповото движение — заглавията им отиват под реда ──")
with contextlib.redirect_stdout(io.StringIO()):
    r6 = preopen.run(pd.Timestamp("2026-12-03T14:05Z").to_pydatetime(), brief=B03, universe=["AAPL"], frames5={}, industry=FX["industry"],
                     news_fn=lambda b, n: {"items": [["CNBC", "2026-12-03T13:00Z", "Cyber stocks extend rally as CrowdStrike, Palo Alto gain"]], "ours": [], "themes": []})
assert r6["news"]["items"][0][2].startswith("Cyber stocks") and r6["group_moves"]["rows"] == []     # без бари — без ред; новините — записани
print("  ✓ res['news'] се записва; пулът на груповото движение = сутрешният + новите")
print("\n✅ test_preopen_news: всичко мина")

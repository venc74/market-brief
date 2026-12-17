"""
17.12.2026 (пакет 17.12, Г3): страница с котировка не е новина — „Warner Music Group Corp. (WA4.MU) | Stock Price & Latest News - Reuters“ беше сред
значимите новини на 14.12 (Google News връща страницата на Reuters с котировката). Филтър по формата на заглавието — още при четенето на фийда.
РЕАЛНО: tests/fixtures/quote_page_wmg_2026-12-14.json (елементът от брифа), tests/fixtures/news_rss_reuters_gnews_2026-10-29.xml (фийдът на Google News),
tests/fixtures/themes_pool_2026-12-14.json (412 заглавия — нито едно не е хванато). СИНТЕТИЧНО (означено): заглавието на WMG, вмъкнато във фийда от 29.10.
Пускане: python test_quote_page.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib, datetime as dt, email.utils as eu
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
from src import news_aggregator as na
FX = json.loads((ROOT / "tests" / "fixtures" / "quote_page_wmg_2026-12-14.json").read_text(encoding="utf-8"))["item"]
POOL = json.loads((ROOT / "tests" / "fixtures" / "themes_pool_2026-12-14.json").read_text(encoding="utf-8"))["raw"]
assert na.is_quote_page(FX["headline"])
assert [x[2] for x in POOL if na.is_quote_page(x[2])] == [FX["headline"]]          # в пула на 14.12 — само тя
for t in ("Corebridge Financial (CRBG) Stock Price Trails Q3 Earnings Rebound", "Prediction: This Will Be Anthropic's Stock Price by the End of 2027",
          "Coherent (COHR) Stock Price Falls Despite Strong Q1 Earnings", "Is IBM Stock Priced Right Against Its Peers?"):        # РЕАЛНИ заглавия от брифовете — новини
    assert not na.is_quote_page(t), t
xml = (ROOT / "tests" / "fixtures" / "news_rss_reuters_gnews_2026-10-29.xml").read_text(encoding="utf-8")
now = eu.format_datetime(dt.datetime.now(dt.timezone.utc))
xml = xml.replace("<item>", f"<item><title>{FX['headline'].replace('&', '&amp;')}</title><link>https://news.google.com/x</link><pubDate>{now}</pubDate></item><item>", 1)
xml = xml.replace("<lastBuildDate>", "<lastBuildDate>", 1)


class _R:
    status_code = 200
    content = xml.encode("utf-8")
    text = xml


na.requests.get = lambda *a, **k: _R()
got = na._fetch_rss("https://news.google.com/rss/search?q=x", "Reuters Business", hours=24 * 3650, limit=50)
assert not any("Stock Price & Latest News" in g["title"] for g in got) and got
assert na.LAST_QUOTE_PAGES and na.LAST_QUOTE_PAGES[-1]["title"] == FX["headline"]
print(f"  ✓ фийдът: {len(got)} заглавия, страницата с котировката на WMG — махната")
print("ВСИЧКО МИНА")

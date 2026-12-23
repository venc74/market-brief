"""
23.12.2026 (пакет 23.12-б, т. 6): имейлът в 15:05 — „Нови заглавия за нашите тикъри“ само за наблюдаваните и днешните карти (както late_news на главната, Г5,
и news_books_only сутринта, В3); тикър само от книгите — сив ред „1 заглавие — за тикъри само от книгите (AAPL): само в одитната страница.“, в одита — цялото.
23.12: „Here are Wednesday's biggest analyst calls: Apple, …“ (AAPL — книга) беше в имейла.

РЕАЛНО: tests/fixtures/preopen_ours_2026-12-23.json (news.ours от карето в 15:05 и наблюдаваните), tests/fixtures/recompute_main_2026-12-23.json.gz (картите
от преизчисления бриф), tests/fixtures/preopen_box_2026-12-21.json (карето — за имейла). СИНТЕТИЧНО (означено): заглавие за REGN.
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, gzip, pathlib

ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from src import main_page as mp, preopen  # noqa: E402

FX = json.loads((ROOT / "tests" / "fixtures" / "preopen_ours_2026-12-23.json").read_text(encoding="utf-8"))
PM = json.loads(gzip.decompress((ROOT / "tests" / "fixtures" / "recompute_main_2026-12-23.json.gz").read_bytes()))["recomputed"]
brief = {**PM, "watch": FX["watch"]}
keep = mp.ours_keep(brief)
assert keep == sorted({"KLAR", "BLSH", "6324.T", "2049.TW", "6481.T"} | mp.card_tickers(brief)) and "AAPL" not in keep and "REGN" in keep, keep
assert mp.ours_keep(None) is None

show, nb = mp.ours_split(FX["news_ours"], keep)
assert show == [] and nb == {"skip": [FX["news_ours"][0]["title"]], "tickers": ["AAPL"]}, (show, nb)
assert mp.books_only_note(nb) == "1 заглавие — за тикъри само от книгите (AAPL): само в одитната страница."
assert mp.ours_split(FX["news_ours"], None)[0] == FX["news_ours"]                         # без бриф — както до 23.12
regn = {"title": "Regeneron wins approval", "source": "Reuters", "tickers": ["REGN"]}          # СИНТЕТИЧНО
assert mp.ours_split(FX["news_ours"] + [regn], keep)[0] == [regn]

box = json.loads((ROOT / "tests" / "fixtures" / "preopen_box_2026-12-21.json").read_text(encoding="utf-8"))
h = preopen.email_html({**box, "news": {"ours": FX["news_ours"]}, "ours_keep": keep})
assert "biggest analyst calls" not in h and "Нови заглавия за нашите тикъри" not in h and "1 заглавие — за тикъри само от книгите (AAPL): само в одитната страница." in h
h2 = preopen.email_html({**box, "news": {"ours": FX["news_ours"] + [regn]}, "ours_keep": keep})
assert "Нови заглавия за нашите тикъри" in h2 and "Regeneron wins approval" in h2 and "biggest analyst calls" not in h2
h3 = preopen.email_html({**box, "news": {"ours": FX["news_ours"]}})                            # стар резултат без ours_keep — както досега
assert "biggest analyst calls" in h3
src = (ROOT / "src" / "preopen.py").read_text(encoding="utf-8")
assert 'res["ours_keep"] = _mpg.ours_keep(brief)' in src
print("test_preopen_ours_books: OK — AAPL (само книга) не е в имейла в 15:05; сив ред; наблюдаваните и картите остават")

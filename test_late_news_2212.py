"""
22.12.2026 (пакет 22.12, Г5): под „Наблюдавани“ на главната — само наблюдаваните и днешните карти; тикър само от книгите (AAPL на 21 и 22.12) — само в одита.

РЕАЛНО: tests/fixtures/late_news_2026-12-22.json — частите на брифа от 22.12 (наблюдаваните, картите) и news.ours от карето в 15:05 (AAPL — от книгата).
СИНТЕТИЧНО (означено): по едно заглавие за картата WELL и за наблюдавания BLSH (за да се види, че те остават).
Без мрежа, без data/. Пускане: python test_late_news_2212.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
from src import main_page

FX = json.loads((ROOT / "tests" / "fixtures" / "late_news_2026-12-22.json").read_text(encoding="utf-8"))
b = copy.deepcopy(FX["brief"])
b["preopen"] = {"news": {"ours": FX["ours"]}}
assert [x["tickers"] for x in FX["ours"]] == [["AAPL"]], FX["ours"]
cards = main_page.card_tickers(b)
print("── РЕАЛНО 22.12: картите", sorted(cards), "· заглавие след 15:05 за", FX["ours"][0]["tickers"], "──")
assert {"CSCO", "LYV", "WELL"} <= cards and "AAPL" not in cards
ln = main_page.late_news(b)
assert ln["by"] == {} and ln["other"] == [], ln
print("  ✓ AAPL (само от книгата) — не е на главната; до 22.12: „AAPL · след 15:05 · 2026 was a big year for Apple …“ под таблицата")
b["preopen"]["news"]["ours"] = FX["ours"] + [{"tickers": ["WELL"], "title": "Welltower raises guidance", "source": "Reuters Business"},
                                             {"tickers": ["BLSH", "AAPL"], "title": "Bullish and Apple sign payments pact", "source": "CNBC"}]
ln = main_page.late_news(b)
assert [x["tickers"] for x in ln["other"]] == [["WELL"]] and list(ln["by"]) == ["BLSH"], ln
print("  ✓ СИНТЕТИЧНО: картата WELL — под таблицата; BLSH — под тикъра си; AAPL в общото заглавие — изпуснат")
b2 = copy.deepcopy(b); b2["watchlist"] = "счупено"
assert main_page.card_tickers(b2) == set() or isinstance(main_page.card_tickers(b2), set)
print("OK")

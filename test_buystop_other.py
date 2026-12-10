"""
10.12.2026 (пакет 10.12, Б1): обобщението на buy-stop книгата — „Записани: 30“, а сборът на статусите на реда — 29 (и 26/25, 29/28 по-рано). Липсващият: ROKU 20.10 със статус
„deal_closed“ (сделката приключи — записът е извън статистиката, 09.11). Сега редът го казва: „· приключила сделка — извън статистиката 1 (ROKU 20.10)“ (backtest.other_statuses).

РЕАЛНО: tests/fixtures/buystop_book_2026-12-10.json — всички записи на buy-stop книгата към 10.12; brief_2026-10-19.json — рамката на страницата.
Пускане: python test_buystop_other.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib, tempfile, io, contextlib, re, html as _h
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_bs_other_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import backtest, render

FX = json.loads((ROOT / "tests" / "fixtures" / "buystop_book_2026-12-10.json").read_text(encoding="utf-8"))["records"]
B19 = json.loads((ROOT / "tests" / "fixtures" / "brief_2026-10-19.json").read_text(encoding="utf-8"))
flat = lambda s: re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", s)))
path = config.DATA_DIR / "backtest_tracker.json"
path.write_text(json.dumps(FX, ensure_ascii=False), encoding="utf-8")
backtest._TRACKER_PATH = path

print("── 1. РЕАЛНО: 30 записа, сборът на реда — 29; липсващият — ROKU 20.10 (deal_closed) ──")
bs = backtest.get_buystop_summary()
shown = bs["pending"] + bs["open"] + bs["closed"] + bs["not_triggered"] + bs["skipped"]
assert (bs["records"], shown) == (30, 29), (bs["records"], shown)
assert bs["other"] == [{"status": "deal_closed", "label": "приключила сделка — извън статистиката", "n": 1, "tickers": ["ROKU 20.10"]}]
assert shown + sum(o["n"] for o in bs["other"]) == bs["records"]
print(f"  ✓ {shown} + {bs['other'][0]['n']} (ROKU 20.10) = {bs['records']}")

print("── 2. Страницата (СИНТЕТИЧНО: рамката на брифа от 19.10) ──")
b = copy.deepcopy(B19)
b["backtest"] = {**(b.get("backtest") or {}), "buystop": bs}
with contextlib.redirect_stdout(io.StringIO()):
    page = flat(render.render_dashboard(b, publish=False))
assert "· приключила сделка — извън статистиката 1 (ROKU 20.10)" in page, page[page.find("Записани: 30"):page.find("Записани: 30") + 400]
print("  ✓ «· приключила сделка — извън статистиката 1 (ROKU 20.10)»")
print("\n✅ test_buystop_other: всичко мина")

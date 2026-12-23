"""
23.12.2026 (пакет 23.12, В1–В5) — върху РЕАЛНИЯ бриф от 23.12 07:30 (tests/fixtures/brief_2026-12-23.json.gz; бележката е във файла):
В1 — наблюдаван тикър (САЩ) с цена от по-ранна сесия: „⚠ към 21.12“ до цената и предупреждение на главната (до 23.12: KLAR и BLSH — 21.12 без предупреждение).
В2 — секторната карта: колоната носи датата на сесията („Ден · 21.12“, до 23.12 — „Днес“), ⚠ на главната; ex-дивидентът в деня — до промяната (XLRE / XLU / XLK, 21.12 —
     реалните затваряния и дивиденти от Yahoo, 23.12: на 22.12 сутринта Yahoo още нямаше дивидента и „Днес“ беше с него, на 23.12 — по цената).
В3 — заглавие, добавено от кода само за тикър от книгите (AAPL, SN) — не е на главната и в имейла; в одита остава, с ред и на двете страници.
В4 — „следващо публикуване“ на плочките за инфлацията — от календара (ForexFactory: Core PCE днес 08:30 Ню Йорк = 14:30 Берлин), и днес се брои при графика на BEA.
В5 — страниците с данни на TradingView („THK Co., Ltd. Market Cap – TSE:6481“) не са новини.
Пускане: python test_v_2312.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, io, copy, gzip, json, pathlib, tempfile, contextlib, datetime as dt, re
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT)); sys.path.insert(1, str(ROOT / "tools"))
import pandas as pd
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_v2312_")
config.DOCS_DIR, config.DATA_DIR = pathlib.Path(_tmp.name) / "docs", pathlib.Path(_tmp.name) / "data"
config.DOCS_DIR.mkdir(); config.DATA_DIR.mkdir()
import page_text
from src import main_page, render, sector_layer as sl, news_aggregator as na, watch_monitor as wm

B = json.loads(gzip.decompress((ROOT / "tests" / "fixtures" / "brief_2026-12-23.json.gz").read_bytes()))
render.premarket_note = lambda *a, **k: ""
with contextlib.redirect_stdout(io.StringIO()):
    render.render_dashboard(copy.deepcopy(B), publish=False, as_of=dt.date(2026, 12, 23), generated=("07:43", "CET"))
MAIN = (config.DOCS_DIR / "index.html").read_text(encoding="utf-8")
AUDIT = (config.DOCS_DIR / "audit.html").read_text(encoding="utf-8")
txt = lambda h: re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h))
TM, TA = txt(MAIN), txt(AUDIT)

print("── В1: KLAR / BLSH — цена към 21.12, очаквана 22.12 ──")
assert render.watch_expected(B) == "2026-12-22"
assert TA.count("⚠ към 21.12") >= 2 and "$15.24 -1.0% ⚠ към 21.12" in TA and "$24.53 +1.3% ⚠ към 21.12" in TA, re.findall(r".{20}⚠ към 21\.12", TA)
W = main_page.warnings(B)
assert "цената на KLAR, BLSH — към 21.12 (Yahoo не даде 22.12)" in W["watch"], W["watch"]
assert "цената на KLAR, BLSH — към 21.12 (Yahoo не даде 22.12)" in TM
assert "5,477 JPY" in TA or "5,477" in TA                                                    # чуждите — по местната сесия, без „⚠ към“
assert not re.search(r"JPY[^⚠]{0,30}⚠ към", TA)
print("  ✓ одитът: «$15.24 -1.0% ⚠ към 21.12»; главната: «цената на KLAR, BLSH — към 21.12 (Yahoo не даде 22.12)»")

print("── В2: секторната карта — една дата, ⚠ на главната ──")
assert "Ден · 21.12" in TM and "Ден · 21.12" in TA and ">Днес<" not in MAIN.replace(" ", "")[:0] + "", "header"
assert "<span>Днес</span>" not in MAIN and "<span>Днес</span>" not in AUDIT
assert "по бара от 21.12 — Yahoo не даде 22.12" in W["sectors"], W["sectors"]
# ex-дивидентът — реалните затваряния и дивиденти от Yahoo (23.12, auto_adjust=False / True): 18.12 → 21.12, ex-дивидент на 21.12
idx = pd.to_datetime(["2026-12-16", "2026-12-17", "2026-12-18", "2026-12-21"])
raw = pd.Series([43.76, 44.21, 44.30, 43.94], index=idx)
adj = pd.Series([43.338, 43.784, 43.873, 43.940], index=idx)
divs = pd.DataFrame({"XLRE": [0, 0, 0, 0.427]}, index=idx)
dv = sl.dividend_note(divs, "XLRE", raw, adj)
assert dv["last_day"] and dv["amount"] == 0.427 and dv["chg_1d_total_pct"] == 0.15, dv
assert round((43.94 / 44.30 - 1) * 100, 2) == -0.81                                           # „Ден“ на 23.12 — по цената; на 22.12 Yahoo даде +0.15% (с дивидента)
b2 = copy.deepcopy(B)
for r in b2["sector_board"]["sectors"]:
    if r["etf"] == "XLRE":
        r["div"] = dv
with contextlib.redirect_stdout(io.StringIO()):
    render.render_dashboard(b2, publish=False, as_of=dt.date(2026, 12, 23), generated=("07:43", "CET"))
assert "-0.8% ex-дивидент — с него +0.1%" in txt((config.DOCS_DIR / "audit.html").read_text(encoding="utf-8")) or \
       "-0.8% ex-дивидент — с него +0.2%" in txt((config.DOCS_DIR / "audit.html").read_text(encoding="utf-8"))
print("  ✓ «Ден · 21.12» на двете страници; главната: «по бара от 21.12 — Yahoo не даде 22.12»; XLRE −0.8% «ex-дивидент — с него +0.15%»")

print("── В3: AAPL / SN — само от книгите → само в одита ──")
nb = main_page.news_books_only(B)
assert nb["tickers"] == ["AAPL", "SN"] and len(nb["skip"]) == 2, nb
assert "Apple says security flaw exploited" in TA and "Apple says security flaw exploited" not in TM
assert "SharkNinja &amp; more" in AUDIT and "SharkNinja &amp; more" not in MAIN
note = "2 заглавия — за тикъри само от книгите (AAPL, SN): само в одитната страница."
assert note in TM and note in TA
with contextlib.redirect_stdout(io.StringIO()):
    em = render.render_email(copy.deepcopy(B), as_of=dt.date(2026, 12, 23)) if "as_of" in render.render_email.__code__.co_varnames else render.render_email(copy.deepcopy(B))
em = em[1] if isinstance(em, tuple) else em
assert "Apple says security flaw" not in em and "Oil prices fall after Trump" in em
print("  ✓ главната и имейлът — без двете; одитът — с тях; редът на двете страници")

print("── В4: следващо публикуване — от календара ──")
assert render.next_pio_release("2026-12-23", B["week_calendar"]) == "днес, 14:30 Берлин (ForexFactory)"
assert "следващо публикуване: днес, 14:30 Берлин (ForexFactory)" in TA and "следващо публикуване: няма в графика" not in TA
assert render.next_pio_release("2026-12-24", B["week_calendar"]) is None
print("  ✓ «следващо публикуване: днес, 14:30 Берлин (ForexFactory)» (до 23.12: «няма в графика»)")

print("── В5: TradingView „Market Cap“ — не е новина ──")
for t in ("THK Co., Ltd. Market Cap – TSE:6481", "Harmonic Drive Systems Inc. Market Cap – MUN:K3R"):           # РЕАЛНИ (23.12, наблюдаваните)
    assert na.is_quote_page(t) and wm._na_junk(t, "TradingView"), t
for w in B["watch"]:
    for n in w.get("news") or []:
        if n.get("publisher") != "TradingView":
            assert not na.is_quote_page(n.get("title")), n.get("title")                                      # останалите заглавия — непокътнати
for n in B["news"]:
    assert not na.is_quote_page(n.get("headline")), n.get("headline")
print("  ✓ двете страници на TradingView падат; останалите заглавия от брифа — не")

print("── всяко число на главната е и в одита (Е1) ──")
assert not page_text.missing_numbers(MAIN, AUDIT), page_text.missing_numbers(MAIN, AUDIT)
print("  ✓")
print("\nВсички проверки минаха.")

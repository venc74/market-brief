"""
22.12.2026 (пакет 22.12, Е1): всяко число на главната е и в одитната от същото пускане (tools/page_text.missing_numbers; методиката „какво измерва“ —
праговете от config.py — не се брои). Знакът минус (− / -), водещият плюс и разделителят на хилядите не са разлика; закръглянето е.

Намерено и поправено (реално): плочките — VIX TS „0.75“ при „0.746“ в одита, breadth „38%“ при „38.5%“, SOFR „+3 б.п.“ при „+3.0 б.п.“, IEI/HYG „1.504“ при
„1.5035“ (30.11); „Тренд без ръст“ — цената и спрямо pivot ги нямаше в одита (WELL, CPAY, WMG, USFD); „Нощта“ — приходите на MU „$63.6 млрд“ при „$63.61 млрд“
(18.12); „На радара“ — причината от главната без книгите („EXPD — широк стоп · 12.3%“, 01.12) я нямаше в одита; паднал подбор на новините (23.11) — прозорецът
и „Към подбора: 300 от 346 …“ бяха само на главната.
РЕАЛНО: tests/fixtures/page_before_split_2026-11-23 / 12-01 / 12-16 / 12-18.json.gz (брифовете и каретата в 15:05). СИНТЕТИЧНО (означено): входовете на missing_numbers.
Без мрежа, без data/. Пускане: python test_main_numbers_2212.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, io, copy, gzip, json, pathlib, tempfile, contextlib, datetime as dt
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT)); sys.path.insert(1, str(ROOT / "tools"))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_mainnum_")
config.DOCS_DIR, config.DATA_DIR = pathlib.Path(_tmp.name) / "docs", pathlib.Path(_tmp.name) / "data"
config.DOCS_DIR.mkdir(); config.DATA_DIR.mkdir()
import page_text
from src import main_page, render
render.premarket_note = lambda *a, **k: ""
doc = lambda name: (config.DOCS_DIR / name).read_text(encoding="utf-8")

print("── 1. проверката (СИНТЕТИЧНО) ──")
mp = lambda main, aud: page_text.missing_numbers(f"<body>{main}</body>", f"<body>{aud}</body>")
assert mp("<p>VIX TS 0.75</p>", "<p>VIX TS 0.746</p>") == {"0.75": "VIX TS 0.75"}
assert mp("<p>долар −0.19%</p><p>$5 815 млрд</p><p>2Y/10Y +0.16%</p>", "<p>долар -0.19%</p><p>$5,815 млрд</p><p>2Y/10Y 0.16% (нормален)</p>") == {}
assert mp('<details class="mp-how"><summary>какво измерва</summary><div class="mp-method">RS рейтинг ≥ 70</div></details><p>38.5%</p>', "<p>38.5%</p>") == {}
assert mp("<p>Към подбора: 300 от 346</p>", "<p>Към подбора: 300 от 345</p>") == {"346": "Към подбора: 300 от 346"}
print("  ✓ закръгляне и липсващо число — хванати; минус, плюс, хиляди и методиката — не са разлика")

print("── 2. плочките — точността на одита ──")
tv = main_page.tile_value
assert tv({"name": "VIX Term Structure", "value": 0.746}) == "0.746" and tv({"name": "VIX Term Structure", "value": 1.0}) == "1.0"
assert tv({"name": "Market Breadth (% над 40dMA)", "value": 38.5}) == "38.5%" and tv({"name": "SOFR − IORB (финансиране)", "value": 3.0}) == "+3.0 б.п."
assert tv({"name": "IEI/HYG (Credit Spread)", "value": 1.5035}) == "1.5035"
print("  ✓ 0.746 · 1.0 · 38.5% · +3.0 б.п. · 1.5035 (РЕАЛНИ стойности от 22.12, 07.12, 30.11)")

print("── 3. РЕАЛНО: 4 дни × 07:30 и 15:05 — нито едно число само на главната ──")
for d in ("2026-11-23", "2026-12-01", "2026-12-16", "2026-12-18"):
    FX = json.loads(gzip.decompress((ROOT / "tests" / "fixtures" / f"page_before_split_{d}.json.gz").read_bytes()))
    for when, box in (("07:30", False), ("15:05", True)):
        b = copy.deepcopy(FX["brief"])
        if box:
            b["preopen"] = copy.deepcopy(FX["preopen"])
        with contextlib.redirect_stdout(io.StringIO()):
            render.render_dashboard(b, publish=False, as_of=dt.date.fromisoformat(d), generated=("07:43", "CET"))
        idx, aud = doc("index.html"), doc("audit.html")
        miss = page_text.missing_numbers(idx, aud)
        assert not miss, (d, when, list(miss.items())[:6])
        al = page_text.lines(aud)
        if d == "2026-11-23":
            assert any(x.startswith("Към подбора: 300 от 346 заглавия") for x in al), "паднал подбор — и в одита"
            assert "| Тикър | Цена | Спрямо pivot | Състояние | EPS | Защо е тук" in al and any(x.startswith("| USFD · US Foods | $107.35 | -4.6% |") for x in al)
        if d == "2026-12-01":
            assert any(x.startswith("Днешният сетъп без позицията в книгите") and "EXPD — широк стоп · 12.3%" in x for x in al)
        if d == "2026-12-18" and not box:
            assert any("приходи $63.61 млрд" in x for x in page_text.lines(idx)) and any(x.startswith("| WELL · Welltower") and "$254.45" in x for x in al)
        print(f"  ✓ {d} {when}: числата на главната ({len(page_text.numbers(page_text.lines(page_text.without_method(idx))))} различни) — всички и в одита")
print("OK")

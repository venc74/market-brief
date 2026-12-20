"""
20.12.2026 (пакет 20.12): сутрешният имейл — от данните на главната страница (main_page.for_template): причините за режима кратко, уредите без данни — кратко предупреждение,
новите карти с ниво и стоп; радарът, излезлите и книгите — само в одитната страница. До 20.12 тестът пазеше стария имейл (точки на уредите, Watchlist с нивата — 16.10.2026, т. 8).

РЕАЛНО: tests/fixtures/brief_2026-09-08.json (4 скрити индикатора: Fed Net Liquidity, MOVE, VIX Term Structure, IEI/HYG), brief_2026-10-16.json (ZBRA buy-stop $390.80, стоп
$360.30, отчет 03.11; EXPD Action), brief_2026-10-14.json и brief_2026-10-15.json (EXPD — задействан, компактен ред). Брифовете са отпреди „Нови днес“ → излизат всички карти
с предупреждение. Без СИНТЕТИЧНИ входове.
Пускане: python test_email_watchlist.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, re, json, pathlib, tempfile, html as htmllib
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_email_")
config.DOCS_DIR, config.DATA_DIR = pathlib.Path(_tmp.name) / "docs", pathlib.Path(_tmp.name) / "data"
config.DOCS_DIR.mkdir(); config.DATA_DIR.mkdir()
from src import render

B = {d: json.loads((ROOT / "tests" / "fixtures" / f"brief_{d}.json").read_text(encoding="utf-8")) for d in ("2026-09-08", "2026-10-14", "2026-10-15", "2026-10-16")}
flat = lambda h: re.sub(r"\s+", " ", htmllib.unescape(re.sub(r"<[^>]+>", " ", h)))

print("── (а) уредите без данни (РЕАЛНИЯТ бриф от 08.09) ──")
ind = B["2026-09-08"]["thermometer"]["indicators"]
assert [i["name"] for i in ind if i.get("hide")] == ["Fed Net Liquidity", "MOVE (Bond Vol)", "VIX Term Structure", "IEI/HYG (Credit Spread)"]
e, e16 = flat(render.render_email(B["2026-09-08"])), flat(render.render_email(B["2026-10-16"]))
assert "⚠ без данни днес: Fed Net Liquidity, MOVE, VIX Term Structure, IEI/HYG" in e and "без данни днес" not in e16
print("  ✓ 08.09: «⚠ без данни днес: Fed Net Liquidity, MOVE, VIX Term Structure, IEI/HYG»; 16.10 (без скрити) — нищо")

print("── (б) картите (РЕАЛНИТЕ брифове от 14–16.10) ──")
new = e16[e16.index("Нови сетъпи днес"):]
assert "ZBRA · Zebra Technologies" in new and "чака пробив — аларма над $390.80 — вход само с обем · стоп $360.30" in new and "⚠ Отчет на 03.11 (след 12 сесии)" in new
assert "EXPD · Expeditors International" in new and "купува се днес" in new and "не се знае кое е ново днес" in new
assert not any(x in new for x in ("HUM", "PSX", "EBAY", "На радара", "Излязоха", "buy-stop книгата"))
for d in ("2026-10-14", "2026-10-15"):
    assert "задействан в buy-stop книгата" not in flat(render.render_email(B[d]))
print("  ✓ ZBRA и EXPD с ниво, стоп и отчет; радарът, излезлите и книгите не са в имейла")

print("\n✅ test_email_watchlist: всичко мина")

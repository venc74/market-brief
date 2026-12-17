"""
17.12.2026 (пакет 17.12, Д7): основната инфлация (Dallas Trimmed Mean) и базовият PCE — една и съща дума по едно и също сравнение. До 17.12: Dallas „→ стабилна“
(3м средно срещу предходните 3м), базов PCE „↑ ускорява“ (октомври срещу септември) — две различни сравнения една до друга. Сега и двете — 3м средно г/г срещу
предходните 3м (под ±0.1 п.п. — стабилна); последният месец — само числото, при двете.
РЕАЛНО: tests/fixtures/pce_pair_fred_2026-12-11.json (PCEPILFE и PCETRIM12M159SFRBDAL от FRED, 09.2024 → 10.2026, свалени на 11.12). Рамката — brief_2026-10-19.json.
Пускане: python test_inflation_one_rule.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, re, copy, io, contextlib, datetime as dt, html as _h, tempfile, pathlib
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_infl_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import macro_layer, render
FX = json.loads((ROOT / "tests" / "fixtures" / "pce_pair_fred_2026-12-11.json").read_text(encoding="utf-8"))
pc = macro_layer.pce_core_signal([tuple(x) for x in FX["PCEPILFE"]], today=dt.date(2026, 12, 11))
assert (pc["avg_recent"], pc["avg_prior"], pc["change_pp"], pc["avg_direction"], pc["mom_pp"]) == (3.15, 3.07, 0.08, "flat", 0.12), pc
assert (pc["recent_span"], pc["prior_span"]) == ("август–октомври", "май–юли")
_orig = macro_layer._fred_series
macro_layer._fred_series = lambda sid, days=400: [tuple(x) for x in FX["PCETRIM12M159SFRBDAL"]]
_today = macro_layer.dt.date
class _D(dt.date):
    @classmethod
    def today(cls): return dt.date(2026, 12, 11)
macro_layer.dt.date = _D
try:
    with contextlib.redirect_stdout(io.StringIO()):
        ci = macro_layer.core_inflation()
finally:
    macro_layer.dt.date = _today; macro_layer._fred_series = _orig
assert (ci["avg_recent"], ci["avg_prior"], ci["direction"], ci["mom_pp"], ci["prev_month"]) == (2.28, 2.34, "flat", 0.1, "септември"), ci
b = copy.deepcopy(json.loads((ROOT / "tests" / "fixtures" / "brief_2026-10-19.json").read_text(encoding="utf-8")))
b["macro"]["core_inflation"] = ci; b["macro"]["pce_core"] = pc
with contextlib.redirect_stdout(io.StringIO()):
    page = re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", render.render_dashboard(b, publish=False))))
w_ci = "→ стабилна: 3м средно (август–октомври) 2.28% срещу 2.34% (май–юли) · последният месец: +0.10 п.п. спрямо септември"
w_pc = "→ стабилна: 3м средно (август–октомври) 3.15% срещу 3.07% (май–юли) · последният месец: +0.12 п.п. спрямо септември"
assert w_ci in page and w_pc in page, page[page.find("Основна инфлация"):][:1200]
assert "ускорява" not in page[page.find("Базов PCE"):][:600]
print("  ✓ Dallas:", w_ci); print("  ✓ базов PCE:", w_pc)
print("ВСИЧКО МИНА")

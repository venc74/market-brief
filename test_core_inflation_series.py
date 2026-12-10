"""
10.12.2026 (пакет 10.12, В5): „Основна инфлация 2.37%“ — на какво? Серията (Dallas Fed Trimmed Mean PCE, 12 месеца, % г/г; FRED PCETRIM12M159SFRBDAL) беше само в подсказката
(title) на плочката; сега е ред на самата плочка, до базовия PCE (PCEPILFE), с който често се бърка.

РЕАЛНО: brief["macro"]["core_inflation"] от брифа на 10.12 (вписан по-долу дословно); brief_2026-10-19.json — рамката на страницата (СИНТЕТИЧНО).
Пускане: python test_core_inflation_series.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib, tempfile, io, contextlib, re, html as _h
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_core_series_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import render

CI_1012 = {"value": 2.37, "date": "2026-10-01", "month": "октомври", "age_days": 40, "avg_recent": 2.28, "avg_prior": 2.34, "change_pp": -0.06,      # РЕАЛНО: брифът от 10.12
           "recent_span": "август–октомври", "prior_span": "май–юли", "direction": "flat", "flat_threshold_pp": 0.1}
b = copy.deepcopy(json.loads((ROOT / "tests" / "fixtures" / "brief_2026-10-19.json").read_text(encoding="utf-8")))
b["macro"]["core_inflation"] = CI_1012
with contextlib.redirect_stdout(io.StringIO()):
    h = render.render_dashboard(b, publish=False)
i = h.index('<div class="t-name">Основна инфлация</div>')
card = re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", h[i:i + 1500])))
assert "Основна инфлация 2.37% Trimmed Mean PCE на Dallas Fed — 12 месеца, % г/г (FRED PCETRIM12M159SFRBDAL) данни за октомври 2026" in card, card[:300]
print("  ✓ «" + card.strip()[:150] + "…»")
print("\n✅ test_core_inflation_series: всичко мина")

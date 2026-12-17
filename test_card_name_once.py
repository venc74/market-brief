"""
17.12.2026 (пакет 17.12, Д4): името на компанията — веднъж на картата. До 17.12: GLB „LYV Live Nation Entertainment … LYV · Live Nation Entertainment $193.62 Live Nation
Entertainment“ (редът на таблицата, заглавието на картата, отделният ред), Kullamägi „ABNB · Airbnb QM✓ $185.78 Airbnb“.
РЕАЛНО: tests/fixtures/card_names_2026-12-16.json (картите от 16.12); рамката — tests/fixtures/brief_2026-10-19.json.
Пускане: python test_card_name_once.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, re, copy, io, contextlib, tempfile, html, pathlib
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_names_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import render
FX = json.loads((ROOT / "tests" / "fixtures" / "card_names_2026-12-16.json").read_text(encoding="utf-8"))
B = json.loads((ROOT / "tests" / "fixtures" / "brief_2026-10-19.json").read_text(encoding="utf-8"))
b = copy.deepcopy(B)
b.update(glb_candidates=FX["glb_candidates"], qm_breakout=FX["qm_breakout"], names={**(b.get("names") or {}), **FX["names"]})
with contextlib.redirect_stdout(io.StringIO()):
    page = render.render_dashboard(b, publish=False)
cards = re.findall(r'<div class="glb-card[^"]*">(.*?)<div class="glb-stat">', page, re.S)
assert len(cards) == 2 and not any("Live Nation" in c or "Grainger" in c for c in cards), cards
q = page[page.find('<span class="qm-sym">ABNB'):][:3000]
qt = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", q)))
assert qt.count("Airbnb") == 1, qt[:300]
txt = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", page)))
assert "LYV Live Nation Entertainment +2.3%" in txt                               # редът на таблицата — с името
print("  ✓ GLB картите без повторното име; ABNB — „Airbnb“ веднъж на картата")
print("ВСИЧКО МИНА")

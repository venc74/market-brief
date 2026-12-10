"""
10.12.2026 (пакет 10.12, В1): плочките „Нови днес“ във всички скрийнъри — „ТИКЪР · Име · раздел“. На 10.12: „BMRN · BMRN Kullamägi“ — картите на Kullamägi / GLB носят
company = тикъра, а името не се търсеше в brief["names"]; разделът стоеше без разделител. Сега — render.short_name (картата, иначе brief["names"]) и „ · “ преди раздела.

РЕАЛНО: tests/fixtures/novelty_names_2026-12-10.json — брифът от 10.12 (novelty, картите с ново / старо, имената); brief_2026-10-19.json — рамката на страницата (СИНТЕТИЧНО).
Пускане: python test_novelty_names.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib, tempfile, io, contextlib, re, html as _h
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_nov_names_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import render

FX = json.loads((ROOT / "tests" / "fixtures" / "novelty_names_2026-12-10.json").read_text(encoding="utf-8"))["brief"]

print("── 1. РЕАЛНО: 10.12 — имената на плочките и на редовете ──")
ctx = render.novelty_ctx(FX)
tiles = {(s, t["ticker"]): t for s, x in ctx.items() for t in x["tiles"]}
old = {(s, r["ticker"]): r for s, x in ctx.items() for r in x["old"]}
assert tiles[("qm", "BMRN")]["name"] == "BioMarin Pharmaceutical" and tiles[("qm", "NUE")]["name"] == "Nucor", tiles
assert tiles[("glb_classic", "ITT")]["name"] == "" and tiles[("canslim", "AJG")]["name"] == "Arthur J. Gallagher"     # „ITT Inc.“ без правното окончание = тикъра → без повторение
assert all(t["name"].upper() != t["ticker"] and (t["name"] or t["ticker"] == "ITT") for t in tiles.values()), tiles
assert all(r["name"] and r["name"].upper() != r["ticker"] for r in old.values()), old
print("  ✓ " + "; ".join(" · ".join(v for v in (t, x["name"], x["screener"]) if v) for (s, t), x in tiles.items()))

print("── 2. Страницата (СИНТЕТИЧНО: рамката на брифа от 19.10 с реалните части от 10.12) ──")
b = copy.deepcopy(json.loads((ROOT / "tests" / "fixtures" / "brief_2026-10-19.json").read_text(encoding="utf-8")))
b.update(copy.deepcopy(FX))
with contextlib.redirect_stdout(io.StringIO()):
    page = re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", render.render_dashboard(b, publish=False))))
assert "BMRN · BioMarin Pharmaceutical · Kullamägi" in page and "NUE · Nucor · Kullamägi" in page, page[page.find("BMRN") - 100:page.find("BMRN") + 150]
assert "AJG · Arthur J. Gallagher · CANSLIM" in page and "ITT · GLB Classic" in page and "BMRN · BMRN" not in page
print("  ✓ «BMRN · BioMarin Pharmaceutical · Kullamägi», «AJG · Arthur J. Gallagher · CANSLIM», «ITT · GLB Classic»; «BMRN · BMRN» — няма")
print("\n✅ test_novelty_names: всичко мина")

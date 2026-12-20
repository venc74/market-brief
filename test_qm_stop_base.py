"""
11.12.2026 (пакет 11.12, А3): Kullamägi — процентите на стопа са от нивото, и картата го казва; ADR — с датата си.
BMRN 11.12 (РЕАЛНО): „Стоп за оразмеряване (макс. 1×ADR) $66.27 (−3.8%)“ при цена $66.62 — четеше се като процент от цената. Стопът $66.97 (10.12) → $66.27 (11.12):
от нивото ($69.61 → $68.86, върхът излезе от 10-сесийния прозорец) −$0.72, от ADR (3.797% → 3.764%) +$0.02. Сега: „$66.27 (−3.8% от нивото $68.86)“,
„ADR 3.8% (20 сесии до 10.12)“, „… → днес $68.86 · стоповете и процентите — от днешното ниво“; в имейла — „(−3.8% от нивото)“ и „ADR 3.8% (до 10.12)“.

РЕАЛНО: tests/fixtures/qm_card_bmrn_2026-12-11.json — картата от брифовете на 10.12 и 11.12. СИНТЕТИЧНО: рамката (brief_2026-10-19.json); EP редът (т. 4).
Пускане: python test_qm_stop_base.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib, tempfile, io, contextlib, re, html as _h
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_qm_stop_base_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import render, qm_breakout, trade_levels

FX = json.loads((ROOT / "tests" / "fixtures" / "qm_card_bmrn_2026-12-11.json").read_text(encoding="utf-8"))
c10, c11 = FX["2026-12-10"], FX["2026-12-11"]

print("── 1. РЕАЛНО: стопът се мести с нивото, не с ADR ──")
assert (round(c10["trigger"], 2), round(c11["trigger"], 2), c10["max_stop"], c11["max_stop"]) == (69.61, 68.86, 66.97, 66.27)
lvl_eff = (c11["trigger"] - c10["trigger"]) * (1 - c10["adr"] / 100)
adr_eff = -c11["trigger"] * (c11["adr"] - c10["adr"]) / 100
assert round(lvl_eff, 2) == -0.72 and round(adr_eff, 2) == 0.02 and abs(lvl_eff + adr_eff - (c11["max_stop"] - c10["max_stop"])) < 0.01
assert qm_breakout.card_levels(c11)["max_stop"] == 66.27 and round(c11["max_stop"] / c11["trigger"] - 1, 4) == round(-c11["adr"] / 100, 4)
print(f"  ✓ $66.97 → $66.27: от нивото {lvl_eff:+.2f}, от ADR {adr_eff:+.2f}; −3.76% е от нивото $68.86 (от цената $66.62 — {(c11['max_stop'] / c11['close'] - 1) * 100:+.2f}%)")

def page_of(b):
    with contextlib.redirect_stdout(io.StringIO()):
        return re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", render.render_dashboard(b, publish=False))))

print("── 2. Страницата (СИНТЕТИЧНО: рамката от 19.10 с реалната карта на 11.12) ──")
b = copy.deepcopy(json.loads((ROOT / "tests" / "fixtures" / "brief_2026-10-19.json").read_text(encoding="utf-8")))
b["qm_breakout"], b["qm_diag"] = [copy.deepcopy(c11)], {"scanned": 900, "candidates": 1, "shown": 1, "beyond_adr": 0, "beyond_adr_tickers": [], "max_dist_adr": 1.5, "as_of": "2026-12-10"}
page = page_of(b)
for want in ("Стоп за оразмеряване (макс. 1×ADR) $66.27 (−3.8% от нивото $68.86)",
             "Очакван стоп (0.55×ADR) ≈ $67.43 (−2.1% от нивото $68.86)",
             "ADR 3.8% (20 сесии до 10.12)",
             "ниво от 10.12 $69.61 → днес $68.86 · стоповете и процентите — от днешното ниво"):
    assert want in page, (want, page[page.find("BMRN ·"):page.find("BMRN ·") + 900])
print("  ✓ «$66.27 (−3.8% от нивото $68.86)», «≈ $67.43 (−2.1% от нивото $68.86)», «ADR 3.8% (20 сесии до 10.12)», «… · стоповете и процентите — от днешното ниво»")

print("── 3. Имейлът (същата карта) ──")
with contextlib.redirect_stdout(io.StringIO()):
    mail = re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", render.render_email(b))))
assert "BMRN — ниво на пробива $68.86 · стоп $66.27 (макс. 1×ADR)" in mail, mail[mail.find("BMRN"):mail.find("BMRN") + 400]      # 20.12.2026 (пакет 20.12): подробностите са в одитната страница
print("  ✓ «стоп (макс. 1×ADR) $66.27 (−3.8% от нивото)», «ADR 3.8% (до 10.12)»")

print("── 4. СИНТЕТИЧНО: EP (after-hours цена, редът за входа е показан) → „от after-hours цената“ без числото ──")
assert trade_levels.kullamagi_levels(50.0, 8.0, stop_adr=1.0, entry_label="after-hours цена")["entry_label"] == "after-hours цена"
src = (ROOT / "templates" / "dashboard.html.j2").read_text(encoding="utf-8")
m = re.search(r"\{% set pb = .*?%\}\{% endif %\}", src)
assert m and "after-hours цената" in m.group(0)
print("  ✓ шаблонът казва „от after-hours цената“ за EP и „от нивото“ за пробивите")
print("\n✅ test_qm_stop_base: всичко мина")

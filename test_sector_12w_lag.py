"""
10.12.2026 (пакет 10.12, В11): секторната карта — „в крак с пазара“ за 4 седм. скриваше голямото изоставане за 12 седм. Реално, 07.12: XLK RS −0.3 / −10.1 → „в крак с пазара“;
изречението — „нито един не изостава и на двата — отбранителна ротация“ (06.12 и 08.12 — „широка ротация извън мега-технологиите“; само 4-седмичното RS на XLK мина над −1).
Сега: до думата — „за 4 седм. · за 12 седм. изостава“ (sector_layer.word_12w); в изречението — „само за 12 седм. изостава Технологии (-10.1) (за 4 седм. — в крак с пазара)“;
мега-технологиите, изоставащи само за 12 седм., пазят „широката ротация“. Думата (rs_word) и водещите — без промяна. Върху 28-те брифа (02.11–10.12) изречението се сменя в 4:
02.11 (+ Индустрия −8.3), 09.11 (+ Комуникации −1.2), 12.11 (+ Комуникации −1.7), 07.12 (Технологии −10.1 и „широка“ вместо „отбранителна“).

РЕАЛНО: tests/fixtures/sector_board_xlk_2026-12-07.json — секторната карта от брифа на 07.12. СИНТЕТИЧНО (означено): рамката на страницата (brief_2026-10-19.json).
Пускане: python test_sector_12w_lag.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib, tempfile, io, contextlib, re, html as _h
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_sector12w_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import sector_layer, render

FX = json.loads((ROOT / "tests" / "fixtures" / "sector_board_xlk_2026-12-07.json").read_text(encoding="utf-8"))
rows = FX["sectors"]
by = {r["etf"]: r for r in rows}

print("── 1. Думата за 12 седм. (чиста функция) ──")
assert sector_layer.word_12w(-0.3, -10.07) == "за 12 седм. изостава" and sector_layer.word_12w(0.93, 16.85) == "за 12 седм. води"
assert sector_layer.word_12w(0.5, 0.9) is None and sector_layer.word_12w(-1.16, 3.75) is None and sector_layer.word_12w(None, 3) is None
assert by["XLK"]["word"] == "в крак с пазара" and sector_layer.lag_12w_only(by["XLK"]) and not sector_layer.lag_12w_only(by["XLV"])
print("  ✓ XLK −0.3 / −10.1 → „в крак с пазара“ + „за 12 седм. изостава“; XLV +0.9 / +16.9 → „за 12 седм. води“; XLF −1.2 / +3.8 (отслабва) → нищо")

print("── 2. РЕАЛНО: изречението на 07.12 ──")
assert FX["summary"].startswith("Водят 9 от 11") and "нито един не изостава и на двата — отбранителна ротация" in FX["summary"]
s = sector_layer.board_summary(rows, FX["spy_1d_pct"], FX["spy_5d_pct"], FX["rsp_5d_pct"])
assert "нито един не изостава и на двата; само за 12 седм. изостава Технологии (-10.1) (за 4 седм. — в крак с пазара) — широка ротация извън мега-технологиите" in s, s
assert "отбранителна ротация" not in s and "преднината на водещите се топи" in s
print("  ✓", s[:230], "…")

print("── 3. Без мега-технологиите думата за 12 седм. не прави ротацията „широка“ (СИНТЕТИЧНО: XLK преименуван на XLX със същите числа) ──")
r2 = copy.deepcopy(rows)
for r in r2:
    if r["etf"] == "XLK":
        r["etf"], r["sector"] = "XLX", "Синтетичен"
s2 = sector_layer.board_summary(r2, FX["spy_1d_pct"], FX["spy_5d_pct"], FX["rsp_5d_pct"])
assert "отбранителна ротация" in s2 and "само за 12 седм. изостава Синтетичен (-10.1)" in s2, s2
print("  ✓ остава „отбранителна ротация“, редът се споменава")

print("── 4. Страницата (СИНТЕТИЧНО: рамката от 19.10 с реалната карта от 07.12) ──")
b = copy.deepcopy(json.loads((ROOT / "tests" / "fixtures" / "brief_2026-10-19.json").read_text(encoding="utf-8")))
rr = copy.deepcopy(rows)
for r in rr:
    r["word_12w"] = sector_layer.word_12w(r["rs_4w"], r["rs_12w"]); r["leaders"] = []
b["sector_board"] = {**(b.get("sector_board") or {}), "sectors": rr, "summary": s, "subsectors": [], "top_sub": [], "bottom_sub": [], "as_of": FX["as_of"]}
with contextlib.redirect_stdout(io.StringIO()):
    page = re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", render.render_dashboard(b, publish=False))))
assert "в крак с пазара за 4 седм. · за 12 седм. изостава" in page and "в крак с пазара за 4 седм. · за 12 седм. води" in page
print("  ✓ XLK: «в крак с пазара за 4 седм. · за 12 седм. изостава»; XLV / XLRE: «… · за 12 седм. води»")
print("\n✅ test_sector_12w_lag: всичко мина")

"""
10.12.2026 (пакет 10.12, В10): Kullamägi LUV — „Ниво $47.59 · Вход $47.37“: входът под нивото? Не: прозорецът 02–04.12 е един запис, нивата $47.59 → $47.59 → $47.29; входът е
на 04.12, когато нивото е $47.29 — пробив в първия 5-мин. бар → вход над върха му $47.37 (правилото от 18.11). Таблицата показваше първото ниво на записа (buy_stop). Сега — нивото
на деня на входа (backtest.qm_fill_level) с „на 04.12; картата от 02.12 — $47.59“ и „(над 1-вия 5-мин. бар)“ вместо „(гап)“. Върху всички 14 записа с вход към 10.12: нивото на деня
се различава от първото само при LUV; вход под нивото на деня — нито един.

РЕАЛНО: tests/fixtures/qm_luv_fill_level_2026-12-10.json — записът LUV от книгата; brief_2026-10-19.json — рамката на страницата (СИНТЕТИЧНО).
Пускане: python test_qm_fill_level.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib, tempfile, io, contextlib, re, html as _h
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_qm_fill_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import backtest, render

R = json.loads((ROOT / "tests" / "fixtures" / "qm_luv_fill_level_2026-12-10.json").read_text(encoding="utf-8"))["record"]

print("── 1. РЕАЛНО: LUV — нивото на деня на входа ──")
assert R["buy_stop"] == 47.59 and R["fill_price"] == 47.37 and R["fill_date"] == "2026-12-04"
assert backtest.qm_fill_level(R) == {"fill_level": 47.29, "first_bar_high": 47.37}
assert backtest.qm_fill_level({**R, "fill_date": None}) == {"fill_level": None, "first_bar_high": None}
print("  ✓ ниво $47.29 на 04.12 (първото — $47.59), вход $47.37 = върхът на първия 5-мин. бар")

print("── 2. Страницата: таблицата (чакащ / отворен) и затворената карта (СИНТЕТИЧНО: рамката от 19.10) ──")
path = config.DATA_DIR / "backtest_tracker.json"
live = dict(R, status="open", exit_date=None, exit_price=None, realized_r=None, resolution_date=None)      # СИНТЕТИЧНО: същият запис като отворен — за таблицата
for rec, key in ((live, "live"), (R, "recent")):
    path.write_text(json.dumps({"LUV_2026-12-02_qm": rec}, ensure_ascii=False), encoding="utf-8")
    backtest._TRACKER_PATH = path
    qb = backtest.get_qm_summary()
    assert qb[key] and qb[key][0]["fill_level"] == 47.29, qb[key]
    b = copy.deepcopy(json.loads((ROOT / "tests" / "fixtures" / "brief_2026-10-19.json").read_text(encoding="utf-8")))
    b.setdefault("backtest", {})["qm_breakout"] = qb
    with contextlib.redirect_stdout(io.StringIO()):
        page = re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", render.render_dashboard(b, publish=False))))
    if key == "live":
        assert "$47.29 на 04.12; картата от 02.12 — $47.59 $47.37 (над 1-вия 5-мин. бар)" in page, page[page.find("LUV"):page.find("LUV") + 400]
        print("  ✓ таблицата: «$47.29 на 04.12; картата от 02.12 — $47.59 · $47.37 (над 1-вия 5-мин. бар)»")
    else:
        assert "вход $47.37 при ниво $47.29 (04.12) — над 1-вия 5-мин. бар" in page
        print("  ✓ затворената: «вход $47.37 при ниво $47.29 (04.12) — над 1-вия 5-мин. бар»")
print("\n✅ test_qm_fill_level: всичко мина")

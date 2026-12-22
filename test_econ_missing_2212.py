"""
22.12.2026 (пакет 22.12, Е3): „Данни днес“ в 15:05 — календар, който не се изтегли, казва „не се изтегли“, не липсва. На 21.12 Nasdaq не отговори нито в 09:05
Ню Йорк, нито сутринта („данни 21.12: ReadTimeout“) — главната, одитът и имейлът мълчаха за данните.

РЕАЛНО: tests/fixtures/econ_missing_2026-12.json — econ_today от карето в 15:05 и грешките на сутрешния календар за 18.12, 21.12, 22.12.
СИНТЕТИЧНО (означено): рамката на страницата (tests/fixtures/brief_2026-10-19.json).
Без мрежа, без data/. Пускане: python test_econ_missing_2212.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, io, json, copy, contextlib, pathlib, tempfile, datetime as dt
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT)); sys.path.insert(1, str(ROOT / "tools"))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_econmiss_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
import page_text
from src import main_page, preopen, render

FX = json.loads((ROOT / "tests" / "fixtures" / "econ_missing_2026-12.json").read_text(encoding="utf-8"))
box = lambda d: {"date": FX[d]["date"], "time_ny": FX[d]["time_ny"], "time_berlin": FX[d]["time_berlin"], "ok": True, "econ_today": copy.deepcopy(FX[d]["econ_today"]),
                 "gaps": [], "levels": [], "watch": [], "notes": []}
week = lambda d: {"errors": FX[d]["week_errors"]}

print("── 1. РЕАЛНО 21.12: и в 09:05, и сутринта — ReadTimeout ──")
TXT = "календарът не се изтегли (Nasdaq в 09:05 Ню Йорк: ReadTimeout; сутрешният календар — също: ReadTimeout) — празното не значи, че няма данни"
assert main_page.morning_econ_error(week("2026-12-21"), dt.date(2026, 12, 21)) == "ReadTimeout"
assert main_page.econ_missing(box("2026-12-21"), week("2026-12-21")) == TXT
assert main_page.box(box("2026-12-21"), week=week("2026-12-21"))["data_missing"] == TXT
p = box("2026-12-21"); p["econ_today"]["morning_missing"] = "ReadTimeout"                       # новите карета го записват в 15:05 (preopen)
mail = preopen.email_html(p)
assert "<b>Данни днес</b>" in mail and "календарът не се изтегли" in mail
print("  ✓ главната и имейлът: „Данни днес — ⚠ " + TXT[:60] + "…“ (до 22.12 — нищо)")

print("── 2. РЕАЛНО 18.12 и 22.12: сутрешният календар има деня → редовете, без предупреждението ──")
for d in ("2026-12-18", "2026-12-22"):
    assert main_page.econ_missing(box(d), week(d)) is None, d
    assert main_page.data_today(box(d))["rows"], d
assert main_page.morning_econ_error(week("2026-12-22"), dt.date(2026, 12, 22)) == "ReadTimeout (основните — по ForexFactory)"
print("  ✓ 18.12 (2 реда от сутринта), 22.12 (1 ред — ForexFactory) — без „не се изтегли“")

print("── 3. одитът (СИНТЕТИЧНА рамка) — редът е до „Нищо за отбелязване“, не вместо него ──")
fr = json.loads((ROOT / "tests" / "fixtures" / "brief_2026-10-19.json").read_text(encoding="utf-8"))
fr["preopen"] = box("2026-12-21"); fr["week_calendar"] = {"errors": FX["2026-12-21"]["week_errors"], "days": []}
with contextlib.redirect_stdout(io.StringIO()):
    render.render_dashboard(fr, publish=False)
al = page_text.lines((config.DOCS_DIR / "audit.html").read_text(encoding="utf-8"))
assert "⚠ " + TXT in al and any(x.startswith("Нищо за отбелязване") for x in al), [x for x in al if "Нищо" in x or "календар" in x][:4]
ml = page_text.lines((config.DOCS_DIR / "index.html").read_text(encoding="utf-8"))
assert "⚠ " + TXT in ml
print("  ✓ одитът и главната — „⚠ календарът не се изтегли …“; „Нищо за отбелязване: …“ (гаповете) остава")
print("OK")

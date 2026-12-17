"""
17.12.2026 (пакет 17.12, Б9): ред „Данни вчера“ — действителните числа на предишната сесия и решението на Fed.
РЕАЛНО: tests/fixtures/econ_yesterday_2026-12-09_10.json (карето в 15:05 на 09 и 10.12 — CPI от BLS; FRED DFEDTARL / DFEDTARU).
СИНТЕТИЧНО (означено): т. 3 — ред от календара на Nasdaq след 09:05 (ISM; Nasdaq не отговаря от тази машина); рамката на страницата brief_2026-10-19.json.
Пускане: python test_econ_yesterday.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib, tempfile, io, contextlib
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_econ_y_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
(config.DATA_DIR / "preopen").mkdir(parents=True); config.DOCS_DIR.mkdir()
from src import econ_yesterday as ey, render
FX = json.loads((ROOT / "tests" / "fixtures" / "econ_yesterday_2026-12-09_10.json").read_text(encoding="utf-8"))

print("── 1. РЕАЛНО: 11.12 — CPI от 10.12 ──")
r = ey.build("2026-12-10", FX["p10"], today="2026-12-11")
assert r["text"] == ("Данни вчера (10.12): Core CPI +0.2% м/м (консенсус 0.2%); Core CPI +2.9% г/г (консенсус 2.9%); CPI −0.1% м/м (консенсус -0.1%); "
                     "CPI +3.7% г/г (консенсус 3.7%) — BLS"), r["text"]
assert r["fed"] is None
print("  ✓", r["text"])

print("── 2. РЕАЛНО: 10.12 — решението на Fed от 09.12 (FRED) ──")
fred = lambda ids, day: {k: [tuple(x) for x in FX[k]] for k in ids}
(config.DATA_DIR / "preopen" / "2026-12-09.json").write_text(json.dumps(FX["p09"]), encoding="utf-8")
r = ey.collect("2026-12-10", fred_fn=fred)
assert r["text"] == "Данни вчера (09.12): без излезли ключови данни с число · Fed (09.12): лихвата +0.25 п.п. → 4.00–4.25% (беше 3.75–4.00%) · FRED DFEDTARL / DFEDTARU", r["text"]
assert r["fed"]["change_bp"] == 25
print("  ✓", r["text"])

print("── 3. СИНТЕТИЧНО: събитие след 09:05 от календара; понеделник ──")
cal = [{"event": "ISM Manufacturing PMI", "time_ny": "10:00", "actual": "48.2", "consensus": "49.0"}, {"event": "Core CPI", "actual": "0.2%"}]
r = ey.build("2026-12-10", FX["p10"], cal, today="2026-12-11")
assert r["text"].endswith("; ISM Manufacturing PMI 48.2 (консенсус 49.0) — BLS, Nasdaq") and r["text"].count("Core CPI") == 2
assert ey.build("2026-12-11", FX["p10"], today="2026-12-14")["text"].startswith("Данни от последната сесия (11.12, петък): ")
assert ey.build("2026-12-11", None, today="2026-12-14")["text"] is None
print("  ✓ ISM след 09:05 — от календара; понеделник — „последната сесия (петък)“")

print("── 4. страницата (рамка — СИНТЕТИЧНА) ──")
B = json.loads((ROOT / "tests" / "fixtures" / "brief_2026-10-19.json").read_text(encoding="utf-8"))
b = copy.deepcopy(B); b["econ_yesterday"] = ey.build("2026-12-10", FX["p10"], today="2026-12-11")
b["ai_macro"] = {"lines": [[["Вчера", True], [" (10.12)", False]]], "macro_brief": "x"}
with contextlib.redirect_stdout(io.StringIO()):
    page = render.render_dashboard(b, publish=False)
assert "Данни вчера (10.12): Core CPI +0.2% м/м" in page
print("ВСИЧКО МИНА")

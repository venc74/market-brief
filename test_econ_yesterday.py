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
assert r["text"] == "Данни вчера (09.12): без число: Existing Home Sales (източниците още нямат числото) · Fed (09.12): лихвата +0.25 п.п. → 4.00–4.25% (беше 3.75–4.00%) · FRED DFEDTARL / DFEDTARU", r["text"]
assert r["fed"]["change_bp"] == 25
print("  ✓", r["text"])

print("── 3. СИНТЕТИЧНО: събитие след 09:05 от календара; понеделник ──")
cal = [{"event": "ISM Manufacturing PMI", "time_ny": "10:00", "actual": "48.2", "consensus": "49.0"}, {"event": "Core CPI", "actual": "0.2%"}]
r = ey.build("2026-12-10", FX["p10"], cal, today="2026-12-11")
assert r["text"].endswith("; ISM Manufacturing PMI 48.2 (консенсус 49.0) — BLS, Nasdaq") and r["text"].count("Core CPI") == 2
assert ey.build("2026-12-11", FX["p10"], today="2026-12-14")["text"].startswith("Данни от последната сесия (11.12, петък): ")
assert ey.build("2026-12-11", None, today="2026-12-14")["text"] == "Данни от последната сесия (11.12, петък): без излезли ключови данни с число"     # 19.12.2026 (А2): редът — винаги
print("  ✓ ISM след 09:05 — от календара; понеделник — „последната сесия (петък)“")

print("── 19.12.2026 (пакет 19.12, А2): 18.12 — редът го нямаше ──")
# РЕАЛНО: календарът от сутрешния бриф на 17.12 и FRED — tests/fixtures/econ_fred_2026-12-16_17.json; карето от 17.12 беше без нито едно число; Nasdaq на 18.12 — ReadTimeout
import datetime as dt
from src import econ_actuals as ea
F2 = json.loads((ROOT / "tests" / "fixtures" / "econ_fred_2026-12-16_17.json").read_text(encoding="utf-8"))
wc = lambda day, econ, **k: (config.DATA_DIR / f"{day}.json").write_text(json.dumps({"week_calendar": {"days": [{"date": day, "econ": econ, **k}]}}), encoding="utf-8")
wc("2026-12-17", F2["cal17"])
class ReadTimeout(Exception): pass
calls = []
def nasdaq(d):
    calls.append(d); raise ReadTimeout("read timed out")
get = lambda u: F2["fred_csv"][u.split("id=")[1].split("&")[0]]
r = ey.collect("2026-12-18", calendar_fn=nasdaq, fred_fn=lambda ids, d: ea.fetch_fred(ids, d, get=get))
assert r["text"] == ("Данни вчера (17.12): Philadelphia Fed Manufacturing Index 2.3 (консенсус 12.3); Building Permits 1.191 млн. годишно, −8.2% м/м (консенсус 1.31 млн. годишно); "
                     "Housing Starts 1.191 млн. годишно, −7.1% м/м (консенсус 1.26 млн. годишно; предишно 1.28, ревизирано от 1.31); "     # 23.12.2026 (т. 1): ревизираното предишно
                     "Initial Jobless Claims 181K (консенсус 195K; предишно 195, ревизирано от 193) — FRED · "
                     "без число: Pending Home Sales (Nasdaq: ReadTimeout)"), r["text"]
assert len(calls) == 2                                                              # повторен опит
print("  ✓", r["text"])
down = ey.collect("2026-12-18", calendar_fn=nasdaq, fred_fn=lambda ids, d: {})       # и FRED не отговаря — както на 19.12 от тази машина (ЖИВО)
assert down["text"] == ("Данни вчера (17.12): не се изтеглиха (Nasdaq: ReadTimeout; FRED: не се изтегли) — по календара: Philadelphia Fed Manufacturing Index, Building Permits, "
                        "Housing Starts, Initial Jobless Claims, Pending Home Sales"), down["text"]
(config.DATA_DIR / "2026-12-17.json").unlink()                                     # СИНТЕТИЧНО: без сутрешен бриф за деня
assert ey.collect("2026-12-18", calendar_fn=nasdaq)["text"] == "Данни вчера (17.12): не се изтеглиха (Nasdaq: ReadTimeout)"
wc("2026-12-14", [], econ_n=3)                                                      # РЕАЛНО: 14.12 — Nasdaq върна 3 реда, без ключови
assert ey.collect("2026-12-15", calendar_fn=nasdaq)["text"] == "Данни вчера (14.12): няма ключови данни по календара"
assert ey.failed("2026-12-18", "KeyError")["text"] == "Данни вчера: не се изтеглиха (KeyError)"
assert "on_fail=lambda e: _ey.failed(today, type(e).__name__)" in (ROOT / "src" / "main.py").read_text(encoding="utf-8")
print("  ✓ без източник — „не се изтеглиха (причина)“, никога липса")

print("── 4. страницата (рамка — СИНТЕТИЧНА) ──")
B = json.loads((ROOT / "tests" / "fixtures" / "brief_2026-10-19.json").read_text(encoding="utf-8"))
b = copy.deepcopy(B); b["econ_yesterday"] = ey.build("2026-12-10", FX["p10"], today="2026-12-11")
b["ai_macro"] = {"lines": [[["Вчера", True], [" (10.12)", False]]], "macro_brief": "x"}
with contextlib.redirect_stdout(io.StringIO()):
    page = render.render_dashboard(b, publish=False)
assert "Данни вчера (10.12): Core CPI +0.2% м/м" in page
print("ВСИЧКО МИНА")

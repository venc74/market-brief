"""
10.12.2026 (пакет 10.12, Б3): ден със събитие (FOMC, CPI, NFP, PPI) като поле на записите във всички книги — "event_day" (денят на записа) и "fill_event_day" (денят на входа);
само данни, не се показват на картите. Източник: календарът на седмицата в брифовете (по-новият бриф презаписва) + решенията на FOMC по config.FOMC_MEETINGS.

РЕАЛНО: tests/fixtures/event_days_2026-12-10.json — week_calendar.days от сутрешните брифове 16.11–10.12 и 12 записа от книгите към 10.12.
Пускане: python test_event_day.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib, tempfile
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_event_day_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import backtest

FX = json.loads((ROOT / "tests" / "fixtures" / "event_days_2026-12-10.json").read_text(encoding="utf-8"))
DE = {}
for b in sorted(FX["briefs"]):
    for d in FX["briefs"][b]:
        if not d.get("closed"):
            DE[d["date"]] = backtest.calendar_events(d)

print("── 1. РЕАЛНО: календарите — 04.12 NFP, 09.12 FOMC, 10.12 CPI, 15.12 PPI ──")
assert {k: v for k, v in DE.items() if v} == {"2026-12-04": ["NFP"], "2026-12-09": ["FOMC"], "2026-12-10": ["CPI"], "2026-12-15": ["PPI"]}
assert backtest.event_day("2026-10-28", DE) == {"events": ["FOMC"], "calendar": False}                 # преди календара — FOMC по графика
assert backtest.event_day("2026-11-24", DE) == {"events": [], "calendar": True}
print("  ✓ и 28.10 — FOMC по config.FOMC_MEETINGS (календар няма)")

print("── 2. РЕАЛНО: записите ──")
tr = copy.deepcopy(FX["records"])
n = backtest.stamp_event_days(tr, DE)
ev = {k: (r["event_day"]["events"], (r.get("fill_event_day") or {}).get("events")) for k, r in tr.items()}
assert ev["LLY_2026-12-10_buystop"] == (["CPI"], None) and ev["RCL_2026-12-09_qm"] == (["FOMC"], ["FOMC"]) and ev["SAIC_2026-12-04_gwh"][0] == ["NFP"]
assert ev["LUV_2026-12-02_qm"] == ([], ["NFP"]) and ev["A_2026-10-29_gwh"] == ([], ["FOMC"]) and ev["LIVN_2026-11-24_qm"] == ([], [])
assert tr["ZBRA_2026-10-14_buystop"]["event_day"] == {"events": [], "calendar": False}
assert backtest.stamp_event_days(tr, DE) == 0                                                            # идемпотентно
print(f"  ✓ {n} полета: LLY 10.12 — CPI; RCL 09.12 — FOMC (и входът); LUV — входът на NFP (04.12); A — входът на FOMC (28.10)")

print("── 3. Само данни — шаблонът не ги показва ──")
tpl = (ROOT / "templates" / "dashboard.html.j2").read_text(encoding="utf-8")
assert "event_day" not in tpl
print("  ✓")
print("\n✅ test_event_day: всичко мина")

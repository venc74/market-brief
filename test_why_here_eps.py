"""
10.12.2026 (пакет 10.12, В6): WMG — два ръста на печалбата без имена: „Защо е тук: … EPS +63% г/г“ и нивото „EPS от отчета +8% г/г — под 25%“. +63% е earningsQuarterlyGrowth
на Yahoo (нетната печалба на тримесечието г/г), +8% — EPS от отчета; по него е нивото CANSLIM (setup_rules.canslim_tier). Сега редът ги назовава: „+8% EPS от отчета (по него е
нивото CANSLIM), +63% тримесечна печалба (Yahoo), приходи +7% г/г“.

РЕАЛНО: tests/fixtures/why_here_wmg_2026-12-10.json — картата на WMG от брифа на 10.12.
Пускане: python test_why_here_eps.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
from src import render, setup_rules

C = json.loads((ROOT / "tests" / "fixtures" / "why_here_wmg_2026-12-10.json").read_text(encoding="utf-8"))["card"]
w = render.why_here(C)
assert "+8% EPS от отчета (по него е нивото CANSLIM), +63% тримесечна печалба (Yahoo), приходи +7% г/г" in w, w
assert setup_rules.canslim_tier(C)["label"] == C["tier"]["label"] == "EPS от отчета +8% г/г — под 25%"      # нивото — по EPS от отчета, както е публикувано
assert "EPS +63%" not in w
print("  ✓ «" + w + "»")
print("\n✅ test_why_here_eps: всичко мина")

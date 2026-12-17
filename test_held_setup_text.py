"""
17.12.2026 (пакет 17.12, В3): CBOE / NDAQ — „структурен стоп 10.6% > 10%“ и „в позиция; днес под pivot“ изглеждаха разменени между 14 и 15.12.
РЕАЛНО: tests/fixtures/held_setup_cboe_ndaq_2026-12-14_15.json — картите от брифовете. Не е размяна: pivot на CBOE .76 → .80 (стоп .22: 9.6% → 10.6%),
структурният стоп на NDAQ .58 → .45 (10.6% → 9.0%) — и двете минаха прага от 10% в противоположни посоки в един ден. Поправката — текстът:
„в позиция от ДД.ММ“ при всеки сетъп и числата на широкия стоп („за нов вход; позицията държи стопа от книгата“).
Пускане: python test_held_setup_text.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
from src import render
C = json.loads((ROOT / "tests" / "fixtures" / "held_setup_cboe_ndaq_2026-12-14_15.json").read_text(encoding="utf-8"))["cards"]
R = {k: render._radar_reason(v) for k, v in C.items()}
for k, v in sorted(R.items()):
    print("  ", k, "→", v)
assert C["2026-12-14_CBOE"]["setup"]["struct_risk_pct"] == 9.62 and C["2026-12-15_CBOE"]["setup"]["struct_risk_pct"] == 10.57
assert C["2026-12-14_NDAQ"]["setup"]["struct_stop"] == 101.58 and C["2026-12-15_NDAQ"]["setup"]["struct_stop"] == 103.45
assert R["2026-12-14_CBOE"].endswith("; в позиция от 07.12; днес под pivot")
assert R["2026-12-15_CBOE"].endswith("; в позиция от 07.12; днес: структурният стоп $343.22 е 10.6% под pivot $383.80 (> 10%) — за нов вход; позицията държи стопа от книгата")
assert R["2026-12-14_NDAQ"].endswith("; в позиция от 01.12; днес: структурният стоп $101.58 е 10.6% под pivot $113.63 (> 10%) — за нов вход; позицията държи стопа от книгата")
assert R["2026-12-15_NDAQ"].endswith("; в позиция от 01.12; днес под pivot")
assert all(v.startswith("✅ задействан в buy-stop книгата") for v in R.values())
print("ВСИЧКО МИНА")

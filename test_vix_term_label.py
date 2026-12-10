"""
10.12.2026 (пакет 10.12, В3): VIX9D / VIX3M между 1.00 и 1.10 беше „леко изравняване“ — при 1.07 (08.12) VIX9D е 7% над VIX3M, кривата е обърната в късия край.
Сега: 1.00–1.02 — „изравнена“, 1.02–1.10 — „обърната в късия край — VIX9D с N% над VIX3M …“; цветът (и броенето) — както досега.

РЕАЛНО: tests/fixtures/vix_oas_labels_2026-12-10.json — VIX плочката от пет брифа (23.11–09.12) и HY / IG OAS от брифа на 10.12.
Пускане: python test_vix_term_label.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
from src import thermometer as th

FX = json.loads((ROOT / "tests" / "fixtures" / "vix_oas_labels_2026-12-10.json").read_text(encoding="utf-8"))

print("── 1. РЕАЛНО: VIX9D / VIX3M — цветът същият, думата по-точна ──")
want = {"2026-12-03": "contango, нормално", "2026-12-07": "изравнена — VIX9D ≈ VIX3M, contango-то изчезна",
        "2026-12-09": "обърната в късия край — VIX9D с 2% над VIX3M: защитата за дните напред е по-скъпа от тримесечната",
        "2026-12-08": "обърната в късия край — VIX9D с 7% над VIX3M: защитата за дните напред е по-скъпа от тримесечната",
        "2026-11-23": "backwardation — остър стрес ⚠"}
for d, v in FX["vix"].items():
    status, note = th.vix_term_note(v["value"])
    assert status == v["status"], (d, status, v["status"])                                 # цветът — както е публикуван (уредът се брои)
    assert note == want[d], (d, note)
    print(f"  ✓ {d[8:10]}.{d[5:7]} {v['value']:.3f}: „{v['label'].split('(')[-1].rstrip(')')}“ → „{note}“")

print("\n✅ test_vix_term_label: всичко мина")

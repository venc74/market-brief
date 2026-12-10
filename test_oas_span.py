"""
10.12.2026 (пакет 10.12, В4): перцентилът на HY / IG OAS — „за ~3 г.“
(FRED дава история от 12.2023), и на плочката, и в реда за кредитния натиск.

РЕАЛНО: tests/fixtures/vix_oas_labels_2026-12-10.json — VIX плочката от пет брифа (23.11–09.12) и HY / IG OAS от брифа на 10.12.
Пускане: python test_oas_span.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
from src import thermometer as th

FX = json.loads((ROOT / "tests" / "fixtures" / "vix_oas_labels_2026-12-10.json").read_text(encoding="utf-8"))

print("── 1. РЕАЛНО: HY / IG OAS на 10.12 — „перцентил за ~3 г.“ ──")
o = FX["oas_2026-12-10"]
assert "percentile" in o["label"] and "FRED дава ~3 г." in o["label"]                     # публикуваното
assert th.oas_span(o["hy"]) == "~3 г." and th.oas_span({"history_from": "2026-06-01", "as_of": "2026-12-08"}) == "~6 мес." and th.oas_span({}) == ""
tile = th._credit_oas_indicator({"hy": o["hy"], "ig": o["ig"]}, {"name": "IEI/HYG (Credit Spread)", "value": 1.0, "status": "green"})
assert tile["label"].startswith("HY 3.60% (+30 б.п. за 20 дни — 88-и перцентил за ~3 г. на промяната; нивото — 95-и перцентил за ~3 г.) · IG 0.95%"), tile["label"]
assert "историята на FRED — от 11.12.2023" in tile["label"] and "percentile" not in tile["label"].split(" · OAS")[0]
cp = th.credit_pressure({"hyg_10d_pct": -0.4}, tile)
assert "HY OAS — 88-и перцентил за ~3 г. на 20-дневната промяна (праг 75-и)" in cp["text"], cp["text"]
print("  ✓ «" + tile["label"][:120] + "…»")
print("  ✓ «" + cp["text"] + "»")

print("\n✅ test_oas_span: всичко мина")

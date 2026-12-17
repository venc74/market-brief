"""
17.12.2026 (пакет 17.12, Б5): кредитният override — дяловете в скока на IEI/HYG (само показване, правилото не се пипа).
РЕАЛНО: tests/fixtures/credit_legs_2026-12-17.json (термометърът от брифа на 17.12): +1.4% = IEI +1.1% (лихви) и HYG −0.3% (кредит).
СИНТЕТИЧНО (означено): т. 2 — HYG движи скока.
Пускане: python test_credit_legs.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
from src import thermometer as th
T = json.loads((ROOT / "tests" / "fixtures" / "credit_legs_2026-12-17.json").read_text(encoding="utf-8"))
s = th.credit_override_status(T)
assert "[+1.4% = IEI +1.1% (лихви) и HYG −0.3% (кредит) — главно от лихвите]" in s["text"] and s["active"] is True, s["text"]
assert s["spike"]["legs"] == {"roc": 1.39, "iei": 1.06, "hyg": -0.33, "main": "лихвите"}
print("  ✓ РЕАЛНО 17.12:", s["text"][:150], "…")
t2 = copy.deepcopy(T); t2["indicators"][0].update(iei_10d_pct=0.2, hyg_10d_pct=-1.5, roc_10d_pct=1.7)      # СИНТЕТИЧНО
assert "главно от кредита" in th.credit_override_status(t2)["text"]
t3 = copy.deepcopy(T); t3["indicators"][0].pop("iei_10d_pct")
assert "[" not in th.credit_override_status(t3)["spike"]["text"]                                       # без крака — без скоби, както досега
print("ВСИЧКО МИНА")

"""
17.12.2026 (пакет 17.12, А1): уред без данни не се брои като „не е червено“. На 16.12 Yahoo не обнови дневния бар за 15.12: SPY тренд (червен на 15.12) стана „няма данни“
и запасът показа „до Cash: още 3 червени броени уреда (сега 0)“; кредитният override — „скок: няма данни“ + натиск (HY OAS 95-и ✓) → „няма override (натиск без скок)“.
Сега: скритият броен уред носи последния си цвят от предишния бриф („без данни (последно: червен, 14.12)“), червеният се брои за Cash (запасът не се подобрява),
override с липсващ крак, който решава — „не може да се провери“. Пренос до HYSTERESIS_HIDDEN_RELEASE_DAYS поредни брифа.

РЕАЛНО: tests/fixtures/thermo_stale_2026-12-15_16.json — термометрите от 15.12 и 16.12 и distribution days от 16.12.
СИНТЕТИЧНО (означено): т. 3 — пренос над прага и три червени (два видими + един пренесен).
Пускане: python test_stale_carry.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib, datetime as dt
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
from src import thermometer as th, regime_claims as rc

FX = json.loads((ROOT / "tests" / "fixtures" / "thermo_stale_2026-12-15_16.json").read_text(encoding="utf-8"))

print("── 1. РЕАЛНО: 16.12 — SPY тренд без данни, последно червен ──")
t = th.apply_market_rule(copy.deepcopy(FX["t16"]), FX["dd16"], FX["t15"], dt.date(2026, 12, 16), dd_block={"blocked": False}, prev_date="2026-12-15")
spy = next(i for i in t["indicators"] if i["name"] == "SPY тренд")
assert spy["last_known"] == {"status": "red", "value": 697.43, "as_of": "2026-12-14", "n": 1} and spy["hide_reason"] == "без данни (последно: червен, 14.12)", spy
iei = next(i for i in t["indicators"] if i["name"].startswith("IEI/HYG"))
assert iei["hide_reason"] == "без данни (последно: зелен, 14.12)"
assert t["regime"] == "Defensive" and not t["rule"]["cash"]
assert t["rule"]["conditions"][0]["text"] == "SPY тренд: без данни (последно: червен, 14.12) — Offensive не може да се потвърди"
m = rc.margin(t, FX["dd16"])["text"]
assert "до Cash: още 2 червени броени уреда (сега 1: SPY тренд — без данни (последно: червен, 14.12))" in m, m
assert "още 3 червени" not in m
print("  ✓ „до Cash: още 2 червени броени уреда (сега 1: SPY тренд — без данни (последно: червен, 14.12))“ — до 17.12: „още 3 (сега 0)“")

print("── 2. РЕАЛНО: 16.12 — кредитният override с липсващ скок ──")
co = t["rule"]["credit_override"]
assert co["unknown"] and co["verdict"] == "→ не може да се провери (скок: няма данни)" and not co["active"], co
assert t["rule"]["conditions"][1] == {"key": "override", "ok": False, "text": "override: няма данни за IEI/HYG — не може да се провери ✗"}, t["rule"]["conditions"][1]
co15 = th.credit_override_status(FX["t15"])
assert not co15["unknown"] and co15["verdict"].startswith("→ няма override")         # 15.12 — скокът се вижда (87-и ✗)
print("  ✓ „→ не може да се провери (скок: няма данни)“; 15.12 (скок 87-и ✗) — „няма override“")

print("── 3. СИНТЕТИЧНО: пренос над прага; три червени с един пренесен → Cash ──")
inds = copy.deepcopy(FX["t16"]["indicators"])
prev = copy.deepcopy(FX["t16"]); 
for i in prev["indicators"]:
    if i["name"] == "SPY тренд":
        i["last_known"] = {"status": "red", "value": 697.43, "as_of": "2026-12-14", "n": config.HYSTERESIS_HIDDEN_RELEASE_DAYS}
th.carry_last_known(inds, prev, "2026-12-16")
s2 = next(i for i in inds if i["name"] == "SPY тренд")
assert "last_known" not in s2 and s2["hide_reason"].startswith("без данни от 14.12") and "вече не се брои" in s2["hide_reason"]
t3 = copy.deepcopy(FX["t16"])
for i in t3["indicators"]:
    if i["name"] in ("VIX", "Market Breadth (% над 40dMA)"):
        i["status"] = "red"                                                     # СИНТЕТИЧНО: два видими червени
o3 = th.apply_market_rule(t3, FX["dd16"], FX["t15"], dt.date(2026, 12, 16), dd_block={"blocked": False}, prev_date="2026-12-15")
assert o3["regime"] == "Cash" and o3["rule"]["cash"] and "SPY тренд (без данни — последно червен)" in o3["rule"]["line"], o3["rule"]["line"]
print("  ✓ над прага — „вече не се брои“; 2 видими + 1 пренесен червен → Cash")
print("ВСИЧКО МИНА")

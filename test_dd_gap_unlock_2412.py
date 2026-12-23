"""
24.12.2026 (gap-2412, т. 3): непроверен ден в прозореца (дупка, която НЕ се попълва) — distribution days са нечервени със сигурност, ако и горната граница (count_max:
проверените + непроверените) е под прага; тогава денят се брои за отключването на блока и условието е ✓. При горна граница ≥ прага — не се знае (блокът се държи).
До 24.12 всеки непроверен ден в 25-те сесии правеше деня „неизвестен“: блокът падаше чак по 10-те дни без данни, а условието не беше ✓ — Offensive спрян ~26 сесии.

СИНТЕТИЧЕН сценарий върху реалните функции (thermometer.apply_market_rule / _distribution_block): блокиран Offensive (червен ден преди D1), дупка D1 — никога
не се попълва (непроверени D1 и D2, докато са в прозореца), SPY над растяща 50DMA (единственото, което спира Offensive, са distribution days). Уредите — РЕАЛНИТЕ от брифа
от 23.12 (tests/fixtures/bar_record_briefs_2026-12-23.json), SPY тренд — подменен (СИНТЕТИЧНО).
Без мрежа, без data/. Пускане: python test_dd_gap_unlock_2412.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib, tempfile, datetime as dt
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_ddgap2412_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import thermometer as th, sessions
th._OVERRIDE_STATE_FILE = config.DATA_DIR / "regime_override_state.json"

BR = json.loads((ROOT / "tests" / "fixtures" / "bar_record_briefs_2026-12-23.json").read_text(encoding="utf-8"))["2026-12-23"]
base = {"indicators": copy.deepcopy(BR["thermometer"]["indicators"]), "overrides": [], "regime": "Offensive", "regime_by_count": "Offensive"}
for i in base["indicators"]:
    if i["name"] == "SPY тренд":
        i.update(value=750.0, ma50=740.0, ma50_prev=735.0, above_50dma=True, ma50_rising=True, trend_ok=True, status="green")      # СИНТЕТИЧНО
days, d = [], dt.date(2027, 1, 4)
while len(days) < 30:
    if sessions.is_session(d):
        days.append(d.isoformat())
    d += dt.timedelta(days=1)
G, G1 = days[0], days[1]
PATH = {"A": [8, 7, 7, 6, 6, 6, 5], "B": [8, 8, 8, 8, 7, 7, 6, 6, 6, 5]}


def dd_for(variant, k):
    win = days[max(0, k - config.DISTRIBUTION_DAYS_LOOKBACK + 1): k + 1]
    unc = [x for x in (G, G1) if x in win]
    p = PATH[variant]
    c = p[min(k, len(p) - 1)]
    return {"status": "red" if c >= config.DISTRIBUTION_DAYS_RED else "yellow" if c >= config.DISTRIBUTION_DAYS_YELLOW else "green", "count": c, "spy_count": c,
            "qqq_count": c - 1, "as_of": days[k], **({"unchecked": unc, "unchecked_n": {"SPY": len(unc), "QQQ": len(unc)}, "count_max": c + len(unc)} if unc else {})}


def run(variant):
    th._save_override_state({"distribution_block": {"blocked": True, "streak_nonred": 0, "last_date": "2026-12-31"}})
    prev, rows = {"regime": "Defensive", "rule": {"met": False, "streak": 0}}, []
    for k, day in enumerate(days):
        dd = dd_for(variant, k)
        out = th.apply_market_rule(copy.deepcopy(base), dd, prev_thermo=prev, today=dt.date.fromisoformat(day))
        st = th._load_override_state()["distribution_block"]
        cd = {c["key"]: c for c in out["rule"]["conditions"]}["dd"]
        rows.append({"day": day, "max": dd.get("count_max"), "blocked": st["blocked"], "streak": st.get("streak_nonred"), "ok": cd["ok"], "regime": out["regime"], "text": cd["text"]})
        prev = out
    return rows


print("── А: 8, 7, 7, 6 … проверени + 2 непроверени (D1, D2) — горната граница 9, 9, 9, 8 … ──")
a = run("A")
assert [r["ok"] for r in a[:3]] == [False, False, False] and all(r["blocked"] for r in a[:3]), a[:3]        # блокът — „distribution days червени … по хистерезис“ ✗; 9 = не се знае
assert a[3]["blocked"] and a[3]["streak"] == 1 and not a[4]["blocked"] and a[4]["streak"] == 2, a[3:5]       # 6 + 2 = 8 < 9 — нечервени със сигурност: 1 от 2, 2 от 2 → пада
assert a[4]["ok"] is True and a[4]["text"].startswith("distribution days не са червени ✓ (04.01, 05.01 не са проверени, но и с тях — SPY от 6 до 8"), a[4]["text"]
first_a = next(r["day"] for r in a if r["regime"] == "Offensive")
assert first_a == "2027-01-11", first_a                                                                        # условията — 08.01 (ден 1 от 2) и 11.01 → Offensive
print(f"  ✓ блокът пада на {a[4]['day']} (2 нечервени), Offensive — {first_a} (до 24.12: 11.02 — след като дупката излезе от 25-те сесии)")

print("── Б: 8, 8, 8, 8, 7, 7, 6 … — горната граница 10 / 9 шест сесии (не се знае), после 8 ──")
b = run("B")
assert all(r["blocked"] and r["streak"] == 0 for r in b[:6]), b[:6]                                           # не се знае — броят не мърда
assert b[6]["streak"] == 1 and not b[7]["blocked"], b[6:8]
first_b = next(r["day"] for r in b if r["regime"] == "Offensive")
assert first_b == "2027-01-14", first_b
print(f"  ✓ 6 сесии „не се знае“ — блокът се държи; после 8 < 9 — пада на {b[7]['day']}, Offensive — {first_b}")
print("OK")

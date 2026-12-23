"""
23.12.2026 (пакет 23.12, А2 / А3): денят без цена или обем не е „не е distribution day“, а „не е проверен“; шапката — ✓ само за проверено; без IEI/HYG — „override: без данни“.
РЕАЛНО: tests/fixtures/stale_2026-12-23.json (SPY / QQQ — дневните с реда без Close за 22.12, 5-мин. бари, отделната заявка за 22.12);
tests/fixtures/thermo_2026-12-23.json (термометърът и distribution days от брифа 23.12 07:30).
СИНТЕТИЧНО (означено на реда): състоянието на блока в т. 3 (блокиран, 1 нечервен ден).
Пускане: python test_dd_unchecked_2312.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib, tempfile
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import pandas as pd
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_dd2312_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import entry_timing as et, bar_assembly as ba, thermometer as th, main_page, regime_claims as rc
th._OVERRIDE_STATE_FILE = config.DATA_DIR / "regime_override_state.json"

FX = json.loads((ROOT / "tests" / "fixtures" / "stale_2026-12-23.json").read_text(encoding="utf-8"))
T23 = json.loads((ROOT / "tests" / "fixtures" / "thermo_2026-12-23.json").read_text(encoding="utf-8"))


def frame(key, src=None):
    d = (src or FX)[key]
    idx = pd.DatetimeIndex(pd.to_datetime(d["t"]))
    idx = idx.tz_localize("America/New_York") if idx.tz is None else idx.tz_convert("America/New_York")
    return pd.DataFrame({c: [float("nan") if v is None else v for v in d[c]] for c in ("Open", "High", "Low", "Close", "Volume", "Dividends") if c in d}, index=idx)


class _T:
    def __init__(self, s): self.s = s
    def history(self, **kw): return frame(f"{self.s.lower()}_40d")
class _YF:
    Ticker = _T


def evaluate(expected="2026-12-22", assembled=False):
    et.yf, et.EXPECTED_SESSION, et.MISSED_SESSIONS = _YF, expected, []
    ba.PATCHES.clear()
    if assembled:
        ba.prepare(["2026-12-22"], ["SPY", "QQQ"], fetch=lambda s, a, b: frame(f"{s.lower()}_5m"))
    try:
        return et.evaluate_distribution_days()
    finally:
        ba.PATCHES.clear()


print("── 1. РЕАЛНО: 22.12 без цена, без сглобен бар → „не е проверен“; 16.11 пак излиза от прозореца ──")
dd = evaluate()
assert dd["spy_count"] == 7 and dd["qqq_count"] == 7 and dd["unchecked"] == ["2026-12-22"] and dd["unchecked_n"] == {"SPY": 1, "QQQ": 1} and dd["count_max"] == 8, dd
assert dd["label"].startswith("SPY 7 или 8 / QQQ 7 или 8 (последни 25 сесии) · не е проверен: 22.12 (Yahoo — без цена или обем)"), dd["label"]
assert dd["change_text"] == "SPY и QQQ 22.12: не е проверен (Yahoo — без цена или обем за деня) и −1 (16.11 излезе от 25-те сесии)", dd["change_text"]
assert dd["as_of"] == "2026-12-21" and dd["status"] == "yellow"
print(f"  ✓ «{dd['label']}» · «{dd['change_text']}»")

print("── 2. РЕАЛНО: със сглобения бар — проверен: SPY −0.38%, QQQ −1.30%, обемът под 21.12 → не е distribution day, броят 7 ──")
da = evaluate(assembled=True)
assert "unchecked" not in da and da["spy_count"] == 7 and da["qqq_count"] == 7, da
assert da["changes"]["SPY"]["last"] == {"date": "2026-12-22", "pct": -0.38, "vol_up": False, "dd": False} and da["changes"]["QQQ"]["last"]["pct"] == -1.3
print(f"  ✓ «{da['change_text']}»")

print("── 3. блокът (СИНТЕТИЧНО: блокиран, 1 нечервен): непроверен ден се брои за нечервен само ако и с него е под прага (24.12, gap-2412, т. 3) ──")
th._save_override_state({"distribution_block": {"blocked": True, "streak_nonred": 1, "last_date": "2026-12-21"}})
b = th._distribution_block(dd, "2026-12-22")
assert b["blocked"] is False and b["nonred_days"] == 2, b                                       # 7 + 1 непроверен = най-много 8 < 9 — нечервен със сигурност; 23.12: държеше (1/2, no_data)
dd9 = {**dd, "spy_count": 8, "count": 8, "count_max": 9}                                         # СИНТЕТИЧНО: 8 + 1 непроверен — може да е 9
th._save_override_state({"distribution_block": {"blocked": True, "streak_nonred": 1, "last_date": "2026-12-21"}})
b9 = th._distribution_block(dd9, "2026-12-22")
assert b9["blocked"] is True and b9["nonred_days"] == 1 and b9["kind"] == "no_data", b9          # не се знае — броят остава 1 от 2, блокът се държи
th._save_override_state({"distribution_block": {"blocked": True, "streak_nonred": 1, "last_date": "2026-12-21"}})
b2 = th._distribution_block(da, "2026-12-22")
assert b2["blocked"] is False and b2["nonred_days"] == 2, b2                                    # проверен нечервен ден — брои се
assert th.dd_known(dd) == "nonred" and th.dd_known(dd9) is None and th.dd_known(da) == "nonred" and th.dd_known(None) is None
print("  ✓ 7 или 8 — нечервен със сигурност, 2 от 2, пада; 8 или 9 — не се знае, 1 от 2, държи; проверен — 2 от 2, пада")

print("── 4. РЕАЛНО (23.12 07:30): шапката — ✓ само за проверено ──")
t = copy.deepcopy(T23["thermometer"]); t.pop("rule", None)
out = th.apply_market_rule(t, dd, dd_block={"blocked": False})
conds = {c["key"]: c for c in out["rule"]["conditions"]}
assert conds["trend"]["ok"] is None and conds["trend"]["text"].startswith("SPY тренд: без данни"), conds["trend"]
assert conds["override"] == {"key": "override", "ok": None, "text": "override: без данни за IEI/HYG — не може да се провери"}, conds["override"]      # до 23.12: „няма override ✓“
assert conds["dd"] == {"key": "dd", "ok": True, "text": "distribution days не са червени ✓ (22.12 не е проверен, но и с него — SPY 7 или 8, QQQ 7 или 8, под 9)"}, conds["dd"]   # 23.12: ok None; 24.12 (т. 3): най-много 8 < 9
assert out["rule"]["met"] is False and out["regime"] == "Defensive" and out["rule"]["line"].count("✓") == 1 and "не са червени ✓" in out["rule"]["line"], out["rule"]["line"]   # ✓ — само distribution days (т. 3)
co = out["rule"]["credit_override"]
assert co["unknown"] is True and co["pressure_eff"] is None and co["verdict"] == "→ не може да се провери (скок: няма данни)", co
br = {"thermometer": out, "distribution_days": dd, "date": "2026-12-23"}
h = main_page.header(br)
assert [p["text"] for p in h["parts"]][:3] == ["SPY — без данни", "override: без данни за IEI/HYG", "distribution days не са червени ✓"], h["parts"]
assert all(p["ok"] is None for p in h["parts"][:2]) and h["parts"][2]["ok"] is True
out9 = th.apply_market_rule(copy.deepcopy(t), dd9, dd_block={"blocked": False})                 # СИНТЕТИЧНО: 8 или 9 — „не е проверен“, без ✓
c9 = {c["key"]: c for c in out9["rule"]["conditions"]}
assert c9["dd"] == {"key": "dd", "ok": None, "text": "distribution days: 22.12 не е проверен — SPY 8 или 9, QQQ 7 или 8 (червено от 9)"}, c9["dd"]
assert [p["text"] for p in main_page.header({"thermometer": out9, "distribution_days": dd9, "date": "2026-12-23"})["parts"]][2] == "distribution days: 22.12 не е проверен"
m = rc.margin(out, dd)
assert not any("distribution days не са сред тях" in p for p in m["parts"]), m["parts"]                 # непроверено не е „червено“
assert any("override само при кредитен натиск — сега не се проверява (няма данни)" in p for p in m["parts"]), m["parts"]
print(f"  ✓ одитът: «{out['rule']['line']}»")
print(f"  ✓ главната: {' · '.join(p['text'] for p in h['parts'])}")

print("── 5. РЕАЛНО: проверен ден — както досега ──")
out2 = th.apply_market_rule(copy.deepcopy(t), da, dd_block={"blocked": False})
c2 = {c["key"]: c for c in out2["rule"]["conditions"]}
assert c2["dd"] == {"key": "dd", "ok": True, "text": "distribution days не са червени ✓"}
print("  ✓ «distribution days не са червени ✓»")
print("\nВсички проверки минаха.")

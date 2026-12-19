"""
19.12.2026 (пакет 19.12, А4): „Отпаднаха“ — причината от днешните барове, и за тикър без запис в книгата. На 18.12 „Отпаднаха: LSCC — няма данни — причината не е записана
в брифа“: причината на GLB идваше само от книгата, а LSCC го нямаше в нея (А1). Измерено 20.11–18.12: 65 отпаднали, 1 без причина.

РЕАЛНО: tests/fixtures/books_repair_2026-12-18.json (GLB картите от брифовете на 15.12 и 17.12; дневни бари на Yahoo до 18.12).
СИНТЕТИЧНО (означено): т. 2 — 21 сесии, без бари, причините на Kullamägi, висяща сделка.
Пускане: python test_dropped_reason_bars.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import pandas as pd
from src import glb_screener as gs, qm_breakout as qm, render
FX = json.loads((ROOT / "tests" / "fixtures" / "books_repair_2026-12-18.json").read_text(encoding="utf-8"))
B = FX["bars"]
idx = pd.to_datetime(B["dates"])

print("── 1. РЕАЛНО: причината на отпадналите GLB карти — от барове, без запис в книгата ──")
B17 = FX["briefs"][3]
card = {c["ticker"]: c for c in B17["glb_candidates"]}
b5 = pd.DataFrame({c: B["LSCC"][c] for c in ("Open", "High", "Low", "Close")}, index=idx)
why = gs.gone_reason(b5, card["LSCC"], "2026-12-18")
assert why == "+15.5% над линията $157.01 ($181.36 на 17.12) — над +10% (картата е само за свеж пробив)", why
yb = pd.DataFrame({c: B["YUM"][c] for c in ("Open", "High", "Low", "Close")}, index=idx)
assert gs.gone_reason(yb, FX["briefs"][1]["glb_candidates"][[c["ticker"] for c in FX["briefs"][1]["glb_candidates"]].index("YUM")], "2026-12-17") == "затвори под линията $170.14 на 15.12 ($168.40)"
br = {"date": "2026-12-18", "novelty": {"glb_momentum": {"dropped": ["LSCC"]}}, "backtest": {}, "glb_status": {"ok": True, "gone": {"LSCC": why}}}
assert render.dropped_reasons("glb_momentum", ["LSCC"], br) == [{"ticker": "LSCC", "why": why}]
assert "няма данни" in render.dropped_reasons("glb_momentum", ["LSCC"], {**br, "glb_status": {"ok": True}})[0]["why"]      # преди (живият бриф от 18.12)
print(f"  ✓ LSCC — {why}")

print("── 2. СИНТЕТИЧНО: останалите причини ──")
flat = pd.DataFrame({c: [101.0] * 40 for c in ("Open", "High", "Low", "Close")}, index=pd.bdate_range("2026-10-20", periods=40))
assert "сесии, над 20" in gs.gone_reason(flat, {"line": 100.0, "since_bar": "2026-10-28"})
assert gs.gone_reason(flat.iloc[:0], {"line": 100.0}) == "няма дневни бари от Yahoo днес"
f = {"n": 10}
assert qm.candidate_or_reason(f, 5, 0.9, {}) == (None, "кратка история") and qm.check_candidate(f, 5, 0.9, {}) is None
assert render.dropped_reasons("qm", ["ABC"], {"qm_diag": {"gone": {"ABC": "затвори под SMA10 / SMA20"}}})[0]["why"] == "вече не е кандидат: затвори под SMA10 / SMA20"
assert render.dropped_reasons("glb_classic", ["CART"], {"deals_pending_scan": [{"ticker": "CART"}]})[0]["why"] == "M&A сделка в процес — извън скенера"
print("  ✓")
print("ВСИЧКО МИНА")

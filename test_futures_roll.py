"""
17.12.2026 (пакет 17.12, Б7): ES / NQ в седмицата на тримесечното ролване — по следващия договор (цената и затварянето от един договор).
РЕАЛНО: tests/fixtures/yahoo_5m_futures_roll_2026-12-14.json — 5-мин. бари ES=F, ESH27.CME, NQ=F, NQH27.CME (11.12 14:00–16:00 и 14.12 00:00–09:00 Ню Йорк).
На 14.12 в 15:05 карето показа ES +1.26% (ES=F вече мартенски, затварянето 11.12 — декемврийско); мартенски срещу мартенски — +0.32% (SPY на 14.12: +0.32%).
Пускане: python test_futures_roll.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import pandas as pd
import config
from src import futures_roll as fr, preopen, overnight
FX = json.loads((ROOT / "tests" / "fixtures" / "yahoo_5m_futures_roll_2026-12-14.json").read_text(encoding="utf-8"))
frames = {s: pd.DataFrame({c: FX[s][c] for c in ("Open", "High", "Low", "Close", "Volume")}, index=pd.DatetimeIndex(FX[s]["t"]).tz_localize("America/New_York"))
          for s in ("ES=F", "ESH27.CME", "NQ=F", "NQH27.CME")}
now = pd.Timestamp("2026-12-14 08:56", tz="America/New_York").tz_convert("UTC")

print("── 1. прозорецът и договорите ──")
assert fr.third_friday(2026, 12).isoformat() == "2026-12-18" and fr.third_friday(2027, 3).isoformat() == "2027-03-19"
assert fr.contracts("2026-12-14") == {"ES=F": "ESH27.CME", "NQ=F": "NQH27.CME"} and fr.contracts("2026-12-07") == {} and fr.contracts("2026-12-21") == {}
assert fr.contracts("2027-03-12") == {"ES=F": "ESM27.CME", "NQ=F": "NQM27.CME"}
print("  ✓ 08–18.12 → H27; 12.03.2027 → M27; извън прозореца — ES=F")

print("── 2. РЕАЛНО: 14.12 08:56 — старото (ES=F) и новото (ESH27) ──")
old = preopen.premarket_point(frames["ES=F"], now)
assert round((old["pm_price"] / old["prev_close"] - 1) * 100, 2) == 1.23                     # ES=F: 7 154.00 срещу декемврийските 7 067.25 (в карето — +1.26% по бара в 08:55 → 7 156.50)
blk = preopen.market_block(frames, None, now)
es = blk["futures"][0]
assert (es["chg_pct"], es["price"], es["prev_close"], es["contract"]) == (0.32, 7154.0, 7131.25, "ESH27.CME"), es
assert blk["text"][0].startswith("Фючърси: ES (S&P 500) +0.32% (7 154.00 в 08:55; мартенски срещу мартенски (ESH27) — смяна на договора, падеж 18.12)"), blk["text"][0]
print("  ✓", blk["text"][0][:140], "…")

print("── 3. РЕАЛНО: „Нощта“ — същото ──")
rows = overnight.market_rows(frames, now, "2026-12-11")
assert rows[0]["chg_pct"] == 0.32 and "мартенски срещу мартенски (ESH27)" in rows[0]["text"], rows[0]["text"]
print("  ✓", rows[0]["text"])

print("── 4. без бари на договора / изключено — ES=F както досега ──")
f2 = {k: v for k, v in frames.items() if k != "ESH27.CME"}
assert preopen.market_block(f2, None, now)["futures"][0].get("contract") is None
config.FUTURES_ROLL_FIX = False
assert preopen.market_block(frames, None, now)["futures"][0]["chg_pct"] == 1.23
config.FUTURES_ROLL_FIX = True
print("ВСИЧКО МИНА")

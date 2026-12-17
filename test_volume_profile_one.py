"""
17.12.2026 (пакет 17.12, В4): AJG загуби собствения 5-мин. профил на обема (14.12 — общ профил, праг до 12:00 40% вместо 34%).
Причина: yfinance 1.x връща колони MultiIndex (тикър, поле) и за ЕДИН тикър, а fetch_profiles четеше df["Volume"] при един тикър → KeyError → None.
Всеки ден с една аларма е бил по общия профил: CSX 18.11, CROX 20.11, WMG 23.11, CSX 02.12, LLY 03.12, AJG 14.12.
РЕАЛНО: tests/fixtures/yahoo_5m_ajg_2026-12-17.json (5-мин. Volume на AJG, свален на 17.12). СИНТЕТИЧНО (означено): плоските колони — старата форма на yfinance.
Пускане: python test_volume_profile_one.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib, io, contextlib
import pandas as pd
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
from src import volume_alarm as va
FX = json.loads((ROOT / "tests" / "fixtures" / "yahoo_5m_ajg_2026-12-17.json").read_text(encoding="utf-8"))
v = pd.Series(FX["volume"], index=pd.to_datetime(FX["index"], utc=True), dtype=float)
multi = pd.DataFrame({("AJG", "Volume"): v.values}, index=v.index); multi.columns = pd.MultiIndex.from_tuples(multi.columns)
flat = pd.DataFrame({"Volume": v.values}, index=v.index)                     # СИНТЕТИЧНО: старата форма — плоски колони
with contextlib.redirect_stdout(io.StringIO()):
    one = va.fetch_profiles(["AJG"], download=lambda ts: multi)
    old = va.fetch_profiles(["AJG"], download=lambda ts: flat)
assert one["AJG"] == {"10:30": 0.162, "12:00": 0.342, "14:00": 0.534, "days": 19}, one
assert old["AJG"] == one["AJG"]
two = pd.concat({"AJG": pd.DataFrame({"Volume": v.values}, index=v.index), "XYZ": pd.DataFrame({"Volume": v.values}, index=v.index)}, axis=1)
with contextlib.redirect_stdout(io.StringIO()):
    assert va.fetch_profiles(["AJG", "XYZ"], download=lambda ts: two)["XYZ"] == one["AJG"]
card = {"ticker": "AJG", "setup": {"buy_stop": 296.0}, "avg_volume_50d": 1544802}                 # нивото и средният обем — от картата на 14.12 (2.32 млн = 1.5×)
a = va.alarm(card, one["AJG"])
print("  ✓", a["text"] if a else a)
assert a and a.get("source") == "own"
print("ВСИЧКО МИНА")

"""
23.12.2026 (пакет 23.12, А1 / А4 / А5): денят без цена от Yahoo — ред без Close е липсващ ден навсякъде; отделна заявка само за деня го попълва.
РЕАЛНО: tests/fixtures/stale_2026-12-23.json — Yahoo, свалено на 23.12 сутринта: обичайната заявка (period) дава за 22.12 обем и Open / High / Low без Close;
отделната (start=22.12, end=23.12) — пълния бар (SPY Close 728.70); 5-мин. бари SPY / QQQ 21–22.12.
СИНТЕТИЧНО (означено на реда): празната втора заявка в т. 3 и фалшивият TickerBase.history в т. 4 (подава реалните кадри, без мрежа).
Пускане: python test_day_fill_2312.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib, math, datetime as dt
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import pandas as pd
import config
from src import day_fill as df_, bar_assembly as ba, bar_freshness as bf, entry_timing as et, thermometer as th

FX = json.loads((ROOT / "tests" / "fixtures" / "stale_2026-12-23.json").read_text(encoding="utf-8"))
DAY = "2026-12-22"


def frame(key, tz="America/New_York", src=None):
    d = (src or FX)[key]
    cols = [c for c in ("Open", "High", "Low", "Close", "Adj Close", "Volume", "Dividends") if c in d]
    idx = pd.DatetimeIndex(pd.to_datetime(d["t"]))
    idx = idx.tz_localize(tz) if idx.tz is None else idx.tz_convert(tz)
    return pd.DataFrame({c: [float("nan") if v is None else v for v in d[c]] for c in cols}, index=idx)


def explicit(sym, adj=False):
    f = frame(f"{sym}|{int(adj)}", src=FX["explicit_2212"])
    return {c: float(f[c].iloc[-1]) for c in df_.PRICE_COLS if c in f.columns}


print("── 1. РЕАЛНО: обичайната заявка — ред за 22.12 с обем и без Close; отделната — с Close ──")
spy = frame("spy_1y")
assert str(spy.index[-1].date()) == DAY and math.isnan(spy["Close"].iloc[-1]) and spy["Volume"].iloc[-1] == 41289498
assert round(explicit("SPY")["Close"], 2) == 728.70
filled, what = df_.apply(spy, "SPY", DAY, lambda s: explicit("SPY", True))
assert what == "filled" and round(filled["Close"].iloc[-1], 2) == 728.70 and len(filled) == len(spy) and filled["Volume"].iloc[-1] == 41289498
dropped, what2 = df_.apply(spy, "SPY", DAY, None)
assert what2 == "dropped" and str(dropped.index[-1].date()) == "2026-12-21" and len(dropped) == len(spy) - 1
print(f"  ✓ попълнен: 22.12 Close {filled['Close'].iloc[-1]:.2f} (обемът остава {int(filled['Volume'].iloc[-1]):,}); без втора заявка — редът се маха, последен 21.12")

print("── 2. РЕАЛНО: А1 — сглобеният бар се слага, макар Yahoo да дава ред без цена за 22.12 ──")
m5 = {s: frame(f"{s.lower()}_5m") for s in ("SPY", "QQQ")}
assert ba.prepare([DAY], ["SPY", "QQQ"], fetch=lambda s, a, b: m5[s]) == {"SPY": [DAY], "QQQ": [DAY]}
h40 = frame("spy_40d")
assert math.isnan(h40["Close"].iloc[-1])                                              # преди 23.12: последната дата 22.12 „я има“ → patch не слагаше нищо
p = ba.patch(h40, "SPY")
assert p.attrs.get("assembled") == [DAY] and not math.isnan(p["Close"].iloc[-1]) and abs(p["Close"].iloc[-1] - 728.70) < 0.3, (p.tail(2), p.attrs)
w = et.dd_window(p["Close"], p["Volume"], config.DISTRIBUTION_DAYS_LOOKBACK)
assert w["last"]["date"] == DAY and not math.isnan(w["last"]["pct"]), w["last"]
print(f"  ✓ сглобен 22.12: Close {p['Close'].iloc[-1]:.2f} (истинският 728.70); distribution days — последният ден {w['last']['date']} {w['last']['pct']:+.2f}%, не NaN")

print("── 3. РЕАЛНО: втората заявка преди изчакването (А5); СИНТЕТИЧНО: празна втора заявка ──")
def as_download(frames):
    return pd.concat({t: f.tz_localize(None) for t, f in frames.items()}, axis=1)
basket = list(dict.fromkeys(("SPY",) + tuple(config.BAR_FRESHNESS_PROBE)))
stale = as_download({t: frame("spy_40d") for t in basket})                           # всички — като SPY: 22.12 без Close
fresh = as_download({t: frame("SPY|0", src=FX["explicit_2212"]) for t in basket})
r = bf.probe_both(dt.date(2026, 12, 23), fetch=lambda ts: stale, fetch2=lambda ts, a, b: fresh)
assert r["ok"] is True and r["second"] is True and r["first"]["spy_last"] == "2026-12-21" and r["spy_last"] == DAY, r
r0 = bf.probe_both(dt.date(2026, 12, 23), fetch=lambda ts: stale, fetch2=lambda ts, a, b: stale.iloc[:0])
assert r0["ok"] is False and r0["second_tried"]["basket_fresh"] == 0 and r0["data_from"] == "2026-12-21", r0
slept = []
d = bf.wait_for_fresh(dt.date(2026, 12, 23), fetch=lambda ts: stale, sleep=slept.append, clock=lambda: 0.0, fetch2=lambda ts, a, b: fresh)
assert d["ok"] and d["second"] and d["attempts"] == 1 and slept == [], d                # без 20-минутното чакане
assert bf.probe_both(dt.date(2026, 12, 23), fetch=lambda ts: stale)["ok"] is False      # тестовете с fetch и без fetch2 — без втора заявка (както до 23.12)
print("  ✓ обичайната — 21.12; отделната — 22.12 → ok от първия опит, без чакане; празна втора → застоял (както досега)")

print("── 4. СИНТЕТИЧЕН TickerBase.history (подава реалните кадри): обвивката — SPY тренд по 22.12 (А4) ──")
from yfinance.base import TickerBase
real_orig = TickerBase.history
calls = []
def fake(self, *a, **kw):
    calls.append((self.ticker, kw.get("period"), kw.get("start"), kw.get("auto_adjust", True)))
    if kw.get("start") == DAY:
        return frame(f"{self.ticker}|{int(bool(kw.get('auto_adjust', True)))}", src=FX["explicit_2212"])
    return frame("spy_1y")
TickerBase.history = fake
try:
    ba.PATCHES.clear()
    df_.install(DAY, fill=True)
    t1 = th.spy_trend()
    assert t1.get("value") == 728.7 and t1.get("as_of") == DAY and not t1.get("hide"), t1
    assert ("SPY", None, DAY, True) in calls                                            # отделната заявка — със същия auto_adjust
    s1 = df_.summary()
    assert s1["day"] == DAY and s1["fill"] and s1["filled"] == ["SPY"] and s1["missing"] == [], s1
    df_.reset()
    assert TickerBase.history is fake                                                   # reset връща предишния history
    t0 = th.spy_trend()                                                                  # без обвивката и без сглобено: редът без цена е липсващ ден → 21.12 с датата му
    assert t0.get("value") == 731.48 and t0.get("as_of") == "2026-12-21" and not t0.get("hide"), t0     # до 23.12: NaN → „без данни“
    df_.install(DAY, fill=False)                                                        # втората заявка не намери деня → редът се маха; сглобеният бар се слага
    ba.prepare([DAY], ["SPY"], fetch=lambda s, a, b: m5[s])
    t2 = th.spy_trend()
    assert t2.get("assembled") == [DAY] and abs(t2["value"] - 728.7) < 0.3 and not t2.get("hide"), t2
    assert df_.summary()["dropped"] == ["SPY"]
    print(f"  ✓ до 23.12: SPY тренд — без данни; сега: {t1['label']} (22.12, отделната заявка); без нея — сглобеният {t2['value']}; без двете — 21.12 с датата")
finally:
    df_.reset()
    ba.PATCHES.clear()
    TickerBase.history = real_orig
assert TickerBase.history is real_orig and not df_.active()

print("── 5. обикновен ден — нищо не се пипа ──")
ok_frame = frame("spy_1y").iloc[:-1]
same, w5 = df_.apply(ok_frame, "SPY", DAY, None)
assert w5 is None and same is ok_frame
print("  ✓ кадър без ред без цена — същият обект, без промяна")
print("\nВсички проверки минаха.")

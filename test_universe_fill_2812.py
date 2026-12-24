"""
fixes-2812, т. 1 и 2 (24.12.2026): брифът в 07:30 мина в нощното обновяване на Yahoo — пробата (SPY + кошницата) видя 19 от 20 и каза „наред“, а 197 от 917 тикъра в
скрийнъра нямаха 23.12 (ред с обем и без Close). GLB, Kullamägi и книгите теглят по-късно — с 23.12 (CR в GLB — 231.49), а банерът „по бара от 22.12“ стоеше и над тях.
  1. day_fill.apply_last + bar_record.latest_row — последният ден по тикър: първо от реда, който пускането вече е записало (другият режим — само при същото предишно затваряне:
     ex-дивидент в деня → не), после отделна заявка за деня; обвивката (install(ufill=…)) — без чуждите борси;
  2. recompute: снимката на книгите отпреди утрото → recompute_base САМО когато след попълването още > 5% са стари; needed() — и „застоял универс“; main() — без
     recompute_base НЕ преизчислява (брифът от 24.12 — 21% стари и без такъв запис: новият код не го пипа и книгите не се записват двойно);
  3. bar_freshness.universe(section_dates=…) — всяка секция по своите данни; главната — предупреждение само над застоялата секция;
  4. breadth и груповото движение — само тикърите с бар за деня.
РЕАЛНО: tests/fixtures/universe_fill_2026-12-24.json (Yahoo, двата режима, свалено на 24.12 сутринта; MDT и CINF — ex-дивидент на 23.12) и
tests/fixtures/bar_freshness_brief_2026-12-24.json (живият бриф от 24.12). СИНТЕТИЧНО (означено на реда): празното Close на 23.12 (видът от нощното обновяване), подменените заявки.
Без мрежа, без data/. Пускане: python test_universe_fill_2812.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib, tempfile, io, contextlib, datetime as dt
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import numpy as np
import pandas as pd
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_ufill2812_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import day_fill as df_, bar_record as br, bar_freshness as bf, recompute as rc, main_page as mp, thermometer as th, data_warnings as dw

FX = json.loads((ROOT / "tests" / "fixtures" / "universe_fill_2026-12-24.json").read_text(encoding="utf-8"))
LIVE = json.loads((ROOT / "tests" / "fixtures" / "bar_freshness_brief_2026-12-24.json").read_text(encoding="utf-8"))
DAY, PREV = "2026-12-23", "2026-12-22"
q = lambda: contextlib.redirect_stdout(io.StringIO())


def frame(t, mode, upto=DAY, blank_last=False):
    rows = [r for r in FX[mode][t] if r["date"] <= upto]
    df = pd.DataFrame(rows).set_index("date")
    df.index = pd.to_datetime(df.index)
    if blank_last:                                                               # СИНТЕТИЧНО: видът от нощното обновяване — ред с обем, без Close
        df.loc[df.index[-1], ["Close"] + (["Adj Close"] if "Adj Close" in df.columns else [])] = np.nan
    return df


def last(t, mode, d=DAY):
    return next(r for r in FX[mode][t] if r["date"] == d)


print("── 1. последният ден по тикър (РЕАЛНИ кадри; празното Close — СИНТЕТИЧНО) ──")
br.reset(); br.set_days(DAY)
br.capture(frame("SHOP", "raw"), "SHOP", False)                                 # GLB / книгите по-късно в пускането: некоригираният ред с 23.12
br.capture(frame("MDT", "raw"), "MDT", False)
adj_shop = frame("SHOP", "adj", blank_last=True)
out, what, note = df_.apply_last(adj_shop, "SHOP", DAY, lambda s, p: br.latest_row(s, DAY, True, p), lambda s: None)
assert what == "record" and note == "other" and abs(out["Close"].iloc[-1] - last("SHOP", "adj")["Close"]) < 1e-3, (what, note, out["Close"].iloc[-1])   # записът — до 4 знака
print(f"  ✓ SHOP (коригиран кадър без 23.12) ← некоригираният ред от същото пускане: {out['Close'].iloc[-1]:.2f} = Yahoo след обновяването")
mdt_calls = []
out, what, note = df_.apply_last(frame("MDT", "adj", blank_last=True), "MDT", DAY, lambda s, p: br.latest_row(s, DAY, True, p),
                                  lambda s: mdt_calls.append(s) or {k: last("MDT", "adj")[k] for k in ("Open", "High", "Low", "Close", "Volume")})
assert what == "retry" and mdt_calls == ["MDT"] and "ex-дивидент или сплит" in note and abs(out["Close"].iloc[-1] - last("MDT", "adj")["Close"]) < 1e-6, (what, note)
print(f"  ✓ MDT (ex-дивидент на 23.12: {note[:70]}…) → отделната заявка")
out, what, _ = df_.apply_last(frame("PLTR", "raw", upto=PREV), "PLTR", DAY, None, lambda s: {k: last("PLTR", "raw")[k] for k in ("Open", "High", "Low", "Close", "Volume")})
assert what == "retry" and out.index[-1].date().isoformat() == DAY and abs(out["Close"].iloc[-1] - 207.83) < 0.01
out, what, _ = df_.apply_last(frame("ANET", "raw", upto=PREV), "ANET", DAY, None, lambda s: None)
assert what == "missing" and out.index[-1].date().isoformat() == PREV                                          # и отделната — без деня: кадърът — както е
out, what, _ = df_.apply_last(frame("CR", "raw"), "CR", DAY, None, lambda s: 1 / 0)
assert what is None                                                                                             # пълен кадър — нищо
out, what, _ = df_.apply_last(frame("CR", "raw", upto="2026-12-19"), "CR", DAY, None, lambda s: 1 / 0)
assert what is None                                                                                             # последният е преди предишната сесия — не е нощното обновяване
out, what, _ = df_.apply_last(frame("CR", "raw", upto=PREV), "CR", DAY, None, lambda s: 1 / 0, covers=False)
assert what is None                                                                                             # заявка, която свършва преди деня
print("  ✓ липсващ последен ред → добавен от отделната заявка; и тя без деня → както е; пълен / по-стар / заявка до 22.12 — без заявка")

print("── 2. обвивката: ufill в обикновен ден (СИНТЕТИЧЕН TickerBase.history — подава реалните кадри) ──")
from yfinance.base import TickerBase
real_orig = TickerBase.history
calls = []
def fake(self, *a, **kw):
    adj = bool(kw.get("auto_adjust", True)); mode = "adj" if adj else "raw"
    calls.append((self.ticker, kw.get("start"), adj))
    if kw.get("start") == DAY:                                                   # отделната заявка за деня — пълният бар
        return frame(self.ticker if self.ticker in FX[mode] else "SPY", mode).iloc[-1:]
    if self.ticker == "6324.T":
        return frame("SPY", mode, blank_last=True)                               # чужд — не се пипа
    return frame(self.ticker, mode, blank_last=self.ticker in ("SHOP", "PLTR"))
TickerBase.history = fake
try:
    import yfinance as yf
    df_.install(None, False, capture=True, ufill=DAY)
    br.reset(); br.set_days(DAY)
    s_adj = yf.Ticker("SHOP").history(period="3mo", auto_adjust=True)          # първо коригираният (breadth) — няма запис → отделна заявка
    s_raw = yf.Ticker("SHOP").history(period="2y", auto_adjust=False)          # после скрийнърът — от записа на пускането (коригираният ред, същото предишно)
    t_fx = yf.Ticker("6324.T").history(period="3mo", auto_adjust=True)
    u = df_.ufill_summary()
    assert s_adj["Close"].iloc[-1] == s_adj["Close"].iloc[-1] and s_raw["Close"].iloc[-1] == s_raw["Close"].iloc[-1], (s_adj.tail(1), s_raw.tail(1))
    assert ("SHOP", DAY, True) in calls and ("SHOP", DAY, False) not in calls, calls                             # некоригираният — без втора заявка
    assert u["day"] == DAY and u["retry"] == 1 and u["record"] == 1 and u["missing_n"] == 0, u
    assert t_fx["Close"].isna().iloc[-1] and not any(c[0] == "6324.T" and c[1] == DAY for c in calls)          # чуждите борси — както са
    print(f"  ✓ SHOP: коригираният — от отделната заявка, некоригираният — от записа на пускането (1 заявка за двата); 6324.T — не се пипа; {u}")
finally:
    df_.reset(); br.reset()
    TickerBase.history = real_orig
assert TickerBase.history is real_orig

print("── 3. преизчисляването в 14:05 (РЕАЛНО: брифът от 24.12) ──")
n = rc.needed(LIVE)
assert n and n["kind"] == "universe" and n["stale"] == 197 and n["n"] == 917 and n["expected"] == DAY and n["data_from"] == PREV, n
assert rc.needed({**LIVE, "recomputed": {"at": "14:05"}}) is None
low = json.loads(json.dumps(LIVE)); low["bar_freshness"]["universe"].update(stale=30, share=0.0327)
assert rc.needed(low) is None                                                                                   # до 5% — без преизчисляване
day = "2026-12-24"
(config.DATA_DIR / f"{day}.json").write_text(json.dumps(LIVE), encoding="utf-8")
ran, probed = [], []
NOW = dt.datetime(2026, 12, 24, 13, 5, tzinfo=dt.timezone.utc)                   # 14:05 Берлин = 08:05 Ню Йорк
with q():
    code = rc.main(NOW, run_fn=lambda **k: ran.append(k) or {}, probe_fn=lambda *a, **k: probed.append(a) or {"ok": True})
assert code == 0 and ran == [] and probed == [] and not rc.has_base(day), (code, ran, probed)
print("  ✓ брифът от 24.12 (197 от 917, без recompute_base) — НЕ се преизчислява, Yahoo дори не се пита; книгите не се пипат")
note = rc.note(LIVE)
assert note.startswith("Сутрешният бриф е с 197 от 917 тикъра по бара от 22.12 (Yahoo нямаше 23.12 за тях) и преди отварянето не е преизчислен"), note
(config.DATA_DIR / "backtest_tracker.json").write_text('{"A": 1}', encoding="utf-8")                          # СИНТЕТИЧНО: книгите преди утрото
rc.begin_morning(day, stale=False)
(config.DATA_DIR / "backtest_tracker.json").write_text('{"A": 1, "B": 2}', encoding="utf-8")                  # утрото записва
assert not rc.has_base(day) and rc.commit_snapshot(day) and rc.has_base(day)
assert json.loads((config.DATA_DIR / rc.BASE_NAME).read_text(encoding="utf-8"))["files"]["backtest_tracker.json"] == '{"A": 1}'
with q():
    code = rc.main(NOW, run_fn=lambda **k: ran.append(k) or {}, probe_fn=lambda *a, **k: probed.append(a) or {"ok": False})
assert code == 0 and ran == [] and len(probed) == 1                                                             # с основа, но Yahoo още ги няма → не
assert rc.commit_snapshot("2026-12-23") is False                                                                # снимка за друг ден — не
print("  ✓ сутринта по новия код: снимката отпреди утрото → recompute_base само при > 5% стари след попълването; Yahoo още без тях → не")
got = bf.probe_tickers(DAY, ["SHOP", "PLTR", "ANET"], 917, fetch=lambda ts, a, b: {t: frame(t, "raw").iloc[-1:] for t in ts[:2]})
assert got["found"] == 2 and got["left"] == 1 and got["ok"], got
print(f"  ✓ проверката в 14:05: {got}")

print("── 4. всяка секция по своите данни (РЕАЛНО: картите от 24.12) ──")
bf.LAST_DIAG.clear(); bf.LAST_DIAG.update(expected=DAY)
scr = {t: (PREV if t in ("SHOP", "PLTR", "ANET", "CR", "HLT") else DAY) for t in ["SHOP", "PLTR", "ANET", "CR", "HLT", "SPY", "AAPL", "MSFT"]}   # СИНТЕТИЧНО: 5 от 8
u = bf.universe(scr, {"CANSLIM": ["SHOP", "PLTR", "ANET"], "GLB": ["CR"], "книгите (отворени)": ["HLT", "CR"]}, dt.date(2026, 12, 24),
                section_dates={"GLB": {"CR": DAY, "LYV": DAY}, "книгите (отворени)": {"HLT": DAY, "CR": DAY}})
assert u["stale_by_section"] == {"CANSLIM": ["SHOP", "PLTR", "ANET"]} and u["stale_cards"] == ["SHOP", "PLTR", "ANET"] and u["stale"] == 5, u
assert "GLB" not in bf.message({"ok": True, "universe": u}) and "CANSLIM — SHOP, PLTR, ANET" in bf.message({"ok": True, "universe": u})
old_mk = mp.scan_warnings({"bar_freshness": LIVE["bar_freshness"]})                              # РЕАЛНО: брифът от 24.12 (старият stale_by_section — и GLB: CR)
new_bf = {**LIVE["bar_freshness"], "universe": {**LIVE["bar_freshness"]["universe"], "stale_by_section": u["stale_by_section"], "section_stale": {}}}
mk = mp.scan_warnings({"bar_freshness": new_bf})
assert mk["canslim"] == ["197 от 917 тикъра — по бара от 22.12 (Yahoo не даде 23.12); сред картите: SHOP, PLTR, ANET"] and not mk["qm"] and not mk["glb"] and not mk["ep"], mk
assert not any("по бара от" in x for x in old_mk["qm"])                                                         # до 24.12: „по бара от 22.12“ над CANSLIM, Kullamägi и GLB
qm_old = {**new_bf, "universe": {**new_bf["universe"], "section_stale": {"Kullamägi": {"stale": 150, "n": 900, "from": PREV}}}}
assert mp.scan_warnings({"bar_freshness": qm_old})["qm"] == ["150 от 900 тикъра — по бара от 22.12 (Yahoo не даде 23.12)"]
assert not mp.scan_warnings({"bar_freshness": {**new_bf, "universe": {**new_bf["universe"], "section_stale": {"GLB": {"stale": 2, "n": 900, "from": PREV}}}}})["glb"]   # фонът — без
stale_day = {"ok": False, "expected": DAY, "data_from": PREV}
assert all(mp.scan_warnings({"bar_freshness": stale_day})[k] == ["по бара от 22.12 — Yahoo не даде 23.12"] for k in ("canslim", "qm", "glb"))     # застоял ден — както досега
print(f"  ✓ GLB (CR — 23.12 в данните на GLB) и книгите — вън; главната: «{mk['canslim'][0]}» само над CANSLIM; застоял ден — над трите, както досега")

print("── 5. breadth — само тикърите с бар за деня (РЕАЛНИ кадри, 2 от 7 без 23.12 — СИНТЕТИЧНО) ──")
TK = list(FX["adj"])
def fake_dl(batch, **kw):
    return pd.concat({t: frame(t, "adj", blank_last=t in ("SHOP", "PLTR")) for t in batch}, axis=1)
th.yf = type("Y", (), {"download": staticmethod(fake_dl)})
th.day_universe = lambda *a, **k: list(TK)
th.time.sleep = lambda s: None
old_min = config.BREADTH_MIN_VALID_TICKERS; config.BREADTH_MIN_VALID_TICKERS = 1
try:
    with q():
        b = th.market_breadth()
finally:
    config.BREADTH_MIN_VALID_TICKERS = old_min
assert b["universe_size"] == 5 and b.get("stale_n") == 2 and b["missing_n"] == 2 and b["as_of"] == DAY, b
w = dw._breadth_warning({**b, "universe_total": 917, "universe_size": 720, "missing_n": 197, "stale_n": 197})
assert w and "197 — без бар за деня (Yahoo не ги беше обновил), вън от броя" in w[0]["message"], w
print(f"  ✓ {b['label']} — върху {b['universe_size']} с бар за 23.12; {b['stale_n']} — вън от броя (банерът го казва)")
print("OK")

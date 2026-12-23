"""
23.12.2026 вечерта (gap-2312): дупка В СРЕДАТА на дневните бари — не само последната сесия.

РЕАЛНО: tests/fixtures/bar_gap_2026-12-23.json — Yahoo на 23.12 в 14:55 Ню Йорк, в хода на сесията (captured_utc 19:55 UTC; барът за 23.12 е частичен): period=3mo за SPY + кошницата на проверката
(BAR_FRESHNESS_PROBE) — 21.12 → 23.12, 22.12 го НЯМА; отделната заявка само за 22.12 (start / end) — празна; Ticker.history(period="40d") за SPY / QQQ (формата на
distribution days) — пак без 22.12; start=19.12 — без 22.12; 60-мин. бари за 22.12 — има (само броят и крайните стойности).
РЕАЛНО и: tests/fixtures/stale_2026-12-23.json, explicit_2212 — отделната заявка за 22.12 СУТРИНТА на 23.12 (SPY 728.70) — стойностите на попълнения ред.
СИНТЕТИЧНО (означено на реда): че тази заявка отговаря за всичките 20 тикъра със същия ред (т. 1), подменената TickerBase.history (т. 2),
нормалният ден в т. 1 (вмъкнат ред), блоковете в т. 5.
Без мрежа, без data/. Пускане: python test_bar_gap_2312.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib, tempfile, datetime as dt
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import pandas as pd
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_gap2312_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import bar_freshness as bf, day_fill, entry_timing as et, bar_assembly as ba, group_moves as gm, main_page, macro_template as mt

FX = json.loads((ROOT / "tests" / "fixtures" / "bar_gap_2026-12-23.json").read_text(encoding="utf-8"))
ST = json.loads((ROOT / "tests" / "fixtures" / "stale_2026-12-23.json").read_text(encoding="utf-8"))
G, NX, TODAY = "2026-12-22", "2026-12-23", dt.date(2026, 12, 24)
# 24.12.2026 (gap-2412): часовникът — 23.12, денят на сваляне на fixture-а (14:55 Ню Йорк — барът за 23.12 е ЧАСТИЧЕН и cut_today го реже). До 24.12 cut_today
# гледаше истинската дата: на 23.12 тестът минаваше, от 24.12 — не (23.12 оставаше, as_of ставаше 23.12)
from src import sessions as _ss
_ss.cut_today = lambda bars: _ss.complete_bars(bars, dt.date(2026, 12, 23))


def frame(rows, tz="America/New_York"):
    idx = pd.DatetimeIndex(pd.to_datetime([r["date"] for r in rows]))
    if tz:
        idx = idx.tz_localize(tz)
    cols = [c for c in ("Open", "High", "Low", "Close", "Volume", "Dividends") if rows and c in rows[0]]
    return pd.DataFrame({c: [float("nan") if r.get(c) is None else r[c] for r in rows] for c in cols}, index=idx)


def multi(by_ticker: dict):
    """{тикър: редове} → във формата на yf.download(group_by="ticker")."""
    parts = {t: frame(r, tz=None) for t, r in by_ticker.items() if r}
    if not parts:
        return pd.DataFrame()
    return pd.concat(parts, axis=1)


print("── 1. РЕАЛНО: проверката намира 22.12 в средата; отделната заявка — празна ──")
dates = [r["date"] for r in FX["gap_period_3mo"]["SPY"]]
assert G not in dates and NX in dates and "2026-12-21" in dates, dates[-4:]
assert all(G not in [r["date"] for r in v] for v in FX["gap_period_3mo"].values()), "за целия кошница 22.12 липсва"
assert not FX["day_request_2026-12-22"]["rows"] and FX["day_request_2026-12-22"]["shape"][0] == 0
assert FX["spy_60m_2212"]["n"] >= 6, "интрадей бари за 22.12 има (не се ползват — правилото е отделна дневна заявка)"
first = multi(FX["gap_period_3mo"])
empty = lambda ts, a, b: multi({})
r = bf.gap_check(TODAY, fetch=lambda ts: first, fetch2=empty)
assert r["checked"] == config.BAR_GAP_SESSIONS == 30 and r["to"] == G and r["from"] == "2026-11-10", r                          # 30 сесии без Деня на благодарността (26.11)
assert [g["day"] for g in r["gaps"]] == [G] and r["gaps"][0] == {"day": G, "spy": False, "have": 0, "n": 20, "fill": False, "second_have": 0, "yahoo": False}, r["gaps"]     # 24.12 (gap-2412): + "yahoo"
txt = bf.gap_text(r)
assert txt == ("Yahoo няма дневния бар за 22.12 (SPY без бар, кошницата 0 от 20; отделната заявка: празна) — distribution days за 22.12 и 23.12 и движението "
               "за 23.12 не са проверени. Средните и скрийнърът са по наличните сесии (с една по-малко)."), txt
# симулацията на 24.12 (23.12 вечерта): с „ — празна)“ главната режеше банера по средата на скобата
sw = main_page.short_warning(txt)
assert sw.count("(") == sw.count(")") and sw.endswith("не са проверени") and not sw.endswith("…"), sw
print("  ✓", txt, "\n  главната:", sw)
# СИНТЕТИЧНО: отделната заявка намира деня → попълва се, без банер
spy_morning = {c: ST["explicit_2212"]["SPY|0"][c][0] for c in ("Open", "High", "Low", "Close", "Volume")}      # РЕАЛНО: отделната заявка сутринта на 23.12 (SPY 728.70)
found = lambda ts, a, b: multi({t: [{"date": G, **spy_morning}] for t in ts})
r2 = bf.gap_check(TODAY, fetch=lambda ts: first, fetch2=found)
assert r2["gaps"][0]["fill"] is True and r2["gaps"][0]["second_have"] == 20 and bf.gap_text(r2) is None
# СИНТЕТИЧНО: обикновен ден — редът за 22.12 е там → няма дупки
full = multi({t: sorted(v + [{"date": G, **spy_morning}], key=lambda x: x["date"]) for t, v in FX["gap_period_3mo"].items()})
assert bf.gap_check(TODAY, fetch=lambda ts: full, fetch2=empty)["gaps"] == []
assert bf.gap_check(TODAY, fetch=lambda ts: (_ for _ in ()).throw(RuntimeError("HTTP 503")), fetch2=empty) == {"checked": 0, "error": "RuntimeError: HTTP 503", "gaps": []}
print("  ✓ намерен от отделната заявка → попълване, без банер; без дупка → []; паднала първа заявка → без дупки, с грешката")

print("── 2. day_fill: ред в средата — вмъкнат (СИНТЕТИЧЕН ред) или нищо; „не е проверен“ — денят и следващата сесия ──")
spy = frame(FX["gap_period_3mo"]["SPY"])
ins, what = day_fill.apply(spy, "SPY", G, lambda s: dict(spy_morning))
d = [x.date().isoformat() for x in ins.index]
assert what == "filled" and d[-3:] == ["2026-12-21", G, NX] and float(ins["Close"].iloc[-2]) == spy_morning["Close"] and ins.index.is_monotonic_increasing
same, w2 = day_fill.apply(spy, "SPY", G, None)
assert w2 is None and len(same) == len(spy) and same["Close"].notna().all(), "без попълване — нищо не се добавя (редът без цена — махнат, ако има)"
# дупката пипа САМО своя ден (симулацията на 24.12: 6324.T / 2049.TW — последният бар с Close = NaN, а цената в метаданните; обвивката го махаше → „Токио, 22.12“)
ins2, w3 = day_fill.apply_gap(spy, "SPY", G, lambda s: dict(spy_morning))
assert w3 == "filled" and [x.date().isoformat() for x in ins2.index][-3:] == ["2026-12-21", G, NX]
tok = spy.copy()
tok.iloc[-1, tok.columns.get_loc("Close")] = float("nan")                                  # СИНТЕТИЧНО: последният бар без Close (както Токио след затварянето)
kept, w4 = day_fill.apply_gap(tok, "6324.T", G, None)
assert w4 is None and len(kept) == len(tok) and pd.isna(kept["Close"].iloc[-1]), "редът на друг ден остава"
g_nan = frame(FX["gap_period_3mo"]["SPY"][:-1] + [{**FX["gap_period_3mo"]["SPY"][-1], "date": G, "Close": float("nan")}, FX["gap_period_3mo"]["SPY"][-1]])
cut, w5 = day_fill.apply_gap(g_nan, "X", G, None)
assert w5 == "dropped" and G not in [x.date().isoformat() for x in cut.index] and len(cut) == len(g_nan) - 1, "редът за деня на дупката без Close — махнат"
end_before = frame([r for r in FX["gap_period_3mo"]["SPY"] if r["date"] < G])
assert day_fill.apply_gap(end_before, "X", G, lambda s: dict(spy_morning))[1] is None, "серия, свършила преди дупката — не се дописва в края"
day_fill.reset()
u = day_fill.set_unchecked(r["gaps"], NX)
assert u == {G: "Yahoo няма дневния бар за 22.12", NX: "Yahoo няма дневния бар за 22.12 — промяната за 23.12 би обхванала две сесии"}, u
assert day_fill.unchecked(NX) and day_fill.unchecked(pd.Timestamp(NX)) and day_fill.unchecked("2026-12-21") is None
assert day_fill.set_unchecked(r2["gaps"], NX) == {}, "попълнен — проверен"
# обвивката с дупка в средата (СИНТЕТИЧЕН TickerBase.history: подава реалния кадър; отделната заявка — празна или с реда)
from yfinance.base import TickerBase
real_orig = TickerBase.history
def fake(self, *a, **k):
    if k.get("start") == G:
        return frame([{"date": G, **spy_morning, "Dividends": 0.0}]) if FOUND else frame([])
    return frame(FX["dd_history_40d"][self.ticker])
TickerBase.history = fake
try:
    import yfinance as yf
    FOUND = True
    day_fill.install(None, False, gaps={G: True})
    h = yf.Ticker("SPY").history(period="40d")
    assert G in [x.date().isoformat() for x in h.index] and day_fill.summary()["gaps"] == [{"day": G, "fill": True, "filled": 1, "dropped": 0, "missing": []}], day_fill.summary()
    FOUND = False
    day_fill.install(None, False, gaps={G: False})
    h = yf.Ticker("SPY").history(period="40d")
    assert G not in [x.date().isoformat() for x in h.index] and day_fill.active()
    day_fill.reset()
    def fake2(self, *a, **k):
        f = frame(FX["dd_history_40d"]["SPY"])
        f.iloc[-1, f.columns.get_loc("Close")] = float("nan")                              # СИНТЕТИЧНО: чужд тикър след затварянето
        return f
    TickerBase.history = fake2
    day_fill.install(None, False, gaps={G: False})
    h = yf.Ticker("6324.T").history(period="40d")
    assert len(h) == len(FX["dd_history_40d"]["SPY"]) and pd.isna(h["Close"].iloc[-1]), "обвивката за дупка не маха последния бар на чужд тикър"
    day_fill.reset()
    assert TickerBase.history is fake2 and not day_fill.active()
finally:
    TickerBase.history = real_orig
print("  ✓ вмъкнат между 21.12 и 23.12; без отделна заявка — нищо; UNCHECKED = 22.12 и 23.12; последният бар без Close на друг ден — остава")


print("── 3. distribution days (РЕАЛНО SPY / QQQ, period=40d): преди — 23.12 спрямо 21.12; след — 22.12 и 23.12 „не е проверен“ ──")
class _T:
    def __init__(self, s): self.s = s
    def history(self, **kw): return frame(FX["dd_history_40d"][self.s])
class _YF:
    Ticker = _T
def evaluate():
    et.yf, et.EXPECTED_SESSION, et.MISSED_SESSIONS = _YF, NX, []
    ba.PATCHES.clear()
    return et.evaluate_distribution_days()
h = frame(FX["dd_history_40d"]["SPY"])
c = h["Close"]
before = round((float(c.iloc[-1]) / float(c.iloc[-2]) - 1) * 100, 2)                 # кодът до 23.12 вечерта: промяната за 23.12 — спрямо 21.12
day_fill.reset(); day_fill.set_unchecked(r["gaps"], NX)
dd = evaluate()
print(f"  преди: SPY 23.12 {before:+.2f}% (спрямо 21.12 — две сесии) · след: «{dd['label']}» · «{dd['change_text']}»")
assert set(dd["unchecked"]) == {G, NX} and dd["unchecked_n"] == {"SPY": 2, "QQQ": 2}, dd
assert " · не е проверен: 22.12, 23.12 (Yahoo няма дневния бар за 22.12)" in dd["label"], dd["label"]
assert "23.12: не е проверен (Yahoo няма дневния бар за 22.12 — промяната за 23.12 би обхванала две сесии)" in dd["change_text"], dd["change_text"]
assert dd["as_of"] == "2026-12-21" and dd["spy_count"] == dd["qqq_count"] == 6 and dd["count_max"] == 8, dd       # последната ПРОВЕРЕНА сесия; 17.11 излиза от прозореца
assert dd["count_max"] < config.DISTRIBUTION_DAYS_RED, "и с двата непроверени дни под червеното — „не са червени“ остава проверено"
p = et.pad_sessions(h, NX)
assert G in [x.date().isoformat() for x in p.index] and p.loc[p.index[[x.date().isoformat() == G for x in p.index]], "Close"].isna().all() and p.index.is_monotonic_increasing
assert len(et.pad_sessions(h.iloc[:-3], None)) == len(h) - 3, "без дупка — нищо не се добавя"

print("── 4. банерът и блоковете (СИНТЕТИЧНИ блокове върху реалната дупка) ──")
blk = {**gm.build({}, "day", spy=None, industry={}, day=NX), "unchecked": day_fill.unchecked(NX)}
assert gm.none_text(blk) == "Движение на предишната сесия (23.12): не е проверено — Yahoo няма дневния бар за 22.12 — промяната за 23.12 би обхванала две сесии"
assert main_page.moves({"group_moves": blk}) == ["⚠ " + gm.none_text(blk)]
ln = mt.lines({"as_of": NX, "indexes": {"SPY": {"chg_1d_pct": None, "from_high_pct": -0.3, "unchecked": day_fill.unchecked(NX)},
                                         "QQQ": {"chg_1d_pct": None, "from_high_pct": -1.0, "unchecked": day_fill.unchecked(NX)}}}, {}, {}, today="2026-12-24")
flat = ["".join(x[0] for x in l) for l in ln]
assert any(l.startswith("Денят (23.12): не е проверен — Yahoo няма дневния бар за 22.12") for l in flat), flat
assert not any("SPY +" in l or "SPY −" in l or "SPY -" in l for l in flat)
day_fill.reset()
assert day_fill.unchecked(NX) is None, "reset — и UNCHECKED"
print("  ✓ „Движение на предишната сесия (23.12): не е проверено — …“ (и на главната с ⚠); макрото — „Денят (23.12): не е проверен“")
print("OK")

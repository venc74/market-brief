"""
24.12.2026 (gap-2412, т. 1–2): НАШИЯТ запис на проверените дни — дупката се попълва първо от него, после от Yahoo; 23.12 се проверява спрямо нашия 22.12.

РЕАЛНО: tests/fixtures/bar_record_briefs_2026-12-23.json — извадки от брифа от 23.12 (преизчислен в 14:05 Берлин: SPY 728.70 / −0.38%, QQQ 669.19 / −1.30%, обемът под
предходния — не е distribution day) и от брифа от 21.12; tests/fixtures/bar_gap_2026-12-23.json — Yahoo на 23.12 в 14:55 Ню Йорк (в хода на сесията — бар за 23.12 без
затварянето): period=3mo и Ticker.history(period="40d") — 21.12 → 23.12, без 22.12; отделната заявка за 22.12 — празна.
СИНТЕТИЧНО (означено на реда): подменената TickerBase.history (подава реалните кадри), записът „от бари“ с кошницата в т. 6, старите файлове в т. 5.
Без мрежа, без data/. Пускане: python test_bar_record_2412.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib, tempfile, datetime as dt
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import pandas as pd
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_rec2412_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.BAR_RECORD_DIR = config.DATA_DIR / "bar_record"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import bar_freshness as bf, bar_record as br, day_fill, entry_timing as et, bar_assembly as ba, main_page, sessions

FX = json.loads((ROOT / "tests" / "fixtures" / "bar_gap_2026-12-23.json").read_text(encoding="utf-8"))
BR = json.loads((ROOT / "tests" / "fixtures" / "bar_record_briefs_2026-12-23.json").read_text(encoding="utf-8"))
G, NX, TODAY = "2026-12-22", "2026-12-23", dt.date(2026, 12, 24)
(config.DATA_DIR / "2026-12-23.json").write_text(json.dumps(BR["2026-12-23"], ensure_ascii=False), encoding="utf-8")
# часовникът — 24.12 (брифът след дупката): иначе cut_today реже 23.12 като „днешен“ в деня, в който тестът е писан, а от 24.12 — не (тестът зависеше от датата).
# Барът за 23.12 във fixture-а е от 14:55 Ню Йорк (в хода на сесията) — тук стои като бара за 23.12 (СИНТЕТИЧНО по смисъл: числата са реални, денят — не завършен).
sessions.cut_today = lambda bars: sessions.complete_bars(bars, TODAY)


def frame(rows, tz="America/New_York"):
    idx = pd.DatetimeIndex(pd.to_datetime([r["date"] for r in rows]))
    if tz:
        idx = idx.tz_localize(tz)
    cols = [c for c in ("Open", "High", "Low", "Close", "Volume", "Dividends") if rows and c in rows[0]]
    return pd.DataFrame({c: [float("nan") if r.get(c) is None else r[c] for r in rows] for c in cols}, index=idx)


def multi(by_ticker: dict):
    parts = {t: frame(r, tz=None) for t, r in by_ticker.items() if r}
    return pd.concat(parts, axis=1) if parts else pd.DataFrame()


print("── 1. РЕАЛНО: брифът от 23.12 (преизчислен) е проверил 22.12 — записът от него ──")
rec = br.seed_from_brief(G)
assert rec and rec["source"] == "brief" and rec["brief"] == "2026-12-23" and rec["recomputed"] == "15:05", rec       # brief["recomputed"]["at"] — както го е записал
assert rec["any"]["SPY"]["c"] == 728.7 and abs(rec["any"]["SPY"]["pc"] - 731.48) < 0.01, rec["any"]["SPY"]        # pc от −0.38%: 728.70 / 0.9962
assert rec["any"]["QQQ"]["c"] == 669.19 and abs(rec["any"]["QQQ"]["pc"] - 678.0) < 0.02, rec["any"]["QQQ"]
assert rec["verdict"] == {"SPY": {"pct": -0.38, "vol_up": False, "dd": False}, "QQQ": {"pct": -1.3, "vol_up": False, "dd": False}}, rec["verdict"]
assert rec["raw_pct"]["IWM"] == -0.75 and rec["raw_pct"]["RSP"] == -0.13 and rec["raw_pct"]["XLK"] == -2.28 and rec["raw_pct"]["XLE"] == 1.49, rec["raw_pct"]
assert len([k for k in rec["raw_pct"] if k.startswith("XL")]) == 11, sorted(rec["raw_pct"])
assert br.label(rec) == "нашия запис на 23.12 (брифът, преизчислен в 15:05)", br.label(rec)
assert br.seed_from_brief("2026-12-21") is None, "брифът от 22.12 го няма в папката — нищо"
mor = json.loads(json.dumps(BR["2026-12-23"]))                                                    # СИНТЕТИЧНО: сутрешният бриф по сглобения бар — НЕ е проверен
mor["distribution_days"]["label"] += " · SPY и QQQ: бар 22.12 — сглобен от 5-мин."
assert not br._verified_in(mor, G), "сглобеният от 5-мин. бар не е проверен ден"
mor2 = json.loads(json.dumps(BR["2026-12-23"])); mor2["distribution_days"]["changes"]["SPY"]["last"]["unchecked"] = True
assert not br._verified_in(mor2, G)
print(f"  ✓ SPY 728.70 (пред. 731.48), QQQ 669.19, присъдата — не е distribution day; {len(rec['raw_pct'])} промени за деня (индекси и сектори); сглобен / непроверен — не")

print("── 2. РЕАЛНО: редът за 22.12 от записа срещу кадрите на Yahoo (сверката със съседните затваряния) ──")
spy = frame(FX["dd_history_40d"]["SPY"]); qqq = frame(FX["dd_history_40d"]["QQQ"])
assert G not in [x.date().isoformat() for x in spy.index]
p21, n23 = float(spy.loc[spy.index[[x.date().isoformat() == "2026-12-21" for x in spy.index]], "Close"].iloc[0]), float(spy["Close"].iloc[-1])
row, note = br.row_for(rec, "SPY", True, p21, n23)
assert note == "same" and row == {"Close": 728.7, "Adj Close": 728.7}, (row, note)                # 731.48 срещу 731.48 — без корекция
row_q, note_q = br.row_for(rec, "QQQ", True, 677.99, 674.84)
assert note_q == "same" and row_q["Close"] == 669.19, (row_q, note_q)
row_x, note_x = br.row_for(rec, "XLK", False, 100.0, 99.0)
assert note_x == "pct" and row_x["Close"] == 97.72, (row_x, note_x)                                 # затварянето = предишното × (1 − 2.28%) — само без корекцията
assert br.row_for(rec, "XLK", True, 100.0, 99.0) == (None, ""), "промяната по цената не се слага в кадър с корекцията"
out, what = day_fill.apply_gap(spy, "SPY", G, None, rec_row=lambda s, p, n: br.row_for(rec, s, True, p, n)[0])
d = [x.date().isoformat() for x in out.index]
assert what == "record" and G in d and len(out) == len(spy) + 1 and out.index.is_monotonic_increasing, what
r22 = out.iloc[d.index(G)]
assert r22["Close"] == 728.7 and pd.isna(r22["Volume"]) and pd.isna(r22["Open"]), r22                # обемът на 22.12 го няма в брифа — NaN, не измислен
print(f"  ✓ SPY: 21.12 в Yahoo {p21:.2f} = нашето 731.48 → 22.12 728.70 вмъкнат (без обем); QQQ 669.19; XLK — по промяната, само без корекцията")

print("── 3. РЕАЛНО: distribution days — 22.12 по присъдата от брифа, 23.12 спрямо нашия 22.12 ──")
class _T:
    def __init__(self, s): self.s = s
    def history(self, **kw):
        h = frame(FX["dd_history_40d"][self.s])
        o, _ = day_fill.apply_gap(h, self.s, G, None, rec_row=lambda s, p, n: br.row_for(rec, s, True, p, n)[0])
        return o
class _YF:
    Ticker = _T
def evaluate(known):
    et.yf, et.EXPECTED_SESSION, et.MISSED_SESSIONS, et.KNOWN_DD = _YF, NX, [], known
    ba.PATCHES.clear()
    return et.evaluate_distribution_days()
day_fill.reset()
r = bf.gap_check(TODAY, fetch=lambda ts: multi(FX["gap_period_3mo"]), fetch2=lambda ts, a, b: pd.DataFrame(), record=lambda d: rec if d == G else None)
gap = [g for g in r["gaps"] if g["day"] == G][0]
assert gap["record"]["spy"] and gap["record"]["have"] == 3 and gap["fill"] is False and gap["yahoo"] is False, gap      # SPY, QQQ, IWM от 20 — кошницата не стига
day_fill.set_unchecked(r["gaps"], NX)
dd = evaluate({s: {G: v} for s, v in rec["verdict"].items()})
print(f"  след: «{dd['label']}» · «{dd['change_text']}»")
assert not dd.get("unchecked") and "count_max" not in dd, dd                                       # проверено — без „от 6 до 8“
assert dd["spy_count"] == dd["qqq_count"] == 6 and dd["status"] == "green", dd
assert dd["changes"]["SPY"]["last"] == {"date": NX, "pct": round((n23 / 728.7 - 1) * 100, 2), "vol_up": False, "dd": False}, dd["changes"]["SPY"]["last"]
assert dd["changes"]["QQQ"]["last"]["pct"] == round((674.84 / 669.19 - 1) * 100, 2) and not dd["changes"]["QQQ"]["last"]["dd"]
assert "не е проверен" not in dd["label"], dd["label"]
dd0 = evaluate({})                                                                                    # без присъдата: 22.12 без обем → само 23.12 се решава по цената
assert dd0["unchecked"] == [G] and dd0["count_max"] == 7, dd0
day_fill.reset()
print(f"  ✓ SPY 23.12 {dd['changes']['SPY']['last']['pct']:+.2f}% спрямо нашия 22.12 (над −0.2% — не е distribution day при какъвто и да е обем); броят 6 / 6, без непроверени")

print("── 4. обвивката: първо записът, после Yahoo; „не е проверен“ — по тикър (СИНТЕТИЧЕН TickerBase.history с реалните кадри) ──")
from yfinance.base import TickerBase
real_orig = TickerBase.history
def fake(self, *a, **k):
    if k.get("start") == G:
        return frame([])
    t = self.ticker if self.ticker in FX["dd_history_40d"] else "SPY"
    return frame(FX["dd_history_40d"][t])
TickerBase.history = fake
try:
    import yfinance as yf
    day_fill.install(None, False, gaps={G: False}, records={G: rec})
    day_fill.set_unchecked(r["gaps"], NX)
    h = yf.Ticker("SPY").history(period="40d", auto_adjust=False)
    assert G in [x.date().isoformat() for x in h.index], "SPY — от записа"
    a = yf.Ticker("AAPL").history(period="40d", auto_adjust=False)                               # СИНТЕТИЧНО: кадърът на SPY под друго име — няма го в записа
    assert G not in [x.date().isoformat() for x in a.index]
    assert day_fill.unchecked(NX, "SPY") is None and day_fill.unchecked(NX, "AAPL") and day_fill.unchecked(NX), "SPY — проверен; акциите и общото — не"
    assert day_fill.unchecked(NX, "SPY", adj=True), "в кадъра с корекцията SPY още не е минал"
    s = day_fill.summary()["gaps"][0]
    assert s["record"]["n"] == 1 and s["record"]["tickers"] == ["SPY"] and s["record"]["label"].startswith("нашия запис на 23.12"), s
    txt = bf.gap_text(r, day_fill.summary()["gaps"], {"unchecked": []})
    first = main_page.short_warning(txt)
    print(f"  банерът: «{txt}»\n  на главната: «{first}»")
    assert first == "Yahoo няма дневния бар за 22.12 — SPY е от нашия запис на 23.12 (брифът, преизчислен в 15:05); движението на акциите за 23.12 не е проверено", first
    assert "distribution days за 22.12 и 23.12 — проверени по нашия запис" in txt and not first.endswith("…"), txt
    day_fill.reset()
finally:
    TickerBase.history = real_orig
print("  ✓ SPY 22.12 — от записа; AAPL — няма го → редът липсва и 23.12 за него остава „не е проверен“; банерът — цял на главната")

print("── 5. записът: capture → файл → load; първият проверен остава; пазят се BAR_RECORD_KEEP_SESSIONS сесии ──")
br.reset()
assert br.set_days("2026-12-23", 3) == ["2026-12-21", "2026-12-22", "2026-12-23"], sorted(br.DAYS)   # последните 3 сесии до 23.12
br.DAYS.clear(); br.DAYS.update({"2026-12-18", "2026-12-21", "2026-12-23"})                     # СИНТЕТИЧНО: дните на кадъра (22.12 го няма в Yahoo)
n = br.capture(spy, "SPY", True)
assert n == 3 and br.RECORD["2026-12-21"]["adj"]["SPY"][3] == round(p21, 4) and br.RECORD["2026-12-21"]["adj"]["SPY"][5] == round(float(spy["Close"].iloc[-3]), 4), br.RECORD["2026-12-21"]
assert br.RECORD["2026-12-23"]["adj"]["SPY"][5] is None, "предишният ред (21.12) не е предишната сесия (22.12) — pc няма"
assert br.capture(spy, "6324.T", False) == 0 and br.capture(spy, "ES=F", False) == 0, "чужди / фючърси — друг календар"
old = config.BAR_RECORD_DIR; old.mkdir(parents=True, exist_ok=True)
for d in ("2026-09-01", "2026-11-02"):                                                            # СИНТЕТИЧНО: стари файлове
    (old / f"{d}.json").write_text('{"day": "%s"}' % d, encoding="utf-8")
sv = br.save(now=dt.datetime(2026, 12, 24, 6, 30, tzinfo=dt.timezone.utc))
assert sv["days"]["2026-12-21"] == {"added": 1, "total": 1} and set(sv["removed"]) == {"2026-09-01", "2026-11-02"}, sv
f21 = json.loads((old / "2026-12-21.json").read_text(encoding="utf-8"))
assert f21["adj"]["SPY"][3] == round(p21, 4) and f21["recorded"] == {"first": "2026-12-24T06:30:00+00:00", "last": "2026-12-24T06:30:00+00:00"}, f21
br.RECORD.clear(); br.RECORD["2026-12-21"] = {"adj": {"SPY": [1, 1, 1, 999.0, 1, 1]}, "raw": {"QQQ": [1, 1, 1, 677.99, 1, 1]}}
sv2 = br.save(now=dt.datetime(2026, 12, 28, 6, 30, tzinfo=dt.timezone.utc))
f21 = json.loads((old / "2026-12-21.json").read_text(encoding="utf-8"))
assert f21["adj"]["SPY"][3] == round(p21, 4) and f21["raw"]["QQQ"][3] == 677.99 and sv2["days"]["2026-12-21"] == {"added": 1, "total": 2}, f21
assert f21["recorded"]["first"].startswith("2026-12-24") and f21["recorded"]["last"].startswith("2026-12-28")
br.LOADED.clear()
ld = br.load("2026-12-21")
assert ld["source"] == "bars", ld.get("source")
assert br.label(ld) == "нашия запис на 24.12" and br.has(ld, "SPY") and br.has(ld, "QQQ") and not br.has(ld, "AAPL")
ld22 = br.load(G)
assert ld22["source"] == "brief" and br.has(ld22, "XLK"), ld22.get("source")
print(f"  ✓ 3 реда от кадъра (21.12 с предишно затваряне, 23.12 без — 22.12 липсва), файл по ден, второ пускане не презаписва; махнати {sorted(sv['removed'])}")

print("── 6. gap_check: запис от бари с кошницата → попълнено (СИНТЕТИЧЕН запис с реалните стойности на SPY) ──")
full = {"source": "bars", "recorded": {"first": "2026-12-23T06:31:00+00:00"},
        "adj": {t: [None, None, None, 100.0, 1.0e6, 100.0] for t in ("SPY",) + tuple(config.BAR_FRESHNESS_PROBE)}}
r2 = bf.gap_check(TODAY, fetch=lambda ts: multi(FX["gap_period_3mo"]), fetch2=lambda ts, a, b: pd.DataFrame(), record=lambda d: full if d == G else None)
g2 = [g for g in r2["gaps"] if g["day"] == G][0]
assert g2["fill"] and g2["fill_src"] == "record" and g2["yahoo"] is False and g2["record"]["have"] == 20, g2
assert day_fill.set_unchecked(r2["gaps"], NX) == {} and bf.gap_text(r2) is None, "попълнено от записа — без „не е проверен“ и без банер"
print("  ✓ кошницата в записа → денят е попълнен (от записа), без банер; Yahoo по тикър не се пита")

print("── 7. промяната за деня — само спрямо предишната сесия (скрийнърът, картата) ──")
assert not sessions.one_session("2026-12-21", "2026-12-23") and sessions.one_session("2026-12-22", "2026-12-23")
assert sessions.one_session("2026-12-24", "2026-12-28") and not sessions.one_session("2026-12-23", "2026-12-28"), "25.12 — празник, уикендът"
assert sessions.one_session(pd.Timestamp("2026-12-22", tz="America/New_York"), pd.Timestamp("2026-12-23", tz="America/New_York"))
assert sessions.one_session("2026-12-25", "2026-12-28"), "ден извън календара — не се съди"
print("  ✓ 21.12 → 23.12 — две сесии (без промяна за деня); 24.12 → 28.12 — една (празник и уикенд)")

print("── 8. грешка в записа не спира брифа — провал на стъпката и банер до мястото (24.12) ──")
from src import steps
br.reset(); br.set_days("2026-12-23")
bad = pd.DataFrame({"Close": ["x", None]}, index=["не-дата", "2026-12-23"])                   # СИНТЕТИЧНО: счупен кадър
assert br.capture(bad, "SPY", False) == 0                                                     # не вдига — 0 реда
rd = pathlib.Path(tempfile.mkdtemp(prefix="mb_brerr_"))
(rd / "2026-12-22.json").write_text("{счупен", encoding="utf-8")                              # повреден файл → като без запис
assert br.load("2026-12-22", base=rd, briefs=rd) is None
br.reset(); assert br.set_days("не-дата") == [] and not br.DAYS                                 # main: set_days не вдига — днес без запис
assert br.verdicts({"2026-12-22": {"verdict": {"SPY": None}}}) == {} and len(br.ERROR) == 2      # счупена присъда → {} („не е проверен“)
br.ERROR[:] = ["дните за запис: ValueError: тест"]
steps.RUN.clear()
v = steps.step("bar_record", lambda: br.save(rd), fallback=None, label="Записът на проверените дневни бари", failed_if=lambda v: (v or {}).get("error"),
               consequence="дупка в историята на Yahoo за днешните сесии ще се попълва само от брифа и от Yahoo")
r = steps.result("bar_record")
assert v["error"] == "дните за запис: ValueError: тест" and r.status == "failed", (v, r)
w = [x.get("message") or "" for x in steps.warnings([])]
assert any("Записът на проверените дневни бари" in m for m in w), w
br.reset(); steps.RUN.clear()
print(f"  ✓ счупен кадър → 0 реда; повреден файл → без запис; паднала подготовка → стъпката „провал“, банер: «{next(m for m in w if 'Записът' in m)[:110]}…»")
print("OK")

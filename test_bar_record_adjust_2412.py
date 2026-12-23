"""
24.12.2026 (gap-2412, т. 4): попълване от НАШИЯ запис — сплит или дивидент СЛЕД деня; сверката със съседните затваряния (bar_record.row_for).

РЕАЛНО:
  • tests/fixtures/bar_record_briefs_2026-12-23.json, "2026-12-21" — брифът от 21.12 сутринта: QQQ 677.90 / +1.57% за 18.12 (ПРЕДИ ex-дивидента на QQQ на 21.12),
    SPY 727.39 / +1.48% за 18.12 (ex-дивидентът на SPY е на САМИЯ 18.12 — процентът е по коригираната цена);
  • tests/fixtures/bar_gap_2026-12-23.json — Yahoo на 23.12: dd_history_40d (Ticker.history, С корекцията): QQQ 17.12 666.23 / 18.12 676.72 (коригирани за дивидента
    от 21.12), SPY 17.12 716.80; gap_period_3mo (auto_adjust=False, БЕЗ корекцията): QQQ 17.12 667.39 / 18.12 677.90, SPY 17.12 719.14 / 18.12 727.39;
  • tests/fixtures/ep_split_r_2026-12-10.json — SITM, сплит 3:1 от 07.12: дневните бари на Yahoo (вече коригирани: 03.12 157.50, 04.12 141.44, 07.12 130.09) и
    5-мин. бари за 04.12 БЕЗ корекцията (последният редовен бар — 424.25).
СИНТЕТИЧНО (означено): записът на SITM за 04.12 „отпреди сплита“ (затварянето — от реалните некоригирани 5-мин. бари; предишното — 3 × реалното 03.12),
случаят само със следващото затваряне (т. 3).
Без мрежа, без data/. Пускане: python test_bar_record_adjust_2412.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib, tempfile
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_recadj2412_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.BAR_RECORD_DIR = config.DATA_DIR / "bar_record"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import bar_record as br

FX = json.loads((ROOT / "tests" / "fixtures" / "bar_gap_2026-12-23.json").read_text(encoding="utf-8"))
BR = json.loads((ROOT / "tests" / "fixtures" / "bar_record_briefs_2026-12-23.json").read_text(encoding="utf-8"))
SP = json.loads((ROOT / "tests" / "fixtures" / "ep_split_r_2026-12-10.json").read_text(encoding="utf-8"))
(config.DATA_DIR / "2026-12-21.json").write_text(json.dumps(BR["2026-12-21"], ensure_ascii=False), encoding="utf-8")
close = lambda key, sym, day: next(r["Close"] for r in FX[key][sym] if r["date"] == day)

print("── 1. РЕАЛНО: дивидент СЛЕД деня — QQQ 18.12, записан на 21.12 сутринта, ex-дивидент 21.12 ──")
rec = br.seed_from_brief("2026-12-18")
assert rec and rec["brief"] == "2026-12-21" and rec["any"]["QQQ"]["c"] == 677.9 and rec["any"]["SPY"]["c"] == 727.39, rec
adj_prev, adj_next, adj_day = close("dd_history_40d", "QQQ", "2026-12-17"), close("dd_history_40d", "QQQ", "2026-12-21"), close("dd_history_40d", "QQQ", "2026-12-18")
row, note = br.row_for(rec, "QQQ", True, adj_prev, adj_next)
assert note.startswith("div ×0.998") and abs(row["Close"] / adj_day - 1) < 0.0001, (row, note, adj_day)     # 677.90 × 0.99822 = 676.69 срещу 676.72 на Yahoo
raw_prev, raw_day = close("gap_period_3mo", "QQQ", "2026-12-17"), close("gap_period_3mo", "QQQ", "2026-12-18")
row_r, note_r = br.row_for(rec, "QQQ", False, raw_prev, close("gap_period_3mo", "QQQ", "2026-12-21"))
assert note_r == "same" and row_r["Close"] == 677.9 and abs(row_r["Close"] - raw_day) < 0.01, (row_r, note_r)
print(f"  ✓ с корекцията: предишното 666.23 срещу нашето {rec['any']['QQQ']['pc']:.2f} → {note} → {row['Close']:.2f} (Yahoo {adj_day:.2f}); без корекцията — 677.90 както е")

print("── 2. РЕАЛНО: ex-дивидент в САМИЯ ден — SPY 18.12 (процентът в брифа е по коригираната цена) ──")
row_a, note_a = br.row_for(rec, "SPY", True, close("dd_history_40d", "SPY", "2026-12-17"), close("dd_history_40d", "SPY", "2026-12-21"))
assert note_a == "same" and row_a["Close"] == 727.39, (row_a, note_a)
row_b, note_b = br.row_for(rec, "SPY", False, close("gap_period_3mo", "SPY", "2026-12-17"), close("gap_period_3mo", "SPY", "2026-12-21"))
assert row_b is None and "ex-дивидент в самия ден" in note_b, (row_b, note_b)                     # 719.14 срещу 716.78 (×1.0033) — без корекцията дивидентът не мести миналото
print(f"  ✓ с корекцията — 727.39 (предишното съвпада); без корекцията — не се ползва: «{note_b}»")

print("── 3. сплит СЛЕД деня — SITM 3:1 от 07.12 (СИНТЕТИЧЕН запис отпреди сплита от реалните бари) ──")
d = SP["sitm_daily"]
c_unadj = SP["sitm_5m"]["2026-12-04T15:55:00-05:00"][3]                                           # 424.25 — реалният некоригиран последен редовен 5-мин. бар
assert abs(c_unadj / d["2026-12-04"][3] - 3) < 0.01, "некоригираното = 3 × коригираното"
srec = {"source": "bars", "raw": {"SITM": [None, None, None, c_unadj, 740100, round(d["2026-12-03"][3] * 3, 4)]}}
row_s, note_s = br.row_for(srec, "SITM", False, d["2026-12-03"][3], d["2026-12-07"][3])
assert row_s is None and "сплит или друго след деня" in note_s and "×0.333" in note_s, (row_s, note_s)
row_s2, note_s2 = br.row_for(srec, "SITM", True, d["2026-12-03"][3], d["2026-12-07"][3])
assert row_s2 is None and note_s2 == "", "записът е само без корекцията — кадър с корекцията не го ползва"
srec2 = {"source": "bars", "raw": {"SITM": [None, None, None, c_unadj, 740100, d["2026-12-03"][3]]}}        # СИНТЕТИЧНО: предишното съвпада, затварянето — не
row_n, note_n = br.row_for(srec2, "SITM", False, d["2026-12-03"][3], d["2026-12-07"][3])
assert row_n is None and "неуловен сплит" in note_n, (row_n, note_n)
srec3 = {"source": "bars", "raw": {"SITM": [140.0, 149.5, 141.13, d["2026-12-04"][3], 2220300, d["2026-12-03"][3]]}}  # записът СЛЕД сплита (коригиран) — ползва се
row_ok, note_ok = br.row_for(srec3, "SITM", False, d["2026-12-03"][3], d["2026-12-07"][3])
assert note_ok == "same" and row_ok["Close"] == round(d["2026-12-04"][3], 4) and row_ok["Volume"] == 2220300, (row_ok, note_ok)
print(f"  ✓ отпреди сплита: «{note_s}»; само следващото: «{note_n}»; записан след сплита — ползва се")

print("── 4. граници (СИНТЕТИЧНО) ──")
r4 = {"source": "bars", "adj": {"X": [10, 11, 9, 10.0, 1000, 10.0]}}
assert br.row_for(r4, "X", True, 10.004, 10.1)[1] == "same", "0.04% — в допуска"
assert br.row_for(r4, "X", True, 9.5, 10.1)[1].startswith("div ×0.95"), "5% в кадър с корекцията — дивидент"
assert "сплит" in br.row_for(r4, "X", True, 8.5, 10.1)[1], "15% — не е дивидент"
assert br.row_for(r4, "X", True, None, 10.1) == (None, "без съседно затваряне за сверка")
assert br.row_for(r4, "Y", True, 10.0, 10.0) == (None, "") and br.row_for(None, "X", True, 10.0, 10.0) == (None, "")
print("  ✓ 0.04% — същото; 5% с корекцията — дивидент; 15% — сплит / друго; без предишно затваряне — не се ползва")
print("OK")

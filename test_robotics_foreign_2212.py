"""
22.12.2026 (пакет 22.12, В3–В4): груповото движение в роботиката — чуждите имена по последната им ЗАВЪРШЕНА местна сесия (В3).

РЕАЛНО: tests/fixtures/robotics_foreign_bars_2026-12-22.json — Yahoo дневни бари (6324.T, 2049.TW, 9660.HK, SIE.DE, 688017.SS), свалени 22.12 ~17:50 CET;
СИНТЕТИЧНО (означено): промените в теста на текста.
Без мрежа, без data/. Пускане: python test_robotics_foreign_2212.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib, tempfile, datetime as dt
import pandas as pd
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_rob_foreign_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import robotics as rb

FX = ROOT / "tests" / "fixtures"
BARS = json.loads((FX / "robotics_foreign_bars_2026-12-22.json").read_text(encoding="utf-8"))["bars"]


def download(ts):
    cols = {}
    for t in ts:
        rows = BARS[t]
        cols[(t, "Close")] = pd.Series([float("nan") if c is None else c for _, c in rows], index=pd.to_datetime([d for d, _ in rows]))
    return pd.DataFrame(cols)


syms = list(BARS)
print("── В3. 07:30 Берлин (06:30 UTC, 22.12): Тайван е затворил (13:30 + 30 мин.) — 22.12; Токио, Хонконг, Шанхай — още не; Xetra — не е отворила (РЕАЛНО) ──")
am = rb.foreign_changes(syms, dt.datetime(2026, 12, 22, 6, 30, tzinfo=dt.timezone.utc), download=download)
assert {t: (v["date"], v["pct"]) for t, v in am.items()} == {"6324.T": ("2026-12-21", 10.25), "2049.TW": ("2026-12-22", 7.45), "9660.HK": ("2026-12-21", 6.8),
                                                              "SIE.DE": ("2026-12-21", 0.86), "688017.SS": ("2026-12-21", 6.14)}, am
print("  ✓", {t: f"{v['date'][8:10]}.{v['date'][5:7]} {v['pct']:+.2f}%" for t, v in am.items()})
print("── 15:05 Берлин (14:05 UTC): Хонконг и Шанхай — 22.12; Токио — последният бар е с Close = NaN (Yahoo) → 21.12; Xetra още търгува → 21.12 (РЕАЛНО) ──")
pm = rb.foreign_changes(syms, dt.datetime(2026, 12, 22, 14, 5, tzinfo=dt.timezone.utc), download=download)
assert {t: v["date"] for t, v in pm.items()} == {"6324.T": "2026-12-21", "2049.TW": "2026-12-22", "9660.HK": "2026-12-22", "SIE.DE": "2026-12-21", "688017.SS": "2026-12-22"}, pm
assert pm["9660.HK"]["pct"] == -2.79 and pm["688017.SS"]["pct"] == -0.05
ev = rb.foreign_changes(syms, dt.datetime(2026, 12, 22, 17, 5, tzinfo=dt.timezone.utc), download=download)
assert ev["SIE.DE"]["date"] == "2026-12-22" and ev["SIE.DE"]["pct"] == 1.16, ev["SIE.DE"]
# стар бар (> 5 дни) — вън; провал на тегленето — {}
assert rb.foreign_changes(["2049.TW"], dt.datetime(2027, 1, 5, 6, 30, tzinfo=dt.timezone.utc), download=download) == {}
assert rb.foreign_changes(syms, dt.datetime(2026, 12, 22, 6, 30, tzinfo=dt.timezone.utc), download=lambda ts: 1 / 0) == {}
print("  ✓ и вечерта Xetra — 22.12 (+1.16%); бар по-стар от 5 дни — вън")

print("── текстът и правилото (СИНТЕТИЧНИ промени) ──")
tk = ["A", "B", "C", "D", "E", "6324.T", "2049.TW", "RR", "F", "G"]
chg = {"A": 6.0, "B": 7.0, "C": 8.0, "D": 5.5, "6324.T": 10.2, "2049.TW": 9.9, "RR": 19.4, "E": 0.1, "F": 0.2, "G": 0.3, "SPY": 0.1}
m = rb.move({k: v for k, v in chg.items() if k != "RR"}, [t for t in tk if t != "RR"], 0.1, "day", "2026-12-21")
assert m["of"] == 9 and m["n_foreign"] == 2
assert m["text"].endswith(" · чуждите — по последната им местна сесия") and "6324.T +10.2%" in m["text"], m["text"]
m0 = rb.move(chg, ["A", "B", "C", "D", "E", "F", "G"], 0.1, "day", "2026-12-21")
assert "чуждите" not in (m0["text"] or "")
print("  ✓", m["text"])
print("OK")

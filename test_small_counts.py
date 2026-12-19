"""
17.12.2026 (пакет 17.12, Д8 — дребните):
  • VIX9D / VIX3M с три знака около праговете (1.00 / 1.02 / 1.10): „ratio 1.10“ на 11.12 беше 1.097 — под прага на backwardation (жълто);
  • „+N източника“ броеше заглавия: 10.12 „+4“ = Reuters, AP, CNBC, CNBC → „+3 издателя (Reuters, AP, CNBC) · 4 заглавия“;
  • откъде е броят в груповото движение: „проверени 925 тикъра“ до „универсът 915“ (+ 10 от темите извън него), „395“ до „Премаркет за 541“ (само с ≥ 3 премаркет бара).
РЕАЛНО: tests/fixtures/d8_counts_2026-12-10_17.json (извадка от брифовете 10–17.12).
Пускане: python test_small_counts.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
from src import thermometer, render, group_moves
FX = json.loads((ROOT / "tests" / "fixtures" / "d8_counts_2026-12-10_17.json").read_text(encoding="utf-8"))
v = FX["vix_ts"]
assert [thermometer.ratio_text(v[d]) for d in ("2026-12-10", "2026-12-11", "2026-12-15")] == ["0.982", "1.097", "1.008"]      # 19.12.2026 (Г3): винаги три знака
assert thermometer.vix_term_note(v["2026-12-11"])[0] == "yellow"
print("  ✓ VIX TS: 0.98 · 1.097 (под 1.10 — жълто) · 1.008")

got = [render.also_text(n) for n in FX["news_10_12"]]
assert got[0] == "+3 издателя (Reuters, AP, CNBC) · 4 заглавия", got
assert got[2] == "+3 издателя (Reuters, AP, CNBC) · 6 заглавия" and got[3] == "+1 издател (CNBC)", got
assert render.also_text({"source": "Reuters Business", "also": [{"source": "Reuters World"}]}) == "+1 заглавие от Reuters"      # СИНТЕТИЧНО: само същият издател
assert render.also_text({"source": "X", "also": []}) is None
print("  ✓", got[0])

g = FX["group"]["2026-12-17"]
blk = {"kind": "day", "day": g["day_day"], "n_moves": g["day_n_moves"], "closest": g["day_closest"], "rows": [], "basis": "универсът 915 + 10 от темите извън него"}
t = group_moves.none_text(blk)
assert t == "Движение на предишната сесия (16.12): няма група над праговете (проверени 925 тикъра — универсът 915 + 10 от темите извън него; нито едно име на ≥ ±8%)", t
g11 = FX["group"]["2026-12-11"]
blk = {"kind": "pm", "n_moves": g11["pm_n_moves"], "closest": None, "rows": [], "basis": f"с ≥ 3 премаркет бара; цена имат {g11['pm_with_pm']}"}
t2 = group_moves.none_text(blk)
assert "проверени 395 тикъра — с ≥ 3 премаркет бара; цена имат 541" in t2, t2
blk.pop("basis")
assert "проверени 395 тикъра;" in group_moves.none_text(blk)                                  # старите брифове — без полето, както досега
b = group_moves.build({"AAA": 1.0, "BBB": -2.0}, "day", spy=0.1, industry={}, basis="универсът 2")    # СИНТЕТИЧНО
assert b["basis"] == "универсът 2" and "basis" not in group_moves.build({"AAA": 1.0}, "day", spy=0.1, industry={})
print("  ✓", t)
print("ВСИЧКО МИНА")

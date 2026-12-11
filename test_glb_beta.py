"""
10.12.2026 (пакет 10.12, Б4): „GLB по Уиш“ — освен алфата спрямо SPY и алфата, коригирана с бета (доходност − β × SPY за същите дати; β — дневните доходности 60 сесии преди
сигнала спрямо SPY). Книгата е от нискобета имена (COST, ECL, WTW, ED, BRK-B …) в падащ пазар: „алфа +3.13% за 20 сесии“ е предимно ниската бета.

РЕАЛНО: tests/fixtures/glb_beta_2026-12-10.json — 47-те записа на книгата (High) към 10.12 и дневните затваряния на тикърите и SPY (Yahoo, 15.07–10.12); brief_2026-10-19.json — рамката.
Пускане: python test_glb_beta.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib, tempfile, io, contextlib, re, html as _h
import pandas as pd
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_glb_beta_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import backtest, render

FX = json.loads((ROOT / "tests" / "fixtures" / "glb_beta_2026-12-10.json").read_text(encoding="utf-8"))
B19 = json.loads((ROOT / "tests" / "fixtures" / "brief_2026-10-19.json").read_text(encoding="utf-8"))
flat = lambda s: re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", s)))
ser = lambda t: pd.Series({pd.Timestamp(d): v for d, v in FX["closes"][t].items()}).sort_index()

print("── 1. РЕАЛНО: бетата преди сигнала ──")
recs = copy.deepcopy(FX["records"])
for r in recs.values():
    r["beta"] = backtest.beta_vs_spy(ser(r["ticker"]), ser("SPY"), r["signal_date"])
bs = sorted(r["beta"] for r in recs.values() if r["beta"] is not None)
assert len(bs) >= 44 and bs[len(bs) // 2] < 0.4, (len(bs), bs[len(bs) // 2])
assert backtest.beta_vs_spy(ser("SPY"), ser("SPY"), "2026-12-01") == 1.0                                          # SPY спрямо себе си
assert backtest.beta_vs_spy(ser("SPY"), ser("SPY"), "2026-07-20") is None                                         # под 40 доходности преди сигнала
print(f"  ✓ {len(bs)} от {len(recs)} с бета, медиана {bs[len(bs) // 2]:.2f}")

print("── 2. РЕАЛНО: сроковете — алфа и алфа с бета ──")
path = config.DATA_DIR / "backtest_tracker.json"
path.write_text(json.dumps(recs, ensure_ascii=False), encoding="utf-8")
backtest._TRACKER_PATH = path
gw = backtest.get_glb_wish_summary(backtest.CATEGORY_GLB_WISH_HIGH)
h20, h5 = gw["horizons"]["20"], gw["horizons"]["5"]
assert (h20["n_exec"], h20["avg_alpha_exec"], h20["n_beta"], h20["avg_beta"], h20["avg_alpha_beta_exec"]) == (22, 3.13, 22, 0.22, 0.3), h20
assert h5["avg_alpha_exec"] == 0.91 and h5["avg_alpha_beta_exec"] == -0.41, h5
x = next(r for r in recs.values() if (r.get("horizons") or {}).get("20", {}).get("ret_exec") is not None and r["beta"] is not None)["horizons"]["20"]
assert backtest.beta_alpha(x, 0.0) == x["ret_exec"] and backtest.beta_alpha(x, None) is None
print(f"  ✓ 20 сесии: алфа {h20['avg_alpha_exec']:+.2f}% → с бета (β {h20['avg_beta']:.2f}) {h20['avg_alpha_beta_exec']:+.2f}%; 5 сесии: {h5['avg_alpha_exec']:+.2f}% → {h5['avg_alpha_beta_exec']:+.2f}%")

print("── 3. Страницата (СИНТЕТИЧНО: рамката на брифа от 19.10) ──")
b = copy.deepcopy(B19)
b["glb_wish_high_book"] = gw
b.setdefault("backtest", {})["glb_wish_high"] = gw
with contextlib.redirect_stdout(io.StringIO()):
    page = flat(render.render_dashboard(b, publish=False))
assert re.search(r"алфа \+3\.13% ?; с бета \(средно β 0\.22\): алфа \+0\.30%", page), [m.start() for m in re.finditer("с бета", page)]
print("  ✓ «… алфа +3.13%; с бета (средно β 0.22): алфа +0.30%) …»")

print("── 4. Б4 (11.12): методът до числото — формулата и β по срок (РЕАЛНО — книгата към 10.12) ──")
assert gw["beta_method"] == {"sessions": 60, "min_returns": 40}
for h, x in gw["horizons"].items():                                                               # числата на реда се събират точно
    assert round(x["avg_ret_beta_exec"] - x["avg_beta_spy_exec"], 2) == x["avg_alpha_beta_exec"], (h, x)
assert (h20["beta_med"], h20["beta_min"], h20["beta_max"], h20["avg_ret_beta_exec"], h20["avg_beta_spy_exec"]) == (0.04, -0.61, 1.42, -0.64, -0.94), h20
assert (h5["n_beta"], h5["avg_beta"], h5["beta_med"]) == (41, 0.22, 0.12) and gw["horizons"]["10"]["avg_beta"] == 0.21
assert "Алфа с бета — как се смята: за всеки запис доходност (exec) − β × SPY за същите дати, после средно; β = cov / var на дневните доходности (Close) на акцията и SPY за 60 сесии преди сигнала (поне 40 общи — иначе записът е без бета)." in page
m = re.search(r"20 сесии — β средно 0\.22, медиана 0\.04 \(от -0\.61 до 1\.42\), 22 записа: -0\.64% − β × SPY \(-0\.94%\) = \+0\.30%\.", page)
assert m, page[page.find("Алфа с бета — как"):page.find("Алфа с бета — как") + 900]
old_b = copy.deepcopy(b); old_b["backtest"]["glb_wish_high"].pop("beta_method"); old_b["glb_wish_high_book"] = old_b["backtest"]["glb_wish_high"]
with contextlib.redirect_stdout(io.StringIO()):
    assert "Алфа с бета — как се смята" not in flat(render.render_dashboard(old_b, publish=False))           # стар бриф — без реда
print(f"  ✓ «{m.group(0)}»")
print("\n✅ test_glb_beta: всичко мина")

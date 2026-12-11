"""
11.12.2026 (пакет 11.12, А1): цената и причината на всеки изход в книгите Action / buy-stop. RGA и CSX (10.12, SPY −2.9%) се четяха „стоп · R=-1.0“ без цена. Проверено с бари:
и деветте затворени buy-stop записа са на −1.0R, защото в деня на изхода отварянето е над стопа и Low го минава — изход по стопа (правилото от 20.11: отваряне под стопа →
по отварянето, R под −1). Сега: „изход $255.73 на 10.12 — по стопа (отвори $265.14 над стопа, Low $247.56)“; гап — „гап под стопа $X — по отварянето“ (червено).

РЕАЛНО: tests/fixtures/buystop_exits_2026-12-11.json — 9-те записа и дневните им бари (Yahoo, 11.12). СИНТЕТИЧНО (означено): гапът под стопа в т. 3 (CSX с отваряне $48.00);
рамката на страницата (brief_2026-10-19.json).
Пускане: python test_exit_info.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib, tempfile, io, contextlib, re, html as _h
import pandas as pd
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_exit_info_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import trade_sim, backtest, render

FX = json.loads((ROOT / "tests" / "fixtures" / "buystop_exits_2026-12-11.json").read_text(encoding="utf-8"))
def bars(k):
    df = pd.DataFrame.from_dict(FX["bars"][k]["bars"], orient="index", columns=["Open", "High", "Low", "Close"])
    df.index = pd.to_datetime(df.index)
    return df

print("── 1. РЕАЛНО: и деветте — по стопа, отварянето над стопа ──")
assert len(FX["records"]) == 9
for k, r in FX["records"].items():
    x = backtest.exit_info(r)
    assert x["how"] == "stop" and x["price"] == r["stop_loss"] and r["realized_r"] == -1.0, (k, x)
    res = trade_sim.simulate(r, bars(k), None)
    assert (res["status"], res["exit_date"], res["exit_price"], res["realized_r"]) == ("stopped", r["exit_date"], r["exit_price"], -1.0), (k, res)
    b = FX["bars"][k]["bars"][r["exit_date"]]
    assert res["exit_open"] == b[0] and res["exit_low"] == b[2] and b[0] > r["stop_loss"] >= b[2], (k, b)
print("  ✓ 9 от 9: отварянето над стопа, Low под него; симулацията пази exit_open / exit_low (RGA 10.12 — $265.14 / $247.56; CSX — $48.72 / $48.15)")

print("── 2. Записът отпреди полетата — причината пак се знае ──")
r = FX["records"]["RGA_2026-11-09_buystop"]
assert "exit_open" not in r and backtest.exit_info(r)["open"] is None and backtest.exit_info(r)["how"] == "stop"
print("  ✓ RGA без exit_open → „по стопа“ (отвори над него — Low го докосна)")

print("── 3. СИНТЕТИЧНО: CSX с отваряне $48.00 под стопа $48.67 на 10.12 → по отварянето, R под −1 ──")
k = "CSX_2026-11-27_buystop"
g = bars(k); g.loc["2026-12-10", "Open"] = 48.0
res = trade_sim.simulate(FX["records"][k], g, None)
assert res["exit_price"] == 48.0 and res["realized_r"] < -1.0
x = backtest.exit_info({**FX["records"][k], **{kk: res[kk] for kk in ("exit_price", "exit_date", "exit_open", "exit_low", "status")}})
assert x["how"] == "gap_open"
print(f"  ✓ изход $48.00, R={res['realized_r']} — „гап под стопа“")

print("── 4. Страницата: книгата buy-stop (СИНТЕТИЧНО: рамката от 19.10 с реалните записи) ──")
tr = {kk: dict(v, exit_open=FX["bars"][kk]["bars"][v["exit_date"]][0], exit_low=FX["bars"][kk]["bars"][v["exit_date"]][2]) if kk.startswith("RGA") else dict(v)
      for kk, v in FX["records"].items()}
path = config.DATA_DIR / "backtest_tracker.json"
path.write_text(json.dumps(tr, ensure_ascii=False), encoding="utf-8")
backtest._TRACKER_PATH = path
bs = backtest.get_buystop_summary()
b = copy.deepcopy(json.loads((ROOT / "tests" / "fixtures" / "brief_2026-10-19.json").read_text(encoding="utf-8")))
b.setdefault("backtest", {})["buystop"] = bs
with contextlib.redirect_stdout(io.StringIO()):
    page = re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", render.render_dashboard(b, publish=False))))
assert "стоп · изход $255.73 на 10.12 — по стопа (отвори $265.14 над стопа, Low $247.56) · R=-1.0" in page, page[page.find("RGA"):page.find("RGA") + 300]
assert "стоп · изход $48.67 на 10.12 — по стопа (отвори над него — Low го докосна) · R=-1.0" in page
print("  ✓ RGA: «изход $255.73 на 10.12 — по стопа (отвори $265.14 над стопа, Low $247.56)»; CSX: «… (отвори над него — Low го докосна)»")
print("\n✅ test_exit_info: всичко мина")

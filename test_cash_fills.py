"""
11.12.2026 (пакет 11.12, Б1 — решение от 10.12, отворен въпрос 4): входовете в ден с режим Cash се записват с етикет „Cash“ и с отделна статистика, извън
основната. До 11.12: 17 такива входа (buy-stop 4, qm_breakout 1 — GKOS +0.65R, „GLB по Уиш“ 12) влизаха в средните на книгите. Сега: основната статистика —
без тях; в списъците остават с етикет „Cash“; заглавието казва „(+ N с вход в режим Cash — отделно)“; под статистиката — „Вход в режим Cash — отделна
статистика, извън основната (N): …; Затворени k: средно …, печеливши …“. Режимът при входа — fill_regime (А3 от 10.12): CROX — картата в Defensive, вход в Cash.

РЕАЛНО: tests/fixtures/cash_fills_2026-12-11.json (17-те записа + сравнителни затворени) и tests/fixtures/buystop_exits_2026-12-11.json (9-те затворени buy-stop).
СИНТЕТИЧНО: рамката на страницата (brief_2026-10-19.json).
Пускане: python test_cash_fills.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib, tempfile, io, contextlib, re, html as _h
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_cash_fills_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import backtest, render

FX = json.loads((ROOT / "tests" / "fixtures" / "cash_fills_2026-12-11.json").read_text(encoding="utf-8"))
BS = json.loads((ROOT / "tests" / "fixtures" / "buystop_exits_2026-12-11.json").read_text(encoding="utf-8"))["records"]
CASH = FX["cash"]

print("── 1. is_cash_fill — по режима при входа, не по картата (РЕАЛНО) ──")
assert len(CASH) == 17 and all(backtest.is_cash_fill(r) for r in CASH.values())
assert backtest.is_cash_fill(CASH["CROX_2026-11-20_buystop"]) and CASH["CROX_2026-11-20_buystop"]["regime"] == "Defensive"
assert not backtest.is_cash_fill(BS["CSX_2026-11-27_buystop"]) and BS["CSX_2026-11-27_buystop"]["regime"] == "Cash"          # картата в Cash, входът в Defensive
assert not backtest.is_cash_fill({"fill_regime": "Cash"})                                                                      # без вход — не
from collections import Counter
print("  ✓", dict(Counter(r["category"] for r in CASH.values())), "; CROX (Defensive → Cash) — да, CSX (Cash → Defensive) — не")

path = config.DATA_DIR / "backtest_tracker.json"
path.write_text(json.dumps({**BS, **CASH, **FX["qm_other"], **FX["gw_other"]}, ensure_ascii=False), encoding="utf-8")
backtest._TRACKER_PATH = path

print("── 2. buy-stop: основната статистика без 4-те; редовете — с тях ──")
bs = backtest.get_buystop_summary()
assert (bs["records"], bs["closed"], bs["avg_realized_r"]) == (9, 9, -1.0), (bs["records"], bs["closed"], bs["avg_realized_r"])
cf = bs["cash_fills"]
assert cf["n"] == 4 and [x["ticker"] for x in cf["rows"]] == ["WMG", "SN", "CROX", "USFD"] and cf["n_result"] == 0 and cf["avg"] is None
assert {p["ticker"] for p in bs["live"] if p["cash_fill"]} == {"WMG", "SN", "CROX", "USFD"}
print(f"  ✓ записани 9 (+ 4 в Cash), затворени 9, среден R −1.00; живите редове — с етикета: {[p['ticker'] for p in bs['live'] if p['cash_fill']]}")

print("── 3. qm_breakout: GKOS (+0.65R) — извън средното ──")
qm = backtest.get_qm_summary()
assert qm["closed"] == 3 and qm["avg_realized_r"] == round(sum(r["realized_r"] for r in FX["qm_other"].values()) / 3, 2)
q = qm["cash_fills"]
assert q["n"] == 1 and q["n_result"] == 1 and q["avg"] == 0.65 and q["wins"] == 1
assert any(r["ticker"] == "GKOS" and r["cash_fill"] for r in qm["recent"])
print(f"  ✓ затворени 3, среден R {qm['avg_realized_r']:+.2f} (без GKOS); Cash: 1, +0.65R; GKOS остава в „Последни затворени“ с етикета")

print("── 4. GLB по Уиш: 12 в Cash — отделно, средно exec по същото правило (отворените — по текущата цена) ──")
gw = backtest.get_glb_wish_summary(backtest.CATEGORY_GLB_WISH_HIGH)
assert gw["records"] == 4 and gw["cash_fills"]["n"] == 12
vals = [r["return_pct_exec"] for r in CASH.values() if r["category"] == "glb_wish_high" and r.get("return_pct_exec") is not None]
assert gw["cash_fills"]["n_result"] == len(vals) and gw["cash_fills"]["avg"] == round(sum(vals) / len(vals), 2)
assert sum(1 for p in gw["rows"] if p["cash_fill"]) == 12
print(f"  ✓ основната: 4 записа; Cash: 12, средно exec {gw['cash_fills']['avg']:+.2f}% ({gw['cash_fills']['n_result']} с резултат); в таблицата — 12 с етикета")

print("── 5. Страницата (СИНТЕТИЧНО: рамката от 19.10 с реалните книги) ──")
b = copy.deepcopy(json.loads((ROOT / "tests" / "fixtures" / "brief_2026-10-19.json").read_text(encoding="utf-8")))
bt = b.setdefault("backtest", {})
bt.update(buystop=bs, qm_breakout=qm, glb_wish_high=gw)
with contextlib.redirect_stdout(io.StringIO()):
    raw = render.render_dashboard(b, publish=False)
page = re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", raw)))
assert "Записани: 9 (+ 4 с вход в режим Cash — отделно)" in page
assert "Вход в режим Cash — отделна статистика, извън основната (4): WMG 23.11 (+0.07R, отворен), SN 25.11 (+0.76R, отворен), CROX 27.11 (-0.63R, отворен), USFD 27.11 (-0.02R, отворен). Затворени — още няма." in page, page[page.find("Вход в режим Cash"):page.find("Вход в режим Cash") + 400]
assert "(1): GKOS 23.11 (+0.65R). Затворени 1: средно +0.65R, печеливши 1." in page
assert re.search(r"\(12\): MAR 23\.11 \(\+1\.8%, отворен\), .*С резултат \(отворените — по текущата цена\) 12: средно [+-]\d+\.\d\d%, печеливши \d+\.", page)
assert raw.count('title="Вход в ден с режим Cash') >= 4 + 1 + 12
print("  ✓ «Записани: 9 (+ 4 с вход в режим Cash — отделно)»; редовете «Вход в режим Cash — отделна статистика…» в трите книги; етикетът „Cash“ в редовете")
print("\n✅ test_cash_fills: всичко мина")

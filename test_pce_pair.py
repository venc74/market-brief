"""
11.12.2026 (пакет 11.12, Б5): „Основна инфлация 2.37%“ (Dallas Fed Trimmed Mean PCE) стои до „Базов PCE 3.3%“ — разлика 0.9 п.п. Проверено: и двете са г/г и за един и
същ месец (октомври 2026); числата съвпадат с FRED (PCEPILFE 131.312 / 127.165 − 1 = 3.26%; PCETRIM12M159SFRBDAL 2.37). Разликата е реална: базовият PCE маха само
храните и енергията, Trimmed Mean — крайните ценови промени във всички категории; от 1991 медианата на |разликата| е 0.26 п.п., 0.89 — най-голямата от май 2022 (расте от
декември 2025: 0.40 → 0.89). Изравняване не трябва — сега плочката на базовия PCE го казва; при различни месеци — жълто „⚠ различни месеци“.

РЕАЛНО: tests/fixtures/pce_pair_fred_2026-12-11.json — двете серии от FRED (09.2024 → 10.2026), свалени на 11.12.2026. СИНТЕТИЧНО: различни месеци (т. 3); рамката на страницата.
Пускане: python test_pce_pair.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib, tempfile, io, contextlib, re, html as _h, datetime as dt
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_pce_pair_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import macro_layer, render

FX = json.loads((ROOT / "tests" / "fixtures" / "pce_pair_fred_2026-12-11.json").read_text(encoding="utf-8"))
flat = lambda s: re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", s)))

print("── 1. РЕАЛНО (FRED, 11.12): и двете — г/г за октомври 2026 ──")
pc = macro_layer.pce_core_signal([tuple(x) for x in FX["PCEPILFE"]], today=dt.date(2026, 12, 11))
assert (pc["value"], pc["date"], pc["month"], pc["prev_value"]) == (3.26, "2026-10-01", "октомври", 3.14), pc
tm_d, tm_v = FX["PCETRIM12M159SFRBDAL"][-1]
assert (tm_d, tm_v) == ("2026-10-01", 2.37)
ci = {"value": tm_v, "date": tm_d, "month": "октомври"}                                   # както core_inflation() го връща — РЕАЛНО: брифът от 11.12
pair = macro_layer.pce_pair(ci, pc)
assert pair == {"same_month": True, "core": 3.26, "trimmed": 2.37, "core_month": "октомври 2026", "trimmed_month": "октомври 2026", "gap_pp": 0.89,
                "show": True, "gap_limit": 0.72}, pair                                     # 17.12.2026 (В7): 0.89 ≥ 0.72 (90-ият перцентил от 1991) — редът се показва
idx = dict((d, v) for d, v in FX["PCEPILFE"]); tm = dict((d, v) for d, v in FX["PCETRIM12M159SFRBDAL"])
gap = lambda d: round((idx[d] / idx[f"{int(d[:4]) - 1}{d[4:]}"] - 1) * 100 - tm[d], 2)
assert (gap("2025-12-01"), gap("2026-10-01")) == (0.40, 0.89)                              # разликата расте от декември 2025
print(f"  ✓ базов {pair['core']}% срещу Trimmed Mean {pair['trimmed']}% — {pair['gap_pp']:+.2f} п.п., един месец; декември 2025: {gap('2025-12-01'):+.2f}")

print("── 2. Страницата (СИНТЕТИЧНО: рамката на брифа от 19.10) ──")
b = copy.deepcopy(json.loads((ROOT / "tests" / "fixtures" / "brief_2026-10-19.json").read_text(encoding="utf-8")))
b["macro"]["core_inflation"] = ci; b["macro"]["pce_core"] = pc
with contextlib.redirect_stdout(io.StringIO()):
    page = flat(render.render_dashboard(b, publish=False))
want = ("Срещу основната инфлация: и двете — г/г за октомври 2026; 3.26% срещу 2.37% = +0.89 п.п. — необичайно голяма (≥ 0.72 п.п., 90-ият перцентил от 1991). Не е разминаване в данните: базовият PCE маха само храните и енергията, "
        "Trimmed Mean на Dallas Fed — най-крайните ценови промени във всички категории.")
assert want in page, page[page.find("Базов PCE"):page.find("Базов PCE") + 700]
print("  ✓ «" + want[:110] + "…»")

print("── 3. СИНТЕТИЧНО: различни месеци / липсваща серия ──")
ci_sep = {**ci, "date": "2026-09-01", "month": "септември", "value": 2.27}
p2 = macro_layer.pce_pair(ci_sep, pc)
assert p2["same_month"] is False and "gap_pp" not in p2
b["macro"]["core_inflation"] = ci_sep
with contextlib.redirect_stdout(io.StringIO()):
    page = flat(render.render_dashboard(b, publish=False))
assert "⚠ Срещу основната инфлация: различни месеци — базов PCE за октомври 2026, Trimmed Mean за септември 2026; не се сравняват направо." in page
assert macro_layer.pce_pair({"value": None}, pc) is None and macro_layer.pce_pair(None, pc) is None and macro_layer.pce_pair(ci, {"value": None}) is None
print("  ✓ различни месеци — жълт ред без разлика; без данни — без ред")

print("── 4. 17.12.2026 (В7) РЕАЛНО: декември 2025 (+0.40 п.п. — под 90-ия перцентил) → без ред ──")
pc_d = macro_layer.pce_core_signal([tuple(x) for x in FX["PCEPILFE"] if x[0] <= "2025-12-01"], today=dt.date(2026, 2, 20))
ci_d = {"value": tm["2025-12-01"], "date": "2025-12-01", "month": "декември"}
p4 = macro_layer.pce_pair(ci_d, pc_d)
assert p4["same_month"] and p4["gap_pp"] == 0.40 and p4["show"] is False, p4
b["macro"]["core_inflation"] = ci_d; b["macro"]["pce_core"] = pc_d
with contextlib.redirect_stdout(io.StringIO()):
    page = flat(render.render_dashboard(b, publish=False))
assert "Срещу основната инфлация" not in page
assert p2["show"] is True                                                                       # различни месеци — винаги
print("  ✓ +0.40 п.п. в един месец — без ред; различни месеци — винаги")
print("\n✅ test_pce_pair: всичко мина")

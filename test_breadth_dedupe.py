"""
17.12.2026 (пакет 17.12, А3): историята на breadth не записва стара стойност като нов бриф. На 16.12 Yahoo не обнови бара за 15.12: breadth 28.1% — същата сесия (14.12)
като брифа от 15.12 → „от предишния бриф (15.12) 28.1% → 28.1%, +0.0 п.п.“, перцентил от 87 брифа вместо 86; на 17.12 „от 88 брифа“ още съдържа дубликата.
Сега: всяка точка носи сесията си (as_of, иначе bar_freshness.data_from при застоял бар, иначе последната сесия преди брифа) и бриф от същата сесия като предишния не е
нова точка (thermometer.brief_data_date / breadth_history); днешна стойност от същата сесия като последната точка — бележка вместо „+0.0 п.п.“.

РЕАЛНО: tests/fixtures/breadth_history_2026-12-17.json — стойностите и bar_freshness от 89-те брифа 14.08–17.12 (дубликати: 16.12 = 15.12 (14.12), 08.09 = 07.09 (04.09, Labor Day)).
СИНТЕТИЧНО (означено): брифовете във временната папка съдържат само тези полета; as_of = 14.12 на днешния уред на 16.12 — датата, която новият код записва (bar_freshness:
918 от 918 тикъра с последен бар 14.12 — реално).
Пускане: python test_breadth_dedupe.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib, tempfile
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_bdedupe_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import thermometer as th

ROWS = json.loads((ROOT / "tests" / "fixtures" / "breadth_history_2026-12-17.json").read_text(encoding="utf-8"))["rows"]
assert len(ROWS) == 89 and ROWS[-1][:2] == ["2026-12-17", 23.4]
for d, v, ok, df in ROWS:
    b = {"date": d, "thermometer": {"indicators": [{"name": "Market Breadth (% над 40dMA)", "value": v, "status": "yellow"}]}}
    if ok is not None:
        b["bar_freshness"] = {"ok": ok, "data_from": df}
    (config.DATA_DIR / f"{d}.json").write_text(json.dumps(b), encoding="utf-8")

print("── 1. РЕАЛНО: историята без дубликатите ──")
h17 = th.breadth_history("2026-12-17")
assert len(h17) == 86 and "2026-12-16" not in [x[0] for x in h17] and "2026-09-08" not in [x[0] for x in h17], len(h17)
assert h17[-1] == ("2026-12-15", 28.1, "2026-12-14")
print(f"  ✓ 17.12: {len(h17)} точки (88 брифа преди днес − 16.12 и 08.09 — същата сесия като предишния)")

print("── 2. РЕАЛНО: 16.12 — днешната стойност е от сесията на последната точка ──")
h16 = th.breadth_history("2026-12-16")
ind = {"name": "Market Breadth (% над 40dMA)", "value": 28.1, "status": "yellow", "as_of": "2026-12-14", "label": "28.1% над 40dMA (слаба/тясна ширина)"}
r = th.breadth_relative(ind, h16)
assert r["relative"]["n"] == 85 and r["relative"]["same_session_as"] == "2026-12-15", r["relative"]
assert "стойността е от 14.12, като в брифа от 15.12 — дневният бар не е обновен, не е нова точка" in r["label"] and "+0.0 п.п." not in r["label"], r["label"]
print(f"  ✓ «{r['label'][:150]}…»")

print("── 3. РЕАЛНО: 17.12 — нова сесия (16.12), сравнението с 15.12 ──")
r17 = th.breadth_relative({"name": "Market Breadth (% над 40dMA)", "value": 23.4, "status": "yellow", "as_of": "2026-12-16", "label": "23.4% над 40dMA (слаба/тясна ширина)"}, h17)
assert r17["relative"]["n"] == 86 and "от предишния бриф (15.12) 28.1% → 23.4%, -4.7 п.п." in r17["label"] and "same_session_as" not in r17["relative"], r17["label"]
print("  ✓ „перцентил от 86 брифа“, „от предишния бриф (15.12) 28.1% → 23.4%“")
print("ВСИЧКО МИНА")

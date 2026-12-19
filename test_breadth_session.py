"""
19.12.2026 (пакет 19.12, Б1 и Б2): ширината „за 5 сесии“ — по датата на сесията; думата и прагът — по един метод.
На живо, 18.12: „за 5 сесии 52.2% → 31.0% — стеснява се“ (52.2% е от 09.12, шест сесии назад — 15.12 няма точка) и „31.0% — в средата“ до „под 25-и = 31.2% — слаба“.

РЕАЛНО: tests/fixtures/breadth_history_2026-12-17.json (стойностите от брифовете 14.08–17.12); 31.0% (18.12, сесия 17.12) — от брифа; BACK — % над 40dMA по сесии, пресметнат на
19.12.2026 от дневните бари на Yahoo за универса (918 тикъра; market_breadth): срещу 9-те записани стойности 04–17.12: 8 съвпадат, 04.12 е 59.9 срещу 60.0; 15.12 е 21.2%.
СИНТЕТИЧНО (означено): т. 3 — брифът от 23.12.
Пускане: python test_breadth_session.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib, tempfile
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_bsess_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import thermometer as th
NAME = "Market Breadth (% над 40dMA)"
BACK = {"2026-12-04": 59.9, "2026-12-07": 53.5, "2026-12-08": 51.0, "2026-12-09": 52.2, "2026-12-10": 33.7, "2026-12-11": 35.0, "2026-12-14": 28.1, "2026-12-15": 21.2, "2026-12-16": 23.4,
        "2026-12-17": 31.0}


def put(d, v, ok=None, df=None, **k):
    b = {"date": d, "thermometer": {"indicators": [{"name": NAME, "value": v, "status": "yellow", **k}]}, **({"bar_freshness": {"ok": ok, "data_from": df}} if ok is not None else {})}
    (config.DATA_DIR / f"{d}.json").write_text(json.dumps(b), encoding="utf-8")


for d, v, ok, df in json.loads((ROOT / "tests" / "fixtures" / "breadth_history_2026-12-17.json").read_text(encoding="utf-8"))["rows"]:
    put(d, v, ok, df)
ind = lambda v, as_of, **k: {"name": NAME, "value": v, "status": "yellow", "as_of": as_of, "label": f"{v}% над 40dMA (слаба/тясна ширина)", **k}

print("── 1. РЕАЛНО: 18.12 — пет сесии назад е 10.12 (33.7%), не 09.12 (52.2%) ──")
h = th.breadth_history("2026-12-18")
r = th.breadth_relative(ind(31.0, "2026-12-17", back=dict(BACK)), h, th.breadth_filled("2026-12-18"))
assert " · за 5 сесии (10.12) 33.7% → 31.0% — без ясна посока (под ±5 п.п.)" in r["label"] and "52.2%" not in r["label"], r["label"]
assert r["filled"] == {"2026-12-15": 21.2} and "back" not in r and r["relative"]["prev_session"] == "2026-12-10", r
diff = {x[2]: round(BACK[x[2]] - x[1], 1) for x in h if x[2] in BACK}                  # цените срещу записаните в брифовете
assert len(diff) == 8 and {d: v for d, v in diff.items() if v} == {"2026-12-04": -0.1}, diff
print("  ✓", r["label"][r["label"].index("· за 5"):][:75])

print("── 2. РЕАЛНО: думата и прагът — един метод ──")
assert r["relative"]["low"] == 31.0 and "в средата спрямо собствената история: 25-и перцентил от 87 брифа (от 14.08; праг: под 25-и = 31.0% — слаба, от 75-и = 60.1% — силна)" in r["label"], r["label"]
for v in [x / 10 for x in range(150, 700, 3)]:                                        # СИНТЕТИЧНО: всяка стойност — думата, прагът и перцентилът са в съгласие
    q = th.breadth_relative(ind(v, "2026-12-17"), h)["relative"]
    w = q["word"].split(" спрямо")[0]
    assert (w == "слаба") == (v < q["low"]) == (q["pct"] < 25) and (w == "силна") == (v >= q["high"]) == (q["pct"] >= 75), (v, q)
print("  ✓ 31.0% — „в средата“, прагът „под 31.0%“; 184 стойности — без противоречие")

print("── 3. СИНТЕТИЧНО: 23.12 — пет сесии назад е 15.12: попълнената точка; без нея — казва го ──")
put("2026-12-18", 31.0, as_of="2026-12-17", filled={"2026-12-15": 21.2})
for d, v, s in (("2026-12-21", 38.2, "2026-12-18"), ("2026-12-22", 37.0, "2026-12-21")):
    put(d, v, as_of=s)
h23 = th.breadth_history("2026-12-23")
assert th.breadth_filled("2026-12-23") == {"2026-12-15": 21.2}
a = th.breadth_relative(ind(39.0, "2026-12-22"), h23, th.breadth_filled("2026-12-23"))["label"]
assert " · за 5 сесии (15.12, от цените на универса) 21.2% → 39.0% — разширява се" in a, a
b = th.breadth_relative(ind(39.0, "2026-12-22"), h23)["label"]
assert " · за 5 сесии: няма точка за 15.12" in b, b
print("  ✓ 21.2% → 39.0%; без цените — „няма точка за 15.12“")
print("ВСИЧКО МИНА")

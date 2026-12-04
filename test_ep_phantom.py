"""
04.12.2026 (пакет 30.11–04.12, А3): фантомни after-hours гапове. RVTY 27.11 (съкратена сесия): „+19.8%“ — два бара след затварящия търг (14:10 и 14:15 Ню Йорк) с една и съща
цена $181.2635 и нулев обем; отвори +0.79%. Записът в дневника на EP промени реда 24 → 25 записа и 88% → 84% (брифът от 01.12).
Правилото: в зоната на гапа (Close ≥ затварянето × 1.10, баровете след минутата на затварянето) — ≥ config.QM_EP_AH_MIN_PRICES (2) различни цени. Обемът не става: в after-hours
на Yahoo е 0 и при истинските гапове (10 от 10 в дневника). Измерване върху всичките 11 after-hours записа (08.10–27.11, реалните 5-мин. бари, свалени 04.12): само RVTY — 1 цена; останалите — от 6 (HUM) до 118 (SMCI, APP).

РЕАЛНО: tests/fixtures/ep_ah_phantom_2026-11-27.json — 5-мин. бари на Yahoo (prepost) за RVTY 27.11 и HUM 08.10 (свалени 04.12) и записите им в data/ep_ah_log.json.
СИНТЕТИЧНО (означено): т. 4 — поставянето в рамката на брифа от 19.10 (tests/fixtures/brief_2026-10-19.json).
Пускане: python run_tests.py test_ep_phantom
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, io, contextlib, pathlib, tempfile
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_phantom_")
import pandas as pd
from src import qm_ep

FX = json.loads((ROOT / "tests" / "fixtures" / "ep_ah_phantom_2026-11-27.json").read_text(encoding="utf-8"))


def frame(k):
    df = pd.read_json(io.StringIO(json.dumps(FX["bars"][k])))
    df.index = pd.to_datetime(df.index, utc=True)
    return df


RV, HUM = frame("RVTY|2026-11-27"), frame("HUM|2026-10-08")
print("── 1. РЕАЛНО: различните цени в зоната на гапа ──")
assert qm_ep.gap_prices(RV, "2026-11-27", 151.27, 10) == 1
assert qm_ep.gap_prices(HUM, "2026-10-08", [e for e in FX["entries"] if e["ticker"] == "HUM"][0]["prev_close"], 10) == 6
print("  ✓ RVTY 27.11 — 1 цена ($181.2635 в 14:10 и 14:15, обем 0); HUM 08.10 — 6 (два бара в 19:50 и 19:55, отвори +16.4%)")

print("── 2. РЕАЛНО: скенерът — RVTY е фантом, HUM остава ──")
with contextlib.redirect_stdout(io.StringIO()):
    rows, diag = qm_ep.scan_after_hours({"RVTY": RV})
# гапът тук е спрямо последния редовен бар преди търга (12:45, $150.37) — +20.54%; в дневника 19.83% е спрямо търга в 13:00 ($151.27)
assert rows == [] and diag["phantom"] == [{"ticker": "RVTY", "gap_pct": 20.54, "ah_price": 181.2635, "prices": 1}], (rows, diag)
with contextlib.redirect_stdout(io.StringIO()):
    rows, diag = qm_ep.scan_after_hours({"HUM": HUM})
assert [r["ticker"] for r in rows] == ["HUM"] and rows[0]["ah_gap_prices"] == 6 and diag["phantom"] == []
print("  ✓ RVTY — вън, в diag[\"phantom\"]; HUM — гап с 6 цени (и двата — с 3 бара след затварянето: досегашният праг QM_EP_MIN_AH_BARS ги пуска)")

print("── 3. дневникът: записът на RVTY — белег, извън статистиката ──")
log = {"entries": copy.deepcopy(FX["entries"])}
assert qm_ep.mark_phantoms(log) == 1 and qm_ep.mark_phantoms(log) == 0
rv = [e for e in log["entries"] if e["ticker"] == "RVTY"][0]
assert rv["phantom"]["why"].startswith("2 бара след затварянето") and rv["open_gap_pct"] == 0.79
j = qm_ep.summarize_journal(log["entries"])
assert j["n"] == 1 and j["held_pct"] == 100.0, j                                        # само HUM
s = qm_ep.summarize_log(log["entries"])
assert s["entries"] == 1 and s["resolved"] == 1
p = pathlib.Path(_tmp.name) / "ep_ah_log.json"
p.write_text(json.dumps({"entries": FX["entries"]}), encoding="utf-8")
assert [e for e in qm_ep.load_log(p)["entries"] if e["ticker"] == "RVTY"][0]["phantom"]          # load_log слага белега
assert j["phantom"] == [{"ticker": "RVTY", "session": "2026-11-27"}]
print(f"  ✓ белегът: «{rv['phantom']['why']}»; редът на дневника — без RVTY")

print("── 4. страницата: редът на дневника и днешният фантом (СИНТЕТИЧНО: рамката от 19.10) ──")
import re, html as _h
from src import render
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(exist_ok=True); config.DOCS_DIR.mkdir(exist_ok=True)
B = json.loads((ROOT / "tests" / "fixtures" / "brief_2026-10-19.json").read_text(encoding="utf-8"))
B["qm_ep"] = {"ok": True, "session": "2026-11-27", "rows": [], "not_neglected": [], "notes": [], "diag": {"tickers_with_ah": 512},
              "log": {"journal": j}}
with contextlib.redirect_stdout(io.StringIO()):
    _, d_rv = qm_ep.scan_after_hours({"RVTY": RV})
    B["qm_ep"]["diag"]["phantom"] = d_rv["phantom"]
    page = render.render_dashboard(B, publish=False)
txt = re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", page)))
assert "Не са гапове — една цена след затварянето, повторена, без обем: RVTY +20.5% ($181.26, 1 цена)" in txt, txt[txt.find("after-hours гапове"):][:300]
assert "без фантомните after-hours записи (RVTY 27.11 — една цена след затварянето)" in txt
print("  ✓ «Не са гапове — една цена след затварянето … RVTY +20.5% ($181.26, 1 цена)»; дневникът — «без фантомните after-hours записи (RVTY 27.11 …)»")
print("\n✅ test_ep_phantom: всичко мина")

"""
10.12.2026 (пакет 10.12, Б2): подновеният buy-stop. LLY: прозорецът 03–09.12 ($1475.25) изтече без вход, на 10.12 — нов запис на същото ниво (до 16.12). „Не се задействаха 8“
броеше всеки изтекъл прозорец; същото ниво се повтаря и при ZBRA, NDAQ, CSX, AJG. Сега: "renewal_of" върху новия запис (backtest.stamp_renewals), редът в таблицата —
„· подновен (от 03.12)“, обобщението — „не се задействаха 8 (…) — по сетъп 3 (на същото ниво отново: …)“.

РЕАЛНО: tests/fixtures/buystop_book_2026-12-10.json — всички записи на buy-stop книгата към 10.12; brief_2026-10-19.json — рамката на страницата.
Пускане: python test_buystop_renewal.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib, tempfile, io, contextlib, re, html as _h
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_bs_renew_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import backtest, render

FX = json.loads((ROOT / "tests" / "fixtures" / "buystop_book_2026-12-10.json").read_text(encoding="utf-8"))["records"]
B19 = json.loads((ROOT / "tests" / "fixtures" / "brief_2026-10-19.json").read_text(encoding="utf-8"))
flat = lambda s: re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", s)))

print("── 1. РЕАЛНО: петте подновявания на същото ниво ──")
tr = copy.deepcopy(FX)
assert backtest.stamp_renewals(tr) == 5 and backtest.stamp_renewals(tr) == 0                      # идемпотентно
ren = {k: r["renewal_of"] for k, r in tr.items() if r.get("renewal_of")}
assert ren == {"ZBRA_2026-10-21_buystop": "ZBRA 2026-10-14", "NDAQ_2026-11-25_buystop": "NDAQ 2026-11-13", "CSX_2026-11-27_buystop": "CSX 2026-11-17",
               "AJG_2026-12-08_buystop": "AJG 2026-11-27", "LLY_2026-12-10_buystop": "LLY 2026-12-03"}, ren
assert "renewal_of" not in tr["LLY_2026-12-03_buystop"]                                            # LLY 19.11 ($1453) → 03.12 ($1475.25) — друго ниво
print("  ✓ " + ", ".join(sorted(ren.values())))

print("── 2. РЕАЛНО: по сетъп — 3 без вход (AFG, LLY 19.11, MNST) от 8 изтекли прозореца ──")
path = config.DATA_DIR / "backtest_tracker.json"
path.write_text(json.dumps(tr, ensure_ascii=False), encoding="utf-8")
backtest._TRACKER_PATH = path
bs = backtest.get_buystop_summary()
rn = bs["renewals"]
assert bs["not_triggered"] == 8 and rn["not_triggered_setups"] == 3
assert [(c["ticker"], c["dates"], c["last_status"]) for c in rn["chains"]] == [("ZBRA", ["14.10", "21.10"], "stopped"), ("NDAQ", ["13.11", "25.11"], "open"),
       ("CSX", ["17.11", "27.11"], "open"), ("AJG", ["27.11", "08.12"], "pending"), ("LLY", ["03.12", "10.12"], "pending")]
print("  ✓ 8 прозореца, 3 сетъпа без вход; ZBRA, NDAQ, CSX — после с вход; AJG, LLY — чакат")

print("── 3. Страницата (СИНТЕТИЧНО: рамката на брифа от 19.10) ──")
b = copy.deepcopy(B19)
b["backtest"] = {**(b.get("backtest") or {}), "buystop": bs}
with contextlib.redirect_stdout(io.StringIO()):
    page = flat(render.render_dashboard(b, publish=False))
assert "— по сетъп 3 (на същото ниво отново: ZBRA 14.10 → 21.10 — с вход — стоп; NDAQ 13.11 → 25.11 — с вход (отворена);" in page
assert "LLY 03.12 → 10.12 — чака)" in page and "· подновен 1 път (от 03.12)" in page                 # 11.12.2026 (пакет 11.12, Б2): „подновен N пъти“
print("  ✓ «— по сетъп 3 (на същото ниво отново: ZBRA 14.10 → 21.10 — с вход — стоп; …)» и «· подновен 1 път (от 03.12)»")

print("── 4. Б2 (11.12): „подновен N пъти“, без таван — renewal_counts ──")
cnt = backtest.renewal_counts(list(tr.values()))
assert cnt[("LLY", "2026-12-10")] == {"n": 1, "first": "2026-12-03"} and cnt[("AJG", "2026-12-08")] == {"n": 1, "first": "2026-11-27"} and len(cnt) == 5    # РЕАЛНО
lly = [p for p in bs["live"] if p["ticker"] == "LLY"][0]
assert (lly["renewals"], lly["renewal_first"]) == (1, "2026-12-03")
# СИНТЕТИЧНО: LLY подновен още два пъти на същото ниво (17.12, 29.12) — веригата брои 3, първият — 03.12; таван няма
syn = copy.deepcopy(tr)
syn["LLY_2026-12-10_buystop"].update(status="not_triggered")
for d, v in (("2026-12-17", "2026-12-23"), ("2026-12-29", "2027-01-05")):
    syn[f"LLY_{d}_buystop"] = {**syn["LLY_2026-12-10_buystop"], "entry_date": d, "valid_through": v, "status": "not_triggered" if d < "2026-12-29" else "pending", "renewal_of": None}
assert backtest.stamp_renewals(syn) == 2                                                          # 17.12 и 29.12 — както в пускането
cnt = backtest.renewal_counts([r for r in syn.values()])
assert cnt[("LLY", "2026-12-17")] == {"n": 2, "first": "2026-12-03"} and cnt[("LLY", "2026-12-29")] == {"n": 3, "first": "2026-12-03"}
path.write_text(json.dumps(syn, ensure_ascii=False), encoding="utf-8")
b["backtest"]["buystop"] = backtest.get_buystop_summary()
with contextlib.redirect_stdout(io.StringIO()):
    page = flat(render.render_dashboard(b, publish=False))
assert "· подновен 3 пъти (от 03.12)" in page
print("  ✓ РЕАЛНО LLY 10.12 — 1 път (от 03.12); СИНТЕТИЧНО 03.12 → 10.12 → 17.12 → 29.12 — «· подновен 3 пъти (от 03.12)»")
print("\n✅ test_buystop_renewal: всичко мина")

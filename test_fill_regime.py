"""
10.12.2026 (пакет 10.12, А3): режимът при ВХОДА. LIVN в книгата на Kullamägi — „Cash“, а входът е на 30.11, когато сутрешният бриф е Defensive: колоната „Режим“
показваше режима в деня на записа (картата 23–24.11, Cash). GKOS — обратното: картата 20.11 при Defensive, входът 23.11 при Cash. Книгите записват във всички режими
(пакет 1б — режимът е таг; Cash спира картите, не измерването). Сега записът носи и "fill_regime" (backtest.stamp_fill_regime), колоната — „Cash → Defensive при входа (30.11)“.

РЕАЛНО: tests/fixtures/fill_regime_2026-12-10.json — записите на книгите с ден на записа / входа 20.11–02.12 (tracker-ът към 10.12) и режимът по сутрешния бриф 01.10–10.12.
Без мрежа, без data/. Пускане: python test_fill_regime.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib, copy, tempfile
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_fill_regime_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"; config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import backtest

FX = json.loads((ROOT / "tests" / "fixtures" / "fill_regime_2026-12-10.json").read_text(encoding="utf-8"))
REG, TR = FX["regimes"], copy.deepcopy(FX["records"])

print("── 1. РЕАЛНО: режимите 23.11–02.12 по сутрешните брифове ──")
assert [REG[d] for d in ("2026-11-20", "2026-11-23", "2026-11-24", "2026-11-25", "2026-11-27", "2026-11-30", "2026-12-01", "2026-12-02")] == \
       ["Defensive", "Cash", "Cash", "Cash", "Cash", "Defensive", "Defensive", "Defensive"]
print("  ✓ 20.11 Defensive · 23–27.11 Cash · от 30.11 Defensive")

print("── 2. stamp_fill_regime — LIVN, GKOS и всички записи с вход в периода ──")
n = backtest.stamp_fill_regime(TR, REG)
liv, gk = TR["LIVN_2026-11-24_qm"], next(r for k, r in TR.items() if k.startswith("GKOS") and r.get("fill_date"))
assert (liv["regime"], liv["fill_date"], liv["fill_regime"]) == ("Cash", "2026-11-30", "Defensive")
assert (gk["regime"], gk["fill_date"], gk["fill_regime"]) == ("Defensive", "2026-11-23", "Cash")
diff = sorted((backtest.record_category(r), r["ticker"], r["regime"], r["fill_regime"]) for r in TR.values() if r.get("fill_regime") and r["fill_regime"] != r.get("regime"))
filled = [r for r in TR.values() if r.get("fill_date")]
assert n == len(filled) and all(r.get("fill_regime") for r in filled) and len(diff) == 12, (n, len(filled), diff)
assert ("qm_breakout", "GKOS", "Defensive", "Cash") in diff and ("buystop", "CROX", "Defensive", "Cash") in diff and ("buystop", "NDAQ", "Cash", "Defensive") in diff
assert backtest.stamp_fill_regime(TR, {d: "Offensive" for d in REG}) == 0 and liv["fill_regime"] == "Defensive"                  # идемпотентно — не презаписва
nofill = next(r for r in TR.values() if not r.get("fill_date"))
assert "fill_regime" not in nofill                                                                                              # без вход — без поле
print(f"  ✓ {n} записа с вход; при {len(diff)} режимът при входа е друг: " + ", ".join(f"{t} {a}→{b}" for _, t, a, b in diff[:7]) + " …")

print("── 3. редът на книгата и шаблонът: „Cash → Defensive при входа (30.11)“ ──")
pathlib.Path(config.DATA_DIR / "backtest_tracker.json").write_text(json.dumps(TR, ensure_ascii=False), encoding="utf-8")
backtest._TRACKER_PATH = config.DATA_DIR / "backtest_tracker.json"
qs = backtest.get_qm_summary()
row = next(p for p in qs["live"] if p["ticker"] == "LIVN")
assert row["regime"] == "Cash" and row["fill_regime"] == "Defensive" and row["fill_date"] == "2026-11-30"
tpl = (ROOT / "templates" / "dashboard.html.j2").read_text(encoding="utf-8")
assert tpl.count("{{ regime_cell(p) }}") == 3 and tpl.count("Режим (картата → входа)") == 3 and "→ {{ p.fill_regime }} при входа" in tpl
print("  ✓ редът носи fill_regime; трите таблици (buy-stop, Kullamägi, GLB по Уиш) — „<картата> → <входа> при входа (ДД.ММ)“, когато са различни")
print("\n✅ test_fill_regime: всичко мина")

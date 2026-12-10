"""
10.12.2026 (пакет 10.12, А5): EP — (1) гапът спрямо сплит: SITM „+193.5%“ след затварянето на 04.12 е сплитът 3:1 на 07.12 (after-hours цената $415.00 — преди сплита, затварянето
$141.42 — след); (2) R след отварянето в дневника — „83% държат“ мери само дали гапът оцелява до отварянето.

РЕАЛНО: tests/fixtures/ep_split_r_2026-12-10.json — 5-мин. бари на SITM за 04.12 (Yahoo днес — и двата вида без корекцията), дневните бари на SITM (с корекцията), редът от календара
         на сплитовете (брифът от 07.12), дневникът на EP към 10.12 (91 записа), дните на пазарен гап и дневните бари на тикърите от дневника (канарчето NVDA — $120.89).
СИНТЕТИЧНО (означено на реда): кадърът, който Yahoo даде на 07.12 — редовните бари ÷ 3, after-hours както са (възстановен от записа в дневника: $141.4167 / $415.00).
Пускане: python test_ep_split_r.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib, tempfile, io, contextlib, re, html as _h
import pandas as pd
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_ep_split_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import qm_ep, render

FX = json.loads((ROOT / "tests" / "fixtures" / "ep_split_r_2026-12-10.json").read_text(encoding="utf-8"))
B19 = json.loads((ROOT / "tests" / "fixtures" / "brief_2026-10-19.json").read_text(encoding="utf-8"))
flat = lambda s: re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", s)))


def frame(rows: dict, tz: bool = False) -> pd.DataFrame:
    cols = ["Open", "High", "Low", "Close", "Volume"][:len(next(iter(rows.values())))]
    ix = pd.DatetimeIndex([pd.Timestamp(k) for k in rows])
    return pd.DataFrame(list(rows.values()), index=ix, columns=cols).sort_index()


F5 = frame(FX["sitm_5m"])
DAILY = frame(FX["sitm_daily"])
SPLIT = FX["split"]
print("── 1. РЕАЛНО: календарът — SITM 3:1 на 07.12; split_for / split_factor ──")
assert (SPLIT["ratio"], SPLIT["date"]) == ("3:1", "2026-12-07") and qm_ep.split_factor("3:1") == 3.0 and qm_ep.split_factor("1:4") == 0.25 and qm_ep.split_factor("1:1") is None
assert qm_ep.split_for("SITM", "2026-12-04", [SPLIT]) == SPLIT and qm_ep.split_for("SITM", "2026-12-07", [SPLIT]) is None and qm_ep.split_for("AVAV", "2026-12-04", [SPLIT]) is None
print("  ✓ сплитът е между сесията (04.12) и деня на гапа (07.12)")

print("── 2. СИНТЕТИЧНО (кадърът от 07.12): редовните бари с корекцията, after-hours — без ──")
ix = F5.index.tz_convert("America/New_York")
mixed = F5.copy()
reg = (ix.hour * 60 + ix.minute) < 16 * 60
mixed.loc[reg, ["Open", "High", "Low", "Close"]] = mixed.loc[reg, ["Open", "High", "Low", "Close"]] / 3
with contextlib.redirect_stdout(io.StringIO()):
    old_rows, _ = qm_ep.scan_after_hours({"SITM": mixed})
    rows, diag = qm_ep.scan_after_hours({"SITM": mixed}, splits=[SPLIT])
assert [r["ticker"] for r in old_rows] == ["SITM"] and old_rows[0]["gap_pct"] > 190                    # без календара — „+19x%“, както на 07.12
sa = diag["split_adjusted"]
assert rows == [] and len(sa) == 1 and sa[0]["ticker"] == "SITM" and sa[0]["raw_gap_pct"] > 190 and abs(sa[0]["gap_pct"]) < 3, sa
print(f"  ✓ без календара: +{old_rows[0]['gap_pct']:.1f}% (бъгът); с него: {sa[0]['raw_gap_pct']:+.1f}% → {sa[0]['gap_pct']:+.1f}% — не е гап, редът „Не са гапове — сплит …“")

print("── 3. РЕАЛНО: днешните бари (и двата вида без корекцията) + дневното затваряне с корекцията ──")
with contextlib.redirect_stdout(io.StringIO()):
    rows_now, diag_now = qm_ep.scan_after_hours({"SITM": F5}, splits=[SPLIT])
assert rows_now == [] and diag_now["split_adjusted"] == []                                               # отношението ~1 — нищо за коригиране, гап няма
ext = qm_ep.extract_ah(F5)
row = {"ticker": "SITM", **ext, "gap_pct": 0.0, "split": {"ratio": "3:1", "date": "2026-12-07", "ah_price_raw": ext["ah_price"], "factor": 3.0}}
en = qm_ep.enrich_gappers([row], {"SITM": DAILY})[0]
assert abs(en["prev_close"] - 141.44) < 0.05 and abs(en["ah_price"] - ext["ah_price"] / 3) < 1e-6 and abs(en["gap_pct"]) < 3, (en["prev_close"], en["ah_price"], en["gap_pct"])
print(f"  ✓ enrich: ${ext['ah_price']:.2f} → ${en['ah_price']:.2f} спрямо официалното ${en['prev_close']:.2f} — {en['gap_pct']:+.2f}%")

print("── 4. РЕАЛНО: дневникът — SITM 04.12 извън статистиката; R след отварянето ──")
log = copy.deepcopy(FX["log"])
qm_ep.mark_phantoms(log)
sitm = next(e for e in log["entries"] if (e["ticker"], e["session"]) == ("SITM", "2026-12-04"))
assert sitm["ah_gap_pct"] == 193.46 and "3:1" in sitm["split_artifact"]["why"]
frames = {t: frame(v) for t, v in FX["daily"].items()}
for e in log["entries"]:
    ro = qm_ep.r_after_open(frames.get(e["ticker"]), e["gap_session"])
    if ro:
        e["r_open"] = ro
gd = set(FX["gap_days"])
j = qm_ep.summarize_journal(log["entries"], gd)
assert (j["n"], j["held_pct"], j["excluded"]) == (29, 86.0, 60) and [x["ticker"] for x in j["split"]] == ["SITM"]      # брифът на 10.12: 30, 83% (със SITM)
r1, r5 = j["r_open"]["r1"], j["r_open"]["r5"]
assert (r1["n"], r1["avg"], r1["median"], r1["win_pct"], r1["stopped"]) == (29, 0.13, 0.16, 52, 10), r1
assert (r5["n"], r5["avg"], r5["median"], r5["win_pct"], r5["stopped"]) == (27, 0.02, -1.0, 33, 17), r5
avav = next(e for e in log["entries"] if e["ticker"] == "AVAV" and e["gap_session"] == "2026-12-09")["r_open"]
assert avav["entry"] > 0 and avav["stop"] < avav["entry"] and avav["r1"] is not None
print(f"  ✓ 29 гапа, 86% отварят ≥ 10%; ден 1 — средно {r1['avg']:+.2f}R, медиана {r1['median']:+.2f}R, стоп {r1['stopped']} от {r1['n']}; "
      f"5 сесии — средно {r5['avg']:+.2f}R, медиана {r5['median']:+.2f}R, стоп {r5['stopped']} от {r5['n']}")

print("── 5. resolve_entries допълва R и при разрешените отпреди ──")
log2 = copy.deepcopy(FX["log"])
import datetime as dt
n = qm_ep.resolve_entries(log2, dt.date(2026, 12, 10), daily_fetch=lambda ts: {t: frames[t] for t in ts if t in frames})
withr = [e for e in log2["entries"] if e.get("r_open")]
assert n == 0 and withr and all(dt.date.fromisoformat(e["gap_session"]) >= dt.date(2026, 10, 11) for e in withr)              # до 60 дни назад
print(f"  ✓ {len(withr)} записа с R (последните 60 дни), нищо ново за разрешаване")

print("── 6. Страницата: редът за сплита и редът с R (СИНТЕТИЧНО: рамката на брифа от 19.10) ──")
b = copy.deepcopy(B19)
b["qm_ep"] = {"ok": True, "session": "2026-12-04", "rows": [], "not_neglected": [], "diag": {"tickers_with_ah": 914, "split_adjusted": sa}, "log": {"entries": 91, "resolved": 91, "journal": j}, "notes": []}
with contextlib.redirect_stdout(io.StringIO()):
    page = flat(render.render_dashboard(b, publish=False))
assert "Не са гапове — сплит между сесията и отварянето" in page and "SITM сплит 3:1 на 07.12" in page
assert re.search(r"без записите, изкривени от сплит \( ?SITM 04\.12 ?\)", page)
assert "Резултатът след отварянето (вход на отварянето, стоп 1× ADR): ден 1 — средно +0.13R, медиана +0.16R, печеливши 52%, стоп 10 от 29 · 5 сесии — средно +0.02R, медиана -1.00R" in page
print("  ✓ «Резултатът след отварянето … ден 1 — средно +0.13R … 5 сесии — средно +0.02R, медиана -1.00R …»")
print("\n✅ test_ep_split_r: всичко мина")

"""
04.12.2026 (пакет 30.11–04.12, А10): етикет „пробив с гап от отчета“ в книгите на GLB по Уиш — сесията на пробива Е реакцията на отчета (отчет след затварянето на предишната сесия
или преди отварянето в самия ден). Реално: SAIC 03.12 — отчет в 06:00 ET, затвори +8.2% над линията $156.34 при 4.2× обем. Записите остават; статистиката — отделно (само те / без тях / всички).

РЕАЛНО: tests/fixtures/glb_earnings_gap_2026-12-04.json — 13 записа от книгите (data/backtest_tracker.json, origin/main 564995b, 04.12) и времената на отчетите им от Yahoo (свалени 04.12;
         за NWE и BKH — само бъдещият отчет, за COKE — бъдещият и 2022: „не се знае“, не „без етикет“);
         tests/fixtures/brief_2026-10-19.json — рамката на страницата.
СИНТЕТИЧНО (означено на реда): ранното затваряне на 27.11 с измислени часове на отчета, записите без часова зона / на самото отваряне, провалът на Yahoo, бъдещият запис, бюджетът.
Пускане: python test_glb_earnings_gap.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib, tempfile, io, contextlib
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import pandas as pd
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_glb_eg_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
config.BACKTEST_FILE = config.DATA_DIR / "backtest_tracker.json"
from src import event_label, backtest, render

FX = json.loads((ROOT / "tests" / "fixtures" / "glb_earnings_gap_2026-12-04.json").read_text(encoding="utf-8"))
REC = FX["records"]
T = {k: [pd.Timestamp(x) for x in v] for k, v in FX["times"].items()}
B19 = json.loads((ROOT / "tests" / "fixtures" / "brief_2026-10-19.json").read_text(encoding="utf-8"))
by_t = {r["ticker"]: r for r in REC.values()}

print("── 1. прозорецът: затварянето на сесията преди пробива … отварянето в деня на пробива (РЕАЛНИ записи и времена) ──")
WANT = {"PKG": ("2026-10-21", "amc", "2026-10-22"), "R": ("2026-10-22", "bmo", "2026-10-22"), "EBAY": ("2026-10-28", "amc", "2026-10-29"), "EHC": ("2026-10-28", "amc", "2026-10-29"),
        "MAR": ("2026-11-02", "bmo", "2026-11-02"), "GWW": ("2026-11-04", "bmo", "2026-11-04"), "MSI": ("2026-11-04", "amc", "2026-11-05"), "SAIC": ("2026-12-03", "bmo", "2026-12-03")}
got = {t: event_label.earnings_gap(r, T[t]) for t, r in by_t.items()}
assert {t: (g["date"], g["when"], g["signal_date"]) for t, g in got.items() if g} == WANT, got
assert all(got[t] is None for t in ("NWE", "AHR", "GILD", "COKE", "BKH"))
s = by_t["SAIC"]
assert (s["signal_date"], s["line"], s["signal_close"], s["breakout_volume_ratio"]) == ("2026-12-03", 156.34, 169.18, 4.19) and round((s["signal_close"] / s["line"] - 1) * 100, 1) == 8.2
# NWE: отчетът е вечерта на пробива (04.11 след затварянето) — „преди реакцията на отчета“ (записан на 05.11), не пробив с гап; двата етикета не се застъпват при нито един запис.
# На 04.12 Yahoo вече няма миналите отчети на NWE, BKH и COKE → report_known е False: „не се знае“, а не „нямаше отчет“
assert by_t["NWE"]["pre_reaction"] == {"date": "2026-11-04", "when": "amc"} and FX["times"]["NWE"] == ["2027-02-17T16:00:00-05:00"]
assert not any((r.get("pre_reaction") or event_label.pre_reaction(r, T[t])) and got[t] for t, r in by_t.items())
assert {t for t, r in by_t.items() if not event_label.report_known(r, T[t])} == {"NWE", "BKH", "COKE"}
assert event_label.report_known(by_t["AHR"], T["AHR"]) and not event_label.report_known(by_t["AHR"], T["AHR"], days=3)     # AHR: отчет 05.11, пробив 09.11 — на 4 дни
# СИНТЕТИЧНО: 27.11 е съкратена сесия (13:00) — отчет в 14:00 е след затварянето ѝ; в 12:30 — по време на сесията
syn = {"ticker": "X", "signal_date": "2026-11-30", "entry_date": "2026-12-01"}
assert event_label.earnings_gap(syn, [pd.Timestamp("2026-11-27T14:00:00-05:00")]) == {"date": "2026-11-27", "when": "amc", "signal_date": "2026-11-30"}
assert event_label.earnings_gap(syn, [pd.Timestamp("2026-11-27T12:30:00-05:00")]) is None
assert event_label.earnings_gap(syn, [pd.Timestamp("2026-11-30T09:30:00-05:00")]) is None                      # СИНТЕТИЧНО: на самото отваряне — вече в сесията
assert event_label.earnings_gap(syn, [pd.Timestamp("2026-11-29 18:00")]) is None                                # СИНТЕТИЧНО: без часова зона — не се преценява
assert event_label.earnings_gap({"ticker": "X", "entry_date": "2026-12-04"}, T["SAIC"])["signal_date"] == "2026-12-03"     # без signal_date — сесията преди входа
assert event_label.earnings_gap({}, T["SAIC"]) is None and event_label.earnings_gap(s, []) is None
print(f"  ✓ 8 от 13 реални записа: {', '.join(f'{t} {v[2][8:10]}.{v[2][5:7]} ({v[1]})' for t, v in WANT.items())}; NWE (преди реакцията), AHR и GILD — без етикет;"
      " NWE, BKH, COKE — Yahoo без минали отчети (не се знае); 27.11 — затварянето в 13:00")

print("── 2. проверката: веднъж; провалът остава за утре; бюджетът спира ──")
trk = copy.deepcopy(REC)
trk["BAD"] = {"ticker": "ERR", "category": "glb_wish_high", "signal_date": "2026-12-03", "entry_date": "2026-12-04"}       # СИНТЕТИЧНО: Yahoo пада
trk["FUT"] = {"ticker": "SAIC", "category": "glb_wish_high", "signal_date": "2026-12-07", "entry_date": "2026-12-08"}      # СИНТЕТИЧНО: бъдещ сигнал
trk["QM"] = {"ticker": "SAIC", "category": "qm_breakout", "signal_date": "2026-12-03", "entry_date": "2026-12-04"}         # СИНТЕТИЧНО: друга книга — не се пипа
calls = []


def fetch(sym):
    calls.append(sym)
    if sym == "ERR":
        raise TimeoutError("Yahoo")
    return T[sym]


glb = lambda r: r.get("category") in ("glb_wish", "glb_wish_high")
with contextlib.redirect_stdout(io.StringIO()):
    st = event_label.label_earnings_gap(trk, "2026-12-04", glb, fetch=fetch)
assert st["ok"] and st["checked"] == 13 and st["failed"] == 1 and len(st["labelled"]) == 8 and "SAIC 2026-12-03" in st["labelled"]
assert st["unknown"] == ["BKH 2026-11-12", "COKE 2026-11-27", "NWE 2026-11-04"] and trk["COKE_2026-11-30_gwh"]["earnings_gap_unknown"] is True
assert trk["SAIC_2026-12-04_gwh"]["earnings_gap"] == {"date": "2026-12-03", "when": "bmo", "signal_date": "2026-12-03"} and trk["SAIC_2026-12-04_gwh"]["earnings_gap_checked"] == "2026-12-04"
assert "earnings_gap" not in trk["AHR_2026-11-10_gwh"] and "earnings_gap_unknown" not in trk["AHR_2026-11-10_gwh"] and trk["AHR_2026-11-10_gwh"]["earnings_gap_checked"] == "2026-12-04"
assert all("earnings_gap_checked" not in trk[k] for k in ("BAD", "FUT", "QM"))
assert sorted(calls) == sorted(set(calls)) and "ERR" in calls                                                   # едно теглене на тикър
calls.clear()
with contextlib.redirect_stdout(io.StringIO()):
    event_label.label_earnings_gap(trk, "2026-12-04", glb, fetch=fetch)
assert calls == ["ERR"]                                                                                          # проверените не се теглят наново
with contextlib.redirect_stdout(io.StringIO()):
    st2 = event_label.label_earnings_gap(copy.deepcopy(REC), "2026-12-04", glb, fetch=fetch, budget_sec=-1)
    st3 = event_label.label_earnings_gap({"A": trk["BAD"]}, "2026-12-04", glb, fetch=fetch)
assert st2["left"] == 13 and st2["checked"] == 0 and st3["ok"] is False and st3["reason"] == "Yahoo не върна датите на отчетите"
print("  ✓ всеки запис — веднъж; бъдещ сигнал, друга книга и провал на Yahoo — не се отбелязват; едно теглене на тикър")

print("── 3. книгите: отделно в статистиката; страницата ──")
backtest._save_tracker(copy.deepcopy(REC))
with contextlib.redirect_stdout(io.StringIO()):
    st = backtest.apply_earnings_gap_labels("2026-12-04", fetch=lambda x: T[x])
    H = backtest.get_glb_wish_summary(backtest.CATEGORY_GLB_WISH_HIGH)
    A = backtest.get_glb_wish_summary(backtest.CATEGORY_GLB_WISH)
assert st["ok"] and len(st["labelled"]) == 8
eg = H["earnings_gap"]
assert eg["n"] == 6 and [x["ticker"] for x in eg["tickers"]] == ["EBAY", "EHC", "MAR", "GWW", "MSI", "SAIC"]
res = [r for r in REC.values() if r["category"] == "glb_wish_high" and r.get("status") in ("open",) + backtest.trade_sim.GW_TERMINAL and r.get("return_pct") is not None]
only = [r["return_pct_exec"] for r in res if r["ticker"] in WANT and r.get("return_pct_exec") is not None]
rest = [r["return_pct_exec"] for r in res if r["ticker"] not in WANT and r.get("return_pct_exec") is not None]
assert (eg["n_only"], eg["avg_only"]) == (len(only), round(sum(only) / len(only), 2)) and (eg["n_rest"], eg["avg_rest"]) == (len(rest), round(sum(rest) / len(rest), 2))
assert eg["n_only"] == 5                                                                                          # SAIC още чака първата цена — в списъка, без резултат
assert eg["unknown"] == [{"ticker": "COKE", "signal_date": "2026-11-27"}]                                         # само записите с резултат (NWE — сделка, BKH — невалиден сигнал)
assert [x["ticker"] for x in A["earnings_gap"]["tickers"]] == ["PKG", "R"]
assert next(x for x in H["live"] if x["ticker"] == "SAIC")["earnings_gap"]["when"] == "bmo"
assert backtest.earnings_gap_block([{"ticker": "Z", "return_pct_exec": 1.0}], "return_pct_exec") is None
b = copy.deepcopy(B19); b.setdefault("backtest", {})["glb_wish_high"] = H
with contextlib.redirect_stdout(io.StringIO()):
    page = render.render_dashboard(b, publish=False)
line = page[page.index("Пробив с гап от отчета (6)"):]
line = line[:line.index("</div>")]
assert line.startswith("Пробив с гап от отчета (6) — отделно в статистиката: <b>EBAY</b> 29.10 (1.7×), <b>EHC</b> 29.10 (2.3×), <b>MAR</b> 02.11 (1.8×), <b>GWW</b> 04.11 (2.4×), "
                       "<b>MSI</b> 05.11 (3.7×), <b>SAIC</b> 03.12 (4.2×).")
assert f'Средна доходност (exec): само те {eg["avg_only"]:+.2f}% (5) · без тях {eg["avg_rest"]:+.2f}% ({eg["n_rest"]}) · всички {eg["avg_all"]:+.2f}% ({eg["n_all"]}).' in line
assert "Не се знае за <b>COKE</b> 27.11 — Yahoo няма отчет до 100 дни преди пробива (броят се в „без тях“)." in line
assert "пробив с гап от отчета (03.12, преди отварянето)" in page and "пробив с гап от отчета (04.11, след затварянето)" in page    # SAIC; MSI (отчет 04.11 вечерта, пробив 05.11)
main_src = (ROOT / "src" / "main.py").read_text(encoding="utf-8")
assert main_src.index('"earnings_gap_labels"') < main_src.index("backtest_summary = backtest.get_backtest_summary()")
print(f"  ✓ GLB по Уиш: 6 записа (5 с резултат), средно само те {eg['avg_only']:+.2f}% · без тях {eg['avg_rest']:+.2f}% ({eg['n_rest']}); архивът — PKG, R; ред над таблицата и етикет на записа")
print(f"    ред (РЕАЛНИ записи към 04.12): «{' '.join(line.split())}»")
print("\n✅ test_glb_earnings_gap: всичко мина")

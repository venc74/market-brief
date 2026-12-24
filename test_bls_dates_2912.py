"""
24.12.2026 (dates-2912, т. 2): графикът на BLS в config.py (BLS_RELEASE_DATES) — само дати, преписани от официалния график; извън списъка → „не е сверена“, не грешка;
под BLS_RELEASE_DATES_WARN_DAYS дни до края на най-краткия списък — предупреждение в одита.

РЕАЛНО: списъкът — преписан на 24.12.2026 от bls.gov/schedule/news_release/ (empsit.htm, cpi.htm, ppi.htm, jolts.htm; BLS отказва на скрипт — 403, затова не е файл).
        Датите на събитията в календарите на брифовете (data/2026-12-*.json, проверени на 24.12): JOLTS 01.12, NFP / безработица / AHE 04.12, CPI 10.12, PPI 15.12 —
        всичките съвпадат с графика (9 от 9).
СИНТЕТИЧНО — само там, където е казано. Без мрежа, без data/. Пускане: python test_bls_dates_2912.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, copy, pathlib, datetime as dt

ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import config  # noqa: E402
from src import release_dates as rd  # noqa: E402

print("── списъкът: само преписани дати, подредени, без празни ──")
assert set(config.BLS_RELEASE_DATES) == {"empsit", "cpi", "ppi", "jolts"}
for k, v in config.BLS_RELEASE_DATES.items():
    assert v == sorted(v) and len(v) == len(set(v)) and all(dt.date.fromisoformat(x).weekday() < 5 for x in v), k
assert "2027-01-08" in config.BLS_RELEASE_DATES["empsit"] and "2027-01-01" not in config.BLS_RELEASE_DATES["empsit"]    # 01.01 — празник: NFP за декември на 08.01
assert config.BLS_RELEASE_DATES["jolts"][1] == "2027-01-05" and config.BLS_RELEASE_DATES_SOURCE.endswith("преписано на 24.12.2026")
print("  ✓")

print("── сверката (РЕАЛНИ дати от календарите на брифовете) ──")
for ev, d in (("JOLTS Job Openings", "2026-12-01"), ("Nonfarm Payrolls", "2026-12-04"), ("Unemployment Rate", "2026-12-04"), ("Average Hourly Earnings", "2026-12-04"),
              ("Average Hourly Earnings (YoY)", "2026-12-04"), ("CPI", "2026-12-10"), ("Core CPI", "2026-12-10"), ("PPI", "2026-12-15"), ("Core PPI", "2026-12-15")):
    o = rd.official(ev, d)
    assert o["status"] == "same" and o["basis"].startswith("графикът на BLS"), (ev, d, o)
print("  9 от 9 — същата дата ✓")

print("── разминаване и липсваща дата ──")
o = rd.official("Nonfarm Payrolls", "2027-01-07")                                   # СИНТЕТИЧНО: календарът — четвъртък 07.01
assert o["status"] == "moved" and o["date"] == "2027-01-08" and o["note"] == "по графика на BLS (Employment Situation, config.py): петък 08.01", o
o = rd.official("CPI", "2028-01-12")                                                # СИНТЕТИЧНО: след края на списъка
assert o["status"] == "unchecked" and o["reason"] == "няма дата в графика на BLS (CPI, config.py) до ±3 дни — списъкът стига до 10.12.2027", o
saved = copy.deepcopy(config.BLS_RELEASE_DATES)
config.BLS_RELEASE_DATES = {**saved, "ppi": []}
o = rd.official("PPI", "2026-12-15")
assert o["status"] == "unchecked" and o["reason"] == "графикът на BLS (PPI, config.py) е празен", o
w = {"days": [{"date": "2026-12-15", "econ": [{"event": "PPI", "time_ny": "08:30", "consensus": "0.3%"}]}]}
rd.apply_week(w, dt.date(2026, 12, 15), {})
assert w["days"][0]["econ"] and w["official_unchecked"] == {"PPI": "графикът на BLS (PPI, config.py) е празен"} and not w["official_moves"]   # остава в календара
config.BLS_RELEASE_DATES = saved
print("  07.01 → 08.01; 2028 — „не е сверена“; празен списък — не е сверена, редът остава ✓")

print("── предупреждението в одита ──")
assert rd.bls_warning("2026-12-24") is None
wn = rd.bls_warning("2027-11-05")
assert wn == ("⚠ Графикът на BLS в config.py стига до 01.12.2027 (JOLTS) — остават 26 дни; допиши следващите дати от официалния график "
              f"({config.BLS_RELEASE_DATES_SOURCE})"), wn
assert rd.bls_warning("2027-12-20").startswith("⚠ Графикът на BLS в config.py стига до 01.12.2027 (JOLTS) — изтекъл;")
assert rd.bls_warning("2027-11-01") is None                                        # 30 дни — още не
w = {"days": [], "official": {}, "official_moves": [], "official_unchecked": {}}
assert rd.audit_lines(w, "2027-11-05")[-1] == wn
config.BLS_RELEASE_DATES = {}
assert rd.bls_warning("2026-12-24") == "⚠ Графикът на BLS в config.py е празен — датите на NFP, CPI, PPI и JOLTS не са сверени"
config.BLS_RELEASE_DATES = saved
print("  ✓")
print("OK: test_bls_dates_2912")

"""
17.12.2026 (пакет 17.12, В6; решение от 11.12): ТРЕТИ опит за фундаментите — по-късно в пускането, за тикърите без данни и след втория опит.
При прекъсване на Yahoo .info (24.11, 02.12, 03.12, 11.12) вторият опит след 20 с връщаше 0; третият е минути по-късно (main — след новините и макрото).
РЕАЛНО: tests/fixtures/fund_cache_2026-11-27.json — .info полетата на USFD и RGA (минават CANSLIM), tests/fixtures/yahoo_info_DOCN_CORT_CRL_2026-10-07.json (CRL — не минава).
СИНТЕТИЧНО (означено): подмененият yf.Ticker — първите два опита празни (прекъсването), третият — реалният .info; часовникът и паузите.
Пускане: python test_fundamentals_third.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, io, contextlib, pathlib, tempfile, datetime as dt, re, html as _h
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_fund3_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
config.FUNDAMENTALS_CACHE = 0
from src import screener, render, data_warnings as dw
C = json.loads((ROOT / "tests" / "fixtures" / "fund_cache_2026-11-27.json").read_text(encoding="utf-8"))["tickers"]
I2 = json.loads((ROOT / "tests" / "fixtures" / "yahoo_info_DOCN_CORT_CRL_2026-10-07.json").read_text(encoding="utf-8"))["info"]
INFO = {"USFD": C["USFD"]["info"], "RGA": C["RGA"]["info"], "CRL": I2["CRL"]}
CALLS, SLEEPS = [], []
OUTAGE = {"n": 2}                                                            # СИНТЕТИЧНО: първите два опита — празни (прекъсването)


class _T:
    def __init__(self, sym): self.sym = sym

    @property
    def info(self):
        CALLS.append(self.sym)
        return {} if CALLS.count(self.sym) <= OUTAGE["n"] else copy.deepcopy(INFO.get(self.sym) or {})


screener.yf = type("Y", (), {"Ticker": _T, "download": None})
screener.time.sleep = lambda s: SLEEPS.append(s)
screener._yf_fresh_crumb = lambda: None
D = dt.date(2026, 12, 11)
rows = [{"ticker": t, "price": INFO[t].get("currentPrice"), "rs_rating": 90 - i} for i, t in enumerate(("USFD", "RGA", "CRL"))]

print("── 1. първият и вторият опит — празни: прекъсване ──")
with contextlib.redirect_stdout(io.StringIO()):
    p = screener.fundamental_screen(rows, today=D, live=set())
st = copy.deepcopy(screener.LAST_STATUS)
assert p == [] and st["fundamentals_unavailable"] == ["CRL", "RGA", "USFD"] and st["fundamentals_cache"]["recovered"] == 0 and st["fundamentals_cache"]["retried"] == 3 and len(CALLS) == 6
assert dw.fundamentals_outage_text(st)
print("  ✓ 0 от 3 — „прекъсване на източника“")

print("── 2. третият опит: USFD и RGA минават, CRL — не; статистиката на деня се пази ──")
screener.LAST_STATUS["fundamentals_done_ts"] = screener.time.time() - 30                     # втория опит — преди 30 с → изчаква още 60
with contextlib.redirect_stdout(io.StringIO()) as log:
    r = screener.third_attempt(D, sleep=lambda s: SLEEPS.append(round(s)))
assert 60 in SLEEPS, SLEEPS
assert r["tried"] == 3 and r["recovered"] == 3 and sorted(x["ticker"] for x in r["passed"]) == ["RGA", "USFD"], r
S = screener.LAST_STATUS
th = S["fundamentals_cache"]["third"]
assert th["tried"] == 3 and th["recovered"] == 3 and sorted(th["passed"]) == ["RGA", "USFD"] and S["fundamentals_unavailable"] == [], (th, S["fundamentals_unavailable"])
assert S["fundamentals_cache"]["requests"] == 3 and S["fundamentals_cache"]["retried"] == 3                  # дневните числа — от първия цикъл, не от третия
assert screener.LAST_FUNDAMENTALS["USFD"]["result"] == "passed" and screener.LAST_FUNDAMENTALS["USFD"]["third_try"]
assert screener.LAST_FUNDAMENTALS["CRL"]["result"] == "criteria" and "(третият опит в " in screener.LAST_FUNDAMENTALS["CRL"]["text"]
assert dw.fundamentals_outage_text(S) is None
assert r["passed"][0]["company"] and r["passed"][0]["eps_growth_yoy"] is not None
line2 = render.fundamentals_all_checked(S)
assert "трети опит (" in line2 and "3 → върнати 3, в картите днес: " in line2 and "прекъсване" not in line2, line2
print("  ✓", line2)
print("  ✓", log.getvalue().strip().splitlines()[-1])

print("── 3. третият опит пак празен → редът и банерът го казват ──")
OUTAGE["n"] = 99
with contextlib.redirect_stdout(io.StringIO()):
    screener.fundamental_screen(rows, today=D, live=set())
    r = screener.third_attempt(D, sleep=lambda s: None)
S = copy.deepcopy(screener.LAST_STATUS)
assert r["recovered"] == 0 and S["fundamentals_unavailable"] == ["CRL", "RGA", "USFD"] and S["fundamentals_cache"]["third"]["recovered"] == 0
line = render.fundamentals_all_checked(S)
assert "трети опит (" in line and "3 → върнати 0" in line and "прекъсване на източника" in line, line
W = [w["message"] for w in dw._partial_warnings(None, S, None, None, None, None, False) if w.get("source") == "screener"]
assert any("третият опит (" in m and "върна 0 от 3" in m for m in W), W
print("  ✓", line)
assert screener.third_attempt(D, sleep=lambda s: None)["tried"] == 3
config.FUNDAMENTALS_THIRD_TRY = 0
assert screener.third_attempt(D)["tried"] == 0
print("ВСИЧКО МИНА")

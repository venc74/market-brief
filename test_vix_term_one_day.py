"""
23.12.2026 (пакет 23.12-б, т. 7): VIX term structure — стойностите от ЕДИН ден. След преизчисляването в 15:05 на 23.12 етикетът беше
„VIX9D 15.0 / VIX 17.0 / VIX3M 20.1 → ratio 0.745“ с дата 21.12: VIX — от 21.12 (Yahoo без бар за 22.12), VIX9D и VIX3M — от 22.12 (попълнени от day_fill).
Сега ratio-то — от последния общ ден на VIX9D и VIX3M (по дата — ^VIX е в часовата зона на Чикаго); VIX — същия ден или „VIX не е проверен за ДД.ММ“;
as_of — денят на ratio-то.

РЕАЛНО: tests/fixtures/vix_term_2026-12-23.json — Close на трите от Yahoo (10 дни, свалено на 23.12 ~15:55 Берлин) и етикетът от живия бриф.
СИНТЕТИЧНО (означено): редовете за 22.12 на VIX9D / VIX3M (стойностите от живото преизчисляване — 15.0 / 20.1, закръглени в етикета), NaN ред,
подмененият yf и „днес“ (_is_stale, cut_today).
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib
ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import pandas as pd  # noqa: E402
from src import thermometer as th  # noqa: E402

FX = json.loads((ROOT / "tests" / "fixtures" / "vix_term_2026-12-23.json").read_text(encoding="utf-8"))
assert FX["live_2312_as_of"] == "2026-12-21" and "VIX 17.0" in FX["live_2312_label"]          # преди: дата 21.12, а ratio-то — от 22.12


def frames(add=None, drop_today=True):
    out = {}
    for sym, rows in FX["close"].items():
        rows = [(d, v) for d, v in rows if not (drop_today and d == "2026-12-23")] + [(d, v) for s, d, v in (add or []) if s == sym]
        rows.sort()
        out[sym] = pd.DataFrame({"Close": [float("nan") if v is None else v for _, v in rows]},
                                index=pd.DatetimeIndex([pd.Timestamp(d) for d, _ in rows]).tz_localize(FX["tz"][sym]))
    return out


class _T:
    F: dict = {}
    def __init__(self, sym): self.sym = sym
    def history(self, **k): return _T.F[self.sym]


yf0, stale0, cut0 = th.yf.Ticker, th._is_stale, th._sessions.cut_today
th.yf.Ticker, th._is_stale, th._sessions.cut_today = _T, (lambda d: False), (lambda df, *a, **k: df)       # СИНТЕТИЧНО: днес = 23.12 сутринта
try:
    # 1. Както в 15:05 на 23.12 (СИНТЕТИЧНО: 22.12 за VIX9D / VIX3M): ratio-то и датата — 22.12; VIX — „не е проверен“, не числото от 21.12
    _T.F = frames([("^VIX9D", "2026-12-22", 15.0), ("^VIX3M", "2026-12-22", 20.1)])
    r = th.vix_term_structure()
    assert r["as_of"] == "2026-12-22" and r["value"] == round(15.0 / 20.1, 3), r
    assert r["label"].startswith("VIX9D 15.0 / VIX не е проверен за 22.12 / VIX3M 20.1 → ratio") and "17.0" not in r["label"], r
    # 2. Реално (до 21.12 и за трите): един ден, VIX — числото; ^VIX в часовата зона на Чикаго се намира по дата
    _T.F = frames()
    r = th.vix_term_structure()
    assert r["as_of"] == "2026-12-21" and r["label"].startswith("VIX9D 14.8 / VIX 17.0 / VIX3M 19.9") and r["value"] == round(14.83 / 19.89, 3), r
    # 3. СИНТЕТИЧНО: VIX9D с 22.12, VIX3M — без → общият ден е 21.12 (не 9D от 22.12 срещу 3M от 21.12)
    _T.F = frames([("^VIX9D", "2026-12-22", 15.0)])
    r = th.vix_term_structure()
    assert r["as_of"] == "2026-12-21" and r["value"] == round(14.83 / 19.89, 3), r
    # 4. СИНТЕТИЧНО: ред без Close за 22.12 — не е ден (урокът от 23.12)
    _T.F = frames([("^VIX9D", "2026-12-22", None), ("^VIX3M", "2026-12-22", 20.1), ("^VIX", "2026-12-22", 17.5)])
    r = th.vix_term_structure()
    assert r["as_of"] == "2026-12-21", r
    # 5. Без общ ден → скрит, както при провал досега
    _T.F = {**frames(), "^VIX3M": frames()["^VIX3M"].iloc[:0]}
    assert th.vix_term_structure().get("hide") is True
finally:
    th.yf.Ticker, th._is_stale, th._sessions.cut_today = yf0, stale0, cut0
print("test_vix_term_one_day: OK — трите от един ден; без VIX за деня — „VIX не е проверен за 22.12“; датата — денят на ratio-то")

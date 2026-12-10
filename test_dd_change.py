"""
10.12.2026 (пакет 10.12, В2): distribution days — (а) редът с условията казва „червени ✗“, а броенето — „сега 1“ червен: DD НЕ са сред броените уреди, те са отделно условие
на правилото — вече е казано и при условието, и при „до Cash“; (б) защо DD остана 9 след −1.5% на 04.12: денят Е distribution day (обем 54.1 млн. > 36.8 млн.), но същия ден
29.10 (също такъв) излезе от 25-те сесии → +1 −1; 07.12 (−0.95%) — обемът под предходния, не е DD, а 30.10 излезе → 8. Плочката казва това (entry_timing.dd_change_text).

РЕАЛНО: tests/fixtures/dd_change_2026-12-10.json — SPY / QQQ (Yahoo, до 09.12) и термометърът + distribution days от брифа на 07.12; brief_2026-10-19.json — рамката (СИНТЕТИЧНО).
Пускане: python test_dd_change.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib, tempfile, io, contextlib, re, html as _h
import pandas as pd
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_dd_change_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import entry_timing, regime_claims, render

FX = json.loads((ROOT / "tests" / "fixtures" / "dd_change_2026-12-10.json").read_text(encoding="utf-8"))
def bars(sym, upto):
    d = {pd.Timestamp(k): v for k, v in FX["bars"][sym].items() if k <= upto}
    df = pd.DataFrame.from_dict(d, orient="index", columns=["Close", "Volume"]).sort_index()
    return df["Close"], df["Volume"]

print("── 1. РЕАЛНО: 04.12 — +1 и −1, броят остава 9 ──")
w = {s: entry_timing.dd_window(*bars(s, "2026-12-04"), config.DISTRIBUTION_DAYS_LOOKBACK) for s in ("SPY", "QQQ")}
assert w["SPY"]["count"] == 9 and w["SPY"]["last"]["dd"] and w["SPY"]["dropped"] == "2026-10-29" and w["SPY"]["last"]["pct"] == -1.5, w["SPY"]
assert w["QQQ"]["count"] == 9 and w["QQQ"]["dropped"] == "2026-10-29"
t = entry_timing.dd_change_text(w)
assert t.startswith("SPY 04.12: +1 (-1.50% при по-висок обем) и −1 (29.10 излезе от 25-те сесии) — броят не се мени") and "QQQ 04.12: +1 (-2.64%" in t, t
print("  ✓ «" + t + "»")

print("── 2. РЕАЛНО: 07.12 — спад без по-висок обем, 30.10 излиза → 8 ──")
w = {s: entry_timing.dd_window(*bars(s, "2026-12-07"), config.DISTRIBUTION_DAYS_LOOKBACK) for s in ("SPY", "QQQ")}
assert w["SPY"]["count"] == 8 and not w["SPY"]["last"]["dd"] and w["SPY"]["dropped"] == "2026-10-30"
t = entry_timing.dd_change_text(w)
assert t.startswith("SPY 07.12: -0.95%, но обемът е под предходния — не е distribution day и −1 (30.10 излезе от 25-те сесии)"), t
w8 = {s: entry_timing.dd_window(*bars(s, "2026-12-08"), config.DISTRIBUTION_DAYS_LOOKBACK) for s in ("SPY", "QQQ")}
assert entry_timing.dd_change_text(w8) == ""                                              # 08.12: нагоре, нищо не излиза — без ред
print("  ✓ «" + t[:110] + "…»; 08.12 — без ред")

print("── 3. РЕАЛНО: 07.12 — „до Cash“ казва, че DD не са сред броените ──")
th, dd = FX["thermometer_2026-12-07"], FX["distribution_days_2026-12-07"]
m = regime_claims.margin(th, dd)
cash = next(p for p in m["parts"] if p.startswith("до Cash"))
assert cash == "до Cash: още 2 червени броени уреда (сега 1: SPY тренд; distribution days не са сред тях — те са отделното условие)", cash
print("  ✓ «" + cash + "»")

print("── 4. Страницата (СИНТЕТИЧНО: рамката от 19.10 с реалния термометър и DD от 07.12 + промяната от 04.12) ──")
b = copy.deepcopy(json.loads((ROOT / "tests" / "fixtures" / "brief_2026-10-19.json").read_text(encoding="utf-8")))
b["thermometer"] = copy.deepcopy(th)
b["distribution_days"] = {**copy.deepcopy(dd), "change_text": entry_timing.dd_change_text({s: entry_timing.dd_window(*bars(s, "2026-12-04"), 25) for s in ("SPY", "QQQ")})}
with contextlib.redirect_stdout(io.StringIO()):
    page = re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", render.render_dashboard(b, publish=False))))
assert "distribution days червени (SPY 9, QQQ 9; праг 9) ✗ (отделно условие — не е сред броените уреди)" in page
assert "SPY 04.12: +1 (-1.50% при по-висок обем) и −1 (29.10 излезе от 25-те сесии) — броят не се мени" in page
print("  ✓ условието и плочката")
print("\n✅ test_dd_change: всичко мина")

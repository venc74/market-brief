"""
17.12.2026 (пакет 17.12, А5): дневен бар, сглобен от 5-мин., когато Yahoo не е обновил дневния (16.12 — бар за 15.12 нямаше и след изчакването).
РЕАЛНО: tests/fixtures/yahoo_5m_spy_qqq_2026-12-14_16.json (5-мин. бари SPY / QQQ, 14–16.12), tests/fixtures/spy_qqq_2026-12-16.json (дневните бари до 16.12 — истинският бар за 15.12).
СИНТЕТИЧНО (означено): т. 5 — бележката на здравната проверка от ръчен diag; т. 6 — непълен ден (махнати бари).
Пускане: python test_bar_assembly.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import pandas as pd
import config
from src import bar_assembly as ba, entry_timing as et, thermometer as th, bar_freshness as bf, sector_layer as sl, macro_template as mt

M5 = json.loads((ROOT / "tests" / "fixtures" / "yahoo_5m_spy_qqq_2026-12-14_16.json").read_text(encoding="utf-8"))
D = json.loads((ROOT / "tests" / "fixtures" / "spy_qqq_2026-12-16.json").read_text(encoding="utf-8"))
m5 = lambda s: pd.DataFrame({c: M5[s][c] for c in ("Open", "High", "Low", "Close", "Volume")}, index=pd.DatetimeIndex(M5[s]["t"]).tz_localize("America/New_York"))
daily = lambda s: pd.DataFrame({"Close": D[s]["close"], "Volume": D[s]["volume"]}, index=pd.to_datetime(D[s]["dates"]))

print("── 1. РЕАЛНО: сглобеният 15.12 срещу истинския дневен бар ──")
a = ba.assemble(m5("SPY"), "2026-12-15")
real = daily("SPY").loc["2026-12-15"]
assert a["n_bars"] == a["expected_bars"] == 78 and abs(a["Close"] - real["Close"]) < 0.2, (a, real["Close"])
assert 0.6 < a["Volume"] / real["Volume"] < 0.95                                      # 5-мин. обемът е ~83% от дневния — не е сравним сам
print(f"  ✓ SPY close {a['Close']:.2f} (истинският {real['Close']:.2f}); обем 5-мин. = {a['Volume'] / real['Volume']:.0%} от дневния")

print("── 2. РЕАЛНО: prepare + patch — дневните до 14.12 + сглобеният 15.12 (обемът — по основата на 5-мин.) ──")
calls = []
def fetch(s, x, y):
    calls.append((s, x, y)); return m5(s)
assert ba.prepare(["2026-12-15"], ["SPY", "QQQ"], fetch=fetch) == {"SPY": ["2026-12-15"], "QQQ": ["2026-12-15"]}
assert calls[0] == ("SPY", "2026-12-14", "2026-12-16")
h14 = daily("SPY").loc[:"2026-12-14"]
p = ba.patch(h14, "SPY")
assert p.attrs["assembled"] == ["2026-12-15"] and p.index[-1] == pd.Timestamp("2026-12-15") and len(p) == len(h14) + 1
v14_5m = ba.assemble(m5("SPY"), "2026-12-14")["Volume"]
assert abs(p["Volume"].iloc[-1] - a["Volume"] * h14["Volume"].iloc[-1] / v14_5m) < 1
assert ba.patch(daily("SPY"), "SPY").attrs.get("assembled") is None                  # истинският бар вече е там → нищо не се лепи
print("  ✓ 15.12 добавен; обемът × (дневен / 5-мин. на 14.12)")

print("── 3. РЕАЛНО: distribution days с бара от 5-мин. — същият резултат като истинския бар ──")
w_asm = et.dd_window(p["Close"], p["Volume"], config.DISTRIBUTION_DAYS_LOOKBACK)
w_real = et.dd_window(daily("SPY").loc[:"2026-12-15", "Close"], daily("SPY").loc[:"2026-12-15", "Volume"], config.DISTRIBUTION_DAYS_LOOKBACK)
assert w_asm["last"]["dd"] is True and w_real["last"]["dd"] is True and w_asm["count"] == w_real["count"], (w_asm["last"], w_real["last"])
print(f"  ✓ 15.12: distribution day и по сглобения, и по истинския; брой {w_asm['count']} = {w_real['count']}")

print("── 4. макрото и картата в термометъра ──")
c14 = pd.DataFrame({s: daily(s).loc[:"2026-12-14", "Close"] for s in ("SPY", "QQQ")})
md = sl.market_day({"sectors": [], "as_of": "2026-12-14"}, download=lambda syms: c14)
assert md["as_of"] == "2026-12-15" and md["assembled"] == {"SPY": ["2026-12-15"], "QQQ": ["2026-12-15"]} and md["sectors_as_of"] == "2026-12-14"
assert md["indexes"]["SPY"]["chg_1d_pct"] == round((a["Close"] / h14["Close"].iloc[-1] - 1) * 100, 2)
ln = ["".join(x[0] for x in l) for l in mt.lines(md, None, None, "2026-12-16")]
assert ln[0] == "Вчера (15.12) · QQQ и SPY — дневният бар е сглобен от 5-мин.; секторите — към 14.12", ln[0]
n = th.as_of_notes([{"name": "SPY тренд", "as_of": "2026-12-15", "assembled": ["2026-12-15"]}], "2026-12-16")[0]["as_of_note"]
assert n == {"text": "към 15.12 — дневният бар е сглобен от 5-мин.", "stale": False, "assembled": True}
print(f"  ✓ «{ln[0]}»; SPY тренд — «{n['text']}»")

print("── 5. СИНТЕТИЧНО (diag): банерът ──")
msg = bf.message({"ok": False, "data_from": "2026-12-14", "expected": "2026-12-15", "assembled": {"SPY": ["2026-12-15"], "QQQ": ["2026-12-15"]}})
assert "за QQQ и SPY дневният бар за 15.12 е сглобен от 5-мин. (режимът, distribution days, макрото); скрийнърът, картите, книгите" in msg, msg
print("  ✓", msg[:120], "…")

print("── 6. СИНТЕТИЧНО (махнати бари): непълен ден не се сглобява ──")
x = m5("SPY"); x = x[~((x.index.strftime("%Y-%m-%d") == "2026-12-15") & (x.index.hour >= 14))]
assert ba.assemble(x, "2026-12-15") is None
ba.PATCHES.clear()
print("ВСИЧКО МИНА")

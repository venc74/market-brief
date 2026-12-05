"""
04.12.2026 (пакет 30.11–04.12, Б7): хистерезис и за „поне 30% над 52-седмичното дъно“ и за дълбочината на базата — по модела на RS линията (09.10): тикър от предишния технически списък
(held) остава до 27% над дъното / до 37% база; нов влиза само от 30% / 35%. AFG влизаше и излизаше около 30% (24.11: 29.6% — вън, 25.11: 30.6% — вътре, 30.11: 29.1% — вън на брифа
от 01.12); CROX отпадна на брифа от 02.12 при база 35.1% срещу 35% — в позиция в buy-stop книгата от 27.11.
Измерването (918 тикъра × 122 сесии, РЕАЛНИ дневни данни от Yahoo, 12.06–04.12.2026) е в коментара на config.TT_BASE_HYSTERESIS — тук не се пуска (данните не са fixture).

РЕАЛНО: tests/fixtures/hysteresis_base_low_2026-12-04.json — дневните бари на AFG, CROX, SN и SPY (последните 300 сесии до 04.12, Yahoo, auto_adjust=False — както скрийнърът);
         tests/fixtures/brief_2026-10-19.json — рамката на страницата.
СИНТЕТИЧНО (означено на реда): началното състояние (вън на 20.11), картата на страницата (полетата освен техническите числа на CROX), датата на рамката.
Пускане: python test_hysteresis_base_low.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib, tempfile, io, contextlib, re, html as _h
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import pandas as pd
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_hyst_bl_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import screener, render

FX = json.loads((ROOT / "tests" / "fixtures" / "hysteresis_base_low_2026-12-04.json").read_text(encoding="utf-8"))
B19 = json.loads((ROOT / "tests" / "fixtures" / "brief_2026-10-19.json").read_text(encoding="utf-8"))
flat = lambda s: re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", s)))
frame = lambda f: pd.DataFrame({"High": f["h"], "Low": f["l"], "Close": f["c"], "Volume": f["v"]}, index=pd.to_datetime(f["dates"]))
DF = {t: frame(f) for t, f in FX["frames"].items()}
SPY = pd.Series(FX["spy"]["c"], index=pd.to_datetime(FX["spy"]["dates"]))
assert (config.TT_MIN_ABOVE_52W_LOW_PCT, config.TT_STAY_ABOVE_52W_LOW_PCT, config.BASE_DEPTH_MAX_PCT, config.BASE_DEPTH_STAY_PCT, config.TT_BASE_HYSTERESIS) == (30, 27, 35, 37, True)
DAYS = [d for d in SPY.index if d >= pd.Timestamp("2026-11-20")]
at = lambda t, d: (DF[t][DF[t].index <= d], SPY[SPY.index <= d])


def walk(t: str, hyst: bool) -> list[tuple]:
    """Ден по ден: състоянието (held) — дали тикърът мина вчера; началото — вън (СИНТЕТИЧНО)."""
    config.TT_BASE_HYSTERESIS = hyst
    held, out = False, []
    try:
        for d in DAYS:
            x, s = at(t, d)
            r = screener._evaluate_technicals(t, x, s, held=held)
            why = None if r else screener.explain_exclusion(t, x, s, None, held=held)
            out.append((d.date().isoformat(), r, why))
            held = r is not None
    finally:
        config.TT_BASE_HYSTERESIS = True
    return out


print("── 1. CROX — база 35.1% (01.12): досега вън, сега задържана ──")
new, old = {d: (r, w) for d, r, w in walk("CROX", True)}, {d: (r, w) for d, r, w in walk("CROX", False)}
assert old["2026-12-01"][0] is None and old["2026-12-01"][1] == "база с дълбочина 35.1% (над 35%)"              # = причината в брифа от 02.12
r = new["2026-12-01"][0]
assert r and r["base_depth_pct"] == 35.1 and r["depth_held"] is True and r["low52_held"] is False
assert all(new[d][0] and new[d][0]["depth_held"] for d in ("2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04"))   # 35.1–35.2%
assert new["2026-11-30"][0]["depth_held"] is False                                                                   # 34.2% — под 35%, не е задържане
print(f"  ✓ до 04.12: вън на 01.12 («{old['2026-12-01'][1]}»); сега — вътре 01–04.12 (35.1–35.2%, „задържан“)")

print("── 2. SN — 37.3% (02.12) е над 37%: и със задържането — вън ──")
sn = {d: (r, w) for d, r, w in walk("SN", True)}
assert sn["2026-12-01"][0] and sn["2026-12-02"][0] is None
assert sn["2026-12-02"][1] == "база с дълбочина 37.3% (над 37%; оставане по хистерезис; вход ≤ 35%)"
print(f"  ✓ «{sn['2026-12-02'][1]}»")

print("── 3. AFG — около 30% над 52-седмичното дъно ──")
new, old = {d: (r, w) for d, r, w in walk("AFG", True)}, {d: (r, w) for d, r, w in walk("AFG", False)}
seq = lambda m: "".join("■" if m[d.date().isoformat()][0] else "·" for d in DAYS)
assert old["2026-11-30"][1] == "trend template: цената е 29.1% над 52-седмичния минимум < 30%"                    # брифът от 01.12: „не е поне 30%“
assert new["2026-11-30"][0] and new["2026-11-30"][0]["low52_held"] is True and new["2026-11-30"][0]["pct_above_52w_low"] == 29.1
assert new["2026-11-24"][0] is None and new["2026-11-24"][1] == "trend template: цената е 29.6% над 52-седмичния минимум < 30%"   # нов — само от 30%
assert new["2026-12-01"][0] is None and new["2026-12-01"][1].startswith("RS линия 93.3%")                         # на 01.12 го вади RS линията, не дъното
print(f"  ✓ 20.11–04.12 досега {seq(old)}, сега {seq(new)} — 30.11 (29.1%) задържан; 01.12 — вън по RS линията (93.3%)")

print("── 4. TT_BASE_HYSTERESIS=0 / нов тикър — единните прагове ──")
assert screener.low52_limit(False) == 30 and screener.low52_limit(True) == 27 and screener.depth_limit(False) == 35 and screener.depth_limit(True) == 37
config.TT_BASE_HYSTERESIS = False
assert screener.low52_limit(True) == 30 and screener.depth_limit(True) == 35
config.TT_BASE_HYSTERESIS = True
x, s = at("CROX", pd.Timestamp("2026-12-01"))
assert screener._evaluate_technicals("CROX", x, s) is None and screener.explain_exclusion("CROX", x, s, None) == "база с дълбочина 35.1% (над 35%)"
print("  ✓ без задържане — 30% / 35%, както досега")

print("── 5. картата: „задържан“ (СИНТЕТИЧНА карта с РЕАЛНИТЕ технически числа на CROX от 01.12) ──")
card = {"ticker": "CROX", "company": "Crocs", "sector": "Consumer", "pivot": 164.13, "pct_from_pivot": 1.0, "weinstein_stage": 2, "volume_ratio": 1.0, "breakout_volume": False,
        "earnings": {}, "short_view": {"interpretation": "—"}, "markers": [], "ai": {"classification": "Action", "why_now": "", "catalysts": [], "risks": []},
        "plan": {"valid": True, "method": "v2", "buy_stop": 165.0, "max_chase": 170.0, "valid_through": "2026-12-08", "window_sessions": 5, "stop_loss": 152.0, "risk_pct": 7.9,
                 "sizing_factor": 1.0, "target_1": 190.0, "target_1_fraction": 0.5, "entry_range": [165.0, 170.0], "entry_mid": 167.0}}
card.update({k: r[k] for k in ("price", "base_type", "base_depth_pct", "rs_status", "rs_line_pct", "rs_held", "ma50", "ma200", "pct_above_52w_low", "pct_below_52w_high",
                                 "depth_held", "low52_held")})
b = copy.deepcopy(B19)
b["date"] = "2026-12-02"                                                                                              # СИНТЕТИЧНО
b["action"] = [card]
with contextlib.redirect_stdout(io.StringIO()):
    t = flat(render.render_dashboard(b, publish=False))
assert "база 35.1% дълбочина · задържан (вход ≤ 35%)" in t, t[t.find("База (13 седмици)"):][:200]
card2 = {**card, "depth_held": False, "low52_held": True, "pct_above_52w_low": 29.1}
b["action"] = [card2]
with contextlib.redirect_stdout(io.StringIO()):
    t2 = flat(render.render_dashboard(b, publish=False))
assert "+29.1% над дъното" in t2 and "· задържан (вход ≥ 30%)" in t2 and "вход ≤ 35%" not in t2
print("  ✓ „база 35.1% дълбочина · задържан (вход ≤ 35%)“; „… над дъното … · задържан (вход ≥ 30%)“")
print("\n✅ test_hysteresis_base_low: всичко мина")

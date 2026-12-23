"""
23.12.2026 (пакет 23.12, А6): на следващия ден пропуснатата сесия се оценява — групово движение („Пропусната сесия (22.12): …“), distribution day (missed в
entry_timing, от 17.12) и редът в макрото (от 17.12). Тук — груповото движение: screener._missed_chg (промяната на сесията по дневните бари), group_moves.build("missed"),
одитът и главната.
РЕАЛНО: tests/fixtures/stale_2026-12-23.json — SPY: дневните (21.12 и ред без Close за 22.12) и отделната заявка за 22.12 (Close 728.70);
         tests/fixtures/group_moves_2026-12-03.json — дневните промени на универса за 03.12 (киберсигурността) и 04.12 (без група), подиндустриите;
         tests/fixtures/brief_2026-12-23.json.gz — рамката на страницата.
Пускане: python test_missed_session_2312.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, gzip, copy, io, contextlib, pathlib, tempfile, re, datetime as dt, html as _h
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import pandas as pd
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_missed_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"; config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import screener, group_moves as gm, render, main_page, day_fill

FX = json.loads((ROOT / "tests" / "fixtures" / "stale_2026-12-23.json").read_text(encoding="utf-8"))
GM = json.loads((ROOT / "tests" / "fixtures" / "group_moves_2026-12-03.json").read_text(encoding="utf-8"))
B = json.loads(gzip.decompress((ROOT / "tests" / "fixtures" / "brief_2026-12-23.json.gz").read_bytes()))
flat = lambda s: re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", s)))


def frame(d):
    idx = pd.DatetimeIndex(pd.to_datetime(d["t"]))
    idx = idx.tz_localize("America/New_York") if idx.tz is None else idx.tz_convert("America/New_York")
    return pd.DataFrame({c: [float("nan") if v is None else v for v in d[c]] for c in ("Open", "High", "Low", "Close", "Volume") if c in d}, index=idx)


print("── 1. РЕАЛНО: промяната на пропуснатата сесия по дневните бари ──")
spy = frame(FX["spy_40d"])
ex = frame(FX["explicit_2212"]["SPY|0"])
filled, how = day_fill.apply(spy, "SPY", "2026-12-22", lambda s: {k: float(ex[k].iloc[-1]) for k in ("Open", "High", "Low", "Close", "Volume")})
assert how == "filled"
screener.MISSED_SESSIONS = ["2026-12-22"]
screener.LAST_MISSED_CHG.clear()
screener._missed_chg(filled["Close"].dropna(), "SPY")
assert screener.LAST_MISSED_CHG == {"2026-12-22": {"SPY": -0.38}}, screener.LAST_MISSED_CHG
screener.LAST_MISSED_CHG.clear()
screener._missed_chg(spy["Close"].dropna(), "SPY")                                                   # без бар за 22.12 (днешният случай) — нищо, не „0%“
assert screener.LAST_MISSED_CHG == {}, screener.LAST_MISSED_CHG
screener.MISSED_SESSIONS = []
print("  ✓ SPY 22.12: −0.38% (отделната заявка); без бар — нищо")

print("── 2. РЕАЛНО (03.12 — киберсигурността, 04.12 — без група): правилото на сесията, заглавието „Пропусната сесия“ ──")
def block(s, kind):
    mv = GM["day"][s]
    return gm.build({k: v for k, v in mv.items() if k != "SPY"}, kind, spy=mv.get("SPY"), industry=GM["industry"], universe=GM["universe"], day=s)
day, missed = block("2026-12-03", "day"), block("2026-12-03", "missed")
assert [r["group"] for r in missed["rows"]] == [r["group"] for r in day["rows"]] and missed["rows"], missed["rows"]            # същото правило като сесията
assert missed["rows"][0]["text"].startswith("Пропусната сесия (03.12): ") and " за сесията (" in missed["rows"][0]["text"], missed["rows"][0]["text"]
assert day["rows"][0]["text"].startswith("Движение на предишната сесия: ")
none = block("2026-12-04", "missed")
assert not none["rows"] and gm.none_text(none).startswith("Пропусната сесия (04.12): няма група над праговете (проверени "), gm.none_text(none)
print(f"  ✓ «{missed['rows'][0]['text'][:110]}…»")
print(f"  ✓ «{gm.none_text(none)[:110]}…»")

print("── 3. страниците: одитът и главната (рамката — РЕАЛНИЯТ бриф от 23.12) ──")
b = copy.deepcopy(B)
b["group_moves_missed"] = [missed]
ctx = render.group_moves_ctx(b)
assert any(r["text"].startswith("Пропусната сесия (03.12): ") for r in ctx["rows"]), ctx["rows"]
mv = main_page.moves(b)
assert any(x.startswith("Пропусната сесия (03.12): ") for x in mv), mv
b2 = copy.deepcopy(B); b2["group_moves_missed"] = [none]
assert any(r.get("none") and r["text"].startswith("Пропусната сесия (04.12): няма група") for r in render.group_moves_ctx(b2)["rows"])
assert not any("Пропусната сесия" in x for x in main_page.moves(b2))                               # главната — само групите над праговете
render.premarket_note = lambda *a, **k: ""
with contextlib.redirect_stdout(io.StringIO()):
    render.render_dashboard(b, publish=False, as_of=dt.date(2026, 12, 23), generated=("07:43", "CET"))
A, M = flat((config.DOCS_DIR / "audit.html").read_text(encoding="utf-8")), flat((config.DOCS_DIR / "index.html").read_text(encoding="utf-8"))
assert "Пропусната сесия (03.12): " in A and "Пропусната сесия (03.12): " in M
print("  ✓ одитът и главната — „Пропусната сесия (03.12): …“; без група — само в одита")
print("\nВсички проверки минаха.")

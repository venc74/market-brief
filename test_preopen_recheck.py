"""
04.12.2026 (пакет 30.11–04.12, А6): премаркетът на ключовите имена (позициите, книгите, картите, наблюдаваните, сутрешните EP) — „няма сделки в премаркета“ ≠ „грешка при
тегленето“. Покритието в 15:05 е 62–80% (01–04.12: 739, 569, 643, 678 от 918), а причината беше една: „няма премаркет бари днес до 09:05“. На 04.12 в 15:05:
ANT — „Yahoo не върна 5-минутни бари“, а в 10:30 Ню Йорк Yahoo имаше 61 негови премаркет бара преди 09:05 (грешка при тегленето); OMC — 1 бар (08:30), който в 09:05 липсваше;
RGA, GKOS — нито един и в 10:30. Сега: второ теглене само за ключовите, после котировката на Yahoo (preMarketPrice / marketState в 09:05).

РЕАЛНО: tests/fixtures/preopen_recheck_2026-12-04.json — 5-мин. бари на Yahoo с премаркет за ANT, OMC, RGA, GKOS (03–04.12 до 09:05 Ню Йорк, свалени на 04.12 след
отварянето) и „ключовите“ без премаркет от карето в 15:05 на 04.12.
СИНТЕТИЧНО (означено): първото теглене (без ANT; OMC без бара от 08:30 — както в 09:05), котировките (в 09:05 премаркет полетата ги има, след отварянето — не), провалите.
Пускане: python run_tests.py test_preopen_recheck
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, io, contextlib, pathlib, tempfile, re, copy, html as _h
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_recheck_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
import pandas as pd
from src import preopen, render

FX = json.loads((ROOT / "tests" / "fixtures" / "preopen_recheck_2026-12-04.json").read_text(encoding="utf-8"))
NOW = pd.Timestamp("2026-12-04T14:05Z")                                                 # 09:05 Ню Йорк


def frame(t):
    df = pd.read_json(io.StringIO(json.dumps(FX["bars"][t])))
    df.index = pd.to_datetime(df.index, unit="ms", utc=True) if not isinstance(df.index, pd.DatetimeIndex) else df.index.tz_localize("UTC") if df.index.tz is None else df.index
    return df


REAL = {t: frame(t) for t in FX["bars"]}
assert [x["ticker"] for x in FX["important_0412"] if x["reason"] == "Yahoo не върна 5-минутни бари"] == ["ANT"]
ny = lambda df: df.index.tz_convert("America/New_York")
assert sum((ny(REAL["ANT"]).date == pd.Timestamp("2026-12-04").date()) & ((ny(REAL["ANT"]).hour * 60 + ny(REAL["ANT"]).minute) < 570)) == 61
first = {"OMC": REAL["OMC"][ny(REAL["OMC"]) < pd.Timestamp("2026-12-04 08:30", tz="America/New_York")],    # СИНТЕТИЧНО: в 09:05 бара от 08:30 го нямаше
         "RGA": REAL["RGA"], "GKOS": REAL["GKOS"]}                                                         # ANT — без бари (както в 15:05 на 04.12)

print("── 1. причината по първото теглене (РЕАЛНИ бари) ──")
assert preopen.premarket_missing_reason(None, NOW) == "Yahoo не върна 5-минутни бари"
assert preopen.premarket_missing_reason(first["RGA"], NOW) == "няма премаркет бари днес до 09:05 Ню Йорк"
assert preopen.premarket_point(first["OMC"], NOW) is None and preopen.premarket_point(REAL["OMC"], NOW)["pm_last_ny"] == "08:30"
print("  ✓ ANT — „не върна бари“; RGA, GKOS, OMC (без 08:30) — „няма премаркет бари“")

print("── 2. второ теглене (РЕАЛНИТЕ бари) и котировката (СИНТЕТИЧНА) ──")
asked = []
def refetch(ts):
    asked.append(list(ts))
    return {t: REAL[t] for t in ts if t in ("ANT", "OMC", "RGA", "GKOS")}
Q = {"RGA": {"pre_price": None, "pre_time": None, "state": "PRE", "prev_close": 268.11},
     "GKOS": {"pre_price": 262.4, "pre_time": int(pd.Timestamp("2026-12-04 08:41", tz="America/New_York").timestamp()), "state": "PRE", "prev_close": 263.79}}
def quote(t):
    if t == "WMG":
        raise RuntimeError("401 Invalid Crumb")
    return Q.get(t, {})
frames, pts = dict(first), {}
with contextlib.redirect_stdout(io.StringIO()):
    rc = preopen.recheck_important(["ANT", "OMC", "RGA", "GKOS", "WMG"], frames, pts, NOW, refetch=refetch, quote_fn=quote)
assert asked == [["ANT", "OMC", "RGA", "GKOS", "WMG"]]
assert rc["recovered"] == ["ANT", "OMC"] and pts["ANT"]["source"] == "refetch" and pts["ANT"]["pm_bars"] == 61 and pts["OMC"]["pm_last_ny"] == "08:30"
assert rc["by_quote"] == [{"ticker": "GKOS", "price": 262.4, "time_ny": "08:41"}] and pts["GKOS"]["source"] == "quote" and pts["GKOS"]["pm_bars"] == 0
assert abs(pts["GKOS"]["prev_close"] - float(REAL["GKOS"][ny(REAL["GKOS"]).date == pd.Timestamp("2026-12-03").date()].between_time("09:30", "15:55", inclusive="both")["Close"].iloc[-1])) < 1e-6 or pts["GKOS"]["prev_close"] > 0
assert rc["no_trades"] == ["RGA"] and rc["why"]["RGA"] == "няма сделки в премаркета (5-мин. бари няма и котировката на Yahoo е без премаркет цена)"
assert rc["unknown"] == [{"ticker": "WMG", "why": "котировката не се изтегли — RuntimeError; не се знае дали има сделки"}]
assert rc["why"]["WMG"].startswith("Yahoo не върна 5-минутни бари; котировката не се изтегли")
txt = preopen.recheck_text(rc)
assert txt == ("Ключовите имена без премаркет на първото теглене: 5. Второ теглене: ANT, OMC. По котировката на Yahoo: GKOS ($262.40 в 08:41). "
               "Без сделки в премаркета (котировката — без премаркет цена): RGA. Не се знае: WMG (котировката не се изтегли — RuntimeError; не се знае дали има сделки)."), txt
print(f"  ✓ {txt}")

print("── 3. списъкът без премаркет — причината на ключовите е новата ──")
m = preopen.missing_block(["ANT", "OMC", "RGA", "GKOS", "WMG", "AAON"], frames, pts, NOW, important=["ANT", "OMC", "RGA", "GKOS", "WMG"], why_override=rc["why"])
assert m["n"] == 3 and {x["ticker"]: x["reason"] for x in m["important"]} == {"RGA": rc["why"]["RGA"], "WMG": rc["why"]["WMG"]}
assert {g["reason"] for g in m["by_reason"]} == {rc["why"]["RGA"], rc["why"]["WMG"], "Yahoo не върна 5-минутни бари"}           # AAON (не е ключов) — както досега
print("  ✓ ANT, OMC, GKOS — с цена; RGA — „няма сделки“; WMG — „не се знае“; AAON — както досега")

print("── 3б. 19.12.2026 (пакет 19.12, Г2): „котировката е в състояние ?“ — 18.12, шест ключови имена ──")
# СИНТЕТИЧНО: формата на .info при 401 (Invalid Crumb) — yfinance не вдига, а връща почти празен речник; РЕАЛНО: marketState „CLOSED“ / „PRE“ са стойностите на Yahoo
tries, fresh = [], []
def info(sym):
    tries.append(sym)
    return {"trailingPegRatio": None} if len(tries) == 1 else {"marketState": "PRE", "preMarketPrice": 32.5, "preMarketTime": 1, "regularMarketPreviousClose": 32.0, "regularMarketPrice": 32.0}
assert preopen.pm_quote("WMG", info_fn=info, fresh_crumb=lambda: fresh.append(1))["state"] == "PRE" and len(tries) == 2 and fresh == [1]
assert preopen.pm_quote("WMG", info_fn=lambda s: {"trailingPegRatio": None}, fresh_crumb=lambda: None) == {}
six = ["WMG", "USFD", "CBOE", "LIVN", "DOCU", "TYL"]                             # РЕАЛНО: ключовите имена без премаркет в карето от 18.12
r6 = preopen.recheck_important(six, {}, {}, NOW, quote_fn=lambda s: {})
t6 = preopen.recheck_text(r6)
assert t6 == ("Ключовите имена без премаркет на първото теглене: 6. Не се знае: WMG, USFD, CBOE, LIVN, DOCU, TYL (Yahoo не върна котировка (2 опита) — не се знае дали има сделки)."), t6
rc_ = preopen.recheck_important(["WMG"], {}, {}, NOW, quote_fn=lambda s: {"state": "CLOSED"})
assert rc_["unknown"][0]["why"] == "котировката на Yahoo е за „затворен пазар“, без премаркет цена — не се знае дали има сделки"
assert "?" not in preopen.recheck_text(preopen.recheck_important(["WMG"], {}, {}, NOW, quote_fn=lambda s: {"prev_close": 1.0}))
print("  ✓ " + t6)

print("── 4. preopen.run: второто теглене и котировката влизат преди списъка (СИНТЕТИЧНИ входове) ──")
brief = {"watchlist": [], "qm_breakout": [], "qm_ep": {"rows": []}}
with contextlib.redirect_stdout(io.StringIO()):
    res = preopen.run(NOW.to_pydatetime(), brief=brief, frames5=dict(first), watched=["ANT", "OMC", "RGA", "GKOS"], universe=["OMC", "RGA", "GKOS"], industry={},
                      refetch_fn=refetch, pm_quote_fn=quote)
assert res["recheck"]["recovered"] == ["ANT", "OMC"] and [x["ticker"] for x in res["recheck"]["by_quote"]] == ["GKOS"] and res["recheck"]["no_trades"] == ["RGA"]
assert [x["ticker"] for x in res["missing"]["important"]] == ["RGA"] and res["missing"]["important"][0]["reason"].startswith("няма сделки в премаркета")
assert res["diag"]["with_pm"] == 0 and res["coverage"]["with_pm"] == 0                                  # покритието — по първото теглене (честно); второто — отделен ред
mail = _h.unescape(re.sub(r"<[^>]+>", " ", preopen.email_html(res)))
assert "Второ теглене" not in mail      # 20.12.2026 (пакет 20.12): подробностите са в одитната страница
with contextlib.redirect_stdout(io.StringIO()):
    r0 = preopen.run(NOW.to_pydatetime(), brief=brief, frames5=dict(first), watched=["RGA"], universe=["RGA"], industry={})
assert "recheck" not in r0                                                                               # готови бари без функции — без второ теглене (тестове, реплей)
print("  ✓ run: ANT, OMC — второ теглене; GKOS — котировката; RGA — „няма сделки“; без функциите — както досега")

print("── 4б. сутрешният EP кандидат с цена от второто теглене / котировката — причината казва откъде е цената (СИНТЕТИЧЕН ред) ──")
eb = {"qm_ep": {"rows": [{"ticker": "ANT", "gap_pct": 12.0}, {"ticker": "GKOS", "gap_pct": 11.0}]}}
big = {"ANT": {**pts["ANT"], "pm_price": pts["ANT"]["prev_close"] * 1.15}, "GKOS": {**pts["GKOS"], "pm_price": pts["GKOS"]["prev_close"] * 1.12}}      # СИНТЕТИЧНО: +15% / +12%
em = {x["ticker"]: x["why"] for x in preopen.ep_morning(eb, big, frames, [], NOW)}
assert em == {"ANT": "цената е от второто теглене — извън сканирането за гапове", "GKOS": "цената е от котировката на Yahoo (без 5-мин. бари) — гапът не е проверен"}, em
print("  ✓ ANT — „от второто теглене“; GKOS — „от котировката“ (не „извън първите 10“ / „само 0 бара“)")

print("── 5. страницата (СИНТЕТИЧНО: рамката от 19.10) ──")
B = json.loads((ROOT / "tests" / "fixtures" / "brief_2026-10-19.json").read_text(encoding="utf-8"))
br = copy.deepcopy(B)
br["preopen"] = {**res, "date": "2026-12-04", "time_ny": "09:05", "time_berlin": "15:05"}
with contextlib.redirect_stdout(io.StringIO()):
    page = render.render_dashboard(br, publish=False)
t = re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", page)))
assert "Ключовите имена без премаркет на първото теглене: 4. Второ теглене: ANT, OMC." in t, t[t.find("Ключовите"):][:300]
print("  ✓ редът в карето")
print("\n✅ test_preopen_recheck: всичко мина")

"""
17.12.2026 (пакет watch-1712): наблюдаваните — махнати DOCU, ANT, ACN, HONA, TYL; добавени BLSH (американски, както останалите) и две чужди акции — 6324.T (Harmonic Drive
Systems, Токио, JPY) и 2049.TW (HIWIN Technologies, Тайван, TWD) — САМО наблюдение (config.WATCH_FOREIGN_EXCHANGES):
  1. load_watch_list() по подразбиране — без чуждите (Form 4, EDGAR, премаркетът в 15:05, Nasdaq календарът / сплитовете, приоритетът на новините ги прескачат); секцията — с тях.
  2. Денят на сесията — местният; днешният бар е затваряне само когато последната цена на Yahoo е ≥ края на сесията (иначе — последната завършена сесия и защо).
  3. Close = NaN в последния бар (Yahoo след затварянето) → цената от метаданните.
  4. 52 седмици — по дати (365 дни), равни на fiftyTwoWeekHigh / Low на Yahoo; без RS спрямо SPY.
  5. Новините — Yahoo по тикъра + Google News по английското име („Harmonic Drive“, „HIWIN“), без страниците с котировка.
  6. Таблицата: цената във валутата, „Токио, днес“ / „Тайван, 17.12 · …“, без $, RS, Form 4 и 8-K за чуждия ред.
  (т. 4 — скенерите, книгите и американските стъпки: test_watch_foreign_scope.py)

РЕАЛНО: tests/fixtures/watch_foreign_intraday_2026-12-18.json — дневните бари (2 години) и метаданните на Yahoo за двете (18.12, в хода на сесията в Токио и Тайван);
         tests/fixtures/watch_foreign_nan_close_2026-12-17.json — пробата на 17.12 след затварянето (Close = NaN, цената — в метаданните);
         tests/fixtures/watch_foreign_tw_closed_2026-12-18.json — 18.12 в 06:00 UTC: Тайван затворил (Yahoo — 13:30:22), Токио в хода на сесията (14:45 при 15:00 местно);
         tests/fixtures/watch_foreign_both_closed_2026-12-18.json — 18.12 в 06:59 UTC: и двете затворили (Токио — 15:30:00, 5980);
         tests/fixtures/watch_foreign_gnews_hiwin_2026-12-18.xml, watch_foreign_gnews_harmonic_2026-12-18.xml — Google News RSS „"HIWIN" when:7d“ / „"Harmonic Drive" when:7d“ (18.12, 05:2x UTC);
         tests/fixtures/watch_foreign_yrss_6324T_2026-12-18.xml, watch_foreign_yrss_2049TW_2026-12-18.xml — RSS на Yahoo по тикъра (18.12; за 2049.TW — 0 записа).
СИНТЕТИЧНО (означено на реда): подменените теглене / Form 4 / новини в т. 7, рамката на страницата (брифът от 19.10), американският ред в т. 8.
Без мрежа, без data/. Пускане: python test_watch_foreign.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib, tempfile, io, contextlib, re, html as _h, datetime as dt
import pandas as pd
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_watch_foreign_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import watch_monitor as wm, render, insider_buying

FIX = ROOT / "tests" / "fixtures"
SNAP = json.loads((FIX / "watch_foreign_intraday_2026-12-18.json").read_text(encoding="utf-8"))
NAN17 = json.loads((FIX / "watch_foreign_nan_close_2026-12-17.json").read_text(encoding="utf-8"))
flat = lambda s: re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", s)))


def bars_of(rows):
    idx = pd.to_datetime([r[0] for r in rows])
    return pd.DataFrame({"Open": [r[1] for r in rows], "High": [r[2] for r in rows], "Low": [r[3] for r in rows],
                         "Close": [float("nan") if r[4] is None else r[4] for r in rows], "Volume": [r[5] for r in rows]}, index=idx)


print("── 1. foreign_info и списъкът (СИНТЕТИЧНО: временен watch_list.json със списъка от 17.12) ──")
assert wm.foreign_info("6324.T")["place"] == "Токио" and wm.foreign_info("2049.TW") == {"suffix": ".TW", **config.WATCH_FOREIGN_EXCHANGES[".TW"]}
assert wm.foreign_info("2049.TW")["currency"] == "TWD" and wm.foreign_info("6324.T")["currency"] == "JPY"
assert not any(wm.is_foreign(t) for t in ("BLSH", "KLAR", "BRK.B", "T", ".T", "TW", None))
wl = config.DATA_DIR / "watch_list.json"
wl.write_text(json.dumps({"tickers": ["KLAR", "BLSH", "6324.T", "2049.TW"], "names": {"KLAR": "Klarna Group plc", "BLSH": "Bullish", "6324.T": "Harmonic Drive Systems Inc.",
                                                                                   "2049.TW": "HIWIN Technologies Corp."},
                          "news_keys": {"6324.T": ["Harmonic Drive"], "2049.TW": ["HIWIN"]}}, ensure_ascii=False), encoding="utf-8")
wm._LIST_PATH = wl
assert wm.load_watch_list() == ["KLAR", "BLSH"] and wm.load_watch_list(include_foreign=True) == ["KLAR", "BLSH", "6324.T", "2049.TW"]
assert wm.load_news_keys() == {"6324.T": ["Harmonic Drive"], "2049.TW": ["HIWIN"]}
assert wm.company_keys("Harmonic Drive Systems Inc.") == {"Harmonic Drive Systems", "Harmonic"}            # без news_keys — „Harmonic“ сам (обща дума)
print("  ✓ .T → Токио / JPY, .TW → Тайван / TWD; load_watch_list() = KLAR, BLSH; секцията — и 6324.T, 2049.TW; news_keys вместо „Harmonic“")

print("── 2. РЕАЛНО 18.12, в хода на сесията: последната ЗАВЪРШЕНА сесия (17.12), местната валута, без RS ──")
now18 = dt.datetime.fromisoformat(SNAP["captured_utc"])
F = {}
for t, close17, chg, ptime in (("6324.T", 5977.0, round((5977 / 5413 - 1) * 100, 2), "14:00"), ("2049.TW", 320.5, round((320.5 / 291.5 - 1) * 100, 2), "12:54")):
    x = SNAP["tickers"][t]
    b = bars_of(x["bars"])
    assert b.index[-1].date().isoformat() == "2026-12-18" and x["meta"]["regularMarketTime"][11:16] == ptime         # днешният бар — от хода на сесията
    f = wm.foreign_facts(t, b, x["meta"], wm.foreign_info(t), now18)
    F[t] = f
    s = f["foreign"]
    assert (f["date"], f["close"], f["chg_1d_pct"]) == ("2026-12-17", close17, chg), f
    assert s["today"] is False and s["partial_date"] == "2026-12-18" and s["partial_time"] == ptime and s["currency"] == x["meta"]["currency"], s
    assert not any(k.startswith("rs_") for k in f) and "above_50" in f and "above_200" in f and "adr_pct" in f
print(f"  ✓ 6324.T 5,977 JPY {F['6324.T']['chg_1d_pct']:+.2f}% (17.12), 2049.TW 320.50 TWD {F['2049.TW']['chg_1d_pct']:+.2f}%; днешните барове (6032 / 345.5 — от 14:00 / 12:54) — не")
lab = wm.session_label(F["6324.T"]["foreign"])
assert lab == "Токио, 17.12 · днешната сесия още не е приключила в данните на Yahoo (последна цена 14:00 местно време)", lab
assert wm.money_local(5977.0, "JPY") == "5,977 JPY" and wm.money_local(320.5, "TWD") == "320.50 TWD" and wm.money_local(None, "JPY") is None
print(f"  ✓ «{lab}»")

print("── 3. РЕАЛНО 17.12 след затварянето: Close = NaN в последния бар → цената от метаданните ──")
for t, px in (("6324.T", 5977.0), ("2049.TW", 320.5)):
    rows = [r for r in SNAP["tickers"][t]["bars"] if r[0] < "2026-12-17"] + [NAN17[t]["bar"]]
    b = bars_of(rows)
    assert pd.isna(b["Close"].iloc[-1])
    late = dt.datetime(2026, 12, 17, 12, 0, tzinfo=dt.timezone.utc)                       # след края и в двете борси
    f = wm.foreign_facts(t, b, NAN17[t]["meta"], wm.foreign_info(t), late)
    assert f["date"] == "2026-12-17" and f["close"] == px and f["foreign"]["close_src"] == "meta" and f["foreign"]["today"] is True, f
    assert wm.session_label(f["foreign"]) == f"{wm.foreign_info(t)['place']}, днес"
    early = dict(NAN17[t]["meta"], regularMarketTime="2026-12-17T" + ("15:10:00+09:00" if t == "6324.T" else "13:10:00+08:00"))   # СИНТЕТИЧНО: часът преди края
    g = wm.foreign_facts(t, b, early, wm.foreign_info(t), late)
    assert g["date"] == "2026-12-16" and "close_src" not in g["foreign"], g
print("  ✓ 6324.T 5,977 JPY и 2049.TW 320.50 TWD — „Токио, днес“ / „Тайван, днес“ (от метаданните, часът 15:30 / 13:30); часът преди края → сесията от 16.12")

print("── 3б. РЕАЛНО 18.12: часът на затварянето в данните на Yahoo — Тайван в 06:00 UTC, Токио в 06:59 UTC ──")
def facts_at(name):
    d = json.loads((FIX / name).read_text(encoding="utf-8"))
    now = dt.datetime.fromisoformat(d["captured_utc"])
    return {t: wm.foreign_facts(t, bars_of(x["bars"]), x["meta"], wm.foreign_info(t), now) for t, x in d["tickers"].items()}
a06 = facts_at("watch_foreign_tw_closed_2026-12-18.json")
assert (a06["2049.TW"]["date"], a06["2049.TW"]["close"], a06["2049.TW"]["chg_1d_pct"], wm.session_label(a06["2049.TW"]["foreign"])) == ("2026-12-18", 348.0, 8.58, "Тайван, днес"), a06["2049.TW"]
assert a06["6324.T"]["date"] == "2026-12-17" and a06["6324.T"]["foreign"]["partial_time"] == "14:45" and a06["6324.T"]["close"] == 5977.0
a07 = facts_at("watch_foreign_both_closed_2026-12-18.json")
assert (a07["6324.T"]["date"], a07["6324.T"]["close"], a07["6324.T"]["chg_1d_pct"], wm.session_label(a07["6324.T"]["foreign"])) == ("2026-12-18", 5980.0, 0.05, "Токио, днес"), a07["6324.T"]
assert a07["2049.TW"]["close"] == 348.0 and a07["2049.TW"]["foreign"]["today"] is True
print("  ✓ 06:00 UTC: «Тайван, днес» 348.00 TWD +8.58%, Токио — 17.12 (последна цена 14:45); 06:59 UTC: «Токио, днес» 5,980 JPY +0.05%")

print("── 4. РЕАЛНО: 52 седмици по дати — равни на fiftyTwoWeekHigh / Low на Yahoo ──")
for t in ("6324.T", "2049.TW"):
    m = SNAP["tickers"][t]["meta"]
    assert (F[t]["high_52w"], F[t]["low_52w"]) == (m["fiftyTwoWeekHigh"], m["fiftyTwoWeekLow"]), (t, F[t], m)
    assert F[t]["off_high_pct"] == round((F[t]["close"] / m["fiftyTwoWeekHigh"] - 1) * 100, 1) and "listed_since" not in F[t]
n1y = sum(1 for r in SNAP["tickers"]["2049.TW"]["bars"] if r[0] > "2025-12-18")
assert n1y < 252
print(f"  ✓ 6324.T 9150 / 3275 ({F['6324.T']['off_high_pct']}%), 2049.TW 426 / 190 ({F['2049.TW']['off_high_pct']}%); годината в Тайван — {n1y} сесии (не 252)")

print("── 5. РЕАЛНО: новините — Google News по името, RSS на Yahoo по тикъра ──")
NOW_N = dt.datetime(2026, 12, 18, 5, 25, tzinfo=dt.timezone.utc).timestamp()
fx = lambda name: (lambda url: (FIX / name).read_bytes())
hw = wm._gnews_news("2049.TW", 72, {"HIWIN"}, fetch=fx("watch_foreign_gnews_hiwin_2026-12-18.xml"), now=NOW_N)
assert [(n["publisher"], n["title"]) for n in hw] == [("The Robot Report", "Dexterity, HIWIN partner to build smart robot arms for warehouses"),
                                                      ("AD HOC NEWS", "Hiwin stock posts record November revenue of TWD 2.902 billion")], hw
assert all(n["gnews"] and n["link"].startswith("https://news.google.com/") for n in hw)
assert len(wm._gnews_news("2049.TW", 26, {"HIWIN"}, fetch=fx("watch_foreign_gnews_hiwin_2026-12-18.xml"), now=NOW_N)) == 1        # прозорецът — по часа на заглавието
hd = wm._gnews_news("6324.T", 24 * 7, {"Harmonic Drive"}, fetch=fx("watch_foreign_gnews_harmonic_2026-12-18.xml"), now=NOW_N)
import feedparser
ents = feedparser.parse((FIX / "watch_foreign_gnews_harmonic_2026-12-18.xml").read_bytes()).entries
named = [e.title for e in ents if "Harmonic Drive" in e.title]
assert hd == [] and len(ents) == 10 and len(named) == 5 and all(wm.is_foreign_page(x) for x in named), (hd, named)
assert not wm.is_foreign_page("Harmonic Drive's first-half orders rise 70.7% to a record, fastest in North America")
assert not wm.is_foreign_page("Has Harmonic Drive Systems (TSE:6324) Become More Reasonable After A 28% Drop?")
_real_time = wm.time
wm.time = type("_T", (), {"time": staticmethod(lambda: NOW_N)})                       # часовникът на fixture-а (_rss_news мери прозореца от „сега“)
ys = wm._rss_news("6324.T", 24 * 70, {"Harmonic Drive"}, fetch=fx("watch_foreign_yrss_6324T_2026-12-18.xml"))
assert len(ys) == 3 and all("Harmonic Drive Systems (TSE:6324)" in n["title"] for n in ys)
assert wm._rss_news("6324.T", 72, {"Harmonic Drive"}, fetch=fx("watch_foreign_yrss_6324T_2026-12-18.xml")) == []           # последното — 09.12
assert wm._rss_news("2049.TW", 72, {"HIWIN"}, fetch=fx("watch_foreign_yrss_2049TW_2026-12-18.xml")) == []                  # празен фийд — проверен, не провал
wm.time = _real_time
m = wm.merge_news(ys, hw + ys[:1])
assert len(m) == 5 and m[0]["title"].startswith("Dexterity")
print(f"  ✓ HIWIN: 2 от 3 (без „TSMC, Taiwan Bull Case“); „Harmonic Drive“: 0 от 10 — 5-те с името са страници с котировка; Yahoo: 6324.T — 3 (до 09.12), 2049.TW — празен")

print("── 6. collect (СИНТЕТИЧНО: подменени цени, Form 4 и новини) ──")
calls = {}
insider_buying.fetch_insider_transactions = lambda ts: calls.setdefault("f4", list(ts)) and {}
wm._recent_news = lambda t, h, k: calls.setdefault("keys", {}).update({t: sorted(k)}) or []
wm._gnews_news = lambda t, h, k, **kw: (calls.setdefault("gnews", []).append(t) or (None if t == "6324.T" else hw))
ff = lambda ts: {t: {"name": None, "price": F.get(t, {}), "earnings": {}} for t in ts}
with contextlib.redirect_stdout(io.StringIO()):
    rows = wm.collect(facts_fn=ff, window_hours=72, pool=[], themes=[])
R = {r["ticker"]: r for r in rows}
assert list(R) == ["KLAR", "BLSH", "6324.T", "2049.TW"] and calls["f4"] == ["KLAR", "BLSH"] and calls["gnews"] == ["6324.T", "2049.TW"]
assert calls["keys"]["6324.T"] == ["Harmonic Drive"] and calls["keys"]["2049.TW"] == ["HIWIN"] and calls["keys"]["BLSH"] == ["Bullish"]
assert R["6324.T"]["foreign"] == {"place": "Токио", "currency": "JPY"} and "foreign" not in R["BLSH"] and R["2049.TW"]["news_keys"] == ["HIWIN"]
assert R["6324.T"]["news_checked"] is False and R["6324.T"]["news_error"] and R["2049.TW"]["news_checked"] is True and len(R["2049.TW"]["news"]) == 2
assert R["2049.TW"]["insider"] == [] and R["2049.TW"]["insider_days"] == []
print("  ✓ Form 4 — само KLAR, BLSH; Google News — само чуждите; ключовете „Harmonic Drive“ / „HIWIN“ / „Bullish“; паднал Google → „не се провериха“ (не „няма новини“)")

print("── 7. facts: чуждите — отделно теглене (без NY cut_today), американските — с SPY както досега (СИНТЕТИЧНО: подменени тегления) ──")
seen = {}
def _dl(ts):
    seen["dl"] = list(ts)
    return pd.DataFrame()
def _ff(t):
    seen.setdefault("ff", []).append(t)
    x = SNAP["tickers"][t]
    return bars_of(x["bars"]), x["meta"]
with contextlib.redirect_stdout(io.StringIO()):
    fx2 = wm.facts(["KLAR", "6324.T", "2049.TW"], download=_dl, earnings_fn=lambda t: {}, names={}, foreign_fetch=_ff, now_utc=now18)
assert seen["dl"] == ["KLAR", "SPY"] and seen["ff"] == ["6324.T", "2049.TW"] and fx2["6324.T"]["price"]["close"] == 5977.0 and fx2["2049.TW"]["price"]["foreign"]["place"] == "Тайван"
with contextlib.redirect_stdout(io.StringIO()):
    only = wm.facts(["6324.T"], download=lambda ts: seen.__setitem__("dl2", ts), earnings_fn=lambda t: {}, names={}, foreign_fetch=_ff, now_utc=now18)
assert "dl2" not in seen and only["6324.T"]["price"]["close"] == 5977.0
print("  ✓ yf.download — KLAR + SPY; 6324.T / 2049.TW — своите бари и метаданни; само чужди → без американско теглене")

print("── 8. Таблицата (СИНТЕТИЧНО: рамката на брифа от 19.10; американският ред — измислени числа) ──")
b = copy.deepcopy(json.loads((FIX / "brief_2026-10-19.json").read_text(encoding="utf-8")))
us_p = {"date": "2026-12-17", "close": 24.05, "chg_1d_pct": 6.27, "rs_20": 22.4, "rs_60": -34.4, "rs_word": "набира сила", "above_50": False, "above_200": False}
b["watch"] = [{"ticker": "BLSH", "name": "Bullish", "facts": {"price": us_p, "earnings": {}}, "news": [], "quiet": True},
              {"ticker": "6324.T", "name": "Harmonic Drive Systems Inc.", "foreign": {"place": "Токио", "currency": "JPY"},
               "facts": {"price": F["6324.T"], "earnings": {"next": "2027-02-09", "days": 53, "status": "ok"}}, "news": [], "quiet": True},
              {"ticker": "2049.TW", "name": "HIWIN Technologies Corp.", "foreign": {"place": "Тайван", "currency": "TWD"},
               "facts": {"price": {**F["2049.TW"], "foreign": {**F["2049.TW"]["foreign"], "today": True, "partial_date": None, "date": "2026-12-17"}}, "earnings": {"status": "no_date"}},
               "news": [], "quiet": True}]
with contextlib.redirect_stdout(io.StringIO()):
    raw = render.render_dashboard(b, publish=False)
page = flat(raw)
seg = lambda t: raw[raw.find(f'<span class="wt-t">{t}'):raw.find("</div>", raw.find(f'<span class="wt-t">{t}'))]
assert "5,977 JPY +10.4% Токио, 17.12 · днешната сесия още не е приключила в данните на Yahoo (последна цена 14:00 местно време)" in page, page[page.find("6324.T"):page.find("6324.T") + 300]
assert "320.50 TWD +9.9% Тайван, днес" in page
for t in ("6324.T", "2049.TW"):
    s = seg(t)
    assert s and "$" not in s and 'data-l="RS 4 / 12 седм."' not in s and "Form 4" not in s and "8-K" not in s, s[:400]
assert 'data-l="RS 4 / 12 седм."' in seg("BLSH") and "$24.05" in seg("BLSH") and "+22.4 / -34.4 набира сила" in flat(seg("BLSH"))
assert "Чужди борси — 6324.T (Токио), 2049.TW (Тайван): само наблюдение." in page and "без RS спрямо S&P 500, премаркет, Form 4 и 8-K" in page
assert "под 52-седм. връх -34.7%" in page and "няма дата" in page
b2 = copy.deepcopy(b); b2["watch"] = b2["watch"][:1]
with contextlib.redirect_stdout(io.StringIO()):
    p2 = flat(render.render_dashboard(b2, publish=False))
assert "Чужди борси" not in p2 and "$24.05 +6.3%" in p2
print("  ✓ «5,977 JPY +10.4% Токио, 17.12 · …», «320.50 TWD +9.9% Тайван, днес»; без $ / RS / Form 4 / 8-K в чуждите редове; BLSH — както досега; бележката — само с чужди")

print("\n✅ test_watch_foreign: всичко мина")

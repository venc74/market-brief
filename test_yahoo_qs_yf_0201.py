"""
Пакет 2, т. 5 (02.01.2027): отчетите от Yahoo — HTTP 401 „Invalid Crumb“ за всички (24.12 — 255 от 255, 28.12 — 257, 29.12 — 254, 30.12 — 217 + 37 над бюджета), а в СЪЩИТЕ
пускания yfinance (Quote._fetch — същият адрес, същата сесия) взе календара на всяка карта и сектора / ръста на новите фундаменти. Разликата в заявката — formatted=false и
нашето ръчно нулиране на cookie / crumb. Сега (YAHOO_QS_YF_FORMAT = 1): заявката — точно като Quote._fetch; отговорът — обратно във вида {"raw", "fmt"} (overnight.as_formatted);
вторият опит — без ръчното нулиране; резервата за отчетите спира след EARNINGS_FALLBACK_STOP_AFTER поредни отказа (не се заобикаля).
РЕАЛНО: tests/fixtures/yahoo_qs_pairs_2027-01-02.json.gz — 12 тикъра × 4 модула, двата вида отговор в една и съща минута (бележката във файла).
СИНТЕТИЧНО — означено на реда: фалшивата сесия, която записва параметрите на yfinance (без мрежа), функциите get / qs_fn, отказите.
Без мрежа, без data/. Пускане: python test_yahoo_qs_yf_0201.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import gzip, json, pathlib, re, sys
ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import config
from src import biotech, earnings_fallback as ef, overnight, robotics

FX = json.loads(gzip.decompress((ROOT / "tests" / "fixtures" / "yahoo_qs_pairs_2027-01-02.json.gz").read_bytes()))
PAIRS = FX["pairs"]
assert len(PAIRS) == 12 and all(p["formatted_true"] and p["formatted_false"] for p in PAIRS.values())
assert config.YAHOO_QS_YF_FORMAT == 1 and config.YAHOO_QS_FULL_PARAMS == 1

print("── 1. параметрите — точно като Quote._fetch на yfinance (СИНТЕТИЧНА сесия, която само записва) ──")
from yfinance.scrapers.quote import Quote


class _Rec:                                                                     # СИНТЕТИЧНО: вместо YfData — записва адреса и параметрите, без мрежа
    def __init__(self):
        self.seen = []

    def get_raw_json(self, url, params=None, timeout=30):
        self.seen.append((url, dict(params or {})))
        return {"quoteSummary": {"result": [{}], "error": None}}


rec = _Rec()
Quote(rec, "CRSP")._fetch(modules=["assetProfile", "price"])
yf_url, yf_params = rec.seen[-1]
ours = []
overnight.fetch_quote_summary("CRSP", "assetProfile,price", get=lambda u, params=None: ours.append((u, dict(params))) or {"quoteSummary": {"result": [{"price": {}}]}})
assert ours[-1] == (yf_url, yf_params), (ours[-1], rec.seen[-1])
assert yf_params["formatted"] == "false" and "crumb" not in yf_params               # crumb — от сесията на yfinance (YfData), както за Quote._fetch
print("  ✓", yf_params)

print("── 2. as_formatted — formatted=false → видът на formatted=true (РЕАЛНИТЕ двойки) ──")
DATE = re.compile(r"\d{4}-\d\d-\d\d")


def norm(a):
    """{"raw", "fmt"} с fmt само за датите (никой парсер не чете fmt на число), без празните {} — така сравняваме."""
    if isinstance(a, dict):
        if "raw" in a and set(a) <= {"raw", "fmt", "longFmt"}:
            f = a.get("fmt")
            return {"raw": a["raw"], "fmt": f if isinstance(f, str) and DATE.fullmatch(f) else None}
        return {k: norm(v) for k, v in a.items() if v != {} and k != "quoteSourceName"}     # quoteSourceName — текст за източника на котировката, мени се от минута на минута
    if isinstance(a, list):
        return [norm(v) for v in a]
    return a


n_wrapped = n_dates = 0
for t, p in PAIRS.items():
    conv = overnight.as_formatted(p["formatted_false"])
    assert norm(conv) == norm(p["formatted_true"]), t
    s = json.dumps(p["formatted_true"])
    n_wrapped += s.count('"raw":'); n_dates += len(re.findall(r'"fmt": "\d{4}-\d\d-\d\d"', s))
assert n_dates >= 150, n_dates
ed = overnight.as_formatted(PAIRS["JPM"]["formatted_false"])["calendarEvents"]["earnings"]["earningsDate"][0]
assert ed == {"raw": PAIRS["JPM"]["formatted_false"]["calendarEvents"]["earnings"]["earningsDate"][0], "fmt": PAIRS["JPM"]["formatted_true"]["calendarEvents"]["earnings"]["earningsDate"][0]["fmt"]}
assert overnight.as_formatted({"maxAge": 1, "regularMarketTime": 1798000000, "x": True, "o": {"raw": 0, "fmt": None, "longFmt": "0"}}) == \
    {"maxAge": 1, "regularMarketTime": 1798000000, "x": True, "o": {"raw": 0, "fmt": None, "longFmt": "0"}}        # голите при formatted=true и вече обвитите — без промяна
print(f"  ✓ 12 от 12 тикъра — еднакво ({n_wrapped} обвити числа, {n_dates} дати; датата = UTC датата, както fmt на Yahoo); JPM — {ed}")

print("── 3. парсерите — същият резултат от двата вида (РЕАЛНО) ──")
today = "2027-01-02"
same = {"earnings_fallback.entry": 0, "overnight.yahoo_earnings": 0, "overnight.yahoo_when": 0, "biotech.profile_from": 0, "robotics.refresh_caps": 0}
for t, p in PAIRS.items():
    a, b = p["formatted_true"], overnight.as_formatted(p["formatted_false"])
    assert ef.entry(a, today) == ef.entry(b, today), t
    same["earnings_fallback.entry"] += ef.entry(a, today) is not None
    q = (a.get("earnings") or {}).get("earningsChart", {}).get("quarterly") or []
    for row in q:
        sess = ((row.get("reportedDate") or {}).get("fmt"))
        if sess:
            assert overnight.yahoo_earnings(a, sess) == overnight.yahoo_earnings(b, sess), (t, sess)
            same["overnight.yahoo_earnings"] += bool(overnight.yahoo_earnings(a, sess))
    for x in ((a.get("calendarEvents") or {}).get("earnings") or {}).get("earningsDate") or []:
        assert overnight.yahoo_when(a, x["fmt"]) == overnight.yahoo_when(b, x["fmt"]), t
        same["overnight.yahoo_when"] += 1
    if "assetProfile" in a:
        assert biotech.profile_from(a, today) == biotech.profile_from(b, today), t
        same["biotech.profile_from"] += biotech.profile_from(a, today) is not None
    ba, bb = {}, {}
    robotics.refresh_caps(ba, [t], today, qs_fn=lambda _t: a, budget_sec=30)
    robotics.refresh_caps(bb, [t], today, qs_fn=lambda _t: b, budget_sec=30)
    assert ba == bb, t
    same["robotics.refresh_caps"] += bool(ba.get("caps"))
assert same["earnings_fallback.entry"] >= 10 and same["overnight.yahoo_earnings"] >= 10 and same["biotech.profile_from"] >= 10, same
print("  ✓", same)

print("── 4. fetch_quote_summary — отговорът с formatted=false излиза в стария вид; с 0 — както до 02.01 (РЕАЛЕН отговор, СИНТЕТИЧЕН get) ──")
ff = PAIRS["NFLX"]["formatted_false"]
got = overnight.fetch_quote_summary("NFLX", "price,calendarEvents", get=lambda u, params=None: {"quoteSummary": {"result": [ff], "error": None}})
assert got == overnight.as_formatted(ff) and ef.entry(got, today) == ef.entry(PAIRS["NFLX"]["formatted_true"], today)
config.YAHOO_QS_YF_FORMAT = 0
seen0 = []
got0 = overnight.fetch_quote_summary("NFLX", "price", get=lambda u, params=None: seen0.append(dict(params)) or {"quoteSummary": {"result": [ff]}})
assert got0 == ff and "formatted" not in seen0[-1]
config.YAHOO_QS_YF_FORMAT = 1
print("  ✓ NFLX: записът в кеша на отчетите — същият като от formatted=true; YAHOO_QS_YF_FORMAT = 0 — старата заявка, отговорът както е")

print("── 5. резервата за отчетите — спира след 20 поредни отказа (СИНТЕТИЧНИ откази, причината — дословно като в брифа от 30.12) ──")
WHY = "HTTP 401 (Unauthorized: Invalid Crumb)"
tk = [f"T{i:03d}" for i in range(254)]
asked = []
st = ef.refresh({"tickers": {}}, tk, today, qs_fn=lambda t: asked.append(t) or {}, budget_sec=600, why_fn=lambda t: WHY)
assert len(asked) == 20 and st["fetched"] == 0 and len(st["failed"]) == 20 and st["stopped"] == 234 and st["stop_why"] == WHY, {k: v for k, v in st.items() if k != "failed"}
txt = ef.error_text(st)
assert txt == "нито един тикър не се изтегли (HTTP 401 (Unauthorized: Invalid Crumb) — 20 от 20; след 20 поредни отказа — спряно, останалите 234 не са питани)", txt
print("  ✓", txt)
good = {"price": {"marketCap": {"raw": 3e12}, "longName": "X"}, "calendarEvents": {"earnings": {"earningsDate": [{"raw": 1800565200, "fmt": "2027-01-21"}]}}}   # СИНТЕТИЧНО
asked.clear()
st = ef.refresh({"tickers": {}}, tk[:60], today, qs_fn=lambda t: asked.append(t) or (good if len(asked) % 10 == 0 else {}), budget_sec=600, why_fn=lambda t: WHY)
assert len(asked) == 60 and "stopped" not in st and st["fetched"] == 6, st                 # отказите прекъсвани от успех — не спира
asked.clear()
st = ef.refresh({"tickers": {}}, tk[:60], today, qs_fn=lambda t: asked.append(t) or {}, budget_sec=600, why_fn=lambda t: "празен отговор")
assert len(asked) == 60 and "stopped" not in st                                              # не е отказ (HTTP 401 / 403 / 429) — не спира
config.EARNINGS_FALLBACK_STOP_AFTER = 0
asked.clear()
st = ef.refresh({"tickers": {}}, tk[:60], today, qs_fn=lambda t: asked.append(t) or {}, budget_sec=600, why_fn=lambda t: WHY)
assert len(asked) == 60 and "stopped" not in st                                              # 0 — както до 02.01
config.EARNINGS_FALLBACK_STOP_AFTER = 20
print("  ✓ успех между отказите / „празен отговор“ / EARNINGS_FALLBACK_STOP_AFTER = 0 — не спира")

print("── 6. crumb / cookie — никъде: нито в лога, нито в причината (СИНТЕТИЧНИ грешка и стойности) ──")
import contextlib, io, requests
SECRET = "Zq9SeCrEtCrumb7"                                                       # СИНТЕТИЧНО: не е истински crumb


class _Resp:
    status_code = 401

    def json(self):
        return {"finance": {"error": {"code": "Unauthorized", "description": f"Invalid Crumb crumb={SECRET}"}}}


def leaky(url, params=None):
    e = requests.exceptions.HTTPError(f"401 Client Error: Unauthorized for url: {url}?modules=price&formatted=false&crumb={SECRET}&cookie=A3={SECRET}")
    e.response = _Resp()
    raise e


buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    assert overnight.fetch_quote_summary("AAPL", "price", get=leaky) == {}
    st = ef.refresh({"tickers": {}}, ["AAPL"], today, qs_fn=lambda t: overnight.fetch_quote_summary(t, "price", get=leaky), budget_sec=60,
                    why_fn=lambda t: overnight.QS_FAIL.get(t))
log = buf.getvalue()
assert SECRET not in log and SECRET not in json.dumps(st, ensure_ascii=False) and SECRET not in overnight.QS_FAIL["AAPL"] and SECRET not in ef.error_text(st), log
assert "crumb=…" in log and overnight.QS_FAIL["AAPL"].startswith("HTTP 401 (Unauthorized: Invalid Crumb"), (log, overnight.QS_FAIL)
assert overnight.no_secrets("HTTP Error 401: Unauthorized") == "HTTP Error 401: Unauthorized"                 # грешката на curl_cffi — без адрес, без промяна
print("  ✓ лог:", log.strip().splitlines()[0][:150])
print("OK")

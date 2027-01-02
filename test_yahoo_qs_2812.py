"""
fixes-2812, т. 9 (24.12.2026): отчетите от Yahoo — HTTP 401 за 255 от 255. Заявката ни към quoteSummary — непълна спрямо тази на yfinance.
Нашата: params={"modules"} (+ crumb от сесията на yfinance). yfinance 1.7.0 (scrapers/quote.py, _fetch): modules, corsDomain, formatted=false, symbol, lang, region — през СЪЩАТА
сесия и със същия повторен опит с другата cookie стратегия (data.py, _make_request). В Actions .info на yfinance минава почти всеки ден (фундаментите: 14.12 — 5 от 5,
15.12 — 2 от 2, 21.12 — 3 от 3, 23.12 — 2 от 2 в 14:08 UTC), а нашата — почти никога (капитализациите на роботиката и профилите на биотеха — 0 записа; очакванията преди
отчета — 0 от 10 от 18.11; 24.12 — HTTP 401 за 255 от 255, последователно, не паралелно). Сега — същите параметри без formatted=false (парсерите ни четат {"raw", "fmt"};
сайтът на Yahoo праща formatted=true). Локално на 24.12 отговорът с двата вида параметри — еднакъв за 6 от 6 (AAPL, MU, JPM, CRSP, ABBN.SW, GRAL — модулите на брифа).
Причината на провала — и с текста на Yahoo („HTTP 401 (Unauthorized: Invalid Crumb)“): следващият бриф ще каже дали е отказ.
РЕАЛНО: tests/fixtures/yahoo_qs_401_2026-12-23.json (отговорът на Yahoo без crumb). СИНТЕТИЧНО: функцията get (записва параметрите), HTML тялото.
Без мрежа, без data/. Пускане: python test_yahoo_qs_2812.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import requests
import config
from src import overnight
config.YAHOO_QS_YF_FORMAT = 0                                                    # пакет 2, т. 5 (02.01.2027): тук — заявката от 24.12 (без formatted=false); новата — test_yahoo_qs_yf_0201.py

Q401 = json.loads((ROOT / "tests" / "fixtures" / "yahoo_qs_401_2026-12-23.json").read_text(encoding="utf-8"))
assert Q401["status"] == 401 and Q401["body"]["finance"]["error"] == {"code": "Unauthorized", "description": "Invalid Crumb"}

print("── 1. параметрите — като yfinance, без formatted=false ──")
seen = []
ok = {"quoteSummary": {"result": [{"price": {"regularMarketPrice": {"raw": 1.0, "fmt": "1.00"}}}], "error": None}}   # СИНТЕТИЧНО (формата — както в отговорите на брифа)
got = overnight.fetch_quote_summary("CRSP", "assetProfile,price", get=lambda u, params=None: seen.append((u, params)) or ok, fresh_crumb=lambda: None)
assert got == ok["quoteSummary"]["result"][0]
u, p = seen[-1]
assert u == "https://query2.finance.yahoo.com/v10/finance/quoteSummary/CRSP"
assert p == {"modules": "assetProfile,price", "corsDomain": "finance.yahoo.com", "symbol": "CRSP", "lang": "en-US", "region": "US"}, p
assert "formatted" not in p and "crumb" not in p                                     # crumb — от сесията на yfinance (ръчен crumb yfinance отказва)
config.YAHOO_QS_FULL_PARAMS = 0
overnight.fetch_quote_summary("CRSP", "price", get=lambda u, params=None: seen.append((u, params)) or ok, fresh_crumb=lambda: None)
assert seen[-1][1] == {"modules": "price"}                                         # както до 24.12
config.YAHOO_QS_FULL_PARAMS = 1
print("  ✓", p, "· с YAHOO_QS_FULL_PARAMS = 0 — само modules")

print("── 2. причината — с текста на Yahoo от тялото (РЕАЛНОТО тяло при 401) ──")


class _R:
    def __init__(self, status, body):
        self.status_code, self._b = status, body

    def json(self):
        if isinstance(self._b, str):
            raise ValueError("не е JSON")
        return self._b


def failing(status, body):
    def get(url, params=None):
        e = requests.exceptions.HTTPError(f"{status} Client Error: for url: {url}")
        e.response = _R(status, body)
        raise e
    return get


tries = []
assert overnight.fetch_quote_summary("AAPL", "price,calendarEvents", get=failing(401, Q401["body"]), fresh_crumb=lambda: tries.append(1)) == {}
assert overnight.QS_FAIL["AAPL"] == "HTTP 401 (Unauthorized: Invalid Crumb)" and tries == [1], (overnight.QS_FAIL["AAPL"], tries)
overnight.fetch_quote_summary("AAPL", "price", get=failing(429, "<html>Too Many Requests</html>"), fresh_crumb=lambda: None)
assert overnight.QS_FAIL["AAPL"] == "HTTP 429", overnight.QS_FAIL["AAPL"]            # СИНТЕТИЧНО: HTML — без тялото
overnight.fetch_quote_summary("AAPL", "price", get=lambda u, params=None: (_ for _ in ()).throw(ConnectionError("x")), fresh_crumb=lambda: None)
assert overnight.QS_FAIL["AAPL"] == "ConnectionError"
print("  ✓ „HTTP 401 (Unauthorized: Invalid Crumb)“; HTML тяло → „HTTP 429“; без отговор → „ConnectionError“; вторият опит — с нов crumb")
print("OK")

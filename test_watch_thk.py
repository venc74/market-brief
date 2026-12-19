"""
19.12.2026 (пакет 19.12, т. 0.1): THK (6481.T, Токио, JPY) в наблюдаваните — същата обработка като 6324.T; „THK“ е кратко име и го носят и други (галерия, одитори, колеж) →
думите до името (news_context в data/watch_list.json; watch_monitor.in_context) и страниците с котировка на Traders Union (is_foreign_page).

РЕАЛНО: tests/fixtures/watch_foreign_gnews_thk_2026-12-19.xml — Google News RSS „"THK" when:60d“ (19.12.2026, 16:06 UTC; 12 записа, нито един за компанията);
         tests/fixtures/watch_foreign_gnews_thk_2026-02.xml — „"THK" after:2026-02-10 before:2026-02-20“ (единственото заглавие за компанията за година назад);
         data/watch_list.json НЕ се чете — списъкът с думите е преписан тук от него.
СИНТЕТИЧНО (означено на реда): временният watch_list.json и подадените факти.
Без мрежа, без data/. Пускане: python test_watch_thk.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib, tempfile
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_watch_thk_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import watch_monitor as wm, insider_buying
import datetime as dt

FIX = ROOT / "tests" / "fixtures"
CTX = ["automation", "auto segment", "automotive", "linear", "motion", "actuator", "robot", "humanoid", "bearing", "ball screw", "semiconductor", "machine tool", "industrial", "seismic",
       "shares", "stock", "earnings", "profit", "forecast", "guidance", "dividend", "buyback", "stake", "activist", "tender", "Tokyo", "Japan", "Nikkei", "6481", "THK Co"]
fx = lambda n: (lambda url: (FIX / n).read_bytes())

print("── 1. обработката е като на 6324.T ──")
i = wm.foreign_info("6481.T")
assert (i["place"], i["currency"], i["close"]) == ("Токио", "JPY", "15:30") and i == {**wm.foreign_info("6324.T")}
print("  ✓ Токио, JPY, край 15:30")

print("── 2. новините: година назад — 1 заглавие за компанията от 6 с „THK“ ──")
now12, now02 = dt.datetime(2026, 12, 19, 16, 10, tzinfo=dt.timezone.utc).timestamp(), dt.datetime(2026, 2, 20, tzinfo=dt.timezone.utc).timestamp()
raw12 = wm._gnews_news("6481.T", 24 * 60, {"THK"}, fetch=fx("watch_foreign_gnews_thk_2026-12-19.xml"), now=now12)
assert sorted(n["title"][:24] for n in raw12) == sorted(["'Of Such a Kind. To Pain", "After KPMG's exit, THK p", "THK Unveils Renewed Iden"]), [n["title"] for n in raw12]      # без „Stock Price Today | …“
assert [n for n in raw12 if wm.in_context(n["title"], CTX)] == []
raw02 = wm._gnews_news("6481.T", 24 * 12, {"THK"}, fetch=fx("watch_foreign_gnews_thk_2026-02.xml"), now=now02)
assert [n["title"] for n in raw02 if wm.in_context(n["title"], CTX)] == ["THK Exits Auto Segment As Losses Reshape Focus On Core Automation"]
assert wm.is_foreign_page("THK Co., Ltd. Stock Price Today | 6481/JPY Live Chart & News") and not wm.is_foreign_page("THK Exits Auto Segment As Losses Reshape Focus On Core Automation")
assert wm.in_context("каквото и да е", None) and not wm.in_context("THK Jain College Strengthens Academic Excellence and Skill Development Initiatives", CTX)     # РЕАЛНО заглавие (27.05.2026, Education Times)
print("  ✓ галерията, одиторите, колежът и страницата с котировка — вън; „THK Exits Auto Segment …“ — вътре")

print("── 3. collect: думите важат само за THK (СИНТЕТИЧНО: списъкът и фактите) ──")
wl = config.DATA_DIR / "watch_list.json"
wl.write_text(json.dumps({"tickers": ["6324.T", "6481.T"], "names": {"6324.T": "Harmonic Drive Systems Inc.", "6481.T": "THK Co., Ltd."},
                          "news_keys": {"6324.T": ["Harmonic Drive"], "6481.T": ["THK"]}, "news_context": {"6481.T": CTX}}, ensure_ascii=False), encoding="utf-8")
wm._LIST_PATH = wl
assert wm.load_news_context() == {"6481.T": CTX} and wm.load_watch_list() == [] and wm.load_watch_list(include_foreign=True) == ["6324.T", "6481.T"]
wm._recent_news = lambda t, h, k: []
wm._gnews_news = lambda t, h, k, **kw: ([dict(n) for n in raw12] + [dict(n) for n in raw02]) if t == "6481.T" else [{"title": "Harmonic Drive opens a plant", "publisher": "x", "when": "2026-12-19T10:00:00+00:00"}]
insider_buying.fetch_insider_transactions = lambda ts: (_ for _ in ()).throw(AssertionError("Form 4 за чужда акция"))
R = {r["ticker"]: r for r in wm.collect(facts_fn=lambda ts: {}, window_hours=24)}
assert [n["title"] for n in R["6481.T"]["news"]] == ["THK Exits Auto Segment As Losses Reshape Focus On Core Automation"] and len(R["6324.T"]["news"]) == 1
wl.write_text("{повреден", encoding="utf-8")
assert wm.load_news_context() == {}
print("  ✓ THK — 1 заглавие от 4; Harmonic Drive — без условие; повреден файл → {}")
# 19.12.2026 (пакет 19.12) — РЕАЛНО: две страници, минали на живия ред на 6324.T на 19.12 (Google News)
assert wm.is_foreign_page("Harmonic Drive Systems Inc. (K3R.HM) recent insider transactions") and wm.is_foreign_page("Harmonic Drive Systems Inc. Analyst Insights, Price Targets & Recommendations")
assert not wm.is_foreign_page("Harmonic Drive Systems raises forecast on humanoid orders")          # СИНТЕТИЧНО
print("\nВсички проверки минаха.")

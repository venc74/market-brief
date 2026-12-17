"""
10.12.2026 (пакет 10.12, т. 0): наблюдаваните — махнати AI (C3.ai), CRBG, SIRI; добавени KLAR (Klarna) и TYL (Tyler Technologies).
0.2 — KLAR е сравнително нова на борсата (NYSE от 09.2025): 52-седм. показатели само при ≥ config.WATCH_52W_MIN_BARS собствени бара и от последните 252 — върхът от дните на
листването ($47.22) не влиза; съпоставянето на новините по име — без чужди статии (реалните фийдове на Yahoo по тикър).
0.3 — „AI“ като махнат тикър не оставя следа: проверката на превода получаваше тикърите на наблюдаваните (news_aggregator → translate.known_names(extra_tickers)) — с „AI“
вътре всяко „AI“ в заглавие трябваше да остане в превода („ИИ“ → „несъответствие“); в историята 20.11–10.12 това не е свалило нито един превод (41 от 49 заглавия с „AI“
приети, 0 пропуснати заради него — моделът пазеше „AI“), но след махането „AI“ вече не е тикър.

РЕАЛНО: tests/fixtures/klar_daily_2026-12-10.json — дневните бари на KLAR от Yahoo (10.12.2026, 315 бара от 11.09.2025);
         tests/fixtures/watch_klar_tyl_2026-12-10.json — RSS на Yahoo по тикър за KLAR (19 статии) и TYL (20), и 12-те заглавия с „AI“ от пазарния пул на 10.12 (от 140).
СИНТЕТИЧНО (означено на реда): преводът „ИИ …“ в т. 3; рамката на дните преди листването (празни, както при общото теглене със SPY).
Без мрежа, без data/. Пускане: python test_watch_klar_tyl.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib, re
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import pandas as pd
import feedparser
import config, tempfile
_tmp = tempfile.TemporaryDirectory(prefix="mb_watch_klar_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"; config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import watch_monitor as wm, news_aggregator as na, translate
translate._KNOWN_CACHE.clear()                                               # без data/universe.json — само тикърите на наблюдаваните

KB = json.loads((ROOT / "tests" / "fixtures" / "klar_daily_2026-12-10.json").read_text(encoding="utf-8"))["bars"]
FX = json.loads((ROOT / "tests" / "fixtures" / "watch_klar_tyl_2026-12-10.json").read_text(encoding="utf-8"))
NEW = {"DOCU": "DocuSign, Inc.", "ACN": "Accenture plc", "HONA": "Honeywell Aerospace Inc.", "ANT": "Anthropic, PBC", "KLAR": "Klarna Group plc",
       "TYL": "Tyler Technologies, Inc."}                                       # списъкът от 10.12 (data/watch_list.json — тестът не чете data/)
OLD = {"AI": "C3.ai, Inc.", "CRBG": "Corebridge Financial, Inc.", "DOCU": "DocuSign, Inc.", "ACN": "Accenture plc", "SIRI": "Sirius XM Holdings Inc.",
       "HONA": "Honeywell Aerospace Inc.", "ANT": "Anthropic, PBC"}               # списъкът до 10.12

print("── 1. РЕАЛНО: KLAR — 315 бара от 11.09.2025; 52-седм. връх от последните 252, без дните на листването ──")
idx = pd.to_datetime([b["date"] for b in KB])
H, L, C = (pd.Series([b[k] for b in KB], index=idx) for k in ("h", "l", "c"))
assert len(KB) == 315 and KB[0]["date"] == "2025-09-11" and max(H.iloc[:5]) > 47
full = pd.date_range("2024-12-10", "2026-12-10", freq="B")                     # СИНТЕТИЧНО: рамката — дните преди листването са празни (както с SPY в общото теглене)
r = wm.range_facts(H.reindex(full), L.reindex(full), C.reindex(full))
assert "listed_since" not in r and r["high_52w"] == 33.1 and r["off_high_pct"] == round((15.32 / 33.1 - 1) * 100, 1), r
assert H.iloc[-252:].idxmax().date().isoformat() == "2026-01-12" and len(KB) >= config.WATCH_52W_MIN_BARS
print(f"  ✓ върхът $33.10 (12.01.2026), {r['off_high_pct']}% под него; върхът от листването $47.22 — извън 252-те сесии")

print("── 2. РЕАЛНО: новините по име — фийдовете на Yahoo за KLAR и TYL ──")
want = {"KLAR": 10, "TYL": 15}       # 17.12.2026 (Г2): 16 → 15 — пресрелийзът на CHAMP („… working in partnership with Tyler Technologies“) е чужд
for t in ("KLAR", "TYL"):
    keys = wm.company_keys(NEW[t], [v for k, v in NEW.items() if k != t])
    assert keys == {"Klarna"} if t == "KLAR" else keys == {"Tyler"}, keys
    feed = feedparser.parse(FX["rss"][t].encode("utf-8"))
    acc, rej = [], []
    for e in feed.entries:
        title, summ = e.get("title") or "", re.sub(r"<[^>]+>", "", e.get("summary") or "")
        (acc if wm.about_company(t, keys, title, summ) else rej).append((title, summ))
    word = r"\bKlarna\b|\bKLAR\b" if t == "KLAR" else r"\bTyler\b|\bTYL\b"
    assert len(acc) == want[t] and all(re.search(word, a + " " + s) for a, s in acc), (t, len(acc))
    assert not any(re.search(word, a) for a, _ in rej), [a for a, _ in rej if re.search(word, a)]      # нищо за компанията не е изпуснато по заглавие
    print(f"  ✓ {t}: {len(acc)} от {len(feed.entries)} приети — всичките за компанията; отхвърлени: {', '.join(a[:38] for a, _ in rej[:3])} …")

print("── 3. 0.3: „AI“ — нито приоритет, нито тикър за проверката на превода ──")
pool_ai = FX["pool_ai"]
assert len(pool_ai) == 12 and all(re.search(r"\bAI\b", x) for x in pool_ai)
m_old = na.priority_matchers([{"ticker": t, "name": n} for t, n in OLD.items()])
m_new = na.priority_matchers([{"ticker": t, "name": n} for t, n in NEW.items()])
assert not any(na.priority_hits(x, m_old) for x in pool_ai) and not any(na.priority_hits(x, m_new) for x in pool_ai)      # двубуквеният тикър и преди не хващаше думата
assert "AI" in {t for t, _ in m_old} and "AI" not in {t for t, _ in m_new} and {"KLAR", "TYL"} <= {t for t, _ in m_new}
k_old = translate.known_names(extra_tickers=[t for t, _ in m_old])
k_new = translate.known_names(extra_tickers=[t for t, _ in m_new])
assert "AI" in k_old[0] and "AI" not in k_new[0]
orig = pool_ai[0]                                                               # РЕАЛНО: „Lost entry-level jobs from AI could cost U.S. economy $11 billion per year, report says“
bg = "Изгубените работни места за начинаещи заради ИИ може да струват на икономиката на САЩ 11 млрд. долара годишно, сочи доклад"     # СИНТЕТИЧНО: преводът
assert "AI" in translate.problems(orig, bg, known=k_old) and "AI" not in translate.problems(orig, bg, known=k_new), translate.problems(orig, bg, known=k_new)
print(f"  ✓ 12 реални заглавия с „AI“: 0 попадения и преди, и сега; „AI“ вече не е тикър за превода („ИИ“ се приема)")

print("\n✅ test_watch_klar_tyl: всичко мина")

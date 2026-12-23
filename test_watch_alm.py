"""
23.12.2026 (пакет 28.12, Б1): ALM — Almonty Industries (Nasdaq, USD) в наблюдаваните; новините — по „Almonty“, не по голото „ALM“.
РЕАЛНО: tests/fixtures/watch_alm_2026-12-23.json — Google News („"Almonty"“ и „"ALM" -Almonty“, 7 дни) и Yahoo RSS по ALM, свалени на 23.12.2026.
Пускане: python test_watch_alm.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
from src import watch_monitor as wm

FX = json.loads((ROOT / "tests" / "fixtures" / "watch_alm_2026-12-23.json").read_text(encoding="utf-8"))
import config
# data/watch_list.json НЕ се чете — записите за ALM са преписани тук от него (СИНТЕТИЧНО: временният файл)
WL = {"tickers": ["KLAR", "BLSH", "6324.T", "2049.TW", "6481.T", "ALM"], "names": {"ALM": "Almonty Industries Inc."},
      "news_keys": {"6324.T": ["Harmonic Drive"], "2049.TW": ["HIWIN"], "6481.T": ["THK"], "ALM": ["Almonty"]}}

print("── 0. Списъкът: ALM, ключът „Almonty“; само американската котировка; само ALM е „по името“ ──")
assert str(config.DATA_DIR) != str(ROOT / "data")
config.DATA_DIR.mkdir(parents=True, exist_ok=True)
(config.DATA_DIR / "watch_list.json").write_text(json.dumps(WL, ensure_ascii=False), encoding="utf-8")
assert wm.load_news_keys()["ALM"] == ["Almonty"] and "ALM" in wm.load_watch_list() and "ALM" in wm.load_watch_list(include_foreign=True)
assert wm.name_only_tickers(wm.load_news_keys()) == {"ALM"}                          # чуждите (6324.T …) — по своя път
assert not any(t.startswith(("AII", "ALM.")) for t in WL["tickers"])                 # без TSX (AII.TO) и ASX
print("  ✓")

print("── 1. РЕАЛНО: голото „ALM“ — Seiser Alm, ALM Automotive, Almirall (VIE:ALM), Alliance Mining (TSXV:ALM) ──")
keys = {"Almonty"}
wm.NAME_ONLY.clear()
before = [x["title"] for x in FX["gnews_bare_alm"] if wm.about_company("ALM", keys, x["title"])]
wm.NAME_ONLY.update({"ALM"})
after = [x["title"] for x in FX["gnews_bare_alm"] if wm.about_company("ALM", keys, x["title"])]
assert len(before) >= 5 and any("ALM Automotive" in t for t in before), before          # без правилото — чужди „ALM“
assert after == [], after                                                             # и „Alamogordo … (ALM)“ — „(ALM)“ без борсата не стига
print(f"    без правилото: {len(before)} от {len(FX['gnews_bare_alm'])} заглавия минаваха; с него: {len(after)} — {after[:3]}")

print("── 2. РЕАЛНО: „Almonty“ — минава (Google News и Yahoo RSS) ──")
ok_g = [x["title"] for x in FX["gnews_almonty"] if wm.about_company("ALM", keys, x["title"])]
ok_y = [x["title"] for x in FX["yahoo_alm"] if wm.about_company("ALM", keys, x["title"], x.get("summary") or "")]
has = lambda x: "almonty" in (x["title"] + " " + (x.get("summary") or "")[:20]).lower()
assert all(x["title"] in ok_y for x in FX["yahoo_alm"] if has(x)), [x["title"] for x in FX["yahoo_alm"] if has(x) and x["title"] not in ok_y]
assert not any(x["title"] in ok_y for x in FX["yahoo_alm"] if "ALM, BNPQY" in (x.get("summary") or ""))     # Zacks: голо „ALM“ в списък — вън
assert len(ok_g) >= 0.8 * len(FX["gnews_almonty"]), len(ok_g)
assert wm.about_company("ALM", keys, "Almonty Industries advances 10% (NASDAQ: ALM)") in ("symbol", "name")
print(f"    Google News {len(ok_g)} от {len(FX['gnews_almonty'])}, Yahoo {len(ok_y)} от {len(FX['yahoo_alm'])}")

print("── 3. Другите тикъри — без промяна (голият тикър от 3+ букви остава) ──")
assert wm.about_company("KLAR", {"Klarna"}, "KLAR shares jump after results") == "ticker"
wm.NAME_ONLY.clear()
print("OK")

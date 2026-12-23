"""
23.12.2026 (пакет 28.12, В5): новите имена и груповото движение на темата „Биотехнологии“ — като роботиката, с праговете, измерени за сектора.

РЕАЛНО: tests/fixtures/biotech_day_changes_2026.json — дневните промени от Yahoo (23.12) за кошницата и SPY за 07.01.2026 (задействане нагоре), 02.06.2026 (надолу),
        18.12.2026 (няма) и задействанията за 249 сесии (24.12.2025–21.12.2026), сметнати с biotech.move; tests/fixtures/biotech_profiles_2026-12-23.json — размерът;
        tests/fixtures/biotech_news_2026-12-23.json, biotech_sec_names_2026-12-23.json — новите имена от събитията в 7-те дни.
СИНТЕТИЧНО (означено): дните с броя на заглавията в new_names.
Без мрежа, без data/. Пускане: python test_biotech_names_move_2812.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib, tempfile, datetime as dt, collections
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_bio_move_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import biotech as bt, news_aggregator as na

FX = ROOT / "tests" / "fixtures"
prof = json.loads((FX / "biotech_profiles_2026-12-23.json").read_text(encoding="utf-8"))["profiles"]
dc = json.loads((FX / "biotech_day_changes_2026.json").read_text(encoding="utf-8"))
basket = sorted(t for t, p in prof.items() if p.get("src") and not bt.exclusion(p) and not bt.size_cut(t, p))

print("── груповото движение на сесията (РЕАЛНИ дни) ──")
assert (config.BIOTECH_MOVE_DAY_MIN_NAMES, config.BIOTECH_MOVE_DAY_MIN_PCT, config.BIOTECH_MOVE_DAY_MIN_SHARE) == (5, 5.0, 0.30)
res = {}
for d, ch in dc["days"].items():
    res[d] = bt.move(ch, basket, ch.get("SPY"), d, prof, {})
    print(f"  {d}: {res[d]['text'] or 'няма'}"[:170], f"· с цена {res[d]['n']} от {res[d]['of']}")
assert res["2026-01-07"]["sign"] == 1 and res["2026-01-07"]["text"].startswith("Движение на предишната сесия: Биотехнологии — ") and "на 07.01" in res["2026-01-07"]["text"]
assert res["2026-06-02"]["sign"] == -1 and res["2026-12-18"]["text"] is None
assert "≥ 30% от кошницата на ≥ 5% в една посока, и спрямо SPY" in res["2026-01-07"]["rule"]
h = dc["hits_249"]
c = collections.Counter(s for _, s, _ in h)
print(f"  за 249 сесии (24.12.2025–21.12.2026): {len(h)} пъти — нагоре {c[1]}, надолу {c[-1]}")
assert len(h) == 11 and c[1] == 7 and c[-1] == 4
# праговете за размер: под $1 / под $100 млн / извънборсов — вън от движението (СИНТЕТИЧНО: цена под $1 за пет от движещите се)
ups = [t for t, v in sorted(dc["days"]["2026-01-07"].items(), key=lambda x: -x[1]) if t in basket][:60]
m = bt.move(dc["days"]["2026-01-07"], basket, dc["days"]["2026-01-07"]["SPY"], "2026-01-07", prof, {t: 0.5 for t in ups})
assert m["text"] is None and len(m["cut"]) == 60 and m["cut"][0].endswith("(под $1 ($0.50))"), m["cut"][:2]

print("── новите имена (СИНТЕТИЧНИ дни; правилото) ──")
assert (config.BIOTECH_NAME_MIN, config.BIOTECH_NAME_DAYS, config.BIOTECH_NAME_PUBLISHERS, config.BIOTECH_NAME_MIN_DAYS) == (4, 14, 3, 2)
days = {"2026-12-20": {"ABCL": {"p": ["Fierce Biotech", "BioSpace"], "n": 2, "h": "AbCellera …", "name": "AbCellera"}},
        "2026-12-22": {"ABCL": {"p": ["Endpoints News"], "n": 2, "h": "AbCellera …", "name": "AbCellera"},
                       "WVE": {"p": ["A", "B", "C"], "n": 5, "h": "Wave …", "name": "Wave Life Sciences"}}}
nn = bt.new_names(days, dt.date(2026, 12, 23), known=set())
assert [x["ticker"] for x in nn] == ["ABCL"], nn                     # WVE — един ден; ABCL — 4 заглавия, 3 издателя, 2 дни
assert bt.new_names(days, dt.date(2026, 12, 23), known={"ABCL"}) == [] and bt.new_names(days, dt.date(2027, 1, 30), known=set()) == []

print("── новите имена от 7-те дни (РЕАЛНО 16–23.12) ──")
news = json.loads((FX / "biotech_news_2026-12-23.json").read_text(encoding="utf-8"))
sec = json.loads((FX / "biotech_sec_names_2026-12-23.json").read_text(encoding="utf-8"))["map"]
rows = [dict(r, feed=True) for v in news["feeds"].values() for r in v] + [dict(r, query=k) for k, g in news["google"].items() for d, v in g.items() for r in v]
entries = [{"ticker": t, "name": p.get("name") or t} for t, p in prof.items()] + bt.sec_biotech(sec)
seen, ue = set(), []
for e in entries:
    if e["ticker"] not in seen and e["ticker"] not in {v for v in config.BIOTECH_BIG_PHARMA.values() if v}:
        seen.add(e["ticker"]); ue.append(e)
M = na.priority_matchers(ue)
state = {}
for d in sorted({(r.get("published") or "")[:10] for r in rows}):
    if "2026-12-16" <= d <= "2026-12-22":
        drows = [r for r in bt._uniq(rows) if (r.get("published") or "")[:10] == d]
        state[d] = bt.day_names(bt.events(drows, M, prof, {}, set(basket), strong=set(basket))["rows"])
nn = bt.new_names(state, dt.date(2026, 12, 23), known=set(basket))
print("  извън кошницата, по правилото:", [(x["ticker"], x["n"], x["publishers"], x["days"]) for x in nn] or "няма")
print("  (историята е 7 дни — 250 сесии новини назад няма без масово теглене от Google; честотата — след натрупване в data/biotech_news.json)")
assert all(x["ticker"] not in basket for x in nn)
print("OK")

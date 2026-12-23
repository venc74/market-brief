"""
23.12.2026 (пакет 28.12, А2): плочката „BTC · цената на парите“ — три карти като в термометъра (money_tile.cards): BTC · Фед / 2-годишна · Разликата.
Съдържанието не се променя: числата и думите са тези от lines / main_lines (build), само разпределени по картите; сива рамка, без цвят.
РЕАЛНО: tests/fixtures/money_tile_2026-12-22.json (BTC-USD Yahoo, FRED EFFR / DGS2 / DFEDTARL / DFEDTARU — 22.12) и плочката от брифа на 23.12
(data/2026-12-23.json → преписана тук: стар запис без "effr" / "dgs2"). СИНТЕТИЧНО (означено): по-късен час / ден за остарялото, липсващ източник.
Пускане: python test_money_cards_2812.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, re, io, copy, pathlib, contextlib, datetime as dt
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
from src import money_tile as mt, render

FX = json.loads((ROOT / "tests" / "fixtures" / "money_tile_2026-12-22.json").read_text(encoding="utf-8"))
RATES = {k: FX[k] for k in ("effr", "dgs2", "lower", "upper")}
NOW, TODAY = dt.datetime(2026, 12, 22, 19, 35, tzinfo=dt.timezone.utc), dt.date(2026, 12, 22)
btc, wk = mt.btc_change(FX["btc_bars"]), mt.btc_weekly(FX["btc_daily"], TODAY)

print("── 1. РЕАЛНО 22.12: трите карти — същите числа и думи като main_lines ──")
t = mt.build(btc, RATES, weekly=wk, now_utc=NOW, today=TODAY)
c = mt.cards(t)
assert [x["name"] for x in c] == ["BTC", "Фед / 2-годишна", "Разликата (ефективна − 2-годишна)"]
assert [x["value"] for x in c] == ["$45,242", "4.14% / 4.81%", "−0.67 п.п."], [x["value"] for x in c]
assert c[0]["facts"] == ["+1.1% за 24 ч", "под 30-седмичната средна, падаща"] and c[1]["facts"] == [] and c[2]["facts"] == ["за 20 сесии: +0.21, мести я Фед"], c
assert t["main_lines"] == ["BTC $45,242 · +1.1% · под 30-седмичната средна, падаща", "Фед 4.14% · 2-годишна 4.81% · разлика −0.67", "За 20 сесии: +0.21, мести я Фед"]   # без промяна
assert sum(len(x["audit"]) for x in c) == len(t["lines"]) and all(l in t["lines"] for x in c for l in x["audit"])   # всеки ред на одита — в точно една карта
print("  ✓ " + " | ".join(f"{x['name']}: {x['value']}" for x in c))

print("── 2. РЕАЛНО 23.12: стар запис (без effr / dgs2) — стойностите от spread ──")
OLD = {"lines": ["BTC $47,173 · за 24 ч +5.3% (Yahoo, 23.12 07:00 Берлин)",
                 "BTC седмично: затваряне $46,406 (неделя 20.12 UTC) — под 30-седмичната средна $68,795; за 4 седмици средната −5.3% (от $72,619) — падаща (Yahoo, дневни бари)",
                 "Лихвата на Fed: 4.00–4.25% (FRED DFEDTARL / DFEDTARU, 22.12) · ефективна 4.14% (FRED EFFR, 21.12)", "2-годишна доходност: 4.86% (FRED DGS2, 21.12)",
                 "Разликата (ефективна − 2-годишна): −0.72 п.п. към 21.12 · за 20 сесии (от 20.11): +0.03 п.п. — местят я и двете (Fed +0.26, 2-годишна +0.23)"],
       "btc": {"price": 47173.05078125, "time_utc": "2026-12-23T06:00Z", "chg24_pct": 5.28},
       "weekly": {"week_date": "2026-12-20", "pos": "below", "slope": "falling"},
       "spread": {"date": "2026-12-21", "effr": 4.14, "dgs2": 4.86, "value": -0.72, "window": 20, "d_value": 0.03, "mover": "both"}, "missing": [], "stale": []}
c = mt.cards(OLD)
assert [x["value"] for x in c] == ["$47,173", "4.14% / 4.86%", "−0.72 п.п."] and c[2]["facts"] == ["за 20 сесии: +0.03, местят я и двете"], c
print("  ✓ " + " | ".join(x["value"] for x in c))

print("── 3. СИНТЕТИЧНО: остаряло (по-късен ден) — датата като кратък ред; липсващ източник — „не се изтегли“ ──")
late = mt.cards(mt.build(btc, RATES, weekly=mt.btc_weekly(FX["btc_daily"], dt.date(2026, 12, 28)), now_utc=dt.datetime(2026, 12, 23, 9, 0, tzinfo=dt.timezone.utc), today=dt.date(2026, 12, 28)))
assert late[0]["facts"][0] == "към 22.12 20:00" and late[0]["facts"][-1].endswith("(към 20.12)"), late[0]
assert late[1]["facts"] == ["Фед към 18.12", "2-годишна към 18.12"] and late[2]["facts"][0] == "към 18.12", late
miss = mt.cards(mt.build({}, RATES, weekly={}, now_utc=NOW, today=TODAY))
assert miss[0]["value"] == "—" and miss[0]["facts"] == ["не се изтегли"] and miss[1]["value"] == "4.14% / 4.81%"
no2y = mt.cards(mt.build(btc, {**RATES, "dgs2": []}, weekly=wk, now_utc=NOW, today=TODAY))
assert no2y[1]["value"] == "4.14% / —" and no2y[1]["facts"] == ["2-годишна — не се изтегли"] and no2y[2]["value"] == "—" and no2y[2]["facts"] == ["не се изчисли"], no2y
assert mt.cards({}) == [] and mt.cards({"hide": True}) == []
print("  ✓ " + " | ".join(late[0]["facts"] + late[1]["facts"]))

print("── 4. страницата: три t-card карти, сива рамка (без green / yellow / red), на главната — свито „обяснение“; на телефон — една под друга ──")
B = json.loads((ROOT / "tests" / "fixtures" / "brief_2026-10-19.json").read_text(encoding="utf-8"))
br = copy.deepcopy(B); br["money_tile"] = t; br["date"] = "2026-12-22"
assert "/scratchpad/" in str(config.DOCS_DIR) or str(ROOT / "docs") != str(config.DOCS_DIR)
with contextlib.redirect_stdout(io.StringIO()):
    audit = render.render_dashboard(br, publish=False)
main = (config.DOCS_DIR / "index.html").read_text(encoding="utf-8")
for page, is_main in ((main, True), (audit, False)):
    blk = page[page.index('class="money-tile"'):page.index("какво измерва" if is_main else "Проверката назад", page.index('class="money-tile"'))]
    assert blk.count('class="t-card money-card"') == 3 and not re.search(r"t-card[^\"]*\b(green|yellow|red)\b", blk)
    assert (blk.count('<details class="t-exp"><summary>обяснение</summary>') == 3) == is_main
assert ".money-cards { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr))" in main and "@media (max-width: 640px) { .money-cards { grid-template-columns: 1fr; } }" in main
print("  ✓ главната и одитът")

print("── 5. паднала подредба → старият вид (редовете), не празно ──")
orig = mt.cards
mt.cards = lambda *_a, **_k: 1 / 0
try:
    with contextlib.redirect_stdout(io.StringIO()):
        audit2 = render.render_dashboard(br, publish=False)
finally:
    mt.cards = orig
assert 'class="t-card money-card"' not in audit2 and t["lines"][0].split(" (")[0] in audit2
print("OK")

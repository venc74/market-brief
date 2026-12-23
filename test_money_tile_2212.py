"""
22.12.2026 (пакет 22.12, Ж — решение на Венци): неутралната плочка най-горе в „Крипто“ — BTC (цена, промяна за 24 ч), лихвата на Fed (диапазон и ефективна),
2-годишната, разликата „ефективна − 2-годишна“ и кой я мести за 20 сесии; седмичното затваряне спрямо 30-седмичната средна и наклонът ѝ за 4 седмици.
Без цвят, без режим, без „следи за …“; резултатът от проверката — едно изречение в „какво измерва“ (на главната — свито). Главната — три кратки реда без
източници и дати (дата само при остаряла стойност); одитът — с източниците и датите. Липсващ източник → „не се изтегли“ на реда му.

РЕАЛНО: tests/fixtures/money_tile_2026-12-22.json — часовите и дневните бари на BTC-USD (Yahoo, 22.12); EFFR и 2-годишната — H.15, целевият диапазон — NY Fed
         (свалени на 22.12 за проверката Ж; същите серии като FRED EFFR / DGS2 / DFEDTARL / DFEDTARU); tests/fixtures/brief_2026-10-19.json — рамката на страницата.
СИНТЕТИЧНО (означено на реда): липсващите източници в т. 3, fred_fn в т. 4 и по-късният час / ден за остарелите стойности в т. 6.
Без мрежа. Пускане: python test_money_tile_2212.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при пускане директно
import sys, json, pathlib, copy, io, contextlib, re, tempfile, html as _h, datetime as dt
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_money_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"; config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import money_tile as mt, render, recompute
sys.path.insert(0, str(ROOT / "tools"))
import page_text

FX = json.loads((ROOT / "tests" / "fixtures" / "money_tile_2026-12-22.json").read_text(encoding="utf-8"))
B = json.loads((ROOT / "tests" / "fixtures" / "brief_2026-10-19.json").read_text(encoding="utf-8"))
RATES = {k: FX[k] for k in ("effr", "dgs2", "lower", "upper")}
NOW, TODAY = dt.datetime(2026, 12, 22, 19, 35, tzinfo=dt.timezone.utc), dt.date(2026, 12, 22)
WK = mt.btc_weekly(FX["btc_daily"], TODAY)
flat = lambda s: re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", s)))

print("── 1. РЕАЛНО 22.12: числата и редовете ──")
btc = mt.btc_change(FX["btc_bars"])
assert btc["price"] == 45241.83 and btc["time_utc"] == "2026-12-22T19:00Z" and btc["base_time_utc"] == "2026-12-21T19:00Z", btc
assert WK["week_date"] == "2026-12-20" and round(WK["sma"]) == 68795 and WK["pos"] == "below" and WK["slope"] == "falling" and WK["slope_pct"] == -5.27, WK
t = mt.build(btc, RATES, weekly=WK, now_utc=NOW, today=TODAY)
assert t["main_lines"] == [
    "BTC $45,242 · +1.1% · под 30-седмичната средна, падаща",
    "Фед 4.14% · 2-годишна 4.81% · разлика −0.67",
    "За 20 сесии: +0.21, мести я Фед",
], t["main_lines"]
assert t["lines"] == [
    "BTC $45,242 · за 24 ч +1.1% (Yahoo, 22.12 20:00 Берлин)",
    "BTC седмично: затваряне $46,406 (неделя 20.12 UTC) — под 30-седмичната средна $68,795; за 4 седмици средната −5.3% (от $72,619) — падаща (Yahoo, дневни бари)",
    "Лихвата на Fed: 4.00–4.25% (FRED DFEDTARL / DFEDTARU, 21.12) · ефективна 4.14% (FRED EFFR, 18.12)",
    "2-годишна доходност: 4.81% (FRED DGS2, 18.12)",
    "Разликата (ефективна − 2-годишна): −0.67 п.п. към 18.12 · за 20 сесии (от 19.11): +0.21 п.п. — мести я Fed (Fed +0.26, 2-годишна +0.05)",
], t["lines"]
assert t["spread"]["mover"] == "fed" and not t["missing"] and not t["stale"]
for l in t["lines"] + t["main_lines"] + [t["note"], t["check"]]:                                     # неутрална: без режим, без „следи“, без оценка
    assert not re.search(r"(?i)следи|режим|НАВАКСВА|ОМЕКВА|ЗАТЯГАНЕ|ОБЛЕКЧЕНИЕ|купи|продай|сигнал за", l.replace("не намери надежден сигнал", "")), l
print("  ✓ главната: " + " | ".join(t["main_lines"]))

print("── 2. кой я мести — правилото (РЕАЛНИТЕ серии, отрязани) ──")
cut = lambda s, d: [x for x in s if x[0] <= d]
s1 = mt.spread(cut(FX["effr"], "2026-12-07"), cut(FX["dgs2"], "2026-12-07"))       # преди вдигането (ефективната 3.89 → 4.14 на 10.12)
assert (s1["d_effr"], s1["d_dgs2"], s1["mover"]) == (0.01, 0.33, "2y"), s1
s0 = mt.spread(cut(FX["effr"], "2026-11-20"), cut(FX["dgs2"], "2026-11-20"))
t0 = mt.build(btc, {k: cut(v, "2026-11-20") for k, v in RATES.items()}, now_utc=NOW, today=dt.date(2026, 11, 23))
assert s0["mover"] == "flat" and "почти без промяна" in t0["lines"][-1] and t0["main_lines"][-1].endswith(", почти без промяна"), (s0, t0["main_lines"])
print(f"  ✓ към 07.12: Fed {s1['d_effr']:+.2f}, 2-годишна {s1['d_dgs2']:+.2f} → мести я 2-годишната; към 20.11 — почти без промяна; към 18.12 — мести я Fed (+0.26)")

print("── 3. липсващ източник — редът казва „не се изтегли“ (СИНТЕТИЧНО: празни входове) ──")
a = mt.build({}, RATES, now_utc=NOW, today=TODAY)
assert a["lines"][0] == "BTC — цената не се изтегли (Yahoo)" and a["missing"] == ["BTC"] and len(a["lines"]) == 4 and a["main_lines"][0] == "BTC — не се изтегли"
b = mt.build(btc, {}, weekly=WK, now_utc=NOW, today=TODAY)
assert b["missing"] == ["Fed", "2Y"] and "Лихвата на Fed — не се изтегли (FRED)" in b["lines"] and not any("Разликата" in l for l in b["lines"])
assert b["main_lines"][1] == "Фед — не се изтегли · 2-годишна — не се изтегли" and len(b["main_lines"]) == 2
w = mt.build(btc, RATES, now_utc=NOW, today=TODAY)                                     # без седмичните бари — редът казва защо, главната е без средната
assert "30-седмичната средна не се изчисли" in w["lines"][1] and w["main_lines"][0] == "BTC $45,242 · +1.1%"
assert mt.build({}, {})["hide"] is True
print("  ✓")

print("── 4. fetch_rates — паднала серия не чупи останалите (СИНТЕТИЧНО fred_fn) ──")
def fred(sid, days):
    if sid == "DGS2":
        raise TimeoutError("FRED")
    return RATES[{"EFFR": "effr", "DFEDTARL": "lower", "DFEDTARU": "upper"}[sid]]
with contextlib.redirect_stdout(io.StringIO()):
    r = mt.fetch_rates(fred)
assert r["dgs2"] == [] and r["effr"] == FX["effr"]
assert "money_tile" in recompute.KEEP_STEPS and "money_tile" in recompute.KEEP_KEYS                 # в 15:05 — сутрешната (като крипто новините)
print("  ✓")

print("── 5. страницата: най-горе в „Крипто“; на главната обяснението е свито; в имейла — нищо ──")
br = copy.deepcopy(B)
br["money_tile"] = t
br["date"] = "2026-12-22"
with contextlib.redirect_stdout(io.StringIO()):
    audit = render.render_dashboard(br, publish=False)
    mail = render.render_email(br)
main = (config.DOCS_DIR / "index.html").read_text(encoding="utf-8")
CARDS = mt.cards(t)                                                                     # 23.12.2026 (пакет 28.12, А2): главната — картите (името, числото, кратките редове)
for page, want in ((audit, t["lines"]), (main, [x for c in CARDS for x in [c["name"], c["value"], *c["facts"]]])):
    txt = flat(page)
    i = txt.index("Крипто · последните")
    assert all(txt.index(l, i) < i + 1200 for l in want), "плочката — веднага под заглавието на „Крипто“"
    assert config.MONEY_TILE_CHECK_TEXT in txt
_vis = re.sub(r"<details class=\"t-exp\">.*?</details>", " ", main, flags=re.S)        # 23.12.2026 (А2): редовете с източниците — в свитото „обяснение“ на картата
assert not any(x in flat(_vis).split("Крипто · последните")[1].split("какво измерва")[0] for x in ("FRED", "Yahoo", "DGS2", "EFFR", "18.12"))   # главната — без източници и дати във видимото
miss = page_text.missing_numbers(main, audit)
assert not miss, miss                                                                   # всяко число от главната е и в одита
_tile = lambda page: page[page.index('class="money-tile"'):page.index("Проверката назад", page.index('class="money-tile"')) + 20]   # 23.12.2026 (А2): картите са вложени div-ове
m = _tile(main)
assert '<details class="mp-how"><summary>какво измерва</summary>' in m and m.index("какво измерва") < m.index("Проверката назад")
assert "money-tile" not in mail and "Разликата (ефективна" not in flat(mail)
assert not re.search(r"(?i)color:var\(--(green|red|yellow)\)", _tile(audit)) and not re.search(r't-card (green|red|yellow)', _tile(main) + _tile(audit))
print("  ✓ одитът и главната — плочката под „Крипто“; главната без източници; всяко число от главната е в одита; изречението — в „какво измерва“; имейлът — без нея")

print("── 6. остаряла стойност — датата се появява на главната (СИНТЕТИЧНО: по-късен час / ден) ──")
late = mt.build(btc, RATES, weekly=mt.btc_weekly(FX["btc_daily"], dt.date(2026, 12, 28)), now_utc=dt.datetime(2026, 12, 23, 9, 0, tzinfo=dt.timezone.utc), today=dt.date(2026, 12, 28))
assert late["main_lines"][0].startswith("BTC $45,242 (към 22.12 20:00) · +1.1%") and late["main_lines"][0].endswith("падаща (към 20.12)"), late["main_lines"]
assert late["main_lines"][1] == "Фед 4.14% (към 18.12) · 2-годишна 4.81% (към 18.12) · разлика −0.67 (към 18.12)", late["main_lines"]
assert set(late["stale"]) == {"BTC", "BTC седмично", "Fed", "2Y"}
print("  ✓ " + " | ".join(late["main_lines"][:2]))
print("ВСИЧКО МИНА")

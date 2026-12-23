"""
20.12.2026 (пакет 20.12): главната страница (docs/index.html) — само сигналът; src/main_page.py + templates/main/. Правилото за здравето на данните: наред → нищо; счупено → кратко
предупреждение до мястото, което засяга. Имейлите (07:30 и 15:05) — от същите данни.

РЕАЛНО: tests/fixtures/page_before_split_2026-11-23 / 12-01 / 12-16 / 12-18.json.gz — публикуваните брифове и каретата в 15:05. СИНТЕТИЧНО (означено на място): ключът на BLS по дати,
стар тикър, който днес пробива, непълен скенер, излезли данни, нова тема, емисия и 8-K т. 4.02, паднала част.
Пускане: python test_main_page.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — без мрежа и без тайни и при „python test_x.py“
import sys, io, re, copy, gzip, json, pathlib, tempfile, contextlib, datetime as dt, html as htmllib
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT)); sys.path.insert(1, str(ROOT / "tools"))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_main_")
config.DOCS_DIR, config.DATA_DIR = pathlib.Path(_tmp.name) / "docs", pathlib.Path(_tmp.name) / "data"
config.DOCS_DIR.mkdir(); config.DATA_DIR.mkdir()
import page_text
from src import main_page as mp, preopen, render

B, P = {}, {}
for d in ("2026-11-23", "2026-12-01", "2026-12-16", "2026-12-18"):
    _f = json.loads(gzip.decompress((ROOT / "tests" / "fixtures" / f"page_before_split_{d}.json.gz").read_bytes()))
    B[d], P[d] = _f["brief"], _f["preopen"]
flat = lambda h: re.sub(r"\s+", " ", htmllib.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"(?s)<(script|style)\b.*?</\1>", " ", h)))).strip()


def day(d: str, box: bool = True) -> dict:
    return {**copy.deepcopy(B[d]), **({"preopen": copy.deepcopy(P[d])} if box else {})}


def main(b: dict) -> str:
    with contextlib.redirect_stdout(io.StringIO()):
        render.render_dashboard(b, publish=False, as_of=dt.date.fromisoformat(str(b["date"])[:10]), generated=("07:43", "CET"))
    return (config.DOCS_DIR / "index.html").read_text(encoding="utf-8")


def build(b: dict) -> dict:
    with contextlib.redirect_stdout(io.StringIO()):
        return mp.for_template(b)


H = {d: main(day(d)) for d in B}
T = {d: flat(h) for d, h in H.items()}

print("── 1. шапката: режимът и една редица причини ──")
parts = lambda b: [x["text"] for x in mp.header(b)["parts"]]
assert parts(B["2026-12-18"]) == ["SPY под 50DMA ✗", "кредитен override ✗", "distribution days червени ✗"]
assert parts(B["2026-11-23"]) == ["4 червени уреда ✗", "SPY под 50DMA ✗", "VIX override ✗", "кредитен override ✗", "distribution days червени ✗"]
assert parts(B["2026-12-16"])[0] == "SPY — без данни"                                                     # застоял бар — „без данни“, не „под“; 23.12 (А3): без ✗ — не е проверено
assert mp.header(B["2026-11-23"])["change"] == "Defensive → Cash от предишния бриф (20.11)"
for d, t in T.items():
    assert "Запас до смяна" not in t and "хистерезис" not in t.lower() and "Кредитен override: скок" not in t, d
print("  ✓ «" + " · ".join(parts(B["2026-12-18"])) + "»; без запаса, хистерезиса и праговете")

print("── 2. движение на деня — само когато има група ──")
assert build(day("2026-12-16"))["moves"] == ["Движение на деня: Semiconductor Materials & Equipment — 5 от 9 имена (ONTO +7.1%, KLAC +6.3%, FORM +6.2%, TER +5.9%, LRCX +5.6%)"]
assert "Движение на" not in T["2026-12-18"] and "няма група над праговете" not in T["2026-12-18"] and "≥ 5 имена" not in T["2026-12-16"]
print("  ✓ 16.12 — един ред; 18.12 — нищо")

print("── 3. нощта: движението първо, един ред фючърси ──")
assert "MU −6.9% след отчета · EPS $39.93 срещу $38.44 · приходи $63.61 млрд" in T["2026-12-18"] and "S&P −0.55% · Nasdaq −1.07% · долар −0.18%" in T["2026-12-18"]   # 22.12.2026 (Е1): като одита — „$63.61 млрд“
night = T["2026-12-18"][T["2026-12-18"].index("MU −6.9%"):T["2026-12-18"].index("Топ теми")]
assert not any(x in night for x in ("10Y", "ZN", "Yahoo", "UTC", "Източник", "договор", "премаркетът започва"))
print("  ✓ без 10Y, ZN, часове и източници")

print("── 4. темите ──")
th = build(day("2026-12-18"))["themes"]
assert th["top"][0] == {"label": "Epstein–Trump–Congress", "headline": "Congress overrides Trump’s Epstein bill veto", "n": 4, "new": False} and len(th["more"]) == 4
assert "— Congress overrides Trump’s Epstein bill veto · 4 изд." in T["2026-12-18"]
sec = T["2026-12-18"][T["2026-12-18"].index("Топ теми"):T["2026-12-18"].index("Преди отварянето (")]
assert not any(x in sec for x in (" - Reuters", "първа страница", "след сутринта", "заглавия:", "От кода, без AI"))
b = day("2026-12-18")                                                                                     # СИНТЕТИЧНО: в 15:05 излиза нова тема, а старата остава
b["preopen"]["news"] = {**(b["preopen"].get("news") or {}), "themes": [{**b["top_themes"][0], "new_theme": True}, {**b["top_themes"][1], "key": "Нова", "names": ["Нова"], "new_theme": True}]}
assert [(x["label"], x["new"]) for x in mp.themes(b)["top"]][:2] == [("Epstein–Trump–Congress", False), ("Нова", True)]
assert not any(x["new"] for x in mp.themes(day("2026-12-18", box=False))["top"])
print("  ✓ етикет, заглавие без „- Reuters“, „4 изд.“; „ново“ — само в 15:05 и само за тема, която сутринта я е нямало")

print("── 5. карето в 15:05 ──")
ev = [(e["ticker"], e["text"]) for e in build(day("2026-12-16"))["preopen"]["events"]]
assert ev == [("ANT", "+3.4% — премаркет $133.61 · наблюдаван"), ("AVGO", "+3.6% — премаркет $362.54 · 2.8% от S&P 500")], ev
assert [(x["ticker"], x["what"]) for x in P["2026-12-16"]["levels"]] == [("WTS", "книга buy-stop"), ("GILD", "книга GLB по Уиш"), ("YUM", "книга GLB по Уиш")]     # РЕАЛНО: книгите — само в одита
with contextlib.redirect_stdout(io.StringIO()):
    main(day("2026-12-16"))
au = flat((config.DOCS_DIR / "audit.html").read_text(encoding="utf-8"))
bx = T["2026-12-16"][T["2026-12-16"].index("Преди отварянето ("):T["2026-12-16"].index("Пазарен термометър")]
assert not any(x in bx for x in ("WTS", "GILD", "YUM", "книга", "под линията", "под стопа")), bx
assert all(x in au for x in ("под стопа $347.00", "под линията $157.29", "под линията $170.14", "книга GLB по Уиш"))
assert [(e["ticker"], e["text"]) for e in mp.events(P["2026-11-23"])][0] == ("WMG", "над нивото $33.17 — премаркет $33.26 · Чака пробив")     # РЕАЛНО: картата — да, „книга buy-stop“ до нея — не
pt = lambda px, prev: {"pm_price": px, "prev_close": prev, "session": "2026-12-15", "pm_last_ny": "09:00", "pm_volume": None}              # СИНТЕТИЧНО: днешните карти
cards = preopen.today_cards({"action": [{"ticker": "AAA", "plan": {"stop_loss": 98.5}}], "glb_candidates": [{"ticker": "DDD"}, {"ticker": "AAA"}]}, [{"ticker": "BBB"}], [{"ticker": "CCC"}])
assert {t: (c["what"], c["stop"]) for t, c in cards.items()} == {"AAA": ("купува се днес", 98.5), "BBB": ("Чака пробив", None), "CCC": ("Kullamägi", None), "DDD": ("GLB", None)}
cg = preopen.card_gaps({"AAA": pt(98.0, 100.0), "BBB": pt(104.0, 100.0), "CCC": pt(101.0, 100.0), "DDD": pt(90.0, 100.0), "ZZZ": pt(50.0, 100.0)}, cards, skip={"DDD"})
assert [(e["ticker"], e["text"], e["bad"]) for e in mp.events({"cards": cg, "held": [{"ticker": "ZZZ", "gap_pct": -50.0, "pm_price": 50.0}]})] == [
    ("AAA", "под стопа $98.50 (−2.0%) — премаркет $98.00 · купува се днес", True), ("BBB", "+4.0% — премаркет $104.00 · Чака пробив", False)], cg      # ZZZ — само в книга; CCC — под ±3%; DDD — наблюдаван
only = {"date": "2026-11-19", "gaps": [], "watch": [], "levels": [{"ticker": "COST", "what": "книга GLB по Уиш", "kind": "под линията", "level": 1.0, "pm_price": 0.9}], "held": [{"ticker": "ZZZ"}]}
assert not preopen.has_news(only) and preopen.has_news({**only, "cards": cg}) and preopen.email_subject({**only, "cards": cg}) == "Преди отварянето · 19.11 — 2 карти" and preopen.email_subject(only) == "Преди отварянето · 19.11"
assert not any(x in bx for x in ("Премаркет за", "Без премаркет", "M&A", "Фючърси", "Нищо за отбелязване", "Второ теглене", "Ню Йорк")), bx
assert "Данни днес" in bx and "15:15" in bx                                                               # часът — Берлин
q = copy.deepcopy(P["2026-12-18"])                                                                        # СИНТЕТИЧНО: тихо каре без събития и данни
for k in ("levels", "watch", "held", "cards", "gaps", "ep_morning"):
    q[k] = []
q["market"] = {**(q.get("market") or {}), "mega": []}; q["econ_today"] = {"released": [], "upcoming": []}
t = flat(main({**day("2026-12-18", False), "preopen": q}))
assert "Преди отварянето (15:05) Баланс на сметката" in t                                              # веднага след заглавието — скритият панел за размера, после термометърът
r = {"released": [{"event": "CPI", "actual": "-0.1%", "consensus": "-0.1%", "unit": "м/м"}, {"event": "Retail Sales", "actual": None}],
     "upcoming": [{"event": "ISM", "time_berlin": "16:00", "consensus": "55.0"}, {"event": "ISM", "time_berlin": "16:00", "consensus": None}]}          # СИНТЕТИЧНО
dd = mp.data_today({"econ_today": r})
assert dd["rows"] == [{"name": "CPI", "text": "−0.1% м/м срещу −0.1% м/м", "out": True}, {"name": "ISM", "time": "16:00", "text": "консенсус 55.0", "out": False}], dd
assert dd["warn"] == ["Retail Sales — излязло, числото още не е налично при източника"]          # 23.12.2026 (пакет 23.12-б, т. 2): без бележка за грешка — закъснение
assert mp.events({}, {"from": "Defensive", "to": "Cash"})[0] == {"ticker": "", "text": "Режимът е сменен: Defensive → Cash", "bad": True}
assert mp.box({"ok": True, "coverage": {"partial": True, "with_pm": 300, "requested": 918}})["warn"] == ["непълен премаркет: 300 от 918 тикъра"]
late = build(day("2026-12-16"))["late"]
assert len(late["by"]["ANT"]) == 2 and all(" - Reuters" not in x["title"] for x in late["by"]["ANT"])
w = T["2026-12-16"][T["2026-12-16"].index("Наблюдавани тикъри"):T["2026-12-16"].index("Секторна карта")]
assert "след 15:05" in w and late["by"]["ANT"][0]["title"] in w
print("  ✓ събития (наблюдавани, днешни карти, големите имена; книгите — само в одита) и данни; тихо → само заглавието; новите заглавия — под ANT в „Наблюдавани“ с „след 15:05“")

print("── 6. термометърът ──")
h = H["2026-12-18"][H["2026-12-18"].index("<body"):]; s = h[h.index("Пазарен термометър"):]; s = s[:s.index("Значими новини")]
assert s.count('<details class="t-exp"') >= 12 and "open" not in re.findall(r'<details class="t-exp"[^>]*>', s)[0]
out = flat(re.sub(r"(?s)<details.*?</details>", " ", s))
assert "Put/Call" not in s and not any(x in out for x in ("WTI", "Злато", "Мед", "Trimmed", "перцентил"))
assert "SPY тренд 719" in out and "VIX 20.4" in out and "SOFR − IORB (финансиране) +3.0 б.п." in out and "Fed Net Liquidity $5 815 млрд" in out, out[:600]   # 22.12.2026 (Е1): „+3.0 б.п.“ — като одита
assert mp.thermo(B["2026-12-16"]) == ["без данни днес: SPY тренд, IEI/HYG"] and mp.thermo(B["2026-12-18"]) == []
print("  ✓ име, число, цвят; обясненията — свити; Put/Call и суровините ги няма; уред без данни — кратко предупреждение")

print("── 7. календарът ──")
c = build(day("2026-12-18"))["calendar"]
assert [(x["dm"], x["missing"]) for x in c["days"]] == [("18.12", "отчетите не се изтеглиха"), ("21.12", "не се изтегли"), ("22.12", "отчетите не се изтеглиха"), ("23.12", "не се изтегли"),
                                                       ("24.12", "не се изтегли")], [(x["dm"], x["missing"]) for x in c["days"]]
assert [x["today"] for x in c["days"]] == [True, False, False, False, False] and "NYSE — съкратена сесия, затваря в 19:00 Берлин" in c["days"][4]["lines"]
k = T["2026-12-18"][T["2026-12-18"].index("Календар на седмицата"):T["2026-12-18"].index("Сплитове")]
assert "16:00 · Michigan Consumer Sentiment — консенсус 55.8" in k and not any(x in k for x in ("няма данни", "Източник:", "ForexFactory", "Не е в календара", "BLS ключ", "Ню Йорк")), k
K = {**B["2026-12-18"], "bls_key": {"state": "valid"}}                                                     # СИНТЕТИЧНО: състоянието на ключа по дати
from src import econ_actuals
real = econ_actuals.key_line
try:
    econ_actuals.key_line = lambda b: {"state": b["bls_key"]["state"], "text": "BLS ключ: " + b["bls_key"]["state"]}
    assert mp.bls_key(K) is None and mp.bls_key(K, dt.date(2027, 11, 6)) is None
    assert mp.bls_key(K, dt.date(2027, 11, 7)) == "BLS ключ: изтича около 07.12.2027 — поднови регистрацията"
    assert mp.bls_key(K, dt.date(2027, 12, 8)) == "BLS ключ: регистрацията изтече около 07.12.2027"
    assert mp.bls_key({**K, "bls_key": {"state": "invalid"}}) == "BLS ключ: invalid" and mp.bls_key({**K, "bls_key": {"state": "missing"}}) == "BLS ключ: missing"
finally:
    econ_actuals.key_line = real
print("  ✓ днешният ден, „не се изтегли“ на реда на деня, часовете — Берлин; ключът — само невалиден, липсващ или до 30 дни преди края")

print("── 8. скенерите ──")
def tiles(b, s): return [(x["ticker"], x["label"], x["trend"]) for x in build(b)["scan"][s]["tiles"]]
assert all(not tiles(B["2026-12-18"], s) for s in mp.SCANNERS)                                             # без ново — само заглавието
i = T["2026-12-18"].index("CANSLIM", T["2026-12-18"].index("Секторна карта"))
quiet = T["2026-12-18"][i:T["2026-12-18"].index("Исторически архив")]
assert not any(x in quiet for x in ("Няма нови предложения", "кешът също е позиция", "Излязоха", "Отпаднаха", "проверени", "Track Record", "Buy-stop кандидати", "GLB по Уиш", "M&A", "Измерване")), quiet[:900]
assert tiles(B["2026-12-01"], "canslim") == [("OMC", "нов днес · купува се днес", "Тренд без ръст")] and tiles(B["2026-12-01"], "qm") == [("EW", "нов днес · чака пробив", None)]
b = day("2026-12-18", False)                                                                              # СИНТЕТИЧНО: стар тикър от радара днес пробива
old = {"ticker": "EXPD", "label": "от 14.12 — днес пробив", "status": "пробив", "tier": "CANSLIM", "level": "аларма над $209.40"}
real = render.novelty_ctx
try:
    render.novelty_ctx = lambda x: {"canslim": {"tiles": [old, {**old, "ticker": "REGN", "label": "от 10.12 — днес близо до вход", "status": "близо до вход"}]}}
    assert [x[0] for x in tiles(b, "canslim")] == ["EXPD"] and tiles(b, "canslim")[0][1].startswith("от 14.12, пробива днес")       # пробив — да; само „близо до вход“ — не
finally:
    render.novelty_ctx = real
r, tr = mp.radar(B["2026-12-18"]), mp.trend(B["2026-12-18"])
assert len(r) == 3 and set(r[0]) == {"ticker", "company", "price", "vs_pivot", "reason"} and r[0]["reason"] == "широк стоп · 24.8%" and len(tr) == 3 and tr[0]["reason"] == "EPS от отчета +22% г/г — под 25%"
for d in B:
    assert not any("книга" in x["reason"] or "позиция" in x["reason"] for x in mp.radar(B[d])), d           # без състоянието в книгите
    sec = T[d][T[d].index("CANSLIM", T[d].index("Секторна карта")):T[d].index("Пробиви по Kullamägi (Breakout)")]
    assert "На радара (" in sec and "Тренд без ръст (" in sec, d
pb = {**B["2026-12-18"], "screener_status": {"ok": True, "with_history": 312, "universe": 915}}             # СИНТЕТИЧНО
assert mp.scan_warnings(pb)["canslim"] == ["непълен: проверени 312 от 915"] and not any(mp.scan_warnings(B["2026-12-18"]).values())
assert mp.scan_warnings(B["2026-12-16"])["qm"] == ["по бара от 14.12 — Yahoo не даде 15.12"]
un = {k: v for k, v in copy.deepcopy(B["2026-12-01"]).items() if k != "novelty"}                            # СИНТЕТИЧНО: стъпката „Нови днес“ е паднала → всички карти, с предупреждение
assert build(un)["scan"]["unknown"] and len(tiles(un, "canslim")) >= len(tiles(B["2026-12-01"], "canslim")) and "не се знае кое е ново днес" in flat(main(un))
f = mp.flags({"offering_warnings": {"AAA": "⚠ емисия на акции на 17.12 — 424B5"}}, {"ticker": "AAA", "earnings_warning": {"text": "⚠ Отчет на 28.12 (след 5 сесии)."},
                                                                                    "filings_8k": [{"accepted_et": "2026-12-17 16:09", "items": ["4.02"]}]})      # СИНТЕТИЧНО
assert f["warn"] == ["емисия на акции на 17.12 — 424B5", "Отчет на 28.12 (след 5 сесии)."] and f["red"][0].startswith("⚠ 8-K т. 4.02")
print("  ✓ без ново — само заглавията; нов тикър и стар, който пробива — карта; радарът и „Тренд без ръст“ — 4 колони; непълен скенер и неизвестно „ново“ — предупреждение")

print("── 9. здравето на данните: до мястото, без общ банер; паднала част не сваля страницата ──")
w = mp.warnings({"data_warnings": [{"source": "fred", "message": "FRED: 2 серии не се изтеглиха — показани са предишните"}, {"source": "health:x", "message": "книгите"},
                                   {"source": "нещо ново", "message": "непознат източник падна"}]})              # СИНТЕТИЧНО
assert w["thermo"] and w["top"] == ["непознат източник падна"] and "книгите" not in json.dumps(w, ensure_ascii=False)
real = mp.radar
try:
    mp.radar = lambda b: 1 / 0                                                                            # СИНТЕТИЧНО
    x = build(B["2026-12-18"])
    assert x["radar"] == [] and "част от секцията не се подреди — виж одита" in x["warn"]["canslim"] and x["calendar"]["days"]
finally:
    mp.radar = real
assert "Проблем с данните" not in T["2026-11-23"] and "Значими новини: няма днес" in T["2026-11-23"]
print("  ✓ FRED → термометърът; здравната проверка → само одитът; непознат източник → най-горе")

print("── 10. имейлите — от главната ──")
with contextlib.redirect_stdout(io.StringIO()):
    am, pm = flat(render.render_email(day("2026-12-01", False))), flat(preopen.email_html(P["2026-12-16"]))
assert "OMC · Omnicom Group" in am and "купува се днес" in am and "SPY под 50DMA ✗" in am and "Запас" not in am and "Track Record" not in am and "одит" in am
assert "ANT" in pm and "AVGO" in pm and not any(x in pm for x in ("WTS", "GILD", "под линията", "книга")) and "Премаркет за" not in pm and "Без премаркет" not in pm
for d in B:                                                                                               # имейлът казва същите карти като страницата
    with contextlib.redirect_stdout(io.StringIO()):
        e = flat(render.render_email(day(d, False)))
    assert all(x["ticker"] in e for s in mp.SCANNERS for x in build(day(d, False))["scan"][s]["tiles"]), d
print("  ✓ 07:30 и 15:05 — същите събития и карти; без подробностите")
print("\n✅ test_main_page: всичко мина")

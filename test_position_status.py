"""
04.12.2026 (пакет 30.11–04.12, Б6): статусът „в позиция“ — ясно вход ли е или чакане; „Излязоха от вчера“ обяснява и преминаването в позиция.
LIVN 01.12 (Kullamägi): плочката „от 24.11 — днес в позиция“ с „ниво на пробива $95.80 · +1.3% до нивото“ — входът в книгата е на 30.11 @ $95.60, а $95.80 е новото ниво (не вход);
02.12 — редът „+1.4% до нивото“. CANSLIM: 18 от 95 реда в „Излязоха от вчера“ (13.10–04.12) са тикъри с позиция в buy-stop / Action книгата, а причината беше само филтърът
(CROX 02.12 — „база с дълбочина 35.1% (над 35%)“, в позиция от 27.11).

РЕАЛНО: tests/fixtures/position_status_2026-12.json — картите на LIVN от брифовете 24.11–02.12, записът ѝ в книгата qm_breakout, brief["watchlist_exits"] от всички 39 брифа и
         записите с реален вход на buy-stop и Action книгите (tracker-ът след 15:05 на 04.12); tests/fixtures/brief_2026-10-19.json — рамката на страницата.
СИНТЕТИЧНО (означено на реда): рамката на страницата с датата на брифа, brief["novelty"] на рамката, повреденият вход в т. 4.
Пускане: python test_position_status.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib, tempfile, io, contextlib, re, html as _h
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_position_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
config.BACKTEST_FILE = config.DATA_DIR / "backtest_tracker.json"
from src import novelty, render, backtest, watchlist_exits as wx

FX = json.loads((ROOT / "tests" / "fixtures" / "position_status_2026-12.json").read_text(encoding="utf-8"))
B19 = json.loads((ROOT / "tests" / "fixtures" / "brief_2026-10-19.json").read_text(encoding="utf-8"))
CARDS, REC = FX["qm_cards"], FX["qm_record_LIVN"]
flat = lambda s: re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", s)))
assert sorted(CARDS) == ["2026-11-24", "2026-11-25", "2026-11-27", "2026-11-30", "2026-12-01", "2026-12-02"]
assert CARDS["2026-12-01"]["novelty"]["label"] == "от 24.11 — днес в позиция"                                     # РЕАЛНО: така излезе на 01.12
assert (REC["fill_date"], REC["fill_price"], REC["stop_loss"], REC["status"]) == ("2026-11-30", 95.6, 93.48, "open")

print("── 1. „Нови днес“: етикетът — денят и цената на входа, не „днес“ ──")
def labels():
    out = {}
    for d in sorted(CARDS):
        hist = [(x, novelty.statuses({"qm_breakout": [CARDS[x]]})) for x in sorted(CARDS) if x < d][::-1]
        out[d] = novelty.classify(d, novelty.statuses({"qm_breakout": [CARDS[d]]}), hist)["qm"]["items"]["LIVN"]
    return out
L = labels()
assert L["2026-12-01"]["label"] == "от 24.11 — в позиция от 30.11 @ $95.60" and L["2026-12-01"]["fill"] == {"date": "2026-11-30", "price": 95.6}
assert L["2026-11-25"]["label"] == "от 24.11 — днес близо до вход" and L["2026-11-24"]["label"] == "нов днес"             # без позиция — както досега
assert [d for d in L if L[d]["label"] and "позиция" in L[d]["label"]] == ["2026-12-01"] and L["2026-12-02"]["label"] is None
print(f"  ✓ 01.12: «{L['2026-12-01']['label']}» (до 04.12: «от 24.11 — днес в позиция»); 25.11 — «от 24.11 — днес близо до вход» — непроменено")

print("── 2. плочката и редът: в позиция — входът, стопът на позицията, затварянето спрямо входа; новото ниво — „не е нов вход“ ──")
backtest._save_tracker({"LIVN_2026-11-24_qm": copy.deepcopy(REC)})
c01 = copy.deepcopy(CARDS["2026-12-01"])
c01.pop("book_open")
assert backtest.qm_open_marks([c01], "2026-12-01") == 1
assert c01["book_open"] == {**CARDS["2026-12-01"]["book_open"], "stop": 93.48}                                     # същото като в брифа + стопът на позицията
c01["novelty"] = L["2026-12-01"]
t = render.novelty_tile("qm", c01)
assert (t["level"], t["stop"], t["dist"], t["levels"]) == ("в позиция от 30.11 @ $95.60 (книгата qm_breakout)", "$93.48 (на позицията)", "-1.0% от входа", None), t
assert t["note"] == "новото ниво $95.80 (+1.3%) не е нов вход — книгата не прави втори запис, докато този е отворен"
old = render.novelty_tile("qm", {**CARDS["2026-12-01"], "book_open": None})                                       # картата без записа — както беше
assert old["level"] == "ниво на пробива $95.80" and old["dist"] == "+1.3% до нивото" and not old.get("note")
c02 = copy.deepcopy(CARDS["2026-12-02"])
c02["novelty"] = {**novelty.statuses({"qm_breakout": [c02]})["qm"]["LIVN"], "first_seen": "2026-11-24"}
r = render.novelty_row("qm", c02, "2026-12-02")
assert r["dist"] == "в позиция от 30.11 @ $95.60 · +0.2% от входа · новото ниво не е вход" and r["valid"] == "—", r
assert render.novelty_row("qm", {**CARDS["2026-11-30"], "novelty": {"dist": 0.34, "first_seen": "2026-11-24"}}, "2026-11-30")["dist"] == "+0.3% до нивото"
print(f"  ✓ 01.12: «{t['level']}» · стоп {t['stop']} · {t['dist']}; без размер; 02.12 ред: «{r['dist']}»")

print("── 3. страницата и имейлът (СИНТЕТИЧНО: рамката от 19.10 с РЕАЛНИТЕ карти на LIVN) ──")
def page(card, day, nov):
    b = copy.deepcopy(B19)
    b["date"] = day
    b["qm_breakout"] = [card]
    b["novelty"] = nov                                                                                              # СИНТЕТИЧНО: само LIVN
    with contextlib.redirect_stdout(io.StringIO()):
        return flat(render.render_dashboard(b, publish=False)), render.render_email(copy.deepcopy(b))
nov = {s: {"new": [], "old": [], "dropped": []} for s in novelty.SCREENERS}
nov["qm"]["new"] = ["LIVN"]
txt, mail = page(c01, "2026-12-01", nov)
i = txt.find("Пробиви по Kullamägi")
sec = txt[i:txt.find("Ако вземеш всички", i)]
assert "от 24.11 — в позиция от 30.11 @ $95.60" in sec and "днес в позиция" not in sec
assert "Ниво / аларма в позиция от 30.11 @ $95.60 (книгата qm_breakout)" in sec and "Разстояние -1.0% от входа" in sec
assert "новото ниво $95.80 (+1.3%) не е нов вход" in sec
assert "В позиция от 30.11 @ $95.60 (-1.0% от входа)" in sec and "Стоп на позицията $93.48." in sec and "Вход над $95.80" not in sec
assert "Пробив в първия 5-мин. бар" not in sec                                                                     # указанието за входа — не за позиция
assert "вход над $95.80" not in flat(mail) and "ниво на пробива $95.80" not in flat(mail)               # 20.12.2026: в позиция не е нова карта
c25 = copy.deepcopy(CARDS["2026-11-25"])                                                                            # РЕАЛНО 25.11: в книгата, без вход — както досега
txt25, mail25 = page(c25, "2026-11-25", nov)
assert "Вход над $95.40" in txt25 and "в книгата · чака пробив (от 24.11)" in txt25 and "LIVN" not in flat(mail25)                      # 20.12.2026: стара карта без промяна — не е в имейла
print("  ✓ плочката, пълната карта (без „Вход над“, без указанието и размера) и имейлът; 25.11 (чака пробив) — „Вход над $95.40“, както досега")

print("── 4. „Излязоха от вчера“: преминаването в позиция ──")
before = sum(1 for x in FX["exits"].values() for r in x["rows"] if "позиция" in r["reason"])
marked, rows = 0, {}
for d, info in FX["exits"].items():
    i_ = copy.deepcopy(info)
    marked += wx.mark_positions(i_, FX["book_records"], d)
    rows.update({(d, r["ticker"]): r for r in i_["rows"]})
assert (len(FX["exits"]), len(rows), before, marked) == (39, 95, 0, 18), (len(FX["exits"]), len(rows), before, marked)
assert rows[("2026-12-02", "CROX")]["reason"] == "в позиция от 27.11 @ $161.88 (buy-stop книгата) — позицията остава · картата излезе: база с дълбочина 35.1% (над 35%)"
assert rows[("2026-10-14", "ANET")]["reason"].startswith("позицията от 09.10 @ $215.38 (buy-stop книгата) е затворена на 13.10 (стоп) · картата излезе: цената е 5.3% под pivot")
assert rows[("2026-11-06", "WST")]["reason"].startswith("в позиция от 04.11 @ $416.46 (книгата Action) — позицията остава · картата излезе:")
assert rows[("2026-11-06", "WST")]["position"]["book"] == "action"
assert rows[("2026-11-02", "ZBRA")]["position"]["resolution_date"] == "2026-10-30"                                  # затворена след предишния бриф (30.10)
assert rows[("2026-11-03", "AMG")]["position"]["resolution_date"] is None                                           # изходът (04.11) е след брифа от 03.11 — тогава още жива
assert sum(1 for r in rows.values() if not r.get("position")) == 77
assert wx.mark_positions(None, FX["book_records"], "2026-12-04") == 0 and wx.mark_positions({"rows": [{"ticker": 5}]}, [{"bad": 1}], "2026-12-04") == 0   # СИНТЕТИЧНО
b = copy.deepcopy(B19)
b["date"] = "2026-12-02"
b["watchlist_exits"] = {"from": "2026-12-01", "rows": [rows[("2026-12-02", "CROX")]]}
with contextlib.redirect_stdout(io.StringIO()):
    tx = flat(render.render_dashboard(b, publish=False))
assert "Излязоха от предишния бриф (01.12): CROX : в позиция от 27.11 @ $161.88 (buy-stop книгата) — позицията остава · картата излезе: база с дълбочина 35.1%" in tx.replace("CROX:", "CROX :")
src = (ROOT / "src" / "main.py").read_text(encoding="utf-8")
assert "watchlist_exits.mark_positions(wl_exits, backtest.book_records(backtest.CATEGORY_BUYSTOP) + backtest.book_records(backtest.CATEGORY_ACTION), today)" in src
print(f"  ✓ 13.10–04.12: {marked} от 95 реда — с позицията (до 04.12: {before}); CROX 02.12 — «{rows[('2026-12-02', 'CROX')]['reason'][:95]}…»")
print("\n✅ test_position_status: всичко мина")

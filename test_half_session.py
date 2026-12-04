"""
04.12.2026 (пакет 30.11–04.12, Б2): съкратената сесия (27.11, до 13:00 Ню Йорк) изкривява обемните съотношения — CROX 0.36×, USFD 0.24× при входа в buy-stop книгата, пробивите
по Уиш 0.25–0.70×. Половин ден не се сравнява със средния за пълен: записът носи „половин сесия“ и е извън „обемът потвърди / не потвърди“; страницата казва, че последната сесия е
съкратена; алармата „Чака пробив“ в съкратен ден е само до часовете преди затварянето (на 27.11 тя казваше „до 14:00 Ню Йорк“ — час след затварянето).

РЕАЛНО: tests/fixtures/half_session_2026-11-27.json — записите от книгите (CROX, USFD, CSX, шестте по Уиш от 27.11 и 4 buy-stop записа с вход в пълен ден) и картите AJG, USFD от
         брифа на 27.11; tests/fixtures/brief_2026-10-19.json — рамката на страницата.
СИНТЕТИЧНО (означено): датата 2026-11-30 на рамката, профилът на обема в т. 4 (общият от config), 24.12 като съкратен ден.
Пускане: python test_half_session.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib, tempfile, io, contextlib, re, html as _h
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_half_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
config.BACKTEST_FILE = config.DATA_DIR / "backtest_tracker.json"
from src import backtest, render, volume_alarm

FX = json.loads((ROOT / "tests" / "fixtures" / "half_session_2026-11-27.json").read_text(encoding="utf-8"))
REC = FX["records"]
B19 = json.loads((ROOT / "tests" / "fixtures" / "brief_2026-10-19.json").read_text(encoding="utf-8"))
flat = lambda s: re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", s)))

print("── 1. денят: 27.11 — до 13:00; останалите — пълни ──")
assert backtest.half_session("2026-11-27") == "13:00" and backtest.half_session("2026-11-30") is None and backtest.half_session(None) is None
assert render.half_session_prev("2026-11-30") == {"date": "2026-11-27", "close": "13:00"} and render.half_session_prev("2026-12-01") is None
print("  ✓ 27.11 — съкратена; брифът от 30.11 — „последната сесия беше съкратена“")

print("── 2. книгите: половин сесия — извън „потвърди / не потвърди“ ──")
bs = [r for r in REC.values() if r.get("category") == "buystop"]
g = backtest.entry_volume_groups(bs, True)
assert g["half"] == 2 and [(x["ticker"], x["fill_date"], x["ratio"]) for x in g["half_tickers"]] == [("CROX", "2026-11-27", 0.36), ("USFD", "2026-11-27", 0.24)]
assert g["low"] == 5 and g["high"] == 0                                                                         # CSX (вход 02.12, 1.04×), EXPD, ANET, AAPL, AMG — пълни дни
old_low = sum(1 for r in bs if r.get("fill_date") and r.get("entry_volume_ok") is False)
assert old_low == g["low"] + 2                                                                                  # до 04.12 CROX и USFD бяха в „не потвърди“
backtest._save_tracker(copy.deepcopy(REC))
with contextlib.redirect_stdout(io.StringIO()):
    S = backtest.get_buystop_summary()
    W = backtest.get_glb_wish_summary(backtest.CATEGORY_GLB_WISH_HIGH)
rows = {x["ticker"]: x for x in (S.get("live") or []) + (S.get("recent") or [])}
assert rows["CROX"]["entry_volume_half"] == "13:00" and rows["USFD"]["entry_volume_half"] == "13:00"
glb = {x["ticker"]: x for x in (W.get("live") or []) + (W.get("recent") or [])}
assert {t for t, x in glb.items() if x.get("breakout_half") == "13:00"} == {"COKE", "COST", "ECL", "GHC", "GWW", "WTW"}
print(f"  ✓ CROX 0.36×, USFD 0.24× — „половин сесия“ (до 04.12 — „не потвърди“: {old_low} → {g['low']}); шестте пробива по Уиш от 27.11 — „½ сесия“")

print("── 3. страницата ──")
b = copy.deepcopy(B19)
b["date"] = "2026-11-30"                                                                                        # СИНТЕТИЧНО: рамката от 19.10 с датата на 30.11
b.setdefault("backtest", {})["buystop"] = S
b["backtest"]["glb_wish_high"] = W
with contextlib.redirect_stdout(io.StringIO()):
    page = render.render_dashboard(b, publish=False)
t = flat(page)
assert t.count("⚠ Последната сесия (27.11) беше съкратена до 13:00 Ню Йорк — обемът за деня (× средния за 50 сесии) е от половин сесия и не се сравнява") == 3   # CANSLIM, Kullamägi, GLB
assert "половин сесия (до 13:00) — обемът не се сравнява (0.36×)" in t and "половин сесия (до 13:00) — обемът не се сравнява (0.24×)" in t
assert "половин сесия — 2 (CROX 27.11 0.36×, USFD 27.11 0.24×; извън „потвърди / не потвърди“" in t
assert "0.2× ½ сесия" in t or "0.3× ½ сесия" in t                                                              # GHC 0.25× → „0.2×“ / „0.3×“ (закръгляне), под него „½ сесия“
b2 = copy.deepcopy(B19); b2["date"] = "2026-12-02"
with contextlib.redirect_stdout(io.StringIO()):
    assert "беше съкратена" not in flat(render.render_dashboard(b2, publish=False))
print("  ✓ ред под CANSLIM, Kullamägi и GLB; етикетът на записа; редът по обема в книгата; „½ сесия“ в таблицата на Уиш; пълен ден — без ред")

print("── 4. алармата в съкратен ден ──")
for c in FX["cards_2026-11-27"]:
    assert "до 14:00 Ню Йорк" in c["volume_alarm"]["text"]                                                  # РЕАЛНО: така излезе на 27.11 (затваряне в 13:00)
    a = volume_alarm.alarm(c, None, early_close="13:00")
    assert [x["time"] for x in a["need"]] == ["10:30", "12:00"] and a["day"] is None and "14:00" not in a["text"]
    assert "днес сесията е съкратена до 13:00 Ню Йорк — обемът за деня не се сравнява със средния за пълен ден" in a["text"]
    full = volume_alarm.alarm(c, None)
    assert [x["time"] for x in full["need"]] == ["10:30", "12:00", "14:00"] and full["day"]
cards = copy.deepcopy(FX["cards_2026-11-27"])
for c in cards:
    c.pop("volume_alarm")
assert volume_alarm.annotate(cards, {}, today="2026-11-27") == 2 and all(c["volume_alarm"]["early_close"] == "13:00" for c in cards)
assert volume_alarm.annotate(cards, {}, today="2026-12-24") == 2                                               # СИНТЕТИЧНО: 24.12 — следващият съкратен ден
assert volume_alarm.annotate(cards, {}, today="2026-12-02") == 2 and all("early_close" not in c["volume_alarm"] for c in cards)
print(f"  ✓ AJG, USFD (27.11): само до 10:30 и 12:00, без цел за деня; пълен ден — както досега")
print(f"    (РЕАЛНО 27.11) «{FX['cards_2026-11-27'][0]['volume_alarm']['text'][:120]}…»")
print(f"    (новото)       «{volume_alarm.alarm(FX['cards_2026-11-27'][0], None, early_close='13:00')['text'][:160]}…»")
print("\n✅ test_half_session: всичко мина")

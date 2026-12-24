import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
"""
Пакет 28.12-б — поправките на „Биотехнологии“ след прегледа (23.12):
т. 4 — отказите на FDA от openFDA (РЕАЛЕН отговор, tests/fixtures/biotech_crl_2026-12-23.json); т. 10 — една история, един ред (дружество от събитие не е и в новините);
т. 11 — движението само от сесия след новината; т. 5 — денят след дупка (gap-2312) — без число; т. 3 / 8 / 9 — главната: до 8 реда, до 2 емисии, без състава.
"""
import datetime as dt
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import config  # noqa: E402
from src import biotech as bt, news_aggregator as na, render  # noqa: E402

FX = ROOT / "tests" / "fixtures"

print("── т. 4: openFDA — РЕАЛНИЯТ отговор от 23.12 (писмата от декември) ──")
raw = (FX / "biotech_crl_2026-12-23.json").read_bytes()
seen_url = []
crls = bt.fetch_crl(dt.date(2026, 12, 23), get=lambda u: (seen_url.append(u), raw)[1])
assert "letter_date:[20261123+TO+20261223]" in seen_url[0] and seen_url[0].startswith(config.BIOTECH_CRL_URL)
assert [(c["date"], c["company"][:6]) for c in crls] == [("2026-12-07", "Eagle "), ("2026-12-14", "Praxis")], crls
assert crls[1]["file"] == "CRL_NDA221226_20261214.pdf" and "221226" in crls[1]["application"]
assert bt.fetch_crl(dt.date(2026, 12, 23), get=lambda u: (_ for _ in ()).throw(RuntimeError("HTTP 404"))) == [], "openFDA: 404 = няма писма"
try:
    bt.fetch_crl(dt.date(2026, 12, 23), get=lambda u: (_ for _ in ()).throw(RuntimeError("HTTP 503")))
    raise AssertionError("503 трябва да вдигне — build го пише като бележка")
except RuntimeError:
    pass
M = na.priority_matchers([{"ticker": "PRAX", "name": "Praxis Precision Medicines"}])
news_row = {"kind": "crl", "ticker": "PRAX", "name": "Praxis Precision Medicines", "headline": "Praxis ‘deeply disappointed’ as FDA rejects epilepsy drug over trial design"}
rows = [dict(news_row)]
new, marked, lost = bt.crl_rows(crls, set(), M, rows, "2026-12-23T06:30Z")
assert not new and marked == [rows[0]] and rows[0]["official"] == "официално: openFDA, писмо от 14.12", "PRAX — същата история: един ред с „официално“"
assert lost == ["Eagle Pharmaceuticals, Inc."] or lost[0].startswith("Eagle"), lost     # Eagle — извън борсата, не е в картата → не е ред
new, _, _ = bt.crl_rows(crls, set(), M, [], "2026-12-23T06:30Z")
assert len(new) == 1 and new[0]["ticker"] == "PRAX" and new[0]["source"] == "openFDA" and new[0]["text"] == "Отказ на FDA" and "14.12.2026" in new[0]["headline"]
assert bt.crl_rows(crls, {c["file"] for c in crls}, M, [], "x")[0] == [], "видяното писмо — не наново"
hz = [{"kind": "crl", "ticker": None, "name": "Hansa Biopharma", "no_us": True}]                       # СИНТЕТИЧНО: писмото за Hansa (в openFDA още го няма)
_, mk, lo = bt.crl_rows([{"date": "2026-12-21", "company": "Hansa Biopharma AB", "application": "BLA 761999", "file": "CRL_X.pdf"}], set(), M, hz, "x")
assert mk == hz and not lo and hz[0]["official"].endswith("21.12"), "без тикър в САЩ — по името"
print("  ✓ 2 писма (Eagle 07.12, Praxis 14.12); PRAX — „официално“ върху реда от новините; Eagle — вън (без тикър); 404 = празно; 503 — бележка")

print("── т. 10: една история — един ред (РЕАЛНИ заглавия от 22.12) ──")
big = bt.big_matchers()
ev_rows = [{"ticker": "BIOA", "partners": []}, {"ticker": "MGNX", "partners": ["AstraZeneca"]}, {"ticker": None, "name": "Zealand", "no_us": True, "partners": []},
           {"ticker": "MRNA", "partners": ["MSD"]}]
ids = bt.story_ids(ev_rows)
M2 = na.priority_matchers([{"ticker": "BIOA", "name": "BioAge Labs"}, {"ticker": "MGNX", "name": "MacroGenics"}, {"ticker": "MRNA", "name": "Moderna"}])
for t, dup in [("BioAge meets cardio endpoint but stock falls; Incyte skin data are uneven", True),
               ("AstraZeneca axes bispecific cancer drug in research setback", True),
               ("Zealand Pharma halts phase 1 obesity trial indefinitely", True),
               ("Merck, Moderna could get first mRNA cancer vaccine approval next summer", True),        # „Merck“ и „MSD“ — едно (BIOTECH_BIG_PHARMA)
               ("Legend Biotech plunges after FDA approves rival Gilead’s Arcellx-developed therapy", False)]:
    assert bool(bt.title_ids(t, M2, big) & ids) == dup, (t, bt.title_ids(t, M2, big) & ids)
print("  ✓ BioAge, AstraZeneca (партньор на MGNX), Zealand, Merck = MSD — вън от новините; Legend — остава")

print("── т. 11: движението — само от сесия след новината ──")
mv = {"pct": 8.4, "date": "2026-12-21"}
assert bt.session_open_utc("2026-12-22") == "2026-12-22T14:30Z" and bt.session_open_utc("2026-07-01") == "2026-07-01T13:30Z", "09:30 Ню Йорк — и лятното време"
assert bt.move_after(mv, "2026-12-22T12:20Z") is None, "BIOA: „+8.4% (21.12)“ до новина от 22.12 — не"
assert bt.move_after({"pct": -3.0, "date": "2026-12-22"}, "2026-12-22T12:20Z") == {"pct": -3.0, "date": "2026-12-22"}, "заглавие преди отварянето — сесията на деня"
assert bt.move_after({"pct": -3.0, "date": "2026-12-22"}, "2026-12-22T16:00Z") is None, "заглавие по време на сесията — още няма цяла сесия след него"
assert bt.move_after(None, "2026-12-22T12:20Z") is None and bt.move_after({"pct": None, "date": "2026-12-22"}, "x") is None
print("  ✓ 21.12 до новина от 22.12 — без число; 22.12 до новина преди 09:30 Ню Йорк — с числото")

print("── т. 5: денят след дупка — без групово движение (gap-2312) ──")
q = {"members": [{"ticker": "A"}], "events": [], "news": {"ok": True, "list": []}, "basket": {},
     "move": {"kind": "day", "day": "2026-12-23", "text": None, "unchecked": "Yahoo няма дневния бар за 22.12 — промяната за 23.12 би обхванала две сесии", "n": None, "of": 1}}
c = render.biotech_ctx({"biotech": q})
assert any(n.startswith("движението на кошницата не е проверено — Yahoo няма дневния бар за 22.12") for n in c["notes"]), c["notes"]
assert not any("няма цени" in n for n in c["notes"])
print("  ✓ „движението на кошницата не е проверено — …“ (не „няма цени“)")

print("── т. 3 / 9: главната — до 8 реда, до 2 емисии; останалото — в одита (СИНТЕТИЧНИ редове) ──")
mk_e = lambda k, t: {"kind": k, "ticker": t, "name": t, "text": bt.LABELS[k], "headline": f"{t} {k}", "published": "2026-12-22T10:00Z", "partners": [], "publishers": ["X"],
                     "all": [f"{t} {k}"], "dir": None}
evs = [mk_e("approval", "A1"), mk_e("phase3", "B1"), mk_e("filing", "C1"), mk_e("deal", "D1")] + [mk_e("offering", f"O{i}") for i in range(4)]
lst = [{"headline": f"новина {i}", "source": "S", "published": "2026-12-22T10:00Z"} for i in range(6)]
b = {"members": [], "events": evs, "news": {"ok": True, "list": lst}, "basket": {}, "move": {"text": None, "n": 1, "of": 1}}
_rows, config.BIOTECH_MAIN_ROWS = config.BIOTECH_MAIN_ROWS, 8                                         # механизмът при 8 (28.12-б); от fixes-2812-б — 5 (test_news_strict_2812b.py)
c = render.biotech_ctx({"biotech": b, "date": "2026-12-23"})
config.BIOTECH_MAIN_ROWS = _rows
assert [e["ticker"] for e in c["main_events"]] == ["A1", "B1", "D1", "C1", "O0", "O1"], [e["ticker"] for e in c["main_events"]]   # fixes-2812-v (т. 1): по вида — придобиването преди заявлението
assert len(c["main_events"]) + len(c["main_list"]) == 8 and len(c["main_list"]) == 2
assert c["main_more"] == 2 + 4, c["main_more"]                                                       # O2, O3 и 4 новини — в одита
assert len(c["events"]) == 8 and len(c["list"]) == 6, "одитът — всичко"
print("  ✓ 6 събития (2 емисии) + 2 новини = 8; „още 6 — в одита“")

print("── т. 6: без тикър в САЩ — редът и белегът ──")
e = {"kind": "crl", "text": "Отказ на FDA", "name": "Camurus", "ticker": None, "no_us": True, "partners": [], "move": None, "ai": False}
assert bt.event_line(e) == "Отказ на FDA · Camurus · без тикър в САЩ", bt.event_line(e)
c = render.biotech_ctx({"biotech": {**b, "events": [dict(e, headline="FDA rejects Camurus’ acromegaly drug for the third time", published="2026-12-22T10:00Z", publishers=["A", "B"], all=[])]}})
assert c["events"][0]["no_us_txt"] == "без тикър в САЩ" and not c["tags"], "без тикър — без белег на картите"
print("  ✓ „Отказ на FDA · Camurus · без тикър в САЩ“")
print("OK")

"""
10.12.2026 (пакет 10.12, В9): GLB картата казва дали пробивът е дошъл с гап от отчета. SAIC 04.12: „GLB от 03.12 · +8.2% над линията“ — 03.12 е денят на отчета (06:00 ET, отваряне
$157.51 при $150.01 затваряне), а картата мълчеше (книгата на GLB по Уиш го етикетира — А10). event_label.label_glb_cards: от проверения запис в книгата за същия ден, иначе
датите на отчетите от Yahoo; без отчет в списъка — „не се знае“; провал — нищо.

РЕАЛНО: tests/fixtures/glb_cards_2026-12-04.json — GLB картите от брифа на 04.12; glb_earnings_gap_2026-12-04.json — датите на отчетите (Yahoo, 04.12) за GWW, MAR, SAIC и др.
СИНТЕТИЧНО (означено): тегленето за ITT, LYV, TNL пада (няма ги във fixture-а); записът в книгата в т. 2; рамката на страницата (brief_2026-10-19.json).
Пускане: python test_glb_card_earnings_gap.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib, tempfile, io, contextlib, re, html as _h
import pandas as pd
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_glb_card_gap_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import event_label, render

CARDS = json.loads((ROOT / "tests" / "fixtures" / "glb_cards_2026-12-04.json").read_text(encoding="utf-8"))["cards"]
TIMES = json.loads((ROOT / "tests" / "fixtures" / "glb_earnings_gap_2026-12-04.json").read_text(encoding="utf-8"))["times"]
def fetch(sym):
    if sym not in TIMES:
        raise RuntimeError("няма във fixture-а")                                     # СИНТЕТИЧНО: провал на тегленето
    return [pd.Timestamp(t) for t in TIMES[sym]]

print("── 1. РЕАЛНО: картите от 04.12 ──")
cards = copy.deepcopy(CARDS)
with contextlib.redirect_stdout(io.StringIO()):
    st = event_label.label_glb_cards(cards, [], fetch=fetch)
by = {c["ticker"]: c for c in cards}
assert by["SAIC"]["earnings_gap"] == {"date": "2026-12-03", "when": "bmo", "signal_date": "2026-12-03"}, by["SAIC"].get("earnings_gap")
assert st["failed"] == 3 and not any(by[t].get("earnings_gap") or by[t].get("earnings_gap_unknown") for t in ("ITT", "LYV", "TNL"))    # провал → нищо
assert "SAIC 2026-12-03" in st["labelled"] and not by["MAR"].get("earnings_gap") and not by["GWW"].get("earnings_gap"), st
print(f"  ✓ SAIC — пробив с гап от отчета (03.12, преди отварянето); етикетирани {st['labelled']}, без отговор {st['failed']}")

print("── 2. СИНТЕТИЧНО: проверен запис в книгата за същия ден — без теглене ──")
c2 = [copy.deepcopy(by["SAIC"])]
rec = {"ticker": "SAIC", "signal_date": "2026-12-03", "earnings_gap_checked": "2026-12-08", "earnings_gap": by["SAIC"]["earnings_gap"]}
st2 = event_label.label_glb_cards(c2, [rec], fetch=lambda s: (_ for _ in ()).throw(AssertionError("не трябва да тегли")))
assert st2["from_book"] == 1 and c2[0]["earnings_gap"]["date"] == "2026-12-03"
print("  ✓ от книгата")

print("── 3. Страницата (СИНТЕТИЧНО: рамката от 19.10 с реалните карти от 04.12) ──")
b = copy.deepcopy(json.loads((ROOT / "tests" / "fixtures" / "brief_2026-10-19.json").read_text(encoding="utf-8")))
b["glb_candidates"] = cards
with contextlib.redirect_stdout(io.StringIO()):
    page = re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", render.render_dashboard(b, publish=False))))
i = page.find("пробив с гап от отчета (03.12, преди отварянето)")
assert i > 0 and "SAIC" in page[max(0, i - 900):i], page[max(0, i - 300):i + 60]
print("  ✓ картата на SAIC: «пробив с гап от отчета (03.12, преди отварянето)»")
print("\n✅ test_glb_card_earnings_gap: всичко мина")

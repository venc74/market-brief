"""
10.12.2026 (пакет 10.12, А6): условностите в превода — temporarily, partially, reportedly / sources say, may / could / might, plans to, considers / weighs / mulls, talks, denies.
Липсва ли в превода → преводът не се приема: оригиналът с „преводът е пропуснат — несъответствие (липсва: „temporarily“)“ (translate.qualifier_problems в problems).

РЕАЛНО: tests/fixtures/translate_qualifiers_2026-12-10.json — 28 записани двойки оригинал → превод с условност (от 259, 19.10–10.12) и заглавията за Nscale от брифа на 10.12.
СИНТЕТИЧНО (означено на реда): преводът „Nscale спира работата …“ без „временно“ (така го описва докладът; в брифа от 10.12 преводът е с „временно“), месецът May.
Пускане: python test_translate_qualifiers.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib, tempfile
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_tr_qual_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import translate as tr
tr._KNOWN_CACHE.clear()

FX = json.loads((ROOT / "tests" / "fixtures" / "translate_qualifiers_2026-12-10.json").read_text(encoding="utf-8"))

print("── 1. РЕАЛНО: 28 двойки с условност — липсва в 4, фалшиви 0 ──")
miss = [(x["en"], tr.qualifier_problems(x["en"], x["bg"])) for x in FX["qualifier_pairs"]]
bad = [(en, m) for en, m in miss if m]
assert len(FX["qualifier_pairs"]) == 28 and len(bad) == 4 and all(m == ["„reportedly“"] for _, m in bad), bad
assert {en[:30] for en, _ in bad} == {"Putin reportedly suggests summ", "Oil prices jump on Middle East", "EXCLUSIVE: US, Canada working ", "EXCLUSIVE: US DOJ is inquiring"}
ok = {x["en"][:40]: x["bg"] for x in FX["qualifier_pairs"] if not tr.qualifier_problems(x["en"], x["bg"])}
assert any("сочи доклад" in v for v in ok.values()) and any("разгледа" in v for v in ok.values())        # „report says“, „set to consider“ — приети
print("  ✓ " + "; ".join(f"«{en[:45]}…»" for en, _ in bad))

print("── 2. РЕАЛНО: Nscale 10.12 — преводите в брифа са с „временно“ / „спира“ за „halts“ ──")
for x in FX["nscale_1012"]:
    assert tr.qualifier_problems(x["en"], x["bg"]) == [], x
assert any("temporarily" in x["en"] and "временно" in x["bg"] for x in FX["nscale_1012"]) and any("halts" in x["en"] and "спира" in x["bg"] for x in FX["nscale_1012"])
en = next(x["en"] for x in FX["nscale_1012"] if x["where"] == "news[6]")
bad_bg = "Nscale спира работата на AI кампуса в Западна Вирджиния заради забавяне на финансирането"                 # СИНТЕТИЧНО: без „временно“
assert tr.qualifier_problems(en, bad_bg) == ["„temporarily“"]
rows = [{"headline": en}]
rep = tr.apply(rows, call=lambda system, user: json.dumps({"bg": [bad_bg]}, ensure_ascii=False), known=(set(), set()))
assert "headline_bg" not in rows[0] and rows[0]["translation_note"] == "преводът е пропуснат — несъответствие (липсва: „temporarily“)" and rep["ok"] == 0
print("  ✓ без „временно“ → «" + rows[0]["translation_note"] + "» — показва се оригиналът")

print("── 3. СИНТЕТИЧНО: May като месец не е условност; правилото е и в подканата ──")
assert tr.qualifier_problems("Retail sales rose in May, data show", "Продажбите на дребно са нараснали през май") == []
assert tr.qualifier_problems("Fed May Cut Rates in March", "Fed ще намали лихвите през март") == ["„may“"]
assert "(6) условностите остават: temporarily → временно" in tr.RULES
print("  ✓ „in May“ — месец; „Fed May Cut“ без „може“ — несъответствие")
print("\n✅ test_translate_qualifiers: всичко мина")

"""
17.12.2026 (пакет 17.12, Г7): преводът — речник за термините и фалшивите „пропуснати“ имена.
  • речник (config.TRANSLATE_GLOSSARY — в промпта и в проверката): 16.12 „'no-action' blessing“ → „благословия „без действие““; 17.12 „settlement“ остана на латиница;
    11.12 „Coca Cola bottler's assets“ → „бутилиращия завод“ — вече не се приемат; „Brent settles higher“ (затваря) не е термин;
  • фалшиви пропуски: 14.12 „White House says“ → „съобщава Белият дом“ (липсва HOUSE); 15.12 „US states sue“ → „Щатски …“ (липсва US); 08.12 „… Can Tell Us“ (местоимение);
    09.12 / 11.12 „Dec. 14“ / „Dec. 21“ → „14 / 21 декември“ (месецът в превода, а съкращението не се разпознаваше) — вече се приемат;
  • 17.12 „4 UN personnel“ → „служители на Он“: правописният коректор правеше „ООН“ → „Он“ (удвоена гласна) — съкращението вече не се пипа; проверката го хвана правилно.
РЕАЛНО: tests/fixtures/translate_pairs_2026-12-17.json (двойките от брифовете), tests/fixtures/bg_vocab_2026-10-20.json (речникът на коректора).
Пускане: python test_translate_glossary.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
config.BG_VOCAB_FILE = str(ROOT / "tests" / "fixtures" / "bg_vocab_2026-10-20.json")
from src import translate as tr, ai_brief as ab
_PAIRS = json.loads((ROOT / "tests" / "fixtures" / "translate_pairs_2026-12-17.json").read_text(encoding="utf-8"))["pairs"]


class _ByPrefix(dict):
    def __missing__(self, k):
        hit = [x for x in _PAIRS if x["t"].startswith(k)]
        assert len(hit) == 1, k
        return hit[0]


P = _ByPrefix()
pr = lambda k: tr.problems(P[k]["t"], P[k]["bg"])
# речникът
assert pr("SEC gives WisdomTree 'no-action' blessi") == ["термин „no-action“"]
assert pr("Klarna will pay a $16 million settlemen") == ["термин „settlement“"]
assert pr("Putin says Russia heeded Trump's reques") == ["термин „bottler“"]
for k in ("Brent settles higher as mine strikes, r", "Klarna to pay $16 million to settle FTC", "Anthropic PBC (ANT) Settled A Major Cop"):
    assert pr(k) == [], (k, pr(k))
assert tr.problems(P["SEC gives WisdomTree 'no-action' blessi"]["t"], "SEC дава на WisdomTree становище „no-action“ за токенизация на ETF върху основния индекс на фондовия пазар на САЩ") == []   # СИНТЕТИЧЕН верен превод
assert tr.problems(P["Klarna will pay a $16 million settlemen"]["t"], "Klarna ще плати 16 млн. долара по споразумение за заблуждаване на потребители") == []                      # СИНТЕТИЧЕН верен превод
assert "no-action letter" in tr.RULES and "bottler" in tr.RULES and "споразумение" in tr.RULES
print("  ✓ речникът: no-action / settlement / bottler — отхвърлени; Brent settles, to settle, Settled — приети")
# фалшивите пропуски
for k in ("Trump to sign trade deal with Vietnam du", "US states sue to block new federal rule ", "Where Will SpaceX and Anthropic Stock Tr",
          "Should You Buy Anthropic Stock Before D", "Invesco QQQ Is Set to Add Anthropic on D"):
    assert pr(k) == [], (k, pr(k))
assert tr.when_problems("Earnings due Sept. 30", "Отчетът е на 30 септември") == [] and tr.when_problems("Earnings due Sept. 30", "Отчетът е на 30 октомври") == ["September → октомври"]
assert tr.problems("Fed's Powell speaks to US lawmakers", "Powell от Fed говори пред законодатели") == ["US"]          # СИНТЕТИЧНО: САЩ пропуснати — още се хваща
print("  ✓ HOUSE (Белият дом), US (щати / Us), Dec. 14 / Dec. 21 — приети")
# ООН
un = P["Israeli artillery hits a UN facility in "]
assert tr.problems(un["t"], un["bg"]) == ["UN"]                           # „Он“ — хванато правилно
fixed = ab._fix_double_vowels("Израелска артилерия удари съоръжение на ООН в Сирия, убивайки 4 служители на ООН")
assert fixed.count("ООН") == 2 and tr.problems(un["t"], fixed) == [], fixed
assert ab._fix_double_vowels("риисковата") == "рисковата"                # поправката на думите остава
print("  ✓ ООН остава ООН; „риисковата“ → „рисковата“")
print("ВСИЧКО МИНА")

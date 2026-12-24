"""
fixes-2812-v (24.12.2026): главната на биотеха и роботиката.
т. 1 — биотех, главната: събитията и новините — заедно, по значимост (biotech.main_rank / main_order): широко отразено (≥ BIOTECH_MAIN_WIDE_PUBLISHERS издателя) или с ход
       ≥ NEWS_QUALITY_MOVE_PCT след новината — първо; после тикър в САЩ, видът (решение на FDA → фаза 3 → придобиване → друго), издателите. Таванът — 5.
т. 2 — роботика: историите в новините — през същото правило (news_quality.pick_story): „Top 3 … Shares“ / „Why is … surging today?“ не са новина; зад тях — заглавието
       на събитието (Agility — поръчките за $300 млн); събитието вече показано → цялата история е стара.

РЕАЛНО: tests/fixtures/biotech_main_rows_2026-12-21_22.json — изходът на biotech.build в реплея върху новините, изтеглени на 24.12 (бележката е във файла);
        tests/fixtures/robotics_story_rows_2026-12-18_21.json — историите на роботиката за 18.12 и 21.12 (същите новини).
СИНТЕТИЧНО — само там, където е казано. Без мрежа, без data/. Пускане: python test_fixes_2812v.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib

ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import config  # noqa: E402
from src import biotech as bt, news_aggregator as na, news_quality as nq, robotics  # noqa: E402

FX = ROOT / "tests" / "fixtures"
rows = json.loads((FX / "biotech_main_rows_2026-12-21_22.json").read_text(encoding="utf-8"))

print("── т. 1: биотех, главната — събитията и новините заедно, по значимост (РЕАЛНИ редове от 21–22.12) ──")
assert config.BIOTECH_MAIN_ROWS == 5 and config.BIOTECH_MAIN_WIDE_PUBLISHERS == 5


def heads(day):
    return [x["row"]["headline"] for x in bt.main_order(rows[day]["events"], rows[day]["news"], cap=99)]


def place(day, start):
    h = heads(day)
    return next(i for i, x in enumerate(h) if x.startswith(start))


d22 = heads("2026-12-22")
i_vik, i_nov = place("2026-12-22", "Viking Therapeutics Stock Plunges 25%"), place("2026-12-22", "Novartis misses main goal in Phase 3")
i_cam, i_han = place("2026-12-22", "FDA rejects Camurus"), place("2026-12-22", "Hansa Biopharma receives an FDA complete response letter")
assert i_vik == 0 and i_nov < 5 <= min(i_cam, i_han), (i_vik, i_nov, i_cam, i_han, d22)
assert [x[:30] for x in d22[:5]] == ["Viking Therapeutics Stock Plun", "Innovent Biologics to Acquire ", "J&J, Veraxa chase new cancer t",
                                     "Mineralys' blood pressure drug", "Novartis misses main goal in P"], d22[:5]
print("  ✓ 22.12: Viking (12 изд., −28%) — първа, Novartis (фаза 3, провал) — на главната; Camurus и Hansa (без тикър в САЩ) — под тях, в одита")
i_inn, i_zea = place("2026-12-21", "China's Innovent Biologics to acquire"), place("2026-12-21", "Zealand pauses phase 1 trial")
assert i_inn == 0 and i_zea >= 5, (i_inn, i_zea)
print("  ✓ 21.12: Innovent (9 изд.) — първа; Zealand, фаза 1 — под нея, в одита")
assert len(bt.main_order(rows["2026-12-22"]["events"], rows["2026-12-22"]["news"])) == 5, "таванът остава 5"

# видът и тикърът в САЩ — при равни (СИНТЕТИЧНИ редове: само полетата, които ключът гледа)
ev = lambda k, tk, n=1, mv=None: {"kind": k, "ticker": tk, "no_us": not tk, "publishers": ["P"] * n, "move": {"pct": mv, "date": "2026-12-22"} if mv else None, "headline": f"{tk} {k}"}
nw = lambda big, us, n=2, h="X": {"headline": h, "n_pub": n, "big": big, "us": us}
order = [x["row"].get("kind") or x["row"]["headline"] for x in bt.main_order(
    [ev("deal", "D"), ev("phase3", "P"), ev("crl", None, 4), ev("approval", "A"), ev("offering", "O1"), ev("offering", "O2"), ev("offering", "O3")],
    [nw(None, True, 3, "без голямо събитие"), nw("решение на регулатор", True, 1, "Korean drugmaker wins approval"), nw("резултат от фаза 2 / 3", True, 1, "X Phase 3 win")], cap=99)]
assert order == ["approval", "phase3", "X Phase 3 win", "deal", "Korean drugmaker wins approval", "offering", "offering", "без голямо събитие", "crl"], order
assert [x["row"]["kind"] for x in bt.main_order([ev("phase3", "P"), ev("deal", "W", 1, 7.5)], [])] == ["deal", "phase3"], "ход ≥ 5% след новината — първо"
print("  ✓ (СИНТЕТИЧНО) решение на FDA → фаза 3 → придобиване → друго (корейско одобрение) → емисия (до 2) → новина без голямо събитие; без тикър в САЩ — след тях; ход ≥ 5% — първо")

# тикър в САЩ в заглавието (РЕАЛНИ заглавия; картата — само двата тикъра)
m = na.priority_matchers([{"ticker": "VKTX", "name": "Viking Therapeutics"}, {"ticker": "INCY", "name": "Incyte Corporation"}])
big = bt.big_matchers()
assert bt.us_listed(["Novartis misses main goal in Phase 3 blood disorder trial"], m, big, {"VKTX"}, {"VKTX", "INCY"}), "голям фармацевт с тикър в САЩ (NVS)"
assert bt.us_listed(["Viking Therapeutics Stock Plunges 25% as AbbVie's $2.2 Billion Obesity Deal With Raynovent Dims Buyout Hopes"], m, big, {"VKTX"}, {"VKTX", "INCY"})
assert not bt.us_listed(["China's Innovent Biologics to acquire Bayer-linked domestic biotech firm"], m, big, {"VKTX"}, {"VKTX", "INCY"}), "Bayer — без тикър в САЩ"
assert not bt.us_listed(["Imlifidase's FDA approval is on hold—but not because of clinical safety or effectiveness concerns"], m, big, {"VKTX"}, {"VKTX", "INCY"})
print("  ✓ тикър в САЩ: Novartis (NVS), Viking (VKTX) — да; Innovent / Bayer, „Imlifidase’s …“ — не")

print("── т. 2: роботика — историите през същото правило (РЕАЛНИ заглавия от 18.12 и 21.12) ──")
st = json.loads((FX / "robotics_story_rows_2026-12-18_21.json").read_text(encoding="utf-8"))
for h in ("Agility Stock Soars on a $9 Billion Case for Humanoid Robots", "Agility Robotics Stock Surges to Fresh Highs After Business Update",
          "Agility Robotics Reaches New 52-Week High: What's Happening?", "Why is Agility Robotics stock surging today?"):
    assert nq.price_talk(h) or nq._OPINION.search(h), h
assert not nq.price_talk("Agility Robotics Shares Hit Record High as Humanoid Robot Orders Top $300 Million"), "причината е събитие — поръчките"
assert nq.price_talk("Kraken Robotics Cools Off After Surge of Naval Orders and Acquisition Activity") and \
    nq.price_talk("KIDZ AI Inc. (KIDZ) Stock: Rebounds as KIDZBOT Commercial Launch Targets Physical AI Market"), "изключението — само нов връх с голямо събитие за причина"
assert not nq.price_talk("Gilead shares rise as FDA approves new CAR-T therapy for blood cancer") and nq.price_talk("Agility Robotics (AGLT) Stock Jumps 22% After Citi Reiterates Buy")
kw = dict(on_topic=lambda t: True, matchers=na.priority_matchers([{"ticker": "AGLT", "name": "Agility Robotics"}]), moves={}, topic_rx=robotics._RX, move_universe=[])
s18, s21 = st["2026-12-18"][0], st["2026-12-21"][0]
assert s18["headline"] == "Why is Agility Robotics stock surging today?" and s21["headline"].startswith("Top 3 Space and Robotics Shares"), (s18["headline"], s21["headline"])
g18 = nq.pick_story(s18["rows"], today="2026-12-18", shown=[], **kw)
assert g18["row"]["headline"] == "Agility Robotics Shares Hit Record High as Humanoid Robot Orders Top $300 Million", g18
assert g18["row"]["why_in"][0] == "поръчка ≥ $100 млн ($300 Million)" and g18["row"]["n_pub"] == 6
print("  ✓ 18.12: „Why is … surging today?“ → „… Humanoid Robot Orders Top $300 Million“ (BigGo Finance, 6 издателя)")
g21 = nq.pick_story(s21["rows"], today="2026-12-21", shown=[], **kw)
assert g21["row"]["headline"] == "Agility Robotics Targets 2027 Digit 5 Deliveries With $300 Million in Committed Orders", g21
mem = nq.remember([], [g18["row"]], "2026-12-18")
g21b = nq.pick_story(s21["rows"], today="2026-12-21", shown=mem, **kw)
assert g21b["row"] is None and g21b["old"] == "стара история — показана на 18.12", g21b
print("  ✓ 21.12: „Top 3 … Shares“ → поръчките за $300 млн (TradingView); показани на 18.12 → цялата история е стара (без по-слабо заглавие на нейно място)")
only_talk = [r for r in s18["rows"] if "Orders" not in r["title"]]
g0 = nq.pick_story(only_talk, today="2026-12-18", shown=[], **kw)
assert g0["row"] is None and not g0["old"] and "коментар за цената на акцията" in g0["why"], g0
print("  ✓ само коментари за цената и „Why is …“ — историята не е новина:", g0["why"])

print("OK")

"""
24.12.2026 — три поправки след прегледа на fixes-2812-v (главната на „Роботика“ и „Биотехнологии“).
т. 1 — „вече показано“ / „стара история“ броят само редовете, стигнали до главната (biotech.main_candidates + main_order, robotics.main_split — едно правило с render);
       ред само в одита не прави историята стара (Hansa — „Imlifidase’s FDA approval is on hold“ беше в одитния списък на 21.12, не на главната).

РЕАЛНО: tests/fixtures/biotech_main_rows_2026-12-21_22.json — изходът на biotech.build в реплея върху новините, изтеглени на 24.12 (бележката е във файла).
СИНТЕТИЧНО — само там, където е казано. Без мрежа, без data/. Пускане: python test_fixes_2812v2.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib

ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import config  # noqa: E402
from src import biotech as bt, news_quality as nq, render, robotics  # noqa: E402

FX = ROOT / "tests" / "fixtures"
rows = json.loads((FX / "biotech_main_rows_2026-12-21_22.json").read_text(encoding="utf-8"))

print("── т. 1: „вече показано“ — само редовете от главната (РЕАЛНИ редове от 21–22.12) ──")
d21 = rows["2026-12-21"]
m21 = bt.main_order(bt.main_candidates(d21["events"]), d21["news"])
on_main = [x["row"]["headline"] for x in m21]
iml = next(n["headline"] for n in d21["news"] if n["headline"].startswith("Imlifidase"))
assert len(m21) == config.BIOTECH_MAIN_ROWS and iml not in on_main, on_main
mem_main = nq.remember([], [x["row"] for x in m21 if x["type"] == "news"], "2026-12-21", events=[x["row"] for x in m21 if x["type"] == "event"], keys_fn=nq.story_keys)
mem_all = nq.remember([], d21["news"], "2026-12-21", events=d21["events"], keys_fn=nq.story_keys)       # както до днес — целият одитен списък
han = next(e for e in rows["2026-12-22"]["events"] if e["headline"].startswith("Hansa Biopharma"))
news_of = lambda mem: [m for m in mem if (m.get("t") or "news") != "ev"]
assert nq.repeat_of(han["headline"], news_of(mem_all), "2026-12-22", keys=nq.story_keys(han["headline"]), key_types={"news"}) == "2026-12-21"
assert nq.repeat_of(han["headline"], news_of(mem_main), "2026-12-22", keys=nq.story_keys(han["headline"]), key_types={"news"}) is None
print("  ✓ 21.12: „Imlifidase’s FDA approval is on hold“ — само в одита → на 22.12 отказът за Hansa не е „вече показано“ (до днес — беше)")
# събитие с белег repeat — не е кандидат за главната (същото правило в render и в паметта)
evs = [{**e} for e in rows["2026-12-22"]["events"]]
evs[2]["repeat"] = "2026-12-21"
assert evs[2] not in bt.main_candidates(evs) and len(bt.main_candidates(evs)) == len(evs) - 1
# роботиката: историите първи, после списъкът, общо до ROBOTICS_MAIN_ROWS (СИНТЕТИЧНИ редове — само броят)
st, ls = [{"headline": f"S{i}"} for i in range(2)], [{"headline": f"N{i}"} for i in range(8)]
a, b = robotics.main_split(st, ls)
assert [x["headline"] for x in a + b] == ["S0", "S1", "N0", "N1", "N2"] and config.ROBOTICS_MAIN_ROWS == 5
a, b = robotics.main_split([{"headline": f"S{i}"} for i in range(7)], ls)
assert len(a) == 5 and b == []
c = render.robotics_ctx({"robotics": {"news": {"stories": st, "list": ls, "rejected": []}, "members": []}})
assert [x["headline"] for x in c["main_stories"] + c["main_list"]] == ["S0", "S1", "N0", "N1", "N2"], c["main_list"]
print("  ✓ роботика: паметта и главната — едно правило (историите първи, до 5 реда)")

print("OK")

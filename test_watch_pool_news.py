"""
04.12.2026 (пакет 30.11–04.12, А1г): новините на наблюдаваните хващат и темите около компанията — заглавията от ПАЗАРНИЯ пул (Reuters, CNBC, AP, FT), които назовават компанията,
и темата на деня, в която е тя. До 04.12 редът на ANT показваше само Yahoo (фийдът по тикъра): на 03.12 „Anthropic, others support US post-quantum encryption guidance“ (Reuters)
и „Anthropic gives the encryption industry a scare“ (CNBC) не стигнаха до него. Попътно: името „Anthropic, PBC“ даваше ключ „Anthropic,“ (със запетая) — на 04.12 преводът на
„…; Anthropic, Palo Alto Lead New Buys“ беше отхвърлен с „липсва: ANTHROPIC,“.

РЕАЛНО: tests/fixtures/group_moves_2026-12-03.json — пуловете на 03.12 и 04.12; tests/fixtures/watch_news_keys_2026-11-17.json — имената на наблюдаваните; името на ANT —
„Anthropic, PBC“ (data/watch_list.json, 04.12); заглавието и отхвърленият превод на 04.12 — brief["watch"] (ANT) от data/2026-12-04.json.
Измерване (04.12, записаните пулове 19.11–04.12): 34 попадения за наблюдаваните — 31 ANT, 3 ACN, всички за компанията.
СИНТЕТИЧНО (означено): т. 4 — темата (една, сглобена от реалните заглавия).
Пускане: python run_tests.py test_watch_pool_news
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
from src import watch_monitor as wm, translate

FX = json.loads((ROOT / "tests" / "fixtures" / "group_moves_2026-12-03.json").read_text(encoding="utf-8"))
WN = json.loads((ROOT / "tests" / "fixtures" / "watch_news_keys_2026-11-17.json").read_text(encoding="utf-8"))["watch_names"]

print("── 1. ключовете: „Anthropic, PBC“ → {Anthropic}; останалите — без промяна ──")
k = wm.company_keys("Anthropic, PBC", list(WN.values()))
assert k == {"Anthropic"}, k
assert {t: wm.company_keys(n) for t, n in WN.items()} == {"AI": {"C3.ai"}, "CRBG": {"Corebridge Financial", "Corebridge"}, "DOCU": {"DocuSign"}, "ACN": {"Accenture"},
                                                         "SIRI": {"Sirius", "Sirius XM"}, "HONA": {"Honeywell", "Honeywell Aerospace"}}
print("  ✓ {Anthropic}; C3.ai, Corebridge, DocuSign, Accenture, Sirius, Honeywell — както досега")

print("── 2. РЕАЛНО 03.12 и 04.12: заглавията от пазарния пул за ANT ──")
p3 = wm.pool_news("ANT", k, FX["pool_0312"])
assert [(x["publisher"], x["title"]) for x in p3] == [("Reuters Business", "Anthropic, others support US post-quantum encryption guidance - Reuters"),
                                                      ("CNBC", "Anthropic gives the encryption industry a scare. What investors need to know")], p3
assert p3[0]["when"] == "2026-12-03T04:07:00+00:00" and p3[0]["pool"] is True
p4 = wm.pool_news("ANT", k, FX["pool_0412"])
assert len(p4) == 5 and p4[3]["title"] == "OpenAI and Anthropic disclosures triggered US encryption warning" and p4[0]["when"] > p4[-1]["when"], [x["title"] for x in p4]
have = [{"title": "Anthropic secures Nasdaq 100 spot after volatile post-IPO ride - Reuters"}]
assert all(x["title"] != have[0]["title"] for x in wm.pool_news("ANT", k, FX["pool_0412"], have=have))
assert wm.pool_news("DOCU", wm.company_keys(WN["DOCU"]), FX["pool_0412"]) == []
print(f"  ✓ 03.12: Reuters + CNBC за post-quantum; 04.12: 5 (таванът), сред тях FT „{p4[3]['title']}“")

print("── 3. РЕАЛНО 04.12: преводът на заглавието от Yahoo вече се приема ──")
t = "Dow Jones Futures Fall, Techs Tumble On OpenAI News; Anthropic, Palo Alto Lead New Buys"
bg = "Фючърсите на Dow Jones падат, технологичните акции се сриват заради новини за OpenAI; Anthropic и Palo Alto водят новите покупки"
caps = translate.proper_caps([t] + [x[2] for x in FX["pool_0412"]])
assert translate.problems(t, bg, caps, sorted({"Anthropic,", "Anthropic, PBC"}), None) == ["ANTHROPIC,"]          # до 04.12
assert translate.problems(t, bg, caps, sorted(k), None) == []
print("  ✓ до 04.12 — „липсва: ANTHROPIC,“; сега — приет")

print("── 4. темата на деня с компанията (СИНТЕТИЧНО: една тема от реалните заглавия) ──")
th = [{"key": "Anthropic", "headline": p4[0]["title"], "source": "Reuters Business", "n_headlines": 6, "n_publishers": 3, "items": [{"title": x["title"]} for x in p4]},
      {"key": "Nvidia", "headline": "Nvidia CEO Jensen Huang to publicly testify about spy scandal", "items": [{"title": "Nvidia CEO Jensen Huang to publicly testify about spy scandal"}]}]
assert [m["key"] for m in wm.theme_marks("ANT", k, th)] == ["Anthropic"] and wm.theme_marks("ACN", {"Accenture"}, th) == []
print("  ✓ ANT → темата „Anthropic“; ACN — няма")
print("\n✅ test_watch_pool_news: всичко мина")

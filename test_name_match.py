"""
17.12.2026 (пакет 17.12, Г2): съпоставяне по име.
  • „Australia's One Nation defends leader …“ беше маркирано LYV (Live Nation) в карето на 15.12 — всяка дума от 4+ букви от името стигаше;
  • при ACN (11.12) — „Is IBM Stock Priced Right Against Its Peers?“ и „CB Insights selects Datavations …“: Accenture е само по-нататък в резюмето.
РЕАЛНО: tests/fixtures/name_match_2026-12-11_15.json. СИНТЕТИЧНО (означено): заглавията в т. 1 без „One Nation“ (проверка, че правилото не губи истинските).
Пускане: python test_name_match.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
from src import news_aggregator as na, watch_monitor as wm
FX = json.loads((ROOT / "tests" / "fixtures" / "name_match_2026-12-11_15.json").read_text(encoding="utf-8"))

print("── 1. частично име — само първата дума на името и без чужда съседна дума с главна буква ──")
m = na.priority_matchers([{"ticker": "LYV", "name": "Live Nation Entertainment"}, {"ticker": "AMT", "name": "American Tower"}, {"ticker": "PANW", "name": "Palo Alto Networks"},
                          {"ticker": "RJF", "name": "Raymond James Financial"}, {"ticker": "LLY", "name": "Lilly (Eli)"}, {"ticker": "BRK-B", "name": "Berkshire Hathaway"}])
assert na.priority_hits(FX["one_nation"]["title"], m) == [] and FX["one_nation"]["tickers"] == ["LYV"]         # РЕАЛНО: до 17.12 — LYV
for t, want in [("Live Nation faces DOJ antitrust trial", ["LYV"]), ("Palo Alto raises annual forecast", ["PANW"]), ("US FDA approves Lilly's Foundayo pill", ["LLY"]),
                ("California sues Berkshire's Pilot unit", ["BRK-B"]), ("Hanoi fast-tracks a Trump Tower project", []), ("LeBron James remembers Buffett", []),
                ("Raymond James beats estimates", ["RJF"])]:                                                      # СИНТЕТИЧНО: проверката на правилото
    assert na.priority_hits(t, m) == want, (t, na.priority_hits(t, m))
print("  ✓ „One Nation“ — не е LYV; „Live Nation“, „Palo Alto“, „Lilly's“, „Berkshire's“ — да; „Trump Tower“, „LeBron James“ — не")

print("── 2. новините на ACN (РЕАЛНО 11.12): компанията — в заглавието или в началото на резюмето ──")
keys = wm.company_keys("Accenture plc")
got = {n["title"][:40]: wm.about_company("ACN", keys, n["title"], n.get("summary") or "") for n in FX["acn_news"]}
for k, v in got.items():
    print("   ", "✓" if v else "✗", k)
assert not got["Is IBM Stock Priced Right Against Its Pe"] and not got["CB Insights selects Datavations as one o"]
assert got["Implied Volatility Surging for Accenture"] and got["Accenture (ACN) Expected to Beat Earning"] and got["Is Trending Stock Accenture PLC (ACN) a "]
assert wm.about_company("DOCU", wm.company_keys("DocuSign, Inc."), "Docusign Q3 Earnings Call Highlights") == "name"            # регистърът след първата буква
assert wm.about_company("SN", wm.company_keys("SharkNinja, Inc."), "Shark Beauty Launches LED Mask",
                        "NEEDHAM, Mass., October 26, 2026--SharkNinja, Inc. (NYSE: SN), a global product design") == "symbol"       # датата на пресрелийза
print("ВСИЧКО МИНА")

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

print("── 1б. 19.12.2026 (пакет 19.12, В1 — решено): уникалните имена пак се свързват, двусмислените — не ──")
from src import news_aggregator as _na
E1 = [{"ticker": t, "name": n} for t, n in (("DIS", "Walt Disney Company (The)"), ("SCHW", "Charles Schwab Corporation (The)"), ("JPM", "JP Morgan Chase & Co."), ("RCL", "Royal Caribbean Group"),
      ("AMT", "American Tower Corporation"), ("HRB", "H&R Block, Inc."), ("BAH", "Booz Allen Hamilton Holding Corporation"), ("LVS", "Las Vegas Sands Corp."), ("MU", "Micron Technology, Inc."),
      ("LYV", "Live Nation Entertainment, Inc."), ("FHI", "Federated Hermes, Inc."), ("RL", "Ralph Lauren Corporation"))]
MX = _na.priority_matchers(E1)
hits = lambda t: _na.priority_hits(t, MX)
# РЕАЛНО: заглавия от пуловете 13.06–18.12.2026
for title, want in (("Disney shares are nearing a once-improbable milestone", ["DIS"]), ("US judge blocks FCC from targeting Disney-owned ABC stations", ["DIS"]),
                    ("Google dives deeper into AI agents, while Disney welcomes TikTok videos", ["DIS"]), ("‘The Hunger Games’ dominates Thanksgiving box office while Disney’s ‘Hexed’ starts slow", ["DIS"]),
                    ("Schwab begins restoring Thinkorswim access after two-day outage, but cause remains unclear", ["SCHW"]),
                    ("US military kills 2 in strike on alleged drug boat in Caribbean", []), ("DeVito throws 2 TD passes, Patriots stuff Allen at goal line to preserve 26", []),
                    ("Payments firm Block agrees to $964 million US settlement over Cash App", [])):
    assert hits(title) == want, (title, hits(title))
# СИНТЕТИЧНО: Trump Tower, One Nation, Hermès; длъжност / тримесечие до името не е чуждо име
for title, want in (("Protesters gather at Trump Tower", []), ("One Nation surges in Australian poll", []), ("Hermes sales beat estimates", []), ("Vegas hosts CES", []),
                    ("Micron CEO sees tight memory supply", ["MU"]), ("Disney Q4 profit tops estimates", ["DIS"]), ("Roy Disney Foundation gives grant", [])):
    assert hits(title) == want, (title, hits(title))
print("  ✓ „Disney“ → DIS, „Schwab“ → SCHW; Caribbean, Allen, Block, Tower, Hermes, Vegas — само с пълното име")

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

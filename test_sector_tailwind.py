"""
Пакет 2 · т.1 (2026-10-03): macro_tailwind през ETF → Yahoo сектор/индустрия (config.SECTOR_ETF_YAHOO) вместо
сравнение на български имена с английски Yahoo полета; само подредба и маркер SECT✓, никога филтър.

РЕАЛНО: ротацията и картите на четири брифа (tests/fixtures/brief_2026-06-29 / 09-08 / 09-22 / 10-02.json). Реплеят върху
всичките 78 брифа (data/, само четене): старо 0 от 645 карти, ново 253 (39%), 66 от 78 дни имат поне една. СИНТЕТИЧНО —
граничните случаи. Пускане: python test_sector_tailwind.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, pathlib, json
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))

import config
from src import sector_layer, screener

BR = {d: json.loads((ROOT / f"tests/fixtures/brief_{d}.json").read_text(encoding="utf-8")) for d in ("2026-06-29", "2026-09-08", "2026-09-22", "2026-10-02")}


def old_logic(card, names):                      # старото сравнение, дословно
    keys = [s.lower() for s in names]
    return any(k in (card.get("sector", "") + card.get("industry", "")).lower() or (card.get("sector", "").lower() in k) for k in keys)


print("── мостът покрива всички ETF-и ──")
etfs = [e for e in config.SECTOR_ETFS if "PROXY" not in e]
assert all(e in config.SECTOR_ETF_YAHOO for e in etfs) and len(etfs) == 17
print("  ✓ всеки от 17-те секторни ETF-а има Yahoo сектор или индустрия")

print("── РЕАЛНИ брифове ──")
# 19.12.2026 (пакет 19.12, А3): само 11-те сектора по is_leader — подсекторите (XBI, SMH) вече не дават SECT✓ (29.06: 1 → 0 — EXEL беше само по XBI)
expected = {"2026-06-29": (14, None), "2026-09-08": (4, None), "2026-09-22": (4, None), "2026-10-02": (7, None)}
for d, (n, tw) in expected.items():
    b = BR[d]
    leaders = sector_layer.leading_sectors(b["rotation"])
    cards = b["action"] + b["watchlist"]
    assert len(cards) == n
    assert not any(old_logic(c, [l["sector"] for l in leaders]) for c in cards)            # старото: никога
    main = {l["etf"] for l in leaders} & set(config.GICS_SECTOR_ETF.values())
    for c in cards:
        m1 = sector_layer.tailwind_leaders(c, leaders)
        assert [x["etf"] for x in m1] == [e for e in [sector_layer.sector_etf(c)] if e in main], (d, c["ticker"])
b = BR["2026-10-02"]; leaders = sector_layer.leading_sectors(b["rotation"])
amd = next(c for c in b["watchlist"] if c["ticker"] == "AMD")
assert [m["etf"] for m in sector_layer.tailwind_leaders(amd, leaders)] == ["XLK"]   # само секторът (до 19.12 и SMH)
exel = next(c for c in BR["2026-06-29"]["watchlist"] + BR["2026-06-29"]["action"] if c["ticker"] == "EXEL")
assert [m["etf"] for m in sector_layer.tailwind_leaders(exel, sector_layer.leading_sectors(BR["2026-06-29"]["rotation"]))] == []   # Healthcare (XLV) не води; до 19.12 — „водещ“ по XBI
print("  ✓ SECT✓ = секторът на картата е сред водещите 11 (29.06 EXEL — вече не; 02.10 AMD → XLK)")

print("── СИНТЕТИЧНО: граници ──")
m = sector_layer.etf_matches
assert m({"sector": "Technology"}, "XLK") and m({"sector": "technology"}, "XLK") and not m({"sector": "Technology."}, "XLK")
assert m({"sector": "Technology", "industry": "Semiconductors"}, "SMH") and m({"industry": "semiconductor equipment & materials"}, "SMH")
assert not m({"sector": "Technology", "industry": "Software - Infrastructure"}, "SMH")
assert m({"sector": "Healthcare", "industry": "Biotechnology"}, "XBI") and m({"sector": "Healthcare", "industry": "Biotechnology"}, "XLV")
assert not m({"sector": "", "industry": ""}, "XLK") and not m({}, "XLK") and not m({"sector": "Technology"}, "NOPE") and not m({"sector": "Technology"}, None)
assert not m({"sector": "Technology"}, "XLE")
print("  ✓ точно съвпадение без регистър; индустриален ETF (SMH, XBI) и секторен ETF (XLV) върху една и съща карта; празни полета и непознат ETF → не")

print("── подредба и маркер: никога филтър ──")
leaders = [{"etf": "XLE", "sector": "Енергетика", "rs_chg_4w_pct": 3.25}, {"etf": "XLC", "sector": "Комуникации", "rs_chg_4w_pct": -0.5, "rs_chg_12w_pct": 4.2, "rs_at_6m_high": True}]
cards = [{"ticker": "A", "sector": "Financial Services"}, {"ticker": "B", "sector": "Energy", "markers": [{"tag": "MF✓", "title": "x"}]},
         {"ticker": "C", "sector": "Communication Services", "industry": "Telecom Services"}, {"ticker": "D", "sector": "Utilities"}]
out = screener.apply_sector_tailwind([dict(c) for c in cards], leaders)
assert [c["ticker"] for c in out] == ["B", "C", "A", "D"] and len(out) == 4                 # tailwind първи, стабилно, нищо не отпада
assert out[0]["macro_tailwind"] and out[0]["tailwind_etfs"] == ["XLE"] and not out[2]["macro_tailwind"]
assert [mk["tag"] for mk in out[0]["markers"]] == ["MF✓", "SECT✓"]                         # маркерът се добавя към съществуващите
assert out[0]["markers"][1]["title"] == "Водещ сектор: Енергетика (XLE, RS +3.2% за 4 седм.)"
assert out[1]["markers"][0]["title"] == "Водещ сектор: Комуникации (XLC, RS -0.5% за 4 седм. и +4.2% за 12 седм., RS на 6-месечен връх)"
# само български имена (стар извикващ) → пак работи през обратното съпоставяне
out = screener.apply_sector_tailwind([dict(c) for c in cards], None, ["Енергетика"])
assert [c["ticker"] for c in out][:1] == ["B"] and out[0]["tailwind_etfs"] == ["XLE"]
# без водещи сектори → без промяна (нищо не се филтрира, нищо не се добавя)
same = screener.apply_sector_tailwind([dict(c) for c in cards], [], [])
assert [c["ticker"] for c in same] == ["A", "B", "C", "D"] and "macro_tailwind" not in same[0] and same[0]["sector_etf"] == "XLF"
print("  ✓ tailwind картите са първи (стабилно), броят не се променя, маркерът SECT✓ се добавя към другите маркери със сектор и RS; без лидери — без промяна")
print("── 19.12.2026 (пакет 19.12, А3): един източник на сектор ──")
# РЕАЛНО: полетата на Yahoo за CPAY и REGN и ротацията (XBI, XLV) — от брифа на 18.12.2026; секторът на GICS — от data/universe.json (таблиците на индексите)
from src import render
U = {"CPAY": "Financials", "REGN": "Health Care", "GRMN": "Consumer Discretionary"}
cpay = {"ticker": "CPAY", "sector": "Technology", "industry": "Software - Infrastructure"}
regn = {"ticker": "REGN", "sector": "Healthcare", "industry": "Biotechnology"}
rot = [{'etf': 'XBI', 'sector': 'Биотех', 'rs_chg_4w_pct': 12.38, 'rs_chg_12w_pct': 9.12, 'rs_at_6m_high': False, 'leading': True, 'confirmed_laggard': False},
       {'etf': 'XLV', 'sector': 'Здравеопазване', 'rs_chg_4w_pct': -0.35, 'rs_chg_12w_pct': 13.15, 'rs_at_6m_high': False, 'leading': False, 'confirmed_laggard': False}]
assert sector_layer.sector_etf(cpay, U) == "XLF" and sector_layer.sector_etf(regn, U) == "XLV" and sector_layer.sector_etf({"ticker": "GRMN", "sector": "Technology"}, U) == "XLY"
assert sector_layer.sector_etf(cpay, {}) == "XLK" and sector_layer.sector_etf({"ticker": "?"}, {}) is None        # без GICS — по Yahoo; непознат → None
screener.LAST_UNIVERSE_SECTOR.clear(); screener.LAST_UNIVERSE_SECTOR.update(U)
o = {c["ticker"]: c for c in screener.apply_sector_tailwind([dict(cpay), dict(regn)], sector_layer.leading_sectors(rot))}
assert not o["REGN"]["macro_tailwind"] and not o["REGN"].get("markers") and o["CPAY"]["sector_etf"] == "XLF"
screener.LAST_UNIVERSE_SECTOR.clear()                                                  # секторът остава в картата — страницата не го търси наново
assert "Здравеопазване (XLV)" in render.why_here(o["REGN"]) and "водещ" not in render.why_here(o["REGN"]) and "(XLF)" in render.why_here(o["CPAY"])
assert 'sector = c.get("sector_etf") or c.get("sector", "Unknown")' in (ROOT / "src" / "main.py").read_text(encoding="utf-8")        # MAX_PER_SECTOR — същият сектор
print("  ✓ CPAY — XLF навсякъде; REGN — XLV, не е водещ")

print()
print("Всички тестове минаха.")

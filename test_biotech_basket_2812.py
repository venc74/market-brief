"""
23.12.2026 (пакет 28.12, В1): кошницата на темата „Биотехнологии“ — съставът на ARKG и XBI (месечно), профилите от Yahoo (индустрия, собствен кандидат, услуги,
размер), кой е вън и защо, проверката на покритието (НЕ списък в кода).

РЕАЛНО: tests/fixtures/biotech_arkg_2026-12-23.csv — съставът на ARKG от ARK (config.BIOTECH_FUNDS["ARKG"]), свален 23.12.2026 вечерта, „12/23/2026“ (SHA-256 6a25ca7597a81a74…);
        tests/fixtures/biotech_xbi_2026-12-22.xlsx — позициите на XBI от SSGA (config.BIOTECH_FUNDS["XBI"]), свалени 23.12.2026, „As of 22-Dec-2026“ (SHA-256 a694becae11e1ced…);
        tests/fixtures/biotech_yahoo_qs_2026-12-23.json — отговорите на Yahoo quoteSummary за SDGR, CMPS, CSBR, CAI, GRAL, ABBV (23.12);
        tests/fixtures/biotech_profiles_2026-12-23.json — профилите (производни от Yahoo, 23.12) на 172-те имена от фондовете и тикърите от новините.
СИНТЕТИЧНО (означено): функциите за теглене в refresh_funds (връщат реалните файлове или грешка).
Без мрежа, без data/. Пускане: python test_biotech_basket_2812.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib, tempfile, datetime as dt
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_bio_basket_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import biotech as bt

FX = ROOT / "tests" / "fixtures"
print("── съставът на фондовете (РЕАЛНО) ──")
asof_a, arkg = bt.parse_arkg((FX / "biotech_arkg_2026-12-23.csv").read_text(encoding="utf-8"))
asof_x, xbi = bt.parse_xbi((FX / "biotech_xbi_2026-12-22.xlsx").read_bytes())
ta, tx = {r["ticker"] for r in arkg}, {r["ticker"] for r in xbi}
print(f"  ARKG {asof_a}: {len(arkg)} дружества · XBI {asof_x}: {len(xbi)} · в двата: {len(ta & tx)}")
assert asof_a == "2026-12-23" and asof_x == "2026-12-22"
assert 30 <= len(arkg) <= 40 and 140 <= len(xbi) <= 160 and len(ta & tx) >= 10
assert all(bt._US_T.fullmatch(t) for t in ta | tx), "редът с парите и фондовете без тикър — вън"
assert "ANT" in ta, "ARKG държи и Anthropic (ANT) — изключва го индустрията (Software), не списък"

print("── проверката на покритието (В1: НЕ списък в кода) ──")
cover = ["RXRX", "SDGR", "RLAY", "ABCL", "ABSI", "GENB", "CRSP", "BEAM", "NTLA", "PRME", "WVE", "BNTX"]
inside = [t for t in cover if t in ta | tx]
print("  във фондовете:", ", ".join(f"{t} ({'ARKG' if t in ta else ''}{'+' if t in ta and t in tx else ''}{'XBI' if t in tx else ''})" for t in inside))
print("  извън тях (само през новите имена от новините):", ", ".join(t for t in cover if t not in inside))
assert set(inside) == {"RXRX", "SDGR", "RLAY", "ABSI", "GENB", "CRSP", "BEAM", "NTLA", "PRME"}
import re
code = (ROOT / "src" / "biotech.py").read_text(encoding="utf-8") + "".join(l for l in (ROOT / "config.py").read_text(encoding="utf-8").splitlines(True) if l.startswith("BIOTECH"))
assert not re.search(r"[\"'](?:" + "|".join(cover) + r")[\"']", code), "тикър от проверката на покритието като низ в кода — кошницата е от фондовете и новините"

print("── профилът от Yahoo (РЕАЛНИ отговори) ──")
qs = json.loads((FX / "biotech_yahoo_qs_2026-12-23.json").read_text(encoding="utf-8"))["responses"]
P = {t: bt.profile_from(j, "2026-12-23") for t, j in qs.items()}
for t, p in P.items():
    print(f"  {t:5} {p['industry'][:30]:30} keep={p['keep']!s:18} service={p['service']!s:20} ai={p['ai']!s:24} → {bt.exclusion(p) or 'в темата'}")
assert P["SDGR"]["keep"] and bt.exclusion(P["SDGR"]) is None, "SDGR — Health Information Services, но с клинични програми — остава"
assert P["CMPS"]["keep"] and bt.exclusion(P["CMPS"]) is None, "CMPS — Medical Care Facilities, но фаза III — остава"
assert bt.exclusion(P["CSBR"]).startswith("услуги") and bt.exclusion(P["CAI"]).startswith("услуги"), "изследвания / профилиране по договор — вън"
assert bt.exclusion(P["GRAL"]).startswith("индустрия в Yahoo: Diagnostics") and bt.exclusion(P["ABBV"]) == "голям фармацевт"
assert P["SDGR"]["ai"] and P["CAI"]["ai"] and not P["GRAL"]["ai"], "ИИ — по описанието"
assert bt.profile_from({}, "2026-12-23") is None and bt.exclusion(None) is None, "без профил — не изключваме на сляпо"
# извънборсов / под прага
assert bt.size_cut("X", {"exchange": "Other OTC", "price": 50, "cap_usd": 5e9}) == "извънборсов (OTC)"
assert bt.size_cut("X", {"price": 0.43}).startswith("под $1") and bt.size_cut("X", {"price": 5, "cap_usd": 50e6}).startswith("капитализация $50")
assert bt.size_cut("X", {"price": 5, "cap_usd": 150e6}) is None and config.BIOTECH_MIN_CAP_USD == 100e6
assert bt.outside(None) == "без профил от Yahoo" and bt.outside({"industry": "Medical Devices"}).startswith("не е биотех") and bt.outside({"industry": "Biotechnology"}) is None

print("── кошницата: слята, кой е вън и защо (РЕАЛНО) ──")
prof = json.loads((FX / "biotech_profiles_2026-12-23.json").read_text(encoding="utf-8"))["profiles"]
basket = {"funds": {"ARKG": {"as_of": asof_a, "rows": arkg}, "XBI": {"as_of": asof_x, "rows": xbi}}, "profiles": prof}
keep, cut = bt.members(basket)
why = {m["ticker"]: m["reason"] for m in cut}
print(f"  в кошницата: {len(keep)} · вън: {len(cut)}")
for k in sorted({w.split(':')[0].split(' (')[0] for w in why.values()}):
    print(f"   {k}: " + ", ".join(sorted(t for t, w in why.items() if w.split(':')[0].split(' (')[0] == k)))
assert {why.get(t) for t in ("ABBV", "AMGN", "BIIB", "GILD", "LLY")} == {"голям фармацевт"}
assert all(why.get(t, "").startswith("индустрия в Yahoo") for t in ("ILMN", "GH", "NTRA", "PACB", "TXG", "TEM", "ANT"))
assert why.get("CAI", "").startswith("услуги") and why.get("GERN", "").startswith("под $1")
kt = {m["ticker"] for m in keep}
assert {"SDGR", "CMPS", "RXRX", "CRSP", "BEAM", "NTLA", "ALKS", "NBIX", "UTHR"} <= kt, "Specialty & Generic и изключенията по описанието — в кошницата"
assert 135 <= len(keep) <= 150 and len(keep) + len(cut) == len(ta | tx)
m = next(m for m in keep if m["ticker"] == "GENB")
assert m["src"] == ["ARKG"] and m["ai"], "GENB — ИИ по описанието (machine learning)"

print("── месечното опресняване и паднал фонд (СИНТЕТИЧНИ функции за теглене) ──")
calls = []
def ok(f):
    calls.append(f)
    return {"as_of": asof_a if f == "ARKG" else asof_x, "rows": arkg if f == "ARKG" else xbi}
b = bt.refresh_funds({}, dt.date(2026, 12, 23), ok)
assert calls == ["ARKG", "XBI"] and b["funds"]["XBI"]["fetched"] == "2026-12-23"
bt.refresh_funds(b, dt.date(2026, 12, 28), ok)
assert calls == ["ARKG", "XBI"], "същият месец — не се тегли пак"
bt.refresh_funds(b, dt.date(2027, 1, 4), lambda f: {"error": "HTTP 503"} if f == "XBI" else ok(f))
assert b["funds"]["XBI"]["error"] == "HTTP 503" and len(b["funds"]["XBI"]["rows"]) == len(xbi) and b["funds"]["XBI"]["as_of"] == asof_x, "паднал фонд — старият състав с датата"
assert bt.fetch_fund("XBI", get=lambda u: b"<html>not a spreadsheet</html>").get("error"), "HTML вместо xlsx — грешка, не празна кошница"
assert bt.fetch_fund("ARKG", get=lambda u: "date,fund,company,ticker,cusip,shares,market value ($),weight (%)\n".encode()).get("error")
print("OK")

"""
22.12.2026 (пакет 22.12, В2): кошницата „Роботика“ — само акции, едно дружество веднъж, чуждите с тикъра като в Yahoo, връзката с наблюдаваните 6324.T / 2049.TW / 6481.T.

РЕАЛНО: tests/fixtures/robotics_koid_2026-12-18.csv, robotics_botz_2026-12-18.csv, robotics_robo_2026-12-19.html (съставите); robotics_yahoo_check_2026-12-22.json —
         проверката срещу Yahoo на 22.12 (кои кандидат-тикъри имат дневни бари). СИНТЕТИЧНО (означено): брифът с наблюдаваните, старият запис без schema.
Без мрежа, без data/. Пускане: python test_robotics_basket_2212.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib, tempfile, datetime as dt
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_rob_basket_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import robotics as rb, render

FX = ROOT / "tests" / "fixtures"
MOV = json.loads((FX / "robotics_moves_2026-12.json").read_text(encoding="utf-8"))
KNOWN = set(MOV["2026-12-18"]) | {"NVDA", "TSLA"}
TXT = {"KOID": "robotics_koid_2026-12-18.csv", "BOTZ": "robotics_botz_2026-12-18.csv", "ROBO": "robotics_robo_2026-12-19.html"}
F = {f: rb.PARSERS[f]((FX / p).read_text(encoding="utf-8"), KNOWN) for f, p in TXT.items()}
CHECK = json.loads((FX / "robotics_yahoo_check_2026-12-22.json").read_text(encoding="utf-8"))["check"]

print("── 1. само акции: „Nasdaq 100 E-mini Mar27“ (BOTZ) — вън (РЕАЛНО) ──")
assert not any("E-MINI" in r["name"].upper() for r in F["BOTZ"][1]) and len(F["BOTZ"][1]) == 80
old = {"funds": {"BOTZ": {"rows": [{"name": "NASDAQ 100 E-MINI MAR27", "weight": 0.24, "local": "NQH7 Index"}, {"name": "FANUC CORP", "weight": 4.0, "local": "6954 JP"}]}}}  # записаният състав
assert [m["name"] for m in rb.members(old)] == ["Fanuc"], rb.members(old)
print("  ✓ и в записания отпреди състав")

print("── 2. тикърите като в Yahoo (кандидатите — чиста функция) ──")
C = rb.yahoo_candidates
assert C("6134 JP") == ["6134.T"] and C("2395 TT") == ["2395.TW"] and C("688297 C1") == ["688297.SS"] and C("002747 C2") == ["002747.SZ"]
assert C("EKTAB SS") == ["EKTA-B.ST"] and C("HEXAB", "SE0015961909") == ["HEXA-B.ST"] and C("2590 HK") == ["2590.HK"] and C("700 HK") == ["0700.HK"]
assert C("6324", "JP3765150002") == ["6324.T"] and C("2049", "TW0002049004") == ["2049.TW"] and C("277810", "KR7277810008") == ["277810.KS", "277810.KQ"]
assert C("9880", "CNE100006CQ4", "UBTECH ROBOTICS CORP LTD-H") == ["9880.HK"] and C("688836", "CNE100007WT4", "UNITREE ROBOTICS (YUSHU TECHNOLOGY CO LTD-A)") == ["688836.SS"]
assert C("002472", "CNE100000TF4", "ZHEJIANG SHUANGHUAN DRIVEL-A") == ["002472.SZ"] and C("STMMI", "NL0000226223") == ["STMMI.AS", "STMMI.MI", "STMMI.PA"]
assert C("6324") == [] and C("") == [], "без борса и без ISIN — без тикър (по-добре, отколкото грешен)"
print("  ✓ 6134 JP → 6134.T · EKTAB SS → EKTA-B.ST · 6324 + JP-ISIN → 6324.T · UBTECH -H → 9880.HK · без ISIN → нищо")

print("── 3. проверката срещу Yahoo и сливането (РЕАЛНО 22.12) ──")
B = {"funds": {f: {"as_of": a, "fetched": "2026-12-22", "rows": r, "schema": 2} for f, (a, r) in F.items()}}
before = len(rb.members(copy.deepcopy({"funds": {f: {"rows": [{k: v for k, v in x.items() if k != "isin"} for x in r]} for f, (a, r) in F.items()}})))
st = rb.resolve_yahoo(B, lambda syms: {x: CHECK.get(x, False) for x in syms})
assert st["unresolved"] == ["SHA"] and st["error"] is None, st
M = rb.members(B)
by = {m["name"]: m for m in M}
fuji = [m for m in M if m.get("local") == "6134 JP"]
assert len(fuji) == 1 and fuji[0]["name"] == "Fuji" and fuji[0]["src"] == ["BOTZ", "ROBO"] and fuji[0]["yahoo"] == "6134.T", fuji
for name, y in (("Harmonic Drive Systems", "6324.T"), ("Hiwin Technologies", "2049.TW"), ("THK", "6481.T"), ("Hexagon", "HEXA-B.ST"), ("Ubtech Robotics", "9880.HK"),
                ("Stmicroelectronics", "STMMI.MI"), ("Unitree Robotics", "688836.SS")):
    assert by[name].get("yahoo") == y, (name, by[name])
assert by["Harmonic Drive Systems"]["src"] == ["KOID", "BOTZ", "ROBO"] and by["Schaeffler"]["yahoo"] == "SHA0.DE"   # KOID „SHA“ — без данни; ROBO „SHA0 GR“ — SHA0.DE
assert sum(1 for m in M if m.get("ticker")) == 59 and sum(1 for m in M if m.get("yahoo")) == 98 and len(M) == 157, (len(M), sum(1 for m in M if m.get("yahoo")))
print(f"  ✓ {len(M)} дружества (без E-mini, Fuji веднъж); 59 в САЩ, 98 с тикър в Yahoo (Schaeffler — SHA0.DE от ROBO; „SHA“ на KOID няма данни)")
# провал на проверката → нищо не се записва
B2 = {"funds": copy.deepcopy(B["funds"])}
assert rb.resolve_yahoo(B2, lambda s: 1 / 0)["error"] == "ZeroDivisionError" and B2["yahoo"] == {}
# вторият път — без нова проверка
assert rb.resolve_yahoo(B, lambda s: 1 / 0)["checked"] == 0

print("── 4. стар запис (без ISIN) → съставът се тегли пак веднъж (СИНТЕТИЧНО — датите) ──")
calls = []
oldb = {"funds": {f: {"as_of": a, "fetched": "2026-12-19", "rows": r} for f, (a, r) in F.items()}}
rb.refresh_funds(oldb, dt.date(2026, 12, 22), KNOWN, lambda f, d, k: calls.append(f) or {"as_of": F[f][0], "rows": F[f][1]})
assert calls == ["KOID", "BOTZ", "ROBO"] and all(d["schema"] == 2 for d in oldb["funds"].values())
calls.clear(); rb.refresh_funds(oldb, dt.date(2026, 12, 23), KNOWN, lambda f, d, k: calls.append(f) or {})
assert calls == []

print("── 5. връзката с наблюдаваните: 6324.T / 2049.TW / 6481.T — белегът „Роботика“ и „наблюдаван“ в списъка (СИНТЕТИЧЕН бриф) ──")
brief = {"robotics": {"members": M, "news": {"ok": True, "stories": []}, "basket": {"n": len(M), "n_us": 59, "n_yahoo": 98}},
         "watch": [{"ticker": "6324.T"}, {"ticker": "2049.TW"}, {"ticker": "6481.T"}]}
c = render.robotics_ctx(brief)
assert {"6324.T", "2049.TW", "6481.T"} <= set(c["tags"])
w = {m.get("yahoo") for m in c["members"] if m.get("watched")}
assert w == {"6324.T", "2049.TW", "6481.T"}, w
assert c["basket"].startswith("Кошница: 157 дружества, 59 от тях търгувани в САЩ, 98 — на чужди борси, с тикъра в Yahoo"), c["basket"]
print("  ✓", c["basket"][:110])
print("OK")

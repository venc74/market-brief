"""
17.12.2026 (пакет 17.12, А4): при застоял ден броячите не се местят без нова сесия. На 16.12 Yahoo не обнови бара за 15.12: „Дни“ на радара порасна с 1 (WELL 3 → 4,
USFD 14 → 15 …), GLB „валиден до“ се премести (GWW 28.12 → 29.12, LYV 31.12 → 04.01), а „Засегнати карти“ казваше само CANSLIM / Kullamägi / GLB.
Сега: „Дни“ = различните сесии на данните в поредицата (watchlist_exits.radar_days + thermometer.brief_data_date); GLB „валиден до“ — от сесията след последния бар
(render.novelty_row, data_session); „Засегнати карти“ — по секции, и EP, наблюдаваните, отворените записи в книгите (bar_freshness.universe с {секция: тикъри}).

РЕАЛНО: tests/fixtures/stale_day_counters_2026-12.json — action + watchlist, radar_days и bar_freshness от брифовете 16.11–17.12; GLB картите и novelty от 16.12.
СИНТЕТИЧНО (означено): брифовете във временната папка съдържат само тези полета; т. 3 — датите на последния бар (всички 14.12 — както на 16.12: 918 от 918) и секциите.
Пускане: python test_stale_day_counters.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib, tempfile, datetime as dt
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_staledays_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import watchlist_exits as we, render, bar_freshness as bfm

FX = json.loads((ROOT / "tests" / "fixtures" / "stale_day_counters_2026-12.json").read_text(encoding="utf-8"))
S = {s["date"]: s for s in FX["snaps"]}
for s in FX["snaps"]:
    b = {"date": s["date"], "watchlist": [{"ticker": t} for t in s["tickers"]]}
    if s["bar_freshness"]:
        b["bar_freshness"] = s["bar_freshness"]
    (config.DATA_DIR / f"{s['date']}.json").write_text(json.dumps(b), encoding="utf-8")

print("── 1. РЕАЛНО: „Дни“ на радара на 15.12, 16.12 и 17.12 ──")
d15 = we.radar_days(S["2026-12-15"]["tickers"], "2026-12-15")
assert d15 == S["2026-12-15"]["radar_days"], (d15, S["2026-12-15"]["radar_days"])          # обикновен ден — както е записано
d16 = we.radar_days(S["2026-12-16"]["tickers"], "2026-12-16", today_session="2026-12-14")
rec16 = S["2026-12-16"]["radar_days"]
assert all(d16[t] == rec16[t] - 1 for t in d16), (d16, rec16)                               # 16.12 — същата сесия (14.12) като 15.12: без +1
assert d16["WELL"] == 3 and d16["USFD"] == 14
d17 = we.radar_days(S["2026-12-17"]["tickers"], "2026-12-17")
assert d17["WELL"] == 4 and d17["USFD"] == 15 and all(d17[t] == S["2026-12-17"]["radar_days"][t] - 1 for t in d17)
print(f"  ✓ 16.12: WELL {rec16['WELL']} → {d16['WELL']}, USFD {rec16['USFD']} → {d16['USFD']} (като 15.12); 17.12: WELL {d17['WELL']}, USFD {d17['USFD']}")

print("── 2. РЕАЛНО: GLB „валиден до“ на 16.12 — както на 15.12 ──")
b16 = {"date": "2026-12-16", "glb_candidates": FX["glb16"], "novelty": FX["novelty16"], "bar_freshness": {"ok": False, "data_from": "2026-12-14"}}
old = {r["ticker"]: r["valid"] for s in ("glb_classic", "glb_momentum") for r in render.novelty_ctx(b16)[s]["old"]}
assert old["GWW"] == "28.12" and old["LYV"] == "31.12", old                               # до 17.12: 29.12 и 04.01
b16n = dict(b16, bar_freshness={"ok": True, "data_from": None})
oldn = {r["ticker"]: r["valid"] for s in ("glb_classic", "glb_momentum") for r in render.novelty_ctx(b16n)[s]["old"]}
assert oldn["GWW"] == "29.12" and oldn["LYV"] == "04.01", oldn                            # без застоял бар — котвата е днес (поведението до 17.12)
print(f"  ✓ GWW {old['GWW']}, LYV {old['LYV']} (без застоялия бар — {oldn['GWW']} и {oldn['LYV']})")

print("── 3. СИНТЕТИЧНО (датите): „Засегнати карти“ — по секции ──")
bfm.LAST_DIAG.clear(); bfm.LAST_DIAG.update(ok=False, expected="2026-12-15", data_from="2026-12-14")
last = {t: "2026-12-14" for t in ("WELL", "GWW", "ABNB", "KLAR", "ACN", "YUM", "SN")}
u = bfm.universe(last, {"CANSLIM": ["WELL", "GWW"], "Kullamägi": ["ABNB"], "GLB": ["GWW", "YUM"], "EP": [], "наблюдаваните": ["ACN", "KLAR", "ANT"],
                        "книгите (отворени)": ["SN"]}, dt.date(2026, 12, 16))
assert u["stale_cards"] == ["WELL", "GWW", "ABNB", "YUM", "ACN", "KLAR", "SN"] and "EP" not in u["stale_by_section"]
m = bfm.message(bfm.LAST_DIAG)
assert "Засегнати карти: CANSLIM — WELL, GWW; Kullamägi — ABNB; GLB — GWW, YUM; наблюдаваните — ACN, KLAR; книгите (отворени) — SN." in m, m
u2 = bfm.universe(last, ["WELL", "ABNB"], dt.date(2026, 12, 16))                               # стар формат — списък
assert u2["stale_cards"] == ["WELL", "ABNB"] and "stale_by_section" not in u2
print("  ✓ „Засегнати карти: CANSLIM — …; Kullamägi — …; GLB — …; наблюдаваните — …; книгите (отворени) — …“")
print("ВСИЧКО МИНА")

"""
22.12.2026 (пакет 22.12, Д1): заглавията под групата в „Движение на деня“ — и по речника на групата (config.GROUP_WORDS: чипове, оборудване, експортен контрол),
с етикет „по темата“ (никога „причина“). На 22.12 KLAC / LRCX / AMAT (−6–7% в премаркета) — „заглавия … няма“, а законът за износа на чипове беше тема №2.

РЕАЛНО: tests/fixtures/group_words_2026-12-22.json — пулът зад карето в 15:05 на 22.12 и груповото движение, както е записано.
СИНТЕТИЧНО (означено): рамката на страницата (tests/fixtures/brief_2026-10-19.json).
Без мрежа, без data/. Пускане: python test_group_words_2212.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, re, io, html, contextlib, pathlib, tempfile
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_gw2212_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import group_moves as gm, render

FX = json.loads((ROOT / "tests" / "fixtures" / "group_words_2026-12-22.json").read_text(encoding="utf-8"))
rec = {r["group"]: r for r in FX["group_moves"]["rows"]}
assert rec["Semiconductor Materials & Equipment"]["headlines"] == [], "записано на 22.12: под оборудването — нищо"
grps = gm.groups(FX["industry"])
eq = grps["gics:Semiconductor Materials & Equipment"]
assert "export control" in eq["words"] and "chip" in eq["words"]
h = gm.headlines(rec["Semiconductor Materials & Equipment"], FX["pool"], words=eq["words"])
print("── РЕАЛНО 22.12, Semiconductor Materials & Equipment (8 от 9, −5.6% до −7.1%) ──")
for x in h:
    print("   ", x["by"], "|", x["source"], "|", x["title"])
assert len(h) == config.GROUP_MOVE_HEADLINES and all(x["by"] == "theme" for x in h)
assert all(re.search(r"(?i)chip|export control", x["title"]) for x in h)
assert any("export" in x["title"].lower() for x in h)
sm = gm.headlines(rec["Semiconductors"], FX["pool"], words=grps["gics:Semiconductors"]["words"])
assert sm[0]["by"] == "names" and sm[0]["tickers"] == ["AMD"] and all(x["by"] == "theme" for x in sm[1:]), sm
print("  ✓ преди — „няма“; след — 4 заглавия по темата (законът за износа на чипове); при Semiconductors — първо заглавието с AMD (по името), после по темата")
assert gm.groups({"AAPL": "Technology Hardware, Storage & Peripherals", "XOM": "Integrated Oil & Gas"})["gics:Integrated Oil & Gas"]["words"] == []

print("── одитът (СИНТЕТИЧНА рамка) ──")
fr = json.loads((ROOT / "tests" / "fixtures" / "brief_2026-10-19.json").read_text(encoding="utf-8"))
blk = copy.deepcopy(FX["group_moves"]); blk["rows"][0]["headlines"] = h
fr["preopen"] = {"date": "2026-12-22", "time_ny": "09:05", "time_berlin": "15:05", "ok": True, "gaps": [], "levels": [], "watch": [], "notes": [], "group_moves": blk}
with contextlib.redirect_stdout(io.StringIO()):
    render.render_dashboard(fr, publish=False)
aud = (config.DOCS_DIR / "audit.html").read_text(encoding="utf-8")
txt = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", aud)))
assert f"по темата: „{h[0]['title']}“" in txt, txt[txt.find("Движение на деня"):][:600]
assert "причина" not in txt[txt.find("Движение на деня"):txt.find("Движение на деня") + 3000]
print("  ✓ „по темата: „…““ под реда; думата „причина“ — никъде в блока")
print("OK")

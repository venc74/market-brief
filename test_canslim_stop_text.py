"""
11.12.2026 (пакет 11.12, В1): стопът на CANSLIM картата — „Стоп: $227.15 или 8% под цената на влизане — по-високото“ объркваше: $227.15 е структурният стоп, а стопът на
картата е $230.96 (8% под входа $251.04 е по-високото). Сега: „Стоп: структурен $227.15 · 8% под входа $230.96 → стоп $230.96 (по-високото; при вход над $251.04 — 8%
под реалния вход)“ — кой е кой и че книгите смятат 8% от реалния вход (trade_sim.fill_stop). Стар бриф (старият текст) — както преди.

РЕАЛНО: tests/fixtures/canslim_stop_morn_2026-12-11.json — картата MORN от брифа на 11.12. СИНТЕТИЧНО: структурният е по-високият (т. 2); рамката на страницата.
Пускане: python test_canslim_stop_text.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib, tempfile, io, contextlib, re, html as _h, datetime as dt
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_canslim_stop_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import sizing, setup_rules, trade_levels, render

C = json.loads((ROOT / "tests" / "fixtures" / "canslim_stop_morn_2026-12-11.json").read_text(encoding="utf-8"))["card"]
flat = lambda s: re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", s)))
NEW = "структурен $227.15 · 8% под входа $230.96 → стоп $230.96 (по-високото; при вход над $251.04 — 8% под реалния вход)"

print("── 1. РЕАЛНО: MORN 11.12 — планът наново от картата ──")
pv = sizing.buy_stop_preview(C, 0.5, dt.date(2026, 12, 11))
assert (pv["entry_mid"], pv["struct_stop"], pv["stop_loss"], pv["stop_capped"]) == (251.04, 227.15, 230.96, True), pv
assert pv["stop_basis"] == NEW, pv["stop_basis"]
assert C["plan_preview"]["stop_basis"] == "стоп: $227.15 или 8% под цената на влизане — по-високото"           # какво показа брифът
lv = trade_levels.canslim_levels(pv, C["levels"]["adr_pct"], 0.5, "вход при задействане (buy-stop)")
assert lv["stop_source_text"] == NEW and lv["stop"] == 230.96
print(f"  ✓ {NEW}")

print("── 2. СИНТЕТИЧНО: структурният е по-високият → той е стопът ──")
assert setup_rules.stop_text(240.0, 251.04) == "структурен $240.00 · 8% под входа $230.96 → стоп $240.00 (по-високото; при вход над $251.04 — 8% под реалния вход)"
assert setup_rules.stop_text(227.15) == "стоп: $227.15 или 8% под цената на влизане — по-високото"                 # без входа — старият текст
print("  ✓ структурен $240.00 → стоп $240.00")

print("── 3. Картата и имейлът (СИНТЕТИЧНО: рамката на брифа от 19.10) ──")
b = copy.deepcopy(json.loads((ROOT / "tests" / "fixtures" / "brief_2026-10-19.json").read_text(encoding="utf-8")))
card = {**copy.deepcopy(b["watchlist"][0]), **copy.deepcopy(C)} if b.get("watchlist") else copy.deepcopy(C)
card["plan_preview"], card["levels"] = pv, lv
b["watchlist"] = [card]
with contextlib.redirect_stdout(io.StringIO()):
    page = flat(render.render_dashboard(b, publish=False))
    mail = flat(render.render_email(b))
assert "Стоп: " + NEW in page, page[page.find("MORN"):page.find("MORN") + 600]
old = copy.deepcopy(b); old["watchlist"][0]["plan_preview"] = C["plan_preview"]; old["watchlist"][0]["levels"] = C["levels"]
with contextlib.redirect_stdout(io.StringIO()):
    old_page = flat(render.render_dashboard(old, publish=False))
assert "Стоп: $227.15 или 8% под цената на влизане — по-високото" in old_page and "структурен $227.15" not in old_page            # стар бриф — както преди
print("  ✓ страницата: «Стоп: " + NEW[:60] + "…»; стар бриф — старият текст")
assert "стоп $230.96" in mail      # 20.12.2026 (пакет 20.12): подробностите са в одитната страница, не в имейла
print("  ✓ имейлът — същият ред")
print("\n✅ test_canslim_stop_text: всичко мина")

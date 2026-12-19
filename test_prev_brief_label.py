"""
17.12.2026 (пакет 17.12, Д1): „вчера“ в понеделник → „предишния бриф“ навсякъде. На 14.12 (понеделник): „Отпаднаха от вчера: MORN …“, „Излязоха от …: MORN … (вчера: под pivot —
чака buy-stop)“ — а предишният бриф е от петък 11.12; имейлът — „Вчера, премаркет в 09:05 Ню Йорк: CORT …“ (сесията 11.12).
РЕАЛНО: tests/fixtures/prev_brief_label_2026-12-14.json. СИНТЕТИЧНО (означено): денят след (15.12 срещу 14.12) — за „вчера“.
Пускане: python test_prev_brief_label.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, re, copy, io, contextlib, tempfile, pathlib
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_prevlbl_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import render, watchlist_exits as wx
FX = json.loads((ROOT / "tests" / "fixtures" / "prev_brief_label_2026-12-14.json").read_text(encoding="utf-8"))
assert wx.label(FX["watchlist_exits"], "2026-12-14") == "предишния бриф (11.12)" and wx.label(FX["watchlist_exits"], "2026-12-14", short=True) == "в предишния бриф, 11.12"
assert wx.label({"from": "2026-12-14"}, "2026-12-15", short=True) == "в предишния бриф, 14.12" and wx.label({}, "2026-12-15") == "предишния бриф"          # СИНТЕТИЧНО: денят след; без дата
assert wx.label({"from": "2026-12-17"}, "2026-12-18") == "предишния бриф (17.12)"                  # 19.12.2026 (пакет 19.12, Г6) — РЕАЛНО: брифът от 18.12 казваше „от вчера (17.12)“
assert render._session_word("2026-12-11", "2026-12-14") == "Последната сесия (11.12)" and render._session_word("2026-12-14", "2026-12-15") == "Вчера"
nov = copy.deepcopy(FX["novelty"])
for v in nov.values():
    v["prev_date"] = "2026-12-11"                                                           # брифът от 14.12 е отпреди полето — датата на предишния бриф (реално: 11.12)
B = json.loads((ROOT / "tests" / "fixtures" / "brief_2026-10-19.json").read_text(encoding="utf-8"))
b = copy.deepcopy(B)
b.update(date=FX["date"], novelty=nov, watchlist_exits=FX["watchlist_exits"])
with contextlib.redirect_stdout(io.StringIO()):
    page = render.render_dashboard(b, publish=False)
txt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", page))
assert "Излязоха от предишния бриф (11.12): MORN" in txt and "(в предишния бриф, 11.12: под pivot — чака buy-stop)" in txt, txt[txt.find("Излязоха"):][:300]
assert "(вчера:" not in txt and "Отпаднаха от вчера" not in txt
ctx = render.novelty_ctx(b)
assert ctx["canslim"]["prev_label"] == "предишния бриф (11.12)", ctx["canslim"]["prev_label"]
print("  ✓ 14.12: „Излязоха от предишния бриф (11.12)“, „(в предишния бриф, 11.12: …)“, „Отпаднаха от предишния бриф (11.12)“")
print("ВСИЧКО МИНА")

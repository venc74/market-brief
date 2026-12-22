"""
10.12.2026 (пакет 10.12, А2): „Движение на деня / на предишната сесия“ — когато никоя група не минава праговете, ред „няма група над праговете“ (с броя проверени тикъри и
коя група е била най-близо), не тишина. Живите пускания 08–10.12 (сутрин и 15:05) — всичките 6 без група: редът липсваше и не се разбираше дали правилото е работило.

РЕАЛНО: tests/fixtures/group_moves_2026-12-03.json — премаркетът в 09:05 Ню Йорк и денят за 23 сесии (03.11–04.12), подиндустриите и универсът (04.12);
         tests/fixtures/brief_2026-10-19.json — рамката на страницата.
СИНТЕТИЧНО (означено на реда): блокът без полето "closest" (както в брифовете 08–10.12) и блокът без цени.
Без мрежа. Пускане: python test_group_moves_none.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib, copy, io, contextlib, re, tempfile, html as _h
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_gm_none_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"; config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import group_moves as gm, render

FX = json.loads((ROOT / "tests" / "fixtures" / "group_moves_2026-12-03.json").read_text(encoding="utf-8"))
B = json.loads((ROOT / "tests" / "fixtures" / "brief_2026-10-19.json").read_text(encoding="utf-8"))
flat = lambda s: re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", s)))


def block(kind, s):
    mv = FX[kind][s]
    return gm.build({k: v for k, v in mv.items() if k != "SPY"}, kind, spy=mv.get("SPY"), industry=FX["industry"], universe=FX["universe"], day=s)


print("── 1. РЕАЛНО: 23 сесии 03.11–04.12 — дните без група получават ред ──")
cnt = {"pm": [0, 0], "day": [0, 0]}
for kind in ("pm", "day"):
    for s in FX["sessions"]:
        b = block(kind, s)
        cnt[kind][0 if b["rows"] else 1] += 1
        if not b["rows"]:
            t = gm.none_text(b)
            assert "няма група над праговете (проверени " in t and ("най-близо:" in t or "по 1 име" in t), t
assert cnt == {"pm": [7, 16], "day": [10, 13]}, cnt                     # 22.12.2026 (Д2): вторият праг за сесията — +3 дни (06.11, 20.11, 01.12); без него — 7 / 16
config.ENABLE_GROUP_MOVE_DAY2 = 0
b = block("day", "2026-11-20")
assert gm.none_text(b) == "Движение на предишната сесия (20.11): няма група над праговете (проверени 922 тикъра; най-близо: Semiconductors — 8 от 26 имена ≤ −8%)", gm.none_text(b)
config.ENABLE_GROUP_MOVE_DAY2 = 1
b13 = block("day", "2026-11-13")
assert gm.none_text(b13) == "Движение на предишната сесия (13.11): няма група над праговете (проверени 922 тикъра; най-много по 1 име в група на ≥ ±8%)", gm.none_text(b13)
print(f"  ✓ премаркет: 7 дни с група, 16 без; ден: 7 / 16; 20.11 «… най-близо: Semiconductors — 8 от 26 имена ≤ −8%» (нужни ≥ 5 и ≥ 40% — 8 от 26 = 31%)")

print("── 2. страницата и имейлът: редът е там, сив, без „заглавия … няма“; с група — както досега ──")
pm, day = block("pm", "2026-12-02"), block("day", "2026-12-02")
br = copy.deepcopy(B)
br["group_moves"], br["preopen"] = day, {"date": "2026-12-02", "time_ny": "09:05", "ok": True, "gaps": [], "levels": [], "watch": [], "group_moves": pm}
ctx = render.group_moves_ctx(br)
assert ctx["all_none"] and [r["text"] for r in ctx["rows"]] == [gm.none_text(pm), gm.none_text(day)] and len(ctx["rules"]) == 2
with contextlib.redirect_stdout(io.StringIO()):
    page = flat(render.render_dashboard(br, publish=False)); mail = flat(render.render_email(br))
assert "няма група" not in mail and "Движение на" not in mail                                                  # 20.12.2026: без група — нищо в имейла и на главната
for t in (page,):
    assert gm.none_text(pm) in t and gm.none_text(day) in t and "заглавия в пазарния пул за тези имена / темата: няма" not in t
assert "От кода, по цените: премаркетът в 09:05 Ню Йорк: ≥ 5 имена на ≥ 5%" in page
br["preopen"]["group_moves"] = block("pm", "2026-12-03")                                                       # РЕАЛНО: 03.12 — киберсигурността
ctx = render.group_moves_ctx(br)
assert not ctx["all_none"] and ctx["rows"][0]["text"].startswith("Движение на деня: Киберсигурност — 8 от 15 имена") and ctx["rows"][1].get("none")
print(f"  ✓ «{gm.none_text(pm)}»")

print("── 3. старите брифове без „closest“ (08–10.12) и без цени ──")
old = {k: v for k, v in day.items() if k != "closest"}                                                         # СИНТЕТИЧНО: като брифовете 08–10.12
assert gm.none_text(old) == "Движение на предишната сесия (02.12): няма група над праговете (проверени 923 тикъра)"
assert gm.none_text({"kind": "pm", "rows": [], "n_moves": 0}) == "Движение на деня (премаркетът): не се провери — няма цени"   # СИНТЕТИЧНО
assert render.group_moves_ctx({}) is None and render.group_moves_ctx({"group_moves": None}) is None                # без блок (стари брифове / паднала стъпка) — както досега
print("  ✓ без „closest“ — само броят; без цени — „не се провери“; без блок — нищо")
print("\n✅ test_group_moves_none: всичко мина")

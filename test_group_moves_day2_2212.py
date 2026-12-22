"""
22.12.2026 (пакет 22.12, Д2 — решение на Венци след измерването): ВТОРИ праг за груповото движение на сесията — ≥ 5 имена на ≥ 6% и ≥ 60% от групата (сегашният ≥ 5 / ≥ 8% / ≥ 40%
остава). Премаркетът (карето в 15:05) — без промяна.

РЕАЛНО: tests/fixtures/group_moves_2026-12-03.json — денят (затваряне спрямо предишното) за 23 сесии 03.11–04.12, Yahoo, изтеглени на 04.12.2026; подиндустриите и универсът (04.12).
Без мрежа. Пускане: python test_group_moves_day2_2212.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при пускане директно
import sys, json, pathlib
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
from src import group_moves as gm

FX = json.loads((ROOT / "tests" / "fixtures" / "group_moves_2026-12-03.json").read_text(encoding="utf-8"))


def block(kind, s, on=1):
    config.ENABLE_GROUP_MOVE_DAY2 = on
    mv = FX[kind][s]
    try:
        return gm.build({k: v for k, v in mv.items() if k != "SPY"}, kind, spy=mv.get("SPY"), industry=FX["industry"], universe=FX["universe"], day=s)
    finally:
        config.ENABLE_GROUP_MOVE_DAY2 = 1


print("── 1. РЕАЛНО 20.11: без група по сегашния праг → два реда по втория ──")
old, new = block("day", "2026-11-20", on=0), block("day", "2026-11-20")
assert old["rows"] == [] and "няма група над праговете" in gm.none_text(old)
assert [(r["group"], r["n"], r["of"], r.get("rule")) for r in new["rows"]] == [("Semiconductor Materials & Equipment", 9, 10, 2),
                                                                            ("Technology Hardware, Storage & Peripherals", 6, 10, 2)], new["rows"]
assert new["rows"][0]["text"].startswith("Движение на предишната сесия: Semiconductor Materials & Equipment — 9 от 10 имена, -9.8% до -13.2% на 20.11 (ONTO -13.2%")
assert "(или ≥ 5 имена на ≥ 6%, ≥ 60% от групата)" in new["rule"] and "(или" not in old["rule"]
print(f"  ✓ «{new['rows'][0]['text'][:110]}…»")

print("── 2. РЕАЛНО 24.11: група по сегашния праг остава първа и без белег; вторият добавя другите ──")
b = block("day", "2026-11-24")
assert b["rows"][0]["group"] == "Semiconductors" and "rule" not in b["rows"][0]
assert {r["group"] for r in b["rows"] if r.get("rule") == 2} == {"Semiconductor Materials & Equipment", "Technology Hardware, Storage & Peripherals"}
print("  ✓ Semiconductors (сегашният) + оборудването и хардуерът (вторият)")

print("── 3. 23-те сесии: вторият праг добавя точно 06.11, 18.11, 20.11, 24.11, 01.12; премаркетът — без промяна ──")
added = {s for s in FX["sessions"] if any(r.get("rule") == 2 for r in block("day", s)["rows"])}
assert added == {"2026-11-06", "2026-11-18", "2026-11-20", "2026-11-24", "2026-12-01"}, added
for s in FX["sessions"]:
    assert block("pm", s)["rows"] == block("pm", s, on=0)["rows"]
    a, c = block("day", s, on=0)["rows"], [r for r in block("day", s)["rows"] if not r.get("rule")]
    assert [r["group"] for r in a] == [r["group"] for r in c][:len(a)] or len(a) == config.GROUP_MOVE_MAX, (s, a, c)
print("  ✓ сегашните редове — същите; премаркетът — същият")
print("ВСИЧКО МИНА")

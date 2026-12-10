"""
10.12.2026 (пакет 10.12, Б6): вердиктът на картата след съкратена сесия. 30.11: OMC „Над pivot $89.43 (+3.1%), но обемът е 0.45× (< 1.5×) — чака пробив с обем“ — обемът е от
27.11 (до 13:00 Ню Йорк) спрямо средния за пълен ден. Сега: „… половин сесия — обемът не е сравним …“ (setup_rules.half_session). Следващата — 24.12 (брифът на 28.12).

РЕАЛНО: tests/fixtures/half_session_omc_2026-11-30.json — картата на OMC от брифа на 30.11 и публикуваният текст.
СИНТЕТИЧНО (означено на реда): същата карта на 28.12 (след 24.12) и на 01.12 (обикновен ден).
Пускане: python test_half_session_verdict.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib, datetime as dt
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
from src import setup_rules

C = json.loads((ROOT / "tests" / "fixtures" / "half_session_omc_2026-11-30.json").read_text(encoding="utf-8"))["card"]
pub = C.pop("setup_text_published")

print("── 1. РЕАЛНО: OMC 30.11 — публикуваното и новото ──")
assert pub.startswith("Над pivot $89.43 (+3.1%), но обемът е 0.45× (< 1.5×)")
s = setup_rules.classify_setup(dict(C), dt.date(2026, 11, 30))
assert s["kind"] == "no_volume" and not s["eligible"] and s["half_session"] == {"date": "2026-11-27", "close": "13:00"}
assert "последната сесия (27.11) беше до 13:00 Ню Йорк — половин сесия — обемът не е сравним (0.45× от средния за пълен ден)" in s["trigger_text"], s["trigger_text"]
print("  ✓ «" + s["trigger_text"] + "»")

print("── 2. СИНТЕТИЧНО: 28.12 (след 24.12) и 01.12 (обикновен ден) ──")
s2 = setup_rules.classify_setup(dict(C), dt.date(2026, 12, 28))
assert s2["half_session"] == {"date": "2026-12-24", "close": "13:00"} and "(24.12) беше до 13:00" in s2["trigger_text"]
s3 = setup_rules.classify_setup(dict(C), dt.date(2026, 12, 1))
assert "half_session" not in s3 and s3["trigger_text"].startswith("Над pivot $89.43 (+3.1%), но обемът е 0.45× (< 1.5×)")
print("  ✓ 28.12 — 24.12 до 13:00; 01.12 — текстът както досега")
print("\n✅ test_half_session_verdict: всичко мина")

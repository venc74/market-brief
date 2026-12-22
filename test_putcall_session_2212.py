"""
22.12.2026 (пакет 22.12, Е6): „P/C днес“ в понеделник е петъчният — брифът (07:30 CET) и преизчисляването (09:05 Ню Йорк) са преди отварянето и обемът на
опционната верига е от последната сесия. Етикетът — „P/C 0.78 на 18.12“, изречението — „(на 18.12: 0.78)“, картата — „към 18.12“ (както другите уреди).

РЕАЛНО: tests/fixtures/put_call_history_2026-11-16.json (историята, 109 стойности); стойността 0.78 — от брифа на 21.12 (понеделник).
Без мрежа, без data/. Пускане: python test_putcall_session_2212.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib, datetime as dt
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
from src import thermometer as th, sessions

H = json.loads((ROOT / "tests" / "fixtures" / "put_call_history_2026-11-16.json").read_text(encoding="utf-8"))["history"]
hist = [H[k] for k in sorted(H)]
mon = sessions.prev_session(dt.date(2026, 12, 21)).isoformat()
assert mon == "2026-12-18"
r = th._evaluate_put_call_avg(0.78, hist, session=mon)
assert r["label"].startswith("P/C 0.78 на 18.12 · 3-дн. средно"), r["label"]
assert r["as_of"] == "2026-12-18"
assert "(на 18.12: 0.78)" in th.put_call_sentence(r), th.put_call_sentence(r)
note = th.as_of_notes([r], "2026-12-21")[0]["as_of_note"]
assert note == {"text": "към 18.12", "stale": False}, note
old = th._evaluate_put_call_avg(0.78, hist)                                    # без сесия — както досега
assert " днес · " in old["label"] and "as_of" not in old and "(днес 0.78)" in th.put_call_sentence(old)
print("  ✓ 21.12 (понеделник): „P/C 0.78 днес“ → „P/C 0.78 на 18.12“, „(на 18.12: 0.78)“, картата „към 18.12“")
print("OK")

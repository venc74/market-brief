"""
17.12.2026 (пакет 17.12, Б6): отчет на ръчно наблюдаван тикър — отделен, подчертан ред (сутрин — „отчита днес …“, в 15:05 — EPS и заглавие), вън от „без събитие“.
РЕАЛНО: tests/fixtures/watch_earnings_2026-12-17.json (календарът за 17.12, „без събитие“ от карето в 15:05, отчетът на ACN от Yahoo).
СИНТЕТИЧНО (означено): заглавието в т. 3 (в 15:05 на 17.12 нямаше заглавие за Accenture); рамката на страницата tests/fixtures/brief_2026-10-19.json.
Пускане: python test_watch_earnings.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib, tempfile, io, contextlib, re
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_watch_earn_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import watch_earnings as we, qm_ep, preopen, render
FX = json.loads((ROOT / "tests" / "fixtures" / "watch_earnings_2026-12-17.json").read_text(encoding="utf-8"))
WATCHED = ["ACN", "ANT", "KLAR", "DOCU", "TYL", "HONA"]

print("── 1. РЕАЛНО: сутрин — ACN от календара ──")
reps = we.today_reports(FX["week_calendar"], WATCHED, "2026-12-17")
assert reps == [{"ticker": "ACN", "name": "Accenture plc", "when": "преди отварянето", "eps_forecast": "$3.90"}], reps
assert we.morning_text(reps[0]) == "ACN · Accenture отчита днес преди отварянето (очаквана EPS $3.90 — Nasdaq)"
assert we.today_reports(FX["week_calendar"], WATCHED, "2026-12-18") == []
print("  ✓", we.morning_text(reps[0]))

print("── 2. РЕАЛНО: 15:05 — EPS от Yahoo, без заглавие; ACN излиза от „без събитие“ ──")
eps = lambda t, d: qm_ep.eps_surprise(t, d, rows=FX["yahoo_acn"])
r = we.preopen_rows(reps, "2026-12-17", eps_fn=eps, items=[])[0]
assert r["text"] == "ACN · Accenture — отчет днес преди отварянето: EPS $4.06 срещу очаквани $3.93 (изненада +3.2%) (Yahoo) · заглавие: няма в новините до 15:05", r["text"]
q = copy.deepcopy(FX["quiet"]); q["watch"] = [x for x in q["watch"] if x["ticker"] != "ACN"]; q["n"] = len(q["watch"]) + len(q["others"])
t = preopen.quiet_text(q)
assert "ACN" not in t and t.startswith("С премаркет цена, без събитие в карето: 12 — ") and "ACN +1.9%" in FX["quiet"]["text"]
print("  ✓", r["text"])

print("── 3. СИНТЕТИЧНО: заглавие, след затварянето, без отчет ──")
items = [["Reuters", "2026-12-17T11:32:00+00:00", "Accenture beats quarterly profit estimates on AI demand"], ["AP", "2026-12-17T10:00:00+00:00", "Accenture names new CFO"]]
r = we.preopen_rows(reps, "2026-12-17", eps_fn=eps, items=items)[0]
assert r["headline"]["title"] == "Accenture beats quarterly profit estimates on AI demand" and r["text"].endswith("· заглавие: „Accenture beats quarterly profit estimates on AI demand“ (Reuters, 11:32 UTC)")
ah = we.preopen_rows([{**reps[0], "when": "след затварянето"}], "2026-12-17", eps_fn=eps)[0]
assert ah["text"].startswith("ACN · Accenture отчита днес след затварянето") and "„Нощта“ утре" in ah["text"] and "eps" not in ah
no = we.preopen_rows(reps, "2026-12-17", eps_fn=lambda t, d: {"error": "няма отчет в прозореца"}, items=[], items_checked=False)[0]
assert "EPS: още няма данни (няма отчет в прозореца)" in no["text"] and "заглавия: не се провериха" in no["text"]
print("  ✓ заглавие / след затварянето / без данни")

print("── 4. страницата (рамка — СИНТЕТИЧНА) ──")
B = json.loads((ROOT / "tests" / "fixtures" / "brief_2026-10-19.json").read_text(encoding="utf-8"))
b = copy.deepcopy(B); b["watch_earnings"] = [{**reps[0], "text": we.morning_text(reps[0])}]
b["watch"] = b.get("watch") or [{"ticker": "ACN"}]
with contextlib.redirect_stdout(io.StringIO()):
    page = render.render_dashboard(b, publish=False)
assert "📊 ACN · Accenture отчита днес преди отварянето (очаквана EPS $3.90 — Nasdaq)" in page
html = preopen.email_html({"date": "2026-12-17", "time_ny": "09:05", "gaps": [], "levels": [], "watch": [], "watch_earnings": [r], "ok": True})
assert "📊 ACN · Accenture — отчет днес преди отварянето" in html
print("  ✓ страницата и имейлът в 15:05")
print("ВСИЧКО МИНА")

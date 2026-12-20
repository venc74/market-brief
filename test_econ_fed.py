"""
10.12.2026 (пакет 10.12, А4): „Икономически данни днес“ в карето в 15:05 — и събитията на Fed (решение, изявление, прогнози, пресконференция, протоколи, речи). На 09.12 (решението
на FOMC в 14:00 Ню Йорк) карето каза само „Предстоят днес: 10:00 Ню Йорк (16:00 Берлин) — Existing Home Sales“: econ_actuals.collect получаваше само day["econ"], без day["fed"].

РЕАЛНО: tests/fixtures/econ_fed_2026-12-10.json — денят от календара на сутрешните брифове за 09.12, 18.11 и 20.11 и econ_today от карето на 09.12;
         tests/fixtures/ep_aaon_sanm_2026-11-10.json и brief_2026-10-19.json — рамката на карето и страницата.
СИНТЕТИЧНО (означено на реда): денят 09.12 без редовете на Nasdaq за Fed (само графикът).
Пускане: python test_econ_fed.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib, tempfile, io, contextlib, re, html as _h, datetime as dt
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_econ_fed_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import econ_actuals as ea, preopen, render

FX = json.loads((ROOT / "tests" / "fixtures" / "econ_fed_2026-12-10.json").read_text(encoding="utf-8"))
FRAME = json.loads((ROOT / "tests" / "fixtures" / "ep_aaon_sanm_2026-11-10.json").read_text(encoding="utf-8"))["preopen"]
B19 = json.loads((ROOT / "tests" / "fixtures" / "brief_2026-10-19.json").read_text(encoding="utf-8"))
flat = lambda s: re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", s)))
D = lambda d: FX["days"][d]

print("── 1. РЕАЛНО: 09.12 — карето каза само Existing Home Sales ──")
old = FX["box_0912_econ_today"]
assert ea.upcoming_line(old["upcoming"]) == "Предстоят днес: 10:00 Ню Йорк (16:00 Берлин) — Existing Home Sales (консенсус 3.65M), Existing Home Sales"
r = ea.collect(dt.date(2026, 12, 9), "09:05", D("2026-12-09")["econ"], morning_fed=D("2026-12-09")["fed"])
up = ea.upcoming_line(r["upcoming"])
assert up == ("Предстоят днес: 10:00 Ню Йорк (16:00 Берлин) — Existing Home Sales (консенсус 3.65M); "                                              # 17.12.2026 (Б8): едно събитие — един ред
              "14:00 Ню Йорк (20:00 Берлин) — FOMC Economic Projections, FOMC Statement, Fed Interest Rate Decision (консенсус 4.25%, предишно 4.00%); "
              "14:30 Ню Йорк (20:30 Берлин) — FOMC Press Conference"), up
assert "решение за лихвите (заседанието" not in up and r["fed_past"] == []                    # графикът не повтаря реда на Nasdaq
print("  ✓ «" + up + "»")

print("── 2. СИНТЕТИЧНО: Nasdaq без редовете за Fed — остава графикът ──")
sched = [f for f in D("2026-12-09")["fed"] if f.get("source") == "график на Fed"]
r2 = ea.collect(dt.date(2026, 12, 9), "09:05", D("2026-12-09")["econ"], morning_fed=sched)
assert "14:00 Ню Йорк (20:00 Берлин) — FOMC — решение за лихвите (заседанието 08–09.12)" in ea.upcoming_line(r2["upcoming"])
print("  ✓ «…" + ea.upcoming_line(r2["upcoming"]).split("; ")[-1] + "»")

print("── 3. РЕАЛНО: 18.11 — протоколите и речите; 20.11 — реч преди 09:05 ──")
r3 = ea.collect(dt.date(2026, 11, 18), "09:05", D("2026-11-18")["econ"], morning_fed=D("2026-11-18")["fed"])
u3 = ea.upcoming_line(r3["upcoming"])
assert "14:00 Ню Йорк (20:00 Берлин) — FOMC Meeting Minutes" in u3 and "12:15 Ню Йорк (18:15 Берлин) — FOMC Member Daly Speaks" in u3 and "16:15 Ню Йорк (22:15 Берлин) — FOMC Member Kashkari Speaks" in u3
r4 = ea.collect(dt.date(2026, 11, 20), "09:05", D("2026-11-20")["econ"], morning_fed=D("2026-11-20")["fed"])
assert ea.fed_past_line(r4["fed_past"]) == "Fed днес, вече минало: 08:25 Ню Йорк — Fed Waller Speaks (думите не се четат — виж заглавията)"
assert "12:15 Ню Йорк (18:15 Берлин) — Fed Governor Cook Speaks" in ea.upcoming_line(r4["upcoming"])
assert ea.fed_past_line([]) is None and ea.collect(dt.date(2026, 11, 20), "09:05", D("2026-11-20")["econ"])["fed_past"] == []   # без сутрешния Fed — както досега
print("  ✓ 18.11 — Minutes и 5 речи; 20.11 — «" + ea.fed_past_line(r4["fed_past"]) + "»")

print("── 4. preopen.run, карето и имейлът (СИНТЕТИЧНО: рамката на карето от 10.11 с календара на 09.12) ──")
NOW = dt.datetime(2026, 12, 9, 14, 5, tzinfo=dt.timezone.utc)                                                # 09:05 Ню Йорк
day = {"date": "2026-12-09", **D("2026-12-09")}
with contextlib.redirect_stdout(io.StringIO()):
    res = preopen.run(NOW, frames5={}, brief={"week_calendar": {"days": [day]}}, records=[], watched=[], universe=[], calendar_fn=lambda d: [], bls_fn=lambda s: {})
assert ea.upcoming_line(res["econ_today"]["upcoming"]) == up
box = {**FRAME, "date": "2026-12-09", "time_ny": "09:05", "time_berlin": "15:05", "gaps": [], "levels": [], "watch": [], "econ": [], "econ_today": res["econ_today"]}
box4 = {**box, "econ_today": r4}
b = copy.deepcopy(B19)
b["preopen"] = box
with contextlib.redirect_stdout(io.StringIO()):
    page = flat(render.render_dashboard(b, publish=False))
    mail = flat(preopen.email_html(box))
    b["preopen"] = box4
    page4 = flat(render.render_dashboard(b, publish=False))
    mail4 = flat(preopen.email_html(box4))
assert "Fed Interest Rate Decision (консенсус 4.25%, предишно 4.00%)" in page and "14:30 Ню Йорк (20:30 Берлин) — FOMC Press Conference" in page
assert "20:00 · Fed Interest Rate Decision (консенсус 4.25%)" in mail and "20:30 · FOMC Press Conference" in mail      # 20.12.2026: часът — Берлин
assert "Fed днес, вече минало: 08:25 Ню Йорк — Fed Waller Speaks" in page4 and "вече минало" not in mail4
print("  ✓ страницата и имейлът — решението, пресконференцията; миналата реч — сив ред (само на одитната страница)")
print("\n✅ test_econ_fed: всичко мина")

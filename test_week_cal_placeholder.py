"""
17.12.2026 (пакет 17.12, Д6):
  • пренесеният отчет носи етикета по днешното състояние — TTC беше „карта CANSLIM“ на 10.12 и остана така в календара до 16.12, без карта от 11.12;
  • дата-запълнител на Nasdaq (отчет без прогноза и без час) се сверява с Yahoo — BHP се местеше всеки вторник (15.12, после 22.12), а по Yahoo следващият отчет е на
    15.02.2027; „Нощта“ на 16.12 — „EPS: няма данни“ за отчет, който не е бил.
РЕАЛНО: tests/fixtures/week_cal_placeholder_2026-12-10_17.json (календарите от 10, 11 и 17.12; датите на Yahoo, свалени на 17.12).
Пускане: python test_week_cal_placeholder.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, datetime as dt, io, contextlib, pathlib
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
from src import econ_calendar as ec, render
FX = json.loads((ROOT / "tests" / "fixtures" / "week_cal_placeholder_2026-12-10_17.json").read_text(encoding="utf-8"))
yahoo = lambda today: (lambda t: ec.earnings_from_rows(FX["yahoo_rows"][t], today))

# 1) TTC — пренесен от 10.12; днес (11.12) не е наша карта → „беше карта CANSLIM до 10.12“; ако е — днешният етикет
w11 = copy.deepcopy(FX["2026-12-11"])
for d in w11["days"]:
    d["earnings"] = [e for e in d.get("earnings") or [] if e.get("ticker") != "TTC"]                  # както Nasdaq на 11.12 (без TTC)
T11 = dt.date(2026, 12, 11)
with contextlib.redirect_stdout(io.StringIO()):
    ec.carry_forward(w11, FX["2026-12-10"], "2026-12-10", T11, verify_fn=yahoo(T11), ours={"BMRN": "в книгите"})
ttc = [e for d in w11["days"] for e in d.get("earnings") or [] if e.get("ticker") == "TTC"]
assert ttc and ttc[0]["why"] == "беше карта CANSLIM до 10.12" and ttc[0]["carried_from"] == "2026-12-10", ttc
w11b = copy.deepcopy(FX["2026-12-11"])
for d in w11b["days"]:
    d["earnings"] = [e for e in d.get("earnings") or [] if e.get("ticker") != "TTC"]
with contextlib.redirect_stdout(io.StringIO()):
    ec.carry_forward(w11b, FX["2026-12-10"], "2026-12-10", T11, verify_fn=yahoo(T11), ours={"TTC": "наблюдаван"})       # СИНТЕТИЧНО: TTC — наблюдаван
assert [e["why"] for d in w11b["days"] for e in d.get("earnings") or [] if e.get("ticker") == "TTC"] == ["наблюдаван"]
print("  ✓ TTC:", ttc[0]["why"], "·", ttc[0]["date_note"])

# 2) BHP — 22.12 в календара от 17.12; Yahoo: 15.02.2027 → вън, с ред
w17 = copy.deepcopy(FX["2026-12-17"])
T17 = dt.date(2026, 12, 17)
assert any(e.get("ticker") == "BHP" for d in w17["days"] for e in d.get("earnings") or [])
with contextlib.redirect_stdout(io.StringIO()):
    ec.verify_placeholders(w17, T17, yahoo(T17))
assert not any(e.get("ticker") == "BHP" for d in w17["days"] for e in d.get("earnings") or [])
lines = ec.unconfirmed_lines(w17)
assert lines == ["BHP · BHP Group Limited — Nasdaq сочи 22.12 без прогноза за EPS и без час; по Yahoo следващият отчет е на 15.02.2027"], lines
ctx = render._week_calendar_ctx(w17)
assert ctx["unconfirmed"] == lines
from src import main_page                                                                             # 20.12.2026: редът е само в одитната страница
assert "BHP" not in json.dumps(main_page.calendar({"date": "2026-12-17", "week_calendar": w17}), ensure_ascii=False)
# Yahoo не се провери → остава с бележка; другите отчети (с прогноза) — без проверка
w17b = copy.deepcopy(FX["2026-12-17"])
calls = []
def boom(t):
    calls.append(t); raise TimeoutError("x")
with contextlib.redirect_stdout(io.StringIO()):
    ec.verify_placeholders(w17b, T17, boom)
bhp = [e for d in w17b["days"] for e in d.get("earnings") or [] if e.get("ticker") == "BHP"]
assert calls == ["BHP"] and bhp and bhp[0]["date_note"] == "датата не е потвърдена — Nasdaq без прогноза и без час; Yahoo не се провери (TimeoutError)", bhp
print("  ✓", lines[0])
print("ВСИЧКО МИНА")

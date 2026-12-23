"""
23.12.2026 (пакет 23.12-б, т. 3): преизчисляването — в 14:05 Берлин (08:05 Ню Йорк), преди карето; в 15:05 — само ако в 14:05 не е станало.

Причината: 23.12 карето излезе в 15:13–15:17 — преизчисляването (~8 мин.) беше в същото пускане, преди него. Прозорецът на преизчисляването е отделен
(recompute.window_reason: RECOMPUTE_START_NY 08:00 → PREOPEN_OPEN_NY 09:30, ден със сесия); карето остава 09:00–09:30 (preopen.skip_reason).
Седмиците с разминаване на лятното време (САЩ / Европа): 14:05 Берлин = 09:05 Ню Йорк — двете в едно пускане (както до 23.12), 15:05 = 10:05 — нищо.
Предпазителят за двойно пускане — needed(): преизчисленият бриф (brief["recomputed"], качен от 14:05) не се смята наново в 15:05.

РЕАЛНО: tests/fixtures/recompute_2026-12-16.json — сутрешният бриф на 16.12 (Yahoo без бар за 15.12) и преизчисленият (виж test_recompute).
СИНТЕТИЧНО (означено): подменените run_fn / probe_fn, „сега“ по часовете на cron-job.org.
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib, io, contextlib, re, datetime as dt
from zoneinfo import ZoneInfo

ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import config  # noqa: E402
from src import recompute as rc, preopen, sessions, steps  # noqa: E402

BER = ZoneInfo("Europe/Berlin")
def at(day: str, hm: str) -> dt.datetime:
    return dt.datetime.fromisoformat(f"{day} {hm}").replace(tzinfo=BER).astimezone(dt.timezone.utc)

# 1. Часовете на cron-job.org за всяка сесия 2026–2027: в 14:05 Берлин — винаги в прозореца на преизчисляването (08:05 или 09:05 Ню Йорк);
#    в 15:05 — само в обикновените седмици (09:05 Ню Йорк), никога след отварянето; карето — точно едно от двете пускания (както досега)
d, n, both, normal = dt.date(2026, 1, 2), 0, 0, 0
while d <= dt.date(2027, 12, 31):
    if sessions.is_session(d):
        s = d.isoformat()
        w14, w15, p14, p15 = rc.window_reason(at(s, "14:05")), rc.window_reason(at(s, "15:05")), preopen.skip_reason(at(s, "14:05")), preopen.skip_reason(at(s, "15:05"))
        assert w14 is None, (s, w14)
        assert (p14 is None) != (p15 is None), (s, p14, p15)
        if p14 is None:                                       # разминаване: 14:05 = 09:05 Ню Йорк — преизчисляването и карето заедно; 15:05 = 10:05 — нищо
            assert w15 and "след отварянето" in w15, (s, w15); both += 1
        else:                                                 # обикновено: 14:05 = 08:05 — само преизчисляването; 15:05 = 09:05 — карето (+ преизчисляването, ако не е станало)
            assert w15 is None and "преди прозореца" in p14, (s, w15, p14); normal += 1
        n += 1
    d += dt.timedelta(days=1)
assert n > 480 and both >= 10 and normal > 450, (n, both, normal)
assert "не е сесия" in rc.window_reason(at("2026-12-26", "14:05")) and "преди прозореца" in rc.window_reason(at("2026-12-23", "13:55"))   # 07:55 Ню Йорк
assert "след отварянето" in rc.window_reason(at("2026-12-23", "15:30"))
print(f"  ✓ {n} сесии 2026–2027: 14:05 Берлин — винаги в прозореца; 15:05 — в {normal} обикновени дни, след отварянето в {both} дни с разминаване")

# 2. Предпазителят: в 14:05 преизчислява; качен преизчислен бриф → в 15:05 не тръгва наново; паднало 14:05 (барът още го няма) → 15:05 опитва пак
FX = json.loads((ROOT / "tests" / "fixtures" / "recompute_2026-12-16.json").read_text(encoding="utf-8"))
AM, PM, DAY = FX["morning"], FX["after"], "2026-12-16"
D = config.DATA_DIR
assert "/tmp" in str(D) or "/var/" in str(D), D                     # nonet_guard: временната папка, не живата data/
calls = []
def fake_run(recompute):
    calls.append(recompute["now"])
    return {**copy.deepcopy(PM), "recomputed": {"at": "14:05", "text": "Преизчислено в 14:05 …"}}
def quiet(*a):
    with contextlib.redirect_stdout(io.StringIO()) as f:
        return rc.main(*a), f.getvalue()
def fresh():
    calls.clear()
    (D / f"{DAY}.json").write_text(json.dumps(AM, ensure_ascii=False), encoding="utf-8")
    (D / "backtest_tracker.json").write_text("{}", encoding="utf-8"); rc.save_base(DAY)
fresh()
r, log = quiet(at(DAY, "14:05"), fake_run, lambda d: {"ok": True})
assert r == 0 and len(calls) == 1 and not steps.KEEP, log                                     # 08:05 Ню Йорк — преизчислява (до 23.12: „извън прозореца“)
(D / f"{DAY}.json").write_text(json.dumps({**AM, "recomputed": {"at": "14:05"}}, ensure_ascii=False), encoding="utf-8")   # качено от 14:05
r, log = quiet(at(DAY, "15:05"), fake_run, lambda d: {"ok": True})
assert r == 0 and len(calls) == 1 and "вече е преизчислен" in log, log                       # 15:05 — не наново
fresh()
r, log = quiet(at(DAY, "14:05"), fake_run, lambda d: {"ok": False})
assert r == 0 and not calls                                                                    # в 14:05 барът още го няма
r, log = quiet(at(DAY, "15:05"), fake_run, lambda d: {"ok": True})
assert r == 0 and len(calls) == 1                                                              # 15:05 — опитва пак
fresh()
r, log = quiet(at(DAY, "13:55"), fake_run, lambda d: {"ok": True})
assert r == 0 and not calls and "преди прозореца" in log, log
print("  ✓ 14:05 преизчислява; 15:05 — само ако в 14:05 не е станало")

# 3. Двойно пускане и в workflow-а: собствена група без отмяна (второто чака първото) и таванът на работата (40 мин.) < часа между пусканията —
#    пускането в 15:05 тръгва след качването от 14:05, със същия main
wf = (ROOT / ".github" / "workflows" / "options_record.yml").read_text(encoding="utf-8")
assert re.search(r"group: options-record\s+cancel-in-progress: false", wf)
assert int(re.search(r"\n    timeout-minutes: (\d+)", wf).group(1)) < 60
assert wf.index("python src/recompute.py") < wf.index("python src/preopen.py") and 'if [ "$RECOMPUTED" = "1" ]; then git add data docs; fi' in wf
assert "14:05" in wf[:wf.index("on:")] and "08:05 Ню Йорк" in wf[:wf.index("on:")]

# 4. Смяната на режима в имейла от карето — с часа на преизчисляването (14:05), не с часа на карето
b = {"recomputed": {"morning_regime": "Defensive", "at": "14:05"}, "thermometer": {"regime": "Cash", "rule": {"line": "x"}}}
assert preopen.regime_change(b, "2026-12-16")["at"] == "14:05"
assert preopen.regime_change({**b, "recomputed": {"morning_regime": "Defensive"}}, "2026-12-16")["at"] == "15:05"     # стар запис без часа — както досега
assert rc.note(AM).startswith("Сутрешният бриф е по стар бар (няма дневния за 15.12) и преди отварянето не е преизчислен")
print("test_recompute_window: OK")

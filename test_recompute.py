"""
19.12.2026 (пакет 19.12, Б3 — решено): сутрешен бриф по сглобен / стар дневен бар → в 15:05 пълно преизчисляване (src/recompute.py) преди карето.

РЕАЛНО: tests/fixtures/recompute_2026-12-16.json — извадка от сутрешния бриф на 16.12.2026 (Yahoo без бар за 15.12) и от същия бриф, преизчислен на
        19.12.2026 с реалните барове до 15.12 (симулация на 15:05, без AI / EDGAR / FRED).
СИНТЕТИЧНО (означено на реда): main() с подменени run / probe, съдържанието на файловете със състоянието, падналите случаи.
Без мрежа, без data/. Пускане: python test_recompute.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, os, pathlib, tempfile, io, contextlib, datetime as dt
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_recompute_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import recompute as rc, steps, preopen, thermometer, news_aggregator, backtest, render

FX = json.loads((ROOT / "tests" / "fixtures" / "recompute_2026-12-16.json").read_text(encoding="utf-8"))
AM, PM = FX["morning"], FX["after"]
NOW = dt.datetime(2026, 12, 16, 14, 5, tzinfo=dt.timezone.utc)          # 09:05 Ню Йорк = 15:05 Берлин
DAY = "2026-12-16"


def quiet(fn, *a, **k):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        r = fn(*a, **k)
    return r, buf.getvalue()


print("── 1. кога е нужно (РЕАЛНО: 16.12) ──")
assert rc.needed(AM) == {"expected": "2026-12-15", "data_from": "2026-12-14", "assembled": False}
assert rc.needed(PM) is None and rc.needed({**AM, "recomputed": {"at": "15:05"}}) is None and rc.needed(None) is None and rc.needed({}) is None
print("  ✓ застоял бар → да; пресен бар, вече преизчислен, без бриф → не")

print("── 2. какво се промени (РЕАЛНО: сутринта срещу преизчисления) ──")
bk = rc.book_changes(FX["book_morning"], FX["book_after"])
assert any(x.startswith("GLB по Уиш: нови LSCC (15.12); сменен статус ") and "YUM (open → line_exit)" in x for x in bk), bk
assert "Buy-stop: сменен статус WTS (open → stopped)" in bk
assert "Kullamägi: сменен статус ABNB (pending → not_triggered), BMRN (open → stopped)" in bk
ch = rc.changes(AM, PM, bk)
assert ch[0] == "режим Defensive → Cash" and ch[1] == "distribution days SPY 8 → 9, QQQ 8 → 9", ch[:2]
assert "CANSLIM: отпаднали ABNB, EXPD, GWW, NDAQ, OMC" in ch and "GLB: нови LSCC; отпаднали GWW, YUM" in ch
assert rc.changes(AM, AM, []) == ["режим Defensive (без промяна)", "картите са същите", "книгите — без промяна"]
print("  ✓ " + " · ".join(ch[:3]))

print("── 3. сливането: новините и календарът — сутрешните; банерът за стария бар — вън ──")
new = {**copy.deepcopy(PM), "news": [], "generated_utc": "друг", "watch": []}
old = {**copy.deepcopy(AM), "watch": [{"ticker": "KLAR", "facts": {"price": {"close": 1.0}}}, {"ticker": "6324.T", "facts": {"price": {"close": 5977}}}],      # СИНТЕТИЧНО: двата реда
       "data_warnings": AM["data_warnings"] + [{"source": "news:Reuters", "level": "warn", "message": "СИНТЕТИЧНО"}]}
m, _ = quiet(rc.merge, new, old, now_utc=NOW, books_before=FX["book_morning"], books_after=FX["book_after"], facts_fn=lambda ts: {t: {"price": {"close": 2.0}} for t in ts})
assert m["news"] == AM["news"] and m["generated_utc"] == AM["generated_utc"] and m["thermometer"]["regime"] == "Cash"
src = [w["source"] for w in m["data_warnings"]]
assert "news:Reuters" in src and "health:daily_bars" not in src and "health:books" not in src, src
assert [r["facts"]["price"]["close"] for r in m["watch"]] == [2.0, 5977]                    # американският — по новия бар; чуждият — от своето обновяване (Б4)
tx = m["recomputed"]["text"]
assert tx.startswith("Преизчислено в 15:05 с дневния бар за 15.12 (сутринта Yahoo даваше до 14.12). Промени: режим Defensive → Cash") and tx.endswith("Новините и календарът са сутрешните.")
assert rc.needed(m) is None
print("  ✓ " + tx[:110] + " …")

print("── 4. книгите — от състоянието преди утрото (СИНТЕТИЧНО съдържание) ──")
D = config.DATA_DIR
(D / "backtest_tracker.json").write_text('{"преди": 1}', encoding="utf-8")
assert rc.save_base(DAY) is True
(D / "backtest_tracker.json").write_text('{"фантом": 1}', encoding="utf-8"); (D / "glb_state.json").write_text("{}", encoding="utf-8")
assert rc.restore_base("2026-12-17") is False and json.loads((D / "backtest_tracker.json").read_text()) == {"фантом": 1}                     # друг ден — не се пипа
assert rc.restore_base(DAY) is True and json.loads((D / "backtest_tracker.json").read_text(encoding="utf-8")) == {"преди": 1}
assert not (D / "glb_state.json").exists() and not (D / rc.BASE_NAME).exists() and rc.restore_base(DAY) is False
(D / rc.BASE_NAME).write_text('{"date": "2026-12-16", "files": {"../x.json": "1"}}', encoding="utf-8")
assert quiet(rc.restore_base, DAY)[0] is True and not (D.parent / "x.json").exists()        # само STATE_FILES
rc.save_base(DAY); rc.drop_base(); assert not (D / rc.BASE_NAME).exists()
print("  ✓ връща само своя ден и само файловете със състоянието; обикновеното утро маха остатъка")

print("── 5. запазените стъпки (steps.KEEP) ──")
steps.RUN.clear(); steps.KEEP.update(rc.keep_values({**AM, "crypto": {"a": 1}}))
assert steps.step("news", lambda: 1 / 0, label="Новините", consequence="—") == AM["news"] and steps.RUN[-1].status == "kept"
assert steps.step("thermometer", lambda: 7, label="Термометърът", consequence="—") == 7 and steps.RUN[-1].status == "ok"
steps.KEEP.clear(); steps.RUN.clear()
print("  ✓ новините не се теглят наново; термометърът — да")

print("── 6. main(): прозорецът, барът, провалът (СИНТЕТИЧНО: подменени run и probe) ──")
pc0, raw0, out = thermometer.market_put_call, list(news_aggregator.LAST_RAW), pathlib.Path(_tmp.name) / "gh_out"
os.environ["GITHUB_OUTPUT"] = str(out)
calls = []


def fresh():
    out.write_text("", encoding="utf-8"); calls.clear()
    (D / f"{DAY}.json").write_text(json.dumps(AM, ensure_ascii=False), encoding="utf-8")
    (D / "backtest_tracker.json").write_text("{}", encoding="utf-8")


def fake_run(recompute):
    calls.append(recompute)
    assert steps.KEEP["news"] == AM["news"] and not (D / f"{DAY}.json").exists()             # сутрешният бриф не се чете като „предишен“
    assert thermometer.market_put_call()["value"] == next(i["value"] for i in AM["thermometer"]["indicators"] if i["name"].startswith("Put/Call"))
    return quiet(rc.merge, copy.deepcopy(PM), recompute["brief"], now_utc=recompute["now"], facts_fn=lambda t: {})[0]


fresh(); r, log = quiet(rc.main, NOW, fake_run, lambda d: {"ok": True})
assert r == 0 and len(calls) == 1 and "done=1" in out.read_text() and not steps.KEEP, (r, log)
fresh(); r, log = quiet(rc.main, NOW, fake_run, lambda d: {"ok": False})
assert r == 0 and not calls and (D / f"{DAY}.json").exists() and "why=Yahoo още няма дневния бар за 15.12" in out.read_text(encoding="utf-8")
fresh(); r, log = quiet(rc.main, NOW, fake_run, lambda d: 1 / 0)
assert r == 0 and not calls and "ZeroDivisionError" in out.read_text(encoding="utf-8")
fresh(); r, log = quiet(rc.main, dt.datetime(2026, 12, 16, 15, 5, tzinfo=dt.timezone.utc), fake_run, lambda d: {"ok": True})
assert r == 0 and not calls                                                                  # 10:05 Ню Йорк — второто пускане
fresh(); (D / f"{DAY}.json").write_text(json.dumps(PM), encoding="utf-8")
assert quiet(rc.main, NOW, fake_run, lambda d: {"ok": True})[0] == 0 and not calls           # обикновен ден
fresh(); assert quiet(rc.main, NOW, lambda recompute: {}, lambda d: {"ok": True})[0] == 1    # не завърши → 1, workflow-ът връща data/ и docs/
try:
    fresh(); quiet(rc.main, NOW, lambda recompute: 1 / 0, lambda d: {"ok": True}); raise SystemExit("трябваше да вдигне")
except ZeroDivisionError:
    assert not steps.KEEP
config.ENABLE_RECOMPUTE = 0; fresh(); assert quiet(rc.main, NOW, fake_run, lambda d: {"ok": True})[0] == 0 and not calls; config.ENABLE_RECOMPUTE = 1
thermometer.market_put_call = pc0; news_aggregator.LAST_RAW[:] = raw0; os.environ.pop("GITHUB_OUTPUT")
print("  ✓ тръгва само в прозореца, само при застоял бриф и само когато барът е дошъл")

print("── 7. карето и имейлът: преизчислен / защо не ──")
for k in ("RECOMPUTE_WHY", "RECOMPUTE_OUTCOME"):
    os.environ.pop(k, None)
assert rc.note(PM) is None and rc.note(m) is None
assert rc.note(AM) == "Сутрешният бриф е по стар бар (няма дневния за 15.12) и в 15:05 не е преизчислен: преизчисляването не тръгна. Режимът, картите и книгите са сутрешните."
os.environ["RECOMPUTE_OUTCOME"] = "failure"; assert "преизчисляването пропадна или не стигна времето" in rc.note(AM)
os.environ["RECOMPUTE_WHY"] = "Yahoo още няма дневния бар за 15.12"; assert "не е преизчислен: Yahoo още няма дневния бар за 15.12." in rc.note(AM)
note = rc.note(AM)
for k in ("RECOMPUTE_WHY", "RECOMPUTE_OUTCOME"):
    os.environ.pop(k)
box = {"date": DAY, "at": "15:05", "gaps": [], "levels": [], "watch": []}
for key, text in (("recomputed", tx), ("recompute_note", note)):
    h = preopen.email_html({**box, key: text})
    assert render.html.escape(text)[:60] in h if hasattr(render, "html") else text[:60] in h, h[:400]
t = (ROOT / "templates" / "dashboard.html.j2").read_text(encoding="utf-8")
assert "{{ preopen.recomputed }}" in t and "{{ preopen.recompute_note }}" in t
print("  ✓ причината стои в карето и в имейла")

print("── 8. workflow-ът: преди карето, ограничен по време, с връщане при провал ──")
y = (ROOT / ".github" / "workflows" / "options_record.yml").read_text(encoding="utf-8")
i, j, k = y.index("python src/recompute.py"), y.index("git checkout -- data docs"), y.index("python src/preopen.py")
assert i < j < k and "continue-on-error: true" in y and "timeout-minutes: 14" in y and "steps.recompute.outcome != 'success'" in y
blk = y[y.index("- name: Recompute"):y.index("- name: Restore after")]
assert "ANTHROPIC" not in blk and "GMAIL" not in blk and "SMTP" not in blk                   # без AI и без имейл
assert '[ "$RECOMPUTED" = "1" ]' in y
print("  ✓ стъпката е преди карето, до 14 мин.; провал → data/ и docs/ се връщат")

print("\n✅ test_recompute: всичко мина")

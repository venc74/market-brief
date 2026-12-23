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
    (D / "backtest_tracker.json").write_text("{}", encoding="utf-8"); rc.save_base(DAY)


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
fresh(); rc.drop_base(); r, log = quiet(rc.main, NOW, fake_run, lambda d: {"ok": True})        # 20.12.2026: без състоянието преди утрото — не тръгва от сутрешните книги
assert r == 0 and not calls and "why=липсва състоянието на книгите отпреди сутрешния бриф" in out.read_text(encoding="utf-8") and (D / f"{DAY}.json").exists()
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
assert rc.note(AM) == "Сутрешният бриф е по стар бар (няма дневния за 15.12) и преди отварянето не е преизчислен: преизчисляването не тръгна. Режимът, картите и книгите са сутрешните."
os.environ["RECOMPUTE_OUTCOME"] = "failure"; assert "преизчисляването пропадна или не стигна времето" in rc.note(AM)
os.environ["RECOMPUTE_WHY"] = "Yahoo още няма дневния бар за 15.12"; assert "не е преизчислен: Yahoo още няма дневния бар за 15.12." in rc.note(AM)
note = rc.note(AM)
for k in ("RECOMPUTE_WHY", "RECOMPUTE_OUTCOME"):
    os.environ.pop(k)
box = {"date": DAY, "at": "15:05", "gaps": [], "levels": [], "watch": []}
h = preopen.email_html({**box, "recompute_note": note, "recomputed": tx})
assert note[:60] in __import__("html").unescape(h) and tx[:40] not in h, h[:400]                            # 20.12.2026: преизчислено успешно → нищо; неуспешно → причината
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

print("── 9. книгите на 16.12: само преизчисленият бриф (РЕАЛНО: картите и записите) ──")
B9 = json.loads((ROOT / "tests" / "fixtures" / "recompute_books_2026-12-16.json").read_text(encoding="utf-8"))
m9, p9, before = B9["morning"], B9["after"], B9["book_before"]
assert pathlib.Path(backtest._TRACKER_PATH).parent == D
backtest.SPINOFF_WINDOWS.clear()
for f in D.glob("20??-??-??.json"):
    f.unlink()


def ingest(b):
    """Записът на деня — истинският код (без резолюцията, тя иска цени)."""
    tr = backtest._load_tracker()
    backtest._ingest_new_positions(tr, b["action"], b["date"], b["watchlist"], b["thermometer"]["regime"], [], [], b["glb_wish_high"])
    backtest._save_tracker(tr)


def day_recs():
    return {k: r for k, r in backtest._load_tracker().items() if r["entry_date"] == DAY}


def book(recs):
    (D / "backtest_tracker.json").write_text(json.dumps(recs, ensure_ascii=False), encoding="utf-8"); rc.drop_base()


# 9а. както беше: петте карти имаха отворени записи → утрото не добавя; след 15:05 — само LSCC
book(before); quiet(rc.begin_morning, DAY, True); quiet(ingest, m9)
assert [k for k in day_recs() if "buystop" in k] == []
assert rc.restore_base(DAY) is True and backtest._load_tracker() == before
quiet(ingest, p9)
assert list(day_recs()) == ["LSCC_2026-12-16_gwh"] == [k for k in B9["book_after"] if k not in before] and rc.stray_records(backtest._load_tracker(), p9) == [] and backtest.duplicate_signals() == []
assert sum(r["ticker"] == "YUM" for r in backtest._load_tracker().values()) == 1
print("  ✓ 16.12: един YUM, нов само LSCC; нито един сутрешен запис")

# 9б. ако петте карти бяха нови (същите реални карти, книга без старите им записи): сутринта влизат пет, след 15:05 остават трите от новия бриф — с неговите числа
clean = {k: r for k, r in before.items() if r["ticker"] not in {c["ticker"] for c in m9["watchlist"]}}
book(clean); quiet(rc.begin_morning, DAY, True); quiet(ingest, m9)
am5 = {r["ticker"]: r["stop_loss"] for r in day_recs().values() if r.get("category") == "buystop"}
assert set(am5) == {"WELL", "WMG", "USFD", "NDAQ", "EXPD"} and am5["USFD"] == 106.56, am5
old_way = json.loads((D / "backtest_tracker.json").read_text(encoding="utf-8"))                          # до 20.12 при липсващо състояние: новият запис върху сутрешните книги
(D / "backtest_tracker.json").write_text(json.dumps(old_way), encoding="utf-8"); base9 = (D / rc.BASE_NAME).read_text(encoding="utf-8"); quiet(ingest, p9)
bad = rc.stray_records(backtest._load_tracker(), p9)
assert bad[:3] == ["EXPD (Buy-stop): няма карта в преизчисления бриф", "NDAQ (Buy-stop): няма карта в преизчисления бриф", "USFD (Buy-stop): стоп 106.56 ≠ 106.61 на картата"], bad
assert rc.stray_records(backtest._load_tracker(), p9, expired=["EXPD"])[0].startswith("NDAQ")            # картата с изтекъл срок се записва, без да се показва
(D / "backtest_tracker.json").write_text(json.dumps(old_way), encoding="utf-8"); (D / rc.BASE_NAME).write_text(base9, encoding="utf-8")
assert rc.restore_base(DAY) and backtest._load_tracker() == clean
quiet(ingest, p9)
pm3 = {r["ticker"]: r["stop_loss"] for r in day_recs().values() if r.get("category") == "buystop"}
assert pm3 == {"WELL": 237.57, "WMG": 31.45, "USFD": 106.61} and rc.stray_records(backtest._load_tracker(), p9) == [] and backtest.duplicate_signals() == [], pm3
print("  ✓ пет сутрешни записа → три от 15:05, USFD със стоп 106.61 (не 106.56); смесените книги се хващат")

# 9в. второ сутрешно пускане: пак от състоянието преди първото — и застояло, и пресно
for second_stale in (True, False):
    book(clean); quiet(rc.begin_morning, DAY, True); quiet(ingest, m9); quiet(rc.begin_morning, DAY, second_stale)
    assert backtest._load_tracker() == clean and rc.has_base(DAY) is second_stale
quiet(rc.begin_morning, "2026-12-17", False); assert not (D / rc.BASE_NAME).exists()
print("  ✓ второто пускане не записва вече пипнатите книги като „преди утрото“")

# 9г. смесени книги след преизчисляването → стъпката пропада, workflow-ът връща сутрешната версия
os.environ["GITHUB_OUTPUT"] = str(out); fresh()


def bad_run(recompute):
    book(clean); quiet(ingest, m9)
    return {**p9, "recomputed": {"at": "15:05", "text": "x"}}


thermo_pc = thermometer.market_put_call
r, log = quiet(rc.main, NOW, bad_run, lambda d: {"ok": True})
assert r == 1 and "USFD (Buy-stop): стоп 106.56 ≠ 106.61" in log and "done=1" not in out.read_text(encoding="utf-8"), log
thermometer.market_put_call = thermo_pc; os.environ.pop("GITHUB_OUTPUT"); steps.KEEP.clear()
print("  ✓ смесени книги → провал на стъпката, нищо не се качва")

print("── 10. имейл при смяна на режима в 15:05 (РЕАЛНО: 16.12, Defensive → Cash; изпращането — подменено) ──")
from src import emailer
sent = []
emailer.send_brief = lambda html, subj: (sent.append((subj, html)), True)[1]
rb = {**copy.deepcopy(PM), "recomputed": {**m["recomputed"]}}
rch = preopen.regime_change(rb, DAY)
assert (rch["from"], rch["to"], rch["at"]) == ("Defensive", "Cash", "15:05") and "под 50DMA" in rch["line"], rch
assert preopen.regime_change({**rb, "recomputed": {k: v for k, v in rb["recomputed"].items() if k != "at"}}, "2027-03-15")["at"] == "14:05"   # запис без часа: 09:05 Ню Йорк (разминаване)
assert preopen.regime_change({**rb, "recomputed": {**rb["recomputed"], "at": "14:05"}}, DAY)["at"] == "14:05"   # 23.12.2026 (т. 3): часът на самото преизчисляване
same = {**rb, "recomputed": {**rb["recomputed"], "morning_regime": "Cash"}}
assert preopen.regime_change(same, DAY) is None and preopen.regime_change(AM, DAY) is None and preopen.regime_change(None, DAY) is None
empty = {"date": DAY, "gaps": [], "levels": [], "watch": [], "recomputed": tx}
e1 = preopen.send_email({**empty, "regime_change": rch}, {}, NOW)
assert [x[0] for x in sent] == ["Режимът е сменен в 15:05: Defensive → Cash"] and e1["sent"] and e1["regime_change"]
assert "Режимът е сменен: Defensive → Cash" in sent[0][1] and "Cash — без нови входове" in sent[0][1] and "отпаднали ABNB" not in sent[0][1]      # 20.12.2026: кои карти отпаднаха — в одитната страница
sent.clear()
assert preopen.send_email({**empty, "regime_change": rch}, {"email": e1}, NOW) == e1 and not sent                # веднъж
assert preopen.send_email({**empty, "regime_change": None}, {}, NOW) == {"sent": False} and not sent             # само картите са сменени → без имейл
preopen.send_email({**empty, "regime_change": rch}, {"email": {"sent": True, "subject": "Преди отварянето"}}, NOW); assert len(sent) == 1; sent.clear()
gap = {**empty, "regime_change": None, "gaps": [{"ticker": "X"}]}
assert preopen.email_subject(gap) == "Преди отварянето · 16.12 — 1 гапа" and preopen.email_subject({**gap, "regime_change": rch}).startswith("Режимът е сменен в 15:05")
# преизчисляването е свършило след 09:30 Ню Йорк → закъснялото каре, но имейлът за режима тръгва
(D / f"{DAY}.json").write_text(json.dumps(rb, ensure_ascii=False), encoding="utf-8"); render.render_dashboard = lambda *a, **k: None
quiet(preopen._late_box, dt.datetime(2026, 12, 16, 14, 34, tzinfo=dt.timezone.utc), DAY, "пускането стартира в 09:34 Ню Йорк — след отварянето")
assert [x[0] for x in sent] == ["Режимът е сменен в 15:05: Defensive → Cash"] and json.loads((D / "preopen" / f"{DAY}.json").read_text(encoding="utf-8"))["email"]["regime_change"] is True
print("  ✓ " + sent[0][0] + " — веднъж; без смяна на режима — без имейл")

print("\n✅ test_recompute: всичко мина")

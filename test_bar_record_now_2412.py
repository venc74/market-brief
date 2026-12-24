"""
24.12.2026 (rec-2412): записът на ПРИКЛЮЧИЛИТЕ сесии без бриф (src/bar_record_now.py → bar_record.record_now) — стъпка в options_record.yml.
  1. last_complete — последната приключила сесия по часовника на Ню Йорк (съкратен ден — 13:00; + BAR_RECORD_NOW_AFTER_CLOSE_MIN);
  2. РЕАЛНО: tests/fixtures/bar_gap_2026-12-23.json — Yahoo на 23.12 в 14:55 Ню Йорк (борсата е отворена; барът за 23.12 е частичен, 22.12 липсва):
     пускане тогава записва 21.12 и 18.12, НЕ и 23.12 („първият запис печели“ — частичен бар би останал завинаги);
  3. СИНТЕТИЧНО (редът за 24.12 — добавен към реалните бари): 24.12 при отворена борса и 10 мин. след съкратеното затваряне — без 24.12; 25.12 (Коледа) — с 24.12;
     ден, който Yahoo няма (22.12 във fixture-а), се пита наново във всяко пускане, докато е в прозореца (24.12 Yahoo върна 22.12);
  4. вече записан ден — нищо; непълен (сутрешният бриф в нощното обновяване на Yahoo) — допълва се, записаното не се пипа; тикърите — от последния запис преди деня
     (иначе универсът) + основните ETF-и; паднала партида — другите се записват;
  4б. (24.12, живият запис: 23.12 — adj 743 срещу 943) тикърите — обединението на последните BAR_RECORD_BACK записа (един непълен не свива списъка); „вече записан“ —
     целият прозорец, не само последният ден (по-ранен непълен ден се допълва);
  5. workflow-ът: стъпката е след карето и след връщането при паднало преизчисляване, continue-on-error, до 6 мин., и при празник; commit-ът качва data/bar_record.
Без мрежа, без data/. Пускане: python test_bar_record_now_2412.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib, tempfile, datetime as dt
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import pandas as pd
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_recnow2412_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import bar_record as br

UTC = dt.timezone.utc
FX = json.loads((ROOT / "tests" / "fixtures" / "bar_gap_2026-12-23.json").read_text(encoding="utf-8"))
BARS = FX["gap_period_3mo"]                                                   # РЕАЛНО: SPY, QQQ, IWM, AAPL, MSFT, NVDA, AMZN, GOOGL — period=3mo, 23.12 14:55 Ню Йорк
(config.DATA_DIR / config.UNIVERSE_CACHE_NAME).write_text(json.dumps({"date": "2026-12-23", "tickers": ["AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "6324.T"]}), encoding="utf-8")   # СИНТЕТИЧНО: универсът (без запис)


def frame(rows):
    df = pd.DataFrame(rows).set_index("date")
    df.index = pd.to_datetime(df.index)
    return df


def fake_fetch(extra=None, fail=()):
    """fetch(тикъри, start, end, adj) → {тикър: кадър} от реалните бари (и за двата режима — СИНТЕТИЧНО за adj); extra — {тикър: [редове]} добавени; fail — тикъри, чиято партида пада."""
    calls = []

    def f(part, start, end, adj):
        calls.append((tuple(part), start, end, adj))
        if set(part) & set(fail):
            raise RuntimeError("HTTP 429")
        out = {}
        for t in part:
            base_rows = BARS.get(t) or [{**r, **{k: r[k] / 10 for k in ("Open", "High", "Low", "Close")}} for r in BARS["SPY"]]   # СИНТЕТИЧНО: RSP / IEI / HYG — няма ги във fixture-а
            rows = list(base_rows) + list((extra or {}).get(t) or [])
            if rows:
                df = frame(rows)
                out[t] = df[(df.index >= pd.Timestamp(start)) & (df.index < pd.Timestamp(end))]
        return out
    f.calls = calls
    return f


print("── 1. последната ПРИКЛЮЧИЛА сесия (Ню Йорк; 24.12 — съкратена, до 13:00) ──")
cases = {dt.datetime(2026, 12, 23, 19, 55, tzinfo=UTC): "2026-12-22",       # 14:55 Ню Йорк — отворена
         dt.datetime(2026, 12, 23, 21, 31, tzinfo=UTC): "2026-12-23",        # 16:31 — затворена + 30 мин.
         dt.datetime(2026, 12, 23, 21, 20, tzinfo=UTC): "2026-12-22",        # 16:20 — затворена, но под 30 мин.
         dt.datetime(2026, 12, 24, 13, 5, tzinfo=UTC): "2026-12-23",         # 14:05 Берлин = 08:05 Ню Йорк — преди отварянето
         dt.datetime(2026, 12, 24, 15, 0, tzinfo=UTC): "2026-12-23",         # 10:00 — отворена (съкратен ден)
         dt.datetime(2026, 12, 24, 18, 10, tzinfo=UTC): "2026-12-23",        # 13:10 — затворена, под 30 мин.
         dt.datetime(2026, 12, 24, 18, 30, tzinfo=UTC): "2026-12-24",        # 13:30 — затворена + 30 мин.
         dt.datetime(2026, 12, 25, 13, 5, tzinfo=UTC): "2026-12-24",         # Коледа, 14:05 Берлин
         dt.datetime(2026, 12, 28, 13, 5, tzinfo=UTC): "2026-12-24"}         # понеделник, 14:05 Берлин
for now, want in cases.items():
    assert br.last_complete(now) == want, (now, br.last_complete(now), want)
print("  ✓ при отворена борса — предишната сесия; 24.12 — след 13:00 + 30 мин.; 25.12 и 28.12 сутрин — 24.12")

print("── 2. РЕАЛНО: пускане на 23.12 в 14:55 Ню Йорк (барът за 23.12 е частичен) — без 23.12 ──")
base = pathlib.Path(_tmp.name) / "rec2"
f = fake_fetch()
r = br.record_now(dt.datetime.fromisoformat(FX["captured_utc"]), base=base, fetch=f)
assert r["day"] == "2026-12-22" and r["tickers_from"] == "universe", r
files = sorted(p.stem for p in base.glob("*.json"))
assert files == ["2026-12-18", "2026-12-21"], files                           # 22.12 — Yahoo го няма; 23.12 — частичен, не се пише
d21 = json.loads((base / "2026-12-21.json").read_text(encoding="utf-8"))
spy21 = next(x for x in BARS["SPY"] if x["date"] == "2026-12-21")
assert d21["raw"]["SPY"][3] == round(spy21["Close"], 4) and d21["raw"]["SPY"][4] == int(spy21["Volume"]), d21["raw"]["SPY"]
assert all(c[2] == "2026-12-23" for c in f.calls), f.calls                   # явни дати: end = денят + 1 — частичният 23.12 и не се тегли
assert {"AAPL", "GOOGL", "SPY", "IEI"} <= set(d21["raw"]) and {"AAPL", "SPY", "HYG"} <= set(d21["adj"]) and "6324.T" not in json.dumps(d21)
print(f"  ✓ записани {files} (SPY 21.12 — {d21['raw']['SPY'][3]}, обем {d21['raw']['SPY'][4]:,}); 23.12 — не; заявката свършва на 22.12")

print("── 3. СИНТЕТИЧНО: редът за 24.12 (частичен в 10:00, пълен след 13:00) ──")
ALL = ["SPY", "QQQ", "IWM", "RSP", "IEI", "HYG", "AAPL", "MSFT", "NVDA", "AMZN", "GOOGL"]
part24 = {t: [{"date": "2026-12-24", "Open": 734.0 - i, "High": 735.0 - i, "Low": 733.0 - i, "Close": 734.5 - i, "Volume": 9e6}] for i, t in enumerate(ALL)}   # СИНТЕТИЧНО
base3 = pathlib.Path(_tmp.name) / "rec3"
r = br.record_now(dt.datetime(2026, 12, 24, 15, 0, tzinfo=UTC), base=base3, fetch=fake_fetch(part24))
assert r["day"] == "2026-12-23" and not (base3 / "2026-12-24.json").exists()
assert "SPY" in json.loads((base3 / "2026-12-23.json").read_text(encoding="utf-8"))["raw"]
r = br.record_now(dt.datetime(2026, 12, 24, 18, 10, tzinfo=UTC), base=base3, fetch=fake_fetch(part24))
assert r["day"] == "2026-12-23" and r["incomplete"] == ["2026-12-22"] and not (base3 / "2026-12-24.json").exists(), r   # 13:10 — още не; 22.12 — Yahoo го няма (дупката) → пак се пита
r = br.record_now(dt.datetime(2026, 12, 25, 13, 5, tzinfo=UTC), base=base3, fetch=fake_fetch(part24))
d24 = json.loads((base3 / "2026-12-24.json").read_text(encoding="utf-8"))
assert r["day"] == "2026-12-24" and d24["raw"]["SPY"][3] == 734.5 and d24["adj"]["SPY"][3] == 734.5, d24
assert d24["raw"]["SPY"][5] == round(next(x for x in BARS["SPY"] if x["date"] == "2026-12-23")["Close"], 4)      # предишното затваряне — 23.12 (сесията преди)
print("  ✓ 24.12 в 10:00 и в 13:10 — без 24.12; 25.12 в 14:05 Берлин — 24.12 (и двата режима, предишното затваряне — 23.12)")

print("── 4. вече записан — нищо; тикърите от последния запис; паднала партида ──")
r = br.record_now(dt.datetime(2026, 12, 25, 14, 5, tzinfo=UTC), base=base3, fetch=fake_fetch(part24))
assert r["day"] == "2026-12-24" and r["incomplete"] == ["2026-12-22"] and all(v["added"] == 0 for v in r["days"].values()), r   # второто пускане на 25.12 (15:05 Берлин): 22.12 — пак се пита, нищо ново
base4 = pathlib.Path(_tmp.name) / "rec4"; base4.mkdir()
many = {f"T{i:03d}": [0, 0, 0, 1.0, 1, None] for i in range(60)}
(base4 / "2026-12-22.json").write_text(json.dumps({"raw": {**many, "AAPL": [0] * 6}, "adj": {"MSFT": [0] * 6, **many}}), encoding="utf-8")
tk = br._now_tickers(base4, "2026-12-23")
assert tk["from"] == "2026-12-22" and tk["files"] == ["2026-12-22"] and "AAPL" in tk["raw"] and "AAPL" not in tk["adj"] and "MSFT" in tk["adj"], tk["from"]
assert all(c in tk["raw"] and c in tk["adj"] for c in config.BAR_RECORD_NOW_CORE)
old_chunk = config.BAR_RECORD_NOW_CHUNK
config.BAR_RECORD_NOW_CHUNK = 2
base5 = pathlib.Path(_tmp.name) / "rec5"
r = br.record_now(dt.datetime(2026, 12, 23, 21, 40, tzinfo=UTC), base=base5, fetch=fake_fetch(fail=("AAPL",)))
config.BAR_RECORD_NOW_CHUNK = old_chunk
d23 = json.loads((base5 / "2026-12-23.json").read_text(encoding="utf-8"))
assert r["fetched"]["raw"]["failed"] == 2 and "AAPL" not in d23["raw"] and "SPY" in d23["raw"] and "QQQ" in d23["adj"], (r["fetched"], sorted(d23["raw"]))
base6 = pathlib.Path(_tmp.name) / "rec6"; base6.mkdir()
SYN = [1.0, 1.0, 1.0, 1.0, 1, None]                                                         # СИНТЕТИЧНО: сутрешният бриф е записал само SPY (Yahoo в нощното обновяване)
(base6 / "2026-12-23.json").write_text(json.dumps({"day": "2026-12-23", "recorded": {"first": "2026-12-24T06:40:00+00:00"}, "raw": {"SPY": SYN}, "adj": {"SPY": SYN}}), encoding="utf-8")
r6 = br.record_now(dt.datetime(2026, 12, 24, 13, 5, tzinfo=UTC), base=base6, fetch=fake_fetch())
d6 = json.loads((base6 / "2026-12-23.json").read_text(encoding="utf-8"))
assert r6["day"] == "2026-12-23" and not r6.get("skipped") and d6["raw"]["SPY"] == SYN and d6["adj"]["SPY"] == SYN, r6        # записаното не се пипа
assert {"QQQ", "AAPL", "IWM"} <= set(d6["raw"]) and len(d6["raw"]) >= config.BAR_RECORD_NOW_FULL_SHARE * 11 and d6["recorded"]["first"] == "2026-12-24T06:40:00+00:00"
assert br.record_now(dt.datetime(2026, 12, 24, 14, 5, tzinfo=UTC), base=base6, fetch=fake_fetch())["incomplete"] == ["2026-12-22"]   # 23.12 — вече пълен; 22.12 — дупката
print(f"  ✓ непълен ден (сутринта — само SPY) → допълнен до {len(d6['raw'])} (SPY — сутрешният ред); после — 23.12 вече е пълен")
print(f"  ✓ второто пускане — непълни: {br.record_now(dt.datetime(2026, 12, 25, 14, 5, tzinfo=UTC), base=base3, fetch=fake_fetch(part24))['incomplete']} (дупката на Yahoo — пак се пита, нищо ново); "
      f"тикърите — от последния запис ≥ {config.BAR_RECORD_NOW_MIN_TICKERS}; паднала партида — другите записани ({r['fetched']['raw']})")

print("── 4б. брифът в нощното обновяване (СИНТЕТИЧНО, по живия запис от 24.12: 23.12 — adj 743 срещу 943 за 22.12) — списъкът не се свива ──")
T = ALL + [f"T{i:03d}" for i in range(60)]                                   # 71 тикъра; T### — СИНТЕТИЧНИ (бари = SPY / 10)
ROW = [1.0, 1.0, 1.0, 1.0, 1, None]
row24 = lambda t: [{"date": "2026-12-24", "Open": 70.0, "High": 71.0, "Low": 69.0, "Close": 70.5, "Volume": 1e6}]
ext24 = {t: row24(t) for t in T}
def seed(b, adj23, with24=False):
    b.mkdir()
    for d in ("2026-12-21", "2026-12-22", "2026-12-23") + (("2026-12-24",) if with24 else ()):
        adj = T if d != "2026-12-23" else T[:adj23]
        (b / f"{d}.json").write_text(json.dumps({"day": d, "recorded": {"first": f"{d}T21:00:00+00:00"}, "raw": {t: ROW for t in T}, "adj": {t: ROW for t in adj}}), encoding="utf-8")
b7 = pathlib.Path(_tmp.name) / "rec7"; seed(b7, 50)
tk7 = br._now_tickers(b7, "2026-12-24")
assert len(tk7["adj"]) == 71 and tk7["files"] == ["2026-12-21", "2026-12-22", "2026-12-23"] and tk7["from"] == "2026-12-23", (len(tk7["adj"]), tk7["files"])
r7 = br.record_now(dt.datetime(2026, 12, 25, 13, 5, tzinfo=UTC), base=b7, fetch=fake_fetch(ext24))
d23 = json.loads((b7 / "2026-12-23.json").read_text(encoding="utf-8")); d24 = json.loads((b7 / "2026-12-24.json").read_text(encoding="utf-8"))
assert r7["fetched"]["adj"]["asked"] == 71 and len(d24["adj"]) == 71 and len(d23["adj"]) == 71, (r7["fetched"], len(d24["adj"]), len(d23["adj"]))
assert d23["adj"]["SPY"] == ROW and r7["incomplete"] == ["2026-12-23", "2026-12-24"], r7["incomplete"]     # записаното не се пипа; непълни — 23.12 (adj) и 24.12 (няма го)
b8 = pathlib.Path(_tmp.name) / "rec8"; seed(b8, 50, with24=True)               # 24.12 — пълен, 23.12 — непълен в adj
r8 = br.record_now(dt.datetime(2026, 12, 25, 14, 5, tzinfo=UTC), base=b8, fetch=fake_fetch(ext24))
assert not r8.get("skipped") and r8["incomplete"] == ["2026-12-23"] and len(json.loads((b8 / "2026-12-23.json").read_text(encoding="utf-8"))["adj"]) == 71, r8
assert br.record_now(dt.datetime(2026, 12, 25, 14, 10, tzinfo=UTC), base=b8, fetch=fake_fetch(ext24)).get("skipped")
print(f"  ✓ тикърите — обединението на последните {config.BAR_RECORD_BACK} записа (adj 71, а не 50); 25.12: 23.12 допълнен до 71 в adj, 24.12 — записан; "
      f"24.12 пълен, но 23.12 — не → пак се допълва; после — „вече са записани“")

print("── 5. workflow-ът ──")
y = (ROOT / ".github" / "workflows" / "options_record.yml").read_text(encoding="utf-8")
blocks = {b.split("\n", 1)[0].strip(): b for b in y.split("      - name: ")[1:]}
order = list(blocks)
i_res, i_pre, i_rec, i_com = (order.index(n) for n in ("Restore after a failed recompute", "Pre-open update", "Record completed sessions", "Commit pre-open"))
assert i_res < i_pre < i_rec < i_com, order                                   # след връщането (то чисти data/) и след карето (то не чака); преди commit-а
rec = blocks["Record completed sessions"]
assert "if: ${{ !cancelled() }}" in rec and "continue-on-error: true" in rec and "timeout-minutes: 6" in rec and "run: python src/bar_record_now.py" in rec
assert "secrets." not in rec and "steps.preopen" not in rec                   # без тайни; не зависи от карето (25.12 то прескача)
com = blocks["Commit pre-open"]
assert "for f in data/preopen data/bar_record docs/index.html docs/audit.html; do git add" in com and "if: always()" in com
src = (ROOT / "src" / "bar_record_now.py").read_text(encoding="utf-8")
assert "emailer" not in src and "anthropic" not in src.lower() and "main.run" not in src
print("  ✓ Restore → Pre-open update → Record completed sessions → Commit pre-open; continue-on-error, до 6 мин., без тайни и без условие за карето; commit-ът — и data/bar_record")
print("OK")

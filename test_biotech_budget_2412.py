"""
24.12.2026 (rec-2412, т. 2): таванът на времето за новините в „Биотехнологии“ — biotech.collect: общо до BIOTECH_NEWS_BUDGET_SEC (5 мин.) за всички заявки, с паузите
и повторните опити; Google — от най-новия ден назад; при достигане — събраното и „частично: N от M заявки“ САМО в одита.
  1. без достигнат таван — изходът е същият като до 24.12 (редовете и грешките в обичайния ред), partial = None;
  2. Google „виси“ (всяка заявка — до таймаута, после грешка) в понеделник (5 дни × 5 заявки + 2 фийда): до 24.12 — ~40 мин.; сега ≤ 5 мин., най-новият ден — пръв;
  3. таймаутът на заявката — не повече от оставащото време; повторен опит, който не се събира — не се чака;
  4. build → render: „частично: N от M заявки“ — в одита (и в свития ред), не на главната.
РЕАЛНО: tests/fixtures/biotech_news_2026-12-23.json (отговорите на фийдовете и Google News 16–23.12) и brief_2026-12-23.json.gz (рамката на страницата).
СИНТЕТИЧНО (означено): часовникът (виртуален — всяка заявка го мести), бавният / висящият Google, провалите.
Без мрежа, без data/. Пускане: python test_biotech_budget_2412.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, gzip, copy, io, contextlib, pathlib, tempfile, datetime as dt
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_bio_budget_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import biotech as bt, render

FX = ROOT / "tests" / "fixtures"
NEWS = json.loads((FX / "biotech_news_2026-12-23.json").read_text(encoding="utf-8"))
KEYS = list(config.BIOTECH_GOOGLE_QUERIES)


class Clock:
    """СИНТЕТИЧНО: виртуалният часовник — sleep и заявките го местят."""
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += s


def fetchers(clk, g_sec=0.5, g_fail=lambda k, d: False, f_sec=0.5):
    calls = []

    def feed(name, url):
        clk.t += f_sec
        calls.append(("feed", name))
        return [dict(r) for r in NEWS["feeds"][name]]

    def google(key, d):
        calls.append(("google", key, d.isoformat()))
        if g_fail(key, d):
            clk.t += config.BIOTECH_NEWS_REQUEST_TIMEOUT_SEC                     # СИНТЕТИЧНО: виси до таймаута
            raise TimeoutError("read timeout")
        clk.t += g_sec
        return [dict(r) for r in NEWS["google"][key].get(d.isoformat(), [])]
    return feed, google, calls


print("── 1. без достигнат таван — както до 24.12 ──")
days = [dt.date(2026, 12, 19) + dt.timedelta(days=i) for i in range(5)]           # понеделник 28.12 → прозорецът 24–28.12; тук — 19–23.12 (реалните отговори)
clk = Clock()
feed, google, calls = fetchers(clk, g_fail=lambda k, d: k == "BioSpace" and d.day == 20)
rows, errs, ok_days, partial = bt.collect(days, google=google, feed=feed, sleep=clk.sleep, clock=clk)
want = [r for n in config.BIOTECH_FEEDS for r in NEWS["feeds"][n]] + [{**r, "query": k} for d in days for k in KEYS for r in NEWS["google"][k].get(d.isoformat(), []) if not (k == "BioSpace" and d.day == 20)]
assert rows == want and partial is None, (len(rows), len(want), partial)
assert list(errs) == ["Google News BioSpace 20.12"] and ok_days == [d.isoformat() for d in days]
assert [c[2] for c in calls if c[0] == "google"][0] == "2026-12-23", "най-новият ден — пръв"
print(f"  ✓ {len(rows)} реда — същият ред като до 24.12 (фийдовете, после дните по ред); грешката — „Google News BioSpace 20.12“; виртуално време {clk.t:.0f} s")

print("── 2. Google виси (всяка заявка — 25 s, после грешка; два повторни опита) ──")
clk = Clock()
feed, _, calls = fetchers(clk)
_orig = bt.fetch_google
bt.fetch_google = lambda k, d, timeout=25: (calls.append(("google", k, d.isoformat())), clk.sleep(timeout), (_ for _ in ()).throw(TimeoutError("read timeout")))[2]
rows, errs, ok_days, partial = bt.collect(days, feed=feed, sleep=clk.sleep, clock=clk)   # истинската заявка (fetch_google) — с таймаута до оставащото
bt.fetch_google = _orig
total = len(config.BIOTECH_FEEDS) + len(days) * len(KEYS)
old_sec = len(days) * len(KEYS) * (3 * config.BIOTECH_NEWS_REQUEST_TIMEOUT_SEC + sum(config.BIOTECH_GOOGLE_RETRY_SEC) + config.BIOTECH_GOOGLE_PAUSE_SEC)
assert clk.t <= config.BIOTECH_NEWS_BUDGET_SEC + 1, clk.t
assert partial and partial["total"] == total and partial["done"] < total and partial["budget_sec"] == 300, partial
g_days = [c[2] for c in calls if c[0] == "google"]
assert g_days[0] == "2026-12-23" and "2026-12-19" not in g_days, g_days                  # таванът реже най-стария ден
assert len(rows) == sum(len(v) for v in NEWS["feeds"].values()) and ok_days == []           # фийдовете минаха — събраното се показва
print(f"  ✓ до 24.12 ≈ {old_sec / 60:.0f} мин.; сега {clk.t:.0f} s — пуснати {partial['done']} от {partial['total']} заявки (първо 23.12, 19.12 — не); фийдовете — показани")

print("── 3. таймаутът — не повече от оставащото; повторен опит, който не се събира — не се чака ──")
seen = []
orig, orig_budget = bt.fetch_google, config.BIOTECH_NEWS_BUDGET_SEC
bt.fetch_google = lambda k, d, timeout=25: (seen.append(timeout), clk.sleep(timeout), (_ for _ in ()).throw(TimeoutError()))[2]
config.BIOTECH_NEWS_BUDGET_SEC = 40                                                         # СИНТЕТИЧНО: 40 s таван — един ден, Google виси
clk = Clock()
_, errs3, _, p3 = bt.collect(days[-1:], feed=lambda n, u: [], sleep=clk.sleep, clock=clk)
bt.fetch_google, config.BIOTECH_NEWS_BUDGET_SEC = orig, orig_budget
assert seen == [25, 12] and clk.t == 40, (seen, clk.t)                                      # 25 s; пауза 3; оставащите 12 s; паузата от 10 s не се събира — край
assert p3 == {"done": 3, "total": 2 + len(KEYS), "budget_sec": 40} and list(errs3) == [f"Google News {KEYS[0]} 23.12"], (p3, errs3)
print(f"  ✓ таймаутите при 40 s остатък: {seen}; partial {p3}")

print("── 4. build → render: „частично“ — само в одита ──")
B = json.loads(gzip.decompress((FX / "brief_2026-12-23.json.gz").read_bytes()))
raw = {"ARKG": (FX / "biotech_arkg_2026-12-23.csv").read_bytes(), "XBI": (FX / "biotech_xbi_2026-12-22.xlsx").read_bytes()}
fund = lambda f: (lambda a: {"as_of": a[0], "rows": a[1]})(bt.parse_arkg(raw[f].decode()) if f == "ARKG" else bt.parse_xbi(raw[f]))
prof = json.loads((FX / "biotech_profiles_2026-12-23.json").read_text(encoding="utf-8"))["profiles"]
sec = json.loads((FX / "biotech_sec_names_2026-12-23.json").read_text(encoding="utf-8"))["map"]
(config.DATA_DIR / bt.BASKET_NAME).write_text(json.dumps({"profiles": {t: {**p, "fetched": "2026-12-23"} for t, p in prof.items()}}), encoding="utf-8")
now = dt.datetime(2026, 12, 23, 6, 30, tzinfo=dt.timezone.utc)
since = dt.datetime(2026, 12, 22, 6, 30, tzinfo=dt.timezone.utc)
part = {"done": 9, "total": 12, "budget_sec": 300}
with contextlib.redirect_stdout(io.StringIO()):
    out = bt.build("2026-12-23", since, B.get("names") or {}, now=now, collect_fn=lambda w: (rows, {}, [], part), fund_fn=fund, qs_fn=False, move_fn=lambda ts: {},
                   sec=sec, crl_fn=False)
    out3 = bt.build("2026-12-23", since, B.get("names") or {}, now=now, collect_fn=lambda w: (rows, {}, []), fund_fn=fund, qs_fn=False, move_fn=lambda ts: {},
                    sec=sec, crl_fn=False)
assert out["news"]["partial"] == part and out3["news"]["partial"] is None                   # collect_fn с три стойности — както до 24.12
br = copy.deepcopy(B)
br["biotech"] = out
c = render.biotech_ctx(br)
TXT = "новините — частично: 9 от 12 заявки (таванът от 5 мин. за заявките свърши; показано е събраното дотук)"
assert c["partial"] == TXT and TXT not in c["line"] and TXT not in "; ".join(c["notes"])
with contextlib.redirect_stdout(io.StringIO()):
    audit = render.render_dashboard(br, publish=False)
main = (config.DOCS_DIR / "index.html").read_text(encoding="utf-8")
assert TXT in audit and "частично: 9 от 12" not in main, "одитът — да; главната — не"
quiet = {"members": [], "events": [], "news": {"ok": True, "list": [], "partial": part}, "basket": {}, "move": {"text": None, "n": 140, "of": 142}}
cq = render.biotech_ctx({"biotech": quiet})
assert not cq["open"] and cq["partial"] == TXT and cq["line"] == "Биотехнологии: нищо ново"
br["biotech"] = quiet
with contextlib.redirect_stdout(io.StringIO()):
    audit_q = render.render_dashboard(br, publish=False)
main_q = (config.DOCS_DIR / "index.html").read_text(encoding="utf-8")
assert f"Биотехнологии: нищо ново · ⚠ {TXT}" in audit_q and "частично: 9 от 12" not in main_q
assert render.biotech_ctx({"biotech": {**quiet, "news": {"ok": True, "list": []}}})["partial"] is None
print(f"  ✓ одитът: „{TXT}“ (и в свития ред); главната — без него")
print("OK")

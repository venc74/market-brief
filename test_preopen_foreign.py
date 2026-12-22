"""
19.12.2026 (пакет 19.12, Б4 — решено, вариант „б“): в 15:05 чуждите наблюдавани (Токио, Тайван) се обновяват с днешното си затваряне (preopen.refresh_foreign): редът в таблицата е
подменен и казва часа; провал → сутрешният ред остава и казва защо.

РЕАЛНО: tests/fixtures/watch_foreign_tw_closed_2026-12-18.json — сутринта (18.12, 06:00 UTC: Токио още е в хода на сесията → 17.12, 5977);
         tests/fixtures/watch_foreign_both_closed_2026-12-18.json — след затварянето (06:59 UTC: Токио 5980, Тайван 348) — същите стойности Yahoo дава и в 15:05 Берлин
         (сверено на 19.12: 5980.0 / 348.0 за 18.12).
СИНТЕТИЧНО (означено на реда): паднало теглене, по-стар ден, рамката на брифа.
Без мрежа, без data/. Пускане: python test_preopen_foreign.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib, tempfile, re, html as _h, datetime as dt
import pandas as pd
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_preopen_foreign_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import watch_monitor as wm, preopen, render

FIX = ROOT / "tests" / "fixtures"
flat = lambda s: re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", s)))


def snap(name):
    d = json.loads((FIX / name).read_text(encoding="utf-8"))
    mk = lambda rows: pd.DataFrame({c: [float("nan") if r[k] is None else r[k] for r in rows] for k, c in enumerate(("Open", "High", "Low", "Close", "Volume"), 1)}, index=pd.to_datetime([r[0] for r in rows]))
    return {t: (mk(x["bars"]), x["meta"]) for t, x in d["tickers"].items()}, dt.datetime.fromisoformat(d["captured_utc"])


AM, am_t = snap("watch_foreign_tw_closed_2026-12-18.json")
PM, _ = snap("watch_foreign_both_closed_2026-12-18.json")
NOW = dt.datetime(2026, 12, 18, 14, 5, tzinfo=dt.timezone.utc)          # 09:05 Ню Йорк = 15:05 Берлин
NAMES = {"6324.T": "Harmonic Drive Systems Inc.", "2049.TW": "HIWIN Technologies Corp."}


def morning():
    return {"watch": [{"ticker": "KLAR", "name": "Klarna Group plc", "facts": {"price": {"close": 1.0}}, "news": [], "quiet": True}] +          # СИНТЕТИЧНО: американският ред
            [{"ticker": t, "name": NAMES[t], "foreign": {"place": wm.foreign_info(t)["place"], "currency": wm.foreign_info(t)["currency"]}, "news": [], "quiet": True,
              "facts": {"price": wm.foreign_facts(t, *AM[t], wm.foreign_info(t), am_t)}} for t in ("6324.T", "2049.TW")]}


print("── 1. преди → след (РЕАЛНО 18.12) ──")
b = morning()
assert b["watch"][1]["facts"]["price"]["close"] == 5977.0 and b["watch"][1]["facts"]["price"]["date"] == "2026-12-17"
res = preopen.refresh_foreign(b, NOW, fetch=lambda t: PM[t])
t6, tw = b["watch"][1], b["watch"][2]
assert (t6["facts"]["price"]["close"], t6["facts"]["price"]["date"], t6["facts"]["price"]["chg_1d_pct"]) == (5980.0, "2026-12-18", 0.05) and wm.session_label(t6["facts"]["price"]["foreign"]) == "Токио, днес"
assert t6["foreign_refresh"] == tw["foreign_refresh"] == "обновено в 15:05" and tw["facts"]["price"]["close"] == 348.0 and "foreign_refresh" not in b["watch"][0]
assert res["text"] == "Чужди борси, обновени: 6324.T 5,980 JPY +0.1% (Токио, днес) · 2049.TW 348.00 TWD +8.6% (Тайван, днес).", res["text"]
print("  ✓ Токио 5,977 (17.12) → 5,980 JPY +0.1% „Токио, днес“; Тайван 348.00; американският ред — непипнат")

print("── 2. провал → сутрешният ред остава и казва защо (СИНТЕТИЧНО) ──")
b2 = morning()
def _bad(t):
    if t == "6324.T":
        raise TimeoutError("x")
    h, m = PM[t]
    return h.iloc[:-3], {**m, "regularMarketTime": "2026-12-15T13:30:00+08:00"}
r2 = preopen.refresh_foreign(b2, NOW, fetch=_bad)
assert b2["watch"][1]["facts"]["price"]["close"] == 5977.0 and b2["watch"][1]["foreign_refresh"] == "в 15:05 не се обнови (TimeoutError) — сутрешната стойност"
assert b2["watch"][2]["facts"]["price"]["close"] == 348.0 and "по-стар ден" in b2["watch"][2]["foreign_refresh"]
assert r2["text"].startswith("не се обновиха: 6324.T (TimeoutError), 2049.TW (Yahoo даде по-стар ден") and r2["text"].endswith("редът е сутрешният.")
assert preopen.refresh_foreign({"watch": b["watch"][:1]}, NOW) is None and preopen.refresh_foreign({}, NOW) is None
print("  ✓ TimeoutError и по-стар ден → сутрешното, с причината; без чужди → None")

print("── 3. страницата (рамката — брифът от 19.10, РЕАЛНО; карето — СИНТЕТИЧНО) ──")
F = json.loads(next(iter(sorted(FIX.glob("*brief*2026-10-19*.json")))).read_text(encoding="utf-8"))
for x, want in ((b, ("5,980 JPY +0.1% Токио, днес · обновено в 15:05", "Чужди борси, обновени: 6324.T")), (b2, ("в 15:05 не се обнови (TimeoutError)", "не се обновиха: 6324.T"))):
    f = copy.deepcopy(F)
    f["watch"] = x["watch"]
    f["preopen"] = {"date": "2026-12-18", "time_ny": "09:05", "time_berlin": "15:05", "ok": True, "session": "2026-12-17", "gaps": [], "levels": [], "watch": [], "foreign_refresh": res if x is b else r2}
    render.render_dashboard(f, publish=False)
    page = flat((config.DOCS_DIR / "audit.html").read_text(encoding="utf-8"))
    for w in want:
        assert w in page, w
print("  ✓ редът и карето казват обновеното; при провал — причината")
print("\nВсички проверки минаха.")

print("── 22.12.2026 (пакет 22.12, Б2): чужд наблюдаван, затворил ДНЕС на ≥ ±5% → повод за имейл в 15:05 (РЕАЛНО 18.12: 2049.TW +8.6%, 6324.T +0.1%) ──")
b5 = morning()
r5 = preopen.refresh_foreign(b5, NOW, fetch=lambda t: PM[t])
fm = preopen.foreign_moves(r5)
assert [(x["ticker"], x["chg_pct"], x["close_text"], x["place"]) for x in fm] == [("2049.TW", 8.58, "348.00 TWD", "Тайван, днес")], fm
assert preopen.has_news({"foreign_refresh": r5})
from src import main_page
ev = main_page.events({"foreign_refresh": r5})
assert ev == [{"ticker": "2049.TW", "text": "+8.6% — затваряне 348.00 TWD (Тайван, днес) · наблюдаван", "bad": False}], ev
# без днешно затваряне (Yahoo още показва вчера) — не е повод, колкото и да е голямо
old = {"rows": [dict(fm[0], today=False)]}
assert preopen.foreign_moves(old) == [] and not preopen.has_news({"foreign_refresh": old})
print("  ✓ 2049.TW +8.6% (Тайван, днес) — повод и ред в карето; 6324.T +0.1% — не; вчерашно затваряне — не")

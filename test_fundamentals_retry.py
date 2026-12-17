"""
04.12.2026 (пакет 30.11–04.12, А5): Yahoo .info — повторен опит преди стария кеш; всяка отпаднала карта — с причината (включително „няма данни“); пълните списъци.
  • 02.12 и 03.12: нито една нова заявка за .info не мина (0 от 5 и 0 от 10) → вторият опит — след целия цикъл, след паузата и с нов cookie / crumb на yfinance;
    чак след втория неуспех — последните известни от кеша, иначе „няма данни“; причината на всеки неуспех — LAST_STATUS["fundamentals_errors"];
  • банерът на 03.12 рязаше списъка („AMG, CHYM, CR, CRL, EMR, EXPO, IEX, PK …“) — сега пълен;
  • „Отпаднаха от вчера“ в „Нови днес“ — с причината: CSX (buy-stop до 03.12) изчезна на 03.12 без дума — задейства се на 02.12 и влезе в книгата.

РЕАЛНО: tests/fixtures/yahoo_info_DOCN_CORT_CRL_2026-10-07.json (.info на CORT, DOCN, CRL); tests/fixtures/fund_cache_2026-11-27.json (кешът — RGA изтекъл);
tests/fixtures/novelty_drops_2026-12.json — novelty, „Излязоха от вчера“, статусът на скрийнъра, картите и записите в книгите от брифовете на 02.12 и 03.12.
СИНТЕТИЧНО (означено): подмененият yf.Ticker (първият опит — грешка 401 / празен отговор, вторият — реалният .info), датите на „днес“ (в т. 2 — след отчета на RGA),
рамката на брифа от 19.10, тикърът EMR в т. 4.
Пускане: python run_tests.py test_fundamentals_retry
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, re, io, contextlib, pathlib, tempfile, datetime as dt, html as _h
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_fundretry_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import screener, render, data_warnings as dw

INFO = json.loads((ROOT / "tests" / "fixtures" / "yahoo_info_DOCN_CORT_CRL_2026-10-07.json").read_text(encoding="utf-8"))["info"]
CACHE = json.loads((ROOT / "tests" / "fixtures" / "fund_cache_2026-11-27.json").read_text(encoding="utf-8"))["tickers"]
ND = json.loads((ROOT / "tests" / "fixtures" / "novelty_drops_2026-12.json").read_text(encoding="utf-8"))["days"]
CALLS, SLEEPS, CRUMBS = [], [], []


class _T:                                                                    # СИНТЕТИЧНО: първият опит — 401 / празен; вторият — реалният .info (ако има)
    def __init__(self, sym): self.sym = sym

    @property
    def info(self):
        CALLS.append(self.sym)
        first = CALLS.count(self.sym) == 1
        if self.sym == "CORT" and first:
            raise RuntimeError("401 Client Error: Unauthorized — Invalid Crumb")
        if first or self.sym not in INFO:
            return {}
        return copy.deepcopy(INFO[self.sym])


screener.yf = type("Y", (), {"Ticker": _T, "download": None})
screener.time.sleep = lambda s: SLEEPS.append(s)
screener._yf_fresh_crumb = lambda: CRUMBS.append(1)
D = dt.date(2026, 10, 8)

print("── 1. първият опит пада (401 / празен) → вторият, след паузата и с нов crumb, ги оценява ──")
rows = [{"ticker": t, "price": INFO[t].get("currentPrice")} for t in ("CORT", "DOCN", "CRL")]
with contextlib.redirect_stdout(io.StringIO()) as log:
    screener.fundamental_screen(rows, today=D, cache={}, live=set())
F = screener.LAST_FUNDAMENTALS
assert CALLS == ["CORT", "DOCN", "CRL", "CORT", "DOCN", "CRL"] and config.FUNDAMENTALS_RETRY_WAIT_SEC in SLEEPS and CRUMBS == [1], (CALLS, SLEEPS, CRUMBS)
assert {t: F[t]["result"] for t in F} == {"CORT": "criteria", "DOCN": "criteria", "CRL": "criteria"}, F               # РЕАЛНО: като в test_canslim_unavailable
fc = screener.LAST_STATUS["fundamentals_cache"]
assert fc["retried"] == 3 and fc["recovered"] == 3 and fc["requests"] == 3 and screener.LAST_STATUS["fundamentals_errors"] == {} and screener.LAST_STATUS["fundamentals_unavailable"] == []
assert "повторният опит върна 3 от 3" in log.getvalue()
print("  ✓ CORT (401), DOCN, CRL (празни) → след паузата и с нов crumb — оценени; повторният опит върна 3 от 3")

print("── 2. стар кеш — чак след втория неуспех (РЕАЛНО: кешът от 27.11, RGA изтекъл) ──")
CALLS.clear(); SLEEPS.clear(); CRUMBS.clear()
with contextlib.redirect_stdout(io.StringIO()):
    passed = screener.fundamental_screen([{"ticker": "RGA", "price": 200.0}, {"ticker": "TGT", "price": 90.0}], today=dt.date(2027, 2, 20), cache=copy.deepcopy(CACHE), live=set())     # СИНТЕТИЧНО: след отчета на RGA
assert CALLS == ["RGA", "TGT", "RGA", "TGT"] and len(CRUMBS) == 1
assert [r["ticker"] for r in passed] == ["RGA"] and passed[0]["fundamentals_asof"] == "2026-11-25"
assert F["TGT"]["result"] == "unavailable" and F["TGT"]["text"] == "фундаментите (Yahoo .info) не се изтеглиха днес — празен отговор и при повторния опит; CANSLIM не е проверен"
assert screener.LAST_STATUS["fundamentals_errors"] == {"RGA": "празен отговор", "TGT": "празен отговор"} and screener.LAST_STATUS["fundamentals_cache"]["recovered"] == 0
print("  ✓ RGA — последните известни (25.11) едва след втория опит; TGT — „празен отговор и при повторния опит“")
config.FUNDAMENTALS_INFO_RETRY = 0
CALLS.clear()
with contextlib.redirect_stdout(io.StringIO()):
    screener.fundamental_screen([{"ticker": "TGT", "price": 90.0}], today=dt.date(2027, 2, 20), cache={}, live=set())
assert CALLS == ["TGT"] and "повторния" not in F["TGT"]["text"]
config.FUNDAMENTALS_INFO_RETRY = 1
print("  ✓ с FUNDAMENTALS_INFO_RETRY=0 — един опит, както досега")

print("── 3. банерът — пълният списък (РЕАЛНО: статусът на 03.12, 9 без данни) ──")
st = ND["2026-12-03"]["screener_status"]
w = dw._partial_warnings(None, {**st, "fundamentals_cache": {**st["fundamentals_cache"], "retried": 10, "recovered": 1}}, None, None, None, None, False)
msg = next(x["message"] for x in w if x["source"] == "screener")
assert "(AMG, CHYM, CR, CRL, EMR, EXPO, IEX, PK, TRGP)" in msg and "…" not in msg and "повторният опит върна 1 от 10" in msg, msg
assert "без данни 9 (AMG, CHYM, CR, CRL, EMR, EXPO, IEX, PK, TRGP)" in render.fundamentals_note(st)
print("  ✓ „… (AMG, CHYM, CR, CRL, EMR, EXPO, IEX, PK, TRGP) …“ — до 04.12: „… PK …“")

print("── 4. „Отпаднаха от вчера“ — с причината (РЕАЛНО 02.12 и 03.12) ──")
b3, b2 = ND["2026-12-03"], ND["2026-12-02"]
r3 = {s: {x["ticker"]: x["why"] for x in render.dropped_reasons(s, b3["novelty"][s]["dropped"], b3)} for s in ("canslim", "qm", "glb_classic")}
assert r3["canslim"] == {"CSX": "задейства се на 02.12 по $52.90 — в позиция (buy-stop книгата), не е ново предложение"}, r3
assert r3["qm"] == {"CHH": "в позиция от 02.12 @ $125.50 (книгата qm_breakout) — не е ново предложение", "LIVN": "в позиция от 30.11 @ $95.60 (книгата qm_breakout) — не е ново предложение"}, r3
assert r3["glb_classic"] == {"MSI": "+10.3% над линията — над +10% (картата е само за свеж пробив)"}, r3
r2 = {s: {x["ticker"]: x["why"] for x in render.dropped_reasons(s, b2["novelty"][s]["dropped"], b2)} for s in ("canslim", "qm", "glb_classic")}
assert r2["canslim"]["AJG"].startswith("RS линия 93.4%") and r2["canslim"]["NDAQ"] == "задейства се на 01.12 по $111.45 — в позиция (buy-stop книгата), не е ново предложение"
assert r2["canslim"]["OMC"] == "ниво „Тренд без ръст“ — само наблюдение"
assert r2["qm"] == {"EW": "няма данни — причината не е записана в брифа"}                       # скенерът на Kullamägi не записва защо — казва го
assert r2["glb_classic"]["AHR"] == "затвори под линията на 01.12 — изход по отварянето на 02.12 — днес"
assert render.dropped_reasons("canslim", ["EMR"], {"screener_status": {"fundamentals_unavailable": ["EMR"]}}) == [
    {"ticker": "EMR", "why": "няма данни — фундаментите (Yahoo .info) не се изтеглиха днес"}]          # СИНТЕТИЧНО: отпаднал заради .info
print(f"  ✓ CSX — «{r3['canslim']['CSX']}»; CHH, LIVN — в позиция (от 04.12, Б6: „в позиция от …“ вместо „в книгата от …“); MSI — над +10%; EW — „няма данни“ изрично")

print("── 5. страницата (СИНТЕТИЧНО: рамката от 19.10 с реалните части на 03.12) ──")
B = json.loads((ROOT / "tests" / "fixtures" / "brief_2026-10-19.json").read_text(encoding="utf-8"))
br = copy.deepcopy(B)
for k in ("novelty", "watchlist_exits", "screener_status"):
    br[k] = b3[k]
br["watchlist"] = list(br.get("watchlist") or []) + b3["watchlist"]
br["backtest"] = {**(br.get("backtest") or {}), **b3["backtest"]}
with contextlib.redirect_stdout(io.StringIO()):
    page = render.render_dashboard(br, publish=False)
txt = re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", page)))
assert "Отпаднаха от предишния бриф: CSX — задейства се на 02.12 по $52.90 — в позиция (buy-stop книгата), не е ново предложение" in txt, txt[txt.find("Отпаднаха"):][:200]
assert "Отпаднаха от предишния бриф: CHH — в позиция от 02.12 @ $125.50 (книгата qm_breakout)" in txt
print("  ✓ „Отпаднаха от вчера: CSX — задейства се на 02.12 по $52.90 — в позиция (buy-stop книгата) …“")
print("\n✅ test_fundamentals_retry: всичко мина")

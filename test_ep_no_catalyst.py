"""
04.12.2026 (пакет 30.11–04.12, А11): EP — общ преразказ на хода и целева цена на анализатор не са катализатор → „без ясен катализатор“.
Реално: LSCC в карето на 03.12 (+12.5%) с единственото заглавие „Why Is Lattice (LSCC) Up 15% Since Last Earnings Report?“ (Zacks) и RMBS (+10.6%) с „Rambus (RMBS) Stock Looks
Reasonable After A $93 Target Price Lift“. Попътно: VICR на 01.12 — „Vicor Announces New VPD License“ не се позна като новина за компанията, защото в 15:05 името беше само тикърът.

РЕАЛНО: tests/fixtures/ep_no_catalyst_2026-12.json — редовете от карето на 03.12 (LSCC, RMBS), 01.12 (VICR) и 04.11 (BRKR), имената от брифа на 01.12, 14-те заглавия, които
         правилото хваща (от 3096 в историята), 15-те с рейтинг, които не хваща, и всичките 60 заглавия до EP редовете в историята; tests/fixtures/brief_2026-10-19.json — рамката на страницата.
СИНТЕТИЧНО (означено на реда): заглавието „… wins $2 billion contract“, провалите на EDGAR / заглавията, отговорът на модела (функция, която пада, ако бъде извикана), датата и часът на карето.
Пускане: python test_ep_no_catalyst.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib, tempfile, io, contextlib, re, html as _h
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_ep_nc_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import qm_ep, preopen, market_gap, render

FX = json.loads((ROOT / "tests" / "fixtures" / "ep_no_catalyst_2026-12.json").read_text(encoding="utf-8"))
B19 = json.loads((ROOT / "tests" / "fixtures" / "brief_2026-10-19.json").read_text(encoding="utf-8"))
LSCC, RMBS = FX["box_2026-12-03"]
VICR, BRKR = FX["box_2026-12-01_VICR"], FX["box_2026-11-04_BRKR"]

print("── 1. правилото върху реалните заглавия ──")
got = {t: qm_ep.not_catalyst(t) for t in FX["titles_not_catalyst"]}
assert got == FX["titles_not_catalyst"] and len(got) == 14 and sum(1 for k in got.values() if k == "recap") == 9
assert not any(qm_ep.not_catalyst(t) for t in FX["titles_rating"]) and len(FX["titles_rating"]) == 15          # рейтинги / обновления на протоколи — не
ep_hits = sorted(t for t in FX["ep_titles"] if qm_ep.not_catalyst(t))
assert ep_hits == ["Rambus (RMBS) Stock Looks Reasonable After A $93 Target Price Lift", "Why Is Lattice (LSCC) Up 15% Since Last Earnings Report?"], ep_hits
assert qm_ep.not_catalyst(None) is None and qm_ep.not_catalyst("") is None
print(f"  ✓ 14 от 14 (9 преразказа, 5 целеви цени); 0 от 15 с рейтинг; от 60-те заглавия до EP редовете в историята — само LSCC и RMBS (03.12)")

print("── 2. подредбата и какво вижда моделът ──")
win = {"title": "Lattice Semiconductor wins $2 billion contract", "source": "Yahoo"}                              # СИНТЕТИЧНО
rec = {"title": LSCC["headline"]["title"], "source": None}
assert qm_ep.rank_headlines([rec, win], "LSCC", "Lattice Semiconductor") == [win, rec]                         # преразказът — след новината за компанията
assert qm_ep.rank_headlines([rec], "LSCC", "LSCC") == [rec]
sec = {"title": "8-K (SEC), 02.12 16:05 ET: т. 2.02", "source": "SEC"}                                         # СИНТЕТИЧНО
assert qm_ep.catalyst_headlines([rec, win, sec]) == [win, sec]
assert qm_ep.nc_note([rec]) == "заглавията са само общ преразказ на хода — не са катализатор"
assert qm_ep.nc_note([rec, {"title": RMBS["headline"]["title"]}]) == "заглавията са само общ преразказ на хода и целева цена на анализатор — не са катализатор"
assert qm_ep.nc_note([win]) is None


def boom(system, user):                                                                                         # СИНТЕТИЧНО: моделът не бива да се вика
    raise AssertionError("AI извикан за ред само с преразказ")


out, notes = qm_ep.classify_catalysts([{"ticker": "LSCC", "headlines": [rec]}], ai_call=boom)
assert out["LSCC"]["catalyst"] == "unknown" and out["LSCC"]["catalyst_label"] == "Без ясен катализатор" and out["LSCC"]["catalyst_note"].startswith("заглавията са само общ преразказ") and not notes
seen = []
out, _ = qm_ep.classify_catalysts([{"ticker": "LSCC", "headlines": [rec, win]}],
                                  ai_call=lambda s, u: (seen.append(u), json.dumps({"items": [{"ticker": "LSCC", "catalyst": "contract_partnership"}]}))[1])
assert out["LSCC"]["catalyst"] == "contract_partnership" and "wins $2 billion contract" in seen[0] and "Since Last Earnings Report" not in seen[0]
print("  ✓ преразказът — след новината; моделът не го вижда; само преразкази → „Без ясен катализатор“ без AI, с бележка")

print("── 3. карето: „без ясен катализатор“ ──")
assert preopen.no_catalyst(LSCC) == {"why": "заглавието е общ преразказ на хода — не е катализатор"}
assert preopen.no_catalyst(RMBS) == {"why": "заглавието е целева цена на анализатор — не е катализатор"}
assert market_gap.own_news(BRKR) and preopen.no_catalyst(BRKR) is None                                        # 8-K т. 2.02 — катализатор
assert preopen.no_catalyst(VICR) == {"why": "заглавието не е новина за компанията"}                             # 01.12: името в 15:05 беше само „VICR“
assert preopen.no_catalyst({**VICR, "company": FX["names_2026-12-01"]["VICR"]}) is None                       # с името от сутрешния бриф — „Vicor“ е новина за компанията
assert preopen.no_catalyst({**LSCC, "headlines_error": "Yahoo не отговори"}) is None                           # СИНТЕТИЧНО: не се провери ≠ няма
assert preopen.no_catalyst({**LSCC, "filings_error": "EDGAR не отговори"}) is None
assert preopen.no_catalyst({**LSCC, "headline": None}) == {"why": None}
src = (ROOT / "src" / "preopen.py").read_text(encoding="utf-8")
assert 'or (brief.get("names") or {}).get(t)' in src                                                          # 15:05 — и имената от сутрешния бриф
res = {"date": "2026-12-03", "time_ny": "09:05", "time_berlin": "15:05", "ok": True, "session": "2026-12-02", "gaps": [{**g, "no_catalyst": preopen.no_catalyst(g)} for g in (LSCC, RMBS)]}   # СИНТЕТИЧНО: рамката на карето
mail = re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", preopen.email_html(res))))
assert "LSCC (без ясен катализатор) +12.5%" in mail and "„Why Is Lattice (LSCC) Up 15% Since Last Earnings Report?“ — заглавието е общ преразказ на хода — не е катализатор" in mail
br = copy.deepcopy(B19)
br["preopen"] = res
with contextlib.redirect_stdout(io.StringIO()):
    page = render.render_dashboard(br, publish=False)
t = re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", page)))
assert "RMBS без ясен катализатор +10.6%" in t, t[t.find("RMBS"):][:200]
assert "„Rambus (RMBS) Stock Looks Reasonable After A $93 Target Price Lift“ — заглавието е целева цена на анализатор — не е катализатор" in t
print(f"  ✓ LSCC, RMBS (03.12) — „без ясен катализатор“ с причината; BRKR (8-K) — не; VICR — не, с името от сутрешния бриф; „не се провери“ — не")
print(f"    ред (РЕАЛЕН ред от 03.12, рамката — синтетична): «{t[t.find('LSCC без ясен'):][:190]}»")

print("── 4. сутрешната EP карта ──")
b = copy.deepcopy(B19)
cl = qm_ep.classify_catalysts([{"ticker": "LSCC", "headlines": [rec]}], ai_call=boom)[0]["LSCC"]
row = {k: LSCC[k] for k in ("ticker", "gap_pct", "prev_close", "ret63_pct", "neglect", "liquid", "adr")}                    # РЕАЛНИТЕ числа на LSCC от карето на 03.12
row.update(ah_price=LSCC["pm_price"], headlines=[rec], ah_volume_available=True, **{k: v for k, v in cl.items() if k != "ticker"})     # СИНТЕТИЧНО: сутрешен ред от премаркета
row.update(max_stop_pct=round(config.QM_EP_STOP_ADR * row["adr"], 1), max_stop=round(row["ah_price"] * (1 - config.QM_EP_STOP_ADR * row["adr"] / 100), 2))   # формулата на qm_ep.enrich_gappers
b["qm_ep"] = {**(b.get("qm_ep") or {}), "rows": [row]}
with contextlib.redirect_stdout(io.StringIO()):
    page = render.render_dashboard(b, publish=False)
t = re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", page)))
assert "Без ясен катализатор — заглавията са само общ преразказ на хода — не са катализатор" in t
print("  ✓ „Без ясен катализатор — заглавията са само общ преразказ на хода — не са катализатор“")
print("\n✅ test_ep_no_catalyst: всичко мина")

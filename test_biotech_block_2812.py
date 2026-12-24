"""
23.12.2026 (пакет 28.12, В6 / В7): блокът „Тема: Биотехнологии“ — biotech.build от началото до края (кошницата, новините, събитията, списъкът до 10, без дублиране с
„Значими новини“ и „Роботика“), render.biotech_ctx и страницата: редът Значими новини → Роботика → Биотехнологии → Крипто на двете страници, белегът „Биотех“
на картите, „Биотехнологии: нищо ново“, премаркетът до името от карето в 15:05, имейлът — без блока (В7).

РЕАЛНО: tests/fixtures/biotech_news_2026-12-23.json (новините 16–23.12), biotech_arkg_2026-12-23.csv, biotech_xbi_2026-12-22.xlsx (фондовете), biotech_profiles_2026-12-23.json,
        biotech_sec_names_2026-12-23.json; tests/fixtures/brief_2026-12-23.json.gz — истинският бриф от 23.12 07:30 (рамката, „Значими новини“ и „Роботика“ от него).
СИНТЕТИЧНО (означено): движенията до имената, премаркетът от карето, преводът (не се вика — без ключ). Картата CANSLIM за белега (REGN) — от реалния бриф.
Без мрежа, без data/. Пускане: python test_biotech_block_2812.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, gzip, copy, io, contextlib, pathlib, tempfile, datetime as dt, re
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_bio_block_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import biotech as bt, render

FX = ROOT / "tests" / "fixtures"
news = json.loads((FX / "biotech_news_2026-12-23.json").read_text(encoding="utf-8"))
prof = json.loads((FX / "biotech_profiles_2026-12-23.json").read_text(encoding="utf-8"))["profiles"]
sec = json.loads((FX / "biotech_sec_names_2026-12-23.json").read_text(encoding="utf-8"))["map"]
B = json.loads(gzip.decompress((FX / "brief_2026-12-23.json.gz").read_bytes()))
raw = {"ARKG": (FX / "biotech_arkg_2026-12-23.csv").read_bytes(), "XBI": (FX / "biotech_xbi_2026-12-22.xlsx").read_bytes()}
fund = lambda f: (lambda a: {"as_of": a[0], "rows": a[1]})(bt.parse_arkg(raw[f].decode()) if f == "ARKG" else bt.parse_xbi(raw[f]))
rows = [dict(r, feed=True) for v in news["feeds"].values() for r in v] + [dict(r, query=k) for k, g in news["google"].items() for d, v in g.items() for r in v]
days = sorted({d for g in news["google"].values() for d in g})
(config.DATA_DIR / bt.BASKET_NAME).write_text(json.dumps({"profiles": {t: {**p, "fetched": "2026-12-23"} for t, p in prof.items()}}), encoding="utf-8")
moves = lambda ts: {t: {"pct": 4.4, "date": "2026-12-22"} for t in ts}                      # СИНТЕТИЧНО: движенията до имената
shown = [n.get("headline") for n in B.get("news") or []] + [n.get("headline") for n in ((B.get("robotics") or {}).get("news") or {}).get("list") or []]

print("── biotech.build за брифа от 23.12 (прозорецът 22.12 06:30 → 23.12 06:30 UTC) ──")
now = dt.datetime(2026, 12, 23, 6, 30, tzinfo=dt.timezone.utc)
since = dt.datetime(2026, 12, 22, 6, 30, tzinfo=dt.timezone.utc)
with contextlib.redirect_stdout(io.StringIO()):
    out = bt.build("2026-12-23", since, B.get("names") or {}, now=now, collect_fn=lambda w: (rows, {}, days), fund_fn=fund, qs_fn=False, move_fn=moves, sec=sec,
                   shown=shown + ["AstraZeneca axes bispecific cancer drug in research setback"], crl_fn=False)      # + едно заглавие „от Значими новини“ (СИНТЕТИЧНО); отказите от openFDA — в test_biotech_fixes_2812b
print(f"  кошница {out['basket']['n']} ({', '.join(f'{f} {d.get(chr(97) + "s_of")}' for f, d in out['basket']['funds'].items())}) · вън {len(out['excluded'])} · "
      f"събития {len(out['events'])} · списък {len(out['news']['list'])} от {out['news']['list_pool']} · вън от събитията {out['skipped']}")
for e in out["events"]:
    print("   ", bt.event_line(e)[:140])
assert [m["ticker"] for m in out["members"] if m["ticker"] == "XENE"] == ["XENE"], "28.12-б: и заглавията без номер на фаза се броят — XENE (фаза 3, 16.12) е ново име"
assert out["basket"]["n"] == 143 and out["basket"]["funds"]["ARKG"]["as_of"] == "2026-12-23" and out["basket"]["funds"]["XBI"]["as_of"] == "2026-12-22"
assert 4 <= len(out["events"]) <= config.BIOTECH_EVENTS_MAX and len(out["news"]["list"]) <= config.BIOTECH_LIST_MAX
# fixes-2812-б (24.12): качество, не бройка — до 24.12 списъкът се пълнеше до 10; при строгото правило на 23.12 минават 7 от 90 (РЕАЛНИ заглавия)
# fixes-2812-v (т. 3): „FDA Approves Zenddmya, Entyvio“ — същата история като одобренията на Gilead и Takeda днес → в одита, с причината (7 → 6)
want7 = ["Chinese biotech Innovent to acquire Puhe", "Formation Bio licenses bone disease", "Saphnelo LAVENDER Phase III trial meets",
         "Coultreon secures EU CTIS clearance", "MIMEDX Announces FDA 510(k) Clearance", "AbbVie signs USD 2.2bn Chinese deal"]
got7 = [n["headline"] for n in out["news"]["list"]]
assert len(got7) == 6 and all(g.startswith(w) for g, w in zip(got7, want7)), got7
rj = {r["headline"]: r["why"] for r in out["news"]["rejected"]}
assert next(v for k, v in rj.items() if k.startswith("FDA Approves Zenddmya, Entyvio")).startswith("същата история като събитието днес: Одобрение · "), rj
for h in ("GSK suspends phase 3 trials of Hansoh-sourced cancer ADC", "Korean biotech Quracle wins FDA approval for CU06 Phase 2b trial in DME",
          "Ian Mortimer on Xenon Pharmaceuticals’ push for FDA approval", "BriaCell Targets 2027 Approval Filing, Pending Successful Phase 3 Interim Data Readout"):
    assert "не е голяма новина" in rj.get(h, ""), (h, rj.get(h))                          # компанията сама спира, разрешение за изпитване, бъдещо — не са голяма новина
ev_h = {h for e in out["events"] for h in e["all"]}
lh = [n["headline"] for n in out["news"]["list"]]
assert not ev_h & set(lh), "заглавие на събитие и в списъка"
assert not set(shown) & (ev_h | set(lh)), "заглавие от „Значими новини“ / „Роботика“ — повторено"
assert "AstraZeneca axes bispecific cancer drug in research setback" not in lh
assert all(not re.search(bt._LIST_SKIP, h, re.I) for h in lh), "класация / мнение в списъка"
# 28.12-б (т. 11): движението — само от сесия, отворила след първото заглавие (22.12 09:30 Ню Йорк = 14:30 UTC); по-късните — без число
for e in out["events"]:
    after = (e.get("first_published") or "9") <= "2026-12-22T14:30Z"
    assert (e["move"] == {"pct": 4.4, "date": "2026-12-22"}) == after and e["move_before"] == (not after), (e["ticker"], e.get("first_published"), e["move"])
assert any(e["move"] for e in out["events"]) and any(e["move_before"] for e in out["events"]), "и двата случая в реалния прозорец"
saved = json.loads((config.DATA_DIR / bt.NEWS_NAME).read_text(encoding="utf-8"))
assert saved["days"] and all("2026-12-09" <= d < "2026-12-23" for d in saved["days"]), ("броят по ден — само пълните дни, до 14 дни назад", sorted(saved["days"]))
assert json.loads((config.DATA_DIR / bt.BASKET_NAME).read_text(encoding="utf-8"))["funds"]["XBI"]["fetched"] == "2026-12-23"

print("── render.biotech_ctx ──")
br = copy.deepcopy(B)
br["biotech"] = out
br["preopen"] = {**(br.get("preopen") or {}), "biotech_pm": {out["events"][0]["ticker"]: {"pct": -3.2, "date": "2026-12-23"}}}     # СИНТЕТИЧНО: премаркетът в 15:05
first = out["events"][0]["ticker"]
c = render.biotech_ctx(br)
assert c["open"] and len(c["events"]) == len(out["events"]) and c["events"][0]["pm_txt"] == "премаркет −3.2% (23.12)" and c["events"][0]["move_txt"] == "+4.4% (22.12)"
assert c["events"][0]["label"][:1].isupper() and all("Inc." not in e["name"] for e in c["events"])
assert c["tags"].get("CRSP", "").startswith("Тема „Биотехнологии“ — в кошницата от") and first in c["tags"]
assert any(h["ticker"] == "REGN" and h["where"] == "CANSLIM" for h in c["hits"]), c["hits"]                  # РЕАЛНО: REGN е карта CANSLIM в брифа от 23.12
assert len(c["excluded"]) == len(out["excluded"]) and any(r.startswith("Предстои решение на FDA") for r in c["rules"])
assert render.biotech_ctx({"date": "2026-12-22"}) is None, "стар бриф — без блока"
assert render.biotech_ctx({"biotech": None})["line"] == "Биотехнологии: не се провери днес"
quiet = {"members": [], "events": [], "news": {"ok": True, "list": []}, "basket": {}, "move": {"text": None, "n": 140, "of": 142}}
assert render.biotech_ctx({"biotech": quiet}) == {**render.biotech_ctx({"biotech": quiet}), "open": False, "line": "Биотехнологии: нищо ново"}
bad = {**quiet, "news": {"ok": False, "list": [], "errors": {"STAT": "HTTP 503"}}}
assert render.biotech_ctx({"biotech": bad})["line"].startswith("Биотехнологии: новините не се изтеглиха") and "STAT: HTTP 503" in render.biotech_ctx({"biotech": bad})["line"]
print("  ✓ събитията с движението и премаркета; белегът; „нищо ново“; паднали новини — казва се")

print("── страницата: редът и белегът (двете страници); имейлът — без блока (В7) ──")
with contextlib.redirect_stdout(io.StringIO()):
    audit = render.render_dashboard(br, publish=False)
main = (config.DOCS_DIR / "index.html").read_text(encoding="utf-8")
for page in (main, audit):
    i_news, i_rob, i_bio, i_cr = (page.index(x) for x in ("Значими новини", "Тема: Роботика" if "Тема: Роботика" in page else "Роботика:", "Тема: Биотехнологии", "Крипто ·"))
    assert i_news < i_rob < i_bio < i_cr, (i_news, i_rob, i_bio, i_cr)
    assert ">Биотех<" in page or "Биотех<span" in page, "белегът „Биотех“ на картата"
    blk = page[i_bio:i_cr]
    if page is audit:
        assert blk.count('class="news-item"') == len(c["events"]) + len(c["list"]) and "Съставът на кошницата (143)" in blk and "Вън от темата по правилото (" in blk
        assert "какво измерва" in blk and "robotics-basket" in page
    else:                                                                          # 28.12-б (т. 8 / 9 / 3): главната — до 8 реда, без състава и методиката; емисии — до 2
        n_main = blk.count('class="news-item"')
        assert n_main == len(c["main_events"]) + len(c["main_list"]) <= config.BIOTECH_MAIN_ROWS, n_main
        assert c["main_rows"] == bt.main_order(c["events"], c["list"]), "fixes-2812-v (т. 1): събитията и новините — заедно, по значимост"
        import markupsafe
        pos = [blk.find(str(markupsafe.escape(x["row"]["headline"][:20]))) for x in c["main_rows"]]                 # редът на страницата — като main_rows
        assert -1 not in pos and pos == sorted(pos), pos
        assert sum(1 for e in c["main_events"] if e["kind"] == "offering") <= config.BIOTECH_MAIN_OFFERINGS
        assert "Съставът на кошницата" not in blk and "Вън от темата по правилото" not in blk and "какво измерва" not in blk and "robotics-basket" not in page
        assert (f"още {c['main_more']} — в одита" in blk) == bool(c["main_more"])
    assert c["events"][0]["headline"].replace("’", "&#39;")[:25] in blk or c["events"][0]["headline"][:25] in blk
    if "Тема: Роботика" in page:                                                  # fixes-2812 (т. 6): „Кошница: N дружества …“ на роботиката — само в одита
        rblk = page[i_rob:i_bio]
        assert ("robotics-basket-line" in rblk and "Кошница: " in rblk) if page is audit else ("Кошница: " not in rblk and "robotics-basket-line" not in rblk), rblk[-600:]
with contextlib.redirect_stdout(io.StringIO()):
    em = render.render_email(br)
assert "Роботика" in em and "Биотехнологии" not in em and out["events"][0]["headline"][:30] not in em, "В7: без имейл засега"
print("  ✓ Значими новини → Роботика → Биотехнологии → Крипто; „Биотех“ на картата; имейлът — без блока")
print("OK")

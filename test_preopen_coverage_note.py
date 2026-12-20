"""
10.12.2026 (пакет 10.12, А7): причината до „Премаркет за N от M тикъра“. 08.12 — 501 от 918 (55%) при 64% предишния ден: всички 10 партиди изтеглени, 415 от 416-те без цена —
без нито една сделка в премаркета до 09:05 Ню Йорк (Yahoo дава 5-мин. бар само при сделка). Не е провал на тегленето — по-тих премаркет; редът вече го казва и сравнява с обичайното.

РЕАЛНО: tests/fixtures/preopen_coverage_2026-12-10.json — coverage и причините от всички карета в 15:05 (04.11–10.12); tests/fixtures/ep_aaon_sanm_2026-11-10.json и
         brief_2026-10-19.json — рамката на карето и страницата. СИНТЕТИЧНО (означено на реда): провалена партида.
Пускане: python test_preopen_coverage_note.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib, tempfile, io, contextlib, re, html as _h, datetime as dt
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_pm_cov_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import preopen, render

FX = json.loads((ROOT / "tests" / "fixtures" / "preopen_coverage_2026-12-10.json").read_text(encoding="utf-8"))["boxes"]
FRAME = json.loads((ROOT / "tests" / "fixtures" / "ep_aaon_sanm_2026-11-10.json").read_text(encoding="utf-8"))["preopen"]
B19 = json.loads((ROOT / "tests" / "fixtures" / "brief_2026-10-19.json").read_text(encoding="utf-8"))
flat = lambda s: re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", s)))
hist_dir = config.DATA_DIR / "preopen"
hist_dir.mkdir()
for d, b in FX.items():
    (hist_dir / f"{d}.json").write_text(json.dumps(b, ensure_ascii=False), encoding="utf-8")

print("── 1. РЕАЛНО: историята от файловете — 20 карета преди 08.12, без 27.11 (0 от 918) ──")
h = preopen.coverage_history(dt.date(2026, 12, 8))
assert len(h) == 20 and round(min(h)) == 58 and round(max(h)) == 81, (len(h), min(h), max(h))
assert all(x > 0 for x in preopen.coverage_history(dt.date(2026, 12, 1)))
print(f"  ✓ {len(h)} карета: {min(h):.0f}–{max(h):.0f}%")

print("── 2. РЕАЛНО: 08.12, 07.12, 01.12 ──")
note = lambda d: preopen.coverage_note(FX[d]["coverage"], FX[d]["missing"], preopen.coverage_history(dt.date.fromisoformat(d)))
assert note("2026-12-08") == ("55% — под обичайното (последните 20 карета: 58–81%, медиана 68%); всички 10 партиди изтеглени — "
                              "415 от 416 без нито една сделка в премаркета (Yahoo дава бар само при сделка)"), note("2026-12-08")
assert note("2026-12-07").startswith("64% — под медианата (последните 20 карета: 58–81%, медиана 69%)")
assert note("2026-12-01").startswith("81% — над обичайното")
print("  ✓ 08.12 «" + note("2026-12-08") + "»")

print("── 3. СИНТЕТИЧНО: паднала партида; без история ──")
c = {**FX["2026-12-08"]["coverage"], "batches_failed": 2}
assert "2 от 10 партиди не се изтеглиха" in preopen.coverage_note(c, FX["2026-12-08"]["missing"], h)
assert preopen.coverage_note(FX["2026-12-08"]["coverage"], None, []) == "55%; всички 10 партиди изтеглени"
print("  ✓ «" + preopen.coverage_note(c, FX["2026-12-08"]["missing"], h)[:90] + "…»")

# 19.12.2026 (пакет 19.12, Г2) — РЕАЛНО: броят от карето на 18.12 (917 поискани, 494 с премаркет; 417 без бари + 6 неизвестни). До 19.12: „423 от 423 без нито една сделка“
M18 = {"n": 423, "by_reason": [{"reason": "няма премаркет бари днес до 09:05 Ню Йорк", "n": 417},
                               {"reason": "няма премаркет бари днес до 09:05 Ню Йорк; Yahoo не върна котировка (2 опита) — не се знае дали има сделки", "n": 6}]}
n18 = preopen.coverage_note({"requested": 917, "with_pm": 494, "batches": 10}, M18, [])
assert n18.endswith("417 от 423 без нито една сделка в премаркета (Yahoo дава бар само при сделка), за 6 не се знае"), n18
tx18 = preopen.missing_text({**M18, "requested": 917, "by_reason": [{**g, "tickers": ["WMG"]} for g in M18["by_reason"]]})
assert tx18.count("(Yahoo дава бар само при сделка)") == 1 and "не се знае дали има сделки: 6" in tx18, tx18
print("  ✓ «" + n18 + "»")

print("── 4. Страницата и имейлът (СИНТЕТИЧНО: рамката на карето от 10.11) ──")
box = {**FRAME, "date": "2026-12-08", "time_ny": "09:05", "time_berlin": "15:05", "gaps": [], "levels": [], "watch": [], "econ": [],
       "coverage": {**FX["2026-12-08"]["coverage"], "note": note("2026-12-08")}}
b = copy.deepcopy(B19)
b["preopen"] = box
with contextlib.redirect_stdout(io.StringIO()):
    page = flat(render.render_dashboard(b, publish=False))
    mail = flat(preopen.email_html(box))
assert "Премаркет за 501 от 918 тикъра (универсът на скенерите 915, както сутринта + 3 извън него — наблюдаваните, картите и книгите) — 55% — под обичайното" in page
assert "501 от 918" not in mail      # 20.12.2026 (пакет 20.12): подробностите са в одитната страница (непълен е само под прага)
print("  ✓ редът на страницата и в имейла")
print("\n✅ test_preopen_coverage_note: всичко мина")

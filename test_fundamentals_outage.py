"""
11.12.2026 (пакет 11.12, Б3): фундаментите без данни на 11.12 (H, MCK, PFGC, PTC, SLAB), а от 04.12 — 0. Причината: нито една от 5-те НОВИ заявки към Yahoo .info
не върна данни, и повторният опит (след 20 с и с нов cookie / crumb) — 0 от 5; в същото пускане и Magic Formula (също .info) не се обнови. Следобед на 11.12 и петте
връщат пълни данни. Така и на 24.11 (33 от 33), 02.12 (5 от 5), 03.12 (10 от 10 — 9 без данни, 1 от стария кеш) — прекъсване на източника за цялото пускане,
не на тикърите; между тях (04–10.12) новите заявки са 2–20 на ден и минават. Повторният опит работи (пуска се), но не помага при такова прекъсване.
Сега банерът и редът „Фундаменти: …“ го казват: „нито една нова заявка към Yahoo .info не върна данни (5 от 5): прекъсване на източника в това пускане, не на тези тикъри“.

РЕАЛНО: tests/fixtures/fundamentals_outage_2026-12-11.json — screener_status и health от петте брифа. СИНТЕТИЧНО: частичен провал (т. 2); рамката на страницата.
Пускане: python test_fundamentals_outage.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib, tempfile, io, contextlib, re, html as _h
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_fund_outage_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import data_warnings as dw, render

FX = json.loads((ROOT / "tests" / "fixtures" / "fundamentals_outage_2026-12-11.json").read_text(encoding="utf-8"))["briefs"]

print("── 1. РЕАЛНО: четирите дни на прекъсване; 10.12 — нормален ──")
got = {d: dw.fundamentals_outage_text(v["screener_status"]) for d, v in FX.items()}
assert got["2026-12-10"] is None and all(got[d] for d in ("2026-11-24", "2026-12-02", "2026-12-03", "2026-12-11")), got
assert got["2026-12-11"] == "нито една нова заявка към Yahoo .info не върна данни (5 от 5): прекъсване на източника в това пускане, не на тези тикъри"
assert "(10 от 10)" in got["2026-12-03"] and "(33 от 33)" in got["2026-11-24"]
assert all(any(h.get("check") == "cache" for h in FX[d]["health"]) for d in ("2026-11-24", "2026-12-02", "2026-12-03", "2026-12-11"))     # и Magic Formula — същите дни
sc11 = FX["2026-12-11"]["screener_status"]
assert sc11["fundamentals_cache"]["retried"] == 5 and sc11["fundamentals_cache"]["recovered"] == 0 and sc11["fundamentals_unavailable"] == ["H", "MCK", "PFGC", "PTC", "SLAB"]
print("  ✓ 24.11 (33 от 33), 02.12 (5 от 5), 03.12 (10 от 10), 11.12 (5 от 5; повторен опит 5 → 0); в същите дни — и здравната проверка за Magic Formula")

print("── 2. СИНТЕТИЧНО: една нова заявка мина / повторният опит върна една → не е прекъсване ──")
part = copy.deepcopy(sc11); part["fundamentals_cache"]["requests"] = 6
assert dw.fundamentals_outage_text(part) is None
rec = copy.deepcopy(sc11); rec["fundamentals_cache"]["recovered"] = 1
assert dw.fundamentals_outage_text(rec) is None and dw.fundamentals_outage_text({}) is None and dw.fundamentals_outage_text(None) is None
print("  ✓ частичен провал — без текста за прекъсване")

print("── 3. Банерът и редът „Фундаменти: …“ (РЕАЛНО 11.12) ──")
line = render.fundamentals_all_checked(sc11)
assert line == ("Фундаменти: проверени 75 · днес от Yahoo 0 · от кеша 70 · без данни 5 (H, MCK, PFGC, PTC, SLAB) · повторен опит 5 → върнати 0 · "
                "нито една нова заявка към Yahoo .info не върна данни (5 от 5): прекъсване на източника в това пускане, не на тези тикъри."), line
with contextlib.redirect_stdout(io.StringIO()):
    ws = dw.collect({}, sc11)
ban = [w["message"] for w in ws if w.get("source") == "screener" and "CANSLIM: фундаментите" in w.get("message", "")]
assert len(ban) == 1 and ban[0].endswith("повторният опит върна 0 от 5 — нито една нова заявка към Yahoo .info не върна данни (5 от 5): прекъсване на източника в това пускане, не на тези тикъри."), ban
print(f"  ✓ {line}")
print(f"  ✓ банерът: «…{ban[0][-170:]}»")
print("\n✅ test_fundamentals_outage: всичко мина")

"""
11.12.2026 (пакет 11.12, В2 — решение от 10.12, въпрос 11): „в крак с пазара“ при наблюдаваните — само по 4 седм. (мъртвата зона ±1); 12 седм. не се виждаше в думата.
DOCU в брифа от 19.11: RS −0.5 / +31.2 → „в крак с пазара“, а за 12 седм. води с 31 пункта. Както при секторите от 10.12 (В11, sector_layer.word_12w): до думата —
„за 4 седм. · за 12 седм. води / изостава“. Думата не се сменя (по нея са проверките). По всички брифове: 7 от 252 реда на наблюдаваните (6 дни; CRM 02.11, ELF 13.11,
DOCU 18–19.11, ACN 19.11, CRBG 20.11 и 04.12) — всички „води“; „изостава“ още не се е случвало.

РЕАЛНО: tests/fixtures/watch_rs_12w_2026-11-19.json — затварянията на DOCU, ACN, SPY до 18.11 (Yahoo); числата съвпадат с брифа от 19.11. СИНТЕТИЧНО: „изостава“
(т. 2); рамката на страницата.
Пускане: python test_watch_rs_12w.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib, tempfile, io, contextlib, re, html as _h
import pandas as pd
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_watch_rs12_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import watch_monitor as wm, render

FX = json.loads((ROOT / "tests" / "fixtures" / "watch_rs_12w_2026-11-19.json").read_text(encoding="utf-8"))["closes"]
cl = {t: pd.Series(list(v.values()), index=pd.to_datetime(list(v.keys()))) for t, v in FX.items()}
flat = lambda s: re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", s)))

print("── 1. РЕАЛНО: DOCU и ACN — брифът от 19.11 ──")
docu, acn = wm.price_facts(cl["DOCU"], cl["SPY"]), wm.price_facts(cl["ACN"], cl["SPY"])
assert (docu["date"], docu["rs_20"], docu["rs_60"], docu["rs_word"], docu["rs_word_12w"]) == ("2026-11-18", -0.5, 31.2, "в крак с пазара", "за 12 седм. води"), docu
assert (acn["rs_20"], acn["rs_60"], acn["rs_word"], acn["rs_word_12w"]) == (0.2, 26.4, "в крак с пазара", "за 12 седм. води"), acn
cut = wm.price_facts(cl["DOCU"].iloc[:-20], cl["SPY"].iloc[:-20])                                  # РЕАЛНО: 20 сесии по-рано — извън мъртвата зона → без бележка
assert cut.get("rs_word") != "в крак с пазара" and "rs_word_12w" not in cut, cut
print(f"  ✓ DOCU −0.5 / +31.2 → «в крак с пазара за 4 седм. · за 12 седм. води»; ACN +0.2 / +26.4 — същото; 20 сесии по-рано ({cut.get('rs_word')}) — без бележка")

print("── 2. СИНТЕТИЧНО: за 12 седм. изостава / и 12 седм. в зоната ──")
spy = cl["SPY"]
weak = spy * 1.0; weak.iloc[:-60] = weak.iloc[:-60] * 1.15                                        # 15% над SPY преди 60 сесии, после в крак — изостава за 12 седм.
w = wm.price_facts(weak, spy)
assert w["rs_word"] == "в крак с пазара" and w["rs_word_12w"] == "за 12 седм. изостава", w
same = wm.price_facts(spy * 1.0, spy)
assert same["rs_word"] == "в крак с пазара" and "rs_word_12w" not in same
print("  ✓ «за 12 седм. изостава»; без разлика и за 12 седм. — без бележка")

print("── 3. Таблицата (СИНТЕТИЧНО: рамката на брифа от 19.10) ──")
b = copy.deepcopy(json.loads((ROOT / "tests" / "fixtures" / "brief_2026-10-19.json").read_text(encoding="utf-8")))
b["watch"] = [{"ticker": "DOCU", "name": "DocuSign, Inc.", "facts": {"price": docu, "earnings": {}}, "news": [], "quiet": True}]
with contextlib.redirect_stdout(io.StringIO()):
    page = flat(render.render_dashboard(b, publish=False))
assert "-0.5 / +31.2 в крак с пазара за 4 седм. · за 12 седм. води" in page, page[page.find("DOCU"):page.find("DOCU") + 300]
old = copy.deepcopy(b); old["watch"][0]["facts"]["price"].pop("rs_word_12w")
with contextlib.redirect_stdout(io.StringIO()):
    op = flat(render.render_dashboard(old, publish=False))
assert "-0.5 / +31.2 в крак с пазара" in op and "за 4 седм. · за 12 седм." not in op                 # стар бриф — както преди
print("  ✓ «−0.5 / +31.2 в крак с пазара за 4 седм. · за 12 седм. води»; стар бриф — без бележката")
print("\n✅ test_watch_rs_12w: всичко мина")

"""
23.12.2026 (пакет 23.12-б, т. 4): преизчислен бриф → ред на двете страници и в имейла в 15:05 „↻ Преизчислено с данните за ДД.ММ — нови карти: …“
(или „без промяна в картите“), а новите плочки на главната — със знака „↻“. 23.12 REGN се появи на главната без знак: recompute.changes гледа всички карти
(CANSLIM = action ∪ watchlist; REGN беше в watchlist и сутринта — too_wide) и казваше „картите са същите“; сега — плочките, които главната показва.

РЕАЛНО: tests/fixtures/recompute_main_2026-12-23.json.gz — извадка от сутрешния бриф на 23.12 (commit 4c974df; Yahoo без бар за 22.12) и от преизчисления
в 15:05 (commit 0c60259); tests/fixtures/preopen_box_2026-12-21.json — карето от 21.12 (за имейла). СИНТЕТИЧНО (означено): "main" без промяна / с отпаднала карта.
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, gzip, copy, pathlib

ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from src import recompute as rc, main_page as mp, preopen  # noqa: E402

FX = json.loads(gzip.decompress((ROOT / "tests" / "fixtures" / "recompute_main_2026-12-23.json.gz").read_bytes()))
AM, PM = FX["morning"], FX["recomputed"]

# 1. Реално: сутринта главната нямаше плочки; след преизчисляването — REGN (CANSLIM); старото сравнение казваше „нови NDAQ, SHOP, TRGP“ (не на главната)
assert rc.main_cards(AM) == {"CANSLIM": [], "Kullamägi": [], "EP": [], "GLB": []}
d = rc.main_diff(AM, PM)
assert d == {"new": [{"ticker": "REGN", "screener": "CANSLIM"}], "dropped": []}, d
assert "CANSLIM: нови NDAQ, SHOP, TRGP" in PM["recomputed"]["changes"]

# 2. Редът: живият запис от 23.12 (без "main") — само с какви данни (картите на главната тогава не са записани); с "main" — новите карти
assert mp.recomputed_line(PM) == "↻ Преизчислено с данните за 22.12"
new = {**PM, "recomputed": {**PM["recomputed"], "main": d}}
assert mp.recomputed_line(new) == "↻ Преизчислено с данните за 22.12 — нови карти: REGN (CANSLIM)"
assert mp.recomputed_line(AM) is None and mp.recomputed_line(None) is None
same = {**PM, "recomputed": {**PM["recomputed"], "main": {"new": [], "dropped": []}}}                       # СИНТЕТИЧНО
assert mp.recomputed_line(same) == "↻ Преизчислено с данните за 22.12 — без промяна в картите"
gone = {**PM, "recomputed": {**PM["recomputed"], "main": {"new": [], "dropped": [{"ticker": "EXPD", "screener": "CANSLIM"}]}}}   # СИНТЕТИЧНО
assert mp.recomputed_line(gone) == "↻ Преизчислено с данните за 22.12 — отпаднаха: EXPD (CANSLIM)"
assert mp.recomputed_line({**PM, "recomputed": {**PM["recomputed"], "main": {"error": "KeyError"}}}).endswith("плочките на главната не се сравниха (виж одита)")

# 3. Знакът „↻“ на новата плочка (и само на нея); без преизчисляване — етикетът както досега
t = mp.scanners(new)["canslim"]["tiles"]
assert [(x["ticker"], x["label"]) for x in t] == [("REGN", "↻ нов днес · чака пробив")], t
assert [x["label"] for x in mp.scanners(PM)["canslim"]["tiles"]] == ["нов днес · чака пробив"]

# 4. merge записва сравнението (реалните двата брифа; цените на наблюдаваните — подменени, без мрежа)
m = rc.merge(copy.deepcopy(PM), copy.deepcopy(AM), facts_fn=lambda tickers: {})
assert m["recomputed"]["main"] == d and mp.recomputed_line(m).endswith("нови карти: REGN (CANSLIM)"), m["recomputed"]

# 5. Двете страници (общата част на шаблона, над „Движение на деня“) и имейлът в 15:05
tpl = (ROOT / "templates" / "dashboard.html.j2").read_text(encoding="utf-8")
i = tpl.index("{% if recomputed_line %}")
assert tpl.rindex("{% if main %}", 0, i) < tpl.rindex("{% endif %}", 0, i) and i < tpl.index('{% include "main/moves.html.j2" %}')     # не в клона само на едната страница
assert "recomputed_line=main_page.recomputed_line(brief)" in (ROOT / "src" / "render.py").read_text(encoding="utf-8")
box = json.loads((ROOT / "tests" / "fixtures" / "preopen_box_2026-12-21.json").read_text(encoding="utf-8"))
h = preopen.email_html({**box, "recomputed_line": mp.recomputed_line(new)})
assert "↻ Преизчислено с данните за 22.12 — нови карти: REGN (CANSLIM)" in h
assert "↻" not in preopen.email_html(box)
assert preopen.main_page_line(new) == mp.recomputed_line(new) and preopen.main_page_line(AM) is None
print("test_recompute_line: OK — REGN (CANSLIM) на реалния 23.12, знакът „↻“, двете страници и имейлът")

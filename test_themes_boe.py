"""
17.12.2026 (пакет 17.12, Б1): голямата новина не се изпуска — решението на Bank of England (17.12, 12:00 UTC: лихвата остава 4%, паундът пада) не беше нито в новините,
нито в „Топ теми сега“ в 15:05.

ДИАГНОЗАТА (реални данни, 17.12): заглавията БЯХА в пула в 15:05 — FT ×2 („Bank of England holds rates at 4%“, „… steady at 4%“), Reuters ×3 („Bank of England wrong-foots
investors …“, „… set to raise rates …“, „ECB readies hike after pound downed by BoE rate hold“), сутринта — Reuters „Dollar steady … ahead of ECB, BoE decisions“. Темата не стана:
„BANK“ е в общите думи (19.11) → остава „ENGLAND“ в 4 заглавия от 2 издатели (< 3 издатели, < 6 заглавия); „BoE“ беше отделно име. Поправката: съставното име „X of Y“
(Bank of England, House of Lords) е ЕДНО име, а съкращението му в пула (BoE) — същото → 6 заглавия → тема по старото правило (≥ 6 заглавия). Темата е 8-а по ред
(след 7 теми с ≥ 3 издатели) → редът „Още теми“ (THEME_MORE_MAX = 8) под първите три. Без списък с централни банки.

РЕАЛНО: tests/fixtures/themes_boe_2026-12-17.json — сутрешният пул (preopen.morning_pool от брифа на 17.12) + новите заглавия в карето в 15:05 (data/preopen/2026-12-17.json).
СИНТЕТИЧНО (означено): т. 3 — рамката на страницата (tests/fixtures/brief_2026-10-19.json) с подменени теми.
Пускане: python test_themes_boe.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib, tempfile
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_boe_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import top_themes as tt, render

FX = json.loads((ROOT / "tests" / "fixtures" / "themes_boe_2026-12-17.json").read_text(encoding="utf-8"))
NEW = [{"title": t, "source": s, "published": d} for s, d, t in FX["new_items"]]
ROWS = FX["morning_pool"] + NEW                                     # сутрешният пул — [източник, час, заглавие] (както в news_diag)
TITLES = [r[2] if isinstance(r, list) else r["title"] for r in ROWS]

print("── 1. РЕАЛНО: съставното име и съкращението ──")
assert tt.compounds("Bank of England holds rates at 4%") == [("BANK OF ENGLAND", 0, 15)]
assert tt.acronym("BANK OF ENGLAND") == "BOE"
caps = tt._later_caps(TITLES)
assert tt.tokens("Bank of England holds rates at 4%", caps, set()) == {"BANK OF ENGLAND"}
assert "BANK OF ENGLAND" in tt.tokens("ECB readies hike after pound downed by BoE rate hold - Reuters", caps, set(), {"BOE": "BANK OF ENGLAND"})
assert tt.tokens("UK PM Burnham sets out plan to abolish House of Lords - Reuters", caps, set()) >= {"BURNHAM", "HOUSE OF LORDS"}
print("  ✓ „Bank of England“ → BANK OF ENGLAND; BoE → същото; „House of Lords“ — едно име")

print("── 2. РЕАЛНО: 15:05 на 17.12 — темата Bank of England ──")
th = tt.themes(ROWS, max_n=config.THEME_MAX + config.THEME_MORE_MAX)
boe = [t for t in th if "BANK OF ENGLAND" in t["names"]]
assert boe, [t["key"] for t in th]
b = boe[0]
assert b["key"] == "Bank of England" and b["n_publishers"] == 2 and b["n_headlines"] == 6 and b["front"], b
assert sorted(b["publishers"]) == ["FT", "Reuters"]
pos = th.index(b)
assert config.THEME_MAX <= pos < config.THEME_MAX + config.THEME_MORE_MAX, pos
assert [t["key"] for t in th[:3]] == ["Nvidia–Lutnick–Senate–Commerce", "Epstein–Trump", "Fed"], [t["key"] for t in th[:3]]   # 22.12.2026 (Г1): „Senate–Duterte“ (китайските коли, Lutnick, Филипините) — вън
more = tt.more_summary(th[config.THEME_MAX:])
assert any(m["key"] == "Bank of England" for m in more) and all("items" not in m for m in more)
print(f"  ✓ тема №{pos + 1}: 2 издатели (FT, Reuters), 6 заглавия — в „Още теми“; първите три — без промяна")

print("── 3. СИНТЕТИЧНО (рамка): редът „Още теми“ на страницата ──")
fr = json.loads((ROOT / "tests" / "fixtures" / "brief_2026-10-19.json").read_text(encoding="utf-8"))
fr["top_themes"] = [{k: v for k, v in t.items() if k != "items"} for t in th[:3]]
fr["top_themes_more"] = more
html = render.render_dashboard(fr, publish=False)
assert "Още теми: " in html and "<b>Bank of England</b>" in html and "Bank of England holds rates" in html
fr.pop("top_themes_more")
assert "Още теми: " not in render.render_dashboard(fr, publish=False)       # стар бриф — без реда
print("  ✓ „Още теми: … Bank of England („Bank of England holds rates …“ · 2 изд. · 6 загл. · първа страница)“; стар бриф — без реда")
print("ВСИЧКО МИНА")

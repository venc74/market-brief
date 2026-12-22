"""
22.12.2026 (пакет 22.12, Г1–Г3): темите.
Г1 — институция, народност или човек САМИ не са тема (Congress, Senate, Americans, Israeli, Trump); компаниите и съставните имена остават.
     От 22.12 (решение след проверката върху 20 брифа) — ИЗКЛЮЧЕНО по подразбиране (config.THEME_LONE_NAME_RULE = 0); т. 1 го пуска изрично.
Г2 — две теми с едно и също заглавие — една (Israeli / Eisenkot, 21.12).
Г3 — „ново“ в 15:05 по имената на темата спрямо сутрешните (горе И в „Още теми“), не по етикета (OpenAI 21.12; Senate–Trump ↔ Trump–Senate).

РЕАЛНО: tests/fixtures/themes_pool_2026-12-21_22.json — пуловете и темите на 21–22.12 (сутрин и 15:05), извлечени от брифовете.
Т. 2 — по подразбиране (правилото изключено), без синтетично.
Без мрежа, без data/. Пускане: python test_themes_2212.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib, tempfile
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_th2212_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import top_themes as tt, main_page

FX = json.loads((ROOT / "tests" / "fixtures" / "themes_pool_2026-12-21_22.json").read_text(encoding="utf-8"))
N = config.THEME_MAX + config.THEME_MORE_MAX
keys = lambda th: [t["key"] for t in th]
single = lambda th: {t["names"][0] for t in th if len(t["names"]) == 1}

assert config.THEME_LONE_NAME_RULE == 0, "22.12.2026: правилото за самотните имена — изключено по подразбиране"
print("── 1. Г1 (правилото пуснато изрично) — РЕАЛНО ──")
config.THEME_LONE_NAME_RULE = 1
t21 = tt.themes(FX["raw21"], max_n=N)
t22 = tt.themes(FX["raw22"], max_n=N)
t22pm = tt.themes(FX["raw22"] + FX["pm22"], max_n=N)
print("  21.12 07:30:", " · ".join(keys(t21)))
print("  22.12 07:30:", " · ".join(keys(t22)))
print("  22.12 15:05:", " · ".join(keys(t22pm)))
assert not single(t21) & {"ISRAELI", "VANCE", "CONGRESS", "EISENKOT"}, "21.12: до 22.12 — „Israeli“ (6 несвързани заглавия), „Vance“, „Congress“, „Eisenkot“"
assert "TRUMP" not in single(t22) and not single(t22pm) & {"CONGRESS", "AMERICANS", "TRUMP"}
assert "Nvidia" in keys(t21) and "SpaceX–Starship" in keys(t22), "компания сама — да; двойка имена — да"
assert "Senate–Trump" in keys(t21), "две имена заедно — тема (сенатът разследва войната с Иран)"
assert {"SINGAPORE", "SERBIA", "SERBIAN"} <= tt._PLACES | set(config.THEME_PAIR_ONLY)
assert tt.titled_names(["Israeli PM Eisenkot prepares to meet with US President Trump", "Commerce Secretary Lutnick testifies", "General Mills cuts outlook"]) == {"EISENKOT", "TRUMP", "LUTNICK"}
for t in t21 + t22 + t22pm:
    assert not (len(t["names"]) == 1 and t["names"][0] in set(config.THEME_PAIR_ONLY) | tt._PLACES), t["key"]
print("  ✓ без Israeli / Vance / Congress / Americans / Trump сами; Nvidia, SpaceX–Starship, Senate–Trump остават; „General Mills“ — не е човек")

config.THEME_LONE_NAME_RULE = 0
print("── 2. Г2 — РЕАЛНО (по подразбиране — без правилото на Г1, двете теми се сливат) ──")
t21_off = tt.themes(FX["raw21"], max_n=N)
heads = [tt._SUFFIX.sub("", t["headline"]).lower() for t in t21_off]
assert len(heads) == len(set(heads)), "едно заглавие — една тема"
isr = [t for t in t21_off if t["headline"].startswith("Israeli PM Eisenkot prepares to meet")]
assert len(isr) == 1 and {"ISRAELI", "EISENKOT"} <= set(isr[0]["names"]), [(t["key"], t["headline"][:40]) for t in t21_off]
print(f"  ✓ 21.12: „Israeli“ и „Eisenkot“ (едно и също заглавие) → една тема „{isr[0]['key']}“, {isr[0]['n_publishers']} изд., {isr[0]['n_headlines']} заглавия")
print("── 3. Г3 — РЕАЛНО: „ново“ в 15:05 ──")
assert tt.names_of({"key": "Senate–Trump"}) == tt.names_of({"key": "Trump–Senate", "names": ["TRUMP", "SENATE"]}) == {"SENATE", "TRUMP"}
assert tt.names_of({"key": "OpenAI"}) == {"OPENAI"} and tt.names_of({"key": "Ocasio-Cortez–Senate"}) == {"OCASIO-CORTEZ", "SENATE"}
rec = {t["key"]: t.get("new_theme") for t in FX["th1505_21"]}
assert rec["OpenAI"] is True and rec["Trump–Senate"] is True, rec                 # записано на 21.12 (стар код): и двете — „ново“
brief = {"top_themes": FX["top21"], "top_themes_more": FX["more21"], "preopen": {"time_berlin": "15:05", "news": {"themes": FX["th1505_21"], "themes_more": FX["more1505_21"]}}}
th = main_page.themes(brief)
new = {r["label"]: r["new"] for r in th["top"]}
print("  21.12 15:05 на главната:", new)
assert new == {"OpenAI": False, "Trump–Senate": False, "Nvidia": False}, new
assert "OpenAI" in [t["key"] for t in FX["more21"]] and "Senate–Trump" in [t["key"] for t in FX["more21"]]
assert "names" in tt.more_summary([{"key": "X", "names": ["X"]}])[0]
print("  ✓ OpenAI и Trump–Senate бяха сутринта в „Още теми“ → в 15:05 без „ново“ (до 22.12 — „ново“ и при двете)")
print("OK")

"""
04.12.2026 (пакет 30.11–04.12, Б1): макрото — един факт на ред, числата не се променят, ключовите — удебелени. Примерът на Венци (брифът от 02.12, сесията 01.12):
  Вчера (01.12) / SPY +0.84% · 5.1% под 52-седм. връх / QQQ +1.80% · 11.8% под 52-седм. връх / Сектори: 6 нагоре / 5 надолу · най-силен за деня XLK +2.3% /
  Водят (RS 4 седм.): XLC +12.6 (днес +1.5%) · XLY +4.6 (днес +0.9%) / Изостават: XLK −3.3 (днес +2.3%) · XLE −4.5 (днес +1.4%) / VIX 19.26 (−12.3%) · 10Y 5.05% (+15 б.п. за 5 сесии)

РЕАЛНО: tests/fixtures/macro_lines_2026-12.json — входовете и излезлият текст на брифовете от 02.12, 04.12 и 30.11; tests/fixtures/brief_2026-10-19.json — рамката на страницата.
СИНТЕТИЧНО (означено на реда): липсващите числа, секторът без промяна, рамката на страницата и имейла.
17.12.2026 (пакет 17.12, Б4): „Водят“ — по RS за 4 седм.; „Изостават“ — само с думата „изостава“ (02.12: XLE „отслабва“ отпада), иначе „Най-слаби“.
Пускане: python test_macro_lines.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib, tempfile, io, contextlib, re, html as _h
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_macro_lines_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import macro_template, render

FX = json.loads((ROOT / "tests" / "fixtures" / "macro_lines_2026-12.json").read_text(encoding="utf-8"))["days"]
B19 = json.loads((ROOT / "tests" / "fixtures" / "brief_2026-10-19.json").read_text(encoding="utf-8"))
txt = lambda ln: "".join(t for t, _ in ln)
bold = lambda ln: [t for t, b in ln if b]

print("── 1. редовете на реалните брифове; изреченията — непроменени ──")
res = {}
for d, x in FX.items():
    m = macro_template.macro_brief(x["market_day"], x["sector_board"], x["macro"], today=d)
    assert m["macro_brief"] == x["macro_brief"], d                                                         # изреченията (за проверките и старите брифове) — същите
    res[d] = m
L = res["2026-12-02"]["lines"]
assert [txt(l) for l in L] == ["Вчера (01.12)", "SPY +0.84% · 5.1% под 52-седм. връх", "QQQ +1.80% · 11.8% под 52-седм. връх",
                               "Сектори: 6 нагоре / 5 надолу · най-силен за деня XLK +2.3%", "Водят (RS 4 седм.): XLC +12.6 (днес +1.5%) · XLY +4.6 (днес +0.9%)",
                               "Изостават (RS 4 седм.): XLK −3.3 (днес +2.3%)", "VIX 19.26 (−12.3%) · 10Y 5.05% (+15.0 б.п. за 5 сесии)"], [txt(l) for l in L]
assert [bold(l) for l in L] == [["Вчера"], ["+0.84%"], ["+1.80%"], ["6", "5"], [], [], ["19.26", "5.05%"]]
# всяко число от редовете е в изреченията на брифа (минусът — типографски)
nums = lambda s: set(re.findall(r"\d+(?:\.\d+)?", s))
assert nums(" ".join(txt(l) for l in L[1:])) <= nums(FX["2026-12-02"]["macro_brief"])
L30 = res["2026-11-30"]["lines"]
assert txt(L30[0]) == "Последната сесия (27.11, петък) · съкратена сесия до 13:00 Ню Йорк" and txt(L30[3]) == "Сектори: 11 нагоре / 0 надолу · най-силен за деня XLK +2.8%"
assert txt(res["2026-12-04"]["lines"][5]) == "Изостават (RS 4 седм.): XLK −1.8 (днес +1.8%)"           # 17.12.2026 (Б4): само с думата „изостава“ (XLF — „в крак с пазара“)
assert txt(res["2026-12-04"]["lines"][4]) == "Водят (RS 4 седм.): XLC +7.4 (днес −1.8%) · XLU +6.2 (днес +0.3%)"   # 17.12.2026 (Б4): по RS за 4 седм., не по реда на картата
assert txt(res["2026-11-30"]["lines"][4]) == "Водят (RS 4 седм.): XLC +12.2 (днес +2.0%) · XLP +11.0 (днес +0.4%)"
print("  ✓ 02.12 — ред по ред като примера (числата — същите; „+15.0 б.п.“ — както в брифа); 30.11 — „Последната сесия (27.11, петък) · съкратена сесия“; изреченията — непроменени")
for l in L:
    print("    " + "".join(f"**{t}**" if b else t for t, b in l))

x = copy.deepcopy(FX["2026-12-02"])                                                                          # СИНТЕТИЧНО: без сектор с думата „изостава“
for r in x["sector_board"]["sectors"]:
    r["word"] = "в крак с пазара" if r.get("word") == "изостава" else r.get("word")
assert txt(macro_template.lines(x["market_day"], x["sector_board"], x["macro"], today="2026-12-02")[5]) == "Най-слаби (RS 4 седм.): XLE −4.5 (днес +1.4%) · XLK −3.3 (днес +2.3%)"
print("── 2. липсващи числа — редът ги пропуска (СИНТЕТИЧНО) ──")
x = copy.deepcopy(FX["2026-12-02"])
x["market_day"]["indexes"]["QQQ"]["chg_1d_pct"] = None
x["macro"]["global_signals"]["VIX"] = {}
x["sector_board"]["sectors"][0]["chg_1d_pct"] = 0.0                                                         # СИНТЕТИЧНО: сектор без промяна
m = macro_template.lines(x["market_day"], x["sector_board"], x["macro"], today="2026-12-02")
t = [txt(l) for l in m]
assert not any(s.startswith("QQQ") for s in t) and t[-1] == "10Y 5.05% (+15.0 б.п. за 5 сесии)" and "/ 1 без промяна" in t[2], t
assert macro_template.lines(None, None, None) == []
print("  ✓ без QQQ и без VIX — редовете ги няма; „1 без промяна“")

print("── 3. страницата и имейлът ──")
b = copy.deepcopy(B19)
b["ai_macro"] = res["2026-12-02"]
with contextlib.redirect_stdout(io.StringIO()):
    page = render.render_dashboard(b, publish=False)
    mail = render.render_email(copy.deepcopy(b))
sec = page[page.index("<h2>Макро бриф</h2>"):]
sec = sec[:sec.index("</section>")]
assert '<div style="margin:0 0 3px">SPY <b>+0.84%</b> · 5.1% под 52-седм. връх</div>' in sec and "<b>6</b> нагоре / <b>5</b> надолу" in sec
assert "<div>VIX <b>19.26</b> (−12.3%) · 10Y <b>5.05%</b> (+15.0 б.п. за 5 сесии)</div>" in mail
b2 = copy.deepcopy(B19)                                                                                        # стар бриф без редове — абзаците
with contextlib.redirect_stdout(io.StringIO()):
    page2 = render.render_dashboard(b2, publish=False)
assert "macro-lines" not in page2
print("  ✓ страницата и имейлът — по ред, удебелените части; стар бриф без редове — както досега")
print("\n✅ test_macro_lines: всичко мина")

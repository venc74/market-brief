"""
04.12.2026 (пакет 30.11–04.12, Б3): кавичките в заглавията чупеха JSON-а на модела и падаше цялата партида; транслитерацията на име се отхвърляше като грешка.
30.11 — наблюдаваните (10 заглавия): „SpaceX Has $1.25 Billion a Month Riding on the “Claude Sabotage” Claims …“; моделът затвори българската „ с ASCII ", bg[8] свърши на
«… твърденията за „саботаж от Claude» (ai_truncations), json_repair изряза остатъка → и 10-те „преводът не се получи“. 01.12 — 11 заглавия, „‘the Key to this Market’“, същото.
30.11 — „… Houthis claim attacks on Riyadh airport …“ → „… хутите … летището в Риад …“ — отхвърлен („липсва: HOUTHIS, RIYADH“).

РЕАЛНО: tests/fixtures/translate_quotes_2026-12.json — заглавията на наблюдаваните от 30.11, 01.12 и 03.12 (и приетият превод на ACN от 03.12 — с ASCII кавичка в него), записите в
         ai_truncations, новината за хутите (оригинал и отхвърленият превод) и всичките 186 двойки „оригинал → превод“ от историята (20.11–04.12).
СИНТЕТИЧНО (означено на реда): отговорите на модела (не са записани в брифовете) — построени около записания край на bg[8] от 30.11; функциите на модела в теста; „рядко“.
Пускане: python test_translate_quotes.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib, tempfile, io, contextlib, re
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_tr_quotes_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import translate, watch_monitor, ai_brief

FX = json.loads((ROOT / "tests" / "fixtures" / "translate_quotes_2026-12.json").read_text(encoding="utf-8"))
W30, W01, W03 = FX["watch_2026-11-30"], FX["watch_2026-12-01"], FX["watch_2026-12-03"]
TAIL = FX["truncations_2026-11-30"][0]["tail"]                                 # РЕАЛНО: « по 1,25 млрд. на месец на твърденията за „саботаж от Claude»
assert TAIL.endswith("„саботаж от Claude") and FX["truncations_2026-11-30"][0]["fields"] == ["bg[8]"]
assert all(x["translation_note"] == "преводът не се получи" for x in W30) and all(x["translation_note"] == "преводът не се получи" for x in W01)

# СИНТЕТИЧНО: отговорът на модела за 30.11 — преводите са написани за теста; bg[8] свършва като записания край и затваря „ с ASCII " (както на 30.11)
BG30 = ["C3.ai срещу UiPath: коя технологична акция е по-добра покупка за 2027 г.?",
        "Уважаеми фенове на акциите на DocuSign, отбележете 3 декември в календарите си",
        "Accenture срещу Intuit: коя технологична акция е по-добра покупка за 2027 г.?",
        "ETF-ите са нетни продавачи на Accenture (ACN) в сряда",
        "Доклад за пазара на филтриране на съдържание 2026: глобална прогноза до 2030 | Възползвайте се от AI и Zero Trust, докато Cisco, Palo Alto Networks, Fortinet и Zscaler движат CAGR от 12,2%",
        "Защо Honeywell Aerospace (HONA) е с 1,4% надолу от последния отчет?",
        "Honeywell Aerospace и още 2 водещи космически акции",
        "Акциите на NVDA и ANT: дребните инвеститори пренасочват капитал от $4,4 млрд към тези 2 технологични гиганта през ноември",
        "SpaceX залага" + TAIL + '", които Musk разпространява',
        "3 AI акции с ръст на приходите над 14%"]
RAW30 = '{"bg": [' + ", ".join('"' + x.replace('"', "\x00") + '"' for x in BG30).replace("\x00", '"') + "]}"   # ASCII " в bg[8] — неекранирана
assert '„саботаж от Claude", които' in RAW30


def is_batch(user: str) -> bool:
    return user.count('"i":') > 1


print("── 1. 30.11: досега — цялата партида пада; сега — кавичката се поправя ──")
try:
    json.loads(RAW30)
    raise SystemExit("RAW30 трябва да е невалиден JSON")
except json.JSONDecodeError:
    pass
with contextlib.redirect_stdout(io.StringIO()):
    old = ai_brief._parse_json(RAW30)                                          # пътят до 04.12 (без повторното извикване — то иска истинския _call_claude)
assert not (isinstance(old, dict) and isinstance(old.get("bg"), list) and len(old["bg"]) == len(W30) and all("…" not in x for x in old["bg"])), old
bg, fixed = translate.parse_bg(RAW30, len(W30))
assert fixed and bg[8].endswith("„саботаж от Claude“, които Musk разпространява") and bg[:8] == BG30[:8] and bg[9] == BG30[9]
calls = []
rows = [{"ticker": x["ticker"], "name": x["name"], "news": [{"title": x["title"]}]} for x in W30]
with contextlib.redirect_stdout(io.StringIO()):
    rep = watch_monitor.translate_news(rows, call=lambda s, u: (calls.append(u), RAW30)[1])
got = [n for r in rows for n in r["news"]]
assert len(calls) == 1 and rep["ok"] == 10 and rep["calls"] == {"batches": 1, "quotes_fixed": 1, "batch_failed": 0, "single": 0, "single_ok": 0}, rep
assert all(n.get("headline_bg") and "translation_note" not in n for n in got)
print(f"  ✓ до 04.12: 0 от 10 (json_repair реже bg[8]); сега: 10 от 10 с едно извикване; bg[8] — «…„саботаж от Claude“, които Musk разпространява»")

print("── 2. 01.12 (11 заглавия, ‘the Key to this Market’) и 03.12 (РЕАЛНИЯТ приет превод с ASCII кавичка) ──")
k = next(i for i, x in enumerate(W01) if "Key to this Market" in x["title"])
BG01 = [f"превод {i}" for i in range(len(W01))]                                # СИНТЕТИЧНО
BG01[k] = 'Jim Cramer казва, че Anthropic, а не Nvidia, е „ключът към този пазар": акциите на ANT скачат с близо 16% след трудно начало на IPO'
RAW01 = "```json\n" + json.dumps({"bg": BG01}, ensure_ascii=False).replace('\\"', '"') + "\n```"
bg, fixed = translate.parse_bg(RAW01, len(W01))
assert fixed and bg[k].endswith("„ключът към този пазар“: акциите на ANT скачат с близо 16% след трудно начало на IPO") and bg[0] == "превод 0"
acn = next(x for x in W03 if "AI Victim" in x["title"])
assert acn["headline_bg"].endswith('„жертва на ИИ"')                           # РЕАЛНО: 03.12 преводът мина през json_repair с ASCII кавичка вътре
raw03 = '{"bg": ["' + acn["headline_bg"] + '", "друго"]}'                       # СИНТЕТИЧНО: обвивката на отговора
bg, fixed = translate.parse_bg(raw03, 2)
assert fixed and bg == [acn["headline_bg"][:-1] + "“", "друго"]
ok = json.dumps({"bg": ['„цитат“ и "екраниран"']}, ensure_ascii=False)                # екранираната \" остава
assert '\\"екраниран\\"' in ok
assert translate.parse_bg(ok, 1) == (['„цитат“ и "екраниран"'], False)          # валиден JSON — непроменен
assert translate.parse_bg("нямам отговор", 1) == (None, False) and translate.parse_bg('{"bg": ["а"]}', 2)[0] is None
print("  ✓ 01.12 — „ключът към този пазар“; 03.12 — „жертва на ИИ“ (до 04.12: ИИ\" с ASCII); валидният JSON — непроменен; друг брой — None")

print("── 3. партида без JSON → всяко заглавие отделно (СИНТЕТИЧНИ отговори) ──")
def model(fail_titles=()):
    log = []
    def call(system, user):
        log.append(user)
        if is_batch(user):
            return "Ето преводите: ... (без JSON)"
        t = json.loads(user.split("ЗАГЛАВИЯ:\n", 1)[1])[0]["t"]
        if any(f in t for f in fail_titles):
            return "грешка"
        return json.dumps({"bg": [BG30[[x["title"] for x in W30].index(t)]]}, ensure_ascii=False)
    return call, log
call, log = model()
rows = [{"ticker": x["ticker"], "name": x["name"], "news": [{"title": x["title"]}]} for x in W30]
with contextlib.redirect_stdout(io.StringIO()):
    rep = watch_monitor.translate_news(rows, call=call)
assert len(log) == 11 and rep["ok"] == 10 and rep["calls"] == {"batches": 1, "quotes_fixed": 0, "batch_failed": 1, "single": 10, "single_ok": 10}, rep
call, log = model(fail_titles=("Claude Sabotage",))
rows = [{"ticker": x["ticker"], "name": x["name"], "news": [{"title": x["title"]}]} for x in W30]
with contextlib.redirect_stdout(io.StringIO()):
    rep = watch_monitor.translate_news(rows, call=call)
notes = [n.get("translation_note") for r in rows for n in r["news"]]
assert rep["ok"] == 9 and notes.count("преводът не се получи") == 1 and notes[8] == "преводът не се получи"
print("  ✓ партидата пада → 10 извиквания по едно, 10 от 10; едно заглавие пада → само то е „преводът не се получи“ (до 04.12 — и 10-те)")
assert "(5) кавичките в превода — само българските „ и “" in translate.RULES

print("── 4. транслитерацията: хутите, Риад ──")
H = FX["houthis_2026-11-30"]
assert H["translation_note"] == "преводът е пропуснат — несъответствие (липсва: HOUTHIS, RIYADH)"
assert translate.problems(H["headline"], H["translation_rejected"]) == []
assert translate.translit_found("Houthis", "хутите") and translate.translit_found("Riyadh", "Риад") and translate.translit_found("Riyadh", "Рияд")
assert not translate.translit_found("Riyadh", "рядко") and not translate.translit_found("Fed", "Фед")             # СИНТЕТИЧНО; под 4 букви — не
assert translate.problems("Houthis attack Riyadh", "Нападение срещу града") == ["HOUTHIS", "RIYADH"]                 # СИНТЕТИЧНО: без имената — липсват
orig_tf = translate.translit_found
changed = []
for p in FX["pairs"]:
    must = sorted(watch_monitor.company_keys(p["name"])) if p["name"] else None
    new = translate.problems(p["orig"], p["bg"], None, must)
    translate.translit_found = lambda n, b: False
    try:
        old = translate.problems(p["orig"], p["bg"], None, must)
    finally:
        translate.translit_found = orig_tf
    if new != old:
        changed.append((p["date"], p["orig"][:40], old, new))
assert changed == [("2026-11-30", "Saudi Arabia intercepts missiles as Hout", ["HOUTHIS", "RIYADH"], [])], changed
print(f"  ✓ 30.11 «{H['translation_rejected'][:80]}…» — приет; от 186-те двойки в историята се променя само тя")
print("\n✅ test_translate_quotes: всичко мина")

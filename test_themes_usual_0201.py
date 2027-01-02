"""
02.01.2027 (news-0201 д, бележката на Венци към т. 33 / 44): топ 3 на Топ темите.
(1) Тема по дума / „предмет + мярка“ — в топ 3 само „над обичайното“: делът ѝ от всички заглавия в пула ≥ THEME_USUAL_MULT × медианата на дела на същия ключ в
    последните THEME_USUAL_HISTORY пускания от същия вид (сутрин със сутрин, 15:05 с 15:05; понеделник / след празник — прозорецът е 72–104 ч, затова делът, не броят —
    THEME_USUAL_NORM) и сегашният праг (върху суровия брой); над обичайното стои като заглавие от първа страница; под 10 пускания — само прагът, най-много 1 такава в топ 3,
    бележка в одита.
(2) Криптографията — отделна тема „Криптография / квантови“; груповото движение на „Киберсигурност“ пази общия списък.
(3) Тема само по име на човек без друга съществена дума у ≥ 3 издателя — „Още теми“ (не се маха).
РЕАЛНО: tests/fixtures/themes_usual_news0201_2026-12-04_31.json.gz — заглавията, които броят темите по дума, в брифовете и карето 04–31.12.2026 (извадка по вида) и целият
        сутрешен пул на 22.12; tests/fixtures/themes_news0201_2026-12-28_31.json.gz — пуловете 28–31.12; tests/fixtures/brief_2026-12-23.json.gz — рамката на страницата.
        Заглавието от 03.12 в т. 0 — дословно от брифа (news_diag.pool).
СИНТЕТИЧНО — означено на реда: обвивката на файловете в историята (само полетата, които се четат; заглавията в тях — реални), пълнежът до истинския брой различни
        заглавия в пула (raw_u / box_u от fixture-а — реални числа; пълнежните заглавия не съвпадат с никоя група), сутрешен бриф без пула, кратка история, запис без „total“.
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import copy, contextlib, gzip, io, json, pathlib, sys, tempfile
ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory()
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
(config.DATA_DIR / "preopen").mkdir(parents=True); config.DOCS_DIR.mkdir()
from src import group_moves as gm, render, top_themes as tt

FXD = ROOT / "tests" / "fixtures"
U = json.loads(gzip.decompress((FXD / "themes_usual_news0201_2026-12-04_31.json.gz").read_bytes()))
P = json.loads(gzip.decompress((FXD / "themes_news0201_2026-12-28_31.json.gz").read_bytes()))["slots"]
FRAME = json.loads(gzip.decompress((FXD / "brief_2026-12-23.json.gz").read_bytes()))
ALL = tt.ALL_THEMES


def pool(d, box=True):
    return P[d]["morning"] + ((P[d].get("new") or []) if box else [])


def order(items, day, kind):
    th = tt.themes(items, max_n=ALL)
    return tt.top_order(th, items, tt.usual_history(kind, day), kind=kind)


keys = lambda ts: [t["key"] for t in ts]

print("── 0. криптографията — отделна тема; груповото движение пази общия списък (РЕАЛНО 03.12) ──")
assert config.THEME_WORD_GROUPS["crypto"]["label"] == "Криптография / квантови"
assert not {"encryption", "post-quantum", "cryptography"} & set(config.THEME_WORD_GROUPS["cyber"]["words"])
assert {"encryption", "post-quantum", "cryptography"} <= set(config.GROUP_THEMES["Киберсигурност"]["words"])
pq = "Anthropic, others support US post-quantum encryption guidance - Reuters"                      # РЕАЛНО: брифът от 03.12, news_diag.pool
h = gm.headlines({"names": []}, [["Reuters Business", "2026-12-03T05:00Z", pq]], words=config.GROUP_THEMES["Киберсигурност"]["words"])
assert [x["title"] for x in h] == [pq], h
wc = tt.word_counts([["Reuters Business", "2026-12-03T05:00Z", pq]])
assert wc == {"#CRYPTO": 1}, wc
print("  ✓ „post-quantum encryption“ — в „Криптография / квантови“ (не в „Кибератаки“) и в заглавията на груповото движение „Киберсигурност“")

print("── 1. word_counts — заглавията в пула по група (РЕАЛНО 31.12) ──")
c31 = tt.word_counts(pool("2026-12-31"))
assert (c31.get("#CYBER"), c31.get("#CRYPTO"), c31.get("#МЕД: МИТА")) == (18, 2, 9), c31
assert tt.word_counts(pool("2026-12-31", box=False)).get("#CYBER") == 14
print(f"  ✓ 31.12 в 15:05: Кибератаки {c31['#CYBER']}, Криптография {c31['#CRYPTO']}, Мед: мита {c31['#МЕД: МИТА']}; сутринта — Кибератаки 14")

print("── 2. usual_history — последните 10 от същия вид; бриф без целия пул и каре без теми не се броят ──")
def padded(hits, total, d, tag, base=()):
    """СИНТЕТИЧЕН пълнеж: реалните заглавия + пълнежни до истинския брой различни заглавия в пула (total — РЕАЛНОТО число от fixture-а)."""
    have = tt.pool_total(list(base) + list(hits))
    return list(hits) + [["СИНТЕТИЧНО", d + "T05:00Z", f"Qzx filler {tag} {i:04d}"] for i in range(total - have)]


RAWP = {}
for d, r in U["days"].items():                                                 # СИНТЕТИЧНА обвивка — само полетата, които се четат; заглавията — РЕАЛНИ
    RAWP[d] = padded(r["raw_hits"], r["raw_u"], d, "m") if r["raw_n"] else []
    nd = {"raw": RAWP[d]} if r["raw_n"] else {"pool": [["CNBC", d + "T05:00Z", "Cyber stocks jump on hacking fears"]]}   # СИНТЕТИЧНО: без raw (04.12, 07.12)
    (config.DATA_DIR / f"{d}.json").write_text(json.dumps({"news_diag": nd}), encoding="utf-8")
    if "box_hits" in r:
        box = padded(r["box_hits"], r["box_u"], d, "p", base=RAWP[d]) if r["raw_n"] else r["box_hits"]
        (config.DATA_DIR / "preopen" / f"{d}.json").write_text(json.dumps({"news": {"themes": [{"key": "—"}] if r["box_ok"] else [], "items": box}}), encoding="utf-8")
hm = tt.usual_history("morning", "2026-12-22")
assert [x["day"][8:] for x in hm] == ["21", "18", "17", "16", "15", "14", "11", "10", "09", "08"], [x["day"] for x in hm]     # 07.12 и 04.12 — без целия пул
import statistics
med = lambda hs, k: statistics.median([x["counts"].get(k, 0) for x in hs])
assert med(hm, "#CYBER") == 5.5
hp30, hp31 = tt.usual_history("preopen", "2026-12-30"), tt.usual_history("preopen", "2026-12-31")
assert len(hp30) == len(hp31) == 10 and (med(hp30, "#CYBER"), med(hp31, "#CYBER"), med(hp31, "#МЕД: МИТА")) == (6.5, 7, 0)
assert len(tt.usual_history("preopen", "2026-12-15")) == 5                         # 08–14.12
assert [x["total"] for x in hm[:6]] == [372, 189, 186, 134, 179, 372], [x["total"] for x in hm]   # знаменателят — различните заглавия (РЕАЛНИ числа); понеделник ×2
assert [x["total"] for x in hp30[:3]] == [269, 456, 258], [x["total"] for x in hp30]               # 29.12, 28.12 (след Коледа) — 456, 24.12
print(f"  ✓ сутрин преди 22.12: 10 брифа (08–21.12, без 04 и 07.12), Кибератаки — обичайно 5.5; 15:05 преди 30.12 — 6.5, преди 31.12 — 7, Мед: мита — 0")
print(f"  ✓ знаменателят: 21.12 (понеделник) — 372 различни заглавия, 18.12 — 189; 15:05 на 28.12 — 456")

print("── 3. топ 3 с история (РЕАЛНО) ──")
top, rest, notes = order(pool("2026-12-30"), "2026-12-30", "preopen")
assert keys(top) == ["Cuba–Trump", "Кибератаки", "Russia–Ukraine"], keys(top)
cy = top[1]["usual"]
assert (cy["n"], cy["total"], cy["median_n"], cy["over"], cy["norm"]) == (13, 268, 6.5, True, "share"), cy     # като брой — точно 2.0×; като дял — 2.2×
assert round(100 * cy["median"], 1) == 2.2 and cy["share"] >= 2.2 * cy["median"], cy
assert any(n.startswith("Кибератаки: 13 заглавия (4.9% от 268), обичайно 2.2% (медианата на дела в последните 10 карета в 15:05; като брой — 6.5) — над 2×")
           for n in notes), notes
top, rest, notes = order(pool("2026-12-31"), "2026-12-31", "preopen")
assert keys(top) == ["Cuba–Trump", "Кибератаки", "Мед: мита"], keys(top)
assert not top[2]["front"] and top[2]["usual"]["over"], "медта — без първа страница, но над обичайното"
assert "Musk" in keys(rest) and "Iran–Trump" in keys(rest) and "China–US" in keys(rest)
assert any(n.startswith("Musk: тема само по име на човек") and "„Още теми“" in n for n in notes), notes
top, rest, notes = order(pool("2026-12-31", box=False), "2026-12-31", "morning")
assert keys(top) == ["Cuba–Trump", "Кибератаки", "China–US"] and "Musk" in keys(rest), keys(top)
top, rest, notes = order(U["pool_2212"], "2026-12-22", "morning")
assert keys(top) == ["China–US", "Nvidia", "SpaceX–Starship"], keys(top)
assert {"Trump", "Кибератаки"} <= set(keys(rest)), keys(rest)
assert any(n.startswith("Кибератаки: 6 заглавия (3.4% от 177), обичайно 3.5%") and "под 2×" in n for n in notes), notes
top, rest, notes = order(pool("2026-12-29", box=False), "2026-12-29", "morning")
assert keys(top) == ["Cuba–Trump"] and keys(rest)[:1] == ["Putin"], (keys(top), keys(rest))
print("  ✓ 30.12 15:05 — Кибератаки в топ 3 (4.9% при обичайно 2.2%); 31.12 15:05 — Кибератаки и Мед: мита (3.4% при 0, без първа страница); Musk — в „Още теми“")
print("  ✓ 22.12 — Nvidia остава (Кибератаки 3.4% при обичайно 3.5% — „Още теми“; Trump — само име, в „Още теми“); 29.12 — топ само Cuba–Trump, Putin — в „Още теми“")

print("── 4. малко история → само прагът, най-много 1 тема по дума (РЕАЛЕН пул, СИНТЕТИЧНО кратка история) ──")
th = tt.themes(pool("2026-12-31"), max_n=ALL)
top, rest, notes = tt.top_order(th, pool("2026-12-31"), hp31[:3], kind="preopen")
assert sum(1 for t in top if t.get("kind")) == 1 and "Мед: мита" in keys(rest), keys(top)
assert notes[0].startswith("Темите по дума: историята е 3 карета в 15:05 (под 10) — само прагът, в топ 3 най-много 1"), notes[0]
syn = [{"key": k, "kind": kd, "names": [nm], "front": True, "n_publishers": 4, "n_headlines": 9, "items": []}     # СИНТЕТИЧНО: четири теми от първа страница
       for k, kd, nm in (("Кибератаки", "words", "#CYBER"), ("Мед: мита", "compound", "#МЕД: МИТА"), ("Fed", None, "FED"), ("Nvidia", None, "NVIDIA"))]
top, rest, notes2 = tt.top_order(syn, [], [], kind="morning")
assert keys(top) == ["Кибератаки", "Fed", "Nvidia"] and keys(rest) == ["Мед: мита"], keys(top)
assert "Мед: мита: втора тема по дума при малко история → „Още теми“" in notes2 and notes2[0].startswith("Темите по дума: историята е 0 сутрешни брифа"), notes2
print("  ✓", notes[0][:110], "…")
print("  ✓ втората тема по дума при малко история — в „Още теми“ (СИНТЕТИЧНО)")

print("── 5. всичко на 0 → както в д) ──")
old = (config.THEME_USUAL_ON, config.THEME_PERSON_TOP_RULE)
config.THEME_USUAL_ON = config.THEME_PERSON_TOP_RULE = 0
try:
    top, rest, notes = tt.top_order(th, pool("2026-12-31"), hp31, kind="preopen")
    assert keys(top) == keys(th[:3]) and keys(rest) == keys(th[3:]) and notes == []
finally:
    config.THEME_USUAL_ON, config.THEME_PERSON_TOP_RULE = old
print("  ✓ топ 3 = първите три на themes(), без бележки")

print("── 6. одитът — бележката; главната — без нея (РЕАЛНО 31.12 15:05 в рамката от 23.12) ──")
top, rest, notes = order(pool("2026-12-31"), "2026-12-31", "preopen")
br = copy.deepcopy(FRAME)
br["top_themes"] = [{**t, "items": t["items"][:8]} for t in top]
br["top_themes_more"] = tt.more_summary(rest[:config.THEME_MORE_MAX])
br["top_themes_notes"] = notes
br.pop("preopen", None)
with contextlib.redirect_stdout(io.StringIO()):
    audit = render.render_dashboard(br, publish=False)
main = (config.DOCS_DIR / "index.html").read_text(encoding="utf-8")
assert "Топ 3 — „над обичайното“ и темите само по име на човек:" in audit and "Кибератаки: 18 заглавия (6.8% от 265), обичайно 2.3%" in audit
assert "над обичайното" not in main and "обичайно 7" not in main
print("  ✓ одитът: „Топ 3 — „над обичайното“ …: Кибератаки: 18 заглавия (6.8% от 265), обичайно 2.3% …“; главната — без бележката")

print("── 7. понеделник: делът, не броят (РЕАЛНИ заглавия и числа на 14.12 + СИНТЕТИЧЕН пълнеж; историята — 4 сутрини, прагът на историята — временно 4) ──")
p14 = RAWP["2026-12-14"]
th14 = tt.themes(p14, max_n=ALL)
h14 = tt.usual_history("morning", "2026-12-14")
assert [x["day"][8:] for x in h14] == ["11", "10", "09", "08"] and tt.pool_total(p14) == 372
old = (config.THEME_USUAL_HISTORY, config.THEME_USUAL_NORM)
try:
    config.THEME_USUAL_HISTORY = 4
    top, rest, notes = tt.top_order(th14, p14, h14, kind="morning")
    cy = next(t for t in top + rest if t["key"] == "Кибератаки")["usual"]
    assert (cy["n"], cy["total"], cy["over"]) == (15, 372, False) and round(100 * cy["share"], 1) == 4.0 and round(100 * cy["median"], 1) == 3.8, cy
    assert "Кибератаки" not in keys(top)
    config.THEME_USUAL_NORM = ""                                               # суровият брой — както в бележката: 15 при 6.5 → „над“ само защото прозорецът е 72 ч
    top2, rest2, notes2 = tt.top_order(tt.themes(p14, max_n=ALL), p14, h14, kind="morning")
    cy2 = next(t for t in top2 + rest2 if t["key"] == "Кибератаки")["usual"]
    assert (cy2["n"], cy2["median"], cy2["over"], cy2["norm"]) == (15, 6.5, True, "count") and "Кибератаки" in keys(top2), cy2
    assert any(n.startswith("Кибератаки: 15 заглавия, обичайно 6.5 (медианата на последните 4 сутрешни брифа) — над 2×") for n in notes2), notes2
finally:
    config.THEME_USUAL_HISTORY, config.THEME_USUAL_NORM = old
print("  ✓ 14.12 (понеделник, 72 ч): Кибератаки 15 заглавия = 4.0% от 372, обичайно 3.8% → „Още теми“; като брой 15 при 6.5 щяха да са „над“")

print("── 8. запис в историята без „total“ → суровият брой за всички (СИНТЕТИЧНО: старият вид запис) ──")
old_rec = [{k: v for k, v in x.items() if k != "total"} for x in hp30]
th30 = tt.themes(pool("2026-12-30"), max_n=ALL)
top, rest, notes = tt.top_order(th30, pool("2026-12-30"), old_rec[:1] + hp30[1:], kind="preopen")
cy = next(t for t in top if t["key"] == "Кибератаки")["usual"]
assert (cy["norm"], cy["n"], cy["median"]) == ("count", 13, 6.5), cy
print("  ✓ без знаменател в едно от пусканията — сравнява се броят (13 при 6.5), както в бележката")
print("OK")

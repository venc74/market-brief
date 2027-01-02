"""
04.12.2026 (пакет 30.11–04.12, А1а): груповото движение на деня от цените (src/group_moves.py). На 03.12 киберсигурността поведе пазара след изявлението на NSA / компаниите
за post-quantum криптиране, а брифът (07:40 и 15:05) нямаше нито дума.

РЕАЛНО: tests/fixtures/group_moves_2026-12-03.json — премаркетът в 09:05 Ню Йорк и денят за 23 сесии (03.11–04.12) от 5-мин. и дневните бари на Yahoo (изтеглени на 04.12),
подиндустриите от data/universe.json (04.12), пуловете със заглавия от брифовете на 03.12 и 04.12 (brief["news_diag"]["pool"]); tests/fixtures/brief_2026-10-19.json — рамката.
СИНТЕТИЧНО (означено): поставянето на блоковете в рамката от 19.10, празните входове.
Пускане: python run_tests.py test_group_moves
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, re, io, contextlib, pathlib, tempfile, collections, html as _h
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_grpmv_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import group_moves as gm, render, preopen

FX = json.loads((ROOT / "tests" / "fixtures" / "group_moves_2026-12-03.json").read_text(encoding="utf-8"))


def day(kind: str, d: str):
    mv = dict(FX[kind][d])
    return mv, mv.pop("SPY", None)


print("── 1. РЕАЛНО 03.12, премаркетът в 09:05: само киберсигурността, заглавията от пула на 03.12 ──")
mv, spy = day("pm", "2026-12-03")
b = gm.build(mv, "pm", spy=spy, industry=FX["industry"], universe=FX["universe"], pool=FX["pool_0312"], names=FX["names"], day="2026-12-03")
assert [(r["group"], r["n"], r["of"]) for r in b["rows"]] == [("Киберсигурност", 8, 15)], b["rows"]
t = b["rows"][0]["text"]
assert t.startswith("Движение на деня: Киберсигурност — 8 от 15 имена, +7.0% до +9.2% в премаркета (PANW +9.2%, NET +8.8%, CRWD +8.4%, ZS +8.3%"), t
hs = [h["title"] for h in b["rows"][0]["headlines"]]
assert "Anthropic, others support US post-quantum encryption guidance - Reuters" in hs and "Telehealth platform LifeStance Health discloses data breach - Reuters" in hs, hs
# 02.01.2027 (news-0201 т. 33): „data breach“ — от изричните форми на темата; до 02.01 четвъртото беше „NSA urges faster encryption upgrades …“ (по-старо — вън от четирите)
assert b["rule"] == "≥ 5 имена на ≥ 5% в една посока — и абсолютно, и спрямо SPY; SPY -0.69%"
print(f"  ✓ «{t}»")
for h in b["rows"][0]["headlines"]:
    print(f"      „{h['title']}“ — {h['source']}, {h['published']}")

print("── 2. РЕАЛНО 03.12, денят (сутрешният бриф на 04.12): 10 имена; първо заглавието с имената, без крипто ──")
mv, spy = day("day", "2026-12-03")
b = gm.build(mv, "day", spy=spy, industry=FX["industry"], universe=FX["universe"], pool=FX["pool_0412"], names=FX["names"], day="2026-12-03")
assert [(r["group"], r["n"]) for r in b["rows"]] == [("Киберсигурност", 10)] and "на 03.12" in b["rows"][0]["text"], b["rows"]
hs = b["rows"][0]["headlines"]
assert hs[0]["title"].startswith("Cyber stocks soar on new AI fears") and hs[0]["tickers"] == ["PANW", "CRWD"], hs[0]
assert not any(re.search(r"(?i)bitcoin|crypto", h["title"]) for h in hs) and not any("Cybercab" in h["title"] for h in hs)
print(f"  ✓ «{b['rows'][0]['text'][:120]}…»; първо: „{hs[0]['title']}“")

print("── 3. РЕАЛНО: колко често за месеца (23 сесии) — измерването, с което са избрани праговете ──")
grps = gm.groups(FX["industry"], FX["universe"])
cnt = {}
for kind, n, p, sh in (("pm", config.GROUP_MOVE_PM_MIN_NAMES, config.GROUP_MOVE_PM_MIN_PCT, config.GROUP_MOVE_PM_MIN_SHARE),
                       ("day", config.GROUP_MOVE_DAY_MIN_NAMES, config.GROUP_MOVE_DAY_MIN_PCT, config.GROUP_MOVE_DAY_MIN_SHARE)):
    per = collections.Counter()
    for d in FX["sessions"]:
        m = dict(FX[kind][d]); s = m.pop("SPY", None)
        per[d] = len(gm.detect(m, grps, min_names=n, min_pct=p, min_share=sh, spy=s, max_n=99))
    cnt[kind] = (sum(per.values()), sum(1 for v in per.values() if v), max(per.values()))
assert cnt["pm"][1] == 7 and cnt["day"][1] == 7, cnt
print(f"  ✓ премаркетът: {cnt['pm'][0]} групи в {cnt['pm'][1]} от {len(FX['sessions'])} сесии (най-много {cnt['pm'][2]} на ден); "
      f"денят: {cnt['day'][0]} в {cnt['day'][1]} (най-много {cnt['day'][2]})")

print("── 4. подиндустрия в същата тема не се повтаря; празно → без ред ──")
mv, spy = day("pm", "2026-12-03")
h4 = gm.detect(mv, grps, min_names=4, min_pct=5, spy=spy, max_n=9)
assert [x["group"] for x in h4] == ["Киберсигурност"], [x["group"] for x in h4]                   # Systems Software (PANW, CRWD, QLYS, FTNT) — вътре в темата
assert gm.build({}, "pm", spy=None, industry=FX["industry"])["rows"] == [] and render.group_moves_ctx({}) is None
print("  ✓ Systems Software (4 имена, всичките в темата) не излиза отделно; без данни — без ред")

print("── 5. страницата и имейлът: редът най-горе, преди „Нощта“ (СИНТЕТИЧНО: блоковете в рамката от 19.10) ──")
B = json.loads((ROOT / "tests" / "fixtures" / "brief_2026-10-19.json").read_text(encoding="utf-8"))
br = copy.deepcopy(B)
mv, spy = day("day", "2026-12-03")
br["group_moves"] = gm.build(mv, "day", spy=spy, industry=FX["industry"], universe=FX["universe"], pool=FX["pool_0412"], names=FX["names"], day="2026-12-03")
mv, spy = day("pm", "2026-12-03")
br["preopen"] = {"date": "2026-12-03", "time_ny": "09:05", "ok": True, "gaps": [], "levels": [], "watch": [], "notes": [],
                 "group_moves": gm.build(mv, "pm", spy=spy, industry=FX["industry"], universe=FX["universe"], pool=FX["pool_0312"], names=FX["names"], day="2026-12-03")}
br["overnight"] = {"day": "02.12", "companies": [], "market": "—", "notes": [], "source": "Yahoo"}
with contextlib.redirect_stdout(io.StringIO()):
    page = render.render_dashboard(br, publish=False)
    mail = render.render_email(br)
txt = re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", page)))
i_pm, i_day = txt.find("Движение на деня: Киберсигурност"), txt.find("Движение на предишната сесия: Киберсигурност")
assert 0 < i_pm < i_day, (i_pm, i_day)
assert "„Cyber stocks soar on new AI fears. How we view the moves in CrowdStrike and Palo Alto“ — CNBC, 03.12 20:31 UTC" in txt
assert "От кода, по цените: премаркетът в 09:05 Ню Йорк: ≥ 5 имена на ≥ 5%" in txt
mt = re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", mail)))
assert "Движение на деня: Киберсигурност — 8 от 15 имена (" in mt and "post-quantum" not in mt                # 20.12.2026: един ред, без заглавията
print("  ✓ двата реда най-горе (първо премаркетът), заглавията с източник и час; и в имейла")

print("── 6. карето в 15:05: картата и SPY в тегленето, но не стават EP гапове; сутрешният пул ──")
asked = []
with contextlib.redirect_stdout(io.StringIO()):
    res = preopen.run(brief={"news_diag": {"pool": FX["pool_0312"]}}, universe=["AAPL"], fetch5=lambda ts: (asked.extend(ts), {})[1], industry=FX["industry"],
                      fetch_add=lambda ts: (asked.extend(ts), {})[1])
assert asked[0] == "AAPL" and {"NET", "ZS", "SPY", "PANW"} <= set(asked[1:]) and res["diag"]["requested"] == 1, asked[:5]     # отделно теглене — покритието е за 1 тикър
assert res["group_moves"]["rows"] == [] and res["gaps"] == []
assert preopen.morning_pool({"news_diag": {"raw": [1], "pool": [2]}}) == [1] and preopen.morning_pool({"news_diag": {"pool": [2]}}) == [2]
print("  ✓ универсът (покритието — само той), после отделно картата и SPY; без бари — без ред, без грешка")
print("\n✅ test_group_moves: всичко мина")

"""
20.12.2026 (пакет 20.12): всяко пускане (07:30 и 15:05) записва ДВА файла от едно изчисление — docs/index.html (главната: само сигналът) и docs/audit.html (целият бриф).
(а) „сегашна ⊆ одит“: целият текст на страницата отпреди разделянето е в одитната, ред по ред и в същия ред; (б) двата файла, архивът (ДАТА.html и ДАТА-audit.html) и връзките между
тях; (в) главната пада → на нейно място е пълната страница, не стара; (г) workflow-ите качват и двата файла.

РЕАЛНО: tests/fixtures/page_before_split_2026-11-23 / 12-01 / 12-16 / 12-18.json.gz — публикуваните брифове и каретата в 15:05 и текстът на docs/index.html по редове, рендериран с кода
преди разделянето (commit 9f47fc4; бележката е във файловете). 23.11 — Cash, ден на пазарен гап и паднал подбор на новините; 01.12 — вход и нова карта; 16.12 — застоял бар и
движение на група; 18.12 — неизтеглени дни в календара. СИНТЕТИЧНО: само провалът на главната и входовете на missing().
Върху последните брифове от архива: python tools/replay_offline.py --base REF (редът „сегашна ⊆ одит“).
Пускане: python test_audit_page.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — без мрежа и без тайни и при „python test_x.py“
import sys, io, copy, gzip, json, pathlib, tempfile, contextlib, datetime as dt
import re
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT)); sys.path.insert(1, str(ROOT / "tools"))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_audit_")
config.DOCS_DIR, config.DATA_DIR = pathlib.Path(_tmp.name) / "docs", pathlib.Path(_tmp.name) / "data"
config.DOCS_DIR.mkdir(); config.DATA_DIR.mkdir()
import page_text
from src import main_page, render

DAYS = ("2026-11-23", "2026-12-01", "2026-12-16", "2026-12-18")
FX = {d: json.loads(gzip.decompress((ROOT / "tests" / "fixtures" / f"page_before_split_{d}.json.gz").read_bytes())) for d in DAYS}
render.premarket_note = lambda *a, **k: ""                                                               # „US pre-market тече“ е според часа на пускане
doc = lambda name: (config.DOCS_DIR / name).read_text(encoding="utf-8")


def page(d: str, box: bool, publish: bool = False) -> str:
    b = copy.deepcopy(FX[d]["brief"])
    if box:
        b["preopen"] = copy.deepcopy(FX[d]["preopen"])
    with contextlib.redirect_stdout(io.StringIO()):
        return render.render_dashboard(b, publish=publish, as_of=dt.date.fromisoformat(d), generated=("07:43", "CET"))


# Умишлените промени на текста след 20.12 — старият ред, както би изглеждал сега (всяка с датата и точката си)
INTENDED = lambda x: __import__("re").sub(r"(\d+)K млн\. годишно", r"\1 хил. годишно", x)                  # 22.12.2026 (Е6): „649K млн. годишно“ → „649 хил. годишно“
TREND_HEAD = "| Тикър | Състояние | EPS | Защо е тук"


def name_fixes(brief: dict) -> list[tuple[str, str]]:
    """
    22.12.2026 (Е6): едно име на компания навсякъде (render.unified_names) — кандидатите за замяна „ТИКЪР · старо“ / „ТИКЪРстаро“ → новото показване на същия
    тикър (всички начини на рязане × старите имена: brief["names"], company и name на записите). intended() приема замяната само ако така смененият ред е на новата страница.
    """
    from src import names as _names
    U, O, olds = render.unified_names(brief), brief.get("names") or {}, {}

    def walk(o):
        if isinstance(o, dict):
            for k in ("company", "name"):
                if o.get("ticker") and isinstance(o.get(k), str) and o[k].strip():
                    olds.setdefault(o["ticker"], set()).add(o[k])
            for k, v in o.items():
                if k != "names":
                    walk(v)
        elif isinstance(o, list):
            for x in o:
                walk(x)
    walk(brief)
    fns = [lambda t, x: x] + [lambda t, x, L=L: render.short_name(t, x, None, L) for L in (26, 28, 32)] + \
          [lambda t, x, L=L, st=st: _names.display_name(x, L, st) for L in (28, 34, None) for st in (True, False)]
    out = set()
    for t, new in U.items():
        A = {f(t, x) for x in ({O.get(t)} | olds.get(t, set())) - {None} for f in fns} - {"", None}
        B = {f(t, new) for f in fns} - {"", None}
        out |= {(f"{t}{sep}{a}", f"{t}{sep}{b}") for a in A for b in B if a != b for sep in (" · ", "", "\n")}     # "\n" — името е сам ред (сплитовете)
    return sorted(out, key=lambda p: (-len(p[0]), p))


def intended(lines: list[str], brief: dict, new: list[str] | None = None) -> list[str]:
    """Старите редове, както биха изглеждали сега: Е6 (хил.) и Е1 (22.12) — в „Тренд без ръст“ на одита цената и спрямо pivot след тикъра (като на главната)."""
    tr = {c.get("ticker"): c for c in (brief.get("action") or []) + (brief.get("watchlist") or []) if render.is_trend(c)}
    out, inside = [], False
    fixes, have = name_fixes(brief), set(new or [])
    pio = render.next_pio_release(brief.get("date"), brief.get("week_calendar"))           # 23.12.2026 (В4): и календарът — на 23.11 Core PCE беше 25.11 (Nasdaq), не 23.12
    for x in map(INTENDED, lines):
        if pio:
            x = re.sub(r"следващо публикуване: \d\d\.\d\d \(BEA\)", "следващо публикуване: " + pio, x)
        exp = render.watch_expected(brief)                                                     # 23.12.2026 (В1): наблюдаван тикър (САЩ) с цена от по-ранна сесия — „⚠ към ДД.ММ“
        for w in brief.get("watch") or []:
            wd = ((w.get("facts") or {}).get("price") or {}).get("date")
            if exp and wd and wd < exp and not w.get("foreign") and x.startswith(w.get("ticker") or "\0") and " ⚠ към " not in x:
                x = re.sub(r"(\$[\d,.]+ [+-]\d+\.\d%)", lambda m: m.group(1) + f" ⚠ към {wd[8:10]}.{wd[5:7]}", x, count=1)
                break
        if x.startswith("Числата — BLS (публичният API) за заетостта, CPI и PPI; консенсус и предишно — календарът на Nasdaq"):   # 24.12.2026 (dates-2912, т. 5):
            from src import econ_actuals as _ea                                                  # бележката под карето — истинските източници от редовете
            x = _ea.sources_note((FX[brief.get("date")].get("preopen") or {}).get("econ_today"))
        sba = (brief.get("sector_board") or {}).get("as_of")                                    # 23.12.2026 (В2): колоната на секторната карта — с датата на сесията
        if sba and x.startswith("ETF · секторДнес"):
            x = x.replace("ETF · секторДнес", f"ETF · секторДен · {sba[8:10]}.{sba[5:7]}", 1)
        if have and x not in have:                                                              # 22.12.2026 (Е6): едно име навсякъде — само замяна на името,
            whole = [n.split("\n", 1)[1] for o, n in fixes if "\n" in o and o.split("\n", 1)[1] == x and n.split("\n", 1)[1] in have]
            if whole:
                out.append(whole[0])
                continue
            cand = [(o, n) for o, n in fixes if "\n" not in o and o in x]                      # и само ако така смененият ред е на новата страница
            sub = lambda y, o, n: re.sub(re.escape(o) + r"(?![a-zа-я.,])", n.replace("\\", "\\\\"), y)
            hit = next((sub(x, o, n) for o, n in cand if sub(x, o, n) in have), None)
            if hit is None and len({o.split(" · ")[0][:4] for o, _ in cand}) > 1:                   # два тикъра в един ред — двете замени
                hit = next((y for o1, n1 in cand for o2, n2 in cand if o1 != o2 for y in [sub(sub(x, o1, n1), o2, n2)] if y in have), None)
            if hit is not None:
                x = hit
        if x == TREND_HEAD:
            inside, x = True, "| Тикър | Цена | Спрямо pivot | Състояние | EPS | Защо е тук"
        elif inside and x.startswith("| "):
            head, rest = x[2:].split(" | ", 1)
            c = tr.get(head.split(" · ")[0].strip()) or {}
            pr, pv = c.get("price"), c.get("pct_from_pivot")
            x = f"| {head} | {'$%.2f' % pr if isinstance(pr, (int, float)) else '—'} | {'%+.1f%%' % pv if isinstance(pv, (int, float)) else '—'} | {rest}"
        else:
            inside = False
        out.append(x)
    return out
print("── 1. целият текст на сегашната страница е в одитната (РЕАЛНО: 4 дни × 07:30 и 15:05) ──")
assert page_text.missing(["а", "б", "а"], ["а", "нов", "б", "а"]) == [] and page_text.missing(["а", "б", "а"], ["а", "б"]) == ["а"]      # СИНТЕТИЧНО: повторенията се броят
assert page_text.missing(["а", "б"], ["б", "а"]) == ["б"]                                                # и редът се пази
assert page_text.lines("<p>а <b>б</b></p><details><summary>в</summary><div>г</div></details><script>x</script>") == ["а б", "в", "г"]
for d in DAYS:
    for when, box in (("07:30", False), ("15:05", True)):
        html = page(d, box)
        assert html == doc("audit.html"), "render_dashboard връща одитната"
        new, main = page_text.lines(html), page_text.lines(doc("index.html"))
        old = intended(FX[d]["lines"][when], FX[d]["brief"], new)
        miss = page_text.missing(old, new)
        assert not miss, (d, when, len(miss), miss[:5])
        e1 = [x for x in new if x not in old and (x.startswith(("Днешният сетъп без позицията в книгите", "Прозорец:", "Към подбора:")) or x == "Значими новини · последните 72ч")]
        assert len(new) - len(old) - len(e1) <= 4, (d, when, [x for x in new if x not in old][:8])     # 22.12.2026 (Е1): + числата от главната (радарът, паднал подбор на 23.11)                # одитната е сегашната + редът най-горе и вчерашният дневник на EP, не друга страница
        assert len(main) < 0.65 * len(old), (d, when, len(main), len(old))
        print(f"  ✓ {d} {when}: всичките {len(old)} реда са в одита; главната — {len(main)}")

print("── 2. двата файла, архивът и връзките ──")
html = page("2026-12-18", False, publish=True)
idx, aud = doc("index.html"), doc("audit.html")
assert page_text.lines(aud[aud.index("<body"):])[0].startswith("Одитна версия — пълни детайли") and 'href="index.html"' in aud and "Одитна версия" not in idx
assert idx.count("audit.html") == 1 and idx.index('<a href="audit.html">одит</a>') > idx.index('id="history-frame"')       # най-долу, след архива
am, aa = doc("archive/2026-12-18.html"), doc("archive/2026-12-18-audit.html")
assert am == idx.replace('href="audit.html"', 'href="2026-12-18-audit.html"') and aa == aud.replace('href="index.html"', 'href="2026-12-18.html"')
assert 'href="2026-12-18-audit.html">одит' in am and 'href="2026-12-18.html"' in aa
assert sorted(p.name for p in (config.DOCS_DIR / "archive").iterdir()) == ["2026-12-18-audit.html", "2026-12-18.html"]
print("  ✓ index.html ↔ audit.html; архивът — ДАТА.html ↔ ДАТА-audit.html; „одит“ е само най-долу")

print("── 3. главната пада (СИНТЕТИЧНО) → index.html е пълната страница ──")
real = main_page.for_template
main_page.for_template = lambda b: 1 / 0
try:
    html = page("2026-12-18", False)
finally:
    main_page.for_template = real
assert doc("index.html") == html == doc("audit.html")
print("  ✓ не остава стара главна")

print("── 4. workflow-ите качват и двата файла ──")
am_yml, pm_yml = ((ROOT / ".github" / "workflows" / n).read_text(encoding="utf-8") for n in ("daily_brief.yml", "options_record.yml"))
assert "git add docs/ data/" in am_yml and 'for f in data/preopen data/bar_record docs/index.html docs/audit.html; do git add "$f"' in pm_yml and "then git add data docs; fi" in pm_yml
print("  ✓ 07:30 — docs/ цялата; 15:05 — index.html и audit.html; преизчисленият бриф — docs/ и data/")
print("\n✅ test_audit_page: всичко мина")

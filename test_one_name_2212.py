"""
22.12.2026 (пакет 22.12, Е6): едно име на компания навсякъде в едно пускане (render.unified_names) — главната, одитът, книгите, имейлът.
До 22.12: „THC · Tenet Healthcare“ (главната, картата — Yahoo) и „THC · Tenet Health“ (одитът — Wikipedia); „Commvault Systems“ / „CommVault Systems“;
„CSCO · Cisco Systems“ (картата) / „CSCO · Cisco“ (книгата). Правило: името от картата; ако краткото е цяло начало на дългото („Cisco“ ⊂ „Cisco Systems“)
или дългото би се рязало (> 26 знака), а краткото се събира и започва със същата дума — краткото (без „…“).

РЕАЛНО: tests/fixtures/names_2026-12.json — brief["names"] и company от картите (21.12, 01.12, 04.12, 30.11);
tests/fixtures/page_before_split_*.json.gz — публикуваните брифове (както в test_audit_page).
Без мрежа, без data/. Пускане: python test_one_name_2212.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, io, re, json, gzip, copy, contextlib, pathlib, tempfile, datetime as dt, collections
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT)); sys.path.insert(1, str(ROOT / "tools"))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_onename_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
import page_text
from src import render

print("── 1. РЕАЛНО: картата на имената ──")
R = json.loads((ROOT / "tests" / "fixtures" / "names_2026-12.json").read_text(encoding="utf-8"))["rows"]
want = {"THC": "Tenet Healthcare", "CVLT": "Commvault Systems", "CSCO": "Cisco", "EXPD": "Expeditors International", "SAIC": "Science Applications Intl", "COST": "Costco"}
for t, exp in want.items():
    r = R[t]
    b = {"names": {t: r["names"]}, r["where"]: [{"ticker": t, "company": r["company"]}]}
    u = render.unified_names(b)
    got = render.short_name(t, None, u)
    assert got == exp, (t, got)
    assert b["names"] == {t: r["names"]}                                   # входът не се мени
    print(f"  ✓ {t}: Wikipedia „{render.short_name(t, None, b['names'])}“ · карта „{render.short_name(t, r['company'], None)}“ → „{got}“")
assert render.unified_names({"names": {"AAA": "Alpha"}}) == {"AAA": "Alpha"} and render.unified_names(None) == {}

print("── 2. РЕАЛНО: на двете страници всеки тикър — с едно име (4 публикувани брифа) ──")
render.premarket_note = lambda *a, **k: ""
PAIR = re.compile(r"\b([A-Z][A-Z0-9.]{0,6}) · ([A-Z][^|·\n]{1,40}?)(?= \||$| · |\s{2})")
for d in ("2026-11-23", "2026-12-01", "2026-12-16", "2026-12-18"):
    fx = json.loads(gzip.decompress((ROOT / "tests" / "fixtures" / f"page_before_split_{d}.json.gz").read_bytes()))
    b = copy.deepcopy(fx["brief"]); b["preopen"] = copy.deepcopy(fx["preopen"])
    with contextlib.redirect_stdout(io.StringIO()):
        render.render_dashboard(b, publish=False, as_of=dt.date.fromisoformat(d), generated=("07:43", "CET"))
    seen = collections.defaultdict(set)
    for f in ("index.html", "audit.html"):
        for line in page_text.lines((config.DOCS_DIR / f).read_text(encoding="utf-8")):
            for t, n in PAIR.findall(line):
                n = re.split(r"\$|MF✓|SECT✓|INS✓|QM✓", n)[0].strip().rstrip("…").strip()          # белезите и цената след името
                if (t in (b.get("names") or {}) or t in render.unified_names(b)) and re.search(r"[a-z]", n):
                    seen[t].add(n)
    bad = {t: ns for t, ns in seen.items() if len({x for x in ns if not any(y != x and y.startswith(x) for y in ns)}) > 1}
    assert not bad, (d, bad)
    print(f"  ✓ {d}: {len(seen)} тикъра с име — по едно")
print("OK")

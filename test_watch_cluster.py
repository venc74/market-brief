"""
04.12.2026 (пакет 30.11–04.12, А7): „CLUSTER“ при наблюдаваните — само когато НОВИТЕ Form 4 (подадени от предишния бриф) в посоката са от ≥ INSIDER_CLUSTER_MIN_COUNT (3)
души. На 02.12 ANT носеше „CLUSTER продажби · 1 човек · извънпланови“: новото беше само CFO Rao Krishna (27.11), а клъстерът идваше от двамата Amodei (20.11, вече показани
на 23.11). От 16.11 CLUSTER се броеше по целия 30-дневен прозорец. Сега клъстерът заедно с по-старите — отделна сива отметка без думата CLUSTER:
„с по-старите Form 4: 3 души в продажби (20.11–27.11)“.
Измерено (04.12, всички брифове с наблюдавани 30.10–04.12): CLUSTER — 24 пъти; с по-малко от 3 души в показаното — само ANT 02.12.

РЕАЛНО: tests/fixtures/watch_cluster_2026-12.json — Form 4 на ANT (бриф 02.12) и DOCU (бриф 03.12) от брифовете; tests/fixtures/watch_form4_2026-11-16.json — CRCL (16.11).
СИНТЕТИЧНО (означено): т. 3 — стар клъстер без нова сделка в прозореца (датите са преместени); т. 4 — рамката на страницата от 19.10.
Пускане: python run_tests.py test_watch_cluster
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib, tempfile, io, contextlib, re, html as _h, datetime as dt
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_wcluster_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import watch_monitor as wm, render

FX = json.loads((ROOT / "tests" / "fixtures" / "watch_cluster_2026-12.json").read_text(encoding="utf-8"))["rows"]
F16 = json.loads((ROOT / "tests" / "fixtures" / "watch_form4_2026-11-16.json").read_text(encoding="utf-8"))
tx = lambda rows: [{**x, "date": dt.date.fromisoformat(x["date"])} for x in rows]
assert config.INSIDER_CLUSTER_MIN_COUNT == 3 and config.INSIDER_CLUSTER_WINDOW_DAYS == 14

print("── 1. РЕАЛНО ANT 02.12: новото — 1 човек → без CLUSTER; с по-старите — 3 души, отделно ──")
A = FX["ANT"]
assert A["insider_flags_shown"][0]["cluster"] is True and A["insider_flags_shown"][0]["owners"] == 1          # така беше на 02.12
txa = tx(A["insider"])
new, old = wm.split_new_old(txa, A["since"])
fl = wm.insider_flags(new, context=txa)
assert [(f["label"], f["owners"], f["cluster"]) for f in fl] == [("продажби", 1, False)], fl
assert fl[0]["cluster_ctx"] == {"people": 3, "from": "2026-11-20", "to": "2026-11-27", "days": 8, "older": ["Amodei Daniela", "Amodei Dario"]}, fl[0]
print(f"  ✓ продажби · 1 човек · без CLUSTER; с по-старите: {fl[0]['cluster_ctx']['people']} души (20.11–27.11)")

print("── 2. РЕАЛНО DOCU 03.12 (5 души в новото) и CRCL 16.11 (1 нов ред, 55 стари) ──")
D = FX["DOCU"]
txd = tx(D["insider"])
nd, _ = wm.split_new_old(txd, D["since"])
fd = wm.insider_flags(nd, context=txd)
assert [(f["owners"], f["cluster"]) for f in fd] == [(5, True)] and "cluster_ctx" not in fd[0]
txc = tx(F16["rows"]["CRCL"]["insider"])
nc, oc = wm.split_new_old(txc, F16["since"])
fc = wm.insider_flags(nc, context=txc)
assert len(nc) == 1 and [(f["owners"], f["cluster"]) for f in fc] == [(1, False)] and fc[0]["cluster_ctx"]["people"] >= 3
print(f"  ✓ DOCU — CLUSTER (5 души); CRCL — 1 човек без CLUSTER, с по-старите {fc[0]['cluster_ctx']['people']} души")

print("── 3. СИНТЕТИЧНО: стар клъстер без нова сделка в прозореца — без отметка ──")
moved = [{**x, "date": x["date"] - dt.timedelta(days=20)} if x["owner_name"].startswith("Amodei") else x for x in txa]
assert wm.context_cluster([x for x in moved if x["owner_name"] == "Rao Krishna"], [x for x in moved if x["code"] == "S"]) is None
assert "cluster_ctx" not in wm.insider_flags([x for x in moved if x["owner_name"] == "Rao Krishna"], context=moved)[0]
assert wm.insider_flags(new)[0]["cluster"] is False and "cluster_ctx" not in wm.insider_flags(new)[0]                 # без контекст — както досега
print("  ✓ Amodei 20 дни по-рано → няма клъстер с новото")

print("── 4. страницата (СИНТЕТИЧНО: рамката от 19.10) ──")
B = json.loads((ROOT / "tests" / "fixtures" / "brief_2026-10-19.json").read_text(encoding="utf-8"))
br = copy.deepcopy(B)
br["watch"] = [{"ticker": "ANT", "name": "Anthropic, PBC", "facts": {}, "news": [], "news_checked": True, "insider": A["insider"], "insider_flags": fl,
                "insider_cluster": any(f["cluster"] for f in fl), "insider_days": [], "insider_days_old": [], "since": A["since"], "quiet": False, "event": True, "f4_new": 2}]
with contextlib.redirect_stdout(io.StringIO()):
    page = render.render_dashboard(br, publish=False)
t = re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", page)))
i = t.find("продажби · 1 човек")
assert i > 0 and "CLUSTER продажби" not in t, t[i - 80:i + 200]
assert "с по-старите Form 4: 3 души в продажби (20.11–27.11)" in t
print("  ✓ „продажби · 1 човек · извънпланови · Chief Financial Officer $75.2 млн (27.11)“ + „с по-старите Form 4: 3 души в продажби (20.11–27.11)“")
print("\n✅ test_watch_cluster: всичко мина")

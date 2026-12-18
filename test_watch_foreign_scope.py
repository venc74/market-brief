"""
17.12.2026 (пакет watch-1712, т. 4): чуждите акции в наблюдаваните (6324.T Токио, 2049.TW Тайван) — САМО наблюдение. Нищо в скенерите и книгите не ги третира като американски:
  • скенерите / книгите / секторите / RS не четат списъка на наблюдаваните (sector_layer внася от watch_monitor само rs_word / rs_sign — чисти функции);
  • include_foreign=True — само в watch_monitor.collect (секцията); main (приоритетът на новините, EDGAR емисии, сплитове, календарът на седмицата), preopen (премаркетът, гаповете,
    тихите, отчетите в 15:05) и watch_earnings — load_watch_list() без чуждите;
  • INS✓ / редът „Form 4“ за наблюдаваните — без чуждите (main._ins_watch).
Проверката на поведението (цената, сесията, новините, таблицата) — test_watch_foreign.py. Структурен тест (по изходния код), без мрежа, без data/.
Пускане: python test_watch_foreign_scope.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, re, pathlib
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))

print("── Структурно: скенерите и книгите не четат списъка; американските стъпки — без чуждите ──")
for f in ("screener", "backtest", "glb_screener", "qm_breakout", "qm_ep", "sector_layer", "thermometer", "trade_sim", "setup_rules", "entry_timing", "sizing", "trade_levels", "group_moves"):
    src = (ROOT / "src" / f"{f}.py").read_text(encoding="utf-8")
    assert not re.search(r"load_watch_list|load_watch_names|watch_list\.json|watch_monitor\.collect|\.get\(\"watch\"\)", src), f     # sector_layer внася само rs_word / rs_sign
allsrc = {p.name: p.read_text(encoding="utf-8") for p in (ROOT / "src").glob("*.py")}
inc = [n for n, s in allsrc.items() if "include_foreign=True" in s]
assert inc == ["watch_monitor.py"] and allsrc["watch_monitor.py"].count("load_watch_list(include_foreign=True)") == 1, inc
assert allsrc["main.py"].count("watch_monitor.load_watch_list()") >= 4 and allsrc["preopen.py"].count("watch_monitor.load_watch_list()") == 2
assert 'insider_buying.insider_for([r["ticker"] for r in watch_rows if not watch_monitor.is_foreign(r["ticker"])])' in allsrc["main.py"]
assert "watch_monitor.load_watch_list()" in allsrc["watch_earnings.py"]
print("  ✓ 13 модула на скенерите / книгите — без списъка; include_foreign само в collect; main (приоритет, EDGAR, сплитове, календар), preopen (15:05), watch_earnings — американският списък; INS✓ — без чуждите")
print("\n✅ test_watch_foreign_scope: всичко мина")

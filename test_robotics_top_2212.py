"""
22.12.2026 (пакет 22.12, Б3): груповото движение в роботиката по правилото за СЕСИЯТА (≥ 20% от кошницата на ≥ 5%, в една посока и спрямо SPY) — ред най-горе
(main_page.moves: главната и сутрешният имейл); правилото за премаркета (≥ 5 имена) — не. В блока „Тема: Роботика“ в имейла същият ред не се повтаря.

РЕАЛНО: tests/fixtures/robotics_day_2026-11-24.json — Yahoo, сесията 24.11.2026, 65-те търгувани в САЩ от днешната кошница (по днешната кошница правилото би сработило
в 22 от 252 сесии — измерено на 22.12). СИНТЕТИЧНО (означено): брифът около движението, премаркетното движение.
Без мрежа, без data/. Пускане: python test_robotics_top_2212.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib, tempfile
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_rob_top_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import robotics, main_page, render

fx = json.loads((ROOT / "tests" / "fixtures" / "robotics_day_2026-11-24.json").read_text(encoding="utf-8"))
m = robotics.move(fx["chg"], fx["tickers"], fx["chg"]["SPY"], "day", fx["day"])
assert m["text"] and m["text"].startswith("Движение на предишната сесия: Роботика — 17 от 65 имена, -5.7% до -20.0% на 24.11 (AMBA -20.0%, ADI -17.4%, TXN -11.2%,"), m["text"]
print("  РЕАЛНО 24.11:", m["text"])

brief = {"robotics": {"move": m, "members": [], "news": {"ok": True, "stories": []}, "basket": {}}, "group_moves": {"rows": []}}      # СИНТЕТИЧНО: брифът около движението
print("── преди: най-горе нищо (движението беше само в блока „Роботика“) → след: ред най-горе ──")
assert main_page.moves(brief) == [m["text"]], main_page.moves(brief)
# премаркетът — не (СИНТЕТИЧНО: същите числа като премаркетно движение)
pm = {**m, "kind": "pm", "text": m["text"].replace("Движение на предишната сесия", "Движение на деня")}
assert main_page.moves({**brief, "robotics": {**brief["robotics"], "move": pm}}) == []
# в блока на имейла — без повторение; ако друго няма, блокът не се показва
assert render._robotics_email(brief) == "", render._robotics_email(brief)
withnews = {**brief, "robotics": {**brief["robotics"], "news": {"ok": True, "stories": [{"headline": "Robot maker raises $100M", "source": "X", "n_publishers": 5, "published": ""}]}}}  # СИНТЕТИЧНО
e = render._robotics_email(withnews)
assert "Robot maker raises" in e and "17 от 65" not in e
# без движение — нищо
assert main_page.moves({"robotics": {"move": {**m, "text": None}}}) == []
print("  ✓ сесията — най-горе; премаркетът — не; в блока на имейла — без повторение")
print("OK")

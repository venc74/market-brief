"""
22.12.2026 (пакет 22.12, Б1–Б2): поводът за имейла в 15:05 върху РЕАЛНОТО каре от 21.12 — тогава имейл не тръгна (email.sent = false), а имаше
GOOGL +3.84% в премаркета (тегло > 2% в S&P 500) и 6324.T +10.2%, 2049.TW +9.9% — затворили днешната си сесия в Токио / Тайван.

РЕАЛНО: tests/fixtures/preopen_box_2026-12-21.json (data/preopen/2026-12-21.json — полетата за повода). Карето е записано преди Б2, затова chg_pct / close_text / place
на чуждите редове се вадят тук от записания им текст („6324.T 6,593 JPY +10.2% (Токио, днес)“) — новите карета ги носят направо (refresh_foreign).
Без мрежа, без data/. Пускане: python test_preopen_email_2212.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, re, copy, pathlib
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config  # noqa: F401
from src import preopen, main_page

box = json.loads((ROOT / "tests" / "fixtures" / "preopen_box_2026-12-21.json").read_text(encoding="utf-8"))
for x in box["foreign_refresh"]["rows"]:
    m = re.match(r"(\S+) (.+?) ([+-]\d+\.\d)% \((.+)\)$", x["text"])
    x.update(close_text=m.group(2), chg_pct=float(m.group(3)), place=m.group(4))

print("── Б1: GOOGL +3.84% (тегло > 2%) — сам по себе си повод (РЕАЛНО 21.12) ──")
b1 = copy.deepcopy(box); b1["foreign_refresh"] = None
old = bool(any(b1.get(k) for k in ("gaps", "watch", "cards", "ep_morning")) or main_page.card_levels(b1) or (b1.get("econ_today") or {}).get("released")
           or (b1.get("group_moves") or {}).get("rows"))
assert not old and preopen.has_news(b1), "21.12: по старото правило — без имейл; по новото — с имейл"
assert preopen.email_subject({**b1, "regime_change": None}) == "Преди отварянето · 21.12 — 1 от > 2% в S&P", preopen.email_subject({**b1, "regime_change": None})
assert [e["text"] for e in main_page.events(b1)][0].startswith("+3.8% — премаркет $") and main_page.events(b1)[0]["ticker"] == "GOOGL"
print("  ✓ преди: без имейл → след: „Преди отварянето · 21.12 — 1 от > 2% в S&P“")

print("── Б2: 6324.T +10.2%, 2049.TW +9.9% — затворили днешната местна сесия (РЕАЛНО 21.12; 6481.T +4.6% — под прага) ──")
b2 = copy.deepcopy(box); b2["market"] = {}
assert [(x["ticker"], x["chg_pct"]) for x in preopen.foreign_moves(b2["foreign_refresh"])] == [("6324.T", 10.2), ("2049.TW", 9.9)]
assert preopen.has_news(b2) and preopen.email_subject({**b2, "regime_change": None}) == "Преди отварянето · 21.12 — 2 чужди ≥ ±5%"
ev = [e["text"] for e in main_page.events(b2)]
assert ev == ["+10.2% — затваряне 6,593 JPY (Токио, днес) · наблюдаван", "+9.9% — затваряне 382.50 TWD (Тайван, днес) · наблюдаван"], ev
print("  ✓ " + " | ".join(ev))
print("── и двете — една тема ──")
print("  ✓", preopen.email_subject({**box, "regime_change": None}))
assert preopen.email_subject({**box, "regime_change": None}) == "Преди отварянето · 21.12 — 1 от > 2% в S&P, 2 чужди ≥ ±5%"
print("OK")

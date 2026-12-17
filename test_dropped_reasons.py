"""
17.12.2026 (пакет 17.12, Д2): „Отпаднаха“ — с причината, когато е известна. До 17.12 „няма данни — причината не е записана в брифа“ за ABNB (Kullamägi, 17.12), YUM (GLB, 17.12),
NUE (11.12), FERG (04.12, 10.12) — по историята 10 от 63 отпаднали. Причината сега — от днешния скенер (правилото за лидер / над 1×ADR) или от записа в книгата
(novelty.dropped_books): изтекъл прозорец за вход без пробив, изход под линията; фантомният втори запис на YUM (чакащ без цена, 16.12) не скрива изхода от 15.12.
РЕАЛНО: tests/fixtures/dropped_books_2026-12-11_17.json (записите от книгите и брифовете на 11.12 и 17.12).
Пускане: python test_dropped_reasons.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, io, contextlib, pathlib
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
from src import novelty, render
FX = json.loads((ROOT / "tests" / "fixtures" / "dropped_books_2026-12-11_17.json").read_text(encoding="utf-8"))
TR = FX["tracker"]


def reasons(bk):
    b = json.loads(json.dumps(bk))
    books = novelty.dropped_books({s: v.get("dropped") for s, v in b["novelty"].items()}, TR, b["date"])
    for s, d in books.items():
        b["novelty"][s]["dropped_books"] = d
    with contextlib.redirect_stdout(io.StringIO()):
        return {s: {x["ticker"]: x["why"] for x in render.dropped_reasons(s, v["dropped"], b)} for s, v in b["novelty"].items() if v.get("dropped")}, books


r17, bk17 = reasons(FX["b17"])
assert bk17["glb_momentum"]["YUM"]["status"] == "line_exit"                                              # не фантомният чакащ запис от 16.12
assert r17["qm"]["ABNB"] == "прозорецът за вход (2 сес.) изтече на 16.12 без пробив над $191.56 — не се задейства", r17["qm"]
assert r17["glb_momentum"]["YUM"] == "затвори под линията на 15.12 (-1.0% от линията)", r17["glb_momentum"]
r11, _ = reasons(FX["b11"])
assert r11["qm"]["NUE"] == "прозорецът за вход (1 сес.) изтече на 10.12 без пробив над $274.30 — не се задейства", r11["qm"]
assert not any(w.startswith("няма данни") for d in (r17, r11) for w in d.get("qm", {}).values())
b = json.loads(json.dumps(FX["b17"])); b["novelty"]["qm"]["dropped"] = ["WWD"]                          # СИНТЕТИЧНО: WWD отпаднал — реалният ред в leader_rejects
with contextlib.redirect_stdout(io.StringIO()):
    assert render.dropped_reasons("qm", ["WWD"], b) == [{"ticker": "WWD", "why": "не е лидер: пикът 17.1% под 52-седм. връх; 6 мес. -18.3%"}]
bk = novelty.dropped_books({"qm": ["FERG"]}, TR, "2026-12-04")["qm"]["FERG"]                          # записът към 04.12, не по-късният от 09.12
assert bk["signal_date"] == "2026-12-02" and bk["valid_through"] == "2026-12-03", bk
print("  ✓ ABNB:", r17["qm"]["ABNB"]); print("  ✓ YUM:", r17["glb_momentum"]["YUM"]); print("  ✓ NUE:", r11["qm"]["NUE"])
print("ВСИЧКО МИНА")

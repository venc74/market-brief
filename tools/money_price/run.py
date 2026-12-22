"""
Ж (пакет 22.12, 22.12.2026): BTC · цената на парите — САМО проверка назад, извън брифа (нищо не отива на страницата, в data/ или docs/).

S = ефективната лихва на Fed − доходността на 2-годишните; ΔF, ΔY за прозорец W (20 / 40 сесии, „от последното решение“); ΔS = ΔF − ΔY. Режимите — по реда:
0 лихва < 0.25 → НУЛЕВА ЛИХВА · 1 S > +0.10 → ОБЛЕКЧЕНИЕ · 2 |S| ≤ 0.10 → ОКОЛО НУЛАТА · 3 ΔS < −0.05 → ЗАТЯГАНЕ (ΔY ≥ −ΔF), иначе ФЕД СВАЛЯ, ПАЗАРЪТ НЕ ВЯРВА ·
4 ΔS > +0.05 → ПАЗАРЪТ ОМЕКВА (−ΔY ≥ ΔF), иначе ФЕД НАВАКСВА · 5 иначе ЗАСТОЙ.
Данни: Federal Reserve H.15 (RIFSPFF_N.B — източникът на FRED DFF; RIFLGFCY02_N.B — на DGS2), NY Fed (таргетът — решенията, от 07.2000), Yahoo (BTC-USD, ^GSPC, ^IXIC).
Дъна — механично: акции — спад ≥ 20%, после ръст ≥ 20% (от 1976); BTC — спад > 70% от върха до следващия връх; 2015 и март 2020 — отделно.
Сигнал — първият ден със S ≥ −0.10 след ≥ 10 поредни сесии под −0.10; „фалшиви“ — сигналите между върха и дъното.

Пускане (мрежа; папката — извън репото):
    .venv/bin/python tools/money_price/run.py /път/до/папка
→ папка/report.md (таблицата), папка/btc_money_price.svg (графиката), папка/result.json.
"""
import sys, pathlib, subprocess
ROOT = pathlib.Path(__file__).resolve().parents[2]
if len(sys.argv) != 2:
    sys.exit(__doc__)
Z = pathlib.Path(sys.argv[1]).resolve()
if Z == ROOT or ROOT in Z.parents:
    sys.exit("папката трябва да е извън репото (не data/, не docs/)")
Z.mkdir(parents=True, exist_ok=True)
for step in ("fetch", "analyze", "chart_svg", "report"):
    subprocess.run([sys.executable, "-I", str(pathlib.Path(__file__).parent / f"{step}.py"), str(Z)], check=True)
print(f"готово: {Z / 'report.md'}, {Z / 'btc_money_price.svg'}")

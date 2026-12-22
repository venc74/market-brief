# Ж (22.12.2026): графиката като SVG (без matplotlib) — S = лихвата на Fed − 2Y и дъната. Цветовете — от референтната палитра на dataviz.
import sys, json, math, pathlib, pandas as pd, numpy as np
Z = pathlib.Path(sys.argv[1]); D = Z / "data"
R = pd.read_pickle(Z / "R.pkl"); res = json.load(open(Z / "result.json"))
px = {}
for n, f in (("BTC", "BTC-USD"), ("S&P 500", "GSPC"), ("Nasdaq", "IXIC")):
    s = pd.read_csv(D / f"{f}.csv", index_col=0)["Close"].dropna()
    s.index = pd.to_datetime([str(x)[:10] for x in s.index]); px[n] = s
INK, INK2, GRID, AXIS, BLUE, ORANGE, BAND, ZERO = "#191919", "#666666", "#e7e7e7", "#c2c2c2", "#257de0", "#f47230", "#cce3fd", "#e9e9e9"
W, L, RM = 1300, 64, 24
CLIP = 4                                     # S над ±4 п.п. (еднодневни скокове на EFFR в 1980–1987) — отрязано, с бележка
out = []
esc = lambda t: str(t).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
txt = lambda x, y, t, size=11, fill=INK2, anchor="start", weight=400: out.append(
    f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" text-anchor="{anchor}" font-weight="{weight}">{esc(t)}</text>')

def spans(mask):
    m, idx, res_, st = mask.values, mask.index, [], None
    for i, v in enumerate(m):
        if v and st is None: st = idx[i]
        if not v and st is not None: res_.append((st, idx[i])); st = None
    if st is not None: res_.append((st, idx[-1]))
    return res_

def panel(y0, h, a, b, title, series=None, logy=False, kind="S", name=None, year_step=5):
    a, b = pd.Timestamp(a), pd.Timestamp(b)
    X = lambda d: L + (pd.Timestamp(d) - a).days / (b - a).days * (W - L - RM)
    txt(L, y0 - 8, title, 13, INK, weight=600)
    sig = R.S[a:b] >= -0.10; zr = R.F[a:b] < 0.25
    for s_, e_ in spans(zr): out.append(f'<rect x="{X(s_):.1f}" y="{y0}" width="{max(X(e_) - X(s_), 0.6):.1f}" height="{h}" fill="{ZERO}"/>')
    for s_, e_ in spans(sig & ~zr): out.append(f'<rect x="{X(s_):.1f}" y="{y0}" width="{max(X(e_) - X(s_), 0.6):.1f}" height="{h}" fill="{BAND}"/>')
    if kind == "S":
        s = R.S[a:b].clip(-CLIP, CLIP); lo, hi = max(math.floor(s.min()), -CLIP), min(math.ceil(s.max()), CLIP)
        if (R.S[a:b].abs() > CLIP).any():
            txt(W - RM, y0 - 8, f"отрязано при ±{CLIP} п.п. (еднодневни скокове на EFFR: макс. {R.S[a:b].max():+.1f}, мин. {R.S[a:b].min():+.1f})".replace("-", "−"), 10, anchor="end")
        Yf = lambda v: y0 + h - (v - lo) / (hi - lo) * h
        step = 1 if hi - lo <= 8 else 2
        for v in range(lo, hi + 1, step):
            out.append(f'<line x1="{L}" x2="{W - RM}" y1="{Yf(v):.1f}" y2="{Yf(v):.1f}" stroke="{AXIS if v == 0 else GRID}" stroke-width="{1 if v == 0 else 0.7}"/>')
            txt(L - 6, Yf(v) + 4, f"{v:+d}".replace("+0", "0").replace("-", "−"), 10, anchor="end")
        out.append(f'<line x1="{L}" x2="{W - RM}" y1="{Yf(-0.10):.1f}" y2="{Yf(-0.10):.1f}" stroke="{INK2}" stroke-width="1" stroke-dasharray="5 4"/>')
        txt(L + 4, Yf(-0.10) - 4, "−0.10", 10)
        ser = s
    else:
        ser = px[name][a:b]; lo, hi = math.log10(ser.min()) - 0.12, math.log10(ser.max()) + 0.05
        Yf = lambda v: y0 + h - (math.log10(v) - lo) / (hi - lo) * h
        for e in range(int(math.floor(lo)), int(math.ceil(hi)) + 1):
            for m in (1, 2, 5):
                v = m * 10 ** e
                if lo <= math.log10(v) <= hi:
                    out.append(f'<line x1="{L}" x2="{W - RM}" y1="{Yf(v):.1f}" y2="{Yf(v):.1f}" stroke="{GRID}" stroke-width="0.7"/>')
                    lab = f"{v:,.0f}".replace(",", " ") if v >= 1 else f"{v:g}"
                    txt(L - 6, Yf(v) + 4, lab, 10, anchor="end")
    step = max(1, len(ser) // 2500)
    pts = " ".join(f"{X(d):.1f},{Yf(v):.1f}" for d, v in list(ser.iloc[::step].items()) + [(ser.index[-1], ser.iloc[-1])])
    out.append(f'<polyline points="{pts}" fill="none" stroke="{BLUE if kind == "S" else INK}" stroke-width="{1.4 if kind == "S" else 1.1}" stroke-linejoin="round"/>')
    out.append(f'<line x1="{L}" x2="{W - RM}" y1="{y0 + h}" y2="{y0 + h}" stroke="{AXIS}" stroke-width="1"/>')
    for yr in range(a.year + (year_step - a.year % year_step) % year_step, b.year + 1, year_step):
        xx = X(f"{yr}-01-01")
        if L <= xx <= W - RM:
            out.append(f'<line x1="{xx:.1f}" x2="{xx:.1f}" y1="{y0 + h}" y2="{y0 + h + 4}" stroke="{AXIS}"/>'); txt(xx, y0 + h + 16, yr, 10, anchor="middle")
    if kind != "S":
        placed = []
        for r in res["rows"]:
            d = pd.Timestamp(r["дъно"])
            if r["пазар"] != name or not (a <= d <= b): continue
            v = px[name][:d].iloc[-1]
            out.append(f'<circle cx="{X(d):.1f}" cy="{Yf(v):.1f}" r="4.5" fill="{ORANGE}" stroke="#ffffff" stroke-width="1.5"/>')
            for dy in (17, -9, 29, -21):                                       # под точката; при застъпване — над нея, после по-далеч
                if all(abs(X(d) - px_) > 30 or abs(Yf(v) + dy - py_) > 11 for px_, py_ in placed):
                    txt(X(d), Yf(v) + dy, d.strftime("%m.%y"), 9, anchor="middle"); placed.append((X(d), Yf(v) + dy)); break

y = 70
end = R.index[-1]
panel(y, 125, "1976-06-01", end, "S = ефективната лихва на Fed − доходността на 2-годишните (п.п.) · 1976–2026"); y += 125 + 56
panel(y, 195, "1976-06-01", end, "S&P 500 · лог. скала · ● дъно (спад ≥ 20%, после ръст ≥ 20%)", kind="px", name="S&P 500"); y += 195 + 56
panel(y, 195, "1976-06-01", end, "Nasdaq Composite · лог. скала · ● дъно", kind="px", name="Nasdaq"); y += 195 + 76
panel(y, 125, "2014-09-17", end, "S · 2014–2026", year_step=1); y += 125 + 56
panel(y, 215, "2014-09-17", end, "BTC · лог. скала · ● дъно (спад > 70% от върха; 2015 и март 2020 — отделно)", kind="px", name="BTC", year_step=1); y += 215 + 40
H = max(y + 30, W)                                                     # квадрат — прегледът (Quick Look) не реже
head = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="IBM Plex Sans, Helvetica, Arial, sans-serif">',
        f'<rect width="{W}" height="{H}" fill="#ffffff"/>',
        f'<text x="{L}" y="28" font-size="17" fill="{INK}" font-weight="600">Цената на парите и дъната на пазарите — проверка назад (не е в брифа)</text>',
        f'<rect x="{L}" y="40" width="14" height="10" fill="{BAND}"/><text x="{L + 20}" y="49" font-size="11" fill="{INK2}">S ≥ −0.10 (сигналът)</text>',
        f'<rect x="{L + 170}" y="40" width="14" height="10" fill="{ZERO}"/><text x="{L + 190}" y="49" font-size="11" fill="{INK2}">нулева лихва (под 0.25%)</text>']
foot = [f'<text x="{L}" y="{H - 12}" font-size="10" fill="{INK2}">Източници: Federal Reserve H.15 (RIFSPFF_N.B, RIFLGFCY02_N.B; пакетът на релийза, 21.12.2026), Yahoo Finance (^GSPC, ^IXIC, BTC-USD). Последен ден: {end.date().strftime("%d.%m.%Y")}.</text>', "</svg>"]
(Z / "btc_money_price.svg").write_text("\n".join(head + out + foot), encoding="utf-8")
print("ok", H)

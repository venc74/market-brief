# Ж (22.12.2026): режимите на „цената на парите“ (S = лихвата на Fed − 2Y) и дъната на BTC / S&P 500 / Nasdaq. Само проверка назад.
import sys, json, pathlib, numpy as np, pandas as pd
Z = pathlib.Path(sys.argv[1]); D = Z / "data"
rd = lambda n: pd.read_csv(D / f"{n}.csv", parse_dates=["date"]).set_index("date")["value"]
F, Y = rd("effr"), rd("dgs2")
df = pd.DataFrame({"Y": Y}).join(F.rename("F"), how="left")
df["F"] = df["F"].ffill(limit=5)
df = df.dropna()
df["S"] = df.F - df.Y
tg = pd.read_csv(D / "target.csv", parse_dates=["date"]).set_index("date")
tg["key"] = tg["from"].fillna(-1).round(4).astype(str) + "/" + tg["to"].fillna(-1).round(4).astype(str)
dec = tg.index[1:][tg["key"].values[1:] != tg["key"].values[:-1]]          # денят, от който важи новият таргет
NAMES = ["НУЛЕВА ЛИХВА", "ОБЛЕКЧЕНИЕ", "ОКОЛО НУЛАТА", "ЗАТЯГАНЕ", "ФЕД СВАЛЯ, ПАЗАРЪТ НЕ ВЯРВА", "ПАЗАРЪТ ОМЕКВА", "ФЕД НАВАКСВА", "ЗАСТОЙ"]

def regime(F, S, dF, dY):
    if np.isnan(dF) or np.isnan(dY):
        return None
    dS = dF - dY
    if F < 0.25: return "НУЛЕВА ЛИХВА"
    if S > 0.10: return "ОБЛЕКЧЕНИЕ"
    if abs(S) <= 0.10: return "ОКОЛО НУЛАТА"
    if dS < -0.05: return "ЗАТЯГАНЕ" if dY >= -dF else "ФЕД СВАЛЯ, ПАЗАРЪТ НЕ ВЯРВА"
    if dS > 0.05: return "ПАЗАРЪТ ОМЕКВА" if -dY >= dF else "ФЕД НАВАКСВА"
    return "ЗАСТОЙ"

Fv, Yv, Sv, idx = df.F.values, df.Y.values, df.S.values, df.index
reg, extra = {}, {}
for W in (20, 40):
    dF = np.r_[[np.nan] * W, Fv[W:] - Fv[:-W]]; dY = np.r_[[np.nan] * W, Yv[W:] - Yv[:-W]]
    r = [regime(Fv[i], Sv[i], dF[i], dY[i]) for i in range(len(df))]
    reg[W] = r
    # смяна само заради решение, което излиза от прозореца: решение в деня t−W (по данните на NY Fed, от 2000) и със стъпката още вътре режимът е вчерашният
    decset = set(dec)
    n_sw, n_only, n_sw2000 = 0, 0, 0
    for i in range(W + 2, len(df)):
        if r[i] != r[i - 1] and r[i] and r[i - 1]:
            n_sw += 1
            if idx[i] >= pd.Timestamp("2000-07-03"):
                n_sw2000 += 1
                if idx[i - W] in decset and regime(Fv[i], Sv[i], Fv[i] - Fv[i - W - 1], dY[i]) == r[i - 1]:
                    n_only += 1
    extra[W] = {"switches": n_sw, "switches_2000": n_sw2000, "only_decision_leaving": n_only}
# „от последното решение“ (от 07.2000 — по-старите дати на решенията ги няма в тези източници)
pos = np.searchsorted(dec.values, idx.values, side="right") - 1
r = []
for i in range(len(df)):
    if pos[i] < 0:
        r.append(None); continue
    j = np.searchsorted(idx.values, dec.values[pos[i]]) - 1                  # сесията преди решението
    r.append(regime(Fv[i], Sv[i], Fv[i] - Fv[j], Yv[i] - Yv[j]) if j >= 0 else None)
reg["dec"] = r
sw = sum(1 for i in range(1, len(r)) if r[i] and r[i - 1] and r[i] != r[i - 1])
extra["dec"] = {"switches": sw, "switches_2000": sw, "only_decision_leaving": 0}
R = pd.DataFrame({"S": df.S, "F": df.F, "Y": df.Y, "r20": reg[20], "r40": reg[40], "rdec": reg["dec"]}, index=idx)

# сигнал: първият ден с S ≥ −0.10 след ≥ 10 поредни сесии под −0.10
below = (R.S < -0.10).astype(int).values
run = np.zeros(len(R), int)
for i in range(1, len(R)):
    run[i] = run[i - 1] + 1 if below[i - 1] else 0
sig = R.index[(R.S.values >= -0.10) & (run >= 10)]

def bottoms_zigzag(close, th=0.20):
    out, up, peak, pd_, tr, td = [], True, close.iloc[0], close.index[0], None, None
    for d, c in close.items():
        if up:
            if c > peak: peak, pd_ = c, d
            if c <= peak * (1 - th): up, tr, td = False, c, d
        else:
            if c < tr: tr, td = c, d
            if c >= tr * (1 + th):
                out.append((pd_, peak, td, tr)); up, peak, pd_ = True, c, d
    if not up: out.append((pd_, peak, td, tr, "текущо"))
    return out

def bottoms_ath(close, th=0.70):
    out, ath, ad, i = [], -1, None, 0
    s = close
    peaks = s[s >= s.cummax()]
    # цикъл: от всеки нов връх до следващия нов връх — най-ниското затваряне
    athv = s.cummax()
    new = s.index[(s >= athv) & (s.shift(1) < athv.shift(1)).fillna(True)]
    marks = list(s.index[s == athv])
    groups, start = [], marks[0]
    prev = marks[0]
    for m in marks[1:]:
        seg = s[prev:m]
        if len(seg) > 2 and seg.min() < s[prev] * (1 - 0.01):
            groups.append((prev, m))
        prev = m
    for a, b in groups:
        seg = s[a:b]; td = seg.idxmin(); dd = seg.min() / s[a] - 1
        if dd <= -th:
            out.append((a, s[a], td, seg.min()))
    last = marks[-1]; seg = s[last:]
    if seg.min() / s[last] - 1 <= -th:
        out.append((last, s[last], seg.idxmin(), seg.min(), "текущо"))
    return out, (last, s[last], seg.idxmin(), seg.min())

def at(d):
    j = R.index.searchsorted(d, side="right") - 1
    return j

def describe(name, peak_d, peak, bot_d, bot, note=""):
    j = at(bot_d)
    row = R.iloc[j]
    k = j
    while k < len(R) and R.S.iloc[k] < -0.10: k += 1
    days_to = (k - j) if k < len(R) else None
    since = None
    if days_to == 0:
        m = j
        while m > 0 and R.S.iloc[m - 1] >= -0.10: m -= 1
        since = R.index[m].date().isoformat()
    false_pre = [s.date().isoformat() for s in sig if peak_d <= s < bot_d]
    zero_wait = bool(days_to) and bool((R.F.iloc[j:k + 1] < 0.25).any())         # чакането минава през нулева лихва
    return {"пазар": name, "връх": pd.Timestamp(peak_d).date().isoformat(), "дъно": pd.Timestamp(bot_d).date().isoformat(), "спад %": round((bot / peak - 1) * 100, 1),
            "ден на режима": R.index[j].date().isoformat(), "S": round(row.S, 2), "W20": row.r20, "W40": row.r40, "от решението": row.rdec if isinstance(row.rdec, str) else None,
            "сесии до S ≥ −0.10": int(days_to) if days_to is not None else None, "W20_": None, "S ≥ −0.10 от": since, "сигнали преди дъното (фалшиви)": false_pre, "през нулевата лихва": zero_wait, "бележка": note}

px = {n: pd.read_csv(D / f"{f}.csv", index_col=0, parse_dates=True)["Close"].dropna() for n, f in (("BTC", "BTC-USD"), ("S&P 500", "GSPC"), ("Nasdaq", "IXIC"))}
for k in px: px[k].index = pd.to_datetime(px[k].index).tz_localize(None) if getattr(px[k].index, "tz", None) else pd.to_datetime(px[k].index)
rows = []
bb, last = bottoms_ath(px["BTC"], 0.70)
for b in bb:
    rows.append(describe("BTC", b[0], b[1], b[2], b[3], b[4] if len(b) > 4 else "спад > 70% от върха (механично)"))
b15 = px["BTC"]["2014-09-01":"2015-12-31"]; pk = px["BTC"][:b15.idxmin()]
rows.append(describe("BTC", pk.idxmax(), pk.max(), b15.idxmin(), b15.min(), "отделно: 2015 (данните на Yahoo са от 17.09.2014 — върхът от 11.2013 не е в тях)"))
m20 = px["BTC"]["2020-03-01":"2020-03-31"]; pk = px["BTC"]["2020-01-01":m20.idxmin()]                     # върхът — от 2020 (не от 2017: сигналите около дъното от 2018 не са „фалшиви“ за 2020)
rows.append(describe("BTC", pk.idxmax(), pk.max(), m20.idxmin(), m20.min(), "отделно: март 2020"))
for n in ("S&P 500", "Nasdaq"):
    for b in bottoms_zigzag(px[n]["1976-06-01":]):
        rows.append(describe(n, b[0], b[1], b[2], b[3], b[4] if len(b) > 4 else "спад ≥ 20%, после ръст ≥ 20% (механично)"))
# сигналите изобщо: колко са последвани от дъно (на който и да е от пазарите) до 120 сесии
allb = sorted({pd.Timestamp(r["дъно"]) for r in rows if r["бележка"] != "текущо"})
hits = {}
for n in ("S&P 500", "Nasdaq", "BTC"):
    bs = [pd.Timestamp(r["дъно"]) for r in rows if r["пазар"] == n and r["бележка"] != "текущо"]
    start = px[n].index[0] if n == "BTC" else pd.Timestamp("1976-06-01")
    ss = [s for s in sig if s >= start]
    ok = [s for s in ss if any(0 <= (b - s).days <= 180 or 0 <= (s - b).days <= 180 for b in bs)]
    hits[n] = {"сигнали": len(ss), "до 180 дни от дъно": len(ok), "без дъно наблизо": len(ss) - len(ok)}
# фалшивите сигнали по определението на пакета: влизане в ОКОЛО НУЛАТА / ПАЗАРЪТ ОМЕКВА без последвало дъно на пазара (до 180 дни след влизането);
# „влизане“ — първият ден на режима след друг режим; „задържал се“ — режимът стои ≥ 5 поредни сесии (без еднодневното трептене на EFFR)
entries = {}
for col, nm in (("r20", "W20"), ("r40", "W40"), ("rdec", "от решението")):
    v = R[col].values
    for n in ("S&P 500", "Nasdaq", "BTC"):
        bs = [pd.Timestamp(r["дъно"]) for r in rows if r["пазар"] == n and r["бележка"] != "текущо"]
        start = px[n].index[0] if n == "BTC" else pd.Timestamp("1976-06-01")
        end = R.index[-1] - pd.Timedelta(days=180)                                   # последните 180 дни — без присъда
        for reg_name in ("ОКОЛО НУЛАТА", "ПАЗАРЪТ ОМЕКВА"):
            ent, held = [], []
            for i in range(1, len(v)):
                if v[i] == reg_name and v[i - 1] != reg_name and isinstance(v[i - 1], str) and start <= R.index[i] <= end:
                    ent.append(R.index[i])
                    if i + 5 <= len(v) and all(x == reg_name for x in v[i:i + 5]):
                        held.append(R.index[i])
            ok = lambda L: sum(1 for d in L if any(0 <= (b - d).days <= 180 for b in bs))
            entries.setdefault(nm, {}).setdefault(n, {})[reg_name] = {"влизания": len(ent), "с дъно до 180 дни": ok(ent),
                                                                       "задържали се ≥ 5 сесии": len(held), "от тях с дъно до 180 дни": ok(held)}
json.dump({"rows": rows, "extra": extra, "hits": hits, "entries": entries, "signals": [s.date().isoformat() for s in sig], "btc_last": [str(x) for x in last],
           "R_last": {"date": R.index[-1].date().isoformat(), "S": round(R.S.iloc[-1], 2), "F": R.F.iloc[-1], "Y": R.Y.iloc[-1], "r20": R.r20.iloc[-1], "r40": R.r40.iloc[-1], "rdec": R.rdec.iloc[-1]},
           "n_dec": len(dec), "first_dec": str(dec[0].date())}, open(Z / "result.json", "w"), ensure_ascii=False, indent=1, default=str)
R.to_pickle(Z / "R.pkl")
print(json.dumps({"extra": extra, "hits": hits, "R_last": json.load(open(Z / "result.json"))["R_last"]}, ensure_ascii=False))
for r in rows:
    print(r["пазар"], r["връх"], r["дъно"], r["спад %"], "| S", r["S"], "|", r["W20"], "/", r["W40"], "/", r["от решението"], "| до S≥−0.10:", r["сесии до S ≥ −0.10"], r["S ≥ −0.10 от"] or "", "| фалшиви:", len(r["сигнали преди дъното (фалшиви)"]), "|", r["бележка"][:40])

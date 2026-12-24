"""
Qullamaggie Breakout скенер (06.10.2026) — отделна стратегия, ИЗЦЯЛО МЕХАНИЧЕН (нула AI), независим от CANSLIM/Weinstein и от GLB (собствено теглене на дневни данни,
същият универс като скрийнъра: S&P500 + NDX100 + MidCap400, без малки акции). Не е препоръка — измерване (виж Track Record книгата "qm_breakout").

Правилата му (преразказани; първоизточници: https://qullamaggie.com/my-3-timeless-setups-that-have-made-me-tens-of-millions/ и https://qullamaggie.com/faq/):
  1. Лидери: най-добрите ~1–2% по ръст за 1, 3 и 6 месеца (тук: горните config.QM_LEAD_PCT-перцентилни 10% от нашия универс от ~900, защото 1–2% от ~7000 са 70–140 акции);
  2. голям ръст в последните 1–3 месеца (негово: 30–100%+; тук ≥ config.QM_RUN_MIN, "отпуснатата" конфигурация на реплея);
  3. организирана консолидация ≈ 2 седмици – 2 месеца с higher lows и стягащ се диапазон; цената "сърфира" по растящите 10- и 20-дневна MA; спадащ обем в базата;
  4. пробив с разширение на диапазона — НИВОТО на пробива тук е най-високият High на последните 10 сесии (върхът на флага);
  5. ADR (средното H/L − 1 за 20 сесии, формулата от FAQ) ≥ config.QM_ADR_MIN; стопът (low of the day) не бива да е по-широк от ADR.
Какво НЕ се изчислява от дневните данни и остава на потребителя: входът по върха на отварящия диапазон (1/5/60 минути) и стопът low of the day — брифът дава нивата, не самия вход.

Резултатът на реплея (02.2024–10.2026, 904 тикъра, дневни приближения): няма демонстрирана алфа — виж docs/HISTORY.md и DESIGN.md на проучването.
Чисти функции (compute_features / check_candidate / scan_frames) + мрежа само във fetch_frames. Graceful: провал на партида/тикър се пропуска и се брои в diag.
"""
from __future__ import annotations
import datetime as dt

import numpy as np
import pandas as pd

import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
import config
from src import trade_levels
from src import sessions as _sessions

try:
    import yfinance as yf
except Exception:                                    # pragma: no cover
    yf = None

NOTE_BG = ("Входът е по opening range high в сесията, стопът — low of day; брифът дава нивата, не самия вход. "
           "Отделна стратегия — измерване, не препоръка.")
RANK_BARS = (21, 63, 126)                            # 1, 3 и 6 месеца в търговски дни
MIN_BARS = 130                                       # история за ръста за 6 месеца и за признаците


def params() -> dict:
    return dict(LEAD=config.QM_LEAD_PCT, ADR_MIN=config.QM_ADR_MIN, DV_MIN=config.QM_DOLLAR_VOLUME_MIN, PRICE_MIN=config.QM_PRICE_MIN, RUN_MIN=config.QM_RUN_MIN,
                RUN_LB=config.QM_RUN_LOOKBACK_BARS, PEAK_W=config.QM_PEAK_WINDOW_BARS, BASE_MIN=config.QM_BASE_MIN_BARS, BASE_MAX=config.QM_BASE_MAX_BARS,
                DEPTH_MAX=config.QM_DEPTH_MAX, HL_TOL=config.QM_HIGHER_LOW_TOL, TIGHT=config.QM_TIGHT_MAX, VOL_DRY=config.QM_VOL_DRY, NEAR_ADR=config.QM_NEAR_ADR,
                TRIG_N=config.QM_TRIGGER_BARS)


def compute_features(df: pd.DataFrame) -> dict:
    """Масиви за един тикър от дневни Open/High/Low/Close/Volume (индекс = дата, без NaN)."""
    o, h, l, c, v = (df[k].to_numpy(dtype=float) for k in ("Open", "High", "Low", "Close", "Volume"))
    cs, hs, ls, vs = pd.Series(c), pd.Series(h), pd.Series(l), pd.Series(v)
    return {
        "idx": df.index, "o": o, "h": h, "l": l, "c": c, "v": v, "n": len(df),
        "adr": trade_levels.adr_rolling(hs, ls).to_numpy(),                           # ADR20 в % — trade_levels (едно място, 20.10.2026)
        "s10": cs.rolling(10).mean().to_numpy(), "s20": cs.rolling(20).mean().to_numpy(),
        "v5": vs.rolling(5).mean().to_numpy(), "v50": vs.rolling(50).mean().to_numpy(),
        "dv20": (cs * vs).rolling(20).mean().to_numpy(),
    }


def candidate_or_reason(f: dict, i: int, lead: float, P: dict | None = None) -> tuple[dict | None, str | None]:
    """
    Кандидат ли е тикърът за пробив на следващата сесия, като сигналният бар е i (последният завършен)? Връща речник с числата на картата или None.
    Не гледа бара след i (без заглеждане напред) — ползва се и от реплея върху историята.
    19.12.2026 (пакет 19.12, А4): → (редът, None) или (None, първото условие, което не минава) — за „Отпаднаха от …“; условията са същите. check_candidate връща само реда.
    """
    P = P or params()
    if i < MIN_BARS or i >= f["n"]:
        return None, "кратка история"
    a, c = f["adr"][i], f["c"][i]
    if not (a == a and a >= P["ADR_MIN"]) or c < P["PRICE_MIN"] or not (f["dv20"][i] >= P["DV_MIN"]):
        return None, (f"ADR {a:.2f}% — под нужните {P['ADR_MIN']:g}%" if a == a and a < P["ADR_MIN"] else f"цената ${c:.2f} е под ${P['PRICE_MIN']:g}" if c < P["PRICE_MIN"]
                      else "дневният оборот е под минимума" if a == a else "ADR не се смята (къса история)")
    if not (lead == lead and lead >= P["LEAD"]):                                           # лидер по ръст за 1/3/6 месеца
        return None, f"вече не е сред водещите по ръст за 1 / 3 / 6 месеца ({lead * 100:.0f}-и перцентил, нужен ≥ {P['LEAD'] * 100:.0f}-и)"
    s10, s20 = f["s10"][i], f["s20"][i]
    if not (s10 > f["s10"][i - 5] and f["s20"][i] > f["s20"][i - 5] and s10 > s20):      # растящи 10 и 20 MA
        return None, "SMA10 / SMA20 не растат или SMA10 е под SMA20"
    if not (c >= s20 and c >= 0.98 * s10 and c <= s10 * (1 + 0.75 * a / 100)):             # цената "сърфира" около MA
        return None, ("затвори под SMA10 / SMA20" if c < s10 else "твърде далеч над SMA10 за вход")
    h, l = f["h"], f["l"]
    w0 = i - P["PEAK_W"]
    p = w0 + int(np.argmax(h[w0:i + 1]))
    base = i - p
    if not (P["BASE_MIN"] <= base <= P["BASE_MAX"]):                                       # консолидация ≈ 2 седмици – 2 месеца
        return None, (f"нов връх преди {base} сесии — базата започва отначало" if base < P["BASE_MIN"] else f"базата е {base} сесии (до {P['BASE_MAX']})")
    low_before = l[max(0, p - P["RUN_LB"]):p + 1].min()
    runup = h[p] / low_before - 1
    if not runup >= P["RUN_MIN"]:                                                           # голям ръст преди базата
        return None, f"ръстът преди базата {runup * 100:.0f}% (нужни ≥ {P['RUN_MIN'] * 100:.0f}%)"
    depth = 1 - l[p + 1:i + 1].min() / h[p]
    if not (depth <= P["DEPTH_MAX"] and c >= h[p] * (1 - P["DEPTH_MAX"])):                  # организиран пулбек
        return None, f"дълбочина на базата {depth * 100:.0f}% (до {P['DEPTH_MAX'] * 100:.0f}%)"
    m2, m1 = l[i - 4:i + 1].min(), l[i - 9:i - 4].min()
    if not m2 >= m1 * (1 - P["HL_TOL"]):                                                    # higher lows (последните 5 vs предишните 5)
        return None, "дъната в базата вече не се повишават"
    if base >= 15 and not m1 >= l[i - 14:i - 9].min() * (1 - P["HL_TOL"]):
        return None, "дъната в базата вече не се повишават"
    rng5 = float(np.mean(h[i - 4:i + 1] / l[i - 4:i + 1] - 1))
    tight = rng5 / (a / 100)                                                                # среден дневен диапазон на последните 5 бара спрямо ADR (по-малко = по-стегнато)
    if not tight <= P["TIGHT"]:
        return None, f"базата се разшири (дневният диапазон {tight:.2f}× ADR, до {P['TIGHT']:g}×)"
    vol_ratio = f["v5"][i] / f["v50"][i]
    if not (vol_ratio <= P["VOL_DRY"]):                                                     # спадащ обем в базата
        return None, f"обемът в базата не спада ({vol_ratio:.2f}× средния, до {P['VOL_DRY']:g}×)"
    trig = float(h[i - P["TRIG_N"] + 1:i + 1].max())
    if not (trig / c - 1 <= P["NEAR_ADR"] * a / 100):                                       # близо до нивото на пробива
        return None, f"нивото ${trig:.2f} е {(trig / c - 1) * 100:.1f}% над цената — твърде далеч"
    hi52 = float(h[max(0, i - 251):i + 1].max())                                          # 16.11.2026 (т. 16): контекстът за правилото за лидер (leader_reject)
    return {"peak_vs_52wh_pct": float((h[p] / hi52 - 1) * 100), "ret6m_pct": float((c / f["c"][i - 126] - 1) * 100),
            "close": float(c), "trigger": trig, "adr": float(a), "runup_pct": float(runup * 100), "peak": float(h[p]), "base_days": int(base),
            "depth_pct": float(depth * 100), "tight": float(tight), "vol_ratio": float(vol_ratio), "lead": float(lead),
            "vs_sma10_pct": float((c / s10 - 1) * 100), "vs_sma20_pct": float((c / s20 - 1) * 100),
            "pct_to_trigger": float((trig / c - 1) * 100), "signal_date": pd.Timestamp(f["idx"][i]).date().isoformat()}, None


def check_candidate(f: dict, i: int, lead: float, P: dict | None = None) -> dict | None:
    """Редът на кандидата или None — вж. candidate_or_reason."""
    return candidate_or_reason(f, i, lead, P)[0]


def leader_reject(r: dict) -> str | None:
    """
    16.11.2026 (пакет 16.11, т. 16 — решение на Венци): сетъпът е за лидери, не за отскоци от дъно — кандидатът отпада, ако пикът на базата е повече от
    config.QM_PEAK_MAX_BELOW_52W_PCT % под 52-седмичния връх ИЛИ ръстът за 6 месеца е ≤ config.QM_RET6M_MIN_PCT %. → причината или None. Чиста функция.
    """
    why = []
    pv, r6 = r.get("peak_vs_52wh_pct"), r.get("ret6m_pct")
    if pv is not None and pv < -config.QM_PEAK_MAX_BELOW_52W_PCT:
        why.append(f"пикът {abs(pv):.1f}% под 52-седм. връх")
    if r6 is not None and r6 <= config.QM_RET6M_MIN_PCT:
        why.append(f"6 мес. {r6:+.1f}%")
    return "; ".join(why) or None


def lead_percentiles(frames: dict[str, pd.DataFrame]) -> dict[str, float]:
    """За всеки тикър — най-добрият перцентил (0–1) в универса по ръст за 1, 3 и 6 месеца към ПОСЛЕДНИЯ бар на тикъра."""
    rets = {k: {} for k in RANK_BARS}
    for t, df in frames.items():
        c = df["Close"].to_numpy(dtype=float)
        for k in RANK_BARS:
            if len(c) > k and c[-1 - k] > 0:
                rets[k][t] = c[-1] / c[-1 - k] - 1
    ranks = {k: pd.Series(rets[k]).rank(pct=True) for k in RANK_BARS}
    out = {}
    for t in frames:
        vals = [ranks[k][t] for k in RANK_BARS if t in ranks[k].index]
        if vals:
            out[t] = float(max(vals))
    return out


def card_levels(row: dict) -> dict:
    """
    Нивата на картата от числата на кандидата (чиста функция): очакван стоп (медиана ~0.55×ADR под входа), максимален стоп (1×ADR) и `levels` — вход/стоп за оразмеряване/ADR/етикети за
    картата (trade_levels.kullamagi_levels). БЕЗ размер на позицията (07.10.2026): брой акции, сума и риск в долари вече не се смятат и не се публикуват — размерът е в браузъра на читателя.
    """
    trig, a = row["trigger"], row["adr"]
    exp_stop = trig * (1 - config.QM_EXPECTED_STOP_ADR * a / 100)
    max_stop = trig * (1 - config.QM_MAX_STOP_ADR * a / 100)
    return {"expected_stop": round(exp_stop, 2), "expected_risk_pct": round(config.QM_EXPECTED_STOP_ADR * a, 1),
            "max_stop": round(max_stop, 2), "max_risk_pct": round(config.QM_MAX_STOP_ADR * a, 1),
            "levels": trade_levels.kullamagi_levels(trig, a, stop_adr=config.QM_MAX_STOP_ADR, entry_label="ниво на пробива", expected_adr=config.QM_EXPECTED_STOP_ADR)}


PREV_TICKERS: set[str] = set()             # 19.12.2026 (пакет 19.12, А4): картите на предишния бриф (main ги задава) — за тях се пази причината, когато отпаднат


def scan_frames(frames: dict[str, pd.DataFrame], lead: dict[str, float] | None = None, max_dist_adr: float | None = None) -> tuple[list[dict], dict]:
    """
    Всички кандидати за пробив към ПОСЛЕДНИЯ бар на кадрите, подредени по стягане на базата (най-стегнатите първи). frames: {тикър: дневен DataFrame};
    lead: по подразбиране се смята от кадрите (lead_percentiles). Връща (редове, diag). Редовете носят нивата на картата (card_levels), без име на компания.
    """
    P = params()
    lead = lead if lead is not None else lead_percentiles(frames)
    max_dist = config.QM_MAX_DIST_ADR if max_dist_adr is None else max_dist_adr          # 08.10: нивото най-много толкова ADR над затварянето, иначе картата не се показва и не се записва
    rows, with_hist, leaders = [], 0, 0
    beyond: list[str] = []
    rejects: list[dict] = []                                                              # 16.11.2026 (т. 16): отпаднали по правилото за лидер — ред под картите
    gone: dict[str, str] = {}                                                             # 19.12.2026 (пакет 19.12, А4): картите от предишния бриф, които днес не минават — с причината
    for t, df in frames.items():
        if len(df) < MIN_BARS:
            continue
        with_hist += 1
        L = lead.get(t, float("nan"))
        leaders += int(L == L and L >= P["LEAD"])
        f = compute_features(df)
        r, why = candidate_or_reason(f, f["n"] - 1, L, P)
        if why and t in PREV_TICKERS:
            gone[t] = why
        if r and leader_reject(r):
            rejects.append({"ticker": t, "why": leader_reject(r), "peak_vs_52wh_pct": round(r["peak_vs_52wh_pct"], 1), "ret6m_pct": round(r["ret6m_pct"], 1),
                            "runup_pct": round(r["runup_pct"], 0)})
            continue
        if r:
            dist = round(r["pct_to_trigger"] / r["adr"], 2)                                   # "до нивото: X ADR"
            if dist > max_dist + 1e-9:
                beyond.append(t)
                continue
            rows.append({"ticker": t, **r, "dist_adr": dist, **card_levels(r), "note": NOTE_BG})
    rows.sort(key=lambda r: (r["tight"], -r["lead"], r["ticker"]))
    as_of = max((df.index[-1] for df in frames.values() if len(df)), default=None)
    return rows, {"universe": len(frames), "with_history": with_hist, "leaders": leaders, "candidates": len(rows), "shown": min(len(rows), config.QM_MAX_CARDS),
                  "beyond_adr": len(beyond), "beyond_adr_tickers": sorted(beyond), "max_dist_adr": max_dist,
                  "leader_rejects": sorted(rejects, key=lambda x: x["ticker"]),
                  **({"gone": gone} if gone else {}),
                  "as_of": pd.Timestamp(as_of).date().isoformat() if as_of is not None else None, "lead_pct": config.QM_LEAD_PCT}


# ──────────────────────────────────────────────────────────────────────────
# Мрежа: собствено теглене на дневни данни (като GLB; не зависи от скрийнъра)
# ──────────────────────────────────────────────────────────────────────────
# Цените са такива, каквито ги връща Yahoo при yf.download(..., auto_adjust=False): коригирани за сплитове, НЕ за дивиденти — нивото на пробива е реалната котировка. БЕЗ ръчна корекция за сплитове:
# Yahoo Close/Open/High/Low И Volume са вече ретроактивно коригирани (NVDA 07.06.2024 = 120.89; медианният обем на NVDA, AAPL и AMZN около сплита не скача ×коефициент), а старата `split_adjust` (цените ÷ коефициента, обемът × коефициента)
# ги коригираше втори път. Ефект върху скенера (09.10.2026, РЕАЛНИ данни): акции със сплит или корекция от отделяне в последните ~6 месеца изглеждаха като лидери (CVNA 126-дневен ръст +280% вместо −24%, MLI +80% вместо −10%,
# MIDD +36% вместо +9%) → фалшиви кандидати 15.07, 20.07 и 05.08; пропуснати кандидати — никога. Функцията и колоната "Stock Splits" (actions=True) са махнати; тест: test_qm_split_not_doubled.py.


def drop_incomplete(df: pd.DataFrame, now_utc: dt.datetime | None = None) -> pd.DataFrame:
    """Маха последния ред, ако е днешната (още незавършена) сесия в Ню Йорк — брифът е преди отварянето, но при ръчно пускане по време на сесия барът е частичен."""
    if df.empty:
        return df
    from zoneinfo import ZoneInfo
    ny = (now_utc or dt.datetime.now(dt.timezone.utc)).astimezone(ZoneInfo("America/New_York"))
    last = pd.Timestamp(df.index[-1]).date()
    if last == ny.date() and (ny.hour, ny.minute) < (16, 15):
        return df.iloc[:-1]
    return df


LAST_BAR_DATES: dict = {}                   # fixes-2812 (т. 2): последният бар на всеки тикър в данните на Kullamägi (bar_freshness.universe)


def fetch_frames(universe: list[str], batch_size: int = 100, now_utc: dt.datetime | None = None) -> tuple[dict[str, pd.DataFrame], dict]:
    """Дневни данни за ~1 година за целия универс, на партиди. Връща (кадри, {batches, batches_failed})."""
    frames: dict[str, pd.DataFrame] = {}
    st = {"batches": 0, "batches_failed": 0}
    LAST_BAR_DATES.clear()
    if yf is None:
        return frames, st
    for i in range(0, len(universe), batch_size):
        batch = universe[i:i + batch_size]
        st["batches"] += 1
        try:
            data = yf.download(batch, period="1y", progress=False, auto_adjust=False, group_by="ticker", threads=True)
            data = _sessions.cut_today(data) if data is not None else data         # 20.10.2026: без частичния днешен бар
            if data is None or data.empty:
                raise ValueError("празен резултат")
        except Exception as e:
            st["batches_failed"] += 1
            print(f"[qm_breakout] партида {i // batch_size + 1} не се изтегли: {type(e).__name__}: {e}")
            continue
        for sym in batch:
            try:
                df = (data[sym] if isinstance(data.columns, pd.MultiIndex) else data).dropna(subset=["Close", "High", "Low"])      # един тикър в партида → понякога плоски колони
                df = drop_incomplete(df, now_utc)
                if len(df):
                    LAST_BAR_DATES[sym] = df.index[-1].date().isoformat()          # fixes-2812 (т. 2)
                if len(df) >= MIN_BARS:
                    frames[sym] = df[["Open", "High", "Low", "Close", "Volume"]].dropna()
            except Exception:
                continue
    return frames, st


def scan(universe: list[str] | None = None, now_utc: dt.datetime | None = None) -> tuple[list[dict], dict]:
    """Целият скан: универс → дневни данни → кандидати (всички, подредени по стягане). Graceful: провал → ([], diag с причина)."""
    try:
        if universe is None:
            from src.screener import scan_universe
            universe = scan_universe()                                           # 11.11.2026 (т. 1): без висящите сделки
        frames, st = fetch_frames(universe, now_utc=now_utc)
        rows, diag = scan_frames(frames)
        diag.update(st, universe=len(universe))
        diag["ok"] = bool(frames) and st["batches_failed"] < max(1, st["batches"])
        if diag.get("leader_rejects"):
            print(f"[qm_breakout] отпаднали по правилото за лидер: " + "; ".join(f"{x['ticker']} ({x['why']})" for x in diag["leader_rejects"]))
        print(f"[qm_breakout] универс {len(universe)}, с история {diag['with_history']}, лидери {diag['leaders']}, кандидати {diag['candidates']} "
              f"(показват се {diag['shown']}; над {diag['max_dist_adr']:g}×ADR от нивото, скрити: {diag['beyond_adr']} {diag['beyond_adr_tickers']}), към {diag['as_of']}, неуспешни партиди {st['batches_failed']}/{st['batches']}")
        return rows, diag
    except Exception as e:
        print(f"[qm_breakout] скенерът пропадна: {type(e).__name__}: {e}")
        return [], {"ok": False, "error": f"{type(e).__name__}: {e}", "candidates": 0, "shown": 0}


def nasdaq_trend(closes) -> dict | None:
    """
    03.11.2026 (разходката, т. 11, 2): пазарът по правилото на Kullamägi — QQQ над / под SMA10 и SMA20 по затварянето на последната сесия. Само информация (не е филтър).
    → {date, close, sma10, sma20, above10, above20}; под 20 затваряния → None. Чиста функция.
    """
    c = pd.Series(closes).dropna()
    if len(c) < 20:
        return None
    last, s10, s20 = float(c.iloc[-1]), float(c.iloc[-10:].mean()), float(c.iloc[-20:].mean())
    return {"date": pd.Timestamp(c.index[-1]).date().isoformat(), "close": round(last, 2), "sma10": round(s10, 2), "sma20": round(s20, 2),
            "above10": bool(last > s10), "above20": bool(last > s20)}


def nasdaq_line(t: dict | None) -> str | None:
    """Редът в секцията: „Nasdaq над 10/20 DMA“, „Nasdaq под 10/20 DMA — по неговото правило Kullamägi не би търгувал днес“ или смесеното (без твърдение за правилото). Чиста функция."""
    if not t:
        return None
    if t["above10"] and t["above20"]:
        return "Nasdaq над 10/20 DMA"
    if not t["above10"] and not t["above20"]:
        return "Nasdaq под 10/20 DMA — по неговото правило Kullamägi не би търгувал днес"
    return "Nasdaq над 20 DMA, под 10 DMA" if t["above20"] else "Nasdaq над 10 DMA, под 20 DMA"


def fetch_nasdaq_trend(download=None) -> dict | None:
    """QQQ — дневни затваряния за 3 месеца (auto_adjust=False, без частичния днешен бар) → nasdaq_trend. download(sym) → DataFrame (за тестове). Провал → None (graceful)."""
    try:
        df = _sessions.cut_today((download or (lambda s: yf.download(s, period="3mo", progress=False, auto_adjust=False)))("QQQ"))     # без частичния днешен бар
        if df is None or len(df) == 0:
            return None
        c = df["Close"]
        if isinstance(c, pd.DataFrame):
            c = c.iloc[:, 0]
        return nasdaq_trend(c)
    except Exception as e:
        print(f"[qm_breakout] Nasdaq (QQQ) спрямо 10/20 DMA — не се изтегли: {type(e).__name__}: {e}")
        return None


def qm_marker(row: dict) -> dict:
    """Маркерът QM✓ (за нашите CANSLIM карти и позиции): тикърът е и кандидат за пробив на Qullamaggie. Текст при hover/клик — числата и честен надпис за стратегията."""
    return {"tag": "QM✓", "title": (f"Breakout кандидат (Qullamaggie): ниво ${row['trigger']:.2f} (+{row['pct_to_trigger']:.1f}% над затварянето), ADR {row['adr']:.1f}%, "
                                    f"ръст +{row['runup_pct']:.0f}% преди базата, база {row['base_days']} сесии, очакван стоп ≈ ${row['expected_stop']:.2f}, максимален ${row['max_stop']:.2f}.\n"
                                    f"Отделна стратегия — измерване, не препоръка. Входът е по opening range high в сесията, стопът — low of day.")}


def cards(rows: list[dict], name_lookup=None) -> list[dict]:
    """Най-много config.QM_MAX_CARDS реда (вече подредени по стягане) с име на компания (по желание, graceful)."""
    out = []
    for r in rows[:config.QM_MAX_CARDS]:
        name = r["ticker"]
        if name_lookup:
            try:
                name = name_lookup(r["ticker"]) or r["ticker"]
            except Exception:
                pass
        out.append({**r, "company": name})
    return out

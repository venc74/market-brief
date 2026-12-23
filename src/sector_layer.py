"""
Слой 2: Секторна логика и ротация.
RS Line на всеки секторен ETF спрямо SPY — кои сектори печелят
относителна сила в последните 4 и 12 седмици. Тук са само измеримите данни;
от 30.10.2026 (разходката, т. 7) и секторната карта (sector_board) е от кода —
веригите на Claude (макро събитие → сектор) отпаднаха.
"""
from __future__ import annotations
import datetime as dt
import yfinance as yf

import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
import config
from src import net_utils


def _laggard_persistence(rs) -> tuple[float | None, bool]:
    """
    FIX 2026-08-2x (Short/Stage 4 screener): наивен single-day "chg_4w<0 AND
    chg_12w<0" дава false positives от еднодневен шум — потвърдено на живо
    (ITA/Индустрия both-negative само 1-2 от последните 20 дни, докато
    XLU/TAN устойчиво 16-20/20). Проверява последните
    config.SECTOR_PERSISTENCE_WINDOW_DAYS дни: колко от тях СЪЩО показват
    both-negative (не само днешния ред) — устойчивост, не snapshot.

    Връща (persistence_pct, confirmed_laggard). None ако rs серията е
    твърде къса за пълния прозорец (graceful — не гърми, просто не гейтва).
    """
    window = config.SECTOR_PERSISTENCE_WINDOW_DAYS
    min_needed = window + 63  # всеки тестван ден сам нуждае от 63-дневна RS история назад
    if len(rs) < min_needed:
        return None, False

    # FIX 2026-08-28 (production crash — json.dumps(rotation) в ai_brief.py
    # без default= fallback гръмна "TypeError: Object of type bool is not
    # JSON serializable"): rs.iloc[idx] тук НЕ беше float()-кастнато (за
    # разлика от останалата част на sector_rotation(), която explicit го
    # прави навсякъде другаде) — сравнения върху суров numpy/pandas scalar
    # произвеждат numpy.bool_, не native bool. NumPy 2.x показва
    # numpy.bool_.__class__.__name__ буквално като "bool" (старите версии —
    # "bool_"), затова грешката подвеждащо изглеждаше като нормален Python
    # bool. float() каст тук, same стил като rs_now/rs_4w/rs_12w по-горе.
    both_neg_flags = []
    for lag in range(window):
        idx = -1 - lag
        r_now = float(rs.iloc[idx])
        r_4w = float(rs.iloc[idx - 21])
        r_12w = float(rs.iloc[idx - 63])
        both_neg_flags.append(r_now / r_4w - 1 < 0 and r_now / r_12w - 1 < 0)

    persistence_pct = round(sum(both_neg_flags) / window * 100, 1)
    # Explicit bool() каст — defensive, дори след float()-a по-горе, за да
    # не разчитаме мълчаливо, че sum()/>= винаги връща native bool.
    confirmed_laggard = bool(sum(both_neg_flags) >= config.SECTOR_PERSISTENCE_MIN_DAYS)
    return persistence_pct, confirmed_laggard


# Състоянието на последното извикване на sector_rotation() — main го слага в брифа като предупреждение.
# {"ok": bool, "reason": str, "etfs_total": int, "etfs_ok": int}
LAST_STATUS: dict = {}


def sector_rotation() -> list[dict]:
    """
    FIX 2026-10-03 (пакет 2 т.6): паднал или празен Yahoo (yf.download връща празна таблица или хвърля) вече не сваля
    run-а с KeyError/TypeError — функцията връща [] и записва причината в LAST_STATUS (main.py я показва в брифа).
    Всеки ETF е в собствен try/except: един лош ETF (твърде къса RS история и т.н.) не губи останалите. Празният
    резултат се чете надолу като "няма секторни данни" (leading_sectors([]) = []).
    """
    etfs = {k: v for k, v in config.SECTOR_ETFS.items() if "PROXY" not in k}
    symbols = list(etfs.keys()) + ["SPY"]
    LAST_STATUS.clear()
    LAST_STATUS.update(ok=False, reason="", etfs_total=len(etfs), etfs_ok=0)
    try:
        data = yf.download(symbols, period="6mo", progress=False, auto_adjust=True)["Close"]
        if data is None or len(data) == 0:
            raise ValueError("Yahoo върна празна таблица")
        spy = data["SPY"].dropna()
        if len(spy) < 65:
            raise ValueError(f"SPY има само {len(spy)} реда история (нужни ≥ 65)")
    except Exception as e:
        reason = f"{type(e).__name__}: {e}"
        LAST_STATUS["reason"] = reason
        print(f"[sector] ⚠ секторната ротация не е изчислена — Yahoo данните са недостъпни ({reason})")
        return []

    results = []
    for sym, name in etfs.items():
        try:
            if sym not in data.columns:
                continue
            series = data[sym].dropna()
            if len(series) < 65:
                continue
            rs = (series / spy).dropna()
            rs_now = float(rs.iloc[-1])
            rs_4w = float(rs.iloc[-21])
            rs_12w = float(rs.iloc[-63])
            rs_max_6m = float(rs.max())

            chg_4w = (rs_now / rs_4w - 1) * 100
            chg_12w = (rs_now / rs_12w - 1) * 100
            at_high = rs_now >= rs_max_6m * 0.99
            persistence_pct, confirmed_laggard = _laggard_persistence(rs)

            results.append({
                "etf": sym, "sector": name,
                "rs_chg_4w_pct": round(chg_4w, 2),
                "rs_chg_12w_pct": round(chg_12w, 2),
                "rs_at_6m_high": at_high,
                "abs_chg_4w_pct": round((float(series.iloc[-1]) / float(series.iloc[-21]) - 1) * 100, 2),
                "leading": chg_4w > 0 and chg_12w > 0,
                "laggard_persistence_pct": persistence_pct,
                "confirmed_laggard": confirmed_laggard,
            })
        except Exception as e:
            print(f"[sector] {sym} пропуснат: {type(e).__name__}: {e}")

    results.sort(key=lambda x: x["rs_chg_4w_pct"], reverse=True)
    LAST_STATUS.update(ok=bool(results), etfs_ok=len(results),
                       reason="" if results else "нито един секторен ETF няма достатъчно история",
                       missing=sorted(set(etfs) - {r["etf"] for r in results}))          # 19.10.2026 (т. 12): частичната ротация — видимо
    if not results:
        print(f"[sector] ⚠ секторната ротация е празна — {LAST_STATUS['reason']}")
    return results


# ──────────────────────────────────────────────────────────────────────────
# 30.10.2026 (разходката, т. 7): секторната карта — от кода, без AI
# ──────────────────────────────────────────────────────────────────────────
def rs_word(rs_4w, rs_12w) -> str | None:
    """Думата до RS — същите като при наблюдаваните тикъри (watch_monitor.rs_word): води пазара / набира сила / отслабва / изостава."""
    from src.watch_monitor import rs_word as _w
    return _w(rs_4w, rs_12w)


def word_12w(rs_4w, rs_12w) -> str | None:
    """
    10.12.2026 (пакет 10.12, В11): 4 седм. в мъртвата зона (±RS_WORD_DEAD_ZONE) решават „в крак с пазара“ независимо от 12 седм. — XLK 07.12: RS −0.3 / −10.1 → „в крак с
    пазара“, а за 12 седм. изостава с 10 пункта. → „за 12 седм. изостава“ / „за 12 седм. води“ до думата; извън мъртвата зона на 4 седм. или 12 седм. в нея → None. Думата
    (rs_word) не се сменя — по нея са водещите, изоставащите и проверките. Чиста функция.
    """
    from src.watch_monitor import rs_sign
    if rs_4w is None or rs_12w is None or rs_sign(rs_4w) != 0:
        return None
    s12 = rs_sign(rs_12w)
    return None if s12 == 0 else ("за 12 седм. води" if s12 > 0 else "за 12 седм. изостава")


def lag_12w_only(r: dict) -> bool:
    """10.12.2026 (В11): редът е „в крак с пазара“ за 4 седм., но изостава за 12 седм. (стар бриф без word_12w — по числата)."""
    return r.get("word") == "в крак с пазара" and word_12w(r.get("rs_4w"), r.get("rs_12w")) == "за 12 седм. изостава"


def dividend_note(divs, sym: str, raw, adj, n: int = 5) -> dict | None:
    """
    22.12.2026 (пакет 22.12, Е2): дивидент на sym в последните n сесии (Yahoo „Dividends“) → {"date", "amount", "chg_1d_total_pct", "chg_5d_total_pct", "last_day"};
    движението на страницата е по суровата цена, а сметката с дивидента — само в етикета. Без данни / без дивидент → None. Чиста функция.
    """
    try:
        if divs is None or sym not in getattr(divs, "columns", []):
            return None
        d = divs[sym].dropna()
        d = d[d > 0]
        win = list(raw.dropna().index[-n:])
        hit = [ts for ts in d.index if ts in win]
        if not hit:
            return None
        ts = hit[-1]
        a = adj.dropna()
        return {"date": ts.date().isoformat(), "amount": round(float(d.loc[ts]), 4), "last_day": bool(ts == win[-1]),
                "chg_1d_total_pct": round((float(a.iloc[-1]) / float(a.iloc[-2]) - 1) * 100, 2), "chg_5d_total_pct": _chg_n(a, n)}
    except Exception:
        return None


def div_label(div: dict | None, which: str = "1d") -> str:
    """„ex-дивидент $2.43 на 18.12 — с него +1.48%“ (which: "1d" / "5d"; за деня — само ако дивидентът е последната сесия). Нищо → "". Чиста функция."""
    if not div or (which == "1d" and not div.get("last_day")):
        return ""
    tot = div.get("chg_1d_total_pct" if which == "1d" else "chg_5d_total_pct")
    d = div.get("date") or ""
    return f"ex-дивидент ${div['amount']:.2f} на {d[8:10]}.{d[5:7]}" + (f" — с него {tot:+.2f}%" if isinstance(tot, (int, float)) else "")


def board_rows(data, spy, etfs: dict, lag: int | None = None, raw=None, divs=None) -> list[dict]:
    """
    Затварянията (DataFrame, колона на ETF) и SPY → редове за картата, подредени по сила: RS 4 / 12 седм. (RS линията ETF/SPY — промяна за 21 и 63 сесии, както
    sector_rotation), думата, RS на 6-месечен връх, силата = средното на двете RS и мястото преди `lag` сесии (същата сметка) → rank_change (+ = нагоре). Чиста функция.
    """
    lag = config.SECTOR_BOARD_RANK_LAG if lag is None else lag
    rows = []
    for sym, name in etfs.items():
        try:
            if sym not in data.columns:
                continue
            rs = (data[sym].dropna() / spy).dropna()
            if len(rs) < 64 + lag:
                continue
            chg = lambda i, n: (float(rs.iloc[i]) / float(rs.iloc[i - n]) - 1) * 100
            r4, r12, p4, p12 = chg(-1, 20), chg(-1, 62), chg(-1 - lag, 20), chg(-1 - lag, 62)
            px = (raw[sym] if raw is not None and sym in raw.columns else data[sym]).dropna()   # 22.12.2026 (Е2): денят и седмицата — по суровата цена; RS — по коригираната
            day = round((float(px.iloc[-1]) / float(px.iloc[-2]) - 1) * 100, 2)          # 06.11.2026 (пакет 05–06.11, т. 6): промяната за деня (абсолютна)
            from src import day_fill as _df
            if _df.unchecked(px.index[-1], sym):                                  # 23.12.2026 вечерта (gap-2312): денят след дупка — промяната би обхванала две сесии; 24.12 (gap-2412): освен ако редът е попълнен
                day = None
            wk = round((float(px.iloc[-1]) / float(px.iloc[-6]) - 1) * 100, 2) if len(px) > 5 else None    # 18.11.2026 (спешно, т. 4): за 5 сесии (абсолютна)
            rows.append({"etf": sym, "sector": name, "chg_1d_pct": day, "chg_5d_pct": wk, "rs_4w": round(r4, 2), "rs_12w": round(r12, 2), "word": rs_word(r4, r12),
                         "word_12w": word_12w(round(r4, 2), round(r12, 2)),                                    # 10.12.2026 (В11): „в крак“ за 4 седм., а за 12 — не
                         "strength": round((r4 + r12) / 2, 2), "strength_prev": (p4 + p12) / 2, "rs_at_6m_high": bool(float(rs.iloc[-1]) >= float(rs.max()) * 0.99),          # както sector_rotation (данните са 6 месеца)
                         "rs_4w_prev": round(p4, 2)})                                    # 16.11.2026 (пакет 16.11, т. 6): RS 4 седм. преди `lag` сесии — посоката на преднината
            dv = dividend_note(divs, sym, px, data[sym]) if divs is not None else None     # 23.12.2026 (пакет 23.12, В2): ex-дивидент в деня — до промяната „с него …“
            if dv and dv.get("last_day"):
                rows[-1]["div"] = dv
        except Exception as e:
            print(f"[sector] карта: {sym} пропуснат: {type(e).__name__}: {e}")
    prev_rank = {r["etf"]: k for k, r in enumerate(sorted(rows, key=lambda r: r["strength_prev"], reverse=True), 1)}
    rows.sort(key=lambda r: r["strength"], reverse=True)
    for k, r in enumerate(rows, 1):
        r["rank"] = k
        r["rank_change"] = prev_rank[r["etf"]] - k
        r.pop("strength_prev")
    return rows


def sector_leaders(etf: str, universe_sector: dict, trend: dict, ratings: dict, n: int | None = None, exclude=None) -> list[dict]:
    """
    17.12.2026 (пакет 17.12, Д5): exclude — висящите M&A сделки (spinoff_watch.pending_tickers): целта търгува по цената на сделката, не по сектора — както в скенерите
    (до 17.12 CART — целта на DoorDash — беше сред лидерите на „Потребителски стоки“).
    Лидерите от нашия универс за секторен ETF: същият GICS сектор, над 50DMA и 200DMA, подредени по RS рейтинга (1–99) — с 1 месец, 50DMA и 200DMA от скрийнинга
    (за таблицата под реда на сектора). Чиста функция.
    """
    n = config.SECTOR_BOARD_LEADERS if n is None else n
    trend = trend or {}
    xs = [(t, ratings[t]) for t, sec in (universe_sector or {}).items()
          if config.GICS_SECTOR_ETF.get(sec) == etf and trend.get(t, {}).get("above_50") and trend.get(t, {}).get("above_200") and t in (ratings or {})
          and t not in (exclude or ())]
    return [{"ticker": t, "rs_rating": min(99, r), "chg_1m_pct": trend[t].get("chg_1m_pct"), "above_50": trend[t]["above_50"], "above_200": trend[t]["above_200"]}
            for t, r in sorted(xs, key=lambda x: (-x[1], x[0]))[:n]]


def next_earnings(sym: str, today: dt.date) -> dict:
    """
    Следващият отчет за лидер — tk.calendar (~0.1 с на тикър); минала дата се отхвърля и тогава — get_earnings_dates (както enrich.earnings_info; без recap — той е за
    картите на кандидатите). Реално 30.10: 8 от 33 лидера с календар на току-що минал отчет (ILMN 29.10, TRV 16.10 …) — резервът дава следващия (ILMN 04.02.2027, TRV 20.01.2027).
    {next_earnings, days_to_earnings, earnings_soon} (скоро = до config.EARNINGS_BLACKOUT_DAYS сесии) или {} — провал / няма дата (graceful).
    """
    try:
        tk = yf.Ticker(sym)
        cal = net_utils.fetch_with_timeout(lambda: tk.calendar)
        dates = cal.get("Earnings Date") if isinstance(cal, dict) else None
        days = [d.date() if isinstance(d, dt.datetime) else d for d in (dates or []) if isinstance(d, dt.date)]
        future = sorted(d for d in days if d >= today)
        if not future:
            df = net_utils.fetch_with_timeout(lambda: tk.get_earnings_dates(limit=4))
            future = sorted(d for d in (ts.date() for ts in (df.index if df is not None else [])) if d >= today)
        if not future:
            return {}
        from src import sessions as _sessions
        d = future[0]
        return {"next_earnings": d.isoformat(), "days_to_earnings": (d - today).days, "earnings_soon": _sessions.sessions_in(today, d) <= config.EARNINGS_BLACKOUT_DAYS}
    except Exception as e:
        print(f"[sector] {sym}: календар за отчет неуспешен: {type(e).__name__}: {e}")
        return {}


def mark_leaders(rows: list[dict], rotation: list[dict] | None) -> list[dict]:
    """
    04.11.2026 (четвърти преглед, Н2, вариант (а)): картата показва водещите по is_leader — същото правило като скрийнинга; до 04.11 — по думата „води пазара“ (с мъртва зона ±1).
    Всеки ред получава "leader" (и "confirmed_laggard") от реда на сектора в ротацията; без такъв ред (ротацията не се изтегли) → по думата. SECT✓ и входът на скрийнинга
    (leading_sectors) не се пипат. Реално 02.11: XLU RS +11.05 / +0.98 — „набира сила“ заради мъртвата зона, а е водещ и в скрийнинга. Мутира и връща rows.
    """
    rot = {r.get("etf"): r for r in rotation or [] if isinstance(r, dict)}
    for r in rows:
        src = rot.get(r.get("etf"))
        r["leader"] = is_leader(src) if src else r.get("word") == "води пазара"
        r["confirmed_laggard"] = bool((src or {}).get("confirmed_laggard"))
    return rows


def selloff_text(rows: list[dict], spy_1d: float | None) -> str | None:
    """
    06.11.2026 (пакет 05–06.11, т. 6): при SPY ≤ SECTOR_SELLOFF_SPY_PCT за деня и мнозинство сектори надолу — „широка разпродажба; относително най-слабо засегнати: …“ (трите с най-малък спад). Иначе None.
    Реално, 05.11: SPY −4.41%, 11 от 11 надолу, а изречението казваше „широка ротация извън мега-технологиите“ (RS 4 / 12 седмици не вижда деня). Чиста функция.
    """
    if not isinstance(spy_1d, (int, float)) or spy_1d > config.SECTOR_SELLOFF_SPY_PCT:
        return None
    moved = [r for r in rows if isinstance(r.get("chg_1d_pct"), (int, float))]
    down = [r for r in moved if r["chg_1d_pct"] < 0]
    if not moved or len(down) * 2 <= len(moved):
        return None
    least = sorted(down, key=lambda r: -r["chg_1d_pct"])[:config.SECTOR_SELLOFF_SHOW]
    return (f"широка разпродажба (SPY {spy_1d:+.1f}% за деня, надолу {len(down)} от {len(moved)}); относително най-слабо засегнати: "
            + _lst([f'{r["sector"]} ({r["chg_1d_pct"]:+.1f}%)' for r in least]))


def _lst(xs: list[str]) -> str:
    return ", ".join(xs[:-1]) + " и " + xs[-1] if len(xs) > 1 else (xs[0] if xs else "")


def leaders_trend(rows: list[dict], lag: int | None = None) -> dict | None:
    """
    16.11.2026 (пакет 16.11, т. 6): накъде върви преднината на водещите — RS 4 седм. на първите три водещи (по "leader" / думата) сега срещу преди `lag` сесии ("rs_4w_prev").
    Спад ≥ config.SECTOR_FADE_REL (дял) и ≥ config.SECTOR_FADE_ABS_PP пункта → {"kind": "fade", …, "text"}; иначе None. Реално, данни към 13.11: XLV, XLP, XLY средно
    13.1 → 7.6 (XLV 14.6 → 8.1) — заглавието казваше „широка ротация“ без промяна от 02.11. Ред без "rs_4w_prev" (стар бриф) → None. Чиста функция.
    """
    lag = config.SECTOR_BOARD_RANK_LAG if lag is None else lag
    top = [r for r in rows or [] if r.get("leader", r.get("word") == "води пазара")][:3]
    if not top or any(not isinstance(r.get("rs_4w_prev"), (int, float)) or not isinstance(r.get("rs_4w"), (int, float)) for r in top):
        return None
    now, prev = sum(r["rs_4w"] for r in top) / len(top), sum(r["rs_4w_prev"] for r in top) / len(top)
    d = now - prev
    if not (d <= -config.SECTOR_FADE_ABS_PP and prev > 0 and now <= prev * (1 - config.SECTOR_FADE_REL)):
        return None                                                              # „расте“ не се казва: 24 от 74 сесии (при всяка смяна на водещите) — шум
    each = ", ".join(f'{r["etf"]} {r["rs_4w_prev"]:.1f} → {r["rs_4w"]:.1f}' for r in top)
    return {"kind": "fade", "now": round(now, 1), "prev": round(prev, 1), "lag": lag, "etfs": [r["etf"] for r in top],
            "text": f"преднината на водещите се топи: RS за 4 седм. на първите три — средно {prev:.1f} → {now:.1f} за {lag} сесии ({each})"}


def _chg_n(series, n: int) -> float | None:
    """Промяната в % за n сесии по затварянията (dropna); под n+1 → None."""
    try:
        c = series.dropna()
        return round((float(c.iloc[-1]) / float(c.iloc[-1 - n]) - 1) * 100, 2) if len(c) > n else None
    except Exception:
        return None


def rotation_days(rows: list[dict], spy_1d: float | None, spy_5d: float | None, rsp_5d: float | None = None) -> dict | None:
    """
    18.11.2026 (спешно, т. 4): ротацията по числата за деня и седмицата — средната промяна на водещите (по "leader" / думата) срещу SPY за деня и за 5 сесии, колко сектора
    са над SPY за 5 сесии и RSP (равнопретегленият S&P 500) срещу SPY за 5 сесии. → {"n", "lead_1d", "lead_5d", "spy_1d", "spy_5d", "beat_5d", "total", "rsp_5d",
    "lag_day", "lag_week", "week_ok", "clauses"}; без водещи / без дневните числа → None. Мъртва зона — config.SECTOR_ROTATION_DEADZONE_PP. Чиста функция.
    Реално, 18.11 (към 17.11): 7 водещи средно −1.39% срещу SPY −1.01% за деня (паднаха повече), −1.93% срещу −2.33% за 5 сесии; над SPY за 5 сесии 7 от 11.
    """
    dz = config.SECTOR_ROTATION_DEADZONE_PP
    lead = [r for r in rows or [] if r.get("leader", r.get("word") == "води пазара")]
    d1 = [r["chg_1d_pct"] for r in lead if isinstance(r.get("chg_1d_pct"), (int, float))]
    if not lead or not d1 or not isinstance(spy_1d, (int, float)):
        return None
    d5 = [r["chg_5d_pct"] for r in lead if isinstance(r.get("chg_5d_pct"), (int, float))]
    l1 = sum(d1) / len(d1)
    l5 = sum(d5) / len(d5) if d5 and len(d5) == len(lead) and isinstance(spy_5d, (int, float)) else None
    wk = [r for r in rows if isinstance(r.get("chg_5d_pct"), (int, float))]
    beat = sum(1 for r in wk if isinstance(spy_5d, (int, float)) and r["chg_5d_pct"] > spy_5d)
    out = {"n": len(lead), "lead_1d": round(l1, 2), "lead_5d": None if l5 is None else round(l5, 2), "spy_1d": spy_1d, "spy_5d": spy_5d, "beat_5d": beat, "total": len(wk),
           "rsp_5d": rsp_5d, "lag_day": l1 < spy_1d - dz, "lag_week": l5 is not None and l5 < spy_5d - dz, "clauses": []}
    out["week_ok"] = (l5 is not None and not out["lag_week"] and beat * 2 > len(wk)
                      and (not isinstance(rsp_5d, (int, float)) or rsp_5d >= spy_5d - dz))
    verb = lambda x: "паднаха повече от SPY" if x < 0 else "изостанаха от SPY"
    if out["lag_day"]:
        out["clauses"].append(f"днес водещите ({len(lead)}) средно {l1:+.1f}% срещу SPY {spy_1d:+.1f}% — {verb(l1)}")
    if out["lag_week"]:
        out["clauses"].append(f"за 5 сесии водещите средно {l5:+.1f}% срещу SPY {spy_5d:+.1f}% — {verb(l5)}")
    return out


def rotation_basis(rows: list[dict]) -> str | None:
    """
    19.12.2026 (пакет 19.12, Г1): накъде е ротацията — поотделно за 4 и за 12 седм. (групата с поне 2 от първите 3 по RS за периода, само с RS над 0; config.SECTOR_GROUPS), с тикърите и
    числата. До 19.12 — по реда на таблицата (сборът от двата периода): 18.12 „отбранителна ротация“ при водещи XLRE, XLC, XLI — вярно само за 12 седм. (XLP, XLV, XLU).
    Еднаква посока → „… (и за 4, и за 12 седм.)“; различна → „за 12 седм. — …; за 4 седм. — …“; без посока и на двата → None. Чиста функция.
    """
    def one(k):
        top = sorted((r for r in rows if isinstance(r.get(k), (int, float)) and r[k] > 0), key=lambda r: -r[k])[:3]
        g = next((m for m, etfs in config.SECTOR_GROUPS.items() if sum(r["etf"] in etfs for r in top) >= 2), None)
        if not g:
            return g, ", ".join(f"{r['etf']} {r[k]:+.1f}" for r in top)
        inn = [r for r in top if r["etf"] in config.SECTOR_GROUPS[g]]                  # 22.12.2026 (Е4): в скобите — само групата; извън нея — с вида си
        out = [r for r in top if r["etf"] not in config.SECTOR_GROUPS[g]]
        return g, ", ".join(f"{r['etf']} {r[k]:+.1f}" for r in inn) + "".join(
            f"; сред първите три и {r['etf']} {r[k]:+.1f} — {(config.SECTOR_KIND or {}).get(r['etf'], 'друг вид')}" for r in out)
    if not any(isinstance(r.get("rs_4w"), (int, float)) or isinstance(r.get("rs_12w"), (int, float)) for r in rows):      # стар ред без числа — по подредбата, както до 19.12
        return next((m for m, etfs in config.SECTOR_GROUPS.items() if len({r["etf"] for r in rows[:3]} & set(etfs)) >= 2), None)
    (g4, t4), (g12, t12) = one("rs_4w"), one("rs_12w")
    if not g4 and not g12:
        return None
    if g4 == g12:
        return f"{g4} (и за 4, и за 12 седм.)"
    side = lambda n, g, t: f"за {n} седм. — {g or 'без ясна посока'}" + (f" ({t})" if t else "")
    return f"{side(12, g12, t12)}; {side(4, g4, t4)}"


def board_summary(rows: list[dict], spy_1d: float | None = None, spy_5d: float | None = None, rsp_5d: float | None = None) -> str:
    """
    Едно изречение от кода над таблицата: кои водят (думата „води пазара“), кои изостават („изостава“) и какво значи — групата с поне 2 от първите 3 (config.SECTOR_GROUPS);
    иначе „смесена картина“. Чиста функция.
    03.11.2026 (поправки след брифа, т. 2): ≥ config.SECTOR_BROAD_MIN_LEADERS сектора „води пазара“ и XLK или XLC „изостава“ → config.SECTOR_BROAD_TEXT (широка ротация извън
    мега-технологиите; RS е спрямо SPY, претеглен по капитализация) — преди правилото за първите три (на 03.11 водеха 7 от 11 и то даваше „отбранителна ротация“). Над 3 водещи
    → „Водят 7 от 11 (първите три: …)“ — до 03.11 се изреждаха само първите три без броя.
    04.11.2026 (Н2, вариант (а)): „водят“ — по "leader" (mark_leaders → is_leader); ред без полето (стар бриф) — по думата.
    """
    if not rows:
        return ""
    lead_all = [r["sector"] for r in rows if r.get("leader", r.get("word") == "води пазара")]
    lead = lead_all[:3]
    lag = [r["sector"] for r in reversed(rows) if r.get("word") == "изостава"][:3]
    # 10.12.2026 (пакет 10.12, В11): изоставащите само за 12 седм. (4 седм. — в мъртвата зона) не изчезват от изречението; мега-технологиите сред тях пазят „широката
    # ротация“ — 07.12 XLK −0.3 / −10.1 обърна смисъла в „отбранителна ротация“ за един ден (06.12 и 08.12 — „широка“), без промяна в картината за 12 седм.
    lag12 = sorted((r for r in rows if lag_12w_only(r)), key=lambda r: r["rs_12w"])[:3]
    mega_lag4 = any(r.get("etf") in config.SECTOR_MEGA_TECH_ETFS and r.get("word") == "изостава" for r in rows)
    mega_lag12 = any(r.get("etf") in config.SECTOR_MEGA_TECH_ETFS and lag_12w_only(r) for r in rows)
    broad = len(lead_all) >= config.SECTOR_BROAD_MIN_LEADERS and (mega_lag4 or mega_lag12)
    rd = rotation_days(rows, spy_1d, spy_5d, rsp_5d) if spy_5d is not None else None     # 18.11.2026 (спешно, т. 4): денят и седмицата; стар вход без 5 сесии — както досега
    if broad and rd and not rd["week_ok"]:                                       # по RS 4 седм. — широка, но последната седмица не я потвърждава
        why = [f"над SPY са {rd['beat_5d']} от {rd['total']} сектора"]
        if rd["lead_5d"] is not None:
            why.append(f"водещите средно {rd['lead_5d']:+.1f}% срещу SPY {rd['spy_5d']:+.1f}%")
        if isinstance(rsp_5d, (int, float)):
            why.append(f"RSP {rsp_5d:+.1f}%")
        broad_text = (f"по RS за {'4' if mega_lag4 else '12'} седм. — широка ротация извън мега-технологиите, но за 5 сесии не се потвърждава ("
                      + ", ".join(why) + ")")
    else:
        broad_text = config.SECTOR_BROAD_TEXT
    meaning = selloff_text(rows, spy_1d) or (broad_text if broad else rotation_basis(rows) or "смесена картина — няма ясна посока на ротацията")
    lagc = [c for c in (rd or {}).get("clauses") or [] if not ("за 5 сесии" in c and "не се потвърждава" in broad_text and broad)]
    if lagc:
        meaning += "; " + "; ".join(lagc)
    lst = _lst
    head = (f"Водят {len(lead_all)} от {len(rows)} (първите три: {lst(lead)})" if len(lead_all) > 3 else f"Водят {lst(lead)}") if lead else "Нито един сектор не води и на двата периода"
    parts = [head, f"изостават {lst(lag)}" if lag else "нито един не изостава и на двата"]
    if lag12:                                                                    # 10.12.2026 (В11)
        parts[1] += (f"; само за 12 седм. изостава{'т' if len(lag12) > 1 else ''} " + lst([f"{r['sector']} ({r['rs_12w']:+.1f})" for r in lag12])
                     + " (за 4 седм. — в крак с пазара)")
    tr = leaders_trend(rows)                                                     # 16.11.2026 (т. 6): посоката на преднината — от числата
    return f"{parts[0]}; {parts[1]} — {meaning}" + (f"; {tr['text']}" if tr else "") + "."


def sector_board(download=None, universe_sector: dict | None = None, trend: dict | None = None, ratings: dict | None = None,
                 earnings_fn=None, today: dt.date | None = None, rotation: list[dict] | None = None, exclude=None, download_raw=None) -> dict:
    """
    30.10.2026 (т. 7): {"sectors": [...редове + leaders], "subsectors": [...], "top_sub": 5, "bottom_sub": 3, "summary", "as_of"} — едно теглене (11-те секторни ETF-а,
    подсекторите и SPY, 6 месеца). Лидерите — от последния скрийнинг (screener.LAST_UNIVERSE_SECTOR / LAST_TREND / rs_ratings), подадени отвън; следващият отчет — next_earnings
    (earnings_fn(sym, today) за тестове). Провал → {} (graceful).
    """
    etfs = {e: config.SECTOR_ETFS.get(e, e) for e in config.SECTOR_BOARD_ETFS}
    subs = dict(config.SUBSECTOR_ETFS)
    divs = None
    try:
        from src import sessions as _sessions
        # 22.12.2026 (пакет 22.12, Е2): едно теглене — „Adj Close“ (с дивидентите) за RS, „Close“ (суровата цена) за деня и седмицата; до 22.12 всичко беше
        # коригирано и на 18.12 (ex-дивидент на SPY) картата и макрото казваха SPY +1.48%, а груповото движение — +1.15% (суровата цена)
        if download is None:
            def fetch(syms):
                d = yf.download(syms, period="6mo", progress=False, auto_adjust=False, actions=True)
                return d["Adj Close"], d["Close"], (d["Dividends"] if "Dividends" in d.columns.get_level_values(0) else None)
        else:
            fetch = lambda syms: (download(syms), (download_raw or download)(syms), None)
        adj, raw, divs = fetch(list(etfs) + list(subs) + ["SPY"])
        data, rawd = _sessions.cut_today(adj), _sessions.cut_today(raw)                   # без днешния частичен бар (сутрин няма такъв — повторен run в сесията)
        spy = data["SPY"].dropna()
        spy_raw = rawd["SPY"].dropna() if "SPY" in rawd.columns else spy
        sectors, subsectors = mark_leaders(board_rows(data, spy, etfs, raw=rawd, divs=divs), rotation), board_rows(data, spy, subs, raw=rawd)      # 04.11.2026 (Н2): водещите по is_leader
    except Exception as e:
        print(f"[sector] секторната карта не е изчислена: {type(e).__name__}: {e}")
        return {}
    today = today or dt.date.today()
    for r in sectors:
        r["leaders"] = sector_leaders(r["etf"], universe_sector or {}, trend or {}, ratings or {}, exclude=exclude)       # 17.12.2026 (Д5): без висящите сделки
        for l in r["leaders"]:
            l.update((earnings_fn or next_earnings)(l["ticker"], today) or {})
    spy_1d = round((float(spy_raw.iloc[-1]) / float(spy_raw.iloc[-2]) - 1) * 100, 2) if len(spy_raw) > 1 else None      # 06.11.2026 (т. 6); 22.12 (Е2): по цената
    from src import day_fill as _df
    if len(spy_raw) and _df.unchecked(spy_raw.index[-1], "SPY"):                 # 23.12.2026 вечерта (gap-2312); 24.12 (gap-2412): по тикър
        spy_1d = None
    spy_5d = _chg_n(spy_raw, 5)                                                  # 18.11.2026 (спешно, т. 4): седмицата — за заглавието
    spy_div = dividend_note(divs, "SPY", spy_raw, spy)                           # 22.12.2026 (Е2): дивидент в последните 5 сесии → етикет със сметката с него
    try:                                                                         # 18.11.2026 (т. 4): RSP (равнопретегленият S&P 500) — отделно; провал → без него
        from src import sessions as _sessions
        r = _sessions.cut_today(fetch(["RSP"])[1])
        rsp_5d = _chg_n(r["RSP"] if hasattr(r, "columns") and "RSP" in r.columns else r, 5)
    except Exception as e:
        print(f"[sector] RSP за седмицата не се изтегли: {type(e).__name__}: {e}")
        rsp_5d = None
    return {"sectors": sectors, "subsectors": subsectors, "summary": board_summary(sectors, spy_1d, spy_5d, rsp_5d), "as_of": spy.index[-1].date().isoformat(), "spy_1d_pct": spy_1d,
            **({"spy_div": spy_div} if spy_div else {}),
            "spy_5d_pct": spy_5d, "rsp_5d_pct": rsp_5d, "rotation_days": rotation_days(sectors, spy_1d, spy_5d, rsp_5d),
            "top_sub": subsectors[:config.SECTOR_BOARD_SUB_TOP], "bottom_sub": subsectors[-config.SECTOR_BOARD_SUB_BOTTOM:][::-1] if len(subsectors) > config.SECTOR_BOARD_SUB_TOP else []}


def market_day(board: dict | None, download=None, missed: list | None = None) -> dict:
    """
    06.11.2026 (пакет 05–06.11, т. 8): денят на пазара от кода — за макро разказа и за проверката на думите му: {"as_of", "indexes": {SPY, RSP, IWM, QQQ: {"chg_1d_pct", "from_high_pct"}}, "sectors": [{etf, sector,
    chg_1d_pct}], "down", "total", "selloff"}. Секторите — от картата (без второ теглене); индексите — 1 година затваряния (спад от 52-седмичния връх). Реално, 05.11: SPY −4.41%, RSP −2.89%, IWM −4.59%, 11 от 11 сектора
    надолу, а разказът твърдеше „концентрирана в mega-cap tech, а не системна“. Провал на индексите → без тях; без карта и без индекси → {} (graceful).
    """
    rows = [r for r in (board or {}).get("sectors") or [] if isinstance(r.get("chg_1d_pct"), (int, float))]
    out = {"as_of": (board or {}).get("as_of"), "indexes": {}, "sectors": [{"etf": r["etf"], "sector": r["sector"], "chg_1d_pct": r["chg_1d_pct"]} for r in sorted(rows, key=lambda r: r["chg_1d_pct"])],
           "down": sum(1 for r in rows if r["chg_1d_pct"] < 0), "total": len(rows), "selloff": bool(selloff_text(rows, (board or {}).get("spy_1d_pct")))}
    try:
        from src import sessions as _sessions
        syms = list(config.MARKET_DAY_INDEXES)
        # 22.12.2026 (пакет 22.12, Е2): по суровата цена (до 22.12 — коригираната: SPY 18.12 „+1.48%“ при +1.15% по цената); дивидентът — етикет (div)
        divs = adjd = None
        if download is None:
            d0 = yf.download(syms, period="1y", progress=False, auto_adjust=False, actions=True)
            raw0, adjd = d0["Close"], _sessions.cut_today(d0["Adj Close"])
            divs = d0["Dividends"] if "Dividends" in d0.columns.get_level_values(0) else None
        else:
            raw0 = download(syms)
        data = _sessions.cut_today(raw0)
        for s in syms:
            c = data[s].dropna() if s in data.columns else None
            if c is not None:
                from src import bar_assembly as _ba
                c = _ba.patch_close(c, s)                                       # 17.12.2026 (А5): + сглобеният от 5-мин. бар
                if c.attrs.get("assembled"):
                    out.setdefault("assembled", {})[s] = list(c.attrs["assembled"])
                    out["sectors_as_of"] = out.get("sectors_as_of") or out.get("as_of")
                    out["as_of"] = max(out.get("as_of") or "", c.attrs["assembled"][-1])
            if c is None or len(c) < 2:
                continue
            out["indexes"][s] = {"chg_1d_pct": round((float(c.iloc[-1]) / float(c.iloc[-2]) - 1) * 100, 2), "from_high_pct": round((float(c.iloc[-1]) / float(c.max()) - 1) * 100, 2)}
            from src import day_fill as _df
            if _df.unchecked(c.index[-1], s):                                    # 23.12.2026 вечерта (gap-2312): денят след дупка — „не е проверен“, без число; 24.12 (gap-2412): по тикър
                out["indexes"][s] = {**out["indexes"][s], "chg_1d_pct": None, "unchecked": _df.unchecked(c.index[-1], s)}
            dv = dividend_note(divs, s, c, adjd[s]) if adjd is not None and s in adjd.columns and not c.attrs.get("assembled") else None
            if dv and dv.get("last_day"):
                out["indexes"][s]["div"] = dv                                   # 22.12.2026 (Е2): ex-дивидент днес — „с него +1.48%“ в етикета
            for m in missed or []:                                              # 17.12.2026 (пакет 17.12, А6): пропуснатата сесия (брифът след нея нямаше бара)
                ix = [i for i, x in enumerate(c.index) if x.date().isoformat() == m]
                if ix and ix[0] >= 1:
                    row = next((x for x in out.setdefault("missed", []) if x["date"] == m), None) or {"date": m, "indexes": {}}
                    if row not in out["missed"]:
                        out["missed"].append(row)
                    row["indexes"][s] = round((float(c.iloc[ix[0]]) / float(c.iloc[ix[0] - 1]) - 1) * 100, 2)
        out["as_of"] = out["as_of"] or data.index[-1].date().isoformat()
    except Exception as e:
        print(f"[sector] денят на пазара: индексите не се изтеглиха: {type(e).__name__}: {e}")
    return out if (out["indexes"] or rows) else {}


def board_context(board: dict | None) -> list[dict]:
    """30.10.2026 (т. 7): секторите по кода за текста на картите (вместо веригите на AI) — водещите и набиращите сила: [{etf, sector, rs_4w, rs_12w, word}]."""
    return [{k: r.get(k) for k in ("etf", "sector", "rs_4w", "rs_12w", "word")} for r in (board or {}).get("sectors") or [] if r.get("word") in ("води пазара", "набира сила")]


def is_leader(row: dict) -> bool:
    """
    21.10.2026 (етап 4): ЕДНОТО правило за „водещ сектор“ — RS > 0 и на 4, и на 12 седмици, или RS на 6-месечен връх, И да НЕ е потвърдено изоставащ
    (confirmed_laggard — both-negative в поне SECTOR_PERSISTENCE_MIN_DAYS от последните SECTOR_PERSISTENCE_WINDOW_DAYS дни). Реално на 21.10: XLP (75%) и XLY (80%) бяха „водещи“
    по снимката на деня, а текстът им ги наричаше потвърдено изоставащи. Ползват го leading_sectors (подредба и SECT✓), картата и промптът.
    """
    return bool((row.get("leading") or row.get("rs_at_6m_high") is True) and not row.get("confirmed_laggard"))


def leading_sectors(rotation: list[dict], top_n: int | None = None) -> list[dict]:
    """Секторите с положителна RS динамика — входът за скрининга (Слой 3). 21.10.2026: по is_leader (без потвърдено изоставащите)."""
    # 17.12.2026 (пакет 17.12, Б3): ВСИЧКИ по is_leader — както секторната карта (mark_leaders). До 17.12 — първите 6 по реда на ротацията (и „първите 3“ без водещ):
    # етикетът мигаше при смяна на мястото (XLI 6-и → 7-и: GWW / EXPD губят SECT✓ на 15.12; XLY 7-и → 6-и: HAS / ABNB го получават), а картата казваше „водещ“ и за двата.
    # По 131 брифа: ден без водещ сектор няма (резервата не е сработвала); SECT✓ се мени при 95 от 1304 карти (всички — от „не“ на „да“).
    leaders = [s for s in rotation or [] if is_leader(s)]
    return leaders[:top_n] if top_n else leaders


def etf_matches(row: dict, etf: str) -> bool:
    """Пакет 2 т.1: кандидатът е в сектора/индустрията на този ETF (config.SECTOR_ETF_YAHOO, точно, без регистър)."""
    rule = config.SECTOR_ETF_YAHOO.get(etf) or {}
    sector, industry = str(row.get("sector") or "").lower(), str(row.get("industry") or "").lower()
    return (bool(sector) and sector in [x.lower() for x in rule.get("sector", [])]) or \
           (bool(industry) and industry in [x.lower() for x in rule.get("industry", [])])


def sector_etf(row: dict, universe_sector: dict | None = None) -> str | None:
    """
    19.12.2026 (пакет 19.12, А3): ЕДИН сектор за тикъра — един от 11-те секторни ETF-а. Източникът е секторната карта: GICS от таблиците на индексите (screener.LAST_UNIVERSE_SECTOR
    → config.GICS_SECTOR_ETF); без GICS (15 от 918 — само в Nasdaq-100) — секторът на Yahoo. На 18.12 CPAY беше XLF в картата и „Технологии (XLK)“ в „Тренд без ръст“
    (Yahoo: Technology); GRMN — XLY / XLK. Вече записаният sector_etf на картата — с предимство. Чиста функция; непознат → None.
    """
    row = row or {}
    if row.get("sector_etf"):
        return row["sector_etf"]
    if universe_sector is None:
        from src import screener
        universe_sector = screener.LAST_UNIVERSE_SECTOR
    etf = config.GICS_SECTOR_ETF.get((universe_sector or {}).get(row.get("ticker")))
    return etf or next((e for e in config.GICS_SECTOR_ETF.values() if etf_matches({"sector": row.get("sector")}, e)), None)


def sector_label(etf: str | None) -> str | None:
    """„Финанси (XLF)“; без ETF → None."""
    return f"{config.SECTOR_ETFS.get(etf, etf)} ({etf})" if etf else None


def tailwind_leaders(row: dict, leaders: list[dict]) -> list[dict]:
    """
    Водещият сектор на кандидата (от leading_sectors) — [] ако секторът му не води. Не филтрира. 19.12.2026 (пакет 19.12, А3): само 11-те сектора, по sector_etf — едно правило с
    картата (is_leader); до 19.12 и подсекторите (REGN 18.12: „Водещ сектор: Биотех (XBI)“, а XLV не води).
    """
    etf = sector_etf(row)
    return [l for l in leaders if etf and l.get("etf") == etf]


def tailwind_marker(matched: list[dict]) -> dict | None:
    """Маркер SECT✓ за картата: кои водещи сектори и с каква относителна сила."""
    if not matched:
        return None
    def one(m):                                                                   # 19.12.2026 (А3): и двата хоризонта — по тях е правилото (is_leader), не само 4 седмици
        rs = [f"{m[k]:+.1f}% за {w} седм." for k, w in (("rs_chg_4w_pct", 4), ("rs_chg_12w_pct", 12)) if isinstance(m.get(k), (int, float))]
        return f"{m.get('sector')} ({m.get('etf')}" + (", RS " + " и ".join(rs) if rs else "") + (", RS на 6-месечен връх" if m.get("rs_at_6m_high") else "") + ")"
    return {"tag": "SECT✓", "title": "Водещ сектор: " + "; ".join(one(m) for m in matched)}


# 17.11.2026 (пакет 1, т. 2е): laggard_sectors() (входът на short скрийнъра) — махната заедно с него.


if __name__ == "__main__":
    import json
    rot = sector_rotation()
    print(json.dumps({"rotation": rot, "leaders": leading_sectors(rot)},
                     indent=2, ensure_ascii=False, default=str))

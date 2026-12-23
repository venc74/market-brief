"""
22.12.2026 (пакет 22.12, Ж — решение на Венци след проверката назад): НЕУТРАЛНА плочка най-горе в „Крипто“ — само числа:
  • BTC: цената и промяната за 24 ч (Yahoo BTC-USD, часови бари);
  • лихвата на Fed: целевият диапазон (FRED DFEDTARL / DFEDTARU) и ефективната (FRED EFFR);
  • 2-годишната доходност (FRED DGS2);
  • разликата „ефективна − 2-годишна“ (същата като в проверката, tools/money_price) и кой я мести за config.MONEY_TILE_WINDOW_SESSIONS сесии с данни за двете;
  • (решение 22.12) седмичното затваряне на BTC (неделя UTC) над / под 30-седмичната средна и наклонът ѝ за 4 седмици (растяща / равна / падаща).
Главната — три кратки реда без източници и дати (дата само при остаряла стойност); одитът — с източниците, сериите, датите и стойността на средната.
Без цвят, без режим, без „следи за …“: режимите по тази разлика не минаха проверката (22.12) — едно изречение в „какво измерва“ (config.MONEY_TILE_CHECK_TEXT).
Всяко число — с източника и датата си. Провал на източник → редът казва „не се изтегли“, останалите остават. build() е чиста функция; мрежата — само в collect().
"""
from __future__ import annotations

import datetime as dt

import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
import config


def _dm(d: str) -> str:
    return f"{d[8:10]}.{d[5:7]}"


def _berlin(t_utc: str) -> str:
    """„2026-12-22T19:00Z“ → „22.12 20:00 Берлин“."""
    from zoneinfo import ZoneInfo
    t = dt.datetime.fromisoformat(t_utc.replace("Z", "+00:00")).astimezone(ZoneInfo("Europe/Berlin"))
    return f"{t:%d.%m %H:%M} Берлин"


def _pct(v: float) -> str:
    return f"{v:.2f}%"


def _pp(v: float) -> str:
    s = f"{v:+.2f}".replace("-", "−")
    return "0.00" if s in ("+0.00", "−0.00") else s


def btc_change(bars: list | None) -> dict:
    """
    bars — [(ISO време UTC, Close)] от часовите бари (възходящо). → {"price", "time_utc", "chg24_pct", "base_time_utc"}: последната цена и промяната спрямо бара
    отпреди ≥ 24 ч (най-късният с време ≤ последното − 24 ч); без такъв бар → без промяна. Празно → {}. Чиста функция.
    """
    pts = [(dt.datetime.fromisoformat(t.replace("Z", "+00:00")), float(c)) for t, c in (bars or []) if c is not None and c == c]
    if not pts:
        return {}
    t_last, p_last = pts[-1]
    out = {"price": p_last, "time_utc": t_last.strftime("%Y-%m-%dT%H:%MZ")}
    base = [(t, c) for t, c in pts if t <= t_last - dt.timedelta(hours=24)]
    if base and base[-1][1] > 0:
        out["chg24_pct"] = round((p_last / base[-1][1] - 1) * 100, 2)
        out["base_time_utc"] = base[-1][0].strftime("%Y-%m-%dT%H:%MZ")
    return out


def spread(effr: list | None, dgs2: list | None, window: int | None = None) -> dict:
    """
    effr, dgs2 — [(дата, %)] (FRED). Разликата „ефективна − 2-годишна“ на последната обща дата и промяната ѝ за window сесии с данни и за двете.
    → {"date", "effr", "dgs2", "value", "window", "base_date", "d_effr", "d_dgs2", "d_value", "mover"} (mover — "fed" / "2y" / "both" / "flat"); без обща дата → {}.
    „Кой я мести“: по-голямата по абсолютна стойност промяна; и двете под config.MONEY_TILE_MOVE_MIN_PP → "flat"; разлика между тях под прага → "both". Чиста функция.
    """
    window = window or config.MONEY_TILE_WINDOW_SESSIONS
    f, y = dict(effr or []), dict(dgs2 or [])
    common = sorted(set(f) & set(y))
    if not common:
        return {}
    d = common[-1]
    out = {"date": d, "effr": f[d], "dgs2": y[d], "value": round(f[d] - y[d], 2), "window": window}
    if len(common) > window:
        b = common[-1 - window]
        df_, dy = round(f[d] - f[b], 2), round(y[d] - y[b], 2)
        m = config.MONEY_TILE_MOVE_MIN_PP
        mover = ("flat" if abs(df_) < m and abs(dy) < m else "both" if abs(abs(df_) - abs(dy)) < m else "fed" if abs(df_) > abs(dy) else "2y")
        out.update({"base_date": b, "d_effr": df_, "d_dgs2": dy, "d_value": round(df_ - dy, 2), "mover": mover})
    return out


def btc_weekly(daily: list | None, today: dt.date | None = None) -> dict:
    """
    22.12.2026 (решение на Венци): 30-седмичната средна на BTC — по седмичните затваряния (неделя UTC: дневният бар на Yahoo с дата неделя, приключила преди today).
    → {"week_date", "week_close", "sma", "sma_ago", "slope_pct", "slope": "rising" | "flat" | "falling", "pos": "above" | "below" | "at", "expected_date"};
    под 30 + 4 седмични затваряния → {}. „Равна“ — промяна на средната за 4 седмици под ±config.MONEY_TILE_SMA_FLAT_PCT %. Само факт. Чиста функция.
    """
    today = today or dt.datetime.now(dt.timezone.utc).date()
    n, k = config.MONEY_TILE_SMA_WEEKS, config.MONEY_TILE_SMA_SLOPE_WEEKS
    wk = [(d, float(c)) for d, c in (daily or []) if c is not None and c == c and dt.date.fromisoformat(d[:10]).weekday() == 6 and dt.date.fromisoformat(d[:10]) < today]
    if len(wk) < n + k:
        return {}
    closes = [c for _, c in wk]
    sma, ago = sum(closes[-n:]) / n, sum(closes[-n - k:-k]) / n
    pct = (sma / ago - 1) * 100
    slope = "flat" if abs(pct) < config.MONEY_TILE_SMA_FLAT_PCT else "rising" if pct > 0 else "falling"
    last = wk[-1]
    expected = today - dt.timedelta(days=(today.weekday() + 1) % 7 or 7)
    return {"week_date": last[0][:10], "week_close": last[1], "sma": sma, "sma_ago": ago, "slope_pct": round(pct, 2), "slope": slope,
            "pos": "above" if last[1] > sma else "below" if last[1] < sma else "at", "expected_date": expected.isoformat()}


_POS = {"above": "над", "below": "под", "at": "на"}
_SLOPE = {"rising": "растяща", "flat": "равна", "falling": "падаща"}
_WHO_MAIN = {"fed": "мести я Фед", "2y": "мести я 2-годишната", "both": "местят я и двете", "flat": "почти без промяна"}


def build(btc: dict | None, rates: dict | None, window: int | None = None, weekly: dict | None = None,
          now_utc: dt.datetime | None = None, today: dt.date | None = None) -> dict:
    """
    btc — btc_change(); rates — {"effr", "dgs2", "lower", "upper": [(дата, %)]} (FRED); weekly — btc_weekly(). → {"lines" (одитът — с източниците и датите),
    "main_lines" (главната — без източници и дати; дата само при остаряла стойност), "btc", "weekly", "spread", "target", "missing", "stale"}.
    Остаряло: BTC — последният часови бар е по-стар от config.MONEY_TILE_BTC_STALE_HOURS; FRED — над config.FRED_DAILY_MAX_LAG_SESSIONS сесии преди today
    (както другите дневни серии на FRED); седмичното — затварянето не е от последната неделя. Липсващ източник → „не се изтегли“; всичко липсва → {"hide"}. Чиста функция.
    """
    from src.sessions import sessions_between
    now_utc = now_utc or dt.datetime.now(dt.timezone.utc)
    today = today or now_utc.date()
    rates, weekly = rates or {}, weekly or {}
    lines, main, missing, stale = [], [], [], []
    old_fred = lambda d: sessions_between(dt.date.fromisoformat(d), today) > config.FRED_DAILY_MAX_LAG_SESSIONS
    at = lambda d: f" (към {_dm(d)})"
    # BTC
    if btc and btc.get("price"):
        t = btc["time_utc"]
        ch = f" · за 24 ч {btc['chg24_pct']:+.1f}%".replace("-", "−") if btc.get("chg24_pct") is not None else " · промяната за 24 ч — няма бар отпреди 24 ч"
        lines.append(f"BTC ${btc['price']:,.0f}{ch} (Yahoo, {_berlin(t)})")
        old = now_utc - dt.datetime.fromisoformat(t.replace("Z", "+00:00")) > dt.timedelta(hours=config.MONEY_TILE_BTC_STALE_HOURS)
        if old:
            stale.append("BTC")
        m = f"BTC ${btc['price']:,.0f}" + (f" (към {_berlin(t).replace(' Берлин', '')})" if old else "")
        if btc.get("chg24_pct") is not None:
            m += f" · {btc['chg24_pct']:+.1f}%".replace("-", "−")
    else:
        missing.append("BTC")
        lines.append("BTC — цената не се изтегли (Yahoo)")
        m = "BTC — не се изтегли"
    if weekly:
        wold = weekly["week_date"] < weekly["expected_date"]
        if wold:
            stale.append("BTC седмично")
        lines.append(f"BTC седмично: затваряне ${weekly['week_close']:,.0f} (неделя {_dm(weekly['week_date'])} UTC) — {_POS[weekly['pos']]} 30-седмичната средна "
                     f"${weekly['sma']:,.0f}; за 4 седмици средната {weekly['slope_pct']:+.1f}% (от ${weekly['sma_ago']:,.0f}) — {_SLOPE[weekly['slope']]} (Yahoo, дневни бари)".replace("-", "−")
                     .replace("30−седмичната", "30-седмичната"))
        m += f" · {_POS[weekly['pos']]} 30-седмичната средна, {_SLOPE[weekly['slope']]}" + (at(weekly["week_date"]) if wold else "")
    elif btc and btc.get("price"):
        lines.append("BTC седмично — 30-седмичната средна не се изчисли (няма достатъчно седмични затваряния от Yahoo)")
    main.append(m)
    # Fed, 2-годишната, разликата
    lo, up = (rates.get("lower") or [])[-1:] or [None], (rates.get("upper") or [])[-1:] or [None]
    lo, up = lo[0], up[0]
    sp = spread(rates.get("effr"), rates.get("dgs2"), window)
    ef = (rates.get("effr") or [])[-1:] or [None]
    ef = ef[0]
    if lo and up:
        tgt = f"Лихвата на Fed: {lo[1]:.2f}–{up[1]:.2f}% (FRED DFEDTARL / DFEDTARU, {_dm(up[0])})"
        if ef:
            tgt += f" · ефективна {_pct(ef[1])} (FRED EFFR, {_dm(ef[0])})"
        lines.append(tgt)
    elif ef:
        lines.append(f"Лихвата на Fed: ефективна {_pct(ef[1])} (FRED EFFR, {_dm(ef[0])}) · целевият диапазон не се изтегли")
    else:
        missing.append("Fed")
        lines.append("Лихвата на Fed — не се изтегли (FRED)")
    y2 = (rates.get("dgs2") or [])[-1:] or [None]
    y2 = y2[0]
    if y2:
        lines.append(f"2-годишна доходност: {_pct(y2[1])} (FRED DGS2, {_dm(y2[0])})")
    else:
        missing.append("2Y")
        lines.append("2-годишна доходност — не се изтегли (FRED)")
    parts = []
    if ef:
        parts.append(f"Фед {_pct(ef[1])}" + (at(ef[0]) if old_fred(ef[0]) else ""))
        stale += ["Fed"] if old_fred(ef[0]) else []
    else:
        parts.append("Фед — не се изтегли")
    if y2:
        parts.append(f"2-годишна {_pct(y2[1])}" + (at(y2[0]) if old_fred(y2[0]) else ""))
        stale += ["2Y"] if old_fred(y2[0]) else []
    else:
        parts.append("2-годишна — не се изтегли")
    if sp:
        s = f"Разликата (ефективна − 2-годишна): {_pp(sp['value'])} п.п. към {_dm(sp['date'])}"
        parts.append(f"разлика {_pp(sp['value'])}" + (at(sp["date"]) if old_fred(sp["date"]) else ""))
        if "mover" in sp:
            who = {"fed": "мести я Fed", "2y": "мести я 2-годишната", "both": "местят я и двете", "flat": "почти без промяна"}[sp["mover"]]
            s += (f" · за {sp['window']} сесии (от {_dm(sp['base_date'])}): {_pp(sp['d_value'])} п.п. — {who}"
                  f" (Fed {_pp(sp['d_effr'])}, 2-годишна {_pp(sp['d_dgs2'])})")
        lines.append(s)
    elif not ("Fed" in missing and "2Y" in missing):
        lines.append("Разликата — няма обща дата за двете серии")
    main.append(" · ".join(parts))
    if sp and "mover" in sp:
        main.append(f"За {sp['window']} сесии: {_pp(sp['d_value'])}, {_WHO_MAIN[sp['mover']]}")
    if len(missing) == 3:
        return {"hide": True, "reason": "BTC, Fed и 2-годишната не се изтеглиха", "missing": missing}
    return {"lines": lines, "main_lines": main, "btc": btc or {}, "weekly": weekly, "spread": sp, "target": [lo, up] if lo and up else None,
            "effr": list(ef) if ef else None, "dgs2": list(y2) if y2 else None,                 # 23.12.2026 (пакет 28.12, А2): стойностите на картите
            "missing": missing, "stale": stale, "note": config.MONEY_TILE_NOTE, "check": config.MONEY_TILE_CHECK_TEXT}


def cards(t: dict | None, today: dt.date | None = None) -> list[dict]:
    """
    23.12.2026 (пакет 28.12, А2): плочката като картите на термометъра — три карти: BTC · Фед / 2-годишна · Разликата.
    → [{"key", "name", "value" (голямото число), "facts" (кратките редове на главната — без източници; дата само при остаряла стойност),
    "audit" (редовете на одита за картата — с източниците и датите; на главната — свито „обяснение“)}]. Съдържанието — същото като в
    lines / main_lines (build): числата и думите не се променят, само се разпределят по картите. Стар бриф (без "effr" / "dgs2") —
    стойностите от "spread". Празно / скрито → []. Чиста функция.
    """
    t = t or {}
    if t.get("hide") or not t.get("lines"):
        return []
    stale, missing = set(t.get("stale") or []), set(t.get("missing") or [])
    btc, weekly, sp = t.get("btc") or {}, t.get("weekly") or {}, t.get("spread") or {}
    at = lambda d: f"към {_dm(d)}"
    # BTC
    facts = []
    if btc.get("price"):
        value = f"${btc['price']:,.0f}"
        if "BTC" in stale:
            facts.append(f"към {_berlin(btc['time_utc']).replace(' Берлин', '')}")
        if btc.get("chg24_pct") is not None:
            facts.append(f"{btc['chg24_pct']:+.1f}% за 24 ч".replace("-", "−"))
    else:
        value = "—"
        facts.append("не се изтегли")
    if weekly:
        facts.append(f"{_POS[weekly['pos']]} 30-седмичната средна, {_SLOPE[weekly['slope']]}" + (f" ({at(weekly['week_date'])})" if "BTC седмично" in stale else ""))
    out = [{"key": "btc", "name": "BTC", "value": value, "facts": facts, "audit": [x for x in t["lines"] if x.startswith("BTC")]}]
    # Фед / 2-годишна
    ef = t.get("effr") or ([sp["date"], sp["effr"]] if sp.get("effr") is not None else None)
    y2 = t.get("dgs2") or ([sp["date"], sp["dgs2"]] if sp.get("dgs2") is not None else None)
    facts = []
    for nm, v, key in (("Фед", ef, "Fed"), ("2-годишна", y2, "2Y")):
        if not v:
            facts.append(f"{nm} — не се изтегли")
        elif key in stale:
            facts.append(f"{nm} {at(v[0])}")
    out.append({"key": "rates", "name": "Фед / 2-годишна", "value": f"{_pct(ef[1]) if ef else '—'} / {_pct(y2[1]) if y2 else '—'}", "facts": facts,
                "audit": [x for x in t["lines"] if x.startswith(("Лихвата на Fed", "2-годишна"))]})
    # Разликата и кой я мести
    facts = []
    if sp:
        if "Fed" in stale or "2Y" in stale:
            facts.append(at(sp["date"]))
        if "mover" in sp:
            facts.append(f"за {sp['window']} сесии: {_pp(sp['d_value'])}, {_WHO_MAIN[sp['mover']]}")
    else:
        facts.append("не се изчисли" if ("Fed" in missing or "2Y" in missing) else "няма обща дата за двете серии")
    out.append({"key": "spread", "name": "Разликата (ефективна − 2-годишна)", "value": f"{_pp(sp['value'])} п.п." if sp else "—", "facts": facts,
                "audit": [x for x in t["lines"] if x.startswith("Разликата")]})
    return out


def fetch_btc(download=None) -> dict:
    """Часовите бари на BTC-USD (Yahoo, 3 дни) → btc_change(); провал → {}."""
    try:
        if download is None:
            import yfinance as yf
            download = lambda: yf.download("BTC-USD", period="3d", interval="1h", progress=False, auto_adjust=False, threads=False)
        df = download()
        c = df["Close"]
        if hasattr(c, "columns"):                                                     # MultiIndex от yfinance
            c = c.iloc[:, 0]
        c = c.dropna()
        idx = c.index.tz_convert("UTC") if c.index.tz is not None else c.index.tz_localize("UTC")
        return btc_change([(t.strftime("%Y-%m-%dT%H:%M:%SZ"), float(v)) for t, v in zip(idx, c.values)])
    except Exception as e:
        print(f"[money_tile] BTC: {type(e).__name__}: {e}")
        return {}


def fetch_btc_daily(download=None) -> list:
    """Дневните бари на BTC-USD (Yahoo, 2 г.; датите — UTC) → [(дата, Close)] за btc_weekly(); провал → []."""
    try:
        if download is None:
            import yfinance as yf
            download = lambda: yf.download("BTC-USD", period="2y", interval="1d", progress=False, auto_adjust=False, threads=False)
        df = download()
        c = df["Close"]
        if hasattr(c, "columns"):
            c = c.iloc[:, 0]
        c = c.dropna()
        return [(t.strftime("%Y-%m-%d"), float(v)) for t, v in zip(c.index, c.values)]
    except Exception as e:
        print(f"[money_tile] BTC дневни: {type(e).__name__}: {e}")
        return []


def fetch_rates(fred_fn=None) -> dict:
    """FRED (официалният API, тайната FRED_API_KEY): EFFR, DGS2, DFEDTARL, DFEDTARU за config.MONEY_TILE_FRED_DAYS дни; провал на серия → []."""
    if fred_fn is None:
        from src import macro_layer
        fred_fn = macro_layer._fred_series
    out = {}
    for key, sid in (("effr", "EFFR"), ("dgs2", "DGS2"), ("lower", "DFEDTARL"), ("upper", "DFEDTARU")):
        try:
            out[key] = fred_fn(sid, days=config.MONEY_TILE_FRED_DAYS) or []
        except Exception as e:
            print(f"[money_tile] FRED {sid}: {type(e).__name__}: {e}")
            out[key] = []
    return out


def collect() -> dict:
    """Мрежата + build(); всичко в try — провал → {"hide": True, "reason"}."""
    try:
        return build(fetch_btc(), fetch_rates(), weekly=btc_weekly(fetch_btc_daily()))
    except Exception as e:
        print(f"[money_tile] {type(e).__name__}: {e}")
        return {"hide": True, "reason": f"{type(e).__name__}"}

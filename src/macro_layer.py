"""
Слой 1: Глобален макро контекст.
Събира сурови данни от FRED и yfinance (NewsAPI е махнат на 2026-10-03). Синтезът на естествен
език се прави по-късно от ai_brief.py — този модул връща само факти.
"""
from __future__ import annotations
import datetime as dt

import pandas as pd
import requests
import yfinance as yf

import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
import config
from src.series_utils import last_and_week_ago

FRED_BASE = "https://api.stlouisfed.org/fred/series/observations"


def _fred_series(series_id: str, days: int = 90) -> list[tuple[str, float]]:
    """Връща (дата, стойност) наблюдения от FRED за последните N дни."""
    if not config.FRED_API_KEY:
        return []
    start = (dt.date.today() - dt.timedelta(days=days)).isoformat()
    try:
        r = requests.get(FRED_BASE, params={
            "series_id": series_id, "api_key": config.FRED_API_KEY,
            "file_type": "json", "observation_start": start,
        }, timeout=20)
        r.raise_for_status()
        out = []
        for obs in r.json().get("observations", []):
            if obs["value"] not in (".", ""):
                out.append((obs["date"], float(obs["value"])))
        return out
    except Exception as e:
        print(f"[macro] FRED {series_id} failed: {e}")
        return []


def _wednesday_points(walcl, tga, rrp) -> list[dict]:
    """
    Пакет 2 т.2: седмични точки Net Liquidity, и трите компонента към ЕДНА сряда. walcl/tga са
    (дата, млн $) "Wednesday level"; rrp е дневна (дата, млрд $). За всяка сряда на WALCL е нужно TGA
    ниво на същата дата; RRP е стойността на същия ден или на последния работен ден до 4 дни назад
    (празник в сряда). Седмица, на която липсва компонент, се пропуска (не се приближава).
    Връща възходящ списък {date, nl_bn, walcl_bn, tga_bn, rrp_bn}.
    """
    tga_by = dict(tga)
    rrp_sorted = sorted((dt.date.fromisoformat(d), v) for d, v in rrp)
    out = []
    for d, w in sorted(walcl):
        t_val = tga_by.get(d)
        if t_val is None:
            continue
        day = dt.date.fromisoformat(d)
        r_val = None
        for rd, rv in reversed(rrp_sorted):
            if rd <= day:
                if (day - rd).days <= 4:
                    r_val = rv
                break
        if r_val is None:
            continue
        out.append({"date": d, "nl_bn": round(w / 1000 - r_val - t_val / 1000, 1),
                    "walcl_bn": round(w / 1000, 1), "tga_bn": round(t_val / 1000, 1), "rrp_bn": round(r_val, 1)})
    return out


def _liquidity_color(change_pct: float) -> str:
    change_pct = round(change_pct, 6)               # граница ±1.00% точно, без float шум (5050/5000-1 = 1.0000000000000009)
    dz = config.NET_LIQ_DEAD_ZONE_PCT
    return "green" if change_pct > dz else ("red" if change_pct < -dz else "yellow")


def _confirmed_color(raw: list[str], weeks: int) -> str:
    """
    Цветът за показване със закъснение: нов цвят се приема едва след `weeks` ПОРЕДНИ седмици със същия
    сурови цвят; докато това не стане, остава предишният. Започва от първия цвят на серията.
    """
    shown = raw[0]
    run, cand = 1, raw[0]
    for c in raw[1:]:
        if c == cand:
            run += 1
        else:
            cand, run = c, 1
        if run >= weeks:
            shown = cand
    return shown


def liquidity_signal(points: list[dict]) -> dict:
    """
    Информативният сигнал върху седмичните точки (виж _wednesday_points): промяна за NET_LIQ_WINDOW_WEEKS
    седмици в % от нивото, мъртва зона ±NET_LIQ_DEAD_ZONE_PCT% → жълто, показван цвят с потвърждение от
    NET_LIQ_CONFIRM_WEEKS поредни седмици. Без достатъчно история → value=None, hide=True.
    """
    n, w = len(points), config.NET_LIQ_WINDOW_WEEKS
    if n < w + 1:
        return {"value": None, "trend": "unknown", "history": [], "hide": True}
    raw = []
    for i in range(w, n):
        base = points[i - w]["nl_bn"]
        raw.append(_liquidity_color((points[i]["nl_bn"] / base - 1) * 100) if base else "yellow")
    last, base = points[-1], points[-1 - w]
    change = round((last["nl_bn"] / base["nl_bn"] - 1) * 100, 6) if base["nl_bn"] else 0.0
    color = _confirmed_color(raw, config.NET_LIQ_CONFIRM_WEEKS)
    dz = config.NET_LIQ_DEAD_ZONE_PCT
    return {
        "value": last["nl_bn"], "prev": base["nl_bn"], "as_of": last["date"],
        "change_4w_pct": round(change, 2), "window_weeks": w, "dead_zone_pct": dz,
        "raw_color": raw[-1], "color": color,
        "trend": "up" if change > dz else ("down" if change < -dz else "flat"),
        "components": {"fed_balance_bn": last["walcl_bn"], "rrp_bn": last["rrp_bn"], "tga_bn": last["tga_bn"]},
        "history": points[-8:], "informational": True,
    }


def fed_net_liquidity() -> dict:
    """
    Net Liquidity = WALCL − RRP − TGA, в млрд $ — ИНФОРМАТИВЕН индикатор (не влиза в броенето за режима).
    Сметката е върху седмични нива към една и съща сряда (WALCL "Wednesday level", TGA "Wednesday level"
    = WDTGAL, не WTREGEN, която е седмична СРЕДНА; RRPONTSYD от същия ден), 4-седмична промяна,
    мъртва зона ±1% и цвят с потвърждение от 2 седмици — виж config.NET_LIQ_* и liquidity_signal().

    FIX 2026-08-18: staleness guard — WALCL/WDTGAL са седмични (config.FED_LIQUIDITY_STALENESS_DAYS),
    RRPONTSYD е дневна (config.STALENESS_THRESHOLD_DAYS). Застояли/липсващи данни → value=None, hide=True.
    """
    # 13.10.2026: скритият индикатор носи ПРИЧИНАТА (hide_reason) — картата на термометъра я показва; до 13.10 изчезваше без ред и без банер
    hide = lambda why: {"value": None, "trend": "unknown", "history": [], "hide": True, "hide_reason": why}
    days = config.NET_LIQ_HISTORY_DAYS
    walcl = _fred_series("WALCL", days=days)                       # млн $, седмична, сряда
    tga = _fred_series(config.NET_LIQ_TGA_SERIES, days=days)       # млн $, седмична, сряда
    rrp = _fred_series("RRPONTSYD", days=days)                     # млрд $, дневна
    if not (walcl and rrp and tga):
        missing = [n for n, sr in (("WALCL", walcl), (config.NET_LIQ_TGA_SERIES, tga), ("RRPONTSYD", rrp)) if not sr]
        return hide(f"FRED не върна данни за {', '.join(missing)}")
    from src.setup_rules import sessions_between
    for label, series, threshold in (
        ("WALCL", walcl, config.FED_LIQUIDITY_STALENESS_DAYS),
        (config.NET_LIQ_TGA_SERIES, tga, config.FED_LIQUIDITY_STALENESS_DAYS),
        ("RRPONTSYD", rrp, None),
    ):
        d = dt.date.fromisoformat(series[-1][0])
        # 13.10.2026: RRP (дневна) — по сесии като 2s10s (допуск config.FRED_DAILY_MAX_LAG_SESSIONS = 2), не 3 календарни дни: на 13.10 последната точка беше
        # 09.10 (Columbus Day 12.10 — облигационен празник, NYSE работи) → 4 дни > 3 → индикаторът изчезна. Седмичните — непроменени (календарни дни).
        stale = (sessions_between(d, dt.date.today()) > config.FRED_DAILY_MAX_LAG_SESSIONS) if threshold is None else _is_stale(d, threshold)
        if stale:
            limit = f"{config.FRED_DAILY_MAX_LAG_SESSIONS} сесии" if threshold is None else f"{threshold}д"
            print(f"[macro] Net Liquidity: {label} stale (последно наблюдение {d}, праг {limit})")
            return hide(f"{label} застояла — последно наблюдение {d.strftime('%d.%m')} (праг {limit})")
    points = _wednesday_points(walcl, tga, rrp)
    if points and _is_stale(dt.date.fromisoformat(points[-1]["date"]), config.FED_LIQUIDITY_STALENESS_DAYS):
        print(f"[macro] Net Liquidity: няма цяла сряда с трите компонента след {points[-1]['date']}")
        return hide(f"няма цяла сряда с трите компонента след {dt.date.fromisoformat(points[-1]['date']).strftime('%d.%m')}")
    return liquidity_signal(points)


def funding_spread(sofr: list[tuple[str, float]], ioer: list[tuple[str, float]], iorb: list[tuple[str, float]], today: dt.date | None = None) -> dict:
    """
    16.10.2026 · SOFR − IORB (до config.FUNDING_STRESS_IORB_FROM — IOER) в б.п. — чиста функция върху (дата, %) сериите. Ставката на Fed е стъпаловидна: за всеки ден на SOFR се взема
    последната известна стойност ≤ датата. Перцентил и z-score на последната точка спрямо всички предишни (от config.FUNDING_STRESS_FROM); промяна за седмица — по ДАТА (last_and_week_ago).
    Застояла SOFR (> FRED_DAILY_MAX_LAG_SESSIONS NYSE сесии — SOFR за D−1 излиза в 08:00 ET на D, т.е. в 07:30 Берлин последната е D−2) или липсващ IORB → hide с причина.
    """
    import statistics as st
    import pandas as pd
    from src.setup_rules import sessions_between
    hide = lambda why: {"value": None, "hide": True, "hide_reason": why}
    if not sofr:
        return hide("FRED не върна SOFR")
    if not iorb:
        return hide("FRED не върна IORB")
    today = today or dt.date.today()
    last_d = dt.date.fromisoformat(sofr[-1][0])
    if sessions_between(last_d, today) > config.FRED_DAILY_MAX_LAG_SESSIONS:
        return hide(f"SOFR застояла — последно наблюдение {last_d.strftime('%d.%m')} (праг {config.FRED_DAILY_MAX_LAG_SESSIONS} сесии)")
    rate = sorted([(d, v) for d, v in ioer if d < config.FUNDING_STRESS_IORB_FROM] + [(d, v) for d, v in iorb if d >= config.FUNDING_STRESS_IORB_FROM])
    if not rate or rate[-1][0] < config.FUNDING_STRESS_IORB_FROM:
        return hide("IORB липсва след 29.07.2021")
    pts, j, cur = [], 0, None
    for d, v in sofr:
        if d < config.FUNDING_STRESS_FROM:
            continue
        while j < len(rate) and rate[j][0] <= d:
            cur = rate[j][1]; j += 1
        if cur is not None:
            pts.append((d, round((v - cur) * 100, 2), v, cur))
    if len(pts) < 260:
        return hide(f"историята е твърде къса ({len(pts)} дни)")
    vals = [p[1] for p in pts]
    last, hist = vals[-1], vals[:-1]
    pct = round(100.0 * sum(1 for x in hist if x <= last) / len(hist), 1)
    sd = st.pstdev(hist)
    z = round((last - st.mean(hist)) / sd, 2) if sd else None
    s = pd.Series(vals, index=pd.to_datetime([p[0] for p in pts]))
    _, week_ago, _ = last_and_week_ago(s)
    status = "red" if pct >= config.FUNDING_STRESS_PCT_RED else "yellow" if pct >= config.FUNDING_STRESS_PCT_YELLOW else "green"
    return {"value": round(last, 1), "as_of": pts[-1][0], "sofr": pts[-1][2], "iorb": pts[-1][3], "percentile": pct, "zscore": z,
            "chg_1w_bp": round(last - week_ago, 1) if week_ago is not None else None, "n_history": len(hist), "history_from": pts[0][0], "status": status, "hide": False,
            "streak": report_streak(vals)}


def report_streak(vals: list[float]) -> dict:
    """
    29.10.2026 (разходката, т. 2, добавка към т. 5): колко поредни отчета (дневни стойности) поред спредът е ПО-ВИСОК (или по-нисък) от предишния — броят завършва с последния.
    {"dir": "up" | "down" | "flat", "n"}; равен на предишния → {"dir": "flat", "n": 0}. Стойностите са закръглени до 0.1 б.п. (SOFR и IORB са с 2 знака). Чиста функция.
    РЕАЛНО (брифовете): към 27.10 — −2, −2, 0, +2, +3, +5 б.п. (20.10 → 27.10) → "up", 4.
    """
    v = [round(float(x), 1) for x in vals or []]
    if len(v) < 2 or v[-1] == v[-2]:
        return {"dir": "flat", "n": 0}
    up = v[-1] > v[-2]
    n = 0
    for a, b in zip(reversed(v[:-1]), reversed(v[1:])):
        if (b > a) if up else (b < a):
            n += 1
        else:
            break
    return {"dir": "up" if up else "down", "n": n}


def merge_sofr(fred: list[tuple[str, float]], extra: list[tuple[str, float]] | None) -> list[tuple[str, float]]:
    """16.11.2026 (т. 10): серията на FRED + по-новите точки от NY Fed (extra) — само дати след последната на FRED. Чиста функция."""
    last = fred[-1][0] if fred else ""
    return list(fred) + sorted((d, v) for d, v in (extra or []) if d > last)


def fetch_nyfed_sofr(get=None) -> list[tuple[str, float]]:
    """16.11.2026 (т. 10): последните SOFR от NY Fed (config.NYFED_SOFR_URL) → [(дата, %)]. Вдига при провал."""
    if get is None:
        r = requests.get(config.NYFED_SOFR_URL, headers={"User-Agent": "Mozilla/5.0"}, timeout=20)
        r.raise_for_status()
        data = r.json()
    else:
        data = get(config.NYFED_SOFR_URL)
    return sorted((x["effectiveDate"], float(x["percentRate"])) for x in data.get("refRates") or [] if x.get("type") == "SOFR" and x.get("percentRate") is not None)


def funding_stress(extra_sofr: list[tuple[str, float]] | None = None) -> dict:
    """SOFR, IOER и IORB от FRED (един път, от config.FUNDING_STRESS_FROM) → funding_spread. 16.11.2026 (т. 10): extra_sofr — по-новите точки от NY Fed (карето в 15:05). Graceful: провал → hide с причина."""
    try:
        days = (dt.date.today() - dt.date.fromisoformat(config.FUNDING_STRESS_FROM)).days + 5
        return funding_spread(merge_sofr(_fred_series("SOFR", days=days), extra_sofr), _fred_series("IOER", days=days), _fred_series("IORB", days=days))
    except Exception as e:
        print(f"[macro] SOFR − IORB: {type(e).__name__}: {e}")
        return {"value": None, "hide": True, "hide_reason": f"грешка ({type(e).__name__})"}


def oas_reading(obs: list[tuple[str, float]], today: dt.date | None = None) -> dict:
    """
    03.11.2026 (прегледът на 02.11, т. 4): една серия OAS от FRED (в %) → {value, as_of, chg_bp (за config.CREDIT_OAS_CHG_SESSIONS наблюдения), percentile (спрямо всички предишни
    наблюдения в историята), chg_pct (03.11.2026, т. 8: перцентилът на тази промяна сред всички предишни промени за същия брой наблюдения), n_history, history_from}.
    Без данни / под CREDIT_OAS_CHG_SESSIONS + 1 наблюдения / застояла (> FRED_DAILY_MAX_LAG_SESSIONS NYSE сесии) → {hide, hide_reason}. Чиста функция.
    """
    from src.setup_rules import sessions_between
    hide = lambda why: {"value": None, "hide": True, "hide_reason": why}
    if not obs:
        return hide("FRED не върна данни")
    n = config.CREDIT_OAS_CHG_SESSIONS
    if len(obs) <= n:
        return hide(f"историята е твърде къса ({len(obs)} наблюдения)")
    today = today or dt.date.today()
    last_d = dt.date.fromisoformat(obs[-1][0])
    if sessions_between(last_d, today) > config.FRED_DAILY_MAX_LAG_SESSIONS:
        return hide(f"застояла — последно наблюдение {last_d.strftime('%d.%m')} (праг {config.FRED_DAILY_MAX_LAG_SESSIONS} сесии)")
    vals = [v for _, v in obs]
    last, hist = vals[-1], vals[:-1]
    chg = [round((vals[k] - vals[k - n]) * 100) for k in range(n, len(vals))]                   # 20-дневните промени в б.п., последната — днешната
    return {"value": round(last, 2), "as_of": obs[-1][0], "chg_bp": chg[-1], "percentile": round(100.0 * sum(1 for x in hist if x <= last) / len(hist), 1),
            "chg_pct": round(100.0 * sum(1 for x in chg[:-1] if x <= chg[-1]) / len(chg[:-1]), 1) if len(chg) > 1 else None,
            "n_history": len(hist), "history_from": obs[0][0], "hide": False}


def credit_oas() -> dict:
    """03.11.2026: HY и IG OAS от FRED (config.CREDIT_OAS_SERIES, ~3 години — толкова дава FRED за ICE сериите) → {"hy": oas_reading, "ig": oas_reading}. Graceful: провал → скрити с причина."""
    out = {}
    for k, sid in config.CREDIT_OAS_SERIES.items():
        try:
            out[k] = {**oas_reading(_fred_series(sid, days=config.CREDIT_OAS_HISTORY_DAYS)), "series": sid}
        except Exception as e:
            print(f"[macro] OAS {sid}: {type(e).__name__}: {e}")
            out[k] = {"value": None, "hide": True, "hide_reason": f"грешка ({type(e).__name__})", "series": sid}
    return out


def treasury_spread_2s10s() -> dict:
    """T10Y2Y от FRED — директно спредът в %."""
    obs = _fred_series("T10Y2Y", days=30)
    if not obs:
        return {"value": None, "status": "unknown"}
    # втори преглед (10.10.2026): "седмица назад" по ДАТА (series_utils.last_and_week_ago — котва 7 календарни дни от последното наблюдение), не
    # obs[-6] (пет наблюдения назад — около празници прозорецът ставаше 8–9 дни), + проверка за застояли данни в NYSE сесии (допуск 2 — облигационни празници)
    import pandas as pd
    from src.setup_rules import sessions_between
    try:
        ser = pd.Series([v for _, v in obs], index=pd.to_datetime([d for d, _ in obs]))
        val, prev, last_date = last_and_week_ago(ser)
    except ValueError as e:
        print(f"[macro] 2s10s: {e}")
        return {"value": None, "status": "unknown"}
    if sessions_between(last_date, dt.date.today()) > config.FRED_DAILY_MAX_LAG_SESSIONS:
        print(f"[macro] 2s10s stale — последно наблюдение {last_date}")
        return {"value": None, "status": "unknown", "stale": True, "last_date": last_date.isoformat()}
    # FIX 2026-09-12 (findings log 04-11.09, т.5): "steepening" if val > prev
    # else "flattening" няма tie клон — потвърдено на живо (09.09, 10.09):
    # val == prev буквално (0.41==0.41, 0.40==0.40), но else клонът тихо
    # label-ва точен tie като "flattening", подвеждащо (tie не е
    # "flattening" по никакъв смислен начин — спредът не се е стеснил).
    if val > prev:
        direction = "steepening"
    elif val < prev:
        direction = "flattening"
    else:
        direction = "stable"
    return {
        "value": val,
        "prev_week": prev,
        "as_of": last_date.isoformat(),
        # FIX 2026-10-03 (пакет 2 т.5): седмичната промяна е готова в б.п. — AI-то да не я смята наум
        "change_1w_bp": round((val - prev) * 100, 1),
        "status": "inverted" if val < 0 else "normal",
        "direction": direction,
    }


_MONTHS_BG = ["януари", "февруари", "март", "април", "май", "юни", "юли",
              "август", "септември", "октомври", "ноември", "декември"]


def core_inflation() -> dict:
    """
    FIX 2026-09-27: основна инфлация — Dallas Fed Trimmed Mean PCE (12м, % г/г).
    Информативна: не влиза в броенето на термометъра и не влияе на режима.

    Месечна серия с ~1 месец закъснение → НЕ ползва дневния _is_stale().
    Застояла е, ако от края на отчетния месец са минали повече от
    config.CORE_PCE_STALENESS_DAYS дни (виж config.py коментара).
    При провал/застой → {"value": None}: картата показва "няма данни",
    брифът продължава.
    """
    empty = {"value": None}
    try:
        obs = _fred_series(config.CORE_PCE_SERIES, days=400)
        if not obs:
            print("[macro] core PCE: няма данни от FRED")
            return empty
        last_d = dt.date.fromisoformat(obs[-1][0])
        # край на отчетния месец
        nxt = (last_d.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
        age = (dt.date.today() - (nxt - dt.timedelta(days=1))).days
        if age > config.CORE_PCE_STALENESS_DAYS:
            print(f"[macro] core PCE stale — последно наблюдение {last_d} "
                  f"({age}д от края на месеца, праг {config.CORE_PCE_STALENESS_DAYS}д)")
            return {**empty, "stale": True, "last_date": last_d.isoformat(),
                    "last_month": _MONTHS_BG[last_d.month - 1], "age_days": age}
        val = obs[-1][1]
        out = {
            "value": round(val, 2),
            "date": last_d.isoformat(),
            "month": _MONTHS_BG[last_d.month - 1],
            "age_days": age,
        }
        # FIX 2026-09-28: посока от средни стойности, не от една точка
        n = config.CORE_PCE_AVG_MONTHS
        if len(obs) >= 2 * n:
            recent, prior = obs[-n:], obs[-2 * n:-n]
            a = sum(v for _, v in recent) / n
            b = sum(v for _, v in prior) / n
            chg = a - b
            month = lambda d: _MONTHS_BG[dt.date.fromisoformat(d).month - 1]
            out.update({
                "avg_recent": round(a, 2),
                "avg_prior": round(b, 2),
                "change_pp": round(chg, 2),
                "recent_span": f"{month(recent[0][0])}–{month(recent[-1][0])}",
                "prior_span": f"{month(prior[0][0])}–{month(prior[-1][0])}",
                "direction": ("up" if chg > config.CORE_PCE_FLAT_PP
                              else "down" if chg < -config.CORE_PCE_FLAT_PP else "flat"),
                "flat_threshold_pp": config.CORE_PCE_FLAT_PP,
            })
        if len(obs) >= 2:                                                  # 17.12.2026 (пакет 17.12, Д7): и последният месец — като число, както на базовия PCE
            out.update({"mom_pp": round(val - obs[-2][1], 2), "prev_month": _MONTHS_BG[dt.date.fromisoformat(obs[-2][0]).month - 1]})
        return out
    except Exception as e:
        print(f"[macro] core PCE failed: {e}")
        return empty


def pce_core_signal(obs: list[tuple[str, float]], today: dt.date | None = None) -> dict:
    """
    30.10.2026 (поправки от брифа, т. 6): базов PCE (FRED PCEPILFE — индекс без храни и енергия) → годишно изменение за последния месец, за кой месец е, и посоката
    спрямо предишния месец: "up" (ускорява) / "down" (забавя) / "flat" — по закръглените до 0.1 стойности, както ги публикува BEA. Чиста функция върху (дата, индекс).
    Застояла серия (> CORE_PCE_STALENESS_DAYS от края на месеца) → {"value": None, "stale": True, ...}; под 14 месеца история → {"value": None}.
    """
    today = today or dt.date.today()
    obs = sorted((d, float(v)) for d, v in obs or [] if v is not None)
    by = dict(obs)
    if len(obs) < 14:
        return {"value": None}
    last_d = dt.date.fromisoformat(obs[-1][0])
    nxt = (last_d.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
    age = (today - (nxt - dt.timedelta(days=1))).days
    if age > config.CORE_PCE_STALENESS_DAYS:
        return {"value": None, "stale": True, "last_date": last_d.isoformat(), "last_month": _MONTHS_BG[last_d.month - 1], "age_days": age}

    def yoy(d: dt.date):
        a, b = by.get(d.isoformat()), by.get(d.replace(year=d.year - 1).isoformat())
        return round((a / b - 1) * 100, 2) if a and b else None
    prev_d = (last_d.replace(day=1) - dt.timedelta(days=1)).replace(day=1)
    cur, prev = yoy(last_d), yoy(prev_d)
    if cur is None:
        return {"value": None}
    direction = None if prev is None else ("up" if round(cur, 1) > round(prev, 1) else "down" if round(cur, 1) < round(prev, 1) else "flat")
    out = {"value": cur, "date": last_d.isoformat(), "month": _MONTHS_BG[last_d.month - 1], "year": last_d.year, "age_days": age,
           "prev_value": prev, "prev_month": _MONTHS_BG[prev_d.month - 1], "direction": direction, "series": config.PCE_CORE_SERIES}
    if prev is not None:
        out["mom_pp"] = round(cur - prev, 2)
    # 17.12.2026 (пакет 17.12, Д7): посоката — по същото правило като основната инфлация (Dallas): средното на последните CORE_PCE_AVG_MONTHS месеца г/г срещу
    # предходните, под ±CORE_PCE_FLAT_PP — „стабилна“. До 17.12 базовият PCE казваше „↑ ускорява“ (октомври срещу септември), а Dallas — „→ стабилна“ (3м средно):
    # две различни сравнения една до друга. Реално (FRED, 11.12): базов 3.15% срещу 3.07% (+0.08) — стабилна; Trimmed 2.28% срещу 2.34% (−0.06) — стабилна.
    n, months = config.CORE_PCE_AVG_MONTHS, []
    d = last_d
    for _ in range(2 * n):
        months.append(d)
        d = (d.replace(day=1) - dt.timedelta(days=1)).replace(day=1)
    ys = [yoy(m) for m in months]
    if all(y is not None for y in ys):
        rec, pri = ys[:n], ys[n:]
        a, b = sum(rec) / n, sum(pri) / n
        out.update({"avg_recent": round(a, 2), "avg_prior": round(b, 2), "change_pp": round(a - b, 2),
                    "recent_span": f"{_MONTHS_BG[months[n - 1].month - 1]}–{_MONTHS_BG[months[0].month - 1]}",
                    "prior_span": f"{_MONTHS_BG[months[2 * n - 1].month - 1]}–{_MONTHS_BG[months[n].month - 1]}",
                    "avg_direction": "up" if a - b > config.CORE_PCE_FLAT_PP else "down" if a - b < -config.CORE_PCE_FLAT_PP else "flat",
                    "flat_threshold_pp": config.CORE_PCE_FLAT_PP})
    return out


def pce_pair(ci: dict | None, pc: dict | None) -> dict | None:
    """
    11.12.2026 (пакет 11.12, Б5): основната инфлация (Dallas Fed Trimmed Mean PCE, г/г) до базовия PCE (PCEPILFE, г/г, сметнат от индекса) — един и същ месец ли са и
    колко е разликата. Реално 11.12: и двете — октомври 2026, 3.26% срещу 2.37% (+0.89 п.п.); сверено с FRED (PCEPILFE 131.312 / 127.165; PCETRIM12M159SFRBDAL 2.37).
    Разликата не е грешка: базовият маха само храните и енергията, Trimmed Mean — крайните ценови промени във всички категории (от 1991 медианата на |разликата| е
    0.26 п.п.; 0.89 е най-голямата от май 2022). Различни месеци → same_month False и без разлика. Липсва някоя → None. Чиста функция.
    """
    if not ci or not pc or ci.get("value") is None or pc.get("value") is None or not ci.get("date") or not pc.get("date"):
        return None
    same = str(ci["date"])[:7] == str(pc["date"])[:7]
    out = {"same_month": same, "core": round(float(pc["value"]), 2), "trimmed": round(float(ci["value"]), 2),
           "core_month": f'{pc.get("month")} {str(pc["date"])[:4]}', "trimmed_month": f'{ci.get("month")} {str(ci["date"])[:4]}'}
    if same:
        out["gap_pp"] = round(out["core"] - out["trimmed"], 2)
    # 17.12.2026 (пакет 17.12, В7): редът — само при различни месеци или |разлика| ≥ config.PCE_PAIR_GAP_SHOW_PP (90-ият перцентил от 1991)
    out["show"] = (not same) or abs(out["gap_pp"]) >= config.PCE_PAIR_GAP_SHOW_PP
    out["gap_limit"] = config.PCE_PAIR_GAP_SHOW_PP
    return out


def pce_core() -> dict:
    """30.10.2026: базовият PCE от FRED (PCEPILFE, ~16 месеца) → pce_core_signal. Graceful: провал → {"value": None}."""
    try:
        return pce_core_signal(_fred_series(config.PCE_CORE_SERIES, days=640))          # 17.12.2026 (Д7): ~21 месеца — за 6 месеца г/г (3м средно срещу предходните 3м)
    except Exception as e:
        print(f"[macro] базов PCE: {type(e).__name__}: {e}")
        return {"value": None}


def _is_stale(last_ts, threshold_days: int | None = None) -> bool:
    """
    Огледало на thermometer._is_stale (дублирано локално, за да няма
    cross-module coupling). Пази срещу застояли Yahoo/FRED серии — виж
    коментара в thermometer.py за ^MOVE/^VIX9D/^VIX3M инцидента.

    FIX 2026-08-18: опционален threshold_days (по подразбиране config.
    STALENESS_THRESHOLD_DAYS, same поведение както преди) — fed_net_
    liquidity() подава config.FED_LIQUIDITY_STALENESS_DAYS за WALCL/WTREGEN
    (легитимно седмични серии, стандартният 3-дневен праг би ги флагвал
    като "stale" всяка нормална седмица).
    """
    last_date = last_ts.date() if hasattr(last_ts, "date") else last_ts
    if threshold_days is None:
        # С1 (10.10.2026): дневните серии (global signals, RRP) — в NYSE сесии, както thermometer._is_stale
        from src.setup_rules import is_stale_daily
        return is_stale_daily(last_date)
    return (dt.date.today() - last_date).days > threshold_days        # седмичните серии с изричен праг (WALCL/WTREGEN) — календарни дни


# сигналите, които са ДОХОДНОСТИ (ниво в %, промяна в базисни пунктове — не относителен %)
_YIELD_SIGNALS = {"US10Y"}

# 19.10.2026 (етап 2, доп. т. 9): кой фючърсен договор е "=F" символът днес. Yahoo сменя договора сам: CL=F в 07:30 на 16.10 вече беше декемврийският (CLZ26), а Reuters котира
# ноемврийския (CLX26) — на 19.10 брифът показа $97.45 (дек., жива цена в нощната сесия) срещу $101.41 (ноем., затварянето в петък). Месецът и часът на цената се показват до нея.
_MONTH_CODES = {c: i for i, c in enumerate("FGHJKMNQUVXZ", 1)}
_BG_MONTHS = ("ян.", "февр.", "март", "апр.", "май", "юни", "юли", "авг.", "септ.", "окт.", "ноем.", "дек.")


_EN_MONTHS = {m: i for i, m in enumerate(("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"), 1)}


def futures_contract(info: dict | None, symbol: str | None = None) -> dict | None:
    """
    yfinance .info на "=F" символ → {"contract": "CLZ26", "contract_month": "дек. 2026"} по underlyingSymbol ("CLZ26.NYM"); иначе None. Чиста функция.
    26.10.2026 (решение по етап 4б, т. 3): без underlyingSymbol (26.10 в 06:20 UTC — и за трите фючърса) — резерв по името на договора (shortName "Crude Oil Dec 26") и корена на
    символа ("CL=F" → "CL"): {"contract": "CLZ26", …, "contract_source": "shortName"}.
    """
    import re
    sym = str((info or {}).get("underlyingSymbol") or "").split(".")[0].upper()
    m = re.fullmatch(r"([A-Z]{1,3})([FGHJKMNQUVXZ])(\d{2})", sym)
    if m:
        month, year = _MONTH_CODES[m.group(2)], 2000 + int(m.group(3))
        return {"contract": sym, "contract_month": f"{_BG_MONTHS[month - 1]} {year}"}
    root = re.fullmatch(r"([A-Z]{1,3})=F", str(symbol or "").upper())
    n = re.search(r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\w*\s+'?(\d{2})\s*$", str((info or {}).get("shortName") or ""))
    if root and n:
        month, year = _EN_MONTHS[n.group(1)], 2000 + int(n.group(2))
        code = "FGHJKMNQUVXZ"[month - 1]
        return {"contract": f"{root.group(1)}{code}{year % 100:02d}", "contract_month": f"{_BG_MONTHS[month - 1]} {year}", "contract_source": "shortName"}
    return None


def _price_time(info: dict | None) -> str | None:
    """regularMarketTime (epoch) → ISO UTC — кога е цената (в 07:30 Берлин това е нощната сесия на Globex, не затварянето от вчера)."""
    try:
        return dt.datetime.fromtimestamp(int((info or {})["regularMarketTime"]), tz=dt.timezone.utc).isoformat(timespec="minutes")
    except Exception:
        return None


def last_session_change(close, today: dt.date | None = None, bp: bool = False) -> dict:
    """
    03.11.2026 (поправки след брифа, т. 4): промяната за ПОСЛЕДНАТА ЗАВЪРШЕНА сесия — затварянето ѝ срещу предишното, без днешния частичен бар (фючърсите в 07:30 Берлин са в нощната
    сесия: последният им бар е днешният, незавършен). → {"chg_1d_pct" (или "chg_1d_bp" за доходностите), "chg_1d_date"}; под 2 завършени бара / NaN → {}. Чиста функция.
    На 03.11 WTI: 104.12 (30.10) → 96.46 (02.11) = −7.36% — в макро текста липсваше; входът имаше само 5-дневната промяна (−2.34%).
    """
    from src import sessions
    try:
        c = sessions.complete_bars(close.dropna(), today or dt.date.today())
    except Exception:
        return {}
    if c is None or len(c) < 2 or not (c.iloc[-1] == c.iloc[-1]) or not (c.iloc[-2] == c.iloc[-2]) or float(c.iloc[-2]) == 0:
        return {}
    last, prev = float(c.iloc[-1]), float(c.iloc[-2])
    d = pd.Timestamp(c.index[-1]).date().isoformat()
    return {"chg_1d_bp": round((last - prev) * 100, 1), "chg_1d_date": d} if bp else {"chg_1d_pct": round((last / prev - 1) * 100, 2), "chg_1d_date": d}


def yield_signal(close, today: dt.date | None = None) -> dict:
    """
    23.12.2026 (пакет 28.12, Г1): доходността (^TNX) от ЗАВЪРШЕНИТЕ сесии — {"value", "chg_5d_bp", "chg_1d_bp", "chg_1d_date", "bar_date"}; без тях → {}.
    На 23.12 в 15:05 (преизчисляването) „10Y 5.02%“ беше частичната днешна стойност, а промяната — до 21.12 (Yahoo без бара от 22.12); страницата — без дата.
    Чиста функция (today — за теста).
    """
    from src import sessions
    try:
        c = sessions.complete_bars(close.dropna(), today or dt.date.today())
        if c is None or len(c) < 6:
            return {}
        last, wk, _ = last_and_week_ago(c)
    except Exception:
        return {}
    return {"value": round(last, 2), "chg_5d_bp": round((last - wk) * 100, 1), **last_session_change(c, today, bp=True),
            "bar_date": pd.Timestamp(c.index[-1]).date().isoformat()}


def global_market_signals() -> dict:
    """
    DXY, VIX, gold, oil, copper, 10Y yield, MOVE — снимка + 5-дневна промяна.
    FIX 2026-07-15: staleness проверка. Преди: термометърът отхвърляше
    застоял ^MOVE (hide=True), а този модул теглеше СЪЩИЯ ^MOVE без
    проверка → AI макро наративът цитираше отхвърлената стойност като
    текуща ("MOVE падна до 69.55") — двоен стандарт за същите данни.

    FIX 2026-08-26: period="10d" + iloc[0] даваше fuzzy "~5 дни" прозорец
    (calendar days, не търговски дни) — same паттърн, вече диагностициран и
    поправен в thermometer.py: vix_level() (FIX 2026-08-02), но никога не
    пренесен тук. Потвърдено на живо 2026-08-26: VIX +6.19% оттук срещу
    -2.5% в thermometer-a за СЪЩИЯ ден в СЪЩИЯ AI промпт — обратен знак, не
    просто разлика в прецизността (VIX whipsaw между двата различни anchor-а
    в рамките на прозореца). Same fix, приложен еднакво за всичките 7
    сигнала тук (не само VIX, всичките споделяха стария паттърн):
    period="1mo" + iloc[-6] — точен 5-търговски-дневен прозорец.

    FIX 2026-10-03 (пакет 2 т.9): и `iloc[-6]` се оказа позиционен (пет БАРА, не пет търговски дни — бар, който
    липсва, го мести) и без NaN проверка → прозорецът вече е по ДАТА (7 календарни дни от последния бар), виж
    series_utils.last_and_week_ago(). Името на полето остава chg_5d_*.
    """
    tickers = {
        "DXY": "DX-Y.NYB", "VIX": "^VIX", "Gold": "GC=F",
        "Oil_WTI": "CL=F", "Copper": "HG=F", "US10Y": "^TNX", "MOVE": "^MOVE",
    }
    out = {}
    for name, symbol in tickers.items():
        try:
            hist = yf.Ticker(symbol).history(period="1mo")
            if len(hist) >= 6:
                if _is_stale(hist.index[-1]):
                    print(f"[macro] {name} stale — последен ред "
                          f"{hist.index[-1].date()}, пропускам")
                    continue
                # FIX 2026-10-03 (пакет 2 т.9): `.iloc[-6]` (пет бара назад) беше позиционно и без NaN проверка —
                # липсващ бар мести прозореца, NaN в последния бар стигаше до AI като "nan". Сега: последният бар
                # на или преди 7 календарни дни назад (като MOVE от 25.09) и ValueError при NaN/липса → сигналът
                # се пропуска с ред в лога (виж series_utils.last_and_week_ago).
                if name in _YIELD_SIGNALS:                                   # 23.12.2026 (пакет 28.12, Г1): само завършените сесии и датата на стойността
                    ys = yield_signal(hist["Close"])
                    if ys:
                        out[name] = ys
                        continue
                last, wk, _ = last_and_week_ago(hist["Close"])
                if name in _YIELD_SIGNALS:
                    # FIX 2026-10-03 (пакет 2 т.5): доходностите се движат в БАЗИСНИ ПУНКТОВЕ, не в относителен %
                    # (^TNX 5.24 → 5.32 е +8 б.п., а относителното "+1.5%" се чете като 1.5 пункта доходност).
                    # Затова САМО chg_5d_bp, без chg_5d_pct. ^TNX е в % годишна доходност (5.24 = 5.24%).
                    out[name] = {
                        "value": round(last, 2),
                        "chg_5d_bp": round((last - wk) * 100, 1),
                        **last_session_change(hist["Close"], bp=True),       # 03.11.2026 (т. 4): и последната завършена сесия, с датата ѝ
                    }
                    continue
                out[name] = {
                    "value": round(last, 2),
                    "chg_5d_pct": round((last / wk - 1) * 100, 2),
                    "bar_date": hist.index[-1].date().isoformat(),
                    **last_session_change(hist["Close"]),                  # 03.11.2026 (т. 4): и последната завършена сесия, с датата ѝ
                }
                if symbol.endswith("=F"):                       # 19.10.2026: кой договор и кога е цената — отделно, без да сваля сигнала
                    out[name]["chg_5d_basis"] = "continuous"
                    try:
                        info = yf.Ticker(symbol).info
                        out[name].update(futures_contract(info, symbol) or {})
                        if not out[name].get("contract"):              # 26.10.2026 (етап 4б, т. 7): защо договорът липсва — за реда под макро текста
                            u = (info or {}).get("underlyingSymbol")
                            out[name]["contract_reason"] = (f"непознат underlyingSymbol ({u})" if u else "Yahoo не върна underlyingSymbol")
                        if _price_time(info):
                            out[name]["price_time_utc"] = _price_time(info)
                        # 19.10.2026 (етап 2, т. 4): 5-дневната промяна по СЪЩИЯ договор — "=F" е спойка: на 19.10 CL=F (дек.) срещу CL=F отпреди седмица (ноем.) даде +3.96%,
                        # по декемврийския договор е +4.9%. Без серията на договора — по непрекъснатия символ, изрично отбелязано (chg_5d_basis "continuous").
                        und = str(info.get("underlyingSymbol") or "")
                        if not und and out[name].get("contract_source") == "shortName":     # 26.10.2026: договорът по името — серията му е "<договор>.<борса>"
                            ex = {"CL": "NYM", "GC": "CMX", "HG": "CMX"}.get(symbol.split("=")[0])
                            und = f"{out[name]['contract']}.{ex}" if ex else ""
                        if und:
                            ch = yf.Ticker(und).history(period="1mo")
                            if len(ch) >= 6 and not _is_stale(ch.index[-1]):
                                l2, w2, _ = last_and_week_ago(ch["Close"])
                                out[name].update(chg_5d_pct=round((l2 / w2 - 1) * 100, 2), chg_5d_basis="contract", **last_session_change(ch["Close"]))
                    except Exception as e:
                        out[name].setdefault("contract_reason", f"договорът не се прочете ({type(e).__name__})")
                        print(f"[macro] {name}: договорът не се прочете ({type(e).__name__}: {e}) — 5-дневната промяна е по непрекъснатия символ")
        except Exception as e:
            print(f"[macro] {name} failed: {e}")
    return out


_FUT_LABELS = (("Oil_WTI", "WTI", 2), ("Gold", "злато", 0), ("Copper", "мед", 2))


def futures_quotes_line(global_signals: dict | None) -> str | None:
    """
    19.10.2026: ред от кода под макро текста — фючърсите с договора и часа на цената: "WTI $97.45 — дек. 2026 (CLZ26), цена от 19.10 01:30 ET". Без данни за договора → None.
    26.10.2026 (етап 4б, т. 7): договорът неизвестен днес (на 26.10 в 06:20 UTC .info на Yahoo нямаше underlyingSymbol за CL=F, GC=F и HG=F; следобед — пак имаше), а сигналът е от
    кода от 21.10 насам (chg_5d_basis) → изрично "договорът не е известен днес, промяната е по непрекъснатия символ", не тишина. Стар бриф без chg_5d_basis — без ред, както досега.
    """
    from zoneinfo import ZoneInfo
    parts = []
    for key, label, nd in _FUT_LABELS:
        g = (global_signals or {}).get(key) or {}
        if g.get("value") is None or (not g.get("contract") and not g.get("chg_5d_basis")):
            continue
        t = ""
        if g.get("price_time_utc"):
            try:
                et = dt.datetime.fromisoformat(g["price_time_utc"]).astimezone(ZoneInfo("America/New_York"))
                t = f", цена от {et:%d.%m %H:%M} ET"
            except ValueError:
                t = ""
        v = f"{g['value']:,.{nd}f}".replace(",", " ")                    # хиляди с интервал (българският запис)
        chg = g.get("chg_5d_pct")
        five = ("" if not isinstance(chg, (int, float)) else
                f", {chg:+.1f}% за 5 дни по същия договор" if g.get("chg_5d_basis") == "contract" else
                f", {chg:+.1f}% за 5 дни по непрекъснатия символ (може да смесва договори)")
        if not g.get("contract"):
            parts.append(f"{label} ${v}{t} — договорът не е известен днес, промяната е по непрекъснатия символ"
                         + (f": {chg:+.1f}% за 5 дни" if isinstance(chg, (int, float)) else ""))
            continue
        by_name = ", по името на договора" if g.get("contract_source") == "shortName" else ""        # 26.10.2026: резервът (без underlyingSymbol)
        parts.append(f"{label} ${v} — {g['contract_month']} ({g['contract']}{by_name}){t}{five}")
    return ("Фючърси (Yahoo, договорът, който символът „=F“ дава днес): " + " · ".join(parts) + ".") if parts else None


def collect_macro_layer() -> dict:
    """Пълният Слой 1 пакет — подава се на AI синтеза и термометъра."""
    return {
        "date": dt.date.today().isoformat(),
        "net_liquidity": fed_net_liquidity(),
        "spread_2s10s": treasury_spread_2s10s(),
        "global_signals": global_market_signals(),
        # промптът реже macro JSON-а на 6000 знака — core_inflation е последна преди края
        "core_inflation": core_inflation() if config.ENABLE_CORE_INFLATION else None,
        "pce_core": pce_core() if config.ENABLE_PCE_CORE else None,                # 30.10.2026 (поправки от брифа, т. 6): базов PCE — до основната инфлация
        "funding_stress": funding_stress() if config.ENABLE_FUNDING_STRESS else None,     # 16.10.2026: след core_inflation — в термометъра е целият (промптът реже macro на 6000 знака)
        "credit_oas": credit_oas() if config.ENABLE_CREDIT_OAS else None,     # 03.11.2026: HY / IG OAS — информативна плочка в термометъра
        # 2026-10-03 (пакет 2 т.4): NewsAPI е махнат (macro.headlines беше празен във всичките 78 брифа);
        # новините са curated (news_aggregator.significant_news) и влизат в макро промпта отделно, ПРЕДИ брифа.
    }


if __name__ == "__main__":
    import json
    print(json.dumps(collect_macro_layer(), indent=2, ensure_ascii=False, default=str))


# 30.10.2026 (разходката, т. 8): Секция 5 — Thesis Monitor (тригерите на геополитическите тези, thesis_review) — махната заедно с тезите.

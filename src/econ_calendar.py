"""
16.11.2026 (пакет 16.11, т. 8–9): календарът на седмицата в сутрешния бриф и очакванията към икономическите заглавия в карето преди отварянето.

Източник — публичният календар на Nasdaq (api.nasdaq.com/api/calendar/…, JSON; config.ECON_CAL_URL / EARNINGS_CAL_URL), с ясен етикет „Nasdaq“ на страницата:
  • икономически данни: час (полето "gmt" е по Ню Йорк — 08:30 за CPI / PPI / jobless claims), държава, събитие, факт, консенсус, предишно;
  • отчети: тикър, преди отварянето / след затварянето, очаквана EPS.
ИЗМЕРЕНО 16.11.2026: икономическият календар връща събитията на ДЕНЯ ПРЕДИ подадената дата (date=2026-11-14 → петък 13.11: PPI 0.3% при консенсус 0.4%; date=2026-11-13 →
четвъртък 12.11: Initial Jobless Claims), затова заявката е за деня + 1 (config.ECON_CAL_DAY_SHIFT). Пазачът: Initial Jobless Claims излиза в четвъртък — ако падне в друг ден,
датите на източника не съвпадат и редът е червен (не тишина). Календарът на отчетите не е изместен (date=2026-11-17 → NVDA след затварянето).
Чисти функции (parse_*, week_*, *_text) + мрежа само във fetch_*. Graceful: провал → {"ok": False, "error": …} и червен ред.
"""
from __future__ import annotations

import datetime as dt
import html as _html
import re

import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
import config

_HDR = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
        "Accept": "application/json", "Origin": "https://www.nasdaq.com", "Referer": "https://www.nasdaq.com/"}
_WD = ("понеделник", "вторник", "сряда", "четвъртък", "петък", "събота", "неделя")

# основните данни за САЩ — по името на събитието в Nasdaq (двойките m/m и y/y са с едно име)
KEY_EVENTS = [
    ("CPI", r"^(?:Core )?CPI$"), ("PPI", r"^(?:Core )?PPI$"), ("заетост", r"^Nonfarm Payrolls$|^Unemployment Rate$|^Initial Jobless Claims$|^Average Hourly Earnings"),
    ("retail sales", r"^(?:Core )?Retail Sales$"), ("ISM", r"^ISM (?:Manufacturing|Non-Manufacturing|Services) PMI$"), ("JOLTS", r"^JOLTS Job Openings$"),
    ("БВП", r"^GDP(?: \(QoQ\))?$|^GDP Price Index$"), ("PCE", r"^(?:Core )?PCE Price Index"), ("промишленост", r"^Industrial Production$|^Philadelphia Fed Manufacturing Index$|^NY Empire State Manufacturing Index$"),
    ("жилища", r"^Housing Starts$|^Building Permits$|^(?:Existing|New|Pending) Home Sales$"), ("потребители", r"^Michigan Consumer Sentiment$|^CB Consumer Confidence$|^Michigan 1-Year Inflation Expectations$"),
    ("поръчки", r"^Durable Goods Orders$|^Core Durable Goods Orders$"),
]
_KEY = [(k, re.compile(rx)) for k, rx in KEY_EVENTS]
_FED = re.compile(r"(?:\bFed\b|FOMC|Federal Reserve).*(?:Speaks|Testifies|Minutes|Statement|Press Conference|Interest Rate Decision|Projections|Beige Book)"
                  r"|^(?:Fed|FOMC) (?:Interest Rate Decision|Meeting Minutes|Statement|Press Conference)", re.I)


def _clean(v) -> str:
    s = _html.unescape(str(v or "")).replace("\xa0", " ").strip()
    return "" if s in ("", "-") else s


def parse_econ(payload: dict | None, day: dt.date) -> list[dict]:
    """Отговорът на Nasdaq → [{date, time_ny, event, actual, consensus, previous}] само за САЩ, в реда на източника. day — денят на събитията (заявката е за day + отместването)."""
    rows = ((payload or {}).get("data") or {}).get("rows") or []
    out = []
    for r in rows:
        if not isinstance(r, dict) or r.get("country") != "United States":
            continue
        out.append({"date": day.isoformat(), "time_ny": _clean(r.get("gmt")), "event": _clean(r.get("eventName")), "actual": _clean(r.get("actual")),
                    "consensus": _clean(r.get("consensus")), "previous": _clean(r.get("previous"))})
    return out


def market_cap(v) -> float | None:
    """Nasdaq "marketCap" („$264,078,852,000“) → число; празно / „N/A“ → None. Чиста функция."""
    try:
        x = float(_clean(v).replace("$", "").replace(",", ""))
        return x if x > 0 else None
    except (TypeError, ValueError):
        return None


def parse_earnings(payload: dict | None, day: dt.date) -> list[dict]:
    """
    Отговорът на Nasdaq за отчетите → [{date, ticker, name, when ("преди отварянето" / "след затварянето" / "неизвестен час"), eps_forecast, market_cap}].
    18.11.2026 (т. 6): + market_cap (за големите компании в календара); от т. 2 — и eps / surprise, когато Nasdaq ги дава (след отчета).
    """
    rows = ((payload or {}).get("data") or {}).get("rows") or []
    when = {"time-pre-market": "преди отварянето", "time-after-hours": "след затварянето"}
    return [{"date": day.isoformat(), "ticker": str(r.get("symbol") or "").upper().replace(".", "-"), "name": _clean(r.get("name")),
             "when": when.get(r.get("time"), "неизвестен час"), "eps_forecast": _clean(r.get("epsForecast")), "market_cap": market_cap(r.get("marketCap")),
             **({"eps": _clean(r.get("eps"))} if _clean(r.get("eps")) else {}), **({"surprise": _clean(r.get("surprise"))} if _clean(r.get("surprise")) else {})}
            for r in rows if isinstance(r, dict) and r.get("symbol")]


def cap_label(cap: float | None, asof: dt.date | None = None) -> str | None:
    """
    18.11.2026 (т. 6): „капитализация $264 млрд“ (≥ $1 трлн — „$4.0 трлн“); под config.WEEK_CAL_MIN_MARKET_CAP / без → None. Чиста функция.
    27.11.2026 (уикенд пакет, т. 7): с датата на данните (Nasdaq, всеки ден наново) — „капитализация $264 млрд (Nasdaq, 27.11)“.
    """
    if not cap or cap < config.WEEK_CAL_MIN_MARKET_CAP:
        return None
    base = f"капитализация ${cap / 1e12:.1f} трлн" if cap >= 1e12 else f"капитализация ${cap / 1e9:.0f} млрд"
    return base + (f" (Nasdaq, {asof:%d.%m})" if asof else "")


def key_kind(event: str) -> str | None:
    for k, rx in _KEY:
        if rx.search(event or ""):
            return k
    return None


def is_fed(event: str) -> bool:
    return bool(_FED.search(event or ""))


def dates_ok(econ_by_day: dict, official: dict | None = None) -> str | None:
    """
    Пазачът за отместването: Initial Jobless Claims трябва да е в деня по правилото (четвъртък; при затворени федерални служби — сряда); иначе → причината (червен ред).
    Без такова събитие в седмицата → None. 24.12.2026 (dates-2912): до 24.12 — само четвъртък; на 23.11 Nasdaq даде молбите за сряда 25.11 (Thanksgiving на 26.11 — вярно),
    а пазачът го отчете като грешка на източника. official — release_dates.fetch_official (затворените служби от календара на Fed).
    """
    from src import release_dates
    for d, rows in econ_by_day.items():
        if any(r["event"] == "Initial Jobless Claims" for r in rows):
            rule = release_dates.claims_date(d, official)["date"]
            if rule != d:
                wd, wr = dt.date.fromisoformat(d).weekday(), dt.date.fromisoformat(rule).weekday()
                return f"Initial Jobless Claims е на {_WD[wd]} {d[8:10]}.{d[5:7]}, а по правило — {_WD[wr]} {rule[8:10]}.{rule[5:7]} — датите на източника не съвпадат"
    return None


class NasdaqSkipped(Exception):
    """22.12.2026 (пакет 22.12, А5): Nasdaq не се пита повече в това пускане — config.NASDAQ_MAX_TIMEOUTS поредни таймаута."""


NASDAQ_STATE = {"timeouts": 0, "skipped": 0, "lost_sec": 0.0}      # за едно пускане (процес); тестовете го нулират


def err_name(e: Exception) -> str:
    """Името на грешката за реда на страницата: „ReadTimeout“; пропуснатата заявка — „не е питан (2 таймаута по-рано)“."""
    return f"не е питан ({config.NASDAQ_MAX_TIMEOUTS} таймаута по-рано)" if isinstance(e, NasdaqSkipped) else type(e).__name__


def _get_json(url: str, get=None, headers: dict | None = None) -> dict:
    """
    22.12.2026 (пакет 22.12, А5): api.nasdaq.com — след NASDAQ_MAX_TIMEOUTS поредни таймаута в пускането следващите заявки не тръгват (NasdaqSkipped веднага).
    Измерено: на 18, 21 и 22.12 всяка заявка висеше 20 с — сутрешният бриф губеше ~260 с (календарът ~200, „Данни вчера“ 40, „Нощта“ 20), карето в 15:05 — още 20.
    Диагнозата (22.12, от компютъра на Венци): с пълния набор браузърни заглавки (Accept-Language, Accept-Encoding, Origin, Sec-Fetch-*) — 200 за 0.09 с, без тях — висене.
    Това е филтър за ботове, не мрежата — не се заобикаля; резервите са Yahoo (отчетите), ForexFactory и FRED (данните).
    """
    if get is not None:
        return get(url)
    import requests, time
    nasdaq = "api.nasdaq.com" in url
    if nasdaq and NASDAQ_STATE["timeouts"] >= config.NASDAQ_MAX_TIMEOUTS:
        NASDAQ_STATE["skipped"] += 1
        raise NasdaqSkipped(url)
    t0 = time.monotonic()
    try:
        r = requests.get(url, headers=headers or _HDR, timeout=config.NASDAQ_TIMEOUT_SEC if nasdaq else 20)
    except requests.exceptions.Timeout:
        if nasdaq:
            NASDAQ_STATE["timeouts"] += 1
            NASDAQ_STATE["lost_sec"] += time.monotonic() - t0
        raise
    if nasdaq:
        NASDAQ_STATE["timeouts"] = 0
    r.raise_for_status()
    return r.json()


def fetch_econ(day: dt.date, get=None) -> list[dict]:
    """Икономическите данни за САЩ на `day` (мрежа; заявката — за day + config.ECON_CAL_DAY_SHIFT). Вдига при провал."""
    q = day + dt.timedelta(days=config.ECON_CAL_DAY_SHIFT)
    return parse_econ(_get_json(config.ECON_CAL_URL.format(date=q.isoformat()), get), day)


def fetch_earnings(day: dt.date, get=None) -> list[dict]:
    """Отчетите на `day` (мрежа). Вдига при провал."""
    return parse_earnings(_get_json(config.EARNINGS_CAL_URL.format(date=day.isoformat()), get), day)


# 04.12.2026 (пакет 30.11–04.12, А9): резервата за основните данни — седмичният календар на ForexFactory (публичен JSON, config.ECON_FF_URL; изрична дата и час с часова зона,
# прогноза и предишно, БЕЗ факта). На 01.12 и 03.12 Nasdaq върна редове за деня, но без основните (ISM Manufacturing / JOLTS, Initial Jobless Claims / ISM Non-Manufacturing,
# Nonfarm Payrolls), които предишният бриф имаше; страницата казваше „Nasdaq днес не върна данните за деня“ и показваше старите. Имената на ForexFactory → имената на Nasdaq.
_FF_PREFIX = re.compile(r"^(?:Prelim|Final|Advance|Revised|Flash)\s+")
_FF_SUFFIX = re.compile(r"\s+(?:m/m|y/y|q/q)$")
FF_ALIAS = {"Non-Farm Employment Change": "Nonfarm Payrolls", "Unemployment Claims": "Initial Jobless Claims", "ISM Services PMI": "ISM Non-Manufacturing PMI",
            "UoM Consumer Sentiment": "Michigan Consumer Sentiment", "UoM Inflation Expectations": "Michigan 1-Year Inflation Expectations",
            "Philly Fed Manufacturing Index": "Philadelphia Fed Manufacturing Index", "Empire State Manufacturing Index": "NY Empire State Manufacturing Index"}


def ff_event_name(title: str) -> str:
    """„Prelim UoM Consumer Sentiment“ → „Michigan Consumer Sentiment“; „Core CPI m/m“ → „Core CPI“. Чиста функция."""
    t = _FF_SUFFIX.sub("", _FF_PREFIX.sub("", str(title or "").strip()))
    return FF_ALIAS.get(t, t)


def canon_event(name: str) -> str:
    """Името за сравнение между източниците: „GDP (QoQ)“ → „GDP“. Чиста функция."""
    return re.sub(r"\s*\((?:QoQ|MoM|YoY)\)$", "", str(name or "")).strip()


def parse_ff(payload) -> dict:
    """ForexFactory (списък събития) → {дата ISO: [{date, time_ny, event, actual "", consensus (= прогнозата), previous, source}]} — само САЩ и само основните (KEY_EVENTS)."""
    from zoneinfo import ZoneInfo
    ny = ZoneInfo("America/New_York")
    out: dict = {}
    for r in payload if isinstance(payload, list) else []:
        if not isinstance(r, dict) or r.get("country") != "USD":
            continue
        try:
            ts = dt.datetime.fromisoformat(str(r.get("date"))).astimezone(ny)
        except (TypeError, ValueError):
            continue
        name = ff_event_name(r.get("title"))
        if not key_kind(name):
            continue
        out.setdefault(ts.date().isoformat(), []).append({"date": ts.date().isoformat(), "time_ny": ts.strftime("%H:%M"), "event": name, "actual": "",
                                                           "consensus": _clean(r.get("forecast")), "previous": _clean(r.get("previous")), "source": "ForexFactory"})
    return out


def fetch_ff_week(get=None) -> dict:
    """Седмицата на ForexFactory (мрежа) → parse_ff. Вдига при провал."""
    return parse_ff(_get_json(config.ECON_FF_URL, get, headers={"User-Agent": _HDR["User-Agent"], "Accept": "application/json"}))


def earnings_from_rows(rows: list[dict] | None, today: dt.date) -> dict:
    """
    04.12.2026 (А9): датите на отчетите от Yahoo ([{date ISO с часова зона, reported_eps}]) → {"last": последният минал (ДД ≤ днес, с отчетена EPS), "next": първият от днес нататък}.
    Чиста функция.
    """
    past, fut = [], []
    for r in rows or []:
        try:
            d = dt.date.fromisoformat(str(r.get("date"))[:10])
        except (TypeError, ValueError):
            continue
        if d <= today and r.get("reported_eps") is not None:
            past.append(d)
        elif d >= today:
            fut.append(d)
    return {"last": max(past).isoformat() if past else None, "next": min(fut).isoformat() if fut else None}


def yahoo_earnings(sym: str, today: dt.date) -> dict:
    """Датите на отчетите на `sym` от Yahoo (мрежа; yfinance get_earnings_dates) → earnings_from_rows. Вдига при провал."""
    import math
    import yfinance as yf
    from src import net_utils
    df = net_utils.fetch_with_timeout(lambda: yf.Ticker(sym).get_earnings_dates(limit=6))
    if df is None or not len(df):
        raise ValueError("празен отговор")
    rows = [{"date": ts.isoformat(), "reported_eps": (None if v is None or (isinstance(v, float) and math.isnan(v)) else float(v))}
            for ts, v in zip(df.index, df.get("Reported EPS", [None] * len(df)))]
    return earnings_from_rows(rows, today)


def week_days(today: dt.date, n: int | None = None) -> list[dt.date]:
    """Днес (ако е сесия) и следващите сесии — общо n (config.WEEK_CAL_SESSIONS)."""
    from src import sessions
    n = n or config.WEEK_CAL_SESSIONS
    d = today if sessions.is_session(today) else sessions.next_session(today)
    out = [d]
    while len(out) < n:
        out.append(sessions.next_session(out[-1]))
    return out


def fed_schedule(day: dt.date) -> list[dict]:
    """17.11.2026 (пакет 1, т. 8): събитията на FOMC за деня по config.FOMC_MEETINGS — решение, пресконференция, протоколи (последния ден + FOMC_MINUTES_DAYS). Чиста функция."""
    out = []
    for a, b in config.FOMC_MEETINGS:
        s, e = dt.date.fromisoformat(a), dt.date.fromisoformat(b)
        span = f"{s:%d}–{e:%d.%m}" if s.month == e.month else f"{s:%d.%m}–{e:%d.%m}"
        if e == day:
            out += [{"date": day.isoformat(), "time_ny": "14:00", "event": f"FOMC — решение за лихвите (заседанието {span})", "source": "график на Fed", "kind": "decision"},
                    {"date": day.isoformat(), "time_ny": "14:30", "event": "FOMC — пресконференция", "source": "график на Fed", "kind": "press"}]
        if e + dt.timedelta(days=config.FOMC_MINUTES_DAYS) == day:
            out.append({"date": day.isoformat(), "time_ny": "14:00", "event": f"FOMC — протоколи от заседанието {span}", "source": "график на Fed", "kind": "minutes"})
    return out


_SCHED_IN_NASDAQ = {"decision": re.compile(r"Interest Rate Decision|Rate Statement", re.I), "press": re.compile(r"Press Conference", re.I), "minutes": re.compile(r"Minutes", re.I)}


def add_fed_schedule(day: dict) -> int:
    """Добавя към day["fed"] събитията от графика, които Nasdaq няма (по вида: решение / пресконференция / протоколи). Връща броя добавени."""
    have = [f.get("event") or "" for f in day.get("fed") or []]
    add = [x for x in fed_schedule(dt.date.fromisoformat(day["date"])) if not any("FOMC" in h and _SCHED_IN_NASDAQ[x["kind"]].search(h) for h in have)]
    day["fed"] = sorted((day.get("fed") or []) + add, key=lambda f: f.get("time_ny") or "")
    return len(add)


def reconcile_dates(week: dict, known: dict | None) -> dict:
    """
    17.11.2026 (т. 8): една дата на отчета за цялата страница — датата в календара (Nasdaq) срещу датата на картите / книгите (Yahoo). При разминаване: в календара
    „⚠ Yahoo: ДД.ММ“, а за картите — {тикър: "отчет ДД.ММ (Yahoo) / ДД.ММ (Nasdaq)"}. known — {тикър: дата ISO от Yahoo}. Чиста функция.
    """
    out = {}
    for d in (week or {}).get("days") or []:
        for e in d.get("earnings") or []:
            y = (known or {}).get(e["ticker"])
            if y and str(y)[:10] != e["date"]:
                e["date_note"] = f"⚠ Yahoo: {y[8:10]}.{y[5:7]}"
                out[e["ticker"]] = f"отчет {y[8:10]}.{y[5:7]} (Yahoo) / {e['date'][8:10]}.{e['date'][5:7]} (Nasdaq) — източниците се разминават"
    return out


def monthly_opex(year: int, month: int) -> dt.date:
    """
    20.11.2026 (пакет 20.11, т. 5): месечният опционен падеж — третият петък на месеца; ако е борсов празник — четвъртъкът преди него (Good Friday). Чиста функция.
    """
    from src import sessions
    d = dt.date(year, month, 1)
    first_fri = d + dt.timedelta(days=(4 - d.weekday()) % 7)
    third = first_fri + dt.timedelta(days=14)
    return third if sessions.is_session(third) else third - dt.timedelta(days=1)


def opex_note(day: dt.date) -> str | None:
    """„месечен опционен падеж (трети петък)“ — и „тримесечен: фючърси и опции на индекси“ през март, юни, септември, декември; друг ден → None."""
    if day != monthly_opex(day.year, day.month):
        return None
    return "месечен опционен падеж (трети петък)" + (" — тримесечен: изтичат и фючърсите и опциите на индексите" if day.month in (3, 6, 9, 12) else "")


_WD_SHORT = ("пн", "вт", "ср", "чт", "пт", "сб", "нд")


def _wd_dm(d: dt.date) -> str:
    return f"{_WD_SHORT[d.weekday()]} {d:%d.%m}"


def market_note(d: dt.date) -> str | None:
    """
    23.11.2026 (пакет 23.11, т. 6): борсата в деня — празник („NYSE затворена — Thanksgiving (Денят на благодарността)“) или съкратена сесия („NYSE — съкратена сесия,
    затваря в 13:00 Ню Йорк“); обикновен ден → None. Празниците и ранните затваряния — САМО през src/sessions.py (test_sessions го пази). Чиста функция.
    """
    from src import sessions
    if sessions.is_holiday(d):
        return f"NYSE затворена — {sessions.holiday_name(d)}"
    if sessions.early_close(d):
        return f"NYSE — съкратена сесия, затваря в {sessions.early_close(d)} Ню Йорк"
    return None


def market_day_notes(today: dt.date) -> list[str]:
    """
    23.11.2026 (пакет 23.11, т. 6): редовете за „Нощта“ — съкратената сесия днес, затворените дни до следващата сесия („утре“ / ДД.ММ) и съкратената предишна сесия
    („след затварянето“ е от 13:00). Чиста функция.
    """
    from src import sessions
    out = []
    if sessions.early_close(today):
        out.append(f"Днес ({_wd_dm(today)}) NYSE затваря в {sessions.early_close(today)} Ню Йорк — съкратена сесия.")
    nxt = sessions.next_session(today)
    for d in sessions.closed_days(today + dt.timedelta(days=1), nxt - dt.timedelta(days=1)):
        out.append(f"{'Утре' if d == today + dt.timedelta(days=1) else 'На'} ({_wd_dm(d)}) NYSE е затворена — {sessions.holiday_name(d)}; "
                   f"следващата сесия — {_wd_dm(nxt)}" + (f", съкратена до {sessions.early_close(nxt)} Ню Йорк" if sessions.early_close(nxt) else "") + ".")
    prev = sessions.prev_session(today)
    if sessions.early_close(prev):
        out.append(f"Предишната сесия ({_wd_dm(prev)}) беше съкратена — затваряне в {sessions.early_close(prev)} Ню Йорк; „след затварянето“ е от "
                   f"{sessions.early_close(prev)}.")
    return out


def build_week(today: dt.date, big: dict | None, ours: dict | None, econ_fn=None, earnings_fn=None, ff_fn=None, earnings_fallback=None, official: dict | None = None) -> dict:
    """
    → {"ok", "source", "days": [{date, weekday, earnings, fed, econ}], "errors": [...], "big_n", "ours_n"}. big — {тикър: етикет} (компаниите > 2% в S&P 500), ours — {тикър: къде}
    (18.11.2026, т. 6: + капитализация ≥ config.WEEK_CAL_MIN_MARKET_CAP по Nasdaq "marketCap")
    (картите, книгите, наблюдаваните). Отчетите — само за тях; Fed — речи, протоколи, решения; данните — KEY_EVENTS с консенсуса. Провал на ден → в "errors", останалото минава.
    22.12.2026 (пакет 22.12, А2): earnings_fallback(ден) — резервата за отчетите (earnings_fallback.Fallback.day — Yahoo), когато Nasdaq за деня не отговори; дава редовете вече
    филтрирани (big / ours / капитализация ≥ прага по Yahoo); денят — "earnings_source": "Yahoo" и бележка, без "earnings_error". И резервата падне → както досега.
    24.12.2026 (dates-2912): official — release_dates.fetch_official (за пазача на датите); преместването по официалния график — release_dates.apply_week (в main).
    """
    econ_fn, earnings_fn = econ_fn or fetch_econ, earnings_fn or fetch_earnings
    big, ours = big or {}, ours or {}
    out = {"ok": True, "source": "Nasdaq (api.nasdaq.com — календар на икономическите данни и на отчетите)", "days": [], "errors": [], "big_n": len(big), "ours_n": len(ours),
           "cap_min_bn": round(config.WEEK_CAL_MIN_MARKET_CAP / 1e9)}                     # 18.11.2026 (т. 6)
    econ_by_day = {}
    ff: dict | None = None
    if config.ECON_FF_CHECK:                                                   # 04.12.2026 (А9): седмицата на ForexFactory — сверка и резерва (едно теглене)
        try:
            ff = (ff_fn or fetch_ff_week)()
            out["ff"] = {"ok": True, "days": len(ff)}
        except Exception as e:
            ff = None
            out["ff"] = {"ok": False, "error": type(e).__name__}
            print(f"[calendar] ForexFactory: {type(e).__name__}: {e}")
    for d in week_days(today):
        day = {"date": d.isoformat(), "weekday": _WD[d.weekday()], "earnings": [], "fed": [], "econ": []}
        failed = None
        try:
            rows = econ_fn(d)
            econ_by_day[d.isoformat()] = rows
            day["fed"] = [r for r in rows if is_fed(r["event"])]
            day["econ"] = [{**r, "kind": key_kind(r["event"])} for r in rows if key_kind(r["event"])]
            day["econ_n"] = len(rows)                                          # 04.12.2026 (А9): колко реда за САЩ върна Nasdaq (за диагнозата)
            if not rows:                                                       # 17.11.2026 (т. 8): празен ден от източника — видимо, не „нищо от следените“
                day["econ_empty"] = True
        except Exception as e:
            failed = err_name(e)                                               # 22.12.2026 (А5): „не е питан (2 таймаута по-рано)“
            day["econ_error"] = failed                                         # 19.12.2026 (пакет 19.12, Б5): неизтеглен ден ≠ „нищо от следените“
            out["errors"].append(f"данни {d:%d.%m}: {failed}")
            print(f"[calendar] икономически данни {d}: {type(e).__name__}: {e}")
        ffr = (ff or {}).get(d.isoformat()) or []
        if ffr:                                                                # 04.12.2026 (А9): Nasdaq без основните / с други — ForexFactory (изричната дата)
            nas = {canon_event(e["event"]) for e in day["econ"]}
            fnames = {canon_event(e["event"]) for e in ffr}
            why = None
            if not day["econ"]:
                why = (f"Nasdaq не се изтегли ({failed})" if failed else "Nasdaq не върна редове за деня" if not day.get("econ_n")
                       else f"Nasdaq върна {day['econ_n']} реда за деня, но без основните")
            elif not (nas & fnames):
                why = f"Nasdaq даде за деня {', '.join(sorted(nas))}, а ForexFactory — {', '.join(sorted(fnames))}"
            if why:
                day["econ_nasdaq"] = [e["event"] for e in day["econ"]]
                day["econ"] = [{**r, "kind": key_kind(r["event"])} for r in ffr]
                day["econ_source"] = "ForexFactory"
                day["econ_note"] = f"{why} — основните данни са по ForexFactory (прогноза и предишно, без факта)"
                day.pop("econ_empty", None)
                if failed:                                                     # 19.12.2026 (Б5): остава в списъка с неизтеглените (18.12 липсваше) — с резервата
                    out["errors"][out["errors"].index(f"данни {d:%d.%m}: {failed}")] = f"данни {d:%d.%m}: {failed} (основните — по ForexFactory)"
                print(f"[calendar] {d}: {day['econ_note']}")
        try:
            for r in earnings_fn(d):
                cap = cap_label(r.get("market_cap"), today)                   # 18.11.2026 (т. 6): и големите компании (≥ $100 млрд); 27.11.2026 (т. 7): с датата
                if r["ticker"] in big or r["ticker"] in ours or cap:
                    day["earnings"].append({**r, "why": big.get(r["ticker"]) or ours.get(r["ticker"]) or cap})
        except Exception as e:
            failed_e, fb_rows, fb_err = err_name(e), None, None
            print(f"[calendar] отчети {d}: {type(e).__name__}: {e}")
            if earnings_fallback is not None:                                  # 22.12.2026 (пакет 22.12, А2): резервата — Yahoo
                try:
                    fb_rows = list(earnings_fallback(d) or [])
                except Exception as fe:
                    fb_err = str(fe)[:80] or type(fe).__name__
                    print(f"[calendar] отчети {d} — резервата: {type(fe).__name__}: {fe}")
            if fb_rows is not None:
                day["earnings"] = fb_rows
                day["earnings_source"] = "Yahoo"
                day["earnings_note"] = f"Nasdaq не се изтегли ({failed_e}) — отчетите са по Yahoo (датата, часът, очакваната EPS и капитализацията)"
                out.setdefault("earnings_fallback_days", []).append(d.isoformat())
            else:
                day["earnings_error"] = failed_e                               # 19.12.2026 (Б5)
                out["errors"].append(f"отчети {d:%d.%m}: {failed_e}" + (f" (резервата Yahoo: {fb_err})" if fb_err else ""))
        add_fed_schedule(day)                                                  # 17.11.2026 (т. 8): FOMC по графика, когато Nasdaq го няма
        if opex_note(d):                                                       # 20.11.2026 (пакет 20.11, т. 5): месечният опционен падеж
            day["opex"] = opex_note(d)
        if market_note(d):                                                     # 23.11.2026 (пакет 23.11, т. 6): съкратена сесия
            day["market"] = market_note(d)
        out["days"].append(day)
    # 23.11.2026 (т. 6): затворените дни между сесиите в календара (празник) — отделен ред; до 23.11 week_days ги прескачаше и 26.11 (Thanksgiving) не се виждаше
    if out["days"]:
        from src import sessions
        for d in sessions.closed_days(out["days"][0]["date"], out["days"][-1]["date"]):
            out["days"].append({"date": d.isoformat(), "weekday": _WD[d.weekday()], "earnings": [], "fed": [], "econ": [], "market": market_note(d), "closed": True})
        out["days"].sort(key=lambda x: x["date"])
    bad = dates_ok(econ_by_day, official)
    if bad:
        out["errors"].append(bad)
    out["ok"] = not out["errors"]
    return out


def verify_placeholders(week: dict, today: dt.date, verify_fn=None) -> dict:
    """
    17.12.2026 (пакет 17.12, Д6): отчет без прогноза за EPS и без час (дата-запълнител на Nasdaq — BHP всеки вторник) се сверява с Yahoo (verify_fn(тикър) → {"last", "next"}):
    същата дата (± config.WEEK_CAL_PLACEHOLDER_TOL_DAYS) → остава с „Yahoo — също ДД.ММ“; друга / никаква → вън от календара, ред в week["unconfirmed"]; Yahoo не се провери →
    остава с „датата не е потвърдена“. Без verify_fn — нищо. Не вдига.
    """
    if not isinstance(week, dict) or verify_fn is None or not config.WEEK_CAL_PLACEHOLDER_CHECK:
        return week
    dm = lambda iso: f"{iso[8:10]}.{iso[5:7]}" + (f".{iso[:4]}" if iso[:4] != str(today.year) else "")
    cache, out = {}, []
    for day in week.get("days") or []:
        keep = []
        for e in day.get("earnings") or []:
            if e.get("eps_forecast") or e.get("when") != "неизвестен час" or not e.get("ticker"):
                keep.append(e)
                continue
            t = e["ticker"]
            if t not in cache:
                try:
                    cache[t] = verify_fn(t) or {}
                except Exception as ex:
                    cache[t] = {"error": type(ex).__name__}
            chk = cache[t]
            nxt = chk.get("next")
            if chk.get("error"):
                keep.append({**e, "date_note": f"датата не е потвърдена — Nasdaq без прогноза и без час; Yahoo не се провери ({chk['error']})"})
            elif nxt and abs((dt.date.fromisoformat(nxt) - dt.date.fromisoformat(day["date"])).days) <= config.WEEK_CAL_PLACEHOLDER_TOL_DAYS:
                keep.append({**e, "date_note": f"Nasdaq без прогноза и без час; Yahoo — също {dm(nxt)}"})
            else:
                out.append({"ticker": t, "name": e.get("name"), "nasdaq_date": day["date"], "yahoo_next": nxt})
        day["earnings"] = keep
    if out:
        week["unconfirmed"] = out
        print(f"[calendar] дата-запълнител (Yahoo не я потвърждава): {', '.join(x['ticker'] for x in out)}")
    return week


def unconfirmed_lines(week: dict | None) -> list[str]:
    """17.12.2026 (Д6): „BHP · BHP Group Limited — Nasdaq сочи 22.12 без прогноза и без час; по Yahoo следващият отчет е на 15.02.2027“. Чиста функция."""
    def dm(iso, year=None):
        return f"{iso[8:10]}.{iso[5:7]}" + (f".{iso[:4]}" if year and iso[:4] != year else "")
    return [f"{x['ticker']}" + (f" · {x['name']}" if x.get("name") else "") + f" — Nasdaq сочи {dm(x['nasdaq_date'])} без прогноза за EPS и без час; "
            + (f"по Yahoo следващият отчет е на {dm(x['yahoo_next'], x['nasdaq_date'][:4])}" if x.get("yahoo_next") else "Yahoo няма бъдеща дата")
            for x in (week or {}).get("unconfirmed") or []]


def carry_forward(week: dict, prev_week: dict | None, prev_date: str | None, today: dt.date, history: list | None = None, verify_fn=None,
                  ours: dict | None = None) -> dict:
    """
    27.11.2026 (уикенд пакет, т. 7): ден, който в предишния бриф имаше данни, а днес е празен — червен ред и последните известни събития „от ДД.ММ“; отчетите на следените компании
    не изчезват мълчаливо (ако днес ги няма никъде в седмицата — остават с „от ДД.ММ — днес Nasdaq не го показва“). Реално: в брифа от 23.11 25.11 имаше 11 данни (GDP, Core PCE,
    Durable Goods, Claims, New Home Sales …), в брифовете от 24 и 25.11 — празно, без банер; CRWD (отчет 01.12) — в брифа от 24.11, изчезна на 25 и 27.11. Мутира и връща week.
    04.12.2026 (пакет 30.11–04.12, А9):
      • редът казва какво върна Nasdaq — „не върна редове за деня“ или „върна N реда, но без основните (ISM Manufacturing PMI, JOLTS Job Openings)“ (до 04.12 — винаги „не върна“);
      • отчетите — от предишния бриф И от по-старите (history: [(дата, week_calendar)], най-новите първи; config.WEEK_CAL_CARRY_BRIEFS) — до 04.12 само от предишния, затова CRWD
        (изчезнал на 25.11) не се върна и на 30.11, първото пускане с правилото;
      • изчезналият отчет се сверява с Yahoo (verify_fn(тикър) → {"last", "next"}): отчетът вече е минал (последният отчет на Yahoo — след датата на предишния и до днес, преди
        датата на Nasdaq) → не е предстоящ, а ред в week["carried_dropped"]; CRWD: Nasdaq го показваше за 01.12 с „EPS $0“, а отчетът беше на 23.11 (сделката за Zscaler).
    """
    if not isinstance(week, dict):
        return week
    sources = ([(prev_date, prev_week)] if isinstance(prev_week, dict) and prev_date else []) + [(d, w) for d, w in history or [] if isinstance(w, dict) and d and d != prev_date]
    if not sources:
        return week
    prev = {d["date"]: d for d in (prev_week or {}).get("days") or [] if isinstance(d, dict) and d.get("date")}
    dm = lambda iso: f"{iso[8:10]}.{iso[5:7]}"
    today_tickers = {e.get("ticker") for d in week.get("days") or [] for e in d.get("earnings") or []}
    by_date = {d["date"]: d for d in week.get("days") or [] if isinstance(d, dict) and d.get("date")}
    carried, dropped = [], []
    for day in week.get("days") or []:
        if day.get("closed") or day["date"] < today.isoformat():
            continue
        p = prev.get(day["date"])
        if p and not day.get("econ") and p.get("econ"):
            day["econ"] = [{**e, "stale_from": e.get("stale_from") or prev_date} for e in p["econ"]]      # през няколко брифа — датата остава първоначалната
            src = day["econ"][0]["stale_from"]
            names = ", ".join(dict.fromkeys(e["event"] for e in day["econ"]))
            what = (f"Nasdaq днес не се изтегли ({day['econ_error']})" if day.get("econ_error")           # 19.12.2026 (Б5)
                    else f"Nasdaq днес върна {day['econ_n']} реда за деня, но без основните ({names})" if day.get("econ_n")
                    else "Nasdaq днес не върна редове за деня" if day.get("econ_empty") or day.get("econ_n") == 0
                    else "Nasdaq днес не върна основните данни за деня")                # стар бриф без броя на редовете
            day["stale_note"] = f"{what} — последните известни от {dm(src)}"
            day.pop("econ_empty", None)
            carried.append(f"данни {dm(day['date'])}")
    seen = set()
    for src_date, w in sources:                                                # най-новият бриф първи
        for pday in w.get("days") or []:
            if not isinstance(pday, dict) or pday.get("closed") or str(pday.get("date") or "") < today.isoformat() or pday["date"] not in by_date:
                continue
            for e in pday.get("earnings") or []:
                t = e.get("ticker")
                if not t or t in today_tickers or t in seen:
                    continue
                seen.add(t)
                origin = e.get("carried_from") or src_date
                base = f"от {dm(origin)} — днес Nasdaq не го показва"
                note, chk = base, None
                if verify_fn is not None:
                    try:
                        chk = verify_fn(t) or {}
                    except Exception as ex:
                        note = f"{base}; Yahoo не се провери ({type(ex).__name__})"
                if chk is not None:
                    last, nxt = chk.get("last"), chk.get("next")
                    # отчетът вече е минал: последният на Yahoo е до днес и до WEEK_CAL_REPORTED_DAYS преди датата на Nasdaq (отчетите са на ~90 дни)
                    if last and last <= today.isoformat() and last < pday["date"] and \
                            dt.date.fromisoformat(pday["date"]) - dt.date.fromisoformat(last) <= dt.timedelta(days=config.WEEK_CAL_REPORTED_DAYS):
                        dropped.append({"ticker": t, "name": e.get("name"), "nasdaq_date": pday["date"], "from": origin, "reported": last})
                        continue
                    note = (f"{base}; Yahoo — също {dm(nxt)}" if nxt == pday["date"] else f"{base}; ⚠ Yahoo: {dm(nxt)}" if nxt else f"{base}; Yahoo — без бъдеща дата")
                e2 = {k: v for k, v in e.items() if k != "date_note"}
                if ours is not None:                                           # 17.12.2026 (пакет 17.12, Д6): етикетът — по днешното състояние (TTC: „карта CANSLIM“ от 10.12
                    why = str(e2.get("why") or "")                             # до 16.12, без карта от 11.12); капитализацията / теглото — без промяна
                    if t in ours:
                        e2["why"] = ours[t]
                    elif not why.startswith(("капитализация", "тегло")):
                        e2["why"] = f"беше {why} до {dm(origin)}" if why else None
                by_date[pday["date"]].setdefault("earnings", []).append({**e2, "carried_from": origin, "date_note": note})
                today_tickers.add(t)
                carried.append(t)
    if carried:
        week["carried"] = {"from": prev_date, "items": carried}
        print(f"[calendar] от предишните брифове: {', '.join(carried)}")
    if dropped:
        week["carried_dropped"] = dropped
        print(f"[calendar] отчетите вече са минали (Yahoo): {', '.join(x['ticker'] for x in dropped)}")
    return week


def dropped_lines(week: dict | None) -> list[str]:
    """04.12.2026 (А9): „CRWD · CrowdStrike Holdings, Inc. — Nasdaq го показваше за 01.12 (до 24.11); по Yahoo отчетът вече е бил на 23.11“. Чиста функция."""
    dm = lambda iso: f"{iso[8:10]}.{iso[5:7]}"
    return [f"{x['ticker']}" + (f" · {x['name']}" if x.get("name") else "") + f" — Nasdaq го показваше за {dm(x['nasdaq_date'])} (до {dm(x['from'])}); "
            f"по Yahoo отчетът вече е бил на {dm(x['reported'])}" for x in (week or {}).get("carried_dropped") or []]


def econ_value_text(rows: list[dict]) -> str:
    """
    Редовете на едно събитие (m/m и y/y са с едно име) — само тези с консенсус, всеки със своите факт и предишно: „факт 0.3%, консенсус 0.4% (предишно 1.4%) · факт 6.5%,
    консенсус 6.6% (предишно 6.3%)“; без нито един консенсус → „очаквания: няма данни“ (+ предишното, ако го има).
    """
    with_c = [r for r in rows if r.get("consensus")]
    u = (getattr(config, "ECON_EVENT_PERIOD", {}) or {}).get((rows or [{}])[0].get("event"))     # 17.12.2026 (пакет 17.12, Б8): мярката — „0.2% м/м“
    from src.econ_actuals import with_unit                                                       # „1.380M“ + „млн. годишно“ → „1.380 млн. годишно“
    if not with_c:
        prev = [r["previous"] for r in rows if r.get("previous")]
        return "очаквания: няма данни" + (f" (предишно {' · '.join(prev)})" if prev else "")
    return " · ".join((f"факт {r['actual']}, " if r.get("actual") else "") + f"консенсус {with_unit(r['consensus'], u)}" + (f" (предишно {with_unit(r['previous'], u)})" if r.get("previous") else "")
                      for r in with_c)


def group_events(rows: list[dict]) -> list[dict]:
    """Едно име — един ред (двойките m/m и y/y заедно): [{time_ny, event, kind, rows}] в реда на източника."""
    out, by = [], {}
    for r in rows:
        k = (r["time_ny"], r["event"])
        if k not in by:
            by[k] = {"time_ny": r["time_ny"], "event": r["event"], "kind": r.get("kind"), "rows": []}
            out.append(by[k])
        by[k]["rows"].append(r)
    return out


def day_lines(day: dict) -> list[str]:
    """Редовете за един ден — отчетите, Fed, данните. Чиста функция."""
    lines = []
    if day.get("stale_note"):                                                  # 27.11.2026 (уикенд пакет, т. 7): изчезналите данни — първи, червено (⚠ в началото)
        lines.append(f"⚠ {day['stale_note']}")
    if day.get("market"):                                                      # 23.11.2026 (т. 6): празник / съкратена сесия — първи ред
        lines.append(f"борса: {day['market']}")
    if day.get("opex"):                                                        # 20.11.2026 (т. 5)
        lines.append(f"опции: {day['opex']}")
    for e in day.get("earnings") or []:
        lines.append(f"отчет: {e['ticker']} · {e['name']} — {e['when']}" + (f" (EPS очаквана {e['eps_forecast']}, {e.get('source') or 'Nasdaq'})" if e.get("eps_forecast") else "")      # 17.11.2026: с източника
                     + (" · прогнозна дата (Yahoo)" if e.get("estimate") else "")          # 22.12.2026 (А2): Yahoo isEarningsDateEstimate
                     + (f" · {e['why']}" if e.get("why") else "") + (f" · {e['date_note']}" if e.get("date_note") else ""))
    for f in group_events(day.get("fed") or []):
        lines.append(f"Fed: {f['event']} — {f['time_ny']} Ню Йорк" + (f" ({f['rows'][0]['source']})" if (f.get("rows") or [{}])[0].get("source") else ""))
    # 19.12.2026 (пакет 19.12, Б5): 21.12 и 23.12 в брифа от 18.12 бяха „нищо от следените“, а не се бяха изтеглили (ReadTimeout)
    if day.get("econ_error") and not day.get("econ"):
        lines.append(f"⚠ данните не се изтеглиха ({day['econ_error']})" + (" — Fed е по графика" if day.get("fed") else ""))
    if day.get("earnings_error"):
        lines.append(f"⚠ отчетите не се изтеглиха ({day['earnings_error']})" + (" — показаните са от предишните брифове" if day.get("earnings") else ""))
    if day.get("econ_empty"):
        lines.append("данните на Nasdaq за деня още не са публикувани — Fed е по графика; останалото — в следващия бриф")
    if day.get("econ_note"):                                                   # 04.12.2026 (А9): основните данни — по ForexFactory
        lines.append(f"източник: {day['econ_note']}")
    if day.get("earnings_note"):                                               # 22.12.2026 (пакет 22.12, А2): отчетите — по Yahoo
        lines.append(f"източник: {day['earnings_note']}" + ("" if day.get("earnings") else " — от следените няма отчет в този ден"))
    for g in group_events(day.get("econ") or []):
        r0 = (g.get("rows") or [{}])[0]
        lines.append(f"{g['event']} — {g['time_ny']} Ню Йорк: {econ_value_text(g['rows'])}" + (f" (от {r0['stale_from'][8:10]}.{r0['stale_from'][5:7]})" if r0.get("stale_from") else "")
                     + (" (ForexFactory)" if r0.get("source") == "ForexFactory" else ""))
    return lines


def expectations_for(kind: str, rows: list[dict], source: str = "Nasdaq") -> str:
    """
    16.11.2026 (т. 9): очакванията към заглавие за икономически данни (preopen.econ_kind → CPI / PPI / заетост / JOLTS / ISM / retail sales) от днешния календар:
    „очаквания (Nasdaq): PPI — факт 0.3% · 6.5%; консенсус 0.4% · 6.6%“; без съвпадение / без консенсус → „очаквания: няма данни“. Чиста функция.
    """
    if not kind:
        return "очаквания: няма данни"
    hits = [g for g in group_events([{**r, "kind": key_kind(r["event"])} for r in rows or []]) if g["kind"] == kind]
    hits = [g for g in hits if any(r.get("consensus") for r in g["rows"])]
    if not hits:
        return "очаквания: няма данни"
    return f"очаквания ({source}): " + "; ".join(f"{g['event']} — {econ_value_text(g['rows'])}" for g in hits[:3])

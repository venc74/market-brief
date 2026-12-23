"""
NYSE сесии и празници — ЕДНО място (етап 3, част Б, 20.10.2026). До 20.10 същата логика беше копирана в ~10 модула (setup_rules, bar_freshness, health_monitor,
qm_ep, corp_actions ×2, earnings_move, cot_track, dataroma, thesis_context, backtest) с различни имена и различни граници; тук е всяка семантика веднъж, с
точните граници. Старите имена остават като тънки обвивки — поведението е същото (реплеят: сесиите за всички дати 2024–2028 и 24 брифа — стар ↔ нов код).

Празниците: config.NYSE_HOLIDAYS (официалният календар на nyse.com); ранните затваряния: config.NYSE_EARLY_CLOSES. Сесия = делничен ден, който не е празник.
"""
from __future__ import annotations

import datetime as dt

import numpy as np

import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
import config

_DAY = dt.timedelta(days=1)


def as_date(d) -> dt.date:
    if isinstance(d, dt.datetime):
        return d.date()
    if isinstance(d, dt.date):
        return d
    return dt.date.fromisoformat(str(d)[:10])


def is_session(d) -> bool:
    d = as_date(d)
    return d.weekday() < 5 and d.isoformat() not in config.NYSE_HOLIDAYS


def is_holiday(d) -> bool:
    """23.11.2026 (пакет 23.11, т. 6): делничен ден, в който NYSE е затворена (празник от config.NYSE_HOLIDAYS)."""
    d = as_date(d)
    return d.weekday() < 5 and d.isoformat() in config.NYSE_HOLIDAYS


def holiday_name(d) -> str | None:
    """Името на празника (config.NYSE_HOLIDAY_NAMES); не е празник → None."""
    return config.NYSE_HOLIDAY_NAMES.get(as_date(d).isoformat(), "празник") if is_holiday(d) else None


def early_close(d) -> str | None:
    """Часът на ранното затваряне в Ню Йорк („13:00“, config.NYSE_EARLY_CLOSES); обикновен ден → None."""
    return config.NYSE_EARLY_CLOSES.get(as_date(d).isoformat())


def volume_day(d) -> dict | None:
    """
    22.12.2026 (пакет 22.12, Е5): денят е с надут обем → {"date", "kind": "quarter" | "russell", "text"}; иначе None. Тримесечният падеж — третият петък на
    config.VOLUME_DAY_QUARTER_MONTHS (при празник — сесията преди него: 18.06.2026, четвъртък); Russell — config.RUSSELL_RECON_DATES. Чиста функция.
    """
    try:
        day = as_date(d)
    except Exception:
        return None
    if day.isoformat() in set(config.RUSSELL_RECON_DATES or ()):
        return {"date": day.isoformat(), "kind": "russell", "text": config.VOLUME_DAY_TEXT["russell"]}
    if day.month in config.VOLUME_DAY_QUARTER_MONTHS:
        first = day.replace(day=1)
        fri = first + dt.timedelta(days=(4 - first.weekday()) % 7 + 14)            # третият петък
        exp = fri
        while is_holiday(exp) or exp.weekday() >= 5:
            exp -= dt.timedelta(days=1)
        if day == exp:
            return {"date": day.isoformat(), "kind": "quarter", "text": config.VOLUME_DAY_TEXT["quarter"]}
    return None


def close_minute(d) -> int:
    """
    27.11.2026 (уикенд пакет, т. 1): минутата на затварянето в Ню Йорк — 13:00 в ден с ранно затваряне (config.NYSE_EARLY_CLOSES), иначе 16:00. До 27.11 кодът приемаше 16:00
    навсякъде: след съкратената сесия after-hours между 13:00 и 16:00 щеше да се брои за редовна сесия (затварянето — грешно, гапът след затварянето — грешен).
    """
    hm = early_close(d)
    if hm:
        h, m = hm.split(":")
        return int(h) * 60 + int(m)
    return 16 * 60


def intraday_range(today, back_days: int = 7) -> tuple[str, str]:
    """
    27.11.2026 (уикенд пакет, т. 1 и 3): (start, end) за 5-минутните бари с ЯВНИ дати — от back_days календарни дни преди предишната сесия до утре (end е изключителен).
    С period="2d" / "5d" Yahoo закотвя периода на последния ЦЯЛ търговски ден: на 27.11 (след Thanksgiving) в 09:05 Ню Йорк не върна нито един бар за 27.11 — премаркет за 0 от 918.
    С явни дати върна премаркета (SPY — 65 бара до 09:20; tests/fixtures/yahoo_5m_holiday_2026-11-27.json).
    """
    t = as_date(today)
    return (prev_session(t) - dt.timedelta(days=back_days)).isoformat(), (t + dt.timedelta(days=1)).isoformat()


def closed_days(a, b) -> list[dt.date]:
    """Празниците (делнични затворени дни) от a до b включително."""
    a, b = as_date(a), as_date(b)
    return [a + dt.timedelta(days=i) for i in range((b - a).days + 1) if is_holiday(a + dt.timedelta(days=i))]


def next_session(d) -> dt.date:
    """Първата сесия СТРОГО след d."""
    d = as_date(d) + _DAY
    while not is_session(d):
        d += _DAY
    return d


def prev_session(d) -> dt.date:
    """Последната сесия СТРОГО преди d (брифът е преди отварянето → последната сесия с бар)."""
    d = as_date(d) - _DAY
    while not is_session(d):
        d -= _DAY
    return d


def one_session(a, b) -> bool:
    """
    24.12.2026 (gap-2412): a и b — съседни сесии на NYSE, т.е. промяната b спрямо a е за ЕДНА сесия (Yahoo без 22.12: 23.12 спрямо 21.12 — две). Ден извън календара
    (чужда борса, бар в празник) или грешка → True (не се съди).
    """
    try:
        a, b = as_date(a), as_date(b)
        if not is_session(a) or not is_session(b):
            return True
        return prev_session(b) == a
    except Exception:
        return True


def roll_forward(d) -> dt.date:
    """d, ако е сесия; иначе следващата (срок, паднал в почивен ден → следващият работен ден)."""
    d = as_date(d)
    return d if is_session(d) else next_session(d)


def roll_back(d) -> dt.date:
    """d, ако е сесия; иначе предишната (последната сесия от седмица, чийто петък е празник)."""
    d = as_date(d)
    return d if is_session(d) else prev_session(d)


def next_weekday(d) -> dt.date:
    """Следващият делничен ден СТРОГО след d — празниците НЕ се прескачат (календарната бележка проверява точно него: "утре / в понеделник е празник")."""
    d = as_date(d) + _DAY
    while d.weekday() >= 5:
        d += _DAY
    return d


def sessions_between(a, b) -> int:
    """Брой сесии СТРОГО между a и b (без двата края)."""
    a, b = as_date(a), as_date(b)
    n, d = 0, a + _DAY
    while d < b:
        n += is_session(d)
        d += _DAY
    return n


def sessions_in(a, b, cap_days: int | None = None) -> int:
    """Брой сесии d с a < d <= b (0, ако b <= a). cap_days — горна граница на обхождането в календарни дни (earnings_move: 400)."""
    a, b = as_date(a), as_date(b)
    n, d = 0, a + _DAY
    while d <= b and (cap_days is None or (d - a).days < cap_days):
        n += is_session(d)
        d += _DAY
    return n


def busday_count(a, b) -> int:
    """Брой сесии в [a, b) (numpy.busday_count с празниците на NYSE); a > b → отрицателен брой за [b, a)."""
    a, b = as_date(a), as_date(b)
    hol = sorted(config.NYSE_HOLIDAYS)
    if a <= b:
        return int(np.busday_count(a, b, holidays=hol))
    return -int(np.busday_count(b, a, holidays=hol))


def add_sessions(d, n: int) -> dt.date:
    """Датата, на която се навършват n сесии след d (без самия d)."""
    d, k = as_date(d), 0
    while k < n:
        d += _DAY
        k += is_session(d)
    return d


def session_window(d, n: int) -> list[dt.date]:
    """Първите n сесии, ВКЛЮЧИТЕЛНО d, ако е сесия (иначе от следващата)."""
    d, out = as_date(d), []
    while len(out) < n:
        if is_session(d):
            out.append(d)
        d += _DAY
    return out


def week_last_session(monday) -> dt.date:
    """Последната сесия от седмицата на `monday` (етикетът на седмичния бар на Yahoo): петъкът, назад през празник."""
    d = as_date(monday)
    return roll_back(d + dt.timedelta(days=max(0, 4 - d.weekday())))


def cut_today(bars):
    """
    20.10.2026 (етап 3, решено 20.10): дневните барове на скрийнъра, QM и термометъра — без днешния (частичен при повторен run в хода на сесията; сутрин в 07:30
    няма такъв бар и нищо не се реже). Макро фючърсите НЕ минават оттук — там живата нощна цена с днешна дата е нарочна.
    """
    return complete_bars(bars, dt.date.today())


def complete_bars(bars, today=None):
    """
    Барове с дата < today — днешният бар е ЧАСТИЧЕН при run в хода на сесията (19.10, 18:55 UTC: SPY с обем 22 млн при 64 млн на 16.10). Брифът е преди
    отварянето, затова сутрин нищо не се реже. Без today или празно → както е. Индексът може да е с часова зона (Yahoo .history()).
    """
    if bars is None or today is None or len(bars) == 0:
        return bars
    import pandas as pd
    idx = pd.DatetimeIndex(bars.index)
    if idx.tz is not None:
        idx = idx.tz_localize(None)
    return bars[idx.normalize() < pd.Timestamp(as_date(today))]


def news_window_start(now: dt.datetime | None = None) -> dt.datetime:
    """
    02.11.2026 (поправки след брифа, т. 4): началото на прозореца за новините (UTC) — предишният бриф: часът на брифа (config.BRIEF_TIME_BERLIN, Europe/Berlin) в деня на
    последната NYSE сесия преди днес (днес — по Берлин). Понеделник → петък 07:30 (72 ч); след празник → 48 ч; иначе 24 ч. До 02.11 прозорците бяха фиксирани (24 / 24 / 30 ч)
    и в понеделник 02.11 разказът и наблюдаваните не видяха петъка (Intel, Amazon). now — UTC (за тестове).
    """
    from zoneinfo import ZoneInfo
    berlin = ZoneInfo("Europe/Berlin")
    now = now or dt.datetime.now(dt.timezone.utc)
    last = prev_session(now.astimezone(berlin).date())
    h, m = (int(x) for x in config.BRIEF_TIME_BERLIN.split(":"))
    return dt.datetime(last.year, last.month, last.day, h, m, tzinfo=berlin).astimezone(dt.timezone.utc)


def news_window_hours(now: dt.datetime | None = None, min_hours: float = 0) -> float:
    """Часовете от news_window_start до now, не по-малко от min_hours (крипто — config.CRYPTO_NEWS_HOURS). Закръглени до 0.01."""
    now = now or dt.datetime.now(dt.timezone.utc)
    return round(max(min_hours, (now - news_window_start(now)).total_seconds() / 3600), 2)

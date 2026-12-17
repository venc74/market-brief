"""
17.12.2026 (пакет 17.12, Б7): тримесечното ролване на ES=F / NQ=F (Yahoo — непрекъснат символ).
Реално: ES=F мина от декемврийския (ESZ26) на мартенския договор (ESH27) между 11.12 15:00 и 14.12 08:00 Ню Йорк → карето в 15:05 на 14.12 показа ES +1.26%
(мартенски 7 156.50 срещу декемврийското затваряне 7 067.25), а мартенски срещу мартенски е +0.32% (колкото SPY); базисът между договорите — +0.91%.
NQ=F мина на 14.12 в хода на сесията — денят на смяната не е предвидим. Затова в прозореца преди тримесечния падеж (третият петък на март / юни / септември /
декември, config.FUTURES_ROLL_WINDOW_DAYS календарни дни преди него) промяната се смята по СЛЕДВАЩИЯ договор (ESH27.CME) — и цената, и затварянето от същия
договор, с етикет. Извън прозореца — ES=F както досега. Чисти функции.
"""
from __future__ import annotations

import datetime as dt

import config

_CODES = {3: "H", 6: "M", 9: "U", 12: "Z"}
_MONTH_BG = {3: "мартенския", 6: "юнския", 9: "септемврийския", 12: "декемврийския"}
ROOTS = {"ES=F": "ES", "NQ=F": "NQ"}


def third_friday(y: int, m: int) -> dt.date:
    d = dt.date(y, m, 15)
    return d + dt.timedelta(days=(4 - d.weekday()) % 7)


def roll_window(day) -> dict | None:
    """В прозореца преди тримесечния падеж → {"expiry", "from_month", "to_month", "to_year"}; иначе None."""
    d = dt.date.fromisoformat(str(day)[:10]) if not isinstance(day, dt.date) else day
    for m in (3, 6, 9, 12):
        ex = third_friday(d.year, m)
        if ex - dt.timedelta(days=config.FUTURES_ROLL_WINDOW_DAYS) <= d <= ex:
            nm, ny = (m + 3, d.year) if m < 12 else (3, d.year + 1)
            return {"expiry": ex.isoformat(), "from_month": m, "to_month": nm, "to_year": ny}
    return None


def contracts(day) -> dict[str, str]:
    """{"ES=F": "ESH27.CME", "NQ=F": "NQH27.CME"} в прозореца; иначе {}."""
    w = roll_window(day) if config.FUTURES_ROLL_FIX else None
    if not w:
        return {}
    return {sym: f"{root}{_CODES[w['to_month']]}{str(w['to_year'])[2:]}.CME" for sym, root in ROOTS.items()}


def note(day, contract: str) -> str:
    """„мартенски срещу мартенски (ESH27) — смяна на договора, падеж 18.12“ — цената и затварянето от един договор."""
    w = roll_window(day) or {}
    ex = w.get("expiry", "")
    m = {3: "мартенски", 6: "юнски", 9: "септемврийски", 12: "декемврийски"}.get(w.get("to_month"), "следващ")
    return f"{m} срещу {m} ({contract.replace('.CME', '')}) — смяна на договора, падеж {ex[8:10]}.{ex[5:7]}"

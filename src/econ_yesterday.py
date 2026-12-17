"""
17.12.2026 (пакет 17.12, Б9): ред „Данни вчера“ в макрото — действителните числа на предишната сесия и решението на Fed.
Реално: CPI на 10.12 (−0.1% м/м, +3.7% г/г; базовият +0.2% / +2.9%) беше само в карето в 15:05 на 10.12 и после — никъде; решението на Fed на 09.12
(3.75–4.00% → 4.00–4.25%) не беше никъде — само косвено в плочката IORB 3.90 → 4.15%.
Източници: карето в 15:05 на предишната сесия (data/preopen/<дата>.json — числата от BLS / FRED / календара), календарът на Nasdaq за деня (събитията
след 09:05 Ню Йорк — фактът; мрежа, подава се отвън) и FRED DFEDTARL / DFEDTARU (целевият диапазон) за деня на решение по config.FOMC_MEETINGS. Чисти функции.
"""
from __future__ import annotations

import datetime as dt
import json

import config

_dm = lambda iso: f"{iso[8:10]}.{iso[5:7]}"
_WD = ("понеделник", "вторник", "сряда", "четвъртък", "петък", "събота", "неделя")


def fomc_decision_day(day: str) -> bool:
    return any(day == b for _, b in config.FOMC_MEETINGS)


def fed_decision(day: str, fred_l: list | None, fred_u: list | None) -> dict | None:
    """Ден на решение → {"text", "before", "after", "change_bp"} по целевия диапазон (стойността в деня и на следващия ден); иначе / без данни → None."""
    if not fomc_decision_day(day):
        return None
    lo, up = dict(fred_l or []), dict(fred_u or [])
    nxt = (dt.date.fromisoformat(day) + dt.timedelta(days=1)).isoformat()
    try:
        b, a = (lo[day], up[day]), (lo[nxt], up[nxt])
    except KeyError:
        return {"text": f"Fed ({_dm(day)}): решението — FRED още няма целевия диапазон след него", "before": None, "after": None, "change_bp": None}
    ch = round((a[1] - b[1]) * 100)
    rng = lambda x: f"{x[0]:.2f}–{x[1]:.2f}%"
    what = ("без промяна — " + rng(a)) if ch == 0 else (f"{'+' if ch > 0 else '−'}{abs(ch) / 100:.2f} п.п. → {rng(a)} (беше {rng(b)})")
    return {"text": f"Fed ({_dm(day)}): лихвата {what} · FRED DFEDTARL / DFEDTARU", "before": list(b), "after": list(a), "change_bp": ch}


def from_preopen(doc: dict | None) -> list[dict]:
    """Излезлите с число от карето в 15:05 → [{event, actual, consensus, source}]."""
    out = []
    for x in ((doc or {}).get("econ_today") or {}).get("released") or []:
        if x.get("actual"):
            out.append({k: x.get(k) for k in ("event", "actual", "consensus", "source", "period", "time_ny")})
    return out


def from_calendar(rows: list[dict] | None, have: set) -> list[dict]:
    """Ключовите събития от календара на Nasdaq за деня с факт, които карето няма (след 09:05 Ню Йорк)."""
    from src import econ_calendar
    out = []
    for r in rows or []:
        ev = str(r.get("event") or "")
        if r.get("actual") and econ_calendar.key_kind(ev) and ev not in have:
            out.append({"event": ev, "actual": r["actual"], "consensus": r.get("consensus"), "source": "Nasdaq", "time_ny": r.get("time_ny")})
            have.add(ev)
    return out


def build(day: str, preopen_doc: dict | None, calendar_rows: list[dict] | None = None, fred_l=None, fred_u=None, today: str | None = None) -> dict:
    """→ {"date", "rows", "fed", "text"}; без нищо → text None."""
    rows = from_preopen(preopen_doc)
    rows += from_calendar(calendar_rows, {r["event"] for r in rows})
    fed = fed_decision(day, fred_l, fred_u)
    parts = []
    for r in rows:
        c = f" (консенсус {r['consensus']})" if r.get("consensus") else ""
        parts.append(f"{r['event']} {r['actual']}{c}")
    srcs = sorted({str(r.get("source") or "").split(" ")[0] for r in rows if r.get("source")})
    text = None
    d = dt.date.fromisoformat(day)
    y = not today or (dt.date.fromisoformat(today) - d).days == 1                  # понеделник / след празник — „от последната сесия (петък)“ (Д1)
    head = f"Данни вчера ({_dm(day)})" if y else f"Данни от последната сесия ({_dm(day)}, {_WD[d.weekday()]})"
    if parts or fed:
        text = (f"{head}: " + "; ".join(parts) + (f" — {', '.join(srcs)}" if srcs else "") if parts else f"{head}: без излезли ключови данни с число") + \
               (f" · {fed['text']}" if fed else "")
    return {"date": day, "rows": rows, "fed": fed, "text": text}


def load_preopen(day: str) -> dict | None:
    try:
        return json.loads((config.DATA_DIR / "preopen" / f"{day}.json").read_text(encoding="utf-8"))
    except Exception:
        return None


def collect(today: str, calendar_fn=None, fred_fn=None) -> dict:
    """Сутрешният бриф: предишната сесия → build. calendar_fn(day) — Nasdaq; fred_fn(ids, day) — econ_actuals.fetch_fred. Провал на източник → без него."""
    from src import sessions
    day = sessions.prev_session(dt.date.fromisoformat(today)).isoformat()
    cal, fl, fu = None, None, None
    if calendar_fn is not None:
        try:
            cal = calendar_fn(dt.date.fromisoformat(day))
        except Exception as e:
            print(f"[econ] календарът за {day}: {type(e).__name__}: {e}")
    if fred_fn is not None and fomc_decision_day(day):
        try:
            f = fred_fn(["DFEDTARL", "DFEDTARU"], dt.date.fromisoformat(day))
            fl, fu = f.get("DFEDTARL"), f.get("DFEDTARU")
        except Exception as e:
            print(f"[econ] FRED целевият диапазон: {type(e).__name__}: {e}")
    return build(day, load_preopen(day), cal, fl, fu, today=today)

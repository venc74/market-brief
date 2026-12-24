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


def on_day(event: str, day: str, official: dict | None = None) -> bool:
    """
    24.12.2026 (dates-2912, т. 3): излязло ли е събитието в деня по официалния график (release_dates.official — сверено или без график → да; преместено → само ако е
    в същия ден). Реално: карето от 24.12 записа молбите като излезли на 24.12, а те излязоха на 23.12 — „Данни от последната сесия (24.12)“ на 28.12 не бива да ги брои.
    """
    if not config.ENABLE_RELEASE_DATES:
        return True
    try:
        from src import release_dates
        o = release_dates.official(str(event or ""), day, official)
        return o["status"] != "moved" or o["date"] == day
    except Exception:
        return True


def _calendar(day: str) -> dict:
    """Календарът на седмицата в сутрешния бриф на деня (data/<ден>.json); без него → {}."""
    try:
        return json.loads((config.DATA_DIR / f"{day}.json").read_text(encoding="utf-8")).get("week_calendar") or {}
    except Exception:
        return {}


def from_preopen(doc: dict | None, day: str | None = None, official: dict | None = None) -> list[dict]:
    """Излезлите с число от карето в 15:05 → [{event, actual, consensus, source}]. 24.12.2026 (dates-2912): с day — само излезлите в деня по официалния график."""
    out = []
    for x in ((doc or {}).get("econ_today") or {}).get("released") or []:
        if day and not on_day(x.get("event"), day, official):
            continue
        if x.get("actual"):
            out.append({k: x.get(k) for k in ("event", "actual", "consensus", "source", "period", "time_ny") + tuple(k for k in ("unit", "mom") if x.get(k))
                        + (("previous", "previous_from") if x.get("previous_from") else ())})        # 23.12.2026 (пакет 23.12-б, т. 1): ревизираното предишно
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


_NOT_YET = "източниците още нямат числото"


def fred_late(misses: list[dict]) -> str | None:
    """
    23.12.2026 (пакет 28.12, Г2): кои липсващи числа са закъснение на FRED (серията още не е обновена) → „FRED още не е обновил серията за GDP (последно 25.11)“;
    няма такива → None. По бележката от econ_actuals („FRED A191RL1Q225SBEA: последно обновена на 25.11 …“ / „FRED X: последното е за октомври 2026“). Чиста функция.
    """
    late, dates = _late(misses)
    if not late:
        return None
    names = ", ".join(dict.fromkeys(late))
    return f"FRED още не е обновил серията за {names}" + (f" (последно {', '.join(dict.fromkeys(dates))})" if dates else "")


def _late(misses: list[dict] | None) -> tuple[list[str], list[str]]:
    """([събитията, които FRED още не е обновил], [датите на последното обновяване])."""
    import re
    late, dates = [], []
    for m in misses or []:
        note = str(m.get("note") or "")
        mm = re.search(r"FRED \S+: последно обновена на (\d\d\.\d\d)", note)
        if mm or re.search(r"FRED \S+: последното е за ", note):
            late.append(m["event"])
            if mm:
                dates.append(mm.group(1))
    return late, dates


def _why_missing(misses: list[dict], errors: list[str] | None) -> str:
    """Причината, кратко: грешките на източниците + „FRED: не се изтегли“; без грешка — източниците още нямат числото.
    23.12.2026 (пакет 28.12, Г2): закъснението на FRED — първо (на 24.12 щеше да е „без число: GDP (Nasdaq: TimeoutError)“, а причината е FRED)."""
    why = ([fred_late(misses)] if fred_late(misses) else []) + list(errors or [])
    if any("не се изтегли" in str(m.get("note") or "") and "FRED" in str(m.get("note") or "") for m in misses):
        why.append("FRED: не се изтегли")
    return "; ".join(dict.fromkeys(why)) or _NOT_YET


def build(day: str, preopen_doc: dict | None, calendar_rows: list[dict] | None = None, fred_l=None, fred_u=None, today: str | None = None,
          extra: list[dict] | None = None, missing: list[dict] | None = None, errors: list[str] | None = None, no_key: bool = False,
          official: dict | None = None) -> dict:
    """
    → {"date", "rows", "fed", "text", "missing", "errors"}. 19.12.2026 (пакет 19.12, А2): редът излиза ВИНАГИ — на 18.12 го нямаше (Nasdaq: ReadTimeout, грешката само в лога;
    карето от 17.12 — без числа). extra — числата от резервите (Nasdaq / BLS / FRED през econ_actuals.collect); missing — очакваните събития без число; errors — „Nasdaq: ReadTimeout“;
    no_key — сутрешният календар за деня се е изтеглил и няма ключови събития.
    """
    from src import econ_actuals
    rows = from_preopen(preopen_doc, day, official)                                # 24.12.2026 (dates-2912): само излезлите в деня
    have = {r["event"] for r in rows}
    rows += [r for r in extra or [] if r["event"] not in have]
    rows += from_calendar([r for r in calendar_rows or [] if on_day(r.get("event"), day, official)], {r["event"] for r in rows})
    fed = fed_decision(day, fred_l, fred_u)
    got = {r["event"] for r in rows}
    miss = [m for m in missing or [] if m["event"] not in got]
    parts = []
    for r in rows:
        u = r.get("unit") if str(r.get("unit") or "").startswith("млн.") else None
        inner = [f"консенсус {econ_actuals.with_unit(r['consensus'], u)}"] if r.get("consensus") else []
        if r.get("previous_from"):                                                  # 23.12.2026 (пакет 23.12-б, т. 1): „предишно 632, ревизирано от 701“
            inner.append(f"предишно {econ_actuals.bare(r.get('previous'))}, ревизирано от {econ_actuals.bare(r['previous_from'])}")
        c = f" ({'; '.join(inner)})" if inner else ""
        parts.append(f"{r['event']} {econ_actuals.with_unit(r['actual'], u)}" + (f", {r['mom']}" if r.get("mom") else "") + c)
    srcs = sorted({str(r.get("source") or "").split(" ")[0] for r in rows if r.get("source")})
    d = dt.date.fromisoformat(day)
    y = not today or (dt.date.fromisoformat(today) - d).days == 1                  # понеделник / след празник — „от последната сесия (петък)“ (Д1)
    head = f"Данни вчера ({_dm(day)})" if y else f"Данни от последната сесия ({_dm(day)}, {_WD[d.weekday()]})"
    names = ", ".join(dict.fromkeys(m["event"] for m in miss))
    if parts:
        text = f"{head}: " + "; ".join(parts) + (f" — {', '.join(srcs)}" if srcs else "") + (f" · без число: {names} ({_why_missing(miss, errors)})" if miss else "")
    elif miss and _why_missing(miss, errors) == _NOT_YET:
        text = f"{head}: без число: {names} ({_NOT_YET})"
    elif miss and set(m["event"] for m in miss) <= set(_late(miss)[0]):                 # 23.12.2026 (Г2): само закъснение на FRED — не „не се изтеглиха“
        text = f"{head}: без число: {names} ({_why_missing(miss, errors)})"
    elif miss or (errors and not no_key):
        text = f"{head}: не се изтеглиха ({_why_missing(miss, errors)})" + (f" — по календара: {names}" if names else "")
    elif no_key:
        text = f"{head}: няма ключови данни по календара"
    else:
        text = f"{head}: без излезли ключови данни с число"
    text += f" · {fed['text']}" if fed else ""
    return {"date": day, "rows": rows, "fed": fed, "text": text, "missing": [m["event"] for m in miss], "errors": list(errors or [])}


def load_preopen(day: str) -> dict | None:
    try:
        return json.loads((config.DATA_DIR / "preopen" / f"{day}.json").read_text(encoding="utf-8"))
    except Exception:
        return None


def expected_rows(day: str, preopen_doc: dict | None = None) -> list[dict]:
    """
    19.12.2026 (А2): ключовите събития за деня по календара на СУТРЕШНИЯ му бриф (data/<ден>.json); без него — от карето в 15:05. Липсващи / нечетими → [].
    24.12.2026 (dates-2912, т. 3): по официалната дата — и събитията от другите дни на същия календар, които по графика излизат в деня (молбите от 24.12 → 23.12 в брифа
    от 23.12, записан преди сверката); преместените от деня — не.
    """
    wc = _calendar(day)
    off = wc.get("official")
    rows = []
    try:
        for d in wc.get("days") or []:
            for r in d.get("econ") or []:
                if (d.get("date") == day and on_day(r.get("event"), day, off)) or (d.get("date") != day and _moved_to(r.get("event"), d.get("date"), day, off)):
                    rows.append(r)
    except Exception:
        rows = []
    et = (preopen_doc or {}).get("econ_today") or {}
    return [dict(r) for r in rows] or [dict(r) for r in (et.get("released") or []) + [u for u in et.get("upcoming") or [] if u.get("event") and not u.get("fed")]
                                       if on_day(r.get("event"), day, off)]


def _moved_to(event, cal_day, day: str, official: dict | None) -> bool:
    """Събитието от календара на cal_day излиза по официалния график в day."""
    if not config.ENABLE_RELEASE_DATES or not cal_day:
        return False
    try:
        from src import release_dates
        o = release_dates.official(str(event or ""), cal_day, official)
        return o["status"] == "moved" and o["date"] == day
    except Exception:
        return False


def no_key_events(day: str) -> bool:
    """Календарът на сутрешния бриф за деня се е изтеглил (econ_n реда за САЩ) и няма ключови събития → True; празен / неизтеглен / без бриф → False."""
    try:
        wc = json.loads((config.DATA_DIR / f"{day}.json").read_text(encoding="utf-8")).get("week_calendar") or {}
        d = next(x for x in wc.get("days") or [] if x.get("date") == day)
        return bool(d.get("econ_n")) and not d.get("econ")
    except Exception:
        return False


def failed(today: str, error: str) -> dict:
    """Стъпката пропадна — пак ред, никога липса (А2)."""
    return {"date": None, "rows": [], "fed": None, "text": f"Данни вчера: не се изтеглиха ({error})", "missing": [], "errors": [error]}


def collect(today: str, calendar_fn=None, fred_fn=None, bls_fn=None, rows: list[dict] | None = None) -> dict:
    """
    Сутрешният бриф: предишната сесия → build. calendar_fn(day) — Nasdaq (19.12.2026, А2: с един повторен опит); fred_fn(ids, day) — econ_actuals.fetch_fred; bls_fn — fetch_bls.
    Очакваните събития (expected_rows) без число в карето минават през econ_actuals.collect — същите резерви като в 15:05 (Nasdaq → BLS → FRED). Провал на източник — в реда.
    """
    from src import sessions, econ_actuals, econ_calendar
    day = sessions.prev_session(dt.date.fromisoformat(today)).isoformat()
    d0 = dt.date.fromisoformat(day)
    pre = load_preopen(day)
    off = _calendar(day).get("official")                                             # 24.12.2026 (dates-2912): официалните графици от брифа на деня
    cal, fl, fu, errors = None, None, None, []
    for k in range(2 if calendar_fn is not None else 0):
        try:
            cal = calendar_fn(d0)
            errors = []
            break
        except Exception as e:
            from src import econ_calendar as _ecn
            errors = [f"Nasdaq: {_ecn.err_name(e)}"]                              # 22.12.2026 (А5): и „не е питан (2 таймаута по-рано)“
            print(f"[econ] календарът за {day} (опит {k + 1}): {type(e).__name__}: {e}")
    have = {r["event"] for r in from_preopen(pre, day, off)}
    want = [r for r in (expected_rows(day, pre) if rows is None else rows) if r.get("event") not in have and econ_calendar.key_kind(str(r.get("event") or ""))]
    extra, missing = [], []
    if want:
        try:
            res = econ_actuals.collect(d0, "23:59", want, (lambda _: cal) if cal is not None else None, bls_fn, fred_fn=fred_fn, official=off)
            extra = [{k: x.get(k) for k in ("event", "actual", "consensus", "source", "period", "time_ny") + tuple(k for k in ("unit", "mom") if x.get(k))
                      + (("previous", "previous_from") if x.get("previous_from") else ())} for x in res.get("released") or [] if x.get("actual")]
            missing = [{"event": x["event"], "note": x.get("note")} for x in res.get("released") or [] if not x.get("actual")]
            if res.get("bls_error"):
                errors.append(f"BLS: {str(res['bls_error']).split(':')[0]}")
        except Exception as e:
            print(f"[econ] резервите за {day}: {type(e).__name__}: {e}")
            errors.append(type(e).__name__)
            missing = [{"event": r["event"], "note": None} for r in want]
    if fred_fn is not None and fomc_decision_day(day):
        try:
            f = fred_fn(["DFEDTARL", "DFEDTARU"], d0)
            fl, fu = f.get("DFEDTARL"), f.get("DFEDTARU")
        except Exception as e:
            print(f"[econ] FRED целевият диапазон: {type(e).__name__}: {e}")
    return build(day, pre, cal, fl, fu, today=today, extra=extra, missing=missing, errors=errors, no_key=no_key_events(day), official=off)

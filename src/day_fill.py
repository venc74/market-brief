"""
23.12.2026 (пакет 23.12, А1 / А5): денят БЕЗ цена от Yahoo.

Реално (23.12, 07:30–09:00 Берлин): обичайната заявка за дневни бари (period=…) връща за 22.12 ред с Open / High / Low и обем, но БЕЗ Close — 916 от 917 тикъра
(SPY: Open 728.90, обем 41,289,498, Close NaN). Отделна заявка САМО за деня (start=22.12, end=23.12) връща пълния бар (SPY Close 728.70) — 915 от 917 (без MO, TTWO).
Редът без цена объркваше уредите: bar_assembly.patch() гледаше само последната дата (22.12 „го има“ → сглобеният бар не се слага), SPY тренд — „без данни“,
distribution days — pct NaN и „не е distribution day“, IEI/HYG — „без данни“.

Правилото: ред без цена = липсващ ден, навсякъде. В застоял ден (първата проверка на bar_freshness не намира деня) main.run слага обвивка около
yfinance TickerBase.history (през него минават и yf.download, и Ticker.history — един вход за всички дневни заявки):
  • втората заявка (bar_freshness.second_request) е намерила деня → редът без цена (или липсващият ред) се попълва от отделна заявка само за деня за този тикър
    (кеш по тикър и auto_adjust; празен отговор → редът се маха);
  • не го е намерила → редът без цена се маха (денят е липсващ — сглобеният бар за SPY / QQQ и банерът за застоял ден го казват).
В обикновен ден обвивката не се слага — нищо не се променя. reset() — в началото на всяко main.run.

  apply(df, sym, day, fill_row) — чиста функция върху един дневен DataFrame;
  install(day, fill) / reset() / active();
  summary() — {"day", "fill", "filled": [...], "missing": [...], "dropped": [...]} за brief["bar_freshness"]["day_fill"] и одита.

23.12.2026 вечерта (gap-2312): дупка В СРЕДАТА. Реално (23.12, 20:46 Берлин): заявката с period= връща 17, 18, 21, 23.12 — 22.12 го НЯМА; start=19.12 — 22.12 без Close;
отделната заявка само за 22.12 (start / end) — празна („possibly delisted“), а 60-мин. и 5-мин. бари за 22.12 има. probe гледа само последния бар → „ok“, скрийнърът
маха реда с dropna() и промяната за 23.12 обхваща две сесии. bar_freshness.gap_check намира липсващите сесии в последните BAR_GAP_SESSIONS (без празниците)
и пита за всяка отделна заявка за деня; install(..., gaps={ден: намерен ли е}) попълва и тях (липсващ ред в средата — вмъкнат), а ненамереният ден — махнат.
UNCHECKED {дата: причина} — денят без бар и следващата сесия: distribution days и дневното движение за тях са „не е проверен“ (main го задава).
"""
from __future__ import annotations

import datetime as dt
import math
import threading

ACTIVE: dict = {}
CACHE: dict = {}
STATS: dict = {"filled": set(), "dropped": set()}
GSTATS: dict = {}                       # gap-2312: {ден в средата: {"filled": set(), "dropped": set()}}
UNCHECKED: dict = {}                    # gap-2312: {дата: причина} — сесиите, за които дневната промяна не е проверена (денят без бар и следващата)
_LOCK = threading.Lock()
_ORIG = None
PRICE_COLS = ("Open", "High", "Low", "Close", "Adj Close", "Volume")


def _isnan(v) -> bool:
    try:
        return v is None or math.isnan(float(v))
    except (TypeError, ValueError):
        return False


def _day_of(ts) -> str:
    return (ts.tz_localize(None) if getattr(ts, "tzinfo", None) is not None else ts).date().isoformat()


def priced(df):
    """Само редовете с цена (Close) — ред без Close е липсващ ден. Без колона Close / празно → df както е."""
    try:
        if df is None or len(df) == 0 or "Close" not in df.columns:
            return df
        keep = df["Close"].notna()
        if bool(keep.all()):
            return df
        out = df[keep].copy()
        out.attrs.update(df.attrs)
        return out
    except Exception:
        return df


def apply(df, sym: str, day: str, fill_row=None, covers: bool = True):
    """
    Един дневен DataFrame (индекс — дати). Редът за `day` без Close → попълнен от fill_row(sym) ({колона: стойност} или None); без ред за `day`, а последният е преди него
    и заявката покрива деня (covers) → добавен. fill_row None / празно → редовете без Close се махат (priced). → (df, "filled" | "dropped" | None). Чиста функция.
    """
    import pandas as pd
    if df is None or len(df) == 0 or "Close" not in df.columns:
        return df, None
    try:
        idx = pd.DatetimeIndex(df.index)
        days = [_day_of(t) for t in idx]
        row = fill_row(sym) if fill_row else None
        if row and not _isnan(row.get("Close")):
            out = df.copy()
            if day in days:
                i = days.index(day)
                if not _isnan(out["Close"].iloc[i]):
                    return priced(df), None
                for c in PRICE_COLS:
                    if c in out.columns and c in row and _isnan(out[c].iloc[i]):
                        out.iloc[i, out.columns.get_loc(c)] = row[c]
                out.attrs.update(df.attrs)
                return priced(out), "filled"
            if covers and days and (days[-1] < day or days[0] < day):              # gap-2312: и липсващ ред в средата (days[0] < day < days[-1])
                ts = pd.Timestamp(day)
                ts = ts.tz_localize(idx.tz) if idx.tz is not None else ts
                new = {c: (row.get(c) if c in PRICE_COLS else (0.0 if c in ("Dividends", "Stock Splits", "Capital Gains") else float("nan"))) for c in out.columns}
                out.loc[ts] = [new[c] for c in out.columns]
                out = out.sort_index()
                out.attrs.update(df.attrs)
                return priced(out), "filled"
            return priced(df), None
        before = len(df)
        out = priced(df)
        return out, ("dropped" if len(out) < before else None)
    except Exception as e:
        print(f"[day_fill] {sym}: {type(e).__name__}: {e}")
        return df, None


def apply_gap(df, sym: str, day: str, fill_row=None, covers: bool = True):
    """
    gap-2312: дупка В СРЕДАТА — пипа се само редът за `day`: без Close → попълнен от fill_row(sym) или махнат; липсващ ред между първата и последната дата → добавен от fill_row.
    Другите редове остават както са (последният дневен бар на Токио / Тайван идва с Close = NaN, а цената е в метаданните — 23.12 вечерта обвивката го махаше
    и наблюдаваните 6324.T / 2049.TW паднаха на 22.12). → (df, "filled" | "dropped" | None). Чиста функция.
    """
    import pandas as pd
    if df is None or len(df) == 0 or "Close" not in df.columns:
        return df, None
    try:
        idx = pd.DatetimeIndex(df.index)
        days = [_day_of(t) for t in idx]
        at = [i for i, d in enumerate(days) if d == day]
        if at and all(not _isnan(df["Close"].iloc[i]) for i in at):
            return df, None
        if not at and not (covers and days and days[0] < day < days[-1]):
            return df, None
        row = fill_row(sym) if fill_row else None
        out = df.copy()
        if row and not _isnan(row.get("Close")):
            if at:
                for i in at:
                    for c in PRICE_COLS:
                        if c in out.columns and c in row and _isnan(out[c].iloc[i]):
                            out.iloc[i, out.columns.get_loc(c)] = row[c]
            else:
                ts = pd.Timestamp(day)
                ts = ts.tz_localize(idx.tz) if idx.tz is not None else ts
                new = {c: (row.get(c) if c in PRICE_COLS else (0.0 if c in ("Dividends", "Stock Splits", "Capital Gains") else float("nan"))) for c in out.columns}
                out.loc[ts] = [new[c] for c in out.columns]
                out = out.sort_index()
            out.attrs.update(df.attrs)
            return out, "filled"
        if not at:
            return df, None
        keep = [i for i in range(len(days)) if not (days[i] == day and _isnan(df["Close"].iloc[i]))]
        out = df.iloc[keep].copy()
        out.attrs.update(df.attrs)
        return out, "dropped"
    except Exception as e:
        print(f"[day_fill] {sym}: {type(e).__name__}: {e}")
        return df, None


def active() -> bool:
    return bool(ACTIVE.get("day") or ACTIVE.get("gaps"))


def unchecked(day) -> str | None:
    """gap-2312: причината, ако дневната промяна за `day` (ISO или дата) не е проверена — денят без бар или следващата сесия; иначе None."""
    try:
        return UNCHECKED.get(str(day)[:10])
    except Exception:
        return None


def set_unchecked(gaps: list | None, expected: str | None = None) -> dict:
    """gap-2312: от bar_freshness.gap_check()["gaps"] — ненамереният ден и следващата сесия (до очакваната) → UNCHECKED. → UNCHECKED."""
    from src import sessions as _ss
    UNCHECKED.clear()
    for g in gaps or []:
        if g.get("fill"):
            continue
        d = g["day"]
        why = f"Yahoo няма дневния бар за {d[8:10]}.{d[5:7]}"
        UNCHECKED[d] = why
        nx = _ss.next_session(dt.date.fromisoformat(d)).isoformat()
        if not expected or nx <= expected:
            UNCHECKED.setdefault(nx, f"{why} — промяната за {nx[8:10]}.{nx[5:7]} би обхванала две сесии")
    return dict(UNCHECKED)


def _covers(args, kwargs, day: str) -> bool:
    """Покрива ли заявката деня: period (без start / end) — да; end — по-късен от деня."""
    end = kwargs.get("end", args[3] if len(args) > 3 else None)
    if end is None:
        return True
    try:
        return str(end)[:10] > day
    except Exception:
        return False


def _interval(args, kwargs) -> str:
    return str(kwargs.get("interval", args[1] if len(args) > 1 else "1d"))


def install(day: str | None, fill: bool, gaps: dict | None = None) -> None:
    """
    Обвивката около TickerBase.history за застоял ден. fill — втората заявка е намерила деня (попълване по тикър); иначе — само махане на редовете без цена.
    gap-2312: gaps — {ден в средата: намерен ли е от отделната заявка} (bar_freshness.gap_check); същото правило за всеки от тях. day None — само дупките.
    """
    global _ORIG
    reset()
    gaps = {g: bool(f) for g, f in (gaps or {}).items() if g and g != day}
    if not day and not gaps:
        return
    try:
        from yfinance.base import TickerBase
    except Exception as e:
        print(f"[day_fill] обвивката не се сложи: {type(e).__name__}: {e}")
        return
    ACTIVE.update(day=day, fill=bool(fill), gaps=gaps)
    for g in gaps:
        GSTATS[g] = {"filled": set(), "dropped": set()}
    _ORIG = TickerBase.history
    orig = _ORIG

    def one(tkr, adj, day):
        key = (tkr.ticker, bool(adj)) if day == ACTIVE.get("day") else (tkr.ticker, bool(adj), day)
        nxt = (dt.date.fromisoformat(day) + dt.timedelta(days=1)).isoformat()
        with _LOCK:
            if key in CACHE:
                return CACHE[key]
        try:
            d = orig(tkr, start=day, end=nxt, interval="1d", auto_adjust=adj, actions=False)
            d = priced(d)
            r = {c: float(d[c].iloc[-1]) for c in PRICE_COLS if d is not None and len(d) and c in d.columns} if d is not None and len(d) and _day_of(d.index[-1]) == day else None
        except Exception as e:
            print(f"[day_fill] {tkr.ticker}: втората заявка за {day}: {type(e).__name__}: {e}")
            r = None
        with _LOCK:
            CACHE[key] = r
        return r

    def history(self, *args, **kwargs):
        df = orig(self, *args, **kwargs)
        if not active() or _interval(args, kwargs) != "1d":
            return df
        adj = kwargs.get("auto_adjust", args[6] if len(args) > 6 else True)
        out = df
        for g, gf in sorted((ACTIVE.get("gaps") or {}).items()):                 # gap-2312: дупките в средата — първо, по реда на датите
            out, what = apply_gap(out, self.ticker, g, (lambda s, g=g: one(self, adj, g)) if gf else None, covers=_covers(args, kwargs, g))
            if what:
                with _LOCK:
                    GSTATS[g][what].add(self.ticker)
        if ACTIVE.get("day"):
            out, what = apply(out, self.ticker, day, (lambda s: one(self, adj, day)) if ACTIVE.get("fill") else None, covers=_covers(args, kwargs, day))
            if what:
                with _LOCK:
                    STATS[what].add(self.ticker)
        return out

    TickerBase.history = history
    if day:
        print(f"[day_fill] застоял ден: редовете без цена за {day} — {'попълват се от отделна заявка за деня' if fill else 'се махат (денят е липсващ)'}")
    for g, gf in sorted(gaps.items()):
        print(f"[day_fill] дупка в историята: {g} — {'попълва се от отделна заявка за деня' if gf else 'отделната заявка е празна — редът се маха, денят и следващият: „не е проверен“'}")


def reset() -> None:
    """Махане на обвивката и кеша (началото на всяко main.run)."""
    global _ORIG
    if _ORIG is not None:
        try:
            from yfinance.base import TickerBase
            TickerBase.history = _ORIG
        except Exception:
            pass
    _ORIG = None
    ACTIVE.clear()
    CACHE.clear()
    GSTATS.clear()
    UNCHECKED.clear()
    for v in STATS.values():
        v.clear()


def summary() -> dict:
    """За brief["bar_freshness"]["day_fill"]: денят, режимът и тикърите (попълнени / без цена и във втората заявка / махнат ред)."""
    if not active():
        return {}
    missing = sorted({k[0] for k, v in CACHE.items() if v is None and len(k) == 2})        # втората заявка за тикъра — без цена (23.12: MO, TTWO)
    out = {"day": ACTIVE.get("day"), "fill": ACTIVE.get("fill", False), "filled": sorted(STATS["filled"]), "missing": missing, "dropped": sorted(STATS["dropped"])}
    if ACTIVE.get("gaps"):                                                                # gap-2312: дупките в средата
        out["gaps"] = [{"day": g, "fill": gf, "filled": len(GSTATS[g]["filled"]), "dropped": len(GSTATS[g]["dropped"]),
                        "missing": sorted({k[0] for k, v in CACHE.items() if v is None and len(k) == 3 and k[2] == g})[:30]} for g, gf in sorted(ACTIVE["gaps"].items())]
    if UNCHECKED:
        out["unchecked"] = dict(sorted(UNCHECKED.items()))
    return out

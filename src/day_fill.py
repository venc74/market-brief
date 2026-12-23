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
"""
from __future__ import annotations

import datetime as dt
import math
import threading

ACTIVE: dict = {}
CACHE: dict = {}
STATS: dict = {"filled": set(), "dropped": set()}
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
            if covers and days and days[-1] < day:
                ts = pd.Timestamp(day)
                ts = ts.tz_localize(idx.tz) if idx.tz is not None else ts
                new = {c: (row.get(c) if c in PRICE_COLS else (0.0 if c in ("Dividends", "Stock Splits", "Capital Gains") else float("nan"))) for c in out.columns}
                out.loc[ts] = [new[c] for c in out.columns]
                out.attrs.update(df.attrs)
                return out, "filled"
            return priced(df), None
        before = len(df)
        out = priced(df)
        return out, ("dropped" if len(out) < before else None)
    except Exception as e:
        print(f"[day_fill] {sym}: {type(e).__name__}: {e}")
        return df, None


def active() -> bool:
    return bool(ACTIVE.get("day"))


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


def install(day: str, fill: bool) -> None:
    """Обвивката около TickerBase.history за застоял ден. fill — втората заявка е намерила деня (попълване по тикър); иначе — само махане на редовете без цена."""
    global _ORIG
    reset()
    try:
        from yfinance.base import TickerBase
    except Exception as e:
        print(f"[day_fill] обвивката не се сложи: {type(e).__name__}: {e}")
        return
    ACTIVE.update(day=day, fill=bool(fill))
    _ORIG = TickerBase.history
    orig = _ORIG
    nxt = (dt.date.fromisoformat(day) + dt.timedelta(days=1)).isoformat()

    def one(tkr, adj):
        key = (tkr.ticker, bool(adj))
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
        if not ACTIVE.get("day") or _interval(args, kwargs) != "1d":
            return df
        adj = kwargs.get("auto_adjust", args[6] if len(args) > 6 else True)
        out, what = apply(df, self.ticker, day, (lambda s: one(self, adj)) if ACTIVE.get("fill") else None, covers=_covers(args, kwargs, day))
        if what:
            with _LOCK:
                STATS[what].add(self.ticker)
        return out

    TickerBase.history = history
    print(f"[day_fill] застоял ден: редовете без цена за {day} — {'попълват се от отделна заявка за деня' if fill else 'се махат (денят е липсващ)'}")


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
    for v in STATS.values():
        v.clear()


def summary() -> dict:
    """За brief["bar_freshness"]["day_fill"]: денят, режимът и тикърите (попълнени / без цена и във втората заявка / махнат ред)."""
    if not ACTIVE.get("day"):
        return {}
    missing = sorted({k[0] for k, v in CACHE.items() if v is None})                       # втората заявка за тикъра — без цена (23.12: MO, TTWO)
    return {"day": ACTIVE["day"], "fill": ACTIVE.get("fill", False), "filled": sorted(STATS["filled"]), "missing": missing, "dropped": sorted(STATS["dropped"])}

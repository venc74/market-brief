"""
17.12.2026 (пакет 17.12, А5): дневен бар, сглобен от 5-минутните, когато Yahoo не е обновил дневния (16.12: бар за 15.12 нямаше и след изчакването).

Реално (сверено на 17.12 срещу истинските дневни бари за 15 и 16.12): Open / High / Low съвпадат до центове, Close — до $0.19 (закриващият търг не е
в 5-мин. бари), обемът е 62–91% от дневния (без закриващия търг и част от извънборсовите сделки) → обемът НЕ е сравним с дневния. Затова patch()
мащабира обема на сглобения бар по съотношението „дневен / 5-мин.“ на предишната сесия — сравнението „обем над предходния“ (distribution days) става
5-мин. срещу 5-мин. на същата основа.

Ползват го: термометърът (SPY тренд), distribution days (SPY / QQQ), „денят на пазара“ (макрото) — config.BAR_ASSEMBLY_SYMBOLS. Скрийнърът, картите и
книгите остават по последния бар на Yahoo (банерът го казва). Graceful: всяка грешка → без сглобяване (както досега).
"""
from __future__ import annotations

import datetime as dt

import config
from src import sessions as _ss

LABEL = "дневният бар е сглобен от 5-мин."
PATCHES: dict[str, list[dict]] = {}          # {sym: [{"date", "Open", "High", "Low", "Close", "Volume", "n_bars", "expected_bars", "prev_volume_5m"}]}


def _regular(m5, day: str):
    """Само редовната сесия на деня (09:30 до затварянето — 13:00 в съкратена сесия), по часа на Ню Йорк."""
    import pandas as pd
    idx = pd.DatetimeIndex(m5.index)
    idx = idx.tz_convert("America/New_York") if idx.tz is not None else idx
    mins = idx.hour * 60 + idx.minute
    keep = (idx.strftime("%Y-%m-%d") == day) & (mins >= 9 * 60 + 30) & (mins < _ss.close_minute(day))
    return m5[keep]


def assemble(m5, day: str) -> dict | None:
    """5-мин. бари → дневен бар за day: {date, Open, High, Low, Close, Volume (сборът на 5-мин.), n_bars, expected_bars}; под BAR_ASSEMBLY_MIN_SHARE от баровете → None."""
    try:
        x = _regular(m5.dropna(subset=["Close"]), day)
        exp = (_ss.close_minute(day) - (9 * 60 + 30)) // 5
        if len(x) < config.BAR_ASSEMBLY_MIN_SHARE * exp:
            return None
        return {"date": day, "Open": float(x["Open"].iloc[0]), "High": float(x["High"].max()), "Low": float(x["Low"].min()), "Close": float(x["Close"].iloc[-1]),
                "Volume": float(x["Volume"].sum()), "n_bars": int(len(x)), "expected_bars": int(exp)}
    except Exception as e:
        print(f"[bar_assembly] {day}: {type(e).__name__}: {e}")
        return None


def prepare(days: list[str], symbols=None, fetch=None) -> dict:
    """
    Сглобява days (липсващите сесии) за symbols (config.BAR_ASSEMBLY_SYMBOLS) → PATCHES; и 5-мин. обема на предишната сесия (основата за обема).
    fetch(sym, start, end) → 5-мин. DataFrame (по подразбиране Yahoo с ЯВНИ дати — sessions.intraday_range). → {sym: [дати]} — какво се сглоби.
    """
    PATCHES.clear()
    if not days or not config.ENABLE_BAR_ASSEMBLY:
        return {}
    if fetch is None:
        import yfinance as yf
        fetch = lambda s, a, b: yf.Ticker(s).history(start=a, end=b, interval="5m", prepost=False)
    out = {}
    for sym in symbols or config.BAR_ASSEMBLY_SYMBOLS:
        try:
            first = _ss.prev_session(min(days)).isoformat()
            m5 = fetch(sym, first, (_ss.as_date(max(days)) + dt.timedelta(days=1)).isoformat())
            rows, prev5 = [], assemble(m5, first)
            for d in sorted(days):
                r = assemble(m5, d)
                if not r:
                    break                                                      # без дупки: следващият ден не се лепи без предишния
                r["prev_volume_5m"] = prev5["Volume"] if prev5 else None
                rows.append(r)
                prev5 = r
            if rows:
                PATCHES[sym] = rows
                out[sym] = [r["date"] for r in rows]
        except Exception as e:
            print(f"[bar_assembly] {sym}: {type(e).__name__}: {e}")
    if out:
        print(f"[bar_assembly] сглобени от 5-мин.: {out}")
    return out


def patch(hist, sym: str):
    """
    Дневните бари на sym + сглобените след последния им ден (hist.attrs["assembled"] = [дати]). Обемът — мащабиран по „дневен / 5-мин.“ на предишната
    сесия (без него — NaN: обемът на сглобения бар не се сравнява). Без сглобено или грешка → hist както е. 23.12.2026 (А1): редовете без Close се махат ВИНАГИ
    (до 23.12 ред с обем и без цена за 22.12 „беше“ последният ден → сглобеният бар не се слагаше: SPY тренд „без данни“, distribution days — NaN).
    """
    from src.day_fill import priced
    hist = priced(hist)                                                           # 23.12.2026 (А1): ред без Close (22.12 — обем без цена) е липсващ ден, не „денят го има“
    rows = PATCHES.get(sym) or []
    if hist is None or not rows or len(hist) == 0:
        return hist
    try:
        import pandas as pd
        idx = pd.DatetimeIndex(hist.index)
        last = (idx.tz_localize(None) if idx.tz is not None else idx)[-1].date().isoformat()
        new = [r for r in rows if r["date"] > last]
        if not new:
            return hist
        out, prev_daily, done = hist.copy(), (float(hist["Volume"].iloc[-1]) if "Volume" in hist.columns else None), []
        for r in new:
            vol = (r["Volume"] * prev_daily / r["prev_volume_5m"]) if (prev_daily and r.get("prev_volume_5m")) else float("nan")
            ts = pd.Timestamp(r["date"]).tz_localize(idx.tz) if idx.tz is not None else pd.Timestamp(r["date"])
            row = {c: float("nan") for c in out.columns}
            row.update({k: v for k, v in (("Open", r["Open"]), ("High", r["High"]), ("Low", r["Low"]), ("Close", r["Close"]), ("Volume", vol)) if k in out.columns})
            out.loc[ts] = row
            prev_daily, done = vol, done + [r["date"]]
        out.attrs["assembled"] = done
        return out
    except Exception as e:
        print(f"[bar_assembly] patch {sym}: {type(e).__name__}: {e}")
        return hist


def patch_close(series, sym: str):
    """Същото за серия от затваряния (денят на пазара)."""
    import pandas as pd
    try:
        p = patch(pd.DataFrame({"Close": series}), sym)
        s = p["Close"]
        s.attrs["assembled"] = p.attrs.get("assembled") or []
        return s
    except Exception:
        return series


def note(days: list[str] | None) -> str:
    """„дневният бар е сглобен от 5-мин. (15.12)“ или ""."""
    return f"{LABEL[:-1]} ({', '.join(f'{d[8:10]}.{d[5:7]}' for d in days)})" if days else ""

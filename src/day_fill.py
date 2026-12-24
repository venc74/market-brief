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

24.12.2026 (gap-2412, т. 1): дупката се попълва ПЪРВО от НАШИЯ запис (src/bar_record.py — проверените бари от предишните пускания или брифът, проверил деня), после от
отделната заявка към Yahoo; ред от записа — със сверката за сплит / дивидент след деня (bar_record.row_for, т. 4). Обвивката се слага във ВСЯКО пускане (BAR_RECORD):
в обикновен ден само записва (bar_record.capture) — кадрите не се пипат. unchecked(ден, тикър) — None за тикър, чийто ред за дупката е попълнен (в кадъра без корекция).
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
UNCHECKED_GAP: dict = {}                # gap-2412: {дата от UNCHECKED: денят на дупката} — за проверката по тикър
RECORDS: dict = {}                      # gap-2412: {ден на дупката: нашият запис (bar_record.load)}
UFSTATS: dict = {}                      # fixes-2812 (т. 1): последният ден по тикър в обикновен ден — {"record", "retry", "missing": set(), "skipped": {тикър: защо}}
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


def apply_gap(df, sym: str, day: str, fill_row=None, covers: bool = True, rec_row=None):
    """
    gap-2312: дупка В СРЕДАТА — пипа се само редът за `day`: без Close → попълнен от fill_row(sym) или махнат; липсващ ред между първата и последната дата → добавен от fill_row.
    Другите редове остават както са (последният дневен бар на Токио / Тайван идва с Close = NaN, а цената е в метаданните — 23.12 вечерта обвивката го махаше
    и наблюдаваните 6324.T / 2049.TW паднаха на 22.12). → (df, "filled" | "record" | "dropped" | None). Чиста функция.
    gap-2412: rec_row(sym, prev, nxt) — ПЪРВО нашият запис (prev / nxt — затварянията на Yahoo преди и след деня в този кадър, за сверката); без ред → fill_row (Yahoo).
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
        row, what = None, "filled"
        if rec_row:
            cl = df["Close"]
            prev = next((float(cl.iloc[i]) for i in range(len(days) - 1, -1, -1) if days[i] < day and not _isnan(cl.iloc[i])), None)
            nxt = next((float(cl.iloc[i]) for i in range(len(days)) if days[i] > day and not _isnan(cl.iloc[i])), None)
            row = rec_row(sym, prev, nxt)
            what = "record" if row and not _isnan(row.get("Close")) else "filled"
            row = row if what == "record" else None
        if row is None:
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
            return out, what
        if not at:
            return df, None
        keep = [i for i in range(len(days)) if not (days[i] == day and _isnan(df["Close"].iloc[i]))]
        out = df.iloc[keep].copy()
        out.attrs.update(df.attrs)
        return out, "dropped"
    except Exception as e:
        print(f"[day_fill] {sym}: {type(e).__name__}: {e}")
        return df, None


def apply_last(df, sym: str, day: str, rec_fn=None, fill_fn=None, covers: bool = True):
    """
    fixes-2812 (т. 1, 24.12.2026): обикновен ден (пробата е видяла деня), а този кадър го няма — ред за `day` без Close или последният ред е предишната сесия (и заявката
    покрива деня). Първо rec_fn(sym, prev) → (ред, бележка) — каквото пускането вече е записало (bar_record.latest_row); после fill_fn(sym) — отделна заявка за деня.
    → (df, "record" | "retry" | "missing" | None, бележка). Без ред → кадърът както е (потребителите махат реда без Close). Чиста функция.
    """
    import pandas as pd
    from src import sessions as _ss
    if df is None or len(df) == 0 or "Close" not in df.columns:
        return df, None, ""
    try:
        idx = pd.DatetimeIndex(df.index)
        days = [_day_of(t) for t in idx]
        cl = df["Close"]
        at = [i for i, d in enumerate(days) if d == day]
        if at and all(not _isnan(cl.iloc[i]) for i in at):
            return df, None, ""
        if not at and not (covers and days[-1] == _ss.prev_session(dt.date.fromisoformat(day)).isoformat()):
            return df, None, ""
        prev = next((float(cl.iloc[i]) for i in range(len(days) - 1, -1, -1) if days[i] < day and not _isnan(cl.iloc[i])), None)
        row, what, note = None, None, ""
        if rec_fn:
            row, note = rec_fn(sym, prev)
            what = "record" if row and not _isnan(row.get("Close")) else None
        if what is None:
            row = fill_fn(sym) if fill_fn else None
            what = "retry" if row and not _isnan(row.get("Close")) else "missing"
        if what == "missing":
            return df, what, note
        out = df.copy()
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
        return out, what, note
    except Exception as e:
        print(f"[day_fill] {sym}: последният ден: {type(e).__name__}: {e}")
        return df, None, ""


def ufill_summary() -> dict:
    """fixes-2812 (т. 1): за brief["bar_freshness"]["universe_fill"] — денят и тикърите: от записа на пускането / от отделната заявка / без бар и в нея; {} — не е включено."""
    if not ACTIVE.get("ufill"):
        return {}
    with _LOCK:
        u = {k: (set(v) if isinstance(v, set) else dict(v)) for k, v in UFSTATS.items()}
    miss = sorted(u.get("missing", set()) - u.get("record", set()) - u.get("retry", set()))
    return {"day": ACTIVE["ufill"], "record": len(u.get("record", ())), "retry": len(u.get("retry", ())), "missing_n": len(miss), "missing": miss[:40],
            "skipped": dict(sorted((u.get("skipped") or {}).items())[:20])}


def active() -> bool:
    return bool(ACTIVE.get("day") or ACTIVE.get("gaps"))


def unchecked(day, sym: str | None = None, adj: bool = False) -> str | None:
    """
    gap-2312: причината, ако дневната промяна за `day` (ISO или дата) не е проверена — денят без бар или следващата сесия; иначе None.
    gap-2412: sym — None, ако редът на тикъра за дупката е попълнен в кадъра със същата корекция (adj; дневните промени са по цената — без корекция).
    """
    try:
        d = str(day)[:10]
        r = UNCHECKED.get(d)
        if r and sym and (sym, bool(adj)) in (GSTATS.get(UNCHECKED_GAP.get(d)) or {}).get("modes", ()):
            return None
        return r
    except Exception:
        return None


def filled_from_record(day, sym: str, adj: bool | None = None) -> bool:
    """gap-2412: попълнен ли е редът на тикъра за деня на дупката от нашия запис (adj None — в която и да е форма)."""
    g = (GSTATS.get(str(day)[:10]) or {}).get("record_modes") or set()
    return any(s == sym and (adj is None or a == bool(adj)) for s, a in g)


def record_label(day) -> str:
    """gap-2412: „нашия запис на 23.12 (брифът, преизчислен в 15:05)“ за деня на дупката; без запис → ""."""
    from src import bar_record
    return bar_record.label(RECORDS.get(str(day)[:10]))


def set_unchecked(gaps: list | None, expected: str | None = None) -> dict:
    """gap-2312: от bar_freshness.gap_check()["gaps"] — ненамереният ден и следващата сесия (до очакваната) → UNCHECKED. → UNCHECKED."""
    from src import sessions as _ss
    UNCHECKED.clear()
    UNCHECKED_GAP.clear()
    for g in gaps or []:
        if g.get("fill"):
            continue
        d = g["day"]
        why = f"Yahoo няма дневния бар за {d[8:10]}.{d[5:7]}"
        UNCHECKED[d] = why
        UNCHECKED_GAP[d] = d
        nx = _ss.next_session(dt.date.fromisoformat(d)).isoformat()
        if not expected or nx <= expected:
            if nx not in UNCHECKED:
                UNCHECKED[nx] = f"{why} — промяната за {nx[8:10]}.{nx[5:7]} би обхванала две сесии"
                UNCHECKED_GAP[nx] = d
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


def install(day: str | None, fill: bool, gaps: dict | None = None, records: dict | None = None, capture: bool = False, ufill: str | None = None) -> None:
    """
    Обвивката около TickerBase.history за застоял ден. fill — втората заявка е намерила деня (попълване по тикър); иначе — само махане на редовете без цена.
    gap-2312: gaps — {ден в средата: намерен ли е от отделната заявка} (bar_freshness.gap_check); същото правило за всеки от тях. day None — само дупките.
    gap-2412: records — {ден на дупката: нашият запис} (първо от него); capture — записът на проверените бари (bar_record.capture) и в обикновен ден.
    fixes-2812 (т. 1): ufill — последната сесия в обикновен ден (пробата я е видяла): тикър, чийто кадър я няма — от записа на пускането, после отделна заявка (apply_last).
    """
    global _ORIG
    reset()
    gaps = {g: bool(f) for g, f in (gaps or {}).items() if g and g != day}
    ufill = ufill if (ufill and not day) else None
    if not day and not gaps and not capture and not ufill:
        return
    try:
        from yfinance.base import TickerBase
    except Exception as e:
        print(f"[day_fill] обвивката не се сложи: {type(e).__name__}: {e}")
        return
    ACTIVE.update(day=day, fill=bool(fill), gaps=gaps, capture=bool(capture), ufill=ufill)
    UFSTATS.update({"record": set(), "retry": set(), "missing": set(), "skipped": {}})
    RECORDS.update({g: r for g, r in (records or {}).items() if g in gaps and r})
    for g in gaps:
        GSTATS[g] = {"filled": set(), "dropped": set(), "record": set(), "modes": set(), "record_modes": set(), "scaled": {}, "skipped": {}}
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

    def rec(tkr, adj, g, prev, nxt):
        """gap-2412: редът от нашия запис (bar_record.row_for — сверката от т. 4); бележката — в GSTATS."""
        from src import bar_record
        try:
            row, note = bar_record.row_for(RECORDS.get(g), tkr, bool(adj), prev, nxt)
        except Exception as e:
            row, note = None, f"{type(e).__name__}: {e}"
        with _LOCK:
            if note.startswith("div"):
                GSTATS[g]["scaled"][tkr] = note
            elif note and note not in ("same", "pct"):
                GSTATS[g]["skipped"].setdefault(tkr, note)
        return row

    def history(self, *args, **kwargs):
        df = orig(self, *args, **kwargs)
        if _interval(args, kwargs) != "1d" or not (active() or ACTIVE.get("capture") or ACTIVE.get("ufill")):
            return df
        adj = bool(kwargs.get("auto_adjust", args[6] if len(args) > 6 else True))
        out, from_rec = df, set()
        for g, gf in sorted((ACTIVE.get("gaps") or {}).items()):                 # gap-2312: дупките в средата — първо, по реда на датите
            out, what = apply_gap(out, self.ticker, g, (lambda s, g=g: one(self, adj, g)) if gf else None, covers=_covers(args, kwargs, g),
                                  rec_row=(lambda s, p, n, g=g: rec(self.ticker, adj, g, p, n)) if g in RECORDS else None)     # gap-2412: първо нашият запис
            if what:
                with _LOCK:
                    if what == "record":
                        from_rec.add(g)
                        GSTATS[g]["record"].add(self.ticker)
                        GSTATS[g]["record_modes"].add((self.ticker, adj))
                    GSTATS[g]["filled" if what == "record" else what].add(self.ticker)
                    if what != "dropped":
                        GSTATS[g]["modes"].add((self.ticker, adj))
        if ACTIVE.get("day"):
            out, what = apply(out, self.ticker, day, (lambda s: one(self, adj, day)) if ACTIVE.get("fill") else None, covers=_covers(args, kwargs, day))
            if what:
                with _LOCK:
                    STATS[what].add(self.ticker)
        uf = ACTIVE.get("ufill")
        if uf and self.ticker and not any(ch in self.ticker for ch in ("=", ".")):  # fixes-2812 (т. 1): последният ден по тикър (без чуждите борси и фючърсите — друг календар)
            from src import bar_record
            out, what, note = apply_last(out, self.ticker, uf, lambda s, p: bar_record.latest_row(s, uf, adj, p), lambda s: one(self, adj, uf), covers=_covers(args, kwargs, uf))
            if what:
                with _LOCK:
                    UFSTATS[what].add(self.ticker)
                    if note and what != "record":
                        UFSTATS["skipped"].setdefault(self.ticker, note)
        if ACTIVE.get("capture"):                                               # gap-2412: проверените бари на Yahoo (без попълнените от нашия запис)
            from src import bar_record
            bar_record.capture(out, self.ticker, adj, exclude=from_rec)
        return out

    TickerBase.history = history
    for g, r in sorted(RECORDS.items()):
        from src import bar_record
        print(f"[day_fill] дупка {g}: първо от {bar_record.label(r)} — {', '.join(sorted({s for m in ('any', 'adj', 'raw', 'raw_pct') for s in (r.get(m) or {})})[:12])}"
              f"{' …' if sum(len(r.get(m) or {}) for m in ('adj', 'raw')) > 12 else ''}")
    if ufill:
        print(f"[day_fill] последната сесия {ufill}: тикър без нея в кадъра — от записа на пускането, после отделна заявка за деня")
    if day:
        print(f"[day_fill] застоял ден: редовете без цена за {day} — {'попълват се от отделна заявка за деня' if fill else 'се махат (денят е липсващ)'}")
    for g, gf in sorted(gaps.items()):
        print(f"[day_fill] дупка в историята: {g} — {'попълва се от отделна заявка за деня' if gf else 'отделната заявка е празна — ' + ('тикърите извън нашия запис: ' if g in RECORDS else '') + 'редът се маха, денят и следващият: „не е проверен“'}")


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
    UNCHECKED_GAP.clear()
    RECORDS.clear()
    UFSTATS.clear()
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
                        "missing": sorted({k[0] for k, v in CACHE.items() if v is None and len(k) == 3 and k[2] == g})[:30],
                        **({"record": {"label": record_label(g), "n": len(GSTATS[g]["record"]), "tickers": sorted(GSTATS[g]["record"])[:40],      # gap-2412
                                       "scaled": dict(sorted(GSTATS[g]["scaled"].items())[:30]), "skipped": dict(sorted(GSTATS[g]["skipped"].items())[:30])}}
                           if g in RECORDS else {})} for g, gf in sorted(ACTIVE["gaps"].items())]
    if UNCHECKED:
        out["unchecked"] = dict(sorted(UNCHECKED.items()))
    return out

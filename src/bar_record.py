"""
24.12.2026 (gap-2412, т. 1 и т. 4): НАШИЯТ запис на проверените дни.

Случаят: 22.12.2026 е проверен от нас — брифът от 23.12 (преизчислен в 14:05 Берлин с пълния бар от отделната заявка) има SPY 728.70 (−0.38%), QQQ 669.19 (−1.30%),
обемът под предходния — не е distribution day. Вечерта на 23.12 Yahoo вече НЯМА 22.12 (нито в обичайната заявка, нито в отделната) и gap-2312 връщаше деня
на „не е проверен“. Затова: всяко пускане пази дневните бари от Yahoo (с цена и обем) за последните BAR_RECORD_BACK сесии, а дупка в средата се попълва ПЪРВО
от нашия запис, после от Yahoo (day_fill.apply_gap → rec_row).

  capture(df, sym, adj)     — от всеки дневен кадър на Yahoo (обвивката на day_fill): редовете с цена и обем за дните в DAYS (без чужди борси / фючърси / валути —
                              други календари); поотделно с и без корекцията за дивидентите (auto_adjust), защото в деня на ex-дивидент двете се различават;
  save()                    — data/bar_record/<ден>.json: първият проверен запис остава, новите тикъри се добавят; пазят се BAR_RECORD_KEEP_SESSIONS сесии;
  load(day)                 — записът за деня; ден отпреди записа (или без SPY в него) — от брифа, който го е проверил (seed_from_brief);
  row_for(rec, sym, adj, prev, nxt) — редът за попълване с проверката от т. 4 (сплит / дивидент след деня — сравнение със съседните затваряния).

Форматът на файла: {"day", "recorded": {"first", "last"}, "raw": {тикър: [o, h, l, c, v, pc, ac]}, "adj": {…}} — pc е предишното затваряне в същия кадър (за сверката
по-късно), ac — Adj Close (само без корекцията). Брифът като източник: {"source": "brief", "brief": дата, "any": {SPY / QQQ: {c, pc, pct, vol_up, dd}},
"raw_pct": {индекси и сектори: промяната за деня по цената}, "verdict": {SPY / QQQ: присъдата за distribution day}}.
"""
from __future__ import annotations

import datetime as dt
import json
import math
import pathlib
import threading

import config
from src import sessions as _ss

RECORD: dict = {}            # {ден: {"raw": {тикър: ред}, "adj": {…}}} — записаното в това пускане
DAYS: set = set()            # дните, които се записват в това пускане (последните BAR_RECORD_BACK сесии до последната завършена)
LOADED: dict = {}            # {ден: запис} — кеш за пускането
_LOCK = threading.Lock()
_SKIP = ("=", ".")           # ES=F, EURUSD=X, 6324.T, 2049.TW — друг календар
ERROR: list = []             # 24.12.2026: грешка при подготовката в main (set_days / присъдата) — брифът върви без записа; стъпката „bar_record“ я казва (банер)


def _num(v):
    try:
        f = float(v)
        return None if math.isnan(f) else f
    except (TypeError, ValueError):
        return None


def _dm(d: str) -> str:
    return f"{d[8:10]}.{d[5:7]}"


def reset() -> None:
    with _LOCK:
        RECORD.clear()
        DAYS.clear()
        LOADED.clear()
        ERROR.clear()


def set_days(last_day: str | None, back: int | None = None) -> list[str]:
    """Дните за запис: last_day (последната завършена сесия) и BAR_RECORD_BACK − 1 сесии преди нея. → списъкът. Не вдига (24.12): грешка → без запис днес, ERROR → банер."""
    DAYS.clear()
    if not last_day:
        return []
    try:
        back = back or config.BAR_RECORD_BACK
        d, out = dt.date.fromisoformat(str(last_day)[:10]), []
        if not _ss.is_session(d):
            d = _ss.prev_session(d)
        for _ in range(max(1, back)):
            out.append(d.isoformat())
            d = _ss.prev_session(d)
    except Exception as e:
        ERROR.append(f"дните за запис: {type(e).__name__}: {e}")
        print(f"[bar_record] ⚠ {ERROR[-1]} — днес без запис")
        return []
    DAYS.update(out)
    return sorted(out)


def last_complete(now: dt.datetime | None = None) -> str:
    """
    24.12.2026 (rec-2412): последната ПРИКЛЮЧИЛА сесия по часовника на Ню Йорк — днешната само ако от затварянето (13:00 в съкратен ден) са минали
    config.BAR_RECORD_NOW_AFTER_CLOSE_MIN минути; иначе предишната. При отворена борса днешният (частичен) бар не се записва. Чиста функция (часовникът — now).
    """
    from zoneinfo import ZoneInfo
    ny = (now or dt.datetime.now(dt.timezone.utc)).astimezone(ZoneInfo("America/New_York"))
    d = ny.date()
    if _ss.is_session(d) and ny.hour * 60 + ny.minute >= _ss.close_minute(d) + config.BAR_RECORD_NOW_AFTER_CLOSE_MIN:
        return d.isoformat()
    return _ss.prev_session(d).isoformat()


def _now_tickers(base: pathlib.Path, day: str) -> dict:
    """
    Тикърите по режим: последните BAR_RECORD_BACK записа ПРЕДИ деня с поне BAR_RECORD_NOW_MIN_TICKERS — каквото брифът тегли (обединението по режим: 24.12.2026 — брифът в
    нощното обновяване на Yahoo записа 23.12 с 743 тикъра в adj срещу 943 за 22.12; само последният запис би свил списъка завинаги); иначе универсът на деня. + BAR_RECORD_NOW_CORE.
    """
    out, used = None, []
    for p in sorted((x for x in base.glob("20??-??-??.json") if x.stem < day), reverse=True):
        r = _read(p) or {}
        if len(r.get("raw") or {}) + len(r.get("adj") or {}) >= config.BAR_RECORD_NOW_MIN_TICKERS:
            out = out or {"raw": set(), "adj": set(), "from": p.stem}
            for m in ("raw", "adj"):
                out[m] |= set(r.get(m) or {})
            used.append(p.stem)
            if len(used) >= max(1, config.BAR_RECORD_BACK):
                break
    if out is not None:
        out["files"] = sorted(used)
    if out is None:
        uni = (_read(pathlib.Path(config.DATA_DIR) / config.UNIVERSE_CACHE_NAME) or {}).get("tickers") or []
        out = {"raw": set(uni), "adj": set(uni), "from": "universe"}
    for m in ("raw", "adj"):
        out[m] = sorted(t for t in out[m] | set(config.BAR_RECORD_NOW_CORE) if t and not any(ch in t for ch in _SKIP))
    return out


def _download(tickers: list[str], start: str, end: str, adj: bool) -> dict:
    """yf.download за партида (явни дати) → {тикър: кадър}. Празен тикър — няма го."""
    import pandas as pd
    import yfinance as yf
    raw = yf.download(list(tickers), start=start, end=end, interval="1d", auto_adjust=adj, actions=False, group_by="ticker", threads=True, progress=False)
    if raw is None or len(raw) == 0:
        return {}
    if not isinstance(raw.columns, pd.MultiIndex):
        return {tickers[0]: raw} if len(tickers) == 1 else {}
    return {t: raw[t].dropna(how="all") for t in raw.columns.get_level_values(0).unique() if t in set(tickers)}


def record_now(now: dt.datetime | None = None, base=None, fetch=None) -> dict:
    """
    24.12.2026 (rec-2412): записът БЕЗ бриф — последните BAR_RECORD_BACK приключили сесии (last_complete) за тикърите на последния запис, двата режима;
    всеки ден от прозореца (set_days) вече е записан (SPY и ≥ BAR_RECORD_NOW_FULL_SHARE от тикърите на предишните записи, в двата режима) → нищо (за секунди); непълен (бриф
    в нощното обновяване на Yahoo) → допълва липсващите (първият запис печели — записаното не се пипа). fetch(тикъри, start, end, adj) → {тикър: кадър} (тестовете го подменят).
    → save(...) + {"day", "tickers_from", "incomplete", "fetched": {режим: {"asked", "rows", "failed"}}} или {"day", "skipped"}.
    """
    base = pathlib.Path(base or config.BAR_RECORD_DIR)
    day = last_complete(now)
    tk = _now_tickers(base, day)
    reset()
    days = set_days(day)
    if not days:
        return {"day": day, "error": "; ".join(ERROR) or "без дни за запис"}

    def full(d):
        cur = _read(_path(d, base)) or {}
        return all("SPY" in (cur.get(m) or {}) and len(cur.get(m) or {}) >= config.BAR_RECORD_NOW_FULL_SHARE * len(tk[m]) for m in ("adj", "raw"))
    short = [d for d in days if not full(d)]                                    # 24.12.2026: целият прозорец — и по-ранен непълен ден (23.12 в adj) се допълва
    if not short:
        reset()
        return {"day": day, "skipped": f"{_dm(min(days))}–{_dm(day)} вече са записани"}
    start = (dt.date.fromisoformat(min(days)) - dt.timedelta(days=10)).isoformat()
    end = (dt.date.fromisoformat(day) + dt.timedelta(days=1)).isoformat()
    fetch = fetch or _download
    stat = {}
    for mode, adj in (("raw", False), ("adj", True)):
        names, rows, failed = tk[mode], 0, 0
        for i in range(0, len(names), config.BAR_RECORD_NOW_CHUNK):
            part = names[i:i + config.BAR_RECORD_NOW_CHUNK]
            try:
                frames = fetch(part, start, end, adj) or {}
            except Exception as e:
                print(f"[bar_record] партида {i // config.BAR_RECORD_NOW_CHUNK + 1} ({mode}): {type(e).__name__}: {e}")
                failed += len(part)
                continue
            for t, df in frames.items():
                rows += capture(df, t, adj)
        stat[mode] = {"asked": len(names), "rows": rows, "failed": failed}
    out = save(base, now)
    return {**out, "day": day, "tickers_from": tk["from"], "incomplete": short, "fetched": stat}


def verdicts(recs: dict) -> dict:
    """{ден на дупката: запис} → {SPY / QQQ: {ден: {pct, vol_up, dd, from}}} за entry_timing.KNOWN_DD. Не вдига (24.12): грешка → {} (денят — „не е проверен“), ERROR → банер."""
    out = {}
    try:
        for d, r in (recs or {}).items():
            for s, v in ((r or {}).get("verdict") or {}).items():
                out.setdefault(s, {})[d] = {**v, "from": label(r)}
    except Exception as e:
        ERROR.append(f"присъдата от записа: {type(e).__name__}: {e}")
        print(f"[bar_record] ⚠ {ERROR[-1]} — distribution days за деня на дупката: „не е проверен“")
        return {}
    return out


def _day_of(ts) -> str:
    return (ts.tz_localize(None) if getattr(ts, "tzinfo", None) is not None else ts).date().isoformat()


def capture(df, sym: str, adj: bool, exclude=()) -> int:
    """
    Редовете с цена и обем за дните в DAYS → RECORD[ден]["adj" | "raw"][sym] = [o, h, l, c, v, pc, ac] (първият в пускането остава). exclude — дните, попълнени от
    НАШИЯ запис в този кадър (не се презаписват като проверени от Yahoo). → броят записани редове. Без DAYS / чужд тикър / празно → 0.
    """
    if not DAYS or not sym or any(ch in sym for ch in _SKIP) or df is None or len(df) == 0 or "Close" not in df.columns:
        return 0
    try:
        df = df.iloc[-(len(DAYS) + 8):]                                         # записват се само последните сесии — опашката стига (и е бързо при period=2y)
        days = [_day_of(t) for t in df.index]
        n = 0
        cols = df.columns
        for i, d in enumerate(days):
            if d not in DAYS or d in exclude:
                continue
            c, v = _num(df["Close"].iloc[i]), _num(df["Volume"].iloc[i]) if "Volume" in cols else None
            if c is None or c <= 0 or v is None:
                continue
            pc = None
            if i > 0 and days[i - 1] == _ss.prev_session(dt.date.fromisoformat(d)).isoformat():
                pc = _num(df["Close"].iloc[i - 1])
            g = lambda k: (round(x, 4) if (x := _num(df[k].iloc[i])) is not None else None) if k in cols else None
            row = [g("Open"), g("High"), g("Low"), round(c, 4), int(v), round(pc, 4) if pc else None]
            if not adj and "Adj Close" in cols:
                row.append(g("Adj Close"))
            with _LOCK:
                slot = RECORD.setdefault(d, {}).setdefault("adj" if adj else "raw", {})
                if sym not in slot:
                    slot[sym] = row
                    n += 1
        return n
    except Exception as e:
        print(f"[bar_record] {sym}: {type(e).__name__}: {e}")
        return 0


def _path(day: str, base=None) -> pathlib.Path:
    return pathlib.Path(base or config.BAR_RECORD_DIR) / f"{day}.json"


def _read(p: pathlib.Path) -> dict | None:
    try:
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
    except Exception as e:
        print(f"[bar_record] {p.name}: не се прочете ({type(e).__name__}: {e})")
        return None


def _dump(rec: dict) -> str:
    """Един тикър на ред — малки разлики в git."""
    out = ["{", f' "day": {json.dumps(rec["day"])},', f' "recorded": {json.dumps(rec.get("recorded") or {}, sort_keys=True)},']
    modes = [m for m in ("adj", "raw") if rec.get(m)]
    for j, m in enumerate(modes):
        items = sorted(rec[m].items())
        out.append(f' "{m}": {{')
        out += [f'  {json.dumps(k)}: {json.dumps(v, separators=(",", ":"))}' + ("," if i < len(items) - 1 else "") for i, (k, v) in enumerate(items)]
        out.append(" }" + ("," if j < len(modes) - 1 else ""))
    if not modes:
        out[-1] = out[-1].rstrip(",")
    out.append("}")
    return "\n".join(out) + "\n"


def save(base=None, now: dt.datetime | None = None) -> dict:
    """
    Записаното в пускането → data/bar_record/<ден>.json (сливане: първият проверен ред остава, новите тикъри — добавени; без нищо ново — файлът не се пипа);
    после — само последните BAR_RECORD_KEEP_SESSIONS сесии (по-старите файлове се махат). → {"days": {ден: {"added", "total"}}, "removed": [...], "bytes": общо}.
    """
    base = pathlib.Path(base or config.BAR_RECORD_DIR)
    now = (now or dt.datetime.now(dt.timezone.utc)).replace(microsecond=0).isoformat()
    out = {"days": {}, "removed": [], **({"error": "; ".join(ERROR)} if ERROR else {})}       # 24.12.2026: подготовката в main е паднала → стъпката — „провал“ (банер)
    with _LOCK:
        snap = {d: {m: dict(v) for m, v in r.items()} for d, r in RECORD.items()}
    if not snap:
        return out
    base.mkdir(parents=True, exist_ok=True)
    for day, r in sorted(snap.items()):
        p = _path(day, base)
        old = _read(p) or {"day": day, "recorded": {}}
        added = 0
        for m in ("adj", "raw"):
            for sym, row in (r.get(m) or {}).items():
                if sym not in old.setdefault(m, {}):
                    old[m][sym] = row
                    added += 1
        total = sum(len(old.get(m) or {}) for m in ("adj", "raw"))
        if added:
            old["recorded"] = {**(old.get("recorded") or {}), "last": now}
            old["recorded"].setdefault("first", now)
            p.write_text(_dump(old), encoding="utf-8")
        out["days"][day] = {"added": added, "total": total}
    files = sorted(x for x in base.glob("????-??-??.json"))
    if files:
        newest = dt.date.fromisoformat(files[-1].stem)
        d = newest
        for _ in range(max(1, config.BAR_RECORD_KEEP_SESSIONS) - 1):
            d = _ss.prev_session(d)
        for f in files:
            if f.stem < d.isoformat():
                f.unlink()
                out["removed"].append(f.stem)
    out["bytes"] = sum(f.stat().st_size for f in base.glob("????-??-??.json"))
    return out


# ── брифът като източник (ден отпреди записа) ──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────

def _verified_in(b: dict, day: str) -> bool:
    """Брифът е проверил деня: distribution days за SPY — последният ден е `day`, с цена и обем (не „не е проверен“), барът — не сглобен от 5-мин."""
    try:
        dd = b.get("distribution_days") or {}
        last = ((dd.get("changes") or {}).get("SPY") or {}).get("last") or {}
        if last.get("date") != day or last.get("unchecked") or last.get("pct") is None:
            return False
        if "сглобен" in str(dd.get("label") or ""):
            return False
        asm = (b.get("bar_freshness") or {}).get("assembled") or {}
        if day in json.dumps(asm):
            return False
        return True
    except Exception:
        return False


def seed_from_brief(day: str, base=None, max_days: int = 7) -> dict | None:
    """
    Денят от брифа, който го е проверил (първият по дата след деня, до max_days; преизчисленият бриф е в същия файл): SPY / QQQ — затварянето (SPY тренд / Kullamägi QQQ)
    и присъдата за distribution day (pc — от процента); индексите и секторите — промяната за деня по цената (без ex-дивидент в деня). Нищо проверено → None.
    """
    base = pathlib.Path(base or config.DATA_DIR)
    d0 = dt.date.fromisoformat(day)
    for k in range(1, max_days + 1):
        bd = (d0 + dt.timedelta(days=k)).isoformat()
        b = _read(base / f"{bd}.json")
        if not b or not _verified_in(b, day):
            continue
        out = {"source": "brief", "brief": bd, "recomputed": (b.get("recomputed") or {}).get("at") or bool(b.get("recomputed")), "any": {}, "raw_pct": {}, "verdict": {}}
        ch = (b.get("distribution_days") or {}).get("changes") or {}
        closes = {}
        for i in (b.get("thermometer") or {}).get("indicators") or []:
            if i.get("name") == "SPY тренд" and i.get("as_of") == day and _num(i.get("value")):
                closes["SPY"] = float(i["value"])
        qm = b.get("qm_market") or {}
        if qm.get("date") == day and _num(qm.get("close")):
            closes["QQQ"] = float(qm["close"])
        for s in ("SPY", "QQQ"):
            last = (ch.get(s) or {}).get("last") or {}
            if last.get("date") != day or last.get("unchecked") or last.get("pct") is None:
                continue
            out["verdict"][s] = {"pct": last["pct"], "vol_up": last.get("vol_up"), "dd": bool(last.get("dd"))}
            if s in closes:
                c = closes[s]
                out["any"][s] = {"c": c, "pc": round(c / (1 + float(last["pct"]) / 100), 4), "pct": last["pct"]}
        md = b.get("market_day") or {}
        if md.get("as_of") == day:
            for s, v in (md.get("indexes") or {}).items():
                if isinstance(v, dict) and _num(v.get("chg_1d_pct")) is not None and not v.get("unchecked") and not v.get("div"):
                    out["raw_pct"][s] = float(v["chg_1d_pct"])
            for v in md.get("sectors") or []:
                if _num(v.get("chg_1d_pct")) is not None and v.get("etf"):
                    out["raw_pct"].setdefault(v["etf"], float(v["chg_1d_pct"]))
        sb = b.get("sector_board") or {}
        if sb.get("as_of") == day:
            for v in (sb.get("sectors") or []) + (sb.get("subsectors") or []):
                if isinstance(v, dict) and v.get("etf") and _num(v.get("chg_1d_pct")) is not None:
                    out["raw_pct"].setdefault(v["etf"], float(v["chg_1d_pct"]))
        if out["any"] or out["raw_pct"]:
            return out
    return None


def load(day: str, base=None, briefs=None) -> dict | None:
    """Записът за деня: файлът от data/bar_record; без него (или без SPY в него) — и брифът, който е проверил деня. Кеш за пускането. Нищо → None."""
    day = str(day)[:10]
    if day in LOADED and base is None and briefs is None:
        return LOADED[day]
    rec = _read(_path(day, base)) or {}
    if rec:
        rec = {**rec, "source": "bars"}
    if not any("SPY" in (rec.get(m) or {}) for m in ("adj", "raw")):
        s = seed_from_brief(day, briefs)
        if s:
            rec = {**s, **{m: rec[m] for m in ("adj", "raw") if rec.get(m)}, **({"source": "bars+brief"} if rec else {})}
    rec = rec or None
    if base is None and briefs is None:
        LOADED[day] = rec
    return rec


def has(rec: dict | None, sym: str) -> bool:
    """Има ли записът нещо за тикъра (в която и да е форма)."""
    if not rec:
        return False
    return any(sym in (rec.get(m) or {}) for m in ("adj", "raw", "any", "raw_pct"))


def label(rec: dict | None) -> str:
    """„нашия запис на 23.12“ / „нашия бриф от 23.12 (преизчислен)“ — за етикетите в одита."""
    if not rec:
        return ""
    if str(rec.get("source", "")).startswith("bars") and rec.get("recorded", {}).get("first"):
        f = rec["recorded"]["first"][:10]
        return f"нашия запис на {_dm(f)}"
    if rec.get("brief"):
        at = rec.get("recomputed")
        return f"нашия запис на {_dm(rec['brief'])}" + ((f" (брифът, преизчислен в {at})" if isinstance(at, str) else " (преизчисленият бриф)") if at else " (брифът)")
    return "нашия запис"


def latest_row(sym: str, day: str, adj: bool, prev) -> tuple[dict | None, str]:
    """
    fixes-2812 (т. 1, 24.12.2026): последният ден за кадър, в който Yahoo още го няма (нощното обновяване) — от реда, който ТОВА пускане вече е записало (RECORD; друго теглене
    по-рано). Същият режим — ако предишното му затваряне е като prev (затварянето преди деня в кадъра); другият режим — само при същото предишно затваряне (до
    BAR_RECORD_SAME_PCT): последният ден няма множител, а разминаване значи ex-дивидент или сплит в самия ден → не се ползва. → (ред | None, бележка).
    """
    prev = _num(prev)
    with _LOCK:
        slot = {m: (RECORD.get(day) or {}).get(m) or {} for m in ("adj", "raw")}
        mine, other = slot["adj" if adj else "raw"].get(sym), slot["raw" if adj else "adj"].get(sym)
    for e, src in ((mine, "same"), (other, "other")):
        if not e:
            continue
        o, h, l, c, v, pc = (list(e) + [None] * 7)[:6]
        c, pc = _num(c), _num(pc)
        if c is None:
            continue
        if prev is None or pc is None:
            return None, "без предишно затваряне за сверка"
        dev = abs(prev / pc - 1) * 100
        if dev > config.BAR_RECORD_SAME_PCT:
            return None, (f"предишното затваряне: {pc:.2f} в {'другия режим' if src == 'other' else 'записа'}, {prev:.2f} в кадъра (×{prev / pc:.4f}) — "
                          "ex-дивидент или сплит в деня — не се ползва")
        row = {"Open": _num(o), "High": _num(h), "Low": _num(l), "Close": c, "Volume": v, "Adj Close": c}
        return {k: x for k, x in row.items() if x is not None}, src
    return None, ""


def row_for(rec: dict | None, sym: str, adj: bool, prev, nxt) -> tuple[dict | None, str]:
    """
    Редът за деня от нашия запис за кадър с / без корекцията (adj), prev / nxt — затварянията на Yahoo в същия кадър преди и след деня.
    т. 4: f = prev / нашето предишно затваряне — до BAR_RECORD_SAME_PCT → същото; до BAR_RECORD_DIV_MAX_PCT в кадър С корекцията → дивидент след деня (цените × f,
    обемът — както е); в кадър БЕЗ корекцията дивидентът не мести миналите цени — разминаването е ex-дивидент в самия ден (записът от брифа е по коригираната цена) →
    не се ползва; повече → сплит или друго — НЕ се ползва. Следващото затваряне на Yahoo спрямо нашето (× f) над BAR_RECORD_NEXT_MAX_X пъти → не се ползва.
    Промяна за деня без затваряне (индекси и сектори от брифа) — само за кадър без корекцията: затварянето = prev × (1 + промяната).
    → (ред {колона: стойност} | None, бележка: "same" | "div ×0.9982" | причината да не се ползва | "").
    """
    if not rec:
        return None, ""
    prev, nxt = _num(prev), _num(nxt)
    e = (rec.get("adj" if adj else "raw") or {}).get(sym)
    o = h = l = v = ac = None
    if e is not None:
        o, h, l, c, v, pc = (list(e) + [None] * 7)[:6]
        ac = e[6] if len(e) > 6 else None
    elif sym in (rec.get("any") or {}):
        a = rec["any"][sym]
        c, pc = _num(a.get("c")), _num(a.get("pc"))
    elif not adj and sym in (rec.get("raw_pct") or {}):
        if prev is None:
            return None, "без предишно затваряне в кадъра"
        c = prev * (1 + float(rec["raw_pct"][sym]) / 100)
        if nxt is not None and not (1 / config.BAR_RECORD_NEXT_MAX_X <= nxt / c <= config.BAR_RECORD_NEXT_MAX_X):
            return None, f"следващото затваряне {nxt:.2f} срещу {c:.2f} — като неуловен сплит"
        return {"Close": round(c, 4), "Adj Close": round(c, 4)}, "pct"
    else:
        return None, ""
    c, pc = _num(c), _num(pc)
    if c is None:
        return None, ""
    if pc is None or prev is None:
        return None, "без съседно затваряне за сверка"
    f = prev / pc
    dev = abs(f - 1) * 100
    if dev <= config.BAR_RECORD_SAME_PCT:
        f, note = 1.0, "same"
    elif adj and dev <= config.BAR_RECORD_DIV_MAX_PCT:
        note = f"div ×{f:.4f}"                                                  # дивидент след деня: Yahoo е коригирал и предишния ден, и деня — с един множител
    elif dev <= config.BAR_RECORD_DIV_MAX_PCT:
        return None, (f"предишното затваряне: нашето {pc:.2f}, днес в Yahoo {prev:.2f} (×{f:.4f}) — кадър без корекцията за дивидента; "
                      f"ex-дивидент в самия ден (записът е по коригираната цена) — не се ползва")
    else:
        return None, f"предишното затваряне: нашето {pc:.2f}, днес в Yahoo {prev:.2f} (×{f:.3f}) — сплит или друго след деня"
    if nxt is not None and not (1 / config.BAR_RECORD_NEXT_MAX_X <= nxt / (c * f) <= config.BAR_RECORD_NEXT_MAX_X):
        return None, f"следващото затваряне {nxt:.2f} срещу нашето {c * f:.2f} — като неуловен сплит"
    sc = lambda x: round(x * f, 4) if _num(x) is not None else None
    row = {"Open": sc(o), "High": sc(h), "Low": sc(l), "Close": round(c * f, 4), "Volume": v}
    row["Adj Close"] = sc(ac) if ac is not None else row["Close"]
    return {k: x for k, x in row.items() if x is not None}, note

"""
Обновяване ПРЕДИ ОТВАРЯНЕТО (03.11.2026, т. 10 — решения от 03.11): в 09:05 Ню Йорк (15:05 Берлин, през зимата; 14:05 до края на октомври и от март), като ОТДЕЛНА стъпка в
options_record.yml (17.11.2026: записът на опциите е махнат — job-ът е само за обновяването). Сутрешният бриф е в 07:30 Берлин (01:30 Ню Йорк) — тогава премаркетът (от 04:00 Ню Йорк)
още не е започнал: отчетите преди отварянето (BMO) не се виждат. Измерено 08.10–02.11: от 13 отваряния ≥ +10% в универса EP сутрин хвана 2; в 09:05 Ню Йорк в премаркета
се виждаха 10.

Три неща, от ЕДНО теглене на 5-минутни бари с премаркет (prepost) за универса + наблюдаваните + тикърите в книгите / картите:
  (а) EP — гапове ≥ +config.PREOPEN_GAP_PCT в премаркета спрямо затварянето на предишната сесия, с пренебрегването (ръст за ~3 месеца, както сутрин — qm_ep.enrich_gappers) и
      катализатора БЕЗ AI: 8-K след затварянето (точките, qm_ep.company_filings) и първото заглавие за компанията — дословно (Yahoo RSS, qm_ep.rank_headlines);
  (б) нивата: „Чака пробив“ (buy-stop), картите по Kullamägi (нивото) и живите записи в книгите — чакащ запис над нивото си, отворен под стопа си, „GLB по Уиш“ под линията;
  (в) наблюдаваните с гап ≥ ±config.PREOPEN_WATCH_GAP_PCT.
Изход: data/preopen/<дата>.json; карето „Преди отварянето“ най-горе на страницата (docs/index.html и docs/audit.html се рендерира наново от сутрешния бриф + карето — стои до следващия сутрешен
бриф); кратък имейл САМО ако (а), (б) или (в) има нещо — веднъж на ден (отметката е в JSON-а).

Чисти функции (premarket_point / scan / level_checks / watch_gaps / email_html) + мрежа само в fetch_* и main. Graceful: всяка част е в try/except и дава частичен резултат.
"""
from __future__ import annotations

import datetime as dt
import html as _html
import json
import re
import statistics
import time

import pandas as pd

import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
import config

NY = "America/New_York"
OPEN_MIN, CLOSE_MIN = 9 * 60 + 30, 16 * 60


def _ny(ts) -> pd.Timestamp:
    t = pd.Timestamp(ts)
    return (t.tz_localize("UTC") if t.tzinfo is None else t).tz_convert(NY)


def premarket_point(df: pd.DataFrame | None, now_utc) -> dict | None:
    """
    Един тикър (5-минутни бари с премаркет, индекс с часова зона): затварянето на ПРЕДИШНАТА сесия (последният ѝ редовен бар) и последната цена в премаркета ДНЕС до now
    (бар, започнал преди now и преди 09:30 Ню Йорк). → {session, prev_close, pm_price, pm_bars, pm_volume (None при нулев обем), pm_last_ny}; без едното → None. Чиста функция.
    """
    from src import sessions
    if df is None or len(df) == 0 or "Close" not in df:
        return None
    now = _ny(now_utc)
    ix = pd.DatetimeIndex(df.index)
    ix = (ix.tz_localize("UTC") if ix.tz is None else ix).tz_convert(NY)
    mins = ix.hour * 60 + ix.minute
    today, prev = now.date(), sessions.prev_session(now.date())
    reg = df[(ix.date == prev) & (mins >= OPEN_MIN) & (mins < sessions.close_minute(prev))]["Close"].dropna()      # 27.11.2026: 13:00 след съкратена сесия
    pm_mask = (ix.date == today) & (mins < OPEN_MIN) & (ix < now)
    pm = df[pm_mask]
    pmc = pm["Close"].dropna()
    if len(reg) == 0 or len(pmc) == 0:
        return None
    vol = float(pm["Volume"].fillna(0).sum()) if "Volume" in pm else 0.0
    return {"session": prev.isoformat(), "prev_close": float(reg.iloc[-1]), "pm_price": float(pmc.iloc[-1]), "pm_bars": int(len(pmc)),
            "pm_volume": vol or None, "pm_last_ny": ix[pm_mask][-1].strftime("%H:%M")}


def premarket_missing_reason(df: pd.DataFrame | None, now_utc) -> str:
    """
    10.11.2026 (т. 2): защо premarket_point() дава None — за реда „няма премаркет цена (Yahoo): …“ при сутрешен EP кандидат. Същите условия като
    premarket_point (редовният бар на предишната сесия, премаркет бар днес преди now и преди 09:30 Ню Йорк). Чиста функция.
    """
    from src import sessions
    if df is None or len(df) == 0 or "Close" not in df:
        return "Yahoo не върна 5-минутни бари"
    now = _ny(now_utc)
    ix = pd.DatetimeIndex(df.index)
    ix = (ix.tz_localize("UTC") if ix.tz is None else ix).tz_convert(NY)
    mins = ix.hour * 60 + ix.minute
    today, prev = now.date(), sessions.prev_session(now.date())
    if len(df[(ix.date == prev) & (mins >= OPEN_MIN) & (mins < sessions.close_minute(prev))]["Close"].dropna()) == 0:
        return f"няма бар от редовната сесия на {prev:%d.%m}"
    if len(df[(ix.date == today) & (mins < OPEN_MIN) & (ix < now)]["Close"].dropna()) == 0:
        return f"няма премаркет бари днес до {now:%H:%M} Ню Йорк"
    return "непозната причина"


def missing_block(requested: list[str], frames5: dict | None, pts: dict, now_utc, important=(), why_override: dict | None = None) -> dict:
    """
    16.11.2026 (пакет 16.11, т. 5): кои поискани тикъри са БЕЗ цена в премаркета и защо — никога тихо. Реално 13.11: 534 от 924 (58%) с премаркет, а карето казваше само броя.
    → {"n", "requested", "by_reason": [{reason, n, tickers}] (по броя), "important": [{ticker, reason}] (картите, книгите, наблюдаваните, сутрешните EP), "tickers"}.
    Причините — premarket_missing_reason: „няма премаркет бари днес до HH:MM Ню Йорк“ (Yahoo дава бар само при сделка), „няма бар от редовната сесия на ДД.ММ“,
    „Yahoo не върна 5-минутни бари“. Чиста функция.
    """
    imp = set(important or ())
    miss = [t for t in dict.fromkeys(requested or []) if t not in (pts or {})]
    why = {t: (why_override or {}).get(t) or premarket_missing_reason((frames5 or {}).get(t), now_utc) for t in miss}      # 04.12.2026 (А6): ключовите — след второто теглене / котировката
    by: dict[str, list[str]] = {}
    for t in miss:
        by.setdefault(why[t], []).append(t)
    return {"n": len(miss), "requested": len(list(dict.fromkeys(requested or []))),
            "by_reason": [{"reason": r, "n": len(ts), "tickers": sorted(ts)} for r, ts in sorted(by.items(), key=lambda kv: (-len(kv[1]), kv[0]))],
            "important": [{"ticker": t, "reason": why[t]} for t in miss if t in imp], "tickers": sorted(miss)}


def missing_text(m: dict | None) -> str | None:
    """„Без премаркет цена: 360 от 926 (39%) — няма премаркет бари днес до 09:07 Ню Йорк (Yahoo дава бар само при сделка): 359; Yahoo не върна 5-минутни бари: 1 (TCBI).“ Чиста функция."""
    if not m or not m.get("n"):
        return None
    pct = round(100 * m["n"] / m["requested"]) if m.get("requested") else None
    parts = []
    for g in m.get("by_reason") or []:
        r = g["reason"] + (" (Yahoo дава бар само при сделка)" if g["reason"].startswith("няма премаркет бари") and "не се знае" not in g["reason"] else "")
        parts.append(f"{r}: {g['n']}" + (f" ({', '.join(g['tickers'])})" if g["n"] <= 5 else ""))
    t = f"Без премаркет цена: {m['n']} от {m['requested']}" + (f" ({pct}%)" if pct is not None else "") + " — " + "; ".join(parts) + "."
    if m.get("important"):
        t += " От картите, книгите и наблюдаваните: " + ", ".join(x["ticker"] for x in m["important"]) + "."
    return t


def recheck_text(rc: dict | None) -> str | None:
    """
    04.12.2026 (пакет 30.11–04.12, А6): редът за ключовите имена — „Ключовите имена без премаркет на първото теглене: 13. Второ теглене: ANT. По котировката на Yahoo: GKOS
    ($263.10 в 08:41). Без сделки в премаркета (котировката — без премаркет цена): RGA, USFD. Не се знае: OMC (котировката не се изтегли — RuntimeError).“ Чиста функция.
    """
    if not rc or not rc.get("asked"):
        return None
    parts = [f"Ключовите имена без премаркет на първото теглене: {len(rc['asked'])}."]
    if rc.get("recovered"):
        parts.append("Второ теглене: " + ", ".join(rc["recovered"]) + ".")
    if rc.get("by_quote"):
        parts.append("По котировката на Yahoo: " + ", ".join(f"{x['ticker']} (${x['price']:.2f} в {x['time_ny']})" for x in rc["by_quote"]) + ".")
    if rc.get("no_trades"):
        parts.append("Без сделки в премаркета (котировката — без премаркет цена): " + ", ".join(rc["no_trades"]) + ".")
    if rc.get("unknown"):
        by: dict[str, list[str]] = {}                                             # 19.12.2026 (Г2): една причина — веднъж (на 18.12 беше шест пъти подред)
        for x in rc["unknown"]:
            by.setdefault(x["why"], []).append(x["ticker"])
        parts.append("Не се знае: " + "; ".join(f"{', '.join(ts)} ({w})" for w, ts in by.items()) + ".")
    if rc.get("refetch_error"):
        parts.append(f"Второто теглене падна ({rc['refetch_error']}).")
    return " ".join(parts)


# 19.12.2026 (пакет 19.12, Г2): marketState на Yahoo с думи — никога „?“
_QUOTE_STATES = {"PREPRE": "преди началото на премаркета", "REGULAR": "редовната сесия", "POST": "след затварянето", "POSTPOST": "след затварянето", "CLOSED": "затворен пазар"}


def pm_quote(sym: str, info_fn=None, fresh_crumb=None) -> dict:
    """
    04.12.2026 (А6): котировката на Yahoo за премаркета — {"pre_price", "pre_time" (epoch), "state", "prev_close"}; празно при празен отговор. Вдига при грешка.
    19.12.2026 (пакет 19.12, Г2): при 401 (Invalid Crumb) yfinance не вдига — връща .info само с едно-две празни полета; на 18.12 и шестте ключови имена бяха „котировката е в
    състояние ?“. Без marketState и без цена = няма котировка → втори опит с нов crumb, после {}. info_fn(sym) / fresh_crumb() — за тестовете.
    """
    import yfinance as yf
    from src import net_utils
    get = info_fn or (lambda s: net_utils.fetch_with_timeout(lambda: yf.Ticker(s).info))
    for attempt in (1, 2):
        i = get(sym) or {}
        if i.get("marketState") or i.get("regularMarketPrice") or i.get("preMarketPrice"):
            return {"pre_price": i.get("preMarketPrice"), "pre_time": i.get("preMarketTime"), "state": i.get("marketState"), "prev_close": i.get("regularMarketPreviousClose")}
        if attempt == 1:
            if fresh_crumb is None:
                from src.screener import _yf_fresh_crumb as fresh_crumb
            fresh_crumb()
    return {}


def recheck_important(names: list[str], frames5: dict, pts: dict, now_utc, refetch=None, quote_fn=None) -> dict:
    """
    04.12.2026 (пакет 30.11–04.12, А6): ключовите имена (позициите, книгите, картите, наблюдаваните, сутрешните EP) без премаркет цена на първото теглене — второ теглене само за
    тях, после котировката на Yahoo (preMarketPrice / preMarketTime / marketState). Различава „няма сделки в премаркета“ от „грешка при тегленето“. Реално, 04.12 в 15:05:
    ANT — „Yahoo не върна 5-минутни бари“, а в 10:30 Ню Йорк Yahoo имаше 61 негови премаркет бара преди 09:05 (грешка при тегленето); OMC, GWW, SAIC — бари преди 09:05, които
    в 09:05 ги нямаше; RGA, USFD, GKOS, WMG, EHC, OGE, TNL, LYV, CRBG — нито един и в 10:30 (без сделки в Yahoo).
    Попълва frames5 / pts (на място; точка от котировката — "source": "quote", pm_bars 0, затова не влиза в гаповете и груповото движение) →
    {"asked", "recovered", "by_quote", "no_trades", "unknown", "why" {тикър: причина за списъка}, "refetch_error"}.
    """
    from src import sessions
    out = {"asked": list(names), "recovered": [], "by_quote": [], "no_trades": [], "unknown": [], "why": {}}
    if not names:
        return out
    now = _ny(now_utc)
    if refetch is not None:
        try:
            got = refetch(list(names)) or {}
        except Exception as e:
            got, out["refetch_error"] = {}, type(e).__name__
            print(f"[preopen] второ теглене: {type(e).__name__}: {e}")
        for t in names:
            df = got.get(t)
            if df is None or not len(df):
                continue
            p = premarket_point(df, now_utc)
            if p:
                frames5[t], pts[t] = df, {**p, "source": "refetch"}
                out["recovered"].append(t)
            elif frames5.get(t) is None or not len(frames5.get(t)):
                frames5[t] = df                                                  # вече има бари — причината става „няма премаркет бари“, не „не върна“
    for t in [t for t in names if t not in pts]:
        base = premarket_missing_reason(frames5.get(t), now_utc)
        if quote_fn is None:
            out["why"][t] = base
            continue
        try:
            q = quote_fn(t) or {}
        except Exception as e:
            w = f"котировката не се изтегли — {type(e).__name__}; не се знае дали има сделки"
            out["unknown"].append({"ticker": t, "why": w}); out["why"][t] = f"{base}; {w}"
            continue
        pt_ = q.get("pre_price")
        tm = pd.Timestamp(q["pre_time"], unit="s", tz="UTC").tz_convert(NY) if isinstance(q.get("pre_time"), (int, float)) else None
        if isinstance(pt_, (int, float)) and pt_ > 0 and tm is not None and tm.date() == now.date() and tm <= now:
            prev = sessions.prev_session(now.date())
            prev_close = None
            df = frames5.get(t)
            if df is not None and len(df) and "Close" in df:
                ix = pd.DatetimeIndex(df.index)
                ix = (ix.tz_localize("UTC") if ix.tz is None else ix).tz_convert(NY)
                mins = ix.hour * 60 + ix.minute
                reg = df[(ix.date == prev) & (mins >= OPEN_MIN) & (mins < sessions.close_minute(prev))]["Close"].dropna()
                prev_close = float(reg.iloc[-1]) if len(reg) else None
            prev_close = prev_close or (float(q["prev_close"]) if isinstance(q.get("prev_close"), (int, float)) and q["prev_close"] > 0 else None)
            if prev_close:
                pts[t] = {"session": prev.isoformat(), "prev_close": prev_close, "pm_price": float(pt_), "pm_bars": 0, "pm_volume": None,
                          "pm_last_ny": tm.strftime("%H:%M"), "source": "quote"}
                out["by_quote"].append({"ticker": t, "price": float(pt_), "time_ny": tm.strftime("%H:%M")})
                continue
            w = "котировката има премаркет цена, но няма база (затварянето на предишната сесия)"
            out["unknown"].append({"ticker": t, "why": w}); out["why"][t] = f"{base}; {w}"
        elif not q:
            w = "Yahoo не върна котировка (2 опита) — не се знае дали има сделки"
            out["unknown"].append({"ticker": t, "why": w}); out["why"][t] = f"{base}; {w}"
        elif q.get("state") == "PRE":
            out["no_trades"].append(t)
            out["why"][t] = "няма сделки в премаркета (5-мин. бари няма и котировката на Yahoo е без премаркет цена)"
        else:
            st = q.get("state")
            w = (f"котировката на Yahoo е за „{_QUOTE_STATES.get(st, st)}“, без премаркет цена" if st else "котировката на Yahoo е без премаркет цена и без състояние") + " — не се знае дали има сделки"
            out["unknown"].append({"ticker": t, "why": w}); out["why"][t] = f"{base}; {w}"
    return out


def ep_morning(brief: dict | None, pts: dict, frames5: dict | None, shown: list[dict], now_utc) -> list[dict]:
    """
    10.11.2026 (т. 2, SANM 10.11): всеки сутрешен EP кандидат (brief["qm_ep"]["rows"]), който НЕ е сред гаповете в карето, остава с ред — не изпада тихо.
    С премаркет цена → гапът сега и защо не е в гаповете (под прага / малко бари / извън първите PREOPEN_MAX_ROWS); без → „няма премаркет цена (Yahoo): <причината>“.
    → [{ticker, ah_gap_pct, pm_gap_pct?, pm_price?, prev_close?, pm_last_ny?, no_price, why, text}]. Чиста функция.
    """
    seen = {g.get("ticker") for g in shown or []}
    out = []
    for r in ((brief or {}).get("qm_ep") or {}).get("rows") or []:
        t = r.get("ticker")
        if not t or t in seen:
            continue
        seen.add(t)
        ah = r.get("gap_pct")
        row = {"ticker": t, "ah_gap_pct": round(ah, 2) if ah is not None else None, "no_price": False}
        p = (pts or {}).get(t)
        if p:
            g = (p["pm_price"] / p["prev_close"] - 1) * 100 if p.get("prev_close") else None
            row.update(pm_gap_pct=round(g, 2) if g is not None else None, pm_price=p["pm_price"], prev_close=p["prev_close"], pm_last_ny=p["pm_last_ny"])
            if g is None or g < config.PREOPEN_GAP_PCT:
                row["why"] = f"под прага +{config.PREOPEN_GAP_PCT:g}%"
            elif p.get("source") == "quote":                                          # 04.12.2026 (А6): цената е от котировката — гапът не е проверен по бари
                row["why"] = "цената е от котировката на Yahoo (без 5-мин. бари) — гапът не е проверен"
            elif p.get("source") == "refetch":                                        # 04.12.2026 (А6): второто теглене е след сканирането за гапове
                row["why"] = "цената е от второто теглене — извън сканирането за гапове"
            elif p["pm_bars"] < config.PREOPEN_MIN_PM_BARS:
                row["why"] = f"само {p['pm_bars']} бара в премаркета (< {config.PREOPEN_MIN_PM_BARS})"
            else:
                row["why"] = f"извън първите {config.PREOPEN_MAX_ROWS} гапа"
            pm = f"премаркет {g:+.1f}%" if g is not None else "премаркет"
            what = f"{pm} (${p['pm_price']:.2f} в {p['pm_last_ny']} Ню Йорк; затваряне ${p['prev_close']:.2f}) — {row['why']}"
        else:
            row["no_price"] = True
            row["why"] = premarket_missing_reason((frames5 or {}).get(t), now_utc)
            what = f"няма премаркет цена (Yahoo): {row['why']}"
        row["text"] = (f"сутрин AH {ah:+.1f}% → " if ah is not None else "") + what
        out.append(row)
    return out


def scan(frames5: dict, now_utc) -> tuple[dict, list[dict], dict]:
    """
    Всички тикъри → ({тикър: premarket_point}, гаповете ≥ PREOPEN_GAP_PCT с поне PREOPEN_MIN_PM_BARS бара в премаркета, по гап; diag). Чиста функция.
    """
    pts = {t: p for t, df in (frames5 or {}).items() if (p := premarket_point(df, now_utc))}
    gaps = []
    for t, p in pts.items():
        g = (p["pm_price"] / p["prev_close"] - 1) * 100 if p["prev_close"] else 0
        if g >= config.PREOPEN_GAP_PCT and p["pm_bars"] >= config.PREOPEN_MIN_PM_BARS:
            gaps.append({"ticker": t, **p, "gap_pct": g})
    gaps.sort(key=lambda r: -r["gap_pct"])
    diag = {"tickers": len(frames5 or {}), "with_pm": len(pts), "gappers": len(gaps),
            "zero_volume_share": round(sum(1 for p in pts.values() if not p["pm_volume"]) / len(pts), 2) if pts else None}
    return pts, gaps, diag


def _pct(a, b) -> float:
    return round((a / b - 1) * 100, 2)


def level_checks(pts: dict, waiting: list[dict], qm_cards: list[dict], records: list[dict], today: str | None = None) -> list[dict]:
    """
    (б) Само пресичанията в премаркета: „Чака пробив“ и чакащ запис — цената над buy-stop нивото (ще се задейства на отварянето); карта по Kullamägi — над нивото на пробива;
    отворен запис — под стопа; „GLB по Уиш“ — под линията (изходът е по затваряне — само информация). → [{ticker, what, kind, level, pm_price, pct}]. Чиста функция.
    """
    out = []

    def add(t, what, kind, level):
        p = pts.get(t)
        if p and isinstance(level, (int, float)) and level > 0:
            hit = p["pm_price"] >= level if kind == "над нивото" else p["pm_price"] < level      # „под стопа“, „под стопа (break-even)“, „под линията“
            if hit:
                out.append({"ticker": t, "what": what, "kind": kind, "level": round(float(level), 2), "pm_price": round(p["pm_price"], 2), "pct": _pct(p["pm_price"], level),
                            "pm_volume": p["pm_volume"]})

    for c in waiting or []:
        add(c.get("ticker"), "Чака пробив", "над нивото", (c.get("setup") or {}).get("buy_stop"))
    for c in qm_cards or []:
        add(c.get("ticker"), "Kullamägi", "над нивото", c.get("trigger"))
    names = {"action": "книга Action", "buystop": "книга buy-stop", "qm_breakout": "книга QM", "glb_wish_high": "книга GLB по Уиш"}
    for r in records or []:
        cat, st = r.get("category") or "action", r.get("status")
        what = names.get(cat)
        if not what or r.get("needs_manual_review"):              # 04.11.2026 (С2): сплит / отделяне след входа — нивата са в старата скала, не се сравняват
            continue
        if st == "pending" and cat != "glb_wish_high":
            # 04.11.2026 (прегледът, т. 5): чакащ запис с изтекъл срок не е ниво за днес. Реално 04.11: SN_2026-10-12_qm (срок 12.10, ниво $186.75, премаркет $210.50) — записът се роди
            # сутринта от стария snapshot (5-минутните бари скъсиха предишния SN до 09.10) и се резолвира чак в следващия бриф; карето го показа „над нивото“.
            vt = r.get("valid_through")
            if today and vt and str(vt) < today:
                continue
            add(r.get("ticker"), what, "над нивото", r.get("buy_stop"))
        elif st in ("open", "trailing"):
            if cat == "glb_wish_high":
                add(r.get("ticker"), what, "под линията", r.get("line_used") or r.get("line"))
            elif cat == "qm_breakout" and st == "trailing":
                # 04.11.2026 (четвърти преглед, С2): след частичната продажба стопът на qm_breakout е break-even = входът (trade_sim.simulate_qm); до 04.11 — първоначалният
                # stop_loss (DOCU 70.885 срещу 72.76, UTHR 545.58 срещу 560.00 — РЕАЛНО, книгата към 03.11)
                be = [x for x in (r.get("stop_loss"), r.get("fill_price") or r.get("entry_price")) if isinstance(x, (int, float))]
                add(r.get("ticker"), what, "под стопа (break-even)", max(be) if be else None)          # = max(стоп, вход) — както trade_sim
            else:
                add(r.get("ticker"), what, "под стопа", r.get("stop_loss"))
    seen, uniq = set(), []
    for x in out:                                                                   # един ред на (тикър, какво, вид)
        k = (x["ticker"], x["what"], x["kind"])
        if k not in seen:
            seen.add(k); uniq.append(x)
    return uniq


def watch_closes(brief: dict | None) -> dict:
    """03.11.2026 (прегледа на т. 10, 3): официалното затваряне на наблюдаваните от сутрешния бриф (brief["watch"] → facts.price {date, close}) — без нова заявка. Чиста функция."""
    out = {}
    for w in (brief or {}).get("watch") or []:
        pr = ((w or {}).get("facts") or {}).get("price") or {}
        if w.get("ticker") and isinstance(pr.get("close"), (int, float)) and pr.get("date"):
            out[w["ticker"]] = {"close": float(pr["close"]), "date": str(pr["date"])}
    return out


def today_cards(brief: dict, waiting: list[dict], qm_cards: list[dict]) -> dict:
    """20.12.2026 (пакет 20.12): картите на днешния бриф → {тикър: {"what", "stop"}} — „купува се днес“ (със стопа), „Чака пробив“, Kullamägi, GLB. Без радара и без книгите. Чиста функция."""
    out: dict = {}
    for rows, what in ((brief.get("action"), "купува се днес"), (waiting, "Чака пробив"), (qm_cards, "Kullamägi"), (brief.get("glb_candidates"), "GLB")):
        for c in rows or []:
            if c.get("ticker"):
                out.setdefault(c["ticker"], {"what": what, "stop": (c.get("plan") or {}).get("stop_loss") if what == "купува се днес" else None})
    return out


def card_gaps(pts: dict, cards: dict, skip=()) -> list[dict]:
    """20.12.2026 (пакет 20.12): за карето на главната — днешните карти с гап ≥ ±PREOPEN_WATCH_GAP_PCT или „купува се днес“ под стопа си. → редовете на watch_gaps + what / stop / below_stop. Чиста функция."""
    names = [t for t in cards if t not in skip]
    rows = {x["ticker"]: x for x in watch_gaps(pts, names)}
    out = []
    for t in names:
        p, st = pts.get(t), cards[t].get("stop")
        low = bool(p and isinstance(st, (int, float)) and p["pm_price"] < st)
        x = rows.get(t) or ({"ticker": t, "gap_pct": _pct(p["pm_price"], p["prev_close"]), "pm_price": round(p["pm_price"], 2)} if low and p.get("prev_close") else None)
        if x:
            out.append({**x, "what": cards[t]["what"], **({"stop": round(float(st), 2), "below_stop": True} if low else {})})
    return out


def watch_gaps(pts: dict, watched: list[str], closes: dict | None = None) -> list[dict]:
    """
    (в) Наблюдаваните с гап ≥ ±PREOPEN_WATCH_GAP_PCT в премаркета. Базата — официалното затваряне от сутрешния бриф (closes = watch_closes(brief)), когато е за същата сесия
    (close_src "brief"); иначе — последният редовен 5-минутен бар (close_src "5m", с бележка в реда). Чиста функция.
    """
    out = []
    for t in watched or []:
        p = pts.get(t)
        if not p:
            continue
        c = (closes or {}).get(t) or {}
        base, src = (c["close"], "brief") if c.get("date") == p["session"] and c.get("close") else (p["prev_close"], "5m")
        if base:
            g = _pct(p["pm_price"], base)
            if abs(g) >= config.PREOPEN_WATCH_GAP_PCT:
                out.append({"ticker": t, "gap_pct": g, "pm_price": round(p["pm_price"], 2), "prev_close": round(base, 2), "close_src": src, "pm_last_ny": p["pm_last_ny"],
                            "pm_volume": p["pm_volume"]})
    return sorted(out, key=lambda x: -abs(x["gap_pct"]))


def quiet_block(pts: dict, watched: list[str], important: list[str], shown: set | None = None, closes: dict | None = None, ex=()) -> dict:
    """
    11.12.2026 (пакет 11.12, А4): ключовите имена С премаркет цена, които карето не показва никъде (гап / ниво / наблюдаван гап / сутрешен EP). На 11.12 KLAR
    беше $14.99 (+1.6%) в премаркета — под прага ±PREOPEN_WATCH_GAP_PCT, затова никъде, а и не в „без премаркет“ (има цена); като него — 21 от 38 ключови имена.
    → {"watch": [{ticker, gap_pct, pm_price}] — наблюдаваните под прага (база — както watch_gaps), "others": [тикъри] — картите и книгите без пресичане,
    "n": общо}. Чиста функция.
    """
    shown, ex, wset = set(shown or ()), set(ex or ()), list(dict.fromkeys(t for t in watched or [] if t))
    wq = []
    for t in wset:
        p = pts.get(t)
        if not p or t in shown:
            continue
        c = (closes or {}).get(t) or {}
        base = c["close"] if c.get("date") == p["session"] and c.get("close") else p["prev_close"]
        if base:
            wq.append({"ticker": t, "gap_pct": _pct(p["pm_price"], base), "pm_price": round(p["pm_price"], 2)})
    others = [t for t in dict.fromkeys(t for t in important or [] if t) if t not in wset and t not in shown and t not in ex and t in pts]
    return {"watch": sorted(wq, key=lambda x: -abs(x["gap_pct"])), "others": sorted(others), "n": len(wq) + len(others)}


def quiet_text(q: dict | None) -> str | None:
    """„С премаркет цена, без събитие в карето: 21 — наблюдаваните (под ±3%): KLAR +1.6% ($14.99), …; картите и книгите (без пресичане на нивото / стопа): MA, LLY, …“."""
    if not q or not q.get("n"):
        return None
    parts = []
    if q.get("watch"):
        parts.append(f"наблюдаваните (под ±{config.PREOPEN_WATCH_GAP_PCT:g}%): " + ", ".join(f"{x['ticker']} {x['gap_pct']:+.1f}% (${x['pm_price']:.2f})" for x in q["watch"]))
    if q.get("others"):
        parts.append("картите и книгите (без пресичане на нивото / стопа): " + ", ".join(q["others"]))
    return f"С премаркет цена, без събитие в карето: {q['n']} — " + "; ".join(parts) + "."


def filing_line(f: dict) -> str:
    """03.11.2026 (прегледа на т. 10, 2; разходката, т. 0б): „8-K (SEC), 02.11 16:27 ET: 2.02 — финансови резултати“ — същият ред като в сутрешната EP карта (qm_ep.filing_headline)."""
    from src import qm_ep
    return qm_ep.filing_headline(f)["title"]


def ep_rows(gaps: list[dict], *, daily_fn=None, filings_fn=None, headlines_fn=None, name_lookup=None, now_utc=None, eps_fn=None, pool=None, industry: dict | None = None) -> list[dict]:
    """
    (а) Гаповете → пренебрегването (qm_ep.enrich_gappers — както сутрин), 8-K след затварянето (точките) и първото заглавие за компанията, ДОСЛОВНО (без AI). Graceful по тикър.
    02.01.2027 (news-0201 т. 43): заглавието — по реда на src/gap_cause.py (фийдовете — pool; темата на групата — industry; новина по тикъра до 24 ч); row["cause"] — изборът
    (None → „причина: не е намерена“); по темата — row["headline"] = None (не е собствена новина); отчет (8-K т. 2.02) — както до 02.01, без вечнозелените.
    """
    from src import qm_ep
    gaps = gaps[:config.PREOPEN_MAX_ROWS]
    if not gaps:
        return []
    rows = [{**g, "ah_price": g["pm_price"]} for g in gaps]                        # enrich_gappers очаква after-hours цената — тук е премаркетът
    try:
        daily = (daily_fn or qm_ep.fetch_daily)([g["ticker"] for g in gaps])
    except Exception as e:
        print(f"[preopen] дневните данни за гаповете: {type(e).__name__}: {e}")
        daily = {}
    out = []
    for e in qm_ep.enrich_gappers(rows, daily):
        t = e["ticker"]
        row = {k: e.get(k) for k in ("ticker", "session", "prev_close", "pm_price", "pm_bars", "pm_volume", "pm_last_ny", "gap_pct", "ret63_pct", "neglect", "liquid", "adr")}
        row["gap_pct"] = round(row["gap_pct"], 2) if row.get("gap_pct") is not None else None
        try:
            row["company"] = (name_lookup(t) if name_lookup else None) or t
        except Exception:
            row["company"] = t
        since = dt.datetime.combine(dt.date.fromisoformat(e["session"]), dt.time(0, 0)) - dt.timedelta(days=1)
        src = qm_ep.catalyst_sources(t, e["session"], since, filings_fn=filings_fn, headlines_fn=headlines_fn, now_utc=now_utc)   # 04.11.2026 (С1): „не се провери“ ≠ „няма“
        try:
            row["filings_8k"] = [{"accepted_et": f["accepted_et"], "items": [f"{c}" for c, *_ in f["items"]], "text": filing_line(f)} for f in src["filings_8k"]]
        except Exception as ex:
            print(f"[preopen] 8-K {t}: {type(ex).__name__}: {ex}")
            row["filings_8k"], src["filings_error"] = [], f"8-K не се прочете ({type(ex).__name__})"
        row["filings_error"] = src["filings_error"]
        try:
            hl = qm_ep.rank_headlines(src["headlines_raw"], t, row["company"])
            if config.ENABLE_GAP_CAUSE:                                                            # 02.01.2027 (т. 43): вечнозелените — никога
                from src import gap_cause
                hl = [h for h in hl if not gap_cause.evergreen(h.get("title"))]
            if qm_ep.has_202(row["filings_8k"]):                                                   # 17.11.2026 (пакет 1, т. 6): 8-K т. 2.02 — „отчет“ + изненадата в EPS; заглавие само за отчета
                hl = qm_ep.earnings_headlines(hl)
                row["earnings_text"] = qm_ep.earnings_line((eps_fn or qm_ep.eps_surprise)(t, e["session"]))
                row["headline"] = {k: hl[0].get(k) for k in ("title", "source", "published", "link")} if hl else None
            elif config.ENABLE_GAP_CAUSE:
                cname = row["company"] if row["company"] != t else _universe_name(t)                 # името — и от универса (VICR 01.12: „VICR“ → „Vicor Announces …“ не се познаваше)
                c = gap_cause.pick(t, cname, pool=pool, ticker_headlines=src["headlines_raw"], industry=(industry or {}).get(t), session=e["session"], now_utc=now_utc)
                row["cause"] = c
                row["headline"] = {k: c.get(k) for k in ("title", "source", "published", "link")} if c and c["kind"] != "theme" else None
            else:
                row["headline"] = {k: hl[0].get(k) for k in ("title", "source", "published", "link")} if hl else None
        except Exception as ex:
            print(f"[preopen] заглавия {t}: {type(ex).__name__}: {ex}")
            row["headline"], src["headlines_error"] = None, f"заглавията не се подредиха ({type(ex).__name__})"
        row["headlines_error"] = src["headlines_error"]
        row["no_catalyst"] = no_catalyst(row)                                        # 04.12.2026 (А11)
        out.append(row)
    return out


def _universe_name(t: str) -> str | None:
    """Името от универса (screener.LAST_UNIVERSE_NAME — data/universe.json); няма → None."""
    try:
        from src import screener
        return screener.LAST_UNIVERSE_NAME.get(t)
    except Exception:
        return None


def no_catalyst(row: dict) -> dict | None:
    """
    04.12.2026 (пакет 30.11–04.12, А11): „без ясен катализатор“ — без 8-K и без собствено заглавие за компанията (market_gap.own_news: преглед на пазара, списък от акции, обяснение
    на хода, общ преразказ, целева цена на анализатор — не са). Реално: LSCC 03.12 — само „Why Is Lattice (LSCC) Up 15% Since Last Earnings Report?“. Провал на EDGAR / заглавията →
    None („не се провери“ ≠ „няма“). → {"why": причината за показаното заглавие | None}. Чиста функция.
    """
    from src import market_gap, qm_ep
    if row.get("filings_error") or row.get("headlines_error") or market_gap.own_news(row):
        return None
    title = (row.get("headline") or {}).get("title")
    kind = qm_ep.not_catalyst(title)
    why = (f"заглавието е {qm_ep.NOT_CATALYST_BG[kind]} — не е катализатор" if kind else "заглавието не е новина за компанията") if title else None
    return {"why": why}


def gaps_all(gaps: list[dict], shown: list[dict]) -> list[dict]:
    """
    12.11.2026 (т. 2, CRWV 11.11): всички гапове ≥ PREOPEN_GAP_PCT (и извън първите PREOPEN_MAX_ROWS) в компактен вид за дневника на EP; за показаните — официалното
    затваряне и гапът спрямо него от ep_rows (qm_ep.enrich_gappers), пренебрегването. Чиста функция.
    """
    by = {g["ticker"]: g for g in shown or []}
    out = []
    for g in gaps or []:
        e = by.get(g["ticker"]) or {}
        pc, gp = e.get("prev_close") or g["prev_close"], e.get("gap_pct") if e.get("gap_pct") is not None else g["gap_pct"]
        out.append({"ticker": g["ticker"], "session": g["session"], "prev_close": round(float(pc), 4), "pm_price": round(float(g["pm_price"]), 4), "gap_pct": round(float(gp), 2),
                    "pm_bars": g.get("pm_bars"), "pm_last_ny": g.get("pm_last_ny"), "neglect": e.get("neglect"), "ret63_pct": e.get("ret63_pct")})
    return out


def morning_generated(page_html: str | None) -> tuple[str, str] | None:
    """Часът „генериран HH:MM CET“ на сутрешния бриф от текущата страница — заглавието го пази, когато карето се добавя наново (иначе би казало 15:05). Чиста функция."""
    import re
    m = re.search(r"генериран (\d{2}:\d{2}) (CET|CEST|UTC)", page_html or "")
    return (m.group(1), m.group(2)) if m else None


def volume_note(res: dict) -> str | None:
    """
    03.11.2026 (прегледа на т. 10): EP иска обем, а в премаркета Yahoo често дава 0 (на 03.11 — при 682 от 682 тикъра с премаркет). Тикърите в карето без обем → редът
    „Обемът в премаркета не е наличен (Yahoo) — провери го в първите минути“ (за всички) или „… за X, Y — …“ (за част от тях); с обем при всички / празно каре → None. Чиста функция.
    """
    rows = (res.get("gaps") or []) + (res.get("levels") or []) + (res.get("watch") or [])
    vol = {}
    for r in rows:
        vol[r["ticker"]] = vol.get(r["ticker"]) or r.get("pm_volume")
    missing = [t for t, v in vol.items() if not v]
    if not missing:
        return None
    who = "" if len(missing) == len(vol) else f" за {', '.join(missing)}"
    return f"Обемът в премаркета не е наличен (Yahoo){who} — провери го в първите минути"


def neglect_label(ret63_pct, neglect) -> str | None:
    """11.11.2026 (т. 3): „сринала се, не забравена“ / „пренебрегнат“ / „не е пренебрегнат“ — qm_ep.neglect_label."""
    from src import qm_ep
    return qm_ep.neglect_label(ret63_pct, neglect)


def refresh_sofr(brief: dict, now_utc, fs_fn=None) -> dict | None:
    """
    16.11.2026 (пакет 16.11, т. 10): SOFR в карето преди отварянето — NY Fed публикува SOFR за предишния работен ден в 08:00 Ню Йорк, след сутрешния бриф. Тук: FRED + новите точки
    от NY Fed (macro_layer.funding_stress(extra_sofr=fetch_nyfed_sofr())) → ако е по-нова от сутрешната, плочката SOFR − IORB в брифа (страницата в 15:05) се подменя
    (бележката: „обновена в 15:05 Берлин от NY Fed“). → {"from", "to", "value", "text"} или None (няма нова). Мутира brief. Вдига при провал (main го хваща).
    """
    from src import macro_layer, thermometer
    old = ((brief.get("macro") or {}).get("funding_stress") or {}).get("as_of")
    fs = (fs_fn or (lambda: macro_layer.funding_stress(extra_sofr=macro_layer.fetch_nyfed_sofr())))()
    if not fs or fs.get("value") is None or not fs.get("as_of") or (old and fs["as_of"] <= old):
        return None
    now = _ny(now_utc)
    when = now.tz_convert("Europe/Berlin").strftime("%H:%M") + " Берлин"
    brief.setdefault("macro", {})["funding_stress"] = fs
    ind = thermometer._funding_stress_indicator(fs)
    ind["sofr_refreshed"] = when
    ind["sofr_note"] = thermometer.sofr_schedule(fs["as_of"], now.date().isoformat(), when)
    ind["sofr_calendar"] = thermometer.sofr_midmonth_note(fs["as_of"])                 # 19.12.2026 (пакет 19.12, В3)
    inds = (brief.get("thermometer") or {}).get("indicators") or []
    k = next((i for i, x in enumerate(inds) if str(x.get("name", "")).startswith("SOFR")), None)
    if k is not None:
        inds[k] = ind
    d = fs["as_of"]
    return {"from": old, "to": d, "value": fs["value"],
            "text": f"SOFR − IORB обновена: {fs['value']:+.1f} б.п. за {d[8:10]}.{d[5:7]} (SOFR {fs['sofr']:.2f}%, NY Fed — 08:00 Ню Йорк)"}


def refresh_foreign(brief: dict, now_utc, fetch=None) -> dict | None:
    """
    19.12.2026 (пакет 19.12, Б4 — решено, вариант „б“): чуждите наблюдавани (Токио, Тайван) в 15:05 — днешното им затваряне. В 07:30 Берлин Токио обикновено още не е приключил в
    данните на Yahoo (~15 мин. закъснение) и редът показва вчерашната сесия; в 15:05 денят там е приключил. Подменя facts.price на реда в brief["watch"] (страницата; записаният
    сутрешен бриф не се пипа) и слага row["foreign_refresh"] — часа или причината, ако не стана (тогава сутрешният ред остава). → {"rows": [{ticker, ok, from, to, text}], "text"} или
    None (няма чужди). fetch(тикър) → (бари, метаданни) — за тестовете.
    """
    from src import watch_monitor as wm
    rows = [r for r in (brief or {}).get("watch") or [] if r.get("foreign") and wm.foreign_info(r.get("ticker"))]
    if not rows:
        return None
    now = _ny(now_utc)
    when = now.tz_convert("Europe/Berlin").strftime("%H:%M")
    out = []
    for r in rows:
        t, old = r["ticker"], ((r.get("facts") or {}).get("price") or {})
        info, x = wm.foreign_info(t), {"ticker": t, "ok": False, "from": old.get("date")}
        try:
            bars, meta = (fetch or wm.fetch_foreign)(t)
            new = wm.foreign_facts(t, bars, meta, info, now.tz_convert("UTC").to_pydatetime())
            if not new or new.get("close") is None:
                x["why"] = "Yahoo не даде бари"
            elif old.get("date") and str(new.get("date") or "") < str(old["date"]):
                x["why"] = f"Yahoo даде по-стар ден ({new.get('date')})"
            else:
                r.setdefault("facts", {})["price"] = new
                x.update(ok=True, to=new.get("date"), today=bool((new.get("foreign") or {}).get("today")), chg_pct=new.get("chg_1d_pct"),     # 22.12.2026 (Б2)
                         close_text=wm.money_local(new["close"], (new.get("foreign") or {}).get("currency")), place=wm.session_label(new.get("foreign")),
                         text=f"{t} {wm.money_local(new['close'], (new.get('foreign') or {}).get('currency'))} {new.get('chg_1d_pct', 0):+.1f}% ({wm.session_label(new.get('foreign'))})")
        except Exception as e:
            x["why"] = type(e).__name__
            print(f"[preopen] {t}: чуждият ред не се обнови: {type(e).__name__}: {e}")
        r["foreign_refresh"] = f"обновено в {when}" if x["ok"] else f"в {when} не се обнови ({x['why']}) — сутрешната стойност"
        out.append(x)
    good, bad = [x["text"] for x in out if x["ok"]], [f"{x['ticker']} ({x['why']})" for x in out if not x["ok"]]
    return {"rows": out, "text": "; ".join(([f"Чужди борси, обновени: {' · '.join(good)}"] if good else []) + ([f"не се обновиха: {', '.join(bad)} — редът е сутрешният"] if bad else [])) + "."}


def _calendar_fn():
    """16.11.2026 (т. 9): днешният икономически календар (Nasdaq) за очакванията; без модула → None."""
    try:
        from src import econ_calendar
        return econ_calendar.fetch_econ
    except Exception:
        return None


def _bls_fn():
    """04.12.2026 (Б8): BLS API за числата на данните; config.ENABLE_ECON_ACTUALS=0 → None."""
    if not config.ENABLE_ECON_ACTUALS:
        return None
    from src import econ_actuals
    return econ_actuals.fetch_bls


def _pending_deals() -> set:
    """11.11.2026 (т. 1): висящите сделки (data/deal_state.json) — graceful: провал → празно."""
    try:
        from src import spinoff_watch
        return set(spinoff_watch.pending_tickers())
    except Exception as e:
        print(f"[preopen] висящите сделки не се прочетоха: {type(e).__name__}: {e}")
        return set()


def red_8k(filings: list | None) -> list[str]:
    """10.11.2026 (т. 1): червеното предупреждение за 8-K т. 4.02 — qm_ep.red_8k."""
    from src import qm_ep
    return qm_ep.red_8k(filings)


# 10.11.2026 (т. 3): заглавие за икономически данни — по вида; измерено върху 2 923 реални заглавия на Reuters и AP (Google News, 01.10–10.11.2026):
# 23 попадения, всички за американски данни (или очакването им), нито едно странично; чуждите данни (UK, Индия, Китай, Бразилия) — вън.
_ECON_RX = {
    # 23.12.2026 (пакет 23.12-б, т. 2 / 5): PCE (преди CPI — „Core inflation accelerated …, Fed’s preferred measure shows“ е PCE), БВП, поръчки, жилища — видовете на календара
    # (econ_calendar.KEY_EVENTS). Измерено върху 5 190 записани заглавия (брифовете, карето, fixture-ите; 23.12): PCE — 5, всичките за PCE; БВП — 11, от тях 5 чужди
    # (Япония, Китай, Тайван — махат се от _ECON_FOREIGN), останалите за американския БВП; поръчки — 0; жилища — 0 (общото „home sales“ — вън: 1 фалшиво, седмичен преглед на AP).
    "PCE": r"\bPCE\b|personal consumption expenditures?|\bFed['’]?s?\s+(?:preferred|favou?red|favorite|go-to|main)\s+(?:inflation\s+)?(?:measure|gauge|metric|indicator)",
    "БВП": r"\bGDP\b|gross domestic product|\beconomy (?:grew|grows|expanded|expands|shr[ai]nk|shrank|contracted|contracts)\b",
    "поръчки": r"\bdurable[- ]goods\b|\bcapital goods orders\b",
    "жилища": r"\b(?:new|existing|pending)[- ]home sales\b|\bsales of (?:new|existing|previously owned) homes\b|\bhousing starts\b|\bbuilding permits\b|\bhome construction\b",
    "CPI": r"\bCPI\b|consumer[- ]prices?\b|\binflation (data|report|figures|numbers|reading|print)\b"
           r"|\binflation (ran|runs|rose|rises|heats? up|heated up|cool(s|ed)|eas(es|ed)|accelerat\w+|slow(s|ed)|jump(s|ed)|worsen(s|ed)|tick(s|ed))\b",
    "PPI": r"\bPPI\b|producer[- ]prices?\b|wholesale (prices|inflation)\b",
    "заетост": r"\bpayrolls?\b|\bnonfarm\b|\bjobs (report|data|numbers|figures)\b|\bjobless\b|\bunemployment (rate|claims|benefits|ticks|rises|rose|falls|fell|drops?|climbs?)\b"
               r"|\binitial claims\b|\bjob (growth|gains)\b|\bhiring (slows|slowed|picks up|picked up|surges|surged|jumps|jumped|rebounds)\b",
    "JOLTS": r"\bJOLTS\b|\bjob (openings|postings)\b",
    "ISM": r"\bISM\b|\bPMI\b|purchasing managers|\b(factory|services) activity\b",
    "retail sales": r"\bretail sales\b",
}
_ECON_FOREIGN = (r"\b(UK|U\.K\.|Britain|British|euro ?zone|Europe\w*|ECB|Lagarde|German\w*|France|French|Ital\w+|Spain|Spanish|Japan\w*|BOJ|China|Chinese|India\w*|RBI|"
                 r"Brazil\w*|Canad\w+|Australia\w*|Mexic\w*|Russia\w*|Turk\w+|Korea\w*|Swiss|Sweden|Swedish|Norw\w+|Global|world|"
                 r"Taiwan\w*|Hong Kong|Singapor\w+|Vietnam\w*|Indonesia\w*|Thai\w*|Philippin\w+|Malaysia\w*|Israel\w*|Saudi|Argentin\w+|Chile\w*|Poland|Polish|Dutch|Netherlands|"
                 r"Irish|Ireland|New Zealand|South Africa\w*)\b")                    # 23.12.2026 (т. 2): + Тайван („Taiwan … GDP“) и още
_ECON_US = r"\bUS\b|\bU\.S\.|\bAmerica\w*|\bWall St|\bFed\b|\bS&P\b|\bNasdaq\b|\bDow\b|\bTreasur"


def econ_kind(title: str | None) -> str | None:
    """10.11.2026 (т. 3): видът икономически данни в заглавието (CPI / PPI / заетост / JOLTS / ISM / retail sales) или None; чужда държава без US белег → None. Чиста функция."""
    import re
    t = title or ""
    for k, rx in _ECON_RX.items():
        if re.search(rx, t, re.I):
            return None if re.search(_ECON_FOREIGN, t, re.I) and not re.search(_ECON_US, t, re.I) else k
    return None


def econ_since(now_utc) -> pd.Timestamp:
    """Началото на прозореца — днес PREOPEN_ECON_SINCE_NY (08:30) Ню Йорк, като UTC."""
    now = _ny(now_utc)
    h, m = (int(x) for x in config.PREOPEN_ECON_SINCE_NY.split(":"))
    return now.normalize().replace(hour=h, minute=m).tz_convert("UTC")


def _title_source(item: dict) -> tuple[str, str]:
    """Google News слага издателя в края („… - Reuters“, „… - AP News“) — заглавието без него и издателят; иначе заглавието и името на фийда."""
    t, src = str(item.get("title") or "").strip(), str(item.get("source") or "")
    if " - " in t:
        head, tail = t.rsplit(" - ", 1)
        if tail.strip() and len(tail.split()) <= 3 and tail.strip().split()[0].lower() in src.lower():
            return head.strip(), tail.strip()
    return t, src


def econ_headlines(items: list[dict], now_utc, max_n: int | None = None) -> list[dict]:
    """
    10.11.2026 (т. 3): заглавията за икономически данни в прозореца [econ_since, now] — дословно (без издателя в края при Google News), с източника и часа
    (Ню Йорк и Берлин), първите по време (първото е обикновено самото съобщение); едно и също заглавие от два фийда — веднъж. Без AI. Чиста функция.
    → [{title, source, kind, published, time_ny, time_berlin, link?}]
    """
    since, now = econ_since(now_utc), pd.Timestamp(now_utc).tz_convert("UTC") if pd.Timestamp(now_utc).tzinfo else pd.Timestamp(now_utc).tz_localize("UTC")
    rows, seen = [], set()
    for it in items or []:
        try:
            ts = pd.Timestamp(it.get("published")).tz_convert("UTC") if it.get("published") else None
        except Exception:
            ts = None
        if ts is None or ts < since or ts > now:
            continue
        title, src = _title_source(it)
        k = econ_kind(title)
        key = title.lower()[:90]
        if not k or key in seen:
            continue
        seen.add(key)
        row = {"title": title, "source": src, "kind": k, "published": ts.strftime("%Y-%m-%dT%H:%MZ"),
               "time_ny": ts.tz_convert(NY).strftime("%H:%M"), "time_berlin": ts.tz_convert("Europe/Berlin").strftime("%H:%M")}
        if it.get("link"):
            row["link"] = it["link"]
        rows.append(row)
    rows.sort(key=lambda r: r["published"])
    return rows[:max_n or config.PREOPEN_ECON_MAX]


def fetch_econ(now_utc) -> dict:
    """10.11.2026 (т. 3): заглавията от config.NEWS_RSS_FEEDS след econ_since (мрежа; всеки фийд в try/except в news_aggregator._fetch_rss) → {"items", "feeds", "feeds_empty"}."""
    from src import news_aggregator
    since = econ_since(now_utc).timestamp()
    items, empty = [], []
    for src, url in config.NEWS_RSS_FEEDS.items():
        got = news_aggregator._fetch_rss(url, src, 2, limit=100, since_ts=since)
        (items.extend(got) if got else empty.append(src))
    return {"items": items, "feeds": len(config.NEWS_RSS_FEEDS), "feeds_empty": empty}


def econ_block(fetched: dict | None, now_utc) -> tuple[list[dict], str | None]:
    """Заглавията и бележка при провал: нито един фийд не върна нищо след 08:30 Ню Йорк → „не се провериха“ (≠ „няма“)."""
    f = fetched or {}
    if f.get("feeds") and len(f.get("feeds_empty") or []) >= f["feeds"]:
        return [], f"нито един от {f['feeds']} фийда не върна заглавия след {config.PREOPEN_ECON_SINCE_NY} Ню Йорк"
    return econ_headlines(f.get("items") or [], now_utc), None


def attach_expectations(rows: list[dict], calendar_fn, day, fallback: list[dict] | None = None) -> None:
    """
    16.11.2026 (пакет 16.11, т. 9): към всяко заглавие за данни — очакванията от календара на Nasdaq за деня (econ_calendar.expectations_for по вида: CPI, PPI, заетост, JOLTS,
    ISM, retail sales); без съвпадение / без консенсус → „очаквания: няма данни“; календарът не се изтегли → „очаквания: не се провериха (…)“. Реално 13.11: „PPI … 6.5% y/y“
    без „под очакваното: 0.3% срещу 0.4%“. Без calendar_fn (тестове, стар повикващ) — нищо. Мутира rows.
    23.12.2026 (пакет 23.12-б, т. 2): Nasdaq не отговори или няма консенсус за вида → сутрешният календар (fallback — днешните редове от брифа; основните — по
    ForexFactory, с етикета на източника); „не се провериха (Nasdaq: …)“ — само когато и там няма консенсус (23.12: „не се провериха (Nasdaq: ReadTimeout)“ при консенсус
    0.2% за базовия PCE от ForexFactory).
    """
    if calendar_fn is None:
        return
    from src import econ_calendar
    err = None
    try:
        cal = calendar_fn(day)
    except Exception as e:
        print(f"[preopen] календарът за очакванията: {type(e).__name__}: {e}")
        cal, err = None, type(e).__name__
    fb = [r for r in fallback or [] if r.get("event")]
    fb_src = "ForexFactory" if fb and all(r.get("source") == "ForexFactory" for r in fb if r.get("consensus")) and any(r.get("consensus") for r in fb) else "сутрешният календар"
    for x in rows:
        txt = econ_calendar.expectations_for(x.get("kind"), cal) if cal is not None else None
        if (txt is None or txt.startswith("очаквания: няма данни")) and fb:
            alt = econ_calendar.expectations_for(x.get("kind"), fb, source=fb_src)
            if not alt.startswith("очаквания: няма данни"):
                txt = alt
        x["expectations"] = txt if txt is not None and not (err and txt.startswith("очаквания: няма данни")) else f"очаквания: не се провериха (Nasdaq: {err})"


# ──────────────────────────────────────────────────────────────────────────
# 12.11.2026 (т. 1): „Пазарът преди отварянето“ — фючърсите ES / NQ и компаниите с тегло > 2% в S&P 500 с гап ≥ ±3% (в двете посоки)
# ──────────────────────────────────────────────────────────────────────────
_XLSX = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_MON = {m: i for i, m in enumerate(("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"), 1)}


def parse_spy_holdings(data: bytes) -> dict:
    """
    Дневните позиции на SPY (SSGA, xlsx) → {"as_of": "2026-11-11", "rows": [{"ticker", "name", "cusip", "weight"}]}. Без openpyxl: xlsx е zip с XML (xl/sharedStrings.xml +
    xl/worksheets/sheet1.xml). Заглавният ред е този с „Ticker“ и „Weight“; редове без тикър или без число за тегло (бележките под таблицата) отпадат. Тикърът — във вида на
    Yahoo („BRK.B“ → „BRK-B“). Чиста функция; непознат формат → ValueError / KeyError.
    """
    import io
    import re
    import zipfile
    import xml.etree.ElementTree as ET
    z = zipfile.ZipFile(io.BytesIO(data))
    try:
        shared = ["".join(t.text or "" for t in si.iter(_XLSX + "t")) for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall(_XLSX + "si")]
    except KeyError:
        shared = []
    table = []
    for r in ET.fromstring(z.read("xl/worksheets/sheet1.xml")).iter(_XLSX + "row"):
        row = {}
        for c in r.findall(_XLSX + "c"):
            col = re.match(r"[A-Z]+", c.get("r") or "")
            v = c.find(_XLSX + "v")
            if v is not None and v.text is not None:
                x = shared[int(v.text)] if c.get("t") == "s" else v.text
            else:
                t = c.find(f"{_XLSX}is/{_XLSX}t")
                x = t.text if t is not None else None
            if col and x is not None and str(x).strip():
                row[col.group(0)] = str(x).strip()
        table.append(row)
    as_of = None
    for row in table[:10]:
        for v in row.values():
            m = re.search(r"As of (\d{1,2})-([A-Za-z]{3})-(\d{4})", v)
            if m and m.group(2).title() in _MON:
                as_of = dt.date(int(m.group(3)), _MON[m.group(2).title()], int(m.group(1))).isoformat()
    hdr = next((i for i, row in enumerate(table) if "Ticker" in row.values() and "Weight" in row.values()), None)
    if hdr is None:
        raise ValueError("няма заглавен ред с Ticker и Weight")
    cols = {v: k for k, v in table[hdr].items()}
    out = []
    for row in table[hdr + 1:]:
        t = row.get(cols["Ticker"])
        try:
            w = float(row.get(cols["Weight"]))
        except (TypeError, ValueError):
            continue
        if not t or t == "-":
            continue
        out.append({"ticker": t.replace(".", "-").upper(), "name": row.get(cols.get("Name", ""), ""), "cusip": row.get(cols.get("Identifier", ""), ""), "weight": w})
    if not out:
        raise ValueError("няма позиции")
    return {"as_of": as_of, "rows": out}


def company_weights(rows: list[dict], min_pct: float | None = None) -> list[dict]:
    """
    Теглото по КОМПАНИЯ — класовете на една компания заедно (емитентът = първите 6 знака на CUSIP: GOOGL 02079K305 + GOOG 02079K107 = Alphabet). Над min_pct
    (config.PREOPEN_MEGA_WEIGHT_PCT) → [{"ticker" (класът с по-голямото тегло), "tickers", "name", "weight"}], по тегло. Чиста функция.
    """
    min_pct = config.PREOPEN_MEGA_WEIGHT_PCT if min_pct is None else min_pct
    by: dict[str, list[dict]] = {}
    for r in rows or []:
        by.setdefault((r.get("cusip") or "")[:6] or r["ticker"], []).append(r)
    out = []
    for grp in by.values():
        grp = sorted(grp, key=lambda r: -r["weight"])
        w = sum(r["weight"] for r in grp)
        if w > min_pct:
            out.append({"ticker": grp[0]["ticker"], "tickers": [r["ticker"] for r in grp], "name": grp[0].get("name") or grp[0]["ticker"], "weight": round(w, 2)})
    return sorted(out, key=lambda x: -x["weight"])


def last_weights(day: str | None, folder=None) -> dict | None:
    """Последните записани тегла (data/preopen/<дата>.json, market.weights) от ден ПРЕДИ day — резервът, когато днес SSGA не отговори. Нищо → None."""
    d = pathlib.Path(folder or config.DATA_DIR / "preopen")
    try:
        files = sorted(d.glob("*.json"), reverse=True)
    except Exception:
        return None
    for f in files:
        if day and f.stem >= day:
            continue
        try:
            w = (json.loads(f.read_text(encoding="utf-8")).get("market") or {}).get("weights") or {}
            if w.get("companies"):
                return {k: w[k] for k in ("as_of", "source", "companies") if k in w}
        except Exception:
            continue
    return None


def fetch_weights(day: str | None = None, get=None, folder=None) -> dict:
    """
    Теглата (мрежа): позициите на SPY от SSGA (config.SPY_HOLDINGS_URL) → {"as_of", "source", "companies"}. Провал → последните записани (last_weights) с "stale" и
    причината; без тях → {"error": причината}. Не вдига.
    """
    try:
        if get is None:
            import requests
            r = requests.get(config.SPY_HOLDINGS_URL, headers={"User-Agent": "Mozilla/5.0"}, timeout=30)
            r.raise_for_status()
            data = r.content
        else:
            data = get(config.SPY_HOLDINGS_URL)
        p = parse_spy_holdings(data)
        return {"as_of": p["as_of"], "source": "позициите на SPY от SSGA", "companies": company_weights(p["rows"]),
                "heavy": [c["ticker"] for c in company_weights(p["rows"], min_pct=config.EARNINGS_FALLBACK_MIN_WEIGHT_PCT)]}   # 22.12.2026 (А2): кандидатите за ≥ $100 млрд
    except Exception as e:
        why = f"SSGA: {type(e).__name__}"
        print(f"[preopen] теглата в S&P 500 не се изтеглиха: {type(e).__name__}: {e}")
    prev = last_weights(day, folder)
    return {**prev, "stale": True, "error": why} if prev else {"error": why}


def fetch_market(symbols: list[str]) -> dict:
    """
    5-минутни бари с премаркет за фючърсите и големите компании — ОТДЕЛНО от универса (LAST_FETCH и покритието не се пипат); 5 дни, защото фючърсите търгуват почти
    денонощно и след уикенда „предишната сесия“ е петък. → {символ: кадър}.
    """
    import yfinance as yf
    from src import sessions
    start, end = sessions.intraday_range(pd.Timestamp.now(tz=NY).date())       # 27.11.2026: явни дати (period="5d" след празника — без днешните бари)
    out = {}
    data = yf.download(list(symbols), start=start, end=end, interval="5m", prepost=True, group_by="ticker", progress=False, threads=True, auto_adjust=False)
    for t in symbols:
        try:
            df = (data[t] if isinstance(data.columns, pd.MultiIndex) else data).dropna(subset=["Close"])
            if len(df):
                out[t] = df[["Open", "High", "Low", "Close", "Volume"]]
        except Exception:
            continue
    return out


def fetch_quotes(symbols: list[str]) -> dict:
    """
    27.11.2026 (уикенд пакет, т. 3): втори източник за фючърсите — котировката на Yahoo (Ticker.fast_info: lastPrice, previousClose), когато 5-минутните бари липсват. На 27.11 ES=F
    и NQ=F нямаха бари след 25.11 23:55, а котировката имаше цена (ES 7302, NQ 26659.5). Провал на символ → без него. → {символ: {"price", "previous_close"}}.
    """
    import yfinance as yf
    out = {}
    for s in symbols:
        try:
            fi = yf.Ticker(s).fast_info
            p, pc = float(fi.last_price), float(fi.previous_close)
            if p == p and p > 0:
                out[s] = {"price": p, "previous_close": pc if pc == pc and pc > 0 else None}
        except Exception as e:
            print(f"[preopen] котировка {s}: {type(e).__name__}: {e}")
    return out


def futures_point(frame, quote: dict | None, now_utc) -> dict | None:
    """
    27.11.2026 (уикенд пакет, т. 3): фючърсът спрямо затварянето на предишната сесия — от 5-минутните бари (premarket_point); без тях — от котировката (quote), спрямо
    редовното затваряне на предишната сесия от баровете (16:00, или 13:00 след съкратена), а без бари изобщо — спрямо предишния сетълмент на котировката. Етикет "source": "bars" /
    "quote". Чиста функция.
    """
    from src import sessions
    p = premarket_point(frame, now_utc)
    if p and p.get("prev_close"):
        return {**p, "source": "bars"}
    if not (quote and quote.get("price")):
        return None
    now = _ny(now_utc)
    prev = sessions.prev_session(now.date())
    base, base_label = None, None
    if frame is not None and len(frame) and "Close" in frame:
        ix = pd.DatetimeIndex(frame.index)
        ix = (ix.tz_localize("UTC") if ix.tz is None else ix).tz_convert(NY)
        mins = ix.hour * 60 + ix.minute
        reg = frame[(ix.date == prev) & (mins >= OPEN_MIN) & (mins < sessions.close_minute(prev))]["Close"].dropna()
        if len(reg):
            cm = sessions.close_minute(prev)
            base, base_label = float(reg.iloc[-1]), f"{cm // 60:02d}:{cm % 60:02d} на {prev:%d.%m}"
    if base is None and quote.get("previous_close"):
        base, base_label = float(quote["previous_close"]), "предишния сетълмент на договора"
    if not base:
        return None
    return {"session": prev.isoformat(), "prev_close": base, "pm_price": float(quote["price"]), "pm_bars": 0, "pm_volume": None,
            "pm_last_ny": "котировка", "source": "quote", "base_label": base_label}


def _num(x: float, nd: int = 2) -> str:
    return f"{x:,.{nd}f}".replace(",", " ")


def market_block(frames: dict, weights: dict | None, now_utc, fetch_error: str | None = None, quotes: dict | None = None) -> dict:
    """
    Фючърсите (config.PREOPEN_FUTURES) — промяната спрямо 16:00 Ню Йорк на предишната сесия (последният 5-минутен бар на редовната сесия, като при акциите — premarket_point);
    компаниите с тегло > PREOPEN_MEGA_WEIGHT_PCT — с гап ≥ ±PREOPEN_MEGA_GAP_PCT (в двете посоки), другите — изброени като „под“. → {"futures", "futures_missing", "mega",
    "mega_quiet", "mega_missing", "weights", "session", "text"} — "text" са готовите изречения за карето и имейла (едно място). Чиста функция.
    """
    now = _ny(now_utc)
    out = {"futures": [], "futures_missing": [], "mega": [], "mega_quiet": [], "mega_missing": [], "weights": weights or {}, "session": None}
    from src import futures_roll
    roll = futures_roll.contracts(now.date())                                          # 17.12.2026 (пакет 17.12, Б7): седмицата на смяна на договора
    for sym, label in config.PREOPEN_FUTURES.items():
        rc, rp = roll.get(sym), None
        if rc:
            rp = premarket_point((frames or {}).get(rc), now)                          # следващият договор — цената и затварянето от един договор
        p = rp if (rp and rp["prev_close"]) else futures_point((frames or {}).get(sym), (quotes or {}).get(sym), now)          # 27.11.2026 (т. 3): без бари — котировката
        if not p or not p["prev_close"]:
            out["futures_missing"].append(label)
            continue
        out["session"] = out["session"] or p["session"]
        out["futures"].append({"symbol": sym, "label": label, "price": round(p["pm_price"], 2), "prev_close": round(p["prev_close"], 2),
                               "chg_pct": _pct(p["pm_price"], p["prev_close"]), "last_ny": p["pm_last_ny"], "source": p.get("source", "bars"),
                               **({"base_label": p["base_label"]} if p.get("base_label") else {}),
                               **({"contract": rc, "roll_note": futures_roll.note(now.date(), rc)} if rp and rp["prev_close"] else {})})
    for c in (weights or {}).get("companies") or []:
        p = premarket_point((frames or {}).get(c["ticker"]), now)
        if not p or not p["prev_close"]:
            out["mega_missing"].append(c["ticker"])
            continue
        out["session"] = out["session"] or p["session"]
        g = _pct(p["pm_price"], p["prev_close"])
        row = {**c, "gap_pct": g, "pm_price": round(p["pm_price"], 2), "prev_close": round(p["prev_close"], 2), "pm_last_ny": p["pm_last_ny"]}
        (out["mega"] if abs(g) >= config.PREOPEN_MEGA_GAP_PCT else out["mega_quiet"]).append(row)
    out["mega"].sort(key=lambda x: -abs(x["gap_pct"]))
    out["text"] = market_text(out, fetch_error)
    return out


def market_text(m: dict, fetch_error: str | None = None) -> list[str]:
    """Изреченията за реда „Пазарът преди отварянето“ (каре и имейл). Чиста функция."""
    s = m.get("session")
    when = f" на {s[8:10]}.{s[5:7]}" if s else ""
    lines = []
    from src import sessions
    fut = [f"{f['label']} {f['chg_pct']:+.2f}% ({_num(f['price'])} в {f['last_ny']}" + (f"; {f['roll_note']}" if f.get("roll_note") else "") + ")" if f.get("source", "bars") == "bars" else
           f"{f['label']} {f['chg_pct']:+.2f}% ({_num(f['price'])} — котировка Yahoo, без 5-мин. бари; спрямо {f.get('base_label') or 'предишното затваряне'})"     # 27.11.2026 (т. 3)
           for f in m.get("futures") or []]
    cm = sessions.close_minute(s) if s else 16 * 60
    if fut:
        lines.append("Фючърси: " + ", ".join(fut) + f" — спрямо {cm // 60:02d}:{cm % 60:02d} Ню Йорк{when}."
                     + (f" Без данни: {', '.join(m['futures_missing'])}." if m.get("futures_missing") else ""))
    elif m.get("futures_missing"):
        lines.append(f"Фючърсите ({', '.join(m['futures_missing'])}) — без цена в премаркета (Yahoo{': ' + fetch_error if fetch_error else ''}).")
    w = m.get("weights") or {}
    thr, gap = f"{config.PREOPEN_MEGA_WEIGHT_PCT:g}", f"{config.PREOPEN_MEGA_GAP_PCT:g}"
    if not w.get("companies"):
        lines.append(f"Компаниите с тегло > {thr}% в S&P 500 не са проверени — теглата не се изтеглиха ({w.get('error') or 'няма данни'}).")
        return lines
    wa = w.get("as_of")
    src = f"по {w.get('source') or 'SPY'}" + (f", към {wa[8:10]}.{wa[5:7]}" if wa else "") + (f"; днешните не се изтеглиха — {w['error']}" if w.get("stale") else "")
    name = lambda x: x["ticker"] + (f" (с {', '.join(t for t in x['tickers'] if t != x['ticker'])})" if len(x.get("tickers") or []) > 1 else "")
    head = f"С тегло > {thr}% в S&P 500 ({src})"
    if m.get("mega"):
        lines.append(head + f" и гап ≥ ±{gap}%: " + "; ".join(
            f"{name(x)} {x['gap_pct']:+.1f}% (${x['pm_price']:.2f}; затваряне ${x['prev_close']:.2f}; тегло {x['weight']:.1f}%)" for x in m["mega"]) + ".")
        if m.get("mega_quiet"):
            lines.append(f"Под ±{gap}%: " + ", ".join(name(x) for x in m["mega_quiet"]) + ".")
    elif m.get("mega_quiet"):
        lines.append(head + f": няма гап ≥ ±{gap}% (" + ", ".join(f"{name(x)} {x['gap_pct']:+.1f}%" for x in m["mega_quiet"]) + ").")
    if m.get("mega_missing"):
        lines.append(f"Без цена в премаркета: {', '.join(m['mega_missing'])}" + (f" (Yahoo: {fetch_error})" if fetch_error else "") + ".")
    return lines


def market_section(market_fn, weights_fn, now_utc, day: str, quote_fn=None) -> dict:
    """Теглата → символите (фючърсите + компаниите) → бари → market_block. Провал на тегленето на бари → редът казва „без цена“, не изчезва."""
    weights = weights_fn(day) if weights_fn else None
    from src import futures_roll
    syms = list(config.PREOPEN_FUTURES) + list(futures_roll.contracts(_ny(now_utc).date()).values()) + [c["ticker"] for c in (weights or {}).get("companies") or []]   # 17.12.2026 (Б7)
    frames, err = {}, None
    try:
        frames = market_fn(syms) if market_fn else {}
    except Exception as e:
        err = type(e).__name__
        print(f"[preopen] фючърсите и големите компании не се изтеглиха: {type(e).__name__}: {e}")
    quotes = {}
    no_bars = [s for s in config.PREOPEN_FUTURES if not premarket_point(frames.get(s), now_utc)]
    if no_bars and quote_fn is not False:                                              # 27.11.2026 (т. 3): втори източник за фючърсите
        try:
            quotes = (quote_fn or fetch_quotes)(no_bars)
            print(f"[preopen] фючърси без 5-мин. бари: {', '.join(no_bars)} — котировка за {', '.join(quotes) or 'нито един'}")
        except Exception as e:
            print(f"[preopen] котировките на фючърсите: {type(e).__name__}: {e}")
    return market_block(frames, weights, now_utc, err, quotes)


def foreign_moves(fr: dict | None) -> list[dict]:
    """
    22.12.2026 (пакет 22.12, Б2): чуждите наблюдавани, затворили ДНЕШНАТА местна сесия на ≥ ±config.PREOPEN_FOREIGN_EMAIL_PCT (в 15:05 Берлин Токио и Тайван са затворили) —
    повод за имейла. Реално 21.12: 6324.T +10.2%, 2049.TW +9.9% (6481.T +4.6% — не). Без днешно затваряне (Yahoo още не го показва) — не. Чиста функция.
    """
    return [x for x in (fr or {}).get("rows") or [] if x.get("ok") and x.get("today") and isinstance(x.get("chg_pct"), (int, float))
            and abs(x["chg_pct"]) >= config.PREOPEN_FOREIGN_EMAIL_PCT]


def has_news(res: dict) -> bool:
    """
    Повод за имейл: нещо, което карето показва на главната страница — ниво или гап при днешните карти, гап при наблюдавани, гап ≥ +10% (EP), сутрешните EP кандидати
    (10.11.2026), груповото движение (04.12.2026) или излезли данни. Новините и големите имена от S&P 500 сами — не (12.11 и 04.12.2026).
    20.12.2026 (пакет 20.12): данните са числата (econ_today), не заглавията — те са в одита; върху 32-те записани карета (04.11–18.12) поводът е същият без 13.11.
    22.12.2026 (пакет 22.12, Б1–Б2): и име с тегло > 2% в S&P 500 с гап ≥ ±3% само по себе си (отменя правилото от 12.11 / 04.12; GOOGL +3.8% на 21.12 — без имейл),
    и чужд наблюдаван тикър, затворил днес на ≥ ±5% (foreign_moves; 21.12: 6324.T +10.2%, 2049.TW +9.9%).
    """
    from src import main_page
    return bool(any(res.get(k) for k in ("gaps", "watch", "cards", "ep_morning")) or main_page.card_levels(res) or (res.get("econ_today") or {}).get("released")
                or (res.get("group_moves") or {}).get("rows") or (res.get("market") or {}).get("mega") or foreign_moves(res.get("foreign_refresh")))


def qm_ep_sector_bounce(gaps: list[dict]) -> list[dict]:
    """06.11.2026 (т. 10): етикетът „секторен отскок“ върху всички гапове на деня (и над PREOPEN_MAX_ROWS). Graceful: провал → без етикет."""
    try:
        from src import qm_ep
        return qm_ep.sector_bounce([g["ticker"] for g in gaps or []])
    except Exception as e:
        print(f"[preopen] секторен отскок: {type(e).__name__}: {e}")
        return []


def regime_change(brief: dict | None, day: str) -> dict | None:
    """
    20.12.2026 (решение на Венци): преизчисляването в 15:05 смени режима → {"from", "to", "at", "line"} — повод за имейл и без друго в карето; само при смяна на режима, не при промени
    в картите. at — часът на обновяването по график (PREOPEN 09:05 Ню Йорк) в Берлин: 15:05, в седмиците с разминаване на лятното време — 14:05. Чиста функция.
    """
    r, t = (brief or {}).get("recomputed") or {}, (brief or {}).get("thermometer") or {}
    a, b = r.get("morning_regime"), t.get("regime")
    if not (a and b) or a == b:
        return None
    at = r.get("at") or pd.Timestamp(f"{day} 09:05", tz=NY).tz_convert("Europe/Berlin").strftime("%H:%M")     # 23.12.2026 (т. 3): часът на преизчисляването (14:05)
    return {"from": a, "to": b, "at": at, "line": (t.get("rule") or {}).get("line") or t.get("regime_reason") or ""}


def email_subject(res: dict) -> str:
    """Темата: смяна на режима — „Режимът е сменен в 15:05: X → Y“; иначе броят гапове / нива / наблюдавани. Чиста функция."""
    from src import main_page
    rc, day, lv = res.get("regime_change"), res["date"], main_page.card_levels(res)
    if rc:
        return f"Режимът е сменен в {rc['at']}: {rc['from']} → {rc['to']}"
    parts = [x for x in (f"{len(res['gaps'])} гапа" if res["gaps"] else "", f"{len(lv)} нива" if lv else "", f"{len(res['cards'])} карти" if res.get("cards") else "",
                         f"{len(res['watch'])} наблюдавани" if res["watch"] else "",
                         f"{len((res.get('market') or {}).get('mega'))} от > 2% в S&P" if (res.get("market") or {}).get("mega") else "",          # 22.12.2026 (Б1)
                         f"{len(foreign_moves(res.get('foreign_refresh')))} чужди ≥ ±{config.PREOPEN_FOREIGN_EMAIL_PCT:g}%" if foreign_moves(res.get("foreign_refresh")) else "") if x]   # Б2
    return f"Преди отварянето · {day[8:10]}.{day[5:7]}" + (" — " + ", ".join(parts) if parts else "")


def send_email(res: dict, prev: dict | None, now) -> dict:
    """
    Един имейл от карето: при смяна на режима (и без друго, и ако обикновеният вече е пратен — но смяната само веднъж) или когато има нещо (has_news). → записът за res["email"].
    """
    from src import emailer
    was = (prev or {}).get("email") or {"sent": False}
    rc = res.get("regime_change")
    if not ((rc and not was.get("regime_change")) or (has_news(res) and not was.get("sent"))):
        return was
    subj = email_subject(res)
    ok = emailer.send_brief(email_html(res), subj)
    return {"sent": bool(ok), "subject": subj, "at_utc": now.strftime("%H:%M"), **({"regime_change": True} if rc and ok else {})}


def main_page_line(brief: dict | None) -> str | None:
    """23.12.2026 (т. 4): редът „↻ Преизчислено с данните за ДД.ММ — нови карти: …“ (main_page.recomputed_line); провал → None."""
    try:
        from src import main_page
        return main_page.recomputed_line(brief)
    except Exception as e:
        print(f"[preopen] редът за преизчисляването: {type(e).__name__}: {e}")
        return None


def email_html(res: dict) -> str:
    """
    Имейлът в 15:05 — същото, което показва главната страница (20.12.2026, пакет 20.12; main_page.box): смяната на режима, събитията, „Данни днес“, гаповете (EP), отчетът на
    наблюдаван и новите заглавия за нашите тикъри. Покритието, фючърсите, източниците — в одитната страница. Чиста функция.
    """
    from src import main_page
    e = _html.escape
    rc, b = res.get("regime_change"), main_page.box(res)
    row = lambda x: f"<div style='margin:4px 0'>{x}</div>"
    head = lambda x: f"<div style='margin-top:10px'><b>{x}</b></div>"
    parts = [f"<div style='font-family:Arial,sans-serif;font-size:13px;color:#111'><b>Преди отварянето · {e(res['date'][8:10])}.{e(res['date'][5:7])}, {e(res.get('time_berlin', ''))}</b>"]
    if rc:                                                                          # 20.12.2026: първо новото — режимът и условията му
        parts.append(f"<div style='margin-top:8px;padding:8px 10px;border-left:4px solid #991b1b;font-size:15px'><b>Режимът е сменен: {e(rc['from'])} → {e(rc['to'])}</b>"
                     + (f"<div style='font-size:12.5px;margin-top:3px'>{e(rc['line'])}</div>" if rc.get("line") else "")
                     + (f"<div style='font-size:12.5px;margin-top:3px'><b>{e(config.CASH_BLOCK_TEXT)}.</b></div>" if rc["to"] == "Cash" else "") + "</div>")
    if res.get("recomputed_line"):                                                 # 23.12.2026 (т. 4): след режима — с какви данни и кои карти са нови
        parts.append(f"<div style='margin-top:8px;padding:4px 8px;border-left:3px solid #ca8a04'><b>{e(res['recomputed_line'])}</b></div>")
    parts += [f"<div style='margin-top:6px;color:#92400e'>⚠ {e(w)}</div>" for w in b["warn"]]
    parts += [f"<div style='margin-top:8px'><b>{e(x)}</b></div>" for x in main_page.moves({"preopen": res})]
    if b["events"]:
        parts.append("<div style='margin-top:8px'></div>")
        parts += [row((f"<b>{e(x['ticker'])}</b> " if x["ticker"] else "") + f"<span style='color:{'#991b1b' if x['bad'] else '#166534'}'>{e(x['text'])}</span>") for x in b["events"]]
    parts += [f"<div style='margin:6px 0;padding:4px 8px;border-left:3px solid #ca8a04'><b>📊 {e(r['text'])}</b></div>" for r in res.get("watch_earnings") or []]
    if b.get("data_missing"):                                                       # 22.12.2026 (Е3): календарът не се изтегли — казва се
        parts += [head("Данни днес"), f"<div style='margin:4px 0;color:#92400e'>⚠ {e(b['data_missing'])}</div>"]
    if b["data"] or b.get("data_heads"):
        parts.append(head("Данни днес"))
        parts += [row(f"<b>{e(d['name'])}</b> {e(d['text'])}" if d["out"] else f"{e(d['time'] or '—')} · {e(d['name'])}" + (f" ({e(d['text'])})" if d["text"] else "")) for d in b["data"]]
        parts += [row("📰 " + (f"<a href='{e(h['link'])}'>„{e(h['title'])}“</a>" if h.get("link") else f"„{e(h['title'])}“")       # 23.12.2026 (т. 5): числото липсва — заглавието
                      + f" <span style='color:#6b7280'>· {e(h['source'])}" + (f" · {e(h['time'])}" if h.get("time") else "") + f" · за {e(', '.join(h['events']))}</span>")
                  for h in b.get("data_heads") or []]
    if b["gaps"] or b["ep_morning"]:
        parts.append(head("EP — гапове в премаркета"))
        parts += [f"<div style='margin:4px 0;color:#92400e'>{e(x)}</div>" for x in b["bounce"] if b["gaps"]]
        if (res.get("market_gap") or {}).get("gap"):
            parts.append("<div style='margin:4px 0;color:#92400e'>⚠ ден на пазарен гап — гаповете без собствена новина са пазарният ход</div>")
        parts += [row(f"<b>{e(g['ticker'])}</b>" + (f" · {e(g['company'])}" if g.get("company") else "") + f" <b>{e(g['gap'])}</b> {e(g['text'])}"
                      + "".join(f" · {e(n)}" for n in g["notes"]) + "".join(f"<br><b style='color:#991b1b'>{e(x)}</b>" for x in g["red"])) for g in b["gaps"]]
        parts += [row(f"<b>{e(t)}</b> {e(x)}") for t, x in b["ep_morning"].items()]
    ours, nb = main_page.ours_split((res.get("news") or {}).get("ours"), res.get("ours_keep"))    # 23.12.2026 (т. 6): тикър само от книгите — само в одита
    if ours:
        parts.append(head("Нови заглавия за нашите тикъри"))
        parts += [row(f"<b>{e(', '.join(x['tickers']))}</b> {e(main_page.strip_tail(x.get('title'), x.get('source')))} <span style='color:#6b7280'>· {e(x.get('source') or '')}</span>") for x in ours]
    if nb["skip"]:                                                                  # един сив ред — както на страниците (В3)
        parts.append(f"<div style='margin:6px 0;color:#6b7280;font-size:12px'>{e(main_page.books_only_note(nb))}</div>")
    return "".join(parts) + f"<div style='margin-top:12px;font-size:12px'><a href='{e(config.DASHBOARD_URL)}'>Отвори брифа</a></div></div>"


LAST_FETCH: dict = {}          # 04.11.2026 (С3): {"batches", "batches_failed"} от последното fetch_5m


def fetch_5m(tickers: list[str], batch_size: int | None = None) -> dict:
    """
    5-минутни бари с премаркет от предишната сесия до днес, на партиди (както qm_ep.fetch_5m). Партида с провал — ред в лога и LAST_FETCH (04.11.2026, С3), останалите минават.
    27.11.2026 (уикенд пакет, т. 1): с ЯВНИ дати (sessions.intraday_range) — с period="2d" на 27.11 Yahoo не върна премаркета (0 от 918), каретата падна.
    """
    import yfinance as yf
    from src import sessions
    start, end = sessions.intraday_range(pd.Timestamp.now(tz=NY).date(), back_days=1)
    out = {}
    bs = batch_size or config.QM_EP_BATCH
    LAST_FETCH.clear()
    LAST_FETCH.update(batches=(len(tickers) + bs - 1) // bs, batches_failed=0)
    for i in range(0, len(tickers), bs):
        batch = tickers[i:i + bs]
        try:
            data = yf.download(batch, start=start, end=end, interval="5m", prepost=True, group_by="ticker", progress=False, threads=True, auto_adjust=False)   # 27.11.2026: явни дати
        except Exception as e:
            LAST_FETCH["batches_failed"] += 1
            print(f"[preopen] партида {i // bs + 1}: {type(e).__name__}: {e}")
            continue
        for t in batch:
            try:
                df = (data[t] if isinstance(data.columns, pd.MultiIndex) else data).dropna(subset=["Close"])
                if len(df):
                    out[t] = df[["Open", "High", "Low", "Close", "Volume"]]
            except Exception:
                continue
    return out


def coverage(diag: dict, fetch: dict | None = None, universe_note: str | None = None) -> dict:
    """
    04.11.2026 (четвърти преглед, С3): {"with_pm", "requested", "batches", "batches_failed", "partial", "reason"} — „частично“ при паднала партида, непълен универс или под
    config.PREOPEN_MIN_PM_SHARE от поисканите с бари в премаркета. До 04.11 ok = „поне един тикър“ и карето казваше „Нищо за отбелязване … в универса“ и при 5 от 918. Чиста функция.
    """
    n, k = diag.get("requested") or 0, diag.get("with_pm") or 0
    fetch = fetch or {}
    why = []
    if fetch.get("batches_failed"):
        why.append(f"{fetch['batches_failed']} от {fetch.get('batches')} партиди не се изтеглиха")
    if n and k < config.PREOPEN_MIN_PM_SHARE * n:
        why.append(f"премаркет само за {k} от {n} тикъра")
    if universe_note:
        why.append(universe_note)
    return {"with_pm": k, "requested": n, "batches": fetch.get("batches"), "batches_failed": fetch.get("batches_failed"), "partial": bool(why), "reason": "; ".join(why) or None}




def coverage_history(today: dt.date, folder=None, n: int | None = None) -> list[float]:
    """10.12.2026 (А7): делът с премаркет (%) в последните n карета преди днес (data/preopen/<дата>.json); 0 от N (27.11 — без бари) — извън. Нечетимо → пропуска се."""
    n = config.COVERAGE_HISTORY_BOXES if n is None else n
    d = pathlib.Path(folder or config.DATA_DIR / "preopen")
    out = []
    try:
        files = sorted(f for f in d.glob("*.json") if re.fullmatch(r"\d{4}-\d\d-\d\d", f.stem) and f.stem < today.isoformat())
    except Exception:
        return out
    for f in reversed(files):                                                       # от най-новото назад, докато станат n
        if len(out) >= n:
            break
        try:
            c = json.loads(f.read_text(encoding="utf-8")).get("coverage") or {}
            if c.get("requested") and c.get("with_pm"):
                out.append(100.0 * c["with_pm"] / c["requested"])
        except Exception:
            continue
    return out[::-1]


def coverage_note(cov: dict | None, missing: dict | None, history: list[float] | None) -> str | None:
    """
    10.12.2026 (пакет 10.12, А7): причината до „Премаркет за N от M“. 08.12 — 501 от 918 (55%) при 64% предишния ден: всички 10 партиди изтеглени, 398 от 417-те без цена — без нито една
    сделка в премаркета до 09:05 Ню Йорк (Yahoo дава 5-мин. бар само при сделка; и големи имена — ADP, AIG, COF), т.е. по-тих премаркет, не провал на тегленето.
    → „55% — под обичайното (последните 20 карета: 55–80%, медиана 64%); всички 10 партиди изтеглени — 398 от 417 без нито една сделка в премаркета до 09:05 Ню Йорк“. Чиста функция.
    """
    cov = cov or {}
    n, k = cov.get("requested") or 0, cov.get("with_pm") or 0
    if not n:
        return None
    pct = 100.0 * k / n
    parts = [f"{pct:.0f}%"]
    h = [x for x in history or [] if x is not None]
    if len(h) >= 5:
        med = statistics.median(h)
        lo, hi = min(h), max(h)
        where = "под обичайното" if pct < lo + 0.5 else ("над обичайното" if pct > hi - 0.5 else ("под медианата" if pct < med - 2 else ("над медианата" if pct > med + 2 else "колкото обикновено")))
        parts.append(f"{where} (последните {len(h)} карета: {lo:.0f}–{hi:.0f}%, медиана {med:.0f}%)")
    miss = missing or {}
    # 19.12.2026 (пакет 19.12, Г2): „не се знае дали има сделки“ не е „без нито една сделка“ — 18.12: „423 от 423“ при 6 неизвестни
    unk = sum(x["n"] for x in miss.get("by_reason") or [] if "не се знае" in str(x.get("reason") or ""))
    nob = sum(x["n"] for x in miss.get("by_reason") or [] if "не се знае" not in str(x.get("reason") or "") and str(x.get("reason") or "").startswith(("няма премаркет бари", "няма сделки в премаркета")))
    tail = []
    if cov.get("batches") and not cov.get("batches_failed"):
        tail.append(f"всички {cov['batches']} партиди изтеглени")
    elif cov.get("batches_failed"):
        tail.append(f"{cov['batches_failed']} от {cov.get('batches')} партиди не се изтеглиха")
    if miss.get("n") and nob:
        tail.append(f"{nob} от {miss['n']} без нито една сделка в премаркета (Yahoo дава бар само при сделка)" + (f", за {unk} не се знае" if unk else ""))
    return "; ".join([" — ".join(parts[:1] + parts[1:2])] + ([" — ".join(tail)] if tail else []))


def morning_pool(brief: dict | None) -> list:
    """04.12.2026 (А1а): заглавията от сутрешния бриф — всички в прозореца (news_diag["raw"], от 04.12), иначе пулът към модела (news_diag["pool"]). Чиста функция."""
    nd = (brief or {}).get("news_diag") or {}
    return list(nd.get("raw") or nd.get("pool") or [])


def morning_end(brief: dict | None):
    """04.12.2026 (А1в): краят на прозореца на сутрешния бриф (news_window: since + hours), UTC; няма → None. Чиста функция."""
    w = (brief or {}).get("news_window") or {}
    try:
        return pd.Timestamp(w["since"]).tz_convert("UTC") + pd.Timedelta(hours=float(w["hours"]))
    except Exception:
        return None


def _gather_news(since) -> dict:
    """Заглавията от главните фийдове и първата страница след since (мрежа; news_aggregator — всеки фийд в try/except). → {"items", "window"}."""
    from src import news_aggregator as na
    raw = na.gather_raw(since=since.to_pydatetime())
    return {"items": list(raw) + list(na.LAST_FRONT), "window": dict(na.LAST_WINDOW)}


def news_refresh(brief: dict | None, now_utc, *, records: list | None = None, watched: list | None = None, gather=None) -> dict:
    """
    04.12.2026 (пакет 30.11–04.12, А1в): новините в 15:05 — БЕЗ AI (в options_record.yml няма ключ за модела; заглавията са дословни, без превод). Заглавията от края на
    сутрешния прозорец до сега (главните фийдове + първата страница) → (1) Топ темите наново върху сутрешния пул + новите (top_themes.themes; „нова от сутринта“ / „+N заглавия“);
    (2) новите заглавия за нашите тикъри (книгите, наблюдаваните, картите, отчетите днес — news_aggregator.priority_entries). На 03.12 сутрешният бриф нямаше нито дума за
    изявлението за post-quantum криптиране, а в 15:05 карето не теглеше новини. gather(since) → {"items", "window"} (тестовете — готови). Не вдига: провал → {"error"}.
    """
    from src import news_aggregator as na, top_themes
    now = pd.Timestamp(now_utc).tz_convert("UTC") if pd.Timestamp(now_utc).tzinfo else pd.Timestamp(now_utc).tz_localize("UTC")
    since = morning_end(brief) or (now - pd.Timedelta(hours=config.PREOPEN_NEWS_FALLBACK_HOURS))
    out = {"since": since.strftime("%Y-%m-%dT%H:%MZ"), "themes": [], "ours": [], "n_new": 0, "by_source": {}}
    try:
        got = (gather or _gather_news)(since)
        rows = []
        for it in got.get("items") or []:
            r = it if isinstance(it, dict) else {"source": it[0], "published": it[1], "title": it[2]}
            try:
                ts = pd.Timestamp(r.get("published")).tz_convert("UTC")
            except Exception:
                continue
            if r.get("title") and since < ts <= now:
                rows.append({"title": r["title"], "source": r.get("source"), "published": ts.strftime("%Y-%m-%dT%H:%MZ")})
        seen, new = set(), []
        for r in sorted(rows, key=lambda r: r["published"], reverse=True):
            k = r["title"].lower()[:90]
            if k not in seen:
                seen.add(k); new.append(r)
        out["n_new"], out["items"] = len(new), [[r["source"], r["published"], r["title"]] for r in new]      # всички нови — за груповото движение и диагнозата
        for r in new:
            out["by_source"][r["source"]] = out["by_source"].get(r["source"], 0) + 1
        w = got.get("window") or {}
        dd = [d for d in (w.get("dead") or []) + (w.get("front_dead") or []) if d.get("source")]
        # 17.12.2026 (пакет 17.12, Г6): празен фийд (0 нови заглавия, без грешка) ≠ фийд, който не се изтегли (грешка / HTTP) — както сутринта
        out["dead"] = [d["source"] for d in dd if not d.get("error")]
        out["failed"] = [{"source": d["source"], "error": d["error"]} for d in dd if d.get("error")]
        # (1) темите: сутрешният пул (news_diag["raw"], иначе пулът към модела) + новите
        # „нова“ — без общо име със сутрешна тема (ключът се мени при сливане). 22.12.2026 (пакет 22.12, Г3): и с „Още теми“ от сутринта (OpenAI на 21.12 — там
        # беше, а в 15:05 излезе „ново“), имената — нормализирани (top_themes.names_of; стар запис без names — от ключа: „Senate–Trump“ = „Trump–Senate“)
        before = [top_themes.names_of(t) for t in ((brief or {}).get("top_themes") or []) + ((brief or {}).get("top_themes_more") or [])]
        all_th = top_themes.themes(morning_pool(brief) + new, max_n=top_themes.ALL_THEMES)     # 17.12.2026 (пакет 17.12, Б1): и „Още теми“
        top_th, more_th = all_th[:config.THEME_MAX], all_th[config.THEME_MAX:]
        try:                                                                     # 02.01.2027 (news-0201 д): топ 3 — „над обичайното“ (15:05 с 15:05), темите само по име на човек
            top_th, more_th, out["themes_notes"] = top_themes.top_order(all_th, morning_pool(brief) + new,
                                                                        top_themes.usual_history("preopen", now.tz_convert(NY).date().isoformat()), kind="preopen")
        except Exception as e:
            print(f"[preopen] топ 3 — „над обичайното“: {type(e).__name__}: {e} — подредбата както в д)")
        out["themes_more"] = top_themes.more_summary(more_th[:config.THEME_MORE_MAX])
        for t in top_th:
            n_after = sum(1 for x in t.get("items") or [] if (x.get("published") or "") > out["since"])
            out["themes"].append({**{k: v for k, v in t.items() if k != "items"}, "n_new": n_after, "new_theme": not any(top_themes.names_of(t) & b for b in before),
                                  "newest": max((x for x in t.get("items") or [] if (x.get("published") or "") > out["since"]), key=lambda x: x["published"], default=None)})
        # (2) нашите тикъри: новите заглавия, които ги назовават
        entries = na.priority_entries(brief, now.tz_convert(NY).date().isoformat(), None, watched, [r.get("ticker") for r in records or []])
        m = na.priority_matchers(entries)
        for r in new:
            hit = na.priority_hits(r["title"], m)
            if hit:
                out["ours"].append({**r, "tickers": hit})
        out["ours"] = out["ours"][:config.PREOPEN_NEWS_OURS_MAX]
    except Exception as e:
        out["error"] = f"{type(e).__name__}"
        print(f"[preopen] новините след сутрешния бриф: {type(e).__name__}: {e}")
    if config.ENABLE_COMPANY_TICKERS and not out.get("error"):
        try:                                                                        # 02.01.2027 (news-0201, т. 35): тикърите и в карето — по-малък таван, кешът от утрото
            from src import company_tickers as ct
            out["company_tickers"] = ct.annotate_brief(now.tz_convert(NY).date().isoformat(), themes=list(out.get("themes") or []) + list(out.get("themes_more") or []),
                                                       news=out.get("ours") or [], names=(brief or {}).get("names") or {}, pool=new,
                                                       budget_sec=config.COMPANY_TICKERS_BUDGET_PREOPEN_SEC, field_news="title",
                                                       ours_extra={t for r in (brief or {}).get("news") or [] if isinstance(r, dict) for t in r.get("ours") or []}
                                                       | {w.get("ticker") for w in (brief or {}).get("watch") or [] if isinstance(w, dict) and w.get("ticker")})
        except Exception as e:
            out["company_tickers"] = {"error": f"{type(e).__name__}"}
            print(f"[preopen] тикърите до имената: {type(e).__name__}: {e}")
    return out


def utc_hm(p: str | None) -> str:
    """„2026-12-03T20:31Z“ → „03.12 20:31 UTC“. Чиста функция."""
    p = p or ""
    return f"{p[8:10]}.{p[5:7]} {p[11:16]} UTC" if len(p) >= 16 else ""


def news_refresh_lines(nr: dict | None) -> list[str]:
    """Редовете за карето и имейла (без AI): колко нови заглавия и откъде, новите / нараснали теми, заглавията за нашите тикъри. Чиста функция."""
    if not isinstance(nr, dict):
        return []
    s = nr.get("since") or ""
    when = f"{s[8:10]}.{s[5:7]} {s[11:16]} UTC" if len(s) >= 16 else "сутрешния бриф"
    if nr.get("error"):
        return [f"Новините след сутрешния бриф не се провериха ({nr['error']}) — празното НЕ значи, че няма."]
    src = ", ".join(f"{k} {v}" for k, v in sorted((nr.get("by_source") or {}).items(), key=lambda x: -x[1]))
    failed = ", ".join("{} ({})".format(x.get("source"), x.get("error")) for x in nr.get("failed") or [])      # 17.12.2026 (Г6)
    lines = [f"Новините след сутрешния бриф (от {when}): {nr.get('n_new', 0)} нови заглавия" + (f" ({src})" if src else "")
             + (f"; без нови заглавия (фийдът отговори): {', '.join(nr['dead'])}" if nr.get("dead") else "")
             + (f"; не се изтеглиха: {failed} — празното при тях НЕ значи, че няма новини" if failed else "") + ". Дословно, без превод — обновяването в 15:05 е без AI."]
    return lines


def run(now_utc=None, *, frames5: dict | None = None, fetch5=None, brief: dict | None = None, records: list[dict] | None = None, watched: list[str] | None = None,
        universe: list[str] | None = None, daily_fn=None, filings_fn=None, headlines_fn=None, name_lookup=None, universe_note: str | None = None,
        econ_fn=None, exclude: set | None = None, market_fn=None, weights_fn=None, calendar_fn=None, eps_fn=None, quote_fn=None, industry: dict | None = None, fetch_add=None,
        news_fn=None, refetch_fn=None, pm_quote_fn=None, bls_fn=None, coverage_dir=None) -> dict:
    """
    Целият резултат (без запис и без имейл): {date, time_ny, time_berlin, session, ok, diag, gaps, levels, watch, seconds}. frames5 — готовите 5-минутни бари (тестове, реплей);
    иначе fetch5(тикъри) / fetch_5m. brief — сутрешният бриф (за „Чака пробив“ и картите по Kullamägi); records — живите записи в книгите; watched — наблюдаваните. Не вдига.
    """
    from src import setup_rules
    t0 = time.monotonic()
    now = _ny(now_utc or dt.datetime.now(dt.timezone.utc))
    res = {"date": now.date().isoformat(), "time_ny": now.strftime("%H:%M"), "time_berlin": now.tz_convert("Europe/Berlin").strftime("%H:%M"),
           "ok": False, "diag": {}, "gaps": [], "levels": [], "watch": [], "notes": []}
    _pts_all = _important = _ex = None                                             # 11.12.2026 (А4): за quiet_block
    try:
        brief = brief or {}
        try:
            from src import render
            waiting, _ = render.split_canslim(brief.get("watchlist") or [])
        except Exception as e:
            waiting = []
            res["notes"].append(f"„Чака пробив“ не се прочете ({type(e).__name__})")
        qm_cards = brief.get("qm_breakout") or []
        ex = set(exclude or ())                                                        # 11.11.2026 (т. 1): висящите сделки — вън от гаповете, нивата и сутрешните EP редове
        if ex:
            waiting = [c for c in waiting if c.get("ticker") not in ex]
            qm_cards = [c for c in qm_cards if c.get("ticker") not in ex]
            records = [r for r in records or [] if r.get("ticker") not in ex]
            res["excluded_deals"] = sorted(ex)
        extra = [c.get("ticker") for c in waiting + qm_cards] + [r.get("ticker") for r in records or []] + list(watched or [])
        extra += [r.get("ticker") for r in (brief.get("qm_ep") or {}).get("rows") or []]      # 10.11.2026 (т. 2): сутрешните EP кандидати — винаги в заявката
        # 27.11.2026 (уикенд пакет, т. 13): ПЪРВО позициите, книгите, картите, наблюдаваните и сутрешните EP — на 27.11 преди срива липсваха WST, RGA, GHC, AHR, TNL, LIVN, ALLE
        # (бяха в последните партиди след универса); после универсът
        tickers = list(dict.fromkeys([t for t in extra + list(universe or []) if t and (t not in ex or t in (watched or []))]))
        # 04.12.2026 (пакет 30.11–04.12, А1а): груповото движение — и нашата карта извън универса (NET, ZS, …) и SPY (сравнението); след универса, за да не изместват позициите
        from src import group_moves as _gm
        from src import robotics as _rb
        rob = _rb.us_tickers() if config.ENABLE_ROBOTICS else []                      # 19.12.2026 (пакет 19.12, Д3): кошницата „Роботика“ — груповото ѝ движение в премаркета
        bio = [e.get("ticker") for e in ((brief.get("biotech") or {}).get("events") or []) if e.get("ticker")]   # 23.12.2026 (пакет 28.12, В2): премаркетът до името
        added = [t for t in dict.fromkeys(_gm.theme_tickers() + rob + bio + ["SPY"]) if t not in tickers]       # теглят се ОТДЕЛНО — извън покритието, списъка без премаркет и EP
        if fetch_add is None and fetch5 is None and frames5 is None:                 # живото пускане; тест с готов fetch5 — без второ теглене (освен ако подаде fetch_add)
            fetch_add = fetch_5m
        res["universe_n"] = len([t for t in dict.fromkeys(universe or []) if t not in ex])          # 11.11.2026 (т. 2): универсът отделно от добавените (наблюдаваните и др.)
        LAST_FETCH.clear()
        if frames5 is None and fetch5 is None and config.PREOPEN_RECHECK:             # 04.12.2026 (А6): живото пускане — второ теглене и котировката за ключовите
            refetch_fn = refetch_fn or (lambda ts: (time.sleep(config.PREOPEN_RECHECK_WAIT_SEC), fetch_5m(ts, batch_size=len(ts)))[1])
            pm_quote_fn = pm_quote_fn or pm_quote
        if frames5 is None:
            frames5 = (fetch5 or fetch_5m)(tickers)
        pts, gaps, diag = scan(frames5, now)
        _pts_all, _important, _ex = pts, [t for t in extra if t], ex                  # 11.12.2026 (А4): за quiet_block (pts се допълва и от второто теглене)
        gaps = [g for g in gaps if g["ticker"] not in ex and g["ticker"] not in added]      # 04.12.2026 (А1а): добавените само за груповото движение — не са EP (универсът не се разширява)
        res["diag"] = {**diag, "requested": len(tickers)}
        res["coverage"] = coverage(res["diag"], dict(LAST_FETCH), universe_note)          # 04.11.2026 (С3): „премаркет за N от M“ и „частично“
        res["coverage"].update(universe=res["universe_n"], extra=len(tickers) - res["universe_n"])      # 11.11.2026 (т. 2)
        rc_why = {}
        if config.PREOPEN_RECHECK and (refetch_fn is not None or pm_quote_fn is not None):      # 04.12.2026 (А6): ключовите без премаркет — второ теглене и котировката
            try:
                frames5 = dict(frames5 or {})
                snap = dict(LAST_FETCH)
                names = [t for t in dict.fromkeys(t for t in extra if t) if t not in pts and t not in ex][:config.PREOPEN_RECHECK_MAX]
                res["recheck"] = recheck_important(names, frames5, pts, now, refetch=refetch_fn, quote_fn=pm_quote_fn)
                LAST_FETCH.clear(); LAST_FETCH.update(snap)
                rc_why = res["recheck"].get("why") or {}
                res["recheck"]["text"] = recheck_text(res["recheck"])
                res["ok"] = bool(pts)
            except Exception as e:
                res["recheck"] = {"error": type(e).__name__}
                print(f"[preopen] второто теглене за ключовите: {type(e).__name__}: {e}")
        try:                                                                           # 16.11.2026 (т. 5): кои липсват и защо — никога тихо
            res["missing"] = missing_block(tickers, frames5, pts, now, important=[t for t in extra if t], why_override=rc_why)
            res["missing"]["text"] = missing_text(res["missing"])
        except Exception as e:
            print(f"[preopen] списъкът без премаркет: {type(e).__name__}: {e}")
        try:                                                                           # 10.12.2026 (пакет 10.12, А7): причината до „Премаркет за N от M“
            if res.get("coverage") is not None:
                res["coverage"]["note"] = coverage_note(res["coverage"], res.get("missing"), coverage_history(now.date(), coverage_dir))
        except Exception as e:
            print(f"[preopen] причината за покритието: {type(e).__name__}: {e}")
        from src import sessions as _ss
        res["session"] = next(iter(pts.values()))["session"] if pts else _ss.prev_session(now.date()).isoformat()     # 27.11.2026 (т. 3): и без премаркет — датата за сравнението
        res["ok"] = bool(pts)
        if news_fn is not None:                                                        # 04.12.2026 (А1в): новините след сутрешния бриф (main подава news_refresh, тестовете — готови)
            try:                                                                       # 02.01.2027 (т. 43): преди гаповете — причината на гапа е и в тях
                res["news"] = news_fn(brief, now.tz_convert("UTC"))
            except Exception as e:
                res["news"] = {"error": type(e).__name__}
                print(f"[preopen] новините след сутрешния бриф: {type(e).__name__}: {e}")
        if industry is None:
            try:
                from src import screener as _sc
                industry = dict(_sc.LAST_UNIVERSE_INDUSTRY)
            except Exception:
                industry = {}
        res["gaps"] = ep_rows(gaps, daily_fn=daily_fn, filings_fn=filings_fn, headlines_fn=headlines_fn, name_lookup=name_lookup, now_utc=now.tz_convert("UTC").to_pydatetime(), eps_fn=eps_fn,
                              pool=morning_pool(brief) + list((res.get("news") or {}).get("items") or []), industry=industry)
        res["sector_bounce"] = qm_ep_sector_bounce(gaps)                               # 06.11.2026 (т. 10)
        res["gaps_all"] = gaps_all(gaps, res["gaps"])                                 # 12.11.2026 (т. 2): всички гапове ≥ прага — за дневника на EP (qm_ep.preopen_gaps)
        try:                                                                           # 10.11.2026 (т. 2, SANM): сутрешните EP кандидати извън гаповете — с ред, не изпадат тихо
            res["ep_morning"] = [x for x in ep_morning(brief, pts, frames5, res["gaps"], now) if x["ticker"] not in ex]
        except Exception as e:
            res["ep_morning"], res["ep_morning_error"] = [], f"{type(e).__name__}"
            print(f"[preopen] сутрешните EP кандидати: {type(e).__name__}: {e}")
        try:                                                                           # 04.12.2026 (пакет 30.11–04.12, А1а): груповото движение в премаркета — от цените, без AI
            snap = dict(LAST_FETCH)
            frames_add = (fetch_add(added) if fetch_add else {t: frames5[t] for t in added if t in (frames5 or {})}) if added else {}
            LAST_FETCH.clear(); LAST_FETCH.update(snap)                               # покритието е на главното теглене
            pts_all = {**{t: p for t, df in (frames_add or {}).items() if (p := premarket_point(df, now))}, **pts}
            mv = {t: (p["pm_price"] / p["prev_close"] - 1) * 100 for t, p in pts_all.items() if p.get("prev_close") and p.get("pm_bars", 0) >= config.PREOPEN_MIN_PM_BARS}
            if bio:
                res["biotech_pm"] = {t: {"pct": round(mv[t], 2), "date": res["date"]} for t in bio if t in mv}
            if rob:
                res["robotics_move"] = _rb.move(mv, rob, mv.get("SPY"), "pm", res["date"], caps=_rb.caps(),               # 22.12.2026 (В4): праговете за размер
                                                prices={t: p["pm_price"] for t, p in pts_all.items() if p.get("pm_price")})
            if industry is None:
                from src import screener as _sc
                industry = dict(_sc.LAST_UNIVERSE_INDUSTRY)
            res["group_moves"] = _gm.build({t: v for t, v in mv.items() if t != "SPY"}, "pm", spy=mv.get("SPY"), industry=industry, universe=universe,
                                           pool=morning_pool(brief) + list((res.get("news") or {}).get("items") or []), names=brief.get("names"), day=res["date"],
                                           basis=(f"с ≥ {config.PREOPEN_MIN_PM_BARS} премаркет бара; цена имат {len(pts_all)}"       # 17.12.2026 (Д8): 395 от 541
                                                  if len(pts_all) != len(mv) else None))
        except Exception as e:
            print(f"[preopen] груповото движение: {type(e).__name__}: {e}")
        res["levels"] = level_checks(pts, waiting, qm_cards, records or [], res["date"])
        res["watch"] = watch_gaps(pts, watched or [], watch_closes(brief))
        # 20.12.2026 (пакет 20.12, т. 5): гап ≥ ±3% и при картите и книгите — когато не са пресекли ниво (тогава са в levels) и не са в наблюдаваните
        skip = {x["ticker"] for x in res["levels"]} | set(watched or []) | set(ex or ())
        res["held"] = watch_gaps(pts, [t for t in dict.fromkeys(extra) if t and t not in skip])
        # 20.12.2026 (решение на Венци): главната и имейлът — само днешните карти, наблюдаваните и големите имена; книгите (levels „книга …“, held) — само в одита
        res["cards"] = card_gaps(pts, today_cards(brief, waiting, qm_cards), skip=set(watched or []) | ex)
        res["volume_note"] = volume_note(res)
        # 27.11.2026 (уикенд пакет, т. 7): какво очаква календарът днес (сутрешният бриф, вкл. последните известни) — при празни заглавия редът казва какво липсва
        try:
            today_day = next((d for d in ((brief.get("week_calendar") or {}).get("days") or []) if d.get("date") == now.date().isoformat()), None) or {}
            res["econ_expected"] = list(dict.fromkeys(f"{e.get('event')} ({e.get('time_ny')})" for e in today_day.get("econ") or [] if e.get("event")))
        except Exception:
            res["econ_expected"] = []
            today_day = {}
        # 04.12.2026 (пакет 30.11–04.12, Б8): числата (BLS; молбите — фактът от Nasdaq) и кои предстоят — не само заглавия (04.12: NFP −6K при консенсус 92K, а карето — „заглавия няма“)
        if bls_fn is not None or calendar_fn is not None:
            try:
                from src import econ_actuals
                res["econ_today"] = econ_actuals.collect(now.date(), now.strftime("%H:%M"), today_day.get("econ"), calendar_fn, bls_fn,
                                                         morning_fed=today_day.get("fed"),           # 10.12.2026 (пакет 10.12, А4): и събитията на Fed
                                                         fred_fn=(econ_actuals.fetch_fred if (bls_fn is not None and config.ENABLE_ECON_FRED) else None),   # 17.12.2026 (Б8)
                                                         official=(brief.get("week_calendar") or {}).get("official"),        # 24.12.2026 (dates-2912, т. 3): излязлото
                                                         early_rows=(brief.get("week_calendar") or {}).get("released_early"))   # преди днес — „излезе на ДД.ММ“, без имейл
            except Exception as e:
                res["econ_today"] = {"released": [], "upcoming": [], "bls_error": f"{type(e).__name__}"}
                print(f"[preopen] числата на данните: {type(e).__name__}: {e}")
            try:                                                                       # 22.12.2026 (пакет 22.12, Е3): и сутрешният календар без днешните данни?
                from src import main_page as _mp
                mm = _mp.morning_econ_error(brief.get("week_calendar"), now.date())
                if mm and isinstance(res.get("econ_today"), dict):
                    res["econ_today"]["morning_missing"] = mm
            except Exception:
                pass
        if econ_fn is not None:                                                        # 10.11.2026 (т. 3): заглавията за данните; main подава fetch_econ, тестовете — готови
            try:
                res["econ"], err = econ_block(econ_fn(now.tz_convert("UTC").to_pydatetime()), now)
                if err:
                    res["econ_error"] = err
                if res["econ"]:                                                        # 16.11.2026 (т. 9): очакванията (консенсус) от календара на Nasdaq, иначе „няма данни“
                    attach_expectations(res["econ"], calendar_fn, now.date(), fallback=today_day.get("econ"))      # 23.12.2026 (т. 2): и сутрешният (ForexFactory)
            except Exception as e:
                res["econ"], res["econ_error"] = [], f"{type(e).__name__}"
                print(f"[preopen] заглавията за данните: {type(e).__name__}: {e}")
    except Exception as e:
        res["notes"].append(f"{type(e).__name__}: {e}")
        print(f"[preopen] пропадна: {type(e).__name__}: {e}")
    if market_fn is not None or weights_fn is not None:                                # 12.11.2026 (т. 1): main подава fetch_market / fetch_weights, тестовете — готови
        try:
            res["market"] = market_section(market_fn, weights_fn, now, res["date"], quote_fn)
        except Exception as e:
            res["market"] = {"error": type(e).__name__, "text": [f"Фючърсите и големите компании не се провериха ({type(e).__name__})."]}
            print(f"[preopen] пазарът преди отварянето: {type(e).__name__}: {e}")
    try:                                                                               # 23.11.2026 (пакет 23.11, т. 4): ден на пазарен гап — гаповете без собствена новина
        from src import market_gap
        res["market_gap"] = market_gap.classify((res.get("market") or {}).get("futures"))
        res["market_moves"] = market_gap.mark_rows(res.get("gaps"), res["market_gap"]) + market_gap.mark_rows(res.get("ep_morning"), res["market_gap"])
        if (res["market_gap"] or {}).get("gap"):
            print(f"[preopen] {res['market_gap']['text']} — пазарен ход: {res['market_moves']} гапа без собствена новина")
    except Exception as e:
        print(f"[preopen] денят на пазарен гап: {type(e).__name__}: {e}")
    try:                                                                               # 11.12.2026 (пакет 11.12, А4): ключовите с цена, които карето иначе не показва (KLAR)
        if res.get("ok") and _pts_all is not None:
            shown = {x.get("ticker") for k in ("gaps", "levels", "watch", "held", "ep_morning") for x in res.get(k) or []}
            res["quiet"] = quiet_block(_pts_all, watched or [], _important, shown, watch_closes(brief), ex=_ex)
            res["quiet"]["text"] = quiet_text(res["quiet"])
    except Exception as e:
        print(f"[preopen] ключовите без събитие: {type(e).__name__}: {e}")
    try:                                                                               # 17.12.2026 (пакет 17.12, Б6): отчет днес на наблюдаван — отделен ред, не „без събитие“
        from src import watch_earnings
        reps = watch_earnings.today_reports((brief or {}).get("week_calendar"), watched or [], res["date"])
        if reps:
            nw = res.get("news") or {}
            items = list(nw.get("items") or []) + list(((brief or {}).get("news_diag") or {}).get("raw") or [])
            res["watch_earnings"] = watch_earnings.preopen_rows(reps, res["date"], eps_fn=eps_fn, items=items, names=(brief or {}).get("names"),
                                                                items_checked=bool(nw) and not nw.get("error"))
            q = res.get("quiet") or {}
            if q.get("watch"):
                tk = {r["ticker"] for r in reps}
                q["watch"] = [x for x in q["watch"] if x["ticker"] not in tk]
                q["n"] = len(q["watch"]) + len(q.get("others") or [])
                q["text"] = quiet_text(q)
    except Exception as e:
        print(f"[preopen] отчетите на наблюдаваните: {type(e).__name__}: {e}")
    res["seconds"] = round(time.monotonic() - t0, 1)
    if (res.get("coverage") or {}).get("partial"):
        print(f"::warning::[preopen] частично: {res['coverage']['reason']}")
    print(f"[preopen] {res['date']} {res['time_ny']} Ню Йорк: тикъри с премаркет {res['diag'].get('with_pm')} от {res['diag'].get('requested')}, гапове ≥ "
          f"{config.PREOPEN_GAP_PCT:g}% {len(res['gaps'])}, нива {len(res['levels'])}, наблюдавани {len(res['watch'])} ({res['seconds']} s)")
    return res


def skip_reason(now_utc) -> str | None:
    """
    03.11.2026 (прегледа на т. 10, 4): прозорецът е СЪЩИЯТ като на записа на опциите — options_record.skip_reason (ден със сесия, 09:00–09:30 Ню Йорк), без проверката „сесията
    вече е записана“ (тя е за историята на опциите). Графикът в cron-job.org е по Берлин („5 14,15 * * 1-5“) — от двете пускания на ден точно едното е в 09:05 Ню Йорк, и в
    седмиците с разминаване на смяната на часа (САЩ / Европа); другото (08:05 или 10:05 Ню Йорк) прескача — второ обновяване няма. Чиста функция.
    """
    import pandas as pd
    from src import sessions
    t = pd.Timestamp(now_utc)
    ny = (t.tz_localize("UTC") if t.tzinfo is None else t).tz_convert("America/New_York")
    day = ny.date()
    if not sessions.is_session(day):
        return f"{day.strftime('%d.%m')} не е сесия на NYSE — няма обновяване"
    oh, om = map(int, config.PREOPEN_OPEN_NY.split(":"))
    if (ny.hour, ny.minute) >= (oh, om):
        return f"{ny.strftime('%H:%M %Z')} — след отварянето ({config.PREOPEN_OPEN_NY} Ню Йорк) — пропускам"
    sh, sm = map(int, config.PREOPEN_START_NY.split(":"))
    if (ny.hour, ny.minute) < (sh, sm):
        return (f"{ny.strftime('%H:%M %Z')} — преди прозореца ({config.PREOPEN_START_NY}–{config.PREOPEN_OPEN_NY} Ню Йорк); правилното е другото пускане "
                f"от графика по Берлин — пропускам")
    return None


def late_reason(now_utc) -> str | None:
    """
    04.11.2026 (четвърти преглед, Н6): закъсняло пускане — ден със сесия и час в Ню Йорк от отварянето (09:30) до config.PREOPEN_LATE_UNTIL_NY → причината; иначе None. Чиста функция.
    """
    from src import sessions
    ny = _ny(now_utc)
    lh, lm = map(int, config.PREOPEN_LATE_UNTIL_NY.split(":"))
    if sessions.is_session(ny.date()) and (9, 30) <= (ny.hour, ny.minute) < (lh, lm):
        return f"пускането стартира в {ny.strftime('%H:%M')} Ню Йорк — след отварянето; премаркетът не е проверен днес"
    return None


def _late_box(now, day: str, why: str) -> None:
    """04.11.2026 (Н6): закъсняло пускане → data/preopen/<дата>.json с ok False / late True и карето на страницата (без имейл), ако днес още няма успешно обновяване."""
    from src import render
    path = config.DATA_DIR / "preopen" / f"{day}.json"
    try:
        prev = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    except Exception:
        prev = {}
    if prev.get("ok"):
        return
    n = _ny(now)
    res = {"date": day, "time_ny": n.strftime("%H:%M"), "time_berlin": n.tz_convert("Europe/Berlin").strftime("%H:%M"), "ok": False, "late": True, "diag": {},
           "gaps": [], "levels": [], "watch": [], "notes": [why], "email": prev.get("email") or {"sent": False}}
    path.parent.mkdir(parents=True, exist_ok=True)
    bp = config.DATA_DIR / f"{day}.json"
    try:                                                                            # 20.12.2026: преизчисляването е свършило след отварянето → смяната на режима пак се праща
        rb = (json.loads(bp.read_text(encoding="utf-8")) if bp.exists() else {})
        if (rb.get("recomputed") or {}).get("text"):
            res.update(recomputed=rb["recomputed"]["text"], regime_change=regime_change(rb, day), recomputed_line=main_page_line(rb))   # 23.12.2026 (т. 4)
            res["email"] = send_email(res, prev, now)
    except Exception as e:
        print(f"::warning::[preopen] имейлът за режима: {type(e).__name__}: {e}")
    path.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    try:
        brief = json.loads(bp.read_text(encoding="utf-8")) if bp.exists() else {}
        if brief:
            brief["preopen"] = res
            page = config.DOCS_DIR / "index.html"
            render.render_dashboard(brief, publish=False, as_of=dt.date.fromisoformat(day), generated=morning_generated(page.read_text(encoding="utf-8") if page.exists() else None))
    except Exception as e:
        print(f"::warning::[preopen] страницата не се рендерира: {type(e).__name__}: {e}")


def main(now_utc=None) -> int:
    """
    Входната точка (options_record.yml): прозорецът (09:00–09:30 Ню Йорк, ден със сесия — PREOPEN_START_NY / PREOPEN_OPEN_NY) → run → data/preopen/<дата>.json →
    docs/index.html и docs/audit.html наново (сутрешният бриф + карето) → имейл, ако има нещо и още не е пратен днес. Изход 1 само при провал на тегленето.
    """
    now = now_utc or dt.datetime.now(dt.timezone.utc)
    why = skip_reason(now)
    if why:
        late = late_reason(now)                                                    # 04.11.2026 (Н6): закъсняло пускане — каре, не само ред в лога
        if late:
            print(f"::warning::[preopen] {late}")
            try:
                _late_box(now, _ny(now).date().isoformat(), late)
            except Exception as e:
                print(f"::warning::[preopen] карето за закъснялото пускане не се записа: {type(e).__name__}: {e}")
            return 0
        print(f"::notice::[preopen] {why}")
        return 0
    from src import screener, backtest, watch_monitor, render
    day = _ny(now).date().isoformat()
    path = config.DATA_DIR / "preopen" / f"{day}.json"
    prev = {}
    try:
        prev = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    except Exception:
        prev = {}
    bp = config.DATA_DIR / f"{day}.json"
    brief = {}
    try:                                                                            # 04.11.2026 (четвърти преглед, Н1): повреден JSON не сваля стъпката с traceback
        brief = json.loads(bp.read_text(encoding="utf-8")) if bp.exists() else {}
    except Exception as e:
        print(f"::warning::[preopen] сутрешният бриф за {day} не се прочете ({type(e).__name__}: {e})")
        brief = {}
    if not brief:
        print(f"::warning::[preopen] няма сутрешен бриф за {day} — без „Чака пробив“ и картите по Kullamägi; карето не се рендерира")
    try:
        records = [r for cat in (backtest.CATEGORY_ACTION, backtest.CATEGORY_BUYSTOP, backtest.CATEGORY_QM, backtest.CATEGORY_GLB_WISH_HIGH)
                   for r in backtest.book_records(cat, statuses=("pending", "open", "trailing"))]
    except Exception as e:
        print(f"[preopen] книгите не се прочетоха: {type(e).__name__}: {e}")
        records = []
    universe, universe_note = [], None                                             # 04.11.2026 (С3): банерът за универса (както сутрешният бриф — screener.LAST_UNIVERSE_SOURCES)
    try:
        universe = screener.scan_universe(day)                                     # 11.11.2026 (т. 1–2): сутрешният универс за деня, без висящите сделки
        if screener.LAST_DAY_UNIVERSE.get("source") == "built":
            print(f"::warning::[preopen] записаният универс за {day} липсва — построен наново от Wikipedia (може да се разминава със сутрешния)")
        bad = [v for v in screener.LAST_UNIVERSE_SOURCES.values() if not v.get("ok")]
        if bad:
            universe_note = "универсът е непълен — " + "; ".join(f"{v.get('name')}: {v.get('reason')}" for v in bad)
    except Exception as e:
        universe_note = f"универсът не се зареди ({type(e).__name__}) — проверени са само картите, книгите и наблюдаваните"
        print(f"::warning::[preopen] {universe_note}: {e}")
    res = run(now, brief=brief, records=records, watched=watch_monitor.load_watch_list(), universe=universe,
              # 04.12.2026 (А11): и имената от сутрешния бриф (Wikipedia) — до 04.12 само наблюдаваните: VICR 01.12 „Vicor Announces New VPD License“ не се позна като новина за компанията
              name_lookup=lambda t: watch_monitor.load_watch_names().get(t) or (brief.get("names") or {}).get(t), universe_note=universe_note, econ_fn=fetch_econ, exclude=_pending_deals(),
              market_fn=fetch_market, weights_fn=fetch_weights, calendar_fn=_calendar_fn(), bls_fn=_bls_fn(),
              news_fn=(lambda b, n: news_refresh(b, n, records=records, watched=watch_monitor.load_watch_list())) if config.PREOPEN_NEWS_REFRESH else None)
    if res.get("coverage") is not None:
        res["coverage"]["universe_source"] = screener.LAST_DAY_UNIVERSE.get("source")      # 11.11.2026 (т. 2): "cache" — същият като сутрешния
    if brief and config.ENABLE_SOFR_PREOPEN_REFRESH:                              # 16.11.2026 (т. 10): SOFR излиза в 08:00 Ню Йорк — след сутрешния бриф
        try:
            res["sofr_update"] = refresh_sofr(brief, now)
        except Exception as e:
            res["sofr_update"] = None
            print(f"::warning::[preopen] SOFR не се обнови: {type(e).__name__}: {e}")
    if brief:                                                                      # 23.12.2026 (пакет 23.12-б, т. 6): чии заглавия влизат в имейла
        from src import main_page as _mpg
        res["ours_keep"] = _mpg.ours_keep(brief)
    if brief:                                                                      # 19.12.2026 (пакет 19.12, Б3): по сглобен бар и непреизчислен → защо
        from src import recompute
        res["recompute_note"] = recompute.note(brief)
        if (brief.get("recomputed") or {}).get("text"):
            res["recomputed"] = brief["recomputed"]["text"]
            res["recomputed_line"] = main_page_line(brief)                          # 23.12.2026 (т. 4)
            res["regime_change"] = regime_change(brief, day)
    if brief and config.PREOPEN_FOREIGN_REFRESH:                                   # 19.12.2026 (пакет 19.12, Б4): чуждите редове — с днешното затваряне
        try:
            res["foreign_refresh"] = refresh_foreign(brief, now)
        except Exception as e:
            res["foreign_refresh"] = {"rows": [], "text": f"Чуждите наблюдавани не се обновиха ({type(e).__name__}) — редовете са сутрешните."}
            print(f"::warning::[preopen] чуждите наблюдавани: {type(e).__name__}: {e}")
    res["email"] = send_email(res, prev, now)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    if brief:
        try:
            brief["preopen"] = res
            page = config.DOCS_DIR / "index.html"
            gen = morning_generated(page.read_text(encoding="utf-8") if page.exists() else None)
            render.render_dashboard(brief, publish=False, as_of=dt.date.fromisoformat(day), generated=gen)   # само docs/index.html и docs/audit.html — карето стои до следващия сутрешен бриф
        except Exception as e:
            print(f"::warning::[preopen] страницата не се рендерира: {type(e).__name__}: {e}")
    if not res["ok"]:
        print(f"::error::[preopen] премаркетът не се изтегли ({'; '.join(res['notes']) or 'празно'})")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

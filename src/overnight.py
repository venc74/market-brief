"""
18.11.2026 (спешно, т. 2): блокът „Нощта“ — от кода, без AI, в началото на брифа. На 18.11 брифът в 07:43 не спомена отчета на Nvidia от 17.11 (~22:20 Берлин: EPS $2.68
срещу $2.47 по Nasdaq, приходи $115.84 млрд по Yahoo, акцията +3.9% след затварянето) — новините зависят от подбора; отчетите на големите компании не бива.

  • Компаниите: отчетите СЛЕД ЗАТВАРЯНЕТО (и „неизвестен час“) на предишната сесия от календара на предишния бриф (week_calendar — тегло > 2% в S&P 500, капитализация
    ≥ config.WEEK_CAL_MIN_MARKET_CAP, нашите карти / книги / наблюдавани); без календар — Nasdaq за деня по същия праг. За всяка: EPS факт срещу очаквана (Nasdaq; резерва — Yahoo),
    приходи факт (Yahoo, quoteSummary „earnings“) срещу очакваните, записани СУТРИНТА ПРЕДИ отчета (capture_estimates → week_calendar; след отчета Yahoo вече дава следващото
    тримесечие), прогнозата — само дословно заглавие от източниците на новините (иначе „няма заглавие“), движението след затварянето (5-мин. бари с prepost, qm_ep.extract_ah).
  • Пазарът: ES / NQ и доларът (DX-Y.NYB) спрямо 16:00 Ню Йорк на предишната сесия (preopen.premarket_point); 10Y — затварянето (^TNX няма нощни бари) и фючърсът ZN=F.
Всеки ред — с източника; липсва → „няма данни“ с причината, не тишина. Мрежа само във fetch_*; останалото — чисти функции.
"""
from __future__ import annotations

import datetime as dt
import re

import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
import config

NIGHT_WHEN = ("след затварянето", "неизвестен час")
# прогнозата: „forecast / guidance / outlook“ или „sees / expects … revenue“, „raises / cuts … forecast“; „swing lower“ (AP, 17.11 за Nvidia) не е прогноза
_GUIDE = re.compile(r"\b(?:forecast\w*|guidance|outlook)\b|\b(?:sees|expects?|projects?|predicts?)\s+(?:\S+\s+){0,3}(?:revenue|sales|profit|earnings|growth|demand)"
                    r"|\b(?:raises?|lifts?|cuts?|lowers?|boosts?|trims?)\s+(?:\S+\s+){0,2}(?:forecast|outlook|guidance|target|view)", re.I)
# 19.12.2026 (пакет 19.12, Б8): „Micron's beat-and-raise wasn't enough“ (CNBC) и „Micron flags pressure on chip demand …“ (Reuters) стояха в пула на 18.12, а редът казваше „няма заглавие“
_GUIDE_MORE = re.compile(r"\bbeat[- ]and[- ]rais\w*|\b(?:flags?|warns?)\b\s+(?:\S+\s+){0,4}(?:demand|sales|revenue|profit|margins?|growth|costs?|weakness|slowdown|pressure)", re.I)
# не е прогноза на компанията: прогноза за цената на акцията, сравнение със СТАРАТА прогноза („beating revenue guidance by nearly $1 billion“), преглед преди отчета, записът от разговора
_GUIDE_NOT = re.compile(r"\b(?:stock|share|price)\s+(?:price\s+)?forecast|\b(?:tops|topped|topping|beating|past|surpass\w*|exceed\w*|crush\w*)\s+(?:\S+\s+){0,3}(?:forecasts?|guidance|outlook)\b"
                        r"|\bearnings call\b|\bin focus\b|\bpreview\b|\bahead of (?:earnings|results)\b|\bwhat to expect\b", re.I)
_GENERIC = set("""technology technologies international financial services service systems system american america general national united global energy health healthcare care bank banks bankshares
    bancorp royal canada canadian china japan british european pacific atlantic southern northern western eastern north south west east electric motor motors airlines industries industrial resources
    capital partners first digital data software solutions networks network pharmaceuticals pharmaceutical pharma therapeutics biosciences laboratories medical entertainment communications communication
    insurance foods food brands stores store materials holding holdings trust realty properties property platforms interactive semiconductor semiconductors devices instruments scientific research
    water power natural petroleum steel gold mining group company companies corporation enterprises enterprise products product home house life street state city states new texas california york
    delta toronto best target block square core dollar gap match public progressive news liberty unity summit standard central republic pioneer discovery""".split())
_LEGAL = re.compile(r"\s*\((?:the|The)\)|,?\s+(?:Inc\.?|Incorporated|Corporation|Corp\.?|Company|Co\.?|Ltd\.?|Limited|plc|PLC|Group|Holdings?|N\.V\.|S\.A\.|AG|SE)\b\.?", re.I)


def money(x) -> str | None:
    """$115.84 млрд / $1.20 трлн / $850 млн; не е число → None."""
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return f"${v / 1e12:.2f} трлн" if abs(v) >= 1e12 else f"${v / 1e9:.2f} млрд" if abs(v) >= 1e9 else f"${v / 1e6:.0f} млн"


def _num(s) -> float | None:
    try:
        return float(str(s).replace("$", "").replace(",", "").strip())
    except (TypeError, ValueError):
        return None


def companies(prev_brief: dict | None, session: str) -> list[dict]:
    """Отчетите след затварянето (и с неизвестен час) на сесията от календара на предишния бриф → редовете му (с очакванията, ако са записани). Чиста функция."""
    for d in ((prev_brief or {}).get("week_calendar") or {}).get("days") or []:
        if d.get("date") == session:
            return [dict(e) for e in d.get("earnings") or [] if e.get("when") in NIGHT_WHEN]
    return []


def name_keys(name: str | None, ticker: str) -> list[str]:
    """За търсенето в заглавията: името без правната форма („NVIDIA Corporation“ → „NVIDIA“; „Walt Disney Company (The)“ → „Walt Disney“, „Disney“) и тикърът. Чиста функция."""
    clean = _LEGAL.sub("", (name or "").split(",")[0]).strip()
    keys = [clean] if len(clean) >= 3 else []
    words = [w for w in re.findall(r"[A-Za-z][A-Za-z&'.-]{3,}", clean)]
    # 19.12.2026 (пакет 19.12, Б8): общите думи не са име — „Micron Technology“ даваше ключ „Technology“ (а „Micron“ — не) и шестте заглавия за Micron на 18.12 не се познаха;
    # „Royal Bank Of Canada“ — „Canada“. Сега: първата дума, ако не е обща; от 4 букви („Walt Disney“, „Palo Alto“) — най-дългата собствена
    own = [w for w in words if w.lower().strip(".") not in _GENERIC]
    if len(words) > 1 and own and own[0] == words[0]:
        w = own[0] if len(own[0]) >= 5 else max(own, key=len)
        keys += [w] if w not in keys else []
    return keys + [ticker]


def guidance_headline(name: str | None, ticker: str, pool: list | None) -> dict | None:
    """Първото заглавие в пула (дословно) с името / тикъра И дума за прогноза (forecast, guidance, outlook, sees, expects, raises, cuts …) → {title, source, published}. Чиста функция."""
    keys = name_keys(name, ticker)
    for it in pool or []:
        if isinstance(it, dict):
            t, src, pub = it.get("title") or "", it.get("source"), it.get("published")
        elif isinstance(it, (list, tuple)) and len(it) >= 3:
            src, pub, t = it[0], it[1], it[2] or ""
        else:
            continue
        has_name = any((re.search(r"\b" + re.escape(k) + r"\b", t) if k == ticker else re.search(r"\b" + re.escape(k), t, re.I)) for k in keys)
        if has_name and (_GUIDE.search(t) or _GUIDE_MORE.search(t)) and not _GUIDE_NOT.search(t):
            return {"title": t, "source": src, "published": pub}
    return None


def google_guidance(name: str | None, ticker: str, session: str, now_utc, fetch=None) -> dict | None:
    """
    19.12.2026 (пакет 19.12, Б8): прогнозата — и от Google News, когато в нашия пул няма такова заглавие: „"Micron" (guidance OR forecast OR outlook OR expects)“ за вечерта след отчета
    (от 16:00 Ню Йорк на session до now_utc). Първо издател от config.GUIDANCE_PUBLISHERS, после — най-ранното; дословно, с издателя. Измерено на 10-те отчета 18.11–17.12: 9 с поне едно
    (PANW — 0). Провал → {"error": причината}; няма → None. fetch(url) → bytes (тестовете).
    """
    import calendar, urllib.parse
    from src import watch_monitor as wm
    key = name_keys(name, ticker)[0]
    first = key.split()[0] if key.split() else key
    try:
        import feedparser, requests
        d0 = dt.date.fromisoformat(session)
        q = f'"{first if len(first) >= 5 else key}" (guidance OR forecast OR outlook OR expects) after:{d0.isoformat()} before:{(d0 + dt.timedelta(days=2)).isoformat()}'
        url = config.WATCH_FOREIGN_NEWS_URL.format(q=urllib.parse.quote_plus(q))
        if fetch:
            raw = fetch(url)
        else:
            r = requests.get(url, timeout=15, headers=wm._UA)
            r.raise_for_status()
            raw = r.content
        from zoneinfo import ZoneInfo
        lo = dt.datetime.combine(d0, dt.time(16, 0), ZoneInfo("America/New_York")).timestamp()
        hits = []
        for e in feedparser.parse(raw).entries:
            pt = e.get("published_parsed")
            ts = calendar.timegm(pt) if pt else None
            src = (e.get("source") or {}).get("title", "") if isinstance(e.get("source"), dict) else ""
            t = (e.get("title") or "").strip()
            t = t[: -len(" - " + src)].strip() if src and t.endswith(" - " + src) else t
            if ts is None or not lo <= ts <= now_utc.timestamp() or not guidance_headline(name, ticker, [[src, None, t]]):
                continue
            hits.append((0 if any(p.lower() in src.lower() for p in config.GUIDANCE_PUBLISHERS) else 1, ts, t, src))
        if not hits:
            return None
        _, ts, t, src = min(hits)
        return {"title": t, "source": src, "published": dt.datetime.fromtimestamp(ts, dt.timezone.utc).isoformat(), "gnews": True}
    except Exception as e:
        print(f"[overnight] Google News за прогнозата на {ticker}: {type(e).__name__}: {e}")
        return {"error": type(e).__name__}


def yahoo_earnings(qs: dict | None, session: str) -> dict:
    """quoteSummary („earnings“) → {"eps_actual", "eps_estimate", "revenue", "quarter", "period_end"} за тримесечието, отчетено на `session` (earningsChart.reportedDate); иначе {}. Чиста функция."""
    try:
        e = (qs or {}).get("earnings") or {}
        last = ((e.get("earningsChart") or {}).get("quarterly") or [])[-1]
        if ((last.get("reportedDate") or {}).get("fmt")) != session:
            return {}
        q = last.get("date")
        fin = next((x for x in (e.get("financialsChart") or {}).get("quarterly") or [] if x.get("date") == q), {})
        return {"eps_actual": (last.get("actual") or {}).get("raw"), "eps_estimate": (last.get("estimate") or {}).get("raw"),
                "revenue": (fin.get("revenue") or {}).get("raw"), "quarter": q, "period_end": (last.get("periodEndDate") or {}).get("fmt")}
    except Exception:
        return {}


def yahoo_when(qs: dict | None, session: str) -> str | None:
    """
    Часът на отчета по Yahoo (calendarEvents.earningsDate за `session`): ≥ 20:00 UTC → „след затварянето“, < 16:00 UTC → „преди отварянето“; друга дата / няма → None. Реално, 18.11:
    NVDA 17.11 21:00 UTC, HD 17.11 13:30 UTC, LOW / TJX 18.11 13:30 UTC, PANW 18.11 21:00 UTC. Чиста функция.
    """
    try:
        for x in ((((qs or {}).get("calendarEvents") or {}).get("earnings") or {}).get("earningsDate") or []):
            t = dt.datetime.fromtimestamp(int(x["raw"]), dt.timezone.utc)
            if t.date().isoformat() == session:
                return "след затварянето" if t.hour >= 20 else "преди отварянето" if t.hour < 16 else None
    except Exception:
        return None
    return None


def ah_move(df, session: str) -> dict | None:
    """5-мин. бари с prepost → движението след затварянето на `session`: {chg_pct, price, prev_close, last_ny}; няма post-market за сесията → None. Чиста функция."""
    try:
        from src import qm_ep
        a = qm_ep.extract_ah(df)
    except Exception:
        return None
    if not a or a.get("session") != session or not a.get("prev_close"):
        return None
    return {"chg_pct": round((a["ah_price"] / a["prev_close"] - 1) * 100, 2), "price": round(a["ah_price"], 2), "prev_close": round(a["prev_close"], 2), "last_ny": a["ah_last_et"]}


def company_row(c: dict, nasdaq: dict | None, qs: dict | None, frame, pool: list | None, session: str, pool_checked: bool = True, guide: dict | None = None) -> dict:
    """Един отчет → {ticker, name, why, eps, revenue, guidance, move, lines}; всеки ред с източника, липсва → „няма данни“ с причината. Чиста функция."""
    t, nd, ye = c.get("ticker"), nasdaq or {}, yahoo_earnings(qs, session)
    out = {"ticker": t, "name": c.get("name"), "why": c.get("why"), "when": c.get("when")}
    eps, fc = _num(nd.get("eps")), _num(nd.get("eps_forecast") or c.get("eps_forecast"))
    from src import qm_ep
    eps, fc = qm_ep.eps_num(nd.get("eps")), qm_ep.eps_num(nd.get("eps_forecast") or c.get("eps_forecast"))       # 27.11.2026 (т. 9): и „($0.12)“
    # 10.12.2026 (пакет 10.12, А1): Nasdaq — само със сметната изненада (иначе числото е предварително: AVGO $1.61 на 10.12 при GAAP $3.22 / коригиран $3.91); тогава двойката
    # на Yahoo (един доставчик — същата основа); без нея — числото на Nasdaq с бележката и без изненада
    nasdaq_ok = eps is not None and _num(nd.get("surprise")) is not None
    if eps is not None and (nasdaq_ok or ye.get("eps_actual") is None):
        basis = qm_ep.eps_note(eps, fc, "Nasdaq", _num(nd.get("surprise")))     # 27.11.2026 (т. 9) знак / отношение; 10.12.2026 (А1) и без сметната изненада
        out["eps"] = {"actual": eps, "estimate": fc, "source": "Nasdaq", "surprise": None if basis else _num(nd.get("surprise")), **({"basis": basis} if basis else {})}
        eps_text = (f"EPS ${eps:.2f}" + (f" срещу ${fc:.2f} очаквана" if fc is not None else " (очаквана: няма данни)") + " (Nasdaq)"
                    + (f" — {basis}" if basis else ""))
    elif ye.get("eps_actual") is not None:
        basis = qm_ep.eps_basis(ye["eps_actual"], ye.get("eps_estimate"))
        out["eps"] = {"actual": ye["eps_actual"], "estimate": ye.get("eps_estimate"), "source": "Yahoo", **({"basis": basis} if basis else {})}
        eps_text = (f"EPS ${ye['eps_actual']:.2f}" + (f" срещу ${ye['eps_estimate']:.2f} очаквана" if ye.get("eps_estimate") is not None else "") + " (Yahoo)"
                    + (f" — {basis}" if basis else "") + (f"; Nasdaq — ${eps:.2f}, предварително" if eps is not None else ""))
    else:
        eps_text = "EPS: няма данни (отчетът още не е в Nasdaq / Yahoo)"
    est = c.get("revenue_estimate")
    if ye.get("revenue") is not None:
        out["revenue"] = {"actual": ye["revenue"], "estimate": est, "quarter": ye.get("quarter"), "source": "Yahoo"}
        rev_text = f"приходи {money(ye['revenue'])}" + (f" срещу {money(est)} очаквани (Yahoo, записани {c.get('estimate_as_of', '')[8:10]}.{c.get('estimate_as_of', '')[5:7]} преди отчета)"
                                                        if est else f" (Yahoo; очакване: {_no_estimate(c)})")
    else:
        why = QS_FAIL.get(t)                                                       # 19.12.2026 (Б8): паднала заявка ≠ „Yahoo още не дава тримесечието“
        rev_text = f"приходи: {f'не се изтеглиха (Yahoo: {why})' if why else 'няма данни (Yahoo още не дава тримесечието)'}" + (f"; очаквани {money(est)}" if est else "")
    g = guidance_headline(c.get("name"), t, pool) or (guide if (guide or {}).get("title") else None)
    if g:
        out["guidance"] = g
        gtext = f"прогноза — заглавие: „{g['title']}“ ({g['source']}" + (f", {g['published'][8:10]}.{g['published'][5:7]} {g['published'][11:16]} UTC" if g.get("published") else "") + ")"
    else:
        gtext = "прогноза: няма заглавие в източниците на новините" if pool_checked else "прогноза: заглавията не се провериха"
        if pool_checked and guide is not None:
            gtext = f"прогноза: няма заглавие в нашите източници; Google News не се провери ({guide.get('error')})"
    mv = ah_move(frame, session)
    if mv:
        out["move"] = mv
        mtext = f"след затварянето {mv['chg_pct']:+.1f}% (${mv['price']:.2f} в {mv['last_ny']} Ню Йорк срещу ${mv['prev_close']:.2f}; Yahoo)"
    else:
        mtext = "след затварянето: няма данни (Yahoo без post-market бари)"
    out["lines"] = [eps_text, rev_text, gtext, mtext]
    return out


def _no_estimate(c: dict) -> str:
    """19.12.2026 (Б8): защо няма очакване за приходите — причината от сутринта преди отчета, ако е записана."""
    return f"не се записа преди отчета ({c['estimate_error']})" if c.get("estimate_error") else "няма данни — не е записано преди отчета"


def market_rows(frames: dict | None, now_utc, session: str, quotes: dict | None = None) -> list[dict]:
    """
    ES, NQ, доларът (спрямо затварянето на сесията — 16:00, или 13:00 след съкратена), 10Y (затварянето на ^TNX) и ZN=F → [{label, text, ok}]. Чиста функция.
    27.11.2026 (уикенд пакет, т. 3): без 5-минутни бари — котировката на Yahoo (quotes; preopen.futures_point) с етикет; до 27.11 — „няма данни (Yahoo без нощни бари)“.
    """
    from src import preopen, sessions
    import pandas as pd
    frames = frames or {}
    out = []
    cm = sessions.close_minute(session)
    from src import futures_roll
    roll = futures_roll.contracts(preopen._ny(now_utc).date())                       # 17.12.2026 (пакет 17.12, Б7): седмицата на смяна на договора
    for sym, label in (("ES=F", "ES (S&P 500 фючърс)"), ("NQ=F", "NQ (Nasdaq-100 фючърс)"), ("DX-Y.NYB", "долар (DXY)")):
        rc = roll.get(sym)
        rp = preopen.premarket_point(frames.get(rc), now_utc) if rc else None
        rok = bool(rp and rp["prev_close"])
        p = rp if rok else preopen.futures_point(frames.get(sym), (quotes or {}).get(sym), now_utc)
        if p and p["prev_close"]:
            ch = (p["pm_price"] / p["prev_close"] - 1) * 100
            px = f"{p['pm_price']:,.2f}".replace(",", " ")
            rn = f"; {futures_roll.note(preopen._ny(now_utc).date(), rc)}" if rok else ""
            txt = (f"{label} {ch:+.2f}% ({px} в {p['pm_last_ny']} Ню Йорк спрямо {cm // 60:02d}:{cm % 60:02d} на {session[8:10]}.{session[5:7]}{rn}; Yahoo)" if p.get("source", "bars") == "bars" else
                   f"{label} {ch:+.2f}% ({px} — котировка Yahoo, без 5-мин. бари; спрямо {p.get('base_label')})")
            out.append({"label": label, "ok": True, "chg_pct": round(ch, 2), "price": round(p["pm_price"], 2), "source": p.get("source"), "text": txt})
        else:
            out.append({"label": label, "ok": False, "text": f"{label}: няма данни (Yahoo — нито нощни бари, нито котировка)"})
    tnx = frames.get("^TNX")
    try:
        ix = pd.DatetimeIndex(tnx.index)
        ix = (ix.tz_localize("UTC") if ix.tz is None else ix).tz_convert("America/New_York")
        c = tnx[ix.date == dt.date.fromisoformat(session)]["Close"].dropna()
        y = float(c.iloc[-1])
        out.append({"label": "10Y", "ok": True, "value": round(y, 3), "text": f"10Y {y:.2f}% (затваряне {session[8:10]}.{session[5:7]}, Yahoo ^TNX — нощем няма котировка)"})
    except Exception:
        out.append({"label": "10Y", "ok": False, "text": "10Y: няма данни (Yahoo ^TNX)"})
    p = preopen.premarket_point(frames.get("ZN=F"), now_utc)
    if p and p["prev_close"]:
        ch = (p["pm_price"] / p["prev_close"] - 1) * 100
        out.append({"label": "ZN=F", "ok": True, "chg_pct": round(ch, 2),
                    "text": f"фючърсът на 10-годишните (ZN=F) {ch:+.2f}% спрямо 16:00 — цената е обратна на доходността (Yahoo)"})
    return out


def build(today: str, prev_brief: dict | None, *, frames: dict | None, now_utc, nasdaq_rows: list | None = None, qs: dict | None = None, pool: list | None = None, quotes: dict | None = None,
          fallback_rows: list | None = None, pool_checked: bool = True, errors: list | None = None, guide: dict | None = None, unchecked: str | None = None,
          src_label: str | None = None) -> dict:
    """
    → {"session", "companies": [...], "market": [...], "notes": [...], "source"}. Компаниите — от календара на предишния бриф (companies) или — без него — fallback_rows
    (Nasdaq за сесията по прага). nasdaq_rows — Nasdaq за сесията (EPS факт); qs — {тикър: quoteSummary}; frames — 5-мин. бари (компаниите, ES=F, NQ=F, DX-Y.NYB, ZN=F, ^TNX). Чиста функция.
    22.12.2026 (пакет 22.12, А3): unchecked — защо отчетите на сесията не са проверени (календарът на предишния бриф не се изтегли и резервата не даде) → „отчетите снощи:
    не се изтеглиха (…)“ вместо „няма“ и "companies_unchecked" (и за главната); src_label — откъде са компаниите (резервата — „Yahoo …“).
    """
    from src import sessions
    session = sessions.prev_session(dt.date.fromisoformat(today)).isoformat()
    rows = companies(prev_brief, session)
    notes = list(errors or [])
    src_note = src_label or "календарът на предишния бриф"
    if not rows and fallback_rows is not None:
        rows, src_note = [dict(r) for r in fallback_rows], "Nasdaq за сесията (предишният бриф е без календар)"
    by_nd = {r.get("ticker"): r for r in nasdaq_rows or []}
    out_c = [company_row(c, by_nd.get(c.get("ticker")), (qs or {}).get(c.get("ticker")), (frames or {}).get(c.get("ticker")), pool, session, pool_checked, (guide or {}).get(c.get("ticker"))) for c in rows]
    if not rows and unchecked:                                                 # 22.12.2026 (А3): „няма“ — само когато е проверено (22.12: одитът казваше „няма“, главната мълчеше)
        notes.append(f"отчетите снощи: не се изтеглиха ({unchecked})")
    elif not rows:
        notes.append(f"отчети след затварянето на {session[8:10]}.{session[5:7]} от следените компании няма ({src_note})")
    notes.append("премаркетът на акциите започва в 04:00 Ню Йорк (10:00 Берлин) — в 07:30 се вижда само движението след затварянето")
    try:                                                                       # 23.11.2026 (пакет 23.11, т. 6): празник / съкратена сесия — първи
        from src import econ_calendar
        notes = econ_calendar.market_day_notes(dt.date.fromisoformat(today)) + notes
    except Exception as e:
        print(f"[overnight] бележката за празниците пропусната: {type(e).__name__}: {e}")
    return {"session": session, "companies": out_c, "market": market_rows(frames, now_utc, session, quotes), "notes": notes,
            **({"companies_unchecked": unchecked} if unchecked and not rows else {}),
            "source": f"компаниите — {src_note} (тегло > 2% в S&P 500, капитализация ≥ ${config.WEEK_CAL_MIN_MARKET_CAP / 1e9:.0f} млрд, нашите); EPS — Nasdaq, приходи — Yahoo, "
                      "цени — Yahoo (5-мин. бари), прогноза — само дословно заглавие"}


# ── мрежа ────────────────────────────────────────────────────────────────
QS_FAIL: dict[str, str] = {}          # 19.12.2026 (пакет 19.12, Б8): тикър → защо quoteSummary не се изтегли (последното пускане)


_SECRET_RE = re.compile(r"(?i)\b(crumb|cookie|a1|a3|b|gucs?)=[^&\s'\";]+")


def no_secrets(text) -> str:
    """
    Пакет 2, т. 5 (02.01.2027): crumb / cookie — никъде (лог, страница, имейл). yfinance слага crumb-а в параметрите на адреса; грешката на requests съдържа адреса
    („401 Client Error: Unauthorized for url: …&crumb=…“ — curl_cffi не: „HTTP Error 401: Unauthorized“). Стойността → „…“. Чиста функция.
    """
    return _SECRET_RE.sub(lambda m: m.group(1) + "=…", str(text))


def _why(e: Exception) -> str:
    """
    Причината на паднала заявка: „HTTP 401“; fixes-2812 (т. 9, 24.12.2026) — и грешката от тялото на отговора („HTTP 401 (Unauthorized: Invalid Crumb)“), за да се види
    дали Yahoo отказва нарочно (до 24.12 тялото се губеше: „HTTP 401 — 255 от 255“ без причина). Само code / description от JSON-а — без HTML и без адреса.
    """
    resp = getattr(e, "response", None)
    code = getattr(resp, "status_code", None)
    m = re.search(r"\b(401|403|404|429|5\d\d)\b", str(e))
    if not (code or m):
        return type(e).__name__
    base = f"HTTP {code or m.group(1)}"
    try:
        j = resp.json() if resp is not None else None
        err = ((j or {}).get("finance") or {}).get("error") or ((j or {}).get("quoteSummary") or {}).get("error") or {}
        if isinstance(err, dict) and err:
            return no_secrets(base + f" ({str(err.get('code') or '?')[:30]}: {str(err.get('description') or '')[:60]})")
    except Exception:
        pass
    return base


def qs_params(ticker: str, modules: str) -> dict:
    """
    fixes-2812 (т. 9, 24.12.2026): параметрите на quoteSummary. До 24.12 — само modules; yfinance (1.7.0, scrapers/quote.py _fetch) праща и corsDomain, symbol, lang, region
    (и formatted=false — него не: парсерите ни четат {"raw", "fmt"}; сайтът на Yahoo праща formatted=true). В Actions .info на yfinance минава почти всеки ден
    (фундаментите: 14.12 — 5 от 5, 21.12 — 3 от 3, 23.12 — 2 от 2), а нашата заявка към същия адрес през същата сесия — почти никога (24.12: HTTP 401 за 255 от 255;
    капитализациите на роботиката и профилите на биотеха — 0 записа). Локално (24.12) отговорът с двата вида параметри е еднакъв (6 от 6). YAHOO_QS_FULL_PARAMS = 0 — както до 24.12.
    """
    if not config.YAHOO_QS_FULL_PARAMS:
        return {"modules": modules}
    try:
        from yfinance.config import YfConfig
        lang, region = YfConfig.locale.lang, YfConfig.locale.region
    except Exception:
        lang, region = "en-US", "US"
    if getattr(config, "YAHOO_QS_YF_FORMAT", 0):                                # пакет 2, т. 5 (02.01.2027): точно като Quote._fetch на yfinance — и formatted=false
        return {"modules": modules, "corsDomain": "finance.yahoo.com", "formatted": "false", "symbol": ticker, "lang": lang, "region": region}
    return {"modules": modules, "corsDomain": "finance.yahoo.com", "symbol": ticker, "lang": lang, "region": region}


_QS_DATE_KEY = re.compile(r"(?i)date|time")


def as_formatted(x, key: str | None = None):
    """
    Пакет 2, т. 5 (02.01.2027): отговор с formatted=false → видът на formatted=true, който парсерите ни четат: числото → {"raw": число, "fmt": …}; fmt — UTC датата за
    полетата с дата / час (както fmt на Yahoo: 152 от 152 в реалните двойки от 02.01), иначе None (никой парсер не чете fmt на число). Числата, които Yahoo и при
    formatted=true дава голи (config.YAHOO_QS_PLAIN_KEYS), и вече обвитите ({"raw", "fmt", "longFmt"} — ръководството в assetProfile) — без промяна. Чиста функция.
    """
    if x is None or isinstance(x, (bool, str)):
        return x
    if isinstance(x, (int, float)):
        if key in (getattr(config, "YAHOO_QS_PLAIN_KEYS", None) or ()):
            return x
        if _QS_DATE_KEY.search(key or "") and x > 1e8:
            return {"raw": x, "fmt": dt.datetime.fromtimestamp(x, dt.timezone.utc).date().isoformat()}
        return {"raw": x, "fmt": None}
    if isinstance(x, list):
        return [as_formatted(v, key) for v in x]
    if isinstance(x, dict):
        if "raw" in x and set(x) <= {"raw", "fmt", "longFmt"}:
            return x
        return {k: as_formatted(v, k) for k, v in x.items()}
    return x


def fetch_quote_summary(ticker: str, modules: str = "earnings,calendarEvents", get=None, fresh_crumb=None) -> dict:
    """
    Yahoo quoteSummary за тикъра (през сесията на yfinance — с crumb). Провал → {} и причината в QS_FAIL.
    19.12.2026 (пакет 19.12, Б8): втори опит с нов cookie / crumb. До 19.12 — един опит и тих {}: от 18.11 приходите дойдоха за 2 от 12 отчета (DOCU, MU), а очакванията сутринта преди
    отчета не се записаха НИТО веднъж (0 от 10). get(url, params) / fresh_crumb() — за тестовете.
    Пакет 2, т. 5 (02.01.2027): с YAHOO_QS_YF_FORMAT — заявката точно като Quote._fetch на yfinance (formatted=false), отговорът — през as_formatted, вторият опит — без
    ръчното нулиране на cookie / crumb.
    """
    QS_FAIL.pop(ticker, None)
    for attempt in (1, 2):
        try:
            if get is None:
                import yfinance as yf
                _get = yf.Ticker(ticker)._data.get_raw_json
            else:
                _get = get
            j = _get(f"https://query2.finance.yahoo.com/v10/finance/quoteSummary/{ticker}", params=qs_params(ticker, modules))
            res = ((j or {}).get("quoteSummary") or {}).get("result") or []
            if res and res[0]:
                QS_FAIL.pop(ticker, None)
                return as_formatted(res[0]) if getattr(config, "YAHOO_QS_YF_FORMAT", 0) and config.YAHOO_QS_FULL_PARAMS else res[0]
            # 23.12.2026 (пакет 23.12, Б): грешката от самия отговор (quoteSummary.error / finance.error — напр. „Unauthorized: Invalid Crumb“), не само „празен отговор“
            err = ((j or {}).get("quoteSummary") or {}).get("error") or ((j or {}).get("finance") or {}).get("error") or {}
            QS_FAIL[ticker] = no_secrets("празен отговор" + (f" ({err.get('code') or '?'}: {str(err.get('description') or '')[:60]})" if isinstance(err, dict) and err else ""))
        except Exception as e:
            QS_FAIL[ticker] = _why(e)
            print(f"[overnight] quoteSummary {ticker} (опит {attempt}): {type(e).__name__}: {no_secrets(e)}")     # пакет 2, т. 5: без crumb / cookie
        if attempt == 1:
            if getattr(config, "YAHOO_QS_YF_FORMAT", 0) and config.YAHOO_QS_FULL_PARAMS:
                continue                                                         # пакет 2, т. 5: без ръчно нулиране — yfinance сам сменя cookie стратегията при ≥ 400
            if fresh_crumb is None:
                from src.screener import _yf_fresh_crumb as fresh_crumb
            fresh_crumb()
    return {}


def capture_estimates(week: dict | None, today: str, qs_fn=None, prev_week: dict | None = None) -> int:
    """
    Очакванията СУТРИНТА ПРЕДИ отчета (отчетите в календара — след затварянето и с неизвестен час): Yahoo calendarEvents → row["revenue_estimate"], row["eps_estimate_yahoo"],
    row["estimate_as_of"]. Утре блокът „Нощта“ ги сравнява с факта (след отчета Yahoo дава вече следващото тримесечие). → колко от ДНЕШНИТЕ са с очакване.
    19.12.2026 (пакет 19.12, Б8): и за следващите дни в календара (днешните — първи) — паднала заявка в деня на отчета ползва записаното в предишния бриф (prev_week; датата му остава);
    провал → row["estimate_error"] с причината, а не тишина.
    """
    qs_fn = qs_fn or (lambda t: fetch_quote_summary(t, "calendarEvents"))
    prev = {(e.get("ticker"), d.get("date")): e for d in (prev_week or {}).get("days") or [] for e in d.get("earnings") or [] if e.get("revenue_estimate")}
    n = 0
    for d in sorted((week or {}).get("days") or [], key=lambda x: x.get("date") != today):
        day = d.get("date")
        if not day or day < today:
            continue
        for e in d.get("earnings") or []:
            if e.get("when") not in NIGHT_WHEN:
                continue
            why = None
            try:
                ce = ((qs_fn(e["ticker"]) or {}).get("calendarEvents") or {}).get("earnings") or {}
                dates = [x.get("fmt") for x in ce.get("earningsDate") or []]
                rev, eps = (ce.get("revenueAverage") or {}).get("raw"), (ce.get("earningsAverage") or {}).get("raw")
                if dates and day not in dates:
                    why = f"Yahoo вижда отчета на {dates[0][8:10]}.{dates[0][5:7]}"          # очакванията може да са за друго тримесечие
                elif rev or eps:
                    e.update(revenue_estimate=rev, eps_estimate_yahoo=eps, estimate_as_of=today)
                else:
                    why = f"Yahoo: {QS_FAIL.get(e['ticker']) or 'без очаквания'}"
            except Exception as ex:
                why = f"Yahoo: {_why(ex)}"
                print(f"[overnight] очакванията за {e.get('ticker')}: {type(ex).__name__}: {ex}")
            if why:
                p = prev.get((e.get("ticker"), day))
                if p and not why.startswith("Yahoo вижда"):
                    e.update({k: p.get(k) for k in ("revenue_estimate", "eps_estimate_yahoo", "estimate_as_of")})
                else:
                    e["estimate_error"] = why
            n += int(day == today and bool(e.get("revenue_estimate") or e.get("eps_estimate_yahoo")))
    return n


def capture_safe(week: dict | None, today: str, prev_week: dict | None = None) -> int:
    """capture_estimates, който не вдига (за main.run — без try там)."""
    try:
        return capture_estimates(week, today, prev_week=prev_week)
    except Exception as e:
        print(f"[overnight] очакванията не се записаха: {type(e).__name__}: {e}")
        return 0


def run_for_brief(today: str, prev_brief: dict, *, ours: dict | None = None, pool: list | None = None, now_utc=None, fallback=None) -> dict:
    """
    Сутрешният бриф (main): компаниите от календара на предишния бриф; ако той е отпреди 18.11 (без капитализацията) — + Nasdaq за сесията по прага / нашите, без отчетите
    преди отварянето (Nasdaq губи часа след отчета — yahoo_when го пази). Мрежа: Nasdaq (EPS), Yahoo quoteSummary, 5-мин. бари. Провал на източник → ред в "notes".
    """
    from src import econ_calendar, preopen as _po, sessions
    now_utc = now_utc or dt.datetime.now(dt.timezone.utc)
    session = sessions.prev_session(dt.date.fromisoformat(today))
    errors, nd = [], []
    try:
        nd = econ_calendar.fetch_earnings(session)
    except Exception as e:
        errors.append(f"Nasdaq (EPS) не отговори: {econ_calendar.err_name(e)}")           # 22.12.2026 (А5)
    cal_rows = companies(prev_brief, session.isoformat())
    old_cal = not ((prev_brief.get("week_calendar") or {}).get("cap_min_bn"))
    ours = ours or {}
    have = {r.get("ticker") for r in cal_rows}
    extra = [dict(r, why=econ_calendar.cap_label(r.get("market_cap")) or ours.get(r["ticker"]))
             for r in nd if r.get("ticker") not in have and r.get("when") in NIGHT_WHEN
             and (econ_calendar.cap_label(r.get("market_cap")) or r.get("ticker") in ours)] if old_cal else []
    unchecked, src_label = None, None                                          # 22.12.2026 (пакет 22.12, А3): денят на сесията в календара на предишния бриф не се изтегли
    pday = next((d for d in (prev_brief.get("week_calendar") or {}).get("days") or [] if isinstance(d, dict) and d.get("date") == session.isoformat()), None)
    if not old_cal and (pday is None or pday.get("earnings_error")) and not nd:
        why_cal = "календарът на предишния бриф: " + (f"Nasdaq — {pday['earnings_error']}" if pday else "без този ден")
        if fallback is None:
            unchecked = why_cal
        else:
            try:
                from src import earnings_fallback
                fallback.ready()
                if fallback.ok():
                    fb = [dict(r) for r in earnings_fallback.reported(session.isoformat(), fallback.cache, fallback.big, {**fallback.ours, **ours})
                          if r["ticker"] not in have and r.get("when") in NIGHT_WHEN]
                    extra += fb
                    src_label = "Yahoo — календарът на предишния бриф не се изтегли"
                else:
                    unchecked = f"{why_cal}; Yahoo: {earnings_fallback.error_text(fallback.stats, fallback.error)}"      # 23.12.2026 (Б): с причината
            except Exception as e:
                unchecked = f"{why_cal}; Yahoo: {type(e).__name__}"
    elif not old_cal and pday is not None and pday.get("earnings_source") == "Yahoo":
        src_label = "календарът на предишния бриф (отчетите — по Yahoo)"
    qs = {r["ticker"]: fetch_quote_summary(r["ticker"], "earnings,calendarEvents") for r in cal_rows + extra if r.get("ticker")}
    extra = [r for r in extra if yahoo_when(qs.get(r["ticker"]), session.isoformat()) != "преди отварянето"]
    tickers = [r.get("ticker") for r in cal_rows + extra if r.get("ticker")]
    try:
        from src import futures_roll
        frames = _po.fetch_market(["ES=F", "NQ=F", "DX-Y.NYB", "ZN=F", "^TNX"] + list(futures_roll.contracts(_po._ny(now_utc).date()).values()) + tickers)   # 17.12.2026 (Б7)
    except Exception as e:
        frames = {}
        errors.append(f"цените от Yahoo не се изтеглиха: {type(e).__name__}")
    quotes = {}
    no_bars = [s for s in ("ES=F", "NQ=F", "DX-Y.NYB") if not _po.premarket_point(frames.get(s), now_utc)]
    if no_bars:                                                                    # 27.11.2026 (уикенд пакет, т. 3): втори източник — котировката
        try:
            quotes = _po.fetch_quotes(no_bars)
        except Exception as e:
            errors.append(f"котировките на фючърсите: {type(e).__name__}")
    guide = {}                                                                     # 19.12.2026 (Б8): без заглавие за прогнозата в нашия пул → Google News (по компания)
    if config.OVERNIGHT_GUIDANCE_GOOGLE and pool:
        guide = {r["ticker"]: google_guidance(r.get("name"), r["ticker"], session.isoformat(), now_utc) for r in (cal_rows + extra)[:8]
                 if r.get("ticker") and not guidance_headline(r.get("name"), r["ticker"], pool)}
    res = build(today, {"week_calendar": {"days": [{"date": session.isoformat(), "earnings": cal_rows + extra}]}}, frames=frames, now_utc=now_utc,
                nasdaq_rows=nd, qs=qs, pool=pool, pool_checked=bool(pool), errors=errors, quotes=quotes, guide=guide, unchecked=unchecked, src_label=src_label)
    if extra and old_cal:
        res["notes"].append("часът на отчета за " + ", ".join(r["ticker"] for r in extra) + " — по Yahoo (Nasdaq го губи след отчета); календарът на предишния бриф е отпреди 18.11")
    return res

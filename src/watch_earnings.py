"""
17.12.2026 (пакет 17.12, Б6): отчет на ръчно наблюдаван тикър — отделен, подчертан ред.
  • сутрин (бриф): „ACN · Accenture отчита днес преди отварянето (очаквана EPS $3.90 — Nasdaq)“ — от календара на седмицата (brief["week_calendar"]), горе в „Наблюдавани тикъри“;
  • в 15:05 (каре): „ACN · Accenture — отчет днес преди отварянето: EPS $4.06 срещу очаквани $3.93 (изненада +3.2%) · заглавие: …“ — EPS от Yahoo (qm_ep.eps_surprise —
    същото като при EP гаповете), заглавието — от новините в 15:05 и сутрешния пул; тикърът излиза от „без събитие“.
Реално 17.12: ACN отчете преди отварянето (календарът го имаше — „наблюдаван“), а в карето беше в „С премаркет цена, без събитие: … ACN +1.9%“.
Чисти функции освен eps_fn (мрежа, подава се отвън).
"""
from __future__ import annotations

import re

_EARN = re.compile(r"\b(?:results?|earnings|quarter(?:ly)?|Q[1-4]|profit|revenue|sales|EPS|beats?|miss(?:es)?|tops|forecast|outlook|guidance)\b", re.I)


def today_reports(week: dict | None, watched, today: str) -> list[dict]:
    """Отчетите днес на наблюдаваните — от календара на седмицата → [{ticker, name, when, eps_forecast}]."""
    w = set(watched or [])
    out = []
    for d in (week or {}).get("days") or []:
        if str(d.get("date"))[:10] != str(today)[:10]:
            continue
        for e in d.get("earnings") or []:
            if e.get("ticker") in w and not any(x["ticker"] == e["ticker"] for x in out):
                out.append({k: e.get(k) for k in ("ticker", "name", "when", "eps_forecast")})
    return out


def _label(r: dict, names: dict | None) -> str:
    n = (names or {}).get(r["ticker"]) or r.get("name") or ""
    n = re.sub(r",?\s+(?:plc|Inc\.?|Corp\.?|Corporation|Ltd\.?|N\.V\.|S\.A\.|Co\.)$", "", n).strip()
    return f"{r['ticker']} · {n}" if n else r["ticker"]


def morning_text(r: dict, names: dict | None = None) -> str:
    """„ACN · Accenture отчита днес преди отварянето (очаквана EPS $3.90 — Nasdaq)“."""
    when = r.get("when") if r.get("when") in ("преди отварянето", "след затварянето") else "(часът не е известен)"
    fc = f" (очаквана EPS {r['eps_forecast']} — Nasdaq)" if r.get("eps_forecast") else ""
    return f"{_label(r, names)} отчита днес {when}{fc}"


def headline(name: str | None, ticker: str, items) -> dict | None:
    """Първото заглавие (дословно) с името / тикъра И дума за отчета; items — [[източник, час, заглавие]] или {title, source, published}."""
    from src import overnight
    keys = overnight.name_keys(name, ticker)
    for it in items or []:
        if isinstance(it, dict):
            t, src, pub = it.get("title") or "", it.get("source"), it.get("published")
        elif isinstance(it, (list, tuple)) and len(it) >= 3:
            src, pub, t = it[0], it[1], it[2] or ""
        else:
            continue
        has = any((re.search(r"\b" + re.escape(k) + r"\b", t) if k == ticker else re.search(r"\b" + re.escape(k), t, re.I)) for k in keys)
        if has and _EARN.search(t):
            return {"title": t, "source": src, "published": pub}
    return None


def brief_rows(week: dict | None, today: str) -> list[dict]:
    """Сутрешният бриф: наблюдаваните (data/watch_list.json) с отчет днес → [{…, "text"}]. Graceful: грешка → []."""
    try:
        from src import watch_monitor
        names = watch_monitor.load_watch_names()
        return [{**r, "text": morning_text(r, names)} for r in today_reports(week, watch_monitor.load_watch_list(), today)]
    except Exception as e:
        print(f"[watch] отчетите днес: {type(e).__name__}: {e}")
        return []


def preopen_rows(reports: list[dict], today: str, *, eps_fn=None, items=None, names: dict | None = None, items_checked: bool = True) -> list[dict]:
    """В 15:05: [{ticker, when, eps (qm_ep.eps_surprise), headline, text}]. След затварянето — само „отчита днес след затварянето“. Провал → редът казва защо."""
    from src import qm_ep
    out = []
    for r in reports or []:
        row = {"ticker": r["ticker"], "when": r.get("when")}
        if r.get("when") == "след затварянето":
            row["text"] = morning_text(r, names) + " — числата идват след 16:00 Ню Йорк (22:00 Берлин), в „Нощта“ утре"
            out.append(row)
            continue
        try:
            s = (eps_fn or qm_ep.eps_surprise)(r["ticker"], today)
        except Exception as e:
            s = {"error": f"{type(e).__name__}"}
        row["eps"] = s
        eps_t = qm_ep.earnings_line(s) if s.get("reported") is not None else f"EPS: още няма данни ({s.get('error') or 'Yahoo не дава отчета'})"
        eps_t = eps_t.replace("отчет: ", "")
        h = headline(r.get("name") or (names or {}).get(r["ticker"]), r["ticker"], items)
        row["headline"] = h
        ht = (f"заглавие: „{h['title']}“ ({h['source']}" + (f", {str(h['published'])[11:16]} UTC" if h.get("published") else "") + ")") if h else \
             ("заглавие: няма в новините до 15:05" if items_checked else "заглавия: не се провериха")
        when = r.get("when") if r.get("when") == "преди отварянето" else "(часът не е известен)"
        row["text"] = f"{_label(r, names)} — отчет днес {when}: {eps_t} (Yahoo) · {ht}"
        out.append(row)
    return out

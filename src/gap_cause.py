"""
02.01.2027 (news-0201 т. 43): заглавието до гапа — ЕДНО правило за карето в 15:05, имейла, EP и картите.

Реално, 31.12 (каре в 15:05): FCX +11.2% в премаркета, а до гапа — „What's The One Risk Freeport-McMoRan Investors Should Know?“ (вечнозелена статия по тикъра от Yahoo);
в снимката на карето — 8 заглавия за 15% мито върху рафинираната мед, сред тях „Copper miners rise as Trump announces tariffs on refined copper imports“ (Reuters).

Редът на избор (pick):
  1) днешно заглавие от новинарските фийдове (пулът на сутрешния бриф + новите в 15:05), което назовава компанията и е събитие (новина — is_news; с дума за събитието — първо) — „own“;
  2) днешно заглавие по темата на групата ѝ (config.GROUP_WORDS по подиндустрията; config.GROUP_THEMES по тикъра) у ≥ GAP_CAUSE_THEME_MIN_PUBLISHERS издателя — „theme“,
     без друга назована компания („Tesla scraps AI4.5 chip …“ — не), с етикет „по темата“, НЕ „причина“;
  3) новина по тикъра (Yahoo RSS — headlines_raw), ако е събитие от последните GAP_CAUSE_TICKER_HOURS часа (след уикенд / празник — от затварянето на сесията) — „ticker“;
  иначе — None („причина: не е намерена“). Вечнозелените статии (config.GAP_CAUSE_EVERGREEN_RE — „What's The One Risk …“, „Should You Buy …“) — никога.
„Днешно“ = след затварянето на сесията, спрямо която е гапът (16:00 Ню Йорк; съкратена сесия — 13:00). Всичко — чисти функции; провал → None (редът остава без заглавие).
"""
from __future__ import annotations

import datetime as dt
import re

import config

_EVERGREEN = re.compile(config.GAP_CAUSE_EVERGREEN_RE, re.I)
_SKIP_NAME_WORDS = ("inc", "corp", "corporation", "company", "holdings", "group", "technologies", "computer", "energy", "international", "global", "the")


def evergreen(title: str | None) -> bool:
    """Вечнозелена статия („What's The One Risk … Investors Should Know?“, „Should You Buy …?“, „Is … a Buy?“) — никога причина. Чиста функция."""
    return bool(_EVERGREEN.search(title or ""))


def _ts(s) -> dt.datetime | None:
    try:
        t = dt.datetime.fromisoformat(str(s).replace("Z", "+00:00").replace(" ", "T"))
        return t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)
    except (TypeError, ValueError):
        return None


def session_close_utc(session: str | None) -> dt.datetime | None:
    """Затварянето на сесията (ISO дата) в UTC — 16:00 Ню Йорк, в съкратен ден 13:00 (sessions.close_minute). Чиста функция."""
    try:
        from zoneinfo import ZoneInfo
        from src import sessions
        d = dt.date.fromisoformat(session)
        m = sessions.close_minute(d)
        return dt.datetime.combine(d, dt.time(m // 60, m % 60), ZoneInfo("America/New_York")).astimezone(dt.timezone.utc)
    except Exception:
        return None


def names_company(title: str, ticker: str, company: str | None) -> bool:
    """Заглавието назовава компанията: тикърът (цяла дума) или дума от името ≥ 4 букви (без общите — Inc, Corp, Holdings …). Чиста функция."""
    words = [w for w in re.findall(r"[A-Za-z][A-Za-z-]{3,}", company or "") if w.lower() not in _SKIP_NAME_WORDS]
    if ticker and re.search(rf"(?<![\w$]){re.escape(ticker)}(?!\w)", title or ""):
        return True
    return any(re.search(rf"\b{re.escape(w)}\b", title or "", re.I) for w in words)


def not_news(title: str | None) -> str | None:
    """Защо заглавието не е причина: вечнозелено, общ преглед / списък, преразказ / целева цена, мнение, коментар за цената → видът; иначе None. Чиста функция."""
    from src import market_gap, news_quality as nq, qm_ep
    t = title or ""
    if evergreen(t):
        return "evergreen"
    if qm_ep.OVERVIEW_RE.search(t) or market_gap._TICKERS_LIST.search(t) or market_gap._NOT_OWN.search(t):
        return "overview"
    if qm_ep.not_catalyst(t):
        return "recap"
    if re.search(config.NEWS_OPINION_RE, t, re.I):
        return "opinion"
    if nq.opinion(t):                                                      # „Coherent (COHR) Stock Price Falls Despite Strong Q1 Earnings“ — „stock price“ при събитие: новина
        hits = {m.group(0).lower() for m in nq._OPINION.finditer(t)}
        if not (hits <= {"stock price", "share price"} and _event_words(t)):
            return "opinion"
    if nq.price_talk(t) and not _event_words(t):                          # „Corcept stock surges 30% following FDA review extension“ — ходът с причината: новина
        return "price_talk"
    return None


def _event_words(t: str) -> bool:
    from src import biotech, news_quality as nq, qm_ep
    return bool(nq._EVENT.search(t) or nq._LEGAL.search(t) or nq.big_kind(t) or biotech.classify(t) or qm_ep.EARN_HEADLINE_RE.search(t)
                or re.search(config.GAP_CAUSE_EVENT_RE, t, re.I) or re.search(r"\b(?:FDA|vaccine|results?|review)\b", t, re.I))


def is_news(title: str | None) -> bool:
    """Новина — съобщава нещо станало / обявено („Trump urges Nvidia to reinstate Jensen Huang“, „Vicor Announces New VPD License“): не е вечнозелено, общ преглед / списък,
    преразказ / целева цена, мнение или коментар за цената без събитие (not_news). Така се чете „е събитие“ в т. 43 — отказът е за статиите, не за вида на събитието. Чиста функция."""
    return bool(title) and not not_news(title)


def is_event(title: str | None) -> bool:
    """Събитие с дума за него: сделка, поръчка, одобрение, изпитване, съд, отчет / прогноза, мито / забрана … (news_quality._EVENT / _LEGAL / big_kind, biotech.classify,
    qm_ep.EARN_HEADLINE_RE, config.GAP_CAUSE_EVENT_RE) и новина (is_news) — за подредбата (събитието — първо). Чиста функция."""
    return is_news(title) and _event_words(title or "")


def _other_company(title: str, ticker: str, company: str | None, ct) -> bool:
    """Заглавието назовава друга компания (company_tickers.companies_of), не нашата — не е за групата. Чиста функция."""
    try:
        return any(not names_company(c.get("name") or "", ticker, company) and not names_company(title, ticker, company) for c in ct.companies_of(title) if c.get("name"))
    except Exception:
        return False


def theme_words(ticker: str, industry: str | None) -> list[str]:
    """Думите на темата за тикъра: config.GROUP_WORDS[подиндустрията] + думите на config.GROUP_THEMES, в които е тикърът. Чиста функция."""
    out = list((config.GROUP_WORDS or {}).get(industry or "") or [])
    for g in (config.GROUP_THEMES or {}).values():
        if ticker in (g.get("tickers") or []):
            out += list(g.get("words") or [])
    return list(dict.fromkeys(out))


def _rows(items) -> list[dict]:
    out, seen = [], set()
    for it in items or []:
        r = it if isinstance(it, dict) else {"source": it[0], "published": it[1], "title": it[2]}
        title = r.get("title") or r.get("headline") or ""
        k = re.sub(r"\W+", "", title.lower())[:90]
        if title and k not in seen:
            seen.add(k)
            out.append({**r, "title": title})
    return out


def pick(ticker: str, company: str | None, *, pool=None, ticker_headlines=None, industry: str | None = None, session: str | None = None,
         since_utc: dt.datetime | None = None, now_utc: dt.datetime | None = None) -> dict | None:
    """
    Причината за гапа по реда 1) → 2) → 3) (виж горе). pool — [{title, source, published}] или [source, published, title] (фийдовете); ticker_headlines — заглавията по тикъра
    (Yahoo RSS). → {"kind": "own" | "theme" | "ticker", "title", "source", "published", "link", "also": [{"title", "source"}], "n_publishers", "word"} или None. Чиста функция.
    """
    from src import news_quality as nq
    try:
        now = now_utc or dt.datetime.now(dt.timezone.utc)
        since = since_utc or session_close_utc(session) or (now - dt.timedelta(hours=config.GAP_CAUSE_TICKER_HOURS))
        fresh = lambda r: (p := _ts(r.get("published"))) is not None and since <= p <= now
        feed = [r for r in _rows(pool) if fresh(r)]
        mk = lambda kind, head, others, **kw: {"kind": kind, "title": head["title"], "source": head.get("source"), "published": head.get("published"), "link": head.get("link"),
                                               "also": [{"title": o["title"], "source": o.get("source")} for o in others], **kw}
        main = set(config.NEWS_RSS_FEEDS) | set(config.NEWS_FRONT_FEEDS)
        # 1) фийдовете — назовава компанията и е новина (събитието — първо)
        own = [r for r in feed if names_company(r["title"], ticker, company) and is_news(r["title"])]
        if own:
            own.sort(key=lambda r: (not nq.big_kind(r["title"]), not is_event(r["title"]), r.get("source") not in main, r.get("published") or ""))
            head = own[0]
            others = [r for r in own[1:] if nq.pub_key(r.get("source")) != nq.pub_key(head.get("source"))]
            return mk("own", head, others[:config.NEWS_CODE_PICK_ALSO], n_publishers=len({nq.pub_key(r.get("source")) for r in own}))
        # 2) темата на групата — у ≥ N издателя; заглавието с повече думи от речника („Copper miners rise … refined copper“ — 3) първо, после събитието, фийдовете, най-ранното
        words = sorted(theme_words(ticker, industry), key=len, reverse=True)
        if words:
            rx = [(w, re.compile(rf"(?i)\b{re.escape(w)}(?:s|es)?\b")) for w in words]
            from src import company_tickers as ct
            hits = []
            for r in feed:
                if not_news(r["title"]) or _other_company(r["title"], ticker, company, ct):     # „Tesla scraps AI4.5 chip …“ — за Tesla, не за групата
                    continue
                ws = [w for w, x in rx if x.search(r["title"])]
                if ws:
                    hits.append((ws, r))
            pubs = {nq.pub_key(r.get("source")) for _, r in hits}
            if len(pubs) >= config.GAP_CAUSE_THEME_MIN_PUBLISHERS:
                hits.sort(key=lambda x: (-len(x[0]), not is_event(x[1]["title"]), x[1].get("source") not in main, x[1].get("published") or ""))
                w, head = hits[0][0][0], hits[0][1]
                others, seen = [], {nq.pub_key(head.get("source"))}
                for _, r in hits[1:]:
                    if nq.pub_key(r.get("source")) not in seen:
                        seen.add(nq.pub_key(r.get("source"))); others.append(r)
                return mk("theme", head, others[:config.NEWS_CODE_PICK_ALSO], n_publishers=len(pubs), word=w)
        # 3) новина по тикъра — от последните N часа; след уикенд / празник — от затварянето на сесията (NVDA 23.11 — петъчната сесия, заглавието от понеделник)
        cut = min(now - dt.timedelta(hours=config.GAP_CAUSE_TICKER_HOURS), session_close_utc(session) or now)
        tk = [r for r in _rows(ticker_headlines) if r.get("source") != "SEC" and (p := _ts(r.get("published"))) is not None and cut <= p
              and names_company(r["title"], ticker, company) and is_news(r["title"])]
        if tk:
            tk.sort(key=lambda r: (is_event(r["title"]), r.get("published") or ""), reverse=True)
            return mk("ticker", tk[0], [], n_publishers=1)
        return None
    except Exception as e:
        print(f"[gap_cause] {ticker}: {type(e).__name__}: {e}")
        return None


def note(c: dict | None, *, checked: bool = True) -> str:
    """Редът до гапа: „„заглавие“ (източник · +N издателя)“; по темата — „по темата: „…“ (Reuters · +2 издателя — CNBC, Financial Times)“; нищо — „причина: не е намерена“
    (или „заглавията не се провериха“ при провал на източника). Чиста функция."""
    if not c:
        return "причина: не е намерена" if checked else "причина: заглавията не се провериха"
    from src import top_themes as tt
    src = tt.publisher(c.get("source")) if c.get("source") else None
    others = [tt.publisher(o.get("source")) for o in c.get("also") or [] if o.get("source")]
    tail = " · ".join(x for x in (src, (f"+{len(others)} издателя — " + ", ".join(others)) if others else None) if x)
    title = re.sub(r"\s+-\s+(?:Reuters|AP News|Bloomberg|Financial Times)\s*$", "", c.get("title") or "")
    q = f"„{title}“" + (f" ({tail})" if tail else "")
    return f"по темата: {q}" if c.get("kind") == "theme" else q

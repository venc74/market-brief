"""
23.12.2026 (пакет 28.12, В): ТЕМА „БИОТЕХНОЛОГИИ“ — само от кода (без AI). Фирми, които разработват СОБСТВЕНО лекарство или терапия и вървят към пазара.

  • кошница (В1) — съставът на ARKG (ARK, csv) и XBI (SSGA, xlsx), опресняван месечно, + имената, които се повтарят в събитията от новините. Вън — по индустрията
    в Yahoo: апаратура, лаборатории, устройства, диагностика, софтуер (config.BIOTECH_EXCLUDE_INDUSTRIES), освен ако описанието казва „собствен кандидат в клиниката“
    (config.BIOTECH_KEEP_RE: CMPS, SDGR — 23.12); големите фармацевти („Drug Manufacturers - General“) — само като купувач / партньор в чужда новина. Праг за размер:
    в САЩ под config.BIOTECH_MIN_PRICE_US и под config.BIOTECH_MIN_CAP_USD — вън. data/biotech_basket.json — фондовете (с дата), профилите от Yahoo, имената от новините.
  • новини — STAT и BioPharma Dive (RSS), Fierce Biotech / BioSpace / Endpoints и две общи търсения — Google News по ден, последователно (429 при успоредни).
  • събития (В2) — стълбата: фаза 2 / фаза 3, заявление до FDA, одобрение, отказ, спряно изпитване / програма, пускане, придобиване или лиценз, емисия на акции.
    Посоката — само при ясно заглавие (met / failed / complete response letter …), с пазене от отрицания („did not meet“ — провал); неясно → „резултат от фаза 3“.
    Предклинични / фаза 1 — само при голямо движение или ≥ 3 издателя. Провалите — наравно с успехите (без филтър по тон). До името — движението с датата.
  • „Предстои решение на FDA“ (В3) — само с дата в заглавието (PDUFA …); безплатен надежден календар няма (openFDA дава решенията след факта).
  • белег „ИИ“ (В4) — по заглавието или по описанието в Yahoo (config.BIOTECH_AI_RE).
  • нови имена и групово движение (В5) — като роботиката, праговете — измерени за биотеха (config.BIOTECH_NAME_*, BIOTECH_MOVE_DAY_*). Белег „Биотех“ на картите.
  • показване (В6) — render.biotech_ctx: събитията първи, после до 10 новини с превод; съставът — свит; нищо → „Биотехнологии: нищо ново“. Имейл — не (В7).

Всичко е graceful: паднал фонд → старият му състав с датата; паднали новини → „новините не се изтеглиха (…)“, никога тихо „нищо ново“.
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import json
import re
import sys, pathlib
from urllib.parse import quote_plus

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
import config

BASKET_NAME = "biotech_basket.json"
NEWS_NAME = "biotech_news.json"
BASKET_SCHEMA = 1
_UA = {"User-Agent": "market-brief/1.0"}
_US_T = re.compile(r"[A-Z]{1,5}(?:-[A-Z])?")


# ── кошницата (В1) ──────────────────────────────────────────────────────────

def parse_arkg(text: str) -> tuple[str, list[dict]]:
    """ARK csv: date,fund,company,ticker,cusip,shares,market value ($),weight (%) — редовете без тикър (пари, фондове) — вън. → (дата ISO, [{ticker, name, weight}]). Чиста функция."""
    rows = list(csv.reader(io.StringIO(text)))
    h = {k.strip(): i for i, k in enumerate(rows[0])}
    out, asof = [], None
    for r in rows[1:]:
        if len(r) < len(h):
            continue
        t = r[h["ticker"]].strip().replace(".", "-").replace("/", "-")
        m = re.match(r"(\d\d)/(\d\d)/(\d{4})", r[h["date"]].strip())
        if m:
            asof = asof or f"{m[3]}-{m[1]}-{m[2]}"
        if _US_T.fullmatch(t):
            try:
                w = float(r[h["weight (%)"]].strip().rstrip("%") or 0)
            except ValueError:
                w = None
            out.append({"ticker": t, "name": r[h["company"]].strip(), "weight": w})
    if not asof:
        raise ValueError("ARKG: няма дата")
    return asof, out


def parse_xbi(raw: bytes) -> tuple[str, list[dict]]:
    """SSGA xlsx (същият формат като позициите на SPY — preopen.parse_spy_holdings); „2200963D“ (earnout) и нулевите тегла — вън. Чиста функция."""
    from src import preopen
    r = preopen.parse_spy_holdings(raw)
    out = [{"ticker": x["ticker"], "name": x["name"], "weight": x.get("weight")} for x in r.get("rows") or []
           if _US_T.fullmatch(str(x.get("ticker") or "")) and (x.get("weight") or 0) > 0]
    return r["as_of"], out


def _get(url: str, timeout: float = 25) -> bytes:
    import requests
    r = requests.get(url, timeout=timeout, headers=_UA)
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code}")
    return r.content


def fetch_fund(fund: str, get=None) -> dict:
    """Съставът на фонда → {"as_of", "rows"}; провал / непълен → {"error"}."""
    try:
        raw = (get or _get)(config.BIOTECH_FUNDS[fund])
        asof, rows = parse_arkg(raw.decode("utf-8", "replace")) if fund == "ARKG" else parse_xbi(raw)
        if len(rows) < config.BIOTECH_FUND_MIN_ROWS:
            return {"error": f"само {len(rows)} реда"}
        return {"as_of": asof, "rows": rows}
    except Exception as e:
        return {"error": str(e) if str(e).startswith("HTTP") else type(e).__name__}


def fetch_crl(today: dt.date, get=None) -> list[dict]:
    """
    28.12-б (т. 4): отказите на FDA от openFDA (transparency/crl) с писмо за последните BIOTECH_CRL_DAYS дни → [{"date", "company", "application", "file"}].
    Провал → вдига (build го пише като бележка). get(url) → байтове (за теста).
    """
    lo = (today - dt.timedelta(days=config.BIOTECH_CRL_DAYS)).strftime("%Y%m%d")
    url = f"{config.BIOTECH_CRL_URL}?search=letter_date:[{lo}+TO+{today.strftime('%Y%m%d')}]&limit=100"
    try:
        raw = (get or _get)(url)
    except RuntimeError as e:
        if "404" in str(e):                                                             # openFDA: „No matches found“ — 404 за празен резултат
            return []
        raise
    out = []
    for r in json.loads(raw).get("results") or []:
        m = re.match(r"(\d\d)/(\d\d)/(\d{4})", r.get("letter_date") or "")
        if not m or "COMPLETE RESPONSE" not in str(r.get("letter_type") or "").upper():
            continue
        out.append({"date": f"{m[3]}-{m[1]}-{m[2]}", "company": r.get("company_name") or "", "application": ", ".join(r.get("application_number") or []),
                    "file": r.get("file_name") or ""})
    return sorted(out, key=lambda x: x["date"])


def crl_rows(crls: list[dict], seen: set, matchers: list, rows: list[dict], now_iso: str) -> tuple[list[dict], list[dict], list[str]]:
    """
    28.12-б (т. 4): новите писма (не са в seen) → (нови редове „Отказ на FDA“ с източник openFDA, отбелязаните редове, дружествата без борсов тикър в нашата карта).
    Отказ, който вече е в новините за същото дружество (тикърът или името без тикър в САЩ — Hansa, Camurus), не става втори ред — редът от новините получава
    „официално: openFDA, писмо от ДД.ММ“ (една история — един ред). Писмо за дружество без тикър в картата и без ред в новините — само в бележката (Eagle — извън борсата). Чиста функция.
    """
    new, marked, lost = [], [], []
    by_t = {e.get("ticker"): e for e in rows if e.get("kind") == "crl" and e.get("ticker")}
    by_n = {name_key(e.get("name")): e for e in rows if e.get("kind") == "crl" and not e.get("ticker") and e.get("name")}
    for c in crls:
        if c["file"] in seen:
            continue
        hit = next(iter(_hits(c["company"], matchers)), None)
        tk = hit[1] if hit else None
        note = f"официално: openFDA, писмо от {c['date'][8:10]}.{c['date'][5:7]}"
        nk = next((k for k in by_n if k and name_key(c["company"]).startswith(k)), None)
        if (tk and tk in by_t) or (not tk and nk):
            e = by_t[tk] if tk else by_n[nk]
            e["official"] = note
            marked.append(e)
            continue
        if not tk:
            lost.append(c["company"])
            continue
        new.append({"kind": "crl", "label": LABELS["crl"], "dir": "провал", "text": LABELS["crl"], "ticker": tk, "name": c["company"], "partners": [],
                    "headline": f"FDA — писмо за отказ (complete response letter) от {c['date'][8:10]}.{c['date'][5:7]}.{c['date'][:4]}: {c['company']}"
                                + (f", {c['application']}" if c["application"] else ""),
                    "source": "openFDA", "published": now_iso, "first_published": now_iso, "link": None, "publishers": ["openFDA"], "move": None, "move_before": False,
                    "ai": False, "in_basket": False, "big": False, "no_us": False, "official": note, "all": [], "crl_file": c["file"]})
    return new, marked, lost


def _load(name: str) -> dict:
    p = config.DATA_DIR / name
    try:
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    except Exception as e:
        print(f"[biotech] {name}: {type(e).__name__}: {e}")
        return {}


def _save(name: str, obj: dict) -> None:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    (config.DATA_DIR / name).write_text(json.dumps(obj, ensure_ascii=False, indent=0), encoding="utf-8")


def refresh_funds(basket: dict, today: dt.date, fetch=None) -> dict:
    """Месечно: фонд, теглен този месец, не се тегли пак; паднал — старият му състав остава с датата и грешката. Мутира и връща basket."""
    funds, month = basket.setdefault("funds", {}), today.isoformat()[:7]
    for f in config.BIOTECH_FUNDS:
        old = funds.get(f) or {}
        if old.get("rows") and str(old.get("fetched"))[:7] == month:
            continue
        r = (fetch or fetch_fund)(f)
        if r.get("rows"):
            funds[f] = {"as_of": r["as_of"], "fetched": today.isoformat(), "rows": r["rows"]}
            basket["updated"] = today.isoformat()
        else:
            funds[f] = {**old, "error": r.get("error") or "празен отговор", "error_on": today.isoformat()}
    basket["schema"] = BASKET_SCHEMA
    return basket


_KEEP = re.compile(config.BIOTECH_KEEP_RE)
_AI = re.compile(config.BIOTECH_AI_RE)
_SERVICE = re.compile(config.BIOTECH_SERVICE_RE)


def profile_from(j: dict | None, today: str) -> dict | None:
    """Отговорът на Yahoo quoteSummary (assetProfile, price) → профилът: индустрия, собствен кандидат (израз от описанието), ИИ (израз), капитализация, цена, име, борса. Чиста функция."""
    j = j or {}
    if "quoteSummary" in j:
        j = ((j.get("quoteSummary") or {}).get("result") or [{}])[0] or {}
    ap, pr = j.get("assetProfile") or {}, j.get("price") or {}
    raw = lambda v: v.get("raw") if isinstance(v, dict) else v
    if not ap and not pr:
        return None
    s = ap.get("longBusinessSummary") or ""
    keep, ai, svc = _KEEP.search(s), _AI.search(s), _SERVICE.search(s)
    return {"industry": ap.get("industry"), "keep": keep.group(0) if keep else None, "ai": ai.group(0) if ai else None, "service": svc.group(0) if svc else None, "cap_usd": raw(pr.get("marketCap")) if pr.get("currency") in (None, "USD") else None,
            "price": raw(pr.get("regularMarketPrice")) if pr.get("currency") in (None, "USD") else None, "currency": pr.get("currency"), "exchange": pr.get("exchangeName"),
            "name": pr.get("longName") or pr.get("shortName"), "fetched": today}


def refresh_profiles(basket: dict, tickers: list[str], today: str, qs_fn=None, budget_sec: float | None = None) -> dict:
    """Профилите от Yahoo (индустрия, описание → собствен кандидат / ИИ, капитализация) → basket["profiles"]; опресняване на BIOTECH_PROFILE_MAX_DAYS дни; таван на времето;
    паднал тикър — старият запис остава. Мутира basket; → {"fetched", "failed", "left"}."""
    import time
    from concurrent.futures import ThreadPoolExecutor
    if qs_fn is None:
        from src import overnight
        qs_fn = lambda t: overnight.fetch_quote_summary(t, "assetProfile,price")
    prof = basket.setdefault("profiles", {})
    day = dt.date.fromisoformat(today)
    todo = [t for t in dict.fromkeys(tickers) if t and (not prof.get(t) or (day - dt.date.fromisoformat(prof[t].get("fetched") or "2000-01-01")).days > config.BIOTECH_PROFILE_MAX_DAYS)]
    stat = {"fetched": 0, "failed": [], "left": 0}
    t0, budget = time.time(), budget_sec if budget_sec is not None else config.BIOTECH_PROFILE_BUDGET_SEC

    def one(t):
        if time.time() - t0 > budget:
            return t, "left"
        try:
            return t, profile_from(qs_fn(t), today)
        except Exception:
            return t, None
    with ThreadPoolExecutor(max_workers=8) as ex:
        for t, p in ex.map(one, todo):
            if p == "left":
                stat["left"] += 1
            elif p:
                prof[t] = p
                stat["fetched"] += 1
            else:
                stat["failed"].append(t)
    return stat


def exclusion(p: dict | None) -> str | None:
    """Защо името не е в темата (по профила от Yahoo) → причина или None. Без профил → None (не изключваме на сляпо). Чиста функция."""
    if not p:
        return None
    ind = p.get("industry")
    if ind in config.BIOTECH_BIG_PHARMA_INDUSTRIES:
        return "голям фармацевт"
    if ind in config.BIOTECH_EXCLUDE_INDUSTRIES and not p.get("keep"):
        return f"индустрия в Yahoo: {ind}"
    if p.get("service") and not p.get("keep"):
        return f"услуги (описанието в Yahoo: „{p['service']}“)"
    return None


def outside(p: dict | None) -> str | None:
    """Име извън кошницата (от новините / SEC) — в темата само с индустрия от BIOTECH_ALLOWED_INDUSTRIES (Medtronic, Thermo, Boston Scientific — не). Чиста функция."""
    if not p:
        return "без профил от Yahoo"
    if p.get("industry") not in config.BIOTECH_ALLOWED_INDUSTRIES:
        return f"не е биотех (индустрия в Yahoo: {p.get('industry') or 'няма'})"
    return None


def size_cut(t: str, p: dict | None, price: float | None = None) -> str | None:
    """Под прага за размер → причина (в САЩ под $1; капитализация под BIOTECH_MIN_CAP_USD); без данни → None. Чиста функция."""
    p = p or {}
    if re.search(r"(?i)\bOTC\b|pink", str(p.get("exchange") or "")):                      # Zealand ZLDPF, Innovent IVBXF, Hansoh HNPHY (23.12) — извънборсови ADR
        return "извънборсов (OTC)"
    px = price if isinstance(price, (int, float)) else p.get("price")
    if isinstance(px, (int, float)) and px < config.BIOTECH_MIN_PRICE_US:
        return f"под ${config.BIOTECH_MIN_PRICE_US:g} (${px:.2f})"
    if isinstance(p.get("cap_usd"), (int, float)) and p["cap_usd"] < config.BIOTECH_MIN_CAP_USD:
        return f"капитализация ${p['cap_usd'] / 1e6:.0f} млн"
    return None


def nice_name(name: str | None) -> str:
    from src import robotics
    return robotics.nice_name(name)


def move_universe_entries(names: dict | None, basket_t: set, cut: list[dict]) -> list[dict]:
    """Имената от универса за движението до новина — без кошницата (тя е в move_matchers) и, при NEWS_QUALITY_STRICT, без изключените от темата
    (fixes-2812-б: „Agents abound: Anthropic conjectures and Lilly partners …“ мина с ANT +12.8% — ANT е вън от биотеха по индустрията). Чиста функция."""
    skip = set(basket_t) | ({c.get("ticker") for c in cut or []} if config.NEWS_QUALITY_STRICT else set())
    return [{"ticker": t, "name": n} for t, n in (names or {}).items() if t not in skip]


def members(basket: dict | None, names: dict | None = None) -> tuple[list[dict], list[dict]]:
    """
    Кошницата, слята по тикър: ([{ticker, name, src: ["ARKG", "XBI", "новини"], ai, industry}], [{ticker, name, src, reason}] — изключените с причината). names — {тикър: име}
    за показване. Чиста функция.
    """
    prof = (basket or {}).get("profiles") or {}
    out: dict[str, dict] = {}
    for f, d in ((basket or {}).get("funds") or {}).items():
        for r in d.get("rows") or []:
            m = out.setdefault(r["ticker"], {"ticker": r["ticker"], "name": (names or {}).get(r["ticker"]) or nice_name(r["name"]), "src": []})
            if f not in m["src"]:
                m["src"].append(f)
    for t, d in ((basket or {}).get("news_names") or {}).items():
        m = out.setdefault(t, {"ticker": t, "name": (names or {}).get(t) or d.get("name") or t, "src": []})
        m["src"].append("новини")
    keep, cut = [], []
    for t, m in sorted(out.items()):
        p = prof.get(t)
        why = exclusion(p) or size_cut(t, p)
        m = {**m, "ai": (p or {}).get("ai"), "industry": (p or {}).get("industry")}
        (cut if why else keep).append({**m, "reason": why} if why else m)
    return keep, cut


# ── новините ────────────────────────────────────────────────────────────────

_JUNK = re.compile(r"(?i)\bfree\b.{0,60}\b(?:white ?paper|e-?book|video|webinar|guide)\b|\(\$\d+ value\)|\bsuccess story\b|channel feed\b|^\"?how to\b|\bnews briefing\b|"
                   r"inducement grants?\b|\binvestor alert\b|class action|shareholder alert|\bto (?:present|participate) at\b|\bmarket cap\s*[–-]")


def is_junk(title: str | None, source: str | None = None) -> bool:
    """Не е новина: страница / реклама / автор („BioSpace“, „Max Gelman“, „Free … White Paper“, грантове, правни кантори) — и общите правила на news_aggregator. Чиста функция."""
    from src import news_aggregator as na
    t = (title or "").strip()
    if len(t.split()) < 4 or _JUNK.search(t):
        return True
    try:
        return bool(na.is_junk(t, source or ""))
    except Exception:
        return False


def _clean(title: str, source: str | None) -> str:
    t = re.sub(r"\s+", " ", title or "").strip()
    return t[:-len(f" - {source}")].strip() if source and t.endswith(f" - {source}") else t


def _rows(raw: bytes, source: str | None = None) -> list[dict]:
    import time
    import feedparser
    out = []
    for e in feedparser.parse(raw).entries:
        p = e.get("published_parsed") or e.get("updated_parsed")
        gs = (e.get("source") or {}).get("title")
        out.append({"title": _clean(e.get("title"), gs), "source": source or gs or "Google News", "published": time.strftime("%Y-%m-%dT%H:%MZ", p) if p else "",
                    "link": e.get("link"), **({"feed": True} if source else {})})
    return out


def fetch_google(key: str, day: dt.date, timeout: float = 25) -> list[dict]:
    """Google News за един ден (UTC) по заявката config.BIOTECH_GOOGLE_QUERIES[key]. Вдига при провал (HTTP 429 …)."""
    q = f"{config.BIOTECH_GOOGLE_QUERIES[key]} after:{day} before:{day + dt.timedelta(days=1)}"
    return _rows(_get(config.WATCH_FOREIGN_NEWS_URL.format(q=quote_plus(q)), timeout=timeout))


def fetch_feed(name: str, url: str, timeout: float = 25) -> list[dict]:
    return _rows(_get(url, timeout=timeout), name)


def collect(days: list[dt.date], google=None, feed=None, sleep=None, clock=None) -> tuple[list[dict], dict, list[str], dict | None]:
    """ПОСЛЕДОВАТЕЛНО (23.12: 40 заявки по 4 наведнъж → 429 на 17): фийдовете, после Google News по ден и заявка — с пауза и до два повторни опита.
    24.12.2026 (rec-2412, т. 2): общо до config.BIOTECH_NEWS_BUDGET_SEC за всички заявки (с паузите и повторните опити; таймаутът на заявката — не повече от оставащото);
    Google — от най-новия ден назад (таванът реже най-старото), редовете и грешките — в обичайния ред (без достигнат таван изходът е същият като до 24.12).
    → (редовете, {източник: грешка}, [дните с поне една заявка, която мина], None или {"done", "total", "budget_sec"} — таванът е достигнат: пуснати N от M заявки)."""
    import time
    clock, sleep = clock or time.monotonic, sleep or time.sleep
    budget, t0 = config.BIOTECH_NEWS_BUDGET_SEC, clock()
    left = lambda: budget - (clock() - t0)
    cap = lambda: max(1.0, min(config.BIOTECH_NEWS_REQUEST_TIMEOUT_SEC, left()))
    google = google or (lambda k, d: fetch_google(k, d, timeout=cap()))
    feed = feed or (lambda n, u: fetch_feed(n, u, timeout=cap()))
    keys = list(config.BIOTECH_GOOGLE_QUERIES)
    total, done, stop = len(config.BIOTECH_FEEDS) + len(days) * len(keys), 0, False
    rows, errs, ok_days, g_rows, g_errs = [], {}, set(), {}, {}
    for name, url in config.BIOTECH_FEEDS.items():
        if left() <= 0:
            stop = True
            break
        done += 1
        try:
            rows += feed(name, url)
        except Exception as e:
            errs[name] = str(e) if str(e).startswith("HTTP") else type(e).__name__
    for d in sorted(days, reverse=True):
        for key in keys:
            if stop or left() <= 0:
                stop = True
                break
            done += 1
            err = None
            for k, wait in enumerate((0,) + tuple(config.BIOTECH_GOOGLE_RETRY_SEC)):
                if wait:
                    if wait >= left():
                        break                                                    # повторният опит не се събира в тавана — грешката остава
                    sleep(wait)
                try:
                    g_rows[(d, key)] = [{**r, "query": key} for r in google(key, d)]
                    ok_days.add(d.isoformat())
                    err = None
                    break
                except Exception as e:
                    err = str(e) if str(e).startswith("HTTP") else type(e).__name__
            if err:
                g_errs[(d, key)] = err
            if left() > config.BIOTECH_GOOGLE_PAUSE_SEC:
                sleep(config.BIOTECH_GOOGLE_PAUSE_SEC)
        if stop:
            break
    for d in days:
        for key in keys:
            rows += g_rows.get((d, key), [])
            if (d, key) in g_errs:
                errs[f"Google News {key} {d:%d.%m}"] = g_errs[(d, key)]
    partial = {"done": done, "total": total, "budget_sec": int(budget)} if done < total else None
    if partial:
        print(f"[biotech] новините — таванът от {budget:g} s: пуснати {done} от {total} заявки")
    return rows, errs, sorted(ok_days), partial


def _uniq(items: list[dict]) -> list[dict]:
    seen, out = set(), []
    for r in items:
        k = re.sub(r"\W+", "", (r.get("title") or "").lower())[:90]
        if k and k not in seen:
            seen.add(k)
            out.append(r)
    return out


# ── събитията (В2) ──────────────────────────────────────────────────────────

_TRIALW = r"(?:\s+\S+){0,3}?\s+(?:trials?|stud(?:y|ies)|tests?|data|readouts?|results?|program)\b"       # „late-stage cancer“ — стадий на болестта, не фаза
# 28.12-б (т. 2): фазата — само с номер в заглавието; „mid-stage“ / „late-stage“ / „pivotal“ без номер → „резултат от изпитване“ (BioAge, Alkermes — номерът не се измисля)
_PH3 = r"\b(?:phase|ph\.)\s*(?:3|III|2/3|II/III|2b/3|IIb/III)\b"
_PH2 = r"\b(?:phase|ph\.)\s*(?:2|II|2a|2b|IIa|IIb|1/2|I/II|1b/2)\b(?!\s*/\s*(?:3|III))"
_TRIAL = (r"\b(?:trials?|stud(?:y|ies)|endpoints?|goals?|readouts?|read-?out|top-?line|mid-?stage|late-?stage|mid-phase|pivotal|registrational|interim|cohorts?)\b")
_PH1 = (r"\b(?:phase|ph\.)\s*(?:1|I|1a|1b|Ia|Ib)\b(?!\s*/)|\bfirst[- ]in[- ]human\b|\bpre-?clinical\b|\bIND (?:clearance|cleared|application)\b|\bclears? (?:the )?IND\b|"
        r"\bearly[- ]stage" + _TRIALW)
_RESULT = r"\b(?:results?|data|readouts?|read-?out|top-?line|endpoints?|met|meets|miss(?:es|ed)?|fail(?:s|ed|ure)?|succeed(?:s|ed)?|success(?:ful)?|positive|negative|hits?|outcome|efficacy|response|stumbles?|beats?|matches|win|flop)\b"
# бъдеще / начало на изпитване / назначение — не е резултат („Ahead Of Bel-Sar Phase 3 Readout“, „to present … Phase 3 data“, „Announce Phase 2 … Trial Evaluating“)
_NOT_RESULT = (r"\bahead of\b|\bto (?:present|report|share|read out)\b|\bwill (?:present|report|share|read out)\b|\bupcoming\b|\bexpected\b|\bnames\b|\bappoints?\b|"
               r"\bexpects?\b|\bdelay(?:s|ed)?\b|\bpostpone\w*|"                                # 28.12-б: „Expects Topline Results … in Summer 2027“, „Delays Topline Data“
               r"\btrial evaluating\b|\bpending\b|\baims? (?:to|for)\b|\btargets? 20\d\d\b|\b(?:initiat\w+|begins?|starts?|launch(?:es)?|doses?|dosed|enrolls?|completes? enrollment)\b.{0,30}\b(?:trial|study|patient)\b|\bplans? to\b")
# смесен резултат — посоката не е ясна („meets primary endpoint in one of two … trials“, „data are uneven“)
_MIXED = (r"\bone of (?:two|2|three|3)\b|\bmixed\b|\buneven\b|\bpartial(?:ly)?\b|\bsome\b.{0,20}\bnot\b|"
          # 28.12-б (т. 1): „misses … co-primary / dual“, „one co-primary“, „misses …, continues“ — смесен (не успех, не провал); „meets both co-primary endpoints“ — успех
          r"\b(?:co-?primary|dual(?: primary)?)\b.{0,60}\b(?:miss\w*|fail\w*|not)\b|\b(?:miss\w*|fail\w*|not met)\b.{0,60}\b(?:co-?primary|dual)\b|\bone (?:co-?primary|of the (?:co-?primary|dual))\b|"
          r"\b(?:miss(?:es|ed)?|fail(?:s|ed)?)\b.{0,80}\bcontinu(?:e|es|ing)\b")
# fixes-2812 (т. 7): „Primary Endpoint Not Met“ (MediciNova, 23.12) — провал; до 24.12 „met“ го правеше успех
_OK = r"\b(?:(?<!not )(?<!n['’]t )met|meets|meeting|hits?|achiev(?:es|ed)|succeed(?:s|ed)|success(?:ful)?|positive|beats?|wins?|statistically significant|superior(?:ity)?|matches|improve[sd]?)\b"
_FAIL = (r"\b(?:fail(?:s|ed|ure)?|miss(?:es|ed)?|(?:was |were )?not met|did(?:n['’]t| not) (?:meet|hit|achieve|show)|does(?:n['’]t| not) (?:meet|hit)|not (?:statistically )?significant|no (?:significant )?(?:benefit|difference)|"
         r"flops?|stumbles?|negative|futility|disappoint\w*|falls? short|scrap\w*|halt(?:s|ed)? for)\b")
_CRL = (r"\bcomplete response letter\b|\bCRL\b|\bFDA (?:rejects?|rejection|knocks? back|declines|turns down|spurns|refuses)\b|\brejected by (?:the )?FDA\b|\bFDA(?:['’]s)? rejection\b|"
        r"\bhalts?\b.{0,30}\bapproval\b|\bapproval\b.{0,20}\b(?:denied|blocked)\b|\bknocks? back\b")
_APPROVE = (r"\bFDA (?:approves|approved|approval|nod|green[- ]?lights?|OKs?|signs off)\b|\b(?:wins?|scores?|gets?|grants?|receives?|secures?|earns?|lands?)\b.{0,40}\bapproval\b|"
            r"\bapproved by (?:the )?FDA\b|\b(?:EC|European Commission|EMA|CHMP|MHRA|NMPA|Health Canada) (?:approves|approval|backs|recommends|nod|positive opinion)\b|"
            r"\bFDA approves\b|\bapproval for\b")
_NOT_APPROVE = (r"\b(?:seek(?:s|ing)?|push(?:es|ing)? for|plans?|hopes?|eyes|could|may|would|path to|ahead of|race for|pursu\w+|bid for|delay\w*|road to|awaits?|pending|"
                r"under review|toward|towards|chasing|new chance at|another shot at|second chance)\b.{0,45}\bapproval\b|\bIND\b|\bto proceed\b|\bgo-ahead to (?:test|start)\b|"
                r"\bapproval\b.{0,15}\b(?:on hold|delayed|in limbo|stalled|uncertain)\b|\bclinical trial (?:application|approval)\b|\btrial approval\b|\bapproval to (?:begin|start|initiate|test|run|proceed)\b|\brival\b|\bcompetitor\b")             # „approves rival Gilead’s …“ — одобрението е на конкурента
# fixes-2812 (т. 7, 24.12.2026): FDA ПРИЕ заявлението за преглед ≠ дружеството го ПОДАДЕ („Compass’ … to get speedy FDA review“, „FDA begins review of Merck, Moderna vaccine“ — 23.12:
# и двете бяха „Заявление до FDA“, както „Disc Medicine Resubmits FDA Application“)
_ACCEPT = (r"\bFDA (?:accepts?|accepted|acknowledges)\b|\baccept(?:s|ed|ance)?\b.{0,40}\b(?:application|NDA|BLA|sNDA|sBLA|MAA|filing|submission)\b.{0,30}\b(?:FDA|review)?|"
           r"\b(?:FDA|EMA) (?:begins?|starts?|opens?) (?:its )?review\b|\b(?:speedy|priority|expedited|accelerated) (?:FDA )?review\b|\bgrants? priority review\b|\bto get\b.{0,40}\bFDA review\b|"
           r"\bunder (?:FDA|priority) review\b|\bPDUFA (?:date|goal date)\b.{0,20}\b(?:set|assigned)\b")
_FILING = (r"\b(?:NDA|BLA|MAA|sNDA|sBLA|new drug application|biologics license application|marketing authori[sz]ation application)\b|\bpriority review\b|\bPDUFA\b|"
           r"\bFDA (?:accepts?|begins? review|review)\b|\bspeedy FDA review\b|\bfil(?:e|es|ed|ing) for (?:FDA )?approval\b|\b(?:US|U\.S\.|FDA|regulatory) (?:filing|submission)\b|"
           r"\bsubmit(?:s|ted)?\b.{0,30}\b(?:to|with) (?:the )?FDA\b|\bseek(?:s|ing)? (?:FDA |accelerated )?approval\b|\brolling submission\b|\bresubmi\w+\b|"
           r"\bnew chance at (?:FDA )?approval\b")
# fixes-2812 (т. 7): реакция на данни без думата „trial“ — резултат от изпитване, посоката — неясна (ходът на акцията не е изходът на изпитването)
_TRIAL_REACT = (r"\b(?:stock|shares)\b.{0,25}\b(?:falls?|fell|drops?|dropped|jumps?|soars?|surges?|plunges?|sinks?|rises?|climbs?|slides?|tumbles?)\b.{0,15}\b(?:on|after)\b.{0,40}"
                r"\b(?:result|data|readout|(?:trial|study|phase \S+) results)\b(?!.{0,30}\b(?:earnings|quarter|revenue|sales|guidance)\b)|\b(?:safety|efficacy) (?:debate|concerns?|questions?|signal)\b.{0,40}\b(?:data|results?)\b|\bovershadows?\b.{0,30}\bdata\b")
_HOLD = (r"\bclinical hold\b|\bpartial hold\b|\b(?:halts?|halted|pauses?|paused|suspends?|suspended|stops?|stopped)\b.{0,40}\b(?:enrollment|enrolment|dosing|trials?|study|studies)\b|"
         r"\b(?:trial|study|enrollment|dosing)\b.{0,20}\b(?:halted|paused|suspended|stopped|on hold)\b")
_NOT_HOLD = r"\bfor efficacy\b|\bearly success\b|\boverwhelming efficacy\b"         # „stopped a trial early for efficacy“ — успех, не спиране
_STOP = (r"\bdiscontinu(?:es|ed|ing)\b.{0,40}\b(?:trial|study|program|development|candidate|drug)\b|"
         r"\b(?:axes|scraps|abandons?|cuts|drops|shelves|culls|ditches)\b.{0,50}\b(?:program|programme|drug|asset|bispecifics?|candidate|ADC|therapy|trial|study|bet)\b")
_NOT_STOP = r"\b(?:cuts?|drops?)\b.{0,40}\b(?:risk|rates?|deaths?|progression|weight|levels?|LDL|cholesterol|seizures?|symptoms?|sleepiness|pain|relapses?|prices?|costs?|jobs|staff|workforce)\b"
_DEAL_OFF = r"\b(?:ends?|terminat\w+|walks? away|calls? off|scraps?|abandons?|returns? (?:the )?rights|exits?|withdraws? from|withdrawal from|pulls? out of)\b"   # сделката пада (т. 2: Ionis „withdraws from Wainua pact“)
# слух / мнение за сделка — не е сделка („The market no longer believes AbbVie will acquire it“, „Analysts Weigh … Deal“)
_NOT_DEAL = (r"\b(?:drug|product|marketing|manufacturing|import|provisional|business) licen[cs]e\b|\blicen[cs]e application\b|"     # разрешително, не сделка
             r"\bbuys? \$[\d.,]+\s*\w*\s+(?:of|worth)\b|\b(?:stake|shares) in\b|\bbuys? (?:shares|a stake|stake)\b")              # дял, не придобиване („buys $10m of ProKidney“)
_DEAL_MAYBE = r"\b(?:hopes?|believes?|speculat\w*|rumou?r\w*|reportedly|could|may|might|in talks|talks?|consider\w*|explor\w*|weigh\w*|interest(?:ed)? in|would|eyes|eyeing|no longer)\b"   # т. 2: „Takeover Talk“
_LAUNCH = r"\b(?:launch(?:es|ed)?|rolls? out|commercially available|now available)\b.{0,40}\b(?:in the US|in the U\.S\.|drug|therapy|treatment|medicine)\b"
_DEAL = (r"\b(?:acquir(?:e|es|ed|ing)|acquisition|to buy|buys|buyout|picks? up|snaps? up|snags?|nabs?|takeover|merger|merge|tender offer|licens(?:e|es|ed|ing)|in-licens\w*|option to acquire|collaboration|pact|"
         r"rights (?:deal|to)|upfront)\b|\$[\d.,]+\s*(?:[MB]|bn|million|billion)\b.{0,30}\bdeal\b|\bdeal\b.{0,30}\$[\d.,]+")
_OFFER = (r"\b(?:public offering|proposed offering|underwritten offering|registered direct|direct offering|at[- ]the[- ]market|ATM program|private placement|PIPE|"
          r"shelf registration|S-3 shelf|upsized|prices? .{0,30}offering|raises? \$[\d.,]+\s*(?:[MB]|bn|million|billion)|\$[\d.,]+\s*(?:[MB]|million|billion) (?:financing|raise|offering)|"
          r"equity financing|registered offering)\b")
_SKIP = (r"^(?:Opinion|Analysis|Commentary|Podcast|Webinar|Watch|Video|Editorial|Readout|Key facts)\b|\b(?:top|best)\s+\d+\b|^\d+\s|\bstories of\b|\bmost (?:read|impactful|anticipated)\b|"
         r"\b(?:year in review|to watch|stocks to (?:buy|watch)|recap|roundup|round-up|week in review|this week|deadlines|weekly|buzz|digest|newsletter|pulse|"
         r"undervalued|overvalued|valuation|investment case|price target|stock forecast|spotlight|in focus)\b|\bin 20\d\d\b.{0,10}$|\bvs\.?\b|\bversus\b|\bwhich\b|\bwhy\b|\?")

# видимият списък (В6): без класации, мнения за оценката и страници с котировки — те не са новина за темата
_LIST_SKIP = (r"^(?:Opinion|Analysis|Commentary|Podcast|Webinar|Video|Editorial|Readout|Key facts|Which|Is|Are|Should|Could)\b|^\d+\s|\b(?:top|best)\s+\d+\b|\bin focus\b|\bstock forecast\b|\b(?:under|over)valued\b|\bvaluation\b|\binvestment case\b|\bprice target\b|"
              r"\bstocks to (?:buy|watch)\b|\bshare news\b|\blatest updates\b|\bstrategist\b|\bETF\b")

_BIO_WORDS = re.compile(r"(?<![\w-])(?:" + "|".join(re.escape(w).replace(r"\ ", r"[\s-]+") for w in sorted(config.BIOTECH_WORDS, key=len, reverse=True)) + r")s?(?![\w])", re.I)   # fixes-2812 (т. 4)

LABELS = {"approval": "Одобрение", "crl": "Отказ на FDA", "hold": "Спряно изпитване", "stop": "Спряна програма", "phase3": "Фаза 3", "filing": "Заявление до FDA",
          "accepted": "FDA прие заявлението за преглед",
          "phase2": "Фаза 2", "launch": "Пускане на пазара", "deal": "Придобиване / лиценз", "offering": "Емисия на акции", "early": "Ранна фаза", "trial": "Изпитване"}
# 28.12-б (т. 3): решенията на FDA → резултатите → заявленията → сделките → емисиите
ORDER = ["approval", "crl", "phase3", "phase2", "trial", "early", "hold", "stop", "accepted", "filing", "launch", "deal", "offering"]
RESULT_KINDS = ("phase3", "phase2", "early", "trial")


_KIND_RX = {"crl": _CRL, "approval": _APPROVE, "hold": _HOLD, "stop": _STOP, "phase3": _PH3, "accepted": _ACCEPT, "filing": _FILING, "phase2": _PH2, "launch": _LAUNCH, "deal": _DEAL,
            "offering": _OFFER, "early": _PH1, "trial": _TRIAL}


def _dir(rx) -> str | None:
    """Посоката на резултата: смесен (т. 1) → провал → успех; и двете / нищо → None."""
    if rx(_MIXED):
        return "смесен"
    fail, ok = rx(_FAIL), rx(_OK)
    return "провал" if fail and not ok else "успех" if ok and not fail else None


def result_text(kind: str, d: str | None, pivotal: bool = False) -> str:
    """„Фаза 3 — успех“, „Фаза 3 — смесен резултат“, „резултат от фаза 3“; изпитване без номер — винаги „резултат от изпитване“ (т. 2). Чиста функция."""
    if kind == "trial":
        return "резултат от изпитване"
    if pivotal:                                                                      # 02.01.2027 (т. 1): „Решаващо изпитване — успех“ (Moderna mRNA-3927, 24.12)
        lab = config.BIOTECH_PIVOTAL_LABEL
        return f"{lab} — {'смесен резултат' if d == 'смесен' else d}" if d else "резултат от решаващо изпитване"
    n = {"phase3": "фаза 3", "phase2": "фаза 2", "early": "ранна фаза"}[kind]
    return f"{LABELS[kind]} — {'смесен резултат' if d == 'смесен' else d}" if d else f"резултат от {n}"


def region(title: str | None) -> str | None:
    """т. 23: регулаторът / държавата в заглавието без FDA → „Япония“, „ЕС“, …; FDA или нищо → None. Чиста функция."""
    t = title or ""
    if re.search(r"\bFDA\b|\bU\.?S\.? approval\b", t):
        return None
    return next((lab for rx, lab in config.BIOTECH_REGIONS if re.search(rx, t)), None)


def not_event(title: str | None) -> str | None:
    """т. 37 / 3: обратно изкупуване / „актуализация“ без решение / действие на анализатор без събитие след него — не е новина за темата → причината или None
    (новините в биотеха и роботиката). Чиста функция."""
    t = title or ""
    if re.search(config.NEWS_ANALYST_RE, t, re.I) and not classify(t):
        return "действие на анализатор (оценка, целева цена) — не е новина за компанията"
    if re.search(config.NEWS_BUYBACK_RE, t, re.I):
        return "обратно изкупуване на акции — не е събитие"
    if re.search(config.NEWS_UPDATE_RE, t, re.I) and not classify(t) and _classify(re.sub(r"\s+", " ", t).strip()):
        return "актуализация за заявление / сделка — не е самото действие"
    return None


def device(title: str | None) -> str | None:
    """т. 22: медицинско изделие (стент, имплант, 510(k), PMA …) — вън от темата → причината или None. Чиста функция."""
    return "медицинско изделие — вън от темата" if re.search(config.BIOTECH_DEVICE_RE, title or "", re.I) else None


def classify(title: str | None) -> dict | None:
    """
    Заглавието → {"kind", "label", "dir": "успех" | "провал" | None, "text"} или None (не е събитие). Ред на проверката: обзор / мнение / въпрос → None; отказ → одобрение
    (без „seeks / plans … approval“, IND) → спряно → фаза 3 → заявление → фаза 2 → пускане → сделка → емисия → ранна фаза (с резултат). Посоката на фазите — първо провалът
    („did not meet“ съдържа „meet“), после успехът; и двете → неясно. Чиста функция.
    """
    t = re.sub(r"\s+", " ", title or "").strip()
    if not t or re.search(_SKIP, t, re.I):
        return None
    if re.search(config.NEWS_OPINION_RE, t, re.I) or re.search(config.NEWS_BUYBACK_RE, t, re.I):
        return None                                                                  # 02.01.2027 (т. 37 / 3 / 30): оценка, прогноза, колонка, класация, изкупуване — без етикет
    an = re.search(config.NEWS_ANALYST_RE, t, re.I)
    if an:                                                                           # т. 3: действието на анализатора — вън; събитието до него — остава (факт, т. 27г):
        m = re.search(config.NEWS_ANALYST_AFTER_RE, t[an.end():], re.I)              # „… upgrades after depression trial win“ (XENE), „Wins Saudi Approval … as
        before = re.sub(r"\s+(?:as|while|and)\s+[^,;:]*$", "", t[:an.start()]).strip(" ,;:-–")   # H.C. Wainwright Reiterates Buy“
        return next((r for part in ([before] if len(before) >= 8 else []) + ([m.group(1)] if m else []) for r in [_classify(part)] if r), None)
    r = _classify(t)
    if r and r["kind"] in ("filing", "accepted", "deal", "launch") and re.search(config.NEWS_UPDATE_RE, t, re.I):
        return None                                                                  # т. 37: „актуализация“ за заявление / сделка — не е самото действие (Savara, 31.12)
    return r


def _classify(t: str) -> dict | None:
    """classify без проверките на т. 37 (оценка / колонка / изкупуване / актуализация) — редът на събитията. t — нормализираното заглавие. Чиста функция."""
    rx = lambda p: re.search(p, t, re.I)
    reg = region(t)

    def phase(kind, n):
        if not rx(_RESULT) or rx(_NOT_RESULT):
            return None
        d = _dir(rx)
        return {"kind": kind, "label": LABELS[kind], "dir": d, "text": result_text(kind, d)}
    if rx(_CRL):
        return {"kind": "crl", "label": LABELS["crl"], "dir": "провал", "text": LABELS["crl"]}
    if rx(_APPROVE) and not rx(_NOT_APPROVE) and not rx(config.BIOTECH_REVIEW_NOT_APPROVAL_RE) and not rx(config.BIOTECH_NOT_DRUG_APPROVAL_RE):
        lab = LABELS["approval"] + (f" ({reg})" if reg else "")                          # т. 23: „Одобрение (Япония)“
        return {"kind": "approval", "label": lab, "dir": "успех", "text": lab, **({"region": reg} if reg else {})}
    if rx(_HOLD) and not rx(_NOT_HOLD):
        return {"kind": "hold", "label": LABELS["hold"], "dir": "провал", "text": LABELS["hold"]}
    if rx(_STOP) and not rx(_NOT_STOP):
        return {"kind": "stop", "label": LABELS["stop"], "dir": "провал", "text": LABELS["stop"]}
    if rx(_PH3):
        r = phase("phase3", 3)
        if r:
            return r
    if rx(config.BIOTECH_PIVOTAL_RE) and not rx(_PH2) and not rx(_PH1) and rx(_RESULT) and not rx(_NOT_RESULT):   # т. 1: решаващо изпитване без номер
        d = _dir(rx)
        return {"kind": "phase3", "label": config.BIOTECH_PIVOTAL_LABEL, "dir": d, "text": result_text("phase3", d, pivotal=True), "pivotal": True}
    if config.BIOTECH_ACCEPT_KIND and rx(_ACCEPT) and not rx(r"\bresubmi\w+|\bsubmit(?:s|ted)?\b|\bfil(?:es|ed|ing)\b|\bplans?\b"):
        return {"kind": "accepted", "label": LABELS["accepted"], "dir": None, "text": LABELS["accepted"]}
    if rx(_FILING) and not rx(config.BIOTECH_INTENT_RE):                             # т. 30: „Eyes … BLA“ — намерение, не заявление
        fr = reg if reg and not rx(r"\bFDA\b|\b(?:NDA|BLA|sNDA|sBLA)\b") else None          # т. 23: „MAA“ в Обединеното кралство ≠ FDA (Savara)
        lab = f"Заявление ({fr})" if fr else LABELS["filing"]
        return {"kind": "filing", "label": lab, "dir": None, "text": lab, **({"region": fr} if fr else {})}
    if rx(_PH2):
        r = phase("phase2", 2)
        if r:
            return r
    # 28.12-б (т. 2): изпитване без номер на фаза — с дума за резултат и ясен изход / „topline“ („BioAge meets cardio endpoint“, „Misses Goal“, „mid-stage … win“)
    if rx(_TRIAL) and rx(_RESULT) and not rx(_NOT_RESULT) and not rx(_PH1) and (_dir(rx) or rx(r"\btop-?line\b|\breadouts?\b|\bread-?out\b")):
        d = _dir(rx)
        return {"kind": "trial", "label": LABELS["trial"], "dir": d, "text": result_text("trial", d)}
    if config.BIOTECH_ALL_CLAUSES and rx(_TRIAL_REACT) and not rx(_NOT_RESULT):          # fixes-2812 (т. 7): „MediciNova’s stock falls on ALS result“, „Safety debate overshadows Cullinan data“
        return {"kind": "trial", "label": LABELS["trial"], "dir": None, "text": result_text("trial", None)}
    if rx(_LAUNCH):
        return {"kind": "launch", "label": LABELS["launch"], "dir": None, "text": LABELS["launch"]}
    if rx(_DEAL) and not rx(_DEAL_MAYBE) and not rx(_NOT_DEAL):
        off = rx(_DEAL_OFF)
        if off:                                                                      # 02.01.2027 (т. 2): краят на партньорство не е придобиване (Ionis / Wainua)
            return {"kind": "deal", "label": config.BIOTECH_DEAL_OFF_LABEL, "dir": "прекратено", "text": config.BIOTECH_DEAL_OFF_LABEL}
        return {"kind": "deal", "label": LABELS["deal"], "dir": None, "text": LABELS["deal"]}
    if rx(_OFFER):
        return {"kind": "offering", "label": LABELS["offering"], "dir": None, "text": LABELS["offering"] + " (разводняване)"}
    if rx(_PH1) and rx(_RESULT) and not rx(_NOT_RESULT):
        d = _dir(rx)
        return {"kind": "early", "label": LABELS["early"], "dir": d, "text": result_text("early", d)}
    return None


_MONTHS = {m: i for i, ms in enumerate([("jan", "january"), ("feb", "february"), ("mar", "march"), ("apr", "april"), ("may",), ("jun", "june"), ("jul", "july"),
                                         ("aug", "august"), ("sep", "sept", "september"), ("oct", "october"), ("nov", "november"), ("dec", "december")], 1) for m in ms}
_PDUFA = re.compile(r"(?i)\b(?:PDUFA|target action|FDA decision|action date)\b[^.;]{0,40}?\b(" + "|".join(sorted(_MONTHS, key=len, reverse=True)) + r")\.?\s+(\d{1,2})(?:st|nd|rd|th)?(?:,?\s+(20\d\d))?\b")


def fda_date(title: str | None, today: dt.date) -> str | None:
    """В3: дата за решение на FDA в заглавието („PDUFA date of March 15, 2027“) → ISO; без година — най-близката бъдеща; минала → None. Чиста функция."""
    m = _PDUFA.search(title or "")
    if not m:
        return None
    mon, day = _MONTHS[m[1].lower()], int(m[2])
    try:
        y = int(m[3]) if m[3] else today.year
        d = dt.date(y, mon, day)
        if not m[3] and d < today:
            d = dt.date(y + 1, mon, day)
    except ValueError:
        return None
    return d.isoformat() if d >= today else None


def big_matchers() -> list:
    """Големите фармацевти като думи в заглавието → [(име, regex)]. Чиста функция."""
    return [(n, re.compile(r"(?<![\w&])" + re.escape(n) + r"(?:['’]s)?(?![\w&])")) for n in sorted(config.BIOTECH_BIG_PHARMA, key=len, reverse=True)]


# заглавията с главни букви: „Protara Announces“, „Xenon Pharma:“, „FDA Accepts Clene’s“ — съседната дума не е друго име (news_aggregator._foreign_neighbor)
_BIO_NEUTRAL = re.compile(r"[A-Z][a-z]+(?:s|ed)|Pharma|Bio|Biotech|Biopharma|Inc|Corp|Ltd|AG|SA|NV|PLC|AB|ASA|To|And|As|After|On|In|Of|For|With|From|By|At|The|A|An|"
                          r"Win|Get|Hit|Cut|Up|Down|Will|May|Could|FDA|EMA|CEO|CFO|COO|ADC|NDA|BLA|Phase|Trial|Data|Deal|Stock|Plan|Raise|Price|Close|Complete|Report|Announce")


def _foreign(title: str, a: int, b: int) -> bool:
    from src import news_aggregator as na
    before = re.search(r"([A-Z][\w.&'’-]*)\s+$", title[:a])
    poss = re.match(r"(?:'s|’s)", title[b:])
    after = None if poss else re.match(r"\s+([A-Z][\w.&'’-]*)", title[b:])
    own = lambda m: bool(m) and (w := re.sub(r"['’]s$", "", m.group(1).rstrip(".:,"))).upper() not in na._NEUTRAL_NEIGHBOR and not _BIO_NEUTRAL.fullmatch(w)   # „Arrowhead Pharma's“
    return own(before) or own(after)


# 02.01.2027 (news-0201, т. 36): след частичното име — дума, която прави името на ДРУГА компания („Prestige Biopharma“ ≠ Prestige Consumer Healthcare, PBH)
_CORP_NEXT = re.compile(r"(?:\s+(?:Bio(?:pharma|Pharma|tech|sciences|logics|therapeutics)?|Pharma(?:ceuticals?)?|Therapeutics|Medical|MedTech|Health(?:care)?|Oncology|Genetics|Genomics|"
                        r"Sciences|Labs?|Vaccines|Diagnostics|Medicines|Biologics|Life\s+Sciences))+\b")
_LISTED: dict = {}      # {тикър: името на записа} — от build (кошницата, универсът, SEC); сверката на цялото име (т. 36)


def _other_company(title: str, m, t: str) -> bool:
    """т. 36: частичното име с корпоративна дума след него е друго дружество, ако цялото име не съвпада с името на записа (company_tickers.name_match). Без името — не се знае."""
    nm = _LISTED.get(t)
    nx = _CORP_NEXT.match(title, m.end("part"))
    if not nm or not nx:
        return False
    from src import company_tickers as ct
    return not ct.name_match(m.group("part") + nx.group(0), nm, industry="Healthcare")


def _hits(title: str, matchers: list) -> list[tuple[int, str, str]]:
    """Като news_aggregator.priority_hits, но с _foreign (главните букви в заглавията) и с мястото и думата на попадението → [(позиция, тикър, текст)]."""
    out = []
    for t, rx in matchers or []:
        for m in rx.finditer(title or ""):
            if m.groupdict().get("part") and (_foreign(title, m.start("part"), m.end("part")) or _other_company(title, m, t)):
                continue
            if m.start() and title[m.start() - 1] in "-‐–/":                               # „Launch-Ready“ ≠ Ready Capital (23.12)
                continue
            out.append((m.start(), t, m.group(0)))
            break
    return out


_EXSYM = re.compile(r"\((?:NASDAQ|Nasdaq|NYSE(?: American)?|NYSEAMERICAN|AMEX)\s*:\s*([A-Z]{1,5})\)|\$([A-Z]{2,5})\b|^([A-Z]{2,5}):\s|\(([A-Z]{2,5})\)")


def mentions(title: str, matchers: list, big: list | None = None, prefer: set | None = None, strong: set | None = None) -> list[tuple[int, str, bool, bool]]:
    """
    Дружествата в заглавието с мястото им → [(позиция, тикър или името на големия фармацевт, голям ли е, сигурно ли е)], по реда на поява. Сигурно — кошницата, универсът
    (strong; по подразбиране prefer), тикър с борса / „$“ и големите фармацевти; останалото е от картата на SEC („In Focus“ → Focus Universal, „Option to Acquire“ → Option Care
    — 23.12). Две на едно място („Compass’“ — CMPS от кошницата и CMPX от SEC) → предпочетеното (prefer — кошницата). Чиста функция.
    """
    strong = prefer if strong is None else strong
    from src import news_aggregator as na
    t = title or ""
    out: dict = {}
    for n, rx in big or []:
        m = rx.search(t)
        if m and not any(m.start() >= a and m.end() <= a + len(k) for a, k, _, _ in out.values()):
            out[n] = (m.start(), n, True, True)
    big_t = {config.BIOTECH_BIG_PHARMA.get(n) for n in out} - {None}
    for m in _EXSYM.finditer(t):
        s = m.group(1) or m.group(2) or m.group(3) or m.group(4)
        if s not in big_t:
            out.setdefault(s, (m.start(), s, False, True))
    for pos, tk, txt in _hits(t, matchers):
        if tk in big_t:
            continue
        if txt == tk and not (len(tk) >= 4 and tk in (prefer or set())) and not re.match(r"\s*(?:stock|shares)\b", t[pos + len(txt):], re.I):
            continue                                                                    # голият тикър като дума: „RNA therapy“ ≠ RNA ($146 млн, 23.12); „ANNX Stock Falls“ — да
        if tk not in (strong or set()) and txt[:1].islower():
            continue                                                                    # картата на SEC без значение на регистъра: „shares gain“ ≠ Gain Therapeutics (23.12)
        out.setdefault(tk, (pos, tk, False, tk in (strong or set())))
    by_pos: dict = {}
    for x in sorted(out.values(), key=lambda x: (x[0], x[1] not in (prefer or set()), x[1])):
        by_pos.setdefault(x[0], x)
    return sorted(by_pos.values())


def subject(title: str, kind: str, ms: list) -> tuple[str | None, list[str]]:
    """
    Чие е събитието → (тикър | None, партньорите — големите фармацевти). Сделка — първото дружество, което не е голям фармацевт (целта / биотехът); иначе — подлогът:
    най-близкото дружество ПРЕДИ ключовата дума, а без такова — първото след нея; голям фармацевт като подлог → None („Gilead scores … approval“, „GSK suspends …“,
    „AstraZeneca buys Rhythm, Novo wins FDA approval“ — одобрението е на Novo). Чиста функция.
    """
    if any(x[3] and not x[2] for x in ms):                                              # има сигурно дружество (не голям фармацевт) — картата на SEC не се гледа
        ms = [x for x in ms if x[3]]
    if kind == "deal":                                                                  # купувачът / партньорът — първият голям в клаузата („…, BMS’ stroke failure“ — не)
        return next((x[1] for x in ms if not x[2]), None), [x[1] for x in ms if x[2]][:1]
    m = re.search(_KIND_RX[kind], title or "", re.I)
    pos = m.start() if m else len(title or "")
    before = [x for x in ms if x[0] < pos]
    subj = before[-1] if before else next(iter(x for x in ms if x[0] >= pos), None)
    t = title or ""
    near = lambda a, b: re.fullmatch(r"\s*(?:,|&|and|-|/|–)\s*", t[a:b]) is not None
    def end(x):                                                                         # краят на името в заглавието (с една следваща дума с главна буква)
        m = re.match(r"[\w&'’.-]+(?:\s+[A-Z][\w&'’.-]+)?", t[x[0]:])
        return x[0] + (len(x[1]) if x[2] else len(m.group(0)) if m else 1)
    if subj and subj[2]:                                                                # „FDA begins review of Merck, Moderna vaccine“ — партньорът до големия
        mate = next((x for x in ms if not x[2] and (near(end(subj), x[0]) or near(end(x), subj[0]))), None)
        if mate:
            return mate[1], [subj[1]]
    if not subj or subj[2]:
        return None, []
    # извън сделка — партньор само големият фармацевт ДО подлога („Merck, Moderna“, „MSD, Moderna“, „Merck-Moderna“); иначе е конкурент („chasing AstraZeneca“)
    partners = [n for p0, n, b, _ in ms if b and (near(p0 + len(n), subj[0]) or near(end(subj), p0))]
    return subj[1], partners


def companies(title: str, matchers: list, big: list | None = None, prefer: set | None = None) -> tuple[list[str], list[str]]:
    """Дружествата в заглавието: (тикъри — по реда на поява; големите фармацевти — имената). Чиста функция."""
    ms = mentions(title, matchers, big, prefer)
    return [x[1] for x in ms if not x[2]], [x[1] for x in ms if x[2]]


_NAME_STOP = {"FDA", "EMA", "EC", "CHMP", "MHRA", "NMPA", "US", "U.S.", "EU", "UK", "STAT+", "STAT", "EXCLUSIVE", "UPDATED", "UPDATE", "BREAKING", "WEEKLY", "BUZZ",
              "ANALYSTS", "ANALYST", "SHARES", "STOCK", "STOCKS", "INVESTORS", "THE", "A", "AN", "NEW", "PHASE", "TRIAL", "DATA", "DEAL", "CEO", "BIOTECH", "BIOTECHS",
              "PHARMA", "DRUGMAKER", "DRUGMAKERS", "COMPANY", "STARTUP", "AI", "ADC", "CAR-T", "GLP-1", "NORDIC", "PULSE", "ASH", "ESMO", "ASCO", "JPM", "WALL", "STREET",
              "EUROPEAN", "COMMISSION", "KOREAN", "CHINESE", "JAPANESE", "SWISS", "DANISH", "SWEDISH", "GERMAN", "FRENCH", "BRITISH", "ISRAELI", "INDIAN", "BOSTON", "READOUT",
              "CHINA", "CHINA'S", "JAPAN", "KOREA", "INDIA", "EUROPE", "AMERICA", "APPROVAL", "APPROVES", "APPROVED", "REJECTS", "OTC", "Q1", "Q2", "Q3", "Q4",
              # глаголите в заглавия с Title Case („FDA Issues CRL's to Hansa“, „FDA Sends …“) — не са име
              "ISSUES", "ISSUE", "SENDS", "SEND", "GRANTS", "GIVES", "HANDS", "ACCEPTS", "CLEARS", "SAYS", "PLANS", "WINS", "GETS", "RECEIVES", "ANNOUNCES", "REPORTS",
              "HALTS", "PAUSES", "STOPS", "SUSPENDS", "DROPS", "CUTS", "AXES", "SCRAPS", "LICENSES", "BUYS", "ACQUIRES", "SIGNS", "INKS", "PENS", "TAPS", "RAISES", "PRICES"}
_CORP_TAIL = {"PHARMA", "PHARMACEUTICAL", "PHARMACEUTICALS", "BIOPHARMA", "BIOPHARMACEUTICALS", "THERAPEUTICS", "BIOSCIENCES", "BIOSCIENCE", "BIO", "BIOTECH",
              "BIOTECHNOLOGY", "BIOLOGICS", "MEDICINES", "AB", "A/S", "AS", "ASA", "PLC", "AG", "SA", "NV", "SE", "INC", "INC.", "LTD", "LTD.", "CORP", "CORP.", "GROUP", "HOLDINGS"}


def name_key(n: str) -> str:
    """„Hansa Biopharma“ и „Hansa“ — едно дружество: ключът без корпоративната опашка. Чиста функция."""
    w = (n or "").upper().replace(",", " ").split()
    while len(w) > 1 and w[-1] in _CORP_TAIL:
        w = w[:-1]
    return " ".join(w)
_NAME_RX = re.compile(r"[A-Z][\w&.+-]*(?:['’]s?)?(?:\s+(?:[A-Z][\w&.+-]*|&)(?:['’]s?)?)*")


def name_at(part: str, kind: str) -> str | None:
    """
    28.12-б (т. 6): името на дружеството без тикър в САЩ на мястото на подлога — последната поредица от думи с главна буква ПРЕДИ ключовата дума, иначе първата след нея
    („Zealand pauses …“ → Zealand; „FDA rejects Camurus’ …“ → Camurus); без общите думи, местата и големите фармацевти. Чиста функция.
    """
    from src import top_themes as tt
    t = re.sub(r"^\s*(?:STAT\+|Exclusive|Updated|Update|Breaking)\s*:\s*", "", part or "")
    m = re.search(_KIND_RX[kind], t, re.I)
    pos = m.start() if m else len(t)
    stop = _NAME_STOP | {w.upper() for w in config.THEME_NATIONALITIES}           # без top_themes._PLACES: там е и ZEALAND (Zealand Pharma)
    def clean(x: str) -> str | None:
        w = [y for y in re.sub(r"['’]s?$", "", x.strip()).split() if y != "&"]
        while w and re.sub(r"['’]s?$", "", w[0]).upper().strip(".,:") in stop:
            w = w[1:]
        while w and re.sub(r"['’]s?$", "", w[-1]).upper().strip(".,:") in stop:
            w = w[:-1]
        n = re.sub(r"['’]s?$", "", " ".join(w)).strip(" ,.:")
        if len(n) < 3 or any(n.upper() == b.upper() or n.upper().startswith(b.upper() + " ") for b in config.BIOTECH_BIG_PHARMA):
            return None
        if n.upper() in tt._PLACES and n.upper() != "ZEALAND":                        # 02.01.2027 (т. 30): държава не е дружество („China nets over half of …“)
            return None
        return n
    before = [clean(x.group(0)) for x in _NAME_RX.finditer(t[:pos])]
    before = [x for x in before if x]
    if before:
        return before[-1]
    # след ключовата дума — само притежателно („FDA rejects Camurus’ …“, „turns down Hansa’s drug“); „FDA approves Zenddmya for …“ — името на лекарството, не дружество
    after = [x for x in _NAME_RX.finditer(t[pos:]) if re.search(r"['’]s?$", x.group(0))]
    hit = next((n for x in after if (n := clean(x.group(0)))), None)
    if hit:
        return hit
    # изброяване веднага след ключовата дума: „FDA rejects Camurus, Hansa approval filings“, „FDA Issues CRL's to Hansa, Camurus“
    m2 = re.match(r"\S*\W*(?:s\s+)?(?:to|for)?\s*([A-Z][\w-]+)\s*(?:,|and|&)\s*([A-Z][\w-]+)", t[m.end():] if m else "")
    return clean(m2.group(1)) if m2 else None


def _big_fda(part: str, kind: str, ms: list) -> tuple[str | None, list[str]]:
    """
    28.12-б (т. 12): решение на FDA (одобрение / отказ) за лекарство на голям фармацевт („Gilead’s multiple myeloma cell therapy approved by FDA“) — събитие с
    името на фармацевта; партньорът — несигурните не се гледат. → (името на големия, [партньори]) или (None, []). Чиста функция.
    """
    if kind not in ("approval", "crl") or not re.search(r"\bFDA\b", part or ""):
        return None, []
    bigs = [x for x in ms if x[2] and x[1] not in config.BIOTECH_BIG_FDA_SKIP]
    if not bigs:
        return None, []
    m = re.search(_KIND_RX[kind], part or "", re.I)
    pos, endk = (m.start(), m.end()) if m else (len(part or ""), len(part or ""))
    before = [x for x in bigs if x[0] < pos]
    # след ключовата дума — само веднага и притежателно („FDA approves Gilead’s …“, „approves new use Takeda’s …“); „FDA approves FoundationOne CDx for Bristol Myers
    # Squibb’s …“ — одобрението е на диагностиката, не на BMS
    after = [x for x in bigs if x[0] >= endk and x[0] - endk <= 25 and re.match(r"['’]s?", (part or "")[x[0] + len(x[1]):] or "")]
    b = before[-1] if before else after[0] if after else None
    if not b:
        return None, []
    return b[1], [x[1] for x in ms if not x[2] and x[3]][:1]


def events_of(title: str, matchers: list, big: list | None = None, prefer: set | None = None, strong: set | None = None) -> list[tuple]:
    """
    fixes-2812 (т. 7, 24.12.2026): ВСЯКА клауза („A …; B …“) със събитие — отделно (до 24.12 — само първата: „MediciNova’s stock falls on ALS result; Grail offering raises $403M“
    даваше само емисията на Grail; „Safety debate overshadows Cullinan data; FDA begins review of Merck, Moderna vaccine“ — само Moderna). → [(вид, тикър, партньори, споменавания)]. Чиста функция.
    """
    if not config.BIOTECH_ALL_CLAUSES:
        r = event_of(title, matchers, big, prefer, strong)
        return [r] if r[0] else []
    out = []
    for part in (title or "").split(";"):
        c = classify(part)
        prev = out[-1] if out else None
        if c and prev and prev[1] and c["kind"] in RESULT_KINDS and prev[0]["kind"] in RESULT_KINDS and not any(x[1] for x in mentions(part, matchers, big, prefer, strong)):
            out.append(({**prev[0], "dir": c["dir"]}, prev[1], [], []))                  # „MediciNova … Phase 2b/3 …; Primary Endpoint Not Met …“ — изходът на същото изпитване
            continue
        r = event_of(part, matchers, big, prefer, strong)
        if r[0]:
            out.append(r)
    return out


def event_of(title: str, matchers: list, big: list | None = None, prefer: set | None = None, strong: set | None = None) -> tuple[dict | None, str | None, list[str], list]:
    """Заглавието → (вид на събитието, тикърът на подлога, партньорите, споменаванията); обзор „A …; B …“ — първата клауза със събитие. Чиста функция.
    28.12-б: без американски тикър — c["big"] (голям фармацевт при решение на FDA, т. 12) или c["no_us"] (името на подлога, т. 6); тикърът тогава е None."""
    for part in (title or "").split(";"):
        c = classify(part)
        if c:
            ms = mentions(part, matchers, big, prefer, strong)
            tk, partners = subject(part, c["kind"], ms)
            if not tk:
                b, bp = _big_fda(part, c["kind"], ms)
                if b:
                    return {**c, "big": b}, None, bp, ms
                if not any(x[2] for x in ms) and not any(x[3] for x in ms):
                    n = name_at(part, c["kind"])
                    if n:
                        return {**c, "no_us": n}, None, [], ms
            return c, tk, partners, ms
    return None, None, [], []


def sec_biotech(sec: dict | None) -> list[dict]:
    """
    Картата на SEC „име → тикър“ → [{ticker, name}] — за събитията с дружества извън кошницата (MacroGenics, Clene, MediciNova — 23.12). Всички имена: дали е биотех,
    решава индустрията в Yahoo (BIOTECH_ALLOWED_INDUSTRIES); без името с обща първа дума или място („China SXT Pharmaceuticals“ → „China“ — SXTC, 23.12). Чиста функция.
    """
    from src import top_themes as tt
    stop = {w.upper() for w in config.BIOTECH_SEC_FIRST_STOP} | set(tt._PLACES)
    # ГЛАВНИ букви: името тогава се търси без значение на регистъра („MACROGENICS“ ↔ „MacroGenics“; .title() даваше „Macrogenics“ и го пропускаше)
    return [{"ticker": t, "name": n.upper()} for n, t in (sec or {}).items() if _US_T.fullmatch(str(t or "")) and n.split() and n.split()[0].upper().strip(".,") not in stop]


def session_open_utc(day: str) -> str | None:
    """Отварянето на сесията (09:30 Ню Йорк) в UTC като „YYYY-MM-DDTHH:MMZ“ — за сравнение с часа на заглавието. Чиста функция."""
    try:
        from zoneinfo import ZoneInfo
        o = dt.datetime.combine(dt.date.fromisoformat(str(day)[:10]), dt.time(9, 30), ZoneInfo("America/New_York")).astimezone(dt.timezone.utc)
        return o.strftime("%Y-%m-%dT%H:%MZ")
    except Exception:
        return None


def move_after(mv: dict | None, first_pub: str | None) -> dict | None:
    """
    28.12-б (т. 11): движението на акцията — само от сесия, отворила СЛЕД първото заглавие (BIOA „+8.4% (21.12)“ до новина от 22.12 — не). Без такава сесия → None. Чиста функция.
    fixes-2812 (т. 7): правилото остава; редът на страницата показва часа на ПЪРВОТО заглавие, по който се смята (CMPS — 13:53 UTC, а показаното заглавие — 16:01), и
    „ходът — още няма цяла сесия след новината“, когато я няма (GRAL — 16:03 UTC, в сесията на 23.12).
    """
    if not mv or not isinstance(mv.get("pct"), (int, float)) or not mv.get("date"):
        return None
    o = session_open_utc(mv["date"])
    return mv if o and first_pub and o >= first_pub[:17] else None


_DEVELOPED = re.compile(r"\b([A-Z][A-Za-z0-9]+)[-‐–](?:developed|partnered|discovered|originated|licensed)\b")


def dx_otc(title: str | None) -> str | None:
    """
    24.12.2026 (след fixes-2812-v, т. 2): одобрение на тест / диагностика или на продукт без рецепта — не е събитие по темата → причината (за одита) или None.
    Думата за одобрение и обектът — до 80 знака един от друг („FDA approves first U.S. companion test for BMS lung cancer drug Augtyro“, „Galleri test wins FDA
    approval“); „passes key test“ (изпитване) и „patients who test positive“ — не. BIOTECH_DX_OTC_SKIP = 0 → None. Чиста функция.
    """
    t = title or ""
    if device(t):                                                                   # 02.01.2027 (т. 22): изделие — вън, с каквото и да е събитие
        return device(t)
    if not config.BIOTECH_DX_OTC_SKIP or not re.search(config.BIOTECH_REG_VERB_RE, t, re.I):
        return None
    if re.search(config.BIOTECH_OTC_RE, t, re.I):
        return "одобрение на продукт без рецепта — не е събитие по темата"
    v, o = config.BIOTECH_REG_VERB_RE, config.BIOTECH_DX_RE
    if re.search(rf"{v}.{{0,80}}?{o}|{o}.{{0,80}}?{v}", t, re.I):
        return "одобрение на тест / диагностика — не е събитие по темата"
    return None


def big_fda_skip(title: str | None) -> str | None:
    """24.12.2026 (след fixes-2812-v, т. 2): BIOTECH_BIG_FDA_SKIP и за новините — решение на регулатор (одобрение / отказ) за Haleon / Kenvue → причината или None. Чиста функция."""
    from src import news_quality as nq
    t = title or ""
    if not config.BIOTECH_DX_OTC_SKIP:
        return None
    n = next((n for n in config.BIOTECH_BIG_FDA_SKIP if re.search(r"(?<![\w&])" + re.escape(n) + r"(?![\w&])", t)), None)
    if n and ((classify(t) or {}).get("kind") in ("approval", "crl") or nq.big_kind(t) == "решение на регулатор"):
        return f"{n} — решение на регулатор за потребителски продукти, не е по темата"
    return None


def news_skip(title: str | None) -> str | None:
    """Новините в биотеха — вън от темата преди правилото за качество (news_quality.judge, skip_fn): Haleon / Kenvue, тест / диагностика, без рецепта. Чиста функция."""
    return big_fda_skip(title) or dx_otc(title)


def events(items: list[dict], matchers: list, profiles: dict | None, moves: dict | None, basket_t: set | None = None, today: dt.date | None = None,
           strong: set | None = None) -> dict:
    """
    В2: събитията от заглавията → {"rows": [...], "skipped": {причина: брой}, "fda": [...]} . rows — по едно на (дружество, вид): {kind, label, dir, text, ticker, name, partners,
    headline, source, published, publishers, move, ai}; първият тикър в заглавието, който НЕ е голям фармацевт; само голям фармацевт → не е темата; индустрия извън темата
    или под прага за размер → вън; ранна фаза — само при |движение| ≥ BIOTECH_EARLY_MOVE_PCT или ≥ BIOTECH_EARLY_PUBLISHERS издателя. moves — {тикър: {"pct", "date"}}. Чиста функция.
    28.12-б: една история — един ред (изпитване без номер се слива с реда на фазата на същото дружество, т. 10); посоката — смесен / успех / провал, неясните заглавия не
    я развалят (т. 1); решение на FDA за голям фармацевт — ред с името му (т. 12); дружество без тикър в САЩ — ред с белега (no_us), само от ≥ 2 издателя (т. 6);
    движението — само от сесия след първото заглавие (т. 11).
    """
    from src import top_themes as tt
    big = big_matchers()
    prof, moves = profiles or {}, moves or {}
    groups: dict = {}
    skipped: dict = {}
    fda = []
    for r in _uniq(items):
        title = r.get("title") or ""
        if is_junk(title, r.get("source")):
            continue
        if today and _PDUFA.search(title) and fda_date(title, today):
            tickers = companies(title, matchers, big, basket_t)[0]
            if tickers:
                fda.append({"ticker": tickers[0], "date": fda_date(title, today), "headline": title, "source": r.get("source")})
        for c, tk, partners, ms in events_of(title, matchers, big, basket_t, strong):    # fixes-2812 (т. 7): всяка клауза със събитие (до 24.12 — първата)
            if c["kind"] == "approval" and dx_otc(title):                                   # 24.12.2026 (след fixes-2812-v, т. 2): тест / диагностика, без рецепта
                skipped["одобрение на тест / диагностика или продукт без рецепта"] = skipped.get("одобрение на тест / диагностика или продукт без рецепта", 0) + 1
                continue
            if c.get("big"):                                                                # т. 12: „Gilead’s … approved by FDA“
                b = c["big"]
                key, extra = (config.BIOTECH_BIG_PHARMA.get(b) or "big:" + b), {"big": True, "name": b, "ticker": config.BIOTECH_BIG_PHARMA.get(b), "no_us": not config.BIOTECH_BIG_PHARMA.get(b)}
            elif c.get("no_us"):                                                            # т. 6: Zealand, Camurus — без тикър в САЩ
                key, extra = "name:" + name_key(c["no_us"]), {"name": c["no_us"], "ticker": None, "no_us": True}
            elif not tk:
                k = "само голям фармацевт" if any(x[2] for x in ms) else "без американски тикър"
                skipped[k] = skipped.get(k, 0) + 1
                continue
            else:
                p = prof.get(tk)
                why = exclusion(p) or size_cut(tk, p) or (None if tk in (basket_t or set()) else outside(p))
                if why and not (why == "голям фармацевт" and c["kind"] in ("approval", "crl")):
                    k = ("голям фармацевт" if why == "голям фармацевт" else "индустрия извън темата" if why.startswith(("индустрия", "услуги", "не е биотех")) else
                         "без профил от Yahoo" if why.startswith("без профил") else "под прага за размер")
                    skipped[k] = skipped.get(k, 0) + 1
                    continue
                key, extra = tk, {"ticker": tk}
            g = groups.setdefault((key, c["kind"]), {**{k: v for k, v in c.items() if k not in ("big", "no_us")}, **extra, "key": key, "partners": [], "items": [], "dirs": set()})
            if c.get("no_us") and len(c["no_us"]) > len(g.get("name") or ""):
                g["name"] = c["no_us"]                                                      # „Hansa Biopharma“ пред „Hansa“
            g["items"].append(r)
            g["dirs"].add(c["dir"])
            for n in partners:                                                              # едно име на компания („Merck“ и „MSD“ — MRK)
                if all((config.BIOTECH_BIG_PHARMA.get(n) or n) != (config.BIOTECH_BIG_PHARMA.get(x) or x) for x in g["partners"]):
                    g["partners"].append(n)
    # т. 10: изпитване без номер — в реда на фазата на същото дружество (една история — един ред)
    for (key, kind) in [k for k in groups if k[1] == "trial"]:
        host = next(((key, k) for k in ("phase3", "phase2", "early") if (key, k) in groups), None)
        if host:
            t = groups.pop((key, kind))
            groups[host]["items"] += t["items"]
            groups[host]["dirs"] |= t["dirs"]
            for n in t["partners"]:
                if all((config.BIOTECH_BIG_PHARMA.get(n) or n) != (config.BIOTECH_BIG_PHARMA.get(x) or x) for x in groups[host]["partners"]):
                    groups[host]["partners"].append(n)
    # т. 12: партньорът на голям фармацевт — само изричното „Arcellx-developed“ в заглавията за него (конкурентът не е партньор)
    for (key, kind), g in groups.items():
        if g.get("big"):
            for r in items:
                t = r.get("title") or ""
                if g["name"] in t:
                    for m in _DEVELOPED.finditer(t):
                        hit = next((x for x in _hits(m.group(1), matchers)), None)
                        nm = f"{m.group(1)} ({hit[1]})" if hit else m.group(1)            # Arcellx — без тикъра, ако картата на SEC го няма
                        if nm not in g["partners"] and m.group(1).upper() not in _NAME_STOP:
                            g["partners"].append(nm)
    rows = []
    for (key, kind), g in groups.items():
        its = sorted(g["items"], key=lambda r: (0 if r.get("feed") else 1, r.get("published") or ""))
        pubs = sorted({tt.publisher(r.get("source")) for r in its if r.get("source")})
        if g.get("no_us") and not g.get("big") and len(pubs) < 2:                      # т. 6: само име от заглавието — поне от два издателя
            skipped["без тикър в САЩ — от един издател"] = skipped.get("без тикър в САЩ — от един издател", 0) + 1
            continue
        tk = g.get("ticker")
        first_pub = min((r.get("published") or "" for r in its if r.get("published")), default=None)
        mv_raw = moves.get(tk) or {} if tk else {}
        mv = move_after(mv_raw, first_pub)
        if kind == "early" and not (abs((mv or {}).get("pct") or 0) >= config.BIOTECH_EARLY_MOVE_PCT or len(pubs) >= config.BIOTECH_EARLY_PUBLISHERS):
            skipped["ранна фаза без голямо движение"] = skipped.get("ранна фаза без голямо движение", 0) + 1
            continue
        clear = g["dirs"] - {None}
        d = "смесен" if "смесен" in clear else next(iter(clear)) if len(clear) == 1 else None      # т. 1; противоречиви заглавия → неясно
        text = result_text(kind, d, pivotal=g["label"] == config.BIOTECH_PIVOTAL_LABEL) if kind in RESULT_KINDS else (g["text"] if d == g["dir"] else g["label"])
        rep = its[0]
        ai = bool(_AI.search(" ".join(r.get("title") or "" for r in its))) or bool((prof.get(tk) or {}).get("ai"))
        rows.append({"kind": kind, "label": g["label"], "dir": d, "text": text, "ticker": tk, "name": g.get("name") or (prof.get(tk) or {}).get("name"), "partners": g["partners"],
                     "headline": rep.get("title"), "source": rep.get("source"), "published": rep.get("published") or "", "first_published": first_pub, "link": rep.get("link"),
                     "publishers": pubs, "move": mv or None, "move_before": bool(mv_raw) and not mv, "move_seen": (mv_raw or {}).get("date") if mv_raw and not mv else None, "ai": ai, "in_basket": tk in (basket_t or set()),
                     "big": bool(g.get("big")), "no_us": bool(g.get("no_us")), "all": [r.get("title") for r in its]})
    rows.sort(key=lambda e: (ORDER.index(e["kind"]), -abs((e.get("move") or {}).get("pct") or 0), e["ticker"] or e["name"] or ""))
    seen_fda, fda_u = set(), []
    for f in sorted(fda, key=lambda x: x["date"]):
        if f["ticker"] not in seen_fda:
            seen_fda.add(f["ticker"])
            fda_u.append(f)
    return {"rows": rows, "skipped": skipped, "fda": fda_u}


# fixes-2812-v (т. 1): главната — събитията и новините заедно, по значимост
_NON_US_REG = re.compile(r"\b(?:EMA|CHMP|European Commission|EU|MHRA|NMPA|PMDA|MFDS|Health Canada|TGA|Korean?|Chinese|China(?:['’]s)?|Japan(?:ese)?|Indian?|UK|U\.K\.)\b")


def us_listed(titles: list[str], matchers: list, big: list | None = None, basket_t: set | None = None, strong: set | None = None) -> bool:
    """Дружество с тикър в САЩ в заглавията: сигурно попадение (кошницата, универсът, „NASDAQ: XXX“) или голям фармацевт с американски тикър (Novartis → NVS). Чиста функция."""
    for t in titles or []:
        for x in mentions(t or "", matchers, big, basket_t, strong):
            if (x[2] and config.BIOTECH_BIG_PHARMA.get(x[1])) or (not x[2] and x[3]):
                return True
    return False


def main_rank(x: dict, event: bool) -> tuple:
    """
    Ключът за реда на главната (по-малкото — по-горе). Широко отразено (≥ BIOTECH_MAIN_WIDE_PUBLISHERS издателя) или с ход ≥ NEWS_QUALITY_MOVE_PCT след новината — първо,
    по издателите, после по хода; останалото — първо дружеството с тикър в САЩ, после видът (решение на FDA → фаза 3 → придобиване / лиценз / договор → друго → емисия →
    новина без голямо събитие), после издателите и ходът. x — събитие (biotech.events) или ред от новините (news_quality.judge, с "us"). Чиста функция.
    """
    h = x.get("headline") or ""
    reg = region(h)                                                                  # т. 23: решенията в САЩ / ЕС / Япония — по-горе от другите (Израел, Саудитска Арабия, Корея …)
    fda = bool(re.search(r"\bFDA\b", h)) or (reg is None and not _NON_US_REG.search(h)) or reg in config.BIOTECH_MAIN_REGIONS
    if event:
        pubs, k = len(x.get("publishers") or []) or 1, x.get("kind")
        kind = 0 if k in ("approval", "crl") and fda else 1 if k == "phase3" else 2 if k == "deal" else 4 if k == "offering" else 3
        us = bool(x.get("ticker")) and not x.get("no_us")
    else:
        pubs, b = x.get("n_pub") or 1, str(x.get("big") or "")
        kind = (0 if fda else 3) if b == "решение на регулатор" else (1 if re.search(r"\bphase\s*(?:3|III)\b", h, re.I) else 3) if b.startswith("резултат от фаза") \
            else 2 if b == "придобиване" or b.startswith("договор") else 3 if b else 5
        us = bool(x.get("us"))
    mv = abs((x.get("move") or {}).get("pct") or 0)
    if pubs >= config.BIOTECH_MAIN_WIDE_PUBLISHERS or mv >= config.NEWS_QUALITY_MOVE_PCT:
        return (0, -pubs, -mv, kind, not us)
    return (1, not us, kind, -pubs, -mv)


def main_candidates(evs: list[dict]) -> list[dict]:
    """Събитията, които могат да стигнат до главната: без показаните като новина в предишен бриф (repeat, fixes-2812-v т. 3) и без сделка / емисия под
    NEWS_QUALITY_SMALL_USD (small, 24.12 т. 3). Едно място за render.biotech_ctx и паметта в build (24.12, „вече показано“ — само редовете от главната). Чиста функция.
    02.01.2027 (т. 4): и без показаните като събитие на главната в предишен бриф (repeat_ev) и без одобрение от FDA със сверена стара дата (fda_old)."""
    return [e for e in evs or [] if not e.get("repeat") and not e.get("small") and not e.get("repeat_ev") and not e.get("fda_old")]


def ct_lw(titles: list) -> set:
    from src import company_tickers as ct
    return ct.lower_words([t or "" for t in titles])


def fda_check(evs: list[dict], news: list[dict], today: str, since, keys_of, fetch_fn, cache_name: str | None = None) -> tuple[list[dict], list[dict]]:
    """
    02.01.2027 (news-0201 т. 4): одобренията от FDA в събитията и в новините — датата на решението от openFDA (src/fda_dates.py). Сверена стара дата → събитието — fda_old
    (само в одита), новината — в отхвърлените с причината; несверена → fda_note на реда („датата не е сверена — …“); прясна — fda_checked. Извън САЩ (region) — не се пита.
    Кешът — data/fda_dates.json за деня. → (новините, които остават, отхвърлените). Провал на стъпката — всичко остава, както до 02.01.
    """
    from src import fda_dates
    name = cache_name or fda_dates.CACHE_NAME
    try:
        chk = fda_dates.Checker(today, fetch_fn=fetch_fn, cache=_load(name))
        for e in evs or []:
            if e.get("kind") != "approval":
                continue
            own = {x.upper() for x in re.findall(r"[\w’'-]+", (e.get("name") or "") + " " + " ".join(e.get("partners") or []))} | ({e["ticker"]} if e.get("ticker") else set())
            v = chk.verdict((e.get("all") or [e.get("headline")])[:5], e.get("first_published") or e.get("published"), since, keys_of, exclude=own)
            if v:
                e.update({"fda_old": v} if v.get("old") else {"fda_note": v["note"]} if v.get("note") else {"fda_checked": v.get("checked")})
        keep, rej = [], []
        for r in news or []:
            hs = [r.get("headline") or ""] + [a.get("headline") or "" for a in r.get("also") or [] if a.get("headline")]
            c = classify(hs[0]) or {}
            if c.get("kind") != "approval" or region(hs[0]):
                keep.append(r)
                continue
            first = min([x for x in [r.get("published")] + [a.get("published") for a in r.get("also") or []] if x] or [""]) or None
            v = chk.verdict(hs[:5], first, since, keys_of)
            if v and v.get("old"):
                rej.append({k: r.get(k) for k in ("headline", "source", "published", "link")} | {"why": v["why"]})
                continue
            if v and v.get("note"):
                r["fda_note"] = v["note"]
            elif v and v.get("checked"):
                r["fda_checked"] = v["checked"]
            keep.append(r)
        cache = {k: v for k, v in chk.cache.items() if v.get("checked") == today}
        _save(name, cache)
        return keep, rej
    except Exception as e:
        print(f"[biotech] датите на FDA (openFDA): {type(e).__name__}: {e}")
        return list(news or []), []


def main_order(evs: list[dict], news: list[dict], cap: int | None = None, max_offerings: int | None = None) -> list[dict]:
    """Главната: до cap реда от събитията и новините заедно, по main_rank (равните — в досегашния ред: събитията, после новините); емисиите — най-много max_offerings.
    → [{"type": "event" | "news", "row": ...}]. Чиста функция."""
    cap = config.BIOTECH_MAIN_ROWS if cap is None else cap
    max_off = config.BIOTECH_MAIN_OFFERINGS if max_offerings is None else max_offerings
    allx = [("event", e) for e in evs or []] + [("news", n) for n in news or []]
    out, n_off = [], 0
    for typ, x in sorted(allx, key=lambda t: main_rank(t[1], t[0] == "event")):
        if len(out) >= cap:
            break
        if typ == "event" and x.get("kind") == "offering":
            n_off += 1
            if n_off > max_off:
                continue
        out.append({"type": typ, "row": x})
    return out


def event_line(e: dict, names: dict | None = None) -> str:
    """„Фаза 3 — успех · Компания (ТИКЪР) +34% (22.12) · с AbbVie · ИИ“ (заглавието — отделно, с превода). Чиста функция."""
    nm = (names or {}).get(e.get("ticker")) or nice_name(e.get("name")) or e.get("ticker")
    mv = e.get("move") or {}
    m = f" {mv['pct']:+.0f}%".replace("-", "−") + (f" ({mv['date'][8:10]}.{mv['date'][5:7]})" if mv.get("date") else "") if isinstance(mv.get("pct"), (int, float)) else ""
    parts = [e["text"], (f"{nm} ({e['ticker']}){m}" if e.get("ticker") else f"{nm} · без тикър в САЩ")]       # 28.12-б (т. 6)
    if e.get("partners"):
        parts.append("с " + ", ".join(e["partners"][:2]))
    if e.get("ai"):
        parts.append("ИИ")
    return " · ".join(parts)


# ── нови имена (В5) ─────────────────────────────────────────────────────────

def day_names(rows: list[dict]) -> dict:
    """Събитията за един ден → {тикър: {"p": [издатели], "n": заглавия, "h": заглавие, "name"}}. Чиста функция."""
    out: dict = {}
    for e in rows or []:
        if not e.get("ticker") or e.get("big"):                                         # 28.12-б: без тикър в САЩ / голям фармацевт — не е ново име за кошницата
            continue
        d = out.setdefault(e["ticker"], {"p": [], "n": 0, "h": e.get("headline"), "name": e.get("name")})
        d["n"] += max(1, len(e.get("publishers") or []))
        for p in e.get("publishers") or []:
            if p not in d["p"]:
                d["p"].append(p)
    return out


def new_names(days: dict, today: dt.date, known: set[str]) -> list[dict]:
    """Тикърите извън кошницата: ≥ BIOTECH_NAME_MIN заглавия за BIOTECH_NAME_DAYS дни от ≥ BIOTECH_NAME_PUBLISHERS издателя в ≥ BIOTECH_NAME_MIN_DAYS различни дни. Чиста функция."""
    lo = (today - dt.timedelta(days=config.BIOTECH_NAME_DAYS)).isoformat()
    agg: dict = {}
    for d, names in sorted((days or {}).items()):
        if not lo <= d <= today.isoformat():
            continue
        for t, v in names.items():
            a = agg.setdefault(t, {"ticker": t, "n": 0, "p": set(), "d": set(), "h": "", "name": None})
            a["n"] += v["n"]
            a["p"] |= set(v["p"])
            a["d"].add(d)
            a["h"] = v.get("h") or a["h"]
            a["name"] = a["name"] or v.get("name")
    out = [{"ticker": a["ticker"], "name": a["name"], "n": a["n"], "publishers": len(a["p"]), "days": len(a["d"]), "headline": a["h"]} for a in agg.values()
           if a["ticker"] not in known and a["n"] >= config.BIOTECH_NAME_MIN and len(a["p"]) >= config.BIOTECH_NAME_PUBLISHERS and len(a["d"]) >= config.BIOTECH_NAME_MIN_DAYS]
    return sorted(out, key=lambda x: (-x["publishers"], -x["n"], x["ticker"]))


# ── груповото движение (В5) ─────────────────────────────────────────────────

def move(chg: dict | None, tickers: list[str], spy: float | None, day: str | None = None, profiles: dict | None = None, prices: dict | None = None) -> dict:
    """Груповото движение на кошницата на сесията (group_moves.detect — в една посока, и абсолютно, и спрямо SPY): ≥ BIOTECH_MOVE_DAY_MIN_NAMES имена и ≥ BIOTECH_MOVE_DAY_MIN_SHARE
    от кошницата на ≥ BIOTECH_MOVE_DAY_MIN_PCT; без имената под прага за размер. → {"day", "n", "of", "rule", "sign", "text", "cut"}. Чиста функция."""
    from src import group_moves as gm
    cut = {t: w for t in tickers if (w := size_cut(t, (profiles or {}).get(t), (prices or {}).get(t)))}
    tickers = [t for t in tickers if t not in cut]
    mv = {t: chg[t] for t in tickers if isinstance((chg or {}).get(t), (int, float))}
    n, p, sh = config.BIOTECH_MOVE_DAY_MIN_NAMES, config.BIOTECH_MOVE_DAY_MIN_PCT, config.BIOTECH_MOVE_DAY_MIN_SHARE
    hit = next(iter(gm.detect(mv, {"Биотехнологии": {"tickers": list(tickers), "kind": "theme"}}, min_names=n, min_pct=p, min_share=sh, spy=spy, max_n=1)), None)
    rule = f"≥ {n} имена и ≥ {sh:.0%} от кошницата на ≥ {p:g}% в една посока, и спрямо SPY; без имената под ${config.BIOTECH_MIN_PRICE_US:g} и под ${config.BIOTECH_MIN_CAP_USD / 1e6:.0f} млн"
    return {"kind": "day", "day": day, "n": len(mv), "of": len(tickers), "rule": rule, "sign": hit["sign"] if hit else None, "text": gm.text(hit, "day", day) if hit else None,
            "cut": [f"{t} ({w})" for t, w in cut.items()]}


# ── сглобяването ────────────────────────────────────────────────────────────

def tickers(basket: dict | None = None) -> list[str]:
    """Кошницата (data/biotech_basket.json) — за белега и движението; без файл → []."""
    return [m["ticker"] for m in members(basket if basket is not None else _load(BASKET_NAME))[0]]


def profiles(basket: dict | None = None) -> dict:
    return (basket if basket is not None else _load(BASKET_NAME)).get("profiles") or {}


def story_ids(rows: list[dict]) -> set[str]:
    """28.12-б (т. 10): дружествата в събитията → {"T:тикър", "N:ИМЕ"} (големите фармацевти — по тикъра им; „MSD“ и „Merck“ — едно). Чиста функция."""
    out = set()
    for e in rows or []:
        if e.get("ticker"):
            out.add("T:" + e["ticker"])
        if e.get("no_us") and e.get("name"):
            out.add("N:" + name_key(e["name"]))
        for n in e.get("partners") or []:
            n0 = re.sub(r"\s*\(.*$", "", n)
            out.add("T:" + config.BIOTECH_BIG_PHARMA[n0] if config.BIOTECH_BIG_PHARMA.get(n0) else "N:" + name_key(n0))
    return out


def title_ids(title: str, matchers: list, big: list, basket_t: set | None = None) -> set[str]:
    """Дружествата в заглавие → същите ключове като story_ids (и думите с главна буква — за имената без тикър в САЩ). Чиста функция."""
    out = set()
    for x in mentions(title, matchers, big, basket_t):
        out.add("T:" + (config.BIOTECH_BIG_PHARMA.get(x[1]) or x[1]) if x[2] else "T:" + x[1])
        if x[2] and not config.BIOTECH_BIG_PHARMA.get(x[1]):
            out.add("N:" + name_key(x[1]))
    for m in _NAME_RX.finditer(title or ""):
        out.add("N:" + name_key(re.sub(r"['’]s?$", "", m.group(0))))
        for w in m.group(0).split():
            out.add("N:" + name_key(re.sub(r"['’]s?$", "", w)))
    return out


def build(today: str, since: dt.datetime, names: dict | None = None, *, now: dt.datetime | None = None, collect_fn=None, fund_fn=None, qs_fn=None, move_fn=None,
          sec: dict | None = None, shown: list | None = None, crl_fn=None, fda_fetch=None) -> dict:
    """
    Блокът на деня (без груповото движение — то е отделна стъпка: move). since — началото на прозореца (като на „Значими новини“); names — {тикър: име} (универсът);
    move_fn(тикъри) → {тикър: {"pct", "date"}} — движението до името; sec — картата на SEC (иначе от data/sec_tickers.json); shown — заглавията, показани другаде
    („Значими новини“, „Роботика“, наблюдаваните) — не се повтарят. Пише data/biotech_basket.json и data/biotech_news.json (броят по тикър и ден за новите имена).
    fda_fetch(име) → отговорът на openFDA drugsfda (т. 4, 02.01.2027; main подава fda_dates.fetch); None — без проверката на датите на FDA.
    """
    from src import news_aggregator as na, robotics
    day, now = dt.date.fromisoformat(today), now or dt.datetime.now(dt.timezone.utc)
    basket = refresh_funds(_load(BASKET_NAME), day, fund_fn)
    fund_t = sorted({r["ticker"] for d in (basket.get("funds") or {}).values() for r in d.get("rows") or []})
    pstat = refresh_profiles(basket, fund_t + list((basket.get("news_names") or {})), today, qs_fn) if qs_fn is not False else {}

    saved = _load(NEWS_NAME)
    state = saved.get("days") or {}
    window = [since.date() + dt.timedelta(days=i) for i in range((now.date() - since.date()).days + 1)]
    got = (collect_fn or collect)(window)
    rows, errs, ok_days = got[:3]
    partial = got[3] if len(got) > 3 else None                                   # 24.12.2026 (rec-2412, т. 2): таванът на времето
    lo, hi = since.strftime("%Y-%m-%dT%H:%MZ"), now.strftime("%Y-%m-%dT%H:%MZ")
    items = [r for r in _uniq(rows) if lo <= (r.get("published") or "") <= hi and not is_junk(r.get("title"), r.get("source"))]
    shown_k = {re.sub(r"\W+", "", str(x or "").lower())[:90] for x in shown or []}
    items = [r for r in items if re.sub(r"\W+", "", (r.get("title") or "").lower())[:90] not in shown_k]

    keep, cut = members(basket, names)
    basket_t = {m["ticker"] for m in keep}
    sec = sec if sec is not None else robotics._sec_names()
    entries = [{"ticker": m["ticker"], "name": m["name"]} for m in keep + cut] + [{"ticker": t, "name": n} for t, n in (names or {}).items() if t not in basket_t] + sec_biotech(sec)
    seen_t, uniq_e = set(), []
    for e in entries:
        if e["ticker"] not in seen_t and e["ticker"] not in {v for v in config.BIOTECH_BIG_PHARMA.values() if v}:
            seen_t.add(e["ticker"])
            uniq_e.append(e)
    matchers = na.priority_matchers(uniq_e)
    _LISTED.clear(); _LISTED.update({e["ticker"]: e["name"] for e in uniq_e if e.get("name")})     # 02.01.2027 (т. 36): сверката на цялото име
    # профилите на тикърите от събитията извън кошницата (индустрия, размер) — преди решението
    big = big_matchers()
    subj = {r.get("title"): event_of(r.get("title") or "", matchers, big, basket_t)[1] for r in items}
    cand = sorted({t for t in subj.values() if t} - set(basket.get("profiles") or {}))
    big_t = {config.BIOTECH_BIG_PHARMA.get((c or {}).get("big")) for r in items for c in [event_of(r.get("title") or "", matchers, big, basket_t)[0]]} - {None}
    if cand and qs_fn is not False:
        pstat["events"] = refresh_profiles(basket, cand, today, qs_fn, budget_sec=60)
    prof = basket.get("profiles") or {}
    ev_tickers = sorted({t for t in subj.values() if t} | big_t)                       # 28.12-б (т. 12): и големият фармацевт при решение на FDA
    try:
        moves = (move_fn or (lambda ts: {}))(ev_tickers) or {}
    except Exception as e:
        print(f"[biotech] движението до имената: {type(e).__name__}: {e}")
        moves = {}
    ev = events(items, matchers, prof, moves, basket_t, day)
    nm_of = {e["ticker"]: e["name"] for e in uniq_e if e.get("name")}                     # fixes-2812 (т. 7): без профил — името от кошницата / картата на SEC („CMPS (CMPS)“ — 24.12)
    for e in ev["rows"]:
        if e.get("ticker") and not e.get("name") and nm_of.get(e["ticker"]):
            n = nm_of[e["ticker"]]
            e["name"] = nice_name(n.title() if n.isupper() else n)
    # т. 4: отказите от openFDA — официалният източник; първото пускане само записва видените (без стари писма като „нови“)
    crl_note = None
    if config.ENABLE_BIOTECH_CRL and crl_fn is not False:
        try:
            crls = (crl_fn or fetch_crl)(day)
            seen_crl = set(saved.get("crl_seen") or [])
            if "crl_seen" in saved:
                new_c, _, lost = crl_rows(crls, seen_crl, matchers, ev["rows"], now.strftime("%Y-%m-%dT%H:%MZ"))
                ev["rows"] = sorted(ev["rows"] + new_c, key=lambda e: (ORDER.index(e["kind"]), -abs((e.get("move") or {}).get("pct") or 0), e.get("ticker") or e.get("name") or ""))
                if lost:
                    ev["skipped"]["openFDA — без борсов тикър в нашата карта"] = len(lost)
            else:
                crl_rows(crls, set(), matchers, ev["rows"], now.strftime("%Y-%m-%dT%H:%MZ"))        # само „официално“ върху редовете от новините
            saved["crl_seen"] = sorted(seen_crl | {c["file"] for c in crls})[-500:]
        except Exception as e:
            crl_note = f"отказите от openFDA не се изтеглиха ({type(e).__name__}: {e})"
            print(f"[biotech] {crl_note}")

    # нови имена: броят по тикър и ден (само пълните дни, UTC) — от събитията на деня
    for d in sorted({(r.get("published") or "")[:10] for r in rows}):
        if d and d < now.date().isoformat():
            drows = [r for r in _uniq(rows) if (r.get("published") or "")[:10] == d and not is_junk(r.get("title"), r.get("source"))]
            state[d] = day_names(events(drows, matchers, prof, {}, basket_t)["rows"])
    first = (day - dt.timedelta(days=config.BIOTECH_NAME_DAYS)).isoformat()
    state = {d: v for d, v in sorted(state.items()) if d >= first}
    nn = basket.setdefault("news_names", {})
    for t in [t for t, d in nn.items() if d.get("since") == today]:                    # повторно пускане същия ден — новите пак са нови
        nn.pop(t)
    fund_set = set(fund_t)
    found = new_names(state, day, fund_set | set(nn))
    fresh = []
    for x in found:
        if exclusion(prof.get(x["ticker"])) or size_cut(x["ticker"], prof.get(x["ticker"])):
            continue
        fresh.append(x)
        nn[x["ticker"]] = {"name": x.get("name") or (prof.get(x["ticker"]) or {}).get("name"), "since": today, "last": today}
    for t, d in nn.items():
        if t in {e["ticker"] for e in ev["rows"]}:
            d["last"] = today
    for t in [t for t, d in nn.items() if (day - dt.date.fromisoformat(d["last"])).days > config.BIOTECH_NAME_KEEP_DAYS]:
        nn.pop(t)
    _save(BASKET_NAME, basket)
    _save(NEWS_NAME, {"days": state, **({"crl_seen": saved["crl_seen"]} if "crl_seen" in saved else {}), **({"list_shown": saved["list_shown"]} if "list_shown" in saved else {})})

    # видимият списък: до BIOTECH_LIST_MAX новини (без заглавията на събитията), първи — фийдовете и тези с име от кошницата
    ev_k = {re.sub(r"\W+", "", (h or "").lower())[:90] for e in ev["rows"] for h in e.get("all") or [e["headline"]]}     # всички заглавия на събитието
    # т. 10: една история — един ред; дружество от събитие (подлогът, партньорът, името без тикър в САЩ) не се повтаря в новините
    # fixes-2812-v (т. 3): и лекарство / име от заглавията на събитието („FDA Approves Zenddmya, Entyvio“ — Gilead и Takeda) — след сливането; повторът — в одита, с причината
    from src import news_quality as nq, top_themes as tt
    for e in ev["rows"]:                                                                # 24.12.2026 (след fixes-2812-v, т. 3): сделка / емисия под прага — само в одита,
        if e.get("kind") in ("deal", "offering") and abs((e.get("move") or {}).get("pct") or 0) < config.NEWS_QUALITY_MOVE_PCT:   # освен с ход ≥ 5% след новината
            sm = nq.small_money(e.get("all") or [e.get("headline")])
            if sm:
                e["small"] = sm[1]
    lower_b = {w.upper() for r in items for w in re.findall(r"\b[a-z][a-z'’-]+\b", r.get("title") or "")}
    known_b = tt._known()
    keys_of = lambda h: nq.story_keys(h, lower_b, known_b)
    ev_cos = story_ids(ev["rows"])
    ev_ent = [{"k": sorted(keys_of(h)), "w": sorted(nq.words(h)), "c": sorted(nq.cats(h)), "ev": e}
              for e in ev["rows"] for h in (e.get("all") or [e.get("headline")]) if h]
    dup_row = lambda r, t, e: ({k: r.get(k) for k in ("source", "published", "link")}
                               | {"headline": t, "why": f"същата история като събитието днес: {e.get('text') or e.get('label')} · {nice_name(e.get('name')) or e.get('ticker')}"})

    def same_ev(t: str):
        """Събитие от деня със същата история (отличително име + вид събитие) — след сливането на новините, за да не скъса история през заглавие-мост."""
        if not ev_ent:
            return None
        kt, wt, ct = keys_of(t), nq.words(t), nq.cats(t)
        return next((x["ev"] for x in ev_ent if nq.same_story(kt, wt, ct, x)), None)

    pool = [r for r in items if re.sub(r"\W+", "", (r.get("title") or "").lower())[:90] not in ev_k
            and (config.ENABLE_NEWS_QUALITY or not re.search(_LIST_SKIP, r.get("title") or "", re.I))       # fixes-2812 (т. 4): мненията — в одита, с причината
            and not (title_ids(r.get("title") or "", matchers, big, basket_t) & ev_cos)]
    k_match = na.priority_matchers([{"ticker": m["ticker"], "name": m["name"]} for m in keep])
    quality = None
    if config.ENABLE_NEWS_QUALITY:
        # fixes-2812 (т. 4): качество, не бройка — по темата + (≥ 2 издателя | събитие при назована компания | движение ≥ 5% след новината); останалото — в одита с причината
        from src import news_quality as nq
        allrows = robotics.news_list(pool, [], k_match, max_n=10 ** 6)
        list_shown = saved.get("list_shown")
        if list_shown is None:
            list_shown = nq.seed_from_briefs("biotech", today)
        u_match = na.priority_matchers([{"ticker": t, "name": n} for t, n in (names or {}).items() if t not in basket_t])
        tks = sorted({t for r in allrows for x in [r.get("headline") or ""] + [a.get("headline") or "" for a in r.get("also") or []]
                      for t in set(na.priority_hits(x, k_match)) | nq.cap_hits(x, u_match)})
        try:
            lmv = (move_fn or (lambda ts: {}))(tks) or {} if tks else {}
        except Exception as e:
            print(f"[biotech] движението до новините: {type(e).__name__}: {e}")
            lmv = {}
        on_topic = lambda t: bool(_BIO_WORDS.search(t or "")) or bool(na.priority_hits(t or "", matchers)) or classify(t) is not None
        quality = nq.judge(allrows, today=today, on_topic=on_topic, matchers=matchers, moves={**moves, **lmv}, shown=list_shown, max_n=None,
                           event_fn=lambda t: (classify(t) or {}).get("kind"), extra_skip=_LIST_SKIP, move_matchers=k_match,
                           move_universe=na.priority_matchers(move_universe_entries(names, basket_t, cut)),
                           size_fn=lambda t: size_cut(t, prof.get(t)) if prof.get(t) else None, skip_fn=news_skip)
        kept, dup = [], []
        for x in quality["list"]:                                                      # fixes-2812-v (т. 3): „FDA Approves Zenddmya, Entyvio“ — събитията на Gilead и Takeda
            e = same_ev(x.get("headline") or "")
            if e:
                dup.append(dup_row(x, x.get("headline"), e))
            else:
                kept.append(x)
        cap = config.BIOTECH_LIST_MAX                                                  # таванът — след махането на повторите (както беше в judge)
        over = [{k: x.get(k) for k in ("headline", "source", "published", "link")} | {"why": f"над тавана от {cap} реда"} for x in kept[cap:]]
        quality["list"] = vis = kept[:cap]
        quality["rejected"] = dup + quality["rejected"] + over                          # повторът на събитие — първи в одита (обяснява липсващия ред)
        # fixes-2812-v (т. 3): събитие, показано като новина в предишен бриф (Hansa — „Imlifidase’s FDA approval is on hold“ на 21.12, отказът на FDA на 22.12) — в одита, с белег
        news_mem = [m for m in list_shown or [] if (m.get("t") or "news") != "ev"]
        for e in ev["rows"]:
            for h in (e.get("all") or [e.get("headline")])[:10]:
                d = nq.repeat_of(h or "", news_mem, today, keys=keys_of(h or ""), key_types={"news"}, lower=lower_b)
                if d:
                    e["repeat"] = d
                    break
        for e in ev["rows"]:                                                           # 02.01.2027 (т. 4 / 28): събитие, показано на главната в предишен бриф (Viatris 24.12 → 28.12)
            d = nq.event_repeat(e, list_shown, today, keys_of)
            if d:
                e["repeat_ev"] = d
        if fda_fetch and config.ENABLE_NEWS_FDA_DATES:                                  # 02.01.2027 (т. 4): датата на решението на FDA — openFDA drugsfda
            vis, fda_rej = fda_check(ev["rows"], vis, today, since, keys_of, fda_fetch)
            quality["list"] = vis
            quality["rejected"] = fda_rej + quality["rejected"]
    else:
        vis = robotics.news_list(pool, [], k_match, max_n=config.BIOTECH_LIST_MAX)
    for r in vis:                                                                       # fixes-2812-v (т. 1): за реда на главната — дружество с тикър в САЩ
        r["us"] = us_listed([r.get("headline") or ""] + [a.get("headline") or "" for a in r.get("also") or []], matchers, big, basket_t, basket_t | set(names or {}))
    if quality is not None:
        # 24.12.2026 (след fixes-2812-v, т. 1): „вече показано“ — само редовете, стигнали до главната (същото подреждане като render.biotech_ctx); редът само в одита
        # не прави историята стара (Hansa — „Imlifidase’s FDA approval is on hold“ беше 9-а в одита на 21.12, не на главната)
        m_rows = main_order(main_candidates(ev["rows"][:config.BIOTECH_EVENTS_MAX]), vis)
        saved["list_shown"] = nq.remember(list_shown, [x["row"] for x in m_rows if x["type"] == "news"], today,
                                          events=[x["row"] for x in m_rows if x["type"] == "event"], keys_fn=keys_of,
                                          co_fn=nq.co_pair(matchers, ct_lw([r.get("title") for r in items])) if config.NEWS_STORY_SAME_CO_DAYS or config.NEWS_STORY_SAME_CO_ONLY else None)
        _save(NEWS_NAME, {"days": state, **({"crl_seen": saved["crl_seen"]} if "crl_seen" in saved else {}), "list_shown": saved["list_shown"]})
    keep, cut = members(basket, names)
    ok = bool(ok_days) or any(f not in errs for f in config.BIOTECH_FEEDS)
    return {"basket": {"updated": basket.get("updated"), "funds": {f: {k: d.get(k) for k in ("as_of", "fetched", "error", "error_on") if d.get(k)} | {"n": len(d.get("rows") or [])}
                                                                        for f, d in (basket.get("funds") or {}).items()}, "n": len(keep), "profiles": pstat},
            "members": keep, "excluded": cut, "new_names": fresh,
            "events": ev["rows"][:config.BIOTECH_EVENTS_MAX], "events_more": max(0, len(ev["rows"]) - config.BIOTECH_EVENTS_MAX), "skipped": ev["skipped"], "fda": ev["fda"],
            "crl_note": crl_note,
            "news": {"ok": ok, "n": len(items), "list": vis, "list_pool": len(pool), "errors": errs, "days": ok_days, "partial": partial,
                     **({"rejected": quality["rejected"][:80], "checked": quality["n"]} if quality else {})},
            "profiles": {t: {k: p.get(k) for k in ("cap_usd", "price", "ai", "industry")} for t, p in prof.items() if t in basket_t}}

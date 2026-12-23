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


def _get(url: str) -> bytes:
    import requests
    r = requests.get(url, timeout=25, headers=_UA)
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


def fetch_google(key: str, day: dt.date) -> list[dict]:
    """Google News за един ден (UTC) по заявката config.BIOTECH_GOOGLE_QUERIES[key]. Вдига при провал (HTTP 429 …)."""
    q = f"{config.BIOTECH_GOOGLE_QUERIES[key]} after:{day} before:{day + dt.timedelta(days=1)}"
    return _rows(_get(config.WATCH_FOREIGN_NEWS_URL.format(q=quote_plus(q))))


def fetch_feed(name: str, url: str) -> list[dict]:
    return _rows(_get(url), name)


def collect(days: list[dt.date], google=None, feed=None, sleep=None) -> tuple[list[dict], dict, list[str]]:
    """ПОСЛЕДОВАТЕЛНО (23.12: 40 заявки по 4 наведнъж → 429 на 17): фийдовете, после Google News по ден и заявка — с пауза и до два повторни опита.
    → (редовете, {източник: грешка}, [днитe с поне една заявка, която мина])."""
    import time
    google, feed, sleep = google or fetch_google, feed or fetch_feed, sleep or time.sleep
    rows, errs, ok_days = [], {}, set()
    for name, url in config.BIOTECH_FEEDS.items():
        try:
            rows += feed(name, url)
        except Exception as e:
            errs[name] = str(e) if str(e).startswith("HTTP") else type(e).__name__
    for d in days:
        for key in config.BIOTECH_GOOGLE_QUERIES:
            err = None
            for k, wait in enumerate((0,) + tuple(config.BIOTECH_GOOGLE_RETRY_SEC)):
                if wait:
                    sleep(wait)
                try:
                    rows += [{**r, "query": key} for r in google(key, d)]
                    ok_days.add(d.isoformat())
                    err = None
                    break
                except Exception as e:
                    err = str(e) if str(e).startswith("HTTP") else type(e).__name__
            if err:
                errs[f"Google News {key} {d:%d.%m}"] = err
            sleep(config.BIOTECH_GOOGLE_PAUSE_SEC)
    return rows, errs, sorted(ok_days)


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
_PH3 = r"\b(?:phase|ph\.)\s*(?:3|III|2/3|II/III|2b/3|IIb/III)\b|\b(?:late[- ]stage|pivotal|registrational)" + _TRIALW
_PH2 = r"\b(?:phase|ph\.)\s*(?:2|II|2a|2b|IIa|IIb|1/2|I/II|1b/2)\b(?!\s*/\s*(?:3|III))|\bmid-?stage\b|\bmid-phase\b"
_PH1 = (r"\b(?:phase|ph\.)\s*(?:1|I|1a|1b|Ia|Ib)\b(?!\s*/)|\bfirst[- ]in[- ]human\b|\bpre-?clinical\b|\bIND (?:clearance|cleared|application)\b|\bclears? (?:the )?IND\b|"
        r"\bearly[- ]stage" + _TRIALW)
_RESULT = r"\b(?:results?|data|readouts?|read-?out|top-?line|endpoints?|met|meets|miss(?:es|ed)?|fail(?:s|ed|ure)?|succeed(?:s|ed)?|success(?:ful)?|positive|negative|hits?|outcome|efficacy|response|stumbles?|beats?|matches|win|flop)\b"
# бъдеще / начало на изпитване / назначение — не е резултат („Ahead Of Bel-Sar Phase 3 Readout“, „to present … Phase 3 data“, „Announce Phase 2 … Trial Evaluating“)
_NOT_RESULT = (r"\bahead of\b|\bto (?:present|report|share|read out)\b|\bwill (?:present|report|share|read out)\b|\bupcoming\b|\bexpected\b|\bnames\b|\bappoints?\b|"
               r"\btrial evaluating\b|\bpending\b|\baims? (?:to|for)\b|\btargets? 20\d\d\b|\b(?:initiat\w+|begins?|starts?|launch(?:es)?|doses?|dosed|enrolls?|completes? enrollment)\b.{0,30}\b(?:trial|study|patient)\b|\bplans? to\b")
# смесен резултат — посоката не е ясна („meets primary endpoint in one of two … trials“, „data are uneven“)
_MIXED = r"\bone of (?:two|2|three|3)\b|\bmixed\b|\buneven\b|\bpartial(?:ly)?\b|\bsome\b.{0,20}\bnot\b"
_OK = r"\b(?:met|meets|meeting|hits?|achiev(?:es|ed)|succeed(?:s|ed)|success(?:ful)?|positive|beats?|wins?|statistically significant|superior(?:ity)?|matches|improve[sd]?)\b"
_FAIL = (r"\b(?:fail(?:s|ed|ure)?|miss(?:es|ed)?|did(?:n['’]t| not) (?:meet|hit|achieve|show)|does(?:n['’]t| not) (?:meet|hit)|not (?:statistically )?significant|no (?:significant )?(?:benefit|difference)|"
         r"flops?|stumbles?|negative|futility|disappoint\w*|falls? short|scrap\w*|halt(?:s|ed)? for)\b")
_CRL = (r"\bcomplete response letter\b|\bCRL\b|\bFDA (?:rejects?|rejection|knocks? back|declines|turns down|spurns|refuses)\b|\brejected by (?:the )?FDA\b|\bFDA(?:['’]s)? rejection\b|"
        r"\bhalts?\b.{0,30}\bapproval\b|\bapproval\b.{0,20}\b(?:denied|blocked)\b|\bknocks? back\b")
_APPROVE = (r"\bFDA (?:approves|approved|approval|nod|green[- ]?lights?|OKs?|signs off)\b|\b(?:wins?|scores?|gets?|grants?|receives?|secures?|earns?|lands?)\b.{0,40}\bapproval\b|"
            r"\bapproved by (?:the )?FDA\b|\b(?:EC|European Commission|EMA|CHMP|MHRA|NMPA|Health Canada) (?:approves|approval|backs|recommends|nod|positive opinion)\b|"
            r"\bFDA approves\b|\bapproval for\b")
_NOT_APPROVE = (r"\b(?:seek(?:s|ing)?|push(?:es|ing)? for|plans?|hopes?|eyes|could|may|would|path to|ahead of|race for|pursu\w+|bid for|delay\w*|road to|awaits?|pending|"
                r"under review|toward|towards|chasing|new chance at|another shot at|second chance)\b.{0,45}\bapproval\b|\bIND\b|\bto proceed\b|\bgo-ahead to (?:test|start)\b|"
                r"\bapproval\b.{0,15}\b(?:on hold|delayed|in limbo|stalled|uncertain)\b|\bclinical trial (?:application|approval)\b|\btrial approval\b|\bapproval to (?:begin|start|initiate|test|run|proceed)\b|\brival\b|\bcompetitor\b")             # „approves rival Gilead’s …“ — одобрението е на конкурента
_FILING = (r"\b(?:NDA|BLA|MAA|sNDA|sBLA|new drug application|biologics license application|marketing authori[sz]ation application)\b|\bpriority review\b|\bPDUFA\b|"
           r"\bFDA (?:accepts?|begins? review|review)\b|\bspeedy FDA review\b|\bfil(?:e|es|ed|ing) for (?:FDA )?approval\b|\b(?:US|U\.S\.|FDA|regulatory) (?:filing|submission)\b|"
           r"\bsubmit(?:s|ted)?\b.{0,30}\b(?:to|with) (?:the )?FDA\b|\bseek(?:s|ing)? (?:FDA |accelerated )?approval\b|\brolling submission\b|\bresubmi\w+\b|"
           r"\bnew chance at (?:FDA )?approval\b")
_HOLD = (r"\bclinical hold\b|\bpartial hold\b|\b(?:halts?|halted|pauses?|paused|suspends?|suspended|stops?|stopped)\b.{0,40}\b(?:enrollment|enrolment|dosing|trials?|study|studies)\b|"
         r"\b(?:trial|study|enrollment|dosing)\b.{0,20}\b(?:halted|paused|suspended|stopped|on hold)\b")
_NOT_HOLD = r"\bfor efficacy\b|\bearly success\b|\boverwhelming efficacy\b"         # „stopped a trial early for efficacy“ — успех, не спиране
_STOP = (r"\bdiscontinu(?:es|ed|ing)\b.{0,40}\b(?:trial|study|program|development|candidate|drug)\b|"
         r"\b(?:axes|scraps|abandons?|cuts|drops|shelves|culls|ditches)\b.{0,50}\b(?:program|programme|drug|asset|bispecifics?|candidate|ADC|therapy|trial|study|bet)\b")
_NOT_STOP = r"\b(?:cuts?|drops?)\b.{0,40}\b(?:risk|rates?|deaths?|progression|weight|levels?|LDL|cholesterol|seizures?|symptoms?|sleepiness|pain|relapses?|prices?|costs?|jobs|staff|workforce)\b"
_DEAL_OFF = r"\b(?:ends?|terminat\w+|walks? away|calls? off|scraps?|abandons?|returns? (?:the )?rights|exits?)\b"   # сделката пада
# слух / мнение за сделка — не е сделка („The market no longer believes AbbVie will acquire it“, „Analysts Weigh … Deal“)
_NOT_DEAL = (r"\b(?:drug|product|marketing|manufacturing|import|provisional|business) licen[cs]e\b|\blicen[cs]e application\b|"     # разрешително, не сделка
             r"\bbuys? \$[\d.,]+\s*\w*\s+(?:of|worth)\b|\b(?:stake|shares) in\b|\bbuys? (?:shares|a stake|stake)\b")              # дял, не придобиване („buys $10m of ProKidney“)
_DEAL_MAYBE = r"\b(?:hopes?|believes?|speculat\w*|rumou?r\w*|reportedly|could|may|might|in talks|talks|consider\w*|explor\w*|weigh\w*|interest(?:ed)? in|would|eyes|eyeing|no longer)\b"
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

LABELS = {"approval": "Одобрение", "crl": "Отказ на FDA", "hold": "Спряно изпитване", "stop": "Спряна програма", "phase3": "Фаза 3", "filing": "Заявление до FDA",
          "phase2": "Фаза 2", "launch": "Пускане на пазара", "deal": "Придобиване / лиценз", "offering": "Емисия на акции", "early": "Ранна фаза"}
ORDER = ["approval", "crl", "hold", "stop", "phase3", "filing", "phase2", "launch", "deal", "offering", "early"]


_KIND_RX = {"crl": _CRL, "approval": _APPROVE, "hold": _HOLD, "stop": _STOP, "phase3": _PH3, "filing": _FILING, "phase2": _PH2, "launch": _LAUNCH, "deal": _DEAL,
            "offering": _OFFER, "early": _PH1}


def classify(title: str | None) -> dict | None:
    """
    Заглавието → {"kind", "label", "dir": "успех" | "провал" | None, "text"} или None (не е събитие). Ред на проверката: обзор / мнение / въпрос → None; отказ → одобрение
    (без „seeks / plans … approval“, IND) → спряно → фаза 3 → заявление → фаза 2 → пускане → сделка → емисия → ранна фаза (с резултат). Посоката на фазите — първо провалът
    („did not meet“ съдържа „meet“), после успехът; и двете → неясно. Чиста функция.
    """
    t = re.sub(r"\s+", " ", title or "").strip()
    if not t or re.search(_SKIP, t, re.I):
        return None
    rx = lambda p: re.search(p, t, re.I)

    def phase(kind, n):
        if not rx(_RESULT) or rx(_NOT_RESULT):
            return None
        fail, ok = rx(_FAIL), rx(_OK)
        d = None if rx(_MIXED) else "провал" if fail and not ok else "успех" if ok and not fail else None
        return {"kind": kind, "label": LABELS[kind], "dir": d, "text": f"{LABELS[kind]} — {d}" if d else f"резултат от фаза {n}"}
    if rx(_CRL):
        return {"kind": "crl", "label": LABELS["crl"], "dir": "провал", "text": LABELS["crl"]}
    if rx(_APPROVE) and not rx(_NOT_APPROVE):
        return {"kind": "approval", "label": LABELS["approval"], "dir": "успех", "text": LABELS["approval"]}
    if rx(_HOLD) and not rx(_NOT_HOLD):
        return {"kind": "hold", "label": LABELS["hold"], "dir": "провал", "text": LABELS["hold"]}
    if rx(_STOP) and not rx(_NOT_STOP):
        return {"kind": "stop", "label": LABELS["stop"], "dir": "провал", "text": LABELS["stop"]}
    if rx(_PH3):
        r = phase("phase3", 3)
        if r:
            return r
    if rx(_FILING):
        return {"kind": "filing", "label": LABELS["filing"], "dir": None, "text": LABELS["filing"]}
    if rx(_PH2):
        r = phase("phase2", 2)
        if r:
            return r
    if rx(_LAUNCH):
        return {"kind": "launch", "label": LABELS["launch"], "dir": None, "text": LABELS["launch"]}
    if rx(_DEAL) and not rx(_DEAL_MAYBE) and not rx(_NOT_DEAL):
        off = rx(_DEAL_OFF)
        return {"kind": "deal", "label": LABELS["deal"], "dir": "прекратено" if off else None, "text": LABELS["deal"] + (" — прекратено" if off else "")}
    if rx(_OFFER):
        return {"kind": "offering", "label": LABELS["offering"], "dir": None, "text": LABELS["offering"] + " (разводняване)"}
    if rx(_PH1) and rx(_RESULT) and not rx(_NOT_RESULT):
        fail, ok = rx(_FAIL), rx(_OK)
        d = None if rx(_MIXED) else "провал" if fail and not ok else "успех" if ok and not fail else None
        return {"kind": "early", "label": LABELS["early"], "dir": d, "text": f"Ранна фаза — {d}" if d else "резултат от ранна фаза"}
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


def _hits(title: str, matchers: list) -> list[tuple[int, str, str]]:
    """Като news_aggregator.priority_hits, но с _foreign (главните букви в заглавията) и с мястото и думата на попадението → [(позиция, тикър, текст)]."""
    out = []
    for t, rx in matchers or []:
        for m in rx.finditer(title or ""):
            if m.groupdict().get("part") and _foreign(title, m.start("part"), m.end("part")):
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


def event_of(title: str, matchers: list, big: list | None = None, prefer: set | None = None, strong: set | None = None) -> tuple[dict | None, str | None, list[str], list]:
    """Заглавието → (вид на събитието, тикърът на подлога, партньорите, споменаванията); обзор „A …; B …“ — първата клауза със събитие. Чиста функция."""
    for part in (title or "").split(";"):
        c = classify(part)
        if c:
            ms = mentions(part, matchers, big, prefer, strong)
            tk, partners = subject(part, c["kind"], ms)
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


def events(items: list[dict], matchers: list, profiles: dict | None, moves: dict | None, basket_t: set | None = None, today: dt.date | None = None,
           strong: set | None = None) -> dict:
    """
    В2: събитията от заглавията → {"rows": [...], "skipped": {причина: брой}, "fda": [...]} . rows — по едно на (тикър, вид): {kind, label, dir, text, ticker, name, partners,
    headline, source, published, publishers, move, ai}; първият тикър в заглавието, който НЕ е голям фармацевт; само голям фармацевт → не е темата; индустрия извън темата
    или под прага за размер → вън; ранна фаза — само при |движение| ≥ BIOTECH_EARLY_MOVE_PCT или ≥ BIOTECH_EARLY_PUBLISHERS издателя. moves — {тикър: {"pct", "date"}}. Чиста функция.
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
        c, tk, partners, ms = event_of(title, matchers, big, basket_t, strong)          # обзор „Zealand halts …; Tenaya stops …“ — първата клауза със събитие
        if not c:
            continue
        if not tk:
            k = "само голям фармацевт" if any(x[2] for x in ms) else "без американски тикър"
            skipped[k] = skipped.get(k, 0) + 1
            continue
        p = prof.get(tk)
        why = exclusion(p) or size_cut(tk, p) or (None if tk in (basket_t or set()) else outside(p))
        if why:
            k = ("голям фармацевт" if why == "голям фармацевт" else "индустрия извън темата" if why.startswith(("индустрия", "услуги", "не е биотех")) else
                 "без профил от Yahoo" if why.startswith("без профил") else "под прага за размер")
            skipped[k] = skipped.get(k, 0) + 1
            continue
        g = groups.setdefault((tk, c["kind"]), {**c, "ticker": tk, "partners": [], "items": [], "dirs": set()})
        g["items"].append(r)
        g["dirs"].add(c["dir"])
        for n in partners:                                                              # едно име на компания („Merck“ и „MSD“ — MRK)
            if all((config.BIOTECH_BIG_PHARMA.get(n) or n) != (config.BIOTECH_BIG_PHARMA.get(x) or x) for x in g["partners"]):
                g["partners"].append(n)
    rows = []
    for (tk, kind), g in groups.items():
        its = sorted(g["items"], key=lambda r: (0 if r.get("feed") else 1, r.get("published") or ""))
        pubs = sorted({tt.publisher(r.get("source")) for r in its if r.get("source")})
        mv = moves.get(tk) or {}
        if kind == "early" and not (abs(mv.get("pct") or 0) >= config.BIOTECH_EARLY_MOVE_PCT or len(pubs) >= config.BIOTECH_EARLY_PUBLISHERS):
            skipped["ранна фаза без голямо движение"] = skipped.get("ранна фаза без голямо движение", 0) + 1
            continue
        d = next(iter(g["dirs"])) if len(g["dirs"]) == 1 else None                       # противоречиви заглавия → неясно
        text = g["text"] if d == g["dir"] else (f"резултат от фаза {3 if kind == 'phase3' else 2}" if kind in ("phase3", "phase2") else g["label"])
        rep = its[0]
        ai = bool(_AI.search(" ".join(r.get("title") or "" for r in its))) or bool((prof.get(tk) or {}).get("ai"))
        rows.append({"kind": kind, "label": g["label"], "dir": d, "text": text, "ticker": tk, "name": (prof.get(tk) or {}).get("name"), "partners": g["partners"],
                     "headline": rep.get("title"), "source": rep.get("source"), "published": rep.get("published") or "", "link": rep.get("link"), "publishers": pubs,
                     "move": mv or None, "ai": ai, "in_basket": tk in (basket_t or set()), "all": [r.get("title") for r in its]})
    rows.sort(key=lambda e: (ORDER.index(e["kind"]), -abs((e.get("move") or {}).get("pct") or 0), e["ticker"]))
    seen_fda, fda_u = set(), []
    for f in sorted(fda, key=lambda x: x["date"]):
        if f["ticker"] not in seen_fda:
            seen_fda.add(f["ticker"])
            fda_u.append(f)
    return {"rows": rows, "skipped": skipped, "fda": fda_u}


def event_line(e: dict, names: dict | None = None) -> str:
    """„Фаза 3 — успех · Компания (ТИКЪР) +34% (22.12) · с AbbVie · ИИ“ (заглавието — отделно, с превода). Чиста функция."""
    nm = (names or {}).get(e["ticker"]) or nice_name(e.get("name")) or e["ticker"]
    mv = e.get("move") or {}
    m = f" {mv['pct']:+.0f}%".replace("-", "−") + (f" ({mv['date'][8:10]}.{mv['date'][5:7]})" if mv.get("date") else "") if isinstance(mv.get("pct"), (int, float)) else ""
    parts = [e["text"], f"{nm} ({e['ticker']}){m}"]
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


def build(today: str, since: dt.datetime, names: dict | None = None, *, now: dt.datetime | None = None, collect_fn=None, fund_fn=None, qs_fn=None, move_fn=None,
          sec: dict | None = None, shown: list | None = None) -> dict:
    """
    Блокът на деня (без груповото движение — то е отделна стъпка: move). since — началото на прозореца (като на „Значими новини“); names — {тикър: име} (универсът);
    move_fn(тикъри) → {тикър: {"pct", "date"}} — движението до името; sec — картата на SEC (иначе от data/sec_tickers.json); shown — заглавията, показани другаде
    („Значими новини“, „Роботика“, наблюдаваните) — не се повтарят. Пише data/biotech_basket.json и data/biotech_news.json (броят по тикър и ден за новите имена).
    """
    from src import news_aggregator as na, robotics
    day, now = dt.date.fromisoformat(today), now or dt.datetime.now(dt.timezone.utc)
    basket = refresh_funds(_load(BASKET_NAME), day, fund_fn)
    fund_t = sorted({r["ticker"] for d in (basket.get("funds") or {}).values() for r in d.get("rows") or []})
    pstat = refresh_profiles(basket, fund_t + list((basket.get("news_names") or {})), today, qs_fn) if qs_fn is not False else {}

    saved = _load(NEWS_NAME)
    state = saved.get("days") or {}
    window = [since.date() + dt.timedelta(days=i) for i in range((now.date() - since.date()).days + 1)]
    rows, errs, ok_days = (collect_fn or collect)(window)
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
    # профилите на тикърите от събитията извън кошницата (индустрия, размер) — преди решението
    big = big_matchers()
    subj = {r.get("title"): event_of(r.get("title") or "", matchers, big, basket_t)[1] for r in items}
    cand = sorted({t for t in subj.values() if t} - set(basket.get("profiles") or {}))
    if cand and qs_fn is not False:
        pstat["events"] = refresh_profiles(basket, cand, today, qs_fn, budget_sec=60)
    prof = basket.get("profiles") or {}
    ev_tickers = sorted({t for t in subj.values() if t})
    try:
        moves = (move_fn or (lambda ts: {}))(ev_tickers) or {}
    except Exception as e:
        print(f"[biotech] движението до имената: {type(e).__name__}: {e}")
        moves = {}
    ev = events(items, matchers, prof, moves, basket_t, day)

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
    _save(NEWS_NAME, {"days": state})

    # видимият списък: до BIOTECH_LIST_MAX новини (без заглавията на събитията), първи — фийдовете и тези с име от кошницата
    ev_k = {re.sub(r"\W+", "", (h or "").lower())[:90] for e in ev["rows"] for h in e.get("all") or [e["headline"]]}     # всички заглавия на събитието
    pool = [r for r in items if re.sub(r"\W+", "", (r.get("title") or "").lower())[:90] not in ev_k and not re.search(_LIST_SKIP, r.get("title") or "", re.I)]
    vis = robotics.news_list(pool, [], na.priority_matchers([{"ticker": m["ticker"], "name": m["name"]} for m in keep]), max_n=config.BIOTECH_LIST_MAX)
    keep, cut = members(basket, names)
    ok = bool(ok_days) or any(f not in errs for f in config.BIOTECH_FEEDS)
    return {"basket": {"updated": basket.get("updated"), "funds": {f: {k: d.get(k) for k in ("as_of", "fetched", "error", "error_on") if d.get(k)} | {"n": len(d.get("rows") or [])}
                                                                        for f, d in (basket.get("funds") or {}).items()}, "n": len(keep), "profiles": pstat},
            "members": keep, "excluded": cut, "new_names": fresh,
            "events": ev["rows"][:config.BIOTECH_EVENTS_MAX], "events_more": max(0, len(ev["rows"]) - config.BIOTECH_EVENTS_MAX), "skipped": ev["skipped"], "fda": ev["fda"],
            "news": {"ok": ok, "n": len(items), "list": vis, "list_pool": len(pool), "errors": errs, "days": ok_days},
            "profiles": {t: {k: p.get(k) for k in ("cap_usd", "price", "ai", "industry")} for t, p in prof.items() if t in basket_t}}

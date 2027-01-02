"""
02.01.2027 (news-0201, т. 35 / 36 / 7): ЕДНО място за „име на компания → тикър“ — за всяка новина на всички места (Значими новини, Топ теми, Роботика,
Биотехнологии, Крипто, наблюдаваните, карето в 15:05, имейлът).

Състоянието на едно име (status):
  "listed"    — борсова компания: тикърът във вида на Yahoo (GOOGL, AZN, 9660.HK, 6324.T), на която и борса да е (т. 7 — брифът не преценява достъпност);
  "part"      — дъщерна фирма: майката (parent, parent_ticker) — само установено: config.COMPANY_FACTS (с източника) или самото заглавие („Ant Group's … firm Robbyant“);
  "private"   — не се търгува: само с доказателство — COMPANY_FACTS, запис „Company Level“ в търсачката на Yahoo (частна компания) без борсов запис със същото име,
                или заглавие за самата компания с COMPANY_PRIVATE_RE (Series A–H, seed, IPO-aspirant, plans IPO, privately held, startup; оценка — само с финансиране);
  "not_found" — не може да се установи → „тикър: не е намерен“; никога не се гадае;
  "unchecked" — търсенето не отговори или таванът на времето свърши → името излиза без тикър, в одита — бележка.

Сверката е по ЦЯЛОТО име (т. 36): всяка дума от името в заглавието има двойник в името на борсовия запис, а излишните думи в борсовото име са само правна
форма, място или обща дума („Meta“ ↔ „Meta Platforms“ — да; „Prestige Biopharma“ ↔ „Prestige Consumer Healthcare“ (PBH) — не). Грешен тикър е по-лош от липсващ.
Източниците по ред: фактите в config → тикър с борса в самото заглавие → нашите имена (универсът, наблюдаваните, кошниците — извиканият подава matchers)
→ картата на SEC (само с пълна сверка) → търсачката на Yahoo (кеш data/company_tickers.json, таван на времето, паралелно, всяка заявка в try).
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import threading
import time
import urllib.parse
import urllib.request

import config

CACHE_SCHEMA = 1
_UA = {"User-Agent": "market-brief/1.0"}

# ── сверката на името ───────────────────────────────────────────────────────

_LEGAL = {"inc", "incorporated", "corp", "corporation", "co", "company", "ltd", "limited", "plc", "llc", "lp", "sa", "ag", "nv", "se", "ab", "asa", "oyj", "spa",
          "bhd", "tbk", "the", "holdings", "holding", "group", "class", "a", "b", "h", "adr", "ads", "sponsored", "ordinary", "pbc", "kk", "gmbh", "pte", "pty", "sab",
          "cv", "de", "and", "&", "s", "k", "n", "v", "l", "p", "r", "of", "aktiengesellschaft", "ag&co", "kgaa", "sab", "spa", "sas", "oy", "as"}
# излишна дума в борсовото име, която не прави друга компания: обща дума за дружество / дейност без предмет
_SOFT = {"platforms", "platform", "technologies", "technology", "international", "global", "industries", "industry", "systems", "enterprises", "worldwide", "brands",
         "ai", "intl", "usa", "us", "america", "americas", "public", "new"}
# съкращения в заглавията: „Pharma“ ↔ „Pharmaceuticals“, „Bio“ ↔ „Biosciences“, „Tech“ ↔ „Technologies“
_ABBR = {"pharma": ("pharmaceutical", "pharmaceuticals"), "pharmaceutical": ("pharmaceuticals",), "bio": ("biosciences", "bioscience", "biotech", "biotherapeutics",
         "biologics", "biopharma", "biopharmaceuticals", "biotechnology"), "biotech": ("biotechnology",), "tech": ("technology", "technologies"), "intl": ("international",),
         "therapeutic": ("therapeutics",), "motor": ("motors",), "med": ("medical",), "labs": ("laboratories",), "lab": ("laboratories", "labs")}
_TOK = re.compile(r"[a-z0-9]+")


def tokens(name: str | None) -> list[str]:
    """Думите на едно име без правната форма и притежателното: „Shenzhen Ldrobot Co., Ltd“ → [shenzhen, ldrobot]; „Dong-A ST“ → [dong, st]. Чиста функция."""
    t = re.sub(r"['’]s\b|['’]", "", str(name or "")).lower().replace("&", " and ")
    t = re.sub(r"\s+-\s+company level$", "", t)
    return [w for w in _TOK.findall(t) if w not in _LEGAL]


def _places() -> set[str]:
    from src import top_themes as tt
    return {p.lower() for p in tt._PLACES} | {p.lower() for p in getattr(config, "THEME_NATIONALITIES", ())} | {"shenzhen", "shanghai", "beijing", "hangzhou",
                                                                                                                "guangzhou", "suzhou", "jiangsu", "zhejiang", "hong", "kong"}


def _tok_eq(h: str, c: str) -> bool:
    return h == c or c in _ABBR.get(h, ()) or h + "s" == c or c + "s" == h


# т. 36: излишна дума от самата дейност — само когато дейността е сверена (биотехът — Healthcare в Yahoo) или темата е същата (роботиката)
INDUSTRY_SOFT = {"Healthcare": {"therapeutics", "pharmaceuticals", "pharmaceutical", "pharma", "biopharma", "biopharmaceuticals", "bio", "biosciences", "bioscience",
                                "biotherapeutics", "biologics", "biotech", "biotechnology", "oncology", "medical", "medicines", "genomics", "genetics", "sciences", "health"},
                 "robotics": {"robotics", "robot", "automation", "dynamics"}}
_GENERIC_ONLY = {"biopharma", "pharma", "pharmaceuticals", "biotech", "bio", "robotics", "robot", "therapeutics", "medical", "technologies", "holdings", "labs", "ai",
                 "automation", "dynamics", "group", "energy", "capital", "financial", "mining", "motors", "software", "networks", "electronics", "industries", "minerals",
                 "airlines", "aerospace", "semiconductor", "semiconductors", "oncology", "genomics", "genetics", "diagnostics", "vaccines", "biosciences", "medtech"}


def name_match(headline_name: str | None, listed_name: str | None, industry: str | None = None) -> bool:
    """
    т. 36: цялото име в заглавието срещу името на борсовия запис. Всяка дума от заглавието — в борсовото име (по ред, със съкращенията в _ABBR); излишните думи
    в борсовото име — само правна форма, място или обща дума (_SOFT). „Meta“ ↔ „Meta Platforms“ — да; „LDRobot“ ↔ „Shenzhen Ldrobot“ — да; „Seer“ ↔ „Shanghai Seer
    Intelligent Technology“ — не; „Prestige Biopharma“ ↔ „Prestige Consumer Healthcare“ — не; „Google“ ↔ „Alphabet“ — не (за това са фактите в config). Чиста функция.
    """
    h, c = tokens(headline_name), tokens(listed_name)
    if not h or not c:
        return False
    j, used = 0, set()
    for w in h:
        while j < len(c) and not _tok_eq(w, c[j]):
            j += 1
        if j >= len(c):
            return False
        used.add(j)
        j += 1
    soft = _SOFT | _places() | INDUSTRY_SOFT.get(industry or "", set())
    return all(i in used or c[i] in soft for i in range(len(c)))


# ── изборът на борсовия запис ───────────────────────────────────────────────

def _exch_kind(ex: str | None) -> int:
    """0 — основна американска борса; 1 — друга основна (домашна) борса; 2 — извънборсов пазар (OTC); 3 — вторичен запис (Франкфурт, Мюнхен … — не е домашната)."""
    ex = str(ex or "")
    if ex in config.COMPANY_US_EXCHANGES:
        return 0
    if ex in config.COMPANY_OTC_EXCHANGES:
        return 2
    if ex in config.COMPANY_SECONDARY_EXCHANGES:
        return 3
    return 1


_NOT_SHARE = re.compile(r"(?i)\bwarrants?\b|\bunits?\b|\brights?\b|\bpreferred\b|\bnotes?\b|\bdebentures?\b|\bsingle stock futures\b|\bderivatives\b|\btokenized\b")


def _lname(q: dict) -> str:
    return str(q.get("longname") or q.get("shortname") or "")


def pick(quotes: list[dict] | None, name: str, sector: str | None = None, industry: str | None = None) -> dict | None:
    """
    Отговорът на търсачката на Yahoo → {status, ticker, exchange, listed_name, sector} или None (нищо със същото име).
    Само акции (EQUITY) с пълна сверка на името; първата група по реда на Yahoo (едно дружество — едно име), в нея: основна американска борса → домашна борса → OTC
    → вторичен запис. Без борсов запис, но с „… - Company Level“ (MUTUALFUND) със същото име → частна компания (Yahoo води такъв запис и за борсовите — затова само
    при липса на борсов). sector — дейността (т. 36: „Healthcare“ за биотеха); различна → вън. Чиста функция.
    """
    eq, level = [], None
    for q in quotes or []:
        nm, qt, sym = _lname(q), q.get("quoteType"), str(q.get("symbol") or "")
        if qt == "EQUITY" and sym and not _NOT_SHARE.search(nm) and (name_match(name, nm) or (name_match(name, nm, industry) and (not sector or q.get("sector") == sector))):
            if sector and q.get("sector") and q.get("sector") != sector:
                continue
            eq.append(q)
        elif qt == "MUTUALFUND" and re.search(r"(?i)-\s*company level\s*$", nm) and name_match(name, nm, industry) and level is None:
            level = q
    if eq:
        key = tokens(_lname(eq[0]))
        grp = [q for q in eq if tokens(_lname(q)) == key]
        syms = {str(q.get("symbol")) for q in grp}
        grp = [q for q in grp if not (str(q["symbol"]).endswith("W") and str(q["symbol"])[:-1] in syms)]     # AGLTW — варантът до AGLT
        best = sorted(enumerate(grp), key=lambda x: (_exch_kind(x[1].get("exchange")), x[0]))[0][1]
        return {"status": "listed", "ticker": best["symbol"], "exchange": best.get("exchange"), "listed_name": _lname(best), "sector": best.get("sector")}
    if level is not None:
        return {"status": "private", "evidence": f"Yahoo: „{_lname(level)}“ — частна компания, без борсов запис"}
    return None


def yahoo_search(name: str, timeout: float | None = None) -> list[dict]:
    """Търсачката на Yahoo (v1/finance/search) → quotes. Вдига при провал — извиканият решава (graceful в resolve_all)."""
    url = config.COMPANY_TICKERS_SEARCH_URL.format(q=urllib.parse.quote(name))
    req = urllib.request.Request(url, headers=_UA)
    with urllib.request.urlopen(req, timeout=timeout or config.COMPANY_TICKERS_TIMEOUT_SEC) as r:
        return (json.loads(r.read().decode("utf-8", "replace")) or {}).get("quotes") or []


# ── имената в заглавието ────────────────────────────────────────────────────

_W = r"[A-Z0-9][\w&.+’'-]*"
_SUFFIX = (r"(?:Robotics|Robotix|Automation|Dynamics|Therapeutics|Pharmaceuticals?|Pharma|Bio[Pp]harma|Biopharmaceuticals?|Biosciences?|Biotherapeutics|Biologics|"
           r"Biotech|Bio|Biomedical|Medical|MedTech|Medtech|Oncology|Genomics|Genetics|Diagnostics|Vaccines|Technologies|Holdings|Group|Inc\.?|Corp\.?|Ltd\.?|Limited|Labs|"
           r"Aerospace|Motors|Semiconductors?|Airlines|Software|Networks|Electronics|Mining|Minerals|Industries|Capital|Financial|Energy)")
_SUFFIX_RX = re.compile(r"(?<![\w&.’'-])((?:" + _W + r"\s+){1,3}" + _SUFFIX + r")(?![\w’'-])")
# действие на компанията като подлог в началото на заглавието („Coinbase confirms …“, „Tiger Robot raises …“, „ClearOne and Vivani Medical Extend …“)
_VERBS = (r"raises|raised|secures|secured|acquires|acquired|to acquire|buys|to buy|completes|completed|closes|signs|inks|files|filed|announces|announced|launches|launched|"
          r"unveils|confirms|lands|agrees|partners|teams up|licenses|licensed|sells|to sell|prices|hires|appoints|names|debuts|shutters|to shutter|terminates|settles|sues|"
          r"posts|reports|invests|rolls out|expands|extend|extends|plans|lays off|cuts|taps|strikes|wins|receives|submits|seeks|starts|begins|opens|nets|bags|snaps up|"
          r"picks up|takes|adds|joins|exits|to exit|halts|pauses|delays|withdraws|ends|scraps|drops|surges|jumps|soars|falls|slumps|sinks|plunges|tumbles|rallies|climbs|"
          r"garners|turns to|nabs|bets|eyes|unveil|launch|announce|secure|raise|acquire|sign|complete|enter|enters|expand|wins|gets|obtains|earns|scores")
_SUBJ_RX = re.compile(r"^(?:(?:EXCLUSIVE|BREAKING|UPDATE\s*\d*|WATCH|VIDEO)\s*[:\-–]\s*|[^:;]{2,40}:\s+)?((?:" + _W + r")(?:\s+(?:" + _W + r"|&|and))*?)\s+(?i:" + _VERBS + r")\b")
# „Korean drugmaker Dong-A ST“, „robot-brain firm Robbyant“, „bank Sberbank“, „operator Launchnodes“
_ROLE_RX = re.compile(r"\b(?:startup|start-up|firm|company|maker|drugmaker|biotech|chipmaker|automaker|carmaker|developer|operator|exchange|bank|lender|insurer|unit|"
                      r"subsidiary|rival|giant|provider|miner|platform|brokerage)\s+((?:" + _W + r")(?:\s+" + _W + r"){0,2})")     # думата за ролята — с малка буква (не „Biotech Licensing Deals“)
# притежателно в началото + дума за дружество: „Anglo American's copper mine“, „Meituan's unit“; „Buffett's children“ — не
_POSS_RX = re.compile(r"^((?:" + _W + r")(?:\s+" + _W + r"){0,2})['’]s?\s+(?i:(?:\w+[- ])?(?:unit|subsidiary|firm|arm|stock|shares|CEO|chief|board|deal|bid|acquisition|"
                      r"merger|IPO|earnings|revenue|profit|sales|results|drug|vaccine|trial|app|platform|chips?|models?|robots?|humanoids?|mines?|plant|factory|"
                      r"business|division|venture|fund|exchange|bank)\b)")
_EXCH_RX = re.compile(r"\((?:NASDAQ|Nasdaq|NYSE(?: American)?|NYSEAMERICAN|AMEX|OTC|HKEX|HKG|TSXV?|TSX-V|CVE|ASX|LSE|LON|KOSDAQ|KRX|TYO|TSE)\s*:\s*([A-Z0-9.]{1,8})\)")
_PAREN_T = re.compile(r"\(([A-Z]{1,5})\)")
_DOLLAR_T = re.compile(r"(?<![\w$])\$([A-Z]{2,5})\b")
# INN наставки — името на лекарство, не на компания („Enzomenib meets primary endpoint“)
_DRUG = re.compile(r"(?i)^[a-z]{4,}(?:mab|nib|lib|parib|ciclib|stat|vir|cept|tide|glutide|cel|leucel|gene|siran|rsen|degib|mide|pril|sartan|azole|afil|oxacin|mycin|"
                   r"platin|taxel|rubicin|pegol|plase|grastim|mestane|rozole|lutamide|terone|tinib|zumab|ximab|umab|kinra|gimod|lisib|rsen|tug|fusp|amig|lukast|dronate)$")
_LEAD_STOP = {"in", "on", "at", "of", "for", "to", "from", "by", "with", "as", "into", "after", "and", "or", "vs", "the", "a", "an", "its", "their", "our", "how", "why",
              "what", "when", "where", "who", "is", "are", "was", "will", "can", "could", "should", "may", "new", "top", "best", "big", "major", "leading", "largest",
              "global", "expand", "expands", "expanded", "showcasing", "sell", "sells", "buy", "buys", "back", "backs", "boost", "boosts", "join", "joins", "meet", "meets",
              "inside", "exclusive", "breaking", "update", "watch", "video", "analysis", "opinion", "report", "stock", "stocks", "shares", "humanoid", "industrial",
              "surgical", "physical", "chinese", "korean", "japanese", "indian", "israeli", "european", "american", "british", "german", "french", "swiss", "us", "u.s.",
              "uk", "eu", "china", "china's", "korea", "japan", "says", "said", "amid", "over", "about", "this", "that", "these", "those", "more", "most", "first", "next",
              "ai-powered", "ai", "robot", "robots", "robotics", "startup", "firm", "company", "maker", "drugmaker", "biotech", "bank", "operator", "unit", "acquires",
              "acquire", "acquisition", "raises", "secures", "lands", "takes", "stake", "announces", "launches", "unveils", "completes", "signs", "inks", "files"}


def _not_company(words: list[str]) -> bool:
    """Място, личност, институция, издател, обща дума — не е компания (config.COMPANY_NOT_NAMES и местата на темите). Чиста функция."""
    from src import top_themes as tt
    up = [re.sub(r"['’]s$", "", w).strip(".,:;’'").upper() for w in words]
    if not up or all(w in tt._PLACES or w in config.COMPANY_NOT_NAMES or w in getattr(config, "THEME_NATIONALITIES", ()) or not w for w in up):
        return True
    if up[0] in config.COMPANY_NOT_NAMES or up[0] in tt._PLACES:                          # „US Treasury“, „Judge …“, „Trump aides“
        return True
    return len(up) == 1 and bool(_DRUG.match(up[0]))


def _clean_span(span: str) -> str | None:
    ws = span.split()
    q = getattr(config, "COMPANY_LEAD_QUALIFIER_RE", "")
    while ws and ((q and len(ws) > 1 and re.fullmatch(q, ws[0])) or ws[0].lower().strip(".,:;") in _LEAD_STOP or ws[0].upper() in config.COMPANY_NOT_NAMES or re.fullmatch(r"[\d.,]+[%MBKmbk]?|\d+(?:st|nd|rd|th)", ws[0])):
        ws = ws[1:]                                                                       # „$300M Digit 5 …“, „224M Ratel Robotics“ — сумата не е част от името
    while ws and ws[-1].lower() in ("and", "&", "of"):
        ws = ws[:-1]
    if not ws or _not_company(ws):
        return None
    fq = getattr(config, "COMPANY_SEC_FORM_RE", "")
    if fq and re.fullmatch(fq, " ".join(ws).strip(" ,.:;")):                                # „Form 6-K“ — формулярът на SEC, не компания
        return None
    if all(w.lower().strip(".,") in _GENERIC_ONLY | _LEGAL for w in ws):            # „BioPharma Co.“, „Pharma Co.“ — без име
        return None
    return re.sub(r"['’]s?$", "", " ".join(ws)).strip(" ,.:;-")


def _split_and(span: str) -> list[str]:
    return [p.strip() for p in re.split(r"\s+(?:and|&)\s+|,\s+", span) if p.strip()]


def norm_title(title: str | None) -> str:
    """Без издателя накрая („… - Reuters“) и без запетаята пред правната форма („Seer, Inc. Announces“ → „Seer Inc. Announces“). Дължината се пази не — позициите са в новия текст."""
    t = re.sub(r"\s+", " ", title or "").strip()
    t = re.sub(r"\s+[-–|]\s+[^-–|]{2,60}$", "", t)
    return re.sub(r",\s+(Inc\.?|Corp\.?|Ltd\.?|plc|PLC|LLC|S\.A\.|N\.V\.|AG|SE)(?=[\s,:;]|$)", r" \1", t)


_KNOWN_RX = (re.compile(r"(?<![\w&.-])(?:" + "|".join(re.escape(n) for n in sorted(config.COMPANY_KNOWN_NAMES, key=len, reverse=True)) + r")(?![\w&-])")
             if getattr(config, "COMPANY_KNOWN_NAMES", None) else None)


def extract(title: str | None, lower_words: set[str] | None = None) -> list[dict]:
    """
    Кандидатите за компания в заглавието (без познатите — тях намира extract_known) → [{"name", "pos", "how"}] по реда на поява. how: suffix (име + Robotics /
    Therapeutics / Inc …), subject (подлог на действие в началото), role („firm Robbyant“), possessive („X's unit …“), symbol (тикър с борса / „$ALM“ / „(INCY)“).
    lower_words — думите, срещани с малка буква в пула (единична дума, която е и обща — „Gold“, „Bitcoin“, „Drugmakers“ — не е име). Чиста функция.
    """
    t = norm_title(title)
    out: list[dict] = []

    def add(name, pos, how):
        if not name:
            return
        k = tokens(name)
        if not k:
            return
        if len(name.split()) == 1 and how in ("subject", "possessive") and lower_words and name.lower() in lower_words:
            return
        for o in out:
            ok = tokens(o["name"])
            if ok == k or (set(k) <= set(ok) and o["how"] != "symbol"):                  # същото или част от вече намерено
                return
            if set(ok) < set(k) and o["how"] != "symbol":                               # по-дългото печели („Micropolis“ → „Micropolis Robotics“)
                o.update(name=name, pos=min(o["pos"], pos), how=how)
                return
        out.append({"name": name, "pos": pos, "how": how})

    for m in _EXCH_RX.finditer(t):
        add(m.group(1), m.start(), "symbol")
    for m in _SUFFIX_RX.finditer(t):
        add(_clean_span(m.group(1)), m.start(1), "suffix")
    m = _SUBJ_RX.match(t)
    if m:
        for p in _split_and(m.group(1)):
            if "(" not in p and len(p.split()) <= 3:                                       # „Juventas CAR T-Cell Leukemia Therapy Garners …“ — не се знае къде свършва името
                add(_clean_span(p), m.start(1) + max(0, m.group(1).find(p)), "subject")
    vq = getattr(config, "COMPANY_PRODUCT_VERSION_RE", "")
    for m in _KNOWN_RX.finditer(t) if _KNOWN_RX else ():
        if vq and re.match(vq, t[m.end():]):                                              # „Gemini 4 AI code“ — продукт с версия, не компанията
            continue
        nm = m.group(0)
        if _own_tail(t, m.end()):                                                          # „Samsung Bioepis’ SB27“ — името е „Samsung Bioepis“
            nm += re.match(r"\s+[A-Z][\w.&-]*", t[m.end():]).group(0)
        add(re.sub(r"['’]s?$", "", nm), m.start(), "known")
    for m in _ROLE_RX.finditer(t):
        add(_clean_span(m.group(1)), m.start(1), "role")
    m = _POSS_RX.match(t)
    if m:
        add(_clean_span(m.group(1)), 0, "possessive")
    return sorted(out, key=lambda x: x["pos"])


def _parent_in(title: str, name: str) -> str | None:
    """Майката от самото заглавие: „Ant Group's robot-brain firm Robbyant“, „Alibaba's Robotics Unit Robbyant“, „Robbyant, a unit of Ant Group“. Чиста функция."""
    n = re.escape(name)
    m = re.search(r"((?:" + _W + r")(?:\s+" + _W + r"){0,2})['’]s?\s+(?:[\w-]+\s+){0,2}(?i:unit|subsidiary|arm|firm|division|affiliate)\s+" + n + r"\b", title or "")
    if not m:
        m = re.search(n + r",?\s+(?:a\s+)?(?i:unit|subsidiary|arm|division|affiliate)\s+of\s+((?:" + _W + r")(?:\s+" + _W + r"){0,2})", title or "")
    if not m:                                                                          # „Nomura agrees to sell crypto subsidiary Laser Digital to Marex“ — подлогът е майката
        m = re.match(r"\s*((?:" + _W + r")(?:\s+" + _W + r"){0,2})\s+(?:agrees|plans|moves|seeks|looks|is|to)\b[^.;:]{0,40}?\b(?:its\s+)?(?:[\w-]+\s+)?(?i:unit|subsidiary|arm|division|affiliate)\s+"
                     + n + r"\b", title or "")
    if m:
        p = _clean_span(m.group(1))
        return p if p and tokens(p) != tokens(name) else None
    return None


def _private_in(title: str, name: str) -> str | None:
    """Доказателство от заглавието, че компанията не се търгува (COMPANY_PRIVATE_RE; оценка — само заедно с финансиране). Чиста функция."""
    t = re.sub(r"\s+", " ", title or "")
    m = re.search(r"(?i)(?<![\w-])" + re.escape(name) + r"(?:['’]s)?(?![\w])", t)
    if not m:
        return None
    if re.search(config.COMPANY_PRIVATE_NEAR_RE, t[:m.start()]) or re.match(r"(?i),?\s+an?\s+(?:[\w-]+\s+){0,2}start-?up\b", t[m.end():]):
        return title                                                                      # „startup Tiger Robot“, „IPO-aspirant Pudu Robotics“, „X, a Chinese startup“
    lead = re.sub(r"^(?:[A-Z][\w.]*['’]s\s+|(?:EXCLUSIVE|BREAKING)\s*:\s*)", "", t[:m.start()]).strip()
    if lead:                                                                              # само когато компанията е подлогът (началото на заглавието)
        return None
    if re.search(config.COMPANY_PRIVATE_RE, t):
        return title
    if re.search(r"(?i)\bvalu(?:ed|ation)\b", t) and re.search(r"(?i)\b(?:raises?|raised|secures?|secured|funding|round|financing)\b", t):
        return title
    return None


# ── фактите, кешът, търсенето ────────────────────────────────────────────────

def fact(name: str) -> dict | None:
    """config.COMPANY_FACTS по името (без регистъра и правната форма). Чиста функция."""
    k = tokens(name)
    for n, f in (config.COMPANY_FACTS or {}).items():
        if tokens(n) == k:
            return {**f, "fact": n}
    return None


def _cache_path() -> str:
    return os.path.join(config.DATA_DIR, config.COMPANY_TICKERS_CACHE_NAME)


def load_cache() -> dict:
    try:
        with open(_cache_path(), encoding="utf-8") as f:
            d = json.load(f)
        return d if d.get("schema") == CACHE_SCHEMA else {"schema": CACHE_SCHEMA, "names": {}}
    except Exception:
        return {"schema": CACHE_SCHEMA, "names": {}}


def save_cache(cache: dict) -> None:
    try:
        os.makedirs(config.DATA_DIR, exist_ok=True)
        tmp = _cache_path() + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(cache, f, ensure_ascii=False, indent=0, sort_keys=True)
        os.replace(tmp, _cache_path())
    except Exception as e:
        print(f"[company_tickers] кешът не се записа: {type(e).__name__}: {e}")


def _fresh(rec: dict | None, today: dt.date) -> bool:
    if not rec or rec.get("status") not in config.COMPANY_TICKERS_TTL_DAYS:
        return False
    try:
        return (today - dt.date.fromisoformat(rec["checked"])).days <= config.COMPANY_TICKERS_TTL_DAYS[rec["status"]]
    except Exception:
        return False


def _key(name: str, sector: str | None = None) -> str:
    return " ".join(tokens(name)) + (f"|{sector}" if sector else "")


def resolve_all(names: list[str], today: str, *, cache: dict | None = None, search=None, budget_sec: float | None = None, sector: str | None = None,
                evidence: list[str] | None = None, workers: int | None = None) -> tuple[dict, dict]:
    """
    Имената без познат тикър → {име: запис} през търсачката на Yahoo (паралелно, с кеш и таван на времето). evidence — заглавията на деня (доказателство за частна).
    → (записите, диагностика {"searched", "cached", "unchecked": [...], "errors": {...}, "seconds"}). Мрежа / таван → "unchecked" (без кеш). Мутира cache.
    """
    from concurrent.futures import ThreadPoolExecutor
    day = dt.date.fromisoformat(today)
    cache = cache if cache is not None else {"schema": CACHE_SCHEMA, "names": {}}
    store = cache.setdefault("names", {})
    search = search or yahoo_search
    t0 = time.monotonic()
    limit = config.COMPANY_TICKERS_BUDGET_SEC if budget_sec is None else budget_sec
    out, diag, todo = {}, {"searched": 0, "cached": 0, "unchecked": [], "errors": {}, "seconds": 0.0}, []
    for n in dict.fromkeys(names):
        rec = store.get(_key(n, sector))
        if _fresh(rec, day):
            out[n] = dict(rec)
            diag["cached"] += 1
            ev = next((e for e in evidence or [] if _private_in(e, n)), None) if rec.get("status") == "not_found" else None
            if ev:                                                                  # „не е намерен“ от кеша, а днес има доказателство, че не се търгува
                out[n] = store[_key(n, sector)] = {**rec, "status": "private", "evidence": ev, "checked": today}
        else:
            todo.append(n)
    lock = threading.Lock()

    def one(n):
        left = limit - (time.monotonic() - t0)
        if left <= 0.5:
            return n, None, "таванът на времето"
        try:
            qs = search(n, timeout=min(config.COMPANY_TICKERS_TIMEOUT_SEC, left))
        except Exception as e:
            return n, None, f"{type(e).__name__}"
        return n, qs, None

    if todo and limit > 0:
        ex = ThreadPoolExecutor(max_workers=max(1, workers or config.COMPANY_TICKERS_WORKERS))
        futs = [ex.submit(one, n) for n in todo]
        for f in futs:
            try:
                n, qs, err = f.result(timeout=max(0.1, limit - (time.monotonic() - t0) + config.COMPANY_TICKERS_TIMEOUT_SEC))
            except Exception as e:
                continue
            with lock:
                if err:
                    diag["unchecked"].append(n)
                    diag["errors"][n] = err
                    continue
                diag["searched"] += 1
                got = pick(qs, n, sector if sector in ("Healthcare",) else None, industry=sector)        # контекстът: „Healthcare“ (биотехът) / „robotics“
                if not got:
                    ev = next((e for e in evidence or [] if _private_in(e, n)), None)
                    got = {"status": "private", "evidence": ev} if ev else {"status": "not_found"}
                got.update(checked=today, src="yahoo")
                store[_key(n, sector)] = got
                out[n] = dict(got)
        ex.shutdown(wait=False, cancel_futures=True)
    for n in todo:
        if n not in out and n not in diag["unchecked"]:
            diag["unchecked"].append(n)
            diag["errors"].setdefault(n, "таванът на времето")
    diag["seconds"] = round(time.monotonic() - t0, 1)
    return out, diag


# ── записът на реда ─────────────────────────────────────────────────────────

def _hits_pos(title: str, matchers: list, lower: set | None = None) -> list[tuple[int, int, str]]:
    """Нашите имена (news_aggregator.priority_matchers) с мястото им → [(начало, край, тикър)]; частичното име — без чужда съседна дума (17.12, Г2)."""
    from src import news_aggregator as na
    out = []
    for tk, rx in matchers or []:
        for m in rx.finditer(title or ""):
            part = bool(m.groupdict().get("part"))
            if part and na._foreign_neighbor(title, m.start("part"), m.end("part")):
                continue
            if m.start() and title[m.start() - 1] in "-‐–/":
                continue
            txt = re.sub(r"['’]s$", "", m.group(0))
            ws = txt.split()
            if all(w.upper().strip(".,") in _places_up() | config.COMPANY_NOT_NAMES for w in ws):
                continue                                                                  # „China's factory slump“ ≠ China Leadshine (кошницата на роботиката)
            if part and len(ws) == 1 and ((lower and ws[0].lower() in lower) or ws[0].upper() in config.COMPANY_PARTIAL_STOP):
                continue                                                                  # „Core inflation“ ≠ Core & Main — първата дума е и обща дума в пула
            if txt == tk and not re.match(r"\s*(?:stock|shares)\b", title[m.end():], re.I) and not re.search(r"\$\s*$", title[:m.start()]):
                continue                                                                  # голият тикър: „(MAA)“ — заявление в ЕС, не Mid-America; „AGLT Stock“ — да
            out.append((m.start(), m.end(), tk))
            break
    return sorted(out, key=lambda x: (-(x[1] - x[0]), x[0]))                              # „Doosan Robotics“ (454910.KS) преди „Doosan“ (000150.KS)


def _places_up() -> set[str]:
    from src import top_themes as tt
    return set(tt._PLACES) | set(getattr(config, "THEME_NATIONALITIES", ()))


def companies_of(title: str | None, *, known: list | None = None, known_names: dict | None = None, ours: set | None = None, lower_words: set | None = None,
                 sec: dict | None = None) -> list[dict]:
    """
    Компаниите в едно заглавие (до COMPANY_TICKERS_MAX_PER_ROW, по реда на поява), без търсачката: [{"name", "ticker"?, "status", "ours", "src", "parent"?}];
    непознатите — status "search" (решава resolve_all). known — [(тикър, regex)] на нашите имена (универсът, наблюдаваните, кошниците); known_names — {тикър: име}.
    Чиста функция.
    """
    t = norm_title(title)
    found: list[dict] = []
    spans: list[tuple[int, int]] = []

    def taken(a, b):
        return any(a < y and x < b for x, y in spans)

    for f_name in sorted(config.COMPANY_FACTS or {}, key=len, reverse=True):       # фактите — първи („Google“ → Alphabet, „TikTok“ → ByteDance)
        m = re.search(r"(?<![\w&-])" + re.escape(f_name) + r"(?:['’]s)?(?![\w&-])", t, re.I if f_name.isupper() is False else 0)
        if m and not taken(m.start(), m.end()) and (m.group(0)[:1].isupper() or m.group(0)[:1].isdigit()) and not _own_tail(t, m.end()):
            spans.append((m.start(), m.end()))
            found.append({"pos": m.start(), "name": f_name, **_from_fact(f_name, fact(f_name), ours)})
    for a, b, tk in _hits_pos(t, known or [], lower_words):
        if taken(a, b):
            continue
        spans.append((a, b))
        nm = re.sub(r"['’]s$", "", t[a:b]).strip()
        found.append({"pos": a, "name": nm if not re.fullmatch(r"\$?[A-Z]{1,5}", nm) else (known_names or {}).get(tk) or tk, "ticker": tk, "status": "listed",
                      "ours": tk in (ours or set()), "src": "наши имена"})
    for m in _DOLLAR_T.finditer(t):
        if not taken(m.start(), m.end()):
            spans.append((m.start(), m.end()))
            found.append({"pos": m.start(), "name": (known_names or {}).get(m.group(1)) or m.group(1), "ticker": m.group(1), "status": "listed",
                          "ours": m.group(1) in (ours or set()), "src": "заглавието"})
    for c in extract(t, lower_words):
        a = c["pos"]
        b = a + len(c["name"])
        if taken(a, b) or any(tokens(c["name"]) and set(tokens(c["name"])) <= set(tokens(x["name"])) for x in found):
            continue
        spans.append((a, b))
        if c["how"] == "symbol":
            continue
        tail = t[b:b + 14]
        sym = _PAREN_T.match(tail.strip()) if tail.strip().startswith("(") else None
        f = fact(c["name"])
        if f:
            found.append({"pos": a, "name": c["name"], **_from_fact(c["name"], f, ours)})
            continue
        if sym:                                                                           # „Incyte (INCY)“, „Alibaba’s (BABA)“ — тикърът до името
            found.append({"pos": a, "name": c["name"], "ticker": sym.group(1), "status": "listed", "ours": sym.group(1) in (ours or set()), "src": "заглавието"})
            continue
        ex = _EXCH_RX.match(t[b:].lstrip(" ,"))
        if ex:
            found.append({"pos": a, "name": c["name"], "ticker": _yahoo_sym(ex.group(0), ex.group(1)), "status": "listed", "ours": False, "src": "заглавието"})
            continue
        s = _sec_hit(c["name"], sec)
        if s:
            found.append({"pos": a, "name": c["name"], "ticker": s, "status": "listed", "ours": s in (ours or set()), "src": "SEC"})
            continue
        parent = _parent_in(t, c["name"])
        found.append({"pos": a, "name": c["name"], "status": "search", "ours": False, "how": c["how"], **({"parent_hint": parent} if parent else {})})
    found.sort(key=lambda x: x["pos"])
    seen, res = set(), []
    for x in found:
        k = x.get("ticker") or " ".join(tokens(x["name"]))
        if k in seen:
            continue
        seen.add(k)
        res.append({k2: v for k2, v in x.items() if k2 != "pos"})
    return res[:config.COMPANY_TICKERS_MAX_PER_ROW]


def _title_case(t: str) -> bool:
    ws = [w for w in re.findall(r"[A-Za-z][\w'’-]{3,}", t)]
    return bool(ws) and sum(w[0].isupper() for w in ws) / len(ws) >= 0.7


def _own_tail(t: str, end: int) -> bool:
    """След познатото име — още дума с главна буква, която не е неутрална („Samsung Bioepis“ ≠ Samsung Electronics); в заглавие с главни букви — не се гледа."""
    from src import news_aggregator as na
    if _title_case(t) or re.match(r"['’]s?\b", t[end:]):
        return False
    m = re.match(r"\s+([A-Z][\w.&'’-]*)", t[end:])
    return bool(m) and m.group(1).rstrip(".’'").upper() not in na._NEUTRAL_NEIGHBOR and m.group(1).rstrip(".’'").upper() not in config.COMPANY_NOT_NAMES


def _yahoo_sym(text: str, sym: str) -> str:
    """„(TSXV: PNG)“ → PNG.V; „(HKEX: 9660)“ → 9660.HK; американските — както са. Чиста функция."""
    ex = re.match(r"\(\s*([A-Za-z-]+(?: American)?)", text).group(1).upper()
    suf = {"TSX": ".TO", "TSXV": ".V", "TSX-V": ".V", "CVE": ".V", "ASX": ".AX", "LSE": ".L", "LON": ".L", "HKEX": ".HK", "HKG": ".HK", "KOSDAQ": ".KQ", "KRX": ".KS",
           "TYO": ".T", "TSE": ".T"}.get(ex)
    if suf and suf == ".HK" and sym.isdigit():
        sym = sym.zfill(4)
    return sym + suf if suf else sym


_SEC_IDX: dict = {}


def _sec_index(sec: dict) -> dict:
    """{първата дума: [(име, тикър)]} — веднъж за картата (7 955 имена)."""
    k = id(sec)
    if _SEC_IDX.get("id") != k:
        idx: dict = {}
        for n, t in sec.items():
            ws = tokens(n)
            if ws and "adr" not in n.lower():                                             # „horizon robotics incadr“ — ADR извън борсата, не домашният запис
                idx.setdefault(ws[0], []).append((n, t))
        _SEC_IDX.clear()
        _SEC_IDX.update(id=k, idx=idx)
    return _SEC_IDX["idx"]


def _sec_hit(name: str, sec: dict | None) -> str | None:
    """Картата на SEC {нормализирано име: тикър} — само с пълна сверка (т. 36; до 02.01 в биотеха — първата дума). Чиста функция."""
    k = tokens(name)
    if not sec or not k:
        return None
    hits = [t for n, t in _sec_index(sec).get(k[0], []) if name_match(name, n)]
    if len(set(hits)) != 1 or re.fullmatch(r"[A-Z]{4}[FY]", hits[0]):                   # чуждото дружество в SEC е извънборсовият запис (BYDDF, RICFY) — домашната борса дава Yahoo
        return None
    return hits[0]                                      # две различни дружества със същото име — не се гадае


def _from_fact(name: str, f: dict | None, ours: set | None) -> dict:
    f = f or {}
    if f.get("ticker"):
        return {"ticker": f["ticker"], "status": "listed", "ours": f["ticker"] in (ours or set()), "src": "config"}
    if f.get("parent"):
        pt = f.get("parent_ticker")
        return {"status": "part", "parent": f["parent"], **({"parent_ticker": pt} if pt else {}), "ours": bool(pt and pt in (ours or set())), "src": "config"}
    if f.get("private"):
        return {"status": "private", "ours": False, "src": "config", "evidence": f.get("src")}
    return {"status": "not_found", "ours": False, "src": "config"}


def name_only(name: str, *, known: list | None = None, ours: set | None = None, sec: dict | None = None) -> list[dict]:
    """т. 7: едно име (ново име в темата) → [запис]: фактите → нашите имена (цялото име) → SEC (пълна сверка) → търсачката ("search"). Чиста функция."""
    n = re.sub(r"^\$", "", (name or "").strip())
    if not n:
        return []
    f = fact(n)
    if f:
        return [{"name": n, **_from_fact(n, f, ours)}]
    for a, b, tk in _hits_pos(n, known or []):
        if a == 0 and b >= len(n.rstrip(".")):
            return [{"name": n, "ticker": tk, "status": "listed", "ours": tk in (ours or set()), "src": "наши имена"}]
    s = _sec_hit(n, sec)
    if s:
        return [{"name": n, "ticker": s, "status": "listed", "ours": s in (ours or set()), "src": "SEC"}]
    return [{"name": n, "status": "search", "ours": False, "how": "name"}]


def finish(cs: list[dict], resolved: dict, ours: set | None = None) -> list[dict]:
    """Непознатите ("search") → записа от resolve_all; майка от заглавието → "part" (майката — през фактите / записа, ако е позната). Чиста функция."""
    out = []
    for c in cs or []:
        if c.get("status") != "search":
            out.append(c)
            continue
        r = resolved.get(c["name"])
        base = {"name": c["name"], "ours": False}
        if r is None:
            out.append({**base, "status": "unchecked"})
            continue
        if r.get("status") == "listed":
            out.append({**base, "ticker": r["ticker"], "status": "listed", "ours": r["ticker"] in (ours or set()), "src": "Yahoo", "exchange": r.get("exchange")})
            continue
        ph = c.get("parent_hint")
        if ph:
            pf = fact(ph)
            pr = resolved.get(ph) or {}
            pt = (pf or {}).get("ticker") or (pr.get("ticker") if pr.get("status") == "listed" else None)
            if pt or (pf or {}).get("private") or pr.get("status") == "private":
                out.append({**base, "status": "part", "parent": ph, **({"parent_ticker": pt} if pt else {}), "src": "заглавието"})
                continue
        out.append({**base, "status": r.get("status") or "not_found", "src": "Yahoo", **({"evidence": r["evidence"]} if r.get("evidence") else {})})
    return out


def tick(c: dict) -> str | None:
    """Само скобата (т. 7 — „Ново име в темата“): „1236.HK“, „RICFY, OTC“ (само извънборсов запис в Yahoo), „част от Ant Group, не се търгува“, „без тикър“,
    „тикър: не е намерен“; непровереното — None. Чиста функция."""
    st = c.get("status")
    if st == "listed" and c.get("ticker"):
        otc = ", OTC" if str(c.get("exchange") or "") in config.COMPANY_OTC_EXCHANGES else ""     # Yahoo дава само извънборсовия запис (Recordati → RICFY) — казва се
        return f"{c['ticker']}{otc}{', наш' if c.get('ours') else ''}"
    if st == "part":
        pt = c.get("parent_ticker")
        return f"част от {c['parent']}, {pt}" if pt else f"част от {c['parent']}, не се търгува"
    return {"private": "без тикър", "not_found": "тикър: не е намерен"}.get(st)


def label(c: dict) -> str | None:
    """Текстът до името (т. 35): „Google (GOOGL)“, „Coinbase (COIN, наш)“, „Robbyant (част от Ant Group, не се търгува)“, „Pudu Robotics (без тикър)“,
    „Tiger Robot (тикър: не е намерен)“; непровереното — None (редът излиза без тикър). Чиста функция."""
    n, t = re.sub(r"\s+(?:Inc\.?|Corp\.?|Ltd\.?|plc|PLC|LLC)$", "", c.get("name") or ""), tick(c)
    return f"{n} ({t})" if t else None


def text(cs: list[dict] | None) -> str:
    """Всички компании на реда — „Google (GOOGL) · Meta (META)“. Чиста функция."""
    return " · ".join(x for x in (label(c) for c in cs or []) if x)


# ── целият бриф ─────────────────────────────────────────────────────────────

def lower_words(titles: list[str] | None) -> set[str]:
    """Думите, срещани с малка буква в заглавията на деня — единична дума, която е и обща („gold“, „bitcoin“, „drugmakers“), не е име. Чиста функция."""
    return {w.lower() for t in titles or [] for w in re.findall(r"(?<![\w'’-])[a-z][a-z'’-]+\b", t or "")}


def known_matchers(names: dict | None, extra: list[dict] | None = None) -> tuple[list, dict]:
    """Нашите имена (универсът, наблюдаваните) + кошниците / криптото → ([(тикър, regex)], {тикър: име}). Чиста функция."""
    from src import news_aggregator as na
    ents = [{"ticker": t, "name": n} for t, n in (names or {}).items() if t and n]
    ents += [e for e in extra or [] if e.get("ticker") and e.get("name")]
    return na.priority_matchers(ents), {e["ticker"]: e["name"] for e in ents}


def annotate(groups: list[tuple], today: str, *, names: dict | None = None, extra: list[dict] | None = None, pool_titles: list[str] | None = None, search=None,
             budget_sec: float | None = None, cache: dict | None = None, save: bool = True, sec: dict | None = None, ours_all: set | None = None) -> dict:
    """
    т. 35: всеки ред с компания → row["companies"] (до 3; label / text — текстът). groups — [(раздел, редове, дейност | None, полето на заглавието)];
    дейност — „Healthcare“ за биотеха (т. 36 — сверката и на дейността). Една заявка за име в пускането (кеш data/company_tickers.json), паралелно, таван на времето;
    провал → името излиза без тикър, в диагностиката — кои не са проверени. Мутира редовете. → диагностиката (brief["company_tickers"]).
    """
    t0 = time.monotonic()
    km, kn = known_matchers(names, extra)
    lw = lower_words(pool_titles)
    cache = cache if cache is not None else load_cache()
    if sec is None:
        try:
            with open(os.path.join(config.DATA_DIR, "sec_tickers.json"), encoding="utf-8") as f:
                sec = (json.load(f) or {}).get("map") or {}
        except Exception:
            sec = {}
    plan, want = [], {}
    for sec_name, rows, sector, fld in groups:
        for r in rows or []:
            if not isinstance(r, dict):
                continue
            ours = set(r.get("ours") or []) | set(ours_all or ())                          # „наш“ — същото като в „Значими новини“ (картите, книгите, наблюдаваните)
            if fld == "name":                                                             # т. 7: „Ново име в темата“ — самото име, не заглавие
                cs = name_only(r.get("name") or "", known=km, ours=ours, sec=sec)
            else:
                cs = companies_of(r.get(fld) or "", known=km, known_names=kn, ours=ours, lower_words=lw, sec=sec)
                if config.COMPANY_TICKERS_FROM_ALSO and sec_name in ("robotics", "biotech") and len(cs) < config.COMPANY_TICKERS_MAX_PER_ROW:
                    # 02.01.2027 (т. 27): историята е редът — и компаниите от заглавията на другите издатели на същата история (сливането в news_quality: „Arbutus …
                    # in Moderna Litigation“ до „Moderna avoids $1.3 billion …“), след своите; майката на вече показана дъщерна — не отново. Само в двете теми:
                    # в „Значими новини“ „also“ не е непременно същата история (темата „Musk“ — NYT, SpaceX, Anthropic от други заглавия)
                    key = lambda c: c.get("ticker") or " ".join(tokens(c.get("name")))
                    have = {key(c) for c in cs} | {" ".join(tokens(c.get("parent"))) for c in cs if c.get("parent")} | {c.get("parent_ticker") for c in cs if c.get("parent_ticker")}
                    for a in r.get("also") or []:
                        for c in companies_of((a.get("headline") or a.get("title") or "") if isinstance(a, dict) else "", known=km, known_names=kn, ours=ours,
                                              lower_words=lw, sec=sec):
                            if key(c) not in have and len(cs) < config.COMPANY_TICKERS_MAX_PER_ROW:
                                have.add(key(c)); cs.append(c)
            plan.append((r, cs, sector, ours))
            for c in cs:
                if c.get("status") == "search":
                    want.setdefault(sector, []).append(c["name"])
                    if c.get("parent_hint") and not fact(c["parent_hint"]):
                        want[sector].append(c["parent_hint"])
    evid = list(pool_titles or []) + [x for _, rows, _, fld in groups for r in rows or [] if isinstance(r, dict)
                                      for x in [r.get(fld) or "", r.get("headline") or ""] + [a.get("headline") or a.get("title") or "" for a in r.get("also") or [] if isinstance(a, dict)]
                                      + [a.get("title") or "" for a in r.get("items") or r.get("rows") or [] if isinstance(a, dict)]]
    res, diag = {}, {"searched": 0, "cached": 0, "unchecked": [], "errors": {}}
    left = config.COMPANY_TICKERS_BUDGET_SEC if budget_sec is None else budget_sec
    for sector, ns in want.items():
        got, d = resolve_all(ns, today, cache=cache, search=search, budget_sec=max(0.0, left - (time.monotonic() - t0)), sector=sector, evidence=evid)
        res[sector] = got
        diag["searched"] += d["searched"]; diag["cached"] += d["cached"]; diag["unchecked"] += d["unchecked"]; diag["errors"].update(d["errors"])
    n_rows = n_with = 0
    for r, cs, sector, ours in plan:
        r["companies"] = finish(cs, res.get(sector) or {}, ours)
        n_rows += 1
        n_with += bool(r["companies"])
    if save and (diag["searched"] or diag["unchecked"]):
        save_cache(cache)
    by = {}
    for r, _, _, _ in plan:
        for c in r["companies"]:
            by[c["status"]] = by.get(c["status"], 0) + 1
    return {"rows": n_rows, "with_company": n_with, "by_status": by, "searched": diag["searched"], "cached": diag["cached"],
            "unchecked": sorted(set(diag["unchecked"])), "errors": diag["errors"], "seconds": round(time.monotonic() - t0, 1)}


def _pool_titles(pool: list | None) -> list[str]:
    return [(r.get("title") or r.get("headline") or "") if isinstance(r, dict) else (r[2] if isinstance(r, (list, tuple)) and len(r) > 2 else str(r)) for r in pool or []]


def memory_titles() -> list[str]:
    """Заглавията от паметта на темите (data/robotics_news.json — по име и ден) — доказателство, че компания не се търгува („IPO-aspirant Pudu Robotics“, 22.12)."""
    try:
        with open(os.path.join(config.DATA_DIR, "robotics_news.json"), encoding="utf-8") as f:
            d = json.load(f) or {}
        return [v.get("h") for day in (d.get("days") or {}).values() if isinstance(day, dict) for v in day.values() if isinstance(v, dict) and v.get("h")]
    except Exception:
        return []


def annotate_brief(today: str, *, news=None, crypto=None, robotics=None, biotech=None, watch=None, themes=None, names=None, pool=None, search=None,
                   budget_sec: float | None = None, field_news: str = "headline", ours_extra=None) -> dict:
    """
    Сутрешният бриф: Значими новини, Топ теми / Още теми, Роботика (историите, списъкът, новите имена), Биотехнологии (събитията, новините — дейността Healthcare),
    Крипто, наблюдаваните (заглавията). Нашите имена — универсът и наблюдаваните (names), кошниците, големите фармацевти. Мутира редовете. → диагностиката.
    """
    rob, bio = robotics or {}, biotech or {}
    rn = rob.get("news") or {}
    extra = [{"ticker": m.get("ticker") or m.get("yahoo"), "name": m.get("name")} for m in rob.get("members") or [] if m.get("ticker") or m.get("yahoo")]
    extra += [{"ticker": m.get("ticker"), "name": m.get("name")} for m in bio.get("members") or [] if m.get("ticker")]
    extra += [{"ticker": t, "name": n} for n, t in (config.BIOTECH_BIG_PHARMA or {}).items() if t]
    watch_items = [x for w in watch or [] if isinstance(w, dict) for x in (w.get("news") or []) + (w.get("news_old") or []) if isinstance(x, dict)]
    groups = [("news", news or [], None, field_news), ("themes", themes or [], None, "headline"),
              ("robotics", list(rn.get("stories") or []) + list(rn.get("list") or []), "robotics", "headline"),
              ("robotics_names", rob.get("new_names") or [], "robotics", "name"),
              ("biotech", list(bio.get("events") or []) + list((bio.get("news") or {}).get("list") or []), "Healthcare", "headline"),
              ("crypto", (crypto or {}).get("items") or [], None, "headline"), ("watch", watch_items, None, "title")]
    ours_all = {t for r in news or [] if isinstance(r, dict) for t in r.get("ours") or []} | {w.get("ticker") for w in watch or [] if isinstance(w, dict) and w.get("ticker")}
    ours_all |= set(ours_extra or ())                                                     # карето в 15:05 — „наш“ както сутринта (сутрешните новини и наблюдаваните)
    return annotate(groups, today, names=names, extra=extra, pool_titles=_pool_titles(pool) + memory_titles(), search=search, budget_sec=budget_sec, ours_all=ours_all)

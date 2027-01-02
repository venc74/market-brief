"""
fixes-2812 (т. 4, 24.12.2026): новините в „Роботика“ и „Биотехнологии“ — КАЧЕСТВО, НЕ БРОЙКА. ROBOTICS_LIST_MAX / BIOTECH_LIST_MAX (10) — само таван, никога цел:
на 24.12 десетте реда на роботиката бяха и „Stock in Focus“ (Kalkine), две раздавания на RSU на мениджъри, „Canopy Compute and the AI revolution“ (не е по темата),
„… explains Toyota“, „… says Interact Analysis“; в биотеха — „Where does Duchenne drug research go from here?“, „Is It a Stock to Avoid or a Buy …?“.

Правилата — само от кода, без AI:
  1. по темата — дума от речника или име от кошницата (и за специализираните сайтове — The Robot Report / Robotics & Automation News не са „по темата“ сами по себе си);
  2. вън — мнения и общи статии (въпрос, „in focus“, „explains“, „…, says Анализатор“, класации, прогнози), раздаване на акции на мениджъри (RSU, опции, „inducement“),
     стара история с нова статия (същите думи като ред, показан в брифа от последните NEWS_QUALITY_REPEAT_DAYS дни);
  3. поне едно от трите: (а) ≥ NEWS_QUALITY_MIN_PUBLISHERS независими издателя (Kalkine Media и kalkine.com — един: pub_key); (б) конкретно събитие при назована компания —
     поръчка, договор, придобиване, финансиране, нов продукт или внедряване, резултат от изпитване, решение на регулатор, забрана, изтегляне; (в) движение на акцията
     ≥ NEWS_QUALITY_MOVE_PCT в сесия, отворила СЛЕД новината (biotech.move_after — едно правило за двата блока и за събитията на биотеха).
Ред: движението, броят издатели, после най-новото. Което не минава — в одита, с причината; нищо не минава → „няма съществени новини“.

fixes-2812-б (24.12.2026, решение на Венци след прегледа): „поне едно от трите“ беше твърде меко — таванът от 10 се пълнеше всеки ден. От NEWS_QUALITY_STRICT:
  т. 1 — сама минава САМО голямата новина (big_kind): решение на FDA или друг регулатор, резултат от фаза 2 / 3, придобиване, поръчка / договор / финансиране с обявена
         сума ≥ NEWS_QUALITY_BIG_USD (money_usd), забрана или изтегляне; всичко друго — NEWS_QUALITY_NEED (2) от трите; движението само по себе си не стига (Teradyne −8.3%
         до стара статия, 22.12); вън — коментарите за цената на акцията (price_talk: „Cools Off“, „Rebounds“, „Soars 24% on upbeat update“, „Jumps 22% After Citi Reiterates Buy“)
         и сделките с дялове на фондове / акционери (stake_deal: „DCVC VI Sells 400,000 Agility Robotics Shares“, „Michael Klein Reports 5.19% … Stake“);
  т. 2 — издател от NEWS_REPRINT_SOURCES (The Robot Report връща стари статии с нова дата; датата на статията не е достъпна без заобикаляне) — без втори издател не е нова.
"""
import re
import datetime as dt

import config

# 2. мнения и общи статии — по заглавието
_OPINION = re.compile(
    r"^(?:Opinion|Analysis|Commentary|Column|Editorial|Podcast|Webinar|Video|Watch|Interview|Q&A|Explainer|Guide|Readout|Key facts|Which|Why|What|How|Is|Are|Should|Could|"
    r"Can|Will|Would|Do|Does|Here['’]s|Here is|Inside|Meet|The (?:future|rise|state|case|age|road) of)\b|\?|"
    r"^\d+\s|\b(?:top|best)\s+\d+\b|\bstocks? to (?:buy|watch)\b|\bin focus\b|\bstock forecast\b|\b(?:under|over)valued\b|\binvestment case\b|\bprice target\b|"
    r"\b(?:stretched|rich|lofty|cheap|fair) valuation\b|\bvaluation (?:check|concerns?|questions?|looks)\b|\b(?:stock analysis|news headlines|stock price|share price|stock quote)\b|"
    r"^News:|:\s*(?:[A-Z][\w.&’'-]*(?:\s[A-Z][\w.&’'-]*)?,\s*){2,}|^(?:[A-Z][\w.&’'-]*,\s*){3,}|\bhighlight\b.{0,40}\bcatalysts\b|\b(?:roundup|round-up|week in review|winners and losers)\b|"
    r"\bexplains?\b|\bexplained\b|,\s*(?:says|according to)\s+[A-Z][\w&.’'-]*(?:\s+[A-Z][\w&.’'-]*){0,3}\s*$|"
    r"\b(?:lessons?|trends?|outlook|predictions?|forecasts?|year in review|recap|roundup|round-up|week in review|this week|newsletter|digest|what to know|things to know|"
    r"deep dive|primer|is just the beginning|revolution|politics of|go from here|what changed|stock (?:to avoid|or a buy)|share news|latest updates|could|might|wants? to|"
    r"sees|predicts|looks (?:reasonable|cheap|expensive|attractive|undervalued|overvalued|interesting)|still cheap|spotlights?|underscores?)\b", re.I)   # fixes-2812-б: „… deal spotlights interest“
# 2. раздаване на акции на мениджъри
_RSU = re.compile(r"\b(?:RSUs?|restricted stock units?|performance (?:stock|share) units?|PSUs|inducement (?:grants?|awards?)|equity (?:grants?|awards?)|"
                  r"stock option (?:grants?|awards?)|(?:awarded|receives?|granted) [\d,.]+ (?:shares|options|units))\b", re.I)
# 3б. конкретно събитие (и биотехът — biotech.classify: фаза 2 / 3, FDA, сделка, емисия, пускане)
_EVENT = re.compile(
    r"\b(?:orders?|ordered|purchase orders?|contracts?|awarded|wins? .{0,25}(?:contract|deal|order|tender)|signs? (?:an? )?(?:deal|contract|agreement|order|mou|partnership)|"
    r"agreements?|deal with|partners? with|partnership|teams? up|selects?|chooses|"
    r"acquir(?:e|es|ed|ing)|acquisition|buys|to buy|takeover|merger|merges?|licens(?:e|es|ed|ing)|"
    r"raises?|raised|funding|financing|series [a-f]|seed round|invests?|investment in|IPO|goes public|public offering|backs .{0,40}\bround|"
    r"borrows?|borrowed|loan|credit facility|debt financing|"                          # fixes-2812-б: „Foundry Robotics borrows $40M from … Erebor Bank“ — финансиране
    r"\$[\d.,]+\s*(?:[MBK]|mn|bn|million|billion)?\s+(?:round|raise|seed|series|financing|funding)|"
    r"launch(?:es|ed)?|unveil(?:s|ed)?|introduc(?:es|ed)|debuts?|debuted|releases? (?:its |a |the )?new|rolls? out|rolled out|deploy(?:s|ed|ment|ments|ing)?|install(?:s|ed|ation)|"
    r"delivers?|delivered|deliveries|ships?|shipped|shipments?|pilot|"
    r"trial results?|study results?|top-?line|readout|met (?:the |its )?(?:primary )?endpoint|meets? (?:the |its )?(?:primary )?endpoints?|"
    r"(?:phase|trial|study)\b.{0,40}\b(?:results?|data|reduction|improvement|response|met|meets|success|win|positive|negative|fails?|failed|misses)|reports?\b.{0,60}\b(?:phase|trial|study)|"
    r"opens? (?:a |an |its )?(?:new )?(?:\w+ ){0,6}(?:factory|plant|facility|hub|center|centre)|"
    r"(?:adverse|serious|neurological|safety) events?|safety (?:signal|concerns?|review)|patient deaths?|clinical hold|halts? enrollment|pauses? enrollment|"
    r"approv(?:es|ed|al)|clearance|clears|cleared|authori[sz](?:es|ed|ation)|rejects?|rejected|complete response letter|CRL|fines?|fined|blocks?|blocked|"
    r"bans?|banned|prohibit\w*|blacklist\w*|sanction\w*|export controls?|recalls?|recalled)\b", re.I)


_CATS = {"funding": r"\b(?:raises?|raised|funding|financing|series [a-f]|seed|round|IPO|PIPE|proceeds|offering|private placement|invests?)\b",
         "deal": r"\b(?:acquir\w*|acquisition|buys?|buyout|takeover|merger|licens\w*|pact|deal|agreement|partners?|partnership|collaboration|taps)\b",
         "order": r"\b(?:orders?|contracts?|awarded|tender|deliver\w*|supply)\b",
         "launch": r"\b(?:launch\w*|unveil\w*|introduc\w*|debut\w*|releases?|rolls? out|deploy\w*|install\w*)\b",
         "regulator": r"\b(?:approv\w*|clearance|clears?|cleared|FDA|CRL|rejects?|rejected|bans?|banned|recalls?|recalled|sanction\w*|export controls?)\b",
         "trial": r"\b(?:trials?|phase|topline|endpoints?|study|data)\b",
         "money": r"\$\s?[\d.,]+\s*(?:[MBK]|mn|bn|million|billion)?\b|\b(?:USD|EUR|RMB|KRW|£|€)\s?[\d.,]+",
         "move": r"\b(?:soars?|surges?|jumps?|plunges?|plummets?|tumbles?|crash\w*|falls?|fell|drops?|rall(?:y|ies)|slumps?|sinks?|record high)\b",
         # 02.01.2027 (news-0201 т. 27в): съд / патент / обжалване — вид събитие (Moderna – Arbutus / Genevant, Federal Circuit, 29.12)
         "legal": r"\b(?:courts?|ruling|ruled|verdict|jury|appeals?|appellate|Federal Circuit|Supreme Court|lawsuits?|litigation|patents?|infring\w*|injunction|"
                  r"settle(?:s|d|ment)|judg(?:e)?ment|PTAB)\b"}
_CATS = {k: re.compile(v, re.I) for k, v in _CATS.items()}


def cats(title: str | None) -> set[str]:
    return {k for k, rx in _CATS.items() if rx.search(title or "")}


def nums(title: str | None) -> set[str]:
    """Числата в заглавието без знаците и мащаба: „$15.8M“, „USD 60 Million“, „RMB1.5B“ → {"15.8"}, {"60"}, {"1.5"}. Без годините 2020–2030. Чиста функция."""
    out = set()
    for m in re.finditer(r"(?<![\d.])(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)", title or ""):                     # „RMB1.5B“ — и с буквите отпред
        v = m.group(1).replace(",", "")
        money = re.match(r"\s*(?:[MBK]\b|mn\b|bn\b|million|billion)", (title or "")[m.end():], re.I) or (title or "")[max(0, m.start() - 1):m.start()] in "$€£"
        if not re.fullmatch(r"20[23]\d", v) and (money or not re.fullmatch(r"\d", v)):
            out.add(v.rstrip("0").rstrip(".") if "." in v else v)
    return out


def merge_stories(rows: list[dict], name_of, company_of=None, funding_of=None) -> list[dict]:
    """
    Една история — един ред: два реда с общо назовано дружество, общ вид събитие и (общо число, или ≥ 2 общи имена, или ≥ 2 общи думи извън имената, или движение
    на акцията и в двата) са една история (Slip Robotics „$60 Million“ ×2, Veraxa ×3, AbbVie – Raynovent ×4 — 18–22.12). Сравнява се ред с ред (не със сбора на групата —
    иначе групата расте по веригата); групата — по реда на първия; другите — в „+N издателя“. Чиста функция.
    company_of(заглавие) → множество от компании (тикър или името) — за правилото „две общи компании“ (т. 27а): „Agility Robotics (AGLT)“ е една компания, не две имена.
    funding_of(заглавие) → (кой набира пари, рундът) — т. 28: същата компания + финансиране = една история, независимо от сумата („Robbyant $898M / $890M / $896M“, 30.12).
    """
    meta = []
    for r in rows:
        h = r.get("headline") or ""
        ns = set(name_of(h))
        meta.append((ns, cats(h), nums(h), words(h) - {x.lower() for x in ns} - _GENERIC, words(h), r.get("published"), money_nums(h),
                     set(company_of(h)) if company_of else None, funding_of(h) if funding_of else None))
    parent = list(range(len(rows)))

    def root(k):
        while parent[k] != k:
            parent[k] = parent[parent[k]]
            k = parent[k]
        return k

    for a in range(len(rows)):
        for b in range(a + 1, len(rows)):
            if _same(meta[a], meta[b]):
                ra, rb = root(a), root(b)
                if ra != rb:
                    parent[max(ra, rb)] = min(ra, rb)
    out: dict[int, dict] = {}
    srcs: dict[int, set] = {}
    for k, r in enumerate(rows):
        g = root(k)
        if g not in out:
            out[g] = {**r, "also": list(r.get("also") or [])}
            srcs[g] = {pub_key(r.get("source"))} | {pub_key(a.get("source")) for a in r.get("also") or []}
            continue
        for a in [{"source": r.get("source"), "headline": r.get("headline"), "published": r.get("published")}] + list(r.get("also") or []):
            if pub_key(a.get("source")) not in srcs[g]:
                srcs[g].add(pub_key(a.get("source")))
                out[g]["also"].append(a)
    return [out[g] for g in sorted(out)]


_STORY_VERBS = {"raises", "raised", "raise", "announces", "launches", "signs", "secures", "closes", "completes", "acquires", "receives", "wins", "gets", "reports", "files",
                "million", "billion", "series", "round", "funding", "deal", "scale", "expand", "boost", "back", "backed"}
_GENERIC = {"robotics", "robot", "robots", "biotech", "pharma", "phase", "trial", "trials", "study", "data", "drug", "drugs", "fda", "deal", "million", "billion",
            "company", "startup", "shares", "stock", "announces", "chinese", "korean", "japanese", "new", "first", "global", "cancer", "therapy", "humanoid"}


def _same(a, b) -> bool:
    """
    Една история: общо име, общ вид събитие и (общо число, ≥ 2 общи имена, ≥ 2 общи думи или движение на акцията и в двата). Чиста функция.
    02.01.2027 (т. 27а): и без общ вид — две общи отличителни имена или отличително име + обща сума („$1.3B“ = „$1.3 billion“), ако заглавията са до
    NEWS_MERGE_NAMES_DAYS дни едно от друго; съдебната история (т. 27в) — като решение на регулатор / изпитване: общо отличително име в двете.
    """
    ns, c, nm, w, raw, pub, mon, co, fund = (tuple(a) + (None,) * 5)[:9]
    ons, oc, onm, ow, oraw, opub, omon, oco, ofund = (tuple(b) + (None,) * 5)[:9]
    if fund and ofund and same_funding(fund, ofund) and within_days(pub, opub, config.NEWS_STORY_SAME_CO_DAYS):   # т. 28 / 20: „Ant Group's robot-brain firm raises
        return True                                                                     # 6 billion yuan“ и „Robbyant Raises $840M“ — една сделка (29.12)
    share_c = c & oc
    shared = (ns & ons) | (ns & {x.upper() for x in ow}) | (ons & {x.upper() for x in w})   # „Raynovent’s“ — име в едното, дума в другото („… with Raynovent, …“)
    if not shared:
        return False
    key = {k for k in _key_names(shared) if k.lower() in (raw or set()) and k.lower() in (oraw or set())} if raw is not None else set()
    if share_c and ((nm & onm) or len(shared) >= 2 or len(w & ow) >= 2 or "move" in share_c or (share_c & {"regulator", "trial", "legal"} and key)):
        return True
    if not config.NEWS_MERGE_NAMES_DAYS or not pub or not opub:
        return False
    try:
        far = abs((dt.datetime.fromisoformat(str(pub)[:16].replace("Z", "")) - dt.datetime.fromisoformat(str(opub)[:16].replace("Z", ""))).total_seconds()) \
            > config.NEWS_MERGE_NAMES_DAYS * 86400
    except ValueError:
        return False
    two = len(co & oco) >= 2 if co is not None and oco is not None else False           # две РАЗЛИЧНИ компании (общият модул), не две имена на една
    return not far and bool(two or (_key_names(shared) and (mon or set()) & (omon or set())))


# 02.01.2027 (news-0201 т. 28 / 29 / 20): една история — по КОМПАНИЯТА, не по общите думи. Кой набира пари — компанията ПРЕД глагола на финансирането (инвеститорът —
# „Nvidia invests in …“ — не); звено на майката („Ant Group's robot-brain firm“, „Ant Group-backed …“, „Ant Group Firm“) — „parent:<майката>“, не самата майка.
_RAISE = re.compile(r"\b(?:raises?|raised|raising|secures?|secured|lands?|landed|closes?|closed|bags?|bagged|nets?|netted|completes?|completed|gets?|got|receives?|received)\b", re.I)
_UNIT_AFTER = re.compile(r"^(?:['’]s)?(?:\s*\([^)]{1,12}\))?(?:\s+[\w’'-]+){0,3}?\s+(?:firm|unit|arm|startup|start-up|subsidiary|affiliate|spin-?off|division|venture|offshoot)\b"
                         r"|^[- ](?:owned|founded|controlled)\b", re.I)
_BACKED = re.compile(r"\b([A-Z][\w&’'.]*(?:\s+[A-Z][\w&’'.]*){0,2})-(?i:owned|founded|controlled)\b")      # „-backed / -linked“ — инвеститор, не майка
_UNIT_NAME = re.compile(r"\s+(?:unit|arm|firm|startup|subsidiary|affiliate|division|venture)$", re.I)
_UNIT_WORDS = {"firm", "unit", "arm", "startup", "subsidiary", "affiliate", "division", "venture", "owned", "founded"}
_RAISE_WORDS = {"raises", "raised", "raise", "raising", "secures", "secured", "lands", "landed", "closes", "closed", "bags", "bagged", "nets", "netted", "completes", "completed"}
_ROUND = re.compile(r"\b(series\s+[a-h]\d?|pre-?seed|seed|pre-?ipo|ipo|angel)\b", re.I)


def _cos(title: str | None, matchers=None, lw=None, funding: bool = False) -> set[str]:
    from src import company_tickers as ct
    t = ct.norm_title(title)
    cut = len(t) + 1
    if funding:
        m = _RAISE.search(t)
        if not m or "funding" not in cats(t):
            return set()
        cut = m.start()
    out = set()
    try:
        for c in ct.companies_of(t, known=matchers or [], lower_words=lw):
            n = c.get("name") or ""
            m = re.search(r"(?<![\w&-])" + re.escape(n), t, re.I) if n else None       # позицията в заглавието (companies_of не я връща)
            key = " ".join(ct.tokens(n))
            if not key or not m or m.start() >= cut:
                continue
            pos = m.start()
            if c.get("parent"):
                out.add("parent:" + " ".join(ct.tokens(c["parent"])))
            u = _UNIT_NAME.search(n)
            if u:                                                                       # „Alibaba-Backed Ant Unit“ (името по вид) — звено на Ant (Alibaba — инвеститор)
                k2 = " ".join(ct.tokens(re.split(r"[- ](?:backed|linked|owned|founded|affiliated|controlled)\b", n[:u.start()], flags=re.I)[-1].strip(" -")))
                if k2:
                    out.add("parent:" + k2)
            elif _UNIT_AFTER.search(t[pos + len(n):]):
                out.add("parent:" + key)
            else:
                out.add(key)
        for m in _BACKED.finditer(t):                                                  # „Ant Group-Founded AI Startup Raises …“ — companies_of не взима името пред тирето
            k2 = " ".join(ct.tokens(m.group(1)))
            if k2 and m.start() < cut and k2.lower() not in _GENERIC:
                out.add("parent:" + k2)
    except Exception as e:                                                             # провал → без компании (правилото за думите, както до 02.01)
        print(f"[news_quality] компаниите в заглавието: {type(e).__name__}: {e}")
        return set()
    return out


def story_cos(title: str | None, matchers=None, lw=None) -> set[str]:
    """т. 29: компаниите в заглавието (общият модул company_tickers) — ключът е думите на името; дъщерно дружество — и „parent:<майката>“; майката като звено
    („<майката>'s … firm“) — само „parent:<майката>“. Чиста функция."""
    return _cos(title, matchers, lw)


def funding_of(title: str | None, matchers=None, lw=None) -> tuple[set[str], str | None]:
    """т. 28: (кой набира пари — компаниите пред глагола на финансирането, рундът „series a“ / „seed“ / „ipo“ или None). Без финансиране → (set(), None). Чиста функция."""
    fs = _cos(title, matchers, lw, funding=True)
    m = _ROUND.search(title or "") if fs else None
    return fs, (re.sub(r"[\s-]+", " ", m.group(1).lower()) if m else None)


def same_company(a: set, b: set) -> bool:
    """Една компания: общо назовано дружество; две различни назовани — не (и две дъщерни на една майка); звено на майката ↔ дъщерно дружество на същата майка — да."""
    da, db = {x for x in a or () if not x.startswith("parent:")}, {x for x in b or () if not x.startswith("parent:")}
    if da & db:
        return True
    if da and db:
        return False
    return bool((set(a or ()) - da) & (set(b or ()) - db))


def same_funding(f1, f2) -> bool:
    """т. 28: същата компания набира пари и в двете, а рундът не е различен („Series A“ ≠ „Series B“ — нов рунд). Чиста функция."""
    (a, ra), (b, rb) = f1, f2
    return bool(a) and bool(b) and same_company(a, b) and not (ra and rb and ra != rb)


def within_days(p1, p2, days) -> bool:
    if not days:
        return False
    try:
        d = abs((dt.datetime.fromisoformat(str(p1)[:16].replace("Z", "")) - dt.datetime.fromisoformat(str(p2)[:16].replace("Z", ""))).total_seconds())
    except (TypeError, ValueError):
        return False
    return d <= days * 86400


def _legacy_co(keys: set, w: set, unit_needed: bool = True) -> bool:
    """Стар запис в паметта (само думите): всички думи на името на компания от новото заглавие — в думите на стария; майката като звено — и дума за звено."""
    for k in keys:
        if k.startswith("parent:"):
            ws = words(k[7:])
            if ws and ws <= w and (not unit_needed or w & _UNIT_WORDS):
                return True
        else:
            ws = words(k)
            if ws and ws <= w:
                return True
    return False


def co_rel(cos: set | None, s: dict) -> bool | None:
    """т. 29: компаниите на новото заглавие срещу запис от паметта → True (същата), False (различна — или компания само от едната страна), None (не се знае: без cos,
    нито едната страна не назовава компания, или стар запис без думите на името). Чиста функция."""
    if cos is None or not config.NEWS_STORY_SAME_CO_ONLY:
        return None
    if "co" in s:
        sc = set(s["co"])
        if not cos and not sc:
            return None
        return same_company(cos, sc) if cos and sc else False
    if not cos:
        return None
    if not any(words(k[7:] if k.startswith("parent:") else k) for k in cos):
        return None
    return _legacy_co(cos, set(s.get("w") or []), unit_needed=False)


def fund_rel(fund, s: dict) -> bool:
    """т. 28 срещу запис от паметта: същата компания набира пари и в двата, рундът не е различен. Стар запис — по думите (глагол на финансирането + името)."""
    if not fund or not fund[0]:
        return False
    if "co" in s:
        return bool(s.get("fs")) and same_funding(fund, (set(s["fs"]), s.get("r")))
    w = set(s.get("w") or [])
    return bool(w & _RAISE_WORDS) and "funding" in cats(" ".join(sorted(w))) and _legacy_co(fund[0], w)


def money_nums(title: str | None) -> set[str]:
    """Числата на обявените суми („$1.3B“, „$1.3 billion“, „USD 60 Million“) — без знака и мащаба, както nums; броят акции, процентите, годините — не. Чиста функция."""
    t = title or ""
    return {x for rx in (_AMT_PRE, _AMT_POST) for m in rx.finditer(t) for x in nums(m.group(0))}
    # fixes-2812-v (т. 3): „FDA Approves Apiject NDA …“ и „Apiject wins FDA approval …“ — отличителното име като дума и в двете (не съвпадение по SEC: „Launch“ → LPAA)


# fixes-2812-б (т. 1): голямата новина — минава сама
_PENDING = re.compile(r"\b(?:seeks?|seeking|submits?|submitted|files? for|filed for|plans?|planning to|expects?|expected|awaits?|awaiting|ahead of|to present|will present|"
                      r"to report|will report|set to|poised to|could|may|might|considers?|weighs?|explores?|in talks|nears?|eyes|eyeing|hopes?|delay(?:s|ed)?|pending|"
                      r"targets? (?:\d{4} )?(?:approval|a decision|filing)|PDUFA (?:date|goal)|decision (?:date|expected|due)|races? to|rush(?:es)? to|scrambles? to|look(?:s|ing)? to|"
                      r"push(?:es)? for|bid for|path to|road to|pathway|(?:new )?chance at|no longer|believes?|speculat\w+|rumou?r\w*)\b", re.I)
# резултатът от изпитване — бъдещ / начало на изпитване („before Phase 3 data“, „Advances Toward Phase 2“, „initiates Phase 3“) — не
_PEND_TRIAL = re.compile(r"\b(?:ahead of|before|to present|will present|to report|will report|expects?|expected|awaits?|pending|initiat\w+|enrol\w+|doses? (?:the )?first|"
                         r"first patient|begins?|starts?|to start|launch(?:es)? (?:a |its )?phase|design|protocol|planned|plans? (?:a |to )|may|could|might|"
                         r"(?:toward|towards|into|to enter|enters?|advance[sd]? to|moves? (?:in)?to)\s+(?:a\s+|its\s+)?(?:pivotal|phase))\b", re.I)
# разрешение да започне изпитване (IND, CTA, етична комисия) — не е решение за лекарството
_TRIAL_START_OK = re.compile(r"\b(?:approv\w*|clearance|cleared|clears|authori[sz]\w*)\b.{0,60}\b(?:to (?:proceed|begin|start|initiate|commence|launch|expand|extend|run|conduct|advance)|for (?:\w+ ){0,6}(?:trial|study)|"
                             r"IND|CTA|CTIS)\b|\b(?:IND|CTA|CTIS|ethics|ethical|trial|study)\b.{0,30}\b(?:approv\w*|clearance|cleared)\b", re.I)
_NOT_DECISION = re.compile(r"\btransfer of (?:the )?(?:marketing )?authori[sz]ation\b", re.I)          # прехвърляне между компании („… Actair® in Japan to CEOLIA“)
_ADJ_APPROVED = re.compile(r"\b(?:newly|recently|already|previously|FDA-|EU-)\s*approved\b|\bapproved (?:drugs?|therapy|therapies|medicines?|treatments?|products?)\b", re.I)
# сумата — предстояща („ahead of $200 million IPO“, „to raise“) или разход за собствен обект („to invest €200 million in … production site“) — не
_PEND_MONEY = re.compile(r"\b(?:ahead of|files? for|filed for|submits?|blank filing|seeks?|plans? to|aims? to|to raise|looking to|in talks|considers?|weighs?|set to|could|may|"
                         r"expects? to|registers? for|proposed)\b", re.I)
_CAPEX = re.compile(r"\b(?:invest\w*|spend\w*)\b.{0,60}\b(?:site|plant|facility|factory|production|manufacturing|campus|headquarters|hub|cent(?:er|re))\b", re.I)
_BIG_REG = re.compile(r"\b(?:approv(?:es|ed|al)|clears|cleared|clearance|authori[sz](?:es|ed|ation)|rejects?|rejected|rejection|complete response letter|CRL|"
                      r"clinical hold|places? .{0,25}\bon (?:clinical )?hold|fined|fines? .{0,40}\$\s?\d|blocks? (?:the |a |an |its )?(?:\w+ )?(?:deal|merger|acquisition|takeover|sale|purchase)|"
                      r"blocked|sanction(?:s|ed))\b", re.I)
_BIG_BAN = re.compile(r"\b(?:bans?|banned|banning|prohibit(?:s|ed|ion)?|export (?:ban|controls?|curbs?|restrictions?)|blacklist(?:s|ed)?|entity list|recalls?|recalled)\b", re.I)
_BIG_TRIAL = re.compile(r"\b(?:phase\s?(?:2|3|II|III)[ab]?(?:\s?/\s?(?:2|3|II|III))?|pivotal|registrational)\b", re.I)
_RESULT = re.compile(r"\b(?:met|meets?|hits?|achieves?|achieved|positive|negative|fails?|failed|misses?|missed|succeeds?|succeeded|success(?:ful)?|top-?line|results?|data|"
                     r"readout|statistically significant|endpoints?|efficacy|improve[sd]?|reduc(?:es|ed|tion)|beats?|outperform\w*)\b", re.I)
_BIG_MA = re.compile(r"\b(?:acquires?|acquired|to acquire|acquiring|acquisition of|agrees? to (?:buy|acquire)|to buy|buys|buyout of|buys? out|to buy out|takeover of|"
                     r"take-private|merger agreement|"
                     r"to merge|merges? with|completes? (?:the |its )?(?:acquisition|purchase|merger)|tender offer)\b", re.I)
_MONEY_CTX = {"поръчка": re.compile(r"\b(?:orders?|ordered|order book|backlog|purchase orders?|tender)\b", re.I),
              "договор": re.compile(r"\b(?:contracts?|awarded|supply (?:deal|agreement)|deal|agreement|pact|licens\w*|collaboration|partnership)\b", re.I),
              "финансиране": re.compile(r"\b(?:raises?|raised|raising|funding|financing|round|series [a-f]|seed|IPO|offering|private placement|PIPE|loan|credit facility|"
                                         r"borrows?|borrowed|debt|notes|invests?|investment)\b", re.I)}
_CUR = r"US\$|HK\$|C\$|A\$|S\$|\$|€|£|₹|USD|EUR|GBP|CHF|CAD|AUD|HKD|SGD|CNY|RMB|JPY|KRW|INR|SEK|NOK|DKK"
_SCALE = {"k": 1e3, "m": 1e6, "mn": 1e6, "million": 1e6, "b": 1e9, "bn": 1e9, "billion": 1e9, "t": 1e12, "tn": 1e12, "trillion": 1e12, "crore": 1e7}
_AMT_PRE = re.compile(rf"(?<![\w$])({_CUR})\s?(\d[\d,]*(?:\.\d+)?)\s*(trillion|billion|million|crore|bn|mn|tn|[KMBT])?(?![\w.])", re.I)
_AMT_POST = re.compile(r"(?<![\w.])(\d[\d,]*(?:\.\d+)?)\s*(trillion|billion|million|crore|bn|mn)\s+(dollars|euros|pounds|yuan|yen|won|rupees|USD|EUR|GBP|CHF|CNY|RMB|JPY|KRW|INR)\b", re.I)
# сумата не е на сделката: „$9B Market Opportunity“, „at $20.6 billion valuation“, „$2 billion in revenue“
_NOT_DEAL_AMT = re.compile(r"^\s*(?:\w+\s){0,2}?(?:market|opportunity|valuation|valued|revenue|revenues|sales|market cap|TAM|loss|losses|profit|guidance|turnover|in assets)\b", re.I)
_VALUED = re.compile(r"(?:valued at|valuation of|market cap(?:italization)? of|worth of shares)\s*$", re.I)
# fixes-2812-б (т. 1): вън — коментарите за цената на акцията и сделките с дялове
_PRICE_TALK = re.compile(
    r"\bcools? off\b|\brebound(?:s|ed|ing)?\b|\bon fire\b|\bpares? (?:early )?gains\b|\bextends? (?:its )?(?:gains|losses|rally|slide|decline|winning streak|losing streak)\b|"
    r"\b(?:stock|shares?)\s*:\s|\b(?:stock|shares?) (?:is |are )?(?:up|down|higher|lower|flat)\b|"
    r"\b(?:hits?|reach(?:es)?|touch(?:es)?|at|to) (?:a |an )?(?:new |fresh )?(?:record|all-time|52-week|multi-year) (?:highs?|lows?)\b|"
    r"\b(?:rally|rallies|momentum|short squeeze|sell-?off|winning streak|losing streak|limit-up|limit-down)\b", re.I)
_PCT_MOVE = re.compile(r"\b(?:soar\w*|surg\w*|jump\w*|climb\w*|ris(?:e|es|ing)|rose|gain\w*|rocket\w*|skyrocket\w*|spik\w*|leap\w*|pop(?:s|ped)?|slid\w*|slip\w*|"
                       r"fall\w*|fell|drop\w*|tumbl\w*|plung\w*|plummet\w*|sink\w*|sank|shed\w*|los(?:e|es|ing)|lost|dip(?:s|ped)?|retreat\w*|rall(?:y|ies|ied)|crash\w*)"
                       r"\s+(?:over |nearly |almost |more than |about |by )?\d+(?:\.\d+)?\s?%", re.I)
_PRICE_HIGH = re.compile(r"(?:hits?|reach(?:es)?|touch(?:es)?|at|to) (?:a |an )?(?:new |fresh )?(?:record|all-time|52-week|multi-year) (?:highs?|lows?)", re.I)
# fixes-2812-v (т. 2): „(stock | shares) + движение“ без процент — коментар за цената, освен ако причината е събитие („Gilead shares rise as FDA approves …“ — не)
_STOCK_MOVE = re.compile(r"\b(?:stock|shares?)\s+(?:soar\w*|surg\w*|jump\w*|climb\w*|ris(?:e|es|ing)|rose|gain\w*|rocket\w*|skyrocket\w*|spik\w*|leap\w*|pop(?:s|ped)?|"
                         r"slid\w*|slip\w*|fall\w*|fell|drop\w*|tumbl\w*|plung\w*|plummet\w*|sink\w*|sank|crash\w*|rall(?:y|ies|ied))\b", re.I)
_ANALYST = re.compile(r"\b(?:reiterat\w+|upgrad\w+|downgrad\w+|initiat\w+ coverage|price target|buy rating|sell rating|outperform rating|overweight|underweight|"
                      r"analysts?|brokerage|Citi|Morgan Stanley|Goldman|JPMorgan|BofA|Jefferies|Wedbush|Bernstein)\b", re.I)
_STAKE = re.compile(
    r"(?:(?i:\b(?:funds?|investors?|insiders?|directors?|officers?|CEO|CFO|COO|CTO|chair(?:man|woman)?|founders?|executives?|shareholders?|holders?|backers?)\b)|"
    r"\b(?:Capital|Ventures|Partners|Management|Advisors|Associates|Asset|Wealth|LLC|LP|L\.P\.)\b)"
    r"(?i:.{0,30}\b(?:sells?|sold|sell|selling|trims?|cuts?|reduces?|dumps?|unloads?|offloads?|exits?|buys?|bought|purchases?|adds?|boosts?|raises?|increases?|"
    r"lifts?|takes?|acquires?|discloses?|reports?)\b.{0,50}\b(?:stake|shares|stock|position|holdings?)\b)|"
    r"(?i:\breports? \d+(?:\.\d+)?% .{0,40}\bstake\b|\b(?:13[DG]|Form 144|Schedule 13[DG])\b|"
    r"\b(?:sells?|sold|buys?|bought)\s+[\d,]{4,}\s+(?:[A-Z][\w.&’'-]*\s+){0,4}shares\b)")
_ISSUE = re.compile(r"\b(?:offering|placement|IPO|prices|priced|underwritten|registered direct|at-the-market|ATM program)\b", re.I)


def money_usd(title: str | None) -> tuple[float, str] | None:
    """Най-голямата обявена сума в заглавието в долари (по NEWS_QUALITY_FX — приблизително) → (сума, текстът от заглавието); без сделка до нея („$9B Market Opportunity“,
    „at $20.6 billion valuation“) — не; валута извън списъка — не. Чиста функция."""
    t = title or ""
    best = None
    fx = {k.upper(): v for k, v in config.NEWS_QUALITY_FX.items()}
    for rx, order in ((_AMT_PRE, (1, 2, 3)), (_AMT_POST, (3, 1, 2))):
        for m in rx.finditer(t):
            cur, num, sc = (m.group(i) for i in order)
            if _NOT_DEAL_AMT.match(t[m.end():]) or _VALUED.search(t[:m.start()]):
                continue
            r = fx.get((cur or "").upper())
            try:
                v = float(num.replace(",", "")) * _SCALE.get((sc or "").lower(), 1.0) * r if r else None
            except ValueError:
                v = None
            if v and (best is None or v > best[0]):
                best = (v, m.group(0).strip())
    return best


_SMALL_CTX = re.compile(r"\b(?:raises?|raised|raising|funding|financing|series [a-f]|seed|pre-seed|round|IPO|PIPE|proceeds|offering|private placement|invest\w*|backs|backed|"
                        r"stake|acquir\w*|acquisition|buys?|buyout|takeover|merger|licens\w*|pact|deal|agreement|milestone)\b", re.I)
_EXPLICIT_AMT = re.compile(r"\d\s*(?:trillion|billion|million|crore|bn|mn|tn|[KMBT])\b|\d{1,3}(?:,\d{3})+", re.I)


def small_money(titles: list[str | None]) -> tuple[float, str] | None:
    """
    24.12.2026 (след fixes-2812-v, т. 3): финансиране, инвестиция или сделка с обявена сума под NEWS_QUALITY_SMALL_USD → (сумата в долари, текстът от заглавието); иначе None.
    Едно от заглавията със сума ≥ прага → None (историята е голяма). Сума без мащаб и без запетаи под $100 000 („deal worth over $250“ — орязано, „$2.2 Bln“ — мащабът
    не се чете) — не се знае → None. Поръчки / договори — не. NEWS_QUALITY_SMALL_USD = 0 → None. Чиста функция.
    """
    lim = config.NEWS_QUALITY_SMALL_USD
    if not lim:
        return None
    best = None
    for t in titles or []:
        amt = money_usd(t)
        if not amt:
            continue
        if amt[0] >= lim:
            return None
        if not _SMALL_CTX.search(t or ""):
            continue
        if not (_EXPLICIT_AMT.search(amt[1]) or amt[0] >= 1e5):
            return None
        if best is None or amt[0] > best[0]:
            best = amt
    return best


def price_talk(title: str | None) -> bool:
    """Коментар за цената на акцията: „Cools Off“, „Rebounds“, „Stock: …“, „hits record high“, „rally“; „Soars 24% on upbeat update“ / „Jumps 22% After Citi Reiterates Buy“ —
    движение с процент, чиято причина не е събитие (или е действие на анализатор). „Shares Rise 21.55% on Digit Deployment Deals“ — не (причината е събитие). Чиста функция."""
    t = title or ""
    pt = _PRICE_TALK.search(t)
    if pt:                                                                             # fixes-2812-v (т. 2): „Shares Hit Record High as Humanoid Robot Orders Top $300 Million“ —
        cause = t[pt.end():]                                                           # нов връх с голямо събитие за причина (поръчките); „Cools Off After …“, „Rebounds as …“ — коментар
        return not (_PRICE_HIGH.fullmatch(pt.group(0)) and re.match(r"\W*(?:as|after|on|following)\b", cause, re.I) and big_kind(cause) and not _ANALYST.search(cause))
    m = _PCT_MOVE.search(t) or _STOCK_MOVE.search(t)                                   # fixes-2812-v (т. 2): и без процент — „Agility Stock Soars on a $9 Billion Case …“
    if not m:
        return False
    cause = t[m.end():]
    return bool(_ANALYST.search(cause)) or not (_EVENT.search(cause) or big_kind(cause))


def stake_deal(title: str | None) -> bool:
    """Сделка с дялове на фонд / акционер / вътрешен човек („DCVC funds sell $5.03 million in Agility Robotics stock“, „… Reports 5.19% … Stake“); емисията на самото
    дружество (offering, placement) — не. Чиста функция."""
    t = title or ""
    return bool(_STAKE.search(t)) and not _ISSUE.search(t)


# fixes-2812-v (т. 4): сумата без назована компания — не е голяма новина: „A Biotech Deal Worth $585 Million That Cost $1.6 Billion“ (коментар),
# „Pittsburgh Robotics Firms Land $650M Army Deal“, „Cambridge biotech launches with $285M …“; „Bengaluru startup Epicure Robotics raises …“ — името е там
_GEN_MOD = r"(?:(?:robotics?|robot|biotech|biopharma|pharma|AI|drug|tech|medtech|defen[cs]e|humanoid|automation)\s+)"
_GENERIC_SUBJ = re.compile(r"^\s*(?:[Aa]n?\s+(?:\w+\s+){0,2}(?i:deal|firm|company|startup|biotech|maker|developer|player)\b"
                           r"|[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?\s+(?i:" + _GEN_MOD + r")*(?i:firms|companies|startups|makers|developers|biotechs|players)\b"
                           r"|[A-Z][a-z]+\s+" + _GEN_MOD.lower() + r"*(?:biotech|startup|firm|company|maker|developer)\s+[a-z]+\b)")


def big_kind(title: str | None, ek: str | None = None) -> str | None:
    """
    Голямата новина (минава сама) → етикетът или None: решение на регулатор (одобрение, отказ, CRL, спиране на изпитване, глоба, блокирана сделка, санкция), резултат от
    фаза 2 / 3, придобиване, поръчка / договор / финансиране ≥ NEWS_QUALITY_BIG_USD, забрана или изтегляне. Бъдещото („seeks approval“, „to present Phase 3 data“,
    „initiates Phase 3“) — не; сумата без назована компания (_GENERIC_SUBJ) — не. ek — видът от biotech.classify (approval / crl / hold — решение на регулатор). Чиста функция.
    """
    t = title or ""
    if re.search(r"(?:\.\.\.|…)\s*$", t):                                              # орязано заглавие („Jyong Biotech cites shareholder funding and ban...“) — не се преценява
        return None
    pend = bool(_PENDING.search(t))
    reg_word = re.search(r"\b(?:FDA|EMA|CHMP|MHRA|PMDA|NMPA|regulators?|clinical hold|Health Canada|European Commission)\b", t, re.I)
    reg_ok = not pend and not _TRIAL_START_OK.search(t) and not _NOT_DECISION.search(t) and not (_ADJ_APPROVED.search(t) and not re.search(r"\bapprov(?:es|al)\b", t, re.I))
    if reg_ok and (ek in ("approval", "crl") or (ek == "hold" and reg_word) or _BIG_REG.search(t)):   # „GSK halts enrollment“ (самата компания) — не; етична комисия — не
        return "решение на регулатор"
    if _BIG_BAN.search(t) and not pend:
        return "забрана или изтегляне"
    if _BIG_TRIAL.search(t) and _RESULT.search(t) and not _PEND_TRIAL.search(t):
        return "резултат от фаза 2 / 3"
    if _BIG_MA.search(t) and not re.search(r"\bstake\b", t, re.I) and not pend:
        return "придобиване"
    amt = money_usd(t)
    if amt and amt[0] >= config.NEWS_QUALITY_BIG_USD and _LEGAL.search(t) and _LEGAL_DECISION.search(t) and not _PEND_MONEY.search(t) and not _GENERIC_SUBJ.match(t):
        return f"съдебно решение ≥ ${config.NEWS_QUALITY_BIG_USD / 1e6:.0f} млн ({amt[1]})"   # 02.01.2027 (т. 27в): искът („sues for $1B“) — не, решението — да
    if amt and amt[0] >= config.NEWS_QUALITY_BIG_USD and not _PEND_MONEY.search(t) and not _CAPEX.search(t) and not _GENERIC_SUBJ.match(t):
        kind = next((k for k, rx in _MONEY_CTX.items() if rx.search(t)), None)
        if kind:
            return f"{kind} ≥ ${config.NEWS_QUALITY_BIG_USD / 1e6:.0f} млн ({amt[1]})"
    return None


def place_free(title: str, matchers: list | None) -> set[str]:
    """Тикърите от priority_hits без попаденията само по място („China’s …“ → China Leadshine 002979.SZ, China Northern Rare Earth — 22.12). Чиста функция."""
    from src import news_aggregator as na, top_themes as tt
    hits = set(na.priority_hits(title or "", matchers or []))
    out = set()
    for t, rx in matchers or []:
        if t in hits and any(" " in (w := re.sub(r"(?:'s|’s)$", "", m.group(0)).strip()) or tt._norm(w) not in tt._PLACES for m in rx.finditer(title or "")):
            out.add(t)
    return out


_SEC_SUMMARY = re.compile(r"\bSEC Filing\b|\bfiled SEC Form\b|\bForm (?:POS AM|8-K|10-Q|10-K|S-\d|424B\d|SC 13[DG])\b", re.I)
# изложение / конференция с минала година („Keenon launches new T8 delivery robot at IREX2022“ — 23.12)
_SHOW_YEAR = re.compile(r"\b(?:IREX|CES|MODEX|ProMat|Automatica|Hannover Messe|ASH|ASCO|ESMO|AACR|JPM|BIO|IROS|ICRA)\s?(20\d\d)\b")
# „Names X To Board Ahead Of Bel-Sar Phase 3 Readout“ — бъдещо събитие, не събитие
_AHEAD = re.compile(r"\b(?:ahead of|to present|will present|to report|expects?|plans? to)\b.{0,50}\b(?:readout|data|results?|top-?line|phase|approval|launch)\b", re.I)
# 02.01.2027 (т. 27в): съд / патент / обжалване с назована компания — събитие („… Covid vaccine patent case“, „Federal Circuit Decision in Moderna Litigation“)
_LEGAL = re.compile(r"\b(?:court|courts|ruling|ruled|rules? (?:in favou?r|against)|verdict|jury|appeals? court|appellate|Federal Circuit|Supreme Court|lawsuits?|litigation|"
                    r"patent (?:case|cases|suit|lawsuit|dispute|infringement|fight|battle|ruling|win|loss|challenge|settlement)|infringement|injunction|PTAB|"
                    r"settles? (?:a |the |its )?(?:lawsuit|case|suit|dispute|litigation|claims)|settlement (?:with|over|in|of)|"
                    r"(?:wins?|won|loses?|lost|files?|filed) (?:an? |the |its )?(?:[\w.]+ ){0,2}(?:appeal|case|lawsuit)|appeals? (?:ruling|decision)|on appeal)\b", re.I)
# решението (не искът): „avoids $1.3 billion … payout“, „off the hook“, „verdict“, „upholds“ — голямо при сума ≥ NEWS_QUALITY_BIG_USD
_LEGAL_DECISION = re.compile(r"\b(?:ruling|ruled|rules?|verdict|decision|decides?|upholds?|upheld|overturns?|overturned|revers(?:es|ed)|invalidat\w+|affirm\w*|"
                             r"settles?|settled|settlement|wins?|won|loses?|lost|avoids?|avoided|off the hook|ordered to pay|awarded|damages)\b", re.I)
# т. 27г: „… after … ruling / decision / approval“ — фактът е в заглавието; „could / might“ за последицата не прави заглавието мнение
_FACT_AFTER = re.compile(r"\b(?:after|following)\b[^,;:?]{0,60}\b(?:ruling|decision|verdict|approval|judg(?:e)?ment)\b", re.I)


def opinion(title: str | None) -> bool:
    """_OPINION, но „could / might / would“ в средата на заглавие с „after … ruling / decision / approval“ не е мнение („Moderna could be off the hook for up to $1.3B
    after Covid-19 vaccine ruling“ — Endpoints, 29.12); въпрос и „Could …“ в началото — мнение. Чиста функция."""
    t = title or ""
    hits = list(_OPINION.finditer(t))
    if hits and _FACT_AFTER.search(t):
        hits = [m for m in hits if not (m.start() > 0 and m.group(0).lower() in ("could", "might", "would"))]
    return bool(hits)


def pub_key(source: str | None) -> str:
    """Издателят като ключ: „Kalkine Media“ и „kalkine.com“ — един; „The Robot Report“ и „therobotreport.com“ — един; Reuters / FT — по top_themes.publisher. Чиста функция."""
    from src import top_themes as tt
    s = tt.publisher(source).lower().strip()
    s = re.sub(r"^www\.", "", s)
    s = re.sub(r"\s+(?:nigeria|india|uk|canada|australia|south africa|singapore|españa|italia|deutschland|france|japan|asia|africa)$", "", s)   # „Investing.com Nigeria“ = Investing.com
    s = re.sub(r"\.(?:com|net|org|io|ai|co|news|ca|in|de|uk|co\.uk|com\.au)$", "", s)                                                 # „kalkine.ca“ = Kalkine
    s = re.sub(r"\b(?:media|news|inc|ltd|group|online)\b", "", s)
    s = re.sub(r"[^a-z0-9]+", "", s)
    return re.sub(r"^the(?=\w{4})", "", s) or (source or "?").lower()


def publishers(row: dict) -> list[str]:
    """Независимите издатели на реда (източникът + „+N“) — уникални по pub_key, в реда на появата. Чиста функция."""
    out, seen = [], set()
    for s in [row.get("source")] + [a.get("source") for a in row.get("also") or []]:
        k = pub_key(s)
        if s and k not in seen:
            seen.add(k)
            out.append(s)
    return out


def words(title: str | None) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", (title or "").lower()) if len(w) > 2 and w not in ("the", "and", "for", "with", "from", "its", "new", "into", "over")}


# fixes-2812-v (т. 3): една история между събитие и новина — общо отличително име (дружество, лекарство; не голям фармацевт, не служебна дума) и общ вид събитие
_STORY_CATS = {"regulator", "trial", "deal", "funding", "order", "launch"}
_NOT_KEY = {"FCC", "FTC", "DOJ", "SEC", "CFIUS", "NASDAQ", "NYSE", "PHARMEXEC", "EMA", "CHMP", "MHRA", "NMPA", "PMDA", "NDA", "BLA", "SNDA", "SBLA", "PDUFA", "CRL",
            "GLP-1", "GIP", "MRNA", "CAR-T", "ADC", "ADCS", "ASO", "SIRNA", "RNAI", "PD-1", "PD-L1", "KRAS", "HER2", "AI", "PHASE"}   # служби, заявления, механизми — не име


def _big_norms() -> set[str]:
    out = set()
    for k in config.BIOTECH_BIG_PHARMA:
        out.add(k.upper())
        out |= {w.upper() for w in re.split(r"[\s&-]+", k) if len(w) >= 4}
    return out


def _key_names(names: set[str]) -> set[str]:
    from src import biotech
    big = _big_norms()
    return {n for n in names if len(n) >= 4 and n not in big and n not in biotech._NAME_STOP and n not in _NOT_KEY and n not in biotech._CORP_TAIL
            and n.lower() not in _GENERIC and not n.isdigit()}


def story_keys(title: str | None, lower: set | None = None, known: set | None = None, topic_rx=None) -> set[str]:
    """Отличителните имена в заглавието: „Imlifidase’s FDA approval …“ → {IMLIFIDASE}; „FDA approves Gilead’s … Zenddmya“ → {ZENDDMYA} (Gilead — голям фармацевт).
    Изданието след „ | “ не се брои („… | PharmExec“). Без съвпаденията по имената от SEC: „Launch“ → LPAA (Launch One Acquisition), „Compass“ → CODI / COMP —
    дружеството по тикъра се сверява отделно (biotech.title_ids). Чиста функция."""
    from src import top_themes as tt
    t = re.sub(r"\s+\|\s+[^|]{2,40}$", "", title or "")
    lo = lower or set()
    out = set(named(t, None, lo, known if known is not None else tt._known(), topic_rx))
    lead = lead_name(t, lo, topic_rx)                                                  # първата дума — само ако е име по вид: „Imlifidase’s …“, „RoboSense“, „ZP6590“;
    for m in tt._TOKEN.finditer(t):                                                     # „Obesity latecomer AbbVie …“ — не (обща дума в началото на изречението)
        if tt._norm(m.group(0)) in lead:
            raw = t[m.start():m.end() + 2]
            if re.match(r"[\w-]+['’]s\b", raw) or re.search(r"[a-z][A-Z]|\d", m.group(0)):
                out |= lead
            break
    return _key_names(out)


def same_story(keys: set, w: set, c: set, entry: dict, lower: set | None = None) -> bool:
    """Една история: отличително име от едното заглавие — в другото (като име или дума) и общ вид събитие (решение на регулатор, изпитване, сделка, финансиране,
    поръчка, пускане). entry — {"k", "w", "c"} (паметта или събитие от деня). lower — не се ползва: лекарствата се пишат и с малка буква („imlifidase“). Чиста функция."""
    ek, ew = set(entry.get("k") or []), {x.upper() for x in entry.get("w") or []}
    shared = (set(keys) & (ek | ew)) | (ek & {x.upper() for x in w})
    return bool(shared) and bool(set(c) & set(entry.get("c") or []) & _STORY_CATS)


def repeat_of(title: str, shown: list[dict] | None, today: str, keys: set | None = None, key_types: set | None = None, lower: set | None = None,
              cos: set | None = None, fund=None) -> str | None:
    """Стара история: ≥ ROBOTICS_LIST_SAME_STORY общи думи (от по-краткото заглавие) с ред, показан в брифа от предишен ден (до NEWS_QUALITY_REPEAT_DAYS) → датата.
    fixes-2812-v (т. 3): keys (story_keys на заглавието) — и една история по same_story, но само срещу записите от вида в key_types („ev“ — събитие, „news“ — новина;
    старите записи без вид — новина). Чиста функция.
    02.01.2027 (т. 29): cos — компаниите на заглавието: общите думи стигат само при същата компания (Physical Intelligence ≠ „Ant Group's robot-brain firm“ — 4 общи думи);
    (т. 28) fund — funding_of(заглавие): същата компания набира пари до NEWS_STORY_SAME_CO_DAYS дни — стара история, независимо от сумата."""
    w = words(title)
    if not w:
        return None
    c = cats(title) if keys is not None else set()
    d0 = dt.date.fromisoformat(today)
    for s in sorted(shown or [], key=lambda x: x.get("date") or "", reverse=True):
        d = s.get("date") or ""
        if not d or d >= today or (d0 - dt.date.fromisoformat(d)).days > config.NEWS_QUALITY_REPEAT_DAYS:
            continue
        o = set(s.get("w") or [])
        rel = co_rel(cos, s)                                                            # т. 29: False — различни компании, думите не стигат
        if o and len(w & o) / min(len(w), len(o)) >= config.ROBOTICS_LIST_SAME_STORY and rel is not False:
            return d
        if config.NEWS_QUALITY_STRICT and s.get("n") and (nums(title) & set(s["n"])) and ((w & o) - _GENERIC - _STORY_VERBS) and rel is not False:   # fixes-2812-б: „Mujin Raises $168M …“
            return d
        if fund and (d0 - dt.date.fromisoformat(d)).days <= config.NEWS_STORY_SAME_CO_DAYS and fund_rel(fund, s):   # т. 28: Robbyant $840M (29.12) — $898M (30.12)
            return d
        if keys is not None and (s.get("t") or "news") in (key_types or set()) and "k" in s and same_story(keys, w, c, s, lower):
            return d
    return None


_NOT_CO = {"CES", "IPO", "ETF", "FDA", "EMA", "SEC", "NYSE", "FTC", "DOJ", "EPA", "NHTSA", "FAA", "RSU", "RSUS", "CEO", "CTO", "COO", "GDP", "USD", "EUR", "R&D", "STAT", "STAT+"}
_CO_SUFFIX = re.compile(r"\b([A-Z][\w&.’'-]+)\s(?:Robotics|Robotix|Automation|Dynamics|Technologies|Systems|Therapeutics|Biosciences|Bio|Biologics|Biotech|Pharma|"
                        r"Pharmaceuticals|Biotherapeutics|Biopharma|Oncology|Genomics|Medical|Labs|Holdings|Inc|Corp|Ltd|AG|SE|plc)\b")


def named(title: str, matchers: list | None, lower: set, known: set, topic_rx=None) -> list[str]:
    """
    Назованата компания: тикър / име от кошницата и универса; дружество с наставка („HAI Robotics“, „Neurocrine Biosciences“); иначе собствено име — съкращение (WINIT),
    притежателна („Amazon’s“), CamelCase (RoboSense, AstraZeneca), известно име, а в заглавие с малки букви — и главна дума не в началото (Zalando). Заглавие с Главни Букви
    Навсякъде не прави всяка дума име („China’s Robot Export Controls Could Shift Orders to Taiwan“ — няма компания). Не държава / институция / дума от речника /
    обща дума (срещана в пула с малка буква). Чиста функция.
    """
    from src import news_aggregator as na, top_themes as tt
    t = title or ""
    out = sorted(na.priority_hits(t, matchers or []))
    for m in _CO_SUFFIX.finditer(t):                                                    # „Puhe Biopharma“ → PUHE (като в другите заглавия)
        first = tt._norm(m.group(1))
        if first not in tt._PLACES and first not in _NOT_CO and first not in tt._STOP and first not in lower:
            out.append(first)
    long = [w for w in re.findall(r"[A-Za-z][\w’'.&-]*", t) if len(w) > 3]
    title_case = bool(long) and sum(w[0].isupper() for w in long) / len(long) >= 0.7
    for m in tt._TOKEN.finditer(t):
        w = m.group(0)
        n = tt._norm(w)
        if n in tt._PLACES or n in tt._EMPTY or n in tt._STOP or n in _NOT_CO or n in lower or n.isdigit() or len(n) < 3 or (topic_rx and topic_rx.fullmatch(n)):
            continue
        if (w.isupper() and len(w) >= 3) or re.search(r"['’]s$", w) or re.search(r"[a-z][A-Z]", w) or n in known or (not title_case and m.start() > 0):
            out.append(n)
    return list(dict.fromkeys(out))


def cap_hits(title: str, matchers: list) -> set[str]:
    """Тикърите от priority_hits, чието попадение в заглавието започва с главна буква (AGEN — „Agenus adds …“; не „repay“, „access“). Чиста функция."""
    from src import news_aggregator as na
    hits = set(na.priority_hits(title, matchers))
    return {t for t, rx in matchers if t in hits and any(m.group(0)[:1].isupper() for m in rx.finditer(title or ""))}


def lead_name(title: str, lower: set, topic_rx=None) -> set[str]:
    """За сливането: първото име в заглавието („Innovent To Acquire Puhe …“, „China's Innovent …“ → INNOVENT), без местата, общите думи от пула и служебните. Чиста функция."""
    from src import top_themes as tt
    for m in tt._TOKEN.finditer(title or ""):
        n = tt._norm(m.group(0))
        if n in tt._PLACES or n in tt._EMPTY or n in tt._STOP or n in _NOT_CO or n.lower() in _GENERIC or n.isdigit() or len(n) < 3 \
                or (topic_rx and topic_rx.fullmatch(n)) or re.fullmatch(r"(?:CHINA|KOREA|JAPAN|INDIA)(?:N|S|’S|'S|ESE)?|U\.?S\.?|UPDATED|BREAKING|STAT\+?", n):
            continue
        return {n}
    return set()


def day_move(mv: dict | None, first_pub: str | None, ticker: str) -> dict | None:
    """
    02.01.2027 (news-0201, т. 32 / 27б): последният дневен ход на тикъра спрямо часа на ПЪРВОТО заглавие → {ticker, pct, date, when}: "after" — сесията е отворила след новината;
    "same_day" — новината е излязла в деня на сесията, преди затварянето („в деня на новината“); "none" — новината е след затварянето на последната сесия („няма сесия след
    новината“). САЩ — 09:30–16:00 Ню Йорк (13:00 в съкратен ден); чужда борса — по местния ден и часа на затваряне (ROBOTICS_FOREIGN_SESSIONS). Ходът е факт с дата, не причина.
    Без цена / дата → None. Чиста функция.
    """
    if not mv or not isinstance(mv.get("pct"), (int, float)) or not mv.get("date") or not first_pub:
        return None
    try:
        from zoneinfo import ZoneInfo
        d = dt.date.fromisoformat(str(mv["date"])[:10])
        pub = dt.datetime.fromisoformat(str(first_pub)[:16].replace("Z", "") + "+00:00")
        suf = next((k for k in config.ROBOTICS_FOREIGN_SESSIONS if str(ticker).endswith(k)), None)
        if suf:
            tz, close = config.ROBOTICS_FOREIGN_SESSIONS[suf]
            loc = pub.astimezone(ZoneInfo(tz))
            when = "after" if loc.date() < d else "same_day" if loc.date() == d and loc.strftime("%H:%M") < close else "none"
        else:
            from src import sessions
            ny = ZoneInfo("America/New_York")
            o = dt.datetime.combine(d, dt.time(9, 30), ny)
            cm = sessions.close_minute(d)
            c = dt.datetime.combine(d, dt.time(cm // 60, cm % 60), ny)
            when = "after" if pub < o else "same_day" if pub < c else "none"
    except Exception:
        return None
    return {"ticker": ticker, "pct": mv["pct"], "date": str(mv["date"])[:10], "when": when}


def attach_moves(row: dict, matchers: list, moves: dict | None, titles: list[str] | None = None) -> dict:
    """т. 32: историята (robotics.stories) — ходът с дата на компаниите от кошницата в заглавията ѝ, спрямо най-ранното заглавие. Мутира и връща row. Чиста функция по входа."""
    hs = [row.get("headline") or ""] + list(titles or [])
    pubs = [x for x in [row.get("published")] + [o.get("published") for o in row.get("rows") or row.get("items") or [] if isinstance(o, dict)] if x]
    first = min(pubs) if pubs else None
    tks = sorted({t for h in hs for t in place_free(h, matchers or [])})
    seen = {t: x for t in tks for x in [day_move((moves or {}).get(t), first, t)] if x}
    if seen:
        row["moves_seen"] = seen
    return row


def day_move_text(m: dict | None) -> str:
    """т. 32: „−7.3% (29.12)“, „+6.9% (29.12, в деня на новината)“, „няма сесия след новината“. Без цвят. Чиста функция."""
    if not m:
        return ""
    if m.get("when") == "none":
        return "няма сесия след новината"
    return (f"{m['pct']:+.1f}% ({_dm(m['date'])}" + (", в деня на новината" if m.get("when") == "same_day" else "") + ")").replace("-", "−")


def _dm(s) -> str:
    return f"{str(s)[8:10]}.{str(s)[5:7]}" if len(str(s or "")) >= 10 else "?"


def judge(rows: list[dict], *, today: str, on_topic, matchers: list | None = None, moves: dict | None = None, shown: list | None = None, event_fn=None,
          max_n: int | None = None, topic_rx=None, extra_skip: str | None = None, move_matchers: list | None = None, size_fn=None,
          move_universe: list | None = None, skip_fn=None) -> dict:
    """
    rows — редовете на robotics.news_list (headline, source, published, link, also); on_topic(заглавие) → bool; matchers — кошницата (и универса) за тикъра;
    moves — {тикър: {"pct", "date"}}; shown — [{date, w}] (показаните редове от предишните брифове); event_fn(заглавие) → вид събитие или None (биотехът — classify);
    skip_fn(заглавие) → причина или None — вън от темата преди правилото (24.12: биотехът — тест / диагностика, без рецепта, Haleon / Kenvue).
    → {"list": [...] (до max_n, с "why_in", "n_pub", "move"), "rejected": [{headline, source, published, link, why}], "n": брой проверени}. Чиста функция.
    """
    from src import biotech, company_tickers as ct, news_aggregator as na, top_themes as tt
    moves = moves or {}
    heads = [r.get("headline") or "" for r in rows] + [a.get("headline") or "" for r in rows for a in r.get("also") or []]
    lw = ct.lower_words(heads)
    lower = {w.upper() for h in heads for w in re.findall(r"\b[a-z][a-z'’-]+\b", h)}
    known = tt._known()
    keep, out = [], []
    mm = move_matchers if move_matchers is not None else matchers
    survivors = []
    reprint = {pub_key(x) for x in str(config.NEWS_REPRINT_SOURCES or "").split(",") if x.strip()}
    for r in rows:                                                                     # 1. по темата и без мнения / RSU / стари истории — всеки ред поотделно
        h = r.get("headline") or ""
        allh = [h] + [a.get("headline") or "" for a in r.get("also") or []]
        base = {k: r.get(k) for k in ("headline", "source", "published", "link")}
        if not any(on_topic(x) for x in allh):
            out.append({**base, "why": "не е по темата (няма дума от речника или име от кошницата)"})
            continue
        skip = next((w for x in allh for w in [skip_fn(x)] if w), None) if skip_fn else None
        if skip:                                                                       # 24.12.2026 (след fixes-2812-v, т. 2)
            out.append({**base, "why": skip})
            continue
        if _RSU.search(h):
            out.append({**base, "why": "раздаване на акции на мениджъри (RSU / опции)"})
            continue
        if re.search(config.NEWS_OPINION_RE, h, re.I):                                  # 02.01.2027 (т. 37 / 3): оценка, прогноза, колонка, класация — колкото и издатели да има
            out.append({**base, "why": "оценка, прогноза, класация или колонка — не е новина за компанията"})
            continue
        ne = biotech.not_event(h)
        if ne:                                                                          # т. 37: изкупуване, „актуализация“ без решение (Seer, Savara — 31.12)
            out.append({**base, "why": ne})
            continue
        if config.NEWS_QUALITY_STRICT and stake_deal(h):                                # fixes-2812-б (т. 1): DCVC, „Reports 5.19% … Stake“
            out.append({**base, "why": "сделка с дялове на фонд / акционер — не е събитие за дружеството"})
            continue
        if config.NEWS_QUALITY_STRICT and price_talk(h):                                # fixes-2812-б (т. 1): „Cools Off“, „Rebounds“, „Soars 24% on upbeat update“
            out.append({**base, "why": "коментар за цената на акцията"})
            continue
        if opinion(h) or (extra_skip and re.search(extra_skip, h, re.I)):              # 02.01.2027 (т. 27г): „… after … ruling“ — факт
            out.append({**base, "why": "мнение или обща статия"})
            continue
        rep = repeat_of(h, shown, today, keys=story_keys(h, lower, known, topic_rx), key_types={"ev"}, lower=lower,   # fixes-2812-v (т. 3): и събитие от предишен ден
                        cos=story_cos(h, matchers, lw), fund=funding_of(h, matchers, lw) if config.NEWS_STORY_SAME_CO_DAYS else None)   # т. 29 / 28
        if rep:
            out.append({**base, "why": f"стара история — показана на {_dm(rep)}"})
            continue
        if _SEC_SUMMARY.search(h):
            out.append({**base, "why": "резюме на подаване в SEC — без самото събитие"})
            continue
        old_y = [y for y in _SHOW_YEAR.findall(h) if int(y) < int(today[:4])]
        if old_y:
            out.append({**base, "why": f"стара история ({old_y[0]})"})
            continue
        survivors.append(r)
    co_of = lambda h: {c.get("ticker") or " ".join(ct.tokens(c.get("name"))) for c in ct.companies_of(h, known=matchers or [], lower_words=lw) if c.get("name")}
    fund_of = (lambda h: funding_of(h, matchers, lw)) if config.NEWS_STORY_SAME_CO_DAYS else None   # т. 28: Robbyant ×3 на 30.12 — един ред
    for r in merge_stories(survivors, lambda h: set(named(h, matchers, lower, known, topic_rx)) | lead_name(h, lower, topic_rx), co_of, fund_of):   # 2. една история — един ред; 3. (а) / (б) / (в)
        h = r.get("headline") or ""
        allh = [h] + [a.get("headline") or "" for a in r.get("also") or []]
        base = {k: r.get(k) for k in ("headline", "source", "published", "link")}
        pubs = publishers(r)
        names = named(h, matchers, lower, known, topic_rx)
        ev = (event_fn(h) if event_fn else None) or (bool(_EVENT.search(h) or _LEGAL.search(h)) and not _AHEAD.search(h) or None)   # т. 27в: и съдът
        first = min([x for x in [r.get("published")] + [a.get("published") for a in r.get("also") or []] if x] or [""]) or None
        hit_fn = place_free if config.NEWS_QUALITY_STRICT else (lambda x, m: na.priority_hits(x, m or []))   # fixes-2812-б: „China’s …“ ≠ China Leadshine
        tks = sorted({t for x in allh for t in hit_fn(x, mm or [])}                       # движението — по името от кошницата, а от универса — само име с главна буква
                     | {t for x in allh for t in cap_hits(x, move_universe or [])})           # („repay“ → RPAY, „trial access“ → ACCS — 23–24.12 — не)
        if size_fn and tks and all(size_fn(t) for t in tks):
            out.append({**base, "why": f"под прага за размер ({', '.join(f'{t}: {size_fn(t)}' for t in tks)})"})
            continue
        seen_mv = {t: x for t in sorted({t for h2 in allh for t in hit_fn(h2, mm or [])}) for x in [day_move(moves.get(t), first, t)] if x}   # т. 32: кошницата — ходът с дата
        mv = None
        for t in tks:
            m = biotech.move_after(moves.get(t), first)
            if not m and config.NEWS_QUALITY_SAME_DAY_MOVE and (day_move(moves.get(t), first, t) or {}).get("when") == "same_day":
                m = {**moves[t], "same_day": True}                                       # 02.01.2027 (т. 27б): заглавие преди затварянето — ходът в деня на новината се брои
            if m and abs(m["pct"]) >= config.NEWS_QUALITY_MOVE_PCT and (not mv or abs(m["pct"]) > abs(mv["pct"])):
                mv = {**m, "ticker": t}
        sm = None if mv else small_money(allh)                                          # 24.12.2026 (след fixes-2812-v, т. 3): mv — само от кошницата / нашите тикъри
        if sm:
            out.append({**base, "why": f"финансиране / сделка под ${config.NEWS_QUALITY_SMALL_USD / 1e6:.0f} млн ({sm[1]}) — без компания от кошницата или наш тикър "
                                       f"с ход ≥ {config.NEWS_QUALITY_MOVE_PCT:g}% след новината"})
            continue
        if not names and not ev and not mv:
            out.append({**base, "why": "обща статия — без назована компания и без събитие"})
            continue
        why = ([f"{len(pubs)} издателя"] if len(pubs) >= config.NEWS_QUALITY_MIN_PUBLISHERS else []) \
            + (["събитие при назована компания"] if ev and names else []) \
            + ([f"{mv['ticker']} {mv['pct']:+.1f}% ({_dm(mv['date'])}" + (", в деня на новината" if mv.get("same_day") else "") + ")"] if mv else [])
        if reprint and len(pubs) < 2 and {pub_key(x) for x in pubs} <= reprint:         # fixes-2812-б (т. 2): The Robot Report — стари статии с нова дата
            out.append({**base, "why": f"{pubs[0] if pubs else r.get('source')} връща и стари статии с нова дата, а датата на самата статия не се проверява (сайтът отказва "
                                       "на скрипт) — без втори издател не се брои за нова"})
            continue
        if config.NEWS_QUALITY_STRICT:                                                  # fixes-2812-б (т. 1): сама — само голямата новина; иначе две от трите
            big = next((b for x in allh for b in [big_kind(x, event_fn(x) if event_fn else None)] if b), None)
            if big and big.startswith(tuple(_MONEY_CTX) + ("съдебно решение",)) and not any(ct.companies_of(x, known=[], known_names={}, lower_words=lw) for x in allh):
                big = None                  # 02.01.2027 (т. 30): сумата без назована компания (общият модул) — държава / отрасъл не е компания („China nets … $162B“, „Drugmakers agree …“)
            if big:
                keep.append({**r, "why_in": [big] + why, "big": big, "n_pub": len(pubs), **({"move": mv} if mv else {}), **({"moves_seen": seen_mv} if seen_mv else {})})
                continue
            if len(why) < config.NEWS_QUALITY_NEED:
                miss = ([] if len(pubs) >= config.NEWS_QUALITY_MIN_PUBLISHERS else ["един издател"]) \
                    + ([] if ev and names else ["без конкретно събитие" if not ev else "събитие без назована компания"]) \
                    + ([] if mv else [f"без движение ≥ {config.NEWS_QUALITY_MOVE_PCT:g}% след новината"])
                out.append({**base, "why": (f"само едно от трите ({why[0]})" + ("; движението само по себе си не стига" if mv else "") if why else "нито едно от трите")
                                           + f" — нужни са {config.NEWS_QUALITY_NEED}, а не е голяма новина; " + "; ".join(miss)})
                continue
            keep.append({**r, "why_in": why, "n_pub": len(pubs), **({"move": mv} if mv else {}), **({"moves_seen": seen_mv} if seen_mv else {})})
            continue
        if not why:
            out.append({**base, "why": ("един издател; " if len(pubs) < config.NEWS_QUALITY_MIN_PUBLISHERS else "")
                        + ("без конкретно събитие" if not ev else "събитие без назована компания") + "; без движение ≥ "
                        + f"{config.NEWS_QUALITY_MOVE_PCT:g}% след новината"})
            continue
        keep.append({**r, "why_in": why, "n_pub": len(pubs), **({"move": mv} if mv else {}), **({"moves_seen": seen_mv} if seen_mv else {})})
    keep.sort(key=lambda x: x.get("published") or "", reverse=True)                     # най-новото …
    keep.sort(key=lambda x: (-abs((x.get("move") or {}).get("pct") or 0), -x["n_pub"]))  # … след движението и броя издатели (стабилно сортиране)
    cap = max_n or len(keep)
    for x in keep[cap:]:
        out.append({k: x.get(k) for k in ("headline", "source", "published", "link")} | {"why": f"над тавана от {cap} реда"})
    return {"list": keep[:cap], "rejected": out, "n": len(rows)}


def pick_story(rows: list[dict], **kw) -> dict:
    """
    fixes-2812-v (т. 2): история в новините (≥ ROBOTICS_STORY_PUBLISHERS издателя за едно име) — през същото правило като списъка. Всяко заглавие на историята — поотделно
    през judge (мнение, класация „Top 3 … Shares“, „Why is … surging today?“, коментар за цената, стара история — вън), с издателите на цялата история; първо голямата новина,
    после събитие при назована компания, после останалите; голямата новина зад историята — вече показана („стара история“) → цялата история е стара („old“, без по-слабо
    заглавие на нейно място). rows — [{title, source, published, link}]; kw — както за judge. → {"row": избраното (с why_in) | None, "why": защо нищо не мина, "old"}. Чиста функция.
    """
    order = sorted(range(len(rows or [])), key=lambda i: (0 if big_kind(rows[i].get("title")) else 1 if _EVENT.search(rows[i].get("title") or "") else 2,
                                                          rows[i].get("published") or ""))
    whys = []
    for i in order:
        c = rows[i]
        also = [{"source": o.get("source"), "headline": "", "published": o.get("published")} for j, o in enumerate(rows) if j != i]
        res = judge([{"headline": c.get("title"), "source": c.get("source"), "published": c.get("published"), "link": c.get("link"), "also": also}], **{**kw, "max_n": 1})
        if res["list"]:
            return {"row": res["list"][0], "why": None, "old": None}
        old = next((x["why"] for x in res["rejected"] if x["why"].startswith("стара история — показана на")), None)
        if old and big_kind(c.get("title")):                                           # главното събитие зад историята вече е показано → цялата история е стара
            return {"row": None, "why": f"събитието зад нея („{c.get('title')}“) — {old}", "old": old}
        whys += [x["why"] for x in res["rejected"]]
    uniq = list(dict.fromkeys(re.sub(r" — показана на .*$| \(\d{4}\)$", "", w) for w in whys))
    return {"row": None, "why": "; ".join(uniq[:3]) or "няма заглавия", "old": None}


def remember(shown: list | None, rows: list[dict], today: str, events: list[dict] | None = None, keys_fn=None, co_fn=None) -> list[dict]:
    """Паметта за „стара история“: показаните днес редове + предишните до NEWS_QUALITY_REPEAT_DAYS дни (повторно пускане същия ден — заменя деня).
    fixes-2812-v (т. 3): events — и заглавията на събитията (вид „ev“, до 10 на събитие); keys_fn(заглавие) → отличителните имена ("k") — с вида събитие ("c"). Чиста функция.
    02.01.2027 (т. 28 / 29): co_fn(заглавие) → (компаниите, (кой набира пари, рундът)) — "co", "fs", "r"; събитието — и дружеството ("ek") и видът ("kind") — т. 4."""
    d0 = dt.date.fromisoformat(today)
    old = [s for s in shown or [] if s.get("date") and s["date"] < today and (d0 - dt.date.fromisoformat(s["date"])).days <= config.NEWS_QUALITY_REPEAT_DAYS]

    def ent(h, t=None, e=None):
        x = {"date": today, "w": sorted(words(h)), "n": sorted(nums(h))} | ({"k": sorted(keys_fn(h)), "c": sorted(cats(h))} if keys_fn else {}) | ({"t": t} if t else {})
        if co_fn:
            co, fund = co_fn(h)
            x |= {"co": sorted(co)} | ({"fs": sorted(fund[0])} if fund and fund[0] else {}) | ({"r": fund[1]} if fund and fund[1] else {})
        if e is not None and config.NEWS_EVENT_REPEAT:
            x |= {"ek": event_key(e), "kind": e.get("kind"), "dk": sorted(event_drugs(e, keys_fn or story_keys))}
        return x
    return old + [ent(r.get("headline")) for r in rows] + [ent(h, "ev", e) for e in events or [] for h in (e.get("all") or [e.get("headline")])[:10] if h]


def event_drugs(e: dict, keys_of) -> set[str]:
    """Лекарствата / продуктите на събитието: отличителните имена от всичките му заглавия без името и тикъра на дружеството."""
    own = {x.upper() for x in words(e.get("name") or "")} | ({e["ticker"].upper()} if e.get("ticker") else set())
    return {k for h in (e.get("all") or [e.get("headline")])[:10] if h for k in keys_of(h)} - own


def event_key(e: dict) -> str | None:
    """Дружеството на събитие в биотеха: тикърът или „name:<името>“ (без тикър в САЩ, голям фармацевт без тикър)."""
    from src import biotech
    return e.get("ticker") or (("name:" + biotech.name_key(e["name"])) if e.get("name") else None)


def event_repeat(e: dict, shown: list | None, today: str, keys_of) -> str | None:
    """
    02.01.2027 (news-0201 т. 4 / 28): събитие, показано на главната в предишен бриф (до NEWS_QUALITY_REPEAT_DAYS дни) → датата. Същото дружество и същият вид събитие
    (Viatris — одобрение на 24.12 и „US FDA approves Viatris' non-opioid pain treatment“ на 28.12); ако и двете назовават лекарство / продукт — поне едно общо (две
    различни одобрения на едно дружество — не). Стар запис без дружество — по същата история (отличително име + вид, same_story). Чиста функция.
    """
    if not config.NEWS_EVENT_REPEAT or not shown:
        return None
    hs = [h for h in (e.get("all") or [e.get("headline")])[:10] if h]
    ek, kind = event_key(e), e.get("kind")
    own = {x.upper() for x in words(e.get("name") or "")} | ({e["ticker"].upper()} if e.get("ticker") else set())
    dk = event_drugs(e, keys_of)
    d0 = dt.date.fromisoformat(today)
    for s in sorted(shown, key=lambda x: x.get("date") or "", reverse=True):
        d = s.get("date") or ""
        if (s.get("t") or "news") != "ev" or not d or d >= today or (d0 - dt.date.fromisoformat(d)).days > config.NEWS_QUALITY_REPEAT_DAYS:
            continue
        if "ek" in s:
            if s["ek"] == ek and s.get("kind") == kind:
                sk = set(s["dk"] if "dk" in s else s.get("k") or []) - own           # лекарствата на цялото старо събитие (всичките му заглавия)
                if not (dk and sk) or dk & sk:
                    return d
            continue
        if any(same_story(keys_of(h), words(h), cats(h), s) for h in hs):
            return d
    return None


def ct_lower(titles: list) -> set:
    from src import company_tickers as ct
    return ct.lower_words([t or "" for t in titles])


def co_pair(matchers=None, lw=None):
    """co_fn за remember: (компаниите, (кой набира пари, рундът))."""
    return lambda h: (story_cos(h, matchers, lw), funding_of(h, matchers, lw))


def _seed_events(b: dict, d: str) -> list[dict]:
    """Събитията на биотеха от брифа, стигнали до главната (main_order — правилото на render) → записи „ev“ с дружеството и вида. Провал → []."""
    try:
        from src import biotech
        bio = b.get("biotech") or {}
        m = biotech.main_order(biotech.main_candidates((bio.get("events") or [])[:config.BIOTECH_EVENTS_MAX]), (bio.get("news") or {}).get("list") or [])
        return [{"date": d, "w": sorted(words(h)), "n": sorted(nums(h)), "k": sorted(story_keys(h)), "c": sorted(cats(h)), "t": "ev",
                 "ek": event_key(x["row"]), "kind": x["row"].get("kind"), "dk": sorted(event_drugs(x["row"], story_keys))}
                for x in m if x["type"] == "event" for h in (x["row"].get("all") or [x["row"].get("headline")])[:10] if h]
    except Exception as e:
        print(f"[news_quality] паметта — събитията от брифа {d}: {type(e).__name__}: {e}")
        return []


def seed_from_briefs(kind: str, today: str, data_dir=None) -> list[dict]:
    """Без памет (първото пускане) — показаните редове от брифовете в data/ от последните NEWS_QUALITY_REPEAT_DAYS дни. Провал → []."""
    import json
    import pathlib
    out = []
    try:
        d0 = dt.date.fromisoformat(today)
        base = pathlib.Path(data_dir or config.DATA_DIR)
        for i in range(1, config.NEWS_QUALITY_REPEAT_DAYS + 1):
            d = (d0 - dt.timedelta(days=i)).isoformat()
            f = base / f"{d}.json"
            if not f.exists():
                continue
            b = json.loads(f.read_text(encoding="utf-8"))
            for r in ((b.get(kind) or {}).get("news") or {}).get("list") or []:
                out.append({"date": d, "w": sorted(words(r.get("headline"))), "n": sorted(nums(r.get("headline")))})
            if kind == "biotech" and config.NEWS_EVENT_REPEAT:                         # 02.01.2027 (т. 4): и събитията, стигнали до главната (Viatris — 24.12)
                out += _seed_events(b, d)
    except Exception as e:
        print(f"[news_quality] паметта от брифовете ({kind}): {type(e).__name__}: {e}")
    return out


def rules_text(max_n: int | None = None, main_n: int | None = None) -> str:
    if config.NEWS_QUALITY_STRICT:                                                     # fixes-2812-б (т. 1 / т. 2)
        rp = [x.strip() for x in str(config.NEWS_REPRINT_SOURCES or "").split(",") if x.strip()]
        return (f"Новините — по качество, не по брой (до {max_n or config.ROBOTICS_LIST_MAX} в одита, до {main_n or config.ROBOTICS_MAIN_ROWS} на главната — само таван): по темата "
                f"(дума от речника или име от кошницата); сама минава само голямата новина — решение на FDA или друг регулатор, резултат от фаза 2 / 3, придобиване, поръчка, "
                f"договор или финансиране с обявена сума ≥ ${config.NEWS_QUALITY_BIG_USD / 1e6:.0f} млн, забрана или изтегляне; всичко друго — {config.NEWS_QUALITY_NEED} от трите: "
                f"≥ {config.NEWS_QUALITY_MIN_PUBLISHERS} независими издателя, конкретно събитие при назована компания, движение на акцията ≥ {config.NEWS_QUALITY_MOVE_PCT:g}% "
                f"в сесия след новината (движението само по себе си не стига); вън — мнения и общи статии, коментари за цената на акцията, сделки с дялове на фондове, "
                f"раздаване на акции на мениджъри (RSU), стара история с нова статия"
                + (f", финансиране / инвестиция / сделка с обявена сума под ${config.NEWS_QUALITY_SMALL_USD / 1e6:.0f} млн (освен за компания от кошницата или наш тикър "
                   f"с ход ≥ {config.NEWS_QUALITY_MOVE_PCT:g}% след новината)" if config.NEWS_QUALITY_SMALL_USD else "")
                + (f"; {', '.join(rp)} — само с втори издател (връща и стари статии с нова дата, а датата на статията не се проверява)" if rp else "")
                + "; ред — движението, издателите, после най-новото; без AI")
    return (f"Новините — по качество, не по брой (до {max_n or config.ROBOTICS_LIST_MAX} — само таван): по темата (дума от речника или име от кошницата) и поне едно от трите — "
            f"≥ {config.NEWS_QUALITY_MIN_PUBLISHERS} независими издателя, конкретно събитие при назована компания (поръчка, договор, придобиване, финансиране, нов продукт или "
            f"внедряване, резултат от изпитване, решение на регулатор, забрана, изтегляне), движение на акцията ≥ {config.NEWS_QUALITY_MOVE_PCT:g}% в сесия след новината; "
            f"вън — мнения и общи статии, раздаване на акции на мениджъри (RSU), стара история с нова статия; ред — движението, издателите, после най-новото; без AI")


def view(news: dict | None) -> dict:
    """За шаблона: редовете с движението („ТИКЪР +7.2% (23.12)“), отхвърлените (одитът) и редът „няма съществени новини“. Стар бриф (без проверката) → quality False. Чиста функция."""
    news = news or {}
    q = "rejected" in news
    rows = []
    for n in news.get("list") or []:
        mv = n.get("move") or {}
        rows.append({**n, "move_txt": (f"{mv['ticker']} {mv['pct']:+.1f}% ({_dm(mv.get('date'))})".replace("-", "−") if isinstance(mv.get("pct"), (int, float)) else "")})
    rej = news.get("rejected") or []
    return {"quality": q, "rows": rows, "rejected": rej,
            "none": (f"Новини: няма съществени" if q and not rows else None),
            "none_audit": (f" — {len([x for x in rej if not str(x.get('why', '')).startswith('над тавана')])} заглавия по темата не минаха правилата (виж по-долу)" if q and not rows and rej else "")}

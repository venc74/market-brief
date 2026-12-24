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
    r"sees|predicts|looks (?:reasonable|cheap|expensive|attractive|undervalued|overvalued|interesting)|still cheap)\b", re.I)
# 2. раздаване на акции на мениджъри
_RSU = re.compile(r"\b(?:RSUs?|restricted stock units?|performance (?:stock|share) units?|PSUs|inducement (?:grants?|awards?)|equity (?:grants?|awards?)|"
                  r"stock option (?:grants?|awards?)|(?:awarded|receives?|granted) [\d,.]+ (?:shares|options|units))\b", re.I)
# 3б. конкретно събитие (и биотехът — biotech.classify: фаза 2 / 3, FDA, сделка, емисия, пускане)
_EVENT = re.compile(
    r"\b(?:orders?|ordered|purchase orders?|contracts?|awarded|wins? .{0,25}(?:contract|deal|order|tender)|signs? (?:an? )?(?:deal|contract|agreement|order|mou|partnership)|"
    r"agreements?|deal with|partners? with|partnership|teams? up|selects?|chooses|"
    r"acquir(?:e|es|ed|ing)|acquisition|buys|to buy|takeover|merger|merges?|licens(?:e|es|ed|ing)|"
    r"raises?|raised|funding|financing|series [a-f]|seed round|invests?|investment in|IPO|goes public|public offering|backs .{0,40}\bround|"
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
         "move": r"\b(?:soars?|surges?|jumps?|plunges?|plummets?|tumbles?|crash\w*|falls?|fell|drops?|rall(?:y|ies)|slumps?|sinks?|record high)\b"}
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


def merge_stories(rows: list[dict], name_of) -> list[dict]:
    """
    Една история — един ред: два реда с общо назовано дружество, общ вид събитие и (общо число, или ≥ 2 общи имена, или ≥ 2 общи думи извън имената, или движение
    на акцията и в двата) са една история (Slip Robotics „$60 Million“ ×2, Veraxa ×3, AbbVie – Raynovent ×4 — 18–22.12). Сравнява се ред с ред (не със сбора на групата —
    иначе групата расте по веригата); групата — по реда на първия; другите — в „+N издателя“. Чиста функция.
    """
    meta = []
    for r in rows:
        h = r.get("headline") or ""
        ns = set(name_of(h))
        meta.append((ns, cats(h), nums(h), words(h) - {x.lower() for x in ns} - _GENERIC))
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


_GENERIC = {"robotics", "robot", "robots", "biotech", "pharma", "phase", "trial", "trials", "study", "data", "drug", "drugs", "fda", "deal", "million", "billion",
            "company", "startup", "shares", "stock", "announces", "chinese", "korean", "japanese", "new", "first", "global", "cancer", "therapy", "humanoid"}


def _same(a, b) -> bool:
    """Една история: общо име, общ вид събитие и (общо число, ≥ 2 общи имена, ≥ 2 общи думи или движение на акцията и в двата). Чиста функция."""
    ns, c, nm, w = a
    ons, oc, onm, ow = b
    share_c = c & oc
    shared = (ns & ons) | (ns & {x.upper() for x in ow}) | (ons & {x.upper() for x in w})   # „Raynovent’s“ — име в едното, дума в другото („… with Raynovent, …“)
    if not shared or not share_c:
        return False
    return bool((nm & onm) or len(shared) >= 2 or len(w & ow) >= 2 or "move" in share_c)


_SEC_SUMMARY = re.compile(r"\bSEC Filing\b|\bfiled SEC Form\b|\bForm (?:POS AM|8-K|10-Q|10-K|S-\d|424B\d|SC 13[DG])\b", re.I)
# изложение / конференция с минала година („Keenon launches new T8 delivery robot at IREX2022“ — 23.12)
_SHOW_YEAR = re.compile(r"\b(?:IREX|CES|MODEX|ProMat|Automatica|Hannover Messe|ASH|ASCO|ESMO|AACR|JPM|BIO|IROS|ICRA)\s?(20\d\d)\b")
# „Names X To Board Ahead Of Bel-Sar Phase 3 Readout“ — бъдещо събитие, не събитие
_AHEAD = re.compile(r"\b(?:ahead of|to present|will present|to report|expects?|plans? to)\b.{0,50}\b(?:readout|data|results?|top-?line|phase|approval|launch)\b", re.I)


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


def repeat_of(title: str, shown: list[dict] | None, today: str) -> str | None:
    """Стара история: ≥ ROBOTICS_LIST_SAME_STORY общи думи (от по-краткото заглавие) с ред, показан в брифа от предишен ден (до NEWS_QUALITY_REPEAT_DAYS) → датата. Чиста функция."""
    w = words(title)
    if not w:
        return None
    d0 = dt.date.fromisoformat(today)
    for s in sorted(shown or [], key=lambda x: x.get("date") or "", reverse=True):
        d = s.get("date") or ""
        if not d or d >= today or (d0 - dt.date.fromisoformat(d)).days > config.NEWS_QUALITY_REPEAT_DAYS:
            continue
        o = set(s.get("w") or [])
        if o and len(w & o) / min(len(w), len(o)) >= config.ROBOTICS_LIST_SAME_STORY:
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


def _dm(s) -> str:
    return f"{str(s)[8:10]}.{str(s)[5:7]}" if len(str(s or "")) >= 10 else "?"


def judge(rows: list[dict], *, today: str, on_topic, matchers: list | None = None, moves: dict | None = None, shown: list | None = None, event_fn=None,
          max_n: int | None = None, topic_rx=None, extra_skip: str | None = None, move_matchers: list | None = None, size_fn=None,
          move_universe: list | None = None) -> dict:
    """
    rows — редовете на robotics.news_list (headline, source, published, link, also); on_topic(заглавие) → bool; matchers — кошницата (и универса) за тикъра;
    moves — {тикър: {"pct", "date"}}; shown — [{date, w}] (показаните редове от предишните брифове); event_fn(заглавие) → вид събитие или None (биотехът — classify).
    → {"list": [...] (до max_n, с "why_in", "n_pub", "move"), "rejected": [{headline, source, published, link, why}], "n": брой проверени}. Чиста функция.
    """
    from src import biotech, news_aggregator as na, top_themes as tt
    moves = moves or {}
    heads = [r.get("headline") or "" for r in rows] + [a.get("headline") or "" for r in rows for a in r.get("also") or []]
    lower = {w.upper() for h in heads for w in re.findall(r"\b[a-z][a-z'’-]+\b", h)}
    known = tt._known()
    keep, out = [], []
    mm = move_matchers if move_matchers is not None else matchers
    survivors = []
    for r in rows:                                                                     # 1. по темата и без мнения / RSU / стари истории — всеки ред поотделно
        h = r.get("headline") or ""
        allh = [h] + [a.get("headline") or "" for a in r.get("also") or []]
        base = {k: r.get(k) for k in ("headline", "source", "published", "link")}
        if not any(on_topic(x) for x in allh):
            out.append({**base, "why": "не е по темата (няма дума от речника или име от кошницата)"})
            continue
        if _RSU.search(h):
            out.append({**base, "why": "раздаване на акции на мениджъри (RSU / опции)"})
            continue
        if _OPINION.search(h) or (extra_skip and re.search(extra_skip, h, re.I)):
            out.append({**base, "why": "мнение или обща статия"})
            continue
        rep = repeat_of(h, shown, today)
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
    for r in merge_stories(survivors, lambda h: set(named(h, matchers, lower, known, topic_rx)) | lead_name(h, lower, topic_rx)):   # 2. една история — един ред; 3. (а) / (б) / (в)
        h = r.get("headline") or ""
        allh = [h] + [a.get("headline") or "" for a in r.get("also") or []]
        base = {k: r.get(k) for k in ("headline", "source", "published", "link")}
        pubs = publishers(r)
        names = named(h, matchers, lower, known, topic_rx)
        ev = (event_fn(h) if event_fn else None) or (bool(_EVENT.search(h)) and not _AHEAD.search(h) or None)
        first = min([x for x in [r.get("published")] + [a.get("published") for a in r.get("also") or []] if x] or [""]) or None
        tks = sorted({t for x in allh for t in na.priority_hits(x, mm or [])}              # движението — по името от кошницата, а от универса — само име с главна буква
                     | {t for x in allh for t in cap_hits(x, move_universe or [])})           # („repay“ → RPAY, „trial access“ → ACCS — 23–24.12 — не)
        if size_fn and tks and all(size_fn(t) for t in tks):
            out.append({**base, "why": f"под прага за размер ({', '.join(f'{t}: {size_fn(t)}' for t in tks)})"})
            continue
        mv = None
        for t in tks:
            m = biotech.move_after(moves.get(t), first)
            if m and abs(m["pct"]) >= config.NEWS_QUALITY_MOVE_PCT and (not mv or abs(m["pct"]) > abs(mv["pct"])):
                mv = {**m, "ticker": t}
        if not names and not ev and not mv:
            out.append({**base, "why": "обща статия — без назована компания и без събитие"})
            continue
        why = ([f"{len(pubs)} издателя"] if len(pubs) >= config.NEWS_QUALITY_MIN_PUBLISHERS else []) \
            + (["събитие при назована компания"] if ev and names else []) \
            + ([f"{mv['ticker']} {mv['pct']:+.1f}% ({_dm(mv['date'])})"] if mv else [])
        if not why:
            out.append({**base, "why": ("един издател; " if len(pubs) < config.NEWS_QUALITY_MIN_PUBLISHERS else "")
                        + ("без конкретно събитие" if not ev else "събитие без назована компания") + "; без движение ≥ "
                        + f"{config.NEWS_QUALITY_MOVE_PCT:g}% след новината"})
            continue
        keep.append({**r, "why_in": why, "n_pub": len(pubs), **({"move": mv} if mv else {})})
    keep.sort(key=lambda x: x.get("published") or "", reverse=True)                     # най-новото …
    keep.sort(key=lambda x: (-abs((x.get("move") or {}).get("pct") or 0), -x["n_pub"]))  # … след движението и броя издатели (стабилно сортиране)
    cap = max_n or len(keep)
    for x in keep[cap:]:
        out.append({k: x.get(k) for k in ("headline", "source", "published", "link")} | {"why": f"над тавана от {cap} реда"})
    return {"list": keep[:cap], "rejected": out, "n": len(rows)}


def remember(shown: list | None, rows: list[dict], today: str) -> list[dict]:
    """Паметта за „стара история“: показаните днес редове + предишните до NEWS_QUALITY_REPEAT_DAYS дни (повторно пускане същия ден — заменя деня). Чиста функция."""
    d0 = dt.date.fromisoformat(today)
    old = [s for s in shown or [] if s.get("date") and s["date"] < today and (d0 - dt.date.fromisoformat(s["date"])).days <= config.NEWS_QUALITY_REPEAT_DAYS]
    return old + [{"date": today, "w": sorted(words(r.get("headline")))} for r in rows]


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
                out.append({"date": d, "w": sorted(words(r.get("headline")))})
    except Exception as e:
        print(f"[news_quality] паметта от брифовете ({kind}): {type(e).__name__}: {e}")
    return out


def rules_text(max_n: int | None = None) -> str:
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

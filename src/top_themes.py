"""
19.11.2026 (пакет 19.11, т. 2): ТОП ТЕМИТЕ на деня — от кода, без ръчни списъци и без AI. Заглавията от всички източници за прозореца (главните фийдове + първата страница / световните
новини: FT World, Reuters World — config.NEWS_FRONT_FEEDS) се групират по общи ключови имена: собствени имена и съкращения от заглавието („Xi“, „Putin“, „Anthropic“, „IPO“);
първата дума — само ако е име и другаде (не „Stocks“). Кандидат е едно име (не по-често от config.THEME_SINGLE_MAX_SHARE от заглавията — „Trump“, „China“ са твърде общи сами)
или двойка имена, които са заедно в заглавията; тема е кандидат с ≥ config.THEME_MIN_PUBLISHERS издателя (FT, Reuters, AP, CNBC) или ≥ config.THEME_MIN_HEADLINES заглавия.
Припокриващите се кандидати се сливат; първи са темите с заглавие от първата страница, после по издатели и заглавия; до config.THEME_MAX.

Темата влиза в пула към подбора първа и задължително (news_aggregator), редът „Топ теми“ под „Нощта“ дава дословното заглавие (от първата страница, иначе от най-надеждния
източник), броя източници и часа; AI в макрото може да я спомене само с факти от тези заглавия (ai_brief — блокът и проверката на твърденията срещу заглавията).
Реално 19.11: срещата Тръмп–Си–Путин — 12 заглавия в пула от 4 издателя (подборът взе едно, трето по ред; разказът не я спомена). Чисти функции.
"""
from __future__ import annotations

import functools
import itertools
import re

import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
import config

_SUFFIX = re.compile(r"\s+-\s+(?:Reuters|AP News|AP|CNBC|Financial Times|FT|Bloomberg)\s*$")
_TOKEN = re.compile(r"[A-Z][A-Za-z0-9&’'.-]*[A-Za-z0-9]|[A-Z]{2,}")
_STOP = {"US", "U.S", "UK", "EU", "THE", "A", "AN", "NEW", "DAY", "LIVE", "UPDATE", "UPDATES", "EXCLUSIVE", "BREAKINGVIEWS", "COMMENTARY", "ANALYSIS", "INSTANT", "VIEW",
         "TRADING", "FACTBOX", "EXPLAINER", "HERE", "WHAT", "WHY", "HOW", "WHO", "STOCKS", "STOCK", "WALL", "STREET", "DOW", "NASDAQ", "S&P", "MARKETS", "MARKET", "GLOBAL",
         "WEEK", "AHEAD", "VIDEO", "REUTERS", "AP", "CNBC", "FT", "NEWS", "INC", "CO", "CORP", "CEO", "CFO", "Q1", "Q2", "Q3", "Q4", "TAKEAWAYS", "MORNING", "BID", "OPINION",
         "MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY", "SUNDAY", "JANUARY", "FEBRUARY", "MARCH", "APRIL", "MAY", "JUNE", "JULY", "AUGUST", "SEPTEMBER",
         "OCTOBER", "NOVEMBER", "DECEMBER", "I", "MY", "OUR", "WE", "HE", "SHE", "IT", "THEY", "THIS", "THAT", "AS", "AT", "IN", "ON", "FOR", "TO", "OF", "AND", "OR", "BUT", "IF",
         "IS", "ARE", "WILL", "CAN", "SAYS", "SAY", "SAID", "TOP", "BIG", "MORE", "MOST", "AFTER", "BEFORE", "WITH", "FROM", "BY", "OVER", "UNDER", "UP", "DOWN", "ALL", "NO",
         "NOT", "YES", "FIRST", "LAST", "NEXT", "EARNINGS", "AI",
         # общи думи от имена („Deutsche Bank“ и „Bank of England“ не са една тема)
         "BANK", "BANKS", "GROUP", "FUND", "FUNDS", "CAPITAL", "HOLDINGS", "PARTNERS", "INTERNATIONAL", "NATIONAL", "CENTRAL", "FEDERAL", "STATE", "STATES", "UNITED",
         "COMPANY", "COMPANIES", "MINISTER", "PRESIDENT", "PM", "GOVERNMENT", "OFFICIALS", "LEADERS", "INVESTORS", "NEWSLETTER", "INSIDE", "SUMMIT"}
# 19.11.2026: държава / регион / град САМА не е тема („India“ на 19.11 — Adani, Бангладеш, индийският пазар, Fairfax: 6 несвързани заглавия); в двойка — да („Putin“ + „Ukraine“)
_PLACES = {"CHINA", "INDIA", "JAPAN", "RUSSIA", "UKRAINE", "IRAN", "ISRAEL", "GAZA", "BRITAIN", "BRITISH", "GERMANY", "GERMAN", "FRANCE", "FRENCH", "ITALY", "SPAIN", "EUROPE",
           "EUROPEAN", "ASIA", "ASIAN", "ASIA-PACIFIC", "AFRICA", "CANADA", "MEXICO", "BRAZIL", "KOREA", "SOUTH", "NORTH", "TAIWAN", "AUSTRALIA", "BANGLADESH", "PAKISTAN",
           "TURKEY", "SAUDI", "ARABIA", "GULF", "MIDDLE", "EAST", "WEST", "WASHINGTON", "BEIJING", "MOSCOW", "LONDON", "TOKYO", "PARIS", "BERLIN", "AMERICA", "AMERICAN",
           "CHINESE", "RUSSIAN", "JAPANESE", "INDIAN", "KOREAN", "VENEZUELA", "ARGENTINA", "INDONESIA", "VIETNAM", "SWITZERLAND", "SWISS", "NETHERLANDS", "POLAND", "SWEDEN",
           "NORWAY", "DENMARK", "IRELAND", "SCOTLAND", "SCOTCH", "APEC", "G7", "G20", "NATO", "UN",
           "AUSTRALIAN", "YORK", "TEXAS", "FLORIDA", "CALIFORNIA"}                 # 19.12.2026 (пакет 19.12, В2): „Texas“ (TSMC, Texas Tech, Венецуела), „York“ (New York)
_PLACES |= {"US"}                                                            # fixes-2812 (т. 3): място (тема само в двойка с друго място — themes())
_PLACES_BASE = set(_PLACES)
# 22.12.2026 (пакет 22.12, Г1): още държави (Singapore 21.12 — Megaspeed, аукцион на чанти: несвързани; Serbia 14.12). В темите — само при config.THEME_LONE_NAME_RULE
# (без правилото „Serbia“ сама е тема, както преди); роботиката ги изключва винаги (държава не е име на компания — в нито един запис досега)
_PLACES |= {"SINGAPORE", "SERBIA", "PHILIPPINES", "THAILAND", "MALAYSIA", "NIGERIA", "EGYPT", "SYRIA", "LEBANON", "IRAQ", "YEMEN", "QATAR", "UAE", "CHILE", "PERU",
           "COLOMBIA", "CUBA", "GREECE", "BELGIUM", "AUSTRIA", "PORTUGAL", "FINLAND", "HUNGARY", "ROMANIA", "CZECH", "NEPAL", "AFGHANISTAN", "KENYA", "ETHIOPIA",
           "SUDAN", "LIBYA", "GREENLAND", "NEW ZEALAND", "ZEALAND"}
# 19.12.2026 (пакет 19.12, В2): празни думи — институция / дума от съставно име, сама (или две такива заедно) не е тема, независимо дали я има в пула с малка буква (правилото от 17.12
# пропускаше „Department“ на 18.12 — Justice, State и Labor Department, 4 несвързани заглавия; едното беше от историята Lutnick – Nvidia и я цепеше на две; „House“ 10.12 и 11.12).
_EMPTY = {"DEPARTMENT", "DEPARTMENTS", "MINISTRY", "COMMITTEE", "COMMISSION", "AGENCY", "OFFICE", "BUREAU", "AUTHORITY", "COUNCIL", "JUSTICE", "LABOR", "HOUSE", "WHITE", "CITY", "MAN", "WOMAN",
          "COURT", "SUPREME", "TIMES", "ST", "CHRISTMAS", "MICHAEL"}


def _known() -> set[str]:
    """04.12.2026 (А1б): известните имена (translate.KNOWN_NAMES — честите имена от историята на брифовете), главни; провал → празно (както до 04.12)."""
    try:
        from src import translate
        return {_norm(n) for n in translate.KNOWN_NAMES}
    except Exception:
        return set()


def publisher(source: str | None) -> str:
    """Издателят на фийда — „Reuters Business“ / „Reuters World“ → Reuters, „Financial Times“ / „FT World“ → FT."""
    s = (source or "").lower()
    return "Reuters" if "reuters" in s else "FT" if ("ft" in s.split() or "financial times" in s or s.startswith("ft")) else "AP" if s.startswith("ap") else "CNBC" if "cnbc" in s else (source or "?")


def _norm(tok: str) -> str:
    t = tok.replace("’", "'")
    t = re.sub(r"'s$|'$", "", t).strip(".-'")
    return {"U.S": "US", "U.S.": "US", "U.K": "UK"}.get(t, t).upper()


# 17.12.2026 (пакет 17.12, Б1): съставно име „X of Y“ (Bank of England, House of Lords) — ЕДНО име, не „ENGLAND“; съкращението му (BoE) — същото име (aliases в themes)
_COMPOUND = re.compile(r"\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)\s+of\s+(?:the\s+)?([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)\b")


def compounds(title: str) -> list[tuple[str, int, int]]:
    """17.12.2026 (Б1): съставните имена в заглавието → [(ИМЕ, начало, край)]; „Bank of England holds …“ → [("BANK OF ENGLAND", 0, 15)]. Чиста функция."""
    t = _SUFFIX.sub("", title or "")
    return [(f"{m.group(1)} OF {m.group(2)}".upper(), m.start(), m.end()) for m in _COMPOUND.finditer(t)]


def acronym(name: str) -> str:
    """17.12.2026 (Б1): „BANK OF ENGLAND“ → „BOE“ (първите букви на думите, вкл. OF)."""
    return "".join(w[0] for w in name.split())


def tokens(title: str, later_caps: set | None = None, known: set | None = None, aliases: dict | None = None) -> set[str]:
    """
    Ключовите имена в заглавието (нормализирани, главни). Първата дума — само ако е съкращение, притежателна („Nvidia's“), е име и по-нататък в друго заглавие, или (04.12.2026,
    пакет 30.11–04.12, А1б) е известно име (known — translate.KNOWN_NAMES): на 03.12 „Anthropic, others support US post-quantum encryption guidance“ (Reuters) и „Anthropic gives the
    encryption industry a scare“ (CNBC) не даваха нито един токен — „Anthropic“ беше първа дума и в двете.
    """
    t = _SUFFIX.sub("", title or "")
    out = set()
    spans = []
    for name, a, b in compounds(t):                                          # 17.12.2026 (Б1): съставното име е ключ; думите в него — не поотделно
        out.add(name); spans.append((a, b))
    for k, m in enumerate(_TOKEN.finditer(t)):
        raw = m.group(0)
        if any(a <= m.start() < b for a, b in spans):
            continue
        n = _norm(raw)
        if config.THEME_US_PLACE and n in ("U.S", "U.S.A", "USA") and raw[:1] == "U":   # fixes-2812 (т. 3): „U.S.“ / „USA“ — едно място с „US“
            n = "US"
        if aliases and n in aliases:                                          # BOE → BANK OF ENGLAND, когато съставното име е в пула
            out.add(aliases[n]); continue
        if not n or (n in _STOP and not (config.THEME_US_PLACE and n == "US")) or len(n) < 2:
            continue
        if m.start() == 0 and not (raw.isupper() or re.search(r"['’]s$", raw) or (later_caps is not None and n in later_caps) or (known is not None and n in known)):
            continue
        out.add(n)
    return out


def titled_names(titles: list[str]) -> set[str]:
    """22.12.2026 (Г1): имената след титла в пула („President Trump“, „PM Eisenkot“, „Senator Warren“) — хора; сами не са тема. Чиста функция."""
    rx = re.compile(r"\b" + config.THEME_PERSON_TITLES + r"\s+(?:[A-Z][a-z]+\s+)?([A-Z][A-Za-z'’-]+)")
    return {_norm(m.group(1)) for t in titles for m in rx.finditer(_SUFFIX.sub("", t or ""))}


def events(title: str) -> set[str]:
    """22.12.2026 (Г1, допълнение): общите думи за събитие в заглавието → групите им (config.THEME_EVENT_WORDS; „blasts“, „explosion“ → EXPLOSION). Чиста функция."""
    t = _SUFFIX.sub("", title or "")
    return {k for k, (_, rx) in config.THEME_EVENT_WORDS.items() if re.search(rx, t, re.I)}


def _stems(title: str, names: set) -> set:
    """22.12.2026 (Г1 „една история“): смислените думи на заглавието (4+ букви, без служебните и без имената), множественото число — към единственото. Чиста функция."""
    out = set()
    for w in _story_words(title, names):
        w = re.sub(r"['’]s$", "", w).strip("'’-")
        if len(w) > 4 and w.endswith("s") and not w.endswith("ss"):
            w = w[:-1]
        if len(w) >= 4 and w.upper() not in names:
            out.add(w)
    return out


def story_group(idx: list, uniq: list, names: set) -> list | None:
    """
    22.12.2026 (Г1 „една история“): най-голямата група заглавия от idx, които споделят ≥ config.THEME_LONE_STORY_MIN_WORDS смислени думи освен имената
    (всички в групата — едни и същи думи). Минава като другите теми (≥ THEME_MIN_PUBLISHERS издателя ИЛИ ≥ THEME_MIN_HEADLINES заглавия), но винаги
    ≥ THEME_LONE_STORY_MIN_PUBLISHERS издателя. → индексите на групата или None. Чиста функция.
    """
    k = config.THEME_LONE_STORY_MIN_WORDS
    words = {i: _stems(uniq[i]["title"], names) for i in idx}
    by_set: dict = {}
    for i in idx:
        for combo in itertools.combinations(sorted(words[i]), k):
            by_set.setdefault(combo, set()).add(i)
    best = None
    for combo, g in by_set.items():
        if len(g) < 2:
            continue
        pubs = {publisher(uniq[i]["source"]) for i in g}
        if len(pubs) < config.THEME_LONE_STORY_MIN_PUBLISHERS or not (len(pubs) >= config.THEME_MIN_PUBLISHERS or len(g) >= config.THEME_MIN_HEADLINES):
            continue
        rank = (len(pubs), len(g), combo)
        if best is None or rank[:2] > best[0][:2]:
            best = (rank, g)
    return sorted(best[1]) if best else None


def names_of(t: dict | None) -> set[str]:
    """22.12.2026 (Г3): имената на тема — от полето names; стар запис без него — от ключа („Senate–Trump“ → {SENATE, TRUMP}). Ред и главни букви не важат. Чиста функция."""
    t = t or {}
    if t.get("names"):
        return {_norm(x) for x in t["names"]}
    return {_norm(x) for x in (t.get("key") or "").split("–") if x.strip()}            # само тирето между имената; „Ocasio-Cortez“ е едно име


def _later_caps(titles: list[str]) -> set[str]:
    s = set()
    for t in titles:
        for m in _TOKEN.finditer(_SUFFIX.sub("", t or "")):
            if m.start() > 0:
                s.add(_norm(m.group(0)))
    return s


_SOFT, _MARKET, _KEEP_DEATH = re.compile(config.THEME_SOFT_RE, re.I), re.compile(config.THEME_MARKET_RE, re.I), re.compile(config.THEME_KEEP_DEATH_RE, re.I)
SOFT_DROPPED: dict = {}                                                         # fixes-2812 (т. 3): последното пускане — темите, паднали като кино / спорт / личности


def _us_pair(key) -> bool:
    """fixes-2812 (т. 3): двойка от места с US („China–US“, „Iran–US“)."""
    return "US" in key and set(key) <= _PLACES_BASE


def soft_theme(titles: list[str], matchers: list | None = None) -> bool:
    """
    fixes-2812 (т. 3, 24.12.2026): кино, спорт, личности без връзка с пазара, икономиката или наш тикър — не са тема: ≥ половината заглавия — от THEME_SOFT_RE и нито едно —
    от THEME_MARKET_RE или с наш тикър; смърт на шеф на компания или държавен глава (THEME_KEEP_DEATH_RE) — остава. Чиста функция.
    """
    ts = [_SUFFIX.sub("", t or "") for t in titles if t]
    if not ts or any(_KEEP_DEATH.search(t) for t in ts) or any(_MARKET.search(t) for t in ts):
        return False
    if matchers:
        from src import news_aggregator as na
        if any(na.priority_hits(t, matchers) for t in ts):
            return False
    return sum(1 for t in ts if _SOFT.search(t)) * 2 >= len(ts)


def themes(items: list, front_sources: set | None = None, max_n: int | None = None, matchers: list | None = None) -> list[dict]:
    """
    items — [{title, source, published}] (или [source, published, title]); front_sources — имената на фийдовете от първата страница; matchers — нашите тикъри
    (fixes-2812, т. 3: тема с наш тикър не пада като „кино / спорт / личности“). → до max_n теми
    [{key, names, headline, source, published, publishers, n_publishers, n_headlines, front, items}]. SOFT_DROPPED — паднали по т. 3. Чиста функция (освен SOFT_DROPPED).
    """
    SOFT_DROPPED.clear()
    UNRELATED_DROPPED.clear()
    front_sources = set(front_sources or config.NEWS_FRONT_FEEDS)
    rows = []
    for it in items or []:
        if isinstance(it, dict):
            rows.append({"title": it.get("title") or it.get("headline") or "", "source": it.get("source"), "published": it.get("published")})
        elif isinstance(it, (list, tuple)) and len(it) >= 3:
            rows.append({"title": it[2] or "", "source": it[0], "published": it[1]})
    seen, uniq = set(), []
    for r in rows:
        k = _SUFFIX.sub("", r["title"]).lower()[:90]
        if r["title"] and k not in seen:
            seen.add(k); uniq.append(r)
    if not uniq:
        return []
    caps = _later_caps([r["title"] for r in uniq])
    disp: dict = {}
    for r in uniq:
        for m in _TOKEN.finditer(_SUFFIX.sub("", r["title"])):
            disp.setdefault(_norm(m.group(0)), re.sub(r"['’]s$", "", m.group(0)).strip(".-'’"))
    known = _known()
    aliases = {}                                                                 # 17.12.2026 (Б1): съкращението на съставно име от пула → името (BoE → Bank of England)
    for r in uniq:
        for name, a, b in compounds(r["title"]):
            ac = acronym(name)
            if len(ac) >= 3:
                aliases.setdefault(ac, name)
                disp.setdefault(name, _SUFFIX.sub("", r["title"])[a:b])
    toks = [tokens(r["title"], caps, known, aliases) for r in uniq]
    n = len(uniq)
    freq: dict = {}
    for ts in toks:
        for t in ts:
            freq[t] = freq.get(t, 0) + 1
    # 17.12.2026 (пакет 17.12, Г1): обща дума с главна буква („Man City“, „Man killed …“, „Mexico City“) — сама не е тема: думата се среща в пула и с малка буква
    # („man“, „city“, „house“). 14.12: „Man“ и „City“ (футбол + несвързани) → вън; по всички пулове 19.11–17.12 падат само City, Man (14.12) и House (08.12, 14.12).
    lower = {w.upper() for r in uniq for w in re.findall(r"\b[a-z][a-z'’-]+\b", _SUFFIX.sub("", r["title"]))}
    # 22.12.2026 (пакет 22.12, Г1): правилото за самотните имена — само при config.THEME_LONE_NAME_RULE (решение 22.12: изключено до варианта с една история)
    rule = bool(config.THEME_LONE_NAME_RULE)
    places = _PLACES if rule else _PLACES_BASE
    pair_only = (set(config.THEME_PAIR_ONLY) | titled_names([r["title"] for r in uniq])) if rule else set()
    cand: dict = {}
    for i, ts in enumerate(toks):
        lst = sorted(ts)
        for t in lst:
            if freq[t] / n <= config.THEME_SINGLE_MAX_SHARE and t not in places and t not in _EMPTY and t not in lower and t not in pair_only:
                cand.setdefault((t,), set()).add(i)
        for a in range(len(lst)):
            for b in range(a + 1, len(lst)):
                if {lst[a], lst[b]} <= _EMPTY | places and {lst[a], lst[b]} & _EMPTY:      # 19.12.2026 (В2): „Court–Supreme“, „York–Times“, „Department–US“ — без собствено име
                    continue
                if "US" in (lst[a], lst[b]) and not ({lst[a], lst[b]} - {"US"}) <= _PLACES_BASE:   # fixes-2812 (т. 3): US — само с друго място („China–US“)
                    continue
                cand.setdefault((lst[a], lst[b]), set()).add(i)
    # 22.12.2026 (пакет 22.12, Г1 — допълнение): държава / народност + обща дума за събитието — двойка (14.12: „Serbia–explosion“, 2 издателя, 11 заглавия). Държавата и
    # народността ѝ — едно място (първите 4 букви: SERBIA / SERBIAN, ISRAEL / ISRAELI, IRAN / IRANIAN; FRANCE / FRENCH остават отделно); показва се държавата.
    place_like = (_PLACES | set(config.THEME_NATIONALITIES)) if rule else set()
    grp: dict = {}
    for ts in toks:
        for t in ts & place_like:
            grp.setdefault(t[:4], set()).add(t)
    place_of = {t: min(g, key=lambda x: (x not in _PLACES, -freq.get(x, 0), len(x), x)) for g in grp.values() for t in g}
    for i, r in enumerate(uniq):
        evs = events(r["title"])
        for pl in {place_of[t] for t in toks[i] & place_like} if evs else ():
            for ev in evs:
                cand.setdefault((pl, ev), set()).add(i)
    for ev, (label, _) in config.THEME_EVENT_WORDS.items() if rule else ():
        disp[ev] = label
    # 22.12.2026 (Г1, вариант „една история“ — решение на Венци): самотно име (човек, държава, народност, институция) е тема, когато група от заглавията му споделя
    # ≥ 2 смислени думи освен името (Senate + funding / shutdown, 10.12); прагът — като на другите теми, но винаги ≥ 2 издателя. Смесено име (Trump, 23 заглавия) —
    # само групата с една история; представителното заглавие и броят — от нея. Без група — не е тема.
    if rule and config.THEME_LONE_STORY:
        lone = (pair_only | places) - _EMPTY - lower
        for t in sorted({x for ts in toks for x in ts} & lone):
            if freq[t] / n > config.THEME_SINGLE_MAX_SHARE:
                continue
            g = story_group([i for i, ts in enumerate(toks) if t in ts], uniq, {t})
            if g:
                cand[(t,)] = set(g)
    qual = []
    for key, idx in cand.items():
        pubs = {publisher(uniq[i]["source"]) for i in idx}
        if len(pubs) >= config.THEME_MIN_PUBLISHERS or len(idx) >= config.THEME_MIN_HEADLINES:
            if len(key) == 1 and len(idx) < 3:
                continue
            if config.THEME_SOFT_FILTER and soft_theme([uniq[i]["title"] for i in idx], matchers):
                SOFT_DROPPED.setdefault("–".join(disp.get(k, k) for k in key), len(idx))
                continue
            why = unrelated_theme(key, [uniq[i]["title"] for i in idx], matchers)    # 02.01.2027 (news-0201 т. 12): празник, религия, бедствие без връзка с пазара
            if why:
                UNRELATED_DROPPED.setdefault("–".join(disp.get(k, k) for k in key), (len(idx), why))
                continue
            qual.append((key, idx, pubs))
    qual.sort(key=lambda x: (-len(x[2]), -len(x[1]), -len(x[0])))
    chosen: list[dict] = []
    for key, idx, pubs in qual:
        hit = next((c for c in chosen if len(idx & c["_idx"]) / max(1, min(len(idx), len(c["_idx"]))) >= 0.5), None)
        if hit:
            if len(idx & hit["_idx"]) / max(1, len(idx)) >= 0.5 and not _us_pair(key):   # припокриване — сливане на имената, заглавията остават на първия
                hit["names"] = list(dict.fromkeys(hit["names"] + [k for k in key]))[:4]   # (fixes-2812, т. 3: двойката „China–US“ не удължава чуждо име — „Senate–Duterte“)
            continue
        chosen.append({"_idx": set(idx), "names": list(key)})
    out = []
    order = {s: k for k, s in enumerate(config.NEWS_SOURCE_PRIORITY)}
    for c in chosen:
        its = [uniq[i] for i in sorted(c["_idx"])]
        pubs = sorted({publisher(r["source"]) for r in its})
        front = [r for r in its if r["source"] in front_sources]
        names = set(c["names"])
        caps_all = caps
        # представителното заглавие — с най-много от имената на темата и с име в началото; при равенство — от първата страница, после по надеждност на източника, после най-новото
        def _pos(r):                                                             # заглавието ЗА темата започва с име от нея („Anthropic raises …“, не „Dollar … eye Anthropic IPO“)
            t = _SUFFIX.sub("", r["title"])
            ps = [m.start() for m in _TOKEN.finditer(t) if _norm(m.group(0)) in names]
            return min(ps) // 15 if ps else 99
        # 17.12.2026 (пакет 17.12, Г4): първо — историята с най-много издатели в темата (заглавия със сходни думи у различни издатели), после „EXCLUSIVE“;
        # до 17.12 решаваха първата страница и часът: 15.12 темата Nvidia — „Nvidia invests $24 million in … L&T“ (Reuters World) вместо
        # „EXCLUSIVE: Nvidia halts China shipments of AI chips …“ (Reuters + CNBC)
        words = {id(r): _story_words(r["title"], names) for r in its}

        def _story_pubs(r):
            w = words[id(r)]
            return len({publisher(x["source"]) for x in its if x is r or (w and len(w & words[id(x)]) / max(1, min(len(w), len(words[id(x)]))) >= 0.5)})
        rep = sorted(its, key=lambda r: (-_story_pubs(r), -len(tokens(r["title"], caps_all, known) & names), not re.match(r"\s*EXCLUSIVE\b", r["title"], re.I),
                                         _pos(r), r["source"] not in front_sources, order.get(r["source"], 99),
                                         "".join(chr(0x10FFFF - ord(ch)) for ch in (r.get("published") or ""))))[0]
        last = max((r.get("published") or "" for r in its), default="")
        out.append({"key": "–".join(disp.get(n, n) for n in c["names"]), "names": c["names"], "headline": rep["title"], "source": rep["source"],
                    "published": last or rep.get("published"), "publishers": pubs, "n_publishers": len(pubs), "n_headlines": len(its), "front": bool(front),
                    "items": [{"title": r["title"], "source": r["source"], "published": r.get("published")} for r in its]})
    # 22.12.2026 (пакет 22.12, Г2): две теми с едно и също заглавие — една (21.12: „Israeli“ и „Eisenkot“, и двете „Israeli PM Eisenkot prepares to meet with US President Trump“)
    merged: list[dict] = []
    for t in out:
        k = _SUFFIX.sub("", t["headline"] or "").lower()[:90]
        m = next((x for x in merged if _SUFFIX.sub("", x["headline"] or "").lower()[:90] == k), None)
        if not m:
            merged.append(t)
            continue
        seen_t = {(x["title"], x["source"]) for x in m["items"]}
        m["items"] += [x for x in t["items"] if (x["title"], x["source"]) not in seen_t]
        if not _us_pair(t["names"]):
            m["names"] = list(dict.fromkeys(m["names"] + t["names"]))[:4]
        m["key"] = "–".join(disp.get(x, x) for x in m["names"])
        m["publishers"] = sorted({publisher(x["source"]) for x in m["items"]})
        m["n_publishers"], m["n_headlines"] = len(m["publishers"]), len(m["items"])
        m["front"] = m["front"] or t["front"]
        m["published"] = max(m.get("published") or "", t.get("published") or "")
    out = merged
    out.sort(key=lambda t: (not t["front"], -t["n_publishers"], -t["n_headlines"]))
    try:                                                                          # 02.01.2027 (news-0201 т. 19): едно място в различна форма — една тема
        out = place_merge(out, disp)
    except Exception as e:
        print(f"[top_themes] сливането по място: {type(e).__name__}: {e}")
    try:                                                                          # 02.01.2027 (news-0201 т. 33 / 44): темите по думите на събитието и „предмет + мярка“
        pos = {(r["title"], r["source"]): i for i, r in enumerate(uniq)}
        taken = {pos[(x["title"], x["source"])] for t in out for x in t["items"] if (x["title"], x["source"]) in pos}
        out += word_themes(uniq, taken, front_sources)
        out.sort(key=lambda t: (not t["front"], -t["n_publishers"], -t["n_headlines"]))
    except Exception as e:
        print(f"[top_themes] темите по думи: {type(e).__name__}: {e}")
    return out[:max_n or config.THEME_MAX]


# ── 02.01.2027 (news-0201 д), т. 33 / 44 / 19 / 12) ──────────────────────────────────────────────────────────────────────────────────────────────────────────
UNRELATED_DROPPED: dict = {}                                                    # т. 12: последното пускане — {ключ: (заглавия, причина)}


@functools.lru_cache(maxsize=128)
def _rx(pattern: str, flags: int = re.I):
    return re.compile(pattern, flags)


def forms_rx(forms) -> re.Pattern:
    """Изричните форми (думи и изрази) — като цели думи, без корен: „hack“ ≠ „hackathon“, „cyber“ ≠ „Cybercab“. Чиста функция."""
    fs = tuple(sorted({f.lower() for f in forms or () if f}, key=len, reverse=True))
    return _rx(r"(?<![\w-])(?:" + "|".join(re.escape(f) for f in fs) + r")(?![\w-])" if fs else r"(?!x)x")


def _word_text(title: str | None) -> str:
    t = _SUFFIX.sub("", title or "")
    return _rx(config.THEME_WORD_SKIP_RE, 0).sub(" ", t) if getattr(config, "THEME_WORD_SKIP_RE", None) else t


def place_canon() -> dict:
    """т. 19: {форма: държавата} — държавата, прилагателното / народността, столицата (config.THEME_PLACE_FORMS). Чиста функция."""
    out = {}
    for c, fs in (getattr(config, "THEME_PLACE_FORMS", None) or {}).items():
        out[c] = c
        for f in fs:
            out[f] = c
    return out


def unrelated_theme(key, titles: list, matchers: list | None = None) -> str | None:
    """
    т. 12: празник, религиозно обръщение или бедствие без връзка с пазара — не е тема. Празник — всички имена на темата са празник (THEME_HOLIDAY_NAMES: „Christmas–Eve“);
    религия / бедствие — поне половината заглавия (THEME_RELIGION_RE / THEME_DISASTER_RE) и нито едно с пазарна дума, дума за производство / енергия / доставки /
    транспорт на стоки (THEME_SUPPLY_RE), голямо природно бедствие (THEME_HAZARD_KEEP_RE), смърт на шеф / държавен глава или наш тикър. → причината или None. Чиста функция.
    """
    if not getattr(config, "THEME_UNRELATED_FILTER", 0):
        return None
    names = {_norm(k) for k in key or ()}
    if names and names <= {_norm(x) for x in config.THEME_HOLIDAY_NAMES}:
        return "празник"
    ts = [_SUFFIX.sub("", t or "") for t in titles if t]
    if not ts:
        return None
    keep = lambda t: (_MARKET.search(t) or _KEEP_DEATH.search(t) or _rx(config.THEME_SUPPLY_RE).search(t) or _rx(config.THEME_HAZARD_KEEP_RE).search(t))
    if any(keep(t) for t in ts):
        return None
    if matchers:
        from src import news_aggregator as na
        if any(na.priority_hits(t, matchers) for t in ts):
            return None
    if sum(1 for t in ts if _rx(config.THEME_RELIGION_RE).search(t)) * 2 >= len(ts):
        return "религия"
    if sum(1 for t in ts if _rx(config.THEME_DISASTER_RE).search(t)) * 2 >= len(ts):
        return "бедствие без връзка с пазара"
    return None


def _core(t: dict, names: set) -> set:
    """Думите на темата — смислените думи (_stems), които са в ≥ 2 от заглавията ѝ."""
    cnt: dict = {}
    for x in t.get("items") or []:
        for w in _stems(x["title"], names):
            cnt[w] = cnt.get(w, 0) + 1
    return {w for w, n in cnt.items() if n >= 2}


def _recount(t: dict, front_sources: set) -> None:
    t["publishers"] = sorted({publisher(x["source"]) for x in t["items"]})
    t["n_publishers"], t["n_headlines"] = len(t["publishers"]), len(t["items"])
    t["front"] = any(x["source"] in front_sources for x in t["items"]) or bool(t.get("front"))
    t["published"] = max((x.get("published") or "" for x in t["items"]), default="") or t.get("published")


def place_merge(out: list[dict], disp: dict | None = None, front_sources: set | None = None) -> list[dict]:
    """
    т. 19: темите с едни и същи места (държавата в различна форма — „Cuba“ / „Cuban“ / „Havana“) и съвместими други имена (едните ⊆ другите) се сливат в по-горната, когато
    заглавията им имат ≥ THEME_PLACE_MERGE_MIN_WORDS общи думи (дума в ≥ 2 заглавия и на двете): 30.12 — „Cuba–Trump“ + „Cuban–Trump“. Различни събития за една държава
    (без общи думи) — не. Слятата тема показва държавата („Cuba–Trump“). out — по реда на темите. Чиста функция.
    """
    if not getattr(config, "THEME_PLACE_MERGE", 0):
        return out
    canon, forms = place_canon(), set(getattr(config, "THEME_PLACE_FORMS", None) or {})
    front_sources = set(front_sources or config.NEWS_FRONT_FEEDS)
    res: list[dict] = []
    for t in out:
        cn = {canon.get(_norm(n), _norm(n)) for n in t["names"]}
        pl = cn & forms
        host = None
        for h in res if pl else ():
            ch = {canon.get(_norm(n), _norm(n)) for n in h["names"]}
            if ch & forms != pl or {_norm(n) for n in h["names"]} == {_norm(n) for n in t["names"]}:
                continue
            ra, rb = ch - pl, cn - pl
            if not (ra <= rb or rb <= ra):
                continue
            allnames = {_norm(n) for n in h["names"] + t["names"]} | pl | {f for c in pl for f in config.THEME_PLACE_FORMS[c]}
            if len(_core(h, allnames) & _core(t, allnames)) >= config.THEME_PLACE_MERGE_MIN_WORDS:
                host = h
                break
        if not host:
            res.append(t)
            continue
        seen = {(x["title"], x["source"]) for x in host["items"]}
        host["items"] = host["items"] + [x for x in t["items"] if (x["title"], x["source"]) not in seen]
        nm = []
        for n in host["names"] + t["names"]:                                      # държавата вместо формата ѝ; без повторения
            c = canon.get(_norm(n), _norm(n))
            if c not in nm:
                nm.append(c)
        host["names"] = nm[:4]
        host["key"] = "–".join((disp or {}).get(n) or (n.title() if n in forms else n) for n in host["names"])
        host["merged_places"] = list(dict.fromkeys((host.get("merged_places") or []) + [t["key"]]))
        host["front"] = host["front"] or t["front"]
        _recount(host, front_sources)
    return res


def _entities(titles: list) -> set:
    """т. 33: различните държави (едно място за всичките му форми) и компании в заглавията — условието „≥ 2 различни“ на темата по думи. Чиста функция."""
    canon = place_canon()
    place_like = _PLACES | set(config.THEME_NATIONALITIES) | set(canon)
    out = set()
    for t in titles:
        tx = _SUFFIX.sub("", t or "")
        for m in _TOKEN.finditer(tx):
            n = _norm(m.group(0))
            if n in place_like:
                out.add("place:" + canon.get(n, n))
        try:
            from src import company_tickers as ct
            for c in ct.companies_of(tx):
                k = " ".join(ct.tokens(c.get("name") or ""))
                if k and k.upper() not in place_like:
                    out.add("co:" + k)
        except Exception:
            pass
    return out


def word_themes(uniq: list[dict], taken: set | None = None, front_sources: set | None = None) -> list[dict]:
    """
    т. 33 / 44: темите без общо собствено име. (1) По затворен списък думи (config.THEME_WORD_GROUPS — кибератаки, корабоплаване, банков стрес): ≥ THEME_MIN_PUBLISHERS издателя
    ИЛИ ≥ THEME_MIN_HEADLINES заглавия от ≥ 2 издателя, и ≥ THEME_WORD_MIN_ENTITIES различни държави / компании. (2) „Предмет + мярка“ (THEME_SUBJECTS × THEME_MEASURES — и двете
    в заглавието): ≥ THEME_COMPOUND_MIN_PUBLISHERS издателя, и за една държава („Мед: мита“). Заглавие — в една тема: taken (индексите в темите по име) — не; между групите —
    първо по-голямата. → темите във вида на themes() + "kind" ("words" / "compound"). Чиста функция.
    """
    taken = set(taken or ())
    front_sources = set(front_sources or config.NEWS_FRONT_FEEDS)
    texts = [_word_text(r["title"]) for r in uniq]
    groups = []
    if getattr(config, "THEME_WORD_GROUPS_ON", 0):
        for gid, g in (config.THEME_WORD_GROUPS or {}).items():
            rx = forms_rx(tuple(g.get("words") or ()))
            groups.append(("words", gid, g, {i for i, t in enumerate(texts) if i not in taken and rx.search(t)}))
    if getattr(config, "THEME_COMPOUND_ON", 0):
        for sl, sf in (config.THEME_SUBJECTS or {}).items():
            srx = forms_rx(tuple(sf))
            for ml, mf in (config.THEME_MEASURES or {}).items():
                mrx = forms_rx(tuple(mf))
                groups.append(("compound", f"{sl}: {ml}", {"label": f"{sl}: {ml}"},
                               {i for i, t in enumerate(texts) if i not in taken and srx.search(t) and mrx.search(t)}))
    order = {s: k for k, s in enumerate(config.NEWS_SOURCE_PRIORITY)}
    out, used = [], set()
    for kind, gid, g, idx in sorted(groups, key=lambda x: (-len(x[3]), x[1])):
        idx = idx - used
        if not idx:
            continue
        pubs = {publisher(uniq[i]["source"]) for i in idx}
        if kind == "words":
            ok = ((len(pubs) >= config.THEME_MIN_PUBLISHERS or (len(idx) >= config.THEME_MIN_HEADLINES and len(pubs) >= 2))
                  and len(_entities([uniq[i]["title"] for i in idx])) >= config.THEME_WORD_MIN_ENTITIES)
        else:
            ok = len(pubs) >= config.THEME_COMPOUND_MIN_PUBLISHERS
        if not ok:
            continue
        used |= idx
        label = g["label"]
        if g.get("attack") and g.get("label_alt") and sum(1 for i in idx if forms_rx(tuple(g["attack"])).search(texts[i])) * 2 < len(idx):
            label = g["label_alt"]
        its = [uniq[i] for i in sorted(idx)]
        words = {id(r): _story_words(r["title"], set()) for r in its}
        sp = lambda r: len({publisher(x["source"]) for x in its if x is r or (words[id(r)] and len(words[id(r)] & words[id(x)]) / max(1, min(len(words[id(r)]), len(words[id(x)]))) >= 0.5)})
        rep = sorted(its, key=lambda r: (-sp(r), not re.match(r"\s*EXCLUSIVE\b", r["title"], re.I), r["source"] not in front_sources, order.get(r["source"], 99),
                                         "".join(chr(0x10FFFF - ord(ch)) for ch in (r.get("published") or ""))))[0]
        # names — групата („#CYBER“), не етикетът: „Киберсигурност“ сутрин → „Кибератаки“ в 15:05 е същата тема (names_of — „ново“ в 15:05)
        t = {"key": label, "names": [f"#{gid}".upper()], "headline": rep["title"], "source": rep["source"], "published": None, "kind": kind, "group": gid,
             "items": [{"title": r["title"], "source": r["source"], "published": r.get("published")} for r in its]}
        _recount(t, front_sources)
        out.append(t)
    return out



_STORY_STOP = {"says", "said", "sources", "source", "reuters", "news", "exclusive", "with", "from", "that", "this", "will", "after", "over", "into", "amid", "about",
               "their", "they", "have", "more", "than", "what", "when", "which", "while", "could", "would", "report", "reports"}


def _story_words(title: str, names: set) -> set:
    """17.12.2026 (Г4): съдържателните думи на заглавието (4+ букви, без имената на темата и служебните) — за сходството между издателите."""
    t = _SUFFIX.sub("", title or "").lower()
    return {w for w in re.findall(r"[a-z][a-z'’-]{3,}", t) if w not in _STORY_STOP and w.upper() not in names}


def more_summary(themes_: list[dict]) -> list[dict]:
    """17.12.2026 (пакет 17.12, Б1): темите след първите THEME_MAX — за реда „Още теми“ (без заглавията им). Чиста функция."""
    return [{k: t.get(k) for k in ("key", "names", "headline", "source", "published", "publishers", "n_publishers", "n_headlines", "front")} for t in themes_ or []]   # 22.12.2026 (Г3): + names


def pool_items(themes_: list[dict], per_theme: int | None = None) -> list[dict]:
    """Заглавията на темите, които влизат ПЪРВИ в пула към подбора — по до per_theme на тема, различни издатели първо (представителното — първо). Чиста функция."""
    per_theme = per_theme or config.THEME_POOL_PER_THEME
    out = []
    for t in themes_ or []:
        its = sorted(t.get("items") or [], key=lambda r: r["title"] != t.get("headline"))
        picked, pubs = [], set()
        for r in its:                                                        # първо по един от издател
            if publisher(r.get("source")) not in pubs:
                picked.append(r); pubs.add(publisher(r.get("source")))
        for r in its:
            if r not in picked:
                picked.append(r)
        out += [{**r, "theme": t.get("key")} for r in picked[:per_theme]]
    return out


# ── 02.01.2027 (news-0201 д), бележката на Венци): „над обичайното“ за темите по дума, темите само по име на човек ─────────────────────────────────────────────────
ALL_THEMES = 100                                                                # themes(max_n=…) преди top_order: тема по дума без първа страница е ниско в стария ред
def _title_of(it) -> str | None:
    if isinstance(it, dict):
        return it.get("title") or it.get("headline")
    if isinstance(it, (list, tuple)) and len(it) >= 3:
        return it[2]
    return None


def pool_total(items: list) -> int:
    """Колко различни заглавия има в пула — същото броене като word_counts (без повторенията). Знаменателят на дела за „над обичайното“ (THEME_USUAL_NORM). Чиста функция."""
    seen = set()
    for it in items or []:
        title = _title_of(it)
        if title:
            seen.add(_SUFFIX.sub("", title).lower()[:90])
    return len(seen)


def word_counts(items: list) -> dict:
    """
    Колко заглавия от пула съвпадат с всяка група думи (config.THEME_WORD_GROUPS) и с всеки „предмет + мярка“ — ключът е names[0] на темата („#CYBER“, „#МЕД: МИТА“).
    Без изключване на заглавията в темите по име — едно и също броене днес и в историята. Заглавията — без повторенията (както themes()). Чиста функция.
    """
    seen, texts = set(), []
    for it in items or []:
        title = _title_of(it)
        k = _SUFFIX.sub("", title or "").lower()[:90]
        if title and k not in seen:
            seen.add(k)
            texts.append(_word_text(title))
    out = {}
    for gid, g in (config.THEME_WORD_GROUPS or {}).items():
        rx = forms_rx(tuple(g.get("words") or ()))
        n = sum(1 for t in texts if rx.search(t))
        if n:
            out[f"#{gid}".upper()] = n
    subj = {sl: {i for i, t in enumerate(texts) if forms_rx(tuple(sf)).search(t)} for sl, sf in (config.THEME_SUBJECTS or {}).items()}
    meas = {ml: {i for i, t in enumerate(texts) if forms_rx(tuple(mf)).search(t)} for ml, mf in (config.THEME_MEASURES or {}).items()}
    for sl, a in subj.items():
        for ml, b in meas.items():
            if a & b:
                out[f"#{sl}: {ml}".upper()] = len(a & b)
    return out


def usual_history(kind: str, day: str, n: int | None = None) -> list[dict]:
    """
    Броенето (word_counts) в последните n пускания от същия вид преди day: "morning" — сутрешните брифове (data/<ден>.json, целият пул news_diag["raw"]); "preopen" — карето
    в 15:05 (сутрешният пул на деня + новите заглавия на карето, data/preopen/<ден>.json, с теми и без грешка). Бриф без пула (до 04.12 — само пулът към модела) — не се брои.
    → [{"day", "counts", "total"}] (total — различните заглавия в пула, знаменателят на дела), най-новото първо. Всеки файл — в свой try; провал — по-къса история (брифът не спира).
    """
    import json
    n = n or config.THEME_USUAL_HISTORY
    base = pathlib.Path(config.DATA_DIR)
    try:
        days = sorted((p.stem for p in base.glob("20[0-9][0-9]-[0-9][0-9]-[0-9][0-9].json") if p.stem < (day or "9")), reverse=True)
    except Exception as e:
        print(f"[top_themes] историята на темите: {type(e).__name__}: {e}")
        return []
    out = []
    for d in days:
        if len(out) >= n:
            break
        try:
            if kind == "preopen":
                pp = base / "preopen" / f"{d}.json"
                if not pp.exists():
                    continue
                bn = (json.loads(pp.read_text(encoding="utf-8")).get("news") or {})
                if bn.get("error") or not bn.get("themes"):
                    continue
            raw = ((json.loads((base / f"{d}.json").read_text(encoding="utf-8")).get("news_diag") or {}).get("raw")) or []
            if not raw:
                continue
            items = list(raw) + (list(bn.get("items") or []) if kind == "preopen" else [])
            out.append({"day": d, "counts": word_counts(items), "total": pool_total(items)})
        except Exception as e:
            print(f"[top_themes] историята на темите — {d}: {type(e).__name__}: {e}")
    return out


def persons(titles: list) -> set:
    """Хората в пула: имената след титла (titled_names) и config.THEME_PERSON_NAMES. Чиста функция."""
    return {_norm(x) for x in getattr(config, "THEME_PERSON_NAMES", ()) or ()} | titled_names([t for t in titles if t])


def person_words(t: dict) -> tuple[str | None, int]:
    """
    Темата само по име на човек: най-честата ДРУГА съществена дума в заглавията ѝ и у колко издателя е — без имената на темата, първото име пред тях („Elon Musk“ → не
    „elon“) и служебните; народността / столицата = държавата („Ukrainian“ = „Ukraine“), множественото = единственото. → (думата, издателите). Чиста функция.
    """
    names = {_norm(x) for x in t.get("names") or []}
    canon = {k.lower(): v.lower() for k, v in place_canon().items()}
    by: dict = {}
    for x in t.get("items") or []:
        title = _SUFFIX.sub("", x.get("title") or "")
        first = {m.group(1).lower() for m in re.finditer(r"\b([A-Z][a-z]+)\s+([A-Z][A-Za-z'’-]+)", title) if _norm(re.sub(r"['’]s$", "", m.group(2))) in names}
        ws = set()
        for w in _story_words(title, names):
            w = re.sub(r"['’]s$", "", w).strip("'’-")
            w = canon.get(w, w)
            if len(w) > 4 and w.endswith("s") and not w.endswith("ss"):
                w = canon.get(w[:-1], w[:-1])
            if len(w) >= 4 and _norm(w) not in names and w not in first:
                ws.add(w)
        for w in ws:
            by.setdefault(w, set()).add(publisher(x.get("source")))
    best = max(by.items(), key=lambda kv: (len(kv[1]), kv[0]), default=(None, set()))
    return best[0], len(best[1])


def top_order(themes_: list[dict], items: list, history: list | None, n_top: int | None = None, kind: str = "morning") -> tuple[list[dict], list[dict], list[str]]:
    """
    Кои теми са в топ 3 (бележката на Венци, 02.01): (1) тема по дума / „предмет + мярка“ — само „над обичайното“: делът ѝ в пула (word_counts / pool_total; при
    THEME_USUAL_NORM = "" — суровият брой) ≥ THEME_USUAL_MULT × медианата на същия ключ в history (последните THEME_USUAL_HISTORY пускания от същия вид); под THEME_USUAL_HISTORY пускания — само прагът и най-много
    THEME_USUAL_MAX_WORD_TOP такива в топ 3; над обичайното стои като заглавие от първа страница; (2) тема само по име на човек (persons) без друга съществена дума у
    ≥ THEME_PERSON_TOP_MIN_PUBLISHERS издателя — не. Неподходящите остават в „Още теми“ (по стария ред), никоя не се маха. Отбелязва t["usual"] / t["person"].
    themes_ — целият списък на themes() (без отрязване: тема по дума без първа страница е ниско в стария ред). → (топ — до n_top, може и по-малко; останалите по
    стария ред; бележките за одита). Чиста функция.
    """
    n_top = n_top or config.THEME_MAX
    notes: list[str] = []
    themes_ = list(themes_ or [])
    use_usual, use_person = bool(getattr(config, "THEME_USUAL_ON", 0)), bool(getattr(config, "THEME_PERSON_TOP_RULE", 0))
    if not themes_ or not (use_usual or use_person):
        return themes_[:n_top], themes_[n_top:], notes
    import statistics
    hist = list(history or [])[:config.THEME_USUAL_HISTORY]
    enough = len(hist) >= config.THEME_USUAL_HISTORY
    what = "сутрешни брифа" if kind == "morning" else "карета в 15:05"
    now = word_counts(items) if use_usual else {}
    pers = persons([_title_of(x) for x in items or []]) if use_person else set()
    mult = config.THEME_USUAL_MULT
    fmt = lambda v: f"{v:g}"
    pct = lambda v: f"{100 * v:.1f}%"
    # бележката на Венци (02.01, преди качването): понеделник / след празник — делът от всички заглавия в пускането, не суровият брой (THEME_USUAL_NORM = "share");
    # без знаменател в някое пускане от историята (стар запис) — суровият брой за всички
    total = pool_total(items) if use_usual else 0
    share = (getattr(config, "THEME_USUAL_NORM", "") == "share" and total > 0 and all((h.get("total") or 0) > 0 for h in hist))
    ok, over = {}, {}
    for t in themes_:
        k = (t.get("names") or [""])[0]
        ok[id(t)], over[id(t)] = True, False
        if use_usual and t.get("kind") in ("words", "compound"):
            n = now.get(k, t.get("n_headlines") or 0)
            if enough:
                med_n = statistics.median([h.get("counts", {}).get(k, 0) for h in hist])
                if share:
                    med = statistics.median([h.get("counts", {}).get(k, 0) / h["total"] for h in hist])
                    over[id(t)] = ok[id(t)] = n / total >= mult * med - 1e-12
                    t["usual"] = {"n": n, "total": total, "share": n / total, "median": med, "median_n": med_n, "runs": len(hist), "over": over[id(t)], "norm": "share"}
                    notes.append(f"{t['key']}: {n} заглавия ({pct(n / total)} от {total}), обичайно {pct(med)} (медианата на дела в последните {len(hist)} {what}; "
                                 f"като брой — {fmt(med_n)}) — " + (f"над {fmt(mult)}× → може в топ 3" if over[id(t)] else f"под {fmt(mult)}× → „Още теми“"))
                else:
                    med = med_n
                    over[id(t)] = ok[id(t)] = n >= mult * med
                    t["usual"] = {"n": n, "median": med, "median_n": med_n, "runs": len(hist), "over": over[id(t)], "norm": "count"}
                    notes.append(f"{t['key']}: {n} заглавия, обичайно {fmt(med)} (медианата на последните {len(hist)} {what}) — "
                                 + (f"над {fmt(mult)}× → може в топ 3" if over[id(t)] else f"под {fmt(mult)}× → „Още теми“"))
            else:
                t["usual"] = {"n": n, "median": None, "runs": len(hist), "over": None}
        elif use_person and not t.get("kind"):
            names = {_norm(x) for x in t.get("names") or []}
            if names and names <= pers:
                w, np_ = person_words(t)
                ok[id(t)] = np_ >= config.THEME_PERSON_TOP_MIN_PUBLISHERS
                t["person"] = {"word": w, "publishers": np_, "ok": ok[id(t)]}
                if not ok[id(t)]:
                    notes.append(f"{t['key']}: тема само по име на човек — най-честата друга дума („{w or '—'}“) е у {np_} издателя (под "
                                 f"{config.THEME_PERSON_TOP_MIN_PUBLISHERS}) → „Още теми“")
    cand = sorted((t for t in themes_ if ok[id(t)]), key=lambda t: (not (t.get("front") or over[id(t)]), -(t.get("n_publishers") or 0), -(t.get("n_headlines") or 0)))
    top, n_thr = [], 0
    for t in cand:
        if len(top) >= n_top:
            break
        if use_usual and not enough and t.get("kind") in ("words", "compound"):
            if n_thr >= config.THEME_USUAL_MAX_WORD_TOP:
                notes.append(f"{t['key']}: втора тема по дума при малко история → „Още теми“")
                continue
            n_thr += 1
        top.append(t)
    if use_usual and not enough and any(t.get("kind") in ("words", "compound") for t in themes_):
        notes.insert(0, f"Темите по дума: историята е {len(hist)} {what} (под {config.THEME_USUAL_HISTORY}) — само прагът, в топ 3 най-много "
                        f"{config.THEME_USUAL_MAX_WORD_TOP}: " + ", ".join(f"{t['key']} ({t['usual']['n']} заглавия)" for t in themes_ if t.get("usual")))
    ids = {id(t) for t in top}
    return top, [t for t in themes_ if id(t) not in ids], notes

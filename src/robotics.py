"""
19.12.2026 (пакет 19.12, Д): ТЕМА „РОБОТИКА“ — динамична, само от кода (без AI). От темата към тикърите:

  • кошница (Д1) — съдържанието на тематичните ETF-и KOID (KraneShares, csv), BOTZ (Global X, csv) и ROBO (ROBO Global, таблицата на страницата), опреснявано
    месечно, + имената, които се появяват повтарящо в новините. NVDA и TSLA — вън (config.ROBOTICS_EXCLUDE). data/robotics_basket.json — с дата по фонд.
  • новини (Д2) — заглавията с дума от речника (config.ROBOTICS_WORDS) от Google News (по дни), три специализирани фийда и нашия пазарен пул; тема = ≥ N издателя за
    едно и също собствено име. По тон не се филтрира: отменени поръчки, забрани и провалени пилоти влизат като всички други.
  • цени (Д3) — груповото движение на кошницата (само търгуваните в САЩ — чуждите борси са с друг ден); праговете — за нейния размер.
  • нови имена (Д4) — ≥ N заглавия за X дни от ≥ K издателя в ≥ M различни дни, извън кошницата → „ново име в темата“ и влиза в нея.
  • белег (Д5) и блокът (Д6) — render.robotics_ctx: разгърнат само когато има нещо; иначе „Роботика: нищо ново“.

Всичко е graceful: паднал фонд → старият му състав с датата; паднали новини → „новините не се изтеглиха (…)“, никога тихо „нищо ново“.
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import json
import re
import sys, pathlib
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote_plus

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
import config

BASKET_NAME = "robotics_basket.json"
NEWS_NAME = "robotics_news.json"
_UA = {"User-Agent": "market-brief/1.0"}
_US = re.compile(r"[A-Z]{1,5}(?:/[A-Z])?")
_CORP = {"CO", "LTD", "LIMITED", "CORP", "CORPORATION", "INC", "INCORPORATED", "PLC", "AG", "SE", "NV", "AB", "SA", "ASA", "OYJ", "SPA", "HOLDINGS", "HOLDING", "HOLDPLC", "GROUP", "THE",
         "COMPANY", "CLASS", "CL", "REG", "SHS", "SPS", "ADR", "A", "B", "C", "H", "US", "AND"}


# ── кошницата (Д0 / Д1) ─────────────────────────────────────────────────────

def name_key(name: str | None) -> str:
    """Ключ на дружеството между фондовете: първите две смислени думи („HARMONIC DRIVE SYSTEMS INC“ / „Harmonic Drive Systems Inc.“ → HARMONIC DRIVE). Чиста функция."""
    ws = [w for w in re.sub(r"[^A-Z0-9 ]", " ", re.sub(r"\(.*?\)|['’.]", "", str(name or "").upper())).split() if w not in _CORP]
    return " ".join(ws[:2])


def nice_name(name: str | None) -> str:
    """Името от файла на фонда за показване: без правната форма, с главни първи букви („REGAL REXNORD CORP“ → „Regal Rexnord“). Чиста функция."""
    s = re.sub(r"(?i)\s*-\s*(?:SPON.*|CLASS \w|CL \w|SPS ADR|ADR|REG|[A-H](?: SHS)?)$", "", re.sub(r"\s+", " ", re.sub(r"\(.*?\)", " ", str(name or ""))).strip(" ."))
    s = re.sub(r"(?i)\b(CORP|CO|LTD|INC)\s*/\s*[A-Z]+$", r"\1", s)                 # 22.12.2026 (В2): „FUJI CORP/AICHI“ → Fuji
    ws = s.split(" ")
    while len(ws) > 1 and re.sub(r"[^A-Z]", "", re.sub(r"-.*$", "", ws[-1].upper())) in _CORP | {""}:
        ws.pop()
    return " ".join(w if len(w) <= 3 and w.isupper() else w.capitalize() if w.isupper() else w for w in ws).rstrip(",.")


def _row(sym: str, name: str, weight, us_known: set | None, isin: str = "") -> dict | None:
    """Ред на фонда → {"name", "ticker" (в САЩ) | "local"}; пари / валута → None. Символ с борса („6954 JP“) е чужд; без борса — американски само ако е познат (KOID дава „IFX“, „LYC“ голи)."""
    sym, name = str(sym or "").strip(), str(name or "").strip()
    if not sym or not name or re.match(r"(?i)cash\b", sym) or re.search(r"(?i)^cash\b", name):
        return None
    if re.search(config.ROBOTICS_NON_EQUITY, name) or re.search(config.ROBOTICS_NON_EQUITY_SYM, sym):      # 22.12.2026 (В2): само акции
        return None
    base = re.sub(r"\s+(?:US|UW|UN|UQ)$", "", sym)
    us = bool(_US.fullmatch(base)) and (base.replace("/", "-") in us_known if us_known else isin[:2] in ("", "US"))
    try:
        w = float(str(weight).rstrip("%") or 0)
    except ValueError:
        w = None
    return {"name": name, "weight": w, **({"ticker": base.replace("/", "-")} if us else {"local": sym, **({"isin": isin} if isin else {})})}


def parse_koid(text: str, us_known: set | None = None) -> tuple[str, list[dict]]:
    """KraneShares csv: ред 1 — „As of 2026-12-18“, ред 2 — заглавия. → (дата, редове). Чиста функция."""
    rows = list(csv.reader(io.StringIO(text)))
    asof = re.search(r"As of (\d{4}-\d\d-\d\d)", ",".join(rows[0])).group(1)
    h = {k.strip(): i for i, k in enumerate(rows[1])}
    out = [_row(r[h["Ticker"]], r[h["Company Name"]], r[h["% of Net Assets"]], us_known, r[h["Identifier"]]) for r in rows[2:] if len(r) >= len(h)]
    return asof, [x for x in out if x]


def parse_botz(text: str, us_known: set | None = None) -> tuple[str, list[dict]]:
    """Global X csv: ред 2 — „Fund Holdings Data as of 12/18/2026“, ред 3 — заглавия. Чиста функция."""
    rows = list(csv.reader(io.StringIO(text)))
    m = re.search(r"as of (\d\d)/(\d\d)/(\d{4})", ",".join(rows[1]))
    h = {k.strip(): i for i, k in enumerate(rows[2])}
    out = [_row(r[h["Ticker"]], r[h["Name"]], r[h["% of Net Assets"]], None) for r in rows[3:] if len(r) >= len(h)]
    return f"{m[3]}-{m[1]}-{m[2]}", [x for x in out if x]


def parse_robo(html: str, us_known: set | None = None) -> tuple[str, list[dict]]:
    """Страницата на ROBO Global: таблицата е в данните на страницата (__NUXT_DATA__ — списък, в който полетата са номера на други елементи). Чиста функция."""
    m = re.search(r"HOLDINGS AS OF (\d\d)/(\d\d)/(\d{4})", html)
    a = json.loads(re.search(r'<script[^>]*id="__NUXT_DATA__"[^>]*>(.*?)</script>', html, re.S).group(1))
    v = lambda i: a[i] if isinstance(i, int) and not isinstance(i, bool) and 0 <= i < len(a) else i
    out = []
    for x in a:
        if isinstance(x, dict) and {"ticker", "description", "percent_of_nav"} <= set(x):
            t, n, w = v(x["ticker"]), v(x["description"]), v(x["percent_of_nav"])
            if isinstance(t, str) and isinstance(n, str) and "{" not in t + n:
                out.append(_row(t, n, w, None))
    return f"{m[3]}-{m[1]}-{m[2]}", [x for x in out if x]


PARSERS = {"KOID": parse_koid, "BOTZ": parse_botz, "ROBO": parse_robo}


def _get(url: str) -> str:
    import requests
    r = requests.get(url, timeout=25, headers=_UA)
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code}")
    return r.content.decode("utf-8", "replace")


def fetch_fund(fund: str, today: dt.date, us_known: set | None = None, get=None) -> dict:
    """Съставът на фонда: {"as_of", "rows"}; файловете с дата в адреса — последният наличен до 6 дни назад. Провал → {"error"}."""
    get, err = get or _get, "няма файл за последните дни"
    url = config.ROBOTICS_FUNDS[fund]
    days = [today - dt.timedelta(days=i) for i in range(7)] if "{" in url else [today]
    for d in [x for x in days if x.weekday() < 5 or len(days) == 1]:
        try:
            asof, rows = PARSERS[fund](get(url.format(mdy=d.strftime("%m_%d_%Y"), ymd=d.strftime("%Y%m%d"))), us_known)
            if len(rows) >= config.ROBOTICS_FUND_MIN_ROWS:
                return {"as_of": asof, "rows": rows}
            err = f"само {len(rows)} реда"
        except Exception as e:
            err = str(e) if str(e).startswith("HTTP") else type(e).__name__
    return {"error": err}


def _load(name: str) -> dict:
    p = config.DATA_DIR / name
    try:
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    except Exception as e:
        print(f"[robotics] {name}: {type(e).__name__}: {e}")
        return {}


def _save(name: str, obj: dict) -> None:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    (config.DATA_DIR / name).write_text(json.dumps(obj, ensure_ascii=False, indent=0), encoding="utf-8")


def refresh_funds(basket: dict, today: dt.date, us_known: set | None = None, fetch=None) -> dict:
    """Месечното опресняване: фонд, теглен този месец, не се тегли пак; паднал — старият му състав остава с датата и грешката. Мутира и връща basket."""
    funds, month = basket.setdefault("funds", {}), today.isoformat()[:7]
    for f in config.ROBOTICS_FUNDS:
        old = funds.get(f) or {}
        if old.get("rows") and str(old.get("fetched"))[:7] == month and old.get("schema", 1) >= config.ROBOTICS_BASKET_SCHEMA:   # 22.12.2026 (В2): стар запис — пак
            continue
        r = (fetch or fetch_fund)(f, today, us_known)
        if r.get("rows"):
            funds[f] = {"as_of": r["as_of"], "fetched": today.isoformat(), "rows": r["rows"], "schema": config.ROBOTICS_BASKET_SCHEMA}
            basket["updated"] = today.isoformat()
        else:
            funds[f] = {**old, "error": r.get("error") or "празен отговор", "error_on": today.isoformat()}
    return basket


def yahoo_candidates(local: str | None, isin: str | None = None, name: str | None = None) -> list[str]:
    """
    22.12.2026 (пакет 22.12, В2): чуждият символ от фонда → възможните тикъри в Yahoo, по ред. „6134 JP“ → 6134.T; „2395 TT“ → 2395.TW; „688297 C1“ → 688297.SS;
    „EKTAB SS“ → EKTA-B.ST; „2590 HK“ → 2590.HK. Без борса (KOID) — по държавата от ISIN (6324 + JP… → 6324.T; китайски „-H“ → Хонконг; „-A“ — Шанхай / Шенжен по кода;
    Корея — .KS, после .KQ). Без ISIN и без борса — [] (по-добре без тикър, отколкото грешен). Кой е верният — решава проверката срещу Yahoo (resolve_yahoo). Чиста функция.
    """
    parts = str(local or "").strip().split()
    if not parts:
        return []
    code, ex, cc = parts[0].upper(), (parts[1].upper() if len(parts) > 1 else ""), str(isin or "")[:2].upper()
    hk = lambda c: [c.lstrip("0").zfill(4) + ".HK"] if c.isdigit() else []
    cn = lambda c: [c + (".SS" if c[0] in "69" else ".SZ")] if c.isdigit() and len(c) == 6 else []
    st = lambda c: [re.sub(r"(?<=\w{2})([AB])$", r"-\1", c) + ".ST"]
    if ex:
        if ex == "HK":
            return hk(code)
        if ex in ("C1", "C2", "CH"):
            return cn(code)
        if ex == "SS":
            return st(code)
        if ex in ("KS", "KQ"):
            return [code + ".KS", code + ".KQ"] if ex == "KS" else [code + ".KQ", code + ".KS"]
        suf = config.ROBOTICS_YAHOO_SUFFIX.get(ex)
        return [code.replace("/", "-") + suf] if suf else []
    if cc == "CN":
        return hk(code) if re.search(r"-H\b|\bH SHS?\b", str(name or "").upper()) or len(code) < 6 else cn(code)
    if cc == "SE":
        return st(code)
    if cc in ("HK", "KY", "BM"):
        return hk(code)
    return [code + suf for suf in config.ROBOTICS_ISIN_SUFFIX.get(cc, [])]


def _yahoo_has_bars(symbols: list[str]) -> dict[str, bool]:
    """Кои от тикърите имат дневни бари в Yahoo за последните 10 дни (едно теглене). Провал → вдига (resolve_yahoo го хваща)."""
    import yfinance as yf
    df = yf.download(symbols, period="10d", interval="1d", auto_adjust=False, progress=False, threads=True, group_by="column")
    c = df["Close"] if "Close" in df else df
    if hasattr(c, "columns"):
        return {s: bool(s in c.columns and c[s].notna().any()) for s in symbols}
    return {symbols[0]: bool(c.notna().any())} if symbols else {}


def resolve_yahoo(basket: dict, check=None) -> dict:
    """
    22.12.2026 (В2): тикърът в Yahoo за всеки чужд ред — първият кандидат с дневни бари; пази се в basket["yahoo"] {„символ|ISIN“: тикър | None} и не се проверява
    пак (новите символи — веднъж, при опресняването на състава). check(тикъри) → {тикър: има ли бари} — за тестовете. Провал на проверката → нищо не се записва
    (следващото пускане опитва пак). Мутира и връща basket; → {"checked", "resolved", "unresolved", "error"}.
    """
    ym = basket.setdefault("yahoo", {})
    todo = {}
    for d in (basket.get("funds") or {}).values():
        for r in d.get("rows") or []:
            if r.get("local"):
                k = f"{r['local']}|{r.get('isin') or ''}"
                if k not in ym:
                    todo[k] = yahoo_candidates(r["local"], r.get("isin"), r.get("name"))
    stat = {"checked": len(todo), "resolved": 0, "unresolved": [], "error": None}
    if not todo:
        return stat
    cands = sorted({c for v in todo.values() for c in v})
    try:
        ok = (check or _yahoo_has_bars)(cands) if cands else {}
    except Exception as e:
        stat["error"] = type(e).__name__
        print(f"[robotics] Yahoo тикърите на чуждите не се провериха: {type(e).__name__}: {e}")
        return stat
    for k, v in todo.items():
        ym[k] = next((c for c in v if ok.get(c)), None)
        if ym[k]:
            stat["resolved"] += 1
        else:
            stat["unresolved"].append(k.split("|")[0])
    return stat


def members(basket: dict | None, names: dict | None = None) -> list[dict]:
    """Кошницата, слята по дружество: [{"name", "ticker" | "local", "src": ["KOID", …, "новини"]}] — без NVDA / TSLA. names — {тикър: име} за показване. Чиста функция."""
    out: dict[str, dict] = {}
    by_t: dict[str, str] = {}
    ym = (basket or {}).get("yahoo") or {}
    for f, d in ((basket or {}).get("funds") or {}).items():
        for r in d.get("rows") or []:
            t = r.get("ticker")
            if t in config.ROBOTICS_EXCLUDE or name_key(r["name"]) in config.ROBOTICS_EXCLUDE_NAMES:
                continue
            if not t and (re.search(config.ROBOTICS_NON_EQUITY, r["name"]) or re.search(config.ROBOTICS_NON_EQUITY_SYM, str(r.get("local") or ""))):   # 22.12.2026 (В2): записаният състав
                continue
            y = ym.get(f"{r.get('local')}|{r.get('isin') or ''}") if not t else None               # 22.12.2026 (В2): чуждият тикър като в Yahoo
            lk = "L:" + (y or re.sub(r"\s+", " ", str(r.get("local") or "")).upper()) if not t and r.get("local") else None   # един символ — едно дружество (Fuji 6134)
            k = (by_t.get(t) if t else None) or (by_t.get(lk) if lk else None)
            k = k or name_key(r["name"])
            m = out.setdefault(k, {"name": (names or {}).get(t) or nice_name(r["name"]), "src": []})
            if t:
                by_t[t] = k
                m["ticker"] = t
            elif not m.get("ticker"):
                m.setdefault("local", r.get("local"))
                if y:
                    m.setdefault("yahoo", y)
            if lk:
                by_t.setdefault(lk, k)
            if f not in m["src"]:
                m["src"].append(f)
    for n, d in ((basket or {}).get("news_names") or {}).items():
        t = d.get("ticker")
        k = (by_t.get(t) if t else None) or name_key(n)
        m = out.setdefault(k, {"name": n, "src": [], **({"ticker": t} if t else {})})
        m["src"].append("новини")
    return [m for _, m in sorted(out.items())]


# ── новините (Д2) ───────────────────────────────────────────────────────────

def _words_re():
    ws = sorted(config.ROBOTICS_WORDS, key=len, reverse=True)
    return re.compile(r"(?<![\w-])(?:" + "|".join(re.escape(w).replace(r"\ ", r"[\s-]+") for w in ws) + r")s?(?![\w])", re.I), \
        re.compile(r"\b(?:" + "|".join(config.ROBOTICS_WORDS_EXACT) + r")s?\b")


_RX, _RX_EXACT = _words_re()
_NOT = re.compile("|".join(config.ROBOTICS_NOT), re.I)
_TAIL = re.compile(r"\s+[-–|]\s+[^-–|]{2,60}$")


def is_theme(title: str | None) -> bool:
    """Заглавие по темата: дума от речника, не разпродажба / прогноза на цена / страница с котировка. Чиста функция."""
    from src import news_aggregator as na, watch_monitor as wm
    t = title or ""
    return bool((_RX.search(t) or _RX_EXACT.search(t)) and not _NOT.search(t) and not na.is_quote_page(t) and not wm.is_foreign_page(t))


def _clean(title: str, source: str | None) -> str:
    """Google News слага издателя накрая („… - Barron's“) — вън. Чиста функция."""
    t = re.sub(r"\s+", " ", title or "").strip()
    return t[:-len(f" - {source}")].strip() if source and t.endswith(f" - {source}") else t


def fetch_google_day(day: dt.date) -> list[dict]:
    """Заглавията на Google News за един ден (UTC) по заявката за темата → [{title, source, published, link}]. Вдига при провал."""
    import time
    import feedparser
    from src import news_aggregator as na
    q = f"{config.ROBOTICS_QUERY} after:{day} before:{day + dt.timedelta(days=1)}"
    out = []
    for e in feedparser.parse(_get(config.WATCH_FOREIGN_NEWS_URL.format(q=quote_plus(q)))).entries:
        src = (e.get("source") or {}).get("title") or "Google News"
        p = e.get("published_parsed")
        if na.is_junk(_clean(e.get("title"), src), src):                                  # 22.12.2026 (Г6): YouTube, котировки, рейтинги — не са новини
            continue
        out.append({"title": _clean(e.get("title"), src), "source": src, "published": time.strftime("%Y-%m-%dT%H:%MZ", p) if p else "", "link": e.get("link")})
    return out


def fetch_feed(name: str, url: str) -> list[dict]:
    """Специализиран фийд (The Robot Report, …) → същите полета. Вдига при провал."""
    import time
    import feedparser
    out = []
    for e in feedparser.parse(_get(url)).entries:
        p = e.get("published_parsed") or e.get("updated_parsed")
        gsrc = (e.get("source") or {}).get("title")                                 # 22.12.2026 (В1): през Google News — „… - The Robot Report“ накрая
        out.append({"title": _clean(e.get("title"), gsrc), "source": name, "published": time.strftime("%Y-%m-%dT%H:%MZ", p) if p else "", "link": e.get("link"),
                    "feed": True})
    return out


def collect(days: list[dt.date], google=None, feed=None) -> tuple[dict, list[dict], dict]:
    """Успоредно: Google News по дни + фийдовете. → ({ден: редове}, редовете на фийдовете, {източник: грешка})."""
    google, feed, errs = google or fetch_google_day, feed or fetch_feed, {}

    def one(job):
        kind, a = job
        err = None
        for _ in range(2):                                                                # втори опит: при 16 заявки една-две падат с ReadTimeout (19.12, живо пускане)
            try:
                return job, (google(a) if kind == "g" else feed(a, config.ROBOTICS_FEEDS[a])), None
            except Exception as e:
                err = str(e) if str(e).startswith("HTTP") else type(e).__name__
        return job, None, err
    by_day, rows = {}, []
    with ThreadPoolExecutor(4) as ex:
        for (kind, a), res, err in ex.map(one, [("g", d) for d in days] + [("f", n) for n in config.ROBOTICS_FEEDS]):
            if err:
                errs[f"Google News {a:%d.%m}" if kind == "g" else a] = err
            elif kind == "g":
                by_day[a.isoformat()] = res
            else:
                rows += res
    return by_day, rows, errs


def _uniq(items: list[dict]) -> list[dict]:
    seen, out = set(), []
    for r in items:
        k = re.sub(r"\W+", "", (r.get("title") or "").lower())[:90]
        if k and k not in seen:
            seen.add(k); out.append(r)
    return out


def _words(title: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", (title or "").lower()) if len(w) > 2 and w not in ("the", "and", "for", "with", "from", "its", "new", "into", "over")}


def news_list(rows: list[dict], first: list[str] | None = None, names: list | None = None, max_n: int | None = None) -> list[dict]:
    """
    22.12.2026 (пакет 22.12, В1): видимият списък с новини в блока, както при крипто — до ROBOTICS_LIST_MAX, по една на ред, без дубликати (същото заглавие или
    ≥ ROBOTICS_LIST_SAME_STORY общи думи — един ред, другите издатели — „+N“). Ред: заглавията на темите в новините (first); после поред — специализиран фийд,
    Google News с име от кошницата (names — matchers), …, най-новите първи във всяка група; накрая останалите от Google News. rows — [{title, source, published, link,
    feed}] (вече в прозореца). → [{headline, source, published, link, also}]. Чиста функция.
    """
    from src import news_aggregator as na
    first_k = [re.sub(r"\W+", "", (t or "").lower())[:90] for t in first or []]
    key = lambda r: re.sub(r"\W+", "", (r.get("title") or "").lower())[:90]
    new = lambda L: sorted(L, key=lambda r: r.get("published") or "", reverse=True)
    rows = [r for r in _uniq(rows) if len((r.get("title") or "").split()) >= 4]          # „Sherpa Mobile Robotics“ — страница на компания, не новина
    top = sorted([r for r in rows if key(r) in first_k], key=lambda r: first_k.index(key(r)))
    rest = [r for r in rows if key(r) not in first_k]
    fd = new([r for r in rest if r.get("feed")])
    gn = new([r for r in rest if not r.get("feed") and names and na.priority_hits(r.get("title") or "", names)])
    other = new([r for r in rest if not r.get("feed") and r not in gn])
    mix = [x for pair in zip(fd, gn) for x in pair] + fd[len(gn):] + gn[len(fd):]
    out: list[dict] = []
    for r in top + mix + other:
        w = _words(r.get("title"))
        same = next((o for o in out if w and o["_w"] and len(w & o["_w"]) / min(len(w), len(o["_w"])) >= config.ROBOTICS_LIST_SAME_STORY), None)
        if same:
            if r.get("source") and r["source"] != same["source"] and r["source"] not in [a["source"] for a in same["also"]]:
                same["also"].append({"source": r["source"], "headline": r.get("title")})
            continue
        if len(out) < (max_n or config.ROBOTICS_LIST_MAX):
            out.append({"headline": r.get("title"), "source": r.get("source"), "published": r.get("published") or "", "link": r.get("link"), "also": [], "_w": w})
    for o in out:
        o.pop("_w", None)
    return out


def finish_list(rows: list[dict], matchers: list | None = None, translate_fn=None) -> dict:
    """22.12.2026 (В1): „наши тикъри“ и преводът (src/translate.py — същата проверка като на „Значими новини“). Провал на превода → оригиналът с бележка. Мутира rows."""
    from src import news_aggregator as na
    for r in rows:
        r["ours"] = sorted({t for x in [r.get("headline") or ""] + [a.get("headline") or "" for a in r.get("also") or []] for t in na.priority_hits(x, matchers or [])})
    if not rows or not config.NEWS_TRANSLATE:
        return {}
    try:
        from src import translate
        caps = translate.proper_caps([r.get("headline") or "" for r in rows])
        return translate.apply(rows, caps, call=translate_fn, known=translate.known_names(extra_tickers=[t for t, _ in matchers or []]))
    except Exception as e:
        print(f"[robotics] преводът на списъка: {type(e).__name__}: {e}")
        for r in rows:
            r.setdefault("translation_note", "преводът не се получи")
        return {"error": type(e).__name__}


def stories(items: list[dict], min_publishers: int | None = None, max_n: int | None = None) -> list[dict]:
    """
    Темите в новините: заглавия с едно и също собствено име (не държава, не дума от речника, не обща дума — срещана в пула и с малка буква, не NVDA / TSLA) от
    ≥ config.ROBOTICS_STORY_PUBLISHERS издателя → [{key, headline, source, published, link, n_publishers, n_headlines, items}] — най-много издатели първи. Чиста функция.
    """
    from src import top_themes as tt
    need = min_publishers or config.ROBOTICS_STORY_PUBLISHERS
    rows = _uniq([r for r in items or [] if is_theme(r.get("title"))])
    caps, known = tt._later_caps([r["title"] for r in rows]), tt._known()
    lower = {w.upper() for r in rows for w in re.findall(r"\b[a-z][a-z'’-]+\b", r["title"])}
    disp: dict = {}
    for r in rows:
        for m in tt._TOKEN.finditer(r["title"]):
            disp.setdefault(tt._norm(m.group(0)), re.sub(r"['’]s$", "", m.group(0)).strip(".-'’"))
    cand: dict = {}
    for i, r in enumerate(rows):
        for t in tt.tokens(r["title"], caps, known):
            if t in tt._PLACES or t in tt._EMPTY or t in lower or t in config.ROBOTICS_STORY_STOP or t in config.ROBOTICS_EXCLUDE or _RX.fullmatch(t) or t.isdigit() or len(t) < 3:
                continue
            cand.setdefault(t, set()).add(i)
    pubs = lambda idx: {tt.publisher(rows[i].get("source")).lower() for i in idx}
    chosen: list[dict] = []
    for t, idx in sorted(cand.items(), key=lambda x: (-len(pubs(x[1])), -len(x[1]), x[0])):
        if len(pubs(idx)) < need:
            continue
        hit = next((c for c in chosen if len(idx & c["idx"]) / min(len(idx), len(c["idx"])) >= 0.5), None)
        if hit:
            hit["names"].append(t)
            continue
        chosen.append({"names": [t], "idx": idx})
    out = []
    for c in chosen[:max_n or config.ROBOTICS_STORY_MAX]:
        its = [rows[i] for i in sorted(c["idx"])]
        words = {id(r): tt._story_words(r["title"], set(c["names"])) for r in its}

        def support(r):                                                                  # заглавието с най-много сходни у другите издатели
            w = words[id(r)]
            return len({tt.publisher(x.get("source")) for x in its if x is r or (w and len(w & words[id(x)]) / max(1, min(len(w), len(words[id(x)]))) >= 0.5)})
        rep = sorted(its, key=lambda r: (-support(r), r.get("published") or "", r["title"]))[0]
        out.append({"names": list(c["names"]), "words": sorted(set().union(*words.values()) - {"robotics", "robots", "robot", "robotic", "humanoid"}),
                    "key": "–".join(disp.get(n, n) for n in c["names"][:2]), "headline": rep["title"], "source": rep.get("source"), "published": rep.get("published"), "link": rep.get("link"),
                    "n_publishers": len(pubs(c["idx"])), "n_headlines": len(its),
                    "items": [{k: r.get(k) for k in ("title", "source", "published")} for r in its if r is not rep][:3],
                    "rows": [{k: r.get(k) for k in ("title", "source", "published", "link")} for r in its]})   # fixes-2812-v (т. 2): всичките — за правилото
    return out


def story_also(st: dict) -> list[dict]:
    """
    02.01.2027 (news-0201 т. 6): другите издатели на историята — по едно заглавие от издател (най-ранното), без издателя на представителното заглавие; броят = n_publishers − 1
    (издателят — top_themes.publisher, както при n_publishers). → [{source, headline, published}] — полето „also“, както на редовете от списъка. Чиста функция.
    """
    from src import top_themes as tt
    pk = lambda s: tt.publisher(s).lower()
    seen, out = {pk(st.get("source"))}, []
    for r in sorted(st.get("rows") or st.get("items") or [], key=lambda r: (r.get("published") or "", r.get("title") or "")):
        k = pk(r.get("source"))
        if r.get("source") and k not in seen:
            seen.add(k)
            out.append({"source": r["source"], "headline": r.get("title"), "published": r.get("published")})
    return out


def main_split(stories: list[dict] | None, vis: list[dict] | None, n: int | None = None) -> tuple[list[dict], list[dict]]:
    """Главната (fixes-2812-б): до n (ROBOTICS_MAIN_ROWS) реда — историите първи, после списъкът. Едно място за render.robotics_ctx и паметта в build
    (24.12, „вече показано“ — само редовете от главната). → (историите, новините). Чиста функция."""
    n = config.ROBOTICS_MAIN_ROWS if n is None else n
    m_st = list(stories or [])[:n]
    return m_st, list(vis or [])[:max(0, n - len(m_st))]


def split_repeats(found: list[dict], shown: list[dict], today: str) -> tuple[list[dict], list[dict], list[dict]]:
    """
    Историите, които вече са показани в предишен бриф (общо име и ≥ ROBOTICS_STORY_REPEAT_SHARE от думите на заглавието — сред думите на старата история, до ROBOTICS_STORY_REPEAT_DAYS дни),
    не отварят блока пак. → (нови, повторени, обновената памет [{date, names, words}]). Чиста функция.
    """
    from src import top_themes as tt
    day = dt.date.fromisoformat(today)
    old = [s for s in shown or [] if s["date"] < today and (day - dt.date.fromisoformat(s["date"])).days <= config.ROBOTICS_STORY_REPEAT_DAYS]
    new, rep = [], []
    for s in found:
        w = tt._story_words(s["headline"], set(s["names"])) - {"robotics", "robots", "robot", "robotic", "humanoid"}
        hit = any(set(s["names"]) & set(o["names"]) and (not w or len(w & set(o["words"])) / len(w) >= config.ROBOTICS_STORY_REPEAT_SHARE) for o in old)
        (rep if hit else new).append(s)
    return new, rep, old + [{"date": today, "names": s["names"], "words": s["words"]} for s in found]


# ── нови имена (Д4) ─────────────────────────────────────────────────────────

_NAME = re.compile(r"\b((?:[A-Z][A-Za-z0-9&.]*\s){1,2}(?:Robotics|Robotix|Automation|Dynamics))\b")
_EXCH = re.compile(r"\((NASDAQ|Nasdaq|NYSE(?: American)?|NYSEAMERICAN|AMEX|TSXV?|TSX-V|CVE|LSE|LON|HKG|KOSDAQ|ASX|FRA)\s*:\s*([A-Z0-9]{1,6})\)")
_VIA_EXCLUDED = re.compile(r"(?i)\b(?:tesla|tsla|nvidia|nvda|musk)\b")
_US_EXCH = re.compile(r"(?i)nasdaq|nyse|amex")


def names_in(title: str, matchers: list | None = None) -> dict[str, str | None]:
    """Компаниите в заглавието: „Agility Robotics“ (собствено име + Robotics / Automation / …) и дружествата от универса (matchers). → {име: тикър | None}. Чиста функция."""
    from src import news_aggregator as na
    out: dict = {}
    for m in _NAME.finditer(title or ""):
        ws = m.group(1).split()
        while len(ws) > 1 and (ws[0].upper() in config.ROBOTICS_NAME_STOP or ws[0].endswith(".")):
            ws = ws[1:]
        if len(ws) > 1:
            tail = re.match(r"\s*(?:(?:Ecosystem|Holdings?|Inc\.?|Corp\.?|Ltd\.?),?\s*){0,3}" + _EXCH.pattern, title[m.end():])
            out[" ".join(ws)] = (tail.group(2) if _US_EXCH.match(tail.group(1)) else f"{tail.group(1)}:{tail.group(2)}") if tail else None     # „TSXV:PNG“ — извън САЩ
    if not _VIA_EXCLUDED.search(title or ""):                                             # „Musk touts Tesla's robot future while skirting SpaceX deal“ — историята е на Tesla, не на SpaceX
        for t in na.priority_hits(title or "", matchers or []):
            out[f"${t}"] = t
    return out


def day_names(rows: list[dict], matchers: list | None = None) -> dict:
    """{име: {"p": [издатели], "n": заглавия, "t": тикър, "h": последното заглавие}} за един ден. Чиста функция."""
    from src import top_themes as tt
    out: dict = {}
    for r in _uniq([r for r in rows or [] if is_theme(r.get("title"))]):
        for n, t in names_in(r["title"], matchers).items():
            k = next((x for x in out if x.lower() == n.lower()), n)
            d = out.setdefault(k, {"p": [], "n": 0, "t": None, "h": r["title"]})
            d["n"] += 1
            d["t"] = d["t"] or t
            p = tt.publisher(r.get("source"))
            if p not in d["p"]:
                d["p"].append(p)
    return out


def new_names(days: dict, today: dt.date, known: set[str], known_tickers: set[str]) -> list[dict]:
    """Имената извън кошницата: ≥ N заглавия за X дни от ≥ K издателя в ≥ M различни дни (config.ROBOTICS_NAME_*). Чиста функция."""
    lo = (today - dt.timedelta(days=config.ROBOTICS_NAME_DAYS)).isoformat()
    agg: dict = {}
    for d, names in sorted((days or {}).items()):
        if not lo <= d < today.isoformat():
            continue
        for n, v in names.items():
            a = agg.setdefault(n.lower(), {"name": n, "n": 0, "p": set(), "d": set(), "t": None, "h": ""})
            a["n"] += v["n"]; a["p"] |= set(v["p"]); a["d"].add(d); a["t"] = a["t"] or v.get("t"); a["h"] = v.get("h") or a["h"]
    out = []
    for a in agg.values():
        need = config.ROBOTICS_NAME_MIN_DAYS_UNIVERSE if a["name"].startswith("$") else config.ROBOTICS_NAME_MIN_DAYS
        if a["n"] >= config.ROBOTICS_NAME_MIN and len(a["p"]) >= config.ROBOTICS_NAME_PUBLISHERS and len(a["d"]) >= need \
                and a["t"] not in known_tickers | set(config.ROBOTICS_EXCLUDE) and name_key(a["name"]) not in known | config.ROBOTICS_EXCLUDE_NAMES:
            out.append({"name": a["name"], "ticker": a["t"], "n": a["n"], "publishers": len(a["p"]), "days": len(a["d"]), "headline": a["h"]})
    return sorted(out, key=lambda x: (-x["publishers"], -x["n"], x["name"]))


# ── цените (Д3) ─────────────────────────────────────────────────────────────

def size_cut(tickers: list[str], caps: dict | None, prices: dict | None = None) -> dict[str, str]:
    """
    22.12.2026 (пакет 22.12, В4): кои имена не влизат в груповото движение по размер → {тикър: причина}. Търгуваните в САЩ под ROBOTICS_MOVE_MIN_PRICE_US (цената — от prices
    {тикър: цена} на деня, иначе от кеша) и всички под ROBOTICS_MOVE_MIN_CAP_USD капитализация (кешът caps {тикър: {"cap_usd", "price_usd"}}). Липсващи данни → остава. Чиста функция.
    """
    out = {}
    for t in tickers:
        c = (caps or {}).get(t) or {}
        p = (prices or {}).get(t)
        p = p if isinstance(p, (int, float)) else c.get("price_usd")
        if "." not in t and isinstance(p, (int, float)) and p < config.ROBOTICS_MOVE_MIN_PRICE_US:
            out[t] = f"под ${config.ROBOTICS_MOVE_MIN_PRICE_US:g} (${p:.2f})"
        elif isinstance(c.get("cap_usd"), (int, float)) and c["cap_usd"] < config.ROBOTICS_MOVE_MIN_CAP_USD:
            out[t] = f"капитализация ${c['cap_usd'] / 1e6:.0f} млн"
    return out


def move(chg: dict | None, tickers: list[str], spy: float | None, kind: str, day: str | None = None, caps: dict | None = None, prices: dict | None = None) -> dict:
    """
    Груповото движение на кошницата (group_moves.detect — в една посока, и абсолютно, и спрямо SPY): kind "day" — ≥ ROBOTICS_MOVE_DAY_MIN_SHARE от имената на
    ≥ ROBOTICS_MOVE_DAY_MIN_PCT; "pm" — праговете на „Движение на деня“ за премаркета. → {"kind", "day", "n" (с цена), "of", "text" | None, "sign"}. Чиста функция.
    22.12.2026 (В3 / В4): тикърите с „.“ са чужди (по последната им местна сесия — foreign_changes); caps / prices — праговете за размер (size_cut) → "cut".
    """
    from src import group_moves as gm
    cut = size_cut(tickers, caps, prices) if caps is not None or prices is not None else {}
    tickers = [t for t in tickers if t not in cut]
    mv = {t: chg[t] for t in tickers if isinstance((chg or {}).get(t), (int, float))}
    n, p, sh = ((config.GROUP_MOVE_PM_MIN_NAMES, config.GROUP_MOVE_PM_MIN_PCT, config.GROUP_MOVE_PM_MIN_SHARE) if kind == "pm" else
                (config.GROUP_MOVE_DAY_MIN_NAMES, config.ROBOTICS_MOVE_DAY_MIN_PCT, config.ROBOTICS_MOVE_DAY_MIN_SHARE))
    hit = next(iter(gm.detect(mv, {"Роботика": {"tickers": list(tickers), "kind": "theme"}}, min_names=n, min_pct=p, min_share=sh, spy=spy, max_n=1)), None)
    rule = f"≥ {n} имена{f' и ≥ {sh:.0%} от кошницата' if sh else ''} на ≥ {p:g}% в една посока, и спрямо SPY"
    if cut:
        rule += f"; без имената под ${config.ROBOTICS_MOVE_MIN_PRICE_US:g} (в САЩ) и под ${config.ROBOTICS_MOVE_MIN_CAP_USD / 1e6:.0f} млн капитализация"
    txt = gm.text(hit, kind, day) if hit else None
    nf = sum(1 for t in mv if "." in t)
    if txt and any("." in t for t, _ in hit["names"]):
        txt += " · чуждите — по последната им местна сесия"
    return {"kind": kind, "day": day, "n": len(mv), "of": len(tickers), "n_foreign": nf, "rule": rule, "sign": hit["sign"] if hit else None, "text": txt,
            "cut": [f"{t} ({w})" for t, w in cut.items()]}


def foreign_changes(symbols: list[str], now_utc, download=None) -> dict[str, dict]:
    """
    22.12.2026 (пакет 22.12, В3): дневната промяна на чуждите имена по ПОСЛЕДНАТА ИМ ЗАВЪРШЕНА местна сесия → {тикър: {"pct", "date", "close"}}. Днешният местен бар —
    само след края на сесията + ROBOTICS_FOREIGN_DELAY_MIN (config.ROBOTICS_FOREIGN_SESSIONS по наставката); бар с Close = NaN — не; по-стар от
    ROBOTICS_FOREIGN_MAX_AGE_DAYS — вън. download(тикъри) → DataFrame като yf.download(group_by="ticker") — за тестовете. Провал → {} (graceful).
    """
    out: dict = {}
    if not symbols:
        return out
    try:
        import pandas as pd
        if download is None:
            import yfinance as yf
            download = lambda ts: yf.download(ts, period="10d", interval="1d", group_by="ticker", progress=False, threads=True, auto_adjust=False)
        data = download(list(symbols))
        now = pd.Timestamp(now_utc)
        now = now.tz_localize("UTC") if now.tzinfo is None else now.tz_convert("UTC")
        for t in symbols:
            try:
                df = data[t] if isinstance(data.columns, pd.MultiIndex) else data
                c = df["Close"].dropna()
                suf = "." + t.rsplit(".", 1)[-1]
                tz, close = config.ROBOTICS_FOREIGN_SESSIONS.get(suf, (None, None))
                loc = now.tz_convert(tz) if tz else now
                if len(c) and c.index[-1].date() >= loc.date():
                    end = pd.Timestamp(f"{loc.date()} {close}", tz=tz) + pd.Timedelta(minutes=config.ROBOTICS_FOREIGN_DELAY_MIN) if tz else None
                    if end is None or loc < end:
                        c = c[c.index.map(lambda x: x.date()) < loc.date()]
                if len(c) >= 2 and c.iloc[-2] > 0 and (loc.date() - c.index[-1].date()).days <= config.ROBOTICS_FOREIGN_MAX_AGE_DAYS:
                    out[t] = {"date": c.index[-1].date().isoformat(), "pct": round(float(c.iloc[-1] / c.iloc[-2] - 1) * 100, 2), "close": float(c.iloc[-1])}
            except Exception:
                continue
    except Exception as e:
        print(f"[robotics] чуждите имена — дневните бари: {type(e).__name__}: {e}")
    return out


_MINOR = {"GBp": ("GBP", 100), "GBX": ("GBP", 100), "ZAc": ("ZAR", 100), "ILA": ("ILS", 100)}     # дребните единици на Yahoo: цената в тях, капитализацията — в основната


def refresh_caps(basket: dict, tickers: list[str], today: str, qs_fn=None, budget_sec: float | None = None) -> dict:
    """
    22.12.2026 (пакет 22.12, В4): капитализацията и цената в долари за праговете на груповото движение → basket["caps"] {тикър: {"cap_usd", "price_usd", "currency", "fetched"}}.
    Yahoo quoteSummary (price: marketCap, regularMarketPrice, currency) + курсът към долара (XXXUSD=X; GBp — пенсове). Опреснява се на ROBOTICS_CAP_MAX_DAYS дни; таван
    на времето budget_sec; паднал тикър — старият запис остава. Мутира basket; → {"fetched", "failed", "left"}.
    """
    import time
    from concurrent.futures import ThreadPoolExecutor
    if qs_fn is None:
        from src import overnight
        qs_fn = lambda t: overnight.fetch_quote_summary(t, "price")
    caps = basket.setdefault("caps", {})
    day = dt.date.fromisoformat(today)
    todo = [t for t in dict.fromkeys(tickers) if not caps.get(t) or (day - dt.date.fromisoformat(caps[t].get("fetched") or "2000-01-01")).days > config.ROBOTICS_CAP_MAX_DAYS]
    stat = {"fetched": 0, "failed": [], "left": 0}
    if not todo:
        return stat
    fx: dict = {}
    t0, budget = time.time(), budget_sec if budget_sec is not None else config.ROBOTICS_CAP_BUDGET_SEC

    def module(j):                                                             # overnight.fetch_quote_summary → result[0]; суровият отговор — и той
        j = j or {}
        if "quoteSummary" in j:
            j = ((j.get("quoteSummary") or {}).get("result") or [{}])[0] or {}
        return j.get("price") or {}

    def price_of(t):
        if time.time() - t0 > budget:
            return t, None
        try:
            return t, module(qs_fn(t))
        except Exception:
            return t, {}

    def raw(x):
        return x.get("raw") if isinstance(x, dict) else x

    with ThreadPoolExecutor(max_workers=8) as ex:
        got = list(ex.map(price_of, todo))
    for t, pr in got:
        if pr is None:
            stat["left"] += 1
            continue
        cur, cap, px = pr.get("currency"), raw(pr.get("marketCap")), raw(pr.get("regularMarketPrice"))
        if not cur or not isinstance(px, (int, float)):
            stat["failed"].append(t)
            continue
        base, minor = _MINOR.get(cur, (cur, 1))                                  # Лондон: цената в пенсове (GBp), капитализацията — в паунди
        if base != "USD" and base not in fx:
            try:
                fx[base] = raw(module(qs_fn(f"{base}USD=X")).get("regularMarketPrice"))
            except Exception:
                fx[base] = None
        r = 1.0 if base == "USD" else fx.get(base)
        if not r:
            stat["failed"].append(t)
            continue
        caps[t] = {"cap_usd": round(cap * r) if isinstance(cap, (int, float)) else None, "price_usd": round(px * r / minor, 4), "currency": cur, "fetched": today}
        stat["fetched"] += 1
    return stat


# ── сглобяването ────────────────────────────────────────────────────────────

def us_tickers(basket: dict | None = None) -> list[str]:
    """Търгуваните в САЩ от кошницата (data/robotics_basket.json) — за цените и белега; без файл → []."""
    return [m["ticker"] for m in members(basket if basket is not None else _load(BASKET_NAME)) if m.get("ticker") and ":" not in m["ticker"]]


def caps(basket: dict | None = None) -> dict:
    """22.12.2026 (В4): кешът на капитализацията от data/robotics_basket.json (за премаркета в 15:05); без файл → {}."""
    return (basket if basket is not None else _load(BASKET_NAME)).get("caps") or {}


def _sec_names() -> dict:
    """Картата на SEC „име → тикър“ — само от кеша в data/ (теглена от sec_names за етикета „купувач в сделка“); без нея → {}."""
    return _load("sec_tickers.json").get("map") or {}


def build(today: str, since: dt.datetime, names: dict | None = None, pool: list | None = None, *, now: dt.datetime | None = None, collect_fn=None, fund_fn=None,
          yahoo_fn=None, cap_fn=None, move_fn=None) -> dict:
    """
    Блокът на деня (без цените — те са отделна стъпка: move). since — началото на прозореца на новините (като на „Значими новини“); pool — нашият пазарен пул.
    Пише data/robotics_basket.json и data/robotics_news.json (само броят по име и ден, последните ROBOTICS_NAME_DAYS дни).
    → {"basket": {...}, "members", "news": {...}, "new_names"}.
    """
    from src import news_aggregator as na, sec_names
    day, now = dt.date.fromisoformat(today), now or dt.datetime.now(dt.timezone.utc)
    sec = _sec_names()
    us_known = (set(sec.values()) | set(names or {})) if sec else None
    basket = refresh_funds(_load(BASKET_NAME), day, us_known, fund_fn)
    ystat = resolve_yahoo(basket, yahoo_fn) if yahoo_fn is not False else {}          # 22.12.2026 (В2): чуждите тикъри като в Yahoo
    if cap_fn is not False:                                                            # 22.12.2026 (В4): капитализацията за праговете на груповото движение
        try:
            ms = members(basket)
            ystat["caps"] = refresh_caps(basket, [m.get("ticker") or m.get("yahoo") for m in ms if m.get("ticker") or m.get("yahoo")], today, cap_fn)
        except Exception as e:
            print(f"[robotics] капитализацията: {type(e).__name__}: {e}")

    # новините: дните от прозореца + пълните дни без запис (първото пускане — 14 дни назад)
    saved = _load(NEWS_NAME)
    state = saved.get("days") or {}
    window = [since.date() + dt.timedelta(days=i) for i in range((now.date() - since.date()).days + 1)]
    back = [day - dt.timedelta(days=i) for i in range(1, config.ROBOTICS_NAME_DAYS + 1)]
    by_day, feeds, errs = (collect_fn or collect)(sorted(set(window) | {d for d in back if d.isoformat() not in state}))
    lo, hi = since.strftime("%Y-%m-%dT%H:%MZ"), now.strftime("%Y-%m-%dT%H:%MZ")
    mine = [{"title": r["title"], "source": r.get("source"), "published": r.get("published") or "", "link": r.get("link")} if isinstance(r, dict) else
            {"title": r[2], "source": r[0], "published": r[1] or "", "link": None} for r in pool or []]
    items = _uniq([r for r in [x for v in by_day.values() for x in v] + feeds + mine if lo <= (r.get("published") or "") <= hi and is_theme(r.get("title"))])
    matchers = na.priority_matchers([{"ticker": t, "name": n} for t, n in (names or {}).items() if t not in config.ROBOTICS_EXCLUDE])
    for d, rows in by_day.items():
        if d < now.date().isoformat():                                                  # само пълните дни (UTC)
            state[d] = day_names(rows + [r for r in feeds + mine if (r.get("published") or "")[:10] == d], matchers)
    state = {d: v for d, v in sorted(state.items()) if d >= back[-1].isoformat()}

    # имената от новините: влизат в кошницата, излизат след ROBOTICS_NAME_KEEP_DAYS без повторение
    nn = basket.setdefault("news_names", {})
    for n in [n for n, d in nn.items() if d.get("since") == today]:                      # повторно пускане същия ден — новите пак са нови
        nn.pop(n)
    mem = members(basket)
    from_news = {name_key(n) for n in nn} | {d.get("ticker") for d in nn.values() if d.get("ticker")}
    known = {name_key(r["name"]) for f in (basket.get("funds") or {}).values() for r in f.get("rows") or []}
    found = new_names(state, day, known, {m["ticker"] for m in mem if m.get("ticker") and m["src"] != ["новини"]})
    fresh = []
    for x in found:
        x["ticker"] = x["ticker"] or sec.get(sec_names.norm(x["name"]))
        if x["name"].startswith("$"):
            x["name"] = (names or {}).get(x["ticker"]) or x["ticker"]
        if name_key(x["name"]) in from_news or x["ticker"] in from_news:
            for n, d in nn.items():
                if name_key(n) == name_key(x["name"]) or (x["ticker"] and d.get("ticker") == x["ticker"]):
                    d["last"] = today
                    d["ticker"] = d.get("ticker") or x["ticker"]
            continue
        fresh.append(x)
        nn[x["name"]] = {"ticker": x["ticker"], "since": today, "last": today}
    for n in [n for n, d in nn.items() if (day - dt.date.fromisoformat(d["last"])).days > config.ROBOTICS_NAME_KEEP_DAYS]:
        nn.pop(n)
    _save(BASKET_NAME, basket)
    fresh_st, repeat_st, shown = split_repeats(stories(items), saved.get("shown") or [], today)
    # 22.12.2026 (В1): видимият списък — специализираните фийдове (всичко по темата, без страниците с котировки) и Google News (по речника); нашият пазарен пул — не
    pool_list = [r for r in [x for v in by_day.values() for x in v] + feeds if lo <= (r.get("published") or "") <= hi
                 and (is_theme(r.get("title")) or (r.get("feed") and not _NOT.search(r.get("title") or "") and not na.is_quote_page(r.get("title") or "")))]
    b_match = na.priority_matchers([{"ticker": m.get("ticker") or m.get("yahoo"), "name": m["name"]} for m in members(basket, names) if m.get("ticker") or m.get("yahoo")])
    first_h = [s["headline"] for s in fresh_st + repeat_st]
    quality, list_shown = None, saved.get("list_shown")
    if config.ENABLE_NEWS_QUALITY:
        # fixes-2812 (т. 4): качество, не бройка — по темата + (≥ 2 издателя | събитие при назована компания | движение ≥ 5% след новината); останалото — в одита с причината
        from src import news_quality as nq
        allrows = news_list(pool_list, first_h, b_match, max_n=10 ** 6)
        if list_shown is None:
            list_shown = nq.seed_from_briefs("robotics", today)
        mv = {}
        if move_fn:
            try:
                tks = sorted({t for r in allrows for x in [r.get("headline") or ""] + [a.get("headline") or "" for a in r.get("also") or []]
                                                      + [o.get("title") or "" for s in fresh_st for o in s.get("rows") or []]
                              for t in set(na.priority_hits(x, b_match)) | nq.cap_hits(x, matchers)})
                mv = move_fn(tks) if tks else {}
            except Exception as e:
                print(f"[robotics] движението до новините: {type(e).__name__}: {e}")
        on_topic = lambda t: is_theme(t) or bool(na.priority_hits(t or "", b_match))
        # fixes-2812-v (т. 2): историите — през същото правило; „Top 3 … Shares“ / „Why is … surging today?“ не са новина — заглавието на събитието зад тях, иначе — в одита
        kept_st, st_rej, old_st = [], [], []
        for st in fresh_st:
            got = nq.pick_story(st.get("rows") or [], today=today, on_topic=on_topic, matchers=b_match, moves=mv, shown=list_shown, topic_rx=_RX, move_universe=matchers)
            if got["row"]:
                st.update({k: got["row"].get(k) for k in ("headline", "source", "published", "link")}, why_in=got["row"].get("why_in"), story_headline=st["headline"])
                kept_st.append(st)
            elif got.get("old"):
                old_st.append(st)
                st_rej.append({k: st.get(k) for k in ("headline", "source", "published", "link")}
                              | {"why": f"история от {st['n_publishers']} издателя — стара: {got['why']}; другите ѝ {len(st.get('rows') or []) - 1} заглавия — също вън"})
            else:
                st_rej.append({k: st.get(k) for k in ("headline", "source", "published", "link")}
                              | {"why": f"история от {st['n_publishers']} издателя без новина зад нея — {got['why']}"})
        if fresh_st:
            drop_k = {re.sub(r"\W+", "", (o.get("title") or "").lower())[:90] for st in kept_st + old_st for o in st.get("rows") or []}   # една история — един ред; старата — цялата
            pool_list = [r for r in pool_list if re.sub(r"\W+", "", (r.get("title") or "").lower())[:90] not in drop_k]
            if config.NEWS_STORY_SAME_CO_DAYS:                                          # 02.01.2027 (т. 20 / 28): „Ant Group's robot-brain firm raises 6 billion yuan“ — същата
                st_f = [(st, f) for st in kept_st + old_st for o in (st.get("rows") or [])[:10]   # сделка като историята „Robbyant Raises $840 Million“ (29.12)
                        for f in [nq.funding_of(o.get("title"), b_match)] if f[0]]
                if st_f:
                    keep_p = []
                    for r in pool_list:
                        f = nq.funding_of(r.get("title"), b_match)
                        host = next((st for st, g in st_f if nq.same_funding(f, g)), None) if f[0] else None
                        if host:
                            st_rej.append({"headline": r.get("title"), "source": r.get("source"), "published": r.get("published"), "link": r.get("link"),
                                           "why": f"същата история като „{host.get('headline')}“ — същата компания набира пари"})
                        else:
                            keep_p.append(r)
                    pool_list = keep_p
            first_h = [s["headline"] for s in st_rej + repeat_st]
            allrows = news_list(pool_list, first_h, b_match, max_n=10 ** 6)
            fresh_st = kept_st
            shown = split_repeats(kept_st + repeat_st, saved.get("shown") or [], today)[2]
        for st in fresh_st:                                                             # 02.01.2027 (т. 32): и историите — ходът с дата на компаниите от кошницата
            nq.attach_moves(st, b_match, mv, [o.get("title") or "" for o in st.get("rows") or []][:1])
        cut_caps = basket.get("caps") or {}                                            # 02.01.2027 (т. 21): под $1 (САЩ) / $100 млн — и за новините, само в одита (FFR, 29.12)
        quality = nq.judge(allrows, today=today, on_topic=on_topic, matchers=b_match, moves=mv,
                           shown=list_shown, max_n=config.ROBOTICS_LIST_MAX, topic_rx=_RX, move_universe=matchers,
                           size_fn=lambda t: size_cut([t], cut_caps).get(t))
        quality["rejected"] = st_rej + quality["rejected"]
        vis = quality["list"]
        # 24.12.2026 (след fixes-2812-v, т. 1): „вече показано“ — само редовете, стигнали до главната (като render.robotics_ctx: историите първи, после списъкът,
        # общо до ROBOTICS_MAIN_ROWS); заглавието на историята — „стара история“ после (fixes-2812-v, т. 2)
        m_st, m_list = main_split([st for st in fresh_st if st.get("why_in")], vis)
        list_shown = nq.remember(list_shown, m_list + m_st, today,                      # 02.01.2027 (т. 28 / 29): и компаниите / кой набира пари
                                 co_fn=nq.co_pair(b_match, nq.ct_lower([r.get("title") for r in pool_list])) if config.NEWS_STORY_SAME_CO_DAYS or config.NEWS_STORY_SAME_CO_ONLY else None)
    else:
        vis = news_list(pool_list, first_h, b_match)
    _save(NEWS_NAME, {"days": state, "shown": shown, **({"list_shown": list_shown} if list_shown is not None else {})})
    if config.ROBOTICS_STORY_AS_NEWS:                                              # 02.01.2027 (news-0201 т. 6): историята — във вида на другите новини („+N издателя (…)“)
        for st in fresh_st:
            st["also"] = story_also(st)
    slim = lambda L: [{k: v for k, v in s.items() if k not in ("names", "words", "rows")} for s in L]
    mem = members(basket, names)
    win = [f"Google News {d:%d.%m}" for d in window]
    ok = any(d.isoformat() in by_day for d in window) or any(f not in errs for f in config.ROBOTICS_FEEDS)
    return {"basket": {"updated": basket.get("updated"), "funds": {f: {k: d.get(k) for k in ("as_of", "fetched", "error", "error_on") if d.get(k)} | {"n": len(d.get("rows") or [])}
                                                                        for f, d in basket["funds"].items()}, "n": len(mem), "n_us": sum(1 for m in mem if m.get("ticker") and ":" not in m["ticker"]),
                       "n_yahoo": sum(1 for m in mem if m.get("yahoo")), "yahoo_check": ystat},
            "members": mem, "caps": {t: {k: v for k, v in c.items() if k in ("cap_usd", "price_usd")} for t, c in (basket.get("caps") or {}).items()}, "new_names": fresh, "history_days": len(state), "history_missing": [d.isoformat() for d in sorted(back) if d.isoformat() not in state and d < now.date()],
            "news": {"ok": ok, "n": len(items), "list": vis, "list_pool": len(pool_list), "stories": slim(fresh_st), "repeated": [s["key"] for s in repeat_st], "errors": {k: v for k, v in errs.items() if k in win or k in config.ROBOTICS_FEEDS},
                     **({"rejected": quality["rejected"][:80], "checked": quality["n"]} if quality else {})}}

"""
Рендериране: dashboard HTML (docs/index.html за GitHub Pages)
+ архивно копие docs/archive/YYYY-MM-DD.html + имейл HTML.
"""
from __future__ import annotations
import datetime as dt
import html as _html
import re
from jinja2 import Environment, FileSystemLoader

import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
import config
from src import names
from src import main_page                                              # 20.12.2026 (пакет 20.12): данните за главната страница
from src import watchlist_exits
from src import setup_rules
from src import sector_claims
from src import sector_layer
from src import qm_breakout
from src import enrich as enrich_mod

WEEKDAYS_BG = ["понеделник", "вторник", "сряда", "четвъртък",
               "петък", "събота", "неделя"]

# 2026-10-03 (пакет 4а т.8): autoescape=True. Външен текст (RSS заглавия, AI текст, имена на компании, причини)
# влиза в HTML — без escape един "<" или кавичка в заглавие чупи страницата или атрибут (title="..."), а
# злонамерен текст би се изпълнил. Проверено срещу всичките 78 реални брифа (шаблонът се прекомпилира при всяко
# превключване): таговете, атрибутите и видимият текст са идентични с и без escape — данните никъде не носят
# умишлен HTML, шаблонът не ползва |safe. (Реалните AI текстове вече съдържат "<1%" — без escape това беше
# невалиден HTML, който браузърът прощаваше по късмет.)
env = Environment(loader=FileSystemLoader(config.ROOT / "templates"),
                  autoescape=True)
env.filters["field_words"] = sector_claims.field_words     # 19.10.2026 (т. 18): сурови имена на полета в прозата на модела → думи
env.filters["horizon_text"] = sector_claims.horizon_text   # 19.10.2026 (т. 18): хоризонтът на модела ([4, 12], "2-6", 4) → текст
env.globals["sector_div_label"] = sector_layer.div_label            # 22.12.2026 (пакет 22.12, Е2): „ex-дивидент $2.43 на 18.12 — с него +1.48%“
env.globals["book_plan_note"] = setup_rules.book_plan_note   # 19.10.2026 (т. 18б): планът на книгата, когато се различава от днешния на картата
def _red_8k(filings):
    """10.11.2026 (т. 1, AAON 09.11): червеното предупреждение за 8-K т. 4.02 — qm_ep.red_8k (вносът е тук, без цикъл при зареждането)."""
    from src import qm_ep
    return qm_ep.red_8k(filings)


env.globals["red_8k"] = _red_8k


def _big_sell_text(b):
    """10.11.2026 (т. 5): „продава ≥25% от дела си: …“ — watch_monitor.big_sell_text."""
    from src import watch_monitor
    return watch_monitor.big_sell_text(b)


env.globals["big_sell_text"] = _big_sell_text


def _neglect_label(ret63_pct, neglect):
    """11.11.2026 (т. 3): „сринала се, не забравена“ под −30% за 3 месеца — qm_ep.neglect_label."""
    from src import qm_ep
    return qm_ep.neglect_label(ret63_pct, neglect)


env.globals["neglect_label"] = _neglect_label


def _gap_cause_note(c):
    """02.01.2027 (т. 43): редът до гапа — gap_cause.note (вносът е тук, без цикъл при зареждането)."""
    from src import gap_cause
    return gap_cause.note(c)


env.globals["gap_cause_note"] = _gap_cause_note
env.filters["cname"] = names.display_name            # 08.10: име на компания за показване — без правни окончания, рязане по граница на дума с «…»
_NAME_LOGGED: set = set()
_NAME_MAP: dict = {}                     # 22.12.2026 (Е6): общата карта на имената за текущото рендиране (unified_names; задава се в render_dashboard / render_email)


def cname_t(company, ticker, limit=None, strip=True) -> str:
    """
    17.11.2026 (пакет 1, т. 5): името на компанията за показване до тикъра — никога тикърът втори път („CSX CSX“: „CSX Corporation“ → „CSX“). Името = тикъра или
    липсва → "" (само тикърът) и ред в лога (веднъж на тикър).
    """
    if ticker and _NAME_MAP.get(ticker):                                          # 22.12.2026 (Е6): едно име навсякъде — по общата карта
        company = _NAME_MAP[ticker]
    out = names.display_name(company, limit, strip) if company else ""
    if not out or out.strip().upper() == str(ticker or "").upper():
        if ticker and ticker not in _NAME_LOGGED:
            _NAME_LOGGED.add(ticker)
            print(f"[names] {ticker}: " + ("името съвпада с тикъра" if out else "без име") + " — показва се само тикърът")
        return ""
    return out


env.filters["cname_t"] = cname_t




def berlin_clock(now: dt.datetime | None = None) -> tuple[str, str]:
    """
    ("HH:MM", "CET"|"CEST") по берлинско време.

    FIX 2026-10-03 (пакет 2 т.8): страницата казваше "генериран HH:MM CET", но `dt.datetime.now()` е времето на машината —
    на GitHub runner-а UTC (в 79-те архивни страници: 68 са "05:xx CET", а реално е 07:xx CEST), при локално пускане —
    местното. Сега винаги Europe/Berlin, със сезонния етикет (CET зимата, CEST лятото). Ако няма tz база данни
    (zoneinfo без tzdata) — честен резервен вариант: UTC с етикет "UTC", не грешно "CET".
    `now` — за тестове; наивно време се счита за UTC.
    """
    now = now or dt.datetime.now(dt.timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=dt.timezone.utc)
    try:
        from zoneinfo import ZoneInfo
        local = now.astimezone(ZoneInfo("Europe/Berlin"))
        return local.strftime("%H:%M"), local.tzname() or "CET"
    except Exception as e:
        print(f"[render] Europe/Berlin недостъпна ({type(e).__name__}) — часът е в UTC")
        return now.astimezone(dt.timezone.utc).strftime("%H:%M"), "UTC"


def premarket_note(now: dt.datetime | None = None) -> str:
    """
    Текстът за часа до US pre-market в заглавието (08.10.2026, code-queue): преди беше твърдото "90 мин преди US pre-market", а pre-market започва в 04:00 Ню Йорк (10:00 CEST през лятото,
    09:00 CET в двете седмици, когато САЩ са още на лятно, а Европа вече на зимно време) и брифът излиза около 07:30 берлинско време, т.е. ~2.5 часа преди. Смята се от момента на генериране:
    преди 04:00 ET на същия ден → «2 ч 30 мин до US pre-market (04:00 ET)»; pre-market тече (04:00–09:30 ET) → «US pre-market тече»; след 09:30 ET → празно (текстът няма смисъл).
    Празно и при липса на tz база. `now` — за тестове (наивно време = UTC).
    """
    now = now or dt.datetime.now(dt.timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=dt.timezone.utc)
    try:
        from zoneinfo import ZoneInfo
        ny = now.astimezone(ZoneInfo("America/New_York"))
    except Exception:
        return ""
    open_pm = ny.replace(hour=4, minute=0, second=0, microsecond=0)
    open_rth = ny.replace(hour=9, minute=30, second=0, microsecond=0)
    if ny < open_pm:
        mins = int((open_pm - ny).total_seconds() // 60)
        h, m = divmod(mins, 60)
        return "{} до US pre-market (04:00 ET)".format(f"{h} ч {m} мин" if h else f"{m} мин")
    if ny < open_rth:
        return "US pre-market тече"
    return ""


def _asset(name: str) -> str:
    """Съдържанието на templates/<name> (JS за оразмеряването) — вгражда се в страницата; липсващ файл → празно (страницата работи без оразмеряване)."""
    try:
        return (config.ROOT / "templates" / name).read_text(encoding="utf-8")
    except Exception as e:
        print(f"[render] липсва templates/{name}: {e}")
        return ""


def _futures_line(brief: dict) -> str | None:
    try:
        from src import macro_layer
        return macro_layer.futures_quotes_line(((brief.get("macro") or {}).get("global_signals")))
    except Exception:
        return None


def short_name(ticker: str | None, company: str | None = None, name_map: dict | None = None, limit: int = 26) -> str:
    """
    16.11.2026 (пакет 16.11, т. 14): краткото име след тикъра — „R · Ryder“, „SAIC · Science Applications Intl“: името от картата (Yahoo), иначе от таблиците на Wikipedia
    (brief["names"]); без правните окончания и без „(Class A)“; име, равно на тикъра, или без име → "". Чиста функция.
    """
    n = company if company and str(company).strip() and str(company).strip().upper() != str(ticker or "").upper() else (name_map or {}).get(ticker)
    if n and str(n).isupper() and (name_map or {}).get(ticker):                   # името на SEC с главни букви („BERKSHIRE HATHAWAY INC DEL“) — Wikipedia има предимство
        n = name_map[ticker]
    if not n:
        return ""
    n = re.sub(r"\s*\((?:Class|Series) [A-Z]\)", "", str(n)).strip()
    n = re.sub(r"^([A-Z][\w&.-]*) \(([A-Z][a-z]+)\)$", r"\2 \1", n)            # Wikipedia: „Lilly (Eli)“ → „Eli Lilly“
    n = re.sub(r"\s*\(The\)$", "", n)                                             # Wikipedia: „Estée Lauder Companies (The)“
    toks = n.split()
    while len(toks) > 1 and toks[-1].lower().strip(".,") in ("new", "del"):       # Yahoo / SEC: „Berkshire Hathaway Inc. New“, „… INC DEL“
        toks.pop()
    n = re.sub(r"[\s,]+(?:&|and)$", "", names.strip_legal(" ".join(toks)), flags=re.I).strip()   # „Merck & Company, Inc.“ → „Merck“, „Eli Lilly and Company“ → „Eli Lilly“ (реплеят 16.11)
    out = names.cut_words(n, limit) if limit else n
    if out.upper() == str(ticker or "").upper():
        return ""
    return out


_NAME_CARD_KEYS = ("action", "watchlist", "glb_candidates", "qm_breakouts", "qm_ep", "trend_no_growth")


def unified_names(brief: dict | None) -> dict:
    """
    22.12.2026 (пакет 22.12, Е6): едно име на компания навсякъде в едно пускане — тикър с карта (Yahoo, полето company) носи името от картата и в таблиците
    без company (книгите, „Тренд без ръст“, радарът), иначе — brief["names"] (Wikipedia / наблюдаваните). До 22.12: „THC · Tenet Healthcare“ на главната и
    „THC · Tenet Health“ в одита; „CVLT · Commvault Systems“ / „CommVault Systems“; „CSCO · Cisco Systems“ (картата) / „CSCO · Cisco“ (книгата). Първо — картите
    (config-редът на _NAME_CARD_KEYS), после наблюдаваните (полето name), после всеки друг запис с ticker и company. → нов речник; входът не се мени. Чиста функция.
    """
    b = brief or {}
    base = dict(b.get("names") or {})
    out = dict(base)
    seen = set()

    def take(o, field="company"):
        t, c = o.get("ticker"), o.get(field)
        if not t or not isinstance(t, str) or t in seen or not isinstance(c, str) or not c.strip():
            return
        n = short_name(t, c, None, limit=0)                                    # пълното — съкращава се при показването
        if not n:
            return
        seen.add(t)
        old = short_name(t, None, base, limit=0) if base.get(t) else ""
        ow, nw = old.lower().split(), n.lower().split()
        if old and len(ow) < len(nw) and nw[:len(ow)] == ow:                   # краткото е цяло начало на дългото („Cisco“ ⊂ „Cisco Systems“) — остава краткото, без „…“
            return
        if old and len(n) > 26 >= len(old) and ow[:1] == nw[:1]:               # дългото би се рязало („Science Applications…“), краткото се събира — краткото
            return
        out[t] = n

    def walk(o, depth=0):
        if depth > 8:
            return
        if isinstance(o, dict):
            take(o)
            for k, v in o.items():
                if k != "names":
                    walk(v, depth + 1)
        elif isinstance(o, list):
            for x in o:
                walk(x, depth + 1)
    try:
        for k in _NAME_CARD_KEYS:
            walk(b.get(k))
        for w in b.get("watch") or []:                                             # наблюдаваните — ръчно подбраното име от списъка (DOCU „DocuSign, Inc.“, не „Docusign“)
            if isinstance(w, dict):
                take(w, "name")
        walk({k: v for k, v in b.items() if k not in _NAME_CARD_KEYS})
    except Exception as e:
        print(f"[render] unified_names: {type(e).__name__}: {e}")
    return out


def why_here(c: dict | None) -> str:
    """
    17.11.2026 (пакет 1, т. 2а — решение след стратегическия преглед): „Защо е тук“ — само от полетата на картата, без AI (той беше махнат): RS rating, RS линията,
    Stage 2 и trend template, EPS и приходите г/г, секторът (водещ — по SECT✓), разстоянието до 52-седмичния връх. Липсващо поле се пропуска. Чиста функция.
    """
    c = c or {}
    parts = []
    r = c.get("rs_rating")
    if isinstance(r, (int, float)):
        parts.append(f"RS {r:.0f} (перцентил в универса)")
    rs = {"new_high": "RS линията на нов връх", "near_high": "RS линията близо до върха"}.get(c.get("rs_status"))
    if rs:
        parts.append(rs)
    stg = (["Stage 2"] if c.get("weinstein_stage") == 2 else []) + (["trend template ✓"] if c.get("trend_template_applied") else [])
    if stg:
        parts.append(", ".join(stg))
    # 10.12.2026 (пакет 10.12, В6): двете числа за печалбата — с името си. WMG 10.12: „EPS +63% г/г“ тук и „EPS от отчета +8% г/г — под 25%“ в нивото — +63% е
    # earningsQuarterlyGrowth на Yahoo (нетната печалба на тримесечието г/г), +8% — EPS от отчета (по него е нивото CANSLIM, setup_rules.canslim_tier).
    rep = (((c.get("earnings") or {}).get("eps_report_yoy")) or {}).get("pct")
    fund = ([f"{rep:+.0f}% EPS от отчета (по него е нивото CANSLIM)"] if isinstance(rep, (int, float)) else []) \
        + ([f"{c['eps_growth_yoy']:+.0f}% тримесечна печалба (Yahoo)"] if isinstance(c.get("eps_growth_yoy"), (int, float)) else []) \
        + ([f"приходи {c['revenue_growth_yoy']:+.0f}% г/г"] if isinstance(c.get("revenue_growth_yoy"), (int, float)) else [])
    if fund:
        parts.append(", ".join(fund))
    etf = sector_layer.sector_etf(c)                                              # 19.12.2026 (пакет 19.12, А3): същият сектор като в секторната карта (до 19.12 — по Yahoo)
    if etf:
        name = config.SECTOR_ETFS.get(etf, etf)
        parts.append(f"{name} — водещ сектор ({etf})" if c.get("macro_tailwind") else f"{name} ({etf})")
    hi = c.get("pct_below_52w_high")
    if isinstance(hi, (int, float)):
        parts.append(f"{hi:.1f}% под 52-седм. връх")
    return " · ".join(parts)


env.globals["why_here"] = why_here


def also_text(n: dict | None) -> str | None:
    """
    17.12.2026 (пакет 17.12, Д8): „+N издателя (…)“ — другите ИЗДАТЕЛИ на същата история, не броят заглавия. До 17.12 „+4 източника“ за FT + Reuters, AP, CNBC, CNBC
    (10.12; 26 от 45 реда с „+N“ 10–17.12 броят заглавия или повтарят издателя на основното). Различните фийдове на един издател (FT World / Financial Times) — един. Чиста функция.
    """
    al = (n or {}).get("also")
    if not isinstance(al, list) or not al:
        return None
    from src import top_themes
    main = top_themes.publisher((n or {}).get("source"))
    pubs = list(dict.fromkeys(top_themes.publisher(a.get("source")) for a in al if isinstance(a, dict)))
    others = [p for p in pubs if p != main]
    k = len(al)
    if not others:
        return f"+{k} {'заглавие' if k == 1 else 'заглавия'} от {main}"
    return (f"+{len(others)} {'издател' if len(others) == 1 else 'издателя'} ({', '.join(others)})"
            + (f" · {k} {'заглавие' if k == 1 else 'заглавия'}" if k != len(others) else ""))


env.globals["also_text"] = also_text
from src import watch_monitor as _watch_monitor                       # 17.12.2026 (watch-1712): чуждите в наблюдаваните — валутата и сесията
env.globals["money_local"] = _watch_monitor.money_local
env.globals["watch_session_label"] = _watch_monitor.session_label
from src import econ_actuals as _econ_actuals                            # 04.12.2026 (Б8): числата на данните в карето в 15:05
env.globals["econ_today_line"] = _econ_actuals.line
env.globals["econ_earlier_line"] = _econ_actuals.earlier_line           # 24.12.2026 (dates-2912, т. 3): излязлото преди днес
env.globals["econ_later_line"] = _econ_actuals.later_line
env.globals["econ_sources_note"] = _econ_actuals.sources_note         # 24.12.2026 (dates-2912, т. 5): истинският източник на всяко число
env.globals["econ_upcoming_line"] = _econ_actuals.upcoming_line
env.globals["econ_fed_past_line"] = _econ_actuals.fed_past_line                     # 10.12.2026 (пакет 10.12, А4)
env.globals["qm_position"] = lambda c: qm_position(c)                 # 04.12.2026 (Б6): QM карта в позиция
env.globals["qm_position_note"] = lambda p: qm_position_note(p)


def offering_lines(brief: dict) -> list[str]:
    """16.11.2026 (т. 13): „KDP — ⚠ емисия на акции — 424B5 от 16.11: …“ за тикърите с емисия, които нямат карта (книгите, наблюдаваните). Чиста функция."""
    ow = brief.get("offering_warnings") or {}
    cards = {c.get("ticker") for k in ("action", "watchlist", "qm_breakout", "glb_candidates") for c in (brief.get(k) or []) if isinstance(c, dict)}
    return [f"{t} — {txt}" for t, txt in sorted(ow.items()) if t not in cards]


def _week_calendar_ctx(wc: dict | None, today=None) -> dict | None:
    """16.11.2026 (т. 8): календарът на седмицата за шаблона и имейла — дните с готовите редове (econ_calendar.day_lines). Стар бриф без полето → None."""
    if not isinstance(wc, dict):
        return None
    try:
        from src import econ_calendar
        days = [{"date": d["date"], "weekday": d["weekday"], "lines": econ_calendar.day_lines(d)} for d in wc.get("days") or []]
        dropped = econ_calendar.dropped_lines(wc)                              # 04.12.2026 (А9): изчезналите отчети, които по Yahoo вече са минали
        unconf = econ_calendar.unconfirmed_lines(wc)                           # 17.12.2026 (Д6): дата-запълнител (BHP)
    except Exception as e:
        print(f"[render] календарът на седмицата: {type(e).__name__}: {e}")
        days, dropped, unconf = [], [], []
    try:                                                                       # 24.12.2026 (dates-2912): официалната дата — преместените, несверените, графикът на BLS
        from src import release_dates
        official = release_dates.audit_lines(wc, today)
    except Exception as e:
        print(f"[render] официалните дати: {type(e).__name__}: {e}")
        official = []
    return {"ok": wc.get("ok"), "source": wc.get("source"), "errors": wc.get("errors") or [], "weights_note": wc.get("weights_note"), "days": days, "cap_min_bn": wc.get("cap_min_bn"),
            "dropped": dropped, "unconfirmed": unconf, "official": official}


def _put_call_line(brief: dict) -> str | None:
    """16.11.2026 (пакет 16.11, т. 2): изречението за Put/Call под разказа — от кода (thermometer.put_call_sentence). Graceful: провал → None."""
    try:
        from src import thermometer
        ind = next((i for i in (brief.get("thermometer") or {}).get("indicators") or [] if str(i.get("name", "")).startswith("Put/Call")), None)
        return thermometer.put_call_sentence(ind)
    except Exception:
        return None


def _paragraphs(text: str) -> list[str]:
    """29.10.2026: абзаците на макро разказа — разделени с празен ред (същото като ai_brief.paragraphs; тук без зависимост от ai_brief)."""
    return [x.strip() for x in re.split(r"\n\s*\n", text or "") if x.strip()]


def _e(x) -> str:
    """HTML escape на външен/AI текст за имейла (f-string HTML, където Jinja autoescape не важи)."""
    return _html.escape("" if x is None else str(x), quote=True)






def form4_line(cards: dict | None, positions: dict | None, watched: dict | None = None) -> str | None:
    """
    21.10.2026 (етап 4, ритъм на данните): видим ред за Form 4 и при нула покупки — „Form 4: проверени N тикъра от картите и M позиции — X покупки ≥ $100 000 от ключови лица
    за 30 дни“. Провал → „проверката не мина днес (…) — нулата не значи, че няма покупки“; непълно (ok_partial) → бележката в скоби. Без статуси → None.
    03.11.2026 (поправки след брифа, т. 6): и наблюдаваните тикъри — „… и K наблюдавани“ (същата проверка, insider_buying.insider_for).
    """
    from src import insider_buying
    parts, found, bad = [], 0, []
    for st, what in ((cards, "от картите"), (positions, "позиции"), (watched, "наблюдавани")):
        st = st or {}
        if not st or (st.get("kind") != "failed" and not st.get("requested")):   # няма тикъри за проверка (реално 06–08.10: без карти) — без част в реда
            continue
        if st.get("kind") == "failed":
            bad.append(f"{what}: {st.get('note') or 'тегленето не мина'}")
            continue
        parts.append(f"{st.get('requested', 0)} {'тикъра ' + what if what == 'от картите' else what}")
        found += int(st.get("found") or 0)
        if st.get("kind") == "ok_partial" and st.get("note"):
            bad.append(f"{what}, непълно: {st['note']}")
    if not parts and not bad:
        return None
    word = "покупка" if found == 1 else "покупки"
    head = (f"Form 4: проверени {' и '.join(parts)} — {found} {word} ≥ ${config.INSIDER_MIN_VALUE:,.0f} от ключови лица (officers / клъстер) за {insider_buying._LOOKBACK_DAYS} дни"
            .replace(",", " ") if parts else "Form 4: проверката не мина днес")
    if found:
        where = [w for st, w in ((cards, "на картите"), (positions, "на позициите")) if int((st or {}).get("found") or 0)]
        tf = (watched or {}).get("tickers_found") or []
        where += [f"на наблюдаваните ({', '.join(tf)})"] if tf else (["на наблюдаваните"] if int((watched or {}).get("found") or 0) else [])
        head += " — маркерът INS✓ " + " и ".join(where or ["на картите"])
    if bad:
        head += " (" + "; ".join(bad) + (" — нулата не значи, че няма покупки" if not parts or any("непълно" not in b for b in bad) else "") + ")"
    return head


# 03.11.2026 (разходката, т. 17): cot_quote (цитатът на модела в COT cross тезата) — махнат заедно с тезите


def _publish_history(brief: dict) -> None:
    """
    GitHub Pages сервира от /docs, затова data/ в root-а НЕ е достъпен по HTTP.
    Огледалваме дневния пакет в docs/data/<date>.json (за програмен достъп) и
    поддържаме docs/data/index.json манифест с наличните дати. Манифестът се
    гради от docs/archive/*.html — точно файловете, които календарът отваря
    (Секция 3.5), така че всеки архивиран ден е избираем, не само от-v2-нататък.
    """
    import json, re
    hist_dir = config.DOCS_DIR / "data"
    hist_dir.mkdir(parents=True, exist_ok=True)
    date = brief["date"]
    (hist_dir / f"{date}.json").write_text(
        json.dumps(brief, ensure_ascii=False, default=str), encoding="utf-8")

    archive = config.DOCS_DIR / "archive"
    dates = set()
    if archive.exists():
        for f in archive.glob("*.html"):
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}", f.stem):
                dates.add(f.stem)
    dates.add(date)
    (hist_dir / "index.json").write_text(
        json.dumps(sorted(dates), ensure_ascii=False), encoding="utf-8")


def _dm(iso) -> str:
    iso = str(iso or "")
    return f"{iso[8:10]}.{iso[5:7]}" if len(iso) >= 10 and iso[4] == "-" else iso


_WD = ["пн", "вт", "ср", "чт", "пт", "сб", "нд"]


def _utc_short(iso: str | None) -> str | None:
    """"2026-10-30T08:46Z" / "...+00:00" → "пт 30.10 08:46" (UTC). Лош вход → None."""
    try:
        t = dt.datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except Exception:
        return None
    return f"{_WD[t.weekday()]} {t:%d.%m %H:%M}"


def news_window_hours(nw: dict | None, key: str = "hours", default: int = 24) -> int:
    """02.11.2026 (т. 4): часовете в заглавието на раздела („последните 72ч“) — закръглени; стар бриф без прозорец → default (24). Чиста функция."""
    try:
        return int(round(float((nw or {}).get(key))))
    except Exception:
        return default


def crypto_window_note(nw: dict | None, pool_sources: dict | None) -> str | None:
    """
    04.11.2026 (четвърти преглед, С5): бележката под крипто новините — както news_window_note: само фийдовете, които не стигат до началото на крипто прозореца (най-старото заглавие
    в пула по-късно от началото с над config.NEWS_REACH_TOLERANCE_MIN минути) или нямат нито едно заглавие. Началото = началото на прозореца на новините + (часовете на новините −
    часовете на крипто). РЕАЛНО 03.11: прозорец 30 ч от 02.11 00:30 UTC; Cointelegraph (28 заглавия) — до 02.11 01:51, CoinDesk (25) — до 05:18; заглавието казваше „последните 30ч“
    без уговорка. Без прозорец / без pool_sources (стар бриф) → None. Чиста функция.
    """
    nw = nw or {}
    try:
        since = dt.datetime.fromisoformat(str(nw["since"]).replace("Z", "+00:00"))
        hours, c_hours = float(nw["hours"]), float(nw.get("crypto_hours") or nw["hours"])
    except Exception:
        return None
    if not pool_sources:
        return None
    start = since + dt.timedelta(hours=hours - c_hours)
    tol = dt.timedelta(minutes=config.NEWS_REACH_TOLERANCE_MIN)
    short = []
    for name, v in pool_sources.items():
        if not (v or {}).get("count"):
            short.append(f"{name} — без заглавия в прозореца")
            continue
        old = (v or {}).get("oldest")
        try:
            t = dt.datetime.fromisoformat(str(old).replace("Z", "+00:00"))
        except Exception:
            short.append(f"{name} — заглавията са без дата")
            continue
        if t - start > tol:
            short.append(f"{name} — до {_utc_short(old)} ({v['count']} заглавия)")
    if not short:
        return None
    return (f"Прозорец: {news_window_hours({'hours': c_hours})} ч (от {_utc_short(start.isoformat())} UTC). Не стигат до началото му: " + " · ".join(short)
            + " — фийдът държи само последните си заглавия; по-старото не е проверено.")


def news_window_note(nw: dict | None) -> str | None:
    """
    02.11.2026 (поправки след брифа, т. 4): бележката под новините. Всички източници стигат до началото на прозореца → само „Прозорец: 72 ч (от предишния бриф)“; иначе —
    и началото, и САМО източниците, които не стигат до него, с докъде стигат (най-старото заглавие в пула): по-късно от началото с над config.NEWS_REACH_TOLERANCE_MIN минути,
    или без нито едно заглавие в прозореца (източник от config.NEWS_RSS_FEEDS, който липсва в обхвата). До прегледа на 02.11 прагът беше 10% от прозореца (72 ч → 7.2 ч) и
    Reuters (най-старото — пт 08:46 при начало 06:30: денят на Google започва в полунощ тихоокеанско време — 07:00 UTC до 01.11, 08:00 UTC след това — и от заявката за деня
    влизат първите 50 от 100 заглавия) не беше отбелязан. Без прозорец (стар бриф) → None. Чиста функция.
    """
    nw = nw or {}
    start = _utc_short(nw.get("since"))
    if not start:
        return None
    try:
        since = dt.datetime.fromisoformat(str(nw["since"]).replace("Z", "+00:00"))
    except Exception:
        return None
    src = nw.get("sources") or {}
    tol = dt.timedelta(minutes=config.NEWS_REACH_TOLERANCE_MIN)
    short = []
    for name, v in src.items():
        old = _utc_short(v.get("oldest"))
        if not old:
            short.append(f"{name} — заглавията са без дата")
        elif dt.datetime.fromisoformat(str(v["oldest"]).replace("Z", "+00:00")) - since > tol:
            short.append(f"{name} — до {old}")
    short += [f"{name} — без заглавия в прозореца" for name in config.NEWS_RSS_FEEDS if name not in src]
    head = f"Прозорец: {news_window_hours(nw)} ч (от предишния бриф"
    if not short:
        return head + ")"
    return f"{head}, {start} UTC). Не стигат до началото му: " + " · ".join(short) + "."


def news_gap_note(nw: dict | None) -> str | None:
    """02.01.2027 (news-0201 т. 38): „Дупката в началото на прозореца — от карето в 15:05 (30.12): Reuters Business +27 (фийдът стига до 30.12 12:00 UTC) · …“ — одитът.
    Без попълване (стар бриф) → None. Чиста функция."""
    gf = (nw or {}).get("gap_fill") or {}
    if not gf:
        return None
    parts = []
    for src, v in gf.items():
        reach = _utc_short(v.get("reach"))
        parts.append(f"{src} +{v.get('n')} (" + (f"фийдът стига до {reach} UTC" if reach else "фийдът — без заглавия в прозореца") + ")")
    boxes = sorted({f"{v.get('box', '')[8:10]}.{v.get('box', '')[5:7]}" for v in gf.values() if v.get("box")})
    return (f"Дупката в началото на прозореца — попълнена от карето в 15:05 ({', '.join(boxes)}), без дубликатите: " + " · ".join(parts)
            + " — тези заглавия са без връзка (снимката пази само заглавието и часа).")


def news_sources_alert(nw: dict | None) -> str | None:
    """
    18.11.2026 (спешно, т. 1): празен или паднал източник на новините — видим червен ред, никога тихо. Всеки фийд от config.NEWS_RSS_FEEDS с 0 заглавия в прозореца
    („fetched“ от gather_raw, иначе обхватът „sources“), с грешката (HTTP ≠ 200, изключение), ако има. Всички с заглавия / стар бриф без „fetched“ и „sources“ → None. Чиста функция.
    """
    nw = nw or {}
    fetched, reach = nw.get("fetched"), nw.get("sources")
    if fetched is None and reach is None:
        return None
    errs = {d.get("source"): d.get("error") for d in nw.get("dead") or [] if isinstance(d, dict)}
    bad = []
    for name in config.NEWS_RSS_FEEDS:
        n = (fetched or {}).get(name) if fetched is not None else ((reach or {}).get(name) or {}).get("count", 0)
        if not n:
            bad.append(f"{name} — 0 заглавия" + (f" ({errs[name]})" if errs.get(name) else " в прозореца"))
    return ("⚠ Източници без заглавия днес: " + " · ".join(bad) + " — подборът е без тях; празното НЕ значи, че няма новини.") if bad else None


def news_pool_note(nw: dict | None, diag: dict | None) -> str | None:
    """
    18.11.2026 (спешно, т. 1): колко заглавия стигнаха до подбора по източник (таванът реже след редуването) и колко от избраните паднаха при проверките на кода и защо.
    Реално, 18.11: 100 от 139 (Reuters 50 върнати), моделът избра 8, показани 6 — 2 паднаха („индексът не съвпада със заглавието“: апострофите, сред тях Nvidia).
    Без „to_model“ (стар бриф) → None. Чиста функция.
    """
    nw, diag = nw or {}, diag or {}
    to, fetched = nw.get("to_model"), nw.get("fetched") or {}
    if not to:
        return None
    # 27.11.2026 (уикенд пакет, т. 4): знаменателят — всичко от източника в прозореца (основният фийд + заявките по дни + приоритетните; nw["sources"]), не само основният фийд —
    # на 27.11 „Reuters Business 79 от 51, AP Business 77 от 50“ (51 / 50 — само фийдът; в прозореца — 102 / 101 със заявките за 25–26.11)
    reach = {k: (v or {}).get("count") for k, v in (nw.get("sources") or {}).items()}
    with_front = nw.get("pool_front") or (nw.get("pool_total") or 0) > sum(v or 0 for v in reach.values())       # брифовете до 17.12 броят само основните фийдове
    front = {k: v for k, v in (nw.get("front") or {}).items() if isinstance(v, int)} if with_front else {}      # 19.12.2026 (пакет 19.12, Б7): pool_total брои и първата страница — и сборът по източници
    fetched = {k: max(reach.get(k) or 0, fetched.get(k) or 0, front.get(k) or 0, to.get(k) or 0) for k in set(fetched) | set(reach) | set(front) | set(to)} if (fetched or reach) else fetched
    parts = [f"{k} {v}" + (f" от {fetched[k]}" if fetched.get(k) and fetched[k] != v else "") for k, v in to.items()] \
        + [f"{k} 0 от {n}" for k, n in fetched.items() if n and k not in to]
    total = nw.get('pool_total', sum(to.values()))
    out = f"Към подбора: {nw.get('pool_used', sum(to.values()))} от {total} заглавия без дубликати ({', '.join(parts)})"
    by_src = sum(max(fetched.get(k) or 0, to.get(k) or 0) for k in set(fetched) | set(to))                # 17.12.2026 (пакет 17.12, Г5): „300 от 337“ при сбор 341 — повторените между източниците
    if isinstance(total, int) and by_src > total:
        out += f"; по източници {by_src} — {by_src - total} са едно и също заглавие в два фийда"
    pr = nw.get("priority") or {}
    if pr.get("in_pool"):                                                       # 18.11.2026 (поправка): заглавията за нашите тикъри — първи
        tk = pr.get("tickers") or []
        out += (f"; първи — {pr['in_pool']} за нашите тикъри и компании ({', '.join(tk[:8])}{' …' if len(tk) > 8 else ''})"
                + (f", от тях {pr['beyond_limit']} след тавана на източника" if pr.get("beyond_limit") else ""))
    main_drops = [d for d in diag.get("dropped") or [] if isinstance(d, dict) and (d.get("pool_title") or d.get("reason") in ("няма валиден индекс в пула", "празно why", "ехото е по-кратко от 3 думи"))]
    if diag.get("returned") is not None:
        out += f"; подборът избра {diag['returned']}, показани {diag.get('kept', 0)}"
        if main_drops:
            why = sorted({d["reason"] for d in main_drops})
            out += f" — {len(main_drops)} паднаха при проверката на кода ({'; '.join(why)})"
    fo = diag.get("forced") or {}
    if fo:                                                                      # 04.12.2026 (пакет 30.11–04.12, А4): темите и нашите тикъри — винаги сред показаните
        out += "; кодът добави " + ", ".join(f"{v} за {'темите на деня' if k == 'theme' else 'компаниите от кошниците (до ' + str(config.NEWS_BASKET_FORCE_MAX) + ')' if k == 'basket' else 'насрочените събития от календара' if k == 'calendar' else 'нашите тикъри'}"
                                             for k, v in fo.items()) + " (моделът ги пропусна)"
    if diag.get("scheduled_missing"):                                           # 02.01.2027 (т. 40): насрочено събитие без заглавие в пула
        out += "; насрочено събитие без заглавие в пула: " + ", ".join(diag["scheduled_missing"])
    if diag.get("forced_left"):
        out += f"; без място (таванът {config.NEWS_FORCE_MAX}): {', '.join(diag['forced_left'])}"
    return out + "."


def news_path_note(diag: dict | None) -> dict | None:
    """
    23.11.2026 (пакет 23.11, т. 1): кой път на подбора е ползван — {"text", "level"}; стар бриф (без "path") → None. Към текста — опитите (пул, резултат). Чиста функция.
    """
    d = diag or {}
    path = d.get("path")
    if path not in ("ai", "ai_retry", "code"):
        return None
    from src.data_warnings import NEWS_PATH_TEXT
    txt = NEWS_PATH_TEXT[path]
    tries = [f"{a.get('pool')} заглавия — {'отрязан отговор' if a.get('result') == 'TruncatedResponse' else ('ok' if a.get('result') == 'ok' else a.get('result'))}"
             for a in d.get("attempts") or []]
    if path != "ai" and tries:
        txt = txt[:-1] + f" (опити: {'; '.join(tries)})."
    pb = d.get("picked_by") or {}
    if path == "code" and pb:
        txt = txt[:-1] + " · " + ", ".join(f"{ {'theme': 'теми', 'ours': 'нашите тикъри', 'front': 'първа страница'}[k] } {v}" for k, v in pb.items()) + "."
    return {"text": txt, "level": "muted" if path == "ai" else "warn"}


def overnight_ctx(o: dict | None) -> dict | None:
    """
    18.11.2026 (спешно, т. 2): блокът „Нощта“ за шаблона и имейла — компаниите с „ТИКЪР · Име“ (names.display_name) и готовите редове; пазарът — един ред. Без блок / стар
    бриф → None. Чиста функция.
    """
    if not isinstance(o, dict) or not o.get("session"):
        return None
    comp = [{**c, "label": c.get("ticker", "") + (f" · {names.display_name(c['name'], 28)}" if c.get("name") else "")} for c in o.get("companies") or []]
    s = o["session"]
    return {"session": s, "day": f"{s[8:10]}.{s[5:7]}", "companies": comp, "market": " · ".join(m.get("text", "") for m in o.get("market") or []),
            "notes": o.get("notes") or [], "source": o.get("source")}


def group_moves_ctx(brief: dict | None) -> dict | None:
    """
    04.12.2026 (пакет 30.11–04.12, А1а): редът „Движение на деня“ най-горе — премаркетът от карето в 15:05 (brief["preopen"]["group_moves"]) и предишната сесия от сутрешния
    бриф (brief["group_moves"]); под всеки — заглавията от пазарния пул с часа (UTC). Без движение / стар бриф → None. Чиста функция.
    """
    blocks = [((brief or {}).get("preopen") or {}).get("group_moves"), *((brief or {}).get("group_moves_missed") or []), (brief or {}).get("group_moves")]   # 23.12.2026 (А6)
    rows, rules = [], []
    from src import group_moves as _gm
    for b in blocks:
        if not isinstance(b, dict):
            continue
        if b.get("kind") != "missed":                                             # пропуснатата сесия — по правилото на сесията (същият ред)
            rules.append(("премаркетът в 09:05 Ню Йорк" if b.get("kind") == "pm" else "предишната сесия") + ": " + (b.get("rule") or ""))
        if not b.get("rows"):                                                     # 10.12.2026 (пакет 10.12, А2): правилото е минало, група няма — ред, не тишина
            rows.append({"text": _gm.none_text(b), "headlines": [], "sign": 0, "none": True})
            continue
        for r in b["rows"]:
            hs = []
            for h in r.get("headlines") or []:
                p = h.get("published") or ""
                hs.append({"title": h.get("title"), "source": h.get("source"), "when": f"{p[8:10]}.{p[5:7]} {p[11:16]} UTC" if len(p) >= 16 else "",
                           "by": h.get("by")})                                               # 22.12.2026 (Д1): „по темата“
            rows.append({"text": r.get("text"), "headlines": hs, "sign": r.get("sign")})
    return {"rows": rows, "rules": rules, "all_none": all(r.get("none") for r in rows)} if rows else None


def new_name_tick(x: dict) -> str:
    """
    02.01.2027 (news-0201, т. 7): скобата след „Ново име в темата“ — от общия модул (кошницата, SEC, Yahoo и чуждите борси): „1236.HK“; „без тикър“ — само за компания, която
    не се търгува (установено); „тикър: не е намерен“ — неясно; непроверено днес — „тикър: не се провери“. Стар бриф (без "companies") — както до 02.01. Чиста функция.
    """
    cs = x.get("companies")
    if not isinstance(cs, list):
        return x.get("ticker") or "без тикър"
    from src import company_tickers as _ct
    t = _ct.tick(cs[0]) if cs else None
    return t or x.get("ticker") or "тикър: не се провери"


def robotics_ctx(brief: dict | None) -> dict | None:
    """
    19.12.2026 (пакет 19.12, Д5 / Д6): блокът „Тема: Роботика“ — разгърнат само когато има нещо (тема в новините, групово движение, ново име, тикър от кошницата в
    скенерите); иначе един ред. Паднали новини / фонд — казва се. Ръчно наблюдаваните не се дублират (Д7). tags — {тикър: произход} за белега на картите.
    Стар бриф (без полето) → None. Чиста функция.
    """
    if "robotics" not in (brief or {}):
        return None
    r = brief.get("robotics")
    if not r:
        return {"open": False, "line": "Роботика: не се провери днес", "tags": {}, "warn": True}
    dm = lambda s: f"{str(s)[8:10]}.{str(s)[5:7]}" if len(str(s or "")) >= 10 else "?"
    src = {m["ticker"]: m for m in r.get("members") or [] if m.get("ticker")}
    src.update({m["yahoo"]: m for m in r.get("members") or [] if m.get("yahoo") and not m.get("ticker")})        # 22.12.2026 (В2): 6324.T и др. — като наблюдаваните
    tags = {t: "Тема „Роботика“ — в кошницата от " + ", ".join(m.get("src") or []) for t, m in src.items()}
    watched = {w.get("ticker") for w in brief.get("watch") or []}
    seen = {str(n.get("headline") or n.get("title") or "").lower() for w in brief.get("watch") or [] for n in w.get("news") or [] if isinstance(n, dict)}
    places = {"CANSLIM": list(brief.get("action") or []) + list(brief.get("watchlist") or []), "Kullamägi": brief.get("qm_breakout") or [], "GLB": brief.get("glb_candidates") or [],
              "EP": (brief.get("qm_ep") or {}).get("rows") or []}
    where: dict = {}
    for k, cards in places.items():
        for c in cards:
            t = c.get("ticker")
            if t in src and t not in watched and k not in where.setdefault(t, []):
                where[t].append(k)
    news, funds = r.get("news") or {}, (r.get("basket") or {}).get("funds") or {}
    when = lambda p: f"{p[8:10]}.{p[5:7]} {p[11:16]} UTC" if len(p or "") >= 16 else ""
    stories = [{**s, "when": when(s.get("published"))} for s in news.get("stories") or [] if str(s.get("headline") or "").lower() not in seen]
    shown = {str(s.get("headline") or "").lower() for s in stories} | seen
    from src import news_quality as _nq
    nqv = _nq.view(news)                                                           # fixes-2812 (т. 4): качество, не бройка — движението до реда, отхвърлените в одита
    vis = [n for n in nqv["rows"] if str(n.get("headline") or "").lower() not in seen]                    # 22.12.2026 (В1): видимият списък, както при крипто
    moves = [m for m in (((brief.get("preopen") or {}).get("robotics_move")), r.get("move")) if m and m.get("text")]
    new = [{**x, "tick_txt": new_name_tick(x)} for x in r.get("new_names") or [] if x.get("ticker") not in watched]
    hits = [{"ticker": t, "name": src[t].get("name"), "where": " и ".join(w), "src": ", ".join(src[t].get("src") or [])} for t, w in where.items()]
    notes = [f"съставът на {f} не се изтегли ({d['error']})" + (f" — ползва се от {dm(d.get('as_of'))}" if d.get("as_of") else "") for f, d in funds.items() if d.get("error")]
    errs = news.get("errors") or {}
    if errs:
        notes.append(("новините не се изтеглиха" if not news.get("ok") else "част от новините не се изтеглиха") + " (" + "; ".join(f"{k}: {v}" for k, v in errs.items()) + ")")
    if r.get("history_missing"):
        notes.append("новите имена — без заглавията за " + ", ".join(dm(d) for d in r["history_missing"]))
    if (r.get("move") or {}).get("unchecked"):                                     # 23.12.2026 вечерта (gap-2312)
        notes.append(f"движението на кошницата не е проверено — {r['move']['unchecked']}")
    elif (r.get("move") or {}).get("n") == 0 or ("move" in r and r["move"] is None):
        notes.append("движението на кошницата не се провери — няма цени")
    b = r.get("basket") or {}
    asof = ", ".join(f"{f} {dm(d.get('as_of'))}" for f, d in funds.items() if d.get("as_of"))
    quiet = ("Роботика: нищо ново" + (" — няма съществени новини" if nqv["none"] else "")) if news.get("ok", True) else "Роботика: новините не се изтеглиха; в скенерите и цените — нищо"
    # fixes-2812-б (т. 1): главната — до ROBOTICS_MAIN_ROWS реда: историите в новините първи, после списъкът; останалото — в одита (имейлът — като главната)
    from src import robotics as _rb
    m_st, m_list = _rb.main_split(stories, vis)                                    # 24.12.2026: едно правило с паметта в robotics.build
    return {"open": bool(stories or moves or new or hits or vis), "list": vis, "list_pool": news.get("list_pool"), "line": quiet + (f" · ⚠ {'; '.join(notes)}" if notes else ""), "warn": bool(notes), "stories": stories,
            "main_stories": m_st, "main_list": m_list, "main_more": (len(stories) - len(m_st)) + (len(vis) - len(m_list)),
            "quality": nqv["quality"], "rejected": nqv["rejected"], "none_line": nqv["none"], "none_audit": nqv["none_audit"],
            "rules_news": _nq.rules_text(config.ROBOTICS_LIST_MAX, config.ROBOTICS_MAIN_ROWS) if nqv["quality"] else "",
            "moves": [m["text"].replace("Движение на деня: ", "").replace("Движение на предишната сесия: ", "") for m in moves], "new": new, "hits": hits, "notes": notes, "tags": tags,
            "basket": f"Кошница: {b.get('n', 0)} дружества, {b.get('n_us', 0)} от тях търгувани в САЩ" + (f", {b['n_yahoo']} — на чужди борси, с тикъра в Yahoo" if b.get("n_yahoo") else "")
                      + f" ({asof or 'съставът още не е изтеглен'}), без NVDA и TSLA; само акции; опреснена {dm(b.get('updated'))}"          # 22.12.2026 (В2)
                      + (f"; груповото движение — с {r['move']['n_foreign']} чужди по последната им местна сесия" if (r.get("move") or {}).get("n_foreign") else "")   # В3
                      + (f"; без (по размер): {', '.join(r['move']['cut'])}" if (r.get("move") or {}).get("cut") else ""),                                         # В4
            "members": [{**m, "watched": (m.get("ticker") or m.get("yahoo")) in watched} for m in r.get("members") or []], "name_rule": f"≥ {config.ROBOTICS_NAME_MIN} заглавия за {config.ROBOTICS_NAME_DAYS} дни, ≥ {config.ROBOTICS_NAME_PUBLISHERS} издателя, "
                                                           f"≥ {config.ROBOTICS_NAME_MIN_DAYS} различни дни"}


def _robotics_email(brief: dict) -> str:
    """В имейла — само когато има нещо (Д6: без излишен ред)."""
    c = robotics_ctx(brief)
    if not c or not c["open"]:
        return ""
    ln = lambda s: f'<div style="margin:3px 0">{s}</div>'
    top = str(((brief.get("robotics") or {}).get("move") or {}).get("text") or "").replace("Движение на предишната сесия: ", "")   # 22.12.2026 (Б3): вече е най-горе
    body = "".join(ln(_e(m)) for m in c["moves"] if m != top)
    body += "".join(ln(f'„{_e(s["headline"])}“ <span style="color:#6b7280">({_e(s.get("source") or "")} · {s["n_publishers"]} издателя'
                       + (f' · {_e(companies_text(s))}' if companies_text(s) else "") + ')</span>') for s in c["main_stories"] if "also" not in s)   # fixes-2812-б: като главната; т. 35 — тикърите
    for s in [s for s in c["main_stories"] if "also" in s]:                        # 02.01.2027 (news-0201 т. 6): историята — като новините по-долу, с превода и „+N издателя“
        lk = s.get("link") or ""
        head = f'<a href="{_e(lk)}" style="color:#111827">{_e(s["headline"])}</a>' if lk.startswith("https://") else _e(s["headline"])
        plus = f' <span style="color:#6b7280;font-size:12px">· +{len(s["also"])} {"издател" if len(s["also"]) == 1 else "издателя"}</span>' if s["also"] else ""
        body += f'<div style="margin:6px 0 2px">{head}{plus}</div>' + news_meta_email(s)
    if c["new"]:
        body += ln("Ново име в темата: " + "; ".join(_e(f"{x['name']} ({x['tick_txt']})") for x in c["new"]))
    if c["hits"]:
        body += ln("В скенерите: " + "; ".join(_e(f"{h['ticker']} · {h['name']} — {h['where']}") for h in c["hits"]))
    for n in c.get("main_list") or []:                                              # 22.12.2026 (В1): новините — по една на ред, с превода; fixes-2812-б: до 5, като главната
        lk = n.get("link") or ""
        head = f'<a href="{_e(lk)}" style="color:#111827">{_e(n["headline"])}</a>' if lk.startswith("https://") else _e(n["headline"])
        body += f'<div style="margin:6px 0 2px">{head}</div>' + news_meta_email(n)
    if not body:                                                                    # 22.12.2026 (Б3): само движението — то е най-горе в имейла
        return ""
    if c["notes"]:
        body += f'<div style="color:#b45309;font-size:11px">⚠ {_e("; ".join(c["notes"]))}</div>'
    return (f'<tr><td style="padding:12px 28px;border-bottom:1px solid #e5e7eb;font-size:13px;color:#111827"><div style="font-weight:bold;margin-bottom:4px">Тема: Роботика</div>{body}</td></tr>')


def _subject_tick(e: dict) -> str | None:
    """т. 35: събитие без тикър в САЩ — скобата на подлога от общия модул („950210.KS“, „без тикър“, „тикър: не е намерен“); None — няма запис за подлога. Чиста функция."""
    if e.get("ticker") or not isinstance(e.get("companies"), list):
        return None
    from src import company_tickers as _ct
    nm = _ct.tokens(e.get("name"))
    c = next((c for c in e["companies"] if nm and (_ct.tokens(c.get("name")) == nm or _ct.name_match(e.get("name") or "", c.get("name") or ""))), None)
    return _ct.tick(c) if c else None


def biotech_ctx(brief: dict | None) -> dict | None:
    """
    23.12.2026 (пакет 28.12, В6): блокът „Тема: Биотехнологии“ — първо събитията (по стълбата, с движението до името и белега „ИИ“), после до BIOTECH_LIST_MAX новини
    с превода; съставът и изключените — свити; нищо → „Биотехнологии: нищо ново“. Заглавията на наблюдаваните не се повтарят (с „Значими новини“ и „Роботика“ —
    вече в biotech.build). tags — {тикър: произход} за белега „Биотех“ на картите. Стар бриф (без полето) → None. Чиста функция.
    """
    if "biotech" not in (brief or {}):
        return None
    r = brief.get("biotech")
    if not r:
        return {"open": False, "line": "Биотехнологии: не се провери днес", "tags": {}, "warn": True}
    dm = lambda s: f"{str(s)[8:10]}.{str(s)[5:7]}" if len(str(s or "")) >= 10 else "?"
    pct = lambda v: "0.0%" if abs(v) < 0.05 else (f"{v:+.0f}%" if abs(v) >= 9.5 else f"{v:+.1f}%").replace("-", "−")
    from src import biotech as _bt
    members = {m["ticker"]: m for m in r.get("members") or [] if m.get("ticker")}
    tags = {t: "Тема „Биотехнологии“ — в кошницата от " + ", ".join(m.get("src") or []) for t, m in members.items()}
    watched = {w.get("ticker") for w in brief.get("watch") or []}
    seen = {str(n.get("headline") or n.get("title") or "").lower() for w in brief.get("watch") or [] for n in w.get("news") or [] if isinstance(n, dict)}
    pm = ((brief.get("preopen") or {}).get("biotech_pm") or {})                      # премаркетът в 09:05 Ню Йорк (карето в 15:05) — до името
    names = brief.get("names") or {}
    evs = []
    for e in r.get("events") or []:
        if str(e.get("headline") or "").lower() in seen:
            continue
        mv, p = e.get("move") or {}, pm.get(e.get("ticker")) or {}
        lab = str(e.get("text") or "")
        evs.append({**e, "label": lab[:1].upper() + lab[1:], "name": names.get(e.get("ticker")) or _bt.nice_name(e.get("name"))   # fixes-2812 (т. 7): „CMPS (CMPS)“ → името от кошницата
                    or (members.get(e.get("ticker")) or {}).get("name") or e.get("ticker"),
                    "move_txt": f"{pct(mv['pct'])} ({dm(mv.get('date'))})" if isinstance(mv.get("pct"), (int, float)) else
                                (("ходът — няма сесия след новината в данните" + (f" (последната — {dm(e['move_seen'])})" if e.get("move_seen") else ""))
                                 if e.get("ticker") and e.get("move_before") else ""),   # fixes-2812 (т. 7): едно правило, видимо; „в данните“ — и при застоял ден (MRNA, 24.12)
                    "first_txt": (f"първо заглавие {dm(e['first_published'])} {e['first_published'][11:16]} UTC"
                                  if e.get("first_published") and str(e.get("first_published"))[:16] != str(e.get("published") or "")[:16] else ""),
                    "pm_txt": f"премаркет {pct(p['pct'])} ({dm(p.get('date'))})" if isinstance(p.get("pct"), (int, float)) else "",
                    "partners_txt": ("с " + ", ".join(e["partners"][:2])) if e.get("partners") else "", "n_more": max(0, len(e.get("publishers") or []) - 1),
                    "no_us_txt": "без тикър в САЩ" if not e.get("ticker") else "",           # 28.12-б (т. 6): Zealand, Camurus — като при роботиката
                    "subj_tick": _subject_tick(e),                                   # 02.01.2027 (т. 35): тикърът на подлога на която и борса да е (950210.KS, ZEAL.CO)
                    "repeat_txt": f"вече показано като новина на {dm(e['repeat'])} — само в одита" if e.get("repeat") else    # fixes-2812-v (т. 3)
                                  f"вече показано на {dm(e['repeat_ev'])} — само в одита" if e.get("repeat_ev") else           # 02.01.2027 (т. 4): Viatris 24.12 → 28.12
                                  f"{e['fda_old'].get('why')} — само в одита" if (e.get("fda_old") or {}).get("why") else       # 02.01.2027 (т. 4): openFDA
                                  f"сума под ${config.NEWS_QUALITY_SMALL_USD / 1e6:.0f} млн ({e['small']}) без ход ≥ {config.NEWS_QUALITY_MOVE_PCT:g}% след новината — само в одита"
                                  if e.get("small") else ""})                      # 24.12.2026 (след fixes-2812-v, т. 3)
        if e.get("ticker"):
            tags.setdefault(e["ticker"], f"Тема „Биотехнологии“ — {e.get('text')} ({dm(e.get('published'))})")
    places = {"CANSLIM": list(brief.get("action") or []) + list(brief.get("watchlist") or []), "Kullamägi": brief.get("qm_breakout") or [], "GLB": brief.get("glb_candidates") or [],
              "EP": (brief.get("qm_ep") or {}).get("rows") or []}
    where: dict = {}
    for k, cards in places.items():
        for c in cards:
            t = c.get("ticker")
            if t in tags and t not in watched and k not in where.setdefault(t, []):
                where[t].append(k)
    news, funds = r.get("news") or {}, (r.get("basket") or {}).get("funds") or {}
    from src import news_quality as _nq
    nqv = _nq.view(news)                                                           # fixes-2812 (т. 4)
    vis = [n for n in nqv["rows"] if str(n.get("headline") or "").lower() not in seen]
    move = r.get("move") or {}
    moves = [m["text"].replace("Движение на деня: ", "").replace("Движение на предишната сесия: ", "") for m in [move] if m.get("text")]
    new = [x for x in r.get("new_names") or [] if x.get("ticker") not in watched]
    hits = [{"ticker": t, "name": (members.get(t) or {}).get("name") or names.get(t) or t, "where": " и ".join(w)} for t, w in where.items() if w]
    notes = [f"съставът на {f} не се изтегли ({d['error']})" + (f" — ползва се от {dm(d.get('as_of'))}" if d.get("as_of") else "") for f, d in funds.items() if d.get("error")]
    errs = news.get("errors") or {}
    if errs and not news.get("ok"):
        notes.append("новините не се изтеглиха (" + "; ".join(f"{k}: {v}" for k, v in list(errs.items())[:4]) + ")")
    elif errs:
        notes.append(f"част от новините не се изтеглиха ({len(errs)} заявки: " + "; ".join(f"{k}: {v}" for k, v in list(errs.items())[:3]) + (" …" if len(errs) > 3 else "") + ")")
    if (r.get("move") or {}).get("unchecked"):                                     # 28.12-б (т. 5): денят след дупка (gap-2312)
        notes.append(f"движението на кошницата не е проверено — {r['move']['unchecked']}")
    elif "move" in r and (r["move"] is None or (r.get("move") or {}).get("n") == 0):
        notes.append("движението на кошницата не се провери — няма цени")
    left = ((r.get("basket") or {}).get("profiles") or {}).get("left")
    if left:
        notes.append(f"профилът в Yahoo (индустрия, размер) не се провери за {left} имена — времето свърши; остават от последната проверка")
    b = r.get("basket") or {}
    asof = ", ".join(f"{f} {dm(d.get('as_of'))}" for f, d in funds.items() if d.get("as_of"))
    sk = r.get("skipped") or {}
    fda = [{**f, "when": f"{f['date'][8:10]}.{f['date'][5:7]}.{f['date'][:4]}"} for f in r.get("fda") or []]
    if r.get("crl_note"):
        notes.append(r["crl_note"])
    quiet = ("Биотехнологии: нищо ново" + (" — няма съществени новини" if nqv["none"] else "")) if news.get("ok", True) else "Биотехнологии: новините не се изтеглиха; в скенерите и цените — нищо"
    part = news.get("partial") or {}                                              # 24.12.2026 (rec-2412, т. 2): таванът на времето за заявките — само в одита
    partial = (f"новините — частично: {part['done']} от {part['total']} заявки (таванът от {part['budget_sec'] // 60} мин. за заявките свърши; показано е събраното дотук)"
               if part.get("total") else None)
    # 28.12-б (т. 9 / т. 3): главната — най-много BIOTECH_MAIN_ROWS реда (емисиите — най-много BIOTECH_MAIN_OFFERINGS); останалото — в одита
    # fixes-2812-v (т. 1): събитията и новините — заедно, по значимост (biotech.main_rank), не „събитията първи“
    m_rows = _bt.main_order(_bt.main_candidates(evs), vis)                        # fixes-2812-v (т. 3): събитие, показано като новина в предишен бриф — не на главната
    m_ev = [x["row"] for x in m_rows if x["type"] == "event"]
    m_list = [x["row"] for x in m_rows if x["type"] == "news"]
    m_more = (len(evs) - len(m_ev)) + (r.get("events_more") or 0) + (len(vis) - len(m_list))
    return {"open": bool(evs or moves or new or hits or vis or fda), "events": evs, "events_more": r.get("events_more") or 0, "list": vis, "moves": moves, "new": new, "hits": hits,
            "main_rows": m_rows, "main_events": m_ev, "main_list": m_list, "main_more": m_more,
            "quality": nqv["quality"], "rejected": nqv["rejected"], "none_line": nqv["none"], "none_audit": nqv["none_audit"],
            "fda": fda, "notes": notes, "warn": bool(notes), "tags": tags, "line": quiet + (f" · ⚠ {'; '.join(notes)}" if notes else ""), "partial": partial,
            "members": [{**m, "watched": m["ticker"] in watched} for m in members.values()], "excluded": r.get("excluded") or [],
            "basket": f"Кошница: {b.get('n', len(members))} дружества ({asof or 'съставът още не е изтеглен'}) + имената, които се повтарят в събитията; опреснена {dm(b.get('updated'))}",
            "rules": [f"Събитията — от заглавията, без AI: фаза 2 / фаза 3, заявление до FDA, одобрение, отказ, спряно изпитване или програма, пускане, придобиване или лиценз, "
                      f"емисия на акции; посоката — само при ясна дума в заглавието, иначе „резултат от фаза N“; ранна фаза — само при движение ≥ {config.BIOTECH_EARLY_MOVE_PCT:g}% или "
                      f"≥ {config.BIOTECH_EARLY_PUBLISHERS} издателя; провалите — наравно с успехите",
                      "Вън от темата: апаратура, лаборатории и услуги по договор, устройства, диагностика (по индустрията и описанието в Yahoo — освен при собствен кандидат в "
                      f"клиниката); големите фармацевти — само като купувач / партньор; под ${config.BIOTECH_MIN_PRICE_US:g}, под ${config.BIOTECH_MIN_CAP_USD / 1e6:.0f} млн и извънборсовите"
                      + ("; одобрение на тест / диагностика или на продукт без рецепта и решенията на регулатор за "
                         + " / ".join(config.BIOTECH_BIG_FDA_SKIP) + " — и при събитията, и при новините" if config.BIOTECH_DX_OTC_SKIP else ""),
                      "Предстои решение на FDA — само с дата в заглавието (безплатен надежден календар няма); днес — " + ("виж по-горе" if fda else "няма"),
                      "Решение на FDA за лекарство на голям фармацевт — събитие с името му (и партньора, ако заглавието го казва); дружество без тикър в САЩ — с белега, само от ≥ 2 издателя; "
                      "движението до името — само от сесия, отворила след първото заглавие; отказите — и от openFDA (писмата излизат там с дни закъснение)",
                      "ИИ — по заглавието или описанието в Yahoo (artificial intelligence / machine learning / AI)",
                      f"Ново име: ≥ {config.BIOTECH_NAME_MIN} заглавия за {config.BIOTECH_NAME_DAYS} дни, ≥ {config.BIOTECH_NAME_PUBLISHERS} издателя, ≥ {config.BIOTECH_NAME_MIN_DAYS} различни дни",
                      "Групово движение: " + (move.get("rule") or f"≥ {config.BIOTECH_MOVE_DAY_MIN_NAMES} имена и ≥ {config.BIOTECH_MOVE_DAY_MIN_SHARE:.0%} от кошницата на ≥ {config.BIOTECH_MOVE_DAY_MIN_PCT:g}%")
                      + (f" (днес с цена {move.get('n')} от {move.get('of')})" if move.get("of") else "")]
                     + ([("Вън от събитията днес: " + ", ".join(f"{k} — {v}" for k, v in sorted(sk.items(), key=lambda x: -x[1])))] if sk else [])
                     + ([_nq.rules_text(config.BIOTECH_LIST_MAX, config.BIOTECH_MAIN_ROWS)
                         + f" (на главната — събитията и новините заедно: първо отразените от ≥ {config.BIOTECH_MAIN_WIDE_PUBLISHERS} издателя или с ход ≥ "
                         f"{config.NEWS_QUALITY_MOVE_PCT:g}% след новината — по издателите и хода; после дружествата с тикър в САЩ; после видът — решение на FDA, фаза 3, "
                         "придобиване или лиценз, друго; после издателите)"] if nqv["quality"] else [])}


def themes_ctx(themes: list | None) -> list[dict] | None:
    """
    19.11.2026 (пакет 19.11, т. 2): редът „Топ теми“ — до config.THEME_MAX теми: дословното заглавие, източникът му, колко издателя и заглавия, кога е последното (UTC).
    Без теми / стар бриф → None. Чиста функция.
    """
    if not themes:
        return None
    out = []
    for t in themes:
        p = t.get("published") or ""
        when = f"{p[8:10]}.{p[5:7]} {p[11:16]} UTC" if len(p) >= 16 else ""
        out.append({"headline": t.get("headline"), "source": t.get("source"), "n_publishers": t.get("n_publishers"), "publishers": ", ".join(t.get("publishers") or []),
                    "n_headlines": t.get("n_headlines"), "when": when, "front": t.get("front"), "key": t.get("key"),
                    "n_new": t.get("n_new"), "new_theme": t.get("new_theme")})            # 04.12.2026 (А1в): в 15:05 — нова / +N след сутринта
    return out


def backtest_mod_trend_text(bt: dict | None) -> str | None:
    """04.12.2026 (А2): редът „Извън статистиката на Action — ниво „Тренд без ръст““ (backtest.trend_excluded_text); стар бриф / провал → None."""
    try:
        from src import backtest
        return backtest.trend_excluded_text((bt or {}).get("trend_excluded"))
    except Exception:
        return None


def _utc_hm(p: str | None) -> str:
    p = p or ""
    return f"{p[8:10]}.{p[5:7]} {p[11:16]} UTC" if len(p) >= 16 else ""


def _preopen_news_lines(p: dict | None) -> list[str]:
    """04.12.2026 (А1в): редовете за новините след сутрешния бриф (preopen.news_refresh_lines); провал → []."""
    try:
        from src import preopen
        return preopen.news_refresh_lines((p or {}).get("news"))
    except Exception:
        return []


def themes_now(brief: dict | None) -> tuple[list | None, str | None]:
    """
    04.12.2026 (пакет 30.11–04.12, А1в): темите за реда „Топ теми“ — от карето в 15:05 (brief["preopen"]["news"]["themes"] — сутрешният пул + новите заглавия), ако ги има,
    иначе сутрешните. → (темите, часът на обновяването в Берлин или None). Чиста функция.
    """
    p = (brief or {}).get("preopen") or {}
    nt = (p.get("news") or {}).get("themes")
    if nt and not (p.get("news") or {}).get("error"):
        return nt, p.get("time_berlin")
    return (brief or {}).get("top_themes"), None


def _thermo_dates(brief: dict) -> dict | None:
    """17.12.2026 (пакет 17.12, А2): термометърът за шаблона — с датата на стойността на всяка карта (thermometer.as_of_notes); грешка → непроменен."""
    t = (brief or {}).get("thermometer")
    if not isinstance(t, dict) or not t.get("indicators"):
        return t
    try:
        from src import thermometer as _th
        return {**t, "indicators": _th.as_of_notes(t["indicators"], brief.get("date"))}
    except Exception:
        return t


def themes_notes_now(brief: dict | None) -> list | None:
    """02.01.2027 (news-0201 д): бележките за топ 3 („над обичайното“, темите само по име на човек) — от същото място като темите (карето в 15:05, иначе сутрешните). Чиста функция."""
    p = (brief or {}).get("preopen") or {}
    pn = p.get("news") or {}
    if pn.get("themes") and not pn.get("error"):
        return pn.get("themes_notes")
    return (brief or {}).get("top_themes_notes")


def themes_more_now(brief: dict | None) -> list | None:
    """17.12.2026 (пакет 17.12, Б1): „Още теми“ — от същото място като темите (карето в 15:05, иначе сутрешните). Стар бриф → None. Чиста функция."""
    p = (brief or {}).get("preopen") or {}
    pn = p.get("news") or {}
    if pn.get("themes") and not pn.get("error"):
        return pn.get("themes_more")
    return (brief or {}).get("top_themes_more")


def news_meta(n: dict) -> dict | None:
    """
    20.11.2026 (пакет 20.11, т. 1): под заглавието — преводът (или „преводът е пропуснат — несъответствие“), източникът, часът (UTC) и кои наши тикъри засяга. Само за новите
    редове (с поле „ours“); старите брифове — без промяна. Чиста функция.
    """
    if not isinstance(n, dict) or "ours" not in n:
        return None
    p = n.get("published") or ""
    fo = n.get("forced")                                                        # 04.12.2026 (пакет 30.11–04.12, А4): редът е добавен от кода — моделът го пропусна
    forced = (("добавено от кода — тема на деня" + (f" „{n['forced_theme']}“" if n.get("forced_theme") else "")) if fo == "theme"
              else "добавено от кода — наш тикър" if fo == "ours" else "добавено от кода — компания от кошниците" if fo == "basket"   # 02.01.2027 (т. 39)
              else ("добавено от кода — насрочено събитие" + (f": {n['forced_event']}" if n.get("forced_event") else "")) if fo == "calendar" else None)   # т. 40
    return {"bg": n.get("headline_bg"), "note": n.get("translation_note"), "when": f"{p[8:10]}.{p[5:7]} {p[11:16]} UTC" if len(p) >= 16 else "",
            "ours": ", ".join(n.get("ours") or []) or "няма", "forced": forced, "cos": companies_text(n)}


def companies_text(n: dict | None, skip=None) -> str | None:
    """
    02.01.2027 (news-0201, т. 35): компаниите от заглавието с тикъра си („Google (GOOGL) · TikTok (част от ByteDance, не се търгува)“; нашият — „(REGN, наш)“). None — редът е
    отпреди правилото (стар бриф: остава „наши тикъри: …“); "" — заглавието не назовава компания. skip — тикър / име, което вече е на реда (наблюдаваният, подлогът на
    събитието в биотеха). Чиста функция.
    """
    if not isinstance(n, dict) or not isinstance(n.get("companies"), list):
        return None
    from src import company_tickers as _ct, news_quality as _nq
    sk = {skip} if isinstance(skip, str) else set(skip or ())
    sk_tok = [_ct.tokens(x) for x in sk if x]
    mv = n.get("moves_seen") or {}                                                  # т. 32: компанията от кошницата — и последният дневен ход с датата
    out = []
    for c in n["companies"]:
        if c.get("ticker") in sk or c.get("parent_ticker") in sk or any(t and _ct.tokens(c.get("name")) == t for t in sk_tok):
            continue
        lb = _ct.label(c)
        if lb:
            m = mv.get(c.get("ticker")) if c.get("status") == "listed" else None
            out.append(lb + (f" {_nq.day_move_text(m)}" if m and m.get("when") != "none" else f" · {_nq.day_move_text(m)}" if m else ""))
    return " · ".join(out)


def news_meta_email(n: dict) -> str:
    m = news_meta(n)
    if not m:
        return ""
    line = (f'<div style="color:#111827;font-size:12.5px">{_e(m["bg"])}</div>' if m["bg"] else
            f'<div style="color:#b45309;font-size:12px">{_e(m["note"] or "")}</div>' if m["note"] else "")
    tick = (f' · наши тикъри: {_e(m["ours"])}' if m["cos"] is None else f' · {_e(m["cos"])}' if m["cos"] else "")     # 02.01.2027 (т. 35): тикърите от заглавието
    return line + (f'<div style="color:#6b7280;font-size:11.5px">{_e(n.get("source") or "")}' + (f' · {m["when"]}' if m["when"] else "") + tick
                   + (f' · {_e(m["forced"])}' if m.get("forced") else "") + '</div>')


def _f(x, fmt="{:.2f}", pre="$") -> str | None:
    return (pre + fmt.format(x)) if isinstance(x, (int, float)) else None


def _tier_label(c: dict) -> str | None:
    t = ((c or {}).get("tier") or {}).get("tier")
    return "Тренд без ръст" if t == "trend" else ("CANSLIM" if t == "canslim" else None)


def qm_position(c: dict | None) -> dict | None:
    """
    04.12.2026 (пакет 30.11–04.12, Б6): QM карта на тикър с РЕАЛЕН вход в книгата qm_breakout (book_open с fill) → {"date": "30.11", "price", "stop", "pnl_pct" (затварянето спрямо
    входа), "level", "level_pct" (новото ниво — не е вход)}; иначе None. LIVN 01.12: плочката казваше „от 24.11 — днес в позиция“ с „ниво на пробива $95.80 · +1.3% до нивото“ —
    не личеше вход ли е или чакане; входът е от 30.11 @ $95.60. Стар бриф без "filled" — по статуса на записа (както OPEN на картата). Чиста функция.
    """
    b = (c or {}).get("book_open") or {}
    filled = b["filled"] if "filled" in b else (bool(b) and b.get("status") not in ("pending", None))
    if not filled or not b.get("since"):
        return None
    price = b["price"] if isinstance(b.get("price"), (int, float)) and b["price"] > 0 else None
    close = c.get("close") if isinstance(c.get("close"), (int, float)) else None
    return {"date": _dm(b["since"]), "price": price, "stop": b.get("stop") if isinstance(b.get("stop"), (int, float)) else None,
            "pnl_pct": round((close / price - 1) * 100, 1) if price and close else None,
            "level": c.get("trigger") if isinstance(c.get("trigger"), (int, float)) else None,
            "level_pct": c.get("pct_to_trigger") if isinstance(c.get("pct_to_trigger"), (int, float)) else None}


def qm_position_note(pos: dict | None) -> str | None:
    """„новото ниво $95.80 (+1.3%) не е нов вход — книгата не прави втори запис, докато този е отворен“ (Б6). Чиста функция."""
    if not pos or pos.get("level") is None:
        return None
    return (f"новото ниво ${pos['level']:.2f}" + (f" (+{pos['level_pct']:.1f}%)" if pos.get("level_pct") is not None else "")
            + " не е нов вход — книгата не прави втори запис, докато този е отворен")


def _tile_name(c: dict, name_map: dict | None, limit: int) -> str:
    """10.12.2026 (пакет 10.12, В1): името в „Нови днес“ — short_name (картата, иначе brief["names"]); „BMRN · BMRN“ (QM картата носи company = тикъра) → „BMRN · BioMarin Pharmaceutical“."""
    t = c.get("ticker")
    if t and (name_map or {}).get(t):                                             # 22.12.2026 (Е6): името от общата карта (render.unified_names) — едно навсякъде
        return short_name(t, None, name_map, limit)
    return short_name(t, c.get("company") or c.get("name"), name_map, limit)


def novelty_tile(screener: str, c: dict, name_map: dict | None = None) -> dict:
    """
    20.11.2026 (пакет 20.11, т. 2): еднаквата плочка „Нови днес“ — тикър · име · скрийнър · ниво / аларма · стоп · цел · разстояние · „Защо е тук“ · отчет ⚠ · ниво (CANSLIM / Тренд
    без ръст); стар с нов статус — етикет „от ДД.ММ — днес …“. Полетата — от картата на скрийнъра. Чиста функция.
    """
    from src import novelty
    nv = c.get("novelty") or {}
    t = {"ticker": c.get("ticker"), "name": _tile_name(c, name_map, 32),
         "screener": novelty.LABELS.get(screener, screener), "label": nv.get("label"), "status": nv.get("status"),
         "earnings": (c.get("earnings_gate") or {}).get("text") if (c.get("earnings_gate") or {}).get("soon") else None, "tier": _tier_label(c), "levels": c.get("levels")}
    if screener == "canslim":
        s, p, pp = c.get("setup") or {}, c.get("plan") or {}, c.get("plan_preview") or {}
        if p and nv.get("status") == "вход днес":
            t.update(level=f"вход ≈ {_f(p.get('entry_mid'))}", stop=_f(p.get("stop_loss")), target=_f(p.get("target_1")), dist=None)
        else:
            t.update(level=f"аларма над {_f(s.get('buy_stop'))} — вход само с обем" if s.get("buy_stop") else "—", stop=_f(pp.get("stop_loss") or s.get("stop")),
                     target=_f(pp.get("target_1")), dist=(f"{nv['dist']:+.1f}% до buy-stop" if isinstance(nv.get("dist"), (int, float)) else None))
        t["why"] = why_here(c)
    elif screener == "qm" and qm_position(c):
        # 04.12.2026 (Б6): в позиция — входът от книгата, стопът на позицията, затварянето спрямо входа; новото ниво — изрично „не е нов вход“; без размер (нов вход няма)
        pos = qm_position(c)
        t.update(level=f"в позиция от {pos['date']}" + (f" @ {_f(pos['price'])}" if pos["price"] else "") + " (книгата qm_breakout)",
                 stop=(f"{_f(pos['stop'])} (на позицията)" if pos["stop"] is not None else None),
                 target=f"частична на {config.QM_PARTIAL_DAYS}-ия ден от входа, после SMA10 / SMA20",
                 dist=(f"{pos['pnl_pct']:+.1f}% от входа" if pos["pnl_pct"] is not None else None), note=qm_position_note(pos), levels=None,
                 why=" · ".join(x for x in (f"ръст +{c['runup_pct']:.0f}% преди базата" if isinstance(c.get("runup_pct"), (int, float)) else None,
                                            f"база {c['base_days']} дни" if c.get("base_days") else None) if x))
    elif screener == "qm":
        t.update(level=f"ниво на пробива {_f(c.get('trigger'))}", stop=(f"{_f(c.get('max_stop'))} (макс. 1×ADR)" if isinstance(c.get("max_stop"), (int, float)) else None),
                 target=f"частична на {config.QM_PARTIAL_DAYS}-ия ден, после SMA10 / SMA20",
                 dist=(f"{nv['dist']:+.1f}% до нивото" if isinstance(nv.get("dist"), (int, float)) else None),
                 why=" · ".join(x for x in (f"ръст +{c['runup_pct']:.0f}% преди базата" if isinstance(c.get("runup_pct"), (int, float)) else None,
                                            f"база {c['base_days']} дни" if c.get("base_days") else None,
                                            f"стягане {c['tight']:.2f}×ADR" if isinstance(c.get("tight"), (int, float)) else None) if x))
    elif screener.startswith("glb"):
        t.update(level=f"линия {_f(c['line'])}" if c.get("line") is not None else None, stop="затваряне под линията", target=None,
                 dist=(f"{c['pct_vs_line']:+.1f}% над линията" if isinstance(c.get("pct_vs_line"), (int, float)) else None),
                 why=" · ".join(x for x in (f"{c['months_unpenetrated']} месеца без връх" if c.get("months_unpenetrated") is not None else None,
                                            f"обем на пробива {c['breakout_volume_ratio']:.1f}×" if isinstance(c.get("breakout_volume_ratio"), (int, float)) else None,
                                            f"сесия {c['sessions']} от {c['max_sessions']}" if c.get("sessions") and c.get("max_sessions") else None) if x))
    else:
        t.update(level=f"after-hours {_f(c.get('ah_price'))}", stop=_f(c.get("max_stop")), target=None,
                 dist=(f"гап {c['gap_pct']:+.1f}%" if isinstance(c.get("gap_pct"), (int, float)) else None), why=c.get("catalyst_label") or "")
        if "cause" in c and not c.get("filings_8k"):                              # 02.01.2027 (т. 43): причината — по реда на gap_cause; по темата — „по темата“, не „причина“
            t["why"] = " · ".join(x for x in (t.get("why"), _gap_cause_note(c.get("cause"))) if x)
    return t


def novelty_row(screener: str, c: dict, today: str, name_map: dict | None = None, data_session: str | None = None) -> dict:
    """Компактният ред „Още валидни“: тикър · име · предложен ДД.ММ · валиден до · разстояние до входа."""
    from src import sessions
    nv = c.get("novelty") or {}
    fs = nv.get("first_seen") or ""
    if screener == "canslim":
        vt = (c.get("setup") or {}).get("valid_through")
    elif screener == "qm" and qm_position(c):
        vt = None                                                                # 04.12.2026 (Б6): в позиция — „валиден до“ няма (не е предложение за вход)
    elif screener == "qm":
        vt = today                                                               # входът е за една сесия; новият ден е нов ден в прозореца
    elif screener.startswith("glb") and c.get("sessions") and c.get("max_sessions"):
        d = __import__("datetime").date.fromisoformat(today)
        if data_session:                                                         # 17.12.2026 (пакет 17.12, А4): броенето „sessions“ е до последния бар — котвата е сесията СЛЕД него
            d = sessions.next_session(data_session)                              # (обикновен ден — днес; 16.12 със застоял бар 14.12 — 15.12, „валиден до“ не мърда)
        for _ in range(max(0, int(c["max_sessions"]) - int(c["sessions"]))):
            d = sessions.next_session(d)
        vt = d.isoformat()
    else:
        vt = None
    dist = nv.get("dist")
    unit = {"canslim": "до buy-stop", "qm": "до нивото"}.get(screener, "над линията" if screener.startswith("glb") else "")
    dist_txt = f"{dist:+.1f}% {unit}".strip() if isinstance(dist, (int, float)) else "—"
    pos = qm_position(c) if screener == "qm" else None
    if pos:                                                                      # 04.12.2026 (Б6): LIVN 02.12 — „+1.4% до нивото“ на ред „в позиция“
        dist_txt = (f"в позиция от {pos['date']}" + (f" @ {_f(pos['price'])}" if pos["price"] else "")
                    + (f" · {pos['pnl_pct']:+.1f}% от входа" if pos["pnl_pct"] is not None else "") + " · новото ниво не е вход")
    return {"ticker": c.get("ticker"), "name": _tile_name(c, name_map, 28),
            "since": f"{fs[8:10]}.{fs[5:7]}" if fs else "", "valid": f"{vt[8:10]}.{vt[5:7]}" if vt else "—",
            "dist": dist_txt, "status": nv.get("status"),
            "earnings": (c.get("earnings_gate") or {}).get("text") if (c.get("earnings_gate") or {}).get("soon") else None}


def next_pio_release(today, week: dict | None = None) -> str | None:
    """
    27.11.2026 (уикенд пакет, т. 7): следващата дата на BEA „Personal Income and Outlays“ (PCE) от config.BEA_PIO_RELEASES — „23.12 (BEA)“; няма → None. Чиста функция.
    23.12.2026 (пакет 23.12, В4): първо календарът на седмицата (Nasdaq / ForexFactory — събитие PCE от днес нататък, с часа по Берлин), после графикът на BEA — и ДНЕС се брои
    (до 23.12: „> днес“ и календарът не се четеше → „следващо публикуване: няма в графика“, а базовият PCE излизаше същия ден в 14:30 Берлин, по ForexFactory).
    """
    d = str(today)[:10]
    try:
        wsrc = (str((week or {}).get("source") or "").split(" ") or [""])[0] or "календара"     # „Nasdaq (api.nasdaq.com …)“ → „Nasdaq“
        evs = sorted((str(e.get("date") or day.get("date"))[:10], e.get("time_ny") or "", e.get("source") or wsrc)
                     for day in (week or {}).get("days") or [] for e in day.get("econ") or []
                     if (e.get("kind") == "PCE" or "PCE" in str(e.get("event") or "")) and str(e.get("date") or day.get("date"))[:10] >= d)
    except Exception:
        evs = []
    if evs:
        dd, t, src = evs[0]
        when = "днес" if dd == d else f"{dd[8:10]}.{dd[5:7]}"
        try:
            import datetime as _d
            from zoneinfo import ZoneInfo
            hh, mm = (int(x) for x in t.split(":"))
            b = _d.datetime(int(dd[:4]), int(dd[5:7]), int(dd[8:10]), hh, mm, tzinfo=ZoneInfo("America/New_York")).astimezone(ZoneInfo("Europe/Berlin"))
            when += f", {b:%H:%M} Берлин"
        except Exception:
            pass
        return f"{when} ({src})"
    nxt = sorted(x for x in config.BEA_PIO_RELEASES if x >= d)
    return (("днес" if nxt[0] == d else f"{nxt[0][8:10]}.{nxt[0][5:7]}") + " (BEA)") if nxt else None


def market_gap_day(brief: dict | None) -> dict | None:
    """
    23.11.2026 (пакет 23.11, т. 4): денят е „ден на пазарен гап“ (карето в 15:05 — brief["preopen"]["market_gap"]) → {"text", "moves": {тикър: True — EP без собствена новина}};
    иначе None. Сутрешната страница (07:30) още не знае — етикетът идва с обновяването в 15:05. Чиста функция.
    """
    mg = ((brief or {}).get("preopen") or {}).get("market_gap")
    if not (isinstance(mg, dict) and mg.get("gap")):
        return None
    from src import market_gap
    moves = {r.get("ticker"): True for r in ((brief.get("qm_ep") or {}).get("rows")) or [] if not market_gap.own_news(r)}
    return {"text": mg.get("text"), "moves": moves}


def premarket_missing(brief: dict | None) -> str | None:
    """
    27.11.2026 (уикенд пакет, т. 3): карето в 15:05 е без премаркет (под config.PREOPEN_MIN_PM_SHARE от поисканите) или без фючърси → банер във всяка секция (CANSLIM, Kullamägi,
    GLB, EP): „премаркет липсва — денят на пазарен гап не може да се провери“ + с колко. Сутрин (без каре) / нормален премаркет → None. Чиста функция.
    """
    p = (brief or {}).get("preopen")
    if not isinstance(p, dict):
        return None
    cov, m = p.get("coverage") or {}, p.get("market") or {}
    n, k = cov.get("requested") or (p.get("diag") or {}).get("requested") or 0, cov.get("with_pm") if cov.get("with_pm") is not None else (p.get("diag") or {}).get("with_pm")
    low = bool(n) and (k or 0) < config.PREOPEN_MIN_PM_SHARE * n
    no_fut = bool(m.get("futures_missing")) and not m.get("futures")
    if not (low or no_fut):
        return None
    parts = ([f"премаркет за {k or 0} от {n} тикъра"] if low else []) + ([f"фючърсите ({', '.join(m['futures_missing'])}) — без цена"] if no_fut else [])
    return "премаркет липсва — денят на пазарен гап не може да се провери (" + "; ".join(parts) + ")"


def cash_block(brief: dict | None) -> str | None:
    """23.11.2026 (пакет 23.11, т. 5): режим Cash → config.CASH_BLOCK_TEXT (картите и „Нови днес“ — без размер); иначе None. Чиста функция."""
    return config.CASH_BLOCK_TEXT if ((brief or {}).get("thermometer") or {}).get("regime") == "Cash" else None


def _book_drop_reason(screener: str, r: dict | None, brief: dict) -> str | None:
    """17.12.2026 (пакет 17.12, Д2): причината от записа в книгата (novelty.dropped_books) — изтекъл прозорец, изход под линията, позиция. Чиста функция."""
    if not r:
        return None
    dm = lambda iso: f"{str(iso)[8:10]}.{str(iso)[5:7]}"
    st = r.get("status")
    if screener.startswith("glb") and st == "line_exit":
        return f"затвори под линията на {dm(r.get('resolution_date'))}" + (f" ({r['dist_to_line_pct']:+.1f}% от линията)" if isinstance(r.get("dist_to_line_pct"), (int, float)) else "")
    if r.get("fill_date"):
        return watchlist_exits.position_text({"book": "qm_breakout" if screener == "qm" else "glb_wish_high", "fill_date": r["fill_date"], "fill_price": r.get("fill_price"),
                                              "status": st, "resolution_date": r.get("resolution_date")}) + " — не е ново предложение"
    if screener == "qm" and st == "not_triggered" and r.get("resolution_date"):
        lvl = f" над ${r['buy_stop']:.2f}" if isinstance(r.get("buy_stop"), (int, float)) else ""
        n = r.get("window_sessions")
        return (f"прозорецът за вход{f' ({n} сес.)' if n else ''} изтече на {dm(r.get('valid_through') or r['resolution_date'])} без пробив{lvl} — не се задейства")
    return None


def dropped_reasons(screener: str, tickers: list[str] | None, brief: dict | None) -> list[dict]:
    """
    04.12.2026 (пакет 30.11–04.12, А5): „Отпаднаха от вчера“ — с причината на всеки тикър, никога гол списък. На 03.12 CSX (buy-stop до 03.12) изчезна от „Нови днес“ в
    последния си валиден ден без дума — задейства се на 02.12 и влезе в книгата. Причината — от днешната карта (задействан, „Тренд без ръст“, радарът), „Излязоха от вчера“,
    фундаментите (Yahoo .info), книгите (QM — вход; GLB по Уиш — изход под линията, над +10% / над 20 сесии); иначе изрично „няма данни“. → [{"ticker", "why"}]. Чиста функция.
    """
    b = brief or {}
    bt = b.get("backtest") or {}
    dm = lambda iso: f"{str(iso)[8:10]}.{str(iso)[5:7]}" if iso else "?"
    exits = {r.get("ticker"): r.get("reason") for r in (b.get("watchlist_exits") or {}).get("rows") or []}
    unavail = set((b.get("screener_status") or {}).get("fundamentals_unavailable") or [])

    def latest(books: tuple, t: str) -> dict | None:
        recs = [r for bk in books for k in ("live", "recent", "rows") for r in (bt.get(bk) or {}).get(k) or [] if isinstance(r, dict) and r.get("ticker") == t]
        return max(recs, key=lambda r: (r.get("entry_date") or "", r.get("resolution_date") or "")) if recs else None
    canslim = {c.get("ticker"): c for c in list(b.get("action") or []) + list(b.get("watchlist") or [])}
    books = ((b.get("novelty") or {}).get(screener) or {}).get("dropped_books") or {}            # 17.12.2026 (Д2)
    qd = b.get("qm_diag") or {}
    out = []
    for t in tickers or []:
        why = None
        try:
            if screener == "canslim":
                c = canslim.get(t)
                st = (c or {}).get("setup") or {}
                bk = st.get("book") or {}
                if c and st.get("triggered") and bk.get("fill_date"):
                    why = (f"задейства се на {dm(bk['fill_date'])}" + (f" по ${bk['fill_price']:.2f}" if isinstance(bk.get("fill_price"), (int, float)) else "")
                           + " — в позиция (buy-stop книгата), не е ново предложение")          # 04.12.2026 (Б6): „в книгата“ → „в позиция“ — преминаването е изрично
                elif c and ((c.get("tier") or {}).get("tier") == "trend"):
                    why = "ниво „Тренд без ръст“ — само наблюдение"
                elif c:
                    why = radar_reason(c)
                elif exits.get(t):
                    why = exits[t]
                elif t in unavail:
                    why = "няма данни — фундаментите (Yahoo .info) не се изтеглиха днес"
            elif screener == "qm":
                r = latest(("qm_breakout",), t)
                if r and r.get("fill_date"):                                   # 04.12.2026 (Б6): същият текст като „Излязоха от вчера“ — „в позиция от 30.11 @ $95.60 (книгата qm_breakout)“
                    why = watchlist_exits.position_text({"book": "qm_breakout", "fill_date": r["fill_date"], "fill_price": r.get("fill_price"), "status": r.get("status"),
                                                         "resolution_date": r.get("resolution_date")}) + " — не е ново предложение"
            elif screener.startswith("glb"):
                r = latest(("glb_wish_high", "glb_wish"), t)
                if r and r.get("status") == "line_exit":
                    why = f"затвори под линията на {dm(r.get('resolution_date'))}" + (f" — {r['exec_note']['text']}" if (r.get("exec_note") or {}).get("text") else "")
                elif r and isinstance(r.get("dist_to_line_pct"), (int, float)) and r["dist_to_line_pct"] > config.GLB_CARD_MAX_ABOVE_PCT:
                    why = f"{r['dist_to_line_pct']:+.1f}% над линията — над +{config.GLB_CARD_MAX_ABOVE_PCT:g}% (картата е само за свеж пробив)"
                elif r and isinstance(r.get("hold_sessions"), int) and r["hold_sessions"] + 1 > config.GLB_CARD_MAX_SESSIONS:
                    why = f"пробивът е от {dm(r.get('signal_date'))} — над {config.GLB_CARD_MAX_SESSIONS} сесии (картата е само за свеж пробив); в книгата — отворен"
            elif screener == "ep":
                why = "EP е само за сутринта след гапа"
            if why is None and screener == "qm":                               # 17.12.2026 (Д2): днешният скенер — правилото за лидер / над 1×ADR от нивото
                lr = {x.get("ticker"): x.get("why") for x in qd.get("leader_rejects") or [] if isinstance(x, dict)}
                if lr.get(t):
                    why = f"не е лидер: {lr[t]}"
                elif t in (qd.get("beyond_adr_tickers") or []):
                    why = f"цената е над {qd.get('max_dist_adr', 1):g}×ADR от нивото — твърде далеч за вход"
            if why is None and screener.startswith("glb"):                     # 19.12.2026 (пакет 19.12, А4): от днешните барове — и за тикър без запис в книгата (LSCC 18.12)
                ex = next((x for x in (b.get("corp_excluded") or {}).get("glb") or [] if isinstance(x, dict) and x.get("ticker") == t), None)
                why = (ex or {}).get("text") or ((b.get("glb_status") or {}).get("gone") or {}).get(t)
            if why is None and screener != "canslim":                          # 17.12.2026 (Д2): записът в книгата (бриф без запис в обобщението — ABNB, YUM, NUE, FERG)
                why = _book_drop_reason(screener, books.get(t), b)
            if why is None and screener == "qm" and (qd.get("gone") or {}).get(t):          # 19.12.2026 (А4): кое условие на скенера не минава днес
                why = f"вече не е кандидат: {qd['gone'][t]}"
            if why is None and t in {x.get("ticker") for x in b.get("deals_pending_scan") or [] if isinstance(x, dict)}:       # висяща сделка — извън скенерите
                why = "M&A сделка в процес — извън скенера"
        except Exception as e:                                                 # причината не бива да чупи страницата
            why = f"причината не се определи ({type(e).__name__})"
        out.append({"ticker": t, "why": why or "няма данни — причината не е записана в брифа"})
    return out


def _wx_label(info: dict, today_iso: str) -> str:
    from src import watchlist_exits as _wx
    return _wx.label(info, today_iso)


def _session_word(session_iso: str | None, today_iso: str | None) -> str:
    """17.12.2026 (пакет 17.12, Д1): „Вчера“ само когато сесията е вчерашният календарен ден; иначе „Последната сесия (11.12)“ (понеделник, след празник). Чиста функция."""
    try:
        d, t = dt.date.fromisoformat(str(session_iso)[:10]), dt.date.fromisoformat(str(today_iso)[:10])
        return "Вчера" if d == t - dt.timedelta(days=1) else f"Последната сесия ({d.day:02d}.{d.month:02d})"
    except (TypeError, ValueError):
        return "Последната сесия"


def scanner_cards(brief: dict) -> dict[str, list]:
    """{скрийнър (novelty.SCREENERS): картите му в брифа}."""
    mom = lambda c: (c.get("glb_type") or "").lower().startswith("mom")
    return {"canslim": list(brief.get("action") or []) + list(brief.get("watchlist") or []), "qm": brief.get("qm_breakout") or [],
            "glb_classic": [c for c in brief.get("glb_candidates") or [] if not mom(c)], "glb_momentum": [c for c in brief.get("glb_candidates") or [] if mom(c)],
            "ep": ((brief.get("qm_ep") or {}).get("rows")) or []}


def novelty_ctx(brief: dict) -> dict | None:
    """{скрийнър: {"label", "tiles", "old", "dropped"}} за шаблона; стар бриф без brief["novelty"] → None (страницата — както досега). Чиста функция."""
    nov = brief.get("novelty")
    if not isinstance(nov, dict):
        return None
    from src import novelty
    today = str(brief.get("date") or "")[:10]
    try:
        from src import thermometer as _th
        data_session = _th.brief_data_date(brief, None, today) if today else None   # 17.12.2026 (А4): сесията на данните (застоял бар → bar_freshness.data_from)
    except Exception:
        data_session = None
    cards = scanner_cards(brief)
    out = {}
    for s in novelty.SCREENERS:
        n = nov.get(s) or {}
        by = {c.get("ticker"): c for c in cards[s] if c.get("novelty")}
        nm = brief.get("names") or {}                                                                # 10.12.2026 (В1): името и за картите без company
        out[s] = {"label": novelty.LABELS[s], "tiles": [{**novelty_tile(s, by[t], nm), "cash": cash_block(brief)} for t in n.get("new") or [] if t in by],
                  "market_gap": (market_gap_day(brief) or {}).get("text"),                       # 23.11.2026 (т. 4): новите сигнали от ден на пазарен гап
                  "old": [novelty_row(s, by[t], today, nm, data_session) for t in n.get("old") or [] if t in by], "dropped": n.get("dropped") or [],
                  "dropped_why": dropped_reasons(s, n.get("dropped") or [], brief),                # 04.12.2026 (А5): с причината
                  # 17.12.2026 (пакет 17.12, Д1): „Отпаднаха от вчера“ — само при вчерашен бриф; в понеделник „от предишния бриф (11.12)“
                  "prev_label": _wx_label({"from": n.get("prev_date")}, today) if n.get("prev_date") else "предишния бриф"}
    return out


def radar_reason(c: dict) -> str:
    """
    30.10.2026 (разходката, т. 9–10): причината на реда в „На радара“ — от кода, с числото: „широк стоп · 15.3%“ (too_wide; до 02.11 „разтегната · стоп“), „пробив без обем · 0.9×“, „блокирана от режима“,
    отчет в прозореца, запис в книгата, сделка; неутралният ред за жив запис в buy-stop книгата (setup.book_note) — след нея, както в досегашния компактен ред. Чиста функция.
    """
    why = _radar_reason(c)
    note = (c.get("setup") or {}).get("book_note")
    why = f"{why}; {note}" if note and note not in why else why
    dc = (c.get("earnings") or {}).get("date_conflict")                    # 17.11.2026 (пакет 1, т. 8): Yahoo и Nasdaq се разминават за датата на отчета
    why = f"{why} · ⚠ {dc}" if dc else why
    if c.get("data_missing"):                                              # 27.11.2026 (уикенд пакет, т. 6): отворена позиция без данни — остава, с етикета
        why = f"{why} · ⚠ {c['data_missing']}"
    elif c.get("fundamentals_asof"):
        why = f"{why} · фундаменти от {c['fundamentals_asof'][8:10]}.{c['fundamentals_asof'][5:7]} (последните известни)"
    return why


def _radar_reason(c: dict) -> str:
    setup, ai = c.get("setup") or {}, c.get("ai") or {}
    kind, rt = setup.get("kind"), ai.get("watchlist_reason_type")
    if rt == "existing_position":
        return ai.get("watchlist_trigger") or "запис в книгата — не е нов вход"
    if rt == "trend_tier":                                                             # 04.12.2026 (пакет 30.11–04.12, А2): „Тренд без ръст“ — никога вход
        return "пробив — само наблюдение, не е вход"
    bk = setup.get("book") if setup.get("triggered") else None
    if bk and isinstance(bk.get("fill_price"), (int, float)) and isinstance(bk.get("stop_loss"), (int, float)) and bk["fill_price"] > 0:
        # същият текст като досегашния компактен ред (12.10 / 27.10): стопът е на книгата, днешният сетъп — допълнение
        r, fd = bk.get("current_r"), _dm(bk.get("fill_date"))
        # 17.12.2026 (пакет 17.12, В3): „в позиция от ДД.ММ“ — при ВСЕКИ сетъп (до 17.12 само при „под pivot“, затова CBOE / NDAQ изглеждаха разменени: 14.12 NDAQ
        # „широк стоп 10.6%“, CBOE „в позиция; под pivot“, 15.12 — обратно; реално: pivot на CBOE $379.76 → $383.80 (стопът $343.22 → 9.6% → 10.6%), структурният стоп
        # на NDAQ $101.58 → $103.45 (10.6% → 9.0%)). Широкият стоп — с числата и „за нов вход“: позицията държи стопа от книгата.
        if kind == "below_pivot":
            today_txt = f"в позиция от {fd}; днес под pivot"
        elif kind == "too_wide" and isinstance(setup.get("struct_risk_pct"), (int, float)) and isinstance(setup.get("struct_stop"), (int, float)):
            piv = setup.get("buy_stop") or c.get("pivot")
            try:
                piv_txt = f" pivot ${float(piv):.2f}"
            except (TypeError, ValueError):
                piv_txt = " pivot"
            today_txt = (f"в позиция от {fd}; днес: структурният стоп ${setup['struct_stop']:.2f} е {setup['struct_risk_pct']:.1f}% под{piv_txt} "
                         f"(> {config.STOP_REJECT_STRUCT_RISK_PCT:g}%) — за нов вход; позицията държи стопа от книгата")
        else:
            today_txt = f"в позиция от {fd}; днес: {watchlist_exits.setup_text(setup) or kind}"
        return (f"✅ задействан в buy-stop книгата на {fd} по ${bk['fill_price']:.2f}, стоп ${bk['stop_loss']:.2f} "
                f"({(bk['fill_price'] - bk['stop_loss']) / bk['fill_price'] * 100:.1f}% под входа)" + (f", текущо {r:+.1f}R" if isinstance(r, (int, float)) else "") + f"; {today_txt}")
    if kind == "deal":
        d = setup.get("deal") or {}
        return "сделка — цел на придобиване" + (f" ({d['buyer']})" if d.get("buyer") else "")
    if kind == "too_wide":
        sr = setup.get("struct_risk_pct")
        return "широк стоп" + (f" · {sr:.1f}%" if isinstance(sr, (int, float)) else "")        # 02.11.2026 (т. 5): до 02.11 „разтегната · стоп X%“ — „над зоната“ е extended
    if kind == "extended":
        pct = setup.get("pct_from_pivot", c.get("pct_from_pivot"))
        return "над зоната за покупка" + (f" · {pct:+.1f}% (> +{config.BUYABLE_ZONE_MAX_PCT:g}%)" if isinstance(pct, (int, float)) else "")
    if kind == "no_volume":
        vr = c.get("volume_ratio")
        return "пробив без обем · " + (f"{vr:.1f}×" if isinstance(vr, (int, float)) else "?") + f" (< {config.BREAKOUT_VOLUME_MULT:g}×)"
    if kind == "confirmed":
        e = c.get("earnings") or {}
        if rt in ("regime_block", "regime_gate"):
            return "блокирана от режима"
        if rt == "earnings_blackout":
            d = e.get("days_to_earnings")
            return f"отчет на {enrich_mod.earnings_dm(e.get('next_earnings'), e.get('earnings_estimate'))}" + (f" ({int(d)} дни)" if isinstance(d, (int, float)) else "") + " — вход след отчета"
        if rt == "earnings_recent":
            return "отчет в последната сесия — нивата са отпреди реакцията"
        if rt == "earnings_unknown":
            return "датата на отчета не се изтегли"
        return ai.get("watchlist_trigger") or "потвърден пробив"                     # лимит на Action / сектора, невалиден план, затворена днес
    if kind == "below_pivot":
        return "под pivot — чака buy-stop"
    if kind == "no_data":
        return "няма цена / pivot"
    return ai.get("watchlist_trigger") or "—"                                          # стар бриф без сетъп


def glb_groups(cands: list[dict] | None, book: dict | None) -> dict:
    """
    03.11.2026 (разходката, т. 13–14): GLB картите по тип → {"classic" | "momentum" | "insufficient": {"cards": [...], "open": [...] | None}}. Картите — по обема на пробива (най-силните
    горе; без обем — накрая), без филтър. "open" — отворените и чакащите записи на книгата „GLB по Уиш“ от същия тип (book["open_by_type"]; стар бриф без него — book["live"] по glb_type);
    без книгата → None (няма ред „Отворени в книгата“). Чиста функция.
    """
    key = {"classic": "classic", "momentum": "momentum", "insufficient_history": "insufficient"}
    out = {k: {"cards": [], "open": None} for k in ("classic", "momentum", "insufficient")}
    for g in cands or []:
        out[key.get(g.get("glb_type"), "insufficient")]["cards"].append(g)
    for k in out:
        out[k]["cards"].sort(key=lambda g: (g.get("breakout_volume_ratio") is None, -(g.get("breakout_volume_ratio") or 0)))
    if book and book.get("enabled"):
        obt = book.get("open_by_type")
        if obt is None:
            obt = {}
            for r in book.get("live") or []:
                obt.setdefault(r.get("glb_type") or "н/д", []).append(r)
        for t, k in key.items():
            out[k]["open"] = list(obt.get(t) or [])
        out["insufficient"]["open"] += list(obt.get("н/д") or [])
    return out


def glb_market_line(t: dict | None) -> str | None:
    """03.11.2026 (т. 13, 1): редът за пазара в GLB — QQQ спрямо SMA10 / SMA20 (както при Kullamägi), без твърдението за неговото правило. Чиста функция."""
    if not t:
        return None
    if t["above10"] and t["above20"]:
        return "Nasdaq над 10/20 DMA"
    if not t["above10"] and not t["above20"]:
        return "Nasdaq под 10/20 DMA"
    return "Nasdaq над 20 DMA, под 10 DMA" if t["above20"] else "Nasdaq над 10 DMA, под 20 DMA"


env.globals["glb_groups"] = glb_groups




def excluded_deals(rows) -> list[dict]:
    """09.11.2026 (ROKU): редът „Извън универса (приключила сделка / делистване)“ — само наскоро приключилите (до 10 дни след датата). Чиста функция."""
    from src import spinoff_watch
    out = []
    for r in rows or []:
        if isinstance(r, dict) and r.get("ticker"):
            out.append({"ticker": r["ticker"], "text": spinoff_watch.closed_text(r)})
    return out


def _pce_pair(ci: dict | None, pc: dict | None) -> dict | None:
    """11.12.2026 (пакет 11.12, Б5): macro_layer.pce_pair без да чупи страницата (macro_layer тегли FRED само при извикване на fetch функциите)."""
    try:
        from src import macro_layer
        return macro_layer.pce_pair(ci, pc)
    except Exception:
        return None


def fundamentals_all_checked(status: dict | None) -> str | None:
    """
    12.11.2026 (т. 4): при 0 непроверени — „Фундаменти: проверени всички 79 (21 от кеша).“ (реално 12.11: 58 нови заявки + 21 от кеша), вместо редът да изчезне; кандидатите,
    за които Yahoo не върна данни — изрично. Стар бриф без броя (fundamentals_checked) / без кандидати → None. Чиста функция.
    """
    st = status or {}
    total = st.get("fundamentals_checked")
    if st.get("fundamentals_not_checked") is None or not isinstance(total, int) or total <= 0:
        return None
    fc = st.get("fundamentals_cache") or {}
    un = st.get("fundamentals_unavailable") or []
    if "stale" in fc:                                                    # 27.11.2026 (уикенд пакет, т. 6): истината — проверени · от кеша · последните известни · без данни
        live = (fc.get("hits") or 0) + (fc.get("requests") or 0) - len(un) - (fc.get("stale") or 0)
        parts = [f"проверени {total}", f"днес от Yahoo {max(live - (fc.get('hits') or 0), 0)}", f"от кеша {fc.get('hits') or 0}"]
        if fc.get("stale"):
            parts.append(f"последните известни (стар кеш) {fc['stale']}")
        parts.append(f"без данни {len(un)}" + (f" ({', '.join(un)})" if un else ""))                    # 04.12.2026 (А5): пълният списък
        if fc.get("retried"):
            parts.append(f"повторен опит {fc['retried']} → върнати {fc.get('recovered', 0)}")
        if (th := fc.get("third")):                                                  # 17.12.2026 (пакет 17.12, В6)
            parts.append(f"трети опит ({th.get('time_utc')} UTC) {th.get('tried')} → върнати {th.get('recovered', 0)}"
                         + (f", в картите днес: {', '.join(th['passed'])}" if th.get("passed") else ""))
        from src import data_warnings as _dw                                        # 11.12.2026 (пакет 11.12, Б3)
        if (ot := _dw.fundamentals_outage_text(st)):
            parts.append(ot)
        tail = f"; от тях с отворена позиция — остават с „данни липсват“: {fc['missing_kept']}" if fc.get("missing_kept") else ""
        return "Фундаменти: " + " · ".join(parts) + tail + "."
    cache = f' ({fc["hits"]} от кеша)' if isinstance(fc.get("hits"), int) else ""
    tail = f'; за {len(un)} Yahoo не върна данни ({", ".join(un)}) — те не са оценени' if un else ""
    return f"Фундаменти: проверени всички {total}{cache}{tail}."


def fundamentals_note(status: dict | None) -> str | None:
    """06.11.2026 (пакет 05–06.11, т. 2): редът „фундаментите не са проверени за N имена“ и кои са с най-висок RS (screener.LAST_STATUS["fundamentals_not_checked"]). Няма такива / стар бриф → None. Чиста функция."""
    nc = (status or {}).get("fundamentals_not_checked") or {}
    n = nc.get("n")
    if not n:
        return fundamentals_all_checked(status)                         # 12.11.2026 (т. 4): 0 непроверени — ред, не тишина
    top = ", ".join(f'{x["ticker"]} (RS {x["rs_rating"]})' for x in nc.get("top") or [] if x.get("ticker"))
    fc = (status or {}).get("fundamentals_cache") or {}                 # 10.11.2026 (т. 7): таванът е за новите заявки; записите от кеша не го броят
    cap = (f'таван {nc.get("max")} нови заявки към Yahoo на ден — проверяват се най-силните по RS; още {fc["hits"]} — от кеша до следващия отчет'
           if fc.get("hits") else f'таван {nc.get("max")} заради Yahoo — проверяват се най-силните по RS')
    return (f'Фундаментите не са проверени за {n} {"име" if n == 1 else "имена"} ({cap})'
            + (f'; с най-висок RS от тях: {top}' if top else "") + " — те не са в списъците по-горе.")


def is_trend(c: dict | None) -> bool:
    """17.11.2026 (пакет 2, т. 1 — А5): картата е от нивото „Тренд без ръст“ (стар бриф без полето — CANSLIM, както досега)."""
    return ((c or {}).get("tier") or {}).get("tier") == "trend"


def trend_rows(action: list[dict] | None, watchlist: list[dict] | None) -> list[dict]:
    """
    17.11.2026 (пакет 2, т. 1): подсекцията „Тренд без ръст“ — по един ред: {ticker, company, state, label, why}. state — „Купува се днес: вход $X, стоп $Y“, „Чака пробив:
    аларма над $X“ или причината от радара (radar_reason). Чиста функция.
    """
    out = []
    for c in (action or []):
        if is_trend(c):                                                               # стар бриф (до 04.12 — „Купува се днес“); от 04.12 нивото не стига до Action
            st = "пробив — само наблюдение, не е вход"
            out.append({"ticker": c.get("ticker"), "company": c.get("company"), "state": st, "label": c["tier"].get("label"), "why": why_here(c),
                        "price": c.get("price"), "pct_from_pivot": c.get("pct_from_pivot")})      # 22.12.2026 (Е1): цената и спрямо pivot — като на главната
    for c in (watchlist or []):
        if is_trend(c):
            s = c.get("setup") or {}
            st = (f"Чака пробив: аларма над ${s['buy_stop']:.2f}" + (f" до {_dm(s['valid_through'])}" if s.get("valid_through") else "")
                  if s.get("kind") == "below_pivot" and s.get("buy_stop") and not s.get("triggered") else radar_reason(c))
            out.append({"ticker": c.get("ticker"), "company": c.get("company"), "state": st, "label": c["tier"].get("label"), "why": why_here(c),
                        "price": c.get("price"), "pct_from_pivot": c.get("pct_from_pivot")})      # 22.12.2026 (Е1): цената и спрямо pivot — като на главната
    return out


def radar_setup_note(watchlist: list[dict] | None) -> str | None:
    """
    22.12.2026 (пакет 22.12, Е1): редовете на „На радара“, където одитът показва състоянието в книгите („Запис в книгата Action v2 … — не е нов вход“),
    а главната — днешния сетъп без книгите (main_page._reason: „широк стоп · 12.3%“, EXPD 01.12). Числото на главната трябва да е и тук. → ред или None.
    """
    from src import main_page
    out = []
    for c in watchlist or []:
        if is_trend(c):
            continue
        try:
            mine, aud = main_page._reason(c), radar_reason(c)
        except Exception:
            continue
        if mine and aud and mine != aud and mine not in ("—", "потвърден пробив"):
            out.append(f"{c.get('ticker')} — {mine}")
    return ("Днешният сетъп без позицията в книгите (така е на главната): " + " · ".join(out)) if out else None


def split_canslim(watchlist: list[dict]) -> tuple[list[dict], list[dict]]:
    """
    30.10.2026 (разходката, т. 9–10): Watchlist → (карти „Чака пробив“, редове „На радара“). Чака пробив: под pivot с buy-stop ниво и срок, незадействан, без запис / чакащ план
    в книгата Action (те са на радара със своята причина). Останалото — по един ред {ticker, sector, price, pct_from_pivot, reason, rs_rating, days, …} с причината от кода
    (radar_reason); без AI текст и без отделни карти. 31.10.2026: картите „Чака пробив“ са най-много config.CANSLIM_WAITING_MAX (в реда на Watchlist — най-близките до pivot);
    над тавана — ред на радара с нивото и срока (не изчезват).
    """
    waiting, radar = [], []
    for c in watchlist or []:
        setup, ai = c.get("setup") or {}, c.get("ai") or {}
        over = None
        if setup.get("kind") == "below_pivot" and setup.get("buy_stop") and not setup.get("triggered") and ai.get("watchlist_reason_type") != "existing_position":
            if len(waiting) < config.CANSLIM_WAITING_MAX:
                waiting.append(c)
                continue
            vt = setup.get("valid_through")
            over = (f"под pivot — buy-stop ${setup['buy_stop']:.2f}" + (f" до {_dm(vt)}" if vt else "")
                    + f" (извън първите {config.CANSLIM_WAITING_MAX} карти „Чака пробив“)")
        ew = c.get("earnings_warning") or {}
        radar.append({"ticker": c.get("ticker"), "sector": sector_layer.sector_label(sector_layer.sector_etf(c)) or c.get("sector"), "price": c.get("price"), "pct_from_pivot": c.get("pct_from_pivot"),
                      "reason": over or radar_reason(c), "rs_rating": c.get("rs_rating"), "days": c.get("radar_days"), "kind": setup.get("kind"),
                      "markers": c.get("markers") or [], "spinoff": c.get("spinoff_warning"), "merger": c.get("merger_target"), "earnings_unknown": enrich_mod.no_date(c),
                      "earnings": ({"date": ew["date"], "pct": ew.get("implied_move_pct")} if ew.get("date") else None)})
    return waiting, radar


# 30.10.2026 (т. 9–10): split_watchlist (карти / компактни редове, 10.10) → split_canslim (Чака пробив / На радара).


def watch_expected(brief: dict | None) -> str | None:
    """
    23.12.2026 (пакет 23.12, В1): сесията, за която цената на наблюдаван тикър (САЩ) трябва да е — bar_freshness["expected"], иначе последната сесия преди брифа. Цена от
    по-ранен ден → „⚠ към ДД.ММ“ до цената (23.12: KLAR и BLSH показваха 21.12 без предупреждение — Yahoo без цена за 22.12). Чиста функция.
    """
    b = brief or {}
    e = (b.get("bar_freshness") or {}).get("expected")
    if e:
        return str(e)[:10]
    try:
        from src import sessions as _ss
        return _ss.prev_session(str(b.get("date"))[:10]).isoformat() if b.get("date") else None
    except Exception:
        return None


def watch_since_label(rows: list | None) -> str | None:
    """04.12.2026 (Б5): „03.12 06:38 UTC (07:38 Берлин)“ — часът на предишния бриф от редовете на наблюдаваните (since_utc); стар бриф без него → None."""
    r = next((x for x in rows or [] if isinstance(x, dict) and x.get("since_utc")), None)
    if not r:
        return None
    from src import watch_monitor
    return watch_monitor.since_label(r["since_utc"], r.get("since_src"))


def volume_day_prev(day: str | None) -> dict | None:
    """22.12.2026 (пакет 22.12, Е5): сесията преди брифа е с надут обем (sessions.volume_day) → {"date", "kind", "text"}; иначе None (21.12 → 18.12)."""
    if not day:
        return None
    try:
        from src import sessions
        return sessions.volume_day(sessions.prev_session(dt.date.fromisoformat(str(day)[:10])))
    except Exception:
        return None


def half_session_prev(day: str | None) -> dict | None:
    """04.12.2026 (пакет 30.11–04.12, Б2): сесията преди брифа е съкратена → {"date", "close"} (30.11: 27.11, „13:00“); иначе None. Чиста функция."""
    if not day:
        return None
    try:
        from src import sessions
        prev = sessions.prev_session(dt.date.fromisoformat(str(day)[:10]))
        ec = sessions.early_close(prev)
        return {"date": prev.isoformat(), "close": ec} if ec else None
    except Exception:
        return None


def _macro_lines_email(lines: list | None) -> str:
    """04.12.2026 (Б1): макрото в имейла — един факт на ред, удебелените части — <b>. Без редове → "" (старите брифове — абзаците)."""
    if not lines:
        return ""
    return "".join("<div>" + "".join(f"<b>{_e(t)}</b>" if b else _e(t) for t, b in ln) + "</div>" for ln in lines)


def _money_cards(t) -> list:
    """23.12.2026 (пакет 28.12, А2): money_tile.cards() в try — паднала подредба → старият вид (редовете)."""
    try:
        from src import money_tile
        return money_tile.cards(t)
    except Exception as e:
        print(f"[render] картите на плочката BTC · цената на парите не се подредиха ({type(e).__name__}: {e}) — редовете")
        return []


def render_dashboard(brief: dict, *, closed_notice: str | None = None, publish: bool = True, as_of: dt.date | None = None,
                     generated: tuple[str, str] | None = None) -> str:
    """
    20.12.2026 (пакет 20.12): пише ДВА файла — docs/index.html (главната) и docs/audit.html (одитната); архивът — ДАТА.html и ДАТА-audit.html. Връща HTML-а на ОДИТНАТА
    (пълния текст); главната се чете от файла.
    16.10.2026 (В2а): closed_notice — банер "Борсата е затворена днес …" върху последния бриф; publish=False — пише само index.html и audit.html (без архив за деня и без
    огледалото в docs/data — денят не е бриф); as_of — датата в заглавието (датата на показания бриф).
    03.11.2026 (т. 10): generated — ("HH:MM", "CET") на сутрешния бриф, когато страницата се рендерира наново преди отварянето (иначе — сега).
    """
    today = as_of or dt.date.today()
    tpl = env.get_template("dashboard.html.j2")
    data_brief = brief                                                            # 22.12.2026 (Е6): данните (огледалото в docs/data) — без промяна
    brief = {**brief, "names": unified_names(brief)}                              # едно име на компания на двете страници (картата, иначе Wikipedia)
    _nm = brief.get("names") or {}
    global _NAME_MAP
    _NAME_MAP = _nm
    env.globals["tname"] = lambda t, company=None: short_name(t, None if _nm.get(t) else company, _nm)   # 16.11.2026 (т. 14): „R · Ryder“; 22.12 (Е6): по общата карта
    gen_time, gen_tz = generated or berlin_clock()         # един вик — часът и етикетът са от един и същи момент
    ctx = dict(
        closed_notice=closed_notice,
        recomputed_line=main_page.recomputed_line(brief),                       # 23.12.2026 (пакет 23.12-б, т. 4)
        calendar_note=None if closed_notice else brief.get("market_calendar_note"),      # 16.10.2026 (В2б): утре / в понеделник борсата не работи или затваря рано; 27.11.2026 (т. 2): в затворен ден бележката от предишния бриф („Утре (26.11)…“) е остаряла — без нея
        ep_yesterday=ep_yesterday_lines(brief),                                             # 20.12.2026: до днес — само в имейла
        preopen_news_lines=_preopen_news_lines(brief.get("preopen")), utc_hm=_utc_hm,       # 04.12.2026 (А1в)
        preopen_econ_missing=main_page.econ_missing(brief.get("preopen"), brief.get("week_calendar")) if brief.get("preopen") else None,   # 22.12.2026 (Е3)
        bls_key_line=_econ_actuals.key_line(brief),                                          # 07.12.2026: „BLS ключ: валиден / невалиден / липсва“ — без самия ключ
        trend_excluded_text=backtest_mod_trend_text(brief.get("backtest")),                  # 04.12.2026 (А2)
        preopen=brief.get("preopen"), preopen_gap=config.PREOPEN_GAP_PCT, preopen_watch_gap=config.PREOPEN_WATCH_GAP_PCT,    # 03.11.2026 (т. 10): карето преди отварянето
        date_human=f"{today.strftime('%d.%m.%Y')}, {WEEKDAYS_BG[today.weekday()]}",
        generated_at=gen_time,
        generated_tz=gen_tz,
        premarket_note=premarket_note(),
        ny_open_berlin=setup_rules.ny_time_in_berlin(today, 9, 30),            # 16.10.2026: "Проверката е отварянето (15:30 CEST / 09:30 ET)" — от часовите зони
        regime=brief["thermometer"]["regime"],
        regime_reason=brief["thermometer"]["regime_reason"],
        regime_confirm_days=config.REGIME_OFFENSIVE_CONFIRM_DAYS,                # 17.11.2026 (пакет 3)
        thermometer=_thermo_dates(brief),                                       # 17.12.2026 (пакет 17.12, А2): датата на стойността на всяка карта
        macro_brief=brief["ai_macro"]["macro_brief"],
        futures_line=_futures_line(brief),                                  # 19.10.2026: договорът и часът на цената на фючърсите (WTI …) — от кода
        put_call_line=_put_call_line(brief),                                # 16.11.2026 (т. 2): Put/Call — от кода, не от AI
        week_calendar=_week_calendar_ctx(brief.get("week_calendar"), str(brief.get("date") or today)[:10]),       # 16.11.2026 (т. 8): календарът на седмицата
        robotics=robotics_ctx(brief),                                          # 19.12.2026 (пакет 19.12, Д6)
        biotech=biotech_ctx(brief),                                            # 23.12.2026 (пакет 28.12, В6)
        group_moves=group_moves_ctx(brief),                                   # 04.12.2026 (А1а): „Движение на деня“ — най-горе
        overnight=overnight_ctx(brief.get("overnight")),                    # 18.11.2026 (спешно, т. 2): „Нощта“ — в началото
        top_themes=themes_ctx(themes_now(brief)[0]), top_themes_at=themes_now(brief)[1], top_themes_more=themes_more_now(brief), top_themes_notes=themes_notes_now(brief),     # 17.12.2026 (Б1): „Още теми“
            # 04.12.2026 (А1в): в 15:05 — обновени                       # 19.11.2026 (пакет 19.11, т. 2): „Топ теми“ — под „Нощта“
        theme_min_pub=config.THEME_MIN_PUBLISHERS, theme_min_n=config.THEME_MIN_HEADLINES,
        offering_warnings=brief.get("offering_warnings") or {},             # 16.11.2026 (т. 13): емисии на акции по тикър
        deal_buyers=brief.get("deal_buyers") or {},                         # 16.11.2026 (т. 15): купувач във висяща сделка
        qm_peak_max_below=config.QM_PEAK_MAX_BELOW_52W_PCT, qm_ret6m_min=config.QM_RET6M_MIN_PCT,   # 16.11.2026 (т. 16): правилото за лидер
        offering_lines=offering_lines(brief), offering_days=config.OFFERING_LOOKBACK_DAYS,   # 16.11.2026 (т. 13): книгите и наблюдаваните без карта
        macro_paragraphs=_paragraphs(brief["ai_macro"].get("macro_brief") or ""),   # 29.10.2026: разказът по абзаци; regime_comment е махнат
        macro_lines=brief["ai_macro"].get("lines") or None,                     # 04.12.2026 (Б1): един факт на ред, ключовите числа — удебелени
        half_session_prev=half_session_prev(brief.get("date")),
        volume_day_prev=volume_day_prev(brief.get("date")), volume_day_note=config.VOLUME_DAY_NOTE,   # 22.12.2026 (Е5): тримесечен падеж / Russell                 # 04.12.2026 (Б2): последната сесия е съкратена — обемът за деня е непълен
        sector_logic=brief["ai_macro"].get("sector_logic", []),
        fundamentals_note=fundamentals_note(brief.get("screener_status")),   # 06.11.2026 (т. 2)
        excluded_deals=excluded_deals(brief.get("deals_closed")),            # 09.11.2026 (ROKU)
        deals_pending_scan=brief.get("deals_pending_scan") or [],            # 11.11.2026 (т. 1): висящите сделки — извън QM, GLB и EP
        no_date_text=enrich_mod.NO_DATE_TEXT,                                # 06.11.2026 (т. 3)
        sector_board=brief.get("sector_board") or {}, sector_board_lag=config.SECTOR_BOARD_RANK_LAG,   # 30.10.2026 (т. 7): секторната карта от кода
        rs_dz=config.RS_WORD_DEAD_ZONE,                                          # 30.10.2026 (т. 7): мъртвата зона на RS (сиво, „в крак с пазара“)
        sector_card=brief.get("sector_card") or {},                             # 19.10.2026 (т. 18): водещите по кода; без него (стар бриф) — веригите на модела
        action=brief["action"],
        action_c=[c for c in brief["action"] if not is_trend(c)],             # 17.11.2026 (пакет 2, т. 1): „Купува се днес“ — само нивото CANSLIM
        trend=trend_rows(brief["action"], brief["watchlist"]),                # „Тренд без ръст“ — отделна подсекция
        canslim_c_min=config.CANSLIM_C_MIN_EPS_PCT,
        qm_first_bar_from=config.QM_FIRST_BAR_RULE_FROM,                       # 17.11.2026 (пакет 2, т. 3): за стар бриф без полето
        watchlist=brief["watchlist"],                                          # 30.10.2026 (т. 9–10): целият Watchlist (за „наш“ при QM / GLB — до 30.10 без компактните редове)
        waiting=split_canslim([c for c in brief["watchlist"] if not is_trend(c)])[0],                         # 30.10.2026 (т. 9–10): „Чака пробив“ — карти с buy-stop
        radar_setup_note=radar_setup_note([c for c in brief["watchlist"]                                       # 22.12.2026 (Е1): причината от главната — и в одита
                                           if c.get("ticker") in {r["ticker"] for r in split_canslim([x for x in brief["watchlist"] if not is_trend(x)])[1]}]),
        radar=split_canslim([c for c in brief["watchlist"] if not is_trend(c)])[1],                           # „На радара (N)“ — сгъната таблица, причината от кода
        watchlist_exits=brief.get("watchlist_exits") or {}, watchlist_exits_label=watchlist_exits.label(brief.get("watchlist_exits") or {}, brief.get("date") or ""),
        watchlist_exits_short=watchlist_exits.label(brief.get("watchlist_exits") or {}, brief.get("date") or "", short=True),       # 17.12.2026 (Д1)
        # v2 нови блокове
        watch=brief.get("watch", []),
        watch_earnings=brief.get("watch_earnings") or [],                       # 17.12.2026 (пакет 17.12, Б6)
        econ_yesterday=(brief.get("econ_yesterday") or {}).get("text"),          # 17.12.2026 (пакет 17.12, Б9)
        watch_enabled=config.ENABLE_WATCH_MONITOR,           # празен списък ≠ изключен модул: секцията остава с ред
        model_info=brief.get("model_info", {}),
        ai_truncations=brief.get("ai_truncations", []),
        data_warnings=brief.get("data_warnings", []),
        buy_stop_window=config.BUY_STOP_WINDOW_SESSIONS,          # пакет 1б: текстът на блока за buy-stop кандидатите
        buyable_zone_pct=config.BUYABLE_ZONE_MAX_PCT,
        splits=brief.get("splits", []),
        splits_report=brief.get("splits_report"),
        splits_min_price=config.SPLITS_MIN_PRICE,
        splits_min_cap_m=config.SPLITS_MIN_MARKET_CAP / 1e6,
        form4_line=form4_line(brief.get("insider_buying_status"), brief.get("insider_buying_positions_status"), brief.get("insider_buying_watch_status")),   # 21.10 (етап 4): видим ред и при нула; 03.11: + наблюдаваните
        glb_candidates=brief.get("glb_candidates", []),
        glb_status=brief.get("glb_status"),                           # С3 (10.10): провал срещу "няма кандидати"
        corp_excluded=brief.get("corp_excluded") or {},                # 13.10: изключени заради отделяне — ред под секциите
        eg_known_days=config.GLB_EARNINGS_GAP_KNOWN_DAYS,                       # 04.12.2026 (А10): „не се знае“ — Yahoo без отчет до толкова дни преди пробива
        glb_min_months=config.GLB_MIN_MONTHS_UNPENETRATED, glb_band_hold=f"{config.GLB_MIN_BAND_HOLD_PCT:.0f}", glb_days=config.GLB_MIN_CONSOLIDATION_DAYS,
        glb_approach=f"{config.GLB_APPROACH_PCT:.0f}", glb_vol_bars=config.GLB_VOLUME_AVG_BARS, glb_wish_replay=config.GLB_WISH_REPLAY_STATS, glb_book_name=config.GLB_CLOSE_BOOK_NAME,
        glb_wish_high_replay=config.GLB_WISH_HIGH_REPLAY_STATS, glb_wish_book_name=config.GLB_WISH_BOOK_NAME,
        glb_card_sessions=config.GLB_CARD_MAX_SESSIONS, glb_card_above=config.GLB_CARD_MAX_ABOVE_PCT,                       # 03.11.2026 (т. 13): свежестта в инфото — веднъж
        glb_market_line=glb_market_line(brief.get("qm_market")),                                                             # 03.11.2026 (т. 13, 1): QQQ спрямо SMA10 / SMA20
        # Qullamaggie (06.10): отделната секция — карти, диагностика, EP наблюдение; числата в текста са от config (една истина)
        sizing_core_js=_asset("sizing_core.js"), sizing_ui_js=_asset("sizing_ui.js"),      # 07.10: оразмеряването е в браузъра (localStorage), не в брифа
        qm_cards=brief.get("qm_breakout") or [],
        qm_diag=brief.get("qm_diag") or {},
        qm_market=brief.get("qm_market"), qm_market_line=qm_breakout.nasdaq_line(brief.get("qm_market")),     # 03.11.2026 (т. 11, 2)
        qm_ep=brief.get("qm_ep") or {},
        qm_adr_min=config.QM_ADR_MIN, qm_trigger_bars=config.QM_TRIGGER_BARS, qm_expected_stop_adr=config.QM_EXPECTED_STOP_ADR, qm_max_stop_adr=config.QM_MAX_STOP_ADR,
        qm_max_dist_adr=config.QM_MAX_DIST_ADR, qm_chase_adr=config.QM_CHASE_ADR, qm_adr_stop=config.QM_ADR_STOP,
        qm_partial_days=config.QM_PARTIAL_DAYS, qm_partial_fraction=config.QM_PARTIAL_FRACTION, qm_trail_switch=config.QM_TRAIL_ADR_SWITCH,
        qm_r_floor=f"{config.QM_R_RISK_FLOOR_ADR:g}",                    # 12.10: подът на знаменателя на R в книгата qm_breakout
        qm_replay=config.QM_REPLAY_STATS,                                  # 12.10: числата от реплея с новата формула (банерът на секцията)
        sizing_under_plan_pct=f"{config.SIZING_UNDER_PLAN_PCT:g}",              # 04.12.2026 (А8): прагът „цял брой акции — X% от плана“ (браузърът)
        qm_ep_crashed=config.QM_EP_CRASHED_RET63_PCT, insider_big_sell_pct=config.INSIDER_BIG_SELL_PCT, preopen_econ_since=config.PREOPEN_ECON_SINCE_NY, qm_ep_gap=config.QM_EP_GAP_PCT, qm_ep_neglect=config.QM_EP_NEGLECT_RET63_PCT, qm_ep_stop_adr=config.QM_EP_STOP_ADR,
        news=brief.get("news", []),
        news_window_note=news_window_note(brief.get("news_window")),     # 02.11.2026 (т. 4): прозорецът и обхватът на източниците
        news_gap_note=news_gap_note(brief.get("news_window")),           # 02.01.2027 (т. 38): дупката — от карето в 15:05
        news_meta=news_meta,                                              # 20.11.2026 (пакет 20.11, т. 1): превод, час, наши тикъри
        companies_text=companies_text,                                    # 02.01.2027 (news-0201, т. 35): тикърите от заглавието
        nov=novelty_ctx(brief),                                           # 20.11.2026 (пакет 20.11, т. 2): „Нови днес“ във всеки скрийнър
        news_sources_alert=news_sources_alert(brief.get("news_window")),      # 18.11.2026 (спешно, т. 1): празен / паднал източник — червен ред
        news_pool_note=news_pool_note(brief.get("news_window"), brief.get("news_diag")),
        news_path=news_path_note(brief.get("news_diag")),                    # 23.11.2026 (т. 1): пътят на подбора
        cash_block=cash_block(brief),                                        # 23.11.2026 (т. 5): режим Cash — картите без размер
        premarket_missing=premarket_missing(brief),                          # 27.11.2026 (т. 3): банер във всяка секция
        market_gap=market_gap_day(brief),                                    # 23.11.2026 (т. 4): ден на пазарен гап (след 15:05)     # 18.11.2026 (т. 1): какво стигна до подбора и какво падна
        news_h=news_window_hours(brief.get("news_window")), crypto_h=news_window_hours(brief.get("news_window"), "crypto_hours"),
        watch_since=watch_since_label(brief.get("watch")),                     # 04.12.2026 (Б5): прагът на „ново“ при наблюдаваните
        watch_expected=watch_expected(brief),                                 # 23.12.2026 (В1): цена от по-ранна сесия → „⚠ към ДД.ММ“
        news_books_note=main_page.books_only_note(main_page.news_books_only(brief)),   # 23.12.2026 (В3)
        base_depth_max=config.BASE_DEPTH_MAX_PCT, base_depth_stay=config.BASE_DEPTH_STAY_PCT,                       # 04.12.2026 (Б7): хистерезисът на базата и на дъното
        low52_min=config.TT_MIN_ABOVE_52W_LOW_PCT, low52_stay=config.TT_STAY_ABOVE_52W_LOW_PCT,
        pivot_below_max=config.MAX_PCT_BELOW_PIVOT, pivot_below_stay=config.MAX_PCT_BELOW_PIVOT_STAY,                 # 10.12.2026 (Б7): хистерезисът на pivot и на RS rating
        rs_rating_min=config.RS_RATING_MIN, rs_rating_stay=config.RS_RATING_STAY,
        crypto_window_note=crypto_window_note(brief.get("news_window"), (brief.get("crypto") or {}).get("pool_sources")),     # 04.11.2026 (С5)
        crypto=brief.get("crypto") or {},
        money_tile=brief.get("money_tile") or {},                      # 22.12.2026 (пакет 22.12, Ж): неутралната плочка най-горе в „Крипто“                              # 22.10.2026 (етап 4): крипто секцията
        money_cards=_money_cards(brief.get("money_tile")),                # 23.12.2026 (пакет 28.12, А2): трите карти (като термометъра)
        correlation_flags=brief.get("correlation_flags", []),
        distribution_days=brief.get("distribution_days"),
        distribution_days_status=brief.get("distribution_days_status"),
        core_inflation=(brief.get("macro") or {}).get("core_inflation"), core_inflation_series=config.CORE_PCE_SERIES,      # 10.12.2026 (В5): серията — на плочката
        pce_core=(brief.get("macro") or {}).get("pce_core"),                  # 30.10.2026 (поправки от брифа, т. 6): базов PCE — в „Информативни“
        pce_pair=_pce_pair((brief.get("macro") or {}).get("core_inflation"), (brief.get("macro") or {}).get("pce_core")),     # 11.12.2026 (пакет 11.12, Б5)
        pio_next=next_pio_release(brief.get("date") or today, brief.get("week_calendar")),   # 27.11.2026 (т. 7); 23.12 (В4): и календарът (ForexFactory / Nasdaq)
        backtest=brief.get("backtest", {}),
        mp_tile_value=main_page.tile_value,
    )
    # 20.12.2026 (пакет 20.12): от едно изчисление — две страници: главната (само сигналът) и одитната (досегашната страница — пълните детайли)
    audit = tpl.render(main=False, mp=None, **ctx)
    try:
        main_html = tpl.render(main=True, mp=main_page.for_template(brief), **ctx)
    except Exception as e:                                                             # провал само на главната → на нейно място стои пълната страница, не стара
        print(f"::warning::[render] главната не се рендерира ({type(e).__name__}: {e}) — index.html е одитната версия")
        main_html = audit
    config.DOCS_DIR.mkdir(exist_ok=True)
    (config.DOCS_DIR / "index.html").write_text(main_html, encoding="utf-8")
    (config.DOCS_DIR / "audit.html").write_text(audit, encoding="utf-8")
    if not publish:
        return audit
    archive = config.DOCS_DIR / "archive"
    archive.mkdir(exist_ok=True)
    day = today.isoformat()
    (archive / f"{day}.html").write_text(main_html.replace('href="audit.html"', f'href="{day}-audit.html"'), encoding="utf-8")
    (archive / f"{day}-audit.html").write_text(audit.replace('href="index.html"', f'href="{day}.html"'), encoding="utf-8")
    _publish_history(data_brief)
    return audit


_SPLIT_BADGE_EMAIL = {"position": "📌", "watch": "🔎"}


def _split_when(s: dict) -> str:
    """'11.08 · след 5 дни' — същият текст като badge-а на dashboard-а."""
    d = s.get("days_to_split")
    date = s.get("date") or ""
    dm = f"{date[8:10]}.{date[5:7]}" if len(date) >= 10 else ""
    if d is None:
        rel = ""
    elif d == 0:
        rel = "днес"
    elif d == 1:
        rel = "утре"
    elif d > 1:
        rel = f"след {d} дни"
    else:
        rel = f"преди {-d} {'ден' if d == -1 else 'дни'}"
    return " · ".join(x for x in (dm, rel) if x)


def ep_yesterday_lines(brief: dict) -> list[str]:
    """
    EP гаповете от предишната сесия срещу отварянето — after-hours и от карето в 09:05 Ню Йорк. До 20.12.2026 редът беше само в имейла; имейлът вече е от главната, затова е под
    „Дневникът на EP“ в одитната страница. Чиста функция.
    """
    log, out = (brief.get("qm_ep") or {}).get("log") or {}, []
    pct = lambda v: f"{v:+.1f}%"
    held = lambda y: "издържа" if y.get("held") else "не издържа"
    for key, what, gap in (("yesterday", "AH срещу отваряне", "ah_gap_pct"), ("yesterday_pm", "премаркет в 09:05 Ню Йорк", "pm_gap_pct")):
        rows = [y for y in log.get(key) or [] if isinstance(y.get(gap), (int, float)) and isinstance(y.get("open_gap_pct"), (int, float))]
        if not rows:
            continue
        cells = [f"{y['ticker']} {pct(y[gap])} → {'отваряне ' if key == 'yesterday_pm' else ''}{pct(y['open_gap_pct'])} ({held(y)})"
                 + (f" → затваряне {pct(y['close_pct'])}" if y.get("close_pct") is not None else "") for y in rows]
        out.append(f"{_session_word(rows[0].get('gap_session'), brief.get('date'))}, {what}: " + "; ".join(cells) + ".")
    return out



def render_email(brief: dict) -> str:
    """
    Сутрешният имейл — от данните на ГЛАВНАТА страница (main_page.for_template; 20.12.2026, пакет 20.12): шапката, движението на деня, нощта, темите, новините, макрото,
    календарът, новите карти и сплитовете + линк. Подробностите (излезлите, радарът, фундаментите, книгите) — само в одитната страница. Шаблонът — templates/main/email.html.j2.
    """
    from markupsafe import Markup
    today = dt.date.today()
    brief = {**brief, "names": unified_names(brief)}                              # 22.12.2026 (Е6): едно име — както на страниците
    global _NAME_MAP
    _NAME_MAP = brief["names"]
    mp = main_page.for_template(brief)
    regime = brief["thermometer"]["regime"]
    # v2 · компактна секция „Сигнали днес" (Секции 3.3 + 3.4) — само ако има данни
    # FIX 2026-09-27: заглавието казваше "30 дни", а списъкът е само текущата
    # седмица; + сплитовете на отворени позиции/наблюдавани, както на dashboard-а
    sr = brief.get("splits_report") or {}
    sp = (sr.get("rows") if sr else brief.get("splits", []))[:6]
    sp_prio = sr.get("priority", [])
    signals_rows = ""
    if sp_prio:
        pr_txt = ", ".join(
            f'{_SPLIT_BADGE_EMAIL.get(s.get("badge"), "")} {_e(s["ticker"])}'
            f'{(" " + _e(s["ratio"])) if s.get("ratio") else ""} · {_e(_split_when(s))}' for s in sp_prio)
        signals_rows += (
            '<div style="margin-bottom:6px"><span style="color:#6b7280">Сплитове на отворени позиции / наблюдавани:</span> '
            f'<span style="font-family:monospace;color:#b45309">{pr_txt}</span></div>')
    if sp:
        sp_txt = ", ".join(
            f'{_e(s["ticker"])}{(" " + _e(s["ratio"])) if s.get("ratio") else ""}'
            f'{(" " + _SPLIT_BADGE_EMAIL[s["badge"]]) if s.get("badge") in _SPLIT_BADGE_EMAIL else ""}'
            for s in sp)
        signals_rows += (
            '<div><span style="color:#6b7280">Сплитове тази седмица:</span> '
            f'<span style="font-family:monospace;color:#111827">{sp_txt}</span></div>')
    signals_block = (
        f'<tr><td style="padding:8px 28px 14px;font-size:12.5px;color:#374151;'
        f'border-top:1px solid #f3f4f6">{signals_rows}</td></tr>' if signals_rows else "")

    # Значими новини (news_aggregator) — преди останалия макро анализ
    _skip = set((mp.get("news_books") or {}).get("skip") or [])                    # 23.12.2026 (В3): тикър само от книгите — само в одита
    news = [n for n in brief.get("news", []) if n.get("headline") not in _skip][:8]
    news_block = ""
    if news:
        link = lambda n: n.get("link") if isinstance(n.get("link"), str) and n["link"].startswith(("https://", "http://")) else None
        items = "".join(
            f'<li style="margin-bottom:6px">'
            + (f'<a href="{_e(link(n))}" style="color:#111827;font-weight:bold">{_e(n.get("headline",""))}</a>' if link(n)      # 29.10.2026: заглавието е линк към статията
               else f'<b>{_e(n.get("headline",""))}</b>')                                         # 15.10.2026: дословно от източника
            + (f'<span style="color:#6b7280;font-size:12px"> · {_e(also_text(n))}</span>'   # 30.10.2026: само броят, без линкове; 17.12.2026 (Д8): издателите, не заглавията
               if also_text(n) else "")
            + (f'<span style="color:#6b7280"> — {_e(n["why"])}</span>' if n.get("why") else "")      # 06.11.2026 (т. 8): „защо“ може да е празно
            + news_meta_email(n) + "</li>" for n in news)
        news_block = (
            '<tr><td style="padding:16px 28px 4px">'
            '<div style="font-size:12px;text-transform:uppercase;letter-spacing:1px;'
            'color:#6b7280;font-weight:bold;margin-bottom:8px">Значими новини</div>'
            + "".join(f'<div style="color:#b45309;font-size:12px;margin-bottom:6px">⚠ {_e(w)}</div>' for w in (mp["warn"]["news"] if not (
                (news_path_note(brief.get("news_diag")) or {}).get("level") == "warn") else []))
            + (f'<div style="color:#b45309;font-size:12px;margin-bottom:6px">⚠ {_e(_np["text"])}</div>'           # 23.11.2026 (т. 1): пътят на подбора
               if (_np := news_path_note(brief.get("news_diag"))) and _np["level"] == "warn" else "")
            + f'<ul style="margin:0;padding-left:18px;font-size:13px;color:#111827;line-height:1.5">{items}</ul>'
            '</td></tr>')

    elif mp["warn"]["news"]:                                                          # без новини заради провал — казва се
        news_block = ('<tr><td style="padding:16px 28px 4px;font-size:12px;color:#b45309"><b>Значими новини</b>'
                      + "".join(f"<div>⚠ {_e(w)}</div>" for w in mp["warn"]["news"]) + "</td></tr>")
    ai = brief.get("ai_macro") or {}
    macro = _macro_lines_email(ai.get("lines")) or "<br><br>".join(_e(x) for x in _paragraphs(ai.get("macro_brief") or "")) or _e(ai.get("macro_brief"))
    return env.get_template("main/email.html.j2").render(
        mp=mp, date=today.strftime("%d.%m.%Y"), weekday=WEEKDAYS_BG[today.weekday()], regime=regime, url=config.DASHBOARD_URL,
        color={"Offensive": "#0e9f6e", "Defensive": "#d97706", "Cash": "#dc2626"}[regime], calendar_note=brief.get("market_calendar_note"),
        robotics=Markup(_robotics_email(brief)), news=Markup(news_block), macro=Markup(macro), splits=Markup(signals_block)).strip()

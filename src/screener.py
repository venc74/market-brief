"""
Слой 3: Скрининг на акции.
Двустепенен процес заради rate limits:
  1. Технически филтър върху целия универс (batch download, евтино)
  2. Фундаментален CANSLIM филтър само върху оцелелите (Ticker.info, скъпо)

Универс: S&P 500 + Nasdaq-100 + S&P MidCap 400 (Wikipedia списъци),
филтрирани по цена ≥ $10 и mcap ≥ $500M (Секция 8).
"""
from __future__ import annotations
import io
import json
import datetime as dt
import time
import requests
import pandas as pd
import yfinance as yf

import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
import config
from src import sessions as _sessions               # 20.10.2026: без частичния днешен бар (cut_today)
from src import net_utils
from src import setup_rules
from src import trade_levels

UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36"}

# Състоянието на последния technical_screen(): {"ok", "kind" (ok/partial/spy_failed/no_history/universe_empty), "reason",
# "universe", "with_history", "batches", "batches_failed"} — main.py го превръща в предупреждение в брифа.
LAST_STATUS: dict = {}
# 20.10.2026 (етап 3б): тикър → {"result": passed | criteria | small | unavailable | not_checked, "text"} от последния fundamental_screen — причината за изхода (explain_exits)
# и банерът за неизтеглени фундаменти. Пробното пускане на 20.10: LLY (технически преминат) — "fundamentals LLY failed: curl: (28) … 935065 ms" → отпадна с общия текст.
LAST_FUNDAMENTALS: dict[str, dict] = {}
LAST_FUND_INPUT: dict[str, dict] = {}   # 17.12.2026 (пакет 17.12, В6): входните редове на fundamental_screen (копие) — за третия опит


# ──────────────────────────────────────────────────────────────────────────
# Универс
# ──────────────────────────────────────────────────────────────────────────
# 30.10.2026 (разходката, т. 7): GICS секторът на всеки тикър от универса — от същите таблици в Wikipedia (колона "GICS Sector"), без нова заявка; за лидерите в секторната карта
LAST_UNIVERSE_SECTOR: dict[str, str] = {}
LAST_UNIVERSE_EXCLUDED: dict[str, dict] = {}             # 09.11.2026 (ROKU): извадените от универса — приключила сделка / делистване (spinoff_watch.closed_tickers)
LAST_NO_TRADE: list[str] = []                           # 09.11.2026: последният бар без реална търговия (обем 0) — не стига до кандидатите
LAST_UNIVERSE_INDUSTRY: dict[str, str] = {}              # 06.11.2026 (пакет 05–06.11, т. 10): GICS Sub-Industry от таблиците на S&P 500 и S&P 400 — за етикета „секторен отскок“ при EP
LAST_UNIVERSE_NAME: dict[str, str] = {}                  # 16.11.2026 (пакет 16.11, т. 14): името на компанията — колоната „Security“ (S&P 500 / 400) или „Company“ (Nasdaq-100)


# 30.10.2026: какво върна всеки източник на универса в този run — {име: {name, n, min, ok, reason, url}}. build_universe се вика няколко пъти в run-а (скрийнър, breadth,
# QM, GLB, опциите) — пази се най-лошото (най-малко тикъри): банерът (data_warnings) казва, ако в някое от тях източникът е липсвал.
LAST_UNIVERSE_SOURCES: dict[str, dict] = {}


def _wiki_table(url: str, column: str) -> tuple[list[str], str | None]:
    """(тикърите от таблицата с колоната, причина при провал): страницата не се зареди / няма таблица с колоната. "." → "-" (BRK.B → BRK-B); GICS — в LAST_UNIVERSE_SECTOR."""
    try:
        html = requests.get(url, timeout=30, headers=UA).text
        tables = pd.read_html(io.StringIO(html))
    except Exception as e:
        return [], f"страницата не се зареди ({type(e).__name__}: {e})"
    for t in tables:
        if column in t.columns:
            syms = [str(s).replace(".", "-").strip() for s in t[column].tolist()]
            if "GICS Sector" in t.columns:
                LAST_UNIVERSE_SECTOR.update({sym: str(sec).strip() for sym, sec in zip(syms, t["GICS Sector"].tolist()) if isinstance(sec, str)})
            if "GICS Sub-Industry" in t.columns:
                LAST_UNIVERSE_INDUSTRY.update({sym: str(sub).strip() for sym, sub in zip(syms, t["GICS Sub-Industry"].tolist()) if isinstance(sub, str)})
            namecol = next((c for c in ("Security", "Company") if c in t.columns), None)          # 16.11.2026 (т. 14)
            if namecol:
                LAST_UNIVERSE_NAME.update({sym: str(n).strip() for sym, n in zip(syms, t[namecol].tolist()) if isinstance(n, str) and sym not in LAST_UNIVERSE_NAME})
            return syms, None
    return [], f"на страницата няма таблица с колона „{column}“"


def _wiki_tickers(url: str, column: str) -> list[str]:
    syms, why = _wiki_table(url, column)
    if why:
        print(f"[screener] universe fetch failed {url}: {why}")
    return syms


def build_universe() -> list[str]:
    """
    S&P 500 + Nasdaq-100 + S&P 400 от Wikipedia (config.UNIVERSE_SOURCES). 30.10.2026: на 09.07.2026 таблицата на Nasdaq-100 беше преместена в „List of NASDAQ-100
    companies“ и до 30.10 универсът тихо беше без нея — _wiki_tickers връщаше [] без ред в лога (колоната я нямаше, изключение нямаше). Сега всеки източник — в
    LAST_UNIVERSE_SOURCES; празен или под минимума → ред „⚠“ в лога и банер в брифа.
    """
    lists = []
    for src in config.UNIVERSE_SOURCES:
        syms, why = _wiki_table(src["url"], src["column"])
        n = len(set(syms))
        if why is None and n < src["min"]:
            why = f"{n} тикъра (очаквани поне {src['min']})"
        if why:
            print(f"[screener] ⚠ универс: {src['name']} — {why}")
        prev = LAST_UNIVERSE_SOURCES.get(src["name"])
        if prev is None or n < prev["n"]:
            LAST_UNIVERSE_SOURCES[src["name"]] = {"name": src["name"], "n": n, "min": src["min"], "ok": why is None, "reason": why, "url": src["url"]}
        lists.append(syms)
    universe = sorted(set().union(*lists))
    # 09.11.2026 (спешна поправка, ROKU): приключила сделка / делистване — вън от универса на всички модули (скрийнър, лидерите на секторите, QM, GLB, EP, преди отварянето).
    # Wikipedia още ги държи няколко дни, а Yahoo дава последния реален бар (ROKU, 06.11: 11.5 млн акции) — без това тикърът е „жив“.
    try:
        from src import spinoff_watch
        closed = spinoff_watch.closed_tickers()
    except Exception as e:
        print(f"[screener] ⚠ приключилите сделки не се прочетоха: {type(e).__name__}: {e}")
        closed = {}
    LAST_UNIVERSE_EXCLUDED.clear()
    LAST_UNIVERSE_EXCLUDED.update({t: closed[t] for t in universe if t in closed})
    if LAST_UNIVERSE_EXCLUDED:
        universe = [t for t in universe if t not in closed]
        print(f"[screener] извън универса (приключила сделка / делистване): {', '.join(sorted(LAST_UNIVERSE_EXCLUDED))}")
    per = ", ".join(f"{src['name']} {len(set(x))}" for src, x in zip(config.UNIVERSE_SOURCES, lists))
    print(f"[screener] универс: {len(universe)} тикъра ({per})")
    return universe




# 11.11.2026 (т. 2): универсът за деня — един списък за всички модули и за обновяването в 15:05
LAST_DAY_UNIVERSE: dict = {}              # {"date", "source": "cache" / "built", "n"} от последния day_universe
LAST_SCAN_EXCLUDED: dict[str, dict] = {}  # 11.11.2026 (т. 1): висящите сделки, извадени от скенерите (QM, GLB, EP, 15:05) — {тикър: {buyer, announced}}
_DAY_MEMO: dict = {}


def universe_cache_path() -> pathlib.Path:
    return pathlib.Path(config.DATA_DIR) / config.UNIVERSE_CACHE_NAME


def day_universe(today=None, save: bool = True) -> list[str]:
    """
    11.11.2026 (т. 2): универсът за деня — build_universe() веднъж; списъкът, секторите / индустриите и статусът на източниците се пазят в
    config.DATA_DIR/universe.json и всички следващи извиквания за същия ден (в процеса и в другия job — обновяването в 15:05, записът на опциите) четат него.
    До 10.11 сутрешният бриф теглеше Wikipedia 4 пъти (термометър, скрийнинг, GLB, QM), а 15:05 — още веднъж. Приключилите сделки се вадят и при четене.
    Graceful: повреден / стар файл → build_universe(); провал на записа → ред в лога.
    """
    day = str(today or dt.date.today())[:10]
    if _DAY_MEMO.get("date") == day and _DAY_MEMO.get("tickers"):
        tickers = list(_DAY_MEMO["tickers"])
        src = "memo"
    else:
        tickers, src = None, "built"
        try:
            d = json.loads(universe_cache_path().read_text(encoding="utf-8"))
            if d.get("date") == day and d.get("tickers"):
                tickers, src = list(d["tickers"]), "cache"
                LAST_UNIVERSE_SOURCES.clear(); LAST_UNIVERSE_SOURCES.update(d.get("sources") or {})
                LAST_UNIVERSE_SECTOR.update(d.get("sector") or {}); LAST_UNIVERSE_INDUSTRY.update(d.get("industry") or {}); LAST_UNIVERSE_NAME.update(d.get("name") or {})
        except Exception:
            tickers = None
        if tickers is None:
            tickers = build_universe()
            if save and tickers:
                try:
                    universe_cache_path().write_text(json.dumps({"date": day, "built_at_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                                                                 "n": len(tickers), "tickers": tickers, "sources": LAST_UNIVERSE_SOURCES,
                                                                 "sector": {t: LAST_UNIVERSE_SECTOR[t] for t in tickers if t in LAST_UNIVERSE_SECTOR},
                                                                 "industry": {t: LAST_UNIVERSE_INDUSTRY[t] for t in tickers if t in LAST_UNIVERSE_INDUSTRY},
                                                                 "name": {t: LAST_UNIVERSE_NAME[t] for t in tickers if t in LAST_UNIVERSE_NAME}},
                                                                ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
                except Exception as e:
                    print(f"[screener] универсът за деня не се записа: {type(e).__name__}: {e}")
        _DAY_MEMO.update(date=day, tickers=list(tickers))
    if src != "built":                                                              # приключилите сделки — и върху записания списък
        try:
            from src import spinoff_watch
            closed = spinoff_watch.closed_tickers()
        except Exception:
            closed = {}
        LAST_UNIVERSE_EXCLUDED.clear(); LAST_UNIVERSE_EXCLUDED.update({t: closed[t] for t in tickers if t in closed})
        tickers = [t for t in tickers if t not in closed]
    LAST_DAY_UNIVERSE.clear(); LAST_DAY_UNIVERSE.update(date=day, source=src, n=len(tickers))
    if src == "cache":
        print(f"[screener] универс: {len(tickers)} тикъра — записаният за {day} (data/{config.UNIVERSE_CACHE_NAME})")
    return tickers


def scan_universe(today=None) -> list[str]:
    """
    11.11.2026 (т. 1): универсът на скенерите извън CANSLIM — Kullamägi, GLB, EP, обновяването в 15:05: day_universe() без висящите сделки (data/deal_state.json,
    „pending“). Цел на придобиване не е сетъп (цената следва офертата) — CART на 11.11 беше в QM и в Momentum GLB. CANSLIM ги пази с етикет „deal“ (без Action).
    """
    u = day_universe(today)
    try:
        from src import spinoff_watch
        pend = spinoff_watch.pending_tickers()
    except Exception as e:
        print(f"[screener] ⚠ висящите сделки не се прочетоха: {type(e).__name__}: {e}")
        pend = {}
    LAST_SCAN_EXCLUDED.clear(); LAST_SCAN_EXCLUDED.update({t: pend[t] for t in u if t in pend})
    if LAST_SCAN_EXCLUDED:
        print(f"[screener] извън скенерите (висяща сделка): {', '.join(sorted(LAST_SCAN_EXCLUDED))}")
    return [t for t in u if t not in pend]
# ──────────────────────────────────────────────────────────────────────────
# Стъпка 1: Технически филтър (върху целия универс)
# ──────────────────────────────────────────────────────────────────────────
LAST_RS_SCORES: dict[str, float] = {}      # rs_score на всички тикъри с история в последния technical_screen

# Праговете на RS линията в _evaluate_technicals ("new_high" ≥ 99.9% от 52-седмичния максимум, "near_high" ≥ 97%, иначе "lagging" → кандидатът отпада). Същите стойности ползва
# explain_exclusion; test_buystop_book_state.py сверява двете върху реални данни, за да не се разминат.
RS_LINE_NEW_HIGH, RS_LINE_NEAR_HIGH = 0.999, config.RS_LINE_ENTER
RS_LINE_STAY = config.RS_LINE_STAY                       # 09.10: оставане при хистерезис (вход ≥ RS_LINE_NEAR_HIGH, оставане ≥ RS_LINE_STAY)
LAST_RS_HELD: set[str] = set()                           # тикърите със състояние от предишния run (за explain_exclusion) в последния run_screen
LAST_RS_EVALUATED: set[str] = set()                      # тикърите с данни в последния technical_screen (останалите пазят състоянието си)
LAST_BAR_DATES: dict[str, str] = {}                      # 16.10.2026: последната дата с бар на всеки тикър в последния technical_screen (bar_freshness.universe — застоял бар)
MISSED_SESSIONS: list[str] = []                             # 23.12.2026 (пакет 23.12, А6): сесиите, които предишният бриф не видя (main ги задава) — промяната им за груповото движение
LAST_MISSED_CHG: dict[str, dict] = {}                       # {сесия: {тикър: %}} (и SPY) — по същите дневни бари като LAST_DAY_CHG
LAST_DAY_CHG: dict[str, dict] = {}                        # 04.12.2026 (пакет 30.11–04.12, А1а): {тикър: {"date", "pct"}} — последното затваряне спрямо предишното (груповото движение; и "SPY")
LAST_TREND: dict[str, dict] = {}                          # 30.10.2026 (т. 7): над / под 50DMA и 200DMA и промяната за 1 месец на всеки тикър в последния technical_screen — за лидерите в секторната карта



def _missed_chg(close, sym: str) -> None:
    """23.12.2026 (пакет 23.12, А6): промяната на sym за всяка пропусната сесия (затварянето ѝ спрямо предишния бар) → LAST_MISSED_CHG[сесия][sym]. Без бар за сесията — нищо."""
    for m in MISSED_SESSIONS:
        try:
            dates = [d.date().isoformat() for d in close.index]
            if m in dates:
                k = dates.index(m)
                if k >= 1 and float(close.iloc[k - 1]) > 0 and close.iloc[k] == close.iloc[k]:
                    LAST_MISSED_CHG.setdefault(m, {})[sym] = round((float(close.iloc[k]) / float(close.iloc[k - 1]) - 1) * 100, 2)
        except Exception:
            pass

def load_rs_state(path=None) -> set[str]:
    """Тикърите, преминали техническия списък при предишния успешен run (data/screener_rs_state.json); липсващ/повреден файл → празно множество (чист старт), никога изключение."""
    import json
    try:
        data = json.loads(pathlib.Path(path or config.RS_LINE_STATE_FILE).read_text(encoding="utf-8"))
        return {str(t) for t in data.get("tickers") or []}
    except FileNotFoundError:
        return set()
    except Exception as e:
        print(f"[screener] състоянието на RS линията е нечетимо ({type(e).__name__}: {e}) — чист старт")
        return set()


def next_rs_state(prev: set[str], survivors: set[str], evaluated: set[str]) -> set[str]:
    """Новото състояние: оцелелите днес + тикърите от предишното състояние, за които днес няма данни (паднала партида не бива да ги изхвърля към единния праг)."""
    return set(survivors) | {t for t in prev if t not in evaluated}


def save_rs_state(tickers: set[str], today: str, path=None) -> None:
    import json
    p = pathlib.Path(path or config.RS_LINE_STATE_FILE)
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"updated": today, "enter": config.RS_LINE_ENTER, "stay": config.RS_LINE_STAY, "tickers": sorted(tickers)}, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception as e:
        print(f"[screener] състоянието на RS линията не се записа: {type(e).__name__}: {e}")

_TT_TEXT = {
    "stage2_price_above_ma150": "цената е под 30-седмичната MA",
    "stage2_ma150_rising": "30-седмичната MA не расте",
    "price_above_ma200": "цената е под 200DMA",
    "ma150_above_ma200": "150DMA не е над 200DMA",
    "ma200_rising": "200DMA не расте",
    "ma50_above_ma150_ma200": "50DMA не е над 150/200DMA",
    "price_above_ma50": "цената е под 50DMA",
    "above_52w_low": f"цената не е поне {config.TT_MIN_ABOVE_52W_LOW_PCT:g}% над 52-седмичния минимум",
    "near_52w_high": f"цената е повече от {config.TT_MAX_BELOW_52W_HIGH_PCT:g}% под 52-седмичния максимум",
}


def explain_exclusion(sym: str, df: pd.DataFrame, spy: pd.Series, rs_scores: dict[str, float] | None = None, held: bool = False) -> str | None:
    """
    Защо тикърът НЕ е в днешния технически списък — първият филтър от _evaluate_technicals (в същия ред), с числата. None = технически филтри преминати (отпадането е по-късно: RS rating,
    CANSLIM фундаментите или лимитът). Само обяснение за показване (книгата показва "излезе от скрийнъра: …" до реда на жив запис); не решава нищо и не вика мрежа. Пакет 1б, 07.10: EXPD,
    изпълнен на 05.10, изчезна на 07.10 без следа — RS линията падна от 97.6% на 95.9% от максимума (праг 97%).
    """
    try:
        if df is None or len(df) < 260:
            return f"по-малко от 260 дневни бара история ({0 if df is None else len(df)})"
        close, high = df["Close"], df["High"]
        price = float(close.iloc[-1])
        if price < config.MIN_PRICE:
            return f"цена ${price:.2f} под минимума ${config.MIN_PRICE:g}"
        ma150 = close.rolling(config.WEINSTEIN_MA_WEEKS * 5).mean(); ma50 = close.rolling(50).mean(); ma200 = close.rolling(200).mean()
        tt = trend_template_checks(price, float(ma50.iloc[-1]), float(ma150.iloc[-1]), float(ma200.iloc[-1]),
                                   ma150_prev=float(ma150.iloc[-21]), ma200_prev=float(ma200.iloc[-1 - config.TT_MA200_RISING_BARS]),
                                   high52=float(high.iloc[-252:].max()), low52=float(df["Low"].iloc[-252:].min()), held=held)
        required = list(tt) if config.TREND_TEMPLATE_ENABLED else ["stage2_price_above_ma150", "stage2_ma150_rising"]
        failed = [k for k in required if not tt[k]]
        if failed:
            lo = float(df["Low"].iloc[-252:].min())
            txt = {**_TT_TEXT, "above_52w_low": (f"цената е {(price / lo - 1) * 100:.1f}% над 52-седмичния минимум < {low52_limit(held):g}%"     # 04.12.2026 (Б7): с числото
                                                 + (f" (оставане по хистерезис; вход ≥ {config.TT_MIN_ABOVE_52W_LOW_PCT:g}%)" if held and config.TT_BASE_HYSTERESIS else ""))}
            return "trend template: " + "; ".join(txt[k] for k in failed)
        rs = (close / spy.reindex(close.index).ffill()).dropna().iloc[-252:]
        now, top = float(rs.iloc[-1]), float(rs.max())
        limit = RS_LINE_STAY if held else RS_LINE_NEAR_HIGH
        if now < top * limit:
            return (f"RS линия {now / top * 100:.1f}% от 52-седмичния максимум < {limit * 100:.0f}%"
                    + (f" (оставане по хистерезис; вход ≥ {RS_LINE_NEAR_HIGH * 100:.0f}%)" if held else ""))
        pivot = compute_pivot(high)
        pct = (price / pivot - 1) * 100
        if pct < -pivot_limit(held):                                           # 10.12.2026 (Б7): тикър от предишния списък — до MAX_PCT_BELOW_PIVOT_STAY
            return (f"цената е {abs(pct):.1f}% под pivot ${pivot:.2f} (над допустимите {pivot_limit(held):g}%"
                    + (f"; оставане по хистерезис; вход ≤ {config.MAX_PCT_BELOW_PIVOT:g}%)" if held and config.TT_BASE_HYSTERESIS else ")"))
        base_high = float(high.iloc[-config.PIVOT_BASE_BARS:].max()); base_low = float(close.iloc[-config.PIVOT_BASE_BARS:].min())
        depth = (base_high - base_low) / base_high * 100
        if depth > depth_limit(held):                                         # 04.12.2026 (Б7): тикър от предишния списък — до BASE_DEPTH_STAY_PCT
            return (f"база с дълбочина {depth:.1f}% (над {depth_limit(held):g}%"
                    + (f"; оставане по хистерезис; вход ≤ {config.BASE_DEPTH_MAX_PCT:g}%)" if held and config.TT_BASE_HYSTERESIS else ")"))
        if rs_scores and config.TREND_TEMPLATE_ENABLED and len(rs_scores) >= config.RS_RATING_MIN_UNIVERSE:
            own = rs_score(close)
            if own is not None:
                rating = rs_ratings({**rs_scores, sym: own}).get(sym)
                if rating is not None and rating < rs_min(held):                 # 10.12.2026 (Б7): тикър от предишния списък — до RS_RATING_STAY
                    return (f"RS rating {rating} < {rs_min(held):g}"
                            + (f" (оставане по хистерезис; вход ≥ {config.RS_RATING_MIN:g})" if held and config.TT_BASE_HYSTERESIS else ""))
        return None
    except Exception as e:
        return f"не може да се обясни ({type(e).__name__})"


def _frame_for(data: pd.DataFrame, sym: str, n_tickers: int) -> pd.DataFrame:
    """Колоните на ЕДИН тикър от резултата на yf.download — при няколко тикъра (тикър, поле); при един yfinance връща ту (тикър, поле), ту плоски колони (зависи от версията)."""
    if isinstance(data.columns, pd.MultiIndex):
        if sym in data.columns.get_level_values(0):
            return data[sym]
        if sym in data.columns.get_level_values(1):
            return data.xs(sym, axis=1, level=1)
        raise KeyError(sym)
    if n_tickers == 1:
        return data
    raise KeyError(sym)


def explain_exits(tickers: list[str]) -> dict[str, str]:
    """
    {тикър: причина} за тикъри с жив запис в книгата, които ги няма в днешния списък: един SPY + една партида от Yahoo. Технически филтри преминати → отпадане по-късно
    (CANSLIM фундаменти/лимит); без данни → "няма ценови данни". Graceful: провал на тегленето → {}.
    """
    out: dict[str, str] = {}
    if not tickers:
        return out
    try:
        spy = _sessions.cut_today(yf.download("SPY", period="2y", progress=False, auto_adjust=config.SCREENER_AUTO_ADJUST))["Close"]
        if isinstance(spy, pd.DataFrame):
            spy = spy.iloc[:, 0]
        spy = spy.dropna()
        data = _sessions.cut_today(yf.download(list(tickers), period="2y", progress=False, auto_adjust=config.SCREENER_AUTO_ADJUST, group_by="ticker", threads=True))
        for sym in tickers:
            try:
                df = _frame_for(data, sym, len(tickers)).dropna()
            except Exception:
                df = None
            if df is None or not len(df):
                out[sym] = "няма ценови данни"
                continue
            fund = LAST_FUNDAMENTALS.get(sym) or {}
            out[sym] = (explain_exclusion(sym, df, spy, LAST_RS_SCORES, held=sym in LAST_RS_HELD)
                        or (f"техническите филтри са преминати; {fund['text']}" if fund.get("text")        # 20.10.2026: каква е причината при фундаментите, не "или … или"
                            else "техническите филтри са преминати — отпаднал по-късно (CANSLIM фундаментите или лимитът на финалистите)"))
    except Exception as e:
        print(f"[screener] причините за излизане от списъка не се смятаха: {type(e).__name__}: {e}")
    return out


def technical_screen(universe: list[str], batch_size: int = 100, held: set[str] | None = None, seed_prev: bool = False) -> list[dict]:
    """
    Прилага: Weinstein Stage 2 + Minervini trend template (+ RS rating ≥ 70 във втория
    проход), RS Line близо до връх, цена ≥ $10,
    наличие на консолидация (proxy за база), близост до pivot (най-много 5% под;
    над pivot — вкл. extended — се пази, класифицира се в setup_rules).
    """
    # FIX 2026-10-03 (пакет 2 т.6): паднал Yahoo не сваля run-а. Празният yf.download("SPY") даваше KeyError на
    # ["Close"] още на първия ред; сега → [] + причина в LAST_STATUS (main.py я показва в брифа като предупреждение,
    # за да не се чете празният списък като "днес няма сетъпи"). Провалените партиди се броят (batches_failed).
    LAST_STATUS.clear()
    LAST_STATUS.update(ok=False, kind="", reason="", universe=len(universe), with_history=0,
                       batches=0, batches_failed=0)
    held = set(held or ())                                       # 09.10: хистерезис на RS линията — тикърите от предишния успешен run остават до RS_LINE_STAY
    LAST_RS_HELD.clear(); LAST_RS_HELD.update(held)
    LAST_RS_EVALUATED.clear()
    LAST_NO_TRADE.clear()
    LAST_BAR_DATES.clear()
    LAST_TREND.clear()
    # втори преглед (10.10.2026): seed_prev — състоянието липсва (първи run / изтрит файл) → предишният технически списък се гради от СЪЩИТЕ данни
    # без последния бар (правилото за вход, RS rating върху вчерашните доходности); днешният ред на всеки тикър се избира по него. Без нова заявка.
    prev_survivors: list[dict] = []
    prev_scores: dict[str, float] = {}
    variants: dict[str, tuple] = {}
    try:
        spy = _sessions.cut_today(yf.download("SPY", period="2y", progress=False, auto_adjust=config.SCREENER_AUTO_ADJUST))["Close"]
        if isinstance(spy, pd.DataFrame):
            spy = spy.iloc[:, 0]
        spy = spy.dropna()
        LAST_DAY_CHG.clear()
        LAST_MISSED_CHG.clear()
        _missed_chg(spy, "SPY")
        if len(spy) >= 2 and _sessions.one_session(spy.index[-2], spy.index[-1]):                    # 04.12.2026 (А1а): SPY за същия ден; 24.12 (gap-2412): само спрямо предишната сесия
            LAST_DAY_CHG["SPY"] = {"date": spy.index[-1].date().isoformat(), "pct": round((float(spy.iloc[-1]) / float(spy.iloc[-2]) - 1) * 100, 2), "close": float(spy.iloc[-1])}
        if len(spy) == 0:
            raise ValueError("Yahoo върна празна история за SPY")
    except Exception as e:
        LAST_STATUS.update(kind="spy_failed", reason=f"{type(e).__name__}: {e}")
        print(f"[screener] ⚠ няма SPY история — технически филтър пропуснат ({LAST_STATUS['reason']})")
        return []

    survivors = []
    rs_scores: dict[str, float] = {}          # ВСИЧКИ тикъри с история — основата на RS перцентила
    for i in range(0, len(universe), batch_size):
        batch = universe[i:i + batch_size]
        LAST_STATUS["batches"] += 1
        try:
            data = _sessions.cut_today(yf.download(batch, period="2y", progress=False,
                                                   auto_adjust=config.SCREENER_AUTO_ADJUST, group_by="ticker", threads=True))
        except Exception as e:
            LAST_STATUS["batches_failed"] += 1
            print(f"[screener] batch {i} failed: {e}")
            continue

        for sym in batch:
            try:
                df = data[sym].dropna() if len(batch) > 1 else data.dropna()
                if len(df):
                    LAST_BAR_DATES[sym] = df.index[-1].date().isoformat()
                if len(df) >= 200:
                    c = df["Close"]
                    last = float(c.iloc[-1])
                    LAST_TREND[sym] = {"above_50": last > float(c.iloc[-50:].mean()), "above_200": last > float(c.iloc[-200:].mean()),
                                       "chg_1m_pct": round((last / float(c.iloc[-22]) - 1) * 100, 1)}          # 1 месец = 21 сесии (както карето „Контекст“)
                _missed_chg(c, sym)                                                                      # 23.12.2026 (А6): и пропуснатите сесии
                if len(c) >= 2 and float(c.iloc[-2]) > 0 and _sessions.one_session(c.index[-2], c.index[-1]):     # 04.12.2026 (А1а): дневната промяна; 24.12 (gap-2412): без два дни в едно
                    LAST_DAY_CHG[sym] = {"date": c.index[-1].date().isoformat(), "pct": round((float(c.iloc[-1]) / float(c.iloc[-2]) - 1) * 100, 2), "close": float(c.iloc[-1])}   # 22.12.2026 (В4): + close
                score = rs_score(df["Close"])
                if score is not None:
                    rs_scores[sym] = score
                LAST_RS_EVALUATED.add(sym)
                if seed_prev:
                    pdf = df.iloc[:-1]
                    ps = rs_score(pdf["Close"])
                    if ps is not None:
                        prev_scores[sym] = ps
                    pr = _evaluate_technicals(sym, pdf, spy)
                    if pr:
                        prev_survivors.append(pr)
                    variants[sym] = (score, _evaluate_technicals(sym, df, spy), _evaluate_technicals(sym, df, spy, held=True))
                    continue
                if "Volume" in df and len(df) and not float(df["Volume"].iloc[-1] or 0) > 0:     # 09.11.2026: последният бар без реална търговия — не е кандидат
                    LAST_NO_TRADE.append(sym)
                    continue
                row = _evaluate_technicals(sym, df, spy, held=True) if sym in held else _evaluate_technicals(sym, df, spy)
                if row:
                    row["rs_score"] = None if score is None else round(score, 4)
                    survivors.append(row)
            except Exception:
                continue
        time.sleep(1)  # не дразним Yahoo

    LAST_STATUS["with_history"] = len(rs_scores)
    LAST_STATUS["no_trade"] = list(LAST_NO_TRADE)                        # 09.11.2026
    LAST_STATUS["excluded_deals"] = sorted(LAST_UNIVERSE_EXCLUDED)        # 09.11.2026 (ROKU)
    # 20.10.2026 (етап 3б): тикъри БЕЗ НИТО ЕДИН бар (Yahoo не върна нищо, без грешка в партидата) — отделно от късата история (нов листинг, структурно); банерът мери първото
    no_bars = sorted(set(universe) - set(LAST_BAR_DATES))
    LAST_STATUS.update(with_bars=len(universe) - len(no_bars), no_bars_n=len(no_bars), no_bars=no_bars[:30])
    LAST_RS_SCORES.clear(); LAST_RS_SCORES.update(rs_scores)           # за explain_exclusion: перцентилът на RS rating е спрямо СЪЩИЯ универс на този run
    if universe and not rs_scores:
        LAST_STATUS.update(kind="no_history", reason="нито един тикър от универса не върна ценова история")
        print(f"[screener] ⚠ {LAST_STATUS['reason']} ({LAST_STATUS['batches_failed']} от {LAST_STATUS['batches']} партиди с грешка)")
    elif not universe:
        LAST_STATUS.update(kind="universe_empty", reason="списъкът с тикъри (Wikipedia) е празен")
    else:
        LAST_STATUS.update(ok=True, kind="partial" if LAST_STATUS["batches_failed"] else "ok")
    if seed_prev:
        seeded = {r["ticker"] for r in apply_rs_rating(prev_survivors, prev_scores)}
        LAST_RS_HELD.clear(); LAST_RS_HELD.update(seeded)
        for sym, (score, r_new, r_held) in variants.items():
            row = r_held if sym in seeded else r_new
            if row:
                row["rs_score"] = None if score is None else round(score, 4)
                survivors.append(row)
        print(f"[screener] хистерезис на RS линията: състоянието липсва → изградено от историята (предишната сесия): {len(seeded)} тикъра")
    before = len(survivors)
    survivors = apply_rs_rating(survivors, rs_scores)          # т.9: втори проход — RS перцентил в универса
    print(f"[screener] технически филтър: {before} оцелели, {len(survivors)} с RS rating "
          f">= {config.RS_RATING_MIN:g} ({len(rs_scores)} тикъра в универса за перцентила)")
    return survivors


def trend_template_checks(price: float, ma50: float, ma150: float, ma200: float, *,
                          ma150_prev: float, ma200_prev: float,
                          high52: float, low52: float, held: bool = False) -> dict[str, bool]:
    """
    Пакет 1, т.9 (2026-10-03): Weinstein Stage 2 + Minervini trend template — чиста функция
    върху числа. Първите две проверки са старата Stage 2 (цена над покачваща се 30-седмична
    MA); останалите са критериите на Минервини. RS rating-ът (т.8 на шаблона) не е тук —
    изисква целия универс, виж apply_rs_rating().
    """
    return {
        "stage2_price_above_ma150": price > ma150,
        "stage2_ma150_rising": ma150 > ma150_prev,
        "price_above_ma200": price > ma200,
        "ma150_above_ma200": ma150 > ma200,
        "ma200_rising": ma200 > ma200_prev,
        "ma50_above_ma150_ma200": ma50 > ma150 and ma50 > ma200,
        "price_above_ma50": price > ma50,
        "above_52w_low": price >= low52 * (1 + low52_limit(held) / 100),        # 04.12.2026 (Б7): тикър от предишния списък (held) — до TT_STAY_ABOVE_52W_LOW_PCT
        "near_52w_high": price >= high52 * (1 - config.TT_MAX_BELOW_52W_HIGH_PCT / 100),
    }


def low52_limit(held: bool = False) -> float:
    """04.12.2026 (Б7): прагът „X% над 52-седмичното дъно“ — за вход 30%, за тикър от предишния технически списък (held) — TT_STAY_ABOVE_52W_LOW_PCT."""
    return config.TT_STAY_ABOVE_52W_LOW_PCT if (held and config.TT_BASE_HYSTERESIS) else config.TT_MIN_ABOVE_52W_LOW_PCT


def pivot_limit(held: bool = False) -> float:
    """10.12.2026 (пакет 10.12, Б7): най-много X% под pivot — за вход MAX_PCT_BELOW_PIVOT (5%), за тикър от предишния технически списък (held) — MAX_PCT_BELOW_PIVOT_STAY."""
    return config.MAX_PCT_BELOW_PIVOT_STAY if (held and config.TT_BASE_HYSTERESIS) else config.MAX_PCT_BELOW_PIVOT


def rs_min(held: bool = False) -> float:
    """10.12.2026 (Б7): долната граница на RS rating — за вход RS_RATING_MIN (70), за тикър от предишния технически списък (held) — RS_RATING_STAY."""
    return config.RS_RATING_STAY if (held and config.TT_BASE_HYSTERESIS) else config.RS_RATING_MIN


def depth_limit(held: bool = False) -> float:
    """04.12.2026 (Б7): най-дълбоката база — за вход BASE_DEPTH_MAX_PCT (35%), за тикър от предишния технически списък (held) — BASE_DEPTH_STAY_PCT."""
    return config.BASE_DEPTH_STAY_PCT if (held and config.TT_BASE_HYSTERESIS) else config.BASE_DEPTH_MAX_PCT


def rs_score(close: pd.Series) -> float | None:
    """
    Претеглена 12-месечна доходност: 40% последното тримесечие + по 20% за всяко от трите
    преди него (тримесечие = config.RS_QUARTER_BARS сесии). None при недостатъчна история
    или невалидни цени.
    """
    q = config.RS_QUARTER_BARS
    if close is None or len(close) < 4 * q + 1:
        return None
    c = close.to_numpy(dtype=float)
    pts = [c[-1 - k * q] for k in range(5)]
    if any(x != x or x <= 0 for x in pts):
        return None
    rets = [pts[i] / pts[i + 1] - 1 for i in range(4)]
    return float(sum(w * r for w, r in zip(config.RS_RATING_WEIGHTS, rets)))


def rs_ratings(scores: dict[str, float]) -> dict[str, int]:
    """
    Перцентил (1–100) на rs_score в целия универс: ранг × 100 / N, закръглен НАДОЛУ (рейтинг
    70 = поне 70% от универса са на или под този тикър), със средния ранг при равни
    стойности. Целочислена аритметика — граничните стойности не зависят от float шум.
    """
    s = pd.Series(scores, dtype=float).dropna()
    if s.empty:
        return {}
    n = len(s)
    return {k: max(1, int(v * 100 / n + 1e-9)) for k, v in s.rank(method="average").items()}


def apply_rs_rating(rows: list[dict], scores: dict[str, float]) -> list[dict]:
    """
    Слага row["rs_rating"] (перцентил в универса) и — при TREND_TEMPLATE_ENABLED — маха
    редовете под RS_RATING_MIN. Универс под RS_RATING_MIN_UNIVERSE тикъра с данни →
    рейтингът не е надежден: не се смята, филтърът се пропуска, предупреждение в лога.
    """
    if len(scores) < config.RS_RATING_MIN_UNIVERSE:
        print(f"[screener] ⚠ RS rating: само {len(scores)} тикъра с история "
              f"(< {config.RS_RATING_MIN_UNIVERSE}) — рейтингът не е надежден, филтърът е пропуснат")
        for r in rows:
            r["rs_rating"] = None
        return rows
    ratings = rs_ratings(scores)
    out = []
    for r in rows:
        r["rs_rating"] = ratings.get(r["ticker"])
        lim = rs_min(bool(r.get("tech_held")))                             # 10.12.2026 (Б7): тикър от предишния списък (row["tech_held"]) — до RS_RATING_STAY
        if config.TREND_TEMPLATE_ENABLED and (r["rs_rating"] is None or r["rs_rating"] < lim):
            continue
        r["rs_rating_held"] = bool(config.TREND_TEMPLATE_ENABLED and r["rs_rating"] < config.RS_RATING_MIN)
        out.append(r)
    return out


def compute_pivot(high: pd.Series) -> float:
    """
    FIX 2026-10-02 (пакет 1, т.1): pivot = най-високият High на базата БЕЗ
    последните config.PIVOT_EXCLUDE_LAST_BARS бара. Преди беше max(High[-65:]) —
    включваше сигналния бар, затова close <= pivot винаги и "пробив" не съществуваше.
    Базата е PIVOT_BASE_BARS бара, завършващи на сигналния бар; последните N се
    изключват (N=0 връща старото поведение).
    """
    n = config.PIVOT_EXCLUDE_LAST_BARS
    window = high.iloc[-config.PIVOT_BASE_BARS:(-n if n else None)]
    return float(window.max())


def _evaluate_technicals(sym: str, df: pd.DataFrame, spy: pd.Series, held: bool = False) -> dict | None:
    if len(df) < 260:
        return None
    close, volume, high = df["Close"], df["Volume"], df["High"]
    price = float(close.iloc[-1])

    if price < config.MIN_PRICE:
        return None

    # ── Weinstein Stage 2 + Minervini trend template (пакет 1, т.9) ──────
    # Една обща проверка: Stage 2 (цена над покачваща се 30-седмична MA = 150 сесии) е
    # първата част на шаблона, не отделен филтър; шаблонът добавя 200DMA, 50DMA и
    # позицията в 52-седмичния диапазон. RS rating (перцентил в целия универс) се
    # прилага след първия проход — виж technical_screen / apply_rs_rating.
    ma150 = close.rolling(config.WEINSTEIN_MA_WEEKS * 5).mean()
    ma50_s = close.rolling(50).mean()
    ma200_s = close.rolling(200).mean()
    low52 = float(df["Low"].iloc[-252:].min())
    high52 = float(high.iloc[-252:].max())
    tt = trend_template_checks(
        price, float(ma50_s.iloc[-1]), float(ma150.iloc[-1]), float(ma200_s.iloc[-1]),
        ma150_prev=float(ma150.iloc[-21]),
        ma200_prev=float(ma200_s.iloc[-1 - config.TT_MA200_RISING_BARS]),
        high52=high52, low52=low52, held=held)
    required = list(tt) if config.TREND_TEMPLATE_ENABLED else [
        "stage2_price_above_ma150", "stage2_ma150_rising"]      # изключен шаблон = само старата Stage 2
    if not all(tt[k] for k in required):
        return None

    # ── RS Line: на или близо до 52-седмичен максимум (рамките 3%) ───────
    aligned_spy = spy.reindex(close.index).ffill()
    rs = (close / aligned_spy).dropna()
    rs_52w = rs.iloc[-252:]
    rs_now, rs_max = float(rs_52w.iloc[-1]), float(rs_52w.max())
    # хистерезис (09.10): нов тикър влиза от RS_LINE_NEAR_HIGH (97%), а такъв от предишния run (held) остава до RS_LINE_STAY (94%)
    rs_status = ("new_high" if rs_now >= rs_max * RS_LINE_NEW_HIGH
                 else "near_high" if rs_now >= rs_max * (RS_LINE_STAY if held else RS_LINE_NEAR_HIGH)
                 else "lagging")
    if rs_status == "lagging":
        return None
    rs_held = rs_now < rs_max * RS_LINE_NEAR_HIGH               # допуснат САМО заради хистерезиса (между 94% и 97%)

    # ── База: pivot = най-високият High на базата БЕЗ последните N бара ──
    # pct_from_pivot вече може да е ПОЛОЖИТЕЛЕН (пробив). Над +BUYABLE_ZONE_MAX_PCT
    # ("extended") кандидатът НЕ се отхвърля — остава за Watchlist ("не гони"),
    # сортиран най-отзад (виж run_screen). Под pivot — най-много MAX_PCT_BELOW_PIVOT.
    pivot = compute_pivot(high)
    pct_from_pivot = (price / pivot - 1) * 100      # <0 = под pivot, >0 = над (пробив)
    if pct_from_pivot < -pivot_limit(held):           # твърде дълбоко под; 10.12.2026 (Б7): тикър от предишния списък — до MAX_PCT_BELOW_PIVOT_STAY
        return None
    pivot_held = pct_from_pivot < -config.MAX_PCT_BELOW_PIVOT     # допуснат САМО заради хистерезиса (между 5% и 7% под pivot)

    # ── Дълбочина на базата: проста класификация на формацията ──────────
    # спрямо ПЪЛНИЯ 13-седмичен връх (включва последните бара), като досега —
    # филтърът за качество на базата не е част от промяната на pivot-а
    base_high = float(high.iloc[-config.PIVOT_BASE_BARS:].max())
    base_low = float(close.iloc[-config.PIVOT_BASE_BARS:].min())
    depth = (base_high - base_low) / base_high * 100
    if depth > depth_limit(held):                       # счупена структура; 04.12.2026 (Б7): тикър от предишния списък — до BASE_DEPTH_STAY_PCT
        return None
    depth_held = depth > config.BASE_DEPTH_MAX_PCT              # допуснат САМО заради хистерезиса (CROX 02.12: 35.1%)
    low_held = bool(config.TREND_TEMPLATE_ENABLED and price < low52 * (1 + config.TT_MIN_ABOVE_52W_LOW_PCT / 100))   # под 30% над дъното — само заради хистерезиса
    # 2026-10-03 (пакет 4а т.6): кодът мери САМО дълбочина (връх − най-ниско затваряне за 13 седмици),
    # не разпознава форма — затова етикетът е честното "база X% дълбочина", не "cup with handle"/
    # "flat base" (прагове 15/30 нямаха връзка с реалната формация).
    base_type = f"база {depth:.1f}% дълбочина"

    # ── Обем ─────────────────────────────────────────────────────────────
    avg_vol_50 = float(volume.iloc[-50:].mean())
    last_vol = float(volume.iloc[-1])
    vol_ratio = last_vol / avg_vol_50 if avg_vol_50 else 0
    breakout_volume = vol_ratio >= config.BREAKOUT_VOLUME_MULT

    ma50 = float(ma50_s.iloc[-1])
    ma200 = float(ma200_s.iloc[-1])

    # FIX 2026-10-03 (пакет 1, т.3): структурен low = най-ниският Low на последните
    # STOP_STRUCT_LOOKBACK_BARS бара (сигналният бар е включен) — основата на стопа
    # в sizing.position_plan_v2 и на проверката "твърде разтегнато" в setup_rules.
    struct_low = float(df["Low"].iloc[-config.STOP_STRUCT_LOOKBACK_BARS:].min())

    return {
        "ticker": sym, "price": round(price, 2), "pivot": round(pivot, 2),
        "pct_from_pivot": round(pct_from_pivot, 2),
        "pivot_bars_excluded": config.PIVOT_EXCLUDE_LAST_BARS,
        "base_type": base_type, "base_depth_pct": round(depth, 1),
        "weinstein_stage": 2,
        "rs_status": rs_status,
        "rs_line_pct": round(rs_now / rs_max * 100, 1), "rs_held": rs_held,
        "low52_held": low_held, "depth_held": depth_held,                      # 04.12.2026 (Б7): задържан по хистерезиса на дъното / на базата
        "pivot_held": pivot_held, "tech_held": bool(held),                    # 10.12.2026 (пакет 10.12, Б7): задържан по хистерезиса на pivot; tech_held — от предишния списък (за RS rating)
        "ma50": round(ma50, 2), "ma200": round(ma200, 2),
        "above_ma50": price > ma50, "above_ma200": price > ma200,
        "avg_volume_50d": int(avg_vol_50), "last_volume": int(last_vol),
        "volume_ratio": round(vol_ratio, 2), "breakout_volume": breakout_volume,
        "base_low": round(base_low, 2),
        "struct_low": round(struct_low, 2),
        # 07.10.2026 (стоп и размер): ADR% за 20 бара (формулата на Qullamaggie) — основата на предупреждението "стопът е в нормалния дневен шум"; само информация
        "adr_pct": trade_levels.adr_pct(high, df["Low"]),
        # т.9: позицията в 52-седмичния диапазон (за показване); rs_score/rs_rating се слагат
        # във втория проход на technical_screen
        "pct_above_52w_low": round((price / low52 - 1) * 100, 1),
        "pct_below_52w_high": round((1 - price / high52) * 100, 1),
        "trend_template_applied": config.TREND_TEMPLATE_ENABLED,
    }


# ──────────────────────────────────────────────────────────────────────────
# Стъпка 2: Фундаментален CANSLIM филтър (само върху оцелелите)
# ──────────────────────────────────────────────────────────────────────────
# 10.11.2026 (т. 7): кешът на фундаментите — полетата на .info, които трябват на fundamental_screen; валиден до следващия отчет (config.FUNDAMENTALS_CACHE_*)
_FUND_FIELDS = ("marketCap", "sharesOutstanding", "currentPrice", "regularMarketPrice", "earningsQuarterlyGrowth", "revenueGrowth", "returnOnEquity",
                "longName", "sector", "industry", "longBusinessSummary", "trailingPE", "forwardPE", "trailingEps", "forwardEps", "debtToEquity",
                "heldPercentInstitutions", "targetMeanPrice", "shortPercentOfFloat", "sharesShort", "shortRatio",
                "earningsTimestamp", "earningsTimestampStart", "earningsTimestampEnd", "isEarningsDateEstimate")
LAST_FUND_CACHE: dict = {}          # {"hits", "requests", "stored", "entries"} от последния fundamental_screen


def fund_cache_path() -> pathlib.Path:
    return pathlib.Path(config.DATA_DIR) / config.FUNDAMENTALS_CACHE_NAME


def load_fund_cache() -> dict:
    """{тикър: {fetched, next_report, info}}; липсващ / повреден файл → {} (graceful)."""
    try:
        d = json.loads(fund_cache_path().read_text(encoding="utf-8"))
        return d.get("tickers") or {} if isinstance(d, dict) else {}
    except Exception:
        return {}


def save_fund_cache(cache: dict, today: dt.date) -> None:
    """
    Записва валидните записи и — от 27.11.2026 (уикенд пакет, т. 6) — изтеклите до config.FUNDAMENTALS_STALE_MAX_DAYS: те са „последните известни“ при празен .info.
    Провал на записа — ред в лога, не чупи run-а.
    """
    try:
        keep = {t: e for t, e in sorted(cache.items()) if fund_cache_valid(e, today) or fund_cache_stale(e, today)}
        fund_cache_path().write_text(json.dumps({"version": 1, "saved": today.isoformat(), "tickers": keep}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    except Exception as e:
        print(f"[screener] кешът на фундаментите не се записа: {type(e).__name__}: {e}")


def next_report_date(info: dict, today: dt.date) -> str | None:
    """
    Датата на следващия отчет от същия .info отговор: earningsTimestampStart (очакваният), иначе earningsTimestamp — само ако е СЛЕД днес (по Ню Йорк).
    Реално (07.10, CORT): earningsTimestamp = 29.07 (последният), earningsTimestampStart = 04.11 (следващият). Без бъдеща дата → None (не се кешира).
    """
    for k in ("earningsTimestampStart", "earningsTimestamp"):
        v = info.get(k)
        if isinstance(v, (int, float)) and v > 1e9:
            d = pd.Timestamp(v, unit="s", tz="UTC").tz_convert("America/New_York").date()
            if d > today:
                return d.isoformat()
    return None


def fund_cache_valid(entry: dict | None, today: dt.date) -> bool:
    """Валиден: строго преди деня на отчета и не по-стар от config.FUNDAMENTALS_CACHE_MAX_DAYS."""
    try:
        return bool(entry) and today.isoformat() < entry["next_report"] and (today - dt.date.fromisoformat(entry["fetched"])).days <= config.FUNDAMENTALS_CACHE_MAX_DAYS
    except Exception:
        return False


def fund_cache_stale(entry: dict | None, today: dt.date) -> bool:
    """27.11.2026 (т. 6): запис с .info, изтекъл (отчетът мина или е стар), но до config.FUNDAMENTALS_STALE_MAX_DAYS — годен като „последните известни“ с датата им."""
    try:
        return bool(entry and (entry.get("info") or {}).get("marketCap")) and (today - dt.date.fromisoformat(entry["fetched"])).days <= config.FUNDAMENTALS_STALE_MAX_DAYS
    except Exception:
        return False


def live_book_tickers() -> set:
    """27.11.2026 (т. 6): тикърите с жив запис в книгите (чакащ / отворен / с трейлинг) — те не изпадат от радара заради грешка в данните. Провал → празно."""
    try:
        from src import backtest
        return {r.get("ticker") for r in backtest.book_records(None, statuses=("pending", "open", "trailing")) if r.get("ticker")}
    except Exception as e:
        print(f"[screener] живите записи в книгите не се прочетоха: {type(e).__name__}: {e}")
        return set()


def info_from_cache(entry: dict, price: float | None) -> dict:
    """
    .info от кеша; пазарната капитализация и P/E — от днешната цена (sharesOutstanding × цена; цена / EPS), ако ги има; иначе от деня на тегленето.
    """
    info = dict(entry.get("info") or {})
    p0 = info.get("currentPrice") or info.get("regularMarketPrice")
    if price:
        if info.get("sharesOutstanding"):
            info["marketCap"] = info["sharesOutstanding"] * price
        elif info.get("marketCap") and p0:
            info["marketCap"] = info["marketCap"] * price / p0
        if (info.get("trailingEps") or 0) > 0:
            info["trailingPE"] = price / info["trailingEps"]
        if (info.get("forwardEps") or 0) > 0:
            info["forwardPE"] = price / info["forwardEps"]
    return info


def _yf_fresh_crumb() -> None:
    """04.12.2026 (А5): нов cookie / crumb за следващата заявка на yfinance (YfData е сингълтон; полетата са вътрешни — провал → нищо, повторният опит върви и така)."""
    try:
        from yfinance.data import YfData
        d = YfData()
        d._cookie, d._crumb = None, None
    except Exception as e:
        print(f"[screener] нов crumb: {type(e).__name__}: {e}")


def fundamental_screen(candidates: list[dict], max_checks: int = 60, today: dt.date | None = None, cache: dict | None = None, live: set | None = None,
                       info_retry: bool | None = None) -> list[dict]:
    """
    CANSLIM фундаментите (Yahoo .info) за кандидатите по реда им (RS — setup_rules.fundamentals_priority).
    10.11.2026 (т. 7): с кеша (config.FUNDAMENTALS_CACHE) тикър с валиден запис се оценява без заявка, където и да е в списъка; max_checks (60) е таванът
    само на НОВИТЕ заявки — за първите непокрити от кеша. Всеки успешен отговор с бъдеща дата на отчета влиза в кеша. cache — за тестове (без файла).
    04.12.2026 (пакет 30.11–04.12, А5): празен .info / грешка → ПОВТОРЕН ОПИТ преди стария кеш — след целия цикъл, след config.FUNDAMENTALS_RETRY_WAIT_SEC и с нов
    cookie / crumb на yfinance (на 02.12 и 03.12 нито една нова заявка не мина — 5 от 5 и 10 от 10; yfinance сам опитва веднъж с другата cookie стратегия, затова веднагашен
    повтор би бил същият). Чак след втория неуспех — последните известни от кеша, иначе „няма данни“. Причината на всеки неуспех — LAST_STATUS["fundamentals_errors"].
    """
    passed = []
    LAST_FUNDAMENTALS.clear()
    LAST_FUND_INPUT.clear(); LAST_FUND_INPUT.update({r["ticker"]: dict(r) for r in candidates if r.get("ticker")})     # 17.12.2026 (В6)
    today = today or dt.date.today()
    use_cache = config.FUNDAMENTALS_CACHE
    from_file = cache is None
    cache = (load_fund_cache() if use_cache else {}) if cache is None else cache
    hits = requests_n = stored = stale_n = missing_kept = 0
    live = live_book_tickers() if live is None else set(live)
    order = {r["ticker"]: i for i, r in enumerate(candidates)}
    retry: list[dict] = []                                           # 04.12.2026 (А5): празен .info / грешка на първия опит — за втория
    errors: dict[str, str] = {}
    retry_on = config.FUNDAMENTALS_INFO_RETRY if info_retry is None else info_retry       # 17.12.2026 (В6): третият опит — без вътрешния втори

    def process(row: dict, final: bool) -> None:
        nonlocal hits, requests_n, stored, stale_n, missing_kept
        sym = row["ticker"]
        entry = cache.get(sym) if use_cache else None
        cached = fund_cache_valid(entry, today)
        if not cached and requests_n >= max_checks and not final:
            LAST_FUNDAMENTALS[sym] = {"result": "not_checked", "text": f"извън първите {max_checks} за проверка на фундаментите (CANSLIM)"}
            return
        try:
            if cached:
                info = info_from_cache(entry, row.get("price"))
                hits += 1
            else:
                if not final:
                    requests_n += 1
                tk = yf.Ticker(sym)
                try:
                    info = net_utils.fetch_with_timeout(lambda: tk.info) or {}
                except Exception as e:
                    errors[sym] = f"{type(e).__name__}: {str(e)[:80]}"
                    if retry_on and not final:
                        retry.append(row)
                        return
                    raise
                if not info.get("marketCap"):
                    errors.setdefault(sym, "празен отговор")
                    if retry_on and not final:
                        retry.append(row)
                        return
                else:
                    errors.pop(sym, None)
                nr = next_report_date(info, today) if use_cache and info.get("marketCap") else None
                if nr:
                    cache[sym] = {"fetched": today.isoformat(), "next_report": nr, "info": {k: info.get(k) for k in _FUND_FIELDS if info.get(k) is not None}}
                    stored += 1

            mcap = info.get("marketCap") or 0
            if not mcap and fund_cache_stale(entry, today):          # 27.11.2026 (т. 6): празен .info → последните известни от кеша, с датата им
                info, mcap = info_from_cache(entry, row.get("price")), (entry.get("info") or {}).get("marketCap") or 0
                info = {**info, "marketCap": info.get("marketCap") or mcap}
                mcap = info["marketCap"]
                row["fundamentals_asof"] = entry["fetched"]
                stale_n += 1
            if not mcap:                                             # 20.10.2026: празен .info (таймаут / Yahoo не върна) — не е оценен, не е "малка компания"
                LAST_FUNDAMENTALS[sym] = {"result": "unavailable", "text": "фундаментите (Yahoo .info) не се изтеглиха днес — празен отговор" + (" и при повторния опит" if final else "")
                                          + "; CANSLIM не е проверен"}
                if sym in live:                                     # 27.11.2026 (т. 6): отворена позиция не изпада от радара заради грешка в данните
                    row.update({"company": row.get("company") or sym, "sector": row.get("sector") or "Unknown", "industry": row.get("industry") or "",
                                "eps_growth_yoy": None, "revenue_growth_yoy": None, "roe": None, "data_missing": "данни липсват (Yahoo .info — празен отговор, без запис в кеша)"})
                    passed.append(row)
                    missing_kept += 1
                return
            if mcap < config.MIN_MARKET_CAP:
                LAST_FUNDAMENTALS[sym] = {"result": "small", "text": f"пазарна капитализация ${mcap / 1e9:.1f} млрд под прага ${config.MIN_MARKET_CAP / 1e9:g} млрд"}
                return

            eps_g = (info.get("earningsQuarterlyGrowth") or 0) * 100
            rev_g = (info.get("revenueGrowth") or 0) * 100
            roe = (info.get("returnOnEquity") or 0) * 100

            # Минимум 2 от 3 CANSLIM критерия + нито един дълбоко негативен.
            # info полетата на Yahoo са непълни — твърд AND би убил всичко.
            checks = [eps_g >= config.MIN_EPS_GROWTH_YOY,
                      rev_g >= config.MIN_REVENUE_GROWTH_YOY,
                      roe >= config.MIN_ROE]
            if sum(checks) < 2 or eps_g < 0:
                # 26.10.2026: earningsQuarterlyGrowth е ръстът на нетната печалба, не EPS от отчета — честният етикет
                LAST_FUNDAMENTALS[sym] = {"result": "criteria", "text": (f"CANSLIM: нетна печалба г/г {eps_g:+.0f}% (Yahoo), приходи {rev_g:+.0f}%, ROE {roe:.0f}% — {sum(checks)} от 3 критерия"
                                                                         + (" (нужни 2)" if sum(checks) < 2 else "") + (", нетната печалба спада" if eps_g < 0 else ""))}
                return

            row.update({
                "company": info.get("longName") or sym,
                "sector": info.get("sector") or "Unknown",
                "industry": info.get("industry") or "",
                "business_summary": (info.get("longBusinessSummary") or "")[:600],
                "market_cap": mcap,
                "eps_growth_yoy": round(eps_g, 1),
                "revenue_growth_yoy": round(rev_g, 1),
                "roe": round(roe, 1),
                "pe": info.get("trailingPE"),
                "forward_pe": info.get("forwardPE"),
                "debt_to_equity": info.get("debtToEquity"),
                "inst_ownership_pct": round((info.get("heldPercentInstitutions") or 0) * 100, 1),
                "analyst_target": info.get("targetMeanPrice"),
                # short interest данни (Секция 3.5) — директно от info
                "short_pct_float": round((info.get("shortPercentOfFloat") or 0) * 100, 2),
                "shares_short": info.get("sharesShort"),
                "short_ratio_dtc": info.get("shortRatio"),   # days to cover
            })
            passed.append(row)
            LAST_FUNDAMENTALS[sym] = {"result": "passed", "text": "", **({"asof": row["fundamentals_asof"]} if row.get("fundamentals_asof") else {})}
            if not cached:
                time.sleep(0.5)
        except Exception as e:
            print(f"[screener] fundamentals {sym} failed: {e}")
            errors.setdefault(sym, f"{type(e).__name__}: {str(e)[:80]}")
            LAST_FUNDAMENTALS[sym] = {"result": "unavailable", "text": f"фундаментите (Yahoo .info) не се изтеглиха днес ({type(e).__name__}"
                                      + (", и при повторния опит" if final else "") + ") — CANSLIM не е проверен"}
            if sym in live:                                         # 27.11.2026 (т. 6)
                row.update({"company": row.get("company") or sym, "sector": row.get("sector") or "Unknown", "industry": row.get("industry") or "",
                            "eps_growth_yoy": None, "revenue_growth_yoy": None, "roe": None, "data_missing": f"данни липсват (Yahoo .info — {type(e).__name__})"})
                passed.append(row)
                missing_kept += 1
            return

    for row in candidates:
        process(row, final=False)
    retried, recovered = len(retry), 0
    if retry:                                                        # 04.12.2026 (А5): вторият опит — след паузата и с нов cookie / crumb
        print(f"[screener] фундаменти: {len(retry)} без данни на първия опит ({', '.join(r['ticker'] for r in retry)}) — повторен опит след "
              f"{config.FUNDAMENTALS_RETRY_WAIT_SEC} с")
        time.sleep(config.FUNDAMENTALS_RETRY_WAIT_SEC)
        _yf_fresh_crumb()
        for row in retry:
            process(row, final=True)
            recovered += LAST_FUNDAMENTALS.get(row["ticker"], {}).get("result") in ("passed", "small", "criteria") and row["ticker"] not in errors
        passed.sort(key=lambda r: order.get(r["ticker"], 0))
        print(f"[screener] фундаменти: повторният опит върна {recovered} от {retried}")

    LAST_STATUS["fundamentals_checked"] = hits + requests_n
    LAST_STATUS["fundamentals_cache"] = {"hits": hits, "requests": requests_n, "stored": stored, "stale": stale_n, "missing_kept": missing_kept,   # 10.11.2026 (т. 7); 27.11.2026 (т. 6)
                                         "retried": retried, "recovered": recovered}                                                              # 04.12.2026 (А5)
    LAST_STATUS["fundamentals_errors"] = {t: errors[t] for t in sorted(errors)}                     # 04.12.2026 (А5): причината — за диагнозата на следващия ден
    LAST_STATUS["fundamentals_done_ts"] = time.time()                                                # 17.12.2026 (В6): кога свърши (третият опит — поне N с по-късно)
    LAST_FUND_CACHE.clear(); LAST_FUND_CACHE.update(hits=hits, requests=requests_n, stored=stored, entries=len(cache))
    if use_cache and from_file and (stored or hits):
        save_fund_cache(cache, today)
    if use_cache:
        print(f"[screener] фундаменти: {hits} от кеша, {requests_n} нови заявки (таван {max_checks}), {stored} нови в кеша")
    # 06.11.2026 (пакет 05–06.11, т. 2): кои не се проверяват заради тавана — броят и тези с най-висок RS (ред в брифа)
    # 10.11.2026 (т. 7): непроверените — без запис в кеша и след тавана на новите заявки
    rest = sorted([r for r in candidates if LAST_FUNDAMENTALS.get(r["ticker"], {}).get("result") == "not_checked"], key=lambda r: -(r.get("rs_rating") or 0))
    LAST_STATUS["fundamentals_not_checked"] = {"n": len(rest), "max": max_checks, "top": [{"ticker": r["ticker"], "rs_rating": r.get("rs_rating")} for r in rest[:config.FUNDAMENTALS_NOT_CHECKED_SHOW]]}
    LAST_STATUS["fundamentals_unavailable"] = sorted(t for t, v in LAST_FUNDAMENTALS.items() if v["result"] == "unavailable")
    print(f"[screener] CANSLIM филтър: {len(passed)} финалисти"
          + (f"; фундаментите не се изтеглиха за {LAST_STATUS['fundamentals_unavailable']}" if LAST_STATUS["fundamentals_unavailable"] else ""))
    return passed


def third_attempt(today: dt.date | None = None, sleep=time.sleep, fresh_crumb=None) -> dict:
    """
    17.12.2026 (пакет 17.12, В6; решение от 11.12): ТРЕТИ опит за фундаментите на тикърите без данни и след втория — по-късно в пускането (main го вика след новините
    и макрото, поне config.FUNDAMENTALS_THIRD_TRY_MIN_SEC след втория). Дневната статистика (LAST_FUNDAMENTALS / LAST_STATUS) се пази; върнатите се отбелязват
    („третият опит в HH:MM UTC“), а fundamentals_cache["third"] = {tried, recovered, passed, time_utc}. → {"tried", "recovered", "passed": [редове, минали CANSLIM]}.
    Отворените позиции, които пак са без данни, не се връщат (вече са в кандидатите с „данни липсват“).
    """
    import copy as _copy
    un = list(LAST_STATUS.get("fundamentals_unavailable") or [])
    rows = [dict(LAST_FUND_INPUT[t]) for t in un if t in LAST_FUND_INPUT]
    if not config.FUNDAMENTALS_THIRD_TRY or not rows:
        return {"tried": 0, "recovered": 0, "passed": []}
    gap = time.time() - float(LAST_STATUS.get("fundamentals_done_ts") or 0)
    if gap < config.FUNDAMENTALS_THIRD_TRY_MIN_SEC:
        sleep(config.FUNDAMENTALS_THIRD_TRY_MIN_SEC - gap)
    snap_lf, snap_st, snap_in = dict(LAST_FUNDAMENTALS), _copy.deepcopy(LAST_STATUS), dict(LAST_FUND_INPUT)
    (fresh_crumb or _yf_fresh_crumb)()
    passed = fundamental_screen(rows, max_checks=len(rows), today=today, info_retry=False)
    new_lf = dict(LAST_FUNDAMENTALS)
    hm = dt.datetime.now(dt.timezone.utc).strftime("%H:%M")
    LAST_FUNDAMENTALS.clear(); LAST_FUNDAMENTALS.update(snap_lf)
    LAST_STATUS.clear(); LAST_STATUS.update(snap_st)
    LAST_FUND_INPUT.clear(); LAST_FUND_INPUT.update(snap_in)
    rec = [r["ticker"] for r in rows if (new_lf.get(r["ticker"]) or {}).get("result") in ("passed", "small", "criteria")]
    for t in rec:
        v = dict(new_lf[t]); v["third_try"] = hm
        if v.get("text"):
            v["text"] = f"{v['text']} (третият опит в {hm} UTC)"
        LAST_FUNDAMENTALS[t] = v
        (LAST_STATUS.get("fundamentals_errors") or {}).pop(t, None)
    good = [r for r in passed if r["ticker"] in rec and not r.get("data_missing")]
    LAST_STATUS["fundamentals_unavailable"] = sorted(t for t in un if t not in rec)
    LAST_STATUS.setdefault("fundamentals_cache", {})["third"] = {"tried": len(rows), "recovered": len(rec), "passed": [r["ticker"] for r in good], "time_utc": hm}
    print(f"[screener] фундаменти — третият опит ({hm} UTC): {len(rec)} от {len(rows)} върнаха данни; минаха CANSLIM: {[r['ticker'] for r in good]}")
    return {"tried": len(rows), "recovered": len(rec), "passed": good, "time_utc": hm}


def run_screen(leading_sector_names: list[str] | None = None, leaders: list[dict] | None = None) -> list[dict]:
    """
    Пълният Слой 3. Ако са подадени водещи сектори от Слой 2,
    кандидатите от тях се приоритизират (макро съответствие),
    но не се изключват силни setup-и извън тях — те отиват към Watchlist.

    FIX 2026-10-03 (пакет 2 т.1): macro_tailwind се смята през ETF → Yahoo сектор/индустрия
    (config.SECTOR_ETF_YAHOO, sector_layer.tailwind_leaders), а не със сравнение на български имена с
    английски Yahoo полета (беше False за всичките 645 карти). Резултатът е САМО подредба и маркер SECT✓
    върху картата — никога филтър. `leaders` = редовете от leading_sectors(); при подадени само имена
    те се превръщат обратно в ETF-и през config.SECTOR_ETFS.
    """
    universe = day_universe()                                                        # 11.11.2026 (т. 2): универсът за деня
    held = load_rs_state() if config.RS_LINE_HYSTERESIS else set()
    # втори преглед (10.10): липсващ файл (първият run след 09.10 — data/screener_rs_state.json още не съществува) → началото от историята, не празно
    seed = bool(config.RS_LINE_HYSTERESIS and not pathlib.Path(config.RS_LINE_STATE_FILE).exists())
    tech = (technical_screen(universe, seed_prev=True) if seed
            else technical_screen(universe, held=held) if held else technical_screen(universe))
    if seed:
        held = set(LAST_RS_HELD)
    if config.RS_LINE_HYSTERESIS and LAST_STATUS.get("ok"):                              # състоянието се обновява само след успешен run (паднал Yahoo не го нулира)
        import datetime as _dt
        save_rs_state(next_rs_state(held, {r["ticker"] for r in tech}, LAST_RS_EVALUATED), _dt.date.today().isoformat())
        held_in = [r["ticker"] for r in tech if r.get("rs_held")]
        print(f"[screener] хистерезис на RS линията: {len(held)} тикъра от предишния run, {len(held_in)} остават между {RS_LINE_STAY * 100:.0f}% и {RS_LINE_NEAR_HIGH * 100:.0f}%"
              + (f": {held_in}" if held_in else ""))

    # 06.11.2026 (пакет 05–06.11, т. 2): fundamental_screen гледа първите 60 — по RS rating (setup_rules.fundamentals_priority). Финалистите остават в реда до 06.11:
    # потвърдени пробиви → над pivot без обем → под pivot (най-близките) → extended (setup_rules.screen_priority) — надолу по pipeline-а нищо не се мени.
    tech.sort(key=setup_rules.fundamentals_priority)
    finalists = fundamental_screen(tech)
    finalists.sort(key=setup_rules.screen_priority)
    return apply_sector_tailwind(finalists, leaders, leading_sector_names)


def apply_sector_tailwind(finalists: list[dict], leaders: list[dict] | None = None,
                          leading_sector_names: list[str] | None = None) -> list[dict]:
    """macro_tailwind/tailwind_etfs + маркер SECT✓ + стабилна подредба (tailwind първи). Не маха кандидати."""
    from src import sector_layer
    if not leaders and leading_sector_names:
        inverse = {v: k for k, v in config.SECTOR_ETFS.items()}
        leaders = [{"etf": inverse[n], "sector": n} for n in leading_sector_names if n in inverse]
    for f in finalists:                                                            # 19.12.2026 (пакет 19.12, А3): един сектор за картата, радара, „Защо е тук“, SECT✓ и тавана на сектор
        f["sector_etf"] = sector_layer.sector_etf(f)
    if not leaders:
        return finalists
    for f in finalists:
        matched = sector_layer.tailwind_leaders(f, leaders)
        f["macro_tailwind"] = bool(matched)
        f["tailwind_etfs"] = [m["etf"] for m in matched]
        marker = sector_layer.tailwind_marker(matched)
        if marker:
            f.setdefault("markers", []).append(marker)
    finalists.sort(key=lambda r: not r.get("macro_tailwind", False))
    return finalists


if __name__ == "__main__":
    import json
    res = run_screen()
    print(json.dumps(res[:10], indent=2, ensure_ascii=False, default=str))

"""
Qullamaggie Episodic Pivot (EP) — САМО НАБЛЮДЕНИЕ в сутрешния бриф (06.10.2026): гаповете нагоре СЛЕД затваряне (after-hours) ≥ 10% за тикъри от универса, при "пренебрегване"
(ръст ≤ 20% за предходните ~3 месеца) и с лимит на стопа ≤ 1×ADR като информация. Без Track Record (EP се печели в деня на гапа — виж DESIGN.md на проучването: входът по
отварянето +4.0%/сделка, на другия ден +0.7%/−0.1%); без AI решение — AI само класифицира катализатора от заглавията, а всяко число в прозата се проверява от кода.

Първоизточници на правилата (qullamaggie.com): https://qullamaggie.com/how-to-master-a-setup-episodic-pivots/ (гап ≥ 10%, огромен обем, "пренебрегване" 3–6 месеца, стоп ≤ 1–1.5× ADR) и
https://qullamaggie.com/my-3-timeless-setups-that-have-made-me-tens-of-millions/ .

Какво е възможно в 07:30 Берлин: Yahoo дава 5-минутни барове с prepost=True — post-market е до 19:55 ET = 01:55 Берлин, premarket започва в 10:00 Берлин. Т.е. виждат се after-hours реакциите
на отчети СЛЕД затваряне (AMC), но не premarket-ът на отчетите ПРЕДИ отваряне. After-hours ОБЕМЪТ в Yahoo е нула в повечето бар-ове (измерено: 43% от тикър-сесиите имат обем > 0), затова
"огромният обем" не може да се провери — картата го казва. Дневникът (data/ep_ah_log.json) пази after-hours гапа срещу реалния гап на отварянето на следващия ден — за решение след 4–6
седмици дали си струва отделно по-късно пускане.

Чисти функции (extract_ah / scan_after_hours / enrich_gappers / parse_rss / verify_ai_item / лог) + мрежа само във fetch_*. Graceful: всяка стъпка е в try/except и връща частичен резултат.
"""
from __future__ import annotations
import datetime as dt
import json
import math
import re
import statistics
import xml.etree.ElementTree as ET

import numpy as np
import pandas as pd

import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
import config
from src import setup_rules
from src import trade_levels

try:
    import yfinance as yf
except Exception:                                    # pragma: no cover
    yf = None

NY = "America/New_York"
CATALYSTS = {
    "earnings_guidance": "Отчет / guidance",
    "fda_biotech": "FDA / биотех",
    "contract_partnership": "Договор / партньорство",
    "regulatory_political": "Регулации / политика",
    "sector_move": "Секторен ход",
    "m_and_a": "Придобиване (оферта) — цената се връзва към офертата, не е класически EP",
    "unknown": "Без ясен катализатор",              # 04.12.2026 (А11): до 04.12 „Неясен катализатор“
}
SURPRISE = ("yes", "no", "unclear")
NUM_RE = re.compile(r"\d+(?:[.,]\d+)?")
def note_bg(day=None) -> str:
    """16.10.2026: краят на after-hours (19:55 ET) в берлинско време се смята от часовите зони — "01:55" е грешно в седмицата 25.10–01.11 (00:55 CET). Текстът не се показва в брифа."""
    from src.setup_rules import ny_time_in_berlin
    return (f"Само наблюдение (без Track Record): after-hours гап в {ny_time_in_berlin(day or dt.date.today(), 19, 55)}, не гарантира гап на отварянето; After-hours обемът в Yahoo е нула "
            "в повечето бар-ове — \"огромният обем\" не може да се провери; входът (opening range high) и стопът (low of day) са в сесията.")


NOTE_BG = note_bg()


# ──────────────────────────────────────────────────────────────────────────
# After-hours гап от 5-минутни барове
# ──────────────────────────────────────────────────────────────────────────
def extract_ah(df: pd.DataFrame) -> dict | None:
    """
    За ЕДИН тикър (5-минутни барове с prepost, индекс с часова зона): най-новата сесия, която има и редовни, и post-market (≥ 16:00 ET) барове. Връща {session, prev_close (последният
    редовен бар), ah_price (последният post-market бар), ah_high, ah_low, ah_bars, ah_volume, ah_last_et} или None.
    28.10.2026: ah_volume None, когато баровете са без обем — цена с ход и нулев обем е липсващи данни, не нула (MANH 27.10: 15 бара, $233.98 → $258.00, обем 0; в дневника — 2 от 3 така).
    """
    if df is None or df.empty:
        return None
    ix = df.index.tz_convert(NY) if df.index.tz is not None else df.index.tz_localize("UTC").tz_convert(NY)
    mins = ix.hour * 60 + ix.minute
    from src import sessions
    for d in sorted(set(ix.date), reverse=True):
        m = ix.date == d
        cm = sessions.close_minute(d)                                     # 27.11.2026 (уикенд пакет, т. 1): 13:00 в съкратена сесия (after-hours започва тогава)
        reg = df[m & (mins >= 570) & (mins < cm)]
        ah = df[m & (mins >= cm)]
        if len(ah) and len(reg):
            return {"session": d.isoformat(), "prev_close": float(reg["Close"].iloc[-1]), "ah_price": float(ah["Close"].iloc[-1]), "ah_high": float(ah["High"].max()),
                    "ah_low": float(ah["Low"].min()), "ah_bars": int(len(ah)), "ah_volume": (float(ah["Volume"].fillna(0).sum()) or None),
                    "ah_last_et": ix[m][-1].strftime("%H:%M")}
    return None


def gap_prices(df: pd.DataFrame | None, session: str, prev_close: float, gap_pct: float) -> int:
    """
    04.12.2026 (пакет 30.11–04.12, А3): колко РАЗЛИЧНИ цени (Open / High / Low / Close) имат after-hours баровете след минутата на затварянето (без бара на затварящия търг — 16:00,
    13:00 в съкратена сесия) в зоната на гапа (Close ≥ prev_close × (1 + gap_pct/100)). Една цена = една котировка, повторена → фантом: RVTY 27.11 — два бара (14:10 и 14:15)
    с $181.2635 и нулев обем, отвори +0.8%. Обемът не става за праг: в after-hours на Yahoo е 0 и при истинските гапове (SMCI, APP, SANM … — 10 от 10). Чиста функция.
    """
    if df is None or df.empty:
        return 0
    from src import sessions
    ix = df.index.tz_convert(NY) if df.index.tz is not None else df.index.tz_localize("UTC").tz_convert(NY)
    d = dt.date.fromisoformat(session)
    post = df[(ix.date == d) & ((ix.hour * 60 + ix.minute) > sessions.close_minute(d))]
    zone = post[post["Close"] >= prev_close * (1 + gap_pct / 100)]
    return len({round(float(v), 4) for col in ("Open", "High", "Low", "Close") if col in zone for v in zone[col].dropna()})


def split_factor(ratio) -> float | None:
    """10.12.2026 (пакет 10.12, А5): „3:1“ → 3.0 (новите акции за една стара), „1:4“ → 0.25 (обратен сплит); иначе None. Чиста функция."""
    try:
        a, b = (float(x) for x in str(ratio).split(":"))
        return a / b if a > 0 and b > 0 and a != b else None
    except (ValueError, TypeError):
        return None


def split_for(ticker: str, session: str, splits: list[dict] | None) -> dict | None:
    """10.12.2026 (А5): сплитът на тикъра с дата (първият ден по новата цена) след сесията и до деня на гапа (следващата сесия) — от календара на сплитовете (splits_calendar). Чиста функция."""
    try:
        s = dt.date.fromisoformat(session)
        nxt = next_session(s)
    except (TypeError, ValueError):
        return None
    for sp in splits or []:
        try:
            if sp.get("ticker") == ticker and s < dt.date.fromisoformat(str(sp.get("date"))[:10]) <= nxt and split_factor(sp.get("ratio")):
                return sp
        except (TypeError, ValueError):
            continue
    return None


def split_basis(ah_price: float, ref_close: float, factor: float) -> float:
    """
    10.12.2026 (А5): after-hours цената в основата на затварянето. SITM 04.12 (сплит 3:1 на 07.12): редовните 5-мин. бари и дневното затваряне на Yahoo — вече след корекцията
    ($141.42 = $424.25 / 3), а after-hours баровете — не ($415.00) → „+193.5%“. Отношението е по-близо до фактора, отколкото до 1 → цената се дели на фактора; иначе — същата. Чиста функция.
    """
    if not (ah_price and ref_close and factor) or ah_price <= 0 or ref_close <= 0:
        return ah_price
    r = math.log(ah_price / ref_close)
    return ah_price / factor if abs(r - math.log(factor)) < abs(r) else ah_price


def scan_after_hours(frames5: dict[str, pd.DataFrame], gap_pct: float | None = None, min_bars: int | None = None, splits: list[dict] | None = None) -> tuple[list[dict], dict]:
    """
    Гаповете нагоре ≥ gap_pct от after-hours (последната сесия с post-market данни в повечето тикъри). Връща (редове по гап, diag).
    10.12.2026 (пакет 10.12, А5): сплит между сесията и деня на гапа (splits — календарът на сплитовете) → after-hours цената в основата на затварянето (split_basis); редът носи
    "split" ({ratio, date, ah_price_raw}); гапът, изчезнал след корекцията, е в diag["split_adjusted"] (казва се, не изчезва тихо).
    """
    gap_pct = config.QM_EP_GAP_PCT if gap_pct is None else gap_pct
    min_bars = config.QM_EP_MIN_AH_BARS if min_bars is None else min_bars
    ext = {t: e for t, df in frames5.items() if (e := extract_ah(df))}
    phantom: list[dict] = []
    sessions = [e["session"] for e in ext.values()]
    session = max(set(sessions), key=sessions.count) if sessions else None                      # сесията, която е най-често (изключва стари/спрели тикъри)
    rows = []
    split_adj: list[dict] = []
    for t, e in ext.items():
        if e["session"] != session or e["ah_bars"] < min_bars:
            continue
        sp = split_for(t, e["session"], splits)
        if sp:                                                                             # 10.12.2026 (А5): SITM 04.12 — „+193.5%“ от сплита 3:1
            f = split_factor(sp["ratio"])
            px = split_basis(e["ah_price"], e["prev_close"], f)
            e = {**e, "split": {"ratio": sp["ratio"], "date": str(sp["date"])[:10], "ah_price_raw": e["ah_price"], "factor": f}}
            if px != e["ah_price"]:
                raw_g = (e["ah_price"] / e["prev_close"] - 1) * 100
                e.update(ah_price=px, ah_high=e["ah_high"] / f, ah_low=e["ah_low"] / f)
                g_adj = (px / e["prev_close"] - 1) * 100
                if g_adj < gap_pct:
                    split_adj.append({"ticker": t, "raw_gap_pct": round(raw_g, 1), "gap_pct": round(g_adj, 1), "ratio": sp["ratio"], "date": str(sp["date"])[:10],
                                      "ah_price_raw": e["split"]["ah_price_raw"], "ah_price": round(px, 2), "prev_close": round(e["prev_close"], 2)})
                    continue
        g = (e["ah_price"] / e["prev_close"] - 1) * 100
        if g >= gap_pct:
            n_px = gap_prices(frames5.get(t), e["session"], e["prev_close"], gap_pct)      # 04.12.2026 (А3): една котировка, повторена — не е гап
            if n_px < config.QM_EP_AH_MIN_PRICES:
                phantom.append({"ticker": t, "gap_pct": round(g, 2), "ah_price": e["ah_price"], "prices": n_px})
                continue
            rows.append({"ticker": t, **e, "gap_pct": g, "ah_gap_prices": n_px})
    rows.sort(key=lambda r: -r["gap_pct"])
    if phantom:
        print(f"[qm_ep] фантомни after-hours гапове (< {config.QM_EP_AH_MIN_PRICES} различни цени в зоната): {phantom}")
    if split_adj:
        print(f"[qm_ep] гапове от сплит (after-hours цената — преди сплита): {split_adj}")
    return rows, {"session": session, "tickers_with_ah": len(ext), "in_session": sessions.count(session) if session else 0, "gappers": len(rows), "phantom": phantom,
                  "split_adjusted": split_adj,
                  "zero_volume_share": round(float(np.mean([not e["ah_volume"] for e in ext.values()])), 2) if ext else None}


def fetch_5m(universe: list[str], batch_size: int | None = None) -> tuple[dict[str, pd.DataFrame], dict]:
    """5-минутни барове с prepost за последните 5 дни, на партиди (~30 s за 903 тикъра). Връща (кадри, {batches, batches_failed})."""
    batch_size = batch_size or config.QM_EP_BATCH
    frames, st = {}, {"batches": 0, "batches_failed": 0}
    if yf is None:
        return frames, st
    from src import sessions
    start, end = sessions.intraday_range(pd.Timestamp.now(tz=NY).date())     # 27.11.2026 (уикенд пакет, т. 1): явни дати вместо period="5d"
    for i in range(0, len(universe), batch_size):
        batch = universe[i:i + batch_size]
        st["batches"] += 1
        try:
            data = yf.download(batch, start=start, end=end, interval="5m", prepost=True, group_by="ticker", progress=False, threads=True, auto_adjust=False)
            if data is None or data.empty:
                raise ValueError("празен резултат")
        except Exception as e:
            st["batches_failed"] += 1
            print(f"[qm_ep] 5м партида {i // batch_size + 1} не се изтегли: {type(e).__name__}: {e}")
            continue
        for sym in batch:
            try:
                df = (data[sym] if isinstance(data.columns, pd.MultiIndex) else data).dropna(subset=["Close"])
                if len(df):
                    frames[sym] = df[["Open", "High", "Low", "Close", "Volume"]]
            except Exception:
                continue
    return frames, st


LAST_BAR_DATES: dict = {}                   # fixes-2812 (т. 2): последният дневен бар на EP редовете в техните данни (bar_freshness.universe)


def fetch_daily(tickers: list[str]) -> dict[str, pd.DataFrame]:
    """Дневни данни (1 година, raw) за малък списък тикъри — за ADR, ръста за 3 месеца и официалното затваряне."""
    out: dict[str, pd.DataFrame] = {}
    if yf is None or not tickers:
        return out
    try:
        data = yf.download(list(tickers), period="1y", interval="1d", group_by="ticker", progress=False, auto_adjust=False, threads=True)
    except Exception as e:
        print(f"[qm_ep] дневните данни не се изтеглиха: {type(e).__name__}: {e}")
        return out
    for t in tickers:
        try:
            df = (data[t] if isinstance(data.columns, pd.MultiIndex) else data).dropna(subset=["Close", "High", "Low"])
            out[t] = df[["Open", "High", "Low", "Close", "Volume"]]
            if len(df):
                LAST_BAR_DATES[t] = df.index[-1].date().isoformat()                # fixes-2812 (т. 2)
        except Exception:
            continue
    return out


def enrich_gappers(rows: list[dict], daily: dict[str, pd.DataFrame]) -> list[dict]:
    """
    Добавя "пренебрегване" (ръст за предходните 63 бара ≤ QM_EP_NEGLECT_RET63_PCT), ADR20 и информативния максимален стоп (1× ADR под after-hours цената; негово: стоп ≤ 1–1.5× ADR).
    Гапът се преизчислява спрямо ОФИЦИАЛНОТО затваряне на сесията от дневните данни (ако го има). Липсват ли дневни данни → neglect None (не се показва като "пренебрегнат").
    """
    out = []
    for r in rows:
        d = daily.get(r["ticker"])
        e = {**r, "ret63_pct": None, "adr": None, "dollar_volume": None, "neglect": None, "max_stop": None, "max_stop_pct": None, "liquid": None,
             "levels": None}
        if d is not None and len(d):
            pos = d.index.searchsorted(pd.Timestamp(r["session"]))
            if pos < len(d) and pd.Timestamp(d.index[pos]).date().isoformat() == r["session"] and pos >= 63:
                c, h, l, v = (d[k].to_numpy(dtype=float) for k in ("Close", "High", "Low", "Volume"))
                i = pos
                official = float(c[i])
                e["prev_close"] = official
                if r.get("split"):                                                         # 10.12.2026 (А5): основата спрямо официалното затваряне
                    sp = r["split"]
                    px = split_basis(sp["ah_price_raw"], official, sp["factor"])
                    e.update(ah_price=px, ah_high=r["ah_high"] * px / r["ah_price"], ah_low=r["ah_low"] * px / r["ah_price"])
                    r = {**r, "ah_price": px}
                e["gap_pct"] = (r["ah_price"] / official - 1) * 100
                e["ret63_pct"] = float((c[i] / c[i - 63] - 1) * 100)
                n_adr = trade_levels.ADR_BARS
                e["adr"] = trade_levels.adr_window(h[i - n_adr + 1:i + 1], l[i - n_adr + 1:i + 1])     # ADR20 — trade_levels (едно място, 20.10.2026)
                e["dollar_volume"] = float(np.mean(c[i - 19:i + 1] * v[i - 19:i + 1]))
                e["neglect"] = bool(e["ret63_pct"] <= config.QM_EP_NEGLECT_RET63_PCT)
                e["max_stop_pct"] = round(config.QM_EP_STOP_ADR * e["adr"], 1)
                e["max_stop"] = round(r["ah_price"] * (1 - config.QM_EP_STOP_ADR * e["adr"] / 100), 2)
                e["liquid"] = bool(e["dollar_volume"] >= config.QM_DOLLAR_VOLUME_MIN and official >= config.QM_PRICE_MIN)
                # 07.10.2026: вход = after-hours цената, стоп за оразмеряване = вход × (1 − ADR); размерът на позицията е в браузъра на читателя (не се смята и не се публикува тук)
                e["levels"] = trade_levels.kullamagi_levels(r["ah_price"], e["adr"], stop_adr=config.QM_EP_STOP_ADR, entry_label="after-hours цена")
        out.append(e)
    return out


# ──────────────────────────────────────────────────────────────────────────
# Катализатор: заглавия (Yahoo Finance RSS по тикър) + AI класификация, проверена от кода
# ──────────────────────────────────────────────────────────────────────────
def parse_rss(xml_text: str, since: dt.datetime | None = None, limit: int = 6) -> list[dict]:
    """[{title, published}] от RSS на Yahoo Finance за тикъра, най-новите първи; since — само по-нови от тази дата (UTC)."""
    out = []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return out
    since_ts = None
    if since is not None:
        t = pd.Timestamp(since)
        since_ts = t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")
    for it in root.findall(".//item"):
        title = (it.findtext("title") or "").strip()
        pub = it.findtext("pubDate")
        try:
            when = pd.Timestamp(pub).tz_convert("UTC") if pub else None
        except Exception:
            when = None
        if not title or (since_ts is not None and when is not None and when < since_ts):
            continue
        out.append({"title": title, "published": when.strftime("%Y-%m-%d %H:%M") if when is not None else None})
    return out[:limit]


# 04.11.2026 (четвърти преглед, С1): причината, когато 8-K / заглавията НЕ се провериха — {тикър: причина}. До 04.11 провалът връщаше [] и карето казваше „без 8-K и без заглавие“.
LAST_FILINGS_ERR: dict = {}
LAST_HEADLINES_ERR: dict = {}


def fetch_headlines(sym: str, since: dt.datetime | None = None) -> list[dict] | None:
    """Заглавията за тикъра от публичния RSS на Yahoo Finance. 04.11.2026 (С1): провал → None (причината — LAST_HEADLINES_ERR[тикър]), не [] — „няма“ и „не се провери“ са различни."""
    try:
        import requests
        r = requests.get(f"https://feeds.finance.yahoo.com/rss/2.0/headline?s={sym}&region=US&lang=en-US", headers={"User-Agent": "Mozilla/5.0"}, timeout=20)
        r.raise_for_status()
        return parse_rss(r.text, since)
    except Exception as e:
        LAST_HEADLINES_ERR[sym] = f"Yahoo RSS: {type(e).__name__}"
        print(f"[qm_ep] заглавия {sym}: {type(e).__name__}: {e}")
        return None


# 21.10.2026 (етап 4): новината за самата компания пред общите прегледи. Реално на 21.10: и трите заглавия на Yahoo за SMCI бяха прегледи на пазара („Dow Jones Futures: …“,
# „Asia stocks rebound …“), а катализаторът — 8-K с т. 2.02 (резултати), приет на 20.10 в 20:44 ET. Точките на 8-K → (английското име за AI, българският текст за картата); 9.01 (приложения) не се показва.
ITEMS_8K = {"1.01": ("Entry into a Material Definitive Agreement", "съществено споразумение"), "1.02": ("Termination of a Material Definitive Agreement", "прекратено съществено споразумение"),
            "2.01": ("Completion of Acquisition or Disposition of Assets", "придобиване или продажба на активи"), "2.02": ("Results of Operations and Financial Condition", "финансови резултати"),
            "2.03": ("Creation of a Direct Financial Obligation", "ново финансово задължение"), "2.05": ("Costs Associated with Exit or Disposal Activities", "разходи по преструктуриране"),
            "2.06": ("Material Impairments", "обезценка"), "3.01": ("Notice of Delisting or Failure to Satisfy a Listing Rule", "уведомление за отписване от борсата"),
            "5.02": ("Departure or Election of Directors or Officers", "смяна в ръководството"), "5.07": ("Submission of Matters to a Vote of Security Holders", "гласуване на акционерите"),
            "7.01": ("Regulation FD Disclosure", "оповестяване по Reg FD"), "8.01": ("Other Events", "други събития"),
            # 28.10.2026: останалите точки на Form 8-K — MANH 27.10 показа „т. 3.03 — т. 3.03“ и „т. 5.03 — т. 5.03“
            "1.03": ("Bankruptcy or Receivership", "фалит или синдик"), "1.05": ("Material Cybersecurity Incidents", "съществен киберинцидент"),
            "2.04": ("Triggering Events That Accelerate a Direct Financial Obligation", "събитие, ускоряващо финансово задължение"),
            "3.02": ("Unregistered Sales of Equity Securities", "нерегистрирана продажба на акции"), "3.03": ("Material Modification to Rights of Security Holders", "промяна в правата на акционерите"),
            "4.01": ("Changes in Registrant's Certifying Accountant", "смяна на одитора"), "4.02": ("Non-Reliance on Previously Issued Financial Statements", "отказ от предишни отчети"),
            "5.01": ("Changes in Control of Registrant", "смяна на контрола"), "5.03": ("Amendments to Articles of Incorporation or Bylaws; Change in Fiscal Year", "промяна в устава / финансовата година"),
            "5.05": ("Amendments to the Code of Ethics", "промяна в етичния кодекс"), "5.08": ("Shareholder Director Nominations", "номинации на акционери за борда")}
# 28.10.2026: заглавията на точките в САМИЯ документ (официалното начало) — заглавката на EDGAR може да е грешна: MANH 8-K 0001193125-26-434178 (27.10, 16:02 ET) е тагнат „2.01“
# (придобиване на активи), а в документа е „Item 2.02 Results of Operations and Financial Condition“ — отчетът. Измерено 28.10 върху 198 реални 8-K (60 случайни тикъра от универса,
# 07–10.2026): 190 съвпадат напълно, 8 — документът показва по-малко точки (различно форматирани заглавия), 0 — точка в документа, която я няма в заглавката; MANH е единственият видян.
_DOC_HEADINGS = {"1.01": "Entry into a Material", "1.02": "Termination of a Material", "1.03": "Bankruptcy", "1.05": "Material Cybersecurity", "2.01": "Completion of Acquisition",
                 "2.02": "Results of Operations", "2.03": "Creation of a Direct", "2.04": "Triggering Events", "2.05": "Costs Associated", "2.06": "Material Impairments",
                 "3.01": "Notice of Delisting", "3.02": "Unregistered Sales", "3.03": "Material Modification", "4.01": "Changes in Registrant", "4.02": "Non-Reliance",
                 "5.01": "Changes in Control", "5.02": "Departure of Directors", "5.03": "Amendments to Articles", "5.05": "Amendments to the Registrant", "5.07": "Submission of Matters",
                 "5.08": "Shareholder Director", "7.01": "Regulation FD", "8.01": "Other Events", "9.01": "Financial Statements"}


def document_items(text: str) -> list[str]:
    """28.10.2026: точките, чиито заглавия („Item 2.02 Results of Operations …“) са в текста на 8-K — по реда на номерата; без разчетени заглавия → []. Чиста функция."""
    t = re.sub(r"[\u00a0\s]+", " ", text or "")
    return sorted(c for c, h in _DOC_HEADINGS.items() if re.search(r"\bItem\s*" + re.escape(c) + r"\.?\s*[:.\-–—]?\s*" + re.escape(h), t, re.I))


def reconcile_items(header: list[str], doc: list[str]) -> tuple[list[str], str | None]:
    """
    28.10.2026: точките за показване — заглавката на EDGAR, освен ако документът има точка, която я няма в заглавката (противоречие): тогава точките от документа. Документ с по-малко
    разчетени точки (8 от 198) не е противоречие. Връща (точки без 9.01, бележка за картата или None). Чиста функция.
    """
    h = [c for c in header if c != "9.01"]
    d = [c for c in doc if c != "9.01"]
    if d and set(d) - set(h):
        extra = [c for c in h if c not in d]
        return d, ("по текста на документа" + (f"; в заглавката на EDGAR: т. {', '.join(extra)}" if extra else ""))
    return h, None
# „stocks rally“ (множествено — пазарът), не „Humana Stock Surges“ (единствено — самата акция; реално заглавие от 09.10)
OVERVIEW_RE = re.compile(r"\b(futures|stock market|stocks (?:rebound|rally|rallies|rise|fall|slip|surge|jump|to watch)|dow jones|s&p 500|nasdaq composite|wall street|"
                         r"premarket|pre-market|midday|movers|asian? (?:chip )?stocks|chip stocks|market (?:today|wrap|update))\b", re.I)


def filings_after_close(sub: dict, session: str, now_utc: dt.datetime | None = None) -> list[dict]:
    """
    8-K / 8-K/A на компанията, приети от 15:30 ET в деня на сесията до now_utc (часът на брифа) — [{"accepted_et", "date", "items": [(точка, английски, български)], "acc"}], най-новото първо.
    Чиста функция върху submissions JSON на EDGAR.
    """
    from zoneinfo import ZoneInfo
    et = ZoneInfo("America/New_York")
    start = dt.datetime.combine(dt.date.fromisoformat(session), dt.time(15, 30), tzinfo=et)
    now = now_utc or dt.datetime.now(dt.timezone.utc)
    r = (sub or {}).get("filings", {}).get("recent", {})
    out = []
    for i, f in enumerate(r.get("form", [])):
        if f not in ("8-K", "8-K/A"):
            continue
        try:
            acc = dt.datetime.fromisoformat(str(r["acceptanceDateTime"][i]).replace("Z", "+00:00"))
        except (ValueError, KeyError, IndexError):
            continue
        if not (start <= acc <= now):
            continue
        codes = [x.strip() for x in str((r.get("items") or [""] * len(r["form"]))[i] or "").split(",") if x.strip() and x.strip() != "9.01"]
        out.append({"accepted_et": acc.astimezone(et).strftime("%Y-%m-%d %H:%M"), "date": r["filingDate"][i], "acc": r["accessionNumber"][i],
                    "doc": (r.get("primaryDocument") or [""] * len(r["form"]))[i],                 # 28.10.2026: за проверката на точките в документа
                    "items": [(c, *ITEMS_8K.get(c, (f"Item {c}", f"т. {c}"))) for c in codes]})
    return sorted(out, key=lambda x: x["accepted_et"], reverse=True)


def company_filings(sym: str, session: str, get=None, cik_map=None, now_utc: dt.datetime | None = None) -> list[dict]:
    """
    8-K-тата на компанията след затварянето (EDGAR submissions, config.EDGAR_UA — както 13F / Form 4 / отделянията). Изключено (config) / без сесия → [].
    04.11.2026 (четвърти преглед, С1): без CIK или провал на тегленето → None (причината — LAST_FILINGS_ERR[тикър]); до 04.11 — [] и карето казваше „без 8-K“.
    """
    if not config.QM_EP_EDGAR_8K or not session:
        return []
    try:
        from src import insider_buying, spinoff_watch
        cik = (cik_map if cik_map is not None else insider_buying._ticker_cik_map()).get(sym)
        if not cik:
            LAST_FILINGS_ERR[sym] = "EDGAR: няма CIK за тикъра"
            return None
        get = get or spinoff_watch._http_get
        sub = json.loads(get(f"https://data.sec.gov/submissions/CIK{str(cik).zfill(10)}.json"))
        fs = filings_after_close(sub, session, now_utc)
        for f in fs:                                                                 # 28.10.2026: точките по текста на документа, когато заглавката им противоречи
            if not f.get("doc"):
                continue
            try:
                text = spinoff_watch.text_of(get(f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{f['acc'].replace('-', '')}/{f['doc']}"))
                codes, note = reconcile_items([c for c, *_ in f["items"]], document_items(text))
                if note:
                    f["items_header"] = [c for c, *_ in f["items"]]
                    f["items"] = [(c, *ITEMS_8K.get(c, (f"Item {c}", f"т. {c}"))) for c in codes]
                    f["items_note"] = note
                    print(f"[qm_ep] 8-K {sym} {f['acc']}: точките по документа {codes} (в заглавката на EDGAR: {f['items_header']})")
            except Exception as e:
                print(f"[qm_ep] 8-K {sym} {f['acc']}: документът не се прочете ({type(e).__name__}) — точките са от заглавката на EDGAR")
        return fs
    except Exception as e:
        LAST_FILINGS_ERR[sym] = f"EDGAR: {type(e).__name__}"
        print(f"[qm_ep] 8-K {sym}: {type(e).__name__}: {e}")
        return None


def filing_headline(f: dict) -> dict:
    """
    Редът за картата: „8-K (SEC), 20.10 20:44 ET: 2.02 — финансови резултати“ (source = SEC). 03.11.2026 (разходката, т. 0б): номерът с превода — един и същ текст в сутрешната
    EP карта и в карето преди отварянето (preopen); до 03.11 — „т. 2.02 — резултати от дейността“. Точка без превод (извън ITEMS_8K) — само номерът.
    """
    when = f["accepted_et"]
    tr = lambda c, bg: (ITEMS_8K.get(c) or (None, None if bg == f"т. {c}" else bg))[1]          # текущият превод (и за записан 8-K със стария текст)
    items = "; ".join(f"{c} — {tr(c, bg)}" if tr(c, bg) else c for c, _, bg in f["items"]) or "без точки"
    note = f" ({f['items_note']})" if f.get("items_note") else ""                        # 28.10.2026: точките са по документа, заглавката им противоречи
    return {"title": f"8-K (SEC), {when[8:10]}.{when[5:7]} {when[11:16]} ET: {items}{note}", "published": when, "source": "SEC"}


# ──────────────────────────────────────────────────────────────────────────
# 04.12.2026 (пакет 30.11–04.12, А11): заглавия, които НЕ са катализатор — общ преразказ на хода и целева цена на анализатор. Реално: LSCC в карето на 03.12 (гап +12.5%) с единственото
# заглавие „Why Is Lattice (LSCC) Up 15% Since Last Earnings Report?“ (Zacks — 30 дни след отчета) и RMBS с „Rambus (RMBS) Stock Looks Reasonable After A $93 Target Price Lift“.
# Измерено на 04.12 върху всичките 3096 заглавия в брифовете и карето (30.06–04.12): „since last earnings report“ — 2, „what you should know“ — 7 (Zacks: „… Stock Sinks As Market
# Gains: What You Should Know“, „… is Attracting Investor Attention …“), „price target / target price“ — 5 (всички — действия на анализатори); фалшиви — 0. Рейтингите (upgrade /
# downgrade / reiterate / maintains) — НЕ: 16 попадения, само 3 от анализатори (SAP ×2, Coinbase), 11 — обновления на протоколи (Ethereum, Zcash, Bitcoin), 2 — индекс / кредитен рейтинг.
# ──────────────────────────────────────────────────────────────────────────
NOT_CATALYST = (("recap", re.compile(r"\bsince (?:its |the )?last earnings report\b|\bwhat you should know\b", re.I)),
                ("price_target", re.compile(r"\b(?:price[- ]targets?|target[- ]prices?)\b", re.I)))
NOT_CATALYST_BG = {"recap": "общ преразказ на хода", "price_target": "целева цена на анализатор"}


def not_catalyst(title: str | None) -> str | None:
    """Заглавието е общ преразказ ("recap") или целева цена на анализатор ("price_target") → видът; иначе None. Чиста функция."""
    for kind, rx in NOT_CATALYST:
        if rx.search(title or ""):
            return kind
    return None


def rank_headlines(headlines: list[dict], ticker: str, company: str | None = None) -> list[dict]:
    """
    Заглавията за самата компания (тикърът или дума от името ≥ 4 букви, и не общ преглед на пазара) — първи; прегледите (OVERVIEW_RE) — след тях. Редът вътре в групите се пази.
    04.12.2026 (А11): заглавие за компанията, което е преразказ или целева цена (not_catalyst), е след другите заглавия за нея.
    """
    words = [w for w in re.findall(r"[A-Za-z]{4,}", company or "") if w.lower() not in ("inc", "corp", "corporation", "company", "holdings", "group", "technologies", "computer")]
    def own(h):
        t = h.get("title") or ""
        return not OVERVIEW_RE.search(t) and (re.search(rf"\b{re.escape(ticker)}\b", t) or any(re.search(rf"\b{re.escape(w)}\b", t, re.I) for w in words))
    return sorted(headlines or [], key=lambda h: (0 if not not_catalyst(h.get("title")) else 1) if own(h) else (3 if OVERVIEW_RE.search(h.get("title") or "") else 2))


def nc_note(headlines: list[dict] | None) -> str | None:
    """04.12.2026 (А11): „заглавията са само общ преразказ на хода — не са катализатор“ (видовете по реда в NOT_CATALYST); без такива → None. Чиста функция."""
    kinds = {not_catalyst(h.get("title")) for h in headlines or []} - {None}
    if not kinds:
        return None
    return "заглавията са само " + " и ".join(NOT_CATALYST_BG[k] for k, _ in NOT_CATALYST if k in kinds) + " — не са катализатор"


def catalyst_headlines(headlines: list[dict] | None) -> list[dict]:
    """04.12.2026 (А11): заглавията без преразказите и целевите цени (8-K редовете от SEC остават) — това вижда моделът при етикета на катализатора. Чиста функция."""
    return [h for h in headlines or [] if h.get("source") == "SEC" or not not_catalyst(h.get("title"))]


def _nums(text: str) -> set[str]:
    return {m.replace(",", ".") for m in NUM_RE.findall(text or "")}


def verify_ai_item(item: dict, headlines: list[dict], tickers: set[str]) -> tuple[dict | None, str | None]:
    """
    Проверка от кода на отговора на AI за един тикър: тикърът е от заявката; катализаторът е от затворения списък; "изненада" е yes/no/unclear; резюмето е до 220 знака и НЕ съдържа число,
    което го няма в заглавията (всяко число в прозата се проверява). Връща ({catalyst, summary_bg, surprise}, причина за отхвърляне на резюмето | None) или (None, причина).
    """
    if not isinstance(item, dict) or str(item.get("ticker", "")).upper() not in tickers:
        return None, "тикър извън заявката"
    cat = item.get("catalyst") if item.get("catalyst") in CATALYSTS else "unknown"
    surprise = item.get("surprise") if item.get("surprise") in SURPRISE else "unclear"
    text = " ".join(h["title"] for h in headlines)
    summary, why = str(item.get("summary_bg") or "").strip(), None
    if config.EP_AI_LABEL_ONLY:                                          # 23.11.2026 (пакет 23.11, т. 3): само етикетът — резюмето и „изненадата“ на AI не се показват
        summary, surprise = "", "unclear"
    if summary:
        extra = _nums(summary) - _nums(text)
        if extra:
            why = f"резюмето съдържа число извън заглавията ({', '.join(sorted(extra))})"
            summary = ""
        elif len(summary) > 220:
            summary = summary[:217].rstrip() + "…"
    return {"ticker": str(item["ticker"]).upper(), "catalyst": cat, "catalyst_label": CATALYSTS[cat], "summary_bg": summary or None, "surprise": surprise}, why


SYSTEM_EP = ("Ти си помощник, който връща САМО валиден JSON. Класифицираш катализатора на голям after-hours гап нагоре на акция ВЪРХУ ФАКТИТЕ И ЗАГЛАВИЯТА, които са ти дадени. "
             "Не измисляй факти и не добавяй числа, цени, дати или проценти, които не са дословно в заглавията. Не давай препоръка за покупка или продажба.")


def code_facts(r: dict) -> dict:
    """
    23.11.2026 (пакет 23.11, т. 3): фактите от кода за реда — EPS при отчета (eps_surprise, само при 8-K т. 2.02) и точките на 8-K след затварянето (номер и английското
    заглавие). → {"eps_from_code": {...}?, "sec_8k_after_close": [...]?}. Чиста функция.
    """
    out = {}
    e = r.get("eps") or {}
    if e.get("reported") is not None:
        note = eps_note(e["reported"], e.get("estimate"), e.get("source"), e.get("surprise_pct"))          # 10.12.2026 (А1): различна / непотвърдена основа — без изненада
        out["eps_from_code"] = {"reported": e["reported"], "estimate": e.get("estimate"), "surprise_pct": None if note else e.get("surprise_pct"), **({"basis": note} if note else {})}
    elif e.get("error"):
        out["eps_from_code"] = f"не е наличен ({e['error']})"
    if r.get("filings_8k"):
        out["sec_8k_after_close"] = [f"{f['accepted_et']} ET — " + "; ".join(f"Item {c} {en}" for c, en, _ in f["items"]) for f in r["filings_8k"]]
    elif r.get("filings_error"):
        out["sec_8k_after_close"] = "не се провери (EDGAR не отговори) — липсата НЕ значи, че няма 8-K"     # 04.11.2026 (С1)
    return out


def _build_prompt(batch: list[dict]) -> str:
    cats = "\n".join(f'- "{k}": {v}' for k, v in CATALYSTS.items())
    if config.EP_AI_LABEL_ONLY:                                          # 23.11.2026 (пакет 23.11, т. 3): фактите от кода → само етикетът
        payload = [{"ticker": r["ticker"], "headlines": [h["title"] for h in catalyst_headlines(r["headlines"]) if h.get("source") != "SEC"], **code_facts(r)} for r in batch]   # 04.12 (А11)
        return (f"АКЦИИ С ГАП НАГОРЕ СЛЕД ЗАТВАРЯНЕ — фактите от кода и заглавията: {json.dumps(payload, ensure_ascii=False)}\n\n"
                f"\"eps_from_code\" е EPS при отчета срещу очаквания (от Yahoo, сметнато от кода); \"sec_8k_after_close\" са точките на 8-K, подаден от самата компания след "
                f"затварянето — най-прякото доказателство за причината; общите прегледи на пазара (фючърси, борсите в Азия) не са причина.\n\n"
                f"КАТАЛИЗАТОРИ (ползвай САМО тези ключове; ако фактите и заглавията не дават ясна причина — \"unknown\"):\n{cats}\n\n"
                f"За ВСЯКА акция върни САМО етикета \"catalyst\" (ключ) — без текст, без резюме, без оценка.\n\n"
                f"Връщай само JSON: {{\"items\": [{{\"ticker\": \"...\", \"catalyst\": \"...\"}}]}}")
    payload = [{"ticker": r["ticker"], "headlines": [h["title"] for h in catalyst_headlines(r["headlines"]) if h.get("source") != "SEC"],    # 04.12 (А11)
                **({"sec_8k_after_close": [f"{f['accepted_et']} ET — " + "; ".join(f"Item {c} {en}" for c, en, _ in f["items"]) for f in r["filings_8k"]]} if r.get("filings_8k") else {}),
                **({"sec_8k_after_close": "не се провери (EDGAR не отговори) — липсата НЕ значи, че няма 8-K"} if r.get("filings_error") and not r.get("filings_8k") else {})}   # 04.11.2026 (С1)
               for r in batch]
    return (f"АКЦИИ С ГАП НАГОРЕ СЛЕД ЗАТВАРЯНЕ (заглавия от Yahoo Finance): {json.dumps(payload, ensure_ascii=False)}\n\nКАТАЛИЗАТОРИ (ползвай САМО тези ключове; "
            f"ако заглавията не дават ясна причина — \"unknown\"):\n{cats}\n\n"
            f"\"sec_8k_after_close\" (ако го има) е 8-K, подаден от самата компания след затварянето — най-прякото доказателство за причината; общите прегледи на пазара (фючърси, борсите в Азия) не са причина.\n\nЗа ВСЯКА акция върни: \"catalyst\" (ключ), \"summary_bg\" (ЕДНО изречение на български до 200 знака, САМО по "
            f"заглавията, БЕЗ числа и проценти освен ако са дословно в заглавията), \"surprise\" (\"yes\"/\"no\"/\"unclear\" — изненада ли е новината за пазара според заглавията).\n\n"
            f"Връщай само JSON: {{\"items\": [{{\"ticker\": \"...\", \"catalyst\": \"...\", \"summary_bg\": \"...\", \"surprise\": \"...\"}}]}}")


def ep_catalyst_call(system: str, user: str) -> str:
    """
    AI извикването за катализатора на EP. Нарочно ИМЕНУВАНА функция, не lambda: ai_brief._call_claude етикетира секцията в brief["ai_usage"] по името на извикващата функция (ai_brief._SECTION_LABELS),
    а lambda излизаше като "<lambda>" (09.10.2026). Импортът е тук, за да остане graceful пътят на classify_catalysts (липсващ ai_brief → бележка, без падане).
    """
    from src import ai_brief
    return ai_brief._call_claude(system, user, max_tokens=1500)


def classify_catalysts(rows: list[dict], ai_call=None, batch_size: int = 5) -> tuple[dict[str, dict], list[str]]:
    """
    AI класифицира катализатора от заглавията — на batch-ове (правило 4 от CLAUDE.md); отговорът минава през verify_ai_item. Редове без заглавия не се пращат ("unknown", без AI).
    ai_call(system, user) -> JSON текст; по подразбиране ai_brief._call_claude + _parse_json. Връща ({тикър: резултат}, бележки за отхвърлено/пропаднало).
    """
    out: dict[str, dict] = {}
    notes: list[str] = []
    # 04.12.2026 (А11): само преразкази / целеви цени (и без 8-K и EPS от кода) → „Без ясен катализатор“ без AI — моделът не вижда тези заглавия
    has = lambda r: bool(catalyst_headlines(r.get("headlines")) or r.get("filings_8k") or (r.get("eps") or {}).get("reported") is not None)
    todo = [r for r in rows if r.get("headlines") and has(r)]
    for r in rows:
        if not r.get("headlines") or not has(r):
            out[r["ticker"]] = {"ticker": r["ticker"], "catalyst": "unknown", "catalyst_label": CATALYSTS["unknown"], "summary_bg": None, "surprise": "unclear",
                                **({"catalyst_note": nc_note(r["headlines"])} if r.get("headlines") else {})}
    if not todo:
        return out, notes
    if ai_call is None:
        try:
            from src import ai_brief
            ai_call = ep_catalyst_call
            parse = ai_brief._parse_json
        except Exception as e:
            notes.append(f"AI не е достъпен ({type(e).__name__})")
            for r in todo:
                out[r["ticker"]] = {"ticker": r["ticker"], "catalyst": "unknown", "catalyst_label": CATALYSTS["unknown"], "summary_bg": None, "surprise": "unclear"}
            return out, notes
    else:
        parse = json.loads
    for i in range(0, len(todo), batch_size):
        batch = todo[i:i + batch_size]
        tickers = {r["ticker"] for r in batch}
        try:
            data = parse(ai_call(SYSTEM_EP, _build_prompt(batch)))
            items = data.get("items") if isinstance(data, dict) else data
        except Exception as e:
            notes.append(f"AI партида {i // batch_size + 1} пропадна: {type(e).__name__}")
            items = []
        by = {str(x.get("ticker", "")).upper(): x for x in (items or []) if isinstance(x, dict)}
        for r in batch:
            v, why = verify_ai_item(by.get(r["ticker"]) or {}, r["headlines"], tickers) if r["ticker"] in by else (None, "няма отговор")
            if v is None:
                v = {"ticker": r["ticker"], "catalyst": "unknown", "catalyst_label": CATALYSTS["unknown"], "summary_bg": None, "surprise": "unclear"}
            if why:
                notes.append(f"{r['ticker']}: {why}")
            out[r["ticker"]] = v
    return out, notes


# ──────────────────────────────────────────────────────────────────────────
# Дневник: after-hours гап срещу реалния гап на отварянето (за решение след 4–6 седмици)
# ──────────────────────────────────────────────────────────────────────────
LOG_MAX = 500


def next_session(d: dt.date) -> dt.date:
    from src import sessions
    return sessions.next_session(d)                               # 20.10.2026: src/sessions.py


# 04.12.2026 (пакет 30.11–04.12, А3): записите в дневника отпреди правилото за различните цени, измерени по реалните 5-мин. бари на Yahoo (04.12) — белег, не триене;
# извън статистиката (summarize_log / summarize_journal). Останалите 10 after-hours записа (08.10–17.11) имат от 6 (HUM) до 118 различни цени в зоната на гапа.
PHANTOM_AH = {("RVTY", "2026-11-27"): "2 бара след затварянето (14:10, 14:15 Ню Йорк) с една цена $181.2635 и нулев обем; отвори +0.79%"}


# 10.12.2026 (пакет 10.12, А5): записите, изкривени от сплит (after-hours цената — преди сплита, затварянето — след) — белег "split_artifact", извън статистиката
SPLIT_AH = {("SITM", "2026-12-04"): "сплит 3:1 на 07.12 — after-hours цената $415.00 е преди сплита, затварянето $141.42 — след; в една основа $138.33, −2.2% (не е гап)"}


def mark_phantoms(log: dict) -> int:
    """Белегът "phantom" върху известните фантомни записи (PHANTOM_AH) и (10.12.2026, А5) "split_artifact" върху SPLIT_AH. Идемпотентно. → колко са отбелязани сега."""
    n = 0
    for e in log.get("entries") or []:
        why = PHANTOM_AH.get((e.get("ticker"), e.get("session")))
        if why and not e.get("phantom"):
            e["phantom"] = {"why": why, "marked": "2026-12-04"}
            n += 1
        why = SPLIT_AH.get((e.get("ticker"), e.get("session")))
        if why and not e.get("split_artifact"):
            e["split_artifact"] = {"why": why, "marked": "2026-12-10"}
            n += 1
    return n


def load_log(path=None) -> dict:
    p = pathlib.Path(path or config.QM_EP_LOG_FILE)
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(d.get("entries"), list):
            mark_phantoms(d)                                                            # 04.12.2026 (А3)
            return d
        return {"entries": []}
    except FileNotFoundError:
        return {"entries": []}
    except Exception as e:
        print(f"[qm_ep] дневникът е нечетим, започвам от празен: {type(e).__name__}: {e}")
        return {"entries": []}


def save_log(log: dict, path=None) -> None:
    p = pathlib.Path(path or config.QM_EP_LOG_FILE)
    try:
        p.parent.mkdir(exist_ok=True)
        log["entries"] = log["entries"][-LOG_MAX:]
        p.write_text(json.dumps(log, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    except Exception as e:
        print(f"[qm_ep] дневникът не се записа: {type(e).__name__}: {e}")


def add_entries(log: dict, rows: list[dict], brief_date: str) -> int:
    """Записва ВСИЧКИ after-hours гапове ≥ прага (и "непренебрегнатите") — по тикър и сесия, без дубликати. Връща броя нови."""
    have = {(e["ticker"], e["session"]) for e in log["entries"]}
    n = 0
    for r in rows:
        if (r["ticker"], r["session"]) in have:
            continue
        log["entries"].append({"ticker": r["ticker"], "session": r["session"], "brief_date": brief_date,
                               "gap_session": next_session(dt.date.fromisoformat(r["session"])).isoformat(), "prev_close": round(r["prev_close"], 4),
                               "ah_price": round(r["ah_price"], 4), "ah_gap_pct": round(r["gap_pct"], 2), "ah_bars": r["ah_bars"], "ah_volume": r["ah_volume"],
                               "neglect": r.get("neglect"), "ret63_pct": None if r.get("ret63_pct") is None else round(r["ret63_pct"], 1),
                               "open_gap_pct": None, "close_pct": None, "high_pct": None, "resolved_on": None,
                               **({"split": {k: r["split"][k] for k in ("ratio", "date", "ah_price_raw")}} if r.get("split") else {})})      # 10.12.2026 (А5)
        n += 1
    return n




def r_after_open(d: pd.DataFrame | None, gap_session: str, stop_adr: float | None = None, sessions_n: int | None = None) -> dict | None:
    """
    10.12.2026 (пакет 10.12, А5): резултатът в R след отварянето — „83% държат“ мери само дали гапът оцелява до отварянето. Вход = Open на деня на гапа, стоп = вход × (1 − stop_adr × ADR20 %)
    (ADR20 — 20-те сесии преди гапа, trade_levels; като максималния стоп на картата), 1R = вход − стоп. Ден 1: Low ≤ стоп → −1R (консервативно — редът в деня не се знае), иначе
    (Close − вход) / 1R. 5 сесии: първият ден с Low ≤ стоп → −1R, иначе по Close на 5-ата сесия; още няма 5 сесии → r5 None. Без 20 бара преди гапа → None. Чиста функция.
    """
    stop_adr = config.QM_EP_STOP_ADR if stop_adr is None else stop_adr
    sessions_n = config.EP_R_OPEN_SESSIONS if sessions_n is None else sessions_n
    if d is None or d.empty:
        return None
    ts = pd.Timestamp(gap_session)
    if ts not in d.index:
        return None
    pos = int(d.index.get_loc(ts))
    n_adr = trade_levels.ADR_BARS
    if pos < n_adr:
        return None
    o, h, l, c = (d[k].to_numpy(dtype=float) for k in ("Open", "High", "Low", "Close"))
    adr = trade_levels.adr_window(h[pos - n_adr:pos], l[pos - n_adr:pos])
    if not adr or not o[pos] or o[pos] <= 0:
        return None
    entry = float(o[pos])
    stop = entry * (1 - stop_adr * adr / 100)
    risk = entry - stop
    if risk <= 0:
        return None
    r = lambda px: round(float((px - entry) / risk), 2)
    r1 = -1.0 if l[pos] <= stop else r(c[pos])
    r5, r5_day, stopped = None, None, None
    for k in range(sessions_n):
        i = pos + k
        if i >= len(d):
            break
        if l[i] <= stop:
            r5, r5_day, stopped = -1.0, k + 1, True
            break
        if k == sessions_n - 1:
            r5, r5_day, stopped = r(c[i]), sessions_n, False
    return {"entry": round(entry, 4), "stop": round(stop, 4), "adr": round(float(adr), 2), "r1": r1, "r5": r5, "r5_day": r5_day, "stopped": stopped}


def resolve_entries(log: dict, today: dt.date, daily_fetch=None) -> int:
    """
    Попълва реалния гап на отварянето (Open на gap_session спрямо затварянето на сесията), деня (close %, high %) за записите, чиято gap_session вече е минала. Връща броя разрешени.
    10.12.2026 (пакет 10.12, А5): и "r_open" (r_after_open) — в същото теглене; записите без R (и отпреди) или с още непълни 5 сесии — до EP_R_OPEN_MAX_AGE_DAYS след гапа.
    """
    daily_fetch = daily_fetch or fetch_daily
    todo = [e for e in log["entries"] if e.get("open_gap_pct") is None and dt.date.fromisoformat(e["gap_session"]) < today]
    r_todo = [e for e in log["entries"] if e.get("open_gap_pct") is not None and (e.get("r_open") is None or e["r_open"].get("r5") is None)
              and dt.date.fromisoformat(e["gap_session"]) >= today - dt.timedelta(days=config.EP_R_OPEN_MAX_AGE_DAYS) and not e.get("r_open_na")]
    if not todo and not r_todo:
        return 0
    daily = daily_fetch(sorted({e["ticker"] for e in todo + r_todo}))
    for e in r_todo:                                                                   # 10.12.2026 (А5)
        try:
            ro = r_after_open(daily.get(e["ticker"]), e["gap_session"])
        except Exception as ex:
            print(f"[qm_ep] R след отварянето {e['ticker']}: {type(ex).__name__}: {ex}")
            ro = None
        if ro:
            e["r_open"] = ro
    n = 0
    for e in todo:
        d = daily.get(e["ticker"])
        if d is None or d.empty:
            continue
        ts = pd.Timestamp(e["gap_session"])
        if ts not in d.index:
            continue
        row = d.loc[ts]
        pc = e["prev_close"]
        e.update(open_gap_pct=round((float(row["Open"]) / pc - 1) * 100, 2), close_pct=round((float(row["Close"]) / pc - 1) * 100, 2),
                 high_pct=round((float(row["High"]) / pc - 1) * 100, 2), resolved_on=today.isoformat())
        try:                                                                           # 10.12.2026 (А5): R след отварянето — от същите бари
            ro = r_after_open(d, e["gap_session"])
            if ro:
                e["r_open"] = ro
        except Exception as ex:
            print(f"[qm_ep] R след отварянето {e['ticker']}: {type(ex).__name__}: {ex}")
        n += 1
    return n


def r_stats(entries: list[dict]) -> dict:
    """10.12.2026 (А5): R след отварянето за реда на дневника — ден 1 и 5 сесии: N, средно, медиана, дял на печелившите, спрени. Чиста функция."""
    out = {}
    for k in ("r1", "r5"):
        xs = [e["r_open"][k] for e in entries if isinstance(e.get("r_open"), dict) and e["r_open"].get(k) is not None]
        xs = [float(x) for x in xs]
        out[k] = ({"n": len(xs), "avg": round(sum(xs) / len(xs), 2), "median": round(statistics.median(xs), 2), "win_pct": round(100 * sum(1 for x in xs if x > 0) / len(xs)),
                   "stopped": sum(1 for x in xs if x <= -1.0)} if xs else {"n": 0})
    return out


def preopen_gaps(today: dt.date, folder=None, max_days: int = 30) -> list[dict]:
    """
    12.11.2026 (т. 2, CRWV 11.11): гаповете ≥ PREOPEN_GAP_PCT от карето в 15:05 (data/preopen/<дата>.json) на минали дни (до max_days назад) — за дневника. Пълният списък
    ("gaps_all", от 12.11), иначе показаните ("gaps", до PREOPEN_MAX_ROWS). → [{ticker, session, gap_session, prev_close, pm_price, pm_gap_pct, pm_last_ny, neglect, ret63_pct}].
    Нечетим файл — пропуска се (graceful).
    """
    d = pathlib.Path(folder or config.DATA_DIR / "preopen")
    out = []
    try:
        files = sorted(d.glob("*.json"))
    except Exception:
        return out
    for f in files:
        try:
            day = dt.date.fromisoformat(f.stem)
        except ValueError:
            continue
        if not (today - dt.timedelta(days=max_days) <= day < today):
            continue
        try:
            p = json.loads(f.read_text(encoding="utf-8"))
        except Exception as e:
            print(f"[qm_ep] {f.name} не се прочете за дневника: {type(e).__name__}")
            continue
        for g in (p.get("gaps_all") if p.get("gaps_all") is not None else p.get("gaps")) or []:
            try:
                out.append({"ticker": g["ticker"], "session": g["session"], "gap_session": day.isoformat(), "prev_close": round(float(g["prev_close"]), 4),
                            "pm_price": round(float(g["pm_price"]), 4), "pm_gap_pct": round(float(g["gap_pct"]), 2), "pm_last_ny": g.get("pm_last_ny"),
                            "neglect": g.get("neglect"), "ret63_pct": None if g.get("ret63_pct") is None else round(g["ret63_pct"], 1)})
            except (KeyError, TypeError, ValueError):
                continue
    return out


def add_preopen_entries(log: dict, rows: list[dict], brief_date: str) -> tuple[int, int]:
    """
    12.11.2026 (т. 2): гаповете от 15:05 в дневника — нов запис (source "preopen", без after-hours част) или, ако същият гап (тикър, сесия) вече е записан от сутрешния
    after-hours, премаркетът се добавя към него (pm_*). Записите се разрешават от resolve_entries както after-hours (отваряне, затваряне, връх). → (нови, допълнени).
    """
    have = {(e["ticker"], e["session"]): e for e in log["entries"]}
    added = merged = 0
    for r in rows:
        e = have.get((r["ticker"], r["session"]))
        pm = {"pm_price": round(r["pm_price"], 4), "pm_gap_pct": r["pm_gap_pct"], "pm_last_ny": r.get("pm_last_ny")}
        if e is not None:
            if e.get("pm_gap_pct") is None:
                e.update(pm)
                merged += 1
            continue
        e = {"ticker": r["ticker"], "session": r["session"], "brief_date": brief_date, "source": "preopen", "gap_session": r["gap_session"],
             "prev_close": round(r["prev_close"], 4), **pm, "ah_price": None, "ah_gap_pct": None, "ah_bars": None, "ah_volume": None,
             "neglect": r.get("neglect"), "ret63_pct": r.get("ret63_pct"), "open_gap_pct": None, "close_pct": None, "high_pct": None, "resolved_on": None}
        log["entries"].append(e)
        have[(r["ticker"], r["session"])] = e
        added += 1
    return added, merged


def summarize_preopen(entries: list[dict]) -> dict:
    """12.11.2026 (т. 2): гаповете от 15:05 срещу отварянето и затварянето — колко са, колко са разрешени, колко отварят ≥ прага, медианите. Чиста функция."""
    pm = [e for e in entries if e.get("pm_gap_pct") is not None]
    res = [e for e in pm if e.get("open_gap_pct") is not None]
    out = {"entries": len(pm), "resolved": len(res), "since": min((e["gap_session"] for e in pm), default=None), "held_at_open": None,
           "median_open_gap_pct": None, "median_close_pct": None}
    if res:
        out.update(held_at_open=sum(1 for e in res if e["open_gap_pct"] >= config.QM_EP_GAP_PCT),
                   median_open_gap_pct=round(statistics.median(e["open_gap_pct"] for e in res), 2),
                   median_close_pct=round(statistics.median(e["close_pct"] for e in res if e.get("close_pct") is not None), 2) if any(e.get("close_pct") is not None for e in res) else None)
    return out


def summarize_journal(entries: list[dict], gap_days: set | None = None) -> dict:
    """
    27.11.2026 (уикенд пакет, т. 12): ЕДИН ред за страницата — всички разрешени гапове в дневника (after-hours и от карето в 09:05), без дните на пазарен гап (gap_session — денят на
    отварянето; по реалното отваряне на QQQ / SPY, market_gap.open_gaps): N, колко % отварят ≥ прага (издържат), медианата на гапа на отварянето. Детайлите остават в данните
    (log.yesterday, log.yesterday_pm, summarize_log, summarize_preopen). Чиста функция.
    """
    gd = set(gap_days or ())
    res = [e for e in entries or [] if e.get("open_gap_pct") is not None and not e.get("phantom") and not e.get("split_artifact")]   # 04.12.2026 (А3): без фантомните; 10.12 (А5): и сплита
    out_gap = [e for e in res if e.get("gap_session") in gd]
    keep = [e for e in res if e.get("gap_session") not in gd]
    out = {"n": len(keep), "excluded": len(out_gap), "excluded_days": sorted({e["gap_session"] for e in out_gap}),
           "since": min((e.get("gap_session") for e in keep if e.get("gap_session")), default=None), "held_pct": None, "median_open_gap_pct": None,
           "phantom": [{"ticker": e.get("ticker"), "session": e.get("session")} for e in entries or [] if e.get("phantom")],          # 04.12.2026 (А3): за реда — кои са извън
           "split": [{"ticker": e.get("ticker"), "session": e.get("session"), "why": e["split_artifact"].get("why")} for e in entries or [] if e.get("split_artifact")]}   # 10.12.2026 (А5)
    if keep:
        out.update(held_pct=round(100 * sum(1 for e in keep if e["open_gap_pct"] >= config.QM_EP_GAP_PCT) / len(keep), 0),
                   median_open_gap_pct=round(statistics.median(e["open_gap_pct"] for e in keep), 2))
    out["r_open"] = {**r_stats(keep), "stop_adr": config.QM_EP_STOP_ADR, "sessions": config.EP_R_OPEN_SESSIONS}            # 10.12.2026 (пакет 10.12, А5): R след отварянето
    return out


def summarize_log(entries: list[dict]) -> dict:
    """
    AH гап срещу реалния гап на отварянето: колко са разрешени, колко отварят ≥ прага, медианно разминаване, корелация.
    12.11.2026 (т. 2): само записите с after-hours гап — гаповете само от 15:05 (source "preopen") са в summarize_preopen.
    """
    entries = [e for e in entries if e.get("ah_gap_pct") is not None and not e.get("phantom") and not e.get("split_artifact")]   # 04.12.2026 (А3): без фантомните; 10.12 (А5): и сплита
    res = [e for e in entries if e.get("open_gap_pct") is not None]
    out = {"entries": len(entries), "resolved": len(res), "held_at_open": None, "held_share_pct": None, "median_diff_pp": None, "corr": None, "median_open_gap_pct": None}
    if not res:
        return out
    thr = config.QM_EP_GAP_PCT
    held = [e for e in res if e["open_gap_pct"] >= thr]
    diffs = [e["open_gap_pct"] - e["ah_gap_pct"] for e in res]
    out.update(held_at_open=len(held), held_share_pct=round(100 * len(held) / len(res), 0), median_diff_pp=round(statistics.median(diffs), 2),
               median_open_gap_pct=round(statistics.median(e["open_gap_pct"] for e in res), 2))
    if len(res) >= 3:
        a, b = np.array([e["ah_gap_pct"] for e in res]), np.array([e["open_gap_pct"] for e in res])
        out["corr"] = round(float(np.corrcoef(a, b)[0, 1]), 2) if a.std() > 0 and b.std() > 0 else None
    return out


# ──────────────────────────────────────────────────────────────────────────
# Оркестрация
# ──────────────────────────────────────────────────────────────────────────
def sector_bounce(tickers: list[str], industry: dict | None = None) -> list[dict]:
    """
    06.11.2026 (пакет 05–06.11, т. 10): ≥ config.EP_BOUNCE_MIN_GAPS гапа в един ден от една индустрия → [{"group", "tickers", "text"}]: това е отскок на индустрията, не новина за всяка компания поотделно.
    Реално 06.11, 09:05 Ню Йорк: LRCX, SITM, MKSI, COHR след срива от 05.11 (ABNB — с отчет — не влиза). industry — тикър → GICS Sub-Industry (screener.LAST_UNIVERSE_INDUSTRY); групи — config.EP_INDUSTRY_GROUPS.
    Тикър без индустрия не се брои. Чиста функция, без industry — от последния build_universe.
    """
    if industry is None:
        from src import screener
        industry = screener.LAST_UNIVERSE_INDUSTRY
    groups: dict[str, list[str]] = {}
    for t in dict.fromkeys(tickers or []):
        sub = (industry or {}).get(t)
        if sub:
            groups.setdefault(config.EP_INDUSTRY_GROUPS.get(sub, sub), []).append(t)
    out = []
    for g, ts in groups.items():
        if len(ts) >= config.EP_BOUNCE_MIN_GAPS:
            names = ", ".join(ts[:-1]) + " и " + ts[-1]
            out.append({"group": g, "tickers": ts, "text": f"Секторен отскок: {names} — {len(ts)} гапа от една индустрия ({g}); не е новина за всяка компания поотделно."})
    return out


def run(universe: list[str], today: dt.date | None = None, *, fetch_5m_fn=None, fetch_daily_fn=None, headlines_fn=None, ai_call=None, name_lookup=None, log_path=None, filings_fn=None,
        preopen_dir=None, gap_days_fn=None, splits: list[dict] | None = None) -> dict:
    """
    След затваряне → гапове ≥ 10% → (нейният) ръст за 3 месеца, ADR, максимален стоп → заглавия + AI класификация на катализатора за показаните → дневник. Връща
    {"ok", "session", "rows" (показаните — "пренебрегнати", най-много QM_EP_MAX_ROWS), "not_neglected" (останалите гапове ≥ 10%), "diag", "log" (обобщение), "notes"}. Не вдига.
    """
    today = today or dt.date.today()
    out = {"ok": False, "session": None, "rows": [], "not_neglected": [], "diag": {}, "log": {}, "notes": []}
    LAST_BAR_DATES.clear()
    try:
        f5, st = (fetch_5m_fn or fetch_5m)(universe)
        gappers, diag = scan_after_hours(f5, splits=splits)                             # 10.12.2026 (А5): сплитът между сесията и гапа
        diag.update(st)
        out.update(session=diag.get("session"), diag=diag, ok=bool(f5) and st.get("batches_failed", 0) < max(1, st.get("batches", 1)))
        daily = (fetch_daily_fn or fetch_daily)([g["ticker"] for g in gappers]) if gappers else {}
        allrows = enrich_gappers(gappers, daily)
        shown = [r for r in allrows if r["neglect"] and r["liquid"] and r["gap_pct"] >= config.QM_EP_GAP_PCT][:config.QM_EP_MAX_ROWS]
        out["sector_bounce"] = sector_bounce([r["ticker"] for r in allrows if r["gap_pct"] >= config.QM_EP_GAP_PCT])      # 06.11.2026 (т. 10): всички гапове на деня, не само показаните
        out["not_neglected"] = [{"ticker": r["ticker"], "gap_pct": round(r["gap_pct"], 1), "ret63_pct": None if r["ret63_pct"] is None else round(r["ret63_pct"], 0),
                                 "why": "липсват дневни данни" if r["neglect"] is None else f"ръст {r['ret63_pct']:.0f}% за 3 месеца > {config.QM_EP_NEGLECT_RET63_PCT:g}%"}
                                for r in allrows if r not in shown and (r["neglect"] is not True or not r["liquid"])]
        since = dt.datetime.combine(dt.date.fromisoformat(diag["session"]) if diag.get("session") else today, dt.time(0, 0)) - dt.timedelta(days=1)
        for r in shown:
            if name_lookup:
                try:
                    r["company"] = name_lookup(r["ticker"]) or r["ticker"]
                except Exception:
                    r["company"] = r["ticker"]
            # 21.10.2026 (етап 4): новината за самата компания — 8-K след затварянето (първи ред), после нейните заглавия, общите прегледи на пазара — последни
            src = catalyst_sources(r["ticker"], diag.get("session"), since, filings_fn=filings_fn, headlines_fn=headlines_fn)     # 04.11.2026 (С1): „не се провери“ ≠ „няма“
            r["filings_8k"], r["filings_error"], r["headlines_error"] = src["filings_8k"], src["filings_error"], src["headlines_error"]
            r["headlines"] = [filing_headline(f) for f in r["filings_8k"]] + rank_headlines(src["headlines_raw"], r["ticker"], r.get("company"))
            if config.ENABLE_GAP_CAUSE:                                                            # 02.01.2027 (news-0201 т. 43): вечнозелените — никога
                from src import gap_cause
                r["headlines"] = [h for h in r["headlines"] if h.get("source") == "SEC" or not gap_cause.evergreen(h.get("title"))]
            if has_202(r["filings_8k"]):                                                           # 17.11.2026 (пакет 1, т. 6): отчет — изненадата в EPS, заглавия само за отчета
                r["headlines"] = earnings_headlines(r["headlines"])
                r["eps"] = eps_surprise(r["ticker"], diag.get("session"))                         # 23.11.2026 (т. 3): и към AI като факт от кода
                r["earnings_text"] = earnings_line(r["eps"])
            elif config.ENABLE_GAP_CAUSE:                                                          # т. 43: причината по реда на gap_cause — фийдовете, темата, по тикъра
                r["cause"] = ep_cause(r, src["headlines_raw"], diag.get("session"),            # „сега“ — часът на брифа за деня (реплей / тест — 06:30 UTC на деня)
                                      now_utc=None if today == dt.date.today() else dt.datetime.combine(today, dt.time(6, 30), dt.timezone.utc))
                sec = [h for h in r["headlines"] if h.get("source") == "SEC"]
                c = r["cause"]
                head = [{"title": c["title"], "published": c.get("published"), "source": c.get("source")}] if c and c["kind"] != "theme" else []
                rest = [h for h in r["headlines"] if h.get("source") != "SEC" and (not head or h.get("title") != head[0]["title"]) and gap_cause.is_news(h.get("title"))
                        and gap_cause.names_company(h.get("title") or "", r["ticker"], r.get("company"))] if head else []
                r["headlines"] = sec + head + rest                                                 # без причина — само 8-K; другите новини за компанията — след нея
            r["sources_note"] = sources_note(r)
        cls, notes = classify_catalysts(shown, ai_call)
        out["notes"] += notes
        for r in shown:
            r.update({k: v for k, v in (cls.get(r["ticker"]) or {}).items() if k != "ticker"})
            r["ah_volume_available"] = bool(r["ah_volume"] and r["ah_volume"] > 0)
            r["headlines"] = r.get("headlines", [])[:3]
        out["rows"] = shown
        # дневник: ВСИЧКИ гапове; разрешаване на по-старите; обобщение
        log = load_log(log_path)
        added = add_entries(log, allrows, today.isoformat())
        # 12.11.2026 (т. 2, CRWV 11.11): и гаповете от карето в 15:05 (data/preopen/) — записват се тук, в сутрешния бриф (един писач на дневника), и се разрешават веднага
        pm_added, pm_merged = add_preopen_entries(log, preopen_gaps(today, preopen_dir), today.isoformat())
        resolved = resolve_entries(log, today, fetch_daily_fn)
        save_log(log, log_path)
        yesterday = [{"ticker": x["ticker"], "session": x["session"], "gap_session": x["gap_session"], "ah_gap_pct": x["ah_gap_pct"], "open_gap_pct": x["open_gap_pct"],
                      "close_pct": x.get("close_pct"), "held": bool(x["open_gap_pct"] >= config.QM_EP_GAP_PCT)}
                     for x in log["entries"] if x.get("resolved_on") == today.isoformat() and x.get("open_gap_pct") is not None and x.get("ah_gap_pct") is not None]
        from src import sessions
        prev = sessions.prev_session(today).isoformat()
        yesterday_pm = [{"ticker": x["ticker"], "gap_session": x["gap_session"], "pm_gap_pct": x["pm_gap_pct"], "pm_last_ny": x.get("pm_last_ny"), "ah_gap_pct": x.get("ah_gap_pct"),
                         "open_gap_pct": x["open_gap_pct"], "close_pct": x.get("close_pct"), "held": bool(x["open_gap_pct"] >= config.QM_EP_GAP_PCT)}
                        for x in log["entries"] if x.get("resolved_on") == today.isoformat() and x.get("open_gap_pct") is not None
                        and x.get("pm_gap_pct") is not None and x["gap_session"] == prev]           # допълнените назад (до 30 дни) — само в общия брой
        try:                                                                                     # 27.11.2026 (т. 12): един ред — без дните на пазарен гап (по отварянето)
            from src import market_gap
            starts = [e.get("gap_session") for e in log["entries"] if e.get("gap_session")]
            gmap = (gap_days_fn or market_gap.open_gap_days)((dt.date.fromisoformat(min(starts)) - dt.timedelta(days=7)).isoformat()) if starts else {}
            gap_days = {d for d, v in (gmap or {}).items() if v.get("gap")}
        except Exception as e:
            print(f"[qm_ep] дните на пазарен гап: {type(e).__name__}: {e}")
            gap_days = set()
        out["log"] = {**summarize_log(log["entries"]), "journal": summarize_journal(log["entries"], gap_days),
                      "added_today": added, "resolved_today": resolved, "yesterday": yesterday,
                      "preopen": {**summarize_preopen(log["entries"]), "added_today": pm_added, "merged_today": pm_merged}, "yesterday_pm": yesterday_pm}
        print(f"[qm_ep] сесия {diag.get('session')}: {len(gappers)} after-hours гапа ≥ {config.QM_EP_GAP_PCT:g}%, показани {len(shown)} (пренебрегнати), "
              f"останали {len(out['not_neglected'])}; дневник: {out['log']['entries']} записа, {out['log']['resolved']} разрешени; "
              f"от карето в 15:05: {out['log']['preopen']['entries']} (нови {pm_added}, допълнени {pm_merged})")
    except Exception as e:
        out["notes"].append(f"{type(e).__name__}: {e}")
        out["ok"] = False
        print(f"[qm_ep] наблюдението пропадна: {type(e).__name__}: {e}")
    return out


def ep_cause(r: dict, headlines_raw: list | None, session: str | None, now_utc: dt.datetime | None = None) -> dict | None:
    """
    02.01.2027 (news-0201 т. 43): причината за сутрешния гап — gap_cause.pick върху пула на сутрешните новини (news_aggregator.LAST_RAW + LAST_FRONT — стъпката „news“ е преди
    EP), темата на групата (screener.LAST_UNIVERSE_INDUSTRY) и заглавията по тикъра. Провал → None.
    """
    try:
        from src import gap_cause, news_aggregator as na, screener
        name = r.get("company") if r.get("company") != r.get("ticker") else screener.LAST_UNIVERSE_NAME.get(r.get("ticker"))
        return gap_cause.pick(r["ticker"], name, pool=list(na.LAST_RAW) + list(na.LAST_FRONT), ticker_headlines=headlines_raw,
                              industry=screener.LAST_UNIVERSE_INDUSTRY.get(r["ticker"]), session=session, now_utc=now_utc)
    except Exception as e:
        print(f"[qm_ep] причината {r.get('ticker')}: {type(e).__name__}: {e}")
        return None


def catalyst_sources(sym: str, session: str | None, since: dt.datetime, *, filings_fn=None, headlines_fn=None, now_utc: dt.datetime | None = None) -> dict:
    """
    04.11.2026 (четвърти преглед, С1): 8-K и заглавията за един тикър с изричен статус — {"filings_8k": [...], "filings_error": str|None, "headlines_raw": [...],
    "headlines_error": str|None}. None от източника или изключение → празен списък + причината („не се провери“), не „няма“. Ползват го сутрешният EP и обновяването преди отварянето.
    """
    out = {"filings_8k": [], "filings_error": None, "headlines_raw": [], "headlines_error": None}
    LAST_FILINGS_ERR.pop(sym, None); LAST_HEADLINES_ERR.pop(sym, None)
    try:
        fs = (filings_fn or company_filings)(sym, session, now_utc=now_utc) if now_utc is not None else (filings_fn or company_filings)(sym, session)
        if fs is None:
            out["filings_error"] = LAST_FILINGS_ERR.get(sym) or "EDGAR: не се провери"
        else:
            out["filings_8k"] = fs
    except Exception as e:
        out["filings_error"] = f"EDGAR: {type(e).__name__}"
        print(f"[qm_ep] 8-K {sym}: {type(e).__name__}: {e}")
    try:
        hl = (headlines_fn or fetch_headlines)(sym, since)
        if hl is None:
            out["headlines_error"] = LAST_HEADLINES_ERR.get(sym) or "Yahoo RSS: не се провериха"
        else:
            out["headlines_raw"] = hl
    except Exception as e:
        out["headlines_error"] = f"Yahoo RSS: {type(e).__name__}"
        print(f"[qm_ep] заглавия {sym}: {type(e).__name__}: {e}")
    return out


RED_8K_TEXT = {"4.02": "non-reliance: компанията обявява, че по-рано публикувани финансови отчети вече не са надеждни — предстои преизчисляване (restatement)"}


def red_8k(filings: list | None) -> list[str]:
    """
    10.11.2026 (т. 1, AAON 09.11): отделни червени предупреждения за точките от config.EP_RED_8K_ITEMS (4.02) в 8-K на реда —
    „⚠ 8-K т. 4.02 (09.11): non-reliance: …“. Приема и двата записа: сутрешния (items = [[код, en, bg], …]) и този в карето
    преди отварянето (items = ["4.02", …]). Без 8-K или без такава точка → []. Чиста функция.
    """
    out = []
    for f in filings or []:
        codes = {(x if isinstance(x, str) else (x[0] if x else "")) for x in (f.get("items") or [])}
        when = str(f.get("accepted_et") or f.get("date") or "")
        for c in config.EP_RED_8K_ITEMS:
            if c in codes:
                line = f"⚠ 8-K т. {c}" + (f" ({when[8:10]}.{when[5:7]})" if len(when) >= 10 else "") + f": {RED_8K_TEXT.get(c, ITEMS_8K.get(c, ('', f'т. {c}'))[1])}"
                if line not in out:
                    out.append(line)
    return out


# ──────────────────────────────────────────────────────────────────────────
# 17.11.2026 (пакет 1, т. 6): гап с 8-K т. 2.02 (резултати) — „отчет“ + изненадата в EPS (Yahoo, earnings dates), а заглавие само ако е за отчета или прогнозата.
# Реално: в карето в 15:05 APP (05.11) беше с „ETFs Are Net Sellers of AppLovin (APP) on Nov. 3“, AAON (10.11) — с „The Aaon Group Announces Quarterly Cash Dividend“,
# а и двете бяха с 8-K т. 2.02 от предишната вечер (APP: EPS $4.30 срещу $4.03, +6.7%; AAON: $0.83 срещу $0.58, +43.5%).
# ──────────────────────────────────────────────────────────────────────────
EARN_HEADLINE_RE = re.compile(r"\b(?:earnings|results|revenue|sales|EPS|guidance|outlook|forecast|profit|loss|beats?|miss(?:es|ed)?|tops?|surpass\w*|"
                              r"raises?|lowers?|cuts?|reaffirms?|Q[1-4]|fiscal|quarter(?:ly)?\s+(?:results|earnings|revenue|sales|profit))\b", re.I)
_NOT_EARN_RE = re.compile(r"\bdividend\b|\bnet (?:sellers|buyers)\b|\bETFs?\b", re.I)


def has_202(filings: list | None) -> bool:
    """8-K с т. 2.02 сред подаванията на реда — и в двата записа (сутрин: [[код, en, bg], …]; карето: ["2.02", …]). Чиста функция."""
    return any(any((x if isinstance(x, str) else (x[0] if x else "")) == "2.02" for x in (f.get("items") or [])) for f in filings or [])


def earnings_headlines(headlines: list[dict] | None) -> list[dict]:
    """Само заглавията за отчета или прогнозата (EARN_HEADLINE_RE, без дивиденти и потоци в ETF); редовете на 8-K (source SEC) остават. Чиста функция."""
    return [h for h in headlines or [] if h.get("source") == "SEC" or (EARN_HEADLINE_RE.search(h.get("title") or "") and not _NOT_EARN_RE.search(h.get("title") or ""))]


def eps_num(s) -> float | None:
    """„$1.94“, „($0.12)“ (отрицателно), „1,234.5“ → число; иначе None. Чиста функция."""
    if isinstance(s, (int, float)):
        return float(s)
    t = str(s or "").replace("$", "").replace(",", "").strip()
    neg = t.startswith("(") and t.endswith(")")
    try:
        v = float(t.strip("()"))
    except ValueError:
        return None
    return -v if neg else v


def eps_basis(reported, estimate) -> str | None:
    """
    27.11.2026 (уикенд пакет, т. 9): различна основа на отчетения и очаквания EPS (GAAP срещу коригиран, тримесечие срещу година) → бележка; иначе None. Признаци: противоположни
    знаци или — при очакване ≥ $0.50 по модул — отношение извън [0.4; 2.5]. Реално 25.11, 07:30: DELL $2.35 срещу $6.55 (Nasdaq; реакцията след затварянето +1.2%). Чиста функция.
    """
    if not isinstance(reported, (int, float)) or not isinstance(estimate, (int, float)) or estimate == 0:
        return None
    if reported * estimate < 0 or (abs(estimate) >= 0.5 and not 0.4 <= reported / estimate <= 2.5):
        return "основата е различна (вероятно GAAP срещу коригирана) — изненадата не се смята"
    return None


# 10.12.2026 (пакет 10.12, А1): Nasdaq без сметната изненада — числото е предварително. Реално (сутрешните брифове срещу прессъобщенията, 8-K ex. 99.1):
# AVGO 10.12 $1.61 (GAAP $3.22, коригиран $3.91; Nasdaq по-късно $3.60), MRVL 02.12 $0.62 (GAAP $0.75, коригиран $1.11), DELL 25.11 $2.35 (коригиран $9.45) —
# и трите без „surprise“ в Nasdaq; Yahoo даде коригираното число и в четирите случая с 8-K (+ AVAV $0.89).
EPS_UNCONFIRMED = "основата не е потвърдена (Nasdaq още не е сметнал изненадата — числото е предварително) — изненадата не се смята"


def eps_note(reported, estimate, source: str | None = None, surprise_pct=None) -> str | None:
    """
    10.12.2026 (пакет 10.12, А1): сравнява се САМО еднаква основа → бележка, ако не е; иначе None. eps_basis (знак / отношение) + Nasdaq без сметната изненада
    (EPS_UNCONFIRMED). Двойката на Yahoo („Reported EPS“ / „EPS Estimate“) е от един доставчик — същата основа. Чиста функция.
    """
    b = eps_basis(reported, estimate)
    if b:
        return b
    if source == "Nasdaq" and isinstance(reported, (int, float)) and isinstance(estimate, (int, float)) and surprise_pct is None:
        return EPS_UNCONFIRMED
    return None


def eps_nasdaq(sym: str, session: str | None, fetch=None) -> dict:
    """
    27.11.2026 (уикенд пакет, т. 9): втори източник за EPS при отчета — календарът на Nasdaq за деня на сесията и следващия делничен (след затварянето / преди отварянето):
    {"date", "reported", "estimate", "surprise_pct", "source": "Nasdaq"}; иначе {"error"}. Реално 24.11: DKS $1.94 срещу $1.38 (+40.58%), ANF $3.82 срещу $3.15 (+21.27%) —
    Yahoo нямаше отчетен EPS. Мрежа само без fetch.
    """
    try:
        from src import econ_calendar
        d0 = dt.date.fromisoformat(str(session)[:10]) if session else dt.date.today()
        days = [d0, d0 + dt.timedelta(days=1 if d0.weekday() < 4 else 7 - d0.weekday())]
        for d in days:
            for r in (fetch or econ_calendar.fetch_earnings)(d) or []:
                if str(r.get("ticker")).upper() == sym.upper() and eps_num(r.get("eps")) is not None:
                    return {"date": d.isoformat(), "reported": eps_num(r.get("eps")), "estimate": eps_num(r.get("eps_forecast")),
                            "surprise_pct": None if eps_num(r.get("surprise")) is None else round(eps_num(r.get("surprise")), 1), "source": "Nasdaq"}
        return {"error": "Nasdaq няма отчетен EPS за тази дата"}
    except Exception as e:
        return {"error": f"Nasdaq: {type(e).__name__}"}


def eps_surprise(sym: str, session: str | None, yf_mod=None, rows: list[dict] | None = None, nasdaq_fn=None) -> dict:
    """
    EPS при отчета от Yahoo (get_earnings_dates): отчетът с дата в [session, session + 4 дни] (след затварянето е датата на сесията; сутрин — следващата) с отчетен EPS →
    {"date", "reported", "estimate", "surprise_pct"}; иначе {"error": причина}. rows — готовите редове (тестовете). Мрежа само без rows; провал → {"error"}.
    """
    try:
        if rows is None:
            import math
            yf_mod = yf_mod or yf
            df = yf_mod.Ticker(sym).get_earnings_dates(limit=8)
            rows = [{"date": str(ts), **{k: (None if isinstance(v, float) and math.isnan(v) else v) for k, v in r.items()}} for ts, r in df.iterrows()] if df is not None else []
        d0 = dt.date.fromisoformat(str(session)[:10]) if session else None
        for r in rows or []:
            d = dt.date.fromisoformat(str(r["date"])[:10])
            if r.get("Reported EPS") is not None and (d0 is None or d0 <= d <= d0 + dt.timedelta(days=4)):
                return {"date": d.isoformat(), "reported": float(r["Reported EPS"]), "estimate": None if r.get("EPS Estimate") is None else float(r["EPS Estimate"]),
                        "surprise_pct": None if r.get("Surprise(%)") is None else round(float(r["Surprise(%)"]), 1), "source": "Yahoo"}
        out = {"error": "Yahoo няма отчетен EPS за тази дата"}
    except Exception as e:
        out = {"error": f"Yahoo: {type(e).__name__}"}
    if rows is None or nasdaq_fn is not None:                              # 27.11.2026 (т. 9): втори източник — Nasdaq
        n = eps_nasdaq(sym, session, nasdaq_fn)
        if n.get("reported") is not None:
            return n
        out["error"] += f"; {n.get('error')}"
    return out


def earnings_line(s: dict | None) -> str:
    """„отчет: EPS $4.30 срещу очаквани $4.03 (изненада +6.7%)“; без числата — „отчет (8-K т. 2.02): изненадата в EPS не е налична (причина)“. Чиста функция."""
    s = s or {}
    if s.get("reported") is None:
        return f"отчет (8-K т. 2.02): изненадата в EPS не е налична ({s.get('error') or 'няма данни'})"
    est = f" срещу очаквани ${s['estimate']:.2f}" if s.get("estimate") is not None else ""
    basis = eps_note(s.get("reported"), s.get("estimate"), s.get("source"), s.get("surprise_pct"))     # 10.12.2026 (А1): и Nasdaq без сметната изненада
    sp = f" — {basis}" if basis else (f" (изненада {s['surprise_pct']:+.1f}%)" if s.get("surprise_pct") is not None else "")
    src = f", {s['source']}" if s.get("source") == "Nasdaq" else ""
    return f"отчет: EPS ${s['reported']:.2f}{est}{sp}" + (f" ({s['source']})" if src else "")


def neglect_label(ret63_pct, neglect) -> str | None:
    """
    11.11.2026 (т. 3): думата за ръста за 3 месеца — „сринала се, не забравена“ под config.QM_EP_CRASHED_RET63_PCT (−30%): спад от 50% не е „пренебрегване“, а срив,
    който пазарът помни (CRWV −55%, NBIS −48% на 11.11). Иначе „пренебрегнат“ / „не е пренебрегнат“; без данни → None. Чиста функция.
    """
    if ret63_pct is None:
        return None
    if ret63_pct < config.QM_EP_CRASHED_RET63_PCT:
        return "сринала се, не забравена"
    return "пренебрегнат" if neglect else "не е пренебрегнат"


def sources_note(row: dict) -> str | None:
    """04.11.2026 (С1): „8-K: не се провери (EDGAR: TimeoutError) · заглавия: не се провериха (…)“ за реда; всичко проверено → None. Чиста функция."""
    parts = ([f"8-K: не се провери ({row['filings_error']})"] if row.get("filings_error") else []) + \
            ([f"заглавия: не се провериха ({row['headlines_error']})"] if row.get("headlines_error") else [])
    return " · ".join(parts) or None

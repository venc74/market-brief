"""
Entry Timing (Секция [нова]) — screening и timing остават СТРИКТНО разделени.
Screening (screener.py + fundamental_screen + AI класификация в
apply_hard_rules) отговаря на "коя акция е добра"; този модул отговаря на
съвсем различен въпрос — "добър ли е точно СЕГА моментът да влезеш".

Концепции 1+2 (pivot + volume confirmation, 2% extension rule, виж
evaluate_pivot_volume/evaluate по-долу) са per-ticker — взимат ГОТОВИЯ Action
списък, добавят "entry_timing" под-обект на всеки кандидат, mirroring как
enrich.py добавя "options"/"earnings"/"short_view". Използват СЪЩЕСТВУВАЩИ
полета от screener.py, нула нови мрежови заявки.

Концепция 3 (distribution days market gate, виж evaluate_distribution_days
по-долу) е пазарно-глобален сигнал, НЕ per-ticker — SPY/QQQ дневен OHLCV,
отделна функция, извиквана отделно от evaluate() в main.py, показвана като
самостоятелен елемент близо до термометъра в dashboard-а, не badge на
Action картата.

И трите концепции НЕ променят classification, plan, или sizing — ако модулът
се счупи изцяло, screening-ът продължава напълно непокътнат (graceful
degradation, Секция 7).

ИЗРИЧНО НЕ в този модул (за по-късна разработка): follow-through day логика,
"3 дни над 21-EMA" филтър, undercut & rally (U&R) сетъп, staggered/pyramid
entry.
"""
from __future__ import annotations
import yfinance as yf

import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
import config
from src import net_utils
from src import sessions as _sessions


def evaluate_pivot_volume(candidate: dict) -> dict | None:
    """
    Концепции 1+2 за ЕДИН кандидат. Чете pct_from_pivot/volume_ratio/
    breakout_volume — всичките вече на candidate dict-а от screener.py,
    нищо ново не се смята тук освен verdict/note интерпретацията.

    Zone логика:
      pct < 0                              → все още НЕ е пробил pivot-а
      0 <= pct <= ENTRY_TIMING_EXTENDED_PCT → идеална входна зона
      pct > ENTRY_TIMING_EXTENDED_PCT       → extended (screener.py вече
                                               гарантира pct <= 5.0 — по-широк
                                               праг от него, никога >5%)
    Комбинирано с breakout_volume (bool, вече >= config.BREAKOUT_VOLUME_MULT
    от screener.py) за финалния verdict в {"good", "caution", "wait"}.

    FIX 2026-10-02 (пакет 1, т.1): pivot вече е най-високият High на базата БЕЗ
    последните N бара, затова pct_from_pivot може да е положителен и "good" е
    достижим (преди: 14 "wait", 0 "good" от 97 — close <= pivot винаги). Над
    pivot × (1 + BUYABLE_ZONE_MAX_PCT%) кандидатът е extended и в screener-а се
    пази само за Watchlist (виж setup_rules.classify_setup).

    Връща None ако pct_from_pivot липсва (graceful — candidate идва от
    нестандартен път, напр. тест данни без пълно enrich).
    """
    pct = candidate.get("pct_from_pivot")
    if pct is None:
        return None
    vol_confirmed = bool(candidate.get("breakout_volume"))
    vol_ratio = candidate.get("volume_ratio")
    vol_txt = f"{vol_ratio:.1f}x" if isinstance(vol_ratio, (int, float)) else "?"

    if pct < 0:
        verdict = "wait"
        note = f"Все още {abs(pct):.1f}% под pivot — не е пробил още, изчакай реален пробив."
    elif pct <= config.ENTRY_TIMING_EXTENDED_PCT:
        if vol_confirmed:
            verdict = "good"
            note = f"Pivot пробив ({pct:+.1f}%) с обем потвърждение ({vol_txt} среден) — добър timing."
        else:
            verdict = "caution"
            note = f"Близо до pivot ({pct:+.1f}%), но БЕЗ обем потвърждение ({vol_txt} среден) — сигналът е слаб."
    else:
        if vol_confirmed:
            verdict = "caution"
            note = f"Extended {pct:+.1f}% над pivot (обемът е добър, {vol_txt}) — обмисли изчакване на pullback."
        else:
            verdict = "wait"
            note = f"Extended {pct:+.1f}% над pivot И без обем потвърждение ({vol_txt}) — изчакай pullback."

    return {
        "verdict": verdict,
        "extended": pct > config.ENTRY_TIMING_EXTENDED_PCT,
        "volume_confirmed": vol_confirmed,
        "pct_from_pivot": pct,
        "note": note,
    }


def evaluate(action_candidates: list[dict]) -> list[dict]:
    """
    Мутира и връща СЪЩИЯ Action списък, добавяйки "entry_timing" под-обект
    на всеки кандидат — same паттърн като enrich() (обогатява съществуващи
    dict-ове, не създава паралелна структура).

    Graceful (Секция 7): неуспешна оценка на конкретен тикър →
    c["entry_timing"] = None, print диагностика, останалите кандидати и
    целият pipeline продължават непокътнати.
    """
    for c in action_candidates:
        try:
            c["entry_timing"] = evaluate_pivot_volume(c)
        except Exception as e:
            print(f"[entry_timing] {c.get('ticker')}: {e}")
            c["entry_timing"] = None
    return action_candidates


# втори преглед (10.10.2026): честен етикет на картата (подсказка) — какво е и какво НЕ е спрямо дефиницията на IBD
METHODOLOGY_NOTE = (f"Подобно на distribution days на IBD: сесия с close надолу с поне {config.DISTRIBUTION_DAYS_MIN_DECLINE_PCT:g}% при обем над предходния, "
                    f"за последните {config.DISTRIBUTION_DAYS_LOOKBACK} сесии, max(SPY, QQQ). Разлики: обемът е на ETF-ите SPY/QQQ, не на индексите; "
                    "няма правилото на IBD за изтриване, когато индексът се качи с 5% над деня на разпределение.")


LAST_BAR: dict[str, str] = {}             # 16.10.2026: последната дата на бара на SPY/QQQ в последното броене (денят на блока — В2в)
LAST_STATUS: dict = {}                    # 16.10.2026 (В8): ok / partial / failed + кой индекс липсва


def _count_distribution_days(sym: str, lookback: int) -> int | None:
    """
    Тегли дневен OHLCV за sym (lookback + буфер дни, за да има "предходен ден"
    контекст за първата сесия в прозореца) през net_utils.fetch_with_timeout()
    (Секция timeout guard, точка от 02.08.2026 review-то). ПОДОБНО на IBD/O'Neil
    (втори преглед, 10.10.2026 — честен етикет): БЕЗ правилото за изтриване при
    +5% над деня на разпределение и с обема на ETF-ите SPY/QQQ, не на индексите.
    Дефиниция: close надолу с поне config.DISTRIBUTION_DAYS_MIN_DECLINE_PCT
    спрямо предходния close, И обем над предходния обем — виж config.py
    коментара защо магнитуден праг, не просто close<prev.

    Graceful: провал на fetch/недостатъчна история → None (не 0 — 0 би
    означавало "проверено, нула distribution days", различно от "не успяхме
    да проверим").
    """
    hist = net_utils.fetch_with_timeout(
        lambda: _sessions.cut_today(yf.Ticker(sym).history(period=f"{lookback + 15}d")))      # 20.10.2026: без частичния днешен бар
    from src import bar_assembly as _ba
    hist = _ba.patch(hist, sym)                                                  # 17.12.2026 (А5): + сглобеният от 5-мин. бар (обемът — на основата на 5-мин.)
    if hist is not None and hist.attrs.get("assembled"):
        LAST_ASSEMBLED[sym] = list(hist.attrs["assembled"])
    if hist is None or hist.empty or len(hist) < lookback + 1:
        return None
    LAST_BAR[sym] = hist.index[-1].date().isoformat()
    hist = pad_sessions(hist, EXPECTED_SESSION)                                 # 23.12.2026 (А2): липсващата сесия — в прозореца като „не е проверена“
    close, volume = hist["Close"], hist["Volume"]
    pct_chg = close.pct_change() * 100
    is_dd = (pct_chg <= -config.DISTRIBUTION_DAYS_MIN_DECLINE_PCT) & (volume > volume.shift(1))
    try:
        LAST_DD[sym] = dd_window(close, volume, lookback, missed=MISSED_SESSIONS,     # 10.12.2026 (пакет 10.12, В2): кои дни влязоха / излязоха; 17.12 (А6): и пропуснатите
                                 divs=hist["Dividends"] if "Dividends" in hist.columns else None,      # 22.12.2026 (Е2): ex-дивидент — етикет
                                 known=KNOWN_DD.get(sym))                                              # 24.12.2026 (gap-2412, т. 2): присъдата от нашия запис
        from src import day_fill as _df
        rec = sorted(d for d in (KNOWN_DD.get(sym) or {}) if _df.filled_from_record(d, sym)) or \
              sorted(d for d in _df.GSTATS if _df.filled_from_record(d, sym))
        if rec:
            LAST_DD[sym]["from_record"] = {"days": rec, "label": _df.record_label(rec[0])}
        return int(LAST_DD[sym]["count"])
    except Exception:
        LAST_DD.pop(sym, None)
    return int(is_dd.iloc[-lookback:].sum())


LAST_DD: dict[str, dict] = {}


LAST_ASSEMBLED: dict[str, list[str]] = {}     # 17.12.2026 (А5): {sym: [дати]} — сглобените от 5-мин. бари в distribution days
KNOWN_DD: dict = {}                   # 24.12.2026 (gap-2412, т. 2): {тикър: {ден: {"pct", "vol_up", "dd", "from"}}} — присъдата от брифа, проверил деня на дупката (main я задава)
MISSED_SESSIONS: list[str] = []       # 17.12.2026 (пакет 17.12, А6): сесиите, които предишният бриф нямаше (застоял бар) — main ги задава (bar_freshness.missed_sessions)
EXPECTED_SESSION: str | None = None   # 23.12.2026 (пакет 23.12, А2): очакваната сесия (bar_freshness) — main я задава; без бар за нея → ред „не е проверена“


def pad_sessions(hist, expected: str | None):
    """
    23.12.2026 (А2): сесиите след последния бар до очакваната (включително) — празни редове. Денят без цена не е „не е distribution day“, а „не е проверен“; прозорецът от
    25 сесии пак се мести (23.12: 16.11 излиза от прозореца, а 22.12 е без цена — броят е 7 или 8). Без expected / нищо липсващо → hist. Чиста функция.
    """
    try:
        if hist is None or hist.empty:
            return hist
        import pandas as pd
        idx = pd.DatetimeIndex(hist.index)
        have = [x.date() for x in (idx.tz_localize(None) if idx.tz is not None else idx)]
        last = have[-1]
        add, d = [], _sessions.next_session(last)
        while expected and d.isoformat() <= expected:
            add.append(d)
            d = _sessions.next_session(d)
        # 23.12.2026 вечерта (gap-2312): и липсващите сесии В СРЕДАТА (Yahoo: 21.12 → 23.12 без 22.12) — празен ред, т.е. денят и следващият — „не е проверен“,
        # а не промяната за 23.12 спрямо 21.12 (две сесии)
        hs, d = set(have), _sessions.next_session(have[0])
        while d < last:
            if d not in hs:
                add.append(d)
            d = _sessions.next_session(d)
        if not add:
            return hist
        ts = [pd.Timestamp(x).tz_localize(idx.tz) if idx.tz is not None else pd.Timestamp(x) for x in add]
        out = pd.concat([hist, pd.DataFrame(index=pd.DatetimeIndex(ts), columns=hist.columns, dtype=float)]).sort_index()
        out.attrs.update(hist.attrs)
        return out
    except Exception as e:
        print(f"[entry_timing] липсващите сесии не се добавиха: {type(e).__name__}: {e}")
        return hist


def dd_window(close, volume, lookback: int, missed: list | None = None, divs=None, known: dict | None = None) -> dict:
    """
    10.12.2026 (пакет 10.12, В2): distribution days в прозореца и промяната с последната сесия — {"count", "dates", "last": {"date", "pct", "vol_up", "dd"}, "dropped": дата | None}.
    04.12: SPY −1.50% при обем 54.1 млн. > 36.8 млн. — distribution day, но същия ден 29.10 (също такъв) излезе от 25-те сесии → броят остана 9. Чиста функция.
    24.12.2026 (gap-2412, т. 2): known — {ден: {"pct", "vol_up", "dd"}} — присъдата от брифа, проверил деня (дупка, попълнена от нашия запис без обема); и денят с цена
    днес и вчера, но без обем, е проверен, когато цената сама решава: над −DISTRIBUTION_DAYS_MIN_DECLINE_PCT не е distribution day при какъвто и да е обем.
    """
    pct = close.pct_change(fill_method=None) * 100
    up = volume > volume.shift(1)
    dd = (pct <= -config.DISTRIBUTION_DAYS_MIN_DECLINE_PCT) & up
    chk = close.notna() & close.shift(1).notna() & volume.notna() & volume.shift(1).notna()      # 23.12.2026 (А2): без цена или обем (днес / вчера) — „не е проверен“
    chk = chk | (close.notna() & close.shift(1).notna() & (pct > -config.DISTRIBUTION_DAYS_MIN_DECLINE_PCT))     # gap-2412 (т. 2): цената решава и без обема
    d0 = lambda ts: ts.date().isoformat() if hasattr(ts, "date") else str(ts)[:10]
    for i, ts in enumerate(close.index):
        v = (known or {}).get(d0(ts))
        if v and close.notna().iloc[i]:
            chk.iloc[i], dd.iloc[i] = True, bool(v.get("dd"))
            up.iloc[i] = bool(v.get("vol_up")) if v.get("vol_up") is not None else up.iloc[i]
            if v.get("pct") is not None:
                pct.iloc[i] = float(v["pct"])
    win = dd.iloc[-lookback:]
    d = lambda ts: ts.date().isoformat() if hasattr(ts, "date") else str(ts)[:10]
    out_ts = dd.index[-lookback - 1] if len(dd) > lookback else None
    last = ({"date": d(dd.index[-1]), "pct": round(float(pct.iloc[-1]), 2), "vol_up": bool(up.iloc[-1]), "dd": bool(dd.iloc[-1])} if bool(chk.iloc[-1]) else
            {"date": d(dd.index[-1]), "pct": None, "vol_up": None, "dd": False, "unchecked": True})
    out = {"count": int(win.sum()), "dates": [d(x) for x in win[win].index], "last": last,
           "dropped": d(out_ts) if out_ts is not None and bool(dd.loc[out_ts]) else None,
           "unchecked": [d(x) for x, ok in chk.iloc[-lookback:].items() if not ok]}
    # 22.12.2026 (пакет 22.12, Е2): distribution days остават по коригираната цена — дивидентът (SPY ~0.3% на всеки трети петък от тримесечието, при падежа
    # с висок обем) не е разпродажба; в ден на дивидент процентът е „с дивидента“, а не движението по цената от останалата страница
    try:
        if divs is not None and float(divs.iloc[-1] or 0) > 0:
            out["last"]["div"] = True
    except Exception:
        pass
    # 17.12.2026 (пакет 17.12, А6): пропуснатите сесии (17.12: 15.12 — брифът от 16.12 нямаше бара) — и техният +1 / −1; без тях 9/9 на 17.12 нямаше ред кой ден го добави
    ms = [i for i, x in enumerate(dd.index) if d(x) in set(missed or ())]
    if ms:
        out["missed"] = [{"date": d(dd.index[i]), "pct": round(float(pct.iloc[i]), 2), "vol_up": bool(up.iloc[i]), "dd": bool(dd.iloc[i]), **({"unchecked": True} if not bool(chk.iloc[i]) else {}),
                          "dropped": (d(dd.index[i - lookback]) if i - lookback >= 0 and bool(dd.iloc[i - lookback]) else None)} for i in ms]
    return out


def dd_change_text(changes: dict) -> str:
    """
    10.12.2026 (В2): какво се промени с последната сесия — „04.12: +1 (−1.50% при по-висок обем) и −1 (29.10 излезе от 25-те сесии) — броят не се мени“. SPY и QQQ с еднакви
    дати — веднъж („SPY и QQQ“). Без промяна и без спад ≥ прага → "". Чиста функция.
    """
    _dm = lambda iso: f"{iso[8:10]}.{iso[5:7]}"
    lines = {}
    for sym, w in (changes or {}).items():
        if not w or not w.get("last"):
            continue
        last, gone = w["last"], w.get("dropped")
        bits = []
        dv = " с дивидента (ex-дивидент)" if last.get("div") else ""          # 22.12.2026 (Е2)
        if last.get("unchecked"):                                               # 23.12.2026 (А2): без цена или обем — не е „не е distribution day“
            from src import day_fill as _df
            bits.append(f"не е проверен ({_df.unchecked(last['date']) or 'Yahoo — без цена или обем за деня'})")     # gap-2312: и денят след дупка в средата
        elif last["dd"]:
            bits.append(f"+1 ({last['pct']:+.2f}%{dv} при по-висок обем)")
        elif last["pct"] <= -config.DISTRIBUTION_DAYS_MIN_DECLINE_PCT:
            bits.append(f"{last['pct']:+.2f}%{dv}, но обемът е под предходния — не е distribution day")
        if gone:
            bits.append(f"−1 ({_dm(gone)} излезе от {config.DISTRIBUTION_DAYS_LOOKBACK}-те сесии)")
        pre = ""
        for m in w.get("missed") or []:                                        # 17.12.2026 (А6): пропуснатата сесия — преди последната
            mb = (["не е проверена (без цена или обем)"] if m.get("unchecked") else [f"+1 ({m['pct']:+.2f}% при по-висок обем)"] if m["dd"] else
                  [f"{m['pct']:+.2f}%, но обемът е под предходния — не е distribution day"] if m["pct"] <= -config.DISTRIBUTION_DAYS_MIN_DECLINE_PCT else ["няма distribution day"])
            if m.get("dropped"):
                mb.append(f"−1 ({_dm(m['dropped'])} излезе от {config.DISTRIBUTION_DAYS_LOOKBACK}-те сесии)")
            pre += f"{_dm(m['date'])} (пропусната сесия — брифът след нея нямаше бара): " + " и ".join(mb) + "; "
        if not bits and not pre:
            continue
        if not bits:
            bits.append("без промяна")
        net = int(bool(last["dd"])) - int(bool(gone))
        txt = pre + f"{_dm(last['date'])}: " + " и ".join(bits) + (" — броят не се мени" if last["dd"] and gone else "")
        lines.setdefault((txt, net), []).append(sym)
    return " · ".join(f"{' и '.join(syms)} {txt}" for (txt, _), syms in lines.items())


def distribution_series(spy_hist, qqq_hist) -> list[dict]:
    """
    Дневният статус на distribution days към ВСЯКА сесия (08.10.2026, начално състояние на блока от историята): за всяка дата 25-сесийният брой (config.DISTRIBUTION_DAYS_LOOKBACK) на SPY
    и QQQ по същата дефиниция като _count_distribution_days (close надолу с поне DISTRIBUTION_DAYS_MIN_DECLINE_PCT и обем над предходния), статус по max(SPY, QQQ) — червен ≥
    DISTRIBUTION_DAYS_RED, жълт ≥ DISTRIBUTION_DAYS_YELLOW. Чиста функция върху два DataFrame с Close/Volume; общите дати, нужен е пълен прозорец и за двата. [{date, spy_count, qqq_count, count, status}].
    """
    import pandas as pd

    def counts(h):
        c, v = h["Close"], h["Volume"]
        dd = ((c.pct_change() * 100) <= -config.DISTRIBUTION_DAYS_MIN_DECLINE_PCT) & (v > v.shift(1))
        return dd.rolling(config.DISTRIBUTION_DAYS_LOOKBACK).sum()
    both = pd.concat({"spy": counts(spy_hist), "qqq": counts(qqq_hist)}, axis=1).dropna()
    out = []
    for ts, row in both.iterrows():
        gate = int(max(row["spy"], row["qqq"]))
        status = "red" if gate >= config.DISTRIBUTION_DAYS_RED else ("yellow" if gate >= config.DISTRIBUTION_DAYS_YELLOW else "green")
        out.append({"date": ts.date().isoformat(), "spy_count": int(row["spy"]), "qqq_count": int(row["qqq"]), "count": gate, "status": status})
    return out


def distribution_history(n_sessions: int, fetch=None) -> list[dict]:
    """
    Статусите на последните n_sessions сесии ПРЕДИ последната (последната е днешната — смята се от evaluate_distribution_days и се прилага от самия блок). Мрежата е един fetch на SPY и QQQ
    (~150 календарни дни = пълният прозорец + n сесии); провал → [] (началното състояние остава празно, както преди). `fetch(sym)` е за тестове.
    """
    fetch = fetch or (lambda sym: net_utils.fetch_with_timeout(lambda: _sessions.cut_today(yf.Ticker(sym).history(period="150d"))))
    try:
        spy, qqq = fetch("SPY"), fetch("QQQ")
        if spy is None or qqq is None or spy.empty or qqq.empty:
            return []
        return distribution_series(spy, qqq)[:-1][-n_sessions:]
    except Exception as e:
        print(f"[entry_timing] историята на distribution days не се зареди: {type(e).__name__}: {e}")
        return []


def evaluate_distribution_days() -> dict | None:
    """
    Концепция 3: distribution days market gate. Пазарно-глобален сигнал
    (SPY + QQQ), НЕ per-ticker — показва се отделно близо до термометъра в
    dashboard-а, не badge на Action картата (за разлика от концепции 1+2).

    Калибрация (02.08.2026 review, проверено на 3г реална SPY история):
    класическите O'Neil прагове ("3-4 = внимание", "5+ = сериозен риск") НЕ
    пасват — медианата в 25-дневен rolling прозорец вече е 5 (модерните
    пазари имат структурно по-висока базова честота на "down+higher-vol" дни,
    отколкото когато O'Neil е калибрирал правилото десетилетия по-рано) —
    "5+" би флагвало "риск" ~50% от времето, безполезен сигнал. Прагове тук
    (config.DISTRIBUTION_DAYS_YELLOW/RED) са на 70-ти/95-ти персентил от
    реалната история (7/9), не текстовите O'Neil числа. Forward 10-дневен
    SPY return корелация с broя е практически нулева (0.011) — метриката НЕ
    предсказва посока — но std на forward return расте отчетливо с broя
    (1.96→2.37→3.20→5.12 по bucket) — предсказва НЕСИГУРНОСТ/риск, точно
    каквото Entry Timing (кога е добър момент за нов вход) търси.

    Gate статусът използва max(SPY, QQQ) — CANSLIM кандидатите тук са
    growth-нагласени, QQQ distress е поне толкова релевантен, колкото SPY.

    Graceful: провал на fetch за ДВАТА индекса → None (dashboard-ът скрива
    целия елемент). Провал само на единия → продължава с наличния.
    """
    LAST_BAR.clear(); LAST_STATUS.clear(); LAST_DD.clear(); LAST_ASSEMBLED.clear()
    spy_count, qqq_count = None, None
    errors = {}
    for sym in ("SPY", "QQQ"):
        try:
            n = _count_distribution_days(sym, config.DISTRIBUTION_DAYS_LOOKBACK)
        except Exception as e:                    # 16.10.2026 (В8): провал на единия не сваля другия
            n, errors[sym] = None, f"{type(e).__name__}: {e}"
        if sym == "SPY":
            spy_count = n
        else:
            qqq_count = n
    missing = [s for s, n in (("SPY", spy_count), ("QQQ", qqq_count)) if n is None]
    LAST_STATUS.update(ok=not missing, status="ok" if not missing else ("failed" if len(missing) == 2 else "partial"), missing=missing, errors=errors)
    if spy_count is None and qqq_count is None:
        print(f"[entry_timing] ⚠ distribution days: нито SPY, нито QQQ не се изтеглиха ({errors or 'празна история'})")
        return None
    if missing:
        print(f"[entry_timing] ⚠ distribution days: {missing[0]} не се изтегли — броенето е само по {'QQQ' if missing[0] == 'SPY' else 'SPY'}")

    gate_count = max(c for c in (spy_count, qqq_count) if c is not None)
    if gate_count >= config.DISTRIBUTION_DAYS_RED:
        status = "red"
    elif gate_count >= config.DISTRIBUTION_DAYS_YELLOW:
        status = "yellow"
    else:
        status = "green"

    parts = []
    if spy_count is not None:
        parts.append(f"SPY {spy_count}")
    if qqq_count is not None:
        parts.append(f"QQQ {qqq_count}")
    label = (f"{' / '.join(parts)} (последни "
            f"{config.DISTRIBUTION_DAYS_LOOKBACK} сесии)")

    if missing:
        label += f" · {missing[0]} не се изтегли днес — само по {'QQQ' if missing[0] == 'SPY' else 'SPY'}"
    unc = {s: list((LAST_DD.get(s) or {}).get("unchecked") or []) for s in ("SPY", "QQQ") if (LAST_DD.get(s) or {}).get("unchecked")}
    from src import day_fill as _df
    if unc:                                                                      # 23.12.2026 (А2): „SPY 7 или 8“ — денят без цена не е броен като чист
        rng = lambda c, n: f"{c} или {c + n}" if n == 1 else f"от {c} до {c + n}"
        label = " / ".join(f"{s} {rng(c, len(unc.get(s) or [])) if unc.get(s) else c}" for s, c in (("SPY", spy_count), ("QQQ", qqq_count)) if c is not None) \
            + f" (последни {config.DISTRIBUTION_DAYS_LOOKBACK} сесии) · не е проверен: " + ", ".join(sorted({x[8:10] + "." + x[5:7] for v in unc.values() for x in v})) \
            + " (" + "; ".join(sorted({(_df.unchecked(x) or "").split(" — ")[0] or "Yahoo — без цена или обем" for v in unc.values() for x in v})) + ")" \
            + label.split(" сесии)", 1)[1]                                      # gap-2312: дупката в средата — „Yahoo няма дневния бар за 22.12“
    if LAST_ASSEMBLED:                                                           # 17.12.2026 (А5)
        days = sorted({d for v in LAST_ASSEMBLED.values() for d in v})
        label += (f" · {' и '.join(sorted(LAST_ASSEMBLED))}: бар {', '.join(d[8:10] + '.' + d[5:7] for d in days)} — сглобен от 5-мин. "
                  f"(обемът — 5-мин. срещу 5-мин. на предишната сесия)")
    fr = {s: LAST_DD[s]["from_record"] for s in ("SPY", "QQQ") if (LAST_DD.get(s) or {}).get("from_record")}
    if fr:                                                                       # 24.12.2026 (gap-2412, т. 1–2): денят на дупката — от нашия запис (Yahoo вече го няма)
        days = sorted({d for v in fr.values() for d in v["days"]})
        label += (f" · {', '.join(d[8:10] + '.' + d[5:7] for d in days)} ({' и '.join(sorted(fr))}) — от {next(iter(fr.values()))['label']}: Yahoo вече няма деня")
    changes = {s: LAST_DD[s] for s in ("SPY", "QQQ") if s in LAST_DD}                 # 10.12.2026 (В2): +1 / −1 с последната сесия
    change_text = dd_change_text(changes)
    out = {"count": gate_count, "spy_count": spy_count, "qqq_count": qqq_count, "changes": changes, "change_text": change_text,
           "status": status, "label": label, "methodology_note": METHODOLOGY_NOTE,
           "as_of": LAST_BAR.get("SPY") or LAST_BAR.get("QQQ"), "fetch_status": LAST_STATUS["status"], "missing": missing}
    if fr:
        out["from_record"] = {s: v for s, v in fr.items()}
    if unc:                                                                      # 23.12.2026 (А2): непроверените дни — статусът е по проверените, горната граница — отделно
        out.update(unchecked=sorted({x for v in unc.values() for x in v}), unchecked_n={s: len(v) for s, v in unc.items()},
                   count_max=max((c or 0) + len(unc.get(s) or []) for s, c in (("SPY", spy_count), ("QQQ", qqq_count)) if c is not None))
    return out


if __name__ == "__main__":
    import json
    mock = [
        {"ticker": "GOOD", "pct_from_pivot": 1.2, "volume_ratio": 1.8, "breakout_volume": True},
        {"ticker": "THIN_VOL", "pct_from_pivot": 0.5, "volume_ratio": 0.9, "breakout_volume": False},
        {"ticker": "EXTENDED", "pct_from_pivot": 3.8, "volume_ratio": 1.9, "breakout_volume": True},
        {"ticker": "NOT_YET", "pct_from_pivot": -2.1, "volume_ratio": 1.1, "breakout_volume": False},
    ]
    print(json.dumps(evaluate(mock), indent=2, ensure_ascii=False, default=str))
    print(json.dumps(evaluate_distribution_days(), indent=2, ensure_ascii=False, default=str))

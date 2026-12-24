"""
Предпазител за ЗАСТОЯЛ дневен бар (16.10.2026, решение на Венци след измерването от 15.10).

Измерено (РЕАЛНИ брифове 24.07–15.10, 60 брифа; затварянията сверени с Yahoo на 15.10): в 6 брифа (29.07, 04.08, 18.08, 19.08, 04.09, 23.09) барът в 07:30 беше от ПРЕДИШНАТА сесия.
  • скрийнърът и картите — цената на картата е затварянето от D−2 (29.07: 10 от 10 карти, 04.08: 5/5, 18.08: 9/10, 19.08: 4/10 — частично, SPY беше пресен, 04.09: 4/4, 23.09: 3/4), без нито едно
    предупреждение;
  • термометърът — SPY тренд скрит в 5 от 6 дни (собствената му проверка за давност работи), т.е. видимите индикатори намаляват;
  • distribution days — на 19.08, 04.09 и 23.09 броят съвпада с бара от D−1 (отделно теглене); на 29.07 и 04.08 модулът още не е бил включен;
  • книгите — в тези 6 дни няма нито една Action карта и нито един запис; резолюцията изостава с ден и се наваксва на следващия run.
Фон на обикновен ден (15.10): 2 от 519 тикъра със стар последен бар (EA — делистната, WBD).

  • expected_session(today) — последната NYSE сесия преди деня на брифа (брифът е преди отварянето);
  • last_bar_dates(tickers, fetch) — последната дата с Close за всеки тикър (един yf.download, period 10d); fetch(tickers) → DataFrame във формата на yf.download (тестовете го подменят);
  • probe(today, fetch) — SPY + config.BAR_FRESHNESS_PROBE: пресни ли са (SPY задължително, кошницата ≥ BAR_FRESHNESS_MIN_SHARE);
  • second_request(today, fetch2) / probe_both(today, fetch, fetch2) — 23.12.2026 (пакет 23.12, А5): обичайната заявка (period=10d) връщаше за 22.12 ред с обем и без Close
    (916 от 917), а отделна заявка САМО за деня (start / end) — пълния бар (915 от 917). Затова при застоял резултат — веднага втората заявка, ПРЕДИ изчакването;
    намерила деня → ok (second: True) и main.run попълва редовете от нея (src/day_fill.py);
  • wait_for_fresh(today, fetch, sleep, clock, fetch2) — нов опит на BAR_FRESHNESS_RETRY_SEC до BAR_FRESHNESS_MAX_WAIT_SEC; резултатът е в LAST_DIAG;
  • universe(last_dates, card_tickers, today) — след скрийнъра: колко от универса са със стар бар и кои карти са засегнати (LAST_DIAG["universe"]);
  • message(diag) — текстът за здравната проверка (един банер: "Здравна проверка: дневните данни са от ДД.ММ (Yahoo не е обновил) …") или None.
Graceful: провал на тегленето → не чака безкрайно и не вдига; без резултат → без банер от този модул (провалът на Yahoo има свои банери).
"""
from __future__ import annotations

import collections
import datetime as dt
import time

import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
import config
from src.setup_rules import is_session
from src import sessions as _sessions

LAST_DIAG: dict = {}
_MAX_ERRORS = 3


def _dm(iso: str | None) -> str:
    return f"{iso[8:10]}.{iso[5:7]}" if iso else "?"


def expected_session(today) -> str:
    """Последната NYSE сесия преди деня на брифа (src/sessions.prev_session)."""
    return _sessions.prev_session(today).isoformat()


def _download(tickers):
    import yfinance as yf
    return yf.download(list(tickers), period="10d", progress=False, auto_adjust=config.SCREENER_AUTO_ADJUST, group_by="ticker", threads=True)


def last_bar_dates(tickers, fetch=None) -> dict[str, str | None]:
    """{тикър: последната дата с Close (ISO) или None}. Ред с NaN Close не се брои (23.09: частичен бар с High/Low и без Close)."""
    from src.screener import _frame_for
    tickers = list(dict.fromkeys(tickers))
    data = (fetch or _download)(tickers)
    out: dict[str, str | None] = {}
    for t in tickers:
        try:
            s = _frame_for(data, t, len(tickers))["Close"].dropna()
            out[t] = s.index[-1].date().isoformat() if len(s) else None
        except Exception:
            out[t] = None
    return out


def probe(today, fetch=None) -> dict:
    exp = expected_session(today)
    basket = list(dict.fromkeys(("SPY",) + tuple(config.BAR_FRESHNESS_PROBE)))
    dates = last_bar_dates(basket, fetch)
    fresh = [t for t, d in dates.items() if d and d >= exp]
    spy = dates.get("SPY")
    stale_dates = [d for t, d in dates.items() if d and d < exp]
    ok = bool(spy and spy >= exp) and len(fresh) >= config.BAR_FRESHNESS_MIN_SHARE * len(basket)
    data_from = spy if (spy and spy < exp) else (collections.Counter(stale_dates).most_common(1)[0][0] if stale_dates else None)
    return {"ok": ok, "expected": exp, "spy_last": spy, "basket_n": len(basket), "basket_fresh": len(fresh),
            "stale": sorted(t for t in basket if t not in fresh), "data_from": data_from}


def second_request(today, fetch2=None) -> dict:
    """
    23.12.2026 (А5): отделна заявка само за очаквания ден (start = денят, end = следващият) за SPY + кошницата → същият формат като probe(). fetch2(tickers, start, end) — за
    тестовете. Провал → вдига (probe_both го хваща).
    """
    exp = expected_session(today)
    nxt = (dt.date.fromisoformat(exp) + dt.timedelta(days=1)).isoformat()
    if fetch2 is None:
        import yfinance as yf
        fetch2 = lambda ts, a, b: yf.download(list(ts), start=a, end=b, progress=False, auto_adjust=config.SCREENER_AUTO_ADJUST, group_by="ticker", threads=True)
    return probe(today, lambda ts: fetch2(ts, exp, nxt))


def probe_both(today, fetch=None, fetch2=None) -> dict:
    """
    probe() и, ако денят липсва (или е без цена), веднага second_request() — преди изчакването (А5). Намерен във втората → {**втората, ok: True, second: True,
    first: {spy_last, basket_fresh, data_from}}; иначе — първата с "second_tried" (колко от кошницата имаше втората). Тестове с fetch и без fetch2 — без втора заявка (както до 23.12).
    """
    p = probe(today, fetch)
    if p.get("ok") or (fetch is not None and fetch2 is None) or not config.BAR_SECOND_REQUEST:
        return p
    try:
        s = second_request(today, fetch2)
    except Exception as e:
        print(f"[bars] втората заявка за {_dm(p['expected'])}: {type(e).__name__}: {e}")
        return {**p, "second_tried": {"error": type(e).__name__}}
    if s.get("ok"):
        print(f"[bars] обичайната заявка няма цена за {_dm(p['expected'])} (SPY: {_dm(p.get('spy_last'))}); отделната заявка само за деня я има — {s['basket_fresh']}/{s['basket_n']}")
        return {**s, "ok": True, "second": True, "first": {"spy_last": p.get("spy_last"), "basket_fresh": p.get("basket_fresh"), "data_from": p.get("data_from")}}
    return {**p, "second_tried": {"basket_fresh": s.get("basket_fresh"), "spy_last": s.get("spy_last")}}


def _download_gap(tickers):
    import yfinance as yf
    return yf.download(list(tickers), period=config.BAR_GAP_PERIOD, progress=False, auto_adjust=config.SCREENER_AUTO_ADJUST, group_by="ticker", threads=True)


def gap_check(today, fetch=None, fetch2=None, n: int | None = None, record=None) -> dict:
    """
    23.12.2026 вечерта (gap-2312): липсващите сесии В СРЕДАТА — последните n (config.BAR_GAP_SESSIONS) сесии на NYSE преди очакваната (празниците не са сесии; самата
    очаквана — wait_for_fresh). Ден без Close за SPY или за повече от (1 − BAR_FRESHNESS_MIN_SHARE) от кошницата = дупка; за всяка — отделна заявка само за деня
    (fetch2(тикъри, ден, следващ ден)), намерен (SPY + дела) → "fill". fetch(тикъри) — във формата на yf.download (period); тестовете подменят и двете.
    → {"checked", "from", "to", "gaps": [{"day", "spy", "have", "n", "fill", "second_have" | "second_error"}]}; провал на първата заявка → {"error"} (без дупки).
    Реално (23.12, 20:46 Берлин): period=3mo — 21.12 → 23.12 (22.12 липсва за SPY, QQQ, AAPL); start=22.12 / end=23.12 — празно.
    24.12.2026 (gap-2412, т. 1): за всяка дупка — ПЪРВО нашият запис (record(ден) → bar_record.load; тестовете го подменят): g["record"] = {"label", "spy", "have", "n",
    "tickers"}; записът с SPY и дела от кошницата → "fill" (източник "record"). Отделната заявка към Yahoo се пуска и тогава — за тикърите извън записа.
    """
    from src.screener import _frame_for
    exp = expected_session(today)
    n = n or config.BAR_GAP_SESSIONS
    days, d = [], dt.date.fromisoformat(exp)
    for _ in range(n):
        d = _sessions.prev_session(d)
        days.append(d.isoformat())
    days.sort()
    basket = list(dict.fromkeys(("SPY",) + tuple(config.BAR_FRESHNESS_PROBE)))

    def have_dates(data, day=None):
        out = {}
        for t in basket:
            try:
                c = _frame_for(data, t, len(basket))["Close"].dropna()
                out[t] = {x.date().isoformat() for x in c.index}
            except Exception:
                out[t] = set()
        return out
    try:
        have = have_dates((fetch or _download_gap)(basket))
    except Exception as e:
        print(f"[bars] проверката за дупки в историята — пропусната: {type(e).__name__}: {e}")
        return {"checked": 0, "error": f"{type(e).__name__}: {e}", "gaps": []}
    first = min((min(v) for v in have.values() if v), default=None)
    gaps = []
    for day in days:
        if not first or day < first:
            continue
        k = sum(1 for t in basket if day in have[t])
        spy = day in have.get("SPY", set())
        if spy and k >= config.BAR_FRESHNESS_MIN_SHARE * len(basket):
            continue
        g = {"day": day, "spy": spy, "have": k, "n": len(basket), "fill": False}
        if config.BAR_RECORD:                                                    # gap-2412 (т. 1): първо нашият запис на проверените дни
            try:
                from src import bar_record
                rec = (record or bar_record.load)(day)
                if rec:
                    kr = sum(1 for t in basket if bar_record.has(rec, t))
                    names = sorted({x for m in ("any", "adj", "raw", "raw_pct") for x in (rec.get(m) or {})})
                    g["record"] = {"label": bar_record.label(rec), "spy": bar_record.has(rec, "SPY"), "have": kr, "n": len(basket), "tickers": len(names),
                                   "names": names[:40], "verdict": sorted(rec.get("verdict") or {})}
                    if g["record"]["spy"] and kr >= config.BAR_FRESHNESS_MIN_SHARE * len(basket):
                        g.update(fill=True, fill_src="record")
                    print(f"[bars] дупка {_dm(day)}: {g['record']['label']} — SPY {'има' if g['record']['spy'] else 'няма'}, кошницата {kr}/{len(basket)}, "
                          f"всичко {len(names)} тикъра{' — попълва се от него' if g.get('fill') else ''}")
            except Exception as e:
                g["record_error"] = f"{type(e).__name__}: {e}"
        if fetch2 is None and fetch is not None:
            gaps.append(g)                                                       # тест само с първата заявка — без втора
            continue
        nxt = (dt.date.fromisoformat(day) + dt.timedelta(days=1)).isoformat()
        try:
            if fetch2 is None:
                import yfinance as yf
                fetch2 = lambda ts, a, b: yf.download(list(ts), start=a, end=b, progress=False, auto_adjust=config.SCREENER_AUTO_ADJUST, group_by="ticker", threads=True)
            h2 = have_dates(fetch2(basket, day, nxt))
            k2 = sum(1 for t in basket if day in h2[t])
            y_ok = bool(day in h2.get("SPY", set()) and k2 >= config.BAR_FRESHNESS_MIN_SHARE * len(basket))
            g.update(second_have=k2, yahoo=y_ok, fill=bool(g.get("fill") or y_ok))
            if y_ok and not g.get("fill_src"):
                g["fill_src"] = "yahoo"
        except Exception as e:
            g["second_error"] = f"{type(e).__name__}: {e}"
        gaps.append(g)
        print(f"[bars] дупка в историята: {_dm(day)} — SPY {'има' if spy else 'няма'} бар, кошницата {k}/{len(basket)}; отделната заявка за деня: "
              + (f"{g.get('second_have')}/{len(basket)} — {'попълва се' if g.get('yahoo') else 'попълва се от нашия запис' if g['fill'] else 'не стига — денят и следващият: „не е проверен“'}"
                 if "second_have" in g else g.get("second_error", "—")))
    out = {"checked": len(days), "from": days[0], "to": days[-1], "gaps": gaps}
    LAST_DIAG["gaps"] = out
    return out


def gap_text(gaps: dict | None, fills: list | None = None, dd: dict | None = None) -> str | None:
    """gap-2312: банерът за дупка в средата, която отделната заявка НЕ попълни — „Yahoo няма дневния бар за 22.12 (…) — distribution days за 22.12 и 23.12 и дневното
    движение за 23.12 не са проверени.“; всички попълнени / няма дупки → None. Чиста функция.
    24.12.2026 (gap-2412): fills — day_fill.summary()["gaps"] (кои тикъри са от нашия запис), dd — distribution days след попълването: „Yahoo няма дневния бар за 22.12 —
    SPY, QQQ и 13 ETF-а са от нашия запис на 23.12; движението на акциите за 23.12 не е проверено.“ (първото изречение — кратко: то стига до главната)."""
    from src import sessions as _ss
    bad = [g for g in (gaps or {}).get("gaps") or [] if not g.get("fill")]
    if not bad:
        return None
    by_day = {f.get("day"): f for f in fills or [] if isinstance(f, dict)}
    rec = [(g, (by_day.get(g["day"]) or {}).get("record") or {}) for g in bad]
    if any(r.get("n") for _, r in rec):
        heads, tails = [], []
        unc = set((dd or {}).get("unchecked") or [])
        for g, r in rec:
            nx = _ss.next_session(dt.date.fromisoformat(g["day"])).isoformat()
            why = ("отделната заявка: празна" if "second_have" in g and not g.get("second_have") else
                   f"отделната заявка: {g['second_have']} от {g['n']}" if "second_have" in g else "отделната заявка не мина")
            if r.get("n"):
                tk = [t for t in ("SPY", "QQQ") if t in (r.get("tickers") or [])]
                rest = r["n"] - len(tk)
                who = (", ".join(tk) + (f" и още {rest} тикъра" if rest else "")) if tk else f"{r['n']} тикъра"
                heads.append(f"Yahoo няма дневния бар за {_dm(g['day'])} — {who} {'е' if r['n'] == 1 else 'са'} от {r.get('label') or 'нашия запис'}; "
                             f"движението на акциите за {_dm(nx)} не е проверено")
            else:
                heads.append(f"Yahoo няма дневния бар за {_dm(g['day'])} — движението за {_dm(nx)} не е проверено")
            dd_bad = sorted(x for x in unc if x in (g["day"], nx))
            tails.append(f"Кошницата за {_dm(g['day'])}: {g['have']} от {g['n']}, {why}; distribution days за {_dm(g['day'])} и {_dm(nx)} — "
                         + ("не са проверени (" + ", ".join(_dm(x) for x in dd_bad) + ")" if dd_bad else "проверени по нашия запис")
                         + (f"; {len(r['skipped'])} тикъра — не от записа (сплит / дивидент след деня)" if r.get("skipped") else ""))
        return "; ".join(heads) + ". " + "; ".join(tails) + ". Средните и скрийнърът са по наличните сесии."
    parts = []
    for g in bad:
        nx = _ss.next_session(dt.date.fromisoformat(g["day"])).isoformat()
        why = ("отделната заявка: празна" if "second_have" in g and not g.get("second_have") else           # без „ — “ в скобата: главната реже по нея
               f"отделната заявка: {g['second_have']} от {g['n']}" if "second_have" in g else
               f"отделната заявка за деня не мина ({g['second_error']})" if g.get("second_error") else "отделната заявка — не е пускана")
        parts.append(f"{_dm(g['day'])} (SPY {'с бар' if g.get('spy') else 'без бар'}, кошницата {g['have']} от {g['n']}; {why}) — distribution days за {_dm(g['day'])} и "
                     f"{_dm(nx)} и движението за {_dm(nx)} не са проверени")
    return "Yahoo няма дневния бар за " + "; ".join(parts) + ". Средните и скрийнърът са по наличните сесии (с една по-малко)."


def wait_for_fresh(today, fetch=None, sleep=time.sleep, clock=time.monotonic, fetch2=None) -> dict:
    """
    Пресни ли са дневните барове за последната сесия; ако не — нов опит на BAR_FRESHNESS_RETRY_SEC до BAR_FRESHNESS_MAX_WAIT_SEC. Връща (и пише в LAST_DIAG)
    {ok, expected, attempts, waited_sec, spy_last, basket_fresh, basket_n, stale, data_from, error}. Провал на тегленето (изключение, не стар бар) → най-много
    _MAX_ERRORS опита, после ok=None (неизвестно, без банер от този модул — паднал Yahoo има свои банери); иначе run-ът би чакал 25 мин и при изцяло паднал източник.
    """
    LAST_DIAG.clear()
    t0, attempts, errors, last = clock(), 0, 0, None
    while True:
        attempts += 1
        try:
            last = probe_both(today, fetch, fetch2)                               # 23.12.2026 (А5): и отделната заявка за деня — преди изчакването
            last["error"] = None
        except Exception as e:
            errors += 1
            last = {"ok": None, "expected": expected_session(today), "error": f"{type(e).__name__}: {e}"}
        waited = clock() - t0
        if last.get("ok") or errors >= _MAX_ERRORS or waited + config.BAR_FRESHNESS_RETRY_SEC > config.BAR_FRESHNESS_MAX_WAIT_SEC:
            break
        print(f"[bars] дневните барове за {_dm(last['expected'])} още ги няма (SPY: {_dm(last.get('spy_last'))}, кошница {last.get('basket_fresh', '?')}/{last.get('basket_n', '?')}"
              f"{'; ' + last['error'] if last.get('error') else ''}) — нов опит след {config.BAR_FRESHNESS_RETRY_SEC // 60} мин")
        sleep(config.BAR_FRESHNESS_RETRY_SEC)
    LAST_DIAG.update(last, attempts=attempts, waited_sec=int(round(clock() - t0)))
    if LAST_DIAG.get("ok"):
        print(f"[bars] дневните барове са за {_dm(LAST_DIAG['expected'])}" + (f" (след {LAST_DIAG['waited_sec'] // 60} мин изчакване)" if attempts > 1 else "")
              + (" — от отделната заявка за деня (обичайната връща ред без цена)" if LAST_DIAG.get("second") else ""))
    elif LAST_DIAG.get("ok") is False:
        print(f"[bars] ⚠ дневните данни са от {_dm(LAST_DIAG.get('data_from'))}, очаквана сесия {_dm(LAST_DIAG['expected'])} — брифът тръгва с банер")
    return dict(LAST_DIAG)


def missed_sessions(prev_brief: dict | None, today_iso: str, today_session: str | None = None) -> list[str]:
    """
    17.12.2026 (пакет 17.12, А6): сесиите, които предишният бриф НЯМАШЕ (застоял бар) и днешният вижда за пръв път — строго между сесията на данните на предишния бриф
    (thermometer.brief_data_date) и днешната (today_session, иначе последната сесия преди днес). 17.12: предишният (16.12) — 14.12, днешната — 16.12 → ["2026-12-15"];
    обикновен ден → []. Чиста функция; грешка → [].
    """
    try:
        from src import thermometer as _th, sessions as _ss
        if not prev_brief:
            return []
        pd_ = _th.brief_data_date(prev_brief, None, str(prev_brief.get("date") or "")[:10])
        td = today_session or _ss.prev_session(today_iso).isoformat()
        out, d = [], _ss.next_session(pd_)
        while d.isoformat() < td:
            out.append(d.isoformat())
            d = _ss.next_session(d)
        return out
    except Exception:
        return []


def uncovered_sessions(today_iso: str, n: int | None = None, briefs: list[tuple[str, dict]] | None = None) -> list[str]:
    """
    19.12.2026 (пакет 19.12, А1): сесиите от последните n (config.BOOKS_CATCHUP_SESSIONS), които НИТО ЕДИН записан бриф не е имал като последен бар — без последната сесия (тя е на
    днешния бриф). missed_sessions гледа само предишния бриф: 15.12 се виждаше като пропусната единствено на 17.12, а наваксването тръгна на 18.12 → LSCC остана вън. Тук
    сесията се намира, докато е в прозореца, независимо кога е тръгнал кодът и дали бриф е пропуснат; повторният запис го спира same_signal_record.
    Измерено върху всички брифове от 20.10: само 15.12. briefs — [(дата, бриф)] за тестовете; иначе data/. Грешка → [].
    """
    import json
    try:
        from src import thermometer as _th, sessions as _ss
        n = n or config.BOOKS_CATCHUP_SESSIONS
        last = _ss.prev_session(today_iso)
        days, d = [], last
        for _ in range(n):
            d = _ss.prev_session(d)
            days.append(d.isoformat())
        if briefs is None:
            briefs = []
            for f in sorted(config.DATA_DIR.glob("20[0-9][0-9]-[0-9][0-9]-[0-9][0-9].json")):
                if min(days) <= f.stem < today_iso[:10]:
                    try:
                        briefs.append((f.stem, json.loads(f.read_text(encoding="utf-8"))))
                    except Exception as e:
                        print(f"[bars] {f.name} — нечетим: {type(e).__name__}")
        if not briefs:
            return []                                                            # без история не се знае какво е пропуснато
        have = {_th.brief_data_date(b, None, stem) for stem, b in briefs}
        first = min(x for x in have if x)
        return sorted(x for x in days if x not in have and x > first)
    except Exception as e:
        print(f"[bars] непокритите сесии — пропуснати: {type(e).__name__}: {e}")
        return []


def universe(last_dates: dict[str, str | None], card_tickers=(), today=None, section_dates: dict | None = None) -> dict:
    """
    След скрийнъра: {n, stale, share, by_date, stale_cards, stale_tickers} — тикърите от универса с последен бар отпреди очакваната сесия; записва се в LAST_DIAG["universe"].
    fixes-2812 (т. 2, 24.12.2026): section_dates — {секция: {тикър: последният бар В НЕЙНИТЕ данни}}: GLB, Kullamägi и книгите теглят отделно и по-късно (24.12 — с 23.12;
    CR в GLB — по бара от 23.12, 231.49), затова секция със свои дати е застояла само по тях; без свои — по скрийнъра (както до 24.12).
    """
    exp = LAST_DIAG.get("expected") or expected_session(today or dt.date.today())
    have = {t: d for t, d in (last_dates or {}).items() if d}
    stale = {t: d for t, d in have.items() if d < exp}
    # 17.12.2026 (пакет 17.12, А4): card_tickers — и {секция: [тикъри]} (всички засегнати секции: CANSLIM, Kullamägi, GLB, EP, наблюдаваните, книгите); списък — както досега
    by_sec = {}
    if isinstance(card_tickers, dict):
        for sec, ts in card_tickers.items():
            own = (section_dates or {}).get(sec)
            is_stale = (lambda t, own=own: bool(own.get(t)) and own[t] < exp) if own is not None else (lambda t: t in stale)
            hit = [t for t in dict.fromkeys(ts or ()) if is_stale(t)]
            if hit:
                by_sec[sec] = hit
        cards = list(dict.fromkeys(t for ts in by_sec.values() for t in ts))
    else:
        cards = [t for t in dict.fromkeys(card_tickers or ()) if t in stale]
    sec_stale = {}
    for sec, own in (section_dates or {}).items():                              # fixes-2812 (т. 2): застоялите в собствените данни на секцията (GLB, Kullamägi, EP …)
        od = {t: d for t, d in (own or {}).items() if d}
        ost = [d for d in od.values() if d < exp]
        if ost:
            sec_stale[sec] = {"stale": len(ost), "n": len(od), "from": collections.Counter(ost).most_common(1)[0][0]}
    out = {"expected": exp, "n": len(have), "stale": len(stale), "share": round(len(stale) / len(have), 4) if have else 0.0,
           "by_date": dict(collections.Counter(stale.values()).most_common(3)), "stale_cards": cards, **({"stale_by_section": by_sec} if by_sec else {}),
           "stale_tickers": sorted(stale), **({"section_stale": sec_stale} if section_dates is not None else {})}
    LAST_DIAG["universe"] = out
    return out


def probe_tickers(expected: str, tickers: list[str], n: int | None = None, fetch=None) -> dict:
    """
    fixes-2812 (т. 1): за преизчисляването в 14:05 по застоял универс — тикърите без последната сесия сутринта, отделна заявка само за деня (без корекцията, като скрийнъра).
    ok — когато след нея застоялите са до RECOMPUTE_UNIVERSE_STALE_SHARE от универса (n). fetch(тикъри, start, end) → {тикър: кадър} (тестовете го подменят).
    """
    nxt = (dt.date.fromisoformat(expected) + dt.timedelta(days=1)).isoformat()
    if not tickers:
        return {"ok": True, "found": 0, "asked": 0}
    if fetch is None:
        import yfinance as yf
        import pandas as pd

        def fetch(ts, a, b):
            raw = yf.download(list(ts), start=a, end=b, progress=False, auto_adjust=config.SCREENER_AUTO_ADJUST, group_by="ticker", threads=True)
            if raw is None or len(raw) == 0:
                return {}
            if not isinstance(raw.columns, pd.MultiIndex):
                return {ts[0]: raw} if len(ts) == 1 else {}
            return {t: raw[t] for t in raw.columns.get_level_values(0).unique()}
    got = fetch(list(tickers), expected, nxt) or {}
    found = sum(1 for t, df in got.items() if df is not None and len(df) and "Close" in df.columns
                and any(str(i)[:10] == expected for i, c in zip(df.index, df["Close"]) if c == c))
    left = len(tickers) - found
    ok = (left / n) <= config.RECOMPUTE_UNIVERSE_STALE_SHARE if n else left == 0
    print(f"[bars] застоялите сутринта: {found} от {len(tickers)} вече имат {_dm(expected)} (остават {left} от {n or '?'})")
    return {"ok": ok, "found": found, "asked": len(tickers), "left": left}


def message(diag: dict | None) -> str | None:
    """Текстът за здравната проверка или None. Първо — общото (SPY/кошницата не са обновени след изчакването); иначе — частично застоял универс над прага или засегнати карти."""
    d = diag or {}
    if not d:
        return None
    u = d.get("universe") or {}
    cards = f" Засегнати карти: {', '.join(u['stale_cards'])}." if u.get("stale_cards") else ""
    if u.get("stale_by_section"):                                               # 17.12.2026 (А4): по секции
        cards = " Засегнати карти: " + "; ".join(f"{sec} — {', '.join(ts)}" for sec, ts in u["stale_by_section"].items()) + "."
    if d.get("ok") is False:
        waited = f"; изчакано {d.get('waited_sec', 0) // 60} мин" if d.get("attempts", 1) > 1 else ""
        asm = d.get("assembled") or {}                                          # 17.12.2026 (А5): сглобеното от 5-мин.
        if asm:
            days = sorted({x for v in asm.values() for x in v})
            return (f"дневните данни са от {_dm(d.get('data_from'))} (Yahoo не е обновил сесията {_dm(d.get('expected'))}{waited}) — за {' и '.join(sorted(asm))} "
                    f"дневният бар за {', '.join(_dm(x) for x in days)} е сглобен от 5-мин. (режимът, distribution days, макрото); скрийнърът, картите, книгите и "
                    f"останалите уреди в термометъра са с данните от предишната сесия.{cards}")
        return (f"дневните данни са от {_dm(d.get('data_from'))} (Yahoo не е обновил сесията {_dm(d.get('expected'))}{waited}) — скрийнърът, картите и термометърът са с данните "
                f"от предишната сесия.{cards}")
    if u.get("n") and (u.get("share", 0) > config.BAR_FRESHNESS_UNIVERSE_WARN_SHARE or u.get("stale_cards")):
        top = next(iter(u.get("by_date") or {}), None)
        return (f"дневните данни за {u['stale']} от {u['n']} тикъра в универса са от {_dm(top)} (Yahoo не е обновил сесията {_dm(u.get('expected'))}) — за тях скрийнърът е "
                f"с данните от предишната сесия.{cards}")
    return None

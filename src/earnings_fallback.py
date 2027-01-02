"""
22.12.2026 (пакет 22.12, А2–А3): резервата за отчетите — Yahoo quoteSummary (модули price и calendarEvents), когато api.nasdaq.com не отговаря.
Повод: на 18, 21 и 22.12 всяка заявка към Nasdaq висеше 20 с (ReadTimeout) — календарът на седмицата беше без отчети, а „Нощта“ — без компании (одитът казваше „няма“, главната мълчеше).

Кои компании (същите три групи като в календара на Nasdaq):
  • теглото > 2% в S&P 500 (big — позициите на SPY от SSGA);
  • нашите (ours — карти, книги, наблюдавани);
  • капитализацията ≥ config.WEEK_CAL_MIN_MARKET_CAP ($100 млрд). Досега идваше от Nasdaq („marketCap“ на реда). Сега — от Yahoo (price.marketCap, същата заявка като датата).
    Кандидатите за прага: позициите на SPY с тегло ≥ EARNINGS_FALLBACK_MIN_WEIGHT_PCT (0.1% ≈ $60 млрд при ~$60 трлн за индекса — с резерв за теглото по free float)
    и всички, които Nasdaq е показвал с ≥ $100 млрд (known_big; извън S&P 500 — BABA, BHP, BMO, BNS, RY, TD, SNOW в 25-те брифа от 23.11 до 18.12).
Кешът (data/earnings_cache.json, публични данни): по тикър — следващият отчет (дата, час, „прогнозна дата“ по Yahoo isEarningsDateEstimate), последният отчет (earningsCallDate),
капитализацията, очакваната EPS и приходи, кога е теглено. Обновява се: датите до EARNINGS_CACHE_NEAR_DAYS напред и миналите — всеки ден, останалите — през EARNINGS_CACHE_FRESH_DAYS.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import sys
import pathlib
import time

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
import config

NY = "America/New_York"


def cache_path() -> pathlib.Path:
    return pathlib.Path(config.DATA_DIR) / config.EARNINGS_CACHE_NAME


def load() -> dict:
    try:
        c = json.loads(cache_path().read_text(encoding="utf-8"))
        if isinstance(c, dict) and isinstance(c.get("tickers"), dict):
            c.setdefault("known_big", {})
            return c
    except Exception:
        pass
    return {"version": 1, "tickers": {}, "known_big": {}}


def save(cache: dict) -> None:
    try:
        cache_path().write_text(json.dumps(cache, ensure_ascii=False, indent=0, sort_keys=True), encoding="utf-8")
    except Exception as e:
        print(f"[earnings] кешът не се записа: {type(e).__name__}: {e}")


def _ny(ts: int | float):
    import pandas as pd
    return pd.Timestamp(int(ts), unit="s", tz="UTC").tz_convert(NY)


def when_of(ts) -> str:
    """Часът на отчета по Yahoo (unix) → „преди отварянето“ (до 09:30 Ню Йорк) / „след затварянето“ (от 16:00) / „неизвестен час“. Чиста функция."""
    try:
        t = _ny(ts)
    except Exception:
        return "неизвестен час"
    m = t.hour * 60 + t.minute
    return "преди отварянето" if m < 9 * 60 + 30 else "след затварянето" if m >= 16 * 60 else "неизвестен час"


def entry(qs: dict | None, today: str) -> dict | None:
    """quoteSummary (price, calendarEvents) → записът в кеша; без дати и без капитализация → None. Чиста функция."""
    qs = qs or {}
    ce = ((qs.get("calendarEvents") or {}).get("earnings") or {})
    pr = qs.get("price") or {}
    raw = lambda x: (x or {}).get("raw") if isinstance(x, dict) else x
    nxt = [x for x in ce.get("earningsDate") or [] if isinstance(x, dict) and x.get("raw")]
    call = [x for x in ce.get("earningsCallDate") or [] if isinstance(x, dict) and x.get("raw")]
    cap = raw(pr.get("marketCap"))
    if not nxt and not call and not cap:
        return None
    first = min(nxt, key=lambda x: x["raw"]) if nxt else None
    last_call = max(call, key=lambda x: x["raw"]) if call else None
    return {"fetched": today, "cap": float(cap) if cap else None, "name": pr.get("longName") or pr.get("shortName"),
            "next": _ny(first["raw"]).date().isoformat() if first else None, "next_when": when_of(first["raw"]) if first else None,
            "estimate": bool(ce.get("isEarningsDateEstimate")) if first else None,
            "last_call": _ny(last_call["raw"]).date().isoformat() if last_call else None, "last_when": when_of(last_call["raw"]) if last_call else None,
            "eps_avg": raw(ce.get("earningsAverage")), "rev_avg": raw(ce.get("revenueAverage"))}


def needs_refresh(e: dict | None, today: str) -> bool:
    """Без запис, теглен преди EARNINGS_CACHE_FRESH_DAYS, без бъдеща дата, с минала дата или с дата до EARNINGS_CACHE_NEAR_DAYS напред (и не е теглен днес). Чиста функция."""
    if not e:
        return True
    if e.get("fetched") == today:
        return False
    d0 = dt.date.fromisoformat(today)
    try:
        if (d0 - dt.date.fromisoformat(e["fetched"])).days >= config.EARNINGS_CACHE_FRESH_DAYS:
            return True
    except (KeyError, TypeError, ValueError):
        return True
    nxt = e.get("next")
    return not nxt or nxt < today or dt.date.fromisoformat(nxt) <= d0 + dt.timedelta(days=config.EARNINGS_CACHE_NEAR_DAYS)


def candidates(big: dict | None, ours: dict | None, heavy: list[str] | None, known_big: dict | None) -> list[str]:
    """Тикърите за резервата: big, нашите, тежките в SPY и известните големи — без повторения, в този ред. Чиста функция."""
    return list(dict.fromkeys([t for t in list(big or {}) + list(ours or {}) + list(heavy or []) + list(known_big or {}) if t]))


def refresh(cache: dict, tickers: list[str], today: str, qs_fn=None, budget_sec: float | None = None, why_fn=None) -> dict:
    """
    Тегли застарелите (needs_refresh) до budget_sec; провалът на тикър → старият запис остава, причината — в "failed". → {"fetched", "failed", "cached", "skipped", "reasons"}.
    23.12.2026 (пакет 23.12, Б): причината е истинската (HTTP код, грешката в отговора — overnight.QS_FAIL; why_fn за тестовете), не „празен отговор“ за всичко (23.12: 216 от 216
    „празен отговор“ в Actions, а от компютъра същата заявка връщаше датите); "reasons" — {причина: брой}, и един ред в лога с първата.
    """
    if qs_fn is None:
        from src import overnight
        qs_fn = lambda t: overnight.fetch_quote_summary(t, "price,calendarEvents")
        why_fn = why_fn or (lambda t: overnight.QS_FAIL.get(t))
    budget = config.EARNINGS_FALLBACK_BUDGET_SEC if budget_sec is None else budget_sec
    t0, done, failed, skipped = time.monotonic(), 0, {}, 0
    todo = [t for t in tickers if needs_refresh(cache["tickers"].get(t), today)]
    stop_after = int(getattr(config, "EARNINGS_FALLBACK_STOP_AFTER", 0) or 0)
    run_why, run_n, stopped = None, 0, 0                                        # пакет 2, т. 5 (02.01.2027): поредните отказа с една и съща причина
    for t in todo:
        if stop_after and run_n >= stop_after:
            stopped += 1
            continue
        if time.monotonic() - t0 > budget:
            skipped += 1
            continue
        try:
            qs = qs_fn(t)
            e = entry(qs, today)
        except Exception as ex:
            failed[t] = type(ex).__name__
            continue
        if e is None:
            failed[t] = ((why_fn(t) if why_fn else None) or "празен отговор") if not qs else "без дата и без капитализация в отговора"
            if len(failed) == 1:
                print(f"[earnings] Yahoo quoteSummary {t}: {failed[t]}")
            refused = re.match(r"HTTP (401|403|429)\b", failed[t])
            run_why, run_n = (failed[t], run_n + 1) if refused and failed[t] == run_why else ((failed[t], 1) if refused else (None, 0))
            if stop_after and run_n >= stop_after:
                print(f"[earnings] Yahoo: {run_n} поредни отказа ({run_why}) — спира, останалите не се питат (не се заобикаля)")
            continue
        run_why, run_n = None, 0
        old = cache["tickers"].get(t) or {}
        if old.get("next") and old["next"] < today and e.get("next") != old["next"]:       # отчетът мина: Yahoo вече сочи следващия — помним кога беше (за „Нощта“)
            e.update(reported=old["next"], reported_when=old.get("next_when"))
        elif old.get("reported") and not e.get("reported"):
            e.update(reported=old["reported"], reported_when=old.get("reported_when"))
        cache["tickers"][t] = e
        done += 1
    import collections
    reasons = dict(collections.Counter(failed.values()).most_common(3))
    out = {"fetched": done, "failed": failed, "cached": len(tickers) - len(todo), "skipped": skipped, "asked": len(todo), "reasons": reasons}
    if stopped:
        out.update(stopped=stopped, stop_why=run_why, stop_after=run_n)
    return out


def error_text(stats: dict | None, error: str | None = None) -> str:
    """„нито един тикър не се изтегли (HTTP 429 — 216 от 216)“ — с най-честата причина. Чиста функция."""
    st = stats or {}
    if error:
        return error
    r = st.get("reasons") or {}
    n = len(st.get("failed") or {})
    top = next(iter(r.items()), None)
    tail = (f"; след {st['stop_after']} поредни отказа — спряно, останалите {st['stopped']} не са питани" if st.get("stopped") else "")   # пакет 2, т. 5
    return "нито един тикър не се изтегли" + (f" ({top[0]} — {top[1]} от {n}{tail})" if top else tail)


def remember_big(cache: dict, rows: list[dict] | None, today: str) -> int:
    """Отчетите от Nasdaq с капитализация ≥ прага → known_big (тикър → датата). → колко нови. Мутира кеша."""
    n = 0
    for r in rows or []:
        t, cap = r.get("ticker"), r.get("market_cap")
        if t and cap and cap >= config.WEEK_CAL_MIN_MARKET_CAP:
            n += t not in cache["known_big"]
            cache["known_big"][t] = today
    return n


def seed_big(cache: dict, history: list | None) -> int:
    """Празен known_big → от календарите на предишните брифове ([(дата, week_calendar)]): редовете с капитализация ≥ прага. → колко."""
    if cache.get("known_big"):
        return 0
    n = 0
    for d, w in history or []:
        for day in (w or {}).get("days") or []:
            n += remember_big(cache, day.get("earnings"), d or "")
    return n


def _money(x) -> str | None:
    try:
        return f"${float(x):.2f}" if x is not None else None
    except (TypeError, ValueError):
        return None


def cap_why(cap: float | None, fetched: str | None) -> str | None:
    """„капитализация $905 млрд (Yahoo, 22.12)“ — под прага / без → None. Чиста функция."""
    if not cap or cap < config.WEEK_CAL_MIN_MARKET_CAP:
        return None
    base = f"капитализация ${cap / 1e12:.1f} трлн" if cap >= 1e12 else f"капитализация ${cap / 1e9:.0f} млрд"
    return base + (f" (Yahoo, {fetched[8:10]}.{fetched[5:7]})" if fetched else "")


def rows_for(day: str, cache: dict, big: dict | None, ours: dict | None) -> list[dict]:
    """
    Отчетите на `day` от кеша за следените (big / ours / капитализация ≥ прага) — във формата на econ_calendar.parse_earnings + "source": "Yahoo", "estimate"
    (прогнозна дата по Yahoo). Чиста функция.
    """
    big, ours, out = big or {}, ours or {}, []
    for t, e in sorted((cache.get("tickers") or {}).items()):
        if e.get("next") != day:
            continue
        why = big.get(t) or ours.get(t) or cap_why(e.get("cap"), e.get("fetched"))
        if not why:
            continue
        out.append({"date": day, "ticker": t, "name": e.get("name") or t, "when": e.get("next_when") or "неизвестен час", "eps_forecast": _money(e.get("eps_avg")) or "",
                    "market_cap": e.get("cap"), "why": why, "source": "Yahoo", "estimate": bool(e.get("estimate")),
                    **({"revenue_estimate": e["rev_avg"], "eps_estimate_yahoo": e.get("eps_avg"), "estimate_as_of": e.get("fetched")} if e.get("rev_avg") else {})})
    order = {"преди отварянето": 0, "неизвестен час": 1, "след затварянето": 2}
    return sorted(out, key=lambda r: (order.get(r["when"], 1), r["ticker"]))


def reported(session: str, cache: dict, big: dict | None, ours: dict | None) -> list[dict]:
    """
    „Нощта“ (А3): следените, отчели на `session` (последният отчет по Yahoo — earningsCallDate — е този ден, или следващият още сочи него) → редове като rows_for.
    Чиста функция.
    """
    big, ours, out = big or {}, ours or {}, []
    for t, e in sorted((cache.get("tickers") or {}).items()):
        on_rep, on_next, on_last = e.get("reported") == session, e.get("next") == session, e.get("last_call") == session
        if not (on_rep or on_next or on_last):
            continue
        why = big.get(t) or ours.get(t) or cap_why(e.get("cap"), e.get("fetched"))
        if why:                                                            # часът: на отчета (датата от Yahoo преди да се смени), иначе — на разговора
            when = e.get("reported_when") if on_rep else e.get("next_when") if on_next else e.get("last_when")
            out.append({"date": session, "ticker": t, "name": e.get("name") or t, "when": when or "неизвестен час", "market_cap": e.get("cap"), "why": why, "source": "Yahoo"})
    return out


class Fallback:
    """Едно теглене за пускането: първото извикване обновява кеша за кандидатите (до бюджета), после всеки ден се взима от кеша. Мрежа — само в refresh."""

    def __init__(self, today: str, big: dict | None, ours: dict | None, heavy: list[str] | None = None, history_fn=None, qs_fn=None):
        self.today, self.big, self.ours, self.heavy, self.history_fn, self.qs_fn = today, big or {}, ours or {}, heavy or [], history_fn, qs_fn
        self.cache, self.stats, self.error = None, None, None

    def ready(self) -> dict:
        if self.cache is None:
            self.cache = load()
            seeded = 0
            if not self.cache.get("known_big") and self.history_fn is not None:     # първото пускане: големите от календарите на старите брифове
                try:
                    seeded = seed_big(self.cache, self.history_fn())
                except Exception as e:
                    print(f"[earnings] старите календари: {type(e).__name__}: {e}")
            try:
                self.stats = refresh(self.cache, candidates(self.big, self.ours, self.heavy, self.cache["known_big"]), self.today, self.qs_fn)
                self.stats["seeded"] = seeded
                print(f"[earnings] Yahoo: теглени {self.stats['fetched']}, от кеша {self.stats['cached']}, неуспешни {len(self.stats['failed'])}, "
                      f"над бюджета {self.stats['skipped']}")
            except Exception as e:
                self.error = type(e).__name__
                print(f"[earnings] резервата не тръгна: {type(e).__name__}: {e}")
            save(self.cache)
        return self.cache

    def ok(self) -> bool:
        """Резервата е проверила: поне един тикър от кандидатите е с днешен запис."""
        c = self.ready()
        return not self.error and any((c["tickers"].get(t) or {}).get("fetched") == self.today for t in candidates(self.big, self.ours, self.heavy, c["known_big"]))

    def after_week(self, week: dict) -> None:
        """След календара: отчетите от Nasdaq с капитализация ≥ прага → known_big (и в кеша); статистиката на резервата → week["earnings_fallback"]. Не вдига."""
        try:
            c = self.cache if self.cache is not None else load()
            n_new = remember_big(c, [e for d in week.get("days") or [] if d.get("earnings_source") != "Yahoo" for e in d.get("earnings") or []], self.today)
            if self.cache is not None or n_new:
                save(c)
            if self.stats:
                week["earnings_fallback"] = self.stats
        except Exception as e:
            print(f"[earnings] кешът след календара: {type(e).__name__}: {e}")

    def day(self, day: dt.date) -> list[dict]:
        """Отчетите за деня по Yahoo; резервата не е проверила → вдига (денят остава „не се изтегли“)."""
        if not self.ok():
            raise RuntimeError(f"Yahoo: {error_text(self.stats, self.error)}")
        return rows_for(day.isoformat(), self.cache, self.big, self.ours)

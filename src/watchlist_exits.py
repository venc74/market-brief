"""
Watchlist · "Излязоха от вчера" (09.10.2026). Тикърите от Watchlist на ПРЕДИШНИЯ бриф, които днес не са нито в Action, нито във Watchlist, с причината от кода — за да не се чете изчезването на карта като загадка
(08→09.10: AMD, DINO, KEYS, VLO). Причината е на кода, не на модела:
  • тикърът го няма в днешния технически списък → screener.explain_exits (първият филтър, който не минава: "RS линия 95.2% от 52-седмичния максимум < 97%", "база с дълбочина 36.4% (над 35%)", …);
  • тикърът е в днешните кандидати, но е извън 10-те карти на Watchlist → "извън 10-те карти" + днешният сетъп;
  • "вчера:" — какво е казвал сетъпът му в предишния бриф (напр. "структурен стоп 19.1% > 10%"). Само информация; нищо не се променя в Action/Watchlist.
Чисти функции без мрежа освен explain_exits (подава се отвън); всяка грешка → празен резултат (graceful), брифът не се чупи.
"""
from __future__ import annotations
import datetime as dt
import json
import re

import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
import config

_SNAP = re.compile(r"^\d{4}-\d{2}-\d{2}\.json$")


def setup_text(setup: dict | None) -> str | None:
    """Кратко описание на сетъпа от числата на кода (setup_rules): None, ако няма какво да се каже."""
    try:
        s = setup or {}
        kind = s.get("kind")
        if kind == "too_wide" and s.get("struct_risk_pct") is not None:
            return f"структурен стоп {float(s['struct_risk_pct']):.1f}% > {config.STOP_REJECT_STRUCT_RISK_PCT:g}%"
        if kind == "extended":
            return f"над +{config.BUYABLE_ZONE_MAX_PCT:g}% от pivot"
        if kind == "no_volume":
            return f"над pivot без обем ≥ {config.BREAKOUT_VOLUME_MULT:g}×"
        if kind == "below_pivot":
            return "под pivot — чака buy-stop"
        if kind == "confirmed":
            return "потвърден пробив"
        if kind == "deal":                                                    # 26.10.2026 (етап 4б, т. 1)
            return "сделка — цената следва условията, не е сетъп"
    except (TypeError, ValueError):
        pass
    return None


def prior_watchlist(today_iso: str, data_dir=None) -> tuple[str | None, list[dict]]:
    """(дата, карти) на Watchlist от най-новия записан бриф със СТРОГО по-ранна дата от today_iso; нечетим snapshot се прескача към следващия по-стар; няма такъв → (None, [])."""
    try:
        d = pathlib.Path(data_dir or config.DATA_DIR)
        for p in sorted((x for x in d.glob("*.json") if _SNAP.match(x.name)), reverse=True):
            if p.stem >= today_iso:
                continue
            try:
                snap = json.loads(p.read_text(encoding="utf-8"))
            except Exception as e:
                print(f"[watchlist_exits] {p.name} нечетим, пропускам: {type(e).__name__}: {e}")
                continue
            if isinstance(snap, dict) and isinstance(snap.get("watchlist"), list):
                return snap.get("date") or p.stem, [c for c in snap["watchlist"] if isinstance(c, dict) and c.get("ticker")]
    except Exception as e:
        print(f"[watchlist_exits] предишният Watchlist не се прочете: {type(e).__name__}: {e}")
    return None, []


def radar_days(tickers: list[str], today_iso: str, data_dir=None, max_back: int = 120, today_session: str | None = None) -> dict[str, int]:
    """
    30.10.2026 (разходката, т. 9–10): „от колко дни е на радара“ — за всеки тикър поредните брифове (днешният е 1), в които е бил в Action или Watchlist
    (картите, buy-stop и компактните редове — целият CANSLIM раздел). Брифовете са по сесии (уикенд / празник няма бриф), затова „дни“ = поредни брифове.
    Брои назад от най-новия записан бриф преди today_iso, докато тикърът липсва; нечетим бриф се прескача (не прекъсва поредицата). Провал → {} (graceful).
    """
    # 17.12.2026 (пакет 17.12, А4): „Дни“ = различните СЕСИИ на данните в поредицата (thermometer.brief_data_date), не брифовете: на 16.12 Yahoo не обнови бара за 15.12 —
    # брифът е от същата сесия (14.12) като брифа от 15.12 и броячът не мърда. today_session — сесията на днешните данни (bar_freshness при застоял бар), иначе последната преди днес.
    from src import thermometer as _th, sessions as _ss
    try:
        t_sess = today_session or _ss.prev_session(today_iso).isoformat()
    except Exception:
        t_sess = today_iso
    seen = {t: {t_sess} for t in tickers or [] if t}
    out = {t: 1 for t in tickers or [] if t}
    try:
        alive = set(out)
        d = pathlib.Path(data_dir or config.DATA_DIR)
        for p in sorted((x for x in d.glob("*.json") if _SNAP.match(x.name) and x.stem < today_iso), reverse=True)[:max_back]:
            if not alive:
                break
            try:
                snap = json.loads(p.read_text(encoding="utf-8"))
            except Exception as e:
                print(f"[watchlist_exits] {p.name} нечетим, пропускам: {type(e).__name__}: {e}")
                continue
            if not isinstance(snap, dict):
                continue
            there = {c.get("ticker") for c in (snap.get("action") or []) + (snap.get("watchlist") or []) if isinstance(c, dict)}
            s_sess = _th.brief_data_date(snap, None, p.stem) or p.stem
            for t in list(alive):
                if t in there:
                    seen[t].add(s_sess)
                    out[t] = len(seen[t])
                else:
                    alive.discard(t)
    except Exception as e:
        print(f"[watchlist_exits] дните на радара не се преброиха: {type(e).__name__}: {e}")
        return {}
    return out


def compute(prior_cards: list[dict], action: list[dict], watchlist: list[dict], candidates: list[dict], explain=None, expired: dict | None = None,
            corp_excluded: dict | None = None) -> list[dict]:
    """
    Редовете {ticker, reason, yesterday, kind} за тикърите от предишния Watchlist, които днес не са в Action/Watchlist (в реда от вчера). explain(tickers) -> {тикър: причина} за тези извън кандидатите
    (screener.explain_exits); без нея/при провал причината е "не е в днешния технически списък". corp_excluded (13.10.2026): {тикър: текстът от реда под секцията} — изключен заради
    корпоративно действие носи тази причина, не общата.
    """
    now = {c.get("ticker") for c in (action or [])} | {c.get("ticker") for c in (watchlist or [])}
    cands = {c.get("ticker"): c for c in (candidates or []) if c.get("ticker")}
    gone = [c for c in prior_cards if c["ticker"] not in now]
    corp = corp_excluded or {}
    outside = sorted({c["ticker"] for c in gone if c["ticker"] not in cands and c["ticker"] not in corp})
    reasons: dict = {}
    if outside and explain is not None:
        try:
            reasons = explain(outside) or {}
        except Exception as e:
            print(f"[watchlist_exits] причините не се смятаха: {type(e).__name__}: {e}")
    rows = []
    for c in gone:
        t = c["ticker"]
        if t in corp:
            reason, kind = corp[t], "corp_action"                                   # 13.10.2026: същият текст като реда "Изключени (корпоративно действие)" под Watchlist
        elif t in (expired or {}):
            # В2 (10.10): изключен от watchlist_expiry — потвърден сетъп, чакал режима N сесии; до 10.10 тук излизаше "извън 10-те карти"
            first = (expired[t] or {}).get("first_seen_date") or "?"
            reason, kind = (f"изтекъл прозорец за промяна в режима ({config.WATCHLIST_STALENESS_DAYS} сесии от {first}, "
                            "режимът остава Defensive)"), "expired"
        elif t in cands:
            st = setup_text(cands[t].get("setup"))
            reason, kind = "в скрийнъра, но извън 10-те карти" + (f" ({st})" if st else ""), "limit"
        else:
            reason, kind = reasons.get(t) or "не е в днешния технически списък", "screener"
        rows.append({"ticker": t, "reason": reason, "yesterday": setup_text(c.get("setup")), "kind": kind})
    return rows


_BOOKS = {"buystop": "buy-stop книгата", "action": "книгата Action", "qm_breakout": "книгата qm_breakout"}
_RESOLUTION = {"stopped": "стоп", "trailing_stop_exit": "trailing изход", "expired": "изтекла по време", "expired_in_trail": "изтекла в trail", "deal_closed": "сделката приключи"}


def positions(records: list[dict] | None, today_iso: str, since_iso: str | None) -> dict[str, dict]:
    """
    04.12.2026 (пакет 30.11–04.12, Б6): тикър → позицията му в buy-stop / Action книгите (v2 записи с реален вход, fill_date ≤ днес), жива или затворена след предишния бриф
    (resolution_date ≥ неговата дата) → {"book", "fill_date", "fill_price", "status", "resolution_date"}; при няколко — с най-късния вход. Чиста функция.
    """
    out: dict = {}
    for r in records or []:
        t, fd = r.get("ticker"), r.get("fill_date")
        if not t or not fd or fd > today_iso:
            continue
        rd, st = r.get("resolution_date"), r.get("status")
        if rd and rd > today_iso:                                               # изход след днешния ден (стар бриф, прочетен с днешния tracker) — тогава още жива
            rd, st = None, "open"
        if rd and since_iso and rd < since_iso:
            continue
        if t not in out or fd > out[t]["fill_date"]:
            out[t] = {"book": r.get("category") or "action", "fill_date": fd, "fill_price": r.get("fill_price"), "status": st, "resolution_date": rd}
    return out


def position_text(p: dict) -> str:
    """„в позиция от 27.11 @ $161.88 (buy-stop книгата) — позицията остава“ / „позицията от 09.10 @ $215.38 (buy-stop книгата) е затворена на 13.10 (стоп)“. Чиста функция."""
    dm = lambda iso: f"{iso[8:10]}.{iso[5:7]}"
    px = f" @ ${p['fill_price']:.2f}" if isinstance(p.get("fill_price"), (int, float)) else ""
    book = _BOOKS.get(p.get("book"), p.get("book") or "книгата")
    if p.get("resolution_date"):
        return f"позицията от {dm(p['fill_date'])}{px} ({book}) е затворена на {dm(p['resolution_date'])} ({_RESOLUTION.get(p.get('status'), p.get('status') or '?')})"
    return f"в позиция от {dm(p['fill_date'])}{px} ({book})" + (" — позицията остава" if p.get("book") != "qm_breakout" else "")


def mark_positions(info: dict | None, records: list[dict] | None, today_iso: str) -> int:
    """
    04.12.2026 (пакет 30.11–04.12, Б6): „Излязоха от вчера“ обяснява и преминаването в позиция. Ред на тикър с позиция в buy-stop / Action книгата (жива или затворена след предишния
    бриф) → row["position"] и причината става „<позицията> · картата излезе: <филтърът>“. 13.10–04.12: 18 от 95 реда бяха такива, с причина само от филтъра (CROX 02.12 — „база с
    дълбочина 35.1% (над 35%)“, а е в позиция от 27.11). Връща броя маркирани; всяка грешка → 0 (редовете — както бяха).
    """
    try:
        rows = (info or {}).get("rows") or []
        pos = positions(records, today_iso, (info or {}).get("from"))
        n = 0
        for r in rows:
            p = pos.get(r.get("ticker"))
            if p and not r.get("position"):
                r["position"] = {**p, "text": position_text(p)}
                r["reason"] = f"{r['position']['text']} · картата излезе: {r.get('reason')}"
                n += 1
        return n
    except Exception as e:
        print(f"[watchlist_exits] позициите не се отбелязаха: {type(e).__name__}: {e}")
        return 0


def run(today_iso: str, action: list[dict], watchlist: list[dict], candidates: list[dict], explain=None, data_dir=None, expired: dict | None = None,
        corp_excluded: dict | None = None) -> dict:
    """{"from": дата на предишния бриф, "rows": [...]} или {} (няма предишен бриф / грешка)."""
    try:
        d, prior = prior_watchlist(today_iso, data_dir)
        if d is None:
            return {}
        return {"from": d, "rows": compute(prior, action, watchlist, candidates, explain, expired, corp_excluded)}
    except Exception as e:
        print(f"[watchlist_exits] пропуснато: {type(e).__name__}: {e}")
        return {}


def label(info: dict, today_iso: str, short: bool = False) -> str:
    """"вчера (08.10)" при предишен календарен ден, иначе "предишния бриф (09.10)".
    17.12.2026 (пакет 17.12, Д1): short — за скобите до тикъра: "вчера" / "в предишния бриф (11.12)"; без дата → "предишния бриф" (до 17.12 — "вчера" и в понеделник)."""
    try:
        d = dt.date.fromisoformat(info["from"])
        prev = dt.date.fromisoformat(today_iso) - dt.timedelta(days=1)
        if short:
            return "вчера" if d == prev else f"в предишния бриф, {d.day:02d}.{d.month:02d}"
        return f"вчера ({d.day:02d}.{d.month:02d})" if d == prev else f"предишния бриф ({d.day:02d}.{d.month:02d})"
    except (KeyError, ValueError, TypeError):
        return "в предишния бриф" if short else "предишния бриф"

"""
20.11.2026 (пакет 20.11, т. 2): „Нови днес“ във всеки скрийнър (CANSLIM, Kullamägi, GLB Classic / Momentum, EP) — еднакъв вид. Ново е: първа поява в скрийнъра (в предишния бриф
го нямаше) ИЛИ промяна на статуса днес (чака пробив → близо до вход → пробив / вход; отпадане — отделно). Старите валидни — сгънати, по един ред: предложен ДД.ММ (първата поява
в поредицата от брифове), валиден до, разстояние до входа. Статусите — от числата на картата: „близо до вход“ = до config.NOVELTY_NEAR_PCT % до нивото.
Историята — записаните брифове преди днес (config.DATA_DIR, последните config.NOVELTY_HISTORY_BRIEFS). Чисти функции освен history().
"""
from __future__ import annotations

import json

import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
import config

SCREENERS = ("canslim", "qm", "glb_classic", "glb_momentum", "ep")
LABELS = {"canslim": "CANSLIM", "qm": "Kullamägi", "glb_classic": "GLB Classic", "glb_momentum": "GLB Momentum", "ep": "EP"}


def _near(dist) -> bool:
    return isinstance(dist, (int, float)) and 0 <= dist <= config.NOVELTY_NEAR_PCT


def _status_text(x: dict) -> str:
    """
    „днес близо до вход“; 04.12.2026 (пакет 30.11–04.12, Б6): в позиция → „в позиция от 30.11 @ $95.60“ — денят на входа в книгата, не „днес“ (LIVN 01.12: „от 24.11 — днес в позиция“,
    а входът е на 30.11 и новото ниво $95.80 на картата не е вход). Чиста функция.
    """
    f = x.get("fill") or {}
    if x.get("status") == "в позиция" and f.get("date"):
        d = str(f["date"])
        return f"в позиция от {d[8:10]}.{d[5:7]}" + (f" @ ${f['price']:.2f}" if isinstance(f.get("price"), (int, float)) else "")
    return f"днес {x.get('status')}"


def statuses(brief: dict | None) -> dict[str, dict[str, dict]]:
    """Бриф → {скрийнър: {тикър: {"status", "dist"}}} — само валидните предложения (CANSLIM: „Купува се днес“ и „Чака пробив“; Kullamägi; GLB по тип; EP)."""
    b = brief or {}
    out = {s: {} for s in SCREENERS}
    trend = lambda c: ((c.get("tier") or {}).get("tier") == "trend")             # 04.12.2026 (пакет 30.11–04.12, А2): „Тренд без ръст“ не е предложение (OMC, LLY 01–03.12)
    for c in b.get("action") or []:
        if c.get("ticker") and not trend(c):
            out["canslim"][c["ticker"]] = {"status": "вход днес", "dist": None}
    for c in b.get("watchlist") or []:
        s = c.get("setup") or {}
        t = c.get("ticker")
        if not t or trend(c):
            continue
        if s.get("kind") == "below_pivot" and s.get("buy_stop") and not s.get("triggered"):
            d = (s["buy_stop"] / c["price"] - 1) * 100 if isinstance(c.get("price"), (int, float)) and c["price"] > 0 else None
            out["canslim"][t] = {"status": "близо до вход" if _near(d) else "чака пробив", "dist": None if d is None else round(d, 2)}
        elif s.get("kind") == "confirmed":
            out["canslim"][t] = {"status": "пробив", "dist": None}
    for c in b.get("qm_breakout") or []:
        t = c.get("ticker")
        if not t:
            continue
        d = c.get("pct_to_trigger")
        if not isinstance(d, (int, float)) and isinstance(c.get("trigger"), (int, float)) and isinstance(c.get("close"), (int, float)) and c["close"] > 0:
            d = (c["trigger"] / c["close"] - 1) * 100
        bo = c.get("book_open") or {}
        st = "в позиция" if bo.get("filled") else ("близо до вход" if _near(d) else "чака пробив")
        out["qm"][t] = {"status": st, "dist": None if not isinstance(d, (int, float)) else round(d, 2)}
        if bo.get("filled"):                                                     # 04.12.2026 (Б6): входът в книгата — денят и цената (LIVN 01.12: „днес в позиция“, а входът е от 30.11)
            out["qm"][t]["fill"] = {"date": bo.get("since"), "price": bo.get("price")}
    for c in b.get("glb_candidates") or []:
        t = c.get("ticker")
        if not t:
            continue
        key = "glb_momentum" if (c.get("glb_type") or "").lower().startswith("mom") else "glb_classic"
        # 17.12.2026 (пакет 17.12, Д3): пробивът е при затварянето на сесията „since“, входът — днес; до 17.12 „пробив днес“ (YUM 15.12: пробивът е от 14.12)
        sn = str(c.get("since_bar") or c.get("since") or "")
        brk = f"пробив {sn[8:10]}.{sn[5:7]}, вход днес" if len(sn) >= 10 else "пробив при последното затваряне, вход днес"
        out[key][t] = {"status": brk if c.get("sessions") == 1 else "над линията", "dist": c.get("pct_vs_line")}
    for r in ((b.get("qm_ep") or {}).get("rows")) or []:
        if r.get("ticker"):
            out["ep"][r["ticker"]] = {"status": "гап след затварянето", "dist": r.get("gap_pct")}
    return out


def history(today: str, n: int | None = None) -> list[tuple[str, dict]]:
    """[(дата, statuses(бриф))] за записаните брифове преди днес — от най-новия назад; нечетим — пропуснат."""
    files = sorted((p for p in config.DATA_DIR.glob("20[0-9][0-9]-[0-9][0-9]-[0-9][0-9].json") if p.stem < today), reverse=True)[:n or config.NOVELTY_HISTORY_BRIEFS]
    out = []
    for f in files:
        try:
            out.append((f.stem, statuses(json.loads(f.read_text(encoding="utf-8")))))
        except Exception as e:
            print(f"[novelty] {f.name}: {type(e).__name__}")
    return out


def classify(today: str, current: dict[str, dict], hist: list[tuple[str, dict]]) -> dict[str, dict]:
    """
    current — statuses() на днешните карти; hist — history(). → {скрийнър: {"items": {тикър: {status, dist, new, changed, first_seen, prev_status, label}}, "dropped": [тикъри]}}.
    first_seen — първият бриф от непрекъснатата поредица с тикъра в скрийнъра (до вчера); нов → днес. Чиста функция.
    """
    out = {}
    prev = hist[0][1] if hist else {s: {} for s in SCREENERS}
    for s in SCREENERS:
        items = {}
        for t, x in (current.get(s) or {}).items():
            first, pstat = today, None
            for d, st in hist:
                if t in (st.get(s) or {}):
                    first = d
                    if pstat is None:
                        pstat = st[s][t]["status"]
                else:
                    break
            in_prev = t in (prev.get(s) or {})
            new = not in_prev
            changed = in_prev and pstat is not None and pstat != x["status"]
            label = "нов днес" if new else (f"от {first[8:10]}.{first[5:7]} — {_status_text(x)}" if changed else None)
            items[t] = {**x, "new": new, "changed": changed, "first_seen": first, "prev_status": pstat, "label": label}
        dropped = sorted(t for t in (prev.get(s) or {}) if t not in (current.get(s) or {}))
        out[s] = {"items": items, "dropped": dropped}
    return out


def annotate(brief_parts: dict, today: str, hist: list[tuple[str, dict]] | None = None, tracker: dict | None = None) -> dict:
    """
    brief_parts — {"action", "watchlist", "qm_breakout", "glb_candidates", "qm_ep"} (днешните карти); слага card["novelty"] на картите и връща classify(...) за brief["novelty"].
    """
    hist = history(today) if hist is None else hist
    cur = statuses(brief_parts)
    res = classify(today, cur, hist)
    by = {}
    for s in SCREENERS:
        for t, v in res[s]["items"].items():
            by[(s, t)] = v
    for c in brief_parts.get("action") or []:
        if ("canslim", c.get("ticker")) in by:
            c["novelty"] = by[("canslim", c["ticker"])]
    for c in brief_parts.get("watchlist") or []:
        if ("canslim", c.get("ticker")) in by:
            c["novelty"] = by[("canslim", c["ticker"])]
    for c in brief_parts.get("qm_breakout") or []:
        if ("qm", c.get("ticker")) in by:
            c["novelty"] = by[("qm", c["ticker"])]
    for c in brief_parts.get("glb_candidates") or []:
        k = "glb_momentum" if (c.get("glb_type") or "").lower().startswith("mom") else "glb_classic"
        if (k, c.get("ticker")) in by:
            c["novelty"] = by[(k, c["ticker"])]
    for r in ((brief_parts.get("qm_ep") or {}).get("rows")) or []:
        if ("ep", r.get("ticker")) in by:
            r["novelty"] = by[("ep", r["ticker"])]
    out = {s: {"new": sorted(t for t, v in res[s]["items"].items() if v["new"] or v["changed"]),
               "old": sorted(t for t, v in res[s]["items"].items() if not (v["new"] or v["changed"])), "dropped": res[s]["dropped"],
               "prev_date": hist[0][0] if hist else None} for s in SCREENERS}           # 17.12.2026 (пакет 17.12, Д1): „от вчера“ само при вчерашен бриф
    try:                                                                                 # 17.12.2026 (пакет 17.12, Д2): причината на отпадналите — от книгите
        books = dropped_books({s: out[s]["dropped"] for s in SCREENERS}, tracker, today)
        for s, d in books.items():
            if d:
                out[s]["dropped_books"] = d
    except Exception as e:
        print(f"[novelty] книгите за отпадналите — пропуснати: {type(e).__name__}: {e}")
    return out


_BOOK_OF = {"qm": ("qm_breakout",), "glb_classic": ("glb_wish_high", "glb_wish"), "glb_momentum": ("glb_wish_high", "glb_wish")}
_DROP_FIELDS = ("category", "status", "signal_date", "entry_date", "valid_through", "resolution_date", "fill_date", "fill_price", "buy_stop", "dist_to_line_pct",
                "window_sessions", "exit_date", "hold_sessions")


def dropped_books(dropped: dict, tracker: dict | None = None, today: str | None = None) -> dict:
    """
    17.12.2026 (пакет 17.12, Д2): {скрийнър: {тикър: записът от книгата (само полетата за причината)}} за отпадналите от Kullamägi и GLB. До 17.12 „Отпаднаха“ казваше
    „няма данни — причината не е записана в брифа“ за ABNB (17.12; прозорецът за вход изтече на 16.12 без пробив), YUM (17.12; затвори под линията на 15.12), NUE (11.12),
    FERG (04.12, 10.12): обобщението на книгата в брифа пази само живите записи. Записът — последният по (сигнал, вход), без дубликатите (duplicate_of); при един и същи
    сигнал разрешеният (изход / изтекъл) пред чакащия без цена (фантомният втори запис на YUM от 15.12, пакет 17.12, А6). tracker — тестовете; иначе — файлът на книгите.
    """
    from src import backtest
    want = {s: set(ts or []) for s, ts in (dropped or {}).items() if s in _BOOK_OF and ts}
    if not want:
        return {}
    tr = backtest._load_tracker() if tracker is None else tracker
    out = {}
    for s, ts in want.items():
        recs = [r for cat in _BOOK_OF[s] for r in backtest.book_records(cat, tracker=tr) if r.get("ticker") in ts and not r.get("duplicate_of")
                and (not today or (r.get("signal_date") or "") < str(today)[:10])]
        best = {}
        for r in recs:
            key = (r.get("signal_date") or "", r.get("status") != "pending" or bool(r.get("fill_date")), r.get("entry_date") or "")
            if r["ticker"] not in best or key > best[r["ticker"]][0]:
                best[r["ticker"]] = (key, r)
        out[s] = {t: {k: v[1].get(k) for k in _DROP_FIELDS if v[1].get(k) is not None} for t, v in best.items()}
    return out

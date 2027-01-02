"""
Пълното преизчисляване в 15:05 (19.12.2026, пакет 19.12, Б3 — решено): когато сутрешният бриф е тръгнал БЕЗ дневния бар за последната сесия (Yahoo не го е обновил до 07:30 —
сглобен от 5-мин. за SPY / QQQ, а скрийнърите, картите и книгите по стария бар), до 15:05 Берлин барът вече го има. Тогава целият бриф върви наново — режимът, distribution days,
секторите, картите (CANSLIM, GLB, Kullamägi, EP) и книгите — преди отварянето (15:30), за да са по истинския бар.

Какво НЕ върви наново (KEEP_STEPS / KEEP_KEYS): новините, крипто, календарът, „Нощта“, „Данни вчера“, моделът — не зависят от бара; остават сутрешните. Без AI (ключът го няма в тази
задача); имейл — само от карето и само при смяна на режима (20.12.2026, preopen.regime_change). Put/Call — сутрешният (обемът на опциите преди отварянето вече може да е нулиран).

Книгите: застоялото утро записва в data/recompute_base.json състоянието ПРЕДИ записите си (save_base — книгите, престоят на режима, RS хистерезисът, дневникът на EP); тук то се връща и
денят се записва наново по истинския бар — сутрешните записи по стария бар не остават. 20.12.2026 (въпрос на Венци преди качването): три предпазителя —
  • без състояние за същия ден — НЕ се преизчислява (до 20.12 продължаваше от сутрешните книги: сутрешният запис оставаше, а новият със същия ключ се пропускаше);
  • второ сутрешно пускане в същия ден (begin_morning) тръгва от състоянието преди ПЪРВОТО, не от вече записаното от него;
  • stray_records — след записа всеки запис с днешна дата трябва да отговаря на карта от преизчисления бриф, със същите числа; иначе стъпката пропада и workflow-ът връща сутрешната версия.

  needed(brief)   — сутрешният бриф е по застоял бар и още не е преизчислен;
  begin_morning(day, stale) — от main.run сутринта, преди резолюцията на книгите: save_base в застоял ден, иначе остатъкът се маха;
  merge(new, old) — сутрешните части в новия бриф, цените на наблюдаваните и brief["recomputed"] (кога, защо, какво се промени);
  main()          — отделна стъпка в options_record.yml ПРЕДИ карето: прозорецът (window_reason; от 23.12 — 08:00–09:30 Ню Йорк, т.е. 14:05 Берлин) → барът дойде ли → main.run(recompute=…). Провал → стъпката в workflow-а връща
                    data/ и docs/ както са били, а карето казва, че брифът е останал по сглобения бар (note()).
"""
from __future__ import annotations

import datetime as dt
import json
import os
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
import config

BASE_NAME = "recompute_base.json"
STATE_FILES = ("backtest_tracker.json", "regime_override_state.json", "screener_rs_state.json", "ep_ah_log.json", "glb_state.json", "watchlist_expiry.json")
# Стъпките, които не зависят от дневния бар — стойността им е от сутрешния бриф (steps.KEEP: име → стойност)
KEEP_STEPS = {"model": None, "news": "news", "crypto": "crypto", "money_tile": "money_tile", "econ_yesterday": "econ_yesterday", "week_calendar": "week_calendar", "bls_key": "bls_key", "overnight": "overnight",
              "watch": "watch", "ins_watch": "insider_buying_watch_status", "splits_report": "splits_report",
              "robotics": "robotics", "biotech": "biotech", "company_tickers": "company_tickers"}   # 02.01.2027 (т. 35): тикърите — сутрешните
KEEP_KEYS = ("generated_utc", "news", "news_diag", "news_window", "news_terms_fixed", "crypto", "money_tile", "top_themes", "top_themes_more", "top_themes_notes", "week_calendar", "econ_yesterday", "bls_key", "overnight",
             "splits", "splits_report", "model_info", "ai_truncations", "ai_field_drops", "ai_field_subs", "ai_mixed_drops", "ai_spelling_fixes", "ai_usage", "watch_status",
             "insider_buying_watch_status", "watch_earnings")
KEEP_SOURCES = tuple(KEEP_STEPS) + ("news_sources", "fred_key", "ai", "translation", "email")      # банерите на запазените стъпки — сутрешните


def _dm(iso) -> str:
    s = str(iso or "")
    return f"{s[8:10]}.{s[5:7]}" if len(s) >= 10 else "?"


def needed(brief: dict | None) -> dict | None:
    """
    Сутрешният бриф е по застоял бар → {"expected", "data_from", "assembled"}; иначе (или вече преизчислен) None. Чиста функция.
    fixes-2812 (т. 1, 24.12.2026): и бриф, в който след попълването по тикър още над RECOMPUTE_UNIVERSE_STALE_SHARE от универса е по бар отпреди последната сесия
    (пробата — „наред“; 24.12: 197 от 917) → {"kind": "universe", "expected", "data_from", "assembled": False, "stale", "n", "tickers"}. Дали ще се преизчисли — решава
    main(): само с recompute_base за деня (сутринта, по новия код, го записва точно в този случай; брифът от 24.12 го няма → не).
    """
    b = brief or {}
    bf = b.get("bar_freshness") or {}
    if b.get("recomputed") or not bf.get("expected"):
        return None
    if bf.get("ok") is False:
        return {"expected": bf["expected"], "data_from": bf.get("data_from"), "assembled": bool(bf.get("assembled"))}
    u = bf.get("universe") or {}
    if u.get("n") and (u.get("share") or 0) > config.RECOMPUTE_UNIVERSE_STALE_SHARE:
        return {"kind": "universe", "expected": u.get("expected") or bf["expected"], "data_from": next(iter(u.get("by_date") or {}), None), "assembled": False,
                "stale": u.get("stale"), "n": u.get("n"), "tickers": list(u.get("stale_tickers") or [])}
    return None


def morning_why(n: dict | None) -> str:
    """Каква беше сутринта — за реда „Преизчислено …“ и бележката в 15:05: „Yahoo даваше до 14.12“ или „197 от 917 тикъра бяха по бара от 22.12“."""
    n = n or {}
    if n.get("kind") == "universe":
        return f"{n.get('stale')} от {n.get('n')} тикъра бяха по бара от {_dm(n.get('data_from'))}"
    return f"Yahoo даваше до {_dm(n.get('data_from'))}{'; SPY / QQQ — сглобени от 5-мин.' if n.get('assembled') else ''}"


def save_base(day: str, data_dir=None) -> bool:
    """Състоянието преди записите на застоялото утро (STATE_FILES) → data/recompute_base.json. Провал → False (преизчисляването тръгва от текущите книги)."""
    d = pathlib.Path(data_dir or config.DATA_DIR)
    try:
        files = {n: ((d / n).read_text(encoding="utf-8") if (d / n).exists() else None) for n in STATE_FILES}
        (d / BASE_NAME).write_text(json.dumps({"date": day, "files": files}, ensure_ascii=False), encoding="utf-8")
        return True
    except Exception as e:
        print(f"[recompute] състоянието преди застоялото утро не се записа: {type(e).__name__}: {e}")
        return False


def restore_base(day: str, data_dir=None) -> bool:
    """Връща STATE_FILES от data/recompute_base.json, ако е за днес; файлът се маха. False — няма такъв (книгите остават с днешните сутрешни записи)."""
    d = pathlib.Path(data_dir or config.DATA_DIR)
    p = d / BASE_NAME
    try:
        base = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
        if base.get("date") != day:
            return False
        for n, txt in (base.get("files") or {}).items():
            if n not in STATE_FILES:
                continue
            if txt is None:
                (d / n).unlink(missing_ok=True)
            else:
                (d / n).write_text(txt, encoding="utf-8")
        p.unlink()
        return True
    except Exception as e:
        print(f"[recompute] състоянието преди утрото не се върна: {type(e).__name__}: {e}")
        return False


def has_base(day: str, data_dir=None) -> bool:
    """Има ли състояние отпреди утрото за деня — с книгите вътре (20.12.2026)."""
    try:
        b = json.loads((pathlib.Path(data_dir or config.DATA_DIR) / BASE_NAME).read_text(encoding="utf-8"))
        return b.get("date") == day and "backtest_tracker.json" in (b.get("files") or {})
    except Exception:
        return False


SNAPSHOT: dict = {}                     # fixes-2812 (т. 1): състоянието преди утрото — в паметта; записва се като recompute_base, ако след скенерите универсът е застоял


def snapshot(day: str, data_dir=None) -> None:
    """Състоянието преди записите на утрото (STATE_FILES) — в паметта. Не вдига: провал → без снимка (тогава и без преизчисляване по универса)."""
    SNAPSHOT.clear()
    d = pathlib.Path(data_dir or config.DATA_DIR)
    try:
        SNAPSHOT.update(date=day, files={n: ((d / n).read_text(encoding="utf-8") if (d / n).exists() else None) for n in STATE_FILES})
    except Exception as e:
        SNAPSHOT.clear()
        print(f"[recompute] снимката преди утрото не се направи: {type(e).__name__}: {e}")


def commit_snapshot(day: str, data_dir=None) -> bool:
    """Снимката от begin_morning → data/recompute_base.json (за 14:05). Без снимка за деня / провал → False (тогава 14:05 не преизчислява)."""
    if SNAPSHOT.get("date") != day or "files" not in SNAPSHOT:
        return False
    try:
        (pathlib.Path(data_dir or config.DATA_DIR) / BASE_NAME).write_text(json.dumps({"date": day, "files": SNAPSHOT["files"]}, ensure_ascii=False), encoding="utf-8")
        return True
    except Exception as e:
        print(f"[recompute] състоянието преди утрото не се записа: {type(e).__name__}: {e}")
        return False


def begin_morning(day: str, stale: bool) -> None:
    """
    Сутрешният бриф, преди записите в книгите (main.run). Второ пускане в същия ден след застояло утро → първо се връща състоянието преди ПЪРВОТО (20.12.2026 — иначе
    save_base би записал вече пипнатите книги като „преди утрото“, а пресен втори run би оставил записите по стария бар). Застоял ден → save_base, иначе — остатъкът се маха.
    """
    if has_base(day):
        print(f"[recompute] второ пускане за {day} след застояло утро — книгите тръгват от състоянието преди първото: {'да' if restore_base(day) else 'НЕ (не се върна)'}")
    if stale and config.ENABLE_RECOMPUTE:
        save_base(day)
    else:
        drop_base()
        if config.ENABLE_RECOMPUTE:
            snapshot(day)                                                       # fixes-2812 (т. 1): универсът може да се окаже застоял едва след скенерите


def stray_records(tracker: dict | None, brief: dict | None, expired=()) -> list[str]:
    """
    20.12.2026: след преизчисляването — записите с днешна дата, които НЕ отговарят на карта от новия бриф (останали от сутринта) или са с други числа от нейните.
    expired — картите, чийто срок в Watchlist изтече в същото пускане (записват се, но не се показват). → ["USFD (Buy-stop): стоп 106.56 ≠ 106.61 на картата", …];
    празно — наред (историята 08.10–18.12: 52 брифа, 165 записа — 0 фалшиви). Чиста функция.
    """
    b = brief or {}
    day = str(b.get("date") or "")[:10]
    plans = {"action": {c.get("ticker"): c.get("plan") or {} for c in b.get("action") or []},
             "buystop": {c.get("ticker"): c.get("plan_preview") or {} for c in b.get("watchlist") or []},
             "qm_breakout": {c.get("ticker"): None for c in b.get("qm_breakout") or []},
             "glb_wish": {c.get("ticker"): None for c in b.get("glb_wish") or []}, "glb_wish_high": {c.get("ticker"): None for c in b.get("glb_wish_high") or []}}
    out = []
    for r in (tracker or {}).values():
        if not isinstance(r, dict) or str(r.get("entry_date") or "")[:10] != day:
            continue
        cat = r.get("category") or "action"
        cards = plans.get(cat)
        if cards is None:
            continue
        who = f"{r.get('ticker')} ({_BOOKS.get(cat, cat)})"
        if r.get("ticker") not in cards:
            if r.get("ticker") in set(expired):
                continue
            out.append(f"{who}: няма карта в преизчисления бриф")
            continue
        for k, w in (("buy_stop", "ниво"), ("plan_stop_loss", "стоп")):
            mine, card = r.get(k), (cards[r["ticker"]] or {}).get("stop_loss" if k == "plan_stop_loss" else k)
            if mine is not None and card is not None and abs(float(mine) - float(card)) > 0.005:
                out.append(f"{who}: {w} {mine} ≠ {card} на картата")
    return sorted(out)


def drop_base(data_dir=None) -> None:
    """Обикновено утро: остатък от предишен застоял ден (непреизчислен) не се пази."""
    try:
        (pathlib.Path(data_dir or config.DATA_DIR) / BASE_NAME).unlink(missing_ok=True)
    except Exception:
        pass


def _cards(b: dict | None) -> dict[str, set]:
    b = b or {}
    g = lambda rows: {c.get("ticker") for c in rows or [] if c.get("ticker")}
    return {"CANSLIM": g(b.get("action")) | g(b.get("watchlist")), "Kullamägi": g(b.get("qm_breakout")), "GLB": g(b.get("glb_candidates")), "EP": g((b.get("qm_ep") or {}).get("rows"))}


_BOOKS = {"action": "Action", "buystop": "Buy-stop", "qm_breakout": "Kullamägi", "glb_wish": "GLB (close)", "glb_wish_high": "GLB по Уиш"}


def book_changes(before: dict | None, after: dict | None) -> list[str]:
    """Разликата между книгите сутринта и след преизчисляването (tracker {ключ: запис}) → редове по книга: нови, отпаднали, сменен статус. Чиста функция."""
    a, b = before or {}, after or {}
    tag = lambda r: f"{r.get('ticker')} ({_dm(r.get('signal_date') or r.get('brief_date') or r.get('entry_date'))})"
    out: dict[str, dict] = {}
    for k in sorted(set(a) | set(b)):
        r = b.get(k) or a.get(k)
        if not isinstance(r, dict) or not r.get("ticker"):
            continue
        s = out.setdefault(_BOOKS.get(r.get("category") or "action", str(r.get("category"))), {"нови": [], "отпаднали": [], "сменен статус": []})
        if k not in a:
            s["нови"].append(tag(r))
        elif k not in b:
            s["отпаднали"].append(tag(r))
        elif (a[k].get("status"), a[k].get("entry_price")) != (b[k].get("status"), b[k].get("entry_price")):
            s["сменен статус"].append(f"{r.get('ticker')} ({a[k].get('status')} → {b[k].get('status')})")
    return [f"{bk}: " + "; ".join(f"{w} {', '.join(v)}" for w, v in s.items() if v) for bk, s in out.items() if any(s.values())]


def changes(old: dict, new: dict, books: list[str] | None = None) -> list[str]:
    """Какво се промени спрямо сутрешния бриф — редове от кода (режим, distribution days, карти, книги); без промяна — казва го. Чиста функция."""
    out = []
    r0, r1 = (old.get("thermometer") or {}).get("regime"), (new.get("thermometer") or {}).get("regime")
    out.append(f"режим {r0} → {r1}" if r0 != r1 else f"режим {r1} (без промяна)")
    dd = lambda b: {k: (b.get("distribution_days") or {}).get(f"{k.lower()}_count") for k in ("SPY", "QQQ")}
    d0, d1 = dd(old), dd(new)
    if d0 != d1:
        out.append("distribution days " + ", ".join(f"{k} {d0[k] if d0[k] is not None else '?'} → {d1[k] if d1[k] is not None else '?'}" for k in d1 if d0[k] != d1[k]))
    c0, c1 = _cards(old), _cards(new)
    for k in c1:
        plus, minus = sorted(c1[k] - c0[k]), sorted(c0[k] - c1[k])
        if plus or minus:
            out.append(f"{k}: " + "; ".join(x for x in (f"нови {', '.join(plus)}" if plus else "", f"отпаднали {', '.join(minus)}" if minus else "") if x))
    if c0 == c1:
        out.append("картите са същите")
    return out + [f"книга {x}" for x in (books if books else [])] + ([] if books else ["книгите — без промяна"] if books is not None else [])


_MAIN_SCANNERS = (("canslim", "CANSLIM"), ("qm", "Kullamägi"), ("ep", "EP"), ("glb", "GLB"))


def main_cards(b: dict | None) -> dict[str, list[str]]:
    """
    23.12.2026 (пакет 23.12-б, т. 4): плочките, които главната показва (main_page.scanners — новите тикъри и пробивите днес) → {скенер: [тикъри]}.
    _cards гледа всички карти (CANSLIM = action ∪ watchlist): REGN беше в watchlist и сутринта (too_wide), затова „картите са същите“, а на главната се появи.
    """
    from src import main_page
    sc = main_page.scanners(b or {})
    return {name: [t["ticker"] for t in (sc.get(k) or {}).get("tiles") or [] if t.get("ticker")] for k, name in _MAIN_SCANNERS}


def main_diff(old: dict, new: dict) -> dict:
    """{"new": [{"ticker", "screener"}], "dropped": [...]} — плочките на главната след преизчисляването спрямо сутринта; паднало подреждане → {"error": …}."""
    try:
        a, b = main_cards(old), main_cards(new)
    except Exception as e:
        print(f"[recompute] плочките на главната: {type(e).__name__}: {e}")
        return {"error": type(e).__name__}
    return {"new": [{"ticker": t, "screener": s} for s in b for t in b[s] if t not in a.get(s, [])],
            "dropped": [{"ticker": t, "screener": s} for s in a for t in a[s] if t not in b.get(s, [])]}


def merge(new: dict, old: dict, *, now_utc=None, books_before: dict | None = None, books_after: dict | None = None, facts_fn=None) -> dict:
    """
    Новият бриф + сутрешните части, които не зависят от бара (KEEP_KEYS), банерите на запазените стъпки и цените на наблюдаваните по новия бар. new["recomputed"] — кога, за коя сесия,
    какво се промени. Мутира и връща new.
    """
    for k in KEEP_KEYS:
        if k in old:
            new[k] = old[k]
    ours = lambda w: str(w.get("source") or "").split(":")[0] in KEEP_SOURCES
    new["data_warnings"] = [w for w in old.get("data_warnings") or [] if ours(w)] + [w for w in new.get("data_warnings") or [] if not ours(w)]
    rows = [r for r in old.get("watch") or []]
    try:
        from src import watch_monitor as wm
        us = [r["ticker"] for r in rows if not wm.is_foreign(r.get("ticker"))]
        fx = (facts_fn or wm.facts)(us) if us else {}
        for r in rows:
            p = (fx.get(r.get("ticker")) or {}).get("price")
            if p:
                r.setdefault("facts", {})["price"] = p
    except Exception as e:
        print(f"[recompute] цените на наблюдаваните остават сутрешните: {type(e).__name__}: {e}")
    new["watch"] = rows
    at = (now_utc or dt.datetime.now(dt.timezone.utc))
    from src import preopen
    when = preopen._ny(at).tz_convert("Europe/Berlin").strftime("%H:%M")
    bf = old.get("bar_freshness") or {}
    ch = changes(old, new, book_changes(books_before, books_after) if books_before is not None else None)
    new["recomputed"] = {"at": when, "session": bf.get("expected"), "morning_data_from": bf.get("data_from"), "morning_assembled": bool(bf.get("assembled")),
                         "morning_regime": (old.get("thermometer") or {}).get("regime"), "changes": ch,
                         "text": f"Преизчислено в {when} с дневния бар за {_dm(bf.get('expected'))} (сутринта {morning_why(needed({'bar_freshness': bf}) or {'data_from': bf.get('data_from'), 'assembled': bf.get('assembled')})}"
                                 f"). Промени: {' · '.join(ch)}. Новините и календарът са сутрешните.",
                         "main": main_diff(old, new)}                                # 23.12.2026 (т. 4): плочките на главната — за реда „↻ Преизчислено …“ и знака
    return new


def books_now() -> dict | None:
    """Книгите в момента (за сравнението преди / след преизчисляването); изключен backtest → None."""
    from src import backtest
    return backtest._load_tracker() if config.ENABLE_BACKTEST else None


def note(brief: dict | None) -> str | None:
    """
    За карето в 15:05: преизчислен → None (брифът сам го казва); застоял и НЕпреизчислен → защо (RECOMPUTE_WHY / RECOMPUTE_OUTCOME от предишната стъпка на workflow-а); обикновен ден → None.
    """
    n = needed(brief)
    if not n:
        return None
    why = (os.getenv("RECOMPUTE_WHY") or "").strip()
    if not why:
        oc = (os.getenv("RECOMPUTE_OUTCOME") or "").strip()
        why = "преизчисляването пропадна или не стигна времето" if oc and oc != "success" else "преизчисляването не тръгна"
    if n.get("kind") == "universe":
        return (f"Сутрешният бриф е с {n.get('stale')} от {n.get('n')} тикъра по бара от {_dm(n.get('data_from'))} (Yahoo нямаше {_dm(n['expected'])} за тях) и преди "
                f"отварянето не е преизчислен: {why}. Картите и книгите са сутрешните.")
    return (f"Сутрешният бриф е по {'сглобен' if n['assembled'] else 'стар'} бар (няма дневния за {_dm(n['expected'])}) и преди отварянето не е преизчислен: {why}. "
            "Режимът, картите и книгите са сутрешните.")


def _output(**kv) -> None:
    p = os.getenv("GITHUB_OUTPUT")
    if p:
        with open(p, "a", encoding="utf-8") as f:
            for k, v in kv.items():
                f.write(f"{k}={str(v).replace(chr(10), ' ')}\n")


def keep_values(brief: dict) -> dict:
    """Стойностите на запазените стъпки (steps.KEEP). „model“ — сутрешният избор. Чиста функция."""
    out = {name: brief.get(key) for name, key in KEEP_STEPS.items() if key}
    out["model"] = {"model": config.CLAUDE_MODEL, "source": "static", "rejected": None, "rejected_reason": "", "banner": {}, **(brief.get("model_info") or {})}
    return out


def prepare(old: dict, day: str, now) -> dict:
    """
    Преди main.run: запазените стъпки, заглавията на утрото (груповото движение ги чете), сутрешният Put/Call, книгите и престоят — от състоянието преди застоялото утро; сутрешният
    бриф се маха от data/ (иначе се чете като предишен и захранва книгите с картите по стария бар). → аргументът recompute на main.run.
    """
    import copy
    from src import steps, news_aggregator, thermometer, backtest, preopen
    steps.KEEP.clear()
    steps.KEEP.update(keep_values(old))
    news_aggregator.LAST_RAW[:] = preopen.morning_pool(old)
    pc = next((i for i in (old.get("thermometer") or {}).get("indicators") or [] if str(i.get("name", "")).startswith("Put/Call")), None)
    if pc:
        thermometer.market_put_call = lambda today=None: copy.deepcopy(pc)
    books = books_now()
    if not restore_base(day):                                                       # 20.12.2026: до тук се стига само с has_base — провал при четене / запис
        raise RuntimeError("състоянието на книгите отпреди утрото не се върна")
    print("[recompute] книгите: от състоянието преди сутрешния бриф")
    (config.DATA_DIR / f"{day}.json").unlink(missing_ok=True)
    page = config.DOCS_DIR / "index.html"
    gen = preopen.morning_generated(page.read_text(encoding="utf-8") if page.exists() else None)
    return {"brief": old, "day": day, "now": now, "books": books, "generated": gen}


def window_reason(now_utc) -> str | None:
    """
    23.12.2026 (пакет 23.12-б, т. 3): прозорецът на преизчисляването — ден със сесия, от config.RECOMPUTE_START_NY (08:00) до отварянето (PREOPEN_OPEN_NY, 09:30
    Ню Йорк). Пусканията на cron-job.org (14:05 и 15:05 Берлин): в обикновените седмици 14:05 = 08:05 Ню Йорк — тогава (карето прескача, излиза навреме в 15:05);
    15:05 = 09:05 — само ако в 14:05 не е станало (needed() вижда brief["recomputed"]; барът още го нямаше; пускането пропадна). В седмиците с разминаване на лятното
    време 14:05 = 09:05 — преизчисляването и карето в едно пускане (както до 23.12), 15:05 = 10:05 — след отварянето, нищо. None — в прозореца; иначе защо не.
    """
    import pandas as pd
    from src import sessions
    t = pd.Timestamp(now_utc)
    ny = (t.tz_localize("UTC") if t.tzinfo is None else t).tz_convert("America/New_York")
    if not sessions.is_session(ny.date()):
        return f"{ny.strftime('%d.%m')} не е сесия на NYSE"
    hm = (ny.hour, ny.minute)
    if hm >= tuple(map(int, config.PREOPEN_OPEN_NY.split(":"))):
        return f"{ny.strftime('%H:%M')} Ню Йорк — след отварянето ({config.PREOPEN_OPEN_NY})"
    if hm < tuple(map(int, config.RECOMPUTE_START_NY.split(":"))):
        return f"{ny.strftime('%H:%M')} Ню Йорк — преди прозореца ({config.RECOMPUTE_START_NY}–{config.PREOPEN_OPEN_NY})"
    return None


def main(now_utc=None, run_fn=None, probe_fn=None) -> int:
    """Входната точка (options_record.yml, преди карето). 0 — готово или няма нужда; 1 — провал (workflow-ът връща data/ и docs/)."""
    from src import preopen, bar_freshness
    now = now_utc or dt.datetime.now(dt.timezone.utc)
    if not config.ENABLE_RECOMPUTE:
        return 0
    why_not = window_reason(now)                                                     # 23.12.2026 (т. 3): до 23.12 — preopen.skip_reason (прозорецът на карето)
    if why_not:
        print(f"[recompute] извън прозореца — {why_not}; пропуска се")
        return 0
    day = preopen._ny(now).date().isoformat()
    bp = config.DATA_DIR / f"{day}.json"
    try:
        old = json.loads(bp.read_text(encoding="utf-8")) if bp.exists() else {}
    except Exception as e:
        print(f"::warning::[recompute] сутрешният бриф не се прочете ({type(e).__name__})")
        return 0
    n = needed(old)
    if not n:
        print(f"[recompute] не е нужно: {'няма сутрешен бриф' if not old else 'вече е преизчислен' if old.get('recomputed') else 'сутрешният бриф е по пресен дневен бар'}")
        return 0
    if n.get("kind") == "universe" and not has_base(day):                         # fixes-2812 (т. 1): без състоянието отпреди утрото — дори не се пита Yahoo
        why = "липсва състоянието на книгите отпреди сутрешния бриф"
        print(f"::warning::[recompute] сутринта {morning_why(n)}; {why} — сутрешният бриф остава")
        _output(done=0, why=why)
        return 0
    try:
        if n.get("kind") == "universe":
            pr = (probe_fn or bar_freshness.probe_tickers)(n["expected"], n.get("tickers") or [], n.get("n"))
        else:
            pr = (probe_fn or bar_freshness.probe_both)(dt.date.fromisoformat(day))   # 23.12.2026 (А5): и отделната заявка само за деня
    except Exception as e:
        pr = {"ok": None, "error": type(e).__name__}
    if not pr.get("ok"):
        why = f"Yahoo още няма дневния бар за {_dm(n['expected'])}" if pr.get("ok") is False else f"Yahoo не отговори ({pr.get('error') or 'неизвестна причина'})"
        print(f"::warning::[recompute] {why} — сутрешният бриф остава")
        _output(done=0, why=why)
        return 0
    if not has_base(day):                                                           # 20.12.2026: без него сутрешните записи биха останали в книгите до новите
        why = "липсва състоянието на книгите отпреди сутрешния бриф"
        print(f"::warning::[recompute] {why} — сутрешният бриф остава")
        _output(done=0, why=why)
        return 0
    print(f"[recompute] дневният бар за {_dm(n['expected'])} вече го има — пълно преизчисляване")
    if run_fn is None:
        from src import main as _m
        run_fn = _m.run
    from src import steps
    try:
        out = run_fn(recompute=prepare(old, day, now))
    finally:
        steps.KEEP.clear()
    if not (out or {}).get("recomputed"):
        print("::error::[recompute] преизчисляването не завърши")
        return 1
    from src import watchlist_expiry
    bad = stray_records(books_now(), out, watchlist_expiry.LAST_EXPIRED) if config.ENABLE_BACKTEST else []
    if bad:                                                                         # 20.12.2026: workflow-ът връща data/ и docs/ — по-добре целият сутрешен бриф, отколкото смесени книги
        print(f"::error::[recompute] в книгите има записи, които не са от преизчисления бриф: {'; '.join(bad)}")
        _output(done=0, why="в книгите останаха записи по стария бар")
        return 1
    print(f"[recompute] {out['recomputed']['text']}")
    _output(done=1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

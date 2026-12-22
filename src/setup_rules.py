"""
Техническа класификация на сетъп — чист код, без AI и без мрежа (пакет 1, т.1).

Въпросът тук е "пробил ли е, и може ли да се купи", не "добра ли е акцията":
  • pivot  = най-високият High на базата БЕЗ последните N бара (screener.compute_pivot);
  • confirmed  — close СТРОГО над pivot, не повече от +BUYABLE_ZONE_MAX_PCT над него,
                 и обем >= BREAKOUT_VOLUME_MULT × среден 50д → единственото, което
                 може да стане Action;
  • no_volume  — над pivot (в buyable zone), но без обем → Watchlist, чака потвърждение;
  • below_pivot — под pivot (или точно на него) → Watchlist с buy-stop ниво = pivot;
  • extended   — над pivot × (1 + BUYABLE_ZONE_MAX_PCT%) → не се гони, чака pullback;
  • too_wide   — структурният стоп (най-ниският Low на последните 15 бара −1%) е повече
                 от STOP_REJECT_STRUCT_RISK_PCT% под входа → не е Action, колкото и
                 чист да е пробивът (пакет 1, т.3); има предимство пред останалите
                 причини, защото не се оправя с изчакване на pullback или обем.

Решението е на кода: main.apply_hard_rules() връща във Watchlist всяко Action,
което не е `eligible`, независимо от AI класификацията (кодът има последната дума).

Ценови сравнения са на цента (цени и pivot са закръглени до 2 знака, tick = $0.01):
close == pivot НЕ е пробив; close == pivot×1.05 (закръглено) още е в buyable zone.
"""
from __future__ import annotations
import datetime as dt

import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
import config


# ──────────────────────────────────────────────────────────────────────────
# Търговски сесии (за "валиден до")
# ──────────────────────────────────────────────────────────────────────────
# 20.10.2026 (етап 3, част Б): сесиите са в src/sessions.py — тук са старите имена (ползват се навсякъде)
from src import sessions as _sessions

_as_date = _sessions.as_date
is_session = _sessions.is_session
# С1 (10.10.2026): брой NYSE сесии СТРОГО между last_date и today (без двата края) — последният бар от предишната сесия → 0; днешната сесия не се брои
sessions_between = _sessions.sessions_between


def is_stale_daily(last_date, today=None) -> bool:
    """С1: дневна серия е застояла при повече от config.STALENESS_MAX_LAG_SESSIONS пропуснати NYSE сесии."""
    return sessions_between(last_date, today or dt.date.today()) > config.STALENESS_MAX_LAG_SESSIONS


def session_window(brief_date, sessions: int | None = None) -> list[dt.date]:
    """
    Първите `sessions` търговски сесии, ВКЛЮЧИТЕЛНО сесията на брифа (брифът е
    в 05:30 UTC, преди US отваряне — сесията на деня на брифа е първата, в която
    може да се търгува). Събота/неделя/празник → следващата търговска сесия.
    """
    return _sessions.session_window(brief_date, sessions if sessions is not None else config.BUY_STOP_WINDOW_SESSIONS)


next_weekday = _sessions.next_weekday


def market_calendar_note(today) -> str | None:
    """
    16.10.2026 (В2б, трети преглед): ред в брифа за календара на NYSE — днес ранно затваряне; следващият работен ден (утре или в понеделник, ако днес е петък) е празник или с
    ранно затваряне (config.NYSE_HOLIDAYS / NYSE_EARLY_CLOSES). Без такова → None. Чиста функция.
    """
    t = _as_date(today)
    nxt = next_weekday(t)
    when = "В понеделник" if t.weekday() == 4 else "Утре"
    dm = f"{nxt.day:02d}.{nxt.month:02d}"
    parts = []
    ec_today = config.NYSE_EARLY_CLOSES.get(t.isoformat())
    if ec_today:
        h, m = (int(x) for x in ec_today.split(":"))
        parts.append(f"Днес борсата затваря рано — в {ec_today} ET ({ny_time_in_berlin(t, h, m)}).")
    if nxt.isoformat() in config.NYSE_HOLIDAYS:
        parts.append(f"{when} ({dm}) борсата няма да работи — празник в САЩ.")
    elif config.NYSE_EARLY_CLOSES.get(nxt.isoformat()):
        ec = config.NYSE_EARLY_CLOSES[nxt.isoformat()]
        h, m = (int(x) for x in ec.split(":"))
        parts.append(f"{when} ({dm}) борсата затваря рано — в {ec} ET ({ny_time_in_berlin(nxt, h, m)}).")
    return " ".join(parts) or None


def ny_time_in_berlin(day, hour: int, minute: int = 0) -> str:
    """
    16.10.2026: час по Ню Йорк в даден ден, преведен в берлинско време с етикета ("15:30 CEST"). Твърдото "15:30 CEST" беше грешно в седмицата 25.10–01.11 (Европа вече на зимно, САЩ още
    на лятно време → 14:30 CET) и цялата зима ("CET"). Без tz база → "HH:MM ET" (честно, без превод).
    """
    d = _as_date(day)
    try:
        from zoneinfo import ZoneInfo
        t = dt.datetime(d.year, d.month, d.day, hour, minute, tzinfo=ZoneInfo("America/New_York")).astimezone(ZoneInfo("Europe/Berlin"))
        return f"{t:%H:%M} {t.tzname()}"
    except Exception:
        return f"{hour:02d}:{minute:02d} ET"


def valid_through(brief_date, sessions: int | None = None) -> str:
    return session_window(brief_date, sessions)[-1].isoformat()


def max_chase(pivot: float) -> float:
    """Най-високата цена, при която входът още е в buyable zone (pivot +5%)."""
    return round(pivot * (1 + config.BUYABLE_ZONE_MAX_PCT / 100), 2)


def stop_text(struct_stop: float, entry_ref: float | None = None, stop: float | None = None) -> str:
    """
    11.12.2026 (пакет 11.12, В1): с входа — кой е кой: „структурен $227.15 · 8% под входа $230.96 → стоп $230.96 (по-високото; при вход над $251.04 — 8% под реалния вход)“
    (реално 11.12: вход buy-stop $251.04). „Стоп: $227.15 или 8% под цената на влизане — по-високото“ объркваше — $227.15 не е стопът. Без входа — старият текст.
    06.11.2026 (пакет 05–06.11, т. 1, решение след прегледа): стопът се определя при входа — по-високото от структурния и STOP_MAX_PCT% под реалната цена на влизане (правилото на О'Нийл „7–8% под цената, на която си купил“).
    Това е текстът на картата; реалният стоп на записа в книгите — trade_sim.fill_stop.
    """
    if isinstance(entry_ref, (int, float)) and entry_ref > 0:
        floor = round(entry_ref * (1 - config.STOP_MAX_PCT / 100), 2)
        stop = stop if isinstance(stop, (int, float)) else max(struct_stop, floor)
        return (f"структурен ${struct_stop:.2f} · {config.STOP_MAX_PCT:g}% под входа ${floor:.2f} → стоп ${stop:.2f} "
                f"(по-високото; при вход над ${entry_ref:.2f} — {config.STOP_MAX_PCT:g}% под реалния вход)")
    return f"стоп: ${struct_stop:.2f} или {config.STOP_MAX_PCT:g}% под цената на влизане — по-високото"


# ──────────────────────────────────────────────────────────────────────────
# Стоп (споделено между класификацията и sizing.position_plan_v2)
# ──────────────────────────────────────────────────────────────────────────
def stop_levels(struct_low, entry_ref) -> dict | None:
    """
    Структурен стоп = struct_low × (1 − STOP_STRUCT_BUFFER_PCT%); реалният стоп е
    най-много STOP_MAX_PCT% под входа. `too_wide` = СТРУКТУРНИЯТ риск (преди таванa)
    е над STOP_REJECT_STRUCT_RISK_PCT% (строго по-голям; точно на прага е допустим).
    None без валиден struct_low (нестандартен път/тестови данни) — графейсфул.
    """
    if not isinstance(struct_low, (int, float)) or not isinstance(entry_ref, (int, float)):
        return None
    if struct_low <= 0 or entry_ref <= 0 or struct_low > entry_ref:
        return None                               # low над входа е невъзможен (счупени данни)
    struct_stop = struct_low * (1 - config.STOP_STRUCT_BUFFER_PCT / 100)
    if struct_stop >= entry_ref:                  # дегенерирано: стопът не е под входа
        return None
    struct_risk = (entry_ref - struct_stop) / entry_ref * 100
    floor = entry_ref * (1 - config.STOP_MAX_PCT / 100)
    stop = max(struct_stop, floor)
    return {"struct_low": round(float(struct_low), 2), "struct_stop": round(struct_stop, 2),
            "struct_risk_pct": round(struct_risk, 2), "stop": round(stop, 2),
            "stop_capped": struct_stop < floor,
            "risk_pct": round((entry_ref - stop) / entry_ref * 100, 2),
            "too_wide": struct_risk > config.STOP_REJECT_STRUCT_RISK_PCT}


# ──────────────────────────────────────────────────────────────────────────
# Класификация
# ──────────────────────────────────────────────────────────────────────────
def _volume_ok(c: dict) -> bool:
    if "breakout_volume" in c:
        return bool(c["breakout_volume"])
    vr = c.get("volume_ratio")
    return isinstance(vr, (int, float)) and vr >= config.BREAKOUT_VOLUME_MULT


def half_session(c: dict, today=None) -> dict | None:
    """
    10.12.2026 (пакет 10.12, Б6): последният дневен бар на картата е от съкратена сесия (27.11, 24.12 — до 13:00 Ню Йорк) → {"date", "close"}; иначе None. Барът — c["bar_date"],
    ако го има, иначе сесията преди деня на брифа (сутрешният бриф вижда завършения бар). Чиста функция (sessions).
    """
    from src import sessions
    try:
        d = dt.date.fromisoformat(str(c.get("bar_date"))[:10]) if c.get("bar_date") else sessions.prev_session(today if isinstance(today, dt.date) else dt.date.fromisoformat(str(today)[:10]))
        ec = sessions.early_close(d)
        return {"date": d.isoformat(), "close": ec} if ec else None
    except Exception:
        return None


def volume_day_of(c: dict, today=None) -> dict | None:
    """22.12.2026 (пакет 22.12, Е5): последният бар на картата (както half_session) е в ден с надут обем — sessions.volume_day; иначе None."""
    from src import sessions
    try:
        d = dt.date.fromisoformat(str(c.get("bar_date"))[:10]) if c.get("bar_date") else sessions.prev_session(today if isinstance(today, dt.date) else dt.date.fromisoformat(str(today)[:10]))
        return sessions.volume_day(d)
    except Exception:
        return None


def classify_setup(c: dict, today=None) -> dict:
    """
    Връща {kind, eligible, gate, pct_from_pivot, volume_ok, buy_stop, max_chase,
           valid_through, trigger_text}. Без price/pivot → kind "no_data" (не е Action).
    """
    today = today or dt.date.today()
    price, pivot = c.get("price"), c.get("pivot")
    vr = c.get("volume_ratio")
    out = {"kind": "no_data", "eligible": False, "gate": "no_data",
           "pct_from_pivot": c.get("pct_from_pivot"), "volume_ok": _volume_ok(c),
           "buy_stop": None, "max_chase": None, "valid_through": None,
           "struct_stop": None, "struct_risk_pct": None, "stop": None, "risk_pct": None,
           "trigger_text": "Няма данни за цена/pivot — не може да се прецени пробив."}
    if not isinstance(price, (int, float)) or not isinstance(pivot, (int, float)) or pivot <= 0:
        return out

    pct = (price / pivot - 1) * 100
    chase = max_chase(pivot)
    through = valid_through(today)
    mult = config.BREAKOUT_VOLUME_MULT
    vol_txt = f"{vr:.2f}×" if isinstance(vr, (int, float)) else "?"
    out.update({"pct_from_pivot": round(pct, 2), "max_chase": chase, "valid_through": through})

    # референтен вход за риска: сигналният close при пробив, buy-stop нивото под pivot
    stop = stop_levels(c.get("struct_low"), max(price, pivot))
    if stop:
        out.update(struct_stop=stop["struct_stop"], struct_risk_pct=stop["struct_risk_pct"],
                   stop=stop["stop"], risk_pct=stop["risk_pct"])

    if stop and stop["too_wide"]:
        also = ""
        if price > chase:
            also = f" Също extended: {pct:+.1f}% над pivot ${pivot:.2f}."
        elif price > pivot and not out["volume_ok"]:
            also = f" Също без обем ({vol_txt} < {mult:g}×)."
        out.update(kind="too_wide", gate="too_wide", trigger_text=(
            f"Твърде разтегнато: стопът под {config.STOP_STRUCT_LOOKBACK_BARS}-барния low "
            f"(${stop['struct_low']:.2f} −{config.STOP_STRUCT_BUFFER_PCT:g}% = ${stop['struct_stop']:.2f}) "
            f"е {stop['struct_risk_pct']:.1f}% под входа (> {config.STOP_REJECT_STRUCT_RISK_PCT:g}%) — "
            f"не се купува, докато базата не се стегне.{also}"))
    elif price > chase:
        out.update(kind="extended", gate="extended", trigger_text=(
            f"Extended: {pct:+.1f}% над pivot ${pivot:.2f} (над +{config.BUYABLE_ZONE_MAX_PCT:g}%, "
            f"таван за вход ${chase:.2f}) — не се гони; чака pullback към pivot."))
    elif price > pivot:
        if out["volume_ok"]:
            out.update(kind="confirmed", eligible=True, gate=None, trigger_text=(
                f"Потвърден пробив: close ${price:.2f} над pivot ${pivot:.2f} ({pct:+.1f}%), "
                f"обем {vol_txt} ≥ {mult:g}× — купува се до ${chase:.2f}."))
            vd = volume_day_of(c, today)                                              # 22.12.2026 (пакет 22.12, Е5): CSCO 18.12 — 3.8× в деня на тримесечния падеж
            if vd:
                out["volume_day"] = vd
                out["trigger_text"] += f" ⚠ {_dm(vd['date'])} е {vd['text']} — {config.VOLUME_DAY_NOTE}."
        else:
            hs = half_session(c, today)                                               # 10.12.2026 (пакет 10.12, Б6): OMC 30.11 — 0.45× от 27.11 до 13:00
            if hs:
                out.update(kind="no_volume", gate="no_volume", half_session=hs, trigger_text=(
                    f"Над pivot ${pivot:.2f} ({pct:+.1f}%); последната сесия ({_dm(hs['date'])}) беше до {hs['close']} Ню Йорк — половин сесия — обемът не е сравним "
                    f"({vol_txt} от средния за пълен ден); чака затваряне над ${pivot:.2f} с ≥ {mult:g}× среден обем в пълна сесия."))
            else:
                out.update(kind="no_volume", gate="no_volume", trigger_text=(
                    f"Над pivot ${pivot:.2f} ({pct:+.1f}%), но обемът е {vol_txt} (< {mult:g}×) — "
                    f"чака пробив с обем (затваряне над ${pivot:.2f} с ≥ {mult:g}× среден обем)."))
    else:
        out.update(kind="below_pivot", gate="below_pivot", buy_stop=round(pivot, 2), trigger_text=(
            f"Чака пробив: buy-stop ${pivot:.2f} (валиден {config.BUY_STOP_WINDOW_SESSIONS} сесии, "
            f"до {_dm(through)}); сега {abs(pct):.1f}% под pivot. Buy-stop поръчката се изпълнява при докосване (High ≥ ${pivot:.2f}), "
            f"до ${chase:.2f}; обемът се вижда едва при затварянето — книгата отбелязва дали денят на входа затвори с ≥ {mult:g}× среден обем."))
    return out


def _dm(iso: str) -> str:
    return f"{iso[8:10]}.{iso[5:7]}"


DEAL_TEXT = "Сделка — цената следва условията, не е сетъп."


def deal_setup(setup: dict, merger: dict | None = None) -> dict:
    """
    26.10.2026 (етап 4б, т. 1 — решение от 26.10): цел на висяща сделка (маркерът „цел на придобиване“ от spinoff_watch) НЕ е сетъп — kind "deal": без buy-stop, план и Action,
    без AI текст (сетъпът е извън AI_NARRATIVE_SETUPS). ROKU 21–26.10: маркерът беше на картата, а сетъпът — "confirmed", eligible, "купува се до $167.88"; от Action я спираше само
    моделът. price_kind пази класификацията по цената (за проследимост). Чиста функция.
    """
    out = {**(setup or {}), "kind": "deal", "eligible": False, "gate": "deal", "buy_stop": None, "max_chase": None, "valid_through": None,
           "struct_stop": None, "struct_risk_pct": None, "stop": None, "risk_pct": None, "price_kind": (setup or {}).get("kind"), "trigger_text": DEAL_TEXT}
    if merger:
        out["deal"] = {k: merger.get(k) for k in ("buyer", "announced", "filing_date")}
    return out


def apply_book_window(setup: dict, rec: dict | None, today=None) -> dict:
    """
    Пакет 1б (б): за buy-stop кандидат (kind "below_pivot") със ЧАКАЩ запис в книгата картата показва прозореца на записа, не нов от днес. Записът брои 5-те сесии от ПЪРВИЯ ден
    (EXPD: запис от 05.10 е валиден до 09.10), а classify_setup смята "до 12.10" всеки следващ ден — картата и таблицата на книгата си противоречаха. Слага valid_through (от записа),
    valid_from, valid_label ("до 09.10, от 05.10") и пренаписва скобата в trigger_text; ако нивото на картата се е изместило от нивото на записа — book_level и бележка (записът пази плана
    от първия ден). Изтекъл запис (valid_through < днес, още нерезолвиран) или запис от бъдеща дата се игнорира. Само показване; връща същия setup.
    12.10.2026: ЗАДЕЙСТВАН запис (open / trailing) има предимство пред всеки kind, не само below_pivot — ANET (вход 09.10 по $215.38 при отварянето над buy-stop $214.89)
    беше на 12.10 компактен ред "над pivot без обем" без дума за книгата. Изключение: confirmed — единственият kind, който може да стане Action; книгите са независими
    (отметката "и Action" в книгата), а текстът "не нов вход" отива и в промпта (setup_reason) и би могъл да свали кодово допустим Action през AI класификацията —
    там картата получава само неутрален ред (_book_note), извън промпта.
    """
    if not rec:
        return setup
    today_iso = (today or dt.date.today()).isoformat() if not isinstance(today, str) else today
    if setup.get("kind") == "deal":                                           # 26.10.2026 (етап 4б, т. 1): сделка — само неутрален ред за задействания запис, не прозорец / план
        return _book_note(setup, rec) if rec.get("status") in ("open", "trailing") else setup
    if rec.get("status") in ("open", "trailing"):
        return _book_note(setup, rec) if setup.get("kind") == "confirmed" else _apply_triggered(setup, rec, today_iso)
    if setup.get("kind") != "below_pivot" or not setup.get("buy_stop"):
        return setup
    through, start = rec.get("valid_through"), rec.get("entry_date")
    if not through or not start or through < today_iso or start > today_iso:
        return setup
    sessions = rec.get("window_sessions") or config.BUY_STOP_WINDOW_SESSIONS
    vt = setup.get("valid_through") or ""
    new = f"(валиден до {_dm(through)}, от {_dm(start)} — {sessions} сесии от първия ден)"
    text = setup.get("trigger_text") or ""
    for old in (f"(валиден {config.BUY_STOP_WINDOW_SESSIONS} сесии, до {_dm(vt)})" if vt else None,      # 15.10.2026: текстът е с ДД.ММ
                f"(валиден {config.BUY_STOP_WINDOW_SESSIONS} сесии, до {vt})"):                            # стар формат (ISO)
        if old and old in text:
            text = text.replace(old, new, 1)
            break
    setup.update(valid_through=through, valid_from=start, valid_label=f"до {_dm(through)}, от {_dm(start)}", book_status="pending")
    # 19.10.2026 (т. 18б): планът на записа (стоп / цел от първия ден) — картата смята свой стоп всеки ден (ZBRA 16.10: картата $360.30 / $451.80, книгата $359.54 / $453.32)
    setup["book_plan"] = {"from": start, "level": rec.get("buy_stop"), "stop": rec.get("stop_loss"), "target": rec.get("target_1")}
    level = rec.get("buy_stop")
    if isinstance(level, (int, float)) and abs(level - setup["buy_stop"]) >= 0.005:
        setup["book_level"] = level
        text += f" Книгата следи ниво ${level:.2f} от {_dm(start)} (записът пази плана от първия ден)."
    setup["trigger_text"] = text
    return setup


def book_plan_note(setup: dict | None, pp: dict | None, lv: dict | None = None) -> str | None:
    """
    19.10.2026 (трети преглед, т. 18б): buy-stop карта с ЧАКАЩ запис в книгата, чийто стоп или цел се различават от днешния план на картата → ред "Книгата пази плана от
    ДД.ММ: стоп $X, цел 2R $Y (картата днес: стоп $A, цел $B)". Реално: ZBRA 16.10 — картата стоп $360.30 / цел $451.80, книгата (от 14.10) $359.54 / $453.32. Иначе None.
    """
    bp = (setup or {}).get("book_plan") or {}
    stop, target = bp.get("stop"), bp.get("target")
    if not isinstance(stop, (int, float)) or not isinstance(target, (int, float)) or not pp:
        return None
    c_stop = (lv or {}).get("stop") if isinstance((lv or {}).get("stop"), (int, float)) else pp.get("stop_loss")
    c_target = pp.get("target_1")
    if not isinstance(c_stop, (int, float)) or not isinstance(c_target, (int, float)):
        return None
    if abs(c_stop - stop) < 0.005 and abs(c_target - target) < 0.005:
        return None
    return (f"Книгата пази плана от {_dm(bp.get('from'))}: стоп ${stop:.2f}, цел 2R ${target:.2f} (картата днес: стоп ${c_stop:.2f}, цел ${c_target:.2f}) — "
            f"резултатът в книгата е по нейния план.")


def _book_note(setup: dict, rec: dict) -> dict:
    """
    12.10.2026: потвърден пробив (confirmed) с жив запис в buy-stop книгата — НЕУТРАЛЕН ред "в buy-stop книгата: отворена от 09.10 по $215.38" (setup["book_note"]).
    trigger_text и класификацията не се пипат: само kind и trigger_text влизат в промпта (setup_reason), а confirmed може да стане Action — бележката не е забрана.
    """
    fill, fdate = rec.get("fill_price"), rec.get("fill_date")
    if isinstance(fill, (int, float)) and fdate:
        setup["book_note"] = (f"в buy-stop книгата: отворена от {_dm(fdate)} по ${fill:.2f}"
                              + (" (след частична продажба на 2R)" if rec.get("status") == "trailing" else ""))
    return setup


def _apply_triggered(setup: dict, rec: dict, today_iso: str) -> dict:
    """
    Записът е ЗАДЕЙСТВАН (open / trailing): картата казва какво е станало, а не "чака пробив". setup["triggered"] = True и setup["book"] носят числата за шаблона; trigger_text се пренаписва.
    Само показване — класификацията и книгата не се променят.
    """
    fill, fdate, stop, target, r = rec.get("fill_price"), rec.get("fill_date"), rec.get("stop_loss"), rec.get("target_1"), rec.get("current_r")
    if not (isinstance(fill, (int, float)) and fdate):
        return setup
    parts = [f"✅ Задействан на {_dm(fdate)} по ${fill:.2f} (buy-stop от {_dm(rec['entry_date'])})"]
    if isinstance(stop, (int, float)):
        parts.append(f"стоп ${stop:.2f}")
    if isinstance(target, (int, float)):
        parts.append(f"цел 2R ${target:.2f}")
    if rec.get("status") == "trailing":
        sold = rec.get("target1_hit_date")
        parts.append(f"частично продадена на 2R{(' (' + _dm(sold) + ')') if sold else ''}, остатъкът е в trailing" + (f" под SMA{rec['trail_ma']}" if rec.get("trail_ma") else ""))
    if isinstance(r, (int, float)):
        parts.append(f"текущо {r:+.1f}R")
    setup.update(triggered=True, book_status=rec["status"], valid_label=None,
                 book={"fill_date": fdate, "fill_price": fill, "entry_date": rec["entry_date"], "stop_loss": stop, "target_1": target, "current_r": r, "status": rec["status"]},
                 trigger_text=" · ".join(parts) + " — изпълнен сигнал от книгата, не нов вход.")
    return setup


def annotate(candidates: list[dict], today=None, buystop_book: dict | None = None) -> list[dict]:
    """Слага c["setup"] на всеки кандидат (преди AI синтеза, за да го вижда и промптът). buystop_book: тикър → чакащ запис на buy-stop книгата (виж apply_book_window)."""
    for c in candidates:
        try:
            c["setup"] = classify_setup(c, today)
            if c.get("merger_target"):                                        # 26.10.2026 (етап 4б, т. 1): цел на придобиване → сделка, не сетъп
                c["setup"] = deal_setup(c["setup"], c["merger_target"])
            if buystop_book:
                apply_book_window(c["setup"], buystop_book.get(c.get("ticker")), today)
        except Exception as e:                       # graceful: един счупен кандидат не чупи run-а
            print(f"[setup] {c.get('ticker')}: {type(e).__name__}: {e}")
            c["setup"] = {"kind": "no_data", "eligible": False, "gate": "no_data",
                          "trigger_text": "Класификацията на сетъпа не успя."}
    return candidates


# ──────────────────────────────────────────────────────────────────────────
# Подредба
# ──────────────────────────────────────────────────────────────────────────
_SCREEN_GROUP = {"confirmed": 0, "no_volume": 1, "below_pivot": 2, "extended": 3, "too_wide": 3,
                 "no_data": 4}


def screen_priority(row: dict) -> tuple:
    """
    Ред в run_screen(): потвърдените пробиви първи, после над pivot без обем,
    после под pivot (най-близките първо), накрая extended — fundamental_screen()
    гледа само първите 60, а капацитетът не бива да отива за недостижими сетъпи.
    """
    kind = classify_setup(row)["kind"]
    return (_SCREEN_GROUP[kind], abs(row.get("pct_from_pivot") or 0.0))


def canslim_tier(c: dict) -> dict:
    """
    17.11.2026 (пакет 2, т. 1 — А5): нивото на картата — {"tier": "canslim" | "trend", "label"}. C = EPS от отчета (earnings.eps_report_yoy.pct) ≥ config.CANSLIM_C_MIN_EPS_PCT
    → „CANSLIM“; под прага → „Тренд без ръст“; без EPS от отчета → „Тренд без ръст“ с етикет „EPS: няма данни“ (не се брои за 0). Чиста функция.
    """
    pct = (((c or {}).get("earnings") or {}).get("eps_report_yoy") or {}).get("pct")
    ino = ((c or {}).get("inorganic") or {}).get("text")
    if pct is None:
        return {"tier": "trend", "label": "EPS: няма данни" + (f" · {ino}" if ino else "")}
    if pct >= config.CANSLIM_C_MIN_EPS_PCT:
        if ino:                                                         # 04.12.2026 (пакет 30.11–04.12, А2): ръст от придобиване не е органичен (OMC — Interpublic, 26.11.2025)
            return {"tier": "trend", "label": f"EPS от отчета {pct:+.0f}% г/г — {ino}", "inorganic": True}
        return {"tier": "canslim", "label": f"EPS от отчета {pct:+.0f}% г/г"}
    return {"tier": "trend", "label": f"EPS от отчета {pct:+.0f}% г/г — под {config.CANSLIM_C_MIN_EPS_PCT:g}%" + (f" · {ino}" if ino else "")}


def fundamentals_priority(row: dict) -> tuple:
    """
    06.11.2026 (пакет 05–06.11, т. 2): кои влизат в първите 60 за проверка на фундаментите (Yahoo .info — таванът е заради 401) — по RS rating, най-силните първи; при равен RS — screen_priority.
    До 06.11 редът беше screen_priority (потвърдени → без обем → под pivot → extended) и първите 60 се запълваха преди силните: брифът от 05.11 — PFG RS 74 проверен, а CROX RS 97 и LLY RS 94 — не.
    Финалистите след това се връщат в реда на screen_priority (screener.run_screen) — само изборът кой се проверява е по RS.
    """
    rs = row.get("rs_rating")
    return (-(rs if isinstance(rs, (int, float)) else -1), *screen_priority(row))


# Подредбата на Watchlist: потвърден пробив, спрян от лимит/режим/earnings, е по-силен от buy-stop кандидат, а той — от "над pivot без обем"; extended най-накрая.
# 31.10.2026 (т. 9–10): без таван от 10 — подредбата решава реда в „Чака пробив“ / „На радара“, не кой изпада.
_WATCH_GROUP = {"confirmed": 0, "below_pivot": 1, "no_volume": 2, "extended": 3, "too_wide": 3,
                "no_data": 4, "deal": 4}


def watchlist_sort_key(c: dict) -> tuple:
    setup = c.get("setup") or classify_setup(c)
    return (_WATCH_GROUP.get(setup["kind"], 4), abs(c.get("pct_from_pivot") or 0.0))


def earnings_sessions(next_earnings, today) -> int | None:
    """19.11.2026 (т. 5): колко NYSE сесии има от днес (вкл.) до датата на отчета (вкл.); минала / невалидна дата → None."""
    try:
        ed = dt.date.fromisoformat(str(next_earnings)[:10])
        td = today if isinstance(today, dt.date) else dt.date.fromisoformat(str(today)[:10])
    except (TypeError, ValueError):
        return None
    if ed < td:
        return None
    return _sessions.sessions_in(td - dt.timedelta(days=1), ed)


def earnings_gate(earnings: dict | None, today, unknown_label: bool = True) -> dict | None:
    """
    19.11.2026 (пакет 19.11, т. 5): ЕДНО правило за всички карти — отчетът е до config.EARNINGS_BLACKOUT_DAYS работни дни от днес (вкл.) → {"soon": True, "date", "sessions",
    "text": "⚠ отчет на ДД.ММ — вход след отчета"} (картата — без размер; книгите — без нов вход); датата е неизвестна → {"unknown": True, "text": "дата на отчета неизвестна"}
    (unknown_label=False — без него: CANSLIM картите го казват отделно); иначе None. Чиста функция.
    """
    e = earnings or {}
    ne = e.get("next_earnings")
    if ne:
        n = earnings_sessions(ne, today)
        if n is not None and n <= config.EARNINGS_BLACKOUT_DAYS:
            d = str(ne)[:10]
            return {"soon": True, "date": d, "sessions": n, "text": f"⚠ отчет на {d[8:10]}.{d[5:7]} — вход след отчета"}
        return None
    return {"unknown": True, "text": "дата на отчета неизвестна"} if unknown_label else None


def annotate_earnings_gate(cards: list | None, today, unknown_label: bool = True) -> int:
    """card["earnings_gate"] по earnings_gate; при „soon“ — и card["levels"]["earnings_block"] (браузърът не смята размер). → колко са „soon“."""
    n = 0
    for c in cards or []:
        if not isinstance(c, dict):
            continue
        g = earnings_gate(c.get("earnings"), today, unknown_label)
        c.pop("earnings_gate", None)
        if g:
            c["earnings_gate"] = g
        if g and g.get("soon"):
            n += 1
            if isinstance(c.get("levels"), dict):
                c["levels"]["earnings_block"] = g["text"]
    return n

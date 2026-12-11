"""
Чиста симулация на изпълнението за Track Record v2 — без I/O, без мрежа
(пакет 1, т.2 · 2026-10-03). Една и съща функция се ползва от backtest.py (живо) и
от историческия реплей, затова числата в реплея и в брифа не могат да се разминат.

Вход:  plan  — запис/план с entry_date, buy_stop (pivot), max_chase, stop_loss, target_1
       bars  — дневни OHLC (Open, High, Low, Close), индекс = дата на сесията, без NaN
Изход: речник със status, fill_date, fill_price, … (виж _blank) — НИЩО не се записва тук.

Изпълнение (т.2): buy-stop на pivot.
  • Брифът е в 05:30 UTC, преди US отваряне → първата търгувана сесия е първият бар с
    дата >= entry_date (деня на брифа; събота/неделя/празник → следващата сесия).
  • Прозорец: window_sessions сесии, ВКЛЮЧИТЕЛНО първата. Вход на първата сесия, в която
    High >= pivot, на цена max(Open, pivot) (гап над pivot = по отварянето).
  • Ако цената на входа е над max_chase (pivot +5%) → "skipped_extended" (не се гони).
  • 06.11.2026 (пакет 05–06.11, т. 1): при plan["stop_rule"] == "fill" стопът и целта се смятат от РЕАЛНИЯ вход (fill_stop): стоп = по-високото от структурния (struct_stop) и 8% под цената на влизане, цел = 2R от входа.
    Записите отпреди правилото (без "stop_rule") пазят своя стоп и цел.
  • Прозорецът изтече без вход → "not_triggered" (извън статистиката); докато още тече
    (няма достатъчно бара) → "pending".
  • Сделка с (вход − стоп) <= 0 → "invalid_risk" (извън статистиката).
Цел (т.4): на target_1 (2R) се продава TARGET_PARTIAL_FRACTION от позицията — на target_1, а
ако баровете след входния ден отварят над него, по отварянето; остатъкът минава във
фаза "trailing" и излиза при Close под TRAIL_SMA_DAYS-дневната средна. Първоначалният
стоп остава активен и в trailing; в един и същ бар стопът се проверява ПЪРВИ (консервативно).
R = дял × (цена на частичната − вход) / риск + (1 − дял) × (изход на остатъка − вход) / риск.
Гап през стопа (т.5): на бар СЛЕД входния, който отваря на или под стопа, изходът е по
отварянето (min(Open, стоп) — загубата може да е над 1R); ако стопът е ударен вътре в бара,
изходът е на стоп-цената. На входния ден — винаги на стоп-цената (редът на ценовите
събития в бара е неизвестен).
Изтичане (т.5): BACKTEST_MAX_HOLD_WEEKS след ВХОДА; позицията се оценява по последния Close
(mark-to-market, претеглен с частичната продажба) — "expired" / "expired_in_trail" вече
носят R и влизат в статистиката (преди "expired" беше без R и невидим за win rate).
"""
from __future__ import annotations
import datetime as dt

import numpy as np
import pandas as pd

import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
import config

LIVE = ("pending", "open", "trailing")                 # още тече (нерезолвирана)
NOT_A_POSITION = ("not_triggered", "skipped_extended", "invalid_risk")   # извън статистиката


def _blank(status: str = "pending") -> dict:
    return {"status": status, "fill_date": None, "fill_price": None, "risk_per_share": None, "fill_risk_pct": None, "fill_target_r": None, "fill_stop": None, "fill_target": None,
            "target1_hit_date": None, "partial_price": None, "partial_fraction": 0.0,
            "exit_date": None, "exit_price": None,
            "resolution_date": None, "realized_r": None, "current_r": None, "R": None,
            "return_pct": None, "last_close": None, "last_close_date": None}


def _as_date(d) -> dt.date:
    if isinstance(d, dt.datetime):
        return d.date()
    if isinstance(d, dt.date):
        return d
    return dt.date.fromisoformat(str(d)[:10])


def complete_bars(bars: pd.DataFrame | None, today=None) -> pd.DataFrame | None:
    """19.10.2026 (С1): без частичния бар с дата >= today; без today (реплеят) — както са. 20.10.2026: src/sessions.complete_bars."""
    from src import sessions
    return sessions.complete_bars(bars, today)


def fill_stop(plan: dict, fill: float) -> tuple[float, float]:
    """
    06.11.2026 (пакет 05–06.11, т. 1, решение след прегледа): (стоп, цел) на записа при реалния вход. Правилото на О'Нийл „7–8% под цената, на която си купил“: стоп = по-високото от структурния (plan["struct_stop"]) и
    STOP_MAX_PCT% под цената на влизане; цел = вход + MIN_REWARD_RISK × риска (2R от реалния вход). Реално, WST 04.11: вход $416.46 → стоп $383.14 (8%), цел $483.10; до 06.11 — $374.43 (10.09%) и $472.11 (1.32R).
    Без stop_rule "fill" (записите отпреди правилото) или без структурен стоп → стопът и целта от плана. Чиста функция.
    """
    struct = plan.get("struct_stop")
    if plan.get("stop_rule") != "fill" or not isinstance(struct, (int, float)):
        return float(plan["stop_loss"]), float(plan["target_1"])
    stop = round(max(float(struct), float(fill) * (1 - config.STOP_MAX_PCT / 100)), 2)
    return stop, round(float(fill) + config.MIN_REWARD_RISK * (float(fill) - stop), 2)


def fill_risk(fill, stop, target=None) -> dict:
    """
    06.11.2026 (пакет 05–06.11, т. 1): реалният риск при изпълнението — {"fill_risk_pct": % от цената на входа до стопа, "fill_target_r": целта в R от реалния вход}. Планът смята риска от сигналното
    затваряне; входът е по max(Open, buy-stop). Реално, WST 04.11: план 8.0% и цел 2R, вход $416.46 → 10.09% и 1.32R. Без валидни числа → None-и. Чиста функция.
    """
    try:
        f, s = float(fill), float(stop)
        if f <= 0 or f <= s:
            return {"fill_risk_pct": None, "fill_target_r": None}
        return {"fill_risk_pct": round((f - s) / f * 100, 2), "fill_target_r": round((float(target) - f) / (f - s), 2) if target is not None else None}
    except (TypeError, ValueError):
        return {"fill_risk_pct": None, "fill_target_r": None}


def simulate(plan: dict, bars: pd.DataFrame, today=None) -> dict:
    out = _blank()
    bars = complete_bars(bars, today)
    if bars is None or len(bars) == 0:
        return out
    idx = pd.DatetimeIndex(bars.index)
    if idx.tz is not None:
        idx = idx.tz_localize(None)
    o = bars["Open"].to_numpy(dtype=float)
    h = bars["High"].to_numpy(dtype=float)
    l = bars["Low"].to_numpy(dtype=float)
    c = bars["Close"].to_numpy(dtype=float)
    n = len(idx)

    trigger = float(plan["buy_stop"])
    chase = plan.get("max_chase")
    stop = float(plan["stop_loss"])
    t1 = float(plan["target_1"])
    window = int(plan.get("window_sessions") or config.BUY_STOP_WINDOW_SESSIONS)
    first = int(idx.searchsorted(pd.Timestamp(plan["entry_date"]), side="left"))
    if first >= n:
        return out                                           # първата сесия още не е започнала

    # ── т.2: buy-stop вход ───────────────────────────────────────────────
    fi = fill = None
    for j in range(first, min(first + window, n)):
        if o[j] >= trigger:
            f = o[j]
        elif h[j] >= trigger:
            f = trigger
        else:
            continue
        if chase is not None and f > float(chase):
            out.update(status="skipped_extended", resolution_date=idx[j].date().isoformat())
            return out
        fi, fill = j, f
        break
    if fi is None:
        if first + window > n:
            return out                                       # прозорецът още тече
        out.update(status="not_triggered", resolution_date=idx[first + window - 1].date().isoformat())
        return out
    stop, t1 = fill_stop(plan, fill)                         # 06.11.2026 (т. 1): от реалния вход; записите отпреди правилото — от плана
    if plan.get("stop_rule") == "fill":
        out.update(fill_stop=stop, fill_target=t1)
    risk = fill - stop
    if risk <= 0:
        out.update(status="invalid_risk", resolution_date=idx[fi].date().isoformat())
        return out
    out.update(fill_date=idx[fi].date().isoformat(), fill_price=round(float(fill), 4),
               risk_per_share=round(float(risk), 4), **fill_risk(fill, stop, t1))

    # ── т.4: частична продажба на цел 1, trailing за остатъка, стопът остава ──
    frac = config.TARGET_PARTIAL_FRACTION
    exp_date = idx[fi] + pd.Timedelta(weeks=config.BACKTEST_MAX_HOLD_WEEKS)
    sma = pd.Series(c).rolling(config.TRAIL_SMA_DAYS).mean().to_numpy()
    state, t_idx = "open", None
    sold = r_sold = 0.0                                      # продаден дял и R на тази част
    status = exit_px = exit_j = None
    for j in range(fi, n):
        if idx[j] > exp_date:
            break
        if j > fi and o[j] <= stop:                          # т.5: гап през стопа → по отварянето
            status, exit_px, exit_j = "stopped", o[j], j
            break
        if l[j] <= stop:                                     # стопът е активен и след частичната; първи в бара
            status, exit_px, exit_j = "stopped", stop, j
            break
        if state == "open" and h[j] >= t1:
            state, t_idx = "trailing", j
            sell = t1 if j == fi else max(o[j], t1)          # гап над целта → по отварянето
            sold, r_sold = frac, (sell - fill) / risk
            out.update(target1_hit_date=idx[j].date().isoformat(), partial_price=round(float(sell), 4),
                       partial_fraction=frac)
            continue
        if state == "trailing" and j > t_idx:
            ma = sma[j]
            if ma == ma and c[j] < ma:
                status, exit_px, exit_j = "trailing_stop_exit", c[j], j
                break

    def weighted_r(px) -> float:
        return float(sold * r_sold + (1 - sold) * (px - fill) / risk)

    def weighted_ret(px) -> float:
        """% доходност върху входа, претеглена с частичната продажба (виж spy_return_pct)."""
        sell = out["partial_price"] if out["partial_price"] is not None else px
        return float((sold * (sell - fill) + (1 - sold) * (px - fill)) / fill * 100)

    last = n - 1
    while last > fi and idx[last] > exp_date:
        last -= 1
    out.update(last_close=round(float(c[last]), 4), last_close_date=idx[last].date().isoformat())
    out["current_r"] = round(weighted_r(c[last]), 2)
    out["return_pct"] = round(weighted_ret(c[last]), 2)           # mark-to-market; терминалните го презаписват

    if status is None:
        expired = idx[-1] > exp_date or (today is not None and _as_date(today) > exp_date.date())
        if not expired:
            out["status"] = state                              # "open" | "trailing" — още жива
            return out
        status = "expired_in_trail" if state == "trailing" else "expired"
        out.update(status=status, resolution_date=exp_date.date().isoformat(),
                   exit_date=idx[last].date().isoformat(), exit_price=round(float(c[last]), 4),
                   R=weighted_r(c[last]))                      # т.5: mark-to-market и във фаза 1
        out["realized_r"] = round(out["R"], 2)
        out["return_pct"] = round(weighted_ret(c[last]), 2)
        return out

    out.update(status=status, exit_date=idx[exit_j].date().isoformat(), exit_price=round(float(exit_px), 4),
               resolution_date=idx[exit_j].date().isoformat(), R=weighted_r(exit_px))
    out["realized_r"] = round(out["R"], 2)
    out["return_pct"] = round(weighted_ret(exit_px), 2)
    # 11.12.2026 (пакет 11.12, А1): бара на изхода — отварянето и Low (по стопа: отвори над него и Low го докосна; гап: отвори под него → по отварянето)
    out.update(exit_open=round(float(o[exit_j]), 4), exit_low=round(float(l[exit_j]), 4))
    return out


def spy_return_pct(res: dict, spy: pd.DataFrame) -> float | None:
    """
    Пакет 1, т.8: какво щеше да направи SPY със СЪЩИЯ капитал за СЪЩИТЕ периоди на държане —
    купува се на Open на деня на входа; частичната продажба (target1_hit_date) и остатъкът се
    продават на Close на съответните си дати (за живи позиции — на последния Close). Така
    сравнението е честно и с частичната продажба: фракция × (SPY до целта) + остатък × (SPY до
    изхода). None без вход, без дати или ако SPY няма бар за някоя от датите.
    """
    if res.get("fill_price") is None or res.get("fill_date") is None:
        return None
    end = res.get("exit_date") or res.get("last_close_date")
    if end is None or spy is None or len(spy) == 0:
        return None
    try:
        idx = pd.DatetimeIndex(spy.index)
        if idx.tz is not None:
            idx = idx.tz_localize(None)
        s = spy.copy()
        s.index = idx
        open_in = float(s.loc[pd.Timestamp(res["fill_date"]), "Open"])
        rest = float(s.loc[pd.Timestamp(end), "Close"]) / open_in - 1
        if res.get("partial_price") is not None and res.get("target1_hit_date"):
            frac = float(res.get("partial_fraction") or 0.0)
            sold = float(s.loc[pd.Timestamp(res["target1_hit_date"]), "Close"]) / open_in - 1
            return round((frac * sold + (1 - frac) * rest) * 100, 2)
        return round(rest * 100, 2)
    except (KeyError, ValueError, TypeError):
        return None


# ══════════════════════════════════════════════════════════════════════════
# Qullamaggie breakout (06.10.2026): вход на нивото на пробива, стоп = Low на входния ден, изход по неговите правила
# ══════════════════════════════════════════════════════════════════════════
QM_NOT_A_POSITION = ("not_triggered", "skipped_extended", "skipped_adr", "invalid_risk")     # извън статистиката
QM_TERMINAL = ("stopped", "trailing_stop_exit", "expired")


def _blank_qm(status: str = "pending") -> dict:
    return {"status": status, "fill_date": None, "fill_price": None, "stop_loss": None, "risk_per_share": None,
            "target1_hit_date": None, "partial_price": None, "partial_fraction": 0.0, "trail_ma": None,
            "exit_date": None, "exit_price": None, "resolution_date": None,
            "R": None, "R_pess": None, "realized_r": None, "realized_r_pess": None, "current_r": None,
            "return_pct": None, "return_pct_pess": None, "last_close": None, "last_close_date": None, "how": None,
            "r_risk": None, "r_floored": None, "r_basis": None}


def qm_intraday_entry(bars5: pd.DataFrame | None, trig: float, first_bar_wait: bool = False) -> dict | None:
    """
    03.11.2026 (разходката, т. 11): входът и стопът от 5-МИНУТНИТЕ бари на входния ден (редовната сесия) — една истина вместо двете граници opt/pess.
    Входът — първият бар с High >= нивото: по max(Open на бара, ниво) (отваряне над нивото → по отварянето). Стопът — дъното на деня ДО бара на входа включително (low of day към
    момента на входа — неговият стоп; в рамките на един бар не се знае дали дъното е преди или след пробива — броим го преди). Стопиран в същия ден — Low на по-късен бар <= стопа.
    → {entry_time, fill, stop, low_time, low_of_day, stopped, stop_time, bars} (часовете — ЧЧ:ММ по Ню Йорк); без бари / нивото не е достигнато → None. Чиста функция.
    """
    if bars5 is None or len(bars5) == 0 or not all(k in bars5 for k in ("Open", "High", "Low")):
        return None
    b = bars5.dropna(subset=["Open", "High", "Low"])
    hi, lo, op = (b[k].to_numpy(dtype=float) for k in ("High", "Low", "Open"))
    k = next((i for i in range(len(b)) if hi[i] >= trig), None)
    if k is None:
        return None
    hm = lambda i: pd.Timestamp(b.index[i]).strftime("%H:%M")
    fill = max(float(op[k]), float(trig))
    rule = None
    if first_bar_wait and k == 0:                                          # 17.11.2026 (пакет 2, т. 3 — А6): пробив в първия 5-мин. бар → изчакай бара да приключи,
        fb = float(hi[0])                                                  # вход при пробив над НЕГОВИЯ връх; стоп — дъното на деня в момента на входа; без пробив → без вход
        m = next((i for i in range(1, len(b)) if hi[i] > fb), None)
        if m is None:
            return {"no_entry": True, "rule": "first_bar_wait", "first_bar_high": round(fb, 4), "bars": int(len(b)),
                    "reason": f"нивото е пробито в първия 5-мин. бар, а върхът му (${fb:.2f}) не е пробит до края на деня — без вход"}
        k, fill, rule = m, max(float(op[m]), fb), "first_bar_wait"
    stop = float(lo[:k + 1].min())
    later = [i for i in range(k + 1, len(b)) if lo[i] <= stop]
    j_low = int(lo.argmin())
    return {"entry_time": hm(k), "fill": round(fill, 4), "stop": round(stop, 4), "low_time": hm(j_low), "low_of_day": round(float(lo[j_low]), 4),
            "stopped": bool(later), "stop_time": hm(later[0]) if later else None, "bars": int(len(b)),
            **({"rule": rule, "first_bar_high": round(float(hi[0]), 4)} if rule else {})}


def simulate_qm(rec: dict, bars: pd.DataFrame, today=None) -> dict:
    """
    Чиста симулация (без I/O) на Qullamaggie breakout по ДНЕВНИ барове — ПОЛЗВА СЕ И В РЕПЛЕЯ, И В Track Record-а (книгата "qm_breakout").
    Вход: rec = {entry_date (денят на брифа = първата сесия), buy_stop (нивото на пробива), adr (ADR20 в %)}; bars = дневни Open/High/Low/Close, без NaN.

    Вход: ЕДНА сесия (config.QM_ENTRY_WINDOW_SESSIONS) — High >= нивото → вход по max(Open, ниво); гап над нивото с повече от QM_CHASE_ADR×ADR → "skipped_extended".
    Стоп = Low на входния ден (в реалността е low of the day КЪМ момента на входа — по-висок; тук е по-ниският, дневният). Стоп по-широк от QM_ADR_STOP×ADR → "skipped_adr".
    Изход (негов): QM_PARTIAL_FRACTION от позицията на затварянето на QM_PARTIAL_DAYS-тата сесия след входния ден, стопът към break-even за остатъка, остатъкът — първо
    ЗАТВАРЯНЕ под SMA10 (ADR >= QM_TRAIL_ADR_SWITCH) или SMA20; гап през стопа → по отварянето; максимум QM_MAX_HOLD_SESSIONS (mark-to-market, "expired").
    Две граници за стопа на входния ден: R/return_pct ("opt": low-ът е бил ПРЕДИ входа, стопът на входния ден не се удря) и R_pess/return_pct_pess ("pess": ако денят затваря
    под входа → загуба до стопа). Без плъзгане и комисионни.
    03.11.2026 (разходката, т. 11): rec["intraday"] (qm_intraday_entry — 5-минутните бари на входния ден, тегли ги backtest веднъж след входа) → входът и стопът са от тях и R е ЕДИН:
    стопиран в същия ден → "stopped" (how "stop_intraday"); иначе дневната симулация от следващия ден със стопа от 5-минутните; R_pess = R; r_basis "5m". Без тях — r_basis "daily" (двете граници).
    R (12.10.2026, решение на Венци): печалба ÷ max(вход − low на входния ден, QM_R_RISK_FLOOR_ADR × ADR) — r_risk; при гап над нивото дъното на деня може да е на центове от входа
    (ELF 09.10: 0.09×ADR → "+5.2R" при +1.7%; в реплея 30 сделки с риск под 0.25×ADR носеха 69% от ΣR). Стопът (low на деня) и изходът НЕ се променят — само знаменателят;
    risk_per_share остава реалното разстояние до стопа, r_floored казва дали е приложен подът. Връща речник като _blank_qm: статус pending|not_triggered|skipped_extended|skipped_adr|invalid_risk|open|trailing|stopped|
    trailing_stop_exit|expired; за живи — current_r (mark-to-market), за затворени — realized_r / realized_r_pess.
    """
    out = _blank_qm()
    bars = complete_bars(bars, today)                        # С1: без частичния днешен бар
    if bars is None or len(bars) == 0:
        return out
    idx = pd.DatetimeIndex(bars.index)
    if idx.tz is not None:
        idx = idx.tz_localize(None)
    o, h, l, c = (bars[k].to_numpy(dtype=float) for k in ("Open", "High", "Low", "Close"))
    n = len(idx)
    trig, adr = float(rec["buy_stop"]), float(rec["adr"])
    first = int(idx.searchsorted(pd.Timestamp(rec["entry_date"]), side="left"))
    if first >= n:
        return out
    window = config.QM_ENTRY_WINDOW_SESSIONS
    fi = fill = None
    for j in range(first, min(first + window, n)):
        if o[j] >= trig:
            f = o[j]
        elif h[j] >= trig:
            f = trig
        else:
            continue
        if f > trig * (1 + config.QM_CHASE_ADR * adr / 100):
            out.update(status="skipped_extended", resolution_date=idx[j].date().isoformat())
            return out
        fi, fill = j, f
        break
    if fi is None:
        if first + window > n:
            return out
        out.update(status="not_triggered", resolution_date=idx[first + window - 1].date().isoformat())
        return out
    stop0 = float(l[fi])
    intra = rec.get("intraday") if isinstance(rec.get("intraday"), dict) else None             # 03.11.2026 (т. 11): 5-минутните бари на входния ден, ако ги има за ТОЗИ ден
    if intra and intra.get("no_entry") and intra.get("date") == idx[fi].date().isoformat():     # 17.11.2026 (пакет 2, т. 3): правилото за първия бар — без вход
        out.update(status="not_triggered", how="first_bar_no_break", resolution_date=idx[fi].date().isoformat())
        return out
    if intra and intra.get("date") == idx[fi].date().isoformat() and isinstance(intra.get("stop"), (int, float)) and isinstance(intra.get("fill"), (int, float)):
        fill, stop0 = float(intra["fill"]), float(intra["stop"])
    else:
        intra = None
    out["r_basis"] = "5m" if intra else "daily"
    risk = fill - stop0
    if risk <= 0:
        out.update(status="invalid_risk", resolution_date=idx[fi].date().isoformat())
        return out
    if risk / fill * 100 > config.QM_ADR_STOP * adr:
        out.update(status="skipped_adr", resolution_date=idx[fi].date().isoformat())
        return out
    trail_n = 10 if adr >= config.QM_TRAIL_ADR_SWITCH else 20
    sma = pd.Series(c).rolling(trail_n).mean().to_numpy()
    r_risk = max(risk, config.QM_R_RISK_FLOOR_ADR * adr / 100 * fill)                   # знаменателят на R (под 0.25×ADR); стопът остава stop0
    out.update(fill_date=idx[fi].date().isoformat(), fill_price=round(float(fill), 4), stop_loss=round(stop0, 4), risk_per_share=round(float(risk), 4),
               trail_ma=trail_n, r_risk=round(float(r_risk), 4), r_floored=bool(r_risk > risk))
    pess_day1 = bool(c[fi] < fill) and not intra                           # граница "pess": денят затваря под входа (с 5-минутни бари — няма граници, една стойност)
    if intra and intra.get("stopped"):                                     # 03.11.2026: стопиран в деня на входа (по-късен 5-минутен бар под дъното до пробива)
        r1, ret1 = (stop0 - fill) / r_risk, (stop0 / fill - 1) * 100
        out.update(status="stopped", how="stop_intraday", exit_date=idx[fi].date().isoformat(), exit_price=round(stop0, 4), resolution_date=idx[fi].date().isoformat(),
                   R=float(r1), R_pess=float(r1), realized_r=round(r1, 2), realized_r_pess=round(r1, 2), current_r=round(r1, 2),
                   return_pct=round(ret1, 2), return_pct_pess=round(ret1, 2), last_close=round(float(c[fi]), 4), last_close_date=idx[fi].date().isoformat())
        return out

    frac, pdays = config.QM_PARTIAL_FRACTION, config.QM_PARTIAL_DAYS
    stop, part, r_part, p_px, p_j = stop0, False, 0.0, None, None
    how = ex = exj = None
    last = min(n - 1, fi + config.QM_MAX_HOLD_SESSIONS)
    for j in range(fi + 1, last + 1):
        if o[j] <= stop:                                                   # гап през стопа → по отварянето
            how, ex, exj = ("stop_gap", float(o[j]), j)
            break
        if l[j] <= stop:
            how, ex, exj = ("stop", float(stop), j)
            break
        if not part and j == fi + pdays:                                   # частична продажба на затварянето; стопът към break-even
            part, p_px, p_j = True, float(c[j]), j
            r_part = (p_px - fill) / r_risk
            stop = max(stop, fill)
            continue
        if part and sma[j] == sma[j] and c[j] < sma[j]:                    # първо ЗАТВАРЯНЕ под MA
            how, ex, exj = ("trail", float(c[j]), j)
            break
    if part:
        out.update(target1_hit_date=idx[p_j].date().isoformat(), partial_price=round(p_px, 4), partial_fraction=frac)

    def weighted(px):
        r = (frac * r_part + (1 - frac) * (px - fill) / r_risk) if part else (px - fill) / r_risk
        ret = ((frac * (p_px - fill) + (1 - frac) * (px - fill)) / fill * 100) if part else ((px - fill) / fill * 100)
        return float(r), float(ret)

    r_pess_day1, ret_pess_day1 = float((stop0 - fill) / r_risk), float((stop0 / fill - 1) * 100)      # = −1R без пода; с пода загубата е ПО-МАЛКА от 1R по модул (ELF 09.10: −$0.36 ÷ $1.036 ≈ −0.35R)
    out.update(last_close=round(float(c[last]), 4), last_close_date=idx[last].date().isoformat())
    if exj is None:
        cur_r, cur_ret = weighted(float(c[last]))
        out["current_r"], out["return_pct"] = round(cur_r, 2), round(cur_ret, 2)
        if pess_day1:
            out["R_pess"], out["return_pct_pess"] = r_pess_day1, round(ret_pess_day1, 2)
        else:
            out["R_pess"], out["return_pct_pess"] = round(cur_r, 2), round(cur_ret, 2)
        if not (last - fi >= config.QM_MAX_HOLD_SESSIONS):
            out["status"] = "trailing" if part else "open"
            return out
        # максимумът на държане е достигнат → mark-to-market на последния Close
        how, ex, exj = "mtm", float(c[last]), last
        status = "expired"
    else:
        status = "trailing_stop_exit" if how == "trail" else "stopped"
    r_opt, ret_opt = weighted(ex)
    out.update(status=status, how=how, exit_date=idx[exj].date().isoformat(), exit_price=round(ex, 4), resolution_date=idx[exj].date().isoformat(),
               R=r_opt, realized_r=round(r_opt, 2), return_pct=round(ret_opt, 2), current_r=round(r_opt, 2))
    out["R_pess"] = r_pess_day1 if pess_day1 else r_opt
    out["return_pct_pess"] = round(ret_pess_day1, 2) if pess_day1 else round(ret_opt, 2)
    out["realized_r_pess"] = round(out["R_pess"], 2)
    return out


# ══════════════════════════════════════════════════════════════════════════
# GLB по Уиш (09.10.2026): вход при затваряне над зелената линия, изход при ПЪРВОТО затваряне под нея — без стоп, доходност в %
# ══════════════════════════════════════════════════════════════════════════
GW_TERMINAL = ("line_exit", "expired")
GW_NOT_A_POSITION = ("invalid_signal",)             # извън статистиката


def _blank_gw(status: str = "pending") -> dict:
    return {"status": status, "fill_date": None, "fill_price": None, "fill_exec_date": None, "fill_exec_price": None,
            "line_used": None, "split_scale": None, "exit_date": None, "exit_price": None, "exit_exec_date": None, "exit_exec_price": None,
            "resolution_date": None, "return_pct": None, "return_pct_exec": None, "current_return_pct": None,
            "last_close": None, "last_close_date": None, "dist_to_line_pct": None, "hold_sessions": None, "how": None}


def simulate_glb_wish(rec: dict, bars: pd.DataFrame, today=None) -> dict:
    """
    Чиста симулация (без I/O) на книгата "GLB по Уиш" по ДНЕВНИ барове — ПОЛЗВА СЕ И В РЕПЛЕЯ, И В Track Record-а (както simulate_qm).
    Вход: rec = {signal_date (последният цял бар с пробива), line (замразената линия при сигнала), signal_close (затварянето на сигналния ден — за откриване на сплит)};
    bars = дневни Open/Close (индекс = дата на сесията, без NaN; другите колони се пренебрегват).

    Две граници (без плъзгане и комисионни):
      • literal — вход на затварянето на сигналния бар, изход на затварянето на ПЪРВИЯ бар след него с Close < линията (return_pct): така е описано правилото;
      • exec    — първото изпълнимо: вход на отварянето на следващата сесия, изход на отварянето на сесията след затварянето под линията (return_pct_exec); None, докато този бар още не съществува.
    Горна граница на държане (config.GLB_WISH_MAX_HOLD_SESSIONS, 0 = няма): след толкова сесии от сигналния бар — оценка по затварянето му (status "expired", how "mtm").
    Сплит след сигнала: данните от Yahoo са ретроактивно split-коригирани, а линията е замразена в старата скала → съотношението съхранен/сегашен close на сигналния ден (над GLB_WISH_SPLIT_TOLERANCE)
    мащабира линията (split_scale); никакви мрежови заявки.
    Статуси: pending (сигналният бар още не е в данните) | open | line_exit | expired | invalid_signal (няма бар за деня или close не е над линията).
    """
    out = _blank_gw()
    bars = complete_bars(bars, today)                        # С1: без частичния днешен бар
    if bars is None or len(bars) == 0:
        return out
    idx = pd.DatetimeIndex(bars.index)
    if idx.tz is not None:
        idx = idx.tz_localize(None)
    o = bars["Open"].to_numpy(dtype=float)
    c = bars["Close"].to_numpy(dtype=float)
    n = len(idx)
    sd = pd.Timestamp(rec["signal_date"])
    s = int(idx.searchsorted(sd, side="left"))
    if s >= n:
        return out                                           # сигналният бар още не е в данните
    if idx[s] != sd:                                         # за деня няма бар, а по-късни има → няма да се появи
        out.update(status="invalid_signal", how="no_bar", resolution_date=idx[s].date().isoformat())
        return out
    scale = 1.0
    sc = rec.get("signal_close")
    if sc and c[s] > 0 and abs(float(sc) / c[s] - 1) > config.GLB_WISH_SPLIT_TOLERANCE:
        scale = float(sc) / c[s]
    line = float(rec["line"]) / scale
    if not c[s] > line:
        out.update(status="invalid_signal", how="not_above_line", resolution_date=idx[s].date().isoformat())
        return out
    fill = float(c[s])
    cap = int(config.GLB_WISH_MAX_HOLD_SESSIONS or 0)
    last_bar = n - 1
    lim = min(last_bar, s + cap) if cap else last_bar
    exit_j = how = None
    for j in range(s + 1, lim + 1):
        if c[j] < line:
            exit_j, how = j, "line"
            break
    if exit_j is None and cap and s + cap <= last_bar:
        exit_j, how = s + cap, "mtm"
    jj = exit_j if exit_j is not None else last_bar
    out.update(fill_date=idx[s].date().isoformat(), fill_price=round(fill, 4), line_used=round(line, 4), split_scale=None if scale == 1.0 else round(scale, 4),
               last_close=round(float(c[jj]), 4), last_close_date=idx[jj].date().isoformat(), dist_to_line_pct=round((float(c[jj]) / line - 1) * 100, 2),
               hold_sessions=int(jj - s), return_pct=round((float(c[jj]) / fill - 1) * 100, 2))
    e0 = float(o[s + 1]) if s + 1 < n else None
    if e0 is not None:
        out.update(fill_exec_date=idx[s + 1].date().isoformat(), fill_exec_price=round(e0, 4))
    if exit_j is None:
        out.update(status="open", current_return_pct=out["return_pct"], how=None)
        out["return_pct_exec"] = round((float(c[jj]) / e0 - 1) * 100, 2) if e0 else None      # оценка по последното затваряне, докато е отворена
        return out
    out.update(status="line_exit" if how == "line" else "expired", how=how, exit_date=idx[exit_j].date().isoformat(), exit_price=round(float(c[exit_j]), 4),
               resolution_date=idx[exit_j].date().isoformat(), current_return_pct=out["return_pct"])
    if exit_j + 1 < n:
        x0 = float(o[exit_j + 1])
        out.update(exit_exec_date=idx[exit_j + 1].date().isoformat(), exit_exec_price=round(x0, 4))
        out["return_pct_exec"] = round((x0 / e0 - 1) * 100, 2) if e0 else None
    return out


def gw_horizons(bars: pd.DataFrame, spy: pd.DataFrame | None, fill_date: str | None, horizons=None, today=None) -> dict:
    """
    26.10.2026 (етап 4б, т. 3): доходността ФИКСИРАН брой сесии след входа на книгите тип Уиш — от затварянето на сигналния ден (literal входът) до затварянето h сесии по-късно,
    НЕЗАВИСИМО от изхода по линията — и SPY за същите дати: {"5": {"date", "ret", "spy", "alpha"}, …} само за сроковете, които вече са минали (цели барове). Чиста функция.
    03.11.2026 (разходката, т. 15, 6): и exec — от отварянето на следващата сесия (първото изпълнимо, както return_pct_exec) до същото затваряне: "ret_exec", "spy_exec" (SPY от
    отварянето на същия ден), "alpha_exec"; без Open колона → None.
    """
    out: dict = {}
    if not fill_date or bars is None or len(bars) == 0:
        return out
    bars = complete_bars(bars, today)
    if bars is None or len(bars) == 0:
        return out
    idx = pd.DatetimeIndex(bars.index)
    idx = idx.tz_localize(None) if idx.tz is not None else idx
    c = bars["Close"].to_numpy(dtype=float)
    o = bars["Open"].to_numpy(dtype=float) if "Open" in bars else None
    s = int(idx.searchsorted(pd.Timestamp(fill_date), side="left"))
    if s >= len(idx) or idx[s] != pd.Timestamp(fill_date):
        return out
    sp = spo = None
    if spy is not None and len(spy):
        sp = spy["Close"].copy()
        si = pd.DatetimeIndex(sp.index)
        sp.index = si.tz_localize(None) if si.tz is not None else si
        if "Open" in spy:
            spo = spy["Open"].copy()
            spo.index = sp.index
    for h in (horizons or config.GLB_WISH_HORIZONS):
        j = s + int(h)
        if j >= len(idx):
            continue
        ret = round((c[j] / c[s] - 1) * 100, 2)
        spy_r = None
        try:
            if sp is not None:
                spy_r = round((float(sp.loc[idx[j]]) / float(sp.loc[idx[s]]) - 1) * 100, 2)
        except (KeyError, ValueError, TypeError):
            spy_r = None
        ret_x = round((c[j] / o[s + 1] - 1) * 100, 2) if o is not None and s + 1 <= j and o[s + 1] > 0 else None
        spy_x = None
        try:
            if spo is not None and ret_x is not None:
                spy_x = round((float(sp.loc[idx[j]]) / float(spo.loc[idx[s + 1]]) - 1) * 100, 2)
        except (KeyError, ValueError, TypeError):
            spy_x = None
        out[str(int(h))] = {"date": idx[j].date().isoformat(), "ret": ret, "spy": spy_r, "alpha": round(ret - spy_r, 2) if spy_r is not None else None,
                            "ret_exec": ret_x, "spy_exec": spy_x, "alpha_exec": round(ret_x - spy_x, 2) if ret_x is not None and spy_x is not None else None}
    return out


def spy_return_pct_gw(res: dict, spy: pd.DataFrame, exec_leg: bool = False) -> float | None:
    """
    SPY за СЪЩИТЕ дати на записа от книгата "GLB по Уиш": literal — от Close на деня на входа до Close на деня на изхода (за отворена — на последния Close); exec_leg — от Open на деня на входа до Open на деня на
    изхода (за отворена — до последния Close). None без вход/дати или ако SPY няма бар за някоя от тях.
    """
    if res.get("fill_date") is None or spy is None or len(spy) == 0:
        return None
    try:
        s = spy.copy()
        idx = pd.DatetimeIndex(s.index)
        s.index = idx.tz_localize(None) if idx.tz is not None else idx
        if not exec_leg:
            end = res.get("exit_date") or res.get("last_close_date")
            return round((float(s.loc[pd.Timestamp(end), "Close"]) / float(s.loc[pd.Timestamp(res["fill_date"]), "Close"]) - 1) * 100, 2)
        if res.get("fill_exec_date") is None:
            return None
        e0 = float(s.loc[pd.Timestamp(res["fill_exec_date"]), "Open"])
        if res.get("exit_exec_date"):
            return round((float(s.loc[pd.Timestamp(res["exit_exec_date"]), "Open"]) / e0 - 1) * 100, 2)
        if res.get("exit_date"):
            return None                                       # затворена, но следващото отваряне още не съществува
        return round((float(s.loc[pd.Timestamp(res["last_close_date"]), "Close"]) / e0 - 1) * 100, 2)
    except (KeyError, ValueError, TypeError):
        return None

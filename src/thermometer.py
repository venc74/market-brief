"""
Пазарен термометър (Секция 4).
Осем индикатора + обща препоръка Offensive / Defensive / Cash.
Всеки индикатор връща {value, status, label} където status ∈ green/yellow/red.
"""
from __future__ import annotations
import datetime as dt
import json
import math
import time
import requests
import yfinance as yf

import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
import config
from src import sessions as _sessions               # 20.10.2026: без частичния днешен бар (cut_today)
from src.screener import build_universe, day_universe
from src.series_utils import last_and_week_ago


def spy_trend() -> dict:
    """
    FIX 2026-07-15: NaN от Yahoo даваше price > ma50 == False (NaN сравнения
    са винаги False) → тих фалшив "red" с етикет "SPY nan | под 50DMA". Сега:
    липсващи/NaN данни → hide=True (unknown), НЕ фалшив сигнал в нито посока.
    """
    try:
        from src import bar_assembly as _ba
        hist = _ba.patch(_sessions.cut_today(yf.Ticker("SPY").history(period="1y")), "SPY")       # 17.12.2026 (А5): + сглобеният от 5-мин. бар при застоял ден
        if hist.empty or len(hist) < 200:
            raise ValueError("insufficient SPY history")
        close = hist["Close"]
        price = float(close.iloc[-1])
        ma50 = float(close.rolling(50).mean().iloc[-1])
        ma200 = float(close.rolling(200).mean().iloc[-1])
        if any(math.isnan(v) for v in (price, ma50, ma200)):
            raise ValueError("NaN в SPY цена/MA — невалидни данни от източника")
        above50, above200 = price > ma50, price > ma200
        sma50 = close.rolling(50).mean()
        ma50_prev = float(sma50.iloc[-1 - config.REGIME_TREND_RISING_SESSIONS])          # 17.11.2026 (пакет 3): „растяща 50DMA“
        ma50_rising = ma50 > ma50_prev
        status = "green" if (above50 and above200) else ("yellow" if above200 else "red")
        # FIX 2026-09-28: разстояние до 52-седмичния връх (затваряния) — за
        # бележката за разминаване с Market Breadth; не влияе на статуса
        high_52w = float(close.iloc[-252:].max())
        return {
            "name": "SPY тренд", "value": round(price, 2),
            "as_of": hist.index[-1].date().isoformat(),                 # 16.10.2026 (В2в): датата на последния бар — денят на броячите за скрит индикатор
            "pct_from_high": round((1 - price / high_52w) * 100, 2),
            "ma50": round(ma50, 2), "ma200": round(ma200, 2),
            "above_50dma": above50, "above_200dma": above200, "status": status,
            "ma50_prev": round(ma50_prev, 2), "ma50_rising": bool(ma50_rising), "trend_ok": bool(above50 and ma50_rising),     # 17.11.2026 (пакет 3)
            **({"assembled": list(hist.attrs["assembled"])} if hist.attrs.get("assembled") else {}),                          # 17.12.2026 (А5)
            "label": f"SPY {price:.0f} | {'над' if above50 else 'под'} 50DMA, "
                     f"{'над' if above200 else 'под'} 200DMA",
        }
    except Exception as e:
        print(f"[thermo] SPY trend failed: {e}")
        return {"name": "SPY тренд", "value": None, "status": "yellow",
                "hide": True, "label": ""}


def vix_level() -> dict:
    """
    FIX 2026-08-02 (точка 11): AI-то само отбеляза методологична дупка на
    24.07.2026 — "VIX е зелен по абсолютна стойност (18.7), но 5-дневната
    промяна е +24.4%". За разлика от move_index() по-долу, тук нямаше spike
    detection — статичен праг само по ниво, без оглед на скоростта на промяна.
    Добавен symmetric spike флаг (config.VIX_SPIKE_WEEKLY_PCT, калиброван на
    2г реална VIX история — виж коментара в config.py), mirroring move_spike:
    рязка 5-дневна % промяна форсира status="red" независимо от абсолютното
    ниво. Заедно с това: period="10d"/iloc[0] замених с period="1mo"/iloc[-6]
    (same похват като move_index()) — старото давашe fuzzy "около 5 дни"
    прозорец (calendar days, не trading days), новото е точно 5 търговски дни.
    """
    try:
        hist = _sessions.cut_today(yf.Ticker("^VIX").history(period="1mo"))
        if hist.empty or len(hist) < 6:
            raise ValueError("insufficient VIX history")
        # FIX 2026-10-03 (пакет 2 т.9): прозорецът е по ДАТА (последният бар на или преди 7 календарни дни от
        # последния бар), не `.iloc[-6]` — както MOVE от 25.09. Липсващ бар местеше котвата и при праг 20% обръщаше
        # флага за скок (на 2г реална история: 5 от 499 дни; котвата се различава в 86 от 499). NaN → ValueError.
        vix, week_ago, _ = last_and_week_ago(hist["Close"])
    except Exception as e:
        print(f"[thermo] VIX failed: {e}")
        return {"name": "VIX", "value": None, "status": "yellow",
                "hide": True, "label": ""}

    pct_5d = (vix - week_ago) / week_ago * 100 if week_ago else None
    spike = pct_5d is not None and pct_5d >= config.VIX_SPIKE_WEEKLY_PCT

    if vix < config.VIX_RISK_ON:
        status = "green"
    elif vix < config.VIX_RISK_OFF:
        status = "yellow"
    else:
        status = "red"
    if spike:
        status = "red"

    spike_note = " ⚠ рязък скок" if spike else ""
    return {
        "name": "VIX", "value": round(vix, 2), "chg_5d": round(vix - week_ago, 2),
        "as_of": hist.index[-1].date().isoformat(),                         # 17.12.2026 (пакет 17.12, А2): датата на стойността
        "pct_5d": round(pct_5d, 1) if pct_5d is not None else None,
        "spike": spike, "status": status,
        "label": f"VIX {vix:.1f} ({'risk-on' if status == 'green' else 'risk-off' if status == 'red' else 'неутрално'})"
                 f"{spike_note}",
    }


def _put_call_hidden(reason: str) -> dict:
    print(f"[thermo] P/C скрит: {reason}")
    return {"name": "Put/Call (SPY)", "value": None, "status": "yellow", "hide": True, "label": ""}


def _load_put_call_history(today_iso: str) -> dict[str, float]:
    """
    {дата: P/C} от data/put_call_history.json; при липсващ/повреден файл или под PUTCALL_MIN_HISTORY записа —
    допълва се от записаните брифове (data/YYYY-MM-DD.json, термометър → "Put/Call (SPY)".value). Днешната
    дата се изключва (не се сравнява със себе си). Никога не гърми.
    """
    hist: dict[str, float] = {}
    try:
        if config.PUTCALL_HISTORY_FILE.exists():
            raw = json.loads(config.PUTCALL_HISTORY_FILE.read_text())
            hist = {k: float(v) for k, v in raw.items() if isinstance(v, (int, float)) and v > 0}
    except Exception as e:
        print(f"[thermo] P/C история: файлът е повреден ({type(e).__name__}: {e}) — ще се пресъздаде от брифовете")
        hist = {}
    if len(hist) < config.PUTCALL_MIN_HISTORY:
        try:
            for p in sorted(config.DATA_DIR.glob("20??-??-??.json")):
                if p.stem in hist:
                    continue
                for i in (json.loads(p.read_text()).get("thermometer", {}).get("indicators") or []):
                    v = i.get("raw", i.get("value"))                     # 16.11.2026 (т. 17): от 16.11 "value" е 3-дн. средно — суровата стойност е "raw"
                    if str(i.get("name", "")).startswith("Put/Call") and isinstance(v, (int, float)) and v > 0:
                        hist[p.stem] = float(v)
        except Exception as e:
            print(f"[thermo] P/C история от брифовете: {type(e).__name__}: {e}")
    hist.pop(today_iso, None)
    return hist


def _save_put_call_value(hist: dict[str, float], today_iso: str, value: float) -> None:
    try:
        config.DATA_DIR.mkdir(exist_ok=True)
        config.PUTCALL_HISTORY_FILE.write_text(json.dumps({**hist, today_iso: value}, sort_keys=True))
    except Exception as e:
        print(f"[thermo] P/C история: запис неуспешен ({type(e).__name__}: {e})")


def _evaluate_put_call(pc: float, history: list[float]) -> dict:
    """
    Чисто изчисление: percentile на днешния P/C спрямо собствената история (последните PUTCALL_LOOKBACK
    стойности, без днешната; както cot.py/IEI-HYG — дял ≤ текущото). Висок percentile (страх, contrarian) →
    зелено, нисък (самодоволство) → червено; жълто между PUTCALL_PERCENTILE_RED и _GREEN. Под
    PUTCALL_MIN_HISTORY стойности → индикаторът се скрива (не може да се калибрира).
    """
    history = history[-config.PUTCALL_LOOKBACK:]
    if len(history) < config.PUTCALL_MIN_HISTORY:
        return _put_call_hidden(f"недостатъчна история за калибриране ({len(history)} от {config.PUTCALL_MIN_HISTORY} дни)")
    pct = _percentile_rank(history, pc)
    if pct >= config.PUTCALL_PERCENTILE_GREEN:
        status, note = "green", "страх — висок за собствената история (contrarian)"
    elif pct <= config.PUTCALL_PERCENTILE_RED:
        status, note = "red", "самодоволство — ниско за собствената история"
    else:
        status, note = "yellow", "в нормалния диапазон"
    return {"name": "Put/Call (SPY)", "value": round(pc, 2), "percentile": pct, "history_days": len(history),
            "status": status,
            "label": f"P/C {pc:.2f} ({pct:.0f}-и перцентил от {len(history)} дни; {note})"}


def _evaluate_put_call_avg(pc: float, history: list[float], days: int | None = None, session: str | None = None) -> dict:
    """
    16.11.2026 (пакет 16.11, т. 17 — решение на Венци): като _evaluate_put_call, но цветът е по средното за `days` дни (днешният P/C + предишните days−1 от историята), като percentile
    спрямо историята на СЪЩОТО средно (последните PUTCALL_LOOKBACK); "raw" — днешната стойност (видима до средното). Под PUTCALL_MIN_HISTORY → скрит. Чиста функция.
    """
    days = days or config.PUTCALL_AVG_DAYS
    vals = list(history) + [pc]
    ma = [sum(vals[i - days + 1:i + 1]) / days for i in range(days - 1, len(vals))]
    hist_ma = ma[:-1][-config.PUTCALL_LOOKBACK:]
    if len(hist_ma) < config.PUTCALL_MIN_HISTORY:
        return _put_call_hidden(f"недостатъчна история за калибриране ({len(hist_ma)} от {config.PUTCALL_MIN_HISTORY} дни)")
    avg = ma[-1]
    pct = _percentile_rank(hist_ma, avg)
    if pct >= config.PUTCALL_PERCENTILE_GREEN:
        status, note = "green", "страх — висок за собствената история (contrarian)"
    elif pct <= config.PUTCALL_PERCENTILE_RED:
        status, note = "red", "самодоволство — ниско за собствената история"
    else:
        status, note = "yellow", "в нормалния диапазон"
    # 22.12.2026 (пакет 22.12, Е6): брифът (07:30 CET) и преизчисляването (09:05 Ню Йорк) са преди отварянето — обемът на веригата е от последната сесия
    # (в понеделник — петъчната): „P/C 0.78 на 18.12“, не „днес“; без сесия (стар вход) — както досега
    when = f"на {session[8:10]}.{session[5:7]}" if session and len(str(session)) >= 10 else "днес"
    out = {"name": "Put/Call (SPY)", "value": round(avg, 2), "raw": round(pc, 2), "avg_days": days, "percentile": pct, "history_days": len(hist_ma),
           "status": status,
           "label": f"P/C {pc:.2f} {when} · {days}-дн. средно {avg:.2f} ({pct:.0f}-и перцентил на средното от {len(hist_ma)} дни; {note}) — цветът е по средното"}
    if session:
        out["as_of"] = str(session)[:10]
    return out


def put_call_sentence(ind: dict | None) -> str | None:
    """
    16.11.2026 (пакет 16.11, т. 2): изречението за Put/Call — от кода, не от AI. Реално 16.11 разказът обърна смисъла: „на 7-ми перцентил … ниско самодоволство в смисъл, че
    хеджовете са малко“ — нисък P/C = малко хеджове = ВИСОКО самодоволство (плочката го казва правилно). Скрит индикатор / без percentile → None. Чиста функция.
    """
    if not ind or ind.get("hide") or ind.get("value") is None or ind.get("percentile") is None:
        return None
    n = ind.get("history_days")
    if ind.get("avg_days") and ind.get("raw") is not None:                            # 16.11.2026 (т. 17): по средното, суровата стойност — до него
        a = str(ind.get("as_of") or "")                                             # 22.12.2026 (Е6): стойността е от последната сесия
        when = f"на {a[8:10]}.{a[5:7]}:" if len(a) >= 10 else "днес"
        head = (f"Put/Call (SPY) {ind['avg_days']}-дн. средно {ind['value']:.2f} ({when} {ind['raw']:.2f}) — {ind['percentile']:.0f}-и перцентил"
                + (f" от {n} дни" if n else "") + ": ")
    else:
        head = f"Put/Call (SPY) {ind['value']:.2f} — {ind['percentile']:.0f}-и перцентил" + (f" от {n} дни" if n else "") + ": "
    # 27.11.2026 (уикенд пакет, т. 8): P/C е само информативен от 18.11 (REGIME_INFO_ONLY) — не „червено / зелено за режима“ (24–27.11 три дни подред)
    meaning = {"red": "малко хеджове спрямо собствената история — високо самодоволство (червено; само информация — не влиза в режима)",
               "green": "много хеджове спрямо собствената история — страх, сигнал в обратна посока (зелено; само информация — не влиза в режима)"}.get(
        ind.get("status"), "в нормалния диапазон за собствената история (жълто; само информация — не влиза в режима)")
    return head + meaning + "."


def market_put_call(today: dt.date | None = None) -> dict:
    """
    Пазарен P/C ratio — апроксимация чрез SPY опционната верига (CBOE total P/C изисква платен фийд).
    ПАКЕТ 2 т.3: цветът е percentile спрямо СОБСТВЕНАТА история (_evaluate_put_call), не фиксирани 1.1/0.7 (при
    медиана 1.12 те даваха зелено 54% от дните). При провал на данните или недостатъчна история
    индикаторът се СКРИВА (hide=True) — не остава видимо жълт и не влиза в броенето.
    """
    today_iso = (today or dt.date.today()).isoformat()
    try:
        spy = yf.Ticker("SPY")
        exp = spy.options[0]
        chain = spy.option_chain(exp)
        put_vol = int(chain.puts["volume"].fillna(0).sum())
        call_vol = int(chain.calls["volume"].fillna(0).sum())
        if not call_vol:
            raise ValueError("няма call обем")
        pc = put_vol / call_vol
        if math.isnan(pc) or pc <= 0:
            raise ValueError(f"невалиден P/C ({pc})")
    except Exception as e:
        return _put_call_hidden(f"{type(e).__name__}: {e}")
    hist = _load_put_call_history(today_iso)
    try:
        session = _sessions.prev_session(dt.date.fromisoformat(today_iso)).isoformat()   # 22.12.2026 (Е6): обемът — от последната сесия преди брифа
    except Exception:
        session = None
    out = _evaluate_put_call_avg(pc, list(hist[k] for k in sorted(hist)), session=session)   # 16.11.2026 (т. 17): цветът — по 3-дневното средно
    _save_put_call_value(hist, today_iso, round(pc, 4))            # днешната стойност влиза в историята и при скрит индикатор
    return out


def _is_stale(last_ts) -> bool:
    """
    True ако след последния ред от yf .history() има повече от
    config.STALENESS_MAX_LAG_SESSIONS пропуснати NYSE сесии (до 10.10: календарни дни). Пази срещу
    low-liquidity тикъри (^MOVE, ^VIX9D, ^VIX3M), при които Yahoo понякога
    спира да публикува нови точки за дни наред, а .iloc[-1] тихо продължава
    да връща същата стара стойност като "текуща" (потвърдено емпирично —
    ^MOVE/^VIX9D/^VIX3M блокираха на 2026-07-02 за >1 седмица).
    """
    last_date = last_ts.date() if hasattr(last_ts, "date") else last_ts
    # С1 (10.10.2026): в NYSE сесии, не календарни дни — виж config.STALENESS_MAX_LAG_SESSIONS (08.09: петъчен бар след празник беше "застоял")
    from src.setup_rules import is_stale_daily
    return is_stale_daily(last_date)


def _nan_last_close(hist) -> bool:
    """True ако последният Close е NaN (частичен бар от Yahoo — виж 23.09)."""
    try:
        return math.isnan(float(hist["Close"].iloc[-1]))
    except (TypeError, ValueError, IndexError, KeyError):
        return True


def move_index() -> dict:
    """
    ICE BofA MOVE Index — имплицитна волатилност на UST (2/5/10/30г опции).
    Измерва стреса в самия колатерал (трежъри), върху който стъпва целият
    репо/маржин механизъм — структурно изпреварва VIX при системни кризи
    (SVB март 2023: MOVE 130→200 за 48ч, VIX едва 26). Прагове: <100 нормално,
    100-150 повишен стрес, >150 нестабилност. Отделно следим 1-седмичен delta —
    скоростта на промяна, не само нивото, е ранният сигнал.
    """
    try:
        hist = _sessions.cut_today(yf.Ticker("^MOVE").history(period="1mo"))
        if hist.empty or len(hist) < 6:
            raise ValueError("insufficient history")
        if _is_stale(hist.index[-1]):
            raise ValueError(f"stale data — последен ред {hist.index[-1].date()}")
        val = float(hist["Close"].iloc[-1])
        # FIX 2026-09-25: прозорецът е по ДАТА, не по позиция. Дотук беше
        # `.iloc[-6]` — пет БАРА назад. На 25.09 барът за 22.09 липсваше изцяло
        # в историята на ^MOVE, и "седмица назад" стигна до 16.09 вместо до
        # 17.09 (делта +23.8 вместо +28.4). Един липсващ бар премества прозореца
        # тихо и при граничен случай може да създаде или да скрие скок.
        # Котвата е ДАТАТА НА ПОСЛЕДНИЯ БАР, не датата на run-а: така разликата
        # между двете наблюдения е винаги точно 7 календарни дни. С котва "днес"
        # run-ът в понеделник (последен бар петък) би сравнил петък с миналия
        # понеделник — 4 дни вместо 7.
        prior = hist["Close"].loc[hist.index <= hist.index[-1] - dt.timedelta(days=7)].dropna()
        if prior.empty:
            raise ValueError("няма стойност на или преди 7 дни назад")
        week_ago = float(prior.iloc[-1])
        # FIX 2026-09-23: NaN тук е ПО-ЛОШ от видимия "nan" при IEI/HYG.
        # Сравненията с NaN са винаги False, затова статусът пада в else-клона
        # → "red" — фалшив червен, който влиза в броенето за режима ("2
        # червени → Defensive, 3+ → Cash"). Hard override-ът не е засегнат
        # (`move_val > 150` с NaN е False), но броенето е.
        if math.isnan(val) or math.isnan(week_ago):
            raise ValueError(f"NaN Close — последен ред {hist.index[-1].date()}")
        delta = val - week_ago
        spike = delta >= config.MOVE_SPIKE_WEEKLY_DELTA

        if val < config.MOVE_YELLOW_THRESHOLD:
            status = "green"
        elif val < config.MOVE_RED_THRESHOLD:
            status = "yellow"
        else:
            status = "red"
        if spike:
            status = "red"

        spike_note = " ⚠ рязък скок" if spike else ""
        return {
            "name": "MOVE (Bond Vol)", "value": round(val, 1),
            "as_of": hist.index[-1].date().isoformat(),                 # 16.10.2026 (В2в): денят на хистерезиса — повторената стойност (облигационен празник) не е нов ден
            "delta_1w": round(delta, 1), "spike": spike, "status": status,
            # FIX 2026-09-28: изрично "пункта" — на 28.09 макро текстът цитира
            # делтата (+15.4 пункта) като "+15.4%" (реалната % промяна е +19.05%)
            "label": f"MOVE {val:.0f} ({delta:+.0f} пункта/седмица){spike_note}",
        }
    except Exception as e:
        print(f"[thermo] MOVE failed: {e}")
        return {"name": "MOVE (Bond Vol)", "value": None, "status": "yellow",
                "hide": True, "label": ""}


def vix_term_structure() -> dict:
    """
    VIX term structure — форма на кривата на имплицитна волатилност
    (^VIX9D 9-дневна, ^VIX 30-дневна, ^VIX3M 3-месечна). Нормално: contango
    (VIX9D < VIX < VIX3M) — пазарът очаква повече несигурност в бъдещето,
    отколкото сега. Backwardation (VIX9D > VIX3M, низходяща крива) означава,
    че краткосрочният страх е по-голям от дългосрочния — класически ранен
    сигнал за остър, непосредствен стрес (вижда се точно преди/по време на
    резки корекции). Следим ratio = VIX9D / VIX3M вместо самите нива.
    """
    try:
        hist9d = _sessions.cut_today(yf.Ticker("^VIX9D").history(period="5d"))
        hist_mid = _sessions.cut_today(yf.Ticker("^VIX").history(period="5d"))
        hist3m = _sessions.cut_today(yf.Ticker("^VIX3M").history(period="5d"))
        if hist9d.empty or hist_mid.empty or hist3m.empty:
            raise ValueError("insufficient VIX9D/VIX/VIX3M data")
        # 23.12.2026 (пакет 23.12-б, т. 7): стойностите — от ЕДИН ден. До 23.12 всяка серия даваше последния си ред: след преизчисляването в 15:05 VIX беше
        # от 21.12 (Yahoo без бар за 22.12, day_fill — „missing“), VIX9D и VIX3M — от 22.12 (попълнени), а датата на уреда — 21.12 (най-старата). Сега ratio-то —
        # от последния общ ден на VIX9D и VIX3M (по дата — ^VIX е в часовата зона на Чикаго, другите — на Ню Йорк; редът без Close не е ден); VIX — същия
        # ден или „VIX не е проверен за ДД.ММ“; as_of — денят на ratio-то.
        by_day = lambda h: {i.date(): float(v) for i, v in h["Close"].items() if v == v}
        d9, dm, d3 = by_day(hist9d), by_day(hist_mid), by_day(hist3m)
        common = sorted(set(d9) & set(d3))
        if not common:
            raise ValueError("insufficient VIX9D/VIX3M data (няма общ ден)")
        day = common[-1]
        if _is_stale(day):
            raise ValueError(f"stale data — VIX9D / VIX3M {day}")
        vix9d, vix3m = d9[day], d3[day]
        vix_mid = dm.get(day)
        # FIX 2026-09-23: `not vix9d` НЕ хваща NaN — NaN е truthy. Без тази
        # проверка ratio=NaN пада в else-клона → "backwardation — остър стрес",
        # фалшив червен, който влиза в броенето за режима (виж move_index).
        if any(math.isnan(v) for v in (vix9d, vix3m)):
            raise ValueError(f"NaN Close — VIX9D {vix9d} / VIX {vix_mid} / VIX3M {vix3m}")
        if not vix9d or not vix3m:
            raise ValueError("insufficient VIX9D/VIX3M data")
        ratio = vix9d / vix3m

        status, note = vix_term_note(ratio)

        return {
            "name": "VIX Term Structure", "value": round(ratio, 3), "status": status,
            "as_of": day.isoformat(),                                                      # 23.12.2026 (т. 7): денят на трите (до 23.12 — най-старата от трите)
            "label": f"VIX9D {vix9d:.1f} / " + (f"VIX {vix_mid:.1f}" if vix_mid is not None else f"VIX не е проверен за {day.strftime('%d.%m')}")
                     + f" / VIX3M {vix3m:.1f} → ratio {ratio_text(ratio)} ({note})",
        }
    except Exception as e:
        print(f"[thermo] VIX term structure failed: {e}")
        return {"name": "VIX Term Structure", "value": None, "status": "yellow",
                "hide": True, "label": ""}




def ratio_text(ratio: float) -> str:
    """
    17.12.2026 (пакет 17.12, Д8): VIX9D / VIX3M с три знака. Реално: „ratio 1.10“ при 1.097 — под прага на backwardation (жълто), а на вид — на прага.
    19.12.2026 (пакет 19.12, Г3): винаги, не само около праговете — на 18.12 плочката показваше 0.885, а текстът под нея 0.89. Чиста функция.
    """
    return f"{ratio:.3f}"


def vix_term_note(ratio: float) -> tuple[str, str]:
    """
    10.12.2026 (пакет 10.12, В3): цветът и думата на VIX9D / VIX3M. Цветът — както досега (праговете в config; уредът се брои); думата — по-точна: до 10.12 всичко между 1.00
    и 1.10 беше „леко изравняване“, а при 1.07 (08.12) VIX9D е 7% над VIX3M — кривата е обърната в късия край. Сега: < 1.00 — contango; 1.00–1.02 — изравнена;
    1.02–1.10 — „обърната в късия край: VIX9D с N% над VIX3M“; ≥ 1.10 — backwardation, остър стрес. Чиста функция.
    """
    if ratio < config.VIX_TERM_WARNING_THRESHOLD:
        return "green", "contango, нормално"
    if ratio < config.VIX_TERM_BACKWARDATION_THRESHOLD:
        if ratio < config.VIX_TERM_WARNING_THRESHOLD + config.VIX_TERM_FLAT_BAND:
            return "yellow", "изравнена — VIX9D ≈ VIX3M, contango-то изчезна"
        return "yellow", f"обърната в късия край — VIX9D с {(ratio - 1) * 100:.0f}% над VIX3M: защитата за дните напред е по-скъпа от тримесечната"
    return "red", "backwardation — остър стрес ⚠"


def oas_span(x: dict | None) -> str:
    """10.12.2026 (пакет 10.12, В4): за колко години е перцентилът на HY / IG OAS — FRED дава история от 12.2023 → „~3 г.“; без дати → "". Чиста функция."""
    try:
        a, b = dt.date.fromisoformat(str(x["history_from"])[:10]), dt.date.fromisoformat(str(x["as_of"])[:10])
        y = (b - a).days / 365.25
        return f"~{y:.0f} г." if y >= 1.5 else f"~{y * 12:.0f} мес."
    except Exception:
        return ""


def _pct_ord(p: float, ref: float | None = None, near: float = 2.0) -> str:
    """
    Перцентилът за текст (08.10, 2д; от 19.12, Г4 — един формат навсякъде: „87-и перцентил“, не „87. percentile“): цяло число ("91-и"), а на по-малко от `near` пункта от прага (по подразбиране прагът на IEI/HYG spike) — с един знак след запетаята ("90.4"),
    за да не изглежда "90-и" като над или под прага. "{_pct_ord(p)} перцентил" → "91-и перцентил" / "90.4-и перцентил".
    """
    ref = config.IEI_HYG_ROC_SPIKE_PERCENTILE if ref is None else ref
    return f"{p:.1f}-и" if abs(p - ref) < near else f"{p:.0f}-и"


def _percentile_rank(history: list[float], current: float) -> float:
    """Same конвенция като cot.py: _percentile_rank — среща умишлено дублирана
    локално вместо cross-module import на частна функция (self-contained
    модули, виж останалите src/*.py)."""
    if not history:
        return 50.0
    below_or_eq = sum(1 for v in history if v <= current)
    return round(100.0 * below_or_eq / len(history), 1)


def _evaluate_credit_spread(ratio, legs: dict | None = None) -> dict:
    """
    Чисто изчисление върху вече изтеглена, дата-сортирана IEI/HYG ratio
    серия — разделено от credit_spread_proxy() (fetch+orchestration), за да
    може backtest/regression тестове да го викат directamente с исторически
    ratio срез, БЕЗ да пипат мрежата (same принцип като cot._market_extreme
    vs cot.get_extremes(), glb_screener._evaluate_ticker vs screen()).

    Level компонент: percentile на текущия ratio спрямо trailing
    IEI_HYG_LOOKBACK_DAYS прозорец (изключвайки самия current ред от
    референтната история, same конвенция като COT percentile-a) — ниска
    percentile (ratio близо до дъното на скорошния си range = spreads
    исторически tight) = late-cycle complacency флаг.

    RoC компонент: IEI_HYG_ROC_WINDOW_DAYS-дневен % change, самият той
    percentile-ranked спрямо собствения trailing прозорец — self-calibrating
    спрямо конкретния режим, не фиксирана магнитуда (backtest потвърди: по-
    леки събития като Aug'24 yen carry unwind никога не прекосяват фиксиран
    % праг калибриран за GFC/COVID сериозност).
    """
    need = config.IEI_HYG_LOOKBACK_DAYS + config.IEI_HYG_ROC_WINDOW_DAYS + 1
    if len(ratio) < need:
        raise ValueError(f"недостатъчна история ({len(ratio)} дни, нужни ≥{need})")

    window_all = ratio.iloc[-(config.IEI_HYG_LOOKBACK_DAYS + 1):]
    current = float(window_all.iloc[-1])
    level_pct = _percentile_rank(window_all.iloc[:-1].tolist(), current)

    roc = ratio.pct_change(config.IEI_HYG_ROC_WINDOW_DAYS) * 100
    roc_window_all = roc.iloc[-(config.IEI_HYG_LOOKBACK_DAYS + 1):].dropna()
    current_roc = float(roc_window_all.iloc[-1])
    roc_pct = _percentile_rank(roc_window_all.iloc[:-1].tolist(), current_roc)

    spike = roc_pct >= config.IEI_HYG_ROC_SPIKE_PERCENTILE
    complacency = level_pct <= config.IEI_HYG_LEVEL_PERCENTILE_LOW

    if spike:
        status = "red"
    elif complacency:
        status = "yellow"
    else:
        status = "green"

    note = (" ⚠ рязък скок (лихви + кредит)" if spike else
           (" (late-cycle complacency)" if complacency else ""))
    # 19.10.2026 (етап 2, доп. т. 3): RoC на отношението ≈ промяната на IEI минус промяната на HYG (ln R = ln IEI − ln HYG) — кой крак движи "скока". 19.10: +1.0% = IEI +0.95%
    # (лихвите падат) и HYG −0.07% (кредитът почти неподвижен) — не "разширяване на credit risk premium". `legs` = {"IEI": Close, "HYG": Close} по същите дати като ratio.
    leg = {}
    for k in ("IEI", "HYG"):
        try:
            c = (legs or {})[k].reindex(ratio.index).dropna()
            if len(c) > config.IEI_HYG_ROC_WINDOW_DAYS:
                leg[k] = round((float(c.iloc[-1]) / float(c.iloc[-1 - config.IEI_HYG_ROC_WINDOW_DAYS]) - 1) * 100, 2)
        except Exception:
            pass
    legs_txt = f" (IEI {leg['IEI']:+.1f}%, HYG {leg['HYG']:+.1f}%)" if len(leg) == 2 else ""
    # 12.10.2026: посоката на RoC от кода (сега срещу преди IEI_HYG_ROC_TREND_SESSIONS сесии) — за промпта; моделът пишеше "ускоряваща се", когато RoC спадаше
    n_back = config.IEI_HYG_ROC_TREND_SESSIONS
    roc_valid = roc.dropna()
    roc_prev = float(roc_valid.iloc[-1 - n_back]) if len(roc_valid) > n_back else None
    trend = None if roc_prev is None else ("rising" if round(current_roc, 2) > round(roc_prev, 2) else "falling" if round(current_roc, 2) < round(roc_prev, 2) else "flat")
    trend_text = None if trend is None else (
        f"{config.IEI_HYG_ROC_WINDOW_DAYS}-дневната RoC е {current_roc:+.2f}% срещу {roc_prev:+.2f}% преди {n_back} сесии — "
        + {"rising": "расте (ускорява се)", "falling": "спада (забавя се)", "flat": "без промяна"}[trend])
    return {
        "name": "IEI/HYG (Credit Spread)", "value": round(current, 4),
        "as_of": ratio.index[-1].date().isoformat() if hasattr(ratio.index[-1], "date") else None,     # 16.10.2026 (В2в): денят на хистерезиса
        "level_percentile": level_pct, "roc_10d_pct": round(current_roc, 2),
        "roc_percentile": roc_pct, "spike": spike, "status": status,
        "roc_10d_pct_prev": round(roc_prev, 2) if roc_prev is not None else None, "roc_trend": trend, "roc_trend_text": trend_text,
        **({"iei_10d_pct": leg["IEI"], "hyg_10d_pct": leg["HYG"]} if len(leg) == 2 else {}),
        "label": f"IEI/HYG {current:.3f} ({level_pct:.0f}-и перцентил) · "
                 f"{config.IEI_HYG_ROC_WINDOW_DAYS}д RoC {current_roc:+.1f}%{legs_txt} "
                 f"({_pct_ord(roc_pct)} перцентил){note}",
    }


def credit_spread_proxy() -> dict:
    """
    IEI/HYG — 3-7г Treasury спрямо High-Yield Corporate Bond ETF, established
    credit spread proxy. Backtest (Venci, 2026-08-2x, 4 известни кризисни
    прозореца — GFC 2007-08, late-2018 selloff, COVID crash 2020, Aug'24 yen
    carry unwind) потвърди паттърна directamente — виж _evaluate_credit_
    spread() и config.py IEI_HYG_* коментарите за пълния rationale.

    Hard override (виж build_thermometer): spike форсира Defensive, НЕЗАВИСИМ
    трети тригер до VIX>30/MOVE, не дублиране на MOVE логиката. MOVE мери
    имплицитна волатилност в UST опциите — bond PRICE volatility, деривативен
    пазар. IEI/HYG spike мери разширяване на CREDIT RISK PREMIUM-а между
    risk-free и high-yield — реален cash-bond пазар, компенсация за default
    риск, различен ъгъл на стреса. Двата индикатора могат легитимно да се
    разминат (MOVE спокоен, докато credit spreads вече горят, или обратното)
    — затова е трети независим тригер, не redundant echo на MOVE.
    """
    try:
        iei = _sessions.cut_today(yf.Ticker("IEI").history(period="3y"))
        hyg = _sessions.cut_today(yf.Ticker("HYG").history(period="3y"))
        if iei.empty or hyg.empty:
            raise ValueError("insufficient IEI/HYG history")
        if _is_stale(iei.index[-1]) or _is_stale(hyg.index[-1]):
            raise ValueError(f"stale data — IEI {iei.index[-1].date()} / "
                             f"HYG {hyg.index[-1].date()}")
        # FIX 2026-09-23: трети случай, който двете проверки по-горе не хващат —
        # непразен frame със СВЕЖ индекс, но NaN в Close. Потвърдено на 23.09:
        # Yahoo върна частичен бар за 22.09 (High/Low налични, Close = NaN), и
        # индикаторът излезе като видим "nan" вместо скрит. Случвало се е и на
        # 04.09. NaN = липсващи данни → hide, както при празен/застоял frame.
        if _nan_last_close(iei) or _nan_last_close(hyg):
            raise ValueError(f"NaN Close в последния ред — IEI {iei.index[-1].date()} / "
                             f"HYG {hyg.index[-1].date()}")

        common = iei.index.intersection(hyg.index)
        ratio = (iei.loc[common, "Close"] / hyg.loc[common, "Close"]).sort_index()
        return _evaluate_credit_spread(ratio, {"IEI": iei.loc[common, "Close"], "HYG": hyg.loc[common, "Close"]})     # 19.10.2026: и двата крака за разлагането
    except Exception as e:
        print(f"[thermo] IEI/HYG credit spread failed: {e}")
        return {"name": "IEI/HYG (Credit Spread)", "value": None, "status": "yellow",
                "hide": True, "label": ""}


def market_breadth() -> dict:
    """
    Market Breadth (% над 40dMA) — 9-ти термометър индикатор. Собствено
    изчислен breadth proxy, inspired by T2108 методологията (Worden/TC2000
    — % NYSE тикъри над 40-дневната им MA), НО изчислен върху НАШИЯ ВЕЧЕ
    съществуващ universe (screener.build_universe() — S&P500+Nasdaq100+
    MidCap400), НЕ буквален NYSE T2108. Feasibility проверка 2026-08-15
    потвърди: няма готов безплатен T2108 feed (нито yfinance ^T2108/^NYSI/
    ^NYMO/^NYAD — всички 404, нито друг безплатен API — T2108 е proprietary
    TC2000/Worden). Explicit различно име навсякъде — nашият universe е по-
    широк и Nasdaq-тежък спрямо истинския NYSE-специфичен T2108, структурно
    различна (макар корелирана) мярка — не бива да се представя за буквален
    T2108. "methodology_note" по-долу се показва като tooltip в dashboard-а
    (виж dashboard.html.j2).

    Reuse на screener.build_universe() + established batch fetch паттърн
    (batch_size, group_by="ticker", threads=True, sleep между batch-овете —
    виж screener.technical_screen()/glb_screener.screen()). period="3mo" е
    достатъчно за 40-дневна MA, много по-лек payload от GLB-ския period="max".
    Empирично тествано 2026-08-15: 903 тикъра, 38s, 0 грешки, 0 rate limiting.

    Mean-reverting zoни (за разлика от повечето останали индикатори, "по-
    високо не е по-добре"):
      >80%    жълто — overbought, твърде много акции разтегнати над MA
      40-80%  зелено — здравословна ширина
      20-40%  жълто — слаба/тясна ширина (FIX 2026-09-28; до тогава зелено)
      10-20%  жълто — приближава капитулация
      <10%    "red" МЕХАНИЧНО (участва в regime броенето като останалите
              индикатори — краткосрочен breadth collapse си остава risk-off
              сигнал за самия термометър). Текстът (09.10.2026): "oversold,
              вероятен отскок — не е сигнал за дъно" + измерената цифра
              (config.BREADTH_OVERSOLD_STATS: 8 от 17 епизода са последвани от
              ≥5% по-ниско затваряне на SPY за 3 месеца) — приложено само към
              label текста, не към status полето. До 09.10 текстът казваше
              "исторически bottoming зона, contrarian bullish".

    Graceful: провал на universe fetch, batch download, или под sanity
    прага BREADTH_MIN_VALID_TICKERS валидни тикъри → hide=True, same
    паттърн като move_index()/vix_term_structure().
    """
    try:
        universe = day_universe()                                              # 11.11.2026 (т. 2): универсът за деня
        if not universe:
            raise ValueError("празен universe")

        above, total = 0, 0
        per_day: dict = {}
        back: dict = {}                                              # 19.12.2026 (пакет 19.12, Б1): {сесия: [над, общо]} за последните сесии — от същото теглене, за липсваща точка
        last_days: dict = {}                                         # 17.12.2026 (пакет 17.12, А2): датата на последния бар по тикър → най-честата
        batches = batches_failed = 0                                 # 20.10.2026 (етап 3б): частичен провал → банер (data_warnings), не тих по-малък универс
        for i in range(0, len(universe), config.BREADTH_BATCH_SIZE):
            batch = universe[i:i + config.BREADTH_BATCH_SIZE]
            batches += 1
            try:
                data = _sessions.cut_today(yf.download(batch, period="3mo", progress=False,
                                                       auto_adjust=True, group_by="ticker", threads=True))
            except Exception as e:
                print(f"[thermo] breadth batch {i} fetch грешка: {e}")
                batches_failed += 1
                continue
            for sym in batch:
                try:
                    df = data[sym].dropna() if len(batch) > 1 else data.dropna()
                    if len(df) < 40:
                        continue
                    close = df["Close"]
                    ma = close.rolling(40).mean()
                    sma40 = float(ma.iloc[-1])
                    last = float(close.iloc[-1])
                    if math.isnan(sma40):
                        continue
                    total += 1
                    try:
                        _d = df.index[-1].date().isoformat()
                        last_days[_d] = last_days.get(_d, 0) + 1
                    except Exception:
                        _d = None
                    per_day.setdefault(_d, [0, 0])                  # fixes-2812 (т. 2): {последен бар: [над, общо]} — процентът е само за най-честия ден
                    per_day[_d][1] += 1
                    if last > sma40:
                        above += 1
                        per_day[_d][0] += 1
                    for _i in range(2, min(len(close), config.BREADTH_BACK_SESSIONS + 1) + 1):
                        if not math.isnan(float(ma.iloc[-_i])):
                            _b = back.setdefault(df.index[-_i].date().isoformat(), [0, 0])
                            _b[0] += int(float(close.iloc[-_i]) > float(ma.iloc[-_i]))
                            _b[1] += 1
                except Exception:
                    continue
            time.sleep(1)  # не дразним Yahoo, same дисциплина като screener.py

        # fixes-2812 (т. 2, 24.12.2026): тикър с последен бар отпреди деня (Yahoo в нощното обновяване — 200 от 917 за 23.12) не е „под“ или „над“ за деня — вън от броя
        stale_n = 0
        if last_days:
            _top = max(last_days, key=last_days.get)
            stale_n = total - per_day.get(_top, [0, 0])[1]
            if stale_n:
                above, total = per_day[_top]
        if total < config.BREADTH_MIN_VALID_TICKERS:
            raise ValueError(f"твърде малко валидни тикъри ({total}) за надежден %")

        pct = above / total * 100
    except Exception as e:
        print(f"[thermo] Market Breadth failed: {e}")
        return {"name": "Market Breadth (% над 40dMA)", "value": None,
                "status": "yellow", "hide": True, "label": ""}

    if pct < config.BREADTH_CAPITULATION_THRESHOLD:
        st = config.BREADTH_OVERSOLD_STATS
        status, note = "red", (f"oversold, вероятен отскок — не е сигнал за дъно: в {st['lower_5pct']} от {st['episodes']} исторически епизода "
                               f"(собствен breadth, 2006–2026) SPY е затворил поне 5% по-ниско в следващите 3 месеца")
    elif pct < config.BREADTH_HEALTHY_LOW:
        status, note = "yellow", "приближава капитулация"
    elif pct < config.BREADTH_WEAK_THRESHOLD:
        status, note = "yellow", "слаба/тясна ширина"  # FIX 2026-09-28, виж config.py
    elif pct <= config.BREADTH_OVERBOUGHT_THRESHOLD:
        status, note = "green", "здравословна ширина"
    else:
        status, note = "yellow", "overbought — разтегнато над 40dMA"

    return {
        "name": "Market Breadth (% над 40dMA)", "value": round(pct, 1),
        "universe_size": total, "status": status,
        "universe_total": len(universe), "missing_n": len(universe) - total, "batches": batches, "batches_failed": batches_failed,
        **({"stale_n": stale_n} if stale_n else {}),                                      # fixes-2812 (т. 2): с бар отпреди деня — вън от броя
        "as_of": max(last_days, key=last_days.get) if last_days else None,                 # 17.12.2026 (А2): най-честата дата на последния бар     # 20.10.2026: фон 0–3 от 903 (48 брифа)
        "back": {d: round(a / n * 100, 1) for d, (a, n) in sorted(back.items()) if n >= config.BREADTH_MIN_VALID_TICKERS},          # 19.12.2026 (Б1): breadth_relative го свива до "filled"
        "label": f"{pct:.1f}% над 40dMA ({note})",
        "methodology_note": ("Inspired by T2108 методология (Worden/TC2000), но изчислено "
                             "върху собствен universe (S&P500+Nasdaq100+MidCap400) — "
                             "НЕ буквален NYSE T2108."),
    }


def breadth_history(today: str | None = None, n: int | None = None) -> list[tuple[str, float]]:
    """
    18.11.2026 (спешно, т. 5): [(дата, % над 40dMA)] от записаните брифове ПРЕДИ `today` (config.DATA_DIR/ГГГГ-ММ-ДД.json; скритите и без стойност — вън), последните n
    (config.BREADTH_HIST_BRIEFS). Нечетим файл — пропуснат. Без файлове → [].
    """
    out = []
    for f in sorted(config.DATA_DIR.glob("20[0-9][0-9]-[0-9][0-9]-[0-9][0-9].json")):
        if today and f.stem >= today:
            continue
        try:
            b = json.loads(f.read_text(encoding="utf-8"))
            ind = next((i for i in (b.get("thermometer") or {}).get("indicators") or [] if str(i.get("name", "")).startswith("Market Breadth")), None)
        except Exception:
            continue
        v = (ind or {}).get("value")
        if isinstance(v, (int, float)) and not (ind or {}).get("hide"):
            dd = brief_data_date(b, ind, f.stem)
            if out and dd and out[-1][2] == dd:                                 # 17.12.2026 (пакет 17.12, А3): същата сесия като предишния бриф — не е нова точка
                continue
            out.append((f.stem, float(v), dd))
    return out[-(n or config.BREADTH_HIST_BRIEFS):]


def breadth_filled(today: str | None = None, n: int = 15) -> dict[str, float]:
    """19.12.2026 (пакет 19.12, Б1): {сесия: %} — точките, попълнени от цените на универса в последните n записани брифа (уредът, поле "filled")."""
    out: dict = {}
    for f in sorted(p for p in config.DATA_DIR.glob("20[0-9][0-9]-[0-9][0-9]-[0-9][0-9].json") if not today or p.stem < today)[-n:]:
        try:
            ind = next((i for i in (json.loads(f.read_text(encoding="utf-8")).get("thermometer") or {}).get("indicators") or [] if str(i.get("name", "")).startswith("Market Breadth")), None)
            out.update({d: float(v) for d, v in ((ind or {}).get("filled") or {}).items()})
        except Exception:
            continue
    return out


def brief_data_date(b: dict, ind: dict | None, stem: str) -> str | None:
    """
    17.12.2026 (пакет 17.12, А3): сесията, от която е стойността в записан бриф — as_of на уреда (от 17.12), иначе bar_freshness при застоял бар (data_from — 16.12: 14.12),
    иначе последната сесия преди брифа (sessions.prev_session). Чиста функция; грешка → None.
    """
    try:
        if (ind or {}).get("as_of"):
            return str(ind["as_of"])[:10]
        bf = (b or {}).get("bar_freshness") or {}
        if bf.get("ok") is False and bf.get("data_from"):
            return str(bf["data_from"])[:10]
        return _sessions.prev_session(stem).isoformat()
    except Exception:
        return None


def breadth_color_note() -> str:
    """
    17.12.2026 (пакет 17.12, Б2): цветът на плочката е по АБСОЛЮТНИЯ праг (market_breadth), думата („слаба / в средата / силна“) — по перцентила сред брифовете. До 17.12
    вторият праг не се виждаше: „слаба“ (под 25-и перцентил) при жълто, а червено — само под 10% (от 14.08 нито веднъж; най-ниско 17.6% на 01.10). Червеното се брои за Cash
    като другите броени уреди. Чиста функция.
    """
    return (f"цвят по абсолютния праг: червено под {config.BREADTH_CAPITULATION_THRESHOLD:g}% (брои се за Cash), жълто {config.BREADTH_CAPITULATION_THRESHOLD:g}–"
            f"{config.BREADTH_WEAK_THRESHOLD:g}% и над {config.BREADTH_OVERBOUGHT_THRESHOLD:g}%, зелено {config.BREADTH_WEAK_THRESHOLD:g}–{config.BREADTH_OVERBOUGHT_THRESHOLD:g}%")


def _breadth_direction(v: float, as_of: str | None, hist3: list, filled: dict) -> tuple[str, float | None, str | None]:
    """
    19.12.2026 (пакет 19.12, Б1): „за 5 сесии“ по ДАТАТА на сесията, не по мястото в списъка. 18.12: 15.12 няма точка (застоял бар, дубликатът е махнат на 17.12) и петата назад
    беше 09.12 (52.2%) вместо 10.12 (33.7%). Липсваща сесия — от цените на универса (filled), иначе „няма точка за ДД.ММ“. → (текст, стойността, сесията). Чиста функция.
    """
    from src import sessions
    k = config.BREADTH_DIR_SESSIONS
    d = dt.date.fromisoformat(as_of)
    for _ in range(k):
        d = sessions.prev_session(d)
    day = d.isoformat()
    prev = {**filled, **{h[2]: h[1] for h in hist3 if len(h) >= 3 and h[2]}}.get(day)
    if prev is None:
        return f" · за {k} сесии: няма точка за {d:%d.%m}", None, day
    ch = v - prev
    w = "стеснява се" if ch <= -config.BREADTH_DIR_DEADZONE_PP else "разширява се" if ch >= config.BREADTH_DIR_DEADZONE_PP else f"без ясна посока (под ±{config.BREADTH_DIR_DEADZONE_PP:g} п.п.)"
    src = ", от цените на универса" if day in filled and not any(len(h) >= 3 and h[2] == day for h in hist3) else ""
    return f" · за {k} сесии ({d:%d.%m}{src}) {prev:.1f}% → {v:.1f}% — {w}", prev, day


def breadth_fill(ind: dict, hist3: list, filled: dict | None = None) -> dict[str, float]:
    """
    19.12.2026 (Б1): липсващите точки между първата и последната сесия на прозореца от back (същото теглене) — само сесии без бриф. Маха "back" от уреда; → {сесия: %} (и по-старите
    попълнени), новите — в ind["filled"]. Чиста функция върху ind.
    """
    back, filled = ind.pop("back", None) or {}, dict(filled or {})
    have = {h[2] for h in hist3 if len(h) >= 3 and h[2]}
    new = {d: x for d, x in back.items() if d not in have and d not in filled and d != ind.get("as_of") and have and d > min(have)}
    if new:
        ind["filled"] = new
    return {**filled, **new}


def breadth_relative(ind: dict, hist: list[tuple[str, float]], filled: dict | None = None) -> dict:
    """
    18.11.2026 (спешно, т. 5): етикетът на ширината спрямо собствената история — перцентил сред `hist` (записаните брифове преди днес), праговете с техните стойности и посоката
    за config.BREADTH_DIR_SESSIONS сесии. До 18.11 — абсолютен праг („здравословна ширина“ при 40–80%; 56 от 69 брифа). Статусът (цветът, броенето за Cash) не се пипа;
    под 10% и над 80% абсолютната бележка остава (измерена — config.BREADTH_OVERSOLD_STATS). История под config.BREADTH_HIST_MIN → етикетът казва абсолютния праг. → ind
    (+ "relative"). Чиста функция. Реално, 18.11: 55.6% — 66-и перцентил от 68 брифа, за 5 сесии 68.1% → 55.6% — стеснява се.
    """
    v = ind.get("value")
    if ind.get("hide") or not isinstance(v, (int, float)):
        return ind
    # 17.12.2026 (пакет 17.12, А3): днешната стойност е от същата сесия като последната точка в историята (застоял бар — 16.12: 14.12, като в брифа от 15.12) → тази точка
    # е самата днешна стойност: вън от перцентила и от „от предишния бриф“, с изрична бележка. hist — (дата, стойност[, сесия]).
    hist3 = list(hist or [])
    filled = breadth_fill(ind, hist3, filled)                                   # 19.12.2026 (Б1)
    same = None
    if hist and len(hist[-1]) >= 3 and ind.get("as_of") and hist[-1][2] == str(ind["as_of"])[:10]:
        same = hist[-1]
        hist = hist[:-1]
    hist = [tuple(h[:2]) for h in hist or []]
    vals = [x for _, x in hist or []]
    extreme = v < config.BREADTH_CAPITULATION_THRESHOLD or v > config.BREADTH_OVERBOUGHT_THRESHOLD
    old_note = ind.get("label", "").split(" (", 1)[1].rsplit(")", 1)[0] if " (" in ind.get("label", "") else ""
    if len(vals) < config.BREADTH_HIST_MIN:
        ind["relative"] = {"n": len(vals)}
        ind["label"] = (f"{v:.1f}% над 40dMA ({old_note}; по абсолютния праг — историята е {len(vals)} брифа, под {config.BREADTH_HIST_MIN}: "
                        f"{config.BREADTH_WEAK_THRESHOLD:.0f}–{config.BREADTH_OVERBOUGHT_THRESHOLD:.0f}% — здравословна) · {breadth_color_note()}")
        return ind
    # 19.12.2026 (пакет 19.12, Б2): ЕДИН метод — прагът е стойността от историята, при която делът „≤ нея“ стига 25% / 75%; думата и перцентилът са спрямо същия брой. До 19.12
    # прагът беше с интерполация (np.percentile), а думата — по закръгления дял: 18.12 — „31.0% — в средата“ до „под 25-и = 31.2% — слаба“.
    asc, cnt = sorted(vals), sum(1 for x in vals if x <= v)
    pct = cnt * 100 // len(vals)
    lo, hi = (asc[max(1, math.ceil(len(vals) * q / 100)) - 1] for q in (config.BREADTH_REL_LOW_PCT, config.BREADTH_REL_HIGH_PCT))
    word = ("слаба" if v < lo else "силна" if v >= hi else "в средата") + " спрямо собствената история"
    k = config.BREADTH_DIR_SESSIONS
    prev, prev_session = (vals[-k] if len(vals) >= k else None), None
    if ind.get("as_of") and any(len(h) >= 3 and h[2] for h in hist3):            # 19.12.2026 (Б1): по датата на сесията
        dirw, prev, prev_session = _breadth_direction(v, str(ind["as_of"])[:10], hist3, filled)
    elif prev is None:
        dirw = ""
    else:
        d = v - prev
        dirw = (f" · за {k} сесии {prev:.1f}% → {v:.1f}% — " + ("стеснява се" if d <= -config.BREADTH_DIR_DEADZONE_PP else "разширява се" if d >= config.BREADTH_DIR_DEADZONE_PP
                                                             else f"без ясна посока (под ±{config.BREADTH_DIR_DEADZONE_PP:g} п.п.)"))
    # 10.12.2026 (пакет 10.12, В8): и дневната промяна — от предишния записан бриф, с датата му (пропуснат бриф → датата го казва)
    p1d, p1 = hist[-1]
    day = f" · от предишния бриф ({p1d[8:10]}.{p1d[5:7]}) {p1:.1f}% → {v:.1f}%, {v - p1:+.1f} п.п."
    if same:                                                                    # 17.12.2026 (А3): вместо „28.1% → 28.1%, +0.0 п.п.“ (16.12)
        sd = same[2]
        day = f" · стойността е от {sd[8:10]}.{sd[5:7]}, като в брифа от {same[0][8:10]}.{same[0][5:7]} — дневният бар не е обновен, не е нова точка"
    dirw = day + dirw
    since = hist[0][0]
    ind["relative"] = {"n": len(vals), "since": since, "pct": pct, "low": round(lo, 1), "high": round(hi, 1), "prev": prev, "word": word, **({"prev_session": prev_session} if prev_session else {}),
                       "prev_day": {"date": p1d, "value": p1, "chg_pp": round(v - p1, 1)}}
    if same:
        ind["relative"]["same_session_as"] = same[0]
    ind["label"] = (f"{v:.1f}% над 40dMA — {word}: {pct}-и перцентил от {len(vals)} брифа (от {since[8:10]}.{since[5:7]}; праг: под {config.BREADTH_REL_LOW_PCT:g}-и = {lo:.1f}% — слаба, "
                    f"от {config.BREADTH_REL_HIGH_PCT:g}-и = {hi:.1f}% — силна){dirw}" + (f" · {old_note}" if extreme and old_note else "")
                    + f" · {breadth_color_note()}")                              # 17.12.2026 (Б2): и прагът за цвета
    return ind


def _breadth_divergence(indicators: list[dict]) -> None:
    """
    FIX 2026-09-28: бележка при разминаване — SPY близо до 52-седмичния връх,
    а под BREADTH_WEAK_THRESHOLD% от акциите са над 40dMA (тесен пазар).
    Само етикет + поле "divergence"; статусът и броенето не се пипат.
    """
    spy = next((i for i in indicators if i.get("name") == "SPY тренд"), None)
    br = next((i for i in indicators if i.get("name", "").startswith("Market Breadth")), None)
    if not (spy and br) or spy.get("hide") or br.get("hide"):
        return
    gap, val = spy.get("pct_from_high"), br.get("value")
    if gap is None or val is None:
        return
    if val < config.BREADTH_WEAK_THRESHOLD and gap <= config.SPY_NEAR_HIGH_PCT:
        br["divergence"] = True
        br["label"] += (f" · ⚠ разминаване: SPY е на {gap:.1f}% от 52-седм. връх, "
                        f"а ширината е под {config.BREADTH_WEAK_THRESHOLD:.0f}%")


# ══════════════════════════════════════════════════════════════════════════
# Хистерезис за delta/RoC-базираните override-и (MOVE spike, IEI/HYG spike)
# FIX 2026-10-01 (т.1 от прегледа на 01.10):
#
# И двата spike флага идват от прозорец, който се плъзга всеки ден (MOVE:
# today − преди точно 7 календарни дни; IEI/HYG: 10-дневна RoC, percentile-
# ранкната спрямо rolling прозорец) — щом еднократният скок "изпадне" от
# прозореца, флагът пада САМ, дори нивото на стрес да не се е реално
# успокоило (напр. 01.10: MOVE=110, вече под червения праг 150 — само spike
# флагът държи override-а; той би паднал до ~седмица чисто календарно, без
# MOVE да мръдне). "2 поредни дни под прага" НЕ поправя тази динамика (пак е
# чисто календарна по решение — виж прегледа, "без логика за отдръпване от
# пика") — пази override-а само от едно гранично отчитане (whipsaw), а
# exit_rule текстът вече казва честно какво точно значи "отпада", вместо да
# го представя като реално успокояване.
_OVERRIDE_STATE_FILE = config.DATA_DIR / "regime_override_state.json"
# Ключове (move_spike / credit_spike), чийто override се освободи ДНЕС заради дългото отсъствие на данни → брой дни.
# Чисти се в началото на build_thermometer; попълва го _hysteresis_hidden; build_thermometer го превръща в текст в брифа.
HYSTERESIS_RELEASED: dict[str, int] = {}
_REGIME_SEVERITY = {"Offensive": 0, "Defensive": 1, "Cash": 2}


def _load_override_state() -> dict:
    """
    FIX 2026-10-01 (отговор на прегледа на партида 1, т.1): fail-safe при
    липсващ/повреден state файл — ВИНАГИ връща dict (никога не гърми нагоре),
    и логва изрично двата различни случая (липсва vs повреден), за да се
    вижда в Actions лога, а не да се предполага тихо.
    """
    if not _OVERRIDE_STATE_FILE.exists():
        print(f"[thermo] override state файл липсва ({_OVERRIDE_STATE_FILE.name}) — "
              f"fail-safe старт: override-ите тръгват все едно днес е 1-ви ден под "
              f"прага (остават активни, не се третират като изтекли)")
        return {}
    try:
        data = json.loads(_OVERRIDE_STATE_FILE.read_text())
        if not isinstance(data, dict):
            raise ValueError(f"очакван dict на top-level, получен {type(data).__name__}")
        return data
    except Exception as e:
        print(f"[thermo] ⚠ override state файл повреден ({type(e).__name__}: {e}) — "
              f"fail-safe: override-ите тръгват все едно днес е 1-ви ден под прага "
              f"(остават активни, не се третират като изтекли)")
        return {}


def _save_override_state(state: dict) -> None:
    try:
        config.DATA_DIR.mkdir(exist_ok=True)
        _OVERRIDE_STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=1))
    except Exception as e:
        print(f"[thermo] override hysteresis state write failed: {e}")


def _hysteresis_effective(key: str, raw_today: bool, today_iso: str) -> tuple[bool, int]:
    """
    streak_below = последователни дни (ВКЛЮЧИТЕЛНО днес), в които raw флагът
    е бил False. Override-ът остава ефективно активен, докато streak_below < 2
    — един граничен ден не го маха, трябва ВТОРИ пореден ден под прага.
    Идемпотентно спрямо повторен run СЪЩИЯ ден (last_date проверка) — ръчно
    повторно пускане същия ден не брои двойно.

    Fail-safe по конструкция (виж _load_override_state): липсващ/повреден
    файл → празен state → всеки ключ стартира от streak_below=0 "преди днес",
    т.е. ДНЕС винаги излиза като streak<2 → override ефективно активен,
    НЕЗАВИСИМО от raw_today. Единственият начин override да излезе неактивен
    е при ЗДРАВ файл, потвърждаващ 2 реални поредни дни под прага — загубата
    на данни никога не бърза да го изключи, най-много го държи активен по-дълго.
    Отделно: ако конкретен запис в state е с повреден формат (не dict), същият
    fail-safe се прилага САМО за този ключ, с лог.
    """
    state = _load_override_state()
    raw_entry = state.get(key)
    if raw_entry is not None and not isinstance(raw_entry, dict):
        print(f"[thermo] ⚠ override state за '{key}' е в повреден формат ({raw_entry!r}) — "
              f"fail-safe reset само за този ключ")
        raw_entry = None
    entry = raw_entry or {"streak_below": 0, "last_date": None}
    # 19.10.2026 (поправка): скок ДНЕС нулира брояча винаги — дедупликират се само спокойните дни. При прехода към датата на данните (етап 1) last_date пазеше ДАТАТА НА
    # БРИФА от 16.10, данните на 19.10 бяха от 16.10 → "същият ден" и скокът (95. percentile) не нулира streak_below (остана 5) — един спокоен ден би освободил override-а.
    if entry.get("last_date") != today_iso or (raw_today and entry.get("streak_below", 0)):
        prev_streak = entry.get("streak_below", 0)
        entry = {"streak_below": 0 if raw_today else prev_streak + 1, "last_date": today_iso}
        state[key] = entry
        _save_override_state(state)
    effective = raw_today or entry.get("streak_below", 0) < 2
    return effective, entry.get("streak_below", 0)


def _hysteresis_hidden(key: str, today_iso: str) -> tuple[bool, int, int]:
    """
    FIX 2026-10-02 (находка 3 от прегледа): скрит индикатор (hide=True) НЕ е
    спокоен ден. Преди скритият MOVE/IEI-HYG даваше raw=False и streak_below
    растеше, така че два дни застоял ^MOVE сваляха override-а без реално
    успокоение. Сега при скрит индикатор streak-ът се ЗАМРАЗЯВА — не расте и не се
    нулира; пази се само брояч на дните без данни (frozen_days, за лога и
    текста). Връща (effective, streak, frozen_days): effective = streak < 2 по
    последния ЗАПИСАН streak. Няма запис за ключа (никога не е имало spike, или
    файлът е изгубен) → няма какво да се държи → False; повреден запис (не
    dict) → fail-safe True, както в _hysteresis_effective. Идемпотентно за един
    и същи ден (last_frozen_date). Първият видим ден след скритите продължава
    броенето от замразената стойност (+1 при raw=False).
    """
    state = _load_override_state()
    raw_entry = state.get(key)
    if raw_entry is None:
        print(f"[thermo] {key}: индикаторът е скрит и няма записано състояние — "
              f"няма override за държане")
        return False, 0, 0
    if not isinstance(raw_entry, dict):
        print(f"[thermo] ⚠ override state за '{key}' е в повреден формат ({raw_entry!r}) и "
              f"индикаторът е скрит — fail-safe: override-ът се държи")
        return True, 0, 0
    streak = raw_entry.get("streak_below", 0)
    frozen = raw_entry.get("frozen_days", 0)
    if raw_entry.get("last_frozen_date") != today_iso:
        frozen += 1
        raw_entry["frozen_days"] = frozen
        raw_entry["last_frozen_date"] = today_iso
        state[key] = raw_entry
        _save_override_state(state)
    # FIX 2026-10-03 (пакет 2 т.10): таван на задържането. Замразеният streak държеше override-а без край, докато
    # индикаторът е скрит; след HYSTERESIS_HIDDEN_RELEASE_DAYS поредни дни без данни override-ът се освобождава — streak-ът
    # се вдига до 2 (като при реални 2 спокойни дни), за да не се върне при завръщане на данните, и денят се записва
    # (released_on) — повторен run същия ден отново вижда освобождаването, а не нов замразен ден.
    limit = config.HYSTERESIS_HIDDEN_RELEASE_DAYS
    if streak < 2 and frozen >= limit:
        raw_entry["streak_below"] = 2
        raw_entry["released_on"] = today_iso
        raw_entry["released_after_days"] = frozen
        state[key] = raw_entry
        _save_override_state(state)
        streak = 2
        print(f"[thermo] {key}: ⚠ {frozen} поредни дни без данни (праг {limit}) — override-ът се ОСВОБОЖДАВА; "
              f"хистерезисът не се държи безкрайно при повредени данни")
    if raw_entry.get("released_on") == today_iso:
        HYSTERESIS_RELEASED[key] = raw_entry.get("released_after_days", frozen)
    else:
        print(f"[thermo] {key}: индикаторът е скрит — хистерезисът е замразен "
              f"(streak_below={streak}, {frozen}-и ден без данни; не се брои за спокоен ден; "
              f"освобождава се на {limit}-ия)")
    return streak < 2, streak, frozen


def _merge_regime(count_regime: str, count_reason: str, counts: str,
                  overrides: list[dict]) -> tuple[str, str, str]:
    """
    Чиста функция (без мрежа) — FIX 2026-10-01 (т.1 от прегледа на 01.10):
    override-ите само ПОВДИГАТ пода до Defensive, не трябва да смекчават
    регим, който броенето вече е определило като по-строг (01.10: count=Cash,
    overrides=MOVE+IEI/HYG → преди този фикс финалният regime ставаше
    "Defensive", по-мек от самото броене). Изнесена отделно от build_thermometer,
    за да се тества директно с реални/синтетични (count_regime, overrides)
    комбинации, без да се мокват деветте мрежови indicator fetch-а.
    """
    if not overrides:
        return count_regime, count_reason, f"Режимът е по броенето ({counts}). Няма активен автоматичен override."

    override_exit_desc = "; ".join(f"{o['trigger']}: {o['exit_condition']}" for o in overrides)
    if _REGIME_SEVERITY[count_regime] > _REGIME_SEVERITY["Defensive"]:
        # единственият count_regime по-строг от Defensive е "Cash" (reds >= 3) —
        # прагът за подобрение до Defensive е винаги "под 3 червени"
        act = [o["trigger"] for o in overrides if o.get("state", "active") == "active"]
        hyst = [o["trigger"] for o in overrides if o.get("state") == "hysteresis"]
        parts = []
        if act:
            parts.append(f"override-и също активни ({', '.join(act)})")
        if hyst:
            parts.append(f"в хистерезис ({', '.join(hyst)})")
        regime = count_regime
        reason = (f"{count_reason} — {'; '.join(parts)}; те сами биха "
                 f"форсирали само Defensive, но броенето вече е по-строго ({count_regime}).")
        exit_rule = (
            f"Режимът в момента се определя от броенето ({count_reason}), не от "
            f"override-ите — те сами биха дали само Defensive. За подобрение трябва "
            f"ИЛИ броенето да падне под 3 червени, ИЛИ override-ите да паднат: "
            f"{override_exit_desc}.")
    else:
        regime = "Defensive"
        # първо реално активният тригер (списъкът е сортиран active-first), след
        # него тези в хистерезис — не губим информацията, че още държат override
        active = [o for o in overrides if o.get("state", "active") == "active"]
        hyst = [o for o in overrides if o.get("state") == "hysteresis"]
        lead = (active or hyst)[0]
        reason = lead["text"]
        hyst_rest = hyst if active else hyst[1:]
        if hyst_rest:
            reason += (" · в хистерезис: " if active else " · също в хистерезис: ") + \
                      "; ".join(o["text"] for o in hyst_rest)
        exit_rule = (
            f"Override-ът пада, когато ВСИЧКИ условия отпаднат: {override_exit_desc}. "
            f"След това режимът се определя от броенето — в момента то дава "
            f"{count_regime} ({counts}).")
    return regime, reason, exit_rule


def _credit_legs(ind: dict) -> str:
    """": IEI +0.9%, HYG −0.1%" — приносът на двата крака към 10д RoC (19.10.2026), ако индикаторът ги носи; иначе ""."""
    i, h = ind.get("iei_10d_pct"), ind.get("hyg_10d_pct")
    return f": IEI {i:+.1f}%, HYG {h:+.1f}%" if isinstance(i, (int, float)) and isinstance(h, (int, float)) else ""


_DISTRIBUTION_KEY = "distribution_block"


def replay_distribution_block(statuses: list[str]) -> dict:
    """
    Чиста функция (08.10, 2д): състоянието на блока след серия дневни статуси (най-старият първо) със СЪЩИТЕ правила като _distribution_block — червен → блок и нула нечервени; нечервен при блок
    → още един нечервен ден, блокът пада при DISTRIBUTION_DAYS_RELEASE_NONRED_DAYS; нечервен без блок → нищо. Връща {"blocked", "streak_nonred"}. Тестът я сверява с _distribution_block ден по ден.
    """
    need = config.DISTRIBUTION_DAYS_RELEASE_NONRED_DAYS
    blocked, streak = False, 0
    for st in statuses:
        if st == "red":
            blocked, streak = True, 0
        elif blocked:
            streak += 1
            blocked = streak < need
        else:
            streak = 0
    return {"blocked": blocked, "streak_nonred": streak}


def dd_known(distribution_days: dict | None) -> str | None:
    """
    24.12.2026 (gap-2412, т. 3): присъдата за деня — "red" (проверените вече са ≥ прага), "nonred" (и с непроверените дни горната граница count_max е под прага — нечервен
    със СИГУРНОСТ), None (няма данни или горната граница е ≥ прага — не се знае). До 24.12 всеки непроверен ден в прозореца (до 25 сесии) правеше деня „неизвестен“:
    броячът за отключване не мърдаше, а редът с условията не беше ✓ — дупка, която не се попълва, държеше Offensive до 25 сесии. Чиста функция.
    """
    dd = distribution_days or {}
    if not dd:
        return None
    if dd.get("status") == "red":
        return "red"
    if not dd.get("unchecked"):
        return "nonred"
    cm = dd.get("count_max")
    return "nonred" if cm is not None and int(cm) < config.DISTRIBUTION_DAYS_RED else None


def _distribution_block(distribution_days: dict | None, today_iso: str, history=None) -> dict:
    """
    Асиметричен хистерезис за блока от distribution days (допълнение към пакет 2, 2026-10-05): при ПЪРВИЯ червен ден
    блокът се включва веднага; пада чак след config.DISTRIBUTION_DAYS_RELEASE_NONRED_DAYS (2) ПОРЕДНИ нечервени дни
    (жълт или зелен); нов червен ден нулира броя. Състоянието е в data/regime_override_state.json под "distribution_block"
    (като при override-ите), идемпотентно за един и същи ден (last_date).

    Липсващи данни (distribution_days=None) НЕ са нечервен ден: броячът не мърда, блокът (ако е включен) се държи, като
    при скрит индикатор в _hysteresis_hidden; след HYSTERESIS_HIDDEN_RELEASE_DAYS поредни дни без данни се освобождава.
    Липсващ/повреден state файл или запис: блок няма какво да държи (никога не е бил записан) → не е блокиран, докато
    не дойде червен ден. Различно от override-ите, които държат при загуба на състояние — тук липсата на запис не доказва,
    че е имало червен ден, а блокът при първия червен ден така или иначе се включва веднага.
    Връща {"blocked", "kind": "red"|"hysteresis"|"no_data"|None, "nonred_days", "frozen_days"}.
    """
    state = _load_override_state()
    entry = state.get(_DISTRIBUTION_KEY)
    if entry is not None and not isinstance(entry, dict):
        print(f"[thermo] ⚠ state за '{_DISTRIBUTION_KEY}' е в повреден формат ({entry!r}) — започва се начисто")
        entry = None
    entry = dict(entry or {"blocked": False, "streak_nonred": 0, "last_date": None})
    need = config.DISTRIBUTION_DAYS_RELEASE_NONRED_DAYS
    # 08.10 (2д): начално състояние от историята — еднократно (белег "seed"), с днешния ден, приложен след това по обичайния път. history() → [{date, status}] на последните сесии ПРЕДИ днешната.
    if (history is not None and config.DISTRIBUTION_SEED_SESSIONS > 0
            and (entry.get("seed") or {}).get("version", 0) < config.DISTRIBUTION_SEED_VERSION):
        try:
            rows = history() or []
        except Exception as e:
            print(f"[thermo] distribution days: историята не се зареди ({type(e).__name__}: {e}) — без начално състояние от историята")
            rows = []
        if rows:
            rep = replay_distribution_block([r["status"] for r in rows])
            entry = {"blocked": rep["blocked"], "streak_nonred": rep["streak_nonred"], "last_date": None,
                     "seed": {"version": config.DISTRIBUTION_SEED_VERSION, "sessions": len(rows), "from": rows[0]["date"], "to": rows[-1]["date"]}}
            state[_DISTRIBUTION_KEY] = entry
            _save_override_state(state)
            print(f"[thermo] distribution days: НАЧАЛНО състояние от историята ({len(rows)} сесии {rows[0]['date']} → {rows[-1]['date']}): "
                  f"{'блокиран' if rep['blocked'] else 'не е блокиран'}, нечервени поред {rep['streak_nonred']}")
            entry = dict(entry)
    # 23.12.2026 (пакет 23.12, А2): ден без цена / обем („не е проверен“) не е нечервен ден — броячът за освобождаване не мърда, освен ако проверените вече са червени
    # 24.12.2026 (gap-2412, т. 3): … или горната граница (с непроверените дни) е под прага — тогава денят е нечервен със сигурност и се брои за отключването (dd_known)
    verdict = dd_known(distribution_days)
    known = verdict is not None
    red = verdict == "red"
    dirty = False
    if known:
        if entry.get("last_date") != today_iso or (red and not entry.get("blocked")):          # 19.10.2026: червен ден блокира веднага и при "същата" дата (виж _hysteresis_effective)
            if red:
                if not entry.get("blocked"):
                    print("[thermo] distribution days: първи червен ден — Offensive се блокира веднага")
                entry.update(blocked=True, streak_nonred=0)
            elif entry.get("blocked"):
                streak = entry.get("streak_nonred", 0) + 1
                entry.update(streak_nonred=streak, blocked=streak < need)
                print(f"[thermo] distribution days не са червени ({streak}/{need} поредни дни)"
                      + (" — блокът се освобождава" if streak >= need else " — блокът се държи по хистерезис"))
            else:
                entry.update(blocked=False, streak_nonred=0)
            entry.update(last_date=today_iso)
            entry.pop("frozen_days", None); entry.pop("last_frozen_date", None)
            dirty = True
    elif entry.get("blocked") and entry.get("last_frozen_date") != today_iso:
        frozen = entry.get("frozen_days", 0) + 1
        entry.update(frozen_days=frozen, last_frozen_date=today_iso)
        if frozen >= config.HYSTERESIS_HIDDEN_RELEASE_DAYS:
            entry.update(blocked=False, streak_nonred=need)
            print(f"[thermo] distribution days: {frozen} поредни дни без данни — блокът се ОСВОБОЖДАВА")
        else:
            print(f"[thermo] distribution days: няма данни ({frozen}-и ден) — блокът се държи")
        dirty = True
    if dirty:
        state[_DISTRIBUTION_KEY] = entry
        _save_override_state(state)
    blocked = bool(entry.get("blocked"))
    kind = None if not blocked else ("red" if red else "hysteresis" if known else "no_data")
    return {"blocked": blocked, "kind": kind, "nonred_days": entry.get("streak_nonred", 0),
            "frozen_days": entry.get("frozen_days", 0)}


def apply_distribution_cap(thermo: dict, distribution_days: dict | None, today: dt.date | None = None, history=None) -> dict:
    """
    Допълнение към пакет 2 (2026-10-05): червени distribution days (entry_timing.evaluate_distribution_days:
    max(SPY, QQQ) >= config.DISTRIBUTION_DAYS_RED, статус "red") → режимът е най-много Defensive. Извиква се от main.py,
    след като distribution days са изчислени. Асиметричен хистерезис (виж _distribution_block): блокът се включва на първия
    червен ден и пада след 2 поредни нечервени дни; състоянието е в regime_override_state.json (тест: подмени
    thermometer._OVERRIDE_STATE_FILE).

    • Offensive → Defensive: regime_reason получава причината ("distribution days червени (SPY N/25, QQQ M/25; праг 9) —
      Offensive блокиран" или при хистерезис "… вече не са червени …, но блокът се държи по хистерезис — 1/2 нечервени дни
      — Offensive блокиран"), sizing_factor става като при всеки Defensive, regime_by_count остава "Offensive",
      exit_rule казва кога отпада блокът; полето distribution_cap носи числата, състоянието и текста.
    • Defensive по override при Offensive по броенето: режимът не се променя, но причината и exit_rule казват, че и без
      override-а Offensive би бил блокиран.
    • Cash и Defensive по броенето не се променят (състоянието на хистерезиса се води всеки ден независимо от режима).
      Идемпотентна (втори вик за същия thermo не дублира текста; втори run същия ден не брои двойно).
    Изключва се с DISTRIBUTION_DAYS_BLOCKS_OFFENSIVE=0 (тогава и състоянието не се пипа).
    """
    if not config.DISTRIBUTION_DAYS_BLOCKS_OFFENSIVE or not isinstance(thermo, dict) or "distribution_cap" in thermo:
        return thermo
    today_iso = (today or dt.date.today()).isoformat()
    blk = _distribution_block(distribution_days, (distribution_days or {}).get("as_of") or today_iso, history)     # 16.10.2026 (В2в): денят е датата на бара
    if not blk["blocked"]:
        return thermo
    count_regime = thermo.get("regime_by_rule") or thermo.get("regime_by_count") or thermo.get("regime")      # 17.11.2026 (пакет 3): по правилото
    if count_regime != "Offensive" or thermo.get("regime") not in ("Offensive", "Defensive"):
        return thermo
    lb, red, need = config.DISTRIBUTION_DAYS_LOOKBACK, config.DISTRIBUTION_DAYS_RED, config.DISTRIBUTION_DAYS_RELEASE_NONRED_DAYS
    dd = distribution_days or {}
    parts = [f"{name} {n}/{lb}" for name, n in (("SPY", dd.get("spy_count")), ("QQQ", dd.get("qqq_count"))) if n is not None]
    kind = blk["kind"]
    if kind == "red":
        what = f"distribution days червени ({', '.join(parts)}; праг {red})"
        until = (f"Блокът се включва на първия червен ден и пада чак след {need} поредни нечервени дни "
                 f"(max(SPY, QQQ) под {red}); сега е {dd.get('count')}.")
    elif kind == "hysteresis":
        what = (f"distribution days вече не са червени ({', '.join(parts)}; праг {red}), но блокът се държи по "
                f"хистерезис — {blk['nonred_days']}/{need} нечервени дни")
        until = (f"Блокът пада след още {need - blk['nonred_days']} нечервен ден (общо {need} поредни под {red}); "
                 f"нов червен ден нулира броя.")
    else:
        what = (f"няма данни за distribution days днес ({blk['frozen_days']}-и ден), блокът от последния червен ден се държи "
                f"(освобождава се на {config.HYSTERESIS_HIDDEN_RELEASE_DAYS}-ия пореден ден без данни)")
        until = "Блокът пада, когато данните се върнат и има поредни нечервени дни, или след дългото отсъствие на данни."
    changed = thermo.get("regime") == "Offensive"
    out = dict(thermo)
    cap = {"active": True, "changed_regime": changed, "kind": kind, "nonred_days": blk["nonred_days"],
           "release_after_nonred_days": need, "count": dd.get("count"), "spy_count": dd.get("spy_count"),
           "qqq_count": dd.get("qqq_count"), "threshold": red, "lookback": lb}
    if changed:
        out["regime"] = "Defensive"
        out["regime_reason"] = f"{thermo.get('regime_reason', '')} — {what} — Offensive блокиран"
        out["sizing_factor"] = config.DEFENSIVE_SIZING_FACTOR
        out["exit_rule"] = (f"Режимът по броенето е Offensive ({thermo.get('counts', '')}), но {what}. {until} "
                            "След това режимът се връща към броенето.")
        cap["text"] = f"{what} — Offensive блокиран (по броене: Offensive)"
    else:
        out["regime_reason"] = f"{thermo.get('regime_reason', '')} · {what} — Offensive би бил блокиран и без override"
        out["exit_rule"] = f"{thermo.get('exit_rule', '')} Освен това: {until}".strip()
        cap["text"] = f"{what} — Offensive е блокиран и независимо от override-а"
    out["distribution_cap"] = cap
    return out


def _net_liquidity_indicator(nl: dict) -> dict:
    """
    Пакет 2 т.2: Fed Net Liquidity е САМО информативен ("informational": True) — показва се с цвят, но не влиза
    в броенето за режима и не се брои за видим/скрит (виж _count_regime). Стар формат на macro (преди
    2026-10-03, без "color"/"change_4w_pct") се чете с цвят по старата "trend" — само за исторически данни.
    """
    name = "Fed Net Liquidity"
    if nl.get("value") is None:
        return {"name": name, "value": None, "status": "yellow", "hide": True, "informational": True, "label": "",
                "hide_reason": nl.get("hide_reason") or "няма данни"}                         # 13.10.2026: причината — за реда "Скрити днес" в картата
    if nl.get("change_4w_pct") is None:                                   # исторически формат
        status = ("green" if nl.get("trend") == "up" else "red" if nl.get("trend") == "down" else "yellow")
        label = f"${nl.get('value', '?')} млрд ({'↑' if nl.get('trend') == 'up' else '↓'}) · само информативен"
        return {"name": name, "value": nl.get("value"), "status": status, "informational": True, "label": label}
    chg, dz, w = nl["change_4w_pct"], nl.get("dead_zone_pct", config.NET_LIQ_DEAD_ZONE_PCT), nl.get("window_weeks", 4)
    zone = f"в мъртвата зона ±{dz:g}%" if abs(chg) <= dz else ("над +" if chg > 0 else "под −") + f"{dz:g}%"
    note = ""
    if nl.get("raw_color") != nl.get("color"):
        note = f" · седмицата е {_COLOR_BG[nl['raw_color']]}, цветът се сменя след {config.NET_LIQ_CONFIRM_WEEKS} поредни"
    return {
        "name": name, "value": nl["value"], "status": nl["color"], "informational": True,
        "change_4w_pct": chg, "as_of": nl.get("as_of"),
        "label": (f"${nl['value']:,.0f} млрд към {nl.get('as_of')} · {chg:+.1f}% за {w} седмици ({zone}){note} "
                  f"· само информативен, не влиза в режима"),
    }


def _funding_stress_indicator(fs: dict | None) -> dict | None:
    """
    16.10.2026: SOFR − IORB — САМО информативен ("informational": True), като Fed Net Liquidity: показва се с цвят по перцентила (НАШ праг), не влиза в броенето. Текстът казва изрично
    "термометър, не предсказание" с числата от проучването (config.FUNDING_STRESS_RESEARCH_TEXT). Скрит → причина за реда "Скрити днес". None (изключен) → няма карта.
    """
    if fs is None:
        return None
    name = "SOFR − IORB (финансиране)"
    if fs.get("value") is None:
        return {"name": name, "value": None, "status": "yellow", "hide": True, "informational": True, "label": "", "hide_reason": fs.get("hide_reason") or "няма данни"}
    d = fs["as_of"]
    z = f", z {fs['zscore']:+.1f}" if fs.get("zscore") is not None else ""
    w = f" · {fs['chg_1w_bp']:+.1f} б.п. за седмица" if fs.get("chg_1w_bp") is not None else ""
    sk = fs.get("streak") or {}
    if sk.get("n", 0) >= 2 and sk.get("dir") in ("up", "down"):                       # 29.10.2026: „расте 4-ти пореден отчет“ — броят е от кода (macro_layer.report_streak)
        w += f" · {'расте' if sk['dir'] == 'up' else 'пада'} {_ordinal(sk['n'])} пореден отчет"
    hf = fs.get("history_from") or config.FUNDING_STRESS_FROM
    return {"name": name, "value": fs["value"], "status": fs.get("status", "yellow"), "informational": True, "percentile": fs.get("percentile"), "zscore": fs.get("zscore"),
            **({"streak": fs["streak"]} if fs.get("streak") else {}),
            "as_of": d, "label": (f"{fs['value']:+.1f} б.п. към {d[8:10]}.{d[5:7]} (SOFR {fs['sofr']:.2f}% − IORB {fs['iorb']:.2f}%){w} · {fs['percentile']:.0f}-и перцентил{z} спрямо историята от "
                                  f"{hf[5:7]}.{hf[:4]} · термометър, не предсказание: в проучването ни {config.FUNDING_STRESS_RESEARCH_TEXT} · само информативен, не влиза в режима")}


def _shown_pct(x) -> int | None:
    """04.11.2026 (прегледът, т. 4): перцентилът така, както е на екрана (f"{x:.0f}") — прагът се сравнява със същото число: на 04.11 екранът казваше „90.“, сметнато 89.6 → „не се разширява“."""
    return int(f"{x:.0f}") if isinstance(x, (int, float)) else None


def credit_oas_level(hy: dict | None, ig: dict | None = None) -> str | None:
    """
    04.11.2026 (прегледът, т. 4): степента по перцентила на 20-дневната промяна (показаното число) — "calm" (спокоен) / "moderate" (разширява се умерено) / "wide" (разширява се).
    wide: HY ≥ CREDIT_OAS_WIDENING_PCT или IG ≥ него при HY ≥ CREDIT_OAS_MODERATE_PCT; moderate: HY или IG ≥ CREDIT_OAS_MODERATE_PCT; иначе calm. HY е водещият: IG сам вдига само до „умерено“
    (IG на 100. при HY на 35. — 24.02–07.03.2024). Измерено 26.02.2024–30.10.2026 (703 дни): спокоен 52%, умерено 22%, разширява се 24%. Без HY → None. Чиста функция.
    """
    h, i = _shown_pct((hy or {}).get("chg_pct")), _shown_pct((ig or {}).get("chg_pct"))
    if h is None:
        return None
    wide, mod = config.CREDIT_OAS_WIDENING_PCT, config.CREDIT_OAS_MODERATE_PCT
    if h >= wide or (i is not None and i >= wide and h >= mod):
        return "wide"
    return "moderate" if h >= mod or (i is not None and i >= mod) else "calm"


def credit_oas_verdict(hy: dict | None, iei_hyg: dict | None, ig: dict | None = None) -> str | None:
    """
    03.11.2026 (прегледът на 02.11, т. 4): едно изречение от кода — OAS спрямо IEI/HYG. IEI/HYG „натиск“: жълт или червен. 04.11.2026 (прегледът, т. 4): три степени (credit_oas_level), IG участва;
    числата в изречението са тези от плочката. Без данни → None. Чиста функция.
    """
    if not hy or hy.get("hide") or hy.get("chg_pct") is None or not iei_hyg or iei_hyg.get("hide") or iei_hyg.get("value") is None:
        return None
    level, iei = credit_oas_level(hy, ig), iei_hyg.get("status") in ("yellow", "red")
    i = _shown_pct((ig or {}).get("chg_pct"))
    nums = f"HY {_shown_pct(hy['chg_pct'])}-и" + (f", IG {i}-и" if i is not None else "") + " перцентил на промяната"
    if level == "wide":
        return f"кредитен стрес — и IEI/HYG, и OAS се разширяват ({nums})" if iei else f"OAS се разширява ({nums}), IEI/HYG още не"
    if level == "moderate":
        return f"натискът е предимно от лихвите; OAS се разширява умерено ({nums})" if iei else f"OAS се разширява умерено ({nums}), IEI/HYG още не"
    return f"натискът е от лихвите, не от кредита (IEI/HYG е жълт/червен, OAS е спокоен: {nums})" if iei else f"кредитът е спокоен (IEI/HYG зелен, OAS спокоен: {nums})"


def _credit_oas_indicator(oas: dict | None, iei_hyg: dict | None) -> dict | None:
    """
    04.11.2026 (прегледът, т. 4): степента — credit_oas_level (три степени, IG участва, прагът срещу показаното число): „разширява се“ + високо ниво → червено; „разширява се“, „умерено“ или високо ниво → жълто.
    03.11.2026 (прегледът на 02.11, т. 4): HY OAS и IG OAS (FRED) — САМО информативна плочка ("informational": True), не влиза в броенето. Ниво, промяна за 20 наблюдения, перцентил за
    наличната история (~3 г.) и изречението спрямо IEI/HYG (credit_oas_verdict). Цветът — по HY: разширяване (перцентилът на 20-дневната промяна ≥ CREDIT_OAS_WIDENING_PCT) или
    перцентил на нивото ≥ CREDIT_OAS_PCT_YELLOW → жълто, двете → червено. HY скрит (застоял / липсва) → скрита карта с причината (етикет, не тишина). None (изключено) → няма карта.
    """
    if oas is None:
        return None
    name = "HY / IG OAS (кредитни спредове)"
    hy, ig = oas.get("hy") or {}, oas.get("ig") or {}
    if hy.get("value") is None:
        return {"name": name, "value": None, "status": "yellow", "hide": True, "informational": True, "label": "", "hide_reason": "HY OAS — " + (hy.get("hide_reason") or "няма данни")}
    n = config.CREDIT_OAS_CHG_SESSIONS
    sp = lambda x: (" за " + oas_span(x)) if oas_span(x) else ""                   # 10.12.2026 (пакет 10.12, В4): „перцентил за ~3 г.“ — FRED дава история от 12.2023
    part = lambda k, x: (f"{k} {x['value']:.2f}% ({x['chg_bp']:+d} б.п. за {n} дни — {x['chg_pct']:.0f}-и перцентил{sp(x)} на промяната; нивото — {x['percentile']:.0f}-и перцентил{sp(x)})"
                         if x.get("value") is not None else f"{k} — {x.get('hide_reason') or 'няма данни'}")
    level = credit_oas_level(hy, ig)
    wide, high = level == "wide", hy["percentile"] >= config.CREDIT_OAS_PCT_YELLOW
    status = "red" if wide and high else "yellow" if wide or high or level == "moderate" else "green"
    hf, d = hy.get("history_from") or "", hy["as_of"]
    verdict = credit_oas_verdict(hy, iei_hyg, ig)
    return {"name": name, "value": hy["value"], "status": status, "informational": True, "as_of": d, "hy": hy, "ig": ig, "level": level, **({"verdict": verdict} if verdict else {}),
            "label": (f"{part('HY', hy)} · {part('IG', ig)} · към {d[8:10]}.{d[5:7]}; историята на FRED — от {hf[8:10]}.{hf[5:7]}.{hf[:4]}"
                      + (f" · {verdict}" if verdict else "") + " · само информативен, не влиза в режима")}


def equal_weight_signal(rsp, spy) -> dict:
    """
    30.10.2026 (поправки от брифа, т. 7): RSP (S&P 500 с равни тегла) спрямо SPY за config.EQUAL_WEIGHT_SESSIONS (5 и 10) сесии — разликата в ръста, в пунктове. Информативен
    уред (не влиза в режима). И двете + → "средната акция бие гигантите" (зелено); и двете − → "гигантите дърпат индекса" (червено); смесено → жълто, с двете думи.
    rsp, spy — дневни затваряния (pandas Series, без днешния частичен бар). Чиста функция.
    """
    name = "RSP спрямо SPY (широчина)"
    df = rsp.dropna().to_frame("rsp").join(spy.dropna().to_frame("spy"), how="inner")
    short, long_ = config.EQUAL_WEIGHT_SESSIONS
    if len(df) <= long_:
        return {"name": name, "value": None, "status": "yellow", "hide": True, "informational": True, "label": "", "hide_reason": f"под {long_ + 1} общи сесии"}
    d = {}
    for n in (short, long_):
        r = (df["rsp"].iloc[-1] / df["rsp"].iloc[-1 - n] - 1) * 100
        sp = (df["spy"].iloc[-1] / df["spy"].iloc[-1 - n] - 1) * 100
        d[n] = (round(float(r), 2), round(float(sp), 2), round(float(r - sp), 1))
    beat = lambda x: "средната акция бие гигантите" if x > 0 else "гигантите дърпат индекса"
    a, b = d[short][2], d[long_][2]
    status = "green" if a > 0 and b > 0 else "red" if a < 0 and b < 0 else "yellow"
    word = beat(a) if (a > 0) == (b > 0) else f"за {short} сесии {beat(a)}, за {long_} — {beat(b)}"
    return {"name": name, "value": a, "status": status, "informational": True, "as_of": df.index[-1].date().isoformat(),
            "diff_5": a, "diff_10": b, "rsp_5": d[short][0], "spy_5": d[short][1], "rsp_10": d[long_][0], "spy_10": d[long_][1],
            "label": (f"{short} сесии: RSP {d[short][0]:+.1f}% срещу SPY {d[short][1]:+.1f}% ({a:+.1f} п.) · {long_} сесии: {b:+.1f} п. — {word} · "
                      f"само информативен, не влиза в режима")}


def equal_weight_vs_cap() -> dict:
    """30.10.2026: RSP и SPY от Yahoo (3 месеца, без днешния бар) → equal_weight_signal. Graceful: провал → скрит, с причина."""
    try:
        get = lambda t: _sessions.cut_today(yf.Ticker(t).history(period="3mo", auto_adjust=False))["Close"]
        return equal_weight_signal(get("RSP"), get("SPY"))
    except Exception as e:
        print(f"[thermo] RSP спрямо SPY: {type(e).__name__}: {e}")
        return {"name": "RSP спрямо SPY (широчина)", "value": None, "status": "yellow", "hide": True, "informational": True, "label": "",
                "hide_reason": f"грешка ({type(e).__name__})"}


_COLOR_BG = {"green": "зелена", "yellow": "жълта", "red": "червена"}


def _ordinal(n: int) -> str:
    """29.10.2026: българско поредно с цифри — 2-ри, 3-ти, 4-ти, 5-и … 11-и … 21-ви, 22-ри."""
    if 11 <= n % 100 <= 19:
        return f"{n}-и"
    return f"{n}-" + {1: "ви", 2: "ри", 3: "ти", 4: "ти"}.get(n % 10, "и")


def _count_regime(indicators: list[dict], min_visible: int | None = None) -> tuple[str, str, str]:
    """
    Чисто броене (без мрежа и без override-и): (режим по броенето, причина, counts). Информативните
    индикатори ("informational": True — Fed Net Liquidity) не се броят нито като видими, нито като скрити.
    Изнесено от build_thermometer, за да го ползва и реплеят върху записаните брифове (същият код).
    """
    min_visible = config.THERMOMETER_MIN_VISIBLE_FOR_OFFENSIVE if min_visible is None else min_visible
    counted = [i for i in indicators if not i.get("informational")]
    visible = [i for i in counted if not i.get("hide")]
    visible_count = len(visible)
    hidden_count = len(counted) - visible_count
    greens = sum(1 for i in visible if i["status"] == "green")
    yellows = sum(1 for i in visible if i["status"] == "yellow")
    reds = sum(1 for i in visible if i["status"] == "red")
    _n = lambda k, one, many: f"{k} {one if k == 1 else many}"                  # 22.10.2026: „1 жълт“, не „1 жълти“ (брифът от 22.10)
    counts = f"{_n(greens, 'зелен', 'зелени')} / {_n(yellows, 'жълт', 'жълти')} / {_n(reds, 'червен', 'червени')} от {_n(visible_count, 'видим', 'видими')}"
    if hidden_count:
        counts += f" ({hidden_count} скрити — невалидни/застояли данни)"
    if len(counted) != len(indicators):
        info = [i["name"] for i in indicators if i.get("informational")]
        counts += " · не се броят: " + ", ".join(info) + (" (информативен)" if len(info) == 1 else " (информативни)")

    # FIX 2026-07-15: премахнат недокументиран fallback "greens >= 3 → Offensive"; Offensive = 4+ зелени и 0 червени.
    if greens >= 4 and reds == 0:
        # FIX 2026-10-02 (находка 2 от прегледа): броенето е само върху видимите, затова скрити индикатори
        # СТРУВАХА зелен режим (08.09: 5 зелени от 5 видими при скрити Net Liquidity, MOVE, VIX Term, IEI/HYG).
        if visible_count >= min_visible:
            return "Offensive", counts, counts
        return "Defensive", (f"{counts} — недостатъчно данни за Offensive (видими {visible_count} "
                             f"от {len(counted)}, нужни ≥ {min_visible})"), counts
    if reds >= 3:
        return "Cash", f"{counts} — капиталът е позиция", counts
    if reds >= 2:
        return "Defensive", f"{counts} — намален риск", counts
    return "Defensive", f"{counts} — недостатъчно потвърждение за Offensive", counts


# 12.11.2026 (т. 3, Veterans Day 11.11): облигационните плочки — в ден без търговия на облигации (SIFMA) при отворена борса стойността им е от предишен ден
BOND_TILES = ("2Y/10Y спред", "MOVE (Bond Vol)", "HY / IG OAS (кредитни спредове)")      # 16.11.2026 (т. 10): SOFR — с бележката за графика си (sofr_schedule), не с този етикет


def bond_closed_note(as_of: str | None, market_day: str | None) -> dict | None:
    """
    12.11.2026 (т. 3): облигационният пазар е бил затворен (config.SIFMA_US_FULL_CLOSES) в ден със сесия на NYSE след датата на стойността и до деня на пазара (последният
    бар на SPY) → {"closed": [дати], "value_from", "text": "облигационният пазар беше затворен (11.11) — стойността е от 10.11"}; иначе None. Обичайното закъснение на SOFR
    и OAS (ден) без такъв празник — без етикет. Измерено върху 19-те брифа с дата на данните (16.10–12.11): само 12.11, четирите плочки. Чиста функция.
    """
    if not as_of or not market_day or str(as_of) >= str(market_day):
        return None
    closed = sorted(d for d in config.SIFMA_US_FULL_CLOSES if str(as_of) < d <= str(market_day) and _sessions.is_session(d))
    if not closed:
        return None
    dm = lambda d: f"{d[8:10]}.{d[5:7]}"
    return {"closed": closed, "value_from": str(as_of), "text": f"облигационният пазар беше затворен ({', '.join(dm(d) for d in closed)}) — стойността е от {dm(str(as_of))}"}


def mark_bond_closed(indicators: list[dict], market_day: str | None) -> list[str]:
    """12.11.2026 (т. 3): етикетът върху видимите облигационни плочки (BOND_TILES) — ind["bond_closed"]. Връща имената на отбелязаните."""
    out = []
    for i in indicators or []:
        if i.get("name") in BOND_TILES and not i.get("hide"):
            note = bond_closed_note(i.get("as_of"), market_day)
            if note:
                i["bond_closed"] = note
                out.append(i["name"])
    return out


_WD_BG = ("понеделник", "вторник", "сряда", "четвъртък", "петък", "събота", "неделя")


def _bond_day(d: dt.date) -> bool:
    return d.weekday() < 5 and d.isoformat() not in config.SIFMA_US_FULL_CLOSES


def _next_bond_day(d: dt.date) -> dt.date:
    d += dt.timedelta(days=1)
    while not _bond_day(d):
        d += dt.timedelta(days=1)
    return d


def sofr_schedule(as_of: str | None, today: str, refreshed: str | None = None) -> str | None:
    """
    16.11.2026 (пакет 16.11, т. 10): SOFR за работен ден D излиза на следващия работен ден (по SIFMA) в 08:00 Ню Йорк — сутрин в 07:30 Берлин тя е винаги поне ден назад.
    → „SOFR излиза на следващия работен ден в 08:00 Ню Йорк: последна — 12.11; за 13.11 — днес ~14:00 Берлин“ (реално 16.11). До 16.11 плочката носеше
    „облигационният пазар беше затворен (11.11) — стойността е от 10.11“ — вярно, но объркващо. refreshed — „15:05 Берлин“, когато карето преди отварянето я е обновило. Чиста функция.
    """
    if not as_of:
        return None
    from zoneinfo import ZoneInfo
    nxt = _next_bond_day(dt.date.fromisoformat(as_of))
    rel = _next_bond_day(nxt)
    t = dt.datetime(rel.year, rel.month, rel.day, 8, 0, tzinfo=ZoneInfo("America/New_York")).astimezone(ZoneInfo("Europe/Berlin"))
    dm = lambda d: f"{d.day:02d}.{d.month:02d}"
    td = dt.date.fromisoformat(str(today)[:10])
    if rel == td:
        when = f"днес ~{t:%H:%M} Берлин"
    elif rel > td:
        when = f"{_WD_BG[rel.weekday()]} {dm(rel)} ~{t:%H:%M} Берлин"
    else:
        when = f"излезе на {dm(rel)} в 08:00 Ню Йорк — FRED още не я дава"
    head = f"последна — {dm(dt.date.fromisoformat(as_of))}" + (f" (обновена в {refreshed} от NY Fed)" if refreshed else "")
    return f"SOFR излиза на следващия работен ден в 08:00 Ню Йорк: {head}; за {dm(nxt)} — {when}"


def sofr_midmonth_note(as_of: str | None) -> str | None:
    """
    19.12.2026 (пакет 19.12, В3): SOFR около 15-о число — бележка на плочката, когато стойността е за деня на сетълмента (15-о или следващия работен ден) или за деня след него: тогава
    Treasury взима парите за новите 3-, 10- и 30-годишни облигации, а през април, юни, септември и декември фирмите плащат и данъците си — по-малко пари в репото, SOFR се вдига за
    ден-два. Измерено (NY Fed, config.SOFR_MIDMONTH_TEXT): на самия ден спредът е с ≥ 2 б.п. над средното от предишните три сесии в 16 от 24 месеца от 2025 насам (обикновен ден — 21%);
    на третия ден — обратно. Друг ден → None. Чиста функция.
    """
    if not as_of:
        return None
    d = dt.date.fromisoformat(str(as_of)[:10])
    first = dt.date(d.year, d.month, 15)
    while not _bond_day(first):
        first += dt.timedelta(days=1)
    if d not in (first, _next_bond_day(first)):
        return None
    tax = d.month in config.US_CORP_TAX_MONTHS
    return (f"Около 15-о число: {'корпоративни данъци + ' if tax else ''}сетълмент на държавни облигации ({first:%d.%m}) — SOFR обикновено се вдига за 1–2 дни "
            f"({config.SOFR_MIDMONTH_TEXT}); не е непременно напрежение")


def mark_sofr_schedule(indicators: list[dict], today: str) -> None:
    """16.11.2026 (т. 10): бележката за графика на SOFR върху видимата плочка SOFR − IORB (ind["sofr_note"]); от 19.12 (В3) и за средата на месеца (ind["sofr_calendar"])."""
    for i in indicators or []:
        if str(i.get("name", "")).startswith("SOFR") and not i.get("hide") and i.get("as_of"):
            i["sofr_note"] = sofr_schedule(i["as_of"], today, i.get("sofr_refreshed"))
            i["sofr_calendar"] = sofr_midmonth_note(i["as_of"])


def build_thermometer(macro: dict, today: dt.date | None = None) -> dict:
    """
    Сглобява 9-те индикатора + правилото за режим (8-ми, Market Breadth,
    добавен 2026-08-15; 9-ти, IEI/HYG Credit Spread, добавен 2026-08-25 —
    виж market_breadth()/credit_spread_proxy() докстринговете за пълния
    methodology rationale):
    - VIX > 30 → задължително Defensive (Секция 8)
    - MOVE > 150 или рязък седмичен скок → задължително Defensive (институционален
      стрес в колатералната система бие останалите сигнали, аналогично на VIX правилото)
    - IEI/HYG spike (10д RoC в топ percentile) → задължително Defensive — трети,
      НЕЗАВИСИМ hard-override тригер до VIX/MOVE (credit risk premium, не bond
      price volatility — виж credit_spread_proxy() докстринга защо не е
      дублиране на MOVE логиката); 4/4 известни кризи, 0 false positives в
      backtest-а (Venci, 2026-08-2x)
    - 4+ зелени при 0 червени И поне THERMOMETER_MIN_VISIBLE_FOR_OFFENSIVE (6 от 8
      броени) видими индикатора → Offensive; 3+ червени → Cash; 2 червени →
      Defensive; всичко останало → Defensive (недостатъчно потвърждение)
    Броенето (_count_regime) е само върху ВИДИМИТЕ индикатори (hide=True не участва);
    жълтите и скритите се отчитат изрично в regime_reason. Fed Net Liquidity е
    информативен ("informational") — показва се, но не се брои (пакет 2 т.2). Sizing
    factor пада за всеки не-Offensive режим, не само за принудителните.
    """
    spread = macro.get("spread_2s10s", {})
    nl = macro.get("net_liquidity", {})

    # FIX 2026-07-15: паднал FRED даваше status="unknown" → != "inverted" → GREEN,
    # т.е. фалшив зелен сигнал от липсващи данни. Сега: None → hide (unknown).
    if spread.get("value") is None:
        spread_ind = {"name": "2Y/10Y спред", "value": None,
                      "status": "yellow", "hide": True, "label": ""}
    else:
        spread_ind = {
            "name": "2Y/10Y спред",
            "value": spread.get("value"),
            "status": "red" if spread.get("status") == "inverted" else "green",
            "label": (f"{spread.get('value', '?')}% "
                      f"({'инверсия' if spread.get('status') == 'inverted' else 'нормален'}, "
                      f"{spread.get('direction', '')})"),
        }
        if spread.get("as_of"):
            spread_ind["as_of"] = spread["as_of"]                       # 12.11.2026 (т. 3): датата на последното наблюдение (FRED T10Y2Y)
    nl_ind = _net_liquidity_indicator(nl)

    indicators = [spy_trend(), vix_level(), market_put_call(), spread_ind,
                  nl_ind, move_index(), vix_term_structure(), credit_spread_proxy()]
    fs_ind = _funding_stress_indicator(macro.get("funding_stress"))     # 16.10.2026: само информативен, до Fed Net Liquidity
    if fs_ind:
        indicators.insert(indicators.index(nl_ind) + 1, fs_ind)
    if config.ENABLE_EQUAL_WEIGHT:                                      # 30.10.2026 (поправки от брифа, т. 7): информативен — след SOFR − IORB
        indicators.insert(indicators.index(fs_ind or nl_ind) + 1, equal_weight_vs_cap())
    oas_ind = _credit_oas_indicator(macro.get("credit_oas"), next((i for i in indicators if i["name"] == "IEI/HYG (Credit Spread)"), None))   # 03.11.2026: след IEI/HYG
    if oas_ind:
        indicators.insert(next(k for k, i in enumerate(indicators) if i["name"] == "IEI/HYG (Credit Spread)") + 1, oas_ind)
    if config.ENABLE_MARKET_BREADTH:
        indicators.append(market_breadth())
        try:                                                                 # 18.11.2026 (спешно, т. 5): етикетът — спрямо собствената история
            breadth_relative(indicators[-1], breadth_history(dt.date.today().isoformat()), breadth_filled(dt.date.today().isoformat()))
        except Exception as e:
            print(f"[thermo] етикетът на ширината спрямо историята пропуснат: {type(e).__name__}: {e}")
        _breadth_divergence(indicators)

    for i in indicators:                                                 # 17.11.2026 (пакет 3): 2Y/10Y и Put/Call — информативни (извън броенето)
        if i.get("name") in config.REGIME_INFO_ONLY:
            i["informational"] = True
    count_regime, count_reason, counts = _count_regime(indicators)

    vix_val = next((i["value"] for i in indicators if i["name"] == "VIX"), None)
    move_ind = next((i for i in indicators if i["name"] == "MOVE (Bond Vol)"), None)
    move_val = move_ind.get("value") if move_ind else None
    credit_ind = next((i for i in indicators if i["name"] == "IEI/HYG (Credit Spread)"), None)
    # FIX 2026-10-02 (находка 1 от прегледа): скрит индикатор (hide=True) няма
    # value/delta_1w/roc_*. Хистерезисът може да държи override-а активен при
    # raw=False, а текстът му четеше credit_ind['roc_10d_pct'] → KeyError →
    # build_thermometer пада → брифът не излиза. Видимостта се смята веднъж тук;
    # без данни override-ът (ако се държи по хистерезис) получава изричен текст.
    move_visible = bool(move_ind) and not move_ind.get("hide") and move_val is not None
    credit_visible = (bool(credit_ind) and not credit_ind.get("hide")
                      and credit_ind.get("roc_10d_pct") is not None
                      and credit_ind.get("roc_percentile") is not None)
    move_spike_raw = move_visible and bool(move_ind.get("spike"))
    credit_spike_raw = credit_visible and bool(credit_ind.get("spike"))

    # хистерезис САМО върху delta/RoC-базираните spike флагове (виж бележката
    # над build_thermometer) — VIX и MOVE-ниво нямат "ages out" артефакт, не
    # се пипат
    today_iso = (today or dt.date.today()).isoformat()  # today — само за тестове
    # 16.10.2026 (В2в, трети преглед): броячите се движат по ДАТАТА НА ДАННИТЕ, не по деня на брифа — повторена стойност не е нов ден. РЕАЛНО: ^MOVE няма бар за
    # 12.10 (облигационен празник) → брифовете от 12.10 и 13.10 четат същото 09.10 (98.5 / −8.8), а move_spike отчете 7 → 8; на 07.09 (Labor Day) и 08.09 — същото 04.09.
    # Видим индикатор → датата на неговия последен бар; скрит → датата на последния бар на SPY (денят на пазара).
    spy_ind = next((i for i in indicators if i["name"] == "SPY тренд"), {}) or {}
    market_day = spy_ind.get("as_of") or today_iso
    HYSTERESIS_RELEASED.clear()
    if move_visible:
        move_spike, move_spike_streak = _hysteresis_effective("move_spike", move_spike_raw, move_ind.get("as_of") or today_iso)
        move_frozen = 0
    else:
        move_spike, move_spike_streak, move_frozen = _hysteresis_hidden("move_spike", market_day)
    if credit_visible:
        credit_spike, credit_spike_streak = _hysteresis_effective("credit_spike", credit_spike_raw, credit_ind.get("as_of") or today_iso)
        credit_frozen = 0
    else:
        credit_spike, credit_spike_streak, credit_frozen = _hysteresis_hidden("credit_spike", market_day)

    vix_forces_defensive = vix_val is not None and vix_val > config.VIX_DEFENSIVE_THRESHOLD
    move_forces_defensive = ((move_visible and (move_val > config.MOVE_RED_THRESHOLD or move_spike))
                             or (not move_visible and move_spike))

    # FIX 2026-09-25: всички АКТИВНИ override-и, всеки с условието си за изход,
    # изчислено от кода. Дотук условието не съществуваше никъде — промптът
    # виждаше value/delta/spike, но не и правилото, и на 25.09 макро текстът
    # измисли "единственото, което би отменило Defensive, е MOVE под 85". 85 не
    # е праг никъде в кода; реалният изход дори не изисква спад — само MOVE да
    # спре да расте. Същият клас като старите "20-и percentile" и "2026-09-15":
    # AI-то формулира условия, които не идват от кода. Условията са събрани в
    # списък, защото при два активни override-а изходът изисква ДВЕТЕ да паднат.
    overrides: list[dict] = []
    if vix_forces_defensive:
        overrides.append({
            "trigger": "VIX",
            "text": f"VIX {vix_val:.0f} > {config.VIX_DEFENSIVE_THRESHOLD:.0f} — автоматичен Defensive режим, sizing −50%",
            "exit_condition": (f"VIX падне до {config.VIX_DEFENSIVE_THRESHOLD:.0f} или под "
                               f"(сега {vix_val:.1f})"),
        })
    if move_forces_defensive and not move_visible:
        overrides.append({
            "trigger": "MOVE",
            "state": "hysteresis",
            "text": (f"MOVE: данните липсват днес ({move_frozen}-и ден без данни), override-ът се "
                     f"държи по хистерезис — замразен на {min(move_spike_streak, 2)}/2 дни под "
                     f"прага, скритите дни не се броят за спокойни; освобождава се на "
                     f"{config.HYSTERESIS_HIDDEN_RELEASE_DAYS}-ия пореден ден без данни — sizing −50%"),
            "exit_condition": (f"данните за MOVE да се върнат и седмичната делта да е под "
                               f"+{config.MOVE_SPIKE_WEEKLY_DELTA:.0f} пункта два поредни дни"),
        })
    elif move_forces_defensive:
        exits = []
        if move_val > config.MOVE_RED_THRESHOLD:
            exits.append(f"MOVE падне до {config.MOVE_RED_THRESHOLD:.0f} пункта или под "
                         f"(сега {move_val:.1f})")
        if move_spike:
            # FIX 2026-10-01: честен текст за хистерезиса (виж бележката над
            # build_thermometer) — "седмичният ръст се забави" звучеше като
            # реално успокояване; реално делтата пада САМА до ~седмица чисто
            # защото прозорецът се плъзга, дори MOVE да стои непроменено високо
            exits.append(
                f"седмичната делта (сега {move_ind.get('delta_1w'):+.1f} пункта) да е под "
                f"+{config.MOVE_SPIKE_WEEKLY_DELTA:.0f} пункта два поредни дни (хистерезис — "
                f"дни под прага: {min(move_spike_streak, 2)}/2); без нов скок това става до около "
                "седмица — това е прозорецът, не непременно реално успокояване на стреса")
        # FIX 2026-10-02 (т.1 от прегледа на 02.10): текстът описва РЕАЛНОТО
        # състояние. Преди, при хистерезис (raw spike=False, ниво под 150), падаше
        # в else-клона на "рязък скок" и казваше "MOVE 108 > 150" — невярно
        # (108 < 150, MOVE е жълт). Три различни състояния, три различни текста.
        level_active = move_val > config.MOVE_RED_THRESHOLD
        if level_active or move_spike_raw:
            head = f"MOVE {move_val:.0f}"
            if level_active:
                head += f" > {config.MOVE_RED_THRESHOLD:.0f}"
            if move_spike_raw:
                head += (" и " if level_active else " ") + (
                    f"(рязък седмичен скок, {move_ind.get('delta_1w'):+.1f} пункта)")
            move_text = (head + " — стрес в колатералната система (UST), "
                         "автоматичен Defensive режим, sizing −50%")
            move_state = "active"
        else:
            move_text = (f"MOVE {move_val:.0f}: спайкът отшумява (делта "
                         f"{move_ind.get('delta_1w'):+.1f} пункта, под прага +"
                         f"{config.MOVE_SPIKE_WEEKLY_DELTA:.0f}), хистерезис — дни под прага: "
                         f"{min(move_spike_streak, 2)}/2 — override още активен, sizing −50%")
            move_state = "hysteresis"
        overrides.append({
            "trigger": "MOVE",
            "state": move_state,
            "text": move_text,
            "exit_condition": " И ".join(exits),
        })
    if credit_spike and not credit_visible:
        overrides.append({
            "trigger": "IEI/HYG",
            "state": "hysteresis",
            "text": (f"IEI/HYG: данните липсват днес ({credit_frozen}-и ден без данни), override-ът се "
                     f"държи по хистерезис — замразен на {min(credit_spike_streak, 2)}/2 дни под "
                     f"прага, скритите дни не се броят за спокойни; освобождава се на "
                     f"{config.HYSTERESIS_HIDDEN_RELEASE_DAYS}-ия пореден ден без данни — sizing −50%"),
            "exit_condition": (f"данните за IEI/HYG да се върнат и "
                               f"{config.IEI_HYG_ROC_WINDOW_DAYS}-дневната промяна (RoC) да е под "
                               f"{config.IEI_HYG_ROC_SPIKE_PERCENTILE:.0f}-ия перцентил два поредни дни"),
        })
    elif credit_spike:
        if credit_spike_raw:
            credit_text = (f"IEI/HYG credit spread spike ({credit_ind['roc_10d_pct']:+.1f}% за "
                           f"{config.IEI_HYG_ROC_WINDOW_DAYS}д{_credit_legs(credit_ind)}, {_pct_ord(credit_ind['roc_percentile'])} перцентил) — "
                           "рязък скок на IEI/HYG (лихви + кредит), автоматичен Defensive режим, sizing −50%")      # 19.10.2026: не "разширяване на credit risk premium"
            credit_state = "active"
        else:
            credit_text = (f"IEI/HYG: spike-ът отшумява ({credit_ind['roc_10d_pct']:+.1f}% за "
                           f"{config.IEI_HYG_ROC_WINDOW_DAYS}д{_credit_legs(credit_ind)}, {_pct_ord(credit_ind['roc_percentile'])} перцентил, "
                           f"под {config.IEI_HYG_ROC_SPIKE_PERCENTILE:.0f}-ия), хистерезис — дни под прага: "
                           f"{min(credit_spike_streak, 2)}/2 — override още активен, sizing −50%")
            credit_state = "hysteresis"
        overrides.append({
            "trigger": "IEI/HYG",
            "state": credit_state,
            "text": credit_text,
            "exit_condition": (
                f"{config.IEI_HYG_ROC_WINDOW_DAYS}-дневната промяна (RoC; сега "
                f"{_pct_ord(credit_ind['roc_percentile'])} перцентил) да е под {config.IEI_HYG_ROC_SPIKE_PERCENTILE:.0f}-ия "
                f"перцентил два поредни дни (хистерезис — дни под прага: {min(credit_spike_streak, 2)}/2); "
                f"без нов скок това става до около {config.IEI_HYG_ROC_WINDOW_DAYS} дни — това е "
                "прозорецът на изчислението, не непременно реално успокояване"),
        })

    # реално активните тригери първо, тези в хистерезис след тях (стабилна
    # сортировка — VIX/MOVE/IEI-HYG редът се пази вътре във всяка група)
    overrides.sort(key=lambda o: o.get("state", "active") != "active")

    # 17.11.2026 (пакет 3): IEI/HYG override — само при кредитен натиск (HYG 10 дни ≤ −1% или HY OAS ≥ 75-и перцентил на 20-дневната промяна)
    cp = credit_pressure(credit_ind, oas_ind)
    credit_gate = None
    if any(o["trigger"] == "IEI/HYG" for o in overrides) and cp["active"] is False:           # без данни за кредита (HYG и HY OAS) — override-ът остава (не може да се провери)
        credit_gate = {"removed": True, **cp}
        overrides = [o for o in overrides if o["trigger"] != "IEI/HYG"]
    regime, reason, exit_rule = _merge_regime(count_regime, count_reason, counts, overrides)
    spy_ok = bool(spy_ind.get("trend_ok")) and not spy_ind.get("hide")
    ov_missing = override_data_missing(indicators)
    regime_by_rule = "Cash" if count_regime == "Cash" else ("Offensive" if (spy_ok and not overrides and not ov_missing) else "Defensive")
    regime = regime_by_rule                                              # окончателното (с distribution days и престоя) — apply_market_rule

    # FIX 2026-10-03 (пакет 2 т.10): override, освободен днес заради дълго отсъствие на данни, се казва в брифа — иначе
    # режимът "тихо" се смекчава (виж _hysteresis_hidden). Структурирано поле + изречение в regime_reason.
    released = [{"trigger": {"move_spike": "MOVE", "credit_spike": "IEI/HYG"}.get(k, k), "hidden_days": d}
                for k, d in sorted(HYSTERESIS_RELEASED.items())]
    if released:
        reason += " · " + " ".join(
            f"Override-ът за {r['trigger']} е ОСВОБОДЕН: {r['hidden_days']} поредни дни без данни за индикатора "
            f"(праг {config.HYSTERESIS_HIDDEN_RELEASE_DAYS}) — режимът е по броенето, не по override."
            for r in released)

    # FIX 2026-07-15: преди sizing_factor падаше САМО при принудителен Defensive
    # (VIX/MOVE); нормален Defensive/Cash по броя сигнали оставаше на 1.0 —
    # противоречие със семантиката на режима. Сега всеки не-Offensive → фактор.
    sizing_factor = 1.0 if regime == "Offensive" else config.DEFENSIVE_SIZING_FACTOR

    try:                                                                # 16.11.2026 (т. 10): кога излиза следващата SOFR
        mark_sofr_schedule(indicators, today_iso)
    except Exception as e:
        print(f"[thermo] бележката за графика на SOFR пропусната: {type(e).__name__}: {e}")
    try:                                                                # 12.11.2026 (т. 3): облигационният пазар беше затворен, а борсата — не
        marked = mark_bond_closed(indicators, spy_ind.get("as_of"))
        if marked:
            print(f"[thermo] облигационният пазар беше затворен — етикет върху: {', '.join(marked)}")
    except Exception as e:
        print(f"[thermo] етикетът за затворения облигационен пазар пропуснат: {type(e).__name__}: {e}")

    return {"indicators": indicators, "regime": regime,
            "regime_reason": reason, "sizing_factor": sizing_factor,
            # FIX 2026-09-25: броенето винаги, override-ите с изхода си, и какво
            # би дало броенето само по себе си — за header-а и за макро промпта.
            "counts": counts, "overrides": overrides,
            "regime_by_count": count_regime,
            "regime_by_rule": regime_by_rule, "credit_pressure": cp, "credit_gate": credit_gate,     # 17.11.2026 (пакет 3)
            "exit_rule": exit_rule,
            "hysteresis_released": released,
            }


def override_data_missing(indicators: list[dict]) -> list[str]:
    """17.11.2026 (пакет 3): без данни за VIX / MOVE „няма override“ не може да се потвърди — имената на липсващите (скрити) уреди."""
    names = {"VIX": "VIX", "MOVE (Bond Vol)": "MOVE"}
    return [names[i["name"]] for i in indicators or [] if i.get("name") in names and (i.get("hide") or i.get("value") is None)]


def credit_pressure(credit_ind: dict | None, oas_ind: dict | None) -> dict:
    """
    17.11.2026 (пакет 3): кредитният натиск — HYG за 10 дни ≤ config.CREDIT_PRESSURE_HYG_10D_PCT ИЛИ 20-дневната промяна на HY OAS ≥ config.CREDIT_PRESSURE_OAS_CHG_PCT
    перцентил. HY OAS без данни (FRED) → преценка само по HYG и изричен ред „HY OAS: няма данни от ДД.ММ“; без двете → active None. Чиста функция.
    """
    hyg = (credit_ind or {}).get("hyg_10d_pct") if not (credit_ind or {}).get("hide") else None
    hy = (oas_ind or {}).get("hy") or {}
    oas = hy.get("chg_pct") if (oas_ind and not hy.get("hide") and hy.get("chg_pct") is not None) else None
    out = {"hyg_10d_pct": hyg, "oas_chg_pct": oas, "oas_as_of": hy.get("as_of"), "oas_missing": oas is None, "active": None, "text": "", "oas_span": oas_span(hy)}
    parts = []
    if hyg is not None:
        parts.append(f"HYG за 10 дни {hyg:+.1f}% (праг {config.CREDIT_PRESSURE_HYG_10D_PCT:g}%)")
    if oas is not None:
        parts.append(f"HY OAS — {oas:.0f}-и перцентил" + (f" за {oas_span(hy)}" if oas_span(hy) else "") + f" на 20-дневната промяна (праг {config.CREDIT_PRESSURE_OAS_CHG_PCT:.0f}-и)")      # 10.12.2026 (В4)
    else:
        last = hy.get("as_of") or (oas_ind or {}).get("as_of")
        parts.append(f"HY OAS: няма данни" + (f" от {last[8:10]}.{last[5:7]}" if last else "") + " — само по HYG")
    if hyg is None and oas is None:
        out.update(active=None, text="кредит: няма данни (HYG и HY OAS)")
        return out
    out["active"] = bool((hyg is not None and hyg <= config.CREDIT_PRESSURE_HYG_10D_PCT) or (oas is not None and oas >= config.CREDIT_PRESSURE_OAS_CHG_PCT))
    out["text"] = "; ".join(parts)
    return out


_COLOR_M = {"green": "зелен", "yellow": "жълт", "red": "червен"}


def as_of_notes(indicators: list[dict], brief_date: str | None) -> list[dict]:
    """
    17.12.2026 (пакет 17.12, А2): датата на стойността на всяка карта — ind["as_of_note"] = {"text", "stale"}. Дневните уреди от бари на Yahoo (config.THERMO_DAILY_BAR_NAMES)
    трябва да са от последната сесия преди брифа (sessions.prev_session); по-стара → жълто „⚠ стойността е от 14.12 — последната сесия е 15.12 (дневният бар не е обновен)“.
    На 16.12 VIX, MOVE, VIX TS, breadth и RSP бяха от 14.12 без етикет, а P/C, 2Y/10Y, SOFR, OAS — пресни. Останалите (FRED, SOFR, Net Liquidity) — „към ДД.ММ“ (обичайното
    им закъснение). Без as_of — без бележка. → нов списък (копия), входът не се мени. Чиста функция.
    """
    out = []
    try:
        exp = _sessions.prev_session(brief_date).isoformat() if brief_date else None
    except Exception:
        exp = None
    for ind in indicators or []:
        i = dict(ind)
        d = str(i.get("as_of") or "")[:10]
        if len(d) == 10 and not i.get("hide"):
            dd = f"{d[8:10]}.{d[5:7]}"
            if i.get("assembled"):                                                # 17.12.2026 (А5): сглобеният от 5-мин. бар — с етикет, не е застоял
                i["as_of_note"] = {"text": f"към {dd} — дневният бар е сглобен от 5-мин.", "stale": False, "assembled": True}
            elif exp and i.get("name") in config.THERMO_DAILY_BAR_NAMES and d < exp:
                i["as_of_note"] = {"text": f"⚠ стойността е от {dd} — последната сесия е {exp[8:10]}.{exp[5:7]} (дневният бар не е обновен)", "stale": True}
            else:
                i["as_of_note"] = {"text": f"към {dd}", "stale": False}
        out.append(i)
    return out


def carry_last_known(indicators: list[dict], prev_thermo: dict | None, prev_date: str | None = None) -> list[str]:
    """
    17.12.2026 (пакет 17.12, А1): броен уред без данни днес носи последния си известен цвят от предишния бриф — ind["last_known"] = {"status", "value", "as_of", "n"} и
    hide_reason „без данни (последно: червен, ДД.ММ)“. Червеният НЕ подобрява запаса до Cash (броенето за Cash го брои — cash_reds). На 16.12 Yahoo не обнови бара за 15.12:
    SPY тренд (червен на 15.12) стана „няма данни“ и запасът показа „до Cash: още 3 червени (сега 0)“. Пренос — до config.HYSTERESIS_HIDDEN_RELEASE_DAYS поредни брифа,
    после уредът е само „без данни от ДД.ММ“ (както хистерезисът на override-ите). Информативните — не. Мени indicators на място; → имената с пренесен червен. Не вдига.
    """
    carried_red = []
    try:
        prev = {i.get("name"): i for i in (prev_thermo or {}).get("indicators") or []}
        for ind in indicators or []:
            if ind.get("informational") or not (ind.get("hide") or ind.get("value") is None):
                continue
            p = prev.get(ind.get("name")) or {}
            if not p:
                continue
            if not p.get("hide") and p.get("value") is not None and p.get("status") in _COLOR_M:
                lk = {"status": p["status"], "value": p.get("value"), "as_of": p.get("as_of") or prev_date, "n": 1}
            elif isinstance(p.get("last_known"), dict):
                lk = {**p["last_known"], "n": int(p["last_known"].get("n") or 1) + 1}
            else:
                continue
            d = lk.get("as_of") or ""
            dd = f"{d[8:10]}.{d[5:7]}" if len(d) >= 10 else "?"
            if lk["n"] > config.HYSTERESIS_HIDDEN_RELEASE_DAYS:
                ind["hide_reason"] = f"без данни от {dd} ({lk['n']} брифа) — вече не се брои"
                continue
            ind["last_known"] = lk
            ind["hide_reason"] = f"без данни (последно: {_COLOR_M[lk['status']]}, {dd})"
            if lk["status"] == "red":
                carried_red.append(ind["name"])
    except Exception as e:
        print(f"[thermo] последният известен цвят: {type(e).__name__}: {e}")
    return carried_red


def cash_reds(indicators: list[dict]) -> tuple[list[str], list[str]]:
    """17.12.2026 (А1): червените за Cash — (видимите червени броени уреди, скритите с пренесен червен — carry_last_known). Чиста функция."""
    counted = [i for i in indicators or [] if not i.get("informational")]
    vis = [i["name"] for i in counted if not i.get("hide") and i.get("status") == "red"]
    car = [i["name"] for i in counted if i.get("hide") and (i.get("last_known") or {}).get("status") == "red"]
    return vis, car


def apply_market_rule(thermo: dict, distribution_days: dict | None = None, prev_thermo: dict | None = None, today: dt.date | None = None, history=None,
                      dd_block: dict | None = None, prev_date: str | None = None) -> dict:
    """
    17.11.2026 (пакет 3 — решение след реплея): ЕДНОТО пазарно правило за всички стратегии и несиметричният престой. Условия за Offensive: SPY над растяща 50DMA, няма
    активен override (VIX, MOVE, IEI/HYG при кредитен натиск), distribution days не са червени. Не са изпълнени → Defensive (Cash при 3+ червени броени уреда) — ВЕДНАГА;
    изпълнени → Offensive само ако и предишният бриф е бил Offensive или условията са изпълнени config.REGIME_OFFENSIVE_CONFIRM_DAYS поредни брифа („ден 1 от 2“).
    thermo["rule"] = {"version", "conditions": [{"key", "ok", "text"}], "met", "streak", "pending", "line"}; regime_reason — редът с условията (без „X зелени / Y жълти“).
    dd_block — готовият блок (тестовете); иначе _distribution_block (идемпотентен за деня). Не вдига: грешка → thermo непроменен.
    """
    if not isinstance(thermo, dict) or thermo.get("unavailable") or not thermo.get("indicators"):
        return thermo
    try:
        out = dict(thermo)
        carry_last_known(thermo["indicators"], prev_thermo, prev_date)        # 17.12.2026 (пакет 17.12, А1): уред без данни — последният известен цвят
        spy = next((i for i in thermo["indicators"] if i.get("name") == "SPY тренд"), {}) or {}
        conds = []
        if spy.get("hide") or spy.get("value") is None:                     # 23.12.2026 (А3): непроверено — ok None (без ✓ / ✗); Offensive пак не се потвърждава
            lk = spy.get("last_known") or {}
            conds.append({"key": "trend", "ok": None, "text": "SPY тренд: " + (spy["hide_reason"] if lk else "няма данни") + " — Offensive не може да се потвърди"})
        elif spy.get("trend_ok"):
            conds.append({"key": "trend", "ok": True, "text": f"SPY {spy['value']:.0f} над растяща 50DMA ({spy.get('ma50'):.0f}) ✓"})
        elif not spy.get("above_50dma"):
            conds.append({"key": "trend", "ok": False, "text": f"SPY {spy['value']:.0f} под 50DMA ({spy.get('ma50'):.0f}) ✗"})
        else:
            conds.append({"key": "trend", "ok": False, "text": f"SPY над 50DMA, но тя не расте ({spy.get('ma50_prev'):.0f} → {spy.get('ma50'):.0f}) ✗"})
        ov = thermo.get("overrides") or []
        miss = override_data_missing(thermo["indicators"])
        co0 = credit_override_status(thermo) or {}
        if co0.get("unknown") and not ov:                                   # 17.12.2026 (А1): кредитният override с липсващ крак — не може да се провери
            miss = miss + ["IEI/HYG"]
        if miss and not ov:                                                 # 23.12.2026 (А3): „override: без данни“, не „няма override ✓“ и не ✗
            conds.append({"key": "override", "ok": None, "text": f"override: без данни за {', '.join(miss)} — не може да се провери"})
        elif ov:
            conds.append({"key": "override", "ok": False, "text": "override: " + "; ".join(o.get("trigger", "?") + (" (хистерезис)" if o.get("state") == "hysteresis" else "") for o in ov) + " ✗"})
        else:
            g = thermo.get("credit_gate")
            conds.append({"key": "override", "ok": True, "text": "няма override ✓" + (" (IEI/HYG скок без кредитен натиск — не блокира)" if g else "")})
        if dd_block is None:
            today_iso = (today or dt.date.today()).isoformat()
            dd_block = _distribution_block(distribution_days, (distribution_days or {}).get("as_of") or today_iso, history) if config.DISTRIBUTION_DAYS_BLOCKS_OFFENSIVE else {"blocked": False}
        dd = distribution_days or {}
        if dd_block.get("blocked"):
            conds.append({"key": "dd", "ok": False, "text": f"distribution days червени (SPY {dd.get('spy_count', '?')}, QQQ {dd.get('qqq_count', '?')}; праг {config.DISTRIBUTION_DAYS_RED})"
                          + (" — по хистерезис" if dd_block.get("kind") == "hysteresis" else "") + " ✗"})
        elif dd.get("unchecked"):                                               # 23.12.2026 (А2 / А3): ✓ само за проверено
            un = dd.get("unchecked_n") or {}
            rng = ", ".join(f"{k} {c} или {c + un[k]}" if un.get(k) == 1 else f"{k} от {c} до {c + un.get(k, 0)}" if un.get(k) else f"{k} {c}"
                            for k, c in (("SPY", dd.get("spy_count")), ("QQQ", dd.get("qqq_count"))) if c is not None)
            days = ", ".join(f"{x[8:10]}.{x[5:7]}" for x in dd["unchecked"])
            nc = "не е проверен" if len(dd["unchecked"]) == 1 else "не са проверени"
            if dd_known(dd) == "nonred":                                         # 24.12.2026 (gap-2412, т. 3): и в най-лошия случай под прага — не са червени със сигурност
                conds.append({"key": "dd", "ok": True, "text": f"distribution days не са червени ✓ ({days} {nc}, но и с {'него' if len(dd['unchecked']) == 1 else 'тях'} — "
                                                              f"{rng}, под {config.DISTRIBUTION_DAYS_RED})"})
            else:
                conds.append({"key": "dd", "ok": None, "text": f"distribution days: {days} {nc} — {rng} (червено от {config.DISTRIBUTION_DAYS_RED})"})
        else:
            conds.append({"key": "dd", "ok": True, "text": "distribution days не са червени ✓"})
        met = all(c["ok"] for c in conds)
        vis_red, car_red = cash_reds(thermo["indicators"])
        cash = thermo.get("regime_by_count") == "Cash" or len(vis_red) + len(car_red) >= 3      # 17.12.2026 (А1): пренесеният червен се брои за Cash
        prev_rule = (prev_thermo or {}).get("rule") or {}
        prev_regime = (prev_thermo or {}).get("regime")
        need = config.REGIME_OFFENSIVE_CONFIRM_DAYS
        pending = None
        if not met or cash:
            regime, streak = ("Cash" if cash else "Defensive"), (int(prev_rule.get("streak") or 0) + 1 if (met and prev_rule.get("met")) else (1 if met else 0))
        elif prev_regime == "Offensive":
            regime, streak = "Offensive", max(int(prev_rule.get("streak") or 0) + 1, need)
        else:
            streak = (int(prev_rule.get("streak") or 0) if prev_rule.get("met") else 0) + 1
            if streak >= need:
                regime = "Offensive"
            else:
                regime = "Defensive"
                pending = f"условията са изпълнени — ден {streak} от {need}: Offensive от утре, ако се задържат"
        red = vis_red + [f"{n} (без данни — последно червен)" for n in car_red]
        line = " · ".join(c["text"] for c in conds)
        if cash:
            line += f" · Cash: {len(red)} червени уреда ({', '.join(red)})"
        if pending:
            line += f" · {pending}"
        cp = dict(thermo.get("credit_pressure") or {})
        oas_t = next((i for i in out["indicators"] if "OAS" in (i.get("name") or "")), None)
        if cp.get("oas_missing"):                                       # 17.11.2026 (пакет 3, т. 4): FRED не върна HY OAS — от кога, видимо (плочката и редът за кредита)
            prev_oas = next((i for i in (prev_thermo or {}).get("indicators") or [] if "OAS" in (i.get("name") or "")), {}) or {}
            since = ((prev_oas.get("hy") or {}).get("as_of") or ((prev_thermo or {}).get("rule") or {}).get("oas_missing_since") or cp.get("oas_as_of"))
            note = f"HY OAS: няма данни" + (f" от {since[8:10]}.{since[5:7]}" if since else "") + " — условието за кредит е само по HYG"
            cp["text"] = "; ".join([p for p in (cp.get("text") or "").split("; ") if not p.startswith("HY OAS")] + [note])
            cp["oas_missing_since"] = since
            if oas_t is not None:
                oas_t["hide_reason"] = note
        out.update(regime=regime, sizing_factor=1.0 if regime == "Offensive" else config.DEFENSIVE_SIZING_FACTOR,
                   regime_reason=line,
                   exit_rule=("Offensive се задържа, докато трите условия са изпълнени; при първото неизпълнено — Defensive още същия ден." if regime == "Offensive" else
                              f"Offensive: трите условия ({'; '.join(c['text'] for c in conds if not c['ok']) or 'изпълнени'}) — {need} поредни дни."),
                   rule={"version": config.REGIME_RULE_VERSION, "conditions": conds, "met": met, "streak": streak, "pending": pending, "cash": cash,
                         "line": line, "credit": cp.get("text"), "oas_missing_since": cp.get("oas_missing_since"),
                         "credit_override": credit_override_status({**out, "credit_pressure": cp})})          # 19.11.2026 (пакет 19.11, т. 3)
        return out
    except Exception as e:
        print(f"[thermo] пазарното правило не се приложи: {type(e).__name__}: {e}")
        return thermo


def _sgn(x: float) -> str:
    """+1.4 / −0.3 (типографски минус)."""
    return f"{x:+.1f}".replace("-", "−")


def credit_override_status(thermo: dict | None) -> dict | None:
    """
    19.11.2026 (пакет 19.11, т. 3): кредитният override по едното правило — СКОК на IEI/HYG (10д RoC ≥ config.IEI_HYG_ROC_SPIKE_PERCENTILE перцентил) И КРЕДИТЕН НАТИСК (HYG за 10 дни
    ≤ config.CREDIT_PRESSURE_HYG_10D_PCT ИЛИ 20-дневната промяна на HY OAS ≥ config.CREDIT_PRESSURE_OAS_CHG_PCT перцентил) — всяка част с ✓ / ✗ и числото. Override-ът, държан
    по хистерезиса на скока (2 поредни дни под прага, от 01.10), се казва изрично. → {"spike", "hyg", "oas", "pressure", "active", "text"}; без IEI/HYG → None. Чиста функция.
    Реално, 19.11: скок — 84-и ✗; HYG −1.1% ✓; HY OAS — 73-и ✗ → натиск има, скок няма → няма override.
    """
    t = thermo or {}
    ind = next((i for i in t.get("indicators") or [] if str(i.get("name", "")).startswith("IEI/HYG")), None)
    if ind is None:
        return None
    cp = t.get("credit_pressure") or {}
    thr = config.IEI_HYG_ROC_SPIKE_PERCENTILE
    p = None if ind.get("hide") else ind.get("roc_percentile")
    held = next((o for o in t.get("overrides") or [] if o.get("trigger") == "IEI/HYG"), None)
    spike_now = isinstance(p, (int, float)) and p >= thr
    if not isinstance(p, (int, float)):
        sp = {"ok": None, "text": f"скок IEI/HYG (10д RoC ≥ {thr:g}-и перц.): няма данни" + (" — override-ът се държи по хистерезис" if held else "")}
    else:
        sp = {"ok": spike_now, "text": f"скок IEI/HYG (10д RoC ≥ {thr:g}-и перц.) — {p:.0f}-и " + ("✓" if spike_now else "✗") + (" (override-ът се държи по хистерезис — 2 дни под прага)" if held and not spike_now else "")}
        # 17.12.2026 (пакет 17.12, Б5): дяловете в скока — само показване, правилото не се пипа. ln(IEI/HYG) = ln IEI − ln HYG → RoC ≈ IEI − HYG.
        # Реално 17.12: +1.4% = IEI +1.1% (лихви) и HYG −0.3% (кредит) — скокът идва главно от лихвите.
        r, ie, hg = ind.get("roc_10d_pct"), ind.get("iei_10d_pct"), ind.get("hyg_10d_pct")
        if all(isinstance(x, (int, float)) for x in (r, ie, hg)):
            main_leg = "лихвите" if abs(ie) > abs(hg) else "кредита"
            sp["legs"] = {"roc": r, "iei": ie, "hyg": hg, "main": main_leg}
            sp["text"] += f" [{_sgn(r)}% = IEI {_sgn(ie)}% (лихви) и HYG {_sgn(hg)}% (кредит) — главно от {main_leg}]"
    hyg, oas = cp.get("hyg_10d_pct"), cp.get("oas_chg_pct")
    hx, ox = config.CREDIT_PRESSURE_HYG_10D_PCT, config.CREDIT_PRESSURE_OAS_CHG_PCT
    hy = {"ok": None, "text": f"HYG 10д ≤ {hx:g}%: няма данни"} if hyg is None else {"ok": hyg <= hx, "text": f"HYG 10д ≤ {hx:g}% — {hyg:+.1f}% " + ("✓" if hyg <= hx else "✗")}
    if cp.get("oas_missing") or oas is None:
        since = cp.get("oas_missing_since")
        oa = {"ok": None, "text": "HY OAS 20д: няма данни" + (f" от {since[8:10]}.{since[5:7]}" if since else "") + " — само по HYG"}
    else:
        sp_ = cp.get("oas_span") or ""                                                       # 10.12.2026 (В4): „за ~3 г.“
        oa = {"ok": oas >= ox, "text": f"HY OAS 20д ≥ {ox:g}-и перц.{(' за ' + sp_) if sp_ else ''} — {oas:.0f}-и " + ("✓" if oas >= ox else "✗")}
    pressure = cp.get("active")
    active = bool(held)
    # 23.12.2026 (пакет 23.12, А3): натискът е „HYG ИЛИ OAS“ — без HYG и с OAS ✗ той е НЕИЗВЕСТЕН (HYG може да е ≤ −1%), не „няма“ (23.12: IEI/HYG без цена за 22.12 →
    # „няма override ✓“). Без OAS — само по HYG (решение 17.11, пакет 3).
    legs = [hy["ok"]] + ([] if (cp.get("oas_missing") or oas is None) else [oa["ok"]])
    pressure_eff = True if any(x is True for x in legs) else (None if any(x is None for x in legs) else False)
    # 17.12.2026 (пакет 17.12, А1): липсващ крак, който решава → „не може да се провери“ (до 17.12: „скок: няма данни“ + натиск → „няма override (натиск без скок)“, 16.12)
    unknown = not active and ((sp["ok"] is None and pressure_eff is not False) or (spike_now and pressure_eff is None))
    if unknown:
        verdict = "→ не може да се провери (" + ("скок: няма данни" if sp["ok"] is None else "натиск: няма данни") + ")"
    else:
        verdict = ("→ override: Defensive" if active else "→ няма override" + (" (скок без натиск)" if spike_now and pressure is False else "")
                   + (" (натиск без скок)" if pressure and not spike_now else ""))
    text = f"Кредитен override: {sp['text']} И кредитен натиск ({hy['text']} ИЛИ {oa['text']}) {verdict}"
    return {"spike": sp, "hyg": hy, "oas": oa, "pressure": pressure, "pressure_eff": pressure_eff, "active": active, "unknown": unknown, "verdict": verdict, "text": text}


def thermometer_unavailable(exc: BaseException) -> dict:
    """
    FIX 2026-10-02 (находка 1 от прегледа): fallback, когато build_thermometer()
    гръмне изцяло — режимът е "Defensive (термометърът е недостъпен)" със
    sizing ×0.5, вместо run() да падне и брифът да не излезе. Същата форма като
    нормалния резултат (шаблонът/имейлът/макро промптът четат тези ключове).
    """
    reason = "Defensive (термометърът е недостъпен)"
    return {"indicators": [], "regime": "Defensive", "regime_reason": reason,
            "sizing_factor": config.DEFENSIVE_SIZING_FACTOR,
            "counts": f"термометърът е недостъпен ({type(exc).__name__})",
            "overrides": [], "regime_by_count": "Defensive",
            "exit_rule": ("Термометърът не можа да се изчисли днес — режимът е Defensive "
                          "по подразбиране до следващия успешен run."),
            "unavailable": True, "error": f"{type(exc).__name__}: {exc}"}


if __name__ == "__main__":
    import json
    from macro_layer import collect_macro_layer
    print(json.dumps(build_thermometer(collect_macro_layer()),
                     indent=2, ensure_ascii=False, default=str))

"""
Track Record — проследява какво реално се случва с исторически Action
препоръки след като са дадени. Данните вече се трупат ежедневно в
data/YYYY-MM-DD.json (виж main.py docstring-а) именно за тази цел.

Entry price = средата (midpoint) на plan.entry_range в деня на препоръката.

Двуфазова резолюция (реалната система НЕ затваря позицията на target_1 —
превключва на trailing stop под 10DMA, за да улови допълнителен upside):

  Фаза 1 ("open"): от деня СЛЕД entry-то, следим дневен High/Low спрямо
  target_1/stop_loss.
    - Low <= stop_loss           → терминално "stopped", realized_r = -1.0
    - High >= target_1           → преминаваме във Фаза 2 ("trailing")
    - И двете в един ден (gap)   → "stopped" печели (консервативно допускане)
    - Нищо от горното до config.BACKTEST_MAX_HOLD_WEEKS след entry-то
      → терминално "expired", realized_r = None (неопределен изход, target_1
      никога не е бил стигнат — не участва в win/loss статистиката)

  Фаза 2 ("trailing"): от деня СЛЕД докосването на target_1, следим дневен
  Close спрямо rolling 10-дневна средна (10DMA) на Close.
    - Close < 10DMA за първи път  → терминално "trailing_stop_exit",
      realized_r = (exit_price - entry_price) / (entry_price - stop_loss),
      закръглено до 2 знака (не хардкоднато +2.0 — реалният upside/downside
      след target_1 варира).
    - Ако Фаза 2 продължи отвъд config.BACKTEST_MAX_HOLD_WEEKS (броено от
      ОРИГИНАЛНОТО entry, не от target_1 датата) без Close < 10DMA
      → терминално "expired_in_trail", realized_r по същата формула спрямо
      последната налична Close цена (НЕ null — за разлика от Фаза-1
      "expired", тук вече знаем сделката е била печеливша поне до target_1).

Уникален идентификатор на позиция: (ticker, entry_date) — един тикър,
препоръчан на различни дати, е ОТДЕЛНА позиция, ОСВЕН ако новата дата попада
в ЖИВОТА на вече записана позиция за същия тикър, т.е. в интервала
[entry_date, resolution_date] (или след entry_date, докато е още жива). Нова
позиция се разрешава едва СЛЕД реална резолюция на предходната
(stopped/trailing_stop_exit/expired/expired_in_trail), не по изтичане на
времеви прозорец — иначе screener-ът препоръчва пак същия незатворен
интерес и той се брои като отделна сделка, изкуствено удвоявайки/
утроявайки статистиката (виж _is_continuation).

Персистира се в data/backtest_tracker.json, keyed по "{ticker}_{entry_date}".

Track Record v2 (пакет 1, 2026-10-03): плановете с method == "v2" не влизат с
"entry = средата на entry_range", а като buy-stop на pivot (виж trade_sim.py):
статус "pending" до първата сесия с High >= pivot в прозорец от 5 сесии (вкл. деня на
брифа), вход по max(Open, pivot); иначе "not_triggered" (извън статистиката).
Състоянието се преизчислява БЕЗ памет от сигнала при всеки run (чиста функция на
плана и дневните барове) — затова не зависи от пропуснати run-ове. v1 записите
(без "method") се резолвират както досега.

Graceful degradation (Секция 7): провал на price fetch за конкретен тикър
→ остава в текущия си статус, опитва пак следващия ден; липсващ/повреден
tracker JSON → започва от празен dict; провал на update_backtest_tracker()
като цяло → старият tracker на диска остава недокоснат (последно успешно
състояние), get_backtest_summary() продължава да го чете нормално.
"""
from __future__ import annotations
import datetime as dt
import json
import re
import statistics

import pandas as pd
import yfinance as yf

import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
import config
from src import net_utils
from src import enrich
from src import corp_actions           # 13.10.2026: съществено отделяне след входа → needs_manual_review
from src import trade_sim
from src import setup_rules

_TRACKER_PATH = config.DATA_DIR / "backtest_tracker.json"
_SNAPSHOT_RE = re.compile(r"^\d{4}-\d{2}-\d{2}\.json$")
_LIVE_STATUSES = ("open", "trailing")
# Пакет 1б (05.10): втора, НЕЗАВИСИМА книга в същия tracker — Watchlist buy-stop кандидатите ("buystop"). Запис без "category" е Action
# (всичко, записано до пакет 1б). Всеки четец на позиции (OPEN✓, RE-ENTRY, COT, обобщението на Action) гледа само is_action_record().
CATEGORY_ACTION, CATEGORY_BUYSTOP = "action", "buystop"
CATEGORY_QM = "qm_breakout"        # Qullamaggie breakout кандидатите (отделна стратегия — измерване, не препоръка); същото правило: никой четец на позиции не я брои
CATEGORY_GLB_WISH = "glb_wish"   # GLB по Уиш (буквалното правило, без нашите филтри — измерване, не препоръка); същото правило: никой четец на позиции не я брои
# 21.10.2026 (етап 4): "glb_wish" се показва като "GLB — наш вариант (close)" (линията е нашата) и спира от GLB_WISH_HIGH_TRACK_FROM; "glb_wish_high" е книгата "GLB по Уиш" по НЕГОВОТО
# правило (линия по месечния High). Двете имат една и съща симулация (trade_sim.simulate_glb_wish), резолюция и обобщение — различават се само по линията на сигнала.
CATEGORY_GLB_WISH_HIGH = "glb_wish_high"
GW_CATEGORIES = (CATEGORY_GLB_WISH, CATEGORY_GLB_WISH_HIGH)
# v2: "pending" още няма позиция (чака buy-stop), но трябва да се резолвира всеки run
_RESOLVABLE_STATUSES = _LIVE_STATUSES + ("pending",)

# FIX 2026-09-17: датата, за която резолюцията вече е минала В ТОЗИ ПРОЦЕС —
# пази от двоен yf.download(), когато resolve_positions_only() е извикан рано
# и update_backtest_tracker() го последва в същия run. Виж resolve_positions_only().
#
# СЪЗНАТЕЛНО in-process, не персистирано във файл: персистиран
# "last_resolved_date" би потискал резолюцията и при РЪЧЕН re-trigger на
# workflow-а същия ден (правено е), т.е. вторият run щеше да показва остаряло
# Track Record състояние — точно дефектът, който този фикс поправя. Флагът
# нарочно живее само колкото процеса.
#
# НЕ се пази в самия tracker dict: get_backtest_summary() прави
# `for r in records: by_status[r.get("status")] += 1` (ред ~425), значи
# мета-запис без "status" би добавил by_status[None] в dashboard брояча.
_RESOLVED_THIS_RUN: str | None = None


# ──────────────────────────────────────────────────────────────────────────
# Persistence
# ──────────────────────────────────────────────────────────────────────────
def _load_tracker() -> dict:
    if _TRACKER_PATH.exists():
        try:
            return json.loads(_TRACKER_PATH.read_text(encoding="utf-8"))
        except Exception as e:
            print(f"[backtest] tracker JSON повреден, започвам от празен: {e}")
    return {}


def _save_tracker(tracker: dict) -> None:
    config.DATA_DIR.mkdir(exist_ok=True)
    _TRACKER_PATH.write_text(json.dumps(tracker, ensure_ascii=False, indent=1, default=str),
                             encoding="utf-8")


def _state_path() -> pathlib.Path:
    return config.DATA_DIR / "track_record_state.json"


def load_state() -> dict:
    """
    Състоянието на Track Record методологията (виж tracker_switch.py). Липсващ/повреден
    файл → {} (методология v1, т.е. още не е превключено). Път от config.DATA_DIR при всяко
    извикване, не при импорт.
    """
    p = _state_path()
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception as e:
            print(f"[backtest] state JSON повреден, считам методология v1: {e}")
    return {}


def methodology() -> str:
    return "v2" if load_state().get("methodology") == "v2" else "v1"


def record_category(rec: dict) -> str:
    return rec.get("category") or CATEGORY_ACTION


def is_action_record(rec: dict) -> bool:
    """Запис от Action книгата (без "category" или "action"). Buy-stop кандидатите НЕ са позиции — не се чете като такива никъде."""
    return record_category(rec) == CATEGORY_ACTION


# ──────────────────────────────────────────────────────────────────────────
# Четене на книгите — ЕДНО място (етап 3, част Б, 20.10.2026). До 20.10 всеки четец (main._live_positions / _pending_action_plans / _last_resolved_positions,
# чакащите и живите buy-stop записи, живите тикъри, четирите обобщения, следобедната OI снимка) повтаряше филтъра "книга + методология + статус", "най-скорошният
# запис на тикъра" и интервалите за отметките "и Action / и buy-stop / и QM". Поведението е същото (реплеят: 24 брифа — обобщенията и четците, стар ↔ нов код).
# ──────────────────────────────────────────────────────────────────────────
LIVE = trade_sim.LIVE                 # ("pending", "open", "trailing") — записът още тече
POSITION = _LIVE_STATUSES             # ("open", "trailing") — задействан вход (позиция)


def book_records(category: str | None = CATEGORY_ACTION, *, statuses: tuple | None = None, method: str | None = "v2", tracker: dict | None = None) -> list[dict]:
    """
    Записите на една книга в реда на tracker-а. category=None — всички книги; method=None — и v1 (архивът); statuses — кортеж от статуси или None (всички).
    tracker — вече прочетен dict (обобщенията го ползват повторно; OI снимката чете файла по своя път); иначе — _load_tracker().
    """
    tr = _load_tracker() if tracker is None else tracker
    return [r for r in tr.values()
            if (method is None or r.get("method") == method) and (category is None or record_category(r) == category)
            and (statuses is None or r.get("status") in statuses)]


def latest_by_ticker(records: list[dict], key: str = "entry_date") -> dict[str, dict]:
    """Тикър → записът с най-голям `key` (при равенство — първият в реда на tracker-а). Записите трябва да имат ticker и key."""
    out: dict[str, dict] = {}
    for rec in records:
        cur = out.get(rec["ticker"])
        if cur is None or rec[key] > cur[key]:
            out[rec["ticker"]] = rec
    return out


def book_intervals(category: str, tracker: dict, exclude: tuple = ()) -> dict[str, list[tuple[str, str]]]:
    """Тикър → интервалите [entry_date, resolution_date | 9999-12-31] на v2 записите на книгата (без статусите в exclude — записи, които не са станали позиция)."""
    d: dict = {}
    for a_ in book_records(category, tracker=tracker):
        if a_.get("entry_date") and a_.get("status") not in exclude:
            d.setdefault(a_["ticker"], []).append((a_["entry_date"], a_.get("resolution_date") or "9999-12-31"))
    return d


def overlaps(rec: dict, intervals: dict) -> bool:
    """Отметката "и Action / и buy-stop / и QM": интервалът на записа се застъпва с интервал на същия тикър в другата книга."""
    s0, e0 = rec["entry_date"], rec.get("resolution_date") or "9999-12-31"
    return any(a0 <= e0 and s0 <= b0 for a0, b0 in intervals.get(rec["ticker"], []))


def _snapshot_files() -> list[pathlib.Path]:
    """Само YYYY-MM-DD.json — изключва кеш файлове (cot_cache.json и т.н.)."""
    return sorted(p for p in config.DATA_DIR.glob("*.json") if _SNAPSHOT_RE.match(p.name))


# ──────────────────────────────────────────────────────────────────────────
# Стъпка 1: нови позиции от Action snapshot-ите (с дедупликация)
# ──────────────────────────────────────────────────────────────────────────
def _is_continuation(tracker: dict, ticker: str, entry_date: str, category: str = CATEGORY_ACTION) -> bool:
    """
    True ако entry_date попада В ЖИВОТА на вече записана позиция за същия тикър:
    интервалът [entry_date, resolution_date], или [entry_date, ∞) докато е жива.

    FIX 2026-09-18: замества _has_live_position(), който питаше "има ли жива
    позиция СЕГА" — проверка на СЪСТОЯНИЕ, докато обявената семантика (виж
    модулния docstring и FIX 2026-07-09) е ВРЕМЕВА: "нова позиция за същия
    тикър се разрешава едва СЛЕД реална резолюция на предходната".

    Разликата не е козметична. Снимките са постоянни и _ingest_new_positions()
    ги обхожда наново при ВСЕКИ run, а решението за пропускане не се записваше
    никъде. Затова един и същ стар запис се пре-разглеждаше всеки ден срещу
    различно състояние — и в мига, в който блокиращата позиция резолвираше,
    отговорът се обръщаше и двумесечна снимка влизаше като "нова сделка".

    Потвърдени случаи, всичките с тикър в Action списъка два поредни дни:
      ADI_2026-06-19, CAT_2026-06-19 (появил се 21.07), ROK_2026-06-19
      (24.08), TRV_2026-07-03 (03.08, 4 дни след като TRV_2026-06-29
      резолвира), FITB_2026-07-21 (18.09, ден след като FITB_2026-07-20
      резолвира). Трите резолвирани фантома вече бяха преброени в
      статистиката като реални загуби (-1.0R всеки, 3 от 24 резолюции).

    Механизмът беше ЗАБЕЛЯЗАН на 02.08 (виж _resolve_position docstring-а,
    CAT_2026-06-19 е разгледан поименно), но мис-класифициран като timing/
    reporting особеност — решението тогава беше `discovered_date`, за да не
    изчезва от седмичния изглед. Въпросът дали записът изобщо е трябвало да
    бъде ingest-нат не беше зададен.

    Отворена позиция дава end=None → блокира всичко след себе си, т.е.
    предишното поведение е запазено точно. Новото е, че отговорът вече не
    зависи от МОМЕНТА на оценяване.

    Съзнателно позволено: ако блокираща позиция резолвира с дата ПРЕДИ датата
    на кандидата (късно открита резолюция — виж `discovered_date`), кандидатът
    става легитимен нов вход. Това е правилно — първата сделка реално е
    приключила преди втория вход.
    """
    for rec in tracker.values():
        if rec.get("ticker") != ticker:
            continue
        if record_category(rec) != category:     # пакет 1б: книгите са независими — buy-stop запис не блокира Action и обратно
            continue
        start = rec.get("entry_date")
        if not start or start > entry_date:
            continue
        end = rec.get("resolution_date")
        if end is None or entry_date <= end:
            return True
    return False


_V2_PLAN_KEYS = ("buy_stop", "max_chase", "stop_loss", "target_1", "entry_mid")


def regime_rule_tag(entry_date: str) -> dict:
    """17.11.2026 (пакет 3): новите записи (от config.REGIME_RULE_VERSION) пазят, че режимът им е по едното пазарно правило; старите не се пипат."""
    return {"regime_rule": config.REGIME_RULE_VERSION} if str(entry_date) >= config.REGIME_RULE_VERSION else {}


def _new_v2_record(ticker: str, entry_date: str, plan: dict) -> dict:
    """
    v2 запис: entry_date = датата на брифа (препоръката); реалният вход е fill_date /
    fill_price (след buy-stop). entry_price = планиращият вход (сигналният close) до
    входа, после реалната цена на входа — така старите потребители на полето (таблицата
    с отворени позиции, OPEN✓ текстът) показват реалното.
    """
    return {
        "method": "v2", "ticker": ticker, "entry_date": entry_date, "status": "pending",
        "signal_price": plan["entry_mid"], "entry_price": plan["entry_mid"],
        "buy_stop": plan["buy_stop"], "max_chase": plan["max_chase"],
        "stop_loss": plan["stop_loss"], "target_1": plan["target_1"],
        # 06.11.2026 (т. 1): новите записи — стоп и цел от реалния вход (trade_sim.fill_stop); планът при референтния вход остава за проследимост
        **({"stop_rule": "fill", "struct_stop": plan.get("struct_stop"), "plan_stop_loss": plan["stop_loss"], "plan_target_1": plan["target_1"]} if plan.get("stop_rule") == "fill" else {}),
        "window_sessions": plan.get("window_sessions") or config.BUY_STOP_WINDOW_SESSIONS,
        "valid_through": plan.get("valid_through"),
        "fill_date": None, "fill_price": None, "risk_per_share": None,
        "target1_hit_date": None, "partial_price": None, "partial_fraction": 0.0,
        "exit_date": None, "exit_price": None,
        "resolution_date": None, "discovered_date": None,
        "realized_r": None, "current_r": None,
        # т.8: доходност върху входа (с частичната продажба) и на SPY за същите периоди
        "return_pct": None, "spy_return_pct": None, "alpha_pct": None,
    }


# 13.10.2026 (решение на Венци): между датата на запис и датата на разпределение на предстоящо отделяне (EDGAR 8-K, spinoff_watch — прозорците идват от дневника, за да важат
# и при повторния ingest на стари snapshot-и) НЯМА нов запис в никоя книга; причината е в LAST_SPINOFF_SKIPS (→ brief["spinoff"]["skipped_entries"]).
SPINOFF_WINDOWS: dict[str, list[tuple[str, str]]] = {}
LAST_SPINOFF_SKIPS: list[dict] = []


def _spinoff_skip(ticker: str, entry_date: str, category: str) -> bool:
    for rec, dist in SPINOFF_WINDOWS.get(ticker, []):
        if rec <= entry_date <= dist:
            row = {"ticker": ticker, "category": category, "entry_date": entry_date, "record": rec, "distribution": dist,
                   "reason": f"предстоящо отделяне: запис {rec}, разпределение {dist} — нов вход не се записва"}
            if row not in LAST_SPINOFF_SKIPS:
                LAST_SPINOFF_SKIPS.append(row)
                print(f"[backtest] {ticker} ({category}, {entry_date}): {row['reason']}")
            return True
    return False


def apply_spinoff_notes(active: dict[str, dict], today: dt.date | None = None) -> int:
    """
    13.10.2026 (решение на Венци): отворен / чакащ запис в книгите на тикър с активно предупреждение за отделяне получава САМО бележка "предстои отделяне на ДД.ММ (запис ДД.ММ)"
    (spinoff_note) — ръчният преглед остава от деня на отделянето (_flag_spin_off). Бележка с минала дата на разпределение или на затворен запис се маха. Връща броя бележки. Не вдига.
    """
    try:
        from src import spinoff_watch
        today_iso = (today or dt.date.today()).isoformat()
        tracker = _load_tracker()
        n, changed = 0, False
        for rec in tracker.values():
            t, st = rec.get("ticker"), rec.get("status")
            h = (active or {}).get(t)
            if h and st in LIVE:
                note = {"text": spinoff_watch.note_text(h), "record": h["record"], "distribution": h["distribution"]}
                if rec.get("spinoff_note") != note:
                    rec["spinoff_note"], changed = note, True
                n += 1
            elif rec.get("spinoff_note") and (st not in LIVE or rec["spinoff_note"].get("distribution", "") < today_iso):
                rec.pop("spinoff_note"); changed = True          # затворен запис / минало отделяне; провал на EDGAR (active = {}) НЕ маха бележката
        if changed:
            _save_tracker(tracker)
        return n
    except Exception as e:
        print(f"[backtest] бележките за отделяне пропуснати: {type(e).__name__}: {e}")
        return 0


DEAL_CLOSED = "deal_closed"


# 10.11.2026: записите, развалени на 10.11 от орязаната история на Yahoo след делистването (за ROKU Yahoo връща само 06.11 и 09.11 — бар без обем): резолюцията на 10.11 премести входа
# на buy-stop записа от 22.10 ($159.89) на 06.11 ($160.21), а Action записът от 09.11 получи вход на бара без търговия. Стойностите — РЕАЛНИТЕ от tracker-а преди run-а на 10.11 (commit b999344).
DEAL_CLOSED_REPAIR = {
    "ROKU_2026-10-20_buystop": {"fill_date": "2026-10-22", "fill_price": 159.89, "entry_price": 159.89, "risk_per_share": 11.36, "fill_risk_pct": 7.1, "fill_target_r": 2.0,
                                "current_r": 0.06, "return_pct": 0.39, "spy_return_pct": -4.06, "alpha_pct": 4.45, "last_close": 160.52, "last_close_date": "2026-11-06",
                                "exit_date": "2026-11-06", "exit_price": 160.52,
                                "deal_closed": {"had_position": True, "price": 160.52, "price_date": "2026-11-06", "r": 0.06, "return_pct": 0.39}},
    "ROKU_2026-11-09": {"fill_date": None, "fill_price": None, "entry_price": None, "risk_per_share": None, "fill_risk_pct": None, "fill_target_r": None, "current_r": None,
                        "return_pct": None, "last_close": None, "last_close_date": None, "exit_date": None, "exit_price": None,
                        "deal_closed": {"had_position": False, "price": None, "price_date": None, "r": None, "return_pct": None}},
}


def repair_deal_records(tracker: dict) -> list[str]:
    """10.11.2026: DEAL_CLOSED_REPAIR върху записите „приключила сделка“ — идемпотентно (rec["deal_repaired"]). Връща ключовете."""
    done = []
    for k, fix in DEAL_CLOSED_REPAIR.items():
        rec = tracker.get(k)
        if not isinstance(rec, dict) or rec.get("status") != DEAL_CLOSED or rec.get("deal_repaired"):
            continue
        dc = dict(rec.get("deal_closed") or {})
        dc.update(fix["deal_closed"])
        rec.update({x: v for x, v in fix.items() if x != "deal_closed"}, deal_closed=dc, deal_repaired="2026-11-10")
        done.append(k)
    return done


def reopen_deal_records(tickers) -> list[str]:
    """10.11.2026: записите, затворени като „приключила сделка“ само по новина (CART 09.11 — фалшиво), се връщат в предишния статус; резолюцията ги смята наново. Връща ключовете."""
    try:
        tickers = set(tickers or ())
        if not tickers:
            return []
        tracker = _load_tracker()
        done = []
        for k, rec in tracker.items():
            dc = rec.get("deal_closed") if isinstance(rec, dict) else None
            if rec.get("ticker") in tickers and rec.get("status") == DEAL_CLOSED and dc and str(dc.get("how") or "").startswith("новина:"):
                rec["status"] = dc.get("previous_status") or "open"
                for x in ("resolution_date", "exit_date", "exit_price"):
                    rec[x] = None
                rec["deal_reopened"] = {"how": dc.get("how"), "on": dt.date.today().isoformat()}
                rec.pop("deal_closed")
                done.append(k)
        if done:
            _save_tracker(tracker)
            print(f"[backtest] върнати от „приключила сделка“ (затворени само по новина): {sorted(done)}")
        return done
    except Exception as e:
        print(f"[backtest] връщането на записите не успя: {type(e).__name__}: {e}")
        return []


def close_deal_records(closed: dict[str, dict], today: dt.date | None = None, bars: dict | None = None) -> list[str]:
    """
    09.11.2026 (спешна поправка, ROKU): живите записи (чакащи / отворени) на тикъри с приключила сделка / делистване → status "deal_closed", извън статистиката (realized_r None; резултатът при
    приключването — в rec["deal_closed"]). Чакащ запис без вход — същият статус, без позиция.
    10.11.2026: вика се ПРЕДИ резолюцията (тя прескача приключилите тикъри — след делистването Yahoo връща орязана история: за ROKU само 06.11 и 09.11 без обем); вход или цена СЛЕД датата
    на приключването не са реални (бар без търговия). bars ({тикър: дневни OHLC}) — по желание: при цяла история до датата на приключването цената е затварянето на тази дата, а при
    Action / buy-stop записите — и резултатът от симулацията до нея; иначе — последното от резолюцията преди приключването. Връща ключовете. Graceful.
    """
    try:
        tracker = _load_tracker()
        repaired = repair_deal_records(tracker)
        if not closed and not repaired:
            return []
        done = []
        for k, rec in tracker.items():
            row = closed.get(rec.get("ticker")) if isinstance(rec, dict) else None
            if not row or rec.get("status") not in _RESOLVABLE_STATUSES:
                continue
            cdate = row.get("date") or (today or dt.date.today()).isoformat()
            b = (bars or {}).get(rec["ticker"])
            if b is not None and len(b):
                b = b[b.index <= pd.Timestamp(cdate)]
                start = rec.get("fill_date") or rec.get("entry_date")
                if len(b) and start and pd.Timestamp(str(start)[:10]) >= b.index[0] and b.index[-1].date().isoformat() == cdate and record_category(rec) in (CATEGORY_ACTION, CATEGORY_BUYSTOP):
                    res = trade_sim.simulate(rec, b, None)
                    for x in _V2_RESULT_KEYS:
                        rec[x] = res.get(x)
            had = rec.get("fill_price") is not None and str(rec.get("fill_date") or "") <= cdate
            if not had:
                for x in ("fill_date", "fill_price", "current_r", "return_pct"):
                    rec[x] = None
            price_ok = had and rec.get("last_close") is not None and str(rec.get("last_close_date") or "") <= cdate
            rec["deal_closed"] = {"date": row.get("date"), "how": row.get("how"), "buyer": row.get("buyer"), "had_position": had,
                                  "price": rec.get("last_close") if price_ok else None, "price_date": rec.get("last_close_date") if price_ok else None,
                                  "r": rec.get("current_r") if price_ok else None, "return_pct": rec.get("return_pct") if price_ok else None, "previous_status": rec.get("status")}
            rec.update(status=DEAL_CLOSED, resolution_date=cdate, realized_r=None, exit_date=rec["deal_closed"]["price_date"], exit_price=rec["deal_closed"]["price"])
            done.append(k)
        if done or repaired:
            _save_tracker(tracker)
            if done:
                print(f"[backtest] приключила сделка — записите излизат от книгите (извън статистиката): {sorted(done)}")
            if repaired:
                print(f"[backtest] поправени записи „приключила сделка“ (орязана история на Yahoo, 10.11): {repaired}")
        return done
    except Exception as e:
        print(f"[backtest] приключилите сделки не се приложиха към книгите: {type(e).__name__}: {e}")
        return []


def daily_bars_for(tickers) -> dict:
    """10.11.2026: дневните бари (3 месеца) за приключилите тикъри с живи записи — за цената на датата на приключването. Провал → {}."""
    try:
        ts = sorted(set(tickers or ()))
        if not ts:
            return {}
        data = yf.download(ts, period="3mo", auto_adjust=False, group_by="ticker", progress=False, threads=True)
        out = {}
        for t in ts:
            try:
                d = (data[t] if len(ts) > 1 else data)[["Open", "High", "Low", "Close"]].dropna()
                if len(d):
                    d.index = pd.DatetimeIndex(d.index).tz_localize(None) if pd.DatetimeIndex(d.index).tz is not None else d.index
                    out[t] = d
            except Exception:
                continue
        return out
    except Exception as e:
        print(f"[backtest] дневните бари за приключилите сделки не се изтеглиха: {type(e).__name__}: {e}")
        return {}


def live_closed_tickers(closed: dict) -> list[str]:
    """Тикърите с приключила сделка, които имат живи записи (за daily_bars_for)."""
    try:
        return sorted({r["ticker"] for r in _load_tracker().values() if isinstance(r, dict) and r.get("ticker") in (closed or {}) and r.get("status") in _RESOLVABLE_STATUSES})
    except Exception:
        return []


def deal_closed_block(records: list[dict]) -> list[dict]:
    """09.11.2026: записите с приключила сделка за реда под книгата. Чиста функция."""
    return [{"ticker": r.get("ticker"), "entry_date": r.get("entry_date"), "fill_date": r.get("fill_date"), "fill_price": r.get("fill_price"), **(r.get("deal_closed") or {})}
            for r in sorted(records, key=lambda x: (x.get("resolution_date") or "", x.get("ticker") or ""), reverse=True) if r.get("status") == DEAL_CLOSED]


def live_deal_tickers() -> list[str]:
    """09.11.2026: тикърите на живите записи с етикет „deal“ — проверяват се за приключване преди скрийнинга."""
    try:
        return sorted({r["ticker"] for r in _load_tracker().values() if isinstance(r, dict) and r.get("ticker") and r.get("deal") and r.get("status") in _RESOLVABLE_STATUSES})
    except Exception:
        return []


def apply_deal_labels(mergers: dict[str, dict], today: dt.date | None = None) -> int:
    """
    26.10.2026 (етап 4б, т. 1 — решение от 26.10): жив запис (чакащ / отворен) в която и да е книга на тикър — цел на висяща сделка (spinoff_watch.LAST_MERGERS) — получава етикет
    "deal" {buyer, announced, filing_date, seen}: резултатът му следва условията на сделката, не сетъпа (ROKU: buy-stop запис от 20.10, задействан на 22.10, при сделка от 21.10).
    Етикетът остава и след затварянето (статистиката се показва с и без такива записи); провал на EDGAR (празен речник) нищо не маха. Връща броя етикетирани днес. Не вдига.
    """
    try:
        if not mergers:
            return 0
        today_iso = (today or dt.date.today()).isoformat()
        tracker = _load_tracker()
        n = 0
        for rec in tracker.values():
            h = mergers.get(rec.get("ticker"))
            if h and rec.get("status") in LIVE and not rec.get("deal"):
                rec["deal"] = {"buyer": h.get("buyer"), "announced": h.get("announced"), "filing_date": h.get("filing_date"), "seen": today_iso}
                n += 1
        if n:
            _save_tracker(tracker)
            print(f"[backtest] етикет deal (цел на придобиване) върху {n} живи записа: {sorted({r['ticker'] for r in tracker.values() if (r.get('deal') or {}).get('seen') == today_iso})}")
        return n
    except Exception as e:
        print(f"[backtest] етикетите deal пропуснати: {type(e).__name__}: {e}")
        return 0


def _ingest_action_list(tracker: dict, entry_date: str, action_list: list[dict]) -> None:
    """Ingest-ва ЕДИН ден's Action списък (от snapshot файл ИЛИ директно in-memory) в tracker-а."""
    for c in action_list or []:
        ticker = c.get("ticker")
        plan = c.get("plan") or {}
        if plan.get("method") == "v2":                    # пакет 1, т.2: buy-stop запис
            if not (ticker and all(plan.get(k) is not None for k in _V2_PLAN_KEYS)):
                continue
            key = f"{ticker}_{entry_date}"
            if key in tracker or _is_continuation(tracker, ticker, entry_date):
                continue
            if _spinoff_skip(ticker, entry_date, CATEGORY_ACTION):
                continue
            tracker[key] = _new_v2_record(ticker, entry_date, plan)
            tracker[key].update(regime_rule_tag(entry_date))                     # 17.11.2026 (пакет 3): режимът е по едното правило
            if c.get("tier"):
                tracker[key]["tier"] = (c["tier"] or {}).get("tier")          # 17.11.2026 (пакет 2, т. 1): нивото пази и записът (старите — без поле)
            continue
        if methodology() == "v2":
            # стар (v1) план от архивните snapshot-и (data/YYYY-MM-DD.json се четат наново
            # при всеки run): след чистия старт НЕ влиза в Track Record-а — иначе всичките
            # ~50 исторически позиции щяха да се върнат като нови v1 записи
            continue
        entry_range = plan.get("entry_range")
        target_1 = plan.get("target_1")
        stop_loss = plan.get("stop_loss")
        if not (ticker and entry_range and len(entry_range) == 2
               and target_1 is not None and stop_loss is not None):
            continue

        key = f"{ticker}_{entry_date}"
        if key in tracker:
            continue
        if _is_continuation(tracker, ticker, entry_date):
            continue  # продължение на съществуваща позиция, не нова сделка

        tracker[key] = {
            "ticker": ticker,
            "entry_date": entry_date,
            "status": "open",
            "entry_price": round((entry_range[0] + entry_range[1]) / 2, 2),
            "target_1": target_1,
            "stop_loss": stop_loss,
            "target1_hit_date": None,
            "resolution_date": None,
            "discovered_date": None,
            "realized_r": None,
        }


def _ingest_buystop_list(tracker: dict, entry_date: str, watchlist: list[dict], regime: str | None = None) -> None:
    """
    Пакет 1б: ingest-ва Watchlist картите с buy-stop (setup.kind == "below_pivot", валиден plan_preview) като категория "buystop" —
    ЕДИН запис на (тикър, ден на брифа), със същата v2 форма като Action (плановите ключове идват от plan_preview, т.е. са същите
    стоп/цел, които картата показва). Дедупът е в рамките на категорията (_is_continuation с category): картата, която стои във
    Watchlist няколко дни с едно и също ниво, е ЕДИН запис, докато не се резолвира; след резолюция/изтекъл прозорец е нов. Записва се
    във всички режими (Cash/Defensive/Offensive) — режимът е само таг ("regime"). Карта без валиден план се пропуска (graceful).
    """
    if not config.TRACK_BUYSTOP:
        return
    if config.BUYSTOP_TRACK_FROM and entry_date < config.BUYSTOP_TRACK_FROM:    # чист старт: без ретроактивни записи (виж config.BUYSTOP_TRACK_FROM)
        return
    for c in watchlist or []:
        ticker = c.get("ticker")
        setup = c.get("setup") or {}
        plan = c.get("plan_preview") or {}
        if not (ticker and setup.get("kind") == "below_pivot" and setup.get("buy_stop")
                and plan.get("valid") and plan.get("method") == "v2"
                and all(plan.get(k) is not None for k in _V2_PLAN_KEYS)):
            continue
        key = f"{ticker}_{entry_date}_{CATEGORY_BUYSTOP}"
        if key in tracker or _is_continuation(tracker, ticker, entry_date, CATEGORY_BUYSTOP) or _spinoff_skip(ticker, entry_date, CATEGORY_BUYSTOP):
            continue
        if _earnings_skip(c, ticker, entry_date, CATEGORY_BUYSTOP):                  # 19.11.2026 (пакет 19.11, т. 5): отчет до 5 работни дни — без нов вход
            continue
        rec = _new_v2_record(ticker, entry_date, plan)
        rec.update({"category": CATEGORY_BUYSTOP, "regime": regime, "pct_from_pivot": setup.get("pct_from_pivot"), **regime_rule_tag(entry_date)})
        if c.get("tier"):
            rec["tier"] = (c["tier"] or {}).get("tier")                        # 17.11.2026 (пакет 2, т. 1): нивото на картата
        tracker[key] = rec


_QM_RESULT_KEYS = ("status", "fill_date", "fill_price", "stop_loss", "risk_per_share", "target1_hit_date", "partial_price", "partial_fraction", "trail_ma",
                   "exit_date", "exit_price", "R", "R_pess", "realized_r", "realized_r_pess", "current_r", "return_pct", "return_pct_pess", "last_close",
                   "last_close_date", "how", "r_risk", "r_floored", "r_basis")


# 19.11.2026 (пакет 19.11, т. 5): картите с отчет до config.EARNINGS_BLACKOUT_DAYS работни дни (setup_rules.earnings_gate → card["earnings_gate"]["soon"]) не правят нов вход в
# книгите от config.EARNINGS_NO_ENTRY_FROM; кои са пропуснати днес — LAST_EARNINGS_SKIPS (в брифа и в лога)
LAST_EARNINGS_SKIPS: list = []


def _earnings_skip(card: dict, ticker: str, entry_date: str, category: str) -> bool:
    g = (card or {}).get("earnings_gate") or {}
    if g.get("soon") and config.EARNINGS_NO_ENTRY_FROM and str(entry_date)[:10] >= config.EARNINGS_NO_ENTRY_FROM:
        x = {"ticker": ticker, "category": category, "date": str(entry_date)[:10], "earnings": g.get("date")}
        if x not in LAST_EARNINGS_SKIPS:
            LAST_EARNINGS_SKIPS.append(x)
            print(f"[backtest] {ticker}: отчет на {g.get('date')} — без нов вход в {category} ({entry_date})")
        return True
    return False


def _ingest_qm_list(tracker: dict, entry_date: str, cards: list[dict], regime: str | None = None, nasdaq: dict | None = None) -> None:
    """
    Qullamaggie: ингестира карти на breakout кандидатите (показаните, най-много 8) като НЕЗАВИСИМА книга "qm_breakout" — ЕДИН запис на (тикър, ден на брифа), дедуп в рамките на
    категорията (_is_continuation), записва се във всички режими с таг. Вход на нивото на пробива (buy_stop = нивото), валиден ЕДНА сесия; стопът = Low на входния ден и изходът се
    определят при резолюцията от дневните барове (trade_sim.simulate_qm). Не е позиция и не е препоръка — четците на позиции я игнорират. TRACK_QM=0 я изключва.
    03.11.2026 (разходката, т. 11, 2): nasdaq — QQQ спрямо SMA10 / SMA20 в деня на картата (qm_breakout.nasdaq_trend; неговото правило) — в записа, само информация.
    """
    if not config.TRACK_QM:
        return
    if config.QM_TRACK_FROM and entry_date < config.QM_TRACK_FROM:             # чист старт: без ретроактивни записи (виж config.QM_TRACK_FROM)
        return
    for c in cards or []:
        ticker = c.get("ticker")
        if not (ticker and isinstance(c.get("trigger"), (int, float)) and isinstance(c.get("adr"), (int, float)) and c["trigger"] > 0 and c["adr"] > 0):
            continue
        key = f"{ticker}_{entry_date}_qm"
        if key in tracker:
            continue
        if _earnings_skip(c, ticker, entry_date, CATEGORY_QM):                       # 19.11.2026 (т. 5): отчет до 5 работни дни — нито нов запис, нито нов ден в прозореца
            continue
        if config.QM_ONE_RECORD_FROM and entry_date >= config.QM_ONE_RECORD_FROM:   # 19.11.2026 (пакет 19.11, т. 6): един запис, докато прозорецът е отворен
            if qm_window_owner(tracker, ticker, entry_date):
                continue                                                     # денят вече е в прозореца на запис (повторно четене на snapshot)
            prev = qm_open_window(tracker, ticker, entry_date)
            if prev:
                _qm_extend(prev, entry_date, c)
                continue
        if _is_continuation(tracker, ticker, entry_date, CATEGORY_QM) or _spinoff_skip(ticker, entry_date, CATEGORY_QM):
            continue
        rec = {"method": "v2", "category": CATEGORY_QM, "ticker": ticker, "entry_date": entry_date, "status": "pending", "regime": regime, **regime_rule_tag(entry_date),
               **({"entry_rule": QM_ENTRY_RULE} if entry_date >= config.QM_FIRST_BAR_RULE_FROM else {}),       # 17.11.2026 (пакет 2, т. 3)
               "nasdaq": dict(nasdaq) if nasdaq else None,
               "buy_stop": round(float(c["trigger"]), 4), "adr": round(float(c["adr"]), 2), "signal_price": c.get("close"), "entry_price": c.get("close"),
               "signal_date": c.get("signal_date"), "expected_stop": c.get("expected_stop"), "max_stop": c.get("max_stop"), "base_days": c.get("base_days"),
               "runup_pct": c.get("runup_pct"), "tight": c.get("tight"), "window_sessions": config.QM_ENTRY_WINDOW_SESSIONS,
               "valid_through": setup_rules.valid_through(entry_date, config.QM_ENTRY_WINDOW_SESSIONS),
               "resolution_date": None, "discovered_date": None, "spy_return_pct": None, "alpha_pct": None}
        rec.update({k: None for k in _QM_RESULT_KEYS if k != "status"})
        if config.QM_ONE_RECORD_FROM and entry_date >= config.QM_ONE_RECORD_FROM:
            rec["window_days"] = [{"date": entry_date, "buy_stop": rec["buy_stop"]}]
        tracker[key] = rec


# ══════════════════════════════════════════════════════════════════════════
# 19.11.2026 (пакет 19.11, т. 6): книгата на Kullamägi — ЕДИН запис на тикър, докато прозорецът му е отворен. До 19.11 всеки ден с карта правеше нов запис (входът е валиден една
# сесия): CORT 5 поредни дни (08–14.10), IDXX / J / R по 3, GKOS / A по 2 … — 13 излишни записа в 42. Сега, ако предишната сесия има запис за тикъра без вход (not_triggered /
# skipped_* / invalid_risk / pending), новият ден се добавя към неговия прозорец (window_days: ден → ниво; buy_stop = последното ниво) и записът се резолвира наново ден по ден
# (_resolve_qm_window): първият ден с вход дава резултата; без вход до края — not_triggered. Старите дубликати се отбелязват (duplicate_of), не се трият; извън статистиката.
# ══════════════════════════════════════════════════════════════════════════
QM_NO_FILL = ("not_triggered", "pending", "skipped_extended", "skipped_adr", "invalid_risk")


def qm_fill_level(rec: dict) -> dict:
    """
    10.12.2026 (пакет 10.12, В10): нивото на ДЕНЯ НА ВХОДА и първият 5-мин. бар. LUV: прозорец 02–04.12, нивото $47.59 → $47.59 → $47.29; входът на 04.12 — $47.37 (пробив
    в първия бар → вход над върха му, правилото от 18.11). Таблицата показваше „Ниво $47.59 · Вход $47.37“ — първото ниво на записа (buy_stop), не това на деня на входа.
    → {"fill_level", "first_bar_high"} (None без вход / без запис за деня). Чиста функция.
    """
    fd = rec.get("fill_date")
    wd = next((d for d in qm_window_days(rec) if d.get("date") == fd), None) if fd else None
    intr = (wd or {}).get("intraday") if isinstance((wd or {}).get("intraday"), dict) else (rec.get("intraday") if isinstance(rec.get("intraday"), dict) else {})
    fb = intr.get("first_bar_high") if (intr or {}).get("rule") == "first_bar_wait" else None
    return {"fill_level": (wd or {}).get("buy_stop") if wd else (rec.get("buy_stop") if fd else None), "first_bar_high": fb}


def qm_window_days(rec: dict) -> list[dict]:
    """Дните на прозореца на записа [{date, buy_stop}] — стар запис без поле → само денят на записа."""
    return list(rec.get("window_days") or [{"date": rec.get("entry_date"), "buy_stop": rec.get("buy_stop")}])


def qm_window_owner(tracker: dict, ticker: str, day: str) -> str | None:
    """Ключът на QM записа на тикъра, чийто прозорец съдържа деня; иначе None."""
    for k, r in tracker.items():
        if isinstance(r, dict) and r.get("category") == CATEGORY_QM and r.get("ticker") == ticker and any(d.get("date") == day for d in qm_window_days(r)):
            return k
    return None


def qm_open_window(tracker: dict, ticker: str, day: str) -> dict | None:
    """Записът на тикъра, чийто прозорец завършва в предишната NYSE сесия преди `day`, без вход и без отбелязан дубликат / ръчен преглед; иначе None."""
    from src import sessions
    prev = sessions.prev_session(dt.date.fromisoformat(day)).isoformat()
    for r in tracker.values():
        if (isinstance(r, dict) and r.get("category") == CATEGORY_QM and r.get("ticker") == ticker and not r.get("fill_date") and r.get("status") in QM_NO_FILL
                and not r.get("duplicate_of") and not r.get("needs_manual_review") and qm_window_days(r)[-1].get("date") == prev):
            return r
    return None


def _qm_extend(rec: dict, day: str, card: dict) -> None:
    """Новият ден в прозореца: нивото от картата, валиден до деня, резултатът — наново при резолюцията. Мутира rec."""
    days = qm_window_days(rec)
    days.append({"date": day, "buy_stop": round(float(card["trigger"]), 4)})
    rec["window_days"] = days
    # 20.11.2026 (пакет 20.11, т. 4): записът пази ПЪРВОНАЧАЛНОТО ниво (buy_stop); днешното — buy_stop_today, дневните — в window_days (по тях е резолюцията ден по ден)
    rec.update(buy_stop=days[0]["buy_stop"], buy_stop_today=days[-1]["buy_stop"], valid_through=day, window_sessions=len(days), status="pending", resolution_date=None,
               adr=round(float(card["adr"]), 2), expected_stop=card.get("expected_stop"), max_stop=card.get("max_stop"), signal_price=card.get("close"))
    rec.update({k: None for k in _QM_RESULT_KEYS if k != "status"})


def mark_qm_duplicates(tracker: dict, today: str | None = None) -> int:
    """
    Старите дубликати (записи отпреди config.QM_ONE_RECORD_FROM): поредни NYSE сесии с карта за един тикър, без вход в предишния ден — една поредица. Каноничният запис — първият
    с вход, иначе последният (живият продължава прозореца); другите → rec["duplicate_of"] = ключът му и „duplicate_marked“. Идемпотентно; не трие. → колко са отбелязани сега.
    """
    from src import sessions
    by: dict = {}
    for k, r in tracker.items():
        if (isinstance(r, dict) and r.get("category") == CATEGORY_QM and r.get("ticker") and r.get("entry_date")
                and (not config.QM_ONE_RECORD_FROM or r["entry_date"] < config.QM_ONE_RECORD_FROM)):
            by.setdefault(r["ticker"], []).append((r["entry_date"], k, r))
    n = 0
    for t, xs in by.items():
        xs.sort()
        series, cur = [], [xs[0]]
        for prev, nxt in zip(xs, xs[1:]):
            consecutive = sessions.next_session(dt.date.fromisoformat(prev[0])).isoformat() == nxt[0]
            if consecutive and not prev[2].get("fill_date"):
                cur.append(nxt)
            else:
                series.append(cur); cur = [nxt]
        series.append(cur)
        for sr in series:
            if len(sr) < 2:
                continue
            canon = next((x for x in sr if x[2].get("fill_date")), sr[-1])
            for d, k, r in sr:
                if k != canon[1] and r.get("duplicate_of") != canon[1]:
                    r["duplicate_of"] = canon[1]
                    r.setdefault("duplicate_marked", today)
                    n += 1
    return n


# 04.11.2026 (прегледът): записите със задна дата в qm_breakout остават, с етикет. Роденият преди самия етикет (04.11, SN от картата на 12.10) — тук; следващите получават полето при записа.
QM_BACKDATED_KNOWN = {"SN_2026-10-12_qm": "2026-11-04"}


def _stamp_backdated(tracker: dict, keys_before: set, today_date: str | None) -> None:
    """
    04.11.2026 (прегледът): нов запис в qm_breakout от стар snapshot (entry_date < днес), защото 5-минутните бари скъсиха предишния запис на тикъра (r_basis "5m", изход преди тази дата) —
    rec["backdated"] = {"created": днес}; страницата показва „записан със задна дата (след поправка ДД.ММ)“. Записът остава и влиза в статистиката. Без тази причина (пропуснат run) — без етикет.
    """
    if not today_date:
        return
    for k in set(tracker) - keys_before:
        rec = tracker[k]
        if not isinstance(rec, dict) or rec.get("category") != CATEGORY_QM or str(rec.get("entry_date"))[:10] >= str(today_date)[:10]:
            continue
        if any(isinstance(r, dict) and r.get("category") == CATEGORY_QM and r.get("ticker") == rec.get("ticker") and r.get("r_basis") == "5m"
               and r.get("exit_date") and r["exit_date"] < rec["entry_date"] for r in tracker.values()):
            rec["backdated"] = {"created": str(today_date)[:10]}
            print(f"[backtest] qm_breakout {rec.get('ticker')} {rec.get('entry_date')}: записан със задна дата — 5-минутните бари скъсиха предишния запис на тикъра")


_GW_RESULT_KEYS = tuple(k for k in trade_sim._blank_gw() if k != "resolution_date")      # полетата, които резолюцията презаписва на всеки run (resolution_date се слага отделно)


def _gw_book_open(category: str, entry_date: str) -> bool:
    """
    21.10.2026: записва ли книгата сигнал с дата на брифа entry_date. "GLB по Уиш" (glb_wish_high) — от GLB_WISH_HIGH_TRACK_FROM (празно → не записва); close книгата (glb_wish) —
    от GLB_WISH_TRACK_FROM до деня преди GLB_WISH_HIGH_TRACK_FROM (после е архив: нови записи няма, отворените се затварят по правилото си).
    """
    start_high = config.GLB_WISH_HIGH_TRACK_FROM if config.TRACK_GLB_WISH_HIGH else ""
    if category == CATEGORY_GLB_WISH_HIGH:
        return bool(start_high) and entry_date >= start_high
    if not config.TRACK_GLB_WISH or (config.GLB_WISH_TRACK_FROM and entry_date < config.GLB_WISH_TRACK_FROM):
        return False
    return not (start_high and entry_date >= start_high)


def _ingest_glb_wish_list(tracker: dict, entry_date: str, signals: list[dict], regime: str | None = None, category: str = CATEGORY_GLB_WISH) -> None:
    """
    GLB по Уиш: ингестира СВЕЖИТЕ пробиви на последния цял бар (glb_screener.wish_signal) като НЕЗАВИСИМА книга "glb_wish" — ЕДИН запис на (тикър, ден на брифа), дедуп в рамките на категорията
    (_is_continuation: докато предишната позиция е жива, нов запис за същия тикър не се прави). Записва се във всички режими с таг. Линията е замразена в записа; входът/изходът се определят
    при резолюцията от дневните барове (trade_sim.simulate_glb_wish). Не е позиция и не е препоръка — четците на позиции я игнорират. TRACK_GLB_WISH=0 я изключва; GLB_WISH_TRACK_FROM е чистият старт.
    """
    if not _gw_book_open(category, entry_date):                                   # чист старт / архив (виж _gw_book_open и config.GLB_WISH_HIGH_TRACK_FROM)
        return
    suffix = "_gwh" if category == CATEGORY_GLB_WISH_HIGH else "_gw"
    for c in signals or []:
        ticker = c.get("ticker")
        num = lambda k: isinstance(c.get(k), (int, float)) and not isinstance(c.get(k), bool) and c[k] > 0
        if not (ticker and c.get("signal_date") and num("line") and num("close") and c["close"] > c["line"]):
            continue
        ed = c.get("catchup_entry_date") or entry_date                            # 17.12.2026 (А6): пробив на пропусната сесия — входът е на следващата сесия след него
        key = f"{ticker}_{ed}{suffix}"
        if key in tracker or _is_continuation(tracker, ticker, ed, category) or _spinoff_skip(ticker, ed, category):
            continue
        if same_signal_record(tracker, ticker, c["signal_date"], category):          # 17.12.2026 (пакет 17.12, А6): застоял ден повтаря вчерашния сигнал — не е нов пробив
            continue
        if _earnings_skip(c, ticker, ed, category):                          # 19.11.2026 (пакет 19.11, т. 5): отчет до 5 работни дни — без нов вход
            continue
        rec = {"method": "v2", "category": category, "ticker": ticker, "entry_date": ed, "signal_date": c["signal_date"], "status": "pending", "regime": regime, **regime_rule_tag(ed),
               "glb_type": c.get("glb_type"), "line": round(float(c["line"]), 4), "signal_close": round(float(c["close"]), 4), "prior_high_month": c.get("prior_high_month"),
               "months_unpenetrated": c.get("months_unpenetrated"), "band_hold_pct": c.get("band_hold_pct"), "resolution_date": None, "discovered_date": None,
               "spy_return_pct": None, "spy_return_pct_exec": None, "alpha_pct": None, "alpha_pct_exec": None}
        if c.get("breakout_volume_ratio") is not None:                            # 03.11.2026 (т. 15, 5): обемът на пробива; без него (стар snapshot) — попълва се от резолюцията
            rec["breakout_volume_ratio"] = c["breakout_volume_ratio"]
        rec.update({k: None for k in _GW_RESULT_KEYS if k != "status"})
        if c.get("catchup_entry_date"):
            rec["catchup"] = {"recorded": entry_date, "note": f"пробив на {c['signal_date'][8:10]}.{c['signal_date'][5:7]} — бар, който брифът от {ed[8:10]}.{ed[5:7]} нямаше (наваксан)"}
        tracker[key] = rec


def same_signal_record(tracker: dict, ticker: str, signal_date: str, category: str) -> str | None:
    """
    17.12.2026 (пакет 17.12, А6): ключът на вече записан запис за СЪЩИЯ сигнал (тикър, книга, ден на сигнала) или None. На 16.12 (застоял бар — последният 14.12) брифът
    повтори пробива на YUM от 14.12; в пускането на 17.12 записът от 15.12 вече беше затворен (line_exit 15.12) и снимката от 16.12 стана „YUM · 14.12 · № 2 (първият 14.12) ·
    чака първата цена“ — брои се в заглавието и в „повторни“. Чиста функция.
    """
    sd = str(signal_date or "")[:10]
    for k, rec in tracker.items():
        if isinstance(rec, dict) and rec.get("ticker") == ticker and record_category(rec) == category and str(rec.get("signal_date") or "")[:10] == sd and sd:
            return k
    return None


def drop_same_signal_phantoms(tracker: dict) -> list[str]:
    """
    17.12.2026 (пакет 17.12, А6): маха записите в книгите по Уиш, които повтарят по-ранен запис със СЪЩИЯ сигнал (тикър, книга, ден на сигнала) — фантомите от застоял ден
    (YUM_2026-12-16_gwh). Остава най-ранният. 19.12.2026 (пакет 19.12, А1): и когато фантомът вече има цена — до тогава се махаше само чакащ без цена, а ранната резолюция
    (resolve_positions_only) минава ПРЕДИ ingest-а и на 18.12 го затвори с числата на оригинала (170.50 → 168.40), та защитата го подмина. Един пробив е един запис; вторият
    няма собствени числа. Махнатото се вижда в оригинала: rec["phantom_removed"]. → махнатите ключове. Мени tracker на място.
    """
    out = []
    groups: dict = {}
    for k, rec in tracker.items():
        if isinstance(rec, dict) and record_category(rec) in GW_CATEGORIES and rec.get("signal_date"):
            groups.setdefault((record_category(rec), rec.get("ticker"), str(rec["signal_date"])[:10]), []).append(k)
    for keys in groups.values():
        if len(keys) < 2:
            continue
        keys.sort(key=lambda k: (tracker[k].get("entry_date") or "", k))
        for k in keys[1:]:
            r = tracker[k]
            tracker[keys[0]].setdefault("phantom_removed", []).append({"key": k, "status": r.get("status"), "entry_date": r.get("entry_date")})
            out.append(k)
            del tracker[k]
            print(f"[backtest] махнат фантом: {k} ({r.get('status')}) — същият сигнал ({r.get('signal_date')}) като {keys[0]} (застоял ден)")
    return out


def duplicate_signals(tracker: dict | None = None) -> list[str]:
    """
    19.12.2026 (пакет 19.12, А1): предпазителят след записа — два записа за един и същи пробив (тикър, книга, ден на сигнала) в книгите по Уиш или два входа на един тикър в един и
    същи ден в коя да е книга (без отбелязаните duplicate_of). → ["YUM 14.12 (GLB по Уиш) ×2", …]; празно — наред. Здравната проверка го показва като банер. Чиста функция.
    """
    tr = _load_tracker() if tracker is None else tracker
    seen: dict = {}
    for k, r in tr.items():
        if not isinstance(r, dict) or r.get("duplicate_of"):
            continue
        cat = record_category(r)
        if cat in GW_CATEGORIES and r.get("signal_date"):
            seen.setdefault((cat, r.get("ticker"), str(r["signal_date"])[:10], "сигнал"), []).append(k)
        elif r.get("fill_date"):
            seen.setdefault((cat, r.get("ticker"), str(r["fill_date"])[:10], "вход"), []).append(k)
    return [f"{t} {d[8:10]}.{d[5:7]} ({cat}, {what}) ×{len(ks)}" for (cat, t, d, what), ks in sorted(seen.items(), key=lambda x: str(x[0])) if len(ks) > 1]


def awaiting_data(r: dict, today_iso: str | None = None) -> bool:
    """
    17.12.2026 (пакет 17.12, А6): запис по Уиш с вход след последния наличен бар — „вход ДД.ММ — чака данни“, извън броя на отворените и статистиката. На 16.12 (застоял бар)
    YUM с вход 15.12 беше „отворен“ без цена на входа (бар за 15.12 нямаше). Входът ДНЕС (по отварянето след брифа) — не: това е обичайното „чака първата цена“. Чиста функция.
    """
    if record_category(r) not in GW_CATEGORIES:
        return False
    if today_iso is None:                                                       # обобщението — белегът от резолюцията (денят на пускането е известен там)
        return bool(r.get("awaiting_data"))
    return (str(r.get("entry_date") or "")[:10] < today_iso and r.get("status") == "open" and r.get("fill_exec_price") is None and bool(r.get("entry_date"))
            and bool(r.get("last_close_date")) and str(r["last_close_date"])[:10] < str(r["entry_date"])[:10])      # без последна цена (стар запис) — не


def entry_hy_oas(thermo: dict | None) -> dict | None:
    """
    03.11.2026 (прегледът на 02.11, т. 5): HY OAS в деня на входа — от информативната плочка на термометъра („HY / IG OAS“, thermometer._credit_oas_indicator) →
    {value, as_of, chg_bp, percentile, chg_pct}; скрита / липсва (стар бриф) → None. Чиста функция.
    """
    ind = next((i for i in (thermo or {}).get("indicators") or [] if str(i.get("name", "")).startswith("HY / IG OAS")), None)
    hy = (ind or {}).get("hy") or {}
    if not ind or ind.get("hide") or hy.get("value") is None:
        return None
    return {k: hy.get(k) for k in ("value", "as_of", "chg_bp", "percentile", "chg_pct")}                    # 03.11.2026 (т. 8): + перцентилът на 20-дневната промяна


def _stamp_entry_context(tracker: dict, keys_before: set, regime: str | None, hy_oas: dict | None) -> None:
    """
    03.11.2026 (т. 5): новите записи (ключ, който го нямаше преди ingest-а) получават режима в деня на входа, ако книгата не го е сложила сама (Action — до 03.11 без него), и HY OAS
    в деня на входа (за всички книги; None — нямаше плочка). Не пипа записите отпреди.
    """
    for k in set(tracker) - keys_before:
        rec = tracker[k]
        if isinstance(rec, dict):
            if rec.get("regime") is None and regime:
                rec["regime"] = regime
            rec.setdefault("hy_oas", dict(hy_oas) if hy_oas else None)


LAST_DAY_REGIME: dict[str, str] = {}                             # 10.12.2026 (А3): дата → режимът по сутрешния бриф (от последния ingest)
LAST_DAY_EVENTS: dict[str, list] = {}                            # 10.12.2026 (Б3): дата → събитията (FOMC / CPI / NFP / PPI) по календара на брифовете


def calendar_events(day: dict | None) -> list[str]:
    """
    10.12.2026 (пакет 10.12, Б3): събитията от календара на седмицата за един ден (week_calendar.days[*]) — "FOMC" (решението: Nasdaq „Interest Rate Decision“ или графикът на Fed),
    "CPI", "PPI" (econ_calendar.key_kind), "NFP" (Nonfarm Payrolls). Чиста функция.
    """
    from src import econ_calendar
    ev = set()
    for r in (day or {}).get("econ") or []:
        k = econ_calendar.key_kind(str(r.get("event") or ""))
        if k in ("CPI", "PPI"):
            ev.add(k)
        if str(r.get("event") or "") == "Nonfarm Payrolls":
            ev.add("NFP")
    for r in (day or {}).get("fed") or []:
        if r.get("kind") == "decision" or "Interest Rate Decision" in str(r.get("event") or ""):
            ev.add("FOMC")
    return sorted(ev)


def event_day(date: str | None, day_events: dict | None) -> dict | None:
    """
    10.12.2026 (Б3): {"events": [...], "calendar": bool} за деня — по календара на брифовете (day_events) + решенията на FOMC по config.FOMC_MEETINGS (известни и без календар).
    "calendar": False — календарът за деня липсва (преди 16.11) и CPI / NFP / PPI не са проверени. Без дата → None. Чиста функция.
    """
    d = str(date or "")[:10]
    if not d:
        return None
    fomc = {str(b)[:10] for _, b in getattr(config, "FOMC_MEETINGS", [])}
    known = d in (day_events or {})
    ev = set((day_events or {}).get(d) or [])
    if d in fomc:
        ev.add("FOMC")
    return {"events": sorted(ev), "calendar": known}


def stamp_event_days(tracker: dict, day_events: dict | None) -> int:
    """
    10.12.2026 (пакет 10.12, Б3): "event_day" (денят на записа — картата) и "fill_event_day" (денят на входа) — само данни, не се показват на картите. Идемпотентно: веднъж записано
    с календар не се пипа; без календар (calendar False) — допълва се, ако календарът се появи. → броят записани / допълнени полета.
    """
    n = 0
    for rec in (tracker or {}).values():
        if not (isinstance(rec, dict) and rec.get("method") == "v2"):
            continue
        for field, date in (("event_day", rec.get("entry_date")), ("fill_event_day", rec.get("fill_date"))):
            cur = rec.get(field)
            if not date or (isinstance(cur, dict) and cur.get("calendar")):
                continue
            new = event_day(date, day_events)
            if new and new != cur:
                rec[field] = new
                n += 1
    return n


def stamp_fill_regime(tracker: dict, day_regime: dict | None) -> int:
    """
    10.12.2026 (пакет 10.12, А3): "fill_regime" — режимът в деня на ВХОДА (fill_date) по сутрешния бриф на този ден; "regime" остава режимът в деня на записа (картата).
    LIVN (qm_breakout): картата 23–24.11 при Cash, входът 30.11 при Defensive — колоната показваше „Cash“; GKOS: картата 20.11 при Defensive, входът 23.11 при Cash.
    Към 10.12 — 20 от 108 записа с вход са с различен режим при входа. Книгите записват във всички режими (пакет 1б — режимът е таг); статистиката по режим — както досега,
    по деня на записа. Идемпотентно (не презаписва); без бриф за деня на входа → без поле. → броят нови. Чиста спрямо входа.
    """
    n = 0
    for rec in (tracker or {}).values():
        if isinstance(rec, dict) and rec.get("method") == "v2" and rec.get("fill_date") and "fill_regime" not in rec:
            reg = (day_regime or {}).get(str(rec["fill_date"])[:10])
            if reg:
                rec["fill_regime"] = reg
                n += 1
    return n


def _ingest_new_positions(tracker: dict, today_action: list[dict] | None = None,
                          today_date: str | None = None, today_watchlist: list[dict] | None = None,
                          today_regime: str | None = None, today_qm: list[dict] | None = None,
                          today_glb_wish: list[dict] | None = None, today_glb_wish_high: list[dict] | None = None, today_context: dict | None = None) -> None:
    ctx = today_context or {}                                     # 03.11.2026: състоянието на пазара в деня на картата — "nasdaq" (QM), "hy_oas" (всички книги)
    day_regime: dict[str, str] = {}                               # 03.11.2026 (т. 5): режимът по брифа на деня — за записите без него (Action до 03.11)
    day_events: dict[str, list] = {}                              # 10.12.2026 (Б3): събитията по календара на брифовете
    day_oas: dict[str, dict | None] = {}                          # 19.12.2026 (пакет 19.12, А1): HY OAS по брифа на деня — за наваксания запис
    for path in _snapshot_files():
        try:
            snap = json.loads(path.read_text(encoding="utf-8"))
        except Exception as e:
            print(f"[backtest] snapshot {path.name} нечетим, пропускам: {e}")
            continue
        entry_date = snap.get("date") or path.stem
        if (snap.get("thermometer") or {}).get("regime"):
            day_regime[str(entry_date)[:10]] = snap["thermometer"]["regime"]
            day_oas[str(entry_date)[:10]] = entry_hy_oas(snap["thermometer"])
        for _d in (snap.get("week_calendar") or {}).get("days") or []:          # 10.12.2026 (Б3): по-новият бриф презаписва (файловете — по дата)
            if isinstance(_d, dict) and _d.get("date") and not _d.get("closed"):
                day_events[str(_d["date"])[:10]] = calendar_events(_d)
        if today_date and str(entry_date)[:10] == str(today_date)[:10]:
            continue                # 19.10.2026 (С2): днешният snapshot е от ПО-РАННИЯ run в същия ден (22.06: 5 run-а, всеки с различни Action) — днешните карти са in-memory по-долу
        keys_before = set(tracker)                                    # 03.11.2026 (т. 5): режимът и HY OAS в деня на входа — от snapshot-а на деня
        _ingest_action_list(tracker, entry_date, snap.get("action", []))
        # пакет 1б: Watchlist картите със заснет plan_preview (по-старите snapshot-и нямат такъв → не влизат); чисто временно правило —
        # същият резултат без значение кога се оценява (резолюцията е функция на плана и баровете), както при Action
        _ingest_buystop_list(tracker, entry_date, snap.get("watchlist", []), (snap.get("thermometer") or {}).get("regime"))
        _ingest_qm_list(tracker, entry_date, snap.get("qm_breakout") or [], (snap.get("thermometer") or {}).get("regime"), snap.get("qm_market"))     # Qullamaggie: само snapshot-и с qm_breakout (нов код)
        _ingest_glb_wish_list(tracker, entry_date, snap.get("glb_wish") or [], (snap.get("thermometer") or {}).get("regime"))   # GLB по Уиш: само snapshot-и с glb_wish (нов код)
        _ingest_glb_wish_list(tracker, entry_date, snap.get("glb_wish_high") or [], (snap.get("thermometer") or {}).get("regime"), CATEGORY_GLB_WISH_HIGH)   # 21.10: книгата по неговата линия
        _stamp_entry_context(tracker, keys_before, (snap.get("thermometer") or {}).get("regime"), entry_hy_oas(snap.get("thermometer")))
        _stamp_backdated(tracker, keys_before, today_date)                 # 04.11.2026 (прегледът): запис със задна дата след поправка с 5-минутни бари

    # FIX 2026-08-01 (ден+1 overlap бъг — FITB/JPM/HWM): main.py вика
    # apply_hard_rules() (→ _live_positions() → чете tracker-а) ПРЕДИ
    # update_backtest_tracker() в СЪЩИЯ run, а файловият ingest по-горе не вижда
    # днешния snapshot — той се пише СЛЕД тази функция, по-късно в същия run.
    # Резултат: тикър, избран за Action днес, оставаше невидим за
    # _live_positions() цял допълнителен run (утрешния), позволявайки дублиран
    # Action избор точно "ден+1" (виж FIXES файла за трите потвърдени случая).
    # Директно ingest-ване на днешния in-memory action списък тук елиминира
    # закъснението — утрешният run вече ще завари тикъра в tracker-а.
    keys_before = set(tracker)
    if today_action and today_date:
        _ingest_action_list(tracker, today_date, today_action)
    if today_watchlist and today_date:
        _ingest_buystop_list(tracker, today_date, today_watchlist, today_regime)
    if today_qm and today_date:
        _ingest_qm_list(tracker, today_date, today_qm, today_regime, ctx.get("nasdaq"))
    if today_glb_wish and today_date:
        _ingest_glb_wish_list(tracker, today_date, today_glb_wish, today_regime)
    if today_glb_wish_high and today_date:
        _ingest_glb_wish_list(tracker, today_date, today_glb_wish_high, today_regime, CATEGORY_GLB_WISH_HIGH)
    drop_same_signal_phantoms(tracker)                                  # 17.12.2026 (пакет 17.12, А6): повторен сигнал от застоял ден — вън
    for k in set(tracker) - keys_before:                          # 19.12.2026 (пакет 19.12, А1): наваксаният — режимът и HY OAS от брифа в деня на ВХОДА, не от днешния
        rec = tracker[k]
        ed = str((rec or {}).get("entry_date") or "")[:10]
        if isinstance(rec, dict) and rec.get("catchup") and ed in day_regime:
            rec["regime"] = day_regime[ed]
            rec["hy_oas"] = dict(day_oas[ed]) if day_oas.get(ed) else None
    _stamp_entry_context(tracker, keys_before, today_regime, ctx.get("hy_oas"))       # 03.11.2026 (т. 5): режимът (и за Action) и HY OAS в деня на входа
    for k, day in QM_BACKDATED_KNOWN.items():                     # 04.11.2026 (прегледът): роденият преди самия етикет
        if isinstance(tracker.get(k), dict) and "backdated" not in tracker[k]:
            tracker[k]["backdated"] = {"created": day}
    for rec in tracker.values():                                  # 03.11.2026 (т. 5): записите отпреди без режим — от брифа на деня на записа (идемпотентно)
        if isinstance(rec, dict) and rec.get("method") == "v2" and rec.get("regime") is None and day_regime.get(str(rec.get("entry_date"))[:10]):
            rec["regime"], rec["regime_source"] = day_regime[str(rec["entry_date"])[:10]], "брифът на деня (попълнено 03.11.2026)"
            print(f"[backtest] {rec.get('ticker')} {rec.get('entry_date')} ({record_category(rec)}): режимът в деня на записа — {rec['regime']} (от брифа на деня)")
    LAST_DAY_REGIME.clear()                                       # 10.12.2026 (пакет 10.12, А3): за режима при входа (stamp_fill_regime) — след резолюцията
    LAST_DAY_REGIME.update(day_regime)
    LAST_DAY_EVENTS.clear()                                       # 10.12.2026 (Б3)
    LAST_DAY_EVENTS.update(day_events)
    if today_date and today_regime:
        LAST_DAY_REGIME[str(today_date)[:10]] = today_regime


# ──────────────────────────────────────────────────────────────────────────
# Стъпка 2: резолюция на живите позиции (batch price fetch, двуфазово)
# ──────────────────────────────────────────────────────────────────────────
def _resolve_position(rec: dict, h: "pd.Series", l: "pd.Series", c: "pd.Series",
                      today: dt.date) -> None:
    """
    Мутира rec на място. Фаза 1 → евентуален преход във Фаза 2 в СЪЩИЯ проход.

    FIX 2026-08-02 (точки 6/7/10 — общ корен): `resolution_date` е историческата
    дата по цените (кога РЕАЛНО е ударен stop/target), но `_ingest_new_positions`
    може да ingest-не позиция със СЕДМИЦИ закъснение — ако друга жива позиция за
    същия тикър я е блокирала (_is_continuation), тя стои неingest-ната, докато
    по-старата не резолвира. Веднъж отблокирана, тя може да резолвира В СЪЩИЯ run,
    с resolution_date дълбоко назад, без никога да се е показвала "open" в бриф.
    Потвърдено на CAT_2026-06-19: entry 19.06, resolved (по цени) 17.07, но
    реално ingest-ната и резолвирана едва на 21.07 run-а — total_resolved скочи
    незабелязано, а "Резолюции тази седмица" (keyed по resolution_date) не я
    показа, защото 17.07 е в предишна ISO седмица спрямо 21.07. `discovered_date`
    записва КОГА pipeline-ът реално я е засякъл (= "today" на този run) —
    отделно от resolution_date, за да "Резолюции тази седмица" да отразява
    реално откритото тази седмица, не историческата дата на пазарното събитие.

    ВАЖНО за горния пример (добавено 2026-09-18): CAT_2026-06-19 всъщност НЕ е
    трябвало да бъде ingest-ната изобщо — 19.06 попада в живота на
    CAT_2026-06-18 [18.06 .. 17.07], т.е. е продължение на същата позиция, не
    отделна сделка. През 08/2026 това беше диагностицирано само като timing/
    reporting проблем (оттам `discovered_date`), а въпросът дали записът е
    валиден не беше зададен; фантомът остана в статистиката като реална -1.0R
    загуба. _is_continuation() вече го блокира — виж нейния docstring.
    `discovered_date` остава нужен: ЛЕГИТИМЕН нов вход (след като предходната
    позиция реално е приключила) все още може да се ingest-не със закъснение.
    """
    if rec["status"] == "open":
        entry_dt = pd.Timestamp(rec["entry_date"])
        h1, l1 = h[h.index > entry_dt], l[l.index > entry_dt]

        hit_target1 = False
        for day in h1.index:
            if day not in l1.index:
                continue
            if bool(l1.loc[day] <= rec["stop_loss"]):   # gap ден — stop печели консервативно
                rec["status"] = "stopped"
                rec["resolution_date"] = day.date().isoformat()
                rec["discovered_date"] = today.isoformat()
                rec["realized_r"] = -1.0
                return
            if bool(h1.loc[day] >= rec["target_1"]):
                rec["status"] = "trailing"
                rec["target1_hit_date"] = day.date().isoformat()
                hit_target1 = True
                break

        if not hit_target1:
            entry_cutoff = entry_dt.date() + dt.timedelta(weeks=config.BACKTEST_MAX_HOLD_WEEKS)
            if today >= entry_cutoff:
                rec["status"] = "expired"
                rec["resolution_date"] = entry_cutoff.isoformat()
                rec["discovered_date"] = today.isoformat()
                rec["realized_r"] = None
            return

    if rec["status"] == "trailing":
        entry_price = rec["entry_price"]
        original_stop = rec["stop_loss"]
        target1_dt = pd.Timestamp(rec["target1_hit_date"])
        dma10 = c.rolling(10).mean()
        after = c[c.index > target1_dt]

        for day in after.index:
            avg = dma10.loc[day] if day in dma10.index else float("nan")
            if avg != avg:            # NaN guard без нужда от отделен math/numpy импорт
                continue
            close_val = float(c.loc[day])
            if close_val < avg:
                rec["status"] = "trailing_stop_exit"
                rec["resolution_date"] = day.date().isoformat()
                rec["discovered_date"] = today.isoformat()
                rec["realized_r"] = round((close_val - entry_price) / (entry_price - original_stop), 2)
                return

        entry_dt = pd.Timestamp(rec["entry_date"])
        entry_cutoff = entry_dt.date() + dt.timedelta(weeks=config.BACKTEST_MAX_HOLD_WEEKS)
        # FIX 2026-09-23: последният ВАЛИДЕН Close, не .iloc[-1] на суровата
        # серия. Единственият call site вече подава closes.dropna(), така че
        # в текущия път NaN не може да стигне дотук — това е защита в
        # дълбочина, за да не зависи коректността на функцията от извикващия.
        # Контекст: на 23.09 Yahoo върна частичен бар (Close = NaN).
        valid = c.dropna()
        if today >= entry_cutoff and len(valid):
            last_close = float(valid.iloc[-1])
            rec["status"] = "expired_in_trail"
            rec["resolution_date"] = entry_cutoff.isoformat()
            rec["discovered_date"] = today.isoformat()
            rec["realized_r"] = round((last_close - entry_price) / (entry_price - original_stop), 2)


_V2_RESULT_KEYS = ("status", "fill_date", "fill_price", "risk_per_share", "fill_risk_pct", "fill_target_r", "target1_hit_date",
                   "partial_price", "partial_fraction", "exit_date", "exit_price", "realized_r",
                   "current_r", "return_pct", "last_close", "last_close_date",
                   "exit_open", "exit_low")                                  # 11.12.2026 (пакет 11.12, А1): барът на изхода


def exit_info(r: dict) -> dict | None:
    """
    11.12.2026 (пакет 11.12, А1): цената и причината на изхода за затворен запис от Action / buy-stop (trade_sim.simulate). RGA и CSX 10.12 се четяха „стоп · R=-1.0“
    без цена. Правилото на симулацията (20.11): отвори под стопа → изход по отварянето (R под −1); иначе Low ≤ стоп → по стопа. Причината — от цената спрямо стопа
    (вярна и за записите отпреди полетата exit_open / exit_low); отварянето и Low — когато ги има. → {"date", "price", "how", "open", "low", "stop"} или None. Чиста функция.
    """
    px, st, status = r.get("exit_price"), r.get("stop_loss"), r.get("status")
    if not isinstance(px, (int, float)) or not r.get("exit_date"):
        return None
    if status == "stopped":
        how = "gap_open" if isinstance(st, (int, float)) and px < st - 1e-6 else "stop"
    elif status == "trailing_stop_exit":
        how = "sma_close"
    elif status in ("expired", "expired_in_trail"):
        how = "expiry_close"
    else:
        how = None
    return {"date": r["exit_date"], "price": px, "how": how, "open": r.get("exit_open"), "low": r.get("exit_low"), "stop": st,
            "trail_ma": config.TRAIL_SMA_DAYS, "hold_weeks": config.BACKTEST_MAX_HOLD_WEEKS}


# 20.10.2026 (етап 3, т. 1): buy-stop поръчката се изпълнява при ДОКОСВАНЕ — обемът на деня се знае чак при затварянето. Всеки Action / buy-stop запис с вход
# носи обема на деня на входа спрямо средния за 50 бара (както volume_ratio в скрийнъра) и отметка ≥ BREAKOUT_VOLUME_MULT — за отделни резултати в книгата.
# Реално (книгата от 07.10): 4 входа, всички под 1.5× (EXPD 09.10 1.25×, ANET 09.10 0.73×, Action EXPD 16.10 1.32×, AAPL 19.10 0.86×).
ENTRY_VOLUME_BARS = 50
ENTRY_VOLUME_LOOKBACK_DAYS = 80              # календарни дни преди най-ранния вход — 50 сесии за средния обем


def entry_volume(fill_date: str | None, bars: "pd.DataFrame | None") -> dict:
    """{"entry_volume_ratio": обем на деня на входа ÷ средния за 50 бара до него вкл. | None, "entry_volume_ok": ≥ BREAKOUT_VOLUME_MULT | None}. Под 50 бара или без обем — None."""
    out = {"entry_volume_ratio": None, "entry_volume_ok": None}
    try:
        if not fill_date or bars is None or "Volume" not in bars:
            return out
        v = bars["Volume"].dropna()
        idx = pd.DatetimeIndex(v.index)
        idx = idx.tz_localize(None) if idx.tz is not None else idx
        v.index = idx
        upto = v[v.index <= pd.Timestamp(fill_date)]
        if not len(upto) or upto.index[-1] != pd.Timestamp(fill_date) or len(upto) < ENTRY_VOLUME_BARS:
            return out
        avg = float(upto.iloc[-ENTRY_VOLUME_BARS:].mean())
        if avg <= 0:
            return out
        ratio = round(float(upto.iloc[-1]) / avg, 2)
        return {"entry_volume_ratio": ratio, "entry_volume_ok": ratio >= config.BREAKOUT_VOLUME_MULT}
    except Exception:
        return out


def gw_breakout_volume(signal_date: str | None, volume) -> float | None:
    """
    03.11.2026 (разходката, т. 15, 5): обемът на пробива за запис от книгите тип Уиш — обемът на сигналния ден ÷ средния на предишните config.GLB_VOLUME_AVG_BARS бара
    (glb_screener.breakout_volume_ratio — същото като на картата). volume — дневният обем (Series). Без сигналния ден в серията / кратка история → None. Чиста функция.
    """
    try:
        if not signal_date or volume is None:
            return None
        v = volume.dropna()
        idx = pd.DatetimeIndex(v.index)
        v.index = idx.tz_localize(None) if idx.tz is not None else idx
        upto = v[v.index <= pd.Timestamp(signal_date)]
        if not len(upto) or upto.index[-1] != pd.Timestamp(signal_date):
            return None
        from src import glb_screener
        return glb_screener.breakout_volume_ratio(pd.DataFrame({"Volume": upto}))
    except Exception:
        return None


# 10.12.2026 (пакет 10.12, Б4): прозорецът на бетата — config.GW_BETA_SESSIONS / GW_BETA_MIN_RETURNS / GW_BETA_FETCH_DAYS


def beta_vs_spy(close, spy_close, signal_date: str, n: int | None = None) -> float | None:
    """
    10.12.2026 (пакет 10.12, Б4): бета на акцията спрямо SPY — cov / var на дневните доходности (Close) за n сесии ПРЕДИ сигналния ден (без него — пробивът не влиза);
    под GW_BETA_MIN_RETURNS общи доходности → None. Чиста функция.
    """
    n = config.GW_BETA_SESSIONS if n is None else n
    try:
        a = pd.Series(close).dropna()
        b = pd.Series(spy_close).dropna()
        for x in (a, b):
            ix = pd.DatetimeIndex(x.index)
            x.index = ix.tz_localize(None) if ix.tz is not None else ix
        cut = pd.Timestamp(str(signal_date)[:10])
        df = pd.DataFrame({"a": a[a.index < cut], "b": b[b.index < cut]}).dropna().iloc[-(n + 1):]
        r = df.pct_change().dropna()
        if len(r) < config.GW_BETA_MIN_RETURNS or float(r["b"].var()) <= 0:
            return None
        return round(float(r["a"].cov(r["b"]) / r["b"].var()), 2)
    except Exception:
        return None


def beta_alpha(x: dict | None, beta: float | None, exec_: bool = True) -> float | None:
    """10.12.2026 (Б4): алфата на срок, коригирана с бета — доходност − β × SPY за същите дати (exec или literal). Чиста функция."""
    if not x or beta is None:
        return None
    ret, spy = (x.get("ret_exec"), x.get("spy_exec")) if exec_ else (x.get("ret"), x.get("spy"))
    return None if ret is None or spy is None else round(ret - beta * spy, 2)


def _gw_needs_backfill(rec: dict) -> bool:
    """03.11.2026 (т. 15, 5–6): запис от книгите тип Уиш без обема на пробива или с минал срок без exec доходността (записите отпреди 03.11) — попълва се веднъж от тегленето на резолюцията.
    10.12.2026 (Б4): и без бета ("beta" липсва — веднъж; None е отговор)."""
    if rec.get("category") not in GW_CATEGORIES or not rec.get("signal_date"):
        return False
    return "breakout_volume_ratio" not in rec or any("ret_exec" not in (x or {}) for x in (rec.get("horizons") or {}).values()) or "beta" not in rec


def label_of(rec: dict) -> str | None:
    """26.10.2026 (етап 4б, т. 1–2): "deal" (цел на подписана сделка) / "event" (скок с новина за продажба / придобиване) / None."""
    return "deal" if rec.get("deal") else "event" if rec.get("event") else None


def events_block(records: list[dict], value_key: str) -> dict | None:
    """
    26.10.2026 (етап 4б, т. 2 — решение от 26.10): записите с етикет "deal" / "event" и средното на value_key (R или %) С тях и БЕЗ тях — статистиката на книгата се показва и по двата
    начина (записите остават). Без етикетирани записи → None. Чиста функция.
    """
    lab = [r for r in records if label_of(r)]
    if not lab:
        return None
    avg = lambda xs: round(sum(xs) / len(xs), 2) if xs else None
    allv = [r[value_key] for r in records if r.get(value_key) is not None]
    rest = [r[value_key] for r in records if r.get(value_key) is not None and not label_of(r)]
    rows = [{"ticker": r.get("ticker"), "entry_date": r.get("entry_date"), "kind": label_of(r),
             "text": (r["deal"].get("buyer") if label_of(r) == "deal" else r["event"].get("headline")),
             "day": (r.get("event") or {}).get("day"), "ret_pct": (r.get("event") or {}).get("ret_pct"), "vol_x": (r.get("event") or {}).get("vol_x")}
            for r in sorted(lab, key=lambda x: (x.get("entry_date") or "", x.get("ticker") or ""))]
    return {"n": len(lab), "labels": rows, "value": value_key, "n_all": len(allv), "avg_all": avg(allv), "n_rest": len(rest), "avg_rest": avg(rest)}


def pre_reaction_block(records: list[dict], value_key: str) -> dict | None:
    """06.11.2026 (пакет 05–06.11, т. 4): записите с етикет „преди реакцията на отчета“ и средното на value_key (R или %) с тях и без тях. Без такива записи → None. Чиста функция."""
    lab = [r for r in records if r.get("pre_reaction")]
    if not lab:
        return None
    avg = lambda xs: round(sum(xs) / len(xs), 2) if xs else None
    allv = [r[value_key] for r in records if r.get(value_key) is not None]
    rest = [r[value_key] for r in records if r.get(value_key) is not None and not r.get("pre_reaction")]
    return {"n": len(lab), "tickers": [{"ticker": r.get("ticker"), "entry_date": r.get("entry_date"), **r["pre_reaction"]} for r in sorted(lab, key=lambda x: (x.get("entry_date") or "", x.get("ticker") or ""))],
            "value": value_key, "n_all": len(allv), "avg_all": avg(allv), "n_rest": len(rest), "avg_rest": avg(rest)}


def market_gap_block(records: list[dict], value_key: str) -> dict | None:
    """23.11.2026 (пакет 23.11, т. 4): записите с вход / сигнал в ден на пазарен гап и средното на value_key (R или %) с тях и без тях. Без такива → None. Чиста функция."""
    lab = [r for r in records if r.get("market_gap")]
    if not lab:
        return None
    avg = lambda xs: round(sum(xs) / len(xs), 2) if xs else None
    allv = [r[value_key] for r in records if r.get(value_key) is not None]
    rest = [r[value_key] for r in records if r.get(value_key) is not None and not r.get("market_gap")]
    return {"n": len(lab), "tickers": [{"ticker": r.get("ticker"), "entry_date": r.get("entry_date"), **r["market_gap"]} for r in sorted(lab, key=lambda x: (x.get("entry_date") or "", x.get("ticker") or ""))],
            "value": value_key, "n_all": len(allv), "avg_all": avg(allv), "n_rest": len(rest), "avg_rest": avg(rest)}


def earnings_gap_block(records: list[dict], value_key: str, results: list[dict] | None = None) -> dict | None:
    """
    04.12.2026 (пакет 30.11–04.12, А10): записите с етикет „пробив с гап от отчета“ (сесията на пробива е реакцията на отчета — SAIC 03.12) и средното на value_key с тях, без тях и
    само тях. Списъкът — от records (и чакащите първата цена); средните — от results (записите с резултат; None → records). „unknown“ — записите с резултат, за които Yahoo няма отчет до GLB_EARNINGS_GAP_KNOWN_DAYS преди пробива.
    Без етикетирани и без неизвестни → None. Чиста функция.
    """
    lab = [r for r in records if r.get("earnings_gap")]
    res = records if results is None else results
    unk = [r for r in res if r.get("earnings_gap_unknown") and not r.get("earnings_gap")]     # само записите с резултат — те са в „без тях“
    if not lab and not unk:
        return None
    avg = lambda xs: round(sum(xs) / len(xs), 2) if xs else None
    allv = [r[value_key] for r in res if r.get(value_key) is not None]
    rest = [r[value_key] for r in res if r.get(value_key) is not None and not r.get("earnings_gap")]
    only = [r[value_key] for r in res if r.get(value_key) is not None and r.get("earnings_gap")]
    return {"n": len(lab), "tickers": [{"ticker": r.get("ticker"), "entry_date": r.get("entry_date"), "status": r.get("status"), "breakout_volume_ratio": r.get("breakout_volume_ratio"), **r["earnings_gap"]}
                                       for r in sorted(lab, key=lambda x: (x["earnings_gap"].get("signal_date") or "", x.get("ticker") or ""))],
            "value": value_key, "n_all": len(allv), "avg_all": avg(allv), "n_rest": len(rest), "avg_rest": avg(rest), "n_only": len(only), "avg_only": avg(only),
            # Yahoo без отчет до config.GLB_EARNINGS_GAP_KNOWN_DAYS преди пробива — „не се знае“ (в „без тях“ са, защото етикет няма); казва се на реда
            "unknown": [{"ticker": r.get("ticker"), "signal_date": str(r.get("signal_date") or r.get("entry_date"))[:10]}
                        for r in sorted(unk, key=lambda x: (str(x.get("signal_date") or x.get("entry_date")), x.get("ticker") or ""))]}


def _sig(r: dict) -> str:
    return str(r.get("signal_date") or r.get("entry_date") or "")[:10]


def repeat_marks(records: list[dict]) -> dict:
    """
    04.12.2026 (пакет 30.11–04.12, Б4): поредният пробив на тикъра в книгата — {id(запис): {"n": 2, "first": "ДАТА на първия"}} само за повторните (n ≥ 2). Подредба по датата на
    сигнала; невалидните сигнали (invalid_signal) не се броят. Чиста функция.
    """
    out, seen = {}, {}
    for r in sorted((r for r in records if r.get("status") != "invalid_signal" and r.get("ticker")), key=lambda r: (_sig(r), r.get("ticker") or "")):
        t = r["ticker"]
        if seen.get(t) and seen[t][-1] == _sig(r):                               # 17.12.2026 (А6): същият сигнал (застоял ден) — не е пореден пробив
            continue
        seen.setdefault(t, []).append(_sig(r))
        if len(seen[t]) > 1:
            out[id(r)] = {"n": len(seen[t]), "first": seen[t][0]}
    return out


def first_breakout_block(records: list[dict], value_key: str, results: list[dict] | None = None) -> dict | None:
    """
    04.12.2026 (пакет 30.11–04.12, Б4): „първи пробив на тикър“ — втора статистика на книгата по Уиш. Тикърите се връщат: GWW, GHC, COST, MAS, ECL — по 2–3 записа за 3 седмици
    (пробив → затваряне под линията → нов пробив над същата линия), и повторните тежат в средното колкото първите. → {"n_first", "n_repeat", "repeats": [{ticker, dates}],
    "n_all"/"avg_all", "n_first_res"/"avg_first", "n_rep_res"/"avg_rep"} — средните по records с резултат (results); без повторни → None. Чиста функция.
    """
    marks = repeat_marks(records)
    if not marks:
        return None
    res = records if results is None else results
    avg = lambda xs: round(sum(xs) / len(xs), 2) if xs else None
    first = [r[value_key] for r in res if r.get(value_key) is not None and id(r) not in marks]
    rep = [r[value_key] for r in res if r.get(value_key) is not None and id(r) in marks]
    by: dict = {}
    for r in sorted((r for r in records if r.get("status") != "invalid_signal" and r.get("ticker")), key=lambda r: (_sig(r), r["ticker"])):
        by.setdefault(r["ticker"], []).append(_sig(r))
    valid = sum(len(v) for v in by.values())
    return {"n_records": valid, "n_first": len(by), "n_repeat": len(marks), "value": value_key,
            "repeats": [{"ticker": t, "dates": d} for t, d in sorted(by.items(), key=lambda x: (-len(x[1]), x[0])) if len(d) > 1],
            "n_all": len(first) + len(rep), "avg_all": avg(first + rep), "n_first_res": len(first), "avg_first": avg(first), "n_rep_res": len(rep), "avg_rep": avg(rep)}


def market_gap_dates(r: dict) -> list[str]:
    """
    17.12.2026 (пакет 17.12, В1): ЕДНО определение във всички книги — денят на ИЗПЪЛНЕНИЕТО (fill_exec_date — отварянето в книгите по Уиш; иначе fill_date —
    денят, в който buy-stop / пробивът се изпълни). До 17.12 — и сигналът, и предложението, и входът → етикетът стоеше по различни дни: NDAQ / USFD (вход 01.12 / 27.11
    при гап 25.11), LIVN (вход 30.11 при гап 23.11), MAR (вход 24.11). По tracker-а на 17.12: 15 етикета → 7 (входът в деня на гапа); без вход — без етикет. Чиста функция.
    """
    d = str(r.get("fill_exec_date") or r.get("fill_date") or "")[:10]
    return [d] if d else []


def apply_market_gap_labels(today: str | None = None, gaps: dict | None = None, fetch=None) -> dict:
    """
    23.11.2026 (пакет 23.11, т. 4): етикет „ден на пазарен гап“ върху записите в книгите (Action, buy-stop, Kullamägi, GLB по Уиш и архивът) — вход или сигнал в такъв ден.
    27.11.2026 (уикенд пакет, т. 5): денят — по РЕАЛНОТО отваряне на QQQ / SPY (market_gap.open_gaps, същите прагове), не по фючърсите в 08:55; етикетите се пресмятат НАНОВО за
    всички записи при всяко пускане (стар етикет по фючърсите → по отварянето; ден, който не е гап → махнат). Без дневни бари → нищо не се пипа ({"ok": False}). Не вдига.
    """
    try:
        from src import market_gap
        tracker = _load_tracker()
        books = (CATEGORY_ACTION, CATEGORY_BUYSTOP, CATEGORY_QM, CATEGORY_GLB_WISH, CATEGORY_GLB_WISH_HIGH)
        recs = [r for r in tracker.values() if isinstance(r, dict) and (r.get("method") == "v2" or r.get("category") in books)]
        if gaps is None:
            start = min((d for r in recs for d in market_gap_dates(r)), default=None)
            gaps = market_gap.open_gap_days((dt.date.fromisoformat(start) - dt.timedelta(days=7)).isoformat(), fetch) if start else {}
        if not gaps:
            print("[backtest] ден на пазарен гап: дневните бари на SPY / QQQ липсват — етикетите не се пипат")
            return {"ok": False, "reason": "дневните бари на SPY / QQQ не се изтеглиха"}
        labelled = removed = changed = 0
        for r in recs:
            hit = next((d for d in market_gap_dates(r) if (gaps.get(d) or {}).get("gap")), None)
            known = any(d in gaps for d in market_gap_dates(r))
            new = {"date": hit, "qqq": gaps[hit].get("qqq"), "spy": gaps[hit].get("spy"), "rule": "open"} if hit else None
            old = r.get("market_gap")
            if new and old != new:
                labelled += 0 if old else 1
                changed += 1 if old else 0
                r["market_gap"] = new
            elif not new and old and (known or not market_gap_dates(r)):     # ден с бари, който не е гап — етикетът пада; 17.12 (В1): и без вход
                r.pop("market_gap", None)
                removed += 1
        if labelled or removed or changed:
            _save_tracker(tracker)
        gap_days = sorted(d for d, v in gaps.items() if v.get("gap"))
        print(f"[backtest] ден на пазарен гап (по отварянето на QQQ / SPY): нови {labelled}, сменени {changed}, махнати {removed}; дни с гап: {', '.join(gap_days[-6:]) or 'няма'}")
        return {"ok": True, "labelled": labelled, "changed": changed, "removed": removed, "gap_days": gap_days}
    except Exception as e:
        print(f"[backtest] етикетът „ден на пазарен гап“ пропуснат: {type(e).__name__}: {e}")
        return {"ok": False, "reason": f"{type(e).__name__}"}


def apply_pre_reaction_labels(today: str, fetch=None, budget_sec: float | None = None) -> dict:
    """06.11.2026 (т. 4): етикетът „преди реакцията на отчета“ (event_label.label_pre_reaction) върху непроверените записи на всички книги. Graceful: провал → {"ok": False, "reason"}, tracker-ът не се пипа."""
    try:
        from src import event_label
        tracker = _load_tracker()
        books = (CATEGORY_ACTION, CATEGORY_BUYSTOP, CATEGORY_QM, CATEGORY_GLB_WISH, CATEGORY_GLB_WISH_HIGH)
        st = event_label.label_pre_reaction(tracker, today, lambda r: r.get("method") == "v2" or r.get("category") in books, fetch=fetch, budget_sec=budget_sec)
        if st.get("checked"):
            _save_tracker(tracker)
        if st.get("labelled"):
            print(f"[backtest] „преди реакцията на отчета“: {st['labelled']}")
        return st
    except Exception as e:
        print(f"[backtest] етикетът „преди реакцията на отчета“ пропуснат: {type(e).__name__}: {e}")
        return {"ok": False, "reason": f"{type(e).__name__}: {e}"}


def apply_earnings_gap_labels(today: str, fetch=None, budget_sec: float | None = None) -> dict:
    """04.12.2026 (А10): етикетът „пробив с гап от отчета“ (event_label.label_earnings_gap) върху непроверените записи на книгите на GLB по Уиш (и архива). Graceful: провал → {"ok": False, "reason"}."""
    try:
        from src import event_label
        if not config.GLB_EARNINGS_GAP_LABEL:
            return {"ok": True, "checked": 0, "skipped": True}
        tracker = _load_tracker()
        books = (CATEGORY_GLB_WISH, CATEGORY_GLB_WISH_HIGH)
        st = event_label.label_earnings_gap(tracker, today, lambda r: r.get("category") in books, fetch=fetch, budget_sec=budget_sec)
        if st.get("checked"):
            _save_tracker(tracker)
        if st.get("labelled"):
            print(f"[backtest] „пробив с гап от отчета“: {st['labelled']}")
        return st
    except Exception as e:
        print(f"[backtest] етикетът „пробив с гап от отчета“ пропуснат: {type(e).__name__}: {e}")
        return {"ok": False, "reason": f"{type(e).__name__}: {e}"}


def apply_event_labels(today: str, download=None, fetch=None, name_lookup=None) -> dict:
    """26.10.2026 (етап 4б, т. 2): етикетът „събитие/M&A“ (src/event_label.py) върху непроверените записи на всички книги; записва tracker-а, ако нещо е проверено. Не вдига."""
    try:
        from src import event_label
        if not config.ENABLE_EVENT_LABEL:
            return {"ok": True, "checked": 0, "skipped": True}
        tracker = _load_tracker()
        st = event_label.label_records(tracker, today, download=download, fetch=fetch, name_lookup=name_lookup)
        if st.get("checked"):
            _save_tracker(tracker)
        return st
    except Exception as e:
        print(f"[backtest] етикетите „събитие/M&A“ пропуснати: {type(e).__name__}: {e}")
        return {"ok": False, "reason": f"{type(e).__name__}: {e}"}


def backfill_fill_risk(tracker: dict) -> int:
    """06.11.2026 (т. 1): реалният риск при изпълнението за записите с вход без полето (затворените не минават през резолюцията). Без мрежа, идемпотентно. Връща броя попълнени."""
    n = 0
    for r in tracker.values():
        if isinstance(r, dict) and r.get("method") == "v2" and r.get("fill_price") is not None and "fill_risk_pct" not in r and record_category(r) in (CATEGORY_ACTION, CATEGORY_BUYSTOP):
            r.update(trade_sim.fill_risk(r["fill_price"], r.get("stop_loss"), r.get("target_1")))
            n += 1
    return n


def fill_risk_block(records: list[dict]) -> dict | None:
    """06.11.2026 (т. 1): реалният риск при входа в книгата — {"n", "avg", "over": [{ticker, pct, target_r}]} (над STOP_MAX_PCT, с толеранс за закръгляне на цент). Без вход → None. Чиста функция."""
    rows = [r for r in records if isinstance(r.get("fill_risk_pct"), (int, float)) and r.get("status") != DEAL_CLOSED]      # 10.11.2026: без „приключила сделка“ (ROKU)
    if not rows:
        return None
    over = [r for r in rows if r["fill_risk_pct"] > config.STOP_MAX_PCT + 0.05]
    return {"n": len(rows), "avg": round(sum(r["fill_risk_pct"] for r in rows) / len(rows), 2), "limit": config.STOP_MAX_PCT,
            "over": [{"ticker": r.get("ticker"), "pct": r["fill_risk_pct"], "target_r": r.get("fill_target_r")} for r in sorted(over, key=lambda x: -x["fill_risk_pct"])]}


def half_session(day) -> str | None:
    """04.12.2026 (пакет 30.11–04.12, Б2): денят е съкратена сесия (sessions.early_close — „13:00“) → часът на затварянето; иначе / без дата → None. Чиста функция."""
    if not day:
        return None
    try:
        from src import sessions
        return sessions.early_close(str(day)[:10])
    except Exception:
        return None


def volume_day(day) -> str | None:
    """22.12.2026 (пакет 22.12, Е5): денят е с надут обем (тримесечен падеж / Russell — sessions.volume_day) → краткият етикет; иначе / без дата → None."""
    if not day:
        return None
    try:
        from src import sessions
        v = sessions.volume_day(str(day)[:10])
        return ("тримесечен падеж" if v["kind"] == "quarter" else "Russell") if v else None
    except Exception:
        return None


def entry_volume_groups(records: list[dict], visible: bool) -> dict:
    """
    Записите с вход по отметката: {"high", "low", "unknown"} + среден R на затворените във всяка група (само при stats_visible). 26.10.2026 (етап 4б, т. 2): без "deal" / "event".
    04.12.2026 (Б2): вход в съкратена сесия (27.11 до 13:00: CROX 0.36×, USFD 0.24×) — отделно ("half", "half_tickers"), извън „потвърди / не потвърди“: обемът на половин ден
    не се сравнява със средния за пълен.
    """
    g = {"high": 0, "low": 0, "unknown": 0, "high_avg_r": None, "low_avg_r": None, "high_closed": 0, "low_closed": 0, "mult": config.BREAKOUT_VOLUME_MULT,
         "excluded": sum(1 for r in records if r.get("fill_date") and label_of(r)), "half": 0, "half_tickers": []}
    rs = {"high": [], "low": []}
    for r in records:
        if not r.get("fill_date") or label_of(r):
            continue
        if half_session(r.get("fill_date")):
            g["half"] += 1
            g["half_tickers"].append({"ticker": r.get("ticker"), "fill_date": str(r["fill_date"])[:10], "ratio": r.get("entry_volume_ratio")})
            continue
        k = "high" if r.get("entry_volume_ok") is True else "low" if r.get("entry_volume_ok") is False else "unknown"
        g[k] += 1
        if k != "unknown" and r.get("realized_r") is not None:
            rs[k].append(r["realized_r"])
    for k in ("high", "low"):
        g[f"{k}_closed"] = len(rs[k])
        g[f"{k}_avg_r"] = round(sum(rs[k]) / len(rs[k]), 2) if (visible and rs[k]) else None
        g[f"{k}_wins"] = sum(1 for x in rs[k] if x > 0) if (visible and rs[k]) else None          # 17.11.2026 (пакет 2, т. 2): и печелившите по етикет
    return g


def _resolve_position_v2(rec: dict, bars: "pd.DataFrame", today: dt.date,
                         spy_bars: "pd.DataFrame | None" = None) -> None:
    """
    v2: преизчислява състоянието от сигнала с trade_sim.simulate() (чиста функция на плана
    и дневните барове) — не наслагва върху старото състояние. Мутира rec на място.
    resolution_date е датата на събитието (изход / последна сесия на прозореца);
    discovered_date — първият run, който го вижда (както във v1).
    """
    res = trade_sim.simulate(rec, bars, today)
    for k in _V2_RESULT_KEYS:
        rec[k] = res.get(k)
    if res.get("fill_stop") is not None:                                 # 06.11.2026 (т. 1): книгите ползват реалния вход и реалния стоп
        rec["stop_loss"], rec["target_1"] = res["fill_stop"], res["fill_target"]
    rec.update(entry_volume(res.get("fill_date"), bars))                 # 20.10.2026 (етап 3, т. 1)
    # т.8: SPY за същите периоди (graceful: без SPY барове → None, останалото не се засяга)
    rec["spy_return_pct"] = trade_sim.spy_return_pct(res, spy_bars) if spy_bars is not None else None
    rec["alpha_pct"] = (round(res["return_pct"] - rec["spy_return_pct"], 2)
                        if rec["spy_return_pct"] is not None and res.get("return_pct") is not None else None)
    if res.get("fill_price") is not None:
        rec["entry_price"] = res["fill_price"]
    elif rec.get("signal_price") is not None:
        rec["entry_price"] = rec["signal_price"]
    if res["status"] in trade_sim.LIVE:
        rec["resolution_date"] = None
    else:
        rec["resolution_date"] = res["resolution_date"]
        if not rec.get("discovered_date"):
            rec["discovered_date"] = today.isoformat()


def _unapplied_splits(rec: dict) -> list[dict] | None:
    """
    FIX 2026-09-23: ВСИЧКИ сплитове след entry, които още НЕ са приложени към
    този запис. `None` при провал на fetch-а (различимо от "няма сплитове" = []).
    Замества _split_since_entry (FIX 2026-08-11), който връщаше само първия
    сплит и водеше до замразяване без срок.

    Историята (от FIX 2026-08-11): yfinance ретроактивно split-коригира ЦЯЛАТА
    историческа OHLC серия при всяко теглене, независимо от auto_adjust
    (потвърдено емпирично), докато stop_loss/target_1/entry_price остават в
    ценовата скала от момента на entry-то. Сравнение на замразен стоп срещу
    прещъртани цени дава фалшива резолюция — потвърден случай MNST_2026-07-02,
    2:1 сплит на 11.08.2026, фалшив "stopped" 4 дни след entry.

    Филтрирането по вече приложените е задължително: сплитът остава "след entry"
    завинаги, така че без него вторият run би разделил entry-то на коефициента
    втори път.
    """
    try:
        splits = net_utils.fetch_with_timeout(lambda: yf.Ticker(rec["ticker"]).splits)
    except Exception as e:
        print(f"[backtest] split check {rec['ticker']}: {e}")
        return None
    if splits is None:
        return None
    if splits.empty:
        return []
    entry_ts = pd.Timestamp(rec["entry_date"])
    if entry_ts.tzinfo is None and splits.index.tz is not None:
        entry_ts = entry_ts.tz_localize(splits.index.tz)
    applied = {s["date"] for s in (rec.get("split_adjusted") or {}).get("splits", [])}
    # v2: сигналният бар е ПРЕДИ entry_date, затова сплит с ex-date == entry_date
    # (първата сесия) вече е "след" сигнала; v1 влиза в entry_date и го пропуска
    after = (splits.index >= entry_ts) if rec.get("method") == "v2" else (splits.index > entry_ts)
    return [{"date": d.date().isoformat(), "ratio": float(r)}
            for d, r in splits[after].items()
            if d.date().isoformat() not in applied and float(r) > 0]


def _apply_split_adjustment(rec: dict, splits: list[dict], closes: "pd.Series",
                            today: dt.date) -> bool:
    """
    FIX 2026-09-23: вместо да замразява позицията завинаги, коригира entry /
    stop / target по кумулативния коефициент на сплитовете. True → записът е
    коригиран и може да се резолвира нормално; False → остава във флаг.

    Защо корекцията е вярна: yfinance split-коригира ЦЯЛАТА историческа OHLC
    серия ретроактивно (потвърдено 11.08, виж _unapplied_splits), така че
    всички барове вече са в новата скала — замразените нива просто трябва да
    се преместят в нея.

    Санитарна проверка, преди да се приложи: коригираният entry се сравнява със
    split-коригирания Close на entry деня. Минава само ако (а) е в границата
    config.SPLIT_SANITY_MAX_DEV И (б) е по-близо от НЕкоригирания. (б) пази
    сляпото място на (а): за малки коефициенти (напр. 1.05 — stock dividend,
    който Yahoo записва като сплит) и двата варианта попадат в 15%, и само
    сравнението между тях показва коя скала е историята. Ако проверката падне
    — историята още не е коригирана и корекцията би била грешна; записът
    остава флагнат и се преразглежда при всеки следващ run.

    Оригиналните стойности се пазят в split_adjusted.original (само веднъж —
    при първата корекция) за одит.
    """
    ratio = 1.0
    for s in splits:
        ratio *= s["ratio"]
    entry = rec["entry_price"]
    hist = closes[closes.index >= pd.Timestamp(rec["entry_date"])]
    prev_flag = rec.get("needs_manual_review") or {}
    since = prev_flag.get("since") or prev_flag.get("split_date") or today.isoformat()

    def flag(reason: str, sanity: dict | None = None) -> bool:
        rec["needs_manual_review"] = {
            "reason": reason, "split_date": splits[0]["date"], "split_ratio": ratio,
            "since": since, **({"sanity": sanity} if sanity else {}),
        }
        print(f"[backtest] {rec['ticker']}: split {ratio:g}:1 — корекцията НЕ е приложена "
              f"({reason}), остава needs_manual_review от {since}")
        return False

    if hist.empty:
        return flag("no_history_at_entry")
    hist_close = float(hist.iloc[0])
    adj = entry / ratio
    dev_adj = abs(adj - hist_close) / hist_close
    dev_raw = abs(entry - hist_close) / hist_close
    sanity = {"hist_close": round(hist_close, 4), "dev_adjusted": round(dev_adj, 4),
              "dev_unadjusted": round(dev_raw, 4)}
    if not (dev_adj <= config.SPLIT_SANITY_MAX_DEV and dev_adj < dev_raw):
        return flag("split_sanity_failed", sanity)

    sa = rec.setdefault("split_adjusted", {
        "original": {"entry_price": entry, "stop_loss": rec["stop_loss"],
                     "target_1": rec["target_1"]},
        "splits": [],
    })
    sa["splits"] += [{**s, "applied_on": today.isoformat()} for s in splits]
    sa["sanity"] = sanity
    rec["entry_price"] = round(entry / ratio, 4)
    rec["stop_loss"] = round(rec["stop_loss"] / ratio, 4)
    rec["target_1"] = round(rec["target_1"] / ratio, 4)
    rec.pop("needs_manual_review", None)
    print(f"[backtest] {rec['ticker']}: split {ratio:g}:1 — коригирано автоматично "
          f"(entry {entry} → {rec['entry_price']}, разлика спрямо историята "
          f"{dev_adj * 100:.1f}% при {dev_raw * 100:.1f}% некоригирано)")
    return True


def _apply_split_adjustment_v2(rec: dict, splits: list[dict], closes: "pd.Series",
                               today: dt.date) -> bool:
    """
    v2 обвивка около _apply_split_adjustment(): тя коригира entry_price / stop_loss /
    target_1 (+ санитарната проверка и одита); тук се мащабират и останалите нива на
    плана — buy_stop, max_chase, signal_price. Входът/изходът се преизчисляват от
    сигнала при следващата резолюция, затова fill/exit не се пипат.
    """
    ratio = 1.0
    for s in splits:
        ratio *= s["ratio"]
    before = {k: rec.get(k) for k in ("signal_price", "buy_stop", "max_chase", "struct_stop", "plan_stop_loss", "plan_target_1")}      # 06.11.2026 (т. 1): и структурният стоп на новите записи
    if not _apply_split_adjustment(rec, splits, closes, today):
        return False
    sa = rec.get("split_adjusted") or {}
    sa.setdefault("original", {}).update({k: v for k, v in before.items() if v is not None})
    for k, v in before.items():
        if v is not None:
            rec[k] = round(v / ratio, 4)
    return True


def _normalize_price_columns(data: "pd.DataFrame", tickers: list[str],
                             fields: tuple[str, ...]) -> dict[str, "pd.DataFrame | None"]:
    """
    yf.download за списък с ЕДИН тикър понякога връща плосък DataFrame
    (директни Open/High/Low/Close колони, без ticker ниво) вместо MultiIndex.
    Опаковаме в единична ticker-именувана колона, за да работи еднакво
    result[field][ticker] надолу по кода, независимо от формата.
    """
    if isinstance(data.columns, pd.MultiIndex):
        return {f: data.get(f) for f in fields}
    only_ticker = tickers[0]
    return {f: (data[[f]].rename(columns={f: only_ticker}) if f in data.columns else None)
           for f in fields}


def fetch_5m(ticker: str, day: str) -> pd.DataFrame | None:
    """03.11.2026 (т. 11): 5-минутните бари на редовната сесия за един ден (yfinance; ~60 дни назад). Провал / празно → None."""
    d = dt.date.fromisoformat(day)
    df = net_utils.fetch_with_timeout(lambda: yf.download(ticker, start=d.isoformat(), end=(d + dt.timedelta(days=1)).isoformat(), interval="5m",
                                                          auto_adjust=False, prepost=False, progress=False), timeout=30)
    if df is None or len(df) == 0:
        return None
    if isinstance(df.columns, pd.MultiIndex):
        df = df.xs(ticker, axis=1, level=1) if ticker in df.columns.get_level_values(1) else df.droplevel(1, axis=1)
    return df


_FETCH_5M = fetch_5m                     # подменя се в тестовете
QM_INTRADAY_NO_LEVEL = "5-минутните бари не стигат нивото"


def qm_intraday_retry(rec: dict) -> bool:
    """
    04.11.2026 (четвърти преглед, Н3): нов опит за 5-минутните бари на входния ден? Не — когато барите са изтеглени, но не стигат нивото (дневният High е от принт извън тях —
    окончателно), или след config.QM_INTRADAY_MAX_TRIES неуспешни опита (празно / провал на тегленето). До 04.11 такъв затворен запис се теглеше и пресимулираше наново всеки ден
    до 55 дни — затворен резултат можеше да се смени тихо при корекция на дневните бари. Чиста функция.
    """
    if rec.get("intraday_status") == QM_INTRADAY_NO_LEVEL:
        return False
    return int(rec.get("intraday_tries") or 0) < config.QM_INTRADAY_MAX_TRIES


QM_ENTRY_RULE = "first_bar_wait"          # 17.11.2026 (пакет 2, т. 3 — А6): записите от config.QM_FIRST_BAR_RULE_FROM нататък — вход по картата (първият 5-мин. бар)


def qm_rule_label(r: dict) -> str:
    """„след правилото“ (вход по картата: пробив в първия 5-мин. бар → изчакай, вход над върха му) / „преди правилото“. Чиста функция."""
    return "след правилото" if (r or {}).get("entry_rule") == QM_ENTRY_RULE else "преди правилото"


def qm_entry_rule_split(records: list[dict], visible: bool) -> dict:
    """17.11.2026 (пакет 2, т. 3): обобщението по двата етикета — {"преди правилото": {records, closed, avg_r, no_entry}, "след правилото": {…}}; среден R — само при stats_visible."""
    out = {}
    for lab in ("преди правилото", "след правилото"):
        rs = [r for r in records if qm_rule_label(r) == lab]
        cl = [r["realized_r"] for r in rs if r.get("status") in trade_sim.QM_TERMINAL and r.get("realized_r") is not None]
        out[lab] = {"records": len(rs), "closed": len(cl), "avg_r": round(sum(cl) / len(cl), 2) if (visible and cl) else None,
                    "no_entry": sum(1 for r in rs if r.get("how") == "first_bar_no_break")}
    return out


def _qm_intraday(rec: dict, fill_date: str | None, today: dt.date) -> bool:
    """
    03.11.2026 (разходката, т. 11): 5-минутните бари на входния ден → rec["intraday"] (веднъж — после се пази в записа; yfinance ги държи ~60 дни). True, ако е добавено ново.
    Вече има / няма вход → False. Входът е по-стар от config.QM_INTRADAY_MAX_DAYS → rec["intraday_status"] = "expired" (остават двете оценки). Провал на тегленето / нивото не е
    достигнато в 5-минутните → intraday_status с причината (нов опит в следващия бриф, докато е в прозореца). Не вдига.
    """
    if not fill_date or (isinstance(rec.get("intraday"), dict) and rec["intraday"].get("date") == fill_date):
        return False
    if (today - dt.date.fromisoformat(fill_date)).days > config.QM_INTRADAY_MAX_DAYS:
        rec["intraday_status"] = "expired"
        return False
    if not qm_intraday_retry(rec):                                                 # 04.11.2026 (четвърти преглед, Н3): без ежедневно теглене при окончателен неуспех
        return False
    try:
        bars5 = _FETCH_5M(rec["ticker"], fill_date)
    except Exception as e:
        rec["intraday_status"] = f"тегленето не успя ({type(e).__name__})"
        rec["intraday_tries"] = int(rec.get("intraday_tries") or 0) + 1
        print(f"[backtest] {rec['ticker']}: 5-минутните бари за {fill_date} не се изтеглиха ({type(e).__name__}: {e}) — R остава с двете граници")
        return False
    got = trade_sim.qm_intraday_entry(bars5, float(rec["buy_stop"]), first_bar_wait=rec.get("entry_rule") == QM_ENTRY_RULE)   # 17.11.2026 (пакет 2, т. 3)
    if got and got.get("no_entry"):
        rec["intraday"] = {**got, "date": fill_date, "source": "yfinance 5m", "fetched": today.isoformat()}
        rec.pop("intraday_status", None)
        print(f"[backtest] {rec['ticker']}: {got['reason']} ({fill_date})")
        return True
    if not got:
        rec["intraday_status"] = "няма 5-минутни бари" if bars5 is None else QM_INTRADAY_NO_LEVEL
        rec["intraday_tries"] = int(rec.get("intraday_tries") or 0) + 1
        print(f"[backtest] {rec['ticker']}: {rec['intraday_status']} за {fill_date} — R остава с двете граници")
        return False
    rec["intraday"] = {**got, "date": fill_date, "source": "yfinance 5m", "fetched": today.isoformat()}
    rec.pop("intraday_status", None)
    print(f"[backtest] {rec['ticker']}: 5-минутни бари {fill_date} — пробив в {got['entry_time']} по ${got['fill']}, стоп ${got['stop']} (дъното до пробива), "
          f"дъно на деня ${got['low_of_day']} в {got['low_time']}" + (f", стопиран в {got['stop_time']}" if got["stopped"] else ", не е стопиран в деня"))
    return True


def _resolve_qm_record(rec: dict, opens, highs, lows, closes, spy_bars, today: dt.date) -> None:
    """19.11.2026 (т. 6): запис с прозорец от повече дни → _resolve_qm_window (ден по ден); иначе — както досега (_resolve_qm_one)."""
    if len(rec.get("window_days") or []) > 1:
        return _resolve_qm_window(rec, opens, highs, lows, closes, spy_bars, today)
    return _resolve_qm_one(rec, opens, highs, lows, closes, spy_bars, today)


_QM_DAY_KEYS = ("intraday", "intraday_status", "intraday_tries")


def _resolve_qm_window(rec: dict, opens, highs, lows, closes, spy_bars, today: dt.date) -> None:
    """
    19.11.2026 (т. 6): прозорецът ден по ден — всеки ден е еднодневен запис със своето ниво (_resolve_qm_one върху копие); първият ден с вход (или още течащ) дава резултата,
    без вход във всички — not_triggered с датата на последния. 5-минутните бари на всеки ден се пазят в window_days (без повторно теглене). Мутира rec; не вдига.
    """
    days = rec["window_days"]
    last = None
    for wd in days:
        tmp = {**{k: v for k, v in rec.items() if k != "window_days"}, "entry_date": wd["date"], "buy_stop": wd["buy_stop"], "valid_through": wd["date"], "window_sessions": 1,
               "status": "pending", "resolution_date": None, "discovered_date": None, **{k: wd.get(k) for k in _QM_DAY_KEYS}}
        tmp.update({k: None for k in _QM_RESULT_KEYS if k != "status"})
        if wd["date"] >= config.QM_FIRST_BAR_RULE_FROM:
            tmp["entry_rule"] = QM_ENTRY_RULE
        _resolve_qm_one(tmp, opens, highs, lows, closes, spy_bars, today)
        for k in _QM_DAY_KEYS:
            if tmp.get(k) is not None:
                wd[k] = tmp[k]
        last = tmp
        if tmp.get("fill_date") or tmp.get("status") in trade_sim.LIVE or tmp.get("needs_manual_review"):
            break
    if last is None:
        return
    for k in _QM_RESULT_KEYS + ("spy_return_pct", "alpha_pct", "entry_price", "resolution_date", "needs_manual_review"):
        rec[k] = last.get(k)
    if last.get("resolution_date") and not rec.get("discovered_date"):
        rec["discovered_date"] = today.isoformat()
    rec["fill_window_day"] = last["entry_date"] if last.get("fill_date") else None


def _resolve_qm_one(rec: dict, opens, highs, lows, closes, spy_bars, today: dt.date) -> None:
    """
    Резолюция на запис от книгата "qm_breakout": trade_sim.simulate_qm върху дневните барове (чиста функция на плана и баровете — както buy-stop книгата, без памет от сигнала).
    Сплит след входа → запис във флаг needs_manual_review и пропуск (книгата не коригира нива; позициите са краткотрайни). Мутира rec на място; не вдига.
    """
    t = rec["ticker"]
    if opens is None or t not in getattr(opens, "columns", []):
        print(f"[backtest] {t}: няма Open в batch резултата — пропускам QM резолюцията")
        return
    new_splits = _unapplied_splits(rec)
    if new_splits:
        prev = rec.get("needs_manual_review") or {}
        ratio = 1.0
        for sp in new_splits:
            ratio *= sp["ratio"]
        rec["needs_manual_review"] = {"reason": "split_after_entry_qm", "split_date": new_splits[0]["date"], "split_ratio": ratio, "since": prev.get("since") or today.isoformat()}
        print(f"[backtest] {t}: split {ratio:g}:1 след входа — QM записът не се коригира, остава needs_manual_review")
        return
    if rec.get("needs_manual_review"):
        return
    bars = pd.DataFrame({"Open": opens[t], "High": highs[t], "Low": lows[t], "Close": closes[t]}).dropna()
    res = trade_sim.simulate_qm(rec, bars, today)
    if config.QM_INTRADAY_MAX_DAYS > 0 and _qm_intraday(rec, res.get("fill_date"), today):          # 03.11.2026 (т. 11): входът и стопът — от 5-минутните бари
        res = trade_sim.simulate_qm(rec, bars, today)
    for k in _QM_RESULT_KEYS:
        rec[k] = res.get(k)
    rec["spy_return_pct"] = trade_sim.spy_return_pct(res, spy_bars) if spy_bars is not None else None
    rec["alpha_pct"] = (round(res["return_pct"] - rec["spy_return_pct"], 2) if rec["spy_return_pct"] is not None and res.get("return_pct") is not None else None)
    rec["entry_price"] = res["fill_price"] if res.get("fill_price") is not None else rec.get("signal_price")
    if res["status"] in trade_sim.LIVE:
        rec["resolution_date"] = None
    else:
        rec["resolution_date"] = res.get("resolution_date")
        if not rec.get("discovered_date"):
            rec["discovered_date"] = today.isoformat()


def _flag_spin_off(rec: dict, spin: list[dict], today: dt.date) -> None:
    """13.10.2026: съществено отделяне след входа → needs_manual_review (reason "spin_off_after_entry"); нивата и резултатът не се пипат. Идемпотентно (пази "since")."""
    prev = rec.get("needs_manual_review") or {}
    ratio = 1.0
    for sp in spin:
        ratio *= sp["ratio"]
    rec["needs_manual_review"] = {"reason": "spin_off_after_entry", "split_date": spin[0]["date"], "split_ratio": round(ratio, 4), "since": prev.get("since") or today.isoformat()}
    print(f"[backtest] {rec['ticker']}: отделяне (коефициент {ratio:g}) на {spin[0]['date']} след входа — записът не се коригира като сплит, остава needs_manual_review")


def _resolve_glb_wish_record(rec: dict, opens, closes, spy_bars, today: dt.date) -> None:
    """
    Резолюция на запис от книгата "glb_wish": trade_sim.simulate_glb_wish върху дневните барове (чиста функция на записа и баровете — без памет от сигнала, затова пропуснат run не губи нищо). Сплитът се
    открива без мрежа (съхранен срещу сегашен close на сигналния ден — виж симулацията). Мутира rec на място; не вдига.
    """
    t = rec["ticker"]
    if opens is None or t not in getattr(opens, "columns", []) or t not in getattr(closes, "columns", []):
        print(f"[backtest] {t}: няма Open/Close в batch резултата — пропускам резолюцията на {config.GLB_CLOSE_BOOK_NAME}")
        return
    if rec.get("needs_manual_review"):                                             # 13.10.2026: съществено отделяне след сигнала — не се резолвира автоматично
        return
    bars = pd.DataFrame({"Open": opens[t], "Close": closes[t]}).dropna()
    res = trade_sim.simulate_glb_wish(rec, bars, today)
    scale = res.get("split_scale")
    if scale and corp_actions.is_material_between(t, scale, rec.get("signal_date"), today.isoformat()):
        # 13.10.2026: симулацията открива "сплит" като съхранения срещу сегашния close на сигналния ден и мащабира линията — при отделяне това е оценката на Yahoo (6.665 при CTVA);
        # линията и изходът по нея наследяват грешката → ръчен преглед, както QM; резултатът не се записва
        prev = rec.get("needs_manual_review") or {}
        rec["needs_manual_review"] = {"reason": "spin_off_after_entry", "split_ratio": round(float(scale), 4), "since": prev.get("since") or today.isoformat()}
        print(f"[backtest] {t}: {config.GLB_CLOSE_BOOK_NAME} — отделяне след сигнала (коефициент {float(scale):g}) — линията не се мащабира, остава needs_manual_review")
        return
    for k in _GW_RESULT_KEYS:
        rec[k] = res.get(k)
    rec["spy_return_pct"] = trade_sim.spy_return_pct_gw(res, spy_bars, False) if spy_bars is not None else None
    rec["spy_return_pct_exec"] = trade_sim.spy_return_pct_gw(res, spy_bars, True) if spy_bars is not None else None
    rec["alpha_pct"] = round(res["return_pct"] - rec["spy_return_pct"], 2) if res.get("return_pct") is not None and rec["spy_return_pct"] is not None else None
    rec["alpha_pct_exec"] = round(res["return_pct_exec"] - rec["spy_return_pct_exec"], 2) if res.get("return_pct_exec") is not None and rec["spy_return_pct_exec"] is not None else None
    rec["entry_price"] = res["fill_price"] if res.get("fill_price") is not None else rec.get("signal_close")
    hz = trade_sim.gw_horizons(bars, spy_bars, res.get("fill_date"), today=today)              # 26.10.2026 (етап 4б, т. 3): 5/10/20 сесии след входа, независимо от изхода
    if hz or rec.get("horizons"):
        rec["horizons"] = {**(rec.get("horizons") or {}), **hz}
    if res["status"] in ("pending", "open"):
        rec["resolution_date"] = None
    else:
        rec["resolution_date"] = res.get("resolution_date")
        if not rec.get("discovered_date"):
            rec["discovered_date"] = today.isoformat()
    if awaiting_data(rec, today.isoformat()):                                    # 17.12.2026 (пакет 17.12, А6): вход в сесия без бар (застоял ден) — „чака данни“
        rec["awaiting_data"] = True
    else:
        rec.pop("awaiting_data", None)


def _gw_needs_horizons(rec: dict, today: dt.date) -> bool:
    """
    26.10.2026 (етап 4б, т. 3): затворен запис от книгите тип Уиш, на който последният фиксиран срок (config.GLB_WISH_HORIZONS[-1] сесии след входа) още не е попълнен — изходът по линията
    често е след 1–3 сесии, а доходността на срок е независима от изхода → записът се резолвира, докато срокът мине (най-много 45 дни след входа).
    """
    if rec.get("category") not in GW_CATEGORIES or rec.get("status") not in trade_sim.GW_TERMINAL or not rec.get("fill_date"):
        return False
    if str(config.GLB_WISH_HORIZONS[-1]) in (rec.get("horizons") or {}):
        return False
    try:
        return (today - dt.date.fromisoformat(rec["fill_date"])).days <= 45
    except ValueError:
        return False


def _gw_needs_exec_fill(rec: dict, today: dt.date) -> bool:
    """
    Затворен запис от GLB по Уиш, на който изпълнимият изход (отварянето на сесията СЛЕД затварянето под линията) още не е известен: денят на откриване е първата сутрин след затварянето, а отварянето
    на тази сесия още не съществува → записът се резолвира още веднъж (най-много 10 дни след затварянето, за да не се опитва вечно при делистван тикър).
    """
    if rec.get("category") not in GW_CATEGORIES or rec.get("status") not in trade_sim.GW_TERMINAL or rec.get("exit_exec_date") or not rec.get("resolution_date"):
        return False
    try:
        return (today - dt.date.fromisoformat(rec["resolution_date"])).days <= 10
    except ValueError:
        return False


# Здравен монитор (втори преглед, 10.10.2026): състоянието на последната резолюция — {ok, live, priced, missing, data_through, error}; празно → не е пускана.
# Провал на цените отлага резолюцията тихо (графично) — src/health_monitor.py го показва като банер.
LAST_RESOLUTION: dict = {}


QM_R_METHOD = "floor_adr"                     # 12.10.2026: R = печалба ÷ max(вход − low на входния ден, QM_R_RISK_FLOOR_ADR × ADR) — виж trade_sim.simulate_qm


def _migrate_qm_r_floor(tracker: dict, today: dt.date) -> int:
    """
    12.10.2026 (решение на Венци): еднократно преизчисляване на R в записите на книгата qm_breakout по новата формула — печалба ÷ max(вход − low на входния ден, 0.25×ADR).
    Всички досегашни R са печалба ÷ (вход − low), затова новото е старото × (вход − low) ÷ новия знаменател; стопът, изходът и доходността в % НЕ се променят.
    Бележка в записа: r_method, r_note и старите стойности (r_before_floor). Идемпотентно (по r_method); запис без вход/ADR само получава r_method. Връща броя променени.
    """
    n = 0
    for rec in tracker.values():
        if record_category(rec) != CATEGORY_QM or rec.get("r_method") == QM_R_METHOD:
            continue
        fill, risk, adr = rec.get("fill_price"), rec.get("risk_per_share"), rec.get("adr")
        if all(isinstance(x, (int, float)) for x in (fill, risk, adr)) and fill > 0 and risk > 0 and adr > 0:
            r_risk = max(risk, config.QM_R_RISK_FLOOR_ADR * adr / 100 * fill)
            k = risk / r_risk
            old = {f: rec.get(f) for f in ("R", "R_pess", "realized_r", "realized_r_pess", "current_r")}
            for f, v in old.items():
                if isinstance(v, (int, float)):
                    rec[f] = round(v * k, 2) if f not in ("R", "R_pess") else v * k
            formula = f"печалба ÷ max(вход − low на входния ден, {config.QM_R_RISK_FLOOR_ADR:g}×ADR)"
            was = old["current_r"] if old["current_r"] is not None else old["realized_r"]
            rec.update(r_risk=round(r_risk, 4), r_floored=bool(r_risk > risk), r_before_floor=old,
                       r_note=(f"R преизчислен на {today.isoformat()}: {formula}; стопът и изходът не са променени (беше {was}R)" if r_risk > risk else
                               f"R проверен на {today.isoformat()} по новата формула ({formula}) — без промяна: рискът на входа е над пода"))
            n += r_risk > risk
        rec["r_method"] = QM_R_METHOD
    if n:
        print(f"[backtest] qm_breakout: R преизчислен по новата формула в {n} запис(а) (подът {config.QM_R_RISK_FLOOR_ADR:g}×ADR)")
    return n


def _resolve_open_positions(tracker: dict, today: dt.date | None = None) -> None:
    global LAST_RESOLUTION
    today = today or dt.date.today()
    backfill_fill_risk(tracker)                             # 06.11.2026 (т. 1): реалният риск при входа — и за затворените; без мрежа
    try:                                                    # 12.10.2026: преди мрежата — старите записи на qm_breakout по новата формула за R (идемпотентно)
        _migrate_qm_r_floor(tracker, today)
    except Exception as e:
        print(f"[backtest] qm_breakout: преизчисляването на R не успя: {type(e).__name__}: {e}")
    try:                                                    # 19.11.2026 (т. 6): старите дубликати в qm_breakout — отбелязани, не изтрити (идемпотентно)
        n_dup = mark_qm_duplicates(tracker, today.isoformat())
        if n_dup:
            print(f"[backtest] qm_breakout: отбелязани {n_dup} дубликата (поредни дни с карта, без вход) — извън статистиката")
    except Exception as e:
        print(f"[backtest] qm_breakout: отбелязването на дубликатите не успя: {type(e).__name__}: {e}")
    try:                                                    # 10.11.2026: приключила сделка — не се резолвира (орязана история на Yahoo след делистването)
        from src import spinoff_watch as _sw
        _closed_t = set(_sw.closed_tickers())
    except Exception:
        _closed_t = set()
    live_items = [(key, rec) for key, rec in tracker.items() if rec.get("ticker") not in _closed_t and (rec.get("status") in _RESOLVABLE_STATUSES or _gw_needs_exec_fill(rec, today) or _gw_needs_horizons(rec, today))]
    LAST_RESOLUTION = {"ok": True, "live": len(live_items)}
    if not live_items:
        return

    tickers = sorted({rec["ticker"] for _, rec in live_items})
    # 30 календарни дни ПРЕДИ най-ранния запис: 10DMA на trailing-а трябва да е пълна от
    # първия ден след входа (v2 симулацията ползва същата серия, както реплеят)
    # 20.10.2026 (етап 3, т. 1): ENTRY_VOLUME_LOOKBACK_DAYS — средният обем за 50 сесии преди входа; по-дългата история не мени симулациите (входът е от entry_date)
    vol_backfill = [(k, r) for k, r in tracker.items() if r.get("method") == "v2" and r.get("fill_date") and "entry_volume_ratio" not in r
                    and record_category(r) in (CATEGORY_ACTION, CATEGORY_BUYSTOP) and (k, r) not in live_items]
    # 03.11.2026 (т. 11): затворените записи на qm_breakout без 5-минутни бари, докато са в прозореца на yfinance — веднъж, с наново изчислен R
    qm_backfill = [(k, r) for k, r in tracker.items() if record_category(r) == CATEGORY_QM and r.get("fill_date") and (k, r) not in live_items
                   and not isinstance(r.get("intraday"), dict) and r.get("intraday_status") != "expired" and not r.get("needs_manual_review")
                   and config.QM_INTRADAY_MAX_DAYS > 0 and qm_intraday_retry(r)]                  # 04.11.2026 (Н3): окончателен неуспех → затвореният запис не се пресимулира
    # 03.11.2026 (разходката, т. 15, 5–6): книгите тип Уиш — обемът на пробива и exec доходността на срок в записите отпреди 03.11 (веднъж, от същото теглене)
    gw_backfill = [(k, r) for k, r in tracker.items() if _gw_needs_backfill(r)]
    # 11.12.2026 (пакет 11.12, А1): затворените записи на Action / buy-stop без бара на изхода (отпреди полетата) — веднъж: отварянето и Low в деня на изхода
    exit_backfill = [(k, r) for k, r in tracker.items() if r.get("method") == "v2" and record_category(r) in (CATEGORY_ACTION, CATEGORY_BUYSTOP)
                     and r.get("exit_date") and "exit_open" not in r and r.get("status") not in _RESOLVABLE_STATUSES and (k, r) not in live_items]
    tickers = sorted(set(tickers) | {r["ticker"] for _, r in vol_backfill} | {r["ticker"] for _, r in qm_backfill} | {r["ticker"] for _, r in gw_backfill}
                     | {r["ticker"] for _, r in exit_backfill})
    earliest = (dt.date.fromisoformat(min([rec["entry_date"] for _, rec in live_items] + [r["fill_date"] for _, r in vol_backfill] + [r["entry_date"] for _, r in qm_backfill]
                                          + [r["signal_date"] for _, r in gw_backfill] + [r["exit_date"] for _, r in exit_backfill]))
                - dt.timedelta(days=max(30, ENTRY_VOLUME_LOOKBACK_DAYS))).isoformat()
    beta_due = [r["signal_date"] for _, r in gw_backfill if "beta" not in r]                       # 10.12.2026 (Б4): 60 сесии преди сигнала за бетата
    if beta_due:
        earliest = min(earliest, (dt.date.fromisoformat(min(beta_due)) - dt.timedelta(days=config.GW_BETA_FETCH_DAYS)).isoformat())
    # т.8: SPY за сравнението със v2 позициите — във ВСЕКИ случай в същия batch (нула втори fetch)
    dl = tickers + (["SPY"] if "SPY" not in tickers and any(r.get("method") == "v2" for _, r in live_items) else [])
    try:
        data = yf.download(dl, start=earliest, progress=False, auto_adjust=False)
    except Exception as e:
        print(f"[backtest] batch price fetch failed за {tickers}: {e}")
        LAST_RESOLUTION = {"ok": False, "live": len(live_items), "error": f"{type(e).__name__}: {e}"}
        return
    if data is None or data.empty:
        print("[backtest] price fetch върна празен резултат")
        LAST_RESOLUTION = {"ok": False, "live": len(live_items), "error": "празен резултат от Yahoo"}
        return

    cols = _normalize_price_columns(data, dl, ("Open", "High", "Low", "Close", "Volume"))
    opens, highs, lows, closes = cols.get("Open"), cols.get("High"), cols.get("Low"), cols.get("Close")
    volumes = cols.get("Volume")
    if highs is None or lows is None or closes is None:
        print("[backtest] price fetch не върна High/Low/Close колони")
        LAST_RESOLUTION = {"ok": False, "live": len(live_items), "error": "няма High/Low/Close колони"}
        return
    try:
        cols_set = set(getattr(closes, "columns", []))
        last_ok = closes.dropna(how="all").index
        LAST_RESOLUTION = {"ok": True, "live": len(live_items), "priced": sum(1 for t in tickers if t in cols_set and closes[t].notna().any()),
                           "missing": [t for t in tickers if t not in cols_set or not closes[t].notna().any()],
                           "data_through": pd.Timestamp(last_ok[-1]).date().isoformat() if len(last_ok) else None}
    except Exception as e:
        LAST_RESOLUTION = {"ok": True, "live": len(live_items), "error": f"статусът не се сметна: {type(e).__name__}"}
    spy_bars = None
    if "SPY" in dl and opens is not None and "SPY" in getattr(opens, "columns", []):
        spy_bars = pd.DataFrame({"Open": opens["SPY"], "High": highs["SPY"], "Low": lows["SPY"],
                                 "Close": closes["SPY"]}).dropna()

    for _, rec in live_items:
        ticker = rec["ticker"]
        if ticker not in getattr(highs, "columns", []):
            print(f"[backtest] {ticker}: няма данни в batch резултата — пропускам (остава {rec['status']})")
            continue
        if rec.get("category") in GW_CATEGORIES:                                      # двете GLB книги: собствена симулация; сплитът се открива от самия бар (без мрежа)
            try:
                _resolve_glb_wish_record(rec, opens, closes, spy_bars, today)
            except Exception as e:
                print(f"[backtest] {ticker}: резолюцията на {config.GLB_CLOSE_BOOK_NAME} неуспешна, остава {rec['status']}: {e}")
            continue
        if rec.get("category") == CATEGORY_QM:                                        # Qullamaggie книгата има собствена симулация и собствена политика за сплитове
            try:
                _resolve_qm_record(rec, opens, highs, lows, closes, spy_bars, today)
            except Exception as e:
                print(f"[backtest] {ticker}: QM резолюцията неуспешна, остава {rec['status']}: {e}")
            continue
        # FIX 2026-09-23: сплит → автоматична корекция със санитарна проверка,
        # вместо замразяване завинаги (виж _apply_split_adjustment). Дотук
        # флагнат запис се прескачаше при всеки run без срок и без напомняне —
        # MNST стоя 43 дни "отворена", макар да е пробила коригирания си стоп
        # на 09.09. Флагнатите записи вече се преразглеждат всеки run.
        new_splits = _unapplied_splits(rec)
        if new_splits is None:
            # Провал на split fetch-а. Флагнат запис остава флагнат (не бива
            # транзиентна мрежова грешка да го плъзне в резолюция в грешна
            # скала); нефлагнат продължава нормално, както и преди.
            if rec.get("needs_manual_review"):
                continue
        elif new_splits:
            # 13.10.2026 (решение на Венци): СЪЩЕСТВЕНО отделяне след входа (нецял коефициент ≥ config.CORP_ACTION_MATERIAL_RATIO или "material" в CORP_ACTIONS_KNOWN) не се коригира като
            # сплит: санитарната проверка минава (историята на Yahoo е в същата оценка), а стойността на новата компания не се брои → needs_manual_review, както QM. Под прага — както досега.
            spin = [sp for sp in new_splits if corp_actions.is_material(ticker, sp["ratio"], sp["date"])]
            if spin:
                _flag_spin_off(rec, spin, today)
                continue
            adjust = _apply_split_adjustment_v2 if rec.get("method") == "v2" else _apply_split_adjustment
            if not adjust(rec, new_splits, closes[ticker].dropna(), today):
                continue
        elif rec.get("needs_manual_review"):
            continue  # флаг без видим неприложен сплит — консервативно остава
        # FIX 2026-09-23: `discovered_date` се слага при резолюцията както винаги
        # — корекция днес + стоп в миналото = late_discovery в брифа (MNST).
        try:
            if rec.get("method") == "v2":
                if opens is None or ticker not in getattr(opens, "columns", []):
                    print(f"[backtest] {ticker}: няма Open в batch резултата — пропускам v2 резолюцията")
                    continue
                bars = pd.DataFrame({"Open": opens[ticker], "High": highs[ticker],
                                     "Low": lows[ticker], "Close": closes[ticker]}).dropna()
                if volumes is not None and ticker in getattr(volumes, "columns", []):
                    bars["Volume"] = volumes[ticker].reindex(bars.index)              # 20.10.2026 (етап 3, т. 1): обемът на деня на входа
                _resolve_position_v2(rec, bars, today, spy_bars)
            else:
                _resolve_position(rec, highs[ticker].dropna(), lows[ticker].dropna(),
                                  closes[ticker].dropna(), today)
        except Exception as e:
            print(f"[backtest] {ticker}: резолюция неуспешна, остава {rec['status']}: {e}")
            continue
    for _, rec in exit_backfill:                                                   # 11.12.2026 (А1): барът на изхода; без бар за деня — None (проверено, не се тегли пак)
        t, d = rec["ticker"], rec["exit_date"]
        if opens is None or lows is None or t not in getattr(opens, "columns", []):
            continue
        o_s, l_s = opens[t].dropna(), lows[t].dropna()
        o_s.index, l_s.index = [pd.Timestamp(i).date().isoformat() for i in o_s.index], [pd.Timestamp(i).date().isoformat() for i in l_s.index]
        rec["exit_open"] = round(float(o_s[d]), 4) if d in o_s.index else None
        rec["exit_low"] = round(float(l_s[d]), 4) if d in l_s.index else None
    # 20.10.2026 (етап 3, т. 1): еднократно — записите с вход отпреди отметката (вкл. затворените) получават обема на деня на входа от същото теглене
    for _, rec in vol_backfill:
        t = rec["ticker"]
        if volumes is not None and t in getattr(volumes, "columns", []):
            rec.update(entry_volume(rec["fill_date"], pd.DataFrame({"Volume": volumes[t]})))
    # 03.11.2026 (разходката, т. 15, 5–6): книгите тип Уиш — обемът на пробива (None, ако Yahoo няма обем за деня) и exec доходността на срок
    for _, rec in gw_backfill:
        t = rec["ticker"]
        if "beta" not in rec and closes is not None and t in getattr(closes, "columns", []) and spy_bars is not None:      # 10.12.2026 (Б4)
            rec["beta"] = beta_vs_spy(closes[t], spy_bars["Close"], rec["signal_date"])
        if volumes is not None and t in getattr(volumes, "columns", []) and "breakout_volume_ratio" not in rec:
            rec["breakout_volume_ratio"] = gw_breakout_volume(rec["signal_date"], volumes[t])
        if rec.get("horizons") and opens is not None and t in getattr(opens, "columns", []) and t in getattr(closes, "columns", []) and not rec.get("needs_manual_review"):
            try:
                hz = trade_sim.gw_horizons(pd.DataFrame({"Open": opens[t], "Close": closes[t]}).dropna(), spy_bars, rec.get("fill_date"), today=today)
                rec["horizons"] = {**rec["horizons"], **{h: x for h, x in hz.items() if h in rec["horizons"]}}
            except Exception as e:
                print(f"[backtest] {t}: exec доходността на срок — неуспешно: {type(e).__name__}: {e}")
    # 03.11.2026 (т. 11): затворените записи на qm_breakout — 5-минутните бари на входния ден и R наново (симулацията е чиста функция на записа и баровете)
    for _, rec in qm_backfill:
        before = (rec.get("status"), rec.get("realized_r"), rec.get("realized_r_pess"))
        try:
            _resolve_qm_record(rec, opens, highs, lows, closes, spy_bars, today)
        except Exception as e:
            print(f"[backtest] {rec['ticker']}: 5-минутните бари назад — неуспешно: {type(e).__name__}: {e}")
            continue
        if isinstance(rec.get("intraday"), dict):
            print(f"[backtest] qm_breakout {rec['ticker']} {rec['fill_date']}: назад с 5-минутни бари — {before[0]} R {before[1]} / {before[2]} (opt / pess) → "
                  f"{rec.get('status')} R {rec.get('realized_r') if rec.get('realized_r') is not None else rec.get('current_r')}")


def _fetch_current_prices(tickers: list[str]) -> dict[str, float]:
    """
    Batch fetch на последната налична Close цена за списък тикъри (за
    unrealized % на отворените позиции). Graceful: провал на целия fetch
    или на конкретен тикър → просто липсва в резултата, не гърми.
    """
    if not tickers:
        return {}
    try:
        data = yf.download(tickers, period="5d", progress=False, auto_adjust=False)
    except Exception as e:
        print(f"[backtest] current price fetch failed за {tickers}: {e}")
        return {}
    if data is None or data.empty:
        return {}

    closes = _normalize_price_columns(data, tickers, ("Close",)).get("Close")
    if closes is None:
        return {}

    out: dict[str, float] = {}
    for t in tickers:
        if t not in getattr(closes, "columns", []):
            continue
        series = closes[t].dropna()
        if len(series):
            out[t] = float(series.iloc[-1])
    return out


def _fetch_closes_on_or_before(items: list[tuple[str, str]]) -> dict[tuple[str, str], float]:
    """
    Последният Close на или ПРЕДИ дадена дата — за mark-to-market на изтекли позиции
    (tracker_switch). items = [(тикър, ISO дата)], резултат {(тикър, дата): Close}. Един batch
    за всички. Graceful: провал на fetch-а или липсващ тикър → просто липсва в резултата.
    """
    if not items:
        return {}
    tickers = sorted({t for t, _ in items})
    dates = [dt.date.fromisoformat(d) for _, d in items]
    lo, hi = min(dates) - dt.timedelta(days=10), max(dates) + dt.timedelta(days=1)   # end е изключителен
    try:
        data = yf.download(tickers, start=lo.isoformat(), end=hi.isoformat(), progress=False, auto_adjust=False)
    except Exception as e:
        print(f"[backtest] close-on-date fetch failed за {tickers}: {e}")
        return {}
    if data is None or data.empty:
        return {}
    closes = _normalize_price_columns(data, tickers, ("Close",)).get("Close")
    if closes is None:
        return {}
    out: dict[tuple[str, str], float] = {}
    for t, d in items:
        if t not in getattr(closes, "columns", []):
            continue
        series = closes[t].dropna()
        series = series[series.index <= pd.Timestamp(d)]
        if len(series):
            out[(t, d)] = float(series.iloc[-1])
    return out


# ──────────────────────────────────────────────────────────────────────────
# Публично API
# ──────────────────────────────────────────────────────────────────────────
def resolve_positions_only() -> None:
    """
    FIX 2026-09-17: САМО резолюция на живите позиции, без ingest — за да може
    да се извика РАНО в pipeline-а, преди каквото и да било да чете статусите.

    Потвърденият случай (17.09.2026): Track Record показа FITB и ONB като
    "stopped" на 16.09, докато COT секцията в СЪЩИЯ бриф ги описваше като
    "вече отворени позиции" (E-mini Russell 2000 и 2-Year Treasury тезите),
    с цитирани точни entry дати. Tracker-ът на диска сутринта наистина казваше
    "open" — стопът е настъпил по цените от 16.09, но е бил открит едва в
    днешния run (`late_discovery: true` в самите записи). UMBF, в същата теза
    и нерезолвиран днес, беше реферирана коректно — контролът, който показва,
    че проблемът е специфично при same-day резолюции.

    Причината беше чист ordering gap: COT контекстът се сглобяваше на main.py
    ред ~172 от _live_positions() (чете tracker-а ОТ ДИСКА), а резолюцията се
    случваше едва на ред ~273 в update_backtest_tracker(). 101 реда разлика,
    две секции в един бриф четат едно поле в две различни състояния.

    Разделянето е възможно, защото _resolve_open_positions() приема само
    tracker — не чете `action`. Свързаността с _ingest_new_positions() (който
    ИЗИСКВА `action`, наличен чак след apply_hard_rules()) беше по конвенция,
    не техническа.

    Мрежова цена: нула допълнителна. _RESOLVED_THIS_RUN гарантира, че
    update_backtest_tracker() по-късно не прави втори yf.download().

    ИЗВЪН ОБХВАТА, съзнателно: main.apply_hard_rules() (ред ~62) чете същия
    snapshot през свой собствен _live_positions() и след този фикс ще вижда
    вече резолвиран tracker — т.е. FITB/ONB биха могли да получат нов Action
    план вместо Watchlist с OPEN✓. Това е поправка, но и промяна в sizing
    поведението, която заслужава собствено обсъждане. Записана е като ОТДЕЛНА
    находка за следваща сесия; не се третира тук.

    Graceful: провал → tracker-ът на диска остава последното успешно състояние.
    """
    global _RESOLVED_THIS_RUN
    today = dt.date.today().isoformat()
    if _RESOLVED_THIS_RUN == today:
        return
    tracker = _load_tracker()
    try:
        drop_same_signal_phantoms(tracker)              # 19.12.2026 (пакет 19.12, А1): преди цените — фантомът не бива да получи числата на оригинала (YUM, 18.12)
        _resolve_open_positions(tracker)
        _save_tracker(tracker)
        _RESOLVED_THIS_RUN = today
        live = sum(1 for r in tracker.values() if r.get("status") in _LIVE_STATUSES)
        print(f"[backtest] ранна резолюция готова — {live} живи позиции остават")
    except Exception as e:
        print(f"[backtest] resolve_positions_only failed: {e}")


def resolve_catchup(tracker: dict, today: dt.date | None = None) -> list[str]:
    """
    19.12.2026 (пакет 19.12, А1): наваксаният пробив има вход в минала сесия, а ранната резолюция вече е минала — без това LSCC щеше да е „чака първата цена“ до следващия бриф.
    Резолвира САМО наваксаните записи без цена (малко теглене); LAST_RESOLUTION (здравната проверка) остава от общата резолюция. → ключовете.
    """
    global LAST_RESOLUTION
    today = today or dt.date.today()
    sub = {k: r for k, r in tracker.items() if isinstance(r, dict) and r.get("catchup") and r.get("status") == "pending" and str(r.get("entry_date") or "") < today.isoformat()}
    if not sub:
        return []
    keep = LAST_RESOLUTION
    try:
        _resolve_open_positions(sub, today)
        for k, r in sub.items():
            print(f"[backtest] наваксан: {k} — {r.get('status')}, вход {r.get('fill_price')} ({r.get('fill_date')}), сега {r.get('current_return_pct')}%")
    finally:
        LAST_RESOLUTION = keep
    return list(sub)


def update_backtest_tracker(today_action: list[dict] | None = None,
                            today_date: str | None = None, today_watchlist: list[dict] | None = None,
                            today_regime: str | None = None, today_qm: list[dict] | None = None,
                            today_glb_wish: list[dict] | None = None, today_glb_wish_high: list[dict] | None = None, today_context: dict | None = None) -> None:
    """
    Ingest на нови Action позиции (с дедупликация) + резолюция на живите. today_context (03.11.2026) — състоянието на пазара в деня на картата, записва се в новите записи.
    Провал някъде в средата → tracker-ът на диска остава последното успешно
    записано състояние (не презаписваме частично/счупено).

    today_action/today_date: днешният in-memory Action списък (main.py) —
    ingest-ва се директно, БЕЗ да чака утрешното файлово четене на
    data/{today}.json (виж FIX 2026-08-01 в _ingest_new_positions).
    today_watchlist/today_regime (пакет 1б): днешният Watchlist и режимът — buy-stop кандидатите се записват като отделна книга.
    """
    tracker = _load_tracker()
    LAST_SPINOFF_SKIPS.clear()
    try:
        _ingest_new_positions(tracker, today_action, today_date, today_watchlist, today_regime, today_qm, today_glb_wish, today_glb_wish_high, today_context)
        # FIX 2026-09-17: ако resolve_positions_only() вече е минал в този run,
        # не плащаме втори yf.download(). Днес ingest-натите позиции остават
        # нерезолвирани до утрешния run — доказуемо безвредно: позиция, влязла
        # днес, не може да е стопната по вчерашни дневни барове.
        if _RESOLVED_THIS_RUN == dt.date.today().isoformat():
            print("[backtest] резолюцията вече мина по-рано в този run — "
                  "пропускам втория price fetch")
            resolve_catchup(tracker)                                 # 19.12.2026 (пакет 19.12, А1): наваксаният запис — с цените си още днес
        else:
            _resolve_open_positions(tracker)
        stamp_fill_regime(tracker, LAST_DAY_REGIME)                 # 10.12.2026 (пакет 10.12, А3): режимът в деня на входа (LIVN — Cash при картата, Defensive при входа)
        stamp_renewals(tracker)                                        # 10.12.2026 (пакет 10.12, Б2): подновеният buy-stop на същото ниво (LLY 03.12 → 10.12)
        stamp_event_days(tracker, LAST_DAY_EVENTS)                     # 10.12.2026 (пакет 10.12, Б3): FOMC / CPI / NFP / PPI в деня на записа и на входа — само данни
        _save_tracker(tracker)
    except Exception as e:
        print(f"[backtest] update_backtest_tracker failed: {e}")


def _is_late_discovery(rec: dict) -> bool:
    """
    FIX 2026-09-25: резолюцията е открита ПО-КЪСНО от първия възможен run.

    Дотук беше `discovered_date != resolution_date` — и беше вярно за ВСЯКА
    резолюция. Брифът е в 05:30 UTC, преди US отваряне, затова пазарно събитие
    от ден D най-рано се вижда в run-а на следващия работен ден (потвърдено:
    0 от 14 резолюции с discovered == resolution). Измерено в историята на
    "Резолюции тази седмица": 17 True, 6 без поле, нула False — маркерът
    "открито със закъснение" стоеше на всичко и не казваше нищо.

    Сега закъснение = открито СЛЕД първия работен ден след събитието. Това
    покрива и изтичане, паднало в уикенд (срок събота 03.10 → първи run
    понеделник 05.10 → навреме), и нормален стоп (петък → понеделник, вторник →
    сряда — навреме). Реални закъснения остават маркирани — напр. MNST (стоп
    09.09, открит след split корекцията на 24.09) или пропуснат run.
    """
    disc, res = rec.get("discovered_date"), rec.get("resolution_date")
    if not disc or not res:
        return False
    try:
        from src import sessions                      # 19.10.2026 (Н1): първата СЕСИЯ след резолюцията (стоп 25.11 → открит 27.11 след Thanksgiving — навреме)
        d = sessions.next_session(dt.date.fromisoformat(res))
        return dt.date.fromisoformat(disc) > d
    except ValueError:
        return False


def _wilson_ci_pct(wins: int, n: int, z: float = 1.96) -> list[float] | None:
    """95% интервал на Wilson за дял (в %), None без наблюдения."""
    if not n:
        return None
    p = wins / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / d
    return [round(100 * (c - h), 1), round(100 * (c + h), 1)]


def pending_buystop_by_ticker() -> dict[str, dict]:
    """
    Пакет 1б (б): тикър → ЧАКАЩИЯТ запис на buy-stop книгата (status "pending"; при няколко — най-скорошният по entry_date). Чисто локално четене на tracker-а без мрежа;
    ползва се само за ПОКАЗВАНЕ — картата в Watchlist казва прозореца на записа ("валиден до 09.10, от 05.10"), а не плаваща рамка от днес. Всяка грешка → {}.
    """
    try:
        return latest_by_ticker([r for r in book_records(CATEGORY_BUYSTOP, statuses=("pending",))
                                 if r.get("ticker") and r.get("entry_date") and r.get("valid_through")])
    except Exception as e:
        print(f"[backtest] чакащите buy-stop записи не се прочетоха: {type(e).__name__}: {e}")
        return {}


def live_tickers() -> list[str]:
    """
    13.10.2026 (spinoff_watch): тикърите с ЖИВ запис (pending / open / trailing) във всички книги по приоритет — Action, buy-stop, qm_breakout, "GLB по Уиш" (последната расте до стотици;
    при изчерпан бюджет за EDGAR остават последни). Чисто локално четене; всяка грешка → [].
    """
    try:
        order = {CATEGORY_ACTION: 0, CATEGORY_BUYSTOP: 1, CATEGORY_QM: 2, CATEGORY_GLB_WISH_HIGH: 3, CATEGORY_GLB_WISH: 4}
        live = [(order.get(record_category(r), 4), r["ticker"]) for r in book_records(None, statuses=LIVE, method=None) if r.get("ticker")]
        return list(dict.fromkeys(t for _, t in sorted(live)))
    except Exception as e:
        print(f"[backtest] живите тикъри не се прочетоха: {type(e).__name__}: {e}")
        return []


def qm_open_marks(cards: list[dict], today: str, tracker: dict | None = None) -> int:
    """
    22.10.2026 (етап 4): QM карта на тикър с ЖИВ запис в книгата qm_breakout отпреди днес → card["book_open"] = {since, price, status} — както OPEN✓ при CANSLIM. Новото ниво не е нов
    вход (_is_continuation не прави втори запис). Реално на 22.10: RVTY с ново ниво $159.48, а в книгата — вход $158.00 на 21.10. Връща броя маркирани; всяка грешка → 0.
    """
    try:
        live = latest_by_ticker([r for r in book_records(CATEGORY_QM, statuses=LIVE, tracker=tracker) if r.get("ticker") and (r.get("entry_date") or "") < today])
        n = 0
        for c in cards or []:
            r = live.get(c.get("ticker"))
            if r:
                # 20.11.2026 (пакет 20.11, т. 4): „OPEN“ — само при реален вход (fill_date); иначе „в книгата · чака пробив“; първоначалното ниво и денят му — за „ниво от ДД.ММ X → днес Y“
                wd = (r.get("window_days") or [{}])[0]
                c["book_open"] = {"since": r.get("fill_date") or r.get("entry_date"), "price": r.get("fill_price") or r.get("buy_stop"), "status": r.get("status"),
                                  "filled": bool(r.get("fill_date")), "level0": wd.get("buy_stop") or r.get("buy_stop"), "level0_date": wd.get("date") or r.get("entry_date"),
                                  "stop": r.get("stop_loss") if r.get("fill_date") else None}           # 04.12.2026 (Б6): стопът на позицията — за плочката „в позиция“
                n += 1
        return n
    except Exception as e:
        print(f"[backtest] qm_open_marks: {type(e).__name__}: {e}")
        return 0


def live_buystop_by_ticker() -> dict[str, dict]:
    """
    Картата в Watchlist чете СЪСТОЯНИЕТО на жив запис от buy-stop книгата: pending (чака пробив), open (задействан), trailing (след частична продажба на 2R). Тикър с жив запис не е нов
    кандидат — картата казва какво вече е станало ("задействан на 05.10 по $194.59 …"), вместо "чака пробив" (EXPD: High 195.32 на 05.10 над buy-stop 194.59, а картата от 06.10 пак чакаше пробив).
    При няколко записа за тикъра — най-скорошният по entry_date. Чисто локално четене; всяка грешка → {}.
    """
    try:
        return latest_by_ticker([r for r in book_records(CATEGORY_BUYSTOP, statuses=LIVE)
                                 if r.get("ticker") and r.get("entry_date") and not (r["status"] == "pending" and not r.get("valid_through"))])
    except Exception as e:
        print(f"[backtest] живите buy-stop записи не се прочетоха: {type(e).__name__}: {e}")
        return {}


STATUS_LABELS_OTHER = {"deal_closed": "приключила сделка — извън статистиката"}     # 10.12.2026 (пакет 10.12, Б1)


def other_statuses(records: list[dict], counted: set) -> list[dict]:
    """
    10.12.2026 (пакет 10.12, Б1): записите, които не влизат в нито един брой на реда (чакат / отворени / затворени / не се задействаха / над тавана) — по статус, с тикърите.
    Buy-stop: „Записани: 30“, а сборът — 29: ROKU 20.10 („deal_closed“ — сделката приключи 09.11, записът е извън статистиката). counted — статусите, които редът брои. Чиста функция.
    """
    by: dict = {}
    for r in records:
        st = r.get("status")
        if st in counted or r.get("realized_r") is not None:
            continue
        g = by.setdefault(st, {"status": st, "label": STATUS_LABELS_OTHER.get(st, f"статус „{st}“"), "n": 0, "tickers": []})
        g["n"] += 1
        g["tickers"].append(f"{r.get('ticker')} {str(r.get('entry_date') or '')[8:10]}.{str(r.get('entry_date') or '')[5:7]}")
    return sorted(by.values(), key=lambda g: -g["n"])


# 10.12.2026 (пакет 10.12, Б2): „същото ниво“ и разстоянието — config.RENEWAL_LEVEL_TOL_PCT / RENEWAL_MAX_GAP_SESSIONS


def renewal_links(records: list[dict]) -> dict:
    """
    10.12.2026 (пакет 10.12, Б2): подновен buy-stop — нов запис за същия тикър на същото ниво (±RENEWAL_LEVEL_TOL_PCT), след като предишният прозорец изтече без вход
    (not_triggered) и до RENEWAL_MAX_GAP_SESSIONS сесии след края му. LLY: 03.12 ($1475.25, до 09.12) → 10.12 ($1475.25, до 16.12). → {(тикър, ден на новия): (тикър, ден на предишния)}.
    Чиста функция (NYSE сесии — sessions).
    """
    from src import sessions
    by: dict = {}
    for r in records:
        by.setdefault(r.get("ticker"), []).append(r)
    out = {}
    for t, lst in by.items():
        lst = sorted(lst, key=lambda r: str(r.get("entry_date")))
        for a, b in zip(lst, lst[1:]):
            try:
                if a.get("status") != "not_triggered" or not a.get("buy_stop") or not b.get("buy_stop") or not a.get("valid_through"):
                    continue
                if abs(b["buy_stop"] / a["buy_stop"] - 1) * 100 > config.RENEWAL_LEVEL_TOL_PCT:
                    continue
                d, end = sessions.next_session(dt.date.fromisoformat(str(a["valid_through"])[:10])), dt.date.fromisoformat(str(b["entry_date"])[:10])
                gap = 0
                while d < end and gap <= config.RENEWAL_MAX_GAP_SESSIONS:
                    d, gap = sessions.next_session(d), gap + 1
                if gap <= config.RENEWAL_MAX_GAP_SESSIONS:
                    out[(t, str(b["entry_date"])[:10])] = (t, str(a["entry_date"])[:10])
            except (TypeError, ValueError, ZeroDivisionError):
                continue
    return out


def stamp_renewals(tracker: dict) -> int:
    """10.12.2026 (Б2): "renewal_of" ("ТИКЪР ДАТА" на предишния запис) върху подновените buy-stop записи. Идемпотентно. → броят нови."""
    recs = [r for r in (tracker or {}).values() if isinstance(r, dict) and record_category(r) == CATEGORY_BUYSTOP]
    n = 0
    for (t, d), (_, pd_) in renewal_links(recs).items():
        for r in recs:
            if r.get("ticker") == t and str(r.get("entry_date"))[:10] == d and r.get("renewal_of") != f"{t} {pd_}":
                r["renewal_of"] = f"{t} {pd_}"
                n += 1
    return n


def renewal_counts(records: list[dict]) -> dict:
    """
    11.12.2026 (пакет 11.12, Б2 — решение от 10.12, въпрос 8: без таван, но „подновен N пъти“): за всеки подновен запис — колко пъти е подновен сетъпът до него
    и денят на първия запис във веригата (по renewal_links). LLY 10.12 → {"n": 1, "first": "2026-12-03"}; верига A → B → C → C: {"n": 2, "first": A}.
    → {(тикър, ден): {"n", "first"}}. Чиста функция.
    """
    links = renewal_links(records)
    out = {}
    for k in links:
        n, cur = 0, k
        while cur in links and n <= len(links):                                    # n ≤ броя връзки — пазач срещу цикъл
            cur, n = links[cur], n + 1
        out[k] = {"n": n, "first": cur[1]}
    return out


def renewal_summary(records: list[dict]) -> dict:
    """
    10.12.2026 (Б2): „не се задействаха“ по СЕТЪП — прозорецът, подновен на същото ниво, не е отделен неуспех: веригата се брои веднъж, по последния запис.
    → {"not_triggered_setups", "chains": [{ticker, dates, level, last_status}]}. Чиста функция.
    """
    links = renewal_links(records)
    prev_of_next = {v: k for k, v in links.items()}
    key = lambda r: (r.get("ticker"), str(r.get("entry_date"))[:10])
    by_key = {key(r): r for r in records}
    nt_setups = sum(1 for r in records if r.get("status") == "not_triggered" and key(r) not in prev_of_next)
    chains = []
    for r in sorted(records, key=lambda r: str(r.get("entry_date"))):
        k = key(r)
        if k in links or k not in prev_of_next:
            continue                                                                  # само началата на веригите
        seq = [k]
        while seq[-1] in prev_of_next:
            seq.append(prev_of_next[seq[-1]])
        last = by_key.get(seq[-1]) or {}
        chains.append({"ticker": k[0], "dates": [f"{d[8:10]}.{d[5:7]}" for _, d in seq], "level": r.get("buy_stop"), "last_status": last.get("status")})
    return {"not_triggered_setups": nt_setups, "chains": chains}


def get_buystop_summary() -> dict:
    """
    Пакет 1б: обобщение на ОТДЕЛНАТА книга "buystop" (Watchlist buy-stop кандидати) — не е препоръка и не е позиция. Чисто локално четене
    (без мрежа; текущи цени не се теглят). Win rate (с интервал на Wilson), медианата на R, сравнението със SPY и разбивката по режим се
    попълват чак при поне config.BUYSTOP_MIN_CLOSED_FOR_WINRATE ЗАТВОРЕНИ записа (stats_visible); дотогава — само броят и средният R.
    "Не се задействаха" е важна част от картината (кандидат, чиято цена не пробива pivot в прозореца), затова се показва като дял от
    записите с приключил прозорец. Редовете носят also_action, когато тикърът е и в Action книгата (застъпване на интервалите на двата записа).
    Празен/изключен → {} / нулеви стойности, никога грешка.
    """
    if not config.TRACK_BUYSTOP:
        return {}
    tracker = _load_tracker()
    records_all = book_records(CATEGORY_BUYSTOP, tracker=tracker)
    records = [r for r in records_all if not is_cash_fill(r)]                  # 11.12.2026 (пакет 11.12, Б1): входовете в Cash — отделна статистика; в списъците остават
    # "и Action": същият тикър е и в Action книгата — интервалите [entry_date, resolution_date | ∞) на двата записа се застъпват. Action записи,
    # които никога не са станали позиция (не се задействаха / над тавана), не се броят. Книгите са независими — отметката НЕ слива статистиките.
    action_by_ticker = book_intervals(CATEGORY_ACTION, tracker, trade_sim.NOT_A_POSITION)

    def _also_action(r: dict) -> bool:
        return overlaps(r, action_by_ticker)

    rn_counts = renewal_counts(records_all)                                     # 11.12.2026 (пакет 11.12, Б2): „подновен N пъти“

    by_status: dict = {}
    for r in records:
        by_status[r.get("status")] = by_status.get(r.get("status"), 0) + 1
    closed = [r for r in records if r.get("realized_r") is not None]
    triggered = [r for r in records if r.get("fill_date")]
    not_triggered = by_status.get("not_triggered", 0)
    skipped = by_status.get("skipped_extended", 0) + by_status.get("invalid_risk", 0)
    window_done = len(triggered) + not_triggered + skipped
    min_closed = config.BUYSTOP_MIN_CLOSED_FOR_WINRATE
    visible = len(closed) >= min_closed
    rs = sorted(r["realized_r"] for r in closed)
    wins = sum(1 for x in rs if x > 0)

    spy_compare = None
    cmp_recs = [r for r in closed if r.get("return_pct") is not None and r.get("spy_return_pct") is not None]
    if visible and cmp_recs:
        n_c = len(cmp_recs)
        avg_ret = sum(r["return_pct"] for r in cmp_recs) / n_c
        avg_spy = sum(r["spy_return_pct"] for r in cmp_recs) / n_c
        spy_compare = {"n": n_c, "avg_return_pct": round(avg_ret, 2), "avg_spy_pct": round(avg_spy, 2),
                       "avg_alpha_pct": round(avg_ret - avg_spy, 2),
                       "beat_spy_pct": round(sum(1 for r in cmp_recs if r["return_pct"] > r["spy_return_pct"]) / n_c * 100, 1)}

    by_regime: dict = {}
    for r in records:
        g = by_regime.setdefault(r.get("regime") or "н/д", {"records": 0, "closed": 0, "_rs": []})
        g["records"] += 1
        if r.get("realized_r") is not None:
            g["closed"] += 1
            g["_rs"].append(r["realized_r"])
    for g in by_regime.values():
        rs_g = g.pop("_rs")
        g["avg_r"] = round(sum(rs_g) / len(rs_g), 2) if (visible and rs_g) else None
    by_tier = tier_groups(records)                                        # 27.11.2026 (уикенд пакет, т. 14)

    def _row(r: dict) -> dict:
        return {"ticker": r["ticker"], "entry_date": r["entry_date"], "status": r.get("status"), "buy_stop": r.get("buy_stop"),
                "max_chase": r.get("max_chase"), "stop_loss": r.get("stop_loss"), "target_1": r.get("target_1"),
                "valid_through": r.get("valid_through"), "fill_date": r.get("fill_date"), "fill_price": r.get("fill_price"),
                "current_r": r.get("current_r"), "regime": r.get("regime"), "fill_regime": r.get("fill_regime"), "also_action": _also_action(r), "spinoff_note": r.get("spinoff_note"),
                "renewal_of": r.get("renewal_of"),                                                                                    # 10.12.2026 (Б2)
                **({"renewals": x["n"], "renewal_first": x["first"]} if (x := rn_counts.get((r.get("ticker"), str(r.get("entry_date"))[:10]))) else {}),   # 11.12.2026 (Б2)
                "fill_risk_pct": r.get("fill_risk_pct"), "fill_target_r": r.get("fill_target_r"),          # 06.11.2026 (т. 1): реалният риск при входа
                "pre_reaction": r.get("pre_reaction"), "market_gap": r.get("market_gap"),                                                     # 06.11.2026 (т. 4)
                "entry_volume_ratio": r.get("entry_volume_ratio"), "entry_volume_half": half_session(r.get("fill_date")), "entry_volume_vday": volume_day(r.get("fill_date")), "deal": r.get("deal"),
                "tier": r.get("tier"),                                                                     # 19.11.2026 (т. 7): нивото на картата („CANSLIM“ / „Тренд без ръст“)
                "cash_fill": is_cash_fill(r)}                                                              # 11.12.2026 (Б1): етикет „Cash“

    live = sorted((_row(r) for r in records_all if r.get("status") in _RESOLVABLE_STATUSES), key=lambda x: (x["entry_date"], x["ticker"]))     # 11.12.2026 (Б1): и входовете в Cash
    recent = sorted(({**_row(r), "resolution_date": r.get("resolution_date"), "resolution": r.get("status"),
                      "realized_r": r.get("realized_r"), "exit": exit_info(r)} for r in records_all if r.get("realized_r") is not None),          # 11.12.2026 (А1): цената и причината на изхода
                    key=lambda x: (x["resolution_date"] or "", x["ticker"]), reverse=True)[:10]
    return {
        "enabled": True, "records": len(records),
        "pending": by_status.get("pending", 0), "open": by_status.get("open", 0) + by_status.get("trailing", 0),
        "closed": len(closed), "triggered": len(triggered), "not_triggered": not_triggered, "skipped": skipped,
        "other": other_statuses(records, {"pending", "open", "trailing", "not_triggered", "skipped_extended", "invalid_risk"}),     # 10.12.2026 (Б1): сборът = „Записани“
        "renewals": renewal_summary(records),                                                     # 10.12.2026 (Б2): подновените на същото ниво — по сетъп
        "also_action": sum(1 for r in records if _also_action(r)),
        "not_triggered_pct": round(100 * not_triggered / window_done, 1) if window_done else None,
        "avg_realized_r": round(sum(rs) / len(rs), 2) if rs else None,
        "min_closed": min_closed, "stats_visible": visible,
        "wins": wins if visible else None, "losses": (len(rs) - wins) if visible else None,
        "win_rate_pct": round(100 * wins / len(rs), 1) if visible else None,
        "win_ci_pct": _wilson_ci_pct(wins, len(rs)) if visible else None,
        "median_realized_r": round((rs[len(rs) // 2] if len(rs) % 2 else (rs[len(rs) // 2 - 1] + rs[len(rs) // 2]) / 2), 2) if visible else None,
        "spy_compare": spy_compare, "by_regime": by_regime, "by_tier": by_tier, "live": live, "recent": recent,
        "needs_review": sum(1 for r in records if r.get("needs_manual_review")),          # 13.10: отделяне след входа
        "by_fill_regime": fill_regime_groups(records, visible),                                   # 11.12.2026 (А2): по режима при входа
        "fill_risk": fill_risk_block(records),                            # 06.11.2026 (т. 1)
        "deal_closed": deal_closed_block(records),                        # 09.11.2026 (ROKU)
        "entry_volume": entry_volume_groups(records, visible),            # 20.10.2026 (етап 3, т. 1): денят на входа затвори с обем ≥ 1.5× / не
        "pre_reaction": pre_reaction_block(records, "realized_r"), "market_gap": market_gap_block(records, "realized_r"),        # 06.11.2026 (т. 4)
        "events": events_block(records, "realized_r"),                    # 26.10.2026 (етап 4б, т. 2): с и без "deal" / "event"
        "cash_fills": cash_fills_block(records_all, "realized_r"),        # 11.12.2026 (пакет 11.12, Б1): входовете в Cash — отделно
    }


TIER_LABELS = {"canslim": "CANSLIM", "trend": "Тренд без ръст", "no_eps": "EPS: няма данни", None: "без ниво (записи отпреди 17.11)"}


def fill_regime_groups(records: list[dict], visible: bool = True) -> dict:
    """
    11.12.2026 (пакет 11.12, А2): записите С ВХОД по режима в деня на входа (fill_regime; без него — „н/д“) → {режим: {filled, closed, avg_r}}. „По режим на деня
    на картата“ брои CSX (картата 27.11 в Cash, вход 02.12 в Defensive) към Cash; тук — към Defensive. avg_r — само при visible. Чиста функция.
    """
    out: dict = {}
    for r in records:
        if not r.get("fill_date") or label_of(r):                              # 17.12.2026 (пакет 17.12, В2): сделка / събитие — извън, както „обемът потвърди“
            continue                                                           # (17.12: ROKU — 16 тук срещу 15 във всички други редове)
        g = out.setdefault(r.get("fill_regime") or "н/д", {"filled": 0, "closed": 0, "_rs": []})
        g["filled"] += 1
        if r.get("realized_r") is not None:
            g["closed"] += 1
            g["_rs"].append(r["realized_r"])
    for g in out.values():
        rs_g = g.pop("_rs")
        g["avg_r"] = round(sum(rs_g) / len(rs_g), 2) if (visible and rs_g) else None
    return out


def tier_groups(records: list[dict]) -> dict:
    """
    27.11.2026 (уикенд пакет, т. 14): buy-stop книгата по нивото на картата при записа (CANSLIM / Тренд без ръст; полето е от 17.11 — по-старите „без ниво“) → {етикет: {records,
    triggered (с вход), closed, avg_r (затворените), wins}}. Записите извън статистиката (приключила сделка) — вън. Чиста функция.
    """
    out: dict = {}
    for r in records:
        if r.get("status") == DEAL_CLOSED:
            continue
        g = out.setdefault(TIER_LABELS.get(r.get("tier"), str(r.get("tier"))), {"records": 0, "triggered": 0, "closed": 0, "_rs": []})
        g["records"] += 1
        g["triggered"] += 1 if r.get("fill_date") else 0
        if r.get("realized_r") is not None:
            g["closed"] += 1
            g["_rs"].append(r["realized_r"])
    for g in out.values():
        rs = g.pop("_rs")
        g["avg_r"] = round(sum(rs) / len(rs), 2) if rs else None
        g["wins"] = sum(1 for x in rs if x > 0)
    order = list(TIER_LABELS.values())
    return dict(sorted(out.items(), key=lambda kv: order.index(kv[0]) if kv[0] in order else 99))


def qm_before_rule(rec: dict) -> float | None:
    """
    Запис от книгата qm_breakout, направен ПРЕДИ правилото "нивото най-много QM_MAX_DIST_ADR × ADR над затварянето" (датата на брифа < config.QM_MAX_DIST_RULE_FROM) и с ниво по-далеч от границата → разстоянието в ADR,
    иначе None. Смята се от съхранените полета (buy_stop, signal_price, adr) със същата формула като скенера (pct_to_trigger ÷ ADR, 2 знака) — записът не се променя и не се трие; get_qm_summary го държи
    извън статистиката. Липсващи/неверни полета → None (не се изключва нищо по догадка).
    """
    try:
        if rec.get("entry_date") is None or not config.QM_MAX_DIST_RULE_FROM or rec["entry_date"] >= config.QM_MAX_DIST_RULE_FROM:
            return None
        lvl, px, adr = float(rec["buy_stop"]), float(rec["signal_price"]), float(rec["adr"])
        if not (lvl > 0 and px > 0 and adr > 0):
            return None
        dist = round((lvl / px - 1) * 100 / adr, 2)
        return dist if dist > config.QM_MAX_DIST_ADR + 1e-9 else None
    except (KeyError, TypeError, ValueError):
        return None


def _avg_pct(recs: list[dict], key: str, fallback: str | None = None) -> float | None:
    """Средна доходност в % на сделка (12.10.2026: до R в книгата qm_breakout); fallback — полето, ако key липсва (pess = opt, когато денят не затваря под входа)."""
    xs = [r.get(key) if r.get(key) is not None else (r.get(fallback) if fallback else None) for r in recs]
    xs = [x for x in xs if isinstance(x, (int, float))]
    return round(sum(xs) / len(xs), 2) if xs else None


def get_qm_summary() -> dict:
    """
    Qullamaggie: обобщение на ОТДЕЛНАТА книга "qm_breakout" (отделна стратегия — измерване, не препоръка). Чисто локално четене (без мрежа). Win rate (интервал на Wilson), медианата на R и
    сравнението със SPY — чак при ≥ config.QM_MIN_CLOSED_FOR_WINRATE затворени записа; дотогава само броят и средният R (и за двете граници на стопа на входния ден: opt и pess).
    03.11.2026 (т. 11): записите с 5-минутни бари (r_basis "5m") имат ЕДИН R (R_pess = R); closed_5m / closed_bounds казват колко са всеки вид.
    Редовете носят отметка also_action / also_buystop, когато тикърът е и в Action / buy-stop книгата (застъпване на интервалите). Изключено → {}.
    """
    if not config.TRACK_QM:
        return {}
    tracker = _load_tracker()
    all_records = book_records(CATEGORY_QM, tracker=tracker)
    before_rule = [(r, qm_before_rule(r)) for r in all_records]
    dups = [r for r in all_records if r.get("duplicate_of")]                 # 19.11.2026 (т. 6): отбелязаните дубликати — извън статистиката (пазят се в tracker-а)
    records_all = [r for r, d in before_rule if d is None and not r.get("duplicate_of")]   # записите "преди правилото за 1×ADR" са извън статистиката (пазят се в tracker-а)
    records = [r for r in records_all if not is_cash_fill(r)]                  # 11.12.2026 (пакет 11.12, Б1): входовете в Cash (GKOS 23.11) — отделна статистика; в списъците остават
    act = book_intervals(CATEGORY_ACTION, tracker, trade_sim.NOT_A_POSITION)
    bst = book_intervals(CATEGORY_BUYSTOP, tracker, trade_sim.NOT_A_POSITION)

    by_status: dict = {}
    for r in records:
        by_status[r.get("status")] = by_status.get(r.get("status"), 0) + 1
    closed = [r for r in records if r.get("status") in trade_sim.QM_TERMINAL and r.get("realized_r") is not None]
    triggered = [r for r in records if r.get("fill_date")]
    not_trig = by_status.get("not_triggered", 0)
    skipped = by_status.get("skipped_extended", 0) + by_status.get("skipped_adr", 0) + by_status.get("invalid_risk", 0)
    window_done = len(triggered) + not_trig + skipped
    min_closed = config.QM_MIN_CLOSED_FOR_WINRATE
    visible = len(closed) >= min_closed
    ro = sorted(r["realized_r"] for r in closed)
    rp = sorted((r.get("realized_r_pess") if r.get("realized_r_pess") is not None else r["realized_r"]) for r in closed)
    wins = sum(1 for x in ro if x > 0)
    wins_p = sum(1 for x in rp if x > 0)
    med = lambda xs: round((xs[len(xs) // 2] if len(xs) % 2 else (xs[len(xs) // 2 - 1] + xs[len(xs) // 2]) / 2), 2)
    cmp_recs = [r for r in closed if r.get("return_pct") is not None and r.get("spy_return_pct") is not None]
    spy_compare = None
    if visible and cmp_recs:
        n_c = len(cmp_recs)
        ar = sum(r["return_pct"] for r in cmp_recs) / n_c
        asp = sum(r["spy_return_pct"] for r in cmp_recs) / n_c
        spy_compare = {"n": n_c, "avg_return_pct": round(ar, 2), "avg_spy_pct": round(asp, 2), "avg_alpha_pct": round(ar - asp, 2),
                       "beat_spy_pct": round(sum(1 for r in cmp_recs if r["return_pct"] > r["spy_return_pct"]) / n_c * 100, 1)}
    by_regime: dict = {}
    for r in records:
        g = by_regime.setdefault(r.get("regime") or "н/д", {"records": 0, "closed": 0, "_rs": []})
        g["records"] += 1
        if r in closed:
            g["closed"] += 1
            g["_rs"].append(r["realized_r"])
    for g in by_regime.values():
        x = g.pop("_rs")
        g["avg_r"] = round(sum(x) / len(x), 2) if (visible and x) else None

    def _risk_adr(r: dict) -> float | None:
        """12.10.2026: рискът на входа (вход − low на входния ден) в ADR; None без вход/данни. Само показване."""
        f, st, a = r.get("fill_price"), r.get("stop_loss"), r.get("adr")
        if not all(isinstance(x, (int, float)) for x in (f, st, a)) or f <= 0 or a <= 0:
            return None
        return round((f - st) / f * 100 / a, 2)

    def _row(r: dict) -> dict:
        ra = _risk_adr(r)
        return {"ticker": r["ticker"], "entry_date": r["entry_date"], "status": r.get("status"), "trigger": r.get("buy_stop"), "adr": r.get("adr"),
                "expected_stop": r.get("expected_stop"), "stop_loss": r.get("stop_loss"), "fill_date": r.get("fill_date"), "fill_price": r.get("fill_price"),
                "current_r": r.get("current_r"), "regime": r.get("regime"), "fill_regime": r.get("fill_regime"), "trail_ma": r.get("trail_ma"),
                "risk_adr": ra, "tight_risk": ra is not None and ra < config.QM_R_RISK_FLOOR_ADR,          # 12.10: флаг — R е смятан от пода 0.25×ADR (ELF 09.10: 0.09×ADR)
                "return_pct": r.get("return_pct"), "return_pct_pess": r.get("return_pct_pess"),           # 12.10: доходност в % до R
                "pre_reaction": r.get("pre_reaction"), "market_gap": r.get("market_gap"),                                                       # 06.11.2026 (т. 4)
                "spinoff_note": r.get("spinoff_note"),                                                       # 13.10: предстоящо отделяне
                "deal": r.get("deal"),                                                                       # 26.10: цел на придобиване
                "r_basis": r.get("r_basis"), "entry_time": (r.get("intraday") or {}).get("entry_time") if isinstance(r.get("intraday"), dict) else None,   # 03.11.2026 (т. 11)
                "stopped_intraday": r.get("how") == "stop_intraday", "intraday_status": r.get("intraday_status"),
                "backdated": r.get("backdated"),                                                             # 04.11.2026 (прегледът): записан със задна дата
                **qm_fill_level(r),                                                                          # 10.12.2026 (пакет 10.12, В10): нивото на деня на входа
                "window": [d.get("date") for d in r.get("window_days") or []] if len(r.get("window_days") or []) > 1 else None,     # 19.11.2026 (т. 6): прозорецът
                "levels": [d.get("buy_stop") for d in r.get("window_days") or []] if len(r.get("window_days") or []) > 1 else None,
                "also_action": overlaps(r, act), "also_buystop": overlaps(r, bst), "cash_fill": is_cash_fill(r)}          # 11.12.2026 (Б1): етикет „Cash“
    live = sorted((_row(r) for r in records_all if r.get("status") in _RESOLVABLE_STATUSES), key=lambda x: (x["entry_date"], x["ticker"]))     # 11.12.2026 (Б1): и входовете в Cash
    recent = sorted(({**_row(r), "resolution_date": r.get("resolution_date"), "resolution": r.get("status"), "realized_r": r.get("realized_r"),
                      "realized_r_pess": r.get("realized_r_pess")} for r in records_all if r.get("status") in trade_sim.QM_TERMINAL and r.get("realized_r") is not None),
                    key=lambda x: (x["resolution_date"] or "", x["ticker"]), reverse=True)[:10]
    return {
        "enabled": True, "track_from": config.QM_TRACK_FROM or None, "records": len(records), "pending": by_status.get("pending", 0), "open": by_status.get("open", 0) + by_status.get("trailing", 0),
        "closed": len(closed), "triggered": len(triggered), "not_triggered": not_trig, "skipped": skipped,
        "not_triggered_pct": round(100 * not_trig / window_done, 1) if window_done else None,
        "also_action": sum(1 for r in records if overlaps(r, act)), "also_buystop": sum(1 for r in records if overlaps(r, bst)),
        "avg_realized_r": round(sum(ro) / len(ro), 2) if ro else None, "avg_realized_r_pess": round(sum(rp) / len(rp), 2) if rp else None,
        # 03.11.2026 (т. 11): колко от R са от 5-минутните бари (една стойност) и колко — с двете граници (5-минутните са изтекли / не се изтеглиха)
        "closed_5m": sum(1 for r in closed if r.get("r_basis") == "5m"), "closed_bounds": sum(1 for r in closed if r.get("r_basis") != "5m"),
        "triggered_5m": sum(1 for r in triggered if r.get("r_basis") == "5m"),
        "min_closed": min_closed, "stats_visible": visible,
        "wins": wins if visible else None, "losses": (len(ro) - wins) if visible else None, "win_rate_pct": round(100 * wins / len(ro), 1) if visible else None,
        "win_rate_pess_pct": round(100 * wins_p / len(rp), 1) if visible else None, "win_ci_pct": _wilson_ci_pct(wins, len(ro)) if visible else None,
        "median_realized_r": med(ro) if visible else None, "median_realized_r_pess": med(rp) if visible else None,
        "big_winners_5r": sum(1 for x in ro if x > 5) if visible else None,
        "spy_compare": spy_compare, "by_regime": by_regime, "live": live, "recent": recent, "tight_risk_adr": config.QM_R_RISK_FLOOR_ADR,
        "tight_risk": sum(1 for x in map(_risk_adr, records) if x is not None and x < config.QM_R_RISK_FLOOR_ADR),
        "avg_return_pct": _avg_pct(closed, "return_pct"), "avg_return_pct_pess": _avg_pct(closed, "return_pct_pess", "return_pct"),
        "needs_review": sum(1 for r in records if r.get("needs_manual_review")),
        "pre_reaction": pre_reaction_block(records, "realized_r"), "market_gap": market_gap_block(records, "realized_r"),        # 06.11.2026 (т. 4)
        "events": events_block(records, "realized_r"),                                                 # 26.10.2026 (етап 4б, т. 2)
        "cash_fills": cash_fills_block(records_all, "realized_r", lambda r: r.get("status") in trade_sim.QM_TERMINAL),    # 11.12.2026 (пакет 11.12, Б1)
        "before_rule": sum(1 for _, d in before_rule if d is not None), "max_dist_adr": config.QM_MAX_DIST_ADR, "rule_from": config.QM_MAX_DIST_RULE_FROM or None,
        "entry_rule_split": qm_entry_rule_split(records, visible), "entry_rule_from": config.QM_FIRST_BAR_RULE_FROM,          # 17.11.2026 (пакет 2, т. 3)
        "before_rule_rows": sorted(({"ticker": r["ticker"], "entry_date": r["entry_date"], "status": r.get("status"), "dist_adr": d} for r, d in before_rule if d is not None), key=lambda x: (x["entry_date"], x["ticker"])),
        # 19.11.2026 (т. 6): отбелязаните дубликати (поредни дни с карта, без вход) — извън статистиката, не изтрити
        "duplicates": len(dups), "duplicate_rows": sorted(({"ticker": r["ticker"], "entry_date": r["entry_date"], "status": r.get("status"), "of": r.get("duplicate_of")}
                                                           for r in dups), key=lambda x: (x["entry_date"], x["ticker"])),
        "one_record_from": config.QM_ONE_RECORD_FROM or None,
    }


def gw_exec_note(r: dict, today_iso: str) -> dict | None:
    """
    15.10.2026: затворен запис на "GLB по Уиш" без exec резултат — exec изходът е по отварянето на следващата сесия след затварянето под линията (trade_sim.simulate_glb_wish),
    а брифът е преди нея. {"date", "text"}: "изход по отварянето на 19.10 — днес" (сесията е днес — брифът е ПРЕДИ отварянето; числото идва в следващия бриф), "— утре" за сесия след днес,
    "— чака данни" за сесия преди днес без резултат. Иначе None. 19.10.2026: до тогава сесията ДНЕС се показваше "утре" (PLTR, MSFT, A — под линията на 16.10, изход по отварянето на 19.10).
    """
    if r.get("return_pct_exec") is not None or not r.get("resolution_date"):
        return None
    try:
        d = setup_rules.session_window(dt.date.fromisoformat(r["resolution_date"]) + dt.timedelta(days=1), 1)[0].isoformat()
    except (ValueError, TypeError):
        return None
    when = "днес" if d == today_iso else ("утре" if d > today_iso else "чака данни")
    return {"date": d, "text": f"изход по отварянето на {d[8:10]}.{d[5:7]} — {when}"}


def get_glb_wish_summary(category: str = CATEGORY_GLB_WISH) -> dict:
    """
    GLB по Уиш: обобщение на ОТДЕЛНАТА книга "glb_wish" (буквалното правило на Wish, без нашите филтри — измерване, не препоръка). Чисто локално четене (без мрежа). Доходност в % (няма стоп → няма R) на две граници:
    literal (вход и изход на затварянето) и exec (отварянето на следващата сесия), спрямо SPY за същите дати. Записите с резултат са затворените (изход по линията / изтекли след
    config.GLB_WISH_MAX_HOLD_SESSIONS) И отворените по mark-to-market — само затворените биха били структурно негативни (изходът по линията е загуба по построение). 26.10.2026 (етап 4б, т. 3): без
    % печеливши, интервал и медиана; средната доходност на всички записи, доходността 5/10/20 сесии след входа спрямо SPY (horizons) и сравнението по тип / режим на един срок. Алфата се
    попълва чак при >= config.GLB_WISH_MIN_ENTRIES_FOR_STATS такива записа (затворените и отворените се показват ОТДЕЛНО: closed_result / open_result и групите); дотогава — броят и средната доходност. Редовете носят отметка also_action / also_buystop / also_qm. Изключено → {}.
    """
    high = category == CATEGORY_GLB_WISH_HIGH                                     # 21.10.2026: "GLB по Уиш" (линия по High) или close книгата (архив от GLB_WISH_HIGH_TRACK_FROM)
    if not (config.TRACK_GLB_WISH_HIGH if high else config.TRACK_GLB_WISH):
        return {}
    tracker = _load_tracker()
    records_all = book_records(category, tracker=tracker)
    awaiting = [r for r in records_all if awaiting_data(r)]                     # 17.12.2026 (пакет 17.12, А6): вход след последния бар — „чака данни“, извън броя
    records_all = [r for r in records_all if not awaiting_data(r)]
    records = [r for r in records_all if not is_cash_fill(r)]                  # 11.12.2026 (пакет 11.12, Б1): входовете в Cash (12 в „GLB по Уиш“) — отделна статистика; в списъците остават
    stop = config.GLB_WISH_HIGH_TRACK_FROM if (config.TRACK_GLB_WISH_HIGH and not high) else ""
    reps = repeat_marks(records_all)                                              # 04.12.2026 (Б4)
    act = book_intervals(CATEGORY_ACTION, tracker, trade_sim.NOT_A_POSITION)
    bst = book_intervals(CATEGORY_BUYSTOP, tracker, trade_sim.NOT_A_POSITION)
    qmb = book_intervals(CATEGORY_QM, tracker, trade_sim.QM_NOT_A_POSITION)

    by_status: dict = {}
    for r in records:
        by_status[r.get("status")] = by_status.get(r.get("status"), 0) + 1
    with_result = [r for r in records if r.get("status") in ("open",) + trade_sim.GW_TERMINAL and r.get("return_pct") is not None]
    line_exit = [r for r in with_result if r["status"] == "line_exit"]
    expired = [r for r in with_result if r["status"] == "expired"]
    open_res = [r for r in with_result if r["status"] == "open"]
    closed_res = line_exit + expired                                        # затворени: изход по линията ИЛИ изтекли по нашия таван (оценка по затварянето му)
    min_n = config.GLB_WISH_MIN_ENTRIES_FOR_STATS
    visible = len(with_result) >= min_n
    avg = lambda xs: round(sum(xs) / len(xs), 2) if xs else None

    # 26.10.2026 (етап 4б, т. 3 — решение от 26.10): без % печеливши, интервал и медиана — затворените по линията са загуби по построение (вход над линията, изход под нея), затова
    # "печеливши 40.7%" беше делът на отворените. Остават средната доходност на всички записи (отворените по текуща цена) и алфата; добавени — доходността 5/10/20 сесии след входа
    def stats(group: list[dict]) -> dict:
        rl = [r["return_pct"] for r in group]
        re_ = [r["return_pct_exec"] for r in group if r.get("return_pct_exec") is not None]
        al = [r["alpha_pct"] for r in group if r.get("alpha_pct") is not None]
        ae = [r["alpha_pct_exec"] for r in group if r.get("alpha_pct_exec") is not None]
        return {"n": len(group), "avg_return_pct": avg(rl), "avg_return_pct_exec": avg(re_), "n_exec": len(re_),
                "avg_alpha_pct": avg(al) if visible else None, "avg_alpha_pct_exec": avg(ae) if visible else None}

    valid = [r for r in records if r.get("status") not in trade_sim.GW_NOT_A_POSITION and r.get("status") != DEAL_CLOSED]      # 09.11.2026: приключила сделка — извън статистиката

    def horizons(group: list[dict]) -> dict:
        """Доходността h сесии след входа (literal, независимо от изхода) и SPY за същите дати — средно по записите, на които срокът е минал."""
        out = {}
        for h in config.GLB_WISH_HORIZONS:
            xs = [(r.get("horizons") or {}).get(str(h)) for r in group]
            xs = [x for x in xs if x and x.get("ret") is not None]
            sp = [x["spy"] for x in xs if x.get("spy") is not None]
            al = [x["alpha"] for x in xs if x.get("alpha") is not None]
            xe = [x for x in xs if x.get("ret_exec") is not None]                  # 03.11.2026 (т. 15, 6): exec — от отварянето на следващата сесия (трябва ret_exec в записа)
            out[str(h)] = {"n": len(xs), "avg_ret": avg([x["ret"] for x in xs]), "avg_spy": avg(sp), "avg_alpha": avg(al),
                           "n_exec": len(xe), "avg_ret_exec": avg([x["ret_exec"] for x in xe]), "avg_spy_exec": avg([x["spy_exec"] for x in xe if x.get("spy_exec") is not None]),
                           "avg_alpha_exec": avg([x["alpha_exec"] for x in xe if x.get("alpha_exec") is not None])}
            ab = [a for a in (beta_alpha((r.get("horizons") or {}).get(str(h)), r.get("beta")) for r in group) if a is not None]     # 10.12.2026 (Б4): алфа с бета
            bs_ = [r["beta"] for r in group if r.get("beta") is not None and beta_alpha((r.get("horizons") or {}).get(str(h)), r.get("beta")) is not None]
            out[str(h)].update(n_beta=len(ab), avg_alpha_beta_exec=avg(ab), avg_beta=avg(bs_))
            # 11.12.2026 (пакет 11.12, Б4): методът до числото — β по срок (медиана, мин., макс.) и разлагането „доходност − β × SPY = алфа“ върху СЪЩИТЕ записи
            # (тези с бета); β × SPY се показва като разликата на закръглените — числата на реда се събират точно (отклонението от истинското средно ≤ 0.01 п.п.)
            xb = [((r.get("horizons") or {}).get(str(h)), r["beta"]) for r in group
                  if r.get("beta") is not None and beta_alpha((r.get("horizons") or {}).get(str(h)), r.get("beta")) is not None]
            if xb:
                bsorted = sorted(b for _, b in xb)
                ret_b = avg([x["ret_exec"] for x, _ in xb])
                out[str(h)].update(beta_med=round(statistics.median(bsorted), 2), beta_min=bsorted[0], beta_max=bsorted[-1],
                                   avg_ret_beta_exec=ret_b, avg_beta_spy_exec=round(ret_b - avg(ab), 2))
        return out

    # 23.11.2026 (пакет 23.11, т. 9): срокове и сравнението по тип / режим — без записите от сделки (цел на придобиване: цената следва офертата — CART на 23.11 беше единственият с 20 сесии)
    is_deal = lambda r: bool(r.get("deal")) or r.get("status") == DEAL_CLOSED
    hz = horizons([r for r in valid if not is_deal(r)])
    deals_out = sum(1 for r in records if is_deal(r))
    H = str(config.GLB_WISH_COMPARE_HORIZON)
    visible_h = hz.get(H, {}).get("n", 0) >= min_n

    def by_key(key_fn):
        """26.10.2026 (т. 3): сравнението по тип / режим — на ЕДИН срок (GLB_WISH_COMPARE_HORIZON сесии след входа), не средното на записи с различна давност."""
        out: dict = {}
        for r in records:
            g = out.setdefault(key_fn(r) or "н/д", {"records": 0, "_x": []})
            g["records"] += 1
            x = (r.get("horizons") or {}).get(H)
            if r in valid and not is_deal(r) and x and x.get("ret") is not None:
                g["_x"].append(x)
        for g in out.values():
            x = g.pop("_x")
            g["n"] = len(x)
            g["avg_ret"] = avg([v["ret"] for v in x]) if visible_h else None
            g["avg_alpha"] = avg([v["alpha"] for v in x if v.get("alpha") is not None]) if visible_h else None
            g["avg_ret_exec"] = avg([v["ret_exec"] for v in x if v.get("ret_exec") is not None]) if visible_h else None        # 03.11.2026 (т. 15, 6)
            g["avg_alpha_exec"] = avg([v["alpha_exec"] for v in x if v.get("alpha_exec") is not None]) if visible_h else None
        return out

    def _row(r: dict) -> dict:
        return {"ticker": r["ticker"], "entry_date": r["entry_date"], "signal_date": r.get("signal_date"), "status": r.get("status"), "glb_type": r.get("glb_type"), "regime": r.get("regime"),
                "fill_regime": r.get("fill_regime"), "fill_date": r.get("fill_date"),                                                        # 10.12.2026 (А3): режимът при входа
                "line": r.get("line_used") or r.get("line"), "fill_price": r.get("fill_price"), "last_close": r.get("last_close"), "current_return_pct": r.get("current_return_pct"),
                "dist_to_line_pct": r.get("dist_to_line_pct"), "hold_sessions": r.get("hold_sessions"),
                "also_action": overlaps(r, act), "also_buystop": overlaps(r, bst), "also_qm": overlaps(r, qmb), "spinoff_note": r.get("spinoff_note"),
                "pre_reaction": r.get("pre_reaction"), "market_gap": r.get("market_gap"),                                                       # 06.11.2026 (т. 4)
                "earnings_gap": r.get("earnings_gap"),                                                       # 04.12.2026 (А10): пробив с гап от отчета
                "repeat": reps.get(id(r)),                                                                   # 04.12.2026 (Б4): пореден пробив на тикъра
                "deal": r.get("deal"),                                                                       # 26.10.2026: цел на придобиване
                # 03.11.2026 (разходката, т. 15): компактната таблица — обемът на пробива, вход по отварянето и доходността exec (реалистичната); literal остава в данните
                "breakout_volume_ratio": r.get("breakout_volume_ratio"), "months_unpenetrated": r.get("months_unpenetrated"),
                "breakout_half": half_session(r.get("signal_date")), "breakout_vday": volume_day(r.get("signal_date")),     # 22.12.2026 (Е5)                                         # 04.12.2026 (Б2): пробив в съкратена сесия
                "fill_exec_date": r.get("fill_exec_date"), "fill_exec_price": r.get("fill_exec_price"), "return_pct": r.get("return_pct"), "return_pct_exec": r.get("return_pct_exec"),
                "resolution_date": r.get("resolution_date"), "exec_note": gw_exec_note(r, today_iso) if r.get("status") in trade_sim.GW_TERMINAL else None,
                "needs_review": bool(r.get("needs_manual_review")), "cash_fill": is_cash_fill(r)}          # 11.12.2026 (Б1): етикет „Cash“
    today_iso = dt.date.today().isoformat()
    live_all = sorted((r for r in records_all if r.get("status") in ("open", "pending")), key=lambda r: (r["entry_date"], r["ticker"]), reverse=True)     # 11.12.2026 (Б1): и входовете в Cash
    live = [_row(r) for r in live_all[:15]]
    recent = sorted(({**_row(r), "resolution_date": r.get("resolution_date"), "resolution": r.get("status"), "return_pct": r.get("return_pct"), "return_pct_exec": r.get("return_pct_exec"),
                      "alpha_pct": r.get("alpha_pct"), "exec_note": gw_exec_note(r, today_iso)}
                     for r in records_all if r.get("status") in trade_sim.GW_TERMINAL and r.get("return_pct") is not None),
                    key=lambda x: (x["resolution_date"] or "", x["ticker"]), reverse=True)[:10]
    return {
        "enabled": True, "category": category, "track_from": (config.GLB_WISH_HIGH_TRACK_FROM if high else config.GLB_WISH_TRACK_FROM) or None, "archived_from": stop or None,
        "max_hold_sessions": config.GLB_WISH_MAX_HOLD_SESSIONS or None, "records": len(records),
        # 06.11.2026 (пакет 05–06.11, т. 11): независимите дни на сигнала — „21 записа · 8 дни“: 14 от първите 20 записа бяха от два дни (04.11 и 29.10), т.е. почти едно и също наблюдение
        "days": len({str(r.get("signal_date") or r.get("entry_date"))[:10] for r in records if r.get("signal_date") or r.get("entry_date")}),
        "tickers": len({r.get("ticker") for r in records if r.get("ticker")}),           # 22.10.2026: „N записа / M тикъра“ — повторните входове (MSFT ×2) се виждат до прага за статистика
        "result_tickers": len({r.get("ticker") for r in with_result if r.get("ticker")}),
        "pending": by_status.get("pending", 0), "open": by_status.get("open", 0), "line_exit": by_status.get("line_exit", 0), "expired": by_status.get("expired", 0), "invalid": by_status.get("invalid_signal", 0),
        "awaiting": [{"ticker": r["ticker"], "entry_date": r["entry_date"]} for r in sorted(awaiting, key=lambda r: (r["entry_date"], r["ticker"]))],     # 17.12.2026 (А6)
        "with_result": len(with_result), "closed_result": len(closed_res), "open_result": len(open_res), "min_entries": min_n, "stats_visible": visible,
        "also_action": sum(1 for r in records if overlaps(r, act)), "also_buystop": sum(1 for r in records if overlaps(r, bst)), "also_qm": sum(1 for r in records if overlaps(r, qmb)),
        "all": stats(with_result), "closed_group": stats(closed_res), "line_exit_group": stats(line_exit), "expired_group": stats(expired), "open_group": stats(open_res),
        "horizons": hz, "compare_horizon": int(H), "horizons_visible": visible_h,                  # 26.10.2026 (етап 4б, т. 3)
        "beta_method": {"sessions": config.GW_BETA_SESSIONS, "min_returns": config.GW_BETA_MIN_RETURNS},          # 11.12.2026 (пакет 11.12, Б4): методът — на страницата
        "horizon_min_n": config.GLB_WISH_HORIZON_MIN_N, "horizon_deals_excluded": deals_out,        # 23.11.2026 (т. 9): „малко данни (N)“; без записите от сделки
        "pre_reaction": pre_reaction_block(with_result, "return_pct_exec"), "market_gap": market_gap_block(with_result, "return_pct_exec"),                          # 06.11.2026 (т. 4)
        # 04.12.2026 (А10): пробивите с гап от отчета — всички записи (и чакащите първата цена, SAIC 04.12), средното — по записите с резултат
        "earnings_gap": earnings_gap_block(records, "return_pct_exec", with_result),
        "first_breakout": first_breakout_block(records, "return_pct_exec", with_result),                # 04.12.2026 (Б4): първи пробив на тикър срещу повторните
        "events": events_block(with_result, "return_pct_exec"),                                      # 26.10.2026 (етап 4б, т. 2): с и без "deal" / "event"; 03.11.2026 (т. 15, 6): exec
        "horizons_rest": horizons([r for r in valid if not label_of(r)]) if any(label_of(r) for r in valid) else None,
        "by_type": by_key(lambda r: r.get("glb_type")), "by_regime": by_key(lambda r: r.get("regime")),
        "live": live, "live_total": len(live_all), "recent": recent, "needs_review": sum(1 for r in records if r.get("needs_manual_review")),
        # 03.11.2026 (разходката, т. 13–15): всички записи — една компактна таблица (живите първи, после затворените по дата на изхода); отворените и чакащите — по тип,
        # под своя списък карти (Classic / Momentum)
        "cash_fills": cash_fills_block(records_all, "return_pct_exec", lambda r: r.get("status") in ("open",) + trade_sim.GW_TERMINAL),    # 11.12.2026 (пакет 11.12, Б1)
        "rows": [_row(r) for r in live_all] + [_row(r) for r in sorted((r for r in records_all if r.get("status") not in ("open", "pending")),
                                                                       key=lambda r: (r.get("resolution_date") or "", r["ticker"]), reverse=True)],
        "open_by_type": {t: [_row(r) for r in live_all if (r.get("glb_type") or "н/д") == t] for t in sorted({(r.get("glb_type") or "н/д") for r in live_all})},
    }


def is_cash_fill(r: dict) -> bool:
    """
    11.12.2026 (пакет 11.12, Б1 — решение от 10.12, отворен въпрос 4): вход в ден с режим Cash (fill_regime — по сутрешния бриф на деня на входа). От 23.11 в Cash
    картите са „Cash — без нови входове“, но чакащ buy-stop / ниво от по-ранна карта може да се изпълни в такъв ден (CROX: картата 20.11 в Defensive, вход 27.11
    в Cash). Записът остава в книгата с етикет „Cash“; статистиката му е отделна (cash_fills_block), извън основната.
    """
    return bool(r.get("fill_date")) and r.get("fill_regime") == "Cash"


def cash_fills_block(records: list[dict], value_key: str, closed_fn=None) -> dict | None:
    """
    11.12.2026 (пакет 11.12, Б1): входовете в режим Cash — редовете (тикър, вход, статус, стойност: резултатът или текущата) и ОТДЕЛНАТА статистика: затворени,
    средно value_key, печеливши. value_key — "realized_r" (Action / buy-stop / QM) или "return_pct_exec" (GLB по Уиш — отворените по текуща цена, както основната).
    closed_fn(rec) → дали записът е с резултат (по подразбиране — value_key не е None). Без такива входове → None. Чиста функция.
    """
    lab = sorted((r for r in records or [] if is_cash_fill(r)), key=lambda r: (r.get("fill_date") or "", r.get("ticker") or ""))
    if not lab:
        return None
    done = closed_fn or (lambda r: r.get(value_key) is not None)
    res = [r for r in lab if done(r) and r.get(value_key) is not None]
    rows = []
    for r in lab:
        v = r.get(value_key)
        if v is None:
            v = r.get("current_r") if value_key == "realized_r" else r.get("current_return_pct")
        rows.append({"ticker": r.get("ticker"), "fill_date": r.get("fill_date"), "fill_price": r.get("fill_price"), "status": r.get("status"),
                     "regime": r.get("regime"), "value": v, "closed": r in res})
    vals = [r[value_key] for r in res]
    return {"n": len(lab), "rows": rows, "value": value_key, "n_result": len(vals),
            "avg": round(sum(vals) / len(vals), 2) if vals else None, "wins": sum(1 for x in vals if x > 0)}


def trend_excluded_rows(recs: list[dict]) -> list[dict]:
    """04.12.2026 (А2): записите в Action с ниво „Тренд без ръст“ — за реда „Извън статистиката на Action“. Чиста функция."""
    return sorted(({"ticker": r.get("ticker"), "entry_date": r.get("entry_date"), "fill_date": r.get("fill_date"), "fill_price": r.get("fill_price") or r.get("entry_price"),
                    "status": r.get("status"), "current_r": r.get("current_r"), "realized_r": r.get("realized_r")} for r in recs or []),
                  key=lambda x: x.get("entry_date") or "")


def trend_excluded_text(rows: list[dict] | None) -> str | None:
    """„Извън статистиката на Action — ниво „Тренд без ръст“ (от 04.12 не е Action): OMC · вход 01.12 $89.79 · отворен, +0.4R“. Чиста функция."""
    if not rows:
        return None
    st = {"open": "отворен", "trailing": "отворен (трейлинг)", "pending": "чака buy-stop", "not_triggered": "не се задейства"}
    parts = []
    for r in rows:
        d = r.get("fill_date") or r.get("entry_date") or ""
        s = f"{r['ticker']} · вход {d[8:10]}.{d[5:7]}" + (f" ${r['fill_price']:.2f}" if isinstance(r.get("fill_price"), (int, float)) else "")
        s += " · " + st.get(r.get("status"), r.get("status") or "?")
        r_ = r.get("realized_r") if r.get("realized_r") is not None else r.get("current_r")
        parts.append(s + (f", {r_:+.1f}R" if isinstance(r_, (int, float)) else ""))
    return "Извън статистиката на Action — ниво „Тренд без ръст“ (от 04.12 не е Action, само наблюдение): " + "; ".join(parts) + "."


def get_backtest_summary() -> dict:
    """
    Обобщение за dashboard-а. "Win" = всякакъв терминален изход с
    realized_r > 0 (не само чист target_hit — trailing_stop_exit и
    expired_in_trail може да имат частичен положителен R). Празен/повреден
    tracker → нулеви стойности, никога грешка.

    Забележка: прави batch мрежова заявка (текущи цени за отворените
    позиции, за "open_positions"/unrealized %) — не е чисто локално четене
    от диска както преди. Провал на тази заявка е graceful (виж
    _fetch_current_prices) — не чупи останалата част на summary-то.
    """
    tracker = _load_tracker()
    # пакет 1, т.7: Track Record-ът е само v2; v1 записите (ако още са в tracker-а) са
    # извън статистиката — v1 е един архивен ред (виж по-долу и tracker_switch.py)
    records = book_records(CATEGORY_ACTION, tracker=tracker)   # пакет 1б: buy-stop книгата е отделна
    # 04.12.2026 (пакет 30.11–04.12, А2): „Тренд без ръст“ никога не е Action — записите от преди правилото (OMC_2026-12-01, вход $89.79) остават в книгата и се резолюират,
    # но са ИЗВЪН статистиката на Action (и извън отворените позиции); редът „Извън статистиката“ ги показва с нивото
    trend_recs = [r for r in records if r.get("tier") == "trend"]
    records = [r for r in records if r.get("tier") != "trend"]
    records_all = records                                                     # 11.12.2026 (пакет 11.12, Б1): входовете в Cash — отделна статистика; в списъците остават
    records = [r for r in records_all if not is_cash_fill(r)]

    resolved = [r for r in records if r.get("realized_r") is not None]
    total_resolved = len(resolved)
    wins = [r for r in resolved if r["realized_r"] > 0]
    losses = [r for r in resolved if r["realized_r"] <= 0]
    min_closed = config.TRACK_RECORD_MIN_CLOSED_FOR_WINRATE
    stats_visible = total_resolved >= min_closed             # С4 (10.10): win rate / win-loss / SPY — чак при ≥ min_closed затворени
    win_rate = round(len(wins) / total_resolved * 100, 1) if stats_visible else None
    avg_r = round(sum(r["realized_r"] for r in resolved) / total_resolved, 2) if total_resolved else 0.0

    by_status = {}
    for r in records:
        by_status[r.get("status")] = by_status.get(r.get("status"), 0) + 1

    # "recent" = само тази ISO седмица (пон-нед) — иначе стара резолюция може
    # да "залепне" в топ-10 с дни наред, ако няма нови след нея. Кумулативната
    # статистика по-горе (total_resolved/win_rate/avg_r/by_status) НЕ се
    # ресетва седмично — трупа се от началото на tracking-а.
    # FIX 2026-08-02 (точки 6/7/10): ключуване по resolution_date (историческа
    # дата по цените) пропускаше late-ingested резолюции — виж коментара в
    # _resolve_position за пълния механизъм (потвърдено на CAT_2026-06-19).
    # discovered_date (кога pipeline-ът РЕАЛНО е засякъл резолюцията) е
    # правилният сигнал за "тази седмица"; fallback към resolution_date за
    # записи отпреди този фикс (нямат новото поле — graceful, без миграция).
    today = dt.date.today()
    monday_this_week = (today - dt.timedelta(days=today.weekday())).isoformat()

    def _effective_date(r: dict) -> str:
        return r.get("discovered_date") or r["resolution_date"]

    recent_pool = [r for r in records_all
                  if r.get("status") not in _LIVE_STATUSES and r.get("resolution_date")
                  and _effective_date(r) >= monday_this_week]
    recent_pool.sort(key=_effective_date, reverse=True)
    recent = [{"ticker": r["ticker"], "entry_date": r["entry_date"], "resolution": r["status"],
              "resolution_date": r["resolution_date"], "realized_r": r.get("realized_r"),
              "exit": exit_info(r),                                                                  # 11.12.2026 (А1): цената и причината на изхода
              "cash_fill": is_cash_fill(r),                                                          # 11.12.2026 (Б1)
              # закъсняла резолюция (ingest-ната седмици след реалната пазарна дата) —
              # dashboard-ът може да го отбележи, вместо да изглежда като "прескочен" брояч.
              "late_discovery": _is_late_discovery(r)}
             for r in recent_pool[:20]]  # горен таван само като edge-case защита, не нормално поведение

    # Живи позиции + текуща цена (batch fetch) за unrealized % изгледа в dashboard-а.
    live_records = [r for r in records_all if r.get("status") in _LIVE_STATUSES]                  # 11.12.2026 (Б1): и входовете в Cash
    open_positions = []
    if live_records:
        tickers = sorted({r["ticker"] for r in live_records})
        prices = _fetch_current_prices(tickers)
        for r in live_records:
            entry_price = r.get("entry_price")
            cur = prices.get(r["ticker"])
            # FIX 2026-08-10: round(-0.04, 1) == -0.0 в Python — str(-0.0) е "-0.0",
            # а -0.0 >= 0 е True (IEEE 754), затова темплейтният "+" prefix logic
            # ("+" if pct >= 0 else "") произвежда "+-0.0%" (потвърдено живо: ROST
            # на 10.08.2026, unrealized_pct=-0.0 в реалния persisted JSON). "+ 0.0"
            # нормализира -0.0 → 0.0 на източника, не само козметично в темплейта.
            # FIX 2026-08-11: needs_manual_review означава entry_price е замразен
            # в предишна ценова скала (split-artifact, виж _unapplied_splits) —
            # unrealized_pct спрямо текущата (нова-скала) цена би бил също толкова
            # подвеждащ, колкото самата автоматична резолюция, която този флаг
            # съществува да предотврати. Потискаме изчислението, не само текста.
            needs_review = r.get("needs_manual_review")
            unrealized_pct = (round((cur - entry_price) / entry_price * 100, 1) + 0.0
                              if (cur is not None and entry_price and not needs_review) else None)
            if r.get("return_pct") is not None and not needs_review:
                # v2: претеглена с частичната продажба доходност (виж trade_sim); ако 50% са
                # продадени на целта, "цена спрямо входа" би подценила реалния резултат
                unrealized_pct = round(r["return_pct"], 1) + 0.0
            # FIX 2026-09-23: видим брояч за всичко, което остане във флаг —
            # дотук флагът нямаше нито срок, нито напомняне. Стари флагове без
            # `since` броят от датата на сплита.
            if needs_review:
                since = needs_review.get("since") or needs_review.get("split_date")
                try:
                    needs_review = {**needs_review, "frozen_days":
                                    (today - dt.date.fromisoformat(since)).days}
                except (TypeError, ValueError):
                    pass
            open_positions.append({
                "ticker": r["ticker"], "cash_fill": is_cash_fill(r),               # 11.12.2026 (Б1): етикет „Cash“
                # v2: показваме РЕАЛНИЯ вход (fill_date); entry_date е датата на препоръката
                "entry_date": r.get("fill_date") or r["entry_date"],
                "signal_date": r["entry_date"],
                "entry_price": entry_price,
                "current_price": round(cur, 2) if cur is not None else None,
                "unrealized_pct": unrealized_pct,
                "spy_return_pct": r.get("spy_return_pct"),
                "alpha_pct": r.get("alpha_pct"),
                "needs_manual_review": needs_review,
                "spinoff_note": r.get("spinoff_note"),                  # 13.10.2026: "предстои отделяне на ДД.ММ (запис ДД.ММ)"
                "deal": r.get("deal"),                                  # 26.10.2026 (етап 4б, т. 1): цел на придобиване
                "entry_volume_ratio": r.get("entry_volume_ratio"), "entry_volume_half": half_session(r.get("fill_date")), "entry_volume_vday": volume_day(r.get("fill_date")),      # 20.10.2026 (етап 3, т. 1): обемът на деня на входа
                "fill_risk_pct": r.get("fill_risk_pct"), "fill_target_r": r.get("fill_target_r"),       # 06.11.2026 (т. 1): реалният риск при входа
                "pre_reaction": r.get("pre_reaction"), "market_gap": r.get("market_gap"),                  # 06.11.2026 (т. 4)
                # FIX 2026-08-13: entry_date филтърът е премахнат — единен
                # recency праг за Case 1 И Case 2 (виж enrich.earnings_recap
                # docstring-а, дискусията 2026-08-13).
                "earnings_recap": enrich.earnings_recap(r["ticker"]),
            })
        open_positions.sort(key=lambda r: r["entry_date"])  # възходящо — най-старите първи

    # т.8: доходност спрямо SPY за СЪЩИТЕ периоди — само затворените позиции с R и с SPY данни
    cmp_recs = [r for r in records if r.get("realized_r") is not None
                and r.get("return_pct") is not None and r.get("spy_return_pct") is not None]
    spy_compare = None
    if cmp_recs and stats_visible:                           # С4: сравнението със SPY — същият праг
        n_c = len(cmp_recs)
        avg_ret = sum(r["return_pct"] for r in cmp_recs) / n_c
        avg_spy = sum(r["spy_return_pct"] for r in cmp_recs) / n_c
        spy_compare = {"n": n_c, "avg_return_pct": round(avg_ret, 2), "avg_spy_pct": round(avg_spy, 2),
                       "avg_alpha_pct": round(avg_ret - avg_spy, 2),
                       "beat_spy_pct": round(sum(1 for r in cmp_recs if r["return_pct"] > r["spy_return_pct"]) / n_c * 100, 1)}

    # v2: препоръки, които още чакат buy-stop (няма позиция, не е в статистиката)
    pending_positions = sorted(
        ({"ticker": r["ticker"], "entry_date": r["entry_date"], "buy_stop": r.get("buy_stop"),
          "max_chase": r.get("max_chase"), "valid_through": r.get("valid_through"),
          "stop_loss": r.get("stop_loss"), "target_1": r.get("target_1"), "spinoff_note": r.get("spinoff_note"), "pre_reaction": r.get("pre_reaction"), "market_gap": r.get("market_gap")}
         for r in records if r.get("status") == "pending"),
        key=lambda r: r["entry_date"])

    return {
        "trend_excluded": trend_excluded_rows(trend_recs),          # 04.12.2026 (А2)
        "cash_fills": cash_fills_block(records_all, "realized_r"),  # 11.12.2026 (пакет 11.12, Б1): входовете в Cash — отделно
        "total_resolved": total_resolved,
        # 08.10: колко Action сигнала са записани във v2 книгата от старта (всички статуси: чакащи, отворени, затворени, незадействани, прескочени) — за заглавието на секцията
        "action_signals": sum(1 for r in records if r.get("status") != DEAL_CLOSED),      # 10.11.2026: без „приключила сделка“ — ROKU 09.11 (фантомът след приключването) не е сигнал
        "min_closed": min_closed, "stats_visible": stats_visible,
        "win_rate_pct": win_rate,
        "wins": len(wins) if stats_visible else None,
        "losses": len(losses) if stats_visible else None,
        "stopped": by_status.get("stopped", 0),
        "trailing_stop_exit": by_status.get("trailing_stop_exit", 0),
        "expired_in_trail": by_status.get("expired_in_trail", 0),
        "expired": by_status.get("expired", 0),
        "still_open": by_status.get("open", 0),
        "trailing": by_status.get("trailing", 0),
        # v2: чакат buy-stop / прозорецът изтече без вход / над тавана за вход — не са
        # позиции и не влизат в win rate и средния R
        # т.4: колко позиции са минали през частична продажба на цел 1 и колко от "stopped"
        # са излезли на стопа ЧЕ СЛЕД нея (печалба по R, макар статусът да е "stopped")
        "partial_taken": sum(1 for r in records if r.get("partial_price") is not None),
        "stopped_after_partial": sum(1 for r in records if r.get("status") == "stopped"
                                     and r.get("partial_price") is not None),
        "pending": by_status.get("pending", 0),
        "methodology": {"version": methodology(), "switched_on": load_state().get("switched_on")},
        "spy_compare": spy_compare,
        "v1_archive": load_state().get("v1_stats"),
        "not_triggered": by_status.get("not_triggered", 0),
        "skipped_extended": by_status.get("skipped_extended", 0) + by_status.get("invalid_risk", 0),
        "pending_positions": pending_positions,
        "avg_realized_r": avg_r,
        "recent": recent,
        "open_positions": open_positions,
        "fill_risk": fill_risk_block(records),                            # 06.11.2026 (т. 1)
        "deal_closed": deal_closed_block(records),                        # 09.11.2026 (ROKU)
        "entry_volume": entry_volume_groups(records, stats_visible),      # 20.10.2026 (етап 3, т. 1): денят на входа затвори с обем ≥ 1.5× / не
        "pre_reaction": pre_reaction_block(records, "realized_r"), "market_gap": market_gap_block(records, "realized_r"),        # 06.11.2026 (т. 4)
        "events": events_block(records, "realized_r"),                    # 26.10.2026 (етап 4б, т. 2): с и без "deal" / "event"
    }


if __name__ == "__main__":
    update_backtest_tracker()
    summary = get_backtest_summary()
    print(json.dumps(summary, indent=2, ensure_ascii=False, default=str))

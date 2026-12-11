"""
Риск план на сетъп (Секция 3.7, пакет 1): вход, структурен стоп, цел 1 (2R) и хоризонт. БЕЗ размер на позицията (07.10.2026): брой акции, сума и риск в долари вече НЕ се смятат
и НЕ се публикуват — брифът е публичен и няма размер на сметка. Размерът се смята в браузъра на читателя (templates/sizing_core.js) от неговия баланс и риск, които стоят само в
localStorage на устройството му; тук остава `sizing_factor` (режимният фактор, Defensive ×0.5), защото е публичен и от режима, не лично число. Нивата за картата — src/trade_levels.py.
"""
from __future__ import annotations

import datetime as dt

import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
import config
from src import setup_rules


def position_plan_v2(row: dict, sizing_factor: float = 1.0, today=None) -> dict:
    """
    Пакет 1, т.3 (2026-10-03): план за ПОТВЪРДЕН пробив (виж setup_rules).

    Вход: buy-stop на pivot — ако инструментът отвори над него, изпълнението е по
    отварянето, но не по-високо от pivot +BUYABLE_ZONE_MAX_PCT% ("таван за вход").
    Референтният вход за стоп/цел е сигналният close (`price`), както в
    реплея — реалното изпълнение може да е по-високо в рамките на тавана.
    Стоп = най-ниският Low на последните STOP_STRUCT_LOOKBACK_BARS бара −buffer, но не
    повече от STOP_MAX_PCT% под входа. 06.11.2026 (т. 1): записът в книгите смята стопа и целта наново от РЕАЛНАТА цена на
    влизане (stop_rule "fill", trade_sim.fill_stop); stop_loss и target_1 тук са при референтния вход — за нивата на картата.
    Структурен риск над STOP_REJECT_STRUCT_RISK_PCT%
    → невалиден план ("твърде разтегнато", запасна проверка след setup_rules).
    Цел 1 = 2R (MIN_REWARD_RISK) за TARGET_PARTIAL_FRACTION от позицията; остатъкът —
    trailing под TRAIL_SMA_DAYS-дневната средна, стопът остава активен (виж trade_sim).

    Ключове: entry_range (зоната за покупка [buy-stop, таван]), entry_mid (планиращият вход), stop_loss, stop_basis, risk_per_share, sizing_factor,
    target_1, target_2, reward_risk, time_horizon. Без max_risk_usd/shares/total_investment/pct_of_portfolio — размерът е в браузъра (07.10.2026).
    """
    price, pivot = row.get("price"), row.get("pivot")
    if (not isinstance(price, (int, float)) or not isinstance(pivot, (int, float))
            or price <= 0 or pivot <= 0):
        return {"valid": False, "reason": "Няма цена/pivot за план."}
    entry_ref = round(float(price), 2)
    st = setup_rules.stop_levels(row.get("struct_low"), entry_ref)
    if st is None:
        return {"valid": False,
                "reason": f"Няма {config.STOP_STRUCT_LOOKBACK_BARS}-баров структурен low — стопът не може да се изчисли."}
    if st["too_wide"]:
        return {"valid": False, "reason": (
            f"Твърде разтегнато: структурният стоп е {st['struct_risk_pct']:.1f}% под входа "
            f"(> {config.STOP_REJECT_STRUCT_RISK_PCT:g}%).")}

    stop = st["stop"]
    risk_per_share = round(entry_ref - stop, 2)
    if risk_per_share <= 0:
        return {"valid": False, "reason": "Стоп над входа — структурата не позволява смислен план."}

    target1 = round(entry_ref + risk_per_share * config.MIN_REWARD_RISK, 2)
    risk_pct = risk_per_share / entry_ref * 100
    horizon = ("2–4 седмици" if risk_pct < 6 else
               "4–8 седмици" if risk_pct < 10 else "8–12 седмици")
    buy_stop = round(pivot, 2)
    chase = setup_rules.max_chase(pivot)
    stop_basis = setup_rules.stop_text(st["struct_stop"], entry_ref, stop)      # 06.11.2026 (т. 1); 11.12.2026 (пакет 11.12, В1): „структурен $X · 8% под входа $Y → стоп $Z“

    return {
        "valid": True,
        "method": "v2",
        "entry_range": [buy_stop, chase],
        "entry_mid": entry_ref,
        "buy_stop": buy_stop,
        "max_chase": chase,
        "stop_rule": "fill",                                                    # 06.11.2026 (т. 1): книгите — стоп и цел от реалния вход
        "valid_through": setup_rules.valid_through(today or dt.date.today()),
        "window_sessions": config.BUY_STOP_WINDOW_SESSIONS,
        "stop_loss": stop,
        "stop_basis": stop_basis,
        "stop_capped": st["stop_capped"],
        "struct_stop": st["struct_stop"],
        "struct_risk_pct": st["struct_risk_pct"],
        "risk_pct": round(risk_pct, 2),
        "risk_per_share": risk_per_share,
        "sizing_factor": sizing_factor,
        "target_1": target1,
        "target_1_fraction": config.TARGET_PARTIAL_FRACTION,
        "target_2": (f"остатъкът ({(1 - config.TARGET_PARTIAL_FRACTION) * 100:.0f}%): trailing под "
                     f"{config.TRAIL_SMA_DAYS}DMA след цел 1; стопът остава активен"),
        "reward_risk": config.MIN_REWARD_RISK,
        "time_horizon": horizon,
    }



def buy_stop_preview(row: dict, sizing_factor: float = 1.0, today=None) -> dict:
    """
    Пакет 2 (2026-10-05): план-преглед за Watchlist карта с buy-stop (кандидат под pivot) — стоп, риск % и цел 1 (2R) при
    ТЕКУЩИЯ sizing_factor на режима, както Action картата (без брой акции — той е в браузъра). Референтният вход е самото buy-stop ниво (pivot), не текущата цена
    под него — същото, с което setup_rules.classify_setup смята стопа и риска, затова stop/risk_pct съвпадат със setup.
    Няма buy-stop или няма валиден план (твърде разтегнато, без struct_low) → {"valid": False, "reason": ...}. Не променя класификацията.
    """
    setup = row.get("setup") or {}
    bs = setup.get("buy_stop")
    if not isinstance(bs, (int, float)) or bs <= 0:
        return {"valid": False, "reason": "Няма buy-stop ниво."}
    plan = position_plan_v2({**row, "price": bs}, sizing_factor, today)
    if not plan.get("valid"):
        return plan
    # 12.10.2026: прозорецът е на картата (setup_rules.apply_book_window: при чакащ запис — на ЗАПИСА, 5 сесии от първия ден), не нов от днес —
    # EXPD на 12.10: setup "до 15.10" (запис от 09.10), а plan_preview "до 16.10". Без записа двете са една и съща дата (valid_through(today)).
    return {**plan, "preview": True, "valid_through": setup.get("valid_through") or plan["valid_through"]}

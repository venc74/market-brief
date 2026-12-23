"""
20.11.2026 (пакет 20.11, т. 1): макро текстът — ШАБЛОН от кода, без AI. До 20.11 разказът беше AI (3–4 изречения, с проверки за числа, причини, твърдения, посока на RS) — след
поредица грешки (19.11: „по-агресивно затягане“, „хуситски атаки … в Червено море“; 18.11: „Иранските удари … изстреляха VIX“) AI текстът излиза от брифа. Остават „Нощта“,
„Топ теми“ (дословни заглавия) и 2–3 изречения от числата: SPY / QQQ за сесията и спрямо 52-седм. връх; колко сектора нагоре / надолу и кои водят / изостават по таблицата (по сила,
RS за 4 седм.); VIX и 10-годишната доходност. Липсва число → изречението го пропуска (не измисля). Чиста функция.
"""
from __future__ import annotations


def _dm(d: str | None) -> str:
    return f"{d[8:10]}.{d[5:7]}" if d and len(d) >= 10 else ""


def _lst(xs: list[str]) -> str:
    return ", ".join(xs[:-1]) + " и " + xs[-1] if len(xs) > 1 else (xs[0] if xs else "")


def sentences(day: dict | None, board: dict | None, macro: dict | None) -> list[str]:
    """→ 2–3 изречения (или по-малко, ако числата липсват). Реално, 20.11 (към 19.11): „На 19.11 SPY −1.96%, QQQ −2.19% за сесията; SPY е 8.1% под 52-седм. връх, QQQ — 15.1%.“ …"""
    out = []
    idx = (day or {}).get("indexes") or {}
    spy, qqq = idx.get("SPY") or {}, idx.get("QQQ") or {}
    when = _dm((day or {}).get("as_of"))
    from src.sector_layer import div_label                                       # 22.12.2026 (Е2): ex-дивидент — по цената, с дивидента в скоби
    parts = [f"{n} {x['chg_1d_pct']:+.2f}%" + (f" ({div_label(x['div'])})" if div_label(x.get("div")) else "") for n, x in (("SPY", spy), ("QQQ", qqq))
             if isinstance(x.get("chg_1d_pct"), (int, float))]
    if parts:
        s = (f"На {when} " if when else "") + ", ".join(parts) + " за сесията"
        hi = [f"{n} е {abs(x['from_high_pct']):.1f}% под 52-седм. връх" if x["from_high_pct"] < 0 else f"{n} е на 52-седм. връх"
              for n, x in (("SPY", spy), ("QQQ", qqq)) if isinstance(x.get("from_high_pct"), (int, float))]
        out.append(s + ("; " + ", ".join(hi) if hi else "") + ".")
    rows = [r for r in (board or {}).get("sectors") or [] if isinstance(r.get("chg_1d_pct"), (int, float))]
    if rows:
        up, down = sum(1 for r in rows if r["chg_1d_pct"] > 0), sum(1 for r in rows if r["chg_1d_pct"] < 0)
        rs = [r for r in rows if isinstance(r.get("rs_4w"), (int, float))]
        lead = [f"{r['etf']} (RS 4 седм. {r['rs_4w']:+.1f}, днес {r['chg_1d_pct']:+.1f}%)" for r in rs[:2]]
        lag = [f"{r['etf']} ({r['rs_4w']:+.1f}, днес {r['chg_1d_pct']:+.1f}%)" for r in rs[-2:][::-1]] if len(rs) > 3 else []
        # 23.11.2026 (пакет 23.11, т. 8): кой е на плюс — единственият („нагоре 1 от 11 (XLP +0.7%)“) или най-силният за деня; на 23.11 XLP +0.7% не се виждаше
        ups = sorted((r for r in rows if r["chg_1d_pct"] > 0), key=lambda r: -r["chg_1d_pct"])
        best = (f" ({ups[0]['etf']} {ups[0]['chg_1d_pct']:+.1f}%)" if len(ups) == 1 else
                f" (най-силен за деня: {ups[0]['etf']} {ups[0]['chg_1d_pct']:+.1f}%)" if ups else "")
        s = f"Секторите: нагоре {up} от {len(rows)}{best}, надолу {down}"
        if lead:
            s += f"; по таблицата водят {_lst(lead)}"
        if lag:
            s += f", най-слаби са {_lst(lag)}"
        out.append(s + ".")
    g = (macro or {}).get("global_signals") or {}
    vix, y10 = g.get("VIX") or {}, g.get("US10Y") or {}
    parts = []
    if isinstance(vix.get("value"), (int, float)):
        parts.append(f"VIX {vix['value']:.2f}" + (f" ({vix['chg_1d_pct']:+.1f}% за сесията)" if isinstance(vix.get("chg_1d_pct"), (int, float)) else ""))
    if isinstance(y10.get("value"), (int, float)):
        parts.append(f"10-годишната доходност {y10['value']:.2f}%" + (f" ({y10['chg_5d_bp']:+.1f} б.п. за 5 сесии)" if isinstance(y10.get("chg_5d_bp"), (int, float)) else ""))
    if parts:
        out.append(_lst(parts)[0].upper() + _lst(parts)[1:] + ".")
    return out


# ──────────────────────────────────────────────────────────────────────────
# 04.12.2026 (пакет 30.11–04.12, Б1): макрото — ЕДИН ФАКТ НА РЕД, числата са същите като в изреченията, ключовите — удебелени (дневната промяна на SPY / QQQ, колко сектора
# нагоре / надолу, VIX и 10Y). Ред = списък от части [текст, удебелено]. Изреченията (macro_brief) остават същите — за проверките и за стари брифове; страницата и имейлът
# показват редовете, когато ги има. Отрицателното число — с типографски минус „−“ (както в примера на Венци за 01.12).
# ──────────────────────────────────────────────────────────────────────────
_WD = ("понеделник", "вторник", "сряда", "четвъртък", "петък", "събота", "неделя")


def _n(x: float, fmt: str) -> str:
    return format(x, fmt).replace("-", "−")


def lines(day: dict | None, board: dict | None, macro: dict | None, today: str | None = None) -> list[list[list]]:
    """
    → редове: „Вчера (01.12)“ (или „Последната сесия (27.11, петък)“, когато сесията не е вчерашният ден), SPY, QQQ, сектори, водят, изостават, VIX · 10Y. Липсва число → редът го
    пропуска. Реално (брифът от 02.12): „SPY +0.84% · 5.1% под 52-седм. връх“, „Водят (RS 4 седм.): XLC +12.6 (днес +1.5%) · XLY +4.6 (днес +0.9%)“. Чиста функция.
    """
    import datetime as dt
    out: list[list[list]] = []
    as_of = (day or {}).get("as_of")
    if as_of:
        try:
            d = dt.date.fromisoformat(str(as_of)[:10])
            y = today and (dt.date.fromisoformat(str(today)[:10]) - d).days == 1
            ec = None
            try:
                from src import sessions
                ec = sessions.early_close(d)                                    # 27.11 — съкратена сесия (Б2): обемите за деня са непълни
            except Exception:
                pass
            asm = (day or {}).get("assembled") or {}
            out.append([["Вчера" if y or not today else "Последната сесия", True], [f" ({_dm(as_of)}" + ("" if y or not today else f", {_WD[d.weekday()]}") + ")"
                                                                                     + (f" · съкратена сесия до {ec} Ню Йорк" if ec else "")
                                                                                     + (f" · {' и '.join(sorted(asm))} — дневният бар е сглобен от 5-мин." if asm else "")
                                                                                     + (f"; секторите — към {_dm(day['sectors_as_of'])}" if asm and day.get("sectors_as_of") and day["sectors_as_of"] < as_of else ""), False]])
        except ValueError:
            pass
    for m in (day or {}).get("missed") or []:                                  # 17.12.2026 (пакет 17.12, А6): пропуснатата сесия — 17.12 казваше само „Вчера (16.12)“
        try:
            md = dt.date.fromisoformat(m["date"])
            ix = " · ".join(f"{k} {_n(v, '+.2f')}%" for k, v in (m.get("indexes") or {}).items() if k in ("SPY", "QQQ"))
            out.append([["Пропусната сесия", True], [f" ({_dm(m['date'])}, {_WD[md.weekday()]} — предишният бриф нямаше бара)" + (f": {ix}" if ix else ""), False]])
        except Exception:
            pass
    idx = (day or {}).get("indexes") or {}
    unc = next((x.get("unchecked") for x in idx.values() if isinstance(x, dict) and x.get("unchecked")), None)
    if unc:                                                                      # 23.12.2026 вечерта (gap-2312): денят след дупка — изрично, не тихо липсващ ред
        out.append([["Денят", True], [f" ({_dm((day or {}).get('as_of'))}): не е проверен — {unc}", False]])
    for name in ("SPY", "QQQ"):
        x = idx.get(name) or {}
        if not isinstance(x.get("chg_1d_pct"), (int, float)):
            continue
        ln = [[f"{name} ", False], [_n(x["chg_1d_pct"], "+.2f") + "%", True]]
        from src.sector_layer import div_label
        if div_label(x.get("div")):
            ln.append([f" ({div_label(x['div'])})", False])                    # 22.12.2026 (Е2): „SPY +1.15% (ex-дивидент $2.43 на 18.12 — с него +1.48%)“
        if isinstance(x.get("from_high_pct"), (int, float)):
            ln.append([f" · {abs(x['from_high_pct']):.1f}% под 52-седм. връх" if x["from_high_pct"] < 0 else " · на 52-седм. връх", False])
        out.append(ln)
    rows = [r for r in (board or {}).get("sectors") or [] if isinstance(r.get("chg_1d_pct"), (int, float))]
    if rows:
        up, down = sum(1 for r in rows if r["chg_1d_pct"] > 0), sum(1 for r in rows if r["chg_1d_pct"] < 0)
        flat = len(rows) - up - down
        ln = [["Сектори: ", False], [str(up), True], [" нагоре / ", False], [str(down), True], [" надолу", False]]
        if flat:
            ln.append([f" / {flat} без промяна", False])
        ups = sorted((r for r in rows if r["chg_1d_pct"] > 0), key=lambda r: -r["chg_1d_pct"])
        if len(ups) == 1:
            ln.append([f" · единственият нагоре {ups[0]['etf']} {_n(ups[0]['chg_1d_pct'], '+.1f')}%", False])
        elif ups:
            ln.append([f" · най-силен за деня {ups[0]['etf']} {_n(ups[0]['chg_1d_pct'], '+.1f')}%", False])
        out.append(ln)
        # 17.12.2026 (пакет 17.12, Б4): по RS за 4 седм. (до 17.12 — редът на картата, т.е. средното 4/12: XLC +8.8 липсваше във „Водят“, а XLP +0.9 беше там,
        # докато XLK със същите +0.9 беше в „Изостават“). „Изостават“ — само сектори с думата „изостава“ на картата; без такива — „Най-слаби (RS 4 седм.)“.
        rs = sorted((r for r in rows if isinstance(r.get("rs_4w"), (int, float))), key=lambda r: -r["rs_4w"])
        f = lambda r: f"{r['etf']} {_n(r['rs_4w'], '+.1f')} (днес {_n(r['chg_1d_pct'], '+.1f')}%)"
        if rs[:2]:
            out.append([["Водят (RS 4 седм.): ", False], [" · ".join(f(r) for r in rs[:2]), False]])
        if len(rs) > 3:
            lag = [r for r in rs[2:] if r.get("word") == "изостава"][::-1][:2]
            if lag:
                out.append([["Изостават (RS 4 седм.): ", False], [" · ".join(f(r) for r in lag), False]])
            else:
                out.append([["Най-слаби (RS 4 седм.): ", False], [" · ".join(f(r) for r in rs[-2:][::-1]), False]])
    g = (macro or {}).get("global_signals") or {}
    vix, y10 = g.get("VIX") or {}, g.get("US10Y") or {}
    ln = []
    def _at(x):                                                                    # 23.12.2026 (пакет 28.12, Г1): стойност не от сесията на брифа — с датата ѝ
        bd = str(x.get("bar_date") or "")[:10]
        return [f" (към {_dm(bd)})", False] if bd and as_of and bd != str(as_of)[:10] else None
    if isinstance(vix.get("value"), (int, float)):
        ln += [["VIX ", False], [f"{vix['value']:.2f}", True]]
        if isinstance(vix.get("chg_1d_pct"), (int, float)):
            ln.append([f" ({_n(vix['chg_1d_pct'], '+.1f')}%)", False])
        if _at(vix):
            ln.append(_at(vix))
    if isinstance(y10.get("value"), (int, float)):
        ln += [[" · " if ln else "", False], ["10Y ", False], [f"{y10['value']:.2f}%", True]]
        if _at(y10):
            ln.append(_at(y10))
        if isinstance(y10.get("chg_5d_bp"), (int, float)):
            ln.append([f" ({_n(y10['chg_5d_bp'], '+.1f')} б.п. за 5 сесии)", False])
    if ln:
        out.append([p for p in ln if p[0]])
    return out


def macro_brief(day: dict | None, board: dict | None, macro: dict | None, today: str | None = None) -> dict:
    """{"macro_brief": текстът, "source": "code", "sentences": N, "lines": редовете (Б1)} — на мястото на ai_macro (същият ключ за страницата и имейла)."""
    s = sentences(day, board, macro)
    return {"macro_brief": " ".join(s), "source": "code", "sentences": len(s), "lines": lines(day, board, macro, today)}

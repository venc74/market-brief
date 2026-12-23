"""
04.12.2026 (пакет 30.11–04.12, А1а): ГРУПОВОТО ДВИЖЕНИЕ НА ДЕНЯ — от цените, без AI. На 03.12 киберсигурността поведе пазара (NET, PANW, CRWD, ZS, OKTA, FTNT, FFIV +6–17%)
след изявлението на NSA / CISA / ONCD и осем компании за post-quantum криптиране (02.12 вечерта), а брифът (07:40 и 15:05) нямаше нито дума: Топ темите групират
собствени имена (общата дума „encryption“ е с малка буква), EP вижда само гапове ≥ 10%, а секторната карта — само „Киберсигурност (CIBR ↑)“ като ред.

Група = подиндустрия от универса (GICS Sub-Industry, data/universe.json) или наша карта (config.GROUP_THEMES — темите, които GICS разпръсква: киберсигурността е в Systems Software,
Application Software, Communications Equipment, Internet Services). Групата „се движи“, когато ≥ N имена са на ≥ P% в една посока И абсолютно, И спрямо SPY (иначе в ден като 23.11
(SPY +4.3%) изоставащите „падат“), и ≥ дял от имената с данни. Праговете — по данни (измерване 04.12 върху 23 сесии 03.11–04.12, реални 5-мин. и дневни бари от Yahoo):
  • премаркетът в 09:05 Ню Йорк (карето в 15:05): ≥ 5 имена, ≥ 5% — 14 задействания в 7 от 23 сесии (най-много 4 групи на ден); 03.12 — само киберсигурността, 8 имена +7.0…+9.2%;
  • предишната сесия (сутрешният бриф): ≥ 5 имена, ≥ 8%, ≥ 40% от групата — 10 задействания в 7 от 23 сесии (най-много 3 групи); 03.12 — само киберсигурността, 10 имена.
Под реда — заглавията от ПАЗАРНИЯ пул (не крипто), които съдържат тикъра / името на компания от движението или думите на темата. Чисти функции освен extra_closes().
"""
from __future__ import annotations

import re

import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
import config


_CRYPTO = re.compile(r"(?i)\b(?:bitcoin|crypto|cryptocurrenc\w*|ether(?:eum)?|stablecoins?|blockchain)\b")


def groups(industry: dict | None, universe: list | None = None) -> dict[str, dict]:
    """Групите: първо нашата карта (config.GROUP_THEMES), после подиндустриите от универса (само тикърите в него). → {име: {"tickers", "kind": "theme" | "gics", "words"}}."""
    out = {name: {"tickers": list(g.get("tickers") or []), "kind": "theme", "words": list(g.get("words") or [])} for name, g in (config.GROUP_THEMES or {}).items()}
    uni = set(universe) if universe else None
    for t, ind in (industry or {}).items():
        if ind and (uni is None or t in uni) and ind not in out:
            out.setdefault(f"gics:{ind}", {"tickers": [], "kind": "gics", "words": list((config.GROUP_WORDS or {}).get(ind) or []), "label": ind})["tickers"].append(t)   # 22.12.2026 (Д1): и речникът
    return out


def theme_tickers() -> list[str]:
    """Всички тикъри от нашата карта — добавят се към тегленето (NET, ZS и др. са извън универса)."""
    return list(dict.fromkeys(t for g in (config.GROUP_THEMES or {}).values() for t in g.get("tickers") or []))


def detect(moves: dict | None, grps: dict, *, min_names: int, min_pct: float, min_share: float = 0.0, spy: float | None = None, max_n: int | None = None) -> list[dict]:
    """
    moves — {тикър: промяна в %}; spy — промяната на SPY в същия момент (None → само абсолютно). → [{group, kind, sign, names: [[тикър, %], …], n, of}] — най-много max_n,
    първо нашата карта, после по броя имена. Подиндустрия, чиито имена са поне наполовина в вече избрана тема със същата посока, не се повтаря (Systems Software на 03.12). Чиста функция.
    """
    mv = {t: float(v) for t, v in (moves or {}).items() if isinstance(v, (int, float))}
    base = float(spy) if isinstance(spy, (int, float)) else 0.0
    hits = []
    for gname, g in grps.items():
        have = [t for t in g["tickers"] if t in mv]
        for sgn in (1, -1):
            names = sorted((t for t in have if sgn * mv[t] >= min_pct and sgn * (mv[t] - base) >= min_pct), key=lambda t: -sgn * mv[t])
            if len(names) >= min_names and len(names) >= min_share * len(have):
                hits.append({"group": g.get("label") or gname, "kind": g["kind"], "sign": sgn, "names": [[t, round(mv[t], 2)] for t in names], "n": len(names), "of": len(have)})
    hits.sort(key=lambda h: (h["kind"] != "theme", -h["n"]))
    out: list[dict] = []
    for h in hits:
        mine = {t for t, _ in h["names"]}
        if h["kind"] == "gics" and any(o["kind"] == "theme" and o["sign"] == h["sign"] and len(mine & {t for t, _ in o["names"]}) >= len(mine) / 2 for o in out):
            continue
        out.append(h)
    return out[:max_n or config.GROUP_MOVE_MAX]


def detect_rules(moves: dict | None, grps: dict, rules: list[tuple], spy: float | None = None, max_n: int | None = None) -> list[dict]:
    """
    22.12.2026 (пакет 22.12, Д2): няколко прага — група / посока се задейства по ПЪРВИЯ, който мине (rules — [(имена, %, дял), …]); редът по втория носи "rule": 2.
    Подиндустрия, наполовина в вече избрана тема със същата посока, не се повтаря (както в detect). Чиста функция.
    """
    hits, seen = [], set()
    for k, (n, p, sh) in enumerate(rules, 1):
        for h in detect(moves, grps, min_names=n, min_pct=p, min_share=sh, spy=spy, max_n=10 ** 6):
            if (h["group"], h["sign"]) not in seen:
                seen.add((h["group"], h["sign"]))
                hits.append({**h, **({"rule": k} if k > 1 else {})})
    hits.sort(key=lambda h: (h["kind"] != "theme", -h["n"]))
    out: list[dict] = []
    for h in hits:
        mine = {t for t, _ in h["names"]}
        if h["kind"] == "gics" and any(o["kind"] == "theme" and o["sign"] == h["sign"] and len(mine & {t for t, _ in o["names"]}) >= len(mine) / 2 for o in out):
            continue
        out.append(h)
    return out[:max_n or config.GROUP_MOVE_MAX]


def text(h: dict, kind: str, day: str | None = None) -> str:
    """„Движение на деня: Киберсигурност — 8 от 15 имена, +7.0% до +9.2% в премаркета (PANW +9.2%, NET +8.8%, …)“. kind — "pm" (премаркетът) / "day" (предишната сесия). Чиста функция."""
    vals = [p for _, p in h["names"]]
    lo, hi = (min(vals), max(vals)) if h["sign"] > 0 else (max(vals), min(vals))
    names = ", ".join(f"{t} {p:+.1f}%" for t, p in h["names"][:8]) + (", …" if len(h["names"]) > 8 else "")
    when = "в премаркета" if kind == "pm" else (f"на {day[8:10]}.{day[5:7]}" if day else "за предишната сесия")
    head = "Движение на деня" if kind == "pm" else "Движение на предишната сесия"
    if kind == "missed" and day:                                                   # 23.12.2026 (пакет 23.12, А6): сесията, която предишният бриф не видя
        head, when = f"Пропусната сесия ({day[8:10]}.{day[5:7]})", "за сесията"
    return f"{head}: {h['group']} — {h['n']} от {h['of']} имена, {lo:+.1f}% до {hi:+.1f}% {when} ({names})"


def headlines(h: dict, items: list | None, names: dict | None = None, words: list | None = None, max_n: int | None = None) -> list[dict]:
    """
    Заглавията от пазарния пул за движението: тикърът / името на компания от него (същият matcher като приоритета на новините — news_aggregator.priority_matchers) или думите
    на темата (config.GROUP_THEMES[...]["words"]). items — [{title, source, published}] или [source, published, title]. → най-новите първи, без повторения. Чиста функция.
    """
    from src import news_aggregator as na
    m = na.priority_matchers([{"ticker": t, "name": (names or {}).get(t)} for t, _ in h["names"]])
    wrx = re.compile(r"(?i)\b(?:" + "|".join(re.escape(w) for w in words) + r")s?\b") if words else None     # цели думи: „cyber stocks“ — да, „Cybercab“ — не
    out, seen = [], set()
    for it in items or []:
        r = it if isinstance(it, dict) else {"source": it[0], "published": it[1], "title": it[2]}
        title = r.get("title") or r.get("headline") or ""
        k = title.lower()[:90]
        if not title or k in seen:
            continue
        hit = na.priority_hits(title, m)
        if not hit and _CRYPTO.search(title):                                                    # темата е за акциите — крипто заглавията без наш тикър не влизат
            continue
        if hit or (wrx and wrx.search(title)):
            seen.add(k)
            out.append({"title": title, "source": r.get("source"), "published": r.get("published"), "tickers": hit,
                        "by": "names" if hit else "theme"})                                   # 22.12.2026 (Д1): „по темата“ — съвпадение по речника, не причина
    out.sort(key=lambda r: (len(r["tickers"]), r.get("published") or ""), reverse=True)            # първо с имената от движението, после най-новите
    return out[:max_n or config.GROUP_MOVE_HEADLINES]


def build(moves: dict | None, kind: str, *, spy: float | None, industry: dict | None, universe: list | None = None, pool: list | None = None,
          names: dict | None = None, day: str | None = None, basis: str | None = None) -> dict:
    """Целият блок: {"kind", "day", "rule", "rows": [{…detect, "text", "headlines"}]}; без данни → rows []. Чиста функция."""
    n, p, sh = ((config.GROUP_MOVE_PM_MIN_NAMES, config.GROUP_MOVE_PM_MIN_PCT, config.GROUP_MOVE_PM_MIN_SHARE) if kind == "pm" else
                (config.GROUP_MOVE_DAY_MIN_NAMES, config.GROUP_MOVE_DAY_MIN_PCT, config.GROUP_MOVE_DAY_MIN_SHARE))
    grps = groups(industry, universe)
    rows = []
    rules = [(n, p, sh)]
    if kind != "pm" and config.ENABLE_GROUP_MOVE_DAY2:                             # 22.12.2026 (Д2): вторият праг — само за сесията
        rules.append((config.GROUP_MOVE_DAY2_MIN_NAMES, config.GROUP_MOVE_DAY2_MIN_PCT, config.GROUP_MOVE_DAY2_MIN_SHARE))
    for h in detect_rules(moves, grps, rules, spy=spy):
        g = next((x for k, x in grps.items() if (x.get("label") or k) == h["group"]), {})
        rows.append({**h, "text": text(h, kind, day), "headlines": headlines(h, pool, names, g.get("words"))})
    rule = (f"≥ {n} имена на ≥ {p:g}% в една посока — и абсолютно, и спрямо SPY" + (f", ≥ {sh:.0%} от групата" if sh else "")
            + "".join(f" (или ≥ {n2} имена на ≥ {p2:g}%, ≥ {sh2:.0%} от групата)" for n2, p2, sh2 in rules[1:])
            + (f"; SPY {spy:+.2f}%" if isinstance(spy, (int, float)) else ""))
    out = {"kind": kind, "day": day, "rule": rule, "rows": rows, "n_moves": len(moves or {})}
    if basis:                                                                      # 17.12.2026 (Д8): откъде е броят — „925“ до „универсът 915“, „395“ до „Премаркет за 541“
        out["basis"] = basis
    if not rows and moves:
        out["closest"] = closest(moves, grps, min_pct=p, spy=spy)                 # 10.12.2026 (пакет 10.12, А2): редът „няма група над праговете“ — и коя е най-близо
    return out


def closest(moves: dict | None, grps: dict, *, min_pct: float, spy: float | None = None) -> dict | None:
    """
    10.12.2026 (пакет 10.12, А2): групата с най-много имена на ≥ min_pct в една посока (и спрямо SPY) — без праговете за брой и дял → {group, sign, n, of}; нито едно име → None.
    Само за реда „няма група над праговете“. Чиста функция.
    """
    mv = {t: float(v) for t, v in (moves or {}).items() if isinstance(v, (int, float))}
    base = float(spy) if isinstance(spy, (int, float)) else 0.0
    best = None
    for gname, g in grps.items():
        have = [t for t in g["tickers"] if t in mv]
        for sgn in (1, -1):
            k = sum(1 for t in have if sgn * mv[t] >= min_pct and sgn * (mv[t] - base) >= min_pct)
            if k and (best is None or (k, k / len(have)) > (best["n"], best["n"] / best["of"])):
                best = {"group": g.get("label") or gname, "sign": sgn, "n": k, "of": len(have)}
    return best


def none_text(block: dict) -> str:
    """
    10.12.2026 (пакет 10.12, А2): „Движение на деня: няма група над праговете (най-близо: Полупроводници — 3 от 25 имена ≥ +8%)“; без цени — „не се провери“. Чиста функция.
    """
    kind, day = block.get("kind"), block.get("day") or ""
    head = "Движение на деня (премаркетът)" if kind == "pm" else (f"Движение на предишната сесия ({day[8:10]}.{day[5:7]})" if len(day) >= 10 else "Движение на предишната сесия")
    if kind == "missed" and len(day) >= 10:                                        # 23.12.2026 (А6)
        head = f"Пропусната сесия ({day[8:10]}.{day[5:7]})"
    if block.get("unchecked"):                                                     # 23.12.2026 вечерта (gap-2312): денят след дупка в средата
        return f"{head}: не е проверено — {block['unchecked']}"
    if not block.get("n_moves"):
        return f"{head}: не се провери — няма цени"
    c = block.get("closest")
    p = config.GROUP_MOVE_PM_MIN_PCT if kind == "pm" else config.GROUP_MOVE_DAY_MIN_PCT
    near = ("" if "closest" not in block else                                     # брифовете 08–10.12 — без полето: само броят
            f"; най-близо: {c['group']} — {c['n']} от {c['of']} имена {'≥ +' if c['sign'] > 0 else '≤ −'}{p:g}%" if c and c["n"] >= 2 else
            f"; най-много по 1 име в група на ≥ ±{p:g}%" if c else f"; нито едно име на ≥ ±{p:g}%")
    basis = f" — {block['basis']}" if block.get("basis") else ""
    return f"{head}: няма група над праговете (проверени {block['n_moves']} тикъра{basis}{near})"


def extra_closes(tickers: list[str], download=None) -> dict[str, dict]:
    """Дневната промяна (последното затваряне спрямо предишното) за тикърите от картата извън универса (NET, ZS, …). → {тикър: {"date", "pct"}}; провал → {}."""
    out: dict = {}
    if not tickers:
        return out
    try:
        import pandas as pd
        from src import sessions
        if download is None:
            import yfinance as yf
            download = lambda ts: yf.download(ts, period="10d", interval="1d", group_by="ticker", progress=False, threads=True, auto_adjust=False)
        data = download(list(tickers))
        for t in tickers:
            df = data[t] if isinstance(data.columns, pd.MultiIndex) else data
            c = sessions.cut_today(df)["Close"].dropna()
            if len(c) >= 2 and c.iloc[-2] > 0 and sessions.one_session(c.index[-2], c.index[-1]):      # 24.12.2026 (gap-2412): само спрямо предишната сесия
                out[t] = {"date": c.index[-1].date().isoformat(), "pct": round(float(c.iloc[-1] / c.iloc[-2] - 1) * 100, 2), "close": float(c.iloc[-1])}   # 22.12.2026 (В4): + close
    except Exception as e:
        print(f"[group_moves] дневните бари на картата: {type(e).__name__}: {e}")
    return out

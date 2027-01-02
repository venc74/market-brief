"""
20.12.2026 (пакет 20.12): главната страница — само сигналът. Всяко пускане пише ДВА файла от едно и също изчисление: docs/index.html (главната) и docs/audit.html
(одитната — същият бриф с всички детайли: бройки, източници, часове, методика, книги). Тук са данните за главната — build(brief) → речник, който ползват шаблонът
(templates/dashboard.html.j2 с main=True и templates/main/*.html.j2) и имейлът (render.render_email, preopen.email_html). Само подбор и кратък запис на вече сметнатото —
нищо не се смята наново и нищо не се тегли. Одитната страница не минава оттук: текстът ѝ е досегашната страница (test_audit_page.py).

Правилото за здравето на данните: всичко наред → нищо; счупено (източникът не отговори и няма резерв, непълен скенер, неизтеглен ден, остарял бар) → кратко
предупреждение до мястото, което засяга (warn[секция]). Провал на подредбата на една секция → ред с линк към одита, останалите секции остават.
"""
from __future__ import annotations

import datetime as dt
import re

import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
import config

MINUS = "−"
TAIL_RE = re.compile(r"\s+[-–—|]\s+(?:Reuters|AP News|AP|The Associated Press|CNBC|Financial Times|FT|Bloomberg|WSJ|The Wall Street Journal|MarketWatch|Barron's|Yahoo Finance)\s*$")
BREAKOUT = ("вход днес", "пробив")                         # старият тикър, който днес пробива: „чака пробив“ → „купува се днес“ (novelty.statuses)
SECTIONS = ("top", "overnight", "themes", "preopen", "thermo", "news", "macro", "calendar", "watch", "sectors", "canslim", "qm", "ep", "glb")
SCANNERS = ("canslim", "qm", "ep", "glb")


def pct(x, nd: int = 1) -> str:
    """−6.9% / +3.4% — с истински минус."""
    return f"{x:+.{nd}f}%".replace("-", MINUS)


def strip_tail(title: str | None, source: str | None = None) -> str:
    """Заглавието без опашката „ - Reuters“ / „ - AP News“ (Google News я добавя); source — и неговото име."""
    t = (title or "").strip()
    if source and t.endswith(f" - {source}"):
        return t[: -len(f" - {source}")].strip()
    return TAIL_RE.sub("", t).strip()


def _dm(iso: str | None) -> str:
    iso = str(iso or "")
    return f"{iso[8:10]}.{iso[5:7]}" if len(iso) >= 10 else ""


def _berlin(day: str, hm: str) -> str | None:
    """„10:00“ Ню Йорк на day → часът в Берлин; не е час → None."""
    if not re.fullmatch(r"\d\d:\d\d", hm or ""):
        return None
    from src import setup_rules
    m = re.search(r"\d\d:\d\d", setup_rules.ny_time_in_berlin(dt.date.fromisoformat(day), int(hm[:2]), int(hm[3:])) or "")
    return m.group(0) if m else None


def berlin_text(text: str, day: str) -> str:
    """„затваря в 13:00 Ню Йорк“ → „затваря в 19:00 Берлин“ (за деня на събитието)."""
    return re.sub(r"(\d\d:\d\d) Ню Йорк", lambda m: f"{_berlin(day, m.group(1)) or m.group(1)} Берлин", text or "")


# ── 1. Шапката ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────

_OVERRIDE = {"IEI/HYG": "кредитен override", "VIX": "VIX override", "MOVE": "MOVE override"}


def recomputed_line(brief: dict | None) -> str | None:
    """
    23.12.2026 (пакет 23.12-б, т. 4): „↻ Преизчислено с данните за 22.12 — нови карти: REGN (CANSLIM), TRGP (CANSLIM)“ / „— без промяна в картите“ (+ „отпаднаха: …“);
    на двете страници (над „Движение на деня“) и в имейла в 15:05. Плочките — recompute.main_diff (какво показва главната). Запис отпреди 23.12 без "main" —
    само кога и с какви данни (картите на главната тогава не са записани — 23.12 REGN се появи, а „картите са същите“ гледаше всички карти). Не е преизчислен → None.
    """
    r = (brief or {}).get("recomputed") or {}
    if not r:
        return None
    head = f"↻ Преизчислено с данните за {_dm(r.get('session'))}" if r.get("session") else "↻ Преизчислено"
    m = r.get("main")
    if not isinstance(m, dict) or m.get("error"):
        return head + (" — плочките на главната не се сравниха (виж одита)" if isinstance(m, dict) else "")
    fmt = lambda xs: ", ".join(f"{x['ticker']} ({x['screener']})" for x in xs)
    parts = ([f"нови карти: {fmt(m['new'])}"] if m.get("new") else []) + ([f"отпаднаха: {fmt(m['dropped'])}"] if m.get("dropped") else [])
    return head + " — " + ("; ".join(parts) if parts else "без промяна в картите")


def header(brief: dict) -> dict:
    """{"parts": [{"text", "ok"}], "change": „Defensive → Cash от предишния бриф (16.12)“ / None} — думата за режима е в шаблона; числата и праговете — в одита."""
    t = brief.get("thermometer") or {}
    rule = t.get("rule") or {}
    parts = []
    for c in rule.get("conditions") or []:
        raw, txt = c.get("ok"), c.get("text") or ""
        ok = None if (raw is None or "не може да се" in txt) else bool(raw)         # 23.12.2026 (А3): не е проверено — без ✓ / ✗ (жълто); и в брифовете отпреди 23.12
        mark = " ✓" if ok else ("" if ok is None else " ✗")
        if c.get("key") == "trend":
            s = ("SPY над растяща 50DMA" if ok else "SPY под 50DMA" if "под 50DMA" in txt else "SPY над 50DMA, но тя не расте" if "не расте" in txt else "SPY — без данни")
            parts.append({"text": s + mark, "ok": ok})
        elif c.get("key") == "override":
            if ok:
                parts.append({"text": "няма override ✓", "ok": True})
            elif t.get("overrides"):
                for o in t["overrides"]:
                    parts.append({"text": _OVERRIDE.get(o.get("trigger"), f"{o.get('trigger') or '?'} override") + " ✗", "ok": False})
            else:                                                                   # „override: без данни за IEI/HYG“ (23.12 — до тогава ✗)
                parts.append({"text": txt.split(" — ")[0].replace(" ✗", ""), "ok": None})
        elif c.get("key") == "dd":
            if ok is None:                                                          # „distribution days: 22.12 не е проверен“ (23.12, А2)
                parts.append({"text": txt.split(" — ")[0], "ok": None})
            else:
                parts.append({"text": ("distribution days не са червени" if ok else "distribution days червени") + mark, "ok": ok})
        else:
            parts.append({"text": txt, "ok": ok})
    if rule.get("cash"):
        m = re.search(r"Cash: (\d+) червени", rule.get("line") or "")                   # кои са — по цвета на плочките и в одита
        parts.insert(0, {"text": f"{m.group(1) if m else '3+'} червени уреда ✗", "ok": False})
    if rule.get("pending"):
        m = re.search(r"ден (\d+) от (\d+)", rule["pending"])
        parts.append({"text": f"⏳ ден {m.group(1)} от {m.group(2)} до Offensive" if m else "⏳ чака потвърждение", "ok": None})
    if not parts:                                                                   # стар бриф без правилото
        parts = [{"text": x, "ok": None} for x in (t.get("regime_reason"), t.get("counts") if t.get("overrides") else None) if x]
    rc = t.get("regime_change") or {}
    change = None
    if rc.get("from") and rc.get("to"):
        change = f"{rc['from']} → {rc['to']}" + (f" от предишния бриф ({_dm(rc['prev_date'])})" if rc.get("prev_date") else "")
    elif rc.get("text"):
        change = "сменен от предишния бриф" + (f" ({_dm(rc['prev_date'])})" if rc.get("prev_date") else "")
    return {"parts": parts, "change": change}


# ── 2. Движение на деня ────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────

def moves(brief: dict) -> list[str]:
    """Само групите над праговете, по един ред: „Движение на деня: Semiconductor Materials & Equipment — 5 от 9 имена (ONTO +7.1%, KLAC +6.3%, …)“; без група — []."""
    out = []
    for b in (((brief.get("preopen") or {}).get("group_moves")), *(brief.get("group_moves_missed") or []), brief.get("group_moves")):     # 23.12.2026 (А6): + пропуснатата сесия
        for r in (b or {}).get("rows") or []:
            d = str((b or {}).get("day") or "")
            head = ("Движение на деня" if (b or {}).get("kind") == "pm" else f"Пропусната сесия ({d[8:10]}.{d[5:7]})" if (b or {}).get("kind") == "missed" and len(d) >= 10
                    else "Движение на предишната сесия")
            names = [x for x in r.get("names") or [] if len(x) >= 2]
            if r.get("group") and names:
                out.append(f"{head}: {r['group']} — {r.get('n')} от {r.get('of')} имена (" + ", ".join(f"{t} {pct(p)}" for t, p, *_ in names[:8]) + (", …" if len(names) > 8 else "") + ")")
            elif r.get("text"):
                out.append(r["text"])
        if (b or {}).get("unchecked"):                                             # 23.12.2026 вечерта (gap-2312): счупени данни — и на главната
            from src import group_moves as _gm
            out.append("⚠ " + _gm.none_text(b))
    rm = (brief.get("robotics") or {}).get("move") or {}                            # 22.12.2026 (пакет 22.12, Б3): роботиката по правилото за СЕСИЯТА (≥ 20% от кошницата
    if rm.get("kind") == "day" and rm.get("text"):                                 # на ≥ 5%) — най-горе, и в сутрешния имейл; премаркетът (≥ 5 имена) — не
        out.append(rm["text"])
    return out


# ── 3. Нощта ───────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────

def _money(x: float) -> str:
    from src import overnight as _on                                                 # 22.12.2026 (Е1): като одита — „$63.61 млрд“ (до 22.12 тук „$63.6 млрд“)
    return _on.money(x) or "—"


def overnight(brief: dict) -> dict | None:
    """
    Отчетите — движението първо: „MU −6.9% след отчета · EPS $39.93 срещу $38.44 · приходи $63.6 млрд · прогноза: „…““; фючърсите — „S&P −0.55% · Nasdaq −1.07% ·
    долар −0.18%“ (без 10Y и ZN). Без EPS и приходи — казва се кратко (източниците не дадоха числата); празник / съкратена сесия — остават (бележките на календара).
    """
    o = brief.get("overnight")
    if not isinstance(o, dict) or not o.get("session"):
        return None
    rows = []
    for c in o.get("companies") or []:
        mv, e, rv, g = c.get("move") or {}, c.get("eps") or {}, c.get("revenue") or {}, c.get("guidance") or {}
        parts = []
        if isinstance(e.get("actual"), (int, float)):
            parts.append(f"EPS {_usd(e['actual'])}" + (f" срещу {_usd(e['estimate'])}" if isinstance(e.get("estimate"), (int, float)) else "")
                         + (" (предварително — основата не е потвърдена)" if e.get("basis") else ""))
        if isinstance(rv.get("actual"), (int, float)):
            parts.append(f"приходи {_money(rv['actual'])}" + (f" срещу {_money(rv['estimate'])}" if isinstance(rv.get("estimate"), (int, float)) else ""))
        if not parts:
            parts.append("EPS и приходи още няма")
        if g.get("title"):
            parts.append(f"прогноза: „{strip_tail(g['title'], g.get('source'))}“")
        rows.append({"ticker": c.get("ticker"), "chg": mv.get("chg_pct"),
                     "head": f"{pct(mv['chg_pct'])} след отчета" if isinstance(mv.get("chg_pct"), (int, float)) else "отчет — няма цена след затварянето", "text": " · ".join(parts)})
    short = (("ES", "S&P"), ("NQ", "Nasdaq"), ("долар", "долар"))
    fut, miss = [], []
    for key, name in short:
        m = next((m for m in o.get("market") or [] if str(m.get("label") or "").startswith(key)), None)
        if m and m.get("ok") and isinstance(m.get("chg_pct"), (int, float)):
            fut.append({"name": name, "chg": m["chg_pct"], "text": f"{name} {pct(m['chg_pct'], 2)}"})
        else:
            miss.append(name)
    days = [n for n in o.get("notes") or [] if "NYSE" in n or "съкратена" in n]
    warn = ["фючърсите не се изтеглиха"] if not fut else [f"{', '.join(miss)} — не се изтегли"] if miss else []
    if o.get("companies_unchecked") and not rows:                              # 22.12.2026 (пакет 22.12, А3): и на главната — не мълчание
        warn = ["отчетите снощи: не се изтеглиха"] + warn
    return {"rows": rows, "futures": fut, "days": [berlin_text(n, str(brief.get("date") or o["session"])[:10]) for n in days], "warn": warn}


def _usd(x: float) -> str:
    return (f"{MINUS}${abs(x):.2f}" if x < 0 else f"${x:.2f}")


# ── 4. Темите ──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────

def themes(brief: dict) -> dict | None:
    """{"top": [...], "more": [...]} — {"label", "headline", "n", "new"}; „ново“ — само в 15:05 и само за тема, която сутринта я е нямало (нито горе, нито в „Още теми“)."""
    from src import render
    top, at = render.themes_now(brief)
    more = render.themes_more_now(brief)
    if not top:
        return None
    from src import top_themes as _tt
    was = [_tt.names_of(x) for x in (brief.get("top_themes") or []) + (brief.get("top_themes_more") or [])]     # 22.12.2026 (Г3): имената, не етикетът

    def row(t: dict) -> dict:
        names = _tt.names_of(t)
        return {"label": t.get("key") or "", "headline": strip_tail(t.get("headline"), t.get("source")), "n": t.get("n_publishers"),
                "new": bool(at and t.get("new_theme") and not any(names & w for w in was)),
                **({"cos": cos} if (cos := render.companies_text(t)) is not None else {})}     # 02.01.2027 (т. 35): тикърите от заглавието; стар бриф — без ключа
    return {"top": [row(t) for t in top], "more": [row(t) for t in more or []]}


# ── 5. Карето в 15:05 ──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────

def card_levels(p: dict) -> list[dict]:
    """20.12.2026 (решение на Венци): пресечените нива само на днешните карти („Чака пробив“, Kullamägi); стоповете, линиите и чакащите на книгите са измерване — само в одита. Чиста функция."""
    return [x for x in p.get("levels") or [] if not str(x.get("what") or "").startswith("книга")]


def events(p: dict, regime: dict | None = None) -> list[dict]:
    """
    Събитията на карето: смяна на режима; ниво на вход при днешните карти; гап ≥ ±3% при наблюдаваните, при днешните карти (и картата „купува се днес“ под стопа си) и при имената с тегло
    > 2% в S&P 500. Книгите — само в одита (card_levels). → [{"ticker", "text", "bad"}]; едно име — един ред, в този ред. Чиста функция.
    """
    out, seen = [], set()
    if regime:
        out.append({"ticker": "", "text": f"Режимът е сменен: {regime['from']} → {regime['to']}", "bad": regime["to"] != "Offensive"})
    for x in card_levels(p):
        if x["ticker"] not in seen:
            out.append({"ticker": x["ticker"], "text": f"{x['kind']} ${x['level']:.2f} — премаркет ${x['pm_price']:.2f} · {x['what']}", "bad": x["kind"].startswith("под")})
            seen.add(x["ticker"])
    for x in p.get("watch") or []:
        if x["ticker"] not in seen:
            out.append({"ticker": x["ticker"], "text": f"{pct(x['gap_pct'])} — премаркет ${x['pm_price']:.2f} · наблюдаван", "bad": x["gap_pct"] < 0})
            seen.add(x["ticker"])
    for x in p.get("cards") or []:
        if x["ticker"] not in seen:
            head = f"под стопа ${x['stop']:.2f} ({pct(x['gap_pct'])})" if x.get("below_stop") else pct(x["gap_pct"])
            out.append({"ticker": x["ticker"], "text": f"{head} — премаркет ${x['pm_price']:.2f} · {x['what']}", "bad": bool(x.get("below_stop")) or x["gap_pct"] < 0})
            seen.add(x["ticker"])
    for x in (p.get("market") or {}).get("mega") or []:
        if x["ticker"] not in seen:
            out.append({"ticker": x["ticker"], "text": f"{pct(x['gap_pct'])} — премаркет ${x['pm_price']:.2f} · {x['weight']:.1f}% от S&P 500", "bad": x["gap_pct"] < 0})
            seen.add(x["ticker"])
    from src import preopen as _po                                              # 22.12.2026 (пакет 22.12, Б2): чужд наблюдаван, затворил днес на ≥ ±5%
    for x in _po.foreign_moves(p.get("foreign_refresh")):
        if x["ticker"] not in seen:
            out.append({"ticker": x["ticker"], "text": f"{pct(x['chg_pct'])} — затваряне {x.get('close_text') or ''} ({x.get('place') or 'днес'}) · наблюдаван".replace("  ", " "),
                        "bad": x["chg_pct"] < 0})
            seen.add(x["ticker"])
    return out


def morning_econ_error(week: dict | None, day) -> str | None:
    """22.12.2026 (пакет 22.12, Е3): сутрешният календар не изтегли данните за деня → причината („ReadTimeout“) от week["errors"] („данни 21.12: ReadTimeout“); иначе None."""
    dm = f"{day.day:02d}.{day.month:02d}" if hasattr(day, "day") else f"{str(day)[8:10]}.{str(day)[5:7]}"
    for e in (week or {}).get("errors") or []:
        m = re.match(rf"данни {re.escape(dm)}: (.+)$", str(e))
        if m:
            return m.group(1)
    return None


def econ_missing(p: dict | None, week: dict | None = None) -> str | None:
    """
    22.12.2026 (пакет 22.12, Е3): „Данни днес“ в 15:05 без нито един ред, защото календарът не се изтегли нито в 09:05 Ню Йорк, нито сутринта → редът
    „календарът не се изтегли (…) — празното не значи, че няма данни“ (21.12: и двете ReadTimeout, страницата мълчеше). Сутрешният календар е минал → None. Чиста функция.
    """
    et = (p or {}).get("econ_today") or {}
    if not et.get("calendar_error") or et.get("released") or et.get("upcoming") or et.get("fed_past"):
        return None
    mm = et.get("morning_missing") or morning_econ_error(week, (p or {}).get("date") or "")
    if not mm:
        return None
    return (f"календарът не се изтегли (Nasdaq в {(p or {}).get('time_ny') or '09:05'} Ню Йорк: {et['calendar_error']}; сутрешният календар — също: {mm})"
            " — празното не значи, че няма данни")


def data_today(p: dict) -> dict:
    """„Данни днес“ — {"rows": [...], "warn": [...]}: излезлите с числото срещу консенсуса, предстоящите с часа в Берлин. Излязло без число (и резервата не го даде) → warn."""
    from src.econ_actuals import with_unit, missing_kind, bare
    et = p.get("econ_today") or {}
    rows, miss = [], {}                                                             # 23.12.2026 (пакет 23.12-б, т. 2): {събитие: "error" / "late" / "gap"}
    for x in et.get("released") or []:
        u = x.get("unit")
        if not x.get("actual"):
            if x.get("event") not in miss:
                miss[x.get("event")] = (missing_kind(x), x.get("note") or "")
            continue
        txt = with_unit(x["actual"], u) + (f" ({x['mom']})" if x.get("mom") else "") + (f" срещу {with_unit(x['consensus'], u)}" if x.get("consensus") else "")
        if x.get("previous_from"):                                                  # 23.12.2026 (пакет 23.12-б, т. 1): ревизираното предишно
            txt += f" · предишно {bare(x.get('previous'))}, ревизирано от {bare(x['previous_from'])}"
        rows.append({"name": x["event"], "text": re.sub(r"(?<!\w)-(?=\d)", MINUS, txt), "out": True})
    up = et.get("upcoming") or []
    with_c = {(x.get("event"), x.get("time_berlin")) for x in up if x.get("consensus")}
    for x in up:
        if not x.get("consensus") and (x.get("event"), x.get("time_berlin")) in with_c:  # м/м и г/г на едно име: само редът с консенсуса
            continue
        rows.append({"name": x["event"], "time": x.get("time_berlin") or "", "text": f"консенсус {x['consensus']}" if x.get("consensus") else "", "out": False})
    have = {r["name"] for r in rows if r["out"]}
    miss = {m: v for m, v in miss.items() if m not in have}
    warn = []
    # 23.12.2026 (пакет 23.12-б, т. 2): грешка ≠ закъснение — „не се изтегли“ (източникът не отговори: FRED / BLS) и „още не е налично“ (отговори, но числото
    # още го няма; календарът още няма факта); до 23.12 и двете бяха „числото не се изтегли“ (23.12: FRED без ключа в 15:05 — грешка, а изглеждаше като закъснение)
    for kind, tail in (("error", "числото не се изтегли (източникът не отговори)"), ("late", "числото още не е налично")):
        names = [m for m, (k, _) in miss.items() if k == kind]
        if names:
            warn.append(f"{', '.join(names)} — {'излязло' if len(names) == 1 else 'излезли'}, {tail}")
    warn += [f"{m} — {note}" for m, (k, note) in miss.items() if k == "gap"]
    return {"rows": rows, "warn": warn, "heads": miss_headlines(p, list(miss))}


def miss_headlines(p: dict, events: list[str]) -> list[dict]:
    """
    23.12.2026 (пакет 23.12-б, т. 5): числото липсва → заглавието за събитието от карето (econ — дословно, след 08:30 Ню Йорк), ако го има: видът на заглавието
    (preopen.econ_kind — по заглавието наново: записите отпреди 23.12 имат стария вид, 23.12 CNBC за PCE е „CPI“) = видът на събитието (econ_calendar.key_kind);
    едно заглавие на вид, първото по време. → [{"title", "source", "time", "link", "events"}]; нищо → []. Измерено 23.12 върху 35-те записани карета: 5 дни с липсващо
    число, заглавие за същия вид — само 23.12 (PCE); ако всяко излязло число липсваше — още 2 (CPI → CPI, PPI → PPI), 0 чужди съвпадения.
    """
    if not events or not p.get("econ"):
        return []
    from src import econ_calendar, preopen as _po
    out: dict = {}
    for ev in events:
        k = econ_calendar.key_kind(ev)
        h = next((x for x in p["econ"] if k and (_po.econ_kind(x.get("title") or "") or x.get("kind")) == k), None)
        if h is None:
            continue
        o = out.setdefault(h.get("title"), {"title": h.get("title"), "source": h.get("source") or "", "time": h.get("time_berlin") or "", "link": h.get("link"), "events": []})
        if ev not in o["events"]:                                                    # м/м и г/г на едно име — веднъж
            o["events"].append(ev)
    return list(out.values())


def preopen_box(brief: dict) -> dict | None:
    """Карето „Преди отварянето“ на главната: само събитията и „Данни днес“; празно → само заглавието. Предупреждение — само при счупено (карето липсва, непълен премаркет)."""
    p = brief.get("preopen")
    if not p:
        return None
    return box(p, _regime_change(brief, p), week=brief.get("week_calendar"))


def _regime_change(brief: dict, p: dict) -> dict | None:
    if p.get("regime_change"):
        return p["regime_change"]
    try:
        from src import preopen
        return preopen.regime_change(brief, p.get("date") or brief.get("date"))
    except Exception:
        return None


def box(p: dict, regime: dict | None = None, week: dict | None = None) -> dict:
    """Чистата част на preopen_box — и за имейла в 15:05 (preopen.email_html)."""
    d = data_today(p)
    em = econ_missing(p, week)                                                        # 22.12.2026 (Е3)
    warn = []
    cov, mk = p.get("coverage") or {}, p.get("market") or {}
    if p.get("late"):
        warn.append("обновяване преди отварянето днес няма: " + "; ".join(p.get("notes") or []))
    elif not p.get("ok"):
        warn.append("премаркетът не се изтегли")
    elif cov.get("partial"):
        warn.append(f"непълен премаркет: {cov.get('with_pm')} от {cov.get('requested')} тикъра")
    if p.get("recompute_note"):
        warn.append(p["recompute_note"])
    if not p.get("late") and (mk.get("error") or (mk and not (mk.get("weights") or {}).get("companies"))):
        warn.append("имената с тегло > 2% в S&P 500 не се провериха")
    return {"time": p.get("time_berlin"), "events": events(p, regime), "data": d["rows"], "data_heads": d["heads"], "data_missing": em, "warn": warn + d["warn"], "gaps": gap_rows(p),
            "bounce": bounce_short(p.get("sector_bounce")), "ep_morning": {x.get("ticker"): x.get("text") for x in p.get("ep_morning") or [] if x.get("text")}}


def ep_caution(r: dict) -> str | None:
    """Гап при сринала се акция (под config.QM_EP_CRASHED_RET63_PCT за 3 месеца) и непроверени 8-K / заглавия — до реда; друго → None."""
    from src import qm_ep
    ret = r.get("ret63_pct")
    miss = [w for k, w in (("filings_error", "8-K"), ("headlines_error", "заглавията")) if r.get(k)]
    out = ([f"{qm_ep.neglect_label(ret, r.get('neglect'))} (3 мес. {ret:+.0f}%)".replace("-", MINUS)] if isinstance(ret, (int, float)) and ret < config.QM_EP_CRASHED_RET63_PCT else [])
    out += [f"⚠ {' и '.join(miss)} не се провериха"] if miss else []
    return " · ".join(out) or None


def bounce_short(rows: list | None) -> list[str]:
    """„Секторен отскок: NVDA, MTSI, … — 28 гапа от една индустрия (полупроводници); …“ → „секторен отскок: 28 гапа от една индустрия (полупроводници)“."""
    out = []
    for x in rows or []:
        m = re.search(r"— (\d+ гапа от една индустрия \(.*?\))", x.get("text") or "")
        out.append(f"секторен отскок: {m.group(1)}" if m else x.get("text") or "")
    return [x for x in out if x]


def gap_rows(p: dict) -> list[dict]:
    """Гаповете ≥ +10% от премаркета (EP) — новите редове на EP скенера след 15:05: {"ticker", "company", "gap", "text", "notes": [...], "red": [...]}."""
    from src import preopen
    out = []
    for g in p.get("gaps") or []:
        h = g.get("headline") or {}
        if "cause" in g:                                                             # 02.01.2027 (т. 43): причината по реда на gap_cause; по темата — „по темата“, не „причина“
            from src import gap_cause
            c = g.get("cause")
            own = c and c.get("kind") != "theme"
            notes = [x for x in ("пазарен ход — без собствена новина" if g.get("market_move") else None, g.get("earnings_text"),
                                 gap_cause.note(c, checked=not g.get("headlines_error")) if (c or not g.get("filings_8k")) and not (g.get("market_move") and not own) else None,
                                 ep_caution(g)) if x]
        else:
            notes = [x for x in ("пазарен ход — без собствена новина" if g.get("market_move") else "без ясен катализатор" if g.get("no_catalyst") else None, g.get("earnings_text"),
                                 f"„{strip_tail(h.get('title'), h.get('source'))}“" if h.get("title") and not g.get("no_catalyst") else None, ep_caution(g)) if x]
        out.append({"ticker": g["ticker"], "company": g.get("company"), "gap": pct(g["gap_pct"]), "text": f"премаркет ${g['pm_price']:.2f} (затваряне ${g['prev_close']:.2f})",
                    "notes": notes, "red": preopen.red_8k(g.get("filings_8k"))})
    return out


# ── 6. Термометърът ────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────

# 22.12.2026 (пакет 22.12, Е1): числото на плочката — със същата точност като в одита от същото пускане (до 22.12: VIX TS „0.75“ при „0.746“ в одита,
# breadth „38%“ при „38.5%“, SOFR „+3 б.п.“ при „+3.0 б.п.“, IEI/HYG „1.504“ при „1.5035“); VIX TS и IEI/HYG — стойността както е (като плочката в одита);
# test_main_numbers_2212 пази „всяко число на главната е и в одита“
_VALUE = (("SPY тренд", lambda v: f"{v:,.0f}".replace(",", " ")), ("VIX Term", lambda v: str(v)), ("VIX", lambda v: f"{v:.1f}"), ("2Y/10Y", lambda v: f"{v:+.2f}%"),
          ("Fed Net Liquidity", lambda v: f"${v:,.0f} млрд".replace(",", " ")), ("SOFR", lambda v: f"{v:+.1f} б.п."), ("RSP", lambda v: f"{v:+.1f} п."), ("MOVE", lambda v: f"{v:.0f}"),
          ("IEI/HYG", lambda v: str(v)), ("HY / IG OAS", lambda v: f"{v:.2f}%"), ("Market Breadth", lambda v: f"{v:.1f}%"))


def tile_value(ind: dict) -> str:
    """Числото на плочката с мярката му („+3 б.п.“, „$5 815 млрд“) — без обяснението; непознат уред → както е."""
    v = ind.get("value")
    if v is None or ind.get("hide"):
        return "—"
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        for name, f in _VALUE:
            if str(ind.get("name") or "").startswith(name):
                return f(v).replace("-", MINUS)
    return str(v)


def thermo(brief: dict) -> list[str]:
    """Предупрежденията на термометъра: уред без данни днес (без Put/Call — той е в одита) и неизтеглени distribution days. Плочките — в шаблона (t_card)."""
    gone = [re.sub(r" \(.*\)$", "", str(i.get("name") or "")) for i in (brief.get("thermometer") or {}).get("indicators") or []
            if i.get("hide") and not str(i.get("name") or "").startswith("Put/Call")]
    warn = [f"без данни днес: {', '.join(gone)}"] if gone else []
    if not brief.get("distribution_days") and (brief.get("distribution_days_status") or {}).get("status") == "failed":
        warn.append("distribution days не се изтеглиха")
    return warn


# ── 7. Календарът ──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────

def _week_errors(week: dict) -> dict[str, set]:
    """{„21.12“: {"данни", "отчети"}} от week["errors"] („данни 21.12: ReadTimeout“) — и за брифовете отпреди 19.12, където денят не носи грешката."""
    out: dict = {}
    for e in week.get("errors") or []:
        m = re.match(r"(данни|отчети) (\d\d\.\d\d)\b", str(e))
        if m:
            out.setdefault(m.group(2), set()).add(m.group(1))
    return out


def _event_text(rows: list[dict], unit: str | None) -> str:
    from src.econ_actuals import with_unit
    with_c = [r for r in rows if r.get("consensus")]
    if with_c:
        return " · ".join((f"факт {with_unit(r['actual'], unit)}, " if r.get("actual") else "") + f"консенсус {with_unit(r['consensus'], unit)}"
                          + (f" (предишно {with_unit(r['previous'], unit)})" if r.get("previous") else "") for r in with_c)
    prev = [with_unit(r["previous"], unit) for r in rows if r.get("previous")]
    return f"предишно {' · '.join(prev)}" if prev else ""


def calendar(brief: dict) -> dict | None:
    """
    {"days": [{"date", "weekday", "dm", "today", "lines", "missing"}], "warn"} — часовете по Берлин; консенсус — само когато го има; неизтеглено (и без резерва) →
    „не се изтегли“ на реда на деня. Източникът, резервата, „не е в календара“ — в одита.
    """
    from src import econ_calendar
    w = brief.get("week_calendar")
    if not isinstance(w, dict):
        return {"days": [], "warn": ["календарът не се изтегли"]} if config.ENABLE_WEEK_CALENDAR else None
    today, errs = str(brief.get("date") or "")[:10], _week_errors(w)
    units = getattr(config, "ECON_EVENT_PERIOD", {}) or {}
    days = []
    for d in w.get("days") or []:
        iso, bad = d["date"], set(errs.get(_dm(d["date"]), ()))
        bad |= ({"данни"} if d.get("econ_error") else set()) | ({"отчети"} if d.get("earnings_error") else set())
        lines = [berlin_text(d["market"], iso)] if d.get("market") else []
        if d.get("opex"):
            lines.append(d["opex"])
        for e in d.get("earnings") or []:
            own = "" if str(e.get("why") or "").startswith(("капитализация", "тегло")) or not e.get("why") else f" · {e['why']}"
            conflict = re.search(r"⚠ Yahoo: \d\d\.\d\d", str(e.get("date_note") or ""))
            lines.append(f"отчет {e.get('ticker')}" + (f" · {e['name']}" if e.get("name") else "") + (f" — {e['when']}" if e.get("when") and e["when"] != "неизвестен час" else "")
                         + (f" (очаквана EPS {e['eps_forecast']})" if e.get("eps_forecast") else "") + (" · прогнозна дата" if e.get("estimate") else "")   # 22.12.2026 (А2)
                         + own + (f" · {conflict.group(0)}" if conflict else ""))
        timed = []
        for fed, rows in ((True, d.get("fed")), (False, d.get("econ"))):
            for g in econ_calendar.group_events(rows or []):
                tm = _berlin(iso, str(g.get("time_ny") or ""))
                val = "" if fed else _event_text(g["rows"], units.get(g["event"]))
                timed.append((tm or "99", (f"{tm} · " if tm else "") + ("Fed: " if fed else "") + g["event"] + (f" — {val}" if val else "")))
        lines += [x for _, x in sorted(timed, key=lambda x: x[0])]
        if "данни" in bad and d.get("econ"):
            bad.discard("данни")
        if "отчети" in bad and d.get("earnings"):
            bad.discard("отчети")
        missing = None if not bad else "не се изтегли" if bad >= {"данни", "отчети"} else f"{next(iter(bad))}те не се изтеглиха"
        days.append({"date": iso, "weekday": d.get("weekday"), "dm": _dm(iso), "today": iso == today, "lines": lines, "missing": missing})
    warn = [] if days else ["календарът не се изтегли"]
    return {"days": days, "warn": warn}


def bls_key(brief: dict, today: dt.date | None = None) -> str | None:
    """Ключът на BLS — само когато не е валиден или регистрацията изтича до config.BLS_KEY_WARN_DAYS дни (BLS иска подновяване поне веднъж годишно); иначе None."""
    from src import econ_actuals
    k = econ_actuals.key_line(brief)
    if k and k["state"] in ("invalid", "missing"):
        return k["text"]
    try:
        reg = dt.date.fromisoformat(config.BLS_KEY_REGISTERED)
        end = reg + dt.timedelta(days=config.BLS_KEY_VALID_DAYS)
        day = today or dt.date.fromisoformat(str(brief.get("date"))[:10])
        if k and (end - day).days <= config.BLS_KEY_WARN_DAYS:
            return f"BLS ключ: изтича около {end.strftime('%d.%m.%Y')} — поднови регистрацията" if day <= end else f"BLS ключ: регистрацията изтече около {end.strftime('%d.%m.%Y')}"
    except Exception:
        pass
    return None


# ── 8. Скенерите ───────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────

def _coverage(done, universe, failed) -> str | None:
    """Непълен скенер: паднала партида или под config.SCAN_FULL_SHARE от универса → „непълен: проверени 312 от 915“."""
    if not (isinstance(done, int) and isinstance(universe, int) and universe):
        return None
    return f"непълен: проверени {done} от {universe}" if failed or done / universe < config.SCAN_FULL_SHARE else None


def scan_warnings(brief: dict) -> dict[str, list[str]]:
    """Предупрежденията на скенерите от състоянието им (screener_status, qm_diag, glb_status, qm_ep) и от застоялия бар; наред → празно."""
    out = {k: [] for k in SCANNERS}
    not_run = "не се изпълни днес — празното не значи, че няма сигнали"
    s, q, g, e = brief.get("screener_status") or {}, brief.get("qm_diag") or {}, brief.get("glb_status") or {}, brief.get("qm_ep") or {}
    if s and s.get("ok") is False:
        out["canslim"].append(not_run)
    else:
        c = _coverage(s.get("with_history"), s.get("universe"), s.get("batches_failed"))
        out["canslim"] += [c] if c else []
        un, n = s.get("fundamentals_unavailable") or [], s.get("fundamentals_checked") or 0
        if un:
            names = [x.get("ticker") if isinstance(x, dict) else x for x in un]
            out["canslim"].append(f"непълен: фундаментите на {len(names)} от {n} кандидата не се изтеглиха ({', '.join(str(x) for x in names[:8])}{', …' if len(names) > 8 else ''})")
        nc = (s.get("fundamentals_not_checked") or {}).get("n") or 0
        if nc:
            out["canslim"].append(f"непълен: фундаментите са проверени за {n} от {n + nc} кандидата")
    if q and q.get("ok") is False:
        out["qm"].append(not_run)
    elif (c := _coverage(q.get("with_history"), q.get("universe"), q.get("batches_failed"))):
        out["qm"].append(c)
    if g and g.get("ok") is False:
        out["glb"].append(not_run)
    elif (c := _coverage(g.get("with_history"), g.get("universe"), g.get("batches_failed"))):
        out["glb"].append(c)
    ed = e.get("diag") or {}
    if e and e.get("ok") is False and not e.get("rows"):
        out["ep"].append(not_run)
    elif (c := _coverage(ed.get("tickers_with_ah"), q.get("universe"), ed.get("batches_failed"))):
        out["ep"].append(c)
    bf = brief.get("bar_freshness") or {}
    if bf.get("ok") is False and bf.get("data_from") and bf.get("expected") and bf["data_from"] < bf["expected"]:
        txt = f"по бара от {_dm(bf['data_from'])} — Yahoo не даде {_dm(bf['expected'])}"
        for k in ("canslim", "qm", "glb"):
            out[k].append(txt)
    elif bf.get("expected"):
        # fixes-2812 (т. 2, 24.12.2026): пробата е „наред“, а част от тикърите — по стар бар: предупреждение САМО над секцията, чиито данни са стари (до 24.12 —
        # data_from на кошницата (META) слагаше „по бара от 22.12“ над CANSLIM, Kullamägi и GLB, а GLB и Kullamägi теглят по-късно — CR по бара от 23.12, 231.49)
        u = bf.get("universe") or {}
        top = next(iter(u.get("by_date") or {}), None)
        own = dict(u.get("section_stale") or {})
        if u.get("n") and (u.get("share") or 0) > config.BAR_FRESHNESS_UNIVERSE_WARN_SHARE and top:
            own["CANSLIM"] = {"stale": u.get("stale"), "n": u.get("n"), "from": top}
        cards = u.get("stale_by_section") or {}
        for k, sec in (("canslim", "CANSLIM"), ("qm", "Kullamägi"), ("glb", "GLB"), ("ep", "EP")):
            st = own.get(sec)
            if not st and not cards.get(sec):
                continue
            if st and sec != "CANSLIM" and not cards.get(sec) and st["stale"] / max(1, st["n"]) <= config.BAR_FRESHNESS_UNIVERSE_WARN_SHARE:
                continue                                                        # фонът (делистнати, спрени) — без предупреждение
            head = (f"{st['stale']} от {st['n']} тикъра — по бара от {_dm(st['from'])}" if st else "по стария бар") + f" (Yahoo не даде {_dm(bf['expected'])})"
            out[k].append(head + (f"; сред картите: {', '.join(cards[sec])}" if cards.get(sec) else ""))
    # 23.12.2026 (пакет 23.12, В1 / В2): секторната карта и наблюдаваните (САЩ) — с датата на цената, когато е преди очакваната сесия (до 23.12: картата „Днес“ и KLAR / BLSH
    # с 21.12 без предупреждение на главната)
    exp = bf.get("expected")
    sb_as_of = (brief.get("sector_board") or {}).get("as_of")
    if exp and sb_as_of and sb_as_of < exp:
        out.setdefault("sectors", []).append(f"по бара от {_dm(sb_as_of)} — Yahoo не даде {_dm(exp)}")
    old = [w.get("ticker") for w in brief.get("watch") or [] if not w.get("foreign") and isinstance(((w.get("facts") or {}).get("price") or {}).get("date"), str)
           and exp and w["facts"]["price"]["date"] < exp]
    if old:
        dates = sorted({w["facts"]["price"]["date"] for w in brief.get("watch") or [] if w.get("ticker") in old})
        out.setdefault("watch", []).append(f"цената на {', '.join(old)} — към {', '.join(_dm(d) for d in dates)} (Yahoo не даде {_dm(exp)})")
    return out


def flags(brief: dict, c: dict) -> dict[str, list[str]]:
    """
    Предупрежденията на картата, които не бива да останат само в „пълна карта“ / одита: {"warn": корпоративно действие, отделяне, сделка, емисия, отчет (или без дата),
    непроверени 8-K и заглавия; "red": 8-K т. 4.02}. Текстовете са готови в картата. Чиста функция.
    """
    from src import enrich, render
    out = [(c.get(k) or {}).get("text") for k in ("corp_action", "spinoff_warning", "merger_target")]
    out.append((c.get("offering_warning") if isinstance(c.get("offering_warning"), str) else None) or (brief.get("offering_warnings") or {}).get(c.get("ticker")))
    if not (c.get("earnings_gate") or {}).get("soon"):
        out += [(c.get("earnings_warning") or {}).get("text"), enrich.NO_DATE_TEXT if enrich.no_date(c) else None]
    out.append(ep_caution(c))
    return {"warn": list(dict.fromkeys(str(x).lstrip("⚠ ").strip() for x in out if x)), "red": render._red_8k(c.get("filings_8k")) if c.get("filings_8k") else []}


def scanners(brief: dict) -> dict:
    """
    {скрийнър: {"tiles", "market_gap"}} — „ново“ е нов тикър или стар, който днес пробива (CANSLIM: „чака пробив“ → „купува се днес“). GLB — двата типа заедно.
    Без brief["novelty"] (стъпката е паднала) → unknown=True: излизат всички карти (без „На радара“ и „Тренд без ръст“) с предупреждение, не тихо „няма“.
    """
    from src import render
    nov, cards = render.novelty_ctx(brief), render.scanner_cards(brief)
    acting = {c.get("ticker") for c in brief.get("action") or []}
    by = {c.get("ticker"): c for c in brief.get("watchlist") or []}
    waiting = {c.get("ticker") for c in render.split_canslim(brief.get("watchlist") or [])[0]}

    def label(s: str, t: dict) -> str:
        st, new = t.get("status") or "", t.get("label") == "нов днес"
        if s == "canslim":
            if t["ticker"] in acting:
                st = "купува се днес"
            elif st == "пробив":
                st = "пробив — " + _reason(by.get(t["ticker"]) or {})
            elif st == "близо до вход":
                st = "чака пробив, близо до входа"
        if nov is None:
            return st
        since = re.match(r"от (\d\d\.\d\d)", t.get("label") or "")
        return ("нов днес" if new else f"от {since.group(1)}, пробива днес" if since else "пробива днес") + (f" · {st}" if st else "")

    def every(s: str) -> list[dict]:
        rows = [c for c in cards[s] if s != "canslim" or c.get("ticker") in acting | waiting]
        st = lambda c: "вход днес" if c.get("ticker") in acting else "чака пробив" if s == "canslim" else None
        rows = list({c.get("ticker"): c for c in reversed(rows)}.values())[::-1]
        return [{**render.novelty_tile(s, {**c, "novelty": {"label": "", "status": st(c)}}, brief.get("names") or {}), "cash": render.cash_block(brief)} for c in rows]

    def one(keys: tuple) -> tuple[list[dict], str | None]:
        tiles, gap = [], None
        for k in keys:
            nb, card = (nov or {}).get(k) or {}, {c.get("ticker"): c for c in reversed(cards[k])}      # тикър два пъти → първата карта (Action)
            gap = gap or re.sub(r" \(.*\)$", "", nb.get("market_gap") or "") or None
            for t in (every(k) if nov is None else nb.get("tiles") or []):
                if nov is None or t.get("label") == "нов днес" or t.get("status") in BREAKOUT:
                    tiles.append({**t, "trend": t.get("tier") if t.get("tier") and t["tier"] != "CANSLIM" else None, "label": label(k, t),
                                  "flags": flags(brief, card.get(t["ticker"]) or {}), "screener": {"glb_classic": "Classic", "glb_momentum": "Momentum"}.get(k, "")})
        return tiles, gap
    out: dict = {"unknown": nov is None, "failed": []}
    _rn = {(x.get("screener"), x.get("ticker")) for x in (((brief.get("recomputed") or {}).get("main") or {}).get("new") or [])}   # 23.12.2026 (т. 4): знакът „↻“
    for s, keys in (("canslim", ("canslim",)), ("qm", ("qm",)), ("ep", ("ep",)), ("glb", ("glb_classic", "glb_momentum"))):
        tiles, gap = [], None
        try:
            tiles, gap = one(keys)
        except Exception as e:                                                          # повредена карта — само нейният скенер, с предупреждение
            out["failed"].append(s)
            print(f"[main_page] {s}: {type(e).__name__}: {e}")
        name = {"canslim": "CANSLIM", "qm": "Kullamägi", "ep": "EP", "glb": "GLB"}[s]
        tiles = [{**t, "label": "↻ " + (t.get("label") or "след преизчисляването")} if (name, t.get("ticker")) in _rn else t for t in tiles]
        out[s] = {"tiles": tiles, "market_gap": gap if tiles else None}
    out["ep"]["bounce"] = bounce_short((brief.get("qm_ep") or {}).get("sector_bounce")) if out["ep"]["tiles"] else []
    return out


def _reason(c: dict) -> str:
    """Причината на реда в „На радара“ / „Тренд без ръст“ — от днешния сетъп, без състоянието в книгите (то е в одита)."""
    from src import render
    s, ai = dict(c.get("setup") or {}), dict(c.get("ai") or {})
    if s.get("triggered") or ai.get("watchlist_reason_type") == "existing_position":
        s.pop("book", None)
        s["triggered"] = False
        ai = {}
    if ai.get("watchlist_reason_type") == "trend_tier":
        ai = {}
    txt = render._radar_reason({**c, "setup": s, "ai": ai})
    return "потвърден пробив" if txt == "—" and s.get("kind") == "confirmed" else txt


def radar(brief: dict) -> list[dict]:
    """„На радара“ — {"ticker", "company", "price", "vs_pivot", "reason"}; отчетът — в причината, само ако е до 5 работни дни."""
    from src import render
    wl = [c for c in brief.get("watchlist") or [] if not render.is_trend(c)]
    by = {c.get("ticker"): c for c in wl}
    out = []
    for r in render.split_canslim(wl)[1]:
        c = by.get(r["ticker"]) or {}
        soon = (c.get("earnings_gate") or {}).get("text") if (c.get("earnings_gate") or {}).get("soon") else None
        reason = _reason(c)
        out.append({"ticker": r["ticker"], "company": c.get("company"), "price": c.get("price"), "vs_pivot": c.get("pct_from_pivot"),
                    "reason": reason + (f" · {soon.lstrip('⚠ ')}" if soon and "отчет" not in reason else "")})
    return out


def trend(brief: dict) -> list[dict]:
    """„Тренд без ръст“ — същите четири колони; причината — защо не е CANSLIM (EPS под прага, няма данни, придобиване)."""
    from src import render
    out = []
    for c in (brief.get("action") or []) + (brief.get("watchlist") or []):
        if render.is_trend(c):
            out.append({"ticker": c.get("ticker"), "company": c.get("company"), "price": c.get("price"), "vs_pivot": c.get("pct_from_pivot"), "reason": (c.get("tier") or {}).get("label") or "—"})
    return out


# ── Наблюдаваните след 15:05 ───────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────

def card_tickers(brief: dict) -> set[str]:
    """22.12.2026 (Г5): тикърите на днешните карти — preopen.today_cards („купува се днес“, „Чака пробив“, Kullamägi, GLB) + EP. Провал → празно."""
    try:
        from src import preopen, render
        waiting, _ = render.split_canslim(brief.get("watchlist") or [])
        out = set(preopen.today_cards(brief, waiting, brief.get("qm_breakout") or []))
        return out | {r.get("ticker") for r in (brief.get("qm_ep") or {}).get("rows") or [] if r.get("ticker")}
    except Exception:
        return set()


def news_books_only(brief: dict) -> dict:
    """
    23.12.2026 (пакет 23.12, В3): заглавията, добавени от кода само заради „наш тикър“, когато нито един от тикърите им не е наблюдаван или в днешните карти (тикър
    само от книгите — AAPL и SN в 23.12 сутринта) → {"skip": [заглавия], "tickers": [...]} — на главната и в имейла не се показват; в одита остават. Правилото е това на Г5
    (late_news). Заглавие, избрано от подбора по съдържание, остава. Чиста функция; провал → нищо не се маха.
    """
    try:
        keep = {w.get("ticker") for w in brief.get("watch") or []} | card_tickers(brief)
        skip, tick = [], []
        for n in brief.get("news") or []:
            ours = [t for t in n.get("ours") or [] if t]
            if isinstance(n, dict) and n.get("forced") == "ours" and ours and not any(t in keep for t in ours):
                skip.append(n.get("headline"))
                tick += [t for t in ours if t not in tick]
        return {"skip": skip, "tickers": tick}
    except Exception:
        return {"skip": [], "tickers": []}


def ours_keep(brief: dict | None) -> list[str] | None:
    """
    23.12.2026 (пакет 23.12-б, т. 6): тикърите, чиито нови заглавия влизат в имейла в 15:05 („Нови заглавия за нашите тикъри“) — наблюдаваните и днешните карти,
    както late_news на главната (Г5) и news_books_only сутринта (В3); тикър само от книгите (AAPL 23.12) — само в одита. Провал / без бриф → None (без филтър).
    """
    if not brief:
        return None
    try:
        return sorted({w.get("ticker") for w in brief.get("watch") or [] if w.get("ticker")} | card_tickers(brief))
    except Exception:
        return None


def ours_split(ours: list[dict] | None, keep: list[str] | None) -> tuple[list[dict], dict]:
    """Заглавията за нашите тикъри → (за имейла, {"skip", "tickers"} — само от книгите, за books_only_note); keep None → всички, както до 23.12. Чиста функция."""
    ours = list(ours or [])
    if keep is None:
        return ours, {"skip": [], "tickers": []}
    k = set(keep)
    show = [x for x in ours if any(t in k for t in x.get("tickers") or [])]
    skip = [x for x in ours if x not in show]
    tick: list[str] = []
    for x in skip:
        tick += [t for t in x.get("tickers") or [] if t not in tick]
    return show, {"skip": [x.get("title") for x in skip], "tickers": tick}


def books_only_note(nb: dict | None) -> str | None:
    """„2 заглавия — за тикъри само от книгите (AAPL, SN): само в одитната страница.“ (един и същ ред на двете страници). Чиста функция."""
    k = len((nb or {}).get("skip") or [])
    if not k:
        return None
    return f"{k} {'заглавие' if k == 1 else 'заглавия'} — за тикъри само от книгите ({', '.join(nb['tickers'])}): само в одитната страница."


def late_news(brief: dict) -> dict:
    """
    Заглавията за нашите тикъри след сутрешния бриф → {"by": {тикър: [{"title", "source"}]}, "other": [{"tickers", "title", "source"}]} — под тикъра в „Наблюдавани“;
    other — за днешните карти, които не са в списъка (един ред под таблицата). 22.12.2026 (пакет 22.12, Г5): само наблюдаваните и днешните карти (CANSLIM,
    „Чака пробив“, Kullamägi, GLB, EP); тикър само от книгите (AAPL на 21 и 22.12) — само в одита (карето в 15:05 там е цялото).
    """
    watch = {w.get("ticker") for w in brief.get("watch") or []}
    cards = card_tickers(brief)
    by: dict = {}
    other = []
    for x in ((brief.get("preopen") or {}).get("news") or {}).get("ours") or []:
        row = {"title": strip_tail(x.get("title"), x.get("source")), "source": x.get("source") or ""}
        hit = [t for t in x.get("tickers") or [] if t in watch]
        for t in hit:
            by.setdefault(t, []).append(row)
        rest = [t for t in x.get("tickers") or [] if t not in watch and t in cards]
        if rest:
            other.append({**row, "tickers": rest})
    return {"by": by, "other": other, "earnings": [r.get("text") for r in (brief.get("preopen") or {}).get("watch_earnings") or [] if r.get("text")]}


# ── Предупрежденията ───────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────

# източник на brief["data_warnings"] → секцията, която засяга; None — само в одита (има резерва, засяга книга / белег или вече е в състоянието на скенера)
_WARN_AT = {"screener": None, "glb": None, "qm_breakout": None, "qm_ep": None, "universe": "canslim", "data_canary": "canslim", "corp_actions": "canslim", "spinoff": None,
            "insider": None, "news": "news", "watch": "watch", "sector_rotation": "sectors", "distribution_days": None, "breadth": "thermo", "fred": "thermo", "macro": "macro",
            "preopen": "preopen", "email": None, "options_record": None, "quote": None}


def short_warning(msg: str | None, n: int = 170) -> str:
    """Първото изречение на банера, без обяснението след „ — това НЕ значи …“; най-много n знака."""
    t = re.split(r"\s+—\s+(?:това|празн|липсата|те )|(?<=[а-яa-z0-9)»“])\.\s+(?=[А-ЯA-Z])|;\s+(?:това|повторн)", (msg or "").strip(), maxsplit=1)[0].rstrip(" .;")
    return t if len(t) <= n else t[: n - 1].rsplit(" ", 1)[0] + "…"


def warnings(brief: dict) -> dict[str, list[str]]:
    """{секция: [кратък текст]}; непознат източник → „top“ (никога тихо). Здравната проверка (health:*) — в одита: застоялият бар е при скенерите, книгите са в одита."""
    out = {k: [] for k in SECTIONS}
    for k, v in scan_warnings(brief).items():
        out[k] += v
    for w in brief.get("data_warnings") or []:
        src = str(w.get("source") or "")
        if src.startswith("health:"):
            continue
        if src in ("screener", "glb", "qm_breakout", "qm_ep"):                        # скенерът вече каза защо; иначе — текстът на банера
            sec = {"qm_breakout": "qm", "qm_ep": "ep", "screener": "canslim"}.get(src, src)
            if out[sec]:
                continue
        else:
            sec = _WARN_AT.get(src, "top")
        if sec:
            out[sec].append(short_warning(w.get("message")))
    cut = {}
    for t in brief.get("ai_truncations") or []:                                       # отрязан AI отговор — до секцията, която засяга
        name = str(t.get("section") or "AI")
        low = name.lower()
        cut.setdefault("news" if re.search("новин|крипто|превод", low) else "watch" if "наблюдав" in low else "ep" if "пивот" in low or low.startswith("ep") else "top", []).append(name)
    for sec, names in cut.items():
        if sec == "news" and out["news"] and not any("превод" in n.lower() for n in names):      # същото вече е казано от банера на новините
            continue
        out[sec].append(f"непълен AI отговор: {', '.join(dict.fromkeys(names))}")
    return out


# ── Всичко ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────

def build(brief: dict) -> dict:
    """Данните за главната; секция, която не се подреди → None и предупреждение („виж одита“), останалите — нормално."""
    try:
        warn = warnings(brief)
    except Exception as e:
        print(f"[main_page] предупрежденията: {type(e).__name__}: {e}")
        warn = {**{k: [] for k in SECTIONS}, "top": ["състоянието на данните не се подреди — виж одита"]}
    out = {"warn": warn}
    for key, fn, sec, empty in (("header", header, "top", {"parts": [], "change": None}), ("moves", moves, "top", []), ("overnight", overnight, "overnight", None),
                                ("themes", themes, "themes", None), ("preopen", preopen_box, "preopen", None), ("thermo", thermo, "thermo", []),
                                ("calendar", calendar, "calendar", None), ("bls", bls_key, "calendar", None),
                                ("scan", scanners, "canslim", {"unknown": True, **{k: {"tiles": [], "market_gap": None, "bounce": []} for k in SCANNERS}}),
                                ("radar", radar, "canslim", []), ("trend", trend, "canslim", []), ("late", late_news, "watch", {"by": {}, "other": [], "earnings": []})):
        try:
            out[key] = fn(brief)
        except Exception as e:
            out[key] = empty
            warn[sec].append("част от секцията не се подреди — виж одита")
            print(f"[main_page] {key}: {type(e).__name__}: {e}")
    warn["thermo"] += out["thermo"]
    for s in out["scan"].get("failed") or []:
        warn[s].append("картите не се подредиха — виж одита")
    for key in ("overnight", "calendar"):
        warn[key] += (out[key] or {}).get("warn") or []
    if out["preopen"]:
        warn["preopen"] += out["preopen"]["warn"]
    out["warn"] = {k: list(dict.fromkeys(v)) for k, v in warn.items()}
    return out


def for_template(brief: dict) -> dict:
    """build() + двата речника за CANSLIM: new_canslim {тикър: плочка} и canslim_cards — тикърите с пълна карта (Action и „Чака пробив“); новите извън тях са само ред."""
    from src import render
    out = build(brief)
    out["new_canslim"] = {t["ticker"]: t for t in out["scan"]["canslim"]["tiles"]}
    out["news_books"] = news_books_only(brief)                                         # 23.12.2026 (В3)
    try:
        act = [c for c in brief.get("action") or [] if not render.is_trend(c)]
        wait = render.split_canslim([c for c in brief.get("watchlist") or [] if not render.is_trend(c)])[0]
        out["canslim_cards"] = {c.get("ticker") for c in act + wait}
    except Exception as e:                                                             # повредена карта — редовете остават, без „пълна карта“; имейлът също стои на тази функция
        out["canslim_cards"] = set()
        print(f"[main_page] пълните карти: {type(e).__name__}: {e}")
    return out

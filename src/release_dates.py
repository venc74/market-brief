"""
24.12.2026 (dates-2912): официалната дата на публикуване на основните данни — втори източник за датата в календара на седмицата (Nasdaq / ForexFactory).

Реално: молбите за помощ за седмицата до 19.12 (181K) излязоха в сряда, 23.12 (DOL: „EMBARGOED UNTIL 8:30 A.M. (Eastern) Wednesday, December 23, 2026“; федералните
служби бяха затворени на 24.12 — обявата в календара на Fed), а календарът ги държеше за 24.12 (ForexFactory, пренесено от брифа на 23.12) и карето в 15:05 на 24.12 ги
показа като „Данни днес, 14:30“. FRED беше със същия ден назад (графикът на FRED — 24.12, серията ICSA — „Updated: Dec 24, 2026“), затова FRED НЕ е източник на датата —
само потвърждава, че периодът е излязъл (econ_actuals._fred_value — последното наблюдение срещу очаквания период, не „ново ли е числото“: 181K → 181K).

Източници на датата (решение на Венци, 24.12 — вариант A):
  • BEA — release_dates.json (БВП, PCE / личните доходи и разходи);
  • Census — графикът (списъкът; текущата година и следващата): поръчките на дълготрайни стоки, новите жилища, строителството, търговията на дребно;
  • Fed — json/calendar.json: G.17 (промишленото производство) и обявите „Federal government offices will be closed on …“ (за правилото на молбите);
  • BLS — config.BLS_RELEASE_DATES (само дати, преписани от официалния график; BLS отказва на скрипт — 403);
  • молбите — ПРАВИЛО, извод, не потвърдена дата: четвъртък; при затворени федерални служби в четвъртък — сряда; ако и в сряда — предишният работен ден, „непотвърдено“
    (DOL отказва на скрипт — 403).
Останалите (ISM, Michigan, Conference Board, NAR, регионалните индекси на Fed) — „не е сверена“, не грешка. Разминаване ≤ config.RELEASE_DATES_MATCH_DAYS дни → официалната
дата, с бележка в одита; по-голямо — друго издание (ревизия, окончателно), не преместване (Building Permits на Nasdaq на 25.11 при графика на Census 18.11).
Всяко теглене — в try; провал → източникът „не се изтегли“ в одита и събитията му — „не е сверена“.
"""
from __future__ import annotations

import datetime as dt
import html as _html
import json
import re

import config

_WD = ("понеделник", "вторник", "сряда", "четвъртък", "петък", "събота", "неделя")
_MONTHS = {m: i for i, m in enumerate(("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"), 1)}


def _dm(iso: str) -> str:
    return f"{iso[8:10]}.{iso[5:7]}"


def _d(x) -> dt.date:
    return x if isinstance(x, dt.date) else dt.date.fromisoformat(str(x)[:10])


# събитието (името в календара — econ_calendar.KEY_EVENTS) → източник и изданията му (Census / BEA — началото на името в графика; Fed — началото на заглавието)
SOURCES = [
    (re.compile(r"^Initial Jobless Claims$"), "rule", None),
    (re.compile(r"^Nonfarm Payrolls$|^Unemployment Rate$|^Average Hourly Earnings"), "BLS", "empsit"),
    (re.compile(r"^(?:Core )?CPI$"), "BLS", "cpi"),
    (re.compile(r"^(?:Core )?PPI$"), "BLS", "ppi"),
    (re.compile(r"^JOLTS Job Openings$"), "BLS", "jolts"),
    (re.compile(r"^GDP(?: \(QoQ\))?$|^GDP Price Index$"), "BEA", ("Gross Domestic Product",)),
    (re.compile(r"^(?:Core )?PCE Price Index"), "BEA", ("Personal Income and Outlays",)),
    # поръчките: изпреварващото издание и пълният доклад (M3) — Nasdaq може да покаже ревизията в деня на пълния доклад
    (re.compile(r"^(?:Core )?Durable Goods Orders$"), "Census", ("Advance Report on Durable Goods", "Full Report - Manufacturers' Shipments")),
    (re.compile(r"^New Home Sales$"), "Census", ("New Residential Sales",)),
    (re.compile(r"^Housing Starts$|^Building Permits$"), "Census", ("New Residential Construction",)),
    (re.compile(r"^(?:Core )?Retail Sales$"), "Census", ("Advance Monthly Sales for Retail",)),
    (re.compile(r"^Industrial Production$"), "Fed", ("G.17",)),
]
BLS_NAMES = {"empsit": "Employment Situation", "cpi": "CPI", "ppi": "PPI", "jolts": "JOLTS"}


def source_of(event: str) -> tuple[str | None, object]:
    for rx, src, key in SOURCES:
        if rx.search(str(event or "")):
            return src, key
    return None, None


# ── Федералните служби: празниците по закона (5 U.S.C. 6103) + обявите на Fed + config.FEDERAL_OFFICE_CLOSURES ─────────────────────────────────────────────────────

def _nth(year: int, month: int, weekday: int, n: int) -> dt.date:
    d = dt.date(year, month, 1)
    d += dt.timedelta(days=(weekday - d.weekday()) % 7)
    return d + dt.timedelta(weeks=n - 1)


def _last(year: int, month: int, weekday: int) -> dt.date:
    d = dt.date(year, month + 1, 1) - dt.timedelta(days=1) if month < 12 else dt.date(year, 12, 31)
    return d - dt.timedelta(days=(d.weekday() - weekday) % 7)


def _observed(d: dt.date) -> dt.date:
    return d - dt.timedelta(days=1) if d.weekday() == 5 else d + dt.timedelta(days=1) if d.weekday() == 6 else d


def federal_holidays(year: int) -> dict[str, str]:
    """Федералните празници по 5 U.S.C. 6103, с почивния ден (събота → петък, неделя → понеделник). {ISO: име}. Чиста функция."""
    fixed = [((1, 1), "New Year's Day"), ((6, 19), "Juneteenth"), ((7, 4), "Independence Day"), ((11, 11), "Veterans Day"), ((12, 25), "Christmas Day")]
    out = {_observed(dt.date(year, m, d)).isoformat(): n for (m, d), n in fixed}
    out.update({_nth(year, 1, 0, 3).isoformat(): "Martin Luther King Jr. Day", _nth(year, 2, 0, 3).isoformat(): "Washington's Birthday",
                _last(year, 5, 0).isoformat(): "Memorial Day", _nth(year, 9, 0, 1).isoformat(): "Labor Day", _nth(year, 10, 0, 2).isoformat(): "Columbus Day",
                _nth(year, 11, 3, 4).isoformat(): "Thanksgiving Day"})
    nxt = _observed(dt.date(year + 1, 1, 1))                                      # 1 януари в събота → почивният ден е 31.12 предишната година
    if nxt.year == year:
        out[nxt.isoformat()] = "New Year's Day"
    return out


def closed(d, off: dict | None = None) -> str | None:
    """Федералните служби затворени на d → причината („Christmas Day“, „обява на Fed …“, „уикенд“); иначе None. Чиста функция."""
    d = _d(d)
    if d.weekday() >= 5:
        return "уикенд"
    iso = d.isoformat()
    h = federal_holidays(d.year).get(iso)
    if h:
        return h
    extra = dict(getattr(config, "FEDERAL_OFFICE_CLOSURES", {}) or {})
    extra.update((off or {}).get("closures") or {})
    return extra.get(iso)


def claims_date(cal_date, off: dict | None = None) -> dict:
    """
    Правилото за молбите (извод, не потвърдена дата): четвъртъкът на седмицата на cal_date; затворени федерални служби в четвъртък → сряда; затворени и в сряда →
    предишният работен ден, „непотвърдено“. → {"date", "note", "confirmed": False}; note — None за обикновен четвъртък. Чиста функция.
    """
    d = _d(cal_date)
    thu = d + dt.timedelta(days=3 - d.weekday())
    why_thu = closed(thu, off)
    if not why_thu:
        return {"date": thu.isoformat(), "note": None, "confirmed": False}
    wed = thu - dt.timedelta(days=1)
    why_wed = closed(wed, off)
    if not why_wed:
        return {"date": wed.isoformat(), "confirmed": False,
                "note": f"по правило: федералните служби са затворени в четвъртък {_dm(thu.isoformat())} ({why_thu}) → сряда {_dm(wed.isoformat())}"}
    p = wed - dt.timedelta(days=1)
    while closed(p, off):
        p -= dt.timedelta(days=1)
    return {"date": p.isoformat(), "confirmed": False,
            "note": f"по правило: федералните служби са затворени в четвъртък {_dm(thu.isoformat())} ({why_thu}) и в сряда {_dm(wed.isoformat())} ({why_wed}) → "
                    f"предишният работен ден, {_WD[p.weekday()]} {_dm(p.isoformat())} — непотвърдено"}


# ── Разбор на официалните графици (чисти функции) ────────────────────────────────────────────────────────────────────────────────────────────────────────────────

def parse_bea(payload) -> dict[str, list[str]]:
    """BEA release_dates.json → {името на изданието: [ISO дати по Ню Йорк]}. Чиста функция."""
    from zoneinfo import ZoneInfo
    ny = ZoneInfo("America/New_York")
    out = {}
    for name, v in (payload or {}).items() if isinstance(payload, dict) else ():
        if not isinstance(v, dict):
            continue
        ds = set()
        for x in v.get("release_dates") or []:
            try:
                ds.add(dt.datetime.fromisoformat(str(x)).astimezone(ny).date().isoformat())
            except (TypeError, ValueError):
                continue
        if ds:
            out[str(name)] = sorted(ds)
    return out


def parse_census(text: str) -> dict[str, list[str]]:
    """Графикът на Census (calendar-listview*.html) → {показателя: [ISO дати]}; редът — „име | January 4, 2027 | 10:00 AM | период“. Чиста функция."""
    out: dict = {}
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", str(text or ""), re.S):
        cells = [re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", c))).strip() for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
        if len(cells) < 2:
            continue
        m = re.fullmatch(r"([A-Z][a-z]+) (\d{1,2}), (\d{4})", cells[1])
        if not m or m.group(1) not in _MONTHS:
            continue
        try:
            iso = dt.date(int(m.group(3)), _MONTHS[m.group(1)], int(m.group(2))).isoformat()
        except ValueError:
            continue
        out.setdefault(cells[0], set()).add(iso)
    return {k: sorted(v) for k, v in out.items()}


_CLOSE_RX = re.compile(r"offices(?: in Washington, D\.C\.,?)? will be closed (?:on )?(?:[A-Z][a-z]+day,? )?([A-Z][a-z]+) (\d{1,2}), (\d{4})", re.I)


def _plain(s) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", _html.unescape(_html.unescape(str(s or ""))))).strip()


def parse_fed(payload) -> dict:
    """
    Календарът на Fed (json/calendar.json) → {"closures": {ISO: текст}, "G.17": [ISO]}. Затваряне — само обява „offices … will be closed on <дата>“ (24.12.2026, 24.12.2020,
    09.01.2025 — денят на траур); „are closed … due to inclement weather“ с „all releases as scheduled“ — не (изданията излизат). Празниците (вид „Other“, „Holiday - …“) — също.
    Чиста функция.
    """
    out = {"closures": {}, "G.17": []}
    if not isinstance(payload, dict):
        return out
    for a in payload.get("announcement") or []:
        t = _plain((a or {}).get("title") if isinstance(a, dict) else "")
        m = _CLOSE_RX.search(t)
        if m and m.group(1).capitalize() in _MONTHS:
            try:
                iso = dt.date(int(m.group(3)), _MONTHS[m.group(1).capitalize()], int(m.group(2))).isoformat()
            except ValueError:
                continue
            out["closures"][iso] = "обява на Fed: " + t[:m.end()]
    g17 = set()
    for e in payload.get("events") or []:
        if not isinstance(e, dict):
            continue
        title, month = _plain(e.get("title")), str(e.get("month") or "")
        if not re.fullmatch(r"\d{4}-\d\d", month):
            continue
        for day in re.findall(r"\d{1,2}", str(e.get("days") or "")):
            try:
                iso = dt.date(int(month[:4]), int(month[5:]), int(day)).isoformat()
            except ValueError:
                continue
            if title.startswith("G.17"):
                g17.add(iso)
            elif e.get("type") == "Other" and title.startswith("Holiday"):
                out["closures"].setdefault(iso, "Fed: " + title.replace("Holiday - ", ""))
    out["G.17"] = sorted(g17)
    return out


# ── Мрежа ────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────

def _text(raw) -> str:
    """
    Отговорът като текст: байтовете — UTF-8 без BOM. Календарът на Fed (calendar.json) започва с BOM (EF BB BF) и сървърът не казва кодировката — с r.text на живо
    (24.12) json.loads падаше с JSONDecodeError („Fed: не се изтегли“), а тестът го подаваше вече декодиран и не го видя. Сега тестовете подават суровите байтове.
    """
    if isinstance(raw, (bytes, bytearray)):
        return bytes(raw).decode("utf-8-sig", errors="replace")
    return str(raw).lstrip("\ufeff")


def _get(url: str, get=None) -> str:
    if get is not None:
        return _text(get(url))
    import requests
    r = requests.get(url, headers={"User-Agent": config.RELEASE_DATES_UA}, timeout=config.RELEASE_DATES_TIMEOUT_SEC)
    r.raise_for_status()
    return _text(r.content)


def _err(e: Exception) -> str:
    code = getattr(getattr(e, "response", None), "status_code", None)
    return f"HTTP {code}" if code else type(e).__name__


def _needed(src: str) -> tuple:
    return tuple(n for _, s, names in SOURCES if s == src for n in (names or ()))


def _keep(d: dict, names: tuple, lo: str, hi: str) -> dict:
    """Само изданията, които ни трябват, и датите в прозореца [lo, hi] — компактно за брифа."""
    out = {}
    for k, v in (d or {}).items():
        if any(k.startswith(n) for n in names):
            ds = [x for x in v if lo <= x <= hi]
            if ds:
                out[k] = ds
    return out


def fetch_official(today, get=None) -> dict:
    """
    Мрежа: BEA, Census (графикът за текущата година и следващата), Fed → {"bea", "census", "fed", "closures", "errors", "fetched"}; само нужните издания и дати
    от today − RELEASE_DATES_KEEP_BACK_DAYS до today + RELEASE_DATES_KEEP_AHEAD_DAYS. Всеки източник в try — провал → errors[източник]; не вдига.
    """
    today = _d(today)
    lo = (today - dt.timedelta(days=config.RELEASE_DATES_KEEP_BACK_DAYS)).isoformat()
    hi = (today + dt.timedelta(days=config.RELEASE_DATES_KEEP_AHEAD_DAYS)).isoformat()
    off = {"fetched": today.isoformat(), "bea": {}, "census": {}, "fed": {}, "closures": {}, "errors": {}}
    try:
        off["bea"] = _keep(parse_bea(json.loads(_get(config.RELEASE_DATES_BEA_URL, get))), _needed("BEA"), lo, hi)
    except Exception as e:
        off["errors"]["BEA"] = _err(e)
        print(f"[release_dates] BEA: {type(e).__name__}: {e}")
    cen, errs = {}, []
    for url in dict.fromkeys(u.format(year=today.year) for u in config.RELEASE_DATES_CENSUS_URLS):
        try:
            for k, v in parse_census(_get(url, get)).items():
                cen[k] = sorted(set(cen.get(k, [])) | set(v))
        except Exception as e:
            errs.append(_err(e))
            print(f"[release_dates] Census {url}: {type(e).__name__}: {e}")
    off["census"] = _keep(cen, _needed("Census"), lo, hi)
    if errs and not off["census"]:
        off["errors"]["Census"] = ", ".join(dict.fromkeys(errs))
    try:
        fed = parse_fed(json.loads(_get(config.RELEASE_DATES_FED_URL, get)))
        off["fed"] = {"G.17": [x for x in fed["G.17"] if lo <= x <= hi]}
        off["closures"] = {k: v for k, v in fed["closures"].items() if lo <= k <= hi}
    except Exception as e:
        off["errors"]["Fed"] = _err(e)
        print(f"[release_dates] Fed: {type(e).__name__}: {e}")
    return off


# ── Сверката ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────

def bls_dates(key: str) -> list[str]:
    return sorted((getattr(config, "BLS_RELEASE_DATES", {}) or {}).get(key) or [])


def _match(cal: dt.date, dates: list[str]) -> str | None:
    """Най-близката официална дата до cal в рамките на config.RELEASE_DATES_MATCH_DAYS; няма → None."""
    best = None
    for x in dates or []:
        k = abs((_d(x) - cal).days)
        if k <= config.RELEASE_DATES_MATCH_DAYS and (best is None or k < best[0]):
            best = (k, x)
    return best[1] if best else None


def official(event: str, cal_date, off: dict | None = None) -> dict:
    """
    Датата на събитието в календара (cal_date) срещу официалния график → {"event", "cal_date", "date", "status" ("same" / "moved" / "unchecked"), "basis", "note", "reason"}.
    off — fetch_official(...) (или week_calendar["official"] от брифа); без него — само правилото за молбите и графикът на BLS от config.py. Чиста функция.
    """
    cal = _d(cal_date)
    base = {"event": event, "cal_date": cal.isoformat(), "date": None, "status": "unchecked", "basis": None, "note": None, "reason": None}
    src, key = source_of(event)
    off = off or {}
    if src is None:
        return {**base, "reason": "няма официален график, който се чете от скрипт"}
    if src == "rule":
        c = claims_date(cal, off)
        return {**base, "date": c["date"], "status": "same" if c["date"] == cal.isoformat() else "moved", "basis": "правило", "note": c["note"]}
    if src == "BLS":
        dates = bls_dates(key)
        what = f"BLS ({BLS_NAMES.get(key, key)}, config.py)"
        if not dates:
            return {**base, "reason": f"графикът на {what} е празен"}
        hit = _match(cal, dates)
        if not hit:
            return {**base, "reason": f"няма дата в графика на {what} до ±{config.RELEASE_DATES_MATCH_DAYS} дни" + (f" — списъкът стига до {_dm(dates[-1])}.{dates[-1][:4]}" if dates[-1] < cal.isoformat() else "")}
        return {**base, "date": hit, "status": "same" if hit == cal.isoformat() else "moved", "basis": f"графикът на {what}",
                "note": None if hit == cal.isoformat() else f"по графика на {what}: {_WD[_d(hit).weekday()]} {_dm(hit)}"}
    bucket = {"BEA": off.get("bea"), "Census": off.get("census"), "Fed": off.get("fed")}[src]
    if (off.get("errors") or {}).get(src):
        return {**base, "reason": f"графикът на {src} не се изтегли ({off['errors'][src]})"}
    if not bucket:
        return {**base, "reason": f"графикът на {src} не е наличен"}
    dates = sorted({x for k, v in bucket.items() if any(k.startswith(n) for n in key) for x in v})
    hit = _match(cal, dates)
    what = src + (f" ({key[0]})" if src == "Fed" else "")
    if not hit:
        return {**base, "reason": f"няма дата в графика на {what} до ±{config.RELEASE_DATES_MATCH_DAYS} дни"}
    return {**base, "date": hit, "status": "same" if hit == cal.isoformat() else "moved", "basis": f"графикът на {what}",
            "note": None if hit == cal.isoformat() else f"по графика на {what}: {_WD[_d(hit).weekday()]} {_dm(hit)}"}


def compact(off: dict | None) -> dict:
    """Какво се пази в брифа (week_calendar["official"]) — за карето в 15:05 и „Данни вчера“ на следващия ден."""
    off = off or {}
    return {k: off.get(k) for k in ("fetched", "bea", "census", "fed", "closures", "errors") if k in off}


def apply_week(week: dict, today, off: dict | None = None) -> dict:
    """
    Календарът на седмицата → по официалната дата. Ред с друга официална дата: махнат от деня на календара; бъдещ ден в седмицата → там (moved_from, date_note);
    минал → week["released_early"] (излязло преди днес — не е „днес“); след седмицата → само бележка. Всяко преместване — ред в week["official_moves"] (одитът);
    несверените — week["official_unchecked"] (събитие → причина). Мутира и връща week. Не вдига.
    """
    if not isinstance(week, dict):
        return week
    today = _d(today)
    off = off or {}
    days = {d["date"]: d for d in week.get("days") or [] if isinstance(d, dict) and d.get("date") and not d.get("closed")}
    moves, early, unchecked, incoming = [], [], {}, {}
    for iso, day in sorted(days.items()):
        keep = []
        for r in day.get("econ") or []:
            ev = str(r.get("event") or "")
            try:
                o = official(ev, iso, off)
            except Exception as e:                                                   # сверката не спира календара
                print(f"[release_dates] {ev} {iso}: {type(e).__name__}: {e}")
                keep.append(r)
                continue
            if o["status"] == "unchecked":
                unchecked.setdefault(ev, o["reason"])
            if o["status"] != "moved":
                keep.append(r)
                continue
            tgt = o["date"]
            src = (r.get("source") or "Nasdaq") + (f", от {_dm(r['stale_from'])}" if r.get("stale_from") else "")
            note = f"{ev} — по официалния график {_WD[_d(tgt).weekday()]} {_dm(tgt)}, не {_dm(iso)} ({src}); {o['note']}"
            if tgt < today.isoformat():
                early.append({"event": ev, "date": tgt, "cal_date": iso, "source": r.get("source") or "Nasdaq", "basis": o["basis"], "note": o["note"],
                              **{k: r[k] for k in ("time_ny", "consensus", "previous", "kind") if r.get(k)}})
                note += " — излязло преди днес"
            elif tgt in days:
                incoming.setdefault(tgt, []).append({**r, "date": tgt, "moved_from": iso, "date_note": o["note"], "date_basis": o["basis"]})
            else:
                note += " — извън седмицата"
            moves.append(note)
        day["econ"] = keep
    for tgt, rows in incoming.items():
        have = {str(x.get("event")) for x in days[tgt].get("econ") or []}
        days[tgt]["econ"] = list(days[tgt].get("econ") or []) + [x for x in rows if str(x.get("event")) not in have]
        days[tgt].pop("econ_empty", None)
    week["official"] = compact(off)
    week["official_moves"] = list(dict.fromkeys(moves))
    week["official_unchecked"] = unchecked
    if early:
        week["released_early"] = early
    if moves:
        print(f"[release_dates] {'; '.join(week['official_moves'])}")
    return week


def apply_week_safe(week: dict, today, off: dict | None = None) -> dict:
    """apply_week в обвивка: провал → календарът остава, както е, с бележка в одита (week["official_error"]). Не вдига."""
    try:
        return apply_week(week, today, off)
    except Exception as e:
        print(f"[release_dates] сверката на датите: {type(e).__name__}: {e}")
        if isinstance(week, dict):
            week["official_error"] = type(e).__name__
        return week


def bls_warning(today) -> str | None:
    """Графикът на BLS в config.py свършва след по-малко от config.BLS_RELEASE_DATES_WARN_DAYS дни (най-краткият списък) → предупреждение за одита; иначе None."""
    today = _d(today)
    ends = {BLS_NAMES[k]: bls_dates(k)[-1] for k in BLS_NAMES if bls_dates(k)}
    if not ends:
        return "⚠ Графикът на BLS в config.py е празен — датите на NFP, CPI, PPI и JOLTS не са сверени"
    name, last = min(ends.items(), key=lambda kv: kv[1])
    left = (_d(last) - today).days
    if left >= config.BLS_RELEASE_DATES_WARN_DAYS:
        return None
    return (f"⚠ Графикът на BLS в config.py стига до {_dm(last)}.{last[:4]} ({name})" + (f" — остават {left} дни" if left >= 0 else " — изтекъл")
            + f"; допиши следващите дати от официалния график ({config.BLS_RELEASE_DATES_SOURCE})")


def audit_lines(week: dict | None, today=None) -> list[str]:
    """Редовете за одита (календарът на седмицата): преместените, несверените, източниците, предупреждението за BLS. Стар бриф без сверката → []. Чиста функция."""
    w = week or {}
    if w.get("official_error") and "official" not in w:
        return [f"⚠ Сверката на датите с официалните графици пропадна ({w['official_error']}) — датите са по календара"]
    if "official" not in w:
        return []
    out = [f"Официална дата: {m}" for m in w.get("official_moves") or []]
    errs = (w.get("official") or {}).get("errors") or {}
    srcs = ", ".join(f"{s}" + (f" (не се изтегли: {errs[s]})" if errs.get(s) else "") for s in ("BEA", "Census", "Fed"))
    out.append(f"Датите на данните — сверени с официалните графици: {srcs}, графикът на BLS (config.py); молбите — по правило (четвъртък; при затворени федерални служби — сряда).")
    un = w.get("official_unchecked") or {}
    if un:
        by: dict = {}
        for ev, why in un.items():
            by.setdefault(why, []).append(ev)
        out.append("Не са сверени: " + "; ".join(f"{', '.join(evs)} ({why})" for why, evs in by.items()))
    if today is not None:
        wn = bls_warning(today)
        if wn:
            out.append(wn)
    return out

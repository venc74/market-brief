"""
04.12.2026 (пакет 30.11–04.12, Б8): данните след 08:30 Ню Йорк в карето в 15:05 — ЧИСЛА, не заглавия; и кои предстоят и кога.

До 04.12 карето търсеше само заглавия в RSS фийдовете. На 04.12 NFP беше −6K при консенсус 92K (календарът на Nasdaq сутринта), а карето каза „заглавия в източниците няма,
а календарът очаква днес … Michigan Consumer Sentiment (10:00)“ — и 10:00 се четеше като вече излязло. Сега:
  • ключовите (Nonfarm Payrolls, Unemployment Rate, Average Hourly Earnings, CPI, Core CPI, PPI, Core PPI) — от BLS (публичният API v1, без ключ; една заявка за всички серии
    на деня): резултат за месеца на изданието, консенсус и предишно — от календара на Nasdaq; при NFP и ревизираното предишно от BLS;
  • молбите за помощ (Initial Jobless Claims) — изданието на DoL не е достъпно за скрипт (www.dol.gov/ui/data.pdf → 403 на 05.12; базата на ETA, oui.doleta.gov, изостава с
    3 седмици — последната седмица там беше 07.11), затова числото е фактът от календара на Nasdaq, с етикет „Nasdaq“; без факт — казва го;
  • останалите излезли (ISM, JOLTS, GDP …) — фактът от Nasdaq, ако го има;
  • предстоящите — часът (Ню Йорк и Берлин), консенсусът.
BLS не стига / месецът още не е публикуван → изрично (≠ „няма“). BLS няма октомври 2025 за CPI и домакинското проучване (спирането на правителството през 2025) — г/г за
октомври 2026 не се смята; редът казва „BLS няма октомври 2025 — г/г не се смята“ и показва факта от календара (не сравнява м/м с консенсуса за г/г). Чисти функции освен fetch_bls.
07.12.2026: ключът за v2 (тайната BLS_API_KEY) — fetch_bls го подава в тялото на заявката, key_check (сутрешният бриф) казва валиден / невалиден / липсва, key_line — редът на
страницата; без ключ — v1, както досега. BLS връща ключа дословно в грешката — redact() го маха преди всеки текст.
"""
from __future__ import annotations

import datetime as dt
import re

import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
import config

_MONTHS = ("януари", "февруари", "март", "април", "май", "юни", "юли", "август", "септември", "октомври", "ноември", "декември")

# Събитието в календара на Nasdaq → сериите на BLS. "level" — стойността (безработица); "diff_k" — промяна на нивото в хиляди (NFP); "mom" — % спрямо предишния месец
# (сезонно изгладената серия), "yoy" — % спрямо същия месец на миналата година (неизгладената, както ги дава BLS). Двойките m/m и y/y в Nasdaq са с едно име — коя е коя,
# решава близостта до консенсуса (или до предишното).
SPECS = {
    "Nonfarm Payrolls": {"calc": "diff_k", "series": "CES0000000001"},
    "Unemployment Rate": {"calc": "level", "series": "LNS14000000"},
    "Average Hourly Earnings": {"calc": "mom_yoy", "series": "CES0500000003", "yoy_series": "CES0500000003"},
    "Average Hourly Earnings (YoY)": {"calc": "yoy", "series": "CES0500000003", "yoy_series": "CES0500000003"},
    "CPI": {"calc": "mom_yoy", "series": "CUSR0000SA0", "yoy_series": "CUUR0000SA0"},
    "Core CPI": {"calc": "mom_yoy", "series": "CUSR0000SA0L1E", "yoy_series": "CUUR0000SA0L1E"},
    "PPI": {"calc": "mom_yoy", "series": "WPSFD4", "yoy_series": "WPUFD4"},
    "Core PPI": {"calc": "mom_yoy", "series": "WPSFD4131", "yoy_series": "WPUFD4131"},
}
YOY_GUESS_PP = 1.0      # г/г не се смята (липсващ месец в BLS), а консенсусът е на повече от 1 п.п. от м/м → редът е г/г (CPI / AHE: м/м ~0.3, г/г ~3)
DOL_NOTE = "DoL: изданието не е достъпно за скрипт — числото е от календара на Nasdaq"


def _num(s) -> float | None:
    """„92K“ → 92.0, „−6K“ → −6.0, „4.1%“ → 4.1, „7.44M“ → 7.44; празно / нечислово → None."""
    m = re.search(r"[-−+]?\d+(?:[.,]\d+)?", str(s or "").replace(",", ""))
    return float(m.group(0).replace("−", "-")) if m else None


def _fmt_k(x: float) -> str:
    return f"{x:+.0f}K".replace("-", "−")


def _fmt_pct(x: float, signed: bool = True) -> str:
    return (f"{x:+.1f}%" if signed else f"{x:.1f}%").replace("-", "−")


def series_for(rows: list[dict] | None) -> list[str]:
    """Сериите на BLS за днешните събития (в реда на календара, без повторения)."""
    out = []
    for r in rows or []:
        sp = SPECS.get(str(r.get("event") or ""))
        for k in ("series", "yoy_series"):
            if sp and sp.get(k) and sp[k] not in out:
                out.append(sp[k])
    return out


KEY_WORDS = {"valid": "валиден", "invalid": "невалиден", "missing": "липсва", "unchecked": "не се провери"}     # 07.12.2026: редът „BLS ключ: …“


def redact(s, key: str | None = None) -> str:
    """07.12.2026: текстът без ключа — BLS връща ключа дословно в грешката („The key:<ключът> provided by the User is invalid“, пробата на 07.12); и всичко след „key:“."""
    s = str(s or "")
    key = config.BLS_API_KEY if key is None else key
    if key:
        s = s.replace(key, "***")
    return re.sub(r"(?i)(\bkey\s*:\s*)\S+", r"\1***", s)


def _post(url: str, body: dict, post=None) -> dict:
    if post is not None:
        return post(url, body)
    import requests
    r = requests.post(url, json=body, headers={"User-Agent": "market-brief/1.0", "Content-Type": "application/json"}, timeout=20)
    r.raise_for_status()
    return r.json()


def key_invalid(payload) -> bool:
    """Отговорът на v2 казва, че ключът е невалиден (REQUEST_NOT_PROCESSED + „… provided by the User is invalid“)."""
    p = payload if isinstance(payload, dict) else {}
    return p.get("status") != "REQUEST_SUCCEEDED" and any(re.search(r"(?i)\bkey\b.*\binvalid\b", str(m)) for m in p.get("message") or [])


def _bls_msg(payload, key: str) -> str:
    p = payload if isinstance(payload, dict) else {}
    return redact("BLS: " + ("; ".join(str(m) for m in p.get("message") or []) or str(p.get("status") or "непознат отговор")), key)[:140]


def fetch_bls(series: list[str], post=None, key: str | None = None) -> dict:
    """
    Една заявка за всички серии (мрежа). 07.12.2026: с ключ (config.BLS_API_KEY) — v2 (500 заявки на ден); без ключ — v1 (публичен, 25 заявки на ден), както досега;
    v2 отказа (невалиден ключ, лимит) / падна → v1 без ключ. Отговорът носи "_key_state" (valid / invalid / unchecked / missing); провалът на v1 — атрибута key_state.
    Вдига при провал или отговор без REQUEST_SUCCEEDED. Ключът е само в тялото на заявката към v2 — никога в адреса, в лога или в текста на грешката.
    """
    key = (config.BLS_API_KEY if key is None else key) or ""
    body = {"seriesid": list(series)}
    state = "missing"
    if key:
        y = dt.date.today().year
        try:
            p2 = _post(config.BLS_API_URL_V2, {**body, "startyear": str(y - 2), "endyear": str(y), "registrationkey": key}, post)
            if (p2 or {}).get("status") == "REQUEST_SUCCEEDED":
                return {**p2, "_key_state": "valid"}
            state = "invalid" if key_invalid(p2) else "unchecked"
            print(f"[bls] v2 с ключа: {KEY_WORDS[state]} ({_bls_msg(p2, key)}) — данните през v1 без ключ")
        except Exception as e:
            state = "unchecked"
            print(f"[bls] v2 с ключа не отговори ({type(e).__name__}) — данните през v1 без ключ")
    try:
        payload = _post(config.BLS_API_URL, body, post)
        if (payload or {}).get("status") != "REQUEST_SUCCEEDED":
            raise ValueError("BLS: " + ("; ".join(payload.get("message") or []) if isinstance(payload, dict) else "непознат отговор")[:160])
    except Exception as e:
        try:
            e.key_state = state
        except Exception:
            pass
        raise
    return {**payload, "_key_state": state}


def key_check(key: str | None = None, post=None) -> dict:
    """
    07.12.2026: сутрешният бриф — валиден ли е ключът: {"state": valid / invalid / missing / unchecked, "note"?}. Без ключ — без мрежа ("missing"); с ключ — една малка заявка
    към v2 (config.BLS_KEY_CHECK_SERIES, текущата и предишната година). Не вдига; "note" е без ключа.
    """
    key = (config.BLS_API_KEY if key is None else key) or ""
    if not key:
        return {"state": "missing"}
    y = dt.date.today().year
    try:
        p = _post(config.BLS_API_URL_V2, {"seriesid": [config.BLS_KEY_CHECK_SERIES], "startyear": str(y - 1), "endyear": str(y), "registrationkey": key}, post)
    except Exception as e:
        return {"state": "unchecked", "note": type(e).__name__}
    if isinstance(p, dict) and p.get("status") == "REQUEST_SUCCEEDED":            # „валиден“ — САМО успешен отговор на v2 на заявка с ключа, при това пускане
        return {"state": "valid"}
    if key_invalid(p):
        return {"state": "invalid"}
    return {"state": "unchecked", "note": _bls_msg(p, key)}


def _morning_is_newer(b: dict) -> bool:
    """
    07.12.2026: сутрешната проверка е по-новата от заявката в 15:05 — повторен сутрешен бриф СЛЕД 15:05 (main.preopen_today пази карето на деня). Сравнява часа на брифа
    (brief["generated_utc"]) с часа на карето (preopen date + time_ny). Без часове / нечетими → False (15:05 печели).
    """
    try:
        from zoneinfo import ZoneInfo
        p = b.get("preopen") or {}
        t_pre = dt.datetime.fromisoformat(f"{p['date']}T{p['time_ny']}").replace(tzinfo=ZoneInfo("America/New_York"))
        t_mor = dt.datetime.fromisoformat(str(b["generated_utc"]))
        if t_mor.tzinfo is None:
            t_mor = t_mor.replace(tzinfo=dt.timezone.utc)
        return t_mor > t_pre
    except Exception:
        return False


def key_line(brief: dict | None) -> dict | None:
    """
    07.12.2026: единственият ред на страницата — „BLS ключ: валиден / невалиден / липсва“ (+ „не се провери (причина)“). Последното известно: заявката в 15:05, ако е имало,
    иначе сутрешната проверка; повторен сутрешен бриф след 15:05 — неговата проверка (по-новата, _morning_is_newer); старите брифове (без поле) → None. И двете са от ДНЕС
    (сутрешният бриф взима само днешното каре — main.preopen_today; 15:05 — само днешния бриф). Ключът никога не е в реда.
    """
    b = brief or {}
    pre = ((b.get("preopen") or {}).get("econ_today") or {}).get("bls_key")
    mor = b.get("bls_key")
    k = mor if (pre and mor and _morning_is_newer(b)) else (pre or mor)
    if not isinstance(k, dict) or k.get("state") not in KEY_WORDS:
        return None
    st = k["state"]
    text = "BLS ключ: " + KEY_WORDS[st] + (f" ({redact(k['note'])})" if st == "unchecked" and k.get("note") else "")
    return {"text": text, "state": st, "color": {"valid": "muted", "missing": "muted", "invalid": "red", "unchecked": "yellow"}[st]}


def parse_bls(payload: dict | None) -> dict[str, dict[tuple[int, int], float]]:
    """Отговорът на BLS → {серия: {(година, месец): стойност}} (само месечните периоди M01–M12)."""
    out: dict = {}
    for s in ((payload or {}).get("Results") or {}).get("series") or []:
        d = out.setdefault(s.get("seriesID"), {})
        for x in s.get("data") or []:
            p = str(x.get("period") or "")
            v = _num(x.get("value"))
            if re.fullmatch(r"M(0[1-9]|1[0-2])", p) and v is not None:
                d[(int(x["year"]), int(p[1:]))] = v
    return out


def _prev(ym: tuple[int, int], k: int = 1) -> tuple[int, int]:
    y, m = ym
    m -= k
    while m <= 0:
        m += 12
        y -= 1
    return y, m


def expected_month(day: dt.date) -> tuple[int, int]:
    """Месецът, за който е изданието на `day` — предишният месец (заетост, CPI, PPI)."""
    return _prev((day.year, day.month))


def month_label(ym: tuple[int, int]) -> str:
    return f"{_MONTHS[ym[1] - 1]} {ym[0]}"


def bls_value(event: str, row: dict, data: dict, day: dt.date) -> dict:
    """
    Резултатът от BLS за едно събитие → {"actual", "num", "basis", "period", "revised_prev"?} или {"stale": "<месецът> още не е публикуван (последното — …)"} / {"missing": серия}.
    """
    sp = SPECS[event]
    want = expected_month(day)
    main = data.get(sp["series"]) or {}
    if not main:
        return {"missing": sp["series"]}
    latest = max(main)
    if latest != want:
        return {"stale": f"BLS още не е публикувал {month_label(want)} (последното — {month_label(latest)})", "period": month_label(want)}
    out = {"period": month_label(want), "source": f"BLS {sp['series']}"}
    if sp["calc"] == "level":
        v = main[want]
        return {**out, "num": v, "actual": _fmt_pct(v, signed=False), "basis": "ниво"}
    if sp["calc"] == "diff_k":
        p1, p2 = _prev(want), _prev(want, 2)
        if p1 not in main:
            return {"missing": sp["series"]}
        v = main[want] - main[p1]
        out.update(num=v, actual=_fmt_k(v), basis="промяна")
        if p2 in main:
            out["revised_prev"] = _fmt_k(main[p1] - main[p2])
        return out
    yoy_s = data.get(sp["yoy_series"]) or {}
    mom = (main[want] / main[_prev(want)] - 1) * 100 if _prev(want) in main else None
    yoy = (yoy_s[want] / yoy_s[(want[0] - 1, want[1])] - 1) * 100 if want in yoy_s and (want[0] - 1, want[1]) in yoy_s else None
    if sp["calc"] == "yoy":
        pick = "yoy"
    else:
        ref = _num(row.get("consensus"))
        ref = ref if ref is not None else _num(row.get("previous"))
        pick = "mom"
        if ref is not None and mom is not None and yoy is not None and abs(ref - yoy) < abs(ref - mom):
            pick = "yoy"
        elif ref is not None and mom is not None and yoy is None and abs(ref - mom) > YOY_GUESS_PP:
            pick = "yoy"                                                            # редът е г/г, а г/г не се смята — не сравнявай м/м с консенсуса за г/г
    v = mom if pick == "mom" else yoy
    if v is None:
        gap = _prev(want) if pick == "mom" else (want[0] - 1, want[1])
        src = main if pick == "mom" else yoy_s
        if src and gap not in src:                                                  # 05.12: BLS няма октомври 2025 (CPI, домакинското проучване) — спирането на правителството
            return {"missing": sp["series"] if pick == "mom" else sp["yoy_series"],
                    "gap": f"BLS няма {month_label(gap)} — {'м/м' if pick == 'mom' else 'г/г'} не се смята"}
        return {"missing": sp["series"] if pick == "mom" else sp["yoy_series"]}
    if pick == "yoy":
        out["source"] = f"BLS {sp['yoy_series']}"
    return {**out, "num": round(v, 1), "actual": _fmt_pct(round(v, 1)) + (" м/м" if pick == "mom" else " г/г"), "basis": "м/м" if pick == "mom" else "г/г"}


def versus(num: float | None, consensus) -> str | None:
    """„под консенсуса“ / „над консенсуса“ / „колкото консенсуса“; без числа → None."""
    c = _num(consensus)
    if num is None or c is None:
        return None
    n = round(num, 1)
    return "колкото консенсуса" if abs(n - c) < 1e-9 else ("под консенсуса" if n < c else "над консенсуса")


def _berlin(day: dt.date, hm: str) -> str:
    from zoneinfo import ZoneInfo
    h, m = (int(x) for x in hm.split(":"))
    t = dt.datetime(day.year, day.month, day.day, h, m, tzinfo=ZoneInfo("America/New_York"))
    return t.astimezone(ZoneInfo("Europe/Berlin")).strftime("%H:%M")


def _is_level(r: dict) -> bool:
    """Редът е за нивото („1.310M“), не за процента — по някое от числата му."""
    return any(str(r.get(k) or "").strip()[-1:] in ("M", "m") for k in ("actual", "consensus", "previous"))


def _mom_text(ch: float | None) -> str | None:
    return None if ch is None else _fmt_pct(ch) + " м/м"


def dedupe(rows: list[dict] | None) -> list[dict]:
    """
    17.12.2026 (пакет 17.12, Б8): едно събитие — един ред. Nasdaq дава „Retail Sales“ и „Industrial Production“ по два пъти с едно име (16.12: предишно 0.2% с консенсус
    0.0% и предишно 6.82% без консенсус — второто е г/г). Остава редът с консенсус (иначе първият); предишното на другия — "previous_other" (с другата мярка). Чиста функция.
    """
    out, idx = [], {}
    for r in rows or []:
        k = (r.get("event"), r.get("time_ny"))
        if r.get("event") in SPECS:                                                # BLS различава м/м и г/г по реда (AHE ×2) — не се сливат
            out.append(dict(r))
            continue
        if k not in idx:
            idx[k] = len(out)
            out.append(dict(r))
            continue
        cur = out[idx[k]]
        if str(period_of(r.get("event")) or "").startswith("млн."):                # 19.12.2026 (пакет 19.12, Б6): Permits / Starts идват по два реда — нивото („1.398M“) и % м/м („-0.4%“)
            lvl, pct = (r, cur) if _is_level(r) and not _is_level(cur) else (cur, r)
            lvl = dict(lvl)
            if not _is_level(pct) and str(pct.get("actual") or "").strip().endswith("%"):
                lvl["mom"] = _mom_text(_num(pct["actual"]))
            out[idx[k]] = lvl
            continue
        keep, other = (cur, r) if (cur.get("consensus") or not r.get("consensus")) else (dict(r), cur)
        if other.get("previous") and other.get("previous") != keep.get("previous"):
            keep["previous_other"] = other["previous"]
        out[idx[k]] = keep
    return out


def period_of(event: str) -> str | None:
    """Мярката на консенсуса / предишното в календара (config.ECON_EVENT_PERIOD) или None."""
    return (getattr(config, "ECON_EVENT_PERIOD", {}) or {}).get(event)


def with_unit(value, unit: str | None) -> str:
    """
    17.12.2026 (пакет 17.12, Б8 — реплеят): стойността с мярката, без двойната мярка. Nasdaq дава „1.380M“ за Starts / Permits → „1.380 млн. годишно“
    (до поправката — „1.380M млн. годишно“); „0.2%“ + „м/м“ → „0.2% м/м“; без мярка — стойността както е. Чиста функция.
    """
    v = str(value if value is not None else "").strip()
    if not unit:
        return v
    if unit.startswith("млн."):
        if v[-1:] in ("M", "m"):
            return f"{v[:-1]} {unit}"
        if v.endswith("%"):                                                       # Building Permits 23.11: и ред с процент („−7.4%“) — мярката за ниво не е за него
            return v
        if v[-1:] in ("K", "k"):                                                  # 22.12.2026 (пакет 22.12, Е6): New Home Sales „655K“ → „655 хил. годишно“ (беше „655K млн. годишно“)
            return f"{v[:-1]} хил." + unit[len("млн."):]
    return f"{v} {unit}"


def fetch_fred(series: list[str], day: dt.date, get=None) -> dict:
    """
    {серия: [(дата, стойност)]} от fredgraph.csv (мрежа; всяка серия в try). Провал на серия → липсва в отговора.
    22.12.2026 (пакет 22.12, А4): с ключа на FRED (config.FRED_API_KEY — тайната, която брифът вече ползва за термометъра) — първо официалният API
    (macro_layer._fred_series; от Actions работи всеки ден), fredgraph.csv — резервата (от компютъра на Венци на 22.12 — HTTP/2 INTERNAL_ERROR веднага, както на 30.10).
    От 150 на 400 дни назад — тримесечните серии (БВП) искат две наблюдения.
    Тримесечните (период "prev_quarter" в config.ECON_FRED_SERIES): второто и третото издание на БВП са за СЪЩОТО тримесечие като предишното — наблюдението
    за Q3 вече е там преди 14:30. Затова и датата на обновяване на серията (API-то: fred/series → last_updated) → out["<серия>@updated"]; без нея числото не се показва.
    """
    import urllib.request
    out = {}
    start = (day - dt.timedelta(days=400)).isoformat()
    quarterly = {v[0] for v in (config.ECON_FRED_SERIES or {}).values() if v[1] == "prev_quarter"}
    for s in dict.fromkeys(series):
        if get is None and getattr(config, "FRED_API_KEY", ""):
            try:
                from src import macro_layer
                rows = macro_layer._fred_series(s, days=(dt.date.today() - dt.date.fromisoformat(start)).days)
                if rows:
                    out[s] = rows
                    if s in quarterly:
                        upd = fred_updated(s)
                        if upd:
                            out[s + "@updated"] = upd
                    continue
            except Exception as e:
                print(f"[econ] FRED API {s}: {type(e).__name__}")                     # без съобщението — в него може да е адресът с ключа
        try:
            url = config.ECON_FRED_URL.format(series=s, start=start)
            txt = get(url) if get else urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "market-brief/1.0"}), timeout=20).read().decode()
            rows = []
            for ln in txt.strip().splitlines()[1:]:
                d, _, v = ln.partition(",")
                try:
                    rows.append((d.strip(), float(v)))
                except ValueError:
                    continue
            out[s] = rows
        except Exception as e:
            print(f"[econ] FRED {s}: {type(e).__name__}: {e}")
    return out


def parse_updated(payload: dict | None) -> str | None:
    """fred/series (JSON) → датата на последното обновяване: „2026-12-23 07:31:05-06“ → „2026-12-23“ (часът е на FRED — Сейнт Луис). Чиста функция."""
    try:
        v = str(((payload or {}).get("seriess") or [{}])[0].get("last_updated") or "")[:10]
        dt.date.fromisoformat(v)
        return v
    except (ValueError, IndexError, AttributeError, TypeError):
        return None


def fred_updated(series: str, get=None) -> str | None:
    """Мрежа: датата на последното обновяване на серията (официалният API, config.FRED_API_KEY); провал → None. Ключът не се печата."""
    try:
        if get is not None:
            return parse_updated(get(series))
        import requests
        r = requests.get("https://api.stlouisfed.org/fred/series", params={"series_id": series, "api_key": config.FRED_API_KEY, "file_type": "json"}, timeout=20)
        r.raise_for_status()
        return parse_updated(r.json())
    except Exception as e:
        print(f"[econ] FRED обновяването на {series}: {type(e).__name__}")
        return None


def _expected_obs(period: str, day: dt.date) -> str:
    if period == "week":
        return (day - dt.timedelta(days=(day.weekday() - 5) % 7)).isoformat()      # съботата преди изданието (четвъртък 17.12 → 12.12)
    if period == "this_month":
        return day.replace(day=1).isoformat()
    if period == "prev_quarter":                                                   # 22.12.2026 (А4): БВП — изданията в окт.–дек. са за 3-то тримесечие (23.12 → 01.07)
        q = (day.month - 1) // 3
        return (dt.date(day.year - 1, 10, 1) if q == 0 else dt.date(day.year, 3 * (q - 1) + 1, 1)).isoformat()
    y, m = _prev((day.year, day.month))
    return dt.date(y, m, 1).isoformat()


def prev_check(event: str, kind: str, rows: list, previous) -> str | None:
    """
    22.12.2026 (пакет 22.12, А4 — указанието на Венци при „Push сега“): сериите без проверена мярка (config.ECON_FRED_CHECK_PREV — DGORDER, ADXTNO, HSN1F; оттук FRED не отговаря,
    Census иска ключ) се показват само ако предишният период по FRED съвпада с „предишно“ от календара: м/м — до ECON_FRED_PREV_TOL_PP п.п., нивото — до ECON_FRED_PREV_TOL_PCT %
    (разликата е ревизията). Не съвпада / няма с какво да се сравни → причината (числото не се показва); съвпада → None. Чиста функция.
    """
    if event not in (getattr(config, "ECON_FRED_CHECK_PREV", ()) or ()):
        return None
    cal = _num(previous)
    if cal is None:
        return "без „предишно“ в календара — мярката не е потвърдена"
    pct = str(previous).strip().endswith("%")
    if kind in ("mom", "k_saar") and pct:
        if len(rows) < 3 or not rows[-3][1]:
            return "FRED няма месеца преди предишния — мярката не е потвърдена"
        fp = (rows[-2][1] / rows[-3][1] - 1) * 100
        if abs(fp - cal) > config.ECON_FRED_PREV_TOL_PP:
            return f"предишният месец по FRED {_fmt_pct(fp)} м/м ≠ „предишно“ в календара {previous} — мярката не е потвърдена"
        return None
    if kind == "k_saar" and not pct:
        fp = rows[-2][1] if len(rows) > 1 else None
        if not fp or abs(fp / cal - 1) * 100 > config.ECON_FRED_PREV_TOL_PCT:
            return f"предишният месец по FRED {fp:.0f}K ≠ „предишно“ в календара {previous} — мярката не е потвърдена" if fp else "FRED няма предишния месец"
        return None
    return f"„предишно“ в календара ({previous}) не е в мярката на FRED — мярката не е потвърдена"


def bare(v) -> str:
    """„701K“ → „701“, „1.330M“ → „1.330“, „0.5%“ → „0.5%“ — числото без мярката (тя е до числото преди него). Чиста функция. 23.12.2026 (пакет 23.12-б, т. 1)."""
    s = str(v if v is not None else "").strip()
    return s[:-1] if s[-1:] in ("K", "k", "M", "m") else s


def revised_from(kind: str, per: str, rows: list | None, previous) -> str | None:
    """
    23.12.2026 (пакет 23.12-б, т. 1): предишният период по FRED (вече ревизиран), когато се различава от „предишно“ в календара (публикуваното преди) — в мярката
    на календара („632K“, „0.7%“, „1.307M“); иначе None. Само месечните и седмичните серии: при тримесечните „предишно“ е предишното издание на СЪЩОТО тримесечие.
    Различна мярка (процент срещу ниво) → None. Сравнението — до знака, с който календарът пише числото. Чиста функция.
    Реално (23.12): HSN1F октомври 632 срещу „предишно“ 701K → „632K“.
    """
    if per not in ("prev_month", "week", "this_month") or len(rows or []) < 2:
        return None
    cal, p = _num(previous), str(previous or "").strip()
    if cal is None:
        return None
    m = re.search(r"\d+(?:[.,](\d+))?", p.replace(",", ""))
    n = len((m.group(1) or "") if m else "")                                       # знаците след точката в календара: „1.30M“ → 2 (FRED 1.297 → 1.30 — не е ревизия)
    try:
        if kind == "mom" and p.endswith("%"):
            if len(rows) < 3 or not rows[-3][1]:
                return None
            fp = (rows[-2][1] / rows[-3][1] - 1) * 100
            suf = "%"
        elif kind in ("k_saar", "k") and p[-1:] in ("K", "k"):
            fp, suf = rows[-2][1] / (1000 if kind == "k" else 1), "K"
        elif kind == "m_saar" and p[-1:] in ("M", "m"):
            fp, suf = rows[-2][1] / 1000, "M"
        elif kind == "level" and not p.endswith("%") and p[-1:] not in ("K", "k", "M", "m"):
            fp, suf = rows[-2][1], ""
        else:
            return None
        if round(fp, n) == round(cal, n):
            return None
        txt = f"{fp:.{n}f}"
        return ("0" + txt[2:] if txt.startswith("-0") and float(txt) == 0 else txt) + suf
    except (TypeError, ValueError, ZeroDivisionError, IndexError):
        return None


def fred_value(event: str, fred: dict | None, day: dt.date, previous=None) -> dict:
    """
    FRED → {"actual", "num", "period", "source"} (+ "previous_revised" — ревизираното предишно, revised_from) или {"stale": причина}.
    23.12.2026 (пакет 23.12-б, т. 1): обвивка около _fred_value — числото + ревизираното предишно.
    """
    out = _fred_value(event, fred, day, previous)
    if out.get("actual") and previous:
        try:
            sid, per, kind = config.ECON_FRED_SERIES[event]
            rev = revised_from(kind, per, (fred or {}).get(sid), previous)
            if rev:
                out["previous_revised"] = rev
        except Exception:
            pass
    return out


def _unrevised(sid: str, upd: str | None, last_v: float, fred: dict | None, day: dt.date, previous) -> str | None:
    """
    fixes-2812 (т. 8, 24.12.2026): тримесечна серия, необновена в деня → непроменена оценка, ако (1) серия от СЪЩОТО издание на BEA (config.ECON_FRED_SAME_RELEASE) е обновена
    днес — FRED е обработил изданието, (2) стойността съвпада с „предишно“ от календара (до 0.05 п.п.). Тогава FRED не е сменил датата, защото числата са същите: на 23.12
    третата оценка на БВП за Q3 2026 беше 4.3% — колкото втората (25.11; bea.gov), а GDPCTPI (ревизиран) — с дата 23.12. → бележката или None. Чиста функция.
    """
    if not config.ECON_FRED_UNREVISED or not upd:
        return None
    sib = next((s for s in (config.ECON_FRED_SAME_RELEASE or {}).get(sid, ()) if (fred or {}).get(s + "@updated") == day.isoformat()), None)
    pv = _num(previous)
    if not sib or pv is None or abs(pv - last_v) > 0.05:
        return None
    return f"без промяна от предишната оценка — FRED не е сменил датата на серията ({upd[8:10]}.{upd[5:7]}), а {sib} от същото издание е обновен днес"


def _fred_value(event: str, fred: dict | None, day: dt.date, previous=None) -> dict:
    """
    FRED → {"actual", "num", "period", "source"} или {"stale": причина}. Наблюдението трябва да е за очаквания период (иначе FRED още не е обновил).
    previous — „предишно“ от календара (22.12.2026, А4: за config.ECON_FRED_CHECK_PREV — проверката на мярката, prev_check).
    """
    spec = (config.ECON_FRED_SERIES or {}).get(event)
    if not spec:
        return {}
    sid, per, kind = spec
    rows = (fred or {}).get(sid)
    if not rows:
        return {"stale": f"FRED {sid}: не се изтегли", "error": True}                 # 23.12.2026 (пакет 23.12-б, т. 2): грешка ≠ закъснение
    exp = _expected_obs(per, day)
    last_d, last_v = rows[-1]
    lab = lambda iso: (f"седмицата до {iso[8:10]}.{iso[5:7]}" if per == "week" else f"Q{(int(iso[5:7]) - 1) // 3 + 1} {iso[:4]}" if per == "prev_quarter"
                       else month_label((int(iso[:4]), int(iso[5:7]))))
    if last_d != exp:                                                              # 22.12.2026 (А4): → „излезе в 14:30, числото още не е налично (FRED …: последното е за …)“
        return {"stale": f"FRED {sid}: последното е за {lab(last_d)}", "late": True}
    bad = prev_check(event, kind, rows, previous)                                   # 22.12.2026 (А4): непроверените серии — само при съвпадение с „предишно“
    if bad:
        return {"stale": f"FRED {sid}: {bad}", "late": True}
    unrevised = None
    if per == "prev_quarter":                                                      # второ / трето издание — същото тримесечие: само ако серията е обновена в деня
        upd = (fred or {}).get(sid + "@updated")
        if upd != day.isoformat():
            unrevised = _unrevised(sid, upd, last_v, fred, day, previous)
            if not unrevised:
                return {"stale": f"FRED {sid}: " + (f"последно обновена на {upd[8:10]}.{upd[5:7]}" if upd else "не се потвърди, че е обновена днес")
                                 + f" — {lab(last_d)} още е предишното издание", "late": True}
    plabel = lab(exp)
    if unrevised:                                                                  # fixes-2812 (т. 8): третата оценка на БВП = втората (4.3% на 23.12)
        return {"actual": f"{last_v:.1f}%", "num": last_v, "period": plabel, "source": f"FRED {sid} (к/к, годишен темп; {unrevised})"} if kind == "pct" else \
               {"stale": f"FRED {sid}: последно обновена на {upd[8:10]}.{upd[5:7]} — {lab(last_d)} още е предишното издание", "late": True}
    if kind == "k":
        return {"actual": f"{last_v / 1000:.0f}K", "num": last_v / 1000, "period": plabel, "source": f"FRED {sid}"}
    if kind == "m_saar":
        mom = _mom_text((last_v / rows[-2][1] - 1) * 100) if len(rows) > 1 and rows[-2][1] else None       # 19.12.2026 (Б6): ниво и % м/м (спрямо ревизирания предишен месец)
        return {"actual": f"{last_v / 1000:.3f}M", "num": last_v / 1000, "period": plabel, "source": f"FRED {sid}", **({"mom": mom} if mom else {})}
    if kind == "pct":                                                              # 22.12.2026 (А4): БВП — FRED дава процента (к/к, годишен темп)
        return {"actual": f"{last_v:.1f}%", "num": last_v, "period": plabel, "source": f"FRED {sid} (к/к, годишен темп)"}
    if kind == "saar_q":                                                           # ценовият индекс на БВП — от нивото: ((I / I₋₁)⁴ − 1) · 100
        if len(rows) < 2 or not rows[-2][1]:
            return {"stale": f"FRED {sid}: няма предишното тримесечие"}
        ch = ((last_v / rows[-2][1]) ** 4 - 1) * 100
        return {"actual": f"{ch:.1f}%", "num": ch, "period": plabel, "source": f"FRED {sid} (к/к, годишен темп от индекса)"}
    if kind == "k_saar":                                                           # продажбите на нови жилища — хиляди, годишен темп; + % м/м
        mom = _mom_text((last_v / rows[-2][1] - 1) * 100) if len(rows) > 1 and rows[-2][1] else None
        return {"actual": f"{last_v:.0f}K", "num": last_v, "period": plabel, "source": f"FRED {sid}", **({"mom": mom} if mom else {})}
    if kind == "mom":
        if len(rows) < 2 or not rows[-2][1]:
            return {"stale": f"FRED {sid}: няма предишния месец"}
        ch = (last_v / rows[-2][1] - 1) * 100
        return {"actual": _fmt_pct(ch) + " м/м", "num": ch, "period": plabel, "source": f"FRED {sid} (м/м от нивото)"}
    return {"actual": f"{last_v:g}", "num": last_v, "period": plabel, "source": f"FRED {sid}"}


def build(day: dt.date, now_hm: str, rows: list[dict] | None, bls: dict | None = None, bls_error: str | None = None, rows_source: str = "Nasdaq",
          fred: dict | None = None) -> dict:
    """
    rows — днешните събития от календара (само основните — econ_calendar.key_kind); now_hm — часът в Ню Йорк („09:05“); bls — parse_bls(...) или None; bls_error — защо BLS не се изтегли.
    → {"released": [{time_ny, time_berlin, event, actual, consensus, previous, revised_prev, period, vs, source, note}], "upcoming": [{time_ny, time_berlin, event, consensus, previous}],
       "bls_error", "rows_source"}. Чиста функция.
    """
    from src import econ_calendar
    rel, up = [], []
    for r in dedupe(rows):                                                         # 17.12.2026 (Б8): едно събитие — един ред
        ev, hm = str(r.get("event") or ""), str(r.get("time_ny") or "")
        if not ev or not econ_calendar.key_kind(ev) or not re.fullmatch(r"\d\d:\d\d", hm):
            continue
        base = {"time_ny": hm, "time_berlin": _berlin(day, hm), "event": ev, "consensus": r.get("consensus") or "", "previous": r.get("previous") or "",
                **({"unit": period_of(ev)} if period_of(ev) else {}), **({"previous_other": r["previous_other"]} if r.get("previous_other") else {}),
                **({"cons_source": cons_source(r)} if (r.get("consensus") or r.get("previous")) else {})}                 # 24.12.2026 (dates-2912, т. 5)
        if hm > now_hm:
            up.append(base)
            continue
        x = {**base, "actual": None, "source": None, "note": None}
        if ev in SPECS:
            if bls is None:
                x["note"] = f"BLS: не се провери ({bls_error or 'няма отговор'}) — числото не е прочетено"
                x["missing"] = "error"
            else:
                v = bls_value(ev, r, bls, day)
                if v.get("actual"):
                    x.update(actual=v["actual"], period=v["period"], source=v["source"], vs=versus(v["num"], r.get("consensus")))
                    if v.get("revised_prev"):
                        x["revised_prev"] = v["revised_prev"]
                else:
                    x["note"] = v.get("stale") or v.get("gap") or f"BLS: серията {v.get('missing')} не е в отговора"
                    x["missing"] = "gap" if v.get("gap") and not v.get("stale") else "late" if v.get("stale") else "error"   # gap — BLS няма месеца (октомври 2025)
            if not x["actual"] and r.get("actual"):                                # BLS няма числото — фактът от календара, с етикет
                x.update(actual=r["actual"], source=rows_source, vs=versus(_num(r["actual"]), r.get("consensus")))
        elif r.get("actual"):
            x.update(actual=r["actual"], source=rows_source, vs=versus(_num(r["actual"]), r.get("consensus")),
                     note=DOL_NOTE if ev == "Initial Jobless Claims" else None)
            if str(base.get("unit") or "").startswith("млн."):                      # 19.12.2026 (Б6): % м/м — от втория ред на календара, иначе от FRED
                mom = r.get("mom") or (fred_value(ev, fred, day).get("mom") if fred else None)
                x.update(**({"mom": mom} if mom else {}))
        else:
            fv = fred_value(ev, fred, day, r.get("previous")) if fred is not None else {}      # 17.12.2026 (Б8): третият източник — FRED
            if fv.get("actual"):
                x.update(actual=fv["actual"], period=fv["period"], source=fv["source"], vs=versus(fv["num"], r.get("consensus")), **({"mom": fv["mom"]} if fv.get("mom") else {}))
                if fv.get("previous_revised"):                                      # 23.12.2026 (пакет 23.12-б, т. 1): „предишно 632, ревизирано от 701“
                    x.update(previous=fv["previous_revised"], previous_from=x.get("previous"))
            elif fv.get("late"):                                                    # 22.12.2026 (пакет 22.12, А4): „излезе в 14:30, числото още не е налично“
                x["note"] = f"излезе в {base['time_berlin'] or hm + ' Ню Йорк'}, числото още не е налично ({fv['stale']})"
                x["missing"] = "late"
            else:
                x["missing"] = "error" if fv.get("error") else "late"                    # 23.12.2026 (т. 2): FRED не отговори — грешка; без първоизточник — календарът закъснява
                x["note"] = fv.get("stale") or ("DoL: изданието не е достъпно за скрипт, а календарът още няма факта — виж заглавията" if ev == "Initial Jobless Claims"
                                                else "числото не се чете от първоизточника, а календарът още няма факта — виж заглавията")
        if x.get("actual"):
            x.pop("missing", None)
        rel.append(x)
    return {"released": rel, "upcoming": up, "bls_error": bls_error, "rows_source": rows_source}


def cons_source(r: dict) -> str:
    """
    24.12.2026 (dates-2912, т. 5): откъде са консенсусът и предишното на реда — „Nasdaq в 09:05“ (календарът в карето), „ForexFactory“ / „Nasdaq“ (сутрешният календар),
    „ForexFactory, от 23.12“ (пренесено от предишния бриф). Чиста функция.
    """
    if r.get("cons_fresh"):
        return "Nasdaq" + (f" в {r['cons_at']}" if r.get("cons_at") else " (в карето)")
    src = r.get("source") if r.get("source") in ("ForexFactory", "Nasdaq") else "Nasdaq"
    return f"{src}, сутрешният календар" + (f", от {str(r['stale_from'])[8:10]}.{str(r['stale_from'])[5:7]}" if r.get("stale_from") else "")


def sources_note(et: dict | None) -> str:
    """
    24.12.2026 (dates-2912, т. 5): бележката под карето — истинският източник на всяко число и на консенсуса / предишното, от редовете (до 24.12 — неизменен текст:
    „консенсус и предишно — календарът на Nasdaq … молбите — фактът от Nasdaq“, а на 24.12 числото беше от FRED, консенсусът — от ForexFactory). Стар запис без
    източника на консенсуса → „календарът (<calendar_source>)“. Чиста функция.
    """
    et = et or {}
    rows = [x for k in ("released", "earlier") for x in et.get(k) or []]
    num: dict = {}
    for x in rows:
        if x.get("actual") and x.get("source"):
            num.setdefault(str(x["source"]).split(" ")[0], []).append(x["event"])
    cons: dict = {}
    for x in rows + [u for u in et.get("upcoming") or [] if not u.get("fed")]:
        if x.get("consensus") or x.get("previous"):
            cons.setdefault(x.get("cons_source") or f"календарът ({et.get('calendar_source') or 'сутрешният бриф'})", []).append(x["event"])
    fmt = lambda d: (next(iter(d)) if len(d) == 1 else "; ".join(f"{s} — {', '.join(dict.fromkeys(evs))}" for s, evs in d.items()))
    full = lambda d: "; ".join(f"{s} — {', '.join(dict.fromkeys(evs))}" for s, evs in d.items())
    no_num = [x["event"] for x in rows if not x.get("actual")]
    parts = [("числата: " + full(num)) if num else ("числата: още няма излезли" if not rows else "числата: няма")]
    if no_num:                                                                       # реално 23.12: петте числа от FRED „не се изтегли“ — не „още няма“
        parts[0] += f" (без число: {', '.join(dict.fromkeys(no_num))} — причината е на реда)"
    if cons:
        parts.append("консенсус и предишно: " + fmt(cons))
    if any(x.get("event") == "Initial Jobless Claims" and x.get("actual") for x in rows):
        parts.append("изданието на DoL не е достъпно за скрипт")
    return "Източници — " + "; ".join(parts) + ". Без AI."


def missing_kind(x: dict) -> str | None:
    """
    23.12.2026 (пакет 23.12-б, т. 2): излязло събитие без число — „gap“ (BLS няма месеца — октомври 2025, спирането), „error“ (източникът не отговори: FRED / BLS „не се изтегли“, „не се провери“) или „late“ (отговори,
    но периодът още го няма; календарът още няма факта). Записите отпреди 23.12 нямат x["missing"] — по бележката. С число → None. Чиста функция.
    """
    if x.get("actual"):
        return None
    if x.get("missing") in ("error", "late", "gap"):
        return x["missing"]
    note = str(x.get("note") or "")
    if re.search(r"не се изтегли|не се провери|не е в отговора", note):
        return "error"
    return "gap" if re.search(r"не се смята|няма октомври", note) else "late"


def line(x: dict) -> str:
    """„08:30 · Nonfarm Payrolls (ноември 2026): −6K · консенсус 92K · предишно 165K (ревизирано +144K) — под консенсуса · BLS CES0000000001“ — страницата и имейлът."""
    head = f"{x['time_ny']} · {x['event']}" + (f" ({x['period']})" if x.get("period") else "") + ": "
    body = ((with_unit(x["actual"], x["unit"]) if str(x.get("unit") or "").startswith("млн.") else x["actual"]) if x.get("actual") else "няма число")   # „1.191 млн. годишно“
    body += f" ({x['mom']})" if x.get("actual") and x.get("mom") else ""               # 19.12.2026 (Б6): „1.191 млн. годишно (−8.2% м/м)“
    u = x.get("unit")                                                               # 17.12.2026 (Б8): мярката на консенсуса и предишното (with_unit — без „1.380M млн.“)
    rest = [f"консенсус {with_unit(x['consensus'], u)}" if x.get("consensus") else "консенсус: няма данни"]
    if x.get("previous"):
        same = x.get("revised_prev") and _num(x["revised_prev"]) == _num(x["previous"])                  # календарът вече е с ревизираното — без повторение
        rest.append(f"предишно {with_unit(x['previous'], u)}" + (f", ревизирано от {bare(x['previous_from'])}" if x.get("previous_from") else "")   # 23.12.2026 (т. 1)
                    + (f" (ревизирано {x['revised_prev']})" if x.get("revised_prev") and not same else "")
                    + (f" (г/г {x['previous_other']})" if x.get("previous_other") and x.get("unit") == "м/м" else ""))
    tail = (f" — {x['vs']}" if x.get("vs") else "") + (f" · {x['source']}" if x.get("source") else "") + (f" · {x['note']}" if x.get("note") else "")
    return head + body + " · " + " · ".join(rest) + tail


def upcoming_line(items: list[dict]) -> str | None:
    """„Предстоят днес: 10:00 Ню Йорк (16:00 Берлин) — Michigan Consumer Sentiment (консенсус 53.4), Michigan 1-Year Inflation Expectations“; нищо → None."""
    if not items:
        return None
    by: dict = {}
    for x in items:
        by.setdefault((x["time_ny"], x["time_berlin"]), []).append(x["event"] + (f" (консенсус {x['consensus']}" + (f", предишно {x['previous']}" if x.get("fed") and x.get("previous") else "")
                                                                               + ")" if x.get("consensus") else ""))
    return "Предстоят днес: " + "; ".join((f"{t} Ню Йорк ({b} Берлин) — " if t else "час неизвестен — ") + ", ".join(evs)
                                          for (t, b), evs in sorted(by.items(), key=lambda kv: kv[0][0] or "99"))


def merge_rows(morning: list[dict] | None, fresh: list[dict] | None) -> list[dict]:
    """
    Сутрешните редове на календара + календарът в 09:05 (по името и реда на събитието): фактът и консенсусът — от 09:05 (по-свеж; 01.12 сутрешният ISM беше пренесен от 30.11 —
    55.2, а в 09:05 — 55.0), предишното — сутрешното (както е било преди изданието; ревизията на NFP идва от BLS); без сутрешни → свежите (само основните). Чиста функция.
    """
    from src import econ_calendar
    fresh = [{**r, "cons_fresh": True} for r in fresh or [] if econ_calendar.key_kind(str(r.get("event") or ""))]   # 24.12.2026 (dates-2912, т. 5): за бележката
    if not morning:
        return [dict(r) for r in fresh]
    seen: dict = {}
    out = []
    for r in morning:
        ev = r.get("event")
        k = seen.get(ev, 0)
        seen[ev] = k + 1
        same = [f for f in fresh if f.get("event") == ev]
        x = dict(r)
        if k < len(same):
            for f in ("actual", "consensus"):
                if same[k].get(f):
                    x[f] = same[k][f]
            if same[k].get("consensus"):
                x["cons_fresh"] = True
            if not x.get("previous") and same[k].get("previous"):
                x["previous"] = same[k]["previous"]
        out.append(x)
    return out


_FED_DUP = {"decision": re.compile(r"Interest Rate Decision|Rate Statement", re.I), "press": re.compile(r"Press Conference", re.I), "minutes": re.compile(r"Minutes", re.I)}


def fed_events(day: dt.date, now_hm: str, morning_fed: list[dict] | None, fresh: list[dict] | None = None) -> dict:
    """
    10.12.2026 (пакет 10.12, А4): събитията на Fed за деня — решение, изявление, прогнози, пресконференция, протоколи, речи — от сутрешния календар (day["fed"]: Nasdaq + графика
    на Fed) и календара в 09:05 (econ_calendar.is_fed). До 10.12 карето получаваше само данните: на 09.12 (решението на FOMC в 14:00 Ню Йорк) „Предстоят днес“ казваше само
    Existing Home Sales. Редът от графика не се повтаря, ако Nasdaq има същия вид (решение / пресконференция / протоколи). → {"fed_upcoming": [...], "fed_past": [...]} —
    {time_ny, time_berlin, event, consensus, previous, fed: True}. Думите на Fed не се четат. Чиста функция.
    """
    from src import econ_calendar
    rows, seen = [], set()
    for r in list(morning_fed or []) + [f for f in fresh or [] if econ_calendar.is_fed(str(f.get("event") or ""))]:
        ev, hm = str(r.get("event") or ""), str(r.get("time_ny") or "")
        if not ev or (ev, hm) in seen:
            continue
        seen.add((ev, hm))
        rows.append(r)
    nas = [str(r.get("event") or "") for r in rows if r.get("source") != "график на Fed"]
    up, past = [], []
    for r in rows:
        ev, hm = str(r.get("event") or ""), str(r.get("time_ny") or "")
        if r.get("source") == "график на Fed" and r.get("kind") in _FED_DUP and any(_FED_DUP[r["kind"]].search(n) for n in nas):
            continue                                                                  # Nasdaq има същото събитие — едно име
        x = {"time_ny": hm, "time_berlin": _berlin(day, hm) if re.fullmatch(r"\d\d:\d\d", hm) else "", "event": ev, "consensus": r.get("consensus") or "",
             "previous": r.get("previous") or "", "fed": True}
        (up if not re.fullmatch(r"\d\d:\d\d", hm) or hm > now_hm else past).append(x)
    return {"fed_upcoming": up, "fed_past": past}


def fed_past_line(items: list[dict] | None) -> str | None:
    """„Fed днес, вече минало: 08:00 Ню Йорк — Fed Waller Speaks (думите не се четат — виж заглавията)“; нищо → None. Чиста функция."""
    if not items:
        return None
    return "Fed днес, вече минало: " + "; ".join(f"{x['time_ny']} Ню Йорк — {x['event']}" for x in items) + " (думите не се четат — виж заглавията)"


def split_official(rows: list[dict] | None, day: dt.date, official: dict | None = None, early_rows: list[dict] | None = None) -> tuple[list, dict, list]:
    """
    24.12.2026 (dates-2912, т. 3): редовете за деня по официалната дата (release_dates.official) → (днешните, {ISO дата: [излезлите преди днес]}, [по графика — по-късно]).
    early_rows — сутрешният календар вече ги е махнал от деня (week_calendar["released_early"], cal_date == днес). Реално: молбите за седмицата до 19.12 — в календара
    (ForexFactory) за 24.12, излезли на 23.12 (DOL); карето в 15:05 на 24.12 ги показа като „Данни днес, 14:30“ и даде повод за имейл. Чиста функция.
    """
    from src import release_dates
    today, early, later = [], {}, []
    seen: dict = {}
    for r in early_rows or []:
        if r.get("cal_date") == day.isoformat() and r.get("date") and r["date"] < day.isoformat() and r.get("event"):
            x = {**r, "date_note": r.get("note")}
            early.setdefault(r["date"], []).append(x)
            seen.setdefault(r["event"], x)
    for r in rows or []:
        ev = str(r.get("event") or "")
        o = release_dates.official(ev, day, official) if config.ENABLE_RELEASE_DATES else {"status": "unchecked"}
        if o["status"] == "moved" and o["date"] < day.isoformat():
            if ev in seen:                                                           # сутрешният ред + свежият календар — един ред, фактът от свежия
                for f in ("actual", "consensus", "previous"):
                    if r.get(f) and not seen[ev].get(f):
                        seen[ev][f] = r[f]
            else:
                early.setdefault(o["date"], []).append({**r, "date_note": o["note"]})
        elif o["status"] == "moved":
            later.append({"event": ev, "date": o["date"], "time_ny": r.get("time_ny"), "note": o["note"]})
        else:
            today.append(r)
    return today, early, later


def earlier_line(x: dict) -> str:
    """„излезе на 23.12, не днес · Initial Jobless Claims (седмицата до 19.12): 181K · консенсус 190K · предишно 181K — под консенсуса · FRED ICSA · датата — по правило: …“."""
    rd = str(x.get("released_on") or "")
    body = line({**x, "time_ny": f"излезе на {rd[8:10]}.{rd[5:7]}, не днес"})
    return body + (f" · датата — {x['date_note']}" if x.get("date_note") else "")


def later_line(items: list[dict] | None) -> str | None:
    """„По официалния график — не днес: Initial Jobless Claims (31.12; по правило: …)“; нищо → None."""
    if not items:
        return None
    return "По официалния график — не днес: " + "; ".join(f"{x['event']} ({x['date'][8:10]}.{x['date'][5:7]}" + (f"; {x['note']}" if x.get("note") else "") + ")" for x in items)


def collect(day: dt.date, now_hm: str, morning_rows: list[dict] | None, calendar_fn=None, bls_fn=None, morning_fed: list[dict] | None = None, fred_fn=None,
            official: dict | None = None, early_rows: list[dict] | None = None) -> dict:
    """
    Карето в 15:05: календарът сега (calendar_fn — econ_calendar.fetch_econ; мрежа) + сутрешният → редовете; BLS (bls_fn — fetch_bls; мрежа) — само ако днес е излязло нещо от SPECS.
    Всеки провал — в "calendar_error" / "bls_error", не изключение.
    24.12.2026 (dates-2912, т. 3): official — week_calendar["official"] на сутрешния бриф (release_dates); число, излязло преди днес по официалния график → out["earlier"]
    („излезе на 23.12“, released_on), не в "released" — не е „Данни днес“ и не е повод за имейл (preopen.has_news); по графика по-късно → out["later"].
    """
    fresh, cal_err = None, None
    if calendar_fn is not None:
        try:
            fresh = calendar_fn(day)
        except Exception as e:
            cal_err = f"{type(e).__name__}"
    rows, early, later = split_official(merge_rows(morning_rows, fresh), day, official, early_rows)
    early_all = [r for rs in early.values() for r in rs]
    for r in rows + early_all:                                                       # 24.12.2026 (dates-2912, т. 5): „консенсус — Nasdaq в 09:05“
        if r.get("cons_fresh"):
            r["cons_at"] = now_hm
    due = [r for r in rows if r.get("event") in SPECS and str(r.get("time_ny") or "99") <= now_hm] + [r for r in early_all if r.get("event") in SPECS]
    bls, err, key_state = None, None, None
    if due:
        if bls_fn is None:
            err = "не е включено"
        else:
            try:
                raw = bls_fn(series_for(due))
                key_state = (raw or {}).get("_key_state") if isinstance(raw, dict) else None
                bls = parse_bls(raw)
            except Exception as e:
                err = redact(f"{type(e).__name__}: {e}")[:140]                     # 07.12.2026: без ключа
                key_state = getattr(e, "key_state", None)
    fred = None                                                                      # 17.12.2026 (пакет 17.12, Б8): FRED за излезлите без факт и извън BLS
    need = [config.ECON_FRED_SERIES[r["event"]][0] for r in rows + early_all if r.get("event") in (config.ECON_FRED_SERIES or {}) and r.get("event") not in SPECS
            and (not r.get("actual") or (str(period_of(r["event"]) or "").startswith("млн.") and not r.get("mom")))
            and (str(r.get("time_ny") or "99") <= now_hm or r in early_all)]   # 19.12.2026 (Б6); 24.12.2026 (dates-2912): и излезлите преди днес
    if need and fred_fn is not None:
        try:
            fred = fred_fn(need, day)
        except Exception as e:
            print(f"[econ] FRED: {type(e).__name__}: {e}")
            fred = {}
    out = build(day, now_hm, rows, bls, err, fred=fred)
    out["earlier"], out["later"] = [], later                                         # 24.12.2026 (dates-2912, т. 3)
    for iso, rs in sorted(early.items()):
        for x in build(dt.date.fromisoformat(iso), "23:59", rs, bls, err, fred=fred)["released"]:
            note = next((r.get("date_note") for r in rs if r.get("event") == x["event"]), None)
            out["earlier"].append({**x, "released_on": iso, **({"date_note": note} if note else {})})
    out.update(calendar_error=cal_err, calendar_source="Nasdaq в " + now_hm if fresh is not None else "сутрешният бриф")
    fe = fed_events(day, now_hm, morning_fed, fresh)                                  # 10.12.2026 (пакет 10.12, А4): и Fed — решение, пресконференция, протоколи, речи
    out["upcoming"] = sorted(out["upcoming"] + fe["fed_upcoming"], key=lambda x: x.get("time_ny") or "99")   # без час — накрая
    out["fed_past"] = fe["fed_past"]
    if key_state:                                                                    # 07.12.2026: ключът при заявката в 15:05 — за реда „BLS ключ: …“
        out["bls_key"] = {"state": key_state}
    return out

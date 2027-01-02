"""
02.01.2027 (news-0201 т. 4): датата на решението на FDA за лекарство от заглавие в „Биотехнологии“ — openFDA drugsfda (публичното API, без ключ).

Заглавие „FDA approves …“: имената на лекарството (отличителните имена в заглавието, без компаниите) → последното решение в openFDA — първото одобрение (ORIG) или
разширение на показанието (SUPPL, клас EFFICACY), статус AP. Последното решение е преди предишния бриф (с NEWS_FDA_OLD_GRACE_DAYS ден толеранс) и данните на openFDA
са обновени след първата статия за историята → стара история (Rybrevant Faspro / amivantamab: решенията 05.11 и 22.12 — „FDA Approves Amivantamab-Hyaluronidase for
Advanced HNSCC“ на главната на 29.12). Иначе — остава, с бележка „датата не е сверена — …“: няма запис (openFDA drugsfda не съдържа продуктите на CBER — клетъчна и
генна терапия: Casgevy, Zenddmya, Carvykti — и вписва новите одобрения със закъснение: Kladglo на Viatris, 23.12 — няма го и на 02.01), openFDA не отговори, данните му
са от преди новината, или в заглавието няма име на лекарство. Всяка заявка — в свой try; таван на времето и на броя имена; кеш data/fda_dates.json за деня.
"""
import datetime as dt
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request

import config

CACHE_NAME = "fda_dates.json"
_FIELDS = ("products.brand_name", "openfda.generic_name", "products.active_ingredients.name")
_FDA = re.compile(r"\bFDA\b")


def query_url(name: str) -> str:
    q = " ".join(f'{f}:"{name}"' for f in _FIELDS)
    return f"{config.NEWS_FDA_URL}?search={urllib.parse.quote(q, safe=':')}&limit={config.NEWS_FDA_LIMIT}"


def fetch(name: str, timeout: float | None = None) -> dict:
    """Един отговор на openFDA → JSON; 404 (няма запис) → {"error": {"code": "NOT_FOUND"}} — отговорът на API-то, не провал. Провал → изключение."""
    req = urllib.request.Request(query_url(name), headers={"User-Agent": config.NEWS_FDA_UA, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout or config.NEWS_FDA_TIMEOUT_SEC) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            try:
                return json.loads(e.read().decode("utf-8"))
            except Exception:
                return {"error": {"code": "NOT_FOUND"}}
        raise


def _iso(d: str | None) -> str | None:
    d = str(d or "")
    return f"{d[:4]}-{d[4:6]}-{d[6:8]}" if re.fullmatch(r"\d{8}", d) else (d[:10] if re.fullmatch(r"\d{4}-\d\d-\d\d.*", d) else None)


def parse(j: dict | None) -> dict:
    """Отговорът → {"found", "latest" (последното решение — ORIG или SUPPL EFFICACY със статус AP), "updated" (meta.last_updated), "total", "apps"}. Чиста функция."""
    j = j or {}
    if (j.get("error") or {}).get("code") == "NOT_FOUND":
        return {"found": False}
    meta = j.get("meta") or {}
    res = j.get("results") or []
    dates, apps = [], []
    for r in res:
        apps.append(r.get("application_number"))
        for s in r.get("submissions") or []:
            if s.get("submission_status") != "AP":
                continue
            if s.get("submission_type") == "ORIG" or (s.get("submission_class_code") or "").upper() == "EFFICACY":
                d = _iso(s.get("submission_status_date"))
                if d:
                    dates.append(d)
    return {"found": bool(res), "latest": max(dates) if dates else None, "updated": _iso(meta.get("last_updated")),
            "total": (meta.get("results") or {}).get("total", len(res)), "apps": [a for a in apps if a][:5]}


# името след глагола за одобрение („FDA Approves Amivantamab-Hyaluronidase for …“ — story_keys не го дава) и пред „wins / gets FDA approval“ („Gilead’s Zenddmya wins …“)
_AFTER = re.compile(r"\bFDA\b[^.;:]{0,20}?\b(?i:approves?|approved|approval (?:of|for)|clears?|cleared|OKs?|greenlights?|nod for)\s+(?:[A-Z][\w&’'.-]*['’]s?\s+)?"
                    r"((?:[A-Z][\w®-]{3,})(?:\s+[A-Z][\w®-]{3,})?)")
_BEFORE = re.compile(r"((?:[A-Z][\w®-]{3,})(?:\s+[A-Z][\w®-]{3,})?)\s+(?i:wins?|won|gets?|got|receives?|received|earns?|secures?|nabs?)\s+(?:(?:US|U\.S\.)\s+)?FDA\b")
_NOT_DRUG = {"FDA", "US", "U.S.", "LABEL", "EXPANDED", "EXPANDS", "DRUG", "TREATMENT", "THERAPY", "FIRST", "NEW", "ORAL", "GENE", "CELL", "ACCELERATED", "FULL",
             "TRADITIONAL", "PRIORITY", "BREAKTHROUGH", "ANOTHER", "SECOND", "THIRD", "ITS", "THE", "ADVANCED", "CANCER", "INSIDE", "SUBCUTANEOUS", "INJECTABLE",
             "ORIGINAL", "ANNOUNCES", "APPROVAL"}


def drug_names(titles: list[str], keys_of, exclude: set | None = None) -> list[str]:
    """Имената на лекарството: отличителните имена в заглавията (story_keys) без компаниите и без съкращенията за болест („HNSCC“ — опит, после отпада като 404);
    „AMIVANTAMAB-HYALURONIDASE“ → и „AMIVANTAMAB“ (комбинацията се пише с „and“ в openFDA). До NEWS_FDA_NAMES_PER_ROW. Чиста функция (keys_of — подаден)."""
    ex = {x.upper() for x in exclude or set()}
    out = []
    for t in titles:
        if not _FDA.search(t or ""):
            continue
        cand = [m.group(1) for rx in (_AFTER, _BEFORE) for m in rx.finditer(t)]
        cand = [w for c in cand for w in [c.split()[0]] + ([c] if " " in c else []) if w.upper() not in _NOT_DRUG]
        for k in cand + sorted(keys_of(t) or [], key=lambda x: (t.upper().find(x), x)):
            k = k.upper().replace("®", "").strip(" .,:;’'")
            parts = [k] + ([p for p in k.split("-") if len(p) >= 5][:1] if "-" in k else [])
            for p in parts:
                if p and p not in ex and p not in out and not re.fullmatch(r"[A-Z]{2,5}", p):   # съкращение (HNSCC, NSCLC, ALS) — не е лекарство
                    out.append(p)
    return out[:config.NEWS_FDA_NAMES_PER_ROW]


class Checker:
    """Проверките за едно пускане: кеш за деня, общ таван на времето и на броя заявки; fetch — подаден (тестовете, реплеят)."""

    def __init__(self, today: str, fetch_fn=None, cache: dict | None = None, clock=None):
        self.today, self.fetch = today, fetch_fn or fetch
        self.cache = {k: v for k, v in (cache or {}).items() if isinstance(v, dict) and v.get("checked") == today}
        self.clock = clock or time.monotonic
        self.t0 = self.clock()
        self.asked = 0
        self.stopped = None

    def lookup(self, name: str) -> dict:
        if name in self.cache:
            return self.cache[name]
        if self.stopped:
            return {"error": self.stopped}
        if self.asked >= config.NEWS_FDA_MAX_NAMES or self.clock() - self.t0 > config.NEWS_FDA_BUDGET_SEC:
            self.stopped = f"таванът на проверките ({config.NEWS_FDA_MAX_NAMES} имена / {config.NEWS_FDA_BUDGET_SEC:g} с)"
            return {"error": self.stopped}
        self.asked += 1
        try:
            r = parse(self.fetch(name))
        except Exception as e:                                                         # провал → „датата не е сверена — openFDA не отговори“, брифът не спира
            print(f"[fda_dates] openFDA за {name}: {type(e).__name__}: {e}")
            return {"error": f"openFDA не отговори ({type(e).__name__})"}
        r["checked"] = self.today
        self.cache[name] = r
        return r

    def verdict(self, titles: list[str], first_pub: str | None, since: dt.datetime | str | None, keys_of, exclude: set | None = None) -> dict | None:
        """→ None (не е одобрение от FDA), {"old": дата, "name", "updated", "why"} или {"note": "датата не е сверена — …"} или {"checked": дата} (прясно решение)."""
        names = drug_names(titles, keys_of, exclude)
        if not any(_FDA.search(t or "") for t in titles):
            return None
        if not names:
            return {"note": "датата не е сверена — в заглавието няма име на лекарство"}
        found, errs = [], []
        for n in names:
            r = self.lookup(n)
            if r.get("error"):
                errs.append(r["error"])
            elif r.get("found") and r.get("latest"):
                if (r.get("total") or 0) > config.NEWS_FDA_LIMIT:                       # име с много записи (обща дума, генерик) — не е сверено
                    errs.append(f"„{n}“ — {r['total']} записа в openFDA")
                else:
                    found.append((n, r))
        if not found:
            return {"note": "датата не е сверена — " + (errs[0] if errs else "няма запис в openFDA")}
        n, r = max(found, key=lambda x: x[1]["latest"])                               # последното решение сред имената — в полза на новината
        s = since.date().isoformat() if isinstance(since, dt.datetime) else str(since or "")[:10]
        if not s:
            return {"checked": r["latest"]}
        cut = (dt.date.fromisoformat(s) - dt.timedelta(days=config.NEWS_FDA_OLD_GRACE_DAYS)).isoformat()
        if r["latest"] >= cut:
            return {"checked": r["latest"], "name": n}
        fp = str(first_pub or "")[:10]
        if not r.get("updated") or (fp and r["updated"] < fp):
            return {"note": f"датата не е сверена — данните на openFDA са към {_dm(r.get('updated'))}, преди новината (последното решение за {n}: {_dm(r['latest'])})"}
        return {"old": r["latest"], "name": n, "updated": r["updated"],
                "why": f"стара история — последното решение на FDA за {n} е от {_dm(r['latest'])} (openFDA, данните — към {_dm(r['updated'])})"}


def _dm(s) -> str:
    return f"{str(s)[8:10]}.{str(s)[5:7]}" if len(str(s or "")) >= 10 else "?"

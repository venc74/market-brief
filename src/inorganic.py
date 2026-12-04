"""
04.12.2026 (пакет 30.11–04.12, А2): РЪСТЪТ ВЕРОЯТНО Е ОТ ПРИДОБИВАНЕ. OMC беше в CANSLIM картите с приходи +59% г/г и EPS +92% (Yahoo), а ръстът идва от Interpublic: сделката
приключи на 26.11.2025 (8-K т. 2.01) — последното тримесечие (до 30.09.2026) включва IPG, година по-рано — не. Правилото: 8-K с т. 2.01 (приключено придобиване, задължително само
при съществена сделка), подаден след края на същото тримесечие година по-рано и до края на последното отчетено (10-Q / 10-K, reportDate от списъка с подавания на EDGAR) + 7 дни
→ „ръстът вероятно е от придобиване (Interpublic Group of Companies, 26.11.2025)“; в CANSLIM такъв ръст не се брои за органичен (setup_rules.canslim_tier → „Тренд без ръст“).
Името — от текста на 8-K („completed its Merger … with X, a …“ / „acquisition of X“); не се прочете → само датата. Продажба (disposition / sale of) не е придобиване.
Списъците с подавания — споделените от проверката за сделки (main: edgar_subs); не тегли нов списък.
"""
from __future__ import annotations

import datetime as dt
import json
import pathlib
import re

import sys
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
import config

_ACQ = re.compile(r"complet(?:ed|es|ion of)\s+(?:its|the|our)?\s*(?:previously\s+announced\s+)?(?:acquisition|merger|business\s+combination)(?:\s*\([^)]{0,40}\))?\s+(?:of|with)\s+"
                  r"(.{3,100}?)(?:,\s+(?:a|an)\s|\s+\(|\.\s|;)", re.I)
_ACQ_WORD = re.compile(r"\b(?:acqui(?:re|red|sition)|merger)\b", re.I)
_SALE = re.compile(r"\b(?:disposition|divest(?:iture|ed)?|completed\s+(?:the|its)\s+sale\s+of)\b", re.I)
_LEGAL = re.compile(r"^(?:the)\s+|,?\s+(?:Inc\.?|Incorporated|Corporation|Corp\.?|Company|Co\.?|Ltd\.?|Limited|plc|PLC|LLC|L\.P\.|N\.V\.|S\.A\.|AG|SE)\.?$", re.I)


def _dm(iso: str) -> str:
    return f"{iso[8:10]}.{iso[5:7]}.{iso[:4]}"


def last_quarter_end(sub: dict | None, today: str) -> str | None:
    """Краят на последното отчетено тримесечие: най-новият reportDate на 10-Q / 10-K, подаден до днес. Чиста функция."""
    r = (sub or {}).get("filings", {}).get("recent", {})
    ends = [r["reportDate"][i] for i, f in enumerate(r.get("form", [])) if f in ("10-Q", "10-K", "10-Q/A", "10-K/A")
            and (r.get("reportDate") or [""] * len(r["form"]))[i] and r["filingDate"][i] <= today]
    return max(ends) if ends else None


def acquisitions(sub: dict | None, today: str) -> list[dict]:
    """8-K с т. 2.01 в прозореца (краят на тримесечието година по-рано, краят на последното + 7 дни] → [{date, acc, doc, items, q_end}]. Чиста функция."""
    q = last_quarter_end(sub, today)
    if not q:
        return []
    start = (dt.date.fromisoformat(q) - dt.timedelta(days=365)).isoformat()
    end = (dt.date.fromisoformat(q) + dt.timedelta(days=7)).isoformat()
    r = (sub or {}).get("filings", {}).get("recent", {})
    out = []
    for i, f in enumerate(r.get("form", [])):
        items = (r.get("items") or [""] * len(r["form"]))[i] or ""
        if f in ("8-K", "8-K/A") and "2.01" in items.split(",") and start < r["filingDate"][i] <= end:
            out.append({"date": r["filingDate"][i], "acc": r["accessionNumber"][i], "doc": r["primaryDocument"][i], "items": items, "q_end": q})
    return out


def target_name(text: str | None) -> tuple[str | None, str]:
    """Текстът на 8-K → (името на придобитото или None, "acquisition" | "sale" | "unknown"). Чиста функция."""
    t = re.sub(r"\s+", " ", text or "")
    m = _ACQ.search(t)
    if m:
        name = m.group(1).strip(" ,.;")
        prev = None
        while prev != name:
            prev, name = name, _LEGAL.sub("", name).strip(" ,.")
        return (name or None), "acquisition"
    if _SALE.search(t) and not _ACQ_WORD.search(t):
        return None, "sale"
    return None, ("acquisition" if _ACQ_WORD.search(t) else "unknown")


def note_text(hit: dict) -> str:
    """„ръстът вероятно е от придобиване (Interpublic Group of Companies, 26.11.2025)“."""
    return "ръстът вероятно е от придобиване (" + (f"{hit['target']}, " if hit.get("target") else "8-K т. 2.01, ") + _dm(hit["date"]) + ")"


def check(ticker: str, sub: dict | None, today: str, get=None, cache: dict | None = None) -> dict | None:
    """
    Тикърът → {date, acc, target, q_end, text} или None. get(url) → текст (EDGAR; тестовете — готов). Документът не се прочете → без името, но флагът остава (т. 2.01 е придобиване
    или продажба — продажбата се разпознава само по текста). Продажба → None.
    """
    for h in sorted(acquisitions(sub, today), key=lambda x: x["date"], reverse=True):
        key = h["acc"]
        got = (cache or {}).get(key)
        if got is None:
            got = {"target": None, "kind": "unknown"}
            if get is not None:
                try:
                    cik = int(str((sub or {}).get("cik") or "0"))
                    from src import spinoff_watch
                    html = get(f"https://www.sec.gov/Archives/edgar/data/{cik}/{h['acc'].replace('-', '')}/{h['doc']}")
                    name, kind = target_name(spinoff_watch.text_of(html))
                    got = {"target": name, "kind": kind}
                    if cache is not None:
                        cache[key] = got
                except Exception as e:
                    print(f"[inorganic] {ticker} {h['acc']}: {type(e).__name__}: {e}")
        if got.get("kind") == "sale":
            continue
        hit = {**h, "target": got.get("target"), "ticker": ticker}
        hit["text"] = note_text(hit)
        return hit
    return None


def _cache_path() -> pathlib.Path:
    return pathlib.Path(config.DATA_DIR) / config.INORGANIC_CACHE_NAME


def annotate(candidates: list[dict], subs: dict | None, today: str, get=None, cik_map: dict | None = None) -> int:
    """
    card["inorganic"] за картите с придобиване в прозореца (списъкът с подавания — от subs {url: sub}; липсва → не се проверява, без нова заявка). → колко са отбелязани.
    Не вдига: провал → 0 и ред в лога.
    """
    n = 0
    try:
        if cik_map is None:
            from src import insider_buying
            cik_map = insider_buying._ticker_cik_map()
        p = _cache_path()
        try:
            cache = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
        except Exception:
            cache = {}
        before = dict(cache)
        for c in candidates or []:
            cik = (cik_map or {}).get(c.get("ticker"))
            sub = (subs or {}).get(f"https://data.sec.gov/submissions/CIK{str(cik).zfill(10)}.json") if cik else None
            if not sub:
                continue
            hit = check(c["ticker"], sub, today, get=get, cache=cache)
            if hit:
                c["inorganic"] = {k: hit[k] for k in ("date", "acc", "target", "q_end", "text")}
                n += 1
        if cache != before:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception as e:
        print(f"[inorganic] пропуснато: {type(e).__name__}: {e}")
    return n

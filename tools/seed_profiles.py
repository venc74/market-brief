"""
24.12.2026 (fixes-2812-б, т. 3): профилите на биотеха и капитализациите на роботиката — теглени ЛОКАЛНО и записани в data/biotech_basket.json и data/robotics_basket.json.
Причина: в Actions Yahoo quoteSummary връща 401 на всяка заявка (24.12 — 255 от 255, т. 9), а без профил ANT (Anthropic, PBC) и диагностиката (GRAL, ILMN, PACB, …) остават
в кошницата на биотеха, а без капитализация роботиката не реже имената под $100 млн. Само публични данни за дружествата: индустрия, израз от описанието (собствен кандидат / ИИ /
услуги), капитализация, цена, валута, борса, име, дата на тегленето — без ръководството и без нищо лично.

Опресняването в брифа остава както е: biotech.refresh_profiles / robotics.refresh_caps тук попълват само липсващите и по-старите от BIOTECH_PROFILE_MAX_DAYS / ROBOTICS_CAP_MAX_DAYS
(същата функция, същите тикъри като build); след срока брифът пита Yahoo сам, а при отказ старият запис остава.

  .venv/bin/python tools/seed_profiles.py [--extra T1,T2] [--budget 900]
След пускане — git diff --stat data (трябва да са само двата файла).
"""
import argparse
import datetime as dt
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import config                       # noqa: E402
from src import biotech, robotics   # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--extra", default="", help="още тикъри за профилите на биотеха (напр. имената от събитията без профил)")
    ap.add_argument("--budget", type=float, default=900, help="таван на времето за всеки от двата файла, сек.")
    a = ap.parse_args(argv)
    today = dt.date.today().isoformat()

    b = biotech._load(biotech.BASKET_NAME)
    fund_t = sorted({r["ticker"] for d in (b.get("funds") or {}).values() for r in d.get("rows") or []})
    extra = [t.strip().upper() for t in a.extra.split(",") if t.strip()]
    tick = fund_t + list(b.get("news_names") or {}) + extra
    st = biotech.refresh_profiles(b, tick, today, budget_sec=a.budget)
    biotech._save(biotech.BASKET_NAME, b)
    prof = b.get("profiles") or {}
    keep, cut = biotech.members(b)
    print(f"[seed] биотех: {len(set(tick))} тикъра, изтеглени {st['fetched']}, паднали {len(st['failed'])} {st['failed'][:20]}, неизтеглени по времето {st['left']}; "
          f"в кошницата {len(keep)}, вън {len(cut)}: " + ", ".join(f"{c['ticker']} ({c['reason']})" for c in cut))

    r = robotics._load(robotics.BASKET_NAME)
    ms = robotics.members(r)
    rt = [m.get("ticker") or m.get("yahoo") for m in ms if m.get("ticker") or m.get("yahoo")]
    sc = robotics.refresh_caps(r, rt, today, budget_sec=a.budget)
    robotics._save(robotics.BASKET_NAME, r)
    caps = r.get("caps") or {}
    small = {t: c for t, c in caps.items() if isinstance(c.get("cap_usd"), (int, float)) and c["cap_usd"] < config.ROBOTICS_MOVE_MIN_CAP_USD}
    print(f"[seed] роботика: {len(set(rt))} тикъра, изтеглени {sc['fetched']}, паднали {len(sc['failed'])} {sc['failed'][:20]}, неизтеглени по времето {sc['left']}; "
          f"под ${config.ROBOTICS_MOVE_MIN_CAP_USD / 1e6:.0f} млн: {sorted(small)}")
    print(f"[seed] профили в файла: {len(prof)} · капитализации: {len(caps)}")
    return 0 if st["fetched"] or sc["fetched"] else 1


if __name__ == "__main__":
    sys.exit(main())

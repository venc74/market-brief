"""
24.12.2026 (rec-2412): записът на ПРИКЛЮЧИЛИТЕ сесии без бриф — стъпка „Record completed sessions“ в options_record.yml (cron-job.org, 14:05 и 15:05 Берлин в делник,
и на празник: на Thanksgiving 26.11 — и двете пускания). На 25.12 (Коледа, петък) записва сесията от 24.12 (съкратена, до 13:00 Ню Йорк), иначе тя чака сутрешния бриф на 28.12.
Без бриф, без имейл, без тайни. Вече записан ден → излиза за секунди (в обикновен ден сутрешният бриф го е записал). Провал → ред в лога и код 1 (стъпката е continue-on-error).
"""
from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
import config  # noqa: E402
from src import bar_record  # noqa: E402


def main() -> int:
    if not config.BAR_RECORD:
        print("[bar_record] BAR_RECORD = 0 — без запис")
        return 0
    try:
        r = bar_record.record_now()
    except Exception as e:
        print(f"::warning::[bar_record] записът не мина: {type(e).__name__}: {e}")
        return 1
    if r.get("skipped"):
        print(f"[bar_record] {r['skipped']} — нищо за правене")
        return 0
    if r.get("error"):
        print(f"::warning::[bar_record] {r['error']}")
        return 1
    days = ", ".join(f"{d}: +{v['added']} (общо {v['total']})" for d, v in sorted((r.get("days") or {}).items()))
    print(f"[bar_record] последната приключила сесия {r['day']}; непълни преди пускането: {', '.join(r.get('incomplete') or []) or '—'}; "
          f"тикърите — от {r.get('tickers_from')}; {r.get('fetched')}; записано: {days or 'нищо ново'}; "
          f"махнати: {r.get('removed') or '—'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

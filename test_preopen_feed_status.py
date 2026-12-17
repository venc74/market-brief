"""
17.12.2026 (пакет 17.12, Г6): в 15:05 „празен“ фийд (0 нови заглавия, фийдът отговори) ≠ „не се изтегли“ (грешка / HTTP) — както сутрешният ред.
Реално 14.12 в 15:05: „празни фийдове: Reuters Business, AP Business, Reuters World“ — без да казва дали са паднали.
РЕАЛНО: tests/fixtures/preopen_news_feeds_2026-12-14.json (новите заглавия в 15:05, прозорецът на сутрешния бриф).
СИНТЕТИЧНО (означено): кои от трите са с грешка (Reuters Business — HTTP 503; другите два — без грешка): данните от 14.12 не го пазят.
Пускане: python test_preopen_feed_status.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib, pandas as pd
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
from src import preopen
FX = json.loads((ROOT / "tests" / "fixtures" / "preopen_news_feeds_2026-12-14.json").read_text(encoding="utf-8"))
brief = {"news_window": FX["news_window"], "news_diag": {"raw": []}, "top_themes": []}
win = {"dead": [{"source": "Reuters Business", "error": "HTTP 503"}, {"source": "AP Business"}], "front_dead": [{"source": "Reuters World"}]}     # СИНТЕТИЧНО
gather = lambda since: {"items": FX["items"], "window": win}
nr = preopen.news_refresh(brief, pd.Timestamp("2026-12-14T14:05Z"), records=[], watched=[], gather=gather)
assert nr["dead"] == ["AP Business", "Reuters World"] and nr["failed"] == [{"source": "Reuters Business", "error": "HTTP 503"}], nr
line = preopen.news_refresh_lines(nr)[0]
print("  ✓", line[:260])
assert "; без нови заглавия (фийдът отговори): AP Business, Reuters World" in line
assert "; не се изтеглиха: Reuters Business (HTTP 503) — празното при тях НЕ значи, че няма новини" in line
assert "празни фийдове" not in line
print("ВСИЧКО МИНА")

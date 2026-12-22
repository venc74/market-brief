"""
22.12.2026 (пакет 22.12, А5): след config.NASDAQ_MAX_TIMEOUTS (2) поредни таймаута api.nasdaq.com не се пита повече в същото пускане.
РЕАЛНО (от живите брифове): на 18, 21 и 22.12 всяка заявка висеше 20 с — run_steps: week_calendar 201.7 / 202.8 / 201.9 с (17.12, когато Nasdaq работеше — 92.4 с),
econ_yesterday 20.1 / 40.3 / 40.2 с, overnight 20.6 / 20.7 / 20.3 с.
СИНТЕТИЧНО (означено): requests.get е подменен — вдига ReadTimeout веднага (без мрежа); броим колко заявки тръгват.
Пускане: python test_nasdaq_breaker.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib, datetime as dt
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import requests
import config
from src import econ_calendar as ec, splits_calendar as sc

calls = []
_real_get = requests.get


def fake_get(url, *a, **k):
    calls.append(url)
    if "api.nasdaq.com" in url:
        raise requests.exceptions.ReadTimeout("Read timed out. (read timeout=20)")
    raise requests.exceptions.ConnectionError("без мрежа в теста")


def reset():
    calls.clear()
    ec.NASDAQ_STATE.update(timeouts=0, skipped=0, lost_sec=0.0)


requests.get = fake_get
try:
    print("── 1. Два таймаута → третата заявка не тръгва ──")
    reset()
    for i in range(2):
        try:
            ec.fetch_econ(dt.date(2026, 12, 22))
            raise AssertionError("трябваше ReadTimeout")
        except requests.exceptions.ReadTimeout:
            pass
    try:
        ec.fetch_earnings(dt.date(2026, 12, 22))
        raise AssertionError("трябваше NasdaqSkipped")
    except ec.NasdaqSkipped as e:
        assert ec.err_name(e) == "не е питан (2 таймаута по-рано)"
    assert len(calls) == 2 and ec.NASDAQ_STATE["timeouts"] == 2 and ec.NASDAQ_STATE["skipped"] == 1, (calls, ec.NASDAQ_STATE)
    print("  ✓ 2 заявки, третата — „не е питан (2 таймаута по-рано)“")

    print("── 2. Календарът на седмицата: 6 дни × 2 заявки → само 2 тръгват; редът казва защо ──")
    reset()
    w = ec.build_week(dt.date(2026, 12, 22), {}, {}, ff_fn=lambda: (_ for _ in ()).throw(requests.exceptions.ConnectionError("без ForexFactory")))
    nas = [u for u in calls if "api.nasdaq.com" in u]
    assert len(nas) == 2, nas
    errs = w["errors"]
    assert any(e.startswith("данни 22.12: ReadTimeout") for e in errs) and any("не е питан (2 таймаута по-рано)" in e for e in errs), errs
    print("  ✓", "; ".join(errs[:4]))

    print("── 3. Нов успех нулира брояча (едно бавно отговаряне не спира деня) ──")
    reset()
    ec.NASDAQ_STATE["timeouts"] = 1
    requests.get = lambda url, *a, **k: type("R", (), {"raise_for_status": lambda s: None, "json": lambda s: {"data": {"rows": []}}})()
    assert ec.fetch_econ(dt.date(2026, 12, 22)) == [] and ec.NASDAQ_STATE["timeouts"] == 0
    requests.get = fake_get
    print("  ✓ след успешна заявка броячът е 0")

    print("── 4. Сплитовете — същата спирачка: Nasdaq не се пита, остава резервата ──")
    reset()
    ec.NASDAQ_STATE["timeouts"] = 2
    rows, err = sc._from_nasdaq(dt.date(2026, 12, 21))
    assert rows == [] and err.startswith("Nasdaq: NasdaqSkipped") and not calls, (err, calls)
    print("  ✓", err[:60])

    print("── 5. Таймаут на ForexFactory / Yahoo не се брои за Nasdaq ──")
    reset()
    try:
        ec._get_json("https://nfs.faireconomy.media/ff_calendar_thisweek.json")
    except requests.exceptions.ConnectionError:
        pass
    assert ec.NASDAQ_STATE["timeouts"] == 0
    print("  ✓")
finally:
    requests.get = _real_get
    reset()
assert config.NASDAQ_MAX_TIMEOUTS == 2 and config.NASDAQ_TIMEOUT_SEC == 20
print("OK")

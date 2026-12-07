"""
07.12.2026: ключът за BLS API v2 — тайната BLS_API_KEY в GitHub (сутрешният бриф и 15:05). С ключ — v2 (ключът в тялото на POST); без ключ — v1, както досега; невалиден → данните
пак през v1. На страницата — един ред „BLS ключ: валиден / невалиден / липсва“ (+ „не се провери (причина)“). Ключът не излиза никъде: пробата на 07.12 показа, че BLS го връща
ДОСЛОВНО в грешката („The key:<ключът> provided by the User is invalid“) — econ_actuals.redact го маха преди лог, страница, имейл и JSON.

РЕАЛНО: tests/fixtures/bls_v2_key_2026-12-07.json — отговорите на v2 от 07.12 (с нарочно невалиден ключ — 32 нули — и без ключ; структурата на успешния отговор е като с ключ);
         tests/fixtures/econ_actuals_2026-12.json — отговорът на BLS v1 (05.12), календарът на Nasdaq и сутрешните редове за 04.12; tests/fixtures/brief_2026-10-19.json — рамката.
СИНТЕТИЧНО (означено на реда): „валидният“ ключ (няма истински в теста), вторият невалиден ключ, вмъкнат в реалното съобщение на BLS, мрежовият провал, рамката на календара,
             отговорите без успех на v2 (4б), часовете на повторния сутрешен бриф (5).
Без мрежа: заявките отиват към post=…, който връща реалните отговори. Пускане: python test_bls_key.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, copy, pathlib, tempfile, io, contextlib, re, html as _h, datetime as dt
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_bls_key_")
config.DATA_DIR = pathlib.Path(_tmp.name) / "data"; config.DOCS_DIR = pathlib.Path(_tmp.name) / "docs"
config.DATA_DIR.mkdir(); config.DOCS_DIR.mkdir()
from src import econ_actuals as ea, econ_calendar as ec, render

V2 = json.loads((ROOT / "tests" / "fixtures" / "bls_v2_key_2026-12-07.json").read_text(encoding="utf-8"))
FX = json.loads((ROOT / "tests" / "fixtures" / "econ_actuals_2026-12.json").read_text(encoding="utf-8"))
B19 = json.loads((ROOT / "tests" / "fixtures" / "brief_2026-10-19.json").read_text(encoding="utf-8"))
flat = lambda s: re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", s)))
D04 = dt.date(2026, 12, 4)
nasdaq04 = lambda d: ec.parse_econ(FX["nasdaq"]["2026-12-04"], D04)
morning04 = FX["morning"]["2026-12-04"]["econ"]

BAD0 = V2["invalid_key_sent"]                                       # РЕАЛНО: ключът от пробата (32 нули — нарочно невалиден, не е истински)
BAD1 = "a1b2c3d4e5f60718293a4b5c6d7e8f90"                           # СИНТЕТИЧНО: втори невалиден ключ
GOOD = "f0e1d2c3b4a5968778695a4b3c2d1e0f"                           # СИНТЕТИЧНО: „валиден“ ключ (BLS приема само истински — тук отговорът е подаден)
assert V2["invalid_key"]["status"] == "REQUEST_NOT_PROCESSED" and BAD0 in V2["invalid_key"]["message"][0]       # РЕАЛНО: BLS връща ключа дословно
assert V2["no_key"]["status"] == "REQUEST_SUCCEEDED" and V2["no_key"]["Results"]["series"][0]["seriesID"] == "LNS14000000"
assert config.BLS_API_KEY == ""                                     # nonet_guard маха …_API_KEY от средата — тестът не вижда истински ключ


def invalid_for(key: str) -> dict:
    """Реалният отговор на v2 за невалиден ключ — с ключа, който е изпратен (BAD0 — дословно от пробата; друг — СИНТЕТИЧНО вмъкнат в реалното съобщение)."""
    p = copy.deepcopy(V2["invalid_key"])
    p["message"] = [m.replace(BAD0, key) for m in p["message"]]
    return p


def server(v2_reply, v1_reply=None):
    """post=… за econ_actuals: записва (адрес, тяло) и връща отговора; Exception → вдига го (без мрежа)."""
    calls = []

    def post(url, body):
        calls.append((url, copy.deepcopy(body)))
        r = v2_reply if url == config.BLS_API_URL_V2 else (v1_reply if v1_reply is not None else FX["bls"])
        if isinstance(r, Exception):
            raise r
        return copy.deepcopy(r)
    return post, calls


def no_post(url, body):
    raise AssertionError(f"заявка без нужда: {url}")


def quiet(fn, *a, **k):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        out = fn(*a, **k)
    return out, buf.getvalue()


def page_of(brief: dict) -> str:
    with contextlib.redirect_stdout(io.StringIO()):
        return render.render_dashboard(brief, publish=False)


LINES_V1 = [ea.line(x) for x in ea.collect(D04, "09:05", morning04, calendar_fn=nasdaq04, bls_fn=lambda s: FX["bls"])["released"]]     # както досега (без ключ)
assert "08:30 · Nonfarm Payrolls (ноември 2026): −6K · консенсус 92K · предишно 165K (ревизирано +144K) — под консенсуса · BLS CES0000000001" in LINES_V1

print("── 1. липсва: без ключ — v1 както досега, сутрешната проверка без заявка ──")
assert ea.key_check(key="", post=no_post) == {"state": "missing"} and ea.key_check(post=no_post) == {"state": "missing"}
post, calls = server(AssertionError("v2 без ключ"))
raw, log = quiet(ea.fetch_bls, ["CES0000000001", "LNS14000000"], post=post)
assert calls == [(config.BLS_API_URL, {"seriesid": ["CES0000000001", "LNS14000000"]})]                       # тялото — същото като досега
assert raw["_key_state"] == "missing" and ea.parse_bls(raw) == ea.parse_bls(FX["bls"]) and log == ""
r = ea.collect(D04, "09:05", morning04, calendar_fn=nasdaq04, bls_fn=lambda s: ea.fetch_bls(s, post=server(None)[0], key=""))
assert [ea.line(x) for x in r["released"]] == LINES_V1 and r["bls_key"] == {"state": "missing"}
print("  ✓ v1, тялото {seriesid} без ключ; числата на 04.12 — същите; „липсва“ без заявка")

print("── 2. невалиден: v2 отказва (РЕАЛНИЯТ отговор), данните — през v1; ключът не излиза ──")
for bad in (BAD0, BAD1):
    post, calls = server(invalid_for(bad))
    chk, log1 = quiet(ea.key_check, key=bad, post=post)
    assert chk == {"state": "invalid"} and calls[0][0] == config.BLS_API_URL_V2 and calls[0][1]["registrationkey"] == bad and bad not in calls[0][0]
    post, calls = server(invalid_for(bad))
    raw, log2 = quiet(ea.fetch_bls, ["CES0000000001"], post=post, key=bad)
    assert [u for u, _ in calls] == [config.BLS_API_URL_V2, config.BLS_API_URL] and "registrationkey" not in calls[1][1]       # v1 — без ключа
    assert raw["_key_state"] == "invalid" and ea.parse_bls(raw) == ea.parse_bls(FX["bls"])
    assert bad not in log1 + log2 and "невалиден" in log2 and "key:***" in log2, log2                     # съобщението на BLS — с маскиран ключ
    assert ea.redact(invalid_for(bad)["message"][0], key=bad) == "The key:*** provided by the User is invalid. Please provide a proper key for the operation to be successful"
r, log = quiet(ea.collect, D04, "09:05", morning04, calendar_fn=nasdaq04, bls_fn=lambda s: ea.fetch_bls(s, post=server(invalid_for(BAD1))[0], key=BAD1))
assert [ea.line(x) for x in r["released"]] == LINES_V1 and r["bls_key"] == {"state": "invalid"} and BAD1 not in log + json.dumps(r, ensure_ascii=False)
# и v1 падне → грешката в карето е без ключа, състоянието — невалиден (СИНТЕТИЧНО: v1 отговаря с отказ, в който е вмъкнат ключът)
v1_fail = {"status": "REQUEST_NOT_PROCESSED", "message": [f"echo key:{BAD1} threshold"]}
r, log = quiet(ea.collect, D04, "09:05", morning04, calendar_fn=nasdaq04, bls_fn=lambda s: ea.fetch_bls(s, post=server(invalid_for(BAD1), v1_fail)[0], key=BAD1))
assert r["bls_key"] == {"state": "invalid"} and r["bls_error"].startswith("ValueError: BLS: echo key:*** threshold") and BAD1 not in json.dumps(r, ensure_ascii=False) + log
assert all("BLS: не се провери (ValueError: BLS: echo key:***" in (x["note"] or "") for x in r["released"] if x["event"] in ea.SPECS)
print("  ✓ „The key:*** provided by the User is invalid …“; данните от v1 — същите числа; v1 падне → бележката без ключа")

print("── 3. валиден: v2 с ключа в тялото (РЕАЛНИЯТ успешен отговор на v2), без v1 ──")
post, calls = server(V2["no_key"])
assert ea.key_check(key=GOOD, post=post) == {"state": "valid"}
y = dt.date.today().year
assert calls == [(config.BLS_API_URL_V2, {"seriesid": [config.BLS_KEY_CHECK_SERIES], "startyear": str(y - 1), "endyear": str(y), "registrationkey": GOOD})]
v2_data = {**FX["bls"]}                                                       # успешният отговор на v2 е със същата структура — данните на 05.12 (РЕАЛНИ, от v1)
post, calls = server(v2_data)
raw, log = quiet(ea.fetch_bls, ["CES0000000001", "LNS14000000"], post=post, key=GOOD)
assert [u for u, _ in calls] == [config.BLS_API_URL_V2] and calls[0][1] == {"seriesid": ["CES0000000001", "LNS14000000"], "startyear": str(y - 2), "endyear": str(y),
                                                                            "registrationkey": GOOD} and GOOD not in calls[0][0]
assert raw["_key_state"] == "valid" and log == ""
r = ea.collect(D04, "09:05", morning04, calendar_fn=nasdaq04, bls_fn=lambda s: ea.fetch_bls(s, post=server(v2_data)[0], key=GOOD))
assert [ea.line(x) for x in r["released"]] == LINES_V1 and r["bls_key"] == {"state": "valid"}
print("  ✓ една заявка към v2 (ключът и годините — в тялото, не в адреса); числата — същите")

print("── 4. не се провери: v2 не отговори (СИНТЕТИЧНО: ConnectionError) → v1; проверката — с причината, без ключа ──")
err = ConnectionError(f"HTTPSConnectionPool: Max retries exceeded (key:{GOOD})")
post, _ = server(err)
assert ea.key_check(key=GOOD, post=post) == {"state": "unchecked", "note": "ConnectionError"}
raw, log = quiet(ea.fetch_bls, ["CES0000000001"], post=server(err)[0], key=GOOD)
assert raw["_key_state"] == "unchecked" and GOOD not in log and "не отговори (ConnectionError)" in log
odd = {"status": "REQUEST_NOT_PROCESSED", "message": [f"daily threshold reached for key:{GOOD}"]}               # СИНТЕТИЧНО: отказ, който не е „невалиден ключ“
assert ea.key_check(key=GOOD, post=server(odd)[0]) == {"state": "unchecked", "note": "BLS: daily threshold reached for key:***"}
print("  ✓ „не се провери (ConnectionError)“; отказ по друга причина — „не се провери (BLS: … key:***)“")

print("── 4б. „валиден“ — САМО успешен отговор на v2 на заявка с ключа при това пускане; тайната сама по себе си не стига ──")
import requests as _rq
config.BLS_API_KEY = GOOD                                                                                   # СИНТЕТИЧНО: „тайната“ — както я чете config в задачата
try:
    post, calls = server(V2["no_key"])                                                                     # сутрешната стъпка bls_key вика key_check() без аргументи
    assert ea.key_check(post=post) == {"state": "valid"} and len(calls) == 1 and calls[0][0] == config.BLS_API_URL_V2
    assert calls[0][1]["registrationkey"] == GOOD and calls[0][1]["seriesid"] == [config.BLS_KEY_CHECK_SERIES]                  # една заявка, една серия
    not_ok = [invalid_for(GOOD), odd, {}, None, [], "REQUEST_SUCCEEDED", {"status": "REQUEST_FAILED"}, {"status": "request_succeeded"},
              {"Results": V2["no_key"]["Results"]}, _rq.HTTPError("503 Server Error"), ValueError("Expecting value: line 1 column 1"), TimeoutError("timed out")]
    for reply in not_ok:                                                                                    # СИНТЕТИЧНО (освен реалния отказ): всичко, което не е успех на v2
        chk = ea.key_check(post=server(reply)[0])
        raw, log = quiet(ea.fetch_bls, ["CES0000000001"], post=server(reply)[0])
        assert chk["state"] in ("invalid", "unchecked") and raw["_key_state"] in ("invalid", "unchecked"), (reply, chk, raw["_key_state"])
        assert ea.key_line({"bls_key": chk})["text"] != "BLS ключ: валиден" and GOOD not in log + json.dumps(chk, ensure_ascii=False)
finally:
    config.BLS_API_KEY = ""
print(f"  ✓ с тайната: една заявка към v2 (една серия); {len(not_ok)} отговора / провала без успех на v2 → „невалиден“ / „не се провери“, никога „валиден“")

print("── 5. страницата: ЕДИН ред „BLS ключ: …“; 15:05 печели над сутринта; ключът — никъде (страница, имейл, JSON) ──")
WEEK = {"ok": True, "source": "Nasdaq", "errors": [], "days": [FX["morning"]["2026-12-04"]]}                    # СИНТЕТИЧНО: рамката (денят — РЕАЛНИЯТ сутрешен ред от 04.12)
want = {"valid": "BLS ключ: валиден", "invalid": "BLS ключ: невалиден", "missing": "BLS ключ: липсва", "unchecked": "BLS ключ: не се провери (ConnectionError)"}
for st, text in want.items():
    for week in (WEEK, None):
        b = copy.deepcopy(B19)
        b["date"], b["week_calendar"] = "2026-12-07", week                                                     # СИНТЕТИЧНО: датата
        b["bls_key"] = {"state": st, **({"note": "ConnectionError"} if st == "unchecked" else {})}
        html = page_of(b)
        t = flat(html)
        assert t.count("BLS ключ:") == 1 and text in t, (st, week is not None, [m.start() for m in re.finditer("BLS ключ", t)])
        for k in (BAD0, BAD1, GOOD):
            assert k not in html
b = copy.deepcopy(B19)
b.update(date="2026-12-07", week_calendar=WEEK, bls_key={"state": "valid"},
         preopen={"date": "2026-12-07", "time_ny": "09:05", "time_berlin": "15:05", "ok": True, "gaps": [], "levels": [], "watch": [],
                  "econ_today": {"released": [], "upcoming": [], "bls_key": {"state": "invalid"}}})              # СИНТЕТИЧНО: каре, в което v2 отказа
t = flat(page_of(b))
assert t.count("BLS ключ:") == 1 and "BLS ключ: невалиден" in t
b["preopen"]["econ_today"].pop("bls_key")                                                                       # 15:05 без заявка към BLS → сутрешното
t = flat(page_of(b))
assert t.count("BLS ключ:") == 1 and "BLS ключ: валиден" in t
# повторен сутрешен бриф СЛЕД 15:05 (main.preopen_today пази карето на деня) — неговата проверка е по-новата и печели (СИНТЕТИЧНО: часовете и състоянията)
b["preopen"]["econ_today"]["bls_key"], b["bls_key"] = {"state": "valid"}, {"state": "invalid"}
b["generated_utc"] = "2026-12-07T06:30:04+00:00"                                       # обичайният бриф (07:30 Берлин) — преди карето → 15:05 печели
assert ea.key_line(b)["text"] == "BLS ключ: валиден"
b["generated_utc"] = "2026-12-07T15:40:00+00:00"                                       # повторен бриф в 16:40 Берлин — след карето (09:05 Ню Йорк = 14:05 UTC)
t = flat(page_of(b))
assert t.count("BLS ключ:") == 1 and "BLS ключ: невалиден" in t
b["generated_utc"] = "нечетимо"                                                        # без час → 15:05, както досега
assert ea.key_line(b)["text"] == "BLS ключ: валиден"
b.pop("generated_utc")
b["preopen"]["econ_today"].pop("bls_key")
b["bls_key"] = {"state": "valid"}
old = copy.deepcopy(B19)                                                                                        # старите брифове (без поле) — без реда
assert "BLS ключ" not in flat(page_of(old)) and ea.key_line(old) is None
with contextlib.redirect_stdout(io.StringIO()):
    mail = render.render_email(b)
assert "BLS ключ" not in mail and all(k not in mail for k in (BAD0, BAD1, GOOD))                               # редът е само на страницата
assert ea.key_line({"bls_key": {"state": "unchecked", "note": f"BLS: x key:{GOOD}"}})["text"] == "BLS ключ: не се провери (BLS: x key:***)"
print("  ✓ „BLS ключ: валиден / невалиден / липсва / не се провери (…)“ — по един ред, с и без календара; 15:05 печели (повторен бриф след 15:05 — неговата проверка); старите брифове и имейлът — без реда")

print("── 6. задачите: тайната е подадена на сутрешния бриф и на 15:05; сутринта — стъпката bls_key ──")
for wf in ("daily_brief.yml", "options_record.yml"):
    y_ = (ROOT / ".github" / "workflows" / wf).read_text(encoding="utf-8")
    assert re.search(r"^\s+BLS_API_KEY: \$\{\{ secrets\.BLS_API_KEY \}\}", y_, re.M), wf
    assert "echo $BLS_API_KEY" not in y_ and "echo \"$BLS_API_KEY" not in y_, wf
main_src = (ROOT / "src" / "main.py").read_text(encoding="utf-8")
assert 'steps.step("bls_key", _bls_key' in main_src and '"bls_key": bls_key,' in main_src
_ea_src = (ROOT / "src" / "econ_actuals.py").read_text(encoding="utf-8")
assert "getenv" not in _ea_src and "os.environ" not in _ea_src and 'BLS_API_KEY = os.getenv("BLS_API_KEY"' in (ROOT / "config.py").read_text(encoding="utf-8")     # само през config
print("  ✓ двата workflow-а подават secrets.BLS_API_KEY; ключът се чете само в config")
print("\n✅ test_bls_key: всичко мина")

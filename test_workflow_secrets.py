"""
23.12.2026 (пакет 23.12-б, т. 1): всяка стъпка в workflow-ите получава тайните, които кодът ѝ ползва.

Причината: на 23.12 в 15:05 числата на данните (БВП, ценовият индекс, базовият PCE, дълготрайните стоки) излязоха „FRED …: не се изтегли“ — стъпката
„Pre-open update“ в options_record.yml нямаше FRED_API_KEY (имаше го само „Recompute“), econ_actuals.fetch_fred падна на fredgraph.csv, а той не отговаря.

Как: за всяка стъпка с „python src/X.py“ — затварянето по импортите (ast, всички `from src import …` / `import src.…`, и тези във функциите) и кои тайни четат
тези модули (config.<ТАЙНА> / os.getenv("<ТАЙНА>")). Нужните — в env на стъпката като ${{ secrets.<ТАЙНА> }}; нарочните изключения — в EXEMPT с причината.
EXEMPT се пази честен: изключена тайна, която кодът вече не ползва или която стъпката все пак получава, е грешка (списъкът не бива да остарява).
Без мрежа; чете само .github/workflows/ и src/.
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import ast
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent
WF = ROOT / ".github" / "workflows"
SECRETS = ("ANTHROPIC_API_KEY", "FRED_API_KEY", "BLS_API_KEY", "EDGAR_UA", "GMAIL_USER", "GMAIL_APP_PASSWORD", "SENDGRID_API_KEY", "EMAIL_TO")
# Нарочно без тайната — (файл, стъпка) → {тайна: причина}. „*“ — за всяка стъпка.
EXEMPT = {
    ("*", "*"): {"SENDGRID_API_KEY": "EMAIL_METHOD=smtp — SendGrid не се ползва (emailer.py го чете само при EMAIL_METHOD=sendgrid)"},
    ("options_record.yml", "Recompute (assembled daily bar)"): {
        "ANTHROPIC_API_KEY": "преизчисляването е без AI — AI частите са сутрешните (recompute.KEEP_STEPS: model, news, crypto, watch …)",
        "BLS_API_KEY": "редът „BLS ключ“ е сутрешният (recompute.KEEP_STEPS: bls_key); числата на данните са в карето, не тук",
        "GMAIL_USER": "без имейл от преизчисляването — имейлът е от карето (preopen.regime_change)",
        "GMAIL_APP_PASSWORD": "без имейл от преизчисляването — имейлът е от карето",
        "EMAIL_TO": "без имейл от преизчисляването — имейлът е от карето",
    },
    ("options_record.yml", "Pre-open update"): {
        "ANTHROPIC_API_KEY": "карето е без AI (от 03.11: заглавията дословно, без превод в 15:05)",
    },
}
USE = re.compile(r"\bconfig\.(" + "|".join(SECRETS) + r")\b|getenv\(\s*[\"'](" + "|".join(SECRETS) + r")[\"']|environ(?:\.get\(|\[)\s*[\"'](" + "|".join(SECRETS) + r")[\"']")


def steps_of(path: pathlib.Path) -> list[dict]:
    """Стъпките на един workflow (без YAML библиотека — само формата на нашите файлове): [{"name", "env": {ключ: стойност}, "run"}]."""
    out, cur, in_env, env_ind = [], None, False, 0
    for ln in path.read_text(encoding="utf-8").splitlines():
        s = ln.split(" #")[0].rstrip()
        if not s.strip():
            continue
        ind = len(s) - len(s.lstrip())
        m = re.match(r"\s*- (name|uses):\s*(.+)$", s)
        if m:
            cur = {"name": m.group(2).strip() if m.group(1) == "name" else f"uses {m.group(2).strip()}", "env": {}, "run": ""}
            out.append(cur)
            in_env = False
            continue
        if cur is None:
            continue
        if in_env and ind > env_ind and ":" in s:
            k, _, v = s.strip().partition(":")
            cur["env"][k.strip()] = v.strip()
            continue
        in_env = False
        if re.match(r"\s+env:\s*$", s):
            in_env, env_ind = True, ind
        elif re.match(r"\s+run:", s):
            cur["run"] = s.split("run:", 1)[1].strip()
        elif cur["run"] == "|" or cur["run"].startswith("| "):
            cur["run"] += "\n" + s.strip()
    return out


def imports(path: pathlib.Path) -> set[str]:
    out = set()
    for n in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(n, ast.ImportFrom) and n.module:
            if n.module == "src":
                out |= {f"src/{a.name}.py" for a in n.names}
            elif n.module.startswith("src."):
                out.add(n.module.replace(".", "/") + ".py")
        elif isinstance(n, ast.Import):
            out |= {a.name.replace(".", "/") + ".py" for a in n.names if a.name.startswith("src.")}
    return {p for p in out if (ROOT / p).exists()}


def closure(entry: str) -> set[str]:
    seen, todo = set(), [entry]
    while todo:
        p = todo.pop()
        if p not in seen:
            seen.add(p)
            todo += list(imports(ROOT / p))
    return seen


def used(files: set[str]) -> dict[str, set[str]]:
    u: dict[str, set[str]] = {}
    for f in files:
        for m in USE.finditer((ROOT / f).read_text(encoding="utf-8")):
            u.setdefault(next(g for g in m.groups() if g), set()).add(f)
    return u


def given(step: dict) -> set[str]:
    return {k for k, v in step["env"].items() if k in SECRETS and re.fullmatch(r"\$\{\{\s*secrets\.%s\s*\}\}" % re.escape(k), v)}


problems, checked = [], []
for wf in sorted(WF.glob("*.yml")):
    for st in steps_of(wf):
        m = re.search(r"\bpython3?\s+(src/\w+\.py|tools/\w+\.py|run_tests\.py)", st["run"])
        if not m:
            continue
        entry = m.group(1)
        if entry == "run_tests.py":                                   # тестовете — нарочно без тайни (nonet_guard ги маха от средата)
            assert not given(st), f"{wf.name} / {st['name']}: тестовете не бива да получават тайни ({sorted(given(st))})"
            continue
        need = used(closure(entry))
        ex = {**EXEMPT[("*", "*")], **EXEMPT.get((wf.name, st["name"]), {})}
        have = given(st)
        for sec in sorted(set(need) - have - set(ex)):
            problems.append(f"{wf.name} / {st['name']}: липсва {sec} (ползва го {', '.join(sorted(need[sec])[:3])})")
        for sec in sorted(set(EXEMPT.get((wf.name, st["name"]), {}))):
            if sec not in need:
                problems.append(f"{wf.name} / {st['name']}: изключението за {sec} е остаряло — кодът вече не го ползва")
            if sec in have:
                problems.append(f"{wf.name} / {st['name']}: {sec} е изключен, а стъпката го получава — махни едното")
        checked.append((wf.name, st["name"], entry, sorted(have)))

# стъпките, за които става дума, са намерени (иначе тестът би минал празен)
names = {(w, n) for w, n, _, _ in checked}
for k in [k for k in EXEMPT if k != ("*", "*")] + [("daily_brief.yml", "Run the brief")]:
    assert k in names, f"стъпката {k} не е намерена в workflow-ите — смени името в EXEMPT / теста"
assert not problems, "тайните на стъпките:\n  " + "\n  ".join(problems)

# 1. Конкретно — 23.12: „Pre-open update“ получава FRED_API_KEY (числата на данните в 15:05 през официалния API на FRED)
pre = next(st for st in steps_of(WF / "options_record.yml") if st["name"] == "Pre-open update")
assert "FRED_API_KEY" in given(pre), pre["env"]
assert "src/econ_actuals.py" in used(closure("src/preopen.py"))["FRED_API_KEY"]

# 2. Синтетично (изкривен workflow): без FRED_API_KEY в „Pre-open update“ тестът го хваща
import tempfile                                                           # noqa: E402
with tempfile.TemporaryDirectory() as td:
    p = pathlib.Path(td) / "options_record.yml"
    p.write_text("\n".join(ln for ln in (WF / "options_record.yml").read_text(encoding="utf-8").splitlines() if "23.12-б, т. 1" not in ln), encoding="utf-8")
    st = next(s for s in steps_of(p) if s["name"] == "Pre-open update")
    assert "FRED_API_KEY" not in given(st), st["env"]
    assert "FRED_API_KEY" in set(used(closure("src/preopen.py"))) - given(st)

print(f"test_workflow_secrets: OK — {len(checked)} стъпки с Python ({', '.join(f'{w}/{n}' for w, n, _, _ in checked)}); изключенията — с причината")

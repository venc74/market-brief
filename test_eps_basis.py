"""
27.11.2026 (уикенд пакет, т. 9): EPS изненадата — едно към едно или „основата е различна“; втори източник (Nasdaq), когато Yahoo няма отчетен EPS.
  • 25.11 в 07:30: „Нощта“ — DELL „EPS $2.35 срещу $6.55 очаквана (Nasdaq)“ при +1.2% след затварянето: различна основа (Nasdaq по-късно смени отчетения на $9.16, +39.85%).
  • 24.11: DKS и ANF в карето — „изненадата в EPS не е налична (Yahoo няма …)“; Nasdaq ги има (DKS $1.94 срещу $1.38, ANF $3.82 срещу $3.15).

РЕАЛНО: tests/fixtures/nasdaq_eps_2026-11-24.json — календарът на отчетите на Nasdaq за 24 и 25.11 (DKS, ANF, DELL, BBY), изтеглен на 27.11; DELL $2.35 / $6.55 — от брифа на 25.11.
10.12.2026 (пакет 10.12, А1): сравнява се САМО еднаква основа — Nasdaq без сметната изненада е предварително число (AVGO 10.12 „EPS $1.61 срещу $3.45“ — прессъобщението:
GAAP $3.22, коригиран $3.91); тогава двойката на Yahoo, иначе числото с „основата не е потвърдена“ и без процент.
РЕАЛНО (10.12): tests/fixtures/eps_basis_2026-12-10.json — EPS в „Нощта“ в 07:30 (DELL 25.11, MRVL 02.12, AVGO 10.12), Nasdaq след обновяването, Yahoo get_earnings_dates и 8-K ex. 99.1.
СИНТЕТИЧНО (означено): празният отговор на Yahoo и отрицателният EPS; рамката на quoteSummary в т. 3 (числата в нея — реалните на Yahoo).
Пускане: python run_tests.py test_eps_basis
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib, datetime as dt
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
from src import qm_ep, overnight

FX = json.loads((ROOT / "tests" / "fixtures" / "nasdaq_eps_2026-11-24.json").read_text(encoding="utf-8"))
fetch = lambda d: FX["days"].get(d.isoformat(), {}).get("parsed", [])

print("── 1. различна основа ──")
assert qm_ep.eps_basis(2.35, 6.55) == "основата е различна (вероятно GAAP срещу коригирана) — изненадата не се смята"   # РЕАЛНО: DELL 25.11, 07:30
assert qm_ep.eps_basis(9.16, 6.55) is None and qm_ep.eps_basis(1.94, 1.38) is None                         # РЕАЛНО: Nasdaq по-късно; DKS
assert qm_ep.eps_basis(0.12, 0.05) is None                                                                 # СИНТЕТИЧНО: малки числа — без отношението
assert qm_ep.eps_basis(-0.10, 0.20) is not None                                                            # СИНТЕТИЧНО: противоположни знаци
row = overnight.company_row({"ticker": "DELL", "name": "Dell Technologies"}, {"eps": "$2.35", "eps_forecast": "$6.55"}, None, None, [], "2026-11-24")
assert row["lines"][0] == "EPS $2.35 срещу $6.55 очаквана (Nasdaq) — основата е различна (вероятно GAAP срещу коригирана) — изненадата не се смята" and row["eps"]["surprise"] is None
print(f"  ✓ «{row['lines'][0]}»")

print("── 2. РЕАЛНО: Nasdaq като втори източник (DKS, ANF — 24.11) ──")
dks = qm_ep.eps_surprise("DKS", "2026-11-23", rows=[], nasdaq_fn=fetch)                                    # СИНТЕТИЧНО: Yahoo — празно
assert dks == {"date": "2026-11-24", "reported": 1.94, "estimate": 1.38, "surprise_pct": 40.6, "source": "Nasdaq"}, dks
anf = qm_ep.eps_surprise("ANF", "2026-11-23", rows=[], nasdaq_fn=fetch)
assert (anf["reported"], anf["estimate"], anf["surprise_pct"]) == (3.82, 3.15, 21.3)
assert qm_ep.earnings_line(dks) == "отчет: EPS $1.94 срещу очаквани $1.38 (изненада +40.6%) (Nasdaq)"
none = qm_ep.eps_surprise("ZZZZ", "2026-11-23", rows=[], nasdaq_fn=fetch)
assert none["error"] == "Yahoo няма отчетен EPS за тази дата; Nasdaq няма отчетен EPS за тази дата"
assert qm_ep.eps_surprise("DKS", "2026-11-23", rows=[]).get("error") == "Yahoo няма отчетен EPS за тази дата"   # редове от теста без Nasdaq функция — без мрежа
assert qm_ep.eps_num("($0.12)") == -0.12
print(f"  ✓ «{qm_ep.earnings_line(dks)}»; ANF $3.82 срещу $3.15 (+21.3%)")
print("── 3. 10.12 (А1): Nasdaq без сметната изненада — основата не е потвърдена; Yahoo — един доставчик ──")
E = json.loads((ROOT / "tests" / "fixtures" / "eps_basis_2026-12-10.json").read_text(encoding="utf-8"))
for t in ("AVGO", "MRVL"):                                                                                    # РЕАЛНО: сутрешните числа (07:30) — отношение 0.47 / 0.78, минаваха
    m = E["morning_0730"][t]
    assert qm_ep.eps_basis(qm_ep.eps_num(m["eps"]), qm_ep.eps_num(m["eps_forecast"])) is None
    r = overnight.company_row({"ticker": t}, {"eps": m["eps"], "eps_forecast": m["eps_forecast"]}, None, None, [], m["date"])
    assert r["lines"][0] == f"EPS {m['eps']} срещу {m['eps_forecast']} очаквана (Nasdaq) — {qm_ep.EPS_UNCONFIRMED}" and r["eps"]["surprise"] is None and r["eps"]["basis"] == qm_ep.EPS_UNCONFIRMED
    s8 = E["sec_8k"][t]
    assert qm_ep.eps_num(m["eps"]) not in (s8.get("gaap"), s8["non_gaap"])                                    # предварителното число не е нито GAAP, нито коригираното
print(f"  ✓ AVGO «EPS $1.61 срещу $3.45 очаквана (Nasdaq) — {qm_ep.EPS_UNCONFIRMED}» (8-K: GAAP $3.22, коригиран $3.91); MRVL $0.62 — същото")
y = E["yahoo"]["AVGO"]
qs = {"earnings": {"earningsChart": {"quarterly": [{"date": "4Q2026", "reportedDate": {"fmt": "2026-12-09"}, "actual": {"raw": y["reported"]}, "estimate": {"raw": y["estimate"]}}]},
                   "financialsChart": {"quarterly": []}}}                                                     # СИНТЕТИЧНО: рамката на quoteSummary; числата — реалните на Yahoo
r = overnight.company_row({"ticker": "AVGO"}, {"eps": "$1.61", "eps_forecast": "$3.45"}, qs, None, [], "2026-12-09")
assert r["lines"][0] == "EPS $3.91 срещу $3.83 очаквана (Yahoo); Nasdaq — $1.61, предварително" and r["eps"]["source"] == "Yahoo" and E["sec_8k"]["AVGO"]["non_gaap"] == 3.91
n = E["nasdaq_later"]["AVGO"]                                                                                 # РЕАЛНО: Nasdaq след обновяването — със сметната изненада
r = overnight.company_row({"ticker": "AVGO"}, n, qs, None, [], "2026-12-09")
assert r["lines"][0] == "EPS $3.60 срещу $3.45 очаквана (Nasdaq)" and r["eps"]["surprise"] == 4.35
for t in ("AVGO", "DELL", "MRVL", "AVAV"):                                                                    # Yahoo = коригираното число от прессъобщението — 4 от 4
    assert E["yahoo"][t]["reported"] == E["sec_8k"][t]["non_gaap"], t
print("  ✓ с двойката на Yahoo: «EPS $3.91 срещу $3.83 очаквана (Yahoo); Nasdaq — $1.61, предварително»; Nasdaq със сметната изненада — както досега ($3.60, +4.35%)")

print("── 4. EP: AVAV +111% и CHWY +1.3% — еднаква основа (Yahoo; AVAV — и Nasdaq, и 8-K: коригиран $0.89) ──")
av = {**E["yahoo"]["AVAV"], "surprise_pct": round(E["yahoo"]["AVAV"]["surprise_pct"], 1), "source": "Yahoo"}
assert qm_ep.earnings_line(av) == "отчет: EPS $0.89 срещу очаквани $0.42 (изненада +111.4%)" and E["nasdaq_later"]["AVAV"]["eps"] == "$0.89"
ch = {**E["yahoo"]["CHWY"], "surprise_pct": round(E["yahoo"]["CHWY"]["surprise_pct"], 1), "source": "Yahoo"}
assert qm_ep.earnings_line(ch) == "отчет: EPS $0.39 срещу очаквани $0.39 (изненада +1.3%)"
pre = {"date": "2026-12-10", "reported": 1.61, "estimate": 3.45, "surprise_pct": None, "source": "Nasdaq"}      # РЕАЛНО: числата на AVGO в 07:30
assert qm_ep.earnings_line(pre) == f"отчет: EPS $1.61 срещу очаквани $3.45 — {qm_ep.EPS_UNCONFIRMED} (Nasdaq)"
f = qm_ep.code_facts({"eps": pre})["eps_from_code"]
assert f["surprise_pct"] is None and f["basis"] == qm_ep.EPS_UNCONFIRMED
assert qm_ep.code_facts({"eps": {**dks}})["eps_from_code"] == {"reported": 1.94, "estimate": 1.38, "surprise_pct": 40.6}      # Nasdaq със сметната изненада — без промяна
print("  ✓ AVAV «(изненада +111.4%)», CHWY «(+1.3%)» — остават; Nasdaq без изненада — бележката и към модела (code_facts)")
print("\n✅ test_eps_basis: всичко мина")

"""
02.01.2027 (news-0201 б), т. 37 / 2 / 30 / 3 / 1 / 23 / 22 / 21): етикет само за ДЕЙСТВИЕ на назованата компания; оценка, прогноза, колонка, класация → без етикет и вън.

РЕАЛНО: tests/fixtures/biotech_labels_news0201_2026-12-31.json.gz — заглавията на биотеха и роботиката от сутрешните брифове 28–31.12.2026 (събитията с етикета им,
        видимите списъци и отхвърлените; бележката е във файла) и капитализациите на FFR / AGLT от кошницата на роботиката (брифът от 29.12).
СИНТЕТИЧНО (означено): „Provides Update … Met Primary Endpoint“ (актуализация с резултат — остава), часовете / издателите на редовете в judge, ходът на FFR в т. 21.
Пускане: python test_biotech_labels_0201.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — без мрежа и без тайни и при „python test_x.py“
import gzip, json, pathlib, re, sys, tempfile
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
_tmp = tempfile.TemporaryDirectory(prefix="mb_bl_")
config.DATA_DIR = config.DOCS_DIR = pathlib.Path(_tmp.name)
from src import biotech, news_quality as nq, robotics

FX = json.loads(gzip.decompress((ROOT / "tests" / "fixtures" / "biotech_labels_news0201_2026-12-31.json.gz").read_bytes()))
DAYS = FX["days"]
ALL = {x["headline"]: (d, k) for d, v in DAYS.items() for k in ("bio_events", "bio_list", "bio_rejected", "rob_list", "rob_rejected") for x in v[k]}
OLD = {x["headline"]: x.get("label") for v in DAYS.values() for x in v["bio_events"]}      # етикетът в самия бриф


def real(part: str) -> str:
    """Цялото реално заглавие по част от него (и проверка, че е във fixture-а)."""
    hits = [h for h in ALL if part in h]
    assert hits, f"няма реално заглавие с „{part}“"
    return hits[0]


def lab(part: str):
    return (biotech.classify(real(part)) or {}).get("label")


def row(h, pub="2026-12-30T10:00Z", src="Dealroom", also=()):
    return {"headline": h, "source": src, "published": pub, "link": "", "also": [{"headline": a, "source": s, "published": pub} for a, s in also]}


def judge(rows, **kw):
    return nq.judge(rows, today="2026-12-31", on_topic=lambda h: True, matchers=kw.pop("matchers", []), event_fn=biotech.classify, skip_fn=biotech.news_skip, **kw)


print("── 1. т. 37 / 2 / 30: грешните етикети от брифовете 28–31.12 (РЕАЛНИ заглавия; старият етикет — от брифа) ──")
cases = [
    ("Vera Therapeutics wins priority review", "Одобрение", "FDA прие заявлението за преглед"),                 # т. 2: приоритетен преглед ≠ одобрение
    ("Ionis withdraws from Wainua pact", "Придобиване / лиценз", "Прекратена сделка / партньорство"),          # т. 2
    ("AbbVie-Raynovent Obesity Drug Deal Cools Takeover Talk", "Придобиване / лиценз", None),                  # т. 2: сделката е AbbVie–Raynovent, не VKTX
    ("Immix Eyes AL Amyloidosis BLA", "Заявление до FDA", None),                                              # т. 30: намерение
    ("Could Be 49% Below Fair Value", "Фаза 3", None),                                                         # т. 37: оценка (Simply Wall St)
    ("Feuerstein Says 2027 Hinges on Moderna", "Изпитване", None),                                            # т. 37: колонка
    ("Savara Provides U.K. Regulatory Update", "Заявление до FDA", None),                                     # т. 37: актуализация (Обединеното кралство), не заявление до FDA
    ("Modified Dutch Auction Tender Offer", "Придобиване / лиценз", None),                                    # т. 37: обратно изкупуване
    ("Prestige Biopharma seeks FDA approval", "Заявление до FDA", "Заявление до FDA"),                          # т. 36 — тикърът (а); етикетът е верен
]
for part, was, now in cases:
    h = real(part)
    assert OLD.get(h) == was, (part, OLD.get(h))
    assert lab(part) == now, (part, lab(part), now)
# верните остават: Viatris — FDA; Compass — FDA прие; Yuhan — лиценз
assert lab("FDA approves Viatris") == "Одобрение" and lab("Compass Pathways wins FDA priority review") == "FDA прие заявлението за преглед"
assert lab("Yuhan Licenses Three More") == "Придобиване / лиценз"
# одобрение от борса — не е решение за лекарство; „Completes Merger … Receives Nasdaq Initial Listing Approval“ — сливането
assert lab("ST Nuotai Wins Shanghai Stock Exchange Approval") is None and lab("Eos SENOLYTIX Completes Merger") == "Придобиване / лиценз"
print("  ✓ Vera → преглед · Ionis → прекратена · VKTX / Immix / REGN / Feuerstein / Savara / Seer / ST Nuotai → без етикет · Eos → сливане")

print("── 2. актуализация с решение или резултат — остава (СИНТЕТИЧНИ заглавия) ──")
assert biotech.classify("Acme Bio Provides Regulatory Update: FDA Issues Complete Response Letter")["kind"] == "crl"
assert biotech.classify("Acme Bio Provides Update on Phase 3 Trial: Met Primary Endpoint")["kind"] == "phase3"
assert biotech.classify("Acme Bio Provides Update on BLA Submission") is None
print("  ✓ „Provides Update … CRL / Phase 3 met“ — остава; „Provides Update on BLA Submission“ — без етикет")

print("── 3. т. 3 / 37 / 30: класации, оценки, колонки, описание на компания — вън и от новините (РЕАЛНИ заглавия) ──")
for part in ("UBS names 13 small- and mid-cap biotech stocks", "Best Biotech Stocks to Buy", "Jefferies Unveils 2027 Biotech Top Picks", "Top Bank Names 2 Biotech Stocks",
             "DRUG: R&D expansion", "Carlson Names Amazon His Top Robot Pick", "18 Stocks Without Betting", "China's Biotech Licensing Deals Near $190 Billion"):
    assert re.search(config.NEWS_OPINION_RE, real(part), re.I), part
for part in ("Salubris inks $825M", "AbbVie licenses long-acting GLP-1/GIP", "Tiger Robot raises $150M", "Enzomenib meets primary endpoint", "Incyte (INCY) Secures Japan"):
    assert not re.search(config.NEWS_OPINION_RE, real(part), re.I), part
print("  ✓ 8 класации / оценки / колонки — вън; Salubris, AbbVie–Raynovent, Tiger Robot, Enzomenib, Incyte — не са мнение")

print("── 4. т. 30: сумата без назована компания не е голяма новина — държава / отрасъл не е компания (РЕАЛНИ заглавия; издателят / часът — СИНТЕТИЧНИ) ──")
q = judge([row(real("China nets over half of global drug-licensing value")), row(real("Drugmakers agree record $162bn")), row(real("Salubris inks $825M"))])
kept = {x["headline"] for x in q["list"]}
assert real("Salubris inks $825M") in kept, q
assert real("China nets over half of global drug-licensing value") not in kept and real("Drugmakers agree record $162bn") not in kept, kept
# роботиката — финансиранията с назована компания остават големи (Robbyant, Tiger Robot — 30–31.12)
q = nq.judge([row(real("Tiger Robot raises $150M")), row(real("Robbyant raises about $900 million"))], today="2026-12-31", on_topic=lambda h: True, matchers=[])
assert {x["headline"] for x in q["list"]} == {real("Tiger Robot raises $150M"), real("Robbyant raises about $900 million")}, q["rejected"]
assert all(x.get("big", "").startswith("финансиране") for x in q["list"])
print("  ✓ „China nets … $162B“, „Drugmakers agree … $162bn“ — вън; Salubris $825M, Tiger Robot $150M, Robbyant $900M — остават")

print("── 5. т. 37 / 3 в judge: класацията, изкупуването, актуализацията — в одита с причината (РЕАЛНИ заглавия) ──")
q = judge([row(real("UBS names 13 small- and mid-cap biotech stocks"), also=[("UBS names 13 biotech stocks as top picks", "TipRanks"), ("UBS picks 13", "Investing.com")]),
           row(real("Modified Dutch Auction Tender Offer")), row(real("Savara Provides U.K. Regulatory Update"))])
why = {x["headline"]: x["why"] for x in q["rejected"]}
assert not q["list"], q["list"]
assert why[real("UBS names 13 small- and mid-cap biotech stocks")].startswith("оценка, прогноза, класация")
assert why[real("Modified Dutch Auction Tender Offer")].startswith("обратно изкупуване")
assert why[real("Savara Provides U.K. Regulatory Update")].startswith("актуализация")
print("  ✓ UBS (3 издателя) — вън; Seer — изкупуване; Savara — актуализация")

print("── 6. т. 1: решаващо изпитване без номер на фаза → като фаза 3, „Решаващо изпитване“ (РЕАЛНО заглавие, Moderna 24.12) ──")
h = real("Pivotal Study of mRNA-3927")
assert OLD.get(h) == "Изпитване"
c = biotech.classify(h)
assert c["kind"] == "phase3" and c["label"] == "Решаващо изпитване" and c["text"] == "Решаващо изпитване — успех", c
assert biotech.result_text("phase3", None, pivotal=True) == "резултат от решаващо изпитване"
print("  ✓ Moderna mRNA-3927 — „Решаващо изпитване — успех“ (беше „Изпитване“)")

print("── 7. т. 23: одобрение извън FDA — държавата в етикета; решенията извън САЩ / ЕС / Япония — по-ниско на главната (РЕАЛНИ заглавия) ──")
assert OLD.get(real("Incyte (INCY) Secures Japan Approval")) == "Одобрение" and lab("Incyte (INCY) Secures Japan Approval") == "Одобрение (Япония)"
assert lab("Dong-A ST wins approval") == "Одобрение (Корея)" and lab("Wins Saudi Approval for Anthrax") == "Одобрение (Саудитска Арабия)"
assert lab("FDA approves Viatris") == "Одобрение"                                     # FDA — без държава
ev_jp = {"kind": "approval", "headline": real("Incyte (INCY) Secures Japan Approval"), "ticker": "INCY", "publishers": ["Investing.com"]}
nw_il = {"headline": real("Alpha Tau Receives Marketing Approval"), "big": "решение на регулатор", "n_pub": 1, "us": True}
nw_sa = {"headline": real("Juventas CAR T-Cell Leukemia Therapy Garners Approval in Saudi Arabia"), "big": "решение на регулатор", "n_pub": 1, "us": False}
assert biotech.main_rank(ev_jp, True) < biotech.main_rank(nw_il, False) and biotech.main_rank(ev_jp, True) < biotech.main_rank(nw_sa, False)
print("  ✓ Incyte → „Одобрение (Япония)“, Dong-A → (Корея), Saudi → (Саудитска Арабия); Incyte — над Alpha Tau (Израел) и Juventas (Саудитска Арабия)")

print("── 8. т. 22: медицински изделия — вън, и извън кошницата (РЕАЛНИ заглавия) ──")
for part in ("CGuard® Carotid Stent", "Evolysse® Sculpt Injectable Hyaluronic Acid Gel", "510(k) Submission for VectorMist"):
    assert (biotech.dx_otc(real(part)) or "").startswith("медицинско изделие"), part
assert biotech.dx_otc(real("Lumexa Imaging Marks Record Year of De Novo Openings")) is None          # „De Novo“ — само пътят на FDA
assert biotech.news_skip(real("CGuard® Carotid Stent")) and not biotech.news_skip(real("Salubris inks $825M"))
print("  ✓ стент, филър, катетър 510(k) — вън; „De Novo Openings“ (клиники) — не е изделие")

print("── 9. т. 21: под $1 / $100 млн — и новините в роботиката само в одита (РЕАЛНИ капитализации: FFR $18 млн, $0.65; AGLT $3.5 млрд; ходът — СИНТЕТИЧЕН) ──")
caps = FX["rob_caps_2026-12-29"]
assert robotics.size_cut(["FFR"], caps).get("FFR") and not robotics.size_cut(["AGLT"], caps)
m = [("FFR", re.compile(r"\bFF EAI Robotics\b")), ("AGLT", re.compile(r"\bAgility Robotics\b"))]
q = nq.judge([row(real("FF EAI Robotics Starts Pilot Production"), src="StockTitan")], today="2026-12-29", on_topic=lambda h: True, matchers=m,
             moves={"FFR": {"pct": 48.3, "date": "2026-12-28"}}, size_fn=lambda t: robotics.size_cut([t], caps).get(t))
assert not q["list"] and q["rejected"][0]["why"].startswith("под прага за размер"), q
print("  ✓ FF EAI Robotics (FFR +48.3%) — под прага → в одита")
print("\nOK")

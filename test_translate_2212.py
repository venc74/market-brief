"""
22.12.2026 (пакет 22.12, Г7): проверката на превода — числата с думи, „hecklers“, фалшивите тревоги от „PM“ и „No. 2“.

РЕАЛНО (дословно от брифовете): „Gold hits near three-week low …“ → „… тригодишен минимум …“ (22.12, приет); „Vance calls out hecklers …“ → „… срещу хекъри …“
(21.12, приет); приетите преводи с „число + мярка“ (шестгодишно дъно, петмесечен връх, 10-седмичен, двегодишен); пропуснатите заглавия „Israeli PM Eisenkot …“
(21.12, „липсва: PM“) и „Ether reclaims No. 2 spot …“ (21.12, „липсва: 2, November“).
СИНТЕТИЧНО (означено): преводите на двете пропуснати заглавия (моделът ги е дал, но пропуснатият превод не се пази).
Без мрежа, без data/. Пускане: python test_translate_2212.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, pathlib
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
from src import translate as tr

KNOWN = ({"PM", "USDT", "ACN"}, set(tr.KNOWN_NAMES) | {"US", "UN"})
P = lambda o, b: tr.problems(o, b, known=KNOWN)

print("── 1. РЕАЛНО: числата с думи ──")
o, b = "Gold hits near three-week low as US rate hike bets weigh - Reuters", "Златото достига близо тригодишен минимум под натиска на очакванията за повишаване на лихвите в САЩ"
assert tr.number_word_problems(o, b) == ["three-week"] and "three-week" in P(o, b)
assert tr.number_word_problems(o, b.replace("тригодишен", "триседмичен")) == []
for o, b in (("Indonesian stocks slide to six-year low as MSCI warning weighs - Reuters", "Индонезийските акции се плъзгат до шестгодишно дъно под натиска на предупреждението на MSCI"),
             ("Brent crude holds near five-month high on Middle East tension - Reuters", "Brent crude се задържа близо до петмесечен връх заради напрежението на Близкия изток"),
             ("China's stock market sinks into bear territory as CSI 300 extends 10-week rout", "Китайският фондов пазар влиза в мечи територия, тъй като CSI 300 удължава 10-седмичния спад"),
             ("Australian inflation heats up in October, core hits two-year high - Reuters", "Инфлацията в Австралия се ускорява през октомври, базовата достига двегодишен връх"),
             ("Dollar at one-year high; pressure ahead from central bank rate moves - Reuters", "Доларът на едногодишен връх; предстои натиск от движенията на лихвените проценти")):
    assert tr.number_word_problems(o, b) == [], (o, b)
print("  ✓ „three-week“ → „тригодишен“ — отхвърлен; шестгодишно / петмесечен / 10-седмичния / двегодишен / едногодишен — приети")

print("── 2. РЕАЛНО: „hecklers“ ≠ „хекъри“ ──")
o, b = "Vance calls out hecklers at key conservative event - Reuters", "Vance се изправя срещу хекъри на ключово консервативно събитие"
p = P(o, b)
assert "термин „hecklers“" in p and "„хакери“ без „hack…“ в оригинала" in p, p
assert tr.false_friend_problems("Crypto hackers shatter theft records with $9.6B haul in 2026: CertiK", "Крипто хакери разбиват рекордите за кражби с плячка от 9,6 млрд долара през 2026 г.") == []
assert "термин „hecklers“" not in P(o, "Vance се изправя срещу освиркващите го на ключово консервативно събитие")
print("  ✓ „хекъри“ — отхвърлен (речникът и обратната проверка); „Crypto hackers“ → „хакери“ — приет")

print("── 3. фалшивите тревоги (РЕАЛНИ заглавия, СИНТЕТИЧЕН превод) ──")
o, b = "Israeli PM Eisenkot prepares to meet with US President Trump", "Израелският премиер Айзенкот се готви за среща с президента на САЩ Тръмп"
assert "PM" not in P(o, b), P(o, b)
assert "PM" in P("Philip Morris (PM) raises dividend", "Компанията вдига дивидента")
o, b = "Ether reclaims No. 2 spot from USDT as Bitcoin slips below $45K", "Етер си връща второто място от USDT, докато Bitcoin пада под $45K"
assert tr.when_problems(o, b) == [] and "2" not in P(o, b), (tr.when_problems(o, b), P(o, b))
assert "2" in P(o, b.replace("второто", "първото")), "грешна редна дума — пак се хваща"
assert tr.when_problems("Invesco QQQ Is Set to Add Anthropic on Dec. 21.", "Invesco QQQ ще добави Anthropic на 21 януари.") == ["December → януари"]
assert tr.ordinal_ok("EU adopts 22nd Russia sanctions package", 22, "22-ри пакет") is False      # над 10 — цифрата си е в превода
print("  ✓ „PM“ → „премиерът“ — приет (Philip Morris без име — пак се иска); „No. 2“ → „второто“ — приет, без „November“; „Dec. 21“ — пак се сверява")
print("OK")

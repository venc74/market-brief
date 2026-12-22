"""
20.11.2026 (пакет 20.11, т. 1): преводът на заглавията — AI САМО превежда (без коментар), кодът проверява. Всяко число, тикър и собствено име от оригинала трябва да е в превода:
числата — по стойност (900,000 = 900 000 = 900000; 1.8 = 1,8), с мащаба (billion → млрд, trillion → трлн, million → млн); тикърите и имената на хора, компании и организации — на
латиница, както са в оригинала (промптът го иска); държави, градове, институции — на латиница или с българското име от _PLACES. Липсва нещо → само оригиналът с бележка
„преводът е пропуснат — несъответствие (липсва: …)“. Мрежа само в translate(); останалото — чисти функции.
"""
from __future__ import annotations

import json
import re

import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
import config

SYSTEM = ("Ти си преводач на финансови заглавия от английски на български. Превеждаш дословно и кратко, без коментар, без обяснения и без добавки. "
          "Връщаш САМО валиден JSON.")
RULES = ("Преведи всяко заглавие на български. Правила: (1) всички числа — със същата стойност (може с българско форматиране: 900 000, 1,8); мащабът — млн / млрд / трлн; "
         "(2) имената на хора, компании, продукти, организации и тикърите — на латиница, точно както са в оригинала (Trump, Xi, Nvidia, Anthropic, ANT, Fed, OPEC); "
         "(3) държави и градове — на български (China → Китай, US → САЩ); (4) без коментар, без оценка, без добавени факти; само преводът; "
         "(5) кавичките в превода — само българските „ и “, никога \" (ASCII кавичката чупи JSON-а); "      # 04.12.2026 (Б3)
         "(6) условностите остават: temporarily → временно, partially → частично, reportedly / sources say → според източници, may / could / might → може, "
         "plans to → планира, considers / weighs / mulls → обмисля, talks → преговори, denies → отрича; "      # 10.12.2026 (пакет 10.12, А6)
         "(7) термините: " + "; ".join(g[2] for g in config.TRANSLATE_GLOSSARY) + ". "                         # 17.12.2026 (пакет 17.12, Г7)
         'Върни JSON: {"bg": ["превод на заглавие 0", "превод на заглавие 1", ...]} — в същия ред и същия брой.')

_SUFFIX = re.compile(r"\s+-\s+(?:Reuters|AP News|AP|CNBC|Financial Times|FT|Bloomberg)\s*$")
# 20.11.2026 (прегледът на страницата): числото — цяло, с мащаба след него ($6.3B, $81bn, $77.5M); до тази поправка „$6.3B“ се четеше като 6 (regex-ът се връщаше назад до
# „6“), а „$81bn“ — изобщо не: в историята на брифовете 64 от 1366 заглавия (Binance $6.3B, FT „$Xbn“) — верен превод „$6,3 млрд“ щеше да е отхвърлен. Суфиксът брои само след
# валута ($ € £): „3M“ (компанията) и „40M barrels“ (единственият такъв случай в историята) — без проверка на числото.
_SUFFIXES = {"M": "million", "mn": "million", "B": "billion", "bn": "billion", "T": "trillion", "tn": "trillion"}
_NUM_EN = re.compile(r"(?<![\w.])(\d+(?:,\d{3})*(?:\.\d+)?)(M|B|T|bn|mn|tn)?(?![\w]|[.,]\d)")
_NUM_BG = re.compile(r"(?<![\w.,])(\d{1,3}(?:[  ]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?)(M|B|T|bn|mn|tn)?(?![\w]|[.,]\d)")
_SCALE = [(re.compile(r"\b(?:billion|bn)\b", re.I), re.compile(r"млрд|милиард", re.I), "billion"),
          (re.compile(r"\b(?:trillion|tn)\b", re.I), re.compile(r"трлн|трилион", re.I), "trillion"),
          (re.compile(r"\b(?:million|mln)\b", re.I), re.compile(r"млн|милион", re.I), "million")]
# собствени имена, които в превода може да са на български (държави, градове, институции, групи); стойността — regex за българската форма
_PLACES = {
    "US": r"САЩ|американ|Америк|щат", "U.S": r"САЩ|американ|Америк|щат", "USA": r"САЩ", "AMERICA": r"Америк|САЩ", "AMERICAN": r"американ|САЩ", "AMERICANS": r"американ",
    "UK": r"Великобритани|Обединеното кралство|британ", "BRITAIN": r"Великобритани|Британи|британ", "BRITISH": r"британ|Великобритани", "EU": r"ЕС|Европейския съюз|Европейск",
    "CHINA": r"Кита|китайск", "CHINESE": r"китайск|Кита", "RUSSIA": r"Руси|руск", "RUSSIAN": r"руск|Руси", "UKRAINE": r"Украйн|украинск", "IRAN": r"Иран|ирански", "ISRAEL": r"Израел",
    "JAPAN": r"Япони|японск", "JAPANESE": r"японск|Япони", "INDIA": r"Инди|индийск", "EUROPE": r"Европ|европейск", "EUROPEAN": r"европейск|Европ", "GERMANY": r"Германи|германск",
    "GERMAN": r"германск|Германи", "FRANCE": r"Франци|френск", "FRENCH": r"френск|Франци", "ITALY": r"Итали|италианск", "SPAIN": r"Испани|испанск", "CANADA": r"Канад|канадск",
    "MEXICO": r"Мексик|мексиканск", "BRAZIL": r"Бразили|бразилск", "TAIWAN": r"Тайван", "KOREA": r"Коре|корейск", "SOUTH": r"Южн|юг", "NORTH": r"Северн|север",
    "ASIA": r"Ази|азиатск", "ASIAN": r"азиатск|Ази", "ASIA-PACIFIC": r"Азиатско-тихоокеанск|АТР|Ази", "AFRICA": r"Африк", "SAUDI": r"Саудит|саудитск", "ARABIA": r"Араби",
    "GULF": r"Залив", "MIDDLE": r"Близкия|Близкия изток|Близък", "EAST": r"изток|Изток|източн", "WEST": r"запад|Запад|западн", "RED": r"Червено", "SEA": r"море",
    "HORMUZ": r"Хормуз|Ормуз", "CALIFORNIA": r"Калифорни", "TEXAS": r"Тексас", "NEW": r"Ню|нов", "YORK": r"Йорк", "WASHINGTON": r"Вашингтон", "BEIJING": r"Пекин",
    "MOSCOW": r"Москв", "LONDON": r"Лондон", "TOKYO": r"Токио", "PARIS": r"Париж", "BERLIN": r"Берлин", "RIYADH": r"Рияд", "KUWAIT": r"Кувейт", "YEMEN": r"Йемен",
    "WALL": r"Уолстрийт|Уол Стрийт|Wall", "STREET": r"Уолстрийт|Стрийт|Street", "SENATE": r"Сенат", "HOUSE": r"Камара|Конгрес|Бели(?:я|ят) дом", "CONGRESS": r"Конгрес",
    "WHITE": r"Белия", "TREASURY": r"Министерство на финансите|финанс|Treasury|ДЦК", "PENTAGON": r"Пентагон", "KREMLIN": r"Кремъл", "HOUTHI": r"хусит", "HOUTHIS": r"хусит",
    "DEMOCRATS": r"демократ", "DEMOCRAT": r"демократ", "DEMOCRATIC": r"демократ", "REPUBLICANS": r"републикан", "REPUBLICAN": r"републикан", "SUPREME": r"Върховн",
    "COURT": r"съд", "APEC": r"APEC|АТИС", "NATO": r"НАТО|NATO", "UN": r"ООН|UN", "IMF": r"МВФ|IMF", "ECB": r"ЕЦБ|ECB",
    "MONDAY": r"понеделник", "TUESDAY": r"вторник", "WEDNESDAY": r"сряда", "THURSDAY": r"четвъртък", "FRIDAY": r"петък", "SATURDAY": r"събота", "SUNDAY": r"неделя",
    "JANUARY": r"януари", "FEBRUARY": r"февруари", "MARCH": r"март", "APRIL": r"април", "MAY": r"май", "JUNE": r"юни", "JULY": r"юли", "AUGUST": r"август",
    "SEPTEMBER": r"септември", "OCTOBER": r"октомври", "NOVEMBER": r"ноември", "DECEMBER": r"декември", "EXCLUSIVE": r"ЕКСКЛУЗИВНО|Ексклузивно|EXCLUSIVE|ексклузив",
    "BREAKINGVIEWS": r"Breakingviews", "INSTANT": r"Instant|Мигновен|Бърз", "VIEW": r"View|поглед|коментар", "TRADING": r"Trading|Търгов", "DAY": r"Day|ден", "LIVE": r"на живо|Live",
    "UPDATES": r"актуализ|Updates|новини", "TAKEAWAYS": r"извод|изводи|Takeaways|акцент", "ATTORNEY": r"прокурор|Attorney", "GENERAL": r"главн|General",
    # 23.11.2026 (пакет 23.11, т. 7): преведените имена на места — 23.11 „Hong Kong pushes to bring crypto custodians …“ → „Хонконг …“ беше отхвърлен („липсва: KONG“).
    # Списъкът — географските имена в 1378-те заглавия от историята на брифовете, които ги нямаше тук (по честота: Strait 33, Mideast 13, Iranian 13, Hong Kong 9, Korean 7, …)
    "HONG": r"Хонконг|Хонг", "KONG": r"Хонконг|Конг", "STRAIT": r"проток|Strait", "MIDEAST": r"Близкия изток|Близкия Изток|Близкоизточ", "IRANIAN": r"иранск|Иран",
    "KOREAN": r"корейск|Коре", "VENEZUELA": r"Венецуел", "VENEZUELAN": r"венецуелск|Венецуел", "QATAR": r"Катар", "QATARI": r"катарск|Катар", "TEHRAN": r"Техеран",
    "SINGAPORE": r"Сингапур", "OMAN": r"Оман", "INDONESIA": r"Индонези", "INDONESIAN": r"индонезийск|Индонези", "BAHRAIN": r"Бахрейн", "MYANMAR": r"Мианмар", "IRAQ": r"Ирак",
    "IRAQI": r"иракск|Ирак", "SEOUL": r"Сеул", "CARACAS": r"Каракас", "ARCTIC": r"Арктик|арктическ", "ENGLAND": r"Англи", "RWANDA": r"Руанд", "GREENLAND": r"Гренланд",
    "CANADIAN": r"канадск|Канад", "ALASKA": r"Аляск", "BRAZILIAN": r"бразилск|Бразили", "ARABIAN": r"арабск|Араби", "ARAB": r"арабск|Араб", "KHARG": r"Харг", "QESHM": r"Кешм",
    "ISLAND": r"остров", "THAILAND": r"Тайланд", "VIETNAM": r"Виетнам", "POLAND": r"Полш", "FINLAND": r"Финланди", "PORTUGAL": r"Португали", "GEORGIA": r"Джорджи|Грузи",
    "TURKEY": r"Турци", "TURKISH": r"турск|Турци", "BANGLADESH": r"Бангладеш", "AUSTRALIA": r"Австрали", "AUSTRALIAN": r"австралийск|Австрали", "AFRICA": r"Африк",
    "AFRICAN": r"африканск|Африк", "SPANISH": r"испанск|Испани", "ITALIAN": r"италиански|Итали", "SWISS": r"швейцарск|Швейцари", "SWITZERLAND": r"Швейцари",
    "DUTCH": r"нидерландск|холандск|Нидерланд|Холанди", "NETHERLANDS": r"Нидерланд|Холанди", "ISRAELI": r"израелск|Израел", "PALESTINIAN": r"палестинск|Палестин",
    "GAZA": r"Газа", "LEBANON": r"Ливан", "SYRIA": r"Сири", "EGYPT": r"Египет", "NIGERIA": r"Нигери", "PAKISTAN": r"Пакистан", "PHILIPPINES": r"Филипин", "MALAYSIA": r"Малайзи",
    "ARGENTINA": r"Аржентин", "CHILE": r"Чили", "PERU": r"Перу", "COLOMBIA": r"Колумби", "CUBA": r"Куба", "PANAMA": r"Панам", "UAE": r"ОАЕ|Емирства|UAE", "DUBAI": r"Дубай",
    "EMIRATES": r"Емирства|ОАЕ", "KYIV": r"Киев", "KIEV": r"Киев", "MUMBAI": r"Мумбай", "DELHI": r"Делхи", "SHANGHAI": r"Шанха", "SHENZHEN": r"Шънджън|Шенжен|Шенджън",
    "HONG-KONG": r"Хонконг", "TAIWANESE": r"тайвански|Тайван", "INDIAN": r"индийск|Инди", "MEXICAN": r"мексиканск|Мексик", "UKRAINIAN": r"украинск|Украйн",
    "BRUSSELS": r"Брюксел", "FRANKFURT": r"Франкфурт", "ZURICH": r"Цюрих", "GENEVA": r"Женев", "VIENNA": r"Виена", "ROME": r"Рим", "MADRID": r"Мадрид", "MILAN": r"Милано",
    "SYDNEY": r"Сидни", "TORONTO": r"Торонто", "OTTAWA": r"Отава", "ISTANBUL": r"Истанбул", "ANKARA": r"Анкара", "JERUSALEM": r"Йерусалим", "DAVOS": r"Давос",
    "FLORIDA": r"Флорид", "OHIO": r"Охайо", "ILLINOIS": r"Илинойс", "WISCONSIN": r"Уисконсин", "MICHIGAN": r"Мичиган", "PENNSYLVANIA": r"Пенсилвани", "ARIZONA": r"Аризон",
    "NEVADA": r"Невада", "VIRGINIA": r"Вирджини", "CAROLINA": r"Каролин", "DELAWARE": r"Делауеър|Делауер", "MASSACHUSETTS": r"Масачузетс", "IOWA": r"Айова",
    "DETROIT": r"Детройт", "CHINA'S": r"Кита|китайск", "EASTERN": r"източн|Изток", "WESTERN": r"западн|Запад", "PROVINCE": r"провинци", "EUROPEANS": r"европейци|Европ",
}
# 23.11.2026 (т. 7): съставно име с тире („U.S.-Iran“ 20 пъти, „Saudi-led“, „US-backed“) — всяка част е в превода (или е място от _PLACES); тези наставки не са имена
_HYPHEN_SUFFIX = {"LED", "BACKED", "LINKED", "DRIVEN", "RELATED", "HOSTED", "BLACKLISTED", "STYLE", "BASED", "OWNED", "BOUND", "WIDE"}


# 27.11.2026 (уикенд пакет, т. 11): известните собствени имена — най-честите в 1798-те заглавия от историята на брифовете (хора, институции, компании извън универса); имената на
# компаниите от универса и местата (_PLACES без общите думи) се добавят в known_names()
KNOWN_NAMES = {
    "TRUMP", "XI", "PUTIN", "WARSH", "BESSENT", "POWELL", "LAGARDE", "HUANG", "JENSEN", "MUSK", "LUTNICK", "VANCE", "RUBIO", "HEGSETH", "ZELENSKYY", "ZELENSKIY", "TAKAICHI", "MERZ",
    "CARNEY", "DIMON", "KASHKARI", "WALLER", "GOOLSBEE", "MUSALEM", "GREER", "HAMMACK", "MODI", "NETANYAHU", "KHAMENEI", "MACRON", "STARMER", "MILEI", "LULA", "ERDOGAN",
    "FED", "SEC", "CFTC", "FTC", "FCC", "DOJ", "FBI", "BOJ", "BOE", "ECB", "IMF", "OPEC", "NATO", "IRGC", "HEZBOLLAH", "HAMAS", "NYSE", "NASDAQ", "CME", "BIS",
    "NVIDIA", "ANTHROPIC", "OPENAI", "SPACEX", "BINANCE", "SAMSUNG", "HYNIX", "TSMC", "SOFTBANK", "ARAMCO", "HUAWEI", "ALIBABA", "BAIDU", "TENCENT", "BYTEDANCE", "TIKTOK",
    "KRAKEN", "COINBASE", "CIRCLE", "TETHER", "BITCOIN", "ETHEREUM", "SOLANA", "XRP", "BRENT", "WTI", "KOSPI", "NIKKEI", "UBS", "DEUTSCHE", "BARCLAYS", "HSBC", "KALSHI",
    "POLYMARKET", "OKX", "BLACKROCK", "GOLDMAN", "JPMORGAN", "CITI", "CITIGROUP", "MICROSOFT", "GOOGLE", "ALPHABET", "AMAZON", "APPLE", "META", "TESLA", "INTEL", "AMD", "MICRON",
    "BROADCOM", "ORACLE", "PALANTIR", "COREWEAVE", "NETFLIX", "DISNEY", "BOEING", "WALMART", "QUALCOMM", "INTUIT", "NIKE", "FORD",
}
# думи в _PLACES, които не са място / институция (служебни думи на източниците, общи прилагателни) — не са задължителни в новата проверка
_PLACES_GENERIC = {"NEW", "SOUTH", "NORTH", "EAST", "WEST", "MIDDLE", "RED", "SEA", "DAY", "LIVE", "VIEW", "TRADING", "UPDATES", "TAKEAWAYS", "ATTORNEY", "GENERAL", "EXCLUSIVE",
                   "BREAKINGVIEWS", "INSTANT", "WALL", "STREET", "WHITE", "COURT", "SUPREME", "DEMOCRATS", "DEMOCRAT", "DEMOCRATIC", "REPUBLICANS", "REPUBLICAN", "EASTERN",
                   "WESTERN", "PROVINCE", "ISLAND", "STRAIT", "MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY", "SUNDAY", "JANUARY", "FEBRUARY", "MARCH",
                   "APRIL", "MAY", "JUNE", "JULY", "AUGUST", "SEPTEMBER", "OCTOBER", "NOVEMBER", "DECEMBER", "EUROPEANS"}
# дните от седмицата и месеците — английски → българските форми (и прилагателните: „ноемврийските“)
_WHEN = {"Monday": r"понеделник", "Tuesday": r"вторник", "Wednesday": r"сряда|среда", "Thursday": r"четвъртък", "Friday": r"петък", "Saturday": r"събот", "Sunday": r"недел",
         "January": r"януар", "February": r"февруар", "March": r"март", "April": r"април", "May": r"май|майск", "June": r"юни|юнск", "July": r"юли|юлск",
         "August": r"август", "September": r"септемвр", "October": r"октомвр", "November": r"ноемвр", "December": r"декемвр"}
# „May“ / „March“ — само в контекст на дата (число след тях или предлог преди тях): „Fed may hike“, „You May Not Know“ не са месец
_WHEN_CTX = re.compile(r"\b(?:in|on|since|by|until|from|early|late|mid)\s+(May|March)\b|\b(May|March)(?=\s+\d)", re.I)


def when_problems(orig: str, bg: str) -> list[str]:
    """
    27.11.2026 (уикенд пакет, т. 11): дните от седмицата и месеците трябва да съвпадат — всяко от оригинала е в превода (и като прилагателно), и в превода няма ден / месец, който
    го няма в оригинала. Реално 27.11: „50 ETFs Add to Accenture (ACN) Holdings on Tuesday“ → „… в събота“ (приет до 27.11). → ["Tuesday → събота"] / ["Tuesday"] / []. Чиста функция.
    """
    o, b = _SUFFIX.sub("", orig or ""), bg or ""
    found = []
    for en in _WHEN:
        if en in ("May", "March"):
            if any((m.group(1) or m.group(2)) == en for m in _WHEN_CTX.finditer(o)):              # само с главна (месецът), предлогът — без значение на регистъра
                found.append(en)
        elif re.search(rf"\b{en}s?\b", o) or re.search(rf"\b{en[:3]}{'t?' if en == 'September' else ''}\.(?=\s*\d)", o):   # 17.12.2026 (Г7): „Dec. 21“, „Sept. 30“; 22.12.2026 (Г7): до 22.12 „Nov?\.“ хващаше и „No. 2“
            found.append(en)
    miss = [en for en in found if not re.search(_WHEN[en], b, re.I)]
    extra = [rx for en, rx in _WHEN.items() if en not in found and re.search(rf"(?<![а-яА-Я])(?:{rx})", b, re.I) and not (en == "May" and re.search(r"(?<![а-яА-Я])май(?![а-яА-Я])", b) is None)]
    extra_words = [re.search(rf"(?<![а-яА-Я])(?:{rx})[а-яА-Я]*", b, re.I).group(0) for rx in extra]
    if miss and extra_words:
        return [f"{', '.join(miss)} → {', '.join(extra_words)}"]
    return miss + extra_words


_KNOWN_CACHE: dict = {}


# ──────────────────────────────────────────────────────────────────────────
# 04.12.2026 (пакет 30.11–04.12, Б3): транслитерацията на име е верен превод. 30.11 „Saudi Arabia intercepts missiles as Houthis claim attacks on Riyadh airport …“ →
# „… хутите … летището в Риад …“ беше отхвърлен („липсва: HOUTHIS, RIYADH“) — _PLACES знаеше само „хусит“ и „Рияд“. Вместо да се трупат варианти: името и всяка кирилска
# дума от превода се свеждат до една латинска форма (кирилицата — по Закона за транслитерацията; после еднакво и за двете: kh → h, th → t, dh → d, ph → f, ou → u, w → v, q → k,
# c → k, y → i, двойните букви — една) и името е в превода, ако дума от превода ЗАПОЧВА с формата на името (българските окончания: хут-ите, Риад-ския); английското „-s“ /
# „-es“ на името пада; след формата — само българско окончание (_BG_END: „рядко“ не е Riyadh). Само за имена от 4+ букви. Измерено (04.12) върху всичките 186 различни двойки
# „оригинал → превод“ от историята (новини 64, крипто 45, наблюдавани 77; 20.11–04.12): приема HOUTHIS и RIYADH на 30.11, нищо друго не се променя. Върху 34 410 разменени
# двойки (оригинал i с превод j): 12 нови приемания — всичките същото име в другия превод (Bitcoin → „биткойн“ ×10, Houthis / Riyadh → „хутите“ / „Риад“ ×2), друга дума — 0.
# ──────────────────────────────────────────────────────────────────────────
_CYR = {"а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ж": "zh", "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p",
        "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "h", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sht", "ъ": "a", "ь": "y", "ю": "yu", "я": "ya"}
_LAT_NORM = (("kh", "h"), ("th", "t"), ("dh", "d"), ("ph", "f"), ("ou", "u"), ("oo", "u"), ("ee", "i"), ("w", "v"), ("q", "k"), ("ck", "k"), ("c", "k"), ("y", "i"))


# българските окончания след името (в латинската форма): хут-ите, Риад-ския, саудит-ски, украин-ците; друго след формата — друга дума („рядко“ ≠ Riyadh)
_BG_END = re.compile(r"(?:|a|ia|i|e|o|u|t|ta|to|te|ite|ata|iata|ot|ut|ski|ska|sko|skia|skiat|skite|ian|iani|ianite|ets|tsi|tsite)")


def _lat_form(word: str) -> str:
    """Една латинска форма за сравнение (кирилица → латиница, после еднаквите замени и без двойните букви). Чиста функция."""
    w = "".join(_CYR.get(ch, ch) for ch in (word or "").lower())
    w = re.sub(r"[^a-z]", "", w)
    for a, b in _LAT_NORM:
        w = w.replace(a, b)
    return re.sub(r"(.)\1+", r"\1", w)


def translit_found(name: str, bg: str) -> bool:
    """Името (латиница) е в превода като транслитерация: дума от превода започва с формата на името (без английското -s / -es). Под 4 букви — не. Чиста функция."""
    f = _lat_form(name)
    stems = {f} | ({f[:-1]} if f.endswith("s") else set()) | ({f[:-2]} if f.endswith("es") else set())
    stems = {x for x in stems if len(x) >= 4}
    if not stems:
        return False
    words = {_lat_form(w) for w in re.findall(r"[А-Яа-яЁё]+", bg or "")}
    return any(w.startswith(x) and _BG_END.fullmatch(w[len(x):]) for w in words for x in stems)


def known_names(extra=None, extra_tickers=None) -> tuple[set, set]:
    """
    (тикърите от универса, известните имена): тикърите — data/universe.json; имената — KNOWN_NAMES + местата (_PLACES без общите думи) + extra (имената на нашите тикъри —
    приоритетът на новините, името на наблюдаваната компания). Първите думи от имената на всички 918 компании НЕ влизат: по седмицата 23–27.11 те дадоха 9 фалшиви тревоги
    (Companies, Bill, Digital, Financial, Performance, Industrial, Holdings …). Без файла — без тикърите. Кеш за пускането.
    """
    if "u" not in _KNOWN_CACHE:
        tick, comp = set(), set()
        try:
            u = json.loads((config.DATA_DIR / config.UNIVERSE_CACHE_NAME).read_text(encoding="utf-8"))
            tick = {str(t).upper() for t in u.get("tickers") or []}
        except Exception:
            pass
        _KNOWN_CACHE["u"] = (tick, comp)
    tick, comp = _KNOWN_CACHE["u"]
    places = {k for k in _PLACES if k not in _PLACES_GENERIC}
    ex = {str(x).upper() for x in extra or [] if x}
    return tick | {str(t).upper() for t in extra_tickers or [] if t}, KNOWN_NAMES | comp | places | ex




def _num_value(tok: str, bg: bool) -> float | None:
    t = tok.replace(" ", "").replace(" ", "")
    if bg:
        t = t.replace(",", ".")
    else:
        t = t.replace(",", "")
    try:
        return float(t)
    except ValueError:
        return None


def _matches(s: str, bg: bool) -> list[tuple[float, str | None]]:
    """[(стойност, мащаб от суфикса | None)]; число със суфикс без валута преди него — пропуснато (3M, 40M barrels)."""
    s = s or ""
    out = []
    for m in (_NUM_BG if bg else _NUM_EN).finditer(s):
        if m.group(2) and not (m.start() > 0 and s[m.start() - 1] in "$€£"):
            continue
        v = _num_value(m.group(1), bg)
        if v is not None:
            out.append((v, _SUFFIXES.get(m.group(2)) if m.group(2) else None))
    return out


def numbers(s: str, bg: bool = False) -> list[float]:
    return [v for v, _ in _matches(s, bg)]


def is_title_case(s: str | None) -> bool:
    """
    23.11.2026 (пакет 23.11, т. 2): заглавие в Title Case („Stock Looks Pricey Following Its New AI Contract Push“) — ≥ 70% от думите с 4+ букви (без съкращенията) с главна.
    Измерено: Yahoo (наблюдаваните) — 224 от 246; основните източници — 2 от 288 (Reuters, AP), крипто — 0 от 87. Чиста функция.
    """
    toks = [w for w in re.findall(r"[A-Za-z][A-Za-z’']+", _SUFFIX.sub("", s or "")) if len(w) >= 4 and not w.isupper()]
    return len(toks) >= 3 and sum(w[0].isupper() for w in toks) / len(toks) >= 0.7


def proper_caps(titles: list[str]) -> set[str]:
    """Думите с главна НЕ в началото — само от заглавията в обикновен регистър (в Title Case всяка дума е с главна и не казва нищо). Чиста функция."""
    from src import top_themes
    return top_themes._later_caps([t for t in titles or [] if not is_title_case(t)])


def names(orig: str, caps: set | None = None) -> list[str]:
    """
    Тикърите и собствените имена в оригинала (нормализирани, главни) — top_themes.tokens без стоп-думите на темите (тук всяко собствено име се брои).
    23.11.2026 (т. 2): в Title Case главната буква не значи име — брои се само съкращението (DOCU, AI, IBM), думата с главна вътре (DocuSign), притежателното („Nvidia's“) и
    думите, които в обикновените заглавия на деня стоят с главна по средата (caps — proper_caps). До 23.11 всяко „Stock“, „Looks“, „Pricey“ искаше да е в превода.
    """
    from src import top_themes
    t = _SUFFIX.sub("", orig or "")
    title_case = is_title_case(t)
    out = []
    for k, m in enumerate(top_themes._TOKEN.finditer(t)):
        raw = m.group(0)
        n = top_themes._norm(raw)
        if not n or len(n) < 2 or n in {"A", "AN", "THE", "I", "OF", "IN", "ON", "TO", "AND", "OR", "AS", "AT", "FOR", "BY", "IS", "IT", "WE", "MY", "HE", "SHE"}:
            continue
        if title_case:
            if not ((raw.isupper() and len(n) >= 2) or re.search(r"[a-z][A-Z]", raw) or re.search(r"['’]s$", raw) or (caps is not None and n in caps)):
                continue
        elif m.start() == 0 and not (raw.isupper() or re.search(r"['’]s$", raw) or (caps is not None and n in caps) or n in _PLACES):
            continue
        if re.fullmatch(r"[A-Z]{2,}s", raw):                # 20.11.2026: съкращение в мн. ч. — ETFs → ETF (преводът „ETF-и“); в историята — ETFs ×14, IPOs, AGs
            n = raw[:-1]
        out.append(n)
    return list(dict.fromkeys(out))


# 10.12.2026 (пакет 10.12, А6): условностите в оригинала — (етикет, английски, български). Липсва ли в превода → преводът не се приема (оригиналът с бележка).
# Над записаните преводи (259 двойки, 19.10–10.12): условност в 29; липсваше в 4 — „Putin reportedly suggests …“ → „Путин предлага …“, „U.S., Israel reportedly weigh …“,
# два пъти „…, sources say“ без „според източници“; фалшиви — 0 („weighs“ = натиск, „report says“ → „сочи доклад“, „negotiator“, „set to consider“ → „разгледа“ — изключени по-долу).
QUALIFIERS = [
    ("temporarily", r"\btemporar(?:y|ily)\b", r"временн"),
    ("partially", r"\bpartial(?:ly)?\b", r"частичн|отчасти"),
    ("reportedly", r"\breportedly\b|\bsources? say\b|\bsay sources\b|\breport says\b",
     r"според|съобщ|по информация|по данни|източни|твърд|информира|доклад|сочи"),
    ("may", r"\bmay\b", r"мож|могат|възможн|вероятн|\bби\b|\bбиха\b|евентуалн|допуска"),
    ("could", r"\bcould\b", r"мож|могат|възможн|вероятн|\bби\b|\bбиха\b|евентуалн|допуска|рискува"),
    ("might", r"\bmight\b", r"мож|могат|възможн|вероятн|\bби\b|\bбиха\b|евентуалн"),
    ("plans to", r"\bplan(?:s|ning|ned)?\s+to\b|\bplans\b", r"план|възнамер|смята да|намерени|кани се|подготвя"),
    ("considers", r"\bconsider(?:s|ing|ed)?\b|\bweigh(?:s|ing)?\s+(?!on\b|down\b|in\b)\w|\bmull(?:s|ing)?\b|\bexplor(?:es|ing)\b",
     r"обмисл|обсъжд|разгле|претегл|проучв|преценя|търс"),
    ("talks", r"\btalks\b|\bnegotiat(?:e|es|ing|ions?)\b", r"разговор|прегов|обсъжд|говор|срещ|договар"),
    ("denies", r"\bden(?:y|ies|ied)\b", r"отрич|отрек|опроверг|отхвърл"),
]
_QUAL = [(lab, re.compile(en, re.I), re.compile(bgx, re.I)) for lab, en, bgx in QUALIFIERS]


# 22.12.2026 (пакет 22.12, Г7): число с думи + мярка („three-week low“ → „тригодишен минимум“, 22.12, приет) — и числото, и мярката трябва да са в превода.
# По 596 записани превода 10–12.2026: 29 с „число + мярка“, 1 проблем (този), 0 фалшиви.
_NUM_WORD = {"one": r"едн|един|една|едно|1", "two": r"дв[аеуо]|двой|2", "three": r"три|3", "four": r"четир|4", "five": r"пет(?!рол)|5", "six": r"шест|6",
             "seven": r"седем|7", "eight": r"осем|8", "nine": r"девет|9", "ten": r"десет|10", "eleven": r"единадесет|единайсет|11", "twelve": r"дванадесет|дванайсет|12",
             "fifteen": r"петнадесет|петнайсет|15", "twenty": r"двадесет|двайсет|20", "thirty": r"тридесет|трийсет|30"}
_UNIT_WORD = {"day": r"ден|дне|дни|дневн", "week": r"седмиц|седмич", "month": r"месец|месеч", "year": r"годин|годиш|г\.", "quarter": r"тримесеч|квартал",
              "decade": r"десетилет", "session": r"сесия|сесии|сесион", "hour": r"час", "minute": r"минут"}
_NUM_UNIT = re.compile(r"\b(" + "|".join(_NUM_WORD) + r"|\d+)[-\s](" + "|".join(_UNIT_WORD) + r")s?\b", re.I)
# редните: „No. 2 spot“ → „второто място“ (21.12 — „липсва: 2“), „22nd package“ → „22-ри пакет“
_ORDINAL_BG = {1: r"перв", 2: r"втор", 3: r"трет", 4: r"четвърт", 5: r"пет", 6: r"шест", 7: r"седм", 8: r"осм", 9: r"девет", 10: r"десет"}
# съкращение, което е и тикър от универса: „Israeli PM Eisenkot“ (21.12 — „липсва: PM“, PM = Philip Morris) — българската форма го приема
_ABBR_BG = {"PM": r"премиер|министър-председател|Philip Morris|Филип Морис"}


def number_word_problems(orig: str, bg: str) -> list[str]:
    """22.12.2026 (Г7): „three-week“, „five-month“, „10-year“ … — числото (с думи или цифри) И мярката са в превода. → ["three-week"] / []. Чиста функция."""
    out = []
    for m in _NUM_UNIT.finditer(_SUFFIX.sub("", orig or "")):
        n, u = m.group(1).lower(), m.group(2).lower()
        if not re.search(_UNIT_WORD[u], bg or "", re.I) or not re.search(_NUM_WORD.get(n, rf"(?<!\d){re.escape(n)}(?!\d)"), bg or "", re.I):
            out.append(m.group(0))
    return out


def ordinal_ok(orig: str, v: float, bg: str) -> bool:
    """22.12.2026 (Г7): числото v е в оригинала като редно („No. 2“, „#2“, „2nd“) и преводът има редната дума („второто“) или „№ 2“. Чиста функция."""
    if v != int(v) or not 1 <= v <= 10:
        return False
    n = int(v)
    if not re.search(rf"\bNo\.\s*{n}\b|#{n}\b|\b{n}(?:st|nd|rd|th)\b", orig or ""):
        return False
    return bool(re.search(rf"(?<![а-яА-Я]){_ORDINAL_BG[n]}|№\s*{n}\b", bg or "", re.I))


def false_friend_problems(orig: str, bg: str) -> list[str]:
    """22.12.2026 (Г7): дума в превода, която иска определен корен в оригинала (config.TRANSLATE_FALSE_FRIENDS: „хекъри“ без „hack…“ — „hecklers“, 21.12). Чиста функция."""
    o = _SUFFIX.sub("", orig or "")
    return [f"„{lab}“ без „{hint}“ в оригинала" for lab, bgx, en, hint in config.TRANSLATE_FALSE_FRIENDS if re.search(bgx, bg or "", re.I) and not re.search(en, o, re.I)]


def glossary_problems(orig: str, bg: str) -> list[str]:
    """17.12.2026 (пакет 17.12, Г7): термините от config.TRANSLATE_GLOSSARY — в оригинала → задължителната форма е в превода, забранената — не. Чиста функция."""
    o, out = _SUFFIX.sub("", orig or ""), []
    for lab, en, _hint, need, bad in config.TRANSLATE_GLOSSARY:
        if re.search(en, o, re.I) and (not re.search(need, bg or "", re.I) or (bad and re.search(bad, bg or "", re.I))):
            out.append(f"термин „{lab}“")
    return out


def qualifier_problems(orig: str, bg: str) -> list[str]:
    """
    10.12.2026 (пакет 10.12, А6): условностите (временно, частично, според източници, може, планира, обмисля, преговори, отрича), които са в оригинала, а не в превода → [„temporarily“, …].
    „May“ като месец (May 5, in May) не е условност (_WHEN_CTX). Чиста функция.
    """
    o = _SUFFIX.sub("", orig or "")
    out = []
    for lab, en, bgx in _QUAL:
        for m in en.finditer(o):
            if lab == "may" and (_WHEN_CTX.search(o[max(0, m.start() - 8): m.end() + 4]) or re.match(r"May\s+\d", o[m.start():])):
                continue
            if not bgx.search(bg or ""):
                out.append(f"„{lab}“")
            break
    return out


def problems(orig: str, bg: str | None, caps: set | None = None, must: list | None = None, known: tuple | None = None) -> list[str]:
    """
    Какво от оригинала липсва в превода: числа, мащаб, тикъри и собствени имена. [] → преводът е приет. Чиста функция.
    23.11.2026 (т. 2): must — имена, които трябва да са в превода, ако са в оригинала (наблюдаваните: името на компанията — и в Title Case).
    """
    if not bg or not bg.strip():
        return ["празен превод"]
    o = _SUFFIX.sub("", orig or "")
    miss = []
    nb = numbers(bg, bg=True)
    for v in numbers(o):
        if not any(abs(v - x) < 1e-9 for x in nb) and not ordinal_ok(o, v, bg):          # 22.12.2026 (Г7): „No. 2“ → „второто“
            miss.append(f"{v:g}")
    bg_suffix = {sc for _, sc in _matches(bg, True) if sc}
    en_suffix = {sc for _, sc in _matches(o, False) if sc}
    for en, bgx, lab in _SCALE:
        if (en.search(o) or lab in en_suffix) and not (bgx.search(bg) or lab in bg_suffix):
            miss.append(lab)
    low = bg.lower()
    if config.TRANSLATE_KNOWN_ONLY:                                      # 27.11.2026 (т. 11): само тикърите от универса и известните имена; + дните и месеците
        tick, kn = known if known is not None else known_names(must)
        toks = [p for m in re.finditer(r"[A-Za-z][A-Za-z0-9&’'.-]*[A-Za-z0-9]|[A-Z]", o) for p in m.group(0).split("-") if p.strip(".")]   # „U.S.-Iran“ → по части
        for raw in toks:
            n = re.sub(r"['’]s$", "", raw).strip(".").upper()
            is_ticker = raw.isupper() and 2 <= len(raw) <= 5 and n in tick
            if raw == "Us":                                                  # 17.12.2026 (Г7): „… Can Tell Us“ (Title Case) — местоимение, не САЩ
                continue
            if not (is_ticker or (n in kn and raw[0].isupper())) or n in miss:              # „bitcoin“ с малка — съществително, не име
                continue
            if n.lower() in low.replace("'", "").replace("’", "") or (n in _PLACES and re.search(_PLACES[n], bg, re.I)) or translit_found(n, bg) \
                    or (n in _ABBR_BG and re.search(_ABBR_BG[n], bg, re.I)):        # 04.12.2026 (Б3); 22.12.2026 (Г7): PM → „премиерът“
                continue
            miss.append(n)
        for w in must or []:
            if w and w.lower() in (orig or "").lower() and w.lower() not in low and w.upper() not in miss:
                miss.append(w.upper())
        return (miss + when_problems(orig, bg) + qualifier_problems(orig, bg) + glossary_problems(orig, bg)          # 10.12.2026 (А6): и условностите; 17.12 (Г7): термините
                + number_word_problems(orig, bg) + false_friend_problems(orig, bg))                                # 22.12.2026 (Г7)
    for n in names(o, caps):
        plain = n.replace("'", "").lower()
        if plain and plain in low.replace("'", "").replace("’", ""):
            continue
        rx = _PLACES.get(n)
        if (rx and re.search(rx, bg, re.I)) or translit_found(n, bg):        # 04.12.2026 (Б3): и транслитерацията
            continue
        parts = [x.strip(".") for x in n.split("-") if x.strip(".")]
        if len(parts) > 1 and all(x in _HYPHEN_SUFFIX or x.replace("'", "").lower() in low or (_PLACES.get(x) and re.search(_PLACES[x], bg, re.I)) for x in parts):
            continue
        miss.append(n)
    for w in must or []:
        if w and w.lower() in (orig or "").lower() and w.lower() not in low and w.upper() not in miss:
            miss.append(w.upper())
    return miss + qualifier_problems(orig, bg) + glossary_problems(orig, bg) + number_word_problems(orig, bg) + false_friend_problems(orig, bg)       # 10.12.2026 (А6); 17.12 / 22.12 (Г7)


def translation_call(system: str, user: str) -> str:
    """AI извикването на превода — именувана функция (етикетът в brief["ai_usage"] е по името на извикващия; ai_brief._SECTION_LABELS)."""
    from src import ai_brief
    return ai_brief._call_claude(system, user, max_tokens=2000)


# ──────────────────────────────────────────────────────────────────────────
# 04.12.2026 (пакет 30.11–04.12, Б3): кавичките в заглавията чупеха JSON-а на модела — и падаше ЦЯЛАТА партида. 30.11 (наблюдаваните, 10 заглавия): „SpaceX Has $1.25 Billion
# a Month Riding on the “Claude Sabotage” Claims …“ → моделът затвори българската „ с ASCII ": bg[8] свършва на «… твърденията за „саботаж от Claude» (ai_truncations);
# json_repair изряза остатъка, повторният опит — същото, броят преводи не съвпадна → и 10-те „преводът не се получи“. 01.12 (11 заглавия, „‘the Key to this Market’“) — същото.
# Измерено (20.11–04.12): партидите на наблюдаваните с кавички в заглавие — 3 дни, паднали 2 (30.11, 01.12); без кавички — 0 паднали. Сега: (1) правило (5) в промпта;
# (2) inner_quotes — ASCII " в низ, след който НЕ следва JSON (] } или „,“ / „:“ и нова стойност), е кавичка в текста → „ / “; без json_repair (той реже мълчаливо);
# (3) партида, която и така не дава същия брой преводи → всяко заглавие отделно (едно счупено заглавие не взима другите). LAST_STATS — за лога и отчета.
# ──────────────────────────────────────────────────────────────────────────
_JSON_CLOSE = re.compile(r'\s*(?:[\]}]|[,:]\s*(?:["{\[\-\d]|true\b|false\b|null\b)|$)')    # „…": акциите“ — двоеточие с текст след него е в текста
LAST_STATS: dict = {}


def inner_quotes(raw: str) -> str:
    """ASCII кавичка вътре в JSON низ (след нея не следва JSON синтаксис) → „ (след интервал / начало) или “. Останалото — непроменено. Чиста функция."""
    out, ins, i, n = [], False, 0, len(raw or "")
    while i < n:
        c = raw[i]
        if not ins:
            out.append(c)
            ins = c == '"'
        elif c == "\\":
            out.append(raw[i:i + 2])
            i += 1
        elif c == '"':
            if _JSON_CLOSE.match(raw, i + 1):
                out.append(c)
                ins = False
            else:
                prev = raw[i - 1] if i else " "
                out.append("„" if prev.isspace() or prev in "([—–-" else "“")
        else:
            out.append(c)
        i += 1
    return "".join(out)


def parse_bg(raw: str | None, n: int) -> tuple[list | None, bool]:
    """Отговорът на модела → (списъкът „bg“ с точно n елемента | None, поправени ли са кавички). Без json_repair. Чиста функция."""
    clean = (raw or "").strip()
    if clean.startswith("```"):
        clean = clean.split("```")[1]
        clean = clean[4:] if clean.startswith("json") else clean
    a, b = clean.find("{"), clean.rfind("}")
    if a < 0 or b < a:
        return None, False
    clean = clean[a:b + 1]
    for txt, fixed in ((clean, False), (inner_quotes(clean), True)):
        try:
            data = json.loads(txt)
        except (json.JSONDecodeError, ValueError):
            continue
        bg = data.get("bg") if isinstance(data, dict) else None
        if isinstance(bg, list) and len(bg) == n:
            return bg, fixed
        return None, fixed
    return None, True


def _ask(call, titles: list[str]) -> tuple[list | None, bool]:
    user = RULES + "\n\nЗАГЛАВИЯ:\n" + json.dumps([{"i": k, "t": _SUFFIX.sub("", t)} for k, t in enumerate(titles)], ensure_ascii=False)
    bg, fixed = parse_bg(call(SYSTEM, user), len(titles))
    if bg is not None:
        try:
            from src import ai_brief
            bg = ai_brief._fix_text({"bg": bg}, "Превод на заглавията")["bg"]          # както досега (_parse_json → _fix_text): транслитерации, чужди символи, имена на полета
        except Exception:
            pass
    return bg, fixed


def translate(titles: list[str], call=None, batch: int = 15) -> list[str | None]:
    """
    AI превод на заглавията (на партиди) → [превод | None] в същия ред. 04.12.2026 (Б3): партида без същия брой преводи (и след поправката на кавичките) → по едно заглавие;
    None — само за заглавието, което и само не се преведе. LAST_STATS: партиди, поправени кавички, паднали партиди, заглавия по едно (и колко минаха).
    """
    out: list[str | None] = [None] * len(titles)
    LAST_STATS.clear()
    LAST_STATS.update(batches=0, quotes_fixed=0, batch_failed=0, single=0, single_ok=0)
    if not titles:
        return out
    call = call or translation_call
    for b0 in range(0, len(titles), batch):
        part = titles[b0:b0 + batch]
        LAST_STATS["batches"] += 1
        try:
            bg, fixed = _ask(call, part)
        except Exception as e:
            print(f"[translate] партида {b0 // batch + 1}: {type(e).__name__}: {e}")
            bg, fixed = None, False
        if bg is not None:
            LAST_STATS["quotes_fixed"] += int(fixed)
            if fixed:
                print(f"[translate] партида {b0 // batch + 1}: кавичка в текста на превода (ASCII \") — поправена, без повторно извикване")
            for k, x in enumerate(bg):
                out[b0 + k] = x.strip() if isinstance(x, str) and x.strip() else None
            continue
        LAST_STATS["batch_failed"] += 1
        print(f"[translate] партида {b0 // batch + 1}: отговорът не е JSON с {len(part)} превода — всяко заглавие отделно")
        for k, t in enumerate(part):
            LAST_STATS["single"] += 1
            try:
                one, _ = _ask(call, [t])
            except Exception as e:
                print(f"[translate] заглавие {b0 + k + 1}: {type(e).__name__}: {e} — без превод")
                continue
            x = one[0] if one else None
            if isinstance(x, str) and x.strip():
                out[b0 + k] = x.strip()
                LAST_STATS["single_ok"] += 1
    return out


def apply(rows: list[dict], caps: set | None = None, call=None, key: str = "headline", must=None, known: tuple | None = None) -> dict:
    """
    Превежда rows[*][key] → row["headline_bg"] (приет) или row["translation_note"] = „преводът е пропуснат — несъответствие (липсва: …)“; провал на превода — „преводът не се
    получи“. → {"n", "ok", "skipped": [{headline, missing}]}. Мутира rows.
    """
    titles = [r.get(key) or "" for r in rows]
    bgs = translate(titles, call=call) if titles else []
    rep = {"n": len(rows), "ok": 0, "skipped": [], **({"calls": dict(LAST_STATS)} if titles else {})}      # 04.12.2026 (Б3): партиди, кавички, по едно заглавие
    for r, bg in zip(rows, bgs):
        r.pop("headline_bg", None)
        r.pop("translation_note", None)
        if bg is None:
            r["translation_note"] = "преводът не се получи"
            continue
        miss = problems(r.get(key) or "", bg, caps, must(r) if must else None, known)
        if miss:
            r["translation_note"] = f"преводът е пропуснат — несъответствие (липсва: {', '.join(miss[:5])})"
            r["translation_rejected"] = bg
            rep["skipped"].append({"headline": r.get(key), "missing": miss})
        else:
            r["headline_bg"] = bg
            rep["ok"] += 1
    return rep

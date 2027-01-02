"""
02.01.2027 (news-0201 д): Топ темите — т. 33 (тема по думите на събитието: кибератаки, корабоплаване, банков стрес), т. 44 („предмет + мярка“: „Мед: мита“),
т. 19 (държава + прилагателно + столица = едно място), т. 12 (празник, религиозно обръщение, бедствие без връзка с пазара — не са тема).
РЕАЛНО: tests/fixtures/themes_news0201_2026-12-28_31.json.gz — сутрешният пул на брифовете 28–31.12.2026 (news_diag.raw) и новите заглавия в карето в 15:05 (29–31.12),
темите на живо (виж „_note“); заглавията в т. 4 — от брифовете на 14.12 и 17.12.2026 (дословно).
СИНТЕТИЧНО — означено на реда: отделни заглавия за формите на думите, „само предмет“ / „само мярка“, две различни събития за една държава, земетресение.
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import gzip, json, pathlib, re, sys, time
ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import config
from src import group_moves as gm, top_themes as tt
FX = json.loads(gzip.decompress((ROOT / "tests" / "fixtures" / "themes_news0201_2026-12-28_31.json.gz").read_bytes()))["slots"]
N = config.THEME_MAX + config.THEME_MORE_MAX
D0 = dict(THEME_WORD_GROUPS_ON=0, THEME_COMPOUND_ON=0, THEME_PLACE_MERGE=0, THEME_UNRELATED_FILTER=0)


def pool(d, box=True):
    return FX[d]["morning"] + (FX[d].get("new") or [] if box else [])


def themes(items, **cfg):
    old = {k: getattr(config, k) for k in cfg}
    try:
        for k, v in cfg.items():
            setattr(config, k, v)
        return tt.themes(items, max_n=N)
    finally:
        for k, v in old.items():
            setattr(config, k, v)


def where(th, title):
    return [t["key"] for t in th if any(x["title"] == title for x in t["items"])]


print("── 0. всичко на 0 → темите както на живо (РЕАЛНО) ──")
for d in ("2026-12-29", "2026-12-30", "2026-12-31"):
    assert [t["key"] for t in themes(pool(d), **D0)][:config.THEME_MAX] == FX[d]["box_themes"], (d, FX[d]["box_themes"])
assert [t["key"] for t in themes(pool("2026-12-28", False), **D0)][:config.THEME_MAX] == FX["2026-12-28"]["live_top"]
print("  ✓ 28.12 сутрин и 29–31.12 в 15:05 — същият топ 3 като на живо")

print("── 1. т. 33: 30.12, 15:05 — „Кибератаки“ в Топ темите, с всичките 11 заглавия след сутринта (РЕАЛНО) ──")
th30 = themes(pool("2026-12-30"))
cy = [x[2] for x in FX["2026-12-30"]["new"] if re.search(r"(?i)cyber|hack|ransom|breach", x[2])]
assert len(cy) == 11 and {tt.publisher(x[0]) for x in FX["2026-12-30"]["new"] if x[2] in cy} == {"Reuters", "CNBC", "AP"}, cy
k30 = [t["key"] for t in th30]
c = next(t for t in th30 if t["key"] == "Кибератаки")
assert c["kind"] == "words" and k30.index("Кибератаки") < config.THEME_MAX, k30
assert all(where(th30, h) == ["Кибератаки"] for h in cy), [(h, where(th30, h)) for h in cy if where(th30, h) != ["Кибератаки"]]
assert "Кибератаки" not in FX["2026-12-30"]["box_themes"] + FX["2026-12-30"]["box_more"]
print(f"  ✓ {k30[:3]}; „Кибератаки“ — {c['n_publishers']} издателя, {c['n_headlines']} заглавия (11-те след сутринта — само в нея); на живо темата я нямаше")

print("── 2. т. 44: 31.12, 15:05 — „Мед: мита“ (РЕАЛНО); само предметът или само мярката — не (СИНТЕТИЧНО) ──")
th31 = themes(pool("2026-12-31"))
m = next(t for t in th31 if t["key"] == "Мед: мита")
mt = {x["title"] for x in m["items"]}
assert m["kind"] == "compound" and m["n_publishers"] >= 3 and {"Reuters", "CNBC", "FT"} <= set(m["publishers"]), m["publishers"]
assert {"Trump hits refined copper imports with 15% tariff - Reuters", "Copper prices surge as Trump puts 15% tariff on refined product",
        "Copper miners rise as Trump announces tariffs on refined copper imports - Reuters", "Copper surges after Trump imposes new tariff",
        "What do Trump's new copper tariffs cover and who supplies the US? - Reuters"} <= mt, mt
both = "Oil and copper jump as Trump imposes new tariffs and speculation grows over Iran - Reuters"
assert len(where(th31, both)) == 1, where(th31, both)                          # заглавие — в една тема (вече в „Iran–Trump“)
assert "Мед: мита" not in FX["2026-12-31"]["box_themes"] + FX["2026-12-31"]["box_more"]
pos = [t["key"] for t in th31].index("Мед: мита") + 1
S = lambda rows: [{"title": t, "source": s, "published": "2026-12-31T10:00Z"} for t, s in rows]
only_s = S([("Oil prices rise on supply worries", "Reuters Business"), ("Oil climbs as stockpiles fall", "CNBC"), ("Oil extends gains", "Financial Times"),
            ("Oil hits two-month high", "AP Business")])                                                   # СИНТЕТИЧНО
only_m = S([("Canada weighs new tariffs", "Reuters Business"), ("EU readies tariffs list", "CNBC"), ("Mexico tariffs talks stall", "Financial Times"),
            ("Tariffs hit retailers", "AP Business")])                                                     # СИНТЕТИЧНО
assert not any(t.get("kind") == "compound" for t in tt.themes(only_s + only_m, max_n=N))
print(f"  ✓ „Мед: мита“ — {m['n_publishers']} издателя, {m['n_headlines']} заглавия, място {pos} от {len(th31)}; „Oil and copper jump …“ — само в една тема")

print("── 3. т. 19: Cuba / Cuban / Havana — една тема; различни събития за една държава — не (РЕАЛНО + СИНТЕТИЧНО) ──")
assert not any("Cuban" in k for k in k30) and any(x["title"] == "Trump says patience with 'Cuban dictatorship is not unlimited'" for x in th30[0]["items"]), k30
cm = th30[0]
assert cm["key"] == "Cuba–Trump" and cm.get("merged_places") == ["Cuban–Trump"], (cm["key"], cm.get("merged_places"))
th29 = themes(pool("2026-12-29"))
k29 = [t["key"] for t in th29]
assert k29[0] == "Cuba–Trump" and not {"Cuban", "Havana"} & set(k29) and set(th29[0]["merged_places"]) == {"Cuban", "Havana"}, (k29, th29[0].get("merged_places"))
assert "American–Cuba" in k29, k29                                             # полетите (FAA) — без общи думи с ударите: отделно
two = S([("China curbs Nvidia chip exports", "Reuters Business"), ("China curbs on Nvidia chips widen", "CNBC"), ("Nvidia hit by China curbs", "Financial Times"),
         ("Chinese regulator opens Nvidia antitrust probe", "Reuters Business"), ("Nvidia antitrust probe by Chinese regulator", "AP Business"),
         ("Chinese antitrust regulator targets Nvidia", "CNBC")])                                          # СИНТЕТИЧНО: две събития
kt = [t["key"] for t in tt.themes(two, max_n=N)]
assert "Nvidia" in kt or len([k for k in kt if "Nvidia" in k]) >= 1
assert not tt.place_merge([{"key": "China–Nvidia", "names": ["CHINA", "NVIDIA"], "front": False, "items": two[:3]},
                           {"key": "Chinese–Nvidia", "names": ["CHINESE", "NVIDIA"], "front": False, "items": two[3:]}])[1:] == [], "без общи думи — две теми"
print(f"  ✓ 30.12: {cm['key']} ← Cuban–Trump ({cm['n_headlines']} заглавия); 29.12: Cuba–Trump ← Cuban, Havana; „American–Cuba“ (полетите) — отделно")

print("── 4. т. 12: празник, религия, бедствие — вън; войната и престъпленията — остават (РЕАЛНО) ──")
th28 = themes(pool("2026-12-28", False))
assert not any("Christmas" in t["key"] or t["key"] == "Eve" for t in th28) and tt.UNRELATED_DROPPED.get("Christmas–Eve") == (6, "празник"), tt.UNRELATED_DROPPED
th30m = themes(pool("2026-12-30", False))
assert not any("Mongolia" in t["key"] for t in th30m) and tt.UNRELATED_DROPPED.get("China–Mongolia") == (3, "религия"), tt.UNRELATED_DROPPED
th29 = themes(pool("2026-12-29"))
assert "Nigeria" not in [t["key"] for t in th29] and tt.UNRELATED_DROPPED.get("Nigeria") == (6, "бедствие без връзка с пазара"), tt.UNRELATED_DROPPED
war = ["Nepal calls for investigation of deadly Israeli strike on UN peacekeepers in Syria - Reuters", "Israeli strike kills at least four Nepalese peacekeepers at UN facility in Syria",
       "Israeli artillery hits a UN facility in Syria, killing 4 UN personnel - AP News"]                   # РЕАЛНО 17.12 (№ 3 в Топ темите)
crime = ["Gunman bearing a swastika kills 1 at Milwaukee mosque, is then shot dead - Reuters", "Milwaukee mosque leaders praise sacrifice of man killed by gunman, saying he saved lives - AP News",
         "Aftermath of a deadly shooting at a Milwaukee mosque, in photos - AP News"]                       # РЕАЛНО 14.12
assert tt.unrelated_theme(("ISRAELI", "SYRIA", "UN"), war) is None and tt.unrelated_theme(("MILWAUKEE",), crime) is None
assert tt.unrelated_theme(("TAIWAN",), ["Strong earthquake hits Taiwan", "Taiwan quake kills 3"]) is None, "СИНТЕТИЧНО: земетресение — остава"
assert tt.unrelated_theme(("NIGERIA",), ["Fuel tanker explodes in Nigeria, killing 40", "Nigeria tanker crash kills 40"]) is None, "СИНТЕТИЧНО: гориво / танкер — остава"
print("  ✓ Christmas–Eve (28.12), China–Mongolia (30.12), Nigeria (29.12, 15:05) — вън; Israeli–Syria–UN, Milwaukee — остават (не са т. 12)")

print("── 5. думите — изрични форми, без корен; заглавията под груповото движение (РЕАЛНО + СИНТЕТИЧНО) ──")
rx = tt.forms_rx(tuple(config.GROUP_THEMES["Киберсигурност"]["words"]))
yes = ["Hacker stole Gemini 4 AI code in Christmas intrusion, Google says - AP News", "Spain arrests man suspected of AI-powered cyberattack on traffic authority - Reuters",
       "Data breaches hit European budget airlines including Ryanair and Jet2 - Reuters"]                   # РЕАЛНО
no = ["Tesla Cybercab production starts", "Students win hackathon prize", "Court rules on breach of contract", "Cyber Monday deals break records",
      "10 life hacks for saving money"]                                                                        # СИНТЕТИЧНО
assert all(rx.search(tt._word_text(t)) for t in yes) and not any(rx.search(tt._word_text(t)) for t in no), ([t for t in yes if not rx.search(tt._word_text(t))],
                                                                                                         [t for t in no if rx.search(tt._word_text(t))])
hs = gm.headlines({"names": [("CRWD", 6.0)]}, FX["2026-12-30"]["new"], {}, config.GROUP_THEMES["Киберсигурност"]["words"], max_n=20)
assert any(h["title"] == yes[0] and h["by"] == "theme" for h in hs), [h["title"] for h in hs]
it2 = [["Reuters Business", "2026-12-22T14:00:00Z", "Chipmakers slide as House passes export controls bill"]]                 # СИНТЕТИЧНО
assert all(gm.headlines({"names": [("NVDA", 5.0)]}, it2, {}, config.GROUP_WORDS[g], max_n=5) for g in ("Semiconductors", "Semiconductor Materials & Equipment"))
print("  ✓ GROUP_WORDS: „chipmakers“ / „export controls“ — множественото число се хваща (`s?` след думата — от 04.12)")
print("  ✓ Hacker / cyberattack / data breaches — да; Cybercab / hackathon / breach of contract / Cyber Monday / life hacks — не; „Hacker stole …“ — и под груповото движение")

print("── 5б. 15:05: етикетът се сменя, темата е същата — names по групата (СИНТЕТИЧНО) ──")
mor = next(t for t in themes(pool("2026-12-30", False)) if t.get("group") == "cyber") if any(t.get("group") == "cyber" for t in themes(pool("2026-12-30", False))) else None
assert c["names"] == ["#CYBER"] and tt.names_of({**c, "key": "Киберсигурност"}) == tt.names_of(c)
assert tt.names_of({"key": "Киберсигурност", "names": ["#CYBER"]}) & tt.names_of(c)
print(f"  ✓ names = {c['names']}; сутрин 30.12 — {'„' + mor['key'] + '“' if mor else 'без тема по думи'}")

print("── 6. времето ──")
t0 = time.time()
for d in FX:
    themes(pool(d, d != "2026-12-28"))
dt_ = time.time() - t0
assert dt_ < 5, dt_
print(f"  ✓ 4 пула — {dt_:.2f} s")
print("OK")

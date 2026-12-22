"""
22.12.2026 (пакет 22.12, Г4): крипто новините стигат до наблюдаваните тикъри. На 21.12 „SEC staff grants relief for Bullish, Equiniti stock tokenization“
(Cointelegraph) беше в крипто блока, а редът на BLSH — „нищо ново“: пулът на наблюдаваните беше само Reuters / CNBC / AP / FT.

РЕАЛНО: tests/fixtures/crypto_items_2026-12-21.json — крипто блокът на 21.12 и часът на предишния бриф (18.12).
СИНТЕТИЧНО (означено): LAST_POOL в т. 2 (вместо RSS — същите заглавия).
Без мрежа, без data/. Пускане: python test_watch_crypto_2212.py
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
from src import crypto_news, watch_monitor as wm

FX = json.loads((ROOT / "tests" / "fixtures" / "crypto_items_2026-12-21.json").read_text(encoding="utf-8"))
assert FX["blsh_news_on_brief"] == 0, "на брифа от 21.12 редът на BLSH беше без новини"

print("── 1. РЕАЛНО: второ пускане в деня (без нов пул) — подбраните заглавия ──")
crypto_news.LAST_POOL.clear()
pool = crypto_news.watch_pool({"items": FX["items"]})
assert len(pool) >= len(FX["items"]) and all(r["title"] for r in pool)
got = wm.pool_news("BLSH", {"Bullish"}, pool)
assert [n["title"] for n in got] == ["SEC staff grants relief for Bullish, Equiniti stock tokenization"] and got[0]["publisher"] == "Cointelegraph", got
new, old = wm.split_news(got, FX["prev_generated_utc"])
assert len(new) == 1 and not old, (new, old)
print(f"  ✓ BLSH: „{got[0]['title']}“ — Cointelegraph, {got[0]['when'][:16]} (след предишния бриф {FX['prev_generated_utc'][:16]}) → ново")
others = {tk: [n["title"] for n in wm.pool_news(tk, {nm}, pool)] for tk, nm in (("SIRI", "SiriusXM"), ("TYL", "Tyler Technologies"))}
assert not any(others.values()), others
print("  ✓ други тикъри — без попадения от крипто пула")

print("── 2. СИНТЕТИЧНО: първо пускане — целият пул (LAST_POOL) има предимство ──")
crypto_news.LAST_POOL[:] = [{"title": "Bullish launches tokenized equities desk", "source": "CoinDesk", "published": "2026-12-21T05:00Z", "link": None}]
assert [r["title"] for r in crypto_news.watch_pool({"items": FX["items"]})] == ["Bullish launches tokenized equities desk"]
crypto_news.LAST_POOL.clear()
assert crypto_news.watch_pool(None) == [] and crypto_news.watch_pool({}) == []
print("  ✓ пулът на пускането — първи; без крипто данни — празно, без грешка")
print("OK")

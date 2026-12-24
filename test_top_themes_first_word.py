"""
04.12.2026 (пакет 30.11–04.12, А1б): защо Топ темите не видяха изявлението за post-quantum криптиране на 03.12 — диагнозата ред по ред и поправката на първата дума.
  • в пула към модела до 07:40 имаше 3 заглавия от 2 издателя (Reuters 04:07Z, CNBC 21:28Z и 22:36Z);
  • двете с „Anthropic“ не даваха НИТО ЕДИН токен — „Anthropic“ е първа дума, а първата дума се брои само като съкращение, притежателна или име по-нататък в друго заглавие;
  • общата дума и в трите — „encryption“ — е с малка буква (темите групират собствени имена);
  • и с поправката: „Anthropic“ — 2 заглавия от 2 издателя < прага (3 издателя или 6 заглавия) → не е тема. Сигналът за деня е груповото движение по цените (А1а).

РЕАЛНО: tests/fixtures/group_moves_2026-12-03.json — пуловете към модела от брифовете на 03.12 и 04.12 (brief["news_diag"]["pool"], 100 от 218 / 100 от 214 заглавия).
Пускане: python run_tests.py test_top_themes_first_word
"""
import sys as _nsys, pathlib as _npl; _nsys.path.insert(0, str(_npl.Path(__file__).resolve().parent / "tests" / "_nonet")); import nonet_guard  # noqa: E402,F401 — 23.11.2026: без мрежа и без тайни и при „python test_x.py“
import sys, json, pathlib
ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import config
from src import top_themes as tt

FX = json.loads((ROOT / "tests" / "fixtures" / "group_moves_2026-12-03.json").read_text(encoding="utf-8"))
pool = FX["pool_0312"]
caps = tt._later_caps([p[2] for p in pool])
A1 = "Anthropic, others support US post-quantum encryption guidance - Reuters"
A2 = "Anthropic gives the encryption industry a scare. What investors need to know"
N1 = "NSA urges faster encryption upgrades as AI discovery raises security risks"

print("── 1. РЕАЛНО 03.12: трите заглавия в пула и токените им ──")
assert all(any(p[2] == t for p in pool) for t in (A1, A2, N1))
assert tt.tokens(A1, caps) == ({"US"} if config.THEME_US_PLACE else set()) and tt.tokens(A2, caps) == set()   # до 04.12: нищо — първата дума отпада (fixes-2812, т. 3: „US“ — място)
assert tt.tokens(A1, caps, tt._known()) - {"US"} == {"ANTHROPIC"} and tt.tokens(A2, caps, tt._known()) == {"ANTHROPIC"}
assert tt.tokens(N1, caps, tt._known()) == {"NSA"}                                       # „encryption“ — малка буква, не е ключ
print("  ✓ до поправката: Anthropic — без токени; след: {ANTHROPIC}; NSA — {NSA}; „encryption“ не е ключ")

print("── 2. и с поправката не е тема: 2 заглавия от 2 издателя ──")
toks = [tt.tokens(p[2], caps, tt._known()) for p in pool]
idx = [i for i, ts in enumerate(toks) if "ANTHROPIC" in ts]
assert len(idx) == 2 and {tt.publisher(pool[i][0]) for i in idx} == {"Reuters", "CNBC"}
assert config.THEME_MIN_PUBLISHERS == 3 and config.THEME_MIN_HEADLINES == 6
keys = [t["key"] for t in tt.themes(pool)]
assert not any("Anthropic" in k for k in keys) and "Nvidia" in keys, keys
print(f"  ✓ темите на 03.12 (пулът към модела): {keys}")

print("── 3. 04.12: темата „Anthropic“ остава (не се губи с поправката) ──")
k4 = [t["key"] for t in tt.themes(FX["pool_0412"])]
assert any(k.startswith("Anthropic") for k in k4), k4
print(f"  ✓ {k4}")
print("\n✅ test_top_themes_first_word: всичко мина")

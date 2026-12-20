"""
Текстът на страница по редове и проверката „сегашна ⊆ одит“ (20.12.2026, пакет 20.12). Ползват го test_audit_page.py (замразени страници) и tools/replay_offline.py (последните
брифове от архива). Без зависимости извън стандартната библиотека.
"""
import re
from html.parser import HTMLParser

BLOCKS = {"div", "p", "tr", "h1", "h2", "h3", "h4", "li", "section", "summary", "details", "table", "header", "footer", "br", "ul", "article"}


def lines(page: str) -> list[str]:
    """Видимият текст (и сгънатият) по блокове, с нормализирани интервали; без <script> и <style>. Чиста функция."""
    page = re.sub(r"(?s)<(script|style)\b.*?</\1>", "", page)
    out: list[str] = []
    cur: list[str] = []

    class _P(HTMLParser):
        def flush(self):
            t = re.sub(r"\s+", " ", "".join(cur)).strip()
            cur.clear()
            if t:
                out.append(t)

        def handle_starttag(self, tag, attrs):
            if tag in BLOCKS:
                self.flush()
            elif tag in ("td", "th"):
                cur.append(" | ")

        def handle_endtag(self, tag):
            if tag in BLOCKS:
                self.flush()

        def handle_data(self, data):
            cur.append(data)

    p = _P(convert_charrefs=True)
    p.feed(page)
    p.close()
    p.flush()
    return out


def missing(old: list[str], new: list[str]) -> list[str]:
    """Редовете от old, които ги няма в new — в същия ред (след вече намерените), с толкова повторения, колкото са. Празно → целият стар текст е в новата страница."""
    pos: dict[str, list[int]] = {}
    for i, x in enumerate(new):
        pos.setdefault(x, []).append(i)
    at, out = -1, []
    for x in old:
        i = next((j for j in pos.get(x, ()) if j > at), None)
        if i is None:
            out.append(x)
        else:
            at = i
    return out

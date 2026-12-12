"""Разбор Markdown-статьи: первый H1, блок SEO, раздел FAQ. Только stdlib."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

FAQ_WARNING = "Раздел FAQ найден, но не разобран на пары вопрос — ответ: проверьте оформление в документе."

_HEADING = re.compile(r"^(#{1,6})\s+(.*?)(?:\s+#+)?\s*$")
_IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_BOLD = r"(?:\*\*|__)"
_DASHES = "\\-\u2010\u2011\u2012\u2013\u2014\u2015"


def _norm(s: str) -> str:
    s = s.lower().replace("ё", "е")
    s = re.sub(r"[*_`]", "", s)
    s = re.sub(rf"[\s{_DASHES}]+", " ", s).strip()
    return s.rstrip(":. ").strip()


FAQ_TITLES = {_norm(t) for t in ("faq", "вопрос-ответ", "вопросы и ответы", "часто задаваемые вопросы", "частые вопросы")}
SEO_TITLES = {_norm(t) for t in ("seo", "метатеги", "мета-теги", "seo-метатеги")}
SEO_KEYS = {
    "title": "title", "заголовок страницы": "title",
    "description": "description", "описание": "description",
    "keywords": "keywords", "keyword": "keywords", "ключевые слова": "keywords",
    "h1": "h1", "заголовок": "h1",
}


@dataclass
class Parts:
    text: str
    full_text: str
    faq: list[dict[str, str]] = field(default_factory=list)
    seo: dict[str, str] = field(default_factory=dict)
    name: str = ""
    warnings: list[str] = field(default_factory=list)


@dataclass
class _Block:
    text: str
    level: int = 0  # 1..6 — заголовок `#`, 0 — абзац

    @property
    def is_heading(self) -> bool:
        return self.level > 0

    def bold_inner(self) -> str | None:
        t = self.text.strip()
        if "\n" in t:
            return None
        m = re.fullmatch(rf"{_BOLD}(.+?){_BOLD}", t)
        if m and "**" not in m.group(1) and "__" not in m.group(1):
            return m.group(1).strip()
        return None

    def title(self) -> str | None:
        """Текст заголовка: `#…` или абзац целиком жирный."""
        if self.is_heading:
            return _HEADING.match(self.text.strip()).group(2)
        return self.bold_inner()

    def heading_level(self) -> int:
        return self.level if self.is_heading else 2  # жирный абзац — как заголовок 2 уровня


def _blocks(markdown: str) -> list[_Block]:
    out: list[_Block] = []
    cur: list[str] = []
    fence = False

    def flush():
        if cur:
            out.append(_Block("\n".join(cur)))
            cur.clear()

    for line in markdown.split("\n"):
        if line.lstrip().startswith("```"):
            fence = not fence
            cur.append(line)
            continue
        if fence:
            cur.append(line)
            continue
        if not line.strip():
            flush()
            continue
        m = _HEADING.match(line)
        if m:
            flush()
            out.append(_Block(line.strip(), len(m.group(1))))
            continue
        cur.append(line)
    flush()
    return out


# ---------- SEO ----------

_KV = re.compile(rf"^{_BOLD}?\s*([^:*_|]{{1,40}}?)\s*{_BOLD}?\s*:\s*{_BOLD}?\s*(.*)$")


def _seo_entries(block: _Block) -> list[tuple[str, str | None]]:
    """Пары (ключ, значение); значение None — строка не вида «ключ: значение»."""
    if block.is_heading:
        return [(block.text, None)]
    lines = [ln.strip() for ln in block.text.split("\n") if ln.strip()]
    if lines and all(ln.startswith("|") for ln in lines):
        out: list[tuple[str, str | None]] = []
        for i, ln in enumerate(lines):
            cells = [c.strip() for c in ln.strip("|").split("|")]
            if all(re.fullmatch(r":?-+:?", c) for c in cells):
                continue
            if len(cells) < 2:
                out.append((ln, None))
                continue
            if i == 0 and _norm(cells[1]) in {"значение", "value", "содержание"}:
                continue
            out.append((re.sub(r"[*_]", "", cells[0]).strip(), cells[1]))
        return out
    out = []
    for ln in lines:
        m = _KV.match(ln)
        out.append((m.group(1).strip(), m.group(2).strip()) if m else (ln, None))
    return out


def _is_known(entries: list[tuple[str, str | None]]) -> bool:
    return bool(entries) and all(v is not None and _norm(k) in SEO_KEYS for k, v in entries)


def _headless_start(blocks: list[_Block], end: int, floor: int) -> int:
    """Начало подряд идущих блоков метатегов, оканчивающихся перед `end`."""
    s = end
    while s > floor and _is_known(_seo_entries(blocks[s - 1])):
        s -= 1
    return s


def _count_entries(blocks: list[_Block]) -> int:
    return sum(len(_seo_entries(b)) for b in blocks)


# ---------- FAQ ----------

def _strip_images(text: str) -> tuple[str, int]:
    n = len(_IMAGE.findall(text))
    return _IMAGE.sub("", text), n


_NUM = re.compile(r"^\d+[.)]\s+")
_Q_PREFIX = re.compile(rf"^{_BOLD}?\s*вопрос\s*{_BOLD}?\s*[:.]\s*{_BOLD}?\s*", re.I)
_A_PREFIX = re.compile(rf"^{_BOLD}?\s*ответ\s*{_BOLD}?\s*[:.]\s*{_BOLD}?\s*", re.I)
_LISTISH = re.compile(r"^(?:[-*+]\s|>|\||```)")


def _clean_question(q: str) -> str:
    q = re.sub(r"\*\*|__", "", q).strip()
    for _ in range(2):
        q = _NUM.sub("", q)
        q = re.sub(r"^вопрос\s*[:.]\s*", "", q, flags=re.I).strip()
    return q


def _classify(block: _Block) -> tuple[str, str] | None:
    """Блок как вопрос: (текст вопроса, начало ответа) или None — это ответ."""
    if block.is_heading:
        return _clean_question(block.title() or ""), ""
    t = block.text.strip()
    if _A_PREFIX.match(t):
        return None
    m = _Q_PREFIX.match(t)
    if m:
        rest = t[m.end():]
        parts = re.split(r"\n\s*(?=(?:\*\*|__)?\s*ответ\s*(?:\*\*|__)?\s*[:.])", rest, maxsplit=1, flags=re.I)
        return _clean_question(parts[0]), parts[1] if len(parts) > 1 else ""
    if block.bold_inner() is not None:
        return _clean_question(block.bold_inner()), ""
    m = re.match(rf"^{_BOLD}([^*_\n]+?\?)\s*{_BOLD}\s*(.*)$", t, re.S)
    if m:
        return _clean_question(m.group(1)), m.group(2).strip()
    if t.endswith("?") and "\n" not in t and not _LISTISH.match(t):
        return _clean_question(t), ""
    return None


def _parse_faq(blocks: list[_Block]) -> tuple[list[dict[str, str]], int] | None:
    """Пары вопрос — ответ и число вырезанных картинок; None — разобрать не удалось."""
    pairs: list[dict[str, str]] = []
    images = 0
    cur: dict | None = None
    for b in blocks:
        c = _classify(b)
        if c is not None:
            if cur is not None:
                pairs.append(cur)
            cur = {"question": c[0], "parts": [c[1]] if c[1] else []}
            continue
        if cur is None:
            return None  # текст до первого вопроса
        cur["parts"].append(_A_PREFIX.sub("", b.text.strip(), count=1))
    if cur is not None:
        pairs.append(cur)
    result = []
    for p in pairs:
        answer, n = _strip_images("\n\n".join(x for x in p["parts"] if x))
        images += n
        if n:
            answer = re.sub(r"(?<=\S)[ \t]{2,}", " ", answer)
        answer = re.sub(r"[ \t]+\n", "\n", answer)
        answer = re.sub(r"\n{3,}", "\n\n", answer).strip()
        if not p["question"] or not answer:
            return None
        result.append({"question": p["question"], "answer": answer})
    return (result, images) if result else None


# ---------- главная функция ----------

def split_article(markdown: str) -> Parts:
    markdown = markdown.replace("\r\n", "\n").replace("\r", "\n")
    blocks = _blocks(markdown)
    drop_both: set[int] = set()
    drop_text: set[int] = set()
    warnings: list[str] = []
    seo: dict[str, str] = {}
    name = ""

    # H1: первый `# …` до первого абзаца (абзацы только из картинок, например обложка, не считаются)
    for i, b in enumerate(blocks):
        if not b.is_heading:
            if re.fullmatch(r"(?:!\[[^\]]*\]\([^)]*\)\s*)+", b.text.strip()):
                continue
            break
        if b.level == 1:
            name = b.title() or ""
            drop_both.add(i)
            break

    faq_idx = None
    for i, b in enumerate(blocks):
        if i in drop_both:
            continue
        t = b.title()
        if t is not None and _norm(t) in FAQ_TITLES:
            faq_idx = i

    def take_seo(entries: list[tuple[str, str | None]]):
        for k, v in entries:
            if v:
                seo[SEO_KEYS[_norm(k)]] = v

    # SEO с заголовком (последний подходящий)
    seo_head = None
    for i, b in enumerate(blocks):
        t = b.title()
        if i not in drop_both and t is not None and _norm(t) in SEO_TITLES:
            seo_head = i
    seo_start = None  # начало блока SEO, который идёт после FAQ (граница FAQ)
    if seo_head is not None:
        level = blocks[seo_head].heading_level()
        end = len(blocks)
        for j in range(seo_head + 1, len(blocks)):
            if j == faq_idx or (blocks[j].is_heading and blocks[j].level <= level):
                end = j
                break
        entries = [e for b in blocks[seo_head + 1:end] for e in _seo_entries(b)]
        bad = next((k for k, v in entries if v is None or _norm(k) not in SEO_KEYS), None)
        if bad is not None:
            warnings.append(f'Блок метатегов не распознан: неизвестная строка "{bad}"')
        elif entries:
            take_seo(entries)
            drop_both.update(range(seo_head, end))
            seo_start = seo_head
    else:
        floor = (faq_idx + 1) if faq_idx is not None else 0
        s = _headless_start(blocks, len(blocks), floor)
        if s < len(blocks) and _count_entries(blocks[s:]) >= 2:
            for b in blocks[s:]:
                take_seo(_seo_entries(b))
            drop_both.update(range(s, len(blocks)))
            seo_start = s
        if faq_idx is not None:
            s = _headless_start(blocks, faq_idx, 0)
            if s < faq_idx and _count_entries(blocks[s:faq_idx]) >= 2:
                for b in blocks[s:faq_idx]:
                    take_seo(_seo_entries(b))
                drop_both.update(range(s, faq_idx))

    # FAQ
    faq: list[dict[str, str]] = []
    if faq_idx is not None:
        fl = blocks[faq_idx].heading_level()
        end = len(blocks)
        for j in range(faq_idx + 1, len(blocks)):
            b = blocks[j]
            if j in drop_both and seo_start is not None and j >= seo_start:
                end = j
                break
            if b.is_heading and b.level <= fl and not (b.title() or "").rstrip().endswith("?"):
                end = j
                break
        body = [(j, blocks[j]) for j in range(faq_idx + 1, end) if j not in drop_both]
        parsed = _parse_faq([b for _, b in body])
        if parsed is None:
            warnings.append(FAQ_WARNING)
        else:
            faq, images = parsed
            drop_text.update([faq_idx] + [j for j, _ in body])
            if images:
                warnings.append(f"Картинки в ответах FAQ не переносятся: {images}")

    if not drop_both and not drop_text:
        return Parts(markdown, markdown, faq, seo, name, warnings)

    def join(skip: set[int]) -> str:
        kept = [b.text for i, b in enumerate(blocks) if i not in skip]
        return "\n\n".join(kept) + "\n" if kept else ""

    return Parts(join(drop_both | drop_text), join(drop_both), faq, seo, name, warnings)

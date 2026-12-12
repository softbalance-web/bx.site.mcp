"""article_parts.split_article: H1, блок SEO и FAQ — чистый разбор Markdown."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from article_parts import split_article  # noqa: E402

FAQ_HEADINGS = [
    "## FAQ",
    "## Вопрос-ответ",
    "### Часто задаваемые вопросы:",
    "**Частые вопросы**",
    "## Вопросы и ответы",
    "## **FAQ**",
    "## Вопрос — ответ",
]


@pytest.mark.parametrize("h", FAQ_HEADINGS)
def test_faq_heading_variants(h):
    p = split_article(f"# Заголовок\n\nТекст.\n\n{h}\n\n### Сколько стоит?\n\nОт 1000 ₽.\n")
    assert p.faq == [{"question": "Сколько стоит?", "answer": "От 1000 ₽."}]
    assert "Сколько стоит" not in p.text and "Сколько стоит" in p.full_text
    assert p.warnings == []


@pytest.mark.parametrize("q", ["**Можно ли?**", "Вопрос: Можно ли", "**Вопрос:** Можно ли", "1. Можно ли?", "2) Можно ли?", "Можно ли?"])
def test_faq_question_forms(q):
    p = split_article(f"Текст.\n\n## FAQ\n\n{q}\n\nДа.\n")
    assert len(p.faq) == 1
    assert p.faq[0]["question"].rstrip("?") == "Можно ли"
    assert p.faq[0]["answer"] == "Да."


def test_faq_answer_prefix_stripped():
    p = split_article("Текст.\n\n## FAQ\n\nВопрос: Можно ли?\n\nОтвет: Да.\n")
    assert p.faq == [{"question": "Можно ли?", "answer": "Да."}]


def test_faq_multi_paragraph_answer():
    p = split_article("Текст.\n\n## FAQ\n\n### Можно ли?\n\nДа.\n\n- пункт 1\n- пункт 2\n\n### Второй?\n\nНет.\n")
    assert p.faq[0] == {"question": "Можно ли?", "answer": "Да.\n\n- пункт 1\n- пункт 2"}
    assert p.faq[1] == {"question": "Второй?", "answer": "Нет."}


def test_faq_bold_question_inline_answer():
    p = split_article("Текст.\n\n## FAQ\n\n**Можно ли перенести базу?** Да, бесплатно.\n")
    assert p.faq == [{"question": "Можно ли перенести базу?", "answer": "Да, бесплатно."}]


def test_faq_last_heading_wins_and_boundary():
    src = "## FAQ\n\nинтро?\n\nОтвет.\n\n## Текст\n\nХвост.\n\n## FAQ\n\n### Q?\n\nA.\n\n## Заключение\n\nКонец.\n"
    p = split_article(src)
    assert p.faq == [{"question": "Q?", "answer": "A."}]
    assert "Конец." in p.text and "Q?" not in p.text and "интро?" in p.text


def test_faq_heading_must_match_whole():
    p = split_article("## Что такое FAQ-страница\n\nТекст?\n\nОтвет.\n")
    assert p.faq == [] and p.warnings == []


def test_faq_unparsed_kept_with_warning():
    p = split_article("Текст.\n\n## FAQ\n\nПросто абзац без вопросов.\n")
    assert p.faq == [] and "Просто абзац" in p.text and "Просто абзац" in p.full_text
    assert p.warnings == ["Раздел FAQ найден, но не разобран на пары вопрос — ответ: проверьте оформление в документе."]


def test_faq_question_without_answer_kept_with_warning():
    p = split_article("Текст.\n\n## FAQ\n\n### Q1?\n\nA1.\n\n### Q2?\n")
    assert p.faq == [] and "Q1?" in p.text and len(p.warnings) == 1


def test_faq_images_removed_with_warning():
    p = split_article("Текст.\n\n## FAQ\n\n### Q?\n\nОтвет ![x](http://a/b.png) и ![](c.png)\n\n![z](d.png)\n")
    assert p.faq == [{"question": "Q?", "answer": "Ответ и"}]
    assert "Картинки в ответах FAQ не переносятся: 3" in p.warnings


def test_seo_lines_and_russian_keys():
    p = split_article("Текст.\n\n## Метатеги\n\nTitle: Т\n\n**Описание:** Д\n\nКлючевые слова: к1, к2\n\nH1: Заголовок H1\n")
    assert p.seo == {"title": "Т", "description": "Д", "keywords": "к1, к2", "h1": "Заголовок H1"}
    assert "Метатеги" not in p.text and "Метатеги" not in p.full_text
    assert p.text.strip() == "Текст."


@pytest.mark.parametrize("h", ["SEO", "Мета-теги", "SEO-метатеги", "**Метатеги**"])
def test_seo_heading_variants(h):
    p = split_article(f"Текст.\n\n## {h}\n\ntitle: Т\n\ndescription: Д\n")
    assert p.seo == {"title": "Т", "description": "Д"}
    assert p.text.strip() == "Текст."


def test_seo_consecutive_lines_in_one_paragraph():
    p = split_article("Текст.\n\nSEO\n\ntitle: Т\ndescription: Д\nkeywords: к\n".replace("\nSEO\n", "\n## SEO\n"))
    assert p.seo == {"title": "Т", "description": "Д", "keywords": "к"}


def test_seo_table():
    src = "Текст.\n\n## SEO\n\n| Поле | Значение |\n| --- | --- |\n| Title | Т |\n| **Описание** | Д |\n| Ключевые слова | к1, к2 |\n| Заголовок | Н |\n"
    p = split_article(src)
    assert p.seo == {"title": "Т", "description": "Д", "keywords": "к1, к2", "h1": "Н"}
    assert "Поле" not in p.text and "Поле" not in p.full_text


def test_seo_without_heading_at_end():
    p = split_article("Текст.\n\ntitle: Т\n\ndescription: Д\n")
    assert p.seo == {"title": "Т", "description": "Д"}
    assert p.text.strip() == "Текст."


def test_seo_before_and_after_faq():
    faq = "## FAQ\n\n### Q?\n\nA.\n"
    seo = "## SEO\n\nTitle: Т\n\nDescription: Д\n"
    for src in (f"Текст.\n\n{faq}\n{seo}", f"Текст.\n\n{seo}\n{faq}"):
        p = split_article(src)
        assert p.faq == [{"question": "Q?", "answer": "A."}]
        assert p.seo == {"title": "Т", "description": "Д"}
        assert p.text.strip() == "Текст."
        assert "Q?" in p.full_text and "SEO" not in p.full_text and "Title" not in p.full_text


def test_seo_before_and_after_faq_headless():
    faq = "## FAQ\n\n### Q?\n\nA.\n"
    for src in (f"Текст.\n\n{faq}\nTitle: Т\n\nDescription: Д\n", f"Текст.\n\nTitle: Т\n\nDescription: Д\n\n{faq}"):
        p = split_article(src)
        assert p.faq == [{"question": "Q?", "answer": "A."}]
        assert p.seo == {"title": "Т", "description": "Д"}
        assert p.text.strip() == "Текст."


def test_seo_empty_value_skipped():
    p = split_article("Текст.\n\n## SEO\n\nTitle: Т\n\nKeywords:\n")
    assert p.seo == {"title": "Т"}
    assert "Keywords" not in p.text


def test_seo_unknown_key_kept():
    src = "Текст.\n\n## SEO\n\nTitle: Т\n\nАвтор: Иван\n"
    p = split_article(src)
    assert p.seo == {}
    assert "Автор: Иван" in p.text and "Title: Т" in p.text
    assert p.warnings == ['Блок метатегов не распознан: неизвестная строка "Автор"']


def test_h1_to_name_not_seo():
    p = split_article("# Аренда 1С\n\nТекст.\n")
    assert p.name == "Аренда 1С" and "h1" not in p.seo and "# Аренда 1С" not in p.text
    assert "# Аренда 1С" not in p.full_text


def test_second_h1_stays():
    p = split_article("# Один\n\nТекст.\n\n# Два\n\nЕщё.\n")
    assert p.name == "Один" and "# Два" in p.text


def test_plain_article_unchanged():
    src = "Текст без заголовков.\n\n## Раздел\n\nЕщё.\n"
    p = split_article(src)
    assert p.text == src and p.full_text == src and p.faq == [] and p.seo == {} and p.name == ""
    assert p.warnings == []


def test_h1_trailing_hash_kept():
    p = split_article("# Язык C#\n\nТекст.\n\n## C#\n\nЕщё.\n")
    assert p.name == "Язык C#"
    assert "## C#" in p.text


def test_heading_closing_hashes_stripped():
    assert split_article("# Заголовок #\n\nТекст.\n").name == "Заголовок"


def test_crlf_input():
    src = "# Тема\r\n\r\nТекст.\r\n\r\n## FAQ\r\n\r\n### Q?\r\n\r\nA.\r\n\r\n## SEO\r\n\r\nTitle: Т\r\n\r\nDescription: Д\r\n"
    p = split_article(src)
    assert p.name == "Тема" and p.faq == [{"question": "Q?", "answer": "A."}]
    assert p.seo == {"title": "Т", "description": "Д"}
    assert "\r" not in p.text and "\r" not in p.full_text
    assert p.text == "Текст.\n"


def test_headless_single_key_stays_in_text():
    src = "Текст.\n\nОписание: просто фраза в конце.\n"
    p = split_article(src)
    assert p.seo == {} and p.text == src and p.warnings == []


def test_headed_single_key_is_cut():
    p = split_article("Текст.\n\n## SEO\n\nTitle: Т\n")
    assert p.seo == {"title": "Т"} and p.text == "Текст.\n"


def test_h1_only_exact():
    p = split_article("# Заголовок\n\nАбзац 1.\n\n## Раздел\n\nАбзац 2.\n")
    assert p.text == p.full_text == "Абзац 1.\n\n## Раздел\n\nАбзац 2.\n"


def test_h1_after_leading_cover_image():
    p = split_article("![обложка](https://x/c.jpg)\n\n# Заголовок\n\nТекст.\n")
    assert p.name == "Заголовок" and "# Заголовок" not in p.text and "![обложка]" in p.text

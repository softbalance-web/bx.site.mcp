#!/usr/bin/env python3
"""Готовит статью к публикации.

Markdown оставляется как есть. Word, PDF, PowerPoint, Excel и HTML переводит в Markdown программа markitdown
(её ставит установщик bx.site.mcp); встроенные фото сохраняются рядом и затем уходят на сайт в медиабиблиотеку.
Картинки из PDF markitdown не отдаёт — в выводе предупреждение.
Оригиналы не переписывает. Печатает путь к новому Markdown.
С --draft только готовит <имя>.draft.md для правки автором (фото уже на сайте) и ничего не публикует.
"""

from __future__ import annotations

import argparse
import base64
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from article_parts import split_article

MAX_SIDE = 2000
TARGET_BYTES = 2_000_000
# Модуль сайта пропускает 12 загрузок в минуту с IP: при 429 ждём Retry-After (или RETRY_WAIT) и повторяем
UPLOAD_ATTEMPTS = 4
RETRY_WAIT = 30
RETRY_WAIT_MAX = 90
TRANSLIT = dict(zip(
    "абвгдеёжзийклмнопрстуфхцчшщъыьэюя",
    ["a", "b", "v", "g", "d", "e", "e", "zh", "z", "i", "y", "k", "l", "m", "n", "o", "p", "r", "s", "t", "u", "f",
     "kh", "ts", "ch", "sh", "shch", "", "y", "", "e", "yu", "ya"],
))
IMAGE_RE = re.compile(
    r"!\[([^\]]*)\]\(\s*(<[^>]+>|[^)\s]+)(?:\s+([\"'])(.*?)\3)?\s*\)"
)

try:
    from PIL import Image, ImageOps
except ImportError:
    Image = None  # type: ignore[misc, assignment]
    ImageOps = None  # type: ignore[misc, assignment]


def fail(message: str) -> None:
    print(message, file=sys.stderr)
    raise SystemExit(1)


def is_remote(url: str) -> bool:
    value = url.strip().lower()
    return value.startswith(("http://", "https://", "data:"))


def strip_angle(url: str) -> str:
    value = url.strip()
    if value.startswith("<") and value.endswith(">"):
        return value[1:-1].strip()
    return value


def ascii_name(stem: str) -> str:
    """Имя для X-File-Name: заголовок HTTP принимает только latin-1, сервер всё равно оставляет [a-zA-Z0-9_-]."""
    out = []
    for char in stem:
        lower = char.lower()
        if lower in TRANSLIT:
            latin = TRANSLIT[lower]
            out.append(latin.capitalize() if char != lower else latin)
        else:
            out.append(char)
    name = re.sub(r"[^A-Za-z0-9_-]+", "-", "".join(out)).strip("-")
    return name[:80] or "image"


def fit(image: Image.Image, side: int) -> Image.Image:
    width, height = image.size
    longest = max(width, height)
    if longest <= side:
        return image
    scale = side / longest
    return image.resize((max(1, int(width * scale)), max(1, int(height * scale))), Image.Resampling.LANCZOS)


def encode(image: Image.Image) -> tuple[bytes, str, str]:
    has_alpha = image.mode in ("RGBA", "LA") or (image.mode == "P" and "transparency" in image.info)
    if has_alpha:
        current = fit(image.convert("RGBA"), MAX_SIDE)
        for side in (MAX_SIDE, 1600, 1200):
            current = fit(image.convert("RGBA"), side)
            buffer = io.BytesIO()
            current.save(buffer, format="PNG", optimize=True)
            data = buffer.getvalue()
            if len(data) <= TARGET_BYTES:
                return data, "image/png", ".png"
        fail("PNG после уменьшения всё ещё больше 2 МБ.")
    rgb = fit(image.convert("RGB"), MAX_SIDE)
    for side in (MAX_SIDE, 1600, 1200):
        rgb = fit(image.convert("RGB"), side)
        for quality in (80, 70, 60):
            buffer = io.BytesIO()
            rgb.save(buffer, format="JPEG", quality=quality, optimize=True)
            data = buffer.getvalue()
            if len(data) <= TARGET_BYTES:
                return data, "image/jpeg", ".jpg"
    fail("JPEG после уменьшения всё ещё больше 2 МБ.")
    return b"", "", ""


def prepare_bytes(path: Path) -> tuple[bytes, str, str]:
    if Image is None:
        fail("Нужен Pillow: pip install -r requirements.txt")
    with Image.open(path) as image:
        if path.suffix.lower() == ".gif" or image.format == "GIF":
            fail(f"{path.name} — GIF не принимается, нужен jpeg, png или webp.")
        if getattr(image, "is_animated", False):
            data = path.read_bytes()
            if len(data) > TARGET_BYTES:
                fail(f"{path.name} — анимированный файл больше 2 МБ, уменьшение не делаем.")
            return data, "image/webp", ".webp"
        # фото с телефона: поворот хранится в EXIF, а при пересжатии EXIF теряется — поворачиваем пиксели
        return encode(ImageOps.exif_transpose(image))


HOME_DIR = Path.home() / ".bx-site-mcp"


def load_config() -> dict:
    """Сайты: файл из SB_REMOTE_AI_CONFIG, иначе ~/.bx-site-mcp/sites.json (его ведёт установщик bx.site.mcp)."""
    path = os.environ.get("SB_REMOTE_AI_CONFIG", "").strip()
    file = Path(path) if path != "" else HOME_DIR / "sites.json"
    if not file.is_file():
        fail(f"Нет настроек сайтов {file}: запустите установщик bx.site.mcp или задайте SB_REMOTE_AI_CONFIG.")
    try:
        data = json.loads(file.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        fail(f"Файл настроек {file} — не JSON.")
    if not isinstance(data, dict) or not isinstance(data.get("sites"), dict):
        fail("В настройках нужен объект sites.")
    return data


def env_file_token(name: str) -> str:
    """Токен из ~/.bx-site-mcp/env (строки ИМЯ=значение, Linux-хранилище установщика); нет — пустая строка."""
    file = HOME_DIR / "env"
    if not file.is_file():
        return ""
    for line in file.read_text(encoding="utf-8").splitlines():
        key, sep, value = line.partition("=")
        if sep and key.strip() == name:
            return value.strip()
    return ""


def site_account(config: dict, host: str) -> dict[str, str]:
    """Сайт из настроек по ключу --site.

    Свои uploadUrl и tokenEnv у каждого сайта (sites.<ключ>), старый формат — общий uploadUrl и token в файле.
    Токен из переменной окружения tokenEnv: та же переменная, на которую ссылается MCP-запись сайта.
    """
    name = host.strip().lower()
    if name.startswith("www."):
        name = name[4:]
    entry = config["sites"].get(name)
    if not isinstance(entry, dict):
        known = ", ".join(sorted(str(key) for key in config["sites"]))
        fail(f"В настройках нет сайта {name}. Есть: {known}")
    token_env = str(entry.get("tokenEnv", "")).strip()
    if token_env != "":
        token = os.environ.get(token_env, "").strip() or env_file_token(token_env)
        if token == "":
            fail(f"Для {name} нет токена: ни переменной окружения {token_env}, ни строки {token_env}= в {HOME_DIR / 'env'}.")
    else:
        token = str(entry.get("token", "")).strip()
        if token == "":
            fail(f"Для {name} нужен tokenEnv (имя переменной окружения с токеном) или token.")
    # токен уходит в заголовок HTTP: перевод строки или кириллица внутри дали бы трассировку с токеном в выводе
    if not re.fullmatch(r"[\x21-\x7e]+", token):
        where = f"переменной {token_env}" if token_env != "" else "поле token файла настроек"
        fail(f"Токен сайта {name} в {where} содержит недопустимые символы (пробел, перевод строки, кириллицу). Вставьте токен заново одной строкой.")
    upload = str(entry.get("uploadUrl") or config.get("uploadUrl") or "").strip()
    if upload == "":
        fail(f"Для {name} нужен uploadUrl, например https://sbarenda.ru/mcp/upload/")
    return {
        "host": name,
        "title": str(entry.get("title") or name).strip(),
        "token": token,
        "upload": upload,
    }


def upload(data: bytes, name: str, content_type: str, account: dict) -> str:
    headers = {
        "X-Remote-Ai-Token": account["token"],
        "Content-Type": content_type,
        "X-File-Name": name,
    }
    request = urllib.request.Request(
        account["upload"],
        data=data,
        method="POST",
        headers=headers,
    )
    payload: object = None
    for attempt in range(1, UPLOAD_ATTEMPTS + 1):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                payload = json.loads(response.read().decode("utf-8"))
            break
        except urllib.error.HTTPError as error:
            detail = error.read().decode("utf-8", errors="replace")
            if error.code == 429 and attempt < UPLOAD_ATTEMPTS:
                wait = retry_wait(error.headers.get("Retry-After"))
                print(f"Сайт ограничил частоту загрузок (429), повтор {name} через {wait} с.", file=sys.stderr)
                time.sleep(wait)
                continue
            fail(f"Загрузка {name} вернула {error.code}: {detail}")
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            fail(f"Загрузка {name} не удалась: {getattr(error, 'reason', error)}")
        except json.JSONDecodeError:
            fail(f"Сайт ответил не JSON на загрузку {name}.")
    if not isinstance(payload, dict):
        fail(f"В ответе нет https-ссылки для {name}.")
    remote = payload.get("url")
    if not isinstance(remote, str) or not remote.startswith("https://"):
        fail(f"В ответе нет https-ссылки для {name}.")
    # модуль 1.6.0 сообщает, на какой сайт ушла картинка
    if isinstance(payload.get("site"), str):
        account["answered_site"] = payload["site"]
        account["answered_prod"] = payload.get("prod") is True
    return remote


def retry_wait(header: str | None) -> int:
    try:
        seconds = int(str(header).strip())
    except ValueError:
        seconds = RETRY_WAIT
    return max(1, min(seconds, RETRY_WAIT_MAX))


def rewrite(markdown: str, root: Path, account: dict[str, str]) -> tuple[str, list[dict[str, str]]]:
    done: dict[str, str] = {}
    images: list[dict[str, str]] = []

    def replace(match: re.Match[str]) -> str:
        alt = match.group(1)
        raw = strip_angle(match.group(2))
        quote = match.group(3) or ""
        title = match.group(4)
        if is_remote(raw):
            return match.group(0)
        local = (root / raw).resolve()
        if not local.is_file():
            fail(f"Нет файла картинки: {raw}")
        key = str(local)
        if key not in done:
            data, content_type, suffix = prepare_bytes(local)
            name = f"{ascii_name(local.stem)}{suffix}"
            done[key] = upload(data, name, content_type, account)
            images.append({"local": raw, "url": done[key]})
        title_part = f" {quote}{title}{quote}" if title is not None else ""
        return f"![{alt}]({done[key]}{title_part})"

    return IMAGE_RE.sub(replace, markdown), images


CONVERTED = {".docx", ".pdf", ".pptx", ".xlsx", ".html", ".htm"}
DATA_IMAGE = re.compile(r"!\[([^\]]*)\]\(data:image/([a-zA-Z0-9.+-]+);base64,([A-Za-z0-9+/=\s]*)\)")


def markitdown_command() -> list[str] | None:
    """Команда markitdown: BX_MARKITDOWN (для тестов), иначе в PATH, иначе ~/.local/bin (там её ставит uv tool)."""
    custom = os.environ.get("BX_MARKITDOWN", "").strip()
    if custom:
        return shlex.split(custom, posix=os.name != "nt")
    found = shutil.which("markitdown")
    if found:
        return [found]
    local = Path.home() / ".local" / "bin" / ("markitdown.exe" if os.name == "nt" else "markitdown")
    return [str(local)] if local.is_file() else None


def source_markdown(article: Path) -> tuple[str, list[str]]:
    """Текст статьи в Markdown и предупреждения для автора."""
    suffix = article.suffix.lower()
    if suffix == ".md":
        return article.read_text(encoding="utf-8"), []
    if suffix == ".doc":
        fail("Старый формат .doc не читается. Сохраните документ как .docx.")
    if suffix not in CONVERTED:
        fail("Нужен файл .md, .docx, .pdf, .pptx, .xlsx или .html.")
    text, warnings = convert(article)
    if suffix == ".pdf":
        warnings.append("Картинки из PDF не переносятся (markitdown берёт только текст) — добавьте их в статью вручную.")
    return text, warnings


def convert(article: Path) -> tuple[str, list[str]]:
    command = markitdown_command()
    if command is None:
        fail("Не найден markitdown (перевод документов в Markdown). Запустите установщик bx.site.mcp ещё раз — он его поставит.")
    try:
        result = subprocess.run([*command, "--keep-data-uris", str(article)], capture_output=True, timeout=600)
    except (OSError, subprocess.SubprocessError) as error:
        fail(f"markitdown не запустился: {error}. Запустите установщик bx.site.mcp ещё раз.")
    if result.returncode != 0:
        message = result.stderr.decode("utf-8", "replace").strip().splitlines()
        fail(f"markitdown не смог прочитать {article.name}: {message[-1] if message else 'ошибка'}")
    text = result.stdout.decode("utf-8", "replace")
    text, warnings = save_data_images(text, article)
    if text.strip() == "":
        fail(f"В {article.name} нет текста.")
    return text.strip() + "\n", warnings


def save_data_images(text: str, article: Path) -> tuple[str, list[str]]:
    """Картинки base64 из вывода markitdown → файлы в <имя>.media/ и относительные ссылки (дальше их грузит rewrite)."""
    warnings: list[str] = []
    index = 0
    folder: Path | None = None

    def replace(match: re.Match[str]) -> str:
        nonlocal index, folder
        alt, kind = match.group(1), match.group(2).lower()
        ext = {"jpeg": "jpg", "jpg": "jpg", "png": "png", "webp": "webp", "gif": "gif"}.get(kind)
        if ext is None:
            warnings.append(f"Картинка формата {kind} пропущена — добавьте её вручную.")
            return ""
        try:
            data = base64.b64decode(re.sub(r"\s+", "", match.group(3)), validate=True)
        except ValueError:
            warnings.append("Повреждённая картинка в документе пропущена.")
            return ""
        folder = folder or media_dir(article)
        index += 1
        name = f"doc-{index}.{ext}"
        (folder / name).write_bytes(data)
        return f"![{alt}]({article.stem}.media/{name})"

    return DATA_IMAGE.sub(replace, text), warnings


def media_dir(article: Path) -> Path:
    folder = article.parent / f"{article.stem}.media"
    folder.mkdir(exist_ok=True)
    return folder


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--site", required=True, help="Ключ сайта (имя MCP-записи), например sbarenda")
    parser.add_argument("--draft", action="store_true",
                        help="Только подготовить Markdown для правки: фото загрузить, файл <имя>.draft.md отдать автору, не публиковать")
    parser.add_argument("article", type=Path)
    args = parser.parse_args()
    article = args.article.resolve()
    if not article.is_file():
        fail(f"Нет файла {article}")
    account = site_account(load_config(), args.site)
    source, warnings = source_markdown(article)
    text, images = rewrite(source, article.parent, account)
    if args.draft:
        write_draft(article, text, images, warnings, account)
        return
    parts = split_article(text)
    target = article.with_name(f"{article.stem}.cloud.md")
    target.write_text(parts.text, encoding="utf-8")
    full = article.with_name(f"{article.stem}.cloud.full.md")
    full.write_text(parts.full_text, encoding="utf-8")
    count = image_count(parts.text)
    print(json.dumps({
        "markdown": str(target),
        "images": images,
        "imageCount": count,
        "site": account.get("answered_site", account["title"]),
        "prod": account.get("answered_prod"),
        "warnings": warnings + parts.warnings,
        "faq": parts.faq,
        "seo": parts.seo,
        "name": parts.name,
        "fullMarkdown": str(full),
        "next": next_step(target, count, parts, full),
    }, ensure_ascii=False))


def write_draft(article: Path, text: str, images: list[dict[str, str]], warnings: list[str], account: dict) -> None:
    """Черновик для правки автором: весь текст (заголовок, FAQ, SEO — как в документе), фото уже на сайте.

    Ничего не публикует. Позже этот же файл публикуется обычным запуском скрипта (без --draft):
    ссылки https скрипт не трогает, разделы FAQ и SEO разберёт тогда.
    """
    target = article.with_name(f"{article.stem}.draft.md")
    target.write_text(text, encoding="utf-8")
    parts = split_article(text)
    count = image_count(text)
    print(json.dumps({
        "draft": str(target),
        "images": images,
        "imageCount": count,
        "site": account.get("answered_site", account["title"]),
        "prod": account.get("answered_prod"),
        "warnings": warnings + parts.warnings,
        "name": parts.name,
        "faqCount": len(parts.faq),
        "seo": parts.seo,
        "next": draft_step(target, count),
    }, ensure_ascii=False))


def draft_step(target: Path, count: int) -> str:
    """Что сказать автору после черновика: модели читают вывод скрипта внимательнее, чем навык."""
    photos = (
        f"Фото ({count}) уже загружены в медиабиблиотеку сайта, в файле — их ссылки; ссылки не менять, "
        "иначе фото не найдутся. Подпись под фото: ![описание для поиска](ссылка \"Подпись под фото\") — "
        "описание в квадратных скобках (alt), подпись в кавычках (title). "
        if count
        else "Фото в статье нет. "
    )
    return (
        f"НЕ публикуй статью на сайт. Отдай автору файл {target} (путь и, если клиент умеет, ссылку на файл) "
        "и перечисли кратко, что можно поправить: заголовок статьи — строка `# …`, подзаголовки — `## …`, "
        f"разделы `## FAQ` и `## SEO` в конце. {photos}"
        f"Когда автор попросит опубликовать — запусти скрипт без --draft на файле {target.name} и публикуй как обычно."
    )


def image_count(text: str) -> int:
    """Картинки Markdown в готовом тексте: столько же должно оказаться в статье на сайте."""
    return len(IMAGE_RE.findall(text))


def next_step(target: Path, count: int, parts, full: Path) -> str:
    """Обязательный следующий шаг для агента: модели читают вывод скрипта внимательнее, чем навык."""
    photos = (
        f"Картинок в тексте: {count} — все обязательны, ни одну не убирать и не заменять описанием. "
        f"После записи проверь, что картинок в статье на сайте столько же ({count}); меньше — обнови статью полным текстом файла."
        if count
        else "Картинок в статье нет."
    )
    extra = (
        " Передай `faq` и `seo` из этого вывода как есть (пустой `faq` не передавай). "
        + (
            "`name` — в `NAME` (создание: параметр `name`, обновление: `fields.NAME`). "
            if parts.name
            else "Заголовка (H1) в документе нет, `name` пуст: при создании сам выбери название по тексту, "
            "при обновлении `NAME` не передавай. "
        )
        + "При обновлении не передавай "
        "`DETAIL_PICTURE`/`PREVIEW_PICTURE`, если пользователь прямо не просил сменить обложку."
    )
    if parts.faq:
        extra += (
            f" Если в ответе сайта нет строки `FAQ: записано` — обнови `DETAIL_TEXT` полным текстом файла {full.name}."
        )
    return (
        f"Отправь на сайт полный текст файла {target.name} без сокращений и правок "
        f"(detailText, detailTextType=md; для существующей статьи — DETAIL_TEXT и DETAIL_TEXT_TYPE=md). {photos}{extra}"
    )


if __name__ == "__main__":
    main()

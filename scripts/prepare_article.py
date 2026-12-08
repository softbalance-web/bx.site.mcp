#!/usr/bin/env python3
"""Готовит статью к публикации.

Markdown оставляется как есть. Word (.docx) и PDF превращаются в Markdown:
текст забирается из файла, встроенные фото сохраняются рядом и затем уходят на сайт в медиабиблиотеку.
Оригиналы не переписывает. Печатает путь к новому Markdown.
"""

from __future__ import annotations

import argparse
import io
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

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


def source_markdown(article: Path) -> str:
    suffix = article.suffix.lower()
    if suffix == ".md":
        return article.read_text(encoding="utf-8")
    if suffix == ".docx":
        return docx_to_markdown(article)
    if suffix == ".pdf":
        return pdf_to_markdown(article)
    if suffix == ".doc":
        fail("Старый формат .doc не читается. Сохраните документ как .docx.")
    fail("Нужен файл .md, .docx или .pdf.")
    return ""


def media_dir(article: Path) -> Path:
    folder = article.parent / f"{article.stem}.media"
    folder.mkdir(exist_ok=True)
    return folder


def docx_to_markdown(article: Path) -> str:
    try:
        import mammoth
    except ImportError:
        fail("Нужен mammoth: pip install -r requirements.txt")
    folder = media_dir(article)
    index = 0

    def convert_image(image: object) -> dict[str, str]:
        nonlocal index
        content_type = str(getattr(image, "content_type", "image/png"))
        ext = content_type.split("/")[-1].lower()
        if ext in ("x-emf", "x-wmf", "emf", "wmf"):
            return {}
        if ext == "jpeg":
            ext = "jpg"
        index += 1
        name = f"word-{index}.{ext}"
        with image.open() as handle:  # type: ignore[attr-defined]
            (folder / name).write_bytes(handle.read())
        return {"src": f"{article.stem}.media/{name}"}

    with article.open("rb") as handle:
        result = mammoth.convert_to_markdown(handle, convert_image=mammoth.images.img_element(convert_image))
    text = str(result.value).strip()
    if text == "":
        fail(f"В {article.name} нет текста.")
    return text + "\n"


def pdf_to_markdown(article: Path) -> str:
    try:
        import pymupdf
    except ImportError:
        fail("Нужен pymupdf: pip install -r requirements.txt")
    folder = media_dir(article)
    document = pymupdf.open(article)
    parts: list[str] = []
    index = 0
    for page in document:
        blocks = page.get_text("dict")["blocks"]
        blocks.sort(key=lambda block: (block["bbox"][1], block["bbox"][0]))
        for block in blocks:
            if block.get("type") == 0:
                paragraph = pdf_paragraph(block)
                if paragraph:
                    parts.append(paragraph)
            elif block.get("type") == 1:
                saved = save_pdf_image(block, folder, index + 1, article.stem)
                if saved:
                    index += 1
                    parts.append(saved)
    document.close()
    text = "\n\n".join(parts).strip()
    if text == "":
        fail(f"В {article.name} нет текста и картинок.")
    return text + "\n"


def pdf_paragraph(block: dict) -> str:
    lines: list[str] = []
    sizes: list[float] = []
    for line in block.get("lines", []):
        pieces: list[str] = []
        for span in line.get("spans", []):
            pieces.append(str(span.get("text", "")))
            sizes.append(float(span.get("size", 0)))
        line_text = "".join(pieces).strip()
        if line_text:
            lines.append(line_text)
    text = " ".join(lines).strip()
    if text == "":
        return ""
    average = sum(sizes) / len(sizes) if sizes else 0
    if average >= 16 and len(text) <= 160:
        return f"## {text}"
    return text


def save_pdf_image(block: dict, folder: Path, index: int, stem: str) -> str:
    data = block.get("image")
    if not isinstance(data, (bytes, bytearray)) or len(data) < 4096:
        return ""
    width = int(block.get("width") or 0)
    height = int(block.get("height") or 0)
    if 0 < width < 64 and 0 < height < 64:
        return ""
    ext = str(block.get("ext") or "png").lower()
    if ext == "jpeg":
        ext = "jpg"
    if ext == "gif" or ext not in ("jpg", "png", "webp"):
        return ""
    name = f"pdf-{index}.{ext}"
    (folder / name).write_bytes(bytes(data))
    return f"![]({stem}.media/{name})"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--site", required=True, help="Ключ сайта (имя MCP-записи), например sbarenda")
    parser.add_argument("article", type=Path)
    args = parser.parse_args()
    article = args.article.resolve()
    if not article.is_file():
        fail(f"Нет файла {article}")
    account = site_account(load_config(), args.site)
    text, images = rewrite(source_markdown(article), article.parent, account)
    target = article.with_name(f"{article.stem}.cloud.md")
    target.write_text(text, encoding="utf-8")
    print(json.dumps({
        "markdown": str(target),
        "images": images,
        "site": account.get("answered_site", account["title"]),
        "prod": account.get("answered_prod"),
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()

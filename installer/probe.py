"""Проверка токена на сайте: initialize и список инфоблоков через MCP модуля softbalance.remote.ai."""
import http.client
import json
import re
import time
import urllib.request
from dataclasses import dataclass, field
from urllib.error import HTTPError, URLError

from installer import VERSION

MIN_MODULE = (1, 6, 0)
USER_REQUEST = "Проверка подключения установщиком bx.site.mcp"
TOKEN_RE = re.compile(r"[\x21-\x7e]+")


class ProbeError(Exception):
    """Ошибка проверки сайта: текст для пользователя (без токена)."""


@dataclass
class SiteInfo:
    title: str
    prod: bool
    version: str
    iblocks: list[str] = field(default_factory=list)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Не идти за перенаправлением: urllib превратил бы POST в GET и унёс заголовок с токеном на другой адрес."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_opener = urllib.request.build_opener(_NoRedirect)


def _http_post(url: str, headers: dict[str, str], body: str) -> tuple[int, str, str]:
    request = urllib.request.Request(url, data=body.encode("utf-8"), headers=headers, method="POST")
    try:
        with _opener.open(request, timeout=20) as response:
            return response.status, response.headers.get("Content-Type", ""), response.read().decode("utf-8", "replace")
    except HTTPError as error:
        if 300 <= error.code < 400:
            location = error.headers.get("Location", "") if error.headers else ""
            raise ProbeError(f"Сайт перенаправляет запрос на {location or 'другой адрес'}. Укажите в установщике этот адрес.") from None
        return error.code, error.headers.get("Content-Type", "") if error.headers else "", error.read().decode("utf-8", "replace")


def _payload(status: int, content_type: str, text: str) -> dict:
    """JSON-RPC из ответа (обычный JSON или text/event-stream); иначе ProbeError с кодом HTTP."""
    raw = text
    if "text/event-stream" in content_type.lower():
        lines = [line[5:].strip() for line in text.splitlines() if line.startswith("data:")]
        raw = lines[-1] if lines else ""
    try:
        data = json.loads(raw)
    except ValueError:
        data = None
    if not isinstance(data, dict):
        hint = " Проверьте адрес: на сайте должен стоять модуль «СБ: Remote AI»." if status in (200, 404) else ""
        raise ProbeError(f"Сайт ответил не так, как ожидалось (HTTP {status}).{hint}")
    error = data.get("error")
    if isinstance(error, dict):
        raise ProbeError(f"Сайт отказал (HTTP {status}): {error.get('message', 'ошибка')}")
    if status >= 400 or not isinstance(data.get("result"), dict):
        raise ProbeError(f"Сайт ответил ошибкой HTTP {status}.")
    return data["result"]


def _version(text: str) -> tuple[int, ...]:
    return tuple(int(part) for part in re.findall(r"\d+", text)[:3])


# невидимые символы, которые браузер или мессенджер подмешивают при копировании
INVISIBLE = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff\u00ad"))
PASTE_HINT = "Вставьте токен правой кнопкой мыши (или откройте Windows Terminal) и нажмите Enter."


def token_problem(token: str) -> str:
    """Что не так с введённым токеном — без самого токена: длина и виды лишних символов."""
    if token == "":
        return "Токен не введён (пустая строка): вставка не дошла до окна. " + PASTE_HINT
    if "\x16" in token:
        return "Вместо токена пришло нажатие Ctrl+V: в этом окне так не вставляется. " + PASTE_HINT
    found = []
    for char in token:
        if char in " \t\u00a0":
            kind = "пробел"
        elif char in "\r\n":
            kind = "перевод строки"
        elif "\u0400" <= char <= "\u04ff":
            kind = "кириллица"
        elif TOKEN_RE.fullmatch(char):
            continue
        else:
            kind = f"символ U+{ord(char):04X}"
        if kind not in found:
            found.append(kind)
    return (f"Токен не принят: {len(token)} симв., лишнее — {', '.join(found)}. "
            "Ожидается одна строка из 64 символов 0–9 и a–f. Скопируйте его из админки сайта заново.")


def clean_token(token: str) -> tuple[str, str]:
    """Токен без невидимых символов и пробелов по краям и текст ошибки (пусто — токен годится)."""
    token = token.translate(INVISIBLE).strip()
    if token == "" or not TOKEN_RE.fullmatch(token):
        return token, token_problem(token)
    return token, ""


def probe(mcp_url: str, token: str, post=_http_post, sleep=time.sleep) -> SiteInfo:
    token, problem = clean_token(token)
    if problem:
        raise ProbeError(problem)
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "User-Agent": f"bx-site-mcp-installer/{VERSION}",
        "X-Remote-Ai-Token": token,
    }

    def call(number: int, method: str, params: dict) -> dict:
        body = json.dumps({"jsonrpc": "2.0", "id": number, "method": method, "params": params}, ensure_ascii=False)
        try:
            answer = post(mcp_url, headers, body)
        except (URLError, TimeoutError, OSError, http.client.HTTPException):
            raise ProbeError(f"Сайт не отвечает: {mcp_url}. Проверьте адрес и интернет.") from None
        return _payload(*answer)

    init = call(1, "initialize", {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "bx-site-mcp-installer", "version": VERSION}})
    server = init.get("serverInfo") if isinstance(init.get("serverInfo"), dict) else {}
    version = str(server.get("version", ""))
    if _version(version) < MIN_MODULE:
        raise ProbeError(f"На сайте модуль «СБ: Remote AI» версии {version or 'неизвестной'}, нужна 1.6.0 или новее.")
    name = str(server.get("name", ""))
    title = name.split(":", 1)[1].strip() if ":" in name else name
    sleep(1)
    result = call(2, "tools/call", {"name": "bitrix_list_iblocks", "arguments": {"userRequest": USER_REQUEST}})
    content = result.get("content") if isinstance(result.get("content"), list) else []
    texts = [str(item.get("text", "")) for item in content if isinstance(item, dict)]
    if result.get("isError"):
        raise ProbeError("Сайт не дал список инфоблоков: " + (texts[-1] if texts else "ошибка"))
    label = texts[0] if texts else ""
    iblocks: list[str] = []
    if len(texts) > 1:
        try:
            listed = json.loads(texts[1])
        except ValueError:
            listed = []
        if isinstance(listed, list):
            iblocks = [str(item.get("name", "")) for item in listed if isinstance(item, dict)]
    return SiteInfo(title or mcp_url, "боевой" in label, version, iblocks)

"""Проверка токена на сайте: initialize и список инфоблоков через MCP модуля softbalance.remote.ai."""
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


def _http_post(url: str, headers: dict[str, str], body: str) -> tuple[int, str, str]:
    request = urllib.request.Request(url, data=body.encode("utf-8"), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return response.status, response.headers.get("Content-Type", ""), response.read().decode("utf-8", "replace")
    except HTTPError as error:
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


def probe(mcp_url: str, token: str, post=_http_post, sleep=time.sleep) -> SiteInfo:
    token = token.strip()
    if token == "" or not TOKEN_RE.fullmatch(token):
        raise ProbeError("Токен пустой или содержит пробелы, перевод строки или кириллицу. Скопируйте его из админки сайта заново одной строкой.")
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
        except (URLError, TimeoutError, OSError):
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
            iblocks = [str(item.get("name", "")) for item in json.loads(texts[1]) if isinstance(item, dict)]
        except ValueError:
            iblocks = []
    return SiteInfo(title or mcp_url, "боевой" in label, version, iblocks)

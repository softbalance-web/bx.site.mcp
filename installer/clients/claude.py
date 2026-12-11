"""Claude Code: сайты — записи `claude mcp add-json -s user` (JSON через stdin).

Linux — токен отдаёт headersHelper ~/.bx-site-mcp/bin/mcp-header (из ~/.bx-site-mcp/env).
Windows — заголовок со ссылкой на переменную пользователя ${SB_RA_TOKEN_…} (bash там нет).
~/.claude.json установщик только читает; пишет — сама команда claude.
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

from installer.fsutil import ConfigError

NAME = "Claude Code"
# Как явно вызвать навык публикации (итог установщика, README).
PUBLISH = "/bx-site-mcp:publish-article статья.docx на <сайт>"
HELPER = ".bx-site-mcp/bin/mcp-header"
REPO = "softbalance-web/bx.site.mcp"
MARKET = "softbalance"
PLUGIN = "bx-site-mcp"
WINDOWS = sys.platform == "win32"
run = subprocess.run


def detected(home: Path) -> bool:
    return shutil.which("claude") is not None


def _claude(*args: str, stdin: str | None = None) -> subprocess.CompletedProcess:
    # полный путь: на Windows claude — это claude.cmd / claude.exe, без пути subprocess его не найдёт
    return run([shutil.which("claude") or "claude", *args], input=stdin, capture_output=True, text=True, encoding="utf-8", timeout=180)


def _own(entry: object) -> bool:
    if not isinstance(entry, dict):
        return False
    headers = entry.get("headers")
    return HELPER in str(entry.get("headersHelper", "")) or (isinstance(headers, dict) and "X-Remote-Ai-Token" in headers)


def _servers(home: Path) -> dict:
    try:
        data = json.loads((home / ".claude.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    servers = data.get("mcpServers") if isinstance(data, dict) else None
    return servers if isinstance(servers, dict) else {}


def has_key(home: Path, key: str) -> bool:
    return key in _servers(home)


def list_sites(home: Path) -> dict[str, str]:
    servers = _servers(home)
    return {key: str(entry.get("url", "")) for key, entry in servers.items() if _own(entry)}


def _check(result: subprocess.CompletedProcess, what: str) -> None:
    if result.returncode != 0:
        raise ConfigError(f"Claude Code: не удалось {what}: {(result.stderr or result.stdout).strip()}")


def add_site(home: Path, key: str, url: str, env: str) -> None:
    if key in list_sites(home):
        _check(_claude("mcp", "remove", "-s", "user", key), f"убрать старую запись {key}")
    if WINDOWS:
        entry = {"type": "http", "url": url, "headers": {"X-Remote-Ai-Token": "${" + env + "}"}}
    else:
        entry = {"type": "http", "url": url, "headersHelper": f"{home}/{HELPER} {env}"}
    text = json.dumps(entry, ensure_ascii=False)
    if (shutil.which("claude") or "").lower().endswith((".cmd", ".bat")):
        # claude.cmd (установка через npm): cmd.exe портит кавычки JSON в аргументе — передаём через stdin
        result = _claude("mcp", "add-json", "-s", "user", key, "-", stdin=text)
    else:
        result = _claude("mcp", "add-json", "-s", "user", key, text)
    _check(result, f"подключить {key}")


def remove_site(home: Path, key: str) -> None:
    if key in list_sites(home):
        _check(_claude("mcp", "remove", "-s", "user", key), f"удалить {key}")


def ensure_plugin() -> str | None:
    """Плагин с навыком публикации из GitHub. Ошибка — текст предупреждения (сайты при этом работают)."""
    listed = _claude("plugin", "marketplace", "list", "--json")
    try:
        names = {item.get("name") for item in json.loads(listed.stdout or "[]") if isinstance(item, dict)}
    except ValueError:
        names = set()
    if MARKET in names:
        _claude("plugin", "marketplace", "update", MARKET)
        if _claude("plugin", "update", f"{PLUGIN}@{MARKET}").returncode == 0:
            return None
        result = _claude("plugin", "install", f"{PLUGIN}@{MARKET}", "-s", "user")
    else:
        result = _claude("plugin", "install", PLUGIN, "--marketplace", REPO, "-s", "user")
    if result.returncode == 0:
        return None
    return "Не удалось поставить навык публикации в Claude Code: " + (result.stderr or result.stdout).strip()

"""Claude Code (Linux): сайты — записи `claude mcp add-json -s user` с headersHelper ~/.bx-site-mcp/bin/mcp-header.

~/.claude.json установщик только читает; пишет — сама команда claude.
"""
import json
import shutil
import subprocess
from pathlib import Path

from installer.fsutil import ConfigError

NAME = "Claude Code"
HELPER = ".bx-site-mcp/bin/mcp-header"
REPO = "softbalance-web/bx.site.mcp"
MARKET = "softbalance"
PLUGIN = "bx-site-mcp"
run = subprocess.run


def detected(home: Path) -> bool:
    return shutil.which("claude") is not None


def _claude(*args: str) -> subprocess.CompletedProcess:
    return run(["claude", *args], capture_output=True, text=True, timeout=180)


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
    entry = {"type": "http", "url": url, "headersHelper": f"{home}/{HELPER} {env}"}
    _check(_claude("mcp", "add-json", "-s", "user", key, json.dumps(entry, ensure_ascii=False)), f"подключить {key}")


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

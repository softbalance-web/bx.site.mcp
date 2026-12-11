"""OpenCode: сайты — удалённые MCP-серверы в ~/.config/opencode/opencode.json(c).

Схема v2 — mcp.servers.<ключ> (oauth: false), v1 — mcp.<ключ> (enabled: true): берётся та, что уже в файле,
иначе по `opencode --version`. Токен: Windows — {env:ИМЯ}, Linux — {file:~/.bx-site-mcp/tokens/ИМЯ}.
"""
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from installer.fsutil import ConfigError, write_atomic

NAME = "OpenCode"
# Как явно вызвать навык публикации (итог установщика, README).
PUBLISH = "используй навык bx-site-publish-article: опубликуй статья.docx на <сайт>"
HEADER = "X-Remote-Ai-Token"
WINDOWS = sys.platform == "win32"


def _dir(home: Path) -> Path:
    base = os.environ.get("XDG_CONFIG_HOME", "").strip()
    return (Path(base) if base else home / ".config") / "opencode"


def _path(home: Path) -> Path:
    plain = _dir(home) / "opencode.json"
    jsonc = _dir(home) / "opencode.jsonc"
    return jsonc if jsonc.exists() and not plain.exists() else plain


def detected(home: Path) -> bool:
    return _dir(home).is_dir() or shutil.which("opencode") is not None


def skill_dir(home: Path) -> Path:
    return _dir(home) / "skills"


def cli_major() -> int | None:
    exe = shutil.which("opencode")
    if not exe:
        return None
    try:
        out = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    found = re.search(r"(\d+)\.\d+", out)
    return int(found.group(1)) if found else None


def _load(home: Path) -> dict:
    path = _path(home)
    if not path.exists():
        return {}
    try:
        text = path.read_text(encoding="utf-8-sig")
        data = json.loads(text) if text.strip() else {}
    except ValueError:
        raise ConfigError(f"Не удалось прочитать {path} (комментарии или ошибка JSON). Добавьте сайт вручную по README.") from None
    if not isinstance(data, dict) or not isinstance(data.get("mcp", {}), dict):
        raise ConfigError(f"В {path} неожиданная структура: нужен объект, mcp — объект.")
    return data


def _servers(data: dict) -> tuple[dict, bool]:
    """(словарь серверов, v2?) по содержимому файла; пустой файл — по версии opencode (нет — v2)."""
    mcp = data.setdefault("mcp", {})
    if isinstance(mcp.get("servers"), dict):
        return mcp["servers"], True
    if any(isinstance(value, dict) and "type" in value for value in mcp.values()):
        return mcp, False
    major = cli_major()
    if major is not None and major < 2:
        return mcp, False
    return mcp.setdefault("servers", {}), True


def _own(entry: object) -> bool:
    return isinstance(entry, dict) and isinstance(entry.get("headers"), dict) and HEADER in entry["headers"]


def list_sites(home: Path) -> dict[str, str]:
    data = _load(home)
    if not data.get("mcp"):
        return {}
    servers, _ = _servers(data)
    return {key: str(entry.get("url", "")) for key, entry in servers.items() if _own(entry)}


def has_key(home: Path, key: str) -> bool:
    data = _load(home)
    return bool(data.get("mcp")) and key in _servers(data)[0]


def add_site(home: Path, key: str, url: str, env: str) -> None:
    data = _load(home)
    servers, v2 = _servers(data)
    token = "{env:" + env + "}" if WINDOWS else "{file:" + str(home / ".bx-site-mcp" / "tokens" / env) + "}"
    entry = {"type": "remote", "url": url}
    if v2:
        entry["oauth"] = False
    else:
        entry["enabled"] = True
    entry["headers"] = {HEADER: token}
    servers[key] = entry
    write_atomic(_path(home), json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def remove_site(home: Path, key: str) -> None:
    data = _load(home)
    if not data.get("mcp"):
        return
    servers, _ = _servers(data)
    if _own(servers.get(key)):
        del servers[key]
        write_atomic(_path(home), json.dumps(data, ensure_ascii=False, indent=2) + "\n")

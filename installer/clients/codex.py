"""Codex: сайты — разделы [mcp_servers.<ключ>] в config.toml, токен через env_http_headers."""
import os
import shutil
from pathlib import Path

import tomlkit
from tomlkit.exceptions import TOMLKitError

from installer.fsutil import ConfigError, write_atomic

NAME = "Codex"
# Как явно вызвать навык публикации (итог установщика, README).
PUBLISH = "$bx-site-publish-article статья.docx на <сайт>"
HEADER = "X-Remote-Ai-Token"


def config_dir(home: Path) -> Path:
    custom = os.environ.get("CODEX_HOME", "").strip()
    return Path(custom) if custom else home / ".codex"


def _path(home: Path) -> Path:
    return config_dir(home) / "config.toml"


def skill_dir(home: Path) -> Path:
    return config_dir(home) / "skills"


def detected(home: Path) -> bool:
    return _path(home).is_file() or shutil.which("codex") is not None


def _load(home: Path) -> tomlkit.TOMLDocument:
    path = _path(home)
    if not path.exists():
        return tomlkit.document()
    try:
        return tomlkit.parse(path.read_text(encoding="utf-8-sig"))
    except (TOMLKitError, ValueError):
        raise ConfigError(f"Не удалось прочитать {path} (ошибка TOML). Исправьте файл или добавьте сайт вручную по README.") from None


def _own(entry: object) -> bool:
    headers = entry.get("env_http_headers") if isinstance(entry, dict) else None
    return isinstance(headers, dict) and HEADER in headers


def _servers(doc: tomlkit.TOMLDocument, create: bool):
    servers = doc.get("mcp_servers")
    if servers is None and create:
        servers = tomlkit.table(is_super_table=True)
        doc["mcp_servers"] = servers
    if servers is not None and not isinstance(servers, dict):
        raise ConfigError("В config.toml Codex mcp_servers — не таблица.")
    return servers


def list_sites(home: Path) -> dict[str, str]:
    servers = _servers(_load(home), create=False) or {}
    return {str(key): str(entry.get("url", "")) for key, entry in servers.items() if _own(entry)}


def has_key(home: Path, key: str) -> bool:
    servers = _servers(_load(home), create=False) or {}
    return key in servers


def add_site(home: Path, key: str, url: str, env: str) -> None:
    doc = _load(home)
    servers = _servers(doc, create=True)
    if key in servers:
        del servers[key]
    entry = tomlkit.table()
    entry["url"] = url
    headers = tomlkit.inline_table()
    headers[HEADER] = env
    entry["env_http_headers"] = headers
    servers[key] = entry
    write_atomic(_path(home), tomlkit.dumps(doc))


def remove_site(home: Path, key: str) -> None:
    doc = _load(home)
    servers = _servers(doc, create=False)
    if servers is not None and _own(servers.get(key)):
        del servers[key]
        write_atomic(_path(home), tomlkit.dumps(doc))

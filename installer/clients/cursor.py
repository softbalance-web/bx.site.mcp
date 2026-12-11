"""Cursor: сайты — записи в ~/.cursor/mcp.json с заголовком X-Remote-Ai-Token из переменной окружения."""
import json
from pathlib import Path

from installer.fsutil import ConfigError, write_atomic

NAME = "Cursor"
# Как явно вызвать навык публикации (итог установщика, README).
PUBLISH = "/bx-site-publish-article статья.docx на <сайт>"
HEADER = "X-Remote-Ai-Token"


def _path(home: Path) -> Path:
    return home / ".cursor" / "mcp.json"


def detected(home: Path) -> bool:
    return (home / ".cursor").is_dir()


def skill_dir(home: Path) -> Path:
    """Cursor читает навыки и из папки Codex — туда же, чтобы не было двух копий."""
    from installer.clients.codex import config_dir

    return config_dir(home) / "skills"


def _load(home: Path) -> dict:
    path = _path(home)
    if not path.exists():
        return {"mcpServers": {}}
    try:
        text = path.read_text(encoding="utf-8-sig")
        data = json.loads(text) if text.strip() != "" else {"mcpServers": {}}
    except ValueError:
        raise ConfigError(f"Не удалось прочитать {path} (ошибка JSON или комментарии). Исправьте файл или добавьте сайт вручную по README.") from None
    if not isinstance(data, dict) or not isinstance(data.setdefault("mcpServers", {}), dict):
        raise ConfigError(f"В {path} неожиданная структура: нужен объект с mcpServers.")
    return data


def _own(entry: object) -> bool:
    return isinstance(entry, dict) and isinstance(entry.get("headers"), dict) and HEADER in entry["headers"]


def _save(home: Path, data: dict) -> None:
    write_atomic(_path(home), json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def list_sites(home: Path) -> dict[str, str]:
    servers = _load(home)["mcpServers"]
    return {key: str(entry.get("url", "")) for key, entry in servers.items() if _own(entry)}


def has_key(home: Path, key: str) -> bool:
    return key in _load(home)["mcpServers"]


def add_site(home: Path, key: str, url: str, env: str) -> None:
    data = _load(home)
    data["mcpServers"][key] = {"url": url, "headers": {HEADER: "${env:" + env + "}"}}
    _save(home, data)


def remove_site(home: Path, key: str) -> None:
    data = _load(home)
    if _own(data["mcpServers"].get(key)):
        del data["mcpServers"][key]
        _save(home, data)

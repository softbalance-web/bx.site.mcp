"""~/.bx-site-mcp/sites.json — подключённые сайты; его же читает скрипт фото (токенов в нём нет)."""
import json
from pathlib import Path

from installer.fsutil import write_atomic


def path(home: Path) -> Path:
    return home / ".bx-site-mcp" / "sites.json"


def _read(home: Path) -> dict:
    file = path(home)
    if not file.is_file():
        return {"sites": {}}
    try:
        data = json.loads(file.read_text(encoding="utf-8"))
    except ValueError:
        data = {}
    if not isinstance(data, dict):
        data = {}
    if not isinstance(data.get("sites"), dict):
        data["sites"] = {}
    return data


def _write(home: Path, data: dict) -> None:
    write_atomic(path(home), json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def load(home: Path) -> dict[str, dict]:
    return _read(home)["sites"]


def put(home: Path, key: str, title: str, mcp_url: str, env: str) -> None:
    data = _read(home)
    data["sites"][key] = {"title": title, "uploadUrl": mcp_url + "upload/", "tokenEnv": env, "mcpUrl": mcp_url}
    _write(home, data)


def drop(home: Path, key: str) -> None:
    data = _read(home)
    if data["sites"].pop(key, None) is not None:
        _write(home, data)

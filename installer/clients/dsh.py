"""DeepSeek Harness (dsh): сайты — строки @deepseek-ai/dsh-mcp-client в общем патче $DSH_HOME/cordis.patch.yml.

Файл — список элементов `- insert: [строки]`; свои строки — с id bx-site-<ключ>, в отдельном элементе insert.
Токен — ${credential:ИМЯ} (expandTemplates), локальный провайдер учётных данных читает переменную окружения.
Свой блок — текстом между строками-метками `# bx-site-mcp: <ключ> (begin/end)`: чужие строки файла не меняются ни на байт;
ruamel.yaml только читает (проверка файла и списка сайтов).
"""
import os
import shutil
from pathlib import Path

from ruamel.yaml import YAML
from ruamel.yaml.error import YAMLError

from installer.fsutil import ConfigError, write_atomic

NAME = "DeepSeek Harness"
# Как явно вызвать навык публикации (итог установщика, README).
PUBLISH = "используй навык bx-site-publish-article: опубликуй статья.docx на <сайт>"
CLIENT = "@deepseek-ai/dsh-mcp-client"
PREFIX = "bx-site-"


def _home(home: Path) -> Path:
    custom = os.environ.get("DSH_HOME", "").strip()
    return Path(custom) if custom else home / ".dsh"


def _path(home: Path) -> Path:
    return _home(home) / "cordis.patch.yml"


def detected(home: Path) -> bool:
    return _home(home).is_dir() or shutil.which("dsh") is not None


def skill_dir(home: Path) -> Path:
    return _home(home) / "skills"


def _yaml() -> YAML:
    return YAML(typ="rt")


def _parse(text: str, path: Path) -> list:
    try:
        data = _yaml().load(text)
    except (YAMLError, ValueError):
        raise ConfigError(f"Не удалось прочитать {path} (ошибка YAML). Исправьте файл или добавьте сайт вручную по README.") from None
    if data is None:
        return []
    if not isinstance(data, list):
        raise ConfigError(f"В {path} неожиданная структура: ожидается список элементов патча (- insert: …).")
    return data


def _text(home: Path) -> str:
    path = _path(home)
    if not path.exists():
        return ""
    try:
        return path.read_text(encoding="utf-8-sig")
    except ValueError:
        raise ConfigError(f"{path} не в UTF-8.") from None


def _load(home: Path) -> list:
    return _parse(_text(home), _path(home))


def _rows(data: list):
    for item in data:
        rows = item.get("insert") if isinstance(item, dict) else None
        if isinstance(rows, list):
            for row in rows:
                if isinstance(row, dict):
                    yield row


def _begin(key: str) -> str:
    return f"# bx-site-mcp: {key} (begin)"


def _end(key: str) -> str:
    return f"# bx-site-mcp: {key} (end)"


def _without(text: str, key: str) -> str:
    """Текст файла без своего блока (между строками-метками); чужие строки не меняются ни на байт."""
    lines = text.splitlines(keepends=True)
    out, skip = [], False
    for line in lines:
        stripped = line.strip()
        if stripped == _begin(key):
            skip = True
            continue
        if skip and stripped == _end(key):
            skip = False
            continue
        if not skip:
            out.append(line)
    return "".join(out)


def _block(key: str, url: str, env: str) -> str:
    return (
        f"{_begin(key)}\n"
        "- insert:\n"
        f"    - id: {PREFIX}{key}\n"
        f"      name: '{CLIENT}'\n"
        "      config:\n"
        f"        serverName: {key}\n"
        "        transport: streamable-http\n"
        f"        url: '{url}'\n"
        "        expandTemplates: true\n"
        "        headers:\n"
        f"          X-Remote-Ai-Token: '${{credential:{env}}}'\n"
        f"{_end(key)}\n"
    )


def _save(home: Path, text: str) -> None:
    _parse(text, _path(home))
    write_atomic(_path(home), text)


def list_sites(home: Path) -> dict[str, str]:
    sites = {}
    for row in _rows(_load(home)):
        config = row.get("config")
        if str(row.get("id", "")).startswith(PREFIX) and isinstance(config, dict):
            sites[str(config.get("serverName", ""))] = str(config.get("url", ""))
    return sites


def has_key(home: Path, key: str) -> bool:
    for row in _rows(_load(home)):
        config = row.get("config")
        if row.get("name") == CLIENT and isinstance(config, dict) and config.get("serverName") == key:
            return True
    return False


def add_site(home: Path, key: str, url: str, env: str) -> None:
    text = _text(home)
    _parse(text, _path(home))
    rest = _without(text, key)
    if rest and not rest.endswith("\n"):
        rest += "\n"
    _save(home, rest + _block(key, url, env))


def remove_site(home: Path, key: str) -> None:
    text = _text(home)
    _parse(text, _path(home))
    rest = _without(text, key)
    if rest != text:
        _save(home, rest)

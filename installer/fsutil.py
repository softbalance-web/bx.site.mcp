"""Запись файлов настроек клиентов: резервная копия перед первой правкой, атомарная замена."""
import os
import tempfile
from pathlib import Path

BACKUP_SUFFIX = ".bak-bx-site-mcp"


class ConfigError(Exception):
    """Файл настроек клиента нельзя безопасно разобрать: установщик его не трогает."""


def write_atomic(path: Path, text: str, backup: bool = True) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    copy = path.with_name(path.name + BACKUP_SUFFIX)
    if backup and path.exists() and not copy.exists():
        copy.write_bytes(path.read_bytes())
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise

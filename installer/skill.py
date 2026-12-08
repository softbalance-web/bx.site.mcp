"""Навык публикации для Codex и Cursor (Windows): Cursor читает навыки и из папки Codex ~/.codex/skills."""
import shutil
from pathlib import Path

from installer.clients.codex import config_dir

NAME = "bx-site-publish-article"


def install(home: Path, source: Path) -> Path:
    target = config_dir(home) / "skills" / NAME
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(source / "skills" / "publish-article", target)
    return target

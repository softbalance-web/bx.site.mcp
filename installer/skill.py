"""Навык публикации: копия skills/publish-article в папку навыков клиента (Codex и Cursor — ~/.codex/skills, OpenCode, DSH — свои)."""
import shutil
from pathlib import Path

NAME = "bx-site-publish-article"


def install(skills_dir: Path, source: Path) -> Path:
    target = skills_dir / NAME
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(source / "skills" / "publish-article", target)
    return target

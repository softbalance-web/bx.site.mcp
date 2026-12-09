"""Внешние программы, от которых зависит плагин: markitdown (Word, PDF, PowerPoint, Excel, HTML → Markdown).

Ставится отдельной программой через `uv tool install` (команда markitdown в ~/.local/bin), не в окружение плагина.
"""
import shutil
import subprocess
import sys
from pathlib import Path

SPEC = "markitdown[docx,pdf,pptx,xlsx]"
EXE = "markitdown.exe" if sys.platform == "win32" else "markitdown"


def markitdown_path(home: Path, which=shutil.which) -> str | None:
    found = which("markitdown")
    if found:
        return found
    local = home / ".local" / "bin" / EXE
    return str(local) if local.is_file() else None


def ensure_markitdown(home: Path, out=print, run=subprocess.run, which=shutil.which) -> bool:
    if markitdown_path(home, which):
        return True
    uv = which("uv")
    if not uv:
        out("! Не найден uv — не могу поставить markitdown. Запустите установщик командой из README.")
        return False
    out("Ставлю markitdown (перевод Word, PDF, PowerPoint и Excel в Markdown)…")
    try:
        result = run([uv, "tool", "install", SPEC], capture_output=True, text=True, timeout=900)
    except (OSError, subprocess.SubprocessError) as error:
        out(f"! Не удалось поставить markitdown: {error}")
        return False
    if result.returncode != 0 or not markitdown_path(home, which):
        out("! Не удалось поставить markitdown: " + ((result.stderr or result.stdout).strip() or "команда не найдена после установки"))
        return False
    out("markitdown установлен.")
    return True

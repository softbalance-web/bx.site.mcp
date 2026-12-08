import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.skipif(sys.platform == "win32" or shutil.which("script") is None, reason="нужен Linux и script")
def test_failed_download_keeps_old_install(tmp_path):
    target = tmp_path / ".bx-site-mcp"
    (target / "bin").mkdir(parents=True)
    (target / "bin" / "mcp-header").write_text("old", encoding="utf-8")
    env = dict(os.environ, HOME=str(tmp_path), BX_SITE_MCP_TAR="file://" + str(tmp_path / "missing.tar.gz"))
    env["PATH"] = str(Path(shutil.which("uv") or "/home/work/.local/bin/uv").parent) + ":" + env["PATH"]
    result = subprocess.run(["script", "-qfc", "sh " + str(ROOT / "install.sh"), "/dev/null"], env=env, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
    assert "Ошибка установки" in result.stdout + result.stderr
    assert (target / "bin" / "mcp-header").read_text(encoding="utf-8") == "old"


@pytest.mark.skipif(sys.platform == "win32" or shutil.which("script") is None, reason="нужен Linux и script")
def test_rerun_keeps_user_data(tmp_path):
    archive = tmp_path / "main.tar.gz"
    subprocess.run(["git", "archive", "--prefix=bx.site.mcp-main/", "-o", str(archive), "HEAD"], cwd=ROOT, check=True)
    target = tmp_path / ".bx-site-mcp"
    for name in ("tokens/SB_RA_TOKEN_A", "env", "sites.json", "old-code.txt"):
        (target / name).parent.mkdir(parents=True, exist_ok=True)
        (target / name).write_text("x", encoding="utf-8")
    env = dict(os.environ, HOME=str(tmp_path), BX_SITE_MCP_TAR="file://" + str(archive))
    env["PATH"] = str(Path(shutil.which("uv") or "/home/work/.local/bin/uv").parent) + ":" + env["PATH"]
    subprocess.run(["script", "-qfc", "sh " + str(ROOT / "install.sh"), "/dev/null"], env=env, capture_output=True, text=True, timeout=300, stdin=subprocess.DEVNULL)
    assert (target / "tokens" / "SB_RA_TOKEN_A").is_file()
    assert (target / "env").is_file() and (target / "sites.json").is_file()
    assert not (target / "old-code.txt").exists()
    assert (target / "installer" / "__main__.py").is_file()

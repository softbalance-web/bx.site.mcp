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

import json
import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "bin" / "mcp-header"


def run(home: Path, name: str):
    env = {"HOME": str(home), "PATH": os.environ["PATH"]}
    return subprocess.run(["bash", str(SCRIPT), name], env=env, capture_output=True, text=True, timeout=10)


@pytest.fixture
def home(tmp_path):
    (tmp_path / ".bx-site-mcp").mkdir()
    (tmp_path / ".bx-site-mcp" / "env").write_text("SB_RA_TOKEN_OTHER=zzz\nSB_RA_TOKEN_A=tok.1-2_3~\n", encoding="utf-8")
    return tmp_path


def test_prints_header(home):
    result = run(home, "SB_RA_TOKEN_A")
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == {"X-Remote-Ai-Token": "tok.1-2_3~"}


def test_bad_name(home):
    assert run(home, "PATH").returncode == 2


def test_missing_line(home):
    result = run(home, "SB_RA_TOKEN_B")
    assert result.returncode == 1
    assert "SB_RA_TOKEN_B" in result.stderr


def test_bad_value_not_printed(home):
    (home / ".bx-site-mcp" / "env").write_text('SB_RA_TOKEN_A=ab"c\n', encoding="utf-8")
    result = run(home, "SB_RA_TOKEN_A")
    assert result.returncode == 1
    assert 'ab"c' not in result.stderr + result.stdout


def test_no_source_execution(home):
    (home / ".bx-site-mcp" / "env").write_text("SB_RA_TOKEN_A=$(touch pwned)x\n", encoding="utf-8")
    run(home, "SB_RA_TOKEN_A")
    assert not (home / "pwned").exists() and not Path("pwned").exists()

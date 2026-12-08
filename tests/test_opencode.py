import json

import pytest

from installer.clients import opencode
from installer.fsutil import ConfigError

URL = "https://example.ru/mcp/"
ENV = "SB_RA_TOKEN_EXAMPLE"


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    monkeypatch.setattr(opencode.shutil, "which", lambda name: None)
    monkeypatch.setattr(opencode, "WINDOWS", True)
    monkeypatch.setattr(opencode, "cli_major", lambda: None)


def cfg(home):
    return home / ".config" / "opencode" / "opencode.json"


def test_detected(tmp_path, monkeypatch):
    assert not opencode.detected(tmp_path)
    cfg(tmp_path).parent.mkdir(parents=True)
    assert opencode.detected(tmp_path)


def test_add_v2_by_default_windows_env(tmp_path):
    opencode.add_site(tmp_path, "example", URL, ENV)
    data = json.loads(cfg(tmp_path).read_text(encoding="utf-8"))
    assert data["mcp"]["servers"]["example"] == {"type": "remote", "url": URL, "oauth": False, "headers": {"X-Remote-Ai-Token": "{env:SB_RA_TOKEN_EXAMPLE}"}}
    assert opencode.list_sites(tmp_path) == {"example": URL}


def test_add_linux_file_reference(tmp_path, monkeypatch):
    monkeypatch.setattr(opencode, "WINDOWS", False)
    opencode.add_site(tmp_path, "example", URL, ENV)
    entry = json.loads(cfg(tmp_path).read_text(encoding="utf-8"))["mcp"]["servers"]["example"]
    assert entry["headers"]["X-Remote-Ai-Token"] == "{file:" + str(tmp_path / ".bx-site-mcp" / "tokens" / ENV) + "}"


def test_v1_when_file_uses_v1(tmp_path):
    cfg(tmp_path).parent.mkdir(parents=True)
    cfg(tmp_path).write_text(json.dumps({"mcp": {"ctx": {"type": "remote", "url": "https://c/", "enabled": True}}, "theme": "x"}), encoding="utf-8")
    opencode.add_site(tmp_path, "example", URL, ENV)
    data = json.loads(cfg(tmp_path).read_text(encoding="utf-8"))
    assert data["mcp"]["example"] == {"type": "remote", "url": URL, "enabled": True, "headers": {"X-Remote-Ai-Token": "{env:SB_RA_TOKEN_EXAMPLE}"}}
    assert data["mcp"]["ctx"]["url"] == "https://c/"
    assert data["theme"] == "x"
    assert opencode.list_sites(tmp_path) == {"example": URL}


def test_v1_by_cli_version(tmp_path, monkeypatch):
    monkeypatch.setattr(opencode, "cli_major", lambda: 1)
    opencode.add_site(tmp_path, "example", URL, ENV)
    assert "example" in json.loads(cfg(tmp_path).read_text(encoding="utf-8"))["mcp"]


def test_remove_only_own_and_has_key(tmp_path):
    cfg(tmp_path).parent.mkdir(parents=True)
    cfg(tmp_path).write_text(json.dumps({"mcp": {"servers": {"mine": {"type": "local", "command": ["x"]}}}}), encoding="utf-8")
    assert opencode.has_key(tmp_path, "mine")
    opencode.add_site(tmp_path, "example", URL, ENV)
    opencode.remove_site(tmp_path, "example")
    opencode.remove_site(tmp_path, "mine")
    assert json.loads(cfg(tmp_path).read_text(encoding="utf-8"))["mcp"]["servers"] == {"mine": {"type": "local", "command": ["x"]}}


def test_jsonc_used_when_only_jsonc(tmp_path):
    path = cfg(tmp_path).with_suffix(".jsonc")
    path.parent.mkdir(parents=True)
    path.write_text('{"mcp": {"servers": {}}}', encoding="utf-8")
    opencode.add_site(tmp_path, "example", URL, ENV)
    assert "example" in json.loads(path.read_text(encoding="utf-8"))["mcp"]["servers"]
    assert not cfg(tmp_path).exists()


def test_jsonc_with_comments_untouched(tmp_path):
    path = cfg(tmp_path).with_suffix(".jsonc")
    path.parent.mkdir(parents=True)
    text = '{\n  // мой конфиг\n  "theme": "x",\n}\n'
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ConfigError, match="opencode.jsonc"):
        opencode.add_site(tmp_path, "example", URL, ENV)
    assert path.read_text(encoding="utf-8") == text


def test_skill_dir(tmp_path):
    assert opencode.skill_dir(tmp_path) == tmp_path / ".config" / "opencode" / "skills"

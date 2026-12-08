import tomllib

import pytest

from installer.clients import codex
from installer.fsutil import ConfigError

URL = "https://sbarenda.ru/mcp/"
ENV = "SB_RA_TOKEN_SBARENDA"
FOREIGN = '''# мои настройки
model = "gpt-5"  # модель

[mcp_servers.figma]
command = "npx"
args = ["figma"]
'''


@pytest.fixture(autouse=True)
def no_codex_home(monkeypatch):
    monkeypatch.delenv("CODEX_HOME", raising=False)
    monkeypatch.setattr(codex.shutil, "which", lambda name: None)


def cfg(home):
    return home / ".codex" / "config.toml"


def test_detected(tmp_path, monkeypatch):
    assert not codex.detected(tmp_path)
    (tmp_path / ".codex" / "skills").mkdir(parents=True)
    assert not codex.detected(tmp_path)
    (tmp_path / ".codex" / "config.toml").write_text("", encoding="utf-8")
    assert codex.detected(tmp_path)


def test_has_key_any_entry(tmp_path):
    cfg(tmp_path).parent.mkdir()
    cfg(tmp_path).write_text(FOREIGN, encoding="utf-8")
    assert codex.has_key(tmp_path, "figma")
    assert not codex.has_key(tmp_path, "sbarenda")


def test_non_utf8_file_is_config_error(tmp_path):
    cfg(tmp_path).parent.mkdir()
    cfg(tmp_path).write_bytes("model = \"\xff\"".encode("latin-1"))
    with pytest.raises(ConfigError):
        codex.list_sites(tmp_path)


def test_detected_by_command(tmp_path, monkeypatch):
    monkeypatch.setattr(codex.shutil, "which", lambda name: "/usr/bin/codex")
    assert codex.detected(tmp_path)


def test_add_new_file(tmp_path):
    codex.add_site(tmp_path, "sbarenda", URL, ENV)
    data = tomllib.loads(cfg(tmp_path).read_text(encoding="utf-8"))
    assert data == {"mcp_servers": {"sbarenda": {"url": URL, "env_http_headers": {"X-Remote-Ai-Token": ENV}}}}


def test_add_keeps_foreign_text(tmp_path):
    cfg(tmp_path).parent.mkdir()
    cfg(tmp_path).write_text(FOREIGN, encoding="utf-8")
    codex.add_site(tmp_path, "sbarenda", URL, ENV)
    text = cfg(tmp_path).read_text(encoding="utf-8")
    assert text.startswith(FOREIGN)
    assert tomllib.loads(text)["mcp_servers"]["sbarenda"]["url"] == URL
    assert codex.list_sites(tmp_path) == {"sbarenda": URL}


def test_remove_only_own(tmp_path):
    cfg(tmp_path).parent.mkdir()
    cfg(tmp_path).write_text(FOREIGN, encoding="utf-8")
    codex.add_site(tmp_path, "sbarenda", URL, ENV)
    codex.remove_site(tmp_path, "sbarenda")
    codex.remove_site(tmp_path, "figma")
    text = cfg(tmp_path).read_text(encoding="utf-8")
    assert "sbarenda" not in text
    assert tomllib.loads(text)["mcp_servers"]["figma"]["command"] == "npx"
    assert "# мои настройки" in text


def test_replace_existing_own(tmp_path):
    codex.add_site(tmp_path, "sbarenda", URL, ENV)
    codex.add_site(tmp_path, "sbarenda", "https://new.ru/mcp/", ENV)
    assert codex.list_sites(tmp_path) == {"sbarenda": "https://new.ru/mcp/"}


def test_bad_toml_untouched(tmp_path):
    cfg(tmp_path).parent.mkdir()
    cfg(tmp_path).write_text("model = \n[[", encoding="utf-8")
    with pytest.raises(ConfigError) as error:
        codex.add_site(tmp_path, "sbarenda", URL, ENV)
    assert "config.toml" in str(error.value)
    assert cfg(tmp_path).read_text(encoding="utf-8") == "model = \n[["


def test_codex_home(tmp_path, monkeypatch):
    other = tmp_path / "ch"
    monkeypatch.setenv("CODEX_HOME", str(other))
    codex.add_site(tmp_path, "sbarenda", URL, ENV)
    assert (other / "config.toml").is_file()
    assert codex.config_dir(tmp_path) == other

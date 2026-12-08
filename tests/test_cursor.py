import json

import pytest

from installer.clients import cursor
from installer.fsutil import ConfigError

URL = "https://sbarenda.ru/mcp/"
ENV = "SB_RA_TOKEN_SBARENDA"


def mcp(home):
    return home / ".cursor" / "mcp.json"


def test_detected(tmp_path):
    assert not cursor.detected(tmp_path)
    (tmp_path / ".cursor").mkdir()
    assert cursor.detected(tmp_path)


def test_add_to_missing_file(tmp_path):
    (tmp_path / ".cursor").mkdir()
    cursor.add_site(tmp_path, "sbarenda", URL, ENV)
    assert json.loads(mcp(tmp_path).read_text(encoding="utf-8")) == {"mcpServers": {"sbarenda": {"url": URL, "headers": {"X-Remote-Ai-Token": "${env:SB_RA_TOKEN_SBARENDA}"}}}}
    assert not (tmp_path / ".cursor" / "mcp.json.bak-bx-site-mcp").exists()


def test_add_keeps_foreign_entries_and_backup_once(tmp_path):
    (tmp_path / ".cursor").mkdir()
    original = {"mcpServers": {"figma": {"command": "npx", "args": ["x"]}}, "other": 1}
    mcp(tmp_path).write_text(json.dumps(original), encoding="utf-8")
    cursor.add_site(tmp_path, "sbarenda", URL, ENV)
    data = json.loads(mcp(tmp_path).read_text(encoding="utf-8"))
    assert data["mcpServers"]["figma"] == original["mcpServers"]["figma"]
    assert data["other"] == 1
    backup = tmp_path / ".cursor" / "mcp.json.bak-bx-site-mcp"
    assert json.loads(backup.read_text(encoding="utf-8")) == original
    cursor.add_site(tmp_path, "dev", "https://dev.example.ru/mcp/", "SB_RA_TOKEN_DEV")
    assert json.loads(backup.read_text(encoding="utf-8")) == original


def test_list_only_own(tmp_path):
    (tmp_path / ".cursor").mkdir()
    mcp(tmp_path).write_text(json.dumps({"mcpServers": {"figma": {"url": "https://f/"}}}), encoding="utf-8")
    cursor.add_site(tmp_path, "sbarenda", URL, ENV)
    assert cursor.list_sites(tmp_path) == {"sbarenda": URL}


def test_remove_only_own(tmp_path):
    (tmp_path / ".cursor").mkdir()
    mcp(tmp_path).write_text(json.dumps({"mcpServers": {"foreign": {"url": "https://f/"}}}), encoding="utf-8")
    cursor.add_site(tmp_path, "sbarenda", URL, ENV)
    cursor.remove_site(tmp_path, "sbarenda")
    cursor.remove_site(tmp_path, "foreign")
    assert json.loads(mcp(tmp_path).read_text(encoding="utf-8"))["mcpServers"] == {"foreign": {"url": "https://f/"}}


@pytest.mark.parametrize("text", ["{broken", '{"mcpServers": {} // c\n}', "[]", '{"mcpServers": []}'])
def test_bad_file_untouched(tmp_path, text):
    (tmp_path / ".cursor").mkdir()
    mcp(tmp_path).write_text(text, encoding="utf-8")
    with pytest.raises(ConfigError) as error:
        cursor.add_site(tmp_path, "sbarenda", URL, ENV)
    assert "mcp.json" in str(error.value)
    assert mcp(tmp_path).read_text(encoding="utf-8") == text


def test_empty_file_treated_as_new(tmp_path):
    (tmp_path / ".cursor").mkdir()
    mcp(tmp_path).write_text("", encoding="utf-8")
    cursor.add_site(tmp_path, "sbarenda", URL, ENV)
    assert "sbarenda" in json.loads(mcp(tmp_path).read_text(encoding="utf-8"))["mcpServers"]


def test_has_key_any_entry(tmp_path):
    (tmp_path / ".cursor").mkdir()
    mcp(tmp_path).write_text(json.dumps({"mcpServers": {"figma": {"command": "npx"}}}), encoding="utf-8")
    assert cursor.has_key(tmp_path, "figma")
    assert not cursor.has_key(tmp_path, "sbarenda")


def test_non_utf8_file_is_config_error(tmp_path):
    (tmp_path / ".cursor").mkdir()
    mcp(tmp_path).write_bytes(b'{"a": "\xff"}')
    with pytest.raises(ConfigError):
        cursor.list_sites(tmp_path)

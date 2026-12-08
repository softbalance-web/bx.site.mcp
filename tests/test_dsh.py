import pytest

from installer.clients import dsh
from installer.fsutil import ConfigError

URL = "https://example.ru/mcp/"
ENV = "SB_RA_TOKEN_EXAMPLE"
FOREIGN = """# мой патч
- insert:
    - id: linear
      name: '@deepseek-ai/dsh-linear'
    - id: mcp-web
      name: '@deepseek-ai/dsh-mcp-client'
      config:
        serverName: web
        transport: streamable-http
        url: http://localhost:3000/mcp
        headers:
          Authorization: !!js '`Bearer ${process.env.MCP_TOKEN}`'
"""


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    monkeypatch.delenv("DSH_HOME", raising=False)
    monkeypatch.setattr(dsh.shutil, "which", lambda name: None)


def patch(home):
    return home / ".dsh" / "cordis.patch.yml"


def load(home):
    from ruamel.yaml import YAML
    return YAML(typ="rt").load(patch(home).read_text(encoding="utf-8"))


def test_detected(tmp_path):
    assert not dsh.detected(tmp_path)
    (tmp_path / ".dsh").mkdir()
    assert dsh.detected(tmp_path)


def test_add_new_file(tmp_path):
    dsh.add_site(tmp_path, "example", URL, ENV)
    rows = load(tmp_path)[0]["insert"]
    assert len(rows) == 1
    row = rows[0]
    assert row["id"] == "bx-site-example"
    assert row["name"] == "@deepseek-ai/dsh-mcp-client"
    assert dict(row["config"]) == {
        "serverName": "example", "transport": "streamable-http", "url": URL, "expandTemplates": True,
        "headers": {"X-Remote-Ai-Token": "${credential:SB_RA_TOKEN_EXAMPLE}"},
    }
    assert dsh.list_sites(tmp_path) == {"example": URL}


def test_add_keeps_foreign_text(tmp_path):
    patch(tmp_path).parent.mkdir()
    patch(tmp_path).write_text(FOREIGN, encoding="utf-8")
    dsh.add_site(tmp_path, "example", URL, ENV)
    text = patch(tmp_path).read_text(encoding="utf-8")
    assert text.startswith(FOREIGN)
    assert dsh.list_sites(tmp_path) == {"example": URL}
    assert dsh.has_key(tmp_path, "web")
    assert not dsh.has_key(tmp_path, "other")


def test_remove_only_own(tmp_path):
    patch(tmp_path).parent.mkdir()
    patch(tmp_path).write_text(FOREIGN, encoding="utf-8")
    dsh.add_site(tmp_path, "example", URL, ENV)
    dsh.add_site(tmp_path, "example", "https://new.ru/mcp/", ENV)
    assert dsh.list_sites(tmp_path) == {"example": "https://new.ru/mcp/"}
    dsh.remove_site(tmp_path, "example")
    dsh.remove_site(tmp_path, "web")
    assert patch(tmp_path).read_text(encoding="utf-8") == FOREIGN


def test_bad_yaml_untouched(tmp_path):
    patch(tmp_path).parent.mkdir()
    patch(tmp_path).write_text("- insert: [\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="cordis.patch.yml"):
        dsh.add_site(tmp_path, "example", URL, ENV)
    assert patch(tmp_path).read_text(encoding="utf-8") == "- insert: [\n"


def test_map_top_level_refused(tmp_path):
    patch(tmp_path).parent.mkdir()
    patch(tmp_path).write_text("a: 1\n", encoding="utf-8")
    with pytest.raises(ConfigError):
        dsh.add_site(tmp_path, "example", URL, ENV)


def test_dsh_home(tmp_path, monkeypatch):
    monkeypatch.setenv("DSH_HOME", str(tmp_path / "dh"))
    dsh.add_site(tmp_path, "example", URL, ENV)
    assert (tmp_path / "dh" / "cordis.patch.yml").is_file()
    assert dsh.skill_dir(tmp_path) == tmp_path / "dh" / "skills"

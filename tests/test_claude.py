import json
import subprocess

import pytest

from installer.clients import claude
from installer.fsutil import ConfigError

URL = "https://sbarenda.ru/mcp/"
ENV = "SB_RA_TOKEN_SBARENDA"


class Run:
    def __init__(self, answers=None):
        self.calls = []
        self.inputs = []
        self.answers = answers or {}

    def __call__(self, args, **kwargs):

        self.calls.append(args)
        self.inputs.append(kwargs.get("input"))
        for prefix, (code, out) in self.answers.items():
            if " ".join(args).startswith(prefix):
                return subprocess.CompletedProcess(args, code, out, "boom" if code else "")
        return subprocess.CompletedProcess(args, 0, "", "")


@pytest.fixture(autouse=True)
def claude_on_path(monkeypatch):
    monkeypatch.setattr(claude.shutil, "which", lambda name: "claude")


@pytest.fixture
def run(monkeypatch):
    fake = Run()
    monkeypatch.setattr(claude, "run", fake)
    return fake


def write_claude_json(home, servers):
    (home / ".claude.json").write_text(json.dumps({"projects": {"/p": {"mcpServers": {"x": {}}}}, "mcpServers": servers}), encoding="utf-8")


def test_list_sites_only_own(tmp_path):
    write_claude_json(tmp_path, {
        "sbarenda": {"type": "http", "url": URL, "headersHelper": f"{tmp_path}/.bx-site-mcp/bin/mcp-header {ENV}"},
        "old": {"type": "http", "url": "https://o/mcp/", "headers": {"X-Remote-Ai-Token": "${X}"}},
        "figma": {"command": "npx"},
    })
    assert claude.list_sites(tmp_path) == {"sbarenda": URL, "old": "https://o/mcp/"}


def test_list_sites_no_file(tmp_path):
    assert claude.list_sites(tmp_path) == {}


def test_add_site(tmp_path, run, monkeypatch):
    monkeypatch.setattr(claude, "WINDOWS", False)
    claude.add_site(tmp_path, "sbarenda", URL, ENV)
    assert len(run.calls) == 1
    assert run.calls[0][:6] == ["claude", "mcp", "add-json", "-s", "user", "sbarenda"]
    assert json.loads(run.calls[0][6]) == {"type": "http", "url": URL, "headersHelper": f"{tmp_path}/.bx-site-mcp/bin/mcp-header {ENV}"}
    assert run.inputs[0] is None


def test_add_site_windows_uses_env_header(tmp_path, run, monkeypatch):
    monkeypatch.setattr(claude, "WINDOWS", True)
    claude.add_site(tmp_path, "sbarenda", URL, ENV)
    assert json.loads(run.calls[0][6]) == {"type": "http", "url": URL, "headers": {"X-Remote-Ai-Token": "${" + ENV + "}"}}


def test_add_site_cmd_wrapper_uses_stdin(tmp_path, run, monkeypatch):
    monkeypatch.setattr(claude, "WINDOWS", True)
    monkeypatch.setattr(claude.shutil, "which", lambda name: "C:\\npm\\claude.cmd")
    claude.add_site(tmp_path, "sbarenda", URL, ENV)
    assert run.calls[0] == ["C:\\npm\\claude.cmd", "mcp", "add-json", "-s", "user", "sbarenda", "-"]
    assert json.loads(run.inputs[0])["url"] == URL


def test_claude_resolved_by_full_path(tmp_path, monkeypatch):
    fake = Run()
    monkeypatch.setattr(claude, "run", fake)
    monkeypatch.setattr(claude.shutil, "which", lambda name: "C:\\Users\\u\\.local\\bin\\claude.cmd")
    claude.remove_site(tmp_path, "nothing")
    claude.ensure_plugin()
    assert fake.calls[0][0] == "C:\\Users\\u\\.local\\bin\\claude.cmd"


def test_add_replaces_own(tmp_path, run):
    write_claude_json(tmp_path, {"sbarenda": {"type": "http", "url": "https://old/mcp/", "headersHelper": f"{tmp_path}/.bx-site-mcp/bin/mcp-header {ENV}"}})
    claude.add_site(tmp_path, "sbarenda", URL, ENV)
    assert run.calls[0] == ["claude", "mcp", "remove", "-s", "user", "sbarenda"]
    assert run.calls[1][2] == "add-json"


def test_add_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(claude, "run", Run({"claude mcp add-json": (1, "")}))
    with pytest.raises(ConfigError, match="boom"):
        claude.add_site(tmp_path, "sbarenda", URL, ENV)


def test_remove_only_own(tmp_path, run):
    write_claude_json(tmp_path, {"figma": {"command": "npx"}})
    claude.remove_site(tmp_path, "figma")
    assert run.calls == []
    write_claude_json(tmp_path, {"s": {"url": URL, "headersHelper": "/x/.bx-site-mcp/bin/mcp-header E"}})
    claude.remove_site(tmp_path, "s")
    assert run.calls == [["claude", "mcp", "remove", "-s", "user", "s"]]


def test_ensure_plugin_new(monkeypatch):
    fake = Run({"claude plugin marketplace list": (0, "[]")})
    monkeypatch.setattr(claude, "run", fake)
    assert claude.ensure_plugin() is None
    assert fake.calls[-1] == ["claude", "plugin", "install", "bx-site-mcp", "--marketplace", "softbalance-web/bx.site.mcp", "-s", "user"]


def test_ensure_plugin_update(monkeypatch):
    fake = Run({"claude plugin marketplace list": (0, json.dumps([{"name": "softbalance"}]))})
    monkeypatch.setattr(claude, "run", fake)
    assert claude.ensure_plugin() is None
    assert ["claude", "plugin", "marketplace", "update", "softbalance"] in fake.calls
    assert fake.calls[-1] == ["claude", "plugin", "update", "bx-site-mcp@softbalance"]


def test_ensure_plugin_update_falls_back_to_install(monkeypatch):
    fake = Run({"claude plugin marketplace list": (0, json.dumps([{"name": "softbalance"}])), "claude plugin update": (1, "")})
    monkeypatch.setattr(claude, "run", fake)
    assert claude.ensure_plugin() is None
    assert fake.calls[-1] == ["claude", "plugin", "install", "bx-site-mcp@softbalance", "-s", "user"]


def test_ensure_plugin_warning(monkeypatch):
    monkeypatch.setattr(claude, "run", Run({"claude plugin marketplace list": (0, "[]"), "claude plugin install": (1, "")}))
    warning = claude.ensure_plugin()
    assert "boom" in warning


def test_has_key_any_entry(tmp_path):
    write_claude_json(tmp_path, {"figma": {"command": "npx"}})
    assert claude.has_key(tmp_path, "figma")
    assert not claude.has_key(tmp_path, "sbarenda")

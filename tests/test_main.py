import json
import tomllib

import pytest

from installer.__main__ import main
from installer.clients import codex, cursor
from installer.probe import ProbeError, SiteInfo

TOKEN = "secret-token-123"


class Store:
    def __init__(self):
        self.values = {}

    def set(self, name, value):
        self.values[name] = value

    def get(self, name):
        return self.values.get(name)

    def delete(self, name):
        self.values.pop(name, None)


class Script:
    """Ответы пользователя по очереди; лишний вопрос — ошибка теста."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.questions = []

    def __call__(self, prompt=""):
        self.questions.append(prompt)
        if not self.answers:
            raise AssertionError("лишний вопрос: " + prompt)
        return self.answers.pop(0)


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.delenv("CODEX_HOME", raising=False)
    monkeypatch.delenv("SB_REMOTE_AI_CONFIG", raising=False)
    monkeypatch.setattr(codex.shutil, "which", lambda name: None)
    (tmp_path / ".cursor").mkdir()
    (tmp_path / ".codex").mkdir()
    (tmp_path / ".codex" / "config.toml").write_text("", encoding="utf-8")
    return tmp_path


def ok_probe(url, token):
    assert token == TOKEN
    return SiteInfo("sbarenda.ru", True, "1.6.0", ["Блог"])


def run(home, answers, probe=ok_probe, store=None, secret=TOKEN, deps_calls=None):
    lines = []
    store = store or Store()
    calls = deps_calls if deps_calls is not None else []
    code = main(home=home, ask=Script(*answers), ask_secret=lambda prompt="": secret, out=lines.append,
                probe=probe, store=store, clients=[cursor, codex], windows=True, ensure_deps=lambda: calls.append(1) or True)
    return code, "\n".join(map(str, lines)), store


def files_text(home):
    return "".join(p.read_text(encoding="utf-8", errors="replace") for p in home.rglob("*") if p.is_file())


def test_add_site_full(env):
    code, out, store = run(env, ["sbarenda.ru", "", "", "н"])
    assert code == 0
    assert store.values == {"SB_RA_TOKEN_SBARENDA": TOKEN}
    assert cursor.list_sites(env) == {"sbarenda": "https://sbarenda.ru/mcp/"}
    assert codex.list_sites(env) == {"sbarenda": "https://sbarenda.ru/mcp/"}
    sites = json.loads((env / ".bx-site-mcp" / "sites.json").read_text(encoding="utf-8"))["sites"]
    assert sites["sbarenda"]["tokenEnv"] == "SB_RA_TOKEN_SBARENDA"
    assert (env / ".codex" / "skills" / "bx-site-publish-article" / "SKILL.md").is_file()
    assert "боевой" in out and "Блог" in out and "Перезапустите" in out
    assert "Cursor: /bx-site-publish-article" in out and "Codex: $bx-site-publish-article" in out
    assert TOKEN not in out
    assert TOKEN not in files_text(env)


def test_probe_error_writes_nothing(env):
    def bad(url, token):
        raise ProbeError("Неверный токен")
    code, out, store = run(env, ["sbarenda.ru", "н"], probe=bad)
    assert "Неверный токен" in out
    assert store.values == {}
    assert not (env / ".cursor" / "mcp.json").exists()
    assert not (env / ".bx-site-mcp" / "sites.json").exists()


def test_bad_url(env):
    code, out, store = run(env, ["http://sbarenda.ru", "н"])
    assert "https" in out
    assert store.values == {}


def test_custom_key(env):
    run(env, ["sbarenda.ru", "prod", "", "н"])
    assert cursor.list_sites(env) == {"prod": "https://sbarenda.ru/mcp/"}


def test_busy_key_declined(env):
    store = Store()
    run(env, ["sbarenda.ru", "", "", "н"], store=store)
    code, out, store = run(env, ["1", "other.ru", "sbarenda", "н", "0"], store=store)
    assert cursor.list_sites(env) == {"sbarenda": "https://sbarenda.ru/mcp/"}


def test_remove_site(env):
    store = Store()
    run(env, ["sbarenda.ru", "", "", "н"], store=store)
    code, out, store = run(env, ["2", "1", "0"], store=store)
    assert cursor.list_sites(env) == {}
    assert codex.list_sites(env) == {}
    assert store.values == {}
    assert json.loads((env / ".bx-site-mcp" / "sites.json").read_text(encoding="utf-8"))["sites"] == {}


def test_no_clients(tmp_path, monkeypatch):
    monkeypatch.delenv("CODEX_HOME", raising=False)
    monkeypatch.setattr(codex.shutil, "which", lambda name: None)
    code, out, store = run(tmp_path, [])
    assert code == 1
    assert "Не нашёл" in out


def test_interrupt(env):
    def stop(prompt=""):
        raise KeyboardInterrupt
    lines = []
    code = main(home=env, ask=stop, ask_secret=stop, out=lines.append, probe=ok_probe, store=Store(), clients=[cursor, codex], windows=True, ensure_deps=lambda: True)
    assert code == 130
    assert "Прервано" in "\n".join(lines)


def test_old_config_note(env, monkeypatch):
    monkeypatch.setenv("SB_REMOTE_AI_CONFIG", "/x/old.json")
    code, out, store = run(env, ["sbarenda.ru", "", "", "н"])
    assert "SB_REMOTE_AI_CONFIG" in out and "/x/old.json" in out


def test_broken_cursor_file_stops_add(env):
    (env / ".cursor" / "mcp.json").write_text("{broken", encoding="utf-8")
    code, out, store = run(env, ["sbarenda.ru", "", "н"])
    assert "mcp.json" in out
    assert out.count("mcp.json") <= 2
    assert (env / ".cursor" / "mcp.json").read_text(encoding="utf-8") == "{broken"
    assert codex.list_sites(env) == {}
    assert store.values == {}
    assert not (env / ".bx-site-mcp" / "sites.json").exists()
    assert "Готово" not in out


def test_foreign_entry_with_same_key_not_overwritten(env):
    (env / ".cursor" / "mcp.json").write_text('{"mcpServers": {"sbarenda": {"command": "my-own-server"}}}', encoding="utf-8")
    code, out, store = run(env, ["sbarenda.ru", "", "н"])
    assert "sbarenda" in out and "другое имя" in out
    assert json.loads((env / ".cursor" / "mcp.json").read_text(encoding="utf-8"))["mcpServers"]["sbarenda"] == {"command": "my-own-server"}
    assert store.values == {}
    assert codex.list_sites(env) == {}


def test_os_error_in_client_no_traceback(env, monkeypatch):
    def boom(*args, **kwargs):
        raise PermissionError("файл занят")
    monkeypatch.setattr(codex, "add_site", boom)
    code, out, store = run(env, ["sbarenda.ru", "", "", "н"])
    assert code == 0
    assert "файл занят" in out


def test_skill_installed_for_every_client_dir(env, monkeypatch):
    from installer.clients import dsh, opencode
    monkeypatch.delenv("DSH_HOME", raising=False)
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    monkeypatch.setattr(opencode, "cli_major", lambda: None)
    monkeypatch.setattr(opencode, "WINDOWS", True)
    (env / ".config" / "opencode").mkdir(parents=True)
    (env / ".dsh").mkdir()
    lines = []
    code = main(home=env, ask=Script("sbarenda.ru", "", "", "н"), ask_secret=lambda prompt="": TOKEN, out=lines.append,
                probe=ok_probe, store=Store(), clients=[cursor, codex, opencode, dsh], windows=True, ensure_deps=lambda: True)
    assert code == 0
    for folder in (env / ".codex" / "skills", env / ".config" / "opencode" / "skills", env / ".dsh" / "skills"):
        assert (folder / "bx-site-publish-article" / "SKILL.md").is_file(), folder
    assert opencode.list_sites(env) == {"sbarenda": "https://sbarenda.ru/mcp/"}
    assert dsh.list_sites(env) == {"sbarenda": "https://sbarenda.ru/mcp/"}


def test_markitdown_checked_every_run(env):
    calls = []
    run(env, ["sbarenda.ru", "", "", "н"], deps_calls=calls)
    assert calls == [1]


def test_add_token_visible_fallback(env, monkeypatch):
    monkeypatch.delenv("BX_SITE_MCP_TOKEN", raising=False)
    code, out, store = run(env, ["sbarenda.ru", "", " " + TOKEN + "\n", "", "", "н"], secret="\x16")
    assert code == 0
    assert "Ctrl+V" in out
    assert store.values == {"SB_RA_TOKEN_SBARENDA": TOKEN}
    assert TOKEN not in out


def test_add_token_visible_fallback_declined(env, monkeypatch):
    monkeypatch.delenv("BX_SITE_MCP_TOKEN", raising=False)
    code, out, store = run(env, ["sbarenda.ru", "н", "н"], secret="")
    assert store.values == {}
    assert "не введён" in out


def test_add_token_from_env(env, monkeypatch):
    monkeypatch.setenv("BX_SITE_MCP_TOKEN", TOKEN)

    def no_secret(prompt=""):
        raise AssertionError("скрытый ввод не нужен")

    lines = []
    store = Store()
    code = main(home=env, ask=Script("sbarenda.ru", "", "", "н"), ask_secret=no_secret, out=lines.append,
                probe=ok_probe, store=store, clients=[cursor, codex], windows=True, ensure_deps=lambda: True)
    assert code == 0 and store.values == {"SB_RA_TOKEN_SBARENDA": TOKEN}
    assert "BX_SITE_MCP_TOKEN" in "\n".join(lines)

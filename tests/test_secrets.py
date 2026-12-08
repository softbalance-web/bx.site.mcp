import os
import stat
import sys
import types

import pytest

from installer import secrets


def test_file_store(tmp_path):
    store = secrets.FileStore(tmp_path)
    path = tmp_path / ".bx-site-mcp" / "env"
    path.parent.mkdir()
    path.write_text("# comment\nOTHER=1\n", encoding="utf-8")
    store.set("SB_RA_TOKEN_A", "one")
    store.set("SB_RA_TOKEN_A", "two")
    store.set("SB_RA_TOKEN_B", "b")
    assert store.get("SB_RA_TOKEN_A") == "two"
    store.delete("SB_RA_TOKEN_B")
    assert store.get("SB_RA_TOKEN_B") is None
    assert path.read_text(encoding="utf-8") == "# comment\nOTHER=1\nSB_RA_TOKEN_A=two\n"
    if os.name == "posix":
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
        assert stat.S_IMODE(path.parent.stat().st_mode) == 0o700


def test_file_store_missing(tmp_path):
    assert secrets.FileStore(tmp_path).get("X") is None
    secrets.FileStore(tmp_path).delete("X")


def test_store_by_platform(tmp_path, monkeypatch):
    monkeypatch.setattr(secrets.sys, "platform", "linux")
    assert isinstance(secrets.store(tmp_path), secrets.FileStore)


class FakeWinreg(types.SimpleNamespace):
    def __init__(self):
        super().__init__(HKEY_CURRENT_USER="HKCU", KEY_ALL_ACCESS=1, KEY_READ=2, REG_SZ=1, values={}, opened=[])

    def OpenKey(self, root, path, reserved=0, access=0):
        self.opened.append((root, path))
        return self

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def SetValueEx(self, key, name, reserved, kind, value):
        self.values[name] = (kind, value)

    def QueryValueEx(self, key, name):
        if name not in self.values:
            raise FileNotFoundError(name)
        return self.values[name][1], self.values[name][0]

    def DeleteValue(self, key, name):
        if name not in self.values:
            raise FileNotFoundError(name)
        del self.values[name]


def test_win_store(monkeypatch):
    reg = FakeWinreg()
    sent = []
    store = secrets.WinStore(winreg=reg, broadcast=lambda: sent.append(1))
    monkeypatch.delenv("SB_RA_TOKEN_A", raising=False)
    store.set("SB_RA_TOKEN_A", "tok")
    assert reg.values["SB_RA_TOKEN_A"] == (1, "tok")
    assert reg.opened[0] == ("HKCU", "Environment")
    assert os.environ["SB_RA_TOKEN_A"] == "tok"
    assert store.get("SB_RA_TOKEN_A") == "tok"
    store.delete("SB_RA_TOKEN_A")
    store.delete("SB_RA_TOKEN_A")
    assert store.get("SB_RA_TOKEN_A") is None
    assert "SB_RA_TOKEN_A" not in os.environ
    assert len(sent) == 2


def test_file_store_no_backup_copy(tmp_path):
    store = secrets.FileStore(tmp_path)
    store.set("A", "1")
    store.set("A", "2")
    assert sorted(p.name for p in (tmp_path / ".bx-site-mcp").iterdir()) == ["env", "tokens"]


def test_file_store_token_files(tmp_path):
    store = secrets.FileStore(tmp_path)
    store.set("SB_RA_TOKEN_A", "tok")
    token = tmp_path / ".bx-site-mcp" / "tokens" / "SB_RA_TOKEN_A"
    assert token.read_text(encoding="utf-8") == "tok"
    if os.name == "posix":
        assert stat.S_IMODE(token.stat().st_mode) == 0o600
        assert stat.S_IMODE(token.parent.stat().st_mode) == 0o700
    store.delete("SB_RA_TOKEN_A")
    assert not token.exists()

from installer.clients import claude, codex, cursor, dsh, for_platform, opencode


def test_windows_clients():
    assert for_platform("win32") == [cursor, codex, claude, opencode, dsh]


def test_linux_clients():
    assert for_platform("linux") == [claude, opencode]

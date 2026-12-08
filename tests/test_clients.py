from installer.clients import claude, codex, cursor, for_platform


def test_windows_clients():
    assert for_platform("win32") == [cursor, codex, claude]


def test_linux_clients():
    assert for_platform("linux") == [claude]

"""Клиенты, к которым подключаются сайты, — по ОС."""
import sys


def for_platform(platform: str | None = None) -> list:
    from installer.clients import claude, codex, cursor, dsh, opencode

    # DeepSeek Harness на Linux пока нет: токен он берёт только из переменной окружения, а на Linux токен — в файле
    return [cursor, codex, claude, opencode, dsh] if (platform or sys.platform) == "win32" else [claude, opencode]

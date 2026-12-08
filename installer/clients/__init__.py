"""Клиенты, к которым подключаются сайты, — по ОС."""
import sys


def for_platform(platform: str | None = None) -> list:
    from installer.clients import claude, codex, cursor

    return [cursor, codex, claude] if (platform or sys.platform) == "win32" else [claude]

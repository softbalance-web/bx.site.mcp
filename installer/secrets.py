"""Где лежит токен сайта.

Windows — переменная окружения пользователя (реестр HKCU\\Environment): её видят Cursor и Codex после перезапуска.
Linux — строка ИМЯ=значение в ~/.bx-site-mcp/env (права 600): её читают headersHelper Claude и скрипт фото.
"""
import os
import sys
from pathlib import Path

from installer.fsutil import write_atomic


class FileStore:
    def __init__(self, home: Path):
        self.file = home / ".bx-site-mcp" / "env"

    def _lines(self) -> list[str]:
        return self.file.read_text(encoding="utf-8").splitlines() if self.file.is_file() else []

    def _write(self, lines: list[str]) -> None:
        self.file.parent.mkdir(parents=True, exist_ok=True)
        os.chmod(self.file.parent, 0o700)
        old = os.umask(0o077)
        try:
            write_atomic(self.file, "".join(line + "\n" for line in lines), backup=False)
        finally:
            os.umask(old)
        os.chmod(self.file, 0o600)

    @staticmethod
    def _is(line: str, name: str) -> bool:
        key, sep, _ = line.partition("=")
        return sep == "=" and key.strip() == name

    def _token_file(self, name: str) -> Path:
        return self.file.parent / "tokens" / name

    def get(self, name: str) -> str | None:
        for line in self._lines():
            if self._is(line, name):
                return line.partition("=")[2].strip()
        return None

    def set(self, name: str, value: str) -> None:
        self._write([line for line in self._lines() if not self._is(line, name)] + [f"{name}={value}"])
        # отдельный файл с одним токеном — для клиентов, которые читают токен из файла (OpenCode: {file:…})
        token = self._token_file(name)
        token.parent.mkdir(mode=0o700, exist_ok=True)
        os.chmod(token.parent, 0o700)
        old = os.umask(0o077)
        try:
            write_atomic(token, value, backup=False)
        finally:
            os.umask(old)
        os.chmod(token, 0o600)

    def delete(self, name: str) -> None:
        self._token_file(name).unlink(missing_ok=True)
        lines = self._lines()
        kept = [line for line in lines if not self._is(line, name)]
        if kept != lines:
            self._write(kept)


def _broadcast() -> None:
    """Сообщить Windows (Проводнику), что переменные пользователя изменились: новые окна их увидят."""
    import ctypes
    from ctypes import wintypes

    result = wintypes.DWORD()
    ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x001A, 0, "Environment", 0x0002, 5000, ctypes.byref(result))


class WinStore:
    PATH = "Environment"

    def __init__(self, winreg=None, broadcast=_broadcast):
        if winreg is None:
            import winreg as winreg_module

            winreg = winreg_module
        self.reg = winreg
        self.broadcast = broadcast

    def get(self, name: str) -> str | None:
        try:
            with self.reg.OpenKey(self.reg.HKEY_CURRENT_USER, self.PATH, 0, self.reg.KEY_READ) as key:
                return str(self.reg.QueryValueEx(key, name)[0])
        except FileNotFoundError:
            return None

    def set(self, name: str, value: str) -> None:
        with self.reg.OpenKey(self.reg.HKEY_CURRENT_USER, self.PATH, 0, self.reg.KEY_ALL_ACCESS) as key:
            self.reg.SetValueEx(key, name, 0, self.reg.REG_SZ, value)
        os.environ[name] = value
        self.broadcast()

    def delete(self, name: str) -> None:
        try:
            with self.reg.OpenKey(self.reg.HKEY_CURRENT_USER, self.PATH, 0, self.reg.KEY_ALL_ACCESS) as key:
                self.reg.DeleteValue(key, name)
        except FileNotFoundError:
            os.environ.pop(name, None)
            return
        os.environ.pop(name, None)
        self.broadcast()


def store(home: Path):
    return WinStore() if sys.platform == "win32" else FileStore(home)

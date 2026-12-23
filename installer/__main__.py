"""Установщик bx.site.mcp: подключает сайты с модулем «СБ: Remote AI» к Cursor и Codex (Windows) или Claude Code (Linux)."""
import getpass
import http.client
import os
import subprocess
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

from installer import VERSION, deps, registry, secrets, skill
from installer import probe as probe_module
from installer.clients import for_platform
from installer.fsutil import ConfigError
from installer.keys import env_name, key_suggestion, normalize_url

SOURCE = Path(__file__).resolve().parent.parent
YES = {"д", "да", "y", "yes"}
TOKEN_ENV = "BX_SITE_MCP_TOKEN"
KEY_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,39}")


class Installer:
    def __init__(self, home, ask, ask_secret, out, probe, store, clients, windows, ensure_deps):
        self.home, self.ask, self.ask_secret, self.out = home, ask, ask_secret, out
        self.probe, self.store, self.windows = probe, store, windows
        self.ensure_deps = ensure_deps
        self.found = [client for client in clients if client.detected(home)]
        self.changed = False
        self.reported: set[str] = set()

    def warn(self, text: str) -> None:
        if text not in self.reported:
            self.reported.add(text)
            self.out(f"! {text}")

    def safely(self, action) -> None:
        """Ошибка файла, реестра или команды клиента — сообщение и возврат в меню, без трассировки."""
        try:
            action()
        except (OSError, ValueError, subprocess.SubprocessError, http.client.HTTPException) as error:
            self.out(f"! Не получилось: {error}")

    def confirm(self, question: str, default: bool) -> bool:
        answer = self.ask(question + (" [Д/н]: " if default else " [д/Н]: ")).strip().lower()
        return default if answer == "" else answer in YES

    def connected(self) -> dict[str, str]:
        sites = {key: str(entry.get("mcpUrl", "")) for key, entry in registry.load(self.home).items()}
        for client in self.found:
            try:
                for key, url in client.list_sites(self.home).items():
                    sites.setdefault(key, url)
            except ConfigError as error:
                self.warn(str(error))
        return sites

    def read_token(self) -> str | None:
        """Токен: переменная BX_SITE_MCP_TOKEN, скрытый ввод; не принят — видимый ввод (в нём вставка работает в любой консоли)."""
        preset = os.environ.get(TOKEN_ENV, "")
        if preset.strip():
            token, problem = probe_module.clean_token(preset)
            if not problem:
                self.out(f"Токен взят из переменной {TOKEN_ENV}.")
                return token
            self.out(f"! Переменная {TOKEN_ENV}: {problem}")
        token, problem = probe_module.clean_token(
            self.ask_secret("Токен из админки сайта («СБ: Remote AI» → «Токены», ввод не виден): "))
        if not problem:
            return token
        self.out(f"! {problem}")
        if not self.confirm("Ввести токен ещё раз видимым текстом (он будет на экране, вставка — Ctrl+V или правой кнопкой)?", True):
            return None
        token, problem = probe_module.clean_token(self.ask("Токен: "))
        if problem:
            self.out(f"! {problem}")
            self.out(f"Можно задать токен переменной окружения {TOKEN_ENV} и запустить установщик снова.")
            return None
        return token

    def add(self) -> None:
        try:
            url = normalize_url(self.ask("Адрес сайта (например https://example.ru): "))
        except ValueError as error:
            self.out(f"! {error}: адрес должен начинаться с https://")
            return
        token = self.read_token()
        if token is None:
            return
        self.out("Проверяю токен на сайте…")
        try:
            info = self.probe(url, token)
        except probe_module.ProbeError as error:
            self.out(f"! {error}")
            return
        kind = "боевой" if info.prod else "тестовый"
        blocks = ", ".join(info.iblocks) if info.iblocks else "нет доступных"
        self.out(f"Сайт: {info.title} ({kind}), модуль {info.version}, инфоблоки: {blocks}")
        suggestion = key_suggestion(info.title, urlsplit(url).hostname or "")
        key = self.ask(f"Короткое имя сайта для агента [{suggestion}]: ").strip().lower() or suggestion
        if not KEY_RE.fullmatch(key):
            self.out("! Имя — латиница, цифры и дефис, до 40 символов.")
            return
        busy = self.connected().get(key)
        if busy and busy != url and not self.confirm(f"Имя {key} уже занято сайтом {busy}. Заменить?", False):
            return
        for client in self.found:
            try:
                foreign = client.has_key(self.home, key) and key not in client.list_sites(self.home)
            except ConfigError as error:
                self.out(f"! {client.NAME}: {error}")
                self.out("Сайт не подключён: сначала исправьте файл.")
                return
            if foreign:
                self.out(f"! В {client.NAME} уже есть запись {key}, созданная не установщиком. Выберите другое имя.")
                return
        names = ", ".join(client.NAME for client in self.found)
        if not self.confirm(f"Подключить {info.title} к: {names}?", True):
            return
        env = env_name(key)
        self.store.set(env, token)
        for client in self.found:
            try:
                client.add_site(self.home, key, url, env)
            except ConfigError as error:
                self.out(f"! {client.NAME}: {error}")
        registry.put(self.home, key, info.title, url, env)
        self.changed = True
        self.out(f"Готово: {key} → {url}")

    def remove(self) -> None:
        sites = sorted(self.connected().items())
        if not sites:
            self.out("Подключённых сайтов нет.")
            return
        for number, (key, url) in enumerate(sites, 1):
            self.out(f"  {number}. {key} — {url}")
        choice = self.ask("Номер сайта для удаления (пусто — отмена): ").strip()
        if not choice.isdigit() or not 1 <= int(choice) <= len(sites):
            return
        key = sites[int(choice) - 1][0]
        env = str(registry.load(self.home).get(key, {}).get("tokenEnv") or env_name(key))
        for client in self.found:
            try:
                client.remove_site(self.home, key)
            except ConfigError as error:
                self.out(f"! {client.NAME}: {error}")
        self.store.delete(env)
        registry.drop(self.home, key)
        self.changed = True
        self.out(f"Удалён: {key}")

    def show(self) -> None:
        sites = self.connected()
        if not sites:
            self.out("Подключённых сайтов нет.")
            return
        titles = registry.load(self.home)
        names = ", ".join(client.NAME for client in self.found)
        for key, url in sorted(sites.items()):
            title = titles.get(key, {}).get("title", "")
            self.out(f"  {key} — {title or url} ({url}) → {names}")


    def publish_hint(self) -> None:
        lines = _publish_lines(self.found)
        if lines:
            self.out("\nПубликация статьи с фото — вызывайте навык явно, иначе модель может отправить только текст:")
            for line in lines:
                self.out(line)
    def refresh_skills(self) -> None:
        if not self.connected():
            return
        folders = []
        for client in self.found:
            folder = getattr(client, "skill_dir", None)
            if folder and folder(self.home) not in folders:
                folders.append(folder(self.home))
        for folder in folders:
            try:
                skill.install(folder, SOURCE)
            except OSError as error:
                self.out(f"! Не удалось поставить навык публикации в {folder}: {error}")
        for client in self.found:
            ensure = getattr(client, "ensure_plugin", None)
            if ensure:
                warning = ensure()
                if warning:
                    self.out(f"! {warning}")

    def run(self) -> int:
        self.out(f"bx.site.mcp {VERSION} — подключение сайтов к ИИ-агентам")
        if not self.found:
            wanted = "Cursor, Codex, Claude Code, OpenCode и DeepSeek Harness" if self.windows else "Claude Code и OpenCode"
            self.out(f"Не нашёл {wanted}. Установите хотя бы один и запустите команду снова.")
            return 1
        self.out("Нашёл: " + ", ".join(client.NAME for client in self.found))
        self.safely(self.ensure_deps)
        if not self.connected():
            while True:
                self.safely(self.add)
                if not self.confirm("Добавить ещё сайт?", False):
                    break
        else:
            while True:
                choice = self.ask("\n1 — добавить сайт, 2 — удалить сайт, 3 — показать подключённые, 0 — выход: ").strip()
                if choice == "1":
                    self.safely(self.add)
                elif choice == "2":
                    self.safely(self.remove)
                elif choice == "3":
                    self.safely(self.show)
                elif choice in ("0", ""):
                    break
        self.safely(self.refresh_skills)
        self.out("\nПодключённые сайты:")
        self.safely(self.show)
        old = os.environ.get("SB_REMOTE_AI_CONFIG", "").strip()
        if old:
            self.out(f"\nНайдена старая настройка SB_REMOTE_AI_CONFIG={old}. Скрипт фото теперь берёт сайты из ~/.bx-site-mcp/sites.json; старый файл (в нём может быть токен) удалите и уберите переменную.")
        self.publish_hint()
        if self.windows:
            names = " и ".join(client.NAME for client in self.found)
            self.out(f"\nПерезапустите {names} (и окна терминала), чтобы они увидели токен.")
        else:
            self.out("\nОткройте новую сессию Claude Code — сайты появятся в ней.")
        return 0


def _publish_lines(found) -> list[str]:
    """Явный вызов навыка в каждом клиенте: без него модель может опубликовать текст без фото."""
    lines = []
    for client in found:
        hint = getattr(client, "PUBLISH", "")
        if hint:
            lines.append(f"  {client.NAME}: {hint}")
    return lines


def main(argv=None, *, home: Path | None = None, ask=input, ask_secret=getpass.getpass, out=print,
         probe=probe_module.probe, store=None, clients=None, windows: bool | None = None, ensure_deps=None) -> int:
    home = home or Path.home()
    windows = sys.platform == "win32" if windows is None else windows
    installer = Installer(home, ask, ask_secret, out, probe, store or secrets.store(home),
                          clients if clients is not None else for_platform(), windows,
                          ensure_deps or (lambda: deps.ensure_markitdown(home, out=out)))
    try:
        return installer.run()
    except (KeyboardInterrupt, EOFError):
        out("\nПрервано, изменения до этого шага сохранены.")
        return 130


if __name__ == "__main__":
    sys.exit(main())

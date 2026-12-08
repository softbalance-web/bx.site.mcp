# bx.site.mcp

Подключает ИИ-агентов к сайтам на 1С-Битрикс с модулем «СБ: Remote AI» (`softbalance.remote.ai` 1.6.0 и новее) и публикует на них статьи: Markdown, Word (`.docx`), PDF. Фото статьи уменьшаются и загружаются в медиабиблиотеку сайта.

## Установка — одна команда

Перед установкой выпустите токен в админке каждого сайта: модуль «СБ: Remote AI» → вкладка «Токены».

**Windows 11 — Cursor, Codex и Claude Code.** Откройте PowerShell и вставьте:

```powershell
irm https://raw.githubusercontent.com/softbalance-web/bx.site.mcp/main/install.ps1 | iex
```

**Linux — Claude Code.** В терминале:

```bash
curl -fsSL https://raw.githubusercontent.com/softbalance-web/bx.site.mcp/main/install.sh | sh
```

Установщик спросит адрес сайта и токен (токен при вводе не виден), проверит его на сайте и покажет: «Сайт: example.ru (боевой), инфоблоки: Блог». Можно сразу добавить несколько сайтов. В конце перезапустите клиенты (Windows) или откройте новую сессию Claude Code (Linux).

Права администратора, вход в GitHub и отдельная установка Python не нужны: установщик сам ставит [uv](https://docs.astral.sh/uv/), а uv — Python.

## Добавить, удалить, обновить

Запустите ту же команду ещё раз: появится меню «добавить сайт / удалить сайт / показать подключённые». Каждый запуск заодно обновляет плагин до последней версии.

## Что делает установщик

| | Windows (Cursor, Codex, Claude Code) | Linux (Claude Code) |
|---|---|---|
| Код плагина | `%USERPROFILE%\.bx-site-mcp\` | `~/.bx-site-mcp/` |
| Токен | переменная пользователя `SB_RA_TOKEN_<ИМЯ>` | строка в `~/.bx-site-mcp/env` (права 600) |
| Подключение сайта | `~/.cursor/mcp.json`, `~/.codex/config.toml` (только свои записи; перед первой правкой — копия `*.bak-bx-site-mcp`); Claude Code — `claude mcp add-json -s user` с заголовком `${SB_RA_TOKEN_<ИМЯ>}` | `claude mcp add-json -s user`, токен отдаёт `~/.bx-site-mcp/bin/mcp-header` (headersHelper) |
| Навык публикации | `~/.codex/skills/bx-site-publish-article` (его читают и Codex, и Cursor); Claude Code — плагин `bx-site-mcp@softbalance` | плагин Claude `bx-site-mcp@softbalance` |
| Список сайтов для скрипта фото | `~/.bx-site-mcp/sites.json` (токенов в нём нет) | то же |

Токен никуда, кроме этих мест, не записывается и не попадает в чат.

Каждый сайт — отдельная MCP-запись. Сайт сам называет себя: описание каждого инструмента начинается с `[example.ru, боевой]`, первый блок каждого ответа — `Сайт: example.ru (боевой)`.

## Публикация статьи

Попросите агента: «опубликуй статью `article.docx` в блог на example.ru». Навык `bx-site-publish-article` переведёт файл в Markdown, загрузит фото скриптом `scripts/prepare_article.py` и создаст элемент инфоблока через MCP сайта.

## Если вы ставили прежнюю версию

Плагин `softbalance-remote-ai` из репозитория правил больше не обновляется. Отключите его (Claude Code: `claude plugin disable softbalance-remote-ai@softbalance-local`) и запустите установщик. Переменную `SB_REMOTE_AI_CONFIG` и её файл (в нём мог быть токен) после установки можно удалить: скрипт фото берёт сайты из `~/.bx-site-mcp/sites.json`.

## Пока не поддерживается

OpenCode, Claude Desktop, Cursor и Codex на Linux, macOS. Для них — ручная настройка ниже.

## Ручная настройка

Токен — в переменную окружения `SB_RA_TOKEN_<ИМЯ>` (Windows: `setx SB_RA_TOKEN_EXAMPLE "токен"`, затем перезапустить клиент).

### MCP-запись на каждый сайт

Заголовок — `X-Remote-Ai-Token`, сырой токен без `Bearer`. Заголовок `Authorization` не подходит: на хосте Apache отвечает на него ошибкой 500.

**Cursor** — `mcp.json` проекта или пользовательский `~/.cursor/mcp.json`:

```json
{
  "mcpServers": {
    "example": {
      "url": "https://example.ru/mcp/",
      "headers": { "X-Remote-Ai-Token": "${env:SB_RA_TOKEN_EXAMPLE}" }
    },
    "example-dev": {
      "url": "https://dev.example.ru/mcp/",
      "headers": { "X-Remote-Ai-Token": "${env:SB_RA_TOKEN_EXAMPLE_DEV}" }
    }
  }
}
```

**Claude Code** — одна команда на сайт. Одинарные кавычки обязательны: в настройки должна попасть ссылка на переменную, а не сам токен.

```bash
claude mcp add --transport http --scope user example https://example.ru/mcp/ \
  --header 'X-Remote-Ai-Token: ${SB_RA_TOKEN_EXAMPLE}'
```

`--scope user` подключает сайт во всех проектах, `--scope local` — только в текущем.

**Codex** — вручную в `~/.codex/config.toml`. У `codex mcp add` нет флага для заголовка, а `--bearer-token-env-var` шлёт `Authorization`, это ошибка 500:

```toml
[mcp_servers.example]
url = "https://example.ru/mcp/"
env_http_headers = { "X-Remote-Ai-Token" = "SB_RA_TOKEN_EXAMPLE" }
```

Codex молча пропускает ключ с опечаткой. После правки проверьте `codex mcp get example`: должно быть `env_http_headers: X-Remote-Ai-Token=SB_RA_TOKEN_EXAMPLE`.

После подключения клиент нужно перезапустить. Сайт с модулем 1.6.0 и новее сам называет себя: в начале описания каждого инструмента стоит `[example.ru, боевой]`, первый блок каждого ответа — `Сайт: example.ru (боевой)`, второй — данные. Боевые сайты помечены «боевой», тестовые — «тестовый».

### Скрипт фото без установщика

Python 3.11+, зависимости — `pip install Pillow mammoth pymupdf`. Настройки — JSON, путь к нему в переменной `SB_REMOTE_AI_CONFIG` (без неё — `~/.bx-site-mcp/sites.json`):

```json
{"sites": {"example": {"title": "example.ru", "uploadUrl": "https://example.ru/mcp/upload/", "tokenEnv": "SB_RA_TOKEN_EXAMPLE"}}}
```

```bash
python scripts/prepare_article.py --site example path/to/article.docx
```

## Разработка

```bash
uv run pytest
```

Тесты работают с локальными заглушками и на сайты не обращаются.

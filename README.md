# bx.site.mcp

Подключает ИИ-агентов к сайтам на 1С-Битрикс с модулем «СБ: Remote AI» (`softbalance.remote.ai` 1.6.0 и новее) и публикует на них статьи: Markdown, Word (`.docx`), PDF, PowerPoint (`.pptx`), Excel (`.xlsx`), HTML. Документы переводит в Markdown [markitdown](https://github.com/microsoft/markitdown) (Microsoft), фото статьи уменьшаются и загружаются в медиабиблиотеку сайта.

**Картинки из PDF не переносятся** — markitdown берёт из PDF только текст; агент предупредит, картинки добавьте вручную. В таблицах из Word markitdown ставит пустую строку заголовка.

## Установка — одна команда

Перед установкой выпустите токен в админке каждого сайта: модуль «СБ: Remote AI» → вкладка «Токены».

**Windows 11 — Cursor, Codex, Claude Code, OpenCode и DeepSeek Harness.** Откройте PowerShell и вставьте:

```powershell
irm https://raw.githubusercontent.com/softbalance-web/bx.site.mcp/main/install.ps1 | iex
```

**Linux — Claude Code и OpenCode.** В терминале:

```bash
curl -fsSL https://raw.githubusercontent.com/softbalance-web/bx.site.mcp/main/install.sh | sh
```

Установщик спросит адрес сайта и токен (токен при вводе не виден), проверит его на сайте и покажет: «Сайт: example.ru (боевой), инфоблоки: Блог». Можно сразу добавить несколько сайтов. Установщик сам находит клиенты на компьютере и подключает сайт к каждому. В конце перезапустите их (Windows) или откройте новую сессию (Linux).

Права администратора, вход в GitHub и отдельная установка Python не нужны: установщик сам ставит [uv](https://docs.astral.sh/uv/), а uv — Python. При каждом запуске установщик проверяет, есть ли в системе команда `markitdown`, и при необходимости ставит её (`uv tool install "markitdown[docx,pdf,pptx,xlsx]"`, в `~/.local/bin`); без неё публикуется только Markdown.

## Добавить, удалить, обновить

Запустите ту же команду ещё раз: появится меню «добавить сайт / удалить сайт / показать подключённые». Каждый запуск заодно обновляет плагин до последней версии.

Токен сначала вводится скрыто. Если скрытый ввод не принял вставку (в старой консоли Windows так бывает с Ctrl+V), установщик назовёт причину и предложит ввести токен видимым текстом. Другой вариант — задать токен переменной окружения и запустить команду снова: в PowerShell `$env:BX_SITE_MCP_TOKEN = '<токен>'`.

## Что делает установщик

| | Windows | Linux |
|---|---|---|
| Клиенты | Cursor, Codex, Claude Code, OpenCode, DeepSeek Harness | Claude Code, OpenCode |
| Код плагина | `%USERPROFILE%\.bx-site-mcp\` | `~/.bx-site-mcp/` |
| Токен | переменная пользователя `SB_RA_TOKEN_<ИМЯ>` | `~/.bx-site-mcp/env` и `~/.bx-site-mcp/tokens/<ПЕРЕМЕННАЯ>` (права 600) |
| Cursor | `~/.cursor/mcp.json`, заголовок `${env:…}` | — |
| Codex | `~/.codex/config.toml`, `env_http_headers` | — |
| Claude Code | `claude mcp add-json -s user`, заголовок `${…}` | `claude mcp add-json -s user`, headersHelper `~/.bx-site-mcp/bin/mcp-header` |
| OpenCode | `~/.config/opencode/opencode.json`, заголовок `{env:…}` | то же, заголовок `{file:~/.bx-site-mcp/tokens/…}` |
| DeepSeek Harness | `~/.dsh/cordis.patch.yml`, строка `@deepseek-ai/dsh-mcp-client`, заголовок `${credential:…}` | пока нет |
| Навык публикации | `~/.codex/skills` (Codex и Cursor), `~/.config/opencode/skills`, `~/.dsh/skills`; Claude Code — плагин `bx-site-mcp@softbalance` | плагин Claude, `~/.config/opencode/skills` |
| Список сайтов для скрипта фото | `~/.bx-site-mcp/sites.json` (токенов в нём нет) | то же |

В файлах клиентов установщик меняет только свои записи; перед первой правкой файла делает копию `*.bak-bx-site-mcp`. Файлы с комментариями (JSONC) и повреждённые файлы не трогает — сообщает и останавливается. В `cordis.patch.yml` свой блок стоит между строками `# bx-site-mcp: <имя> (begin/end)`.

Токен никуда, кроме этих мест, не записывается и не попадает в чат.

Каждый сайт — отдельная MCP-запись. Сайт сам называет себя: описание каждого инструмента начинается с `[example.ru, боевой]`, первый блок каждого ответа — `Сайт: example.ru (боевой)`.

## Публикация статьи

Навык `bx-site-publish-article` переведёт файл в Markdown (markitdown), загрузит фото скриптом `scripts/prepare_article.py`, создаст элемент инфоблока через MCP сайта и сверит, что все фото дошли.

**Вызывайте навык явно.** Если просто написать «опубликуй статью», модель сама решает, открыть ли навык, и иногда читает документ сама — тогда на сайт уходит только текст, без фото. Явный вызов гарантирует, что правила навыка у модели перед глазами:

| Клиент | Как написать |
|---|---|
| Claude Code | `/bx-site-mcp:publish-article article.docx на example.ru` |
| Codex | `$bx-site-publish-article article.docx на example.ru` (или выбрать в `/skills`) |
| Cursor | `/bx-site-publish-article article.docx на example.ru` |
| OpenCode, DeepSeek Harness | `используй навык bx-site-publish-article: опубликуй article.docx на example.ru` (вызова через `/` у навыков нет) |

Тот же список установщик печатает в конце. Страховка на случай, если навык всё же не вызвали или шаг пропущен: скрипт пишет в ответе `imageCount` и обязательный следующий шаг (`next`), а сайт (модуль `softbalance.remote.ai` 1.8.4+) в ответе на запись сообщает, сколько картинок в тексте статьи, и предупреждает, если их нет ни одной.

### Подготовить статью в Markdown, не публикуя

«Подготовь статью в MD» (`/bx-site-mcp:publish-article подготовь article.docx в MD для example.ru`): навык переведёт документ в Markdown, загрузит фото на сайт и отдаст файл `<имя>.draft.md` — в нём вся статья (заголовок `#`, подзаголовки `##`, разделы FAQ и SEO), фото — ссылками на медиабиблиотеку сайта. На сайт статья не уходит. Редактор правит файл: подзаголовки, подписи под фото — `![описание для поиска](ссылка "Подпись под фото")` (в скобках — `alt`, в кавычках — `title`). Затем «опубликуй article.draft.md на example.ru» — фото повторно не загружаются. Скрипт: `prepare_article.py --site example --draft path/to/article.docx`.

### FAQ, SEO и название

Разделы `## FAQ` (вопросы `###`, ответы под ними) и `## SEO` (`Title:`, `Description:`, `Keywords:`, `H1:`) в конце документа скрипт выносит из текста и печатает в JSON как `faq` и `seo`; заголовок статьи — `name`. Агент передаёт их в MCP сайта (`faq`, `seo`, `name` / `fields.NAME`). Модуль `softbalance.remote.ai` 1.9.0+ записывает FAQ в свойство и отвечает строкой `FAQ: записано`; на старом модуле FAQ уходит текстом статьи через `<имя>.cloud.full.md`. При обновлении статьи обложка (`DETAIL_PICTURE`, `PREVIEW_PICTURE`) не передаётся, если не просили её сменить. Google Docs: «Файл → Скачать → Microsoft Word (.docx)».

## Если вы ставили прежнюю версию

Плагин `softbalance-remote-ai` из репозитория правил больше не обновляется. Отключите его (Claude Code: `claude plugin disable softbalance-remote-ai@softbalance-local`) и запустите установщик. Переменную `SB_REMOTE_AI_CONFIG` и её файл (в нём мог быть токен) после установки можно удалить: скрипт фото берёт сайты из `~/.bx-site-mcp/sites.json`.

## Пока не поддерживается

Claude Desktop, Cursor, Codex и DeepSeek Harness на Linux, macOS. Для них — ручная настройка ниже.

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

Python 3.11+, зависимости — `pip install Pillow` и команда `markitdown` (`pip install "markitdown[docx,pdf,pptx,xlsx]"` или `uv tool install …`). Настройки — JSON, путь к нему в переменной `SB_REMOTE_AI_CONFIG` (без неё — `~/.bx-site-mcp/sites.json`):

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

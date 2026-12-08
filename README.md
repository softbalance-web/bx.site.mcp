# Плагин публикации статей

Публикует статьи (Markdown, Word `.docx`, PDF) на сайты с модулем «СБ: Remote AI» (`softbalance.remote.ai`). Фото уменьшает и заливает в медиабиблиотеку сайта. Работает в Cursor, Claude Code и Codex.

Плагин даёт скилл `publish-article` и скрипт `scripts/prepare_article.py`. Сами сайты подключаются отдельными MCP-записями: по одной на сайт. Обычно у одного человека 2–3 сайта.

## Обновление с версии 1.0.x

До версии 1.1.0 плагин сам подключал один сайт: MCP-сервер `sbarenda`, токен в переменной `SB_REMOTE_AI_TOKEN` (Cursor) или в настройках плагина (Claude). **После обновления этого подключения больше нет**, инструменты сайта пропадут, пока вы не подключите сайт заново:

1. Перенесите токен в переменную `SB_RA_TOKEN_<КЛЮЧ>` (раздел 1). Старую `SB_REMOTE_AI_TOKEN` можно удалить.
2. Добавьте MCP-запись для каждого сайта (раздел 2) и перезапустите клиент.
3. В файле `SB_REMOTE_AI_CONFIG` замените `token` на `tokenEnv` (раздел 3). Старый формат пока работает, но тогда токен хранится в двух местах.

## 1. Токен сайта — одна переменная окружения

Токен выпускается в админке сайта: модуль «СБ: Remote AI», вкладка «Токены». У каждого сайта свой токен. Положите его в переменную окружения с именем `SB_RA_TOKEN_<КЛЮЧ>`, где ключ — латиница в верхнем регистре, например `SB_RA_TOKEN_SBARENDA` или `SB_RA_TOKEN_SBARENDA_DEV`. Эту переменную читают и MCP-запись сайта, и скрипт фото. Токен вводится один раз и не попадает ни в файлы проекта, ни в чат.

- Windows: `setx SB_RA_TOKEN_SBARENDA "токен"`. Затем закройте и снова откройте Cursor, Claude и терминал: переменная видна только новым процессам.
- Linux и macOS: строка `export SB_RA_TOKEN_SBARENDA=токен` в файле окружения (`~/.profile` или свой файл с правами 600). Клиент нужно запускать из окружения, где переменная задана.

## 2. MCP-запись на каждый сайт

Заголовок — `X-Remote-Ai-Token`, сырой токен без `Bearer`. Заголовок `Authorization` не подходит: на хосте Apache отвечает на него ошибкой 500.

**Cursor** — `mcp.json` проекта или пользовательский `~/.cursor/mcp.json`:

```json
{
  "mcpServers": {
    "sbarenda": {
      "url": "https://sbarenda.ru/mcp/",
      "headers": { "X-Remote-Ai-Token": "${env:SB_RA_TOKEN_SBARENDA}" }
    },
    "sbarenda-dev": {
      "url": "https://<адрес dev>/mcp/",
      "headers": { "X-Remote-Ai-Token": "${env:SB_RA_TOKEN_SBARENDA_DEV}" }
    }
  }
}
```

**Claude Code** — одна команда на сайт. Одинарные кавычки обязательны: в настройки должна попасть ссылка на переменную, а не сам токен.

```bash
claude mcp add --transport http --scope user sbarenda https://sbarenda.ru/mcp/ \
  --header 'X-Remote-Ai-Token: ${SB_RA_TOKEN_SBARENDA}'
```

`--scope user` подключает сайт во всех проектах, `--scope local` — только в текущем.

**Codex** — вручную в `~/.codex/config.toml`. У `codex mcp add` нет флага для заголовка, а `--bearer-token-env-var` шлёт `Authorization`, это ошибка 500:

```toml
[mcp_servers.sbarenda]
url = "https://sbarenda.ru/mcp/"
env_http_headers = { "X-Remote-Ai-Token" = "SB_RA_TOKEN_SBARENDA" }
```

Codex молча пропускает ключ с опечаткой. После правки проверьте `codex mcp get sbarenda`: должно быть `env_http_headers: X-Remote-Ai-Token=SB_RA_TOKEN_SBARENDA`.

После подключения клиент нужно перезапустить. Сайт с модулем 1.6.0 и новее сам называет себя: в начале описания каждого инструмента стоит `[sbarenda.ru, боевой]`, первый блок каждого ответа — `Сайт: sbarenda.ru (боевой)`, второй — данные. Боевые сайты помечены «боевой», тестовые — «тестовый».

## 3. Скрипт фото

Один раз установить зависимости: `pip install -r requirements.txt` (Python 3.10+).

Настройки — JSON вне репозитория, путь к нему — в переменной `SB_REMOTE_AI_CONFIG`. Образец — `config.example.json`. Ключ сайта — то, что передаётся в `--site`. Токенов в файле нет, только имена переменных:

```json
{
  "sites": {
    "sbarenda": { "title": "sbarenda.ru", "uploadUrl": "https://sbarenda.ru/mcp/upload/", "tokenEnv": "SB_RA_TOKEN_SBARENDA" }
  }
}
```

Старый формат (общий `uploadUrl` и `token` в записи сайта) тоже работает.

```bash
python scripts/prepare_article.py --site sbarenda path/to/article.docx
```

Скрипт:
- переводит Word и PDF в Markdown;
- уменьшает фото (≤ 2000 px, ≤ 2 МБ) с учётом поворота из EXIF;
- отправляет фото на `/mcp/upload/` нужного сайта;
- подставляет в текст https-ссылки медиабиблиотеки;
- пишет `<имя>.cloud.md` и печатает JSON с путём к нему, списком картинок и сайтом (`site`, `prod`).

Если сайт ограничил частоту загрузок (ответ 429), скрипт ждёт и повторяет. Старый `.doc` нужно заранее сохранить как `.docx`.

Тесты скрипта: `cd scripts && python -I tests/test_prepare_article.py`. Они работают с локальной заглушкой, на сайты не обращаются.

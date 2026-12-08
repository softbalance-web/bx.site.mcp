# bx.site.mcp — установка для Windows 11 (Cursor, Codex, Claude Code, OpenCode, DeepSeek Harness).
# Запуск в PowerShell: irm https://raw.githubusercontent.com/softbalance-web/bx.site.mcp/main/install.ps1 | iex
# Без прав администратора. Ставит uv (если нет), скачивает плагин в %USERPROFILE%\.bx-site-mcp и запускает диалог подключения сайтов.

& {
    $ErrorActionPreference = 'Stop'
    $ProgressPreference = 'SilentlyContinue'
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
    [Console]::OutputEncoding = [Text.Encoding]::UTF8
    $env:PYTHONUTF8 = '1'
    $env:PYTHONIOENCODING = 'utf-8'

    $repo = 'https://github.com/softbalance-web/bx.site.mcp/archive/refs/heads/main.zip'
    $target = Join-Path $HOME '.bx-site-mcp'

    function Update-PathFromRegistry {
        $user = [Environment]::GetEnvironmentVariable('Path', 'User')
        $machine = [Environment]::GetEnvironmentVariable('Path', 'Machine')
        $env:Path = (@($machine, $user, (Join-Path $HOME '.local\bin')) | Where-Object { $_ }) -join ';'
    }

    try {
        if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
            Write-Host 'Ставлю uv (загрузчик Python, без прав администратора)...'
            powershell -NoProfile -ExecutionPolicy Bypass -Command 'irm https://astral.sh/uv/install.ps1 | iex'
            Update-PathFromRegistry
            if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
                throw 'uv не установился. Поставьте его вручную: https://docs.astral.sh/uv/getting-started/installation/ и запустите команду снова.'
            }
        }

        Write-Host 'Скачиваю bx.site.mcp...'
        $tmp = Join-Path ([IO.Path]::GetTempPath()) ('bx-site-mcp-' + [Guid]::NewGuid().ToString('N'))
        New-Item -ItemType Directory -Path $tmp | Out-Null
        try {
            $zip = Join-Path $tmp 'main.zip'
            Invoke-WebRequest -UseBasicParsing -Uri $repo -OutFile $zip
            Expand-Archive -Path $zip -DestinationPath $tmp -Force
            $src = Join-Path $tmp 'bx.site.mcp-main'
            if (-not (Test-Path (Join-Path $src 'installer\__main__.py'))) { throw 'архив плагина повреждён' }
            New-Item -ItemType Directory -Path $target -Force | Out-Null
            # прошлая версия кода — долой; окружение Python, список сайтов и их копии остаются
            Get-ChildItem -LiteralPath $target -Force |
                Where-Object { $_.Name -ne '.venv' -and $_.Name -ne 'sites.json' -and $_.Name -ne 'env' -and $_.Name -ne 'tokens' -and $_.Name -notlike '*.bak-bx-site-mcp' } |
                Remove-Item -Recurse -Force
            Get-ChildItem -LiteralPath $src -Force | Copy-Item -Destination $target -Recurse -Force
        }
        finally {
            Remove-Item -Recurse -Force $tmp -ErrorAction SilentlyContinue
        }

        Write-Host 'Готовлю Python и зависимости (первый раз — до минуты)...'
        & uv run --quiet --no-dev --directory $target python -m installer
        $global:LASTEXITCODE = $LASTEXITCODE
    }
    catch {
        Write-Host ''
        Write-Host ('Ошибка установки: ' + $_.Exception.Message) -ForegroundColor Red
        Write-Host 'Проверьте интернет и запустите команду ещё раз. Не помогло — пришлите этот текст разработчику.'
        $global:LASTEXITCODE = 1
    }
}

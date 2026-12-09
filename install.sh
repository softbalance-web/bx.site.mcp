#!/bin/sh
# bx.site.mcp — установка для Linux (Claude Code, OpenCode).
# Запуск: curl -fsSL https://raw.githubusercontent.com/softbalance-web/bx.site.mcp/main/install.sh | sh
# Без sudo. Ставит uv (если нет), скачивает плагин в ~/.bx-site-mcp и запускает диалог подключения сайтов.
set -eu

REPO_TAR="${BX_SITE_MCP_TAR:-https://github.com/softbalance-web/bx.site.mcp/archive/refs/heads/main.tar.gz}"
TARGET="$HOME/.bx-site-mcp"

fail() {
    printf '\nОшибка установки: %s\n' "$1" >&2
    exit 1
}

command -v curl >/dev/null 2>&1 || fail "нужен curl"
command -v tar >/dev/null 2>&1 || fail "нужен tar"
if ! (: </dev/tty) 2>/dev/null; then
    fail "нет терминала для вопросов. Запустите команду в обычном окне терминала."
fi

PATH="$HOME/.local/bin:$PATH"
export PATH
install_uv_from_github() {
    # официальный архив релиза astral-sh/uv с GitHub — если astral.sh недоступен
    case "$(uname -m)" in
        x86_64|amd64) arch=x86_64 ;;
        aarch64|arm64) arch=aarch64 ;;
        *) return 1 ;;
    esac
    name="uv-$arch-unknown-linux-gnu"
    mkdir -p "$HOME/.local/bin"
    tmp_uv=$(mktemp -d) || return 1
    curl -fsSL "https://github.com/astral-sh/uv/releases/latest/download/$name.tar.gz" | tar xz -C "$tmp_uv" \
        && cp "$tmp_uv/$name/uv" "$tmp_uv/$name/uvx" "$HOME/.local/bin/"
    status=$?
    rm -rf "$tmp_uv"
    return $status
}

if ! command -v uv >/dev/null 2>&1; then
    echo "Ставлю uv (загрузчик Python, без sudo)..."
    curl -LsSf https://astral.sh/uv/install.sh | sh >/dev/null 2>&1 || install_uv_from_github \
        || fail "uv не установился: https://docs.astral.sh/uv/getting-started/installation/"
    command -v uv >/dev/null 2>&1 || fail "uv не найден в ~/.local/bin"
fi

echo "Скачиваю bx.site.mcp..."
NEW=$(mktemp -d) || fail "не удалось создать временную папку"
trap 'rm -rf "$NEW"' EXIT
# сначала скачать и распаковать во временную папку: при ошибке сети прежняя установка (и mcp-header) остаётся
curl -fsSL "$REPO_TAR" | tar xz --strip-components=1 -C "$NEW" && [ -f "$NEW/installer/__main__.py" ] || fail "не удалось скачать $REPO_TAR"
mkdir -p "$TARGET"
chmod 700 "$TARGET"
# прошлая версия кода — долой; окружение Python, список сайтов, токены (env, tokens/) и копии остаются
find "$TARGET" -mindepth 1 -maxdepth 1 ! -name .venv ! -name sites.json ! -name env ! -name tokens ! -name "*.bak-bx-site-mcp" -exec rm -rf {} +
cp -R "$NEW"/. "$TARGET"/
chmod 700 "$TARGET/bin/mcp-header"

echo "Готовлю Python и зависимости (первый раз — до минуты)..."
rm -rf "$NEW"
trap - EXIT
exec uv run --quiet --no-dev --directory "$TARGET" python -m installer </dev/tty

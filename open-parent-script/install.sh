#!/usr/bin/env bash
set -euo pipefail

EXT_NAME="open-parent-script"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
EXT_SRC="${1:-$SCRIPT_DIR}"

if [[ ! -f "$EXT_SRC/package.json" ]]; then
  echo "Ошибка: в '$EXT_SRC' не найден package.json" >&2
  exit 1
fi

find_code_cli() {
  if command -v code >/dev/null 2>&1; then
    command -v code
    return 0
  fi

  local remote_cli
  remote_cli="$(find "$HOME/.vscode-server" -maxdepth 5 -type f -path "*/bin/remote-cli/code" 2>/dev/null | head -n 1 || true)"
  if [[ -n "$remote_cli" ]]; then
    printf '%s\n' "$remote_cli"
    return 0
  fi

  return 1
}

LATEST_VSIX="$(ls -1t "$EXT_SRC"/*.vsix 2>/dev/null | head -n 1 || true)"
CODE_CLI="$(find_code_cli || true)"

if [[ -n "$LATEST_VSIX" && -n "$CODE_CLI" ]]; then
  echo "Установка пакета: $(basename "$LATEST_VSIX")"
  "$CODE_CLI" --install-extension "$LATEST_VSIX" --force
  echo "Готово. Выполните в VS Code: Developer: Reload Window"
  exit 0
fi

TARGETS=("$HOME/.vscode/extensions")
if [[ -d "$HOME/.vscode-server" ]]; then
  TARGETS+=("$HOME/.vscode-server/extensions")
fi

for dir in "${TARGETS[@]}"; do
  mkdir -p "$dir"
  ln -sfn "$EXT_SRC" "$dir/$EXT_NAME"
  echo "Симлинк обновлён: $dir/$EXT_NAME -> $EXT_SRC"
done

echo "Готово. Выполните в VS Code: "Developer: Reload Window""

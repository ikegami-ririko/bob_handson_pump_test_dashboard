#!/bin/sh
# PreToolUse hook: 外部パッケージのインストールとPythonサーバーの利用をブロックする。
# 標準入力のJSONを受け取り、違反時は stderr に理由を出力して exit 2 で終了する。

input=$(cat)

block() {
  printf '%s\n' "$1" >&2
  exit 2
}

if printf '%s' "$input" | grep -Eq '"tool_name" *: *"execute_command"'; then
  # Python 3.11 以外の Python バージョンの実行をブロック (python, python3, python3.12 など)
  if printf '%s' "$input" | grep -Eiq '(^|[ /;&|`$\(\\"'"'"'])python(3(\.(1[02-9]|[0-9]))?)?([ ;&|`\)"\\'"'"']|$)'; then
    if ! printf '%s' "$input" | grep -Eiq '(^|[ /;&|`$\(\\"'"'"'])python3\.11([ ;&|`\)"\\'"'"']|$)'; then
      block "Python は python3.11 を使用してください（その他の Python コマンドは禁止です）。"
    fi
  fi
  # Node.js / JSランタイム / パッケージマネージャ等の実行・パッケージ利用をブロック
  if printf '%s' "$input" | grep -Eiq '(^|[ /;&|`$\(\\"'"'"'])(node|nodejs|npm|npx|yarn|pnpm|bun|deno)([ ;&|`\)"\\'"'"']|$)'; then
    block "Node.js / npm などの JavaScript 関連パッケージおよびツールの利用は本hands onでは禁止です。"
  fi
  # Python 外部パッケージのインストール・パッケージマネージャの実行をブロック
  if printf '%s' "$input" | grep -Eiq '(pip3?(\.11)?|python3?(\.11)? +-m +pip|uv|poetry|pipenv|conda) +(install|add)|(^|[ /;&|`$\(\\"'"'"'])(pip|pip3|pip3\.11|poetry|pipenv|conda|uv)([ ;&|`\)"\\'"'"']|$)'; then
    block "pip / uv / poetry などの外部パッケージのインストールおよび利用は本hands onでは禁止です。"
  fi
  # サーバー起動のブロック
  if printf '%s' "$input" | grep -Eiq 'http\.server|SimpleHTTPServer|flask +run|uvicorn|gunicorn|fastapi|streamlit +run|live-server|http-server|serve'; then
    block "サーバーの起動は本hands onでは禁止です。"
  fi
fi

if printf '%s' "$input" | grep -Eq '"tool_name" *: *"(write_file|insert_content|apply_diff|search_and_replace)"'; then
  # 依存関係ファイルの追加
  if printf '%s' "$input" | grep -Eq '"path" *: *"[^"]*(requirements\.txt|package\.json|pyproject\.toml|Pipfile)"'; then
    block "requirements.txt / package.json などの依存関係ファイルの追加・変更は本hands onでは禁止です。"
  fi
fi

exit 0

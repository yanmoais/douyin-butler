#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

if [ -x ".venv/bin/python" ]; then
  exec .venv/bin/python server.py
elif command -v python3 >/dev/null 2>&1; then
  exec python3 server.py
else
  echo "未找到 Python 3，请先创建虚拟环境并安装依赖：pip install -r requirements.txt" >&2
  exit 1
fi

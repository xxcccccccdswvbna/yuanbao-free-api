#!/usr/bin/env bash
set -Eeuo pipefail
cd "$(dirname "$0")"
if ! command -v python3 >/dev/null 2>&1; then
  echo "需要 Python 3.10 或更高版本。请先安装 python3、python3-venv、python3-pip。"
  exit 1
fi
PYTHON_VERSION="$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')"
python3 -c 'import sys; raise SystemExit(0 if sys.version_info >= (3,10) else 1)' || {
  echo "当前 Python 为 $PYTHON_VERSION，要求 Python >= 3.10"; exit 1;
}
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m playwright install --with-deps chromium
if [[ ! -f .env ]]; then
  cp .env.example .env
  echo "已生成 .env，请编辑 API_KEYS 后运行 ./start.sh"
fi
echo "安装完成。首次运行需要在终端查看二维码并扫码登录。"

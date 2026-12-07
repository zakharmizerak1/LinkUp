#!/bin/bash
# Запуск LinkUp на PythonAnywhere (ASGI-сайт). Команда сайту:
#   pa website create --domain USER.pythonanywhere.com --command 'bash /home/USER/LinkUp/deploy/pythonanywhere/start.sh'
# Змінні середовища (паролі, адреса БД) лежать поза репозиторієм у ~/.linkup.env (права 600).
# Uvicorn слухає unix-сокет, шлях до якого PythonAnywhere передає у змінній DOMAIN_SOCKET.
set -euo pipefail

cd "$(dirname "$0")/../.."
set -a
. "${LINKUP_ENV_FILE:-$HOME/.linkup.env}"
set +a

exec "${LINKUP_VENV:-$HOME/.virtualenvs/linkup}/bin/python" -m uvicorn app.main:app \
  --uds "$DOMAIN_SOCKET" --no-server-header

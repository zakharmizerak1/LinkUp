#!/bin/sh
# Запуск контейнера застосунку.
# Railway монтує том від імені root і для цього запускає контейнер як root (RAILWAY_RUN_UID=0).
# Тоді лише робимо каталог аватарів доступним користувачу 10001 і відразу перемикаємося на нього:
# сам застосунок ніколи не працює від root.
set -eu

if [ "$(id -u)" = "0" ]; then
  mkdir -p "$LINKUP_MEDIA_DIR"
  chown 10001:10001 "$LINKUP_MEDIA_DIR"
  exec setpriv --reuid=10001 --regid=10001 --clear-groups "$0" "$@"
fi

exec "$@"

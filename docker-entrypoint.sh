#!/bin/sh
set -eu

PUID="${PUID:-1000}"
PGID="${PGID:-1000}"

case "$PUID" in
  ''|*[!0-9]*)
    echo "PUID must be a numeric user id" >&2
    exit 1
    ;;
esac

case "$PGID" in
  ''|*[!0-9]*)
    echo "PGID must be a numeric group id" >&2
    exit 1
    ;;
esac

if [ "$(id -u)" = "0" ]; then
  for dir in /app/config /app/media /app/logo /app/backups; do
    mkdir -p "$dir"
    current_owner="$(stat -c '%u:%g' "$dir" 2>/dev/null || true)"
    if [ "$current_owner" != "$PUID:$PGID" ]; then
      chown -R "$PUID:$PGID" "$dir"
    fi
  done
  exec su-exec "$PUID:$PGID" "$@"
fi

exec "$@"

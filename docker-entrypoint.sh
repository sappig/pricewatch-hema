#!/bin/sh
set -eu

PUID="${PUID:-1000}"
PGID="${PGID:-100}"
DATA_DIR="${DATABASE_PATH:-/data/hema.db}"
DATA_DIR="$(dirname "$DATA_DIR")"

mkdir -p "$DATA_DIR"
chown -R "${PUID}:${PGID}" "$DATA_DIR"
chmod 2775 "$DATA_DIR"

exec gosu "${PUID}:${PGID}" "$@"

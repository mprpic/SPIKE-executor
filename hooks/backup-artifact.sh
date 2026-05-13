#!/usr/bin/env bash
# Pre-write hook: backup existing artifacts before overwrite
set -euo pipefail

FILE_PATH="${TOOL_INPUT_FILE_PATH:-}"
[ -z "$FILE_PATH" ] && exit 0

case "$FILE_PATH" in
  */artifacts/*) ;;
  *) exit 0 ;;
esac

[ ! -f "$FILE_PATH" ] && exit 0

BACKUP_DIR="$(dirname "$FILE_PATH")/.backups"
mkdir -p "$BACKUP_DIR"
BASENAME="$(basename "$FILE_PATH")"
TIMESTAMP="$(date +%Y%m%d-%H%M%S)"
cp "$FILE_PATH" "$BACKUP_DIR/${BASENAME}.${TIMESTAMP}"

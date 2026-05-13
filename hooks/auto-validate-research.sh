#!/usr/bin/env bash
# Post-write hook: auto-run research validation when Research-Findings YAML is written
set -euo pipefail

FILE_PATH="${TOOL_INPUT_FILE_PATH:-}"
[ -z "$FILE_PATH" ] && exit 0

BASENAME="$(basename "$FILE_PATH")"

case "$BASENAME" in
  Research-Findings-*.yaml)
    PROJECT="${BASENAME#Research-Findings-}"
    PROJECT="${PROJECT%.yaml}"
    echo "Auto-validating research for project: $PROJECT"
    spike-executor validate-research "$PROJECT" || true
    ;;
esac

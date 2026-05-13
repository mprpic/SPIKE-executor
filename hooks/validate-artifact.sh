#!/usr/bin/env bash
# Post-write hook: validate YAML and Markdown artifacts
set -euo pipefail

FILE_PATH="${TOOL_INPUT_FILE_PATH:-}"
[ -z "$FILE_PATH" ] && exit 0

case "$FILE_PATH" in
  */artifacts/*) ;;
  *) exit 0 ;;
esac

case "$FILE_PATH" in
  *.yaml|*.yml)
    python3 -c "import yaml, sys; yaml.safe_load(open(sys.argv[1]))" "$FILE_PATH"
    ;;
  *.md)
    python3 -c "
import sys
errors = []
with open(sys.argv[1]) as f:
    for i, line in enumerate(f, 1):
        stripped = line.strip()
        if stripped.startswith('|') and stripped.endswith('|'):
            count = stripped.count('|')
            if i > 1 and 'prev_count' in dir() and prev_count != count:
                if not all(c in '|-: ' for c in stripped):
                    errors.append(f'Line {i}: pipe count {count} != {prev_count}')
            prev_count = count
if errors:
    print('\n'.join(errors), file=sys.stderr)
    sys.exit(1)
" "$FILE_PATH"
    ;;
esac

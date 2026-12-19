#!/usr/bin/env sh
set -eu

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
if [ "$#" -eq 0 ]; then
  set -- "$SCRIPT_DIR/../works/jlu-bachelor-thesis.typ"
fi
exec python3 "$SCRIPT_DIR/CalculateChineseCharacters.py" "$@"

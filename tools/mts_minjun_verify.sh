#!/usr/bin/env bash
# Run on the organizer machine from the CellAnalogy checkout.
set -euo pipefail
umask 077
cd "$(dirname "${BASH_SOURCE[0]}")/.."

if (( $# > 1 )); then
  echo "Usage: bash tools/mts_minjun_verify.sh [verified-donor-aliases.json]" >&2
  exit 2
fi

python=.venv/bin/python
release=../datasets/combined
"$python" -m tools.install_alpha --check
mkdir -p runs
run_dir="$(mktemp -d "$PWD/runs/m1-verify.XXXXXX")"
printf 'Run directory: %s\n' "$run_dir"

for build in first second; do
  printf 'Building private Pair Index (%s of two builds)...\n' "$build"
  "$python" -m tools.paired_core --output "$run_dir/$build" > /dev/null
  cmp alpha/metadata/paired_core.csv "$run_dir/$build/coverage.csv"
done

for file in coverage.csv components.jsonl pairs.jsonl manifest.json; do
  cmp "$run_dir/first/$file" "$run_dir/second/$file"
done
echo 'Both indexes agree with each other and with public coverage.'

echo 'Running cortex matcher...'
if (( $# == 1 )); then
  set -- --aliases "$1"
fi
"$python" -m tools.mts_minjun_index \
  --release "$release" --index "$run_dir/first" \
  --output "$run_dir/cortex" --check-handoff "$@" > "$run_dir/cortex-summary.json"

echo 'Running Copy-C controls on the separate 59-pair preview...'
"$python" -m tools.mts_minjun_controls \
  --release "$release" --output "$run_dir/copy-c" > /dev/null

"$python" - "$run_dir" <<'PY'
import json
from pathlib import Path
import sys

from tools.mts_handoff import verify

run = Path(sys.argv[1])
cortex = json.loads((run / "cortex-summary.json").read_text())
controls = json.loads((run / "copy-c" / "summary.json").read_text())
print("Aggregate reports:", run / "cortex-summary.json", "and", run / "copy-c" / "summary.json")
verify(cortex, controls)
PY

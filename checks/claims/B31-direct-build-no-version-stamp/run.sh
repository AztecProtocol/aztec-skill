#!/usr/bin/env bash
# B31: which build paths stamp `aztec_version` into the raw artifact JSON?
# 1. aztec-nargo compile only; 2. then aztec-bb aztec_process -i; 3. then a plain aztec compile
# (nothing changed); 4. control: rm -rf target && aztec compile.
set -euo pipefail
cd "$(dirname "$0")"
BIN="$HOME/.aztec/current/bin"
A=target/stamp_probe-StampProbe.json
show() { python3 -I -c 'import json,sys; a=json.load(open(sys.argv[1])); print(sys.argv[2], "aztec_version=", a.get("aztec_version", "<absent>"), "transpiled=", a.get("transpiled", "<absent>"))' "$A" "$1"; }
rm -rf target
"$BIN/aztec-nargo" compile --package stamp_probe --silence-warnings >/dev/null
show "1 after aztec-nargo compile:"
"$BIN/aztec-bb" aztec_process -i "$A" >/dev/null 2>&1
show "2 after aztec-bb aztec_process -i:"
"$BIN/aztec" compile --package stamp_probe 2>&1 | grep -E "skipping|Postprocessing|complete" || true
show "3 after a later aztec compile:"
rm -rf target
"$BIN/aztec" compile --package stamp_probe 2>&1 | grep -E "skipping|Postprocessing|complete" || true
show "4 control, rm -rf target && aztec compile:"

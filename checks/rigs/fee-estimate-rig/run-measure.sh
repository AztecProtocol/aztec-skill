#!/usr/bin/env bash
# Runs measure-gas.mjs against a running v6 local network (`aztec start --local-network`).
# The script imports the @aztec-labs packages that the aztec installer put in
# ~/.aztec/current/node_modules. ESM resolves bare imports next to the script file, so we copy the
# script into a temp dir that has a node_modules symlink, and point it at the compiled contracts here.
# Usage: checks/rigs/fee-estimate-rig/run-measure.sh > measured.json
#        MEASURE_SCRIPT=measure-account-types.mjs checks/rigs/fee-estimate-rig/run-measure.sh > accounts.json
set -euo pipefail
here="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
nm="${AZTEC_NODE_MODULES:-$HOME/.aztec/current/node_modules}"
# compile the two forwarders if needed
for c in forwarder_small forwarder_big; do
  [ -d "$here/contracts/$c/target" ] || (cd "$here/contracts/$c" && "$HOME/.aztec/current/bin/aztec" compile >&2)
done
tmp="$(mktemp -d)"
ln -s "$nm" "$tmp/node_modules"
script="${MEASURE_SCRIPT:-measure-gas.mjs}"
cp "$here/$script" "$tmp/"
FWD_ART_DIR="$here/contracts" node "$tmp/$script"

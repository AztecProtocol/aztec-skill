#!/usr/bin/env bash
# Runs one build-check .mjs script against a running Aztec v6 local network.
# The script imports the @aztec-labs packages that the aztec installer put in
# ~/.aztec/current/node_modules. ESM resolves bare imports next to the script file, so the
# script (with any other .mjs files in its directory) is copied into a temp dir that has a node_modules symlink. The script's own directory
# is passed as CHECK_DIR so it can find its compiled contract artifacts.
# Usage: checks/claims/_harness/run.sh checks/claims/B1-hidden-sender-direct-call/check.mjs
# Needs: `aztec start --local-network` listening on AZTEC_NODE_URL (default http://localhost:8080).
# Note: TMPDIR must be short (Unix socket paths are limited to about 107 bytes).
set -euo pipefail
script="$(cd -- "$(dirname -- "$1")" && pwd)/$(basename -- "$1")"
nm="${AZTEC_NODE_MODULES:-$HOME/.aztec/current/node_modules}"
tmp="$(mktemp -d)"
ln -s "$nm" "$tmp/node_modules"
cp "$(dirname -- "$script")"/*.mjs "$tmp/"
cp "$(dirname -- "${BASH_SOURCE[0]}")/common.mjs" "$tmp/"
CHECK_DIR="$(dirname -- "$script")" node "$tmp/$(basename -- "$script")"

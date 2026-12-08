#!/usr/bin/env bash
# Fetch the PrivateFPC (the wFJ FPC's contract) that build checks B13, B14 and B15 use, from its canonical
# source at a fixed commit, into checks/claims/_vendor/private-fee-juice/ (git-ignored).
#
#   bash checks/claims/fetch-private-fee-juice.sh
#   cd checks/claims/_vendor/private-fee-juice && aztec compile
#
# Source: alejoamiras/ecosystem-tooling, packages/private-fee-juice/src/nr/{fpc_lib,private_contract},
# at commit 825d69621d77bc79f68cdad78380fb8ee9959cb7 (the package is unchanged since that repository's
# tag v6.0.0). MIT License; the package's LICENSE file is copied beside the code.
#
# Two changes are made, the same two the checks ran with:
#   1. the `pub mod test;` line is removed from private_contract/src/main.nr (the test module is not fetched);
#   2. the aztec-nr dependencies point at aztec-labs-eng/aztec-node tag v6.0.0
#      (noir-projects/aztec-nr/...), which is byte-identical to the aztec-labs-eng/aztec-nr v6.0.0 copy
#      the package pins, so every build check pins aztec-nr from one place.
# The result is checked against SHA-256 sums; a mismatch stops the script.
#
# Needs curl, tar and sha256sum. Writes only inside _vendor/private-fee-juice/; an existing target/ is kept.
set -euo pipefail

COMMIT=825d69621d77bc79f68cdad78380fb8ee9959cb7
URL="https://codeload.github.com/alejoamiras/ecosystem-tooling/tar.gz/${COMMIT}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEST="$HERE/_vendor/private-fee-juice"

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

curl -fsSL "$URL" -o "$TMP/src.tar.gz"
tar -xzf "$TMP/src.tar.gz" -C "$TMP"
PKG="$TMP/ecosystem-tooling-${COMMIT}/packages/private-fee-juice"
[ -d "$PKG/src/nr/private_contract" ] || { echo "package not found in the archive" >&2; exit 1; }

OUT="$TMP/out"
mkdir -p "$OUT/fpc_lib/src" "$OUT/private_contract/src"
cp "$PKG/LICENSE" "$OUT/LICENSE"
cp "$PKG/src/nr/fpc_lib/Nargo.toml" "$OUT/fpc_lib/Nargo.toml"
cp "$PKG/src/nr/fpc_lib/src/lib.nr" "$OUT/fpc_lib/src/lib.nr"
cp "$PKG/src/nr/private_contract/Nargo.toml" "$OUT/private_contract/Nargo.toml"
grep -vx 'pub mod test;' "$PKG/src/nr/private_contract/src/main.nr" > "$OUT/private_contract/src/main.nr"
printf '[workspace]\nmembers = ["fpc_lib", "private_contract"]\n' > "$OUT/Nargo.toml"
for f in "$OUT/fpc_lib/Nargo.toml" "$OUT/private_contract/Nargo.toml"; do
  sed -i \
    -e 's#git = "https://github.com/aztec-labs-eng/aztec-nr", tag = "v6.0.0", directory = "aztec"#git = "https://github.com/aztec-labs-eng/aztec-node", tag = "v6.0.0", directory = "noir-projects/aztec-nr/aztec"#' \
    -e 's#git = "https://github.com/aztec-labs-eng/aztec-nr", tag = "v6.0.0", directory = "balance-set"#git = "https://github.com/aztec-labs-eng/aztec-node", tag = "v6.0.0", directory = "noir-projects/aztec-nr/balance-set"#' \
    "$f"
done

(cd "$OUT" && sha256sum -c --quiet) <<'SUMS'
f13f0061a80944a9b10d2ffcf3c36f949941f34dc168a872c1f73d013225e848  Nargo.toml
d9cdd52ac66563fc60752f39f9d6063f62a8dbf31ab72f67a0e36da2faa0b49a  LICENSE
0d600a001be16ce7147e0082cac1e9b35bf04a178dc755b9add89ce2d7ef356d  fpc_lib/Nargo.toml
622220e369f5d6a8fb9777e6701dfd2705f4c090d74db3e460517f4b73c39a7f  fpc_lib/src/lib.nr
6663a72769c8c440bb30af432b559d4346d330bcc9a493cc5776950695be7478  private_contract/Nargo.toml
417bf7007e850c6a0813567327689b09ff2ea68464cbd60609faf7f65573a798  private_contract/src/main.nr
SUMS

mkdir -p "$DEST"
rm -rf "$DEST/fpc_lib" "$DEST/private_contract"
cp -r "$OUT/fpc_lib" "$OUT/private_contract" "$OUT/Nargo.toml" "$OUT/LICENSE" "$DEST/"
echo "Fetched the PrivateFPC at $COMMIT into $DEST"
echo "Next: cd \"$DEST\" && aztec compile"

#!/usr/bin/env bash
# Run every maintained check on the Aztec v6 Skill from one command.
#
#   tools/check-all.sh                 # local run: every check whose tool and inputs are present
#   tools/check-all.sh --ci            # what CI runs (.github/workflows/checks.yml): skips local-only checks, and
#                                      #   ruff must be installed
#   tools/check-all.sh --base REF      # also require that skill text removed since REF is moved, not lost (CI passes
#                                      #   the pull request's base branch); without it, HEAD~1..HEAD is a warning
#   tools/check-all.sh --cuts FILE     # a file listing deliberate cuts for --base (CI passes the PR description)
#   tools/check-all.sh --strict        # known-failing checks count as failures too
#   tools/check-all.sh --network       # also run scripts/fee_estimate.py against live public endpoints
# An executable tools/check-local.sh adds local checks to the summary.
#
# Written for an AI or human maintainer. This script owns no check logic: each line calls a tool that owns its own
# rules and documents them in its header or README. Run it from anywhere; it changes to the repository root.
#
# Groups:
#   required      must pass; a failure makes the run exit 1.
#   known-failing fail on today's tree for a recorded reason (printed with each); reported, and the run still exits 0
#                 unless --strict. When one passes, move it to required.
#   warning       report something a person should look at; never fails the run, even with --strict.
#   local-only    need sibling source clones, a gh login or node_modules; skipped by --ci.
#
# Not run here, because they need the Aztec toolchain and a local network or TXE, and print results for a person
# to compare: the claim checks and rigs in checks/ (see checks/README.md).
set -uo pipefail

cd "$(dirname -- "${BASH_SOURCE[0]}")/.." || exit 2
PY="${PYTHON:-python3}"
export PYTHONDONTWRITEBYTECODE=1  # never leave __pycache__ beside a tool

CI=0; STRICT=0; NETWORK=0; BASE=""; CUTS=()
while [[ $# -gt 0 ]]; do
  case "$1" in
    --ci) CI=1 ;;
    --strict) STRICT=1 ;;
    --network) NETWORK=1 ;;
    --base) [[ $# -ge 2 ]] || { echo "--base needs a git ref" >&2; exit 2; }; BASE="$2"; shift ;;
    --cuts) [[ $# -ge 2 ]] || { echo "--cuts needs a file" >&2; exit 2; }; CUTS+=(--cuts "$2"); shift ;;
    -h|--help) sed -n '2,/^set /{ /^#/p; /^$/p; }' "${BASH_SOURCE[0]}"; exit 0 ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
  shift
done

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
FAILED=(); KNOWN=(); PASSED=(); SKIPPED=(); WARNED=()

# run GROUP NAME REASON -- command...
run() {
  local group="$1" name="$2" reason="$3"; shift 4
  local log="$TMP/$(echo "$name" | tr -c 'A-Za-z0-9' '_').log"
  if "$@" >"$log" 2>&1; then
    PASSED+=("$name"); printf 'PASS  %s\n' "$name"
    return
  fi
  if [[ "$group" == warn ]]; then
    WARNED+=("$name"); printf 'WARN  %s\n' "$name"
  elif [[ "$group" == known && "$STRICT" == 0 ]]; then
    KNOWN+=("$name"); printf 'KNOWN %s  (%s)\n' "$name" "$reason"
  else
    FAILED+=("$name"); printf 'FAIL  %s\n' "$name"
    [[ -n "$reason" ]] && printf '      known reason: %s\n' "$reason"
  fi
  tail -n 15 "$log" | sed 's/^/      | /'
}

skip() { SKIPPED+=("$1"); printf 'SKIP  %s  (%s)\n' "$1" "$2"; }

compile_all() {
  "$PY" -c 'import py_compile, sys
bad = 0
for i, f in enumerate(sys.argv[2:]):
    try:
        py_compile.compile(f, cfile=f"{sys.argv[1]}/{i}.pyc", doraise=True)
    except py_compile.PyCompileError as e:
        print(e); bad += 1
print(f"{len(sys.argv) - 2} files")
sys.exit(1 if bad else 0)' "$TMP" "$@"
}

echo "== required"
run req "decision graphs: format, links, reachability (graph_check.py)" "" -- \
  "$PY" tools/skill-checks/graph_check.py
run req "decision-graph pages render (decision-graphs/build.py into a temp dir)" "" -- \
  "$PY" -c 'import pathlib, sys; sys.path.insert(0, "tools/decision-graphs"); import build; build.OUT = pathlib.Path(sys.argv[1]); build.main()' "$TMP/graphs"
run req "CONTENTS.md current; links in SKILL.md, CONTENTS.md and the aztec-v6-maintainer skill resolve (contents.py --check)" "" -- \
  "$PY" tools/skill-checks/contents.py --check
run req "§ pointers land on an existing subsection and named label (pointer_integrity.py)" "" -- \
  "$PY" tools/skill-checks/pointer_integrity.py
run req "skill frontmatter and plugin packaging (plugin_check.py)" "" -- \
  "$PY" tools/skill-checks/plugin_check.py
run req "citations: every [X##] has an entry, entries parse, are cited and pinned, ranges and § targets valid (check_citations.py)" "" -- \
  "$PY" tools/bibliography/check_citations.py
run req "shipped script: private_note_layout.py on its example" "" -- \
  "$PY" skills/aztec-v6/scripts/private_note_layout.py skills/aztec-v6/scripts/examples/private-note-layout.json
run req "shipped script: public_state_layout.py on its example" "" -- \
  "$PY" skills/aztec-v6/scripts/public_state_layout.py skills/aztec-v6/scripts/examples/public-state-layout.json
run req "shipped script: fee_estimate.py compiles (live run needs --network)" "" -- \
  "$PY" -c 'import py_compile, sys; py_compile.compile(sys.argv[1], cfile=sys.argv[2], doraise=True)' \
  skills/aztec-v6/scripts/fee_estimate.py "$TMP/fee_estimate.pyc"

# Every tracked Python file under skills/, tools/ and checks/ that exists in this checkout.
PYFILES=()
while IFS= read -r f; do PYFILES+=("$f"); done < <(
  { git ls-files -- 'skills/*.py' 'tools/*.py' 'checks/*.py' 2>/dev/null; } | while IFS= read -r f; do [[ -f "$f" ]] && echo "$f"; done
)
if [[ "${#PYFILES[@]}" -gt 0 ]]; then
  run req "Python compiles (${#PYFILES[@]} tracked files under skills/, tools/ and checks/)" "" -- compile_all "${PYFILES[@]}"
else
  skip "Python compiles" "no git checkout to list the files from"
fi

run req "unit tests: tools/skill-checks/tests (moved_not_lost, plugin_check)" "" -- \
  "$PY" -m unittest discover -s tools/skill-checks/tests -t tools/skill-checks/tests
run req "unit tests: tools/release (Claude skill ZIP)" "" -- \
  "$PY" -m unittest discover -s tools/release
run req "unit tests: checks/tests (repin)" "" -- \
  "$PY" -m unittest discover -s checks/tests -t checks/tests
run req "unit tests: tools/bibliography/tests (check_citations)" "" -- \
  "$PY" -m unittest discover -s tools/bibliography/tests -t tools/bibliography/tests

# Formatting and lint of the shipped Python (scope and rules: ruff.toml; CI pins the version).
if command -v ruff >/dev/null 2>&1; then
  run req "ruff format --check ($(ruff --version))" "" -- ruff format --check .
  run req "ruff check" "" -- ruff check .
elif [[ "$CI" == 1 ]]; then
  run req "ruff installed (CI installs the version pinned in .github/workflows/checks.yml)" "" -- false
else
  skip "ruff format --check and ruff check" "ruff not installed: pip install ruff (CI pins the version)"
fi

# "Moved, not lost": every sentence removed from the skill must still be in it, or be listed under a "Deliberate
# cuts" heading in a Markdown file the change adds or modifies, or in a --cuts file (format: the tool's header).
if [[ -n "$BASE" ]]; then
  if MB="$(git merge-base "$BASE" HEAD 2>/dev/null)"; then
    run req "removed skill text is moved, not lost, merge-base($BASE) to HEAD (moved_not_lost.py)" "" -- \
      "$PY" tools/skill-checks/moved_not_lost.py --base "$MB" --head HEAD ${CUTS[@]+"${CUTS[@]}"}
  else
    run req "moved, not lost: --base $BASE resolves (fetch the base branch; CI uses fetch-depth 0)" "" -- false
  fi
fi

echo "== warning"
if [[ -z "$BASE" ]]; then
  if git rev-parse -q --verify 'HEAD~1^{commit}' >/dev/null 2>&1; then
    run warn "removed skill text is moved, not lost, HEAD~1 to HEAD (moved_not_lost.py)" "" -- \
      "$PY" tools/skill-checks/moved_not_lost.py --base HEAD~1 --head HEAD ${CUTS[@]+"${CUTS[@]}"}
  else
    skip "moved, not lost (moved_not_lost.py)" "no HEAD~1 in this checkout"
  fi
fi

# Online: it reads local source clones, else gh, and uses git ls-remote. CI runs it as its own step instead
# (check_pins.py --fetch: weekly in full, and on pull requests that change citations).
if [[ "$CI" == 1 ]]; then
  skip "bibliography pins, render drift and cited ranges (check_pins.py)" "online; CI runs check_pins.py --fetch as its own step"
elif command -v gh >/dev/null 2>&1 || [[ -d "${AZTEC_SKILL_CLONES:-..}/aztec-node" ]]; then
  run req "bibliography pins, render drift and cited ranges (check_pins.py)" "" -- \
    "$PY" tools/bibliography/check_pins.py
else
  skip "bibliography pins (check_pins.py)" "no local clones and no gh; run check_pins.py --fetch"
fi

echo "== optional"
if [[ "$NETWORK" == 1 ]]; then
  run req "shipped script: fee_estimate.py live run" "" -- "$PY" skills/aztec-v6/scripts/fee_estimate.py
else
  skip "fee_estimate.py live run" "pass --network"
fi
if [[ -x tools/check-local.sh ]]; then
  echo "== tools/check-local.sh"
  source tools/check-local.sh
fi

echo
printf '%d passed, %d failed, %d known-failing, %d warnings, %d skipped\n' "${#PASSED[@]}" "${#FAILED[@]}" "${#KNOWN[@]}" "${#WARNED[@]}" "${#SKIPPED[@]}"
[[ "${#FAILED[@]}" == 0 ]]

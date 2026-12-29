#!/usr/bin/env bash
# Mutation test for the release gate script: copy an isolated minimal repo,
# inject the old hdiutil-retry exit-code bug into the copy, and prove the gate
# test fails non-zero without printing ALL_RELEASE_GATE_TESTS_OK. Also prove an
# unmutated copy passes. Runs under macOS /bin/bash 3.2 assertions explicitly.
set -euo pipefail

DESKTOP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REPO_ROOT="$(cd "$DESKTOP_DIR/.." && pwd)"

if [[ "$(uname -s)" != "Darwin" ]]; then
  echo "skip: macOS-only release gate mutation test"
  exit 0
fi

RETRY_SHELL="/bin/bash"
RETRY_BASH_VERSION="$("$RETRY_SHELL" -c 'printf %s "$BASH_VERSION"')"
case "$RETRY_BASH_VERSION" in
  3.2.*) ;;
  *)
    echo "expected macOS bash 3.2 at $RETRY_SHELL, got $RETRY_BASH_VERSION" >&2
    exit 1
    ;;
esac

TMP_DIR="$(mktemp -d "${TMPDIR:-/tmp}/litchi-gate-mutation.XXXXXX")"
cleanup() {
  rm -rf "$TMP_DIR"
}
trap cleanup EXIT

copy_fixture() {
  local dest="$1"
  mkdir -p "$dest/desktop/src-tauri" "$dest/core/src/litchi_download" "$dest/.github/workflows"
  cp -R "$DESKTOP_DIR/scripts" "$dest/desktop/scripts"
  cp "$DESKTOP_DIR/Cargo.toml" "$dest/desktop/Cargo.toml"
  cp "$DESKTOP_DIR/src-tauri/tauri.conf.json" "$dest/desktop/src-tauri/tauri.conf.json"
  cp "$REPO_ROOT/core/pyproject.toml" "$dest/core/pyproject.toml"
  cp "$REPO_ROOT/core/src/litchi_download/__init__.py" "$dest/core/src/litchi_download/__init__.py"
  if [[ -f "$REPO_ROOT/.github/workflows/release.yml" ]]; then
    cp "$REPO_ROOT/.github/workflows/release.yml" "$dest/.github/workflows/release.yml"
  fi
}

run_gate_copy() {
  local root="$1"
  local log="$2"
  local rc=0
  LITCHI_SKIP_GATE_MUTATION=1 "$RETRY_SHELL" \
    "$root/desktop/scripts/test-macos-release-gates.sh" >"$log" 2>&1 || rc=$?
  return "$rc"
}

# 1) Unmutated isolated copy must pass and print the sentinel.
GOOD_COPY="$TMP_DIR/good"
copy_fixture "$GOOD_COPY"
GOOD_RC=0
run_gate_copy "$GOOD_COPY" "$TMP_DIR/good.log" || GOOD_RC=$?
if [[ "$GOOD_RC" -ne 0 ]]; then
  echo "unmutated isolated copy unexpectedly failed (exit=$GOOD_RC)" >&2
  cat "$TMP_DIR/good.log" >&2
  exit 1
fi
if ! grep -Fq 'ALL_RELEASE_GATE_TESTS_OK' "$TMP_DIR/good.log"; then
  echo "unmutated isolated copy did not print ALL_RELEASE_GATE_TESTS_OK" >&2
  cat "$TMP_DIR/good.log" >&2
  exit 1
fi
echo "ok: unmutated isolated copy passes under /bin/bash $RETRY_BASH_VERSION"

# 2) Mutated copy with the old after-if `$?` bug must fail loudly.
BAD_COPY="$TMP_DIR/mutated"
copy_fixture "$BAD_COPY"
MUTATED_HELPER="$BAD_COPY/desktop/scripts/hdiutil-retry.sh"
perl -0pi -e 's/    else\n      status=\$\?\n    fi\n/    fi\n    status=\$?\n/' "$MUTATED_HELPER"
if ! grep -q '^    status=\$?' "$MUTATED_HELPER" || grep -q '^    else$' "$MUTATED_HELPER"; then
  echo "mutation setup failed: old hdiutil status bug was not injected" >&2
  exit 1
fi
BAD_RC=0
run_gate_copy "$BAD_COPY" "$TMP_DIR/mutated.log" || BAD_RC=$?
if [[ "$BAD_RC" -eq 0 ]]; then
  echo "mutated copy unexpectedly passed the release gate script" >&2
  cat "$TMP_DIR/mutated.log" >&2
  exit 1
fi
if grep -Fq 'ALL_RELEASE_GATE_TESTS_OK' "$TMP_DIR/mutated.log"; then
  echo "mutated copy printed ALL_RELEASE_GATE_TESTS_OK despite injected bug" >&2
  cat "$TMP_DIR/mutated.log" >&2
  exit 1
fi
if ! grep -Fq 'assertion failed: persistent Resource busy exit code' "$TMP_DIR/mutated.log"; then
  echo "mutated copy failed for an unexpected reason" >&2
  cat "$TMP_DIR/mutated.log" >&2
  exit 1
fi
echo "ok: injected hdiutil exit-code bug fails gate (exit=$BAD_RC) without ALL_RELEASE_GATE_TESTS_OK"

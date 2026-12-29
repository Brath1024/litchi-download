#!/usr/bin/env bash
# Credential-free tests for the fail-closed release gates. Never signs, never
# contacts Apple, never touches keys/secrets; asserts that missing or partial
# signing/notarization configuration exits non-zero and emits no package.
set -euo pipefail

DESKTOP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BUILD_SCRIPT="$DESKTOP_DIR/scripts/build-macos-installer.sh"
VERIFY_SCRIPT="$DESKTOP_DIR/scripts/verify-macos-release.sh"
CHECK_SCRIPT="$DESKTOP_DIR/scripts/check-macos-bundle.sh"

if [[ "$(uname -s)" != "Darwin" ]]; then
  echo "skip: macOS-only release gate tests"
  exit 0
fi

TMP_DIR="$(mktemp -d "${TMPDIR:-/tmp}/litchi-gate-test.XXXXXX")"
cleanup() {
  rm -rf "$TMP_DIR"
}
trap cleanup EXIT

clean_env() {
  env -u LITCHI_DEVELOPER_ID_APPLICATION -u LITCHI_DEVELOPER_ID_INSTALLER \
    -u LITCHI_NOTARY_KEYCHAIN_PROFILE -u LITCHI_NOTARY_KEY_ID \
    -u LITCHI_NOTARY_ISSUER_ID -u LITCHI_NOTARY_KEY_PATH "$@"
}

# Explicit assertion helpers: macOS bash 3.2 does not abort set -e on a
# failing bare `[[ ... ]]`, so failures must exit explicitly.
assert_equals() {
  local expected="$1"
  local actual="$2"
  local label="$3"
  if [[ "$actual" != "$expected" ]]; then
    echo "assertion failed: $label (expected '$expected', got '$actual')" >&2
    exit 1
  fi
}

assert_log_contains() {
  local expected="$1"
  local file="$2"
  local label="$3"
  if ! grep -Fq -- "$expected" "$file"; then
    echo "assertion failed: $label missing '$expected'" >&2
    if [[ -f "$file" ]]; then
      cat "$file" >&2
    fi
    exit 1
  fi
}

assert_fail_closed() {
  local name="$1"
  local expected="$2"
  shift 2
  local out_dir="$TMP_DIR/$name"
  local log="$TMP_DIR/$name.log"
  local rc=0
  clean_env LITCHI_INSTALLER_OUT="$out_dir" "$@" >"$log" 2>&1 || rc=$?
  if [[ "$rc" -eq 0 ]]; then
    echo "gate test '$name' unexpectedly succeeded" >&2
    cat "$log" >&2
    exit 1
  fi
  if ! grep -Fq "$expected" "$log"; then
    echo "gate test '$name' missing expected message: $expected" >&2
    cat "$log" >&2
    exit 1
  fi
  if find "$out_dir" -name '*.pkg' -print -quit 2>/dev/null | grep -q .; then
    echo "gate test '$name' emitted a .pkg despite missing prerequisites" >&2
    exit 1
  fi
  echo "ok: $name (exit=$rc, no package emitted)"
}

assert_fail_closed "no-config" "LITCHI_DEVELOPER_ID_APPLICATION is not configured" "$BUILD_SCRIPT"
assert_fail_closed "wrong-identity-kind" "must be a Developer ID Application identity" \
  env LITCHI_DEVELOPER_ID_APPLICATION='Apple Development: Test (NotARealTeam)' \
  LITCHI_DEVELOPER_ID_INSTALLER='Developer ID Installer: Test (NotARealTeam)' \
  LITCHI_NOTARY_KEYCHAIN_PROFILE='not-a-real-profile' "$BUILD_SCRIPT"
assert_fail_closed "missing-notary" "Apple notarization is not configured" \
  env LITCHI_DEVELOPER_ID_APPLICATION='Developer ID Application: Test (NotARealTeam)' \
  LITCHI_DEVELOPER_ID_INSTALLER='Developer ID Installer: Test (NotARealTeam)' "$BUILD_SCRIPT"
assert_fail_closed "missing-notary-key-file" "LITCHI_NOTARY_KEY_PATH does not point to a readable file" \
  env LITCHI_DEVELOPER_ID_APPLICATION='Developer ID Application: Test (NotARealTeam)' \
  LITCHI_DEVELOPER_ID_INSTALLER='Developer ID Installer: Test (NotARealTeam)' \
  LITCHI_NOTARY_KEY_ID='TESTKEYID' LITCHI_NOTARY_ISSUER_ID='TESTISSUER' \
  LITCHI_NOTARY_KEY_PATH="$TMP_DIR/missing.key" "$BUILD_SCRIPT"
assert_fail_closed "identity-not-in-keychain" "is not available in the keychain" \
  env LITCHI_DEVELOPER_ID_APPLICATION='Developer ID Application: Test (NotARealTeam)' \
  LITCHI_DEVELOPER_ID_INSTALLER='Developer ID Installer: Test (NotARealTeam)' \
  LITCHI_NOTARY_KEYCHAIN_PROFILE='not-a-real-profile' "$BUILD_SCRIPT"

# Signed-release verifier must reject an unsigned/dummy package.
dummy_pkg="$TMP_DIR/dummy.pkg"
printf 'not a package\n' > "$dummy_pkg"
printf '%s  dummy.pkg\n' "$(shasum -a 256 "$dummy_pkg" | awk '{print $1}')" > "$TMP_DIR/SHA256SUMS.txt"
rc=0
"$VERIFY_SCRIPT" "$dummy_pkg" "$TMP_DIR/SHA256SUMS.txt" 0.5.2 >"$TMP_DIR/dummy.log" 2>&1 || rc=$?
if [[ "$rc" -eq 0 ]]; then
  echo "signed verifier unexpectedly accepted a dummy package" >&2
  exit 1
fi
echo "ok: signed-package verifier rejects dummy/unsigned package (exit=$rc)"

rc=0
"$DESKTOP_DIR/scripts/verify-macos-prerelease.sh" "$dummy_pkg" "$TMP_DIR/SHA256SUMS.txt" 0.5.2 >"$TMP_DIR/dummy-prerelease.log" 2>&1 || rc=$?
if [[ "$rc" -eq 0 ]]; then
  echo "prerelease verifier unexpectedly accepted a dummy package" >&2
  exit 1
fi
echo "ok: unsigned-preview verifier rejects dummy package (exit=$rc)"

# Bundle compatibility checker must reject an incomplete app bundle.
mkdir -p "$TMP_DIR/fake.app/Contents/MacOS"
rc=0
"$CHECK_SCRIPT" "$TMP_DIR/fake.app" 0.5.2 >"$TMP_DIR/fake.log" 2>&1 || rc=$?
if [[ "$rc" -eq 0 ]]; then
  echo "bundle checker unexpectedly accepted an incomplete app" >&2
  exit 1
fi
echo "ok: bundle checker rejects incomplete app (exit=$rc)"

# Static shell syntax and workflow invariants.
for script in "$DESKTOP_DIR"/scripts/*.sh; do
  if ! bash -n "$script"; then
    echo "shell syntax check failed: $script" >&2
    exit 1
  fi
done
workflow="$DESKTOP_DIR/../.github/workflows/release.yml"
if [[ -f "$workflow" ]]; then
  if ! grep -q 'needs:' "$workflow"; then
    echo "release workflow missing job dependencies" >&2
    exit 1
  fi
  if ! grep -q '^      - verify-macos-artifact$' "$workflow"; then
    echo "release workflow release job must depend on verify-macos-artifact" >&2
    exit 1
  fi
  if grep -q '^  publish:' "$workflow"; then
    echo "unexpected early publish job" >&2
    exit 1
  fi
  if grep -q 'secrets\.' "$workflow"; then
    echo "unsigned prerelease workflow must not require repository secrets" >&2
    exit 1
  fi
  if ! grep -q -- '--unsigned-prerelease' "$workflow" || ! grep -q -- '--prerelease' "$workflow"; then
    echo "unsigned prerelease workflow flags missing" >&2
    exit 1
  fi
  if ! grep -q 'unsigned-unnotarized.dmg' "$workflow"; then
    echo "DMG asset name missing from release workflow" >&2
    exit 1
  fi
  if [ "$(grep -c 'gh release create' "$workflow")" -ne 1 ]; then
    echo "release workflow must contain exactly one gh release create" >&2
    exit 1
  fi
fi
# Bounded hdiutil create retry: only transient "Resource busy" is retried.
# Run the function through macOS /bin/bash (3.2) so exit-code propagation is
# verified under the shell used by CI runners, not just the caller's shell.
HDIUTIL_RETRY_SHELL="/bin/bash"
retry_bash_version="$("$HDIUTIL_RETRY_SHELL" -c 'printf %s "$BASH_VERSION"')"
case "$retry_bash_version" in
  3.2.*) ;;
  *)
    echo "expected macOS bash 3.2 at $HDIUTIL_RETRY_SHELL, got $retry_bash_version" >&2
    exit 1
    ;;
esac
echo "ok: hdiutil retry cases run under /bin/bash $retry_bash_version"

HDIUTIL_TEST_DIR="$TMP_DIR/hdiutil-retry"
mkdir -p "$HDIUTIL_TEST_DIR"
cat >"$HDIUTIL_TEST_DIR/fake-hdiutil" <<'FAKE'
#!/usr/bin/env bash
set -euo pipefail
count=0
if [[ -f "$FAKE_HDIUTIL_COUNTER" ]]; then
  count="$(cat "$FAKE_HDIUTIL_COUNTER")"
fi
count=$((count + 1))
printf '%s' "$count" >"$FAKE_HDIUTIL_COUNTER"
last=""
for arg in "$@"; do
  last="$arg"
done
case "$FAKE_HDIUTIL_MODE" in
  flaky)
    if [[ "$count" -lt 3 ]]; then
      echo "hdiutil: create failed - Resource busy" >&2
      exit 7
    fi
    touch "$last"
    exit 0
    ;;
  busy)
    echo "hdiutil: create failed - Resource busy" >&2
    exit 7
    ;;
  fatal)
    echo "hdiutil: create failed - No space left on device" >&2
    exit 42
    ;;
  *)
    echo "unexpected mode" >&2
    exit 2
    ;;
esac
FAKE
chmod +x "$HDIUTIL_TEST_DIR/fake-hdiutil"
cat >"$HDIUTIL_TEST_DIR/run-retry.sh" <<'RUN'
#!/bin/bash
set -u
source "$1"
hdiutil_create_with_retry "$2" "test" "$3"
RUN
chmod +x "$HDIUTIL_TEST_DIR/run-retry.sh"
export LITCHI_HDIUTIL_BIN="$HDIUTIL_TEST_DIR/fake-hdiutil"
export LITCHI_HDIUTIL_CREATE_ATTEMPTS=3
export LITCHI_HDIUTIL_RETRY_DELAY_SECONDS=0
RETRY_HELPER="$DESKTOP_DIR/scripts/hdiutil-retry.sh"

export FAKE_HDIUTIL_MODE=flaky
export FAKE_HDIUTIL_COUNTER="$HDIUTIL_TEST_DIR/count-flaky"
rc=0
"$HDIUTIL_RETRY_SHELL" "$HDIUTIL_TEST_DIR/run-retry.sh" \
  "$RETRY_HELPER" "$HDIUTIL_TEST_DIR/flaky.dmg" "$HDIUTIL_TEST_DIR" \
  >"$HDIUTIL_TEST_DIR/flaky.out" 2>&1 || rc=$?
assert_equals 0 "$rc" "flaky retry exit code"
assert_equals 3 "$(cat "$FAKE_HDIUTIL_COUNTER")" "flaky retry attempt count"
if [[ ! -f "$HDIUTIL_TEST_DIR/flaky.dmg" ]]; then
  echo "assertion failed: flaky retry did not create DMG" >&2
  exit 1
fi
echo "ok: hdiutil create retries transient Resource busy and succeeds on attempt 3 (rc=0)"

export FAKE_HDIUTIL_MODE=busy
export FAKE_HDIUTIL_COUNTER="$HDIUTIL_TEST_DIR/count-busy"
rc=0
"$HDIUTIL_RETRY_SHELL" "$HDIUTIL_TEST_DIR/run-retry.sh" \
  "$RETRY_HELPER" "$HDIUTIL_TEST_DIR/busy.dmg" "$HDIUTIL_TEST_DIR" \
  >"$HDIUTIL_TEST_DIR/busy.out" 2>&1 || rc=$?
assert_equals 7 "$rc" "persistent Resource busy exit code"
assert_equals 3 "$(cat "$FAKE_HDIUTIL_COUNTER")" "persistent Resource busy attempt count"
assert_log_contains "Resource busy" "$HDIUTIL_TEST_DIR/busy.out" "busy failure output"
if [[ -e "$HDIUTIL_TEST_DIR/busy.dmg" ]]; then
  echo "assertion failed: busy retry left a DMG behind" >&2
  exit 1
fi
echo "ok: hdiutil create keeps failing with original exit 7 after bounded 3 attempts"

export FAKE_HDIUTIL_MODE=fatal
export FAKE_HDIUTIL_COUNTER="$HDIUTIL_TEST_DIR/count-fatal"
rc=0
"$HDIUTIL_RETRY_SHELL" "$HDIUTIL_TEST_DIR/run-retry.sh" \
  "$RETRY_HELPER" "$HDIUTIL_TEST_DIR/fatal.dmg" "$HDIUTIL_TEST_DIR" \
  >"$HDIUTIL_TEST_DIR/fatal.out" 2>&1 || rc=$?
assert_equals 42 "$rc" "fatal hdiutil exit code"
assert_equals 1 "$(cat "$FAKE_HDIUTIL_COUNTER")" "fatal hdiutil attempt count"
assert_log_contains "No space left on device" "$HDIUTIL_TEST_DIR/fatal.out" "fatal failure output"
if [[ -e "$HDIUTIL_TEST_DIR/fatal.dmg" ]]; then
  echo "assertion failed: fatal hdiutil failure left a DMG behind" >&2
  exit 1
fi
echo "ok: hdiutil create does not retry fatal failure and propagates exit 42"

if ! grep -Fq 'hdiutil_create_with_retry' "$BUILD_SCRIPT"; then
  echo "assertion failed: build script does not call hdiutil_create_with_retry" >&2
  exit 1
fi
if grep -Eq '^[[:space:]]*hdiutil create' "$BUILD_SCRIPT"; then
  echo "build script must call the bounded retry helper, not hdiutil create directly" >&2
  exit 1
fi

if [[ "${LITCHI_SKIP_GATE_MUTATION:-0}" != "1" && -x "$DESKTOP_DIR/scripts/test-macos-release-gates-mutation.sh" ]]; then
  LITCHI_SKIP_GATE_MUTATION=1 "$DESKTOP_DIR/scripts/test-macos-release-gates-mutation.sh"
fi

echo "ok: static shell syntax and release workflow dependency checks"
echo "ALL_RELEASE_GATE_TESTS_OK"

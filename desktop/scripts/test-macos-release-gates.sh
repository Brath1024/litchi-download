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
  bash -n "$script"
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
echo "ok: static shell syntax and release workflow dependency checks"
echo "ALL_RELEASE_GATE_TESTS_OK"

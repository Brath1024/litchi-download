#!/usr/bin/env bash
# Verifies an explicitly labeled unsigned/unnotarized macOS arm64 technical
# preview package: SHA-256, package must not claim Developer ID signature,
# unpacked app bundle compatibility/licenses, and architecture/minos. Does not
# run notarization or bypass Gatekeeper and does not claim a signed status.
set -euo pipefail

DESKTOP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PKG_PATH="${1:?usage: verify-macos-prerelease.sh <pkg> [SHA256SUMS.txt] [expected-version]}"
SUMS_PATH="${2:-$(dirname "$PKG_PATH")/SHA256SUMS.txt}"
EXPECTED_VERSION="${3:-0.5.0}"
PKG_PATH="$(cd "$(dirname "$PKG_PATH")" && pwd)/$(basename "$PKG_PATH")"
SUMS_PATH="$(cd "$(dirname "$SUMS_PATH")" && pwd)/$(basename "$SUMS_PATH")"

fail() {
  echo "prerelease verification failed: $*" >&2
  exit 1
}

[[ -f "$PKG_PATH" ]] || fail "package not found"
[[ -f "$SUMS_PATH" ]] || fail "SHA256SUMS.txt not found"
grep -Fq "  $(basename "$PKG_PATH")" "$SUMS_PATH" || fail "SHA256SUMS.txt does not list $(basename "$PKG_PATH")"
(
  cd "$(dirname "$PKG_PATH")"
  shasum -a 256 -c "$(basename "$SUMS_PATH")" >/dev/null
) || fail "SHA-256 verification failed"

PKG_SIG="$(pkgutil --check-signature "$PKG_PATH" 2>&1 || true)"
if printf '%s\n' "$PKG_SIG" | grep -q 'Developer ID Installer:'; then
  fail "expected an unsigned technical preview package, but it is Developer ID Installer signed"
fi
printf '%s\n' "$PKG_SIG" | grep -q 'Status: no signature' \
  || fail "expected package signature status 'no signature' for unsigned technical preview"
if xcrun stapler validate "$PKG_PATH" >/dev/null 2>&1; then
  fail "expected no notarization ticket on unsigned technical preview package"
fi

TMP_DIR="$(mktemp -d "${TMPDIR:-/tmp}/litchi-verify-prerelease.XXXXXX")"
cleanup() {
  rm -rf "$TMP_DIR"
}
trap cleanup EXIT
pkgutil --expand-full "$PKG_PATH" "$TMP_DIR/expanded" >/dev/null 2>&1 || fail "pkgutil expand-full failed"
APP_DIR="$(find "$TMP_DIR/expanded" -type d -name 'litchi-download.app' -print -quit)"
[[ -n "$APP_DIR" && -d "$APP_DIR" ]] || fail "no litchi-download.app found in package payload"

APP_SIG="$(codesign -dv --verbose=4 "$APP_DIR" 2>&1 || true)"
if printf '%s\n' "$APP_SIG" | grep -q '^Authority='; then
  fail "expected unsigned app bundle, but it has a certificate authority"
fi
printf '%s\n' "$APP_SIG" | grep -q 'Signature=adhoc' \
  || fail "expected linker ad-hoc signed app binary for unsigned technical preview"
if xcrun stapler validate "$APP_DIR" >/dev/null 2>&1; then
  fail "expected no notarization ticket on unsigned technical preview app"
fi
"$DESKTOP_DIR/scripts/check-macos-bundle.sh" "$APP_DIR" "$EXPECTED_VERSION"

license_manifest="$APP_DIR/Contents/Resources/licenses/Rust-dependencies.txt"
[[ -s "$license_manifest" ]] || fail "missing bundled Rust dependency license manifest"
if grep -Eqi '\b(GPL|AGPL|LGPL)-' "$license_manifest"; then
  fail "unexpected GPL/AGPL/LGPL identifier in bundled Rust dependency manifest"
fi

echo "prerelease_verification_ok pkg=$PKG_PATH version=$EXPECTED_VERSION sha256_verified=true signed=false notarized=false stapled=false unsigned_unnotarized_label=true bundle_checked=true license_manifest_checked=true"

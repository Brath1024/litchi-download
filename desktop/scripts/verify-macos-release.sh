#!/usr/bin/env bash
# Verifies a signed, notarized, stapled macOS installer package and its checksum.
# Fails closed on any missing/invalid signature, ticket, Gatekeeper assessment,
# bundle layout/compatibility issue, or SHA-256 mismatch.
set -euo pipefail

DESKTOP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PKG_PATH="${1:?usage: verify-macos-release.sh <pkg> [SHA256SUMS.txt] [expected-version]}"
SUMS_PATH="${2:-$(dirname "$PKG_PATH")/SHA256SUMS.txt}"
EXPECTED_VERSION="${3:-0.5.2}"
PKG_PATH="$(cd "$(dirname "$PKG_PATH")" && pwd)/$(basename "$PKG_PATH")"
SUMS_PATH="$(cd "$(dirname "$SUMS_PATH")" && pwd)/$(basename "$SUMS_PATH")"

fail() {
  echo "release verification failed: $*" >&2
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
printf '%s\n' "$PKG_SIG" | grep -q 'Status: signed by a developer certificate issued by Apple for distribution' \
  || fail "installer package signature status is not accepted Developer ID"
printf '%s\n' "$PKG_SIG" | grep -q 'Developer ID Installer:' \
  || fail "installer package is not signed by Developer ID Installer"
xcrun stapler validate "$PKG_PATH" >/dev/null 2>&1 || fail "installer package stapler ticket is missing or invalid"
spctl --assess --type install --verbose=4 "$PKG_PATH" || fail "Gatekeeper install assessment rejected the package"

TMP_DIR="$(mktemp -d "${TMPDIR:-/tmp}/litchi-verify-release.XXXXXX")"
cleanup() {
  rm -rf "$TMP_DIR"
}
trap cleanup EXIT
pkgutil --expand-full "$PKG_PATH" "$TMP_DIR/expanded" >/dev/null 2>&1 || fail "pkgutil expand-full failed"
APP_DIR="$(find "$TMP_DIR/expanded" -type d -name 'litchi-download.app' -print -quit)"
[[ -n "$APP_DIR" && -d "$APP_DIR" ]] || fail "no litchi-download.app found in package payload"

codesign --verify --deep --strict --verbose=2 "$APP_DIR" >/dev/null 2>&1 || fail "app deep codesign verification failed"
APP_SIG="$(codesign -dv --verbose=4 "$APP_DIR" 2>&1 || true)"
printf '%s\n' "$APP_SIG" | grep -q '^Authority=Developer ID Application: ' || fail "app is not signed by Developer ID Application"
printf '%s\n' "$APP_SIG" | grep -q '^TeamIdentifier=' || fail "app signature has no TeamIdentifier"
if printf '%s\n' "$APP_SIG" | grep -q '^TeamIdentifier=not set$'; then
  fail "app signature TeamIdentifier is not set"
fi
xcrun stapler validate "$APP_DIR" >/dev/null 2>&1 || fail "app stapler ticket is missing or invalid"
spctl --assess --type execute --verbose=4 "$APP_DIR" || fail "Gatekeeper execute assessment rejected the app"
"$DESKTOP_DIR/scripts/check-macos-bundle.sh" "$APP_DIR" "$EXPECTED_VERSION"

echo "release_verification_ok pkg=$PKG_PATH version=$EXPECTED_VERSION sha256_verified=true developer_id_installer_signed=true app_developer_id_signed=true pkg_stapled=true app_stapled=true gatekeeper_accepted=true bundle_checked=true"

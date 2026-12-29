#!/usr/bin/env bash
# Bounded retry for transient `hdiutil create ... Resource busy` seen on hosted
# macOS runners. Only "Resource busy" is retried; any other failure returns
# immediately and the final failure is preserved for the caller.

hdiutil_create_with_retry() {
  local image_path="$1"
  local volname="$2"
  local srcfolder="$3"
  local max_attempts="${LITCHI_HDIUTIL_CREATE_ATTEMPTS:-3}"
  local delay_seconds="${LITCHI_HDIUTIL_RETRY_DELAY_SECONDS:-2}"
  local hdiutil_bin="${LITCHI_HDIUTIL_BIN:-hdiutil}"
  local attempt=1
  local output
  local status

  if ! [[ "$max_attempts" =~ ^[1-9][0-9]*$ ]]; then
    echo "error: LITCHI_HDIUTIL_CREATE_ATTEMPTS must be a positive integer" >&2
    return 2
  fi
  if ! command -v "$hdiutil_bin" >/dev/null 2>&1; then
    echo "error: hdiutil is required to build the DMG" >&2
    return 1
  fi

  while true; do
    if output="$("$hdiutil_bin" create \
      -volname "$volname" \
      -srcfolder "$srcfolder" \
      -ov \
      -format UDZO \
      "$image_path" 2>&1)"; then
      return 0
    else
      status=$?
    fi
    if [[ "$output" == *"Resource busy"* && "$attempt" -lt "$max_attempts" ]]; then
      echo "== hdiutil create transient Resource busy; retry ${attempt}/${max_attempts} after ${delay_seconds}s" >&2
      rm -f "$image_path"
      sleep "$delay_seconds"
      attempt=$((attempt + 1))
      continue
    fi
    printf '%s\n' "$output" >&2
    return "$status"
  done
}

#!/usr/bin/env bash
set -euo pipefail

DESKTOP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=/dev/null
source "$DESKTOP_DIR/scripts/rust-env.sh"

WASM_BINDGEN="${WASM_BINDGEN:-${CARGO_HOME:-$HOME/.cargo}/bin/wasm-bindgen}"
if [[ ! -x "$WASM_BINDGEN" ]]; then
  echo "wasm-bindgen CLI not found at $WASM_BINDGEN (run scripts/install-wasm-bindgen.sh)" >&2
  exit 1
fi

(cd "$DESKTOP_DIR" && cargo build -p litchi-desktop-ui --target wasm32-unknown-unknown --release)

OUT="$DESKTOP_DIR/ui/dist"
rm -rf "$OUT"
mkdir -p "$OUT"
"$WASM_BINDGEN" \
  --target web \
  --no-typescript \
  --out-dir "$OUT" \
  --out-name app \
  "$DESKTOP_DIR/target/wasm32-unknown-unknown/release/litchi_desktop_ui.wasm"
cp "$DESKTOP_DIR/ui/web/index.html" "$OUT/index.html"
cp "$DESKTOP_DIR/ui/web/styles.css" "$OUT/styles.css"
cp "$DESKTOP_DIR/ui/web/boot.js" "$OUT/boot.js"
cp "$DESKTOP_DIR/ui/web/library.js" "$OUT/library.js"
cp "$DESKTOP_DIR/src-tauri/icons/icon.svg" "$OUT/favicon.svg"
ls -lh "$OUT"

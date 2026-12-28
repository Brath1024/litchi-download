# Source this file to use the project-isolated Rust toolchain when present (no global changes).
DESKTOP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if [[ -x "$DESKTOP_DIR/.toolchain/cargo/bin/cargo" && -d "$DESKTOP_DIR/.toolchain/rustup" ]]; then
  export RUSTUP_HOME="$DESKTOP_DIR/.toolchain/rustup"
  export CARGO_HOME="$DESKTOP_DIR/.toolchain/cargo"
  export PATH="$DESKTOP_DIR/.toolchain/cargo/bin:$PATH"
fi

#!/usr/bin/env bash
# Regenerates the committed Tauri icon set from src-tauri/icons/icon.svg.
# Requires macOS (iconutil), Google Chrome (headless SVG rasterizer) and a
# python3 with Pillow for deterministic Lanczos downsampling.
set -euo pipefail

DESKTOP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ICON_DIR="$DESKTOP_DIR/src-tauri/icons"
SVG="$ICON_DIR/icon.svg"
CHROME_BIN="${CHROME_BIN:-/Applications/Google Chrome.app/Contents/MacOS/Google Chrome}"
PYTHON_BIN="${PYTHON_BIN:-/usr/bin/python3}"

fail() {
  echo "error: $*" >&2
  exit 1
}

[[ -f "$SVG" ]] || fail "missing SVG source: $SVG"
[[ -x "$CHROME_BIN" ]] || fail "Google Chrome not found (set CHROME_BIN): $CHROME_BIN"
command -v iconutil >/dev/null 2>&1 || fail "iconutil is required (macOS only)"
"$PYTHON_BIN" -c 'import PIL' 2>/dev/null || fail "Pillow is required for $PYTHON_BIN"

WORK_DIR="$(mktemp -d "${TMPDIR:-/tmp}/litchi-icons.XXXXXX")"
cleanup() {
  rm -rf "$WORK_DIR"
}
trap cleanup EXIT

MASTER="$WORK_DIR/master-1024.png"
"$CHROME_BIN" \
  --headless=new \
  --disable-gpu \
  --hide-scrollbars \
  --no-first-run \
  --disable-extensions \
  --user-data-dir="$WORK_DIR/chrome-profile" \
  --force-device-scale-factor=1 \
  --default-background-color=00000000 \
  --window-size=1024,1024 \
  --screenshot="$MASTER" \
  "file://$SVG" >"$WORK_DIR/chrome.log" 2>&1 || {
  cat "$WORK_DIR/chrome.log" >&2
  fail "Chrome headless failed to rasterize $SVG"
}
[[ -s "$MASTER" ]] || fail "Chrome did not produce $MASTER"

ICONSET="$WORK_DIR/icon.iconset"
mkdir -p "$ICONSET"

"$PYTHON_BIN" - "$MASTER" "$ICON_DIR" "$ICONSET" <<'PY'
import sys
from pathlib import Path
from PIL import Image

master_path, icon_dir, iconset_dir = map(Path, sys.argv[1:4])
master = Image.open(master_path).convert("RGBA")
if master.size != (1024, 1024):
    raise SystemExit(f"unexpected master size: {master.size}")
if master.getpixel((0, 0))[3] != 0 or master.getpixel((1023, 1023))[3] != 0:
    raise SystemExit("SVG corners must stay transparent")
if master.getpixel((512, 512))[3] != 255:
    raise SystemExit("SVG body centre must be opaque")

# Tauri PNG set: window icon (32x32 is first .png in bundle.icon), Dock/Finder sizes, master.
tauri_pngs = {
    "16x16.png": 16,
    "32x32.png": 32,
    "64x64.png": 64,
    "128x128.png": 128,
    "128x128@2x.png": 256,
    "256x256.png": 256,
    "512x512.png": 512,
    "icon.png": 1024,
}
for name, size in tauri_pngs.items():
    image = master if size == 1024 else master.resize((size, size), Image.Resampling.LANCZOS)
    image.save(icon_dir / name, format="PNG", optimize=True)
    check = Image.open(icon_dir / name)
    if check.size != (size, size) or check.mode != "RGBA":
        raise SystemExit(f"bad generated PNG {name}: {check.size} {check.mode}")

# macOS iconset consumed by iconutil -c icns.
iconset = {
    "icon_16x16.png": 16,
    "icon_16x16@2x.png": 32,
    "icon_32x32.png": 32,
    "icon_32x32@2x.png": 64,
    "icon_128x128.png": 128,
    "icon_128x128@2x.png": 256,
    "icon_256x256.png": 256,
    "icon_256x256@2x.png": 512,
    "icon_512x512.png": 512,
    "icon_512x512@2x.png": 1024,
}
for name, size in iconset.items():
    image = master if size == 1024 else master.resize((size, size), Image.Resampling.LANCZOS)
    image.save(iconset_dir / name, format="PNG", optimize=True)

svg = (icon_dir / "icon.svg").read_text(encoding="utf-8")
for required in ('id="obsidian"', 'id="lychee"', 'id="stream"'):
    if required not in svg:
        raise SystemExit(f"SVG source lost expected brand gradient: {required}")
print(f"generated {len(tauri_pngs)} Tauri PNGs + {len(iconset)} iconset PNGs")
PY

iconutil -c icns "$ICONSET" -o "$ICON_DIR/icon.icns"
[[ -s "$ICON_DIR/icon.icns" ]] || fail "iconutil did not produce icon.icns"
file "$ICON_DIR/icon.icns" | grep -q 'Mac OS X icon' || fail "icon.icns is not a valid icns file"

echo "== icon set regenerated in $ICON_DIR"
ls -lh "$ICON_DIR" | sed 's/^/  /'

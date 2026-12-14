#!/usr/bin/env bash
# Build the firmware: fetch airplay-esp32 at the pinned commit, apply the USB
# host patch, compile it with PlatformIO and write the images to dist/.
#
#   scripts/build.sh
#
# Needs git, Python 3 and PlatformIO (pip install platformio esptool).
set -euo pipefail

UPSTREAM_URL="https://github.com/rbouteiller/airplay-esp32"
UPSTREAM_COMMIT="35be6fcb58f7224a50b9f8500482fa8a2a989307"
ENV_NAME="esp32s3-usbh"

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SRC="$ROOT/build/airplay-esp32"
PATCH="$ROOT/patches/airplay-esp32-usb-host.patch"
DIST="$ROOT/dist"

for tool in git pio; do
  if ! command -v "$tool" >/dev/null 2>&1; then
    echo "error: '$tool' not found. Install Git, Python 3 and PlatformIO first (pip install platformio esptool)." >&2
    exit 1
  fi
done

# 1. Upstream source at the commit the patch was made against.
if [ ! -d "$SRC/.git" ]; then
  echo "==> Cloning $UPSTREAM_URL"
  git clone "$UPSTREAM_URL" "$SRC"
fi
cd "$SRC"
git fetch --quiet origin
git checkout --quiet --force "$UPSTREAM_COMMIT"
git clean --quiet -fd -e .pio -e managed_components
git submodule update --quiet --init --recursive

# 2. The patch.
echo "==> Applying $(basename "$PATCH")"
git apply "$PATCH"

# 3. Firmware and web interface (SPIFFS) images.
echo "==> Building firmware (environment $ENV_NAME); the first build takes several minutes"
# The generated configuration survives between builds and would hide any
# option the patch has added since; rebuild it from the defaults every time.
rm -f "sdkconfig.$ENV_NAME"
pio run -e "$ENV_NAME"
pio run -e "$ENV_NAME" -t buildfs

# 4. Images for flashing.
OUT="$SRC/.pio/build/$ENV_NAME"
mkdir -p "$DIST"
cp "$OUT/firmware.bin" "$DIST/bose-airplay-esp32s3-update.bin"
if command -v esptool >/dev/null 2>&1; then
  ESPTOOL=(esptool)
elif command -v esptool.py >/dev/null 2>&1; then
  ESPTOOL=(esptool.py)
elif python3 -c "import esptool" >/dev/null 2>&1; then
  ESPTOOL=(python3 -m esptool)
else
  echo "error: esptool not found (pip install esptool)" >&2
  exit 1
fi
"${ESPTOOL[@]}" --chip esp32s3 merge-bin -o "$DIST/bose-airplay-esp32s3-full.bin" \
  0x0 "$OUT/bootloader.bin" \
  0x8000 "$OUT/partitions.bin" \
  0x19000 "$OUT/ota_data_initial.bin" \
  0x20000 "$OUT/firmware.bin" \
  0x620000 "$OUT/spiffs.bin"

echo
echo "Done:"
echo "  dist/bose-airplay-esp32s3-full.bin    first install, over the cable (flash at 0x0)"
echo "  dist/bose-airplay-esp32s3-update.bin  updates, from the board's web page"

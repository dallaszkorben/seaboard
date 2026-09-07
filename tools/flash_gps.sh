#!/bin/bash
# Flash ESP8266 GPS Unit firmware via PlatformIO.
# 
# IMPORTANT: Disconnect GPS cables (D3/D4) before flashing!
# The GPIO0/GPIO2 pins conflict with bootloader during upload.
# Reconnect after flashing completes successfully.

FIRMWARE_DIR="$(dirname "$0")/../esp8266-gps"

# Check PlatformIO is installed
if ! command -v pio &>/dev/null; then
    echo "ERROR: PlatformIO (pio) is not installed on this machine."
    echo ""
    echo "Install with: pip install platformio"
    exit 1
fi

# Check ESP8266 toolchain is available
if [ ! -d "$HOME/.platformio/packages/toolchain-xtensa-lx106" ]; then
    echo "ERROR: ESP8266 toolchain is not installed."
    echo ""
    echo "The toolchain is downloaded automatically on first PlatformIO build."
    echo "Run once with internet connection:"
    echo ""
    echo "  cd ~/Projects/seeboard/esp8266-gps"
    echo "  pio run"
    exit 1
fi

# Warn about GPIO conflicts
echo "╔════════════════════════════════════════════════════════════╗"
echo "║  ESP8266 GPS Unit Flashing - PRE-FLIGHT CHECKLIST          ║"
echo "╚════════════════════════════════════════════════════════════╝"
echo ""
echo "⚠️  CRITICAL: Before proceeding, DISCONNECT GPS cables (D3/D4)"
echo ""
echo "GPIO0 and GPIO2 are used by the bootloader during upload."
echo "If GPS is connected, the upload will fail silently."
echo ""
read -p "Press Enter to continue (or Ctrl+C to cancel): " -t 30

# Check ESP8266 is connected via USB (auto-detect port)
USB_PORT=$(ls /dev/ttyUSB* 2>/dev/null | head -1)
if [ -z "$USB_PORT" ]; then
    echo "ERROR: No ESP8266 found. No /dev/ttyUSB* device detected."
    echo ""
    echo "Connect the ESP8266 D1 Mini via USB and try again."
    exit 1
fi
echo "✓ Found ESP8266 on: $USB_PORT"
echo ""

cd "$FIRMWARE_DIR" || { echo "Error: firmware directory not found"; exit 1; }

echo "Building firmware..."
pio run

if [ $? -ne 0 ]; then
    echo ""
    echo "ERROR: Build failed. Check error messages above."
    exit 1
fi

echo ""
echo "✓ Build successful. Uploading..."
pio run -t upload --upload-port "$USB_PORT"

if [ $? -eq 0 ]; then
    echo ""
    echo "╔════════════════════════════════════════════════════════════╗"
    echo "║  ✓ FLASH SUCCESSFUL                                        ║"
    echo "╚════════════════════════════════════════════════════════════╝"
    echo ""
    echo "Next steps:"
    echo "  1. Wait for device to reboot (watch for OLED display update)"
    echo "  2. RECONNECT GPS cables to D3 (RX) and D4 (TX)"
    echo "  3. Monitor serial output:"
    echo ""
    echo "    pio device monitor --baud 115200"
    echo ""
else
    echo ""
    echo "ERROR: Upload failed. Check:"
    echo "  - USB cable is connected"
    echo "  - No other application is using the serial port"
    echo "  - Try a different USB port"
    echo ""
    exit 1
fi

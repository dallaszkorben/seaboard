#!/bin/bash

# test_map.sh - Launch test map viewer
# 
# Runs the PyQt5 map viewer or headless renderer depending on display availability

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# Check if running on Raspberry Pi
if [ -f /proc/device-tree/model ]; then
    DEVICE=$(cat /proc/device-tree/model)
    echo "[INFO] Running on: $DEVICE"
else
    DEVICE="Unknown"
fi

# Function to run PyQt5 viewer (desktop/with display)
run_pyqt5() {
    echo "[VIEWER] Starting PyQt5 interactive map viewer..."
    echo "[VIEWER] Controls:"
    echo "  - Pan: Click and drag mouse"
    echo "  - Zoom: Scroll wheel or +/- keys"
    echo "  - Recenter: 'R' key or Recenter button"
    echo "[VIEWER] ─────────────────────────────────────────────"
    python3 test_map.py
}

# Function to run headless renderer (no display needed)
run_headless() {
    echo "[HEADLESS] Running headless map renderer..."
    echo "[HEADLESS] Generating test images at zoom levels 10, 12, 14..."
    echo "[HEADLESS] ─────────────────────────────────────────────"
    python3 test_map_headless.py
    
    echo ""
    echo "[HEADLESS] Test complete!"
    echo "[HEADLESS] Output images:"
    ls -lh test_map_z*.png 2>/dev/null || echo "[HEADLESS] (No images generated)"
}

# Check for display
if [ -n "$DISPLAY" ]; then
    echo "[INFO] Display detected: $DISPLAY"
    run_pyqt5
else
    echo "[INFO] No display available, using headless mode"
    echo "[INFO] To run interactive mode, set DISPLAY variable"
    echo "[INFO] Example: DISPLAY=:0 bash test_map.sh"
    echo ""
    run_headless
fi

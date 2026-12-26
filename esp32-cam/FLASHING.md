# ESP32-CAM Flashing

## Setup (One Time)

If you get `AttributeError: 'PlatformioCLI' object has no attribute 'resultcallback'`, you need to set up PlatformIO in a virtual environment:

```bash
# Create venv
python3 -m venv ~/platformio_venv

# Install PlatformIO
source ~/platformio_venv/bin/activate
pip install platformio

# Optional: make it permanent in ~/.bashrc
echo 'alias pio="source ~/platformio_venv/bin/activate && pio"' >> ~/.bashrc
source ~/.bashrc
```

## Quick Flash

```bash
source ~/platformio_venv/bin/activate
~/Projects/seaboard/tools/flash_cam.sh
```

## Manual Flash

```bash
source ~/platformio_venv/bin/activate
cd ~/Projects/seaboard/esp32-cam
pio run -t upload
```

## Monitor Serial

```bash
source ~/platformio_venv/bin/activate
pio device monitor --baud 115200
```

## Build Only (No Upload)

```bash
source ~/platformio_venv/bin/activate
cd ~/Projects/seaboard/esp32-cam
pio run
```

## Specific USB Port

```bash
source ~/platformio_venv/bin/activate
cd ~/Projects/seaboard/esp32-cam
pio run -t upload --upload-port /dev/ttyUSB0
```

## List USB Ports

```bash
ls /dev/ttyUSB*
```

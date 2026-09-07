# ESP32-CAM Flashing

## Quick Flash

```bash
~/Projects/seeboard/tools/flash_cam.sh
```

## Manual Flash

```bash
cd ~/Projects/seeboard/esp32-cam
pio run -t upload
```

## Monitor Serial

```bash
pio device monitor --baud 115200
```

## Build Only (No Upload)

```bash
cd ~/Projects/seeboard/esp32-cam
pio run
```

## Specific USB Port

```bash
cd ~/Projects/seeboard/esp32-cam
pio run -t upload --upload-port /dev/ttyUSB0
```

## List USB Ports

```bash
ls /dev/ttyUSB*
```

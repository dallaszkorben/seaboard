# ESP8266-GPS Flashing

## Quick Flash

```bash
~/Projects/seeboard/tools/flash_gps.sh
```

**IMPORTANT:** Disconnect GPS cables (D3/D4) before flashing!

## Manual Flash

```bash
cd ~/Projects/seeboard/esp8266-gps
pio run -t upload
```

**IMPORTANT:** Disconnect GPS cables (D3/D4) before running this!

## Monitor Serial

```bash
pio device monitor --baud 115200
```

## Build Only (No Upload)

```bash
cd ~/Projects/seeboard/esp8266-gps
pio run
```

## Specific USB Port

```bash
cd ~/Projects/seeboard/esp8266-gps
pio run -t upload --upload-port /dev/ttyUSB0
```

## List USB Ports

```bash
ls /dev/ttyUSB*
```

## After Flashing

Reconnect GPS cables to D3 (RX) and D4 (TX).

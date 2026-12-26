#!/bin/bash
# Start seaBoard: activate hotspot, then launch the app

# export DISPLAY=:0

# Activate GREEN-BEAN WiFi AP
sudo nmcli connection up Hotspot

# Activate virtual environment and run
source ~/Projects/seaboard/venv/bin/activate
cd ~/Projects/seaboard
python app/seaboard_tkinter.py

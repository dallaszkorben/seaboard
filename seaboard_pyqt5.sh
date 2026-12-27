#!/bin/bash
# seaBoard PyQt5 - GUI Application Launcher

#SEABOARD_DIR="/home/pi/Projects/seaboard"
#cd "$SEABOARD_DIR" || exit 1

# Activate virtual environment if it exists
if [ -f venv/bin/activate ]; then
    source venv/bin/activate
fi

# Set up environment
export PYTHONPATH=/usr/lib/python3/dist-packages:/usr/lib/python3.11/dist-packages:
export PYTHONUNBUFFERED=1
export DISPLAY=${DISPLAY:-:0}
export QT_QPA_PLATFORM_PLUGIN_PATH=/usr/lib/python3/dist-packages/PyQt5/plugins/platforms

# Run the application (logs go to ~/.seaboard/seaboard.log)
exec python3 app/seaboard_pyqt5.py 2>&1

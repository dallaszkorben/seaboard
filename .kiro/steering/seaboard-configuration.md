# Seaboard Application Configuration

## Deployment

### Raspberry Pi
- **IP Address**: `192.168.0.210`
- **User**: `pi`
- **Path**: `/home/pi/Projects/seaboard`
- **SSH**: `ssh pi@192.168.0.210`

### Launch Script Configuration
- **File**: `seaboard_pyqt5.sh`
- **Desktop Mode**: Lines for SEABOARD_DIR and cd must be COMMENTED OUT
  ```bash
  # SEABOARD_DIR="/home/pi/Projects/seaboard"
  # cd "$SEABOARD_DIR" || exit 1
  ```
- **Before Commit/Push**: UNCOMMENT these 2 lines (for RPi compatibility)
- **After Commit/Push**: COMMENT them back out (for desktop use)
- **Purpose**: RPi needs explicit directory path, desktop app runs from project root
- **Workflow on commit request**:
  1. Uncomment the 2 lines in seaboard_pyqt5.sh
  2. Run git commit/push/pull-RP
  3. After process completes, comment the 2 lines back out

## Logging

### Log File Location
- **Path**: `/home/akoel/.seaboard/seaboard.log`
- **Purpose**: Persistent log file for debugging and event history
- **Created by**: `logger_config.py` via `setup_logging()`
- **Encoding**: UTF-8
- **Rotation**: Max 1 MB per file, keeps 5 backup files
- **Log Level**: DEBUG (all events logged)

### Log Directory
- **Path**: `/home/akoel/.seaboard/`
- **Created**: Automatically by application if it doesn't exist
- **Purpose**: Centralized location for all Seaboard logs and configuration

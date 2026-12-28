# Seaboard Application Configuration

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


"""
Logger Configuration - Centralized logging setup for Seaboard application.

PURPOSE:
--------
Configure Python's standard logging module for the entire application.
Provides unified logging across all modules with consistent formatting,
file rotation, and console output.

CONFIGURATION:
--------------
- Level: DEBUG (logs everything from DEBUG up to CRITICAL)
- File: seaboard.log (in application root)
- Encoding: UTF-8 (supports international characters)
- Format: Timestamp | Logger Name | Level | Message
- Rotation: Max 1MB per file, keeps 5 backup files
"""

import logging
import logging.handlers
from pathlib import Path

# ============================================================================
# LOGGING CONFIGURATION CONSTANTS
# ============================================================================

# PURPOSE: Minimum logging level to capture
# WHY: DEBUG captures all details for troubleshooting
# VALUE: logging.DEBUG = 10 (lowest level, most verbose)
# WHEN: Set at application startup
# SERVES: Controls what gets logged (DEBUG, INFO, WARNING, ERROR, CRITICAL)
LOG_LEVEL = logging.DEBUG
LOG_LEVEL = logging.INFO

# PURPOSE: Log file location
# WHY: Persistent record of application events in user's home directory
# VALUE: ~/.seaboard/seaboard.log (centralized Seaboard logs)
# WHEN: Created/updated when application runs
# SERVES: Post-mortem debugging and event history
_seaboard_dir = Path.home() / '.seaboard'
_seaboard_dir.mkdir(exist_ok=True)
LOG_FILE = str(_seaboard_dir / 'seaboard.log')

# PURPOSE: Character encoding for log file
# WHY: UTF-8 supports international characters (Malmö, Øresund, etc.)
# VALUE: 'utf-8'
# WHEN: Applied when writing to log file
# SERVES: Proper handling of non-ASCII text in logs
LOG_ENCODING = 'utf-8'

# PURPOSE: Maximum log file size before rotation
# WHY: Prevents log file from growing unbounded
# VALUE: 1 MB (1048576 bytes)
# WHEN: Checked when each log entry is written
# SERVES: Automatic log file rotation
LOG_MAX_BYTES = 1048576  # 1 MB

# PURPOSE: Number of backup log files to keep
# WHY: Maintains history without consuming unlimited disk space
# VALUE: 5 backup files (seaboard.log.1, .2, .3, .4, .5)
# WHEN: Applied during log rotation
# SERVES: Rolling log history
LOG_BACKUP_COUNT = 5

# PURPOSE: Log message format
# WHY: Provides context (timestamp, source, level) for each message
# VALUE: ISO format timestamp | module name | level | message
# WHEN: Applied to every log entry
# SERVES: Readable, parseable log output
LOG_FORMAT = '%(asctime)s | %(name)s | %(levelname)-8s | %(message)s'

# PURPOSE: Date/time format in log messages
# WHY: ISO 8601 format is standard and sortable
# VALUE: YYYY-MM-DD HH:MM:SS.mmm
# WHEN: Applied to every log entry's timestamp
# SERVES: Consistent, readable timestamps
LOG_DATE_FORMAT = '%Y-%m-%d %H:%M:%S'


def setup_logging():
    """Setup centralized logging for entire application.

    PURPOSE: Configure logging before application starts
    WHY: Ensures all modules use consistent logging configuration
    WHEN: Called once from seaboard_pyqt5.py at startup
    SERVES: Unified logging across all application modules

    Configuration:
      - Console output: INFO level and above
      - File output: DEBUG level and above with rotation
      - Encoding: UTF-8 for international characters
      - Format: Timestamp | Logger | Level | Message
    """
    # Create formatter
    formatter = logging.Formatter(LOG_FORMAT, datefmt=LOG_DATE_FORMAT)

    # Create root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(LOG_LEVEL)

    # Remove existing handlers (if any)
    for handler in root_logger.handlers[:]:
        root_logger.removeHandler(handler)

    # ════════════════════════════════════════════════════════════════════
    # CONSOLE HANDLER - Display WARNING and above on terminal
    # ════════════════════════════════════════════════════════════════════
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.WARNING)  # Only show WARNING+ on console
    console_handler.setFormatter(formatter)
    root_logger.addHandler(console_handler)

    # ════════════════════════════════════════════════════════════════════
    # FILE HANDLER - Write DEBUG and above to file with rotation
    # ════════════════════════════════════════════════════════════════════
    file_handler = logging.handlers.RotatingFileHandler(
        filename=LOG_FILE,
        maxBytes=LOG_MAX_BYTES,
        backupCount=LOG_BACKUP_COUNT,
        encoding=LOG_ENCODING
    )
    file_handler.setLevel(LOG_LEVEL)  # Write everything to file
    file_handler.setFormatter(formatter)
    root_logger.addHandler(file_handler)

    # Suppress verbose debug logs from external libraries
    logging.getLogger("PIL").setLevel(logging.INFO)
    logging.getLogger("PIL.PngImagePlugin").setLevel(logging.INFO)

    # Suppress verbose debug logs from external libraries
    logging.getLogger("urllib3").setLevel(logging.INFO)
    logging.getLogger("urllib3.connectionpool").setLevel(logging.INFO)

    # Log startup message
    root_logger = logging.getLogger(__name__)
    root_logger.info("=" * 80)
    root_logger.info("SEABOARD APPLICATION STARTED")
    root_logger.info(f"Log file: {LOG_FILE}")
    root_logger.info(f"Log level: {logging.getLevelName(LOG_LEVEL)}")
    root_logger.info(f"Encoding: {LOG_ENCODING}")
    root_logger.info("=" * 80)


def get_logger(name):
    """Get a logger for a specific module.

    PURPOSE: Create named logger for a module
    WHY: Allows filtering logs by source module
    WHEN: Called from each module that needs logging
    SERVES: Identifies which module generated each log message

    Args:
        name: Module name (typically __name__)

    Returns:
        logging.Logger instance configured with centralized settings
    """
    return logging.getLogger(name)

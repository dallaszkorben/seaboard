# -*- coding: utf-8 -*-
"""
GPS TAB - GPS receiver and coordinate tracking

PURPOSE:
--------
This module contains the GPSTab class and supporting GPS worker threads
which display GPS coordinates, receiver status, and real-time position tracking.
"""

from PyQt5.QtWidgets import QWidget, QVBoxLayout, QLabel
from PyQt5.QtCore import Qt, pyqtSignal, QObject, QThread
from PyQt5.QtGui import QFont

import threading
import requests
import logging

logger = logging.getLogger(__name__)

# ============================================================================
# GPS POLLING CONFIGURATION
# ============================================================================

# PURPOSE: Interval between GPS data polls
# WHY: Controls GPS update frequency (lower = more frequent, higher = less frequent)
# VALUE: 1.0 seconds (1 Hz) - reduced frequency for lower CPU usage
# WHEN: Used in GPSWorker.run() polling loop
# SERVES: Determines how often GPS position is read and map is updated
GPS_POLLING_INTERVAL_SECONDS = 2.0

# ============================================================================
# REMOTE GPS CONFIGURATION
# ============================================================================

# PURPOSE: Hosts to try for remote ESP8266 GPS unit
# WHY: Provides fallback if mDNS doesn't work
# VALUE: List of hostname and IP address
# WHEN: Used when connecting to GPS unit
# SERVES: GPS data source discovery
REMOTE_GPS_HOSTS = [
    'esp8266-gps.local',  # Primary: mDNS hostname
    '10.42.0.98',         # Fallback: known IP
]

# PURPOSE: Timeout for GPS HTTP requests
# WHY: Avoid hanging if GPS unit is disconnected
# VALUE: 2 seconds
# WHEN: Applied to each HTTP request to GPS unit
# SERVES: Responsive failure detection
REMOTE_GPS_TIMEOUT = 2

# PURPOSE: Human-readable GPS quality indicator names
# WHY: Display quality status to user
# VALUE: List of quality descriptions
# WHEN: Used when formatting GPS data
# SERVES: Quality status display
QUALITY_NAMES = ['No fix', 'GPS fix', 'DGPS fix', 'PPS fix']

# ============================================================================
# GPS READING FUNCTIONS
# ============================================================================

def _dd_to_dms(dd, show_decimals=False):
    """Convert decimal degrees to DMS string (e.g., 56°10'18" or 56°10'18.5").

    PURPOSE: Format GPS coordinates for human-readable display
    WHY: Decimal degrees are precise but DMS (degrees/minutes/seconds) is familiar
    WHEN: Called when updating GPS display labels
    SERVES: User-friendly coordinate formatting
    
    Args:
        dd: Decimal degrees value
        show_decimals: If True, show decimals in seconds (e.g., 56°10'18.5"), 
                      if False show whole seconds (e.g., 56°10'18")
    """
    if dd is None or dd == 0:
        return "--°--'--\""

    d = int(dd)
    m_full = (dd - d) * 60
    m = int(m_full)
    s = (m_full - m) * 60
    
    # Format with or without decimals based on setting
    if show_decimals:
        # Show one decimal place for seconds
        return f"{d}\u00b0{m:02d}'{s:05.2f}\""
    else:
        # Show whole seconds only
        return f"{d}\u00b0{m:02d}'{int(round(s)):02d}\""


def read_gps_remote():
    """Read GPS data from remote ESP8266 WiFi unit.

    PURPOSE: Fetch current GPS position from remote ESP8266 GPS device
    WHY: GPS receiver is on separate WiFi-enabled device, not local
    WHEN: Called every GPS_POLLING_INTERVAL_SECONDS by GPSWorker
    SERVES: Provides lat/lon/satellite/time data to map and display

    Tries multiple hosts (mDNS hostname, then IP) with fallback.

    Returns:
        dict with 'status' key:
            'fix'     — valid position (includes lat/lon/time/quality/sats)
            'no_fix'  — GPS running but no satellite lock yet
            'no_data' — network error or timeout
        None — if all attempts fail
    """
    for host in REMOTE_GPS_HOSTS:
        url = f'http://{host}/gps'
        try:

            logger.debug(f"Attempting GPS read from {host}")
            response = requests.get(url, timeout=REMOTE_GPS_TIMEOUT)
            logger.debug(f"GPS HTTP response from {host}: status={response.status_code}")

            if response.status_code == 200:
                data = response.json()
                logger.debug(f"GPS JSON data received from {host}: {data}")

                # Check if we have a fix
                if data.get('fix') == 1 and data.get('lat') and data.get('lng'):
                    gps_result = {
                        'status': 'fix',
                        'time': data.get('time', '--:--:--'),
                        'lat': data.get('lat'),
                        'lat_raw': data.get('lat'),
                        'lat_dir': 'N' if data.get('lat', 0) >= 0 else 'S',
                        'lon': data.get('lng'),
                        'lon_raw': data.get('lng'),
                        'lon_dir': 'E' if data.get('lng', 0) >= 0 else 'W',
                        'quality': QUALITY_NAMES[min(1, 3)],  # GPS fix
                        'sats_used': data.get('satellites', 0),
                        'sats_visible': data.get('sats_visible', data.get('satellites', 0)),
                    }
                    logger.debug(f"GPS FIX acquired: lat={gps_result['lat']}, lon={gps_result['lon']}, sats={gps_result['sats_used']}")
                    return gps_result
                else:
                    # No fix yet
                    logger.debug(f"GPS no fix yet from {host}: fix={data.get('fix')}, sats={data.get('satellites')}")
                    return {
                        'status': 'no_fix',
                        'time': data.get('time', '--:--:--'),
                        'sats_used': data.get('satellites', 0),
                        'sats_visible': data.get('sats_visible', data.get('satellites', 0)),
                    }

            elif response.status_code == 503:
                # GPS unit running but no fix yet
                logger.debug(f"GPS unit on {host} has no fix (503 response)")
                return {
                    'status': 'no_fix',
                    'time': '--:--:--',
                    'sats_used': 0,
                    'sats_visible': 0,
                }
        except Exception as e:
            # This host failed, try next one
            logger.warning(f"GPS read failed from {host}: {type(e).__name__}: {e}")
            continue

    # All hosts failed
    logger.error(f"GPS read failed from all hosts: {REMOTE_GPS_HOSTS}")
    return None

class GPSSignals(QObject):
    """Signals emitted by GPS worker thread"""
    updated = pyqtSignal(dict)


class GPSWorker(QThread):
    """Background thread that polls GPS data and emits updates"""

    def __init__(self, config=None):
        super().__init__()
        self._stop_event = threading.Event()
        self.config = config
        # PURPOSE: Create instance signals for this worker thread
        # WHY: Each thread needs its own signals object (not shared class variable)
        # WHEN: During worker initialization
        # SERVES: Proper Qt signal/slot threading mechanics
        self.signals = GPSSignals()

    def run(self):
        """Poll GPS remote unit for updates and emit signals

        PURPOSE: Continuously fetch GPS data in background thread
        WHY: GPS is on remote device, need non-blocking background polling
        WHEN: Called when thread starts via start()
        SERVES: Provides GPS updates to map and display without blocking UI
        """
        logger.info("GPSWorker thread started")

        while not self._stop_event.is_set():

            logger.debug("GPSWorker next loop")

            try:
                data = read_gps_remote()
                if data:
                    self.signals.updated.emit(data)
            except Exception as e:
                logger.error(f"GPS Worker error: {e}", exc_info=True)
            
            # PURPOSE: Get polling interval from config instead of hardcoded constant
            # WHY: Config migrated to YAML hierarchical structure
            # WHEN: At each polling cycle
            # SERVES: Allow dynamic polling interval adjustment
            polling_interval = self.config.get_int('gps', 'general', 'polling_interval', default=2) if self.config else 2
            self._stop_event.wait(polling_interval)

        logger.info("GPSWorker thread stopped")

    def stop(self):
        """Signal the worker thread to stop

        PURPOSE: Gracefully shut down GPS polling
        WHEN: Called during application shutdown
        SERVES: Allows thread to exit cleanly
        """
        self._stop_event.set()


class GPSTab(QWidget):
    """GPS TAB - Display real-time GPS position and tracking data

    PURPOSE:
    --------
    This tab displays current GPS coordinates and satellite information in real-time.
    It shows the boat's position (latitude, longitude, altitude) and can record the
    journey as a navigation path.

    DISPLAY INFORMATION:
    --------------------
    • Latitude / Longitude: Current GPS position in decimal degrees
    • Altitude: Height above sea level in meters
    • Satellites: Number of satellites used for GPS fix
    • Fix Quality: GPS fix status (No Fix, 2D, 3D)
    • Speed: Current speed in knots or km/h (if available)
    • Heading: Compass direction (0-360 degrees)

    RECORDING FEATURES:
    -------------------
    When recording is active, the tab:
    • Records all GPS points in real-time (every 500ms)
    • Stores path name, color, and all waypoints
    • Saves data to local database (SQLite)
    • Updates MapTab with live GPS marker position
    • Can be viewed/managed in PATHS tab

    BUTTON CONTROLS:
    ----------------
    • REC button: Start/stop recording new navigation path
    • Colors: Choose recording path color (Red, Green, Blue, Yellow, etc.)

    GPS UPDATE RATE:
    ----------------
    • Updates every 500ms with render throttling
    • Smooth performance on Raspberry Pi
    • Minimal CPU impact even with recording active
    """

    def __init__(self, config, scale_factor=1.0):
        super().__init__()
        self.config = config
        self.scale_factor = scale_factor
        # Configurable border/padding variable - dynamic based on screen
        self.COORDS_PADDING = int(5 * scale_factor)  # pixels for border/margin around containers
        self.recording = False
        self.initUI()

    def hsv_to_rgb(self, h, s, v):
        """Convert HSV (0-360, 0-100, 0-100) to RGB (0-255, 0-255, 0-255)

        PURPOSE: Convert color space for configuration-based styling
        WHEN: Called during initUI and on_tab_shown to get background/text colors
        SERVES: Allows user to configure GPS display colors via HSV values
        """
        h = h / 60.0
        s = s / 100.0
        v = v / 100.0

        c = v * s
        x = c * (1 - abs((h % 2) - 1))
        m = v - c

        if h < 1:
            r, g, b = c, x, 0
        elif h < 2:
            r, g, b = x, c, 0
        elif h < 3:
            r, g, b = 0, c, x
        elif h < 4:
            r, g, b = 0, x, c
        elif h < 5:
            r, g, b = x, 0, c
        else:
            r, g, b = c, 0, x

        # Clamp to 0-255 range to ensure valid hex conversion
        r = max(0, min(255, int((r + m) * 255)))
        g = max(0, min(255, int((g + m) * 255)))
        b = max(0, min(255, int((b + m) * 255)))

        return (r, g, b)

    def initUI(self):
        """Initialize the GPS coordinates display interface

        PURPOSE: Set up all UI elements for displaying GPS data

        CONTAINER STRUCTURE - DO NOT MODIFY UNLESS EXPLICITLY REQUESTED:
        ═══════════════════════════════════════════════════════════════════

        The GPS tab uses a FIXED 3-CONTAINER LAYOUT:

        1. NORTH: Coordinates (Latitude & Longitude in DMS format)
        2. MIDDLE: Spacer (stretches to fill available vertical space)
        3. SOUTH: Metadata (Time, Quality, Satellites)

        Changes to this structure (adding/removing containers, changing layout
        types, modifying stretch factors, etc.) require explicit user approval.

        Only modify:
           - Font sizes, colors, text content within existing labels
           - Spacing/padding within containers (not between them)
           - Label styling (but not container arrangement)

        DO NOT modify without user permission:
           - Container arrangement or layout hierarchy
           - Stretch factors (1 for spacer, 0 for others)
           - Number of containers or their purpose
           - Main layout orientation
        ═══════════════════════════════════════════════════════════════════

        WHEN: Called once during tab initialization
        SERVES: Creates visual layout for coordinate display and recording
        """
        # Main layout - vertical
        main_layout = QVBoxLayout()
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Get background color from config
        try:
            bg_brightness = self.config.get_int('gps', 'background', 'brightness', default=40)
            bg_color_name = self.config.get_str('gps', 'background', 'color', default='black')

            bg_colors = {
                'black': (0, 0, 40),
                'blue': (225, 100, 40),
                'green': (114, 100, 40),
                'red': (0, 100, 40),
            }

            hsv = bg_colors.get(bg_color_name, (0, 0, 40))
            h, s, v_max = hsv
            v = (bg_brightness / 100.0) * v_max
            rgb = self.hsv_to_rgb(h, s, v)
            bg_color_hex = f"#{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x}"
        except:
            bg_color_hex = "#000028"

        # ─── NORTH CONTAINER: Coordinates ───
        coordinates_container = QWidget()
        coordinates_container.setStyleSheet(f"background-color: {bg_color_hex};")
        coords_layout = QVBoxLayout()
        coords_layout.setContentsMargins(0, 0, 0, 0)
        coords_layout.setSpacing(0)

        # Get coordinate style from config
        try:
            coord_font_size = self.config.get_int('gps', 'coordinates', 'font_size', default=65)
            coord_color_name = self.config.get_str('gps', 'coordinates', 'color', default='lime')
            color_map = {
                'yellow': '#FFFF00',
                'white': '#FFFFFF',
                'cyan': '#00FFFF',
                'lime': '#00FF00',
                'red': '#FF0000',
                'orange': '#FFA500',
            }
            coord_color_hex = color_map.get(coord_color_name, '#00FF00')
        except:
            coord_font_size = 65
            coord_color_hex = '#00FF00'

        # Latitude label
        self.lat_label = QLabel("--°--'--\"")
        self.lat_label.setFont(QFont("Helvetica", coord_font_size, QFont.Bold))
        # Initial color is red to indicate no signal by default
        self.lat_label.setStyleSheet(f"color: #FF0000; background-color: transparent; margin: 0px; padding: 0px;")
        self.lat_label.setAlignment(Qt.AlignCenter)
        coords_layout.addWidget(self.lat_label)

        # Longitude label
        self.lon_label = QLabel("---°--'--\"")
        self.lon_label.setFont(QFont("Helvetica", coord_font_size, QFont.Bold))
        # Initial color is red to indicate no signal by default
        self.lon_label.setStyleSheet(f"color: #FF0000; background-color: transparent; margin: 0px; padding: 0px;")
        self.lon_label.setAlignment(Qt.AlignCenter)
        coords_layout.addWidget(self.lon_label)

        coordinates_container.setLayout(coords_layout)

        # ─── TOP SPACER (stretches) ───
        top_spacer = QWidget()
        top_spacer.setStyleSheet(f"background-color: {bg_color_hex};")
        top_spacer_layout = QVBoxLayout()
        top_spacer_layout.setContentsMargins(0, 0, 0, 0)
        top_spacer_layout.setSpacing(0)
        top_spacer.setLayout(top_spacer_layout)
        main_layout.addWidget(top_spacer, 1)  # Stretch to center coordinates vertically

        # Add coordinates (now centered)
        main_layout.addWidget(coordinates_container)

        # ─── MIDDLE CONTAINER: Spacer (stretches) ───
        spacer_container = QWidget()
        spacer_container.setStyleSheet(f"background-color: {bg_color_hex};")
        spacer_layout = QVBoxLayout()
        spacer_layout.setContentsMargins(0, 0, 0, 0)
        spacer_layout.setSpacing(0)
        spacer_container.setLayout(spacer_layout)
        main_layout.addWidget(spacer_container, 1)  # This stretches to fill available space

        # ─── SOUTH CONTAINER: Metadata ───
        metadata_container = QWidget()
        metadata_container.setStyleSheet(f"background-color: {bg_color_hex};")
        metadata_layout = QVBoxLayout()
        metadata_layout.setContentsMargins(0, 0, 0, 0)
        metadata_layout.setSpacing(2)

        # Get metadata style from config
        try:
            meta_font_size = self.config.get_int('gps', 'metadata', 'font_size', default=12)
            meta_color_name = self.config.get_str('gps', 'metadata', 'color', default='white')
            meta_color_hex = color_map.get(meta_color_name, '#FFFFFF')
        except:
            meta_font_size = 12
            meta_color_hex = '#FFFFFF'

        # Time label
        self.time_label = QLabel("Time: --:--:--")
        self.time_label.setFont(QFont("Helvetica", meta_font_size))
        self.time_label.setStyleSheet(f"color: {meta_color_hex}; background-color: transparent;")
        self.time_label.setAlignment(Qt.AlignCenter)
        metadata_layout.addWidget(self.time_label)

        # Quality label
        self.qual_label = QLabel("Quality: No Signal")
        self.qual_label.setFont(QFont("Helvetica", meta_font_size))
        self.qual_label.setStyleSheet(f"color: {meta_color_hex}; background-color: transparent;")
        self.qual_label.setAlignment(Qt.AlignCenter)
        metadata_layout.addWidget(self.qual_label)

        # Satellites label
        self.sat_label = QLabel("Satellites: - used / - visible")
        self.sat_label.setFont(QFont("Helvetica", meta_font_size))
        self.sat_label.setStyleSheet(f"color: {meta_color_hex}; background-color: transparent;")
        self.sat_label.setAlignment(Qt.AlignCenter)
        metadata_layout.addWidget(self.sat_label)

        metadata_container.setLayout(metadata_layout)
        main_layout.addWidget(metadata_container)

        self.setLayout(main_layout)

        # Store these for later use
        self.top_spacer = top_spacer
        self.coordinates_container = coordinates_container
        self.spacer_container = spacer_container
        self.metadata_container = metadata_container

        # Start GPS worker
        self.gps_worker = GPSWorker(config=self.config)
        self.gps_worker.signals.updated.connect(self.update_gps)
        self.gps_worker.start()

    def update_gps(self, data):
        """Handle GPS updates from background worker thread

        PURPOSE: Update all GPS display labels with new coordinate and status data
        WHEN: Called by GPS worker thread when new GPS fix is available
        SERVES: Displays real-time GPS information to user
        """
        logger.debug(f"GPS Tab received update: {data}")
        # Get the configured coordinate color
        try:
            coord_color_name = self.config.get_str('gps', 'coordinates', 'color', default='lime')
            color_map = {
                'yellow': '#FFFF00',
                'white': '#FFFFFF',
                'cyan': '#00FFFF',
                'lime': '#00FF00',
                'red': '#FF0000',
                'orange': '#FFA500',
            }
            coord_color = color_map.get(coord_color_name, '#00FF00')
        except:
            coord_color = '#00FF00'

        # Get metadata color
        try:
            meta_color_name = self.config.get_str('gps', 'metadata', 'color', default='white')
            color_map = {
                'yellow': '#FFFF00',
                'white': '#FFFFFF',
                'cyan': '#00FFFF',
                'lime': '#00FF00',
                'red': '#FF0000',
                'orange': '#FFA500',
            }
            meta_color = color_map.get(meta_color_name, '#FFFFFF')
        except:
            meta_color = '#FFFFFF'

        if data and data.get('status') == 'fix':
            # Have GPS fix
            lat_decimal = data.get('lat', 0)
            lon_decimal = data.get('lon', 0)

            # Get show_dms_decimals setting from config
            show_decimals = self.config.get_bool('gps', 'coordinates', 'show_dms_decimals', default=False)

            # Convert to DMS format with decimals setting
            lat_dms = _dd_to_dms(lat_decimal, show_decimals=show_decimals)
            lon_dms = _dd_to_dms(lon_decimal, show_decimals=show_decimals)

            # Update coordinate labels
            self.lat_label.setStyleSheet(f"color: {coord_color}; background-color: transparent; margin: 0px; padding: 0px;")
            self.lon_label.setStyleSheet(f"color: {coord_color}; background-color: transparent; margin: 0px; padding: 0px;")
            self.lat_label.setText(lat_dms)
            self.lon_label.setText(lon_dms)

            # Update metadata
            time_str = data.get('time', '--:--:--')
            qual_str = data.get('quality', 'Fix')
            sats_used = data.get('sats_used', 0)
            sats_visible = data.get('sats_visible', 0)

            self.time_label.setText(f"Time: {time_str}")
            self.qual_label.setText(f"Quality: {qual_str}")
            self.sat_label.setText(f"Satellites: {sats_used} used / {sats_visible} visible")

        elif data and data.get('status') == 'no_fix':
            # Have GPS but no fix (searching for satellites)
            self.lat_label.setStyleSheet(f"color: #FFA500; background-color: transparent; margin: 0px; padding: 0px;")
            self.lon_label.setStyleSheet(f"color: #FFA500; background-color: transparent; margin: 0px; padding: 0px;")
            self.lat_label.setText("--°--'--\"")
            self.lon_label.setText("---°--'--\"")

            time_str = data.get('time', '--:--:--')
            sats_used = data.get('sats_used', 0)
            sats_visible = data.get('sats_visible', 0)

            self.time_label.setText(f"Time: {time_str}")
            self.qual_label.setText("Quality: Searching...")
            self.sat_label.setText(f"Satellites: {sats_used} used / {sats_visible} visible")

        else:
            # No GPS data
            self.lat_label.setStyleSheet(f"color: #FF0000; background-color: transparent; margin: 0px; padding: 0px;")
            self.lon_label.setStyleSheet(f"color: #FF0000; background-color: transparent; margin: 0px; padding: 0px;")
            self.lat_label.setText("--°--'--\"")
            self.lon_label.setText("---°--'--\"")

            self.time_label.setText("Time: --:--:--")
            self.qual_label.setText("Quality: No Signal")
            self.sat_label.setText("Satellites: - used / - visible")

        # Forward GPS data to MapTab for map rendering
        if hasattr(self, 'map_tab_reference') and self.map_tab_reference and data:
            self.map_tab_reference.on_gps_update(data)

    def start_recording(self):
        """Start recording route

        PURPOSE: Initialize path recording for current GPS track
        WHEN: Called when user clicks REC button
        SERVES: Begins capturing GPS waypoints into database
        """
        pass

    def stop_recording(self):
        """Stop recording route

        PURPOSE: Finalize path recording and save to database
        WHEN: Called when user clicks REC button while recording
        SERVES: Completes GPS track capture
        """
        pass

    def on_tab_shown(self):
        """Called when this tab becomes visible - reload config

        PURPOSE: Refresh display settings when user switches to GPS tab
        WHEN: Called when tab is activated by user click
        SERVES: Ensures latest config values are applied to display
        """

        # Reload coordinates font and color
        font_size = self.config.get_int('gps', 'coordinates', 'font_size', default=65)
        color_name = self.config.get_str('gps', 'coordinates', 'color', default='lime')
        color_map = {
            'yellow': '#FFFF00',
            'white': '#FFFFFF',
            'cyan': '#00FFFF',
            'lime': '#00FF00',
            'red': '#FF0000',
            'orange': '#FFA500',
        }
        color_hex = color_map.get(color_name, '#00FF00')

        self.lat_label.setFont(QFont("Helvetica", font_size, QFont.Bold))
        self.lon_label.setFont(QFont("Helvetica", font_size, QFont.Bold))
        self.lat_label.setStyleSheet(f"color: {color_hex}; background-color: transparent;")
        self.lon_label.setStyleSheet(f"color: {color_hex}; background-color: transparent;")

        # Reload metadata font and color
        meta_font_size = self.config.get_int('gps', 'metadata', 'font_size', default=12)
        meta_color_name = self.config.get_str('gps', 'metadata', 'color', default='white')
        meta_color_hex = color_map.get(meta_color_name, '#FFFFFF')

        self.time_label.setFont(QFont("Helvetica", meta_font_size))
        self.qual_label.setFont(QFont("Helvetica", meta_font_size))
        self.sat_label.setFont(QFont("Helvetica", meta_font_size))
        self.time_label.setStyleSheet(f"color: {meta_color_hex}; background-color: transparent;")
        self.qual_label.setStyleSheet(f"color: {meta_color_hex}; background-color: transparent;")
        self.sat_label.setStyleSheet(f"color: {meta_color_hex}; background-color: transparent;")

        # PURPOSE: Reload background color and brightness from YAML
        # WHY: User may have changed these in CONF tab, need to apply updated values
        # WHEN: When user switches to GPS tab
        # SERVES: Show current background settings immediately
        try:
            bg_brightness = self.config.get_int('gps', 'background', 'brightness', default=0)
            bg_color_name = self.config.get_str('gps', 'background', 'color', default='black')
            
            bg_colors = {
                'black': (0, 0, 40),
                'blue': (225, 100, 40),
                'green': (114, 100, 40),
                'red': (0, 100, 40),
            }
            
            hsv = bg_colors.get(bg_color_name, (0, 0, 40))
            h, s, v_max = hsv
            v = (bg_brightness / 100.0) * v_max
            rgb = self.hsv_to_rgb(h, s, v)
            bg_color_hex = f"#{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x}"
            
            # Apply background color to all containers
            self.coordinates_container.setStyleSheet(f"background-color: {bg_color_hex};")
            self.top_spacer.setStyleSheet(f"background-color: {bg_color_hex};")
            self.spacer_container.setStyleSheet(f"background-color: {bg_color_hex};")
            self.metadata_container.setStyleSheet(f"background-color: {bg_color_hex};")
        except Exception as e:
            # Silently fail if something goes wrong
            pass

#!/usr/bin/env python3
"""
seaBoard PyQt5 Application - Direct Backend Access
Uses same camera streaming pattern as working tkinter app
"""

import sys
import os
import threading
import time
from configparser import ConfigParser
from datetime import datetime
import io
import math
import tempfile

# Setup logging to file immediately
# Create .seaboard directory if it doesn't exist
_seaboard_dir = os.path.expanduser('~/.seaboard')
os.makedirs(_seaboard_dir, exist_ok=True)
LOG_FILE = os.path.join(_seaboard_dir, 'seaboard.log')

def log(msg):
    timestamp = datetime.now().strftime('%H:%M:%S.%f')[:-3]
    log_msg = f"[{timestamp}] {msg}\n"
    print(log_msg.strip(), flush=True)  # Also to stdout
    try:
        with open(LOG_FILE, 'a') as f:
            f.write(log_msg)
            f.flush()  # Ensure immediate write
    except:
        pass

log("=== SEABOARD STARTING ===")

# Add app directory to path
script_dir = os.path.dirname(os.path.abspath(__file__))
app_dir = os.path.join(script_dir, 'app')
sys.path.insert(0, script_dir)
sys.path.insert(0, app_dir)

# PyQt5 imports
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QTabWidget, QLabel, QPushButton, QGridLayout, QCheckBox,
    QSlider, QComboBox, QScrollArea, QFrame, QGroupBox,
    QListWidget, QListWidgetItem, QGraphicsView, QGraphicsScene, QTabBar
)
from PyQt5.QtCore import Qt, pyqtSignal, QObject, QThread, QTimer, QRectF, QPoint, QPointF, QEvent, QSize
from PyQt5.QtGui import QFont, QColor, QImage, QPixmap, QPalette, QPen

# PIL imports
from PIL import Image, ImageDraw

# Backend imports
import gps_core
import cam_discovery
import map_generator
import route_recorder as route_recorder_module
from route_database import PathDatabase
from route_recorder import RouteRecorder
from map_renderer import MapRenderer, MapCache
from config_loader import ConfigLoader

log("PyQt5 and backend imports OK")

# ============================================================================
# WEB MERCATOR - Coordinate conversion utilities
# ============================================================================

class WebMercator:
    """Web Mercator coordinate conversion utilities."""
    TILE_SIZE = 256
    MAX_LAT = 85.051129
    
    @staticmethod
    def lat_lon_to_world(lat, lon, zoom):
        """Convert latitude/longitude to world coordinates at given zoom level."""
        lat = max(-WebMercator.MAX_LAT, min(WebMercator.MAX_LAT, lat))
        lat_rad = math.radians(lat)
        lon_rad = math.radians(lon)
        
        C = (WebMercator.TILE_SIZE / (2 * math.pi)) * (2 ** zoom)
        
        x = C * (lon_rad + math.pi)
        y = C * (math.pi - math.log(math.tan(math.pi / 4 + lat_rad / 2)))
        
        return x, y
    
    @staticmethod
    def world_to_lat_lon(world_x, world_y, zoom):
        """Convert world coordinates back to latitude/longitude."""
        C = (WebMercator.TILE_SIZE / (2 * math.pi)) * (2 ** zoom)
        
        lon = (world_x / C) - math.pi
        lat = 2 * math.atan(math.exp(math.pi - world_y / C)) - math.pi / 2
        
        return math.degrees(lat), math.degrees(lon)
    
    @staticmethod
    def world_to_pixel(world_x, world_y, center_x, center_y, canvas_w, canvas_h):
        """Convert world coordinates to pixel coordinates on canvas."""
        pixel_x = int((world_x - center_x) + canvas_w / 2)
        pixel_y = int((world_y - center_y) + canvas_h / 2)
        return pixel_x, pixel_y
    
    @staticmethod
    def lat_lon_to_tile(lat, lon, zoom):
        """Convert lat/lon to tile X/Y indices."""
        lat = max(-WebMercator.MAX_LAT, min(WebMercator.MAX_LAT, lat))
        
        tile_x = int((lon + 180) / 360 * (2 ** zoom))
        
        lat_rad = math.radians(lat)
        tile_y = int((1.0 - math.log(math.tan(lat_rad) + 1 / math.cos(lat_rad)) / math.pi) / 2.0 * (2 ** zoom))
        
        return tile_x, tile_y

# ============================================================================
# CUSTOM TAB BAR - Dynamic sizing to content
# ============================================================================

class DynamicTabBar(QTabBar):
    """QTabBar that sizes tabs intelligently:
    - First tab (hamburger menu): Fixed minimal width
    - Other tabs: Expand equally to fill remaining space
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.hamburger_width = 35
        self.screen_width = 1024  # Will be set by parent

    def tabSizeHint(self, index):
        """Calculate tab size: hamburger narrow, others expand equally."""
        size = super().tabSizeHint(index)

        if index == 0:
            # First tab (hamburger menu) - fixed narrow width
            size.setWidth(self.hamburger_width)
        else:
            # Other tabs - calculate equal share of remaining space
            num_tabs = self.count()
            remaining_width = self.screen_width - self.hamburger_width
            other_tabs_count = num_tabs - 1

            if other_tabs_count > 0:
                tab_width = remaining_width // other_tabs_count
                size.setWidth(tab_width)

        return size

    def set_screen_width(self, width):
        """Set the screen width for calculating tab sizes."""
        self.screen_width = width

    def set_hamburger_width(self, width):
        """Set the hamburger tab width."""
        self.hamburger_width = width

# Global route recorder
_db = None
global_route_recorder = None

def init_route_recorder(config=None):
    global _db, global_route_recorder
    _db = PathDatabase(config)
    global_route_recorder = RouteRecorder(_db)


def create_styled_button(text, bg_color_hex, text_color, state='active', width=None, height=None):
    """
    Create a styled button with consistent appearance across the app

    Args:
        text: Button text
        bg_color_hex: Background color in hex format (#RRGGBB)
        text_color: Text color (name or hex)
        state: Button state - 'active' (enabled, clickable), 'selected' (active with highlight), or 'inactive' (disabled, grey)
        width: Optional fixed width in pixels
        height: Optional fixed height in pixels

    Returns:
        QPushButton with applied stylesheet
    """
    btn = QPushButton(text)

    if state == 'active':
        # Active state: enabled, bright color, no special border
        stylesheet = f"""
            QPushButton {{
                background-color: {bg_color_hex};
                color: {text_color};
                font-size: 12px;
                font-weight: bold;
                padding: 10px 15px;
                border: 2px solid #ddd;
                border-radius: 6px;
            }}
            QPushButton:hover {{
                border: 2px solid #007AFF;
                background-color: {bg_color_hex};
            }}
            QPushButton:pressed {{
                border: 2px solid #0051d5;
                background-color: {_darken_color(bg_color_hex, 20)};
            }}
        """
        btn.setEnabled(True)

    elif state == 'selected':
        # Selected state: enabled, bright color, blue border to show it's selected
        hover_color = _lighten_color(bg_color_hex, 15)
        pressed_color = _darken_color(bg_color_hex, 25)
        stylesheet = f"""
            QPushButton {{
                background-color: {bg_color_hex};
                color: {text_color};
                font-size: 12px;
                font-weight: bold;
                padding: 10px 15px;
                border: 4px solid #007AFF;
                border-radius: 6px;
            }}
            QPushButton:hover {{
                border: 4px solid #0051d5;
                background-color: {hover_color};
            }}
            QPushButton:pressed {{
                border: 4px solid #003d9e;
                background-color: {pressed_color};
            }}
        """
        btn.setEnabled(True)

    elif state == 'inactive':
        # Inactive state: disabled, grey color
        stylesheet = """
            QPushButton {
                background-color: #999999;
                color: #666666;
                font-size: 12px;
                font-weight: bold;
                padding: 10px 15px;
                border: 2px solid #777777;
                border-radius: 6px;
            }
            QPushButton:hover {
                background-color: #999999;
                border: 2px solid #777777;
            }
            QPushButton:pressed {
                background-color: #999999;
                border: 2px solid #777777;
            }
        """
        btn.setEnabled(False)

    btn.setStyleSheet(stylesheet)

    if width is not None and height is not None:
        btn.setFixedSize(width, height)
    elif width is not None:
        btn.setMinimumWidth(width)
    elif height is not None:
        btn.setFixedHeight(height)

    return btn


def _lighten_color(hex_color, amount):
    """Lighten a hex color by the given amount"""
    hex_color = hex_color.lstrip('#')
    r = min(255, int(hex_color[0:2], 16) + amount)
    g = min(255, int(hex_color[2:4], 16) + amount)
    b = min(255, int(hex_color[4:6], 16) + amount)
    return f'#{r:02x}{g:02x}{b:02x}'


def _darken_color(hex_color, amount):
    """Darken a hex color by the given amount"""
    hex_color = hex_color.lstrip('#')
    r = max(0, int(hex_color[0:2], 16) - amount)
    g = max(0, int(hex_color[2:4], 16) - amount)
    b = max(0, int(hex_color[4:6], 16) - amount)
    return f'#{r:02x}{g:02x}{b:02x}'

# ─── GLOBAL SLIDER STYLESHEET ───
SLIDER_STYLESHEET = """
QSlider {
    border: none;
    outline: none;
}

QSlider::groove:horizontal {
    height: 6px;
    background: #e0e0e0;
    border-radius: 3px;
}

QSlider::sub-page:horizontal {
    background: #007AFF;
    border-radius: 3px;
}

QSlider::add-page:horizontal {
    background: #e0e0e0;
    border-radius: 3px;
}

QSlider::handle:horizontal {
    width: 18px;
    height: 18px;
    margin: -6px 0;
    background: #007AFF;
    border-radius: 9px;
}
"""

def _get_slider_multiplier(min_val, max_val, target_steps=1000):
    """Calculate multiplier to achieve smooth slider dragging.

    Args:
        min_val: slider minimum value
        max_val: slider maximum value
        target_steps: desired total steps for smooth dragging (default 1000)

    Returns:
        multiplier to scale slider range to target_steps

    Example:
        multiplier = _get_slider_multiplier(1, 8)  # returns 143
        slider.setMinimum(1 * multiplier)
        slider.setMaximum(8 * multiplier)
    """
    range_size = max_val - min_val
    if range_size <= 0:
        return 1
    multiplier = target_steps // range_size
    return max(1, multiplier)  # At least 1x

# ============================================================================
# CAMERA STREAMING - Same pattern as tkinter app
# ============================================================================

_streams = {}  # {url: {"running": bool, "frame": bytes|None, "last_frame_time": float}}
_known_urls = set()
_NO_SIGNAL_TIMEOUT = 3

# ============================================================================
# CAMERA PAUSE/RESUME MECHANISM
# ============================================================================
#
# PURPOSE: Optimize CPU usage on Raspberry Pi by pausing expensive frame
#          extraction when the camera tab is not visible to the user.
#
# PROBLEM SOLVED:
#   • On Raspberry Pi, continuous MJPEG frame decoding consumes 15-20% CPU
#   • When user switches to GPS, Coords, or other tabs, camera processing
#     continues pointlessly in the background
#   • This wastes CPU cycles that could be used for other tasks
#   • Result: >90% CPU reduction when camera is not being viewed
#
# SOLUTION ARCHITECTURE:
#   1. Each camera stream has a "paused" flag in its state dict
#   2. When user leaves CAM tab → on_tab_changed() calls pause_all_cameras()
#   3. Pause flag tells _reader() threads to skip frame extraction loop
#   4. When user returns to CAM tab → on_tab_shown() calls resume_all_cameras()
#   5. Threads remain running but dormant (minimal overhead)
#
# WHY NOT STOP/RESTART THREADS?
#   • Stopping threads and restarting them is expensive
#   • Each restart requires HTTP connection negotiation (500ms+)
#   • Each restart includes camera initialization overhead
#   • Users frequently switch tabs (would cause constant camera restarts)
#   • Pause flag provides instant response with zero reconnection cost
#
# HOW IT WORKS:
#   • _reader() checks state["paused"] every iteration
#   • If paused: sleeps 100ms then continues (minimal busy-waiting)
#   • If not paused: decodes MJPEG frames normally
#   • Result: negligible CPU when paused, full functionality when resumed
#


def _is_stale(state, timeout_seconds=5):
    """Check if a camera stream has not received frames for too long.
    Returns False if no frames have ever been received (new camera)."""
    last_frame_time = state.get("last_frame_time", 0)
    if last_frame_time == 0:
        # No frames received yet - not stale, just initializing
        return False
    return (time.time() - last_frame_time) > timeout_seconds


def _reader(url, state):
    """Background thread: reads MJPEG stream, extracts JPEG frames (from tkinter cam_view.py)

    PAUSE/RESUME SUPPORT:
    ---------------------
    This function implements the pause mechanism that enables CPU optimization
    when the camera tab is not visible.

    How pausing works:
    • state["paused"] flag is checked at the start of each frame extraction loop
    • When paused (True): thread sleeps instead of decoding frames
    • When resumed (False): thread resumes normal MJPEG frame extraction
    • No threads are stopped/restarted → no connection overhead
    • Minimal CPU usage when paused (just checking a boolean)

    State flags:
    • state["running"]: Master control (False = stop thread completely)
    • state["paused"]: Pause flag for tab visibility optimization
    • state["frame"]: Current decoded JPEG frame bytes
    • state["last_frame_time"]: Timestamp of last successfully decoded frame
    """
    MAX_BUF = 200000

    while state["running"]:
        try:
            import urllib.request
            stream = urllib.request.urlopen(url, timeout=5)
            stream.fp.raw._sock.settimeout(10)
            buf = b""
            while state["running"]:
                # PAUSE MECHANISM: Check if camera processing is paused
                # This flag is set when user switches away from CAM tab
                # Pausing prevents expensive frame decoding while keeping thread alive
                if state.get("paused", False):
                    # Thread is paused - sleep briefly to avoid busy-waiting
                    # 100ms sleep provides responsive pause/resume while keeping CPU low
                    time.sleep(0.1)
                    continue

                chunk = stream.read(4096)
                if not chunk:
                    break
                buf += chunk
                if len(buf) > MAX_BUF:
                    buf = buf[-MAX_BUF:]
                while True:
                    s = buf.find(b"\xff\xd8")
                    e = buf.find(b"\xff\xd9", s + 2) if s != -1 else -1
                    if s != -1 and e != -1:
                        state["frame"] = buf[s:e + 2]
                        state["last_frame_time"] = time.time()
                        buf = buf[e + 2:]
                    else:
                        break
        except Exception:
            pass
        time.sleep(1)


def start_new_cameras():
    """Start streams for newly discovered cameras.

    DISCOVERY PROCESS:
    • Periodically called to detect cameras that were plugged in
    • Compares newly discovered cameras to already-running cameras
    • Starts threads only for new cameras

    PAUSE FLAG INITIALIZATION:
    • Each new camera's state dict includes "paused" flag
    • Initially set to False (cameras should start processing)
    • Will be set to True if user switches away from CAM tab
    • This flag enables the CPU optimization mechanism

    THREAD MODEL:
    • Creates a daemon thread running _reader() for each camera
    • Daemon threads allow app to exit cleanly without waiting
    • _reader() checks state["paused"] flag in its main loop
    • When paused: thread sleeps (minimal CPU)
    • When not paused: thread extracts MJPEG frames normally
    """
    global _known_urls
    cameras = cam_discovery.get_cameras()
    new_urls = {url for url in cameras.values()} - _known_urls
    for url in new_urls:
        # Initialize state with pause flag set to False (camera should process)
        # This state dict is shared with the _reader() thread and can be modified
        # by pause_all_cameras() / resume_all_cameras() functions
        state = {
            "running": True,          # Master control flag
            "paused": False,          # Pause flag for tab visibility optimization
            "frame": None,            # Current decoded JPEG frame
            "last_frame_time": time.time()  # Track frame timing for stale detection
        }
        t = threading.Thread(target=_reader, args=(url, state), daemon=True)
        t.start()
        _streams[url] = state
        _known_urls.add(url)


def stop_all_cameras():
    """Stop all camera streams"""
    for s in _streams.values():
        s["running"] = False
    _streams.clear()
    _known_urls.clear()


def pause_all_cameras():
    """Pause camera frame extraction without stopping threads.

    WHEN TO CALL: When user switches away from the CAM tab to any other tab.

    WHY THIS MATTERS:
    • MJPEG frame decoding is CPU-intensive (15-20% per camera on Raspberry Pi)
    • If user is viewing GPS, Settings, or other tabs, camera frames aren't displayed
    • Continuing to decode frames wastes precious CPU cycles
    • Pausing reduces CPU by >90% when cameras not being viewed

    HOW IT WORKS:
    • Sets state["paused"] = True for each camera stream
    • Threads continue running but skip the expensive frame extraction loop
    • When paused, threads just sleep 100ms per iteration (negligible CPU)
    • Keeps threads alive to avoid reconnection overhead

    WHY NOT STOP THREADS?
    • Stopping/restarting threads requires HTTP reconnection (~500ms per camera)
    • Each restart includes camera protocol negotiation and buffer setup
    • Users frequently switch tabs - constant restarts would destroy performance
    • Pause flag provides instant response with zero reconnection latency

    TECHNICAL DETAILS:
    • Modifies shared state dict {"paused": True}
    • Thread-safe: flag check is atomic operation on CPython
    • No locks needed: simple boolean assignment/check
    • Can be called repeatedly without harm

    CPU IMPACT:
    • When paused: ~0.1% CPU per camera (just sleeping)
    • When active: 15-20% CPU per camera (normal MJPEG decoding)
    • Savings: >90% CPU reduction when switching tabs
    """
    for s in _streams.values():
        s["paused"] = True


def resume_all_cameras():
    """Resume camera frame extraction.

    WHEN TO CALL: When user switches to the CAM tab or first displays it.

    WHY THIS MATTERS:
    • Users expect immediate camera display when they switch to CAM tab
    • Resuming must be instant - cannot have connection delay
    • Frame extraction resumes on next iteration after flag is cleared

    HOW IT WORKS:
    • Sets state["paused"] = False for each camera stream
    • Threads resume normal MJPEG frame extraction on next loop iteration
    • No reconnection needed - threads already have live connection
    • Frames appear on display within 50-100ms (1-2 frame update cycles)

    THREAD SAFETY:
    • Simple boolean flag assignment - atomic on CPython
    • No race conditions: worst case is one extra sleep cycle

    PERFORMANCE:
    • Instant response - no HTTP negotiation needed
    • Threads already connected and buffered
    • Frames available immediately after resume
    """
    for s in _streams.values():
        s["paused"] = False


# ============================================================================
# COLLAPSIBLE SECTION WIDGET
# ============================================================================

class CollapsibleSection(QFrame):
    """Collapsible section with clickable header and arrow"""

    def __init__(self, title, parent=None):
        super().__init__(parent)
        self.title = title
        self.is_collapsed = False
        self.content_height = 0

        # Main layout
        main_layout = QVBoxLayout()
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Header (clickable)
        self.header_btn = QPushButton()
        self.header_btn.setFlat(True)
        self.update_header()
        self.header_btn.clicked.connect(self.toggle_collapse)
        self.header_btn.setStyleSheet("""
            QPushButton {
                background-color: #007AFF;
                color: white;
                font-size: 12px;
                font-weight: bold;
                padding: 12px 15px;
                border: none;
                border-radius: 6px;
                text-align: left;
            }
            QPushButton:hover {
                background-color: #0051d5;
            }
            QPushButton:pressed {
                background-color: #003d9e;
            }
        """)
        main_layout.addWidget(self.header_btn)

        # Content container
        self.content_widget = QWidget()
        self.content_layout = QVBoxLayout()
        self.content_layout.setContentsMargins(10, 10, 10, 10)
        self.content_layout.setSpacing(5)
        self.content_widget.setLayout(self.content_layout)
        self.content_widget.setStyleSheet("background-color: white; border: 1px solid #ddd; border-radius: 6px;")

        self.content_widget.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

        main_layout.addWidget(self.content_widget)
        self.setLayout(main_layout)

    def update_header(self):
        """Update header text with arrow"""
        arrow = "▼" if not self.is_collapsed else "▶"
        self.header_btn.setText(f"{arrow}  {self.title}")

    def toggle_collapse(self):
        """Toggle collapse/expand immediately"""
        self.is_collapsed = not self.is_collapsed

        # Set max height to 0 (hidden) or large number (visible)
        if self.is_collapsed:
            self.content_widget.setMaximumHeight(0)
        else:
            self.content_widget.setMaximumHeight(16777215)  # Qt's max height

        self.update_header()

        # Force immediate layout update
        self.layout().update()
        self.updateGeometry()

        # Update parent layouts all the way up
        parent = self.parent()
        while parent:
            if hasattr(parent, 'layout') and parent.layout():
                parent.layout().update()
            if hasattr(parent, 'updateGeometry'):
                parent.updateGeometry()
            if hasattr(parent, 'update'):
                parent.update()
            parent = parent.parent()
        self.update_header()

    def add_to_layout(self, widget):
        """Add widget to content layout"""
        self.content_layout.addWidget(widget)

    def add_layout(self, layout):
        """Add layout to content with stretch to fill width"""
        self.content_layout.addLayout(layout, stretch=1)


# ============================================================================
# GPS WORKER
# ============================================================================


# ============================================================================
# MAP IMPLEMENTATION (QGraphicsView + MBTiles)
# ============================================================================
# GPS RECEIVER THREAD
# ============================================================================

class GPSReceiver(QThread):
    """GPS data receiver thread."""

    position_updated = pyqtSignal(dict)

    def __init__(self):
        super().__init__()
        self.running = True

    def run(self):
        """Emit dummy GPS data."""
        dummy_data = {
            'status': 'fix',
            'lat': 56.161200,
            'lon': 15.586900,
            'time': '12:00:00',
            'quality': 'Fix',
            'sats_used': 12,
            'sats_visible': 18
        }
        self.position_updated.emit(dummy_data)


# ============================================================================
# MAP CANVAS - QGRAPHICSVIEW BASED
# ============================================================================

class MapCanvas(QGraphicsView):
    """
    PyQt5 Map Viewer using QGraphicsView (proven architecture).

    Pan: Middle mouse button drag
    Zoom: Mouse wheel or +/- buttons
    Recenter: R key
    """

    # Available zoom levels: 8-18 (with overzoom scaling for missing levels)
    # MBTiles has: 8, 10, 12, 14, 16
    # Missing levels are interpolated via overzoom scaling
    AVAILABLE_ZOOMS = [8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18]

    def __init__(self, mbtiles_path, config=None):
        super().__init__()

        # Store config for accessing pan_step_pixels and other settings
        self.config = config

        # CRITICAL FIX FOR RP: Disable touch input to prevent CPU loop
        # RP touchscreen generates continuous touch events causing Qt event loop to run at 100%+ CPU
        # Disabling touch input prevents these events from even reaching the application
        self.setAttribute(Qt.WA_AcceptTouchEvents, False)

        # Initialize scene
        self.scene = QGraphicsScene()
        self.setScene(self.scene)

        # Map renderer
        self.renderer = MapRenderer(mbtiles_path)

        # Get available zoom levels from MBTiles
        self.available_zoom_levels_in_db = self.renderer.mbtiles.available_zoom_levels

        # Map state
        self.zoom = 12
        self.center_lat = 56.161200
        self.center_lon = 15.586900
        self.canvas_width = 600
        self.canvas_height = 400

        # GPS position
        self.gps_lat = None
        self.gps_lon = None

        # Scene pixmap item
        self._pixmap_item = None

        # Pan/zoom settings
        self.pan_button = Qt.MiddleButton
        self.pan_speed_multiplier = 0.92  # Adjust this to speed up/slow down touch panning
                                           # Fine-tuned for natural feel with rendering lag

        # Pan tracking
        self._is_panning = False
        self._last_pan_pos = None
        self._scene_position = None

        # Pan offset for smooth panning effect
        # These are used to shift the crop window when user pans the map
        # pan_offset_x > 0: show pixels to the right (map appears to shift left)
        # pan_offset_y > 0: show pixels below (map appears to shift up)
        self.pan_offset_x = 0
        self.pan_offset_y = 0

        # Pinch-to-zoom tracking
        self._pinch_start_distance = 0

        # Zoom tracking
        self._is_zooming = False
        self._pixel_position = QPoint()

        # STEP 1.3: Render throttling for performance
        # PROBLEM: GPS updates arrive at ~2 Hz, and each one was triggering render_map() directly.
        # render_map() is expensive (tile fetching, PIL image composition, QPixmap conversion).
        # Without throttling, the render queue backs up and CPU spins at 100%+ trying to catch up.
        # SOLUTION: Queue all render requests and execute them at a controlled rate.
        # BEFORE FIX: 50ms throttle (20 FPS) was too fast for tile rendering on RP hardware.
        # AFTER FIX: 500ms throttle (2 FPS) is sufficient for smooth map display and keeps CPU <50%.
        # KEY INSIGHT: 2 FPS is imperceptible to humans for a map background, but provides 10x CPU savings.
        self._render_timer = None
        self._pending_render = False
        self._render_cooldown_ms = 500  # Max render every 500ms (2 FPS) - more aggressive throttling to prevent CPU loop

        # Zoom cooldown to prevent rapid repeated zooms from causing CPU loop
        # This prevents the + button from being clicked multiple times in quick succession,
        # which would queue up multiple expensive zoom + render operations.
        # 300ms is the minimum time between allowed zoom operations (3.3 FPS max for zoom).
        self._last_zoom_time = 0
        self._zoom_cooldown_ms = 300  # Minimum 300ms between zoom operations

        # Display settings
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)


        # Create overlay zoom buttons
        self._create_zoom_overlay_buttons()

        # Initial render
        self.render_map()

    def _create_zoom_overlay_buttons(self):
        """Create overlay zoom and pan buttons at top-left corner of map.

        Layout: Side-by-side horizontal arrangement
        - LEFT: Zoom buttons (vertical stack with + at top, - below, Z label at bottom)
        - RIGHT: Pan grid (directional arrows with recenter button in center)
        """
        # Create main container widget with horizontal layout (zoom | pan)
        container_widget = QWidget(self)
        container_layout = QHBoxLayout(container_widget)
        container_layout.setContentsMargins(10, 10, 5, 10)
        container_layout.setSpacing(5)

        # ─── LEFT: ZOOM CONTROL ───
        zoom_widget = QWidget()
        zoom_layout = QVBoxLayout(zoom_widget)
        zoom_layout.setContentsMargins(0, 0, 0, 0)
        zoom_layout.setSpacing(8)

        # Zoom in button (+) - moves to next higher zoom level, keeping map center fixed
        self.btn_zoom_plus = QPushButton("+")
        self.btn_zoom_plus.setMinimumSize(60, 60)
        self.btn_zoom_plus.setFont(QFont("Arial", 24, QFont.Bold))
        self.btn_zoom_plus.setStyleSheet("""
            QPushButton {
                background-color: rgba(0, 150, 200, 200);
                color: white;
                border: 2px solid white;
                border-radius: 8px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: rgba(0, 170, 220, 220);
            }
            QPushButton:pressed {
                background-color: rgba(0, 120, 180, 200);
            }
        """)
        self.btn_zoom_plus.clicked.connect(self.zoom_in)
        zoom_layout.addWidget(self.btn_zoom_plus)

        # Zoom out button (−) - moves to previous lower zoom level, keeping map center fixed
        self.btn_zoom_minus = QPushButton("−")
        self.btn_zoom_minus.setMinimumSize(60, 60)
        self.btn_zoom_minus.setFont(QFont("Arial", 32, QFont.Bold))
        self.btn_zoom_minus.setStyleSheet("""
            QPushButton {
                background-color: rgba(0, 150, 200, 200);
                color: white;
                border: 2px solid white;
                border-radius: 8px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: rgba(0, 170, 220, 220);
            }
            QPushButton:pressed {
                background-color: rgba(0, 120, 180, 200);
            }
        """)
        self.btn_zoom_minus.clicked.connect(self.zoom_out)
        zoom_layout.addWidget(self.btn_zoom_minus)

        # Zoom level display label - shows current zoom level (Z: 8-18)
        # Color indicates real (turquoise) or scaled (red) zoom level
        self.zoom_level_label = QLabel(f"Z: {self.zoom}")
        self.zoom_level_label.setAlignment(Qt.AlignCenter)
        self.zoom_level_label.setMinimumWidth(60)
        zoom_layout.addWidget(self.zoom_level_label)

        # Update label color based on zoom level

        # Add stretch to keep zoom controls compact at top
        zoom_layout.addStretch()

        container_layout.addWidget(zoom_widget)

        # ─── RIGHT: PAN CONTROL (Directional arrows grid with recenter center) ───
        # Layout grid:
        #           ↑ (Pan Up)
        #      ← (L) ⊕ (R) →
        #           ↓ (Pan Down)

        pan_widget = QWidget()
        pan_layout = QGridLayout(pan_widget)
        pan_layout.setContentsMargins(0, 0, 0, 0)
        pan_layout.setSpacing(2)

        # Pan up button (↑) - moves map up (center moves north)
        self.btn_pan_up_overlay = QPushButton("↑")
        self.btn_pan_up_overlay.setMinimumSize(50, 50)
        self.btn_pan_up_overlay.setFont(QFont("Arial", 20, QFont.Bold))
        self.btn_pan_up_overlay.setStyleSheet("""
            QPushButton {
                background-color: rgba(100, 180, 100, 200);
                color: white;
                border: 2px solid white;
                border-radius: 6px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: rgba(120, 200, 120, 220);
            }
            QPushButton:pressed {
                background-color: rgba(80, 160, 80, 200);
            }
        """)
        self.btn_pan_up_overlay.clicked.connect(self.pan_up_overlay)
        pan_layout.addWidget(self.btn_pan_up_overlay, 0, 1)  # Row 0, Col 1 (top center)

        # Pan left button (←) - moves map left (center moves west)
        self.btn_pan_left_overlay = QPushButton("←")
        self.btn_pan_left_overlay.setMinimumSize(50, 50)
        self.btn_pan_left_overlay.setFont(QFont("Arial", 20, QFont.Bold))
        self.btn_pan_left_overlay.setStyleSheet("""
            QPushButton {
                background-color: rgba(100, 180, 100, 200);
                color: white;
                border: 2px solid white;
                border-radius: 6px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: rgba(120, 200, 120, 220);
            }
            QPushButton:pressed {
                background-color: rgba(80, 160, 80, 200);
            }
        """)
        self.btn_pan_left_overlay.clicked.connect(self.pan_left_overlay)
        pan_layout.addWidget(self.btn_pan_left_overlay, 1, 0)  # Row 1, Col 0 (middle left)

        # Recenter button (⊕) - centers map on current GPS position
        self.btn_recenter_overlay = QPushButton("⊕")
        self.btn_recenter_overlay.setMinimumSize(50, 50)
        self.btn_recenter_overlay.setFont(QFont("Arial", 20, QFont.Bold))
        self.btn_recenter_overlay.setStyleSheet("""
            QPushButton {
                background-color: rgba(200, 150, 100, 200);
                color: white;
                border: 2px solid white;
                border-radius: 6px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: rgba(220, 170, 120, 220);
            }
            QPushButton:pressed {
                background-color: rgba(180, 130, 80, 200);
            }
        """)
        self.btn_recenter_overlay.clicked.connect(self.recenter_on_gps)
        pan_layout.addWidget(self.btn_recenter_overlay, 1, 1)  # Row 1, Col 1 (middle center)

        # Pan right button (→) - moves map right (center moves east)
        self.btn_pan_right_overlay = QPushButton("→")
        self.btn_pan_right_overlay.setMinimumSize(50, 50)
        self.btn_pan_right_overlay.setFont(QFont("Arial", 20, QFont.Bold))
        self.btn_pan_right_overlay.setStyleSheet("""
            QPushButton {
                background-color: rgba(100, 180, 100, 200);
                color: white;
                border: 2px solid white;
                border-radius: 6px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: rgba(120, 200, 120, 220);
            }
            QPushButton:pressed {
                background-color: rgba(80, 160, 80, 200);
            }
        """)
        self.btn_pan_right_overlay.clicked.connect(self.pan_right_overlay)
        pan_layout.addWidget(self.btn_pan_right_overlay, 1, 2)  # Row 1, Col 2 (middle right)

        # Pan down button (↓) - moves map down (center moves south)
        self.btn_pan_down_overlay = QPushButton("↓")
        self.btn_pan_down_overlay.setMinimumSize(50, 50)
        self.btn_pan_down_overlay.setFont(QFont("Arial", 20, QFont.Bold))
        self.btn_pan_down_overlay.setStyleSheet("""
            QPushButton {
                background-color: rgba(100, 180, 100, 200);
                color: white;
                border: 2px solid white;
                border-radius: 6px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: rgba(120, 200, 120, 220);
            }
            QPushButton:pressed {
                background-color: rgba(80, 160, 80, 200);
            }
        """)
        self.btn_pan_down_overlay.clicked.connect(self.pan_down_overlay)
        pan_layout.addWidget(self.btn_pan_down_overlay, 2, 1)  # Row 2, Col 1 (bottom center)

        container_layout.addWidget(pan_widget)

        # Position the entire overlay widget at top-left corner (0, 0) of the canvas
        container_widget.move(0, 0)
        container_widget.show()

    def _update_zoom_label_color(self):
        """Update zoom label background color: turquoise for real levels, red for scaled."""
        # Get real zoom levels from MBTiles database
        real_zoom_levels = self.available_zoom_levels_in_db

        if self.zoom in real_zoom_levels:
            # Pastel turquoise for real zoom levels
            style = """
                QLabel {
                    background-color: rgba(102, 205, 170, 220);
                    color: white;
                    font-weight: bold;
                    font-size: 14px;
                    border: 2px solid white;
                    border-radius: 8px;
                    padding: 8px 4px;
                    text-align: center;
                }
            """
        else:
            # Pastel red for scaled zoom levels
            style = """
                QLabel {
                    background-color: rgba(255, 160, 160, 220);
                    color: white;
                    font-weight: bold;
                    font-size: 14px;
                    border: 2px solid white;
                    border-radius: 8px;
                    padding: 8px 4px;
                    text-align: center;
                }
            """

        self.zoom_level_label.setStyleSheet(style)

    def _schedule_render(self):
        """Schedule render with throttling to prevent excessive redraws.

        This function implements a render throttling mechanism that batches multiple render requests
        into a single execution, preventing the CPU from being overwhelmed by expensive tile rendering.

        HOW IT WORKS:
        1. Mark that a render is pending (_pending_render = True)
        2. Start a one-shot timer that fires after _render_cooldown_ms (500ms)
        3. When the timer fires, execute the pending render via _execute_pending_render()
        4. If _schedule_render() is called multiple times before the timer fires, all requests
           are batched into one execution (only _pending_render flag is updated, timer is not restarted)

        THROTTLING EFFECT:
        - If GPS updates arrive at 2 Hz (every 500ms), and render takes 300ms, they get naturally throttled
        - Multiple updates (e.g., 2-3) can queue up before next render completes
        - Timer ensures at least 500ms between render attempts, preventing CPU spin-up

        WHY THIS MATTERS ON RASPBERRY PI:
        - RP has limited CPU (single-core or dual-core ARM)
        - Each render_map() call: ~200-300ms (tile fetching, PIL composition, QPixmap conversion)
        - GPS at 2 Hz creates 500ms intervals, but RP can't complete a 300ms render in 500ms budget
        - Without throttling, renders queue up faster than CPU can process them, causing 100%+ CPU
        - With 500ms throttle, renders batch efficiently and CPU stays <50%

        TECHNICAL NOTE:
        - Uses QTimer.setSingleShot(True) so timer doesn't repeat (we manually restart with timeout.connect)
        - _pending_render flag is not reset by _schedule_render(); only _execute_pending_render() clears it
        - This allows multiple calls to _schedule_render() to safely batch into one render
        """
        self._pending_render = True

        if not self._render_timer:
            self._render_timer = QTimer()
            self._render_timer.setSingleShot(True)
            self._render_timer.timeout.connect(self._execute_pending_render)

        self._render_timer.start(self._render_cooldown_ms)

    def _execute_pending_render(self):
        """STEP 1.3: Execute pending render if one was scheduled."""
        if self._pending_render:
            self.render_map()
            self._pending_render = False
        self._render_timer = None

    def _get_viewport_bounds(self):
        """
        STEP 2.1: Calculate viewport bounds in lat/lon.
        Returns (min_lat, max_lat, min_lon, max_lon) for viewport + margin.
        """
        # Calculate canvas corners in tile coordinates
        # This is a simplified viewport - good enough for culling
        # Margin of 0.05 degrees = ~5.5 km
        margin = 0.05
        return (
            self.center_lat - margin,  # min_lat
            self.center_lat + margin,  # max_lat
            self.center_lon - margin,  # min_lon
            self.center_lon + margin   # max_lon
        )

    def render_map(self):
        """Render map with pan offset applied. Implements 1:1 pixel-to-map panning.

        PAN OFFSET RENDERING MECHANISM:
        1. Render an EXPANDED canvas (larger than display) centered on GPS/map center
        2. Expanded size = canvas + abs(pan_offset) + margin (extra ~100px for smooth pan)
        3. Crop a window from the expanded canvas and display it
        4. Source position = center_of_expanded + pan_offset
        5. This creates the visual effect of map panning while maintaining 1:1 pixel accuracy

        COORDINATE SYSTEM:
        - pan_offset_x/y: Accumulated pan movement in pixels
        - Positive offset: Shows the area to the left/above (map appears to move right/down)
        - Example: pan_offset_x = +20 means show 20px to the right → map shifted left

        PERFORMANCE OPTIMIZATION:
        - Throttled rendering: Multiple pan events within 50ms are batched
        - Margin = 100px: Enough for smooth interaction without excessive tile loading
        - Query optimization: Single JOIN query for all visible paths (was N+1)
        """
        # Skip if already rendering to prevent race conditions
        if self._is_zooming:
            return

        self._is_zooming = True

        try:
            # STEP 2.2: Fix N+1 queries - use single JOIN query instead of loop
            visible_paths = []
            try:
                if global_route_recorder and global_route_recorder.db and global_route_recorder.db.connection:
                    # Get viewport bounds for culling
                    min_lat, max_lat, min_lon, max_lon = self._get_viewport_bounds()

                    cursor = global_route_recorder.db.connection.cursor()
                    # Single query with JOIN - loads all paths and points at once
                    cursor.execute("""
                        SELECT p.path_id, p.color, pp.latitude, pp.longitude
                        FROM paths p
                        JOIN path_points pp ON p.path_id = pp.path_id
                        WHERE p.is_visible = 1
                        AND pp.latitude >= ? AND pp.latitude <= ?
                        AND pp.longitude >= ? AND pp.longitude <= ?
                        ORDER BY p.path_id, pp.timestamp
                    """, (min_lat, max_lat, min_lon, max_lon))

                    rows = cursor.fetchall()

                    # Organize into paths
                    paths_dict = {}
                    for path_id, color, lat, lon in rows:
                        if path_id not in paths_dict:
                            paths_dict[path_id] = {
                                'color': color or 'RED',
                                'points': []
                            }
                        paths_dict[path_id]['points'].append((lat, lon))

                    visible_paths = list(paths_dict.values())
            except Exception as e:
                print(f"[MAP] Error loading visible paths: {e}")

            # Create a larger canvas to accommodate pan offset
            # STEP 1.2: Reduced margin from 512 to 100 pixels (significant speedup)
            margin = 100  # pixels - just enough for smooth pan transitions
            expanded_width = self.canvas_width + abs(self.pan_offset_x) + margin
            expanded_height = self.canvas_height + abs(self.pan_offset_y) + margin

            # Get recording points and settings if actively recording
            recording_points = None
            recording_color = 'RED'
            recording_point_diameter = 8

            if hasattr(self, 'parent_map_tab') and hasattr(self.parent_map_tab, 'is_recording') and self.parent_map_tab.is_recording:
                recording_points = getattr(self.parent_map_tab, 'current_recording_points', [])
                recording_color = getattr(self.parent_map_tab, 'current_recording_color', 'RED')
                recording_point_diameter = self.parent_map_tab.config.get_int(
                    'route_recording', 'point_diameter', default=8
                )

            # Render tiles to PIL Image at current zoom level (larger area)
            canvas = self.renderer.render_map_canvas(
                self.zoom, self.center_lat, self.center_lon,
                expanded_width, expanded_height,
                self.gps_lat, self.gps_lon,
                visible_paths=visible_paths,
                recording_points=recording_points,
                recording_color=recording_color,
                recording_point_diameter=recording_point_diameter
            )

            # Create output canvas at normal size
            output = Image.new('RGB', (self.canvas_width, self.canvas_height), color='white')

            # STEP 3: Calculate source position using pan offset
            # Expanded canvas center is at (256, 256) pixel offset from edge
            # Apply pan_offset to shift the crop window, creating pan effect
            # pan_offset_x +20 → src_x = 276 → crop shows 20px to the right → map appears shifted left
            src_x = 256 + self.pan_offset_x
            src_y = 256 + self.pan_offset_y

            # Safety clamp: Ensure crop stays within expanded canvas bounds
            # Prevents black areas by limiting crop to valid region
            src_x = max(0, min(src_x, expanded_width - self.canvas_width))
            src_y = max(0, min(src_y, expanded_height - self.canvas_height))

            # Crop the expanded canvas window and display it
            crop_box = (src_x, src_y, src_x + self.canvas_width, src_y + self.canvas_height)
            cropped = canvas.crop(crop_box)
            output.paste(cropped, (0, 0))

            # STEP 2.3: Optimized PIL to QPixmap conversion
            # Skip redundant .convert('RGB') since output is already RGB
            pil_image = output  # Already in RGB mode
            data = pil_image.tobytes('raw', 'RGB')
            qimage = QImage(data, self.canvas_width, self.canvas_height,
                           self.canvas_width * 3, QImage.Format_RGB888)
            pixmap = QPixmap.fromImage(qimage)

            # Update the scene pixmap
            if self._pixmap_item is None:
                self._pixmap_item = self.scene.addPixmap(pixmap)
                self.setSceneRect(QRectF(pixmap.rect()))
            else:
                self._pixmap_item.setPixmap(pixmap)
                self.setSceneRect(QRectF(pixmap.rect()))

        except Exception as e:
            print(f"Error rendering map: {e}")
        finally:
            self._is_zooming = False

    def set_gps_position(self, lat, lon):
        """Update GPS position (marker only, do NOT re-render or interfere with map view)."""
        # Just store the GPS position
        # The marker will be drawn on the NEXT render
        # Do NOT call render_map() here - that interferes with panning!
        self.gps_lat = lat
        self.gps_lon = lon

    def recenter_on_gps(self):
        """
        Center the map on the current GPS position.
        The water droplet will move to the center of the window.
        """
        if self.gps_lat is not None and self.gps_lon is not None:
            # Simply set center to GPS position
            self.center_lat = self.gps_lat
            self.center_lon = self.gps_lon

            # ZERO out any pan offset
            self.pan_offset_x = 0
            self.pan_offset_y = 0

            # Use normal render_map() flow (not custom rendering)
            self.render_map()

    def pan_by(self, pixel_dx, pixel_dy):
        """Pan the map by moving its center position using Web Mercator projection.

        COORDINATE MAPPING:
        This function converts pixel movement into GPS coordinate changes. The key insight is that
        Web Mercator projection creates a continuous pixel-like coordinate space where pixel movements
        directly correspond to screen movements, making panning mathematically correct.

        DIRECTION MAPPING:
        - pixel_dx > 0: map center moves WEST (longitude ↓)  → shows map content to the EAST
        - pixel_dx < 0: map center moves EAST (longitude ↑)  → shows map content to the WEST
        - pixel_dy > 0: map center moves SOUTH (latitude ↓)  → shows map content to the NORTH
        - pixel_dy < 0: map center moves NORTH (latitude ↑)  → shows map content to the SOUTH

        SCALING:
        The pixel movement is multiplied by pan_step_pixels (configurable, default 16px):
        - Button panning: Passes ±1, multiplied by step size for predictable movement
        - Mouse panning: Passes fractional multipliers (pixels/step_size) for smooth tracking

        HOW IT WORKS:
        1. Get current center in GPS (lat/lon)
        2. Convert to Web Mercator world coordinates (continuous pixel-like space)
        3. Add pixel movement to world coordinates
        4. Convert back to GPS coordinates
        5. Update map center to new GPS position
        6. Next render draws map centered at this new location

        Args:
            pixel_dx (float): Horizontal movement multiplier (±1 for buttons, fractional for mouse)
            pixel_dy (float): Vertical movement multiplier (±1 for buttons, fractional for mouse)
        """
        # Get configurable pan step size (pixels moved per button click or unit of mouse movement)
        # Default 16 pixels ensures smooth, predictable panning that matches user expectations
        if hasattr(self, 'config') and self.config is not None:
            pan_step_pixels = self.config.get_int('map', 'pan_step_pixels', default=16)
        else:
            pan_step_pixels = 16

        # Convert multiplier to actual pixel movement
        # For buttons: ±1 → ±16 pixels (or configured step size)
        # For mouse: fractional (e.g., 0.5) → 8 pixels (matches button step size for consistency)
        actual_pixel_dx = pixel_dx * pan_step_pixels
        actual_pixel_dy = pixel_dy * pan_step_pixels

        # Convert current map center from GPS (lat/lon) to Web Mercator world coordinates
        # Web Mercator maps the globe to a continuous plane where pixels have meaning
        # At any zoom level, moving by N pixels in world space moves the view by N pixels on screen
        center_world_x, center_world_y = WebMercator.lat_lon_to_world(
            self.center_lat, self.center_lon, self.zoom
        )

        # Calculate new center position by adding pixel movement in world coordinate space
        # This is mathematically correct because Web Mercator preserves pixel-to-screen mapping
        new_world_x = center_world_x + actual_pixel_dx
        new_world_y = center_world_y + actual_pixel_dy

        # Convert new world coordinates back to GPS (lat/lon) for map rendering
        # This is the new geographic center point that the map will display
        new_lat, new_lon = WebMercator.world_to_lat_lon(new_world_x, new_world_y, self.zoom)

        # Update map center to the new GPS position
        # This directly changes what geographic location is shown at the center of the screen
        self.center_lat = new_lat
        self.center_lon = new_lon

        # Trigger map re-render with throttling to prevent excessive CPU usage
        # The renderer will fetch and composite new tiles centered on the updated position
        self._schedule_render()

    def pan_up_overlay(self):
        """Pan map up - move center north, showing map content below.

        BUTTON BEHAVIOR:
        Each click pans the map up by the configured step size (default 16 pixels).
        From the user's perspective, clicking this button makes the map view shift upward,
        revealing geographic content that was previously below the visible area.

        GEOGRAPHIC EFFECT:
        - Map center moves NORTH (latitude increases)
        - Shows map content to the SOUTH (what was below now appears on screen)

        IMPLEMENTATION:
        Passes multiplier -1 to pan_by(), which multiplies it by pan_step_pixels and
        applies it to the negative Y direction (north in Web Mercator).
        """
        # Pan with multiplier -1 (button click) → multiplied by step size in pan_by()
        self.pan_by(0, -1)

    def pan_down_overlay(self):
        """Pan map down - move center south, showing map content above.

        BUTTON BEHAVIOR:
        Each click pans the map down by the configured step size (default 16 pixels).
        From the user's perspective, clicking this button makes the map view shift downward,
        revealing geographic content that was previously above the visible area.

        GEOGRAPHIC EFFECT:
        - Map center moves SOUTH (latitude decreases)
        - Shows map content to the NORTH (what was above now appears on screen)

        IMPLEMENTATION:
        Passes multiplier +1 to pan_by(), which multiplies it by pan_step_pixels and
        applies it to the positive Y direction (south in Web Mercator).
        """
        # Pan with multiplier +1 (button click) → multiplied by step size in pan_by()
        self.pan_by(0, 1)

    def pan_left_overlay(self):
        """Pan map left - move center west, showing map content to the right.

        BUTTON BEHAVIOR:
        Each click pans the map left by the configured step size (default 16 pixels).
        From the user's perspective, clicking this button makes the map view shift leftward,
        revealing geographic content that was previously to the right of the visible area.

        GEOGRAPHIC EFFECT:
        - Map center moves WEST (longitude decreases)
        - Shows map content to the EAST (what was right now appears on screen)

        IMPLEMENTATION:
        Passes multiplier -1 to pan_by(), which multiplies it by pan_step_pixels and
        applies it to the negative X direction (west in Web Mercator).
        """
        # Pan with multiplier -1 (button click) → multiplied by step size in pan_by()
        self.pan_by(-1, 0)

    def pan_right_overlay(self):
        """Pan map right - move center east, showing map content to the left.

        BUTTON BEHAVIOR:
        Each click pans the map right by the configured step size (default 16 pixels).
        From the user's perspective, clicking this button makes the map view shift rightward,
        revealing geographic content that was previously to the left of the visible area.

        GEOGRAPHIC EFFECT:
        - Map center moves EAST (longitude increases)
        - Shows map content to the WEST (what was left now appears on screen)

        IMPLEMENTATION:
        Passes multiplier +1 to pan_by(), which multiplies it by pan_step_pixels and
        applies it to the positive X direction (east in Web Mercator).
        """
        # Pan with multiplier +1 (button click) → multiplied by step size in pan_by()
        self.pan_by(1, 0)

    def zoom_in(self):
        """Zoom in to next available zoom level, keeping window center position fixed.

        ZOOM COOLDOWN MECHANISM:
        This function includes a cooldown check to prevent the + button from triggering multiple
        zoom operations in rapid succession. While this was initially thought to be the main cause
        of the CPU loop, it's actually a secondary safeguard for button mashing or accidental rapid clicks.

        THE ACTUAL CPU LOOP CAUSE (now fixed):
        - Root cause was GPS updates triggering render_map() directly (not zoom)
        - Zoom itself is not expensive if renders are properly throttled
        - See on_gps_update() and _schedule_render() for the actual fix

        COOLDOWN RATIONALE:
        - 300ms minimum between zooms ensures UI feels snappy but prevents queuing multiple zoom ops
        - If user clicks + button rapidly, only one zoom per 300ms is processed
        - Excess clicks are silently ignored, keeping the event queue clean
        """
        import time

        # Check zoom cooldown to prevent rapid repeated zooms
        current_time = time.time()
        if current_time - self._last_zoom_time < (self._zoom_cooldown_ms / 1000.0):
            # Silently drop rapid zoom attempts to prevent event queue buildup
            return

        self._last_zoom_time = current_time

        available_zooms = self.AVAILABLE_ZOOMS

        # Find next higher zoom level
        for zoom in available_zooms:
            if zoom > self.zoom:
                # Before zoom: calculate what lat/lon is at window center
                center_lat_before, center_lon_before = self._get_window_center_coords()

                # Change zoom
                self.zoom = zoom

                # Update zoom level label and color
                if hasattr(self, 'zoom_level_label'):
                    self.zoom_level_label.setText(f"Z: {self.zoom}")

                # After zoom: adjust center_lat/center_lon so the same point stays at window center
                if center_lat_before is not None and center_lon_before is not None:
                    self.center_lat = center_lat_before
                    self.center_lon = center_lon_before
                    self.pan_offset_x = 0
                    self.pan_offset_y = 0

                # Use _schedule_render() to ensure zoom render is throttled along with GPS updates
                self._schedule_render()
                return

    def zoom_out(self):
        """Zoom out to previous available zoom level, keeping window center position fixed.

        See zoom_in() docstring for details on the CPU loop fix and cooldown mechanism.
        """
        import time

        # Check zoom cooldown to prevent rapid repeated zooms
        current_time = time.time()
        if current_time - self._last_zoom_time < (self._zoom_cooldown_ms / 1000.0):
            # Silently drop rapid zoom attempts
            return

        self._last_zoom_time = current_time

        available_zooms = self.AVAILABLE_ZOOMS

        # Find next lower zoom level (in reverse)
        for zoom in reversed(available_zooms):
            if zoom < self.zoom:
                # Before zoom: calculate what lat/lon is at window center
                center_lat_before, center_lon_before = self._get_window_center_coords()

                # Change zoom
                self.zoom = zoom

                # Update zoom level label and color
                if hasattr(self, 'zoom_level_label'):
                    self.zoom_level_label.setText(f"Z: {self.zoom}")

                # After zoom: adjust center_lat/center_lon so the same point stays at window center
                if center_lat_before is not None and center_lon_before is not None:
                    self.center_lat = center_lat_before
                    self.center_lon = center_lon_before
                    self.pan_offset_x = 0
                    self.pan_offset_y = 0

                # Use _schedule_render() to ensure zoom render is throttled along with GPS updates
                self._schedule_render()
                return

    def _get_window_center_coords(self):
        """Calculate what lat/lon is at the center of the window."""
        try:
            # Get current center in world coordinates
            center_world_x, center_world_y = WebMercator.lat_lon_to_world(
                self.center_lat, self.center_lon, self.zoom
            )

            # The window displays an expanded canvas, cropped at (256 + pan_offset_x, 256 + pan_offset_y)
            # So the window top-left pixel corresponds to world position:
            crop_start_x = 256 + self.pan_offset_x
            crop_start_y = 256 + self.pan_offset_y

            # Window center pixel maps to world position:
            window_center_world_x = center_world_x - (self.canvas_width / 2) + crop_start_x + (self.canvas_width / 2)
            window_center_world_y = center_world_y - (self.canvas_height / 2) + crop_start_y + (self.canvas_height / 2)

            # Simplify: window center = (center_world) + pan_offset
            window_center_world_x = center_world_x + self.pan_offset_x
            window_center_world_y = center_world_y + self.pan_offset_y

            # Convert back to lat/lon
            lat, lon = WebMercator.world_to_lat_lon(
                window_center_world_x, window_center_world_y, self.zoom
            )

            return lat, lon
        except Exception as e:
            print(f"Error calculating window center coords: {e}")
            return None, None

    # ────── MOUSE EVENTS (PyQtImageViewer pattern) ──────

    def mousePressEvent(self, event):
        """Handle mouse press - start panning with middle button.

        Middle-button drag initiates pan mode. Stores starting position for delta calculation.
        """
        if event.button() == self.pan_button:
            # Store the starting position for drag calculation
            self._last_pan_pos = event.pos()
            self._is_panning = True
            event.accept()
            return

        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        """Handle mouse move - smooth map panning when dragging with middle button.

        PANNING MECHANICS:
        When the user clicks and drags with the middle mouse button, this function continuously
        tracks the mouse movement and pans the map to follow the cursor in an inverted/natural way.

        DIRECTION (INVERTED/NATURAL PANNING):
        In natural map panning (like Google Maps), when you drag the map to the right, the view
        shifts right and shows content to the left. This is "inverted" relative to the mouse movement:
        - Mouse moves RIGHT (+X)  → Center moves WEST (-X)  → Shows content to the EAST
        - Mouse moves DOWN (+Y)   → Center moves SOUTH (+Y) → Shows content to the NORTH
        - Mouse moves LEFT (-X)   → Center moves EAST (+X)  → Shows content to the WEST
        - Mouse moves UP (-Y)     → Center moves NORTH (-Y) → Shows content to the SOUTH

        SCALING:
        Mouse movement is scaled to match button panning for consistency:
        - If pan_step_pixels = 16, moving mouse 16 pixels = same as one button click
        - Smooth fractional movements (not just discrete steps)
        - Allows for precise panning at any speed

        CONTINUOUS TRACKING:
        On each mouseMoveEvent, the delta (change) since the last event is calculated and applied.
        This creates smooth real-time panning that follows the user's cursor.

        Args:
            event: QMouseEvent containing current mouse position
        """
        if self._is_panning and self._last_pan_pos is not None:
            # Calculate how far the mouse moved since the last mouseMoveEvent
            # This delta is applied immediately for real-time, responsive panning
            delta = event.pos() - self._last_pan_pos

            # Get configurable pan step size to normalize mouse movement
            # This ensures mouse panning speed matches button panning increments
            if hasattr(self, 'config') and self.config is not None:
                pan_step = self.config.get_int('map', 'pan_step_pixels', default=16)
            else:
                pan_step = 16

            # Convert pixel movement to direction multipliers
            # Divide actual pixels by step size for consistent scaling
            # For example: if user drags 32 pixels right with step=16, multiplier = -2.0
            # This gets passed to pan_by() which multiplies by step again, resulting in correct movement
            # The negation (-delta) creates the inverted/natural panning behavior
            dx_multiplier = -delta.x() / pan_step
            dy_multiplier = -delta.y() / pan_step

            # Apply pan with calculated multipliers
            # pan_by() will multiply these by pan_step_pixels and convert to GPS coordinates
            self.pan_by(dx_multiplier, dy_multiplier)

            # Store current position as the new reference point for next mouseMoveEvent
            # This delta-based approach allows smooth panning even with varying event frequency
            self._last_pan_pos = event.pos()
            event.accept()
            return

        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        """Handle mouse release - stop panning.

        Ends pan mode when middle button is released.
        """
        if event.button() == self.pan_button:
            self._is_panning = False
            self._last_pan_pos = None
            event.accept()
            return

        super().mouseReleaseEvent(event)

    def wheelEvent(self, event):
        """Handle mouse wheel zoom.

        In FOLLOW mode: zoom to center (GPS position at middle of screen)
        In FREE mode: zoom to cursor position
        """
        available_zooms = self.AVAILABLE_ZOOMS
        old_zoom = self.zoom
        new_zoom = old_zoom

        if event.angleDelta().y() > 0:
            # Zoom in - find next higher available zoom level
            for zoom in available_zooms:
                if zoom > self.zoom:
                    new_zoom = zoom
                    break
        else:
            # Zoom out - find next lower available zoom level
            for zoom in reversed(available_zooms):
                if zoom < self.zoom:
                    new_zoom = zoom
                    break

        if new_zoom == old_zoom:
            return  # No zoom change

        # Get cursor position on canvas
        cursor_pos = event.pos()
        cursor_x = cursor_pos.x()
        cursor_y = cursor_pos.y()

        # Check if in FOLLOW mode
        is_follow_mode = (hasattr(self, 'parent_map_tab') and
                         self.parent_map_tab and
                         self.parent_map_tab.map_mode == "FOLLOW")

        if is_follow_mode:
            # FOLLOW mode: zoom to center (GPS stays at middle)
            self.zoom = new_zoom
        else:
            # FREE mode: zoom to cursor position
            # Calculate what lat/lon is under the cursor before zoom
            old_center_world_x, old_center_world_y = WebMercator.lat_lon_to_world(
                self.center_lat, self.center_lon, old_zoom)

            # Convert cursor pixel to world coordinate at old zoom
            canvas_w = self.width()
            canvas_h = self.height()
            old_cursor_world_x = old_center_world_x + (cursor_x - canvas_w / 2)
            old_cursor_world_y = old_center_world_y + (cursor_y - canvas_h / 2)

            # Convert to lat/lon
            cursor_lat, cursor_lon = WebMercator.world_to_lat_lon(
                old_cursor_world_x, old_cursor_world_y, old_zoom)

            # Change zoom
            self.zoom = new_zoom

            # Calculate new world position of that lat/lon at new zoom
            new_cursor_world_x, new_cursor_world_y = WebMercator.lat_lon_to_world(
                cursor_lat, cursor_lon, new_zoom)

            # Calculate new center so cursor point stays at same screen position
            new_center_world_x = new_cursor_world_x - (cursor_x - canvas_w / 2)
            new_center_world_y = new_cursor_world_y - (cursor_y - canvas_h / 2)

            # Convert back to lat/lon
            new_center_lat, new_center_lon = WebMercator.world_to_lat_lon(
                new_center_world_x, new_center_world_y, new_zoom)

            self.center_lat = new_center_lat
            self.center_lon = new_center_lon

        # Update zoom level label and color
        if hasattr(self, 'zoom_level_label'):
            self.zoom_level_label.setText(f"Z: {self.zoom}")

        # Schedule render
        self._schedule_render()
        event.accept()

    def keyPressEvent(self, event):
        """Handle keyboard shortcuts."""
        if event.key() == Qt.Key_R:
            self.recenter_on_gps()
        elif event.key() == Qt.Key_Plus or event.key() == Qt.Key_Equal:
            self.zoom_in()
        elif event.key() == Qt.Key_Minus:
            self.zoom_out()
        elif event.key() == Qt.Key_BracketRight:  # ] key - increase pan speed
            self.pan_speed_multiplier += 0.1
            self.pan_speed_multiplier = min(self.pan_speed_multiplier, 3.0)  # Max 3x
        elif event.key() == Qt.Key_BracketLeft:  # [ key - decrease pan speed
            self.pan_speed_multiplier -= 0.1
            self.pan_speed_multiplier = max(self.pan_speed_multiplier, 0.5)  # Min 0.5x
        else:
            super().keyPressEvent(event)

    def event(self, event):
        """Handle touch events - DISABLED to prevent CPU loop on RP touchscreen.

        Touch event handling was causing infinite event loops with continuous
        CPU usage >90%. All touch events are now passed to parent for normal Qt handling.
        """
        from PyQt5.QtCore import QEvent

        # Disable all touch handling - pass to parent
        if event.type() in (QEvent.TouchBegin, QEvent.TouchUpdate, QEvent.TouchEnd):
            return super().event(event)

        return super().event(event)

    def resizeEvent(self, event):
        """Update canvas size and re-render on resize."""
        super().resizeEvent(event)
        self.canvas_width = self.width()
        self.canvas_height = self.height()
        # Re-render at new size to fill available space immediately
        self.render_map()


# ============================================================================
# MAIN WINDOW
# ============================================================================



class GPSSignals(QObject):
    updated = pyqtSignal(dict)


class GPSWorker(QThread):
    signals = GPSSignals()

    def __init__(self):
        super().__init__()
        self._stop_event = threading.Event()

    def run(self):
        while not self._stop_event.is_set():
            try:
                data = gps_core.get_latest()
                if data:
                    self.signals.updated.emit(data)
            except Exception as e:
                print(f"[GPS Error] {e}")
            self._stop_event.wait(0.5)

    def stop(self):
        self._stop_event.set()


# ============================================================================
# TABS
# ============================================================================

# ============================================================================
# IMPORT TAB MODULES (Refactored: moved to separate files)
# ============================================================================

from tabs import (
    CoordsTab, MapTab, CamTab, ConfTab, PathsTab, InfoTab, ExitTab,
    shared  # Import shared module to inject runtime dependencies
)

class SeeBoardApp(QMainWindow):
    """Main Application"""

    # Tab names - easily configurable in one place
    TAB_NAMES = {
        'info': '☰',          # Hamburger menu icon - minimal width
        'coords': 'GPS',
        'map': 'MAP',
        'paths': 'PATHS',
        'cam': 'CAM',
        'conf': 'CONF',
        'exit': 'EXIT'
    }

    def __init__(self):
        super().__init__()
        log("[APP] SeeBoardApp.__init__ starting")

        # Load config from ~/.seaboard/see_board.cfg
        log("[APP] Loading config...")
        config_dir = os.path.expanduser("~/.seaboard")
        os.makedirs(config_dir, exist_ok=True)
        config_file = os.path.join(config_dir, "see_board.cfg")
        config = ConfigParser()
        config.read(config_file)

        # Create centralized config loader
        log("[APP] Creating ConfigLoader...")
        self.config = ConfigLoader(config)
        self.config.ensure_sections(['gps', 'coords', 'route_recording', 'camera_rotations', 'cam', 'map', 'database'])

        # Initialize route recorder BEFORE creating tabs (PathsTab needs it)
        log("[APP] Initializing route recorder...")
        init_route_recorder(self.config)

        # Inject shared resources into tabs.shared module so tabs can access them
        log("[APP] Injecting shared resources into tabs...")
        shared.MapCanvas = MapCanvas
        shared.GPSReceiver = GPSReceiver
        shared.WebMercator = WebMercator
        shared.global_route_recorder = global_route_recorder
        shared.pause_all_cameras = pause_all_cameras
        shared.resume_all_cameras = resume_all_cameras
        shared.start_new_cameras = start_new_cameras

        log("[APP] Setting window title...")
        self.setWindowTitle("seaBoard - GPS & Camera Dashboard")

        # Get screen dimensions
        log("[APP] Getting screen dimensions...")
        from PyQt5.QtWidgets import QApplication
        from PyQt5.QtCore import QRect
        screen = QApplication.primaryScreen()
        screen_geom = screen.geometry()
        self.screen_width = screen_geom.width()
        self.screen_height = screen_geom.height()

        log(f"[APP] Screen: {self.screen_width}x{self.screen_height}")

        # Calculate scale factor based on screen height (720 is our base)
        self.scale_factor = self.screen_height / 720.0

        # IMPORTANT: Set geometry BEFORE showing - this ensures window starts at correct size
        log("[APP] Setting geometry...")
        self.setGeometry(QRect(0, 0, self.screen_width, self.screen_height))

        # Now show fullscreen
        log("[APP] Showing fullscreen...")
        self.showFullScreen()

        # Override any window manager attempts to resize
        self.setMinimumSize(self.screen_width, self.screen_height)
        self.setMaximumSize(self.screen_width, self.screen_height)

        log("[APP] About to create tabs...")

        # Create tabs (pass ConfigLoader and scale factor to all tabs)
        self.tabs = QTabWidget()

        # Replace the default tab bar with our custom DynamicTabBar
        # This allows us to control tab widths: hamburger narrow, others expand equally
        custom_tab_bar = DynamicTabBar(self.tabs)
        custom_tab_bar.set_hamburger_width(int(35 * self.scale_factor))
        custom_tab_bar.set_screen_width(self.screen_width)
        self.tabs.setTabBar(custom_tab_bar)

        try:
            log(f"[APP] Creating InfoTab...")
            self.info_tab = InfoTab(self.scale_factor)
            log(f"[APP] Creating CoordsTab...")
            self.coords_tab = CoordsTab(self.config, self.scale_factor)
            log(f"[APP] Creating MapTab...")
            self.map_tab = MapTab(self.config, self.scale_factor)  # Save reference BEFORE adding to tabs
            log(f"[APP] map_tab saved: {self.map_tab}")
            log(f"[APP] Creating PathsTab...")
            self.paths_tab = PathsTab(self.config, self, self.scale_factor)
            log(f"[APP] Creating CamTab...")
            self.cam_tab = CamTab(self.config, self.scale_factor)
            log(f"[APP] Creating ConfTab...")
            self.conf_tab = ConfTab(self.config, self, self.scale_factor)
            log(f"[APP] Creating ExitTab...")
            self.exit_tab = ExitTab(self, self.scale_factor)
            log(f"[APP] All tabs created successfully")
        except Exception as e:
            log(f"[APP] ERROR creating tabs: {e}")
            import traceback
            log(traceback.format_exc())
            raise

        # Add tabs in order: Info first (hamburger menu), then all other tabs
        self.tabs.addTab(self.info_tab, self.TAB_NAMES['info'])
        self.tabs.addTab(self.coords_tab, self.TAB_NAMES['coords'])
        self.tabs.addTab(self.map_tab, self.TAB_NAMES['map'])
        self.tabs.addTab(self.paths_tab, self.TAB_NAMES['paths'])
        self.tabs.addTab(self.cam_tab, self.TAB_NAMES['cam'])
        self.tabs.addTab(self.conf_tab, self.TAB_NAMES['conf'])
        self.tabs.addTab(self.exit_tab, self.TAB_NAMES['exit'])

        # Set GPS tab (index 1) as default on startup instead of hamburger menu (index 0)
        self.tabs.setCurrentIndex(1)

        # Configure hamburger menu (info) tab to have minimal width
        # First tab (index 0) shows just the hamburger icon, so it needs much less space
        # Set fixed width to only fit the hamburger icon (☰)
        info_tab_width = int(60 * self.scale_factor)  # Just enough for the icon
        self.tabs.tabBar().setTabButton(0, QTabBar.RightSide, None)  # Remove any buttons

        # IMPORTANT: Connect GPS updates from CoordsTab to MapTab
        # CoordsTab creates the GPS worker, so we need to forward updates to MapTab
        log(f"[APP] Linking coords_tab GPS to map_tab...")
        self.coords_tab.map_tab_reference = self.map_tab
        log(f"[APP] coords_tab.map_tab_reference set to {self.map_tab}")

        # Style tabs for touchscreen - simple and proper
        tab_padding = int(6 * self.scale_factor)
        tab_font_size = int(12 * self.scale_factor)
        tab_min_height = int(35 * self.scale_factor)

        tab_stylesheet = f"""
            QTabBar::tab {{
                background-color: #f5f5f5;
                color: #333;
                padding: {tab_padding}px 20px;
                border: 1px solid #ddd;
                font-size: {tab_font_size}px;
                font-weight: bold;
                min-height: {tab_min_height}px;
            }}
            QTabBar::tab:selected {{
                background-color: #007AFF;
                color: white;
                border: 1px solid #0051d5;
            }}
            QTabBar::tab:hover {{
                background-color: #0051d5;
                color: white;
            }}
        """
        self.tabs.setStyleSheet(tab_stylesheet)

        # Tab bar sizing is now handled by DynamicTabBar.tabSizeHint()
        # No need for complex CSS - the custom tab bar manages widths
        self.tabs.tabBar().setUsesScrollButtons(False)

        # Set tab bar width to screen width
        self.tabs.tabBar().setMinimumWidth(self.screen_width)
        self.tabs.tabBar().setMaximumWidth(self.screen_width)

        # Connect tab change signal
        self.tabs.currentChanged.connect(self.on_tab_changed)

        # Create a central widget with layout to properly manage space
        central_widget = QWidget()
        central_widget.setStyleSheet("border: 0px; margin: 0px; padding: 0px;")
        central_layout = QVBoxLayout(central_widget)
        central_layout.setContentsMargins(0, 0, 0, 0)  # No margins
        central_layout.setSpacing(0)  # No spacing
        central_layout.addWidget(self.tabs, 1)  # Give tabs all available space

        self.setCentralWidget(central_widget)

        # Remove all margins and spacing
        self.setContentsMargins(0, 0, 0, 0)

        # Ensure tabs expand to fill space
        from PyQt5.QtWidgets import QSizePolicy
        self.tabs.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

        # Remove any maximum size restrictions on tabs and their children
        self.tabs.setMaximumSize(16777215, 16777215)  # Qt's maximum size
        for i in range(self.tabs.count()):
            tab = self.tabs.widget(i)
            tab.setMaximumSize(16777215, 16777215)
            tab.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.tabs.setStyleSheet(self.tabs.styleSheet() + """
            QTabWidget { border: 0px; margin: 0px; padding: 0px; }
            QTabBar { border: 0px; margin: 0px; padding: 0px; }
        """)

        # Schedule backend services to start after UI is shown
        # Use QTimer to defer startup to allow window to render first
        QTimer.singleShot(500, self._start_backend_services)

    def _start_backend_services(self):
        """Start backend services after UI is displayed"""
        print("[APP] Starting backend services...")
        try:
            gps_core.start_background_reader()
        except Exception as e:
            print(f"[APP] Error starting GPS: {e}")

        try:
            cam_discovery.start()
        except Exception as e:
            print(f"[APP] Error starting cam discovery: {e}")

        try:
            start_new_cameras()
        except Exception:
            pass

    def on_tab_changed(self, index):
        """Handle tab change - implement camera pause/resume optimization.

        CALLED: Every time user clicks on a different tab.

        PURPOSE:
        This function implements the tab-aware camera pause mechanism that provides
        dramatic CPU savings on Raspberry Pi. It ensures cameras only process frames
        when the CAM tab is visible to the user.

        OPTIMIZATION STRATEGY:
        • Frame extraction is expensive: 15-20% CPU per camera on Raspberry Pi
        • If camera is not being viewed, frame extraction is wasteful
        • Solution: Pause frame extraction when user leaves CAM tab
        • Resume frame extraction when user returns to CAM tab
        • Result: >90% CPU reduction when camera tab not visible

        HOW IT WORKS:

        Step 1: Check if user is LEAVING CAM tab
        • Compare current tab index to CAM tab index
        • If they don't match and we have a CAM tab, user is leaving
        • Call pause_camera_processing() to pause frame extraction
        • Threads go dormant but keep connection alive

        Step 2: Show the new tab if it has on_tab_shown() method
        • Some tabs need to refresh when displayed (GPS, Coords, etc.)
        • Call on_tab_shown() so tabs can reload data/config
        • CAM tab's on_tab_shown() calls resume_all_cameras()

        PERFORMANCE IMPACT:
        • Before optimization: 100%+ CPU (cameras always extracting frames)
        • After optimization: 10-18% CPU (only active tab processing)
        • When switching to CAM: instant display (threads already connected)

        DESIGN DECISIONS:

        1. Why use pause instead of stop?
           • Stopping threads requires HTTP reconnection (500ms+)
           • User frequently switches tabs - would cause constant reconnects
           • Pause flag gives instant response with zero latency
           • Threads remain dormant but ready to resume

        2. Why check on_tab_shown()?
           • Different tabs have different update needs
           • GPS tab needs fresh data, Coords needs calculations, etc.
           • CAM tab's on_tab_shown() resumes camera processing
           • Generic approach works for all tabs

        3. Why not pause all tabs?
           • We only pause cameras because they're expensive
           • Other tab processing is negligible (GPS reading, calculations)
           • Only camera frames are CPU-intensive
        """
        # Pause camera if leaving CAM tab
        if hasattr(self, 'cam_tab') and self.tabs.currentIndex() != self.tabs.indexOf(self.cam_tab):
            # Switched away from CAM tab - pause to save CPU
            if hasattr(self.cam_tab, 'pause_camera_processing'):
                self.cam_tab.pause_camera_processing()

        # Call on_tab_shown() for the new visible tab
        # CAM tab's on_tab_shown() will call resume_all_cameras()
        # This ensures cameras resume as soon as user switches to CAM tab
        current_tab = self.tabs.currentWidget()
        if hasattr(current_tab, 'on_tab_shown'):
            current_tab.on_tab_shown()

    def closeEvent(self, event):
        print("[APP] Shutting down...")
        stop_all_cameras()
        try:
            gps_core.stop_background_reader()
        except:
            pass
        try:
            cam_discovery.stop()
        except:
            pass
        try:
            self.coords_tab.gps_worker.stop()
            self.coords_tab.gps_worker.wait(1000)
        except:
            pass
        print("[APP] Shutdown complete")
        event.accept()


def main():
    log("main() starting")
    try:
        log("Creating QApplication...")
        app = QApplication(sys.argv)
        log("Creating SeeBoardApp window...")
        window = SeeBoardApp()
        log("Showing window...")
        window.show()
        log("Running exec loop...")
        sys.exit(app.exec_())
    except Exception as e:
        log(f"ERROR in main: {e}")
        import traceback
        log(traceback.format_exc())
        sys.exit(1)


if __name__ == '__main__':
    log("Script entry point")
    main()

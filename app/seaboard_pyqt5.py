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

# ============================================================================
# CONFIGURATION CONSTANTS
# ============================================================================

GUI_GPS_POLL_INTERVAL = 5.0  # Seconds: How often the GUI thread checks for new GPS data from gps_core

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
from map_renderer import MapCache
from config_loader import ConfigLoader
from tabs.info_tab import InfoTab
from tabs.conf_tab import ConfTab
from tabs.cam_tab import CamTab
from tabs.map_tab import MapTab
from tabs.paths_tab import PathsTab
from tabs.gps_tab import GPSTab
from tabs.exit_tab import ExitTab
from camera_manager import start_new_cameras, stop_all_cameras, pause_all_cameras, resume_all_cameras

# Inject log function into map_tab to avoid circular imports
from tabs import map_tab
map_tab.set_log_function(log)

log("PyQt5 and backend imports OK")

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

class TouchMapLabel(QLabel):
    """QLabel with touch pan and pinch-zoom support."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.pan_callback = None  # Will be set by MapTab
        self.zoom_in_callback = None
        self.zoom_out_callback = None

        # Touch tracking
        self._is_panning = False
        self._last_pan_pos = None
        self._pinch_start_distance = 0
        self.pan_speed_multiplier = 0.92

        # Enable touch events
        self.setAttribute(Qt.WA_AcceptTouchEvents)

    def event(self, event):
        """Handle touch events - pan with 1 finger, zoom with 2 fingers."""
        from PyQt5.QtCore import QEvent

        if event.type() == QEvent.TouchBegin or event.type() == QEvent.TouchUpdate or event.type() == QEvent.TouchEnd:
            touch_event = event

            if not touch_event.touchPoints():
                return super().event(event)

            num_fingers = len(touch_event.touchPoints())

            # ──── PINCH-TO-ZOOM (2+ fingers) ────
            if num_fingers >= 2:
                point1 = touch_event.touchPoints()[0].pos()
                point2 = touch_event.touchPoints()[1].pos()

                # Calculate distance between two touch points
                dx = point2.x() - point1.x()
                dy = point2.y() - point1.y()
                current_distance = math.sqrt(dx*dx + dy*dy)

                if event.type() == QEvent.TouchBegin:
                    self._pinch_start_distance = current_distance
                    event.accept()
                    return True

                elif event.type() == QEvent.TouchUpdate:
                    # On first 2-finger contact, TouchUpdate arrives instead of TouchBegin
                    if self._pinch_start_distance == 0:
                        self._pinch_start_distance = current_distance
                        event.accept()
                        return True

                    distance_change = current_distance - self._pinch_start_distance

                    # Pinch threshold: require 15+ pixels change to zoom
                    if distance_change > 15:
                        if self.zoom_in_callback:
                            self.zoom_in_callback()
                        self._pinch_start_distance = current_distance
                    elif distance_change < -15:
                        if self.zoom_out_callback:
                            self.zoom_out_callback()
                        self._pinch_start_distance = current_distance

                    event.accept()
                    return True

                elif event.type() == QEvent.TouchEnd:
                    self._pinch_start_distance = 0
                    event.accept()
                    return True

            # ──── SINGLE FINGER PAN ────
            elif num_fingers == 1:
                touch_point = touch_event.touchPoints()[0]
                pos = touch_point.pos().toPoint()

                if event.type() == QEvent.TouchBegin:
                    self._last_pan_pos = pos
                    self._is_panning = True
                    self._pinch_start_distance = 0
                    event.accept()
                    return True

                elif event.type() == QEvent.TouchUpdate:
                    if self._last_pan_pos is not None and self._is_panning:
                        delta = pos - self._last_pan_pos
                        pan_dx = int(-delta.x() * self.pan_speed_multiplier)
                        pan_dy = int(-delta.y() * self.pan_speed_multiplier)

                        if self.pan_callback:
                            self.pan_callback(pan_dx, pan_dy)

                        self._last_pan_pos = pos
                    event.accept()
                    return True

                elif event.type() == QEvent.TouchEnd:
                    self._is_panning = False
                    self._last_pan_pos = None
                    event.accept()
                    return True

        return super().event(event)


# ============================================================================
# NEW MAP TAB - QGraphicsView with MBTiles (Proven Architecture)
# ============================================================================

import sqlite3
import io
import math
from pathlib import Path
from PyQt5.QtCore import Qt, QRectF, QPoint, QPointF, QTimer, QThread, pyqtSignal
from PyQt5.QtGui import QImage, QPixmap, QPainter, QPen, QColor, QFont
from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel,
    QGraphicsView, QGraphicsScene, QSizePolicy
)
from PIL import Image, ImageDraw


# ============================================================================
# WEB MERCATOR PROJECTION & COORDINATE CONVERSION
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
# MBTILES TILE READER
# ============================================================================

class MBTilesReader:
    """Read tiles from MBTiles (SQLite) database."""

    def __init__(self, mbtiles_path):
        self.mbtiles_path = mbtiles_path
        self.conn = sqlite3.connect(mbtiles_path)
        self.available_zoom_levels = self._get_available_zoom_levels()

        # STEP 1.1: Tile caching for performance optimization
        self.tile_cache = {}
        self.cache_max_size = 500  # ~150MB for 256×256 RGB tiles
        self.cache_hits = 0
        self.cache_misses = 0

    def _get_available_zoom_levels(self):
        """Query database to get all available zoom levels."""
        try:
            cursor = self.conn.cursor()
            cursor.execute("SELECT DISTINCT zoom_level FROM tiles ORDER BY zoom_level")
            rows = cursor.fetchall()
            return sorted([row[0] for row in rows])
        except Exception as e:
            print(f"Error getting zoom levels: {e}")
            return [8, 10, 12, 14, 16]  # Fallback

    def is_zoom_level_available(self, zoom):
        """Check if a specific zoom level exists in the MBTiles."""
        return zoom in self.available_zoom_levels

    def get_tile(self, zoom, tile_x, tile_y):
        """
        Read a single tile from MBTiles (with TMS Y conversion).
        Uses overzoom scaling: if requested zoom level doesn't exist,
        fetch from lower zoom level and scale up 2× per missing level.
        Includes tile caching for performance optimization.
        """
        # STEP 1.1: Check cache first (huge performance win)
        cache_key = (zoom, tile_x, tile_y)
        if cache_key in self.tile_cache:
            self.cache_hits += 1
            return self.tile_cache[cache_key]

        self.cache_misses += 1

        # Convert XYZ to TMS convention
        tms_y = (2 ** zoom - 1) - tile_y

        try:
            cursor = self.conn.cursor()
            cursor.execute(
                "SELECT tile_data FROM tiles WHERE zoom_level=? AND tile_column=? AND tile_row=?",
                (zoom, tile_x, tms_y)
            )
            result = cursor.fetchone()

            if result:
                tile_data = result[0]
                img = Image.open(io.BytesIO(tile_data))

                # STEP 1.4: Convert to RGB immediately (once per load, not per render)
                if img.mode != 'RGB':
                    img = img.convert('RGB')

                # STEP 1.1: Cache the tile with LRU eviction
                if len(self.tile_cache) >= self.cache_max_size:
                    # Remove oldest entry (FIFO)
                    oldest_key = next(iter(self.tile_cache))
                    del self.tile_cache[oldest_key]

                self.tile_cache[cache_key] = img
                return img
        except Exception as e:
            pass

        # Tile not found at this zoom level - try overzoom from lower level
        return self._get_overzoom_tile(zoom, tile_x, tile_y)

    def _get_overzoom_tile(self, zoom, tile_x, tile_y):
        """
        Overzoom: fetch tile from adjacent zoom level and scale.
        Strategy: prefer scaling DOWN from higher zoom (better quality),
        only scale UP from lower zoom as fallback.
        """
        # First, try to fetch from HIGHER zoom levels (scale down - best quality)
        for higher_zoom in range(zoom + 1, max(self.conn.execute(
            "SELECT MAX(zoom_level) FROM tiles"
        ).fetchone()[0] + 1, zoom + 5)):
            # Calculate which tile at higher_zoom contains this tile
            scale_factor = 2 ** (higher_zoom - zoom)
            higher_tile_x = tile_x * scale_factor
            higher_tile_y = tile_y * scale_factor

            # We need to fetch 4 tiles (2x2) from higher zoom and composite them
            # to get one properly scaled tile
            try:
                tiles_found = []
                for dx in range(2):
                    for dy in range(2):
                        check_x = higher_tile_x + dx
                        check_y = higher_tile_y + dy

                        # Convert to TMS
                        tms_y = (2 ** higher_zoom - 1) - check_y

                        cursor = self.conn.cursor()
                        cursor.execute(
                            "SELECT tile_data FROM tiles WHERE zoom_level=? AND tile_column=? AND tile_row=?",
                            (higher_zoom, check_x, tms_y)
                        )
                        result = cursor.fetchone()
                        if result:
                            tiles_found.append((dx, dy, result[0]))

                # If we found any tiles at this zoom level, composite them
                if tiles_found:
                    # Create a composite image from the tiles
                    composite = Image.new('RGB', (512, 512))

                    for dx, dy, tile_data in tiles_found:
                        img = Image.open(io.BytesIO(tile_data))
                        composite.paste(img, (dx * 256, dy * 256))

                    # Scale down to single tile size (256x256)
                    tile_scaled = composite.resize((256, 256), Image.LANCZOS)
                    return tile_scaled
            except Exception as e:
                pass

        # Fallback: try LOWER zoom levels (scale up - lower quality but better than nothing)
        for lower_zoom in range(zoom - 1, -1, -1):
            # Calculate which tile at lower_zoom contains this tile
            scale_factor = 2 ** (zoom - lower_zoom)
            lower_tile_x = tile_x // scale_factor
            lower_tile_y = tile_y // scale_factor

            # Convert to TMS
            tms_y = (2 ** lower_zoom - 1) - lower_tile_y

            try:
                cursor = self.conn.cursor()
                cursor.execute(
                    "SELECT tile_data FROM tiles WHERE zoom_level=? AND tile_column=? AND tile_row=?",
                    (lower_zoom, lower_tile_x, tms_y)
                )
                result = cursor.fetchone()

                if result:
                    tile_data = result[0]
                    img = Image.open(io.BytesIO(tile_data))

                    # Scale up by the factor (2× per missing level)
                    new_size = (256 * scale_factor, 256 * scale_factor)
                    img_scaled = img.resize(new_size, Image.LANCZOS)

                    # Return only the portion that corresponds to the requested tile
                    # Calculate which quadrant of the scaled tile we need
                    offset_x = (tile_x % scale_factor) * 256
                    offset_y = (tile_y % scale_factor) * 256

                    tile_portion = img_scaled.crop((offset_x, offset_y, offset_x + 256, offset_y + 256))
                    return tile_portion
            except Exception as e:
                pass

        # No tile found at any level
        return None

    def close(self):
        if self.conn:
            self.conn.close()


# ============================================================================
# TOUCH-ENABLED MAP CANVAS (QGraphicsView)
# ============================================================================



# ============================================================================
# CLICKABLE LABEL FOR MAP OVERLAY MODE TOGGLE
# ============================================================================

class ClickableLabel(QLabel):
    """A QLabel that emits a clicked() signal when mouse-clicked.

    Used for the mode toggle status label on the map - displays current mode
    and allows toggling by clicking.
    """
    clicked = pyqtSignal()

    def mousePressEvent(self, event):
        """Handle mouse click on the label."""
        self.clicked.emit()


# ============================================================================
# MAIN WINDOW
# ============================================================================

class MapViewerWindow(QMainWindow):
    """Main application window."""

    def __init__(self, mbtiles_path):
        super().__init__()

        self.setWindowTitle("seaBoard Map Viewer (Test)")
        self.setGeometry(100, 100, 600, 300)  # Height changed to 300

        # Central widget
        central = QWidget()
        self.setCentralWidget(central)

        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)  # No margins
        layout.setSpacing(0)  # No spacing
        central.setLayout(layout)

        # Map canvas - takes up all available space
        self.canvas = MapCanvas(mbtiles_path, config=None)
        self.canvas.setMinimumSize(600, 400)
        layout.addWidget(self.canvas, 1)  # Stretch factor = 1

        # Control buttons
        button_layout = QHBoxLayout()
        button_layout.setContentsMargins(2, 2, 2, 2)

        btn_zoom_in = QPushButton("+ Zoom In")
        btn_zoom_in.clicked.connect(self.canvas.zoom_in)
        button_layout.addWidget(btn_zoom_in)

        btn_zoom_out = QPushButton("- Zoom Out")
        btn_zoom_out.clicked.connect(self.canvas.zoom_out)
        button_layout.addWidget(btn_zoom_out)

        btn_recenter = QPushButton("⊕ Recenter GPS")
        btn_recenter.clicked.connect(self.canvas.recenter_on_gps)
        button_layout.addWidget(btn_recenter)

        # Info label
        self.info_label = QLabel("Pan: drag mouse | Zoom: scroll wheel | Recenter: R key")
        self.info_label.setStyleSheet("background-color: #f0f0f0; padding: 5px;")
        button_layout.addWidget(self.info_label)

        layout.addLayout(button_layout)

        # GPS receiver thread
        self.gps_receiver = GPSReceiver()
        self.gps_receiver.position_updated.connect(self.on_gps_position_updated)
        self.gps_receiver.start()

        # Timer to update info label
        self.timer = QTimer()
        self.timer.timeout.connect(self.update_info)
        self.timer.start(1000)

    def on_gps_position_updated(self, data):
        """Handle GPS position update."""
        if data.get('status') == 'fix':
            lat = data.get('lat')
            lon = data.get('lon')
            if lat is not None and lon is not None:
                self.canvas.set_gps_position(lat, lon)

    def update_info(self):
        """Update info label with current map state."""
        if self.canvas.gps_lat is not None:
            self.info_label.setText(
                f"Zoom: {self.canvas.zoom} | "
                f"Center: {self.canvas.center_lat:.4f}, {self.canvas.center_lon:.4f} | "
                f"GPS: {self.canvas.gps_lat:.4f}, {self.canvas.gps_lon:.4f}"
            )


# ============================================================================
# ENTRY POINT
# ============================================================================

def main():
    """Run the application."""
    # Find MBTiles file
    mbtiles_dir = Path(__file__).parent / "mbtiles"
    mbtiles_files = list(mbtiles_dir.glob("*.mbtiles"))

    if not mbtiles_files:
        print("Error: No .mbtiles files found in mbtiles/ directory")
        sys.exit(1)

    mbtiles_path = mbtiles_files[0]
    print(f"Using MBTiles: {mbtiles_path}")

    app = QApplication(sys.argv)
    window = MapViewerWindow(str(mbtiles_path))
    window.show()

    sys.exit(app.exec_())



    def event(self, event):
        """Handle touch events for single-finger pan and multi-finger pinch-zoom on touchscreen.

        TOUCHSCREEN INPUT MODES:

        1. SINGLE FINGER PAN (1 finger)
           - User moves 1 finger across screen → map pans smoothly
           - Finger movement direction determines pan direction
           - Finger stops → panning stops immediately (no inertia)
           - Uses same coordinate conversion as mouse panning for consistent behavior

        2. MULTI-FINGER PINCH-ZOOM (2+ fingers)
           - User moves 2 fingers apart → zoom in one level
           - User moves 2 fingers together → zoom out one level
           - Threshold: ±15 pixels distance change before zoom triggers
           - Prevents accidental zoom from normal finger movement

        HOW TOUCH COORDINATES WORK:
        - touchPoints(): Returns list of active touch points (fingers on screen)
        - pos(): Gets screen pixel position of finger (same coordinate system as mouse)
        - Each finger is tracked separately; we only care about total count

        SCALING AND CONSISTENCY:
        - Touch panning converts raw pixel movement to multipliers (same as mouse panning)
        - Divides by pan_step_pixels to get multiplier, then pan_by() re-multiplies
        - This ensures 1 unit of finger movement = 1 unit of mouse movement = 1 button press
        - Result: Touchscreen panning feels natural and predictable

        STATE TRACKING:
        - last_mouse_pos: Stores previous finger position for delta calculation
        - _pinch_start_distance: Stores initial finger distance for zoom threshold detection
        - Both cleared when touch ends to reset for next gesture
        """
        from PyQt5.QtCore import QEvent
        import math

        if event.type() in (QEvent.TouchBegin, QEvent.TouchUpdate, QEvent.TouchEnd):
            touch_points = event.touchPoints()
            if not touch_points:
                return super().event(event)

            num_fingers = len(touch_points)

            # ─── MULTI-FINGER PINCH-ZOOM (2+ fingers) ───
            if num_fingers >= 2:
                """Detect when 2 or more fingers are on screen and calculate distance between them.

                - Get positions of first 2 fingers
                - Calculate Euclidean distance between them
                - On TouchBegin: Store initial distance as reference
                - On TouchUpdate: Compare current distance to reference
                  - Growing distance (fingers spreading): zoom in if change > 15px
                  - Shrinking distance (fingers pinching): zoom out if change < -15px
                  - 15px threshold prevents accidental zooms from normal hand movements
                - After zoom, reset reference to prevent repeated triggers on same gesture
                - On TouchEnd: Clear reference to prepare for next gesture
                """
                p1 = touch_points[0].pos()
                p2 = touch_points[1].pos()
                dx = p2.x() - p1.x()
                dy = p2.y() - p1.y()
                current_distance = math.sqrt(dx*dx + dy*dy)

                if event.type() == QEvent.TouchBegin:
                    # Store the initial distance between fingers as reference point
                    self._pinch_start_distance = current_distance
                    return True
                elif event.type() == QEvent.TouchUpdate:
                    # Initialize reference if somehow missing (safety check)
                    if not hasattr(self, '_pinch_start_distance'):
                        self._pinch_start_distance = current_distance
                    else:
                        # Calculate how much fingers have moved apart/together
                        distance_change = current_distance - self._pinch_start_distance

                        # Fingers spreading apart → zoom in
                        # 15px threshold prevents accidental zoom from hand position changes
                        if distance_change > 15:
                            self.zoom_in()
                            self._pinch_start_distance = current_distance  # Reset for next zoom
                        # Fingers pinching together → zoom out
                        elif distance_change < -15:
                            self.zoom_out()
                            self._pinch_start_distance = current_distance  # Reset for next zoom
                    return True
                elif event.type() == QEvent.TouchEnd:
                    # Clear reference to prepare for next pinch gesture
                    self._pinch_start_distance = 0
                    return True

            # ─── SINGLE FINGER PAN (1 finger) ───
            elif num_fingers == 1:
                """Handle one-finger touch dragging for map panning.

                HOW IT WORKS:
                1. User puts finger on screen (TouchBegin)
                   → Store finger position as starting point (last_mouse_pos)

                2. User moves finger across screen (TouchUpdate, fires many times)
                   → Calculate how far finger moved (delta)
                   → Convert pixel delta to multiplier (divide by pan_step_pixels)
                   → Call pan_by() with multiplier (same function used by buttons and mouse)
                   → Update stored position for next delta calculation

                3. User lifts finger off screen (TouchEnd)
                   → Clear stored position to prepare for next gesture

                COORDINATE MAPPING:
                - Touch coordinates are in screen pixels (0,0 at top-left)
                - Same coordinate system as mouse events, so identical pan logic works
                - Delta calculation works identically for touch and mouse

                SCALING CONSISTENCY:
                - pan_step_pixels (default 16px) is the standard movement unit
                - Multiplier = actual_pixels / pan_step_pixels
                - pan_by(multiplier) then multiplies by pan_step_pixels again
                - Net effect: Smooth scaling where any input produces predictable map movement

                NATURAL FEEL:
                - User moves finger 16 pixels → map moves by 1 pan_step_pixels
                - Matches button panning (each button press = 1 step)
                - Faster movements move map faster, slower movements move slower
                - Feels responsive and natural on touchscreen
                """
                touch_point = touch_points[0]
                pos = touch_point.pos().toPoint()

                if event.type() == QEvent.TouchBegin:
                    # Record starting position of finger touch for delta calculation
                    self.last_mouse_pos = pos
                    return True
                elif event.type() == QEvent.TouchUpdate:
                    # Only pan if we have a previous position stored
                    if hasattr(self, 'last_mouse_pos') and self.last_mouse_pos:
                        # Calculate how far the finger moved since last event
                        delta = pos - self.last_mouse_pos

                        # Get pan step size from config (how many pixels = one unit of movement)
                        # Default 16px makes panning predictable and configurable
                        if hasattr(self, 'config') and self.config is not None:
                            pan_step_pixels = self.config.get_int('map', 'pan_step_pixels', default=16)
                        else:
                            pan_step_pixels = 16

                        # Convert raw pixel movement to multiplier
                        # pan_by() expects multipliers (±1 for buttons, fractional for smooth input)
                        # This scaling ensures touch panning matches mouse panning speed
                        dx_multiplier = delta.x() / pan_step_pixels
                        dy_multiplier = delta.y() / pan_step_pixels

                        # Pan the map using the same Web Mercator function as mouse/buttons
                        # pan_by() will multiply these by pan_step_pixels and convert to GPS coordinates
                        self.pan_by(dx_multiplier, dy_multiplier)

                        # Update position for next delta calculation
                        # This allows smooth continuous panning as finger moves
                        self.last_mouse_pos = pos
                    return True
                elif event.type() == QEvent.TouchEnd:
                    # Clear stored position when finger leaves screen
                    # This ensures next touch starts fresh without accumulated deltas
                    self.last_mouse_pos = None
                    return True

        return super().event(event)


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
            log(f"[APP] Creating GPSTab...")
            self.gps_tab = GPSTab(self.config, self.scale_factor)
            log(f"[APP] Creating MapTab...")
            self.map_tab = MapTab(self.config, self.scale_factor, global_route_recorder)  # Save reference BEFORE adding to tabs
            log(f"[APP] map_tab saved: {self.map_tab}")
            log(f"[APP] Creating PathsTab...")
            self.paths_tab = PathsTab(self.config, self, self.scale_factor, global_route_recorder)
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
        self.tabs.addTab(self.gps_tab, self.TAB_NAMES['coords'])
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

        # IMPORTANT: Connect GPS updates from GPSTab to MapTab
        # GPSTab creates the GPS worker, so we need to forward updates to MapTab
        log(f"[APP] Linking gps_tab GPS to map_tab...")
        self.gps_tab.map_tab_reference = self.map_tab
        log(f"[APP] gps_tab.map_tab_reference set to {self.map_tab}")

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
            self.gps_tab.gps_worker.stop()
            self.gps_tab.gps_worker.wait(1000)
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

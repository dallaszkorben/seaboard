# -*- coding: utf-8 -*-
"""
MAP TAB - Interactive marine navigation chart

PURPOSE:
--------
This module contains the MapTab class and all supporting classes (MapCanvas,
WebMercator, MBTilesReader, MapRenderer, ClickableLabel) for interactive
map display centered on GPS position with recorded navigation paths and
real-time GPS tracking.
"""

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QGridLayout,
    QGraphicsView, QGraphicsScene, QGraphicsPixmapItem, QTabBar, QMainWindow
)
from PyQt5.QtCore import Qt, pyqtSignal, QObject, QThread, QTimer, QRectF, QPoint, QPointF, QEvent, QSize
from PyQt5.QtGui import QFont, QColor, QImage, QPixmap, QPen, QPalette

from PIL import Image, ImageDraw
import io
from pathlib import Path
import threading
import math
import sqlite3
import logging

logger = logging.getLogger(__name__)

import map_generator
from map_renderer import MapCache

# ============================================================================
# CONFIGURATION CONSTANTS
# ============================================================================

DEFAULT_PAN_STEP_PIXELS = 30  # Default pixels moved per pan button click or unit of mouse movement

# Default map center position (Malmö, Sweden)
DEFAULT_CENTER_LAT = 56.161200
DEFAULT_CENTER_LON = 15.586900

# ============================================================================
# ZOOM LEVEL GENERATION CONFIGURATION
# ============================================================================

# PURPOSE: Enable/disable generation of missing zoom levels via overzoom
# WHY: Allows flexible zoom behavior:
#   - True: Smooth zooming with all intermediate levels (more CPU cost)
#   - False: Only use zoom levels from database (discrete steps, less CPU)
# WHEN: Evaluated during MapCanvas initialization
# SERVES: User choice between smooth zoom or performance
ZOOM_LEVEL_GENERATE_MISSING_INNER_LEVELS = True

# PURPOSE: Lower bound for zoom level generation (if GENERATE_MISSING_INNER_LEVELS=True)
# WHY: User can extend zooming below the minimum DB level if desired
# VALUE: Integer (0-20) or None to use DB minimum
# WHEN: Combined with DB zoom levels to calculate AVAILABLE_ZOOMS
# SERVES: Allows configurable lower zoom boundary
# NOTE: If this value is LOWER than DB minimum, DB minimum is used instead
ZOOM_LEVEL_GENERATE_LOWEST_LEVEL = 8

# PURPOSE: Upper bound for zoom level generation (if GENERATE_MISSING_INNER_LEVELS=True)
# WHY: User can extend zooming above the maximum DB level if desired
# VALUE: Integer (0-20) or None to use DB maximum
# WHEN: Combined with DB zoom levels to calculate AVAILABLE_ZOOMS
# SERVES: Allows configurable upper zoom boundary
# NOTE: If this value is HIGHER than DB maximum, DB maximum is used instead (no upscaling beyond DB max)
ZOOM_LEVEL_GENERATE_HIGHEST_LEVEL = 18

# ============================================================================
# DEFAULT GPS POSITION (Used as fallback until first GPS fix)
# ============================================================================

# PURPOSE: Default map center when GPS has not yet acquired a fix
# PURPOSE: Default map center latitude when GPS has not yet acquired a fix
# WHY: App needs an initial position to display, can't use None
# VALUE: Latitude for Malmö, Sweden (Baltic Sea region)
# WHEN: Used during app startup and before first GPS update
# SERVES: Fallback display position, gets overwritten when GPS connects
# NOTE: Updated immediately by on_gps_update() when real GPS data arrives
DEFAULT_GPS_LAT = 56.1612

# PURPOSE: Default map center longitude when GPS has not yet acquired a fix
# WHY: App needs an initial position to display, can't use None
# VALUE: Longitude for Malmö, Sweden (Baltic Sea region)
# WHEN: Used during app startup and before first GPS update
# SERVES: Fallback display position, gets overwritten when GPS connects
# NOTE: Updated immediately by on_gps_update() when real GPS data arrives
DEFAULT_GPS_LON = 15.5869
# WHY: User needs a sensible starting zoom that shows regional detail
# VALUE: Zoom level 12 shows ~5km per screen on Baltic Sea (good for navigation)
# WHEN: Used during MapCanvas initialization
# SERVES: Starting zoom level before user zooms in/out
DEFAULT_INITIAL_ZOOM = 12

# PURPOSE: Default canvas width in pixels
# WHY: Map needs initial rendering size for tile calculations
# VALUE: 600px width is used for initial map rendering
# WHEN: Used during MapCanvas.__init__() for canvas dimensions
# SERVES: Initial map render canvas size (gets updated when window resizes)
DEFAULT_CANVAS_WIDTH = 600

# PURPOSE: Default canvas height in pixels
# WHY: Map needs initial rendering size for tile calculations
# VALUE: 400px height is used for initial map rendering
# WHEN: Used during MapCanvas.__init__() for canvas dimensions
# SERVES: Initial map render canvas size (gets updated when window resizes)
DEFAULT_CANVAS_HEIGHT = 400

# ============================================================================
# MAP INTERACTION TUNING PARAMETERS
# ============================================================================

# PURPOSE: Speed multiplier for touch/mouse panning
# WHY: Fine-tune panning speed for natural feel with rendering lag
# VALUE: 0.92 = 92% of full speed (slightly damped for smooth feel)
# WHEN: Applied when calculating pan movements from mouse/touch input
# SERVES: User input response tuning
MOUSE_PAN_SPEED_MULTIPLIER = 0.92

# PURPOSE: Minimum time between consecutive zoom operations
# WHY: Prevents rapid zoom queue buildup from button mashing
# VALUE: 300ms (3.3 FPS max for zoom operations)
# WHEN: Checked before allowing zoom_in() or zoom_out() to proceed
# SERVES: Prevents CPU overload from rapid zoom clicks
ZOOM_COOLDOWN_MS = 300

# PURPOSE: Maximum tile cache size
# WHY: Balance between rendering speed and memory usage
# VALUE: 500 tiles (~150MB for 256×256 RGB tiles)
# WHEN: Used to limit LRU (Least Recently Used) tile cache
# SERVES: Performance tuning - more tiles = faster zoom/pan, more RAM used
MAX_TILE_CACHE_SIZE = 500

# PURPOSE: Button overlay size in pixels
# WHY: Controls zoom/pan button dimensions in map corner
# VALUE: 50×50px buttons (readable but not too large)
# WHEN: Used when creating zoom and pan button overlays
# SERVES: UI sizing for touch-friendly map controls
BUTTON_OVERLAY_SIZE = 50

# PURPOSE: Time interval for recording GPS path points
# WHY: Balance between path detail and database size
# VALUE: 15 seconds (record 1 point every 15 seconds while recording)
# WHEN: Used as timer interval when route recording is active
# SERVES: GPS path sampling rate during recording
RECORDING_TIME_INTERVAL_SECONDS = 15

def _find_mbtiles_path():
    """Find mbtiles file in correct location.

    PURPOSE: Centralized mbtiles path resolution
    WHEN: Called from MapTab and test code
    SERVES: Single source of truth for mbtiles location

    Returns absolute path to mbtiles file, or None if not found.
    """
    # From tabs/map_tab.py, navigate: tabs → app → seaboard → mbtiles
    mbtiles_dir = Path(__file__).parent.parent.parent / "mbtiles"

    if mbtiles_dir.exists():
        mbtiles_files = list(mbtiles_dir.glob("*.mbtiles"))
        if mbtiles_files:
            return str(mbtiles_files[0])

    # Fallback: try home directory
    fallback_dir = Path.home() / "Projects/seaboard/mbtiles"
    if fallback_dir.exists():
        mbtiles_files = list(fallback_dir.glob("*.mbtiles"))
        if mbtiles_files:
            return str(mbtiles_files[0])

    return None

class MapCanvas(QGraphicsView):
    """
    PyQt5 Map Viewer using QGraphicsView (proven architecture).

    Pan: Middle mouse button drag
    Zoom: Mouse wheel or +/- buttons
    Recenter: R key
    """

    def __init__(self, mbtiles_path, config=None, route_recorder=None):
        super().__init__()

        # Store config for accessing pan_step_pixels and other settings
        self.config = config
        self.route_recorder = route_recorder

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

        # Calculate AVAILABLE_ZOOMS based on configuration and database
        # This replaces the hardcoded [8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18]
        self.AVAILABLE_ZOOMS = self._calculate_available_zooms()

        # Map state
        self.zoom = DEFAULT_INITIAL_ZOOM
        self.center_lat = DEFAULT_CENTER_LAT
        self.center_lon = DEFAULT_CENTER_LON
        self.canvas_width = DEFAULT_CANVAS_WIDTH
        self.canvas_height = DEFAULT_CANVAS_HEIGHT

        # GPS position
        self.gps_lat = None
        self.gps_lon = None

        # Scene pixmap item
        self._pixmap_item = None

        # Pan/zoom settings
        self.pan_button = Qt.MiddleButton
        self.pan_speed_multiplier = MOUSE_PAN_SPEED_MULTIPLIER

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

        # Zoom cooldown to prevent rapid repeated zooms from causing excessive renders
        # 300ms is the minimum time between allowed zoom operations (3.3 FPS max for zoom).
        self._last_zoom_time = 0
        self._zoom_cooldown_ms = ZOOM_COOLDOWN_MS

        # Display settings
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        # Create overlay zoom buttons
        self._create_zoom_overlay_buttons()

        # Initial render
        self.render_map()

    def _calculate_available_zooms(self):
        """Calculate available zoom levels based on configuration and database.

        PURPOSE: Dynamically determine which zoom levels are available based on:
          1. Actual zoom levels in MBTiles database
          2. Configuration settings for missing level generation
          3. User-defined zoom boundaries

        WHY: Replaces hardcoded AVAILABLE_ZOOMS list, allows flexible zoom behavior

        CONFIGURATION FLAGS:
        - ZOOM_LEVEL_GENERATE_MISSING_INNER_LEVELS: Enable/disable overzoom generation
        - ZOOM_LEVEL_GENERATE_LOWEST_LEVEL: Lower boundary for generated levels
        - ZOOM_LEVEL_GENERATE_HIGHEST_LEVEL: Upper boundary for generated levels

        RETURNS: list of integers representing available zoom levels in ascending order

        ALGORITHM:
        ═════════════════════════════════════════════════════════════════════════════

        IF ZOOM_LEVEL_GENERATE_MISSING_INNER_LEVELS == False:
            → Return ONLY database zoom levels (no generation)
            → Example: DB=[8,10,12,14,16] → Result=[8,10,12,14,16]

        IF ZOOM_LEVEL_GENERATE_MISSING_INNER_LEVELS == True:
            → Determine effective bounds:
              • effective_min = max(GENERATE_LOWEST_LEVEL, DB_min) if GENERATE_LOWEST_LEVEL set
              • effective_max = min(GENERATE_HIGHEST_LEVEL, DB_max) if GENERATE_HIGHEST_LEVEL set

            → Generate continuous range from effective_min to effective_max
            → Fill in gaps between DB levels via overzoom

            → Example 1 (extend range):
              Config: GENERATE_LOWEST_LEVEL=8, GENERATE_HIGHEST_LEVEL=18
              DB: [10, 11, 15]
              Result: [8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18]

            → Example 2 (config within DB range):
              Config: GENERATE_LOWEST_LEVEL=11, GENERATE_HIGHEST_LEVEL=15
              DB: [10, 11, 15]
              Effective: min=max(11,10)=11, max=min(15,15)=15
              Result: [10, 11, 12, 13, 14, 15]
              (Note: DB min 10 < configured 11, so 10 is used)

        SERVES: Provides correct AVAILABLE_ZOOMS list respecting both DB and config
        """

        # Get database zoom levels (should be sorted: [8, 10, 12, 14, 16])
        db_zooms = sorted(self.available_zoom_levels_in_db) if self.available_zoom_levels_in_db else []

        if not db_zooms:
            logger.info("[MAP] WARNING: No zoom levels found in MBTiles database!")
            return [12]  # Fallback default

        # CASE 1: No zoom generation - return only database levels
        # ───────────────────────────────────────────────────────
        if not ZOOM_LEVEL_GENERATE_MISSING_INNER_LEVELS:
            logger.info(f"[MAP] Zoom levels: DATABASE ONLY = {db_zooms}")
            return db_zooms

        # CASE 2: Generate missing levels - determine effective bounds
        # ───────────────────────────────────────────────────────────
        db_min = min(db_zooms)
        db_max = max(db_zooms)

        # Determine effective lower bound:
        # - If GENERATE_LOWEST_LEVEL is set AND is LOWER than DB min, use it
        # - Otherwise use DB min (never go below what database has)
        if ZOOM_LEVEL_GENERATE_LOWEST_LEVEL is not None:
            effective_min = min(ZOOM_LEVEL_GENERATE_LOWEST_LEVEL, db_min)
        else:
            effective_min = db_min

        # Determine effective upper bound:
        # - If GENERATE_HIGHEST_LEVEL is set, use it
        # - This can be HIGHER than DB max (will use overzoom scaling)
        # - Or it can be LOWER than DB max (will cap at this level)
        if ZOOM_LEVEL_GENERATE_HIGHEST_LEVEL is not None:
            effective_max = ZOOM_LEVEL_GENERATE_HIGHEST_LEVEL
        else:
            effective_max = db_max

        # Generate continuous range and fill gaps with overzoom
        available_zooms = list(range(effective_min, effective_max + 1))

        logger.info(f"[MAP] Zoom levels: Generated (DB={db_zooms}, config_min={ZOOM_LEVEL_GENERATE_LOWEST_LEVEL}, "
            f"config_max={ZOOM_LEVEL_GENERATE_HIGHEST_LEVEL}, effective_range=[{effective_min}-{effective_max}]) = {available_zooms}")

        return available_zooms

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

        # ==========================
        # ===                    ===
        # === LEFT: ZOOM CONTROL ===
        # ===                    ===
        # ==========================

        zoom_widget = QWidget()
        zoom_layout = QVBoxLayout(zoom_widget)
        zoom_layout.setContentsMargins(0, 0, 0, 0)
        zoom_layout.setSpacing(8)

        # ------------------------------------------------------------------------------
        # Zoom in button (+) - moves to next higher zoom level, keeping map center fixed
        # ------------------------------------------------------------------------------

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

        # ----------------------------------------------------------------------------------
        # Zoom out button (−) - moves to previous lower zoom level, keeping map center fixed
        # ----------------------------------------------------------------------------------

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

        # -------------------------------------------------------------
        # Zoom level display label - shows current zoom level (Z: 8-18)
        # Color indicates real (turquoise) or scaled (red) zoom level
        # -------------------------------------------------------------

        self.zoom_level_label = QLabel(f"Z: {self.zoom}")
        self.zoom_level_label.setAlignment(Qt.AlignCenter)
        self.zoom_level_label.setMinimumWidth(60)
        zoom_layout.addWidget(self.zoom_level_label)

        # Apply initial styling based on zoom level (turquoise for real, red for scaled)
        self._update_zoom_label_color()

        # Add stretch to keep zoom controls compact at top
        zoom_layout.addStretch()

        container_layout.addWidget(zoom_widget)

        # =========================================================================
        # ===                                                                   ===
        # === RIGHT: PAN CONTROL (Directional arrows grid with recenter center) ===
        # === Layout grid:                                                      ===
        # ===                   ↑ (Pan Up)                                      ===
        # ===             ← (L) ⊕ (R) →                                        ===
        # ===                   ↓ (Pan Down)                                    ===
        # ===                                                                   ===
        # =========================================================================

        pan_widget = QWidget()
        pan_layout = QGridLayout(pan_widget)
        pan_layout.setContentsMargins(0, 0, 0, 0)
        pan_layout.setSpacing(2)

        # -----------------------------------------------------
        # Pan up button (↑) - moves map up (center moves north)
        # -----------------------------------------------------

        self.btn_pan_up_overlay = QPushButton("↑")
        self.btn_pan_up_overlay.setMinimumSize(BUTTON_OVERLAY_SIZE, BUTTON_OVERLAY_SIZE)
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

        # --------------------------------------------------------
        # Pan left button (←) - moves map left (center moves west)
        # --------------------------------------------------------

        self.btn_pan_left_overlay = QPushButton("←")
        self.btn_pan_left_overlay.setMinimumSize(BUTTON_OVERLAY_SIZE, BUTTON_OVERLAY_SIZE)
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

        # ----------------------------------------------------------
        # Recenter button (⊕) - centers map on current GPS position
        # ----------------------------------------------------------

        self.btn_recenter_overlay = QPushButton("⊕")
        self.btn_recenter_overlay.setMinimumSize(BUTTON_OVERLAY_SIZE, BUTTON_OVERLAY_SIZE)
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

        # ----------------------------------------------------------
        # Pan right button (→) - moves map right (center moves east)
        # ----------------------------------------------------------

        self.btn_pan_right_overlay = QPushButton("→")
        self.btn_pan_right_overlay.setMinimumSize(BUTTON_OVERLAY_SIZE, BUTTON_OVERLAY_SIZE)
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

        # ---------------------------------------------------------
        # Pan down button (↓) - moves map down (center moves south)
        # ---------------------------------------------------------

        self.btn_pan_down_overlay = QPushButton("↓")
        self.btn_pan_down_overlay.setMinimumSize(BUTTON_OVERLAY_SIZE, BUTTON_OVERLAY_SIZE)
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
        """Render the map centered at current position and display it.

        PURPOSE: Fetch map tiles and display them on screen
        STEPS:
          1. Get current map state (zoom, center lat/lon)
          2. Fetch visible paths from database
          3. Fetch current recording points from parent_map_tab
          4. Render tiles via self.renderer.render_map_canvas()
          5. Convert PIL Image to Qt QPixmap
          6. Display on screen
        """
        try:
            # Fetch visible paths from database if parent_map_tab is available
            visible_paths = None
            if hasattr(self, 'parent_map_tab') and self.parent_map_tab:
                try:
                    db = self.parent_map_tab.db
                    if db and db.connection:
                        # Query visible paths from database
                        cursor = db.connection.cursor()
                        cursor.execute("""
                            SELECT path_id, color FROM paths WHERE is_visible = 1
                        """)
                        visible_path_records = cursor.fetchall()

                        visible_paths = []
                        for path_id, color in visible_path_records:
                            cursor.execute("""
                                SELECT latitude, longitude FROM path_points
                                WHERE path_id = ?
                                ORDER BY sequence ASC
                            """, (path_id,))
                            points = cursor.fetchall()
                            if points:
                                visible_paths.append({
                                    'path_id': path_id,
                                    'color': color,
                                    'points': points
                                })
                except Exception as e:
                    logger.error(f"Error fetching visible paths: {e}")
                    visible_paths = None

            # Fetch current recording points if recording is active
            recording_points = None
            recording_color = 'RED'
            recording_point_diameter = 8
            recording_line_width = 3
            position_font_size = 8
            if hasattr(self, 'parent_map_tab') and self.parent_map_tab:
                if self.parent_map_tab.is_recording:
                    recording_points = self.parent_map_tab.current_recording_points
                    recording_color = self.parent_map_tab.current_recording_color
                # Read position_radius from config (used for recording point circles)
                try:
                    recording_point_diameter = self.parent_map_tab.config.get_int('map', 'record', 'position_radius', default=8)
                except:
                    recording_point_diameter = 8
                # Read path_width from config (used for recording lines)
                try:
                    recording_line_width = self.parent_map_tab.config.get_int('map', 'record', 'path_width', default=3)
                except:
                    recording_line_width = 3
                # Read position_font_size from config (used for sequence numbers)
                try:
                    position_font_size = self.parent_map_tab.config.get_int('map', 'record', 'position_font_size', default=8)
                except:
                    position_font_size = 8

            # Step 1: Render tiles to PIL Image
            canvas = self.renderer.render_map_canvas(
                zoom=self.zoom,
                center_lat=self.center_lat,
                center_lon=self.center_lon,
                canvas_width=self.canvas_width,
                canvas_height=self.canvas_height,
                gps_lat=self.gps_lat,
                gps_lon=self.gps_lon,
                visible_paths=visible_paths,
                recording_points=recording_points,
                recording_color=recording_color,
                recording_point_diameter=recording_point_diameter,
                recording_line_width=recording_line_width,
                position_font_size=position_font_size
            )

            # Step 2: Convert PIL Image to Qt QPixmap
            data = canvas.tobytes('raw', 'RGB')
            qimage = QImage(data, self.canvas_width, self.canvas_height,
                           self.canvas_width * 3, QImage.Format_RGB888)
            pixmap = QPixmap.fromImage(qimage)

            # Step 3: Display on screen
            if self._pixmap_item is None:
                self._pixmap_item = QGraphicsPixmapItem(pixmap)
                self.scene.addItem(self._pixmap_item)
            else:
                self._pixmap_item.setPixmap(pixmap)

        except Exception as e:
            logger.error(f"[RENDER ERROR] {e}")

    def pan_by(self, pixel_dx, pixel_dy):
        """Pan the map by moving its center position.

        PURPOSE: Calculate new map center based on pixel movement
        WHY: Converts user input (pixels) to geographic coordinates (lat/lon)
        WHEN: Called when pan button clicked
        SERVES: Core algorithm for map panning
        """
        # Get pan step size
        if hasattr(self, 'config') and self.config is not None:
            pan_step_pixels = self.config.get_int('map', 'general', 'pan_step_pixels', default=DEFAULT_PAN_STEP_PIXELS)
        else:
            pan_step_pixels = DEFAULT_PAN_STEP_PIXELS

        # Convert to actual pixels
        actual_pixel_dx = pixel_dx * pan_step_pixels
        actual_pixel_dy = pixel_dy * pan_step_pixels

        # Convert to world coordinates
        center_world_x, center_world_y = WebMercator.lat_lon_to_world(
            self.center_lat, self.center_lon, self.zoom
        )

        # Add movement
        new_world_x = center_world_x + actual_pixel_dx
        new_world_y = center_world_y + actual_pixel_dy

        # Convert back to GPS
        new_lat, new_lon = WebMercator.world_to_lat_lon(new_world_x, new_world_y, self.zoom)

        # Update center
        self.center_lat = new_lat
        self.center_lon = new_lon

    def pan_and_render(self, pixel_dx, pixel_dy):
        """Pan the map and render immediately (no throttling).

        PURPOSE: Move map to new position and display it instantly
        WHY: Simple direct rendering for button clicks
        WHEN: Called when user clicks pan button
        SERVES: Immediate visual feedback

        Args:
            pixel_dx (float): Horizontal movement multiplier (±1 for buttons)
            pixel_dy (float): Vertical movement multiplier (±1 for buttons)
        """
        # Step 1: Calculate new position
        self.pan_by(pixel_dx, pixel_dy)

        # Step 2: Render immediately
        self.render_map()

    def set_gps_position(self, lat, lon):
        """Update GPS marker position (don't render, just store for next render).

        PURPOSE: Store GPS location to be drawn on map
        WHY: Don't render immediately (causes stuttering), just store for next render
        WHEN: Called when GPS data arrives
        SERVES: Update GPS marker location
        """
        self.gps_lat = lat
        self.gps_lon = lon

    def recenter_on_gps(self):
        """Center the map on the current GPS position.

        PURPOSE: Move map to show GPS location in center
        WHY: User wants to see where they are
        WHEN: Called when recenter button clicked or on first GPS fix
        SERVES: Focus map on current position
        """
        if self.gps_lat is not None and self.gps_lon is not None:
            self.center_lat = self.gps_lat
            self.center_lon = self.gps_lon
            self.render_map()

    def pan_up_overlay(self):
        """Pan map up - move center north, showing map content below."""
        self.pan_and_render(0, -1)

    def pan_down_overlay(self):
        """Pan map down - move center south, showing map content above."""
        self.pan_and_render(0, 1)

    def pan_left_overlay(self):
        """Pan map left - move center west, showing map content to the right."""
        self.pan_and_render(-1, 0)

    def pan_right_overlay(self):
        """Pan map right - move center east, showing map content to the left."""
        self.pan_and_render(1, 0)

    def zoom_in(self):
        """Zoom in to next available zoom level, keeping window center position fixed.

        PURPOSE: Increase map zoom level (get closer)
        WHY: User needs to zoom in for detailed view
        WHEN: Called when user clicks + button
        SERVES: Magnifies map display around current center

        COOLDOWN MECHANISM:
        - 300ms minimum between zooms prevents rapid zoom queue buildup
        - If user clicks + repeatedly, only one zoom per 300ms processes
        - Prevents render queue from getting out of hand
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
                    self._update_zoom_label_color()

                # After zoom: adjust center_lat/center_lon so the same point stays at window center
                if center_lat_before is not None and center_lon_before is not None:
                    self.center_lat = center_lat_before
                    self.center_lon = center_lon_before
                    self.pan_offset_x = 0
                    self.pan_offset_y = 0

                # Render the zoomed map
                self.render_map()
                return

    def zoom_out(self):
        """Zoom out to previous available zoom level, keeping window center position fixed.

        PURPOSE: Decrease map zoom level (get farther away)
        WHY: User needs to zoom out for broader view
        WHEN: Called when user clicks - button
        SERVES: Reduces map magnification around current center

        COOLDOWN: Same as zoom_in() - prevents rapid zoom queue buildup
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
                    self._update_zoom_label_color()

                # After zoom: adjust center_lat/center_lon so the same point stays at window center
                if center_lat_before is not None and center_lon_before is not None:
                    self.center_lat = center_lat_before
                    self.center_lon = center_lon_before
                    self.pan_offset_x = 0
                    self.pan_offset_y = 0

                # Render the zoomed map
                self.render_map()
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
                pan_step = self.config.get_int('map', 'general', 'pan_step_pixels', default=DEFAULT_PAN_STEP_PIXELS)
            else:
                pan_step = DEFAULT_PAN_STEP_PIXELS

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
            self._update_zoom_label_color()

        # Schedule render
        self.render_map()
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
        self.pan_speed_multiplier = MOUSE_PAN_SPEED_MULTIPLIER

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
        self.cache_max_size = MAX_TILE_CACHE_SIZE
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
# MAP RENDERER
# ============================================================================

class MapRenderer:
    """Render map tiles from MBTiles with GPS marker and recorded routes."""

    def __init__(self, mbtiles_path):
        self.mbtiles = MBTilesReader(mbtiles_path)

    def render_map_canvas(self, zoom, center_lat, center_lon, canvas_width, canvas_height,
                         gps_lat=None, gps_lon=None, route_points=None, route_color='RED', route_width=2,
                         visible_paths=None, recording_points=None, recording_color='RED',
                         recording_point_diameter=8, recording_line_width=3, position_font_size=8):
        """
        Render map by compositing tiles from MBTiles.

        Args:
            visible_paths: List of dicts with 'points' and 'color' (saved paths)
            recording_points: List of (lat, lon) tuples for current recording
            recording_color: Color for recording points and lines
            recording_point_diameter: Diameter of recorded point circles in pixels
        """
        # Get center in world coordinates
        center_x, center_y = WebMercator.lat_lon_to_world(center_lat, center_lon, zoom)

        # Create blank canvas
        canvas = Image.new('RGB', (canvas_width, canvas_height), color='#e8e8e8')

        # Calculate visible tile range
        tile_size = 256
        tile_x_start = int((center_x - canvas_width / 2) / tile_size)
        tile_y_start = int((center_y - canvas_height / 2) / tile_size)
        tile_x_end = int((center_x + canvas_width / 2) / tile_size) + 2
        tile_y_end = int((center_y + canvas_height / 2) / tile_size) + 2

        # Load and composite tiles
        for tx in range(tile_x_start, tile_x_end):
            for ty in range(tile_y_start, tile_y_end):
                # Wrap X coordinate for world wrapping
                wrapped_tx = tx % (2 ** zoom)

                tile_img = self.mbtiles.get_tile(zoom, wrapped_tx, ty)
                if tile_img:
                    # Calculate pixel position on canvas
                    px = (tx * tile_size) - (center_x - canvas_width / 2)
                    py = (ty * tile_size) - (center_y - canvas_height / 2)
                    canvas.paste(tile_img, (int(px), int(py)))

        # Draw all visible recorded paths from database
        if visible_paths:
            draw = ImageDraw.Draw(canvas)
            
            # Get line width from config [map] section (default 1)
            visible_path_width = 1
            try:
                if hasattr(self, 'parent_map_tab') and self.parent_map_tab:
                    visible_path_width = self.parent_map_tab.config.get_int('map', 'record', 'path_width', default=1)
            except:
                pass

            for path_data in visible_paths:
                points = path_data.get('points', [])
                color = path_data.get('color', 'RED')
                path_color_rgb = self._color_name_to_rgb(color)
                line_width = visible_path_width  # Use config value for all paths

                # Draw lines with black border (outer) and colored inner line
                prev_px, prev_py = None, None
                for lat, lon in points:
                    point_x, point_y = WebMercator.lat_lon_to_world(lat, lon, zoom)
                    px = (point_x - center_x) + canvas_width / 2
                    py = (point_y - center_y) + canvas_height / 2

                    if prev_px is not None:
                        # Draw black border (outer line)
                        border_width = line_width + 2
                        draw.line([(prev_px, prev_py), (px, py)], fill='#000000', width=border_width)

                        # Draw colored inner line
                        draw.line([(prev_px, prev_py), (px, py)], fill=path_color_rgb, width=line_width)

                    prev_px, prev_py = px, py

        # Draw recorded route points if provided (for backwards compatibility)
        if route_points and not visible_paths:
            draw = ImageDraw.Draw(canvas)
            route_color_rgb = self._color_name_to_rgb(route_color)

            # Convert lat/lon points to pixel coordinates and draw lines
            prev_px, prev_py = None, None
            for lat, lon in route_points:
                point_x, point_y = WebMercator.lat_lon_to_world(lat, lon, zoom)
                px = (point_x - center_x) + canvas_width / 2
                py = (point_y - center_y) + canvas_height / 2

                if prev_px is not None:
                    draw.line([(prev_px, prev_py), (px, py)], fill=route_color_rgb, width=route_width)

                prev_px, prev_py = px, py

        # Draw current recording points and lines (if recording is active)
        if recording_points and len(recording_points) > 0:
            draw = ImageDraw.Draw(canvas)
            recording_color_rgb = self._color_name_to_rgb(recording_color)

            # Use recording_line_width parameter passed from caller
            line_width = recording_line_width

            # Draw lines connecting points with black border
            prev_px, prev_py = None, None
            for lat, lon in recording_points:
                point_x, point_y = WebMercator.lat_lon_to_world(lat, lon, zoom)
                px = (point_x - center_x) + canvas_width / 2
                py = (point_y - center_y) + canvas_height / 2

                if prev_px is not None:
                    # Draw black border (outer line)
                    border_width = line_width + 2
                    draw.line([(prev_px, prev_py), (px, py)], fill='#000000', width=border_width)

                    # Draw colored inner line
                    draw.line([(prev_px, prev_py), (px, py)], fill=recording_color_rgb, width=line_width)

                prev_px, prev_py = px, py

            # Draw filled circles at each point with sequence number
            # Use recording_point_diameter parameter for circle size
            radius = recording_point_diameter
            for idx, (lat, lon) in enumerate(recording_points, start=1):
                point_x, point_y = WebMercator.lat_lon_to_world(lat, lon, zoom)
                px = (point_x - center_x) + canvas_width / 2
                py = (point_y - center_y) + canvas_height / 2

                # Draw filled circle
                draw.ellipse(
                    [int(px - radius), int(py - radius), int(px + radius), int(py + radius)],
                    fill=recording_color_rgb,
                    outline='#000000',
                    width=1
                )

                # Draw sequence number inside the circle
                sequence_text = str(idx)
                # Load font with configurable size
                try:
                    from PIL import ImageFont
                    font = ImageFont.load_default(size=position_font_size)
                except:
                    # Fallback if font loading fails
                    font = None

                # Calculate text position (centered in circle)
                try:
                    text_bbox = draw.textbbox((0, 0), sequence_text, font=font)
                    text_width = text_bbox[2] - text_bbox[0]
                    text_height = text_bbox[3] - text_bbox[1]
                except:
                    # Fallback if textbbox fails
                    text_width = len(sequence_text) * 4
                    text_height = 8

                text_x = int(px - text_width / 2)
                text_y = int(py - text_height / 2)

                # Draw text in white or black depending on circle color
                text_color = '#FFFFFF' if recording_color_rgb[0] < 128 else '#000000'
                try:
                    draw.text((text_x, text_y), sequence_text, fill=text_color, font=font)
                except:
                    # If text rendering fails, just skip the number
                    pass

        # Draw GPS marker if we have position
        if gps_lat is not None and gps_lon is not None:
            self._draw_gps_marker(canvas, gps_lat, gps_lon, zoom, center_x, center_y, canvas_width, canvas_height)

        return canvas

    def _color_name_to_rgb(self, color_name):
        """Convert color name to RGB tuple."""
        colors = {
            'RED': (255, 0, 0),
            'GREEN': (0, 255, 0),
            'BLUE': (0, 0, 255),
            'YELLOW': (255, 255, 0),
            'CYAN': (0, 255, 255),
            'MAGENTA': (255, 0, 255),
            'WHITE': (255, 255, 255),
            'BLACK': (0, 0, 0),
        }
        return colors.get(color_name.upper(), (255, 0, 0))

    def _draw_gps_marker(self, canvas, gps_lat, gps_lon, zoom, center_x, center_y, canvas_width, canvas_height):
        """Paste water droplet GPS marker PNG on canvas."""
        import os

        # Convert GPS position to pixel coordinates
        gps_world_x, gps_world_y = WebMercator.lat_lon_to_world(gps_lat, gps_lon, zoom)

        px = (gps_world_x - center_x) + canvas_width / 2
        py = (gps_world_y - center_y) + canvas_height / 2

        # Only draw if marker is within canvas bounds
        if -50 < px < canvas_width + 50 and -50 < py < canvas_height + 50:
            # Load the water droplet PNG marker
            marker_path = os.path.join(
                os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
                'images',
                'water-droplet.png'
            )

            try:
                marker_image = Image.open(marker_path)

                # Scale marker to 1/8 of original size for map display
                marker_width, marker_height = marker_image.size
                scaled_width = int(marker_width / 8)
                scaled_height = int(marker_height / 8)

                # Use high-quality resampling
                try:
                    marker_image = marker_image.resize((scaled_width, scaled_height), Image.Resampling.LANCZOS)
                except AttributeError:
                    # Fallback for older PIL versions
                    marker_image = marker_image.resize((scaled_width, scaled_height), Image.LANCZOS)

                # Position marker so its center is at px and tip is at py
                marker_width, marker_height = marker_image.size
                paste_x = int(px - marker_width / 2)
                paste_y = int(py - marker_height)  # Tip at py

                # Paste the marker with transparency (RGBA)
                canvas.paste(marker_image, (paste_x, paste_y), marker_image)

            except Exception as e:
                print(f"Error loading water droplet marker: {e}")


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

        # GPS receiver is now handled by GPSTab via GPSWorker
        # Map will receive updates via on_gps_update() signal from GPSTab
        self.timer = QTimer()
        self.timer.timeout.connect(self.update_info)
        self.timer.start(1000)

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
    mbtiles_path = _find_mbtiles_path()

    if not mbtiles_path:
        print("Error: No .mbtiles files found")
        sys.exit(1)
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
                        # Uses DEFAULT_PAN_STEP_PIXELS constant for consistency
                        if hasattr(self, 'config') and self.config is not None:
                            pan_step_pixels = self.config.get_int('map', 'general', 'pan_step_pixels', default=DEFAULT_PAN_STEP_PIXELS)
                        else:
                            pan_step_pixels = DEFAULT_PAN_STEP_PIXELS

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

class MapTab(QWidget):
    """MAP NAVIGATION TAB - Interactive marine chart with GPS tracking and recording

    PURPOSE:
    --------
    This tab displays an interactive map centered on the current GPS position. It allows
    you to view recorded navigation paths, track the boat in real-time, and manage the
    map view (zoom, pan, center on GPS).

    MAP FEATURES:
    ---------------
    • OpenStreetMap tiles (satellite and street views available)
    • Real-time GPS marker (blue water droplet) showing boat position
    • Recorded navigation paths displayed as colored lines
    • Smooth zooming and panning
    • Auto-center on GPS position (FOLLOW mode)
    • Record new paths while viewing existing ones

    NAVIGATION CONTROLS:
    --------------------
    KEYBOARD:
      • R: Recenter map on current GPS position
      • +/=: Zoom in one level
      • -: Zoom out one level
      • Middle mouse button drag: Pan map (move view)

    TOUCHSCREEN:
      • Single finger drag: Pan map (move view)
      • + button: Zoom in
      • - button: Zoom out
      • R button: Recenter on GPS

    MAP MODES:
    ----------
    • FREE: Manual map control - pan and zoom as desired
    • FOLLOW: Auto-center on GPS - map always shows current position

    DISPLAY INFORMATION:
    --------------------
    • Zoom level (Z: XX) in top-left corner
    • Current GPS position marked with water droplet icon
    • Previously recorded paths in different colors
    • Current recording path updating in real-time

    PERFORMANCE OPTIMIZATION:
    -------------------------
    • Render throttling: Max 2 FPS (500ms between renders)
    • GPS updates batched to prevent CPU overload
    • Efficient tile caching for fast zooming/panning
    • Runs smoothly on Raspberry Pi with <50% CPU
    """

    def __init__(self, config, scale_factor=1.0, route_recorder=None):
        super().__init__()
        self.config = config
        self.scale_factor = scale_factor
        self.route_recorder = route_recorder

        # Current GPS position (uses DEFAULT values until first GPS fix)
        # PURPOSE: Track latest GPS location from receiver
        # WHY: Needed for map centering, path recording, and GPS marker display
        # WHEN: Initialized to defaults, updated by on_gps_update() when GPS fixes arrive
        # SERVES: Central storage of current position, shared across map display and recording
        self.current_lat = DEFAULT_GPS_LAT
        self.current_lon = DEFAULT_GPS_LON

        # Map mode
        self.map_mode = "FREE"

        # Recording state
        self.is_recording = False
        self.current_recording_path_id = None
        self.current_recording_color = None
        self.current_recording_points = []
        self.recording_time_interval = RECORDING_TIME_INTERVAL_SECONDS
        self.last_recording_time = None
        self.recording_timer = None

        # Initialize route recorder
        try:
            from route_database import PathDatabase
            from route_recorder import RouteRecorder
            self.db = PathDatabase(self.config)
            self.recorder = RouteRecorder(self.db)
        except Exception as e:
            self.db = None
            self.recorder = None

        # Find MBTiles
        mbtiles_path = _find_mbtiles_path()

        # Create UI
        main_layout = QVBoxLayout()
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Map canvas (QGraphicsView with touch support)
        if mbtiles_path:
            self.canvas = MapCanvas(mbtiles_path, config=self.config, route_recorder=self.route_recorder)
            self.canvas.parent_map_tab = self  # Reference back to MapTab for recording state
            main_layout.addWidget(self.canvas, 1)

            # Control buttons - Top row: (empty now - Mode toggle moved to map overlay)
            top_button_layout = QHBoxLayout()
            top_button_layout.setContentsMargins(5, 5, 5, 5)
            top_button_layout.setSpacing(3)

            # No buttons in top row - all panning controls are on map overlay
            # Mode toggle moved to bottom-right status label (clickable)

            main_layout.addLayout(top_button_layout)

            # Control buttons - Bottom row: Record, Stop (both stretch horizontally)
            bottom_button_layout = QHBoxLayout()
            bottom_button_layout.setContentsMargins(5, 5, 5, 5)
            bottom_button_layout.setSpacing(5)

            # Record button - green, stretches
            self.btn_record = QPushButton("● RECORD")
            self.btn_record.setMinimumHeight(45)
            self.btn_record.setStyleSheet("""
                QPushButton {
                    background-color: #00AA00;
                    color: white;
                    font-weight: bold;
                    border: none;
                    border-radius: 4px;
                    font-size: 16px;
                }
                QPushButton:hover:!disabled {
                    background-color: #00CC00;
                }
                QPushButton:pressed:!disabled {
                    background-color: #008800;
                }
                QPushButton:disabled {
                    background-color: #666666;
                    color: #999999;
                }
            """)
            self.btn_record.clicked.connect(self.start_recording)
            bottom_button_layout.addWidget(self.btn_record, 1)  # Stretch

            # Stop button - red, stretches
            self.btn_stop = QPushButton("⏹ STOP")
            self.btn_stop.setMinimumHeight(45)
            self.btn_stop.setEnabled(False)
            self.btn_stop.setStyleSheet("""
                QPushButton {
                    background-color: #AA0000;
                    color: white;
                    font-weight: bold;
                    border: none;
                    border-radius: 4px;
                    font-size: 16px;
                }
                QPushButton:hover:!disabled {
                    background-color: #CC0000;
                }
                QPushButton:pressed:!disabled {
                    background-color: #880000;
                }
                QPushButton:disabled {
                    background-color: #666666;
                    color: #999999;
                }
            """)
            self.btn_stop.clicked.connect(self.stop_recording)
            bottom_button_layout.addWidget(self.btn_stop, 1)  # Stretch

            main_layout.addLayout(bottom_button_layout)
        else:
            label = QLabel("Error: MBTiles file not found!")
            main_layout.addWidget(label)
            self.canvas = None

        self.setLayout(main_layout)

        # Create mode label as overlay on the map (clickable for toggling mode)
        # This combines display + control in one element to save vertical space
        if mbtiles_path:
            self.status_label = ClickableLabel(f"Mode: {self.map_mode}")
            self.status_label.clicked.connect(self.toggle_map_mode)
            self.status_label.setStyleSheet(
                "background-color: rgba(0, 0, 0, 200); "
                "color: white; "
                "padding: 8px 12px; "
                "font-weight: bold; "
                "border-radius: 4px; "
                "min-width: 100px; "
                "text-align: center;"
            )
            self.status_label.setAlignment(Qt.AlignCenter)
            self.status_label.setMaximumHeight(35)
            self.status_label.setMaximumWidth(140)

            # Position label at bottom-right of canvas
            self.status_label.setParent(self.canvas)
            self.status_label.show()
            self.status_label.move(self.canvas.width() - 150, self.canvas.height() - 45)

    def resizeEvent(self, event):
        """Reposition mode label when widget is resized."""
        super().resizeEvent(event)
        if hasattr(self, 'status_label') and hasattr(self, 'canvas') and self.canvas:
            # Reposition label at bottom-right corner
            self.status_label.move(self.canvas.width() - 150, self.canvas.height() - 45)

    def event(self, event):
        """Forward touch events to the canvas so it can handle panning/zooming."""
        if event.type() in (QEvent.TouchBegin, QEvent.TouchUpdate, QEvent.TouchEnd):
            if hasattr(self, 'canvas') and self.canvas:
                return self.canvas.event(event)
        return super().event(event)

    def toggle_map_mode(self):
        """Toggle between FREE and FOLLOW modes.

        Triggered by clicking the mode label overlay on the map.
        Updates only the status label (button is gone to save space).
        """
        if self.map_mode == "FREE":
            self.map_mode = "FOLLOW"
        else:
            self.map_mode = "FREE"
        self.status_label.setText(f"Mode: {self.map_mode}")

    def on_tab_shown(self):
        """Called when MapTab is made visible - ensure mode label is visible."""
        if hasattr(self, 'status_label') and hasattr(self, 'canvas') and self.canvas:
            self.status_label.show()
            # Reposition to ensure it's at the right place
            self.status_label.move(self.canvas.width() - 150, self.canvas.height() - 45)

    def on_gps_update(self, gps_data):
        """Handle GPS position update from main GPS receiver.

        PURPOSE: Update map position when GPS location changes
        WHY: User needs real-time map tracking of their boat position
        WHEN: Called by GPS worker at ~1 Hz (every 1 second)
        SERVES: Keeps map centered on current GPS location

        PHASE 1 (CURRENT): Direct render on GPS update (no throttling)
        - GPS update → set_gps_position() → render_map()
        - Simple, easy to understand, allows instant feedback
        - Later phases can re-add throttling if needed for CPU

        PHASE 2 (TODO): Add throttling if CPU usage is high
        - GPS update → queue render request
        - Render at max 2 FPS (500ms throttle)
        - Batch multiple GPS positions into single render
        """
        logger.debug(f"Map received GPS update: lat={gps_data.get('lat')}, lon={gps_data.get('lon')}")
        if not self.canvas:
            return

        if gps_data and gps_data.get('status') == 'fix':
            lat = gps_data.get('lat')
            lon = gps_data.get('lon')

            if lat is not None and lon is not None:
                self.current_lat = lat
                self.current_lon = lon

                # Update GPS marker on map
                self.canvas.set_gps_position(lat, lon)

                # Auto-center on first GPS fix
                # PURPOSE: When app starts with default position, recenter on first real GPS location
                # WHY: User wants to see where they actually are, not the default map center
                # WHEN: Called when GPS gets its first fix and we're still at default position
                # SERVES: Smooth transition from startup position to actual GPS location
                if (self.canvas.center_lat == DEFAULT_CENTER_LAT and self.canvas.center_lon == DEFAULT_CENTER_LON and
                    (lat != DEFAULT_CENTER_LAT or lon != DEFAULT_CENTER_LON)):
                    self.canvas.recenter_on_gps()

                # If in FOLLOW mode, keep centered on GPS
                elif self.map_mode == "FOLLOW":
                    self.canvas.center_lat = lat
                    self.canvas.center_lon = lon

                # PHASE 1: Render immediately when GPS updates
                # REASON: Simplify flow for initial testing and debugging
                # NEXT: Can batch/throttle GPS renders in Phase 2 if needed for CPU
                self.canvas.render_map()

                # Record GPS point if recording
                if self.is_recording and self.recorder and self.current_recording_path_id:
                    # The timer handles recording points - don't record here
                    pass

    def start_recording(self):
        """Start recording route with time-based sampling."""
        if not self.recorder:
            print("[MAP] Recorder not initialized")
            return

        try:
            from datetime import datetime

            # Generate path name from current time: YYYY-mm-ddTHH:MM:SS
            path_name = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")

            # Get recording settings from [map] section of config
            line_color = self.config.get_str('map', 'record', 'path_color', default='RED')
            line_width = self.config.get_int('map', 'record', 'path_width', default=3)
            point_color = self.config.get_str('map', 'record', 'path_color', default='red')

            # Get time-based sampling interval (e.g., "15s" -> 15 seconds)
            time_sampling_str = self.config.get_str('map', 'record', 'time_based_sampling', default='15s')
            time_interval = int(time_sampling_str.rstrip('s'))

            # Start recording in the recorder
            path_id = self.recorder.db.start_new_path(path_name, line_color)

            if path_id:
                self.is_recording = True
                self.current_recording_path_id = path_id
                self.current_recording_color = line_color
                self.current_recording_points = []
                self.recording_time_interval = time_interval
                self.last_recording_time = None

                # Record the first position immediately
                if self.current_lat is not None and self.current_lon is not None:
                    self.recorder.db.add_point_to_path(
                        self.current_recording_path_id,
                        self.current_lat,
                        self.current_lon
                    )
                    self.current_recording_points.append((self.current_lat, self.current_lon))
                    print(f"[MAP] Recorded first position: ({self.current_lat}, {self.current_lon})")

                # AUTO-SWITCH TO FOLLOW MODE for recording
                self.map_mode = "FOLLOW"
                self.status_label.setText(f"Mode: {self.map_mode}")
                self.status_label.setStyleSheet(
                    "background-color: rgba(255, 0, 0, 200); "
                    "color: white; "
                    "padding: 8px 12px; "
                    "font-weight: bold; "
                    "border-radius: 4px; "
                    "min-width: 100px; "
                    "text-align: center;"
                )

                # Update UI - swap button states
                self.btn_record.setEnabled(False)
                self.btn_stop.setEnabled(True)

                # Re-render map to show first point
                if hasattr(self, 'canvas'):
                    self.canvas.render_map()

                # Start a timer to record GPS points at time intervals
                from PyQt5.QtCore import QTimer
                self.recording_timer = QTimer()
                self.recording_timer.timeout.connect(self._record_gps_point_timed)
                self.recording_timer.start(time_interval * 1000)  # Convert to milliseconds

                print(f"[MAP] Started recording: Path {path_id} '{path_name}' ({line_color})")
                print(f"[MAP] Time-based sampling: every {time_interval}s")
                print(f"[MAP] Auto-switched to FOLLOW mode")

        except Exception as e:
            print(f"[MAP] Error starting recording: {e}")
            import traceback
            traceback.print_exc()

    def stop_recording(self):
        """Stop recording route and save to database."""
        if not self.is_recording or not self.recorder:
            print("[MAP] Not currently recording")
            return

        try:
            # Stop the timer
            if hasattr(self, 'recording_timer'):
                self.recording_timer.stop()

            # Stop recording in the recorder
            path_id = self.recorder.db.stop_path(self.current_recording_path_id)

            self.is_recording = False

            # Switch back to FREE mode
            self.map_mode = "FREE"
            self.status_label.setText(f"Mode: {self.map_mode}")
            self.status_label.setStyleSheet(
                "background-color: rgba(0, 0, 0, 200); "
                "color: white; "
                "padding: 8px 12px; "
                "font-weight: bold; "
                "border-radius: 4px; "
                "min-width: 100px; "
                "text-align: center;"
            )

            # Update UI - swap button states
            self.btn_record.setEnabled(True)
            self.btn_stop.setEnabled(False)

            print(f"[MAP] Stopped recording: Path {path_id}")
            print(f"[MAP] Switched back to FREE mode")

            self.current_recording_path_id = None
            self.current_recording_color = None
            self.current_recording_points = []

            # Re-render map to hide recording overlay
            if hasattr(self, 'canvas'):
                self.canvas.render_map()

        except Exception as e:
            print(f"[MAP] Error stopping recording: {e}")
            import traceback
            traceback.print_exc()

    def _record_gps_point_timed(self):
        """Record GPS point at time interval (called by timer)."""
        if not self.is_recording or self.current_lat is None or self.current_lon is None:
            return

        try:
            # Add point to database
            if self.recorder and self.current_recording_path_id:
                self.recorder.db.add_point_to_path(
                    self.current_recording_path_id,
                    self.current_lat,
                    self.current_lon
                )

                # Store point locally for drawing
                self.current_recording_points.append((self.current_lat, self.current_lon))

                # Recenter on new recorded position
                if hasattr(self, 'canvas'):
                    self.canvas.recenter_on_gps()

        except Exception as e:
            print(f"[MAP] Error recording GPS point: {e}")



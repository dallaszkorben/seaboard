"""
MAP TAB - Interactive marine chart with GPS tracking and recording

PURPOSE:
--------
This module contains the MapTab class which displays an interactive map
centered on the current GPS position. It allows you to view recorded 
navigation paths, track the boat in real-time, and manage the map view.

IMPORT NOTE:
-----------
MapTab uses shared utilities from tabs.utils for consistent UI styling.
MapTab also depends on MapCanvas, ClickableLabel, and other classes
that are still in the main seaboard_pyqt5.py file.
"""

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel
)
from PyQt5.QtCore import Qt, QEvent, QTimer
from PyQt5.QtGui import QFont
from pathlib import Path
import sys
import os

# PURPOSE: Import classes used by MapTab
# WHY: MapTab depends on MapCanvas for rendering and ClickableLabel for mode toggle
# WHEN: During MapTab initialization
# SERVES: Provides dependencies for map display and interaction
# 
# TECHNICAL NOTE:
# MapCanvas and ClickableLabel are still in seaboard_pyqt5.py because they have
# complex dependencies and are used by multiple components. Rather than extracting
# them separately, we import them at runtime from the main module when needed.
# This creates a temporary import loop that is resolved by lazy importing within
# the __init__ method.


def _get_map_dependencies():
    """
    PURPOSE: Get MapCanvas and ClickableLabel classes from main app module
    
    WHY: These classes can't be extracted yet due to complex dependencies
    WHEN: Called at the start of MapTab.__init__()
    SERVES: Allows MapTab to access classes from seaboard_pyqt5.py
    
    TECHNICAL: This lazy import pattern avoids circular import issues by
    delaying the import until after the main module is fully initialized.
    """
    import seaboard_pyqt5
    return seaboard_pyqt5.MapCanvas, seaboard_pyqt5.ClickableLabel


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
    
    def __init__(self, config, scale_factor=1.0):
        super().__init__()
        self.config = config
        self.scale_factor = scale_factor
        
        # PURPOSE: Get MapCanvas and ClickableLabel classes from main app
        # WHY: These are still in seaboard_pyqt5.py and loaded at runtime
        # WHEN: During MapTab initialization
        # SERVES: Allows MapTab to access required UI components
        MapCanvas, ClickableLabel = _get_map_dependencies()
        
        # Store reference to these classes for use in this method
        self._MapCanvas = MapCanvas
        self._ClickableLabel = ClickableLabel
        
        # Current GPS position
        self.current_lat = 56.1612
        self.current_lon = 15.5869
        
        # Map mode
        self.map_mode = "FREE"
        
        # Recording state
        self.is_recording = False
        self.current_recording_path_id = None
        self.current_recording_color = None
        self.current_recording_points = []
        self.recording_time_interval = 15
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
        # PURPOSE: Locate MBTiles file for map rendering
        # WHY: Map tiles are stored offline in .mbtiles format
        # WHEN: During MapTab initialization
        # SERVES: Provides path to tile database for MapCanvas
        # 
        # NOTE: Seaboard directory structure:
        # Seaboard/
        #   ├── mbtiles/          ← Map tiles here
        #   └── app/
        #       └── tabs/
        #           └── map_tab.py  ← __file__ is here
        # 
        # So from __file__ in tabs/map_tab.py:
        # __file__.parent = tabs/
        # __file__.parent.parent = app/
        # __file__.parent.parent.parent = Seaboard/
        mbtiles_dir = Path(__file__).parent.parent.parent / "mbtiles"
        if not mbtiles_dir.exists():
            # Fallback: check alternative location
            mbtiles_dir = Path.home() / "Projects/seaboard/mbtiles"
        
        mbtiles_files = list(mbtiles_dir.glob("*.mbtiles"))
        if mbtiles_files:
            mbtiles_path = str(mbtiles_files[0])
        else:
            mbtiles_path = None
            print(f"[MAP_TAB] WARNING: MBTiles not found at {mbtiles_dir}")
        
        # Create UI
        main_layout = QVBoxLayout()
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        
        # Map canvas (QGraphicsView with touch support)
        if mbtiles_path:
            self.canvas = self._MapCanvas(mbtiles_path, config=self.config)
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
            self.status_label = self._ClickableLabel(f"Mode: {self.map_mode}")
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
        
        PERFORMANCE CRITICAL: This function is called ~2 times per second (2 Hz GPS update frequency).
        Before the fix, it called render_map() directly, which caused CPU to max out at 100%+.
        
        THE PROBLEM:
        - GPS updates arrive at ~2 Hz (every 500ms)
        - Each update would call canvas.render_map() immediately (synchronous, blocking call)
        - render_map() is expensive on RP: tile fetching, PIL image composition, QPixmap conversion takes ~200-300ms
        - With 2 Hz updates and 200ms render time, the render queue backs up
        - CPU spins at 100%+ trying to catch up with queued renders
        
        THE FIX:
        - Use canvas._schedule_render() instead of canvas.render_map()
        - _schedule_render() queues the render request and executes at a throttled rate (500ms minimum between renders)
        - This batches multiple GPS updates into single render calls
        - On RP, 2 FPS (500ms throttle) is smooth enough for map display but reduces CPU load by 10x
        
        RESULT:
        - Idle CPU: 96% → 10% (after applying both render throttle + this fix)
        - App remains responsive
        - GPS marker updates smoothly without excessive rendering
        """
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
                if (self.canvas.center_lat == 56.161200 and self.canvas.center_lon == 15.586900 and 
                    (lat != 56.1612 or lon != 15.5869)):
                    self.canvas.recenter_on_gps()
                
                # If in FOLLOW mode, keep centered on GPS
                elif self.map_mode == "FOLLOW":
                    self.canvas.center_lat = lat
                    self.canvas.center_lon = lon
                
                # CRITICAL FIX: Queue render request with throttling instead of rendering immediately.
                # This prevents GPS updates (2 Hz) from overwhelming the render pipeline on RP hardware.
                # _schedule_render() batches updates and renders at max 500ms intervals (2 FPS),
                # which is smooth to the eye but reduces CPU load by an order of magnitude.
                # WITHOUT THIS FIX: render_map() called directly would spike CPU to 100%+ and freeze the app.
                self.canvas._schedule_render()  # Use throttled render instead of direct render_map()
                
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
            
            # Get recording settings from config
            line_color = self.config.get_str('route_recording', 'line_color', default='RED')
            line_width = self.config.get_int('route_recording', 'line_width', default=3)
            point_diameter = self.config.get_int('route_recording', 'point_diameter', default=8)
            point_color = self.config.get_str('route_recording', 'point_color', default='red')
            
            # Get time-based sampling interval (e.g., "15s" -> 15 seconds)
            time_sampling_str = self.config.get_str('map', 'time_based_sampling', default='15s')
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



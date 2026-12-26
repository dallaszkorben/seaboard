#!/usr/bin/env python3
"""
Test Map Viewer - MBTiles Map Display with Pan/Zoom/GPS Marker

A proof-of-concept PyQt5 application demonstrating:
- Reading tiles from MBTiles (SQLite database)
- Web Mercator coordinate conversion (lat/lon ↔ pixel)
- Pan (mouse drag) and zoom (mouse wheel)
- GPS marker rendering (water droplet)
- Real GPS position from GPS server thread

Research-based implementation using documented Web Mercator formulas
and MBTiles format specifications.
"""

import sys
import sqlite3
import io
import math
from pathlib import Path

from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel
)
from PyQt5.QtGui import QPixmap, QImage, QPainter, QPen, QBrush, QColor, QFont, QPolygon
from PyQt5.QtCore import Qt, QPoint, QTimer, QThread, pyqtSignal
from PIL import Image, ImageDraw


# ============================================================================
# WEB MERCATOR PROJECTION & COORDINATE CONVERSION
# ============================================================================

class WebMercator:
    """Web Mercator coordinate conversion utilities."""
    
    TILE_SIZE = 256
    MAX_LAT = 85.05112878
    
    @staticmethod
    def lat_lon_to_world(lat, lon, zoom):
        """
        Convert latitude/longitude to world coordinates at given zoom level.
        
        World coordinates are normalized to 256x256 at zoom 0.
        Each zoom level doubles the coordinate space.
        
        Args:
            lat: Latitude in degrees [-85.05, 85.05]
            lon: Longitude in degrees [-180, 180]
            zoom: Zoom level (0-19)
            
        Returns:
            (world_x, world_y) tuple
        """
        # Clamp latitude to valid range
        lat = max(-WebMercator.MAX_LAT, min(WebMercator.MAX_LAT, lat))
        
        # Convert to radians
        lat_rad = math.radians(lat)
        lon_rad = math.radians(lon)
        
        # Scale factor for this zoom level
        C = (WebMercator.TILE_SIZE / (2 * math.pi)) * (2 ** zoom)
        
        # Web Mercator projection formulas
        x = C * (lon_rad + math.pi)
        y = C * (math.pi - math.log(math.tan(math.pi / 4 + lat_rad / 2)))
        
        return x, y
    
    @staticmethod
    def world_to_lat_lon(world_x, world_y, zoom):
        """
        Convert world coordinates back to latitude/longitude.
        
        Args:
            world_x, world_y: World coordinates
            zoom: Zoom level
            
        Returns:
            (lat, lon) tuple in degrees
        """
        C = (WebMercator.TILE_SIZE / (2 * math.pi)) * (2 ** zoom)
        
        lon = (world_x / C) - math.pi
        lat = 2 * math.atan(math.exp(math.pi - world_y / C)) - math.pi / 2
        
        return math.degrees(lat), math.degrees(lon)
    
    @staticmethod
    def world_to_pixel(world_x, world_y, center_x, center_y, canvas_w, canvas_h):
        """
        Convert world coordinates to pixel coordinates on canvas.
        
        Args:
            world_x, world_y: World coordinates
            center_x, center_y: Center of viewport in world coords
            canvas_w, canvas_h: Canvas size in pixels
            
        Returns:
            (pixel_x, pixel_y) tuple
        """
        pixel_x = int((world_x - center_x) + canvas_w / 2)
        pixel_y = int((world_y - center_y) + canvas_h / 2)
        return pixel_x, pixel_y
    
    @staticmethod
    def pixel_to_world(pixel_x, pixel_y, center_x, center_y, canvas_w, canvas_h):
        """
        Convert pixel coordinates back to world coordinates.
        
        Args:
            pixel_x, pixel_y: Pixel coordinates on canvas
            center_x, center_y: Center of viewport in world coords
            canvas_w, canvas_h: Canvas size in pixels
            
        Returns:
            (world_x, world_y) tuple
        """
        world_x = center_x + (pixel_x - canvas_w / 2)
        world_y = center_y + (pixel_y - canvas_h / 2)
        return world_x, world_y
    
    @staticmethod
    def lat_lon_to_tile(lat, lon, zoom):
        """
        Convert lat/lon to tile X/Y indices.
        
        Returns XYZ indices (not TMS). TMS Y must be converted separately.
        
        Args:
            lat, lon: Coordinates in degrees
            zoom: Zoom level
            
        Returns:
            (tile_x, tile_y) tuple
        """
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
        """
        Initialize MBTiles reader.
        
        Args:
            mbtiles_path: Path to .mbtiles file
        """
        self.mbtiles_path = mbtiles_path
        self.conn = None
        self._open()
    
    def _open(self):
        """Open database connection."""
        self.conn = sqlite3.connect(self.mbtiles_path)
        self.conn.row_factory = sqlite3.Row
    
    def get_tile(self, zoom, tile_x, tile_y):
        """
        Read a single tile from MBTiles.
        
        MBTiles uses TMS convention (Y=0 at top). Convert XYZ to TMS:
        TMS_Y = (2^zoom - 1) - XYZ_Y
        
        Args:
            zoom: Zoom level
            tile_x: Tile column (X)
            tile_y: Tile row (Y) in XYZ convention
            
        Returns:
            PIL Image or None if tile not found
        """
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
                return img
        except Exception as e:
            print(f"Error reading tile {zoom}/{tile_x}/{tile_y}: {e}")
        
        return None
    
    def get_metadata(self):
        """Get MBTiles metadata (bounds, zoom levels, etc)."""
        try:
            cursor = self.conn.cursor()
            cursor.execute("SELECT name, value FROM metadata")
            return {row[0]: row[1] for row in cursor.fetchall()}
        except:
            return {}
    
    def close(self):
        """Close database connection."""
        if self.conn:
            self.conn.close()
    
    def __del__(self):
        """Cleanup on deletion."""
        self.close()


# ============================================================================
# GPS DATA RECEIVER (from GPS server)
# ============================================================================

class GPSReceiver(QThread):
    """
    GPS receiver thread - connects to GPS server and emits position updates.
    
    This is a simplified version that receives from the existing GPS infrastructure.
    """
    
    position_updated = pyqtSignal(dict)  # Emits: {lat, lon, time, quality, sats_used, sats_visible}
    
    def __init__(self):
        super().__init__()
        self.running = True
        # Try to import the GPS core if available
        try:
            sys.path.insert(0, str(Path(__file__).parent / "app"))
            import gps_core
            self.gps_core = gps_core
        except:
            self.gps_core = None
    
    def run(self):
        """Run GPS receiver loop."""
        if self.gps_core:
            # Use existing GPS infrastructure if available
            try:
                gps_data = self.gps_core.read_gps()
                if gps_data:
                    self.position_updated.emit(gps_data)
            except:
                pass
        
        # Fallback: emit dummy GPS data (Baltic Sea near Karlskrona)
        # This allows testing without actual GPS hardware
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
# MAP CANVAS - MAIN VIEWER WIDGET
# ============================================================================

class MapCanvas(QWidget):
    """PyQt5 widget for displaying map with pan/zoom/GPS marker."""
    
    def __init__(self, mbtiles_path):
        super().__init__()
        
        self.mbtiles = MBTilesReader(mbtiles_path)
        
        # Map state
        self.zoom = 12  # Starting zoom level
        self.center_lat = 56.161200  # Baltic Sea, Karlskrona
        self.center_lon = 15.586900
        self.canvas_width = 600
        self.canvas_height = 400
        
        # GPS marker position
        self.gps_lat = None
        self.gps_lon = None
        
        # Pan state
        self.is_panning = False
        self.last_mouse_pos = None
        
        # Render cache
        self.map_pixmap = None
        
        # Set minimum size but allow expansion
        self.setMinimumSize(600, 400)
        
        # Initial render
        self.render_map()
    
    def render_map(self):
        """
        Render map by compositing tiles from MBTiles.
        
        Algorithm:
        1. Calculate world coordinates of center point
        2. Determine which tiles are visible in viewport
        3. Read each tile from MBTiles
        4. Paste tiles onto PIL Image
        5. Draw GPS marker if available
        6. Convert to QPixmap for display
        """
        # Get center in world coordinates
        center_x, center_y = WebMercator.lat_lon_to_world(
            self.center_lat, self.center_lon, self.zoom
        )
        
        # Create blank canvas
        canvas = Image.new('RGB', (self.canvas_width, self.canvas_height), color='#e8e8e8')
        
        # Calculate visible tile range
        tile_size = 256
        tile_x_start = int((center_x - self.canvas_width / 2) / tile_size)
        tile_y_start = int((center_y - self.canvas_height / 2) / tile_size)
        tile_x_end = int((center_x + self.canvas_width / 2) / tile_size) + 2
        tile_y_end = int((center_y + self.canvas_height / 2) / tile_size) + 2
        
        # Load and composite tiles
        for tx in range(tile_x_start, tile_x_end):
            for ty in range(tile_y_start, tile_y_end):
                # Wrap X coordinate for world wrapping
                wrapped_tx = tx % (2 ** self.zoom)
                
                tile_img = self.mbtiles.get_tile(self.zoom, wrapped_tx, ty)
                if tile_img:
                    # Calculate pixel position on canvas
                    px = (tx * tile_size) - (center_x - self.canvas_width / 2)
                    py = (ty * tile_size) - (center_y - self.canvas_height / 2)
                    canvas.paste(tile_img, (int(px), int(py)))
        
        # Draw GPS marker if we have position
        if self.gps_lat is not None and self.gps_lon is not None:
            self._draw_gps_marker(canvas, center_x, center_y)
        
        # Convert PIL Image to QImage, then to QPixmap
        pil_image = canvas.convert('RGB')
        data = pil_image.tobytes('raw', 'RGB')
        qimage = QImage(data, self.canvas_width, self.canvas_height, 
                       self.canvas_width * 3, QImage.Format_RGB888)
        self.map_pixmap = QPixmap.fromImage(qimage)
        self.update()
    
    def _draw_gps_marker(self, canvas, center_x, center_y):
        """
        Draw water droplet GPS marker on canvas.
        
        Args:
            canvas: PIL Image to draw on
            center_x, center_y: Center of map in world coordinates
        """
        # Convert GPS position to pixel coordinates
        gps_world_x, gps_world_y = WebMercator.lat_lon_to_world(
            self.gps_lat, self.gps_lon, self.zoom
        )
        
        px, py = WebMercator.world_to_pixel(
            gps_world_x, gps_world_y, center_x, center_y,
            self.canvas_width, self.canvas_height
        )
        
        # Only draw if marker is within canvas bounds
        if -50 < px < self.canvas_width + 50 and -50 < py < self.canvas_height + 50:
            draw = ImageDraw.Draw(canvas)
            
            # Water droplet: circle with point
            radius = 8
            
            # Circle (red fill, white outline)
            draw.ellipse(
                [px - radius, py - radius, px + radius, py],
                fill='#FF0000', outline='#FFFFFF', width=2
            )
            
            # Point (triangle at bottom)
            draw.polygon(
                [(px - radius, py), (px + radius, py), (px, py + radius + 3)],
                fill='#FF0000', outline='#FFFFFF'
            )
            
            # Label above marker (no font specified = default)
            draw.text(
                (px - 15, py - 25),
                "GPS",
                fill='#FFFFFF'
            )
    
    def set_gps_position(self, lat, lon):
        """Update GPS marker position and re-render."""
        self.gps_lat = lat
        self.gps_lon = lon
        self.render_map()
    
    def recenter_on_gps(self):
        """Center map on GPS position."""
        if self.gps_lat is not None and self.gps_lon is not None:
            self.center_lat = self.gps_lat
            self.center_lon = self.gps_lon
            self.render_map()
    
    def pan_by_pixels(self, delta_x, delta_y):
        """
        Pan map by pixel amount.
        
        Convert pixel delta directly to world coordinates, then to lat/lon.
        """
        # Get current center in world coordinates
        center_x, center_y = WebMercator.lat_lon_to_world(
            self.center_lat, self.center_lon, self.zoom
        )
        
        # Convert pixel delta to world delta directly
        # At zoom level Z, world = pixel * (360 / (256 * 2^Z))
        scale = 360.0 / (256 * (2 ** self.zoom))
        world_delta_x = delta_x * scale
        world_delta_y = delta_y * scale
        
        # Update center in world coordinates
        center_x -= world_delta_x  # Negative because panning left moves map right
        center_y += world_delta_y   # Positive because panning up moves map down
        
        # Convert back to lat/lon
        self.center_lat, self.center_lon = WebMercator.world_to_lat_lon(
            center_x, center_y, self.zoom
        )
        
        # Clamp latitude
        self.center_lat = max(-WebMercator.MAX_LAT, min(WebMercator.MAX_LAT, self.center_lat))
        
        self.render_map()
    
    def zoom_in(self):
        """Zoom in (increase zoom level)."""
        if self.zoom < 19:
            self.zoom += 1
            self.render_map()
    
    def zoom_out(self):
        """Zoom out (decrease zoom level)."""
        if self.zoom > 0:
            self.zoom -= 1
            self.render_map()
    
    # ────── PyQt5 EVENT HANDLERS ──────
    
    def resizeEvent(self, event):
        """Handle window resize - update canvas dimensions and re-render."""
        super().resizeEvent(event)
        self.canvas_width = max(600, self.width())
        self.canvas_height = max(400, self.height())
        # Schedule render for next event loop to ensure proper sizing
        QTimer.singleShot(0, self.render_map)
    
    def paintEvent(self, event):
        """Render the map pixmap."""
        # Ensure we have a pixmap before painting
        if self.map_pixmap is None:
            self.render_map()
        
        if self.map_pixmap:
            painter = QPainter(self)
            # Draw pixmap scaled to fill the widget
            painter.drawPixmap(0, 0, self.width(), self.height(), self.map_pixmap)
    
    def mousePressEvent(self, event):
        """Start panning on mouse press."""
        if event.button() == Qt.LeftButton:
            self.is_panning = True
            self.last_mouse_pos = event.pos()
    
    def mouseMoveEvent(self, event):
        """Handle panning on mouse move."""
        if self.is_panning and self.last_mouse_pos:
            delta = event.pos() - self.last_mouse_pos
            self.pan_by_pixels(delta.x(), delta.y())
            self.last_mouse_pos = event.pos()
    
    def mouseReleaseEvent(self, event):
        """Stop panning on mouse release."""
        if event.button() == Qt.LeftButton:
            self.is_panning = False
            self.last_mouse_pos = None
    
    def wheelEvent(self, event):
        """Handle zooming on mouse wheel."""
        if event.angleDelta().y() > 0:
            self.zoom_in()
        else:
            self.zoom_out()
    
    def keyPressEvent(self, event):
        """Handle keyboard shortcuts."""
        if event.key() == Qt.Key_Plus or event.key() == Qt.Key_Equal:
            self.zoom_in()
        elif event.key() == Qt.Key_Minus:
            self.zoom_out()
        elif event.key() == Qt.Key_R:
            self.recenter_on_gps()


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
        self.canvas = MapCanvas(mbtiles_path)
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


if __name__ == '__main__':
    main()

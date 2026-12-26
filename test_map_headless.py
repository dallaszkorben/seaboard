#!/usr/bin/env python3
"""
Headless Map Renderer - Test MBTiles rendering without PyQt5 display

Renders a map image showing:
- Composited map tiles from MBTiles
- GPS marker (water droplet) at current position
- Pan/zoom calculations
- Image saved to disk for verification
"""

import sqlite3
import io
import math
from pathlib import Path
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
    def pixel_to_world(pixel_x, pixel_y, center_x, center_y, canvas_w, canvas_h):
        """Convert pixel coordinates back to world coordinates."""
        world_x = center_x + (pixel_x - canvas_w / 2)
        world_y = center_y + (pixel_y - canvas_h / 2)
        return world_x, world_y
    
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
    
    def get_tile(self, zoom, tile_x, tile_y):
        """Read a single tile from MBTiles (with TMS Y conversion)."""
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
    
    def close(self):
        if self.conn:
            self.conn.close()


# ============================================================================
# MAP RENDERING
# ============================================================================

def render_map(mbtiles_path, center_lat, center_lon, zoom, canvas_width, canvas_height):
    """
    Render map by compositing tiles from MBTiles.
    
    Args:
        mbtiles_path: Path to .mbtiles file
        center_lat, center_lon: Map center in degrees
        zoom: Zoom level (0-19)
        canvas_width, canvas_height: Output size in pixels
        
    Returns:
        PIL Image
    """
    mbtiles = MBTilesReader(mbtiles_path)
    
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
    
    print(f"Rendering Z{zoom}: tiles X[{tile_x_start}:{tile_x_end}] Y[{tile_y_start}:{tile_y_end}]")
    
    # Load and composite tiles
    tiles_loaded = 0
    for tx in range(tile_x_start, tile_x_end):
        for ty in range(tile_y_start, tile_y_end):
            # Wrap X coordinate for world wrapping
            wrapped_tx = tx % (2 ** zoom)
            
            tile_img = mbtiles.get_tile(zoom, wrapped_tx, ty)
            if tile_img:
                # Calculate pixel position on canvas
                px = (tx * tile_size) - (center_x - canvas_width / 2)
                py = (ty * tile_size) - (center_y - canvas_height / 2)
                canvas.paste(tile_img, (int(px), int(py)))
                tiles_loaded += 1
    
    print(f"Loaded {tiles_loaded} tiles")
    
    mbtiles.close()
    return canvas


def draw_gps_marker(canvas, gps_lat, gps_lon, zoom, center_lat, center_lon, canvas_width, canvas_height):
    """
    Draw water droplet GPS marker on canvas.
    
    Args:
        canvas: PIL Image to draw on
        gps_lat, gps_lon: GPS position in degrees
        zoom: Zoom level
        center_lat, center_lon: Map center in degrees
        canvas_width, canvas_height: Canvas size
    """
    # Convert center and GPS to world coordinates
    center_x, center_y = WebMercator.lat_lon_to_world(center_lat, center_lon, zoom)
    gps_world_x, gps_world_y = WebMercator.lat_lon_to_world(gps_lat, gps_lon, zoom)
    
    # Convert GPS to pixel coordinates
    px, py = WebMercator.world_to_pixel(
        gps_world_x, gps_world_y, center_x, center_y, canvas_width, canvas_height
    )
    
    # Only draw if marker is within canvas bounds
    if -50 < px < canvas_width + 50 and -50 < py < canvas_height + 50:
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
        
        # Label above marker
        draw.text((px - 15, py - 25), "GPS", fill='#FFFFFF')
        
        print(f"GPS marker drawn at pixel ({px}, {py})")
    else:
        print(f"GPS marker outside canvas: pixel ({px}, {py})")


def main():
    """Test map rendering."""
    print("=== Headless Map Renderer Test ===\n")
    
    # Find MBTiles file
    mbtiles_dir = Path(__file__).parent / "mbtiles"
    mbtiles_files = list(mbtiles_dir.glob("*.mbtiles"))
    
    if not mbtiles_files:
        print("Error: No .mbtiles files found")
        return
    
    mbtiles_path = mbtiles_files[0]
    print(f"Using: {mbtiles_path}\n")
    
    # Test parameters
    center_lat = 56.161200  # Baltic Sea, Karlskrona
    center_lon = 15.586900
    gps_lat = 56.161200
    gps_lon = 15.586900
    canvas_width = 600
    canvas_height = 400
    
    # Test at different zoom levels
    for zoom in [10, 12, 14]:
        print(f"\n{'='*50}")
        print(f"Rendering at Zoom Level {zoom}")
        print(f"{'='*50}")
        
        # Render map
        canvas = render_map(str(mbtiles_path), center_lat, center_lon, zoom, canvas_width, canvas_height)
        
        # Draw GPS marker
        draw_gps_marker(canvas, gps_lat, gps_lon, zoom, center_lat, center_lon, canvas_width, canvas_height)
        
        # Save to file
        output_path = Path(__file__).parent / f"test_map_z{zoom}.png"
        canvas.save(output_path)
        print(f"✓ Saved to: {output_path}")
    
    print(f"\n✓ All tests completed!")
    print(f"Images saved to /home/akoel/Projects/boat/general/Code/seaboard/test_map_z*.png")


if __name__ == '__main__':
    main()

"""
Shared resources and utilities that all tabs can access.

This module serves as the bridge between tabs and the main seaboard_pyqt5 module,
providing access to shared classes, functions, and global objects.
"""

# This module will be populated by seaboard_pyqt5.py at runtime
# It imports shared utilities from utils.py

from .utils import (
    create_styled_button,
    _lighten_color,
    _darken_color,
    SLIDER_STYLESHEET,
    _get_slider_multiplier,
    CollapsibleSection,
)

__all__ = [
    'create_styled_button',
    '_lighten_color',
    '_darken_color',
    'SLIDER_STYLESHEET',
    '_get_slider_multiplier',
    'CollapsibleSection',
    
    # These will be populated by seaboard_pyqt5.py:
    'MapCanvas',
    'GPSReceiver',
    'WebMercator',
    'global_route_recorder',
    'pause_all_cameras',
    'resume_all_cameras',
    'start_new_cameras',
]

# Placeholders - will be set by seaboard_pyqt5.py
MapCanvas = None
GPSReceiver = None
WebMercator = None
global_route_recorder = None
pause_all_cameras = None
resume_all_cameras = None
start_new_cameras = None

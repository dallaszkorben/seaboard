"""
CONFIGURATION TAB - System settings and application preferences

PURPOSE:
--------
This module contains the ConfTab class which allows users to configure
application behavior, GPS settings, camera parameters, map display options,
and route recording preferences. All settings are automatically saved to
~/.seaboard/seaboard.cfg

WHAT THIS SERVES:
-----------------
- Provides UI for all application configuration options
- Saves/loads configuration from INI-style config file
- Groups related settings into collapsible sections
- Allows users to customize GPS, camera, map, and recording behavior

IMPORT NOTE:
-----------
This module imports from tabs.utils for shared components:
- SLIDER_STYLESHEET: Consistent slider styling
- _get_slider_multiplier(): Smooth slider dragging
- CollapsibleSection: Reusable collapsible section widget
"""

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QCheckBox,
    QSlider, QComboBox, QScrollArea, QFrame, QGroupBox, QGridLayout,
    QSpinBox, QSizePolicy
)
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QFont

# PURPOSE: Import backend modules used by ConfTab
# WHY: ConfTab needs camera discovery to populate camera list, and GPS core for settings
# WHEN: During ConfTab initialization
# SERVES: Provides backend functionality to configuration UI
import cam_discovery

from .utils import SLIDER_STYLESHEET, _get_slider_multiplier, CollapsibleSection, ToggleSwitchWidget

VERTICAL_SPACE_BETWEEN_ELEMENTS=10

# PURPOSE: Consistent stylesheet for all collapsible section group boxes
# WHY: Eliminates code duplication when creating multiple sections with same styling
# WHEN: Used when creating GPS/Map section boxes (Coordinates, Metadata, Background, General, Record)
# SERVES: Provides unified visual appearance for all section group boxes
SECTION_BOX_STYLESHEET = """
    QGroupBox {
        border: 1px solid #ddd;
        border-radius: 4px;
        margin-top: 10px;
        padding-top: 10px;
        font-size: 12px;
        font-weight: bold;
        color: #333;
    }
    QGroupBox::title {
        subcontrol-origin: margin;
        left: 10px;
        padding: 0px 5px 0px 0px;
    }
"""

class ConfTab(QWidget):
    """CONFIGURATION TAB - System settings and application preferences

    PURPOSE:
    --------
    This tab allows you to configure application behavior, GPS settings, camera
    parameters, map display options, and route recording preferences. All settings
    are automatically saved to ~/.seaboard/see_board.cfg

    CONFIGURATION SECTIONS:
    -----------------------

    GPS SETTINGS:
      • GPS Device: Serial port for GPS receiver (/dev/ttyUSB0, /dev/ttyACM0, etc.)
      • Baud Rate: Serial communication speed (4800, 9600, 38400 bps)
      • Update Rate: How often GPS position updates (default 500ms)
      • Coordinate Format: Decimal degrees, DMS, or other formats
      • Auto-Connect: Automatically connect to GPS on startup

    CAMERA SETTINGS:
      • Camera Device: Select camera if multiple available
      • Resolution: Video resolution (640x480, 1280x720, 1920x1080)
      • Frame Rate: FPS (15, 30, 60)
      • Brightness: Adjust video brightness (-100 to +100)
      • Contrast: Adjust video contrast (-100 to +100)
      • Recording Codec: H264, H265, MJPEG
      • Recording Path: Where to save video files

    MAP SETTINGS:
      • Map Source: OpenStreetMap, satellite, terrain
      • Zoom Levels: Available zoom range (5-20)
      • Auto-Center on GPS: Enable/disable FOLLOW mode
      • Tile Cache: Store map tiles locally for offline use
      • Cache Size: Maximum cache size in MB

    ROUTE RECORDING:
      • Recording Path Color: Default color for new recordings
      • Point Interval: Distance/time between recorded GPS points
      • Auto-Record: Start recording on application launch
      • Database: Local SQLite database location
      • Export Format: GPX, CSV, or KML

    UI PREFERENCES:
      • Theme: Light, Dark, or System
      • Font Size: Adjust interface text size
      • Full Screen: Start in full-screen mode
      • Touchscreen: Enable/disable touchscreen gestures

    AUTO-SAVE BEHAVIOR:
    -------------------
    • Settings saved automatically when changed
    • No manual "Save" button needed
    • Config file: ~/.seaboard/see_board.cfg
    • Format: INI-style text configuration

    ADVANCED OPTIONS:
    ------------------
    • Database Optimization: Rebuild route database index
    • Cache Clear: Remove cached map tiles
    • Logs: View application debug logs
    • Factory Reset: Restore default configuration
    """

    # ========================================================================
    # GPS SECTION - SLIDER CONFIGURATION CONSTANTS
    # ========================================================================

    # PURPOSE: GPS General section slider ranges
    # WHY: Centralized configuration for easy modification
    # WHEN: Used during slider initialization in initUI()
    # SERVES: Single source of truth for min/max/step values
    # NOTE: STEP uses setSingleStep() for uniform stepping
    GPS_GENERAL_POLLING_INTERVAL_MIN = 1
    GPS_GENERAL_POLLING_INTERVAL_MAX = 10
    GPS_GENERAL_POLLING_INTERVAL_STEP = 1

    # PURPOSE: GPS Coordinates section slider ranges
    # WHY: Centralized configuration for easy modification
    # WHEN: Used for coordinate font size slider
    # SERVES: Single source of truth for min/max/step values
    GPS_COORDINATES_FONT_SIZE_MIN = 60
    GPS_COORDINATES_FONT_SIZE_MAX = 120
    GPS_COORDINATES_FONT_SIZE_STEP = 1

    # PURPOSE: GPS Metadata section slider ranges
    # WHY: Centralized configuration for easy modification
    # WHEN: Used for metadata font size slider
    # SERVES: Single source of truth for min/max/step values
    GPS_METADATA_FONT_SIZE_MIN = 8
    GPS_METADATA_FONT_SIZE_MAX = 48
    GPS_METADATA_FONT_SIZE_STEP = 1

    # PURPOSE: GPS Background section slider ranges
    # WHY: Centralized configuration for easy modification
    # WHEN: Used for background brightness slider
    # SERVES: Single source of truth for min/max/step values
    GPS_BACKGROUND_BRIGHTNESS_MIN = 0
    GPS_BACKGROUND_BRIGHTNESS_MAX = 100
    GPS_BACKGROUND_BRIGHTNESS_STEP = 10

    # ========================================================================
    # MAP SECTION - SLIDER CONFIGURATION CONSTANTS
    # ========================================================================

    MAP_GENERAL_PAN_STEP_MIN = 10
    MAP_GENERAL_PAN_STEP_MAX = 90
    MAP_GENERAL_PAN_STEP_STEP = 5

    MAP_RECORD_POSITION_RADIUS_MIN = 1
    MAP_RECORD_POSITION_RADIUS_MAX = 10
    MAP_RECORD_POSITION_RADIUS_STEP = 1

    MAP_RECORD_POSITION_FONT_SIZE_MIN = 6
    MAP_RECORD_POSITION_FONT_SIZE_MAX = 16
    MAP_RECORD_POSITION_FONT_SIZE_STEP = 1

    MAP_RECORD_PATH_WIDTH_MIN = 1
    MAP_RECORD_PATH_WIDTH_MAX = 8
    MAP_RECORD_PATH_WIDTH_STEP = 1

    # ========================================================================
    # CAMERA SECTION - SLIDER CONFIGURATION CONSTANTS
    # ========================================================================

    CAM_GENERAL_GRACE_PERIOD_MIN = 1
    CAM_GENERAL_GRACE_PERIOD_MAX = 120
    CAM_GENERAL_GRACE_PERIOD_STEP = 1

    CAM_LABEL_FONT_SIZE_MIN = 8
    CAM_LABEL_FONT_SIZE_MAX = 32
    CAM_LABEL_FONT_SIZE_STEP = 1

    def _setup_step_slider(self, slider, min_val, max_val, step):
        """
        PURPOSE: Universal slider setup that respects step increments
        WHY: All sliders should step by exact increments (5, 10, 2, etc.)
        WHEN: Called during slider initialization in initUI()
        SERVES: Single unified method for all slider configuration

        Args:
            slider: QSlider widget to configure
            min_val: Minimum value
            max_val: Maximum value
            step: Step increment

        Sets up slider to step by exact increments
        Slider position directly represents step count (0, 1, 2, 3...)
        """
        num_steps = int((max_val - min_val) / step)
        slider.setMinimum(0)
        slider.setMaximum(num_steps)
        slider.setSingleStep(1)

    def _slider_pos_to_value(self, slider_pos, min_val, step):
        """
        PURPOSE: Convert slider position to actual value based on step
        WHY: Slider position (0, 1, 2...) needs to map to actual values (min, min+step, min+2*step...)
        WHEN: When reading slider value
        SERVES: Converts discrete slider position to actual configuration value

        Args:
            slider_pos: Current slider position
            min_val: Minimum value
            step: Step increment

        Returns:
            Actual value at this position
        """
        return min_val + (slider_pos * step)

    def _value_to_slider_pos(self, value, min_val, step):
        """
        PURPOSE: Convert actual value to slider position based on step
        WHY: Actual value needs to map back to slider position for initialization
        WHEN: When setting initial slider value from config
        SERVES: Converts actual configuration value to discrete slider position
        
        Args:
            value: Actual configuration value
            min_val: Minimum value
            step: Step increment
        
        Returns:
            Slider position (0, 1, 2...)
        """
        return int((value - min_val) / step)

    def _get_color_button_stylesheet(self, bg_color_hex, text_color, is_selected):
        """
        PURPOSE: Build consistent stylesheet for color buttons
        WHY: Ensures all color buttons maintain consistent styling including rounded corners
        WHEN: Called when creating or updating color button styles
        SERVES: Single source of truth for color button appearance
        
        Args:
            bg_color_hex: Background color in hex format
            text_color: Text color (black or white)
            is_selected: Whether button is currently selected
        
        Returns:
            Complete stylesheet string with all properties
        """
        # Keep border width constant (4px) to prevent layout shift when selected
        # Only change border color to indicate selection state
        border_color = '#007AFF' if is_selected else '#ddd'
        return f"""
            QPushButton {{
                background-color: {bg_color_hex};
                color: {text_color};
                font-size: 10px;
                font-weight: bold;
                padding: 8px 12px;
                border: 4px solid {border_color};
                border-radius: 6px;
                min-width: 50px;
            }}
            QPushButton:hover {{
                border: 4px solid #007AFF;
                background-color: {bg_color_hex};
            }}
            QPushButton:pressed {{
                border: 4px solid #0051d5;
            }}
        """
        """
        PURPOSE: Convert actual value to slider position based on step
        WHY: Actual value needs to map back to slider position for initialization
        WHEN: When setting initial slider value from config
        SERVES: Converts actual configuration value to discrete slider position

        Args:
            value: Actual configuration value
            min_val: Minimum value
            step: Step increment

        Returns:
            Slider position (0, 1, 2...)
        """
        return int((value - min_val) / step)

    def __init__(self, config, main_window=None, scale_factor=1.0):
        super().__init__()
        self.config = config
        self.main_window = main_window
        self.scale_factor = scale_factor
        self.camera_section = None  # Will be set during initUI
        self.connected_cameras_layout = None  # Will be set during initUI for dynamic camera updates
        self.initUI()

    def initUI(self):
        # Common color button stylesheet template
        def get_button_stylesheet(bg_color_hex, text_color, is_selected):
            return f"""
                QPushButton {{
                    background-color: {bg_color_hex};
                    color: {text_color};
                    font-size: 10px;
                    font-weight: bold;
                    padding: 8px 12px;
                    border: {'4px solid #007AFF' if is_selected else '2px solid #ddd'};
                    border-radius: 6px;
                    min-width: 50px;
                }}
                QPushButton:hover {{
                    border: 3px solid #007AFF;
                    background-color: {bg_color_hex};
                }}
                QPushButton:pressed {{
                    border: 4px solid #0051d5;
                }}
            """

        layout = QVBoxLayout()

        # ==============================
        # ===                        ===
        # === Create scrollable area ===
        # ===                        ===
        # ==============================

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("""
            QScrollArea {
                background-color: #f5f5f5;
                border: none;
            }
            QScrollBar:vertical {
                border: none;
                background-color: #f5f5f5;
                width: 20px;
                margin: 0px;
            }
            QScrollBar::handle:vertical {
                background-color: #007AFF;
                border: 1px solid #0051d5;
                border-radius: 8px;
                min-height: 30px;
                margin: 3px 2px;
            }
            QScrollBar::handle:vertical:hover {
                background-color: #0051d5;
                border: 1px solid #003d9e;
            }
            QScrollBar::handle:vertical:pressed {
                background-color: #003d9e;
                border: 1px solid #002570;
            }
            QScrollBar::up-arrow:vertical {
                width: 0px;
                height: 0px;
            }
            QScrollBar::down-arrow:vertical {
                width: 0px;
                height: 0px;
            }
            QScrollBar::add-line:vertical {
                height: 0px;
            }
            QScrollBar::sub-line:vertical {
                height: 0px;
            }
            }
        """)
        scroll_widget = QWidget()
        scroll_widget.setStyleSheet("background-color: #f5f5f5;")
        scroll_layout = QVBoxLayout()
        scroll_layout.setSpacing(15)
        scroll_layout.setContentsMargins(10, 10, 10, 10)

        # ================================
        # ===                          ===
        # == GPS SECTION (COLLAPSIBLE) ===
        # ===                          ===
        # ================================

        gps_section = CollapsibleSection("GPS")

        # ============================================
        # === General group box (with 1px border) ===
        # ============================================

        general_box = QGroupBox("General")
        general_box.setStyleSheet(SECTION_BOX_STYLESHEET)
        general_layout = QVBoxLayout()
        general_layout.setContentsMargins(10, 5, 10, 5)
        general_layout.setSpacing(5)

        # Polling interval slider
        polling_layout = QHBoxLayout()
        polling_label = QLabel("Polling Interval:")
        polling_label.setStyleSheet("font-size: 12px; color: #333; min-width: 100px; border: none;")
        polling_layout.addWidget(polling_label)

        self.polling_interval_slider = QSlider(Qt.Horizontal)
        # PURPOSE: Use universal step-based slider setup
        # WHY: Respects GPS_GENERAL_POLLING_INTERVAL_STEP constant
        # WHEN: During slider initialization
        # SERVES: Exact step increments (1, 2, 3... seconds)
        self._setup_step_slider(
            self.polling_interval_slider,
            self.GPS_GENERAL_POLLING_INTERVAL_MIN,
            self.GPS_GENERAL_POLLING_INTERVAL_MAX,
            self.GPS_GENERAL_POLLING_INTERVAL_STEP

        )
        self.polling_interval_slider.setTickPosition(QSlider.NoTicks)
        self.polling_interval_slider.setStyleSheet(SLIDER_STYLESHEET)

        polling_interval = self.config.get_int('gps', 'general', 'polling_interval', default=2)
        slider_pos = self._value_to_slider_pos(polling_interval, self.GPS_GENERAL_POLLING_INTERVAL_MIN, self.GPS_GENERAL_POLLING_INTERVAL_STEP)
        self.polling_interval_slider.setValue(slider_pos)

        self.polling_interval_slider.valueChanged.connect(self.save_config)
        polling_layout.addWidget(self.polling_interval_slider)

        self.polling_interval_value = QLabel(f"{self._slider_pos_to_value(self.polling_interval_slider.value(), self.GPS_GENERAL_POLLING_INTERVAL_MIN, self.GPS_GENERAL_POLLING_INTERVAL_STEP)} s")
        self.polling_interval_value.setStyleSheet("font-size: 12px; color: #007AFF; font-weight: bold; min-width: 50px; text-align: right; border: none;")
        self.polling_interval_value.setAlignment(Qt.AlignRight)
        self.polling_interval_slider.valueChanged.connect(lambda v: self.polling_interval_value.setText(f"{self._slider_pos_to_value(v, self.GPS_GENERAL_POLLING_INTERVAL_MIN, self.GPS_GENERAL_POLLING_INTERVAL_STEP)} s"))
        polling_layout.addWidget(self.polling_interval_value)
        general_layout.addLayout(polling_layout)

        general_box.setLayout(general_layout)

        # ===============================================
        # === Coordinates group box (with 1px border) ===
        # ===============================================

        coord_box = QGroupBox("Coordinates")
        coord_box.setStyleSheet(SECTION_BOX_STYLESHEET)
        coord_layout = QVBoxLayout()
        coord_layout.setContentsMargins(10, 5, 10, 5)
        coord_layout.setSpacing(5)

        # Show DMS Decimals checkbox
        dms_layout = QHBoxLayout()
        dms_label = QLabel("Show DMS Decimals:")
        dms_label.setStyleSheet("font-size: 12px; color: #333; border: none;")
        dms_layout.addWidget(dms_label)
        self.dms_switch = ToggleSwitchWidget(
            initial_state=self.config.get_bool('gps', 'coordinates', 'show_dms_decimals', default=False))
        self.dms_switch.toggled.connect(self.save_config)
        dms_layout.addWidget(self.dms_switch)
        dms_layout.addStretch()
        coord_layout.addLayout(dms_layout)

        # Font size
        font_layout = QHBoxLayout()
        font_label = QLabel("Font Size:")
        font_label.setStyleSheet("font-size: 12px; color: #333; min-width: 80px; border: none;")
        font_layout.addWidget(font_label)

        self.font_size_slider = QSlider(Qt.Horizontal)
        # PURPOSE: Use universal step-based slider with smooth dragging multiplier
        # WHY: Respects GPS_COORDINATES_FONT_SIZE_STEP constant with smooth dragging
        # WHEN: During slider initialization
        # SERVES: Exact step increments (5px: 60, 65, 70, 75...) with smooth feel
        self._setup_step_slider(
            self.font_size_slider,
            self.GPS_COORDINATES_FONT_SIZE_MIN,
            self.GPS_COORDINATES_FONT_SIZE_MAX,
            self.GPS_COORDINATES_FONT_SIZE_STEP

        )
        self.font_size_slider.setTickPosition(QSlider.NoTicks)
        self.font_size_slider.setStyleSheet(SLIDER_STYLESHEET)

        font_size = self.config.get_int('gps', 'coordinates', 'font_size', default=65)
        slider_pos = self._value_to_slider_pos(font_size, self.GPS_COORDINATES_FONT_SIZE_MIN, self.GPS_COORDINATES_FONT_SIZE_STEP)
        self.font_size_slider.setValue(slider_pos)

        self.font_size_slider.valueChanged.connect(self.save_config)
        font_layout.addWidget(self.font_size_slider)

        self.font_size_value = QLabel(f"{self._slider_pos_to_value(self.font_size_slider.value(), self.GPS_COORDINATES_FONT_SIZE_MIN, self.GPS_COORDINATES_FONT_SIZE_STEP)} px")
        self.font_size_value.setStyleSheet("font-size: 12px; color: #007AFF; font-weight: bold; min-width: 45px; text-align: right; border: none;")
        self.font_size_value.setAlignment(Qt.AlignRight)
        self.font_size_slider.valueChanged.connect(lambda v: self.font_size_value.setText(f"{self._slider_pos_to_value(v, self.GPS_COORDINATES_FONT_SIZE_MIN, self.GPS_COORDINATES_FONT_SIZE_STEP)} px"))
        font_layout.addWidget(self.font_size_value)
        coord_layout.addLayout(font_layout)

        # Color
        color_layout = QHBoxLayout()
        color_label = QLabel("Color:")
        color_label.setStyleSheet("font-size: 12px; color: #333; min-width: 80px; border: none;")
        color_layout.addWidget(color_label)

        saved_coord_color = self.config.get_str('gps', 'coordinates', 'color', default='lime')
        self.coord_color_buttons = {}
        colors = {
            'yellow': '#FFFF00',
            'white': '#FFFFFF',
            'cyan': '#00FFFF',
            'lime': '#00FF00',
            'red': '#FF0000',
            'orange': '#FFA500',
        }

        for color_name, color_hex in colors.items():
            btn = QPushButton(color_name.upper())
            text_color = '#000000' if color_name in ['yellow', 'white', 'cyan', 'lime'] else '#FFFFFF'
            is_selected = saved_coord_color == color_name
            btn.setStyleSheet(self._get_color_button_stylesheet(color_hex, text_color, is_selected))
            btn.clicked.connect(lambda checked, c=color_name: self.set_coord_color(c))
            self.coord_color_buttons[color_name] = btn
            color_layout.addWidget(btn)

        self.selected_coord_color = saved_coord_color
        color_layout.addStretch()
        coord_layout.addLayout(color_layout)
        coord_box.setLayout(coord_layout)

        # ============================================
        # === Metadata group box (with 1px border) ===
        # ============================================

        meta_box = QGroupBox("Metadata")
        meta_box.setStyleSheet(SECTION_BOX_STYLESHEET)
        meta_layout = QVBoxLayout()
        meta_layout.setContentsMargins(10, 5, 10, 5)
        meta_layout.setSpacing(5)

        # Font size
        meta_font_layout = QHBoxLayout()
        meta_font_label = QLabel("Font Size:")
        meta_font_label.setStyleSheet("font-size: 12px; color: #333; min-width: 80px; border: none;")
        meta_font_layout.addWidget(meta_font_label)

        self.meta_font_size_slider = QSlider(Qt.Horizontal)
        # PURPOSE: Use universal step-based slider with smooth dragging multiplier
        # WHY: Respects GPS_METADATA_FONT_SIZE_STEP constant
        # WHEN: During slider initialization
        # SERVES: Exact step increments (2px: 8, 10, 12, 14...) with smooth feel
        self._setup_step_slider(
            self.meta_font_size_slider,
            self.GPS_METADATA_FONT_SIZE_MIN,
            self.GPS_METADATA_FONT_SIZE_MAX,
            self.GPS_METADATA_FONT_SIZE_STEP

        )
        self.meta_font_size_slider.setTickPosition(QSlider.NoTicks)
        self.meta_font_size_slider.setStyleSheet(SLIDER_STYLESHEET)

        try:
            meta_font_size = self.config.get_int('gps', 'metadata', 'font_size', default=12)
            slider_pos = self._value_to_slider_pos(meta_font_size, self.GPS_METADATA_FONT_SIZE_MIN, self.GPS_METADATA_FONT_SIZE_STEP)
            self.meta_font_size_slider.setValue(slider_pos)
        except:
            self.meta_font_size_slider.setValue(0)

        self.meta_font_size_slider.valueChanged.connect(self.save_config)
        meta_font_layout.addWidget(self.meta_font_size_slider)

        self.meta_font_size_value = QLabel(f"{self._slider_pos_to_value(self.meta_font_size_slider.value(), self.GPS_METADATA_FONT_SIZE_MIN, self.GPS_METADATA_FONT_SIZE_STEP)} px")
        self.meta_font_size_value.setStyleSheet("font-size: 12px; color: #007AFF; font-weight: bold; min-width: 45px; text-align: right; border: none;")
        self.meta_font_size_value.setAlignment(Qt.AlignRight)
        self.meta_font_size_slider.valueChanged.connect(lambda v: self.meta_font_size_value.setText(f"{self._slider_pos_to_value(v, self.GPS_METADATA_FONT_SIZE_MIN, self.GPS_METADATA_FONT_SIZE_STEP)} px"))
        meta_font_layout.addWidget(self.meta_font_size_value)
        meta_layout.addLayout(meta_font_layout)

        # Color
        meta_color_layout = QHBoxLayout()
        meta_color_label = QLabel("Color:")
        meta_color_label.setStyleSheet("font-size: 12px; color: #333; min-width: 80px; border: none;")
        meta_color_layout.addWidget(meta_color_label)

        saved_meta_color = self.config.get_str('gps', 'metadata', 'color', default='white')
        self.meta_color_buttons = {}

        for color_name, color_hex in colors.items():
            btn = QPushButton(color_name.upper())
            text_color = '#000000' if color_name in ['yellow', 'white', 'cyan', 'lime'] else '#FFFFFF'
            is_selected = saved_meta_color == color_name
            btn.setStyleSheet(self._get_color_button_stylesheet(color_hex, text_color, is_selected))
            btn.clicked.connect(lambda checked, c=color_name: self.set_meta_color(c))
            self.meta_color_buttons[color_name] = btn
            meta_color_layout.addWidget(btn)

        self.selected_meta_color = saved_meta_color
        meta_color_layout.addStretch()
        meta_layout.addLayout(meta_color_layout)
        meta_box.setLayout(meta_layout)

        # ==============================================
        # === Background group box (with 1px border) ===
        # ==============================================

        bg_box = QGroupBox("Background")
        bg_box.setStyleSheet(SECTION_BOX_STYLESHEET)
        bg_layout = QVBoxLayout()
        bg_layout.setContentsMargins(10, 5, 10, 5)
        bg_layout.setSpacing(5)

        # Background color selection
        bg_color_layout = QHBoxLayout()
        bg_color_label = QLabel("Color:")
        bg_color_label.setStyleSheet("font-size: 12px; color: #333; min-width: 80px; border: none;")
        bg_color_layout.addWidget(bg_color_label)

        saved_bg_color = self.config.get_str('gps', 'background', 'color', default='black')
        self.bg_color_buttons = {}

        # HSV color definitions: (Hue, Saturation, Value_max)
        bg_colors = {
            'black': (0, 0, 40),      # H irrelevant, S=0, V goes 0-40
            'blue': (225, 100, 40),   # H=225, S=100, V goes 0-40
            'green': (114, 100, 40),  # H=114, S=100, V goes 0-40
            'red': (0, 100, 40),      # H=0, S=100, V goes 0-40
        }

        for color_name in ['black', 'blue', 'green', 'red']:
            hsv = bg_colors[color_name]
            # Get RGB for the max value (100 slider) for button display
            rgb_max = self.hsv_to_rgb(hsv[0], hsv[1], hsv[2])
            rgb_hex = f"#{rgb_max[0]:02x}{rgb_max[1]:02x}{rgb_max[2]:02x}"

            btn = QPushButton(color_name.upper())
            is_selected = saved_bg_color == color_name
            btn.setStyleSheet(self._get_color_button_stylesheet(rgb_hex, '#FFFFFF', is_selected))
            # Connect button click
            btn.clicked.connect(lambda checked, c=color_name: self.set_bg_color(c))
            self.bg_color_buttons[color_name] = btn
            bg_color_layout.addWidget(btn)

        self.selected_bg_color = saved_bg_color
        bg_color_layout.addStretch()
        bg_layout.addLayout(bg_color_layout)

        # Background brightness slider
        bg_slider_layout = QHBoxLayout()
        bg_label = QLabel("Brightness:")
        bg_label.setStyleSheet("font-size: 12px; color: #333; min-width: 80px; border: none;")
        bg_slider_layout.addWidget(bg_label)

        saved_brightness = self.config.get_int('gps', 'background', 'brightness', default=0)
        self.bg_brightness_slider = QSlider(Qt.Horizontal)
        # PURPOSE: Use universal step-based slider with smooth dragging multiplier
        # WHY: Respects GPS_BACKGROUND_BRIGHTNESS_STEP constant
        # WHEN: During slider initialization
        # SERVES: Exact step increments (10: 0, 10, 20, 30...) with smooth feel
        self._setup_step_slider(
            self.bg_brightness_slider,
            self.GPS_BACKGROUND_BRIGHTNESS_MIN,
            self.GPS_BACKGROUND_BRIGHTNESS_MAX,
            self.GPS_BACKGROUND_BRIGHTNESS_STEP

        )
        self.bg_brightness_slider.setTickPosition(QSlider.NoTicks)
        self.bg_brightness_slider.setStyleSheet(SLIDER_STYLESHEET)

        saved_brightness = self.config.get_int('gps', 'background', 'brightness', default=0)
        slider_pos = self._value_to_slider_pos(saved_brightness, self.GPS_BACKGROUND_BRIGHTNESS_MIN, self.GPS_BACKGROUND_BRIGHTNESS_STEP)
        self.bg_brightness_slider.setValue(slider_pos)
        self.bg_brightness_slider.valueChanged.connect(self.on_bg_brightness_changed)
        self.bg_brightness_slider.valueChanged.connect(self.save_config)
        bg_slider_layout.addWidget(self.bg_brightness_slider)

        self.bg_brightness_value = QLabel(f"{self._slider_pos_to_value(self.bg_brightness_slider.value(), self.GPS_BACKGROUND_BRIGHTNESS_MIN, self.GPS_BACKGROUND_BRIGHTNESS_STEP)}")
        self.bg_brightness_value.setStyleSheet("font-size: 12px; color: #007AFF; font-weight: bold; min-width: 45px; text-align: right; border: none;")
        self.bg_brightness_value.setAlignment(Qt.AlignRight)
        self.bg_brightness_slider.valueChanged.connect(lambda v: self.bg_brightness_value.setText(str(self._slider_pos_to_value(v, self.GPS_BACKGROUND_BRIGHTNESS_MIN, self.GPS_BACKGROUND_BRIGHTNESS_STEP))))
        bg_slider_layout.addWidget(self.bg_brightness_value)

        bg_layout.addLayout(bg_slider_layout)
        bg_box.setLayout(bg_layout)

        # Add all GPS-related content to the GPS collapsible section
        gps_section.add_to_layout(general_box)
        gps_section.add_to_layout(coord_box)
        gps_section.add_to_layout(meta_box)
        gps_section.add_to_layout(bg_box)
        scroll_layout.addWidget(gps_section)

        scroll_layout.addSpacing(10)

        # =================================
        # ===                           ===
        # === MAP SECTION (COLLAPSIBLE) ===
        # ===                           ===
        # =================================

        map_section = CollapsibleSection("Map")

        # ===========================================
        # === General group box (with 1px border) ===
        # ===========================================

        general_box = QGroupBox("General")
        general_box.setStyleSheet(SECTION_BOX_STYLESHEET)
        general_layout = QVBoxLayout()
        general_layout.setContentsMargins(10, 5, 10, 5)
        general_layout.setSpacing(5)

        # ------------------------------------------------------
        # --- Pan step size slider (pixels per button click) ---
        # ------------------------------------------------------

        pan_step_layout = QHBoxLayout()
        pan_step_label = QLabel("Pan step:")
        pan_step_label.setStyleSheet("font-size: 12px; color: #333; min-width: 100px; border: none;")
        pan_step_layout.addWidget(pan_step_label)

        self.pan_step_pixels_slider = QSlider(Qt.Horizontal)
        # PURPOSE: Use universal step-based slider with smooth dragging multiplier
        # WHY: Respects MAP_GENERAL_PAN_STEP_STEP constant
        # WHEN: During slider initialization
        # SERVES: Exact step increments (5px: 10, 15, 20...) with smooth feel
        self._setup_step_slider(
            self.pan_step_pixels_slider,
            self.MAP_GENERAL_PAN_STEP_MIN,
            self.MAP_GENERAL_PAN_STEP_MAX,
            self.MAP_GENERAL_PAN_STEP_STEP

        )
        self.pan_step_pixels_slider.setTickPosition(QSlider.NoTicks)
        self.pan_step_pixels_slider.setStyleSheet(SLIDER_STYLESHEET)

        pan_step_pixels = self.config.get_int('map', 'general', 'pan_step_pixels', default=16)
        slider_pos = self._value_to_slider_pos(pan_step_pixels, self.MAP_GENERAL_PAN_STEP_MIN, self.MAP_GENERAL_PAN_STEP_STEP)
        self.pan_step_pixels_slider.setValue(slider_pos)

        self.pan_step_pixels_slider.valueChanged.connect(self.save_config)
        pan_step_layout.addWidget(self.pan_step_pixels_slider)

        self.pan_step_pixels_value = QLabel(f"{self._slider_pos_to_value(self.pan_step_pixels_slider.value(), self.MAP_GENERAL_PAN_STEP_MIN, self.MAP_GENERAL_PAN_STEP_STEP)} px")
        self.pan_step_pixels_value.setStyleSheet("font-size: 12px; color: #007AFF; font-weight: bold; min-width: 45px; text-align: right; border: none;")
        self.pan_step_pixels_value.setAlignment(Qt.AlignRight)
        self.pan_step_pixels_slider.valueChanged.connect(lambda v: self.pan_step_pixels_value.setText(f"{self._slider_pos_to_value(v, self.MAP_GENERAL_PAN_STEP_MIN, self.MAP_GENERAL_PAN_STEP_STEP)} px"))
        pan_step_layout.addWidget(self.pan_step_pixels_value)
        general_layout.addLayout(pan_step_layout)

        general_box.setLayout(general_layout)

        # ==========================================
        # === Record group box (with 1px border) ===
        # ==========================================

        record_box = QGroupBox("Record")
        record_box.setStyleSheet(SECTION_BOX_STYLESHEET)
        record_layout = QVBoxLayout()
        record_layout.setContentsMargins(10, 5, 10, 5)
        record_layout.setSpacing(5)

        # ---------------------------
        # --- Time based sampling ---
        # ---------------------------

        time_layout = QHBoxLayout()
        time_label = QLabel("Time based:")
        time_label.setStyleSheet("font-size: 12px; color: #333; min-width: 80px; border: none;")
        time_layout.addWidget(time_label)

        self.time_buttons = {}
        times = ["10s", "15s", "20s", "30s"]

        # Load saved time selection
        # PURPOSE: Read time_based_sampling from config and select matching button
        # WHY: Config stores integer (15), but buttons show "15s" format
        # WHEN: During CONF tab initialization
        # SERVES: Show current time-based sampling setting
        saved_time_value = self.config.get_int('map', 'record', 'time_based_sampling', default=15)
        saved_time = f"{saved_time_value}s"  # Convert to "15s" format to match buttons

        for time_str in times:
            btn = QPushButton(time_str)
            is_selected = time_str == saved_time
            btn.setStyleSheet(get_button_stylesheet("#2196F3", "white", is_selected))
            btn.setCheckable(True)
            btn.setChecked(is_selected)
            btn.clicked.connect(lambda checked, t=time_str: self.on_time_selected(t))
            self.time_buttons[time_str] = btn
            time_layout.addWidget(btn)

        self.selected_time = saved_time

        time_layout.addStretch()
        record_layout.addLayout(time_layout)

        # -----------------
        # -- Path Color ---
        # -----------------

        color_layout = QHBoxLayout()
        color_label = QLabel("Path color:")
        color_label.setStyleSheet("font-size: 12px; color: #333; min-width: 80px; border: none;")
        color_layout.addWidget(color_label)

        saved_rec_color = self.config.get_str('map', 'record', 'path_color', default='RED')
        self.rec_color_buttons = {}
        rec_colors = {
            'RED': '#FF0000',
            'BLUE': '#0000FF',
            'GREEN': '#00FF00',
            'YELLOW': '#FFFF00',
            'CYAN': '#00FFFF',
            'MAGENTA': '#FF00FF',
            'ORANGE': '#FFA500',
            'PURPLE': '#800080',
        }

        for color_name, color_hex in rec_colors.items():
            btn = QPushButton(color_name.upper())
            text_color = '#000000' if color_name in ['YELLOW', 'CYAN'] else '#FFFFFF'
            is_selected = saved_rec_color == color_name
            # Use unified stylesheet template
            btn.setStyleSheet(self._get_color_button_stylesheet(color_hex, text_color, is_selected))
            btn.clicked.connect(lambda checked, c=color_name: self.on_rec_color_selected(c))
            self.rec_color_buttons[color_name] = btn
            color_layout.addWidget(btn)

        self.selected_rec_color = saved_rec_color
        color_layout.addStretch()
        record_layout.addLayout(color_layout)

        # -------------------------
        # --- Path width slider ---
        # -------------------------

        path_width_layout = QHBoxLayout()
        path_width_label = QLabel("Path width:")
        path_width_label.setStyleSheet("font-size: 12px; color: #333; min-width: 100px; border: none;")
        path_width_layout.addWidget(path_width_label)

        self.path_width_slider = QSlider(Qt.Horizontal)
        # PURPOSE: Use universal step-based slider with smooth dragging multiplier
        # WHY: Respects MAP_RECORD_PATH_WIDTH_STEP constant
        # WHEN: During slider initialization
        # SERVES: Exact step increments (1px: 1, 2, 3...) with smooth feel
        self._setup_step_slider(
            self.path_width_slider,
            self.MAP_RECORD_PATH_WIDTH_MIN,
            self.MAP_RECORD_PATH_WIDTH_MAX,
            self.MAP_RECORD_PATH_WIDTH_STEP

        )
        self.path_width_slider.setTickPosition(QSlider.NoTicks)
        self.path_width_slider.setStyleSheet(SLIDER_STYLESHEET)

        path_width = self.config.get_int('map', 'record', 'path_width', default=1)
        slider_pos = self._value_to_slider_pos(path_width, self.MAP_RECORD_PATH_WIDTH_MIN, self.MAP_RECORD_PATH_WIDTH_STEP)
        self.path_width_slider.setValue(slider_pos)

        self.path_width_slider.valueChanged.connect(self.save_config)
        path_width_layout.addWidget(self.path_width_slider)

        self.path_width_value = QLabel(f"{self._slider_pos_to_value(self.path_width_slider.value(), self.MAP_RECORD_PATH_WIDTH_MIN, self.MAP_RECORD_PATH_WIDTH_STEP)} px")
        self.path_width_value.setStyleSheet("font-size: 12px; color: #007AFF; font-weight: bold; min-width: 45px; text-align: right; border: none;")
        self.path_width_value.setAlignment(Qt.AlignRight)
        self.path_width_slider.valueChanged.connect(lambda v: self.path_width_value.setText(f"{self._slider_pos_to_value(v, self.MAP_RECORD_PATH_WIDTH_MIN, self.MAP_RECORD_PATH_WIDTH_STEP)} px"))
        path_width_layout.addWidget(self.path_width_value)
        record_layout.addLayout(path_width_layout)

        # ------------------------------
        # --- Position radius slider ---
        # ------------------------------

        radius_layout = QHBoxLayout()
        radius_label = QLabel("Position radius:")
        radius_label.setStyleSheet("font-size: 12px; color: #333; min-width: 100px; border: none;")
        radius_layout.addWidget(radius_label)

        self.position_radius_slider = QSlider(Qt.Horizontal)
        # PURPOSE: Use universal step-based slider with smooth dragging multiplier
        # WHY: Respects MAP_RECORD_POSITION_RADIUS_STEP constant
        # WHEN: During slider initialization
        # SERVES: Exact step increments (1px: 1, 2, 3...) with smooth feel
        self._setup_step_slider(
            self.position_radius_slider,
            self.MAP_RECORD_POSITION_RADIUS_MIN,
            self.MAP_RECORD_POSITION_RADIUS_MAX,
            self.MAP_RECORD_POSITION_RADIUS_STEP

        )
        self.position_radius_slider.setTickPosition(QSlider.NoTicks)
        self.position_radius_slider.setStyleSheet(SLIDER_STYLESHEET)

        position_radius = self.config.get_int('map', 'record', 'position_radius', default=2)
        slider_pos = self._value_to_slider_pos(position_radius, self.MAP_RECORD_POSITION_RADIUS_MIN, self.MAP_RECORD_POSITION_RADIUS_STEP)
        self.position_radius_slider.setValue(slider_pos)

        self.position_radius_slider.valueChanged.connect(self.save_config)
        radius_layout.addWidget(self.position_radius_slider)

        self.position_radius_value = QLabel(f"{self._slider_pos_to_value(self.position_radius_slider.value(), self.MAP_RECORD_POSITION_RADIUS_MIN, self.MAP_RECORD_POSITION_RADIUS_STEP)} px")
        self.position_radius_value.setStyleSheet("font-size: 12px; color: #007AFF; font-weight: bold; min-width: 45px; text-align: right; border: none;")
        self.position_radius_value.setAlignment(Qt.AlignRight)
        self.position_radius_slider.valueChanged.connect(lambda v: self.position_radius_value.setText(f"{self._slider_pos_to_value(v, self.MAP_RECORD_POSITION_RADIUS_MIN, self.MAP_RECORD_POSITION_RADIUS_STEP)} px"))
        radius_layout.addWidget(self.position_radius_value)
        record_layout.addLayout(radius_layout)

        # ---------------------------------
        # --- Position font size slider ---
        # ---------------------------------

        pos_font_layout = QHBoxLayout()
        pos_font_label = QLabel("Position font:")
        pos_font_label.setStyleSheet("font-size: 12px; color: #333; min-width: 100px; border: none;")
        pos_font_layout.addWidget(pos_font_label)

        self.position_font_size_slider = QSlider(Qt.Horizontal)
        # PURPOSE: Use universal step-based slider with smooth dragging multiplier
        # WHY: Respects MAP_RECORD_POSITION_FONT_SIZE_STEP constant
        # WHEN: During slider initialization
        # SERVES: Exact step increments (1pt: 6, 7, 8...) with smooth feel
        self._setup_step_slider(
            self.position_font_size_slider,
            self.MAP_RECORD_POSITION_FONT_SIZE_MIN,
            self.MAP_RECORD_POSITION_FONT_SIZE_MAX,
            self.MAP_RECORD_POSITION_FONT_SIZE_STEP

        )
        self.position_font_size_slider.setTickPosition(QSlider.NoTicks)
        self.position_font_size_slider.setStyleSheet(SLIDER_STYLESHEET)

        position_font_size = self.config.get_int('map', 'record', 'position_font_size', default=8)
        slider_pos = self._value_to_slider_pos(position_font_size, self.MAP_RECORD_POSITION_FONT_SIZE_MIN, self.MAP_RECORD_POSITION_FONT_SIZE_STEP)
        self.position_font_size_slider.setValue(slider_pos)

        self.position_font_size_slider.valueChanged.connect(self.save_config)
        pos_font_layout.addWidget(self.position_font_size_slider)

        self.position_font_size_value = QLabel(f"{self._slider_pos_to_value(self.position_font_size_slider.value(), self.MAP_RECORD_POSITION_FONT_SIZE_MIN, self.MAP_RECORD_POSITION_FONT_SIZE_STEP)} pt")
        self.position_font_size_value.setStyleSheet("font-size: 12px; color: #007AFF; font-weight: bold; min-width: 45px; text-align: right; border: none;")
        self.position_font_size_value.setAlignment(Qt.AlignRight)
        self.position_font_size_slider.valueChanged.connect(lambda v: self.position_font_size_value.setText(f"{self._slider_pos_to_value(v, self.MAP_RECORD_POSITION_FONT_SIZE_MIN, self.MAP_RECORD_POSITION_FONT_SIZE_STEP)} pt"))
        pos_font_layout.addWidget(self.position_font_size_value)
        record_layout.addLayout(pos_font_layout)

        record_box.setLayout(record_layout)

        map_section.add_to_layout(general_box)
        map_section.add_to_layout(record_box)
        scroll_layout.addWidget(map_section)

        scroll_layout.addSpacing(10)

        # ====================================
        # ===                              ===
        # === CAMERA SECTION (COLLAPSIBLE) ===
        # ===                              ===
        # ====================================

        self.camera_section = CollapsibleSection("Camera")
        camera_section = self.camera_section

        # ==========================================
        # === General group box (with 1px border) ===
        # ==========================================

        general_cam_box = QGroupBox("General")
        general_cam_box.setStyleSheet(SECTION_BOX_STYLESHEET)
        general_cam_layout = QVBoxLayout()
        general_cam_layout.setContentsMargins(10, 5, 10, 5)
        general_cam_layout.setSpacing(5)

        # ─── GRACE PERIOD SLIDER ───
        grace_period_layout = QHBoxLayout()
        grace_label = QLabel("No Signal Grace Period:")
        grace_label.setStyleSheet("font-size: 12px; color: #333; min-width: 160px; border: none;")
        grace_period_layout.addWidget(grace_label)

        saved_grace_period = self.config.get_int('cam', 'general', 'no_signal_grace_period', default=10)
        self.grace_period_slider = QSlider(Qt.Horizontal)
        # PURPOSE: Use universal step-based slider with smooth dragging multiplier
        # WHY: Respects CAM_GENERAL_GRACE_PERIOD_STEP constant
        # WHEN: During slider initialization
        # SERVES: Exact step increments (5s: 1, 6, 11, 16...) with smooth feel
        self._setup_step_slider(
            self.grace_period_slider,
            self.CAM_GENERAL_GRACE_PERIOD_MIN,
            self.CAM_GENERAL_GRACE_PERIOD_MAX,
            self.CAM_GENERAL_GRACE_PERIOD_STEP

        )
        self.grace_period_slider.setTickPosition(QSlider.NoTicks)
        self.grace_period_slider.setStyleSheet(SLIDER_STYLESHEET)

        slider_pos = self._value_to_slider_pos(saved_grace_period, self.CAM_GENERAL_GRACE_PERIOD_MIN, self.CAM_GENERAL_GRACE_PERIOD_STEP)
        self.grace_period_slider.blockSignals(True)
        self.grace_period_slider.setValue(slider_pos)
        self.grace_period_slider.blockSignals(False)

        self.grace_period_slider.valueChanged.connect(self.on_grace_period_changed)
        self.grace_period_slider.valueChanged.connect(self.on_grace_period_released)
        grace_period_layout.addWidget(self.grace_period_slider)

        self.grace_period_value = QLabel(f"{self._slider_pos_to_value(self.grace_period_slider.value(), self.CAM_GENERAL_GRACE_PERIOD_MIN, self.CAM_GENERAL_GRACE_PERIOD_STEP)} s")
        self.grace_period_value.setStyleSheet("font-size: 12px; color: #007AFF; font-weight: bold; min-width: 45px; text-align: right; border: none;")
        self.grace_period_value.setAlignment(Qt.AlignRight)
        self.grace_period_slider.valueChanged.connect(lambda v: self.grace_period_value.setText(f"{self._slider_pos_to_value(v, self.CAM_GENERAL_GRACE_PERIOD_MIN, self.CAM_GENERAL_GRACE_PERIOD_STEP)} s"))
        grace_period_layout.addWidget(self.grace_period_value)

        general_cam_layout.addLayout(grace_period_layout)
        general_cam_box.setLayout(general_cam_layout)

        # ==========================================
        # === Label group box (with 1px border) ===
        # ==========================================

        label_box = QGroupBox("Label")
        label_box.setStyleSheet(SECTION_BOX_STYLESHEET)
        label_layout = QVBoxLayout()
        label_layout.setContentsMargins(10, 5, 10, 5)
        label_layout.setSpacing(5)

        # Camera Label Font Size
        font_size_layout = QHBoxLayout()
        font_size_label = QLabel("Font Size:")
        font_size_label.setStyleSheet("font-size: 12px; color: #333; min-width: 100px; border: none;")
        font_size_layout.addWidget(font_size_label)

        saved_label_font_size = self.config.get_int('cam', 'label', 'font_size', default=16)
        self.camera_label_font_size_slider = QSlider(Qt.Horizontal)
        # PURPOSE: Use universal step-based slider with smooth dragging multiplier
        # WHY: Respects CAM_LABEL_FONT_SIZE_STEP constant
        # WHEN: During slider initialization
        # SERVES: Exact step increments (2px: 8, 10, 12...) with smooth feel
        self._setup_step_slider(
            self.camera_label_font_size_slider,
            self.CAM_LABEL_FONT_SIZE_MIN,
            self.CAM_LABEL_FONT_SIZE_MAX,
            self.CAM_LABEL_FONT_SIZE_STEP

        )
        self.camera_label_font_size_slider.setTickPosition(QSlider.NoTicks)
        self.camera_label_font_size_slider.setStyleSheet(SLIDER_STYLESHEET)

        slider_pos = self._value_to_slider_pos(saved_label_font_size, self.CAM_LABEL_FONT_SIZE_MIN, self.CAM_LABEL_FONT_SIZE_STEP)
        self.camera_label_font_size_slider.blockSignals(True)
        self.camera_label_font_size_slider.setValue(slider_pos)
        self.camera_label_font_size_slider.blockSignals(False)

        self.camera_label_font_size_slider.valueChanged.connect(self.save_config)
        font_size_layout.addWidget(self.camera_label_font_size_slider)

        self.camera_label_font_size_value = QLabel(f"{self._slider_pos_to_value(self.camera_label_font_size_slider.value(), self.CAM_LABEL_FONT_SIZE_MIN, self.CAM_LABEL_FONT_SIZE_STEP)} px")
        self.camera_label_font_size_value.setStyleSheet("font-size: 12px; color: #007AFF; font-weight: bold; min-width: 45px; text-align: right; border: none;")
        self.camera_label_font_size_value.setAlignment(Qt.AlignRight)
        self.camera_label_font_size_slider.valueChanged.connect(lambda v: self.camera_label_font_size_value.setText(f"{self._slider_pos_to_value(v, self.CAM_LABEL_FONT_SIZE_MIN, self.CAM_LABEL_FONT_SIZE_STEP)} px"))
        font_size_layout.addWidget(self.camera_label_font_size_value)
        label_layout.addLayout(font_size_layout)

        # Camera Label Color
        color_layout = QHBoxLayout()
        color_label = QLabel("Color:")
        color_label.setStyleSheet("font-size: 12px; color: #333; min-width: 100px; border: none;")
        color_layout.addWidget(color_label)

        saved_label_color = self.config.get_str('cam', 'label', 'color', default='white')
        self.selected_camera_label_color = saved_label_color  # Initialize for save_config()
        self.camera_label_color_buttons = {}
        colors = {'white': '#FFFFFF', 'yellow': '#FFFF00', 'cyan': '#00FFFF', 'lime': '#00FF00', 'red': '#FF0000'}

        for color_name, color_hex in colors.items():
            btn = QPushButton(color_name.upper())
            is_selected = saved_label_color == color_name
            text_color = '#000000' if color_name in ['white', 'yellow', 'cyan', 'lime'] else '#FFFFFF'
            btn.setStyleSheet(self._get_color_button_stylesheet(color_hex, text_color, is_selected))
            btn.clicked.connect(lambda checked, c=color_name: self.set_camera_label_color(c))
            self.camera_label_color_buttons[color_name] = btn
            color_layout.addWidget(btn)

        color_layout.addStretch()
        label_layout.addLayout(color_layout)
        label_box.setLayout(label_layout)

        # ======================================================
        # === Connected Cameras group box (with 1px border) ===
        # ======================================================

        connected_cameras_box = QGroupBox("Connected Cameras")
        connected_cameras_box.setStyleSheet(SECTION_BOX_STYLESHEET)
        self.connected_cameras_layout = QVBoxLayout()
        self.connected_cameras_layout.setContentsMargins(10, 5, 10, 5)
        self.connected_cameras_layout.setSpacing(5)

        # Store direct reference to the box for use in on_tab_shown()
        self.connected_cameras_box = connected_cameras_box

        # Add boxes to camera section
        camera_section.add_to_layout(general_cam_box)
        camera_section.add_to_layout(label_box)

        # Get cameras
        cameras = cam_discovery.get_cameras()
        self.camera_combos = {}

        if cameras:
            for cam_name in sorted(cameras.keys()):
                # Camera name header
                # Remove mDNS suffix for display
                display_cam_name = cam_name
                if '._' in display_cam_name:
                    display_cam_name = display_cam_name.split('._')[0]

                cam_name_label = QLabel(display_cam_name)
                cam_name_label.setStyleSheet("""
                    QLabel {
                        font-size: 12px;
                        color: #333;
                        font-weight: bold;
                        margin-top: 10px;
                        border: none;
                        outline: none;
                        background: transparent;
                    }
                """)
                self.connected_cameras_layout.addWidget(cam_name_label)

                # Rotation buttons layout
                rotation_layout = QHBoxLayout()
                rotation_layout.setSpacing(8)

                rotation_buttons = {}
                # PURPOSE: Load camera rotation from YAML array structure
                # WHY: Config migrated from flat INI section to hierarchical YAML
                # WHEN: During initUI when cameras are discovered
                # SERVES: Persist per-camera rotation settings
                # TODO: Implement helper method to read from cam.connected_cameras[] array
                saved_rotation = 0

                for angle in [0, 90, 180, 270]:
                    btn = QPushButton(f"{angle}°")
                    is_selected = saved_rotation == angle

                    btn.setStyleSheet(f"""
                        QPushButton {{
                            background-color: {'#007AFF' if is_selected else '#e0e0e0'};
                            color: {'#FFFFFF' if is_selected else '#333'};
                            font-size: 11px;
                            font-weight: bold;
                            padding: 8px 12px;
                            border: {'4px solid #007AFF' if is_selected else '2px solid #ddd'};
                            border-radius: 6px;
                            min-width: 50px;
                        }}
                        QPushButton:hover {{
                            border: 3px solid #007AFF;
                        }}
                        QPushButton:pressed {{
                            border: 4px solid #0051d5;
                        }}
                    """)

                    # Factory function to properly capture loop variables
                    def make_rotation_handler(camera_name, rotation_angle):
                        return lambda: self.set_camera_rotation(camera_name, rotation_angle)

                    btn.clicked.connect(make_rotation_handler(cam_name, angle))
                    rotation_buttons[angle] = btn
                    rotation_layout.addWidget(btn)

                self.camera_combos[cam_name] = rotation_buttons
                rotation_layout.addStretch()
                self.connected_cameras_layout.addLayout(rotation_layout)
        # Don't show "No cameras found" - cameras might just be loading

        connected_cameras_box.setLayout(self.connected_cameras_layout)
        camera_section.add_to_layout(connected_cameras_box)

        scroll_layout.addWidget(camera_section)

        scroll_layout.addStretch()
        scroll_widget.setLayout(scroll_layout)
        scroll.setWidget(scroll_widget)

        layout.addWidget(scroll)

        self.setLayout(layout)

    def _create_section_header(self, text):
        """Create a section header label with professional styling"""
        label = QLabel(text)
        label.setStyleSheet("""
            font-weight: bold;
            font-size: 14px;
            color: white;
            background-color: #1976D2;
            padding: 10px 8px;
            border-radius: 3px;
            margin-top: 5px;
        """)
        label.setMinimumHeight(35)
        return label

    def _create_bordered_section(self, title):
        """Create a QGroupBox with title (no border, no frame)"""
        group = QGroupBox(title)
        group.setFlat(True)  # Remove the frame completely
        group.setStyleSheet("""
            QGroupBox {
                border: none;
                margin-top: 10px;
                padding-top: 0px;
                font-size: 12px;
                font-weight: bold;
                color: #333;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 0px;
                padding: 0px 0px 0px 0px;
            }
        """)

        layout = QVBoxLayout()
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        group.setLayout(layout)
        return group, layout

    def _create_bordered_box(self, title):
        """Create a bordered box container with title"""
        container = QWidget()
        container.setStyleSheet(f"""
            QWidget {{
                border: 1px solid #ccc;
                border-radius: 4px;
                background-color: #fafafa;
                margin-top: 15px;
            }}
        """)

        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Title label (positioned at top-left border)
        title_label = QLabel(f"  {title}  ")
        title_label.setStyleSheet("""
            background-color: #f5f5f5;
            color: #333;
            font-size: 11px;
            font-weight: bold;
            padding: 2px 4px;
            margin: -8px 10px 0px 10px;
        """)
        layout.addWidget(title_label, alignment=Qt.AlignTop)

        # Content area
        self._current_box_content = QVBoxLayout()
        self._current_box_content.setContentsMargins(15, 10, 15, 10)
        self._current_box_content.setSpacing(12)

        layout.addLayout(self._current_box_content)
        container.setLayout(layout)

        return container, self._current_box_content

    def hsv_to_rgb(self, h, s, v):
        """Convert HSV (0-360, 0-100, 0-100) to RGB (0-255, 0-255, 0-255)"""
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

    def on_rec_color_selected(self, color_name):
        """Handle recording path color selection
        
        PURPOSE: Update map.record.path_color buttons with unified styling template
        WHY: Prevents style loss when updating; maintains rounded corners and sizing
        WHEN: User clicks a recording path color button
        SERVES: Consistent color button appearance across all CONF tab sections
        """
        # Update all color buttons
        rec_colors = {
            'RED': '#FF0000', 'BLUE': '#0000FF', 'GREEN': '#00FF00', 'YELLOW': '#FFFF00',
            'CYAN': '#00FFFF', 'MAGENTA': '#FF00FF', 'ORANGE': '#FFA500', 'PURPLE': '#800080',
        }

        for c, btn in self.rec_color_buttons.items():
            is_selected = (c == color_name)
            # Use black text for light colors, white for dark colors (matches GPS/CAMERA template)
            text_color = '#000000' if c in ['YELLOW', 'CYAN'] else '#FFFFFF'
            btn.setStyleSheet(self._get_color_button_stylesheet(rec_colors[c], text_color, is_selected))

        self.selected_rec_color = color_name
        print(f"[CONF] Selected recording path color: {color_name}")
        self.save_config()

    def on_time_selected(self, time_str):
        """Handle time selection for recording"""
        # Get the common stylesheet function
        def get_button_stylesheet(bg_color_hex, text_color, is_selected):
            return f"""
                QPushButton {{
                    background-color: {bg_color_hex};
                    color: {text_color};
                    font-size: 10px;
                    font-weight: bold;
                    padding: 8px 12px;
                    border: {'4px solid #007AFF' if is_selected else '2px solid #ddd'};
                    border-radius: 6px;
                    min-width: 50px;
                }}
                QPushButton:hover {{
                    border: 3px solid #007AFF;
                    background-color: {bg_color_hex};
                }}
                QPushButton:pressed {{
                    border: 4px solid #0051d5;
                }}
            """

        # Update all buttons
        for t, btn in self.time_buttons.items():
            is_selected = (t == time_str)
            btn.setChecked(is_selected)
            btn.setStyleSheet(get_button_stylesheet("#2196F3", "white", is_selected))

        self.selected_time = time_str
        print(f"[CONF] Selected time-based sampling: {time_str}")
        self.save_config()

    def set_coord_color(self, color_name):
        """Set coordinate color and update button styling"""
        self.selected_coord_color = color_name

        # Update button styling
        colors = {
            'yellow': '#FFFF00',
            'white': '#FFFFFF',
            'cyan': '#00FFFF',
            'lime': '#00FF00',
            'red': '#FF0000',
            'orange': '#FFA500',
        }

        for name, btn in self.coord_color_buttons.items():
            color_hex = colors[name]
            text_color = '#000000' if name in ['yellow', 'white', 'cyan', 'lime'] else '#FFFFFF'
            is_selected = name == color_name
            btn.setStyleSheet(self._get_color_button_stylesheet(color_hex, text_color, is_selected))

        self.save_config()

    def set_meta_color(self, color_name):
        """Set metadata color and update button styling"""
        self.selected_meta_color = color_name

        # Update button styling
        colors = {
            'yellow': '#FFFF00',
            'white': '#FFFFFF',
            'cyan': '#00FFFF',
            'lime': '#00FF00',
            'red': '#FF0000',
            'orange': '#FFA500',
        }

        for name, btn in self.meta_color_buttons.items():
            color_hex = colors[name]
            text_color = '#000000' if name in ['yellow', 'white', 'cyan', 'lime'] else '#FFFFFF'
            is_selected = name == color_name
            btn.setStyleSheet(self._get_color_button_stylesheet(color_hex, text_color, is_selected))

        self.save_config()

    def set_bg_color(self, color_name):
        """Set background color and update button styling"""
        self.selected_bg_color = color_name

        # Update button styling - highlight selected color
        bg_colors = {
            'black': (0, 0, 40),
            'blue': (225, 100, 40),
            'green': (114, 100, 40),
            'red': (0, 100, 40),
        }

        for name, btn in self.bg_color_buttons.items():
            hsv = bg_colors[name]
            rgb_max = self.hsv_to_rgb(hsv[0], hsv[1], hsv[2])
            rgb_hex = f"#{rgb_max[0]:02x}{rgb_max[1]:02x}{rgb_max[2]:02x}"
            is_selected = name == color_name
            btn.setStyleSheet(self._get_color_button_stylesheet(rgb_hex, '#FFFFFF', is_selected))

        self.save_config()
        self.update_coords_background()

    def on_bg_brightness_changed(self, value):
        """Handle background brightness slider change - update COORDS tab in real-time"""
        # PURPOSE: Update brightness display label and apply color change immediately
        # WHY: User needs real-time feedback as slider moves
        # WHEN: Called continuously as user drags brightness slider
        # SERVES: Real-time preview of background brightness change
        actual_brightness = value // _get_slider_multiplier(0, 100)
        self.bg_brightness_value.setText(str(actual_brightness))
        self.update_coords_background()
    def on_grace_period_changed(self, value):
        """Handle grace period slider change - update display value"""
        actual_value = self._slider_pos_to_value(value, self.CAM_GENERAL_GRACE_PERIOD_MIN, self.CAM_GENERAL_GRACE_PERIOD_STEP)
        self.grace_period_value.setText(f"{actual_value}s")

    def on_grace_period_released(self):
        """Handle grace period slider release - save to config immediately"""
        value = self.grace_period_slider.value()
        # PURPOSE: Save grace period to new YAML nested structure
        # WHY: Config migrated from INI (CFG) to YAML with hierarchical keys
        # WHEN: Called when user releases grace period slider
        # SERVES: Persist camera no-signal grace period setting
        actual_value = self._slider_pos_to_value(value, self.CAM_GENERAL_GRACE_PERIOD_MIN, self.CAM_GENERAL_GRACE_PERIOD_STEP)
        self.config.set_value('cam', 'general', 'no_signal_grace_period', value=actual_value)

    def set_camera_label_color(self, color_name):
        """Set camera label color and update button styling
        
        PURPOSE: Update cam.label.color buttons with unified styling template
        WHY: Prevents style loss when updating; maintains rounded corners and sizing
        WHEN: User clicks a camera label color button
        SERVES: Consistent color button appearance across all CONF tab sections
        """
        self.selected_camera_label_color = color_name
        
        # Update button styling
        colors = {'white': '#FFFFFF', 'yellow': '#FFFF00', 'cyan': '#00FFFF', 'lime': '#00FF00', 'red': '#FF0000'}

        for name, btn in self.camera_label_color_buttons.items():
            color_hex = colors[name]
            text_color = '#000000' if name in ['white', 'yellow', 'cyan', 'lime'] else '#FFFFFF'
            is_selected = name == color_name
            btn.setStyleSheet(self._get_color_button_stylesheet(color_hex, text_color, is_selected))

        self.save_config()

    def update_coords_background(self):
        """Handle background brightness/color change in CONF tab

        PURPOSE: Called when user changes background brightness/color in CONF tab
        WHY: Config migrated to YAML, need to sync changes across tabs
        WHEN: When user drags brightness slider or changes color in CONF tab
        SERVES: Save config and update GPS tab on next manual switch to GPS tab

        NOTE: GPS tab background is updated when user clicks to GPS tab (via on_tab_shown).
              Real-time preview would require complex container management.
        """
        # Config is already saved by save_config()
        # GPS tab will update when user switches to it via on_tab_shown()
        pass



    def on_tab_shown(self):
        """Called when CONF tab becomes visible - populate cameras on first view"""
        import cam_discovery as cam_disc
        import time

        # PURPOSE: Populate connected cameras on first tab view
        # WHY: Cameras are discovered asynchronously, not available during initUI
        # WHEN: Called when user clicks CONF tab
        # SERVES: Lazy-load cameras after they've been discovered by mDNS

        # Get current cameras
        cameras = cam_disc.get_cameras()

        # Use direct reference to the box and layout stored in initUI
        if self.connected_cameras_box and cameras:
            layout = self.connected_cameras_layout

            # Only populate once - check if already populated
            if layout.count() > 0:
                return

            self.camera_combos = {}

            for cam_name in sorted(cameras.keys()):
                # Remove mDNS suffix for display
                display_cam_name = cam_name
                if '._' in display_cam_name:
                    display_cam_name = display_cam_name.split('._')[0]

                # Camera name label
                cam_name_label = QLabel(display_cam_name)
                cam_name_label.setStyleSheet("""
                    QLabel {
                        font-size: 12px;
                        color: #333;
                        font-weight: bold;
                        margin-top: 10px;
                        border: none;
                        outline: none;
                        background: transparent;
                    }
                """)
                layout.addWidget(cam_name_label)

                # Rotation buttons
                rotation_layout = QHBoxLayout()
                rotation_layout.setSpacing(8)

                rotation_buttons = {}
                # PURPOSE: Load camera rotation from YAML array structure
                # WHY: Config migrated from flat INI section to hierarchical YAML
                # WHEN: During on_tab_shown when CONF tab becomes visible
                # SERVES: Persist per-camera rotation settings
                saved_rotation = self.config.get_camera_rotation(cam_name, default=0)

                for angle in [0, 90, 180, 270]:
                    btn = QPushButton(f"{angle}°")
                    is_selected = saved_rotation == angle

                    btn.setStyleSheet(f"""
                        QPushButton {{
                            background-color: {'#007AFF' if is_selected else '#e0e0e0'};
                            color: {'#FFFFFF' if is_selected else '#333'};
                            font-size: 11px;
                            font-weight: bold;
                            padding: 8px 12px;
                            border: {'4px solid #007AFF' if is_selected else '2px solid #ddd'};
                            border-radius: 6px;
                            min-width: 50px;
                        }}
                        QPushButton:hover {{
                            border: 3px solid #007AFF;
                        }}
                        QPushButton:pressed {{
                            border: 4px solid #0051d5;
                        }}
                    """)

                    # Factory function to properly capture loop variables
                    def make_rotation_handler(camera_name, rotation_angle):
                        return lambda: self.set_camera_rotation(camera_name, rotation_angle)

                    btn.clicked.connect(make_rotation_handler(cam_name, angle))
                    rotation_buttons[angle] = btn
                    rotation_layout.addWidget(btn)

                self.camera_combos[cam_name] = rotation_buttons
                rotation_layout.addStretch()
                layout.addLayout(rotation_layout)

            # Add stretch to push cameras to top
            layout.addStretch()

    def set_camera_rotation(self, camera_name, angle):
        """Set camera rotation and update button styling"""
        try:
            # PURPOSE: Save camera rotation to YAML array structure
            # WHY: Config migrated from flat INI section to hierarchical YAML with array
            # WHEN: Called when user clicks rotation button for a camera
            # SERVES: Persist per-camera video rotation setting

            # Ensure camera_name is string
            if not isinstance(camera_name, str):
                camera_name = str(camera_name)

            # Save to config using new YAML array structure
            self.config.set_camera_rotation(camera_name, angle)

            # Update button styling
            if camera_name in self.camera_combos:
                buttons_dict = self.camera_combos[camera_name]

                # Handle both dict (rotation buttons) and old QComboBox
                if isinstance(buttons_dict, dict):
                    for angle_btn, btn in buttons_dict.items():
                        is_selected = angle_btn == angle
                        btn.setStyleSheet(f"""
                            QPushButton {{
                                background-color: {'#007AFF' if is_selected else '#e0e0e0'};
                                color: {'#FFFFFF' if is_selected else '#333'};
                                font-size: 11px;
                                font-weight: bold;
                                padding: 8px 12px;
                                border: {'4px solid #007AFF' if is_selected else '2px solid #ddd'};
                                border-radius: 6px;
                                min-width: 50px;
                            }}
                            QPushButton:hover {{
                                border: 3px solid #007AFF;
                            }}
                            QPushButton:pressed {{
                                border: 4px solid #0051d5;
                            }}
                        """)

        except Exception as e:
            import traceback
            traceback.print_exc()

    def save_config(self):
        """Save configuration to file (called on every change)"""
        # PURPOSE: Persist all configuration changes to YAML file
        # WHY: Config system migrated from INI to YAML hierarchical structure
        # WHEN: Called whenever any setting changes (slider, color, toggle, etc.)
        # SERVES: Automatic config persistence without manual save button

        # GPS polling interval - convert slider position to actual value
        polling_slider_pos = self.polling_interval_slider.value()
        polling_interval = self._slider_pos_to_value(polling_slider_pos, self.GPS_GENERAL_POLLING_INTERVAL_MIN, self.GPS_GENERAL_POLLING_INTERVAL_STEP)
        self.config.set_value('gps', 'general', 'polling_interval', value=polling_interval)

        # DMS decimals
        self.config.set_value('gps', 'coordinates', 'show_dms_decimals', value=self.dms_switch.isChecked())

        # Coordinate font size - convert slider position to actual value
        coord_font_size = self._slider_pos_to_value(self.font_size_slider.value(), self.GPS_COORDINATES_FONT_SIZE_MIN, self.GPS_COORDINATES_FONT_SIZE_STEP)
        self.config.set_value('gps', 'coordinates', 'font_size', value=coord_font_size)

        # Coordinate color
        self.config.set_value('gps', 'coordinates', 'color', value=self.selected_coord_color)

        # Metadata font size - convert slider position to actual value
        meta_font_size = self._slider_pos_to_value(self.meta_font_size_slider.value(), self.GPS_METADATA_FONT_SIZE_MIN, self.GPS_METADATA_FONT_SIZE_STEP)
        self.config.set_value('gps', 'metadata', 'font_size', value=meta_font_size)

        # Metadata color
        self.config.set_value('gps', 'metadata', 'color', value=self.selected_meta_color)

        # Background color and brightness - convert slider position to actual value
        self.config.set_value('gps', 'background', 'color', value=self.selected_bg_color)
        bg_brightness = self._slider_pos_to_value(self.bg_brightness_slider.value(), self.GPS_BACKGROUND_BRIGHTNESS_MIN, self.GPS_BACKGROUND_BRIGHTNESS_STEP)
        self.config.set_value('gps', 'background', 'brightness', value=bg_brightness)

        # Map pan step
        pan_step_value = self._slider_pos_to_value(self.pan_step_pixels_slider.value(), self.MAP_GENERAL_PAN_STEP_MIN, self.MAP_GENERAL_PAN_STEP_STEP)
        self.config.set_value('map', 'general', 'pan_step_pixels', value=pan_step_value)

        # Map recording settings
        # PURPOSE: Save time-based sampling as integer (strip 's' suffix)
        # WHY: Config stores integer (15), GUI shows "15s"
        # WHEN: Called when user changes time selection or any other setting
        # SERVES: Convert "15s" to 15 for YAML storage
        time_value = int(self.selected_time.rstrip('s'))
        self.config.set_value('map', 'record', 'time_based_sampling', value=time_value)
        self.config.set_value('map', 'record', 'path_color', value=self.selected_rec_color)

        # Position radius - convert slider position to actual value
        position_radius_value = self._slider_pos_to_value(self.position_radius_slider.value(), self.MAP_RECORD_POSITION_RADIUS_MIN, self.MAP_RECORD_POSITION_RADIUS_STEP)
        self.config.set_value('map', 'record', 'position_radius', value=position_radius_value)

        # Position font size - convert slider position to actual value
        position_font_size_value = self._slider_pos_to_value(self.position_font_size_slider.value(), self.MAP_RECORD_POSITION_FONT_SIZE_MIN, self.MAP_RECORD_POSITION_FONT_SIZE_STEP)
        self.config.set_value('map', 'record', 'position_font_size', value=position_font_size_value)

        # Path width - convert slider position to actual value
        path_width_value = self._slider_pos_to_value(self.path_width_slider.value(), self.MAP_RECORD_PATH_WIDTH_MIN, self.MAP_RECORD_PATH_WIDTH_STEP)
        self.config.set_value('map', 'record', 'path_width', value=path_width_value)

        # Camera settings (label font size and color)
        # Camera label font size - convert slider position to actual value
        camera_label_font_size_value = self._slider_pos_to_value(self.camera_label_font_size_slider.value(), self.CAM_LABEL_FONT_SIZE_MIN, self.CAM_LABEL_FONT_SIZE_STEP)
        self.config.set_value('cam', 'label', 'font_size', value=camera_label_font_size_value)

        # Save selected camera label color
        # PURPOSE: Persist camera label color selection to config
        # WHY: set_camera_label_color() sets self.selected_camera_label_color when user clicks
        # WHEN: Called on every config save to persist user's color choice
        # SERVES: Save camera label color to YAML config file
        self.config.set_value('cam', 'label', 'color', value=self.selected_camera_label_color)



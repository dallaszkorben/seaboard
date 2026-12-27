# -*- coding: utf-8 -*-
"""
INFO TAB - Application information and usage guide

PURPOSE:
--------
This module contains the InfoTab class which displays application information,
version, and usage instructions. It appears as the first tab with a hamburger
menu icon (☰) taking minimal width.
"""

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QLabel, QScrollArea
)
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QFont


class InfoTab(QWidget):
    """Info tab - displays application information with hamburger menu icon.
    
    PURPOSE:
    --------
    This tab shows the application name, version, and usage information.
    It appears as the first tab with a hamburger menu icon (☰) taking minimal width.
    Features a vertical scrollbar on the right for additional content.
    
    DISPLAY INFORMATION:
    --------------------
    • Application name in large font
    • Version number
    • Application description
    • Usage guide for all tabs and features
    
    STYLING:
    --------
    • White background with scrollable area
    • Blue scrollbar for touchscreen visibility
    • Large, centered text for easy reading
    • Courier font for usage code blocks
    
    WHEN: Displays hamburger menu icon (☰) as first tab taking minimal width
    SERVES: Welcome screen and quick reference guide for new users
    """
    
    def __init__(self, scale_factor=1.0):
        super().__init__()
        self.scale_factor = scale_factor
        
        # Import version information
        from version import __version__, __app_name__, __description__
        
        # Create main layout
        main_layout = QVBoxLayout()
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        
        # Create scrollable area
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setStyleSheet("""
            QScrollArea {
                border: none;
                background-color: white;
            }
            QScrollBar:vertical {
                border: none;
                background-color: #f0f0f0;
                width: 15px;
                margin: 0px 0px 0px 0px;
            }
            QScrollBar::handle:vertical {
                background-color: #0066CC;
                border-radius: 7px;
                min-height: 20px;
            }
            QScrollBar::handle:vertical:hover {
                background-color: #0051a8;
            }
            QScrollBar::add-line:vertical {
                border: none;
                background: none;
            }
            QScrollBar::sub-line:vertical {
                border: none;
                background: none;
            }
        """)
        
        # Create content widget for scroll area
        content_widget = QWidget()
        content_layout = QVBoxLayout()
        content_layout.setContentsMargins(int(20 * scale_factor), int(20 * scale_factor),
                                          int(20 * scale_factor), int(20 * scale_factor))
        content_layout.setSpacing(int(20 * scale_factor))
        
        # Add stretch at top
        content_layout.addStretch()
        
        # Create centered container for info
        info_container = QWidget()
        info_layout = QVBoxLayout()
        info_layout.setContentsMargins(0, 0, 0, 0)
        info_layout.setSpacing(int(15 * scale_factor))
        info_layout.setAlignment(Qt.AlignCenter)
        
        # App name
        app_name_label = QLabel(__app_name__)
        app_name_font = QFont("Arial", int(72 * scale_factor), QFont.Bold)
        app_name_label.setFont(app_name_font)
        app_name_label.setAlignment(Qt.AlignCenter)
        app_name_label.setStyleSheet("color: #000000;")  # Dark black text for visibility
        info_layout.addWidget(app_name_label)
        
        # Version
        version_label = QLabel(f"Version {__version__}")
        version_font = QFont("Arial", int(52 * scale_factor), QFont.Bold)
        version_label.setFont(version_font)
        version_label.setAlignment(Qt.AlignCenter)
        version_label.setStyleSheet("color: #0066CC;")
        info_layout.addWidget(version_label)
        
        # Separator
        separator = QLabel("─" * 40)
        separator.setAlignment(Qt.AlignCenter)
        separator.setStyleSheet("color: #CCCCCC;")
        info_layout.addWidget(separator)
        
        # Description
        description_label = QLabel(__description__)
        description_font = QFont("Arial", int(28 * scale_factor))
        description_label.setFont(description_font)
        description_label.setAlignment(Qt.AlignCenter)
        description_label.setWordWrap(True)
        description_label.setStyleSheet("color: #333333;")  # Dark grey text for visibility
        info_layout.addWidget(description_label)
        
        # Usage information
        usage_text = """
        USAGE:

        MAP Tab: Display and navigate the marine map
        • Use +/- buttons to zoom in/out
        • Pan by dragging with middle mouse button or single finger
        • Press R to recenter on GPS position

        GPS Tab: View current GPS coordinates and position tracking

        PATHS Tab: Manage and view recorded navigation paths

        CAM Tab: Display camera feed from connected camera device

        CONF Tab: Access application settings and configuration

        EXIT Tab: Close the application

        GPS Updates every 500ms with render throttling
        for smooth performance on Raspberry Pi.
        """
        
        usage_label = QLabel(usage_text.strip())
        usage_font = QFont("Courier", int(20 * scale_factor))
        usage_label.setFont(usage_font)
        usage_label.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        usage_label.setWordWrap(True)
        usage_label.setStyleSheet("background-color: #F5F5F5; color: #000000; padding: 10px; border-radius: 5px;")  # Dark text on light background
        info_layout.addWidget(usage_label)
        
        info_container.setLayout(info_layout)
        content_layout.addWidget(info_container)
        
        # Add stretch at bottom
        content_layout.addStretch()
        
        content_widget.setLayout(content_layout)
        scroll_area.setWidget(content_widget)
        
        # Add scroll area to main layout
        main_layout.addWidget(scroll_area)
        
        self.setLayout(main_layout)

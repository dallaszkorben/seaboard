"""
SHARED UTILITIES FOR TABS

PURPOSE:
--------
This module contains shared utilities, components, and constants used across
multiple tab modules. By centralizing these, we avoid code duplication and
ensure consistency.

WHAT THIS SERVES:
-----------------
- SLIDER_STYLESHEET: Consistent slider styling across all tabs
- _get_slider_multiplier(): Smooth slider dragging calculation
- CollapsibleSection: Reusable collapsible section widget
"""

import math
from PyQt5.QtWidgets import (
    QFrame, QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel
)
from PyQt5.QtCore import Qt


# ─── GLOBAL SLIDER STYLESHEET ───
# PURPOSE: Define consistent styling for QSlider widgets across all tabs
# WHY: Avoids duplicating stylesheet code and ensures UI consistency
# WHEN: Applied to any QSlider widget in tabs
# SERVES: Professional, consistent slider appearance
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
    
    PURPOSE:
    --------
    Qt sliders work with integer ranges. When the range is small (e.g., 1-8),
    dragging feels jerky. This function calculates a multiplier to scale the
    range to target_steps for smooth, granular control.
    
    WHY:
    ----
    Without multiplication, a 1-8 range has only 7 steps, making dragging
    feel like discrete jumps. By multiplying (e.g., 1-1143), the slider
    becomes smooth while still representing 1-8 values.
    
    WHEN:
    -----
    Called when creating QSlider widgets that need smooth dragging behavior.
    
    SERVES:
    -------
    Provides smooth slider interaction for user control of numeric parameters.
    
    Args:
        min_val: slider minimum value (e.g., 1)
        max_val: slider maximum value (e.g., 8)
        target_steps: desired total steps for smooth dragging (default 1000)
    
    Returns:
        multiplier to scale slider range to target_steps
    
    Example:
        multiplier = _get_slider_multiplier(1, 8)  # returns ~143
        slider.setMinimum(1 * multiplier)
        slider.setMaximum(8 * multiplier)
        slider.setValue(5 * multiplier)  # Sets to middle value
    """
    range_size = max_val - min_val
    if range_size <= 0:
        return 1
    multiplier = target_steps // range_size
    return max(1, multiplier)  # At least 1x


class CollapsibleSection(QFrame):
    """Reusable collapsible section widget for organizing tab content.
    
    PURPOSE:
    --------
    Provides a collapsible header with expandable/collapsible content area.
    Useful for grouping related settings and reducing visual clutter.
    
    WHY:
    ----
    Tabs have many settings grouped logically (GPS, Camera, Map, etc.).
    Collapsible sections let users focus on the settings they need while
    hiding others. Reduces cognitive load and screen space usage.
    
    WHEN:
    -----
    Used in tab initUI() methods to create collapsible configuration sections.
    
    SERVES:
    -------
    Clean, organized UI for grouping related controls. Improves UX on
    small screens where space is limited.
    
    Example:
        gps_section = CollapsibleSection("GPS Settings")
        gps_section.add_layout(some_layout)
        parent_layout.addWidget(gps_section)
    """
    
    def __init__(self, title, parent=None):
        """Initialize collapsible section.
        
        Args:
            title: Section header text (e.g., "GPS Settings", "Camera")
            parent: Parent widget (optional)
        """
        super().__init__(parent)
        self.title = title
        self.is_collapsed = False
        self.content_height = 0
        
        # Main layout - container for header and content
        main_layout = QVBoxLayout()
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        
        # Header button - clickable to toggle collapse/expand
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
        
        # Content container - holds user-added layouts/widgets
        self.content_widget = QWidget()
        self.content_layout = QVBoxLayout()
        self.content_layout.setContentsMargins(10, 10, 10, 10)
        self.content_layout.setSpacing(5)
        self.content_widget.setLayout(self.content_layout)
        self.content_widget.setStyleSheet("background-color: white; border: 1px solid #ddd; border-radius: 6px;")
        
        # Size policy for proper expansion
        from PyQt5.QtWidgets import QSizePolicy
        self.content_widget.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        
        main_layout.addWidget(self.content_widget)
        self.setLayout(main_layout)
    
    def update_header(self):
        """Update header text with collapse/expand arrow indicator.
        
        PURPOSE: Show visual feedback for expanded/collapsed state
        WHY: Users need clear visual indication of collapse state
        """
        arrow = "▼" if not self.is_collapsed else "▶"
        self.header_btn.setText(f"{arrow}  {self.title}")
    
    def toggle_collapse(self):
        """Toggle between collapsed and expanded state.
        
        PURPOSE: Show/hide content and update header
        WHY: Saves screen space while keeping UI organized
        WHEN: Called when user clicks header button
        SERVES: User ability to collapse/expand sections on demand
        """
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
        
        # Update parent layouts all the way up the widget hierarchy
        # This ensures parent scroll areas and layouts recalculate properly
        parent = self.parent()
        while parent:
            if hasattr(parent, 'layout') and parent.layout():
                parent.layout().update()
            if hasattr(parent, 'updateGeometry'):
                parent.updateGeometry()
            if hasattr(parent, 'update'):
                parent.update()
            parent = parent.parent()
    
    def add_to_layout(self, widget):
        """Add a single widget to the content area.
        
        PURPOSE: Provide simple way to add widgets to section content
        WHY: Cleaner API than directly accessing content_layout
        WHEN: Called when adding non-layout widgets (labels, buttons)
        SERVES: Widget container management
        
        Args:
            widget: QWidget to add to content area
        """
        self.content_layout.addWidget(widget)
    
    def add_layout(self, layout):
        """Add a layout to the content area with stretch.
        
        PURPOSE: Add organized layouts (HBox, VBox) to section
        WHY: Layouts provide better control over widget arrangement
        WHEN: Called when adding organized widget groups
        SERVES: Layout management and widget organization
        
        Args:
            layout: QLayout to add to content area
        """
        self.content_layout.addLayout(layout, stretch=1)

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
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QPainter, QColor, QBrush


# ========================================================================
# HORIZONTAL SCROLLBAR STYLING CONSTANTS AND STYLESHEET
# ========================================================================

# PURPOSE: Define consistent styling for horizontal QSlider widgets across all tabs
# WHY: Avoids duplicating stylesheet code and ensures UI consistency
# WHEN: Applied to any horizontal QSlider widget in tabs
# SERVES: Professional, consistent slider appearance
HORIZONTAL_SLIDER_STYLESHEET = """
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

# ========================================================================
# VERTICAL SCROLLBAR STYLING CONSTANTS AND STYLESHEET
# ========================================================================

# PURPOSE: Scrollbar styling for vertical scroll areas
# WHY: Centralized configuration for easy modification
# WHEN: Used in scrollbar stylesheets
# SERVES: Single source of truth for scrollbar appearance

VERTICAL_SCROLLBAR_WIDTH = 40
VERTICAL_SCROLLBAR_BORDER = 3
VERTICAL_SCROLLBAR_RADIUS = (VERTICAL_SCROLLBAR_WIDTH - 2*VERTICAL_SCROLLBAR_BORDER) / 2

VERTICAL_SCROLLBAR_STYLESHEET = f"""
    QScrollArea {{
        background-color: #f5f5f5;
        border: none;
    }}
    QScrollBar:vertical {{
        border: none;
        background-color: #f5f5f5;
        width: {VERTICAL_SCROLLBAR_WIDTH}px;
        margin: 0px;
    }}
    QScrollBar::handle:vertical {{
        background-color: #007AFF;
        border: 1px solid #0051d5;
        border-radius: {VERTICAL_SCROLLBAR_RADIUS}px;
        min-height: 30px;
        margin: {VERTICAL_SCROLLBAR_BORDER}px 2px;
    }}
    QScrollBar::handle:vertical:hover {{
        background-color: #0051d5;
        border: 1px solid #003d9e;
    }}
    QScrollBar::handle:vertical:pressed {{
        background-color: #003d9e;
        border: 1px solid #002570;
    }}
    QScrollBar::up-arrow:vertical {{
        width: 0px;
        height: 0px;
    }}
    QScrollBar::down-arrow:vertical {{
        width: 0px;
        height: 0px;
    }}
    QScrollBar::add-line:vertical {{
        height: 0px;
    }}
    QScrollBar::sub-line:vertical {{
        height: 0px;
    }}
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


class ToggleSwitchWidget(QWidget):
    """
    Apple-style toggle switch.

    PURPOSE:
    --------
    Provides a smooth toggle switch with animation, similar to macOS/iOS style.
    Clean, modern UI for boolean toggles.

    WHY:
    ----
    Modern, visually appealing switch that's easier to understand than checkboxes.
    Better UX on touch or small screens.

    WHEN:
    -----
    Used in configuration tabs and settings for boolean options.

    SERVES:
    -------
    Clean, modern UI for boolean toggles across the application.

    Features:
    - Smooth animation between on/off states
    - Large touch-friendly size
    - Signal emits when toggled

    Example:
        switch = ToggleSwitchWidget(initial_state=True)
        switch.toggled.connect(on_switch_changed)
    """

    toggled = pyqtSignal(bool)  # Emits True/False state

    def __init__(self, initial_state: bool = False, parent=None):
        """
        Initialize toggle switch.

        Args:
            initial_state: Initial on/off state (True = on)
            parent: Parent widget
        """
        super().__init__(parent)

        self.is_on = initial_state

        # Colors
        self.COLOR_ON = QColor(52, 144, 220)      # Blue (on)
        self.COLOR_OFF = QColor(200, 200, 200)    # Gray (off)
        self.COLOR_CIRCLE = QColor(255, 255, 255) # White circle

        # Dimensions
        self.SWITCH_WIDTH = 50
        self.SWITCH_HEIGHT = 28
        self.CIRCLE_RADIUS = 12
        self.MARGIN = 2

        # Circle position (0 = off, 1 = on)
        self.circle_position = 1.0 if initial_state else 0.0

        # Set size
        self.setFixedSize(self.SWITCH_WIDTH + 4, self.SWITCH_HEIGHT + 4)
        self.setCursor(Qt.PointingHandCursor)

    def paintEvent(self, event):
        """Paint the toggle switch."""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        # Position for switch - centered in the available space
        x = (self.width() - self.SWITCH_WIDTH) // 2
        y = (self.height() - self.SWITCH_HEIGHT) // 2

        # Draw background (rounded rectangle)
        bg_color = self.COLOR_ON if self.is_on else self.COLOR_OFF
        painter.setBrush(QBrush(bg_color))
        painter.setPen(Qt.NoPen)
        painter.drawRoundedRect(x, y, self.SWITCH_WIDTH, self.SWITCH_HEIGHT,
                               self.SWITCH_HEIGHT // 2, self.SWITCH_HEIGHT // 2)

        # Draw circle (white knob)
        circle_x = x + self.MARGIN + (self.circle_position * (self.SWITCH_WIDTH - 2 * self.MARGIN - 2 * self.CIRCLE_RADIUS))
        circle_y = y + (self.SWITCH_HEIGHT - 2 * self.CIRCLE_RADIUS) // 2

        painter.setBrush(QBrush(self.COLOR_CIRCLE))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(int(circle_x), int(circle_y), 2 * self.CIRCLE_RADIUS, 2 * self.CIRCLE_RADIUS)

    def mousePressEvent(self, event):
        """Handle mouse click to toggle state."""
        if event.button() == Qt.LeftButton:
            self.toggle()

    def toggle(self):
        """Toggle the switch state with animation."""
        self.is_on = not self.is_on

        # Animate circle position
        end_pos = 1.0 if self.is_on else 0.0
        self._animate_to(end_pos)

        # Emit signal
        self.toggled.emit(self.is_on)

    def _animate_to(self, end_position: float):
        """Animate circle to target position."""
        import time
        from PyQt5.QtWidgets import QApplication

        steps = 10
        step_size = (end_position - self.circle_position) / steps

        for i in range(steps + 1):
            if i == steps:
                self.circle_position = end_position
            else:
                self.circle_position = self.circle_position + step_size

            self.update()
            QApplication.processEvents()
            time.sleep(0.00125)

    def setChecked(self, state: bool):
        """Set toggle state without animation (alias for set_state for QCheckBox compatibility)."""
        self.is_on = state
        self.circle_position = 1.0 if state else 0.0
        self.update()

    def isChecked(self) -> bool:
        """Get current toggle state (alias for get_state for QCheckBox compatibility)."""
        return self.is_on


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

        # Size policy for proper sizing (Preferred, not Expanding)
        # PURPOSE: Content only takes space it needs, doesn't expand to fill available space
        # WHY: Prevents large gaps when other sections are collapsed
        # WHEN: During widget initialization
        # SERVES: Proper layout behavior for collapsible sections
        from PyQt5.QtWidgets import QSizePolicy
        self.content_widget.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)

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

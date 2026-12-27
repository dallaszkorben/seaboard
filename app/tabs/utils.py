"""
Shared utilities and helper functions for Seaboard tabs.

This module contains common functions, classes, and constants that are used
across multiple tab widgets.
"""

from PyQt5.QtWidgets import QPushButton, QFrame, QVBoxLayout, QWidget, QLabel
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QFont


# ─── COLOR UTILITIES ───

def _lighten_color(hex_color, amount):
    """Lighten a hex color by the given amount.
    
    Args:
        hex_color (str): Color in hex format (#RRGGBB)
        amount (int): Amount to lighten (0-255)
        
    Returns:
        str: Lightened color in hex format
    """
    hex_color = hex_color.lstrip('#')
    r = min(255, int(hex_color[0:2], 16) + amount)
    g = min(255, int(hex_color[2:4], 16) + amount)
    b = min(255, int(hex_color[4:6], 16) + amount)
    return f'#{r:02x}{g:02x}{b:02x}'


def _darken_color(hex_color, amount):
    """Darken a hex color by the given amount.
    
    Args:
        hex_color (str): Color in hex format (#RRGGBB)
        amount (int): Amount to darken (0-255)
        
    Returns:
        str: Darkened color in hex format
    """
    hex_color = hex_color.lstrip('#')
    r = max(0, int(hex_color[0:2], 16) - amount)
    g = max(0, int(hex_color[2:4], 16) - amount)
    b = max(0, int(hex_color[4:6], 16) - amount)
    return f'#{r:02x}{g:02x}{b:02x}'


def create_styled_button(text, bg_color_hex, text_color, state='active', width=None, height=None):
    """
    Create a styled button with consistent appearance across the app.

    Args:
        text (str): Button text
        bg_color_hex (str): Background color in hex format (#RRGGBB)
        text_color (str): Text color (name or hex)
        state (str): Button state - 'active' (enabled, clickable), 
                     'selected' (active with highlight), or 'inactive' (disabled, grey)
        width (int, optional): Fixed width in pixels
        height (int, optional): Fixed height in pixels

    Returns:
        QPushButton: Button with applied stylesheet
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


# ─── SLIDER STYLESHEET ───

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
        min_val (int): Slider minimum value
        max_val (int): Slider maximum value
        target_steps (int): Desired total steps for smooth dragging (default 1000)

    Returns:
        int: Multiplier to scale slider range to target_steps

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


# ─── COLLAPSIBLE SECTION WIDGET ───

class CollapsibleSection(QFrame):
    """Collapsible section with clickable header and arrow.
    
    A widget that provides a collapsible container with a clickable header button
    and an expandable/collapsible content area.
    """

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

        from PyQt5.QtWidgets import QSizePolicy
        self.content_widget.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

        main_layout.addWidget(self.content_widget)
        self.setLayout(main_layout)

    def update_header(self):
        """Update header text with arrow."""
        arrow = "▼" if not self.is_collapsed else "▶"
        self.header_btn.setText(f"{arrow}  {self.title}")

    def toggle_collapse(self):
        """Toggle collapse/expand immediately."""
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
        """Add widget to content layout."""
        self.content_layout.addWidget(widget)

    def add_layout(self, layout):
        """Add layout to content with stretch to fill width."""
        self.content_layout.addLayout(layout, stretch=1)

# -*- coding: utf-8 -*-
"""
EXIT TAB - Application exit control

PURPOSE:
--------
This module contains the ExitTab class which provides the exit button
to close the seaBoard application.
"""

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton
)
from PyQt5.QtGui import QFont


class ExitTab(QWidget):
    """Exit tab - displays exit button to close the application
    
    PURPOSE:
    --------
    This tab displays a large EXIT button for closing the application.
    It appears as the last tab in the tab bar.
    
    BUTTON FEATURES:
    ----------------
    • Large touchscreen-friendly size
    • Red background (#FF3B30) for visibility and clear intention
    • Hover and pressed state feedback
    • Centered on screen with vertical/horizontal padding
    
    INTERACTION:
    -----------
    • Click to close the application window
    • Visual feedback on hover and press
    
    WHEN: Displays as the rightmost tab in tab bar
    SERVES: Quick and obvious way to exit the application
    """
    
    def __init__(self, main_window, scale_factor=1.0):
        super().__init__()
        self.main_window = main_window
        self.scale_factor = scale_factor
        
        # Create layout
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        
        # Add stretch at top
        layout.addStretch()
        
        # Create centered container for button
        button_container = QWidget()
        button_layout = QHBoxLayout()
        button_layout.setContentsMargins(0, 0, 0, 0)
        button_layout.addStretch()
        
        # Create EXIT button with large size for touchscreen
        exit_button = QPushButton("EXIT")
        button_size = int(150 * self.scale_factor)
        exit_button.setMinimumSize(button_size, button_size)
        exit_button.setFont(QFont("Arial", int(32 * self.scale_factor), QFont.Bold))
        exit_button.setStyleSheet("""
            QPushButton {
                background-color: #FF3B30;
                color: white;
                border: none;
                border-radius: 10px;
                font-weight: bold;
            }
            QPushButton:pressed {
                background-color: #CC2E24;
            }
            QPushButton:hover {
                background-color: #E63028;
            }
        """)
        exit_button.clicked.connect(self.on_exit_clicked)
        
        button_layout.addWidget(exit_button)
        button_layout.addStretch()
        
        button_container.setLayout(button_layout)
        layout.addWidget(button_container)
        
        # Add stretch at bottom
        layout.addStretch()
        
        self.setLayout(layout)
    
    def on_exit_clicked(self):
        """Handle exit button click
        
        PURPOSE: Close the application when EXIT button is pressed
        WHEN: Called when user clicks the EXIT button
        SERVES: Gracefully shuts down the application
        """
        self.main_window.close()

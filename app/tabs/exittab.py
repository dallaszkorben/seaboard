"""
Exittab - Tab widget for Seaboard PyQt5 application
"""

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QComboBox, QGridLayout, QCheckBox, QSlider, QGroupBox,
    QScrollArea, QListWidget, QListWidgetItem, QGraphicsView,
    QGraphicsScene, QSizePolicy, QFrame, QFileDialog, QMessageBox,
    QSpinBox, QDoubleSpinBox, QTabWidget, QTabBar
)
from PyQt5.QtCore import Qt, QTimer, QThread, pyqtSignal, QRect, QSize, QEvent, QObject
from PyQt5.QtGui import QFont, QColor, QImage, QPixmap, QPalette

from .shared import start_new_cameras, resume_all_cameras

class ExitTab(QWidget):
    """Exit tab - displays exit button to close the application"""
    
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
        """Handle exit button click"""
        self.main_window.close()


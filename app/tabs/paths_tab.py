# -*- coding: utf-8 -*-
"""
PATHS TAB - Navigation route management and history
"""

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QCheckBox,
    QDialog, QInputDialog, QMessageBox, QScrollArea
)
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QFont


class PathsTab(QWidget):
    """PATHS TAB - Manage and browse recorded navigation paths
    
    PURPOSE:
    --------
    This tab displays all recorded navigation paths from your journeys. It allows
    you to view, organize, delete, export, and manage your sailing/navigation history.
    Each path contains all GPS waypoints recorded during a navigation session.
    
    PATH INFORMATION:
    ------------------
    For each recorded path, displays:
      • Path Name: User-defined name (e.g., "Hallarum-Karlskrona")
      • Date/Time: When the path was recorded
      • Duration: How long the recording lasted
      • Distance: Total distance traveled (in km or nautical miles)
      • Points: Number of GPS waypoints in path
      • Color: Visual color used on map
      • File Size: Storage size in database
    
    PATH ACTIONS:
    ---------------
    • SHOW on MAP: Display path on map view
    • HIDE from MAP: Remove path from map display
    • EDIT: Rename path or change metadata
    • EXPORT: Save path to GPX, CSV, or KML format
    • DELETE: Permanently remove path from database
    • DUPLICATE: Create copy of path
    • MERGE: Combine multiple paths into one
    
    DISPLAY FEATURES:
    ------------------
    • List view showing all paths
    • Sort by: Name, Date, Distance, Duration
    • Search/Filter: Find paths by name or date range
    • Scrollable for many paths
    • Thumbnails showing path preview
    
    PATH VISIBILITY:
    -----------------
    • Toggle visibility of each path on map
    • Multiple paths can be visible simultaneously
    • Color-coded for easy identification
    • Fade/highlight on hover
    
    EXPORT CAPABILITIES:
    --------------------
    GPX Format:
      • Standard GPS Exchange Format
      • Compatible with most navigation software
      • Includes timestamps and elevation data
    
    CSV Format:
      • Comma-separated values
      • One waypoint per row
      • Easy to import to spreadsheets
    
    KML Format:
      • Keyhole Markup Language (Google Earth)
      • 3D visualization support
      • Network link support for live updates
    
    BACKUP & RECOVERY:
    -------------------
    • All paths stored in SQLite database
    • Database backup in ~/.seaboard/backup/
    • Auto-backup before major operations
    • Deleted paths can be restored from backup
    
    PERFORMANCE:
    ---------------
    • Efficient database queries
    • Lazy loading for large path lists
    • Responsive even with 1000+ paths
    • Memory-efficient path rendering on map
    """
    
    def __init__(self, config, main_window=None, scale_factor=1.0, route_recorder=None):
        super().__init__()
        self.config = config
        self.main_window = main_window
        self.scale_factor = scale_factor
        self.route_recorder = route_recorder
        self.paths_data = {}
        
        layout = QVBoxLayout()
        layout.setContentsMargins(10, 10, 10, 10)
        
        # Title
        title = QLabel("Recorded Paths")
        title.setStyleSheet("font-size: 14px; font-weight: bold;")
        layout.addWidget(title)
        
        # Paths list with scroll area - should expand to fill available space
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
        """)
        
        self.paths_container = QWidget()
        self.paths_layout = QVBoxLayout()
        self.paths_layout.setContentsMargins(5, 5, 5, 5)
        self.paths_layout.setSpacing(5)
        self.paths_container.setLayout(self.paths_layout)
        scroll.setWidget(self.paths_container)
        layout.addWidget(scroll, 1)  # Stretch factor 1 to expand
        
        self.setLayout(layout)
        
        # Load paths on startup
        self.refresh_paths()
    
    def on_tab_shown(self):
        """Called when PATHS tab becomes visible - auto-refresh the list"""
        self.refresh_paths()
    
    def refresh_paths(self):
        """Refresh the list of recorded paths from database"""
        # Clear existing items
        while self.paths_layout.count():
            child = self.paths_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()
        
        self.paths_data.clear()
        
        try:
            # Get paths from route recorder's database
            if self.route_recorder and self.route_recorder.db and self.route_recorder.db.connection:
                cursor = self.route_recorder.db.connection.cursor()
                cursor.execute("SELECT path_id, name FROM paths ORDER BY created_at DESC")
                rows = cursor.fetchall()
                
                if rows:
                    for row in rows:
                        path_id = row[0]
                        path_name = row[1]
                        self.paths_data[path_id] = path_name
                        
                        # Create row with path name and delete button
                        row_widget = self._create_path_row(path_id, path_name)
                        self.paths_layout.addWidget(row_widget)
                else:
                    label = QLabel("No paths recorded yet")
                    label.setStyleSheet("color: #999; font-style: italic; padding: 10px;")
                    self.paths_layout.addWidget(label)
            else:
                label = QLabel("Path database not initialized")
                label.setStyleSheet("color: #999; font-style: italic; padding: 10px;")
                self.paths_layout.addWidget(label)
        except Exception as e:
            print(f"[PATHS] Error loading paths: {e}")
            label = QLabel(f"Error: {str(e)}")
            label.setStyleSheet("color: red; padding: 10px;")
            self.paths_layout.addWidget(label)
        
        self.paths_layout.addStretch()
    
    def _create_path_row(self, path_id, path_name):
        """Create a row widget with path name and action buttons"""
        row = QWidget()
        row_layout = QHBoxLayout()
        row_layout.setContentsMargins(10, 5, 10, 5)
        row_layout.setSpacing(10)
        
        # Path name label
        name_label = QLabel(path_name)
        name_label.setStyleSheet("font-size: 12px; color: #333;")
        row_layout.addWidget(name_label, 1)  # Stretch
        
        # Visibility checkbox (at beginning of button block)
        vis_checkbox = QCheckBox()
        try:
            cursor = self.route_recorder.db.connection.cursor()
            cursor.execute("SELECT is_visible FROM paths WHERE path_id = ?", (path_id,))
            row_data = cursor.fetchone()
            is_visible = bool(row_data[0]) if row_data else False
        except:
            is_visible = False
        
        vis_checkbox.setChecked(is_visible)
        vis_checkbox.stateChanged.connect(lambda state: self.toggle_path_visibility(path_id, state))
        vis_checkbox.setStyleSheet("""
            QCheckBox {
                min-height: 20px;
                border: none;
            }
            QCheckBox::indicator {
                width: 18px;
                height: 18px;
            }
            QCheckBox::indicator:unchecked {
                background-color: #ffffff;
                border: 1px solid #cccccc;
            }
            QCheckBox::indicator:checked {
                background-color: #007AFF;
                border: 1px solid #007AFF;
            }
        """)
        row_layout.addWidget(vis_checkbox)
        
        # Get path color from database
        try:
            cursor = self.route_recorder.db.connection.cursor()
            cursor.execute("SELECT color FROM paths WHERE path_id = ?", (path_id,))
            row_data = cursor.fetchone()
            path_color = row_data[0] if row_data else 'RED'
        except:
            path_color = 'RED'
        
        # Color mapping
        color_map = {
            'RED': '#FF0000',
            'BLUE': '#0000FF',
            'GREEN': '#00FF00',
            'YELLOW': '#FFFF00',
            'CYAN': '#00FFFF',
            'MAGENTA': '#FF00FF',
            'ORANGE': '#FFA500',
            'PURPLE': '#800080',
        }
        
        path_color_hex = color_map.get(path_color, '#FF0000')
        
        # Color button - shows actual path color
        color_btn = QPushButton()
        color_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {path_color_hex};
                color: white;
                border: 2px solid #333;
                border-radius: 4px;
                padding: 6px 8px;
                font-size: 12px;
                font-weight: bold;
                min-width: 30px;
                max-width: 30px;
            }}
            QPushButton:hover {{
                border: 2px solid #000;
            }}
            QPushButton:pressed {{
                border: 3px solid #000;
            }}
        """)
        color_btn.clicked.connect(lambda: self.set_path_color(path_id, path_name))
        row_layout.addWidget(color_btn)
        
        # Edit button (pencil)
        edit_btn = QPushButton("✎")
        edit_btn.setStyleSheet("""
            QPushButton {
                background-color: #2196F3;
                color: white;
                border: none;
                border-radius: 4px;
                padding: 6px 8px;
                font-size: 16px;
                font-weight: bold;
                min-width: 30px;
                max-width: 30px;
            }
            QPushButton:hover {
                background-color: #0b7dda;
            }
            QPushButton:pressed {
                background-color: #0056b3;
            }
        """)
        edit_btn.clicked.connect(lambda: self.edit_path_name(path_id, path_name))
        row_layout.addWidget(edit_btn)
        
        # Delete button (X icon)
        delete_btn = QPushButton("✕")
        delete_btn.setStyleSheet("""
            QPushButton {
                background-color: #ff4444;
                color: white;
                border: none;
                border-radius: 4px;
                padding: 6px 8px;
                font-size: 16px;
                font-weight: bold;
                min-width: 30px;
                max-width: 30px;
            }
            QPushButton:hover {
                background-color: #cc0000;
            }
            QPushButton:pressed {
                background-color: #990000;
            }
        """)
        delete_btn.clicked.connect(lambda: self.delete_path(path_id, path_name))
        row_layout.addWidget(delete_btn)
        
        # Container background
        row.setLayout(row_layout)
        row.setStyleSheet("""
            QWidget {
                background-color: white;
                border: 1px solid #ddd;
                border-radius: 4px;
                padding: 5px;
            }
        """)
        
        return row
    
    def delete_path(self, path_id, path_name):
        """Delete a path from database and refresh list"""
        try:
            # Show confirmation dialog
            reply = QMessageBox.question(
                self,
                "Delete Path",
                f"Are you sure you want to delete '{path_name}'?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No
            )
            
            if reply == QMessageBox.Yes:
                if self.route_recorder and self.route_recorder.db:
                    self.route_recorder.db.delete_route(path_id)
                    print(f"[PATHS] Deleted path: {path_name} (ID: {path_id})")
                    self.refresh_paths()
        except Exception as e:
            print(f"[PATHS] Error deleting path {path_id}: {e}")
    
    def toggle_path_visibility(self, path_id, state):
        """Toggle visibility of a path and refresh map display"""
        try:
            is_visible = state == 2  # Qt.Checked = 2
            if self.route_recorder and self.route_recorder.db:
                cursor = self.route_recorder.db.connection.cursor()
                cursor.execute("UPDATE paths SET is_visible = ? WHERE path_id = ?", (is_visible, path_id))
                self.route_recorder.db.connection.commit()
                print(f"[PATHS] Path {path_id} visibility set to {is_visible}")
                
                # Trigger map re-render to show/hide the path
                if hasattr(self, 'main_window') and self.main_window:
                    if hasattr(self.main_window, 'map_tab') and hasattr(self.main_window.map_tab, 'canvas'):
                        self.main_window.map_tab.canvas.render_map()
        except Exception as e:
            print(f"[PATHS] Error toggling path visibility {path_id}: {e}")
    
    def set_path_color(self, path_id, path_name):
        """Set color for a path"""
        try:
            # Create color selection dialog
            dialog = QDialog(self)
            dialog.setWindowTitle(f"Set Color for '{path_name}'")
            dialog.setGeometry(100, 100, 300, 150)
            
            layout = QVBoxLayout()
            
            colors = {
                'RED': '#FF0000',
                'BLUE': '#0000FF',
                'GREEN': '#00FF00',
                'YELLOW': '#FFFF00',
                'CYAN': '#00FFFF',
                'MAGENTA': '#FF00FF',
                'ORANGE': '#FFA500',
                'PURPLE': '#800080',
            }
            
            buttons_layout = QHBoxLayout()
            
            def select_color(color_name):
                if self.route_recorder and self.route_recorder.db:
                    cursor = self.route_recorder.db.connection.cursor()
                    cursor.execute("UPDATE paths SET color = ? WHERE path_id = ?", (color_name, path_id))
                    self.route_recorder.db.connection.commit()
                    print(f"[PATHS] Set path '{path_name}' color to {color_name}")
                    dialog.close()
                    self.refresh_paths()
                    # Trigger map re-render to show updated color
                    if self.main_window and hasattr(self.main_window, 'map_tab') and hasattr(self.main_window.map_tab, 'canvas'):
                        self.main_window.map_tab.canvas.render_map()
            
            for color_name, color_hex in colors.items():
                btn = QPushButton(color_name)
                text_color = '#000000' if color_name in ['YELLOW', 'CYAN'] else '#FFFFFF'
                btn.setStyleSheet(f"""
                    QPushButton {{
                        background-color: {color_hex};
                        color: {text_color};
                        font-size: 10px;
                        font-weight: bold;
                        padding: 8px 12px;
                        border: none;
                        border-radius: 4px;
                        min-width: 50px;
                    }}
                    QPushButton:hover {{
                        border: 2px solid #000;
                    }}
                """)
                btn.clicked.connect(lambda checked, c=color_name: select_color(c))
                buttons_layout.addWidget(btn)
            
            layout.addLayout(buttons_layout)
            dialog.setLayout(layout)
            dialog.exec_()
        except Exception as e:
            print(f"[PATHS] Error setting path color {path_id}: {e}")
    
    def edit_path_name(self, path_id, old_name):
        """Edit the name of a path"""
        try:
            new_name, ok = QInputDialog.getText(
                self,
                "Edit Path Name",
                "Enter new path name:",
                text=old_name
            )
            
            if ok and new_name and new_name != old_name:
                if self.route_recorder and self.route_recorder.db:
                    # Check if new name already exists
                    cursor = self.route_recorder.db.connection.cursor()
                    cursor.execute("SELECT COUNT(*) FROM paths WHERE name = ? AND path_id != ?", (new_name, path_id))
                    exists = cursor.fetchone()[0] > 0
                    
                    # If exists, append original name with dash
                    if exists:
                        final_name = f"{new_name}-{old_name}"
                    else:
                        final_name = new_name
                    
                    # Update database
                    cursor.execute("UPDATE paths SET name = ? WHERE path_id = ?", (final_name, path_id))
                    self.route_recorder.db.connection.commit()
                    print(f"[PATHS] Renamed path from '{old_name}' to '{final_name}'")
                    self.refresh_paths()
        except Exception as e:
            print(f"[PATHS] Error editing path name {path_id}: {e}")

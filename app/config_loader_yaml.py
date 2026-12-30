"""
YAML-based configuration loading and management for seaBoard
Replaces INI-style config with hierarchical YAML format
Handles migration from old CFG format
"""

import os
import yaml
from pathlib import Path


class ConfigLoaderYAML:
    """YAML config access with hierarchical structure"""
    
    CONFIG_PATH = os.path.expanduser("~/.seaboard/seaboard.yaml")
    CFG_PATH = os.path.expanduser("~/.seaboard/seaboard.cfg")
    
    def __init__(self):
        """Initialize YAML config loader"""
        self.config = {}
        self._load_or_create()
    
    def _load_or_create(self):
        """Load YAML config or create with defaults if missing"""
        if os.path.exists(self.CONFIG_PATH):
            self._load_from_file()
        else:
            self._create_defaults()
    
    def _load_from_file(self):
        """Load config from YAML file"""
        try:
            with open(self.CONFIG_PATH, 'r') as f:
                self.config = yaml.safe_load(f) or {}
                print(f"[CONFIG] Loaded YAML config from {self.CONFIG_PATH}")
        except Exception as e:
            print(f"[CONFIG] Error loading YAML config: {e}")
            self._create_defaults()
    
    def _create_defaults(self):
        """Create default config structure"""
        default_db_path = str(Path.home() / ".seaboard" / "seaboard.db")
        
        self.config = {
            'database': {
                'path': default_db_path
            },
            'gps': {
                'general': {
                    'polling_interval': 2
                },
                'coordinates': {
                    'show_dms_decimals': False,
                    'font_size': 120,
                    'color': 'lime'
                },
                'metadata': {
                    'font_size': 11,
                    'color': 'white'
                },
                'background': {
                    'color': 'black',
                    'brightness': 0
                }
            },
            'map': {
                'general': {
                    'pan_step_pixels': 16
                },
                'record': {
                    'time_based_sampling': 15,
                    'path_color': 'RED',
                    'position_radius': 7,
                    'position_font_size': 13,
                    'path_width': 3
                }
            },
            'cam': {
                'general': {
                    'no_signal_grace_period': 10
                },
                'label': {
                    'font_size': 16,
                    'color': 'white'
                },
                'connected_cameras': []
            }
        }
        self._save_to_file()
    
    def _save_to_file(self):
        """Save config to YAML file"""
        try:
            os.makedirs(os.path.dirname(self.CONFIG_PATH), exist_ok=True)
            with open(self.CONFIG_PATH, 'w') as f:
                yaml.dump(self.config, f, default_flow_style=False, sort_keys=False)
                print(f"[CONFIG] Saved YAML config to {self.CONFIG_PATH}")
        except Exception as e:
            print(f"[CONFIG] Error saving YAML config: {e}")
    
    def _get_nested(self, keys):
        """
        Get nested value from config using list of keys
        
        Args:
            keys: List of keys to traverse (e.g., ['gps', 'coordinates', 'font_size'])
        
        Returns:
            Value at path, or None if not found
        """
        value = self.config
        for key in keys:
            if isinstance(value, dict) and key in value:
                value = value[key]
            else:
                return None
        return value
    
    def _set_nested(self, keys, value):
        """
        Set nested value in config using list of keys
        
        Args:
            keys: List of keys to traverse
            value: Value to set
        """
        # Navigate/create path to parent
        current = self.config
        for key in keys[:-1]:
            if key not in current:
                current[key] = {}
            current = current[key]
        
        # Set final value
        current[keys[-1]] = value
        self._save_to_file()
    
    def set_multiple(self, updates):
        """
        PURPOSE: Set multiple config values and save only once
        WHY: Prevents redundant file I/O when saving many settings at once
        WHEN: Called from save_config() to batch all updates together
        SERVES: Significantly reduces disk writes (from 16 to 1 when saving CONF tab)
        
        Args:
            updates: List of tuples (path_tuple, value) where path_tuple is ('key', 'subkey', ...)
        
        Example:
            config.set_multiple([
                (('gps', 'coordinates', 'font_size'), 120),
                (('gps', 'coordinates', 'color'), 'yellow'),
                (('map', 'record', 'path_color'), 'RED'),
            ])
        """
        # Set all values without saving
        for path, value in updates:
            keys = list(path)
            # Navigate/create path to parent
            current = self.config
            for key in keys[:-1]:
                if key not in current:
                    current[key] = {}
                current = current[key]
            
            # Set final value
            current[keys[-1]] = value
        
        # Save once after all updates
        self._save_to_file()
    
    def get_int(self, *path, default=0):
        """
        Get integer value from nested config
        
        Args:
            *path: Keys to traverse (e.g., 'gps', 'coordinates', 'font_size')
            default: Default value if not found
        
        Returns:
            Integer value or default
        """
        value = self._get_nested(list(path))
        if value is None:
            return default
        try:
            return int(value)
        except (ValueError, TypeError):
            return default
    
    def get_str(self, *path, default=''):
        """
        Get string value from nested config
        
        Args:
            *path: Keys to traverse
            default: Default value if not found
        
        Returns:
            String value or default
        """
        value = self._get_nested(list(path))
        return str(value) if value is not None else default
    
    def get_bool(self, *path, default=False):
        """
        Get boolean value from nested config
        
        Args:
            *path: Keys to traverse
            default: Default value if not found
        
        Returns:
            Boolean value or default
        """
        value = self._get_nested(list(path))
        if value is None:
            return default
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            return value.lower() in ('true', 'yes', '1', 'on')
        return bool(value)
    
    def set_value(self, *path, value):
        """
        Set value in nested config
        
        Args:
            *path: Keys to traverse
            value: Value to set
        """
        self._set_nested(list(path), value)
    
    def get_list(self, *path, default=None):
        """
        Get list value from nested config
        
        Args:
            *path: Keys to traverse
            default: Default value if not found
        
        Returns:
            List value or default
        """
        value = self._get_nested(list(path))
        if isinstance(value, list):
            return value
        return default or []
    
    def set_list(self, *path, value):
        """
        Set list value in nested config
        
        Args:
            *path: Keys to traverse
            value: List to set
        """
        self._set_nested(list(path), value)

    def set_camera_rotation(self, camera_name, rotation):
        """
        Set camera rotation in connected_cameras array
        
        PURPOSE: Save per-camera rotation to cam.connected_cameras array
        WHY: Need to store rotation for each camera in YAML format
        WHEN: Called when user selects rotation for a camera
        SERVES: Persist camera rotation settings
        
        Args:
            camera_name: Name of camera (e.g., "esp32-cam-f404._mjpeg._tcp.local.")
            rotation: Rotation angle (0, 90, 180, 270)
        """
        # Get current connected_cameras array
        cameras = self._get_nested(['cam', 'connected_cameras'])
        if not isinstance(cameras, list):
            cameras = []
        
        # Find or create camera entry
        camera_entry = None
        for cam in cameras:
            if isinstance(cam, dict) and cam.get('name') == camera_name:
                camera_entry = cam
                break
        
        if camera_entry is None:
            # Create new camera entry
            camera_entry = {'name': camera_name, 'rotation': rotation}
            cameras.append(camera_entry)
        else:
            # Update existing entry
            camera_entry['rotation'] = rotation
        
        # Save back to config
        self._set_nested(['cam', 'connected_cameras'], cameras)

    def get_camera_rotation(self, camera_name, default=0):
        """
        Get camera rotation from connected_cameras array
        
        PURPOSE: Load saved rotation for a specific camera
        WHY: Need to restore per-camera rotation settings on app startup
        WHEN: Called during CONF tab initialization
        SERVES: Load persisted camera rotation settings
        
        Args:
            camera_name: Name of camera
            default: Default rotation if not found (0, 90, 180, 270)
        
        Returns:
            Rotation angle (0, 90, 180, 270)
        """
        cameras = self._get_nested(['cam', 'connected_cameras'])
        if not isinstance(cameras, list):
            return default
        
        for cam in cameras:
            if isinstance(cam, dict) and cam.get('name') == camera_name:
                return cam.get('rotation', default)
        
        return default

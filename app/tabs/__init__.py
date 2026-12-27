"""
Tabs module for Seaboard PyQt5 application.

This module exports all tab widgets and shared utilities for the Seaboard application.
Tab classes are organized into separate files for better maintainability.
"""

from .coordstab import CoordsTab
from .maptab import MapTab
from .camtab import CamTab
from .conftab import ConfTab
from .pathstab import PathsTab
from .infotab import InfoTab
from .exittab import ExitTab

# Export shared utilities
from .utils import (
    create_styled_button,
    _lighten_color,
    _darken_color,
    SLIDER_STYLESHEET,
    _get_slider_multiplier,
    CollapsibleSection,
)

# Export shared module for runtime injection
from . import shared

__all__ = [
    'CoordsTab',
    'MapTab',
    'CamTab',
    'ConfTab',
    'PathsTab',
    'InfoTab',
    'ExitTab',
    'create_styled_button',
    '_lighten_color',
    '_darken_color',
    'SLIDER_STYLESHEET',
    '_get_slider_multiplier',
    'CollapsibleSection',
    'shared',
]

"""
Seaboard application version information.
"""

__version__ = "1.0.5"
__app_name__ = "Seaboard"
__description__ = "Marine navigation and route recording application for Raspberry Pi"
__author__ = "dallaszkorben"

# Version history:
# 1.0.5 - Refactor: Config system cleanup, reorganize CONF tab into hierarchical sections with group boxes, fix config value reading from map renderer
# 1.0.4 - Refactor: Remove all hardcoding, dynamic zoom from MBTiles, fix zoom label colors
# 1.0.3 - Style: Mac-style scrollbars and auto-expanding paths list
# 1.0.2 - Refactor: Extract all tab classes to separate files in tabs/ directory
# 1.0.1 - Fix: Resolve 100%+ CPU loop on Raspberry Pi by throttling GPS render updates
# 1.0.0 - Initial release

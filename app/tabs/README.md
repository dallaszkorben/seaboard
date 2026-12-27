# Seaboard Tabs Module

This module contains all tab widgets for the Seaboard PyQt5 application, organized into separate files for improved maintainability and modularity.

## Module Structure

### Tab Classes (Individual Files)

Each tab is implemented as a separate QWidget subclass in its own file:

- **`coordstab.py`** - CoordsTab
  - Displays real-time GPS coordinates and satellite information
  - Provides route recording functionality
  - Sends GPS updates to MapTab

- **`maptab.py`** - MapTab
  - Interactive map viewer with pan and zoom controls
  - Displays GPS marker and recorded paths
  - Uses MapCanvas for rendering with MBTiles support

- **`camtab.py`** - CamTab
  - Streams live camera feeds from discovered cameras
  - Implements pause/resume mechanism for CPU optimization
  - Supports camera discovery and multiple simultaneous streams

- **`conftab.py`** - ConfTab
  - Application settings and configuration UI
  - Collapsible sections for different setting categories
  - Configuration persistence via ConfigLoader

- **`pathstab.py`** - PathsTab
  - Displays and manages recorded navigation paths
  - Path visibility toggling and color management
  - Database interaction for path persistence

- **`infotab.py`** - InfoTab
  - Application information and help
  - About dialog content
  - Accessibility information

- **`exittab.py`** - ExitTab
  - Application exit/shutdown interface
  - Cleanup and resource release on exit
  - Confirmation dialog

### Shared Resources

- **`utils.py`** - Shared utility functions and classes
  - `create_styled_button()` - Styled button factory
  - `_lighten_color()` and `_darken_color()` - Color manipulation
  - `SLIDER_STYLESHEET` - Global slider styling constant
  - `_get_slider_multiplier()` - Smooth slider calculation
  - `CollapsibleSection` - Reusable collapsible widget

- **`shared.py`** - Runtime dependency injection bridge
  - Provides access to main application classes
  - Avoids circular imports via placeholder pattern
  - Populated by `seaboard_pyqt5.py` at startup

- **`__init__.py`** - Package initialization and exports
  - Imports all tab classes
  - Exports shared utilities
  - Provides clean public API

## Import Usage

### In Tabs

Each tab imports only what it needs:

```python
# In coordstab.py
from .shared import MapCanvas, GPSReceiver, WebMercator

# In conftab.py
from .shared import CollapsibleSection, SLIDER_STYLESHEET, _get_slider_multiplier
```

### In Main Application

```python
# In seaboard_pyqt5.py
from tabs import (
    CoordsTab, MapTab, CamTab, ConfTab, PathsTab, InfoTab, ExitTab,
    shared  # Import shared module for resource injection
)

# Inject shared resources after initialization
shared.MapCanvas = MapCanvas
shared.GPSReceiver = GPSReceiver
# ... etc
```

## Dependency Graph

```
seaboard_pyqt5.py (main app)
  │
  ├─→ tabs/__init__.py
  │    ├─→ coordstab.py ─→ tabs/shared.py ─→ MapCanvas, GPSReceiver
  │    ├─→ maptab.py ─→ tabs/shared.py ─→ MapCanvas, WebMercator
  │    ├─→ camtab.py ─→ tabs/shared.py ─→ pause_all_cameras, etc
  │    ├─→ conftab.py ─→ tabs/shared.py ─→ CollapsibleSection
  │    ├─→ pathstab.py ─→ tabs/shared.py ─→ global_route_recorder
  │    ├─→ infotab.py
  │    ├─→ exittab.py ─→ tabs/shared.py ─→ start_new_cameras
  │    │
  │    └─→ tabs/shared.py (populated at runtime)
  │         └─→ tabs/utils.py (pure utility imports)
  │
  └─→ [Inject resources into tabs.shared]
       MapCanvas, GPSReceiver, WebMercator, global_route_recorder,
       pause_all_cameras, resume_all_cameras, start_new_cameras
```

## Adding a New Utility

To add a shared utility function or class:

1. Add it to `tabs/utils.py`
2. Export it from `tabs/__init__.py`
3. Import it in tabs that need it via `from .shared import <utility>`

Example:

```python
# In tabs/utils.py
def my_new_utility():
    """New shared utility function"""
    pass

# In tabs/__init__.py
from .utils import (
    # ... existing imports
    my_new_utility,  # Add here
)

# In any tab file
from .shared import my_new_utility
```

## Adding a New Dependency

To inject a new dependency from main app:

1. Add placeholder to `tabs/shared.py`
2. Add injection in `seaboard_pyqt5.py` within `SeeBoardApp.__init__()`
3. Import from `shared` in tabs that need it

Example:

```python
# In tabs/shared.py
MyNewClass = None  # Placeholder

# In seaboard_pyqt5.py SeeBoardApp.__init__()
shared.MyNewClass = MyNewClass

# In any tab file
from .shared import MyNewClass
```

## Testing

All tab modules can be tested in isolation:

```python
import sys
sys.path.insert(0, 'app')

from tabs import CoordsTab, MapTab, ...
# Test tab instantiation and methods
```

## Performance Considerations

- **Lazy Loading**: Tabs are instantiated only when first accessed
- **Camera Pause/Resume**: CamTab implements CPU optimization by pausing camera processing when not visible
- **Render Throttling**: MapTab uses throttled rendering to prevent CPU overload on Raspberry Pi

## Future Improvements

Potential enhancements to the tab structure:

1. Extract helper classes (WebMercator, MBTilesReader, MapRenderer) into separate files
2. Create formal Tab interface/protocol for consistent initialization
3. Add type hints for better IDE support
4. Create tab-specific configuration modules
5. Extract map utilities into dedicated `map_utils.py` module
6. Add tab-level logging and debugging support

## Troubleshooting

### Import Errors
- Ensure `app/` is in Python path: `sys.path.insert(0, 'app')`
- Check that all shared resources are injected before tab instantiation
- Verify `tabs/__init__.py` exports all required classes

### Circular Import Errors
- Use `tabs/shared.py` for dependencies instead of direct imports
- Don't import from main `seaboard_pyqt5.py` within tab files
- Keep utilities in `tabs/utils.py` with minimal external dependencies

### Missing Shared Resources
- Verify `SeeBoardApp.__init__()` injects all required resources
- Check that injection happens before tabs are created
- Add debug logging to `shared.py` to verify population

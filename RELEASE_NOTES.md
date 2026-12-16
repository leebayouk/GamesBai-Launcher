### What's New in v7.5.0

* **Performance & Smoothness Upgrades**
  - **Debounced Background Persistence (`AsyncDataSaver`):** Coalesces rapid library and settings writes onto a background thread with immutable JSON snapshots and a guaranteed synchronous flush on exit.
  - **Zero-PowerShell Native App Booster:** Replaced `powershell.exe` `Get-CimInstance` process queries in `boost_close_apps()` with native Win32 `CreateToolhelp32Snapshot` + targeted `QueryFullProcessImageNameW` lookups.
  - **Persistent Disk Thumbnail Cache & Async Cover Decoding:** Caches cropped tile thumbnails under `%APPDATA%\GamesBaiLauncher\cache` with automatic LRU pruning and decodes cache-miss covers off the UI thread via `_AsyncThumbBridge`.
  - **Virtualized List View (`VirtualizedListView`):** Viewport windowing for List View keeps memory flat and switching views instant even on 1,000+ game libraries.
  - **Cheaper `FullCoverTile` Hover Rendering:** Pre-caches pill metadata, `QColor` instances, and star pixmaps outside `paintEvent()`, and uses `p.translate()` with quantized clip-path caching for hover lift.
* **New Features & UI/UX Polish**
  - **Visual Cover Picker:** Browse and apply 6–9 cover candidates (SteamGridDB static + animated grids and zero-API-key Steam Store artwork) from the tile right-click **Artwork -> Pick cover visually...** menu or **Game Inspector**.
  - **1-Click Save Backup Restore & Live Backup Metadata:** Restore any timestamped save `.zip` directly from **Game Inspector -> Restore...** with zip-slip validation, an automatic pre-restore safety snapshot of current saves, and live backup count/size/timestamp metadata.
  - **Separate Keyboard & Controller Focus Ring:** Arrow keys (with 2D grid row stepping) and Xbox controller navigation now move a dedicated focus ring (`_focused_gid`) without popping up the multi-select batch bar.
* **Modular Architecture & 137-Group Test Suite**
  - Extracted `gamesbai/storage.py`, `gamesbai/artwork.py`, `gamesbai/updater.py`, `gamesbai/importers.py`, and `gamesbai/session_tracker.py` out of `core.py` / `main_window.py` with clean re-exports for backward compatibility.
  - Preserved all 129 existing test groups untouched and added behavioral groups `#130–#137` plus expanded real PySide6 offscreen `--gui-smoke-test` coverage.

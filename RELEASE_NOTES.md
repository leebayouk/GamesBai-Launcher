### What's New in v7.5.2

* **Performance & Rendering Optimizations**
  - **Async List View Thumbnails (`RoundedThumb`):** Decodes List View cover thumbnails asynchronously off the UI thread with cached rounded clip paths and gradient brushes, and stops pending callbacks cleanly when `VirtualizedListView` recycles off-screen rows.
  - **Faster Grid Materialization:** Skips synchronous `.exe` icon extraction in `FullCoverTile` when a cover image is queued for async decode, falling back to the executable icon only if cover decoding fails.
  - **Single-Pass Library Filtering:** Optimized `filter_and_sort_games()` to filter in a single pass with hoisted timestamps and reduced per-call allocations.
  - **Tray Pool Cleanup:** Automatically shuts down the idle async thumbnail thread pool when minimizing to the system tray.
* **Bug & Glitch Fixes**
  - **Thread-Safe Thumbnail Cache Writes:** Keyed temporary thumbnail cache files by thread ID (`os.getpid()` + `threading.get_ident()`) with guaranteed cleanup on write failure.
  - **Data Persistence Race Prevention:** Flushes `AsyncDataSaver` before `reload_disk` refreshes and before Library Backup export/restore so recent edits are never lost or overwritten.
  - **Visual Cover Picker Polish:** Added request-token gating to discard stale out-of-order searches, fixed static `.webp` SteamGridDB covers being mislabeled as animated, and updated failed thumbnail previews to display `"No preview"` instead of staying stuck on `"Loading..."`.
  - **Keyboard Focus & Artwork Polish:** Pressing `Esc` or clicking a tile with the mouse now cleanly clears the keyboard focus ring; background art/RAM/update callbacks guard against shutdown; SteamGridDB updates stop active cover movies and evict replaced cache entries.
  - **Save Folder Env Vars & Win32 Safety:** Expanded environment variables (e.g. `%APPDATA%`) inside save backup and restore paths, and centralized `SetPriorityClass`, `SetProcessInformation`, and `SetThreadExecutionState` ctypes prototypes under `_WIN32_API_LOCK`.
* **Build & Release Hardening**
  - Fixed `build_setup.bat` so clearing `QT_QPA_PLATFORM` no longer masks a failing `--gui-smoke-test` exit code, matched CI strict warning flags, ignored `SHA256SUMS.txt` in `.gitignore`, and expanded the test suite to **141 automated test groups** without removing or weakening any existing test.

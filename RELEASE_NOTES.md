### What's New in v7.8.0

* **Process Safety, Handle-Leak Fixes & Event-Driven Cleanup**
  - **Shutdown & Quitting Guards (`_run_local_game`):** Added `not self._quitting` guards on all `game_finished.emit()` exits inside `_run_local_game()` so closing GamesBai while a local game is tracked never fires late Qt signals.
  - **Zero Handle Leaks on Failed Launches:** Failed Steam and URI launch paths in `launch_game()` now call `_cleanup_session_handles(gid)` before popping the session entry, preventing leaked Win32 `stop_event` handles.
  - **Thread-Safe `_SharedSessionMonitor.shutdown()`:** Signals the wake event and briefly joins the hub thread before closing Win32 handles so `WaitForMultipleObjects` never races with handle teardown.
  - **Event-Driven Wrapper Timeout Wait:** Replaced the 0.35s polling loop after a `use_watch` timeout in `_run_local_game()` with `wait_for_pid_exit_or_event()` on Windows.
* **O(1) Library Lookups, Rename & Backup Fixes**
  - **O(1) Game Index Everywhere:** Replaced remaining linear `self.data["games"]` scans across `MainWindow`, `DialogsMixin`, and `GameInspectorDrawer` (`_get_game()`) with O(1) `_get_game_by_id()` lookups.
  - **Clean Inline Rename (`rename_game`):** Now ignores blank or unchanged names, syncs List View thumbnail initials in place, and re-sorts automatically when an alphabetical sort mode is active.
  - **Complete Backup Restore Cache Reset:** `restore_library_backup_dialog()` now rebuilds `_games_by_id` and clears the memoized animated-image header cache alongside icon/cover/color caches.
  - **Bounded Cover Picker Worker Pool:** Replaced per-thumbnail daemon thread bursts in `show_cover_picker_dialog()` with a bounded 4-worker `ThreadPoolExecutor` that cancels pending futures immediately on dialog close or re-search.
* **UI Theme Cohesion, Docs & CI Modernization**
  - **Zero Hardcoded Purple Leaks:** Synced the sidebar brand title hover color, initial search/batch bar styles, and secondary action buttons in Settings, Playtime, Diagnose, and About to the active theme palette.
  - **Updated Feature Guide Hotkeys:** Documented `/`, `Ctrl+K`, `Home`/`End`/`PageUp`/`PageDown`, `I`/`Space`, `F`, and `Esc` inside the in-app Feature Guide.
  - **GitHub Actions v7 + Pip Caching:** Upgraded `.github/workflows/release.yml` to `actions/checkout@v7` and `actions/setup-python@v7` with `cache: 'pip'` for faster, modern Node 24 Windows release builds.
* **Tests & Verification**
  - Expanded the automated self-test suite to **160 groups** (`#156`–`#160`), added rename validation checks to `--gui-smoke-test`, and eliminated broken-pipe stderr noise in test `#122` without weakening any test.

---

### What's New in v7.7.0

* **Persistent Virtualization & Rendering Pipeline**
  - **Persistent Virtual Grid & List Across Filter/Search/Sort:** `MainWindow.render_games()` now preserves and reuses the active `VirtualizedTileGrid` and `VirtualizedListView` (plus their widget pools) across search keystrokes, store filter pills, sidebar filters, and sort changes instead of destroying and rebuilding widgets.
  - **Priority LIFO Cover Decode Stack:** Upgraded `_AsyncThumbBridge` to a 3-worker LIFO priority stack with a 192-entry LRU pixmap cache so visible tiles always decode ahead of fast-scrolled off-screen items.
  - **Zero-QSS-Repolish List Rows & Smart Thumb Rebinding:** Converted `GameListRow` from per-state `setStyleSheet()` repolishes to native `QPainter` card rendering (matching `FullCoverTile`), updated `RoundedThumb.rebind()` to skip redundant brush/pixmap work when unchanged, and enabled in-place `update_tile_in_place()` for List View rows as well as Grid tiles.
  - **Hover Animated-Cover Rebalancing & Memoized Header Detection:** Added `VirtualizedTileGrid.rebalance_anim_budget()` on tile hover so hovering a 9th animated cover plays immediately within the 8-tile cap, and memoized `is_animated_image_file()` by `(path, mtime_ns, size)` to eliminate repeated disk reads during scrolling.
  - **Precision Touchpad & External Scroll Sync:** Enhanced `MomentumScrollArea` with native `pixelDelta()` handling, no-overflow passthrough, and automatic glide cancellation on keyboard or scrollbar jumps.
* **UI Polish, Theme Cohesion & Power-User Navigation**
  - **Full Theme Accent Synchronization:** Synced Search box focus borders, tile density slider sub-page/handle fill, Multi-Select Batch Bar chrome, and recycled `InlineTitleWidget` accents/fonts to the active theme palette across all themes.
  - **Dynamic Store Filter Pills with Live Counts:** Empty store pills now auto-hide to declutter the header bar while keeping `All` and populated storefronts visible with live `(count)` tooltips.
  - **Multi-Token Search & Richer Keyboard Navigation:** Added multi-token matching in `filter_and_sort_games()` (e.g., `"spider miles"` matches `"Spider-Man: Miles Morales"`), reused `_search_key` in name-sorted modes, and added `Ctrl+K` (search), `Home` / `End` / `PageUp` / `PageDown` (grid/list jump), `I` / `Space` (open Game Inspector), and `F` (toggle Favorite).
* **Storage & Networking Optimizations**
  - **Single-Pass AsyncDataSaver:** Eliminated double JSON parse/dump overhead by writing pre-serialized library and telemetry JSON directly under `_DATA_LOCK`.
  - **True LRU Keep-Alive Pool:** Upgraded `_HttpKeepAlivePool` to oldest-entry LRU eviction with clean socket closure on drop and cap trim.
* **Tests & Verification**
  - Expanded the automated self-test suite to **155 groups** (`#151`–`#155`) and added persistent-grid, dynamic-pill, and List-View in-place checks to `--gui-smoke-test`.

---

### What's New in v7.6.0

* **Process & Launch Engine**
  - **Event-Driven Exit Detection (`WaitForMultipleObjects`):** Active game watchers now open process handles with `SYNCHRONIZE` and block on `WaitForMultipleObjects([hProcess, hStopEvent])` for zero polling CPU during gameplay and sub-millisecond stop/exit response.
  - **Win32 Job Objects + IOCP (`Win32JobTracker`):** Local launcher-wrapped games now attach to a Win32 Job Object + I/O Completion Port (`JOB_OBJECT_MSG_NEW_PROCESS` / `JOB_OBJECT_MSG_ACTIVE_PROCESS_ZERO`) for kernel-driven child-process discovery and clean full process-tree termination on Frozen-Game Rescue.
  - **Shared Session-Monitor Hub (`_SharedSessionMonitor`):** Added a single persistent Win32 wait hub capable of monitoring multiple active game handles concurrently.
  - **Per-Game Working Directory & Environment Variables:** Added Working Directory override (with folder picker) and semicolon-separated `KEY=VALUE` Environment Variables in Game Inspector, merged case-insensitively into the sanitized `build_clean_game_env()` environment.
* **Rendering, Graphics & Virtualized UI Engine**
  - **Widget Recycling Pools:** Both `VirtualizedTileGrid` (`FullCoverTile.rebind_game()`) and `VirtualizedListView` (`GameListRow` + `RoundedThumb.rebind()`) now recycle off-screen widgets instead of destroying and recreating Qt widgets on fast scroll.
  - **DPI-Aware Pre-Baked Cover Thumbnails:** Static covers are decoded at `round(tw * dpr) x round(th * dpr)` with rounded corners and the bottom contrast gradient composited once into premultiplied ARGB32 cache images, eliminating software `QPainterPath` clipping and gradient repaints on idle cards.
  - **Direct `QPixmap.fromImageReader()` Fast Path:** Disk thumbnail cache hits now load directly into `QPixmap` without an intermediate `QImage` copy or worker-thread hop.
  - **Async `.exe` Icon Extraction & Animated-Cover Budget:** Moved fallback `.exe` icon decoding onto the background `_AsyncThumbBridge` worker pool, cached `QMovie` source dimensions, and capped concurrent playing animated covers to the 8 tiles closest to viewport center (hovered tiles prioritized).
* **Networking, Storage & Indexing Engine**
  - **Persistent HTTP/HTTPS Keep-Alive Pool:** SteamGridDB API calls, Steam Store cover searches, and image downloads now reuse thread-local TLS/TCP keep-alive connections via `_HttpKeepAlivePool` (`close_http_pool()` on tray trim and exit).
  - **Split Hot Telemetry (`telemetry.json`):** Separated `play_history` and `session_log` from `library.json` so routine UI/settings saves skip serializing telemetry unless `dirty_telemetry=True`.
  - **O(1) Library Indexing:** Added pre-indexed lowercase `_search_key` per game and an O(1) `_games_by_id` lookup map on `MainWindow`.
* **Windows System, Storefront Sync & Diagnostics**
  - **Zero-PowerShell Native `.lnk` & GPU Detection:** Added a pure-Python binary MS-SHLLINK `.lnk` parser (`parse_windows_lnk_binary`) and direct Windows Display Class Registry GPU reader (`_detect_windows_gpus_registry`) with PowerShell kept only as fallback.
  - **Live Manifest Watcher & Parallel Store Scans:** Added `QFileSystemWatcher` monitoring on Steam `steamapps` and Epic `Manifests` folders plus startup manifest fingerprinting (`auto_sync_stores` toggle + Sync Now in Settings), parallelized multi-store scanning via `ThreadPoolExecutor`, and added a dynamic **Recent games** quick-launch submenu to the system tray.
  - **Rotating Crash & Diagnostics Log:** Added a 256 KB rotating `launcher.log` ring buffer wired to `sys.excepthook` and `threading.excepthook`, with a 30-line log viewer and Open Log File button inside Diagnose.
* **Tests & Verification**
  - Expanded the automated self-test suite to **150 groups** (`#144`–`#150`) covering every new engine, storage, networking, parser, and UI upgrade.

---

### What's New in v7.5.3

* **Process Tracking & Updater Optimizations**
  - **Single-Snapshot Multi-Process Lookup (`find_running_process_from_names`):** Steam multi-API games and Riot/VALORANT wrapper handoffs now check all candidate executable names in a single Win32 `CreateToolhelp32Snapshot` instead of taking 3-4 snapshots per second.
  - **Clean Shutdown Guards:** Added missing `not self._quitting` guards on `game_finished.emit()` inside `_watch_steam_game()` so closing the launcher during an active watch never emits late signals.
  - **Early Oversized Update Rejection:** `download_update_installer()` now checks `Content-Length` against the 250 MB safety limit before downloading body chunks.
* **Qt6 Stability & Everyday UX Improvements**
  - **Persistent View Mode (`view_mode`):** GamesBai Launcher now remembers whether you prefer Grid View or List View across restarts.
  - **1-Click Reset Cover:** Added **Reset cover** to the right-click **Artwork** submenu to clear unwanted or broken custom covers, stop any active cover movie, and evict RAM/disk caches in place.
  - **Faster Keyboard Search:** Press `/` from anywhere in the library to focus the search bar, and press `Esc` to clear active search text once selection/focus is cleared.
  - **Qt6 Cover Headroom & Error Recovery:** Raised `QImageReader.setAllocationLimit(256)` for high-resolution/animated covers, wired `QMovie.error` to fall back cleanly to the static cover on corrupt frames, and eliminated redundant per-second stylesheet string rebuilds on the Now Playing indicator dot.
* **Tests & Reliability**
  - Expanded the automated self-test suite to **143 groups** (`#142` single-snapshot lookup, oversized updater rejection, and `view_mode` schema; `#143` Qt6 allocation limit, `QMovie` error fallback, `reset_cover_for_game`, `/` shortcut, and quitting guards).

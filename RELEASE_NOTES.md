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

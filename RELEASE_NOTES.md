### What's New in v6.6.0

* **Thread-Safe Win32 `ctypes` Prototype Cache (Fixes Multi-Thread Race & Cuts FFI Overhead)**
  - Hoisted all 15 hot Win32 `ctypes.Structure` definitions (`PROCESSENTRY32W`, `FILETIME`, `MEMORYSTATUSEX`, `PDH_FMT_COUNTERVALUE*`, `ICONINFO`, `BITMAP`, `XINPUT_*`, etc.) to module level and added a lock-guarded, once-initialized `_get_win32_api()` cache.
  - Eliminated a subtle multi-thread `ctypes.ArgumentError` race where concurrent game-watcher and overlay threads redefined local `PROCESSENTRY32W` classes and mutated global `ctypes.windll.kernel32.Process32FirstW.argtypes`, preventing spurious `tasklist.exe` subprocess fallbacks and missed process checks.
* **Zero-Churn In-Game FPS HUD & Painter Optimizations**
  - Added `compute_stable_hud_width()` hysteresis (8 px buckets, 18 px shrink threshold) so minor FPS/GPU digit jitter (e.g., `99 ↔ 100 FPS`) no longer churns Win32 `CreateRoundRectRgn` / `SetWindowRgn` GDI handles on every tick.
  - Pre-cached `FpsHudOverlay` `QFontMetrics`, `QColor`, and `QPen` objects, eliminated duplicate display formatting per tick, short-circuited Alt-Tab process snapshots while a pinned PID is alive, cached `BrandLogo` SVG pixmaps and `FullCoverTile` background gradient brushes, collapsed `render_games()` sidebar counters into a single pass, and tightened Qt's internal `QPixmapCache` limit to **4 MB**.
* **Tracking, Rescue & Shutdown Reliability Fixes**
  - Fixed stale `_manual_pinned` state in `FpsHudOverlay.start_tracking()` so launching a tracked game after a manual `Ctrl+Alt+F` toggle cleanly exits the HUD when the game closes.
  - Fixed `FpsHudOverlay._end_preview()` to always stop `_preview_timer`, and synced saved HUD settings in Settings when the 7-second preview auto-ends.
  - Fixed `_watch_steam_game()` falsely marking Stop Tracking / Quit as `rescued=True`, made `rescue_frozen_games()` clear `PLAYING` sessions idempotently even for URI/no-exe games, parented the tray `QMenu` to `MainWindow`, cleared `running_sessions` immediately on exit, wired `app.aboutToQuit` to `_cleanup_before_exit()`, and expanded `--self-test` to **104 automated test groups**.

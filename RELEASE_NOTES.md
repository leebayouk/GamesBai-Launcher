### What's New in v6.7.0

* **Removed In-Game FPS Overlay Subsystem (~2,380 Lines Trimmed)**
  - Removed the entire FPS HUD (`FpsHudOverlay`, `LivePerfMonitor`, ETW/DXGI/PDH counters, `Ctrl+Alt+F` global hotkey, sidebar/tray toggles, Settings preview section, and Diagnostics lines) for a leaner, cleaner launcher with zero overlay overhead.
* **Faster Startup, Async Steam Import & Smarter Disk Scanning**
  - Made `GameInspectorDrawer` lazily instantiated on first open (`_ensure_inspector()`), cutting startup widget allocations and baseline RAM.
  - Moved `import_steam()` onto an asynchronous background worker (`GamesBai_SteamScan`) so large Steam libraries never stall the UI.
  - Rewrote `find_main_exe()` using an iterative `os.scandir()` DFS (avoiding extra Windows `stat` syscalls per file), deferred startup cover checks by `350 ms`, and skipped redundant Registry writes when `0` new games are added.
  - Added ergonomic keyboard shortcuts: **`Ctrl + R`** / **`F5`** to refresh the library and **`Ctrl + ,`** to open Settings.
* **Bug Fixes, Reliability & CI Hardening**
  - Fixed a startup `AttributeError` where `Ctrl+R` / `F5` referenced `self.manual_refresh` instead of `self._on_manual_refresh`.
  - Fixed **Stop Tracking** potentially closing open game wrappers in `_monitor_wrapper_and_auto_child()` and elevated `_run_local_game()` by checking `_is_session_stopped(gid)` consistently.
  - Fixed `dropEvent()` so dropped Steam `.url` shortcuts receive High-Perf GPU rules, re-dropped games clear `dismissed_desktop_keys`, and cover downloads only run when new games were actually added.
  - Added duplicate-dialog & teardown guards in `_on_update_check_done()`, `_on_update_download_done()`, and `_watch_steam_game()`, removed 9 stale legacy timer lookups from `_stop_all_timers()`, hardened `.github/workflows/release.yml` exit-code checks, and verified all **80 automated test groups**.

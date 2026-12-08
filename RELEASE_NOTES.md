### What's New in v6.8.0

* **Incremental Tile Updates (`FullCoverTile.refresh_state()` & `MainWindow.update_tile_in_place()`)**
  - Toggling favorites, launching games, and finishing play sessions now update the affected tile (including icon/missing-state changes), sidebar counters, Hero banner, and open Game Inspector in place without tearing down or rebuilding the grid layout.
* **Atomic Local JSON Storage (Replacing `REG_SZ`)**
  - Moved primary library storage from a single Windows Registry string to an atomic UTF-8 JSON file at `%APPDATA%\GamesBaiLauncher\library.json` using `fsync` + `os.replace()`, rolling `.bak` backups with automatic corruption recovery, and temp-file cleanup on failure.
  - Existing libraries stored in Windows Registry (`HKCU\Software\GamesBaiLauncher` or legacy `MyGameLauncher`) migrate automatically on first launch.
* **Modular `gamesbai/` Package Architecture & Deep Code Cleanup**
  - Split the 16,000-line monolith into a clean layered package (`gamesbai/constants.py`, `gamesbai/win32_api.py`, `gamesbai/core.py`, `gamesbai/ui_widgets.py`, `gamesbai/main_window.py`, `gamesbai/selftest.py`) with a thin `launcher.py` entrypoint and zero circular imports.
  - Removed dead no-op stubs, unused caches (`_TILE_COVER_CACHE`), unused imports, and unreachable cover branches across `ui_widgets.py` and `main_window.py`.
* **Reliability Fixes, Streaming Updater & PySide6 6.12 LTS Build**
  - Fixed 14 potential Windows Registry handle leaks by scoping all `winreg.OpenKey`/`CreateKeyEx` calls in `with` context managers.
  - Rewrote `download_update_installer()` to stream 64 KB chunks directly to disk (constant memory usage instead of buffering up to 250 MB in RAM) with automatic temp-file cleanup on error.
  - Added `destroyed` cleanup hooks to all 7 `_SMOOTH_CLOCK` animated widgets to prevent dangling timer callbacks, updated `requirements.txt` to `PySide6>=6.12.0` with tighter Qt6 DLL trimming, hardened `.github/workflows/release.yml` exit-code checks, and verified all **90 automated test groups**.

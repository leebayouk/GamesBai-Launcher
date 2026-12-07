### What's New in v6.8.0

* **Incremental Tile Updates (`FullCoverTile.refresh_state()` & `MainWindow.update_tile_in_place()`)**
  - Toggling favorites, launching games, and finishing play sessions now update the affected tile, sidebar counters, and Hero banner in place without tearing down or rebuilding the grid layout (falling back to a full render only when visible membership or sort order actually changes).
* **Atomic Local JSON Storage (Replacing `REG_SZ`)**
  - Moved primary library storage from a single Windows Registry string to an atomic UTF-8 JSON file at `%APPDATA%\GamesBaiLauncher\library.json` using `fsync` + `os.replace()` and a rolling `.bak` backup with automatic corruption recovery.
  - Existing libraries stored in Windows Registry (`HKCU\Software\GamesBaiLauncher` or legacy `MyGameLauncher`) are migrated automatically on first launch.
* **Modular `gamesbai/` Package Architecture**
  - Split the 16,000-line monolith into a clean layered package (`gamesbai/constants.py`, `gamesbai/win32_api.py`, `gamesbai/core.py`, `gamesbai/ui_widgets.py`, `gamesbai/main_window.py`, `gamesbai/selftest.py`) with a thin `launcher.py` entrypoint and zero circular imports.
* **PySide6 6.12 LTS Target & Tighter Build Trimming**
  - Updated `requirements.txt` to `PySide6>=6.12.0`, added `--collect-submodules gamesbai`, and expanded PyInstaller + post-build trimming to strip unused Qt6 6.12 DLLs (`Qt6OpenGLWidgets`, `Qt6SpatialAudio`, `Qt6HttpServer`, `Qt6Grpc`, `Qt6Protobuf`, `Qt6Labs`, `Qt6Test`) and dev folders (`include`, `typesystems`, `glue`, `examples`).
  - Expanded the automated self-test suite to **85 test groups** covering all modules.

### What's New in v6.9.0

* **SHA-256 Auto-Update Verification (`SHA256SUMS.txt`)**
  - GitHub Actions now computes and publishes `SHA256SUMS.txt` alongside `GamesBaiLauncher_Setup.exe` and `GamesBaiLauncher_Portable.zip`.
  - `download_update_installer()` hashes the downloaded installer incrementally while streaming 64 KB chunks to disk and aborts (deleting the temporary file) if the SHA-256 digest does not match the release manifest.
* **Real PySide6 Offscreen GUI Smoke Test in CI (`--gui-smoke-test`)**
  - Added `run_gui_smoke_test()` and `python launcher.py --gui-smoke-test`, executed on `windows-latest` with `QT_QPA_PLATFORM=offscreen` during every GitHub release build.
  - Verifies real `MainWindow` startup, grid/list view rendering, incremental favorite updates, tile aspect/zoom changes, `GameInspectorDrawer`, `ThemedDialog`, `StartupSplash`, and clean exit teardown before packaging.
* **Dialogs Extracted to `gamesbai/dialogs.py`**
  - Moved all 15 modal dialog methods (~2,000 lines: Settings, Updater, Playtime, Diagnose, Shader Cache Cleaner, Storage Analyzer, Desktop Scan, Steam Account Switcher, Folders, About, Feature Guide) out of `main_window.py` into `DialogsMixin` in `gamesbai/dialogs.py`.
* **Zero Star Imports (`import *`) Across the Codebase**
  - Replaced every `from .module import *` across all 8 `gamesbai/` modules and `launcher.py` with clean, sorted explicit imports, removing leftover unused stdlib imports and expanding the automated self-test suite to **95 groups**.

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

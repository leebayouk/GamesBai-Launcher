### What's New in v7.1.4

* **Bug Fixes & Stability**
  - Fixed a tray menu signal bug where `QAction.triggered(False)` passed `False` into `restore_from_tray(smooth_popup=...)`, disabling the 60 FPS smooth pop-up when reopening GamesBai Launcher from the system tray menu.
  - Fixed a window position drift glitch when the 60 FPS pop-up animation was interrupted by re-triggering or minimizing to tray mid-glide (`_cancel_reveal_animation()` now snaps back to the exact target coordinates before saving state or starting a new reveal).
* **Code Cleanup & Optimization**
  - Removed the unused legacy `FlowLayout` class (~65 lines) and unused `QLayout` import from `gamesbai/ui_widgets.py`, and cleaned stale comments across `core.py`, `ui_widgets.py`, and `main_window.py`.
* **Verified 107-Group Self-Test Suite**
  - All 106 existing test groups preserved untouched plus new group #107 verifying dead-code removal, drift-free reveal cancellation, and tray signal wiring.

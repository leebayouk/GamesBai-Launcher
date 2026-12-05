### What's New in v6.5.1

* **Win32 Privilege & XInput 64-Bit Reliability Fixes**
  - Migrated `_enable_win32_privilege()` to `ctypes.WinDLL("advapi32", use_last_error=True)` with `ctypes.set_last_error(0)` / `ctypes.get_last_error()` so Windows thread-local `LastError` cannot be clobbered between FFI calls during Standby RAM privilege checks.
  - Declared explicit 64-bit `argtypes` and `restype` signatures on `XboxControllerPoller` (`XInputGetState` and `XInputGetBatteryInformation`).
* **Watch-Process "Stop Tracking" & Background Thread Safety**
  - Guarded `terminate_wrapper_pid_gracefully()` on both standard and elevated `use_watch` launch paths so clicking **Stop Tracking** clears `PLAYING` status without ever closing the user's open game launcher.
  - Replaced blocking `proc.wait()` calls in `_run_local_game()` with interruptible poll loops so watcher threads exit immediately on **Stop Tracking** or app quit.
* **Settings FPS HUD Preview & Manual Pin Preservation**
  - Fixed hiding or closing Settings FPS Preview from wiping out an active in-game FPS HUD session; preview now ends cleanly via `_end_preview()` and restores saved config without clobbering active manual `Ctrl+Alt+F` pins.
* **Shortcut, Relocation, Selection & Diagnostics Fixes**
  - Added shared `resolve_steam_acf_details()` and `apply_riot_shortcut_metadata()` helpers so drag-and-drop and **Add Game** `.url`/`.lnk` shortcuts resolve Steam install paths/executables and Riot product watch binaries consistently with Desktop auto-detect.
  - Fixed `relocate_game_exe()` to preserve VALORANT/Riot routing, apply GPU preferences via `resolve_graphics_target_exe()`, reset stale install sizes, and refresh icon caches.
  - Cleared stale multi-select highlight borders when right-clicking an unselected game, cached `is_win32_etw_permitted()` to prevent UI-thread stalls, fixed VALORANT GPU rule counting and `Ctrl+Alt+F` hotkey status in **Diagnose**, and expanded `--self-test` to **98 automated test groups**.

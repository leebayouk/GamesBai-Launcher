### What's New in v6.5.0

* **64-Bit Windows Native API Hardening**
  - Added explicit `argtypes` and `restype` signatures across all 64-bit Win32 `ctypes` calls (`GetDC`, `ReleaseDC`, `GetCurrentProcess`, `SetProcessWorkingSetSize`, `DwmSetWindowAttribute`, `ShellExecuteW`, `ShellExecuteExW`, `WaitForSingleObject`, `CloseHandle`, `DeleteObject`, `GetObjectW`, `GetDIBits`, `DestroyIcon`, and `IsUserAnAdmin`) to prevent 32-bit handle truncation and GDI handle leaks on 64-bit Windows.
* **VALORANT & Multi-Game Wrapper Graphics Fix**
  - Added `resolve_graphics_target_exe()` so **Game Inspector** toggles (High-Performance GPU, Win11 Auto HDR, Optimizations for Windowed Games) and auto-launch GPU rules always target `VALORANT-Win64-Shipping.exe` instead of `RiotClientServices.exe`.
* **Smarter Steam & Manual FPS HUD Lifecycle**
  - Persists auto-detected Steam `.exe` paths immediately and resyncs FPS HUD process targets on launch.
  - Auto-releases manually pinned (`Ctrl+Alt+F`) FPS overlays once an untracked external game exits so background polling drops cleanly to 0% idle CPU.
* **Qt6 Raster & Zero-Rebuild List View Optimizations**
  - Upgraded `to_grayscale()` and high-DPI `.exe` icon extraction to `QImage.Format.Format_ARGB32_Premultiplied` for faster Qt6 Raster blitting.
  - Cached `FullCoverTile` rounded clip paths and bottom gradients across hover animation frames.
  - Added in-place `GameListRow.set_selected()` and auto-scroll so **List View** keyboard, Xbox controller, and `Ctrl+Click` / `Shift+Click` selection perform zero DOM rebuilds.
* **Clean Teardown & 92-Group Automated Test Suite**
  - Unified `closeEvent()` and `quit_app()` into an idempotent `_cleanup_before_exit()` routine that deterministically closes the native FPS HUD HWND, removed 9 dead unused symbols, and expanded `--self-test` to **92 automated test groups**.

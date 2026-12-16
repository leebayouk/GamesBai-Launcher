### What's New in v7.4.3

* **Faster Startup & Instant-Open Option**
  - **Snappier Startup Splash + Toggle:** Reduced splash wait from ~2.0s to ~0.55s with `PreciseTimer` pacing and non-reentrant progress updates, plus a new **Startup splash screen** toggle in **Settings -> Appearance & Audio** for instant window opening.
  - **Lazy Self-Test Module Loading:** Removed eager top-level imports of `gamesbai/selftest.py` so normal launches skip loading the test suite.
  - **Thread-Safe Async SFX Prewarming:** Added lock-protected, unique-temp-file `play_async()` and `prewarm_async()` to `SoundEffectsManager`, fixing startup temp-file race conditions on Windows and eliminating first-click WAV generation stalls.
  - **Deferred Animated Cover Spin-Up:** Deferred `QMovie` decoder start on `FullCoverTile.showEvent()` with deleted-widget lifecycle guards so initial library paint happens immediately.
* **UI Responsiveness, Stability & Bug Fixes**
  - **Decode-Time Cover Downscaling:** `get_cached_cover_pixmap()` now scales covers during decode via `QImageReader.setScaledSize()` and tracks nanosecond `mtime_ns`.
  - **Jitter-Free 60+ FPS Active Clock:** Switched `_SmoothFrameClock` to `PreciseTimer` while keeping 0% idle CPU when settled.
  - **5s Missing-File Cache & Fast-Path `eventFilter`:** Cached missing-file scans across rapid search/filter actions (auto-invalidated on refresh, variant switch, and backup restore) and short-circuited frameless edge-resize checks away from window edges.
  - **Lock-Safe Online Artwork & Full Cache Eviction:** Switched `fetch_online_cover_for_game()` and `sgdb_fetch_and_save_game_art()` to `write_artwork_file_safe()`, normalized path matching in cache eviction, and evicted `_COVER_DOM_COLOR_CACHE` on cover updates and backup restores.
  - **Qt Deferred-Timer & Theme Cleanup:** Guarded `VirtualizedTileGrid` window-state sync against deleted widgets, reset ambient glow boost on theme change, and removed unused imports.
* **Verified 129-Group Self-Test Suite & Hardened CI**
  - Preserved all 128 existing test groups untouched, added group #129 covering concurrent SFX stress, atomic cover writes, normalized cache eviction, and deferred Qt safety, and expanded GitHub Actions CI with `-O0`/`-O2` compile + lazy-import checks and broader PySide6 offscreen GUI smoke tests.

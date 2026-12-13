### What's New in v7.3.3

* **Smooth Zoom, Overscan Animation & Cache Optimizations**
  - **Zero Disk Thrashing During 60 FPS Zoom:** Defers cover pixmap resampling and `QMovie` rescaling until zoom settles, keeping tile resizing fluid with zero UI-thread stalls.
  - **Overscan Animated Cover Pausing:** Tracks exact viewport intersection on virtualized tiles so off-screen overscan rows pause their `QMovie` decoders until scrolled into view.
  - **Targeted Cache Eviction & In-Place Art Updates:** Background cover and SteamGridDB downloads now evict only updated paths and refresh tiles in place so active animated covers on other tiles never restart from frame 0.
* **Animated WebP, File-Lock & UI Glitch Fixes**
  - **RIFF Chunk WebP Detection:** Parses `VP8X` animation flags and `ANIM`/`ANMF` chunks across 64 KB so animated `.webp` files with large ICCP/EXIF headers animate reliably.
  - **Lock-Safe Atomic Artwork Replacement:** Stops active `QMovie` file handles before replacing covers and writes atomically via `write_artwork_file_safe()` with unique-filename fallback to avoid Windows `WinError 32` locks, plus `mtime_ns` tracking in `_cover_sig`.
  - **Early Oversize Download Rejection & Aspect-Safe Decoding:** Checks `Content-Length` upfront and streams in 64 KB chunks; skips forced `QMovie.setScaledSize()` when source dimensions are unknown to prevent aspect stretching.
  - **Dialog & Focus Polish:** Deduplicated `ThemedDialog` teardown signals, canceled dialog pop-in on header drag, synced focus state after file dialogs, standardized `"portrait"` fallbacks, removed unused SVG icons/variables, and added offscreen GUI smoke testing to `build_setup.bat`.
* **Verified 125-Group Self-Test Suite**
  - Preserved all 122 existing test groups untouched and added groups #123–#125 covering every fix.

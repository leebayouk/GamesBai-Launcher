### What's New in v8.2.4

* **Fixed Frozen Zombie `Now Playing` Bar & `● 1 RUNNING` Pill After Game Exit**
  - **Root Cause (`isVisible()` vs `isHidden()` while minimized to tray):** In Qt 6, `child.isVisible()` returns `False` whenever the parent `MainWindow` is hidden in the system tray. Because `_on_game_finished()` called `_update_now_playing_bar()` right before `restore_from_tray()`, the `if self.now_playing_bar.isVisible():` and `elif self.running_hdr_pill.isVisible():` guards evaluated to `False` and skipped `.hide()`. When GamesBai restored from tray, the stale `Now Playing: <Game>  00:00:00` bar and `● 1 RUNNING` pill reappeared frozen on screen even though the session had already ended (`Finished playing <Game>`).
  - **Complete Fix (`gamesbai/main_window.py`):** Replaced all child `.isVisible()` hide/show guards on `now_playing_bar`, `running_hdr_pill`, `ram_lbl`, and `density_slider` with `.isHidden()`, synced `_update_now_playing_bar()` unconditionally inside `showEvent()`, and ensured clicking **Stop Tracking** always clears any stale bar state.
* **Tests & Verification**
  - Expanded the automated self-test suite to **202 groups** (`#202`) ensuring child hide/show guards never use ancestor-dependent `.isVisible()`.

---

### What's New in v8.2.3

* **OS-Independent 1-Second Play Heartbeat (Fixes Frozen Now Playing Timer)**
  - **Dedicated On-Demand Heartbeat Thread (`_start_play_heartbeat` / `play_tick`):** Added a lightweight background `threading.Event.wait(1.0)` heartbeat thread active **only while a game is running** (0% idle CPU and zero threads when idle) that emits `play_tick` into Qt's event loop via `QueuedConnection`, guaranteeing the live Now Playing timer ticks every second even if Windows `WM_TIMER` or WinMM `PreciseTimer` stalls.
  - **Clean `QTimer` Re-Registration & Immediate Repaint:** Fixed `_sync_power_state()` to `stop()` `_play_timer` before changing `timerType()` or interval, deduplicated overlapping ticks (`< 0.25s`), and forced immediate `np_timer_lbl.update()` / `now_playing_bar.update()` repaints whenever the timer string changes.
* **Tests & Verification**
  - Expanded the automated self-test suite to **201 groups** (`#200`–`#201`) covering the on-demand play heartbeat thread, clean `QTimer` re-registration, tick deduplication, and immediate Now Playing repainting.

---

### What's New in v8.2.2

* **Fixed Exit Crash Storm, Stuck Game Tracking & Frozen Live Timer**
  - **Eliminated `libshiboken` `QTimer` Already-Deleted Crash Storm on Exit (`gamesbai/ui_widgets.py`, `gamesbai/main_window.py`):** Guarded every `_SmoothFrameClock` timer access with safe `RuntimeError` handling and added `_SMOOTH_CLOCK.shutdown()` during `_cleanup_before_exit()`, stopping the 30+ `[CRASH]` tracebacks logged on exit when widget `destroyed` signals fire after Qt tears down the parentless `QTimer`.
  - **Fixed External App Hijack Keeping Closed Games Stuck on `● 1 RUNNING` (`gamesbai/core.py`, `gamesbai/session_tracker.py`):** Scoped both `Win32JobTracker` (`JOB_OBJECT_MSG_NEW_PROCESS`) and `find_spawned_child_game()` strictly to the game's own `install_dir` (removing the broad parent-folder scan) so opening a browser or external app from a game (e.g., Geometry Dash / Geode opening `BrowseBai.exe`) can never hijack session tracking.
  - **Preserved Full Session Minutes Across Child Handoffs (`gamesbai/session_tracker.py`):** Stopped child-process handoffs from discarding earlier minutes by emitting `max(c_el, int(time.monotonic() - start))`.
  - **Unthrottled Visible Live Timer Under Windows 11 EcoQoS (`gamesbai/main_window.py`):** Automatically lifts Windows EcoQoS while the GamesBai window is visible on screen (and re-engages EcoQoS when hidden to tray), added `enterEvent()` timer refresh when hovering an unfocused window, and wrapped `_tick_second()` with safe error logging.
* **Tests & Verification**
  - Expanded the automated self-test suite to **199 groups** (`#196`–`#199`) covering `_SmoothFrameClock` shutdown safety, external-process isolation, continuous handoff timing, and visible EcoQoS lifting.

---

### What's New in v8.2.1

* **Fixed Stuck `00:00:00` Timer & Live Playtime Tracking While Gaming**
  - **Precise Live Timer & `showEvent` Sync (`gamesbai/main_window.py`):** Added `MainWindow.showEvent()` to immediately resume `_play_timer` and refresh the Now Playing bar whenever the window becomes visible, switched `_play_timer` to `PreciseTimer` while visible (preventing Windows 11 EcoQoS from coalescing 1s ticks), and switched elapsed session tracking to monotonic `time.monotonic()` (`start_mono`).
  - **Live 60-Second Playtime Checkpointing (`gamesbai/main_window.py`, `gamesbai/core.py`):** Periodically checkpoints active session playtime every 60 seconds (and flushes on exit) with zero double-counting via `log_elapsed_sec`, so checking Play Time, Game Inspector, or tile subtitles mid-session reflects live playtime instead of staying at 0 until exit.
  - **Fixed Premature 0-Second Session Exits in `Win32JobTracker` (`gamesbai/constants.py`, `gamesbai/session_tracker.py`):** Added `conhost.exe`, `openconsole.exe`, `dxdiag.exe`, `backgroundtaskhost.exe`, `cmd.exe`, `powershell.exe`, and `pwsh.exe` to `WRAPPER_HELPER_EXES`, ignored transient `< 3s` child processes when the main game/wrapper is still running, and prevented `JOB_OBJECT_MSG_ACTIVE_PROCESS_ZERO` on short bootstrappers (`< 12s`) from skipping the detached child-handoff scan.
* **Tests & Verification**
  - Expanded the automated self-test suite to **195 groups** (`#193`–`#195`) verifying checkpoint accounting, `showEvent` / `PreciseTimer` live timer sync, monotonic elapsed tracking, and `conhost.exe` / transient-child guards.

---

### What's New in v8.2.0

* **Deep Widget, Paint & Memory Optimizations**
  - **Lazy Inline Rename Inputs & Shared Font Caches (`InlineTitleWidget`):** Deferred `QLineEdit` creation until the user actually double-clicks to rename a game (cutting per-tile/row widget count and RAM across active and pooled tiles), shared `QFont` and `QFontMetrics` caches across all titles, and skipped redundant `setText()` calls when elided text is unchanged.
  - **Zero-Allocation Custom Painting (`GameListRow`, `RippleButton`, `ToastOverlay`, `AnimatedParticleCanvas`):** Hoisted shared `QPen`/`QColor` objects and cached size-keyed `QPainterPath` clips in `GameListRow` and `RippleButton`, pre-cached toast widths/`QColor`s and throttled settled toast draining-bar repaints to ~20 FPS, and enabled `WA_OpaquePaintEvent` on `AnimatedParticleCanvas` when Windows glass translucency is off to eliminate redundant background erase passes.
  - **Fast Cached Banner Artwork in Game Inspector (`GameInspectorDrawer`):** Switched banner art loading from full-resolution `load_best_pixmap()` to decode-time scaled `get_cached_cover_pixmap(318, 146)` with signature caching so toggling inspector switches never re-decodes artwork.
  - **Win32 `K32EmptyWorkingSet` RAM Trimming (`gamesbai/win32_api.py`):** Prototyped `K32EmptyWorkingSet` in `kernel32_sys` and preferred it inside `trim_windows_working_set()` with automatic fallback to `SetProcessWorkingSetSize(-1, -1)`.
* **UI Glitch Fixes & Zero-Churn Event Loop**
  - **Fixed Stale Tile Hover/Ripple After Tray Restore (`FullCoverTile.hideEvent`):** Reset `_hovered`, `_hover_t`, `_pressed`, `_press_t`, `_glint_t`, `_ripple_t`, and `_launch_pulse_t` when a tile hides so tiles never wake up stuck lifted or mid-ripple.
  - **Eliminated Ambient Glow Flicker Across Adjacent Tiles (`MainWindow._on_tile_hovered`):** Added a 35 ms `_hover_leave_timer` debounce (cancelled immediately on entering another tile) so sweeping across tiles transitions glow colors smoothly without flashing back to default.
  - **Zero-Churn Window, Tray, EventFilter & Clock (`gamesbai/main_window.py`):** Diffed `(x, y, w, h, maximized)` in `_save_window_state()` to stop unnecessary disk saves on tray minimize, cached `_shell_rounding_sig` in `_update_shell_rounding()` to skip redundant QSS repolishes, removed eager startup disk stats from `_setup_tray()` (populated on demand via `aboutToShow`), hoisted `_EDGE_EVENT_TYPES` and cached `_cap_btns` in global `eventFilter()`, and guarded unchanged footer clock/RAM updates.
* **Tests & Verification**
  - Expanded the automated self-test suite to **192 groups** (`#187`–`#192`) covering every new optimization and fix.

---

### What's New in v8.1.0

* **Startup Speed & Memory Architecture Optimizations**
  - **Lazy TLS & HTTP Stack (`gamesbai/artwork.py`, `gamesbai/updater.py`):** Deferred `http.client`, `ssl`, `urllib.request`, and `ssl.create_default_context()` until the first actual network request so cold boot no longer imports the `email.*` / OpenSSL stack or loads the Windows Root Certificate Store at startup.
  - **Post-Boot CPython GC Freeze & Threshold Tuning (`gamesbai/main_window.py`):** Freezes permanent startup objects out of cyclic GC traversals (`gc.freeze()`) and raises the gen0 threshold (`30000, 15, 15`) right after `MainWindow` initializes, eliminating cyclic-GC micro-stutters during 60 FPS scrolling and animations while preserving explicit `gc.collect()` on tray minimize.
  - **Deeper Tray RAM Trimming (`gamesbai/ui_widgets.py`, `gamesbai/main_window.py`):** Added `trim_recycle_pool()` on `VirtualizedTileGrid` and `VirtualizedListView` to release idle off-screen pooled widgets when minimized to tray, and trimmed `_TILE_ICON_CACHE` down to the 32 most-recently-used entries inside `_purge_memory_caches()`.
* **UI Bugs Fixed & Zero-Repolish Diffing**
  - **Fixed Store Pill Rail Spring Animation Cut-Off & Keystroke Repolishes (`gamesbai/main_window.py`):** Cached per-pill `(active, accent)` style and `(tip, count)` tooltip state inside `_update_store_pills()`, eliminating 10 redundant Qt stylesheet repolishes on every search keystroke and preventing `render_games()` from snapping/killing an active store-pill rail spring slide.
  - **Fixed Playing-Tile Final-Frame Border Settling (`gamesbai/ui_widgets.py`):** Updated `FullCoverTile._step_hover()` to track `visual_changed` across all animation channels so the final settling frame of a hover-out or press-release on a `● PLAYING` tile always performs a full repaint while subsequent idle ticks repaint only the top 38 px pill strip.
  - **Zero-Repolish Sidebar, Tiles & List Rows (`gamesbai/ui_widgets.py`, `gamesbai/main_window.py`):** Added state-signature diffing to `NavRow.set_state()` / `set_count()`, `FullCoverTile.refresh_state()` meta labels, and `MainWindow._apply_list_row_state()` (with hoisted `_LIST_BADGE_STYLES`), plus zero-churn updates in `_update_now_playing_bar()`.
  - **True LRU SVG Caches & Shared Tile Paint Objects (`gamesbai/ui_widgets.py`):** Replaced full `.clear()` thrashing in `_SVG_PIXMAP_CACHE` and `_SVG_ICON_CACHE` with true LRU eviction (cap 160), and reused shared static `QPen`, `QColor`, and source-pill metadata objects across `FullCoverTile` paints.
  - **Lazy Steam Path & Pre-Compiled Steam VDF/ACF Regexes (`gamesbai/main_window.py`, `gamesbai/core.py`):** Deferred `get_steam_path()` inside `_queue_missing_covers()` until a Steam game actually lacks a cover, guarded unchanged scrollbar restoration in `render_games()`, and pre-compiled Steam `libraryfolders.vdf` / `.acf` regexes.
* **Tests & Verification**
  - Expanded the automated self-test suite to **186 groups** (`#181`–`#186`) validating lazy TLS/HTTP loading, GC freeze tuning, store-pill diffing & rail preservation, zero-repolish widget caching, playing-tile settling, true-LRU SVG caches, tray pool trimming, and pre-compiled Steam regexes.

---

### What's New in v8.0.1

* **Reliability, Store Importer & Updater Audit Fixes**
  - **Transient Lock Retry on Atomic JSON Saves (`gamesbai/storage.py`):** Added a 3-attempt retry with 25 ms backoff around `os.replace(tmp, target)` in `_atomic_write_json_file()` so brief Windows Defender or file-indexer locks never fail a save.
  - **Store Importer Auto-Unhide & UTF-8 Xbox AppX Lookup (`gamesbai/importers.py`, `gamesbai/dialogs.py`):** Added UTF-8 PowerShell output encoding to `_get_windows_appx_family_map()`, passed `gacha_profile` into `scan_all_storefront_games()`, and upgraded `show_store_import_dialog()` to surface hidden duplicates for 1-click unhide (matching `Scan desktop`).
  - **Thread-Safe Updater ETag Cache & Consistent Schema (`gamesbai/updater.py`):** Guarded `_GH_API_ETAG_CACHE` with `_GH_API_ETAG_LOCK`, ensured 404/no-release responses always include `"checksums_url": ""`, and replaced hardcoded purple inline-code styling in `format_release_notes_html()` with neutral light text (`#f1f5f9`).
  - **Pre-Compiled Artwork Regexes (`gamesbai/artwork.py`):** Pre-compiled title normalization and SteamGridDB cleanup regexes (`_RE_ART_TM`, `_RE_ART_NON_ALNUM`, `_RE_ART_MULTI_SPACE`, `_RE_SGDB_CLEAN`).
* **Polished README & Preview Showcase**
  - Added a high-resolution framed UI preview (`docs/preview.png`) to the top of `README.md` alongside a cleaner, scannable feature showcase and updated quick-start guide.
* **Tests & Verification**
  - Expanded the automated self-test suite to **180 groups** (`#179`–`#180`) covering atomic-save lock retries, updater ETag locking/schema, Xbox AppX UTF-8 safety, Store Importer hidden-duplicate restoration, pre-compiled artwork regexes, and `docs/preview.png` integrity.

---

### What's New in v8.0.0

* **Deep Codebase Audit, Hot-Path Optimizations & Locale Hardening**
  - **Zero-Regex Path Normalization (`norm_path_key`):** Replaced `re.match()` with a direct drive-prefix character check on Windows paths and pre-compiled hot-path regexes (`_RE_TM_MARKS`, `_RE_NON_ALNUM`, `_RE_MULTI_SPACE`, `_RE_LIST_SPLIT`) in `gamesbai/core.py`.
  - **Localized Windows Subprocess Safety (`gamesbai/win32_api.py`):** Switched `resolve_windows_lnk()`, `detect_windows_gpus()`, `is_process_running_by_name()`, `list_windows_power_plans()`, `get_active_power_plan()`, and `ensure_ultimate_power_plan()` to UTF-8 decoding with `errors="ignore"` (and PowerShell UTF-8 output encoding) so non-English Windows locales and special characters never trigger `UnicodeDecodeError`.
  - **Virtualized List View Fast Path (`VirtualizedListView`):** Added `_last_sync_sig` unchanged-slice short-circuiting (matching `VirtualizedTileGrid`) and clean empty-state signature resets so List View scrolling skips redundant release/rebind loops.
* **Polished In-App Descriptions & Flagship README**
  - **Updated Tooltips & Dialog Copy:** Refreshed the sidebar `Add game` and `Import stores` tooltips, Desktop Auto-Detector header, Feature Guide (added Visual Cover Picker, Save Backups & Library ZIP card), and About dialog description to accurately reflect all v8.0.0 capabilities.
  - **Overhauled `README.md`:** Rewrote Key Features to match the current full-bleed cover grid, 8-storefront importers, Gacha + VALORANT launcher auto-detectors, Visual Cover Picker, Save/Library Backups, and EcoQoS Gaming Mode; updated the complete Keyboard Shortcuts table; added a Project Architecture table; and organized prior versions into a collapsible history block.
* **Tests & Verification**
  - Expanded the automated self-test suite to **178 groups** (`#175`–`#178`) with all 174 prior groups intact.

---

### What's New in v7.9.6

* **Tile Grid & Animation Pipeline Optimizations**
  - **Quarter-Res Persistent Ambient Backdrop (`AnimatedParticleCanvas`):** Reduced ambient glow rasterization to `w // 4` x `h // 4` (4x lower CPU cost), reused the existing `QPixmap` buffer instead of reallocating every frame, and throttled glow transition repaints to ~30 FPS.
  - **Non-Blocking Hover Dominant Color Extraction:** Precomputed dominant cover colors on the background `_decode_cover_qimage()` worker using fast `Format_RGB888` byte sampling (`constBits()`) and switched hover lookups to non-blocking `get_cover_dominant_hex_cached()` (zero synchronous disk reads).
  - **Scroll-Frame Disk Fast-Path Budget (`_AsyncThumbBridge`):** Capped synchronous `QPixmap.fromImageReader()` disk cache reads to 2 per 16 ms frame window so fast scrolling routes overflow hits to the priority LIFO worker pool without UI hitches.
  - **Motion-Aware Animated Cover Pausing:** Paused `QMovie` animated covers during active momentum scroll glide and live tile zoom, resuming smoothly ~120 ms after motion settles.
  - **Zero-Redundancy Grid & Pill Painting:** Added O(1) `_anim_tiles` tracking and unchanged-slice short-circuiting to `VirtualizedTileGrid`, precomputed pill widths once in `FullCoverTile._rebuild_paint_cache()`, throttled the `● PLAYING` pill pulse to ~16 FPS with a 38 px dirty-rect update, removed redundant `sync_viewport()` calls from `MainWindow.resizeEvent()`, and promoted `_step_tile_zoom` to a bound method.
* **Tests & Verification**
  - Expanded the automated self-test suite to **174 groups** (`#173`–`#174`) covering all tile grid and animation pipeline optimizations.

---

### What's New in v7.9.5

* **Codebase Audit Bug Fixes & Stability Hardening**
  - **Fixed Async Cover/Icon Decode Stall After Tray Minimize (`_AsyncThumbBridge`):** Wrapped `_drain_loop()` in a generation-checked `try/finally` block and reset `_active_workers` with a `_pool_gen` bump in `shutdown()`, preventing cancelled worker futures or decode exceptions from permanently exhausting the 3-worker pool.
  - **Preserved `launch_uri`, `riot_product`, and `gacha_profile` Across Merged Variants:** Updated `_game_to_variant_dict()`, `_variant_sig()`, `switch_game_variant()`, `unmerge_game_variants()`, and `find_duplicate_game()` so merging, switching, or splitting Epic/Xbox/Ubisoft/EA/Battle.net URI games, Riot titles, or gacha games never drops their launch metadata or breaks duplicate checks.
  - **Shutdown & Handle Safety:** Added `not self._quitting` guards to `rescue_frozen_games()` signal emits, closed `Win32JobTracker` immediately if a session ends before attachment, passed `gacha_profile` into `sync_installed_store_games()`, and preserved `_search_key` during desktop scan imports.
* **Tests & Verification**
  - Expanded the automated self-test suite to **172 groups** (`#171`–`#172`) verifying variant metadata preservation/deduplication, `_AsyncThumbBridge` worker-pool generation safety, rescue quitting guards, and job-tracker cleanup.

---

### What's New in v7.9.4

* **Hidden-Game Duplicate Auto-Unhide & Always-Visible Store Icons**
  - **Auto-Unhide on Drag-Drop, Add Game & Scan Desktop (`find_duplicate_game`):** Dragging a shortcut (such as `VALORANT.lnk`) onto the launcher, adding it via **Add game**, or running **Scan desktop** now automatically detects when the game is already in your **Hidden** list and restores it to **All games** instead of silently skipping it as a duplicate.
  - **Restored All Store Launcher Filter Icons:** Kept all storefront filter pills (All, Steam, Epic, GOG, Riot, Xbox, Ubisoft, EA, Battle.net, Local) always visible in the top bar with live `(count)` tooltips.
* **Tests & Verification**
  - Expanded the automated self-test suite to **170 groups** (`#170`) covering `find_duplicate_game()` hidden-record restoration and always-visible store launcher pills.

---

### What's New in v7.9.3

* **Desktop `.lnk` Resolver & Public Desktop VALORANT Fix**
  - **Automatic `WScript.Shell` Fallback on Invalid Binary Targets:** `resolve_windows_lnk_batch()` now falls back to `WScript.Shell` on Windows whenever the binary MS-SHLLINK parser returns a target path that does not exist on disk (e.g., stale `LinkInfo` or IDList-only shortcuts), ensuring `C:\Users\Public\Desktop\VALORANT.lnk` always resolves cleanly.
  - **Safe `CommonPathSuffix` Joining & UTF-8 Fallback Output:** Fixed `parse_windows_lnk_binary()` to insert a backslash separator between `LocalBasePath` and `CommonPathSuffix` when needed, forced UTF-8 output in the PowerShell fallback so non-ASCII desktop shortcut names never break JSON parsing, and logged any unexpected desktop scan errors to `launcher.log`.
* **Tests & Verification**
  - Expanded the automated self-test suite to **169 groups** (`#169`) verifying `CommonPathSuffix` joining, non-existent binary target fallback, UTF-8 PowerShell fallback encoding, and desktop scan error logging.

---

### What's New in v7.9.2

* **VALORANT Desktop Auto-Detection Fix**
  - **Riot Shortcut Fallback & Name Recognition (`detect_riot_product_from_name`):** Fixed Desktop Auto-Scan missing `VALORANT` shortcuts when the `.lnk` omits `--launch-product=valorant`, uses quoted/space-separated flags, targets `RiotClientUx.exe`, or uses a `riotclient://` URL. `apply_riot_shortcut_metadata()` and `configure_valorant_record()` now restore full Riot Client launch arguments and `VALORANT-Win64-Shipping.exe` tracking automatically.
  - **`.lnk` Arguments Fallback & Result Preservation (`resolve_windows_lnk_batch`):** Fixed a bug where binary `.lnk` parsing skipped the `WScript.Shell` fallback if `TargetPath` was found but `Arguments` were empty on a shortcut with `HasArguments` or targeting Riot Client, and fixed an early `return {}` that could drop already-parsed desktop shortcuts if the fallback returned empty.
  - **Desktop Scan Gacha Deduplication:** Passed `gacha_profile` into `is_duplicate_game()` inside the manual **Scan desktop** dialog.
* **Tests & Verification**
  - Expanded the automated self-test suite to **168 groups** (`#167`–`#168`) covering no-arg VALORANT shortcuts, `RiotClientUx.exe`, quoted/space args, `riotclient://` URLs, and `resolve_windows_lnk_batch()` safety checks.

---

### What's New in v7.9.1

* **Gacha Launcher Detector Bug Fixes & Hardening**
  - **Desktop Auto-Scan Detection & Dismiss Keys:** Added `detect_gacha_profile()` recognition to `classify_desktop_entry_as_game()` and `gacha:{profile}` keys to `make_desktop_game_key()`, plus passed `gacha_profile` inside `scan_desktop_for_games()` so Desktop Scan reliably finds Silver Palace, Wuthering Waves, Arknights: Endfield, and multiple HoYoPlay shortcuts without collapsing or cross-dismissing them.
  - **Runtime Launch Auto-Redirect for Existing Library Entries:** Added gacha profile auto-redirect fallback to `build_launch_plan()` and legacy-entry matching to `is_duplicate_game()`, so games added before v7.9.0 automatically launch via their official launcher, track `watch_exe`, and avoid duplicates when re-scanned.
  - **True Shipping GPU Target Over Stub Wrappers:** Fixed `find_gacha_shipping_exe()` so adding stub wrappers like `Wuthering Waves.exe` or `SilverPalaceClient.exe` still resolves `Client-Win64-Shipping.exe` / `SilverPalaceClient-Win64-Shipping.exe` for Windows High-Perf GPU and Auto HDR rules.
  - **Safe Generic Launcher Parent Guard:** Prevented `find_gacha_launcher_exe()` from picking up an unrelated game's generic `launcher.exe` in a shared parent directory (e.g., `D:\Games\launcher.exe`) while still supporting versioned subfolders and unique launcher binaries.
  - **Clean Profile Paths:** Removed duplicate path entries in `GACHA_LAUNCHER_PROFILES["arknights_endfield"]` and expanded `GAME_PATH_HINTS` with Silver Palace, GRYPHLINK, and HoYoPlay folders.
* **Tests & Verification**
  - Expanded the automated self-test suite to **166 groups** (`#164`–`#166`) verifying Desktop Scan gacha classification/deduplication, stub-to-shipping GPU resolution, unrelated parent `launcher.exe` isolation, and runtime `build_launch_plan()` redirect.

---

### What's New in v7.9.0

* **Gacha Game Launcher Auto-Detector (Riot/VALORANT-Style Integration)**
  - **Automatic Official Launcher Linking (`configure_gacha_launcher_record`):** Adding either the game/shipping `.exe` or the launcher shortcut for **Silver Palace** (`SilverPalaceClient-Win64-Shipping.exe` -> `SilverPalaceLauncherGlobal.exe`, including versioned subfolders like `1.2.x.x`), **Wuthering Waves** (`Client-Win64-Shipping.exe` -> `launcher.exe` / `launcher_main.exe`), **Arknights: Endfield** (`Endfield.exe` -> `Gryphlink.exe`), **Genshin Impact**, **Honkai: Star Rail**, or **Zenless Zone Zero** (`HoYoPlay/launcher.exe`) automatically links the official launcher while preserving the game's real icon, clean display name, install folder, and accurate `watch_exe` playtime tracking.
  - **True Rendering GPU Target (`resolve_graphics_target_exe`):** Windows High-Performance GPU, Auto HDR, and Windowed Game Optimizations automatically target the real rendering binary (`SilverPalaceClient-Win64-Shipping.exe`, `Client-Win64-Shipping.exe`, `Endfield.exe`, etc.) instead of the launcher wrapper.
  - **IPC Handoff-Safe Session Tracking & Smart Deduplication:** Added gacha launcher keep-alive process lists to `SessionTrackerMixin._build_wrapper_alive_exes()`, allowed distinct games sharing a multi-game launcher like HoYoPlay (`launcher.exe`) to coexist cleanly via `gacha_profile`, and guarded generic filenames (`Client-Win64-Shipping.exe`, `launcher.exe`) with path/name keyword checks for zero false positives.
* **Tests & Verification**
  - Expanded the automated self-test suite to **163 groups** (`#161`–`#163`) covering Silver Palace versioned launcher discovery, Wuthering Waves, Arknights: Endfield, HoYoPlay shared-launcher deduplication, GPU target resolution, wrapper-alive tracking, and zero false positives on unrelated Unreal Engine games.

---

### What's New in v7.8.0

* **Process Safety, Handle-Leak Fixes & Event-Driven Cleanup**
  - **Shutdown & Quitting Guards (`_run_local_game`):** Added `not self._quitting` guards on all `game_finished.emit()` exits inside `_run_local_game()` so closing GamesBai while a local game is tracked never fires late Qt signals.
  - **Zero Handle Leaks on Failed Launches:** Failed Steam and URI launch paths in `launch_game()` now call `_cleanup_session_handles(gid)` before popping the session entry, preventing leaked Win32 `stop_event` handles.
  - **Thread-Safe `_SharedSessionMonitor.shutdown()`:** Signals the wake event and briefly joins the hub thread before closing Win32 handles so `WaitForMultipleObjects` never races with handle teardown.
  - **Event-Driven Wrapper Timeout Wait:** Replaced the 0.35s polling loop after a `use_watch` timeout in `_run_local_game()` with `wait_for_pid_exit_or_event()` on Windows.
* **O(1) Library Lookups, Rename & Backup Fixes**
  - **O(1) Game Index Everywhere:** Replaced remaining linear `self.data["games"]` scans across `MainWindow`, `DialogsMixin`, and `GameInspectorDrawer` (`_get_game()`) with O(1) `_get_game_by_id()` lookups.
  - **Clean Inline Rename (`rename_game`):** Now ignores blank or unchanged names, syncs List View thumbnail initials in place, and re-sorts automatically when an alphabetical sort mode is active.
  - **Complete Backup Restore Cache Reset:** `restore_library_backup_dialog()` now rebuilds `_games_by_id` and clears the memoized animated-image header cache alongside icon/cover/color caches.
  - **Bounded Cover Picker Worker Pool:** Replaced per-thumbnail daemon thread bursts in `show_cover_picker_dialog()` with a bounded 4-worker `ThreadPoolExecutor` that cancels pending futures immediately on dialog close or re-search.
* **UI Theme Cohesion, Docs & CI Modernization**
  - **Zero Hardcoded Purple Leaks:** Synced the sidebar brand title hover color, initial search/batch bar styles, and secondary action buttons in Settings, Playtime, Diagnose, and About to the active theme palette.
  - **Updated Feature Guide Hotkeys:** Documented `/`, `Ctrl+K`, `Home`/`End`/`PageUp`/`PageDown`, `I`/`Space`, `F`, and `Esc` inside the in-app Feature Guide.
  - **GitHub Actions v7 + Pip Caching:** Upgraded `.github/workflows/release.yml` to `actions/checkout@v7` and `actions/setup-python@v7` with `cache: 'pip'` for faster, modern Node 24 Windows release builds.
* **Tests & Verification**
  - Expanded the automated self-test suite to **160 groups** (`#156`–`#160`), added rename validation checks to `--gui-smoke-test`, and eliminated broken-pipe stderr noise in test `#122` without weakening any test.

---

### What's New in v7.7.0

* **Persistent Virtualization & Rendering Pipeline**
  - **Persistent Virtual Grid & List Across Filter/Search/Sort:** `MainWindow.render_games()` now preserves and reuses the active `VirtualizedTileGrid` and `VirtualizedListView` (plus their widget pools) across search keystrokes, store filter pills, sidebar filters, and sort changes instead of destroying and rebuilding widgets.
  - **Priority LIFO Cover Decode Stack:** Upgraded `_AsyncThumbBridge` to a 3-worker LIFO priority stack with a 192-entry LRU pixmap cache so visible tiles always decode ahead of fast-scrolled off-screen items.
  - **Zero-QSS-Repolish List Rows & Smart Thumb Rebinding:** Converted `GameListRow` from per-state `setStyleSheet()` repolishes to native `QPainter` card rendering (matching `FullCoverTile`), updated `RoundedThumb.rebind()` to skip redundant brush/pixmap work when unchanged, and enabled in-place `update_tile_in_place()` for List View rows as well as Grid tiles.
  - **Hover Animated-Cover Rebalancing & Memoized Header Detection:** Added `VirtualizedTileGrid.rebalance_anim_budget()` on tile hover so hovering a 9th animated cover plays immediately within the 8-tile cap, and memoized `is_animated_image_file()` by `(path, mtime_ns, size)` to eliminate repeated disk reads during scrolling.
  - **Precision Touchpad & External Scroll Sync:** Enhanced `MomentumScrollArea` with native `pixelDelta()` handling, no-overflow passthrough, and automatic glide cancellation on keyboard or scrollbar jumps.
* **UI Polish, Theme Cohesion & Power-User Navigation**
  - **Full Theme Accent Synchronization:** Synced Search box focus borders, tile density slider sub-page/handle fill, Multi-Select Batch Bar chrome, and recycled `InlineTitleWidget` accents/fonts to the active theme palette across all themes.
  - **Dynamic Store Filter Pills with Live Counts:** Empty store pills now auto-hide to declutter the header bar while keeping `All` and populated storefronts visible with live `(count)` tooltips.
  - **Multi-Token Search & Richer Keyboard Navigation:** Added multi-token matching in `filter_and_sort_games()` (e.g., `"spider miles"` matches `"Spider-Man: Miles Morales"`), reused `_search_key` in name-sorted modes, and added `Ctrl+K` (search), `Home` / `End` / `PageUp` / `PageDown` (grid/list jump), `I` / `Space` (open Game Inspector), and `F` (toggle Favorite).
* **Storage & Networking Optimizations**
  - **Single-Pass AsyncDataSaver:** Eliminated double JSON parse/dump overhead by writing pre-serialized library and telemetry JSON directly under `_DATA_LOCK`.
  - **True LRU Keep-Alive Pool:** Upgraded `_HttpKeepAlivePool` to oldest-entry LRU eviction with clean socket closure on drop and cap trim.
* **Tests & Verification**
  - Expanded the automated self-test suite to **155 groups** (`#151`–`#155`) and added persistent-grid, dynamic-pill, and List-View in-place checks to `--gui-smoke-test`.

---

### What's New in v7.6.0

* **Process & Launch Engine**
  - **Event-Driven Exit Detection (`WaitForMultipleObjects`):** Active game watchers now open process handles with `SYNCHRONIZE` and block on `WaitForMultipleObjects([hProcess, hStopEvent])` for zero polling CPU during gameplay and sub-millisecond stop/exit response.
  - **Win32 Job Objects + IOCP (`Win32JobTracker`):** Local launcher-wrapped games now attach to a Win32 Job Object + I/O Completion Port (`JOB_OBJECT_MSG_NEW_PROCESS` / `JOB_OBJECT_MSG_ACTIVE_PROCESS_ZERO`) for kernel-driven child-process discovery and clean full process-tree termination on Frozen-Game Rescue.
  - **Shared Session-Monitor Hub (`_SharedSessionMonitor`):** Added a single persistent Win32 wait hub capable of monitoring multiple active game handles concurrently.
  - **Per-Game Working Directory & Environment Variables:** Added Working Directory override (with folder picker) and semicolon-separated `KEY=VALUE` Environment Variables in Game Inspector, merged case-insensitively into the sanitized `build_clean_game_env()` environment.
* **Rendering, Graphics & Virtualized UI Engine**
  - **Widget Recycling Pools:** Both `VirtualizedTileGrid` (`FullCoverTile.rebind_game()`) and `VirtualizedListView` (`GameListRow` + `RoundedThumb.rebind()`) now recycle off-screen widgets instead of destroying and recreating Qt widgets on fast scroll.
  - **DPI-Aware Pre-Baked Cover Thumbnails:** Static covers are decoded at `round(tw * dpr) x round(th * dpr)` with rounded corners and the bottom contrast gradient composited once into premultiplied ARGB32 cache images, eliminating software `QPainterPath` clipping and gradient repaints on idle cards.
  - **Direct `QPixmap.fromImageReader()` Fast Path:** Disk thumbnail cache hits now load directly into `QPixmap` without an intermediate `QImage` copy or worker-thread hop.
  - **Async `.exe` Icon Extraction & Animated-Cover Budget:** Moved fallback `.exe` icon decoding onto the background `_AsyncThumbBridge` worker pool, cached `QMovie` source dimensions, and capped concurrent playing animated covers to the 8 tiles closest to viewport center (hovered tiles prioritized).
* **Networking, Storage & Indexing Engine**
  - **Persistent HTTP/HTTPS Keep-Alive Pool:** SteamGridDB API calls, Steam Store cover searches, and image downloads now reuse thread-local TLS/TCP keep-alive connections via `_HttpKeepAlivePool` (`close_http_pool()` on tray trim and exit).
  - **Split Hot Telemetry (`telemetry.json`):** Separated `play_history` and `session_log` from `library.json` so routine UI/settings saves skip serializing telemetry unless `dirty_telemetry=True`.
  - **O(1) Library Indexing:** Added pre-indexed lowercase `_search_key` per game and an O(1) `_games_by_id` lookup map on `MainWindow`.
* **Windows System, Storefront Sync & Diagnostics**
  - **Zero-PowerShell Native `.lnk` & GPU Detection:** Added a pure-Python binary MS-SHLLINK `.lnk` parser (`parse_windows_lnk_binary`) and direct Windows Display Class Registry GPU reader (`_detect_windows_gpus_registry`) with PowerShell kept only as fallback.
  - **Live Manifest Watcher & Parallel Store Scans:** Added `QFileSystemWatcher` monitoring on Steam `steamapps` and Epic `Manifests` folders plus startup manifest fingerprinting (`auto_sync_stores` toggle + Sync Now in Settings), parallelized multi-store scanning via `ThreadPoolExecutor`, and added a dynamic **Recent games** quick-launch submenu to the system tray.
  - **Rotating Crash & Diagnostics Log:** Added a 256 KB rotating `launcher.log` ring buffer wired to `sys.excepthook` and `threading.excepthook`, with a 30-line log viewer and Open Log File button inside Diagnose.
* **Tests & Verification**
  - Expanded the automated self-test suite to **150 groups** (`#144`–`#150`) covering every new engine, storage, networking, parser, and UI upgrade.

---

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

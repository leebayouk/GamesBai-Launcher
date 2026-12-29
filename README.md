<div align="center">

# 🎮 GamesBai Launcher

**An ultra-light, zero-idle-CPU Windows desktop game launcher built for speed, clarity, and total control.**

[![Version](https://img.shields.io/badge/version-v7.9.6-a855f7?style=for-the-badge)](../../releases/latest)
[![Platform](https://img.shields.io/badge/Windows-10%20%2F%2011-0078d4?style=for-the-badge&logo=windows)](../../releases/latest)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776ab?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![PySide6](https://img.shields.io/badge/UI-PySide6%20Qt6-41cd52?style=for-the-badge&logo=qt&logoColor=white)](https://doc.qt.io/qtforpython-6/)
[![Idle CPU](https://img.shields.io/badge/Idle%20CPU-0%25-10b981?style=for-the-badge)](#why-gamesbai-launcher)
[![Tests](https://img.shields.io/badge/Self--Tests-174%20Groups%20Passing-22c55e?style=for-the-badge)](#run-from-source)
[![License](https://img.shields.io/badge/License-MIT-f59e0b?style=for-the-badge)](LICENSE)

[⬇ Download Installer](../../releases/latest) • [✨ Features](#-key-features) • [🆕 What's New](#-whats-new-in-v796) • [⌨️ Hotkeys](#-keyboard-shortcuts--global-hotkeys) • [🧑‍💻 About & Credits](#-about--credits)

</div>

---

## ⚡ Why GamesBai Launcher?

Most desktop game launchers eat hundreds of megabytes of RAM, run hidden Chromium renderers, and keep background timers awake while you play. **GamesBai Launcher** is engineered from the ground up with Qt's native lightweight rasterizer and a single on-demand 60+ FPS frame clock:

* **0% Idle CPU:** Zero background animation loops and zero wakeups when minimized to the system tray.
* **Automatic RAM Trimming:** Purges pixmap caches and trims the Windows working set the moment you minimize to tray or launch a game.
* **True Native Windows DLL Isolation:** Temporarily clears PyInstaller's `SetDllDirectoryW(_internal)` and strips `_PYI*` / Python / Qt variables around every child process spawn so modded games (like **Geometry Dash + Geode**) always load native Windows `System32` MSVC/DirectX runtimes cleanly.
* **Pure Local Ownership:** No accounts, no telemetry, no cloud lock-in — your entire library lives safely in atomic local JSON (`%APPDATA%\GamesBaiLauncher\library.json` with automatic `.bak` recovery and one-time Registry migration).

---

## 🆕 What's New in v7.9.6

| Feature / Fix | What It Does |
| :--- | :--- |
| ⚡ **Tile Grid & Animation Pipeline Optimizations (v7.9.6)** | Cut ambient glow CPU cost 4x with a persistent quarter-res `QPixmap` buffer and ~30 FPS throttle, moved dominant cover color extraction to fast `Format_RGB888` background sampling with non-blocking hover, capped sync disk thumbnail reads to 2 per 16 ms scroll frame, paused animated `QMovie` covers during active scroll/zoom with 120 ms auto-resume, added O(1) animated-tile budget skips and unchanged-slice short-circuiting to `VirtualizedTileGrid`, precomputed pill widths outside `paintEvent()`, throttled `● PLAYING` repaints to a 38 px dirty rect, removed duplicate resize layout passes, and promoted `_step_tile_zoom` to a bound method (**174 automated test groups**). |
| 🛡️ **Full Audit Fixes: Async Decode Pool, Variant Metadata & Shutdown Guards (v7.9.5)** | Fixed `_AsyncThumbBridge` worker-count leaks on tray minimize/restore via generation-checked `try/finally` accounting, preserved `launch_uri` / `riot_product` / `gacha_profile` across merge/switch/unmerge and variant duplicate checks, added `not self._quitting` guards to `rescue_frozen_games()`, closed orphaned `Win32JobTracker` handles on race exit, and propagated `gacha_profile` / `_search_key` consistently (**172 automated test groups**). |
| 🔓 **Hidden-Game Auto-Unhide & Restored Store Launcher Icons (v7.9.4)** | Added `find_duplicate_game()` so dragging, adding, or Desktop-scanning a game that is already in **Hidden** restores it to **All games** instead of silently skipping it as a duplicate, and restored all 10 storefront filter icons in the library header bar with live count tooltips (**170 automated test groups**). |
| 🔧 **Desktop `.lnk` Resolver & Public Desktop VALORANT Fix (v7.9.3)** | Fixed `resolve_windows_lnk_batch()` to fall back to `WScript.Shell` whenever a binary-parsed `.lnk` target does not exist on disk, fixed `CommonPathSuffix` backslash joining in `parse_windows_lnk_binary()`, forced UTF-8 output on the PowerShell fallback so non-ASCII shortcut names never break the batch, and logged desktop scan exceptions to `launcher.log` (**169 automated test groups**). |
| 🎯 **VALORANT Desktop Auto-Detect Fix (v7.9.2)** | Fixed Desktop Auto-Scan missing `VALORANT` shortcuts when `.lnk` arguments are empty, quoted, space-separated, or target `RiotClientUx.exe`, added `WScript.Shell` fallback when `HasArguments` is set or Riot Client args are missing, preserved already-parsed `.lnk` results on empty fallback, and passed `gacha_profile` into the manual Desktop Scan deduplication check (**168 automated test groups**). |
| 🔧 **Gacha Detector Hardening & Desktop Scan Fixes (v7.9.1)** | Fixed Desktop Auto-Scan detection, `gacha:{profile}` dismiss keys, and multi-HoYoPlay deduplication for Silver Palace, Wuthering Waves, Arknights: Endfield, and HoYoPlay shortcuts; added runtime `build_launch_plan()` launcher redirect & legacy deduplication for pre-existing library entries; fixed `find_gacha_shipping_exe()` to target the real shipping renderer even when stub `.exe` wrappers are added; and guarded `find_gacha_launcher_exe()` against picking up unrelated generic `launcher.exe` files in shared parent folders (**166 automated test groups**). |
| 🎯 **Gacha Game Launcher Auto-Detector (v7.9.0)** | Added Riot/VALORANT-style automatic launcher detection and tracking for **Silver Palace** (`SilverPalaceLauncherGlobal.exe` including versioned subfolders -> `SilverPalaceClient-Win64-Shipping.exe`), **Wuthering Waves** (`launcher.exe` / `launcher_main.exe` -> `Client-Win64-Shipping.exe`), **Arknights: Endfield** (`Gryphlink.exe` -> `Endfield.exe`), and **HoYoPlay** titles (**Genshin Impact**, **Honkai: Star Rail**, **Zenless Zone Zero**), automatically preserving real game icons, targeting the true shipping binary for High-Perf GPU/HDR rules, keeping session watchers alive across launcher IPC handoffs, and deduplicating cleanly even when multiple games share a launcher (**163 automated test groups**). |
| 🛡️ **Handle-Leak & Shutdown Fixes, O(1) Lookups Everywhere, Bounded Cover Pool & CI v7 (v7.8.0)** | Added `not self._quitting` guards and event-driven `wait_for_pid_exit_or_event()` timeout fallback to `_run_local_game()`, fixed Win32 `stop_event` handle leaks on failed Steam/URI launches, made `_SharedSessionMonitor.shutdown()` thread-safe with join-before-close, replaced remaining O(N) single-game scans across `MainWindow`, `DialogsMixin`, and `GameInspectorDrawer` with O(1) `_get_game_by_id()`, fixed `rename_game()` blank validation + List View initials + alphabetical re-sorting, fixed `restore_library_backup_dialog()` cache/index refresh, bounded Cover Picker thumbnail downloads to a cancellable 4-worker pool, eliminated remaining hardcoded purple button colors across dialogs/sidebar, updated Feature Guide shortcuts, and upgraded GitHub Actions to `actions/checkout@v7` + `actions/setup-python@v7` with pip caching (**160 automated test groups**). |
| ⚡ **Persistent Virtualization, Priority Decode Stack, Native List Rows & UI Cohesion (v7.7.0)** | Kept `VirtualizedTileGrid` and `VirtualizedListView` persistent across search/filter/sort with in-place widget pool reuse, upgraded `_AsyncThumbBridge` to a 3-worker LIFO priority stack + 192-entry LRU cache, converted `GameListRow` to native `QPainter` rendering with List-View `update_tile_in_place()`, added hover animated-cover budget rebalancing and memoized `is_animated_image_file()` header detection, upgraded `MomentumScrollArea` for precision touchpads, synced search/slider/batch-bar accents to all themes, added dynamic store filter pills with live counts, added multi-token search + `Ctrl+K` / `Home` / `End` / `PageUp` / `PageDown` / `I` / `Space` / `F` navigation, removed double JSON serialization in `AsyncDataSaver`, and upgraded `_HttpKeepAlivePool` to true LRU eviction (**155 automated test groups**). |
| 🚀 **Full Engine & UI Architecture Overhaul (v7.6.0)** | Upgraded the process engine with event-driven Win32 `WaitForMultipleObjects`, `Win32JobTracker` (Job Object + IOCP child-process discovery & clean tree kill), and `_SharedSessionMonitor`; upgraded rendering with DPI-aware pre-baked rounded/gradient cover thumbnails, direct `QPixmap.fromImageReader()` disk cache fast path, async `.exe` icon extraction, cached `QMovie` dimensions, an 8-tile viewport-center animated-cover concurrency budget, and widget recycling pools in both `VirtualizedTileGrid` and `VirtualizedListView`; upgraded storage/networking with a thread-local HTTP/HTTPS keep-alive connection pool, split `telemetry.json` storage with selective serialization, pre-indexed `_search_key`, and O(1) `_games_by_id` lookup; upgraded Windows reliability with a pure-Python binary MS-SHLLINK `.lnk` parser and direct Registry GPU detection (zero PowerShell startup lag), parallel storefront scanning, live `QFileSystemWatcher` + startup manifest sync, per-game Working Directory & Environment Variables in Game Inspector, Tray **Recent games** quick-launch submenu, and a rotating 256 KB crash/diagnostics log viewer in Diagnose (**150 automated test groups**). |
| ⚡ **Single-Snapshot Watcher, Persistent View Mode, Reset Cover & Qt6 Hardening (v7.5.3)** | Replaced repeated per-candidate Win32 process snapshots during Steam/Riot/VALORANT launches with single-snapshot `find_running_process_from_names()`, added `not self._quitting` guards to session watcher emits, added early `Content-Length` rejection (>250 MB) in the auto-updater, raised Qt6 `QImageReader.setAllocationLimit(256)` for high-res/animated covers, added graceful `QMovie` error fallback to static covers, persisted Grid/List `view_mode` across restarts, added **Reset cover** to the Artwork menu, added `/` quick-search & `Esc` search-clear shortcuts, and eliminated per-second stylesheet rebuilds on the Now Playing dot (**143 automated test groups**). |
| 🧹 **Full Codebase Optimization, UI Glitch Fixes & Build Hardening (v7.5.2)** | Upgraded List View `RoundedThumb` to async cover decoding with cached clip/gradient brushes, eliminated unnecessary sync `.exe` icon extraction when a tile cover is pending async decode, made disk thumbnail cache writes thread-safe per worker thread, flushed `AsyncDataSaver` before disk reloads and library backup/restore, guarded Cover Picker against stale out-of-order searches and fixed static WebP animated mislabeling, cleared keyboard focus rings on `Esc` and mouse click, centralized Win32 `kernel32_sys` ctypes prototypes, expanded env-var save folder paths (`%APPDATA%`), converted `filter_and_sort_games()` to a single pass, and fixed `build_setup.bat` GUI smoke-test exit-code handling (**141 automated test groups**). |
| 🎯 **VALORANT / Riot Client Tracking Fix & Launcher Gaming Optimization (v7.5.1)** | Fixed VALORANT stopping playtime tracking right after Riot Client opens by keeping the watcher alive across Riot Client's IPC early-exit handoff (`RiotClientServices.exe` / `RiotClientUx.exe` / `VALORANT.exe`, 180s launch window + 45s post-wrapper grace), added **Launcher Gaming Eco-Mode** (automatically drops GamesBai Launcher to `BELOW_NORMAL` + Windows EcoQoS efficiency mode, trims working-set RAM, and keeps the display awake via `SetThreadExecutionState` while playing, restoring full speed on exit), and added a **1-Click Optimize for Gaming** preset in Settings (**139 automated test groups**). |
| 🚀 **Async Persistence, Disk Thumbnail Cache, Visual Cover Picker, Save Restore & Virtualized List View (v7.5.0)** | Offloaded `save_data()` to debounced background `AsyncDataSaver` (with synchronous exit flush), replaced App Booster's PowerShell query with native Win32 process snapshots, added persistent disk thumbnail cache + async `QImage` cover decoding, added `VirtualizedListView` for 1,000+ game libraries, pre-cached `FullCoverTile` pills/colors + `p.translate()` hover lift, added **Visual Cover Picker** (SteamGridDB static/animated + Steam Store), **1-click Save Backup Restore** with auto safety snapshots + live backup metadata in Game Inspector, separated keyboard/controller focus ring (`_focused_gid`) from multi-select, and split `core.py` into `storage.py`, `artwork.py`, `updater.py`, and `importers.py` (**137 automated test groups**). |
| ⚡ **Faster Startup, Snappier Responsiveness & Full Audit Fixes (v7.4.3)** | Cut startup splash wait from ~2s to ~0.55s with an optional **Startup splash screen** toggle in Settings, lazy-loaded `selftest.py`, added thread-safe async SFX prewarming, switched active `_SmoothFrameClock` and `StartupSplash` to jitter-free `PreciseTimer` (0% idle CPU), added decode-time `QImageReader` cover scaling, 5s missing-file cache, fast-path `eventFilter`, atomic lock-safe online/SGDB cover writes, normalized `_COVER_DOM_COLOR_CACHE` eviction, and deferred Qt lifecycle guards (**129 automated test groups**). |
| 🌊 **Smoother Fluid Motion Preset (v7.4.2)** | Tuned the **Fluid (Silky)** motion preset for longer wheel-scroll momentum glide (`scroll_drag: 8.2`), softer sidebar/store-pill spring rail transitions (`210 / 20`), and slower ambient glow color shifts (`glow_speed: 4.2`) while keeping 0% idle CPU (**127 automated test groups**). |
| 🎯 **Clean Tile Hover & Unclipped Rounded Borders (v7.4.1)** | Removed the hover play button badge from cover tiles and fixed tile hover micro-lift geometry so the rounded accent border never clips at the top edge (**127 automated test groups**). |
| ✨ **Motion Feel Presets, Adaptive Ambient Glow, Click Ripples & UI Polish (v7.4.0)** | Added 4 selectable **Motion feel** presets (`Snappy`, `Balanced`, `Fluid`, `Reduced Motion`) in Settings, tactile click ripples on buttons/tiles/list rows, adaptive hover ambient glow with subtle aura boost, unclipped hover-lifted rounded tile borders, 1-click **Reset Filters** on empty filtered views, live `● N RUNNING` header pill, and lightweight footer `RAM XX%` indicator (0% idle CPU, **127 automated test groups**). |
| ⚡ **Full Codebase Optimization, Overscan Pause & Animated WebP / File-Lock Fixes (v7.3.3)** | Eliminated 60 FPS zoom disk thrashing, paused off-screen overscan `QMovie` decoders, fixed animated WebP RIFF parsing for >4 KB metadata, added Windows lock-safe atomic artwork writes (`mtime_ns` reload), targeted cache eviction + in-place background cover updates, early `Content-Length` rejection, and `ThemedDialog` drag/signal fixes (**125 automated test groups**). |
| 📦 **50 MB Artwork Download Limit (v7.3.2)** | Raised web artwork download cap from `15 MB` to `50 MB` with a `30s` timeout so large animated `.webp` and `.gif` covers download cleanly (**125 automated test groups**). |
| 🎞️ **Always-On Optimized Animated Covers (v7.3.1)** | Upgraded animated GIF/WebP/APNG covers to play automatically on visible tiles with tile-resolution decoding (`QMovie.setScaledSize`), zero-copy center-crop, 30 FPS per-tile cap, `CacheNone`, automatic pause on unfocus & stop in tray, plus an **Animated covers** mode selector in Settings (**125 automated test groups**). |
| ✨ **Duplicate Merger Shortcut, Manual Playtime Editor & Session Log, Hover-Only Animated Covers & Zero-Idle-CPU Animations (v7.3.0)** | Added **Merge duplicates** in Tools & Diagnose, manual playtime editor + **Session Log** with CSV export, hover-only animated GIF/WebP/APNG covers (`QMovie` `CacheNone`), and unified on-demand `_SMOOTH_CLOCK` animations (foil glint, press dip, launch pulse, fav pop, cover fade-in, sliding store pill rail, visible-only grid reveal, smooth zoom, dialog pop-in & active-only `PLAYING` pulse; **125 automated test groups**). |
| 🚀 **Library Backup/Restore, Steam Playtime Sync, Ubisoft/EA/Battle.net Importers, Missing-Game Cleanup & Save Backups (v7.2.0)** | Added 1-click portable `.zip` Library Backup & Restore, automatic Steam `localconfig.vdf` playtime import, zero-login Ubisoft Connect / EA App / Battle.net importers + filter pills, Smart Missing-Game Cleanup dialog, and per-game Save Folder Backups with auto-backup on exit (**125 automated test groups**). |
| 🔊 **44.1 kHz Cyber Glass / Esports Crisp Sound Effects (v7.1.7)** | Upgraded all 4 synthesized UI cues (`click`, `nav`, `swoosh`, `intro`) to crisp 44.1 kHz PCM audio with automatic `v4` cache refresh (**125 automated test groups**). |
| 🎯 **Clean List View Rows & Grouped Artwork Submenu (v7.1.6)** | Removed inline action buttons from List View rows (matching Grid View) and grouped the 5 artwork actions into a sleek **Artwork** submenu inside the right-click menu (**125 automated test groups**). |
| ✨ **Distraction-Free Cover Tiles & Compact Right-Click Menu (v7.1.5)** | Removed the 6 hover action buttons from game cover tiles for clean browsing (6 fewer widgets per tile) and made the right-click game context menu sleeker and more compact (**125 automated test groups**). |
| 🧹 **Full Audit, Tray Pop-Up & Drift Fixes, and Dead-Code Cleanup (v7.1.4)** | Fixed tray `Open` signal overriding 60 FPS pop-up, prevented vertical window drift when reveal animations are interrupted, removed unused `FlowLayout` (~65 lines), and verified **125 automated test groups**. |
| 🎯 **Bold Storefront Icons & 60 FPS Post-Game Pop-Up (v7.1.3)** | Redesigned all 6 storefront filter icons into bold, instantly recognizable vector marks (`18×18` in `38×30` pills) and added a 60 FPS ease-out-cubic fade + slide-up pop-up animation when returning to the launcher after exiting a game (**125 automated test groups**). |
| ⚡ **Full-Height Cover Grid & Snappier UI Feel (v7.1.2)** | Removed the Continue Playing bar and legacy Featured Hero widget (~530 lines trimmed) for a full-height cover grid, tuned scroll direction-reversal physics, faster tile hover lift, and tighter search/art debounce (**125 automated test groups**). |
| ✨ **Full-Width Continue Playing, Store Icon Pills & Windowed Grid Alignment (v7.1.1)** | Removed the Quick Actions panel for a full-width responsive **Continue Playing** strip, replaced text store filter labels with crisp custom SVG storefront icons (`Steam`, `Epic`, `GOG`, `Riot`, `Xbox`, `Local`), justified virtual grid columns edge-to-edge to fix windowed/maximized alignment, and hit **125 automated test groups**. |
| 🎨 **Full-Bleed Portrait Covers, Continue Playing Strip & Auto Online Cover Art (v7.1.0)** | Redesigned the top section into a compact zero-timer **Continue Playing** quick-launch strip + **Quick Actions** panel, added one-click storefront filter pills (`All`, `Steam`, `Epic`, `GOG`, `Riot`, `Xbox`, `Local`), replaced icon tiles with full-bleed 2:3 portrait cover cards, added zero-API-key automatic online cover fetching for all games (plus manual cover/URL support), and hit **125 automated test groups**. |
| 🚀 **Native Storefront Importers, Virtualized Grid & Smarter Process Table (v7.0.0)** | Added zero-login **Import stores** for Epic Games, GOG, Riot Games, and Xbox PC games, replaced full-library Grid instantiation with viewport-virtualized `VirtualizedTileGrid` for 500–2,000+ game libraries, expanded `STEAM_APPID_KNOWN_EXES` to 35+ multi-binary/launcher-wrapped Steam titles with multi-API `watch_candidates` tracking, and hit **125 automated test groups**. |
| 🎯 **Dota 2 & Source 2 Launch Fix + Storefront Auto-Close Guard (v6.9.1)** | Added `resolve_known_steam_exe()` so Dota 2 (`dota2.exe`) and CS2 (`cs2.exe`) always track the true game binary instead of larger tools, auto-routed local `dota2.exe` entries via `steam://rungameid/570`, extended Steam launch wait to 120s, and prevented Auto-Close Storefronts from shutting down Steam if a game never started or is still running (**97 test groups**). |
| 🛡️ **Explicit Imports, Dialogs Split, SHA-256 Updates & Offscreen GUI CI (v6.9.0)** | Replaced every `import *` with explicit imports across `gamesbai/` & `launcher.py`, extracted 15 modal dialogs (~2,000 lines) into `gamesbai/dialogs.py`, added incremental SHA-256 verification against published `SHA256SUMS.txt` on auto-updates, added a real `QT_QPA_PLATFORM=offscreen` PySide6 `--gui-smoke-test` step in CI, and expanded self-tests to **95 groups**. |
| ⚡ **Incremental Tile Updates, Atomic JSON & Modular Core (v6.8.0)** | Added in-place `FullCoverTile.refresh_state()` & `update_tile_in_place()` (with icon & Inspector sync), moved storage from `REG_SZ` to atomic fsynced JSON with `.bak` recovery + Registry migration, split the codebase into the layered `gamesbai/` package, eliminated 14 `winreg` handle leaks & dead code, streamed update downloads directly to disk, targeted **PySide6 6.12 LTS** with tighter Qt6 trimming, and verified **90 test groups**. |
| 🪶 **Lean Core, Async Steam Import & Startup Boost (v6.7.0)** | Removed the entire FPS overlay / ETW / DXGI / PDH subsystem (~2,380 lines trimmed), added lazy `GameInspectorDrawer` loading, async non-blocking Steam library import, faster `os.scandir()` executable discovery, `Ctrl+R`/`F5` refresh & `Ctrl+,` Settings shortcuts, Stop Tracking wrapper-safety & drag-drop GPU fixes, and hardened CI release checks (**80 test groups**). |
| 🔧 **Win32 Privilege, Stop-Tracking & Shortcut Fixes** | Fixed `ctypes.get_last_error()` FFI error capture, added 64-bit XInput signatures, prevented **Stop Tracking** from closing open wrappers, made watcher waits interruptible, and unified Steam `.url` / Riot `.lnk` shortcut resolution across Add/Drop/Desktop scan. |
| ⚡ **Zero Per-Frame Font Allocations & Minimal List View** | Eliminated remaining per-frame `QFont` allocations across Hero, Thumb, and Toast painters, added DPI-aware multi-monitor matching, and minimal click-to-play List View rows. |
| 🔔 **Accurate Wall-Clock Toast Notifications** | Fixed frozen toasts resurrecting after hiding to tray and automatically superseded contradictory notifications (`Playing` vs `Stopped tracking`) so toasts always match what you're doing. |
| 🔄 **Zero-Click Automatic Update Installer** | Clicking **Download & Auto-Install** installs updates silently (`/VERYSILENT`) with zero wizard clicks and automatically reopens GamesBai Launcher right after installing. |
| 🪶 **Minimal Click-to-Play Tiles & Deep RAM Optimization** | Removed the hover `▶ PLAY` bar on tiles for a cleaner stationary layout, kept the launcher off the discrete dGPU, cut pixmap/icon/backdrop RAM usage, and made the artwork thread pool & hidden timers ultra-light. |
| ⚡ **Instant Post-Game Launcher Return (< 0.4s)** | Eliminated the 7.7s post-exit wrapper delay for normal games, tuned exit checks to `0.35s`, preserved icon caches across gameplay, and restored the window before UI refresh with clean Win32 foreground focus. |
| 📐 **Aligned Settings & Dialog Scrollbars** | Fixed Settings row alignment and scrollbar overlap with a clean `620px` layout, uniform `224×34` dropdowns, custom-chevron font picker, dark wheel-safe sliders, and screen-centered dialogs. |
| 🐛 **Tracking, Controller & Inspector Fixes** | Immediate thread cleanup on **Stop Tracking**, active-session cleanup on game deletion, wired Xbox `LB`/`RB`/`Start` actions, and **Stop Tracking** right inside Game Inspector. |
| 🎨 **Theme-Matched Dialog Headers** | Replaced native white Windows titlebars across every dialog with custom draggable headers styled to match your active app theme. |
| 🎮 **Smart Launcher Child-Game Tracker** | Automatically detects the real game spawned inside game launchers and clears `● PLAYING` as soon as the game exits — even if the launcher stays open — plus an optional auto-close launcher toggle & 1-click **Stop Tracking** button. |
| 📘 **Feature Guide & Inline Explanations** | Added plain-English helper descriptions inside Settings & Game Inspector, Sidebar tooltips, and a dedicated **Feature Guide** dialog. |
| 📊 **Live Update Download Progress Bar** | Streams GitHub update installers with a live themed progress bar showing downloaded MB, total size, and percentage. |
| ✨ **0% Default Glass Intensity** | First-time installs now start at `0%` glass tint for crisp tiles right away. |
| 🎯 **VALORANT / Riot Client Auto-Launcher** | Adding `VALORANT.exe` or `VALORANT-Win64-Shipping.exe` automatically redirects launch to `RiotClientServices.exe --launch-product=valorant --launch-patchline=live`, preserves the real VALORANT icon & install folder, and tracks `VALORANT-Win64-Shipping.exe` for playtime & GPU boost. |
| 🖼️ **Auto Icon Detector** | Automatically locates the sharpest `.ico`, `.png`, shortcut icon, Steam cache icon, or shipping `.exe` icon whenever a game is added, plus an on-demand **Auto-detect icon** action in the context menu & Game Inspector. |
| 🖥️ **Desktop Game Auto-Detector** | Automatically detects games on your User & Public Desktop (`.lnk`, `.url`, `.exe`), filters out browsers/apps, adds new games quietly on startup (toggleable in Settings), and offers a full **Scan desktop** picker in the sidebar. |
| 🛠️ **Fixed Geometry Dash / Geode VCRedist Warning** | Added `clean_win32_dll_search_dir()` to reset Windows `SetDllDirectoryW(None)` (and restore `_internal` immediately after process creation under a thread lock) plus full `_PYI*` / `PYINSTALLER_*` env sanitization so launched games never inherit PyInstaller's bundled runtime DLLs before `C:\Windows\System32`. |
| ℹ️ **In-App About & Credits Dialog** | Click the **GamesBai Launcher** brand icon or title in the sidebar (or **About** in Settings) to view version info, how the app was built, and creator credits. |
| 🖥️ **Windows 11 Graphics Tweaks** | Per-game **Auto HDR** (`AutoHDREnable=1`, compatible with Windows Settings' `4147`) and **Optimizations for Windowed Games** (`SwapEffectUpgradeEnable=1`) toggles inside **Game Inspector**, plus a live **Hardware-Accelerated GPU Scheduling (HAGS)** status check & quick shortcut in **Diagnostics**. |
| 🧠 **Pre-Launch Standby RAM Cleaner** | Opt-in pre-launch Windows Standby Memory List flush (`NtSetSystemInformation`) to reduce traversal stutter and frame-time spikes on 8–16 GB RAM PCs, plus a manual **Clean RAM Now** button in **Settings**. |
| 💬 **Opt-In Discord Rich Presence** | Broadcast *"Playing [Game Name]"* with a live session timer to Discord over its local Windows named pipe (`\\.\pipe\discord-ipc-0`) in pure Python — zero external dependencies and zero activity when disabled or idle. |
| 💾 **Install Size & SSD Space Analyzer** | Async per-game disk footprint scanner with drive usage meters, largest-first bar rankings, one-click folder access, footprint display in **List View** & **Game Inspector**, and **Largest on disk** library sorting. |

---

## ✨ Key Features

### 📚 Unified Library Management
* **One-Click Imports:** Auto-import **Steam** libraries across every drive, scan multiple local **Game Folders**, or drag & drop `.exe` files, `.lnk` shortcuts, and folders directly onto the window.
* **Icon-Focused Compact Tiles & Aspect Switcher:** Featured covers shine in the top Hero banner while game tiles stay crisp, compact, and icon-focused (pick `.png`, `.ico`, or `.exe` icons directly) across **Landscape**, **Portrait**, and **Square** layouts with live `Ctrl + Scroll` zoom.
* **Storage & Power Editing:** Inline rename directly on tiles, custom drag-to-reorder, **Largest on disk** sorting, `Ctrl+Click` / `Shift+Click` multi-select batch actions, Hide/Unhide, Forgotten filter, and missing-file detection.

### 🚀 Windows Gaming Performance & Automation
* **Clean Mod-Safe Game Spawning:** Clears PyInstaller's inherited `SetDllDirectoryW` and runtime environment variables before spawning games, preventing mod-loader DLL conflicts (Geode, BepInEx, MelonLoader, etc.).
* **Windows 11 Graphics Tweaks & HAGS Diagnostics:** Token-preserving per-game `UserGpuPreferences` toggles for **High-Perf GPU**, **Auto HDR**, and **Optimizations for Windowed Games**, plus live HAGS detection.
* **Pre-Launch Standby RAM Cleaner & Shader Cache Cleaner:** Optionally purge Windows standby RAM before gameplay, and clear DirectX, NVIDIA, AMD, and Intel shader caches + Windows CrashDumps from **Diagnose** or **Settings**.
* **Per-Game CPU Priority, Core Affinity & Watch-Process Override:** Tune CPU priority (`Normal`, `Above Normal`, `High`, `Below Normal`, `Idle`), affinity presets (*Physical/Even Cores*, *First Half / P-Cores*, *Second Half*, or custom masks like `0-7`), and specify the real game `.exe` for launcher-wrapped games.
* **Auto Game Mode, Power Plans & App Booster:** Switches to **High Performance** or **Ultimate Performance** while playing and restores your previous plan on exit, closes heavy background apps during gameplay and re-opens them afterward, and optionally shuts down storefront clients (`steam.exe -shutdown`).
* **Frozen-Game Rescue & Pre/Post Scripts:** Press `Ctrl+Alt+Backspace` anytime to force-close a hung tracked game and restore desktop state, and run global or per-game `.exe`, `.bat`, `.cmd`, or `.ps1` scripts automatically.

### 🎨 Visuals, Audio, Discord & Utilities
* **Opt-In Discord Rich Presence:** Local IPC integration that broadcasts active game status and clears automatically on exit.
* **Install Size & SSD Space Analyzer:** Scan your entire game library in the background to inspect disk usage per drive and spot your largest installs.
* **Quick Steam Account Switcher:** Switch between local remembered Steam accounts (`loginusers.vdf` + `AutoLoginUser`) in one click — zero passwords stored.
* **Custom Themes, SFX & Playtime Dashboard:** 5 built-in themes + Custom Theme Builder, optional Windows 11 Mica/Acrylic glass, `0–100%` SFX volume + custom `.wav` sound packs, Playtime Dashboard with 30-day activity chart & achievements, opt-in Xbox controller navigation, and built-in GitHub auto-updates with rich changelogs.

---

## ⌨️ Keyboard Shortcuts & Global Hotkeys

| Shortcut | Scope | Action |
| :--- | :--- | :--- |
| `Ctrl + Alt + G` | **Global (Windows)** | Summon or minimize GamesBai Launcher from anywhere |
| `Ctrl + Alt + Backspace` | **Global (Windows)** | **Frozen-Game Rescue** — force-close hung tracked game & restore desktop |
| `Ctrl + F` | In-App | Focus instant library search bar |
| `Ctrl + R` / `F5` | In-App | Refresh library & re-check missing files |
| `Ctrl + ,` | In-App | Open Settings |
| `Ctrl + Mouse Wheel` | In-App (Grid) | Smoothly zoom tile size (`80%` – `125%`) |
| `Middle-Click` | On Game Tile/Row | Open slide-over **Game Inspector** |
| `Ctrl + Click` / `Shift + Click` | On Game Tile/Row | Multi-select games for batch Favorite, Admin, or Remove |
| `Double-Click Title` | On Game Tile/Row | Inline rename game |
| `Arrow Keys` + `Enter` | In-App | Navigate library & launch selected game |
| `Esc` | In-App | Close Game Inspector or clear multi-selection |

---

## 🚀 Quick Start (Windows)

### Option 1 — Standalone Installer (Recommended)
1. Download **`GamesBaiLauncher_Setup.exe`** from the [GitHub Releases](../../releases/latest) page.
2. Run the installer — **no Python installation required**.
3. Built-in auto-updates notify you with a formatted **What's New** feature list whenever a new version drops.

> **Windows SmartScreen Note:** Because this open-source installer is unsigned, Windows may display *"Windows protected your PC."* Click **More info → Run anyway** to proceed.

### Option 2 — Portable Edition
Download **`GamesBaiLauncher_Portable.zip`** from [Releases](../../releases/latest), extract anywhere, and run **`GamesBaiLauncher.exe`**.

### Option 3 — Run from Source
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python launcher.py --self-test
python launcher.py
```

---

## 🛠️ Build Your Own `Setup.exe`

`build_setup.bat` runs all **174 automated test groups**, compiles with PyInstaller `--optimize 2`, strips 70+ unused Python/Qt6 modules, trims unused Qt6 translations & `opengl32sw.dll`, and packages a compact installer with Inno Setup 6.

1. Install [Inno Setup 6](https://jrsoftware.org/isdl.php) *(optional for portable build, required for `Setup.exe`)*.
2. Double-click **`build_setup.bat`**.
3. Grab your installer at **`Output\GamesBaiLauncher_Setup.exe`**.

---

## 🤖 Automated GitHub Releases

Pushing a version tag (`git tag v7.9.6 && git push origin v7.9.6`) automatically runs `.github/workflows/release.yml` on `windows-latest` to verify all **174 automated test groups**, compile `GamesBaiLauncher.exe`, build `GamesBaiLauncher_Setup.exe` & `GamesBaiLauncher_Portable.zip`, and publish the release with curated feature notes from `RELEASE_NOTES.md`.

---

## 🧑‍💻 About & Credits

### How GamesBai Launcher Was Made
GamesBai Launcher started as a clean desktop concept: build a fast, distraction-free Windows game launcher that looks great without draining RAM or CPU in the background. It was built from scratch in **Python** and **PySide6 (Qt 6)** through an iterative human + AI workflow — combining custom Qt `QPainter` rendering, direct Win32 `ctypes` system integration, automated self-testing, and PyInstaller + Inno Setup standalone packaging.

### Credits
* **[leebayouk](https://github.com/leebayouk)** — Creator, Design Vision, Real-World Testing & Release Maintainer
* **Gemini** — AI Co-Developer & Systems Architecture Partner

---

<div align="center">

Licensed under the [MIT License](LICENSE). Crafted by **leebayouk** & **Gemini** with Python & PySide6.

</div>

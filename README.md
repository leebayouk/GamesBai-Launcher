<div align="center">

# 🎮 GamesBai Launcher

**An ultra-light, 0% idle CPU Windows desktop game launcher with full-bleed static & animated covers, 8 zero-login storefront importers, Riot & Gacha launcher auto-detection, and native Win32 gaming automation.**

[![Version](https://img.shields.io/badge/version-v8.0.0-a855f7?style=for-the-badge)](../../releases/latest)
[![Platform](https://img.shields.io/badge/Windows-10%20%2F%2011-0078d4?style=for-the-badge&logo=windows)](../../releases/latest)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776ab?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![PySide6](https://img.shields.io/badge/UI-PySide6%20Qt6-41cd52?style=for-the-badge&logo=qt&logoColor=white)](https://doc.qt.io/qtforpython-6/)
[![Idle CPU](https://img.shields.io/badge/Idle%20CPU-0%25-10b981?style=for-the-badge)](#why-gamesbai-launcher)
[![Tests](https://img.shields.io/badge/Self--Tests-178%20Groups%20Passing-22c55e?style=for-the-badge)](#run-from-source)
[![License](https://img.shields.io/badge/License-MIT-f59e0b?style=for-the-badge)](LICENSE)

[⬇ Download Installer](../../releases/latest) • [✨ Key Features](#-key-features) • [🆕 What's New](#-whats-new-in-v800) • [⌨️ Hotkeys](#-keyboard-shortcuts--global-hotkeys) • [🏗️ Architecture](#-project-architecture) • [🧑‍💻 Credits](#-about--credits)

</div>

---

## ⚡ Why GamesBai Launcher?

Most desktop game launchers run hidden Chromium renderers, burn hundreds of megabytes of RAM, and keep background timers awake while you play. **GamesBai Launcher** is built with Qt 6's native lightweight rasterizer, a single on-demand 60+ FPS frame clock, and direct Win32 `ctypes` APIs:

* **0% Idle CPU:** Zero background animation loops and zero wakeups when minimized to the system tray.
* **Automatic RAM Trimming & Gaming Eco-Mode:** Purges pixmap caches, trims the Windows working set, drops the launcher to `BELOW_NORMAL` + Windows EcoQoS efficiency mode during gameplay, and restores full speed the moment your game exits.
* **Mod-Safe Native DLL Isolation:** Temporarily clears PyInstaller's `SetDllDirectoryW(_internal)` and strips `_PYI*` / Python / Qt environment variables around every child process spawn so modded games (Geometry Dash + Geode, BepInEx, MelonLoader) always load native `System32` runtimes cleanly.
* **100% Local Ownership:** No accounts, no cloud lock-in, and no telemetry. Your library lives in atomic local JSON (`%APPDATA%\GamesBaiLauncher\library.json` + split `telemetry.json`) with automatic `.bak` recovery and 1-click portable `.zip` backup/restore.

---

## 🆕 What's New in v8.0.0

* **Deep Audit & Hot-Path Speedups:** Replaced regex path matching in `norm_path_key()` with a zero-regex drive-prefix fast path, pre-compiled hot-path regexes in `core.py`, added unchanged-slice short-circuiting to `VirtualizedListView`, and hardened Windows subprocess calls (`powercfg`, `tasklist`, PowerShell fallbacks) with UTF-8 decoding for localized Windows installs.
* **Tile Grid & Animation Pipeline (v7.9.6):** Cut ambient glow CPU usage 4x with a persistent quarter-res `QPixmap` buffer and ~30 FPS throttle, moved dominant cover color sampling to background `Format_RGB888` byte reads, capped synchronous disk thumbnail reads to 2 per 16 ms scroll frame, paused animated `QMovie` covers during active scroll/zoom, precomputed pill widths outside `paintEvent()`, and throttled `● PLAYING` repaints to a 38 px dirty rect.
* **Gacha & VALORANT Auto-Detectors (v7.9.0 - v7.9.5):** Added Riot/VALORANT-style automatic launcher linking, real-icon preservation, GPU shipping-binary targeting, and IPC handoff tracking for **Silver Palace**, **Wuthering Waves**, **Arknights: Endfield**, **Genshin Impact**, **Honkai: Star Rail**, and **Zenless Zone Zero**, plus auto-unhide for hidden duplicates, always-visible store filter pills, and full variant metadata preservation.
* **178 Automated Test Groups:** Expanded the self-test suite to **178 groups** plus an offscreen PySide6 `--gui-smoke-test` in CI.

<details>
<summary><b>Previous Release Highlights (v6.7.0 - v7.8.0)</b></summary>

* **v7.8.0:** Shutdown `_quitting` guards across `_run_local_game()`, zero Win32 handle leaks on failed Steam/URI launches, thread-safe `_SharedSessionMonitor.shutdown()`, O(1) `_get_game_by_id()` everywhere, bounded 4-worker Cover Picker pool, and GitHub Actions `v7` + pip caching.
* **v7.7.0:** Persistent `VirtualizedTileGrid` and `VirtualizedListView` across search/filter/sort, 3-worker LIFO priority decode stack + 192-entry LRU cache, native `QPainter` List View rows, multi-token search, single-pass `AsyncDataSaver`, and true LRU `_HttpKeepAlivePool`.
* **v7.6.0:** Event-driven Win32 `WaitForMultipleObjects`, `Win32JobTracker` (Job Object + IOCP child discovery & clean tree kill), DPI-aware pre-baked cover thumbnails, pure-Python binary MS-SHLLINK `.lnk` parser, direct Registry GPU detection, live `QFileSystemWatcher` store sync, per-game Working Directory & Env Vars, Tray Recent submenu, and 256 KB rotating `launcher.log`.
* **v7.5.0 - v7.5.3:** Async `AsyncDataSaver`, persistent disk thumbnail cache, Visual Cover Picker (SteamGridDB + Steam Store), 1-click Save Backup Restore with auto safety snapshots, Launcher Gaming Eco-Mode (EcoQoS), VALORANT IPC handoff fix, single-snapshot process lookup, and persistent Grid/List view mode.
* **v7.0.0 - v7.4.3:** Zero-login importers for 8 storefronts, viewport-virtualized Grid & List views for 2,000+ games, full-bleed 2:3 portrait covers with animated GIF/WebP/APNG support, Motion Feel presets (`Snappy`, `Balanced`, `Fluid`, `Reduced Motion`), adaptive hover ambient glow, Merge Duplicates + version switcher, Library Backup/Restore `.zip`, and 44.1 kHz synthesized UI sound effects.
* **v6.7.0 - v6.9.1:** Modular `gamesbai/` package split, atomic JSON storage, incremental in-place tile updates, SHA-256 verified silent auto-updates, Dota 2/Source 2 auto-routing, and real offscreen Qt6 CI smoke testing.

</details>

---

## ✨ Key Features

### 📚 Unified Library & Cover Showcase
* **8 Zero-Login Storefront Importers:** Import installed games directly from **Steam** (all library drives + `localconfig.vdf` playtime sync), **Epic Games**, **GOG**, **Riot Games**, **Xbox PC**, **Ubisoft Connect**, **EA App**, and **Battle.net** with zero logins or API keys, plus live `QFileSystemWatcher` manifest sync.
* **Full-Bleed Static & Animated Covers:** 2:3 portrait, landscape, and square cards with DPI-aware pre-baked rounded/gradient thumbnails, automatic online cover fetching, **Visual Cover Picker** (SteamGridDB static/animated + Steam Store), and optimized `QMovie` GIF/WebP/APNG playback (8-tile viewport-center cap, auto-paused during scroll/zoom and tray minimize).
* **Built for 2,000+ Game Libraries:** Viewport-virtualized `VirtualizedTileGrid` and `VirtualizedListView` with widget recycling pools, persistent views across search/filter/sort, multi-token instant search (e.g. `"spider miles"`), O(1) ID indexing, and always-visible storefront filter pills with live counts.
* **Smart Organization:** Inline double-click rename, custom drag-to-reorder, **Merge Duplicates** with per-game version switcher, `Ctrl+Click` / `Shift+Click` batch actions, auto-unhide for hidden duplicates, Forgotten & Missing-Game Cleanup, and 1-click portable `.zip` Library Backup & Restore.

### 🎯 Smart Launchers, Gacha & Riot Integration
* **VALORANT & Gacha Launcher Auto-Detector:** Adding the shipping binary or shortcut for **VALORANT**, **Silver Palace** (including versioned `1.2.x.x` launcher folders), **Wuthering Waves**, **Arknights: Endfield**, **Genshin Impact**, **Honkai: Star Rail**, or **Zenless Zone Zero** automatically links the official launcher (`RiotClientServices.exe`, `SilverPalaceLauncherGlobal.exe`, `launcher.exe`, `Gryphlink.exe`, `HoYoPlay`), preserves the game's real icon, targets the true rendering `.exe` for GPU/HDR tweaks, and tracks playtime cleanly across launcher IPC handoffs.
* **Event-Driven Process & Child-Game Tracking:** Uses Win32 `WaitForMultipleObjects` and Job Objects + IOCP (`Win32JobTracker`) to detect real child games spawned inside wrappers and clear `● PLAYING` the moment the game exits, even if the launcher stays open.
* **Desktop Auto-Detector:** Scans User & Public Desktop (`.lnk`, `.url`, `.exe`) via a pure-Python MS-SHLLINK binary parser with UTF-8 `WScript.Shell` fallback, automatically filtering out browsers and desktop apps.

### 🚀 Windows Gaming Performance & Automation
* **Windows 11 Graphics Tweaks & HAGS Diagnostics:** Token-preserving per-game `UserGpuPreferences` toggles for **High-Perf GPU**, **Auto HDR**, and **Optimizations for Windowed Games** inside **Game Inspector**, plus live HAGS detection and a rotating 256 KB diagnostic log viewer in **Diagnose**.
* **Per-Game Tuning & Save Backups:** Configure launch arguments, Working Directory, `KEY=VALUE` environment variables, CPU Priority, CPU Core Affinity presets/masks, Watch-Process Override, Pre-Launch/Post-Exit scripts (`.exe`, `.bat`, `.cmd`, `.ps1`), and **1-Click Save Folder Backup & Restore** (with automatic safety snapshots and optional auto-backup on exit).
* **Boosters & Cleaners:** Auto Game Mode, High/Ultimate Performance Power Plan switching (auto-restored on exit), App Booster (closes and relaunches background apps), optional Storefront Auto-Close (`steam.exe -shutdown`), Pre-Launch Standby RAM Cleaner, Shader Cache & Crash-Dump Cleaner, and **Frozen-Game Rescue** (`Ctrl+Alt+Backspace`).

### 🎨 Visuals, Audio, Discord & Utilities
* **Themes, Motion & Audio:** 5 built-in themes + Custom Theme Builder, 4 Motion Feel presets (`Snappy`, `Balanced`, `Fluid`, `Reduced Motion`), adaptive hover ambient glow, optional Windows 11 Mica/Acrylic backdrop, and 44.1 kHz synthesized UI sound effects (`0-100%` volume + custom `.wav` packs).
* **Utilities Built In:** Opt-in pure-Python **Discord Rich Presence** (local named pipe IPC), async **Install Size & SSD Space Analyzer**, 1-click **Steam Account Switcher** (`loginusers.vdf`, zero passwords stored), **Playtime Dashboard** (30-day chart, session log, CSV export, achievements), opt-in Xbox controller navigation, Tray **Recent games** submenu, and **SHA-256 verified silent auto-updates**.

---

## ⌨️ Keyboard Shortcuts & Global Hotkeys

| Shortcut | Scope | Action |
| :--- | :--- | :--- |
| `Ctrl + Alt + G` | **Global (Windows)** | Summon or minimize GamesBai Launcher from anywhere |
| `Ctrl + Alt + Backspace` | **Global (Windows)** | **Frozen-Game Rescue** — force-close hung tracked game & restore desktop |
| `Ctrl + F` / `Ctrl + K` / `/` | In-App | Focus instant multi-token library search bar |
| `Arrow Keys` | In-App | Move keyboard focus across Grid tiles or List rows |
| `Home` / `End` / `PgUp` / `PgDn` | In-App | Jump to first/last game or page up/down |
| `Enter` | In-App | Launch the focused game |
| `I` / `Space` / `Middle-Click` | On Focused/Hovered Game | Open slide-over **Game Inspector** |
| `F` | On Focused Game | Toggle Favorite |
| `Ctrl + Click` / `Shift + Click` | On Game Tile/Row | Multi-select games for batch Favorite, Admin, or Remove |
| `Double-Click Title` | On Game Tile/Row | Inline rename game |
| `Ctrl + Mouse Wheel` | In-App (Grid) | Smoothly zoom tile size (`80%` - `125%`) |
| `Ctrl + R` / `F5` | In-App | Refresh library & re-check missing files |
| `Ctrl + ,` | In-App | Open Settings |
| `Esc` | In-App | Close Game Inspector, clear selection/focus, or clear active search |

---

## 🏗️ Project Architecture

| Module | Responsibility |
| :--- | :--- |
| `launcher.py` | Thin entrypoint delegating to `gamesbai.main_window.main()` and lazy-loading `selftest.py` |
| `gamesbai/constants.py` | App version, paths, themes, motion presets, SVG icons, Steam known binaries, and Gacha/Riot profiles |
| `gamesbai/win32_api.py` | Native Win32 `ctypes` wrappers (Job Objects, IOCP, EcoQoS, `.lnk` binary parser, GPU/HAGS, XInput, Discord IPC) |
| `gamesbai/storage.py` | Atomic fsynced `library.json` + split `telemetry.json`, single-pass `AsyncDataSaver`, library & save-folder backups |
| `gamesbai/artwork.py` | Thread-local HTTP/HTTPS LRU keep-alive pool, animated header detection, disk thumbnail cache, SteamGridDB/Steam cover search |
| `gamesbai/importers.py` | Zero-login importers for 8 storefronts, live manifest fingerprinting, and Gacha/Riot launcher auto-detectors |
| `gamesbai/core.py` | Library indexing, multi-token filtering/sorting, launch planning, variant merging, desktop scanning, boosters & cleaners |
| `gamesbai/session_tracker.py` | Event-driven `_SharedSessionMonitor` hub and `SessionTrackerMixin` for local, elevated, wrapper, and Steam/URI tracking |
| `gamesbai/ui_widgets.py` | `_SmoothFrameClock`, LIFO `_AsyncThumbBridge`, `VirtualizedTileGrid`, `VirtualizedListView`, `FullCoverTile`, `GameInspectorDrawer`, `ThemedDialog` |
| `gamesbai/dialogs.py` | Settings, Store Importer, Visual Cover Picker, Desktop Scan, Playtime Dashboard, Storage Analyzer, Diagnose, Feature Guide & About |
| `gamesbai/main_window.py` | `MainWindow` shell, tray integration, global hotkeys, drag-and-drop, theme sync, and offscreen `--gui-smoke-test` |
| `gamesbai/updater.py` | GitHub Releases auto-updater with web fallback, SHA-256 verification, and silent Inno Setup launch |
| `gamesbai/selftest.py` | 178-group automated test suite validating core logic, storage, networking, parsers, launchers, and UI wiring |

---

## 🚀 Quick Start (Windows)

### Option 1 — Standalone Installer (Recommended)
1. Download **`GamesBaiLauncher_Setup.exe`** from the [GitHub Releases](../../releases/latest) page.
2. Run the installer — **no Python installation required**.
3. Built-in auto-updates notify you with a formatted **What's New** feature list and verify `SHA256SUMS.txt` before silent installation.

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

`build_setup.bat` runs all **178 automated test groups**, executes the offscreen PySide6 GUI smoke test, compiles with PyInstaller `--optimize 2`, strips 70+ unused Python/Qt6 modules, trims unused Qt6 translations & `opengl32sw.dll`, and packages a compact installer with Inno Setup 6.

1. Install [Inno Setup 6](https://jrsoftware.org/isdl.php) *(optional for portable build, required for `Setup.exe`)*.
2. Double-click **`build_setup.bat`**.
3. Grab your installer at **`Output\GamesBaiLauncher_Setup.exe`**.

---

## 🤖 Automated GitHub Releases

Pushing a version tag (`git tag v8.0.0 && git push origin v8.0.0`) automatically runs `.github/workflows/release.yml` on `windows-latest` to verify all **178 automated test groups**, run `--gui-smoke-test`, compile `GamesBaiLauncher.exe`, build `GamesBaiLauncher_Setup.exe` & `GamesBaiLauncher_Portable.zip` + `SHA256SUMS.txt`, and publish the release with curated notes from `RELEASE_NOTES.md`.

---

## 🧑‍💻 About & Credits

### How GamesBai Launcher Was Made
GamesBai Launcher started as a clean desktop concept: build a fast, distraction-free Windows game launcher that looks great without draining RAM or CPU in the background. It was built from scratch in **Python** and **PySide6 (Qt 6)** through an iterative human + AI workflow combining custom Qt `QPainter` rendering, direct Win32 `ctypes` system integration, 178 automated self-test groups, and PyInstaller + Inno Setup standalone packaging.

### Credits
* **[leebayouk](https://github.com/leebayouk)** — Creator, Design Vision, Real-World Testing & Release Maintainer
* **Gemini** — AI Co-Developer & Systems Architecture Partner

---

<div align="center">

Licensed under the [MIT License](LICENSE). Crafted by **leebayouk** & **Gemini** with Python & PySide6.

</div>

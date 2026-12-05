<div align="center">

# 🎮 GamesBai Launcher

**An ultra-light, zero-idle-CPU Windows desktop game launcher built for speed, clarity, and total control.**

[![Version](https://img.shields.io/badge/version-v6.6.0-a855f7?style=for-the-badge)](../../releases/latest)
[![Platform](https://img.shields.io/badge/Windows-10%20%2F%2011-0078d4?style=for-the-badge&logo=windows)](../../releases/latest)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776ab?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![PySide6](https://img.shields.io/badge/UI-PySide6%20Qt6-41cd52?style=for-the-badge&logo=qt&logoColor=white)](https://doc.qt.io/qtforpython-6/)
[![Idle CPU](https://img.shields.io/badge/Idle%20CPU-0%25-10b981?style=for-the-badge)](#why-gamesbai-launcher)
[![Tests](https://img.shields.io/badge/Self--Tests-104%20Groups%20Passing-22c55e?style=for-the-badge)](#run-from-source)
[![License](https://img.shields.io/badge/License-MIT-f59e0b?style=for-the-badge)](LICENSE)

[⬇ Download Installer](../../releases/latest) • [✨ Features](#-key-features) • [🆕 What's New](#-whats-new-in-v660) • [⌨️ Hotkeys](#-keyboard-shortcuts--global-hotkeys) • [🧑‍💻 About & Credits](#-about--credits)

</div>

---

## ⚡ Why GamesBai Launcher?

Most desktop game launchers eat hundreds of megabytes of RAM, run hidden Chromium renderers, and keep background timers awake while you play. **GamesBai Launcher** is engineered from the ground up with Qt's native lightweight rasterizer and a single on-demand 60+ FPS frame clock:

* **0% Idle CPU:** Zero background animation loops and zero wakeups when minimized to the system tray.
* **Automatic RAM Trimming:** Purges pixmap caches and trims the Windows working set the moment you minimize to tray or launch a game.
* **True Native Windows DLL Isolation:** Temporarily clears PyInstaller's `SetDllDirectoryW(_internal)` and strips `_PYI*` / Python / Qt variables around every child process spawn so modded games (like **Geometry Dash + Geode**) always load native Windows `System32` MSVC/DirectX runtimes cleanly.
* **Pure Local Ownership:** No accounts, no telemetry, no cloud lock-in — your entire library lives safely in Windows Registry (`HKCU\Software\GamesBaiLauncher`) and `%APPDATA%\GamesBaiLauncher`.

---

## 🆕 What's New in v6.6.0

| Feature / Fix | What It Does |
| :--- | :--- |
| ⚡ **Thread-Safe Win32 FFI Cache, Zero-Churn HUD & Shutdown Fixes** | Hoisted all 15 Win32 `ctypes.Structure` classes + added once-initialized `_get_win32_api()` cache to eliminate multi-thread `Process32FirstW` `ArgumentError` races, added FPS HUD width hysteresis (`compute_stable_hud_width`) & cached painter/font-metrics resources, tightened Qt `QPixmapCache` to 4 MB, fixed stale `_manual_pinned`, `_watch_steam_game` Stop Tracking, Settings preview auto-end, idempotent Frozen-Game Rescue, and `aboutToQuit` cleanup (**104 test groups**). |
| 🔧 **Win32 Privilege, Stop-Tracking & Shortcut Fixes** | Fixed `ctypes.get_last_error()` FFI error capture, added 64-bit XInput signatures, prevented **Stop Tracking** from closing open wrappers, made watcher waits interruptible, preserved live FPS tracking during Settings preview, unified Steam `.url` / Riot `.lnk` shortcut resolution across Add/Drop/Desktop scan, and expanded `--self-test` to **98 groups**. |
| 🔓 **Uncapped OpenGL ETW & Native DWM Overlay** | Combined `DxgKrnl` `Blit (166)` + `BlitCancel (259)`, `HwQueue (327/330)`, and `Win32k (201)` above DWM-rate events so Geometry Dash exceeds 100 FPS; switched `FpsHudOverlay` to native Win32 `SetWindowRgn` + `LWA_ALPHA` with `GW_HWNDPREV` Z-order guard & graphics-Apply flicker debounce so it stays visible even with Borderless "Fix" OFF. |
| 🛡️ **64-Bit Win32 Hardening, VALORANT Graphics Fix & Zero-Rebuild List View** | Explicit 64-bit `ctypes` signatures preventing handle/GDI leaks, `VALORANT-Win64-Shipping.exe` GPU/HDR targeting, auto-releasing manual `Ctrl+Alt+F` FPS pins, `Format_ARGB32_Premultiplied` Qt6 Raster blitting, cached tile painter paths, zero-rebuild List View selection, and 104 automated test groups. |
| ⚡ **Zero Per-Frame Font Allocations & Minimal List View** | Eliminated remaining per-frame `QFont` allocations across Hero, Thumb, and Toast painters, added DPI-aware multi-monitor matching, instant Steam/child PID HUD sync, live FPS engine diagnostics, and minimal click-to-play List View rows (104 automated test groups). |
| 🎯 **Game-Bound 1-Row FPS HUD & OpenGL Fix** | Redesigned the FPS HUD into a minimal `28px` single-row pill that auto-hides when you Alt-Tab out and snaps back into the game on return; added full OpenGL (`Geometry Dash`) ETW Blit/PresentHistory support, live ETW→DXGI backup, and automatic hybrid-GPU registry cleanup. |
| 🔔 **Accurate Wall-Clock Toast Notifications** | Fixed frozen toasts resurrecting after hiding to tray and automatically superseded contradictory notifications (`Playing` vs `Stopped tracking`) so toasts always match what you're doing. |
| 🚀 **Unlimited ETW FPS & Smooth Graph-Free HUD** | Upgraded to Windows ETW Present tracking (DX9–12, OpenGL, Vulkan) with no 100 Hz cap + 1-click **Unlock Unlimited FPS** in Settings, removed the graph, and switched to smooth anti-aliased Segoe UI typography. |
| 🔄 **Zero-Click Automatic Update Installer** | Clicking **Download & Auto-Install** installs updates silently (`/VERYSILENT`) with zero wizard clicks and automatically reopens GamesBai Launcher right after installing. |
| 🪶 **Minimal Click-to-Play Tiles & Deep RAM Optimization** | Removed the hover `▶ PLAY` bar on tiles for a cleaner stationary layout, kept the launcher off the discrete dGPU, cut pixmap/icon/backdrop RAM usage, and made the artwork thread pool & hidden timers ultra-light. |
| ⚡ **Instant Post-Game Launcher Return (< 0.4s)** | Eliminated the 7.7s post-exit wrapper delay for normal games, tuned exit checks to `0.35s`, preserved icon caches across gameplay, and restored the window before UI refresh with clean Win32 foreground focus. |
| 📊 **Accurate DXGI 1.2 FPS & Cleaner HUD** | Upgraded the anti-cheat-safe HUD to zero-copy DXGI 1.2 Desktop Duplication (filtering out self-HUD repaints), Task-Manager multi-engine GPU % with auto-refresh, multi-monitor `HWND_TOPMOST` pinning, global `Ctrl+Alt+F` toggle on any game, and a cleaner minimal layout. |
| 📊 **MSI Afterburner-Style In-Game FPS Overlay** | Click-through, always-on-top HUD (`Ctrl+Alt+F`, Sidebar, Tray, Settings) displaying live FPS, Frame Time (ms), 1% Low, frametime sparkline graph, GPU 3D %, CPU %, RAM, and session timer — 100% anti-cheat safe with zero game injection. |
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
| `Ctrl + Alt + F` | **Global (Windows)** | Toggle the MSI Afterburner-style in-game FPS & telemetry HUD on/off |
| `Ctrl + Alt + Backspace` | **Global (Windows)** | **Frozen-Game Rescue** — force-close hung tracked game & restore desktop |
| `Ctrl + F` | In-App | Focus instant library search bar |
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

`build_setup.bat` runs all **104 automated test groups**, compiles with PyInstaller `--optimize 2`, strips 70+ unused Python/Qt6 modules, trims unused Qt6 translations & `opengl32sw.dll`, and packages a compact installer with Inno Setup 6.

1. Install [Inno Setup 6](https://jrsoftware.org/isdl.php) *(optional for portable build, required for `Setup.exe`)*.
2. Double-click **`build_setup.bat`**.
3. Grab your installer at **`Output\GamesBaiLauncher_Setup.exe`**.

---

## 🤖 Automated GitHub Releases

Pushing a version tag (`git tag v6.6.0 && git push origin v6.6.0`) automatically runs `.github/workflows/release.yml` on `windows-latest` to verify all **104 automated test groups**, compile `GamesBaiLauncher.exe`, build `GamesBaiLauncher_Setup.exe` & `GamesBaiLauncher_Portable.zip`, and publish the release with curated feature notes from `RELEASE_NOTES.md`.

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

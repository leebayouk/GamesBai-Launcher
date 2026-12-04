<div align="center">

# 🎮 GamesBai Launcher

**An ultra-light, zero-idle-CPU Windows desktop game launcher built for speed, clarity, and total control.**

[![Version](https://img.shields.io/badge/version-v5.6.0-a855f7?style=for-the-badge)](../../releases/latest)
[![Platform](https://img.shields.io/badge/Windows-10%20%2F%2011-0078d4?style=for-the-badge&logo=windows)](../../releases/latest)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776ab?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![PySide6](https://img.shields.io/badge/UI-PySide6%20Qt6-41cd52?style=for-the-badge&logo=qt&logoColor=white)](https://doc.qt.io/qtforpython-6/)
[![Idle CPU](https://img.shields.io/badge/Idle%20CPU-0%25-10b981?style=for-the-badge)](#why-gamesbai-launcher)
[![Tests](https://img.shields.io/badge/Self--Tests-38%20Groups%20Passing-22c55e?style=for-the-badge)](#run-from-source)
[![License](https://img.shields.io/badge/License-MIT-f59e0b?style=for-the-badge)](LICENSE)

[⬇ Download Installer](../../releases/latest) • [✨ Features](#-key-features) • [🆕 What's New](#-whats-new-in-v560) • [⌨️ Hotkeys](#-keyboard-shortcuts--global-hotkeys) • [🛠️ Build Locally](#-build-your-own-setupexe)

</div>

---

## ⚡ Why GamesBai Launcher?

Most desktop game launchers eat hundreds of megabytes of RAM, run hidden Chromium renderers, and keep background timers awake while you play. **GamesBai Launcher** is engineered from the ground up with Qt's native lightweight rasterizer and a single on-demand 60+ FPS frame clock:

* **0% Idle CPU:** Zero background animation loops and zero wakeups when minimized to the system tray.
* **Automatic RAM Trimming:** Purges pixmap caches and trims the Windows working set the moment you minimize to tray or launch a game.
* **Pure Local Ownership:** No accounts, no telemetry, no cloud lock-in — your entire library lives safely in Windows Registry (`HKCU\Software\GamesBaiLauncher`) and `%APPDATA%\GamesBaiLauncher`.

---

## 🆕 What's New in v5.6.0

| Feature | What It Does |
| :--- | :--- |
| 🚨 **Frozen-Game Rescue Hotkey** | Press `Ctrl+Alt+Backspace` anytime to force-close a hung exclusive-fullscreen game, restore your Windows power plan & closed apps, and jump right back to the launcher. |
| 🧹 **Shader Cache & Crash-Dump Cleaner** | Scan and safely clear **DirectX**, **NVIDIA**, **AMD**, and **Intel** shader caches plus `%LOCALAPPDATA%\CrashDumps` & WER reports directly from **Diagnose** or **Settings**. |
| 🎯 **Watch-Process Override** | Specify the real game `.exe` in the **Game Inspector** for launcher-wrapped games so playtime tracking, CPU affinity, and post-exit rules track the real game accurately. |
| 🩺 **Quick Crash Detector** | Detects unexpected `< 10s` crashes and offers instant buttons to open the game folder, tweak launch args / watch process, inspect the newest `.dmp` crash file, or flush shader caches. |
| ✨ **Rich In-App Changelog Popup** | When a new GitHub release drops, the update dialog shows a styled, scrollable **What's New** feature breakdown right inside the app. |

---

## ✨ Key Features

### 📚 Unified Library Management
* **One-Click Imports:** Auto-import **Steam** libraries across every drive, scan multiple local **Game Folders**, or drag & drop `.exe` files, `.lnk` shortcuts, and folders directly onto the window.
* **Duplicate Game Merger:** Combine multiple copies of the same game (e.g., Steam + Local) into a single clean tile with a built-in version switcher.
* **Tile Aspect Ratio Switcher:** Cycle tiles between **Landscape (Wide)**, **Portrait (2:3 Box Art)**, and **Square (1:1)** from the top bar, plus live tile zoom (`Ctrl + Scroll`).
* **Power Editing:** Inline rename directly on tiles, custom drag-to-reorder, `Ctrl+Click` / `Shift+Click` multi-select batch actions, Hide/Unhide, Forgotten filter, and missing-file detection.

### 🚀 Windows Gaming Performance & Automation
* **Per-Game CPU Priority & Core Affinity:** Tune CPU priority (`Normal`, `Above Normal`, `High`, `Below Normal`, `Idle`) and affinity presets (*Physical/Even Cores*, *First Half / P-Cores*, *Second Half*, or custom masks like `0-7`) per game.
* **Auto GPU, Game Mode & Power Plans:** Registers High-Performance GPU rules (`UserGpuPreferences`), enables Windows Game Mode, switches to **High Performance** or **Ultimate Performance** while playing, and restores your previous plan on exit.
* **App Booster & Storefront Cleanup:** Optionally close heavy background apps (Chrome, Discord, Spotify, etc.) while gaming and re-open them afterward, plus opt-in **Auto-Close Storefront Clients** (`steam.exe -shutdown` for Cloud Sync safety).
* **Pre-Launch & Post-Exit Scripts:** Run global or per-game `.exe`, `.bat`, `.cmd`, or `.ps1` automation scripts before and after gameplay.

### 🎨 Visuals, Audio & System Integration
* **Featured Hero Banner & Slide-Over Game Inspector:** Middle-click any game (or click **ℹ**) to tweak launch arguments, watch process, CPU tuning, GPU rules, and artwork without leaving the grid.
* **SteamGridDB v2 Auto-Art:** Paste a free API key in **Settings** to automatically pull crisp covers, wide Hero banners, and icons.
* **Quick Steam Account Switcher:** Switch between local remembered Steam accounts (`loginusers.vdf` + `AutoLoginUser`) in one click — zero passwords stored.
* **Custom Themes, SFX & Controller Support:** 5 built-in themes + Custom Theme Builder, optional Windows 11 Mica/Acrylic glass, `0–100%` SFX volume + custom `.wav` sound packs, Playtime Dashboard with 30-day chart & achievements, and opt-in Xbox controller navigation.

---

## ⌨️ Keyboard Shortcuts & Global Hotkeys

| Shortcut | Scope | Action |
| :--- | :--- | :--- |
| `Ctrl + Alt + G` | **Global (Windows)** | Summon or minimize GamesBai Launcher from anywhere |
| `Ctrl + Alt + Backspace` | **Global (Windows)** | **Frozen-Game Rescue** — force-close hung tracked game & restore desktop |
| `Ctrl + F` | In-App | Focus instant library search bar |
| `Ctrl + Mouse Wheel` | In-App (Grid) | Smoothly zoom tile size (`80%` – `125%`) |
| `Middle-Click` | On Game Tile/Row | Open slide-over **Game Inspector** |
| `Ctrl + Click` / `Shift + Click` | On Game Tile/Row | Multi-select games for batch Favorite, Admin, Merge, or Remove |
| `Double-Click Title` | On Game Tile/Row | Inline rename game |
| `Arrow Keys` + `Enter` | In-App | Navigate library & launch selected game |
| `Esc` | In-App | Close Game Inspector or clear multi-selection |

---

## 🚀 Quick Start (Windows)

### Option 1 — Standalone Installer (Recommended)
1. Download **`GamesBaiLauncher_Setup.exe`** from the [GitHub Releases](../../releases/latest) page.
2. Run the installer — **no Python installation required**.
3. Built-in auto-updates will notify you with a **What's New** feature list whenever a new version is released.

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

`build_setup.bat` runs all **38 automated test groups**, compiles with PyInstaller `--optimize 2`, strips 70+ unused Python/Qt6 modules, trims unused Qt6 translations & `opengl32sw.dll`, and packages a compact installer with Inno Setup 6.

1. Install [Inno Setup 6](https://jrsoftware.org/isdl.php) *(optional for portable build, required for `Setup.exe`)*.
2. Double-click **`build_setup.bat`**.
3. Grab your installer at **`Output\GamesBaiLauncher_Setup.exe`**.

---

## 🤖 Automated GitHub Releases

Pushing a version tag (`git tag v5.6.0 && git push origin v5.6.0`) automatically runs `.github/workflows/release.yml` on `windows-latest` to verify all **38 automated test groups**, compile `GamesBaiLauncher.exe`, build `GamesBaiLauncher_Setup.exe` & `GamesBaiLauncher_Portable.zip`, and publish the release with curated feature notes from `RELEASE_NOTES.md`.

---

<div align="center">

Licensed under the [MIT License](LICENSE). Built with Python & PySide6.

</div>

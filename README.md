# GamesBai Launcher (v5.3.2 — Ultra-Light 60+ FPS)

A fast, ultra-low-resource Windows desktop game launcher built with **Python** and **PySide6**, designed for **0% idle CPU**, minimal RAM, and instant responsiveness—while keeping full library management, Steam & local folder import, SteamGridDB auto-artwork, Windows Game Mode & power-plan automation, and playtime tracking.

## Highlights

* **Ultra-Light Resource Architecture:** Uses Qt's native lightweight rasterizer (no heavy OpenGL context bloat), zero background live dots, zero continuous idle timers (0 active timers when minimized to tray; only a 30s clock when open), automatic RAM cache purging + Windows working-set trimming on minimize to tray, lazy sound synthesis, and opt-in Xbox controller polling.
* **Clean Minimalist Splash & UI:** Fast cinematic **GamesBai Launcher** intro (click or press `Space`/`Esc` to skip) and uncluttered full-cover game tiles with clean scrollbars and live tile zoom (`Ctrl + Scroll` or top slider).
* **Complete Library Management:** Add `.exe` files, drag & drop executables/shortcuts/folders, scan multiple game folders, auto-import Steam libraries across all drives (skipping duplicates & uninstallers), detect missing files, hide/unhide titles, rename inline on tiles, drag-to-reorder in Custom order, and batch-edit with `Ctrl+Click` / `Shift+Click`.
* **Slide-Over Game Inspector:** Middle-click any tile/row (or click **ℹ**) to edit launch arguments, High-Perf GPU rules, Administrator mode, custom tile colours, and artwork.
* **SteamGridDB v2 Auto-Artwork:** Paste an optional free API key in **Settings** to download covers, Hero banners, and icons automatically.
* **Windows Gaming Optimization:** Automatically registers High-Performance GPU rules (`UserGpuPreferences`), enables Windows Game Mode, switches to **High Performance** or **Ultimate Performance** power plan while playing, and restores your previous power plan when your game closes.
* **System Integration:** Full 8-direction frameless window resizing, global `Ctrl+Alt+G` summon hotkey, single-instance lock, system tray with mute toggle, opt-in Xbox controller navigation, and Windows Registry persistence (`HKCU\Software\GamesBaiLauncher`).

---

## Quick Start (Windows)

### Option 1: Download the Standalone Installer
Download **`GamesBaiLauncher_Setup.exe`** from the [GitHub Releases](../../releases/latest) page and run it. No Python installation is required.

> **Note on Windows SmartScreen:** Because the installer is unsigned, Windows may display *"Windows protected your PC."* Click **More info → Run anyway** to install.

### Option 2: Run from Source
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python launcher.py --self-test
python launcher.py
```

### Build Your Own `Setup.exe` Locally
> `build_setup.bat` uses PyInstaller `--optimize 2`, excludes 70+ unused Python/Qt6 modules, and automatically trims unused Qt6 translations, `opengl32sw.dll`, and extra plugins for a much smaller installer and faster startup.

1. Install [Inno Setup 6](https://jrsoftware.org/isdl.php) (optional for portable `.exe`, required for `Setup.exe`).
2. Double-click **`build_setup.bat`**.
3. Your standalone installer will be generated at **`Output\GamesBaiLauncher_Setup.exe`**.

---

## Automated GitHub Releases

Pushing a version tag (`git tag v5.3.2 && git push origin v5.3.2`) automatically runs `.github/workflows/release.yml` on `windows-latest` to test all 22 suites, compile `GamesBaiLauncher.exe`, package `GamesBaiLauncher_Setup.exe` & `GamesBaiLauncher_Portable.zip`, and publish the GitHub Release.

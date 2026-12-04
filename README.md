# GamesBai Launcher (v5.5.0 — Ultra-Light 60+ FPS)

A fast, ultra-low-resource Windows desktop game launcher built with **Python** and **PySide6**, designed for **0% idle CPU**, minimal RAM, and instant responsiveness—while keeping full library management, Steam & local folder import, SteamGridDB auto-artwork, Windows Game Mode & power-plan automation, and playtime tracking.

## Highlights

* **Ultra-Light Resource Architecture:** Uses Qt's native lightweight rasterizer (no heavy OpenGL context bloat), zero background live dots, zero continuous idle timers (0 active timers when minimized to tray; only a 30s clock when open), automatic RAM cache purging + Windows working-set trimming on minimize to tray, lazy sound synthesis, and opt-in Xbox controller polling.
* **Clean Minimalist Splash & UI:** Fast cinematic **GamesBai Launcher** intro (click or press `Space`/`Esc` to skip) and uncluttered full-cover game tiles with clean scrollbars and live tile zoom (`Ctrl + Scroll` or top slider).
* **Complete Library Management:** Add `.exe` files, drag & drop executables/shortcuts/folders, scan multiple game folders, auto-import Steam libraries across all drives (skipping duplicates & uninstallers), detect missing files, hide/unhide titles, rename inline on tiles, drag-to-reorder in Custom order, and batch-edit with `Ctrl+Click` / `Shift+Click`.
* **Quick Steam Account Switcher:** Read local Steam accounts from `loginusers.vdf` and swap accounts in one click via `AutoLoginUser` without storing passwords.
* **Tile Aspect Ratio Switcher:** Cycle grid tiles between **Landscape (Wide)**, **Portrait (2:3 Box Art)**, and **Square (1:1)** directly from the top bar or Settings.
* **Per-Game CPU Priority & Core Affinity:** Configure CPU priority (`Normal`, `Above Normal`, `High`, `Below Normal`, `Idle`) and processor affinity presets or custom core masks per game in the Game Inspector.
* **Auto-Close Storefront Clients After Exit:** Opt-in automatic cleanup that gracefully shuts down Steam (`steam.exe -shutdown` for Cloud Sync safety) and other launchers once gameplay ends.
* **Duplicate Game Merger:** Auto-detect and merge duplicate titles across Steam and local folders into a single tile with a version switcher (or `Ctrl+Click` any 2+ tiles → **Merge Selected**).
* **Pre-Launch / Post-Exit Actions & App Booster:** Run custom `.exe`, `.bat`, `.cmd`, or `.ps1` scripts before/after gameplay, and optionally auto-close background apps (Chrome, Discord, Spotify, etc.) while gaming and re-open them when you exit.
* **Built-In GitHub Auto-Updater:** Checks your GitHub Releases automatically on launch (or manually in Settings) with one-click installer download.
* **SFX Volume Slider & Custom Sound Packs:** Adjust sound effects volume from `0–100%` in Settings or drop custom `click.wav`, `nav.wav`, `swoosh.wav`, or `intro.wav` files into `%APPDATA%\GamesBaiLauncher\sounds`.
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

Pushing a version tag (`git tag v5.5.0 && git push origin v5.5.0`) automatically runs `.github/workflows/release.yml` on `windows-latest` to test all 34 suites, compile `GamesBaiLauncher.exe`, package `GamesBaiLauncher_Setup.exe` & `GamesBaiLauncher_Portable.zip`, and publish the GitHub Release.

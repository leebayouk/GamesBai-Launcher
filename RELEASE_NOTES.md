### What's New in v6.0.0
- **MSI Afterburner-Style In-Game FPS Overlay (`Ctrl+Alt+F`):** Click-through, always-on-top performance HUD showing live **FPS**, **Frame Time (ms)**, **1% Low**, **live Frametime Sparkline Graph**, **GPU 3D %**, **CPU %**, **RAM GB**, and **Session Timer**. 100% anti-cheat safe (zero game DLL injection), uses 0% CPU when hidden, and can be toggled from the **Sidebar**, **System Tray**, **Settings** (with Corner, Color & **Preview HUD** controls), or mid-game via **`Ctrl+Alt+F`**.
- **Fixed Settings Alignment & Scrollbar Overlap:** Widened Settings (`620px`) with generous right scrollbar clearance (`16px`), uniform `224×34` dropdown columns, custom-chevron UI font dropdown, dark-themed wheel-safe sliders, and a dedicated Updates button row so scrollbars never clip or overlap buttons.
- **Additional Bug Fixes & Polish:**
  - Stopped watcher threads (`_wait_for_watch_exe` & `_watch_steam_game`) immediately when clicking **Stop Tracking** instead of lingering in the background.
  - Deleting an actively playing game now cleanly stops tracking and hides the Now Playing bar & FPS HUD.
  - Wired Xbox controller **`LB`/`RB`** (cycle library tabs) and **`Start`** (open Settings / close Inspector).
  - Upgraded **Game Inspector** so clicking the action button on a running game lets you **Stop Tracking**, centered `Remove Game` cleanly across 2 columns, and reset drawer slide progress after deleting a game.
  - Centered all frameless `ThemedDialog` popups safely within the active monitor's available geometry.

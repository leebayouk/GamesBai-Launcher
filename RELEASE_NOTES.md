### What's New in v6.4.0
- **Fixed FPS Overlay Disappearing When Borderless "Fix" Is Off (Native DWM Hardware-Alpha HUD):**
  - Replaced Qt's software `WA_TranslucentBackground` (`UpdateLayeredWindow`) on Windows with a native hardware-composited `SetWindowRgn` + `SetLayeredWindowAttributes(LWA_ALPHA)` overlay that forces Windows DWM to keep the HUD visibly composited over OpenGL Borderless games (including **Geometry Dash** with **"Fix"** turned off) and never comes back blank after `hide()` / `show()`.
  - Added an active `GW_HWNDPREV` topmost Z-order guard, re-applied click-through/topmost flags on every show/focus change, and added a 3-tick transient focus debounce (`should_hide_hud_for_focus_loss`) so toggling graphics settings in-game never drops the HUD while Alt-Tabbing to another app still hides it immediately.
- **Fixed Geometry Dash (OpenGL) Stuck at 100 FPS:**
  - Upgraded the Windows ETW engine to combine `DxgKrnl` `Blit_Info (166)` + `BlitCancel_Info (259)`, added WDDM 2.4+ hardware-queue blits (`327` / `330`), `Microsoft-Windows-Win32k` `TokenCompositionSurfaceObject (201)`, DXGI `Present1 (64)`, and broader `DxgKrnl` keywords (`0x63`).
  - Re-ordered ETW selection so true uncapped OpenGL/Vulkan submit streams strictly take priority over 100 Hz DWM `PresentHistory` / `Flip`, and wired an instant `session_target_updated` signal so Steam and child-game PIDs sync to the HUD with zero delay even when minimized to tray.
- **Further Resource Optimizations & Polish:**
  - Eliminated all remaining per-frame `QFont` allocations in `FeaturedHeroWidget`, `RoundedThumb`, and `ToastOverlay`.
  - Added DPI-aware multi-monitor matching (`match_screen_index_for_physical_point`), cleared `_FG_PID_EXE_CACHE` on HUD stop, streamlined **List View** rows to match minimal click-to-play Grid View, added live **FPS Overlay Engine** status in **Diagnose**, and expanded the automated self-test suite to **82 groups**.

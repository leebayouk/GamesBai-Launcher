### What's New in v7.1.3

* **Redesigned High-Contrast Storefront Filter Icons**
  - Replaced the thin outline storefront icons with bold, instantly recognizable vector marks for **Steam** (filled piston badge), **Epic Games** (filled shield with cutout `E`), **GOG** (clean `GOG` badge), **Riot Games** (filled raised fist), **Xbox** (filled sphere with curved `X`), and **Local / PC** (bold monitor), scaled up to `18×18` inside `38×30` pills.
* **60 FPS Smooth Post-Game Launcher Pop-Up Animation**
  - Added a silky 60 FPS (`16ms` on-demand `_SMOOTH_CLOCK`) ease-out-cubic opacity fade + subtle vertical glide-up animation (`compute_window_popup_frame()`) when exiting a game and restoring the launcher from the tray, with zero background idle CPU once settled.
* **Expanded Self-Test Suite (106 Groups)**
  - Added test group #106 verifying the redesigned storefront SVGs and 60 FPS post-game pop-up math & wiring.

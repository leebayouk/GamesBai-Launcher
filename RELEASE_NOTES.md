### What's New in v7.5.1

* **VALORANT / Riot Client Tracking Fix**
  - Fixed VALORANT dropping `● PLAYING` status right after Riot Client opened. Previously, when `RiotClientServices.exe` handed off the launch to an already-running Riot Client instance and exited immediately, the watcher gave up after 15 seconds.
  - `_wait_for_watch_exe()` now monitors `RiotClientServices.exe`, `RiotClientUx.exe`, and `VALORANT.exe` for up to 180 seconds while Riot Client boots, updates, or awaits Play, with a 45-second handoff grace period after wrapper exit, and cleanly marks `process_seen` once `VALORANT-Win64-Shipping.exe` starts.
* **Launcher Gaming Optimizations**
  - **Launcher Gaming Eco-Mode (`gaming_eco_mode`, on by default):** Automatically drops GamesBai Launcher's own process priority to `BELOW_NORMAL`, enables Windows 10/11 **EcoQoS** (`SetProcessInformation` / `ProcessPowerThrottling`), trims working-set RAM, and prevents display dimming/sleep (`SetThreadExecutionState`) while any game is running. Restores full launcher priority and normal display sleep the moment the last game exits.
  - **1-Click "Optimize for Gaming" Preset in Settings:** Configures the safe zero-FPS-loss gaming stack (High Performance power plan, Windows Game Mode ON, Launcher Gaming Eco-Mode ON, Pre-Launch Standby RAM Cleaner ON, Win11 Glass Backdrop Off, Animated Covers on hover only, Startup Splash Off) without touching Windows mouse settings.
* **Tests & Reliability**
  - Expanded the automated test suite to **139 groups** (`#138` behavioral Riot Client -> VALORANT IPC handoff test, `#139` Launcher Gaming Eco-Mode & Display Keep-Awake checks).

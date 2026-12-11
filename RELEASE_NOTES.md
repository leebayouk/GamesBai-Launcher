### What's New in v6.9.1

* **Dota 2 & Source 2 Launch Reliability Fix**
  - Added `STEAM_APPID_KNOWN_EXES` & `resolve_known_steam_exe()` so Source 2 Steam titles whose main launcher stub is small (Dota 2 `game/bin/win64/dota2.exe`, CS2 `cs2.exe`, TF2 `tf_win64.exe`) are never misidentified as larger helper tools during Steam import or launch.
  - Automatically routes manually added local `dota2.exe` tiles through `steam://rungameid/570` with `watch_exe="dota2.exe"` and `run_as_admin=False` so Steam/VAC initialization never closes Dota 2 on startup.
* **Safe Storefront Auto-Close & Extended 120s Steam Launch Window**
  - Extended Steam process detection in `_watch_steam_game()` from 45s to 120s for slower cold-start/cloud-sync launches.
  - Added `process_seen` session tracking and a live process guard in `_auto_close_storefronts_async()` so Steam is never shut down if a game timed out before starting, was stopped via **Stop Tracking**, or is still running (`dota2.exe`).
* **Expanded Self-Test Suite (97 Groups)**
  - Added test groups #96 and #97 verifying Dota 2 stub vs. tool selection, local `dota2.exe` Steam auto-routing, 120s launch window, and storefront auto-close guards.

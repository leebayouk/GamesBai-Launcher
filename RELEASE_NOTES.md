### What's New in v7.0.0

* **Native Zero-Login Storefront Importers (Epic Games, GOG, Riot Games & Xbox)**
  - Added **Import stores** in the sidebar to detect and import installed games from **Epic Games** (legacy `.item` manifests + Epic Launcher v2 `installations.jsonl`), **GOG** (Windows Registry with DLC filtering), **Riot Games** (`Metadata\*.product_settings.yaml`), and **Xbox / Microsoft Store** (`.GamingRoot` + `MicrosoftGame.config` / `AppxManifest.xml` with `shell:AppsFolder` URI launching) — zero logins or API keys required.
  - Added color-coded store badges (`Epic`, `GOG`, `Riot`, `Xbox`) on Grid tiles and List View rows, plus URI-store handling in `build_launch_plan()`, `is_game_missing()`, and `GameInspectorDrawer`.
* **Virtualized Grid for Large Libraries**
  - Replaced full-library `FlowLayout` instantiation with `VirtualizedTileGrid` and pure viewport windowing math (`compute_virtual_grid_layout()`), materializing only visible tiles plus a 2-row overscan buffer so RAM stays flat and scrolling stays instant even with 500–2,000+ games.
  - Preserves smooth live tile scaling, inline title editing, incremental in-place updates, and keyboard/controller auto-scroll across off-screen tiles.
* **Smarter Source & Launcher Process Table**
  - Expanded `STEAM_APPID_KNOWN_EXES` to 35+ Source 2, multi-binary, and launcher-wrapped Steam titles (Valve, Rockstar, CDPR, Larian, EA, Ubisoft, Paradox, 2K, Bethesda, and more).
  - Added `STEAM_APPID_WATCH_ALIASES`, `get_steam_watch_candidates()`, and multi-candidate process tracking in `_watch_steam_game()` so games with DX11/DX12/Vulkan binaries always track playtime accurately and never trigger premature storefront auto-close.
* **Expanded Self-Test Suite (100 Groups)**
  - Added test groups #98–#100 covering multi-API Steam watch candidates, 1,000-game virtualized grid windowing math, and all four native storefront importers.

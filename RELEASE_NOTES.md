### What's New in v7.1.0

* **Full-Bleed Portrait Cover Art Tiles (Auto-Fetched Online or Manual)**
  - Replaced icon-pedestal grid tiles with full-bleed 2:3 portrait cover art cards (`FullCoverTile`) and a crisp bottom gradient scrim for titles and last-played timestamps (falls back gracefully to the icon pedestal when a cover is unavailable).
  - Added a **zero-API-key automatic online cover fetcher** (`search_online_steam_appid()` & `fetch_online_cover_for_game()`) that automatically downloads official 600×900 portrait box art for Steam, Epic, GOG, Riot, Xbox, and local games in the background — plus SteamGridDB v2 when configured, manual local file selection (**Change cover...**), direct URL download, and **Auto-fetch cover online** in the right-click menu.
* **Continue Playing Quick-Launch Strip & Quick Actions Panel**
  - Replaced the tall auto-cycling featured banner with a compact zero-timer **Continue Playing** strip showing your 4 most recently played games with cover thumbnails and one-click `▶ PLAY` buttons, paired with a **Quick Actions** panel (`Clean RAM` & `Surprise Me`).
* **One-Click Store Filter Pills**
  - Added a clean library section header (`ALL GAMES (N)`) with clickable storefront filter pills (`All`, `Steam`, `Epic`, `GOG`, `Riot`, `Xbox`, `Local`) right above the virtualized grid.
* **Expanded Self-Test Suite (103 Groups)**
  - Added test groups #101–#103 verifying zero-key online portrait cover lookup & download, Continue Playing sorting, storefront pill filtering, and full-bleed cover tile rendering.

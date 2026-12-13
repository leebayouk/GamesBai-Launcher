### What's New in v7.3.0

* **Duplicate Game Merger Shortcut**
  - Added **Merge duplicates** directly in the Tools sidebar and **Merge Duplicates...** inside **Diagnose** to combine multi-store installs of the same game into a single tile with combined playtime and a switchable version selector.
* **Manual Playtime Editor & Session Log (+ CSV Export)**
  - Added **Edit playtime...** in **Game Inspector** and the right-click menu to manually adjust hours/minutes for any game.
  - Added a bounded **Session Log** inside **Play Time & Achievements** tracking recent play sessions and manual edits with 1-click **Export CSV...**.
* **Hover-Only Animated Covers (GIF / WebP / APNG)**
  - Supports animated GIF, animated WebP, and APNG cover art that renders as a static frame at rest (0% idle CPU) and plays smoothly via `QMovie` (`CacheNone`) only while hovered.
* **Optimized On-Demand UI Animations (0% Idle CPU)**
  - Unified onto the single on-demand `_SMOOTH_CLOCK`: hover-only foil glint sweep, tactile `0.97×` press dip & launch accent pulse, elastic Favorite star pop, 180 ms cover art fade-in, spring-gliding Store Filter Pill highlight (`StorePillRailOverlay`), fast visible-only virtual-grid reveal, smooth tile zoom interpolation, crisp 140 ms `ThemedDialog` pop-in, and active-only `PLAYING` glow pulse.
* **Verified 120-Group Self-Test Suite**
  - Preserved all 115 existing test groups and added groups #116–#120 validating every new feature and animation.

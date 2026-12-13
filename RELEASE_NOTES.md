### What's New in v7.4.0

* **Tuned Motion Feel & Zero-Idle-CPU Interactions**
  - **Motion Feel Presets:** Added **Snappy (Esports)**, **Balanced (Default)**, **Fluid (Silky)**, and **Reduced Motion** presets under **Settings -> Appearance & Audio -> Motion feel**. Scales hover speed, press dip, hover micro-lift, click ripple timing, foil glint, spring rail stiffness, ambient glow speed, and momentum scroll drag while keeping 0% idle CPU.
  - **Adaptive Ambient Glow & Hover Aura Boost:** Smoothly glides the canvas ambient glow to match the hovered game's dominant cover color (works in both Grid View and List View), with a subtle hover aura boost and an on/off toggle in Settings.
  - **Tactile Click Ripples & Launch Halo:** Added on-demand 60 FPS click ripples to primary buttons, sidebar rows, Grid tiles, and List View rows, plus an outer launch halo ring when starting a game.
* **UI Revisions & Quality-of-Life Polish**
  - **Hover Quick-Launch Play Badge:** Added a painted circular play indicator on `FullCoverTile` that scales in on hover for playable games (zero extra child widgets).
  - **1-Click Filter Reset:** Empty filtered views now show a **Reset Filters** button to clear search, store, and sidebar filters in one click.
  - **Live Header Running Pill & Footer RAM Indicator:** Displays a compact `● N RUNNING` badge beside the library header during active sessions and a lightweight `RAM XX%` indicator in the footer status bar (updated alongside the 30s clock only when visible).
* **Verified 127-Group Self-Test Suite**
  - Preserved all 125 existing test groups untouched and added groups #126–#127 covering motion presets, adaptive ambient glow, ripples, filter reset, header running pill, and footer RAM status.

### What's New in v7.1.1

* **Full-Width Continue Playing Strip (Quick Actions Removed)**
  - Removed the right-hand Quick Actions panel so **Continue Playing** spans 100% of the top header width cleanly.
  - Added responsive windowed layout (`update_responsive_layout()`) with automatic title eliding and adaptive 2/3/4-card scaling so narrow windowed sizes never clip or squish.
* **Icon-Only Storefront Filter Pills**
  - Replaced text store labels (`Steam`, `Epic`, `GOG`, `Riot`, `Xbox`, `Local`) with crisp custom SVG storefront icon buttons (`34×30` rounded pills with tooltips and themed active state) next to the `All` grid pill.
* **Crisp Grid Lining & Windowed-Mode Alignment**
  - Updated `compute_virtual_grid_layout()` and `VirtualizedTileGrid` to distribute horizontal column spacing edge-to-edge so the left and right edges of the tile grid align flush with the Continue Playing panel and Store Filter bar in both windowed and maximized modes.
  - Tightened `FullCoverTile` idle inset to `3px` and re-synced grid/header alignment immediately on resize and windowed/maximized transitions.
* **Expanded Self-Test Suite (105 Groups)**
  - Added test groups #104–#105 verifying edge-to-edge virtual grid justification, Quick Actions removal, storefront SVG icon pills, and responsive Continue Playing wiring.

### What's New in v7.4.2

* **Smoother Fluid Motion Preset**
  - **Longer Scroll Glide:** Lowered `scroll_drag` from `10.8` to `8.2` in the **Fluid (Silky)** preset for longer, silkier wheel-scroll momentum.
  - **Softer Spring Rails:** Tuned sidebar and store-pill spring rail physics from `280 / 24` to `210 / 20` for a gentler glide with clean settling.
  - **Gradual Ambient Glow:** Slowed `glow_speed` from `6.5` to `4.2` so cover-matched ambient glow transitions more smoothly on hover while keeping 0% idle CPU.
* **Verified 127-Group Self-Test Suite**
  - All 127 automated test groups pass across `gamesbai/` and `launcher.py`.

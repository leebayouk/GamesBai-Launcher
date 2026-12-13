### What's New in v7.1.7

* **Upgraded 44.1 kHz Cyber Glass / Esports Crisp Sound Effects**
  - Replaced all 4 built-in UI sound effects with crisp 44.1 kHz PCM synthesis (`click`: crystalline HUD snap, `nav`: 40 ms glass flick, `swoosh`: resonant swept air whoosh + tight sub-punch + E5-to-B5 shimmer, `intro`: sleek Em9 cyber-console power-on bloom with FM crystal harmonics).
  - Bumped `SoundEffectsManager._CACHE_VER` to `v4` so cached sound files automatically refresh on upgrade while still honoring custom `.wav` sound packs.
* **Verified 110-Group Self-Test Suite**
  - Preserved all 109 existing test groups and added group #110 validating the 44.1 kHz sample rate, durations, and v4 cache invalidation.

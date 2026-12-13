### What's New in v7.3.2

* **50 MB Artwork Download Limit for Large Animated WebP / GIF Covers**
  - Increased the web artwork download limit from `15 MB` to `50 MB` (`MAX_IMAGE_DOWNLOAD_MB = 50`) and extended the download timeout to `30s` so high-resolution animated `.webp` and `.gif` covers download without failing.
* **Verified 122-Group Self-Test Suite**
  - Preserved all 121 existing test groups and added group #122 validating >15 MB animated `.webp` downloads and configurable `max_mb` enforcement.

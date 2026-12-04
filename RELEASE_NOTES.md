### What's New in v5.7.1
- **Fixed Geometry Dash / Geode "Microsoft Visual C++ Redistributable is outdated" Warning:** Added `clean_win32_dll_search_dir()` to temporarily clear PyInstaller's inherited `SetDllDirectoryW(_internal)` right before spawning games, Steam, or external tools (and restore it immediately afterward under a thread lock), plus full `_PYI*` / `PYINSTALLER_*` environment sanitization so modded games always load Windows `System32` runtimes cleanly.
- **In-App About & Credits Dialog:** Click the **GamesBai Launcher** brand logo or title in the sidebar (or **About** in Settings) to see how the app was made and view credits (**leebayouk** & **Gemini**).
- **Updated Documentation:** Refreshed `README.md` with an **About & Credits** section and full v5.7.1 release details.

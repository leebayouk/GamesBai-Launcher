"""Application constants, paths, themes, and SVG icon definitions for GamesBai Launcher."""
import os
from pathlib import Path

try:
    import winreg
except ImportError:
    winreg = None

try:
    import winsound
except ImportError:
    winsound = None

APP_NAME = "GamesBaiLauncher"

APP_DISPLAY_NAME = "GamesBai Launcher"

APP_VERSION = "8.2.1"

TARGET_FPS = 100

FRAME_INTERVAL_MS = 10

SMOOTH_INTERVAL_MS = 16  # 60+ FPS (~62.5 Hz) smooth on-demand pacing

LIGHT_INTERVAL_MS = SMOOTH_INTERVAL_MS

APP_REG_PATH = r"Software\GamesBaiLauncher"

LEGACY_APP_REG_PATH = r"Software\MyGameLauncher"

LEGACY_APP_NAME = "MyGameLauncher"

GPU_REG_PATH = r"Software\Microsoft\DirectX\UserGpuPreferences"

HAGS_REG_PATH = r"SYSTEM\CurrentControlSet\Control\GraphicsDrivers"

RUN_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"

GAME_MODE_REG_PATH = r"Software\Microsoft\GameBar"

SINGLE_INSTANCE_KEY = "GamesBaiLauncher_SingleInstance_v5"

DISCORD_IPC_OP_HANDSHAKE = 0

DISCORD_IPC_OP_FRAME = 1

DISCORD_IPC_OP_CLOSE = 2

POWER_PLAN_BALANCED = "381b4222-f694-41f0-9685-ff5bb260df2e"

POWER_PLAN_HIGH_PERF = "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"

POWER_PLAN_ULTIMATE = "e9a42b02-d5df-448d-aa00-03f14749eb61"

SGDB_API_BASE = "https://www.steamgriddb.com/api/v2"

GITHUB_REPO = "leebayouk/GamesBai-Launcher"

DEFAULT_BOOSTER_APPS = ["chrome.exe", "msedge.exe", "discord.exe", "spotify.exe", "onedrive.exe"]

DEFAULT_STOREFRONT_CLIENTS = [
    "steam.exe", "epicgameslauncher.exe", "galaxyclient.exe",
    "upc.exe", "eadesktop.exe", "battle.net.exe",
]

CORE_PROTECTED_PROCESSES = frozenset({
    "system", "idle", "registry", "smss.exe", "csrss.exe", "wininit.exe",
    "services.exe", "lsass.exe", "svchost.exe", "winlogon.exe", "dwm.exe",
    "explorer.exe", "fontdrvhost.exe", "sihost.exe", "taskhostw.exe",
    "ctfmon.exe", "audiodg.exe", "conhost.exe", "cmd.exe", "powershell.exe",
    "gamesbailauncher.exe",
})

PROTECTED_PROCESSES = CORE_PROTECTED_PROCESSES | frozenset({
    "steam.exe", "steamservice.exe", "steamwebhelper.exe",
})

CPU_PRIORITY_FLAGS = {
    "idle": 0x00000040,          # IDLE_PRIORITY_CLASS
    "below_normal": 0x00004000,  # BELOW_NORMAL_PRIORITY_CLASS
    "normal": 0x00000020,        # NORMAL_PRIORITY_CLASS
    "above_normal": 0x00008000,  # ABOVE_NORMAL_PRIORITY_CLASS
    "high": 0x00000080,          # HIGH_PRIORITY_CLASS
}

CPU_PRIORITY_LABELS = [
    ("normal", "Normal"),
    ("above_normal", "Above Normal (Default)"),
    ("high", "High"),
    ("below_normal", "Below Normal"),
    ("idle", "Idle"),
]

CPU_AFFINITY_PRESETS = [
    ("", "All Cores (Windows Default)"),
    ("even", "Even Cores / Physical (No HT/SMT)"),
    ("first_half", "First Half (P-Cores / CCD0)"),
    ("second_half", "Second Half (CCD1 / Secondary)"),
    ("custom", "Custom Core List..."),
]

TILE_ASPECT_MODES = ("landscape", "portrait", "square")

ANIMATED_COVER_MODES = ("always", "hover", "off")

MOTION_PRESETS = ("snappy", "balanced", "fluid", "reduced")

MOTION_PRESET_LABELS = {
    "snappy": "Snappy (Esports)",
    "balanced": "Balanced (Default)",
    "fluid": "Fluid (Silky)",
    "reduced": "Reduced Motion",
}

MAX_IMAGE_DOWNLOAD_MB = 50

TILE_ASPECT_BASE_DIMS = {
    "landscape": (240, 214),
    "portrait": (184, 268),
    "square": (208, 208),
}

TILE_ASPECT_LABELS = {
    "landscape": "Landscape (Wide)",
    "portrait": "Portrait (2:3 Box Art)",
    "square": "Square (1:1)",
}

DWMWA_USE_IMMERSIVE_DARK_MODE = 20

DWMWA_WINDOW_CORNER_PREFERENCE = 33

DWMWA_SYSTEMBACKDROP_TYPE = 38

DWMSBT_NONE = 1

DWMSBT_MAINWINDOW = 2         # Mica

DWMSBT_TRANSIENTWINDOW = 3    # Acrylic

DWMSBT_TABBEDWINDOW = 4       # Mica Alt

BACKDROP_MODES = {
    "off": DWMSBT_NONE,
    "mica": DWMSBT_MAINWINDOW,
    "acrylic": DWMSBT_TRANSIENTWINDOW,
    "mica_alt": DWMSBT_TABBEDWINDOW,
}

DATA_DIR = Path(os.environ.get("APPDATA", Path.home())) / APP_NAME

LEGACY_DATA_DIR = Path(os.environ.get("APPDATA", Path.home())) / LEGACY_APP_NAME

COVERS_DIR = DATA_DIR / "covers"

HEROES_DIR = DATA_DIR / "heroes"

ICONS_DIR = DATA_DIR / "icons"

SOUNDS_DIR = DATA_DIR / "sounds"

SAVE_BACKUPS_DIR = DATA_DIR / "save_backups"

THUMB_CACHE_DIR = DATA_DIR / "cache"

DB_FILE = DATA_DIR / "library.json"

ABOVE_NORMAL_PRIORITY_CLASS = 0x00008000

WM_HOTKEY = 0x0312

HOTKEY_ID_TOGGLE = 0x4701

HOTKEY_ID_RESCUE = 0x4702

MOD_ALT = 0x0001

MOD_CONTROL = 0x0002

MOD_NOREPEAT = 0x4000

VK_G = 0x47

VK_BACK = 0x08

FORGOTTEN_SECONDS = 30 * 86400

XINPUT_GAMEPAD_DPAD_UP = 0x0001

XINPUT_GAMEPAD_DPAD_DOWN = 0x0002

XINPUT_GAMEPAD_DPAD_LEFT = 0x0004

XINPUT_GAMEPAD_DPAD_RIGHT = 0x0008

XINPUT_GAMEPAD_START = 0x0010

XINPUT_GAMEPAD_LEFT_SHOULDER = 0x0100

XINPUT_GAMEPAD_RIGHT_SHOULDER = 0x0200

XINPUT_GAMEPAD_A = 0x1000

XINPUT_GAMEPAD_B = 0x2000

XINPUT_GAMEPAD_X = 0x4000

XINPUT_GAMEPAD_Y = 0x8000

TILE_FONTS = ["Default", "Impact", "Arial Black", "Consolas", "Trebuchet MS", "Georgia"]

VALORANT_LAUNCH_ARGS = "--launch-product=valorant --launch-patchline=live"

VALORANT_WATCH_EXE = "VALORANT-Win64-Shipping.exe"

RIOT_CLIENT_EXE_NAME = "riotclientservices.exe"

RIOT_PRODUCT_WATCH_MAP = {
    "valorant": ("VALORANT", "VALORANT-Win64-Shipping.exe"),
    "league_of_legends": ("League of Legends", "LeagueClientUx.exe"),
    "bacon": ("Legends of Runeterra", "LoR.exe"),
    "lion": ("2XKO", "Lion-Win64-Shipping.exe"),
}

GACHA_LAUNCHER_PROFILES = {
    "silver_palace": {
        "display_name": "Silver Palace",
        "watch_exe": "SilverPalaceClient-Win64-Shipping.exe",
        "game_exes": ("silverpalaceclient-win64-shipping.exe", "silverpalaceclient.exe"),
        "launcher_exes": ("silverpalacelauncherglobal.exe", "silverpalacelauncher.exe", "launcher.exe"),
        "unique_launcher_exes": ("silverpalacelauncherglobal.exe", "silverpalacelauncher.exe"),
        "path_keywords": ("silver palace", "silverpalace", "silverpalacelauncherglobal"),
        "raw_names": (
            "", "silverpalace", "silver palace", "silverpalaceclient",
            "silverpalaceclient win64 shipping", "silverpalacelauncherglobal",
            "silverpalacelauncher", "launcher",
        ),
        "shipping_rel_paths": (
            "Silver Palace/SilverPalace/Binaries/Win64/SilverPalaceClient-Win64-Shipping.exe",
            "SilverPalace/Binaries/Win64/SilverPalaceClient-Win64-Shipping.exe",
            "Silver Palace/SilverPalaceClient.exe",
            "SilverPalaceClient.exe",
        ),
        "launcher_subfolders": ("SilverPalaceLauncherGlobal", "Silver Palace"),
        "wrapper_alive_exes": (
            "SilverPalaceLauncherGlobal.exe", "SilverPalaceLauncher.exe",
            "SilverPalaceClient.exe", "Launcher.exe",
        ),
        "common_roots": (
            "SilverPalaceLauncherGlobal",
            r"Program Files\SilverPalaceLauncherGlobal",
            r"Games\SilverPalaceLauncherGlobal",
        ),
    },
    "wuthering_waves": {
        "display_name": "Wuthering Waves",
        "watch_exe": "Client-Win64-Shipping.exe",
        "game_exes": ("client-win64-shipping.exe", "wuthering waves.exe"),
        "unique_game_exes": ("wuthering waves.exe",),
        "launcher_exes": ("launcher.exe", "launcher_main.exe"),
        "unique_launcher_exes": (),
        "path_keywords": ("wuthering waves", "wutheringwaves", "wuwa", "krlauncher"),
        "raw_names": (
            "", "wuthering waves", "client win64 shipping", "launcher",
            "launcher main", "wuthering waves game",
        ),
        "shipping_rel_paths": (
            "Wuthering Waves Game/Client/Binaries/Win64/Client-Win64-Shipping.exe",
            "Client/Binaries/Win64/Client-Win64-Shipping.exe",
            "Wuthering Waves Game/Wuthering Waves.exe",
            "Wuthering Waves.exe",
        ),
        "launcher_subfolders": ("Wuthering Waves",),
        "wrapper_alive_exes": (
            "launcher.exe", "launcher_main.exe", "launcher_updater.exe", "Wuthering Waves.exe",
        ),
        "common_roots": (
            "Wuthering Waves",
            r"Program Files\Wuthering Waves",
            r"Games\Wuthering Waves",
        ),
    },
    "arknights_endfield": {
        "display_name": "Arknights: Endfield",
        "watch_exe": "Endfield.exe",
        "game_exes": ("endfield.exe",),
        "launcher_exes": ("gryphlink.exe", "launcher.exe"),
        "unique_launcher_exes": ("gryphlink.exe",),
        "path_keywords": ("endfield", "gryphlink", "arknights"),
        "raw_names": (
            "", "endfield", "endfield game", "arknights endfield", "gryphlink", "launcher",
        ),
        "shipping_rel_paths": (
            "games/EndField Game/Endfield.exe",
            "games/Endfield Game/Endfield.exe",
            "EndField Game/Endfield.exe",
            "Endfield.exe",
        ),
        "launcher_subfolders": ("GRYPHLINK", "Gryphlink", "Arknights Endfield"),
        "wrapper_alive_exes": ("Gryphlink.exe", "Launcher.exe"),
        "common_roots": (
            "GRYPHLINK",
            r"Program Files\GRYPHLINK",
            r"Games\GRYPHLINK",
        ),
    },
    "genshin_impact": {
        "display_name": "Genshin Impact",
        "watch_exe": "GenshinImpact.exe",
        "game_exes": ("genshinimpact.exe", "yuanshen.exe"),
        "launcher_exes": ("launcher.exe",),
        "unique_launcher_exes": (),
        "path_keywords": ("genshin impact", "genshinimpact", "yuanshen"),
        "raw_names": ("", "genshinimpact", "genshin impact", "yuanshen", "launcher"),
        "shipping_rel_paths": (
            "Genshin Impact game/GenshinImpact.exe",
            "Genshin Impact Game/GenshinImpact.exe",
            "GenshinImpact.exe",
            "YuanShen.exe",
        ),
        "launcher_subfolders": ("HoYoPlay", "Genshin Impact"),
        "wrapper_alive_exes": ("launcher.exe", "HYP.exe", "HYPHelper.exe"),
        "common_roots": (
            r"Program Files\HoYoPlay",
            "HoYoPlay",
            r"Program Files\Genshin Impact",
            "Genshin Impact",
        ),
    },
    "honkai_star_rail": {
        "display_name": "Honkai: Star Rail",
        "watch_exe": "StarRail.exe",
        "game_exes": ("starrail.exe",),
        "launcher_exes": ("launcher.exe",),
        "unique_launcher_exes": (),
        "path_keywords": ("star rail", "starrail", "honkai"),
        "raw_names": ("", "starrail", "honkai star rail", "launcher"),
        "shipping_rel_paths": (
            "Games/StarRail.exe",
            "Star Rail Games/StarRail.exe",
            "StarRail.exe",
        ),
        "launcher_subfolders": ("HoYoPlay", "Star Rail"),
        "wrapper_alive_exes": ("launcher.exe", "HYP.exe", "HYPHelper.exe"),
        "common_roots": (
            r"Program Files\HoYoPlay",
            "HoYoPlay",
            r"Program Files\Star Rail",
        ),
    },
    "zenless_zone_zero": {
        "display_name": "Zenless Zone Zero",
        "watch_exe": "ZenlessZoneZero.exe",
        "game_exes": ("zenlesszonezero.exe",),
        "launcher_exes": ("launcher.exe",),
        "unique_launcher_exes": (),
        "path_keywords": ("zenless", "zzz"),
        "raw_names": ("", "zenlesszonezero", "zenless zone zero", "launcher"),
        "shipping_rel_paths": (
            "ZenlessZoneZero Game/ZenlessZoneZero.exe",
            "ZenlessZoneZero.exe",
        ),
        "launcher_subfolders": ("HoYoPlay", "ZenlessZoneZero"),
        "wrapper_alive_exes": ("launcher.exe", "HYP.exe", "HYPHelper.exe"),
        "common_roots": (
            r"Program Files\HoYoPlay",
            "HoYoPlay",
            r"Program Files\ZenlessZoneZero",
        ),
    },
}

STEAM_APPID_KNOWN_EXES = {
    # Valve / Source & Source 2
    "570": ("dota2.exe", ("game/bin/win64/dota2.exe", "game/bin/win32/dota2.exe")),
    "730": ("cs2.exe", ("game/bin/win64/cs2.exe",)),
    "440": ("tf_win64.exe", ("tf_win64.exe", "hl2.exe")),
    "550": ("left4dead2.exe", ("left4dead2.exe",)),
    "4000": ("gmod.exe", ("bin/win64/gmod.exe", "hl2.exe")),
    "1422450": ("deadlock.exe", ("game/bin/win64/deadlock.exe",)),
    # Rockstar Launcher-wrapped
    "271590": ("GTA5.exe", ("GTA5.exe",)),
    "3240220": ("GTA5_Enhanced.exe", ("GTA5_Enhanced.exe",)),
    "1174180": ("RDR2.exe", ("RDR2.exe",)),
    # CD Projekt RED (REDlauncher-wrapped)
    "1091500": ("Cyberpunk2077.exe", ("bin/x64/Cyberpunk2077.exe",)),
    "292030": ("witcher3.exe", ("bin/x64_dx12/witcher3.exe", "bin/x64/witcher3.exe")),
    # Larian (LariLauncher-wrapped)
    "1086940": ("bg3.exe", ("bin/bg3.exe", "bin/bg3_dx11.exe")),
    # EA App-wrapped
    "1172470": ("r5apex.exe", ("r5apex.exe", "r5apex_dx12.exe")),
    "1238810": ("bfv.exe", ("bfv.exe",)),
    "1517290": ("BF2042.exe", ("BF2042.exe",)),
    "1222670": ("TS4_x64.exe", ("Game/Bin/TS4_x64.exe", "Game/Bin/TS4_DX9_x64.exe")),
    "1172380": ("starwarsjedifallenorder.exe", ("SwGame/Binaries/Win64/starwarsjedifallenorder.exe",)),
    "1774580": ("JediSurvivor.exe", ("SwGame/Binaries/Win64/JediSurvivor.exe",)),
    # Ubisoft Connect-wrapped
    "359550": ("RainbowSix.exe", ("RainbowSix.exe", "RainbowSix_BE.exe", "RainbowSix_Vulkan.exe")),
    "2208920": ("ACValhalla.exe", ("ACValhalla.exe",)),
    "812140": ("ACOdyssey.exe", ("ACOdyssey.exe",)),
    "2369390": ("FarCry6.exe", ("bin/FarCry6.exe",)),
    # Paradox Launcher-wrapped
    "281990": ("stellaris.exe", ("stellaris.exe",)),
    "394360": ("hoi4.exe", ("hoi4.exe",)),
    "1158310": ("ck3.exe", ("binaries/ck3.exe",)),
    "236850": ("eu4.exe", ("eu4.exe",)),
    "529340": ("victoria3.exe", ("binaries/victoria3.exe",)),
    "255710": ("Cities.exe", ("Cities.exe",)),
    "949230": ("Cities2.exe", ("Cities2.exe",)),
    # 2K / Bethesda / Anti-Cheat / Multi-binary Steam titles
    "289070": ("CivilizationVI.exe", ("Base/Binaries/Win64Steam/CivilizationVI_DX12.exe", "Base/Binaries/Win64Steam/CivilizationVI.exe")),
    "268500": ("XCom2.exe", ("Binaries/Win64/XCom2.exe", "XCom2-WarOfTheChosen/Binaries/Win64/XCom2.exe")),
    "489830": ("SkyrimSE.exe", ("SkyrimSE.exe",)),
    "377160": ("Fallout4.exe", ("Fallout4.exe",)),
    "230410": ("Warframe.x64.exe", ("Warframe.x64.exe",)),
    "1085660": ("destiny2.exe", ("destiny2.exe",)),
    "578080": ("TslGame.exe", ("TslGame/Binaries/Win64/TslGame.exe",)),
    "252490": ("RustClient.exe", ("RustClient.exe",)),
    "2357570": ("Overwatch.exe", ("_retail_/Overwatch.exe",)),
    "1938090": ("cod.exe", ("cod.exe",)),
    "1245620": ("eldenring.exe", ("Game/eldenring.exe",)),
    "2358720": ("b1-Win64-Shipping.exe", ("b1/Binaries/Win64/b1-Win64-Shipping.exe",)),
    "553850": ("helldivers2.exe", ("bin/helldivers2.exe",)),
    "322170": ("GeometryDash.exe", ("GeometryDash.exe",)),
}

STEAM_APPID_WATCH_ALIASES = {
    "440": ("tf_win64.exe", "hl2.exe"),
    "4000": ("gmod.exe", "hl2.exe"),
    "1086940": ("bg3.exe", "bg3_dx11.exe"),
    "1172470": ("r5apex.exe", "r5apex_dx12.exe"),
    "1222670": ("TS4_x64.exe", "TS4_DX9_x64.exe"),
    "359550": ("RainbowSix.exe", "RainbowSix_BE.exe", "RainbowSix_Vulkan.exe"),
    "289070": ("CivilizationVI.exe", "CivilizationVI_DX12.exe"),
}

SYSTEM_ICON_DLLS = frozenset({
    "shell32.dll", "imageres.dll", "ddores.dll", "url.dll",
    "moricons.dll", "pifmgr.dll", "explorer.exe", "mmc.exe",
    "ieframe.dll", "comctl32.dll",
})

NON_GAME_DESKTOP_NAMES = frozenset({
    "google chrome", "chrome", "microsoft edge", "edge", "firefox", "mozilla firefox",
    "brave", "opera", "opera gx", "vivaldi", "arc", "discord", "spotify", "telegram",
    "whatsapp", "slack", "zoom", "microsoft teams", "teams", "skype", "obs studio", "obs",
    "vlc", "vlc media player", "visual studio code", "vs code", "visual studio",
    "pycharm", "intellij", "notepad++", "notepad", "sublime text", "word", "excel",
    "powerpoint", "outlook", "onenote", "libreoffice", "acrobat", "adobe acrobat",
    "photoshop", "adobe photoshop", "premiere pro", "after effects", "illustrator",
    "blender", "gimp", "audacity", "7-zip", "winrar", "putty", "winscp", "filezilla",
    "git bash", "github desktop", "docker desktop", "powershell", "windows terminal",
    "command prompt", "task manager", "control panel", "this pc", "recycle bin",
    "steam", "epic games launcher", "riot client", "battle.net", "ea", "ea app",
    "ubisoft connect", "gog galaxy", "playnite", "xbox", "nvidia app", "geforce experience",
    "amd software", "msi afterburner", "rtss", "hwinfo", "cpu-z", "gpu-z", "ccleaner",
    "malwarebytes", "anydesk", "teamviewer", "parsec", "voicemeeter", "razer synapse",
    "logitech g hub", "icue", "armoury crate", "gamesbai launcher", "gamesbailauncher",
    "mygamelauncher", "onedrive", "dropbox", "google drive", "qbittorrent", "utorrent",
    "winamp", "itunes", "handbrake", "rufus", "everything", "sharex", "snipping tool",
})

NON_GAME_DESKTOP_EXES = frozenset({
    "chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe", "vivaldi.exe",
    "discord.exe", "update.exe", "spotify.exe", "telegram.exe", "slack.exe", "zoom.exe",
    "teams.exe", "ms-teams.exe", "obs64.exe", "obs32.exe", "vlc.exe", "code.exe",
    "devenv.exe", "notepad++.exe", "notepad.exe", "winword.exe", "excel.exe",
    "powerpnt.exe", "outlook.exe", "acrord32.exe", "acrobat.exe", "photoshop.exe",
    "blender.exe", "7zfm.exe", "winrar.exe", "putty.exe", "cmd.exe", "powershell.exe",
    "pwsh.exe", "wt.exe", "explorer.exe", "steam.exe", "epicgameslauncher.exe",
    "battle.net.exe", "eadesktop.exe", "upc.exe", "galaxyclient.exe", "onedrive.exe",
    "gamesbailauncher.exe", "msiafterburner.exe", "cpuz.exe", "gpuz.exe", "anydesk.exe",
    "teamviewer.exe", "qbittorrent.exe", "sharex.exe", "nvidia app.exe", "nvcontainer.exe",
})

GAME_PATH_HINTS = (
    "/steamapps/common/", "/riot games/", "/epic games/", "/gog games/",
    "/gog galaxy/games/", "/ubisoft game launcher/games/", "/ea games/",
    "/origin games/", "/xboxgames/", "/windowsapps/", "/hoyoverse/",
    "/mihoyo/", "/hoyoplay/", "/wuthering waves/", "/silver palace/",
    "/silverpalacelauncherglobal/", "/gryphlink/", "/games/", "/binaries/win64/",
    "/binaries/win32/", "/itch/apps/", "/minecraft", "/roblox",
)

GAME_ENGINE_MARKERS = frozenset({
    "unityplayer.dll", "gameassembly.dll", "steam_api.dll", "steam_api64.dll",
    "steam_appid.txt", "eossdk-win64-shipping.dll", "eossdk-win32-shipping.dll",
    "fmod.dll", "fmod64.dll", "fmodstudio.dll", "sdl2.dll", "bink2w64.dll",
    "binkw64.dll", "nvngx_dlss.dll", "openal32.dll", "xinput1_3.dll",
    "oo2core_8_win64.dll", "oo2core_9_win64.dll", "physx3_x64.dll",
    "amd_ags_x64.dll", "libgodot.dll", "nw.dll",
})

WRAPPER_HELPER_EXES = frozenset({
    "cefsharp.browsersubprocess.exe", "qtwebengineprocess.exe", "msedgewebview2.exe",
    "crashpad_handler.exe", "unitycrashhandler64.exe", "unitycrashhandler32.exe",
    "crashreportclient.exe", "ue4prereqsetup_x64.exe", "easyanticheat.exe",
    "easyanticheat_eos.exe", "beservice.exe", "bedaisy.sys", "vgc.exe", "vgtray.exe",
    "riotclientux.exe", "riotclientuxrender.exe", "riotclientcrashhandler.exe",
    "steamwebhelper.exe", "steamservice.exe", "epicwebhelper.exe", "eosoverlayrenderer-win64-shipping.exe",
    "eaconnect_microsoft.exe", "eabackgroundservice.exe", "upc.exe", "ubisoftgamelauncher.exe",
    "zfgamebrowser.exe", "hyphelper.exe", "hyplauncher.exe", "werfault.exe", "wermgr.exe",
    "dllhost.exe", "rundll32.exe", "regsvr32.exe", "msiexec.exe", "sc.exe", "net.exe",
    "taskkill.exe", "tasklist.exe", "wmic.exe", "timeout.exe", "ping.exe", "certutil.exe",
    "conhost.exe", "openconsole.exe", "dxdiag.exe", "backgroundtaskhost.exe",
    "wevtutil.exe", "cmd.exe", "powershell.exe", "pwsh.exe",
})

WRAPPER_HELPER_KEYWORDS = (
    "crashhandler", "crashpad", "crashreport", "webhelper", "webview", "browser",
    "cefsharp", "qtwebengine", "updater", "patcher", "bootstrap", "prereq", "redist",
    "unins", "setup", "anticheat", "battleye", "easyanticheat", "vanguard", "overlay",
    "telemetry", "report", "elevation", "helper", "service", "daemon", "tray",
)

IGNORE_EXE_KEYWORDS = (
    "unins", "setup", "redist", "vcredist", "dxsetup", "crash",
    "helper", "updater", "report", "prereq", "benchmark", "config",
    "unitycrashhandler", "easyanticheat", "battleye", "crashpad",
    "ue4prereq", "ueprereq", "cleanup", "activation", "ealink",
    "webview2", "directx", "dotnet",
)

THEMES = {
    "green":  {"label": "Green",  "accent": "#10b981", "btn": "#34d399", "bg": "#090f0d", "card": "#111c18", "soft": "rgba(16, 185, 129, 42)",  "glow": "#059669", "swatch": ("#34d399", "#059669")},
    "purple": {"label": "Purple", "accent": "#a855f7", "btn": "#b482ff", "bg": "#0b0b13", "card": "#151422", "soft": "rgba(168, 85, 247, 42)",  "glow": "#7c3aed", "swatch": ("#38bdf8", "#a855f7")},
    "blue":   {"label": "Blue",   "accent": "#3b82f6", "btn": "#60a5fa", "bg": "#090d16", "card": "#111827", "soft": "rgba(59, 130, 246, 42)",  "glow": "#2563eb", "swatch": ("#60a5fa", "#2563eb")},
    "red":    {"label": "Red",    "accent": "#ef4444", "btn": "#f87171", "bg": "#13090b", "card": "#211216", "soft": "rgba(239, 68, 68, 42)",   "glow": "#dc2626", "swatch": ("#fb7185", "#dc2626")},
    "gold":   {"label": "Gold",   "accent": "#f59e0b", "btn": "#fbbf24", "bg": "#120f08", "card": "#1f1a10", "soft": "rgba(245, 158, 11, 42)",  "glow": "#d97706", "swatch": ("#fde047", "#d97706")},
    "custom": {"label": "Custom", "accent": "#ec4899", "btn": "#f472b6", "bg": "#0e0a14", "card": "#191324", "soft": "rgba(236, 72, 153, 42)",  "glow": "#db2777", "swatch": ("#f472b6", "#8b5cf6")},
}

SVG_ICONS = {
    "grid": '<svg viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round"><rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/></svg>',
    "star": '<svg viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="2" stroke-linejoin="round"><polygon points="12 2 15.1 8.3 22 9.3 17 14.1 18.2 21 12 17.8 5.8 21 7 14.1 2 9.3 8.9 8.3 12 2"/></svg>',
    "star_fill": '<svg viewBox="0 0 24 24" fill="{c}" stroke="{c}" stroke-width="2" stroke-linejoin="round"><polygon points="12 2 15.1 8.3 22 9.3 17 14.1 18.2 21 12 17.8 5.8 21 7 14.1 2 9.3 8.9 8.3 12 2"/></svg>',
    "clock": '<svg viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="9"/><polyline points="12 7 12 12 15.5 14"/></svg>',
    "hourglass": '<svg viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 3h14"/><path d="M5 21h14"/><path d="M7 3v4l5 5 5-5V3"/><path d="M7 21v-4l5-5 5 5v4"/></svg>',
    "eye_off": '<svg viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round"><path d="M17.9 17.9A10.1 10.1 0 0 1 12 20c-7 0-10-8-10-8a18.5 18.5 0 0 1 5.1-5.9"/><path d="M9.9 4.2A9.1 9.1 0 0 1 12 4c7 0 10 8 10 8a18.5 18.5 0 0 1-2.2 3.2"/><line x1="2" y1="2" x2="22" y2="22"/></svg>',
    "plus": '<svg viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="2.2" stroke-linecap="round"><line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/></svg>',
    "steam": '<svg viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="9"/><circle cx="14.5" cy="9.5" r="2.2"/><circle cx="9" cy="15" r="1.8"/><line x1="12.8" y1="11.2" x2="10.4" y2="13.6"/></svg>',
    "folder": '<svg viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="2" stroke-linejoin="round"><path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/></svg>',
    "chart": '<svg viewBox="0 0 24 24" fill="{c}"><rect x="4" y="13" width="3.5" height="7" rx="1"/><rect x="10.2" y="9" width="3.5" height="11" rx="1"/><rect x="16.5" y="4" width="3.5" height="16" rx="1"/></svg>',
    "dice": '<svg viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="2"><rect x="4" y="4" width="16" height="16" rx="3"/><circle cx="9" cy="9" r="1.2" fill="{c}"/><circle cx="15" cy="15" r="1.2" fill="{c}"/><circle cx="15" cy="9" r="1.2" fill="{c}"/><circle cx="9" cy="15" r="1.2" fill="{c}"/></svg>',
    "help": '<svg viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><path d="M9.2 9.2a3 3 0 0 1 5.6 1.2c0 1.8-2.3 2.2-2.8 3.1"/><circle cx="12" cy="17.2" r="0.8" fill="{c}"/></svg>',
    "info": '<svg viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="9"/><line x1="12" y1="16" x2="12" y2="12"/><circle cx="12" cy="8" r="0.8" fill="{c}"/></svg>',
    "settings": '<svg viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg>',
    "search": '<svg viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round"><circle cx="11" cy="11" r="7"/><line x1="20" y1="20" x2="16.2" y2="16.2"/></svg>',
    "list": '<svg viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round"><line x1="8" y1="6" x2="20" y2="6"/><line x1="8" y1="12" x2="20" y2="12"/><line x1="8" y1="18" x2="20" y2="18"/><circle cx="4" cy="6" r="1" fill="{c}"/><circle cx="4" cy="12" r="1" fill="{c}"/><circle cx="4" cy="18" r="1" fill="{c}"/></svg>',
    "refresh": '<svg viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round"><path d="M20 12a8 8 0 1 1-2.3-5.7"/><polyline points="20 4 20 10 14 10"/></svg>',
    "trophy": '<svg viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M6 9H4a2 2 0 0 1-2-2V5h4"/><path d="M18 9h2a2 2 0 0 0 2-2V5h-4"/><path d="M6 4h12v6a6 6 0 0 1-12 0V4z"/><line x1="12" y1="16" x2="12" y2="20"/><line x1="8" y1="20" x2="16" y2="20"/></svg>',
    "win_min": '<svg viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round"><line x1="5" y1="12" x2="19" y2="12"/></svg>',
    "win_max": '<svg viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="2"><rect x="5" y="5" width="14" height="14" rx="2"/></svg>',
    "win_restore": '<svg viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="2"><rect x="4" y="8" width="12" height="12" rx="1.5"/><path d="M8 8V5.5A1.5 1.5 0 0 1 9.5 4H18.5A1.5 1.5 0 0 1 20 5.5V14.5A1.5 1.5 0 0 1 18.5 16H16"/></svg>',
    "win_close": '<svg viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="2.1" stroke-linecap="round"><line x1="6" y1="6" x2="18" y2="18"/><line x1="18" y1="6" x2="6" y2="18"/></svg>',
    "gamepad": '<svg viewBox="0 0 48 32" fill="none"><rect x="3" y="4" width="42" height="24" rx="12" stroke="{c}" stroke-width="3.2"/><line x1="15" y1="11.5" x2="15" y2="20.5" stroke="{c}" stroke-width="3" stroke-linecap="round"/><line x1="10.5" y1="16" x2="19.5" y2="16" stroke="{c}" stroke-width="3" stroke-linecap="round"/><circle cx="33" cy="13.5" r="2.1" fill="{c}"/><circle cx="38" cy="18" r="2.1" fill="{c}"/></svg>',
    "user": '<svg viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>',
    "aspect_landscape": '<svg viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="2.5" y="5.5" width="19" height="13" rx="2.5"/></svg>',
    "aspect_portrait": '<svg viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="5.5" y="2.5" width="13" height="19" rx="2.5"/></svg>',
    "aspect_square": '<svg viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="4" y="4" width="16" height="16" rx="2.5"/></svg>',
    "desktop": '<svg viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="2.5" y="3.5" width="19" height="13" rx="2"/><line x1="8" y1="20.5" x2="16" y2="20.5"/><line x1="12" y1="16.5" x2="12" y2="20.5"/></svg>',
    "storage": '<svg viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="16" rx="2.5"/><line x1="3" y1="14" x2="21" y2="14"/><circle cx="7.5" cy="17" r="1" fill="{c}"/><line x1="12" y1="17" x2="17" y2="17"/></svg>',
    "store": '<svg viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 9l1.5-5h15L21 9"/><path d="M3 9a3 3 0 0 0 6 0 3 3 0 0 0 6 0 3 3 0 0 0 6 0"/><path d="M5 12v8h14v-8"/><path d="M10 20v-5h4v5"/></svg>',
    "brand_pad": '<svg viewBox="0 0 48 32" fill="none"><rect x="3" y="4" width="42" height="24" rx="12" fill="#ffffff"/><line x1="15" y1="11" x2="15" y2="21" stroke="#181828" stroke-width="3" stroke-linecap="round"/><line x1="10" y1="16" x2="20" y2="16" stroke="#181828" stroke-width="3" stroke-linecap="round"/><circle cx="32" cy="13" r="2.2" fill="#a855f7"/><circle cx="37" cy="17.5" r="2.2" fill="#14b8a6"/></svg>',
    "store_steam": '<svg viewBox="0 0 24 24" fill="{c}"><path fill-rule="evenodd" d="M12 2a10 10 0 0 0-9.9 8.6l5.4 2.2a2.9 2.9 0 0 1 1.7-.4l2.4-3.5v-.1a3.8 3.8 0 1 1 3.8 3.8h-.1l-3.4 2.4a2.9 2.9 0 0 1-5.6 1.2L2.5 14.7A10 10 0 1 0 12 2zm3.4 4.7a2.1 2.1 0 1 0 0 4.2 2.1 2.1 0 0 0 0-4.2zm-6.1 7.1a1.7 1.7 0 1 0 0 3.4 1.7 1.7 0 0 0 0-3.4z"/></svg>',
    "store_epic": '<svg viewBox="0 0 24 24" fill="{c}"><path fill-rule="evenodd" d="M4.5 2.5h15v13.2L12 21.5l-7.5-5.8V2.5zm4.2 4.2v9.1h6.8v-2.1h-4.4v-1.5h3.8v-2h-3.8V8.8h4.4V6.7H8.7z"/></svg>',
    "store_gog": '<svg viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="4" width="20" height="16" rx="4" stroke-width="1.6"/><path d="M7.6 9.5H5.8a1.3 1.3 0 0 0-1.3 1.3v2.4a1.3 1.3 0 0 0 1.3 1.3h1.8v-2.2H6.4"/><rect x="10.2" y="9.5" width="3.6" height="5" rx="1.4"/><path d="M19.5 9.5h-1.8a1.3 1.3 0 0 0-1.3 1.3v2.4a1.3 1.3 0 0 0 1.3 1.3h1.8v-2.2h-1.2"/></svg>',
    "store_riot": '<svg viewBox="0 0 24 24" fill="{c}"><path d="M12.6 3.2L3 7.6l2.4 9.2h2.2l-.7-6.1.9-.4 1.5 6.5h2.4l-.4-7.5.9-.4 1.1 7.9h2.5l.1-8.8.9-.4.5 9.2h2.6L21 6.7 12.6 3.2zM6.8 18.6l.6 2.2 11.4 1.2.4-2.4-12.4-1z"/></svg>',
    "store_xbox": '<svg viewBox="0 0 24 24" fill="{c}"><path fill-rule="evenodd" d="M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20zm-5.2 4.1c1.7.7 3.7 2 5.2 3.7 1.5-1.7 3.5-3 5.2-3.7a8 8 0 0 0-10.4 0zm11.8 1.4c-1.8 1.2-3.6 2.9-4.9 4.7 1.8 2.1 3.5 4.4 4.3 6.2a8 8 0 0 0 .6-10.9zm-13.2 0a8 8 0 0 0 .6 10.9c.8-1.8 2.5-4.1 4.3-6.2-1.3-1.8-3.1-3.5-4.9-4.7zm6.6 6.4c-1.7 1.7-3.3 3.6-4.2 5.2a8 8 0 0 0 8.4 0c-.9-1.6-2.5-3.5-4.2-5.2z"/></svg>',
    "store_ubisoft": '<svg viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round"><path d="M12 3a9 9 0 1 1-7.8 4.5"/><path d="M12 6.8a5.2 5.2 0 1 1-4.6 7.6"/><circle cx="12" cy="12" r="2.1" fill="{c}" stroke="none"/></svg>',
    "store_ea": '<svg viewBox="0 0 24 24" fill="{c}"><path d="M2.5 8.5h8.2l-1.1 2.1H5.1l-.7 1.3h4.2l-1 2H3.4l-.8 1.5h6.1l-1.1 2.1H.4l2.1-9zm11.2 0h3.1l4.8 9h-2.8l-.9-1.8h-4.6l-.9 1.8h-2.7l4-9zm1.5 2.7l-1.3 2.5h2.6l-1.3-2.5z"/></svg>',
    "store_battlenet": '<svg viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="1.8" stroke-linecap="round"><ellipse cx="12" cy="12" rx="9" ry="4.2" transform="rotate(30 12 12)"/><ellipse cx="12" cy="12" rx="9" ry="4.2" transform="rotate(-30 12 12)"/><ellipse cx="12" cy="12" rx="9" ry="4.2" transform="rotate(90 12 12)"/><circle cx="12" cy="12" r="2.2" fill="{c}" stroke="none"/></svg>',
    "store_local": '<svg viewBox="0 0 24 24" fill="{c}"><path fill-rule="evenodd" d="M4 4h16a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2h-6.5v1.6h3a1 1 0 1 1 0 2h-9a1 1 0 1 1 0-2h3V18H4a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2zm.5 2.5v9h15v-9h-15z"/></svg>',
    "merge": '<svg viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="6" cy="6" r="2.5"/><circle cx="18" cy="6" r="2.5"/><circle cx="12" cy="18" r="2.5"/><path d="M6 8.5v2a4 4 0 0 0 6 3.5"/><path d="M18 8.5v2a4 4 0 0 1-6 3.5v1.5"/></svg>',
}

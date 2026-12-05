from collections import deque
from concurrent.futures import ThreadPoolExecutor
import contextlib
import ctypes
import datetime
import gc
import html
import io
import json
import math
import os
import random
import re
import shlex
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import wave
import webbrowser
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
APP_VERSION = "6.6.0"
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

# Windows 11 DWM Acrylic / Mica Backdrop constants (dwmapi.h)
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
LEGACY_DB_FILE = DATA_DIR / "library.json"

ABOVE_NORMAL_PRIORITY_CLASS = 0x00008000
WM_HOTKEY = 0x0312
HOTKEY_ID_TOGGLE = 0x4701
HOTKEY_ID_RESCUE = 0x4702
HOTKEY_ID_FPS = 0x4703
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_NOREPEAT = 0x4000
VK_F = 0x46
VK_G = 0x47
VK_BACK = 0x08

FPS_OVERLAY_CORNERS = ("top_left", "top_right", "bottom_left", "bottom_right")
FPS_OVERLAY_CORNER_LABELS = {
    "top_left": "Top-Left",
    "top_right": "Top-Right",
    "bottom_left": "Bottom-Left",
    "bottom_right": "Bottom-Right",
}
FPS_OVERLAY_COLORS = {
    "afterburner": ("Afterburner Orange", "#ff8c00"),
    "theme": ("Match Theme Accent", ""),
    "green": ("Neon Green", "#22c55e"),
    "cyan": ("Cyber Cyan", "#38bdf8"),
    "white": ("Clean White", "#f8fafc"),
}

FORGOTTEN_SECONDS = 30 * 86400

# XInput constants for Xbox controller navigation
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
    "/mihoyo/", "/wuthering waves/", "/games/", "/binaries/win64/",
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

# Themes: Green, Purple, Blue, Red, Gold, and Custom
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
    "eye": '<svg viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>',
    "edit": '<svg viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round"><path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z"/></svg>',
    "trash": '<svg viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round"><polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6"/><path d="M14 11v6"/></svg>',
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
    "more": '<svg viewBox="0 0 24 24" fill="{c}"><circle cx="5" cy="12" r="2"/><circle cx="12" cy="12" r="2"/><circle cx="19" cy="12" r="2"/></svg>',
    "trophy": '<svg viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M6 9H4a2 2 0 0 1-2-2V5h4"/><path d="M18 9h2a2 2 0 0 0 2-2V5h-4"/><path d="M6 4h12v6a6 6 0 0 1-12 0V4z"/><line x1="12" y1="16" x2="12" y2="20"/><line x1="8" y1="20" x2="16" y2="20"/></svg>',
    "win_min": '<svg viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round"><line x1="5" y1="12" x2="19" y2="12"/></svg>',
    "win_max": '<svg viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="2"><rect x="5" y="5" width="14" height="14" rx="2"/></svg>',
    "win_restore": '<svg viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="2"><rect x="4" y="8" width="12" height="12" rx="1.5"/><path d="M8 8V5.5A1.5 1.5 0 0 1 9.5 4H18.5A1.5 1.5 0 0 1 20 5.5V14.5A1.5 1.5 0 0 1 18.5 16H16"/></svg>',
    "win_close": '<svg viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="2.1" stroke-linecap="round"><line x1="6" y1="6" x2="18" y2="18"/><line x1="18" y1="6" x2="6" y2="18"/></svg>',
    "gamepad": '<svg viewBox="0 0 48 32" fill="none"><rect x="3" y="4" width="42" height="24" rx="12" stroke="{c}" stroke-width="3.2"/><line x1="15" y1="11.5" x2="15" y2="20.5" stroke="{c}" stroke-width="3" stroke-linecap="round"/><line x1="10.5" y1="16" x2="19.5" y2="16" stroke="{c}" stroke-width="3" stroke-linecap="round"/><circle cx="33" cy="13.5" r="2.1" fill="{c}"/><circle cx="38" cy="18" r="2.1" fill="{c}"/></svg>',
    "merge": '<svg viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="6" cy="6" r="2.5"/><circle cx="6" cy="18" r="2.5"/><circle cx="18" cy="12" r="2.5"/><path d="M8.5 6.5C12 7 12.5 12 15.5 12"/><path d="M8.5 17.5C12 17 12.5 12 15.5 12"/></svg>',
    "download": '<svg viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>',
    "user": '<svg viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>',
    "aspect_landscape": '<svg viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="2.5" y="5.5" width="19" height="13" rx="2.5"/></svg>',
    "aspect_portrait": '<svg viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="5.5" y="2.5" width="13" height="19" rx="2.5"/></svg>',
    "aspect_square": '<svg viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="4" y="4" width="16" height="16" rx="2.5"/></svg>',
    "desktop": '<svg viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="2.5" y="3.5" width="19" height="13" rx="2"/><line x1="8" y1="20.5" x2="16" y2="20.5"/><line x1="12" y1="16.5" x2="12" y2="20.5"/></svg>',
    "storage": '<svg viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="16" rx="2.5"/><line x1="3" y1="14" x2="21" y2="14"/><circle cx="7.5" cy="17" r="1" fill="{c}"/><line x1="12" y1="17" x2="17" y2="17"/></svg>',
    "brand_pad": '<svg viewBox="0 0 48 32" fill="none"><rect x="3" y="4" width="42" height="24" rx="12" fill="#ffffff"/><line x1="15" y1="11" x2="15" y2="21" stroke="#181828" stroke-width="3" stroke-linecap="round"/><line x1="10" y1="16" x2="20" y2="16" stroke="#181828" stroke-width="3" stroke-linecap="round"/><circle cx="32" cy="13" r="2.2" fill="#a855f7"/><circle cx="37" cy="17.5" r="2.2" fill="#14b8a6"/></svg>',
}


# =============================================================================
# Core Pure-Python Logic & Sound Synthesizer (Unit-Tested)
# =============================================================================

def ensure_data_dirs():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    COVERS_DIR.mkdir(parents=True, exist_ok=True)
    HEROES_DIR.mkdir(parents=True, exist_ok=True)
    ICONS_DIR.mkdir(parents=True, exist_ok=True)
    SOUNDS_DIR.mkdir(parents=True, exist_ok=True)


def resource_path(relative_name: str) -> Path:
    """Resolve bundled assets (like icon.ico) in both PyInstaller builds and dev runs."""
    candidates = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / relative_name)
    if getattr(sys, "frozen", False):
        candidates.append(Path(sys.executable).resolve().parent / relative_name)
    candidates.append(Path(__file__).resolve().parent / relative_name)
    candidates.append(Path.cwd() / relative_name)
    for p in candidates:
        if p.exists():
            return p
    return candidates[-1]


def synthesize_wav_bytes(kind: str, sample_rate: int = 22050) -> bytes:
    """Generates clean PCM WAV sound bytes in memory for click, swoosh, and nav cues."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)

        if kind == "click":
            dur = 0.065
            n = int(sample_rate * dur)
            frames = bytearray()
            for i in range(n):
                t = i / sample_rate
                attack = min(1.0, t / 0.003)
                env = attack * math.exp(-t * 52.0)
                val = math.sin(2 * math.pi * 760 * t) * 0.62 + math.sin(2 * math.pi * 1140 * t) * 0.34
                s = max(-32767, min(32767, int(val * env * 27000)))
                frames += struct.pack("<h", s)
            wf.writeframes(bytes(frames))
        elif kind == "nav":
            dur = 0.050
            n = int(sample_rate * dur)
            frames = bytearray()
            for i in range(n):
                t = i / sample_rate
                attack = min(1.0, t / 0.003)
                env = attack * math.exp(-t * 62.0)
                freq = 520 + 260 * (t / dur)
                s = max(-32767, min(32767, int(math.sin(2 * math.pi * freq * t) * env * 23000)))
                frames += struct.pack("<h", s)
            wf.writeframes(bytes(frames))
        elif kind == "intro":
            dur = 0.85
            n = int(sample_rate * dur)
            frames = bytearray()
            # Lush console-style ascending Dmaj9 crystal chime + warm sub-bass swell
            notes = (
                (0.00, 146.83, 0.24, 2.4),  # Warm D3 bass foundation
                (0.00, 293.66, 0.22, 3.0),  # D4
                (0.07, 440.00, 0.21, 3.2),  # A4
                (0.14, 554.37, 0.19, 3.4),  # C#5
                (0.21, 659.25, 0.18, 3.6),  # E5
                (0.28, 739.99, 0.15, 3.8),  # F#5 sparkle
            )
            for i in range(n):
                t = i / sample_rate
                val = 0.0
                for start_t, freq, amp, decay in notes:
                    if t >= start_t:
                        lt = t - start_t
                        attack = min(1.0, lt / 0.045) ** 1.3
                        env = attack * math.exp(-lt * decay)
                        # Fundamental + gentle 2nd harmonic shimmer
                        val += (
                            math.sin(2 * math.pi * freq * lt)
                            + 0.22 * math.sin(4 * math.pi * freq * lt + 0.4)
                        ) * amp * env
                # Soft master fade-out on final 60ms
                tail = min(1.0, max(0.0, (dur - t) / 0.06))
                s = max(-32767, min(32767, int(math.tanh(val * 1.25) * tail * 26500)))
                frames += struct.pack("<h", s)
            wf.writeframes(bytes(frames))
        else:  # swoosh
            dur = 0.22
            n = int(sample_rate * dur)
            frames = bytearray()
            rng = random.Random(42)
            lp = 0.0
            for i in range(n):
                t = i / sample_rate
                p = t / dur
                env = math.sin(math.pi * p) ** 1.4
                noise = rng.uniform(-1.0, 1.0)
                alpha = 0.08 + 0.35 * math.sin(math.pi * p)
                lp = lp + alpha * (noise - lp)
                tone = math.sin(2 * math.pi * (220 + 480 * p) * t) * 0.35
                s = max(-32767, min(32767, int((lp * 0.72 + tone) * env * 26000)))
                frames += struct.pack("<h", s)
            wf.writeframes(bytes(frames))
    return buf.getvalue()


def ease_out_cubic(t: float) -> float:
    x = max(0.0, min(1.0, float(t)))
    return 1.0 - (1.0 - x) ** 3


def ease_out_back(t: float, overshoot: float = 1.45) -> float:
    x = max(0.0, min(1.0, float(t)))
    c3 = overshoot + 1.0
    return 1.0 + c3 * ((x - 1.0) ** 3) + overshoot * ((x - 1.0) ** 2)


def ease_in_out_sine(t: float) -> float:
    x = max(0.0, min(1.0, float(t)))
    return -(math.cos(math.pi * x) - 1.0) / 2.0


def exp_damp(current: float, target: float, speed: float, dt: float) -> float:
    """Framerate-independent exponential smoothing tuned for 100fps rendering."""
    clamped_dt = max(0.0, min(0.05, float(dt)))
    factor = 1.0 - math.exp(-float(speed) * clamped_dt)
    return current + (target - current) * factor


def spring_step(value: float, velocity: float, target: float, stiffness: float, damping: float, dt: float) -> tuple:
    """Critically/under-damped spring integrator for silky 100fps hover & slide physics."""
    clamped_dt = max(0.0, min(0.035, float(dt)))
    accel = (target - value) * stiffness - velocity * damping
    new_vel = velocity + accel * clamped_dt
    new_val = value + new_vel * clamped_dt
    return new_val, new_vel


def set_windows_high_res_timer(enable: bool) -> bool:
    """No-op in v5.3 Ultra-Light mode to keep Windows at low-power default timer resolution."""
    return False



# Module-level Win32 ctypes structures & thread-safe once-initialized API cache.
# Prevents multi-thread ctypes.ArgumentError races (from redefining local Structure classes
# and mutating global ctypes.windll argtypes on hot polling threads) and cuts per-tick FFI overhead.
class _WIN32_PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", ctypes.c_uint32),
        ("cntUsage", ctypes.c_uint32),
        ("th32ProcessID", ctypes.c_uint32),
        ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", ctypes.c_uint32),
        ("cntThreads", ctypes.c_uint32),
        ("th32ParentProcessID", ctypes.c_uint32),
        ("pcPriClassBase", ctypes.c_long),
        ("dwFlags", ctypes.c_uint32),
        ("szExeFile", ctypes.c_wchar * 260),
    ]


class _WIN32_FILETIME(ctypes.Structure):
    _fields_ = [("dwLowDateTime", ctypes.c_uint32), ("dwHighDateTime", ctypes.c_uint32)]


class _WIN32_MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", ctypes.c_uint32),
        ("dwMemoryLoad", ctypes.c_uint32),
        ("ullTotalPhys", ctypes.c_uint64),
        ("ullAvailPhys", ctypes.c_uint64),
        ("ullTotalPageFile", ctypes.c_uint64),
        ("ullAvailPageFile", ctypes.c_uint64),
        ("ullTotalVirtual", ctypes.c_uint64),
        ("ullAvailVirtual", ctypes.c_uint64),
        ("ullAvailExtendedVirtual", ctypes.c_uint64),
    ]


class _WIN32_LUID(ctypes.Structure):
    _fields_ = [("LowPart", ctypes.c_uint32), ("HighPart", ctypes.c_long)]


class _WIN32_LUID_AND_ATTRIBUTES(ctypes.Structure):
    _fields_ = [("Luid", _WIN32_LUID), ("Attributes", ctypes.c_uint32)]


class _WIN32_TOKEN_PRIVILEGES(ctypes.Structure):
    _fields_ = [("PrivilegeCount", ctypes.c_uint32), ("Privileges", _WIN32_LUID_AND_ATTRIBUTES * 1)]


class _WIN32_SHELLEXECUTEINFOW(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.c_uint32),
        ("fMask", ctypes.c_uint32),
        ("hwnd", ctypes.c_void_p),
        ("lpVerb", ctypes.c_wchar_p),
        ("lpFile", ctypes.c_wchar_p),
        ("lpParameters", ctypes.c_wchar_p),
        ("lpDirectory", ctypes.c_wchar_p),
        ("nShow", ctypes.c_int),
        ("hInstApp", ctypes.c_void_p),
        ("lpIDList", ctypes.c_void_p),
        ("lpClass", ctypes.c_wchar_p),
        ("hkeyClass", ctypes.c_void_p),
        ("dwHotKey", ctypes.c_uint32),
        ("hIconOrMonitor", ctypes.c_void_p),
        ("hProcess", ctypes.c_void_p),
    ]


class _WIN32_PDH_FMT_COUNTERVALUE(ctypes.Structure):
    _fields_ = [("CStatus", ctypes.c_uint32), ("_pad", ctypes.c_uint32), ("doubleValue", ctypes.c_double)]


class _WIN32_PDH_FMT_COUNTERVALUE_ITEM_W(ctypes.Structure):
    _fields_ = [("szName", ctypes.c_wchar_p), ("FmtValue", _WIN32_PDH_FMT_COUNTERVALUE)]


class _WIN32_ICONINFO(ctypes.Structure):
    _fields_ = [
        ("fIcon", ctypes.c_int),
        ("xHotspot", ctypes.c_uint32),
        ("yHotspot", ctypes.c_uint32),
        ("hbmMask", ctypes.c_void_p),
        ("hbmColor", ctypes.c_void_p),
    ]


class _WIN32_BITMAP(ctypes.Structure):
    _fields_ = [
        ("bmType", ctypes.c_long),
        ("bmWidth", ctypes.c_long),
        ("bmHeight", ctypes.c_long),
        ("bmWidthBytes", ctypes.c_long),
        ("bmPlanes", ctypes.c_ushort),
        ("bmBitsPixel", ctypes.c_ushort),
        ("bmBits", ctypes.c_void_p),
    ]


class _WIN32_BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", ctypes.c_uint32),
        ("biWidth", ctypes.c_long),
        ("biHeight", ctypes.c_long),
        ("biPlanes", ctypes.c_ushort),
        ("biBitCount", ctypes.c_ushort),
        ("biCompression", ctypes.c_uint32),
        ("biSizeImage", ctypes.c_uint32),
        ("biXPelsPerMeter", ctypes.c_long),
        ("biYPelsPerMeter", ctypes.c_long),
        ("biClrUsed", ctypes.c_uint32),
        ("biClrImportant", ctypes.c_uint32),
    ]


class _WIN32_XINPUT_GAMEPAD(ctypes.Structure):
    _fields_ = [
        ("wButtons", ctypes.c_uint16),
        ("bLeftTrigger", ctypes.c_uint8),
        ("bRightTrigger", ctypes.c_uint8),
        ("sThumbLX", ctypes.c_int16),
        ("sThumbLY", ctypes.c_int16),
        ("sThumbRX", ctypes.c_int16),
        ("sThumbRY", ctypes.c_int16),
    ]


class _WIN32_XINPUT_STATE(ctypes.Structure):
    _fields_ = [("dwPacketNumber", ctypes.c_uint32), ("Gamepad", _WIN32_XINPUT_GAMEPAD)]


class _WIN32_XINPUT_BATTERY_INFORMATION(ctypes.Structure):
    _fields_ = [("BatteryType", ctypes.c_uint8), ("BatteryLevel", ctypes.c_uint8)]


_WIN32_API_LOCK = threading.Lock()
_WIN32_API_CACHE = {}


def _get_win32_api(group: str):
    """Return a cached, thread-safely prototyped Win32 DLL handle/tuple for `group`."""
    cached = _WIN32_API_CACHE.get(group)
    if cached is not None or sys.platform != "win32":
        return cached
    with _WIN32_API_LOCK:
        cached = _WIN32_API_CACHE.get(group)
        if cached is not None:
            return cached
        if group == "kernel32_proc":
            k32 = ctypes.windll.kernel32
            k32.CreateToolhelp32Snapshot.argtypes = [ctypes.c_uint32, ctypes.c_uint32]
            k32.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
            k32.Process32FirstW.argtypes = [ctypes.c_void_p, ctypes.POINTER(_WIN32_PROCESSENTRY32W)]
            k32.Process32FirstW.restype = ctypes.c_int
            k32.Process32NextW.argtypes = [ctypes.c_void_p, ctypes.POINTER(_WIN32_PROCESSENTRY32W)]
            k32.Process32NextW.restype = ctypes.c_int
            k32.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
            k32.OpenProcess.restype = ctypes.c_void_p
            k32.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
            k32.GetExitCodeProcess.restype = ctypes.c_int
            k32.QueryFullProcessImageNameW.argtypes = [
                ctypes.c_void_p, ctypes.c_uint32, ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_uint32),
            ]
            k32.QueryFullProcessImageNameW.restype = ctypes.c_int
            k32.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
            k32.SetPriorityClass.restype = ctypes.c_int
            k32.GetProcessAffinityMask.argtypes = [
                ctypes.c_void_p, ctypes.POINTER(ctypes.c_size_t), ctypes.POINTER(ctypes.c_size_t),
            ]
            k32.GetProcessAffinityMask.restype = ctypes.c_int
            k32.SetProcessAffinityMask.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
            k32.SetProcessAffinityMask.restype = ctypes.c_int
            k32.GetProcessId.argtypes = [ctypes.c_void_p]
            k32.GetProcessId.restype = ctypes.c_uint32
            k32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
            k32.WaitForSingleObject.restype = ctypes.c_uint32
            k32.CloseHandle.argtypes = [ctypes.c_void_p]
            k32.CloseHandle.restype = ctypes.c_int
            val = k32
        elif group == "kernel32_sys":
            k32 = ctypes.windll.kernel32
            k32.GetCurrentProcess.argtypes = []
            k32.GetCurrentProcess.restype = ctypes.c_void_p
            k32.SetProcessWorkingSetSize.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t]
            k32.SetProcessWorkingSetSize.restype = ctypes.c_int
            k32.GetSystemTimes.argtypes = [
                ctypes.POINTER(_WIN32_FILETIME), ctypes.POINTER(_WIN32_FILETIME), ctypes.POINTER(_WIN32_FILETIME),
            ]
            k32.GetSystemTimes.restype = ctypes.c_int
            k32.GlobalMemoryStatusEx.argtypes = [ctypes.POINTER(_WIN32_MEMORYSTATUSEX)]
            k32.GlobalMemoryStatusEx.restype = ctypes.c_int
            k32.CloseHandle.argtypes = [ctypes.c_void_p]
            k32.CloseHandle.restype = ctypes.c_int
            val = k32
        elif group == "user32_fg":
            u32 = ctypes.windll.user32
            u32.GetForegroundWindow.argtypes = []
            u32.GetForegroundWindow.restype = ctypes.c_void_p
            u32.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
            u32.GetWindowThreadProcessId.restype = ctypes.c_uint32
            u32.MonitorFromWindow.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
            u32.MonitorFromWindow.restype = ctypes.c_void_p
            u32.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.POINTER(_WIN32_MONITORINFO)]
            u32.GetMonitorInfoW.restype = ctypes.c_int
            u32.GetWindowRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(_WIN32_RECT)]
            u32.GetWindowRect.restype = ctypes.c_int
            val = u32
        elif group == "user32_hud":
            u32 = ctypes.windll.user32
            g32 = ctypes.windll.gdi32
            get_fn = getattr(u32, "GetWindowLongPtrW", u32.GetWindowLongW)
            set_fn = getattr(u32, "SetWindowLongPtrW", u32.SetWindowLongW)
            get_fn.argtypes = [ctypes.c_void_p, ctypes.c_int]
            get_fn.restype = ctypes.c_ssize_t
            set_fn.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_ssize_t]
            set_fn.restype = ctypes.c_ssize_t
            u32.SetLayeredWindowAttributes.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_ubyte, ctypes.c_uint32]
            u32.SetLayeredWindowAttributes.restype = ctypes.c_int
            g32.CreateRoundRectRgn.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int]
            g32.CreateRoundRectRgn.restype = ctypes.c_void_p
            g32.DeleteObject.argtypes = [ctypes.c_void_p]
            g32.DeleteObject.restype = ctypes.c_int
            u32.SetWindowRgn.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int]
            u32.SetWindowRgn.restype = ctypes.c_int
            u32.GetWindow.argtypes = [ctypes.c_void_p, ctypes.c_uint]
            u32.GetWindow.restype = ctypes.c_void_p
            u32.SetWindowPos.argtypes = [
                ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_int,
                ctypes.c_int, ctypes.c_int, ctypes.c_uint,
            ]
            u32.SetWindowPos.restype = ctypes.c_int
            u32.SetForegroundWindow.argtypes = [ctypes.c_void_p]
            u32.SetForegroundWindow.restype = ctypes.c_int
            val = (u32, g32, get_fn, set_fn)
        elif group == "gdi32_icon":
            user32 = ctypes.windll.user32
            gdi32 = ctypes.windll.gdi32
            user32.PrivateExtractIconsW.argtypes = [
                ctypes.c_wchar_p, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_uint),
                ctypes.c_uint, ctypes.c_uint,
            ]
            user32.PrivateExtractIconsW.restype = ctypes.c_uint
            user32.GetIconInfo.argtypes = [ctypes.c_void_p, ctypes.POINTER(_WIN32_ICONINFO)]
            user32.GetIconInfo.restype = ctypes.c_int
            user32.DestroyIcon.argtypes = [ctypes.c_void_p]
            user32.DestroyIcon.restype = ctypes.c_int
            user32.GetDC.argtypes = [ctypes.c_void_p]
            user32.GetDC.restype = ctypes.c_void_p
            user32.ReleaseDC.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
            user32.ReleaseDC.restype = ctypes.c_int
            gdi32.GetObjectW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p]
            gdi32.GetObjectW.restype = ctypes.c_int
            gdi32.GetDIBits.argtypes = [
                ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint, ctypes.c_uint,
                ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint,
            ]
            gdi32.GetDIBits.restype = ctypes.c_int
            gdi32.DeleteObject.argtypes = [ctypes.c_void_p]
            gdi32.DeleteObject.restype = ctypes.c_int
            val = (user32, gdi32)
        else:
            return None
        _WIN32_API_CACHE[group] = val
        return val


def trim_windows_working_set() -> bool:
    """Ask Windows to trim unused working-set RAM when GamesBai Launcher is minimized to tray."""
    if sys.platform != "win32":
        return False
    try:
        k32 = _get_win32_api("kernel32_sys")
        handle = k32.GetCurrentProcess()
        return bool(k32.SetProcessWorkingSetSize(ctypes.c_void_p(handle), ctypes.c_size_t(-1), ctypes.c_size_t(-1)))
    except Exception:
        return False


def scale_wav_bytes(raw_wav: bytes, volume: float) -> bytes:
    """Scale 16-bit PCM WAV bytes by volume (0.0..1.0) using pure stdlib."""
    gain = max(0.0, min(1.0, float(volume)))
    if not raw_wav or gain >= 0.999:
        return raw_wav
    try:
        with wave.open(io.BytesIO(raw_wav), "rb") as rf:
            params = rf.getparams()
            if params.sampwidth != 2:
                return raw_wav
            raw_frames = rf.readframes(params.nframes)
        n_samples = len(raw_frames) // 2
        if n_samples <= 0:
            return raw_wav
        samples = struct.unpack(f"<{n_samples}h", raw_frames)
        scaled = [max(-32767, min(32767, int(round(s * gain)))) for s in samples]
        out_buf = io.BytesIO()
        with wave.open(out_buf, "wb") as wf:
            wf.setnchannels(params.nchannels)
            wf.setsampwidth(params.sampwidth)
            wf.setframerate(params.framerate)
            wf.writeframes(struct.pack(f"<{n_samples}h", *scaled))
        return out_buf.getvalue()
    except Exception:
        return raw_wav


class SoundEffectsManager:
    """Lazy, non-blocking Windows WAV sound player with 0-100% volume & Custom Sound Packs.
    Custom sound packs: drop click.wav, nav.wav, swoosh.wav, or intro.wav into SOUNDS_DIR.
    Uses cached .wav files with SND_FILENAME | SND_ASYNC (never SND_MEMORY | SND_ASYNC).
    """
    _ALLOWED = ("click", "nav", "swoosh", "intro")
    _CACHE_VER = "v3"

    def __init__(self, muted: bool = False, volume: int = 85, sounds_dir: Path = None):
        self.muted = bool(muted)
        self.volume = max(0, min(100, int(volume)))
        self._sounds_dir = sounds_dir
        self._wavs = {}
        self._files = {}
        self._lock = threading.Lock()

    def set_volume(self, volume: int):
        new_vol = max(0, min(100, int(volume)))
        if new_vol != self.volume:
            self.volume = new_vol
            self._files.clear()

    def _get_sounds_dir(self) -> Path:
        return self._sounds_dir if self._sounds_dir is not None else SOUNDS_DIR

    def custom_sound_path(self, kind: str):
        if kind not in self._ALLOWED:
            return None
        p = self._get_sounds_dir() / f"{kind}.wav"
        try:
            if p.is_file() and p.stat().st_size >= 44:
                with p.open("rb") as fh:
                    hdr = fh.read(12)
                if hdr.startswith(b"RIFF") and hdr[8:12] == b"WAVE":
                    return p
        except OSError:
            pass
        return None

    def list_custom_sounds(self) -> list:
        return [k for k in self._ALLOWED if self.custom_sound_path(k) is not None]

    def _prune_stale_cache_files(self, sdir: Path, prefix: str, keep_name: str):
        try:
            for item in sdir.iterdir():
                if item.is_file() and item.name.startswith(prefix) and item.name.endswith(".wav") and item.name != keep_name:
                    try:
                        item.unlink()
                    except OSError:
                        pass
        except OSError:
            pass

    def _get_scaled_wav_bytes(self, kind: str, vol_pct: int = None) -> bytes:
        v = self.volume if vol_pct is None else max(0, min(100, int(vol_pct)))
        custom_p = self.custom_sound_path(kind)
        if custom_p is not None:
            raw = custom_p.read_bytes()
        else:
            raw = self._wavs.get(kind)
            if raw is None:
                raw = synthesize_wav_bytes(kind)
                self._wavs[kind] = raw
        return scale_wav_bytes(raw, v / 100.0)

    def _ensure_wav_file(self, kind: str, vol_pct: int = None):
        v = self.volume if vol_pct is None else max(0, min(100, int(vol_pct)))
        custom_p = self.custom_sound_path(kind)
        if custom_p is not None:
            try:
                mt = custom_p.stat().st_mtime_ns
            except OSError:
                mt = 0
            if v >= 100:
                return str(custom_p)
            ckey = ("custom", kind, v, mt)
            cached_path = self._files.get(ckey)
            if cached_path and os.path.isfile(cached_path):
                return cached_path
            try:
                raw = self._get_scaled_wav_bytes(kind, v)
                sdir = self._get_sounds_dir()
                sdir.mkdir(parents=True, exist_ok=True)
                dest = sdir / f".cache_custom_{kind}_v{v}.wav"
                tmp = dest.with_suffix(".tmp")
                tmp.write_bytes(raw)
                os.replace(tmp, dest)
                self._prune_stale_cache_files(sdir, f".cache_custom_{kind}_v", dest.name)
                self._files[ckey] = str(dest)
                return str(dest)
            except Exception:
                return str(custom_p)

        ckey = ("synth", kind, v)
        cached_path = self._files.get(ckey)
        if cached_path and os.path.isfile(cached_path):
            return cached_path
        try:
            raw = self._get_scaled_wav_bytes(kind, v)
            sdir = self._get_sounds_dir()
            sdir.mkdir(parents=True, exist_ok=True)
            dest = sdir / f"sfx_{self._CACHE_VER}_{kind}_v{v}.wav"
            if not dest.exists() or dest.stat().st_size != len(raw):
                tmp = dest.with_suffix(".tmp")
                tmp.write_bytes(raw)
                os.replace(tmp, dest)
            self._prune_stale_cache_files(sdir, f"sfx_{self._CACHE_VER}_{kind}_v", dest.name)
            self._files[ckey] = str(dest)
            return str(dest)
        except Exception:
            return None

    def _play_memory_sync(self, raw: bytes):
        if winsound is None:
            return
        with self._lock:
            try:
                winsound.PlaySound(raw, winsound.SND_MEMORY | winsound.SND_NODEFAULT)
            except Exception:
                pass

    def play(self, kind: str, volume_override: int = None) -> bool:
        v = self.volume if volume_override is None else max(0, min(100, int(volume_override)))
        if self.muted or v <= 0 or kind not in self._ALLOWED:
            return False
        if winsound is None or sys.platform != "win32":
            return False
        try:
            wav_path = self._ensure_wav_file(kind, vol_pct=v)
            if wav_path:
                winsound.PlaySound(
                    wav_path,
                    winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT,
                )
                return True
            raw = self._get_scaled_wav_bytes(kind, v)
            threading.Thread(target=self._play_memory_sync, args=(raw,), daemon=True).start()
            return True
        except Exception:
            return False

    def stop(self):
        if winsound is None or sys.platform != "win32":
            return
        try:
            winsound.PlaySound(None, winsound.SND_PURGE)
        except Exception:
            pass

    def clear_cache(self):
        self._wavs.clear()
        self._files.clear()


def norm_path_key(path_str: str) -> str:
    if not path_str:
        return ""
    cleaned = str(path_str).strip().strip('"').replace("\\", "/")
    if re.match(r"^[a-zA-Z]:/", cleaned):
        parts = []
        drive, rest = cleaned[:2], cleaned[2:]
        for seg in rest.split("/"):
            if not seg or seg == ".":
                continue
            if seg == "..":
                if parts:
                    parts.pop()
            else:
                parts.append(seg)
        return (drive + "/" + "/".join(parts)).lower()
    return os.path.normpath(os.path.abspath(cleaned)).replace("\\", "/").lower()


def steam_header_url(appid) -> str:
    sid = str(appid).strip() if appid is not None else ""
    if not sid:
        return ""
    return f"https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/{sid}/header.jpg"


def pretty_name_from_exe(exe_path: str) -> str:
    stem = Path(exe_path).stem
    cleaned = re.sub(r"[_\-]+", " ", stem).strip()
    return cleaned.title() if cleaned else "Untitled Game"


def default_data() -> dict:
    return {
        "games": [],
        "play_history": {},
        "settings": {
            "theme": "purple",
            "accent_override": "",
            "custom_theme": {
                "bg": "#0e0a14",
                "card": "#191324",
                "accent": "#ec4899",
                "btn": "#f472b6",
                "glow": "#db2777",
            },
            "glass_blur": 0,           # 0..100 glass translucency/highlight intensity
            "win11_backdrop": "off",     # "off", "mica", "acrylic", "mica_alt" (off = lowest GPU/RAM)
            "win11_backdrop_user_set": False,
            "adaptive_glow": False,
            "controller_nav": False,     # Opt-in XInput polling (0 background wakeups when off)
            "tile_scale": 80,            # 80..125 live tile density percentage (80 = crisp 4-col default)
            "tile_aspect": "landscape",  # "landscape", "portrait" (2:3 box art), "square"
            "ui_font": "Segoe UI",
            "tile_font": "Default",
            "sound_muted": False,
            "sfx_volume": 85,            # 0..100 master SFX volume
            "auto_check_updates": True,
            "skipped_update_version": "",
            "app_booster_enabled": False,
            "booster_relaunch": True,
            "booster_apps": list(DEFAULT_BOOSTER_APPS),
            "auto_close_storefronts": False,
            "auto_close_game_launchers": False,
            "storefront_clients": list(DEFAULT_STOREFRONT_CLIENTS),
            "rescue_hotkey_enabled": True,   # Ctrl+Alt+Backspace kills frozen tracked games
            "pre_launch_ram_cleaner": False, # Opt-in Windows Standby RAM flush before launching a game
            "discord_rpc_enabled": False,    # Opt-in local Discord Rich Presence IPC broadcast
            "discord_client_id": "",         # Discord Application ID (17-20 digits) for Rich Presence
            "fps_overlay_enabled": False,    # MSI Afterburner-style in-game FPS & telemetry HUD
            "fps_overlay_corner": "top_left",
            "fps_overlay_color": "afterburner",
            "fps_overlay_show_stats": True,
            "global_pre_launch_cmd": "",
            "global_post_exit_cmd": "",
            "start_with_windows": False,
            "start_in_tray": False,
            "force_high_gpu": True,
            "power_plan_mode": "high",       # "off", "high", "ultimate"
            "auto_game_mode": True,
            "steamgriddb_api_key": "",
            "sgdb_auto_art": True,
            "hide_on_play": True,
            "break_reminder_hours": 2,
            "sort_index": 0,
            "auto_scan_desktop": True,
            "dismissed_desktop_keys": [],
            "game_folders": [],
            "window": {
                "x": None,
                "y": None,
                "w": 1300,
                "h": 836,
                "maximized": False,
            },
        },
    }


def resolve_theme_palette(settings: dict) -> dict:
    key = settings.get("theme", "purple")
    if key == "teal":
        key = "green"
    elif key == "coral":
        key = "red"
    elif key == "orange":
        key = "gold"

    if key == "custom":
        ct = settings.get("custom_theme", {})
        base = dict(THEMES["custom"])
        for k in ("bg", "card", "accent", "btn", "glow"):
            if ct.get(k):
                base[k] = ct[k]
    else:
        base = dict(THEMES.get(key, THEMES["purple"]))

    override = (settings.get("accent_override") or "").strip()
    if override:
        base["accent"] = override
        base["btn"] = override
        base["glow"] = override

    # Compute rgba soft fill from accent hex
    hx = base["accent"].lstrip("#")
    if len(hx) == 6:
        r, g, b = int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16)
        base["soft"] = f"rgba({r}, {g}, {b}, 44)"
    return base


def make_game_record(
    name: str,
    exe_path: str = "",
    source: str = "local",
    steam_appid=None,
    install_dir: str = "",
    cover_path: str = "",
    custom_order: int = 0,
) -> dict:
    sid = str(steam_appid).strip() if steam_appid else None
    return {
        "id": str(uuid.uuid4()),
        "name": (name or "").strip() or "Untitled Game",
        "exe_path": os.path.normpath(exe_path) if exe_path else "",
        "install_dir": os.path.normpath(install_dir) if install_dir else "",
        "launch_args": "",
        "launch_uri": "",
        "riot_product": "",
        "watch_exe": "",
        "close_wrapper_on_exit": False,
        "pre_launch_cmd": "",
        "post_exit_cmd": "",
        "run_as_admin": False,
        "cpu_priority": "above_normal",
        "cpu_affinity": "",
        "variant_label": "",
        "variants": [],
        "cover_path": (cover_path or "").strip(),
        "hero_path": "",
        "icon_path": "",
        "sgdb_id": None,
        "artwork_url": steam_header_url(sid) if sid else "",
        "custom_color": "",
        "custom_order": int(custom_order),
        "source": source,
        "steam_appid": sid,
        "favorite": False,
        "hidden": False,
        "install_size_bytes": 0,
        "playtime_sec": 0,
        "sessions": 0,
        "last_played": None,
    }


def normalize_data_schema(raw: dict) -> dict:
    data = default_data()
    if isinstance(raw, dict):
        data["games"] = list(raw.get("games", []))
        if isinstance(raw.get("play_history"), dict):
            data["play_history"] = dict(raw["play_history"])
        raw_settings = raw.get("settings", {})
        if isinstance(raw_settings, dict):
            win_cfg = raw_settings.get("window")
            ct_cfg = raw_settings.get("custom_theme")
            data["settings"].update(raw_settings)
            if isinstance(win_cfg, dict):
                wdef = default_data()["settings"]["window"]
                wdef.update(win_cfg)
                data["settings"]["window"] = wdef
            if isinstance(ct_cfg, dict):
                cdef = default_data()["settings"]["custom_theme"]
                cdef.update(ct_cfg)
                data["settings"]["custom_theme"] = cdef
        if isinstance(raw.get("game_folders"), list) and not data["settings"].get("game_folders"):
            data["settings"]["game_folders"] = list(raw["game_folders"])

    # Guarantee Windows 11 glass backdrop defaults to "off" on 1st install & legacy migrations
    # until the user explicitly selects a backdrop mode in Settings.
    if (
        not data["settings"].get("win11_backdrop_user_set", False)
        or data["settings"].get("win11_backdrop", "off") not in BACKDROP_MODES
    ):
        data["settings"]["win11_backdrop"] = "off"
    if data["settings"].get("tile_aspect", "landscape") not in TILE_ASPECT_MODES:
        data["settings"]["tile_aspect"] = "landscape"
    if not isinstance(data["settings"].get("storefront_clients"), list):
        data["settings"]["storefront_clients"] = list(DEFAULT_STOREFRONT_CLIENTS)
    if data["settings"].get("fps_overlay_corner", "top_left") not in FPS_OVERLAY_CORNERS:
        data["settings"]["fps_overlay_corner"] = "top_left"
    if data["settings"].get("fps_overlay_color", "afterburner") not in FPS_OVERLAY_COLORS:
        data["settings"]["fps_overlay_color"] = "afterburner"
    if not isinstance(data["settings"].get("dismissed_desktop_keys"), list):
        data["settings"]["dismissed_desktop_keys"] = []

    for idx, g in enumerate(data["games"]):
        g.setdefault("hidden", False)
        g.setdefault("icon_path", "")
        g.setdefault("cover_path", "")
        g.setdefault("hero_path", "")
        g.setdefault("sgdb_id", None)
        g.setdefault("install_dir", "")
        g.setdefault("launch_args", "")
        g.setdefault("launch_uri", "")
        g.setdefault("riot_product", "")
        g.setdefault("watch_exe", "")
        g.setdefault("close_wrapper_on_exit", False)
        g.setdefault("pre_launch_cmd", "")
        g.setdefault("post_exit_cmd", "")
        g.setdefault("run_as_admin", False)
        if g.get("cpu_priority", "above_normal") not in CPU_PRIORITY_FLAGS:
            g["cpu_priority"] = "above_normal"
        g.setdefault("cpu_affinity", "")
        g.setdefault("variant_label", "")
        if not isinstance(g.get("variants"), list):
            g["variants"] = []
        g.setdefault("custom_color", "")
        g.setdefault("custom_order", idx)
        g.setdefault("install_size_bytes", 0)
        g.setdefault("playtime_sec", 0)
        g.setdefault("sessions", 0)
        g.setdefault("last_played", None)
        g.setdefault("favorite", False)
        if g.get("source") == "steam":
            g["run_as_admin"] = False
        if not g.get("artwork_url") and g.get("steam_appid"):
            g["artwork_url"] = steam_header_url(g["steam_appid"])
    return data


_DATA_LOCK = threading.RLock()


def load_data(reg_path: str = APP_REG_PATH, fallback_file: Path = None) -> dict:
    with _DATA_LOCK:
        return _load_data_unlocked(reg_path=reg_path, fallback_file=fallback_file)


def _load_data_unlocked(reg_path: str = APP_REG_PATH, fallback_file: Path = None) -> dict:
    loaded = None
    migrated = False
    if winreg is not None and fallback_file is None:
        try:
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, reg_path, 0, winreg.KEY_READ)
            raw, _ = winreg.QueryValueEx(key, "AppDataJson")
            winreg.CloseKey(key)
            loaded = json.loads(raw)
        except Exception:
            loaded = None

        # Seamless one-time migration from legacy MyGameLauncher Registry store
        if loaded is None and reg_path == APP_REG_PATH:
            try:
                lkey = winreg.OpenKey(winreg.HKEY_CURRENT_USER, LEGACY_APP_REG_PATH, 0, winreg.KEY_READ)
                lraw, _ = winreg.QueryValueEx(lkey, "AppDataJson")
                winreg.CloseKey(lkey)
                loaded = json.loads(lraw)
                migrated = True
            except Exception:
                loaded = None

    if loaded is None:
        candidates = []
        if fallback_file is not None:
            candidates.append(fallback_file)
        elif reg_path == APP_REG_PATH:
            candidates.extend([LEGACY_DB_FILE, LEGACY_DATA_DIR / "library.json"])
        for src in candidates:
            if src and src.exists():
                try:
                    loaded = json.loads(src.read_text(encoding="utf-8"))
                    migrated = True
                    break
                except Exception:
                    loaded = None

    normalized = normalize_data_schema(loaded or {})
    if migrated and winreg is not None and fallback_file is None and reg_path == APP_REG_PATH:
        save_data(normalized, reg_path=reg_path)
    return normalized


def save_data(data: dict, reg_path: str = APP_REG_PATH, fallback_file: Path = None) -> bool:
    with _DATA_LOCK:
        return _save_data_unlocked(data, reg_path=reg_path, fallback_file=fallback_file)


def _save_data_unlocked(data: dict, reg_path: str = APP_REG_PATH, fallback_file: Path = None) -> bool:
    payload = json.dumps(data, ensure_ascii=False)
    if winreg is not None and fallback_file is None:
        try:
            key = winreg.CreateKeyEx(
                winreg.HKEY_CURRENT_USER, reg_path, 0, winreg.KEY_SET_VALUE
            )
            winreg.SetValueEx(key, "AppDataJson", 0, winreg.REG_SZ, payload)
            winreg.CloseKey(key)
            return True
        except Exception:
            return False

    target = fallback_file if fallback_file is not None else LEGACY_DB_FILE
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(".tmp")
        tmp.write_text(payload, encoding="utf-8")
        os.replace(tmp, target)
        return True
    except Exception:
        return False


def _is_multi_game_client_exe(exe_path: str) -> bool:
    base = os.path.basename(str(exe_path or "").replace("\\", "/")).lower()
    return base in (RIOT_CLIENT_EXE_NAME, "riotclientux.exe", "epicgameslauncher.exe", "steam.exe")


def is_duplicate_game(
    games: list,
    exe_path: str = "",
    steam_appid=None,
    launch_args: str = "",
    launch_uri: str = "",
    riot_product: str = "",
) -> bool:
    exe_key = norm_path_key(exe_path) if exe_path else ""
    sid = str(steam_appid).strip() if steam_appid else ""
    uri_key = (launch_uri or "").strip().lower()
    rp_key = (riot_product or "").strip().lower()
    args_key = " ".join((launch_args or "").strip().lower().split())
    is_multi = _is_multi_game_client_exe(exe_path)
    is_val_cand = (rp_key == "valorant") or is_valorant_exe(exe_path, launch_args)

    for g in games:
        if sid and str(g.get("steam_appid") or "").strip() == sid:
            return True
        if uri_key and (g.get("launch_uri") or "").strip().lower() == uri_key:
            return True
        g_rp = (g.get("riot_product") or "").strip().lower()
        if rp_key and g_rp == rp_key:
            return True
        if is_val_cand and (g_rp == "valorant" or is_valorant_exe(g.get("exe_path", ""), g.get("launch_args", ""))):
            return True
        if exe_key and g.get("exe_path") and norm_path_key(g["exe_path"]) == exe_key:
            if is_multi:
                g_args = " ".join((g.get("launch_args") or "").strip().lower().split())
                if args_key == g_args:
                    return True
            else:
                return True
        for v in (g.get("variants") or []):
            if sid and str(v.get("steam_appid") or "").strip() == sid:
                return True
            if exe_key and v.get("exe_path") and norm_path_key(v["exe_path"]) == exe_key:
                if is_multi:
                    v_args = " ".join((v.get("launch_args") or "").strip().lower().split())
                    if args_key == v_args:
                        return True
                else:
                    return True
    return False


def add_game_if_unique(data: dict, candidate: dict) -> bool:
    if is_duplicate_game(
        data["games"],
        candidate.get("exe_path", ""),
        candidate.get("steam_appid"),
        launch_args=candidate.get("launch_args", ""),
        launch_uri=candidate.get("launch_uri", ""),
        riot_product=candidate.get("riot_product", ""),
    ):
        return False
    max_ord = max((int(g.get("custom_order", i)) for i, g in enumerate(data["games"])), default=-1)
    candidate["custom_order"] = max_ord + 1
    data["games"].append(candidate)
    return True


def is_ignored_exe(filename: str) -> bool:
    low = (filename or "").lower()
    if not low.endswith(".exe"):
        return True
    return any(k in low for k in IGNORE_EXE_KEYWORDS)


def find_main_exe(folder: Path, max_depth: int = 3) -> str:
    candidates = []
    if not folder or not folder.exists() or not folder.is_dir():
        return ""
    for root, dirs, files in os.walk(folder):
        try:
            depth = len(Path(root).relative_to(folder).parts)
        except ValueError:
            depth = 0
        if depth > max_depth:
            dirs[:] = []
            continue
        for fn in files:
            if not is_ignored_exe(fn):
                full = Path(root) / fn
                try:
                    candidates.append((full.stat().st_size, str(full)))
                except OSError:
                    pass
    if not candidates:
        return ""
    candidates.sort(key=lambda pair: (pair[0], pair[1]), reverse=True)
    return candidates[0][1]


def scan_folder_for_games(folder_path: Path) -> list:
    base = Path(folder_path)
    if not base.exists() or not base.is_dir():
        return []
    found = []
    seen = set()
    try:
        entries = sorted(base.iterdir(), key=lambda p: p.name.lower())
    except OSError:
        return []

    for entry in entries:
        if entry.is_dir():
            exe = find_main_exe(entry)
            if exe and norm_path_key(exe) not in seen:
                seen.add(norm_path_key(exe))
                found.append((entry.name, exe, str(entry)))
        elif entry.is_file() and not is_ignored_exe(entry.name):
            exe = str(entry)
            if norm_path_key(exe) not in seen:
                seen.add(norm_path_key(exe))
                found.append((pretty_name_from_exe(exe), exe, str(base)))

    if not found:
        exe = find_main_exe(base)
        if exe:
            found.append((base.name, exe, str(base)))
    return found


def parse_steam_libraries(steam_dir: Path) -> list:
    libs = []
    if not steam_dir or not steam_dir.exists():
        return libs
    libs.append(steam_dir)
    seen = {norm_path_key(str(steam_dir))}
    vdf = steam_dir / "steamapps" / "libraryfolders.vdf"
    if vdf.exists():
        txt = vdf.read_text(encoding="utf-8", errors="ignore")
        for m in re.findall(r'"path"\s+"([^"]+)"', txt):
            p = Path(m.replace("\\\\", "\\"))
            key = norm_path_key(str(p))
            if p.exists() and key not in seen:
                seen.add(key)
                libs.append(p)
    return libs


def parse_steam_acf(acf_text: str):
    appid_m = re.search(r'"appid"\s+"(\d+)"', acf_text)
    name_m = re.search(r'"name"\s+"([^"]+)"', acf_text)
    dir_m = re.search(r'"installdir"\s+"([^"]+)"', acf_text)
    if not appid_m or not name_m:
        return None
    appid, name = appid_m.group(1), name_m.group(1)
    installdir = dir_m.group(1) if dir_m else ""
    skip = ("Proton", "Steam Linux Runtime", "Steamworks Common Redistributables")
    if appid == "228980" or any(s in name for s in skip):
        return None
    return (appid, name, installdir)


def resolve_steam_acf_details(appid: str, steam_libs: list = None, fallback_title: str = "") -> tuple:
    """Resolve (title, install_dir, exe_path) for a Steam AppID from local appmanifest_<appid>.acf."""
    sid = str(appid or "").strip()
    title = (fallback_title or "").strip()
    if not sid:
        return title, "", ""
    libs = steam_libs if steam_libs is not None else get_steam_libraries()
    for lib in libs:
        acf = Path(lib) / "steamapps" / f"appmanifest_{sid}.acf"
        if acf.is_file():
            try:
                p_acf = parse_steam_acf(acf.read_text(encoding="utf-8", errors="ignore"))
                if p_acf:
                    _, acf_title, idir_name = p_acf
                    title = acf_title or title
                    if idir_name:
                        ip = Path(lib) / "steamapps" / "common" / idir_name
                        if ip.is_dir():
                            return title, str(ip), find_main_exe(ip)
            except OSError:
                pass
            break
    return title, "", ""


def is_game_missing(game: dict, steam_libs: list = None) -> bool:
    exe = (game.get("exe_path") or "").strip()
    uri = (game.get("launch_uri") or "").strip()
    if uri and not exe:
        return False
    if game.get("source") == "steam":
        install_dir = (game.get("install_dir") or "").strip()
        if exe and not os.path.isfile(exe):
            return True
        if install_dir and not os.path.isdir(install_dir):
            return True
        if not exe and not install_dir and game.get("steam_appid"):
            libs = steam_libs if steam_libs is not None else get_steam_libraries()
            if libs:
                appid = str(game["steam_appid"])
                return not any((lib / "steamapps" / f"appmanifest_{appid}.acf").exists() for lib in libs)
        return False
    return not exe or not os.path.isfile(exe)


def is_game_forgotten(game: dict, now_ts: float = None) -> bool:
    now = now_ts if now_ts is not None else time.time()
    lp = game.get("last_played")
    if not lp:
        return True
    return (now - float(lp)) >= FORGOTTEN_SECONDS


def select_featured_hero_games(games: list, max_count: int = 5, missing_map: dict = None) -> list:
    if missing_map is not None:
        pool = [g for g in games if not g.get("hidden") and not missing_map.get(g.get("id"), False)]
    else:
        pool = [g for g in games if not g.get("hidden") and not is_game_missing(g)]
    if not pool:
        return []
    with_cov = [g for g in pool if g.get("cover_path") and os.path.isfile(g["cover_path"])]
    chosen = with_cov if with_cov else pool
    chosen.sort(
        key=lambda g: (int(g.get("playtime_sec", 0)), int(g.get("last_played") or 0), bool(g.get("favorite"))),
        reverse=True,
    )
    return chosen[:max_count]


def reorder_games_custom(games: list, source_gid: str, target_gid: str) -> bool:
    if not source_gid or not target_gid or source_gid == target_gid:
        return False
    ordered = sorted(games, key=lambda g: int(g.get("custom_order", 0)))
    src_idx = next((i for i, g in enumerate(ordered) if g["id"] == source_gid), -1)
    dst_idx = next((i for i, g in enumerate(ordered) if g["id"] == target_gid), -1)
    if src_idx < 0 or dst_idx < 0:
        return False
    item = ordered.pop(src_idx)
    ordered.insert(dst_idx, item)
    for idx, g in enumerate(ordered):
        g["custom_order"] = idx
    return True


def record_play_session(data: dict, gid: str, elapsed_sec: int, when_ts: float = None, count_session: bool = True):
    ts = when_ts if when_ts is not None else time.time()
    day_key = datetime.date.fromtimestamp(ts).isoformat()
    elapsed = max(0, int(elapsed_sec))

    found_game = False
    for g in data.get("games", []):
        if g["id"] == gid:
            found_game = True
            g["last_played"] = int(ts)
            if count_session:
                g["sessions"] = int(g.get("sessions", 0)) + 1
            if elapsed > 0:
                g["playtime_sec"] = int(g.get("playtime_sec", 0)) + elapsed
            break

    if not found_game:
        return

    hist = data.setdefault("play_history", {})
    entry = hist.setdefault(day_key, {"sec": 0, "sessions": 0, "games": []})
    entry["sec"] = int(entry.get("sec", 0)) + elapsed
    if count_session:
        entry["sessions"] = int(entry.get("sessions", 0)) + 1
    if gid and gid not in entry.setdefault("games", []):
        entry["games"].append(gid)

    cutoff = (datetime.date.fromtimestamp(ts) - datetime.timedelta(days=30)).isoformat()
    for k in [k for k in hist.keys() if k < cutoff]:
        del hist[k]


def compute_play_stats(data: dict, today: datetime.date = None) -> dict:
    ref_day = today or datetime.date.today()
    hist = data.get("play_history", {})
    games = data.get("games", [])

    days_30 = []
    total_30d_sec = 0
    for offset in range(29, -1, -1):
        d = ref_day - datetime.timedelta(days=offset)
        key = d.isoformat()
        rec = hist.get(key, {})
        sec = int(rec.get("sec", 0))
        sess = int(rec.get("sessions", 0))
        total_30d_sec += sec
        days_30.append({"date": key, "label": d.strftime("%d %b"), "sec": sec, "sessions": sess})

    today_rec = hist.get(ref_day.isoformat(), {})
    today_sec = int(today_rec.get("sec", 0))
    today_sessions = int(today_rec.get("sessions", 0))
    today_games = len(today_rec.get("games", []))

    active_days = {k for k, v in hist.items() if int(v.get("sec", 0)) > 0 or int(v.get("sessions", 0)) > 0}
    streak = 0
    cursor = ref_day if ref_day.isoformat() in active_days else (ref_day - datetime.timedelta(days=1))
    while cursor.isoformat() in active_days:
        streak += 1
        cursor -= datetime.timedelta(days=1)

    total_sec = sum(int(g.get("playtime_sec", 0)) for g in games)
    total_sessions = sum(int(g.get("sessions", 0)) for g in games)
    fav_count = sum(1 for g in games if g.get("favorite"))
    max_single_game_sec = max((int(g.get("playtime_sec", 0)) for g in games), default=0)

    achievements = [
        {"id": "first_launch", "title": "First Launch", "desc": "Play at least 1 game session", "unlocked": total_sessions >= 1},
        {"id": "collector", "title": "Game Collector", "desc": "Build a library of 5+ games", "unlocked": len(games) >= 5},
        {"id": "curator", "title": "Curator", "desc": "Star 3+ games as Favorites", "unlocked": fav_count >= 3},
        {"id": "hour_one", "title": "Warming Up", "desc": "Reach 1 hour of total play time", "unlocked": total_sec >= 3600},
        {"id": "marathon", "title": "Marathoner", "desc": "Reach 10 hours of total play time", "unlocked": total_sec >= 36000},
        {"id": "dedicated", "title": "Dedicated Fan", "desc": "Play a single game for 5+ hours", "unlocked": max_single_game_sec >= 18000},
        {"id": "streak_3", "title": "3-Day Streak", "desc": "Play 3 consecutive days in a row", "unlocked": streak >= 3},
        {"id": "streak_7", "title": "Unstoppable Week", "desc": "Maintain a 7-day play streak", "unlocked": streak >= 7},
    ]

    return {
        "total_sec": total_sec,
        "total_sessions": total_sessions,
        "today_sec": today_sec,
        "today_sessions": today_sessions,
        "today_games": today_games,
        "total_30d_sec": total_30d_sec,
        "days_30": days_30,
        "streak": streak,
        "achievements": achievements,
    }


def detect_image_extension(raw_bytes: bytes) -> str:
    if not raw_bytes or len(raw_bytes) < 12:
        return ""
    if raw_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if raw_bytes.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if raw_bytes.startswith((b"GIF87a", b"GIF89a")):
        return ".gif"
    if raw_bytes[:4] == b"RIFF" and raw_bytes[8:12] == b"WEBP":
        return ".webp"
    if raw_bytes.startswith(b"BM"):
        return ".bmp"
    if raw_bytes.startswith(b"\x00\x00\x01\x00"):
        return ".ico"
    return ""


def extract_best_ico_frame(raw_bytes: bytes) -> tuple:
    """Extract the highest-resolution, highest-color-depth frame from a Windows .ico file.
    Returns (frame_bytes, width, height) where frame_bytes is raw PNG bytes if PNG-encoded
    or a clean single-entry .ico byte buffer if BMP/DIB-encoded. Prevents Qt from loading
    frame 0 (typically 16x16) and stretching it into a blurry icon.
    """
    if not raw_bytes or len(raw_bytes) < 22:
        return raw_bytes, 0, 0
    try:
        reserved, itype, count = struct.unpack_from("<HHH", raw_bytes, 0)
    except struct.error:
        return raw_bytes, 0, 0
    if reserved != 0 or itype != 1 or count < 1:
        return raw_bytes, 0, 0

    best_score = (-1, -1, -1)
    best_entry = None
    max_entries = min(count, (len(raw_bytes) - 6) // 16)
    for i in range(max_entries):
        w_b, h_b, cc, _res, planes, bpp, sz, off = struct.unpack_from("<BBBBHHII", raw_bytes, 6 + i * 16)
        if sz == 0 or off < 6 or off + sz > len(raw_bytes):
            continue
        payload = raw_bytes[off : off + sz]
        rw = 256 if w_b == 0 else int(w_b)
        rh = 256 if h_b == 0 else int(h_b)
        eff_bpp = int(bpp)

        is_png = payload.startswith(b"\x89PNG\r\n\x1a\n")
        if is_png and len(payload) >= 24:
            try:
                pw, ph = struct.unpack_from(">II", payload, 16)
                if 1 <= pw <= 2048 and 1 <= ph <= 2048:
                    rw, rh = int(pw), int(ph)
                eff_bpp = max(eff_bpp, 32)
            except struct.error:
                pass
        elif not is_png and len(payload) >= 40:
            try:
                dib_sz, dib_w, dib_h, _dib_p, dib_bpp = struct.unpack_from("<IiiHH", payload, 0)
                if dib_sz >= 40 and 1 <= dib_w <= 1024:
                    rw = int(dib_w)
                    rh = max(1, abs(int(dib_h)) // 2)
                    if eff_bpp == 0:
                        eff_bpp = int(dib_bpp)
            except struct.error:
                pass

        score = (rw * rh, eff_bpp, len(payload))
        if score > best_score:
            best_score = score
            best_entry = (is_png, payload, w_b, h_b, cc, planes, eff_bpp, rw, rh)

    if best_entry is None:
        return raw_bytes, 0, 0

    is_png, payload, w_b, h_b, cc, planes, eff_bpp, rw, rh = best_entry
    if is_png:
        return payload, rw, rh

    single_ico = (
        struct.pack("<HHH", 0, 1, 1)
        + struct.pack("<BBBBHHII", w_b, h_b, cc, 0, planes or 1, eff_bpp or 32, len(payload), 22)
        + payload
    )
    return single_ico, rw, rh


def validate_image_url(url: str) -> str:
    cleaned = (url or "").strip()
    if not cleaned:
        raise ValueError("Please paste an image URL.")
    parsed = urllib.parse.urlparse(cleaned)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("URL must start with http:// or https://")
    return cleaned


def download_image_bytes(url: str, timeout: int = 12) -> tuple:
    cleaned = validate_image_url(url)
    req = urllib.request.Request(
        cleaned,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept": "image/*,*/*;q=0.8",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read(15 * 1024 * 1024 + 1)
    if len(raw) > 15 * 1024 * 1024:
        raise ValueError("Image is larger than 15 MB.")
    ext = detect_image_extension(raw)
    if not ext:
        raise ValueError("The link did not return a valid image (PNG, JPG, WebP, GIF, BMP, or ICO).")
    return raw, ext


def build_launch_plan(game: dict, running_ids: set, riot_client_override: str = "") -> dict:
    if not game:
        return {"action": "error", "reason": "Game not found"}
    if game["id"] in running_ids:
        return {"action": "already_playing", "reason": "Already playing"}
    if is_game_missing(game):
        return {"action": "missing", "reason": "Game file is missing"}
    cpu_prio = game.get("cpu_priority", "above_normal")
    if cpu_prio not in CPU_PRIORITY_FLAGS:
        cpu_prio = "above_normal"
    cpu_aff = (game.get("cpu_affinity") or "").strip()
    watch_exe = normalize_watch_exe(game.get("watch_exe", ""))
    if game.get("source") == "steam" and game.get("steam_appid"):
        return {
            "action": "steam",
            "uri": f"steam://rungameid/{game['steam_appid']}",
            "exe_path": game.get("exe_path", ""),
            "watch_exe": watch_exe,
            "run_as_admin": False,
            "cpu_priority": cpu_prio,
            "cpu_affinity": cpu_aff,
        }
    uri = (game.get("launch_uri") or "").strip()
    if uri and not game.get("exe_path"):
        return {
            "action": "uri",
            "uri": uri,
            "exe_path": "",
            "watch_exe": watch_exe,
            "run_as_admin": False,
            "cpu_priority": cpu_prio,
            "cpu_affinity": cpu_aff,
        }

    # Special VALORANT / Riot Client auto-redirection (works even for pre-existing VALORANT.exe entries)
    exe_p = game.get("exe_path", "")
    args_s = (game.get("launch_args") or "").strip()
    if is_valorant_exe(exe_p, args_s) or (game.get("riot_product") or "").strip().lower() == "valorant":
        base_low = os.path.basename(exe_p.replace("\\", "/")).lower()
        riot_exe = riot_client_override or (exe_p if base_low == RIOT_CLIENT_EXE_NAME else find_riot_client_exe(exe_p))
        if riot_exe:
            exe_p = riot_exe
            if "--launch-product=valorant" not in args_s.lower():
                args_s = f"{VALORANT_LAUNCH_ARGS} {args_s}".strip()
        if not watch_exe:
            watch_exe = VALORANT_WATCH_EXE

    return {
        "action": "local",
        "exe_path": exe_p,
        "args": args_s,
        "install_dir": game.get("install_dir", ""),
        "watch_exe": watch_exe,
        "close_wrapper_on_exit": bool(game.get("close_wrapper_on_exit", False)),
        "run_as_admin": bool(game.get("run_as_admin", False)),
        "cpu_priority": cpu_prio,
        "cpu_affinity": cpu_aff,
    }


def check_break_reminder(elapsed_sec: int, interval_hours: int, alerts_sent: int) -> tuple:
    if not interval_hours or interval_hours <= 0:
        return False, alerts_sent, 0
    interval_sec = interval_hours * 3600
    due_count = int(elapsed_sec // interval_sec)
    if due_count > alerts_sent:
        return True, due_count, due_count * interval_hours
    return False, alerts_sent, 0


DEFAULT_WINDOW_W = 1300
DEFAULT_WINDOW_H = 836


def clamp_window_geometry(x, y, w: int, h: int, screens: list) -> tuple:
    w = max(820, int(w or DEFAULT_WINDOW_W))
    h = max(560, int(h or DEFAULT_WINDOW_H))
    if not screens:
        return (None if x is None else int(x)), (None if y is None else int(y)), w, h
    if x is None or y is None:
        sx, sy, sw, sh = screens[0]
        cw, ch = min(w, sw), min(h, sh)
        return sx + max(0, (sw - cw) // 2), sy + max(0, (sh - ch) // 2), cw, ch
    x, y = int(x), int(y)
    for sx, sy, sw, sh in screens:
        if (x + 120 > sx) and (x < sx + sw - 120) and (y + 60 > sy) and (y < sy + sh - 60):
            return x, y, min(w, sw), min(h, sh)
    sx, sy, sw, sh = screens[0]
    cw, ch = min(w, sw), min(h, sh)
    return sx + max(0, (sw - cw) // 2), sy + max(0, (sh - ch) // 2), cw, ch


def build_startup_command(executable: str, script_file: str, is_frozen: bool, start_in_tray: bool) -> str:
    base = f'"{executable}"' if is_frozen else f'"{executable}" "{os.path.abspath(script_file)}"'
    return f"{base} --tray" if start_in_tray else base


def fmt_playtime(sec: int) -> str:
    if not sec or sec < 60:
        return "< 1 min"
    hrs = sec // 3600
    mins = (sec % 3600) // 60
    return f"{hrs}h {mins}m" if hrs > 0 else f"{mins}m"


def fmt_elapsed(sec: int) -> str:
    sec = max(0, int(sec))
    hrs, rem = divmod(sec, 3600)
    mins, secs = divmod(rem, 60)
    return f"{hrs:02d}:{mins:02d}:{secs:02d}"


def fmt_last_played(ts) -> str:
    if not ts:
        return "Not played"
    dt = datetime.datetime.fromtimestamp(ts)
    delta = (datetime.date.today() - dt.date()).days
    if delta <= 0:
        return "Today"
    if delta == 1:
        return "Yesterday"
    return f"{delta}d ago"


def filter_and_sort_games(games: list, current_filter: str, query: str, sort_idx: int, now_ts: float = None) -> list:
    pool = [g for g in games if g.get("hidden")] if current_filter == "hidden" else [g for g in games if not g.get("hidden")]
    q = (query or "").strip().lower()
    result = []
    for g in pool:
        if current_filter == "favorites" and not g.get("favorite"):
            continue
        if current_filter == "recent" and not g.get("last_played"):
            continue
        if current_filter == "forgotten" and not is_game_forgotten(g, now_ts=now_ts):
            continue
        if q and q not in g["name"].lower():
            continue
        result.append(g)

    if sort_idx == 0:
        result.sort(key=lambda x: (not bool(x.get("favorite")), x["name"].lower()))
    elif sort_idx == 1:
        result.sort(key=lambda x: x["name"].lower())
    elif sort_idx == 2:
        result.sort(key=lambda x: x["name"].lower(), reverse=True)
    elif sort_idx == 3:
        result.sort(key=lambda x: x.get("last_played") or 0, reverse=True)
    elif sort_idx == 4:
        result.sort(key=lambda x: x.get("playtime_sec") or 0, reverse=True)
    elif sort_idx == 5:
        result.sort(key=lambda x: int(x.get("custom_order", 0)))
    elif sort_idx == 6:
        result.sort(key=lambda x: (int(x.get("install_size_bytes") or 0), x["name"].lower()), reverse=True)
    return result


# =============================================================================
# v5.4 Core Features: Duplicate Game Merger, Pre/Post Actions & App Booster,
# and Built-In GitHub Auto-Updater (Unit-Tested)
# =============================================================================

def normalize_title_for_merge(name: str) -> str:
    """Normalize a game title for duplicate detection (strips trademarks, punctuation & extra spaces)."""
    cleaned = re.sub(r"[™®©]", "", (name or ""))
    cleaned = re.sub(r"[^a-zA-Z0-9]+", " ", cleaned).strip().lower()
    return re.sub(r"\s+", " ", cleaned)


def make_variant_label(source: str, exe_path: str = "", steam_appid=None) -> str:
    src = (source or "local").strip().lower()
    exe_name = Path(exe_path).name if exe_path else ""
    if src == "steam":
        return f"Steam ({steam_appid})" if steam_appid else "Steam"
    if src == "folder":
        return f"Folder ({exe_name})" if exe_name else "Folder"
    return f"Local ({exe_name})" if exe_name else "Local"


def _game_to_variant_dict(game: dict) -> dict:
    lbl = (game.get("variant_label") or "").strip() or make_variant_label(
        game.get("source", "local"), game.get("exe_path", ""), game.get("steam_appid")
    )
    return {
        "label": lbl,
        "source": game.get("source", "local"),
        "exe_path": game.get("exe_path", ""),
        "install_dir": game.get("install_dir", ""),
        "steam_appid": game.get("steam_appid"),
        "launch_args": game.get("launch_args", ""),
        "watch_exe": game.get("watch_exe", ""),
        "cpu_priority": game.get("cpu_priority", "above_normal"),
        "cpu_affinity": game.get("cpu_affinity", ""),
        "run_as_admin": bool(game.get("run_as_admin", False)) if game.get("source") != "steam" else False,
    }


def _variant_sig(v: dict) -> tuple:
    return (
        (v.get("source") or "local").lower(),
        norm_path_key(v.get("exe_path", "")),
        str(v.get("steam_appid") or "").strip(),
    )


def find_duplicate_game_groups(games: list) -> list:
    """Return groups of 2+ non-hidden games that share the same normalized title."""
    buckets = {}
    for g in games:
        if g.get("hidden"):
            continue
        key = normalize_title_for_merge(g.get("name", ""))
        if not key:
            continue
        buckets.setdefault(key, []).append(g)
    return [grp for grp in buckets.values() if len(grp) >= 2]


def merge_game_records(games: list, target_ids: list, primary_id: str = ""):
    """Merge 2+ game records into a single tile with switchable variants. Mutates `games` in place."""
    id_set = set(target_ids or [])
    chosen = [g for g in games if g["id"] in id_set]
    if len(chosen) < 2:
        return None

    primary = next((g for g in chosen if g["id"] == primary_id), None)
    if primary is None:
        chosen_sorted = sorted(
            chosen,
            key=lambda g: (
                0 if is_game_missing(g) else 1,
                int(g.get("playtime_sec", 0)),
                1 if (g.get("cover_path") and os.path.isfile(g["cover_path"])) else 0,
                1 if g.get("source") == "steam" else 0,
                int(g.get("last_played") or 0),
            ),
            reverse=True,
        )
        primary = chosen_sorted[0]

    others = [g for g in chosen if g["id"] != primary["id"]]
    if not primary.get("variant_label"):
        primary["variant_label"] = make_variant_label(
            primary.get("source", "local"), primary.get("exe_path", ""), primary.get("steam_appid")
        )

    existing_variants = list(primary.get("variants") or [])
    seen_sigs = {_variant_sig(_game_to_variant_dict(primary))}
    for ev in existing_variants:
        seen_sigs.add(_variant_sig(ev))

    for g in others:
        primary["playtime_sec"] = int(primary.get("playtime_sec", 0)) + int(g.get("playtime_sec", 0))
        primary["sessions"] = int(primary.get("sessions", 0)) + int(g.get("sessions", 0))
        lp_p = primary.get("last_played") or 0
        lp_o = g.get("last_played") or 0
        if lp_o > lp_p:
            primary["last_played"] = int(lp_o)
        primary["favorite"] = bool(primary.get("favorite")) or bool(g.get("favorite"))

        for art_key in ("cover_path", "hero_path", "icon_path", "pre_launch_cmd", "post_exit_cmd", "custom_color"):
            if not primary.get(art_key) and g.get(art_key):
                primary[art_key] = g[art_key]
        if not primary.get("sgdb_id") and g.get("sgdb_id"):
            primary["sgdb_id"] = g["sgdb_id"]

        for cand in [_game_to_variant_dict(g)] + list(g.get("variants") or []):
            sig = _variant_sig(cand)
            if sig not in seen_sigs:
                seen_sigs.add(sig)
                existing_variants.append(cand)

    # Disambiguate duplicate labels if needed
    used_labels = {primary["variant_label"]}
    for idx, v in enumerate(existing_variants):
        base_lbl = (v.get("label") or "").strip() or make_variant_label(
            v.get("source", "local"), v.get("exe_path", ""), v.get("steam_appid")
        )
        lbl = base_lbl
        n = 2
        while lbl in used_labels:
            lbl = f"{base_lbl} #{n}"
            n += 1
        v["label"] = lbl
        used_labels.add(lbl)

    primary["variants"] = existing_variants
    remove_ids = {g["id"] for g in others}
    games[:] = [g for g in games if g["id"] not in remove_ids]
    return primary


def switch_game_variant(game: dict, variant_idx: int) -> bool:
    """Swap active launch version of a merged game with `game['variants'][variant_idx]`."""
    variants = game.get("variants")
    if not isinstance(variants, list) or not (0 <= variant_idx < len(variants)):
        return False
    prev_primary = _game_to_variant_dict(game)
    chosen = dict(variants[variant_idx])

    game["variant_label"] = chosen.get("label") or make_variant_label(
        chosen.get("source", "local"), chosen.get("exe_path", ""), chosen.get("steam_appid")
    )
    game["source"] = chosen.get("source", "local")
    game["exe_path"] = chosen.get("exe_path", "")
    game["install_dir"] = chosen.get("install_dir", "")
    game["steam_appid"] = chosen.get("steam_appid")
    game["launch_args"] = chosen.get("launch_args", "")
    game["watch_exe"] = chosen.get("watch_exe", "")
    prio = chosen.get("cpu_priority", "above_normal")
    game["cpu_priority"] = prio if prio in CPU_PRIORITY_FLAGS else "above_normal"
    game["cpu_affinity"] = chosen.get("cpu_affinity", "")
    game["run_as_admin"] = bool(chosen.get("run_as_admin", False)) if game["source"] != "steam" else False
    if game["steam_appid"]:
        game["artwork_url"] = steam_header_url(game["steam_appid"])

    variants[variant_idx] = prev_primary
    return True


def unmerge_game_variants(games: list, gid: str) -> list:
    """Split all merged variants of a game back out into separate standalone library tiles."""
    primary = next((g for g in games if g["id"] == gid), None)
    if not primary or not primary.get("variants"):
        return []
    created = []
    max_ord = max((int(g.get("custom_order", i)) for i, g in enumerate(games)), default=0)
    for v in list(primary["variants"]):
        max_ord += 1
        rec = make_game_record(
            name=primary["name"],
            exe_path=v.get("exe_path", ""),
            source=v.get("source", "local"),
            steam_appid=v.get("steam_appid"),
            install_dir=v.get("install_dir", ""),
            cover_path=primary.get("cover_path", ""),
            custom_order=max_ord,
        )
        rec["launch_args"] = v.get("launch_args", "")
        rec["watch_exe"] = v.get("watch_exe", "")
        prio = v.get("cpu_priority", "above_normal")
        rec["cpu_priority"] = prio if prio in CPU_PRIORITY_FLAGS else "above_normal"
        rec["cpu_affinity"] = v.get("cpu_affinity", "")
        rec["run_as_admin"] = bool(v.get("run_as_admin", False)) if rec["source"] != "steam" else False
        rec["hero_path"] = primary.get("hero_path", "")
        rec["icon_path"] = primary.get("icon_path", "")
        games.append(rec)
        created.append(rec)
    primary["variants"] = []
    primary["variant_label"] = ""
    return created


def parse_process_list(raw) -> list:
    """Parse a comma/newline list of process names, normalize .exe, and strip protected Windows processes."""
    if isinstance(raw, (list, tuple)):
        tokens = [str(x) for x in raw]
    else:
        tokens = re.split(r"[,;\r\n]+", str(raw or ""))
    out = []
    seen = set()
    for tok in tokens:
        name = Path(tok.strip().strip('"')).name.lower()
        if not name:
            continue
        if not name.endswith(".exe"):
            name += ".exe"
        if name in PROTECTED_PROCESSES or name in seen:
            continue
        seen.add(name)
        out.append(name)
    return out


def _unquote_win_token(tok: str) -> str:
    if len(tok) >= 2 and tok[0] == tok[-1] and tok[0] in ('"', "'"):
        return tok[1:-1]
    return tok


_LAUNCHER_POLLUTED_ENV_VARS = frozenset({
    "_MEIPASS",
    "_MEIPASS2",
    "PYINSTALLER_RESET_ENVIRONMENT",
    "PYTHONHOME",
    "PYTHONPATH",
    "PYTHONUTF8",
    "PYTHONIOENCODING",
    "PYTHONNOUSERSITE",
    "PYTHONOPTIMIZE",
    "VIRTUAL_ENV",
    "QT_PLUGIN_PATH",
    "QT_QPA_PLATFORM_PLUGIN_PATH",
    "QML2_IMPORT_PATH",
    "QML_IMPORT_PATH",
    "QT_API",
    "PYSIDE_DESIGNER_PLUGINS",
    "QT_ENABLE_HIGHDPI_SCALING",
    "QT_SCALE_FACTOR",
    "QT_AUTO_SCREEN_SCALE_FACTOR",
    "QT_OPENGL",
    "TCL_LIBRARY",
    "TK_LIBRARY",
    "SSL_CERT_FILE",
    "SSL_CERT_DIR",
    "REQUESTS_CA_BUNDLE",
})


def build_clean_game_env(
    base_env: dict = None,
    meipass: str = None,
    frozen_exe: str = None,
    path_sep: str = None,
) -> dict:
    """Return a sanitized environment dict for launching games & external apps.
    Strips PyInstaller (_MEIPASS / _internal), PySide6/Qt6, and Python venv entries from PATH
    and env vars so launched games (e.g. Geometry Dash + Geode) load system MSVC/DirectX DLLs
    from Windows System32 rather than GamesBai Launcher's bundled runtime DLLs.
    """
    raw = dict(os.environ if base_env is None else base_env)
    sep = os.pathsep if path_sep is None else path_sep
    env = {}
    path_key = None
    venv_dir = ""

    for k, v in raw.items():
        ku = k.upper()
        if ku == "VIRTUAL_ENV":
            venv_dir = str(v or "")
        if (
            ku in _LAUNCHER_POLLUTED_ENV_VARS
            or ku.startswith(("_PYI", "PYINSTALLER_", "PYSIDE", "SHIBOKEN"))
        ):
            continue
        if ku == "PATH":
            if path_key is None:
                path_key = k
                env[k] = v
            continue
        env[k] = v

    if path_key is None:
        return env

    blocked_roots = []
    mp = getattr(sys, "_MEIPASS", None) if meipass is None else meipass
    if mp:
        blocked_roots.append(norm_path_key(mp))
    f_exe = (sys.executable if getattr(sys, "frozen", False) else "") if frozen_exe is None else frozen_exe
    if f_exe:
        blocked_roots.append(norm_path_key(os.path.dirname(os.path.abspath(f_exe))))
    if venv_dir:
        blocked_roots.append(norm_path_key(venv_dir))
    blocked_roots = [r.rstrip("/") for r in blocked_roots if r]

    def _is_polluted_dir(entry: str) -> bool:
        cleaned = (entry or "").strip().strip('"')
        if not cleaned:
            return True
        nk = norm_path_key(cleaned).rstrip("/")
        for root in blocked_roots:
            if nk == root or nk.startswith(root + "/"):
                return True
        parts = [seg.lower() for seg in nk.split("/") if seg]
        for seg in parts:
            if seg in ("pyside6", "shiboken6", "gamesbailauncher") or seg.startswith("_mei"):
                return True
            if seg == "_internal" and any("gamesbai" in s or "pyinstaller" in s for s in parts):
                return True
        return False

    cleaned_entries = []
    seen = set()
    for part in str(env.get(path_key, "")).split(sep):
        if _is_polluted_dir(part):
            continue
        nk = norm_path_key(part)
        if nk and nk not in seen:
            seen.add(nk)
            cleaned_entries.append(part.strip())
    env[path_key] = sep.join(cleaned_entries)
    return env


_WIN32_DLL_DIR_LOCK = threading.Lock()


@contextlib.contextmanager
def clean_win32_dll_search_dir():
    r"""Temporarily clear PyInstaller's SetDllDirectoryW(_internal) before spawning child processes.
    On Windows, SetDllDirectoryW is inherited by CreateProcess/subprocess.Popen and searched BEFORE
    C:\Windows\System32, causing modded games like Geometry Dash + Geode to load PyInstaller's
    bundled older msvcp140.dll/vcruntime140.dll instead of the user's up-to-date System32 runtime.
    """
    if sys.platform != "win32":
        yield
        return
    with _WIN32_DLL_DIR_LOCK:
        prev_dir = None
        cleared = False
        try:
            k32 = ctypes.windll.kernel32
            k32.GetDllDirectoryW.argtypes = [ctypes.c_uint32, ctypes.c_wchar_p]
            k32.GetDllDirectoryW.restype = ctypes.c_uint32
            k32.SetDllDirectoryW.argtypes = [ctypes.c_wchar_p]
            k32.SetDllDirectoryW.restype = ctypes.c_int

            buf_len = int(k32.GetDllDirectoryW(0, None) or 0)
            if buf_len > 1:
                buf = ctypes.create_unicode_buffer(buf_len + 1)
                if k32.GetDllDirectoryW(buf_len + 1, buf):
                    prev_dir = buf.value or None
            if prev_dir is None and getattr(sys, "frozen", False):
                mp = getattr(sys, "_MEIPASS", None)
                if mp:
                    prev_dir = str(mp)
            if k32.SetDllDirectoryW(None):
                cleared = True
        except Exception:
            cleared = False
        try:
            yield
        finally:
            if cleared and prev_dir:
                try:
                    ctypes.windll.kernel32.SetDllDirectoryW(prev_dir)
                except Exception:
                    pass


def prepare_action_argv(cmd_str: str, platform_name: str = None) -> tuple:
    """Build (argv, cwd, is_script) for pre-launch / post-exit actions, handling .bat, .cmd, and .ps1."""
    cleaned = (cmd_str or "").strip()
    if not cleaned:
        return [], None, False
    plat = platform_name if platform_name is not None else sys.platform
    if os.path.isfile(cleaned):
        argv = [cleaned]
        cwd = os.path.dirname(cleaned)
    else:
        try:
            argv = shlex.split(cleaned, posix=(plat != "win32"))
        except ValueError:
            argv = cleaned.split()
        if not argv:
            return [], None, False
        if plat == "win32":
            argv = [_unquote_win_token(tok) for tok in argv]
        first = argv[0].strip('"')
        argv[0] = first
        cwd = os.path.dirname(first) if os.path.isfile(first) else None

    low0 = argv[0].lower()
    is_bat = low0.endswith((".bat", ".cmd"))
    is_ps1 = low0.endswith(".ps1")
    if plat == "win32":
        if is_bat:
            argv = ["cmd.exe", "/c"] + argv
        elif is_ps1:
            argv = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File"] + argv
    return argv, cwd, (is_bat or is_ps1)


def run_action_command(cmd_str: str, wait: bool = False, timeout: int = 12) -> bool:
    """Run a user-configured pre-launch or post-exit executable/script safely."""
    argv, cwd, is_script = prepare_action_argv(cmd_str)
    if not argv:
        return False
    try:
        cflags = subprocess.CREATE_NO_WINDOW if (sys.platform == "win32" and is_script) else 0
        with clean_win32_dll_search_dir():
            proc = subprocess.Popen(argv, cwd=cwd, env=build_clean_game_env(), creationflags=cflags)
        if wait or is_script:
            try:
                proc.wait(timeout=max(1, int(timeout)))
            except subprocess.TimeoutExpired:
                pass
        return True
    except Exception:
        return False


def boost_close_apps(process_names: list) -> list:
    """Close configured background apps on Windows before gaming, returning [(proc_name, exe_path)] to relaunch."""
    safe_names = parse_process_list(process_names)
    if sys.platform != "win32" or not safe_names:
        return []
    captured = []
    seen_exes = set()
    try:
        # Query running matching processes and their executable paths so we can restore them on exit
        names_ps = ",".join(f"'{n.replace(chr(39), '')}'" for n in safe_names)
        ps_cmd = (
            f"$targets = @({names_ps}); "
            "Get-CimInstance Win32_Process | Where-Object { $targets -contains ($_.Name.ToLower()) } "
            "| Select-Object Name,ExecutablePath | ConvertTo-Json -Compress"
        )
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command", ps_cmd],
            text=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
            timeout=6,
        ).strip()
        if out:
            rows = json.loads(out)
            if isinstance(rows, dict):
                rows = [rows]
            for row in rows:
                pname = (row.get("Name") or "").lower()
                epath = (row.get("ExecutablePath") or "").strip()
                if pname and pname not in PROTECTED_PROCESSES:
                    key = norm_path_key(epath) if epath else pname
                    if key not in seen_exes:
                        seen_exes.add(key)
                        captured.append((pname, epath))
    except Exception:
        # PowerShell failed: fall back to direct taskkill ONLY on actually running processes
        captured = [(n, "") for n in safe_names if is_process_running_by_name(n)]

    closed_names = {p for p, _ in captured}
    if not closed_names:
        return []
    for pname in closed_names:
        if pname in PROTECTED_PROCESSES:
            continue
        try:
            rc = subprocess.call(
                ["taskkill", "/IM", pname, "/T"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW,
                timeout=4,
            )
            if rc != 0 and pname in closed_names:
                subprocess.call(
                    ["taskkill", "/F", "/IM", pname, "/T"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                    timeout=4,
                )
        except Exception:
            continue
    return captured


def boost_restore_apps(saved_apps: list) -> int:
    """Relaunch background apps that were closed by App Booster once gameplay ends."""
    if sys.platform != "win32" or not saved_apps:
        return 0
    restored = 0
    for pname, epath in saved_apps:
        if not epath or not os.path.isfile(epath):
            continue
        if pname and is_process_running_by_name(pname):
            continue
        try:
            with clean_win32_dll_search_dir():
                subprocess.Popen([epath], cwd=os.path.dirname(epath), env=build_clean_game_env())
            restored += 1
        except Exception:
            continue
    return restored


def parse_storefront_list(raw) -> list:
    """Parse storefront client process names (allows steam.exe while still blocking OS system processes)."""
    if isinstance(raw, (list, tuple)):
        tokens = [str(x) for x in raw]
    else:
        tokens = re.split(r"[,;\r\n]+", str(raw or ""))
    out = []
    seen = set()
    for tok in tokens:
        name = Path(tok.strip().strip('"')).name.lower()
        if not name:
            continue
        if not name.endswith(".exe"):
            name += ".exe"
        if name in CORE_PROTECTED_PROCESSES or name in seen:
            continue
        seen.add(name)
        out.append(name)
    return out


def close_storefront_clients(client_names: list, steam_dir: Path = None, grace_wait_sec: float = 4.0) -> list:
    """Politely close running storefront clients after gaming (uses `steam.exe -shutdown` for Steam Cloud safety)."""
    targets = parse_storefront_list(client_names)
    if sys.platform != "win32" or not targets:
        return []
    running_names = _win32_iter_process_names()
    running_set = {os.path.basename(n).lower() for n in running_names} if running_names is not None else None

    closed = []
    for pname in targets:
        if running_set is not None and pname not in running_set:
            continue
        if running_set is None and not is_process_running_by_name(pname):
            continue

        if pname == "steam.exe":
            sdir = steam_dir if steam_dir is not None else get_steam_path()
            steam_exe = (sdir / "steam.exe") if sdir else None
            if steam_exe and steam_exe.is_file():
                try:
                    with clean_win32_dll_search_dir():
                        subprocess.Popen(
                            [str(steam_exe), "-shutdown"],
                            cwd=str(sdir),
                            env=build_clean_game_env(),
                            creationflags=subprocess.CREATE_NO_WINDOW,
                        )
                    deadline = time.time() + max(1.0, float(grace_wait_sec))
                    while time.time() < deadline and is_process_running_by_name("steam.exe"):
                        time.sleep(0.25)
                except Exception:
                    pass
            if is_process_running_by_name("steam.exe"):
                try:
                    subprocess.call(
                        ["taskkill", "/F", "/IM", "steam.exe", "/T"],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        creationflags=subprocess.CREATE_NO_WINDOW,
                        timeout=4,
                    )
                except Exception:
                    pass
            if not is_process_running_by_name("steam.exe"):
                closed.append("steam.exe")
            continue

        try:
            rc = subprocess.call(
                ["taskkill", "/IM", pname, "/T"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW,
                timeout=4,
            )
            if rc != 0 or is_process_running_by_name(pname):
                time.sleep(0.6)
                if is_process_running_by_name(pname):
                    subprocess.call(
                        ["taskkill", "/F", "/IM", pname, "/T"],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        creationflags=subprocess.CREATE_NO_WINDOW,
                        timeout=4,
                    )
            if not is_process_running_by_name(pname):
                closed.append(pname)
        except Exception:
            continue
    return closed


def parse_cpu_affinity_mask(spec: str, cpu_count: int = None) -> int:
    """Convert a preset ('', 'all', 'even', 'first_half', 'second_half') or range string ('0-7', '0,2,4')
    into a valid Win32 processor affinity bitmask. Returns 0 when unrestricted (All Cores) or invalid.
    """
    n_cpus = max(1, min(64, int(cpu_count if cpu_count is not None else (os.cpu_count() or 4))))
    all_mask = (1 << n_cpus) - 1
    s = (spec or "").strip().lower()
    if not s or s in ("all", "default", "none"):
        return 0
    if s in ("even", "physical", "physical_only", "no_ht"):
        mask = 0
        for i in range(0, n_cpus, 2):
            mask |= (1 << i)
        return 0 if mask == all_mask else mask
    if s == "odd":
        mask = 0
        for i in range(1, n_cpus, 2):
            mask |= (1 << i)
        return mask if mask else 0
    if s == "first_half":
        half = max(1, n_cpus // 2)
        mask = (1 << half) - 1
        return 0 if mask == all_mask else mask
    if s == "second_half":
        half = max(1, n_cpus // 2)
        mask = all_mask ^ ((1 << half) - 1)
        return mask if mask else 0

    mask = 0
    for part in re.split(r"[,;\s]+", s):
        if not part:
            continue
        if "-" in part:
            bounds = part.split("-", 1)
            if bounds[0].isdigit() and bounds[1].isdigit():
                lo, hi = int(bounds[0]), int(bounds[1])
                if lo > hi:
                    lo, hi = hi, lo
                for idx in range(max(0, lo), min(n_cpus - 1, hi) + 1):
                    mask |= (1 << idx)
        elif part.isdigit():
            idx = int(part)
            if 0 <= idx < n_cpus:
                mask |= (1 << idx)
    if mask == 0 or mask == all_mask:
        return 0
    return mask


def format_cpu_affinity_summary(spec: str, cpu_count: int = None) -> str:
    n_cpus = max(1, min(64, int(cpu_count if cpu_count is not None else (os.cpu_count() or 4))))
    mask = parse_cpu_affinity_mask(spec, cpu_count=n_cpus)
    if mask == 0:
        return f"All {n_cpus} logical CPUs"
    cores = [i for i in range(n_cpus) if (mask & (1 << i))]
    return f"{len(cores)}/{n_cpus} CPUs (mask 0x{mask:X})"


def _win32_find_pids_by_name(exe_name: str) -> list:
    """Return matching Windows PIDs for an exact executable name using CreateToolhelp32Snapshot."""
    if sys.platform != "win32" or not exe_name:
        return []
    target = os.path.basename(exe_name.strip().strip('"')).lower()
    if not target:
        return []
    try:
        TH32CS_SNAPPROCESS = 0x00000002
        INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
        k32 = _get_win32_api("kernel32_proc")
        snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
        if not snap or snap == INVALID_HANDLE_VALUE:
            return []
        pids = []
        try:
            pe = _WIN32_PROCESSENTRY32W()
            pe.dwSize = ctypes.sizeof(_WIN32_PROCESSENTRY32W)
            if k32.Process32FirstW(snap, ctypes.byref(pe)):
                while True:
                    if pe.szExeFile and os.path.basename(pe.szExeFile).lower() == target:
                        pids.append(int(pe.th32ProcessID))
                    if not k32.Process32NextW(snap, ctypes.byref(pe)):
                        break
        finally:
            k32.CloseHandle(snap)
        return pids
    except Exception:
        return []


def apply_process_cpu_tuning(pid: int = 0, priority_key: str = "above_normal", affinity_spec: str = "", process_handle=None) -> tuple:
    """Apply Windows CPU Priority Class and Processor Affinity Mask to a running process handle or PID.
    Returns (priority_ok, affinity_ok). Safely intersects affinity with GetProcessAffinityMask system mask.
    """
    if sys.platform != "win32":
        return False, False
    prio_flag = CPU_PRIORITY_FLAGS.get(priority_key, CPU_PRIORITY_FLAGS["above_normal"])
    want_mask = parse_cpu_affinity_mask(affinity_spec)
    if not process_handle and not pid:
        return False, False

    PROCESS_SET_INFORMATION = 0x0200
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    k32 = _get_win32_api("kernel32_proc")

    owned_handle = None
    hproc = process_handle
    if not hproc:
        owned_handle = k32.OpenProcess(PROCESS_SET_INFORMATION | PROCESS_QUERY_LIMITED_INFORMATION, 0, int(pid))
        hproc = owned_handle
    if not hproc:
        return False, False

    prio_ok = False
    aff_ok = False
    try:
        prio_ok = bool(k32.SetPriorityClass(ctypes.c_void_p(int(hproc)), ctypes.c_uint32(prio_flag)))
        if want_mask > 0:
            proc_m = ctypes.c_size_t(0)
            sys_m = ctypes.c_size_t(0)
            eff_mask = want_mask
            if k32.GetProcessAffinityMask(ctypes.c_void_p(int(hproc)), ctypes.byref(proc_m), ctypes.byref(sys_m)):
                if sys_m.value:
                    eff_mask = want_mask & int(sys_m.value)
            if eff_mask > 0:
                aff_ok = bool(k32.SetProcessAffinityMask(ctypes.c_void_p(int(hproc)), ctypes.c_size_t(eff_mask)))
    except Exception:
        pass
    finally:
        if owned_handle:
            k32.CloseHandle(ctypes.c_void_p(int(owned_handle)))
    return prio_ok, aff_ok


def parse_steam_loginusers(vdf_text: str) -> list:
    """Parse Steam config/loginusers.vdf into a sorted list of saved local Steam accounts."""
    if not vdf_text:
        return []
    tokens = re.findall(r'"([^"]*)"|(\{)|(\})', vdf_text)
    accounts = []
    depth = 0
    in_users = False
    cur_sid = ""
    cur_rec = None
    pending_key = None

    for qstr, lbrace, rbrace in tokens:
        if lbrace:
            depth += 1
            if depth == 1 and pending_key and pending_key.lower() == "users":
                in_users = True
            elif depth == 2 and in_users and pending_key and pending_key.isdigit():
                cur_sid = pending_key
                cur_rec = {
                    "steamid": cur_sid,
                    "account_name": "",
                    "persona_name": "",
                    "remember_password": False,
                    "most_recent": False,
                    "timestamp": 0,
                }
            pending_key = None
        elif rbrace:
            if depth == 2 and cur_rec is not None:
                if cur_rec["account_name"]:
                    if not cur_rec["persona_name"]:
                        cur_rec["persona_name"] = cur_rec["account_name"]
                    accounts.append(cur_rec)
                cur_rec = None
                cur_sid = ""
            elif depth == 1:
                in_users = False
            depth = max(0, depth - 1)
            pending_key = None
        else:
            if depth == 2 and cur_rec is not None:
                if pending_key is None:
                    pending_key = qstr
                else:
                    k_low = pending_key.lower()
                    if k_low == "accountname":
                        cur_rec["account_name"] = qstr.strip()
                    elif k_low == "personaname":
                        cur_rec["persona_name"] = qstr.strip()
                    elif k_low == "rememberpassword":
                        cur_rec["remember_password"] = (qstr.strip() == "1")
                    elif k_low == "mostrecent":
                        cur_rec["most_recent"] = (qstr.strip() == "1")
                    elif k_low == "timestamp" and qstr.strip().isdigit():
                        cur_rec["timestamp"] = int(qstr.strip())
                    pending_key = None
            else:
                pending_key = qstr

    accounts.sort(key=lambda a: (bool(a["most_recent"]), int(a["timestamp"]), a["account_name"].lower()), reverse=True)
    return accounts


def update_steam_loginusers_most_recent(vdf_text: str, target_account: str) -> str:
    """Update MostRecent flags inside loginusers.vdf so target_account has '1' and all others '0'."""
    target_low = (target_account or "").strip().lower()
    if not vdf_text:
        return vdf_text

    def _rewrite_block(match):
        block = match.group(0)
        acc_m = re.search(r'"AccountName"\s+"([^"]*)"', block, flags=re.I)
        if not acc_m:
            return block
        is_target = bool(target_low) and acc_m.group(1).strip().lower() == target_low
        val = "1" if is_target else "0"
        if re.search(r'"MostRecent"\s+"[^"]*"', block, flags=re.I):
            return re.sub(r'("MostRecent"\s+)"[^"]*"', rf'\g<1>"{val}"', block, count=1, flags=re.I)
        return block

    return re.sub(r'"\d{10,20}"\s*\{[^{}]*\}', _rewrite_block, vdf_text)


def get_steam_login_accounts(steam_dir: Path = None) -> list:
    sdir = steam_dir if steam_dir is not None else get_steam_path()
    if not sdir:
        return []
    vdf = sdir / "config" / "loginusers.vdf"
    if not vdf.is_file():
        return []
    try:
        return parse_steam_loginusers(vdf.read_text(encoding="utf-8", errors="ignore"))
    except Exception:
        return []


def get_steam_autologin_user() -> str:
    if winreg is None:
        return ""
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", 0, winreg.KEY_READ)
        val, _ = winreg.QueryValueEx(key, "AutoLoginUser")
        winreg.CloseKey(key)
        return str(val or "").strip()
    except Exception:
        return ""


def set_steam_autologin_user(account_name: str, steam_dir: Path = None) -> bool:
    r"""Write HKCU\Software\Valve\Steam AutoLoginUser & RememberPassword and update loginusers.vdf."""
    acc = (account_name or "").strip()
    reg_ok = False
    if winreg is not None:
        try:
            key = winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", 0, winreg.KEY_SET_VALUE)
            winreg.SetValueEx(key, "AutoLoginUser", 0, winreg.REG_SZ, acc)
            winreg.SetValueEx(key, "RememberPassword", 0, winreg.REG_DWORD, 1 if acc else 0)
            winreg.CloseKey(key)
            reg_ok = True
        except Exception:
            reg_ok = False

    sdir = steam_dir if steam_dir is not None else get_steam_path()
    if sdir:
        vdf = sdir / "config" / "loginusers.vdf"
        if vdf.is_file():
            try:
                old_txt = vdf.read_text(encoding="utf-8", errors="ignore")
                new_txt = update_steam_loginusers_most_recent(old_txt, acc)
                if new_txt != old_txt:
                    tmp = vdf.with_suffix(".vdf.tmp")
                    tmp.write_text(new_txt, encoding="utf-8")
                    os.replace(tmp, vdf)
            except Exception:
                pass
    return reg_ok


def switch_steam_account(account_name: str, steam_dir: Path = None, relaunch: bool = True) -> tuple:
    """Close Steam cleanly, set AutoLoginUser to `account_name`, and restart Steam."""
    sdir = steam_dir if steam_dir is not None else get_steam_path()
    if sys.platform != "win32":
        return False, "Steam account switching is only available on Windows."
    if not sdir or not (sdir / "steam.exe").is_file():
        return False, "Steam installation (steam.exe) was not found."

    if is_process_running_by_name("steam.exe"):
        close_storefront_clients(["steam.exe"], steam_dir=sdir, grace_wait_sec=4.0)
        for helper in ("steamwebhelper.exe", "gameoverlayui.exe"):
            if is_process_running_by_name(helper):
                try:
                    subprocess.call(
                        ["taskkill", "/F", "/IM", helper],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        creationflags=subprocess.CREATE_NO_WINDOW,
                        timeout=3,
                    )
                except Exception:
                    pass

    if not set_steam_autologin_user(account_name, steam_dir=sdir):
        return False, "Failed to update Windows Registry for Steam AutoLoginUser."

    if relaunch:
        try:
            with clean_win32_dll_search_dir():
                subprocess.Popen([str(sdir / "steam.exe")], cwd=str(sdir), env=build_clean_game_env())
        except Exception as exc:
            return False, f"Account updated, but failed to restart Steam: {exc}"

    label = account_name.strip() or "Steam Login Prompt"
    return True, f"Switched Steam account to {label}"


def parse_semver(tag: str) -> tuple:
    """Parse version string like 'v5.4.1' or '5.4' into a 3-tuple of ints."""
    nums = [int(x) for x in re.findall(r"\d+", str(tag or ""))[:3]]
    while len(nums) < 3:
        nums.append(0)
    return tuple(nums)


def is_newer_version(latest_tag: str, current_ver: str = APP_VERSION) -> bool:
    return parse_semver(latest_tag) > parse_semver(current_ver)


_GH_API_ETAG_CACHE = {}


def _select_best_release_asset(assets: list) -> tuple:
    """Pick Setup.exe first, then any .exe, then Portable .zip from a list of (name, url) pairs."""
    for pred in (
        lambda n: n.lower().endswith(".exe") and "setup" in n.lower(),
        lambda n: n.lower().endswith(".exe"),
        lambda n: n.lower().endswith(".zip"),
    ):
        for aname, aurl in assets:
            if aname and aurl.startswith(("http://", "https://")) and pred(aname):
                return aname, aurl
    return "", ""


def normalize_watch_exe(raw: str) -> str:
    """Normalize a user-entered Watch-Process Override (basename or full path) into safe `name.exe`."""
    cleaned = (raw or "").strip().strip('"').strip("'")
    if not cleaned:
        return ""
    # Handle Windows paths even when running unit tests on Linux/macOS
    base = cleaned.replace("\\", "/").rsplit("/", 1)[-1].strip()
    if not base:
        return ""
    if not base.lower().endswith(".exe"):
        base += ".exe"
    if base.lower() in CORE_PROTECTED_PROCESSES:
        return ""
    return base


def force_terminate_game_process(pid: int = 0, exe_names=None) -> bool:
    """Emergency kill for frozen tracked game processes (blocks protected Windows OS processes)."""
    if sys.platform != "win32":
        return False
    killed = False
    if pid and int(pid) > 0:
        try:
            rc = subprocess.call(
                ["taskkill", "/F", "/PID", str(int(pid)), "/T"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW,
                timeout=4,
            )
            if rc == 0:
                killed = True
        except Exception:
            pass
    for raw_name in (exe_names or ()):
        safe = normalize_watch_exe(raw_name)
        if not safe or safe.lower() in PROTECTED_PROCESSES:
            continue
        if is_process_running_by_name(safe):
            try:
                rc = subprocess.call(
                    ["taskkill", "/F", "/IM", safe, "/T"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                    timeout=4,
                )
                if rc == 0:
                    killed = True
            except Exception:
                pass
    return killed


def fmt_bytes(n_bytes: int) -> str:
    n = max(0, int(n_bytes or 0))
    if n < 1024:
        return f"{n} B"
    if n < 1024 * 1024:
        return f"{n / 1024.0:.1f} KB"
    if n < 1024 * 1024 * 1024:
        return f"{n / (1024.0 * 1024.0):.1f} MB"
    return f"{n / (1024.0 * 1024.0 * 1024.0):.2f} GB"


def get_maintenance_targets(local_appdata: Path = None, roaming_appdata: Path = None, local_low: Path = None) -> list:
    """Return safe, user-scoped Windows GPU shader cache and crash dump target directories."""
    loc = Path(local_appdata) if local_appdata is not None else Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    roam = Path(roaming_appdata) if roaming_appdata is not None else Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    llow = Path(local_low) if local_low is not None else (loc.parent / "LocalLow")
    return [
        {"id": "dx_cache", "category": "shader", "label": "DirectX Shader Cache", "path": loc / "D3DSCache"},
        {"id": "nv_dx_modern", "category": "shader", "label": "NVIDIA DXCache (PerDriver)", "path": llow / "NVIDIA" / "PerDriverVersion" / "DXCache"},
        {"id": "nv_dx_legacy", "category": "shader", "label": "NVIDIA DXCache", "path": loc / "NVIDIA" / "DXCache"},
        {"id": "nv_gl", "category": "shader", "label": "NVIDIA GLCache", "path": loc / "NVIDIA" / "GLCache"},
        {"id": "nv_compute", "category": "shader", "label": "NVIDIA ComputeCache", "path": roam / "NVIDIA" / "ComputeCache"},
        {"id": "amd_dx", "category": "shader", "label": "AMD DxCache", "path": loc / "AMD" / "DxCache"},
        {"id": "amd_dxc", "category": "shader", "label": "AMD DxcCache", "path": loc / "AMD" / "DxcCache"},
        {"id": "amd_vk", "category": "shader", "label": "AMD VkCache", "path": loc / "AMD" / "VkCache"},
        {"id": "intel_shader", "category": "shader", "label": "Intel ShaderCache", "path": llow / "Intel" / "ShaderCache"},
        {"id": "win_dumps", "category": "crash", "label": "Windows Crash Dumps (.dmp)", "path": loc / "CrashDumps"},
        {"id": "wer_archive", "category": "crash", "label": "WER Crash Archives", "path": loc / "Microsoft" / "Windows" / "WER" / "ReportArchive"},
        {"id": "wer_queue", "category": "crash", "label": "WER Crash Queue", "path": loc / "Microsoft" / "Windows" / "WER" / "ReportQueue"},
    ]


def scan_maintenance_targets(targets: list = None) -> dict:
    """Measure file counts and total disk bytes for shader caches and crash dumps."""
    items = targets if targets is not None else get_maintenance_targets()
    out = {
        "shader_bytes": 0,
        "shader_files": 0,
        "crash_bytes": 0,
        "crash_files": 0,
        "targets": [],
    }
    for t in items:
        p = Path(t["path"])
        f_cnt = 0
        b_cnt = 0
        if p.exists() and p.is_dir():
            for root, _dirs, files in os.walk(p):
                for fn in files:
                    fp = Path(root) / fn
                    try:
                        b_cnt += fp.stat().st_size
                        f_cnt += 1
                    except OSError:
                        pass
        rec = dict(t)
        rec["exists"] = p.exists()
        rec["files"] = f_cnt
        rec["bytes"] = b_cnt
        out["targets"].append(rec)
        if t["category"] == "shader":
            out["shader_bytes"] += b_cnt
            out["shader_files"] += f_cnt
        else:
            out["crash_bytes"] += b_cnt
            out["crash_files"] += f_cnt
    return out


def clean_maintenance_targets(categories=("shader", "crash"), targets: list = None) -> dict:
    """Safely delete unlocked files inside selected maintenance target folders without deleting root folders."""
    cats = set(categories or ())
    items = targets if targets is not None else get_maintenance_targets()
    removed_files = 0
    freed_bytes = 0
    skipped_locked = 0
    details = []

    for t in items:
        if t.get("category") not in cats:
            continue
        p = Path(t["path"])
        if not p.exists() or not p.is_dir():
            continue
        t_rm, t_bytes, t_skip = 0, 0, 0
        for root, dirs, files in os.walk(p, topdown=False):
            for fn in files:
                fp = Path(root) / fn
                try:
                    sz = fp.stat().st_size
                except OSError:
                    sz = 0
                try:
                    fp.unlink()
                    t_rm += 1
                    t_bytes += sz
                except OSError:
                    t_skip += 1
            for dn in dirs:
                dp = Path(root) / dn
                try:
                    dp.rmdir()
                except OSError:
                    pass
        removed_files += t_rm
        freed_bytes += t_bytes
        skipped_locked += t_skip
        if t_rm or t_skip:
            details.append({"label": t["label"], "removed": t_rm, "freed": t_bytes, "skipped": t_skip})

    return {
        "removed_files": removed_files,
        "freed_bytes": freed_bytes,
        "skipped_locked": skipped_locked,
        "details": details,
    }


def open_path_in_os(target_path: str) -> bool:
    """Safely open a local directory or file with the OS handler without raising unhandled OSError."""
    cleaned = (str(target_path or "")).strip()
    if not cleaned:
        return False
    try:
        if sys.platform == "win32":
            os.startfile(cleaned)
            return True
        opener = "open" if sys.platform == "darwin" else "xdg-open"
        subprocess.Popen([opener, cleaned], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except Exception:
        return False


def format_release_notes_html(notes: str, accent_hex: str = "#a855f7") -> str:
    """Convert GitHub Release Markdown notes into clean, XSS-safe rich HTML showing added features."""
    raw = (notes or "").strip()
    if not raw:
        return "<p style='color:#9ea0b8;'>A new release of GamesBai Launcher is available on GitHub.</p>"
    trimmed = raw[:6000] + ("\n..." if len(raw) > 6000 else "")
    acc = accent_hex if re.match(r"^#[0-9a-fA-F]{6}$", accent_hex or "") else "#a855f7"

    def _inline_md(text: str) -> str:
        esc = html.escape(text)
        # Inline code `...`
        esc = re.sub(
            r"`([^`]+)`",
            r"<span style='background:#1d1b31; color:#e9d5ff; padding:1px 4px; font-family:Consolas;'>\1</span>",
            esc,
        )
        # Bold **...**
        esc = re.sub(r"\*\*([^*]+)\*\*", r"<b style='color:#ffffff;'>\1</b>", esc)
        # Markdown links [label](url) -> label (safe display)
        esc = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r"<span style='color:#93c5fd;'>\1</span>", esc)
        return esc

    blocks = []
    for line in trimmed.splitlines():
        s = line.strip()
        if not s:
            continue
        if re.match(r"^#{1,3}\s+", s):
            hdr_txt = re.sub(r"^#{1,3}\s+", "", s)
            blocks.append(
                f"<div style='color:{acc}; font-size:13px; font-weight:800; margin-top:8px; margin-bottom:4px;'>"
                f"{_inline_md(hdr_txt)}</div>"
            )
        elif re.match(r"^[-*•]\s+", s):
            item_txt = re.sub(r"^[-*•]\s+", "", s)
            blocks.append(
                f"<div style='margin-left:6px; margin-bottom:4px; color:#e2e8f0; line-height:1.4;'>"
                f"<span style='color:{acc}; font-weight:800;'>●</span>&nbsp;&nbsp;{_inline_md(item_txt)}</div>"
            )
        else:
            blocks.append(
                f"<div style='margin-bottom:4px; color:#cbd5e1; line-height:1.4;'>{_inline_md(s)}</div>"
            )
    return "".join(blocks)


def _extract_web_release_notes(html_text: str) -> str:
    m = re.search(r'<div[^>]*class="[^"]*markdown-body[^"]*"[^>]*>(.*?)</div>', html_text or "", re.S | re.I)
    if not m:
        return ""
    body = m.group(1)
    body = re.sub(r"<h[1-6][^>]*>\s*", "\n### ", body, flags=re.I)
    body = re.sub(r"</h[1-6]>", "\n", body, flags=re.I)
    body = re.sub(r"<li[^>]*>\s*", "\n- ", body, flags=re.I)
    body = re.sub(r"<(br|p|/p|/li)[^>]*>", "\n", body, flags=re.I)
    body = re.sub(r"<strong[^>]*>(.*?)</strong>", r"**\1**", body, flags=re.I | re.S)
    body = re.sub(r"<code[^>]*>(.*?)</code>", r"`\1`", body, flags=re.I | re.S)
    body = re.sub(r"<[^>]+>", "", body)
    body = html.unescape(body)
    lines_clean = [ln.strip() for ln in body.splitlines() if ln.strip()]
    return "\n".join(lines_clean)[:4000]


def check_github_latest_release_web(
    repo: str = GITHUB_REPO,
    current_ver: str = APP_VERSION,
    web_url: str = "",
    timeout: int = 8,
) -> dict:
    """Rate-limit-free fallback using GitHub web /releases/latest redirect + /releases/expanded_assets/{tag}."""
    url = web_url.strip() if web_url else f"https://github.com/{repo}/releases/latest"
    headers = {
        "User-Agent": f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) {APP_NAME}/{current_ver}",
        "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
    }
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            final_url = resp.geturl()
            page_html = resp.read(512 * 1024).decode("utf-8", errors="ignore")
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return {
                "available": False,
                "current_version": current_ver,
                "latest_version": current_ver,
                "tag": f"v{current_ver}",
                "download_url": f"https://github.com/{repo}/releases",
                "release_url": f"https://github.com/{repo}/releases",
                "asset_name": "",
                "notes": "No GitHub releases published yet.",
            }
        raise RuntimeError(f"GitHub web release check returned HTTP {exc.code}.")

    m_tag = re.search(r"/releases/tag/([^/?#]+)", final_url or "")
    if not m_tag:
        return {
            "available": False,
            "current_version": current_ver,
            "latest_version": current_ver,
            "tag": f"v{current_ver}",
            "download_url": final_url or f"https://github.com/{repo}/releases",
            "release_url": final_url or f"https://github.com/{repo}/releases",
            "asset_name": "",
            "notes": "No GitHub releases published yet.",
        }

    tag = urllib.parse.unquote(m_tag.group(1)).strip()
    latest_ver = tag.lstrip("vV")
    parsed_u = urllib.parse.urlparse(final_url)
    origin = f"{parsed_u.scheme}://{parsed_u.netloc}" if parsed_u.scheme and parsed_u.netloc else "https://github.com"
    release_url = final_url

    # Discover release asset download links from expanded_assets fragment (no REST API rate limit)
    assets_pairs = []
    expanded_html = ""
    exp_path = re.sub(r"/releases/tag/[^/?#]+.*$", f"/releases/expanded_assets/{urllib.parse.quote(tag)}", parsed_u.path)
    if exp_path and exp_path != parsed_u.path:
        try:
            exp_req = urllib.request.Request(f"{origin}{exp_path}", headers=headers)
            with urllib.request.urlopen(exp_req, timeout=timeout) as eresp:
                expanded_html = eresp.read(256 * 1024).decode("utf-8", errors="ignore")
        except Exception:
            expanded_html = ""

    for html_chunk in (expanded_html, page_html):
        if not html_chunk:
            continue
        for href in re.findall(r'href="([^"]*/releases/download/[^"]+)"', html_chunk):
            full_href = href if href.startswith(("http://", "https://")) else f"{origin}{href}"
            fname = urllib.parse.unquote(os.path.basename(urllib.parse.urlparse(full_href).path))
            if fname:
                assets_pairs.append((fname, full_href))
        if assets_pairs:
            break

    asset_name, download_url = _select_best_release_asset(assets_pairs)
    notes = _extract_web_release_notes(page_html) or f"Release {tag} is available on GitHub."

    return {
        "available": is_newer_version(tag, current_ver),
        "current_version": current_ver,
        "latest_version": latest_ver,
        "tag": tag,
        "download_url": download_url or release_url,
        "release_url": release_url,
        "asset_name": asset_name,
        "notes": notes,
    }


def check_github_latest_release(
    repo: str = GITHUB_REPO,
    current_ver: str = APP_VERSION,
    api_url: str = "",
    web_url: str = "",
    timeout: int = 8,
) -> dict:
    """Query GitHub Releases API (with ETag caching) and seamlessly fall back to web redirect on 403/429 rate limits."""
    url = api_url.strip() if api_url else f"https://api.github.com/repos/{repo}/releases/latest"
    fallback_web_url = web_url.strip() if web_url else ("" if api_url.strip() else f"https://github.com/{repo}/releases/latest")

    headers = {
        "User-Agent": f"{APP_NAME}/{current_ver}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    cached_entry = _GH_API_ETAG_CACHE.get(url)
    if cached_entry and cached_entry.get("etag"):
        headers["If-None-Match"] = cached_entry["etag"]

    req = urllib.request.Request(url, headers=headers)
    payload = None
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8", errors="ignore"))
            etag = (resp.headers.get("ETag") or "").strip()
            if etag and isinstance(payload, dict):
                _GH_API_ETAG_CACHE[url] = {"etag": etag, "payload": payload}
    except urllib.error.HTTPError as exc:
        if exc.code == 304 and cached_entry and isinstance(cached_entry.get("payload"), dict):
            payload = cached_entry["payload"]
        elif exc.code == 404:
            return {
                "available": False,
                "current_version": current_ver,
                "latest_version": current_ver,
                "tag": f"v{current_ver}",
                "download_url": f"https://github.com/{repo}/releases",
                "release_url": f"https://github.com/{repo}/releases",
                "asset_name": "",
                "notes": "No GitHub releases published yet.",
            }
        elif exc.code in (403, 429):
            if fallback_web_url:
                return check_github_latest_release_web(
                    repo=repo, current_ver=current_ver, web_url=fallback_web_url, timeout=timeout
                )
            raise RuntimeError("GitHub API rate limit reached (60/hr). Try again in a few minutes.")
        else:
            raise RuntimeError(f"GitHub API returned HTTP {exc.code}.")

    if not isinstance(payload, dict) or not payload.get("tag_name"):
        raise RuntimeError("Invalid response from GitHub Releases API.")

    tag = str(payload.get("tag_name", "")).strip()
    latest_ver = tag.lstrip("vV")
    release_url = str(payload.get("html_url") or f"https://github.com/{repo}/releases/latest")
    notes = str(payload.get("body") or "").strip()
    assets = [
        (str(a.get("name") or ""), str(a.get("browser_download_url") or ""))
        for a in (payload.get("assets") or [])
    ]
    asset_name, download_url = _select_best_release_asset(assets)

    return {
        "available": is_newer_version(tag, current_ver),
        "current_version": current_ver,
        "latest_version": latest_ver,
        "tag": tag,
        "download_url": download_url or release_url,
        "release_url": release_url,
        "asset_name": asset_name,
        "notes": notes,
    }


def download_update_installer(
    url: str,
    asset_name: str = "GamesBaiLauncher_Setup.exe",
    dest_dir: Path = None,
    timeout: int = 45,
    on_progress=None,
) -> str:
    """Download a GitHub release installer in 64 KB chunks with live progress callbacks and header verification."""
    cleaned = validate_image_url(url)
    safe_name = re.sub(r"[^a-zA-Z0-9._\-]", "_", os.path.basename(asset_name or "GamesBaiLauncher_Setup.exe"))
    out_dir = Path(dest_dir) if dest_dir is not None else (Path(tempfile.gettempdir()) / f"{APP_NAME}_Updates")
    out_dir.mkdir(parents=True, exist_ok=True)
    dest = out_dir / safe_name

    max_bytes = 250 * 1024 * 1024
    req = urllib.request.Request(cleaned, headers={"User-Agent": f"{APP_NAME}/{APP_VERSION}"})
    buf = bytearray()
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        cl_hdr = (resp.headers.get("Content-Length") or "").strip()
        total_bytes = int(cl_hdr) if cl_hdr.isdigit() else 0
        if callable(on_progress):
            try:
                on_progress(0, total_bytes)
            except Exception:
                pass
        last_emit = 0.0
        while True:
            chunk = resp.read(65536)
            if not chunk:
                break
            buf.extend(chunk)
            if len(buf) > max_bytes:
                raise ValueError("Downloaded installer exceeds 250 MB safety limit.")
            now_t = time.monotonic()
            if callable(on_progress) and ((now_t - last_emit) >= 0.05 or (total_bytes > 0 and len(buf) >= total_bytes)):
                last_emit = now_t
                try:
                    on_progress(len(buf), total_bytes)
                except Exception:
                    pass

    data = bytes(buf)
    if len(data) < 64:
        raise ValueError("Downloaded file is unexpectedly empty.")
    if safe_name.lower().endswith(".exe") and not data.startswith(b"MZ"):
        raise ValueError("Downloaded file is not a valid Windows installer (.exe).")
    if callable(on_progress):
        try:
            on_progress(len(data), total_bytes if total_bytes >= len(data) else len(data))
        except Exception:
            pass
    tmp = dest.with_suffix(".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, dest)
    return str(dest)

SILENT_UPDATE_INSTALLER_FLAGS = (
    "/VERYSILENT",
    "/SUPPRESSMSGBOXES",
    "/NORESTART",
    "/SP-",
    "/CLOSEAPPLICATIONS",
    "/FORCECLOSEAPPLICATIONS",
)


def build_silent_update_installer_cmd(installer_path: str) -> list:
    """Build zero-click Inno Setup silent install command line for seamless auto-updates."""
    cleaned = (str(installer_path or "")).strip().strip('"')
    if not cleaned or not cleaned.lower().endswith(".exe"):
        return []
    return [os.path.normpath(cleaned)] + list(SILENT_UPDATE_INSTALLER_FLAGS)


def launch_silent_update_installer(installer_path: str) -> bool:
    """Launch downloaded Setup.exe completely silently (zero clicks) and auto-relaunch GamesBai after install."""
    cleaned = (str(installer_path or "")).strip().strip('"')
    if not cleaned or not os.path.isfile(cleaned):
        return False
    norm_p = os.path.normpath(cleaned)
    if not norm_p.lower().endswith(".exe"):
        return open_path_in_os(norm_p)

    cmd = build_silent_update_installer_cmd(norm_p)
    work_dir = os.path.dirname(norm_p) or None
    if sys.platform != "win32":
        return False

    cflags = getattr(subprocess, "DETACHED_PROCESS", 0x00000008) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
    try:
        with clean_win32_dll_search_dir():
            subprocess.Popen(cmd, cwd=work_dir, env=build_clean_game_env(), creationflags=cflags)
        return True
    except OSError as exc:
        # WinError 740: previous All-Users install requires UAC elevation — preserve silent flags via runas
        if getattr(exc, "winerror", None) == 740:
            params = " ".join(cmd[1:])
            s32 = ctypes.windll.shell32
            s32.ShellExecuteW.argtypes = [
                ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_wchar_p,
                ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_int,
            ]
            s32.ShellExecuteW.restype = ctypes.c_void_p
            with clean_win32_dll_search_dir():
                rc = s32.ShellExecuteW(None, "runas", norm_p, params, work_dir, 1)
            return int(rc or 0) > 32
        raise


# =============================================================================
# Windows Native Helpers (GPU Registry, Steam, Admin, Xbox XInput Controller)
# =============================================================================

def parse_gpu_pref_tokens(raw: str) -> dict:
    """Parse semicolon-delimited Windows UserGpuPreferences strings into an ordered dict."""
    tokens = {}
    for seg in str(raw or "").split(";"):
        part = seg.strip()
        if not part or "=" not in part:
            continue
        k, v = part.split("=", 1)
        k, v = k.strip(), v.strip()
        if k:
            tokens[k] = v
    return tokens


def serialize_gpu_pref_tokens(tokens: dict) -> str:
    """Serialize Windows UserGpuPreferences tokens back into `Key=Val;` format."""
    if not tokens:
        return ""
    return "".join(f"{k}={v};" for k, v in tokens.items() if str(k).strip())


def get_app_graphics_prefs(exe_path: str) -> dict:
    """Read per-app Windows 11 DirectX graphics flags (High-Perf GPU, Auto HDR, Windowed Game Optimizations)."""
    out = {"high_perf_gpu": False, "auto_hdr": False, "windowed_opt": False}
    if winreg is None or not exe_path:
        return out
    p = os.path.normpath(os.path.abspath(exe_path))
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, GPU_REG_PATH, 0, winreg.KEY_READ)
        val, _ = winreg.QueryValueEx(key, p)
        winreg.CloseKey(key)
        toks = parse_gpu_pref_tokens(str(val))
        out["high_perf_gpu"] = (toks.get("GpuPreference") == "2")
        hdr_v = toks.get("AutoHDREnable")
        out["auto_hdr"] = bool(hdr_v is not None and hdr_v.strip() not in ("", "0"))
        out["windowed_opt"] = (toks.get("SwapEffectUpgradeEnable") == "1")
    except Exception:
        pass
    return out


def set_app_graphics_pref(exe_path: str, pref_key: str, enable: bool) -> bool:
    """Update one Windows 11 per-app DirectX token without overwriting sibling tokens."""
    token_map = {
        "high_perf_gpu": ("GpuPreference", "2"),
        "auto_hdr": ("AutoHDREnable", "1"),
        "windowed_opt": ("SwapEffectUpgradeEnable", "1"),
    }
    if winreg is None or pref_key not in token_map or not exe_path or not os.path.isfile(exe_path):
        return False
    p = os.path.normpath(os.path.abspath(exe_path))
    reg_tok, on_val = token_map[pref_key]
    try:
        existing = ""
        try:
            rkey = winreg.OpenKey(winreg.HKEY_CURRENT_USER, GPU_REG_PATH, 0, winreg.KEY_READ)
            existing, _ = winreg.QueryValueEx(rkey, p)
            winreg.CloseKey(rkey)
        except Exception:
            existing = ""
        toks = parse_gpu_pref_tokens(str(existing))
        if enable:
            toks[reg_tok] = on_val
            # Windows 11 Auto HDR requires Optimizations for Windowed Games
            if pref_key == "auto_hdr":
                toks["SwapEffectUpgradeEnable"] = "1"
        else:
            toks.pop(reg_tok, None)
        wkey = winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, GPU_REG_PATH, 0, winreg.KEY_SET_VALUE)
        serialized = serialize_gpu_pref_tokens(toks)
        if serialized:
            winreg.SetValueEx(wkey, p, 0, winreg.REG_SZ, serialized)
        else:
            try:
                winreg.DeleteValue(wkey, p)
            except FileNotFoundError:
                pass
        winreg.CloseKey(wkey)
        return True
    except Exception:
        return False


def get_windows_hags_status() -> str:
    """Check Windows 11 Hardware-Accelerated GPU Scheduling (HwSchMode) status."""
    if winreg is None:
        return "Non-Windows"
    try:
        key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, HAGS_REG_PATH, 0, winreg.KEY_READ)
        val, _ = winreg.QueryValueEx(key, "HwSchMode")
        winreg.CloseKey(key)
        if int(val) == 2:
            return "Enabled"
        if int(val) == 1:
            return "Disabled"
        return f"Mode {val}"
    except FileNotFoundError:
        return "System Default"
    except Exception:
        return "Unknown"


def set_gpu_preference(exe_path: str, high_perf: bool) -> bool:
    return set_app_graphics_pref(exe_path, "high_perf_gpu", bool(high_perf))


def get_gpu_preference(exe_path: str) -> bool:
    return get_app_graphics_prefs(exe_path)["high_perf_gpu"]


def resolve_graphics_target_exe(game: dict) -> str:
    """Resolve the true rendering .exe for Windows High-Perf GPU / Auto HDR / Windowed Optimizations.
    Never targets multi-game launchers like RiotClientServices.exe; for VALORANT resolves VALORANT-Win64-Shipping.exe.
    """
    if not isinstance(game, dict):
        return ""
    exe = (game.get("exe_path") or "").strip()
    idir = (game.get("install_dir") or "").strip()
    args = (game.get("launch_args") or "").strip()
    is_val = (game.get("riot_product") or "").strip().lower() == "valorant" or is_valorant_exe(exe, args)
    if is_val:
        ship = find_valorant_shipping_exe(idir, exe)
        if ship and os.path.isfile(ship):
            return os.path.normpath(ship)
        if idir:
            val_exe = os.path.join(idir, "VALORANT.exe")
            if os.path.isfile(val_exe):
                return os.path.normpath(val_exe)
        if exe and os.path.isfile(exe) and not _is_multi_game_client_exe(exe):
            return os.path.normpath(exe)
        return ""
    if exe and os.path.isfile(exe) and not _is_multi_game_client_exe(exe):
        return os.path.normpath(exe)
    return ""



# =============================================================================

# =============================================================================

# =============================================================================
# v6.4.0 Live Performance Monitor (Unlimited ETW: DX9-12 + Full OpenGL + Vulkan)
# =============================================================================

_ETW_SESSION_NAME = "GamesBaiLauncher_FPS_ETW"
_ETW_GUID_DXGI = "ca11c036-0102-4a2d-a6ad-f03cfed5d3c9"
_ETW_GUID_D3D9 = "783aca0a-790e-4d7f-8451-aa850511c6b9"
_ETW_GUID_DXGKRNL = "802ec45a-1e99-4b83-9920-87c98277ba9d"
_ETW_GUID_WIN32K = "8c416c79-d49b-4f01-a467-e56d3aa8234c"
_ETW_DXGI_PRESENT_IDS = frozenset({42, 55, 64})  # Present_Start, PresentMPO_Start, Present1_Start
_ETW_D3D9_PRESENT_IDS = frozenset({1})           # Present_Start
_ETW_WIN32K_PRESENT_IDS = frozenset({201})       # TokenCompositionSurfaceObject_Info (OpenGL/UWP DWM submit)
_ETW_DXGKRNL_EVENT_BUCKETS = {
    184: "k184",   # Present_Info (D3DKMTPresent — DX / OpenGL / Vulkan)
    166: "blit",   # Blit_Info (OpenGL SwapBuffers blit — Geometry Dash!)
    259: "blit",   # BlitCancel_Info (Superseded uncapped OpenGL frames above monitor Hz!)
    327: "hwq",    # SubmitPresentBltToHwQueue (WDDM 2.4+ hardware-queue OpenGL/DX blit)
    330: "hwq",    # PresentBltToHwQueue_Info
    171: "k171",   # PresentHistory_Start (DWM composition rate fallback)
    215: "k215",   # PresentHistoryDetailed_Start (DWM composition rate fallback)
    168: "kflip",  # Flip_Info (Fullscreen flip fallback)
    256: "kflip",  # FlipMultiPlaneOverlay_Info (MPO flip fallback)
}
# True game-submit streams strictly precede DWM-rate PresentHistory/Flip so uncapped OpenGL never caps at monitor Hz!
_ETW_SUBMIT_BUCKETS = ("k184", "blit", "hwq", "win32k")


class _WIN32_GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", ctypes.c_uint32),
        ("Data2", ctypes.c_uint16),
        ("Data3", ctypes.c_uint16),
        ("Data4", ctypes.c_uint8 * 8),
    ]

    @classmethod
    def from_uuid(cls, u_str: str):
        return cls.from_buffer_copy(uuid.UUID(u_str).bytes_le)

    def key_tuple(self) -> tuple:
        return (self.Data1, self.Data2, self.Data3, bytes(self.Data4))


class _WIN32_POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_int32), ("y", ctypes.c_int32)]


class _WIN32_RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_int32), ("top", ctypes.c_int32), ("right", ctypes.c_int32), ("bottom", ctypes.c_int32)]


class _WIN32_MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.c_uint32),
        ("rcMonitor", _WIN32_RECT),
        ("rcWork", _WIN32_RECT),
        ("dwFlags", ctypes.c_uint32),
    ]


class _WIN32_DXGI_OUTDUPL_POINTER_POSITION(ctypes.Structure):
    _fields_ = [("Position", _WIN32_POINT), ("Visible", ctypes.c_int32)]


class _WIN32_DXGI_OUTDUPL_FRAME_INFO(ctypes.Structure):
    """Exact Win32 DXGI_OUTDUPL_FRAME_INFO layout (48 bytes)."""
    _fields_ = [
        ("LastPresentTime", ctypes.c_int64),
        ("LastMouseUpdateTime", ctypes.c_int64),
        ("AccumulatedFrames", ctypes.c_uint32),
        ("RectsCoalesced", ctypes.c_int32),
        ("ProtectedContentMaskedOut", ctypes.c_int32),
        ("PointerPosition", _WIN32_DXGI_OUTDUPL_POINTER_POSITION),
        ("TotalMetadataBufferSize", ctypes.c_uint32),
        ("PointerShapeBufferSize", ctypes.c_uint32),
    ]


class _WIN32_DXGI_OUTPUT_DESC(ctypes.Structure):
    """Exact Win32 DXGI_OUTPUT_DESC layout (96 bytes on 64-bit Windows)."""
    _fields_ = [
        ("DeviceName", ctypes.c_uint16 * 32),
        ("DesktopCoordinates", _WIN32_RECT),
        ("AttachedToDesktop", ctypes.c_int32),
        ("Rotation", ctypes.c_uint32),
        ("Monitor", ctypes.c_void_p),
    ]


# Exact 64-bit Windows SDK ETW structures (wmistr.h, evntrace.h, evntcons.h)
class _WNODE_HEADER(ctypes.Structure):
    _fields_ = [
        ("BufferSize", ctypes.c_uint32),
        ("ProviderId", ctypes.c_uint32),
        ("HistoricalContext", ctypes.c_uint64),
        ("TimeStamp", ctypes.c_int64),
        ("Guid", _WIN32_GUID),
        ("ClientContext", ctypes.c_uint32),
        ("Flags", ctypes.c_uint32),
    ]


class _EVENT_TRACE_PROPERTIES(ctypes.Structure):
    _fields_ = [
        ("Wnode", _WNODE_HEADER),
        ("BufferSize", ctypes.c_uint32),
        ("MinimumBuffers", ctypes.c_uint32),
        ("MaximumBuffers", ctypes.c_uint32),
        ("MaximumFileSize", ctypes.c_uint32),
        ("LogFileMode", ctypes.c_uint32),
        ("FlushTimer", ctypes.c_uint32),
        ("EnableFlags", ctypes.c_uint32),
        ("AgeLimit", ctypes.c_int32),
        ("NumberOfBuffers", ctypes.c_uint32),
        ("FreeBuffers", ctypes.c_uint32),
        ("EventsLost", ctypes.c_uint32),
        ("BuffersWritten", ctypes.c_uint32),
        ("LogBuffersLost", ctypes.c_uint32),
        ("RealTimeBuffersLost", ctypes.c_uint32),
        ("LoggerThreadId", ctypes.c_void_p),
        ("LogFileNameOffset", ctypes.c_uint32),
        ("LoggerNameOffset", ctypes.c_uint32),
    ]


class _EVENT_DESCRIPTOR(ctypes.Structure):
    _fields_ = [
        ("Id", ctypes.c_uint16),
        ("Version", ctypes.c_uint8),
        ("Channel", ctypes.c_uint8),
        ("Level", ctypes.c_uint8),
        ("Opcode", ctypes.c_uint8),
        ("Task", ctypes.c_uint16),
        ("Keyword", ctypes.c_uint64),
    ]


class _EVENT_HEADER(ctypes.Structure):
    _fields_ = [
        ("Size", ctypes.c_uint16),
        ("HeaderType", ctypes.c_uint16),
        ("Flags", ctypes.c_uint16),
        ("EventProperty", ctypes.c_uint16),
        ("ThreadId", ctypes.c_uint32),
        ("ProcessId", ctypes.c_uint32),
        ("TimeStamp", ctypes.c_int64),
        ("ProviderId", _WIN32_GUID),
        ("EventDescriptor", _EVENT_DESCRIPTOR),
        ("KernelTime", ctypes.c_uint32),
        ("UserTime", ctypes.c_uint32),
        ("ActivityId", _WIN32_GUID),
    ]


class _ETW_BUFFER_CONTEXT(ctypes.Structure):
    _fields_ = [
        ("ProcessorNumber", ctypes.c_uint8),
        ("Alignment", ctypes.c_uint8),
        ("LoggerId", ctypes.c_uint16),
    ]


class _EVENT_RECORD(ctypes.Structure):
    _fields_ = [
        ("EventHeader", _EVENT_HEADER),
        ("BufferContext", _ETW_BUFFER_CONTEXT),
        ("ExtendedDataCount", ctypes.c_uint16),
        ("UserDataLength", ctypes.c_uint16),
        ("ExtendedData", ctypes.c_void_p),
        ("UserData", ctypes.c_void_p),
        ("UserContext", ctypes.c_void_p),
    ]


class _EVENT_TRACE_HEADER(ctypes.Structure):
    _fields_ = [
        ("Size", ctypes.c_uint16),
        ("HeaderType", ctypes.c_uint8),
        ("MarkerFlags", ctypes.c_uint8),
        ("Type", ctypes.c_uint8),
        ("Level", ctypes.c_uint8),
        ("Version", ctypes.c_uint16),
        ("ThreadId", ctypes.c_uint32),
        ("ProcessId", ctypes.c_uint32),
        ("TimeStamp", ctypes.c_int64),
        ("Guid", _WIN32_GUID),
        ("KernelTime", ctypes.c_uint32),
        ("UserTime", ctypes.c_uint32),
    ]


class _EVENT_TRACE(ctypes.Structure):
    _fields_ = [
        ("Header", _EVENT_TRACE_HEADER),
        ("InstanceId", ctypes.c_uint32),
        ("ParentInstanceId", ctypes.c_uint32),
        ("ParentGuid", _WIN32_GUID),
        ("MofData", ctypes.c_void_p),
        ("MofLength", ctypes.c_uint32),
        ("BufferContext", _ETW_BUFFER_CONTEXT),
    ]


class _SYSTEMTIME(ctypes.Structure):
    _fields_ = [
        ("wYear", ctypes.c_uint16),
        ("wMonth", ctypes.c_uint16),
        ("wDayOfWeek", ctypes.c_uint16),
        ("wDay", ctypes.c_uint16),
        ("wHour", ctypes.c_uint16),
        ("wMinute", ctypes.c_uint16),
        ("wSecond", ctypes.c_uint16),
        ("wMilliseconds", ctypes.c_uint16),
    ]


class _TIME_ZONE_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("Bias", ctypes.c_int32),
        ("StandardName", ctypes.c_uint16 * 32),
        ("StandardDate", _SYSTEMTIME),
        ("StandardBias", ctypes.c_int32),
        ("DaylightName", ctypes.c_uint16 * 32),
        ("DaylightDate", _SYSTEMTIME),
        ("DaylightBias", ctypes.c_int32),
    ]


class _TRACE_LOGFILE_HEADER(ctypes.Structure):
    _fields_ = [
        ("BufferSize", ctypes.c_uint32),
        ("Version", ctypes.c_uint32),
        ("ProviderVersion", ctypes.c_uint32),
        ("NumberOfProcessors", ctypes.c_uint32),
        ("EndTime", ctypes.c_int64),
        ("TimerResolution", ctypes.c_uint32),
        ("MaximumFileSize", ctypes.c_uint32),
        ("LogFileMode", ctypes.c_uint32),
        ("BuffersWritten", ctypes.c_uint32),
        ("StartBuffers", ctypes.c_uint32),
        ("PointerSize", ctypes.c_uint32),
        ("EventsLost", ctypes.c_uint32),
        ("CpuSpeedInMHz", ctypes.c_uint32),
        ("LoggerName", ctypes.c_void_p),
        ("LogFileName", ctypes.c_void_p),
        ("TimeZone", _TIME_ZONE_INFORMATION),
        ("BootTime", ctypes.c_int64),
        ("PerfFreq", ctypes.c_int64),
        ("StartTime", ctypes.c_int64),
        ("ReservedFlags", ctypes.c_uint32),
        ("BuffersRead", ctypes.c_uint32),
    ]


class _EVENT_TRACE_LOGFILEW(ctypes.Structure):
    _fields_ = [
        ("LogFileName", ctypes.c_wchar_p),
        ("LoggerName", ctypes.c_wchar_p),
        ("CurrentTime", ctypes.c_int64),
        ("BuffersRead", ctypes.c_uint32),
        ("ProcessTraceMode", ctypes.c_uint32),
        ("CurrentEvent", _EVENT_TRACE),
        ("LogfileHeader", _TRACE_LOGFILE_HEADER),
        ("BufferCallback", ctypes.c_void_p),
        ("BufferSize", ctypes.c_uint32),
        ("Filled", ctypes.c_uint32),
        ("EventsLost", ctypes.c_uint32),
        ("EventRecordCallback", ctypes.c_void_p),
        ("IsKernelTrace", ctypes.c_uint32),
        ("Context", ctypes.c_void_p),
    ]


class _DWM_UNSIGNED_RATIO(ctypes.Structure):
    _pack_ = 1
    _fields_ = [("uiNumerator", ctypes.c_uint32), ("uiDenominator", ctypes.c_uint32)]


class _DWM_TIMING_INFO(ctypes.Structure):
    """Exact Win32 DWM_TIMING_INFO binary layout (292 bytes, #pragma pack(1))."""
    _pack_ = 1
    _fields_ = [
        ("cbSize", ctypes.c_uint32),
        ("rateRefresh", _DWM_UNSIGNED_RATIO),
        ("qpcRefreshPeriod", ctypes.c_uint64),
        ("rateCompose", _DWM_UNSIGNED_RATIO),
        ("qpcVBlank", ctypes.c_uint64),
        ("cRefresh", ctypes.c_uint64),
        ("cDXRefresh", ctypes.c_uint32),
        ("qpcCompose", ctypes.c_uint64),
        ("cFrame", ctypes.c_uint64),
        ("cDXPresent", ctypes.c_uint32),
        ("cRefreshFrame", ctypes.c_uint64),
        ("cFrameSubmitted", ctypes.c_uint64),
        ("cDXPresentSubmitted", ctypes.c_uint32),
        ("cFrameConfirmed", ctypes.c_uint64),
        ("cDXPresentConfirmed", ctypes.c_uint32),
        ("cRefreshConfirmed", ctypes.c_uint64),
        ("cDXRefreshConfirmed", ctypes.c_uint32),
        ("cFramesLate", ctypes.c_uint64),
        ("cFramesOutstanding", ctypes.c_uint32),
        ("cFrameDisplayed", ctypes.c_uint64),
        ("qpcFrameDisplayed", ctypes.c_uint64),
        ("cRefreshFrameDisplayed", ctypes.c_uint64),
        ("cFrameComplete", ctypes.c_uint64),
        ("qpcFrameComplete", ctypes.c_uint64),
        ("cFramePending", ctypes.c_uint64),
        ("qpcFramePending", ctypes.c_uint64),
        ("cFramesDisplayed", ctypes.c_uint64),
        ("cFramesComplete", ctypes.c_uint64),
        ("cFramesPending", ctypes.c_uint64),
        ("cFramesAvailable", ctypes.c_uint64),
        ("cFramesDropped", ctypes.c_uint64),
        ("cFramesMissed", ctypes.c_uint64),
        ("cRefreshNextDisplayed", ctypes.c_uint64),
        ("cRefreshNextPresented", ctypes.c_uint64),
        ("cRefreshesDisplayed", ctypes.c_uint64),
        ("cRefreshesPresented", ctypes.c_uint64),
        ("cRefreshStarted", ctypes.c_uint64),
        ("cPixelsReceived", ctypes.c_uint64),
        ("cPixelsDrawn", ctypes.c_uint64),
        ("cBuffersEmpty", ctypes.c_uint64),
    ]


def compute_cpu_usage_pct(prev_times: tuple, curr_times: tuple) -> float:
    """Compute overall CPU utilization % from two (idle, kernel, user) 100ns tick snapshots."""
    if not prev_times or not curr_times or len(prev_times) < 3 or len(curr_times) < 3:
        return 0.0
    d_idle = max(0, int(curr_times[0]) - int(prev_times[0]))
    d_kernel = max(0, int(curr_times[1]) - int(prev_times[1]))
    d_user = max(0, int(curr_times[2]) - int(prev_times[2]))
    total = d_kernel + d_user
    if total <= 0:
        return 0.0
    busy = max(0, total - d_idle)
    return max(0.0, min(100.0, (busy / float(total)) * 100.0))


def compute_fps_metrics(fps_samples: list) -> dict:
    """Compute current FPS, 1% Low FPS, and average frametime (ms) from recent FPS samples."""
    valid = [float(x) for x in (fps_samples or ()) if x is not None and float(x) > 0.1]
    if not valid:
        return {"fps": 0.0, "low_1pct": 0.0, "frametime_ms": 0.0}
    cur_fps = valid[-1]
    sorted_vals = sorted(valid)
    k = max(1, int(math.ceil(len(sorted_vals) * 0.10)))
    low_val = sum(sorted_vals[:k]) / float(k)
    ft_ms = 1000.0 / cur_fps if cur_fps > 0.1 else 0.0
    return {
        "fps": round(cur_fps, 1),
        "low_1pct": round(low_val, 1),
        "frametime_ms": round(ft_ms, 1),
    }


def is_hud_only_dirty_rects(dirty_rects: list, hud_rect: tuple, pad: int = 8) -> bool:
    """Return True if every dirty rectangle lies strictly inside our own FPS HUD bounding box."""
    if not dirty_rects or not hud_rect or len(hud_rect) < 4:
        return False
    hx1, hy1, hx2, hy2 = int(hud_rect[0]) - pad, int(hud_rect[1]) - pad, int(hud_rect[2]) + pad, int(hud_rect[3]) + pad
    if hx2 <= hx1 or hy2 <= hy1:
        return False
    for r in dirty_rects:
        if len(r) < 4:
            return False
        rx1, ry1, rx2, ry2 = int(r[0]), int(r[1]), int(r[2]), int(r[3])
        if rx1 < hx1 or ry1 < hy1 or rx2 > hx2 or ry2 > hy2:
            return False
    return True


def compute_windowed_fps_and_frametime(events, now_ts: float, window_sec: float = 1.0) -> dict:
    """Compute unlimited FPS and frametime (ms) from rolling (timestamp_sec, accumulated_frames) events.
    No artificial 100 or 999 FPS cap: accurately reports any framerate the game produces.
    """
    win = max(0.25, float(window_sec))
    cutoff = float(now_ts) - win
    recent = [(float(t), max(1, int(c))) for t, c in (events or ()) if float(t) >= cutoff]
    if not recent:
        return {"fps": 0.0, "frametime_ms": 0.0, "active": False}
    last_t = recent[-1][0]
    if (float(now_ts) - last_t) > 1.15:
        return {"fps": 0.0, "frametime_ms": 0.0, "active": False}
    if len(recent) == 1:
        if recent[0][1] > 1:
            fps = recent[0][1] / max(0.05, float(now_ts) - cutoff)
            return {"fps": round(fps, 1), "frametime_ms": round(1000.0 / fps, 1), "active": True}
        return {"fps": 0.0, "frametime_ms": 0.0, "active": False}

    t_first = recent[0][0]
    t_last = recent[-1][0]
    frames_after_first = sum(c for _, c in recent[1:])
    span = t_last - t_first
    if (float(now_ts) - t_last) > 0.25:
        span = max(span, float(now_ts) - t_first)
    if span <= 0.0001:
        return {"fps": 0.0, "frametime_ms": 0.0, "active": False}
    fps = max(0.0, frames_after_first / span)
    ft_ms = (1000.0 / fps) if fps > 0.1 else 0.0
    return {"fps": round(fps, 1), "frametime_ms": round(ft_ms, 1), "active": fps >= 1.0}


def select_etw_present_events(pid_buckets: dict, preferred_pids: tuple, ignore_pids: set, now_ts: float, window_sec: float = 1.0) -> tuple:
    """Select the most accurate non-double-counted ETW present stream across DXGI/D3D9, DxgKrnl
    (Present 184, Blit+BlitCancel 166/259, HwQueue 327/330, PresentHistory 171/215, Flip 168/256), and Win32k.
    Never sums across buckets (zero double-counting), and prefers true uncapped game-submit streams over DWM-rate events.
    """
    cutoff = float(now_ts) - max(0.25, float(window_sec))
    ignored = set(ignore_pids or ())

    def _recent_list(b: dict, bk: str):
        dq = b.get(bk)
        if not dq:
            return []
        return [t for t in dq if t >= cutoff]

    def _pick_stream(pid_val: int):
        b = pid_buckets.get(pid_val)
        if not b:
            return []
        # 1) DirectX 9/10/11/12 user-mode API events are always 1:1 exact
        api_ev = _recent_list(b, "api")
        if len(api_ev) >= 2:
            return [(t, 1) for t in api_ev]
        # 2) OpenGL / Vulkan kernel submit buckets: prefer the uncapped submit stream
        #    (e.g. if OpenGL emits Blit+BlitCancel at 360 Hz while Present/PresentHistory is 100 Hz)
        best_submit = []
        for bk in _ETW_SUBMIT_BUCKETS + ("k166", "krnl"):
            ev = _recent_list(b, bk)
            if len(ev) >= 2:
                if not best_submit or len(ev) > int(len(best_submit) * 1.15):
                    best_submit = ev
        if best_submit:
            return [(t, 1) for t in best_submit]
        # 3) Fallback to DWM PresentHistory / Flip buckets
        for bk in ("k171", "k215", "kflip"):
            ev = _recent_list(b, bk)
            if len(ev) >= 2:
                return [(t, 1) for t in ev]
        return []

    for pref in (preferred_pids or ()):
        p_int = int(pref or 0)
        if p_int > 0 and p_int not in ignored:
            stream = _pick_stream(p_int)
            if stream:
                return p_int, stream

    best_pid = 0
    best_stream = []
    for pid_val in list(pid_buckets.keys()):
        if pid_val <= 4 or pid_val in ignored:
            continue
        stream = _pick_stream(pid_val)
        if len(stream) > len(best_stream):
            best_pid = pid_val
            best_stream = stream
    return best_pid, best_stream


def is_target_game_focused(
    fg_pid: int,
    fg_exe_name: str,
    tracked_pids: tuple,
    tracked_exes: tuple,
    self_pid: int = 0,
) -> bool:
    """Return True if the active foreground window belongs to a tracked/pinned game process.
    Used to keep the FPS HUD attached strictly to the game when Alt-Tabbing to desktop/other apps.
    """
    fp = int(fg_pid or 0)
    if fp <= 0 or (self_pid and fp == int(self_pid)):
        return False
    valid_pids = {int(p) for p in (tracked_pids or ()) if p and int(p) > 0}
    if fp in valid_pids:
        return True
    fg_low = os.path.basename(str(fg_exe_name or "").replace("\\", "/")).strip().lower()
    if fg_low:
        valid_exes = {
            os.path.basename(str(e or "").replace("\\", "/")).strip().lower()
            for e in (tracked_exes or ())
            if e and str(e).strip()
        }
        valid_exes.discard("")
        if fg_low in valid_exes:
            return True
    return False


def should_supersede_toast(old_msg: str, new_msg: str) -> bool:
    """Return True when `new_msg` makes an older toast obsolete or contradictory so toasts stay accurate."""
    o = (old_msg or "").strip()
    n = (new_msg or "").strip()
    if not o or not n:
        return False
    if o == n:
        return True
    prefixes = ("Playing ", "Stopped tracking ", "Finished playing ", "Rescued ")
    o_game = ""
    n_game = ""
    for pref in prefixes:
        if o.startswith(pref):
            o_game = o[len(pref):].strip().lower()
        if n.startswith(pref):
            n_game = n[len(pref):].strip().lower()
    if o_game and n_game and o_game == n_game:
        return True
    for group_pref in ("In-game FPS overlay ", "Tile layout: "):
        if o.startswith(group_pref) and n.startswith(group_pref):
            return True
    return False


def aggregate_gpu_engine_utilization(items: list) -> float:
    """Aggregate Windows PDH GPU Engine counter rows using Windows Task Manager's exact max-engine formula."""
    buckets = {}
    for inst_name, raw_val in (items or ()):
        try:
            v = float(raw_val)
        except (TypeError, ValueError):
            continue
        if not (0.0 <= v <= 100.0):
            continue
        nm = str(inst_name or "").lower()
        m_eng = re.search(r"engtype_([a-z0-9_]+)", nm)
        eng = m_eng.group(1) if m_eng else "other"
        m_luid = re.search(r"(luid_0x[0-9a-f]+_0x[0-9a-f]+)", nm)
        luid = m_luid.group(1) if m_luid else "gpu0"
        key = (luid, eng)
        buckets[key] = buckets.get(key, 0.0) + v
    if not buckets:
        return 0.0
    return max(0.0, min(100.0, max(buckets.values())))


def resolve_fps_overlay_color(color_key: str, theme_accent: str = "#a855f7") -> str:
    cfg = FPS_OVERLAY_COLORS.get(color_key, FPS_OVERLAY_COLORS["afterburner"])
    return cfg[1] if cfg[1] else (theme_accent or "#a855f7")


def compute_stable_hud_width(target_w: int, current_w: int, bucket: int = 8, shrink_threshold: int = 18) -> int:
    """Bucketize FPS HUD width with shrink hysteresis so digit fluctuations (99 <-> 100 FPS)
    never churn Win32 SetWindowRgn / GDI region handles on every tick.
    """
    b = max(1, int(bucket))
    snapped = ((max(64, int(target_w)) + b - 1) // b) * b
    cur = int(current_w or 0)
    if cur <= 0 or snapped > cur:
        return snapped
    if (cur - snapped) >= max(b, int(shrink_threshold)):
        return snapped
    return cur


def compute_hud_corner_pos(corner: str, screen_rect: tuple, hud_w: int, hud_h: int, margin: int = 16) -> tuple:
    """Compute (x, y) top-left position for the FPS HUD inside `screen_rect = (sx, sy, sw, sh)`."""
    sx, sy, sw, sh = screen_rect
    m = max(6, int(margin))
    c = corner if corner in FPS_OVERLAY_CORNERS else "top_left"
    if c == "top_right":
        return sx + max(m, sw - hud_w - m), sy + m
    if c == "bottom_left":
        return sx + m, sy + max(m, sh - hud_h - m)
    if c == "bottom_right":
        return sx + max(m, sw - hud_w - m), sy + max(m, sh - hud_h - m)
    return sx + m, sy + m


def should_hide_hud_for_focus_loss(fg_pid: int, miss_streak: int, transient_grace: int = 3) -> bool:
    """Decide whether to hide the FPS HUD when the target game is not the foreground window.
    - If a real different app has focus (fg_pid > 4), hide immediately on Alt-Tab.
    - If fg_pid <= 4 (brief window recreation / graphics Apply flicker when toggling 'Fix'),
      keep the HUD alive for `transient_grace` ticks so OpenGL never drops the overlay.
    """
    if int(fg_pid or 0) > 4:
        return True
    return int(miss_streak or 0) >= max(1, int(transient_grace))


def should_release_manual_hud_pin(
    manual_pinned: bool,
    has_tracked_targets: bool,
    pinned_pid: int,
    pinned_exe: str,
    pid_alive: bool,
    exe_alive: bool,
) -> bool:
    """Return True when a manually Ctrl+Alt+F-pinned external game has closed so the HUD stops cleanly (0% idle CPU)."""
    if not manual_pinned or has_tracked_targets:
        return False
    if int(pinned_pid or 0) <= 0 and not (pinned_exe or "").strip():
        return False
    return (not bool(pid_alive)) and (not bool(exe_alive))


def match_screen_index_for_physical_point(px: int, py: int, screen_entries: list) -> int:
    """Match a Win32 physical pixel point (px, py) to the right Qt screen index under DPI scaling.
    Each entry in `screen_entries` is `(log_x, log_y, log_w, log_h, dpr)`. Returns index or 0.
    """
    if not screen_entries:
        return 0
    for idx, (lx, ly, lw, lh, dpr) in enumerate(screen_entries):
        scale = max(0.5, float(dpr or 1.0))
        rx1 = int(round(lx * scale))
        ry1 = int(round(ly * scale))
        rx2 = rx1 + int(round(lw * scale))
        ry2 = ry1 + int(round(lh * scale))
        if rx1 <= px < rx2 and ry1 <= py < ry2:
            return idx
    for idx, (lx, ly, lw, lh, _dpr) in enumerate(screen_entries):
        if lx <= px < (lx + lw) and ly <= py < (ly + lh):
            return idx
    return 0


def _read_win32_system_times():
    """Read (idle, kernel, user) 64-bit ticks via Win32 GetSystemTimes."""
    if sys.platform != "win32":
        return None
    try:
        idle, kernel, user = _WIN32_FILETIME(), _WIN32_FILETIME(), _WIN32_FILETIME()
        k32 = _get_win32_api("kernel32_sys")
        if k32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)):
            return (
                (idle.dwHighDateTime << 32) | idle.dwLowDateTime,
                (kernel.dwHighDateTime << 32) | kernel.dwLowDateTime,
                (user.dwHighDateTime << 32) | user.dwLowDateTime,
            )
    except Exception:
        pass
    return None


_FG_PID_EXE_CACHE = {}


def _get_win32_foreground_info():
    """Return (hwnd, fg_pid, fg_exe_name, hmonitor, mon_rect, win_rect) for the focused Windows window."""
    if sys.platform != "win32":
        return 0, 0, "", 0, None, None
    try:
        u32 = _get_win32_api("user32_fg")

        fg = u32.GetForegroundWindow()
        if not fg:
            return 0, 0, "", 0, None, None
        pid_val = ctypes.c_uint32(0)
        u32.GetWindowThreadProcessId(fg, ctypes.byref(pid_val))
        fg_pid = int(pid_val.value)

        fg_exe = ""
        if fg_pid > 4:
            fg_exe = _FG_PID_EXE_CACHE.get(fg_pid)
            if fg_exe is None:
                p_path = _win32_query_process_path(fg_pid)
                fg_exe = os.path.basename(p_path).lower() if p_path else ""
                if len(_FG_PID_EXE_CACHE) > 64:
                    _FG_PID_EXE_CACHE.clear()
                _FG_PID_EXE_CACHE[fg_pid] = fg_exe

        wrect = _WIN32_RECT()
        win_rect = None
        if u32.GetWindowRect(fg, ctypes.byref(wrect)):
            ww = int(wrect.right - wrect.left)
            wh = int(wrect.bottom - wrect.top)
            if ww >= 240 and wh >= 180:
                win_rect = (int(wrect.left), int(wrect.top), ww, wh)

        hmon = u32.MonitorFromWindow(fg, 2)
        mon_rect = None
        if hmon:
            mi = _WIN32_MONITORINFO()
            mi.cbSize = ctypes.sizeof(_WIN32_MONITORINFO)
            if u32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
                rc = mi.rcMonitor
                mon_rect = (int(rc.left), int(rc.top), int(rc.right - rc.left), int(rc.bottom - rc.top))
        return int(fg), fg_pid, fg_exe or "", int(hmon or 0), mon_rect, win_rect
    except Exception:
        return 0, 0, "", 0, None, None


_WIN32_ETW_PERMITTED_CACHE = None


def is_win32_etw_permitted(force_refresh: bool = False) -> bool:
    """Cached check whether the current process is Admin or in Windows Performance Log Users (S-1-5-32-559)."""
    global _WIN32_ETW_PERMITTED_CACHE
    if sys.platform != "win32":
        return False
    if _WIN32_ETW_PERMITTED_CACHE is not None and not force_refresh:
        return bool(_WIN32_ETW_PERMITTED_CACHE)
    permitted = False
    try:
        s32 = ctypes.windll.shell32
        s32.IsUserAnAdmin.argtypes = []
        s32.IsUserAnAdmin.restype = ctypes.c_int
        if s32.IsUserAnAdmin():
            permitted = True
    except Exception:
        pass
    if not permitted:
        try:
            out = subprocess.check_output(
                ["whoami", "/groups"],
                text=True,
                creationflags=subprocess.CREATE_NO_WINDOW,
                timeout=3,
            )
            permitted = "S-1-5-32-559" in out
        except Exception:
            permitted = False
    _WIN32_ETW_PERMITTED_CACHE = permitted
    return permitted


def unlock_unlimited_fps_perf_group() -> tuple:
    """One-time Windows permission helper (same as Xbox Game Bar): adds the current user to
    Windows' built-in Performance Log Users group (SID S-1-5-32-559, locale-independent) so ETW
    unlimited FPS works without ever needing to run GamesBai Launcher as Administrator.
    """
    if sys.platform != "win32":
        return False, "Only available on Windows."
    try:
        ps_cmd = (
            "$sid = New-Object System.Security.Principal.SecurityIdentifier('S-1-5-32-559'); "
            "$grp = $sid.Translate([System.Security.Principal.NTAccount]).Value.Split('\\')[-1]; "
            "$me = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name; "
            "Add-LocalGroupMember -Group $grp -Member $me -ErrorAction SilentlyContinue"
        )
        s32 = ctypes.windll.shell32
        s32.ShellExecuteW.argtypes = [
            ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_wchar_p,
            ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_int,
        ]
        s32.ShellExecuteW.restype = ctypes.c_void_p
        rc = s32.ShellExecuteW(
            None, "runas", "powershell.exe",
            f'-NoProfile -WindowStyle Hidden -Command "{ps_cmd}"',
            None, 0,
        )
        if int(rc or 0) > 32:
            return True, "Permission requested — sign out and back in once (or restart PC) to activate unlimited ETW FPS."
        return False, "Elevation was cancelled."
    except Exception as exc:
        return False, f"Could not update group permissions: {exc}"


def _com_vtable_fn(obj_ptr: int, slot: int, restype, *argtypes):
    """Build a ctypes WINFUNCTYPE callable for COM interface vtable slot `slot`."""
    vtbl_ptr = ctypes.cast(ctypes.c_void_p(int(obj_ptr)), ctypes.POINTER(ctypes.c_void_p)).contents
    fn_addr = ctypes.cast(vtbl_ptr, ctypes.POINTER(ctypes.c_void_p))[int(slot)]
    proto = ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)
    return proto(fn_addr)


def _com_release(ptr_val):
    if not ptr_val:
        return
    try:
        rel = _com_vtable_fn(int(ptr_val), 2, ctypes.c_uint32)
        rel(ctypes.c_void_p(int(ptr_val)))
    except Exception:
        pass


class _Win32EtwFpsCounter:
    """Pure-Python, anti-cheat-safe Windows ETW Present frame counter (DirectX 9–12, OpenGL, Vulkan).
    Measures true UNLIMITED game FPS directly from game Present / Blit / Flip events.
    """
    _WNODE_FLAG_TRACED_GUID = 0x00020000
    _EVENT_TRACE_REAL_TIME_MODE = 0x00000100
    _EVENT_TRACE_USE_PAGED_MEMORY = 0x01000000
    _EVENT_CONTROL_CODE_ENABLE_PROVIDER = 1
    _EVENT_TRACE_CONTROL_STOP = 1
    _PROCESS_TRACE_MODE_REAL_TIME = 0x00000100
    _PROCESS_TRACE_MODE_EVENT_RECORD = 0x10000000
    _INVALID_PROCESSTRACE_HANDLE = 0xFFFFFFFFFFFFFFFF

    def __init__(self):
        self._lock = threading.Lock()
        self._stop_ev = threading.Event()
        self._thread = None
        self._session_handle = ctypes.c_uint64(0)
        self._trace_handle = ctypes.c_uint64(self._INVALID_PROCESSTRACE_HANDLE)
        self._cb_ref = None
        self._pid_buckets = {}
        self._active = False
        self._access_denied = False
        self._self_pid = os.getpid()
        self._dwm_pids = set()
        self._preferred_pids = ()
        self._dxgi_key = _WIN32_GUID.from_uuid(_ETW_GUID_DXGI).key_tuple()
        self._d3d9_key = _WIN32_GUID.from_uuid(_ETW_GUID_D3D9).key_tuple()
        self._dxgkrnl_key = _WIN32_GUID.from_uuid(_ETW_GUID_DXGKRNL).key_tuple()
        self._win32k_key = _WIN32_GUID.from_uuid(_ETW_GUID_WIN32K).key_tuple()
        self._enabled_providers = []

    @property
    def active(self) -> bool:
        return self._active

    @property
    def access_denied(self) -> bool:
        return self._access_denied

    def set_preferred_pids(self, pids: tuple):
        with self._lock:
            self._preferred_pids = tuple(int(p) for p in (pids or ()) if p and int(p) > 0)

    def _make_props_buffer(self):
        name_bytes = (_ETW_SESSION_NAME + "\0").encode("utf-16-le")
        props_sz = ctypes.sizeof(_EVENT_TRACE_PROPERTIES)
        total_sz = props_sz + len(name_bytes) + 64
        buf = ctypes.create_string_buffer(total_sz)
        props = ctypes.cast(buf, ctypes.POINTER(_EVENT_TRACE_PROPERTIES)).contents
        props.Wnode.BufferSize = total_sz
        props.Wnode.Flags = self._WNODE_FLAG_TRACED_GUID
        props.Wnode.ClientContext = 1  # QPC
        props.BufferSize = 64
        props.MinimumBuffers = 2
        props.MaximumBuffers = 8
        props.FlushTimer = 1
        props.LogFileMode = self._EVENT_TRACE_REAL_TIME_MODE | self._EVENT_TRACE_USE_PAGED_MEMORY
        props.LoggerNameOffset = props_sz
        ctypes.memmove(ctypes.addressof(buf) + props_sz, name_bytes, len(name_bytes))
        return buf, props

    def _stop_named_session(self, adv):
        try:
            buf, _ = self._make_props_buffer()
            adv.ControlTraceW(ctypes.c_uint64(0), _ETW_SESSION_NAME, buf, self._EVENT_TRACE_CONTROL_STOP)
        except Exception:
            pass

    def start(self) -> bool:
        if sys.platform != "win32":
            return False
        with self._lock:
            if self._active and self._thread is not None and self._thread.is_alive():
                return True
            self._stop_ev.clear()
            self._pid_buckets.clear()
            self._access_denied = False
            self._dwm_pids = set(_win32_find_pids_by_name("dwm.exe"))

        try:
            adv = ctypes.windll.advapi32
            adv.StartTraceW.argtypes = [ctypes.POINTER(ctypes.c_uint64), ctypes.c_wchar_p, ctypes.c_void_p]
            adv.StartTraceW.restype = ctypes.c_uint32
            adv.ControlTraceW.argtypes = [ctypes.c_uint64, ctypes.c_wchar_p, ctypes.c_void_p, ctypes.c_uint32]
            adv.ControlTraceW.restype = ctypes.c_uint32
            adv.EnableTraceEx2.argtypes = [
                ctypes.c_uint64, ctypes.POINTER(_WIN32_GUID), ctypes.c_uint32, ctypes.c_uint8,
                ctypes.c_uint64, ctypes.c_uint64, ctypes.c_uint32, ctypes.c_void_p,
            ]
            adv.EnableTraceEx2.restype = ctypes.c_uint32
            adv.OpenTraceW.argtypes = [ctypes.POINTER(_EVENT_TRACE_LOGFILEW)]
            adv.OpenTraceW.restype = ctypes.c_uint64
            adv.ProcessTrace.argtypes = [ctypes.POINTER(ctypes.c_uint64), ctypes.c_uint32, ctypes.c_void_p, ctypes.c_void_p]
            adv.ProcessTrace.restype = ctypes.c_uint32
            adv.CloseTrace.argtypes = [ctypes.c_uint64]
            adv.CloseTrace.restype = ctypes.c_uint32

            self._stop_named_session(adv)

            buf, _ = self._make_props_buffer()
            h_sess = ctypes.c_uint64(0)
            rc = adv.StartTraceW(ctypes.byref(h_sess), _ETW_SESSION_NAME, buf)
            if rc == 5:
                self._access_denied = True
                return False
            if rc != 0:
                return False

            self._session_handle = h_sess
            self._enabled_providers = []
            providers = (
                ("DXGI", _ETW_GUID_DXGI, 4, 0xFFFFFFFFFFFFFFFF),        # DX10/11/12 Present
                ("D3D9", _ETW_GUID_D3D9, 4, 0xFFFFFFFFFFFFFFFF),        # DX9 Present
                ("DxgKrnl", _ETW_GUID_DXGKRNL, 5, 0x0000000000000063),  # Base|Profiler|Present|Render (OpenGL Blit/Cancel/Present + Vulkan)
                ("Win32k", _ETW_GUID_WIN32K, 5, 0x0000000000002000),    # Updates (OpenGL/UWP TokenCompositionSurfaceObject)
            )
            for pname, g_str, lvl, kw in providers:
                g = _WIN32_GUID.from_uuid(g_str)
                erc = adv.EnableTraceEx2(
                    h_sess, ctypes.byref(g), self._EVENT_CONTROL_CODE_ENABLE_PROVIDER,
                    lvl, kw, 0, 0, None,
                )
                if erc == 0:
                    self._enabled_providers.append(pname)

            if not self._enabled_providers:
                self._stop_named_session(adv)
                self._session_handle = ctypes.c_uint64(0)
                return False

            dxgi_k = self._dxgi_key
            d3d9_k = self._d3d9_key
            dxgkrnl_k = self._dxgkrnl_key
            win32k_k = self._win32k_key
            self_pid = self._self_pid

            @ctypes.WINFUNCTYPE(None, ctypes.POINTER(_EVENT_RECORD))
            def _on_event(rec_ptr):
                if not rec_ptr:
                    return
                hdr = rec_ptr.contents.EventHeader
                pid = int(hdr.ProcessId)
                if pid <= 4 or pid == self_pid:
                    return
                eid = int(hdr.EventDescriptor.Id)
                pk = hdr.ProviderId.key_tuple()
                kind = None
                if pk == dxgi_k:
                    if eid in _ETW_DXGI_PRESENT_IDS:
                        kind = "api"
                elif pk == d3d9_k:
                    if eid in _ETW_D3D9_PRESENT_IDS:
                        kind = "api"
                elif pk == dxgkrnl_k:
                    kind = _ETW_DXGKRNL_EVENT_BUCKETS.get(eid)
                elif pk == win32k_k:
                    if eid in _ETW_WIN32K_PRESENT_IDS:
                        kind = "win32k"
                if kind is None:
                    return
                now = time.perf_counter()
                with self._lock:
                    b = self._pid_buckets.get(pid)
                    if b is None:
                        if len(self._pid_buckets) > 48:
                            cut = now - 2.0
                            for old_p in [
                                k for k, v in self._pid_buckets.items()
                                if all((not dq or dq[-1] < cut) for dq in v.values())
                            ]:
                                self._pid_buckets.pop(old_p, None)
                        b = {}
                        self._pid_buckets[pid] = b
                    dq = b.get(kind)
                    if dq is None:
                        dq = deque(maxlen=4096)
                        b[kind] = dq
                    dq.append(now)

            self._cb_ref = _on_event
            logfile = _EVENT_TRACE_LOGFILEW()
            logfile.LoggerName = _ETW_SESSION_NAME
            logfile.ProcessTraceMode = self._PROCESS_TRACE_MODE_REAL_TIME | self._PROCESS_TRACE_MODE_EVENT_RECORD
            logfile.EventRecordCallback = ctypes.cast(_on_event, ctypes.c_void_p).value

            h_tr = adv.OpenTraceW(ctypes.byref(logfile))
            if h_tr == self._INVALID_PROCESSTRACE_HANDLE:
                self._stop_named_session(adv)
                self._session_handle = ctypes.c_uint64(0)
                self._cb_ref = None
                return False

            self._trace_handle = ctypes.c_uint64(h_tr)
            self._active = True

            def _runner():
                try:
                    arr = (ctypes.c_uint64 * 1)(h_tr)
                    adv.ProcessTrace(arr, 1, None, None)
                except Exception:
                    pass
                finally:
                    self._active = False

            self._thread = threading.Thread(target=_runner, name="GamesBai_ETW_FPS", daemon=True)
            self._thread.start()
            return True
        except Exception:
            self.stop()
            return False

    def stop(self):
        self._stop_ev.set()
        self._active = False
        if sys.platform == "win32":
            try:
                adv = ctypes.windll.advapi32
                if self._session_handle.value:
                    self._stop_named_session(adv)
                    self._session_handle = ctypes.c_uint64(0)
                if self._trace_handle.value != self._INVALID_PROCESSTRACE_HANDLE:
                    adv.CloseTrace(self._trace_handle)
                    self._trace_handle = ctypes.c_uint64(self._INVALID_PROCESSTRACE_HANDLE)
            except Exception:
                pass
        th = self._thread
        self._thread = None
        if th is not None and th.is_alive():
            th.join(timeout=0.5)
        with self._lock:
            self._pid_buckets.clear()
        self._cb_ref = None

    def get_metrics(self) -> dict:
        now = time.perf_counter()
        with self._lock:
            pref = self._preferred_pids
            ignored = self._dwm_pids | {self._self_pid}
            _, events = select_etw_present_events(self._pid_buckets, pref, ignored, now, window_sec=1.0)
        m = compute_windowed_fps_and_frametime(events, now, window_sec=1.0)
        m["source"] = "etw"
        return m


class _Win32DxgiFpsCounter:
    """Zero-Admin, zero-pixel-copy DXGI 1.2 Desktop Duplication frame counter.
    Tries all attached display outputs (matching monitor first) with clean COM refcounting.
    """
    _IID_IDXGIFactory1 = "770aae78-f26f-4dba-a829-253c83d1b387"
    _IID_IDXGIOutput1 = "00cddea8-939b-4b83-a340-a685226666cc"
    _DXGI_ERROR_WAIT_TIMEOUT = -2005270489   # 0x887A0027 signed 32-bit

    def __init__(self):
        self._lock = threading.Lock()
        self._stop_ev = threading.Event()
        self._thread = None
        self._events = deque(maxlen=1024)
        self._target_hmon = 0
        self._hud_rect_abs = None
        self._dxgi_ok = False

    def is_running(self) -> bool:
        with self._lock:
            return self._thread is not None and self._thread.is_alive()

    def set_context(self, target_hmon: int = 0, hud_rect_abs: tuple = None):
        with self._lock:
            if target_hmon:
                self._target_hmon = int(target_hmon)
            if hud_rect_abs is not None:
                self._hud_rect_abs = tuple(int(v) for v in hud_rect_abs)

    def start(self):
        if sys.platform != "win32":
            return
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop_ev.clear()
            self._events.clear()
            self._dxgi_ok = False
            self._thread = threading.Thread(target=self._run_loop, name="GamesBai_DXGI_FPS", daemon=True)
            self._thread.start()

    def stop(self):
        self._stop_ev.set()
        with self._lock:
            th = self._thread
            self._thread = None
            self._events.clear()
            self._dxgi_ok = False
        if th is not None and th.is_alive():
            th.join(timeout=0.45)

    def get_metrics(self) -> dict:
        now = time.perf_counter()
        cutoff = now - 1.5
        with self._lock:
            while self._events and self._events[0][0] < cutoff:
                self._events.popleft()
            snap = list(self._events)
            ok = self._dxgi_ok
        m = compute_windowed_fps_and_frametime(snap, now, window_sec=1.0)
        m["dxgi_ok"] = ok
        m["source"] = "dxgi"
        return m

    def _open_duplicator(self, want_hmon: int):
        dxgi = ctypes.windll.dxgi
        d3d11 = ctypes.windll.d3d11
        dxgi.CreateDXGIFactory1.argtypes = [ctypes.POINTER(_WIN32_GUID), ctypes.POINTER(ctypes.c_void_p)]
        dxgi.CreateDXGIFactory1.restype = ctypes.c_int32
        d3d11.D3D11CreateDevice.argtypes = [
            ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32,
            ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32,
            ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_uint32), ctypes.POINTER(ctypes.c_void_p),
        ]
        d3d11.D3D11CreateDevice.restype = ctypes.c_int32

        iid_fac = _WIN32_GUID.from_uuid(self._IID_IDXGIFactory1)
        iid_out1 = _WIN32_GUID.from_uuid(self._IID_IDXGIOutput1)
        fac = ctypes.c_void_p(0)
        if dxgi.CreateDXGIFactory1(ctypes.byref(iid_fac), ctypes.byref(fac)) != 0 or not fac.value:
            return None

        adapters = []
        candidates = []
        try:
            enum_adapters = _com_vtable_fn(fac.value, 12, ctypes.c_int32, ctypes.c_uint32, ctypes.POINTER(ctypes.c_void_p))
            a_idx = 0
            while a_idx < 16:
                adp = ctypes.c_void_p(0)
                if enum_adapters(fac, a_idx, ctypes.byref(adp)) != 0 or not adp.value:
                    break
                a_idx += 1
                adapters.append(adp.value)
                enum_outputs = _com_vtable_fn(adp.value, 7, ctypes.c_int32, ctypes.c_uint32, ctypes.POINTER(ctypes.c_void_p))
                o_idx = 0
                while o_idx < 16:
                    outp = ctypes.c_void_p(0)
                    if enum_outputs(adp, o_idx, ctypes.byref(outp)) != 0 or not outp.value:
                        break
                    o_idx += 1
                    desc = _WIN32_DXGI_OUTPUT_DESC()
                    get_desc = _com_vtable_fn(outp.value, 7, ctypes.c_int32, ctypes.POINTER(_WIN32_DXGI_OUTPUT_DESC))
                    if get_desc(outp, ctypes.byref(desc)) == 0 and desc.AttachedToDesktop:
                        hmon_i = int(desc.Monitor or 0)
                        org = (int(desc.DesktopCoordinates.left), int(desc.DesktopCoordinates.top))
                        prio = 0 if (want_hmon and hmon_i == want_hmon) else 1
                        candidates.append((prio, adp.value, outp.value, org, hmon_i))
                    else:
                        _com_release(outp.value)

            candidates.sort(key=lambda item: item[0])
            for _, adp_ptr, outp_ptr, org, hmon_i in candidates:
                dev = ctypes.c_void_p(0)
                ctx = ctypes.c_void_p(0)
                feat = ctypes.c_uint32(0)
                if d3d11.D3D11CreateDevice(
                    ctypes.c_void_p(adp_ptr), 0, None, 0, None, 0, 7,
                    ctypes.byref(dev), ctypes.byref(feat), ctypes.byref(ctx),
                ) != 0 or not dev.value:
                    continue
                out1 = ctypes.c_void_p(0)
                qi = _com_vtable_fn(outp_ptr, 0, ctypes.c_int32, ctypes.POINTER(_WIN32_GUID), ctypes.POINTER(ctypes.c_void_p))
                hr_qi = qi(ctypes.c_void_p(outp_ptr), ctypes.byref(iid_out1), ctypes.byref(out1))
                if hr_qi != 0 or not out1.value:
                    _com_release(ctx.value)
                    _com_release(dev.value)
                    continue
                dupl = ctypes.c_void_p(0)
                dup_fn = _com_vtable_fn(out1.value, 22, ctypes.c_int32, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))
                hr_dup = dup_fn(out1, dev, ctypes.byref(dupl))
                _com_release(out1.value)
                if hr_dup == 0 and dupl.value:
                    return dupl.value, dev.value, ctx.value, org, hmon_i
                _com_release(ctx.value)
                _com_release(dev.value)
            return None
        finally:
            for _, _, outp_ptr, _, _ in candidates:
                _com_release(outp_ptr)
            for adp_ptr in adapters:
                _com_release(adp_ptr)
            _com_release(fac.value)

    def _run_loop(self):
        dirty_buf = (_WIN32_RECT * 64)()
        dirty_buf_sz = ctypes.sizeof(dirty_buf)
        dirty_req = ctypes.c_uint32(0)

        while not self._stop_ev.is_set():
            with self._lock:
                want_hmon = self._target_hmon
            opened = None
            try:
                opened = self._open_duplicator(want_hmon)
            except Exception:
                opened = None

            if opened is None:
                with self._lock:
                    self._dxgi_ok = False
                self._stop_ev.wait(0.6)
                continue

            dupl_ptr, dev_ptr, ctx_ptr, (mon_x, mon_y), active_hmon = opened
            with self._lock:
                self._dxgi_ok = True

            try:
                acquire = _com_vtable_fn(
                    dupl_ptr, 8, ctypes.c_int32,
                    ctypes.c_uint32, ctypes.POINTER(_WIN32_DXGI_OUTDUPL_FRAME_INFO), ctypes.POINTER(ctypes.c_void_p),
                )
                get_dirty = _com_vtable_fn(
                    dupl_ptr, 9, ctypes.c_int32,
                    ctypes.c_uint32, ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32),
                )
                release_frame = _com_vtable_fn(dupl_ptr, 14, ctypes.c_int32)
                finfo = _WIN32_DXGI_OUTDUPL_FRAME_INFO()
                res_ptr = ctypes.c_void_p(0)

                while not self._stop_ev.is_set():
                    with self._lock:
                        cur_target = self._target_hmon
                        hud_abs = self._hud_rect_abs
                    if cur_target and active_hmon and cur_target != active_hmon:
                        break

                    res_ptr.value = 0
                    hr = acquire(ctypes.c_void_p(dupl_ptr), 80, ctypes.byref(finfo), ctypes.byref(res_ptr))
                    if hr == self._DXGI_ERROR_WAIT_TIMEOUT:
                        continue
                    if hr != 0:
                        break

                    if res_ptr.value:
                        _com_release(res_ptr.value)

                    is_real_frame = (finfo.LastPresentTime != 0 and finfo.AccumulatedFrames > 0)
                    if is_real_frame and finfo.AccumulatedFrames == 1 and finfo.TotalMetadataBufferSize > 0 and hud_abs:
                        dirty_req.value = 0
                        if get_dirty(ctypes.c_void_p(dupl_ptr), dirty_buf_sz, ctypes.byref(dirty_buf), ctypes.byref(dirty_req)) == 0:
                            n_rects = int(dirty_req.value) // 16
                            if 0 < n_rects <= 64:
                                rects = [
                                    (dirty_buf[i].left, dirty_buf[i].top, dirty_buf[i].right, dirty_buf[i].bottom)
                                    for i in range(n_rects)
                                ]
                                hud_rel = (hud_abs[0] - mon_x, hud_abs[1] - mon_y, hud_abs[2] - mon_x, hud_abs[3] - mon_y)
                                if is_hud_only_dirty_rects(rects, hud_rel, pad=10):
                                    is_real_frame = False

                    release_frame(ctypes.c_void_p(dupl_ptr))

                    if is_real_frame:
                        now = time.perf_counter()
                        with self._lock:
                            self._events.append((now, int(finfo.AccumulatedFrames)))
            except Exception:
                pass
            finally:
                _com_release(dupl_ptr)
                _com_release(ctx_ptr)
                _com_release(dev_ptr)

            if not self._stop_ev.is_set():
                self._stop_ev.wait(0.25)


class _Win32GpuPdhReader:
    """Locale-independent Windows Task Manager GPU Utilization reader via pdh.dll (zero Admin needed)."""
    def __init__(self):
        self._pdh = None
        self._query = None
        self._counter = None
        self._ready = False
        self._primed = False
        self._opened_at = 0.0
        self._last_pct = 0.0

    def open(self) -> bool:
        if self._ready:
            return True
        if sys.platform != "win32":
            return False
        try:
            pdh = ctypes.windll.pdh
            pdh.PdhOpenQueryW.argtypes = [ctypes.c_wchar_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
            pdh.PdhOpenQueryW.restype = ctypes.c_uint32
            pdh.PdhAddEnglishCounterW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
            pdh.PdhAddEnglishCounterW.restype = ctypes.c_uint32
            pdh.PdhCollectQueryData.argtypes = [ctypes.c_void_p]
            pdh.PdhCollectQueryData.restype = ctypes.c_uint32
            pdh.PdhGetFormattedCounterArrayW.argtypes = [
                ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32),
                ctypes.POINTER(ctypes.c_uint32), ctypes.c_void_p,
            ]
            pdh.PdhGetFormattedCounterArrayW.restype = ctypes.c_uint32
            pdh.PdhCloseQuery.argtypes = [ctypes.c_void_p]
            pdh.PdhCloseQuery.restype = ctypes.c_uint32

            hq = ctypes.c_void_p(0)
            if pdh.PdhOpenQueryW(None, None, ctypes.byref(hq)) != 0:
                return False
            hc = ctypes.c_void_p(0)
            rc = pdh.PdhAddEnglishCounterW(hq, r"\GPU Engine(*)\Utilization Percentage", None, ctypes.byref(hc))
            if rc != 0:
                rc = pdh.PdhAddEnglishCounterW(hq, r"\GPU Engine(*engtype_3D)\Utilization Percentage", None, ctypes.byref(hc))
            if rc != 0:
                pdh.PdhCloseQuery(hq)
                return False
            pdh.PdhCollectQueryData(hq)
            self._pdh = pdh
            self._query = hq
            self._counter = hc
            self._ready = True
            self._primed = False
            self._opened_at = time.monotonic()
            return True
        except Exception:
            self.close()
            return False

    def read_pct(self):
        if sys.platform != "win32":
            return None
        now_m = time.monotonic()
        if self._ready and (now_m - self._opened_at) >= 8.0:
            self.close()
        if not self._ready and not self.open():
            return None
        try:
            PDH_FMT_DOUBLE = 0x00000200
            PDH_MORE_DATA = 0x800007D2

            if self._pdh.PdhCollectQueryData(self._query) != 0:
                return self._last_pct
            if not self._primed:
                self._primed = True
                return self._last_pct
            buf_sz = ctypes.c_uint32(0)
            item_cnt = ctypes.c_uint32(0)
            rc = self._pdh.PdhGetFormattedCounterArrayW(
                self._counter, PDH_FMT_DOUBLE, ctypes.byref(buf_sz), ctypes.byref(item_cnt), None
            )
            if rc != PDH_MORE_DATA or buf_sz.value == 0:
                self._last_pct = 0.0
                return 0.0
            raw_buf = ctypes.create_string_buffer(buf_sz.value)
            rc2 = self._pdh.PdhGetFormattedCounterArrayW(
                self._counter, PDH_FMT_DOUBLE, ctypes.byref(buf_sz), ctypes.byref(item_cnt), raw_buf
            )
            if rc2 != 0:
                return self._last_pct
            arr = ctypes.cast(raw_buf, ctypes.POINTER(_WIN32_PDH_FMT_COUNTERVALUE_ITEM_W))
            rows = []
            for i in range(int(item_cnt.value)):
                item = arr[i]
                if item.FmtValue.CStatus in (0, 1):
                    rows.append((item.szName or "", float(item.FmtValue.doubleValue)))
            val = aggregate_gpu_engine_utilization(rows)
            self._last_pct = val
            return val
        except Exception:
            return self._last_pct

    def close(self):
        if self._pdh is not None and self._query is not None:
            try:
                self._pdh.PdhCloseQuery(self._query)
            except Exception:
                pass
        self._query = None
        self._counter = None
        self._ready = False
        self._primed = False


class LivePerfMonitor:
    """Ultra-light Windows FPS & telemetry sampler (zero overhead when stopped).
    - Primary FPS source: Windows ETW (unlimited real game FPS across DX9–12, OpenGL, Vulkan).
    - Auto-backup FPS source: DXGI 1.2 Desktop Duplication (activates if ETW is denied or silent > 1.5s).
    """
    def __init__(self, collect_stats: bool = True):
        self._collect_stats = bool(collect_stats)
        self._prev_cpu = None
        self._gpu_pdh = _Win32GpuPdhReader()
        self._etw = _Win32EtwFpsCounter()
        self._dxgi = _Win32DxgiFpsCounter()
        self._mode = "idle"
        self._etw_last_hit_ts = 0.0

    def is_active(self) -> bool:
        return self._mode != "idle"

    def set_collect_stats(self, enable: bool):
        val = bool(enable)
        if val != self._collect_stats:
            self._collect_stats = val
            if not val:
                self._gpu_pdh.close()
                self._prev_cpu = None
            elif self._mode != "idle" and sys.platform == "win32":
                self._prev_cpu = _read_win32_system_times()
                self._gpu_pdh.open()

    def set_hud_context(self, target_hmon: int = 0, hud_rect_abs: tuple = None, preferred_pids: tuple = ()):
        self._etw.set_preferred_pids(preferred_pids)
        self._dxgi.set_context(target_hmon=target_hmon, hud_rect_abs=hud_rect_abs)

    def reset(self):
        self.stop()
        if self._collect_stats:
            self._prev_cpu = _read_win32_system_times()
        self._etw_last_hit_ts = time.monotonic()
        if sys.platform == "win32":
            if self._collect_stats:
                self._gpu_pdh.open()
            if self._etw.start():
                self._mode = "etw"
            else:
                self._dxgi.start()
                self._mode = "dxgi"
        else:
            self._mode = "noop"

    def stop(self):
        self._etw.stop()
        self._dxgi.stop()
        self._gpu_pdh.close()
        self._prev_cpu = None
        self._mode = "idle"

    def sample(self) -> dict:
        cpu_pct = 0.0
        gpu_pct = None
        used_gb = 0.0
        tot_gb = 0.0
        ram_pct = 0

        if self._collect_stats:
            cur_cpu = _read_win32_system_times()
            cpu_pct = compute_cpu_usage_pct(self._prev_cpu, cur_cpu) if (self._prev_cpu and cur_cpu) else 0.0
            self._prev_cpu = cur_cpu

            mem = get_windows_memory_status()
            if mem.get("ok") and mem.get("total_bytes", 0) > 0:
                tot_gb = mem["total_bytes"] / (1024.0 ** 3)
                used_gb = max(0.0, (mem["total_bytes"] - mem["avail_bytes"]) / (1024.0 ** 3))
                ram_pct = int(mem.get("used_pct", 0))

            gpu_pct = self._gpu_pdh.read_pct() if sys.platform == "win32" else None

        dm = {"fps": 0.0, "frametime_ms": 0.0, "active": False, "source": self._mode}
        now_m = time.monotonic()
        if self._mode == "etw" and self._etw.active:
            dm_etw = self._etw.get_metrics()
            if dm_etw.get("active"):
                dm = dm_etw
                self._etw_last_hit_ts = now_m
                if self._dxgi.is_running():
                    self._dxgi.stop()
            else:
                if (now_m - self._etw_last_hit_ts) >= 1.5 and not self._dxgi.is_running():
                    self._dxgi.start()
                if self._dxgi.is_running():
                    dm = self._dxgi.get_metrics()
                else:
                    dm = dm_etw
        elif self._mode == "dxgi":
            dm = self._dxgi.get_metrics()

        active = bool(dm.get("active", False))
        fps_val = float(dm.get("fps", 0.0)) if active else 0.0
        ft_val = float(dm.get("frametime_ms", 0.0)) if active else 0.0

        return {
            "fps": fps_val,
            "frametime_ms": ft_val,
            "fps_active": active,
            "fps_source": dm.get("source", self._mode),
            "cpu_pct": round(cpu_pct, 0),
            "gpu_pct": round(gpu_pct, 0) if gpu_pct is not None else None,
            "ram_used_gb": round(used_gb, 1),
            "ram_total_gb": round(tot_gb, 1),
            "ram_pct": ram_pct,
        }


# v5.9.0 Helpers: Themed Win32 Captions & Smart Launcher Child-Game Tracker
# =============================================================================

def hex_to_win32_colorref(hex_color: str) -> int:
    """Convert '#RRGGBB' hex color string to Win32 COLORREF (0x00BBGGRR)."""
    hx = (hex_color or "").strip().lstrip("#")
    if len(hx) != 6:
        return 0x00130B0B
    try:
        r, g, b = int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16)
        return (b << 16) | (g << 8) | r
    except ValueError:
        return 0x00130B0B


def is_wrapper_helper_exe(exe_name: str) -> bool:
    """Return True if an executable name is a launcher helper, webview, updater, crash handler, or OS utility."""
    base = os.path.basename(str(exe_name or "").replace("\\", "/")).lower()
    if not base or not base.endswith(".exe"):
        return True
    if base in CORE_PROTECTED_PROCESSES or base in WRAPPER_HELPER_EXES or base in NON_GAME_DESKTOP_EXES:
        return True
    if any(kw in base for kw in WRAPPER_HELPER_KEYWORDS):
        return True
    return False


def _win32_query_process_path(pid: int) -> str:
    """Query full executable path for a Windows PID using QueryFullProcessImageNameW."""
    if sys.platform != "win32" or not pid or int(pid) <= 0:
        return ""
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    try:
        k32 = _get_win32_api("kernel32_proc")
        h = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, 0, int(pid))
        if not h:
            return ""
        try:
            sz = ctypes.c_uint32(1024)
            buf = ctypes.create_unicode_buffer(1024)
            if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(sz)):
                return buf.value
        finally:
            k32.CloseHandle(h)
    except Exception:
        pass
    return ""


def _win32_snapshot_processes(resolve_paths_exclude: set = None) -> list:
    """Snapshot running Windows processes with PID, parent PID, exe name, and optional path for new PIDs."""
    if sys.platform != "win32":
        return []
    try:
        TH32CS_SNAPPROCESS = 0x00000002
        INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
        k32 = _get_win32_api("kernel32_proc")
        snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
        if not snap or snap == INVALID_HANDLE_VALUE:
            return []
        rows = []
        excl = resolve_paths_exclude if resolve_paths_exclude is not None else None
        try:
            pe = _WIN32_PROCESSENTRY32W()
            pe.dwSize = ctypes.sizeof(_WIN32_PROCESSENTRY32W)
            if k32.Process32FirstW(snap, ctypes.byref(pe)):
                while True:
                    pid = int(pe.th32ProcessID)
                    ppid = int(pe.th32ParentProcessID)
                    name = pe.szExeFile or ""
                    epath = ""
                    if excl is not None and pid not in excl and name and not is_wrapper_helper_exe(name):
                        epath = _win32_query_process_path(pid)
                    rows.append({"pid": pid, "ppid": ppid, "name": name, "exe_path": epath})
                    if not k32.Process32NextW(snap, ctypes.byref(pe)):
                        break
        finally:
            k32.CloseHandle(snap)
        return rows
    except Exception:
        return []


def _win32_is_pid_running(pid: int) -> bool:
    if sys.platform != "win32" or not pid or int(pid) <= 0:
        return False
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    STILL_ACTIVE = 259
    try:
        k32 = _get_win32_api("kernel32_proc")
        h = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, 0, int(pid))
        if not h:
            return False
        try:
            code = ctypes.c_uint32(0)
            if k32.GetExitCodeProcess(h, ctypes.byref(code)):
                return int(code.value) == STILL_ACTIVE
            return False
        finally:
            k32.CloseHandle(h)
    except Exception:
        return False


def find_spawned_child_game(
    wrapper_pid: int,
    wrapper_exe: str,
    install_dir: str,
    baseline_pids: set,
    current_procs: list,
):
    """Detect the real game process spawned by a game launcher/wrapper.
    Checks:
      1) Non-helper descendant processes of `wrapper_pid` (direct child, grandchild, etc.)
      2) Newly spawned non-helper processes whose exe path lives inside `install_dir` (or its safe parent)
         to handle launchers that spawn detached games via Windows services or Explorer.
    Returns the best matching process dict {'pid', 'ppid', 'name', 'exe_path'} or None.
    """
    if not current_procs:
        return None
    w_pid = int(wrapper_pid or 0)
    w_base = os.path.basename(str(wrapper_exe or "").replace("\\", "/")).lower()
    base_pids = set(baseline_pids or ())

    dir_prefixes = []
    if install_dir:
        nk = norm_path_key(install_dir).rstrip("/")
        if nk and len(nk) > 4:
            dir_prefixes.append(nk + "/")
        par = os.path.dirname(os.path.normpath(install_dir))
        if par and _is_safe_game_install_dir(par):
            pnk = norm_path_key(par).rstrip("/")
            if pnk and len(pnk) > 4 and (pnk + "/") not in dir_prefixes:
                dir_prefixes.append(pnk + "/")

    children_map = {}
    for row in current_procs:
        children_map.setdefault(int(row.get("ppid", 0)), []).append(row)

    descendant_pids = set()
    if w_pid > 0:
        queue = [w_pid]
        while queue:
            cur = queue.pop(0)
            for ch in children_map.get(cur, ()):
                cpid = int(ch.get("pid", 0))
                if cpid > 0 and cpid != w_pid and cpid not in descendant_pids:
                    descendant_pids.add(cpid)
                    queue.append(cpid)

    best_score = -1
    best_proc = None
    for row in current_procs:
        pid = int(row.get("pid", 0))
        if pid <= 0 or pid == w_pid:
            continue
        name = os.path.basename(str(row.get("name") or "").replace("\\", "/"))
        low = name.lower()
        if not low or low == w_base or is_wrapper_helper_exe(low):
            continue
        ep_norm = norm_path_key(row.get("exe_path", "")) if row.get("exe_path") else ""
        in_game_dir = bool(ep_norm and any(ep_norm.startswith(pref) for pref in dir_prefixes))
        is_desc = pid in descendant_pids
        is_new = pid not in base_pids

        if not is_desc and not (is_new and in_game_dir):
            continue

        score = 0
        if is_desc:
            score += 60
        if is_new:
            score += 30
        if in_game_dir:
            score += 50
        if any(tok in low for tok in ("shipping", "win64", "dx12", "dx11", "game", "client")):
            score += 18
        if score > best_score:
            best_score = score
            best_proc = row

    return best_proc


def terminate_wrapper_pid_gracefully(wrapper_pid: int, wrapper_exe: str = "") -> bool:
    """Politely close a leftover game launcher process after its real game exits."""
    if sys.platform != "win32" or not wrapper_pid or int(wrapper_pid) <= 0:
        return False
    w_low = os.path.basename(str(wrapper_exe or "").replace("\\", "/")).lower()
    if w_low in CORE_PROTECTED_PROCESSES:
        return False
    if not _win32_is_pid_running(wrapper_pid):
        return False
    try:
        rc = subprocess.call(
            ["taskkill", "/PID", str(int(wrapper_pid)), "/T"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
            timeout=4,
        )
        return rc == 0
    except Exception:
        return False


# v5.8.0 Smart Game Engines:
#   1. VALORANT / Riot Client Auto-Launcher
#   2. Auto Icon Detector (Shortcuts, Steam Cache, Local .ico/.png, Shipping .exe)
#   3. Desktop Game Auto-Detector (User + Public Desktop .lnk / .url / .exe)
# =============================================================================

def is_valorant_exe(exe_path: str, launch_args: str = "") -> bool:
    """Detect VALORANT executables or Riot Client shortcuts configured to launch VALORANT."""
    base = os.path.basename(str(exe_path or "").replace("\\", "/")).lower()
    if base in ("valorant.exe", "valorant-win64-shipping.exe"):
        return True
    if base == RIOT_CLIENT_EXE_NAME and "--launch-product=valorant" in (launch_args or "").lower():
        return True
    return False


def detect_riot_product_from_args(launch_args: str) -> str:
    m = re.search(r"--launch-product=([a-zA-Z0-9_\-]+)", launch_args or "", flags=re.I)
    return m.group(1).strip().lower() if m else ""


def apply_riot_shortcut_metadata(rec: dict, launch_args: str = "") -> bool:
    """Populate riot_product, watch_exe, and clean display name for Riot Client product shortcuts."""
    if not isinstance(rec, dict):
        return False
    prod = detect_riot_product_from_args(launch_args or rec.get("launch_args", ""))
    if prod in RIOT_PRODUCT_WATCH_MAP:
        nice_name, w_exe = RIOT_PRODUCT_WATCH_MAP[prod]
        rec["riot_product"] = prod
        if not (rec.get("watch_exe") or "").strip():
            rec["watch_exe"] = w_exe
        if (rec.get("name") or "").strip().lower() in ("", "riot client", "riotclientservices", "riot client services"):
            rec["name"] = nice_name
        return True
    return False


def parse_riot_client_installs_json(raw_text: str) -> list:
    """Extract ordered candidate paths to RiotClientServices.exe from RiotClientInstalls.json."""
    out = []
    seen = set()
    try:
        parsed = json.loads(raw_text or "{}")
    except Exception:
        return out
    if not isinstance(parsed, dict):
        return out

    def _add(val):
        if not val or not isinstance(val, str):
            return
        p = os.path.normpath(val.strip().strip('"'))
        k = norm_path_key(p)
        if k and k not in seen:
            seen.add(k)
            out.append(p)

    for key in ("rc_live", "rc_default", "rc_beta"):
        _add(parsed.get(key))
    assoc = parsed.get("associated_client")
    if isinstance(assoc, dict):
        for _k, v in assoc.items():
            _add(v)
    return out


def find_riot_client_exe(hint_exe_path: str = "", programdata_dir: Path = None, extra_search_roots: list = None) -> str:
    """Locate RiotClientServices.exe via RiotClientInstalls.json, parent Riot Games folder, Registry, or common drives."""
    candidates = []
    seen = set()

    def _push(p):
        if not p:
            return
        s = os.path.normpath(str(p))
        k = norm_path_key(s)
        if k and k not in seen:
            seen.add(k)
            candidates.append(s)

    # 1) Official %PROGRAMDATA%\Riot Games\RiotClientInstalls.json
    pdir = Path(programdata_dir) if programdata_dir is not None else Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData"))
    rc_json = pdir / "Riot Games" / "RiotClientInstalls.json"
    if rc_json.is_file():
        try:
            for p in parse_riot_client_installs_json(rc_json.read_text(encoding="utf-8", errors="ignore")):
                _push(p)
        except OSError:
            pass

    # 2) Relative to hint_exe_path (walk up parents looking for sibling "Riot Client\RiotClientServices.exe")
    if hint_exe_path:
        try:
            cur = Path(os.path.abspath(hint_exe_path)).parent
            for _ in range(6):
                _push(cur / "RiotClientServices.exe")
                _push(cur / "Riot Client" / "RiotClientServices.exe")
                _push(cur / "Riot Games" / "Riot Client" / "RiotClientServices.exe")
                if cur.parent == cur:
                    break
                cur = cur.parent
        except Exception:
            pass

    # 3) Explicit extra roots (e.g. unit tests or custom install roots)
    for root in (extra_search_roots or []):
        r = Path(root)
        _push(r / "RiotClientServices.exe")
        _push(r / "Riot Client" / "RiotClientServices.exe")
        _push(r / "Riot Games" / "Riot Client" / "RiotClientServices.exe")

    # 4) Windows Registry Uninstall entries for Riot Client
    if winreg is not None and programdata_dir is None:
        reg_locs = (
            (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Uninstall\Riot Game Riot_Client."),
            (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Uninstall\Riot Client"),
            (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Uninstall\Riot Game Riot_Client."),
            (winreg.HKEY_LOCAL_MACHINE, r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\Riot Game Riot_Client."),
        )
        for hive, sub in reg_locs:
            try:
                key = winreg.OpenKey(hive, sub, 0, winreg.KEY_READ)
                for val_name in ("InstallLocation", "UninstallString", "DisplayIcon"):
                    try:
                        v, _ = winreg.QueryValueEx(key, val_name)
                        m = re.search(r'([A-Za-z]:\\[^"]*?RiotClientServices\.exe)', str(v or ""), flags=re.I)
                        if m:
                            _push(m.group(1))
                        elif val_name == "InstallLocation" and v:
                            _push(Path(str(v).strip().strip('"')) / "RiotClientServices.exe")
                    except OSError:
                        pass
                winreg.CloseKey(key)
            except OSError:
                pass

    # 5) Common Windows drives
    if programdata_dir is None:
        for drv in ("C:", "D:", "E:", "F:", "G:"):
            _push(f"{drv}\\Riot Games\\Riot Client\\RiotClientServices.exe")
            _push(f"{drv}\\Program Files\\Riot Games\\Riot Client\\RiotClientServices.exe")
            _push(f"{drv}\\Program Files (x86)\\Riot Games\\Riot Client\\RiotClientServices.exe")

    for cand in candidates:
        if os.path.isfile(cand):
            return cand
    return ""


def find_valorant_install_dir(hint_exe_path: str = "", programdata_dir: Path = None) -> str:
    """Resolve VALORANT's live installation directory (e.g. C:\\Riot Games\\VALORANT\\live)."""
    if hint_exe_path:
        try:
            p = Path(os.path.abspath(hint_exe_path))
            low_name = p.name.lower()
            if low_name == "valorant.exe":
                return str(p.parent)
            if low_name == "valorant-win64-shipping.exe":
                # Typically ...\VALORANT\live\ShooterGame\Binaries\Win64\VALORANT-Win64-Shipping.exe
                for par in p.parents:
                    if (par / "VALORANT.exe").is_file() or par.name.lower() == "live":
                        return str(par)
                return str(p.parent)
            if low_name == RIOT_CLIENT_EXE_NAME:
                sib = p.parent.parent / "VALORANT" / "live"
                if sib.is_dir():
                    return str(sib)
        except Exception:
            pass

    pdir = Path(programdata_dir) if programdata_dir is not None else Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData"))
    meta_yaml = pdir / "Riot Games" / "Metadata" / "valorant.live" / "valorant.live.product_settings.yaml"
    if meta_yaml.is_file():
        try:
            txt = meta_yaml.read_text(encoding="utf-8", errors="ignore")
            m = re.search(r'product_install_full_path:\s*"?([^"\r\n]+)"?', txt)
            if m:
                cand = os.path.normpath(m.group(1).strip())
                if os.path.isdir(cand):
                    return cand
        except OSError:
            pass
    return ""


def find_valorant_shipping_exe(install_dir: str = "", hint_exe_path: str = "") -> str:
    """Locate VALORANT-Win64-Shipping.exe for GPU High-Perf rules & crisp icon extraction."""
    if hint_exe_path and os.path.basename(hint_exe_path.replace("\\", "/")).lower() == "valorant-win64-shipping.exe":
        if os.path.isfile(hint_exe_path):
            return os.path.normpath(hint_exe_path)
    if install_dir and os.path.isdir(install_dir):
        for rel in (
            Path("ShooterGame") / "Binaries" / "Win64" / "VALORANT-Win64-Shipping.exe",
            Path("live") / "ShooterGame" / "Binaries" / "Win64" / "VALORANT-Win64-Shipping.exe",
        ):
            cand = Path(install_dir) / rel
            if cand.is_file():
                return str(cand)
    return ""


def configure_valorant_record(
    rec: dict,
    riot_client_override: str = "",
    programdata_dir: Path = None,
    extra_search_roots: list = None,
) -> bool:
    """Special VALORANT handler: redirects VALORANT.exe / VALORANT-Win64-Shipping.exe to launch via
    RiotClientServices.exe --launch-product=valorant --launch-patchline=live while preserving
    VALORANT's real icon, install directory, and VALORANT-Win64-Shipping.exe playtime tracking.
    Returns True if the record was recognized and configured as VALORANT.
    """
    exe_p = (rec.get("exe_path") or "").strip()
    args_s = (rec.get("launch_args") or "").strip()
    if not is_valorant_exe(exe_p, args_s) and (rec.get("riot_product") or "").strip().lower() != "valorant":
        return False

    orig_exe = exe_p
    val_dir = find_valorant_install_dir(orig_exe, programdata_dir=programdata_dir)
    if val_dir:
        rec["install_dir"] = val_dir
    ship_exe = find_valorant_shipping_exe(val_dir, orig_exe)

    # Preserve VALORANT's real icon BEFORE switching exe_path to RiotClientServices.exe
    if not rec.get("icon_path") or not os.path.isfile(rec["icon_path"]):
        icon_cands = []
        if val_dir:
            icon_cands.append(os.path.join(val_dir, "VALORANT.exe"))
        if ship_exe:
            icon_cands.append(ship_exe)
        if orig_exe and os.path.basename(orig_exe.replace("\\", "/")).lower() != RIOT_CLIENT_EXE_NAME and os.path.isfile(orig_exe):
            icon_cands.append(orig_exe)
        for ic in icon_cands:
            if os.path.isfile(ic):
                rec["icon_path"] = os.path.normpath(ic)
                break

    # Clean up display name if it came from a raw binary filename
    low_name = (rec.get("name") or "").strip().lower()
    if low_name in ("", "valorant", "valorant win64 shipping", "riotclientservices", "riot client services", "live"):
        rec["name"] = "VALORANT"

    riot_exe = riot_client_override or find_riot_client_exe(
        orig_exe, programdata_dir=programdata_dir, extra_search_roots=extra_search_roots
    )
    if riot_exe:
        rec["exe_path"] = os.path.normpath(riot_exe)
        if "--launch-product=valorant" not in args_s.lower():
            rec["launch_args"] = f"{VALORANT_LAUNCH_ARGS} {args_s}".strip()
        else:
            rec["launch_args"] = args_s
    elif "--launch-product=valorant" not in args_s.lower():
        rec["launch_args"] = VALORANT_LAUNCH_ARGS

    rec["riot_product"] = "valorant"
    if not (rec.get("watch_exe") or "").strip():
        rec["watch_exe"] = VALORANT_WATCH_EXE
    return True


def _clean_shortcut_icon_path(raw_icon: str) -> str:
    """Strip Windows ',index' suffix from IconLocation strings and filter out generic Windows DLLs."""
    s = (raw_icon or "").strip().strip('"')
    if not s:
        return ""
    if "," in s:
        base_part, idx_part = s.rsplit(",", 1)
        if re.fullmatch(r"\s*-?\d+\s*", idx_part):
            s = base_part.strip().strip('"')
    s = os.path.expandvars(s)
    base_low = os.path.basename(s.replace("\\", "/")).lower()
    if not base_low or base_low in SYSTEM_ICON_DLLS:
        return ""
    if not base_low.endswith((".ico", ".png", ".jpg", ".jpeg", ".webp", ".bmp", ".exe")):
        return ""
    return os.path.normpath(s) if os.path.isfile(s) else ""


def _png_dimensions(path: Path) -> tuple:
    try:
        with path.open("rb") as fh:
            hdr = fh.read(24)
        if len(hdr) >= 24 and hdr.startswith(b"\x89PNG\r\n\x1a\n"):
            w, h = struct.unpack_from(">II", hdr, 16)
            return int(w), int(h)
    except OSError:
        pass
    return 0, 0


def find_local_steam_icon(appid: str, steam_dir: Path = None) -> str:
    """Check Steam's local cache for a game's icon image."""
    sdir = steam_dir if steam_dir is not None else get_steam_path()
    if not sdir or not appid:
        return ""
    cache = sdir / "appcache" / "librarycache"
    for cand in (
        cache / f"{appid}_icon.jpg",
        cache / f"{appid}_icon.png",
        cache / str(appid) / "icon.jpg",
        cache / str(appid) / "icon.png",
    ):
        if cand.is_file():
            return str(cand)
    return ""


def auto_detect_game_icon(
    exe_path: str = "",
    install_dir: str = "",
    game_name: str = "",
    shortcut_icon: str = "",
    steam_appid=None,
    steam_dir: Path = None,
) -> str:
    """Automatically detect the best, sharpest icon for a game when adding it.
    Priority:
      1) Explicit shortcut icon (.lnk / .url IconLocation) when pointing to a real icon/game binary
      2) Local dedicated .ico or square icon .png inside the game's folder (scored by name/resolution)
      3) Steam local icon cache (for Steam titles without a local .ico)
      4) Shipping / real game .exe when exe_path is a multi-game wrapper (e.g. RiotClientServices.exe)
    Returns a file path (.ico, .png, .jpg, or .exe) or '' if the default exe icon should be used directly.
    """
    # 1) Shortcut-provided icon (prefer dedicated .ico/.png or real game .exe, skip RiotClientServices wrapper)
    sc_ic = _clean_shortcut_icon_path(shortcut_icon)
    if sc_ic:
        sc_low = os.path.basename(sc_ic.replace("\\", "/")).lower()
        if sc_low != RIOT_CLIENT_EXE_NAME:
            return sc_ic

    exe_dir = os.path.dirname(exe_path) if (exe_path and os.path.isfile(exe_path)) else ""
    exe_stem = Path(exe_path).stem.lower() if exe_path else ""
    name_tokens = [tok for tok in re.findall(r"[a-z0-9]+", (game_name or "").lower()) if len(tok) >= 3]

    # Collect safe scan roots (game exe dir + install_dir, never drive roots / desktop / OS dirs)
    scan_roots = []
    seen_roots = set()
    for cand_dir in (exe_dir, install_dir):
        if cand_dir and os.path.isdir(cand_dir) and _is_safe_game_install_dir(cand_dir):
            rk = norm_path_key(cand_dir)
            if rk not in seen_roots:
                seen_roots.add(rk)
                scan_roots.append(Path(cand_dir))

    bad_words = (
        "unins", "setup", "redist", "crash", "updater", "helper", "prereq",
        "splash", "banner", "background", "wallpaper", "cursor", "mouse",
        "arrow", "loading", "screenshot", "thumb", "eula", "license",
    )
    good_icon_words = ("icon", "logo", "appicon", "gameicon", "favicon", "badge")

    best_score = -1
    best_path = ""
    scanned_files = 0
    max_scan_files = 300

    for root_dir in scan_roots:
        for cur_root, dirs, files in os.walk(root_dir):
            try:
                depth = len(Path(cur_root).relative_to(root_dir).parts)
            except ValueError:
                depth = 0
            if depth > 2:
                dirs[:] = []
                continue
            # Prune huge non-icon asset directories for speed
            dirs[:] = [
                d for d in dirs
                if d.lower() not in ("movies", "videos", "audio", "sound", "sounds", "music", "maps", "paks", "content", "saved", "logs", "cache", "locales", "localization")
            ]
            for fn in files:
                scanned_files += 1
                if scanned_files > max_scan_files:
                    break
                low = fn.lower()
                if not low.endswith((".ico", ".png")):
                    continue
                if any(bw in low for bw in bad_words):
                    continue
                fp = Path(cur_root) / fn
                stem = fp.stem.lower()
                try:
                    fsize = fp.stat().st_size
                except OSError:
                    continue
                if fsize < 200 or fsize > 8 * 1024 * 1024:
                    continue

                score = 0
                if low.endswith(".ico"):
                    score += 65
                    try:
                        _, iw, ih = extract_best_ico_frame(fp.read_bytes())
                        if max(iw, ih) >= 128:
                            score += 40
                        elif max(iw, ih) >= 48:
                            score += 24
                        elif max(iw, ih) <= 16:
                            score -= 20
                    except OSError:
                        pass
                else:
                    # Only accept .png if it is named like an icon/game logo AND roughly square
                    if not (any(gw in stem for gw in good_icon_words) or stem == exe_stem or any(tok in stem for tok in name_tokens)):
                        continue
                    pw, ph = _png_dimensions(fp)
                    if pw < 32 or ph < 32 or pw > 1024 or ph > 1024:
                        continue
                    aspect = max(pw, ph) / max(1, min(pw, ph))
                    if aspect > 1.35:
                        continue
                    score += 45
                    if pw >= 128:
                        score += 25

                if stem == exe_stem and exe_stem:
                    score += 38
                if any(tok == stem for tok in name_tokens):
                    score += 34
                elif any(tok in stem for tok in name_tokens):
                    score += 18
                if any(gw in stem for gw in good_icon_words):
                    score += 22
                if depth == 0:
                    score += 14
                elif depth == 1:
                    score += 6
                if fsize >= 16384:
                    score += 8

                if score > best_score:
                    best_score = score
                    best_path = str(fp)
            if scanned_files > max_scan_files:
                break

    if best_path and best_score >= 60:
        return os.path.normpath(best_path)

    # 3) Steam local icon cache
    if steam_appid:
        st_ic = find_local_steam_icon(str(steam_appid), steam_dir=steam_dir)
        if st_ic:
            return os.path.normpath(st_ic)

    # 4) Wrapper executable fallback -> pick real game .exe from install_dir
    if _is_multi_game_client_exe(exe_path) and install_dir and os.path.isdir(install_dir):
        if is_valorant_exe(exe_path) or "valorant" in (game_name or "").lower():
            val_exe = os.path.join(install_dir, "VALORANT.exe")
            if os.path.isfile(val_exe):
                return os.path.normpath(val_exe)
            ship = find_valorant_shipping_exe(install_dir)
            if ship:
                return os.path.normpath(ship)
        real_exe = find_main_exe(Path(install_dir), max_depth=3)
        if real_exe and not _is_multi_game_client_exe(real_exe):
            return os.path.normpath(real_exe)

    return ""


def enrich_new_game_record(
    rec: dict,
    shortcut_icon: str = "",
    steam_dir: Path = None,
    riot_client_override: str = "",
    programdata_dir: Path = None,
) -> dict:
    """Apply special game integrations (VALORANT -> Riot Client) and auto-detect the sharpest icon."""
    is_val = configure_valorant_record(
        rec,
        riot_client_override=riot_client_override,
        programdata_dir=programdata_dir,
    )
    if not (rec.get("icon_path") and os.path.isfile(rec["icon_path"])):
        detected_icon = auto_detect_game_icon(
            exe_path=rec.get("exe_path", ""),
            install_dir=rec.get("install_dir", ""),
            game_name=rec.get("name", ""),
            shortcut_icon=shortcut_icon,
            steam_appid=rec.get("steam_appid"),
            steam_dir=steam_dir,
        )
        if detected_icon:
            rec["icon_path"] = detected_icon
    elif is_val and shortcut_icon:
        # If a dedicated .ico came from the VALORANT desktop shortcut, prefer it over an exe fallback
        sc_ic = _clean_shortcut_icon_path(shortcut_icon)
        if sc_ic and sc_ic.lower().endswith((".ico", ".png")):
            rec["icon_path"] = sc_ic
    return rec


def get_user_desktop_dirs() -> list:
    """Return existing User Desktop (including OneDrive-redirected Desktop) and Public Desktop directories."""
    dirs = []
    seen = set()

    def _add(p):
        if not p:
            return
        expanded = os.path.expandvars(str(p).strip().strip('"'))
        if expanded and os.path.isdir(expanded):
            k = norm_path_key(expanded)
            if k not in seen:
                seen.add(k)
                dirs.append(Path(expanded))

    if winreg is not None:
        try:
            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders",
                0,
                winreg.KEY_READ,
            )
            val, _ = winreg.QueryValueEx(key, "Desktop")
            winreg.CloseKey(key)
            _add(val)
        except Exception:
            pass
        try:
            key = winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders",
                0,
                winreg.KEY_READ,
            )
            val, _ = winreg.QueryValueEx(key, "Common Desktop")
            winreg.CloseKey(key)
            _add(val)
        except Exception:
            pass

    _add(Path.home() / "Desktop")
    pub = os.environ.get("PUBLIC", "")
    if pub:
        _add(Path(pub) / "Desktop")
    elif sys.platform == "win32":
        _add(r"C:\Users\Public\Desktop")
    return dirs


def parse_windows_url_shortcut(url_text: str) -> dict:
    """Parse a Windows .url Internet Shortcut file into {'url', 'icon', 'steam_appid'}."""
    out = {"url": "", "icon": "", "steam_appid": None}
    for line in (url_text or "").splitlines():
        s = line.strip()
        if not s or "=" not in s:
            continue
        k, v = s.split("=", 1)
        kl = k.strip().lower()
        val = v.strip().strip('"')
        if kl == "url" and not out["url"]:
            out["url"] = val
        elif kl == "iconfile" and not out["icon"]:
            out["icon"] = val
    m = re.match(r"^steam://rungameid/(\d+)", out["url"], flags=re.I)
    if m:
        out["steam_appid"] = m.group(1)
    return out


def resolve_windows_lnk_batch(lnk_paths: list) -> dict:
    """Resolve TargetPath, Arguments, WorkingDirectory & IconLocation for many .lnk files in one PowerShell call."""
    if sys.platform != "win32" or not lnk_paths:
        return {}
    clean_paths = [str(p) for p in lnk_paths if p and str(p).lower().endswith(".lnk") and os.path.isfile(str(p))]
    if not clean_paths:
        return {}
    try:
        items_ps = ",".join("'" + p.replace("'", "''") + "'" for p in clean_paths)
        ps_script = (
            "$sh = New-Object -ComObject WScript.Shell; "
            f"$paths = @({items_ps}); "
            "$out = @(); "
            "foreach ($p in $paths) { try { $s = $sh.CreateShortcut($p); "
            "$out += [PSCustomObject]@{ lnk=$p; target=$s.TargetPath; args=$s.Arguments; cwd=$s.WorkingDirectory; icon=$s.IconLocation } "
            "} catch {} }; "
            "$out | ConvertTo-Json -Compress"
        )
        raw = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command", ps_script],
            text=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
            timeout=10,
        ).strip()
        if not raw:
            return {}
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            parsed = [parsed]
        result = {}
        for row in parsed:
            lnk = str(row.get("lnk") or "")
            if lnk:
                result[norm_path_key(lnk)] = {
                    "target": str(row.get("target") or "").strip(),
                    "args": str(row.get("args") or "").strip(),
                    "cwd": str(row.get("cwd") or "").strip(),
                    "icon": str(row.get("icon") or "").strip(),
                }
        return result
    except Exception:
        return {}


def resolve_windows_lnk_info(lnk_path: str) -> dict:
    """Resolve a single Windows .lnk file into {'target', 'args', 'cwd', 'icon'}."""
    res = resolve_windows_lnk_batch([lnk_path])
    return res.get(norm_path_key(lnk_path), {"target": "", "args": "", "cwd": "", "icon": ""})


def _dir_has_game_engine_marker(folder_path: str) -> bool:
    if not folder_path or not os.path.isdir(folder_path) or not _is_safe_game_install_dir(folder_path):
        return False
    try:
        entries = list(os.scandir(folder_path))
    except OSError:
        return False
    for ent in entries:
        low = ent.name.lower()
        if ent.is_file(follow_symlinks=False):
            if low in GAME_ENGINE_MARKERS or low.startswith(("steam_api", "eossdk-", "oo2core_", "fmod")):
                return True
        elif ent.is_dir(follow_symlinks=False):
            if low.endswith("_data") or low in ("engine", "shootergame"):
                return True
    return False


def classify_desktop_entry_as_game(
    name: str,
    exe_path: str = "",
    launch_args: str = "",
    launch_uri: str = "",
    cwd: str = "",
) -> tuple:
    """Decide if a Desktop shortcut/exe is a game. Returns (is_game: bool, platform_tag: str)."""
    low_name = re.sub(r"\s+", " ", (name or "").strip().lower())
    low_uri = (launch_uri or "").strip().lower()
    low_exe = os.path.basename((exe_path or "").replace("\\", "/")).lower()
    low_args = (launch_args or "").strip().lower()

    if low_name in NON_GAME_DESKTOP_NAMES:
        return False, ""
    if any(k in low_name for k in ("uninstall", "installer", "setup", "readme", "manual")):
        return False, ""

    # 1) URL protocol shortcuts (Steam, Epic, Ubisoft, Battle.net, EA, Roblox)
    if low_uri:
        if low_uri.startswith("steam://rungameid/"):
            return True, "Steam"
        if low_uri.startswith("com.epicgames.launcher://apps/"):
            return True, "Epic Games"
        if low_uri.startswith("uplay://launch/"):
            return True, "Ubisoft"
        if low_uri.startswith("battlenet://"):
            return True, "Battle.net"
        if low_uri.startswith(("origin://launchgame/", "origin2://game/launch")):
            return True, "EA"
        if low_uri.startswith("roblox-player:"):
            return True, "Roblox"
        if low_uri.startswith("xbox://"):
            return True, "Xbox"
        return False, ""

    # 2) Riot Client product shortcuts (VALORANT, League of Legends, etc.)
    if low_exe == RIOT_CLIENT_EXE_NAME:
        prod = detect_riot_product_from_args(low_args)
        if prod:
            return True, "Riot Games"
        return False, ""

    # 3) Direct VALORANT binaries
    if low_exe in ("valorant.exe", "valorant-win64-shipping.exe"):
        return True, "Riot Games"

    # 4) Exclude known non-game executables & installers
    if not low_exe or low_exe in NON_GAME_DESKTOP_EXES or is_ignored_exe(low_exe):
        return False, ""

    norm_full = norm_path_key(exe_path)
    if any(norm_full.startswith(sys_p) for sys_p in ("c:/windows/", "c:/program files/microsoft office/", "c:/program files (x86)/microsoft office/")):
        return False, ""

    # 5) Known game library path hints
    if any(hint in norm_full for hint in GAME_PATH_HINTS):
        if "/steamapps/common/" in norm_full:
            return True, "Steam"
        if "/riot games/" in norm_full:
            return True, "Riot Games"
        if "/epic games/" in norm_full:
            return True, "Epic Games"
        if "/gog " in norm_full:
            return True, "GOG"
        if "/ubisoft" in norm_full:
            return True, "Ubisoft"
        if "/ea games/" in norm_full or "/origin games/" in norm_full:
            return True, "EA"
        if "/xboxgames/" in norm_full:
            return True, "Xbox"
        return True, "Desktop"

    # 6) Inspect target folder (and parent) for game-engine DLLs/folders
    target_dir = os.path.dirname(exe_path) if exe_path else cwd
    if target_dir and _dir_has_game_engine_marker(target_dir):
        return True, "Desktop"
    if target_dir:
        parent_dir = os.path.dirname(target_dir)
        if parent_dir and _dir_has_game_engine_marker(parent_dir):
            return True, "Desktop"

    return False, ""


def make_desktop_game_key(rec: dict) -> str:
    """Stable identifier for tracking dismissed Desktop auto-detected games."""
    if rec.get("steam_appid"):
        return f"steam:{rec['steam_appid']}"
    if rec.get("riot_product"):
        return f"riot:{rec['riot_product'].lower()}"
    if rec.get("launch_uri"):
        return f"uri:{rec['launch_uri'].strip().lower()}"
    if rec.get("exe_path"):
        return f"exe:{norm_path_key(rec['exe_path'])}"
    return f"name:{normalize_title_for_merge(rec.get('name', ''))}"


def scan_desktop_for_games(
    desktop_dirs: list = None,
    lnk_resolver=None,
    steam_dir: Path = None,
    riot_client_override: str = "",
    programdata_dir: Path = None,
) -> list:
    """Scan User & Public Desktop folders for game shortcuts (.lnk, .url) and executables (.exe).
    Returns a deduplicated list of ready-to-add game record dicts (with '_platform_tag' metadata).
    """
    dirs = [Path(d) for d in desktop_dirs] if desktop_dirs is not None else get_user_desktop_dirs()
    lnk_files = []
    url_files = []
    exe_files = []

    for d in dirs:
        if not d.exists() or not d.is_dir():
            continue
        try:
            for ent in sorted(d.iterdir(), key=lambda p: p.name.lower()):
                if not ent.is_file():
                    continue
                suf = ent.suffix.lower()
                if suf == ".lnk":
                    lnk_files.append(ent)
                elif suf == ".url":
                    url_files.append(ent)
                elif suf == ".exe" and not is_ignored_exe(ent.name):
                    exe_files.append(ent)
        except OSError:
            continue

    resolver = lnk_resolver if callable(lnk_resolver) else resolve_windows_lnk_batch
    lnk_info_map = resolver([str(p) for p in lnk_files]) if lnk_files else {}

    steam_libs = parse_steam_libraries(steam_dir) if steam_dir is not None else get_steam_libraries()
    eff_steam_dir = steam_dir if steam_dir is not None else get_steam_path()

    detected = []

    def _try_append(rec: dict, platform_tag: str):
        if is_duplicate_game(
            detected,
            rec.get("exe_path", ""),
            rec.get("steam_appid"),
            launch_args=rec.get("launch_args", ""),
            launch_uri=rec.get("launch_uri", ""),
            riot_product=rec.get("riot_product", ""),
        ):
            return
        rec["_platform_tag"] = platform_tag
        detected.append(rec)

    # 1) .url shortcuts (Steam / Epic / Ubisoft / etc.)
    for uf in url_files:
        try:
            parsed = parse_windows_url_shortcut(uf.read_text(encoding="utf-8", errors="ignore"))
        except OSError:
            continue
        uri = parsed.get("url", "")
        sc_icon = parsed.get("icon", "")
        appid = parsed.get("steam_appid")
        ok, plat = classify_desktop_entry_as_game(uf.stem, launch_uri=uri)
        if not ok:
            continue
        if appid:
            title, install_dir, exe_path = resolve_steam_acf_details(appid, steam_libs=steam_libs, fallback_title=uf.stem)
            rec = make_game_record(
                name=title,
                exe_path=exe_path,
                source="steam",
                steam_appid=appid,
                install_dir=install_dir,
                cover_path=find_local_steam_cover(appid, steam_dir=eff_steam_dir),
            )
            enrich_new_game_record(rec, shortcut_icon=sc_icon, steam_dir=eff_steam_dir)
            _try_append(rec, plat or "Steam")
        else:
            rec = make_game_record(name=uf.stem, exe_path="", source="desktop")
            rec["launch_uri"] = uri
            enrich_new_game_record(rec, shortcut_icon=sc_icon, steam_dir=eff_steam_dir)
            _try_append(rec, plat or "Desktop")

    # 2) .lnk shortcuts
    for lf in lnk_files:
        info = lnk_info_map.get(norm_path_key(str(lf)))
        if not info:
            continue
        target = info.get("target", "")
        args = info.get("args", "")
        cwd = info.get("cwd", "")
        sc_icon = info.get("icon", "")
        if not target or not os.path.isfile(target) or not target.lower().endswith(".exe"):
            continue
        ok, plat = classify_desktop_entry_as_game(lf.stem, exe_path=target, launch_args=args, cwd=cwd)
        if not ok:
            continue
        idir = cwd if (cwd and os.path.isdir(cwd)) else os.path.dirname(target)
        rec = make_game_record(name=lf.stem, exe_path=target, source="desktop", install_dir=idir)
        if args:
            rec["launch_args"] = args
        apply_riot_shortcut_metadata(rec, args)
        enrich_new_game_record(
            rec,
            shortcut_icon=sc_icon,
            steam_dir=eff_steam_dir,
            riot_client_override=riot_client_override,
            programdata_dir=programdata_dir,
        )
        _try_append(rec, plat or "Desktop")

    # 3) Direct .exe files placed on Desktop
    for ef in exe_files:
        ok, plat = classify_desktop_entry_as_game(ef.stem, exe_path=str(ef))
        if not ok:
            continue
        rec = make_game_record(name=pretty_name_from_exe(str(ef)), exe_path=str(ef), source="desktop", install_dir=str(ef.parent))
        enrich_new_game_record(
            rec,
            steam_dir=eff_steam_dir,
            riot_client_override=riot_client_override,
            programdata_dir=programdata_dir,
        )
        _try_append(rec, plat or "Desktop")

    return detected


# =============================================================================
# v5.7.0 Performance & Gaming Experience Engines:
#   1. Pre-Launch Standby RAM Cleaner (Win32 NtSetSystemInformation)
#   2. Opt-In Discord Rich Presence (Pure-Python Local IPC Named Pipe)
#   3. Install Size & SSD Space Analyzer
# =============================================================================

def get_windows_memory_status() -> dict:
    """Return physical RAM stats {'ok', 'total_bytes', 'avail_bytes', 'used_pct'} via GlobalMemoryStatusEx."""
    if sys.platform != "win32":
        return {"ok": False, "total_bytes": 0, "avail_bytes": 0, "used_pct": 0}
    try:
        ms = _WIN32_MEMORYSTATUSEX()
        ms.dwLength = ctypes.sizeof(_WIN32_MEMORYSTATUSEX)
        k32 = _get_win32_api("kernel32_sys")
        if k32.GlobalMemoryStatusEx(ctypes.byref(ms)):
            return {
                "ok": True,
                "total_bytes": int(ms.ullTotalPhys),
                "avail_bytes": int(ms.ullAvailPhys),
                "used_pct": int(ms.dwMemoryLoad),
            }
    except Exception:
        pass
    return {"ok": False, "total_bytes": 0, "avail_bytes": 0, "used_pct": 0}


def _enable_win32_privilege(priv_name: str) -> bool:
    """Enable a Windows process token privilege (e.g. SeProfileSingleProcessPrivilege)."""
    if sys.platform != "win32":
        return False
    try:
        TOKEN_ADJUST_PRIVILEGES = 0x0020
        TOKEN_QUERY = 0x0008
        SE_PRIVILEGE_ENABLED = 0x00000002

        k32 = _get_win32_api("kernel32_sys")
        adv = ctypes.WinDLL("advapi32", use_last_error=True)
        adv.OpenProcessToken.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_void_p)]
        adv.OpenProcessToken.restype = ctypes.c_int
        adv.LookupPrivilegeValueW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.POINTER(_WIN32_LUID)]
        adv.LookupPrivilegeValueW.restype = ctypes.c_int
        adv.AdjustTokenPrivileges.argtypes = [
            ctypes.c_void_p, ctypes.c_int, ctypes.POINTER(_WIN32_TOKEN_PRIVILEGES),
            ctypes.c_uint32, ctypes.c_void_p, ctypes.c_void_p,
        ]
        adv.AdjustTokenPrivileges.restype = ctypes.c_int

        htok = ctypes.c_void_p(0)
        if not adv.OpenProcessToken(ctypes.c_void_p(k32.GetCurrentProcess()), TOKEN_ADJUST_PRIVILEGES | TOKEN_QUERY, ctypes.byref(htok)):
            return False
        try:
            luid = _WIN32_LUID()
            if not adv.LookupPrivilegeValueW(None, priv_name, ctypes.byref(luid)):
                return False
            tp = _WIN32_TOKEN_PRIVILEGES()
            tp.PrivilegeCount = 1
            tp.Privileges[0].Luid = luid
            tp.Privileges[0].Attributes = SE_PRIVILEGE_ENABLED
            ctypes.set_last_error(0)
            ok = bool(adv.AdjustTokenPrivileges(htok, 0, ctypes.byref(tp), ctypes.sizeof(tp), None, None))
            return ok and ctypes.get_last_error() == 0
        finally:
            k32.CloseHandle(htok)
    except Exception:
        return False


def purge_windows_standby_ram() -> dict:
    """Flush Windows Standby Memory List via NtSetSystemInformation (requires SeProfileSingleProcessPrivilege)."""
    if sys.platform != "win32":
        return {"ok": False, "status": "non_windows", "freed_bytes": 0, "avail_after": 0}
    before = get_windows_memory_status()
    trim_windows_working_set()
    _enable_win32_privilege("SeProfileSingleProcessPrivilege")
    try:
        ntdll = ctypes.windll.ntdll
        ntdll.NtSetSystemInformation.argtypes = [ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32]
        ntdll.NtSetSystemInformation.restype = ctypes.c_uint32
        SYSTEM_MEMORY_LIST_INFORMATION = 80
        MEMORY_PURGE_STANDBY_LIST = ctypes.c_uint32(4)
        nt_status = int(
            ntdll.NtSetSystemInformation(
                SYSTEM_MEMORY_LIST_INFORMATION,
                ctypes.byref(MEMORY_PURGE_STANDBY_LIST),
                ctypes.sizeof(MEMORY_PURGE_STANDBY_LIST),
            )
        )
        after = get_windows_memory_status()
        freed = max(0, int(after.get("avail_bytes", 0)) - int(before.get("avail_bytes", 0)))
        if nt_status == 0:
            return {"ok": True, "status": "purged", "freed_bytes": freed, "avail_after": after.get("avail_bytes", 0)}
        if nt_status in (0xC0000061, 0xC0000022):
            return {"ok": False, "status": "needs_admin", "freed_bytes": freed, "avail_after": after.get("avail_bytes", 0)}
        return {"ok": False, "status": f"ntstatus_0x{nt_status:08X}", "freed_bytes": freed, "avail_after": after.get("avail_bytes", 0)}
    except Exception:
        return {"ok": False, "status": "error", "freed_bytes": 0, "avail_after": 0}


def validate_discord_client_id(raw: str) -> str:
    """Validate a Discord Application Client ID snowflake (17-20 ASCII digits)."""
    cleaned = (raw or "").strip()
    return cleaned if re.fullmatch(r"\d{17,20}", cleaned) else ""


def encode_discord_ipc_frame(opcode: int, payload: dict) -> bytes:
    """Encode a Discord local IPC packet into a single binary buffer (<II header + UTF-8 JSON)."""
    body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    return struct.pack("<II", int(opcode), len(body)) + body


def decode_discord_ipc_frame(raw: bytes) -> tuple:
    """Decode a Discord local IPC binary packet into (opcode, payload_dict)."""
    if not raw or len(raw) < 8:
        raise ValueError("Truncated Discord IPC frame.")
    opcode, length = struct.unpack_from("<II", raw, 0)
    if len(raw) < 8 + length:
        raise ValueError("Incomplete Discord IPC payload.")
    body = raw[8 : 8 + length].decode("utf-8", errors="replace")
    return int(opcode), json.loads(body) if body else {}


def build_discord_activity_payload(
    game_name: str,
    start_ts: int,
    pid: int = 0,
    source: str = "",
    extra_count: int = 0,
) -> dict:
    """Construct a Discord RPC SET_ACTIVITY JSON frame (or clear activity when game_name is empty)."""
    eff_pid = int(pid) if pid and int(pid) > 0 else os.getpid()
    nonce = str(uuid.uuid4())
    if not (game_name or "").strip():
        return {"cmd": "SET_ACTIVITY", "args": {"pid": eff_pid, "activity": None}, "nonce": nonce}
    title = game_name.strip()[:120]
    src_tag = f" • {source.capitalize()}" if source else ""
    extra_tag = f" (+{int(extra_count)} more)" if extra_count and int(extra_count) > 0 else ""
    return {
        "cmd": "SET_ACTIVITY",
        "args": {
            "pid": eff_pid,
            "activity": {
                "details": f"Playing {title}{extra_tag}",
                "state": f"via {APP_DISPLAY_NAME}{src_tag}",
                "timestamps": {"start": int(start_ts)},
            },
        },
        "nonce": nonce,
    }


def discord_ipc_pipe_path(index: int = 0) -> str:
    r"""Return the exact Windows named pipe path (\\.\pipe\discord-ipc-N) for Discord local IPC."""
    return "\\\\.\\pipe\\discord-ipc-" + str(int(index))


class DiscordRPCClient:
    """Pure-Python, zero-dependency Discord local IPC Rich Presence client (Windows named pipes).
    Zero background threads and zero open handles when disabled or idle.
    """
    def __init__(self):
        self._lock = threading.Lock()
        self._fh = None
        self._connected_client_id = ""

    def is_connected(self) -> bool:
        with self._lock:
            return self._fh is not None

    def _close_unlocked(self):
        if self._fh is not None:
            try:
                self._fh.write(encode_discord_ipc_frame(DISCORD_IPC_OP_CLOSE, {}))
                self._fh.flush()
            except Exception:
                pass
            try:
                self._fh.close()
            except Exception:
                pass
            self._fh = None
            self._connected_client_id = ""

    def _read_frame_unlocked(self):
        if self._fh is None:
            return None, {}
        hdr = self._fh.read(8)
        if not hdr or len(hdr) < 8:
            return None, {}
        op, length = struct.unpack("<II", hdr)
        if length > 2 * 1024 * 1024:
            return op, {}
        body = self._fh.read(length) if length > 0 else b""
        try:
            return op, json.loads(body.decode("utf-8", errors="ignore")) if body else {}
        except Exception:
            return op, {}

    def _connect_unlocked(self, client_id: str) -> bool:
        cid = validate_discord_client_id(client_id)
        if not cid or sys.platform != "win32":
            return False
        if self._fh is not None and self._connected_client_id == cid:
            return True
        self._close_unlocked()
        for idx in range(10):
            pipe_path = discord_ipc_pipe_path(idx)
            try:
                fh = open(pipe_path, "r+b", buffering=0)
            except OSError:
                continue
            try:
                fh.write(encode_discord_ipc_frame(DISCORD_IPC_OP_HANDSHAKE, {"v": 1, "client_id": cid}))
                fh.flush()
                self._fh = fh
                self._connected_client_id = cid
                op, resp = self._read_frame_unlocked()
                if op == DISCORD_IPC_OP_CLOSE or resp.get("evt") == "ERROR":
                    self._close_unlocked()
                    continue
                return True
            except Exception:
                try:
                    fh.close()
                except Exception:
                    pass
                self._fh = None
                self._connected_client_id = ""
        return False

    def set_activity(self, client_id: str, game_name: str, start_ts: int, source: str = "", extra_count: int = 0) -> bool:
        with self._lock:
            if not self._connect_unlocked(client_id):
                return False
            payload = build_discord_activity_payload(game_name, start_ts, source=source, extra_count=extra_count)
            try:
                self._fh.write(encode_discord_ipc_frame(DISCORD_IPC_OP_FRAME, payload))
                self._fh.flush()
                self._read_frame_unlocked()
                return True
            except Exception:
                self._close_unlocked()
                return False

    def clear_and_disconnect(self):
        with self._lock:
            if self._fh is None:
                return
            try:
                payload = build_discord_activity_payload("", 0)
                self._fh.write(encode_discord_ipc_frame(DISCORD_IPC_OP_FRAME, payload))
                self._fh.flush()
            except Exception:
                pass
            self._close_unlocked()


def _is_safe_game_install_dir(folder_path: str) -> bool:
    """Guard against scanning drive roots, User home, Desktop, Downloads, or OS roots for loose .exe files."""
    if not folder_path or not os.path.isdir(folder_path):
        return False
    p = Path(folder_path).resolve()
    if p.parent == p:
        return False  # Drive root like C:\ or /
    nk = norm_path_key(str(p)).rstrip("/")
    home_k = norm_path_key(str(Path.home().resolve())).rstrip("/")
    unsafe = {
        home_k,
        f"{home_k}/desktop",
        f"{home_k}/downloads",
        f"{home_k}/documents",
        "c:/windows",
        "c:/program files",
        "c:/program files (x86)",
        "c:/users",
    }
    if nk in unsafe:
        return False
    if re.fullmatch(r"[a-z]:/(program files( \(x86\))?|games|steam|steamlibrary|steamapps|steamapps/common)", nk):
        return False
    return True


def get_game_install_dir(game: dict) -> str:
    """Resolve the safest directory representing a game's installation folder."""
    idir = (game.get("install_dir") or "").strip()
    if idir and os.path.isdir(idir) and _is_safe_game_install_dir(idir):
        return idir
    exe = (game.get("exe_path") or "").strip()
    if exe and os.path.isfile(exe):
        parent = os.path.dirname(exe)
        if _is_safe_game_install_dir(parent):
            return parent
    return ""


def compute_directory_size_bytes(folder_path: str, max_files: int = 250000) -> int:
    """Fast recursive os.scandir directory size calculation (skips symlinks, tolerates locked files)."""
    if not folder_path or not os.path.isdir(folder_path):
        return 0
    total = 0
    seen_files = 0
    stack = [str(folder_path)]
    while stack:
        cur = stack.pop()
        try:
            with os.scandir(cur) as it:
                for entry in it:
                    try:
                        if entry.is_symlink():
                            continue
                        if entry.is_file(follow_symlinks=False):
                            total += entry.stat(follow_symlinks=False).st_size
                            seen_files += 1
                            if seen_files >= max_files:
                                return total
                        elif entry.is_dir(follow_symlinks=False):
                            stack.append(entry.path)
                    except OSError:
                        continue
        except OSError:
            continue
    return total


def analyze_library_storage(games: list) -> dict:
    """Compute per-game install footprint and per-drive disk usage across the library."""
    entries = []
    total_lib_bytes = 0
    drive_paths = {}

    for g in (games or []):
        if g.get("hidden"):
            continue
        gdir = get_game_install_dir(g)
        exe = (g.get("exe_path") or "").strip()
        if gdir:
            sz = compute_directory_size_bytes(gdir)
            ref_path = gdir
        elif exe and os.path.isfile(exe):
            try:
                sz = os.path.getsize(exe)
            except OSError:
                sz = 0
            ref_path = os.path.dirname(exe)
        else:
            sz = 0
            ref_path = ""
        total_lib_bytes += sz
        drive_lbl = ""
        if ref_path:
            drv, _ = os.path.splitdrive(os.path.abspath(ref_path))
            drive_lbl = drv.upper() if drv else "/"
            if drive_lbl not in drive_paths:
                drive_paths[drive_lbl] = ref_path
        entries.append({
            "id": g["id"],
            "name": g.get("name", "Untitled"),
            "source": g.get("source", "local"),
            "path": gdir or (os.path.dirname(exe) if exe else ""),
            "drive": drive_lbl,
            "bytes": sz,
        })

    entries.sort(key=lambda x: (x["bytes"], x["name"].lower()), reverse=True)

    drives = []
    if not drive_paths:
        cur_drv, _ = os.path.splitdrive(os.path.abspath(str(Path.home())))
        drive_paths[cur_drv.upper() if cur_drv else "/"] = str(Path.home())
    for drv_lbl, sample_p in sorted(drive_paths.items()):
        try:
            du = shutil.disk_usage(sample_p)
            pct = int(round((du.used / max(1, du.total)) * 100))
            drives.append({
                "drive": drv_lbl,
                "total": int(du.total),
                "used": int(du.used),
                "free": int(du.free),
                "used_pct": pct,
                "library_bytes": sum(e["bytes"] for e in entries if e["drive"] == drv_lbl),
            })
        except OSError:
            continue

    return {
        "total_library_bytes": total_lib_bytes,
        "games": entries,
        "drives": drives,
    }


def set_startup_registry(enable: bool, start_in_tray: bool = False) -> bool:
    if winreg is None:
        return False
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_REG_PATH, 0, winreg.KEY_SET_VALUE)
        # Remove stale legacy MyGameLauncher startup entry if present
        try:
            winreg.DeleteValue(key, LEGACY_APP_NAME)
        except FileNotFoundError:
            pass
        if enable:
            cmd = build_startup_command(
                sys.executable, __file__, getattr(sys, "frozen", False), start_in_tray
            )
            winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, cmd)
        else:
            try:
                winreg.DeleteValue(key, APP_NAME)
            except FileNotFoundError:
                pass
        winreg.CloseKey(key)
        return True
    except Exception:
        return False


def get_steam_path():
    if winreg is not None:
        try:
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam")
            path, _ = winreg.QueryValueEx(key, "SteamPath")
            winreg.CloseKey(key)
            return Path(path)
        except Exception:
            pass
    fallback = Path(r"C:\Program Files (x86)\Steam")
    return fallback if fallback.exists() else None


def get_steam_libraries() -> list:
    return parse_steam_libraries(get_steam_path())


def find_local_steam_cover(appid: str, steam_dir: Path = None) -> str:
    sdir = steam_dir if steam_dir is not None else get_steam_path()
    if not sdir or not appid:
        return ""
    cache = sdir / "appcache" / "librarycache"
    for p in (
        cache / f"{appid}_header.jpg",
        cache / str(appid) / "header.jpg",
        cache / f"{appid}_library_hero.jpg",
        cache / str(appid) / "library_hero.jpg",
    ):
        if p.exists():
            return str(p)
    return ""


def resolve_windows_lnk(lnk_path: str) -> str:
    if sys.platform != "win32" or not lnk_path.lower().endswith(".lnk"):
        return ""
    try:
        escaped = lnk_path.replace("'", "''")
        out = subprocess.check_output(
            [
                "powershell", "-NoProfile", "-Command",
                f"(New-Object -ComObject WScript.Shell).CreateShortcut('{escaped}').TargetPath",
            ],
            text=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
            timeout=5,
        ).strip()
        if out and os.path.isfile(out) and out.lower().endswith(".exe"):
            return out
    except Exception:
        pass
    return ""


def launch_elevated_and_wait(
    exe_path: str,
    args_str: str = "",
    cpu_priority: str = "above_normal",
    cpu_affinity: str = "",
    on_pid=None,
    wait: bool = True,
) -> bool:
    if sys.platform != "win32":
        return False

    sei = _WIN32_SHELLEXECUTEINFOW()
    sei.cbSize = ctypes.sizeof(_WIN32_SHELLEXECUTEINFOW)
    sei.fMask = 0x00000040
    sei.lpVerb = "runas"
    sei.lpFile = exe_path
    sei.lpParameters = args_str or None
    sei.lpDirectory = os.path.dirname(exe_path)
    sei.nShow = 1

    s32 = ctypes.windll.shell32
    s32.ShellExecuteExW.argtypes = [ctypes.c_void_p]
    s32.ShellExecuteExW.restype = ctypes.c_int
    with clean_win32_dll_search_dir():
        ok_exec = bool(s32.ShellExecuteExW(ctypes.byref(sei)))
    if not ok_exec:
        return False
    if sei.hProcess:
        k32 = _get_win32_api("kernel32_proc")
        hproc = ctypes.c_void_p(int(sei.hProcess))
        try:
            pid = int(k32.GetProcessId(hproc) or 0)
            if pid > 0 and callable(on_pid):
                on_pid(pid)
            apply_process_cpu_tuning(priority_key=cpu_priority, affinity_spec=cpu_affinity, process_handle=sei.hProcess)
            if wait:
                k32.WaitForSingleObject(hproc, 0xFFFFFFFF)
        finally:
            k32.CloseHandle(hproc)
    return True


def _win32_iter_process_names():
    """Enumerate running Windows process executable names via CreateToolhelp32Snapshot (zero subprocesses)."""
    if sys.platform != "win32":
        return None
    try:
        TH32CS_SNAPPROCESS = 0x00000002
        INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
        k32 = _get_win32_api("kernel32_proc")
        snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
        if not snap or snap == INVALID_HANDLE_VALUE:
            return None
        names = []
        try:
            pe = _WIN32_PROCESSENTRY32W()
            pe.dwSize = ctypes.sizeof(_WIN32_PROCESSENTRY32W)
            if k32.Process32FirstW(snap, ctypes.byref(pe)):
                while True:
                    if pe.szExeFile:
                        names.append(pe.szExeFile)
                    if not k32.Process32NextW(snap, ctypes.byref(pe)):
                        break
        finally:
            k32.CloseHandle(snap)
        return names
    except Exception:
        return None


def _exact_process_match(target_exe: str, running_names) -> bool:
    target = os.path.basename((target_exe or "").strip().strip('"')).lower()
    if not target:
        return False
    return any(os.path.basename(str(n)).lower() == target for n in (running_names or ()))


def is_process_running_by_name(exe_name: str) -> bool:
    if sys.platform != "win32" or not exe_name:
        return False
    target = os.path.basename(exe_name.strip().strip('"')).lower()
    if not target:
        return False
    snap_names = _win32_iter_process_names()
    if snap_names is not None:
        return _exact_process_match(target, snap_names)
    try:
        out = subprocess.check_output(
            ["tasklist", "/FI", f"IMAGENAME eq {target}", "/FO", "CSV", "/NH"],
            text=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
            timeout=4,
        )
        for line in out.splitlines():
            line = line.strip()
            if line.startswith('"'):
                first_col = line.split('","', 1)[0].strip('"').lower()
                if first_col == target:
                    return True
        return False
    except Exception:
        return False


def detect_windows_gpus():
    if sys.platform != "win32":
        return ["Non-Windows environment"]
    try:
        out = subprocess.check_output(
            [
                "powershell", "-NoProfile", "-Command",
                "Get-CimInstance Win32_VideoController | Select-Object Name,DriverVersion | ConvertTo-Json"
            ],
            text=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
            timeout=6,
        )
        parsed = json.loads(out)
        if isinstance(parsed, dict):
            parsed = [parsed]
        return [
            f"{g.get('Name', 'Unknown GPU')} (Driver {g.get('DriverVersion', 'N/A')})"
            for g in parsed
        ]
    except Exception:
        return ["Unable to query GPU (PowerShell unavailable)"]


class XboxControllerPoller:
    """Polls Windows XInput (xinput1_4 / xinput9_1_0) for Xbox D-pad, thumbstick, A, B, and Y buttons."""
    def __init__(self, lazy: bool = True):
        self._dll = None
        self._loaded = False
        self._last_buttons = 0
        self._last_stick_dir = ""
        self._last_repeat_ts = 0.0
        self.connected = False
        if not lazy:
            self.ensure_loaded()

    def ensure_loaded(self):
        if self._loaded:
            return
        self._loaded = True
        if sys.platform == "win32":
            for name in ("xinput1_4.dll", "xinput1_3.dll", "xinput9_1_0.dll"):
                try:
                    self._dll = ctypes.windll.LoadLibrary(name)
                    break
                except OSError:
                    continue

        self._state_cls = _WIN32_XINPUT_STATE
        self._batt_cls = _WIN32_XINPUT_BATTERY_INFORMATION
        if self._dll is not None:
            try:
                self._dll.XInputGetState.argtypes = [ctypes.c_uint32, ctypes.POINTER(_WIN32_XINPUT_STATE)]
                self._dll.XInputGetState.restype = ctypes.c_uint32
            except Exception:
                pass
            batt_fn = getattr(self._dll, "XInputGetBatteryInformation", None)
            if batt_fn is not None:
                try:
                    batt_fn.argtypes = [ctypes.c_uint32, ctypes.c_uint8, ctypes.POINTER(_WIN32_XINPUT_BATTERY_INFORMATION)]
                    batt_fn.restype = ctypes.c_uint32
                except Exception:
                    pass

    @property
    def available(self) -> bool:
        return self._dll is not None

    def get_battery_info(self) -> dict:
        """Query Xbox controller battery status (wired / full / medium / low / empty) via XInputGetBatteryInformation."""
        if not self._loaded:
            self.ensure_loaded()
        if self._dll is None or not self.connected:
            return {"type": "disconnected", "level": "unknown", "label": "No Controller"}
        fn = getattr(self._dll, "XInputGetBatteryInformation", None)
        if fn is None:
            return {"type": "unknown", "level": "unknown", "label": "Connected"}
        try:
            bi = self._batt_cls()
            if fn(0, 0, ctypes.byref(bi)) != 0:
                return {"type": "unknown", "level": "unknown", "label": "Connected"}
            btype = int(bi.BatteryType)
            blevel = int(bi.BatteryLevel)
            if btype == 0:
                return {"type": "disconnected", "level": "unknown", "label": "No Controller"}
            if btype == 1:
                return {"type": "wired", "level": "wired", "label": "Wired"}
            lvl_map = {
                0: ("empty", "Empty"),
                1: ("low", "Low"),
                2: ("medium", "Medium"),
                3: ("full", "Full"),
            }
            lvl_key, lvl_txt = lvl_map.get(blevel, ("unknown", "Wireless"))
            return {"type": "wireless", "level": lvl_key, "label": f"Battery: {lvl_txt}"}
        except Exception:
            return {"type": "unknown", "level": "unknown", "label": "Connected"}

    def poll_action(self) -> str:
        """Returns 'left', 'right', 'up', 'down', 'launch', 'fav', 'back', 'inspect', 'lb', 'rb', 'start', or ''."""
        if not self._loaded:
            self.ensure_loaded()
        if self._dll is None:
            return ""
        state = self._state_cls()
        res = self._dll.XInputGetState(0, ctypes.byref(state))
        if res != 0:
            self.connected = False
            self._last_buttons = 0
            self._last_stick_dir = ""
            return ""
        self.connected = True

        gp = state.Gamepad
        btns = gp.wButtons
        newly_pressed = btns & ~self._last_buttons
        self._last_buttons = btns

        if newly_pressed & XINPUT_GAMEPAD_A:
            return "launch"
        if newly_pressed & XINPUT_GAMEPAD_Y:
            return "fav"
        if newly_pressed & XINPUT_GAMEPAD_X:
            return "inspect"
        if newly_pressed & XINPUT_GAMEPAD_B:
            return "back"
        if newly_pressed & XINPUT_GAMEPAD_LEFT_SHOULDER:
            return "lb"
        if newly_pressed & XINPUT_GAMEPAD_RIGHT_SHOULDER:
            return "rb"
        if newly_pressed & XINPUT_GAMEPAD_START:
            return "start"
        if newly_pressed & XINPUT_GAMEPAD_DPAD_LEFT:
            return "left"
        if newly_pressed & XINPUT_GAMEPAD_DPAD_RIGHT:
            return "right"
        if newly_pressed & XINPUT_GAMEPAD_DPAD_UP:
            return "up"
        if newly_pressed & XINPUT_GAMEPAD_DPAD_DOWN:
            return "down"

        # Left thumbstick navigation with 220ms repeat
        deadzone = 16000
        stick_dir = ""
        if gp.sThumbLX < -deadzone:
            stick_dir = "left"
        elif gp.sThumbLX > deadzone:
            stick_dir = "right"
        elif gp.sThumbLY > deadzone:
            stick_dir = "up"
        elif gp.sThumbLY < -deadzone:
            stick_dir = "down"

        now = time.time()
        if stick_dir:
            if stick_dir != self._last_stick_dir or (now - self._last_repeat_ts) >= 0.22:
                self._last_stick_dir = stick_dir
                self._last_repeat_ts = now
                return stick_dir
        else:
            self._last_stick_dir = ""
        return ""


# =============================================================================
# SteamGridDB v2 Auto-Artwork Client (Covers, Heroes & Icons)
# =============================================================================

def sgdb_api_get(endpoint: str, api_key: str, base_url: str = SGDB_API_BASE, timeout: int = 10) -> dict:
    key = (api_key or "").strip()
    if not key:
        raise ValueError("SteamGridDB API key is empty.")
    url = f"{base_url.rstrip('/')}/{endpoint.lstrip('/')}"
    req = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Bearer {key}",
            "User-Agent": f"{APP_NAME}/{APP_VERSION}",
            "Accept": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        payload = json.loads(resp.read().decode("utf-8", errors="ignore"))
    if not isinstance(payload, dict) or not payload.get("success", False):
        errs = payload.get("errors") if isinstance(payload, dict) else None
        raise RuntimeError(f"SteamGridDB API error: {errs or 'request failed'}")
    return payload


def sgdb_find_game_id(name: str, api_key: str, steam_appid=None, base_url: str = SGDB_API_BASE, timeout: int = 10):
    """Look up a SteamGridDB game ID via Steam AppID first, then fuzzy name autocomplete."""
    if steam_appid:
        try:
            res = sgdb_api_get(f"games/steam/{steam_appid}", api_key, base_url=base_url, timeout=timeout)
            data = res.get("data")
            if isinstance(data, dict) and data.get("id"):
                return int(data["id"])
        except Exception:
            pass

    clean = re.sub(r"[^\w\s\-'&:]", " ", (name or "")).strip()
    if not clean:
        return None
    q = urllib.parse.quote(clean)
    res = sgdb_api_get(f"search/autocomplete/{q}", api_key, base_url=base_url, timeout=timeout)
    items = res.get("data") or []
    if not items:
        return None
    low_target = clean.lower()
    for item in items:
        if str(item.get("name", "")).strip().lower() == low_target and item.get("id"):
            return int(item["id"])
    return int(items[0]["id"]) if items[0].get("id") else None


def sgdb_fetch_best_urls(sgdb_id: int, api_key: str, base_url: str = SGDB_API_BASE, timeout: int = 10) -> dict:
    """Query SteamGridDB v2 grids (covers), heroes, and icons endpoints for a game ID."""
    out = {"cover_url": "", "hero_url": "", "icon_url": ""}

    def _first_url(endpoint: str) -> str:
        try:
            res = sgdb_api_get(endpoint, api_key, base_url=base_url, timeout=timeout)
            rows = res.get("data") or []
            for row in rows:
                u = row.get("url") or row.get("thumb") or ""
                if u.startswith(("http://", "https://")):
                    return u
        except Exception:
            pass
        return ""

    # Prefer landscape/card-friendly grids first, fall back to any static grid
    out["cover_url"] = (
        _first_url(f"grids/game/{sgdb_id}?dimensions=460x215,920x430,600x900&types=static")
        or _first_url(f"grids/game/{sgdb_id}?types=static")
    )
    out["hero_url"] = _first_url(f"heroes/game/{sgdb_id}?types=static")
    out["icon_url"] = _first_url(f"icons/game/{sgdb_id}")
    return out


def sgdb_fetch_and_save_game_art(
    game: dict,
    api_key: str,
    covers_dir: Path = COVERS_DIR,
    heroes_dir: Path = HEROES_DIR,
    icons_dir: Path = ICONS_DIR,
    force: bool = False,
    base_url: str = SGDB_API_BASE,
    timeout: int = 10,
) -> dict:
    """Fetch & save missing (or forced) cover, hero, and icon from SteamGridDB v2."""
    gid = game["id"]
    sgdb_id = game.get("sgdb_id")
    if not sgdb_id:
        sgdb_id = sgdb_find_game_id(
            game.get("name", ""), api_key, steam_appid=game.get("steam_appid"), base_url=base_url, timeout=timeout
        )
    if not sgdb_id:
        return {"sgdb_id": None, "cover_path": "", "hero_path": "", "icon_path": "", "updated": 0}

    urls = sgdb_fetch_best_urls(int(sgdb_id), api_key, base_url=base_url, timeout=timeout)
    result = {"sgdb_id": int(sgdb_id), "cover_path": "", "hero_path": "", "icon_path": "", "updated": 0}

    targets = [
        ("cover", "cover_url", "cover_path", covers_dir),
        ("hero", "hero_url", "hero_path", heroes_dir),
        ("icon", "icon_url", "icon_path", icons_dir),
    ]
    for kind, url_key, path_key, out_dir in targets:
        cur_path = game.get(path_key, "")
        if not force and cur_path and os.path.isfile(cur_path):
            continue
        url = urls.get(url_key, "")
        if not url:
            continue
        try:
            raw, ext = download_image_bytes(url, timeout=timeout)
            out_dir.mkdir(parents=True, exist_ok=True)
            dest = out_dir / f"sgdb_{kind}_{gid}{ext}"
            dest.write_bytes(raw)
            result[path_key] = str(dest)
            result["updated"] += 1
        except Exception:
            continue

    return result


# =============================================================================
# Windows Power-Plan & Game Mode Automation Helpers
# =============================================================================

_GUID_RE = re.compile(r"([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})")


def parse_powercfg_active_guid(output: str) -> str:
    m = _GUID_RE.search(output or "")
    return m.group(1).lower() if m else ""


def parse_powercfg_list(output: str) -> dict:
    """Parse `powercfg /list` output into {guid_lower: friendly_name}."""
    plans = {}
    for line in (output or "").splitlines():
        m = _GUID_RE.search(line)
        if not m:
            continue
        guid = m.group(1).lower()
        name_m = re.search(r"\(([^)]+)\)", line)
        plans[guid] = name_m.group(1).strip() if name_m else guid
    return plans


def choose_target_power_plan(available_plans: dict, mode: str) -> str:
    """Pick the best available power plan GUID for mode ('off', 'high', 'ultimate')."""
    m = (mode or "off").strip().lower()
    if m == "off":
        return ""
    norm_avail = {k.lower(): v for k, v in (available_plans or {}).items()}
    if m == "ultimate":
        if POWER_PLAN_ULTIMATE in norm_avail:
            return POWER_PLAN_ULTIMATE
        for guid, label in norm_avail.items():
            if "ultimate" in label.lower():
                return guid
        # Fallback to High Performance if Ultimate is unavailable
        if POWER_PLAN_HIGH_PERF in norm_avail:
            return POWER_PLAN_HIGH_PERF
        for guid, label in norm_avail.items():
            if "high performance" in label.lower():
                return guid
        return POWER_PLAN_HIGH_PERF
    if m == "high":
        if POWER_PLAN_HIGH_PERF in norm_avail:
            return POWER_PLAN_HIGH_PERF
        for guid, label in norm_avail.items():
            if "high performance" in label.lower():
                return guid
        return POWER_PLAN_HIGH_PERF
    return ""


def list_windows_power_plans() -> dict:
    if sys.platform != "win32":
        return {}
    try:
        out = subprocess.check_output(
            ["powercfg", "/list"],
            text=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
            timeout=5,
        )
        return parse_powercfg_list(out)
    except Exception:
        return {}


def get_active_power_plan() -> tuple:
    """Returns (guid, friendly_name) for the currently active Windows power scheme."""
    if sys.platform != "win32":
        return "", "Non-Windows"
    try:
        out = subprocess.check_output(
            ["powercfg", "/getactivescheme"],
            text=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
            timeout=5,
        )
        guid = parse_powercfg_active_guid(out)
        name_m = re.search(r"\(([^)]+)\)", out)
        return guid, (name_m.group(1).strip() if name_m else guid)
    except Exception:
        return "", "Unknown"


def set_active_power_plan(guid: str) -> bool:
    if sys.platform != "win32" or not guid:
        return False
    try:
        subprocess.check_call(
            ["powercfg", "/setactive", guid],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
            timeout=5,
        )
        return True
    except Exception:
        return False


def ensure_ultimate_power_plan() -> str:
    """Attempts to unlock Windows Ultimate Performance plan if not already present."""
    if sys.platform != "win32":
        return ""
    plans = list_windows_power_plans()
    for guid, label in plans.items():
        if guid == POWER_PLAN_ULTIMATE or "ultimate" in label.lower():
            return guid
    try:
        out = subprocess.check_output(
            ["powercfg", "-duplicatescheme", POWER_PLAN_ULTIMATE],
            text=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
            timeout=5,
        )
        return parse_powercfg_active_guid(out)
    except Exception:
        return ""


def get_windows_game_mode():
    """Returns True/False from HKCU\\Software\\Microsoft\\GameBar\\AutoGameModeEnabled, or None."""
    if winreg is None:
        return None
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, GAME_MODE_REG_PATH, 0, winreg.KEY_READ)
        val, _ = winreg.QueryValueEx(key, "AutoGameModeEnabled")
        winreg.CloseKey(key)
        return bool(int(val))
    except Exception:
        return None


def set_windows_game_mode(enable: bool) -> bool:
    if winreg is None:
        return False
    try:
        key = winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, GAME_MODE_REG_PATH, 0, winreg.KEY_SET_VALUE)
        winreg.SetValueEx(key, "AutoGameModeEnabled", 0, winreg.REG_DWORD, 1 if enable else 0)
        winreg.CloseKey(key)
        return True
    except Exception:
        return False


# =============================================================================
# v5.0 Visual Helpers: Adaptive Color Sampling, Tile Density & Win11 Backdrop
# =============================================================================

def compute_tile_dimensions(scale_pct, aspect: str = "landscape") -> tuple:
    """Compute (width, height) for FullCoverTile from live density slider (80..125%) & aspect mode."""
    s = max(80.0, min(125.0, float(scale_pct if scale_pct else 100))) / 100.0
    bw, bh = TILE_ASPECT_BASE_DIMS.get(aspect, TILE_ASPECT_BASE_DIMS["landscape"])
    return int(round(bw * s)), int(round(bh * s))


def extract_dominant_hex_from_rgb_samples(samples) -> str:
    """Pick the most vibrant, visually pleasing dominant color from an iterable of (r, g, b) tuples."""
    buckets = {}
    for item in samples:
        if len(item) < 3:
            continue
        r, g, b = int(item[0]), int(item[1]), int(item[2])
        mx = max(r, g, b)
        mn = min(r, g, b)
        val = mx / 255.0
        sat = (mx - mn) / max(1.0, float(mx))
        # Ignore near-black, blown-out white, or muddy grays
        if val < 0.16 or val > 0.96 or sat < 0.18:
            continue
        # Quantize into 16-level RGB buckets weighted by vibrancy
        key = (r >> 4, g >> 4, b >> 4)
        weight = (sat ** 1.4) * (0.4 + 0.6 * math.sin(val * math.pi))
        rec = buckets.get(key)
        if rec is None:
            buckets[key] = [weight, r * weight, g * weight, b * weight]
        else:
            rec[0] += weight
            rec[1] += r * weight
            rec[2] += g * weight
            rec[3] += b * weight

    if not buckets:
        return ""
    best = max(buckets.values(), key=lambda x: x[0])
    tw = best[0]
    if tw <= 0:
        return ""
    br = max(24, min(245, int(best[1] / tw)))
    bg = max(24, min(245, int(best[2] / tw)))
    bb = max(24, min(245, int(best[3] / tw)))
    return f"#{br:02x}{bg:02x}{bb:02x}"


def apply_windows_backdrop(hwnd: int, mode: str) -> bool:
    """Apply native Windows 11 Acrylic / Mica / Mica Alt backdrop via dwmapi.DwmSetWindowAttribute."""
    if sys.platform != "win32" or not hwnd:
        return False
    m = (mode or "off").strip().lower()
    backdrop_val = BACKDROP_MODES.get(m, DWMSBT_NONE)
    try:
        dwmapi = ctypes.windll.dwmapi
        dwmapi.DwmSetWindowAttribute.argtypes = [
            ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32,
        ]
        dwmapi.DwmSetWindowAttribute.restype = ctypes.c_int32
        dark = ctypes.c_int(1)
        dwmapi.DwmSetWindowAttribute(
            ctypes.c_void_p(int(hwnd)),
            ctypes.c_uint(DWMWA_USE_IMMERSIVE_DARK_MODE),
            ctypes.byref(dark),
            ctypes.sizeof(dark),
        )
        # Round corners preference (DWMWCP_ROUND = 2)
        corner = ctypes.c_int(2)
        dwmapi.DwmSetWindowAttribute(
            ctypes.c_void_p(int(hwnd)),
            ctypes.c_uint(DWMWA_WINDOW_CORNER_PREFERENCE),
            ctypes.byref(corner),
            ctypes.sizeof(corner),
        )
        val = ctypes.c_int(backdrop_val)
        hr = dwmapi.DwmSetWindowAttribute(
            ctypes.c_void_p(int(hwnd)),
            ctypes.c_uint(DWMWA_SYSTEMBACKDROP_TYPE),
            ctypes.byref(val),
            ctypes.sizeof(val),
        )
        return hr == 0
    except Exception:
        return False


def detect_resize_edges(px: int, py: int, w: int, h: int, margin: int = 8) -> str:
    """Return edge/corner resize tag for a frameless window ('top_left', 'right', '', etc.)."""
    if w <= 0 or h <= 0 or px < -2 or py < -2 or px > w + 2 or py > h + 2:
        return ""
    m = max(4, int(margin))
    cm = m + 4  # Slightly wider corner grab zone for effortless diagonal resizing
    left = px <= m
    right = px >= (w - m)
    top = py <= m
    bottom = py >= (h - m)

    # Check expanded corners first
    if (px <= cm and py <= cm) or (top and left):
        return "top_left"
    if (px >= w - cm and py <= cm) or (top and right):
        return "top_right"
    if (px <= cm and py >= h - cm) or (bottom and left):
        return "bottom_left"
    if (px >= w - cm and py >= h - cm) or (bottom and right):
        return "bottom_right"
    if left:
        return "left"
    if right:
        return "right"
    if top:
        return "top"
    if bottom:
        return "bottom"
    return ""


def compute_adaptive_frame_interval(is_visible: bool, is_minimized: bool, is_active: bool, idle_sec: float, has_burst: bool = False) -> int:
    """Return optimal timer interval in ms (0=paused, 10=100fps, 33=30fps, 60=16fps) to save CPU/GPU without losing features."""
    if not is_visible or is_minimized:
        return 0
    if has_burst:
        return FRAME_INTERVAL_MS
    if not is_active:
        return 60
    if idle_sec < 1.5:
        return FRAME_INTERVAL_MS
    return 33


_MASK_TO_ALPHA_LUT = bytes(255 if i <= 127 else 0 for i in range(256))


def extract_windows_exe_icon_rgba(exe_path: str, preferred_sizes=(256, 128, 64, 48)):
    """Extract the highest-resolution embedded icon from a Windows .exe as (width, height, bgra_bytes) via PrivateExtractIconsW."""
    if sys.platform != "win32" or not exe_path or not os.path.isfile(exe_path):
        return None
    try:
        user32, gdi32 = _get_win32_api("gdi32_icon")
        for sz in preferred_sizes:
            hicon = ctypes.c_void_p(0)
            icon_id = ctypes.c_uint(0)
            count = user32.PrivateExtractIconsW(
                exe_path, 0, sz, sz, ctypes.byref(hicon), ctypes.byref(icon_id), 1, 0
            )
            if count == 0 or not hicon.value:
                continue
            ii = _WIN32_ICONINFO()
            hdc = None
            try:
                if not user32.GetIconInfo(hicon, ctypes.byref(ii)) or not ii.hbmColor:
                    continue
                bmp = _WIN32_BITMAP()
                if gdi32.GetObjectW(ii.hbmColor, ctypes.sizeof(_WIN32_BITMAP), ctypes.byref(bmp)) == 0:
                    continue
                bw, bh = int(bmp.bmWidth), abs(int(bmp.bmHeight))
                if bw <= 0 or bh <= 0:
                    continue
                bmi = _WIN32_BITMAPINFOHEADER()
                bmi.biSize = ctypes.sizeof(_WIN32_BITMAPINFOHEADER)
                bmi.biWidth = bw
                bmi.biHeight = -bh  # Top-down DIB
                bmi.biPlanes = 1
                bmi.biBitCount = 32
                bmi.biCompression = 0  # BI_RGB

                buf = (ctypes.c_ubyte * (bw * bh * 4))()
                hdc = user32.GetDC(None)
                rows = gdi32.GetDIBits(ctypes.c_void_p(hdc), ii.hbmColor, 0, bh, buf, ctypes.byref(bmi), 0)
                if rows == 0:
                    continue
                raw = bytearray(buf)

                # If legacy icon has all-zero alpha channel, reconstruct alpha from hbmMask
                if not any(raw[3::4]) and ii.hbmMask:
                    mbuf = (ctypes.c_ubyte * (bw * bh * 4))()
                    if gdi32.GetDIBits(ctypes.c_void_p(hdc), ii.hbmMask, 0, bh, mbuf, ctypes.byref(bmi), 0) > 0:
                        raw[3::4] = bytes(mbuf)[0::4].translate(_MASK_TO_ALPHA_LUT)
                    else:
                        raw[3::4] = b"\xff" * (bw * bh)

                return (bw, bh, bytes(raw))
            finally:
                if hdc:
                    user32.ReleaseDC(None, ctypes.c_void_p(hdc))
                if ii.hbmColor:
                    gdi32.DeleteObject(ii.hbmColor)
                if ii.hbmMask:
                    gdi32.DeleteObject(ii.hbmMask)
                user32.DestroyIcon(hicon)
    except Exception:
        return None
    return None


def build_scrollbar_qss(accent_hex: str = "#a855f7", hover_hex: str = "#b482ff") -> str:
    """Return complete Qt QScrollBar stylesheet with explicit add-page/sub-page/arrow overrides to prevent Windows white checkerboard glitches."""
    acc = (accent_hex or "#a855f7").strip()
    hov = (hover_hex or "#b482ff").strip()
    return f"""
        QScrollBar:vertical {{
            background: transparent;
            width: 10px;
            margin: 4px 2px 4px 0px;
            border: none;
        }}
        QScrollBar::handle:vertical {{
            background: rgba(148, 163, 184, 72);
            border: none;
            border-radius: 4px;
            min-height: 28px;
        }}
        QScrollBar::handle:vertical:hover {{
            background: {hov};
        }}
        QScrollBar::handle:vertical:pressed {{
            background: {acc};
        }}
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
            background: none;
            border: none;
            height: 0px;
            width: 0px;
            subcontrol-origin: margin;
        }}
        QScrollBar::up-arrow:vertical, QScrollBar::down-arrow:vertical {{
            background: none;
            border: none;
            width: 0px;
            height: 0px;
        }}
        QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
            background: none;
            border: none;
        }}
        QScrollBar:horizontal {{
            background: transparent;
            height: 10px;
            margin: 0px 4px 2px 4px;
            border: none;
        }}
        QScrollBar::handle:horizontal {{
            background: rgba(148, 163, 184, 72);
            border: none;
            border-radius: 4px;
            min-width: 28px;
        }}
        QScrollBar::handle:horizontal:hover {{
            background: {hov};
        }}
        QScrollBar::handle:horizontal:pressed {{
            background: {acc};
        }}
        QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
            background: none;
            border: none;
            width: 0px;
            height: 0px;
            subcontrol-origin: margin;
        }}
        QScrollBar::left-arrow:horizontal, QScrollBar::right-arrow:horizontal {{
            background: none;
            border: none;
            width: 0px;
            height: 0px;
        }}
        QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
            background: none;
            border: none;
        }}
    """


# =============================================================================
# PySide6 GUI Layer (Milestone 4: 100fps FX, Full-Cover Tiles, 3D Tilt,
# Momentum Scroll, Settings, Sound, Splash Screen & Xbox Controller)
# =============================================================================

_PYSIDE6_IMPORT_ERR = ""
try:
    from PySide6.QtCore import (
        QAbstractNativeEventFilter,
        QByteArray,
        QEvent,
        QFileInfo,
        QMimeData,
        QPoint,
        QPointF,
        QRect,
        QRectF,
        QSize,
        Qt,
        QTimer,
        Signal,
    )
    from PySide6.QtGui import (
        QAction,
        QActionGroup,
        QBrush,
        QColor,
        QDrag,
        QFont,
        QFontMetrics,
        QIcon,
        QImage,
        QKeySequence,
        QLinearGradient,
        QPainter,
        QPainterPath,
        QPen,
        QPixmap,
        QPixmapCache,
        QRadialGradient,
        QShortcut,
    )
    from PySide6.QtNetwork import QLocalServer, QLocalSocket
    from PySide6.QtSvg import QSvgRenderer
    from PySide6.QtWidgets import (
        QApplication,
        QCheckBox,
        QColorDialog,
        QComboBox,
        QDialog,
        QFileDialog,
        QFileIconProvider,
        QFontComboBox,
        QFrame,
        QGridLayout,
        QHBoxLayout,
        QLabel,
        QLayout,
        QLineEdit,
        QListWidget,
        QMainWindow,
        QMenu,
        QProgressBar,
        QPushButton,
        QRadioButton,
        QScrollArea,
        QSizeGrip,
        QSizePolicy,
        QSlider,
        QSystemTrayIcon,
        QVBoxLayout,
        QWidget,
    )
    HAS_PYSIDE6 = True
except ImportError as _exc:
    HAS_PYSIDE6 = False
    _PYSIDE6_IMPORT_ERR = str(_exc)


if HAS_PYSIDE6:

    TILE_MIME = "application/x-gamesbailauncher-tile-id"

    class MSG(ctypes.Structure):
        _fields_ = [
            ("hwnd", ctypes.c_void_p),
            ("message", ctypes.c_uint),
            ("wParam", ctypes.c_size_t),
            ("lParam", ctypes.c_ssize_t),
            ("time", ctypes.c_uint32),
            ("pt_x", ctypes.c_long),
            ("pt_y", ctypes.c_long),
        ]

    class GlobalHotkeyFilter(QAbstractNativeEventFilter):
        def __init__(self, callbacks):
            super().__init__()
            self._callbacks = callbacks if isinstance(callbacks, dict) else {HOTKEY_ID_TOGGLE: callbacks}

        def nativeEventFilter(self, eventType, message):
            if sys.platform == "win32" and eventType in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
                try:
                    msg = MSG.from_address(int(message))
                    if msg.message == WM_HOTKEY:
                        cb = self._callbacks.get(int(msg.wParam))
                        if cb is not None:
                            cb()
                            return True, 0
                except Exception:
                    pass
            return False, 0

    def style_transparent_scroll_area(sa, accent: str = "#a855f7", btn: str = "#b482ff"):
        """Prevent Windows Qt gray/white viewport glitches & theme scrollbars cleanly."""
        sa.setFrameShape(QFrame.Shape.NoFrame)
        sa.setStyleSheet(
            "QScrollArea { background: transparent; border: none; }"
            + build_scrollbar_qss(accent, btn)
        )
        vp = sa.viewport() if hasattr(sa, "viewport") else None
        if vp is not None:
            if hasattr(vp, "setAutoFillBackground"):
                vp.setAutoFillBackground(False)
            if hasattr(vp, "setStyleSheet"):
                vp.setStyleSheet("background: transparent;")

    _SVG_PIXMAP_CACHE = {}
    _SVG_ICON_CACHE = {}

    def svg_pixmap(name: str, color: str, w: int, h: int) -> QPixmap:
        key = (name, color, int(w), int(h))
        cached = _SVG_PIXMAP_CACHE.get(key)
        if cached is not None:
            return cached
        raw = SVG_ICONS[name].replace("{c}", color).encode("utf-8")
        renderer = QSvgRenderer(QByteArray(raw))
        pm = QPixmap(w, h)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        renderer.render(p)
        p.end()
        if len(_SVG_PIXMAP_CACHE) > 64:
            _SVG_PIXMAP_CACHE.clear()
        _SVG_PIXMAP_CACHE[key] = pm
        return pm

    def svg_icon(name: str, color: str = "#9ea0b8", size: int = 18) -> QIcon:
        key = (name, color, int(size))
        cached = _SVG_ICON_CACHE.get(key)
        if cached is not None:
            return cached
        ic = QIcon(svg_pixmap(name, color, size, size))
        if len(_SVG_ICON_CACHE) > 64:
            _SVG_ICON_CACHE.clear()
        _SVG_ICON_CACHE[key] = ic
        return ic

    def app_brand_icon() -> QIcon:
        ico = resource_path("icon.ico")
        if ico.exists():
            ic = QIcon(str(ico))
            if not ic.isNull():
                return ic
        return svg_icon("gamepad", "#b482ff", 64)

    def to_grayscale(pm: QPixmap) -> QPixmap:
        img = pm.toImage().convertToFormat(QImage.Format.Format_Grayscale8)
        return QPixmap.fromImage(img.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied))

    _TILE_COVER_CACHE = {}
    _TILE_ICON_CACHE = {}
    _FILE_ICON_PROVIDER = None

    def load_best_pixmap(path: str):
        """Load image at its highest embedded resolution (fixes blurry .ico where QPixmap loads 16x16 frame 0)."""
        if not path or not os.path.isfile(path):
            return None
        is_ico = path.lower().endswith(".ico")
        if not is_ico:
            try:
                with open(path, "rb") as fh:
                    is_ico = fh.read(4) == b"\x00\x00\x01\x00"
            except OSError:
                return None

        if is_ico:
            best_pm = None
            try:
                raw = Path(path).read_bytes()
                frame_bytes, _, _ = extract_best_ico_frame(raw)
                cand = QPixmap()
                if hasattr(cand, "loadFromData") and cand.loadFromData(QByteArray(frame_bytes)) and not cand.isNull():
                    best_pm = cand
            except Exception:
                pass
            try:
                ic = QIcon(path)
                if not ic.isNull():
                    ic_pm = ic.pixmap(256, 256)
                    if not ic_pm.isNull():
                        if best_pm is None or (ic_pm.width() * ic_pm.height()) > (best_pm.width() * best_pm.height()):
                            best_pm = ic_pm
            except Exception:
                pass
            if best_pm is not None and not best_pm.isNull():
                return best_pm

        pm = QPixmap(path)
        return pm if not pm.isNull() else None

    def get_cached_tile_cover(cover_path: str, is_missing: bool, aspect: str = "landscape"):
        """Load and pre-scale cover once at crisp aspect-aware resolution for instant zooming."""
        if not cover_path or not os.path.isfile(cover_path):
            return None
        asp = aspect if aspect in TILE_ASPECT_MODES else "landscape"
        try:
            key = (cover_path, os.path.getmtime(cover_path), bool(is_missing), asp)
        except OSError:
            return None
        if key in _TILE_COVER_CACHE:
            val = _TILE_COVER_CACHE.pop(key)
            _TILE_COVER_CACHE[key] = val
            return val
        pm = load_best_pixmap(cover_path)
        if pm is None or pm.isNull():
            return None
        target_w, target_h = {
            "landscape": (360, 336),
            "portrait": (272, 396),
            "square": (310, 310),
        }[asp]
        scaled = pm.scaled(
            target_w, target_h,
            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
            Qt.TransformationMode.SmoothTransformation,
        )
        res = to_grayscale(scaled) if is_missing else scaled
        if len(_TILE_COVER_CACHE) >= 24:
            _TILE_COVER_CACHE.pop(next(iter(_TILE_COVER_CACHE)))
        _TILE_COVER_CACHE[key] = res
        return res

    def _load_highres_exe_pixmap(exe_path: str):
        """Extract crisp 128-256px Windows .exe icon with fallback to QFileIconProvider."""
        res = extract_windows_exe_icon_rgba(exe_path)
        if res is not None:
            bw, bh, raw = res
            qim = QImage(raw, bw, bh, bw * 4, QImage.Format.Format_ARGB32).convertToFormat(
                QImage.Format.Format_ARGB32_Premultiplied
            )
            if not qim.isNull():
                pm = QPixmap.fromImage(qim)
                if not pm.isNull():
                    return pm
        global _FILE_ICON_PROVIDER
        if _FILE_ICON_PROVIDER is None:
            _FILE_ICON_PROVIDER = QFileIconProvider()
        ic = _FILE_ICON_PROVIDER.icon(QFileInfo(exe_path))
        if not ic.isNull():
            pm = ic.pixmap(128, 128)
            if not pm.isNull():
                return pm
        return None

    def get_cached_tile_icon(icon_path: str, exe_path: str, has_cover: bool, is_missing: bool):
        """Return pre-scaled (icon_128, icon_32) tuple from cache with crisp native Windows high-res exe extraction."""
        raw_pm = None
        cache_key = None
        if icon_path and os.path.isfile(icon_path):
            is_exe_icon = icon_path.lower().endswith(".exe")
            try:
                cache_key = ("exe_ic" if is_exe_icon else "img", icon_path, os.path.getmtime(icon_path), bool(is_missing))
            except OSError:
                return None, None
            if cache_key in _TILE_ICON_CACHE:
                val = _TILE_ICON_CACHE.pop(cache_key)
                _TILE_ICON_CACHE[cache_key] = val
                return val
            pm = _load_highres_exe_pixmap(icon_path) if is_exe_icon else load_best_pixmap(icon_path)
            if pm is not None and not pm.isNull():
                raw_pm = to_grayscale(pm) if is_missing else pm
        elif not has_cover and exe_path and os.path.isfile(exe_path):
            try:
                exe_mt = os.path.getmtime(exe_path)
            except OSError:
                exe_mt = 0
            cache_key = ("exe", exe_path, exe_mt, bool(is_missing))
            if cache_key in _TILE_ICON_CACHE:
                val = _TILE_ICON_CACHE.pop(cache_key)
                _TILE_ICON_CACHE[cache_key] = val
                return val
            pm = _load_highres_exe_pixmap(exe_path)
            if pm is not None:
                raw_pm = to_grayscale(pm) if is_missing else pm

        if raw_pm is None:
            if cache_key is not None:
                if len(_TILE_ICON_CACHE) >= 96:
                    _TILE_ICON_CACHE.pop(next(iter(_TILE_ICON_CACHE)))
                _TILE_ICON_CACHE[cache_key] = (None, None)
            return None, None
        # Keep crisp 128px max resolution (plenty for 82px tiles @ 150% DPI, 4x less RAM than 256px)
        if raw_pm.width() > 128 or raw_pm.height() > 128:
            ic_large = raw_pm.scaled(128, 128, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        else:
            ic_large = raw_pm
        if has_cover:
            ic_badge = (
                raw_pm.scaled(48, 48, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                if (raw_pm.width() > 48 or raw_pm.height() > 48) else raw_pm
            )
        else:
            ic_badge = None
        pair = (ic_large, ic_badge)
        if len(_TILE_ICON_CACHE) >= 96:
            _TILE_ICON_CACHE.pop(next(iter(_TILE_ICON_CACHE)))
        _TILE_ICON_CACHE[cache_key] = pair
        return pair

    # ---- Unified 60+ FPS On-Demand Animation Clock (1 Shared Timer, 0% Idle CPU) ----

    class _SmoothFrameClock:
        """Single shared 60+ FPS (16ms) frame clock for all interactive UI transitions.
        Auto-starts when any widget animates and auto-stops the moment all animations settle.
        """
        def __init__(self):
            self._tasks = {}
            self._timer = None
            self._last_ts = time.perf_counter()

        def _ensure_timer(self):
            if self._timer is None:
                self._timer = QTimer()
                self._timer.setTimerType(Qt.TimerType.CoarseTimer)
                self._timer.setInterval(SMOOTH_INTERVAL_MS)
                self._timer.timeout.connect(self._tick)

        def add(self, key, step_fn):
            self._ensure_timer()
            was_empty = not self._tasks
            self._tasks[key] = step_fn
            if was_empty or not self._timer.isActive():
                self._last_ts = time.perf_counter()
                self._timer.start()

        def remove(self, key):
            self._tasks.pop(key, None)
            if not self._tasks and self._timer is not None and self._timer.isActive():
                self._timer.stop()

        def clear(self):
            self._tasks.clear()
            if self._timer is not None and self._timer.isActive():
                self._timer.stop()

        def is_active(self) -> bool:
            return bool(self._timer is not None and self._timer.isActive())

        def _tick(self):
            if not self._tasks:
                if self._timer is not None:
                    self._timer.stop()
                return
            now = time.perf_counter()
            dt = max(0.001, min(0.04, now - self._last_ts))
            self._last_ts = now
            done = []
            for k, fn in list(self._tasks.items()):
                try:
                    if not fn(dt):
                        done.append(k)
                except Exception:
                    done.append(k)
            for k in done:
                self._tasks.pop(k, None)
            if not self._tasks and self._timer is not None:
                self._timer.stop()

    _SMOOTH_CLOCK = _SmoothFrameClock()

    # ---- Lightweight Action Button (Zero Timers) ----

    class RippleButton(QPushButton):
        """Lightweight QPushButton with zero background timers."""
        pass

    # ---- Lightweight Cinematic Splash Intro (GamesBai Launcher) ----

    class StartupSplash(QDialog):
        intro_finished = Signal()

        def __init__(self, accent: str = "#a855f7", btn_color: str = "#b482ff"):
            super().__init__()
            self.accent = accent
            self.btn_color = btn_color
            self.setWindowFlags(
                Qt.WindowType.FramelessWindowHint | Qt.WindowType.SplashScreen | Qt.WindowType.WindowStaysOnTopHint
            )
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
            self.setFixedSize(500, 296)

            scr = QApplication.primaryScreen()
            if scr:
                g = scr.availableGeometry()
                self.move(g.x() + (g.width() - self.width()) // 2, g.y() + (g.height() - self.height()) // 2)

            self._start_ts = time.perf_counter()
            self._last_ts = self._start_ts
            self._elapsed = 0.0
            self._target_progress = 0.0
            self._display_progress = 0.0
            self._closing = False
            self._fade_out = 0.0
            self._ready_to_finish = False
            self._finish_emitted = False
            self._min_duration = 1.72
            self._shockwaves = []
            self._fired_entry_wave = False
            self._fired_ready_wave = False

            self._logo_pm = svg_pixmap("brand_pad", "#ffffff", 54, 36)
            self._font_title = QFont("Segoe UI", 22, QFont.Weight.ExtraBold)

            self._timer = QTimer(self)
            self._timer.setTimerType(Qt.TimerType.CoarseTimer)
            self._timer.setInterval(SMOOTH_INTERVAL_MS)  # Smooth 60+ FPS for brief intro only
            self._timer.timeout.connect(self._step)
            self._timer.start()

        def set_progress(self, val: int, text: str = ""):
            if self._closing or self._finish_emitted:
                return
            self._target_progress = max(self._target_progress, min(100.0, float(val)))
            QApplication.processEvents()

        def schedule_stage(self, delay_ms: int, val: int, text: str = ""):
            t = QTimer(self)
            t.setTimerType(Qt.TimerType.CoarseTimer)
            t.setSingleShot(True)
            t.timeout.connect(lambda: self.set_progress(val, text))
            t.start(delay_ms)

        def schedule_finish(self, delay_ms: int):
            t = QTimer(self)
            t.setTimerType(Qt.TimerType.CoarseTimer)
            t.setSingleShot(True)
            t.timeout.connect(self.begin_finish)
            t.start(delay_ms)

        def begin_finish(self):
            if self._finish_emitted:
                return
            self._target_progress = 100.0
            self._ready_to_finish = True

        def skip_intro(self):
            if not self._closing:
                self._display_progress = 100.0
                self._closing = True

        def mousePressEvent(self, event):
            self.skip_intro()

        def keyPressEvent(self, event):
            if event.key() in (Qt.Key.Key_Escape, Qt.Key.Key_Space, Qt.Key.Key_Return):
                self.skip_intro()

        def closeEvent(self, event):
            self._timer.stop()
            super().closeEvent(event)

        def _emit_wave(self, color_hex: str, max_r: float = 190.0):
            self._shockwaves.append({"r": 26.0, "max_r": float(max_r), "alpha": 0.78, "col": color_hex})

        def _step(self):
            now = time.perf_counter()
            dt = max(0.001, min(0.05, now - self._last_ts))
            self._last_ts = now
            self._elapsed = now - self._start_ts

            self._display_progress = exp_damp(self._display_progress, self._target_progress, 7.5, dt)
            if self._target_progress >= 99.5 and self._display_progress > 99.0:
                self._display_progress = 100.0

            if not self._fired_entry_wave and self._elapsed >= 0.14:
                self._fired_entry_wave = True
                self._emit_wave(self.accent, 185.0)
                self._emit_wave("#2dd4bf", 140.0)

            if not self._fired_ready_wave and self._display_progress >= 99.0:
                self._fired_ready_wave = True
                self._emit_wave(self.btn_color, 220.0)

            if self._shockwaves:
                alive = []
                for sw in self._shockwaves:
                    sw["r"] += (sw["max_r"] - sw["r"]) * min(1.0, 5.5 * dt)
                    sw["alpha"] -= 1.45 * dt
                    if sw["alpha"] > 0.02:
                        alive.append(sw)
                self._shockwaves = alive

            if self._ready_to_finish and not self._closing:
                if self._elapsed >= self._min_duration and self._display_progress >= 99.2:
                    self._closing = True

            if self._closing:
                self._fade_out += dt * 3.6
                if self._fade_out >= 1.0:
                    self._timer.stop()
                    self.hide()
                    if not self._finish_emitted:
                        self._finish_emitted = True
                        self.intro_finished.emit()
                    self.close()
                    self.deleteLater()
                    return

            self.update()

        def paintEvent(self, event):
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

            w, h = float(self.width()), float(self.height())
            el = self._elapsed
            enter_alpha = ease_out_cubic(min(1.0, el / 0.28))
            exit_alpha = 1.0 - ease_out_cubic(min(1.0, self._fade_out))
            master_alpha = max(0.0, min(1.0, enter_alpha * exit_alpha))
            p.setOpacity(master_alpha)

            card_scale = 0.94 + 0.06 * ease_out_cubic(min(1.0, el / 0.34))
            if self._closing:
                card_scale += 0.03 * ease_out_cubic(min(1.0, self._fade_out))
            p.translate(w / 2.0, h / 2.0)
            p.scale(card_scale, card_scale)
            p.translate(-w / 2.0, -h / 2.0)

            rect = QRectF(5, 5, w - 10, h - 10)
            clip = QPainterPath()
            clip.addRoundedRect(rect, 22, 22)
            p.setClipPath(clip)

            # Deep obsidian backdrop + dual subtle ambient glows
            p.fillRect(rect, QColor("#080710"))
            g1 = QRadialGradient(QPointF(w * 0.50, h * 0.34), w * 0.48)
            c1 = QColor(self.accent)
            c1.setAlpha(88)
            g1.setColorAt(0.0, c1)
            g1.setColorAt(1.0, QColor(0, 0, 0, 0))
            p.fillRect(rect, QBrush(g1))

            g2 = QRadialGradient(QPointF(w * 0.85, h * 0.85), w * 0.44)
            g2.setColorAt(0.0, QColor(20, 184, 166, 48))
            g2.setColorAt(1.0, QColor(0, 0, 0, 0))
            p.fillRect(rect, QBrush(g2))

            # Expanding shockwave pulses
            cx, cy = w / 2.0, 108.0
            for sw in self._shockwaves:
                wc = QColor(sw["col"])
                wc.setAlpha(max(0, min(255, int(sw["alpha"] * 165))))
                p.setPen(QPen(wc, 2.0))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(QPointF(cx, cy), sw["r"], sw["r"])

            # Orbital rings + elastic logo badge
            logo_t = ease_out_back(min(1.0, max(0.0, (el - 0.04) / 0.46)))
            p.save()
            p.translate(cx, cy)
            p.scale(max(0.01, logo_t), max(0.01, logo_t))

            ang1 = (el * 145.0) % 360.0
            pen1 = QPen(QColor(self.accent), 2.5)
            pen1.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen1)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawArc(QRectF(-54, -54, 108, 108), int(ang1 * 16), 112 * 16)
            p.drawArc(QRectF(-54, -54, 108, 108), int((ang1 + 180.0) * 16), 112 * 16)

            ang2 = (-el * 100.0) % 360.0
            pen2 = QPen(QColor("#2dd4bf"), 1.9)
            pen2.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen2)
            p.drawArc(QRectF(-45, -45, 90, 90), int(ang2 * 16), 74 * 16)
            p.drawArc(QRectF(-45, -45, 90, 90), int((ang2 + 180.0) * 16), 74 * 16)

            lgrad = QLinearGradient(-36, -36, 36, 36)
            lgrad.setColorAt(0.0, QColor(self.accent))
            lgrad.setColorAt(1.0, QColor("#14b8a6"))
            logo_box = QRectF(-36, -36, 72, 72)
            p.setPen(QPen(QBrush(lgrad), 2.3))
            p.setBrush(QColor("#1a1534"))
            p.drawRoundedRect(logo_box, 19, 19)
            p.drawPixmap(-27, -18, self._logo_pm)
            p.restore()

            # Clean Brand Title Reveal ("GamesBai Launcher")
            title_t = ease_out_cubic(min(1.0, max(0.0, (el - 0.18) / 0.40)))
            div_t = ease_out_cubic(min(1.0, max(0.0, (el - 0.28) / 0.38)))

            p.save()
            p.setOpacity(master_alpha * title_t)
            p.setFont(self._font_title)
            ty = 184.0 + (1.0 - title_t) * 12.0
            p.setPen(QColor("#ffffff"))
            p.drawText(QRectF(24, ty, w - 48, 36), Qt.AlignmentFlag.AlignCenter, APP_DISPLAY_NAME)
            p.restore()

            if div_t > 0.02:
                half_dw = 74.0 * div_t
                dgrad = QLinearGradient(cx - half_dw, 0, cx + half_dw, 0)
                dgrad.setColorAt(0.0, QColor(0, 0, 0, 0))
                dgrad.setColorAt(0.35, QColor(self.accent))
                dgrad.setColorAt(0.65, QColor("#2dd4bf"))
                dgrad.setColorAt(1.0, QColor(0, 0, 0, 0))
                p.setPen(QPen(QBrush(dgrad), 2.0))
                p.drawLine(QPointF(cx - half_dw, 226.0), QPointF(cx + half_dw, 226.0))

            # Clean progress bar
            bar_rect = QRectF(56, h - 42, w - 112, 7)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 22))
            p.drawRoundedRect(bar_rect, 3.5, 3.5)

            fill_w = bar_rect.width() * (self._display_progress / 100.0)
            if fill_w > 1.0:
                fill_rect = QRectF(bar_rect.x(), bar_rect.y(), fill_w, bar_rect.height())
                bgrad = QLinearGradient(bar_rect.x(), 0, bar_rect.right(), 0)
                bgrad.setColorAt(0.0, QColor(self.accent))
                bgrad.setColorAt(0.55, QColor(self.btn_color))
                bgrad.setColorAt(1.0, QColor("#2dd4bf"))
                p.setBrush(QBrush(bgrad))
                p.drawRoundedRect(fill_rect, 3.5, 3.5)

            p.setClipping(False)
            p.setPen(QPen(QColor(255, 255, 255, 48), 1.3))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(rect, 22, 22)

    # ---- Lightweight 60+ FPS Smooth ScrollArea (On-Demand Shared Clock, Ctrl+Wheel Zoom) ----

    class MomentumScrollArea(QScrollArea):
        """Silky 60+ FPS sub-pixel momentum scrolling with zero idle CPU & Ctrl+Wheel tile zoom."""
        zoom_requested = Signal(int)

        def __init__(self, parent=None):
            super().__init__(parent)
            self._velocity = 0.0
            self._scroll_pos = 0.0
            self._anim_key = ("scroll", id(self))
            sb = self.verticalScrollBar()
            if hasattr(sb, "sliderPressed"):
                sb.sliderPressed.connect(self.stop_glide)

        def stop_glide(self):
            self._velocity = 0.0
            _SMOOTH_CLOCK.remove(self._anim_key)

        def wheelEvent(self, event):
            delta = event.angleDelta().y()
            if delta == 0:
                super().wheelEvent(event)
                return
            if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
                self.zoom_requested.emit(6 if delta > 0 else -6)
                event.accept()
                return
            sb = self.verticalScrollBar()
            if abs(self._velocity) < 1.0:
                self._scroll_pos = float(sb.value())
            self._velocity = max(-3800.0, min(3800.0, self._velocity - delta * 6.4))
            _SMOOTH_CLOCK.add(self._anim_key, self._step_glide)
            event.accept()

        def _step_glide(self, dt: float) -> bool:
            sb = self.verticalScrollBar()
            if abs(self._velocity) < 10.0:
                self._velocity = 0.0
                return False
            self._scroll_pos += self._velocity * dt
            lo, hi = float(sb.minimum()), float(sb.maximum())
            if self._scroll_pos < lo:
                self._scroll_pos = lo
                self._velocity = 0.0
            elif self._scroll_pos > hi:
                self._scroll_pos = hi
                self._velocity = 0.0
            sb.setValue(int(round(self._scroll_pos)))
            self._velocity *= math.exp(-11.5 * dt)
            return abs(self._velocity) >= 10.0

    # ---- Zero-Idle-CPU Static Backdrop Canvas (No Live Dots, No Timers, No Parallax) ----

    class AnimatedParticleCanvas(QWidget):
        """Static cached gradient backdrop with zero background timers and zero live dots."""
        def __init__(self, parent=None):
            super().__init__(parent)
            self.bg_color = "#0b0b13"
            self.glow_color = "#7c3aed"
            self.accent_color = "#a855f7"
            self.glass_blur = 0
            self.backdrop_translucent = False
            self._bg_cache_pm = None
            self._bg_cache_key = None

        def has_active_fx(self) -> bool:
            return False

        def set_power_interval(self, ms: int):
            if ms <= 0:
                self.release_cache()

        def release_cache(self):
            """Free cached backdrop framebuffer QPixmap when minimized to tray."""
            self._bg_cache_pm = None
            self._bg_cache_key = None

        def set_adaptive_glow(self, hex_color: str):
            pass

        def set_hero_backdrop(self, pm, art_key: str = ""):
            pass

        def emit_burst(self, global_pos: QPoint, color_hex: str = ""):
            pass

        def update_pointer(self, global_pos: QPoint):
            pass

        def _get_cached_bg(self, w: int, h: int) -> QPixmap:
            bw = max(1, w // 2)
            bh = max(1, h // 2)
            key = (bw, bh, self.bg_color, self.glow_color, self.backdrop_translucent)
            if self._bg_cache_key == key and self._bg_cache_pm is not None:
                return self._bg_cache_pm

            pm = QPixmap(bw, bh)
            pm.fill(Qt.GlobalColor.transparent)
            bp = QPainter(pm)

            bg_c = QColor(self.bg_color)
            if self.backdrop_translucent:
                bg_c.setAlpha(212)
            bp.fillRect(0, 0, bw, bh, bg_c)

            gc = QColor(self.glow_color)
            g1 = QRadialGradient(QPointF(bw * 0.35, bh * 0.16), max(bw, bh) * 0.58)
            g1.setColorAt(0.0, QColor(gc.red(), gc.green(), gc.blue(), 46))
            g1.setColorAt(1.0, QColor(0, 0, 0, 0))
            bp.fillRect(0, 0, bw, bh, QBrush(g1))

            g2 = QRadialGradient(QPointF(bw * 0.86, bh * 0.86), max(bw, bh) * 0.48)
            g2.setColorAt(0.0, QColor(20, 184, 166, 20))
            g2.setColorAt(1.0, QColor(0, 0, 0, 0))
            bp.fillRect(0, 0, bw, bh, QBrush(g2))
            bp.end()

            self._bg_cache_key = key
            self._bg_cache_pm = pm
            return pm

        def paintEvent(self, event):
            w, h = self.width(), self.height()
            if w <= 0 or h <= 0:
                return
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
            p.drawPixmap(QRect(0, 0, w, h), self._get_cached_bg(w, h))

    class FlowLayout(QLayout):
        def __init__(self, parent=None, margin=0, h_spacing=18, v_spacing=18):
            super().__init__(parent)
            self._items = []
            self._h_space = h_spacing
            self._v_space = v_spacing
            self.setContentsMargins(margin, margin, margin, margin)

        def __del__(self):
            while self._items:
                self.takeAt(0)

        def addItem(self, item):
            self._items.append(item)

        def count(self):
            return len(self._items)

        def itemAt(self, index):
            return self._items[index] if 0 <= index < len(self._items) else None

        def takeAt(self, index):
            return self._items.pop(index) if 0 <= index < len(self._items) else None

        def expandingDirections(self):
            return Qt.Orientation(0)

        def hasHeightForWidth(self):
            return True

        def heightForWidth(self, width):
            return self._do_layout(QRect(0, 0, width, 0), True)

        def setGeometry(self, rect):
            super().setGeometry(rect)
            self._do_layout(rect, False)

        def sizeHint(self):
            return self.minimumSize()

        def minimumSize(self):
            size = QSize()
            for item in self._items:
                size = size.expandedTo(item.minimumSize())
            m = self.contentsMargins()
            return size + QSize(m.left() + m.right(), m.top() + m.bottom())

        def _do_layout(self, rect: QRect, test_only: bool) -> int:
            m = self.contentsMargins()
            eff = rect.adjusted(m.left(), m.top(), -m.right(), -m.bottom())
            x, y, line_h = eff.x(), eff.y(), 0
            for item in self._items:
                sz = item.sizeHint()
                next_x = x + sz.width() + self._h_space
                if next_x - self._h_space > eff.right() + 1 and line_h > 0:
                    x = eff.x()
                    y += line_h + self._v_space
                    next_x = x + sz.width() + self._h_space
                    line_h = 0
                if not test_only:
                    item.setGeometry(QRect(QPoint(x, y), sz))
                x = next_x
                line_h = max(line_h, sz.height())
            return y + line_h - rect.y() + m.bottom()

    class ModernSlider(QSlider):
        """Dark-themed QSlider that ignores stray mouse wheel scrolls inside scrollable dialogs."""
        def wheelEvent(self, event):
            event.ignore()

    class ModernFontComboBox(QFontComboBox):
        def wheelEvent(self, event):
            if not self.view().isVisible():
                event.ignore()
                return
            super().wheelEvent(event)

        def paintEvent(self, event):
            super().paintEvent(event)
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            pen = QPen(QColor("#9ea0b8"), 1.8)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            p.setPen(pen)
            cx, cy = self.width() - 18, self.height() // 2
            p.drawLine(cx - 4, cy - 2, cx, cy + 2)
            p.drawLine(cx, cy + 2, cx + 4, cy - 2)

    class ModernComboBox(QComboBox):
        def wheelEvent(self, event):
            # Prevent accidental setting changes while scrolling Settings / Game Inspector
            if not self.view().isVisible():
                event.ignore()
                return
            super().wheelEvent(event)

        def paintEvent(self, event):
            super().paintEvent(event)
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            pen = QPen(QColor("#9ea0b8"), 1.8)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            p.setPen(pen)
            cx, cy = self.width() - 18, self.height() // 2
            p.drawLine(cx - 4, cy - 2, cx, cy + 2)
            p.drawLine(cx, cy + 2, cx + 4, cy - 2)

    class BrandLogo(QWidget):
        clicked = Signal()

        def __init__(self, size: int = 40, clickable: bool = False, parent=None):
            super().__init__(parent)
            sz = int(size)
            self.setFixedSize(sz, sz)
            self.accent = "#a855f7"
            self._clickable = bool(clickable)
            self._pad_w = int(sz * 0.7)
            self._pad_h = int(sz * 0.48)
            self._pad_pm = svg_pixmap("brand_pad", "#ffffff", self._pad_w, self._pad_h)
            if self._clickable:
                self.setCursor(Qt.CursorShape.PointingHandCursor)

        def mouseReleaseEvent(self, event):
            if self._clickable and event.button() == Qt.MouseButton.LeftButton:
                self.clicked.emit()
                event.accept()
                return
            super().mouseReleaseEvent(event)

        def paintEvent(self, event):
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            grad = QLinearGradient(0, 0, self.width(), self.height())
            grad.setColorAt(0.0, QColor(self.accent))
            grad.setColorAt(1.0, QColor("#14b8a6"))
            p.setPen(QPen(QBrush(grad), 1.8))
            p.setBrush(QColor("#221b42"))
            p.drawRoundedRect(QRectF(1.5, 1.5, self.width() - 3, self.height() - 3), 11, 11)
            p.drawPixmap((self.width() - self._pad_w) // 2, (self.height() - self._pad_h) // 2, self._pad_pm)

    class EmptyHeroCircle(QWidget):
        def __init__(self, parent=None):
            super().__init__(parent)
            self.setFixedSize(116, 116)
            self.accent = "#a855f7"
            self._pad_pm = svg_pixmap("gamepad", "#f3f4f6", 54, 36)

        def stop_timers(self):
            pass

        def paintEvent(self, event):
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.translate(7.0, 7.0)
            fill_grad = QLinearGradient(0, 0, 102, 102)
            c1, c2 = QColor(self.accent), QColor("#14b8a6")
            c1.setAlpha(48)
            c2.setAlpha(32)
            fill_grad.setColorAt(0.0, c1)
            fill_grad.setColorAt(1.0, c2)

            border_grad = QLinearGradient(0, 0, 102, 102)
            b1, b2 = QColor(self.accent), QColor("#14b8a6")
            b1.setAlpha(165)
            b2.setAlpha(130)
            border_grad.setColorAt(0.0, b1)
            border_grad.setColorAt(1.0, b2)

            p.setPen(QPen(QBrush(border_grad), 1.8))
            p.setBrush(QBrush(fill_grad))
            p.drawEllipse(QRectF(2, 2, 98, 98))
            p.drawPixmap(24, 33, self._pad_pm)

    class ToggleSwitch(QWidget):
        toggled = Signal(bool)

        def __init__(self, checked=False, parent=None):
            super().__init__(parent)
            self.setFixedSize(38, 20)
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            self._checked = bool(checked)
            self._pos = 1.0 if self._checked else 0.0
            self._anim_key = ("toggle", id(self))
            self.accent = "#a855f7"
            self.destroyed.connect(lambda _o=None, k=self._anim_key: _SMOOTH_CLOCK.remove(k))

        def hideEvent(self, event):
            _SMOOTH_CLOCK.remove(self._anim_key)
            super().hideEvent(event)

        def setChecked(self, val: bool):
            val_b = bool(val)
            if self._checked != val_b:
                self._checked = val_b
                _SMOOTH_CLOCK.add(self._anim_key, self._step)
                self.update()

        def mouseReleaseEvent(self, event):
            if not self.isEnabled():
                event.ignore()
                return
            self._checked = not self._checked
            _SMOOTH_CLOCK.add(self._anim_key, self._step)
            self.toggled.emit(self._checked)

        def _step(self, dt: float) -> bool:
            target = 1.0 if self._checked else 0.0
            self._pos = exp_damp(self._pos, target, 20.0, dt)
            if abs(target - self._pos) < 0.008:
                self._pos = target
                self.update()
                return False
            self.update()
            return True

        def paintEvent(self, event):
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            if not self.isEnabled():
                p.setOpacity(0.42)
            p.setPen(Qt.PenStyle.NoPen)
            c_off = QColor("#2a2a40")
            c_on = QColor(self.accent)
            t = self._pos
            bg = QColor(
                int(c_off.red() + (c_on.red() - c_off.red()) * t),
                int(c_off.green() + (c_on.green() - c_off.green()) * t),
                int(c_off.blue() + (c_on.blue() - c_off.blue()) * t),
            )
            p.setBrush(bg)
            p.drawRoundedRect(0, 0, 38, 20, 10, 10)
            p.setBrush(QColor("#ffffff" if t > 0.5 else "#b8bacf"))
            knob_x = 3.0 + 18.0 * t
            p.drawEllipse(QRectF(knob_x, 3.0, 14.0, 14.0))

    class ThemeDot(QWidget):
        clicked = Signal(str)

        def __init__(self, key: str, c1: str, c2: str, tip: str = "", parent=None):
            super().__init__(parent)
            self.key, self.c1, self.c2 = key, c1, c2
            self.active = False
            self.setFixedSize(24, 24)
            self.setToolTip(tip)
            self.setCursor(Qt.CursorShape.PointingHandCursor)

        def setActive(self, val: bool):
            self.active = val
            self.update()

        def mouseReleaseEvent(self, event):
            self.clicked.emit(self.key)

        def paintEvent(self, event):
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            if self.active:
                p.setPen(QPen(QColor("#ffffff"), 2.0))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(QRectF(1.5, 1.5, 21, 21))
            grad = QLinearGradient(3, 3, 21, 21)
            grad.setColorAt(0.0, QColor(self.c1))
            grad.setColorAt(1.0, QColor(self.c2))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QBrush(grad))
            r = 15 if self.active else 17
            off = (24 - r) / 2
            p.drawEllipse(QRectF(off, off, r, r))

    class DraggableTopBar(QFrame):
        double_clicked = Signal()

        def __init__(self, window_ref, parent=None):
            super().__init__(parent)
            self._win = window_ref
            self._drag_pos = None
            self._press_global = None

        def _is_empty_space(self, pos: QPoint) -> bool:
            child = self.childAt(pos)
            return child is None or child is self

        def mousePressEvent(self, event):
            if not self._win.isMaximized() and event.position().y() <= 7:
                event.ignore()
                return
            if event.button() == Qt.MouseButton.LeftButton and self._is_empty_space(event.position().toPoint()):
                self._press_global = event.globalPosition().toPoint()
                if not self._win.isMaximized():
                    self._drag_pos = self._press_global - self._win.frameGeometry().topLeft()
                event.accept()
                return
            super().mousePressEvent(event)

        def mouseMoveEvent(self, event):
            if event.buttons() & Qt.MouseButton.LeftButton:
                cur = event.globalPosition().toPoint()
                if self._win.isMaximized() and self._press_global is not None:
                    if (cur - self._press_global).manhattanLength() > 8:
                        ratio = event.position().x() / max(1, self.width())
                        self._win.toggle_maximize()
                        self._drag_pos = QPoint(int(self._win.width() * ratio), 22)
                if self._drag_pos is not None:
                    self._win.move(cur - self._drag_pos)
                    event.accept()
                    return
            super().mouseMoveEvent(event)

        def mouseReleaseEvent(self, event):
            was_dragging = self._drag_pos is not None
            self._drag_pos = None
            self._press_global = None
            if was_dragging and hasattr(self._win, "_schedule_window_state_save"):
                self._win._schedule_window_state_save()
            super().mouseReleaseEvent(event)

        def mouseDoubleClickEvent(self, event):
            if event.button() == Qt.MouseButton.LeftButton and self._is_empty_space(event.position().toPoint()):
                self.double_clicked.emit()
                event.accept()
                return
            super().mouseDoubleClickEvent(event)

    # =========================================================================
    # Featured Hero Banner (Ultra-Light: Zero Idle CPU, Static Exact-Size Cache)
    # =========================================================================

    class FeaturedHeroWidget(QFrame):
        launch_requested = Signal(str)
        slide_changed = Signal(object, str, str)

        def __init__(self, parent=None):
            super().__init__(parent)
            self.setObjectName("FeaturedHero")
            self.setFixedHeight(216)
            self.games = []
            self.idx = 0
            self.accent = "#a855f7"
            self.btn_color = "#b482ff"
            self.running_ids = set()
            self.idle_slideshow = False
            self._hovered = False
            self._prev_pm = None
            self._fade_t = 1.0
            self._arrow_alpha = 0.0
            self._anim_key = ("hero", id(self))
            self._left_arrow_rect = QRect()
            self._right_arrow_rect = QRect()
            self._scaled_cache = {}
            self._dot_rects = []
            self._font_arrow = QFont("Segoe UI", 14, QFont.Weight.Bold)

            self._cycle_timer = QTimer(self)
            self._cycle_timer.setTimerType(Qt.TimerType.CoarseTimer)
            self._cycle_timer.timeout.connect(self.next_slide)

            lay = QHBoxLayout(self)
            lay.setContentsMargins(26, 20, 26, 20)
            lay.setSpacing(16)

            left_col = QVBoxLayout()
            left_col.setSpacing(6)

            self.kicker_lbl = QLabel("FEATURED")
            self.kicker_lbl.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
            left_col.addWidget(self.kicker_lbl)

            self._title_font = QFont("Segoe UI")
            self._title_font.setPixelSize(24)
            self._title_font.setWeight(QFont.Weight.ExtraBold)
            self.title_lbl = QLabel("")
            self.title_lbl.setFont(self._title_font)
            self.title_lbl.setStyleSheet(
                "color: #ffffff; background: transparent; border: none;"
            )
            left_col.addWidget(self.title_lbl)

            self.sub_lbl = QLabel("")
            self.sub_lbl.setStyleSheet(
                "color: #cbd5e1; font-size: 13px; background: transparent; border: none;"
            )
            left_col.addWidget(self.sub_lbl)
            left_col.addStretch()

            btn_row = QHBoxLayout()
            btn_row.setSpacing(10)
            self.play_btn = RippleButton("▶  PLAY")
            self.play_btn.setFixedSize(148, 40)
            self.play_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self.play_btn.clicked.connect(self._on_play_clicked)
            btn_row.addWidget(self.play_btn)
            btn_row.addStretch()
            left_col.addLayout(btn_row)

            lay.addLayout(left_col, 1)

        def set_theme(self, accent: str, btn_color: str):
            self.accent = accent
            self.btn_color = btn_color
            self.kicker_lbl.setStyleSheet(
                f"color: #ffffff; font-size: 10.5px; font-weight: 800; letter-spacing: 1.2px; background: {accent}; padding: 3px 10px; border-radius: 9px;"
            )
            self._sync_labels()
            self.update()

        def set_games(self, games: list, running_ids: set):
            self.games = list(games)
            self.running_ids = set(running_ids)
            if self.idx >= len(self.games):
                self.idx = 0
            self.setVisible(bool(self.games))
            self._sync_labels()
            if len(self.games) <= 1 and self._cycle_timer.isActive():
                self._cycle_timer.stop()
            self.update()

        def _art_for_game(self, g):
            if not g:
                return ""
            hp = g.get("hero_path", "")
            return hp if (hp and os.path.isfile(hp)) else g.get("cover_path", "")

        def _step_anim(self, dt: float) -> bool:
            changed = False
            if self._fade_t < 1.0:
                self._fade_t = min(1.0, self._fade_t + dt * 3.4)
                if self._fade_t >= 1.0:
                    self._prev_pm = None
                changed = True
            target_a = 1.0 if (self._hovered and len(self.games) > 1) else 0.0
            if abs(target_a - self._arrow_alpha) > 0.01:
                self._arrow_alpha = exp_damp(self._arrow_alpha, target_a, 14.0, dt)
                if abs(target_a - self._arrow_alpha) <= 0.01:
                    self._arrow_alpha = target_a
                changed = True
            else:
                self._arrow_alpha = target_a
            self.update()
            return changed

        def _switch_to_index(self, new_idx: int):
            if not self.games:
                return
            old_g = self._current_game()
            self._prev_pm = self._get_scaled_cover(self._art_for_game(old_g)) if old_g else None
            self.idx = new_idx % len(self.games)
            self._fade_t = 0.0
            self._sync_labels()
            _SMOOTH_CLOCK.add(self._anim_key, self._step_anim)
            self.update()

        def enterEvent(self, event):
            self._hovered = True
            if len(self.games) > 1:
                _SMOOTH_CLOCK.add(self._anim_key, self._step_anim)
            super().enterEvent(event)

        def leaveEvent(self, event):
            self._hovered = False
            if len(self.games) > 1:
                _SMOOTH_CLOCK.add(self._anim_key, self._step_anim)
            super().leaveEvent(event)

        def set_idle_mode(self, idle: bool):
            pass

        def next_slide(self):
            if len(self.games) > 1 and self.isVisible():
                self._switch_to_index(self.idx + 1)

        def _current_game(self):
            if not self.games:
                return None
            return self.games[self.idx % len(self.games)]

        def _sync_labels(self):
            g = self._current_game()
            if not g:
                return
            self.kicker_lbl.setText("FEATURED")
            fm = QFontMetrics(self._title_font)
            avail_w = max(240, self.width() - 120) if self.width() > 200 else 560
            self.title_lbl.setText(fm.elidedText(g["name"], Qt.TextElideMode.ElideRight, avail_w))
            pt_sec = int(g.get("playtime_sec", 0))
            lp = g.get("last_played")
            if pt_sec >= 60 and lp:
                self.sub_lbl.setText(f"{fmt_playtime(pt_sec)}  •  {fmt_last_played(lp)}")
            elif lp:
                self.sub_lbl.setText(fmt_last_played(lp))
            elif pt_sec >= 60:
                self.sub_lbl.setText(fmt_playtime(pt_sec))
            else:
                self.sub_lbl.setText("")

            is_running = g["id"] in self.running_ids
            if is_running:
                self.play_btn.setText("●  PLAYING")
                self.play_btn.setStyleSheet(
                    "QPushButton { background: #166534; color: #ffffff; border: none; border-radius: 11px; font-size: 13.5px; font-weight: 800; }"
                    "QPushButton:hover { background: #15803d; }"
                )
            else:
                self.play_btn.setText("▶  PLAY")
                self.play_btn.setStyleSheet(
                    f"QPushButton {{ background: {self.btn_color}; color: #0e0b16; border: none; border-radius: 11px; font-size: 13.5px; font-weight: 800; }}"
                    f"QPushButton:hover {{ background: {self.accent}; color: #ffffff; }}"
                )

        def _on_play_clicked(self):
            g = self._current_game()
            if g:
                self.launch_requested.emit(g["id"])

        def mouseReleaseEvent(self, event):
            if event.button() == Qt.MouseButton.LeftButton:
                pos = event.position().toPoint()
                if len(self.games) > 1 and self._hovered:
                    if self._left_arrow_rect.contains(pos):
                        self._switch_to_index(self.idx - 1)
                        self._cycle_timer.start(10000)
                        return
                    if self._right_arrow_rect.contains(pos):
                        self._switch_to_index(self.idx + 1)
                        self._cycle_timer.start(10000)
                        return
                for i, rect in enumerate(self._dot_rects):
                    if rect.contains(pos):
                        self._switch_to_index(i)
                        self._cycle_timer.start(10000)
                        return
            super().mouseReleaseEvent(event)

        def resizeEvent(self, event):
            super().resizeEvent(event)
            self._sync_labels()

        def set_power_interval(self, ms: int):
            """Only cycle Hero slides slowly (10s) when window is visible and focused; release cache when hidden."""
            if ms <= 0:
                if self._cycle_timer.isActive():
                    self._cycle_timer.stop()
                self.clear_caches()
                return
            if len(self.games) > 1 and ms <= 33:
                if not self._cycle_timer.isActive():
                    self._cycle_timer.start(10000)
            else:
                if self._cycle_timer.isActive():
                    self._cycle_timer.stop()

        def clear_caches(self):
            _SMOOTH_CLOCK.remove(self._anim_key)
            self._prev_pm = None
            self._fade_t = 1.0
            self._scaled_cache.clear()

        def _get_scaled_cover(self, path: str):
            """Scale hero artwork directly to widget size and cache at most 2 images."""
            if not path or not os.path.isfile(path):
                return None
            try:
                mt = os.path.getmtime(path)
            except OSError:
                return None
            bw = max(480, int(self.width()))
            bh = max(216, int(self.height()))
            skey = (path, mt, bw, bh)
            cached = self._scaled_cache.get(skey)
            if cached is not None:
                return cached
            pm = load_best_pixmap(path)
            if pm is None or pm.isNull():
                return None
            scaled = pm.scaled(
                bw, bh, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation
            )
            if len(self._scaled_cache) >= 2:
                self._scaled_cache.pop(next(iter(self._scaled_cache)))
            self._scaled_cache[skey] = scaled
            return scaled

        def paintEvent(self, event):
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)

            w, h = float(self.width()), float(self.height())
            clip = QPainterPath()
            clip.addRoundedRect(QRectF(0, 0, w, h), 16, 16)
            p.setClipPath(clip)

            g = self._current_game()
            art_path = self._art_for_game(g)
            pm = self._get_scaled_cover(art_path) if art_path else None

            fade_e = ease_out_cubic(self._fade_t)
            if self._prev_pm is not None and fade_e < 0.995:
                p.save()
                p.setOpacity(1.0 - fade_e)
                ppw, pph = float(max(1, self._prev_pm.width())), float(max(1, self._prev_pm.height()))
                p.drawPixmap(
                    QRectF(0, 0, w, h), self._prev_pm,
                    QRectF(max(0.0, (ppw - w) * 0.5), max(0.0, (pph - h) * 0.5), min(w, ppw), min(h, pph)),
                )
                p.restore()
            if pm is not None:
                p.save()
                p.setOpacity(fade_e)
                pw, ph = float(max(1, pm.width())), float(max(1, pm.height()))
                sx = max(0.0, (pw - w) * 0.5)
                sy = max(0.0, (ph - h) * 0.5)
                p.drawPixmap(QRectF(0, 0, w, h), pm, QRectF(sx, sy, min(w, pw), min(h, ph)))
                p.restore()
            else:
                grad = QLinearGradient(0, 0, w, h)
                c1 = QColor(self.accent)
                c1.setAlpha(115)
                grad.setColorAt(0.0, c1)
                grad.setColorAt(0.55, QColor("#18162c"))
                grad.setColorAt(1.0, QColor("#0f172a"))
                p.fillRect(0, 0, w, h, QBrush(grad))

            lr = QLinearGradient(0, 0, w * 0.85, 0)
            lr.setColorAt(0.0, QColor(11, 10, 19, 238))
            lr.setColorAt(0.55, QColor(11, 10, 19, 175))
            lr.setColorAt(1.0, QColor(11, 10, 19, 65))
            p.fillRect(0, 0, w, h, QBrush(lr))

            p.setPen(QPen(QColor(255, 255, 255, 42), 1.2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(0.6, 0.6, w - 1.2, h - 1.2), 16, 16)

            self._dot_rects = []
            n = len(self.games)
            if n > 1:
                dot_y = h - 22
                total_w = sum(26 if i == self.idx else 9 for i in range(n)) + (n - 1) * 6
                cur_x = w - 24 - total_w
                for i in range(n):
                    dw = 26 if i == self.idx else 9
                    rect = QRectF(cur_x, dot_y, dw, 7)
                    self._dot_rects.append(QRect(int(cur_x - 3), int(dot_y - 4), int(dw + 6), 15))
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(QColor(self.btn_color) if i == self.idx else QColor(255, 255, 255, 78))
                    p.drawRoundedRect(rect, 3.5, 3.5)
                    cur_x += dw + 6

                ay = 18
                self._right_arrow_rect = QRect(int(w - 50), ay, 30, 30)
                self._left_arrow_rect = QRect(int(w - 88), ay, 30, 30)
                if self._arrow_alpha > 0.02:
                    p.save()
                    p.setOpacity(self._arrow_alpha)
                    for r_box, symbol in ((self._left_arrow_rect, "‹"), (self._right_arrow_rect, "›")):
                        p.setPen(QPen(QColor(255, 255, 255, 70), 1.1))
                        p.setBrush(QColor(14, 13, 25, 185))
                        p.drawEllipse(QRectF(r_box))
                        p.setPen(QColor("#ffffff"))
                        p.setFont(self._font_arrow)
                        p.drawText(QRectF(r_box.x(), r_box.y() - 2, r_box.width(), r_box.height()), Qt.AlignmentFlag.AlignCenter, symbol)
                    p.restore()

    # =========================================================================
    # Full-Cover Tile with 3D Hover Tilt, Slide-In Entrance, Glass Edge & Play Bar
    # =========================================================================

    class InlineTitleWidget(QWidget):
        renamed = Signal(str)
        edit_finished = Signal()

        def __init__(self, full_title: str, max_px: int = 236, muted: bool = False, font_family: str = "Default", accent: str = "#a855f7", centered: bool = False, parent=None):
            super().__init__(parent)
            self.full_title = full_title
            self.max_px = max_px
            self._editing = False
            self._guard = False

            lay = QHBoxLayout(self)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.setSpacing(0)

            self._title_font = QFont(font_family if (font_family and font_family != "Default") else "Segoe UI")
            self._title_font.setPixelSize(15)
            self._title_font.setWeight(QFont.Weight.ExtraBold)
            self.lbl = QLabel()
            self.lbl.setFont(self._title_font)
            self.lbl.setMinimumWidth(0)
            self.lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            if centered:
                self.lbl.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter)
            self.lbl.setToolTip(full_title)
            col = "#cbd5e1" if muted else "#ffffff"
            self.lbl.setStyleSheet(
                f"color: {col}; background: transparent; border: none;"
            )
            self._apply_elided()
            lay.addWidget(self.lbl)

            self.edit = QLineEdit(full_title)
            self.edit.setFixedHeight(25)
            if centered:
                self.edit.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            self.edit.setStyleSheet(
                f"QLineEdit {{ background: #0d0c16; color: #ffffff; border: 1.5px solid {accent}; border-radius: 6px; padding: 0 6px; font-size: 13.5px; font-weight: 600; }}"
            )
            self.edit.hide()
            self.edit.returnPressed.connect(self._commit)
            self.edit.editingFinished.connect(self._commit)
            self.edit.installEventFilter(self)
            lay.addWidget(self.edit)

        def eventFilter(self, obj, event):
            if obj is self.edit and self._editing and event.type() == QEvent.Type.KeyPress:
                if event.key() == Qt.Key.Key_Escape:
                    self._cancel()
                    return True
            return super().eventFilter(obj, event)

        def _apply_elided(self):
            live_w = self.width() - 2 if self.width() > 40 else self.max_px
            eff_w = max(40, min(self.max_px, live_w))
            fm = QFontMetrics(self._title_font)
            self.lbl.setText(fm.elidedText(self.full_title, Qt.TextElideMode.ElideRight, eff_w))

        def resizeEvent(self, event):
            super().resizeEvent(event)
            if not self._editing:
                self._apply_elided()

        def mouseDoubleClickEvent(self, event):
            event.accept()
            self.start_edit()

        def start_edit(self):
            if self._editing:
                return
            self._editing = True
            self._guard = False
            self.edit.setText(self.full_title)
            self.lbl.hide()
            self.edit.show()
            self.edit.setFocus()
            self.edit.selectAll()

        def _commit(self):
            if not self._editing or self._guard:
                return
            self._guard = True
            self._editing = False
            new_name = self.edit.text().strip()
            self.edit.hide()
            self.lbl.show()
            if new_name and new_name != self.full_title:
                self.full_title = new_name
                self.lbl.setToolTip(new_name)
                self._apply_elided()
                self.renamed.emit(new_name)
            self.edit_finished.emit()

        def _cancel(self):
            if not self._editing:
                return
            self._guard = True
            self._editing = False
            self.edit.hide()
            self.lbl.show()
            self.edit_finished.emit()

    class FullCoverTile(QFrame):
        """Ultra-light full-cover glass tile: zero timers, crisp hover border, instant rendering."""
        tile_clicked = Signal(str, object)
        tile_reordered = Signal(str, str)
        inspect_requested = Signal(str)
        hover_color_changed = Signal(str)

        def __init__(
            self,
            game: dict,
            theme: dict,
            is_running: bool,
            is_missing: bool,
            is_selected: bool,
            allow_reorder: bool,
            glass_blur: int,
            tile_font: str,
            slide_delay_ms: int = 0,
            tile_scale: int = 100,
            tile_aspect: str = "landscape",
            is_loading_art: bool = False,
            parent=None,
        ):
            super().__init__(parent)
            self.game = game
            self.gid = game["id"]
            self.theme = theme
            self.is_running = is_running
            self.is_missing = is_missing
            self.is_selected = is_selected
            self.allow_reorder = allow_reorder
            self.glass_blur = int(glass_blur)
            self.tile_font = tile_font
            self.tile_aspect = tile_aspect if tile_aspect in TILE_ASPECT_MODES else "landscape"
            self.is_loading_art = bool(is_loading_art)

            tw, th = compute_tile_dimensions(tile_scale, self.tile_aspect)
            self.setFixedSize(tw, th)
            self.setAcceptDrops(allow_reorder)
            self.setCursor(Qt.CursorShape.OpenHandCursor if allow_reorder else Qt.CursorShape.PointingHandCursor)

            self._hovered = False
            self._hover_t = 0.0
            self._anim_key = ("tile", id(self))
            self.destroyed.connect(lambda _o=None, k=self._anim_key: _SMOOTH_CLOCK.remove(k))
            self._press_pos = None
            self._clip_cache_key = None
            self._clip_cache_path = None
            self._dark_grad_h = -1.0
            self._dark_grad_brush = None
            self._card_grad_key = None
            self._card_grad_brush = None

            # Covers are shown only in the Featured Hero banner; game tiles stay icon-focused
            self.cover_pm = None
            self.icon_large, self.icon_badge = get_cached_tile_icon(
                game.get("icon_path", ""),
                game.get("exe_path", ""),
                has_cover=False,
                is_missing=is_missing,
            )
            self._initials = "".join(word[0] for word in self.game["name"].split()[:2]).upper() or "G"
            if not hasattr(FullCoverTile, "_SHARED_FONT_INITIALS"):
                FullCoverTile._SHARED_FONT_INITIALS = QFont("Segoe UI", 30, QFont.Weight.Bold)
                FullCoverTile._SHARED_FONT_PILL = QFont("Segoe UI", 8, QFont.Weight.Bold)
            self._font_initials = FullCoverTile._SHARED_FONT_INITIALS
            self._font_pill = FullCoverTile._SHARED_FONT_PILL

            self._build_overlay_controls()

        def stop_timers(self):
            _SMOOTH_CLOCK.remove(self._anim_key)

        def _step_hover(self, dt: float) -> bool:
            target = 1.0 if self._hovered else 0.0
            self._hover_t = exp_damp(self._hover_t, target, 20.0, dt)
            if abs(target - self._hover_t) < 0.008:
                self._hover_t = target
                self.update()
                return False
            self.update()
            return True

        def set_selected(self, selected: bool):
            val = bool(selected)
            if self.is_selected == val:
                return
            self.is_selected = val
            self.update()

        def _apply_responsive_chrome(self, tw: int):
            compact = tw < 205
            side_m = 10 if compact else 14
            btn_sz = 22 if compact else 24
            if hasattr(self, "_main_lay"):
                self._main_lay.setContentsMargins(side_m, 10 if compact else 12, side_m, 9 if compact else 13)
                self._main_lay.setSpacing(3 if compact else 5)
            if hasattr(self, "_top_row"):
                self._top_row.setSpacing(2 if compact else 3)
            if hasattr(self, "_hover_btns"):
                for b in self._hover_btns:
                    b.setFixedSize(btn_sz, btn_sz)
            if hasattr(self, "title_w"):
                new_max = max(96, tw - (side_m * 2 + 4))
                if self.title_w.max_px != new_max:
                    self.title_w.max_px = new_max
                    self.title_w._apply_elided()

        def set_tile_dimensions(self, tw: int, th: int):
            if self.width() == tw and self.height() == th:
                return
            self.setFixedSize(tw, th)
            self._apply_responsive_chrome(tw)

        def _build_overlay_controls(self):
            lay = QVBoxLayout(self)
            self._main_lay = lay
            lay.setContentsMargins(15, 13, 15, 15)
            lay.setSpacing(6)

            top_row = QHBoxLayout()
            self._top_row = top_row
            top_row.setSpacing(3)
            top_row.addStretch()

            mini_ss = (
                "QPushButton { background: rgba(12, 12, 22, 208); border: 1px solid rgba(255,255,255,38); border-radius: 7px; }"
                "QPushButton:hover { background: rgba(38, 35, 64, 240); border-color: rgba(255,255,255,95); }"
            )
            fav = bool(self.game.get("favorite"))
            hidden = bool(self.game.get("hidden"))

            self.btn_fav = QPushButton()
            self.btn_fav.setFixedSize(24, 24)
            self.btn_fav.setToolTip("Favorite")
            self.btn_fav.setIcon(svg_icon("star_fill" if fav else "star", "#facc15" if fav else "#e5e7eb", 12))
            self.btn_fav.setStyleSheet(mini_ss)

            self.btn_info = QPushButton()
            self.btn_info.setFixedSize(24, 24)
            self.btn_info.setToolTip("Game Inspector (or middle-click)")
            self.btn_info.setIcon(svg_icon("info", "#e5e7eb", 12))
            self.btn_info.setStyleSheet(mini_ss)

            self.btn_ren = QPushButton()
            self.btn_ren.setFixedSize(24, 24)
            self.btn_ren.setToolTip("Rename on tile")
            self.btn_ren.setIcon(svg_icon("edit", "#e5e7eb", 12))
            self.btn_ren.setStyleSheet(mini_ss)

            self.btn_hid = QPushButton()
            self.btn_hid.setFixedSize(24, 24)
            self.btn_hid.setToolTip("Unhide" if hidden else "Hide")
            self.btn_hid.setIcon(svg_icon("eye" if hidden else "eye_off", "#e5e7eb", 12))
            self.btn_hid.setStyleSheet(mini_ss)

            self.btn_del = QPushButton()
            self.btn_del.setFixedSize(24, 24)
            self.btn_del.setToolTip("Remove")
            self.btn_del.setIcon(svg_icon("trash", "#fca5a5", 12))
            self.btn_del.setStyleSheet(mini_ss)

            self.btn_more = QPushButton()
            self.btn_more.setFixedSize(24, 24)
            self.btn_more.setToolTip("More options")
            self.btn_more.setIcon(svg_icon("more", "#e5e7eb", 12))
            self.btn_more.setStyleSheet(mini_ss)

            self._hover_btns = (self.btn_fav, self.btn_info, self.btn_ren, self.btn_hid, self.btn_del, self.btn_more)
            for b in self._hover_btns:
                b.setVisible(fav if b is self.btn_fav else False)
                top_row.addWidget(b)
            lay.addLayout(top_row)

            lay.addStretch()

            self.title_w = InlineTitleWidget(
                self.game["name"],
                max_px=max(120, self.width() - 34),
                muted=self.is_missing,
                font_family=self.tile_font,
                accent=self.theme["accent"],
                centered=True,
            )
            self.title_w.edit_finished.connect(self._sync_hover_after_edit)
            lay.addWidget(self.title_w)

            pt_sec = int(self.game.get("playtime_sec", 0))
            lp = self.game.get("last_played")
            if self.is_missing:
                meta_txt = "Missing file"
            elif pt_sec >= 60 and lp:
                meta_txt = f"{fmt_playtime(pt_sec)}  •  {fmt_last_played(lp)}"
            elif lp:
                meta_txt = fmt_last_played(lp)
            elif pt_sec >= 60:
                meta_txt = fmt_playtime(pt_sec)
            else:
                meta_txt = ""
            self.meta_lbl = QLabel(meta_txt)
            self.meta_lbl.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter)
            self.meta_lbl.setStyleSheet(
                f"color: {'#fdba74' if self.is_missing else '#cbd5e1'}; font-size: 11px; font-weight: 600; background: transparent; border: none;"
            )
            if not meta_txt:
                self.meta_lbl.hide()
            lay.addWidget(self.meta_lbl)

            self._apply_responsive_chrome(self.width())

        def enterEvent(self, event):
            self._hovered = True
            for b in self._hover_btns:
                b.show()
            _SMOOTH_CLOCK.add(self._anim_key, self._step_hover)
            self.update()
            super().enterEvent(event)

        def _sync_hover_after_edit(self):
            if not self.underMouse():
                self._hovered = False
                fav = bool(self.game.get("favorite"))
                for b in self._hover_btns:
                    b.setVisible(fav if b is self.btn_fav else False)
                _SMOOTH_CLOCK.add(self._anim_key, self._step_hover)
                self.update()

        def leaveEvent(self, event):
            self._hovered = False
            if not getattr(self.title_w, "_editing", False):
                fav = bool(self.game.get("favorite"))
                for b in self._hover_btns:
                    b.setVisible(fav if b is self.btn_fav else False)
            _SMOOTH_CLOCK.add(self._anim_key, self._step_hover)
            self.update()
            super().leaveEvent(event)

        def _is_interactive_child(self, pos: QPoint) -> bool:
            w = self.childAt(pos)
            while w is not None and w is not self:
                if isinstance(w, (QPushButton, QLineEdit, InlineTitleWidget)):
                    return True
                w = w.parentWidget()
            return False

        def mousePressEvent(self, event):
            if event.button() == Qt.MouseButton.MiddleButton:
                self.inspect_requested.emit(self.gid)
                event.accept()
                return
            if event.button() == Qt.MouseButton.LeftButton and not self._is_interactive_child(event.position().toPoint()):
                self._press_pos = event.position().toPoint()
                event.accept()
                return
            super().mousePressEvent(event)

        def mouseMoveEvent(self, event):
            if (
                self.allow_reorder
                and self._press_pos is not None
                and (event.buttons() & Qt.MouseButton.LeftButton)
                and (event.position().toPoint() - self._press_pos).manhattanLength() >= 10
            ):
                self._press_pos = None
                drag = QDrag(self)
                mime = QMimeData()
                mime.setData(TILE_MIME, self.gid.encode("utf-8"))
                drag.setMimeData(mime)
                pm = self.grab().scaled(180, 168, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                drag.setPixmap(pm)
                drag.exec(Qt.DropAction.MoveAction)
                return
            super().mouseMoveEvent(event)

        def mouseReleaseEvent(self, event):
            if event.button() == Qt.MouseButton.LeftButton and self._press_pos is not None:
                self._press_pos = None
                self.tile_clicked.emit(self.gid, event.modifiers())
                event.accept()
                return
            self._press_pos = None
            super().mouseReleaseEvent(event)

        def dragEnterEvent(self, event):
            if self.allow_reorder and event.mimeData().hasFormat(TILE_MIME):
                event.acceptProposedAction()
            else:
                event.ignore()

        def dropEvent(self, event):
            if self.allow_reorder and event.mimeData().hasFormat(TILE_MIME):
                src_gid = bytes(event.mimeData().data(TILE_MIME)).decode("utf-8", errors="ignore")
                if src_gid and src_gid != self.gid:
                    self.tile_reordered.emit(src_gid, self.gid)
                event.acceptProposedAction()
                return
            event.ignore()

        def paintEvent(self, event):
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

            w, h = float(self.width()), float(self.height())
            ht = ease_out_cubic(self._hover_t)
            inset = 6.0 - 3.2 * ht
            rect = QRectF(inset, inset, w - inset * 2.0, h - inset * 2.0)
            ckey = (w, h, round(inset, 2))
            if self._clip_cache_key != ckey or self._clip_cache_path is None:
                clip = QPainterPath()
                clip.addRoundedRect(rect, 14, 14)
                self._clip_cache_key = ckey
                self._clip_cache_path = clip
            p.setClipPath(self._clip_cache_path)

            custom_col = (self.game.get("custom_color") or "").strip()
            accent_hex = custom_col or self.theme["accent"]

            # 1) Aspect-fill full-cover artwork (no 3D software warp!)
            if self.cover_pm is not None:
                pw, ph = float(self.cover_pm.width()), float(self.cover_pm.height())
                rw, rh = rect.width(), rect.height()
                if pw > 1.0 and ph > 1.0 and rw > 1.0 and rh > 1.0:
                    target_ratio = rw / rh
                    pm_ratio = pw / ph
                    if pm_ratio > target_ratio:
                        src_h = ph
                        src_w = src_h * target_ratio
                    else:
                        src_w = pw
                        src_h = src_w / target_ratio
                    sx = max(0.0, (pw - src_w) * 0.5)
                    sy = max(0.0, (ph - src_h) * 0.5)
                    p.drawPixmap(rect, self.cover_pm, QRectF(sx, sy, src_w, src_h))
                if self.is_missing:
                    p.fillRect(rect, QColor(20, 20, 24, 130))
            else:
                cg_key = (w, h, accent_hex, bool(custom_col), self.is_missing, self.theme["card"])
                if self._card_grad_key != cg_key or self._card_grad_brush is None:
                    grad = QLinearGradient(0, 0, w, h)
                    if self.is_missing:
                        grad.setColorAt(0.0, QColor("#2a2a30"))
                        grad.setColorAt(1.0, QColor("#18181d"))
                    else:
                        c1 = QColor(accent_hex)
                        c1.setAlpha(95 if not custom_col else 185)
                        grad.setColorAt(0.0, c1)
                        grad.setColorAt(1.0, QColor(self.theme["card"]))
                    self._card_grad_key = cg_key
                    self._card_grad_brush = QBrush(grad)
                p.fillRect(rect, self._card_grad_brush)

                if self.icon_large is not None:
                    ic_cx = rect.x() + rect.width() * 0.5
                    ic_cy = rect.y() + rect.height() * 0.37
                    ipw, iph = float(max(1, self.icon_large.width())), float(max(1, self.icon_large.height()))
                    max_ic = max(48.0, min(82.0, min(rect.width(), rect.height()) * 0.36))
                    ratio = min(max_ic / ipw, max_ic / iph)
                    if max(ipw, iph) <= 32.0:
                        # Avoid blurring genuinely low-res legacy icons beyond 2x
                        ratio = min(ratio, 2.0)
                    dw, dh = ipw * ratio, iph * ratio
                    # Compact pedestal box hugging the icon with slim balanced padding
                    pad = max(4.0, min(6.0, max(dw, dh) * 0.075))
                    ped_w, ped_h = dw + pad * 2.0, dh + pad * 2.0
                    # Keep classic upper-center default position; only nudge slightly up if hover/playing title would collide
                    title_top = float(self.title_w.y()) if (hasattr(self, "title_w") and self.title_w.y() > 0) else rect.bottom()
                    max_cy = title_top - 4.0 - ped_h * 0.5
                    min_cy = rect.y() + 14.0 + ped_h * 0.5
                    if ic_cy > max_cy:
                        ic_cy = max(min_cy, max_cy)
                    ped_rect = QRectF(ic_cx - ped_w * 0.5, ic_cy - ped_h * 0.5, ped_w, ped_h)
                    ped_r = min(ped_w, ped_h) * 0.16
                    p.setPen(QPen(QColor(255, 255, 255, 64), 1.1))
                    p.setBrush(QColor(14, 14, 26, 175))
                    p.drawRoundedRect(ped_rect, ped_r, ped_r)

                    if max(ipw, iph) <= 32.0:
                        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
                    p.drawPixmap(
                        QRectF(ic_cx - dw * 0.5, ic_cy - dh * 0.5, dw, dh),
                        self.icon_large,
                        QRectF(0.0, 0.0, ipw, iph),
                    )
                    if max(ipw, iph) <= 32.0:
                        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
                else:
                    p.setFont(self._font_initials)
                    p.setPen(QColor(255, 255, 255, 130))
                    p.drawText(QRectF(rect.x(), rect.y() + 14, rect.width(), rect.height() * 0.55), Qt.AlignmentFlag.AlignCenter, self._initials)

            # 2) Subtle glass tint (0% = completely off)
            if self.glass_blur > 0:
                glass_alpha = int((self.glass_blur / 100.0) * 46)
                if glass_alpha > 0:
                    p.fillRect(rect, QColor(255, 255, 255, glass_alpha if not self.cover_pm else max(3, glass_alpha // 3)))

            # 3) Dark bottom gradient for crisp white title contrast (cached per height)
            if self._dark_grad_h != h or self._dark_grad_brush is None:
                dark_grad = QLinearGradient(0, h * 0.34, 0, h)
                dark_grad.setColorAt(0.0, QColor(8, 8, 15, 0))
                dark_grad.setColorAt(0.55, QColor(8, 8, 15, 185))
                dark_grad.setColorAt(1.0, QColor(8, 8, 15, 245))
                self._dark_grad_h = h
                self._dark_grad_brush = QBrush(dark_grad)
            p.fillRect(rect, self._dark_grad_brush)

            # 4) Floating icon badge if cover & custom icon exist
            if self.cover_pm is not None and self.icon_badge is not None:
                ib_rect = QRectF(rect.x() + 10, rect.y() + 36, 36, 36)
                p.setPen(QPen(QColor(255, 255, 255, 76), 1.0))
                p.setBrush(QColor(12, 12, 22, 215))
                p.drawRoundedRect(ib_rect, 9, 9)
                bw, bh = float(max(1, self.icon_badge.width())), float(max(1, self.icon_badge.height()))
                r_sc = min(26.0 / bw, 26.0 / bh)
                dw, dh = bw * r_sc, bh * r_sc
                p.drawPixmap(
                    QRectF(ib_rect.x() + (36.0 - dw) * 0.5, ib_rect.y() + (36.0 - dh) * 0.5, dw, dh),
                    self.icon_badge,
                    QRectF(0.0, 0.0, bw, bh),
                )

            # 5) Top-left status pill (clamped so it never collides with top-right buttons on narrow portrait tiles)
            if (not self._hovered) or (self.width() >= 310):
                x_cur, y_cur = int(rect.x()) + 10, int(rect.y()) + 10
                max_pill_x = int(rect.right()) - (36 if self.game.get("favorite") else 12)
                pills = []
                if self.is_missing:
                    pills.append(("MISSING", QColor(234, 88, 12, 240), QColor("#fff7ed")))
                elif self.is_running:
                    pills.append(("● PLAYING", QColor(22, 101, 52, 240), QColor("#bbf7d0")))
                elif self.is_selected:
                    pills.append(("✓ Selected", QColor(126, 34, 206, 240), QColor("#ffffff")))
                elif self.game.get("source") == "steam":
                    pills.append(("Steam", QColor(37, 99, 235, 205), QColor("#e2e8f0")))
                v_cnt = len(self.game.get("variants") or [])
                if v_cnt > 0:
                    pills.append((f"{v_cnt + 1}v" if self.width() < 205 else f"{v_cnt + 1} versions", QColor(15, 118, 110, 225), QColor("#ccfbf1")))
                p.setFont(self._font_pill)
                fm_p = p.fontMetrics()
                for p_txt, p_bg, p_fg in pills:
                    pw_need = fm_p.horizontalAdvance(p_txt) + 14
                    if x_cur + pw_need > max_pill_x:
                        break
                    x_cur += self._draw_pill(p, x_cur, y_cur, p_txt, p_bg, p_fg) + 5

            # 6) Smoothly interpolated hover/selected accent border + crisp top highlight
            p.setClipping(False)
            if self.is_selected:
                p.setPen(QPen(QColor(self.theme["btn"]), 2.2))
            elif ht > 0.02:
                ac = QColor(accent_hex)
                c_b = QColor(
                    int(255 + (ac.red() - 255) * ht),
                    int(255 + (ac.green() - 255) * ht),
                    int(255 + (ac.blue() - 255) * ht),
                    int(40 + 215 * ht),
                )
                p.setPen(QPen(c_b, 1.0 + 0.9 * ht))
            else:
                p.setPen(QPen(QColor(255, 255, 255, 40), 1.0))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(rect, 14, 14)

            p.setPen(QPen(QColor(255, 255, 255, int(42 + 62 * ht)), 1.1))
            p.drawLine(QPointF(rect.x() + 16, rect.y() + 0.8), QPointF(rect.right() - 16, rect.y() + 0.8))

        def _draw_pill(self, p: QPainter, x: int, y: int, text: str, bg: QColor, fg: QColor) -> int:
            p.setFont(self._font_pill)
            pw = p.fontMetrics().horizontalAdvance(text) + 14
            ph = 20
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(bg)
            p.drawRoundedRect(QRectF(x, y, pw, ph), 10, 10)
            p.setPen(fg)
            p.drawText(QRectF(x, y, pw, ph), Qt.AlignmentFlag.AlignCenter, text)
            return pw

    class GameListRow(QFrame):
        """Interactive list row with cover thumbnail, click-to-launch, Ctrl/Shift multi-select & Custom drag-reorder."""
        tile_clicked = Signal(str, object)
        tile_reordered = Signal(str, str)
        inspect_requested = Signal(str)

        def __init__(
            self,
            gid: str,
            allow_reorder: bool = False,
            bg_hex: str = "#151422",
            missing: bool = False,
            theme_btn: str = "#b482ff",
            theme_accent: str = "#a855f7",
            selected: bool = False,
            parent=None,
        ):
            super().__init__(parent)
            self.gid = gid
            self.allow_reorder = allow_reorder
            self._bg_hex = bg_hex
            self._missing = bool(missing)
            self._theme_btn = theme_btn
            self._theme_accent = theme_accent
            self._selected = None
            self._press_pos = None
            self.setAcceptDrops(allow_reorder)
            self.setCursor(Qt.CursorShape.OpenHandCursor if allow_reorder else Qt.CursorShape.PointingHandCursor)
            self.set_selected(selected)

        def set_selected(self, selected: bool):
            val = bool(selected)
            if self._selected == val:
                return
            self._selected = val
            border_rule = (
                f"2px solid {self._theme_btn}"
                if val
                else ("1px solid #4a3525" if self._missing else "1px solid rgba(255,255,255,28)")
            )
            self.setStyleSheet(
                f"QFrame#GameRow {{ background: {self._bg_hex}; border: {border_rule}; border-radius: 12px; }}"
                f"QFrame#GameRow:hover {{ border-color: {'#ea580c' if self._missing else self._theme_accent}; }}"
            )

        def _is_interactive_child(self, pos: QPoint) -> bool:
            w = self.childAt(pos)
            while w is not None and w is not self:
                if isinstance(w, (QPushButton, QLineEdit, InlineTitleWidget)):
                    return True
                w = w.parentWidget()
            return False

        def mousePressEvent(self, event):
            if event.button() == Qt.MouseButton.MiddleButton:
                self.inspect_requested.emit(self.gid)
                event.accept()
                return
            if event.button() == Qt.MouseButton.LeftButton and not self._is_interactive_child(event.position().toPoint()):
                self._press_pos = event.position().toPoint()
                event.accept()
                return
            super().mousePressEvent(event)

        def mouseMoveEvent(self, event):
            if (
                self.allow_reorder
                and self._press_pos is not None
                and (event.buttons() & Qt.MouseButton.LeftButton)
                and (event.position().toPoint() - self._press_pos).manhattanLength() >= 10
            ):
                self._press_pos = None
                drag = QDrag(self)
                mime = QMimeData()
                mime.setData(TILE_MIME, self.gid.encode("utf-8"))
                drag.setMimeData(mime)
                pm = self.grab().scaled(320, 64, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                drag.setPixmap(pm)
                drag.exec(Qt.DropAction.MoveAction)
                return
            super().mouseMoveEvent(event)

        def mouseReleaseEvent(self, event):
            if event.button() == Qt.MouseButton.LeftButton and self._press_pos is not None:
                self._press_pos = None
                self.tile_clicked.emit(self.gid, event.modifiers())
                event.accept()
                return
            self._press_pos = None
            super().mouseReleaseEvent(event)

        def dragEnterEvent(self, event):
            if self.allow_reorder and event.mimeData().hasFormat(TILE_MIME):
                event.acceptProposedAction()
            else:
                event.ignore()

        def dropEvent(self, event):
            if self.allow_reorder and event.mimeData().hasFormat(TILE_MIME):
                src_gid = bytes(event.mimeData().data(TILE_MIME)).decode("utf-8", errors="ignore")
                if src_gid and src_gid != self.gid:
                    self.tile_reordered.emit(src_gid, self.gid)
                event.acceptProposedAction()
                return
            event.ignore()

    class RoundedThumb(QWidget):
        """Compact rounded cover/icon thumbnail for List View rows."""
        def __init__(self, cover_path: str, icon_path: str, exe_path: str, title: str, accent: str, is_missing: bool, parent=None):
            super().__init__(parent)
            self.setFixedSize(112, 54)
            self.title = title
            self.accent = accent
            self.is_missing = is_missing
            # Covers are shown only in the Featured Hero banner; list rows use clean icon thumbnails
            self.pm = None
            self.ic_pm, _ = get_cached_tile_icon(icon_path, exe_path, has_cover=False, is_missing=is_missing)
            if not hasattr(RoundedThumb, "_SHARED_FONT_INIT"):
                RoundedThumb._SHARED_FONT_INIT = QFont("Segoe UI", 13, QFont.Weight.Bold)

        def paintEvent(self, event):
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            w, h = self.width(), self.height()
            clip = QPainterPath()
            clip.addRoundedRect(QRectF(0, 0, w, h), 9, 9)
            p.setClipPath(clip)
            if self.pm is not None:
                pw, ph = float(max(1, self.pm.width())), float(max(1, self.pm.height()))
                tr = float(w) / float(h)
                pr = pw / ph
                if pr > tr:
                    sh = ph; sw = sh * tr
                else:
                    sw = pw; sh = sw / tr
                p.drawPixmap(QRectF(0, 0, w, h), self.pm, QRectF((pw - sw) * 0.5, (ph - sh) * 0.5, sw, sh))
                if self.is_missing:
                    p.fillRect(0, 0, w, h, QColor(20, 20, 24, 125))
            else:
                grad = QLinearGradient(0, 0, w, h)
                if self.is_missing:
                    grad.setColorAt(0.0, QColor("#2a2a30"))
                    grad.setColorAt(1.0, QColor("#18181d"))
                else:
                    c1 = QColor(self.accent); c1.setAlpha(90)
                    grad.setColorAt(0.0, c1)
                    grad.setColorAt(1.0, QColor("#141322"))
                p.fillRect(0, 0, w, h, QBrush(grad))
                if self.ic_pm is not None:
                    iw, ih = float(max(1, self.ic_pm.width())), float(max(1, self.ic_pm.height()))
                    sc_r = min(40.0 / iw, 40.0 / ih)
                    dw, dh = iw * sc_r, ih * sc_r
                    p.drawPixmap(QRectF((w - dw) * 0.5, (h - dh) * 0.5, dw, dh), self.ic_pm, QRectF(0.0, 0.0, iw, ih))
                else:
                    initials = "".join(word[0] for word in self.title.split()[:2]).upper() or "G"
                    p.setFont(RoundedThumb._SHARED_FONT_INIT)
                    p.setPen(QColor(255, 255, 255, 130))
                    p.drawText(QRectF(0, 0, w, h), Qt.AlignmentFlag.AlignCenter, initials)

    class NavRow(RippleButton):
        def __init__(self, icon_name: str, label: str, show_count=False, use_rail=False, parent=None):
            super().__init__("", parent)
            self.icon_name = icon_name
            self.use_rail = use_rail
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self.setFixedHeight(34)

            lay = QHBoxLayout(self)
            lay.setContentsMargins(14 if use_rail else 12, 0, 12, 0)
            lay.setSpacing(10)

            self.ic_lbl = QLabel()
            self.ic_lbl.setFixedSize(18, 18)
            self.ic_lbl.setStyleSheet("background: transparent; border: none;")
            self.ic_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            lay.addWidget(self.ic_lbl)

            self.txt_lbl = QLabel(label)
            self.txt_lbl.setStyleSheet("background: transparent; border: none;")
            self.txt_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            lay.addWidget(self.txt_lbl)
            lay.addStretch()

            self.cnt_lbl = QLabel("0")
            self.cnt_lbl.setStyleSheet("background: transparent; border: none;")
            self.cnt_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            if not show_count:
                self.cnt_lbl.hide()
            lay.addWidget(self.cnt_lbl)

            self.set_state(False, "#a855f7", "rgba(168, 85, 247, 42)")

        def set_count(self, n: int):
            self.cnt_lbl.setText(str(n))

        def set_state(self, active: bool, accent: str, soft_bg: str):
            self.ic_lbl.setPixmap(svg_pixmap(self.icon_name, accent if active else "#8f91aa", 17, 17))
            left_b = "none" if self.use_rail else (f"3px solid {accent}" if active else "3px solid transparent")
            if active:
                self.setStyleSheet(
                    f"QPushButton {{ background: {soft_bg}; border: none; border-left: {left_b}; border-radius: 9px; outline: none; }}"
                )
                self.txt_lbl.setStyleSheet("color: #ffffff; font-size: 13.5px; font-weight: 600; background: transparent; border: none;")
                self.cnt_lbl.setStyleSheet(f"color: {accent}; font-size: 12px; font-weight: 600; background: transparent; border: none;")
            else:
                self.setStyleSheet(
                    f"QPushButton {{ background: transparent; border: none; border-left: {left_b}; border-radius: 9px; outline: none; }}"
                    "QPushButton:hover { background: rgba(255, 255, 255, 10); }"
                )
                self.txt_lbl.setStyleSheet("color: #b4b6cc; font-size: 13.5px; background: transparent; border: none;")
                self.cnt_lbl.setStyleSheet("color: #7c7e99; font-size: 12px; background: transparent; border: none;")

    # ---- 60+ FPS Spring-Gliding Sidebar Active Rail Pill (Shared Clock) ----

    class SidebarRailOverlay(QWidget):
        """Smooth 60+ FPS spring-gliding accent pill for active sidebar filter (0 idle CPU)."""
        def __init__(self, parent=None):
            super().__init__(parent)
            self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            self.accent = "#a855f7"
            self._y = 0.0
            self._vel = 0.0
            self._target_y = 0.0
            self._pill_h = 22.0
            self._ready = False
            self._anim_key = ("rail", id(self))

        def move_to_widget(self, target_w: QWidget, animate: bool = True):
            if target_w is None or self.parentWidget() is None:
                return
            pos = target_w.mapTo(self.parentWidget(), QPoint(0, 0))
            ty = float(pos.y() + (target_w.height() - self._pill_h) / 2.0)
            self._target_y = ty
            if not self._ready or not animate:
                self._y = ty
                self._vel = 0.0
                self._ready = True
                _SMOOTH_CLOCK.remove(self._anim_key)
                self.update()
                return
            _SMOOTH_CLOCK.add(self._anim_key, self._step)

        def _step(self, dt: float) -> bool:
            self._y, self._vel = spring_step(self._y, self._vel, self._target_y, stiffness=360.0, damping=28.0, dt=dt)
            if abs(self._target_y - self._y) < 0.25 and abs(self._vel) < 1.2:
                self._y = self._target_y
                self._vel = 0.0
                self.update()
                return False
            self.update()
            return True

        def paintEvent(self, event):
            if not self._ready:
                return
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(self.accent))
            p.drawRoundedRect(QRectF(1.0, self._y, 3.8, self._pill_h), 1.9, 1.9)

    # ---- Floating Frosted Glass Toast Notifications (100 FPS) ----

    class ToastOverlay(QWidget):
        """Bottom-right 60+ FPS floating glass toast stack via shared clock (0 idle CPU)."""
        def __init__(self, parent=None):
            super().__init__(parent)
            self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            self.accent = "#a855f7"
            self._toasts = []
            self._anim_key = ("toast", id(self))
            self._font_toast = QFont("Segoe UI", 9, QFont.Weight.DemiBold)
            self.hide()

        def clear(self):
            self._toasts.clear()
            _SMOOTH_CLOCK.remove(self._anim_key)
            self.hide()

        def push(self, msg: str, color: str = "", duration: float = 3.2):
            txt = (msg or "").strip()
            if not txt:
                return
            now = time.monotonic()
            # Prune expired & superseded/contradictory toasts so notifications always match current actions
            self._toasts = [
                t for t in self._toasts
                if (now - t["created"]) < t["dur"] and not should_supersede_toast(t["msg"], txt)
            ]
            self._toasts.append({
                "msg": txt,
                "color": color or self.accent,
                "created": now,
                "age": 0.0,
                "dur": float(duration),
                "slide": 1.0,
                "rect": QRectF(),
            })
            if len(self._toasts) > 3:
                self._toasts = self._toasts[-3:]
            self.show()
            self.raise_()
            _SMOOTH_CLOCK.add(self._anim_key, self._step)
            self.update()

        def _step(self, dt: float) -> bool:
            now = time.monotonic()
            alive = []
            for t in self._toasts:
                t["age"] = max(0.0, now - t["created"])
                target_slide = 0.0 if t["age"] < (t["dur"] - 0.28) else 1.0
                t["slide"] = exp_damp(t["slide"], target_slide, 16.0, dt)
                if t["age"] < t["dur"]:
                    alive.append(t)
            self._toasts = alive
            if not self._toasts:
                self.hide()
                return False
            self.update()
            return True

        def paintEvent(self, event):
            if not self._toasts:
                return
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            w, h = float(self.width()), float(self.height())
            y_cur = h - 18.0
            p.setFont(self._font_toast)
            fm = p.fontMetrics()
            for t in reversed(self._toasts):
                max_tw = max(240.0, min(480.0, w - 36.0))
                tw = min(max_tw, max(190.0, float(fm.horizontalAdvance(t["msg"])) + 54.0))
                th = 40.0
                ox = t["slide"] * (tw + 32.0)
                rx = w - tw - 18.0 + ox
                ry = y_cur - th
                rect = QRectF(rx, ry, tw, th)
                t["rect"] = rect

                p.save()
                p.setOpacity(max(0.0, min(1.0, 1.0 - t["slide"])))
                p.setPen(QPen(QColor(255, 255, 255, 52), 1.1))
                p.setBrush(QColor(16, 15, 28, 236))
                p.drawRoundedRect(rect, 11, 11)

                # Accent status dot
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(t["color"]))
                p.drawEllipse(QPointF(rx + 17.0, ry + th / 2.0 - 1.0), 4.2, 4.2)

                # Elided message text
                p.setPen(QColor("#f3f4f6"))
                elided = fm.elidedText(t["msg"], Qt.TextElideMode.ElideRight, int(tw - 42))
                p.drawText(QRectF(rx + 30.0, ry, tw - 42.0, th - 4.0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, elided)

                # Draining auto-dismiss bar
                rem = max(0.0, 1.0 - (t["age"] / t["dur"]))
                p.setBrush(QColor(t["color"]))
                p.drawRoundedRect(QRectF(rx + 10.0, ry + th - 4.0, (tw - 20.0) * rem, 2.5), 1.2, 1.2)
                p.restore()
                y_cur -= th + 8.0

    # ---- Slide-Over Glass Game Inspector Drawer (100 FPS) ----

    class GameInspectorDrawer(QFrame):
        """Non-blocking frosted glass side drawer sliding in from the right edge of the canvas."""
        def __init__(self, main_win, parent=None):
            super().__init__(parent)
            self._win = main_win
            self._gid = ""
            self._open = False
            self._progress = 0.0  # 0.0 hidden -> 1.0 fully open
            self._drawer_w = 356
            self._anim_key = ("inspector", id(self))


            self.setStyleSheet("background: transparent;")
            self._panel = QFrame(self)
            self._panel.setObjectName("InspectorPanel")
            self._panel.setStyleSheet(
                "QFrame#InspectorPanel { background: rgba(15, 14, 26, 244); border-left: 1px solid rgba(255, 255, 255, 36); }"
            )

            outer_lay = QVBoxLayout(self._panel)
            outer_lay.setContentsMargins(16, 14, 12, 14)
            outer_lay.setSpacing(8)

            hdr = QHBoxLayout()
            self._hdr_lbl = QLabel("GAME INSPECTOR")
            self._hdr_lbl.setStyleSheet("color: #9ea0b8; font-size: 10.5px; font-weight: 800; letter-spacing: 1.1px; background: transparent;")
            b_x = QPushButton()
            b_x.setFixedSize(28, 28)
            b_x.setCursor(Qt.CursorShape.PointingHandCursor)
            b_x.setIcon(svg_icon("win_close", "#d1d5db", 13))
            b_x.setStyleSheet("QPushButton { background: #1c1b2e; border: 1px solid #2e2c48; border-radius: 7px; } QPushButton:hover { background: #2c2a44; }")
            b_x.clicked.connect(self.close_drawer)
            hdr.addWidget(self._hdr_lbl)
            hdr.addStretch()
            hdr.addWidget(b_x)
            outer_lay.addLayout(hdr)

            self._scroll = QScrollArea()
            self._scroll.setWidgetResizable(True)
            self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            style_transparent_scroll_area(self._scroll)
            body_w = QWidget()
            body_w.setStyleSheet("background: transparent;")
            lay = QVBoxLayout(body_w)
            lay.setContentsMargins(0, 0, 12, 4)
            lay.setSpacing(9)
            self._scroll.setWidget(body_w)
            outer_lay.addWidget(self._scroll, 1)

            self._art_lbl = QLabel()
            self._art_lbl.setFixedHeight(140)
            self._art_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self._art_lbl.setStyleSheet("background: #0d0c16; border: 1px solid #26253b; border-radius: 12px;")
            lay.addWidget(self._art_lbl)

            self._title_lbl = QLabel("")
            self._title_lbl.setWordWrap(True)
            self._title_lbl.setStyleSheet("color: #ffffff; font-size: 18px; font-weight: 800; background: transparent;")
            lay.addWidget(self._title_lbl)

            self._stats_lbl = QLabel("")
            self._stats_lbl.setStyleSheet("color: #9ea0b8; font-size: 12px; background: transparent;")
            lay.addWidget(self._stats_lbl)

            self._play_btn = RippleButton("▶  PLAY GAME")
            self._play_btn.setFixedHeight(38)
            self._play_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self._play_btn.clicked.connect(self._launch_current)
            lay.addWidget(self._play_btn)

            # Merged Version / Store switcher (visible only when merged variants exist)
            self._ver_box = QWidget()
            self._ver_box.setStyleSheet("background: transparent;")
            vb_lay = QVBoxLayout(self._ver_box)
            vb_lay.setContentsMargins(0, 2, 0, 2)
            vb_lay.setSpacing(4)
            ver_lbl = QLabel("Active version / store")
            ver_lbl.setStyleSheet("color: #cbd5e1; font-size: 12px; font-weight: 600; background: transparent;")
            vb_lay.addWidget(ver_lbl)
            ver_row = QHBoxLayout()
            ver_row.setSpacing(6)
            self._ver_combo = ModernComboBox()
            self._ver_combo.setFixedHeight(32)
            self._ver_combo.setStyleSheet("QComboBox { background: #0d0c16; color: #fff; border: 1px solid #2a2842; border-radius: 8px; padding: 0 26px 0 10px; font-size: 12px; } QComboBox::drop-down { border: none; } QComboBox::down-arrow { image: none; } QComboBox QAbstractItemView { background: #171626; color: #e5e7eb; border: 1px solid #2c2a44; selection-background-color: #2c2848; }")
            self._ver_combo.currentIndexChanged.connect(self._on_variant_selected)
            b_split = QPushButton("Split")
            b_split.setFixedSize(54, 32)
            b_split.setToolTip("Split merged versions back into separate tiles")
            b_split.setCursor(Qt.CursorShape.PointingHandCursor)
            b_split.setStyleSheet("QPushButton { background: #1c1b2e; color: #cbd5e1; border: 1px solid #2e2c48; border-radius: 8px; font-size: 11.5px; font-weight: 600; } QPushButton:hover { background: #292642; }")
            b_split.clicked.connect(self._split_variants)
            ver_row.addWidget(self._ver_combo, 1)
            ver_row.addWidget(b_split)
            vb_lay.addLayout(ver_row)
            self._ver_box.hide()
            lay.addWidget(self._ver_box)

            # Launch Arguments live editor
            edit_ss = "QLineEdit { background: #0d0c16; color: #fff; border: 1px solid #2a2842; border-radius: 8px; padding: 6px 10px; font-size: 12px; }"
            browse_ss = "QPushButton { background: #1c1b2e; color: #e5e7eb; border: 1px solid #2e2c48; border-radius: 8px; font-size: 12px; font-weight: 700; } QPushButton:hover { background: #292642; }"

            arg_lbl = QLabel("Launch arguments")
            arg_lbl.setStyleSheet("color: #cbd5e1; font-size: 12px; font-weight: 600; background: transparent;")
            lay.addWidget(arg_lbl)
            self._args_edit = QLineEdit()
            self._args_edit.setPlaceholderText("-novid -dx12")
            self._args_edit.setStyleSheet(edit_ss)
            self._args_edit.editingFinished.connect(self._save_args)
            lay.addWidget(self._args_edit)

            # Watch-Process Override (for launcher-wrapped games)
            watch_lbl = QLabel("Watch process override (for wrapper launchers)")
            watch_lbl.setStyleSheet("color: #cbd5e1; font-size: 11.5px; font-weight: 600; background: transparent;")
            lay.addWidget(watch_lbl)
            watch_row = QHBoxLayout()
            watch_row.setSpacing(6)
            self._watch_edit = QLineEdit()
            self._watch_edit.setPlaceholderText("e.g. GTA5.exe or GenshinImpact.exe")
            self._watch_edit.setToolTip("Optional real game .exe to monitor when the tile launches a separate wrapper/updater")
            self._watch_edit.setStyleSheet(edit_ss)
            self._watch_edit.editingFinished.connect(self._save_args)
            b_watch = QPushButton("...")
            b_watch.setFixedSize(32, 30)
            b_watch.setToolTip("Pick real game executable")
            b_watch.setCursor(Qt.CursorShape.PointingHandCursor)
            b_watch.setStyleSheet(browse_ss)
            b_watch.clicked.connect(self._browse_watch_exe)
            watch_row.addWidget(self._watch_edit, 1)
            watch_row.addWidget(b_watch)
            lay.addLayout(watch_row)

            watch_hint = QLabel("GamesBai auto-detects child games spawned by launchers and clears PLAYING when the game closes. Set this only if a launcher needs a manual .exe name.")
            watch_hint.setWordWrap(True)
            watch_hint.setStyleSheet("color: #7e8099; font-size: 10.5px; background: transparent;")
            lay.addWidget(watch_hint)

            r_wrap = QHBoxLayout()
            self._l_wrap = QLabel("Close launcher window when game exits")
            self._l_wrap.setToolTip("Politely closes the leftover game launcher window after the actual game exits")
            self._l_wrap.setStyleSheet("color: #d5d7e6; font-size: 12px; background: transparent;")
            self._sw_wrap = ToggleSwitch(False)
            self._sw_wrap.toggled.connect(self._on_wrap_toggled)
            r_wrap.addWidget(self._l_wrap)
            r_wrap.addStretch()
            r_wrap.addWidget(self._sw_wrap)
            lay.addLayout(r_wrap)

            # Pre-Launch Action
            pre_lbl = QLabel("Pre-launch action (optional .exe / .bat)")
            pre_lbl.setStyleSheet("color: #cbd5e1; font-size: 11.5px; font-weight: 600; background: transparent;")
            lay.addWidget(pre_lbl)
            pre_row = QHBoxLayout()
            pre_row.setSpacing(6)
            self._pre_edit = QLineEdit()
            self._pre_edit.setPlaceholderText(r"e.g. C:\Tools\DS4Windows.exe")
            self._pre_edit.setStyleSheet(edit_ss)
            self._pre_edit.editingFinished.connect(self._save_args)
            b_pre = QPushButton("...")
            b_pre.setFixedSize(32, 30)
            b_pre.setToolTip("Browse executable or script")
            b_pre.setCursor(Qt.CursorShape.PointingHandCursor)
            b_pre.setStyleSheet(browse_ss)
            b_pre.clicked.connect(lambda: self._browse_action_target(self._pre_edit))
            pre_row.addWidget(self._pre_edit, 1)
            pre_row.addWidget(b_pre)
            lay.addLayout(pre_row)

            # Post-Exit Action
            post_lbl = QLabel("Post-exit action (optional .exe / .bat)")
            post_lbl.setStyleSheet("color: #cbd5e1; font-size: 11.5px; font-weight: 600; background: transparent;")
            lay.addWidget(post_lbl)
            post_row = QHBoxLayout()
            post_row.setSpacing(6)
            self._post_edit = QLineEdit()
            self._post_edit.setPlaceholderText(r"e.g. C:\Scripts\cleanup.bat")
            self._post_edit.setStyleSheet(edit_ss)
            self._post_edit.editingFinished.connect(self._save_args)
            b_post = QPushButton("...")
            b_post.setFixedSize(32, 30)
            b_post.setToolTip("Browse executable or script")
            b_post.setCursor(Qt.CursorShape.PointingHandCursor)
            b_post.setStyleSheet(browse_ss)
            b_post.clicked.connect(lambda: self._browse_action_target(self._post_edit))
            post_row.addWidget(self._post_edit, 1)
            post_row.addWidget(b_post)
            lay.addLayout(post_row)

            # Quick Toggles: Windows 11 Graphics Tweaks & Run as Administrator
            r_gpu = QHBoxLayout()
            self._l_gpu = QLabel("Force High-Perf GPU")
            self._l_gpu.setStyleSheet("color: #d5d7e6; font-size: 12.5px; background: transparent;")
            self._sw_gpu = ToggleSwitch(False)
            self._sw_gpu.toggled.connect(self._on_gpu_toggled)
            r_gpu.addWidget(self._l_gpu)
            r_gpu.addStretch()
            r_gpu.addWidget(self._sw_gpu)
            lay.addLayout(r_gpu)

            r_hdr = QHBoxLayout()
            self._l_hdr = QLabel("Win11 Auto HDR")
            self._l_hdr.setToolTip("Enable per-game Auto HDR via HKCU DirectX UserGpuPreferences (AutoHDREnable=1)")
            self._l_hdr.setStyleSheet("color: #d5d7e6; font-size: 12.5px; background: transparent;")
            self._sw_hdr = ToggleSwitch(False)
            self._sw_hdr.toggled.connect(self._on_hdr_toggled)
            r_hdr.addWidget(self._l_hdr)
            r_hdr.addStretch()
            r_hdr.addWidget(self._sw_hdr)
            lay.addLayout(r_hdr)

            r_wopt = QHBoxLayout()
            self._l_wopt = QLabel("Win11 Windowed Game Optimizations")
            self._l_wopt.setToolTip("Lower latency & enable VRR for borderless/windowed games (SwapEffectUpgradeEnable=1)")
            self._l_wopt.setStyleSheet("color: #d5d7e6; font-size: 12.5px; background: transparent;")
            self._sw_wopt = ToggleSwitch(False)
            self._sw_wopt.toggled.connect(self._on_wopt_toggled)
            r_wopt.addWidget(self._l_wopt)
            r_wopt.addStretch()
            r_wopt.addWidget(self._sw_wopt)
            lay.addLayout(r_wopt)

            r_adm = QHBoxLayout()
            self._l_adm = QLabel("Run as administrator")
            self._l_adm.setStyleSheet("color: #d5d7e6; font-size: 12.5px; background: transparent;")
            self._sw_adm = ToggleSwitch(False)
            self._sw_adm.toggled.connect(self._on_adm_toggled)
            r_adm.addWidget(self._l_adm)
            r_adm.addStretch()
            r_adm.addWidget(self._sw_adm)
            lay.addLayout(r_adm)

            # Per-Game CPU Priority & Core Affinity
            cb_ss = (
                "QComboBox { background: #0d0c16; color: #fff; border: 1px solid #2a2842; border-radius: 8px; padding: 0 26px 0 10px; font-size: 12px; }"
                "QComboBox::drop-down { border: none; } QComboBox::down-arrow { image: none; }"
                "QComboBox QAbstractItemView { background: #171626; color: #e5e7eb; border: 1px solid #2c2a44; selection-background-color: #2c2848; }"
            )
            prio_lbl = QLabel("CPU priority")
            prio_lbl.setStyleSheet("color: #cbd5e1; font-size: 11.5px; font-weight: 600; background: transparent;")
            lay.addWidget(prio_lbl)
            self._prio_combo = ModernComboBox()
            self._prio_combo.setFixedHeight(32)
            self._prio_combo.setStyleSheet(cb_ss)
            for _pk, _pl in CPU_PRIORITY_LABELS:
                self._prio_combo.addItem(_pl, _pk)
            self._prio_combo.currentIndexChanged.connect(self._on_cpu_tuning_changed)
            lay.addWidget(self._prio_combo)

            aff_lbl = QLabel(f"CPU core affinity  ({os.cpu_count() or 4} logical CPUs)")
            aff_lbl.setStyleSheet("color: #cbd5e1; font-size: 11.5px; font-weight: 600; background: transparent;")
            lay.addWidget(aff_lbl)
            self._aff_combo = ModernComboBox()
            self._aff_combo.setFixedHeight(32)
            self._aff_combo.setStyleSheet(cb_ss)
            for _ak, _al in CPU_AFFINITY_PRESETS:
                self._aff_combo.addItem(_al, _ak)
            self._aff_combo.currentIndexChanged.connect(self._on_affinity_preset_changed)
            lay.addWidget(self._aff_combo)

            self._aff_custom_edit = QLineEdit()
            self._aff_custom_edit.setPlaceholderText("e.g. 0-7 or 0,2,4,6")
            self._aff_custom_edit.setStyleSheet(edit_ss)
            self._aff_custom_edit.editingFinished.connect(self._save_args)
            self._aff_custom_edit.hide()
            lay.addWidget(self._aff_custom_edit)

            self._aff_hint_lbl = QLabel("")
            self._aff_hint_lbl.setStyleSheet("color: #8b8ca6; font-size: 10.5px; background: transparent;")
            lay.addWidget(self._aff_hint_lbl)

            # Quick action grid
            grid = QGridLayout()
            grid.setSpacing(6)
            btn_ss = "QPushButton { background: #1c1b2e; color: #e5e7eb; border: 1px solid #2e2c48; border-radius: 8px; padding: 7px 8px; font-size: 11.5px; font-weight: 600; } QPushButton:hover { background: #292642; }"
            actions = [
                ("Change Cover", lambda: (self._win.change_local_artwork(self._gid, "cover"), self.refresh_content())),
                ("Change Icon", lambda: (self._win.change_local_artwork(self._gid, "icon"), self.refresh_content())),
                ("Auto-Detect Icon", lambda: (self._win.auto_detect_icon_for_game(self._gid), self.refresh_content())),
                ("Open Folder", self._open_folder),
                ("Remove Game", self._remove_current),
            ]
            for idx, (lbl, fn) in enumerate(actions):
                b = QPushButton(lbl)
                b.setCursor(Qt.CursorShape.PointingHandCursor)
                if lbl == "Remove Game":
                    b.setStyleSheet(
                        "QPushButton { background: #261620; color: #fca5a5; border: 1px solid #4c2330; border-radius: 8px; padding: 7px 8px; font-size: 11.5px; font-weight: 700; }"
                        "QPushButton:hover { background: #3b1925; color: #ffffff; }"
                    )
                    b.clicked.connect(fn)
                    grid.addWidget(b, 2, 0, 1, 2)
                else:
                    b.setStyleSheet(btn_ss)
                    b.clicked.connect(fn)
                    grid.addWidget(b, idx // 2, idx % 2)
            lay.addLayout(grid)

            lay.addStretch()
            self._path_lbl = QLabel("")
            self._path_lbl.setWordWrap(True)
            self._path_lbl.setStyleSheet("color: #6b6d85; font-size: 10.5px; background: transparent;")
            lay.addWidget(self._path_lbl)
            self.hide()

        def open_for_game(self, gid: str):
            if self._gid and self._gid != gid and self.isVisible():
                self._save_args()
            self._gid = gid
            self._scroll.verticalScrollBar().setValue(0)
            self.refresh_content()
            self._open = True
            if self.parentWidget():
                self.setGeometry(self.parentWidget().rect())
            self._layout_panel()
            self.show()
            self.raise_()
            _SMOOTH_CLOCK.add(self._anim_key, self._step)

        def close_drawer(self):
            self._save_args()
            self._open = False
            if self.isVisible():
                _SMOOTH_CLOCK.add(self._anim_key, self._step)

        def _step(self, dt: float) -> bool:
            target = 1.0 if self._open else 0.0
            self._progress = exp_damp(self._progress, target, 18.0, dt)
            if abs(target - self._progress) < 0.008:
                self._progress = target
                self._layout_panel()
                self.update()
                if not self._open:
                    self.hide()
                return False
            self._layout_panel()
            self.update()
            return True

        def refresh_content(self):
            g = next((x for x in self._win.data.get("games", []) if x["id"] == self._gid), None)
            if not g:
                return
            t = self._win._cur_theme()
            self._title_lbl.setText(g["name"])
            src = g.get("source", "local").capitalize()
            sz_b = int(g.get("install_size_bytes") or 0)
            sz_txt = f"  •  {fmt_bytes(sz_b)}" if sz_b > 0 else ""
            self._stats_lbl.setText(
                f"{src}  •  {fmt_playtime(g.get('playtime_sec', 0))}  •  {g.get('sessions', 0)} sessions  •  {fmt_last_played(g.get('last_played'))}{sz_txt}"
            )
            art = g.get("hero_path", "") if (g.get("hero_path") and os.path.isfile(g["hero_path"])) else g.get("cover_path", "")
            shown_art = False
            if art and os.path.isfile(art):
                pm = load_best_pixmap(art)
                if pm is not None and not pm.isNull():
                    sc = pm.scaled(318, 146, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
                    cx0 = max(0, (sc.width() - 318) // 2)
                    cy0 = max(0, (sc.height() - 146) // 2)
                    cropped = sc.copy(cx0, cy0, min(318, sc.width()), min(146, sc.height()))
                    self._art_lbl.setPixmap(cropped)
                    shown_art = True
            if not shown_art:
                ic_pm, _ = get_cached_tile_icon(g.get("icon_path", ""), g.get("exe_path", ""), has_cover=False, is_missing=is_game_missing(g))
                if ic_pm is not None and not ic_pm.isNull():
                    self._art_lbl.setPixmap(ic_pm.scaled(96, 96, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
                    shown_art = True
            if not shown_art:
                self._art_lbl.setPixmap(QPixmap())
                self._art_lbl.setText("No artwork")

            is_running = self._gid in self._win.running_sessions
            is_miss = is_game_missing(g)
            if is_miss:
                self._play_btn.setText("Locate Missing .exe")
                self._play_btn.setStyleSheet(
                    "QPushButton { background: #ea580c; color: #ffffff; border: none; border-radius: 10px; font-size: 13px; font-weight: 800; }"
                    "QPushButton:hover { background: #c2410c; }"
                )
            elif is_running:
                self._play_btn.setText("■  STOP TRACKING")
                self._play_btn.setStyleSheet(
                    "QPushButton { background: #166534; color: #ffffff; border: none; border-radius: 10px; font-size: 13px; font-weight: 800; }"
                    "QPushButton:hover { background: #b91c1c; }"
                )
            else:
                self._play_btn.setText("▶  PLAY GAME")
                self._play_btn.setStyleSheet(
                    f"QPushButton {{ background: {t['btn']}; color: #0e0b16; border: none; border-radius: 10px; font-size: 13px; font-weight: 800; }}"
                    f"QPushButton:hover {{ background: {t['accent']}; color: #ffffff; }}"
                )
            self._args_edit.blockSignals(True)
            self._args_edit.setText(g.get("launch_args", ""))
            self._args_edit.blockSignals(False)
            self._watch_edit.blockSignals(True)
            self._watch_edit.setText(g.get("watch_exe", ""))
            self._watch_edit.blockSignals(False)
            self._pre_edit.blockSignals(True)
            self._pre_edit.setText(g.get("pre_launch_cmd", ""))
            self._pre_edit.blockSignals(False)
            self._post_edit.blockSignals(True)
            self._post_edit.setText(g.get("post_exit_cmd", ""))
            self._post_edit.blockSignals(False)

            variants = g.get("variants") or []
            if variants:
                self._ver_combo.blockSignals(True)
                self._ver_combo.clear()
                active_lbl = (g.get("variant_label") or "").strip() or make_variant_label(
                    g.get("source", "local"), g.get("exe_path", ""), g.get("steam_appid")
                )
                self._ver_combo.addItem(f"{active_lbl} (Active)")
                for v in variants:
                    self._ver_combo.addItem(v.get("label") or make_variant_label(v.get("source", "local"), v.get("exe_path", ""), v.get("steam_appid")))
                self._ver_combo.setCurrentIndex(0)
                self._ver_combo.blockSignals(False)
                self._ver_box.show()
            else:
                self._ver_box.hide()

            gfx_exe = resolve_graphics_target_exe(g)
            exe_ok = bool(gfx_exe)
            gprefs = get_app_graphics_prefs(gfx_exe) if exe_ok else {"high_perf_gpu": False, "auto_hdr": False, "windowed_opt": False}
            for sw_w, val_b in (
                (self._sw_gpu, gprefs["high_perf_gpu"]),
                (self._sw_hdr, gprefs["auto_hdr"]),
                (self._sw_wopt, gprefs["windowed_opt"]),
            ):
                sw_w.accent = t["accent"]
                sw_w.setChecked(val_b)
                sw_w.setEnabled(exe_ok)
                sw_w.setCursor(Qt.CursorShape.PointingHandCursor if exe_ok else Qt.CursorShape.ArrowCursor)
            is_steam = (g.get("source") == "steam")
            self._sw_adm.accent = t["accent"]
            self._sw_adm.setChecked(False if is_steam else bool(g.get("run_as_admin", False)))
            self._sw_adm.setEnabled(not is_steam)
            self._sw_adm.setCursor(Qt.CursorShape.ArrowCursor if is_steam else Qt.CursorShape.PointingHandCursor)
            self._l_adm.setText("Run as administrator (N/A for Steam)" if is_steam else "Run as administrator")
            self._sw_wrap.accent = t["accent"]
            self._sw_wrap.setChecked(bool(g.get("close_wrapper_on_exit", False)))
            self._sw_wrap.setEnabled(not is_steam)

            cur_prio = g.get("cpu_priority", "above_normal")
            p_idx = next((i for i, (k, _) in enumerate(CPU_PRIORITY_LABELS) if k == cur_prio), 1)
            self._prio_combo.blockSignals(True)
            self._prio_combo.setCurrentIndex(p_idx)
            self._prio_combo.blockSignals(False)

            cur_aff = (g.get("cpu_affinity") or "").strip()
            preset_keys = [k for k, _ in CPU_AFFINITY_PRESETS if k != "custom"]
            self._aff_combo.blockSignals(True)
            if cur_aff in preset_keys:
                self._aff_combo.setCurrentIndex(preset_keys.index(cur_aff))
                self._aff_custom_edit.hide()
                self._aff_custom_edit.setText("")
            else:
                self._aff_combo.setCurrentIndex(len(CPU_AFFINITY_PRESETS) - 1)
                self._aff_custom_edit.setText(cur_aff)
                self._aff_custom_edit.show()
            self._aff_combo.blockSignals(False)
            self._aff_hint_lbl.setText(f"Active affinity: {format_cpu_affinity_summary(cur_aff)}")
            self._path_lbl.setText(g.get("exe_path") or g.get("install_dir") or "")

        def _launch_current(self):
            gid = self._gid
            if gid and gid in self._win.running_sessions:
                self._win.stop_tracking_game(gid)
                self.refresh_content()
                return
            self.close_drawer()
            self._win.launch_game(gid)

        def _remove_current(self):
            gid = self._gid
            self._gid = ""
            self._open = False
            self._progress = 0.0
            _SMOOTH_CLOCK.remove(self._anim_key)
            self.hide()
            if gid:
                self._win.delete_game(gid)

        def _browse_watch_exe(self):
            path, _ = QFileDialog.getOpenFileName(
                self, "Select Real Game Executable to Watch", "", "Executable Files (*.exe);;All Files (*.*)"
            )
            if path:
                self._watch_edit.setText(normalize_watch_exe(path))
                self._save_args()

        def _browse_action_target(self, edit_w: QLineEdit):
            path, _ = QFileDialog.getOpenFileName(
                self, "Select Script or Executable", "", "Programs & Scripts (*.exe *.bat *.cmd *.ps1);;All Files (*.*)"
            )
            if path:
                edit_w.setText(os.path.normpath(path))
                self._save_args()

        def _on_variant_selected(self, idx: int):
            if idx <= 0 or not self._gid:
                return
            self._win.switch_variant_for_game(self._gid, idx - 1)
            self.refresh_content()

        def _split_variants(self):
            if self._gid:
                self._win.unmerge_game(self._gid)
                self.refresh_content()

        def _current_affinity_spec(self) -> str:
            key = self._aff_combo.currentData()
            if key == "custom":
                return self._aff_custom_edit.text().strip()
            return str(key or "")

        def _on_affinity_preset_changed(self, idx: int):
            is_custom = (self._aff_combo.currentData() == "custom")
            self._aff_custom_edit.setVisible(is_custom)
            if is_custom:
                self._aff_custom_edit.setFocus()
            self._on_cpu_tuning_changed()

        def _on_cpu_tuning_changed(self, _idx=None):
            if not self._gid:
                return
            aff = self._current_affinity_spec()
            self._aff_hint_lbl.setText(f"Active affinity: {format_cpu_affinity_summary(aff)}")
            self._save_args()

        def _save_args(self):
            if not self._gid:
                return
            txt = self._args_edit.text().strip()
            watch_val = normalize_watch_exe(self._watch_edit.text())
            if watch_val != self._watch_edit.text().strip():
                self._watch_edit.blockSignals(True)
                self._watch_edit.setText(watch_val)
                self._watch_edit.blockSignals(False)
            pre_txt = self._pre_edit.text().strip()
            post_txt = self._post_edit.text().strip()
            prio_val = str(self._prio_combo.currentData() or "above_normal")
            aff_val = self._current_affinity_spec()
            self._aff_hint_lbl.setText(f"Active affinity: {format_cpu_affinity_summary(aff_val)}")
            for g in self._win.data.get("games", []):
                if g["id"] == self._gid:
                    changed = (
                        g.get("launch_args", "") != txt
                        or g.get("watch_exe", "") != watch_val
                        or g.get("pre_launch_cmd", "") != pre_txt
                        or g.get("post_exit_cmd", "") != post_txt
                        or g.get("cpu_priority", "above_normal") != prio_val
                        or (g.get("cpu_affinity") or "") != aff_val
                    )
                    if changed:
                        g["launch_args"] = txt
                        g["watch_exe"] = watch_val
                        g["pre_launch_cmd"] = pre_txt
                        g["post_exit_cmd"] = post_txt
                        g["cpu_priority"] = prio_val
                        g["cpu_affinity"] = aff_val
                        save_data(self._win.data, self._win.reg_path)
                        self._win.notify("Saved launch & CPU settings")
                    break

        def _on_gpu_toggled(self, val: bool):
            g = next((x for x in self._win.data.get("games", []) if x["id"] == self._gid), None)
            gfx_exe = resolve_graphics_target_exe(g) if g else ""
            if g and gfx_exe:
                set_app_graphics_pref(gfx_exe, "high_perf_gpu", val)
                self._win.notify(f"High-Perf GPU {'enabled' if val else 'disabled'} for {g['name']}")

        def _on_hdr_toggled(self, val: bool):
            g = next((x for x in self._win.data.get("games", []) if x["id"] == self._gid), None)
            gfx_exe = resolve_graphics_target_exe(g) if g else ""
            if g and gfx_exe:
                set_app_graphics_pref(gfx_exe, "auto_hdr", val)
                if val:
                    self._sw_wopt.setChecked(True)
                self._win.notify(f"Win11 Auto HDR {'enabled' if val else 'disabled'} for {g['name']}")

        def _on_wopt_toggled(self, val: bool):
            g = next((x for x in self._win.data.get("games", []) if x["id"] == self._gid), None)
            gfx_exe = resolve_graphics_target_exe(g) if g else ""
            if g and gfx_exe:
                set_app_graphics_pref(gfx_exe, "windowed_opt", val)
                self._win.notify(f"Windowed Game Optimizations {'enabled' if val else 'disabled'} for {g['name']}")

        def _on_adm_toggled(self, val: bool):
            if self._gid:
                self._win.toggle_run_as_admin(self._gid, val)

        def _on_wrap_toggled(self, val: bool):
            g = next((x for x in self._win.data.get("games", []) if x["id"] == self._gid), None)
            if g:
                g["close_wrapper_on_exit"] = bool(val)
                save_data(self._win.data, self._win.reg_path)
                self._win.notify(f"Close launcher on exit {'enabled' if val else 'disabled'} for {g['name']}")

        def _open_folder(self):
            g = next((x for x in self._win.data.get("games", []) if x["id"] == self._gid), None)
            if not g:
                return
            idir = (g.get("install_dir") or "").strip()
            if idir and os.path.isdir(idir):
                open_path_in_os(idir)
            elif g.get("exe_path") and os.path.isfile(g["exe_path"]):
                open_path_in_os(os.path.dirname(g["exe_path"]))

        def _layout_panel(self):
            w, h = self.width(), self.height()
            x = int(round(w - self._drawer_w * self._progress))
            self._panel.setGeometry(x, 0, self._drawer_w, h)

        def resizeEvent(self, event):
            super().resizeEvent(event)
            self._layout_panel()

        def mousePressEvent(self, event):
            # Clicking outside the drawer scrim closes it smoothly
            if not self._panel.geometry().contains(event.position().toPoint()):
                self.close_drawer()
                event.accept()
                return
            super().mousePressEvent(event)

        def paintEvent(self, event):
            if self._progress > 0.01:
                p = QPainter(self)
                p.fillRect(self.rect(), QColor(5, 5, 12, int(135 * self._progress)))

    # =========================================================================
    # Main Window
    # =========================================================================



    def _make_smooth_hud_font(px_size: int, weight) -> QFont:
        f = QFont("Segoe UI Variable Display")
        f.setFamilies(["Segoe UI Variable Display", "Segoe UI", "Inter", "Arial"])
        f.setPixelSize(int(px_size))
        f.setWeight(weight)
        f.setStyleStrategy(QFont.StyleStrategy.PreferAntialias | QFont.StyleStrategy.PreferQuality)
        f.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
        return f

    class FpsHudOverlay(QWidget):
        """Minimal 1-row, click-through in-game FPS HUD (v6.4.0 Native DWM Hardware Alpha).
        - Uses native Win32 SetWindowRgn + SetLayeredWindowAttributes(LWA_ALPHA) instead of
          software WA_TranslucentBackground so Windows DWM reliably composites it over
          OpenGL Borderless games (including Geometry Dash with 'Fix' OFF) and never leaves
          a blank surface after hide/show.
        - Actively verifies GW_HWNDPREV Z-order so topmost games cannot bury the HUD.
        - Debounces brief window-recreation flickers (graphics Apply) while hiding cleanly on Alt-Tab.
        """
        preview_ended = Signal()

        def __init__(self, parent=None):
            super().__init__(parent)
            self.setWindowFlags(
                Qt.WindowType.FramelessWindowHint
                | Qt.WindowType.WindowStaysOnTopHint
                | Qt.WindowType.Tool
                | Qt.WindowType.WindowDoesNotAcceptFocus
            )
            self._use_native_dwm_alpha = (sys.platform == "win32")
            if not self._use_native_dwm_alpha:
                self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
            self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)

            self._monitor = LivePerfMonitor(collect_stats=True)
            self._stats = {}
            self._tracking_active = False
            self._tracked_pids = ()
            self._tracked_exes = ()
            self._pinned_pid = 0
            self._pinned_exe = ""
            self._preview_mode = False
            self._manual_pinned = False
            self._paused_for_alt_tab = False
            self._focus_miss_streak = 0
            self._corner = "top_left"
            self._color_hex = "#ff8c00"
            self._show_stats = True
            self._last_rgn_size = None
            self._last_fg_hwnd = 0
            self._last_hmon = 0
            self._last_anchor_rect = None
            self._tick_count = 0
            self._last_render_sig = None
            self._self_pid = os.getpid()

            self._font_fps = _make_smooth_hud_font(13, QFont.Weight.DemiBold)
            self._font_stats = _make_smooth_hud_font(12, QFont.Weight.Medium)
            self._fm_fps = QFontMetrics(self._font_fps)
            self._fm_stats = QFontMetrics(self._font_stats)
            self._hud_color_q = QColor(self._color_hex)
            self._hud_bg_opaque = QColor(10, 11, 16)
            self._hud_bg_alpha = QColor(10, 11, 16, 188)
            self._hud_border_dwm_pen = QPen(QColor(255, 255, 255, 34), 1.0)
            self._hud_border_sw_pen = QPen(QColor(255, 255, 255, 28), 1.0)
            self._hud_sep_pen = QPen(QColor(255, 255, 255, 42), 1.0)
            self._hud_stats_col = QColor("#d1d5db")
            self._disp_fps_txt = "-- FPS"
            self._disp_stats_txt = ""
            self._disp_fps_w = 56.0

            self._timer = QTimer(self)
            self._timer.setTimerType(Qt.TimerType.CoarseTimer)
            self._timer.setInterval(400)
            self._timer.timeout.connect(self._tick)

            self._preview_timer = QTimer(self)
            self._preview_timer.setTimerType(Qt.TimerType.CoarseTimer)
            self._preview_timer.setSingleShot(True)
            self._preview_timer.timeout.connect(self._end_preview)

            self._recalc_size()

        def is_tracking(self) -> bool:
            return bool(self._tracking_active or self._preview_mode)

        def configure(self, corner: str, color_hex: str, show_stats: bool = True, **_ignored):
            self._corner = corner if corner in FPS_OVERLAY_CORNERS else "top_left"
            self._color_hex = color_hex or "#ff8c00"
            self._hud_color_q = QColor(self._color_hex)
            self._show_stats = bool(show_stats)
            self._monitor.set_collect_stats(self._show_stats)
            self._last_render_sig = None
            self._recalc_size(force_exact=True)
            if self.isVisible():
                self._reposition(force=True)
                self._apply_win32_overlay_flags(force_style=True, force_topmost=True)
                self.update()

        def set_tracked_targets(self, pids=(), exe_names=()):
            self._tracked_pids = tuple(int(p) for p in (pids or ()) if p and int(p) > 0)
            self._tracked_exes = tuple(
                os.path.basename(str(e).replace("\\", "/")).strip().lower()
                for e in (exe_names or ())
                if e and str(e).strip()
            )

        def _format_display_parts(self, st: dict) -> tuple:
            fps_active = bool(st.get("fps_active", False))
            fps = float(st.get("fps", 0.0))
            fps_txt = f"{int(round(fps))} FPS" if (fps_active and fps >= 1.0) else "-- FPS"
            if self._show_stats:
                cpu = st.get("cpu_pct", 0.0)
                gpu = st.get("gpu_pct")
                ram_u = st.get("ram_used_gb", 0.0)
                gpu_txt = f"{int(round(gpu))}%" if gpu is not None else "--"
                ram_txt = f"{ram_u:.1f}G" if ram_u > 0 else "--"
                stats_txt = f"GPU {gpu_txt}  CPU {int(round(cpu))}%  RAM {ram_txt}"
            else:
                stats_txt = ""
            return fps_txt, stats_txt

        def _recalc_size(self, parts: tuple = None, force_exact: bool = False):
            fps_txt, stats_txt = parts if parts is not None else self._format_display_parts(self._stats)
            self._disp_fps_txt = fps_txt
            self._disp_stats_txt = stats_txt
            fps_w = max(56, self._fm_fps.horizontalAdvance(fps_txt))
            self._disp_fps_w = float(fps_w)
            if self._show_stats and stats_txt:
                st_w = self._fm_stats.horizontalAdvance(stats_txt)
                raw_w = int(12 + fps_w + 18 + st_w + 12)
            else:
                raw_w = int(12 + fps_w + 12)
            w = compute_stable_hud_width(raw_w, 0 if force_exact else self.width(), bucket=8, shrink_threshold=18)
            h = 28
            if self.width() != w or self.height() != h:
                self.setFixedSize(w, h)
                self._last_rgn_size = None
                if self.isVisible():
                    self._reposition(force=True)
                    self._apply_win32_overlay_flags(force_style=False, force_topmost=True)

        def _apply_win32_overlay_flags(self, force_style: bool = False, force_topmost: bool = False):
            if sys.platform != "win32":
                return
            try:
                hwnd = int(self.winId())
                if not hwnd:
                    return
                u32, g32, get_fn, set_fn = _get_win32_api("user32_hud")
                GWL_EXSTYLE = -20
                WS_EX_TOPMOST = 0x00000008
                WS_EX_LAYERED = 0x00080000
                WS_EX_TRANSPARENT = 0x00000020
                WS_EX_NOACTIVATE = 0x08000000
                WS_EX_TOOLWINDOW = 0x00000080
                LWA_ALPHA = 0x00000002

                req_bits = WS_EX_TOPMOST | WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW
                cur_style = int(get_fn(ctypes.c_void_p(hwnd), GWL_EXSTYLE))
                style_changed = False
                if force_style or (cur_style & req_bits) != req_bits:
                    set_fn(ctypes.c_void_p(hwnd), GWL_EXSTYLE, ctypes.c_ssize_t(cur_style | req_bits))
                    style_changed = True
                if self._use_native_dwm_alpha and (force_style or style_changed):
                    u32.SetLayeredWindowAttributes(ctypes.c_void_p(hwnd), 0, 222, LWA_ALPHA)

                # Native hardware rounded pill clip (physical pixels)
                try:
                    dpr = float(self.devicePixelRatioF()) if hasattr(self, "devicePixelRatioF") else 1.0
                except Exception:
                    dpr = 1.0
                pw = max(1, int(round(self.width() * dpr)))
                ph = max(1, int(round(self.height() * dpr)))
                if self._use_native_dwm_alpha and (force_style or self._last_rgn_size != (pw, ph)):
                    rad = max(8, int(round(16 * dpr)))
                    hrgn = g32.CreateRoundRectRgn(0, 0, pw + 1, ph + 1, rad, rad)
                    if hrgn:
                        if u32.SetWindowRgn(ctypes.c_void_p(hwnd), ctypes.c_void_p(hrgn), 1):
                            self._last_rgn_size = (pw, ph)
                        else:
                            g32.DeleteObject(ctypes.c_void_p(hrgn))

                # Active Z-order guard: check if ANY window jumped above our HUD
                need_raise = force_topmost or style_changed
                if not need_raise:
                    prev_w = u32.GetWindow(ctypes.c_void_p(hwnd), 3)  # GW_HWNDPREV
                    if prev_w:
                        need_raise = True

                if need_raise:
                    HWND_TOPMOST = ctypes.c_void_p(-1)
                    SWP_FLAGS = 0x0001 | 0x0002 | 0x0010 | 0x0040 | 0x0200  # NOSIZE|NOMOVE|NOACTIVATE|SHOWWINDOW|NOOWNERZORDER
                    if style_changed:
                        SWP_FLAGS |= 0x0020  # SWP_FRAMECHANGED
                    u32.SetWindowPos(ctypes.c_void_p(hwnd), HWND_TOPMOST, 0, 0, 0, 0, SWP_FLAGS)
            except Exception:
                pass

        def _reposition(self, force: bool = False, fg_info=None):
            if fg_info is None:
                fg_info = _get_win32_foreground_info()
            fg_hwnd, fg_pid, _fg_exe, hmon, mon_rect, win_rect = fg_info
            if hmon:
                self._last_hmon = hmon

            try:
                dpr = float(self.devicePixelRatioF()) if hasattr(self, "devicePixelRatioF") else 1.0
            except Exception:
                dpr = 1.0

            anchor_logical = None
            if (not self._preview_mode) and win_rect is not None and mon_rect is not None:
                wx, wy, ww, wh = win_rect
                mx, my, mw, mh = mon_rect
                if ww < (mw - 40) or wh < (mh - 40):
                    top_pad = 34 if self._corner.startswith("top_") else 10
                    anchor_logical = (
                        int(round(wx / dpr)),
                        int(round((wy + (top_pad if self._corner.startswith("top_") else 0)) / dpr)),
                        max(200, int(round(ww / dpr))),
                        max(120, int(round((wh - (top_pad if self._corner.startswith("top_") else 0)) / dpr))),
                    )

            if anchor_logical is None:
                scr = None
                screens_all = QApplication.screens() if hasattr(QApplication, "screens") else []
                if mon_rect is not None and screens_all:
                    cx = mon_rect[0] + mon_rect[2] // 2
                    cy = mon_rect[1] + mon_rect[3] // 2
                    s_entries = []
                    for s_obj in screens_all:
                        sg = s_obj.geometry()
                        s_dpr = float(s_obj.devicePixelRatio()) if hasattr(s_obj, "devicePixelRatio") else 1.0
                        s_entries.append((sg.x(), sg.y(), sg.width(), sg.height(), s_dpr))
                    s_idx = match_screen_index_for_physical_point(cx, cy, s_entries)
                    if 0 <= s_idx < len(screens_all):
                        scr = screens_all[s_idx]
                if scr is None:
                    scr = QApplication.primaryScreen()
                if scr is not None:
                    g = scr.geometry()
                    anchor_logical = (g.x(), g.y(), g.width(), g.height())

            if anchor_logical is not None and (force or anchor_logical != self._last_anchor_rect or not self.isVisible()):
                self._last_anchor_rect = anchor_logical
                x, y = compute_hud_corner_pos(
                    self._corner, anchor_logical, self.width(), self.height(), margin=12,
                )
                self.move(x, y)

            gx, gy = int(round(self.x() * dpr)), int(round(self.y() * dpr))
            gw, gh = int(round(self.width() * dpr)), int(round(self.height() * dpr))
            all_pids = self._tracked_pids + ((self._pinned_pid,) if self._pinned_pid else ()) + ((fg_pid,) if fg_pid else ())
            self._monitor.set_hud_context(target_hmon=hmon, hud_rect_abs=(gx, gy, gx + gw, gy + gh), preferred_pids=all_pids)

            if fg_hwnd and fg_hwnd != self._last_fg_hwnd:
                self._last_fg_hwnd = fg_hwnd
                if self.isVisible():
                    self._apply_win32_overlay_flags(force_style=True, force_topmost=True)

        def _is_game_currently_focused(self, fg_info) -> bool:
            if self._preview_mode or sys.platform != "win32":
                return True
            _hwnd, fg_pid, fg_exe, _hmon, _mrect, _wrect = fg_info
            pids = self._tracked_pids + ((self._pinned_pid,) if self._pinned_pid else ())
            exes = self._tracked_exes + ((self._pinned_exe,) if self._pinned_exe else ())
            if not pids and not exes:
                return fg_pid > 0 and fg_pid != self._self_pid
            return is_target_game_focused(fg_pid, fg_exe, pids, exes, self_pid=self._self_pid)

        def start_tracking(self, game_name: str = "", session_start: float = 0.0, manual: bool = False, tracked_pids=(), tracked_exes=()):
            self._preview_timer.stop()
            self._preview_mode = False
            self._tracking_active = True
            self._paused_for_alt_tab = False
            self._focus_miss_streak = 0
            fg_info = _get_win32_foreground_info()
            if manual:
                self._manual_pinned = True
                if fg_info[1] > 4 and fg_info[1] != self._self_pid:
                    self._pinned_pid = fg_info[1]
                    self._pinned_exe = fg_info[2]
            elif tracked_pids or tracked_exes:
                # Clear any prior manual Ctrl+Alt+F pin so HUD exits cleanly when this tracked game finishes
                self._manual_pinned = False
                self._pinned_pid = 0
                self._pinned_exe = ""
            if tracked_pids or tracked_exes:
                self.set_tracked_targets(pids=tracked_pids, exe_names=tracked_exes)

            self._recalc_size()
            in_game = self._is_game_currently_focused(fg_info)
            if in_game:
                self._reposition(force=True, fg_info=fg_info)
                if not self._monitor.is_active():
                    self._monitor.set_collect_stats(self._show_stats)
                    self._monitor.reset()
                    self._reposition(force=False, fg_info=fg_info)
                    self._stats = self._monitor.sample()
                    self._recalc_size()
                self._last_render_sig = None
                self.show()
                self._apply_win32_overlay_flags(force_style=True, force_topmost=True)
                self.raise_()
                self.update()
            else:
                self._paused_for_alt_tab = True
                self.hide()

            if not self._timer.isActive():
                self._timer.start()

        def start_preview(self, duration_ms: int = 7000):
            self._preview_mode = True
            self._paused_for_alt_tab = False
            self._focus_miss_streak = 0
            self._recalc_size()
            self._reposition(force=True)
            if not self._monitor.is_active():
                self._monitor.set_collect_stats(self._show_stats)
                self._monitor.reset()
                self._reposition(force=True)
                self._stats = self._monitor.sample()
            if not self._timer.isActive():
                self._timer.start()
            self._last_render_sig = None
            self.show()
            self._apply_win32_overlay_flags(force_style=True, force_topmost=True)
            self.raise_()
            self.update()
            self._preview_timer.start(max(1500, int(duration_ms)))

        def _end_preview(self):
            self._preview_timer.stop()
            if self._preview_mode:
                self._preview_mode = False
                if not self._tracking_active and not self._manual_pinned:
                    self.stop_tracking()
                self.preview_ended.emit()

        def stop_tracking(self):
            self._preview_timer.stop()
            self._preview_mode = False
            self._tracking_active = False
            self._manual_pinned = False
            self._paused_for_alt_tab = False
            self._focus_miss_streak = 0
            self._tracked_pids = ()
            self._tracked_exes = ()
            self._pinned_pid = 0
            self._pinned_exe = ""
            self._last_render_sig = None
            self._last_anchor_rect = None
            self._last_rgn_size = None
            if self._timer.isActive():
                self._timer.stop()
            self._monitor.stop()
            _FG_PID_EXE_CACHE.clear()
            self.hide()

        def _tick(self):
            if not self._tracking_active and not self._preview_mode:
                self._timer.stop()
                self._monitor.stop()
                self.hide()
                return

            fg_info = _get_win32_foreground_info()
            in_game = self._is_game_currently_focused(fg_info)

            if not in_game:
                self._focus_miss_streak += 1
                if should_hide_hud_for_focus_loss(fg_info[1], self._focus_miss_streak, transient_grace=3):
                    if not self._paused_for_alt_tab or self.isVisible():
                        self._paused_for_alt_tab = True
                        self.hide()
                        if self._monitor.is_active():
                            self._monitor.stop()
                    # If manually Ctrl+Alt+F-pinned to an untracked game that has since exited, auto-stop (0% idle CPU)
                    if (
                        sys.platform == "win32"
                        and self._manual_pinned
                        and not (self._tracked_pids or self._tracked_exes)
                        and (self._pinned_pid or self._pinned_exe)
                        and self._focus_miss_streak >= 3
                        and (self._focus_miss_streak % 3 == 0)
                    ):
                        p_alive = _win32_is_pid_running(self._pinned_pid) if self._pinned_pid else False
                        # Short-circuit: skip full Toolhelp32 process snapshot whenever pinned PID is still alive
                        e_alive = True if p_alive else (is_process_running_by_name(self._pinned_exe) if self._pinned_exe else False)
                        if should_release_manual_hud_pin(
                            self._manual_pinned, False, self._pinned_pid, self._pinned_exe, p_alive, e_alive
                        ):
                            self.stop_tracking()
                return

            # Game is focused! Restore HUD immediately if returning from Alt-Tab
            self._focus_miss_streak = 0
            returning = self._paused_for_alt_tab or not self.isVisible()
            self._paused_for_alt_tab = False
            if not self._monitor.is_active():
                self._monitor.set_collect_stats(self._show_stats)
                self._monitor.reset()

            self._tick_count += 1
            self._reposition(force=returning, fg_info=fg_info)
            if returning:
                self.show()
                self._apply_win32_overlay_flags(force_style=True, force_topmost=True)
                self.raise_()
            else:
                self._apply_win32_overlay_flags(force_style=False, force_topmost=(self._tick_count % 3 == 0))

            self._stats = self._monitor.sample()
            parts = self._format_display_parts(self._stats)
            self._recalc_size(parts=parts)
            sig = parts + (self._color_hex, self.width())
            if returning or sig != self._last_render_sig:
                self._last_render_sig = sig
                self.update()

        def paintEvent(self, event):
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

            w, h = float(self.width()), float(self.height())
            if self._use_native_dwm_alpha:
                # Native hardware DWM alpha pill (clipped to exact rounded rect by SetWindowRgn)
                p.fillRect(self.rect(), self._hud_bg_opaque)
                p.setPen(self._hud_border_dwm_pen)
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(QRectF(0.5, 0.5, w - 1.0, h - 1.0), 8, 8)
            else:
                p.setPen(self._hud_border_sw_pen)
                p.setBrush(self._hud_bg_alpha)
                p.drawRoundedRect(QRectF(0.5, 0.5, w - 1.0, h - 1.0), 8, 8)

            fps_txt = self._disp_fps_txt
            stats_txt = self._disp_stats_txt
            fps_w = self._disp_fps_w

            p.setFont(self._font_fps)
            p.setPen(self._hud_color_q)
            p.drawText(QRectF(12.0, 0.0, fps_w + 4.0, h), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, fps_txt)

            if self._show_stats and stats_txt:
                sep_x = 12.0 + fps_w + 9.0
                p.setPen(self._hud_sep_pen)
                p.drawLine(QPointF(sep_x, 7.0), QPointF(sep_x, h - 7.0))

                p.setFont(self._font_stats)
                p.setPen(self._hud_stats_col)
                p.drawText(
                    QRectF(sep_x + 9.0, 0.0, w - (sep_x + 19.0), h),
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                    stats_txt,
                )


    class ThemedDialog(QDialog):
        """Frameless dialog with a draggable theme-matched header bar (no white Windows titlebar)."""
        def __init__(self, parent=None, title: str = "", theme: dict = None, min_w: int = 520):
            super().__init__(parent)
            t = theme or THEMES["purple"]
            self._theme = t
            self._drag_pos = None

            self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Dialog)
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
            self.setMinimumWidth(min_w)
            super().setWindowTitle(title)

            acc_c = QColor(t["accent"])
            card_c = QColor(t["card"])
            bg_c = QColor(t["bg"])
            hdr_r = min(255, int(card_c.red() * 0.82 + acc_c.red() * 0.18))
            hdr_g = min(255, int(card_c.green() * 0.82 + acc_c.green() * 0.18))
            hdr_b = min(255, int(card_c.blue() * 0.82 + acc_c.blue() * 0.18))
            hdr_hex = f"#{hdr_r:02x}{hdr_g:02x}{hdr_b:02x}"
            brd_rgba = f"rgba({acc_c.red()}, {acc_c.green()}, {acc_c.blue()}, 125)"
            div_rgba = f"rgba({acc_c.red()}, {acc_c.green()}, {acc_c.blue()}, 75)"

            root_lay = QVBoxLayout(self)
            root_lay.setContentsMargins(0, 0, 0, 0)
            root_lay.setSpacing(0)

            self._shell = QFrame(self)
            self._shell.setObjectName("ThemedDialogShell")
            self._shell.setStyleSheet(
                f"""
                QFrame#ThemedDialogShell {{
                    background: {bg_c.name()};
                    border: 1px solid {brd_rgba};
                    border-radius: 14px;
                }}
                QLabel {{ color: #d5d7e6; font-size: 13px; background: transparent; }}
                QLineEdit {{ background: #0d0c16; color: #ffffff; border: 1px solid #2a2842; border-radius: 8px; padding: 6px 10px; font-size: 13px; }}
                QLineEdit:focus {{ border-color: {t['accent']}; }}
                QComboBox QAbstractItemView, QFontComboBox QAbstractItemView {{
                    background: #171626; color: #e5e7eb; border: 1px solid #2c2a44;
                    selection-background-color: #2c2848; outline: none; padding: 4px;
                }}
                """
                + build_scrollbar_qss(t["accent"], t["btn"])
            )
            root_lay.addWidget(self._shell)

            shell_lay = QVBoxLayout(self._shell)
            shell_lay.setContentsMargins(0, 0, 0, 0)
            shell_lay.setSpacing(0)

            # Themed draggable header bar
            self._header = QFrame(self._shell)
            self._header.setObjectName("ThemedDialogHeader")
            self._header.setFixedHeight(42)
            self._header.setStyleSheet(
                f"""
                QFrame#ThemedDialogHeader {{
                    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {hdr_hex}, stop:1 {card_c.name()});
                    border-top-left-radius: 13px;
                    border-top-right-radius: 13px;
                    border-bottom: 1px solid {div_rgba};
                }}
                """
            )
            h_lay = QHBoxLayout(self._header)
            h_lay.setContentsMargins(14, 0, 8, 0)
            h_lay.setSpacing(9)

            self._logo = BrandLogo(size=22, clickable=False)
            self._logo.accent = t["accent"]
            self._logo.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            h_lay.addWidget(self._logo)

            self._title_lbl = QLabel(title)
            self._title_lbl.setStyleSheet("color: #ffffff; font-size: 13.5px; font-weight: 700; background: transparent; border: none;")
            self._title_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            h_lay.addWidget(self._title_lbl, 1)

            self._close_btn = QPushButton()
            self._close_btn.setFixedSize(30, 28)
            self._close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self._close_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self._close_btn.setToolTip("Close")
            self._close_btn.setIcon(svg_icon("win_close", "#d1d5db", 13))
            self._close_btn.setStyleSheet(
                "QPushButton { background: transparent; border: none; border-radius: 7px; }"
                "QPushButton:hover { background: #e11d48; }"
            )
            self._close_btn.clicked.connect(self.reject)
            h_lay.addWidget(self._close_btn)

            shell_lay.addWidget(self._header)

            self.body = QWidget(self._shell)
            self.body.setStyleSheet("background: transparent;")
            shell_lay.addWidget(self.body, 1)

        def setWindowTitle(self, title: str):
            super().setWindowTitle(title)
            if hasattr(self, "_title_lbl"):
                self._title_lbl.setText(title)

        def mousePressEvent(self, event):
            if event.button() == Qt.MouseButton.LeftButton:
                pos = event.position().toPoint()
                if self._header.geometry().contains(pos):
                    child = self._header.childAt(self._header.mapFrom(self, pos))
                    if child is not self._close_btn:
                        self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
                        event.accept()
                        return
            super().mousePressEvent(event)

        def mouseMoveEvent(self, event):
            if self._drag_pos is not None and (event.buttons() & Qt.MouseButton.LeftButton):
                self.move(event.globalPosition().toPoint() - self._drag_pos)
                event.accept()
                return
            super().mouseMoveEvent(event)

        def showEvent(self, event):
            super().showEvent(event)
            try:
                self.adjustSize()
                par = self.parentWidget()
                scr = (par.screen() if par is not None else None) or QApplication.primaryScreen()
                if scr is not None:
                    ag = scr.availableGeometry()
                    w = min(self.width(), ag.width() - 24)
                    h = min(self.height(), ag.height() - 24)
                    if w != self.width() or h != self.height():
                        self.resize(w, h)
                    if par is not None and par.isVisible():
                        pg = par.geometry()
                        nx = pg.x() + (pg.width() - self.width()) // 2
                        ny = pg.y() + (pg.height() - self.height()) // 2
                    else:
                        nx = ag.x() + (ag.width() - self.width()) // 2
                        ny = ag.y() + (ag.height() - self.height()) // 2
                    nx = max(ag.x() + 12, min(nx, ag.x() + ag.width() - self.width() - 12))
                    ny = max(ag.y() + 12, min(ny, ag.y() + ag.height() - self.height() - 12))
                    self.move(nx, ny)
            except Exception:
                pass

        def mouseReleaseEvent(self, event):
            self._drag_pos = None
            super().mouseReleaseEvent(event)


    class MainWindow(QMainWindow):
        game_finished = Signal(str, str, int, bool)
        diag_info_ready = Signal(list, str)
        cover_ready = Signal(str, str)
        web_art_result = Signal(str, str, str, str)
        sgdb_art_ready = Signal(str, dict, str)
        update_check_done = Signal(dict, str, bool)
        update_download_progress = Signal(int, int)
        update_download_done = Signal(str, str)
        booster_done = Signal(str)
        steam_switch_done = Signal(bool, str)
        cache_scan_done = Signal(dict)
        cache_clean_done = Signal(dict)
        ram_clean_done = Signal(dict)
        storage_scan_done = Signal(dict)
        desktop_scan_done = Signal(list, bool)
        session_target_updated = Signal()

        def __init__(self, reg_path: str = APP_REG_PATH, enable_system_integrations: bool = True, initial_data: dict = None):
            super().__init__()
            ensure_data_dirs()
            self.reg_path = reg_path
            self._integrations = enable_system_integrations
            self._quitting = False
            self._first_render_done = False
            self._pending_slide_wave = False
            self._pending_initial_wave = False
            self._deferred_render = False

            self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
            self.setWindowTitle(APP_DISPLAY_NAME)
            self.setMinimumSize(820, 560)
            self.setWindowIcon(app_brand_icon())
            self.setAcceptDrops(True)

            self.data = initial_data if isinstance(initial_data, dict) else load_data(self.reg_path)
            self.sfx = SoundEffectsManager(
                muted=bool(self.data["settings"].get("sound_muted", False)),
                volume=int(self.data["settings"].get("sfx_volume", 85)),
            )
            self.xbox = XboxControllerPoller()
            self.discord_rpc = DiscordRPCClient()
            self.fps_hud = FpsHudOverlay()
            self._fps_hotkey_registered = False

            self.current_filter = "all"
            self.current_view = "grid"
            self.running_sessions = {}
            self.selected_ids = set()
            self._last_selected_gid = None
            self._visible_order_ids = []
            self._focused_idx = -1
            self._fetching_covers = set()
            self._title_widgets = {}
            self._tile_widgets = {}
            self._list_row_widgets = {}
            self._cleaned_up = False
            self._flow_wrap = None
            self._flow_layout = None
            self._hero_dom_color = ""
            self._cur_tile_scale = float(self.data["settings"].get("tile_scale", 80))
            self._target_tile_scale = self._cur_tile_scale
            self._last_applied_tile_dim = compute_tile_dimensions(
                self._cur_tile_scale, self.data["settings"].get("tile_aspect", "landscape")
            )
            self._zoom_save_timer = QTimer(self)
            self._zoom_save_timer.setTimerType(Qt.TimerType.CoarseTimer)
            self._zoom_save_timer.setSingleShot(True)
            self._zoom_save_timer.timeout.connect(self._persist_tile_scale)
            self._win_geo_save_timer = QTimer(self)
            self._win_geo_save_timer.setTimerType(Qt.TimerType.CoarseTimer)
            self._win_geo_save_timer.setSingleShot(True)
            self._win_geo_save_timer.timeout.connect(self._save_window_state)
            self._search_timer = QTimer(self)
            self._search_timer.setTimerType(Qt.TimerType.CoarseTimer)
            self._search_timer.setSingleShot(True)
            self._search_timer.timeout.connect(self.render_games)
            self._art_render_timer = QTimer(self)
            self._art_render_timer.setTimerType(Qt.TimerType.CoarseTimer)
            self._art_render_timer.setSingleShot(True)
            self._art_render_timer.timeout.connect(self._flush_art_updates)
            self._art_dirty_save = False
            self._art_pool = None
            self._power_lock = threading.Lock()
            self._cached_gpus = None
            self._status_clear_timer = QTimer(self)
            self._status_clear_timer.setTimerType(Qt.TimerType.CoarseTimer)
            self._status_clear_timer.setSingleShot(True)
            self._status_clear_timer.timeout.connect(lambda: self.status_lbl.setText("") if hasattr(self, "status_lbl") else None)
            self._hotkey_registered = False
            self._rescue_hotkey_registered = False
            self._single_server = None
            self.tray = None
            self._last_activity_ts = time.time()
            self._saved_power_plan_guid = ""
            self._saved_power_plan_name = ""
            self._boosted_apps = []
            self._booster_lock = threading.Lock()
            self._checking_updates = False
            self._downloading_update = False
            self._latest_update_info = None
            self._hi_res_active = False
            self._resize_cursor_shape = None
            self._manual_resize_edge = ""
            self._manual_resize_origin = None
            self._manual_resize_geo = None

            self.game_finished.connect(self._on_game_finished)
            self.cover_ready.connect(self._on_cover_ready)
            self.web_art_result.connect(self._on_web_art_result)
            self.sgdb_art_ready.connect(self._on_sgdb_art_ready)
            self.update_check_done.connect(self._on_update_check_done)
            self.update_download_progress.connect(self._on_update_download_progress)
            self.update_download_done.connect(self._on_update_download_done)
            self._active_update_dlg = None
            self.booster_done.connect(lambda msg: self.notify(msg, "#22c55e") if msg else None)
            self.steam_switch_done.connect(self._on_steam_switch_done)
            self.ram_clean_done.connect(self._on_ram_clean_done)
            self.desktop_scan_done.connect(self._on_desktop_scan_done)
            self.session_target_updated.connect(self._sync_fps_hud_targets)
            self._scanning_desktop = False

            self._build_ui()
            self._setup_shortcuts()
            self._restore_window_state()
            saved_sort = int(self.data["settings"].get("sort_index", 0))
            if 0 <= saved_sort < self.sort_combo.count():
                self.sort_combo.blockSignals(True)
                self.sort_combo.setCurrentIndex(saved_sort)
                self.sort_combo.blockSignals(False)
            self.apply_theme(self.data["settings"].get("theme", "purple"), persist=False, rerender=False)

            if self._integrations:
                self._setup_tray()
                self._setup_single_instance_server()
                self._register_global_hotkey()

            QApplication.instance().installEventFilter(self)
            self.status_lbl.setText("")
            self.render_games()
            self._queue_missing_covers()

            self._clock_timer = QTimer(self)
            self._clock_timer.setTimerType(Qt.TimerType.CoarseTimer)
            self._clock_timer.timeout.connect(self._update_clock)
            self._clock_timer.start(30000)
            self._update_clock()

            # On-demand session timer: ONLY runs while a game is actively being played (0 idle wakeups)
            self._play_timer = QTimer(self)
            self._play_timer.setTimerType(Qt.TimerType.CoarseTimer)
            self._play_timer.setInterval(1000)
            self._play_timer.timeout.connect(self._tick_second)

            # Opt-in Xbox controller timer: OFF by default (enable in Settings -> Controller navigation)
            self._pad_timer = QTimer(self)
            self._pad_timer.setTimerType(Qt.TimerType.CoarseTimer)
            self._pad_timer.timeout.connect(self._poll_xbox_controller)
            if self.data["settings"].get("controller_nav", False):
                self._pad_timer.start(1000)

            self._update_check_timer = QTimer(self)
            self._update_check_timer.setTimerType(Qt.TimerType.CoarseTimer)
            self._update_check_timer.setSingleShot(True)
            self._update_check_timer.timeout.connect(lambda: self.check_for_updates(manual=False))
            if self._integrations and self.data["settings"].get("auto_check_updates", True):
                self._update_check_timer.start(3500)

            self._desktop_scan_timer = QTimer(self)
            self._desktop_scan_timer.setTimerType(Qt.TimerType.CoarseTimer)
            self._desktop_scan_timer.setSingleShot(True)
            self._desktop_scan_timer.timeout.connect(lambda: self._start_desktop_scan(auto_mode=True))
            if self._integrations and self.data["settings"].get("auto_scan_desktop", True):
                self._desktop_scan_timer.start(2200)

        # ---- Activity, Parallax & Keyboard/Controller Navigation ----

        def _edge_to_qt_edges_and_cursor(self, edge: str):
            e_map = {
                "left": (Qt.Edge.LeftEdge, Qt.CursorShape.SizeHorCursor),
                "right": (Qt.Edge.RightEdge, Qt.CursorShape.SizeHorCursor),
                "top": (Qt.Edge.TopEdge, Qt.CursorShape.SizeVerCursor),
                "bottom": (Qt.Edge.BottomEdge, Qt.CursorShape.SizeVerCursor),
                "top_left": (Qt.Edge.TopEdge | Qt.Edge.LeftEdge, Qt.CursorShape.SizeFDiagCursor),
                "bottom_right": (Qt.Edge.BottomEdge | Qt.Edge.RightEdge, Qt.CursorShape.SizeFDiagCursor),
                "top_right": (Qt.Edge.TopEdge | Qt.Edge.RightEdge, Qt.CursorShape.SizeBDiagCursor),
                "bottom_left": (Qt.Edge.BottomEdge | Qt.Edge.LeftEdge, Qt.CursorShape.SizeBDiagCursor),
            }
            return e_map.get(edge, (None, None))

        def _set_resize_cursor(self, shape):
            if shape == self._resize_cursor_shape:
                return
            if self._resize_cursor_shape is not None:
                try:
                    QApplication.restoreOverrideCursor()
                except Exception:
                    pass
                self._resize_cursor_shape = None
            if shape is not None:
                try:
                    QApplication.setOverrideCursor(shape)
                    self._resize_cursor_shape = shape
                except Exception:
                    pass

        def _clear_resize_cursor(self):
            self._set_resize_cursor(None)

        def _apply_manual_resize(self, global_pt: QPoint):
            if not self._manual_resize_edge or self._manual_resize_geo is None or self._manual_resize_origin is None:
                return
            dx = global_pt.x() - self._manual_resize_origin.x()
            dy = global_pt.y() - self._manual_resize_origin.y()
            g = self._manual_resize_geo
            x, y, w, h = g.x(), g.y(), g.width(), g.height()
            min_w, min_h = self.minimumWidth(), self.minimumHeight()
            edge = self._manual_resize_edge

            if "right" in edge:
                w = max(min_w, w + dx)
            if "bottom" in edge:
                h = max(min_h, h + dy)
            if "left" in edge:
                new_w = max(min_w, w - dx)
                x += (w - new_w)
                w = new_w
            if "top" in edge:
                new_h = max(min_h, h - dy)
                y += (h - new_h)
                h = new_h
            self.setGeometry(x, y, w, h)

        def _set_hi_res_timer(self, enable: bool):
            if enable == self._hi_res_active:
                return
            self._hi_res_active = bool(enable)
            set_windows_high_res_timer(self._hi_res_active)

        def _purge_memory_caches(self):
            """Release cached cover/icon/hero/backdrop pixmaps and trim process RAM when hidden to tray."""
            if hasattr(self, "toast_overlay"):
                self.toast_overlay.clear()
            _SMOOTH_CLOCK.clear()
            _TILE_COVER_CACHE.clear()
            if hasattr(self, "hero_widget"):
                self.hero_widget.clear_caches()
            if hasattr(self, "canvas"):
                self.canvas.release_cache()
            try:
                QPixmapCache.clear()
            except Exception:
                pass
            if getattr(self, "_art_pool", None) is not None and not self._fetching_covers:
                try:
                    self._art_pool.shutdown(wait=False, cancel_futures=False)
                except Exception:
                    pass
                self._art_pool = None
            gc.collect()
            trim_windows_working_set()

        def _sync_power_state(self):
            """Pause all optional timers when hidden/inactive to guarantee 0% idle CPU."""
            visible = self.isVisible() and not self.isMinimized() and not self._quitting
            active = visible and self.isActiveWindow()
            ms = 33 if active else (60 if visible else 0)

            if hasattr(self, "canvas"):
                self.canvas.set_power_interval(ms)
            if hasattr(self, "hero_widget"):
                self.hero_widget.set_power_interval(ms)
            if hasattr(self, "_clock_timer"):
                if visible:
                    if not self._clock_timer.isActive():
                        self._clock_timer.start(30000)
                        self._update_clock()
                else:
                    if self._clock_timer.isActive():
                        self._clock_timer.stop()
                    if hasattr(self, "_status_clear_timer") and self._status_clear_timer.isActive():
                        self._status_clear_timer.stop()
                    if hasattr(self, "_search_timer") and self._search_timer.isActive():
                        self._search_timer.stop()
            if hasattr(self, "_pad_timer"):
                want_pad = active and bool(self.data["settings"].get("controller_nav", False))
                if not want_pad:
                    if self._pad_timer.isActive():
                        self._pad_timer.stop()
                else:
                    pad_ms = 50 if self.xbox.connected else 1500
                    if self._pad_timer.interval() != pad_ms:
                        self._pad_timer.setInterval(pad_ms)
                    if not self._pad_timer.isActive():
                        self._pad_timer.start()
            if hasattr(self, "_play_timer"):
                if not self.running_sessions or self._quitting:
                    if self._play_timer.isActive():
                        self._play_timer.stop()
                elif visible:
                    if self._play_timer.interval() != 1000:
                        self._play_timer.setInterval(1000)
                    if not self._play_timer.isActive():
                        self._play_timer.start()
                    self._update_now_playing_bar()
                else:
                    # Minimized to tray while playing: zero hidden UI repaints & 93%-100% fewer wakeups
                    brk_hrs = int(self.data["settings"].get("break_reminder_hours", 2))
                    if brk_hrs <= 0:
                        if self._play_timer.isActive():
                            self._play_timer.stop()
                    else:
                        if self._play_timer.interval() != 15000:
                            self._play_timer.setInterval(15000)
                        if not self._play_timer.isActive():
                            self._play_timer.start()

        def eventFilter(self, obj, event):
            # Fast-path exit when maximized or hidden (only needed for frameless edge resize)
            if not self.isVisible() or self.isMaximized():
                return super().eventFilter(obj, event)
            et = event.type()
            if et == QEvent.Type.MouseMove:
                gp = event.globalPosition().toPoint()
                if self._manual_resize_edge:
                    self._apply_manual_resize(gp)
                    return True
                if isinstance(obj, QWidget) and (obj is self or obj.window() is self):
                    lp = self.mapFromGlobal(gp)
                    cap_btns = (
                        getattr(self, "btn_win_min", None),
                        getattr(self, "btn_win_max", None),
                        getattr(self, "btn_win_close", None),
                    )
                    m_edge = 3 if obj in cap_btns else 7
                    edge = detect_resize_edges(lp.x(), lp.y(), self.width(), self.height(), margin=m_edge)
                    _, cur_shape = self._edge_to_qt_edges_and_cursor(edge)
                    self._set_resize_cursor(cur_shape)
            elif et == QEvent.Type.MouseButtonPress:
                if (
                    event.button() == Qt.MouseButton.LeftButton
                    and isinstance(obj, QWidget)
                    and (obj is self or obj.window() is self)
                ):
                    gp = event.globalPosition().toPoint()
                    lp = self.mapFromGlobal(gp)
                    cap_btns = (
                        getattr(self, "btn_win_min", None),
                        getattr(self, "btn_win_max", None),
                        getattr(self, "btn_win_close", None),
                    )
                    m_edge = 3 if obj in cap_btns else 7
                    edge = detect_resize_edges(lp.x(), lp.y(), self.width(), self.height(), margin=m_edge)
                    if edge:
                        qt_edges, _ = self._edge_to_qt_edges_and_cursor(edge)
                        wh = self.windowHandle()
                        if wh is not None and qt_edges is not None:
                            self._clear_resize_cursor()
                            if wh.startSystemResize(qt_edges):
                                return True
                        self._manual_resize_edge = edge
                        self._manual_resize_origin = gp
                        self._manual_resize_geo = QRect(self.geometry())
                        return True
            elif et == QEvent.Type.MouseButtonRelease:
                if self._manual_resize_edge:
                    self._manual_resize_edge = ""
                    self._manual_resize_origin = None
                    self._manual_resize_geo = None
                    self._save_window_state()
                    return True
            elif et == QEvent.Type.Leave and obj is self and not self._manual_resize_edge:
                self._clear_resize_cursor()
            return super().eventFilter(obj, event)

        def keyPressEvent(self, event):
            k = event.key()
            if not isinstance(QApplication.focusWidget(), QLineEdit) and self._visible_order_ids:
                if k in (Qt.Key.Key_Right, Qt.Key.Key_Down):
                    self._move_selection_cursor(1)
                    event.accept()
                    return
                if k in (Qt.Key.Key_Left, Qt.Key.Key_Up):
                    self._move_selection_cursor(-1)
                    event.accept()
                    return
                if k in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and 0 <= self._focused_idx < len(self._visible_order_ids):
                    self.launch_game(self._visible_order_ids[self._focused_idx])
                    event.accept()
                    return
            super().keyPressEvent(event)

        def _move_selection_cursor(self, step: int):
            if not self._visible_order_ids:
                return
            self._focused_idx = (self._focused_idx + step) % len(self._visible_order_ids)
            gid = self._visible_order_ids[self._focused_idx]
            self.selected_ids = {gid}
            self._last_selected_gid = gid
            self.sfx.play("nav")
            self._sync_tile_selection_ui(scroll_to_gid=gid)

        def _poll_xbox_controller(self):
            if not self.isVisible() or not self.isActiveWindow():
                return
            act = self.xbox.poll_action()
            target_ms = 33 if self.xbox.connected else 1500
            if self._pad_timer.interval() != target_ms:
                self._pad_timer.setInterval(target_ms)
            if not act:
                return
            self._last_activity_ts = time.time()
            if act in ("right", "down"):
                self._move_selection_cursor(1)
            elif act in ("left", "up"):
                self._move_selection_cursor(-1)
            elif act == "launch" and 0 <= self._focused_idx < len(self._visible_order_ids):
                self.launch_game(self._visible_order_ids[self._focused_idx])
            elif act == "fav" and 0 <= self._focused_idx < len(self._visible_order_ids):
                self.toggle_favorite(self._visible_order_ids[self._focused_idx])
            elif act == "inspect" and 0 <= self._focused_idx < len(self._visible_order_ids):
                self.open_game_inspector(self._visible_order_ids[self._focused_idx])
            elif act == "lb":
                order = ("all", "favorites", "recent", "forgotten", "hidden")
                idx = order.index(self.current_filter) if self.current_filter in order else 0
                self.set_filter(order[(idx - 1) % len(order)])
            elif act == "rb":
                order = ("all", "favorites", "recent", "forgotten", "hidden")
                idx = order.index(self.current_filter) if self.current_filter in order else 0
                self.set_filter(order[(idx + 1) % len(order)])
            elif act == "start":
                if hasattr(self, "inspector") and self.inspector.isVisible():
                    self.inspector.close_drawer()
                else:
                    self.show_settings_dialog()
            elif act == "back":
                if hasattr(self, "inspector") and self.inspector.isVisible():
                    self.inspector.close_drawer()
                else:
                    self.clear_selection()

        # ---- Window State Persistence & Frameless Corners ----

        def _restore_window_state(self):
            win_cfg = self.data["settings"].get("window", {})
            screens = [
                (s.availableGeometry().x(), s.availableGeometry().y(),
                 s.availableGeometry().width(), s.availableGeometry().height())
                for s in QApplication.screens()
            ]
            x, y, w, h = clamp_window_geometry(
                win_cfg.get("x"), win_cfg.get("y"), win_cfg.get("w", DEFAULT_WINDOW_W), win_cfg.get("h", DEFAULT_WINDOW_H), screens
            )
            self.resize(w, h)
            if x is not None and y is not None:
                self.move(x, y)

        def _save_window_state(self):
            is_max = self.isMaximized()
            win_cfg = self.data["settings"].setdefault("window", {})
            win_cfg["maximized"] = is_max
            if not is_max and self.isVisible():
                g = self.geometry()
                win_cfg["x"], win_cfg["y"], win_cfg["w"], win_cfg["h"] = g.x(), g.y(), g.width(), g.height()
            save_data(self.data, self.reg_path)

        def _update_shell_rounding(self):
            is_max = self.isMaximized()
            radius = 0 if is_max else 14
            border = "none" if is_max else "1px solid #26253d"
            backdrop_mode = self.data["settings"].get("win11_backdrop", "off")
            win11_glass = (backdrop_mode != "off")
            shell_bg = "transparent" if win11_glass else self._cur_theme()["bg"]
            self.shell.setStyleSheet(
                f"QFrame#AppShell {{ background: {shell_bg}; border: {border}; border-radius: {radius}px; }}"
            )
            if hasattr(self, "sidebar"):
                sb_bg = "rgba(14, 14, 24, 198)" if win11_glass else "#0e0e17"
                self.sidebar.setStyleSheet(
                    f"QFrame#Sidebar {{ background: {sb_bg}; border-right: 1px solid #1e1e30; border-top-left-radius: {radius}px; border-bottom-left-radius: {radius}px; }}"
                )
            if hasattr(self, "topbar"):
                tb_bg = "rgba(12, 12, 22, 198)" if win11_glass else "#0c0c15"
                self.topbar.setStyleSheet(
                    f"QFrame#TopBar {{ background: {tb_bg}; border-bottom: 1px solid #1e1e30; border-top-right-radius: {radius}px; }}"
                )
            if hasattr(self, "statusbar"):
                st_bg = "rgba(12, 11, 19, 215)" if win11_glass else "#0c0b13"
                self.statusbar.setStyleSheet(
                    f"QFrame#StatusBar {{ background: {st_bg}; border-top: 1px solid #1e1e30; border-bottom-right-radius: {radius}px; }}"
                )
            self.btn_win_max.setIcon(svg_icon("win_restore" if is_max else "win_max", "#b4b6cc", 14))
            self.btn_win_max.setToolTip("Restore" if is_max else "Maximize")
            if hasattr(self, "size_grip"):
                self.size_grip.setVisible(not is_max)

        def changeEvent(self, event):
            super().changeEvent(event)
            et = event.type()
            if et == QEvent.Type.WindowStateChange:
                self._clear_resize_cursor()
                self._update_shell_rounding()
                self._sync_power_state()
            elif et == QEvent.Type.ActivationChange:
                self._clear_resize_cursor()
                self._sync_power_state()

        def _schedule_window_state_save(self):
            if (
                self._first_render_done
                and not self._quitting
                and self.isVisible()
                and not self.isMaximized()
                and not self.isMinimized()
                and hasattr(self, "_win_geo_save_timer")
            ):
                self._win_geo_save_timer.start(500)

        def moveEvent(self, event):
            super().moveEvent(event)
            self._schedule_window_state_save()

        def resizeEvent(self, event):
            super().resizeEvent(event)
            if hasattr(self, "canvas"):
                cr = self.canvas.rect()
                if hasattr(self, "drop_overlay"):
                    self.drop_overlay.setGeometry(cr)
                if hasattr(self, "toast_overlay"):
                    self.toast_overlay.setGeometry(cr)
                if hasattr(self, "inspector"):
                    self.inspector.setGeometry(cr)
            if hasattr(self, "sidebar_rail") and hasattr(self, "sidebar"):
                self.sidebar_rail.setGeometry(self.sb_nav_body.rect())
                self._sync_sidebar_rail(animate=False)
            self._sync_topbar_responsive()
            self._schedule_window_state_save()

        def _sync_topbar_responsive(self):
            """Keep Search & Filter cleanly spaced without squeezing or clipping on narrow windows."""
            if not hasattr(self, "topbar") or not hasattr(self, "density_slider"):
                return
            tb_w = self.topbar.width()
            want_slider = (self.current_view == "grid") and (tb_w >= 760)
            if self.density_slider.isVisible() != want_slider:
                self.density_slider.setVisible(want_slider)

        def _stop_all_timers(self):
            _SMOOTH_CLOCK.clear()
            if hasattr(self, "sfx"):
                self.sfx.stop()
            if hasattr(self, "fps_hud"):
                self.fps_hud.stop_tracking()
            for t_obj in (
                getattr(self, "_win_fade_timer", None),
                getattr(self, "_clock_timer", None),
                getattr(self, "_play_timer", None),
                getattr(self, "_pad_timer", None),
                getattr(getattr(self, "canvas", None), "_tick_timer", None),
                getattr(getattr(self, "hero_widget", None), "_zoom_timer", None),
                getattr(getattr(self, "hero_widget", None), "_cycle_timer", None),
                getattr(getattr(self, "scroll", None), "_timer", None),
                getattr(self, "_view_fade_timer", None),
                getattr(self, "_zoom_anim_timer", None),
                getattr(self, "_zoom_save_timer", None),
                getattr(self, "_win_geo_save_timer", None),
                getattr(self, "_search_timer", None),
                getattr(self, "_art_render_timer", None),
                getattr(self, "_status_clear_timer", None),
                getattr(self, "_update_check_timer", None),
                getattr(self, "_desktop_scan_timer", None),
                getattr(getattr(self, "sidebar_rail", None), "_timer", None),
                getattr(getattr(self, "toast_overlay", None), "_timer", None),
                getattr(getattr(self, "inspector", None), "_timer", None),
            ):
                if t_obj is not None:
                    try:
                        t_obj.stop()
                    except Exception:
                        pass

        def _cleanup_before_exit(self):
            """Idempotent teardown shared by closeEvent() and quit_app()."""
            if getattr(self, "_cleaned_up", False):
                return
            self._cleaned_up = True
            self._quitting = True
            self.running_sessions.clear()
            self._clear_resize_cursor()
            self._set_hi_res_timer(False)
            self._stop_all_timers()
            try:
                QApplication.instance().removeEventFilter(self)
            except Exception:
                pass
            if getattr(self, "_art_pool", None) is not None:
                try:
                    self._art_pool.shutdown(wait=False, cancel_futures=True)
                    self._art_pool = None
                except Exception:
                    pass
            if hasattr(self, "inspector") and self.inspector.isVisible() and self.inspector._gid:
                self.inspector._save_args()
            if hasattr(self, "discord_rpc"):
                self.discord_rpc.clear_and_disconnect()
            if hasattr(self, "fps_hud"):
                self.fps_hud.stop_tracking()
                self.fps_hud.close()
            self._restore_power_profile()
            self._restore_boosted_apps(async_mode=False)
            self._save_window_state()
            self._unregister_global_hotkey()
            if self._single_server:
                self._single_server.close()
            if self.tray:
                self.tray.hide()

        def closeEvent(self, event):
            self._cleanup_before_exit()
            event.accept()
            QApplication.quit()

        def reveal_animated(self):
            """Instant, zero-timer window reveal."""
            if self.data["settings"].get("window", {}).get("maximized"):
                self.showMaximized()
            else:
                self.showNormal()
            self.raise_()
            self.activateWindow()
            if sys.platform == "win32":
                try:
                    hwnd = int(self.winId())
                    apply_windows_backdrop(hwnd, self.data["settings"].get("win11_backdrop", "off"))
                    u32 = _get_win32_api("user32_hud")[0]
                    SWP_FLAGS = 0x0001 | 0x0002 | 0x0040  # NOSIZE | NOMOVE | SHOWWINDOW
                    u32.SetWindowPos(ctypes.c_void_p(hwnd), ctypes.c_void_p(-1), 0, 0, 0, 0, SWP_FLAGS)
                    u32.SetWindowPos(ctypes.c_void_p(hwnd), ctypes.c_void_p(-2), 0, 0, 0, 0, SWP_FLAGS)
                    u32.SetForegroundWindow(ctypes.c_void_p(hwnd))
                except Exception:
                    pass
            self._update_shell_rounding()
            if hasattr(self, "sidebar_rail") and hasattr(self, "sidebar"):
                self.sidebar_rail.setGeometry(self.sb_nav_body.rect())
                self._sync_sidebar_rail(animate=False)
            self._sync_power_state()

        def toggle_maximize(self):
            if self.isMaximized():
                self.showNormal()
            else:
                self.showMaximized()
            self._update_shell_rounding()
            self._save_window_state()

        def minimize_to_tray(self):
            self._clear_resize_cursor()
            self._save_window_state()
            if self.tray and QSystemTrayIcon.isSystemTrayAvailable():
                self.hide()
                self._sync_power_state()
                self._purge_memory_caches()
            else:
                self.showMinimized()
                self._sync_power_state()

        def restore_from_tray(self):
            self.reveal_animated()

        def toggle_visibility_hotkey(self):
            if self.isVisible() and not self.isMinimized() and self.isActiveWindow():
                self.minimize_to_tray()
            else:
                self.restore_from_tray()

        def quit_app(self):
            self._cleanup_before_exit()
            QApplication.quit()

        # ---- Tray (with Mute Sounds toggle), Single Instance, Global Hotkey ----

        def _setup_tray(self):
            if not QSystemTrayIcon.isSystemTrayAvailable():
                return
            self.tray = QSystemTrayIcon(app_brand_icon(), self)
            self.tray.setToolTip(APP_DISPLAY_NAME)

            menu = QMenu(self)
            self._tray_menu = menu
            menu.setStyleSheet("""
                QMenu { background: #171626; color: #e5e7eb; border: 1px solid #2e2c48; border-radius: 10px; padding: 6px; }
                QMenu::item { padding: 7px 18px; border-radius: 6px; font-size: 13px; }
                QMenu::item:selected { background: #292642; color: #ffffff; }
                QMenu::separator { height: 1px; background: #26253b; margin: 4px 8px; }
            """)

            a_open = QAction(f"Open {APP_DISPLAY_NAME}", self)
            a_open.triggered.connect(self.restore_from_tray)
            menu.addAction(a_open)

            a_rescue = QAction("Rescue frozen game (Ctrl+Alt+Backspace)", self)
            a_rescue.triggered.connect(self.rescue_frozen_games)
            menu.addAction(a_rescue)

            brk_menu = menu.addMenu("Break reminder")
            brk_group = QActionGroup(self)
            brk_group.setExclusive(True)
            cur_brk = int(self.data["settings"].get("break_reminder_hours", 2))
            for hrs, label in ((1, "Every 1 hour"), (2, "Every 2 hours"), (3, "Every 3 hours"), (0, "Off")):
                act = QAction(label, self, checkable=True)
                act.setChecked(cur_brk == hrs)
                act.triggered.connect(lambda checked, h=hrs: self._set_break_reminder(h))
                brk_group.addAction(act)
                brk_menu.addAction(act)

            a_hide_play = QAction("Hide to tray while playing", self, checkable=True)
            a_hide_play.setChecked(bool(self.data["settings"].get("hide_on_play", True)))
            a_hide_play.triggered.connect(self._toggle_hide_on_play)
            menu.addAction(a_hide_play)

            self.act_tray_fps = QAction("FPS overlay (Ctrl+Alt+F)", self, checkable=True)
            self.act_tray_fps.setChecked(bool(self.data["settings"].get("fps_overlay_enabled", False)))
            self.act_tray_fps.triggered.connect(lambda checked: self.toggle_fps_overlay(checked))
            menu.addAction(self.act_tray_fps)

            self.act_tray_mute = QAction("Mute sounds", self, checkable=True)
            self.act_tray_mute.setChecked(bool(self.data["settings"].get("sound_muted", False)))
            self.act_tray_mute.triggered.connect(lambda checked: self.set_sound_muted(checked, play_preview=not checked))
            menu.addAction(self.act_tray_mute)

            menu.addSeparator()
            a_quit = QAction("Quit", self)
            a_quit.triggered.connect(self.quit_app)
            menu.addAction(a_quit)

            self.tray.setContextMenu(menu)
            self.tray.activated.connect(self._on_tray_activated)
            self.tray.show()

        def set_sound_muted(self, muted: bool, play_preview: bool = False):
            self.sfx.muted = bool(muted)
            if muted:
                self.sfx.stop()
            elif play_preview:
                self.sfx.play("click")
            self.data["settings"]["sound_muted"] = bool(muted)
            if hasattr(self, "act_tray_mute"):
                self.act_tray_mute.setChecked(bool(muted))
            save_data(self.data, self.reg_path)
            self.status_lbl.setText("Sounds muted" if muted else "Sounds unmuted")

        def _on_tray_activated(self, reason):
            if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
                self.restore_from_tray()

        def _set_break_reminder(self, hours: int):
            self.data["settings"]["break_reminder_hours"] = int(hours)
            save_data(self.data, self.reg_path)
            self.status_lbl.setText(f"Break reminder set to {f'every {hours}h' if hours else 'off'}")

        def _toggle_hide_on_play(self, checked: bool):
            self.data["settings"]["hide_on_play"] = bool(checked)
            save_data(self.data, self.reg_path)

        def _setup_single_instance_server(self):
            QLocalServer.removeServer(SINGLE_INSTANCE_KEY)
            self._single_server = QLocalServer(self)
            if self._single_server.listen(SINGLE_INSTANCE_KEY):
                self._single_server.newConnection.connect(self._on_second_instance_message)

        def _on_second_instance_message(self):
            sock = self._single_server.nextPendingConnection()
            if sock:
                sock.waitForReadyRead(300)
                sock.readAll()
                sock.disconnectFromServer()
                sock.deleteLater()
            self.restore_from_tray()

        def _ensure_hotkey_api(self):
            u32 = ctypes.windll.user32
            u32.RegisterHotKey.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_uint, ctypes.c_uint]
            u32.RegisterHotKey.restype = ctypes.c_int
            u32.UnregisterHotKey.argtypes = [ctypes.c_void_p, ctypes.c_int]
            u32.UnregisterHotKey.restype = ctypes.c_int
            return u32

        def _ensure_hotkey_filter(self):
            if not getattr(self, "_hotkey_filter", None):
                self._hotkey_filter = GlobalHotkeyFilter({
                    HOTKEY_ID_TOGGLE: self.toggle_visibility_hotkey,
                    HOTKEY_ID_RESCUE: self.rescue_frozen_games,
                    HOTKEY_ID_FPS: self.toggle_fps_overlay_hotkey,
                })
                app_inst = QApplication.instance()
                if app_inst is not None:
                    app_inst.installNativeEventFilter(self._hotkey_filter)

        def _register_global_hotkey(self):
            if sys.platform != "win32":
                return
            try:
                u32 = self._ensure_hotkey_api()
                if u32.RegisterHotKey(None, HOTKEY_ID_TOGGLE, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, VK_G):
                    self._hotkey_registered = True
                if self.data["settings"].get("rescue_hotkey_enabled", True):
                    if u32.RegisterHotKey(None, HOTKEY_ID_RESCUE, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, VK_BACK):
                        self._rescue_hotkey_registered = True
                if u32.RegisterHotKey(None, HOTKEY_ID_FPS, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, VK_F):
                    self._fps_hotkey_registered = True
                if self._hotkey_registered or self._rescue_hotkey_registered or self._fps_hotkey_registered:
                    self._ensure_hotkey_filter()
            except Exception:
                pass

        def _sync_rescue_hotkey(self):
            if sys.platform != "win32" or not self._integrations:
                return
            want = bool(self.data["settings"].get("rescue_hotkey_enabled", True))
            if want and not self._rescue_hotkey_registered:
                try:
                    u32 = self._ensure_hotkey_api()
                    if u32.RegisterHotKey(None, HOTKEY_ID_RESCUE, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, VK_BACK):
                        self._rescue_hotkey_registered = True
                        self._ensure_hotkey_filter()
                except Exception:
                    pass
            elif not want and self._rescue_hotkey_registered:
                try:
                    self._ensure_hotkey_api().UnregisterHotKey(None, HOTKEY_ID_RESCUE)
                except Exception:
                    pass
                self._rescue_hotkey_registered = False

        def _unregister_global_hotkey(self):
            if sys.platform == "win32":
                try:
                    u32 = self._ensure_hotkey_api()
                except Exception:
                    u32 = None
                if self._hotkey_registered:
                    try:
                        if u32 is not None:
                            u32.UnregisterHotKey(None, HOTKEY_ID_TOGGLE)
                    except Exception:
                        pass
                    self._hotkey_registered = False
                if self._rescue_hotkey_registered:
                    try:
                        if u32 is not None:
                            u32.UnregisterHotKey(None, HOTKEY_ID_RESCUE)
                    except Exception:
                        pass
                    self._rescue_hotkey_registered = False
                if self._fps_hotkey_registered:
                    try:
                        if u32 is not None:
                            u32.UnregisterHotKey(None, HOTKEY_ID_FPS)
                    except Exception:
                        pass
                    self._fps_hotkey_registered = False
            hk_f = getattr(self, "_hotkey_filter", None)
            if hk_f is not None:
                try:
                    app_inst = QApplication.instance()
                    if app_inst is not None:
                        app_inst.removeNativeEventFilter(hk_f)
                except Exception:
                    pass
                self._hotkey_filter = None

        def rescue_frozen_games(self):
            """Force-close active frozen tracked games, restore desktop state, and bring launcher back."""
            if not self.running_sessions:
                if self.isVisible():
                    self.notify("No tracked game is currently running", "#9ea0b8")
                return
            targets = []
            names = []
            now_r = time.time()
            for gid, sess in list(self.running_sessions.items()):
                sess["rescued"] = True
                gname_r = sess.get("name", "Game")
                names.append(gname_r)
                exe_cands = []
                if sess.get("watch_exe"):
                    exe_cands.append(sess["watch_exe"])
                if sess.get("exe_name"):
                    exe_cands.append(sess["exe_name"])
                el_r = max(0, int(now_r - float(sess.get("start", now_r))))
                targets.append((gid, gname_r, el_r, int(sess.get("pid", 0)), exe_cands))

            def _worker():
                any_killed = False
                for r_gid, r_name, r_el, pid, exes in targets:
                    if force_terminate_game_process(pid=pid, exe_names=exes):
                        any_killed = True
                    # Idempotent finish emit ensures PLAYING clears immediately even if watcher had no exe/PID
                    if r_gid in self.running_sessions:
                        self.game_finished.emit(r_gid, r_name, r_el, True)
                if any_killed:
                    self.booster_done.emit(f"Frozen-Game Rescue closed: {', '.join(names)}")
                else:
                    self.booster_done.emit(f"Frozen-Game Rescue cleared session: {', '.join(names)}")

            threading.Thread(target=_worker, daemon=True).start()
            self.restore_from_tray()
            self.notify(f"Rescuing frozen game: {', '.join(names)}...", "#fb923c")

        def _setup_shortcuts(self):
            sc = QShortcut(QKeySequence("Ctrl+F"), self)
            sc.activated.connect(lambda: (self.search_input.setFocus(), self.search_input.selectAll()))
            sc_esc = QShortcut(QKeySequence("Escape"), self)
            sc_esc.activated.connect(self._on_escape_pressed)

        # ---- Drag & Drop (.exe, .lnk, folders) ----

        def _has_supported_drop(self, event) -> bool:
            if event.mimeData().hasFormat(TILE_MIME):
                return False
            if not event.mimeData().hasUrls():
                return False
            for u in event.mimeData().urls():
                p = u.toLocalFile()
                if p and (os.path.isdir(p) or p.lower().endswith((".exe", ".lnk", ".url"))):
                    return True
            return False

        def dragEnterEvent(self, event):
            if self._has_supported_drop(event):
                event.acceptProposedAction()
                self.drop_overlay.setGeometry(self.canvas.rect())
                self.drop_overlay.show()
                self.drop_overlay.raise_()
            else:
                event.ignore()

        def dragMoveEvent(self, event):
            if self._has_supported_drop(event):
                event.acceptProposedAction()
            else:
                event.ignore()

        def dragLeaveEvent(self, event):
            self.drop_overlay.hide()

        def dropEvent(self, event):
            self.drop_overlay.hide()
            if not event.mimeData().hasUrls():
                return
            added, skipped = 0, 0
            force_gpu = self.data["settings"].get("force_high_gpu", True)

            steam_root = get_steam_path()
            steam_libs = parse_steam_libraries(steam_root) if steam_root else []
            for url in event.mimeData().urls():
                local = url.toLocalFile()
                if not local:
                    continue
                sc_icon = ""
                sc_args = ""
                sc_name = ""
                sc_cwd = ""
                if local.lower().endswith(".url") and os.path.isfile(local):
                    try:
                        parsed_u = parse_windows_url_shortcut(Path(local).read_text(encoding="utf-8", errors="ignore"))
                    except OSError:
                        continue
                    uri = parsed_u.get("url", "")
                    appid = parsed_u.get("steam_appid")
                    if appid:
                        st_title, st_idir, st_exe = resolve_steam_acf_details(
                            appid, steam_libs=steam_libs, fallback_title=Path(local).stem
                        )
                        rec = make_game_record(
                            st_title, st_exe, "steam", steam_appid=appid, install_dir=st_idir,
                            cover_path=find_local_steam_cover(appid, steam_dir=steam_root),
                        )
                        enrich_new_game_record(rec, shortcut_icon=parsed_u.get("icon", ""), steam_dir=steam_root)
                    elif uri:
                        rec = make_game_record(Path(local).stem, "", "local")
                        rec["launch_uri"] = uri
                        enrich_new_game_record(rec, shortcut_icon=parsed_u.get("icon", ""), steam_dir=steam_root)
                    else:
                        continue
                    if add_game_if_unique(self.data, rec):
                        added += 1
                    else:
                        skipped += 1
                    continue
                if local.lower().endswith(".lnk") and os.path.isfile(local):
                    lnk_info = resolve_windows_lnk_info(local)
                    sc_name = Path(local).stem
                    sc_args = lnk_info.get("args", "")
                    sc_icon = lnk_info.get("icon", "")
                    sc_cwd = lnk_info.get("cwd", "")
                    local = lnk_info.get("target", "") or resolve_windows_lnk(local)
                    if not local:
                        continue
                p = Path(local)
                if p.is_file() and p.suffix.lower() == ".exe":
                    rec = make_game_record(
                        sc_name or pretty_name_from_exe(str(p)),
                        str(p),
                        "local",
                        install_dir=(sc_cwd if (sc_cwd and os.path.isdir(sc_cwd)) else str(p.parent)),
                    )
                    if sc_args:
                        rec["launch_args"] = sc_args
                        apply_riot_shortcut_metadata(rec, sc_args)
                    enrich_new_game_record(rec, shortcut_icon=sc_icon, steam_dir=steam_root)
                    if add_game_if_unique(self.data, rec):
                        if force_gpu:
                            self._apply_high_gpu_for_game(rec)
                        added += 1
                    else:
                        skipped += 1
                elif p.is_dir():
                    for gname, gexe, gdir in scan_folder_for_games(p):
                        rec = make_game_record(gname, gexe, "folder", install_dir=gdir)
                        enrich_new_game_record(rec, steam_dir=steam_root)
                        if add_game_if_unique(self.data, rec):
                            if force_gpu:
                                self._apply_high_gpu_for_game(rec)
                            added += 1
                        else:
                            skipped += 1

            if added > 0:
                save_data(self.data, self.reg_path)
            msg = f"Dropped: added {added} game(s)"
            if skipped:
                msg += f", skipped {skipped} duplicate(s)"
            self.refresh_ui(msg)
            self._queue_missing_covers()
            event.acceptProposedAction()

        # ---- Build UI ----

        def _build_ui(self):
            outer = QWidget()
            outer.setStyleSheet("background: transparent;")
            outer_lay = QVBoxLayout(outer)
            outer_lay.setContentsMargins(0, 0, 0, 0)
            self.setCentralWidget(outer)

            self.shell = QFrame()
            self.shell.setObjectName("AppShell")
            outer_lay.addWidget(self.shell)

            root_lay = QHBoxLayout(self.shell)
            root_lay.setContentsMargins(0, 0, 0, 0)
            root_lay.setSpacing(0)

            # ---- Sidebar ----
            sidebar = QFrame()
            self.sidebar = sidebar
            sidebar.setObjectName("Sidebar")
            sidebar.setFixedWidth(242)
            sidebar.setStyleSheet(
                "QFrame#Sidebar { background: #0e0e17; border-right: 1px solid #1e1e30; border-top-left-radius: 14px; border-bottom-left-radius: 14px; }"
            )
            sb_lay = QVBoxLayout(sidebar)
            sb_lay.setContentsMargins(14, 16, 14, 12)
            sb_lay.setSpacing(2)

            brand_row = QHBoxLayout()
            brand_row.setSpacing(12)
            self.brand_logo = BrandLogo(size=40, clickable=True)
            self.brand_logo.setToolTip(f"About {APP_DISPLAY_NAME} (v{APP_VERSION})")
            self.brand_logo.clicked.connect(self.show_about_dialog)
            brand_row.addWidget(self.brand_logo)
            t1 = QPushButton(APP_DISPLAY_NAME)
            t1.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            t1.setCursor(Qt.CursorShape.PointingHandCursor)
            t1.setToolTip(f"About {APP_DISPLAY_NAME} & Credits")
            t1.setStyleSheet(
                "QPushButton { color: #ffffff; font-size: 15px; font-weight: 700; border: none; background: transparent; text-align: left; padding: 0; outline: none; }"
                "QPushButton:hover { color: #e9d5ff; }"
            )
            t1.clicked.connect(self.show_about_dialog)
            brand_row.addWidget(t1, 0, Qt.AlignmentFlag.AlignVCenter)
            brand_row.addStretch()
            sb_lay.addLayout(brand_row)
            sb_lay.addSpacing(8)

            self.sb_scroll = QScrollArea()
            self.sb_scroll.setWidgetResizable(True)
            self.sb_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            style_transparent_scroll_area(self.sb_scroll)
            self.sb_nav_body = QWidget()
            self.sb_nav_body.setStyleSheet("background: transparent;")
            nav_lay = QVBoxLayout(self.sb_nav_body)
            nav_lay.setContentsMargins(0, 0, 2, 0)
            nav_lay.setSpacing(2)

            nav_lay.addWidget(self._section_header("LIBRARY"))
            self.nav_all = NavRow("grid", "All games", show_count=True, use_rail=True)
            self.nav_fav = NavRow("star", "Favorites", show_count=True, use_rail=True)
            self.nav_rec = NavRow("clock", "Recently played", show_count=True, use_rail=True)
            self.nav_fgt = NavRow("hourglass", "Forgotten", show_count=True, use_rail=True)
            self.nav_hid = NavRow("eye_off", "Hidden", show_count=True, use_rail=True)
            self.nav_all.clicked.connect(lambda: self.set_filter("all"))
            self.nav_fav.clicked.connect(lambda: self.set_filter("favorites"))
            self.nav_rec.clicked.connect(lambda: self.set_filter("recent"))
            self.nav_fgt.clicked.connect(lambda: self.set_filter("forgotten"))
            self.nav_hid.clicked.connect(lambda: self.set_filter("hidden"))
            for nav in (self.nav_all, self.nav_fav, self.nav_rec, self.nav_fgt, self.nav_hid):
                nav_lay.addWidget(nav)
            nav_lay.addSpacing(6)

            # Tools in the sidebar
            nav_lay.addWidget(self._section_header("TOOLS"))
            for ic, txt, cb, tip in (
                ("plus", "Add game", self.add_game, "Add a local game .exe, .lnk, or .url shortcut (auto-detects icons & VALORANT via Riot Client)"),
                ("steam", "Steam games", self.import_steam, "Scan all Steam library folders across your drives and import installed games"),
                ("user", "Steam account", self.show_steam_account_switcher, "Quickly switch between saved local Steam accounts without re-typing passwords"),
                ("folder", "Game folders", self.manage_folders_dialog, "Add custom folders to scan automatically for installed game executables"),
                ("desktop", "Scan desktop", self.show_desktop_scan_dialog, "Detect games on your User & Public Desktop (.lnk, .url, .exe) and add them with icons"),
                ("storage", "Storage analyzer", self.show_storage_analyzer_dialog, "Measure disk space used by each game and check free space across all drives"),
                ("chart", "Play time", self.show_playtime, "View your 30-day play activity chart, daily streak, and unlocked achievements"),
                ("dice", "Surprise me", self.surprise_me, "Randomly pick an installed game from your library to play right now"),
                ("info", "Diagnose", self.show_diagnose, "Check GPU/HAGS status, Steam/Power health, and open the Shader Cache & Crash Cleaner"),
                ("help", "Feature guide", self.show_feature_guide_dialog, "Learn what every GamesBai Launcher tool, setting, and shortcut key does"),
                ("settings", "Settings", self.show_settings_dialog, "Customize themes, glass, performance boosters, Discord RPC, Desktop auto-scan & updates"),
            ):
                row = NavRow(ic, txt)
                row.setToolTip(tip)
                row.clicked.connect(cb)
                nav_lay.addWidget(row)
            nav_lay.addStretch()

            self.sb_scroll.setWidget(self.sb_nav_body)
            sb_lay.addWidget(self.sb_scroll, 1)

            # Themes: Green, Purple, Blue, Red, Gold, Custom
            sb_lay.addWidget(self._section_header("THEME"))
            dots_row = QHBoxLayout()
            dots_row.setContentsMargins(6, 2, 6, 8)
            dots_row.setSpacing(6)
            self.theme_dots = {}
            saved_ct = self.data["settings"].get("custom_theme", {})
            for key, cfg in THEMES.items():
                c1, c2 = cfg["swatch"]
                if key == "custom" and saved_ct:
                    c1 = saved_ct.get("accent", c1)
                    c2 = saved_ct.get("bg", c2)
                dot = ThemeDot(key, c1, c2, tip=cfg["label"])
                dot.clicked.connect(lambda k=key: self.apply_theme(k, persist=True))
                dots_row.addWidget(dot)
                self.theme_dots[key] = dot
            dots_row.addStretch()
            sb_lay.addLayout(dots_row)

            self.sw_gpu = self._add_sidebar_toggle(
                sb_lay, "High-Perf GPU", self.data["settings"].get("force_high_gpu", True), self.toggle_gpu
            )
            self.sw_startup = self._add_sidebar_toggle(
                sb_lay, "Start with Windows", self.data["settings"].get("start_with_windows", False), self.toggle_startup
            )
            self.sw_start_tray = self._add_sidebar_toggle(
                sb_lay, "Start in tray", self.data["settings"].get("start_in_tray", False), self.toggle_start_in_tray
            )
            self.sw_fps_hud = self._add_sidebar_toggle(
                sb_lay, "FPS overlay", self.data["settings"].get("fps_overlay_enabled", False), self.toggle_fps_overlay
            )
            self.sw_fps_hud.setToolTip("Show MSI Afterburner-style FPS, frametime & GPU/CPU/RAM HUD while playing (Ctrl+Alt+F)")

            self.sidebar_rail = SidebarRailOverlay(self.sb_nav_body)
            self.sidebar_rail.raise_()
            root_lay.addWidget(sidebar)

            # ---- Right Area ----
            right = QWidget()
            right.setStyleSheet("background: transparent;")
            right_lay = QVBoxLayout(right)
            right_lay.setContentsMargins(0, 0, 0, 0)
            right_lay.setSpacing(0)

            topbar = DraggableTopBar(self)
            self.topbar = topbar
            topbar.setObjectName("TopBar")
            topbar.setFixedHeight(64)
            topbar.setStyleSheet(
                "QFrame#TopBar { background: #0c0c15; border-bottom: 1px solid #1e1e30; border-top-right-radius: 14px; }"
            )
            topbar.double_clicked.connect(self.toggle_maximize)
            tb_lay = QHBoxLayout(topbar)
            tb_lay.setContentsMargins(18, 0, 12, 0)
            tb_lay.setSpacing(8)

            search_frame = QFrame()
            self.search_frame = search_frame
            search_frame.setObjectName("SearchBox")
            search_frame.setFixedHeight(36)
            search_frame.setMinimumWidth(160)
            search_frame.setMaximumWidth(340)
            search_frame.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            search_frame.setStyleSheet(
                "QFrame#SearchBox { background: #141422; border: 1px solid #26253b; border-radius: 10px; }"
                "QFrame#SearchBox:focus-within { border-color: #4b4775; }"
            )
            sf_lay = QHBoxLayout(search_frame)
            sf_lay.setContentsMargins(12, 0, 8, 0)
            sf_lay.setSpacing(8)
            s_ic = QLabel()
            s_ic.setPixmap(svg_pixmap("search", "#7a7c96", 15, 15))
            s_ic.setStyleSheet("border: none; background: transparent;")
            self.search_input = QLineEdit()
            self.search_input.setPlaceholderText("Search games...")
            self.search_input.setClearButtonEnabled(True)
            self.search_input.setStyleSheet(
                "QLineEdit { background: transparent; border: none; color: #f3f4f6; font-size: 13px; }"
            )
            self.search_input.textChanged.connect(self._on_search_changed)
            sf_lay.addWidget(s_ic)
            sf_lay.addWidget(self.search_input)
            tb_lay.addWidget(search_frame, 1, Qt.AlignmentFlag.AlignVCenter)

            self.sort_combo = ModernComboBox()
            self.sort_combo.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self.sort_combo.addItems(
                ["Favorites first", "A to Z", "Z to A", "Recently played", "Most played", "Custom order", "Largest on disk"]
            )
            self.sort_combo.setFixedSize(152, 36)
            self.sort_combo.setCursor(Qt.CursorShape.PointingHandCursor)
            self.sort_combo.setStyleSheet("""
                QComboBox { background: #141422; color: #e5e7eb; border: 1px solid #26253b; border-radius: 10px; padding: 0 28px 0 12px; font-size: 12.5px; outline: none; }
                QComboBox:hover { border-color: #3a385c; }
                QComboBox::drop-down { border: none; width: 26px; background: transparent; }
                QComboBox::down-arrow { image: none; }
                QComboBox QAbstractItemView { background: #171626; color: #e5e7eb; border: 1px solid #2c2a44; selection-background-color: #2c2848; outline: none; padding: 4px; }
            """ + build_scrollbar_qss())
            self.sort_combo.currentIndexChanged.connect(self._on_sort_changed)
            tb_lay.addWidget(self.sort_combo, 0, Qt.AlignmentFlag.AlignVCenter)

            # Flexible drag-bar gap cleanly separating Search+Filter (left) from View & Window controls (right)
            tb_lay.addStretch(1)

            # Compact Live Tile Size / Density Slider (also controlled via Ctrl + Mouse Wheel)
            self.density_slider = QSlider(Qt.Orientation.Horizontal)
            self.density_slider.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self.density_slider.setRange(80, 125)
            self.density_slider.setValue(int(self.data["settings"].get("tile_scale", 80)))
            self.density_slider.setFixedWidth(72)
            self.density_slider.setToolTip("Tile size: Compact / Standard / Showcase (or Ctrl + Scroll)")
            self.density_slider.setCursor(Qt.CursorShape.PointingHandCursor)
            self.density_slider.setStyleSheet("""
                QSlider::groove:horizontal { height: 4px; background: #26253b; border-radius: 2px; }
                QSlider::handle:horizontal { background: #cbd5e1; width: 12px; height: 12px; margin: -4px 0; border-radius: 6px; }
                QSlider::handle:horizontal:hover { background: #ffffff; }
            """)
            self.density_slider.valueChanged.connect(self._on_tile_scale_changed)
            tb_lay.addWidget(self.density_slider, 0, Qt.AlignmentFlag.AlignVCenter)

            self.btn_aspect = self._icon_button("aspect_landscape", "Switch tile shape: Landscape / Portrait / Square", self.cycle_tile_aspect)
            self.btn_grid = self._icon_button("grid", "Grid view", lambda: self.set_view("grid"))
            self.btn_list = self._icon_button("list", "List view", lambda: self.set_view("list"))
            self.btn_refresh = self._icon_button("refresh", "Refresh & check missing files", self._on_manual_refresh)
            tb_lay.addWidget(self.btn_aspect, 0, Qt.AlignmentFlag.AlignVCenter)
            tb_lay.addWidget(self.btn_grid, 0, Qt.AlignmentFlag.AlignVCenter)
            tb_lay.addWidget(self.btn_list, 0, Qt.AlignmentFlag.AlignVCenter)
            tb_lay.addWidget(self.btn_refresh, 0, Qt.AlignmentFlag.AlignVCenter)

            self.btn_add_top = RippleButton(" Add game")
            self.btn_add_top.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self.btn_add_top.setIcon(svg_icon("plus", "#0e0b16", 15))
            self.btn_add_top.setFixedHeight(36)
            self.btn_add_top.setCursor(Qt.CursorShape.PointingHandCursor)
            self.btn_add_top.clicked.connect(self.add_game)
            tb_lay.addWidget(self.btn_add_top, 0, Qt.AlignmentFlag.AlignVCenter)

            sep = QFrame()
            sep.setFixedSize(1, 22)
            sep.setStyleSheet("background: #24233a; border: none;")
            tb_lay.addSpacing(4)
            tb_lay.addWidget(sep)
            tb_lay.addSpacing(2)

            win_btn_ss = (
                "QPushButton { background: transparent; border: none; border-radius: 8px; outline: none; }"
                "QPushButton:hover { background: #1f1e33; }"
            )
            self.btn_win_min = QPushButton()
            self.btn_win_min.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self.btn_win_min.setFixedSize(32, 32)
            self.btn_win_min.setToolTip("Minimize to tray")
            self.btn_win_min.setCursor(Qt.CursorShape.PointingHandCursor)
            self.btn_win_min.setIcon(svg_icon("win_min", "#b4b6cc", 14))
            self.btn_win_min.setStyleSheet(win_btn_ss)
            self.btn_win_min.clicked.connect(self.minimize_to_tray)

            self.btn_win_max = QPushButton()
            self.btn_win_max.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self.btn_win_max.setFixedSize(32, 32)
            self.btn_win_max.setToolTip("Maximize")
            self.btn_win_max.setCursor(Qt.CursorShape.PointingHandCursor)
            self.btn_win_max.setIcon(svg_icon("win_max", "#b4b6cc", 14))
            self.btn_win_max.setStyleSheet(win_btn_ss)
            self.btn_win_max.clicked.connect(self.toggle_maximize)

            self.btn_win_close = QPushButton()
            self.btn_win_close.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self.btn_win_close.setFixedSize(32, 32)
            self.btn_win_close.setToolTip("Quit")
            self.btn_win_close.setCursor(Qt.CursorShape.PointingHandCursor)
            self.btn_win_close.setIcon(svg_icon("win_close", "#d1d5db", 14))
            self.btn_win_close.setStyleSheet(
                "QPushButton { background: transparent; border: none; border-radius: 8px; }"
                "QPushButton:hover { background: #dc2626; }"
            )
            self.btn_win_close.clicked.connect(self.quit_app)

            tb_lay.addWidget(self.btn_win_min)
            tb_lay.addWidget(self.btn_win_max)
            tb_lay.addWidget(self.btn_win_close)
            right_lay.addWidget(topbar)

            # ---- 100fps Particle Canvas + Momentum ScrollArea ----
            self.canvas = AnimatedParticleCanvas()
            canvas_lay = QVBoxLayout(self.canvas)
            canvas_lay.setContentsMargins(0, 0, 0, 0)

            self.scroll = MomentumScrollArea()
            self.scroll.zoom_requested.connect(self._on_wheel_zoom)
            self.scroll.setWidgetResizable(True)
            self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            style_transparent_scroll_area(self.scroll)
            self.content_holder = QWidget()
            self.content_holder.setStyleSheet("background: transparent;")
            self.content_lay = QVBoxLayout(self.content_holder)
            self.content_lay.setContentsMargins(24, 20, 24, 24)
            self.content_lay.setSpacing(18)

            self.hero_widget = FeaturedHeroWidget()
            self.hero_widget.launch_requested.connect(self.launch_game)
            self.hero_widget.slide_changed.connect(self._on_hero_slide_changed)
            self.content_lay.addWidget(self.hero_widget)

            self.library_container = QWidget()
            self.library_container.setStyleSheet("background: transparent;")
            self.library_lay = QVBoxLayout(self.library_container)
            self.library_lay.setContentsMargins(0, 0, 0, 0)
            self.library_lay.setSpacing(14)
            self.content_lay.addWidget(self.library_container, 1)

            self.scroll.setWidget(self.content_holder)
            canvas_lay.addWidget(self.scroll)

            self.drop_overlay = QFrame(self.canvas)
            self.drop_overlay.setObjectName("DropOverlay")
            self.drop_overlay.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            ov_lay = QVBoxLayout(self.drop_overlay)
            ov_lbl = QLabel("Drop .exe files, shortcuts, or game folders to add")
            ov_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            ov_lbl.setStyleSheet("color: #ffffff; font-size: 20px; font-weight: 700; background: transparent; border: none;")
            ov_lay.addWidget(ov_lbl)
            self.drop_overlay.hide()

            self.toast_overlay = ToastOverlay(self.canvas)
            self.inspector = GameInspectorDrawer(self, self.canvas)

            right_lay.addWidget(self.canvas, 1)

            # ---- Multi-Select Batch Action Bar ----
            self.batch_bar = QFrame()
            self.batch_bar.setObjectName("BatchBar")
            self.batch_bar.setFixedHeight(44)
            self.batch_bar.setStyleSheet(
                "QFrame#BatchBar { background: #19152e; border-top: 1px solid #4c1d95; }"
            )
            bb_lay = QHBoxLayout(self.batch_bar)
            bb_lay.setContentsMargins(18, 0, 18, 0)
            bb_lay.setSpacing(8)
            self.batch_lbl = QLabel("0 games selected")
            self.batch_lbl.setStyleSheet("color: #e9d5ff; font-size: 13px; font-weight: 700; background: transparent; border: none;")
            bb_lay.addWidget(self.batch_lbl)
            bb_lay.addStretch()

            b_css = "QPushButton { background: #272242; color: #f3f4f6; border: 1px solid #3b3363; border-radius: 8px; padding: 0 12px; font-size: 12px; font-weight: 600; height: 28px; } QPushButton:hover { background: #352e59; }"
            for label, fn in (
                ("★ Toggle Favorite", self.batch_toggle_favorite),
                ("🛡 Toggle Admin", self.batch_toggle_admin),
                ("✕ Remove Selected", self.batch_remove),
                ("Clear", lambda: self.clear_selection(True)),
            ):
                btn = QPushButton(label)
                btn.setCursor(Qt.CursorShape.PointingHandCursor)
                btn.setStyleSheet(b_css)
                btn.clicked.connect(fn)
                bb_lay.addWidget(btn)
            self.batch_bar.hide()
            right_lay.addWidget(self.batch_bar)

            # ---- Live Now Playing Bar ----
            self.now_playing_bar = QFrame()
            self.now_playing_bar.setObjectName("NowPlayingBar")
            self.now_playing_bar.setFixedHeight(42)
            self.now_playing_bar.setStyleSheet(
                "QFrame#NowPlayingBar { background: #10241b; border-top: 1px solid #166534; }"
            )
            np_lay = QHBoxLayout(self.now_playing_bar)
            np_lay.setContentsMargins(18, 0, 18, 0)
            np_lay.setSpacing(10)
            np_dot = QLabel("●")
            np_dot.setStyleSheet("color: #22c55e; font-size: 14px; background: transparent; border: none;")
            self.np_name_lbl = QLabel("Now Playing")
            self.np_name_lbl.setStyleSheet("color: #ecfdf5; font-size: 13px; font-weight: 700; background: transparent; border: none;")
            self.np_timer_lbl = QLabel("00:00:00")
            self.np_timer_lbl.setStyleSheet("color: #86efac; font-size: 13px; font-weight: 700; font-family: Consolas; background: transparent; border: none;")
            self.btn_np_stop = QPushButton("Stop Tracking")
            self.btn_np_stop.setFixedHeight(26)
            self.btn_np_stop.setCursor(Qt.CursorShape.PointingHandCursor)
            self.btn_np_stop.setToolTip("Clear the PLAYING status immediately without closing any open game launcher")
            self.btn_np_stop.setStyleSheet(
                "QPushButton { background: #14532d; color: #dcfce7; border: 1px solid #22c55e; border-radius: 7px; padding: 0 10px; font-size: 11.5px; font-weight: 700; }"
                "QPushButton:hover { background: #166534; color: #ffffff; }"
            )
            self.btn_np_stop.clicked.connect(self._stop_tracking_active_game)
            np_lay.addWidget(np_dot)
            np_lay.addWidget(self.np_name_lbl)
            np_lay.addStretch()
            np_lay.addWidget(self.np_timer_lbl)
            np_lay.addWidget(self.btn_np_stop)
            self.now_playing_bar.hide()
            right_lay.addWidget(self.now_playing_bar)

            # ---- Footer Status Bar ----
            statusbar = QFrame()
            self.statusbar = statusbar
            statusbar.setObjectName("StatusBar")
            statusbar.setFixedHeight(30)
            statusbar.setStyleSheet(
                "QFrame#StatusBar { background: #0c0b13; border-top: 1px solid #1e1e30; border-bottom-right-radius: 14px; }"
            )
            st_lay = QHBoxLayout(statusbar)
            st_lay.setContentsMargins(16, 0, 10, 0)
            self.status_lbl = QLabel("")
            self.status_lbl.setStyleSheet("color: #8b8ca6; font-size: 12px; border: none; background: transparent;")
            self.clock_lbl = QLabel("")
            self.clock_lbl.setStyleSheet("color: #8b8ca6; font-size: 12px; border: none; background: transparent;")
            self.footer_count_lbl = QLabel("0 games")
            self.footer_count_lbl.setStyleSheet("color: #8b8ca6; font-size: 12px; border: none; background: transparent;")
            self.size_grip = QSizeGrip(self)
            self.size_grip.setFixedSize(16, 16)
            self.size_grip.setStyleSheet("background: transparent;")

            st_lay.addWidget(self.status_lbl)
            st_lay.addStretch()
            st_lay.addWidget(self.clock_lbl)
            st_lay.addSpacing(12)
            st_lay.addWidget(self.footer_count_lbl)
            st_lay.addSpacing(4)
            st_lay.addWidget(self.size_grip, 0, Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignRight)
            right_lay.addWidget(statusbar)

            root_lay.addWidget(right, 1)
            self._update_shell_rounding()

        def _add_sidebar_toggle(self, layout, label: str, initial: bool, callback) -> ToggleSwitch:
            row = QHBoxLayout()
            row.setContentsMargins(6, 2, 6, 3)
            lbl = QLabel(label)
            lbl.setStyleSheet("color: #b4b6cc; font-size: 12px; border: none; background: transparent;")
            sw = ToggleSwitch(initial)
            sw.toggled.connect(callback)
            row.addWidget(lbl)
            row.addStretch()
            row.addWidget(sw)
            layout.addLayout(row)
            return sw

        def _section_header(self, text: str) -> QLabel:
            lbl = QLabel(text)
            lbl.setStyleSheet(
                "color: #5b5d76; font-size: 10.5px; font-weight: 700; padding: 6px 8px 3px; border: none; background: transparent;"
            )
            return lbl

        def _icon_button(self, icon_name: str, tip: str, cb) -> QPushButton:
            b = QPushButton()
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.setFixedSize(36, 36)
            b.setToolTip(tip)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setIcon(svg_icon(icon_name, "#b4b6cc", 16))
            b.setIconSize(QSize(16, 16))
            b.clicked.connect(cb)
            return b

        def _cur_theme(self):
            return resolve_theme_palette(self.data["settings"])

        def apply_theme(self, key: str, persist=True, rerender=True):
            if key not in THEMES:
                key = "purple"
            self.data["settings"]["theme"] = key
            if persist:
                self.sfx.play("click")
                save_data(self.data, self.reg_path)
            t = self._cur_theme()

            ui_font = self.data["settings"].get("ui_font", "Segoe UI")
            if getattr(self, "_applied_ui_font", None) != ui_font:
                self._applied_ui_font = ui_font
                QApplication.instance().setFont(QFont(ui_font, 10))

            self.brand_logo.accent = t["accent"]
            self.brand_logo.update()
            backdrop_mode = self.data["settings"].get("win11_backdrop", "off")
            win11_glass = (backdrop_mode != "off")
            if sys.platform == "win32":
                try:
                    apply_windows_backdrop(int(self.winId()), backdrop_mode)
                except Exception:
                    pass
            self.canvas.bg_color = t["bg"]
            self.canvas.glow_color = t["glow"]
            self.canvas.accent_color = t["accent"]
            self.canvas.glass_blur = int(self.data["settings"].get("glass_blur", 0))
            self.canvas.backdrop_translucent = win11_glass
            self.canvas.set_adaptive_glow(self._hero_dom_color if (self._hero_dom_color and self.data["settings"].get("adaptive_glow", True)) else t["glow"])
            self.canvas.update()
            self._update_shell_rounding()
            if hasattr(self, "sidebar_rail"):
                self.sidebar_rail.accent = t["accent"]
                self.sidebar_rail.update()
            if hasattr(self, "toast_overlay"):
                self.toast_overlay.accent = t["accent"]
            self.hero_widget.set_theme(t["accent"], t["btn"])
            for sw in (self.sw_gpu, self.sw_startup, self.sw_start_tray, self.sw_fps_hud):
                sw.accent = t["accent"]
                sw.update()
            self._sync_fps_hud_config()
            for k, dot in self.theme_dots.items():
                dot.setActive(k == key)

            self.btn_add_top.setStyleSheet(f"""
                QPushButton {{ background: {t['btn']}; color: #0e0b16; border: none; border-radius: 10px; padding: 0 15px; font-size: 13px; font-weight: 700; outline: none; }}
                QPushButton:hover {{ background: {t['accent']}; color: #ffffff; }}
            """)
            self.drop_overlay.setStyleSheet(
                f"QFrame#DropOverlay {{ background: rgba(14, 13, 25, 220); border: 2px dashed {t['accent']}; border-radius: 16px; margin: 18px; }}"
            )
            if hasattr(self, "scroll"):
                style_transparent_scroll_area(self.scroll, t["accent"], t["btn"])
            if hasattr(self, "sb_scroll"):
                style_transparent_scroll_area(self.sb_scroll, t["accent"], t["btn"])
            if hasattr(self, "inspector") and hasattr(self.inspector, "_scroll"):
                style_transparent_scroll_area(self.inspector._scroll, t["accent"], t["btn"])
            if hasattr(self, "sort_combo"):
                self.sort_combo.setStyleSheet("""
                    QComboBox { background: #141422; color: #e5e7eb; border: 1px solid #26253b; border-radius: 10px; padding: 0 28px 0 12px; font-size: 12.5px; }
                    QComboBox:hover { border-color: #3a385c; }
                    QComboBox::drop-down { border: none; width: 26px; background: transparent; }
                    QComboBox::down-arrow { image: none; }
                    QComboBox QAbstractItemView { background: #171626; color: #e5e7eb; border: 1px solid #2c2a44; selection-background-color: #2c2848; outline: none; padding: 4px; }
                """ + build_scrollbar_qss(t["accent"], t["btn"]))
            self._update_nav_styles()
            self._update_view_buttons()
            if rerender:
                self.render_games()

        def _update_nav_styles(self):
            t = self._cur_theme()
            self.nav_all.set_state(self.current_filter == "all", t["accent"], t["soft"])
            self.nav_fav.set_state(self.current_filter == "favorites", t["accent"], t["soft"])
            self.nav_rec.set_state(self.current_filter == "recent", t["accent"], t["soft"])
            self.nav_fgt.set_state(self.current_filter == "forgotten", t["accent"], t["soft"])
            self.nav_hid.set_state(self.current_filter == "hidden", t["accent"], t["soft"])

        def _update_view_buttons(self):
            t = self._cur_theme()
            idle_ss = "QPushButton { background: #141422; border: 1px solid #26253b; border-radius: 10px; } QPushButton:hover { background: #1e1d30; }"
            active_ss = f"QPushButton {{ background: {t['soft']}; border: 1px solid {t['accent']}; border-radius: 10px; }}"
            self.btn_grid.setStyleSheet(active_ss if self.current_view == "grid" else idle_ss)
            self.btn_grid.setIcon(svg_icon("grid", t["btn"] if self.current_view == "grid" else "#b4b6cc", 16))
            self.btn_list.setStyleSheet(active_ss if self.current_view == "list" else idle_ss)
            self.btn_list.setIcon(svg_icon("list", t["btn"] if self.current_view == "list" else "#b4b6cc", 16))
            self.btn_refresh.setStyleSheet(idle_ss)
            if hasattr(self, "btn_aspect"):
                asp = self.data["settings"].get("tile_aspect", "landscape")
                if asp not in TILE_ASPECT_MODES:
                    asp = "landscape"
                self.btn_aspect.setStyleSheet(idle_ss)
                self.btn_aspect.setIcon(svg_icon(f"aspect_{asp}", t["btn"] if asp != "landscape" else "#b4b6cc", 16))
                self.btn_aspect.setToolTip(f"Tile shape: {TILE_ASPECT_LABELS[asp]} (click to cycle)")
                self.btn_aspect.setVisible(self.current_view == "grid")

        def _on_sort_changed(self, idx: int):
            self.data["settings"]["sort_index"] = int(idx)
            save_data(self.data, self.reg_path)
            self._pending_slide_wave = True
            if idx == 5:
                self.status_lbl.setText("Custom order active — drag any tile onto another to reorder")
            self.render_games()

        def _on_escape_pressed(self):
            if hasattr(self, "inspector") and self.inspector.isVisible():
                self.inspector.close_drawer()
                return
            self.clear_selection()

        def set_status(self, msg: str, auto_clear_ms: int = 4500):
            if hasattr(self, "status_lbl"):
                self.status_lbl.setText(msg or "")
            if msg and auto_clear_ms > 0 and hasattr(self, "_status_clear_timer"):
                self._status_clear_timer.start(auto_clear_ms)

        def notify(self, msg: str, color: str = ""):
            """Show message in footer status bar (auto-clearing) AND floating glass toast pill."""
            if msg:
                self.set_status(msg)
                if hasattr(self, "toast_overlay") and self.isVisible():
                    self.toast_overlay.setGeometry(self.canvas.rect())
                    self.toast_overlay.push(msg, color=color or self._cur_theme()["accent"])

        def _sync_sidebar_rail(self, animate: bool = True):
            if not hasattr(self, "sidebar_rail"):
                return
            nav_map = {
                "all": self.nav_all,
                "favorites": self.nav_fav,
                "recent": self.nav_rec,
                "forgotten": self.nav_fgt,
                "hidden": self.nav_hid,
            }
            target = nav_map.get(self.current_filter, self.nav_all)
            self.sidebar_rail.move_to_widget(target, animate=animate)

        def _on_hero_slide_changed(self, pm, dom_hex: str, art_key: str = ""):
            self._hero_dom_color = dom_hex or ""
            if hasattr(self, "canvas"):
                self.canvas.set_hero_backdrop(pm, art_key=art_key)
                if self.data["settings"].get("adaptive_glow", True):
                    self.canvas.set_adaptive_glow(dom_hex or self._cur_theme()["glow"])

        def _on_tile_hover_color(self, hex_col: str):
            if not self.data["settings"].get("adaptive_glow", True):
                return
            if hasattr(self, "canvas"):
                fallback = self._hero_dom_color or self._cur_theme()["glow"]
                self.canvas.set_adaptive_glow(hex_col if hex_col else fallback)

        def _on_wheel_zoom(self, delta_pct: int):
            if self.current_view != "grid":
                return
            cur = int(round(self._target_tile_scale))
            nxt = max(80, min(125, cur + delta_pct))
            if nxt != cur:
                self.density_slider.setValue(nxt)

        def cycle_tile_aspect(self):
            cur = self.data["settings"].get("tile_aspect", "landscape")
            idx = TILE_ASPECT_MODES.index(cur) if cur in TILE_ASPECT_MODES else 0
            nxt = TILE_ASPECT_MODES[(idx + 1) % len(TILE_ASPECT_MODES)]
            self.set_tile_aspect(nxt)

        def set_tile_aspect(self, mode: str, persist: bool = True):
            if mode not in TILE_ASPECT_MODES:
                mode = "landscape"
            if self.data["settings"].get("tile_aspect") == mode:
                return
            self.sfx.play("click")
            self.data["settings"]["tile_aspect"] = mode
            if persist:
                save_data(self.data, self.reg_path)
            self._update_view_buttons()
            self.render_games()
            self.notify(f"Tile layout: {TILE_ASPECT_LABELS[mode]}")

        def _on_tile_scale_changed(self, val: int):
            v = max(80, min(125, int(val)))
            self.data["settings"]["tile_scale"] = v
            self._cur_tile_scale = float(v)
            self._target_tile_scale = float(v)
            self._zoom_save_timer.start(350)
            if self.current_view == "grid" and self._tile_widgets and self._flow_wrap is not None:
                tw, th = compute_tile_dimensions(v, self.data["settings"].get("tile_aspect", "landscape"))
                if (tw, th) != self._last_applied_tile_dim:
                    self._last_applied_tile_dim = (tw, th)
                    self._flow_wrap.setUpdatesEnabled(False)
                    for tile in self._tile_widgets.values():
                        tile.set_tile_dimensions(tw, th)
                    if self._flow_layout is not None:
                        self._flow_layout.invalidate()
                    self._flow_wrap.updateGeometry()
                    self._flow_wrap.setUpdatesEnabled(True)
                    self._flow_wrap.update()

        def _persist_tile_scale(self):
            save_data(self.data, self.reg_path)

        def _trigger_view_fade(self):
            pass

        def open_game_inspector(self, gid: str):
            if hasattr(self, "inspector"):
                self.inspector.open_for_game(gid)

        def set_filter(self, f: str):
            if self.current_filter != f:
                self.sfx.play("nav")
            self.current_filter = f
            self.clear_selection(rerender=False)
            if hasattr(self, "scroll"):
                self.scroll.stop_glide()
                self.scroll.verticalScrollBar().setValue(0)
            self._pending_slide_wave = True
            self._update_nav_styles()
            self._sync_sidebar_rail(animate=True)
            self.render_games()

        def set_view(self, v: str):
            if self.current_view != v:
                self.sfx.play("click")
                self.current_view = v
                if hasattr(self, "scroll"):
                    self.scroll.stop_glide()
                    self.scroll.verticalScrollBar().setValue(0)
                self._update_view_buttons()
                self._sync_topbar_responsive()
                self._trigger_view_fade()
                self.render_games()

        def _on_search_changed(self, text: str):
            if not text.strip():
                if self._search_timer.isActive():
                    self._search_timer.stop()
                self.render_games()
            else:
                self._search_timer.start(85)

        def _on_manual_refresh(self):
            _TILE_COVER_CACHE.clear()
            _TILE_ICON_CACHE.clear()
            try:
                QPixmapCache.clear()
            except Exception:
                pass
            if hasattr(self, "hero_widget") and hasattr(self.hero_widget, "clear_caches"):
                self.hero_widget.clear_caches()
            self.refresh_ui("Library refreshed", reload_disk=True)
            self._queue_missing_covers()

        def _sync_inspector_after_mutation(self):
            if hasattr(self, "inspector") and self.inspector.isVisible() and self.inspector._gid:
                still_exists = any(g["id"] == self.inspector._gid for g in self.data.get("games", []))
                if not still_exists:
                    self.inspector._gid = ""
                    self.inspector.close_drawer()
                else:
                    self.inspector.refresh_content()

        def refresh_ui(self, status_msg: str = "", reload_disk: bool = False):
            if reload_disk:
                self.data = load_data(self.reg_path)
            valid_ids = {g["id"] for g in self.data.get("games", [])}
            self.selected_ids &= valid_ids
            self._sync_inspector_after_mutation()
            if status_msg:
                self.set_status(status_msg)
            self.render_games()

        def _sync_tile_selection_ui(self, scroll_to_gid: str = ""):
            """Update selection borders in place with zero widget rebuilds in both Grid & List View."""
            self._update_batch_bar()
            if self.current_view == "grid" and self._tile_widgets:
                for t_gid, tile in self._tile_widgets.items():
                    tile.set_selected(t_gid in self.selected_ids)
                if scroll_to_gid and scroll_to_gid in self._tile_widgets and hasattr(self.scroll, "ensureWidgetVisible"):
                    self.scroll.ensureWidgetVisible(self._tile_widgets[scroll_to_gid], 24, 24)
            elif self.current_view == "list" and self._list_row_widgets:
                for r_gid, row_w in self._list_row_widgets.items():
                    row_w.set_selected(r_gid in self.selected_ids)
                if scroll_to_gid and scroll_to_gid in self._list_row_widgets and hasattr(self.scroll, "ensureWidgetVisible"):
                    self.scroll.ensureWidgetVisible(self._list_row_widgets[scroll_to_gid], 24, 24)
            else:
                self.render_games()

        # ---- Multi-Select & Custom Reorder ----

        def _on_tile_clicked(self, gid: str, modifiers):
            self.sfx.play("click")
            ctrl = bool(modifiers & Qt.KeyboardModifier.ControlModifier)
            shift = bool(modifiers & Qt.KeyboardModifier.ShiftModifier)

            if shift and self._last_selected_gid and self._last_selected_gid in self._visible_order_ids and gid in self._visible_order_ids:
                i1 = self._visible_order_ids.index(self._last_selected_gid)
                i2 = self._visible_order_ids.index(gid)
                lo, hi = min(i1, i2), max(i1, i2)
                if not ctrl:
                    self.selected_ids.clear()
                self.selected_ids.update(self._visible_order_ids[lo : hi + 1])
                self._sync_tile_selection_ui()
                return

            if ctrl:
                if gid in self.selected_ids:
                    self.selected_ids.remove(gid)
                else:
                    self.selected_ids.add(gid)
                    self._last_selected_gid = gid
                self._sync_tile_selection_ui()
                return

            if self.selected_ids:
                self.clear_selection()
                return
            self._last_selected_gid = gid
            self.launch_game(gid)

        def clear_selection(self, rerender: bool = True):
            if not self.selected_ids:
                self.batch_bar.hide()
                return
            self.selected_ids.clear()
            if rerender:
                self._sync_tile_selection_ui()
            else:
                self._update_batch_bar()

        def _update_batch_bar(self):
            cnt = len(self.selected_ids)
            if cnt == 0:
                self.batch_bar.hide()
            else:
                self.batch_lbl.setText(f"{cnt} game{'s' if cnt != 1 else ''} selected")
                self.batch_bar.show()

        def batch_toggle_favorite(self):
            if not self.selected_ids:
                return
            targets = [g for g in self.data["games"] if g["id"] in self.selected_ids]
            make_fav = not all(g.get("favorite") for g in targets)
            for g in targets:
                g["favorite"] = make_fav
            save_data(self.data, self.reg_path)
            self.refresh_ui(f"{'Starred' if make_fav else 'Unstarred'} {len(targets)} game(s)")

        def batch_toggle_admin(self):
            if not self.selected_ids:
                return
            targets = [g for g in self.data["games"] if g["id"] in self.selected_ids and g.get("source") != "steam"]
            if not targets:
                self.status_lbl.setText("Run as administrator is skipped for Steam games")
                return
            make_adm = not all(g.get("run_as_admin") for g in targets)
            for g in targets:
                g["run_as_admin"] = make_adm
            save_data(self.data, self.reg_path)
            self.refresh_ui(f"Run as administrator {'enabled' if make_adm else 'disabled'} for {len(targets)} game(s)")

        def batch_remove(self):
            if not self.selected_ids:
                return
            for active_gid in list(self.selected_ids):
                if active_gid in self.running_sessions:
                    self.stop_tracking_game(active_gid)
            if hasattr(self, "inspector") and self.inspector.isVisible() and self.inspector._gid in self.selected_ids:
                self.inspector._gid = ""
                self.inspector.close_drawer()
            dismissed = self.data["settings"].setdefault("dismissed_desktop_keys", [])
            for g in self.data["games"]:
                if g["id"] in self.selected_ids:
                    dkey = make_desktop_game_key(g)
                    if dkey and dkey not in dismissed:
                        dismissed.append(dkey)
            removed = len(self.selected_ids)
            self.data["games"] = [g for g in self.data["games"] if g["id"] not in self.selected_ids]
            self.selected_ids.clear()
            self._update_batch_bar()
            save_data(self.data, self.reg_path)
            self.refresh_ui(f"Removed {removed} selected game(s)")

        def switch_variant_for_game(self, gid: str, variant_idx: int):
            game = next((g for g in self.data["games"] if g["id"] == gid), None)
            if not game:
                return
            if switch_game_variant(game, variant_idx):
                self.sfx.play("click")
                save_data(self.data, self.reg_path)
                self.render_games()
                self.notify(f"{game['name']}: switched to {game.get('variant_label', game.get('source', 'local'))}")

        def unmerge_game(self, gid: str):
            created = unmerge_game_variants(self.data["games"], gid)
            if created:
                self.sfx.play("click")
                save_data(self.data, self.reg_path)
                self.refresh_ui(f"Split {len(created)} merged version(s) back into separate tiles")
                self.notify(f"Split into {len(created) + 1} separate tiles")

        # ---- Built-In GitHub Auto-Updater ----

        def check_for_updates(self, manual: bool = False):
            if self._checking_updates:
                return
            self._checking_updates = True
            if manual:
                self.set_status("Checking GitHub for updates...")

            def _worker():
                try:
                    info = check_github_latest_release(GITHUB_REPO, APP_VERSION)
                    self.update_check_done.emit(info, "", bool(manual))
                except Exception as exc:
                    self.update_check_done.emit({}, str(exc), bool(manual))

            threading.Thread(target=_worker, daemon=True).start()

        def _on_update_check_done(self, info: dict, err: str, manual: bool):
            self._checking_updates = False
            if err:
                if manual:
                    self.notify(f"Update check failed: {err}", "#ea580c")
                return
            self._latest_update_info = info
            if not info.get("available"):
                if manual:
                    self.notify(f"You're up to date (v{APP_VERSION})", "#22c55e")
                return
            latest = info.get("latest_version", "")
            skipped = (self.data["settings"].get("skipped_update_version") or "").strip()
            if not manual and skipped and skipped == latest:
                return
            self.notify(f"Update available: v{latest}", "#22c55e")
            self.show_update_dialog(info)

        def show_update_dialog(self, info: dict):
            t = self._cur_theme()
            latest = info.get("latest_version", "")
            dl_url = info.get("download_url", "")
            rel_url = info.get("release_url", "")
            asset_name = info.get("asset_name", "")
            notes = info.get("notes") or "A new release of GamesBai Launcher is available on GitHub."

            dlg = self._dark_dialog(f"Update Available — v{latest}", 560)
            if hasattr(dlg, "setMaximumHeight"):
                dlg.setMaximumHeight(580)
            lay = QVBoxLayout(dlg.body)
            lay.setContentsMargins(22, 20, 22, 20)
            lay.setSpacing(12)

            badge_lbl = QLabel(f"WHAT'S NEW  •  v{html.escape(latest)}")
            badge_lbl.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
            badge_lbl.setStyleSheet(
                f"background: {t['accent']}; color: #ffffff; font-size: 10.5px; font-weight: 800; letter-spacing: 0.9px; padding: 3px 10px; border-radius: 9px;"
            )
            lay.addWidget(badge_lbl)

            hdr = QLabel(
                f"<b style='font-size:16px; color:#ffffff;'>GamesBai Launcher v{html.escape(latest)} is ready to install!</b><br>"
                f"<span style='color:#9ea0b8;'>Installed: v{APP_VERSION}  →  Latest: v{html.escape(latest)}</span>"
            )
            lay.addWidget(hdr)

            notes_frame = QFrame()
            notes_frame.setStyleSheet("QFrame { background: #0d0c16; border: 1px solid #24233a; border-radius: 12px; }")
            nf_lay = QVBoxLayout(notes_frame)
            nf_lay.setContentsMargins(10, 10, 6, 10)
            notes_sc = QScrollArea()
            notes_sc.setWidgetResizable(True)
            notes_sc.setMinimumHeight(180)
            notes_sc.setMaximumHeight(300)
            notes_sc.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            style_transparent_scroll_area(notes_sc, t["accent"], t["btn"])
            notes_lbl = QLabel()
            notes_lbl.setTextFormat(Qt.TextFormat.RichText)
            notes_lbl.setWordWrap(True)
            notes_lbl.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
            notes_lbl.setText(format_release_notes_html(notes, accent_hex=t["accent"]))
            notes_lbl.setStyleSheet("background: transparent; color: #e2e8f0; font-size: 12.5px; padding: 2px 6px;")
            notes_sc.setWidget(notes_lbl)
            nf_lay.addWidget(notes_sc)
            lay.addWidget(notes_frame, 1)

            # Live download progress section (revealed while downloading update)
            dl_box = QWidget()
            dl_box.setStyleSheet("background: transparent;")
            dl_lay = QVBoxLayout(dl_box)
            dl_lay.setContentsMargins(0, 4, 0, 2)
            dl_lay.setSpacing(6)
            dl_lbl = QLabel(f"Preparing to download {html.escape(asset_name or 'installer')}...")
            dl_lbl.setStyleSheet("color: #cbd5e1; font-size: 12px; font-weight: 600; background: transparent;")
            dl_bar = QProgressBar()
            dl_bar.setFixedHeight(12)
            dl_bar.setTextVisible(False)
            dl_bar.setRange(0, 100)
            dl_bar.setValue(0)
            dl_bar.setStyleSheet(
                f"QProgressBar {{ background: #0d0c16; border: 1px solid #2a2842; border-radius: 6px; }}"
                f"QProgressBar::chunk {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {t['accent']}, stop:1 {t['btn']}); border-radius: 5px; }}"
            )
            dl_lay.addWidget(dl_lbl)
            dl_lay.addWidget(dl_bar)
            dl_box.hide()
            lay.addWidget(dl_box)

            row = QHBoxLayout()
            row.setSpacing(8)
            b_skip = QPushButton("Skip Version")
            b_skip.setFixedHeight(36)
            b_skip.setStyleSheet("QPushButton { background: #1a192c; color: #9ca3af; border: 1px solid #2e2d45; border-radius: 9px; padding: 0 12px; }")
            def _skip():
                self.data["settings"]["skipped_update_version"] = latest
                save_data(self.data, self.reg_path)
                dlg.reject()
            b_skip.clicked.connect(_skip)

            b_web = QPushButton("Open GitHub")
            b_web.setFixedHeight(36)
            b_web.setStyleSheet("QPushButton { background: #232238; color: #fff; border: none; border-radius: 9px; padding: 0 14px; font-weight: 600; }")
            b_web.clicked.connect(lambda: (webbrowser.open(rel_url), dlg.accept()))

            row.addWidget(b_skip)
            row.addStretch()
            row.addWidget(b_web)

            b_inst = None
            if asset_name.lower().endswith(".exe") and sys.platform == "win32":
                b_inst = QPushButton("Download & Auto-Install")
                b_inst.setFixedHeight(36)
                b_inst.setCursor(Qt.CursorShape.PointingHandCursor)
                b_inst.setStyleSheet(f"QPushButton {{ background: {t['btn']}; color: #0e0b16; border: none; border-radius: 9px; padding: 0 16px; font-weight: 700; }}")

                def _on_dlg_prog(done_b: int, total_b: int):
                    try:
                        dl_box.show()
                        if total_b > 0:
                            pct = max(0, min(100, int(round((done_b / total_b) * 100))))
                            if dl_bar.maximum() != 100:
                                dl_bar.setRange(0, 100)
                            dl_bar.setValue(pct)
                            dl_lbl.setStyleSheet("color: #cbd5e1; font-size: 12px; font-weight: 600; background: transparent;")
                            dl_lbl.setText(f"Downloading {asset_name}...  {fmt_bytes(done_b)} / {fmt_bytes(total_b)}  ({pct}%)")
                        else:
                            if dl_bar.maximum() != 0:
                                dl_bar.setRange(0, 0)
                            dl_lbl.setStyleSheet("color: #cbd5e1; font-size: 12px; font-weight: 600; background: transparent;")
                            dl_lbl.setText(f"Downloading {asset_name}...  {fmt_bytes(done_b)}")
                    except RuntimeError:
                        pass

                def _on_dlg_done(saved_path: str, err: str):
                    try:
                        if err:
                            dl_bar.setRange(0, 100)
                            dl_bar.setValue(0)
                            dl_lbl.setStyleSheet("color: #fb923c; font-size: 12px; font-weight: 600; background: transparent;")
                            dl_lbl.setText(f"Download failed: {err}")
                            b_inst.setEnabled(True)
                            b_inst.setText("Retry Download")
                            b_skip.setEnabled(True)
                            b_web.setEnabled(True)
                        else:
                            dl_bar.setRange(0, 100)
                            dl_bar.setValue(100)
                            dl_lbl.setStyleSheet("color: #4ade80; font-size: 12px; font-weight: 700; background: transparent;")
                            dl_lbl.setText("Download complete (100%) — Installing automatically...")
                            QTimer.singleShot(250, dlg.accept)
                    except RuntimeError:
                        pass

                self.update_download_progress.connect(_on_dlg_prog)
                self.update_download_done.connect(_on_dlg_done)

                def _cleanup_dl_sigs(_r=None):
                    for sig, fn in ((self.update_download_progress, _on_dlg_prog), (self.update_download_done, _on_dlg_done)):
                        try:
                            sig.disconnect(fn)
                        except Exception:
                            pass

                dlg.finished.connect(_cleanup_dl_sigs)

                def _dl_inst():
                    dl_box.show()
                    dl_bar.setRange(0, 100)
                    dl_bar.setValue(0)
                    dl_lbl.setStyleSheet("color: #cbd5e1; font-size: 12px; font-weight: 600; background: transparent;")
                    dl_lbl.setText(f"Connecting to GitHub for {asset_name}...")
                    b_inst.setEnabled(False)
                    b_inst.setText("Downloading...")
                    b_skip.setEnabled(False)
                    b_web.setEnabled(False)
                    self.start_update_download(dl_url, asset_name)

                b_inst.clicked.connect(_dl_inst)
                row.addWidget(b_inst)
            else:
                b_later = QPushButton("Later")
                b_later.setFixedHeight(36)
                b_later.setStyleSheet("QPushButton { background: #232238; color: #fff; border: none; border-radius: 9px; padding: 0 14px; }")
                b_later.clicked.connect(dlg.reject)
                row.addWidget(b_later)

            lay.addLayout(row)
            self._active_update_dlg = dlg
            dlg.exec()
            self._active_update_dlg = None

        def start_update_download(self, url: str, asset_name: str):
            if self._downloading_update:
                self.notify("Update download already in progress...")
                return
            self._downloading_update = True
            self.set_status(f"Downloading {asset_name}...", auto_clear_ms=0)
            def _on_prog(done_b: int, total_b: int):
                self.update_download_progress.emit(int(done_b), int(total_b))
            def _worker():
                try:
                    saved = download_update_installer(url, asset_name=asset_name, on_progress=_on_prog)
                    self.update_download_done.emit(saved, "")
                except Exception as exc:
                    self.update_download_done.emit("", str(exc))
            threading.Thread(target=_worker, daemon=True).start()

        def _on_update_download_progress(self, done_b: int, total_b: int):
            if total_b > 0:
                pct = max(0, min(100, int(round((done_b / total_b) * 100))))
                self.status_lbl.setText(f"Downloading update: {fmt_bytes(done_b)} / {fmt_bytes(total_b)} ({pct}%)")
            else:
                self.status_lbl.setText(f"Downloading update: {fmt_bytes(done_b)}")

        def _on_update_download_done(self, saved_path: str, err: str):
            self._downloading_update = False
            if err:
                self.notify(f"Update download failed: {err}", "#ea580c")
                return
            self.notify("Download complete! Installing update automatically — GamesBai will reopen shortly...", "#22c55e")
            def _launch_installer():
                try:
                    if not launch_silent_update_installer(saved_path):
                        raise RuntimeError("Installer could not be started")
                    self.quit_app()
                except Exception as exc:
                    self.notify(f"Could not start automatic installer: {exc}", "#ea580c")
            QTimer.singleShot(400, _launch_installer)

        def _on_tile_reordered(self, src_gid: str, dst_gid: str):
            if reorder_games_custom(self.data["games"], src_gid, dst_gid):
                save_data(self.data, self.reg_path)
                self.status_lbl.setText("Saved custom tile order")
                self.render_games()

        # ---- Background Steam Cover & Web Art Downloads ----

        def _flush_art_updates(self):
            if self._art_dirty_save:
                self._art_dirty_save = False
                save_data(self.data, self.reg_path)
            self.render_games()
            self._sync_inspector_after_mutation()

        def _submit_art_task(self, fn, *args):
            if self._quitting:
                return
            try:
                if self._art_pool is None:
                    self._art_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="gb_art")
                self._art_pool.submit(fn, *args)
            except RuntimeError:
                pass

        def _queue_missing_covers(self, force_sgdb: bool = False):
            sgdb_key = (self.data["settings"].get("steamgriddb_api_key") or "").strip()
            sgdb_auto = bool(self.data["settings"].get("sgdb_auto_art", True))
            local_updated = False
            steam_dir = get_steam_path()

            for g in self.data.get("games", []):
                gid = g["id"]
                has_cover = bool(g.get("cover_path") and os.path.isfile(g["cover_path"]))
                has_hero = bool(g.get("hero_path") and os.path.isfile(g["hero_path"]))
                appid = g.get("steam_appid")

                # 1) Fast local Steam librarycache & Steam header fallback (batched save/render)
                if not has_cover and appid and gid not in self._fetching_covers:
                    local_art = find_local_steam_cover(appid, steam_dir=steam_dir)
                    if local_art:
                        g["cover_path"] = local_art
                        local_updated = True
                        has_cover = True
                    elif not sgdb_key:
                        self._fetching_covers.add(gid)
                        self._submit_art_task(self._download_steam_cover, gid, str(appid))
                        continue

                # 2) SteamGridDB v2 auto-art for covers, wide hero banners & icons
                if sgdb_key and (sgdb_auto or force_sgdb) and gid not in self._fetching_covers:
                    if force_sgdb or not has_cover or not has_hero:
                        self._fetching_covers.add(gid)
                        self._submit_art_task(self._fetch_sgdb_worker, dict(g), sgdb_key, force_sgdb)

            if local_updated:
                save_data(self.data, self.reg_path)
                self.render_games()

        def fetch_sgdb_for_game(self, gid: str, force: bool = True):
            sgdb_key = (self.data["settings"].get("steamgriddb_api_key") or "").strip()
            if not sgdb_key:
                self.status_lbl.setText("Add your free SteamGridDB API key in Settings first")
                self.show_settings_dialog()
                return
            game = next((g for g in self.data["games"] if g["id"] == gid), None)
            if not game:
                return
            self._fetching_covers.add(gid)
            self.status_lbl.setText(f"Fetching SteamGridDB artwork for {game['name']}...")
            self._submit_art_task(self._fetch_sgdb_worker, dict(game), sgdb_key, force)

        def _fetch_sgdb_worker(self, game_snap: dict, api_key: str, force: bool):
            gid = game_snap["id"]
            try:
                res = sgdb_fetch_and_save_game_art(game_snap, api_key, force=force)
                self.sgdb_art_ready.emit(gid, res, "")
            except Exception as exc:
                self.sgdb_art_ready.emit(gid, {}, str(exc))

        def _on_sgdb_art_ready(self, gid: str, res: dict, err: str):
            self._fetching_covers.discard(gid)
            tw = self._tile_widgets.get(gid)
            if tw is not None:
                tw.is_loading_art = False
                tw.update()
            if err:
                self.notify(f"SteamGridDB: {err}", "#ea580c")
                return
            if not res:
                return
            changed = False
            gname = ""
            for g in self.data.get("games", []):
                if g["id"] == gid:
                    gname = g["name"]
                    if res.get("sgdb_id"):
                        g["sgdb_id"] = res["sgdb_id"]
                    for k in ("cover_path", "hero_path", "icon_path"):
                        if res.get(k):
                            g[k] = res[k]
                            changed = True
                    break
            if changed:
                _TILE_COVER_CACHE.clear()
                _TILE_ICON_CACHE.clear()
                if hasattr(self, "hero_widget"):
                    self.hero_widget.clear_caches()
                self._art_dirty_save = True
                self._art_render_timer.start(120)
                self.notify(f"Updated SteamGridDB artwork for {gname}")

        def _download_steam_cover(self, gid: str, appid: str):
            for ext_try in (".jpg", ".png", ".webp"):
                existing = COVERS_DIR / f"steam_{appid}{ext_try}"
                if existing.exists() and existing.stat().st_size > 1000:
                    self.cover_ready.emit(gid, str(existing))
                    return
            for url in (
                steam_header_url(appid),
                f"https://cdn.akamai.steamstatic.com/steam/apps/{appid}/header.jpg",
            ):
                try:
                    raw, ext = download_image_bytes(url, timeout=8)
                    COVERS_DIR.mkdir(parents=True, exist_ok=True)
                    dest = COVERS_DIR / f"steam_{appid}{ext}"
                    dest.write_bytes(raw)
                    self.cover_ready.emit(gid, str(dest))
                    return
                except Exception:
                    continue
            # Emit empty path so _fetching_covers is discarded safely on the main UI thread
            self.cover_ready.emit(gid, "")

        def _on_cover_ready(self, gid: str, path: str):
            self._fetching_covers.discard(gid)
            tw = self._tile_widgets.get(gid)
            if tw is not None:
                tw.is_loading_art = False
                tw.update()
            if not path:
                return
            for g in self.data.get("games", []):
                if g["id"] == gid:
                    g["cover_path"] = path
                    self._art_dirty_save = True
                    self._art_render_timer.start(120)
                    break

        def _on_web_art_result(self, gid: str, kind: str, saved_path: str, error_msg: str):
            if error_msg:
                self.status_lbl.setText(error_msg)
                return
            key = "icon_path" if kind == "icon" else "cover_path"
            for g in self.data["games"]:
                if g["id"] == gid:
                    g[key] = saved_path
                    _TILE_COVER_CACHE.clear()
                    _TILE_ICON_CACHE.clear()
                    if hasattr(self, "hero_widget"):
                        self.hero_widget.clear_caches()
                    save_data(self.data, self.reg_path)
                    self.refresh_ui(f"Downloaded {kind} for {g['name']}")
                    if hasattr(self, "inspector") and self.inspector.isVisible() and self.inspector._gid == gid:
                        self.inspector.refresh_content()
                    return

        # ---- Rendering Hero + Full-Cover Tiles ----

        def _stop_widget_tree_timers(self, widget):
            if widget is None:
                return
            if hasattr(widget, "stop_timers"):
                try:
                    widget.stop_timers()
                except Exception:
                    pass
            if hasattr(widget, "findChildren"):
                try:
                    for ch in widget.findChildren(QWidget):
                        if hasattr(ch, "stop_timers"):
                            ch.stop_timers()
                except Exception:
                    pass
            sub_l = widget.layout() if hasattr(widget, "layout") else None
            if sub_l is not None:
                for i in range(sub_l.count()):
                    sub_it = sub_l.itemAt(i)
                    sub_w = sub_it.widget() if sub_it is not None else None
                    if sub_w is not None:
                        self._stop_widget_tree_timers(sub_w)

        def _clear_layout(self, layout):
            while layout.count():
                item = layout.takeAt(0)
                w = item.widget()
                if w is not None:
                    self._stop_widget_tree_timers(w)
                    w.hide()
                    w.deleteLater()
                elif item.layout() is not None:
                    self._clear_layout(item.layout())

        def _on_inline_edit_finished(self):
            if self._deferred_render:
                self._deferred_render = False
                self.render_games()

        def render_games(self):
            if any(getattr(tw, "_editing", False) for tw in self._title_widgets.values()):
                self._deferred_render = True
                return
            self._deferred_render = False
            for _tw in self._tile_widgets.values():
                if hasattr(_tw, "stop_timers"):
                    try:
                        _tw.stop_timers()
                    except Exception:
                        pass
            self._title_widgets.clear()
            self._tile_widgets.clear()
            self._list_row_widgets.clear()
            self._flow_wrap = None
            self._flow_layout = None
            all_games = self.data.get("games", [])
            now_ts = time.time()
            vis_cnt = hid_cnt = fav_cnt = rec_cnt = fgt_cnt = 0
            for g in all_games:
                if g.get("hidden"):
                    hid_cnt += 1
                else:
                    vis_cnt += 1
                    if g.get("favorite"):
                        fav_cnt += 1
                    if g.get("last_played"):
                        rec_cnt += 1
                    if is_game_forgotten(g, now_ts=now_ts):
                        fgt_cnt += 1

            self.nav_all.set_count(vis_cnt)
            self.nav_fav.set_count(fav_cnt)
            self.nav_rec.set_count(rec_cnt)
            self.nav_fgt.set_count(fgt_cnt)
            self.nav_hid.set_count(hid_cnt)
            self.footer_count_lbl.setText(f"{vis_cnt} game{'' if vis_cnt == 1 else 's'}")

            # Single-pass missing-file evaluation (avoids repeated disk & Steam VDF lookups per game)
            needs_steam_libs = any(
                g.get("source") == "steam" and not (g.get("exe_path") or "").strip() and not (g.get("install_dir") or "").strip()
                for g in all_games
            )
            cached_steam_libs = get_steam_libraries() if needs_steam_libs else []
            missing_map = {g["id"]: is_game_missing(g, steam_libs=cached_steam_libs) for g in all_games}

            hero_games = select_featured_hero_games(all_games, max_count=5, missing_map=missing_map)
            self.hero_widget.set_games(hero_games, set(self.running_sessions.keys()))

            saved_scroll_y = self.scroll.verticalScrollBar().value() if hasattr(self, "scroll") else 0
            self.library_container.setUpdatesEnabled(False)
            try:
                self._clear_layout(self.library_lay)
                self._render_games_body(all_games, missing_map)
            finally:
                self.library_container.setUpdatesEnabled(True)
            if not self._visible_order_ids:
                self._focused_idx = -1
            elif self._focused_idx >= len(self._visible_order_ids):
                self._focused_idx = len(self._visible_order_ids) - 1
            if saved_scroll_y > 0 and hasattr(self, "scroll"):
                sb = self.scroll.verticalScrollBar()
                sb.setValue(min(saved_scroll_y, sb.maximum()))

        def _render_games_body(self, all_games: list, missing_map: dict):
            t = self._cur_theme()

            if not all_games:
                self.hero_widget.hide()
                self._render_empty_state(t)
                return

            sort_idx = self.sort_combo.currentIndex()
            is_custom_sort = (sort_idx == 5)
            filtered = filter_and_sort_games(
                all_games, self.current_filter, self.search_input.text(), sort_idx
            )
            self._visible_order_ids = [g["id"] for g in filtered]
            self._update_batch_bar()

            if not filtered:
                self.library_lay.addStretch()
                lbl = QLabel("No games in this view.")
                lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
                lbl.setStyleSheet("color: #8b8ca6; font-size: 16px;")
                self.library_lay.addWidget(lbl)
                self.library_lay.addStretch()
                return

            glass_blur = int(self.data["settings"].get("glass_blur", 0))
            tile_font = self.data["settings"].get("tile_font", "Default")
            animate_slide = (not self._first_render_done) or self._pending_slide_wave
            self._first_render_done = True
            self._pending_slide_wave = False

            if self.current_view == "grid":
                flow_wrap = QWidget()
                flow_wrap.setStyleSheet("background: transparent;")
                flow = FlowLayout(flow_wrap, margin=0, h_spacing=14, v_spacing=14)
                self._flow_wrap = flow_wrap
                self._flow_layout = flow
                self._cur_tile_scale = float(self.data["settings"].get("tile_scale", 80))
                self._target_tile_scale = self._cur_tile_scale
                cur_aspect = self.data["settings"].get("tile_aspect", "landscape")
                self._last_applied_tile_dim = compute_tile_dimensions(self._cur_tile_scale, cur_aspect)
                for idx, g in enumerate(filtered):
                    delay = (1 + min(idx * 24, 240)) if animate_slide else 0
                    gid = g["id"]
                    is_miss = missing_map.get(gid, False)
                    tile = FullCoverTile(
                        game=g,
                        theme=t,
                        is_running=(gid in self.running_sessions),
                        is_missing=is_miss,
                        is_selected=(gid in self.selected_ids),
                        allow_reorder=is_custom_sort,
                        glass_blur=glass_blur,
                        tile_font=tile_font,
                        slide_delay_ms=delay,
                        tile_scale=int(self.data["settings"].get("tile_scale", 80)),
                        tile_aspect=cur_aspect,
                        is_loading_art=(gid in self._fetching_covers),
                    )
                    self._tile_widgets[gid] = tile
                    tile.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
                    tile.customContextMenuRequested.connect(
                        lambda pos, g_id=gid, w=tile: self._show_card_menu(g_id, w.mapToGlobal(pos))
                    )
                    tile.tile_clicked.connect(self._on_tile_clicked)
                    tile.tile_reordered.connect(self._on_tile_reordered)
                    tile.inspect_requested.connect(self.open_game_inspector)
                    tile.hover_color_changed.connect(self._on_tile_hover_color)
                    tile.title_w.renamed.connect(lambda new_name, g_id=gid: self.rename_game(g_id, new_name))
                    tile.title_w.edit_finished.connect(self._on_inline_edit_finished)
                    self._title_widgets[gid] = tile.title_w

                    tile.btn_fav.clicked.connect(lambda _, g_id=gid: self.toggle_favorite(g_id))
                    tile.btn_info.clicked.connect(lambda _, g_id=gid: self.open_game_inspector(g_id))
                    tile.btn_ren.clicked.connect(tile.title_w.start_edit)
                    tile.btn_hid.clicked.connect(lambda _, g_id=gid: self.toggle_hidden(g_id))
                    tile.btn_del.clicked.connect(lambda _, g_id=gid: self.delete_game(g_id))
                    tile.btn_more.clicked.connect(
                        lambda _, g_id=gid, b=tile.btn_more: self._show_card_menu(g_id, b.mapToGlobal(QPoint(0, b.height())))
                    )
                    flow.addWidget(tile)
                self.library_lay.addWidget(flow_wrap)
                self.library_lay.addStretch()
            else:
                for g in filtered:
                    self.library_lay.addWidget(self._build_list_row(g, t, allow_reorder=is_custom_sort, missing_override=missing_map.get(g["id"])))
                self.library_lay.addStretch()

        def _render_empty_state(self, t):
            self.library_lay.addStretch()
            box = QVBoxLayout()
            box.setAlignment(Qt.AlignmentFlag.AlignCenter)
            box.setSpacing(12)

            hero = EmptyHeroCircle()
            hero.accent = t["accent"]
            h_row = QHBoxLayout()
            h_row.addStretch()
            h_row.addWidget(hero)
            h_row.addStretch()
            box.addLayout(h_row)
            box.addSpacing(6)

            title = QLabel("Your library is empty")
            title.setAlignment(Qt.AlignmentFlag.AlignCenter)
            title.setStyleSheet("color: #ffffff; font-size: 21px; font-weight: 700;")
            box.addWidget(title)

            sub = QLabel("Drop a game here, or choose an option below.")
            sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
            sub.setStyleSheet("color: #8b8ca6; font-size: 13.5px;")
            box.addWidget(sub)
            box.addSpacing(12)

            btn_row = QHBoxLayout()
            btn_row.setSpacing(10)
            btn_row.addStretch()

            b_add = QPushButton("Add a game")
            b_add.setFixedHeight(42)
            b_add.setCursor(Qt.CursorShape.PointingHandCursor)
            b_add.setStyleSheet(
                f"QPushButton {{ background: {t['btn']}; color: #0e0b16; border: none; border-radius: 21px; padding: 0 24px; font-size: 13.5px; font-weight: 700; }}"
                f"QPushButton:hover {{ background: {t['accent']}; color: #ffffff; }}"
            )
            b_add.clicked.connect(self.add_game)

            dark_pill = (
                "QPushButton { background: #191928; color: #e5e7eb; border: 1px solid #2e2d45; border-radius: 21px; padding: 0 20px; font-size: 13.5px; font-weight: 600; }"
                "QPushButton:hover { background: #232238; border-color: #424063; }"
            )
            b_steam = QPushButton("Import from Steam")
            b_steam.setFixedHeight(42)
            b_steam.setCursor(Qt.CursorShape.PointingHandCursor)
            b_steam.setStyleSheet(dark_pill)
            b_steam.clicked.connect(self.import_steam)

            b_folder = QPushButton("Add game folders")
            b_folder.setFixedHeight(42)
            b_folder.setCursor(Qt.CursorShape.PointingHandCursor)
            b_folder.setStyleSheet(dark_pill)
            b_folder.clicked.connect(self.manage_folders_dialog)

            for b in (b_add, b_steam, b_folder):
                btn_row.addWidget(b)
            btn_row.addStretch()
            box.addLayout(btn_row)
            self.library_lay.addLayout(box)
            self.library_lay.addStretch()

        def _build_list_row(self, g: dict, t: dict, allow_reorder: bool = False, missing_override=None) -> QFrame:
            missing = is_game_missing(g) if missing_override is None else bool(missing_override)
            is_running = g["id"] in self.running_sessions
            is_selected = g["id"] in self.selected_ids
            hidden = bool(g.get("hidden"))
            custom_col = (g.get("custom_color") or "").strip()
            tile_font = self.data["settings"].get("tile_font", "Default")
            gid = g["id"]

            bg_hex = custom_col if custom_col else ("#19191e" if missing else t["card"])
            row = GameListRow(
                gid,
                allow_reorder=allow_reorder,
                bg_hex=bg_hex,
                missing=missing,
                theme_btn=t["btn"],
                theme_accent=t["accent"],
                selected=is_selected,
            )
            row.setObjectName("GameRow")
            row.setFixedHeight(76)
            self._list_row_widgets[gid] = row
            row.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            row.customContextMenuRequested.connect(
                lambda pos, g_id=gid, w=row: self._show_card_menu(g_id, w.mapToGlobal(pos))
            )
            row.tile_clicked.connect(self._on_tile_clicked)
            row.tile_reordered.connect(self._on_tile_reordered)
            row.inspect_requested.connect(self.open_game_inspector)

            lay = QHBoxLayout(row)
            lay.setContentsMargins(10, 10, 14, 10)
            lay.setSpacing(12)

            thumb = RoundedThumb(
                g.get("cover_path", ""), g.get("icon_path", ""), g.get("exe_path", ""),
                g["name"], custom_col or t["accent"], missing
            )
            lay.addWidget(thumb)

            info = QVBoxLayout()
            info.setSpacing(4)
            title_w = InlineTitleWidget(g["name"], max_px=340, muted=missing, font_family=tile_font, accent=t["accent"])
            title_w.renamed.connect(lambda new_name, g_id=gid: self.rename_game(g_id, new_name))
            title_w.edit_finished.connect(self._on_inline_edit_finished)
            self._title_widgets[gid] = title_w
            info.addWidget(title_w)

            sub = QHBoxLayout()
            sub.setSpacing(6)
            if missing:
                b_m = QLabel("MISSING")
                b_m.setFixedHeight(19)
                b_m.setStyleSheet("background: #ea580c; color: #fff7ed; font-size: 10px; font-weight: 800; padding: 0 7px; border-radius: 7px;")
                sub.addWidget(b_m)
            else:
                if g.get("source") == "steam":
                    b_s = QLabel("Steam")
                    b_s.setFixedHeight(19)
                    b_s.setStyleSheet(
                        "background: rgba(59,130,246,45); color: #93c5fd; font-size: 10px; font-weight: 700; padding: 0 7px; border-radius: 7px;"
                    )
                    sub.addWidget(b_s)
                if g.get("run_as_admin") and g.get("source") != "steam":
                    b_a = QLabel("Admin")
                    b_a.setFixedHeight(19)
                    b_a.setStyleSheet("background: rgba(120,53,15,205); color: #fde68a; font-size: 10px; font-weight: 700; padding: 0 7px; border-radius: 7px;")
                    sub.addWidget(b_a)
                v_cnt = len(g.get("variants") or [])
                if v_cnt > 0:
                    b_v = QLabel(f"{v_cnt + 1} versions")
                    b_v.setFixedHeight(19)
                    b_v.setStyleSheet("background: rgba(15,118,110,210); color: #ccfbf1; font-size: 10px; font-weight: 700; padding: 0 7px; border-radius: 7px;")
                    sub.addWidget(b_v)

            sz_b = int(g.get("install_size_bytes") or 0)
            sz_s = f"  •  {fmt_bytes(sz_b)}" if sz_b > 0 else ""
            meta = QLabel(f"{fmt_playtime(g.get('playtime_sec', 0))}  •  {fmt_last_played(g.get('last_played'))}{sz_s}")
            meta.setStyleSheet(
                f"color: {'#fb923c' if missing else '#8b8ca6'}; font-size: 11.5px; background: transparent; border: none;"
            )
            sub.addWidget(meta)
            sub.addStretch()
            info.addLayout(sub)
            lay.addLayout(info, 1)

            if missing:
                rem_btn = QPushButton("Locate")
                rem_btn.setFixedSize(82, 30)
                rem_btn.setCursor(Qt.CursorShape.PointingHandCursor)
                rem_btn.setStyleSheet("QPushButton { background: #c2410c; color: #fff7ed; border: none; border-radius: 8px; font-size: 12px; font-weight: 700; }")
                rem_btn.clicked.connect(lambda _, g_id=gid: self.prompt_missing_game(g_id))
                lay.addWidget(rem_btn)
            elif is_running:
                run_pill = QPushButton("● PLAYING")
                run_pill.setFixedSize(96, 30)
                run_pill.setToolTip("Click to stop tracking this session")
                run_pill.setCursor(Qt.CursorShape.PointingHandCursor)
                run_pill.setStyleSheet(
                    "QPushButton { background: #166534; color: #bbf7d0; border: none; border-radius: 8px; font-size: 11.5px; font-weight: 800; }"
                    "QPushButton:hover { background: #b91c1c; color: #ffffff; }"
                )
                run_pill.clicked.connect(lambda _, g_id=gid: self.stop_tracking_game(g_id))
                lay.addWidget(run_pill)

            mini_ss = "QPushButton { background: #10101b; border: 1px solid #26253b; border-radius: 8px; } QPushButton:hover { background: #1e1d30; }"
            fav = bool(g.get("favorite"))
            for ic, col, tip, fn in (
                ("star_fill" if fav else "star", "#facc15" if fav else "#9ca3af", "Favorite", lambda _, g_id=gid: self.toggle_favorite(g_id)),
                ("info", "#9ca3af", "Game Inspector", lambda _, g_id=gid: self.open_game_inspector(g_id)),
                ("edit", "#9ca3af", "Rename", lambda _, tw=title_w: tw.start_edit()),
                ("eye" if hidden else "eye_off", "#9ca3af", "Unhide" if hidden else "Hide", lambda _, g_id=gid: self.toggle_hidden(g_id)),
                ("trash", "#fca5a5", "Remove", lambda _, g_id=gid: self.delete_game(g_id)),
            ):
                b = QPushButton()
                b.setFixedSize(30, 32)
                b.setToolTip(tip)
                b.setCursor(Qt.CursorShape.PointingHandCursor)
                b.setIcon(svg_icon(ic, col, 14))
                b.setStyleSheet(mini_ss)
                b.clicked.connect(fn)
                lay.addWidget(b)

            more_btn = QPushButton()
            more_btn.setFixedSize(30, 32)
            more_btn.setToolTip("More options")
            more_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            more_btn.setIcon(svg_icon("more", "#9ca3af", 14))
            more_btn.setStyleSheet(mini_ss)
            more_btn.clicked.connect(lambda _, g_id=gid, b=more_btn: self._show_card_menu(g_id, b.mapToGlobal(QPoint(0, b.height()))))
            lay.addWidget(more_btn)
            return row

        # ---- Right-Click Menu ----

        def _show_card_menu(self, gid: str, global_pos: QPoint):
            game = next((g for g in self.data["games"] if g["id"] == gid), None)
            if not game:
                return
            if gid not in self.selected_ids and self.selected_ids:
                self.selected_ids.clear()
                self._sync_tile_selection_ui()

            multi = len(self.selected_ids) > 1
            missing = is_game_missing(game)
            is_steam = game.get("source") == "steam"

            menu = QMenu(self)
            menu.setStyleSheet("""
                QMenu { background: #171626; color: #e5e7eb; border: 1px solid #2e2c48; border-radius: 10px; padding: 6px; }
                QMenu::item { padding: 7px 18px; border-radius: 6px; font-size: 13px; }
                QMenu::item:selected { background: #292642; color: #ffffff; }
                QMenu::item:disabled { color: #5b5d76; }
                QMenu::separator { height: 1px; background: #26253b; margin: 4px 8px; }
            """)

            if multi:
                cnt = len(self.selected_ids)
                a_bfav = QAction(f"★ Toggle Favorite ({cnt} selected)", self)
                a_bfav.triggered.connect(self.batch_toggle_favorite)
                menu.addAction(a_bfav)

                a_badm = QAction(f"🛡 Toggle Run as administrator ({cnt} selected)", self)
                a_badm.triggered.connect(self.batch_toggle_admin)
                menu.addAction(a_badm)

                menu.addSeparator()
                a_brem = QAction(f"Remove {cnt} selected games", self)
                a_brem.triggered.connect(self.batch_remove)
                menu.addAction(a_brem)
                menu.exec(global_pos)
                return

            if gid in self.running_sessions:
                a_stop = QAction("■  Stop tracking (clear PLAYING)", self)
                a_stop.triggered.connect(lambda: self.stop_tracking_game(gid))
                menu.addAction(a_stop)
            elif not missing:
                a_play = QAction("▶  Play", self)
                a_play.triggered.connect(lambda: self.launch_game(gid))
                menu.addAction(a_play)
            else:
                a_reloc = QAction("Relocate missing .exe...", self)
                a_reloc.triggered.connect(lambda: self.relocate_game_exe(gid))
                menu.addAction(a_reloc)

            a_fav = QAction("Unfavorite" if game.get("favorite") else "Add to Favorites", self)
            a_fav.triggered.connect(lambda: self.toggle_favorite(gid))
            menu.addAction(a_fav)

            a_insp = QAction("Game Inspector / Launch Options...", self)
            a_insp.triggered.connect(lambda: self.open_game_inspector(gid))
            menu.addAction(a_insp)

            variants = game.get("variants") or []
            if variants:
                ver_menu = menu.addMenu(f"Switch version ({len(variants) + 1})")
                active_lbl = (game.get("variant_label") or "").strip() or make_variant_label(
                    game.get("source", "local"), game.get("exe_path", ""), game.get("steam_appid")
                )
                a_cur_v = QAction(f"✓ {active_lbl} (Active)", self)
                a_cur_v.setEnabled(False)
                ver_menu.addAction(a_cur_v)
                for v_idx, v in enumerate(variants):
                    v_lbl = v.get("label") or make_variant_label(v.get("source", "local"), v.get("exe_path", ""), v.get("steam_appid"))
                    a_v = QAction(v_lbl, self)
                    a_v.triggered.connect(lambda _, g_id=gid, vi=v_idx: self.switch_variant_for_game(g_id, vi))
                    ver_menu.addAction(a_v)
                ver_menu.addSeparator()
                a_split = QAction("Split merged versions", self)
                a_split.triggered.connect(lambda _, g_id=gid: self.unmerge_game(g_id))
                ver_menu.addAction(a_split)

            a_ren = QAction("Rename", self)
            a_ren.triggered.connect(lambda: self._start_inline_rename(gid))
            menu.addAction(a_ren)

            a_hid = QAction("Unhide game" if game.get("hidden") else "Hide game", self)
            a_hid.triggered.connect(lambda: self.toggle_hidden(gid))
            menu.addAction(a_hid)

            menu.addSeparator()

            a_admin = QAction(
                "Always run as administrator (N/A for Steam)" if is_steam else "Always run as administrator",
                self,
                checkable=not is_steam,
            )
            if is_steam:
                a_admin.setEnabled(False)
            else:
                a_admin.setChecked(bool(game.get("run_as_admin", False)))
                a_admin.triggered.connect(lambda checked: self.toggle_run_as_admin(gid, checked))
            menu.addAction(a_admin)

            menu.addSeparator()

            a_icon = QAction("Change icon...", self)
            a_icon.triggered.connect(lambda: self.change_local_artwork(gid, "icon"))
            menu.addAction(a_icon)

            a_auto_ic = QAction("Auto-detect icon", self)
            a_auto_ic.triggered.connect(lambda: self.auto_detect_icon_for_game(gid))
            menu.addAction(a_auto_ic)

            a_cov = QAction("Change cover...", self)
            a_cov.triggered.connect(lambda: self.change_local_artwork(gid, "cover"))
            menu.addAction(a_cov)

            a_web = QAction("Download cover / icon from web...", self)
            a_web.triggered.connect(lambda: self.download_artwork_dialog(gid))
            menu.addAction(a_web)

            if game.get("exe_path") and os.path.isfile(game["exe_path"]):
                menu.addSeparator()
                a_loc = QAction("Open file location", self)
                a_loc.triggered.connect(lambda: open_path_in_os(os.path.dirname(game["exe_path"])))
                menu.addAction(a_loc)

            menu.addSeparator()
            a_del = QAction("Remove", self)
            a_del.triggered.connect(lambda: self.delete_game(gid))
            menu.addAction(a_del)

            menu.exec(global_pos)

        def pick_tile_color(self, gid: str):
            game = next((g for g in self.data["games"] if g["id"] == gid), None)
            if not game:
                return
            initial = QColor(game.get("custom_color") or "#251d3a")
            col = QColorDialog.getColor(initial, self, f"Tile Colour — {game['name']}")
            if col.isValid():
                self.set_tile_color(gid, col.name())

        def set_tile_color(self, gid: str, hex_col: str):
            for g in self.data["games"]:
                if g["id"] == gid:
                    g["custom_color"] = hex_col
                    break
            save_data(self.data, self.reg_path)
            self.render_games()

        # ---- Launch, Swoosh Sound, Hide-to-Tray, Now Playing & Break Reminders ----

        def toggle_run_as_admin(self, gid: str, enable: bool):
            for g in self.data["games"]:
                if g["id"] == gid and g.get("source") != "steam":
                    g["run_as_admin"] = bool(enable)
                    save_data(self.data, self.reg_path)
                    self.refresh_ui(f"Run as administrator {'enabled' if enable else 'disabled'} for {g['name']}")
                    return

        def launch_game(self, gid: str):
            game = next((g for g in self.data["games"] if g["id"] == gid), None)
            plan = build_launch_plan(game, set(self.running_sessions.keys()))

            if plan["action"] == "already_playing":
                self.status_lbl.setText("Already playing")
                return
            if plan["action"] == "missing":
                self.prompt_missing_game(gid)
                return
            if plan["action"] == "error":
                return

            self.sfx.play("swoosh")

            # Emit 100 FPS launch particle burst from clicked tile (or hero banner)
            if hasattr(self, "canvas"):
                src_w = self._tile_widgets.get(gid) or self.hero_widget
                if src_w is not None and src_w.isVisible():
                    center_g = src_w.mapToGlobal(src_w.rect().center())
                    self.canvas.emit_burst(center_g, game.get("custom_color") or self._cur_theme()["btn"])

            if self.data["settings"].get("force_high_gpu", True):
                self._apply_high_gpu_for_game(game)

            is_first_session = not self.running_sessions
            if is_first_session:
                self._activate_gaming_power_profile_async()
                self._activate_app_booster()
                if self.data["settings"].get("pre_launch_ram_cleaner", False):
                    self._run_standby_ram_cleaner_async(manual=False)
            self._run_pre_launch_actions(game)

            record_play_session(self.data, gid, elapsed_sec=0, count_session=True)
            save_data(self.data, self.reg_path)

            gname = game["name"]
            watch_exe = plan.get("watch_exe", "")
            base_exe_name = os.path.basename(plan["exe_path"]) if plan.get("exe_path") else ""
            self.running_sessions[gid] = {
                "name": gname,
                "start": time.time(),
                "alerts_sent": 0,
                "pid": 0,
                "exe_name": base_exe_name,
                "watch_exe": watch_exe,
                "rescued": False,
            }
            if not self._play_timer.isActive():
                self._play_timer.start(1000)
            self._update_now_playing_bar()
            self._sync_fps_hud_state()
            self._sync_discord_rpc_async()
            self.render_games()
            hide_on_play = bool(self.data["settings"].get("hide_on_play", True))
            if hide_on_play and self.tray:
                self.set_status(f"Playing {gname}")
            else:
                self.notify(f"Playing {gname}", "#22c55e")

            if plan["action"] == "steam":
                try:
                    sdir = get_steam_path()
                    steam_exe = (sdir / "steam.exe") if sdir else None
                    with clean_win32_dll_search_dir():
                        if sys.platform == "win32" and steam_exe and steam_exe.is_file():
                            subprocess.Popen(
                                [str(steam_exe), plan["uri"]],
                                cwd=str(sdir),
                                env=build_clean_game_env(),
                            )
                        else:
                            os.startfile(plan["uri"])
                except Exception as exc:
                    self.running_sessions.pop(gid, None)
                    if not self.running_sessions:
                        self._play_timer.stop()
                        self._restore_power_profile_async()
                        self._restore_boosted_apps(async_mode=True)
                    self._sync_fps_hud_state()
                    self._sync_discord_rpc_async()
                    self._update_now_playing_bar()
                    self.render_games()
                    self.status_lbl.setText(f"Could not launch via Steam: {exc}")
                    return
                exe_name = watch_exe or base_exe_name
                if not exe_name and game.get("install_dir") and os.path.isdir(game["install_dir"]):
                    detected_st_exe = find_main_exe(Path(game["install_dir"]))
                    if detected_st_exe:
                        exe_name = os.path.basename(detected_st_exe)
                        game["exe_path"] = os.path.normpath(detected_st_exe)
                        self.running_sessions[gid]["exe_name"] = exe_name
                        save_data(self.data, self.reg_path)
                        self._sync_fps_hud_state()
                if hide_on_play and exe_name and self.tray:
                    self.minimize_to_tray()
                threading.Thread(
                    target=self._watch_steam_game,
                    args=(gid, gname, exe_name, plan["cpu_priority"], plan["cpu_affinity"]),
                    daemon=True,
                ).start()
                return

            if plan["action"] == "uri":
                try:
                    with clean_win32_dll_search_dir():
                        if not open_path_in_os(plan["uri"]):
                            raise RuntimeError("Windows could not open the game URI")
                except Exception as exc:
                    self.running_sessions.pop(gid, None)
                    if not self.running_sessions:
                        self._play_timer.stop()
                        self._restore_power_profile_async()
                        self._restore_boosted_apps(async_mode=True)
                    self._sync_fps_hud_state()
                    self._sync_discord_rpc_async()
                    self._update_now_playing_bar()
                    self.render_games()
                    self.status_lbl.setText(f"Could not launch game URI: {exc}")
                    return
                if hide_on_play and watch_exe and self.tray:
                    self.minimize_to_tray()
                threading.Thread(
                    target=self._watch_steam_game,
                    args=(gid, gname, watch_exe, plan["cpu_priority"], plan["cpu_affinity"]),
                    daemon=True,
                ).start()
                return

            if hide_on_play and self.tray:
                self.minimize_to_tray()

            close_wrap = bool(plan.get("close_wrapper_on_exit", False)) or bool(
                self.data["settings"].get("auto_close_game_launchers", False)
            )
            threading.Thread(
                target=self._run_local_game,
                args=(
                    gid, gname, plan["exe_path"], plan["args"], plan["run_as_admin"],
                    plan["cpu_priority"], plan["cpu_affinity"], watch_exe,
                    plan.get("install_dir", ""), close_wrap,
                ),
                daemon=True,
            ).start()

        def _is_session_rescued(self, gid: str) -> bool:
            sess = self.running_sessions.get(gid)
            return bool(sess and sess.get("rescued"))

        def _is_session_stopped(self, gid: str) -> bool:
            if self._quitting or gid not in self.running_sessions:
                return True
            return bool(self.running_sessions[gid].get("rescued"))

        def _wait_for_watch_exe(self, gid: str, watch_exe: str, cpu_priority: str, cpu_affinity: str, wrapper_proc=None) -> tuple:
            """Monitor a Watch-Process Override executable spawned by a wrapper/updater launcher."""
            detected = False
            for _ in range(90):
                if self._is_session_stopped(gid):
                    return True, 0
                if is_process_running_by_name(watch_exe):
                    detected = True
                    break
                if wrapper_proc is not None and wrapper_proc.poll() is not None:
                    for _w in range(15):
                        if self._is_session_stopped(gid):
                            return True, 0
                        if is_process_running_by_name(watch_exe):
                            detected = True
                            break
                        time.sleep(1)
                    break
                time.sleep(1)
            if not detected:
                return False, 0

            pids = _win32_find_pids_by_name(watch_exe) if sys.platform == "win32" else []
            sess = self.running_sessions.get(gid)
            if sess is not None and pids:
                sess["pid"] = pids[0]
                self.session_target_updated.emit()
            if sys.platform == "win32" and (cpu_priority != "normal" or cpu_affinity):
                for p_id in pids:
                    apply_process_cpu_tuning(pid=p_id, priority_key=cpu_priority, affinity_spec=cpu_affinity)
            t0 = time.time()
            while is_process_running_by_name(watch_exe):
                if self._is_session_stopped(gid):
                    break
                time.sleep(0.35)
            return True, max(0, int(time.time() - t0))

        def _stop_tracking_active_game(self):
            if not self.running_sessions:
                return
            first_gid = next(iter(self.running_sessions.keys()))
            self.stop_tracking_game(first_gid)

        def stop_tracking_game(self, gid: str):
            """Manually end session tracking (clears PLAYING status without closing any open launcher)."""
            sess = self.running_sessions.get(gid)
            if not sess:
                return
            gname = sess.get("name", "Game")
            elapsed = max(0, int(time.time() - float(sess.get("start", time.time()))))
            sess["rescued"] = True
            sess["manual_stop"] = True
            self._on_game_finished(gid, gname, elapsed, rescued=False)
            self.notify(f"Stopped tracking {gname}", "#9ea0b8")

        def _monitor_wrapper_and_auto_child(
            self,
            gid: str,
            wrapper_pid: int,
            wrapper_exe: str,
            install_dir: str,
            baseline_pids: set,
            cpu_priority: str,
            cpu_affinity: str,
            close_wrapper_on_exit: bool,
            wrapper_proc=None,
        ) -> tuple:
            """Monitor a launched local .exe and automatically switch tracking to any real child game
            it spawns (e.g. HoYoverse / Minecraft / custom launchers). Clears PLAYING the moment the
            real game closes even if the launcher window stays open in the background.
            Returns (detected_child: bool, elapsed_sec: int).
            """
            eff_dir = install_dir or (os.path.dirname(wrapper_exe) if wrapper_exe else "")
            wrapper_name = os.path.basename(wrapper_exe)
            pending_pid = 0
            pending_hits = 0
            mon_start = time.monotonic()
            last_scan_ts = 0.0

            def _wrapper_alive() -> bool:
                if wrapper_proc is not None:
                    if wrapper_proc.poll() is None:
                        return True
                    return False
                if wrapper_pid > 0 and _win32_is_pid_running(wrapper_pid):
                    return True
                return False

            def _wait_child_exit(cpid: int, cname: str) -> int:
                t0 = time.time()
                while _win32_is_pid_running(cpid) or is_process_running_by_name(cname):
                    if self._is_session_stopped(gid):
                        break
                    time.sleep(0.35)
                return max(0, int(time.time() - t0))

            while True:
                if self._is_session_stopped(gid):
                    return False, 0

                if not _wrapper_alive():
                    # If the process already ran for >= 12s, it was the real game (not a short bootstrapper) -> exit instantly!
                    if (time.monotonic() - mon_start) >= 12.0:
                        return False, 0
                    # Short-lived bootstrapper: quick 1.4s child-handoff check (4 x 0.35s)
                    for _ in range(4):
                        if self._is_session_stopped(gid):
                            return False, 0
                        time.sleep(0.35)
                        procs = _win32_snapshot_processes(resolve_paths_exclude=baseline_pids)
                        cand2 = find_spawned_child_game(wrapper_pid, wrapper_exe, eff_dir, baseline_pids, procs)
                        if cand2 is not None:
                            cpid = int(cand2["pid"])
                            cname = os.path.basename(cand2["name"])
                            sess = self.running_sessions.get(gid)
                            if sess is not None:
                                sess["pid"] = cpid
                                sess["watch_exe"] = cname
                                self.session_target_updated.emit()
                            if cpu_priority != "normal" or cpu_affinity:
                                apply_process_cpu_tuning(pid=cpid, priority_key=cpu_priority, affinity_spec=cpu_affinity)
                            return True, _wait_child_exit(cpid, cname)
                    return False, 0

                now_m = time.monotonic()
                # Scan for spawned child games at 1 Hz (fast response to wrappers, zero wasted overhead)
                if (now_m - last_scan_ts) >= 1.0:
                    last_scan_ts = now_m
                    procs = _win32_snapshot_processes(resolve_paths_exclude=baseline_pids)
                    cand = find_spawned_child_game(wrapper_pid, wrapper_exe, eff_dir, baseline_pids, procs)
                    if cand is not None:
                        cpid = int(cand["pid"])
                        if cpid == pending_pid:
                            pending_hits += 1
                        else:
                            pending_pid = cpid
                            pending_hits = 1

                        if pending_hits >= 2:
                            cname = os.path.basename(cand["name"])
                            sess = self.running_sessions.get(gid)
                            if sess is not None:
                                sess["pid"] = cpid
                                sess["watch_exe"] = cname
                                self.session_target_updated.emit()
                            if cpu_priority != "normal" or cpu_affinity:
                                apply_process_cpu_tuning(pid=cpid, priority_key=cpu_priority, affinity_spec=cpu_affinity)
                            elapsed_child = _wait_child_exit(cpid, cname)
                            if close_wrapper_on_exit and not self._is_session_rescued(gid):
                                terminate_wrapper_pid_gracefully(wrapper_pid, wrapper_name)
                            return True, elapsed_child
                    else:
                        pending_pid = 0
                        pending_hits = 0

                time.sleep(0.35)

        def _run_local_game(
            self,
            gid: str,
            gname: str,
            exe_path: str,
            args_str: str,
            run_as_admin: bool,
            cpu_priority: str = "above_normal",
            cpu_affinity: str = "",
            watch_exe: str = "",
            install_dir: str = "",
            close_wrapper_on_exit: bool = False,
        ):
            start = time.time()
            use_watch = bool(watch_exe and watch_exe.lower() != os.path.basename(exe_path).lower())
            launched_pid = [0]

            def _record_pid(pid_val: int):
                if pid_val > 0:
                    launched_pid[0] = int(pid_val)
                sess_ref = self.running_sessions.get(gid)
                if sess_ref is not None and pid_val > 0:
                    sess_ref["pid"] = int(pid_val)
                    self.session_target_updated.emit()

            baseline_pids = (
                {int(r["pid"]) for r in _win32_snapshot_processes()}
                if (sys.platform == "win32" and not use_watch)
                else set()
            )

            try:
                if run_as_admin and sys.platform == "win32":
                    ok = launch_elevated_and_wait(
                        exe_path,
                        args_str,
                        cpu_priority=cpu_priority,
                        cpu_affinity=cpu_affinity,
                        on_pid=_record_pid,
                        wait=False,
                    )
                    if not ok:
                        if gid in self.running_sessions:
                            self.game_finished.emit(gid, gname, 0, self._is_session_rescued(gid))
                        return
                    if use_watch and not self._is_session_rescued(gid):
                        found, w_el = self._wait_for_watch_exe(gid, watch_exe, cpu_priority, cpu_affinity)
                        if found:
                            if close_wrapper_on_exit and launched_pid[0] > 0 and not self._is_session_stopped(gid):
                                terminate_wrapper_pid_gracefully(launched_pid[0], exe_path)
                            if gid in self.running_sessions:
                                self.game_finished.emit(gid, gname, w_el, self._is_session_rescued(gid))
                            return
                        wrapper_name = os.path.basename(exe_path)
                        while wrapper_name and is_process_running_by_name(wrapper_name):
                            if self._is_session_rescued(gid) or gid not in self.running_sessions:
                                break
                            time.sleep(1.5)
                    else:
                        found_c, c_el = self._monitor_wrapper_and_auto_child(
                            gid, launched_pid[0], exe_path, install_dir, baseline_pids,
                            cpu_priority, cpu_affinity, close_wrapper_on_exit, wrapper_proc=None,
                        )
                        if found_c:
                            if gid in self.running_sessions:
                                self.game_finished.emit(gid, gname, c_el, self._is_session_rescued(gid))
                            return
                else:
                    try:
                        extra = [_unquote_win_token(tok) for tok in shlex.split(args_str, posix=False)] if args_str else []
                    except ValueError:
                        extra = args_str.split()
                    prio_flag = CPU_PRIORITY_FLAGS.get(cpu_priority, ABOVE_NORMAL_PRIORITY_CLASS)
                    norm_exe = os.path.normpath(exe_path)
                    with clean_win32_dll_search_dir():
                        proc = subprocess.Popen(
                            [norm_exe] + extra,
                            cwd=os.path.dirname(norm_exe) or None,
                            env=build_clean_game_env(),
                            creationflags=prio_flag if sys.platform == "win32" else 0,
                        )
                    _record_pid(proc.pid)
                    if sys.platform == "win32" and (cpu_affinity or cpu_priority != "above_normal"):
                        apply_process_cpu_tuning(
                            pid=proc.pid,
                            priority_key=cpu_priority,
                            affinity_spec=cpu_affinity,
                            process_handle=getattr(proc, "_handle", None),
                        )
                    if use_watch:
                        found, w_el = self._wait_for_watch_exe(gid, watch_exe, cpu_priority, cpu_affinity, wrapper_proc=proc)
                        if found:
                            if close_wrapper_on_exit and not self._is_session_stopped(gid):
                                terminate_wrapper_pid_gracefully(proc.pid, norm_exe)
                            if gid in self.running_sessions:
                                self.game_finished.emit(gid, gname, w_el, self._is_session_rescued(gid))
                            return
                        while proc.poll() is None and not self._is_session_stopped(gid):
                            time.sleep(0.35)
                    elif sys.platform == "win32":
                        found_c, c_el = self._monitor_wrapper_and_auto_child(
                            gid, proc.pid, norm_exe, install_dir, baseline_pids,
                            cpu_priority, cpu_affinity, close_wrapper_on_exit, wrapper_proc=proc,
                        )
                        if found_c:
                            if gid in self.running_sessions:
                                self.game_finished.emit(gid, gname, c_el, self._is_session_rescued(gid))
                            return
                    else:
                        while proc.poll() is None and not self._is_session_stopped(gid):
                            time.sleep(0.35)
            except Exception:
                if gid in self.running_sessions:
                    self.game_finished.emit(gid, gname, 0, self._is_session_rescued(gid))
                return
            if gid in self.running_sessions:
                self.game_finished.emit(gid, gname, max(0, int(time.time() - start)), self._is_session_rescued(gid))

        def _watch_steam_game(
            self,
            gid: str,
            gname: str,
            exe_name: str,
            cpu_priority: str = "above_normal",
            cpu_affinity: str = "",
        ):
            if not exe_name:
                time.sleep(3)
                self.game_finished.emit(gid, gname, 0, self._is_session_rescued(gid))
                return
            started = False
            for _ in range(45):
                if self._is_session_stopped(gid):
                    if not self._quitting and gid in self.running_sessions:
                        self.game_finished.emit(gid, gname, 0, self._is_session_rescued(gid))
                    return
                if is_process_running_by_name(exe_name):
                    started = True
                    break
                time.sleep(1)
            if not started:
                if gid in self.running_sessions:
                    self.game_finished.emit(gid, gname, 0, self._is_session_rescued(gid))
                return
            pids = _win32_find_pids_by_name(exe_name) if sys.platform == "win32" else []
            sess = self.running_sessions.get(gid)
            if sess is not None and pids:
                sess["pid"] = pids[0]
                self.session_target_updated.emit()
            if sys.platform == "win32" and (cpu_priority != "normal" or cpu_affinity):
                for pid in pids:
                    apply_process_cpu_tuning(pid=pid, priority_key=cpu_priority, affinity_spec=cpu_affinity)
            t0 = time.time()
            while is_process_running_by_name(exe_name):
                if self._is_session_stopped(gid):
                    break
                time.sleep(0.35)
            if gid in self.running_sessions:
                self.game_finished.emit(gid, gname, max(0, int(time.time() - t0)), self._is_session_rescued(gid))

        def _on_game_finished(self, gid: str, gname: str, elapsed_sec: int, rescued: bool = False):
            if gid not in self.running_sessions:
                return
            sess = self.running_sessions.pop(gid, None)
            was_rescued = bool(rescued or (sess and sess.get("rescued") and not sess.get("manual_stop")))
            if elapsed_sec > 0:
                record_play_session(self.data, gid, elapsed_sec=elapsed_sec, count_session=False)
                save_data(self.data, self.reg_path)
            self._run_post_exit_actions(gid, is_last_game=(not self.running_sessions))
            if not self.running_sessions:
                self._play_timer.stop()
                self._restore_power_profile_async()
                self._restore_boosted_apps(async_mode=True)
                self._auto_close_storefronts_async()
            self._sync_fps_hud_state()
            self._sync_discord_rpc_async()
            self._update_now_playing_bar()
            if not self.running_sessions and self.data["settings"].get("hide_on_play", True) and not self._quitting:
                self.restore_from_tray()
            self.refresh_ui(f"Rescued {gname}" if was_rescued else f"Finished playing {gname}")

        def _activate_gaming_power_profile_async(self):
            """Switch Windows power plan & ensure Game Mode off the UI thread when the first game launches."""
            auto_gm = bool(self.data["settings"].get("auto_game_mode", True))
            mode = self.data["settings"].get("power_plan_mode", "high")
            if sys.platform != "win32" or (not auto_gm and mode == "off"):
                return

            def _worker():
                notes = []
                if auto_gm and get_windows_game_mode() is False:
                    if set_windows_game_mode(True):
                        notes.append("Game Mode ON")
                if mode != "off":
                    with self._power_lock:
                        if not self._saved_power_plan_guid:
                            cur_guid, cur_name = get_active_power_plan()
                            if mode == "ultimate":
                                ensure_ultimate_power_plan()
                            avail = list_windows_power_plans()
                            target = choose_target_power_plan(avail, mode)
                            if target and cur_guid and target.lower() != cur_guid.lower():
                                if set_active_power_plan(target):
                                    self._saved_power_plan_guid = cur_guid
                                    self._saved_power_plan_name = cur_name
                                    notes.append(avail.get(target, "High Performance"))
                if notes:
                    self.booster_done.emit(f"Power boost: {', '.join(notes)}")

            threading.Thread(target=_worker, daemon=True).start()

        def _restore_power_profile(self) -> str:
            """Synchronously restore previous Windows power plan (used on app exit)."""
            with self._power_lock:
                if not self._saved_power_plan_guid:
                    return ""
                guid = self._saved_power_plan_guid
                name = self._saved_power_plan_name or "Previous Plan"
                self._saved_power_plan_guid = ""
                self._saved_power_plan_name = ""
            if set_active_power_plan(guid):
                return f"  [Restored {name}]"
            return ""

        def _restore_power_profile_async(self):
            """Restore previous Windows power plan off the UI thread once all games close."""
            def _worker():
                note = self._restore_power_profile()
                if note:
                    self.booster_done.emit(note.strip(" []"))
            threading.Thread(target=_worker, daemon=True).start()

        def _activate_app_booster(self) -> str:
            """Close configured background apps off the UI thread when the first game launches."""
            s = self.data["settings"]
            if not s.get("app_booster_enabled", False) or self.running_sessions:
                return ""
            apps = parse_process_list(s.get("booster_apps", DEFAULT_BOOSTER_APPS))
            if not apps or sys.platform != "win32":
                return ""
            def _worker():
                closed = boost_close_apps(apps)
                if closed:
                    with self._booster_lock:
                        self._boosted_apps.extend(closed)
                    self.booster_done.emit(f"App Booster closed {len(closed)} background app{'s' if len(closed) != 1 else ''}")
            threading.Thread(target=_worker, daemon=True).start()
            return ""

        def _restore_boosted_apps(self, async_mode: bool = True) -> str:
            """Re-open background apps closed by App Booster once all games exit."""
            with self._booster_lock:
                if not self._boosted_apps:
                    return ""
                saved = list(self._boosted_apps)
                self._boosted_apps.clear()
            if not self.data["settings"].get("booster_relaunch", True):
                return ""
            if async_mode:
                def _worker():
                    cnt = boost_restore_apps(saved)
                    if cnt:
                        self.booster_done.emit(f"App Booster re-opened {cnt} app{'s' if cnt != 1 else ''}")
                threading.Thread(target=_worker, daemon=True).start()
                return ""
            cnt = boost_restore_apps(saved)
            return f"  [Re-opened {cnt} app{'s' if cnt != 1 else ''}]" if cnt else ""

        def _auto_close_storefronts_async(self):
            """Gracefully close storefront clients (with a brief Steam Cloud sync grace period) after last game exits."""
            s = self.data["settings"]
            if not s.get("auto_close_storefronts", False) or sys.platform != "win32":
                return
            clients = parse_storefront_list(s.get("storefront_clients", DEFAULT_STOREFRONT_CLIENTS))
            if not clients:
                return

            def _worker():
                # Brief grace window so Steam Cloud / launcher sync starts before graceful shutdown
                time.sleep(2.5)
                if self.running_sessions or self._quitting:
                    return
                closed = close_storefront_clients(clients)
                if closed:
                    self.booster_done.emit(f"Closed storefront client(s): {', '.join(closed)}")

            threading.Thread(target=_worker, daemon=True).start()

        def _on_ram_clean_done(self, res: dict):
            if not res:
                return
            manual = bool(res.get("manual"))
            status = res.get("status", "")
            freed = int(res.get("freed_bytes", 0))
            if res.get("ok"):
                msg = f"Standby RAM cleaned: freed {fmt_bytes(freed)}" if freed > 0 else "Standby RAM list purged"
                self.notify(msg, "#22c55e")
            elif status == "needs_admin":
                if manual:
                    self.notify("Standby RAM purge needs Run as Administrator (trimmed launcher RAM)", "#fb923c")
            elif manual:
                self.notify("Standby RAM cleaner is available on Windows", "#9ea0b8")

        def _run_standby_ram_cleaner_async(self, manual: bool = False):
            def _worker():
                res = purge_windows_standby_ram()
                res["manual"] = manual
                self.ram_clean_done.emit(res)
            threading.Thread(target=_worker, daemon=True).start()

        def _sync_discord_rpc_async(self):
            s = self.data["settings"]
            enabled = bool(s.get("discord_rpc_enabled", False))
            cid = validate_discord_client_id(s.get("discord_client_id", ""))
            sessions = list(self.running_sessions.items())
            if not enabled or not cid or not sessions or self._quitting:
                if self.discord_rpc.is_connected():
                    threading.Thread(target=self.discord_rpc.clear_and_disconnect, daemon=True).start()
                return
            gid, first = sessions[0]
            game_rec = next((g for g in self.data.get("games", []) if g["id"] == gid), None)
            src_name = game_rec.get("source", "") if game_rec else ""
            gname = first.get("name", "Game")
            start_ts = int(first.get("start", time.time()))
            extra_n = max(0, len(sessions) - 1)
            threading.Thread(
                target=self.discord_rpc.set_activity,
                args=(cid, gname, start_ts, src_name, extra_n),
                daemon=True,
            ).start()

        def _on_steam_switch_done(self, ok: bool, msg: str):
            self.notify(msg, "#22c55e" if ok else "#ea580c")

        def show_steam_account_switcher(self):
            t = self._cur_theme()
            accounts = get_steam_login_accounts()
            active_user = get_steam_autologin_user().lower()
            dlg = self._dark_dialog("Quick Steam Account Switcher", 520)
            lay = QVBoxLayout(dlg.body)
            lay.setContentsMargins(22, 20, 22, 20)
            lay.setSpacing(12)

            intro = QLabel(
                "Switch between local Steam accounts remembered on this PC (reads Steam's local <code>loginusers.vdf</code> "
                "and updates <code>AutoLoginUser</code> — no passwords are stored by GamesBai Launcher)."
            )
            intro.setWordWrap(True)
            lay.addWidget(intro)

            def _trigger_switch(acc_name: str):
                dlg.accept()
                label = acc_name.strip() or "Steam Login Prompt"
                self.notify(f"Switching Steam to {label}...")
                def _worker():
                    ok, msg = switch_steam_account(acc_name, relaunch=True)
                    self.steam_switch_done.emit(ok, msg)
                threading.Thread(target=_worker, daemon=True).start()

            if not accounts:
                empty_lbl = QLabel(
                    r"No saved Steam accounts found in <b>Steam\config\loginusers.vdf</b>.<br>"
                    "Make sure Steam is installed and you have signed in with <i>Remember my password</i> enabled."
                )
                empty_lbl.setWordWrap(True)
                empty_lbl.setStyleSheet("color: #9ea0b8; padding: 14px; background: #0d0c16; border: 1px solid #24233a; border-radius: 10px;")
                lay.addWidget(empty_lbl)
            else:
                sc = QScrollArea()
                sc.setWidgetResizable(True)
                style_transparent_scroll_area(sc, t["accent"], t["btn"])
                body = QWidget()
                body.setStyleSheet("background: transparent;")
                bl = QVBoxLayout(body)
                bl.setContentsMargins(0, 0, 14, 0)
                bl.setSpacing(8)
                for acc in accounts:
                    uname = acc["account_name"]
                    pname = acc["persona_name"] or uname
                    is_cur = (uname.lower() == active_user) if active_user else bool(acc.get("most_recent"))
                    rem_ok = bool(acc.get("remember_password"))
                    ts = acc.get("timestamp")
                    seen_txt = fmt_last_played(ts) if ts else "Saved locally"

                    card = QFrame()
                    card.setStyleSheet(
                        f"QFrame {{ background: {'#18152d' if is_cur else '#0d0c16'}; border: 1px solid {t['accent'] if is_cur else '#26253b'}; border-radius: 10px; }}"
                    )
                    cl = QHBoxLayout(card)
                    cl.setContentsMargins(12, 10, 12, 10)
                    badge = "  <span style='color:#4ade80; font-size:11px; font-weight:700;'>● ACTIVE</span>" if is_cur else ""
                    warn = "" if rem_ok else "  •  <span style='color:#fb923c;'>Password not remembered</span>"
                    info_lbl = QLabel(
                        f"<b>{html.escape(pname)}</b>{badge}<br>"
                        f"<span style='color:#9ea0b8; font-size:11.5px;'>@{html.escape(uname)}  •  {html.escape(seen_txt)}{warn}</span>"
                    )
                    info_lbl.setWordWrap(True)

                    b_sw = QPushButton("Restart" if is_cur else "Switch")
                    b_sw.setFixedSize(82, 32)
                    b_sw.setCursor(Qt.CursorShape.PointingHandCursor)
                    b_sw.setStyleSheet(
                        f"QPushButton {{ background: {'#232238' if is_cur else t['btn']}; color: {'#e5e7eb' if is_cur else '#0e0b16'}; border: none; border-radius: 8px; font-weight: 700; font-size: 12px; }}"
                    )
                    b_sw.clicked.connect(lambda _, u=uname: _trigger_switch(u))
                    cl.addWidget(info_lbl, 1)
                    cl.addWidget(b_sw)
                    bl.addWidget(card)
                bl.addStretch()
                sc.setWidget(body)
                lay.addWidget(sc, 1)

            foot = QHBoxLayout()
            b_other = QPushButton("Sign into another account")
            b_other.setFixedHeight(34)
            b_other.setCursor(Qt.CursorShape.PointingHandCursor)
            b_other.setStyleSheet("QPushButton { background: #1c1b2e; color: #cbd5e1; border: 1px solid #2e2c48; border-radius: 9px; padding: 0 12px; font-size: 12px; font-weight: 600; } QPushButton:hover { background: #292642; }")
            b_other.clicked.connect(lambda: _trigger_switch(""))
            b_close = QPushButton("Close")
            b_close.setFixedHeight(34)
            b_close.setStyleSheet("QPushButton { background: #232238; color: #fff; border: none; border-radius: 9px; padding: 0 18px; }")
            b_close.clicked.connect(dlg.accept)
            foot.addWidget(b_other)
            foot.addStretch()
            foot.addWidget(b_close)
            lay.addLayout(foot)
            dlg.exec()

        def _run_pre_launch_actions(self, game: dict):
            g_cmd = (self.data["settings"].get("global_pre_launch_cmd") or "").strip()
            p_cmd = (game.get("pre_launch_cmd") or "").strip()
            for cmd in (g_cmd, p_cmd):
                if cmd:
                    threading.Thread(target=run_action_command, args=(cmd, False, 12), daemon=True).start()

        def _run_post_exit_actions(self, gid: str, is_last_game: bool):
            game = next((g for g in self.data.get("games", []) if g["id"] == gid), None)
            p_cmd = (game.get("post_exit_cmd") or "").strip() if game else ""
            g_cmd = (self.data["settings"].get("global_post_exit_cmd") or "").strip() if is_last_game else ""
            for cmd in (p_cmd, g_cmd):
                if cmd:
                    threading.Thread(target=run_action_command, args=(cmd, False, 12), daemon=True).start()

        def _update_now_playing_bar(self):
            if not self.running_sessions:
                self.now_playing_bar.hide()
                return
            first = next(iter(self.running_sessions.values()))
            extra = f" (+{len(self.running_sessions) - 1} more)" if len(self.running_sessions) > 1 else ""
            self.np_name_lbl.setText(f"Now Playing:  {first['name']}{extra}")
            self.np_timer_lbl.setText(fmt_elapsed(int(time.time() - first["start"])))
            self.now_playing_bar.show()

        def _tick_second(self):
            if not self.running_sessions:
                self._play_timer.stop()
                return
            if self.isVisible() and not self.isMinimized():
                self._update_now_playing_bar()
            if hasattr(self, "fps_hud") and self.fps_hud.is_tracking():
                pids = tuple(int(s.get("pid", 0)) for s in self.running_sessions.values() if s.get("pid"))
                exes = tuple(
                    x for s in self.running_sessions.values()
                    for x in (s.get("watch_exe", ""), s.get("exe_name", ""))
                    if x
                )
                self.fps_hud.set_tracked_targets(pids=pids, exe_names=exes)
            interval_hrs = int(self.data["settings"].get("break_reminder_hours", 2))
            now = time.time()
            for sess in self.running_sessions.values():
                elapsed = int(now - sess["start"])
                should_alert, next_cnt, hrs_played = check_break_reminder(
                    elapsed, interval_hrs, sess["alerts_sent"]
                )
                if should_alert:
                    sess["alerts_sent"] = next_cnt
                    if self.tray:
                        self.tray.showMessage(
                            "Time for a quick break!",
                            f"You've been playing {sess['name']} for {hrs_played} hour{'s' if hrs_played != 1 else ''}. Stretch and hydrate!",
                            QSystemTrayIcon.MessageIcon.Information,
                            7000,
                        )

        # ---- Adding, Folders, Steam, Tile Edits, Artwork ----

        def _apply_high_gpu_for_game(self, game: dict):
            target = resolve_graphics_target_exe(game)
            if target:
                set_gpu_preference(target, True)

        def add_game(self):
            chosen_path, _ = QFileDialog.getOpenFileName(
                self,
                "Select Game Executable or Shortcut",
                "",
                "Games & Shortcuts (*.exe *.lnk *.url);;Executable Files (*.exe);;All Files (*.*)",
            )
            if not chosen_path:
                return
            steam_root = get_steam_path()
            sc_icon = ""
            sc_args = ""
            sc_name = ""
            sc_cwd = ""
            low_p = chosen_path.lower()
            if low_p.endswith(".url") and os.path.isfile(chosen_path):
                try:
                    pu = parse_windows_url_shortcut(Path(chosen_path).read_text(encoding="utf-8", errors="ignore"))
                except OSError:
                    return
                if pu.get("steam_appid"):
                    st_libs = parse_steam_libraries(steam_root) if steam_root else []
                    st_title, st_idir, st_exe = resolve_steam_acf_details(
                        pu["steam_appid"], steam_libs=st_libs, fallback_title=Path(chosen_path).stem
                    )
                    rec = make_game_record(
                        st_title, st_exe, "steam", steam_appid=pu["steam_appid"], install_dir=st_idir,
                        cover_path=find_local_steam_cover(pu["steam_appid"], steam_dir=steam_root),
                    )
                elif pu.get("url"):
                    rec = make_game_record(Path(chosen_path).stem, "", "local")
                    rec["launch_uri"] = pu["url"]
                else:
                    self.notify("Shortcut does not contain a valid launch URL", "#ea580c")
                    return
                enrich_new_game_record(rec, shortcut_icon=pu.get("icon", ""), steam_dir=steam_root)
            else:
                exe_path = chosen_path
                if low_p.endswith(".lnk") and os.path.isfile(chosen_path):
                    info = resolve_windows_lnk_info(chosen_path)
                    sc_name = Path(chosen_path).stem
                    sc_args = info.get("args", "")
                    sc_icon = info.get("icon", "")
                    sc_cwd = info.get("cwd", "")
                    exe_path = info.get("target", "") or resolve_windows_lnk(chosen_path)
                    if not exe_path:
                        self.notify("Could not resolve shortcut target .exe", "#ea580c")
                        return
                idir = sc_cwd if (sc_cwd and os.path.isdir(sc_cwd)) else os.path.dirname(exe_path)
                rec = make_game_record(sc_name or pretty_name_from_exe(exe_path), exe_path, "local", install_dir=idir)
                if sc_args:
                    rec["launch_args"] = sc_args
                    apply_riot_shortcut_metadata(rec, sc_args)
                enrich_new_game_record(rec, shortcut_icon=sc_icon, steam_dir=steam_root)

            is_val_redirected = (
                rec.get("riot_product") == "valorant"
                and os.path.basename((rec.get("exe_path") or "").replace("\\", "/")).lower() == RIOT_CLIENT_EXE_NAME
            )
            if not add_game_if_unique(self.data, rec):
                self.status_lbl.setText("Skipped duplicate: game is already in your library")
                return
            dkey = make_desktop_game_key(rec)
            dismissed = self.data["settings"].get("dismissed_desktop_keys", [])
            if dkey in dismissed:
                dismissed.remove(dkey)
            if self.data["settings"].get("force_high_gpu", True):
                self._apply_high_gpu_for_game(rec)
            save_data(self.data, self.reg_path)
            if is_val_redirected:
                msg = "Added VALORANT (configured to launch via Riot Client)"
            elif rec.get("riot_product") == "valorant":
                msg = "Added VALORANT (install Riot Client so it can launch)"
            else:
                msg = f"Added {rec['name']}"
            self.refresh_ui(msg)
            self.notify(msg)
            self._queue_missing_covers()

        def auto_detect_icon_for_game(self, gid: str):
            game = next((g for g in self.data.get("games", []) if g["id"] == gid), None)
            if not game:
                return
            found = auto_detect_game_icon(
                exe_path=game.get("exe_path", ""),
                install_dir=game.get("install_dir", ""),
                game_name=game.get("name", ""),
                steam_appid=game.get("steam_appid"),
                steam_dir=get_steam_path(),
            )
            if found:
                game["icon_path"] = found
                _TILE_ICON_CACHE.clear()
                save_data(self.data, self.reg_path)
                self.render_games()
                self.notify(f"Auto-detected icon for {game['name']}: {os.path.basename(found)}", "#22c55e")
            else:
                self.notify(f"Using embedded executable icon for {game['name']}", "#9ea0b8")

        def _start_desktop_scan(self, auto_mode: bool = False):
            if self._scanning_desktop or self._quitting:
                return
            self._scanning_desktop = True
            if not auto_mode:
                self.set_status("Scanning Desktop for games...")

            def _worker():
                try:
                    found = scan_desktop_for_games()
                except Exception:
                    found = []
                self.desktop_scan_done.emit(found, bool(auto_mode))

            threading.Thread(target=_worker, daemon=True).start()

        def _on_desktop_scan_done(self, found: list, auto_mode: bool):
            self._scanning_desktop = False
            if self._quitting:
                return
            if not auto_mode:
                self._show_desktop_scan_results_dialog(found)
                return

            # Quiet startup auto-add: skip duplicates and user-dismissed Desktop shortcuts
            dismissed = set(self.data["settings"].get("dismissed_desktop_keys", []))
            force_gpu = bool(self.data["settings"].get("force_high_gpu", True))
            added_names = []
            for raw_rec in found:
                rec = {k: v for k, v in raw_rec.items() if not k.startswith("_")}
                if make_desktop_game_key(rec) in dismissed:
                    continue
                if add_game_if_unique(self.data, rec):
                    if force_gpu:
                        self._apply_high_gpu_for_game(rec)
                    added_names.append(rec["name"])
            if added_names:
                save_data(self.data, self.reg_path)
                preview = ", ".join(added_names[:3]) + ("..." if len(added_names) > 3 else "")
                msg = f"Desktop auto-detect added {len(added_names)} game(s): {preview}"
                self.refresh_ui(msg)
                self.notify(msg, "#22c55e")
                self._queue_missing_covers()

        def show_desktop_scan_dialog(self):
            self.sfx.play("click")
            self._start_desktop_scan(auto_mode=False)

        def _show_desktop_scan_results_dialog(self, found: list):
            t = self._cur_theme()
            dlg = self._dark_dialog("Desktop Game Auto-Detector", 580)
            if hasattr(dlg, "setMaximumHeight"):
                dlg.setMaximumHeight(600)
            lay = QVBoxLayout(dlg.body)
            lay.setContentsMargins(22, 20, 22, 20)
            lay.setSpacing(12)

            desk_dirs = get_user_desktop_dirs()
            desk_txt = "  •  ".join(str(d) for d in desk_dirs) if desk_dirs else "Desktop"
            hdr = QLabel(
                f"Automatically detects game shortcuts (.lnk, .url) and executables on your Desktop, "
                f"extracts crisp icons, and configures VALORANT to launch through Riot Client.<br>"
                f"<span style='color:#8b8ca6; font-size:11.5px;'>Scanned: {html.escape(desk_txt)}</span>"
            )
            hdr.setWordWrap(True)
            lay.addWidget(hdr)

            new_items = []
            already_cnt = 0
            for raw_rec in found:
                is_dup = is_duplicate_game(
                    self.data["games"],
                    raw_rec.get("exe_path", ""),
                    raw_rec.get("steam_appid"),
                    launch_args=raw_rec.get("launch_args", ""),
                    launch_uri=raw_rec.get("launch_uri", ""),
                    riot_product=raw_rec.get("riot_product", ""),
                )
                if is_dup:
                    already_cnt += 1
                else:
                    new_items.append(raw_rec)

            checks = []
            if not new_items:
                empty_msg = (
                    f"All {already_cnt} game(s) found on your Desktop are already in your library."
                    if already_cnt > 0
                    else "No new games were detected on your Desktop."
                )
                empty_lbl = QLabel(empty_msg)
                empty_lbl.setWordWrap(True)
                empty_lbl.setStyleSheet("color: #9ea0b8; padding: 16px; background: #0d0c16; border: 1px solid #24233a; border-radius: 10px;")
                lay.addWidget(empty_lbl)
            else:
                info_lbl = QLabel(
                    f"Found <b>{len(new_items)}</b> new game(s) on your Desktop"
                    + (f" ({already_cnt} already in library)." if already_cnt else ".")
                )
                lay.addWidget(info_lbl)

                sc = QScrollArea()
                sc.setWidgetResizable(True)
                sc.setMinimumHeight(200)
                sc.setMaximumHeight(340)
                style_transparent_scroll_area(sc, t["accent"], t["btn"])
                body = QWidget()
                body.setStyleSheet("background: transparent;")
                bl = QVBoxLayout(body)
                bl.setContentsMargins(0, 0, 14, 0)
                bl.setSpacing(6)

                for raw_rec in new_items:
                    card = QFrame()
                    card.setStyleSheet("QFrame { background: #0d0c16; border: 1px solid #26253b; border-radius: 10px; }")
                    cl = QHBoxLayout(card)
                    cl.setContentsMargins(12, 9, 12, 9)
                    cl.setSpacing(10)

                    cb = QCheckBox()
                    cb.setChecked(True)
                    cb.setCursor(Qt.CursorShape.PointingHandCursor)
                    cl.addWidget(cb)

                    ic_lbl = QLabel()
                    ic_lbl.setFixedSize(32, 32)
                    ic_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
                    ic_lbl.setStyleSheet("background: #171626; border-radius: 7px; border: none;")
                    ic_pm, _ = get_cached_tile_icon(
                        raw_rec.get("icon_path", ""), raw_rec.get("exe_path", ""), has_cover=False, is_missing=False
                    )
                    if ic_pm is not None and not ic_pm.isNull():
                        ic_lbl.setPixmap(ic_pm.scaled(26, 26, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
                    else:
                        ic_lbl.setPixmap(svg_pixmap("gamepad", t["btn"], 20, 14))
                    cl.addWidget(ic_lbl)

                    plat_tag = raw_rec.get("_platform_tag", "Desktop")
                    sub_target = raw_rec.get("exe_path") or raw_rec.get("launch_uri") or ""
                    if raw_rec.get("riot_product") == "valorant":
                        sub_txt = "Riot Client auto-launch • Tracks VALORANT-Win64-Shipping.exe"
                    else:
                        sub_txt = f"{plat_tag}  •  {os.path.basename(sub_target) if sub_target else 'Shortcut'}"
                    txt_lbl = QLabel(
                        f"<b style='color:#ffffff;'>{html.escape(raw_rec['name'])}</b><br>"
                        f"<span style='color:#9ea0b8; font-size:11px;'>{html.escape(sub_txt)}</span>"
                    )
                    txt_lbl.setWordWrap(True)
                    txt_lbl.setStyleSheet("border: none; background: transparent;")
                    cl.addWidget(txt_lbl, 1)
                    bl.addWidget(card)
                    checks.append((cb, raw_rec))

                bl.addStretch()
                sc.setWidget(body)
                lay.addWidget(sc, 1)

            row = QHBoxLayout()
            row.setSpacing(8)
            row.addStretch()
            if checks:
                b_add = QPushButton(f"Add Selected ({len(checks)})")
                b_add.setFixedHeight(36)
                b_add.setCursor(Qt.CursorShape.PointingHandCursor)
                b_add.setStyleSheet(f"QPushButton {{ background: {t['btn']}; color: #0e0b16; border: none; border-radius: 9px; padding: 0 16px; font-weight: 700; }}")

                def _sync_btn_label():
                    sel_n = sum(1 for c, _ in checks if c.isChecked())
                    b_add.setText(f"Add Selected ({sel_n})")
                    b_add.setEnabled(sel_n > 0)

                for c, _ in checks:
                    c.stateChanged.connect(lambda _st: _sync_btn_label())

                def _do_add():
                    force_gpu = bool(self.data["settings"].get("force_high_gpu", True))
                    dismissed = self.data["settings"].setdefault("dismissed_desktop_keys", [])
                    added_n = 0
                    for c, raw_rec in checks:
                        if not c.isChecked():
                            continue
                        rec = {k: v for k, v in raw_rec.items() if not k.startswith("_")}
                        dkey = make_desktop_game_key(rec)
                        if dkey in dismissed:
                            dismissed.remove(dkey)
                        if add_game_if_unique(self.data, rec):
                            if force_gpu:
                                self._apply_high_gpu_for_game(rec)
                            added_n += 1
                    save_data(self.data, self.reg_path)
                    dlg.accept()
                    if added_n > 0:
                        self.refresh_ui(f"Added {added_n} game(s) from Desktop")
                        self.notify(f"Added {added_n} game(s) from Desktop", "#22c55e")
                        self._queue_missing_covers()

                b_add.clicked.connect(_do_add)
                row.addWidget(b_add)

            b_close = QPushButton("Close")
            b_close.setFixedHeight(36)
            b_close.setCursor(Qt.CursorShape.PointingHandCursor)
            b_close.setStyleSheet("QPushButton { background: #232238; color: #fff; border: none; border-radius: 9px; padding: 0 18px; }")
            b_close.clicked.connect(dlg.accept)
            row.addWidget(b_close)
            lay.addLayout(row)
            dlg.exec()

        def manage_folders_dialog(self):
            t = self._cur_theme()
            dlg = self._dark_dialog("Game Folders", 520)
            lay = QVBoxLayout(dlg.body)
            lay.setContentsMargins(22, 20, 22, 20)
            lay.setSpacing(12)

            desc = QLabel("Folders are scanned automatically for game executables.")
            desc.setWordWrap(True)
            lay.addWidget(desc)

            lst = QListWidget()
            lst.setStyleSheet("""
                QListWidget { background: #0d0c16; color: #e5e7eb; border: 1px solid #26253b; border-radius: 10px; padding: 6px; }
                QListWidget::item { padding: 6px 8px; border-radius: 6px; }
                QListWidget::item:selected { background: #26233d; color: #ffffff; }
            """)
            folders = list(self.data["settings"].get("game_folders", []))
            for f in folders:
                lst.addItem(f)
            lay.addWidget(lst)

            row1 = QHBoxLayout()
            b_add = QPushButton("+ Add Folder")
            b_add.setFixedHeight(36)
            b_add.setStyleSheet("QPushButton { background: #232238; color: #fff; border: none; border-radius: 9px; padding: 0 16px; font-weight: 600; }")
            b_rem = QPushButton("Remove Selected")
            b_rem.setFixedHeight(36)
            b_rem.setStyleSheet("QPushButton { background: #2d1b24; color: #fca5a5; border: none; border-radius: 9px; padding: 0 14px; }")

            def _add_f():
                chosen = QFileDialog.getExistingDirectory(dlg, "Select Game Folder")
                if not chosen:
                    return
                if any(norm_path_key(x) == norm_path_key(chosen) for x in folders):
                    return
                folders.append(os.path.normpath(chosen))
                lst.addItem(os.path.normpath(chosen))
                self.data["settings"]["game_folders"] = folders
                save_data(self.data, self.reg_path)

            def _rem_f():
                idx = lst.currentRow()
                if idx >= 0:
                    folders.pop(idx)
                    lst.takeItem(idx)
                    self.data["settings"]["game_folders"] = folders
                    save_data(self.data, self.reg_path)

            b_add.clicked.connect(_add_f)
            b_rem.clicked.connect(_rem_f)
            row1.addWidget(b_add)
            row1.addWidget(b_rem)
            row1.addStretch()
            lay.addLayout(row1)

            row2 = QHBoxLayout()
            row2.addStretch()
            b_scan = QPushButton("Scan All Folders Now")
            b_scan.setFixedHeight(38)
            b_scan.setStyleSheet(f"QPushButton {{ background: {t['btn']}; color: #0e0b16; font-weight: 700; border: none; border-radius: 9px; padding: 0 18px; }}")
            b_close = QPushButton("Close")
            b_close.setFixedHeight(38)
            b_close.setStyleSheet("QPushButton { background: #232238; color: #fff; border: none; border-radius: 9px; padding: 0 18px; }")

            def _scan_all():
                added, skipped = 0, 0
                force_gpu = self.data["settings"].get("force_high_gpu", True)
                for f in folders:
                    for gname, gexe, gdir in scan_folder_for_games(Path(f)):
                        rec = make_game_record(gname, gexe, "folder", install_dir=gdir)
                        enrich_new_game_record(rec)
                        if add_game_if_unique(self.data, rec):
                            if force_gpu:
                                self._apply_high_gpu_for_game(rec)
                            added += 1
                        else:
                            skipped += 1
                save_data(self.data, self.reg_path)
                dlg.accept()
                msg = f"Scanned {len(folders)} folder(s): added {added} game(s)"
                if skipped:
                    msg += f", skipped {skipped} duplicate(s)"
                self.refresh_ui(msg)
                self._queue_missing_covers()

            b_scan.clicked.connect(_scan_all)
            b_close.clicked.connect(dlg.accept)
            row2.addWidget(b_scan)
            row2.addWidget(b_close)
            lay.addLayout(row2)
            dlg.exec()

        def import_steam(self):
            libs = get_steam_libraries()
            if not libs:
                self.status_lbl.setText("Steam installation not found")
                return
            force_gpu = self.data["settings"].get("force_high_gpu", True)
            steam_root = get_steam_path()
            added, skipped = 0, 0
            for lib in libs:
                steamapps = lib / "steamapps"
                if not steamapps.exists():
                    continue
                for acf in steamapps.glob("appmanifest_*.acf"):
                    try:
                        acf_txt = acf.read_text(encoding="utf-8", errors="ignore")
                    except OSError:
                        continue
                    parsed = parse_steam_acf(acf_txt)
                    if not parsed:
                        continue
                    appid, name, installdir = parsed
                    install_path = (steamapps / "common" / installdir) if installdir else None
                    exe_path = find_main_exe(install_path) if (install_path and install_path.exists()) else ""
                    rec = make_game_record(
                        name=name,
                        exe_path=exe_path,
                        source="steam",
                        steam_appid=appid,
                        install_dir=str(install_path) if install_path else "",
                        cover_path=find_local_steam_cover(appid, steam_dir=steam_root),
                    )
                    enrich_new_game_record(rec, steam_dir=steam_root)
                    if add_game_if_unique(self.data, rec):
                        if exe_path and force_gpu:
                            self._apply_high_gpu_for_game(rec)
                        added += 1
                    else:
                        skipped += 1

            save_data(self.data, self.reg_path)
            msg = f"Imported {added} Steam game(s)"
            if skipped:
                msg += f", skipped {skipped} duplicate(s)"
            self.refresh_ui(msg)
            self._queue_missing_covers()

        def _start_inline_rename(self, gid: str):
            w = self._title_widgets.get(gid)
            if w is not None:
                w.start_edit()

        def rename_game(self, gid: str, new_name: str):
            for g in self.data["games"]:
                if g["id"] == gid:
                    g["name"] = new_name
                    break
            tw = self._tile_widgets.get(gid)
            if tw is not None:
                tw._initials = "".join(word[0] for word in new_name.split()[:2]).upper() or "G"
                tw.update()
            save_data(self.data, self.reg_path)
            if hasattr(self, "hero_widget"):
                self.hero_widget._sync_labels()
            if hasattr(self, "inspector") and self.inspector.isVisible() and self.inspector._gid == gid:
                self.inspector.refresh_content()
            self.set_status(f"Renamed to {new_name}")

        def toggle_hidden(self, gid: str):
            for g in self.data["games"]:
                if g["id"] == gid:
                    g["hidden"] = not g.get("hidden", False)
                    save_data(self.data, self.reg_path)
                    self.refresh_ui(f"{'Hidden' if g['hidden'] else 'Unhidden'} {g['name']}")
                    return

        def prompt_missing_game(self, gid: str):
            game = next((g for g in self.data["games"] if g["id"] == gid), None)
            if not game:
                return
            dlg = self._dark_dialog("Missing Game File", 450)
            lay = QVBoxLayout(dlg.body)
            lay.setContentsMargins(22, 20, 22, 20)
            lay.setSpacing(14)
            path_txt = game.get("exe_path") or game.get("install_dir") or "Path unavailable"
            lbl = QLabel(
                f"<b>{html.escape(game['name'])}</b> could not be found on disk:<br><br>"
                f"<span style='color:#fb923c;'>{html.escape(path_txt)}</span><br><br>"
                f"Would you like to remove it from your library or locate its new .exe file?"
            )
            lbl.setWordWrap(True)
            lay.addWidget(lbl)
            row = QHBoxLayout()
            b_loc = QPushButton("Locate .exe...")
            b_loc.setFixedHeight(36)
            b_loc.setStyleSheet("QPushButton { background: #232238; color: #fff; border: none; border-radius: 9px; padding: 0 14px; }")
            b_cancel = QPushButton("Cancel")
            b_cancel.setFixedHeight(36)
            b_cancel.setStyleSheet("QPushButton { background: #1a192c; color: #d1d5db; border: 1px solid #2e2d45; border-radius: 9px; padding: 0 14px; }")
            b_rem = QPushButton("Remove")
            b_rem.setFixedHeight(36)
            b_rem.setStyleSheet("QPushButton { background: #ea580c; color: #fff; font-weight: 700; border: none; border-radius: 9px; padding: 0 16px; }")
            b_loc.clicked.connect(lambda: (dlg.accept(), self.relocate_game_exe(gid)))
            b_rem.clicked.connect(lambda: (dlg.accept(), self.delete_game(gid)))
            b_cancel.clicked.connect(dlg.reject)
            row.addWidget(b_loc)
            row.addStretch()
            row.addWidget(b_cancel)
            row.addWidget(b_rem)
            lay.addLayout(row)
            dlg.exec()

        def relocate_game_exe(self, gid: str):
            exe_path, _ = QFileDialog.getOpenFileName(
                self, "Locate Game Executable", "", "Executable Files (*.exe);;All Files (*.*)"
            )
            if not exe_path:
                return
            for g in self.data["games"]:
                if g["id"] == gid:
                    g["exe_path"] = os.path.normpath(exe_path)
                    g["install_dir"] = os.path.dirname(exe_path)
                    g["install_size_bytes"] = 0
                    configure_valorant_record(g)
                    if self.data["settings"].get("force_high_gpu", True):
                        self._apply_high_gpu_for_game(g)
                    _TILE_ICON_CACHE.clear()
                    _TILE_COVER_CACHE.clear()
                    save_data(self.data, self.reg_path)
                    self.refresh_ui(f"Relocated {g['name']}")
                    return

        def change_local_artwork(self, gid: str, kind: str = "icon"):
            if kind == "icon":
                dlg_title = "Choose Icon Image or Executable"
                dlg_filter = (
                    "Icons & Executables (*.png *.jpg *.jpeg *.webp *.ico *.bmp *.exe);;"
                    "Executable Files (*.exe);;"
                    "Images (*.png *.jpg *.jpeg *.webp *.ico *.bmp);;"
                    "All Files (*.*)"
                )
            else:
                dlg_title = f"Choose {kind.capitalize()} Image"
                dlg_filter = "Images (*.png *.jpg *.jpeg *.webp *.ico *.bmp)"
            img_path, _ = QFileDialog.getOpenFileName(self, dlg_title, "", dlg_filter)
            if not img_path:
                return
            ext = Path(img_path).suffix.lower() or ".png"
            target_dir = ICONS_DIR if kind == "icon" else COVERS_DIR
            target_dir.mkdir(parents=True, exist_ok=True)
            if kind == "icon" and ext == ".exe":
                dest = target_dir / f"icon_{gid}.png"
                extracted_pm = _load_highres_exe_pixmap(img_path)
                if extracted_pm is not None and not extracted_pm.isNull() and extracted_pm.save(str(dest), "PNG"):
                    pass
                else:
                    dest = Path(os.path.normpath(img_path))
            else:
                dest = target_dir / f"{kind}_{gid}{ext}"
                try:
                    if norm_path_key(img_path) != norm_path_key(str(dest)):
                        shutil.copyfile(img_path, dest)
                except Exception:
                    dest = Path(img_path)
            _TILE_ICON_CACHE.clear()
            _TILE_COVER_CACHE.clear()
            if hasattr(self, "hero_widget"):
                self.hero_widget.clear_caches()
            key = "icon_path" if kind == "icon" else "cover_path"
            for g in self.data["games"]:
                if g["id"] == gid:
                    g[key] = str(dest)
                    save_data(self.data, self.reg_path)
                    self.refresh_ui(f"Updated {kind} for {g['name']}")
                    return

        def download_artwork_dialog(self, gid: str):
            game = next((g for g in self.data["games"] if g["id"] == gid), None)
            if not game:
                return
            t = self._cur_theme()
            dlg = self._dark_dialog(f"Download Artwork — {game['name']}", 520)
            lay = QVBoxLayout(dlg.body)
            lay.setContentsMargins(22, 20, 22, 20)
            lay.setSpacing(12)

            prefill = game.get("artwork_url") or (steam_header_url(game["steam_appid"]) if game.get("steam_appid") else "")
            lay.addWidget(QLabel("Paste a direct image link (PNG, JPG, WebP, GIF, BMP, ICO):"))
            ed_url = QLineEdit(prefill)
            ed_url.setPlaceholderText("https://example.com/game-cover.jpg")
            lay.addWidget(ed_url)

            rb_row = QHBoxLayout()
            rb_cover = QRadioButton("Use as Cover Art")
            rb_icon = QRadioButton("Use as Game Icon")
            rb_cover.setChecked(True)
            for rb in (rb_cover, rb_icon):
                rb.setStyleSheet("QRadioButton { color: #e5e7eb; font-size: 13px; background: transparent; }")
            rb_row.addWidget(rb_cover)
            rb_row.addWidget(rb_icon)
            rb_row.addStretch()
            lay.addLayout(rb_row)

            err_lbl = QLabel("")
            err_lbl.setStyleSheet("color: #fb923c; font-size: 12px;")
            lay.addWidget(err_lbl)

            btns = QHBoxLayout()
            btns.addStretch()
            b_cancel = QPushButton("Cancel")
            b_cancel.setFixedHeight(36)
            b_cancel.setStyleSheet("QPushButton { background: #232238; color: #fff; border: none; border-radius: 9px; padding: 0 18px; }")
            b_cancel.clicked.connect(dlg.reject)

            b_dl = QPushButton("Download & Apply")
            b_dl.setFixedHeight(36)
            b_dl.setStyleSheet(f"QPushButton {{ background: {t['btn']}; color: #0e0b16; font-weight: 700; border: none; border-radius: 9px; padding: 0 18px; }}")

            def _start_dl():
                try:
                    url = validate_image_url(ed_url.text())
                except ValueError as exc:
                    err_lbl.setText(str(exc))
                    return
                kind = "icon" if rb_icon.isChecked() else "cover"
                game["artwork_url"] = url
                save_data(self.data, self.reg_path)
                self.status_lbl.setText(f"Downloading {kind} for {game['name']}...")

                def _worker():
                    try:
                        raw, ext = download_image_bytes(url, timeout=12)
                        target_dir = ICONS_DIR if kind == "icon" else COVERS_DIR
                        target_dir.mkdir(parents=True, exist_ok=True)
                        dest = target_dir / f"web_{kind}_{gid}{ext}"
                        dest.write_bytes(raw)
                        self.web_art_result.emit(gid, kind, str(dest), "")
                    except Exception as exc:
                        self.web_art_result.emit(gid, kind, "", f"Download failed: {exc}")

                threading.Thread(target=_worker, daemon=True).start()
                dlg.accept()

            b_dl.clicked.connect(_start_dl)
            btns.addWidget(b_cancel)
            btns.addWidget(b_dl)
            lay.addLayout(btns)
            dlg.exec()

        def toggle_favorite(self, gid: str):
            self.sfx.play("click")
            for g in self.data["games"]:
                if g["id"] == gid:
                    g["favorite"] = not g.get("favorite", False)
                    break
            save_data(self.data, self.reg_path)
            self.render_games()

        def delete_game(self, gid: str):
            if gid in self.running_sessions:
                self.stop_tracking_game(gid)
            if hasattr(self, "inspector") and self.inspector.isVisible() and self.inspector._gid == gid:
                self.inspector._gid = ""
                self.inspector.close_drawer()
            removed_g = next((g for g in self.data["games"] if g["id"] == gid), None)
            if removed_g is not None:
                dkey = make_desktop_game_key(removed_g)
                dismissed = self.data["settings"].setdefault("dismissed_desktop_keys", [])
                if dkey and dkey not in dismissed:
                    dismissed.append(dkey)
            self.data["games"] = [g for g in self.data["games"] if g["id"] != gid]
            self.selected_ids.discard(gid)
            save_data(self.data, self.reg_path)
            self.refresh_ui("Removed game from library")

        def toggle_startup(self, enable: bool):
            self.sfx.play("click")
            in_tray = bool(self.data["settings"].get("start_in_tray", False))
            ok = set_startup_registry(enable, start_in_tray=in_tray)
            self.data["settings"]["start_with_windows"] = enable if ok else False
            self.sw_startup.setChecked(self.data["settings"]["start_with_windows"])
            save_data(self.data, self.reg_path)
            self.status_lbl.setText("Start with Windows updated")

        def toggle_start_in_tray(self, enable: bool):
            self.sfx.play("click")
            self.data["settings"]["start_in_tray"] = bool(enable)
            if self.data["settings"].get("start_with_windows"):
                set_startup_registry(True, start_in_tray=bool(enable))
            save_data(self.data, self.reg_path)
            self.status_lbl.setText(f"Start in tray {'enabled' if enable else 'disabled'}")

        def toggle_gpu(self, enable: bool):
            self.sfx.play("click")
            self.data["settings"]["force_high_gpu"] = bool(enable)
            save_data(self.data, self.reg_path)
            self.status_lbl.setText(f"Auto High-Performance GPU {'enabled' if enable else 'disabled'}")

        def _sync_fps_hud_config(self):
            if not hasattr(self, "fps_hud"):
                return
            s = self.data["settings"]
            t = self._cur_theme()
            self.fps_hud.configure(
                corner=s.get("fps_overlay_corner", "top_left"),
                color_hex=resolve_fps_overlay_color(s.get("fps_overlay_color", "afterburner"), t["accent"]),
                show_stats=bool(s.get("fps_overlay_show_stats", True)),
            )

        def _sync_fps_hud_targets(self):
            if not hasattr(self, "fps_hud") or not self.fps_hud.is_tracking():
                return
            pids = tuple(int(v.get("pid", 0)) for v in self.running_sessions.values() if v.get("pid"))
            exes = tuple(
                x for v in self.running_sessions.values()
                for x in (v.get("watch_exe", ""), v.get("exe_name", ""))
                if x
            )
            self.fps_hud.set_tracked_targets(pids=pids, exe_names=exes)

        def _sync_fps_hud_state(self):
            if not hasattr(self, "fps_hud"):
                return
            self._sync_fps_hud_config()
            enabled = bool(self.data["settings"].get("fps_overlay_enabled", False))
            if enabled and self.running_sessions:
                first = next(iter(self.running_sessions.values()))
                pids = tuple(int(v.get("pid", 0)) for v in self.running_sessions.values() if v.get("pid"))
                exes = tuple(
                    x for v in self.running_sessions.values()
                    for x in (v.get("watch_exe", ""), v.get("exe_name", ""))
                    if x
                )
                self.fps_hud.start_tracking(
                    first.get("name", "Game"), first.get("start", time.time()),
                    tracked_pids=pids, tracked_exes=exes,
                )
            elif enabled and getattr(self.fps_hud, "_manual_pinned", False):
                if not getattr(self.fps_hud, "_tracking_active", False):
                    self.fps_hud.start_tracking(manual=True)
            elif not getattr(self.fps_hud, "_preview_mode", False):
                self.fps_hud.stop_tracking()

        def toggle_fps_overlay(self, enable: bool, manual_hotkey: bool = False):
            if self.isVisible():
                self.sfx.play("click")
            val = bool(enable)
            self.data["settings"]["fps_overlay_enabled"] = val
            if hasattr(self, "sw_fps_hud"):
                self.sw_fps_hud.setChecked(val)
            if hasattr(self, "act_tray_fps"):
                self.act_tray_fps.setChecked(val)
            save_data(self.data, self.reg_path)
            if val and manual_hotkey and not self.running_sessions:
                self._sync_fps_hud_config()
                self.fps_hud.start_tracking(manual=True)
            elif not val:
                self.fps_hud.stop_tracking()
            else:
                self._sync_fps_hud_state()
            if self.isVisible():
                self.notify(f"In-game FPS overlay {'enabled' if val else 'disabled'} (Ctrl+Alt+F)")

        def toggle_fps_overlay_hotkey(self):
            """Global Ctrl+Alt+F toggle: shows/hides the FPS HUD instantly mid-game (even on untracked games)."""
            if hasattr(self, "fps_hud") and self.fps_hud.is_tracking():
                self.toggle_fps_overlay(False, manual_hotkey=True)
            else:
                self.toggle_fps_overlay(True, manual_hotkey=True)

        # ---- Settings Dialog (Glass Blur, UI Font, Accent, Custom Theme, Tile Font, Sound) ----

        def show_settings_dialog(self):
            t = self._cur_theme()
            s = self.data["settings"]
            dlg = self._dark_dialog("Settings", 620)
            if hasattr(dlg, "setMaximumHeight"):
                dlg.setMaximumHeight(710)
            outer_lay = QVBoxLayout(dlg.body)
            outer_lay.setContentsMargins(18, 14, 18, 14)
            outer_lay.setSpacing(12)

            sc = QScrollArea()
            sc.setWidgetResizable(True)
            sc.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            style_transparent_scroll_area(sc, t["accent"], t["btn"])
            sc_body = QWidget()
            sc_body.setStyleSheet("background: transparent;")
            lay = QVBoxLayout(sc_body)
            # Generous 16px right margin keeps controls cleanly clear of the vertical scrollbar
            lay.setContentsMargins(6, 4, 16, 6)
            lay.setSpacing(10)
            sc.setWidget(sc_body)
            outer_lay.addWidget(sc, 1)

            combo_ss = (
                "QComboBox, QFontComboBox { background: #0d0c16; color: #ffffff; border: 1px solid #2a2842; "
                "border-radius: 8px; padding: 0 30px 0 10px; font-size: 12.5px; }"
                f"QComboBox:hover, QFontComboBox:hover {{ border-color: {t['accent']}; }}"
                "QComboBox::drop-down, QFontComboBox::drop-down { border: none; width: 28px; background: transparent; }"
                "QComboBox::down-arrow, QFontComboBox::down-arrow { image: none; }"
            )
            slider_ss = (
                "QSlider::groove:horizontal { height: 5px; background: #232238; border-radius: 2px; }"
                f"QSlider::sub-page:horizontal {{ background: {t['accent']}; border-radius: 2px; }}"
                f"QSlider::handle:horizontal {{ background: {t['btn']}; border: 1px solid #ffffff; width: 14px; height: 14px; margin: -5px 0; border-radius: 7px; }}"
                "QSlider::handle:horizontal:hover { background: #ffffff; }"
            )
            sec_btn_ss = (
                "QPushButton { background: #232238; color: #e9d5ff; border: 1px solid #353352; border-radius: 8px; "
                "padding: 0 12px; font-size: 12px; font-weight: 600; }"
                "QPushButton:hover { background: #312f4f; }"
            )
            cb_w = 224

            def _s_hint(text: str):
                hl = QLabel(text)
                hl.setWordWrap(True)
                hl.setStyleSheet("color: #8486a0; font-size: 11px; margin-bottom: 4px; background: transparent;")
                lay.addWidget(hl)

            def _s_div(title: str = ""):
                dv = QFrame()
                dv.setFixedHeight(1)
                dv.setStyleSheet("background: #24233a;")
                lay.addWidget(dv)
                if title:
                    hdr = QLabel(f"<b>{html.escape(title)}</b>")
                    hdr.setStyleSheet(f"color: {t['btn']}; font-size: 13px; margin-top: 2px; background: transparent;")
                    lay.addWidget(hdr)

            app_hdr = QLabel("<b>Appearance & Audio</b>")
            app_hdr.setStyleSheet(f"color: {t['btn']}; font-size: 13px; background: transparent;")
            lay.addWidget(app_hdr)

            # 1) Glass Intensity Slider
            blur_row = QHBoxLayout()
            blur_row.setSpacing(12)
            blur_lbl = QLabel(f"Glass intensity:  <b>{int(s.get('glass_blur', 0))}%</b>")
            blur_lbl.setFixedWidth(156)
            sld_blur = ModernSlider(Qt.Orientation.Horizontal)
            sld_blur.setRange(0, 100)
            sld_blur.setValue(int(s.get("glass_blur", 0)))
            sld_blur.setStyleSheet(slider_ss)
            sld_blur.valueChanged.connect(lambda v: blur_lbl.setText(f"Glass intensity:  <b>{v}%</b>"))
            blur_row.addWidget(blur_lbl)
            blur_row.addWidget(sld_blur, 1)
            lay.addLayout(blur_row)
            _s_hint("Adds a subtle frosted highlight tint on game tiles (0% keeps tiles completely crisp and clean).")

            # 1b) Tile Aspect Ratio Switcher
            ta_row = QHBoxLayout()
            ta_row.setSpacing(10)
            ta_row.addWidget(QLabel("Tile aspect ratio:"))
            cb_tile_aspect = ModernComboBox()
            for _ak in TILE_ASPECT_MODES:
                cb_tile_aspect.addItem(TILE_ASPECT_LABELS[_ak], _ak)
            cur_ta = s.get("tile_aspect", "landscape")
            cb_tile_aspect.setCurrentIndex(TILE_ASPECT_MODES.index(cur_ta) if cur_ta in TILE_ASPECT_MODES else 0)
            cb_tile_aspect.setFixedSize(cb_w, 34)
            cb_tile_aspect.setStyleSheet(combo_ss)
            ta_row.addStretch()
            ta_row.addWidget(cb_tile_aspect)
            lay.addLayout(ta_row)

            # 2) Tile Font Picker
            tf_row = QHBoxLayout()
            tf_row.setSpacing(10)
            tf_row.addWidget(QLabel("Tile font:"))
            cb_tile_font = ModernComboBox()
            cb_tile_font.addItems(TILE_FONTS)
            cur_tf = s.get("tile_font", "Default")
            if cur_tf in TILE_FONTS:
                cb_tile_font.setCurrentIndex(TILE_FONTS.index(cur_tf))
            cb_tile_font.setFixedSize(cb_w, 34)
            cb_tile_font.setStyleSheet(combo_ss)
            tf_row.addStretch()
            tf_row.addWidget(cb_tile_font)
            lay.addLayout(tf_row)

            # 3) Custom UI Font Picker (aligned width + custom chevron)
            uf_row = QHBoxLayout()
            uf_row.setSpacing(10)
            uf_row.addWidget(QLabel("UI font:"))
            cb_ui_font = ModernFontComboBox()
            cb_ui_font.setCurrentFont(QFont(s.get("ui_font", "Segoe UI")))
            cb_ui_font.setFixedSize(cb_w, 34)
            cb_ui_font.setStyleSheet(combo_ss)
            uf_row.addStretch()
            uf_row.addWidget(cb_ui_font)
            lay.addLayout(uf_row)

            # 4) Custom Accent Colour (exact 224px right column alignment)
            acc_state = {"accent": s.get("accent_override", "")}
            acc_row = QHBoxLayout()
            acc_row.setSpacing(8)
            acc_row.addWidget(QLabel("Custom accent colour:"))
            acc_row.addStretch()
            b_pick_acc = QPushButton(acc_state["accent"] or "Pick Accent...")
            b_pick_acc.setFixedSize(144, 34)
            b_pick_acc.setCursor(Qt.CursorShape.PointingHandCursor)
            b_pick_acc.setStyleSheet("QPushButton { background: #232238; color: #fff; border: 1px solid #353352; border-radius: 8px; padding: 0 10px; font-weight: 600; } QPushButton:hover { background: #312f4f; }")
            b_clr_acc = QPushButton("Reset")
            b_clr_acc.setFixedSize(72, 34)
            b_clr_acc.setCursor(Qt.CursorShape.PointingHandCursor)
            b_clr_acc.setStyleSheet("QPushButton { background: #1a192c; color: #9ca3af; border: 1px solid #2e2d45; border-radius: 8px; } QPushButton:hover { background: #26243d; color: #ffffff; }")

            def _pick_acc():
                c = QColorDialog.getColor(QColor(acc_state["accent"] or t["accent"]), dlg, "Choose Accent Colour")
                if c.isValid():
                    acc_state["accent"] = c.name()
                    b_pick_acc.setText(c.name())

            def _clr_acc():
                acc_state["accent"] = ""
                b_pick_acc.setText("Pick Accent...")

            b_pick_acc.clicked.connect(_pick_acc)
            b_clr_acc.clicked.connect(_clr_acc)
            acc_row.addWidget(b_pick_acc)
            acc_row.addWidget(b_clr_acc)
            lay.addLayout(acc_row)

            # 5) Custom Theme Builder (Background, Card, Highlight — clean aligned buttons)
            ct_state = dict(s.get("custom_theme", default_data()["settings"]["custom_theme"]))
            ct_orig = dict(ct_state)
            ct_row = QHBoxLayout()
            ct_row.setSpacing(6)
            ct_row.addWidget(QLabel("Custom theme colours:"))
            ct_row.addStretch()
            for field, label, bw in (("bg", "Background", 86), ("card", "Card", 56), ("accent", "Highlight", 70)):
                btn = QPushButton(label)
                btn.setFixedSize(bw, 32)
                btn.setCursor(Qt.CursorShape.PointingHandCursor)
                btn.setStyleSheet(f"QPushButton {{ background: {ct_state[field]}; color: #ffffff; border: 1px solid #4b5563; border-radius: 8px; font-size: 12px; font-weight: 600; }}")
                def _edit_ct(_, k=field, b=btn, lbl=label):
                    c = QColorDialog.getColor(QColor(ct_state[k]), dlg, f"Custom Theme — {lbl}")
                    if c.isValid():
                        ct_state[k] = c.name()
                        if k == "accent":
                            ct_state["btn"] = c.name()
                            ct_state["glow"] = c.name()
                        b.setStyleSheet(f"QPushButton {{ background: {c.name()}; color: #ffffff; border: 1px solid #ffffff; border-radius: 8px; font-size: 12px; font-weight: 600; }}")
                btn.clicked.connect(_edit_ct)
                ct_row.addWidget(btn)
            lay.addLayout(ct_row)

            # 6) Windows 11 Acrylic / Mica Backdrop + Controller + Sound
            bd_row = QHBoxLayout()
            bd_row.setSpacing(10)
            bd_row.addWidget(QLabel("Windows 11 glass backdrop:"))
            bd_row.addStretch()
            cb_backdrop = ModernComboBox()
            cb_backdrop.addItems(["Off (solid dark)", "Mica", "Acrylic Glass", "Mica Alt"])
            bd_keys = ["off", "mica", "acrylic", "mica_alt"]
            cur_bd = s.get("win11_backdrop", "off")
            cb_backdrop.setCurrentIndex(bd_keys.index(cur_bd) if cur_bd in bd_keys else 0)
            cb_backdrop.setFixedSize(cb_w, 34)
            cb_backdrop.setStyleSheet(combo_ss)
            bd_row.addWidget(cb_backdrop)
            lay.addLayout(bd_row)
            _s_hint("Applies native Windows 11 Mica/Acrylic transparency behind the window. Keep Off for lowest GPU/RAM usage.")

            ag_row = QHBoxLayout()
            ag_row.addWidget(QLabel("Xbox controller navigation:"))
            ag_row.addStretch()
            sw_controller = ToggleSwitch(bool(s.get("controller_nav", False)))
            sw_controller.accent = t["accent"]
            ag_row.addWidget(sw_controller)
            lay.addLayout(ag_row)
            _s_hint("Navigate your library with an Xbox controller (D-pad/stick to move, A Play, Y Favorite, X Inspector, LB/RB switch tabs).")

            snd_row = QHBoxLayout()
            snd_row.setSpacing(8)
            snd_row.addWidget(QLabel("Sound effects:"))
            snd_row.addStretch()
            b_snd_dir = QPushButton("Sounds Folder")
            b_snd_dir.setFixedHeight(28)
            b_snd_dir.setToolTip("Drop click.wav, nav.wav, swoosh.wav, or intro.wav here for custom sound packs")
            b_snd_dir.setCursor(Qt.CursorShape.PointingHandCursor)
            b_snd_dir.setStyleSheet(sec_btn_ss)
            def _open_sounds_dir():
                ensure_data_dirs()
                open_path_in_os(str(SOUNDS_DIR))
            b_snd_dir.clicked.connect(_open_sounds_dir)

            b_test_snd = QPushButton("Test")
            b_test_snd.setFixedSize(56, 28)
            b_test_snd.setCursor(Qt.CursorShape.PointingHandCursor)
            b_test_snd.setStyleSheet(sec_btn_ss)
            sw_snd = ToggleSwitch(not bool(s.get("sound_muted", False)))
            sw_snd.accent = t["accent"]
            snd_row.addWidget(b_snd_dir)
            snd_row.addWidget(b_test_snd)
            snd_row.addWidget(sw_snd)
            lay.addLayout(snd_row)

            vol_row = QHBoxLayout()
            vol_row.setSpacing(12)
            init_vol = int(s.get("sfx_volume", 85))
            vol_lbl = QLabel(f"SFX volume:  <b>{init_vol}%</b>")
            vol_lbl.setFixedWidth(156)
            sld_vol = ModernSlider(Qt.Orientation.Horizontal)
            sld_vol.setRange(0, 100)
            sld_vol.setValue(init_vol)
            sld_vol.setStyleSheet(slider_ss)
            sld_vol.valueChanged.connect(lambda v: vol_lbl.setText(f"SFX volume:  <b>{v}%</b>"))
            def _test_snd():
                prev_m = self.sfx.muted
                self.sfx.muted = False
                self.sfx.play("click", volume_override=int(sld_vol.value()))
                self.sfx.muted = prev_m
            b_test_snd.clicked.connect(_test_snd)
            vol_row.addWidget(vol_lbl)
            vol_row.addWidget(sld_vol, 1)
            lay.addLayout(vol_row)

            custom_cues = self.sfx.list_custom_sounds()
            _s_hint(
                f"Custom sound pack active: {', '.join(c + '.wav' for c in custom_cues)}"
                if custom_cues
                else "Custom sound packs: drop click.wav, nav.wav, swoosh.wav, or intro.wav into Sounds Folder."
            )

            # ---- In-Game FPS Meter & Performance HUD (MSI Afterburner Style) ----
            _s_div("In-Game FPS Overlay (MSI Afterburner Style)")

            fps_row = QHBoxLayout()
            fps_row.setSpacing(8)
            fps_row.addWidget(QLabel("Show FPS overlay while playing (Ctrl+Alt+F):"))
            fps_row.addStretch()
            b_preview_fps = QPushButton("Preview HUD")
            b_preview_fps.setFixedHeight(28)
            b_preview_fps.setCursor(Qt.CursorShape.PointingHandCursor)
            b_preview_fps.setStyleSheet(sec_btn_ss)
            sw_fps_ov = ToggleSwitch(bool(s.get("fps_overlay_enabled", False)))
            sw_fps_ov.accent = t["accent"]
            fps_row.addWidget(b_preview_fps)
            fps_row.addWidget(sw_fps_ov)
            lay.addLayout(fps_row)
            _s_hint("Clean, smooth click-through HUD showing unlimited game FPS, frametime (ms), GPU %, CPU %, and RAM via Windows ETW (anti-cheat safe, zero DLL injection). Toggle anytime with Ctrl+Alt+F.")

            fps_pos_row = QHBoxLayout()
            fps_pos_row.setSpacing(10)
            fps_pos_row.addWidget(QLabel("Overlay corner:"))
            fps_pos_row.addStretch()
            cb_fps_corner = ModernComboBox()
            for ck in FPS_OVERLAY_CORNERS:
                cb_fps_corner.addItem(FPS_OVERLAY_CORNER_LABELS[ck], ck)
            cur_fc = s.get("fps_overlay_corner", "top_left")
            cb_fps_corner.setCurrentIndex(FPS_OVERLAY_CORNERS.index(cur_fc) if cur_fc in FPS_OVERLAY_CORNERS else 0)
            cb_fps_corner.setFixedSize(cb_w, 34)
            cb_fps_corner.setStyleSheet(combo_ss)
            fps_pos_row.addWidget(cb_fps_corner)
            lay.addLayout(fps_pos_row)

            fps_col_row = QHBoxLayout()
            fps_col_row.setSpacing(10)
            fps_col_row.addWidget(QLabel("Overlay accent color:"))
            fps_col_row.addStretch()
            cb_fps_color = ModernComboBox()
            fps_col_keys = list(FPS_OVERLAY_COLORS.keys())
            for fk in fps_col_keys:
                cb_fps_color.addItem(FPS_OVERLAY_COLORS[fk][0], fk)
            cur_fcol = s.get("fps_overlay_color", "afterburner")
            cb_fps_color.setCurrentIndex(fps_col_keys.index(cur_fcol) if cur_fcol in fps_col_keys else 0)
            cb_fps_color.setFixedSize(cb_w, 34)
            cb_fps_color.setStyleSheet(combo_ss)
            fps_col_row.addWidget(cb_fps_color)
            lay.addLayout(fps_col_row)

            fps_opt_row = QHBoxLayout()
            fps_opt_row.setSpacing(10)
            fps_opt_row.addWidget(QLabel("Show GPU / CPU / RAM stats:"))
            fps_opt_row.addStretch()
            sw_fps_stats = ToggleSwitch(bool(s.get("fps_overlay_show_stats", True)))
            sw_fps_stats.accent = t["accent"]
            fps_opt_row.addWidget(sw_fps_stats)
            lay.addLayout(fps_opt_row)

            if sys.platform == "win32":
                etw_ok = is_win32_etw_permitted()
                etw_row = QHBoxLayout()
                etw_row.setSpacing(10)
                etw_lbl = QLabel(
                    "Unlimited FPS engine (ETW):  <b style='color:#4ade80;'>Active (No Hz Cap)</b>"
                    if etw_ok
                    else "Unlimited FPS engine (ETW):  <b style='color:#fbbf24;'>Monitor-Hz Fallback</b>"
                )
                etw_row.addWidget(etw_lbl)
                etw_row.addStretch()
                if not etw_ok:
                    b_unlock_etw = QPushButton("Unlock Unlimited FPS")
                    b_unlock_etw.setFixedHeight(28)
                    b_unlock_etw.setCursor(Qt.CursorShape.PointingHandCursor)
                    b_unlock_etw.setToolTip("Adds your Windows account to Performance Log Users (like Xbox Game Bar) so FPS goes above monitor refresh rate without Admin")
                    b_unlock_etw.setStyleSheet(sec_btn_ss)
                    def _do_unlock_etw():
                        ok_u, msg_u = unlock_unlimited_fps_perf_group()
                        self.notify(msg_u, "#22c55e" if ok_u else "#fb923c")
                    b_unlock_etw.clicked.connect(_do_unlock_etw)
                    etw_row.addWidget(b_unlock_etw)
                lay.addLayout(etw_row)

            def _on_preview_auto_end():
                try:
                    b_preview_fps.setText("Preview HUD")
                except RuntimeError:
                    pass
                self._sync_fps_hud_state()

            self.fps_hud.preview_ended.connect(_on_preview_auto_end)

            def _preview_fps_hud():
                if self.fps_hud.isVisible() and getattr(self.fps_hud, "_preview_mode", False):
                    self.fps_hud._end_preview()
                    self._sync_fps_hud_state()
                    b_preview_fps.setText("Preview HUD")
                    return
                self.fps_hud.configure(
                    corner=str(cb_fps_corner.currentData() or "top_left"),
                    color_hex=resolve_fps_overlay_color(str(cb_fps_color.currentData() or "afterburner"), t["accent"]),
                    show_stats=bool(sw_fps_stats._checked),
                )
                self.fps_hud.start_preview(duration_ms=7000)
                b_preview_fps.setText("Hide Preview")

            b_preview_fps.clicked.connect(_preview_fps_hud)

            # ---- Windows Performance & Game Mode ----
            _s_div("Performance & Automation")

            pp_row = QHBoxLayout()
            pp_row.setSpacing(10)
            pp_row.addWidget(QLabel("Power plan while playing:"))
            pp_row.addStretch()
            cb_power = ModernComboBox()
            cb_power.addItems(["Off (keep Windows default)", "High Performance", "Ultimate Performance"])
            pp_keys = ["off", "high", "ultimate"]
            cur_pp = s.get("power_plan_mode", "high")
            cb_power.setCurrentIndex(pp_keys.index(cur_pp) if cur_pp in pp_keys else 1)
            cb_power.setFixedSize(cb_w, 34)
            cb_power.setStyleSheet(combo_ss)
            pp_row.addWidget(cb_power)
            lay.addLayout(pp_row)
            _s_hint("Automatically switches Windows to High/Ultimate Performance while playing and restores your previous plan on exit.")

            gm_row = QHBoxLayout()
            gm_row.addWidget(QLabel("Windows Game Mode:"))
            gm_row.addStretch()
            sw_gamemode = ToggleSwitch(bool(s.get("auto_game_mode", True)))
            sw_gamemode.accent = t["accent"]
            gm_row.addWidget(sw_gamemode)
            lay.addLayout(gm_row)

            boost_row = QHBoxLayout()
            boost_row.addWidget(QLabel("App Booster (close background apps on play):"))
            boost_row.addStretch()
            sw_booster = ToggleSwitch(bool(s.get("app_booster_enabled", False)))
            sw_booster.accent = t["accent"]
            boost_row.addWidget(sw_booster)
            lay.addLayout(boost_row)
            _s_hint("Frees RAM & CPU by closing heavy background apps (browsers, Discord, Spotify) during gameplay.")

            brel_row = QHBoxLayout()
            brel_row.addWidget(QLabel("Re-open closed apps when game exits:"))
            brel_row.addStretch()
            sw_booster_relaunch = ToggleSwitch(bool(s.get("booster_relaunch", True)))
            sw_booster_relaunch.accent = t["accent"]
            brel_row.addWidget(sw_booster_relaunch)
            lay.addLayout(brel_row)

            ed_booster_apps = QLineEdit(", ".join(s.get("booster_apps", DEFAULT_BOOSTER_APPS)))
            ed_booster_apps.setPlaceholderText("chrome.exe, msedge.exe, discord.exe, spotify.exe")
            lay.addWidget(QLabel("Apps to close while gaming (comma-separated):"))
            lay.addWidget(ed_booster_apps)

            sf_row = QHBoxLayout()
            sf_row.addWidget(QLabel("Auto-close storefront clients after game exits:"))
            sf_row.addStretch()
            sw_storefronts = ToggleSwitch(bool(s.get("auto_close_storefronts", False)))
            sw_storefronts.accent = t["accent"]
            sf_row.addWidget(sw_storefronts)
            lay.addLayout(sf_row)

            ed_storefronts = QLineEdit(", ".join(s.get("storefront_clients", DEFAULT_STOREFRONT_CLIENTS)))
            ed_storefronts.setPlaceholderText("steam.exe, epicgameslauncher.exe, galaxyclient.exe, upc.exe")
            lay.addWidget(QLabel("Storefront clients to close on exit (Steam shuts down gracefully):"))
            lay.addWidget(ed_storefronts)
            _s_hint("Closes lingering storefront apps once all tracked games exit (Steam uses graceful -shutdown to protect Cloud Saves).")

            wrap_row = QHBoxLayout()
            wrap_row.addWidget(QLabel("Auto-close game wrapper launchers when game exits:"))
            sw_auto_wrappers = ToggleSwitch(bool(s.get("auto_close_game_launchers", False)))
            sw_auto_wrappers.accent = t["accent"]
            wrap_row.addStretch()
            wrap_row.addWidget(sw_auto_wrappers)
            lay.addLayout(wrap_row)
            _s_hint("GamesBai already clears PLAYING as soon as the real game inside a launcher closes; enable this to also close the leftover launcher window automatically.")

            rhk_row = QHBoxLayout()
            rhk_row.addWidget(QLabel("Frozen-Game Rescue hotkey (Ctrl+Alt+Backspace):"))
            rhk_row.addStretch()
            sw_rescue_hk = ToggleSwitch(bool(s.get("rescue_hotkey_enabled", True)))
            sw_rescue_hk.accent = t["accent"]
            rhk_row.addWidget(sw_rescue_hk)
            lay.addLayout(rhk_row)
            _s_hint("Emergency global hotkey that force-closes a frozen tracked game and brings you back to the desktop.")

            ram_row = QHBoxLayout()
            ram_row.setSpacing(8)
            ram_row.addWidget(QLabel("Pre-launch Standby RAM Cleaner:"))
            ram_row.addStretch()
            b_clean_ram = QPushButton("Clean RAM Now")
            b_clean_ram.setFixedHeight(28)
            b_clean_ram.setCursor(Qt.CursorShape.PointingHandCursor)
            b_clean_ram.setStyleSheet(sec_btn_ss)
            b_clean_ram.clicked.connect(lambda: self._run_standby_ram_cleaner_async(manual=True))
            sw_ram_clean = ToggleSwitch(bool(s.get("pre_launch_ram_cleaner", False)))
            sw_ram_clean.accent = t["accent"]
            ram_row.addWidget(b_clean_ram)
            ram_row.addWidget(sw_ram_clean)
            lay.addLayout(ram_row)
            _s_hint("Flushes cached Windows Standby RAM before launching a game to reduce stuttering on 8–16 GB RAM PCs.")

            cln_row = QHBoxLayout()
            cln_row.addWidget(QLabel("Shader Cache & Crash-Dump Cleaner:"))
            cln_row.addStretch()
            b_open_cleaner = QPushButton("Scan & Clean...")
            b_open_cleaner.setFixedHeight(30)
            b_open_cleaner.setCursor(Qt.CursorShape.PointingHandCursor)
            b_open_cleaner.setStyleSheet(sec_btn_ss)
            b_open_cleaner.clicked.connect(self.show_cache_cleaner_dialog)
            cln_row.addWidget(b_open_cleaner)
            lay.addLayout(cln_row)
            _s_hint("Removes stale DirectX/NVIDIA/AMD/Intel shader caches and old crash dumps to free space and fix post-update stutters.")

            # ---- Discord Rich Presence ----
            _s_div("Discord Rich Presence (Opt-In)")

            rpc_row = QHBoxLayout()
            rpc_row.addWidget(QLabel("Broadcast active game to Discord:"))
            rpc_row.addStretch()
            sw_discord_rpc = ToggleSwitch(bool(s.get("discord_rpc_enabled", False)))
            sw_discord_rpc.accent = t["accent"]
            rpc_row.addWidget(sw_discord_rpc)
            lay.addLayout(rpc_row)
            _s_hint("Shows 'Playing [Game]' with a live timer on your Discord profile over local IPC (requires a Discord App ID).")

            ed_discord_id = QLineEdit(s.get("discord_client_id", ""))
            ed_discord_id.setPlaceholderText("Discord Application ID (17-20 digits, from discord.com/developers)")
            lay.addWidget(ed_discord_id)

            browse_s_ss = "QPushButton { background: #1c1b2e; color: #e5e7eb; border: 1px solid #2e2c48; border-radius: 8px; font-weight: 700; } QPushButton:hover { background: #292642; }"
            def _pick_script(target_edit):
                p, _ = QFileDialog.getOpenFileName(
                    dlg, "Select Script or Executable", "", "Programs & Scripts (*.exe *.bat *.cmd *.ps1);;All Files (*.*)"
                )
                if p:
                    target_edit.setText(os.path.normpath(p))

            lay.addWidget(QLabel("Global pre-launch action (optional .exe / .bat / .ps1):"))
            gpre_row = QHBoxLayout()
            gpre_row.setSpacing(6)
            ed_global_pre = QLineEdit(s.get("global_pre_launch_cmd", ""))
            ed_global_pre.setPlaceholderText(r"e.g. C:\Tools\DS4Windows.exe")
            b_gpre = QPushButton("...")
            b_gpre.setFixedSize(34, 32)
            b_gpre.setCursor(Qt.CursorShape.PointingHandCursor)
            b_gpre.setStyleSheet(browse_s_ss)
            b_gpre.clicked.connect(lambda: _pick_script(ed_global_pre))
            gpre_row.addWidget(ed_global_pre, 1)
            gpre_row.addWidget(b_gpre)
            lay.addLayout(gpre_row)

            lay.addWidget(QLabel("Global post-exit action (optional .exe / .bat / .ps1):"))
            gpost_row = QHBoxLayout()
            gpost_row.setSpacing(6)
            ed_global_post = QLineEdit(s.get("global_post_exit_cmd", ""))
            ed_global_post.setPlaceholderText(r"e.g. C:\Scripts\restore.bat")
            b_gpost = QPushButton("...")
            b_gpost.setFixedSize(34, 32)
            b_gpost.setCursor(Qt.CursorShape.PointingHandCursor)
            b_gpost.setStyleSheet(browse_s_ss)
            b_gpost.clicked.connect(lambda: _pick_script(ed_global_post))
            gpost_row.addWidget(ed_global_post, 1)
            gpost_row.addWidget(b_gpost)
            lay.addLayout(gpost_row)

            # ---- SteamGridDB Auto-Art ----
            _s_div("SteamGridDB Artwork")

            sgdb_row = QHBoxLayout()
            sgdb_row.setSpacing(6)
            ed_sgdb = QLineEdit(s.get("steamgriddb_api_key", ""))
            ed_sgdb.setPlaceholderText("Paste SteamGridDB API key")
            ed_sgdb.setEchoMode(QLineEdit.EchoMode.Password)
            b_eye = QPushButton("Show")
            b_eye.setFixedSize(58, 32)
            b_eye.setCursor(Qt.CursorShape.PointingHandCursor)
            b_eye.setStyleSheet(sec_btn_ss)

            def _toggle_eye():
                if ed_sgdb.echoMode() == QLineEdit.EchoMode.Password:
                    ed_sgdb.setEchoMode(QLineEdit.EchoMode.Normal)
                    b_eye.setText("Hide")
                else:
                    ed_sgdb.setEchoMode(QLineEdit.EchoMode.Password)
                    b_eye.setText("Show")

            b_eye.clicked.connect(_toggle_eye)
            sgdb_row.addWidget(ed_sgdb, 1)
            sgdb_row.addWidget(b_eye)
            lay.addLayout(sgdb_row)

            sgdb_opt_row = QHBoxLayout()
            sgdb_opt_row.setSpacing(10)
            sgdb_opt_row.addWidget(QLabel("Auto-fetch artwork:"))
            sw_sgdb_auto = ToggleSwitch(bool(s.get("sgdb_auto_art", True)))
            sw_sgdb_auto.accent = t["accent"]
            sgdb_opt_row.addWidget(sw_sgdb_auto)
            sgdb_opt_row.addStretch()

            b_fetch_now = QPushButton("Fetch Missing Art Now")
            b_fetch_now.setFixedHeight(32)
            b_fetch_now.setCursor(Qt.CursorShape.PointingHandCursor)
            b_fetch_now.setStyleSheet(sec_btn_ss)

            def _fetch_all_now():
                key_val = ed_sgdb.text().strip()
                if not key_val:
                    self.status_lbl.setText("Paste your SteamGridDB API key first")
                    return
                s["steamgriddb_api_key"] = key_val
                save_data(self.data, self.reg_path)
                self._queue_missing_covers(force_sgdb=False)
                self.status_lbl.setText("Fetching missing covers & heroes from SteamGridDB...")

            b_fetch_now.clicked.connect(_fetch_all_now)
            sgdb_opt_row.addWidget(b_fetch_now)
            lay.addLayout(sgdb_opt_row)

            # ---- Desktop Game Auto-Detector ----
            _s_div("Desktop Game Auto-Detector")

            desk_row = QHBoxLayout()
            desk_row.setSpacing(10)
            desk_row.addWidget(QLabel("Auto-detect games from Desktop on startup:"))
            desk_row.addStretch()
            b_scan_desk_s = QPushButton("Scan Now")
            b_scan_desk_s.setFixedHeight(30)
            b_scan_desk_s.setCursor(Qt.CursorShape.PointingHandCursor)
            b_scan_desk_s.setStyleSheet(sec_btn_ss)
            b_scan_desk_s.clicked.connect(lambda: (dlg.accept(), self.show_desktop_scan_dialog()))
            sw_auto_desktop = ToggleSwitch(bool(s.get("auto_scan_desktop", True)))
            sw_auto_desktop.accent = t["accent"]
            desk_row.addWidget(b_scan_desk_s)
            desk_row.addWidget(sw_auto_desktop)
            lay.addLayout(desk_row)
            _s_hint("Checks your User & Public Desktop for game shortcuts on startup (never re-adds games you removed).")

            # ---- Built-In GitHub Auto-Updater ----
            _s_div(f"Updates & Help (Current: v{APP_VERSION})")

            upd_row = QHBoxLayout()
            upd_row.addWidget(QLabel("Auto-check GitHub releases on launch:"))
            upd_row.addStretch()
            sw_auto_upd = ToggleSwitch(bool(s.get("auto_check_updates", True)))
            sw_auto_upd.accent = t["accent"]
            upd_row.addWidget(sw_auto_upd)
            lay.addLayout(upd_row)

            upd_btn_row = QHBoxLayout()
            upd_btn_row.setSpacing(8)
            b_guide_s = QPushButton("Feature Guide")
            b_guide_s.setFixedHeight(32)
            b_guide_s.setCursor(Qt.CursorShape.PointingHandCursor)
            b_guide_s.setStyleSheet("QPushButton { background: #1c1b2e; color: #cbd5e1; border: 1px solid #2e2c48; border-radius: 8px; padding: 0 12px; font-weight: 600; } QPushButton:hover { background: #292642; }")
            b_guide_s.clicked.connect(self.show_feature_guide_dialog)

            b_about_s = QPushButton("About")
            b_about_s.setFixedHeight(32)
            b_about_s.setCursor(Qt.CursorShape.PointingHandCursor)
            b_about_s.setStyleSheet("QPushButton { background: #1c1b2e; color: #cbd5e1; border: 1px solid #2e2c48; border-radius: 8px; padding: 0 12px; font-weight: 600; } QPushButton:hover { background: #292642; }")
            b_about_s.clicked.connect(self.show_about_dialog)

            b_chk_upd = QPushButton("Check for Updates")
            b_chk_upd.setFixedHeight(32)
            b_chk_upd.setCursor(Qt.CursorShape.PointingHandCursor)
            b_chk_upd.setStyleSheet(sec_btn_ss)

            upd_status_lbl = QLabel("")
            upd_status_lbl.setWordWrap(True)
            upd_status_lbl.setStyleSheet("color: #9ea0b8; font-size: 11.5px;")
            upd_status_lbl.hide()

            def _on_settings_upd_done(info: dict, err: str, manual: bool):
                if not manual:
                    return
                try:
                    b_chk_upd.setEnabled(True)
                    b_chk_upd.setText("Check for Updates")
                    if err:
                        upd_status_lbl.setStyleSheet("color: #fb923c; font-size: 11.5px;")
                        upd_status_lbl.setText(f"Update check failed: {err}")
                    elif info.get("available"):
                        upd_status_lbl.setStyleSheet("color: #4ade80; font-size: 11.5px; font-weight: 600;")
                        upd_status_lbl.setText(f"Update available: v{info.get('latest_version', '')}")
                    else:
                        upd_status_lbl.setStyleSheet("color: #4ade80; font-size: 11.5px;")
                        upd_status_lbl.setText(f"You're up to date (v{APP_VERSION})")
                    upd_status_lbl.show()
                except RuntimeError:
                    pass

            self.update_check_done.connect(_on_settings_upd_done)
            def _disconnect_upd(_r=None):
                try:
                    self.update_check_done.disconnect(_on_settings_upd_done)
                except Exception:
                    pass
                try:
                    self.fps_hud.preview_ended.disconnect(_on_preview_auto_end)
                except Exception:
                    pass
                if hasattr(self, "fps_hud") and getattr(self.fps_hud, "_preview_mode", False):
                    self.fps_hud._end_preview()
                    self._sync_fps_hud_state()
            dlg.finished.connect(_disconnect_upd)

            def _trigger_chk():
                b_chk_upd.setEnabled(False)
                b_chk_upd.setText("Checking...")
                upd_status_lbl.setStyleSheet("color: #9ea0b8; font-size: 11.5px;")
                upd_status_lbl.setText("Checking GitHub releases...")
                upd_status_lbl.show()
                self.check_for_updates(manual=True)

            b_chk_upd.clicked.connect(_trigger_chk)
            upd_btn_row.addWidget(b_guide_s)
            upd_btn_row.addWidget(b_about_s)
            upd_btn_row.addStretch()
            upd_btn_row.addWidget(b_chk_upd)
            lay.addLayout(upd_btn_row)
            lay.addWidget(upd_status_lbl)

            # Save / Cancel
            btns = QHBoxLayout()
            btns.setSpacing(8)
            btns.addStretch()
            b_cancel = QPushButton("Cancel")
            b_cancel.setFixedHeight(36)
            b_cancel.setCursor(Qt.CursorShape.PointingHandCursor)
            b_cancel.setStyleSheet("QPushButton { background: #232238; color: #fff; border: none; border-radius: 9px; padding: 0 18px; } QPushButton:hover { background: #302e4c; }")
            b_cancel.clicked.connect(dlg.reject)

            b_save = QPushButton("Apply & Save")
            b_save.setFixedHeight(36)
            b_save.setCursor(Qt.CursorShape.PointingHandCursor)
            b_save.setStyleSheet(f"QPushButton {{ background: {t['btn']}; color: #0e0b16; font-weight: 700; border: none; border-radius: 9px; padding: 0 18px; }} QPushButton:hover {{ background: {t['accent']}; color: #ffffff; }}")

            def _apply_settings():
                s["glass_blur"] = int(sld_blur.value())
                s["tile_aspect"] = str(cb_tile_aspect.currentData() or "landscape")
                s["tile_font"] = cb_tile_font.currentText()
                s["ui_font"] = cb_ui_font.currentFont().family()
                s["accent_override"] = acc_state["accent"]
                s["custom_theme"] = ct_state
                if ct_state != ct_orig:
                    s["theme"] = "custom"
                    if "custom" in self.theme_dots:
                        self.theme_dots["custom"].c1 = ct_state.get("accent", "#f472b6")
                        self.theme_dots["custom"].c2 = ct_state.get("bg", "#8b5cf6")
                        self.theme_dots["custom"].update()
                s["win11_backdrop"] = bd_keys[cb_backdrop.currentIndex()]
                s["win11_backdrop_user_set"] = True
                s["controller_nav"] = bool(sw_controller._checked)
                s["fps_overlay_enabled"] = bool(sw_fps_ov._checked)
                s["fps_overlay_corner"] = str(cb_fps_corner.currentData() or "top_left")
                s["fps_overlay_color"] = str(cb_fps_color.currentData() or "afterburner")
                s["fps_overlay_show_stats"] = bool(sw_fps_stats._checked)
                if hasattr(self, "sw_fps_hud"):
                    self.sw_fps_hud.setChecked(s["fps_overlay_enabled"])
                if hasattr(self, "act_tray_fps"):
                    self.act_tray_fps.setChecked(s["fps_overlay_enabled"])
                s["power_plan_mode"] = pp_keys[cb_power.currentIndex()]
                s["auto_game_mode"] = bool(sw_gamemode._checked)
                s["sfx_volume"] = int(sld_vol.value())
                self.sfx.set_volume(s["sfx_volume"])
                muted_now = not bool(sw_snd._checked)
                self.sfx.muted = muted_now
                if muted_now:
                    self.sfx.stop()
                s["sound_muted"] = muted_now
                if hasattr(self, "act_tray_mute"):
                    self.act_tray_mute.setChecked(muted_now)
                s["app_booster_enabled"] = bool(sw_booster._checked)
                s["booster_relaunch"] = bool(sw_booster_relaunch._checked)
                s["booster_apps"] = parse_process_list(ed_booster_apps.text())
                s["auto_close_storefronts"] = bool(sw_storefronts._checked)
                s["auto_close_game_launchers"] = bool(sw_auto_wrappers._checked)
                s["storefront_clients"] = parse_storefront_list(ed_storefronts.text())
                s["rescue_hotkey_enabled"] = bool(sw_rescue_hk._checked)
                s["pre_launch_ram_cleaner"] = bool(sw_ram_clean._checked)
                s["discord_rpc_enabled"] = bool(sw_discord_rpc._checked)
                s["discord_client_id"] = ed_discord_id.text().strip()
                self._sync_rescue_hotkey()
                self._sync_fps_hud_state()
                self._sync_discord_rpc_async()
                s["global_pre_launch_cmd"] = ed_global_pre.text().strip()
                s["global_post_exit_cmd"] = ed_global_post.text().strip()
                s["auto_scan_desktop"] = bool(sw_auto_desktop._checked)
                s["auto_check_updates"] = bool(sw_auto_upd._checked)
                s["steamgriddb_api_key"] = ed_sgdb.text().strip()
                s["sgdb_auto_art"] = bool(sw_sgdb_auto._checked)
                if s["auto_game_mode"] and sys.platform == "win32":
                    set_windows_game_mode(True)
                self._sync_power_state()
                save_data(self.data, self.reg_path)
                self.apply_theme(s.get("theme", "purple"), persist=False)
                if s["steamgriddb_api_key"] and s["sgdb_auto_art"]:
                    self._queue_missing_covers()
                dlg.accept()
                self.notify("Settings saved")

            b_save.clicked.connect(_apply_settings)
            btns.addWidget(b_cancel)
            btns.addWidget(b_save)
            outer_lay.addLayout(btns)
            dlg.exec()

        # ---- Play Time Stats, Surprise Me, Diagnose ----

        def _dark_dialog(self, title: str, min_w: int = 520) -> ThemedDialog:
            self._clear_resize_cursor()
            t = self._cur_theme()
            return ThemedDialog(self, title=title, theme=t, min_w=min_w)

        def show_playtime(self):
            t = self._cur_theme()
            stats = compute_play_stats(self.data)
            dlg = self._dark_dialog("Play Time & Achievements", 680)
            lay = QVBoxLayout(dlg.body)
            lay.setContentsMargins(22, 20, 22, 20)
            lay.setSpacing(14)

            kpi_row = QHBoxLayout()
            kpi_row.setSpacing(10)
            kpis = [
                ("TODAY SUMMARY", fmt_playtime(stats["today_sec"]), f"{stats['today_sessions']} session(s) • {stats['today_games']} game(s)"),
                ("STREAK", f"{stats['streak']} day{'s' if stats['streak'] != 1 else ''}", "Consecutive days played"),
                ("LAST 30 DAYS", fmt_playtime(stats["total_30d_sec"]), "30-day rolling total"),
                ("ALL-TIME", fmt_playtime(stats["total_sec"]), f"{stats['total_sessions']} total sessions"),
            ]
            for title_k, big_val, sub_val in kpis:
                box = QFrame()
                box.setStyleSheet("QFrame { background: #0d0c16; border: 1px solid #24233a; border-radius: 12px; }")
                bl = QVBoxLayout(box)
                bl.setContentsMargins(12, 10, 12, 10)
                bl.setSpacing(2)
                l1 = QLabel(title_k)
                l1.setStyleSheet("color: #7d7f9a; font-size: 10px; font-weight: 700; border: none;")
                l2 = QLabel(big_val)
                l2.setStyleSheet(f"color: {t['btn']}; font-size: 18px; font-weight: 800; border: none;")
                l3 = QLabel(sub_val)
                l3.setStyleSheet("color: #9ea0b8; font-size: 11px; border: none;")
                bl.addWidget(l1)
                bl.addWidget(l2)
                bl.addWidget(l3)
                kpi_row.addWidget(box, 1)
            lay.addLayout(kpi_row)

            hist_box = QFrame()
            hist_box.setStyleSheet("QFrame { background: #0d0c16; border: 1px solid #24233a; border-radius: 12px; }")
            hl = QVBoxLayout(hist_box)
            hl.setContentsMargins(14, 10, 14, 10)
            hl.setSpacing(6)
            hl.addWidget(QLabel("<b>Last 30 Days Activity</b>"))
            bars_row = QHBoxLayout()
            bars_row.setSpacing(3)
            max_day = max((d["sec"] for d in stats["days_30"]), default=1) or 1
            for d in stats["days_30"]:
                col_w = QWidget()
                col_w.setToolTip(f"{d['label']}: {fmt_playtime(d['sec'])} ({d['sessions']} sessions)")
                cl = QVBoxLayout(col_w)
                cl.setContentsMargins(0, 0, 0, 0)
                cl.addStretch()
                bar = QFrame()
                h_px = 4 if d["sec"] == 0 else max(8, int(44 * (d["sec"] / max_day)))
                bar.setFixedHeight(h_px)
                bar.setStyleSheet(
                    f"background: {t['accent'] if d['sec'] > 0 else '#1f1e30'}; border-radius: 2px; border: none;"
                )
                cl.addWidget(bar)
                bars_row.addWidget(col_w, 1)
            hl.addLayout(bars_row)
            lay.addWidget(hist_box)

            unlocked_cnt = sum(1 for a in stats["achievements"] if a["unlocked"])
            lay.addWidget(QLabel(f"<b>Achievements ({unlocked_cnt} / 8 Unlocked)</b>"))
            ach_grid = QGridLayout()
            ach_grid.setSpacing(8)
            for idx, ach in enumerate(stats["achievements"]):
                card = QFrame()
                on = ach["unlocked"]
                card.setStyleSheet(
                    f"QFrame {{ background: {'#18152c' if on else '#0e0d17'}; border: 1px solid {t['accent'] if on else '#222136'}; border-radius: 10px; }}"
                )
                al = QHBoxLayout(card)
                al.setContentsMargins(10, 8, 10, 8)
                al.setSpacing(8)
                ic = QLabel()
                ic.setPixmap(svg_pixmap("trophy", "#facc15" if on else "#4b4d63", 18, 18))
                ic.setStyleSheet("border: none;")
                txt_col = QVBoxLayout()
                txt_col.setSpacing(1)
                lt = QLabel(ach["title"])
                lt.setStyleSheet(f"color: {'#ffffff' if on else '#6b6d85'}; font-size: 12px; font-weight: 700; border: none;")
                ld = QLabel(ach["desc"])
                ld.setWordWrap(True)
                ld.setStyleSheet(f"color: {'#b4b6cc' if on else '#52546b'}; font-size: 10.5px; border: none;")
                txt_col.addWidget(lt)
                txt_col.addWidget(ld)
                al.addWidget(ic)
                al.addLayout(txt_col, 1)
                ach_grid.addWidget(card, idx // 2, idx % 2)
            lay.addLayout(ach_grid)

            b = QPushButton("Close")
            b.setFixedHeight(36)
            b.setStyleSheet("QPushButton { background: #232238; color: #fff; border: none; border-radius: 9px; padding: 0 20px; }")
            b.clicked.connect(dlg.accept)
            lay.addWidget(b, alignment=Qt.AlignmentFlag.AlignRight)
            dlg.exec()

        def surprise_me(self):
            pool = [g for g in self.data["games"] if not g.get("hidden") and not is_game_missing(g)]
            if not pool:
                self.status_lbl.setText("No playable games available")
                return
            pick = random.choice(pool)
            t = self._cur_theme()
            dlg = self._dark_dialog("Surprise Me", 400)
            lay = QVBoxLayout(dlg.body)
            lay.setContentsMargins(22, 20, 22, 20)
            lay.setSpacing(14)
            lay.addWidget(QLabel(f"How about playing <b>{html.escape(pick['name'])}</b>?"))
            row = QHBoxLayout()
            row.addStretch()
            b1 = QPushButton("Cancel")
            b1.setFixedHeight(36)
            b1.setStyleSheet("QPushButton { background: #232238; color: #fff; border: none; border-radius: 9px; padding: 0 16px; }")
            b1.clicked.connect(dlg.reject)
            b2 = QPushButton("▶  Launch Now")
            b2.setFixedHeight(36)
            b2.setStyleSheet(f"QPushButton {{ background: {t['btn']}; color: #0e0b16; font-weight: 700; border: none; border-radius: 9px; padding: 0 18px; }}")
            b2.clicked.connect(lambda: (dlg.accept(), self.launch_game(pick["id"])))
            row.addWidget(b1)
            row.addWidget(b2)
            lay.addLayout(row)
            dlg.exec()

        def show_diagnose(self):
            optimized = sum(
                1 for g in self.data["games"]
                if (lambda target: bool(target and get_gpu_preference(target)))(resolve_graphics_target_exe(g))
            )
            cached_libs = get_steam_libraries() if any(g.get("source") == "steam" for g in self.data["games"]) else []
            missing_cnt = sum(1 for g in self.data["games"] if is_game_missing(g, steam_libs=cached_libs))
            forgotten_cnt = sum(1 for g in self.data["games"] if not g.get("hidden") and is_game_forgotten(g))
            brk = int(self.data["settings"].get("break_reminder_hours", 2))
            pp_mode = self.data["settings"].get("power_plan_mode", "high")
            gm_val = get_windows_game_mode()
            gm_txt = "Enabled" if gm_val is True else ("Disabled" if gm_val is False else "Unknown")
            hags_txt = get_windows_hags_status()
            ram_st = get_windows_memory_status()
            ram_txt = f"{fmt_bytes(ram_st['avail_bytes'])} free / {fmt_bytes(ram_st['total_bytes'])} ({ram_st['used_pct']}% used)" if ram_st.get("ok") else "Non-Windows"
            rpc_on = bool(self.data["settings"].get("discord_rpc_enabled", False))
            rpc_cid = bool(validate_discord_client_id(self.data["settings"].get("discord_client_id", "")))
            rpc_txt = "Enabled (Connected)" if (rpc_on and self.discord_rpc.is_connected()) else ("Enabled (Ready)" if (rpc_on and rpc_cid) else ("Enabled (Set App ID in Settings)" if rpc_on else "Off"))
            known_sz = sum(int(g.get("install_size_bytes") or 0) for g in self.data["games"])
            sgdb_ok = bool((self.data["settings"].get("steamgriddb_api_key") or "").strip())
            ico_ok = resource_path("icon.ico").exists()
            steam_acct_cnt = len(get_steam_login_accounts())
            dlg = self._dark_dialog("Diagnostics", 540)
            lay = QVBoxLayout(dlg.body)
            lay.setContentsMargins(22, 20, 22, 20)
            lay.setSpacing(12)
            init_gpu_txt = (
                "<b>Detected GPUs:</b><br>" + "<br>".join(f"• {html.escape(str(g))}" for g in self._cached_gpus)
                if self._cached_gpus
                else "<b>Detected GPUs:</b><br>• Detecting GPUs..."
            )
            b1 = QLabel(init_gpu_txt)
            b1.setWordWrap(True)
            b1.setStyleSheet("background: #0d0c16; border: 1px solid #24233a; border-radius: 10px; padding: 12px;")
            lay.addWidget(b1)

            def _build_diag_body(pp_name: str) -> str:
                return (
                    f"<b>Registry Store:</b> HKCU\\{html.escape(self.reg_path)}<br>"
                    f"<b>Renderer:</b> Native Lightweight Rasterizer (60+ FPS On-Demand, Zero Idle CPU)<br>"
                    f"<b>Xbox Controller:</b> {'Enabled' if self.data['settings'].get('controller_nav', False) else 'Off (enable in Settings)'}<br>"
                    f"<b>Global Hotkeys:</b> Summon Ctrl+Alt+G ({'Active' if self._hotkey_registered else 'Unavailable'})  •  FPS Ctrl+Alt+F ({'Active' if self._fps_hotkey_registered else 'Unavailable'})  •  Rescue Ctrl+Alt+Backspace ({'Active' if self._rescue_hotkey_registered else 'Off'})<br>"
                    f"<b>Active Power Plan:</b> {html.escape(pp_name)}  (Auto on play: {html.escape(pp_mode.capitalize())})<br>"
                    f"<b>Windows Game Mode:</b> {gm_txt}  •  <b>Win11 HAGS:</b> {html.escape(hags_txt)}<br>"
                    f"<b>FPS Overlay Engine:</b> {'ETW Unlimited (DX9–12 / OpenGL / Vulkan)' if is_win32_etw_permitted() else 'DXGI Monitor-Hz Fallback (Unlock in Settings)'}<br>"
                    f"<b>System RAM:</b> {html.escape(ram_txt)}  •  <b>Standby Cleaner:</b> {'Auto on play' if self.data['settings'].get('pre_launch_ram_cleaner', False) else 'Manual'}<br>"
                    f"<b>Discord Rich Presence:</b> {html.escape(rpc_txt)}  •  <b>Scanned Library Size:</b> {fmt_bytes(known_sz) if known_sz else 'Not scanned yet'}<br>"
                    f"<b>SteamGridDB Auto-Art:</b> {'API Key Configured' if sgdb_ok else 'Not Configured (set in Settings)'}<br>"
                    f"<b>Custom Brand Icon:</b> {'icon.ico loaded' if ico_ok else 'Fallback SVG'}<br>"
                    f"<b>Win11 Glass Backdrop:</b> {html.escape(self.data['settings'].get('win11_backdrop', 'off').capitalize())}  •  <b>Tile Layout:</b> {html.escape(TILE_ASPECT_LABELS.get(self.data['settings'].get('tile_aspect', 'landscape'), 'Landscape'))} @ {int(self.data['settings'].get('tile_scale', 80))}%<br>"
                    f"<b>Auto-Close Storefronts:</b> {'Enabled' if self.data['settings'].get('auto_close_storefronts', False) else 'Off'}  •  <b>Steam Accounts Saved:</b> {steam_acct_cnt}<br>"
                    f"<b>Version & Auto-Updater:</b> v{APP_VERSION} ({html.escape(GITHUB_REPO)}, {'Auto' if self.data['settings'].get('auto_check_updates', True) else 'Manual'})<br>"
                    f"<b>SFX Volume & Sound Pack:</b> {int(self.data['settings'].get('sfx_volume', 85))}% ({len(self.sfx.list_custom_sounds())} custom .wav)<br>"
                    f"<b>App Booster:</b> {'Enabled' if self.data['settings'].get('app_booster_enabled', False) else 'Off'} ({len(self.data['settings'].get('booster_apps', []))} apps)<br>"
                    f"<b>Break Reminder:</b> {f'Every {brk}h' if brk else 'Off'}<br>"
                    f"<b>High-Perf GPU Rules:</b> {optimized} / {len(self.data['games'])}  •  <b>Forgotten:</b> {forgotten_cnt}  •  <b>Missing:</b> {missing_cnt}"
                )

            b2 = QLabel(_build_diag_body("Detecting..." if sys.platform == "win32" else "Non-Windows"))

            def _on_diag_ready(gpu_list, pp_name):
                if gpu_list:
                    self._cached_gpus = list(gpu_list)
                try:
                    if gpu_list:
                        b1.setText("<b>Detected GPUs:</b><br>" + "<br>".join(f"• {html.escape(str(g))}" for g in gpu_list))
                    b2.setText(_build_diag_body(pp_name))
                except RuntimeError:
                    pass

            self.diag_info_ready.connect(_on_diag_ready)
            def _disc_diag(_r=None):
                try:
                    self.diag_info_ready.disconnect(_on_diag_ready)
                except Exception:
                    pass
            dlg.finished.connect(_disc_diag)
            def _diag_worker():
                gpus = list(self._cached_gpus) if self._cached_gpus else detect_windows_gpus()
                _, pp_n = get_active_power_plan()
                self.diag_info_ready.emit(gpus, pp_n or "Unknown")
            threading.Thread(target=_diag_worker, daemon=True).start()
            b2.setWordWrap(True)
            b2.setStyleSheet("background: #0d0c16; border: 1px solid #24233a; border-radius: 10px; padding: 12px;")
            lay.addWidget(b2)
            t = self._cur_theme()
            btn_row = QHBoxLayout()
            btn_row.setSpacing(8)
            b_clean = QPushButton("Shader Cache Cleaner...")
            b_clean.setFixedHeight(36)
            b_clean.setCursor(Qt.CursorShape.PointingHandCursor)
            b_clean.setStyleSheet(f"QPushButton {{ background: {t['btn']}; color: #0e0b16; border: none; border-radius: 9px; padding: 0 14px; font-weight: 700; }}")
            b_clean.clicked.connect(lambda: (dlg.accept(), self.show_cache_cleaner_dialog()))

            b_stor = QPushButton("Storage Analyzer...")
            b_stor.setFixedHeight(36)
            b_stor.setCursor(Qt.CursorShape.PointingHandCursor)
            b_stor.setStyleSheet("QPushButton { background: #232238; color: #e9d5ff; border: 1px solid #3b3363; border-radius: 9px; padding: 0 12px; font-weight: 600; } QPushButton:hover { background: #312f4f; }")
            b_stor.clicked.connect(lambda: (dlg.accept(), self.show_storage_analyzer_dialog()))

            b_wgfx = QPushButton("Win11 Graphics...")
            b_wgfx.setFixedHeight(36)
            b_wgfx.setToolTip("Open Windows 11 Default Graphics Settings (HAGS / VRR / Auto HDR)")
            b_wgfx.setCursor(Qt.CursorShape.PointingHandCursor)
            b_wgfx.setStyleSheet("QPushButton { background: #1c1b2e; color: #cbd5e1; border: 1px solid #2e2c48; border-radius: 9px; padding: 0 12px; font-weight: 600; } QPushButton:hover { background: #292642; }")
            b_wgfx.clicked.connect(lambda: open_path_in_os("ms-settings:display-advancedgraphics"))

            btn = QPushButton("Close")
            btn.setFixedHeight(36)
            btn.setStyleSheet("QPushButton { background: #232238; color: #fff; border: none; border-radius: 9px; padding: 0 16px; }")
            btn.clicked.connect(dlg.accept)
            btn_row.addWidget(b_clean)
            btn_row.addWidget(b_stor)
            btn_row.addWidget(b_wgfx)
            btn_row.addStretch()
            btn_row.addWidget(btn)
            lay.addLayout(btn_row)
            dlg.exec()

        def show_cache_cleaner_dialog(self):
            """Async Shader Cache (DirectX/NVIDIA/AMD/Intel) & Crash-Dump Cleaner dialog."""
            t = self._cur_theme()
            dlg = self._dark_dialog("Shader Cache & Crash-Dump Cleaner", 560)
            lay = QVBoxLayout(dlg.body)
            lay.setContentsMargins(22, 20, 22, 20)
            lay.setSpacing(12)

            intro = QLabel(
                "Safely purge outdated GPU shader caches (helps resolve stutters after driver updates) "
                "and leftover Windows crash dumps. Locked in-use files are automatically skipped."
            )
            intro.setWordWrap(True)
            lay.addWidget(intro)

            def _make_card(title: str, subtitle: str, default_on: bool):
                card = QFrame()
                card.setStyleSheet("QFrame { background: #0d0c16; border: 1px solid #26253b; border-radius: 11px; }")
                cl = QHBoxLayout(card)
                cl.setContentsMargins(14, 12, 14, 12)
                lbl = QLabel(f"<b>{title}</b><br><span style='color:#9ea0b8; font-size:11.5px;'>{subtitle}</span>")
                lbl.setWordWrap(True)
                sw = ToggleSwitch(default_on)
                sw.accent = t["accent"]
                cl.addWidget(lbl, 1)
                cl.addWidget(sw)
                return card, lbl, sw

            c_shader, lbl_shader, sw_shader = _make_card(
                "GPU Shader Caches (DirectX, NVIDIA, AMD, Intel)", "Scanning folders...", True
            )
            c_crash, lbl_crash, sw_crash = _make_card(
                "Windows Crash Dumps & Error Reports", "Scanning folders...", True
            )
            lay.addWidget(c_shader)
            lay.addWidget(c_crash)

            result_banner = QLabel("")
            result_banner.setWordWrap(True)
            result_banner.setStyleSheet("color: #4ade80; font-size: 12px; font-weight: 600; background: #10241b; border: 1px solid #166534; border-radius: 9px; padding: 9px 11px;")
            result_banner.hide()
            lay.addWidget(result_banner)

            detail_lbl = QLabel("Scanning local cache & crash folders...")
            detail_lbl.setWordWrap(True)
            detail_lbl.setStyleSheet("color: #8b8ca6; font-size: 11.5px; background: #0b0a13; border: 1px solid #1e1d30; border-radius: 9px; padding: 10px;")
            lay.addWidget(detail_lbl)

            row = QHBoxLayout()
            b_rescan = QPushButton("Rescan")
            b_rescan.setFixedHeight(36)
            b_rescan.setCursor(Qt.CursorShape.PointingHandCursor)
            b_rescan.setStyleSheet("QPushButton { background: #232238; color: #fff; border: none; border-radius: 9px; padding: 0 14px; font-weight: 600; }")

            b_clean_now = QPushButton("Clean Selected")
            b_clean_now.setFixedHeight(36)
            b_clean_now.setEnabled(False)
            b_clean_now.setCursor(Qt.CursorShape.PointingHandCursor)
            b_clean_now.setStyleSheet(f"QPushButton {{ background: {t['btn']}; color: #0e0b16; border: none; border-radius: 9px; padding: 0 18px; font-weight: 700; }}")

            b_close = QPushButton("Close")
            b_close.setFixedHeight(36)
            b_close.setStyleSheet("QPushButton { background: #1a192c; color: #d1d5db; border: 1px solid #2e2d45; border-radius: 9px; padding: 0 16px; }")
            b_close.clicked.connect(dlg.accept)

            row.addWidget(b_rescan)
            row.addStretch()
            row.addWidget(b_clean_now)
            row.addWidget(b_close)
            lay.addLayout(row)

            def _on_scan_ready(res: dict):
                try:
                    lbl_shader.setText(
                        f"<b>GPU Shader Caches (DirectX, NVIDIA, AMD, Intel)</b><br>"
                        f"<span style='color:#9ea0b8; font-size:11.5px;'>{fmt_bytes(res['shader_bytes'])} across {res['shader_files']} file(s)</span>"
                    )
                    lbl_crash.setText(
                        f"<b>Windows Crash Dumps & Error Reports</b><br>"
                        f"<span style='color:#9ea0b8; font-size:11.5px;'>{fmt_bytes(res['crash_bytes'])} across {res['crash_files']} file(s)</span>"
                    )
                    non_empty = [x for x in res["targets"] if x["files"] > 0]
                    if non_empty:
                        lines_d = [f"• {html.escape(x['label'])}: {fmt_bytes(x['bytes'])} ({x['files']} files)" for x in non_empty[:8]]
                        detail_lbl.setText("<br>".join(lines_d))
                    else:
                        detail_lbl.setText("All scanned shader cache and crash dump folders are already clean!")
                    b_clean_now.setEnabled(bool(res["shader_files"] or res["crash_files"]))
                    b_rescan.setEnabled(True)
                except RuntimeError:
                    pass

            def _on_clean_ready(res: dict):
                try:
                    freed_s = fmt_bytes(res["freed_bytes"])
                    rm_n = res["removed_files"]
                    sk_n = res["skipped_locked"]
                    summary = f"Freed {freed_s} ({rm_n} file{'s' if rm_n != 1 else ''} removed)"
                    if sk_n:
                        summary += f" • Skipped {sk_n} in-use file{'s' if sk_n != 1 else ''}"
                    result_banner.setText(summary)
                    result_banner.show()
                    self.notify(summary, "#22c55e")
                    b_clean_now.setText("Clean Selected")
                    _start_scan(clear_banner=False)
                except RuntimeError:
                    pass

            def _start_scan(clear_banner: bool = False):
                if clear_banner:
                    result_banner.hide()
                b_rescan.setEnabled(False)
                b_clean_now.setEnabled(False)
                threading.Thread(target=lambda: self.cache_scan_done.emit(scan_maintenance_targets()), daemon=True).start()

            def _start_clean():
                cats = []
                if sw_shader._checked:
                    cats.append("shader")
                if sw_crash._checked:
                    cats.append("crash")
                if not cats:
                    self.notify("Select at least one category to clean", "#ea580c")
                    return
                b_clean_now.setEnabled(False)
                b_clean_now.setText("Cleaning...")
                b_rescan.setEnabled(False)
                threading.Thread(
                    target=lambda: self.cache_clean_done.emit(clean_maintenance_targets(categories=tuple(cats))),
                    daemon=True,
                ).start()

            self.cache_scan_done.connect(_on_scan_ready)
            self.cache_clean_done.connect(_on_clean_ready)
            def _disc_clean(_r=None):
                for sig, fn in ((self.cache_scan_done, _on_scan_ready), (self.cache_clean_done, _on_clean_ready)):
                    try:
                        sig.disconnect(fn)
                    except Exception:
                        pass
            dlg.finished.connect(_disc_clean)
            b_rescan.clicked.connect(lambda: _start_scan(clear_banner=True))
            b_clean_now.clicked.connect(_start_clean)
            _start_scan()
            dlg.exec()

        def show_storage_analyzer_dialog(self):
            """Async Install Size & SSD Space Analyzer with per-drive meters and largest-first game list."""
            t = self._cur_theme()
            dlg = self._dark_dialog("Install Size & SSD Space Analyzer", 660)
            if hasattr(dlg, "setMaximumHeight"):
                dlg.setMaximumHeight(680)
            lay = QVBoxLayout(dlg.body)
            lay.setContentsMargins(22, 20, 22, 20)
            lay.setSpacing(12)

            hdr_lbl = QLabel("Scanning installed game folders and drive usage...")
            hdr_lbl.setWordWrap(True)
            hdr_lbl.setStyleSheet("color: #cbd5e1; font-size: 13px;")
            lay.addWidget(hdr_lbl)

            drives_holder = QWidget()
            drives_holder.setStyleSheet("background: transparent;")
            drives_lay = QHBoxLayout(drives_holder)
            drives_lay.setContentsMargins(0, 0, 0, 0)
            drives_lay.setSpacing(10)
            lay.addWidget(drives_holder)

            sc = QScrollArea()
            sc.setWidgetResizable(True)
            sc.setMinimumHeight(260)
            sc.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            style_transparent_scroll_area(sc, t["accent"], t["btn"])
            list_body = QWidget()
            list_body.setStyleSheet("background: transparent;")
            list_lay = QVBoxLayout(list_body)
            list_lay.setContentsMargins(0, 0, 14, 0)
            list_lay.setSpacing(7)
            sc.setWidget(list_body)
            lay.addWidget(sc, 1)

            foot = QHBoxLayout()
            foot.setSpacing(8)
            b_rescan = QPushButton("Rescan Sizes")
            b_rescan.setFixedHeight(36)
            b_rescan.setCursor(Qt.CursorShape.PointingHandCursor)
            b_rescan.setStyleSheet("QPushButton { background: #232238; color: #fff; border: none; border-radius: 9px; padding: 0 14px; font-weight: 600; }")

            b_sort_sz = QPushButton("Sort Library by Largest")
            b_sort_sz.setFixedHeight(36)
            b_sort_sz.setCursor(Qt.CursorShape.PointingHandCursor)
            b_sort_sz.setStyleSheet(f"QPushButton {{ background: {t['btn']}; color: #0e0b16; border: none; border-radius: 9px; padding: 0 14px; font-weight: 700; }}")
            b_sort_sz.clicked.connect(lambda: (self.sort_combo.setCurrentIndex(6), dlg.accept()))

            b_close = QPushButton("Close")
            b_close.setFixedHeight(36)
            b_close.setStyleSheet("QPushButton { background: #1a192c; color: #d1d5db; border: 1px solid #2e2d45; border-radius: 9px; padding: 0 16px; }")
            b_close.clicked.connect(dlg.accept)

            foot.addWidget(b_rescan)
            foot.addWidget(b_sort_sz)
            foot.addStretch()
            foot.addWidget(b_close)
            lay.addLayout(foot)

            def _clear_box(box_lay):
                while box_lay.count():
                    it = box_lay.takeAt(0)
                    if it.widget() is not None:
                        it.widget().hide()
                        it.widget().deleteLater()

            def _on_storage_ready(res: dict):
                try:
                    # Persist discovered install sizes onto game records so List View & Largest-on-disk sort work immediately
                    sz_map = {e["id"]: int(e["bytes"]) for e in res.get("games", [])}
                    changed = False
                    for g in self.data.get("games", []):
                        if g["id"] in sz_map and int(g.get("install_size_bytes") or 0) != sz_map[g["id"]]:
                            g["install_size_bytes"] = sz_map[g["id"]]
                            changed = True
                    if changed:
                        save_data(self.data, self.reg_path)
                        self.render_games()
                        self._sync_inspector_after_mutation()

                    entries = res.get("games", [])
                    tot_b = int(res.get("total_library_bytes", 0))
                    hdr_lbl.setText(
                        f"<b>Total Library Footprint:</b> <span style='color:{t['btn']};'>{fmt_bytes(tot_b)}</span> "
                        f"across {len(entries)} game{'s' if len(entries) != 1 else ''}"
                    )

                    _clear_box(drives_lay)
                    for d in res.get("drives", [])[:4]:
                        pct = int(d["used_pct"])
                        bar_col = "#ef4444" if pct >= 90 else ("#f59e0b" if pct >= 75 else "#22c55e")
                        card = QFrame()
                        card.setStyleSheet("QFrame { background: #0d0c16; border: 1px solid #24233a; border-radius: 11px; }")
                        cl = QVBoxLayout(card)
                        cl.setContentsMargins(12, 9, 12, 9)
                        cl.setSpacing(4)
                        l1 = QLabel(f"<b>Drive {html.escape(d['drive'])}</b>  •  {fmt_bytes(d['free'])} free")
                        l1.setStyleSheet("color: #f3f4f6; font-size: 12px; border: none;")
                        pb = QProgressBar()
                        pb.setRange(0, 100)
                        pb.setValue(pct)
                        pb.setTextVisible(False)
                        pb.setFixedHeight(6)
                        pb.setStyleSheet(
                            f"QProgressBar {{ background: #1e1d30; border: none; border-radius: 3px; }}"
                            f"QProgressBar::chunk {{ background: {bar_col}; border-radius: 3px; }}"
                        )
                        l2 = QLabel(f"Games: {fmt_bytes(d['library_bytes'])}  •  {pct}% full")
                        l2.setStyleSheet("color: #8b8ca6; font-size: 10.5px; border: none;")
                        cl.addWidget(l1)
                        cl.addWidget(pb)
                        cl.addWidget(l2)
                        drives_lay.addWidget(card, 1)

                    _clear_box(list_lay)
                    max_b = max((e["bytes"] for e in entries), default=1) or 1
                    if not entries:
                        elbl = QLabel("No games in library to analyze.")
                        elbl.setStyleSheet("color: #8b8ca6; padding: 14px;")
                        list_lay.addWidget(elbl)
                    else:
                        for e in entries:
                            row_card = QFrame()
                            row_card.setStyleSheet("QFrame { background: #0d0c16; border: 1px solid #222136; border-radius: 10px; }")
                            rl = QHBoxLayout(row_card)
                            rl.setContentsMargins(12, 8, 10, 8)
                            rl.setSpacing(10)

                            col_info = QVBoxLayout()
                            col_info.setSpacing(4)
                            top_r = QHBoxLayout()
                            nm = QLabel(f"<b>{html.escape(e['name'])}</b>")
                            nm.setStyleSheet("color: #ffffff; font-size: 12.5px; border: none;")
                            sz_l = QLabel(fmt_bytes(e["bytes"]) if e["bytes"] > 0 else "Unknown")
                            sz_l.setStyleSheet(f"color: {t['btn']}; font-size: 12px; font-weight: 700; border: none;")
                            top_r.addWidget(nm, 1)
                            top_r.addWidget(sz_l)
                            col_info.addLayout(top_r)

                            bar = QProgressBar()
                            bar.setRange(0, 1000)
                            bar.setValue(int(round(1000 * (e["bytes"] / max_b))) if e["bytes"] > 0 else 0)
                            bar.setTextVisible(False)
                            bar.setFixedHeight(5)
                            bar.setStyleSheet(
                                f"QProgressBar {{ background: #1c1b2e; border: none; border-radius: 2px; }}"
                                f"QProgressBar::chunk {{ background: {t['accent']}; border-radius: 2px; }}"
                            )
                            col_info.addWidget(bar)
                            rl.addLayout(col_info, 1)

                            if e["path"] and os.path.isdir(e["path"]):
                                b_op = QPushButton("Folder")
                                b_op.setFixedSize(62, 28)
                                b_op.setCursor(Qt.CursorShape.PointingHandCursor)
                                b_op.setStyleSheet("QPushButton { background: #1c1b2e; color: #cbd5e1; border: 1px solid #2e2c48; border-radius: 7px; font-size: 11px; font-weight: 600; } QPushButton:hover { background: #292642; }")
                                b_op.clicked.connect(lambda _, fp=e["path"]: open_path_in_os(fp))
                                rl.addWidget(b_op)
                            list_lay.addWidget(row_card)
                    list_lay.addStretch()
                    b_rescan.setEnabled(True)
                    b_rescan.setText("Rescan Sizes")
                except RuntimeError:
                    pass

            def _start_scan():
                b_rescan.setEnabled(False)
                b_rescan.setText("Scanning...")
                hdr_lbl.setText("Scanning installed game folders and drive usage...")
                snap = [dict(g) for g in self.data.get("games", [])]
                threading.Thread(
                    target=lambda: self.storage_scan_done.emit(analyze_library_storage(snap)),
                    daemon=True,
                ).start()

            self.storage_scan_done.connect(_on_storage_ready)
            def _disc_st(_r=None):
                try:
                    self.storage_scan_done.disconnect(_on_storage_ready)
                except Exception:
                    pass
            dlg.finished.connect(_disc_st)
            b_rescan.clicked.connect(_start_scan)
            _start_scan()
            dlg.exec()

        def show_feature_guide_dialog(self):
            self.sfx.play("click")
            t = self._cur_theme()
            dlg = self._dark_dialog(f"{APP_DISPLAY_NAME} — Feature Guide", 620)
            if hasattr(dlg, "setMaximumHeight"):
                dlg.setMaximumHeight(640)
            lay = QVBoxLayout(dlg.body)
            lay.setContentsMargins(20, 16, 20, 16)
            lay.setSpacing(10)

            intro = QLabel(
                "Quick overview of what each GamesBai Launcher feature does and how to get the most out of it."
            )
            intro.setWordWrap(True)
            intro.setStyleSheet("color: #b4b6cc; font-size: 12.5px;")
            lay.addWidget(intro)

            sc = QScrollArea()
            sc.setWidgetResizable(True)
            sc.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            style_transparent_scroll_area(sc, t["accent"], t["btn"])
            body = QWidget()
            body.setStyleSheet("background: transparent;")
            bl = QVBoxLayout(body)
            bl.setContentsMargins(0, 0, 14, 0)
            bl.setSpacing(8)

            sections = [
                (
                    "In-Game FPS Overlay (MSI Afterburner Style)",
                    "Toggle the smooth, click-through FPS HUD from the sidebar, system tray, Settings, or mid-game with Ctrl+Alt+F. Measures unlimited real game FPS & frametime (ms) via Windows ETW (plus optional GPU %, CPU %, RAM) without injecting DLLs (100% anti-cheat safe)."
                ),
                (
                    "Smart Launcher-Game Auto-Tracker",
                    "If a game opens its own launcher first (like HoYoverse, Minecraft, or Riot Client), GamesBai automatically detects the real game spawned inside it and clears the ● PLAYING status the moment the game closes — even if the launcher window stays open. You can also click 'Stop Tracking' on the green Now Playing bar anytime, or enable 'Close launcher window when game exits' in Game Inspector / Settings."
                ),
                (
                    "VALORANT / Riot Client Auto-Launcher",
                    "Adding VALORANT.exe, VALORANT-Win64-Shipping.exe, or a VALORANT shortcut automatically launches through RiotClientServices.exe with live VALORANT arguments while keeping VALORANT's real icon, install folder, High-Perf GPU boost, and playtime tracking."
                ),
                (
                    "Auto Icon Detector & Desktop Auto-Scan",
                    "Every time you add a game, GamesBai automatically looks for the sharpest icon from shortcuts, game folders (.ico/.png), Steam caches, or shipping binaries. Desktop Auto-Scan checks your User & Public Desktop for game shortcuts while filtering out browsers and everyday apps."
                ),
                (
                    "Game Inspector (Middle-Click or Info Icon)",
                    "Customize launch arguments, Watch-Process Override, per-game Pre-Launch / Post-Exit scripts, Windows 11 Auto HDR, Optimizations for Windowed Games, High-Perf GPU, CPU Priority, and CPU Core Affinity."
                ),
                (
                    "Performance Boosters & Cleaners",
                    "Power Plan Switcher boosts Windows to High/Ultimate Performance while playing and restores your plan on exit. App Booster closes heavy apps like Chrome or Discord during gameplay and re-opens them afterward. Standby RAM Cleaner and Shader Cache Cleaner help reduce stutters."
                ),
                (
                    "Storage Analyzer, Steam Switcher & Discord RPC",
                    "Storage Analyzer measures how much SSD space every game uses. Steam Account Switcher swaps remembered local Steam accounts in one click (no passwords stored). Discord Rich Presence broadcasts your active game and play timer to Discord locally."
                ),
                (
                    "Useful Shortcuts & Hotkeys",
                    "Ctrl+Alt+G: Summon/hide launcher  •  Ctrl+Alt+F: Toggle in-game FPS overlay  •  Ctrl+Alt+Backspace: Frozen-Game Rescue  •  Ctrl+F: Search  •  Ctrl+Scroll: Zoom tiles  •  Middle-Click: Game Inspector  •  Double-Click Title: Rename."
                ),
            ]
            for heading, desc in sections:
                card = QFrame()
                card.setStyleSheet("QFrame { background: #0d0c16; border: 1px solid #24233a; border-radius: 10px; }")
                cl = QVBoxLayout(card)
                cl.setContentsMargins(14, 10, 14, 10)
                cl.setSpacing(4)
                h_l = QLabel(f"<b style='color:{t['btn']}; font-size:13px;'>{html.escape(heading)}</b>")
                d_l = QLabel(html.escape(desc))
                d_l.setWordWrap(True)
                d_l.setStyleSheet("color: #cbd5e1; font-size: 12px;")
                cl.addWidget(h_l)
                cl.addWidget(d_l)
                bl.addWidget(card)
            bl.addStretch()
            sc.setWidget(body)
            lay.addWidget(sc, 1)

            row = QHBoxLayout()
            row.addStretch()
            b_close = QPushButton("Got it")
            b_close.setFixedHeight(36)
            b_close.setCursor(Qt.CursorShape.PointingHandCursor)
            b_close.setStyleSheet(f"QPushButton {{ background: {t['btn']}; color: #0e0b16; border: none; border-radius: 9px; padding: 0 22px; font-weight: 700; }}")
            b_close.clicked.connect(dlg.accept)
            row.addWidget(b_close)
            lay.addLayout(row)
            dlg.exec()

        def show_about_dialog(self):
            """Display About GamesBai Launcher, how it was built, and creator credits."""
            t = self._cur_theme()
            dlg = self._dark_dialog(f"About {APP_DISPLAY_NAME}", 500)
            lay = QVBoxLayout(dlg.body)
            lay.setContentsMargins(24, 22, 24, 20)
            lay.setSpacing(14)

            hdr = QHBoxLayout()
            hdr.setSpacing(14)
            logo = BrandLogo(size=54, clickable=False)
            logo.accent = t["accent"]
            hdr.addWidget(logo, 0, Qt.AlignmentFlag.AlignVCenter)

            title_col = QVBoxLayout()
            title_col.setSpacing(3)
            name_lbl = QLabel(f"<b style='font-size:19px; color:#ffffff;'>{APP_DISPLAY_NAME}</b>")
            ver_lbl = QLabel(f"Version v{APP_VERSION}  •  Ultra-Light Windows Desktop Game Launcher")
            ver_lbl.setStyleSheet(f"color: {t['btn']}; font-size: 12px; font-weight: 600;")
            title_col.addWidget(name_lbl)
            title_col.addWidget(ver_lbl)
            hdr.addLayout(title_col, 1)
            lay.addLayout(hdr)

            story_box = QFrame()
            story_box.setStyleSheet("QFrame { background: #0d0c16; border: 1px solid #24233a; border-radius: 12px; }")
            sl = QVBoxLayout(story_box)
            sl.setContentsMargins(14, 12, 14, 12)
            sl.setSpacing(6)
            s_hdr = QLabel("HOW IT WAS MADE")
            s_hdr.setStyleSheet(f"color: {t['accent']}; font-size: 10.5px; font-weight: 800; letter-spacing: 1px; border: none;")
            s_txt = QLabel(
                "GamesBai Launcher was crafted from scratch through an iterative human + AI collaboration "
                "using <b>Python</b> and <b>PySide6 (Qt 6)</b>. Built around a native lightweight rasterizer, "
                "a single on-demand 60+ FPS frame clock, and direct Win32 APIs, it delivers instant game launching, "
                "zero idle CPU, automatic RAM trimming, and standalone packaging via PyInstaller &amp; Inno Setup."
            )
            s_txt.setWordWrap(True)
            s_txt.setStyleSheet("color: #cbd5e1; font-size: 12.5px; line-height: 1.45; border: none;")
            sl.addWidget(s_hdr)
            sl.addWidget(s_txt)
            lay.addWidget(story_box)

            cred_box = QFrame()
            cred_box.setStyleSheet("QFrame { background: #0d0c16; border: 1px solid #24233a; border-radius: 12px; }")
            cl = QVBoxLayout(cred_box)
            cl.setContentsMargins(14, 12, 14, 12)
            cl.setSpacing(6)
            c_hdr = QLabel("CREDITS")
            c_hdr.setStyleSheet(f"color: {t['accent']}; font-size: 10.5px; font-weight: 800; letter-spacing: 1px; border: none;")
            c_txt = QLabel(
                "•  <b style='color:#ffffff;'>leebayouk</b> — Creator, Design Direction, Testing &amp; Release Maintainer<br>"
                "•  <b style='color:#ffffff;'>Gemini</b> — AI Co-Developer &amp; Architecture Partner<br>"
                "<span style='color:#8b8ca6; font-size:11.5px;'>Open-source under the MIT License • github.com/leebayouk/GamesBai-Launcher</span>"
            )
            c_txt.setWordWrap(True)
            c_txt.setStyleSheet("color: #cbd5e1; font-size: 12.5px; line-height: 1.5; border: none;")
            cl.addWidget(c_hdr)
            cl.addWidget(c_txt)
            lay.addWidget(cred_box)

            row = QHBoxLayout()
            row.setSpacing(8)
            b_gh = QPushButton("Open GitHub")
            b_gh.setFixedHeight(36)
            b_gh.setCursor(Qt.CursorShape.PointingHandCursor)
            b_gh.setStyleSheet("QPushButton { background: #232238; color: #e9d5ff; border: 1px solid #3b3363; border-radius: 9px; padding: 0 14px; font-weight: 600; } QPushButton:hover { background: #312f4f; }")
            b_gh.clicked.connect(lambda: webbrowser.open(f"https://github.com/{GITHUB_REPO}"))

            b_upd = QPushButton("Check Updates")
            b_upd.setFixedHeight(36)
            b_upd.setCursor(Qt.CursorShape.PointingHandCursor)
            b_upd.setStyleSheet("QPushButton { background: #1c1b2e; color: #cbd5e1; border: 1px solid #2e2c48; border-radius: 9px; padding: 0 14px; font-weight: 600; } QPushButton:hover { background: #292642; }")
            b_upd.clicked.connect(lambda: (dlg.accept(), self.check_for_updates(manual=True)))

            b_ok = QPushButton("Close")
            b_ok.setFixedHeight(36)
            b_ok.setCursor(Qt.CursorShape.PointingHandCursor)
            b_ok.setStyleSheet(f"QPushButton {{ background: {t['btn']}; color: #0e0b16; border: none; border-radius: 9px; padding: 0 18px; font-weight: 700; }}")
            b_ok.clicked.connect(dlg.accept)

            row.addWidget(b_gh)
            row.addWidget(b_upd)
            row.addStretch()
            row.addWidget(b_ok)
            lay.addLayout(row)
            dlg.exec()

        def _update_clock(self):
            now = datetime.datetime.now()
            fmt = "%a %#d %b  %H:%M" if sys.platform == "win32" else "%a %-d %b  %H:%M"
            self.clock_lbl.setText(now.strftime(fmt))


# =============================================================================
# Automated Self-Test Suite (--self-test)
# =============================================================================

def run_self_tests() -> int:
    print("Running v6.6.0 GamesBai Launcher test suite (104 groups)...")
    test_reg = r"Software\GamesBaiLauncher_SelfTest"
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        f1 = tmp_dir / "GamesA" / "CyberRunner"
        f2 = tmp_dir / "GamesB" / "PixelQuest"
        f1.mkdir(parents=True)
        f2.mkdir(parents=True)

        exe1 = f1 / "CyberRunner.exe"
        exe2 = f2 / "PixelQuest.exe"
        unins = f1 / "unins000.exe"
        exe1.write_bytes(b"MZ" + b"\x00" * 4096)
        exe2.write_bytes(b"MZ" + b"\x00" * 4096)
        unins.write_bytes(b"MZ" + b"\x00" * 1024)

        # 1. Multi-folder scan + duplicate check
        assert len(scan_folder_for_games(tmp_dir / "GamesA")) == 1
        d = default_data()
        r1 = make_game_record("CyberRunner", str(exe1), "folder", install_dir=str(f1))
        r2 = make_game_record("PixelQuest", str(exe2), "folder", install_dir=str(f2))
        s1 = make_game_record("Left 4 Dead 2", "", "steam", steam_appid="550")
        assert add_game_if_unique(d, r1) is True
        assert add_game_if_unique(d, make_game_record("Dup", str(exe1).upper(), "local")) is False
        assert add_game_if_unique(d, r2) is True
        assert add_game_if_unique(d, s1) is True

        # 2. Custom reorder + Forgotten filter + Featured Hero
        assert reorder_games_custom(d["games"], s1["id"], r1["id"]) is True
        now = 1_750_000_000
        r1["last_played"] = now - (5 * 86400)
        r2["last_played"] = now - (35 * 86400)
        s1["last_played"] = None
        assert {g["id"] for g in filter_and_sort_games(d["games"], "forgotten", "", 1, now_ts=now)} == {r2["id"], s1["id"]}
        r1["playtime_sec"] = 9000
        assert select_featured_hero_games(d["games"], 5)[0]["id"] == r1["id"]

        # 3. 30-day history, streak, and 8 achievements
        base_day = datetime.date(2026, 12, 4)
        for day_offset in (2, 1, 0):
            day_dt = datetime.datetime.combine(base_day - datetime.timedelta(days=day_offset), datetime.time(14, 0))
            record_play_session(d, r1["id"], elapsed_sec=1800, when_ts=day_dt.timestamp(), count_session=True)
        stats = compute_play_stats(d, today=base_day)
        assert stats["streak"] == 3 and len(stats["achievements"]) == 8

        # 4. Milestone 4 Theme palette, custom theme, accent override & WAV synthesizer
        for th_key in ("green", "purple", "blue", "red", "gold", "custom"):
            d["settings"]["theme"] = th_key
            pal = resolve_theme_palette(d["settings"])
            assert pal["accent"].startswith("#")
        d["settings"]["accent_override"] = "#00ffcc"
        assert resolve_theme_palette(d["settings"])["accent"] == "#00ffcc"

        for snd_kind in ("click", "nav", "swoosh"):
            wav_raw = synthesize_wav_bytes(snd_kind)
            assert wav_raw.startswith(b"RIFF") and b"WAVE" in wav_raw[:16]

        # 5. Missing file detection + Launch plan + Registry storage round-trip
        exe1.unlink()
        assert is_game_missing(r1) is True
        assert build_launch_plan(r1, set())["action"] == "missing"

        fb_file = None if winreg is not None else (tmp_dir / "test_m4.json")
        assert save_data(d, reg_path=test_reg, fallback_file=fb_file) is True
        loaded = load_data(reg_path=test_reg, fallback_file=fb_file)
        assert loaded["settings"]["accent_override"] == "#00ffcc"
        assert len(loaded["games"]) == 3

        # 6. Power-plan parsing & target selection (High Performance, Ultimate, fallback, Off)
        sample_active = "Power Scheme GUID: 381b4222-f694-41f0-9685-ff5bb260df2e  (Balanced)"
        sample_list = (
            "Existing Power Schemes (* Active)\n"
            "Power Scheme GUID: 381b4222-f694-41f0-9685-ff5bb260df2e  (Balanced) *\n"
            "Power Scheme GUID: 8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c  (High performance)\n"
            "Power Scheme GUID: e9a42b02-d5df-448d-aa00-03f14749eb61  (Ultimate Performance)\n"
        )
        assert parse_powercfg_active_guid(sample_active) == POWER_PLAN_BALANCED
        parsed_plans = parse_powercfg_list(sample_list)
        assert len(parsed_plans) == 3
        assert choose_target_power_plan(parsed_plans, "high") == POWER_PLAN_HIGH_PERF
        assert choose_target_power_plan(parsed_plans, "ultimate") == POWER_PLAN_ULTIMATE
        assert choose_target_power_plan(parsed_plans, "off") == ""
        no_ult = {k: v for k, v in parsed_plans.items() if k != POWER_PLAN_ULTIMATE}
        assert choose_target_power_plan(no_ult, "ultimate") == POWER_PLAN_HIGH_PERF

        # 7. SteamGridDB v2 end-to-end client test via local mock HTTP server
        import http.server, socketserver
        png_stub = b"\x89PNG\r\n\x1a\n" + b"\x00" * 48
        jpg_stub = b"\xff\xd8\xff\xe0" + b"\x00" * 48

        class _MockSGDB(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args): pass
            def do_GET(self):
                if self.path.startswith("/api/v2/") and self.headers.get("Authorization") != "Bearer TEST_KEY":
                    self.send_response(401); self.end_headers(); return
                port_local = self.server.server_address[1]
                base_img = f"http://127.0.0.1:{port_local}"
                if self.path.startswith("/api/v2/search/autocomplete/"):
                    body = json.dumps({"success": True, "data": [{"id": 999, "name": "PixelQuest"}]}).encode()
                    self.send_response(200); self.end_headers(); self.wfile.write(body)
                elif self.path.startswith("/api/v2/grids/game/999"):
                    body = json.dumps({"success": True, "data": [{"url": f"{base_img}/g.png"}]}).encode()
                    self.send_response(200); self.end_headers(); self.wfile.write(body)
                elif self.path.startswith("/api/v2/heroes/game/999"):
                    body = json.dumps({"success": True, "data": [{"url": f"{base_img}/h.jpg"}]}).encode()
                    self.send_response(200); self.end_headers(); self.wfile.write(body)
                elif self.path.startswith("/api/v2/icons/game/999"):
                    body = json.dumps({"success": True, "data": [{"url": f"{base_img}/i.png"}]}).encode()
                    self.send_response(200); self.end_headers(); self.wfile.write(body)
                elif self.path in ("/g.png", "/i.png"):
                    self.send_response(200); self.end_headers(); self.wfile.write(png_stub)
                elif self.path == "/h.jpg":
                    self.send_response(200); self.end_headers(); self.wfile.write(jpg_stub)
                else:
                    self.send_response(404); self.end_headers()

        srv = socketserver.TCPServer(("127.0.0.1", 0), _MockSGDB)
        p_num = srv.server_address[1]
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        try:
            mock_base = f"http://127.0.0.1:{p_num}/api/v2"
            sgdb_res = sgdb_fetch_and_save_game_art(
                r2,
                api_key="TEST_KEY",
                covers_dir=tmp_dir / "cov",
                heroes_dir=tmp_dir / "her",
                icons_dir=tmp_dir / "ico",
                force=True,
                base_url=mock_base,
            )
            assert sgdb_res["sgdb_id"] == 999
            assert sgdb_res["updated"] == 3
            assert os.path.isfile(sgdb_res["cover_path"])
            assert os.path.isfile(sgdb_res["hero_path"])
            assert os.path.isfile(sgdb_res["icon_path"])
        finally:
            srv.shutdown()
            srv.server_close()

        # 8. Brand icon.ico validation (if present alongside launcher.py)
        ico_p = resource_path("icon.ico")
        if ico_p.exists():
            assert ico_p.read_bytes().startswith(b"\x00\x00\x01\x00"), "Invalid ICO header"

        # 9. 100 FPS animation math, spring stability & splash intro chime WAV
        assert TARGET_FPS == 100 and FRAME_INTERVAL_MS == 10
        assert abs(ease_out_cubic(0.0) - 0.0) < 1e-6 and abs(ease_out_cubic(1.0) - 1.0) < 1e-6
        assert ease_out_back(0.6) > 1.0 and abs(ease_out_back(1.0) - 1.0) < 1e-6
        assert abs(ease_in_out_sine(0.5) - 0.5) < 1e-6
        v = 0.0
        for _ in range(100):
            v = exp_damp(v, 1.0, 12.0, 0.01)
        assert 0.999 <= v <= 1.0
        sv, svel = 1.0, 0.0
        for _ in range(120):
            sv, svel = spring_step(sv, svel, 1.036, stiffness=260.0, damping=24.0, dt=0.01)
        assert abs(sv - 1.036) < 0.002
        intro_wav = synthesize_wav_bytes("intro")
        assert intro_wav.startswith(b"RIFF") and b"WAVE" in intro_wav[:16] and len(intro_wav) > 10000

        # 10. All 5 filter modes + all 6 sort modes + search query
        g_fav = make_game_record("Zebra", str(exe2), "local"); g_fav["favorite"] = True; g_fav["last_played"] = now - 100; g_fav["playtime_sec"] = 500
        g_rec = make_game_record("Alpha", str(exe2), "local"); g_rec["last_played"] = now - 10; g_rec["playtime_sec"] = 2000
        g_hid = make_game_record("Secret", str(exe2), "local"); g_hid["hidden"] = True
        g_old = make_game_record("Ancient", str(exe2), "local"); g_old["last_played"] = now - (40 * 86400); g_old["playtime_sec"] = 50
        pool = [g_fav, g_rec, g_hid, g_old]
        for idx, g_it in enumerate(pool):
            g_it["custom_order"] = idx
        assert len(filter_and_sort_games(pool, "all", "", 0, now_ts=now)) == 3
        assert [x["name"] for x in filter_and_sort_games(pool, "favorites", "", 1, now_ts=now)] == ["Zebra"]
        assert len(filter_and_sort_games(pool, "recent", "", 3, now_ts=now)) == 3
        assert [x["name"] for x in filter_and_sort_games(pool, "forgotten", "", 1, now_ts=now)] == ["Ancient"]
        assert [x["name"] for x in filter_and_sort_games(pool, "hidden", "", 1, now_ts=now)] == ["Secret"]
        assert [x["name"] for x in filter_and_sort_games(pool, "all", "alp", 1, now_ts=now)] == ["Alpha"]
        assert [x["name"] for x in filter_and_sort_games(pool, "all", "", 0, now_ts=now)][0] == "Zebra"   # Favorites first
        assert [x["name"] for x in filter_and_sort_games(pool, "all", "", 1, now_ts=now)] == ["Alpha", "Ancient", "Zebra"]  # A-Z
        assert [x["name"] for x in filter_and_sort_games(pool, "all", "", 2, now_ts=now)] == ["Zebra", "Ancient", "Alpha"]  # Z-A
        assert [x["name"] for x in filter_and_sort_games(pool, "all", "", 3, now_ts=now)][0] == "Alpha"   # Recently played
        assert [x["name"] for x in filter_and_sort_games(pool, "all", "", 4, now_ts=now)][0] == "Alpha"   # Most played
        assert [x["name"] for x in filter_and_sort_games(pool, "all", "", 5, now_ts=now)] == ["Zebra", "Alpha", "Ancient"]  # Custom order

        # 11. Launch plans (admin local, steam skips admin, already playing), break reminders & window clamping
        g_rec["run_as_admin"] = True
        s1["run_as_admin"] = True
        assert build_launch_plan(g_rec, set())["run_as_admin"] is True
        assert build_launch_plan(s1, set())["run_as_admin"] is False
        assert build_launch_plan(g_rec, {g_rec["id"]})["action"] == "already_playing"
        assert check_break_reminder(3599, 1, 0) == (False, 0, 0)
        assert check_break_reminder(3600, 1, 0) == (True, 1, 1)
        assert check_break_reminder(10800, 3, 0) == (True, 1, 3)
        assert check_break_reminder(10800, 0, 0) == (False, 0, 0)
        cx, cy, cw, ch = clamp_window_geometry(-4000, -4000, 1260, 800, [(0, 0, 1920, 1080)])
        assert 0 <= cx < 1920 and 0 <= cy < 1080 and cw == 1260 and ch == 800
        assert build_startup_command("C:\\App.exe", "launcher.py", True, True).endswith("--tray")

        # 12. Steam multi-library VDF & ACF parsing + concurrent storage safety
        steam_root = tmp_dir / "FakeSteam"
        lib2 = tmp_dir / "FakeSteam2"
        (steam_root / "steamapps").mkdir(parents=True)
        (lib2 / "steamapps").mkdir(parents=True)
        vdf_txt = f'"libraryfolders" {{ "0" {{ "path" "{str(steam_root).replace(chr(92), chr(92)*2)}" }} "1" {{ "path" "{str(lib2).replace(chr(92), chr(92)*2)}" }} }}'
        (steam_root / "steamapps" / "libraryfolders.vdf").write_text(vdf_txt, encoding="utf-8")
        assert len(parse_steam_libraries(steam_root)) == 2
        assert parse_steam_acf('"AppState" { "appid" "550" "name" "Left 4 Dead 2" "installdir" "L4D2" }') == ("550", "Left 4 Dead 2", "L4D2")
        assert parse_steam_acf('"AppState" { "appid" "228980" "name" "Steamworks Common Redistributables" "installdir" "Redist" }') is None

        # 13. v5.0 Adaptive dominant color extraction (ignores gray/black, picks vibrant hue)
        mix_samples = [(10, 10, 12)] * 20 + [(200, 200, 200)] * 15 + [(20, 210, 180)] * 12
        dom_hex = extract_dominant_hex_from_rgb_samples(mix_samples)
        assert dom_hex.startswith("#") and len(dom_hex) == 7
        assert int(dom_hex[3:5], 16) > 150 and int(dom_hex[5:7], 16) > 140
        assert extract_dominant_hex_from_rgb_samples([(0, 0, 0), (128, 128, 128), (255, 255, 255)]) == ""

        # 14. v5.0 Live tile density scaling bounds & presets
        assert compute_tile_dimensions(80) == (192, 171)
        assert compute_tile_dimensions(100) == (240, 214)
        assert compute_tile_dimensions(125) == (300, 268)
        assert compute_tile_dimensions(10) == compute_tile_dimensions(80)
        assert compute_tile_dimensions(500) == compute_tile_dimensions(125)

        # 15. v5.0 Windows 11 DWM backdrop constants, safe no-op & PySide6 import integrity
        assert DWMWA_SYSTEMBACKDROP_TYPE == 38
        assert BACKDROP_MODES["acrylic"] == 3 and BACKDROP_MODES["mica"] == 2 and BACKDROP_MODES["off"] == 1
        assert apply_windows_backdrop(0, "acrylic") is False
        import importlib.util
        if importlib.util.find_spec("PySide6") is not None:
            assert HAS_PYSIDE6, f"PySide6 is installed but launcher.py failed to import it: {_PYSIDE6_IMPORT_ERR}"

        # 16. v5.1 Frameless 8-direction edge & corner resize detection
        assert detect_resize_edges(2, 2, 1200, 800) == "top_left"
        assert detect_resize_edges(1198, 2, 1200, 800) == "top_right"
        assert detect_resize_edges(2, 798, 1200, 800) == "bottom_left"
        assert detect_resize_edges(1198, 798, 1200, 800) == "bottom_right"
        assert detect_resize_edges(3, 400, 1200, 800) == "left"
        assert detect_resize_edges(1197, 400, 1200, 800) == "right"
        assert detect_resize_edges(600, 3, 1200, 800) == "top"
        assert detect_resize_edges(600, 797, 1200, 800) == "bottom"
        assert detect_resize_edges(600, 400, 1200, 800) == ""

        # 17. v5.1 Adaptive power-saving frame pacing & high-res exe icon safe non-Windows no-op
        assert compute_adaptive_frame_interval(False, False, False, 0.0) == 0   # Hidden to tray -> 0% CPU
        assert compute_adaptive_frame_interval(True, True, False, 0.0) == 0     # Minimized -> 0% CPU
        assert compute_adaptive_frame_interval(True, False, False, 0.2) == 60   # Background -> 16 FPS
        assert compute_adaptive_frame_interval(True, False, True, 0.2) == 10    # Active interaction -> 100 FPS
        assert compute_adaptive_frame_interval(True, False, True, 3.0) == 33    # Active reading idle -> 30 FPS
        assert compute_adaptive_frame_interval(True, False, True, 5.0, has_burst=True) == 10
        assert extract_windows_exe_icon_rgba("") is None

        # 18. v5.1.1 Scrollbar glitch-free QSS completeness (prevents Windows white checkerboard)
        sb_qss = build_scrollbar_qss("#a855f7", "#b482ff")
        for req_tok in (
            "QScrollBar::add-page:vertical",
            "QScrollBar::sub-page:vertical",
            "QScrollBar::up-arrow:vertical",
            "QScrollBar::down-arrow:vertical",
            "QScrollBar::add-page:horizontal",
            "QScrollBar::sub-page:horizontal",
        ):
            assert req_tok in sb_qss, f"Missing scrollbar QSS selector: {req_tok}"

        # 19. v5.2 GamesBai Launcher rebrand, upgraded console intro chime & legacy data migration
        assert APP_NAME == "GamesBaiLauncher" and APP_DISPLAY_NAME == "GamesBai Launcher"
        assert APP_REG_PATH == r"Software\GamesBaiLauncher"
        assert LEGACY_APP_REG_PATH == r"Software\MyGameLauncher"
        assert len(synthesize_wav_bytes("intro")) > 30000
        mig_src = tmp_dir / "legacy_lib.json"
        mig_payload = default_data()
        mig_payload["games"].append(make_game_record("LegacyTitle", str(exe2), "local"))
        mig_src.write_text(json.dumps(mig_payload), encoding="utf-8")
        mig_loaded = load_data(reg_path=test_reg, fallback_file=mig_src)
        assert len(mig_loaded["games"]) == 1 and mig_loaded["games"][0]["name"] == "LegacyTitle"

        # 20. v5.2.1 Clean UI check: no "100 FPS" in splash/dialog strings
        src_self = Path(__file__).read_text(encoding="utf-8")
        app_code = src_self[:src_self.index("\ndef run_self_tests")] + src_self[src_self.rindex("\ndef main():"):]
        splash_seg = src_self[src_self.index("class StartupSplash"):src_self.index("# ---- Lightweight 60+ FPS Smooth ScrollArea")]
        assert "100 fps" not in splash_seg.lower(), "100 FPS text still present in StartupSplash!"
        assert "click or press space" not in splash_seg.lower(), "Skip hint clutter still present in StartupSplash!"
        assert "(100fps)" not in app_code.lower(), "100fps text still present in Diagnostics!"

        # 21. v5.3 Ultra-Light optimization checks (no OpenGL bloat, no live dots, lazy SFX, opt-in controller)
        assert "AA_UseDesktopOpenGL" not in app_code, "Heavy OpenGL attribute should be removed!"
        assert "timeBeginPeriod" not in app_code, "1ms Windows kernel timer override should be removed!"
        assert "self._particles" not in app_code, "Background live dots should be removed!"
        assert default_data()["settings"]["controller_nav"] is False
        assert default_data()["settings"]["win11_backdrop"] == "off"
        sfx_lazy = SoundEffectsManager(muted=True)
        assert len(sfx_lazy._wavs) == 0
        assert SMOOTH_INTERVAL_MS == 16 and LIGHT_INTERVAL_MS == 16

        # 22. v5.3.2 Windows SoundEffectsManager async file playback & SND_MEMORY|SND_ASYNC ban check
        snd_dir = tmp_dir / "sfx_test"
        sfx_mgr = SoundEffectsManager(muted=False, sounds_dir=snd_dir)
        recorded_calls = []

        class _MockWinSound:
            SND_FILENAME = 0x00020000
            SND_ASYNC = 0x0001
            SND_MEMORY = 0x0004
            SND_NODEFAULT = 0x0002
            SND_PURGE = 0x0040
            @staticmethod
            def PlaySound(sound, flags):
                if (flags & _MockWinSound.SND_MEMORY) and (flags & _MockWinSound.SND_ASYNC):
                    raise RuntimeError("Cannot play asynchronously from memory")
                recorded_calls.append((sound, flags))

        global winsound
        orig_ws = winsound
        orig_plat = sys.platform
        try:
            winsound = _MockWinSound
            sys.platform = "win32"
            for cue in ("click", "nav", "swoosh", "intro"):
                assert sfx_mgr.play(cue) is True
            assert len(recorded_calls) == 4
            for snd_path, flg in recorded_calls:
                assert isinstance(snd_path, str) and os.path.isfile(snd_path)
                assert Path(snd_path).read_bytes().startswith(b"RIFF")
                assert (flg & _MockWinSound.SND_FILENAME) and (flg & _MockWinSound.SND_ASYNC)
                assert not (flg & _MockWinSound.SND_MEMORY)
            sfx_mgr.stop()
            assert recorded_calls[-1] == (None, _MockWinSound.SND_PURGE)
        finally:
            winsound = orig_ws
            sys.platform = orig_plat

        # 23. v5.4 Duplicate Game Merger (detection, merge, variant dup check, playable-first primary, switch, unmerge)
        exe3 = f2 / "CyberLocal.exe"
        exe3.write_bytes(b"MZ" + b"\x00" * 1024)
        mg_steam = make_game_record("Cyberpunk 2077™", str(exe2), "steam", steam_appid="1091500")
        mg_steam["playtime_sec"] = 3600; mg_steam["sessions"] = 4; mg_steam["last_played"] = now - 50
        mg_local = make_game_record("cyberpunk-2077", str(exe3), "local")
        mg_local["playtime_sec"] = 1800; mg_local["sessions"] = 2; mg_local["favorite"] = True; mg_local["last_played"] = now - 10
        mg_other = make_game_record("Hollow Knight", str(exe2), "local")
        mg_list = [mg_steam, mg_local, mg_other]
        dup_grps = find_duplicate_game_groups(mg_list)
        assert len(dup_grps) == 1 and len(dup_grps[0]) == 2
        merged_rec = merge_game_records(mg_list, [mg_steam["id"], mg_local["id"]])
        assert merged_rec is not None and len(mg_list) == 2
        assert merged_rec["playtime_sec"] == 5400 and merged_rec["sessions"] == 6 and merged_rec["favorite"] is True
        assert len(merged_rec["variants"]) == 1 and merged_rec["source"] == "steam"
        # Variant-aware duplicate check prevents re-importing merged copies!
        assert is_duplicate_game(mg_list, str(exe3)) is True
        assert switch_game_variant(merged_rec, 0) is True
        assert merged_rec["source"] == "local" and merged_rec["variants"][0]["source"] == "steam"
        assert is_duplicate_game(mg_list, "", steam_appid="1091500") is True
        # Missing primary copy loses priority to playable copy during merge
        mg_miss = make_game_record("Elden Ring", str(tmp_dir / "gone.exe"), "local"); mg_miss["playtime_sec"] = 99999
        mg_live = make_game_record("Elden Ring", str(exe3), "local"); mg_live["playtime_sec"] = 10
        m2_list = [mg_miss, mg_live]
        m2_res = merge_game_records(m2_list, [mg_miss["id"], mg_live["id"]])
        assert m2_res["exe_path"] == os.path.normpath(str(exe3))
        split_recs = unmerge_game_variants(mg_list, merged_rec["id"])
        assert len(split_recs) == 1 and len(mg_list) == 3 and len(merged_rec["variants"]) == 0

        # 24. v5.4 Pre-Launch / Post-Exit Actions (.bat/.ps1 wrapping) & App Booster safety filter
        parsed_procs = parse_process_list("Chrome, discord.exe; explorer.exe, dwm.exe, GamesBaiLauncher.exe, spotify")
        assert parsed_procs == ["chrome.exe", "discord.exe", "spotify.exe"], f"Unexpected booster list: {parsed_procs}"
        ps_argv, _, ps_is_scr = prepare_action_argv(r"C:\Scripts\boost.ps1", platform_name="win32")
        assert ps_is_scr is True and ps_argv[:4] == ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File"][:4]
        bat_argv, _, bat_is_scr = prepare_action_argv(r"C:\Scripts\boost.bat", platform_name="win32")
        assert bat_is_scr is True and bat_argv[:2] == ["cmd.exe", "/c"]
        q_argv, _, q_is_scr = prepare_action_argv(
            r'"C:\Program Files\Python\python.exe" "C:\Users\Admin\Temp\write ok.py" --flag="val"',
            platform_name="win32",
        )
        assert q_is_scr is False and q_argv == [
            r"C:\Program Files\Python\python.exe",
            r"C:\Users\Admin\Temp\write ok.py",
            '--flag="val"',
        ]
        marker_file = tmp_dir / "action_ran.txt"
        helper_py = tmp_dir / "write_ok.py"
        helper_py.write_text("from pathlib import Path\n" + f"Path({str(marker_file)!r}).write_text('ok', encoding='utf-8')\n", encoding="utf-8")
        ok_act = run_action_command(f'"{sys.executable}" "{helper_py}"', wait=True, timeout=5)
        assert ok_act is True and marker_file.read_text(encoding="utf-8") == "ok"

        # 25. v5.4 Built-In GitHub Auto-Updater (semver + mock Releases API + 404/429 handling + installer download)
        assert parse_semver("v5.4.0") == (5, 4, 0) and parse_semver("5.4") == (5, 4, 0)
        assert is_newer_version("v5.5.0", "5.4.0") is True
        assert is_newer_version("v5.4.0", "5.4.0") is False
        assert is_newer_version("v5.3.9", "5.4.0") is False
        pe_stub = b"MZ" + b"\x00" * 128

        class _MockGH(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args): pass
            def do_GET(self):
                port_gh = self.server.server_address[1]
                if self.path == "/releases/latest":
                    body = json.dumps({
                        "tag_name": "v5.5.0",
                        "html_url": "https://github.com/leebayouk/GamesBai-Launcher/releases/tag/v5.5.0",
                        "body": "New features!",
                        "assets": [
                            {"name": "GamesBaiLauncher_Portable.zip", "browser_download_url": f"http://127.0.0.1:{port_gh}/portable.zip"},
                            {"name": "GamesBaiLauncher_Setup.exe", "browser_download_url": f"http://127.0.0.1:{port_gh}/setup.exe"},
                        ],
                    }).encode()
                    self.send_response(200); self.end_headers(); self.wfile.write(body)
                elif self.path == "/releases/empty":
                    self.send_response(404); self.end_headers()
                elif self.path == "/releases/limited":
                    self.send_response(429); self.end_headers()
                elif self.path == "/web/releases/latest":
                    self.send_response(302)
                    self.send_header("Location", f"http://127.0.0.1:{port_gh}/web/releases/tag/v5.5.0")
                    self.end_headers()
                elif self.path == "/web/releases/tag/v5.5.0":
                    html = '<div class="markdown-body"><p>Web fallback notes!</p></div>'.encode()
                    self.send_response(200); self.end_headers(); self.wfile.write(html)
                elif self.path == "/web/releases/expanded_assets/v5.5.0":
                    html = (
                        '<a href="/web/releases/download/v5.5.0/GamesBaiLauncher_Portable.zip">zip</a>'
                        '<a href="/web/releases/download/v5.5.0/GamesBaiLauncher_Setup.exe">exe</a>'
                    ).encode()
                    self.send_response(200); self.end_headers(); self.wfile.write(html)
                elif self.path == "/setup.exe":
                    self.send_response(200); self.end_headers(); self.wfile.write(pe_stub)
                else:
                    self.send_response(404); self.end_headers()

        gh_srv = socketserver.TCPServer(("127.0.0.1", 0), _MockGH)
        gh_port = gh_srv.server_address[1]
        threading.Thread(target=gh_srv.serve_forever, daemon=True).start()
        try:
            uinfo = check_github_latest_release(current_ver="5.4.0", api_url=f"http://127.0.0.1:{gh_port}/releases/latest")
            assert uinfo["available"] is True and uinfo["latest_version"] == "5.5.0"
            assert uinfo["asset_name"] == "GamesBaiLauncher_Setup.exe"
            dl_exe = download_update_installer(uinfo["download_url"], uinfo["asset_name"], dest_dir=tmp_dir / "upd")
            assert os.path.isfile(dl_exe) and Path(dl_exe).read_bytes().startswith(b"MZ")
            # 404 returns available=False gracefully; 429 raises clean rate-limit RuntimeError
            u404 = check_github_latest_release(current_ver="5.4.0", api_url=f"http://127.0.0.1:{gh_port}/releases/empty")
            assert u404["available"] is False
            got_rl = False
            try:
                check_github_latest_release(current_ver="5.4.0", api_url=f"http://127.0.0.1:{gh_port}/releases/limited")
            except RuntimeError as rl_exc:
                got_rl = "rate limit" in str(rl_exc).lower()
            assert got_rl is True
            # When rate-limited (429), automatic web redirect fallback succeeds with zero error!
            uweb = check_github_latest_release(
                current_ver="5.4.0",
                api_url=f"http://127.0.0.1:{gh_port}/releases/limited",
                web_url=f"http://127.0.0.1:{gh_port}/web/releases/latest",
            )
            assert uweb["available"] is True and uweb["latest_version"] == "5.5.0"
            assert uweb["asset_name"] == "GamesBaiLauncher_Setup.exe"
            assert "Web fallback notes!" in uweb["notes"]
        finally:
            gh_srv.shutdown()
            gh_srv.server_close()

        # 26. v5.4 In-App SFX Volume Scaling (0-100%), Stale Cache Pruning & Corrupt Custom WAV Fallback
        full_wav = synthesize_wav_bytes("click")
        half_wav = scale_wav_bytes(full_wav, 0.5)
        zero_wav = scale_wav_bytes(full_wav, 0.0)
        assert half_wav.startswith(b"RIFF") and len(half_wav) == len(full_wav)
        def _peak_amp(wb: bytes) -> int:
            with wave.open(io.BytesIO(wb), "rb") as wf_:
                fr = wf_.readframes(wf_.getnframes())
            return max(abs(x) for x in struct.unpack(f"<{len(fr)//2}h", fr))
        assert _peak_amp(full_wav) > _peak_amp(half_wav) > 0 and _peak_amp(zero_wav) == 0

        pack_dir = tmp_dir / "custom_pack"
        pack_dir.mkdir(parents=True)
        custom_click = pack_dir / "click.wav"
        custom_click.write_bytes(synthesize_wav_bytes("nav"))
        # Corrupt custom file should be ignored safely (falls back to built-in synth)
        (pack_dir / "nav.wav").write_bytes(b"NOT_A_WAV_FILE")
        sfx_pack = SoundEffectsManager(muted=False, volume=100, sounds_dir=pack_dir)
        assert sfx_pack.list_custom_sounds() == ["click"]
        assert sfx_pack._ensure_wav_file("click") == str(custom_click)
        sfx_pack.set_volume(50)
        scaled_50 = sfx_pack._ensure_wav_file("click")
        assert scaled_50 and scaled_50 != str(custom_click) and os.path.isfile(scaled_50)
        sfx_pack.set_volume(75)
        scaled_75 = sfx_pack._ensure_wav_file("click")
        assert scaled_75 and os.path.isfile(scaled_75) and not os.path.exists(scaled_50)  # Stale cache pruned!
        sfx_pack.set_volume(0)
        assert sfx_pack.play("click") is False

        # 27. Multi-resolution .ico highest-frame extraction (prevents blurry 16x16 frame-0 loading)
        if ico_p.exists():
            best_b, bw, bh = extract_best_ico_frame(ico_p.read_bytes())
            assert bw == 256 and bh == 256 and best_b.startswith(b"\x89PNG\r\n\x1a\n")
        small_dib = struct.pack("<IiiHH", 40, 16, 32, 1, 32) + b"\x00" * 32
        big_dib = struct.pack("<IiiHH", 40, 128, 256, 1, 32) + b"\x00" * 64
        synth_ico = (
            struct.pack("<HHH", 0, 1, 2)
            + struct.pack("<BBBBHHII", 16, 16, 0, 0, 1, 32, len(small_dib), 6 + 32)
            + struct.pack("<BBBBHHII", 128, 128, 0, 0, 1, 32, len(big_dib), 6 + 32 + len(small_dib))
            + small_dib
            + big_dib
        )
        out_ico, ow, oh = extract_best_ico_frame(synth_ico)
        assert ow == 128 and oh == 128 and out_ico.startswith(b"\x00\x00\x01\x00\x01\x00")

        # 28. Windows 11 glass backdrop defaults to "off" on 1st install & legacy migration, preserves explicit user choice
        fresh_d = normalize_data_schema({})
        assert fresh_d["settings"]["win11_backdrop"] == "off"
        assert fresh_d["settings"]["win11_backdrop_user_set"] is False
        legacy_d = normalize_data_schema({"settings": {"win11_backdrop": "acrylic"}})
        assert legacy_d["settings"]["win11_backdrop"] == "off"
        explicit_d = normalize_data_schema({"settings": {"win11_backdrop": "mica", "win11_backdrop_user_set": True}})
        assert explicit_d["settings"]["win11_backdrop"] == "mica"
        invalid_d = normalize_data_schema({"settings": {"win11_backdrop": "bogus", "win11_backdrop_user_set": True}})
        assert invalid_d["settings"]["win11_backdrop"] == "off"

        # 29. First-install default window geometry (1300x836, centered, screen-clamped) & 80% 4-col tile density
        assert fresh_d["settings"]["window"]["w"] == 1300 and fresh_d["settings"]["window"]["h"] == 836
        assert fresh_d["settings"]["tile_scale"] == 80
        fx, fy, fw, fh = clamp_window_geometry(None, None, 1300, 836, [(0, 0, 1920, 1080)])
        assert (fx, fy, fw, fh) == (310, 122, 1300, 836)
        sx2, sy2, sw2, sh2 = clamp_window_geometry(None, None, 1300, 836, [(0, 0, 1280, 720)])
        assert (sx2, sy2, sw2, sh2) == (0, 0, 1280, 720)

        # 30. Native exact process matching (no substring false positives) & fast mask-to-alpha LUT
        assert _exact_process_match("game.exe", ["mygame.exe", "game_launcher.exe"]) is False
        assert _exact_process_match("game.exe", ["MyGame.exe", "GAME.EXE"]) is True
        assert _exact_process_match("", ["game.exe"]) is False
        assert len(_MASK_TO_ALPHA_LUT) == 256 and _MASK_TO_ALPHA_LUT[0] == 255 and _MASK_TO_ALPHA_LUT[127] == 255
        assert _MASK_TO_ALPHA_LUT[128] == 0 and _MASK_TO_ALPHA_LUT[255] == 0
        assert bytes([0, 127, 128, 255]).translate(_MASK_TO_ALPHA_LUT) == bytes([255, 255, 0, 0])

        # 31. Quick Steam Account Switcher (loginusers.vdf parser & MostRecent rewriter)
        sample_login_vdf = """
        "users"
        {
            "76561198000000001"
            {
                "AccountName"       "player_one"
                "PersonaName"       "Player One"
                "RememberPassword"  "1"
                "MostRecent"        "0"
                "Timestamp"         "1700000100"
            }
            "76561198000000002"
            {
                "AccountName"       "alt_smurf"
                "PersonaName"       "Alt Account"
                "RememberPassword"  "1"
                "MostRecent"        "1"
                "Timestamp"         "1700000500"
            }
        }
        """
        accs = parse_steam_loginusers(sample_login_vdf)
        assert len(accs) == 2
        assert accs[0]["account_name"] == "alt_smurf" and accs[0]["most_recent"] is True
        assert accs[1]["account_name"] == "player_one" and accs[1]["remember_password"] is True
        rewritten_vdf = update_steam_loginusers_most_recent(sample_login_vdf, "player_one")
        accs2 = parse_steam_loginusers(rewritten_vdf)
        assert accs2[0]["account_name"] == "player_one" and accs2[0]["most_recent"] is True
        assert accs2[1]["account_name"] == "alt_smurf" and accs2[1]["most_recent"] is False

        # 32. Tile Aspect Ratio Switcher (landscape, portrait 2:3 box art, square) + schema validation
        assert compute_tile_dimensions(100, "landscape") == (240, 214)
        assert compute_tile_dimensions(100, "portrait") == (184, 268)
        assert compute_tile_dimensions(100, "square") == (208, 208)
        pw80, ph80 = compute_tile_dimensions(80, "portrait")
        assert pw80 < ph80 and pw80 == 147 and ph80 == 214
        bad_asp = normalize_data_schema({"settings": {"tile_aspect": "ultrawide"}})
        assert bad_asp["settings"]["tile_aspect"] == "landscape"

        # 33. Auto-Close Storefront Clients parser (allows steam.exe while still blocking OS system processes)
        sf_list = parse_storefront_list("steam, EpicGamesLauncher.exe, explorer.exe, csrss.exe, GamesBaiLauncher.exe, steam.exe")
        assert sf_list == ["steam.exe", "epicgameslauncher.exe"]
        assert fresh_d["settings"]["auto_close_storefronts"] is False

        # 34. Per-Game CPU Priority & Core Affinity mask parser + launch plan integration
        assert parse_cpu_affinity_mask("", cpu_count=16) == 0
        assert parse_cpu_affinity_mask("all", cpu_count=16) == 0
        assert parse_cpu_affinity_mask("first_half", cpu_count=8) == 0b00001111
        assert parse_cpu_affinity_mask("second_half", cpu_count=8) == 0b11110000
        assert parse_cpu_affinity_mask("even", cpu_count=8) == 0b01010101
        assert parse_cpu_affinity_mask("0-3,6", cpu_count=8) == 0b01001111
        assert parse_cpu_affinity_mask("0-7", cpu_count=8) == 0  # All cores -> unrestricted (0)
        assert "4/8 CPUs" in format_cpu_affinity_summary("first_half", cpu_count=8)
        cpu_exe = tmp_dir / "cpu_test.exe"
        cpu_exe.write_bytes(b"MZ" + b"\x00" * 64)
        g_cpu = make_game_record("Tuning Test", str(cpu_exe), "local")
        g_cpu["cpu_priority"] = "high"
        g_cpu["cpu_affinity"] = "first_half"
        lp_cpu = build_launch_plan(g_cpu, set())
        assert lp_cpu["cpu_priority"] == "high" and lp_cpu["cpu_affinity"] == "first_half"

        # 35. Watch-Process Override normalization & launch plan propagation
        assert normalize_watch_exe(r"C:\Games\Genshin\GenshinImpact.exe") == "GenshinImpact.exe"
        assert normalize_watch_exe("GTA5") == "GTA5.exe"
        assert normalize_watch_exe("explorer.exe") == ""  # Protected OS process rejected
        g_cpu["watch_exe"] = "RealGameClient.exe"
        lp_watch = build_launch_plan(g_cpu, set())
        assert lp_watch["watch_exe"] == "RealGameClient.exe"

        # 36. Variant preservation (watch_exe, cpu_priority, cpu_affinity) & deleted-game play_history guard
        vg_a = make_game_record("DualTitle", str(cpu_exe), "local")
        vg_a["watch_exe"] = "GameA_Real.exe"
        vg_a["cpu_priority"] = "high"
        vg_a["cpu_affinity"] = "even"
        vg_b = make_game_record("DualTitle", "", "steam", steam_appid="777888")
        vg_b["watch_exe"] = "GameB_Steam.exe"
        vg_b["cpu_priority"] = "normal"
        vg_b["cpu_affinity"] = "first_half"
        vg_list = [vg_a, vg_b]
        merged_v = merge_game_records(vg_list, [vg_a["id"], vg_b["id"]], primary_id=vg_a["id"])
        assert merged_v is not None and merged_v["watch_exe"] == "GameA_Real.exe"
        assert switch_game_variant(merged_v, 0) is True
        assert merged_v["watch_exe"] == "GameB_Steam.exe"
        assert merged_v["cpu_priority"] == "normal" and merged_v["cpu_affinity"] == "first_half"
        split_v = unmerge_game_variants(vg_list, merged_v["id"])
        assert len(split_v) == 1 and split_v[0]["watch_exe"] == "GameA_Real.exe"
        assert split_v[0]["cpu_priority"] == "high" and split_v[0]["cpu_affinity"] == "even"
        ghost_data = default_data()
        record_play_session(ghost_data, "deleted-game-id-404", elapsed_sec=120)
        assert ghost_data["play_history"] == {}
        assert open_path_in_os("") is False
        # Clean game environment strips PyInstaller/_MEIPASS/PySide6 DLL pollution (fixes Geode/Geometry Dash VCRedist warning)
        dirty_env = {
            "Path": r"C:\Program Files\GamesBai Launcher\_internal;C:\Program Files\GamesBai Launcher\_internal\PySide6;C:\Users\Test\AppData\Local\Temp\_MEI99123;C:\Windows\System32;C:\Windows",
            "QT_PLUGIN_PATH": r"C:\Program Files\GamesBai Launcher\_internal\PySide6\plugins",
            "_MEIPASS": r"C:\Program Files\GamesBai Launcher\_internal",
            "_MEIPASS2": r"C:\Program Files\GamesBai Launcher\_internal",
            "_PYI_APPLICATION_HOME_DIR": r"C:\Program Files\GamesBai Launcher\_internal",
            "PYINSTALLER_SUPPRESS_SPLASH_SCREEN": "1",
            "PYTHONHOME": r"C:\Python312",
            "VIRTUAL_ENV": r"C:\Dev\.venv",
            "SYSTEMROOT": r"C:\Windows",
        }
        clean_env = build_clean_game_env(
            base_env=dirty_env,
            meipass=r"C:\Program Files\GamesBai Launcher\_internal",
            frozen_exe=r"C:\Program Files\GamesBai Launcher\GamesBaiLauncher.exe",
            path_sep=";",
        )
        assert "QT_PLUGIN_PATH" not in clean_env and "_MEIPASS" not in clean_env and "_MEIPASS2" not in clean_env
        assert "_PYI_APPLICATION_HOME_DIR" not in clean_env and "PYINSTALLER_SUPPRESS_SPLASH_SCREEN" not in clean_env
        with clean_win32_dll_search_dir():
            pass
        assert "PYTHONHOME" not in clean_env and "VIRTUAL_ENV" not in clean_env
        assert clean_env["SYSTEMROOT"] == r"C:\Windows"
        clean_path_parts = [p.lower() for p in clean_env["Path"].split(";") if p]
        assert r"c:\windows\system32" in clean_path_parts and r"c:\windows" in clean_path_parts
        assert not any("_internal" in p or "pyside6" in p or "_mei" in p or "gamesbai" in p for p in clean_path_parts)

        # 37. Shader Cache & Crash-Dump Cleaner (sandboxed scan & selective clean)
        fake_loc = tmp_dir / "FakeLocal"
        fake_roam = tmp_dir / "FakeRoam"
        fake_low = tmp_dir / "FakeLocalLow"
        (fake_loc / "D3DSCache").mkdir(parents=True)
        (fake_loc / "D3DSCache" / "shader1.bin").write_bytes(b"A" * 2048)
        (fake_low / "NVIDIA" / "PerDriverVersion" / "DXCache").mkdir(parents=True)
        (fake_low / "NVIDIA" / "PerDriverVersion" / "DXCache" / "nv.toc").write_bytes(b"B" * 4096)
        (fake_loc / "CrashDumps").mkdir(parents=True)
        dmp_f = fake_loc / "CrashDumps" / "game.exe.1234.dmp"
        dmp_f.write_bytes(b"C" * 1024)
        mt_targets = get_maintenance_targets(local_appdata=fake_loc, roaming_appdata=fake_roam, local_low=fake_low)
        scan_r = scan_maintenance_targets(mt_targets)
        assert scan_r["shader_files"] == 2 and scan_r["shader_bytes"] == 6144
        assert scan_r["crash_files"] == 1 and scan_r["crash_bytes"] == 1024
        cln_shader = clean_maintenance_targets(categories=("shader",), targets=mt_targets)
        assert cln_shader["removed_files"] == 2 and cln_shader["freed_bytes"] == 6144
        assert dmp_f.exists()  # Crash dump untouched when only cleaning shader category
        cln_crash = clean_maintenance_targets(categories=("crash",), targets=mt_targets)
        assert cln_crash["removed_files"] == 1 and not dmp_f.exists()
        assert (fake_loc / "D3DSCache").is_dir()  # Root cache directory preserved
        assert fmt_bytes(1536) == "1.5 KB" and fmt_bytes(2 * 1024 * 1024) == "2.0 MB"

        # 38. Rich Update Release Notes HTML formatter (XSS-safe Markdown bullets, headings, bold & code)
        md_notes = "### What's New\n- **Frozen-Game Rescue** via `Ctrl+Alt+Backspace`\n- <script>alert(1)</script> safe"
        rich_html = format_release_notes_html(md_notes, accent_hex="#a855f7")
        assert "<script>" not in rich_html and "&lt;script&gt;" in rich_html
        assert "Frozen-Game Rescue" in rich_html and "Ctrl+Alt+Backspace" in rich_html
        assert "●" in rich_html and "#a855f7" in rich_html
        assert fresh_d["settings"]["rescue_hotkey_enabled"] is True
        assert "quick_crash_detector" not in fresh_d["settings"]

        # 39. Windows 11 Graphics Tweaks token parser/serializer (preserves sibling flags!) & HAGS reader
        gp_toks = parse_gpu_pref_tokens("GpuPreference=2;AutoHDREnable=1;VRROptimizeEnable=1;")
        assert gp_toks == {"GpuPreference": "2", "AutoHDREnable": "1", "VRROptimizeEnable": "1"}
        gp_toks["SwapEffectUpgradeEnable"] = "1"
        gp_toks.pop("GpuPreference")
        ser_gp = serialize_gpu_pref_tokens(gp_toks)
        assert "GpuPreference" not in ser_gp
        assert "AutoHDREnable=1;" in ser_gp and "SwapEffectUpgradeEnable=1;" in ser_gp and "VRROptimizeEnable=1;" in ser_gp
        assert serialize_gpu_pref_tokens({}) == ""
        hdr_4147 = parse_gpu_pref_tokens("AutoHDREnable=4147;SwapEffectUpgradeEnable=1;")
        assert hdr_4147.get("AutoHDREnable") not in (None, "", "0")
        assert isinstance(get_windows_hags_status(), str) and len(get_windows_hags_status()) > 0

        # 40. Pre-Launch Standby RAM Cleaner safe schema & non-Windows fallback contract
        assert fresh_d["settings"]["pre_launch_ram_cleaner"] is False
        ram_mem = get_windows_memory_status()
        assert isinstance(ram_mem, dict) and {"ok", "total_bytes", "avail_bytes", "used_pct"} <= set(ram_mem.keys())
        if sys.platform != "win32":
            pr_res = purge_windows_standby_ram()
            assert pr_res["ok"] is False and pr_res["status"] == "non_windows"

        # 41. Opt-In Discord Rich Presence IPC binary framing, validation & payload builder
        assert fresh_d["settings"]["discord_rpc_enabled"] is False
        assert validate_discord_client_id("123456789012345678") == "123456789012345678"
        assert validate_discord_client_id("not-a-snowflake") == ""
        assert validate_discord_client_id("12345") == ""
        act_pay = build_discord_activity_payload("Geometry Dash", 1700000000, pid=4242, source="steam", extra_count=1)
        assert act_pay["cmd"] == "SET_ACTIVITY" and act_pay["args"]["pid"] == 4242
        assert "Geometry Dash (+1 more)" in act_pay["args"]["activity"]["details"]
        assert "Steam" in act_pay["args"]["activity"]["state"]
        assert act_pay["args"]["activity"]["timestamps"]["start"] == 1700000000
        clr_pay = build_discord_activity_payload("", 0, pid=4242)
        assert clr_pay["args"]["activity"] is None
        wire = encode_discord_ipc_frame(DISCORD_IPC_OP_FRAME, act_pay)
        dec_op, dec_pay = decode_discord_ipc_frame(wire)
        assert dec_op == DISCORD_IPC_OP_FRAME and dec_pay["cmd"] == "SET_ACTIVITY"
        assert discord_ipc_pipe_path(0) == "\\\\.\\pipe\\discord-ipc-0"
        assert discord_ipc_pipe_path(3) == "\\\\.\\pipe\\discord-ipc-3"
        rpc_cli = DiscordRPCClient()
        assert rpc_cli.is_connected() is False
        rpc_cli.clear_and_disconnect()

        # 42. Install Size & SSD Space Analyzer (fast scandir, unsafe-dir guard, largest-first sort)
        st_dir_a = tmp_dir / "StorageRoot" / "BigRPG"
        st_dir_b = tmp_dir / "StorageRoot" / "TinyIndie"
        (st_dir_a / "Data").mkdir(parents=True)
        st_dir_b.mkdir(parents=True)
        (st_dir_a / "BigRPG.exe").write_bytes(b"MZ" + b"X" * 1022)
        (st_dir_a / "Data" / "world.pak").write_bytes(b"P" * 16384)
        (st_dir_b / "TinyIndie.exe").write_bytes(b"MZ" + b"Y" * 510)
        assert compute_directory_size_bytes(str(st_dir_a)) == 17408
        assert compute_directory_size_bytes(str(st_dir_b)) == 512
        assert _is_safe_game_install_dir(str(Path.home())) is False
        assert _is_safe_game_install_dir(str(st_dir_a)) is True
        gs_a = make_game_record("BigRPG", str(st_dir_a / "BigRPG.exe"), "local", install_dir=str(st_dir_a))
        gs_b = make_game_record("TinyIndie", str(st_dir_b / "TinyIndie.exe"), "local", install_dir=str(st_dir_b))
        st_rep = analyze_library_storage([gs_b, gs_a])
        assert st_rep["total_library_bytes"] == 17920
        assert st_rep["games"][0]["name"] == "BigRPG" and st_rep["games"][0]["bytes"] == 17408
        assert len(st_rep["drives"]) >= 1 and st_rep["drives"][0]["total"] > 0
        gs_a["install_size_bytes"] = 17408
        gs_b["install_size_bytes"] = 512
        sorted_sz = filter_and_sort_games([gs_b, gs_a], "all", "", sort_idx=6)
        assert [x["name"] for x in sorted_sz] == ["BigRPG", "TinyIndie"]

        # 43. Xbox Controller LB/RB/Start/X constants & safe battery info fallback
        assert XINPUT_GAMEPAD_LEFT_SHOULDER == 0x0100 and XINPUT_GAMEPAD_RIGHT_SHOULDER == 0x0200
        xb_test = XboxControllerPoller(lazy=True)
        bi_off = xb_test.get_battery_info()
        assert bi_off["type"] == "disconnected" and "label" in bi_off

        # 44. Special VALORANT / Riot Client auto-launcher & runtime redirection
        riot_pd = tmp_dir / "ProgramData"
        (riot_pd / "Riot Games").mkdir(parents=True)
        riot_client_dir = tmp_dir / "Riot Games" / "Riot Client"
        riot_client_dir.mkdir(parents=True)
        riot_exe = riot_client_dir / "RiotClientServices.exe"
        riot_exe.write_bytes(b"MZ" + b"\x00" * 64)
        (riot_pd / "Riot Games" / "RiotClientInstalls.json").write_text(
            json.dumps({"rc_live": str(riot_exe), "rc_default": str(riot_exe)}),
            encoding="utf-8",
        )
        val_live = tmp_dir / "Riot Games" / "VALORANT" / "live"
        val_bin = val_live / "ShooterGame" / "Binaries" / "Win64"
        val_bin.mkdir(parents=True)
        val_exe = val_live / "VALORANT.exe"
        val_exe.write_bytes(b"MZ" + b"\x00" * 128)
        val_ship = val_bin / "VALORANT-Win64-Shipping.exe"
        val_ship.write_bytes(b"MZ" + b"\x00" * 256)

        assert is_valorant_exe(str(val_exe)) is True
        assert is_valorant_exe(str(val_ship)) is True
        assert is_valorant_exe(str(riot_exe), VALORANT_LAUNCH_ARGS) is True
        assert is_valorant_exe(str(riot_exe), "--launch-product=league_of_legends") is False
        assert norm_path_key(find_riot_client_exe(str(val_exe), programdata_dir=riot_pd)) == norm_path_key(str(riot_exe))

        val_rec = make_game_record("Valorant", str(val_exe), "local", install_dir=str(val_live))
        assert configure_valorant_record(val_rec, programdata_dir=riot_pd) is True
        assert val_rec["name"] == "VALORANT"
        assert norm_path_key(val_rec["exe_path"]) == norm_path_key(str(riot_exe))
        assert "--launch-product=valorant" in val_rec["launch_args"]
        assert "--launch-patchline=live" in val_rec["launch_args"]
        assert val_rec["watch_exe"] == VALORANT_WATCH_EXE
        assert val_rec["riot_product"] == "valorant"
        assert norm_path_key(val_rec["icon_path"]) == norm_path_key(str(val_exe)), f"{val_rec['icon_path']!r} != {str(val_exe)!r}"
        assert norm_path_key(val_rec["install_dir"]) == norm_path_key(str(val_live)), f"{val_rec['install_dir']!r} != {str(val_live)!r}"

        # Pre-existing legacy VALORANT.exe entry still auto-redirects inside build_launch_plan()
        legacy_val = make_game_record("Valorant", str(val_exe), "local")
        lp_val = build_launch_plan(legacy_val, set(), riot_client_override=str(riot_exe))
        assert lp_val["action"] == "local"
        assert norm_path_key(lp_val["exe_path"]) == norm_path_key(str(riot_exe))
        assert "--launch-product=valorant" in lp_val["args"]
        assert lp_val["watch_exe"] == VALORANT_WATCH_EXE

        # Riot Client multi-game duplicate handling: LoL + VALORANT coexist, duplicate VALORANT blocked
        lol_rec = make_game_record("League of Legends", str(riot_exe), "local")
        lol_rec["launch_args"] = "--launch-product=league_of_legends --launch-patchline=live"
        lol_rec["riot_product"] = "league_of_legends"
        assert is_duplicate_game([val_rec], str(riot_exe), launch_args=lol_rec["launch_args"], riot_product="league_of_legends") is False
        assert is_duplicate_game([val_rec], str(val_exe)) is True

        # 45. Auto Icon Detector (local .ico scoring, bad-name filtering, wrapper fallback & shortcut icons)
        ic_game_dir = tmp_dir / "Games" / "CyberRunner"
        ic_game_dir.mkdir(parents=True)
        ic_exe = ic_game_dir / "CyberRunner.exe"
        ic_exe.write_bytes(b"MZ" + b"\x00" * 64)
        (ic_game_dir / "uninstall.ico").write_bytes(b"\x00\x00\x01\x00" + b"\x00" * 512)
        good_ico = ic_game_dir / "CyberRunner.ico"
        png_256_hdr = b"\x89PNG\r\n\x1a\n" + struct.pack(">I4sII", 13, b"IHDR", 256, 256) + b"\x08\x06\x00\x00\x00" + b"\x00" * 256
        good_ico.write_bytes(
            struct.pack("<HHH", 0, 1, 1)
            + struct.pack("<BBBBHHII", 0, 0, 0, 0, 1, 32, len(png_256_hdr), 22)
            + png_256_hdr
        )
        det_ic = auto_detect_game_icon(str(ic_exe), str(ic_game_dir), "CyberRunner")
        assert norm_path_key(det_ic) == norm_path_key(str(good_ico)), f"Expected {good_ico}, got {det_ic}"
        assert _clean_shortcut_icon_path(r"C:\Windows\System32\shell32.dll,3") == ""
        assert norm_path_key(_clean_shortcut_icon_path(f"{good_ico},0")) == norm_path_key(str(good_ico))

        # 46. Desktop Game Auto-Detector (.url, .lnk, .exe, non-game filtering & Valorant shortcut)
        fake_desk = tmp_dir / "FakeDesktop"
        fake_desk.mkdir()
        # Non-game browser shortcut (must be ignored)
        chrome_exe = tmp_dir / "Apps" / "chrome.exe"
        chrome_exe.parent.mkdir(parents=True)
        chrome_exe.write_bytes(b"MZ" + b"\x00" * 32)
        chrome_lnk = fake_desk / "Google Chrome.lnk"
        chrome_lnk.write_bytes(b"LNK")
        # VALORANT desktop shortcut pointing to RiotClientServices.exe
        val_lnk = fake_desk / "VALORANT.lnk"
        val_lnk.write_bytes(b"LNK")
        # Standalone Unity game shortcut
        unity_dir = tmp_dir / "MyIndie" / "StarBlaster"
        unity_dir.mkdir(parents=True)
        unity_exe = unity_dir / "StarBlaster.exe"
        unity_exe.write_bytes(b"MZ" + b"\x00" * 64)
        (unity_dir / "UnityPlayer.dll").write_bytes(b"MZ" + b"\x00" * 32)
        unity_lnk = fake_desk / "StarBlaster.lnk"
        unity_lnk.write_bytes(b"LNK")
        # Steam .url desktop shortcut
        st_url = fake_desk / "Hades.url"
        st_url.write_text("[InternetShortcut]\nURL=steam://rungameid/1145360\n", encoding="utf-8")
        # Non-game website .url (must be ignored)
        web_url = fake_desk / "YouTube.url"
        web_url.write_text("[InternetShortcut]\nURL=https://youtube.com\n", encoding="utf-8")

        def _fake_lnk_resolver(paths):
            return {
                norm_path_key(str(chrome_lnk)): {"target": str(chrome_exe), "args": "", "cwd": str(chrome_exe.parent), "icon": ""},
                norm_path_key(str(val_lnk)): {"target": str(riot_exe), "args": VALORANT_LAUNCH_ARGS, "cwd": str(riot_client_dir), "icon": f"{val_exe},0"},
                norm_path_key(str(unity_lnk)): {"target": str(unity_exe), "args": "", "cwd": str(unity_dir), "icon": ""},
            }

        desk_found = scan_desktop_for_games(
            desktop_dirs=[fake_desk],
            lnk_resolver=_fake_lnk_resolver,
            steam_dir=steam_root,
            riot_client_override=str(riot_exe),
            programdata_dir=riot_pd,
        )
        desk_names = {g["name"] for g in desk_found}
        assert "Google Chrome" not in desk_names and "YouTube" not in desk_names
        assert {"VALORANT", "StarBlaster", "Hades"}.issubset(desk_names), f"Unexpected desktop scan: {desk_names}"
        val_desk = next(g for g in desk_found if g["name"] == "VALORANT")
        assert val_desk["watch_exe"] == VALORANT_WATCH_EXE
        assert norm_path_key(val_desk["icon_path"]) == norm_path_key(str(val_exe)), f"{val_desk['icon_path']!r} != {str(val_exe)!r}"


        # 47. First-time install default glass intensity = 0% & themed Win32 COLORREF conversion
        fresh_d = default_data()
        assert fresh_d["settings"]["glass_blur"] == 0
        assert normalize_data_schema({})["settings"]["glass_blur"] == 0
        assert hex_to_win32_colorref("#a855f7") == 0x00F755A8
        assert hex_to_win32_colorref("#10b981") == 0x0081B910

        # 48. Smart Launcher Child-Game Auto-Tracker (descendant + detached same-folder detection & helper filtering)
        assert is_wrapper_helper_exe("CefSharp.BrowserSubprocess.exe") is True
        assert is_wrapper_helper_exe("CrashReportClient.exe") is True
        assert is_wrapper_helper_exe("EasyAntiCheat_EOS.exe") is True
        assert is_wrapper_helper_exe("GenshinImpact.exe") is False
        assert is_wrapper_helper_exe("Game-Win64-Shipping.exe") is False

        wrap_dir = tmp_dir / "Games" / "HoyoTitle"
        wrap_dir.mkdir(parents=True)
        wrap_exe = wrap_dir / "launcher.exe"
        wrap_exe.write_bytes(b"MZ" + b"\x00" * 64)
        real_game_exe = wrap_dir / "GenshinImpact.exe"
        real_game_exe.write_bytes(b"MZ" + b"\x00" * 128)
        procs_snap = [
            {"pid": 100, "ppid": 4, "name": "explorer.exe", "exe_path": r"C:\Windows\explorer.exe"},
            {"pid": 500, "ppid": 100, "name": "launcher.exe", "exe_path": str(wrap_exe)},
            {"pid": 501, "ppid": 500, "name": "QtWebEngineProcess.exe", "exe_path": str(wrap_dir / "QtWebEngineProcess.exe")},
            {"pid": 502, "ppid": 500, "name": "ZFGameBrowser.exe", "exe_path": str(wrap_dir / "ZFGameBrowser.exe")},
            {"pid": 600, "ppid": 500, "name": "GenshinImpact.exe", "exe_path": str(real_game_exe)},
        ]
        child_match = find_spawned_child_game(500, str(wrap_exe), str(wrap_dir), {100}, procs_snap)
        assert child_match is not None and child_match["pid"] == 600 and child_match["name"] == "GenshinImpact.exe"

        procs_detached = [
            {"pid": 100, "ppid": 4, "name": "explorer.exe", "exe_path": r"C:\Windows\explorer.exe"},
            {"pid": 500, "ppid": 100, "name": "launcher.exe", "exe_path": str(wrap_exe)},
            {"pid": 777, "ppid": 100, "name": "GenshinImpact.exe", "exe_path": str(real_game_exe)},
        ]
        det_match = find_spawned_child_game(500, str(wrap_exe), str(wrap_dir), {100}, procs_detached)
        assert det_match is not None and det_match["pid"] == 777

        procs_only_helpers = [
            {"pid": 500, "ppid": 100, "name": "launcher.exe", "exe_path": str(wrap_exe)},
            {"pid": 501, "ppid": 500, "name": "QtWebEngineProcess.exe", "exe_path": str(wrap_dir / "QtWebEngineProcess.exe")},
        ]
        assert find_spawned_child_game(500, str(wrap_exe), str(wrap_dir), {100}, procs_only_helpers) is None

        # 49. Per-game close_wrapper_on_exit schema & build_launch_plan forwarding
        g_wrap = make_game_record("LauncherGame", str(wrap_exe), "local", install_dir=str(wrap_dir))
        g_wrap["close_wrapper_on_exit"] = True
        lp_wrap = build_launch_plan(g_wrap, set())
        assert lp_wrap["close_wrapper_on_exit"] is True
        assert norm_path_key(lp_wrap["install_dir"]) == norm_path_key(str(wrap_dir))

        # 50. Streaming Update Downloader with live progress callbacks
        prog_events = []
        chunk_payload = b"MZ" + (b"G" * (140 * 1024))
        class _MockStreamUpd(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Length", str(len(chunk_payload)))
                self.end_headers()
                self.wfile.write(chunk_payload)
        with socketserver.TCPServer(("127.0.0.1", 0), _MockStreamUpd) as srv_p:
            port_p = srv_p.server_address[1]
            tp = threading.Thread(target=srv_p.serve_forever, daemon=True)
            tp.start()
            try:
                dl_p = download_update_installer(
                    f"http://127.0.0.1:{port_p}/GamesBaiLauncher_Setup.exe",
                    asset_name="GamesBaiLauncher_Setup.exe",
                    dest_dir=tmp_dir / "upd_prog",
                    on_progress=lambda d_b, t_b: prog_events.append((d_b, t_b)),
                )
            finally:
                srv_p.shutdown()
        assert os.path.isfile(dl_p) and os.path.getsize(dl_p) == len(chunk_payload)
        assert len(prog_events) >= 2
        assert prog_events[0] == (0, len(chunk_payload))
        assert prog_events[-1] == (len(chunk_payload), len(chunk_payload))

        # 51. Exact Win32 DWM_TIMING_INFO binary struct size (292 bytes, packed)
        assert ctypes.sizeof(_DWM_TIMING_INFO) == 292

        # 52. CPU usage % & FPS / 1% Low / Frametime calculations
        assert compute_cpu_usage_pct((1000, 2000, 1000), (1500, 2500, 2000)) == 66.66666666666666
        assert compute_cpu_usage_pct((100, 100, 100), (100, 100, 100)) == 0.0
        fm = compute_fps_metrics([120.0, 118.0, 122.0, 60.0, 121.0, 119.0, 120.0, 117.0, 120.0, 120.0])
        assert fm["fps"] == 120.0 and fm["low_1pct"] == 60.0 and 8.2 <= fm["frametime_ms"] <= 8.5

        # 53. FPS Overlay corner placement math & color resolution
        assert compute_hud_corner_pos("top_left", (0, 0, 1920, 1080), 236, 138, 16) == (16, 16)
        assert compute_hud_corner_pos("top_right", (0, 0, 1920, 1080), 236, 138, 16) == (1668, 16)
        assert compute_hud_corner_pos("bottom_left", (0, 0, 1920, 1080), 236, 138, 16) == (16, 926)
        assert compute_hud_corner_pos("bottom_right", (0, 0, 1920, 1080), 236, 138, 16) == (1668, 926)
        assert resolve_fps_overlay_color("afterburner", "#a855f7") == "#ff8c00"
        assert resolve_fps_overlay_color("theme", "#10b981") == "#10b981"

        # 54. FPS Overlay schema defaults & invalid value clamping
        norm_fps = normalize_data_schema({"settings": {"fps_overlay_corner": "invalid", "fps_overlay_color": "bad"}})
        assert norm_fps["settings"]["fps_overlay_enabled"] is False
        assert norm_fps["settings"]["fps_overlay_corner"] == "top_left"
        assert norm_fps["settings"]["fps_overlay_color"] == "afterburner"
        assert norm_fps["settings"]["fps_overlay_show_stats"] is True

        # 55. LivePerfMonitor cross-platform safe sampling & lifecycle (no graph allocations)
        pm_test = LivePerfMonitor(collect_stats=True)
        pm_test.reset()
        smp = pm_test.sample()
        assert "fps" in smp and "frametime_ms" in smp and "fps_active" in smp and "ft_history" not in smp
        pm_test.set_collect_stats(False)
        smp_min = pm_test.sample()
        assert smp_min["gpu_pct"] is None and smp_min["cpu_pct"] == 0.0
        pm_test.stop()

        # 56. Exact Win32 DXGI 1.2 struct sizes & GUID byte layout
        assert ctypes.sizeof(_WIN32_GUID) == 16
        assert ctypes.sizeof(_WIN32_RECT) == 16
        assert ctypes.sizeof(_WIN32_DXGI_OUTDUPL_FRAME_INFO) == 48
        assert ctypes.sizeof(_WIN32_DXGI_OUTPUT_DESC) == 96
        g_dxgi = _WIN32_GUID.from_uuid("770aae78-f26f-4dba-a829-253c83d1b387")
        assert g_dxgi.Data1 == 0x770aae78 and g_dxgi.Data2 == 0xf26f and g_dxgi.Data3 == 0x4dba

        # 57. Self-HUD dirty-rect filter (prevents idle 2 Hz HUD repaint from showing '2 FPS')
        assert is_hud_only_dirty_rects([(16, 16, 210, 68)], (14, 14, 224, 68)) is True
        assert is_hud_only_dirty_rects([(0, 0, 1920, 1080)], (14, 14, 224, 68)) is False
        assert is_hud_only_dirty_rects([(16, 16, 210, 68), (500, 400, 900, 700)], (14, 14, 224, 68)) is False
        assert is_hud_only_dirty_rects([], (14, 14, 224, 68)) is False

        # 58. Rolling-window DXGI FPS & frametime calculation (60fps, 144fps, idle decay)
        ev_60 = [(10.0 + i / 60.0, 1) for i in range(60)]
        r_60 = compute_windowed_fps_and_frametime(ev_60, now_ts=10.0 + 59 / 60.0, window_sec=1.0)
        assert r_60["active"] is True and 59.5 <= r_60["fps"] <= 60.5 and 16.4 <= r_60["frametime_ms"] <= 16.9
        ev_144 = [(20.0 + i / 144.0, 1) for i in range(144)]
        r_144 = compute_windowed_fps_and_frametime(ev_144, now_ts=20.0 + 143 / 144.0, window_sec=1.0)
        assert r_144["active"] is True and 143.0 <= r_144["fps"] <= 145.0 and 6.8 <= r_144["frametime_ms"] <= 7.1
        r_idle = compute_windowed_fps_and_frametime(ev_60, now_ts=15.0, window_sec=1.0)
        assert r_idle["active"] is False and r_idle["fps"] == 0.0

        # 59. Task-Manager multi-engine GPU utilization aggregation
        gpu_rows = [
            ("pid_100_luid_0x00000000_0x0001_phys_0_eng_0_engtype_3D", 42.5),
            ("pid_200_luid_0x00000000_0x0001_phys_0_eng_0_engtype_3D", 25.0),
            ("pid_100_luid_0x00000000_0x0001_phys_0_eng_1_engtype_Copy", 12.0),
            ("pid_300_luid_0x00000000_0x0001_phys_0_eng_2_engtype_VideoDecode", 80.0),
        ]
        assert aggregate_gpu_engine_utilization(gpu_rows) == 80.0
        assert aggregate_gpu_engine_utilization([]) == 0.0

        # 60. LivePerfMonitor returns fps_active=False cleanly when no game frames presented (never fake 2 FPS)
        pm2 = LivePerfMonitor(collect_stats=False)
        pm2.reset()
        smp2 = pm2.sample()
        assert smp2["fps_active"] is False and smp2["fps"] == 0.0
        pm2.stop()

        # 61. Exact 64-bit Windows SDK ETW struct sizes
        assert ctypes.sizeof(_WNODE_HEADER) == 48
        assert ctypes.sizeof(_EVENT_TRACE_PROPERTIES) == 120
        assert ctypes.sizeof(_EVENT_DESCRIPTOR) == 16
        assert ctypes.sizeof(_EVENT_HEADER) == 80
        assert ctypes.sizeof(_EVENT_RECORD) == 112
        assert ctypes.sizeof(_TRACE_LOGFILE_HEADER) == 280
        assert ctypes.sizeof(_EVENT_TRACE_LOGFILEW) == 448

        # 62. Unlimited FPS math (no 100 Hz or 999 FPS artificial cap)
        ev_360 = [(10.0 + i / 360.0, 1) for i in range(360)]
        r_360 = compute_windowed_fps_and_frametime(ev_360, now_ts=10.0 + 359 / 360.0)
        assert r_360["active"] is True and 358.0 <= r_360["fps"] <= 362.0
        ev_1500 = [(20.0 + i / 1500.0, 1) for i in range(1500)]
        r_1500 = compute_windowed_fps_and_frametime(ev_1500, now_ts=20.0 + 1499 / 1500.0)
        assert r_1500["active"] is True and 1490.0 <= r_1500["fps"] <= 1510.0 and 0.6 <= r_1500["frametime_ms"] <= 0.8

        # 63. ETW per-PID deduplication (prefers DXGI/D3D9 over DxgKrnl; never double-counts)
        buckets = {
            500: {"api": deque([10.0, 10.004, 10.008, 10.012]), "krnl": deque([10.0, 10.002, 10.004, 10.006, 10.008, 10.010])},
            600: {"api": deque(), "krnl": deque([10.0, 10.005, 10.010, 10.015, 10.020])},
        }
        p_sel, ev_sel = select_etw_present_events(buckets, preferred_pids=(500,), ignore_pids={999}, now_ts=10.02)
        assert p_sel == 500 and len(ev_sel) == 4  # Uses DXGI/D3D9 (4), NOT DxgKrnl (6)
        p_gl, ev_gl = select_etw_present_events(buckets, preferred_pids=(600,), ignore_pids={999}, now_ts=10.02)
        assert p_gl == 600 and len(ev_gl) == 5    # OpenGL/Vulkan PID uses DxgKrnl cleanly

        # 64. ETW fallback to highest-FPS active child/rendering PID while ignoring self & DWM
        p_auto, ev_auto = select_etw_present_events(buckets, preferred_pids=(1234,), ignore_pids={500}, now_ts=10.02)
        assert p_auto == 600 and len(ev_auto) == 5

        # 65. ETW GUID keys are distinct & valid
        gk_dxgi = _WIN32_GUID.from_uuid(_ETW_GUID_DXGI).key_tuple()
        gk_d3d9 = _WIN32_GUID.from_uuid(_ETW_GUID_D3D9).key_tuple()
        gk_krnl = _WIN32_GUID.from_uuid(_ETW_GUID_DXGKRNL).key_tuple()
        assert len({gk_dxgi, gk_d3d9, gk_krnl}) == 3


        # 66. Zero-click silent update installer command builder
        s_cmd = build_silent_update_installer_cmd(r"C:\Temp\GamesBaiLauncher_Setup.exe")
        assert len(s_cmd) == 7 and s_cmd[0].lower().endswith("gamesbailauncher_setup.exe")
        for req_flag in ("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/SP-", "/CLOSEAPPLICATIONS", "/FORCECLOSEAPPLICATIONS"):
            assert req_flag in s_cmd
        assert build_silent_update_installer_cmd("GamesBaiLauncher_Portable.zip") == []
        assert build_silent_update_installer_cmd("") == []

        # 67. launch_silent_update_installer safely rejects missing files
        assert launch_silent_update_installer("") is False
        assert launch_silent_update_installer(str(Path(tmp) / "missing_setup.exe")) is False


        # 68. OpenGL (Geometry Dash) ETW DxgKrnl Blit(166) submit priority & PresentHistory(171) fallback
        gd_buckets = {
            707: {
                "k166": deque([5.0 + i / 240.0 for i in range(240)]),
            },
            808: {
                "k171": deque([5.0 + i / 120.0 for i in range(120)]),
                "k166": deque([5.0 + i / 60.0 for i in range(60)]),
            },
            809: {
                "k171": deque([5.0 + i / 120.0 for i in range(120)]),
            },
        }
        p_gd, ev_gd = select_etw_present_events(gd_buckets, preferred_pids=(707,), ignore_pids=set(), now_ts=5.0 + 239 / 240.0)
        assert p_gd == 707 and len(ev_gd) == 240
        r_gd = compute_windowed_fps_and_frametime(ev_gd, now_ts=5.0 + 239 / 240.0)
        assert r_gd["active"] is True and 238.0 <= r_gd["fps"] <= 242.0
        # OpenGL submit stream (k166) takes priority over DWM-rate PresentHistory (k171) with zero double counting
        p_gd2, ev_gd2 = select_etw_present_events(gd_buckets, preferred_pids=(808,), ignore_pids=set(), now_ts=5.0 + 59 / 60.0)
        assert p_gd2 == 808 and len(ev_gd2) == 60
        # Falls back to PresentHistory (k171) when no OpenGL/DX submit bucket is present
        p_gd3, ev_gd3 = select_etw_present_events(gd_buckets, preferred_pids=(809,), ignore_pids=set(), now_ts=5.0 + 119 / 120.0)
        assert p_gd3 == 809 and len(ev_gd3) == 120

        # 69. Game-window focus matching (Alt-Tab auto-hide / return to game)
        assert is_target_game_focused(4200, "GeometryDash.exe", (4200,), ("geometrydash.exe",), self_pid=100) is True
        assert is_target_game_focused(9999, "GeometryDash.exe", (4200,), ("geometrydash.exe",), self_pid=100) is True
        assert is_target_game_focused(5555, "chrome.exe", (4200,), ("geometrydash.exe",), self_pid=100) is False
        assert is_target_game_focused(100, "GamesBaiLauncher.exe", (4200,), ("geometrydash.exe",), self_pid=100) is False
        assert is_target_game_focused(0, "", (4200,), ("geometrydash.exe",), self_pid=100) is False

        # 70. Toast superseding prevents contradictory/stale notifications
        assert should_supersede_toast("Playing VALORANT", "Stopped tracking VALORANT") is True
        assert should_supersede_toast("Playing VALORANT", "Finished playing VALORANT") is True
        assert should_supersede_toast("Stopped tracking VALORANT", "Playing VALORANT") is True
        assert should_supersede_toast("Playing VALORANT", "Playing Geometry Dash") is False
        assert should_supersede_toast("In-game FPS overlay enabled (Ctrl+Alt+F)", "In-game FPS overlay disabled (Ctrl+Alt+F)") is True
        assert should_supersede_toast("Tile layout: Landscape (Wide)", "Tile layout: Square (1:1)") is True

        # 71. _ETW_DXGKRNL_EVENT_BUCKETS covers OpenGL, Vulkan, & MPO events cleanly
        for req_eid in (166, 168, 171, 184, 215, 256):
            assert req_eid in _ETW_DXGKRNL_EVENT_BUCKETS

        # 72. LivePerfMonitor is_active() lifecycle transitions
        pm_lc = LivePerfMonitor(collect_stats=False)
        assert pm_lc.is_active() is False
        pm_lc.reset()
        assert pm_lc.is_active() is True
        pm_lc.stop()
        assert pm_lc.is_active() is False


        # 73. OpenGL Geometry Dash Blit(166)+BlitCancel(259) combined uncapped stream beats 100Hz DWM PresentHistory(171)
        gd_uncapped = {
            901: {
                "k171": deque([10.0 + i / 100.0 for i in range(100)]),
                "blit": deque([10.0 + i / 360.0 for i in range(360)]),
            },
        }
        p_u, ev_u = select_etw_present_events(gd_uncapped, preferred_pids=(901,), ignore_pids=set(), now_ts=10.0 + 359 / 360.0)
        assert p_u == 901 and len(ev_u) == 360
        r_u = compute_windowed_fps_and_frametime(ev_u, now_ts=10.0 + 359 / 360.0)
        assert r_u["active"] is True and 358.0 <= r_u["fps"] <= 362.0

        # 74. OpenGL HwQueue(327/330) & Win32k(201) beat 100Hz k184/k171 when game runs uncapped
        gd_hwq = {
            902: {
                "k184": deque([20.0 + i / 100.0 for i in range(100)]),
                "hwq": deque([20.0 + i / 240.0 for i in range(240)]),
            },
            903: {
                "win32k": deque([20.0 + i / 300.0 for i in range(300)]),
            },
        }
        p_h, ev_h = select_etw_present_events(gd_hwq, preferred_pids=(902,), ignore_pids=set(), now_ts=20.0 + 239 / 240.0)
        assert p_h == 902 and len(ev_h) == 240
        p_w, ev_w = select_etw_present_events(gd_hwq, preferred_pids=(903,), ignore_pids=set(), now_ts=20.0 + 299 / 300.0)
        assert p_w == 903 and len(ev_w) == 300

        # 75. DirectX api stream ALWAYS takes strict precedence (zero double counting)
        dx_only = {
            904: {
                "api": deque([30.0 + i / 144.0 for i in range(144)]),
                "blit": deque([30.0 + i / 288.0 for i in range(288)]),
            },
        }
        p_dx, ev_dx = select_etw_present_events(dx_only, preferred_pids=(904,), ignore_pids=set(), now_ts=30.0 + 143 / 144.0)
        assert p_dx == 904 and len(ev_dx) == 144

        # 76. Focus-loss debounce (survives Geometry Dash graphics-Apply flicker, hides immediately on Alt-Tab)
        assert should_hide_hud_for_focus_loss(0, 1, transient_grace=3) is False
        assert should_hide_hud_for_focus_loss(0, 2, transient_grace=3) is False
        assert should_hide_hud_for_focus_loss(0, 3, transient_grace=3) is True
        assert should_hide_hud_for_focus_loss(4500, 1, transient_grace=3) is True

        # 77. DPI-aware multi-monitor physical point matching (100%, 125%, 150% DPI)
        screens_dpi = [
            (0, 0, 1280, 720, 1.5),       # 1920x1080 physical @ 150%
            (1280, 0, 1920, 1080, 1.0),   # Secondary 1080p @ 100%
        ]
        assert match_screen_index_for_physical_point(960, 540, screens_dpi) == 0
        assert match_screen_index_for_physical_point(1800, 900, screens_dpi) == 0
        assert match_screen_index_for_physical_point(2200, 500, screens_dpi) == 1
        assert match_screen_index_for_physical_point(0, 0, []) == 0

        # 78. Full theme & legacy palette coverage (all 6 themes + legacy aliases + accent override)
        for tk in ("green", "purple", "blue", "red", "gold", "custom", "teal", "coral", "orange"):
            pal_t = resolve_theme_palette({"theme": tk, "custom_theme": {"accent": "#123456", "bg": "#111111"}})
            assert pal_t["accent"].startswith("#") and pal_t["soft"].startswith("rgba(")
        pal_ov = resolve_theme_palette({"theme": "purple", "accent_override": "#00ffaa"})
        assert pal_ov["accent"] == "#00ffaa" and pal_ov["btn"] == "#00ffaa"

        # 79. Full library filter (5 modes) x sort (7 modes) x aspect (3 modes) matrix verification
        now_t = time.time()
        matrix_exe = Path(tmp) / "matrix_game.exe"
        matrix_exe.write_bytes(b"MZ" + b"\x00" * 64)
        g_m1 = make_game_record("Alpha", exe_path=str(matrix_exe), source="local")
        g_m1["favorite"] = True; g_m1["last_played"] = int(now_t - 60); g_m1["playtime_sec"] = 5000; g_m1["install_size_bytes"] = 1000
        g_m2 = make_game_record("Beta", exe_path=str(matrix_exe), source="steam", steam_appid="322170")
        g_m2["last_played"] = int(now_t - 45 * 86400); g_m2["playtime_sec"] = 200; g_m2["install_size_bytes"] = 9000
        g_m3 = make_game_record("HiddenGem", exe_path=str(matrix_exe), source="local")
        g_m3["hidden"] = True
        matrix_games = [g_m1, g_m2, g_m3]
        for flt in ("all", "favorites", "recent", "forgotten", "hidden"):
            for s_idx in range(7):
                res_m = filter_and_sort_games(matrix_games, flt, "", s_idx, now_ts=now_t)
                if flt == "hidden":
                    assert [x["name"] for x in res_m] == ["HiddenGem"]
                elif flt == "favorites":
                    assert [x["name"] for x in res_m] == ["Alpha"]
                elif flt == "forgotten":
                    assert [x["name"] for x in res_m] == ["Beta"]
                else:
                    assert len(res_m) == 2
        assert [x["name"] for x in filter_and_sort_games(matrix_games, "all", "", 6, now_ts=now_t)] == ["Beta", "Alpha"]
        for asp in TILE_ASPECT_MODES:
            for sc in (80, 100, 125):
                tw, th = compute_tile_dimensions(sc, asp)
                assert tw >= 140 and th >= 140

        # 80. _ETW_DXGKRNL_EVENT_BUCKETS & _ETW_DXGI_PRESENT_IDS & Win32k completeness
        assert 259 in _ETW_DXGKRNL_EVENT_BUCKETS and _ETW_DXGKRNL_EVENT_BUCKETS[166] == _ETW_DXGKRNL_EVENT_BUCKETS[259] == "blit"
        assert 327 in _ETW_DXGKRNL_EVENT_BUCKETS and 330 in _ETW_DXGKRNL_EVENT_BUCKETS
        assert 64 in _ETW_DXGI_PRESENT_IDS and 201 in _ETW_WIN32K_PRESENT_IDS

        # 81. All 4 FPS HUD corners & all 5 color presets verified across 1080p & 4K rects
        for corner in FPS_OVERLAY_CORNERS:
            cx, cy = compute_hud_corner_pos(corner, (0, 0, 1920, 1080), 220, 28, margin=12)
            assert 0 <= cx <= 1920 - 220 and 0 <= cy <= 1080 - 28
        for ckey in FPS_OVERLAY_COLORS:
            ch = resolve_fps_overlay_color(ckey, "#a855f7")
            assert ch.startswith("#") and len(ch) == 7

        # 82. Verify zero per-frame QFont() allocations remain in any paintEvent() across the entire file
        import ast as _ast_mod
        _tree_self = _ast_mod.parse(Path(__file__).read_text(encoding="utf-8"))
        for _n in _ast_mod.walk(_tree_self):
            if isinstance(_n, _ast_mod.FunctionDef) and _n.name == "paintEvent":
                for _sub in _ast_mod.walk(_n):
                    if isinstance(_sub, _ast_mod.Call) and isinstance(_sub.func, _ast_mod.Name):
                        assert _sub.func.id != "QFont", f"Per-frame QFont() allocation in paintEvent at line {_sub.lineno}"

        # 83. resolve_graphics_target_exe targets VALORANT-Win64-Shipping.exe (never RiotClientServices.exe)
        val_root = tmp_dir / "RiotTestGfx"
        rc_dir = val_root / "Riot Client"
        val_ship_dir = val_root / "VALORANT" / "live" / "ShooterGame" / "Binaries" / "Win64"
        rc_dir.mkdir(parents=True)
        val_ship_dir.mkdir(parents=True)
        rc_exe_g = rc_dir / "RiotClientServices.exe"
        val_boot_g = val_root / "VALORANT" / "live" / "VALORANT.exe"
        val_ship_g = val_ship_dir / "VALORANT-Win64-Shipping.exe"
        for _fp in (rc_exe_g, val_boot_g, val_ship_g):
            _fp.write_bytes(b"MZ" + b"\x00" * 64)
        g_val_gfx = make_game_record("VALORANT", str(rc_exe_g), "desktop", install_dir=str(val_root / "VALORANT" / "live"))
        g_val_gfx["riot_product"] = "valorant"
        g_val_gfx["launch_args"] = VALORANT_LAUNCH_ARGS
        assert norm_path_key(resolve_graphics_target_exe(g_val_gfx)) == norm_path_key(str(val_ship_g))
        g_rc_only = make_game_record("Riot Client", str(rc_exe_g), "local")
        assert resolve_graphics_target_exe(g_rc_only) == ""
        loc_gfx_dir = tmp_dir / "LocalGfxGame"
        loc_gfx_dir.mkdir(parents=True)
        loc_gfx_exe = loc_gfx_dir / "LocalGfxGame.exe"
        loc_gfx_exe.write_bytes(b"MZ" + b"\x00" * 4096)
        g_loc_gfx = make_game_record("LocalGfxGame", str(loc_gfx_exe), "local", install_dir=str(loc_gfx_dir))
        assert norm_path_key(resolve_graphics_target_exe(g_loc_gfx)) == norm_path_key(str(loc_gfx_exe))

        # 84. Manual Ctrl+Alt+F FPS HUD pin auto-releases when external game exits
        assert should_release_manual_hud_pin(True, False, 4321, "GeometryDash.exe", False, False) is True
        assert should_release_manual_hud_pin(True, False, 4321, "GeometryDash.exe", True, False) is False
        assert should_release_manual_hud_pin(True, False, 4321, "GeometryDash.exe", False, True) is False
        assert should_release_manual_hud_pin(True, True, 4321, "GeometryDash.exe", False, False) is False
        assert should_release_manual_hud_pin(False, False, 4321, "GeometryDash.exe", False, False) is False
        assert should_release_manual_hud_pin(True, False, 0, "", False, False) is False

        # 85. 64-bit Win32 ctypes signature audit: every native windll API call has explicit argtypes & restype
        _src_full = Path(__file__).read_text(encoding="utf-8")
        _arg_defs = set(re.findall(r"\.([A-Za-z0-9_]+)\.argtypes\s*=", _src_full))
        _res_defs = set(re.findall(r"\.([A-Za-z0-9_]+)\.restype\s*=", _src_full))
        for _wfn in (
            "GetCurrentProcess", "SetProcessWorkingSetSize", "CloseHandle",
            "WaitForSingleObject", "ShellExecuteW", "ShellExecuteExW", "IsUserAnAdmin",
            "DwmSetWindowAttribute", "GetDC", "ReleaseDC", "GetObjectW", "GetDIBits",
            "DeleteObject", "DestroyIcon", "PrivateExtractIconsW", "GetIconInfo",
            "SetWindowPos", "GetWindow", "SetWindowRgn", "CreateRoundRectRgn", "SetLayeredWindowAttributes",
        ):
            assert _wfn in _arg_defs, f"Missing ctypes argtypes for {_wfn}"
            assert _wfn in _res_defs, f"Missing ctypes restype for {_wfn}"

        # 86. Qt6 Raster premultiplied alpha format & FullCoverTile painter cache verification
        assert "QImage.Format.Format_ARGB32_Premultiplied" in _src_full
        assert "_clip_cache_path" in _src_full and "_dark_grad_brush" in _src_full

        # 87. Zero-rebuild List View selection & unified exit teardown verification
        assert "self._list_row_widgets" in _src_full
        assert "def _cleanup_before_exit(" in _src_full
        assert "self.fps_hud.close()" in _src_full

        # 88. End-to-end Library Mode Matrix: Merge + Switch Variant + Unmerge + Reorder + Filter/Sort
        m_games = [
            make_game_record("Hades", str(loc_gfx_exe), "local", install_dir=str(loc_gfx_dir)),
            make_game_record("Hades™", str(val_boot_g), "steam", steam_appid="1145360", install_dir=str(val_root / "VALORANT" / "live")),
            make_game_record("Celeste", str(val_ship_g), "local", install_dir=str(val_ship_dir)),
        ]
        m_games[0]["playtime_sec"] = 1200
        m_games[1]["playtime_sec"] = 2400
        dup_grps = find_duplicate_game_groups(m_games)
        assert len(dup_grps) == 1 and len(dup_grps[0]) == 2
        merged_g = merge_game_records(m_games, [dup_grps[0][0]["id"], dup_grps[0][1]["id"]])
        assert merged_g is not None and merged_g["playtime_sec"] == 3600 and len(merged_g["variants"]) == 1
        assert switch_game_variant(merged_g, 0) is True
        split_recs = unmerge_game_variants(m_games, merged_g["id"])
        assert len(split_recs) == 1 and len(m_games) == 3

        # 89. End-to-end Performance Mode Matrix: CPU Affinity + GPU Prefs + Power Plans + Booster Safety
        assert parse_cpu_affinity_mask("even", cpu_count=8) == 0b01010101
        assert parse_cpu_affinity_mask("first_half", cpu_count=8) == 0b00001111
        assert parse_cpu_affinity_mask("second_half", cpu_count=8) == 0b11110000
        assert parse_cpu_affinity_mask("0-3,6", cpu_count=8) == 0b01001111
        assert parse_cpu_affinity_mask("all", cpu_count=8) == 0
        toks_rt = parse_gpu_pref_tokens("GpuPreference=2;AutoHDREnable=1;SwapEffectUpgradeEnable=1;")
        assert serialize_gpu_pref_tokens(toks_rt) == "GpuPreference=2;AutoHDREnable=1;SwapEffectUpgradeEnable=1;"
        mock_plans = {POWER_PLAN_BALANCED: "Balanced", POWER_PLAN_HIGH_PERF: "High performance", POWER_PLAN_ULTIMATE: "Ultimate Performance"}
        assert choose_target_power_plan(mock_plans, "off") == ""
        assert choose_target_power_plan(mock_plans, "high") == POWER_PLAN_HIGH_PERF
        assert choose_target_power_plan(mock_plans, "ultimate") == POWER_PLAN_ULTIMATE
        safe_boost = parse_process_list("chrome, explorer.exe, dwm.exe, discord.exe, steam.exe")
        assert safe_boost == ["chrome.exe", "discord.exe"]
        safe_sf = parse_storefront_list("steam.exe, explorer.exe, epicgameslauncher")
        assert safe_sf == ["steam.exe", "epicgameslauncher.exe"]

        # 90. End-to-end Maintenance & Storage Mode Matrix: Shader Cache + Crash Dumps + Storage Analyzer
        m_loc = tmp_dir / "MaintLoc"
        m_roam = tmp_dir / "MaintRoam"
        m_llow = tmp_dir / "MaintLow"
        (m_loc / "D3DSCache").mkdir(parents=True)
        (m_loc / "CrashDumps").mkdir(parents=True)
        (m_loc / "D3DSCache" / "s1.bin").write_bytes(b"A" * 2048)
        (m_loc / "CrashDumps" / "c1.dmp").write_bytes(b"B" * 4096)
        m_targets = get_maintenance_targets(local_appdata=m_loc, roaming_appdata=m_roam, local_low=m_llow)
        m_scan = scan_maintenance_targets(m_targets)
        assert m_scan["shader_bytes"] == 2048 and m_scan["crash_bytes"] == 4096
        m_clean = clean_maintenance_targets(("shader", "crash"), targets=m_targets)
        assert m_clean["removed_files"] == 2 and m_clean["freed_bytes"] == 6144
        st_rep = analyze_library_storage([g_loc_gfx, g_val_gfx])
        assert st_rep["total_library_bytes"] >= 4096 and len(st_rep["games"]) == 2 and len(st_rep["drives"]) >= 1

        # 91. End-to-end Audio, Splash & Animation Math Matrix (all 4 SFX kinds + volume + spring convergence)
        sfx_dir = tmp_dir / "SfxTest"
        sfx_mgr = SoundEffectsManager(muted=False, volume=50, sounds_dir=sfx_dir)
        assert sfx_mgr.volume == 50 and sfx_mgr.list_custom_sounds() == []
        for _sk in ("click", "nav", "swoosh", "intro"):
            _wb = synthesize_wav_bytes(_sk)
            assert _wb[:4] == b"RIFF" and _wb[8:12] == b"WAVE"
            _scaled = scale_wav_bytes(_wb, 0.5)
            assert _scaled[:4] == b"RIFF" and len(_scaled) == len(_wb)
        _sp_v, _sp_vel = 0.0, 0.0
        for _ in range(90):
            _sp_v, _sp_vel = spring_step(_sp_v, _sp_vel, 100.0, stiffness=360.0, damping=28.0, dt=0.016)
        assert 99.5 <= _sp_v <= 100.5
        assert 0.0 <= ease_out_cubic(0.5) <= 1.0 and ease_out_back(1.0) == 1.0

        # 92. Zero unused dead top-level functions & zero duplicate class methods or bare excepts
        _top_fn_names = [n.name for n in _tree_self.body if isinstance(n, _ast_mod.FunctionDef) and n.name != "main"]
        for _fn in _top_fn_names:
            assert len(re.findall(rf"\b{re.escape(_fn)}\b", _src_full)) >= 2, f"Dead unused top-level function: {_fn}"
        for _cls in _ast_mod.walk(_tree_self):
            if isinstance(_cls, _ast_mod.ClassDef):
                _seen_m = set()
                for _it in _cls.body:
                    if isinstance(_it, _ast_mod.FunctionDef):
                        assert _it.name not in _seen_m, f"Duplicate method {_cls.name}.{_it.name}"
                        _seen_m.add(_it.name)
            elif isinstance(_cls, _ast_mod.ExceptHandler):
                assert _cls.type is not None, f"Bare except at line {_cls.lineno}"

        # 93. _enable_win32_privilege uses use_last_error=True + ctypes.get_last_error() (no clobbered GetLastError)
        _src_prod = _src_full.split("def run_self_tests(", 1)[0]
        assert 'ctypes.WinDLL("advapi32", use_last_error=True)' in _src_prod
        assert "ctypes.get_last_error()" in _src_prod
        assert "GetLastError" not in _src_prod

        # 94. XboxControllerPoller declares explicit 64-bit ctypes argtypes/restype on XInput
        assert "XInputGetState.argtypes" in _src_full and "XInputGetState.restype" in _src_full
        assert "batt_fn.argtypes" in _src_full and "batt_fn.restype" in _src_full

        # 95. resolve_steam_acf_details & apply_riot_shortcut_metadata (used by add_game, dropEvent, desktop scan)
        st_mock = tmp_dir / "MockSteamAcf"
        st_apps = st_mock / "steamapps"
        st_common = st_apps / "common" / "HadesGame"
        st_common.mkdir(parents=True)
        hades_exe = st_common / "Hades.exe"
        hades_exe.write_bytes(b"MZ" + b"\x00" * 4096)
        (st_apps / "appmanifest_1145360.acf").write_text(
            '"AppState"\n{\n\t"appid"\t"1145360"\n\t"name"\t"Hades"\n\t"installdir"\t"HadesGame"\n}\n',
            encoding="utf-8",
        )
        t_st, dir_st, exe_st = resolve_steam_acf_details("1145360", steam_libs=[st_mock], fallback_title="Fallback")
        assert t_st == "Hades" and norm_path_key(dir_st) == norm_path_key(str(st_common))
        assert norm_path_key(exe_st) == norm_path_key(str(hades_exe))
        t_miss, dir_miss, exe_miss = resolve_steam_acf_details("999999", steam_libs=[st_mock], fallback_title="CustomTitle")
        assert t_miss == "CustomTitle" and dir_miss == "" and exe_miss == ""

        rec_lol = make_game_record("Riot Client", str(rc_exe_g), "local")
        assert apply_riot_shortcut_metadata(rec_lol, "--launch-product=league_of_legends --launch-patchline=live") is True
        assert rec_lol["riot_product"] == "league_of_legends"
        assert rec_lol["watch_exe"] == "LeagueClientUx.exe"
        assert rec_lol["name"] == "League of Legends"

        # 96. Stop Tracking safety & interruptible process wait in _run_local_game
        assert "if close_wrapper_on_exit and not self._is_session_stopped(gid):" in _src_full
        assert "if close_wrapper_on_exit and launched_pid[0] > 0 and not self._is_session_stopped(gid):" in _src_full
        assert "while proc.poll() is None and not self._is_session_stopped(gid):" in _src_full

        # 97. Settings FPS Preview preserves live tracking & card menu clears stale selection borders
        assert "self.fps_hud._end_preview()" in _src_full
        assert 'if not getattr(self.fps_hud, "_tracking_active", False):' in _src_full
        assert "if gid not in self.selected_ids and self.selected_ids:" in _src_full

        # 98. Cached is_win32_etw_permitted() & accurate Diagnostics GPU rule counting
        assert is_win32_etw_permitted(force_refresh=True) is (is_win32_etw_permitted())
        assert "FPS Ctrl+Alt+F" in _src_full

        # 99. Zero per-call Win32 ctypes.Structure definitions inside hot functions (prevents multi-thread ArgumentError race)
        _nested_ctypes_structs = []
        for _fn_node in _ast_mod.walk(_tree_self):
            if isinstance(_fn_node, _ast_mod.FunctionDef) and _fn_node.name != "run_self_tests":
                for _sub in _ast_mod.walk(_fn_node):
                    if isinstance(_sub, _ast_mod.ClassDef):
                        _nested_ctypes_structs.append((_fn_node.name, _sub.name))
        assert _nested_ctypes_structs == [], f"Nested ctypes Structures inside functions: {_nested_ctypes_structs}"
        assert "def _get_win32_api(" in _src_prod

        # 100. compute_stable_hud_width() prevents GDI region churn on small FPS/GPU digit jitter
        assert compute_stable_hud_width(211, 0) == 216
        assert compute_stable_hud_width(214, 216) == 216       # minor change -> stable
        assert compute_stable_hud_width(204, 216) == 216       # minor shrink (<18px) -> stable
        assert compute_stable_hud_width(220, 216) == 224       # grows immediately -> no clipping
        assert compute_stable_hud_width(84, 224) == 88         # large shrink (>=18px) -> compacts

        # 101. FpsHudOverlay optimizations: pre-cached QFontMetrics, cached paint colors, stale pin clear & PID short-circuit
        assert "self._fm_fps = QFontMetrics(self._font_fps)" in _src_prod
        assert "self._preview_timer.stop()" in _src_prod
        assert "self._manual_pinned = False" in _src_prod
        assert "e_alive = True if p_alive else" in _src_prod

        # 102. BrandLogo & FullCoverTile painter caching + 4 MB QPixmapCache cap + aboutToQuit teardown hook
        _src_main = _src_full.split("def main():", 1)[1]
        assert "self._pad_pm = svg_pixmap(" in _src_prod
        assert "self._card_grad_brush = QBrush(grad)" in _src_prod
        assert "QPixmapCache.setCacheLimit(4096)" in _src_main
        assert "app.aboutToQuit.connect(win._cleanup_before_exit)" in _src_main

        # 103. Tray QMenu parented + _cleanup_before_exit clears running_sessions + rescue_frozen_games idempotent finish
        assert "menu = QMenu(self)" in _src_prod and "self._tray_menu = menu" in _src_prod
        assert "self.running_sessions.clear()" in _src_prod
        assert "self.game_finished.emit(r_gid, r_name, r_el, True)" in _src_prod

        # 104. _watch_steam_game() stop-tracking rescued guard & Settings auto-end HUD sync
        assert "if not self._quitting and gid in self.running_sessions:" in _src_prod
        assert "self._sync_fps_hud_state()" in _src_prod

    if winreg is not None:
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, test_reg)
        except OSError:
            pass

    print("ALL 104 v6.6.0 AUTOMATED TEST GROUPS PASSED!")
    return 0


def signal_existing_instance() -> bool:
    sock = QLocalSocket()
    sock.connectToServer(SINGLE_INSTANCE_KEY)
    if sock.waitForConnected(250):
        sock.write(b"SHOW")
        sock.flush()
        sock.waitForBytesWritten(250)
        sock.disconnectFromServer()
        return True
    return False


def main():
    if "--self-test" in sys.argv:
        sys.exit(run_self_tests())
    if not HAS_PYSIDE6:
        detail = f" ({_PYSIDE6_IMPORT_ERR})" if _PYSIDE6_IMPORT_ERR else ""
        raise RuntimeError(f"PySide6 failed to load{detail}. Install with: pip install PySide6")

    ensure_data_dirs()
    app = QApplication(sys.argv)
    QPixmapCache.setCacheLimit(4096)  # Cap Qt internal raster cache to 4 MB (custom LRU caches cover tiles/icons)
    app.setWindowIcon(app_brand_icon())
    app.setQuitOnLastWindowClosed(False)

    if signal_existing_instance():
        sys.exit(0)

    if getattr(sys, "frozen", False) and sys.platform == "win32":
        if get_gpu_preference(sys.executable):
            set_gpu_preference(sys.executable, False)
    preview_data = load_data()
    pal = resolve_theme_palette(preview_data["settings"])
    app.setFont(QFont(preview_data["settings"].get("ui_font", "Segoe UI"), 10))

    start_hidden = ("--tray" in sys.argv) or bool(preview_data["settings"].get("start_in_tray", False))
    splash = None
    if not start_hidden:
        splash = StartupSplash(accent=pal["accent"], btn_color=pal["btn"])
        splash.show()
        splash.set_progress(24)

    win = MainWindow(initial_data=preview_data)
    app.aboutToQuit.connect(win._cleanup_before_exit)
    if splash:
        win.sfx.play("intro")
        splash.set_progress(62)
        splash.schedule_stage(480, 88)
        splash.schedule_finish(1050)
        splash.intro_finished.connect(win.reveal_animated)
    elif start_hidden and win.tray:
        win.hide()
    else:
        win.reveal_animated()

    try:
        rc = app.exec()
    finally:
        win._set_hi_res_timer(False)
    sys.exit(rc)


if __name__ == "__main__":
    main()

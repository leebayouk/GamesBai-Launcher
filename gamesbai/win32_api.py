"""Windows native ctypes bindings, process/GPU/power helpers, Discord IPC, and XInput controller."""
import contextlib
import ctypes
import json
import os
import re
import struct
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

from .constants import (
    APP_DISPLAY_NAME,
    APP_NAME,
    BACKDROP_MODES,
    CORE_PROTECTED_PROCESSES,
    CPU_PRIORITY_FLAGS,
    DISCORD_IPC_OP_CLOSE,
    DISCORD_IPC_OP_FRAME,
    DISCORD_IPC_OP_HANDSHAKE,
    DWMSBT_NONE,
    DWMWA_SYSTEMBACKDROP_TYPE,
    DWMWA_USE_IMMERSIVE_DARK_MODE,
    DWMWA_WINDOW_CORNER_PREFERENCE,
    GAME_MODE_REG_PATH,
    GPU_REG_PATH,
    HAGS_REG_PATH,
    LEGACY_APP_NAME,
    NON_GAME_DESKTOP_EXES,
    POWER_PLAN_HIGH_PERF,
    POWER_PLAN_ULTIMATE,
    PROTECTED_PROCESSES,
    RUN_REG_PATH,
    WRAPPER_HELPER_EXES,
    WRAPPER_HELPER_KEYWORDS,
    XINPUT_GAMEPAD_A,
    XINPUT_GAMEPAD_B,
    XINPUT_GAMEPAD_DPAD_DOWN,
    XINPUT_GAMEPAD_DPAD_LEFT,
    XINPUT_GAMEPAD_DPAD_RIGHT,
    XINPUT_GAMEPAD_DPAD_UP,
    XINPUT_GAMEPAD_LEFT_SHOULDER,
    XINPUT_GAMEPAD_RIGHT_SHOULDER,
    XINPUT_GAMEPAD_START,
    XINPUT_GAMEPAD_X,
    XINPUT_GAMEPAD_Y,
    winreg,
)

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


class _WIN32_JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("PerProcessUserTimeLimit", ctypes.c_int64),
        ("PerJobUserTimeLimit", ctypes.c_int64),
        ("LimitFlags", ctypes.c_uint32),
        ("MinimumWorkingSetSize", ctypes.c_size_t),
        ("MaximumWorkingSetSize", ctypes.c_size_t),
        ("ActiveProcessLimit", ctypes.c_uint32),
        ("Affinity", ctypes.c_size_t),
        ("PriorityClass", ctypes.c_uint32),
        ("SchedulingClass", ctypes.c_uint32),
    ]


class _WIN32_IO_COUNTERS(ctypes.Structure):
    _fields_ = [
        ("ReadOperationCount", ctypes.c_uint64),
        ("WriteOperationCount", ctypes.c_uint64),
        ("OtherOperationCount", ctypes.c_uint64),
        ("ReadTransferCount", ctypes.c_uint64),
        ("WriteTransferCount", ctypes.c_uint64),
        ("OtherTransferCount", ctypes.c_uint64),
    ]


class _WIN32_JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("BasicLimitInformation", _WIN32_JOBOBJECT_BASIC_LIMIT_INFORMATION),
        ("IoInfo", _WIN32_IO_COUNTERS),
        ("ProcessMemoryLimit", ctypes.c_size_t),
        ("JobMemoryLimit", ctypes.c_size_t),
        ("PeakProcessMemoryUsed", ctypes.c_size_t),
        ("PeakJobMemoryUsed", ctypes.c_size_t),
    ]


class _WIN32_JOBOBJECT_ASSOCIATE_COMPLETION_PORT(ctypes.Structure):
    _fields_ = [
        ("CompletionKey", ctypes.c_void_p),
        ("CompletionPort", ctypes.c_void_p),
    ]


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
            if hasattr(k32, "K32EmptyWorkingSet"):
                k32.K32EmptyWorkingSet.argtypes = [ctypes.c_void_p]
                k32.K32EmptyWorkingSet.restype = ctypes.c_int
            k32.GlobalMemoryStatusEx.argtypes = [ctypes.POINTER(_WIN32_MEMORYSTATUSEX)]
            k32.GlobalMemoryStatusEx.restype = ctypes.c_int
            k32.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
            k32.SetPriorityClass.restype = ctypes.c_int
            if hasattr(k32, "SetProcessInformation"):
                k32.SetProcessInformation.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
                k32.SetProcessInformation.restype = ctypes.c_int
            k32.SetThreadExecutionState.argtypes = [ctypes.c_uint32]
            k32.SetThreadExecutionState.restype = ctypes.c_uint32
            k32.CloseHandle.argtypes = [ctypes.c_void_p]
            k32.CloseHandle.restype = ctypes.c_int
            val = k32
        elif group == "kernel32_job":
            k32 = ctypes.windll.kernel32
            k32.CreateEventW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_wchar_p]
            k32.CreateEventW.restype = ctypes.c_void_p
            k32.SetEvent.argtypes = [ctypes.c_void_p]
            k32.SetEvent.restype = ctypes.c_int
            k32.ResetEvent.argtypes = [ctypes.c_void_p]
            k32.ResetEvent.restype = ctypes.c_int
            k32.WaitForMultipleObjects.argtypes = [ctypes.c_uint32, ctypes.c_void_p, ctypes.c_int, ctypes.c_uint32]
            k32.WaitForMultipleObjects.restype = ctypes.c_uint32
            k32.CreateJobObjectW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p]
            k32.CreateJobObjectW.restype = ctypes.c_void_p
            k32.SetInformationJobObject.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
            k32.SetInformationJobObject.restype = ctypes.c_int
            k32.AssignProcessToJobObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
            k32.AssignProcessToJobObject.restype = ctypes.c_int
            k32.TerminateJobObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
            k32.TerminateJobObject.restype = ctypes.c_int
            k32.CreateIoCompletionPort.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint32]
            k32.CreateIoCompletionPort.restype = ctypes.c_void_p
            k32.GetQueuedCompletionStatus.argtypes = [
                ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32), ctypes.POINTER(ctypes.c_size_t),
                ctypes.POINTER(ctypes.c_void_p), ctypes.c_uint32,
            ]
            k32.GetQueuedCompletionStatus.restype = ctypes.c_int
            k32.PostQueuedCompletionStatus.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_size_t, ctypes.c_void_p]
            k32.PostQueuedCompletionStatus.restype = ctypes.c_int
            k32.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
            k32.OpenProcess.restype = ctypes.c_void_p
            k32.CloseHandle.argtypes = [ctypes.c_void_p]
            k32.CloseHandle.restype = ctypes.c_int
            val = k32
        elif group == "user32_win":
            u32 = ctypes.windll.user32
            u32.SetWindowPos.argtypes = [
                ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_int,
                ctypes.c_int, ctypes.c_int, ctypes.c_uint,
            ]
            u32.SetWindowPos.restype = ctypes.c_int
            u32.SetForegroundWindow.argtypes = [ctypes.c_void_p]
            u32.SetForegroundWindow.restype = ctypes.c_int
            val = u32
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


class _WIN32_PROCESS_POWER_THROTTLING_STATE(ctypes.Structure):
    _fields_ = [
        ("Version", ctypes.c_uint32),
        ("ControlMask", ctypes.c_uint32),
        ("StateMask", ctypes.c_uint32),
    ]


def trim_windows_working_set() -> bool:
    """Ask Windows to trim unused working-set RAM when GamesBai Launcher is minimized to tray."""
    if sys.platform != "win32":
        return False
    try:
        k32 = _get_win32_api("kernel32_sys")
        handle = ctypes.c_void_p(k32.GetCurrentProcess())
        if hasattr(k32, "K32EmptyWorkingSet") and k32.K32EmptyWorkingSet(handle):
            return True
        return bool(k32.SetProcessWorkingSetSize(handle, ctypes.c_size_t(-1), ctypes.c_size_t(-1)))
    except Exception:
        return False


def set_launcher_gaming_eco_mode(enable: bool) -> bool:
    """Throttle GamesBai Launcher itself (BELOW_NORMAL + Windows EcoQoS + RAM trim) while a game is running,
    and restore NORMAL priority + full responsiveness the moment the game exits.
    """
    if sys.platform != "win32":
        return False
    ok = False
    try:
        k32 = _get_win32_api("kernel32_sys")
        hproc = k32.GetCurrentProcess()
        BELOW_NORMAL = 0x00004000
        NORMAL = 0x00000020
        ok = bool(k32.SetPriorityClass(ctypes.c_void_p(hproc), BELOW_NORMAL if enable else NORMAL))
        # Windows 10/11 EcoQoS (ProcessPowerThrottling = 4, EXECUTION_SPEED = 0x1)
        if hasattr(k32, "SetProcessInformation"):
            st = _WIN32_PROCESS_POWER_THROTTLING_STATE(1, 0x1, 0x1 if enable else 0x0)
            k32.SetProcessInformation(ctypes.c_void_p(hproc), 4, ctypes.byref(st), ctypes.sizeof(st))
    except Exception:
        pass
    if enable:
        trim_windows_working_set()
    return ok


def set_display_keep_awake(enable: bool) -> bool:
    """Prevent display dimming/sleep while a game is actively running (especially for controller sessions)."""
    if sys.platform != "win32":
        return False
    try:
        k32 = _get_win32_api("kernel32_sys")
        ES_CONTINUOUS = 0x80000000
        ES_SYSTEM_REQUIRED = 0x00000001
        ES_DISPLAY_REQUIRED = 0x00000002
        flags = (ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED) if enable else ES_CONTINUOUS
        return bool(k32.SetThreadExecutionState(flags))
    except Exception:
        return False


def norm_path_key(path_str: str) -> str:
    if not path_str:
        return ""
    cleaned = str(path_str).strip().strip('"').replace("\\", "/")
    if len(cleaned) >= 3 and cleaned[1] == ":" and cleaned[2] == "/" and cleaned[0].isalpha():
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


def build_startup_command(executable: str, script_file: str, is_frozen: bool, start_in_tray: bool) -> str:
    base = f'"{executable}"' if is_frozen else f'"{executable}" "{os.path.abspath(script_file)}"'
    return f"{base} --tray" if start_in_tray else base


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


def parse_env_vars_text(raw: str) -> dict:
    """Parse semicolon- or newline-delimited `KEY=VALUE` environment overrides into a dict."""
    out = {}
    if not raw:
        return out
    for chunk in re.split(r"[;\r\n]+", str(raw)):
        entry = chunk.strip()
        if not entry or entry.startswith("#") or "=" not in entry:
            continue
        k, v = entry.split("=", 1)
        k = k.strip()
        if not k or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.-]*", k):
            continue
        v = v.strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in ('"', "'"):
            v = v[1:-1]
        out[k] = v
    return out


def build_clean_game_env(
    base_env: dict = None,
    meipass: str = None,
    frozen_exe: str = None,
    path_sep: str = None,
    extra_env: dict = None,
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
    if isinstance(extra_env, dict) and extra_env:
        existing_ci = {k.upper(): k for k in env}
        for ek, ev in extra_env.items():
            k_str = str(ek or "").strip()
            if not k_str:
                continue
            prev_k = existing_ci.get(k_str.upper())
            if prev_k is not None and prev_k != k_str:
                env.pop(prev_k, None)
            env[k_str] = str(ev)
            existing_ci[k_str.upper()] = k_str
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
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, GPU_REG_PATH, 0, winreg.KEY_READ) as key:
            val, _ = winreg.QueryValueEx(key, p)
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
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, GPU_REG_PATH, 0, winreg.KEY_READ) as rkey:
                existing, _ = winreg.QueryValueEx(rkey, p)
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
        serialized = serialize_gpu_pref_tokens(toks)
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, GPU_REG_PATH, 0, winreg.KEY_SET_VALUE) as wkey:
            if serialized:
                winreg.SetValueEx(wkey, p, 0, winreg.REG_SZ, serialized)
            else:
                try:
                    winreg.DeleteValue(wkey, p)
                except FileNotFoundError:
                    pass
        return True
    except Exception:
        return False


def get_windows_hags_status() -> str:
    """Check Windows 11 Hardware-Accelerated GPU Scheduling (HwSchMode) status."""
    if winreg is None:
        return "Non-Windows"
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, HAGS_REG_PATH, 0, winreg.KEY_READ) as key:
            val, _ = winreg.QueryValueEx(key, "HwSchMode")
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


def _win32_snapshot_processes(resolve_paths_exclude: set = None, include_names: set = None) -> list:
    """Snapshot running Windows processes with PID, parent PID, exe name, and optional path lookup."""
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
        inc_low = {str(n).lower() for n in include_names} if include_names else None
        try:
            pe = _WIN32_PROCESSENTRY32W()
            pe.dwSize = ctypes.sizeof(_WIN32_PROCESSENTRY32W)
            if k32.Process32FirstW(snap, ctypes.byref(pe)):
                while True:
                    pid = int(pe.th32ProcessID)
                    ppid = int(pe.th32ParentProcessID)
                    name = pe.szExeFile or ""
                    epath = ""
                    if inc_low is not None:
                        if name.lower() in inc_low:
                            epath = _win32_query_process_path(pid)
                    elif excl is not None and pid not in excl and name and not is_wrapper_helper_exe(name):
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
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders",
                0,
                winreg.KEY_READ,
            ) as key:
                val, _ = winreg.QueryValueEx(key, "Desktop")
            _add(val)
        except Exception:
            pass
        try:
            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders",
                0,
                winreg.KEY_READ,
            ) as key:
                val, _ = winreg.QueryValueEx(key, "Common Desktop")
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


def resolve_windows_lnk_batch(lnk_paths: list) -> dict:
    """Resolve TargetPath, Arguments, WorkingDirectory & IconLocation natively via binary MS-SHLLINK (PowerShell fallback only when needed)."""
    if not lnk_paths:
        return {}
    clean_paths = [str(p) for p in lnk_paths if p and str(p).lower().endswith(".lnk") and os.path.isfile(str(p))]
    if not clean_paths:
        return {}
    result = {}
    fallback_paths = []
    for p in clean_paths:
        raw_bytes = b""
        try:
            raw_bytes = Path(p).read_bytes()
            parsed_bin = parse_windows_lnk_binary(raw_bytes)
        except OSError:
            parsed_bin = {"target": "", "args": "", "cwd": "", "icon": ""}
        tgt = parsed_bin.get("target", "")
        has_args_flag = bool(len(raw_bytes) >= 0x18 and (struct.unpack_from("<I", raw_bytes, 0x14)[0] & 0x0020))
        tgt_low = os.path.basename(tgt.replace("\\", "/")).lower() if tgt else ""
        needs_ps = (
            (not tgt)
            or (sys.platform == "win32" and not os.path.isfile(tgt))
            or (has_args_flag and not parsed_bin.get("args"))
            or (tgt_low in ("riotclientservices.exe", "riotclientux.exe") and not parsed_bin.get("args"))
        )
        if tgt:
            result[norm_path_key(p)] = parsed_bin
        if needs_ps:
            fallback_paths.append(p)
    if not fallback_paths or sys.platform != "win32":
        return result
    clean_paths = fallback_paths
    try:
        items_ps = ",".join("'" + p.replace("'", "''") + "'" for p in clean_paths)
        ps_script = (
            "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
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
            encoding="utf-8",
            errors="ignore",
            creationflags=subprocess.CREATE_NO_WINDOW,
            timeout=10,
        ).strip()
        if not raw:
            return result
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            parsed = [parsed]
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
        return result


def resolve_windows_lnk_info(lnk_path: str) -> dict:
    """Resolve a single Windows .lnk file into {'target', 'args', 'cwd', 'icon'}."""
    res = resolve_windows_lnk_batch([lnk_path])
    return res.get(norm_path_key(lnk_path), {"target": "", "args": "", "cwd": "", "icon": ""})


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


def set_startup_registry(enable: bool, start_in_tray: bool = False) -> bool:
    if winreg is None:
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_REG_PATH, 0, winreg.KEY_SET_VALUE) as key:
            # Remove stale legacy MyGameLauncher startup entry if present
            try:
                winreg.DeleteValue(key, LEGACY_APP_NAME)
            except FileNotFoundError:
                pass
            if enable:
                cmd = build_startup_command(
                    sys.executable, str(Path(__file__).resolve().parent.parent / "launcher.py"), getattr(sys, "frozen", False), start_in_tray
                )
                winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, cmd)
            else:
                try:
                    winreg.DeleteValue(key, APP_NAME)
                except FileNotFoundError:
                    pass
        return True
    except Exception:
        return False


def get_steam_path():
    if winreg is not None:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
                path, _ = winreg.QueryValueEx(key, "SteamPath")
            return Path(path)
        except Exception:
            pass
    fallback = Path(r"C:\Program Files (x86)\Steam")
    return fallback if fallback.exists() else None


def resolve_windows_lnk(lnk_path: str) -> str:
    if not lnk_path or not lnk_path.lower().endswith(".lnk") or not os.path.isfile(lnk_path):
        return ""
    try:
        bin_info = parse_windows_lnk_binary(Path(lnk_path).read_bytes())
        tgt = (bin_info.get("target") or "").strip()
        if tgt and os.path.isfile(tgt) and tgt.lower().endswith(".exe"):
            return tgt
    except OSError:
        pass
    if sys.platform != "win32":
        return ""
    try:
        escaped = lnk_path.replace("'", "''")
        out = subprocess.check_output(
            [
                "powershell", "-NoProfile", "-Command",
                f"[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; (New-Object -ComObject WScript.Shell).CreateShortcut('{escaped}').TargetPath",
            ],
            encoding="utf-8",
            errors="ignore",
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
    working_dir: str = "",
) -> bool:
    if sys.platform != "win32":
        return False

    sei = _WIN32_SHELLEXECUTEINFOW()
    sei.cbSize = ctypes.sizeof(_WIN32_SHELLEXECUTEINFOW)
    sei.fMask = 0x00000040
    sei.lpVerb = "runas"
    sei.lpFile = exe_path
    sei.lpParameters = args_str or None
    sei.lpDirectory = working_dir if (working_dir and os.path.isdir(working_dir)) else os.path.dirname(exe_path)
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


def create_win32_stop_event():
    """Create a manual-reset Win32 Event handle for zero-polling wait wakeups (None on non-Windows)."""
    if sys.platform != "win32":
        return None
    try:
        k32 = _get_win32_api("kernel32_job")
        h = k32.CreateEventW(None, 1, 0, None)
        return int(h) if h else None
    except Exception:
        return None


def signal_win32_event(handle) -> bool:
    if sys.platform != "win32" or not handle:
        return False
    try:
        k32 = _get_win32_api("kernel32_job")
        return bool(k32.SetEvent(ctypes.c_void_p(int(handle))))
    except Exception:
        return False


def reset_win32_event(handle) -> bool:
    if sys.platform != "win32" or not handle:
        return False
    try:
        k32 = _get_win32_api("kernel32_job")
        return bool(k32.ResetEvent(ctypes.c_void_p(int(handle))))
    except Exception:
        return False


def close_win32_handle(handle) -> None:
    if sys.platform != "win32" or not handle:
        return
    try:
        k32 = _get_win32_api("kernel32_proc")
        k32.CloseHandle(ctypes.c_void_p(int(handle)))
    except Exception:
        pass


def open_win32_process_sync_handle(pid: int):
    """Open a Windows process handle with SYNCHRONIZE right for event-driven WaitForMultipleObjects."""
    if sys.platform != "win32" or not pid or int(pid) <= 0:
        return None
    SYNCHRONIZE = 0x00100000
    try:
        k32 = _get_win32_api("kernel32_proc")
        h = k32.OpenProcess(SYNCHRONIZE, 0, int(pid))
        return int(h) if h else None
    except Exception:
        return None


def wait_for_handles_or_event(handles: list, timeout_ms: int = 0xFFFFFFFF) -> int:
    """Wait on up to 64 Win32 handles using WaitForMultipleObjects.
    Returns 0-based index of the signaled handle, -1 on timeout, or -2 on error/non-Windows.
    """
    if sys.platform != "win32" or not handles:
        return -2
    valid = [int(h) for h in handles[:64] if h]
    if not valid:
        return -2
    try:
        k32 = _get_win32_api("kernel32_job")
        arr = (ctypes.c_void_p * len(valid))(*[ctypes.c_void_p(h) for h in valid])
        rc = int(k32.WaitForMultipleObjects(len(valid), arr, 0, ctypes.c_uint32(timeout_ms)))
        if 0 <= rc < len(valid):
            return rc
        if rc == 0x00000102:
            return -1
        return -2
    except Exception:
        return -2


def wait_for_pid_exit_or_event(pid: int, stop_event=None, stop_check=None, poll_fallback_sec: float = 0.35) -> str:
    """Block until Windows process `pid` exits or `stop_event` signals with 0% polling CPU.
    Returns 'exited', 'stopped', or 'fallback' if SYNCHRONIZE handle could not be opened.
    """
    if sys.platform != "win32" or not pid or int(pid) <= 0:
        return "fallback"
    hproc = open_win32_process_sync_handle(pid)
    if not hproc:
        return "fallback"
    try:
        wait_list = [hproc]
        if stop_event:
            wait_list.append(int(stop_event))
        while True:
            if callable(stop_check) and stop_check():
                return "stopped"
            t_ms = 0xFFFFFFFF if stop_event else max(100, int(poll_fallback_sec * 1000))
            idx = wait_for_handles_or_event(wait_list, timeout_ms=t_ms)
            if idx == 0:
                return "exited"
            if idx == 1:
                return "stopped"
            if idx == -2:
                return "fallback"
    finally:
        close_win32_handle(hproc)


class Win32JobTracker:
    """Win32 Job Object + I/O Completion Port tracker for kernel-driven child-process discovery & clean tree kill."""
    JOB_OBJECT_MSG_ACTIVE_PROCESS_ZERO = 4
    JOB_OBJECT_MSG_NEW_PROCESS = 6
    JOB_OBJECT_MSG_EXIT_PROCESS = 7
    JOB_OBJECT_MSG_ABNORMAL_EXIT_PROCESS = 8

    def __init__(self):
        self._job = None
        self._iocp = None
        self._closed = False
        if sys.platform != "win32":
            return
        try:
            k32 = _get_win32_api("kernel32_job")
            job = k32.CreateJobObjectW(None, None)
            if not job:
                return
            iocp = k32.CreateIoCompletionPort(ctypes.c_void_p(-1), None, 0, 1)
            if not iocp:
                k32.CloseHandle(ctypes.c_void_p(int(job)))
                return
            ext = _WIN32_JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
            ext.BasicLimitInformation.LimitFlags = 0x00000800
            k32.SetInformationJobObject(ctypes.c_void_p(int(job)), 9, ctypes.byref(ext), ctypes.sizeof(ext))
            assoc = _WIN32_JOBOBJECT_ASSOCIATE_COMPLETION_PORT(ctypes.c_void_p(int(job)), ctypes.c_void_p(int(iocp)))
            if not k32.SetInformationJobObject(ctypes.c_void_p(int(job)), 7, ctypes.byref(assoc), ctypes.sizeof(assoc)):
                k32.CloseHandle(ctypes.c_void_p(int(iocp)))
                k32.CloseHandle(ctypes.c_void_p(int(job)))
                return
            self._job = int(job)
            self._iocp = int(iocp)
        except Exception:
            self.close()

    @property
    def active(self) -> bool:
        return bool(self._job and self._iocp and not self._closed)

    def assign_process(self, pid: int = 0, process_handle=None) -> bool:
        if not self.active:
            return False
        k32 = _get_win32_api("kernel32_job")
        owned = None
        hproc = process_handle
        try:
            if not hproc and pid and int(pid) > 0:
                owned = k32.OpenProcess(0x0101, 0, int(pid))
                hproc = owned
            if not hproc:
                return False
            return bool(k32.AssignProcessToJobObject(ctypes.c_void_p(self._job), ctypes.c_void_p(int(hproc))))
        except Exception:
            return False
        finally:
            if owned:
                k32.CloseHandle(ctypes.c_void_p(int(owned)))

    def poll_event(self, timeout_ms: int = 250):
        """Return (msg_id, pid) from IOCP or None on timeout/inactive."""
        if not self.active:
            return None
        try:
            k32 = _get_win32_api("kernel32_job")
            msg_id = ctypes.c_uint32(0)
            comp_key = ctypes.c_size_t(0)
            overlapped = ctypes.c_void_p(0)
            ok = k32.GetQueuedCompletionStatus(
                ctypes.c_void_p(self._iocp),
                ctypes.byref(msg_id),
                ctypes.byref(comp_key),
                ctypes.byref(overlapped),
                ctypes.c_uint32(max(0, int(timeout_ms))),
            )
            if not ok:
                return None
            return int(msg_id.value), int(overlapped.value or 0)
        except Exception:
            return None

    def wake(self):
        if not self.active:
            return
        try:
            k32 = _get_win32_api("kernel32_job")
            k32.PostQueuedCompletionStatus(ctypes.c_void_p(self._iocp), 0, 0, None)
        except Exception:
            pass

    def terminate_tree(self) -> bool:
        if not self._job or self._closed:
            return False
        try:
            k32 = _get_win32_api("kernel32_job")
            return bool(k32.TerminateJobObject(ctypes.c_void_p(self._job), 1))
        except Exception:
            return False

    def close(self):
        if self._closed:
            return
        self._closed = True
        if self._iocp:
            close_win32_handle(self._iocp)
            self._iocp = None
        if self._job:
            close_win32_handle(self._job)
            self._job = None


def parse_windows_lnk_binary(raw: bytes) -> dict:
    """Pure-Python binary MS-SHLLINK (.lnk) parser (zero PowerShell spawn).
    Extracts {'target', 'args', 'cwd', 'icon'} directly from the .lnk file bytes.
    """
    out = {"target": "", "args": "", "cwd": "", "icon": ""}
    if not raw or len(raw) < 0x4C:
        return out
    hdr_sz = struct.unpack_from("<I", raw, 0)[0]
    clsid = raw[4:20]
    if hdr_sz != 0x4C or clsid != b"\x01\x14\x02\x00\x00\x00\x00\x00\xc0\x00\x00\x00\x00\x00\x00\x46":
        return out
    flags = struct.unpack_from("<I", raw, 0x14)[0]
    has_idlist = bool(flags & 0x0001)
    has_linkinfo = bool(flags & 0x0002)
    has_name = bool(flags & 0x0004)
    has_relpath = bool(flags & 0x0008)
    has_workdir = bool(flags & 0x0010)
    has_args = bool(flags & 0x0020)
    has_icon = bool(flags & 0x0040)
    is_unicode = bool(flags & 0x0080)

    pos = 0x4C
    n = len(raw)
    if has_idlist:
        if pos + 2 > n:
            return out
        id_sz = struct.unpack_from("<H", raw, pos)[0]
        pos += 2 + id_sz
        if pos > n:
            return out

    if has_linkinfo:
        if pos + 4 > n:
            return out
        li_start = pos
        li_sz = struct.unpack_from("<I", raw, li_start)[0]
        if li_sz >= 0x1C and li_start + li_sz <= n:
            li_hdr_sz = struct.unpack_from("<I", raw, li_start + 4)[0]
            li_flags = struct.unpack_from("<I", raw, li_start + 8)[0]
            base_off = struct.unpack_from("<I", raw, li_start + 16)[0]
            suffix_off = struct.unpack_from("<I", raw, li_start + 24)[0]

            def _read_cstr(start_idx: int, encoding: str) -> str:
                if start_idx <= li_start or start_idx >= li_start + li_sz:
                    return ""
                if encoding == "utf-16-le":
                    end = start_idx
                    while end + 1 < li_start + li_sz:
                        if raw[end] == 0 and raw[end + 1] == 0:
                            break
                        end += 2
                    return raw[start_idx:end].decode("utf-16-le", errors="ignore")
                end = raw.find(b"\x00", start_idx, li_start + li_sz)
                if end < 0:
                    end = li_start + li_sz
                return raw[start_idx:end].decode("mbcs" if sys.platform == "win32" else "latin-1", errors="ignore")

            if li_flags & 0x01:
                base_str = ""
                suffix_str = ""
                if li_hdr_sz >= 0x24 and li_start + 0x24 <= n:
                    ubase_off = struct.unpack_from("<I", raw, li_start + 28)[0]
                    usuffix_off = struct.unpack_from("<I", raw, li_start + 32)[0]
                    if ubase_off:
                        base_str = _read_cstr(li_start + ubase_off, "utf-16-le")
                    if usuffix_off:
                        suffix_str = _read_cstr(li_start + usuffix_off, "utf-16-le")
                if not base_str and base_off:
                    base_str = _read_cstr(li_start + base_off, "ansi")
                if not suffix_str and suffix_off:
                    suffix_str = _read_cstr(li_start + suffix_off, "ansi")
                if base_str:
                    if suffix_str:
                        sep = "" if (base_str.endswith(("\\", "/")) or suffix_str.startswith(("\\", "/"))) else "\\"
                        out["target"] = (base_str + sep + suffix_str).strip()
                    else:
                        out["target"] = base_str.strip()
        pos = li_start + li_sz
        if pos > n:
            return out

    def _read_counted_str() -> str:
        nonlocal pos
        if pos + 2 > n:
            return ""
        cnt = struct.unpack_from("<H", raw, pos)[0]
        pos += 2
        byte_len = cnt * (2 if is_unicode else 1)
        if pos + byte_len > n:
            pos = n
            return ""
        chunk = raw[pos : pos + byte_len]
        pos += byte_len
        return chunk.decode("utf-16-le" if is_unicode else "latin-1", errors="ignore").strip()

    if has_name:
        _read_counted_str()
    rel_path = _read_counted_str() if has_relpath else ""
    if has_workdir:
        out["cwd"] = _read_counted_str()
    if has_args:
        out["args"] = _read_counted_str()
    if has_icon:
        out["icon"] = _read_counted_str()

    if not out["target"]:
        epos = pos
        while epos + 8 <= n:
            blk_sz = struct.unpack_from("<I", raw, epos)[0]
            if blk_sz < 4 or epos + blk_sz > n:
                break
            blk_sig = struct.unpack_from("<I", raw, epos + 4)[0]
            if blk_sig == 0xA0000001 and blk_sz >= 0x314:
                u_raw = raw[epos + 8 + 260 : epos + 8 + 260 + 520]
                u_str = u_raw.decode("utf-16-le", errors="ignore").split("\x00", 1)[0].strip()
                if u_str:
                    out["target"] = os.path.expandvars(u_str)
                    break
                a_str = raw[epos + 8 : epos + 8 + 260].split(b"\x00", 1)[0].decode("latin-1", errors="ignore").strip()
                if a_str:
                    out["target"] = os.path.expandvars(a_str)
                    break
            epos += blk_sz

    if not out["target"] and rel_path and out["cwd"]:
        cand = os.path.normpath(os.path.join(out["cwd"], rel_path))
        if cand.lower().endswith(".exe"):
            out["target"] = cand

    return out


def _detect_windows_gpus_registry() -> list:
    r"""Read GPU names and driver versions directly from Windows Display Class Registry (0 PowerShell spawn)."""
    if winreg is None:
        return []
    base_key = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002b2e158d}"
    gpus = []
    seen = set()
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base_key, 0, winreg.KEY_READ) as root_k:
            idx = 0
            while True:
                try:
                    sub = winreg.EnumKey(root_k, idx)
                    idx += 1
                except OSError:
                    break
                if not sub.isdigit():
                    continue
                try:
                    with winreg.OpenKey(root_k, sub, 0, winreg.KEY_READ) as gk:
                        desc, _ = winreg.QueryValueEx(gk, "DriverDesc")
                        desc_s = str(desc or "").strip()
                        if not desc_s:
                            continue
                        try:
                            ver, _ = winreg.QueryValueEx(gk, "DriverVersion")
                            ver_s = str(ver or "N/A").strip() or "N/A"
                        except OSError:
                            ver_s = "N/A"
                        label = f"{desc_s} (Driver {ver_s})"
                        if label.lower() not in seen:
                            seen.add(label.lower())
                            gpus.append(label)
                except OSError:
                    continue
    except OSError:
        return []
    real = [g for g in gpus if "microsoft basic display" not in g.lower()]
    return real or gpus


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


def find_running_process_from_names(exe_names, running_names=None) -> str:
    """Return the first executable name from `exe_names` currently running using a single Win32 snapshot."""
    ordered = []
    seen = set()
    for raw in (exe_names or ()):
        clean = os.path.basename(str(raw or "").strip().strip('"'))
        low = clean.lower()
        if clean and low not in seen:
            seen.add(low)
            ordered.append((clean, low))
    if not ordered:
        return ""
    if running_names is None:
        if sys.platform != "win32":
            return ""
        snap_names = _win32_iter_process_names()
        if snap_names is None:
            for orig_name, _low in ordered:
                if is_process_running_by_name(orig_name):
                    return orig_name
            return ""
    else:
        snap_names = running_names
    running_low = {os.path.basename(str(n)).lower() for n in snap_names if n}
    for orig_name, low in ordered:
        if low in running_low:
            return orig_name
    return ""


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
            encoding="utf-8",
            errors="ignore",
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
    reg_gpus = _detect_windows_gpus_registry()
    if reg_gpus:
        return reg_gpus
    try:
        out = subprocess.check_output(
            [
                "powershell", "-NoProfile", "-Command",
                "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; Get-CimInstance Win32_VideoController | Select-Object Name,DriverVersion | ConvertTo-Json"
            ],
            encoding="utf-8",
            errors="ignore",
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
            encoding="utf-8",
            errors="ignore",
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
            encoding="utf-8",
            errors="ignore",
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
            encoding="utf-8",
            errors="ignore",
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
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, GAME_MODE_REG_PATH, 0, winreg.KEY_READ) as key:
            val, _ = winreg.QueryValueEx(key, "AutoGameModeEnabled")
        return bool(int(val))
    except Exception:
        return None


def set_windows_game_mode(enable: bool) -> bool:
    if winreg is None:
        return False
    try:
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, GAME_MODE_REG_PATH, 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, "AutoGameModeEnabled", 0, winreg.REG_DWORD, 1 if enable else 0)
        return True
    except Exception:
        return False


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

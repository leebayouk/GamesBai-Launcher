"""Atomic JSON storage, debounced background persistence, and library/save-folder backup & restore."""
import datetime
import json
import os
import re
import shutil
import tempfile
import threading
import zipfile
from pathlib import Path

from .constants import (
    ANIMATED_COVER_MODES,
    APP_NAME,
    APP_REG_PATH,
    BACKDROP_MODES,
    CPU_PRIORITY_FLAGS,
    DATA_DIR,
    DB_FILE,
    DEFAULT_BOOSTER_APPS,
    DEFAULT_STOREFRONT_CLIENTS,
    LEGACY_APP_REG_PATH,
    LEGACY_DATA_DIR,
    MOTION_PRESETS,
    SAVE_BACKUPS_DIR,
    TILE_ASPECT_MODES,
    winreg,
)
from .win32_api import norm_path_key


def _steam_header_url(appid) -> str:
    sid = str(appid).strip() if appid is not None else ""
    if not sid:
        return ""
    return f"https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/{sid}/header.jpg"


def default_data() -> dict:
    return {
        "games": [],
        "play_history": {},
        "session_log": [],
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
            "adaptive_glow": True,
            "motion_preset": "balanced",
            "show_startup_splash": True,
            "controller_nav": False,     # Opt-in XInput polling (0 background wakeups when off)
            "tile_scale": 80,            # 80..125 live tile density percentage (80 = crisp 4-col default)
            "tile_aspect": "portrait",   # "portrait" (2:3 box art), "landscape", "square"
            "animated_covers_mode": "always",  # "always" (visible tiles), "hover", "off"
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
            "gaming_eco_mode": True,         # Auto-throttle launcher (EcoQoS + Below Normal) & keep display awake while playing
            "pre_launch_ram_cleaner": False, # Opt-in Windows Standby RAM flush before launching a game
            "discord_rpc_enabled": False,    # Opt-in local Discord Rich Presence IPC broadcast
            "discord_client_id": "",         # Discord Application ID (17-20 digits) for Rich Presence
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
            "view_mode": "grid",
            "auto_scan_desktop": True,
            "auto_sync_stores": True,
            "store_sync_fingerprint": "",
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


def normalize_data_schema(raw: dict) -> dict:
    data = default_data()
    if isinstance(raw, dict):
        data["games"] = list(raw.get("games", []))
        if isinstance(raw.get("play_history"), dict):
            data["play_history"] = dict(raw["play_history"])
        if isinstance(raw.get("session_log"), list):
            data["session_log"] = [x for x in raw["session_log"] if isinstance(x, dict)][-500:]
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
    if data["settings"].get("tile_aspect", "portrait") not in TILE_ASPECT_MODES:
        data["settings"]["tile_aspect"] = "portrait"
    if data["settings"].get("animated_covers_mode", "always") not in ANIMATED_COVER_MODES:
        data["settings"]["animated_covers_mode"] = "always"
    if data["settings"].get("motion_preset", "balanced") not in MOTION_PRESETS:
        data["settings"]["motion_preset"] = "balanced"
    if data["settings"].get("view_mode", "grid") not in ("grid", "list"):
        data["settings"]["view_mode"] = "grid"
    if not isinstance(data["settings"].get("storefront_clients"), list):
        data["settings"]["storefront_clients"] = list(DEFAULT_STOREFRONT_CLIENTS)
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
        g.setdefault("working_dir", "")
        g.setdefault("env_vars", "")
        g.setdefault("launch_uri", "")
        g.setdefault("riot_product", "")
        g.setdefault("gacha_profile", "")
        g.setdefault("watch_exe", "")
        g.setdefault("close_wrapper_on_exit", False)
        g.setdefault("save_dir", "")
        g.setdefault("auto_backup_saves", False)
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
        g["_search_key"] = (g.get("name") or "").lower()
        if g.get("source") == "steam":
            g["run_as_admin"] = False
        if not g.get("artwork_url") and g.get("steam_appid"):
            g["artwork_url"] = _steam_header_url(g["steam_appid"])
    return data


_DATA_LOCK = threading.RLock()


def get_storage_file_path(reg_path: str = APP_REG_PATH, fallback_file: Path = None) -> Path:
    """Resolve the atomic local JSON storage path (isolates custom test reg_path keys cleanly)."""
    if fallback_file is not None:
        return Path(fallback_file)
    if not reg_path or reg_path == APP_REG_PATH:
        return DB_FILE
    safe_key = re.sub(r"[^a-zA-Z0-9._-]+", "_", str(reg_path)).strip("_") or "custom"
    return Path(tempfile.gettempdir()) / f"{APP_NAME}_Store" / f"{safe_key}.json"


def get_telemetry_file_path(reg_path: str = APP_REG_PATH, fallback_file: Path = None) -> Path:
    """Resolve the split telemetry JSON path (play_history & session_log) alongside library.json."""
    lib_p = get_storage_file_path(reg_path=reg_path, fallback_file=fallback_file)
    if lib_p.name.lower() == "library.json":
        return lib_p.parent / "telemetry.json"
    return lib_p.with_name(f"{lib_p.stem}_telemetry.json")


def _atomic_write_json_file(target: Path, payload_str: str) -> bool:
    """Write JSON atomically via fsynced temp file + rolling .bak backup."""
    tmp = None
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(f".tmp.{os.getpid()}.{threading.get_ident()}")
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.write(payload_str)
            fh.flush()
            try:
                os.fsync(fh.fileno())
            except OSError:
                pass
        if target.is_file():
            try:
                shutil.copy2(target, target.with_suffix(".bak"))
            except OSError:
                pass
        last_err = None
        for attempt in range(3):
            try:
                os.replace(tmp, target)
                last_err = None
                break
            except OSError as exc:
                last_err = exc
                if attempt < 2:
                    time.sleep(0.025 * (attempt + 1))
        if last_err is not None:
            raise last_err
        return True
    except Exception:
        if tmp is not None:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
        return False


def _clean_game_for_disk(game: dict) -> dict:
    return {k: v for k, v in game.items() if not k.startswith("_")}


def _read_json_with_backup(target: Path):
    """Read JSON from `target`, falling back to `target.with_suffix('.bak')` if the primary file is corrupt."""
    for candidate in (target, target.with_suffix(".bak")):
        if candidate and candidate.is_file():
            try:
                parsed = json.loads(candidate.read_text(encoding="utf-8"))
                if isinstance(parsed, dict):
                    return parsed, (candidate != target)
            except Exception:
                continue
    return None, False


def _read_registry_json(reg_path: str):
    if winreg is None or not reg_path:
        return None
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, reg_path, 0, winreg.KEY_READ) as key:
            raw, _ = winreg.QueryValueEx(key, "AppDataJson")
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else None
    except Exception:
        return None


def load_data(reg_path: str = APP_REG_PATH, fallback_file: Path = None) -> dict:
    with _DATA_LOCK:
        return _load_data_unlocked(reg_path=reg_path, fallback_file=fallback_file)


def _load_data_unlocked(reg_path: str = APP_REG_PATH, fallback_file: Path = None) -> dict:
    target = get_storage_file_path(reg_path=reg_path, fallback_file=fallback_file)
    loaded, recovered_from_bak = _read_json_with_backup(target)
    migrated = recovered_from_bak

    # One-time seamless migration from Windows Registry (GamesBaiLauncher -> legacy MyGameLauncher) or legacy JSON
    if loaded is None and fallback_file is None:
        reg_candidates = [reg_path]
        if reg_path == APP_REG_PATH and LEGACY_APP_REG_PATH not in reg_candidates:
            reg_candidates.append(LEGACY_APP_REG_PATH)
        for rp in reg_candidates:
            loaded = _read_registry_json(rp)
            if loaded is not None:
                migrated = True
                break

    if loaded is None and fallback_file is None and reg_path == APP_REG_PATH:
        legacy_json = LEGACY_DATA_DIR / "library.json"
        if legacy_json.is_file():
            try:
                parsed = json.loads(legacy_json.read_text(encoding="utf-8"))
                if isinstance(parsed, dict):
                    loaded = parsed
                    migrated = True
            except Exception:
                loaded = None

    telem_target = get_telemetry_file_path(reg_path=reg_path, fallback_file=fallback_file)
    telem_loaded, telem_recovered = _read_json_with_backup(telem_target)
    if telem_loaded is not None:
        if loaded is None:
            loaded = {}
        if isinstance(telem_loaded.get("play_history"), dict):
            loaded["play_history"] = telem_loaded["play_history"]
        if isinstance(telem_loaded.get("session_log"), list):
            loaded["session_log"] = telem_loaded["session_log"]
        if telem_recovered:
            migrated = True

    normalized = normalize_data_schema(loaded or {})
    if migrated:
        _save_data_unlocked(normalized, reg_path=reg_path, fallback_file=fallback_file, save_telemetry=True)
    return normalized


def save_data(data: dict, reg_path: str = APP_REG_PATH, fallback_file: Path = None, save_telemetry: bool = True) -> bool:
    with _DATA_LOCK:
        return _save_data_unlocked(data, reg_path=reg_path, fallback_file=fallback_file, save_telemetry=save_telemetry)


def _save_data_unlocked(data: dict, reg_path: str = APP_REG_PATH, fallback_file: Path = None, save_telemetry: bool = True) -> bool:
    """Atomically write lean library.json (games + settings) and split telemetry.json (play_history + session_log)."""
    target = get_storage_file_path(reg_path=reg_path, fallback_file=fallback_file)
    telem_target = get_telemetry_file_path(reg_path=reg_path, fallback_file=fallback_file)
    lib_obj = {
        "games": [_clean_game_for_disk(g) for g in data.get("games", ()) if isinstance(g, dict)],
        "settings": data.get("settings", {}),
    }
    lib_ok = _atomic_write_json_file(target, json.dumps(lib_obj, ensure_ascii=False, indent=2))
    if not lib_ok:
        return False
    need_telem = bool(save_telemetry) or (
        not telem_target.is_file() and (bool(data.get("play_history")) or bool(data.get("session_log")))
    )
    if need_telem:
        telem_obj = {
            "play_history": data.get("play_history", {}),
            "session_log": data.get("session_log", []),
        }
        _atomic_write_json_file(telem_target, json.dumps(telem_obj, ensure_ascii=False, indent=2))
    return True


def _write_prebuilt_json(lib_json: str, telem_json, reg_path: str = APP_REG_PATH, fallback_file: Path = None) -> bool:
    """Write pre-serialized library/telemetry JSON strings directly under _DATA_LOCK with zero re-parsing."""
    with _DATA_LOCK:
        target = get_storage_file_path(reg_path=reg_path, fallback_file=fallback_file)
        if not _atomic_write_json_file(target, lib_json):
            return False
        if telem_json is not None:
            telem_target = get_telemetry_file_path(reg_path=reg_path, fallback_file=fallback_file)
            _atomic_write_json_file(telem_target, telem_json)
        return True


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



class AsyncDataSaver:
    """Debounced background writer for save_data() with thread-safe deep snapshots and synchronous exit flush."""

    def __init__(self, delay_sec: float = 0.18, save_fn=None):
        self.delay_sec = max(0.01, float(delay_sec))
        self._save_fn = save_fn if callable(save_fn) else save_data
        self._lock = threading.Lock()
        self._timer = None
        self._pending = None  # (payload_json_str, reg_path, fallback_file)
        self._writing = False
        self._idle_evt = threading.Event()
        self._idle_evt.set()

    def is_pending(self) -> bool:
        with self._lock:
            return (self._pending is not None) or self._writing

    def _write_item(self, item: tuple) -> bool:
        mode = item[0]
        if mode == "raw":
            _, lib_json, telem_json, reg_path, fallback_file, _want_telem = item
            return _write_prebuilt_json(lib_json, telem_json, reg_path=reg_path, fallback_file=fallback_file)
        _, snap_json, reg_path, fallback_file, _want_telem = item
        return bool(self._save_fn(json.loads(snap_json), reg_path=reg_path, fallback_file=fallback_file))

    def schedule(self, data: dict, reg_path: str = APP_REG_PATH, fallback_file: Path = None, dirty_telemetry: bool = False):
        """Snapshot library immediately with single-pass JSON serialization and coalesce writes on background thread."""
        with self._lock:
            prev_dirty_telem = bool(self._pending[-1]) if self._pending is not None else False
            want_telem = bool(dirty_telemetry) or prev_dirty_telem
            lib_obj = {
                "games": [_clean_game_for_disk(g) for g in data.get("games", ()) if isinstance(g, dict)],
                "settings": data.get("settings", {}),
            }
            if self._save_fn is save_data:
                if not want_telem and (bool(data.get("play_history")) or bool(data.get("session_log"))):
                    telem_target = get_telemetry_file_path(reg_path=reg_path, fallback_file=fallback_file)
                    if not telem_target.is_file():
                        want_telem = True
                lib_json = json.dumps(lib_obj, ensure_ascii=False, indent=2)
                telem_json = None
                if want_telem:
                    telem_obj = {
                        "play_history": data.get("play_history", {}),
                        "session_log": data.get("session_log", []),
                    }
                    telem_json = json.dumps(telem_obj, ensure_ascii=False, indent=2)
                self._pending = ("raw", lib_json, telem_json, reg_path, fallback_file, want_telem)
            else:
                snap_obj = dict(lib_obj)
                if want_telem:
                    snap_obj["play_history"] = data.get("play_history", {})
                    snap_obj["session_log"] = data.get("session_log", [])
                self._pending = ("fn", json.dumps(snap_obj, ensure_ascii=False), reg_path, fallback_file, want_telem)
            self._idle_evt.clear()
            if self._timer is not None:
                self._timer.cancel()
            t = threading.Timer(self.delay_sec, self._run_scheduled)
            t.daemon = True
            self._timer = t
            t.start()

    def _run_scheduled(self):
        while True:
            with self._lock:
                self._timer = None
                item = self._pending
                if item is None:
                    self._writing = False
                    self._idle_evt.set()
                    return
                self._pending = None
                self._writing = True
            try:
                self._write_item(item)
            except Exception:
                pass
            with self._lock:
                if self._pending is None:
                    self._writing = False
                    self._idle_evt.set()
                    return

    def flush(self, timeout: float = 5.0) -> bool:
        """Synchronously write any queued snapshot and wait until all background writes finish."""
        item = None
        with self._lock:
            if self._timer is not None:
                self._timer.cancel()
                self._timer = None
            item = self._pending
            self._pending = None
            if item is not None:
                self._writing = True
                self._idle_evt.clear()
        if item is not None:
            ok = False
            try:
                ok = bool(self._write_item(item))
            finally:
                with self._lock:
                    self._writing = False
                    if self._pending is None:
                        self._idle_evt.set()
            return ok
        return self._idle_evt.wait(timeout=max(0.1, float(timeout)))


_PORTABLE_TOKEN = "__GAMESBAI_DATA__/"


def _to_portable_asset_path(raw_path: str, data_dir: Path) -> str:
    s = (raw_path or "").strip()
    if not s:
        return ""
    try:
        rel = Path(s).resolve().relative_to(Path(data_dir).resolve())
        return _PORTABLE_TOKEN + rel.as_posix()
    except Exception:
        return s


def _from_portable_asset_path(raw_path: str, data_dir: Path) -> str:
    s = (raw_path or "").strip()
    if s.startswith(_PORTABLE_TOKEN):
        rel = s[len(_PORTABLE_TOKEN):].lstrip("/\\")
        return os.path.normpath(str(Path(data_dir) / Path(rel)))
    return s


def export_library_backup_zip(data: dict, dest_zip: Path, data_dir: Path = DATA_DIR) -> dict:
    """Export library.json, custom covers, heroes, icons, and custom .wav sounds into a portable .zip archive."""
    dest = Path(dest_zip)
    ddir = Path(data_dir)
    dest.parent.mkdir(parents=True, exist_ok=True)
    snap = json.loads(json.dumps(data))
    snap["games"] = [_clean_game_for_disk(g) for g in snap.get("games", []) if isinstance(g, dict)]
    for g in snap.get("games", []):
        for key in ("cover_path", "hero_path", "icon_path"):
            if g.get(key):
                g[key] = _to_portable_asset_path(g[key], ddir)

    tmp = dest.with_suffix(f".tmp.{os.getpid()}.{threading.get_ident()}")
    file_count = 0
    try:
        with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            zf.writestr("library.json", json.dumps(snap, ensure_ascii=False, indent=2))
            file_count += 1
            for sub_name in ("covers", "heroes", "icons", "sounds"):
                sub_dir = ddir / sub_name
                if not sub_dir.is_dir():
                    continue
                for root, _dirs, files in os.walk(sub_dir):
                    for fn in files:
                        if sub_name == "sounds" and (fn.startswith("sfx_") or fn.startswith(".cache_")):
                            continue
                        fp = Path(root) / fn
                        try:
                            if fp.is_symlink() or not fp.is_file():
                                continue
                            arc = fp.relative_to(ddir).as_posix()
                            zf.write(fp, arcname=arc)
                            file_count += 1
                        except OSError:
                            continue
        os.replace(tmp, dest)
        return {"zip_path": str(dest), "files": file_count, "bytes": int(dest.stat().st_size)}
    except Exception:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def restore_library_backup_zip(
    src_zip: Path,
    reg_path: str = APP_REG_PATH,
    data_dir: Path = DATA_DIR,
    fallback_file: Path = None,
) -> dict:
    """Restore library.json and custom assets from a GamesBai backup .zip (with zip-slip path-traversal protection)."""
    zpath = Path(src_zip)
    ddir = Path(data_dir).resolve()
    if not zpath.is_file():
        raise FileNotFoundError("Backup archive does not exist.")

    allowed_prefixes = ("covers/", "heroes/", "icons/", "sounds/")
    restored_assets = 0
    raw_lib = None

    with zipfile.ZipFile(zpath, "r") as zf:
        for info in zf.infolist():
            name = info.filename.replace("\\", "/")
            if name.startswith("/") or ".." in Path(name).parts or re.match(r"^[a-zA-Z]:", name):
                raise ValueError(f"Unsafe path in backup archive: {name}")
            if info.is_dir():
                continue
            if name == "library.json":
                raw_lib = json.loads(zf.read(info).decode("utf-8"))
                continue
            if any(name.startswith(pref) for pref in allowed_prefixes):
                target = (ddir / Path(name)).resolve()
                if ddir not in target.parents:
                    raise ValueError(f"Unsafe target outside data directory: {name}")
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(zf.read(info))
                restored_assets += 1

    if not isinstance(raw_lib, dict) or "games" not in raw_lib:
        raise ValueError("Backup archive does not contain a valid library.json.")

    for g in raw_lib.get("games", []):
        for key in ("cover_path", "hero_path", "icon_path"):
            if g.get(key):
                g[key] = _from_portable_asset_path(g[key], ddir)

    normalized = normalize_data_schema(raw_lib)
    save_data(normalized, reg_path=reg_path, fallback_file=fallback_file)
    return {
        "data": normalized,
        "games_count": len(normalized.get("games", [])),
        "restored_assets": restored_assets,
    }


def _safe_game_slug(name: str, gid: str = "") -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", (name or "game").strip()).strip("_").lower()[:40]
    short_id = re.sub(r"[^a-zA-Z0-9]", "", (gid or ""))[:6].lower()
    if slug and short_id:
        return f"{slug}_{short_id}"
    return slug or short_id or "game"


def backup_game_save_folder(
    game: dict,
    backups_root: Path = SAVE_BACKUPS_DIR,
    keep_latest: int = 5,
    max_bytes: int = 250 * 1024 * 1024,
) -> dict:
    """Create a timestamped .zip backup of a game's configured save folder with rolling retention."""
    save_dir = os.path.expandvars((game.get("save_dir") or "").strip()) if isinstance(game, dict) else ""
    if not save_dir or not os.path.isdir(save_dir):
        return {"ok": False, "error": "Save folder does not exist.", "zip_path": "", "files": 0, "bytes": 0, "pruned": 0}
    if not _is_safe_game_install_dir(save_dir):
        return {"ok": False, "error": "Selected save folder is too broad (drive/user root).", "zip_path": "", "files": 0, "bytes": 0, "pruned": 0}

    sroot = Path(save_dir)
    slug = _safe_game_slug(game.get("name", "game"), game.get("id", ""))
    out_dir = Path(backups_root) / slug
    out_dir.mkdir(parents=True, exist_ok=True)
    ts_str = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:19]
    dest = out_dir / f"{slug}_{ts_str}.zip"
    tmp = dest.with_suffix(f".tmp.{os.getpid()}.{threading.get_ident()}")

    files_added = 0
    total_raw = 0
    try:
        with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            for root, _dirs, files in os.walk(sroot):
                for fn in files:
                    fp = Path(root) / fn
                    try:
                        if fp.is_symlink() or not fp.is_file():
                            continue
                        sz = fp.stat().st_size
                        if total_raw + sz > max_bytes:
                            raise ValueError("Save folder exceeds 250 MB backup limit.")
                        arc = fp.relative_to(sroot).as_posix()
                        zf.write(fp, arcname=arc)
                        total_raw += sz
                        files_added += 1
                    except OSError:
                        continue
        if files_added == 0:
            tmp.unlink(missing_ok=True)
            return {"ok": False, "error": "Save folder is empty.", "zip_path": "", "files": 0, "bytes": 0, "pruned": 0}
        os.replace(tmp, dest)
    except Exception as exc:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        return {"ok": False, "error": str(exc), "zip_path": "", "files": 0, "bytes": 0, "pruned": 0}

    pruned = 0
    keep_n = max(1, int(keep_latest))
    existing = sorted(out_dir.glob("*.zip"), key=lambda p: p.name, reverse=True)
    for old_zip in existing[keep_n:]:
        try:
            old_zip.unlink()
            pruned += 1
        except OSError:
            pass

    return {
        "ok": True,
        "error": "",
        "zip_path": str(dest),
        "files": files_added,
        "bytes": int(dest.stat().st_size),
        "pruned": pruned,
    }


def list_game_save_backups(game: dict, backups_root: Path = SAVE_BACKUPS_DIR) -> list:
    """Return existing save-backup .zip paths for `game`, newest first."""
    if not isinstance(game, dict):
        return []
    slug = _safe_game_slug(game.get("name", "game"), game.get("id", ""))
    out_dir = Path(backups_root) / slug
    if not out_dir.is_dir():
        return []
    return [str(p) for p in sorted(out_dir.glob("*.zip"), key=lambda p: p.name, reverse=True)]



def get_game_save_backup_summary(game: dict, backups_root: Path = SAVE_BACKUPS_DIR) -> dict:
    """Return live save-backup metadata: count, total_bytes, latest_ts, and latest_path."""
    paths = list_game_save_backups(game, backups_root=backups_root)
    if not paths:
        return {"count": 0, "total_bytes": 0, "latest_ts": 0, "latest_path": ""}
    total_b = 0
    latest_ts = 0
    latest_path = paths[0]
    for p_str in paths:
        try:
            st = os.stat(p_str)
            total_b += int(st.st_size)
            mt = int(st.st_mtime)
            if mt > latest_ts:
                latest_ts = mt
                latest_path = p_str
        except OSError:
            continue
    return {
        "count": len(paths),
        "total_bytes": total_b,
        "latest_ts": latest_ts,
        "latest_path": latest_path,
    }


def restore_game_save_backup(
    game: dict,
    backup_zip_path,
    backups_root: Path = SAVE_BACKUPS_DIR,
    keep_latest: int = 5,
    create_safety_snapshot: bool = True,
) -> dict:
    """Restore a timestamped save-folder .zip backup safely.
    Validates zip-slip traversal and auto-snapshots the current save folder before extracting.
    """
    save_dir = os.path.expandvars((game.get("save_dir") or "").strip()) if isinstance(game, dict) else ""
    zpath = Path(backup_zip_path) if backup_zip_path else Path("")
    if not save_dir:
        return {"ok": False, "error": "Game has no save folder configured.", "restored_files": 0, "safety_backup": ""}
    if not _is_safe_game_install_dir(save_dir) and not os.path.exists(save_dir):
        par = os.path.dirname(os.path.normpath(save_dir))
        if not par or not os.path.isdir(par):
            return {"ok": False, "error": "Save folder path is invalid.", "restored_files": 0, "safety_backup": ""}
    if os.path.exists(save_dir) and not _is_safe_game_install_dir(save_dir):
        return {"ok": False, "error": "Selected save folder is too broad (drive/user root).", "restored_files": 0, "safety_backup": ""}
    if not zpath.is_file():
        return {"ok": False, "error": "Backup archive does not exist.", "restored_files": 0, "safety_backup": ""}

    # 1) Validate every archive member for zip-slip path traversal BEFORE touching disk
    sroot = Path(save_dir).resolve()
    members = []
    try:
        with zipfile.ZipFile(zpath, "r") as zf:
            for info in zf.infolist():
                name = info.filename.replace("\\", "/")
                if name.startswith("/") or ".." in Path(name).parts or re.match(r"^[a-zA-Z]:", name):
                    raise ValueError(f"Unsafe path in save backup archive: {name}")
                if info.is_dir():
                    continue
                target = (sroot / Path(name)).resolve()
                if target != sroot and sroot not in target.parents:
                    raise ValueError(f"Unsafe target outside save folder: {name}")
                members.append((info, target))
    except Exception as exc:
        return {"ok": False, "error": str(exc), "restored_files": 0, "safety_backup": ""}

    if not members:
        return {"ok": False, "error": "Backup archive contains no files.", "restored_files": 0, "safety_backup": ""}

    # 2) Auto-snapshot current save folder before overwriting
    safety_zip = ""
    if create_safety_snapshot and os.path.isdir(save_dir):
        snap_res = backup_game_save_folder(game, backups_root=backups_root, keep_latest=max(int(keep_latest), 6))
        if snap_res.get("ok"):
            safety_zip = snap_res.get("zip_path", "")

    # 3) Extract validated members cleanly
    sroot.mkdir(parents=True, exist_ok=True)
    restored = 0
    try:
        with zipfile.ZipFile(zpath, "r") as zf:
            for info, target in members:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(zf.read(info))
                restored += 1
    except Exception as exc:
        return {"ok": False, "error": str(exc), "restored_files": restored, "safety_backup": safety_zip}

    return {
        "ok": True,
        "error": "",
        "restored_files": restored,
        "safety_backup": safety_zip,
    }

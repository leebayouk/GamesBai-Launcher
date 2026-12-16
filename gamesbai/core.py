"""Core pure-Python logic: atomic JSON storage, library scanning, Steam/Riot/Desktop engines, updater, and audio."""
import csv
import ctypes
import datetime
import hashlib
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
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from .constants import (
    APP_NAME,
    APP_REG_PATH,
    APP_VERSION,
    BACKDROP_MODES,
    CORE_PROTECTED_PROCESSES,
    COVERS_DIR,
    CPU_PRIORITY_FLAGS,
    DATA_DIR,
    DB_FILE,
    DEFAULT_BOOSTER_APPS,
    DEFAULT_STOREFRONT_CLIENTS,
    FORGOTTEN_SECONDS,
    FRAME_INTERVAL_MS,
    GAME_ENGINE_MARKERS,
    GAME_PATH_HINTS,
    GITHUB_REPO,
    HEROES_DIR,
    ICONS_DIR,
    IGNORE_EXE_KEYWORDS,
    LEGACY_APP_REG_PATH,
    LEGACY_DATA_DIR,
    MAX_IMAGE_DOWNLOAD_MB,
    NON_GAME_DESKTOP_EXES,
    NON_GAME_DESKTOP_NAMES,
    PROTECTED_PROCESSES,
    RIOT_CLIENT_EXE_NAME,
    RIOT_PRODUCT_WATCH_MAP,
    SAVE_BACKUPS_DIR,
    SGDB_API_BASE,
    SOUNDS_DIR,
    STEAM_APPID_KNOWN_EXES,
    STEAM_APPID_WATCH_ALIASES,
    SYSTEM_ICON_DLLS,
    THEMES,
    ANIMATED_COVER_MODES,
    MOTION_PRESETS,
    TILE_ASPECT_BASE_DIMS,
    TILE_ASPECT_MODES,
    VALORANT_LAUNCH_ARGS,
    VALORANT_WATCH_EXE,
    winreg,
    winsound,
)
from .win32_api import (
    _unquote_win_token,
    _win32_iter_process_names,
    build_clean_game_env,
    clean_win32_dll_search_dir,
    get_steam_path,
    get_user_desktop_dirs,
    is_process_running_by_name,
    is_wrapper_helper_exe,
    norm_path_key,
    normalize_watch_exe,
    open_path_in_os,
    resolve_windows_lnk_batch,
)

def ensure_data_dirs():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    COVERS_DIR.mkdir(parents=True, exist_ok=True)
    HEROES_DIR.mkdir(parents=True, exist_ok=True)
    ICONS_DIR.mkdir(parents=True, exist_ok=True)
    SOUNDS_DIR.mkdir(parents=True, exist_ok=True)
    SAVE_BACKUPS_DIR.mkdir(parents=True, exist_ok=True)


def resource_path(relative_name: str) -> Path:
    """Resolve bundled assets (like icon.ico) in both PyInstaller builds and dev runs."""
    candidates = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / relative_name)
    if getattr(sys, "frozen", False):
        candidates.append(Path(sys.executable).resolve().parent / relative_name)
    candidates.append(Path(__file__).resolve().parent.parent / relative_name)
    candidates.append(Path(__file__).resolve().parent / relative_name)
    candidates.append(Path.cwd() / relative_name)
    for p in candidates:
        if p.exists():
            return p
    return candidates[-1]


def synthesize_wav_bytes(kind: str, sample_rate: int = 44100) -> bytes:
    """Generates crisp 44.1 kHz PCM WAV sound bytes in memory for click, nav, swoosh, and intro cues."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)

        if kind == "click":
            dur = 0.048
            n = int(sample_rate * dur)
            rng = random.Random(701)
            prev_n = 0.0
            p1, p2 = 0.0, 0.0
            frames = bytearray()
            for i in range(n):
                t = i / sample_rate
                f1 = 1150.0 + 1100.0 * math.exp(-t * 210.0)
                p1 += 2.0 * math.pi * f1 / sample_rate
                f2 = 2850.0 + 900.0 * math.exp(-t * 260.0)
                p2 += 2.0 * math.pi * f2 / sample_rate
                env1 = min(1.0, t / 0.001) * math.exp(-t * 95.0)
                env2 = min(1.0, t / 0.0007) * math.exp(-t * 170.0)
                tone = math.sin(p1) * 0.56 * env1 + math.sin(p2) * 0.28 * env2

                rn = rng.uniform(-1.0, 1.0)
                hp = rn - 0.90 * prev_n
                prev_n = rn
                tick = hp * 0.34 * math.exp(-t * 580.0)

                tail = min(1.0, max(0.0, (dur - t) / 0.007))
                val = math.tanh((tone + tick) * 1.18) * tail
                frames += struct.pack("<h", max(-32767, min(32767, int(val * 27000))))
            wf.writeframes(bytes(frames))
        elif kind == "nav":
            dur = 0.040
            n = int(sample_rate * dur)
            rng = random.Random(702)
            prev_n = 0.0
            p1 = 0.0
            frames = bytearray()
            for i in range(n):
                t = i / sample_rate
                f = 1100.0 + 750.0 * (1.0 - math.exp(-t * 120.0))
                p1 += 2.0 * math.pi * f / sample_rate
                env = min(1.0, t / 0.0015) * math.exp(-t * 105.0)
                tone = (math.sin(p1) * 0.64 + math.sin(p1 * 2.0) * 0.20) * env

                rn = rng.uniform(-1.0, 1.0)
                hp = rn - 0.91 * prev_n
                prev_n = rn
                tick = hp * 0.18 * math.exp(-t * 600.0)

                tail = min(1.0, max(0.0, (dur - t) / 0.006))
                val = math.tanh((tone + tick) * 1.12) * tail
                frames += struct.pack("<h", max(-32767, min(32767, int(val * 27000))))
            wf.writeframes(bytes(frames))
        elif kind == "intro":
            dur = 0.92
            n = int(sample_rate * dur)
            # Sleek Em9 cyber-console power-on bloom with crisp FM crystal harmonics
            notes = (
                (0.00, 164.81, 0.25, 2.1, False),  # E3 sub foundation
                (0.00, 329.63, 0.19, 2.8, True),   # E4
                (0.05, 493.88, 0.18, 3.0, True),   # B4
                (0.10, 587.33, 0.18, 3.1, True),   # D5
                (0.15, 739.99, 0.17, 3.3, True),   # F#5
                (0.20, 987.77, 0.14, 3.6, True),   # B5 crisp halo
            )
            frames = bytearray()
            for i in range(n):
                t = i / sample_rate
                val = 0.0
                for start_t, freq, amp, decay, fm_bell in notes:
                    if t >= start_t:
                        lt = t - start_t
                        att = min(1.0, lt / (0.010 if fm_bell else 0.04))
                        env = att * math.exp(-lt * decay)
                        if fm_bell:
                            fm_idx = 1.15 * math.exp(-lt * 48.0)
                            mod = fm_idx * math.sin(2.0 * math.pi * (freq * 2.5) * lt)
                            tone = (
                                math.sin(2.0 * math.pi * freq * lt + mod) * 0.70
                                + math.sin(2.0 * math.pi * (freq * 2.0) * lt) * 0.22
                            )
                        else:
                            tone = math.sin(2.0 * math.pi * freq * lt) + 0.22 * math.sin(2.0 * math.pi * (freq * 2.0) * lt)
                        val += tone * amp * env
                tail = min(1.0, max(0.0, (dur - t) / 0.08))
                s = max(-32767, min(32767, int(math.tanh(val * 1.26) * tail * 27000)))
                frames += struct.pack("<h", s)
            wf.writeframes(bytes(frames))
        else:  # swoosh
            dur = 0.28
            n = int(sample_rate * dur)
            rng = random.Random(703)
            bp_l, bp_b = 0.0, 0.0
            sub_p, syn_p = 0.0, 0.0
            frames = bytearray()
            for i in range(n):
                t = i / sample_rate
                p = t / dur
                cutoff = 450.0 + 3600.0 * (math.sin(math.pi * min(1.0, p * 1.12)) ** 1.7)
                fc = min(0.78, 2.0 * math.sin(math.pi * cutoff / sample_rate))
                noise = rng.uniform(-1.0, 1.0)
                bp_l += fc * bp_b
                bp_h = noise - bp_l - 0.34 * bp_b
                bp_b += fc * bp_h
                whoosh = bp_b * 0.68 * (math.sin(math.pi * p) ** 1.25)

                sub_f = 52.0 + 95.0 * math.exp(-t * 34.0)
                sub_p += 2.0 * math.pi * sub_f / sample_rate
                sub = math.sin(sub_p) * 0.36 * min(1.0, t / 0.004) * math.exp(-t * 17.0)

                syn_f = 659.25 + 328.5 * (1.0 - math.exp(-t * 22.0))
                syn_p += 2.0 * math.pi * syn_f / sample_rate
                syn_env = min(1.0, max(0.0, (t - 0.015) / 0.02)) * math.exp(-max(0.0, t - 0.015) * 11.0)
                syn = (math.sin(syn_p) * 0.24 + math.sin(syn_p * 1.5) * 0.14) * syn_env

                tail = min(1.0, max(0.0, (dur - t) / 0.025))
                val = math.tanh((whoosh + sub + syn) * 1.22) * tail
                frames += struct.pack("<h", max(-32767, min(32767, int(val * 27000))))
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


def get_motion_profile(preset: str = "balanced") -> dict:
    """Return tuned 60+ FPS animation physics parameters for the selected motion feel preset."""
    key = (preset or "balanced").strip().lower()
    if key == "snappy":
        return {
            "preset": "snappy",
            "hover_speed": 34.0,
            "press_speed": 42.0,
            "glow_speed": 14.0,
            "ripple_dur": 0.22,
            "ripple_alpha": 64,
            "lift_px": 1.4,
            "glint_dur": 0.32,
            "rail_stiffness": 460.0,
            "rail_damping": 34.0,
            "scroll_drag": 15.5,
            "reduced": False,
        }
    if key == "fluid":
        return {
            "preset": "fluid",
            "hover_speed": 18.0,
            "press_speed": 26.0,
            "glow_speed": 4.2,
            "ripple_dur": 0.38,
            "ripple_alpha": 82,
            "lift_px": 2.4,
            "glint_dur": 0.52,
            "rail_stiffness": 210.0,
            "rail_damping": 20.0,
            "scroll_drag": 8.2,
            "reduced": False,
        }
    if key == "reduced":
        return {
            "preset": "reduced",
            "hover_speed": 90.0,
            "press_speed": 90.0,
            "glow_speed": 40.0,
            "ripple_dur": 0.12,
            "ripple_alpha": 0,
            "lift_px": 0.0,
            "glint_dur": 0.0,
            "rail_stiffness": 800.0,
            "rail_damping": 60.0,
            "scroll_drag": 22.0,
            "reduced": True,
        }
    return {
        "preset": "balanced",
        "hover_speed": 26.0,
        "press_speed": 34.0,
        "glow_speed": 9.5,
        "ripple_dur": 0.28,
        "ripple_alpha": 72,
        "lift_px": 1.8,
        "glint_dur": 0.42,
        "rail_stiffness": 370.0,
        "rail_damping": 29.0,
        "scroll_drag": 13.2,
        "reduced": False,
    }


def exp_damp(current: float, target: float, speed: float, dt: float) -> float:
    """Framerate-independent exponential smoothing for 60+ FPS rendering."""
    clamped_dt = max(0.0, min(0.05, float(dt)))
    factor = 1.0 - math.exp(-float(speed) * clamped_dt)
    return current + (target - current) * factor


def spring_step(value: float, velocity: float, target: float, stiffness: float, damping: float, dt: float) -> tuple:
    """Critically/under-damped spring integrator for silky 60+ FPS hover & slide physics."""
    clamped_dt = max(0.0, min(0.035, float(dt)))
    accel = (target - value) * stiffness - velocity * damping
    new_vel = velocity + accel * clamped_dt
    new_val = value + new_vel * clamped_dt
    return new_val, new_vel


def compute_window_popup_frame(
    progress: float,
    target_y: int,
    slide_px: int = 20,
    is_maximized: bool = False,
) -> tuple:
    """Compute (opacity, y_pos) for a 60 FPS smooth ease-out-cubic launcher pop-up animation."""
    eased = ease_out_cubic(progress)
    opacity = 0.08 + 0.92 * eased
    if is_maximized:
        return min(1.0, opacity), int(target_y)
    cur_y = int(round(float(target_y) + float(slide_px) * (1.0 - eased)))
    return min(1.0, opacity), cur_y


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
    _CACHE_VER = "v4"

    def __init__(self, muted: bool = False, volume: int = 85, sounds_dir: Path = None):
        self.muted = bool(muted)
        self.volume = max(0, min(100, int(volume)))
        self._sounds_dir = sounds_dir
        self._wavs = {}
        self._files = {}
        self._lock = threading.Lock()
        self._cache_lock = threading.RLock()

    def set_volume(self, volume: int):
        new_vol = max(0, min(100, int(volume)))
        with self._cache_lock:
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
            with self._cache_lock:
                raw = self._wavs.get(kind)
                if raw is None:
                    raw = synthesize_wav_bytes(kind)
                    self._wavs[kind] = raw
        return scale_wav_bytes(raw, v / 100.0)

    def _ensure_wav_file(self, kind: str, vol_pct: int = None):
        v = self.volume if vol_pct is None else max(0, min(100, int(vol_pct)))
        with self._cache_lock:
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
                tmp = None
                try:
                    raw = self._get_scaled_wav_bytes(kind, v)
                    sdir = self._get_sounds_dir()
                    sdir.mkdir(parents=True, exist_ok=True)
                    dest = sdir / f".cache_custom_{kind}_v{v}.wav"
                    tmp = dest.with_suffix(f".tmp.{os.getpid()}.{threading.get_ident()}")
                    tmp.write_bytes(raw)
                    os.replace(tmp, dest)
                    self._prune_stale_cache_files(sdir, f".cache_custom_{kind}_v", dest.name)
                    self._files[ckey] = str(dest)
                    return str(dest)
                except Exception:
                    return str(custom_p)
                finally:
                    if tmp is not None:
                        try:
                            tmp.unlink(missing_ok=True)
                        except OSError:
                            pass

            ckey = ("synth", kind, v)
            cached_path = self._files.get(ckey)
            if cached_path and os.path.isfile(cached_path):
                return cached_path
            tmp = None
            try:
                raw = self._get_scaled_wav_bytes(kind, v)
                sdir = self._get_sounds_dir()
                sdir.mkdir(parents=True, exist_ok=True)
                dest = sdir / f"sfx_{self._CACHE_VER}_{kind}_v{v}.wav"
                if not dest.exists() or dest.stat().st_size != len(raw):
                    tmp = dest.with_suffix(f".tmp.{os.getpid()}.{threading.get_ident()}")
                    tmp.write_bytes(raw)
                    os.replace(tmp, dest)
                self._prune_stale_cache_files(sdir, f"sfx_{self._CACHE_VER}_{kind}_v", dest.name)
                self._files[ckey] = str(dest)
                return str(dest)
            except Exception:
                return None
            finally:
                if tmp is not None:
                    try:
                        tmp.unlink(missing_ok=True)
                    except OSError:
                        pass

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

    def play_async(self, kind: str, volume_override: int = None) -> bool:
        """Play a sound without blocking the UI thread if synthesis/caching is needed."""
        v = self.volume if volume_override is None else max(0, min(100, int(volume_override)))
        if self.muted or v <= 0 or kind not in self._ALLOWED:
            return False
        if winsound is None or sys.platform != "win32":
            return False
        with self._cache_lock:
            is_ready = ("synth", kind, v) in self._files or any(
                k[0] == "custom" and k[1] == kind and k[2] == v for k in self._files
            )
        if is_ready:
            return self.play(kind, volume_override=v)
        threading.Thread(target=self.play, args=(kind, v), daemon=True).start()
        return True

    def prewarm_async(self, cues=("click", "nav", "swoosh", "intro")):
        """Pre-generate and cache WAV files on a background thread so UI clicks have 0ms latency."""
        if self.muted or self.volume <= 0 or winsound is None or sys.platform != "win32":
            return
        vol_snap = self.volume
        def _worker():
            for cue in cues:
                if cue in self._ALLOWED:
                    try:
                        self._ensure_wav_file(cue, vol_pct=vol_snap)
                    except Exception:
                        pass
        threading.Thread(target=_worker, daemon=True).start()

    def stop(self):
        if winsound is None or sys.platform != "win32":
            return
        try:
            winsound.PlaySound(None, winsound.SND_PURGE)
        except Exception:
            pass

def steam_header_url(appid) -> str:
    sid = str(appid).strip() if appid is not None else ""
    if not sid:
        return ""
    return f"https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/{sid}/header.jpg"


def steam_portrait_cover_url(appid) -> str:
    sid = str(appid).strip() if appid is not None else ""
    if not sid:
        return ""
    return f"https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/{sid}/library_600x900_2x.jpg"


def pretty_name_from_exe(exe_path: str) -> str:
    stem = Path(exe_path).stem
    cleaned = re.sub(r"[_\-]+", " ", stem).strip()
    return cleaned.title() if cleaned else "Untitled Game"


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
        "save_dir": "",
        "auto_backup_saves": False,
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
        g.setdefault("launch_uri", "")
        g.setdefault("riot_product", "")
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
        if g.get("source") == "steam":
            g["run_as_admin"] = False
        if not g.get("artwork_url") and g.get("steam_appid"):
            g["artwork_url"] = steam_header_url(g["steam_appid"])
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

    normalized = normalize_data_schema(loaded or {})
    if migrated:
        _save_data_unlocked(normalized, reg_path=reg_path, fallback_file=fallback_file)
    return normalized


def save_data(data: dict, reg_path: str = APP_REG_PATH, fallback_file: Path = None) -> bool:
    with _DATA_LOCK:
        return _save_data_unlocked(data, reg_path=reg_path, fallback_file=fallback_file)


def _save_data_unlocked(data: dict, reg_path: str = APP_REG_PATH, fallback_file: Path = None) -> bool:
    """Atomically write library JSON via fsynced temp file + rolling .bak backup (zero REG_SZ bloat)."""
    payload = json.dumps(data, ensure_ascii=False, indent=2)
    target = get_storage_file_path(reg_path=reg_path, fallback_file=fallback_file)
    tmp = None
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(f".tmp.{os.getpid()}.{threading.get_ident()}")
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.write(payload)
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
        os.replace(tmp, target)
        return True
    except Exception:
        if tmp is not None:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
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
    """Fast os.scandir() DFS to pick the primary game executable (avoids extra Windows stat syscalls)."""
    if not folder:
        return ""
    root_str = str(folder)
    if not os.path.isdir(root_str):
        return ""
    best_size = -1
    best_path = ""
    stack = [(root_str, 0)]
    while stack:
        cur_dir, depth = stack.pop()
        try:
            with os.scandir(cur_dir) as it:
                for ent in it:
                    try:
                        if ent.is_symlink():
                            continue
                        if ent.is_file(follow_symlinks=False):
                            if not is_ignored_exe(ent.name):
                                sz = ent.stat(follow_symlinks=False).st_size
                                ep = ent.path
                                if sz > best_size or (sz == best_size and ep > best_path):
                                    best_size = sz
                                    best_path = ep
                        elif depth < max_depth and ent.is_dir(follow_symlinks=False):
                            stack.append((ent.path, depth + 1))
                    except OSError:
                        continue
        except OSError:
            continue
    return best_path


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


def resolve_known_steam_exe(steam_appid, install_dir: str = "") -> tuple:
    """Return (exe_path, watch_exe) for Steam titles whose primary binary is a small Source 2 stub or launcher-wrapped."""
    sid = str(steam_appid or "").strip()
    spec = STEAM_APPID_KNOWN_EXES.get(sid)
    if not spec:
        return "", ""
    watch_name, rel_paths = spec
    if install_dir and os.path.isdir(install_dir):
        base = Path(install_dir)
        for rel in rel_paths:
            cand = base / Path(rel)
            if cand.is_file():
                return os.path.normpath(str(cand)), watch_name
    return "", watch_name


def get_steam_watch_candidates(steam_appid, primary_watch: str = "") -> list:
    """Return ordered, deduplicated executable names to watch for multi-API / launcher-wrapped Steam games."""
    out = []
    seen = set()

    def _add(name: str):
        n = normalize_watch_exe(name)
        if n and n.lower() not in seen:
            seen.add(n.lower())
            out.append(n)

    _add(primary_watch)
    sid = str(steam_appid or "").strip()
    if sid:
        spec = STEAM_APPID_KNOWN_EXES.get(sid)
        if spec:
            _add(spec[0])
        for alias in STEAM_APPID_WATCH_ALIASES.get(sid, ()):
            _add(alias)
    return out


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
                            known_exe, _ = resolve_known_steam_exe(sid, str(ip))
                            return title, str(ip), (known_exe or find_main_exe(ip))
            except OSError:
                pass
            break
    return title, "", ""


def is_game_missing(game: dict, steam_libs: list = None) -> bool:
    exe = (game.get("exe_path") or "").strip()
    uri = (game.get("launch_uri") or "").strip()
    src = (game.get("source") or "").strip().lower()
    if src in ("epic", "xbox", "ubisoft", "ea", "battlenet") and uri:
        install_dir = (game.get("install_dir") or "").strip()
        if install_dir and not os.path.isdir(install_dir):
            return True
        if exe and not os.path.isfile(exe):
            return True
        return False
    if uri and not exe:
        return False
    if src == "steam":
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


def record_play_session(
    data: dict,
    gid: str,
    elapsed_sec: int,
    when_ts: float = None,
    count_session: bool = True,
    log_session: bool = False,
):
    ts = when_ts if when_ts is not None else time.time()
    day_key = datetime.date.fromtimestamp(ts).isoformat()
    elapsed = max(0, int(elapsed_sec))

    found_game = None
    for g in data.get("games", []):
        if g["id"] == gid:
            found_game = g
            g["last_played"] = int(ts)
            if count_session:
                g["sessions"] = int(g.get("sessions", 0)) + 1
            if elapsed > 0:
                g["playtime_sec"] = int(g.get("playtime_sec", 0)) + elapsed
            break

    if found_game is None:
        return

    hist = data.setdefault("play_history", {})
    entry = hist.setdefault(day_key, {"sec": 0, "sessions": 0, "games": []})
    entry["sec"] = int(entry.get("sec", 0)) + elapsed
    if count_session:
        entry["sessions"] = int(entry.get("sessions", 0)) + 1
    if gid and gid not in entry.setdefault("games", []):
        entry["games"].append(gid)

    if log_session and elapsed > 0:
        slog = data.setdefault("session_log", [])
        slog.append({
            "ts": int(ts),
            "gid": gid,
            "name": found_game.get("name", "Untitled Game"),
            "elapsed_sec": elapsed,
            "source": found_game.get("source", "local"),
            "manual": False,
        })
        if len(slog) > 500:
            del slog[:-500]

    cutoff = (datetime.date.fromtimestamp(ts) - datetime.timedelta(days=30)).isoformat()
    for k in [k for k in hist.keys() if k < cutoff]:
        del hist[k]


def set_game_playtime(data: dict, gid: str, new_seconds: int, when_ts: float = None, log_adjustment: bool = True) -> tuple:
    """Manually set a game's total playtime in seconds and optionally record the edit in session_log."""
    target_sec = max(0, int(new_seconds))
    ts = when_ts if when_ts is not None else time.time()
    for g in data.get("games", []):
        if g["id"] == gid:
            prev_sec = int(g.get("playtime_sec") or 0)
            delta = target_sec - prev_sec
            if delta == 0:
                return True, 0
            g["playtime_sec"] = target_sec
            if log_adjustment:
                slog = data.setdefault("session_log", [])
                slog.append({
                    "ts": int(ts),
                    "gid": gid,
                    "name": g.get("name", "Untitled Game"),
                    "elapsed_sec": delta,
                    "source": g.get("source", "local"),
                    "manual": True,
                })
                if len(slog) > 500:
                    del slog[:-500]
            return True, delta
    return False, 0


def export_session_log_csv(session_log: list, dest_path: Path) -> int:
    """Export play session history to a clean UTF-8 CSV file. Returns number of rows written."""
    dest = Path(dest_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    rows = list(reversed(session_log or []))
    with open(dest, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["Date", "Time", "Game", "Duration", "Seconds", "Source", "Type"])
        for rec in rows:
            ts = int(rec.get("ts") or 0)
            dt = datetime.datetime.fromtimestamp(ts) if ts > 0 else datetime.datetime.now()
            el = int(rec.get("elapsed_sec") or 0)
            sign = "-" if el < 0 else ""
            dur_txt = f"{sign}{fmt_playtime(abs(el))}"
            w.writerow([
                dt.strftime("%Y-%m-%d"),
                dt.strftime("%H:%M:%S"),
                rec.get("name", "Untitled Game"),
                dur_txt,
                el,
                rec.get("source", "local"),
                "Manual Edit" if rec.get("manual") else "Session",
            ])
    return len(rows)


def is_animated_image_file(file_path: str) -> bool:
    """Fast header check for animated GIF, animated WebP (ANIM chunk), or APNG (acTL chunk) with zero full decode."""
    if not file_path or not os.path.isfile(file_path):
        return False
    low = file_path.lower()
    if not low.endswith((".gif", ".webp", ".png", ".apng")):
        return False
    try:
        with open(file_path, "rb") as fh:
            head = fh.read(65536)
    except OSError:
        return False
    if len(head) < 16:
        return False
    if head.startswith((b"GIF87a", b"GIF89a")):
        # Animated GIFs contain NETSCAPE2.0 loop extension or 2+ Graphic Control Extensions (0x21 0xF9 0x04)
        return (b"NETSCAPE2.0" in head) or (head.count(b"\x21\xf9\x04") >= 2)
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        pos = 12
        limit = len(head)
        while pos + 8 <= limit:
            ctype = head[pos : pos + 4]
            clen = struct.unpack_from("<I", head, pos + 4)[0]
            if ctype == b"VP8X" and pos + 9 <= limit and (head[pos + 8] & 0x02):
                return True
            if ctype in (b"ANIM", b"ANMF"):
                return True
            if clen == 0 and ctype not in (b"VP8X", b"ICCP", b"EXIF", b"XMP "):
                break
            pos += 8 + clen + (clen & 1)
        return b"ANIM" in head
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        pos = 8
        limit = len(head)
        while pos + 8 <= limit:
            clen = struct.unpack_from(">I", head, pos)[0]
            ctype = head[pos + 4 : pos + 8]
            if ctype == b"acTL":
                return True
            if ctype == b"IDAT":
                return False
            pos += 12 + clen
    return False


def compute_movie_scaled_size(src_w: int, src_h: int, target_w: int, target_h: int) -> tuple:
    """Compute aspect-preserving expand-fit decode size for QMovie.setScaledSize() to avoid full-res frame decoding."""
    tw = max(32, int(target_w or 147))
    th = max(32, int(target_h or 214))
    sw = int(src_w or 0)
    sh = int(src_h or 0)
    if sw <= 0 or sh <= 0:
        return tw, th
    scale = max(tw / float(sw), th / float(sh))
    # Never upscale beyond source resolution (wastes CPU/RAM without adding detail)
    if scale >= 1.0:
        return sw, sh
    return max(tw, int(round(sw * scale))), max(th, int(round(sh * scale)))


def compute_center_crop_rect(frame_w: int, frame_h: int, target_w: float, target_h: float) -> tuple:
    """Return (sx, sy, sw, sh) source crop rectangle to center-crop a frame cleanly into target aspect ratio."""
    fw = max(1.0, float(frame_w))
    fh = max(1.0, float(frame_h))
    tw = max(1.0, float(target_w))
    th = max(1.0, float(target_h))
    frame_ar = fw / fh
    target_ar = tw / th
    if abs(frame_ar - target_ar) < 0.005:
        return 0.0, 0.0, fw, fh
    if frame_ar > target_ar:
        crop_w = fh * target_ar
        return (fw - crop_w) * 0.5, 0.0, crop_w, fh
    crop_h = fw / target_ar
    return 0.0, (fh - crop_h) * 0.5, fw, crop_h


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


def download_image_bytes(url: str, timeout: int = 30, max_mb: int = MAX_IMAGE_DOWNLOAD_MB) -> tuple:
    cleaned = validate_image_url(url)
    limit_mb = max(1, int(max_mb))
    limit_bytes = limit_mb * 1024 * 1024
    req = urllib.request.Request(
        cleaned,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept": "image/*,*/*;q=0.8",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        cl_hdr = (resp.headers.get("Content-Length") or "").strip()
        if cl_hdr.isdigit() and int(cl_hdr) > limit_bytes:
            raise ValueError(f"Image is larger than {limit_mb} MB.")
        chunks = []
        total = 0
        while True:
            chunk = resp.read(65536)
            if not chunk:
                break
            total += len(chunk)
            if total > limit_bytes:
                raise ValueError(f"Image is larger than {limit_mb} MB.")
            chunks.append(chunk)
    raw = b"".join(chunks)
    ext = detect_image_extension(raw)
    if not ext:
        raise ValueError("The link did not return a valid image (PNG, JPG, WebP, GIF, BMP, or ICO).")
    return raw, ext


def write_artwork_file_safe(
    target_dir: Path,
    stem: str,
    ext: str,
    raw_bytes: bytes = None,
    src_path: str = "",
) -> str:
    """Write or copy an artwork file atomically, falling back to a unique name in target_dir if locked on Windows."""
    tdir = Path(target_dir)
    tdir.mkdir(parents=True, exist_ok=True)
    clean_ext = ext if str(ext or "").startswith(".") else f".{ext or 'png'}"
    dest = tdir / f"{stem}{clean_ext}"
    if raw_bytes is None and src_path and norm_path_key(src_path) == norm_path_key(str(dest)):
        return str(dest)

    tmp = tdir / f".{stem}.{os.getpid()}.{threading.get_ident()}.tmp"
    try:
        if raw_bytes is not None:
            tmp.write_bytes(raw_bytes)
        elif src_path:
            shutil.copyfile(src_path, tmp)
        else:
            raise ValueError("Either raw_bytes or src_path must be provided.")
        try:
            os.replace(tmp, dest)
            return str(dest)
        except OSError:
            alt = tdir / f"{stem}_{int(time.time() * 1000) % 100000000}{clean_ext}"
            os.replace(tmp, alt)
            return str(alt)
    finally:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass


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
        known_exe, known_watch = resolve_known_steam_exe(game["steam_appid"], game.get("install_dir", ""))
        eff_exe = known_exe or game.get("exe_path", "")
        eff_watch = watch_exe or known_watch
        watch_cands = get_steam_watch_candidates(game["steam_appid"], eff_watch or os.path.basename(eff_exe))
        return {
            "action": "steam",
            "uri": f"steam://rungameid/{game['steam_appid']}",
            "exe_path": eff_exe,
            "watch_exe": eff_watch,
            "watch_candidates": watch_cands,
            "run_as_admin": False,
            "cpu_priority": cpu_prio,
            "cpu_affinity": cpu_aff,
        }

    # Auto-route locally added Dota 2 executables through Steam (AppID 570) so VAC/Steam init never closes the game
    exe_raw = (game.get("exe_path") or "").strip()
    if exe_raw and os.path.basename(exe_raw.replace("\\", "/")).lower() == "dota2.exe":
        return {
            "action": "steam",
            "uri": "steam://rungameid/570",
            "exe_path": exe_raw,
            "watch_exe": watch_exe or "dota2.exe",
            "watch_candidates": ["dota2.exe"],
            "run_as_admin": False,
            "cpu_priority": cpu_prio,
            "cpu_affinity": cpu_aff,
        }
    uri = (game.get("launch_uri") or "").strip()
    src_low = (game.get("source") or "").strip().lower()
    if uri and (not game.get("exe_path") or src_low in ("epic", "xbox", "ubisoft", "ea", "battlenet")):
        eff_watch = watch_exe or (os.path.basename(exe_raw) if exe_raw else "")
        return {
            "action": "uri",
            "uri": uri,
            "exe_path": exe_raw,
            "watch_exe": eff_watch,
            "watch_candidates": [eff_watch] if eff_watch else [],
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


def filter_and_sort_games(
    games: list,
    current_filter: str,
    query: str,
    sort_idx: int,
    now_ts: float = None,
    store_filter: str = "all",
) -> list:
    pool = [g for g in games if g.get("hidden")] if current_filter == "hidden" else [g for g in games if not g.get("hidden")]
    q = (query or "").strip().lower()
    sf = (store_filter or "all").strip().lower()
    result = []
    for g in pool:
        if current_filter == "favorites" and not g.get("favorite"):
            continue
        if current_filter == "recent" and not g.get("last_played"):
            continue
        if current_filter == "forgotten" and not is_game_forgotten(g, now_ts=now_ts):
            continue
        if sf and sf != "all":
            g_src = (g.get("source") or "local").strip().lower()
            if sf == "local":
                if g_src not in ("local", "folder", "desktop"):
                    continue
            elif g_src != sf:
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
    if src == "epic":
        return "Epic Games"
    if src == "gog":
        return "GOG"
    if src == "riot":
        return "Riot Games"
    if src == "xbox":
        return "Xbox"
    if src == "ubisoft":
        return "Ubisoft Connect"
    if src == "ea":
        return "EA App"
    if src == "battlenet":
        return "Battle.net"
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

        for art_key in ("cover_path", "hero_path", "icon_path", "save_dir", "pre_launch_cmd", "post_exit_cmd", "custom_color"):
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
    for v in existing_variants:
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
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", 0, winreg.KEY_READ) as key:
            val, _ = winreg.QueryValueEx(key, "AutoLoginUser")
        return str(val or "").strip()
    except Exception:
        return ""


def set_steam_autologin_user(account_name: str, steam_dir: Path = None) -> bool:
    r"""Write HKCU\Software\Valve\Steam AutoLoginUser & RememberPassword and update loginusers.vdf."""
    acc = (account_name or "").strip()
    reg_ok = False
    if winreg is not None:
        try:
            with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", 0, winreg.KEY_SET_VALUE) as key:
                winreg.SetValueEx(key, "AutoLoginUser", 0, winreg.REG_SZ, acc)
                winreg.SetValueEx(key, "RememberPassword", 0, winreg.REG_DWORD, 1 if acc else 0)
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
                    tmp = vdf.with_suffix(f".vdf.tmp.{os.getpid()}.{threading.get_ident()}")
                    try:
                        tmp.write_text(new_txt, encoding="utf-8")
                        os.replace(tmp, vdf)
                    finally:
                        try:
                            tmp.unlink(missing_ok=True)
                        except OSError:
                            pass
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


def _find_checksums_asset(assets: list) -> str:
    """Locate a SHA256SUMS.txt / checksums.txt release asset URL if published alongside the installer."""
    for aname, aurl in (assets or ()):
        low = (aname or "").strip().lower()
        if low in ("sha256sums.txt", "checksums.txt", "sha256.txt") and aurl.startswith(("http://", "https://")):
            return aurl
    return ""


def compute_file_sha256(file_path: Path) -> str:
    """Stream a file in 64 KB chunks and return its lowercase hex SHA-256 digest."""
    h = hashlib.sha256()
    with open(file_path, "rb") as fh:
        while True:
            chunk = fh.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest().lower()


def parse_sha256sums_text(text: str) -> dict:
    """Parse standard `sha256sum` or PowerShell checksum manifest lines into {filename_lower: hex_digest}."""
    out = {}
    for line in (text or "").splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        m = re.match(r"^([0-9a-fA-F]{64})\s+\*?(.+)$", s)
        if not m:
            continue
        digest = m.group(1).lower()
        fname = os.path.basename(m.group(2).strip().strip('"').replace("\\", "/")).lower()
        if fname:
            out[fname] = digest
    return out


def fetch_expected_sha256(checksums_url: str, asset_name: str, timeout: int = 10) -> str:
    """Download a SHA256SUMS.txt manifest and return the expected 64-hex digest for `asset_name` (or '')."""
    if not (checksums_url or "").strip() or not (asset_name or "").strip():
        return ""
    cleaned = validate_image_url(checksums_url)
    req = urllib.request.Request(cleaned, headers={"User-Agent": f"{APP_NAME}/{APP_VERSION}"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read(256 * 1024).decode("utf-8", errors="ignore")
    sums = parse_sha256sums_text(raw)
    return sums.get(os.path.basename(asset_name).lower(), "")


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
    checksums_url = _find_checksums_asset(assets_pairs)
    notes = _extract_web_release_notes(page_html) or f"Release {tag} is available on GitHub."

    return {
        "available": is_newer_version(tag, current_ver),
        "current_version": current_ver,
        "latest_version": latest_ver,
        "tag": tag,
        "download_url": download_url or release_url,
        "release_url": release_url,
        "asset_name": asset_name,
        "checksums_url": checksums_url,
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
    checksums_url = _find_checksums_asset(assets)

    return {
        "available": is_newer_version(tag, current_ver),
        "current_version": current_ver,
        "latest_version": latest_ver,
        "tag": tag,
        "download_url": download_url or release_url,
        "release_url": release_url,
        "asset_name": asset_name,
        "checksums_url": checksums_url,
        "notes": notes,
    }


def download_update_installer(
    url: str,
    asset_name: str = "GamesBaiLauncher_Setup.exe",
    dest_dir: Path = None,
    timeout: int = 45,
    on_progress=None,
    expected_sha256: str = "",
    checksums_url: str = "",
) -> str:
    """Download a GitHub release installer in 64 KB chunks with live progress callbacks, MZ check, and SHA-256 verification."""
    cleaned = validate_image_url(url)
    safe_name = re.sub(r"[^a-zA-Z0-9._\-]", "_", os.path.basename(asset_name or "GamesBaiLauncher_Setup.exe"))
    out_dir = Path(dest_dir) if dest_dir is not None else (Path(tempfile.gettempdir()) / f"{APP_NAME}_Updates")
    out_dir.mkdir(parents=True, exist_ok=True)
    dest = out_dir / safe_name

    want_sha = (expected_sha256 or "").strip().lower()
    if not want_sha and (checksums_url or "").strip():
        want_sha = fetch_expected_sha256(checksums_url, safe_name, timeout=min(15, int(timeout)))
    if want_sha and not re.fullmatch(r"[0-9a-f]{64}", want_sha):
        raise ValueError("Invalid expected SHA-256 checksum format.")

    max_bytes = 250 * 1024 * 1024
    req = urllib.request.Request(cleaned, headers={"User-Agent": f"{APP_NAME}/{APP_VERSION}"})
    tmp = dest.with_suffix(f".tmp.{os.getpid()}.{threading.get_ident()}")
    written = 0
    magic = bytearray()
    hasher = hashlib.sha256()
    total_bytes = 0
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp, open(tmp, "wb") as fh:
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
                if len(magic) < 2:
                    magic.extend(chunk[: 2 - len(magic)])
                hasher.update(chunk)
                written += len(chunk)
                if written > max_bytes:
                    raise ValueError("Downloaded installer exceeds 250 MB safety limit.")
                fh.write(chunk)
                now_t = time.monotonic()
                if callable(on_progress) and ((now_t - last_emit) >= 0.05 or (total_bytes > 0 and written >= total_bytes)):
                    last_emit = now_t
                    try:
                        on_progress(written, total_bytes)
                    except Exception:
                        pass

        if written < 64:
            raise ValueError("Downloaded file is unexpectedly empty.")
        if safe_name.lower().endswith(".exe") and bytes(magic[:2]) != b"MZ":
            raise ValueError("Downloaded file is not a valid Windows installer (.exe).")
        if want_sha:
            actual_sha = hasher.hexdigest().lower()
            if actual_sha != want_sha:
                raise ValueError(f"SHA-256 verification failed for {safe_name} (expected {want_sha[:12]}..., got {actual_sha[:12]}...).")
        if callable(on_progress):
            try:
                on_progress(written, total_bytes if total_bytes >= written else written)
            except Exception:
                pass
        os.replace(tmp, dest)
        return str(dest)
    except Exception:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise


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
    for group_pref in ("Tile layout: ",):
        if o.startswith(group_pref) and n.startswith(group_pref):
            return True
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
                with winreg.OpenKey(hive, sub, 0, winreg.KEY_READ) as key:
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


def get_steam_libraries() -> list:
    return parse_steam_libraries(get_steam_path())


def find_local_steam_cover(appid: str, steam_dir: Path = None) -> str:
    sdir = steam_dir if steam_dir is not None else get_steam_path()
    if not sdir or not appid:
        return ""
    cache = sdir / "appcache" / "librarycache"
    for p in (
        cache / f"{appid}_library_600x900.jpg",
        cache / str(appid) / "library_600x900.jpg",
        cache / f"{appid}_library_600x900_2x.jpg",
        cache / str(appid) / "library_600x900_2x.jpg",
        cache / f"{appid}_header.jpg",
        cache / str(appid) / "header.jpg",
        cache / f"{appid}_library_hero.jpg",
        cache / str(appid) / "library_hero.jpg",
    ):
        if p.exists():
            return str(p)
    return ""


def search_online_steam_appid(
    game_name: str,
    search_base_url: str = "https://store.steampowered.com/api/storesearch/",
    timeout: int = 8,
):
    """Zero-API-key online lookup using Steam's public Store Search API to find official cover art for any game."""
    clean = re.sub(r"[™®©]", "", (game_name or "")).strip()
    clean = re.sub(r"\s+", " ", clean)
    if len(clean) < 2:
        return None
    q = urllib.parse.quote(clean)
    sep = "&" if "?" in search_base_url else "?"
    url = f"{search_base_url}{sep}term={q}&l=english&cc=US"
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) {APP_NAME}/{APP_VERSION}",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read(256 * 1024).decode("utf-8", errors="ignore"))
    except Exception:
        return None
    items = payload.get("items") if isinstance(payload, dict) else None
    if not items:
        return None
    target_norm = normalize_title_for_merge(clean)
    best_id = None
    best_score = -1
    for item in items[:8]:
        aid = item.get("id")
        iname = str(item.get("name") or "").strip()
        if not aid or not iname:
            continue
        inorm = normalize_title_for_merge(iname)
        score = 0
        if inorm == target_norm:
            score = 100
        elif target_norm and (inorm.startswith(target_norm) or target_norm.startswith(inorm)):
            score = 75
        else:
            t_words = set(target_norm.split())
            i_words = set(inorm.split())
            overlap = len(t_words & i_words)
            if overlap > 0:
                score = int(50 * overlap / max(1, len(t_words | i_words)))
        if score > best_score:
            best_score = score
            best_id = str(aid)
    return best_id if best_score >= 30 else None


def fetch_online_cover_for_game(
    game: dict,
    covers_dir: Path = COVERS_DIR,
    steam_dir: Path = None,
    search_base_url: str = "https://store.steampowered.com/api/storesearch/",
    cdn_bases: tuple = None,
    timeout: int = 8,
    force: bool = False,
) -> str:
    """Automatically fetch a portrait box-art cover online for any game (Steam or non-Steam) with zero API keys."""
    if not isinstance(game, dict):
        return ""
    gid = game.get("id", "")
    appid = str(game.get("steam_appid") or "").strip()

    # 1) Fast local Steam cache for Steam games (when not forcing online re-fetch)
    if appid and not force:
        local_art = find_local_steam_cover(appid, steam_dir=steam_dir)
        if local_art:
            return local_art

    # 2) Reuse cached downloaded portrait cover if present
    cdir = Path(covers_dir)
    if appid and not force:
        for ext_try in (".jpg", ".png", ".webp"):
            ex_p = cdir / f"cover_steam_{appid}{ext_try}"
            if ex_p.is_file() and ex_p.stat().st_size > 1000:
                return str(ex_p)

    # 3) For non-Steam games, resolve matching Steam Store AppID by title (zero API key)
    if not appid:
        appid = search_online_steam_appid(game.get("name", ""), search_base_url=search_base_url, timeout=timeout) or ""
    if not appid:
        return ""

    # 4) Download portrait 600x900 2x box art first, then standard 600x900, then wide header fallback
    bases = cdn_bases if cdn_bases is not None else (
        f"https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/{appid}",
        f"https://cdn.akamai.steamstatic.com/steam/apps/{appid}",
    )
    urls = []
    for b in bases:
        b_clean = b.rstrip("/")
        urls.append(f"{b_clean}/library_600x900_2x.jpg")
        urls.append(f"{b_clean}/library_600x900.jpg")
        urls.append(f"{b_clean}/header.jpg")

    for url in urls:
        try:
            raw, ext = download_image_bytes(url, timeout=timeout)
            stem = f"cover_steam_{appid}" if game.get("steam_appid") else f"cover_auto_{gid}"
            return write_artwork_file_safe(cdir, stem, ext, raw_bytes=raw)
        except Exception:
            continue
    return ""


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
            saved_p = write_artwork_file_safe(out_dir, f"sgdb_{kind}_{gid}", ext, raw_bytes=raw)
            result[path_key] = saved_p
            result["updated"] += 1
        except Exception:
            continue

    return result


def compute_tile_dimensions(scale_pct, aspect: str = "landscape") -> tuple:
    """Compute (width, height) for FullCoverTile from live density slider (80..125%) & aspect mode."""
    s = max(80.0, min(125.0, float(scale_pct if scale_pct else 100))) / 100.0
    bw, bh = TILE_ASPECT_BASE_DIMS.get(aspect, TILE_ASPECT_BASE_DIMS["landscape"])
    return int(round(bw * s)), int(round(bh * s))


def compute_virtual_grid_layout(
    item_count: int,
    viewport_width: int,
    viewport_height: int,
    scroll_y: int,
    tile_w: int,
    tile_h: int,
    h_spacing: int = 14,
    v_spacing: int = 14,
    overscan_rows: int = 2,
) -> dict:
    """Pure geometry & windowing math for VirtualizedTileGrid (constant memory even for 500-2000+ games)."""
    n = max(0, int(item_count))
    tw = max(1, int(tile_w))
    th = max(1, int(tile_h))
    hs = max(0, int(h_spacing))
    vs = max(0, int(v_spacing))
    vw = max(tw, int(viewport_width or tw))
    vh = max(th, int(viewport_height or th))
    sy = max(0, int(scroll_y or 0))
    oscan = max(0, int(overscan_rows))

    cols = max(1, (vw + hs) // (tw + hs))
    if n == 0:
        return {
            "cols": cols,
            "rows": 0,
            "total_height": 0,
            "first_row": 0,
            "last_row": -1,
            "start_idx": 0,
            "end_idx": 0,
            "h_gap": float(hs),
            "x_offset": 0.0,
        }

    # Distribute leftover horizontal slack evenly across columns so left & right grid edges align cleanly
    # with the Store Filter header in both windowed and maximized states.
    if cols > 1 and n >= cols:
        used_w = cols * tw + (cols - 1) * hs
        slack = max(0, vw - used_w)
        max_gap = float(hs) + float(tw) * 0.45
        eff_hs = min(max_gap, float(hs) + (float(slack) / float(cols - 1)))
        final_w = cols * tw + (cols - 1) * eff_hs
        x_off = max(0.0, (float(vw) - final_w) * 0.5)
    else:
        eff_hs = float(hs)
        x_off = 0.0

    rows = (n + cols - 1) // cols
    row_step = th + vs
    total_height = rows * th + max(0, rows - 1) * vs
    vis_first = max(0, (sy // row_step) - oscan)
    vis_last = min(rows - 1, ((sy + vh) // row_step) + oscan)
    start_idx = min(n, vis_first * cols)
    end_idx = min(n, (vis_last + 1) * cols)
    return {
        "cols": cols,
        "rows": rows,
        "total_height": total_height,
        "first_row": vis_first,
        "last_row": vis_last,
        "start_idx": start_idx,
        "end_idx": end_idx,
        "h_gap": eff_hs,
        "x_offset": x_off,
    }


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
# Native Zero-Login Storefront Importers (Epic Games, GOG, Riot Games, Xbox)
# =============================================================================


def parse_epic_item_manifest(raw_text: str):
    """Parse a legacy Epic Games Launcher .item JSON manifest into a normalized dict (or None if non-game/DLC)."""
    try:
        obj = json.loads(raw_text or "{}")
    except Exception:
        return None
    if not isinstance(obj, dict):
        return None
    if obj.get("bIsIncompleteInstall"):
        return None
    app_name = str(obj.get("AppName") or "").strip()
    main_app = str(obj.get("MainGameAppName") or "").strip()
    if main_app and app_name and main_app != app_name:
        return None  # Skip DLC / add-on manifest
    display_name = str(obj.get("DisplayName") or "").strip()
    install_loc = str(obj.get("InstallLocation") or "").strip()
    if not display_name or not install_loc or not app_name:
        return None
    cats = [str(c).lower() for c in (obj.get("AppCategories") or [])]
    if cats and not any("game" in c for c in cats):
        if any(c in ("engines", "plugins", "editors", "public/engines") for c in cats):
            return None
    if app_name.upper().startswith("UE_"):
        return None
    launch_rel = str(obj.get("LaunchExecutable") or "").strip()
    ns = str(obj.get("CatalogNamespace") or "").strip()
    cid = str(obj.get("CatalogItemId") or "").strip()
    if ns and cid:
        uri = f"com.epicgames.launcher://apps/{ns}%3A{cid}%3A{app_name}?action=launch&silent=true"
    else:
        uri = f"com.epicgames.launcher://apps/{app_name}?action=launch&silent=true"
    return {
        "name": display_name,
        "install_dir": os.path.normpath(install_loc),
        "launch_executable": launch_rel,
        "app_name": app_name,
        "launch_uri": uri,
    }


def parse_epic_v2_installations_jsonl(raw_text: str) -> list:
    """Parse Epic Games Launcher v2 (com.epicgames.eglv2) installations.jsonl lines into normalized dicts."""
    items = []
    for line in (raw_text or "").splitlines():
        s = line.strip()
        if not s:
            continue
        try:
            obj = json.loads(s)
        except Exception:
            continue
        if not isinstance(obj, dict):
            continue
        if obj.get("isIncomplete") or obj.get("bIsIncompleteInstall"):
            continue
        install_loc = str(
            obj.get("installLocation") or obj.get("InstallLocation") or obj.get("installPath") or ""
        ).strip()
        app_name = str(obj.get("appName") or obj.get("AppName") or obj.get("artifactId") or "").strip()
        display_name = str(obj.get("displayName") or obj.get("DisplayName") or obj.get("title") or "").strip()
        if not install_loc or not app_name:
            continue
        if not display_name:
            display_name = Path(install_loc).name
        if app_name.upper().startswith("UE_"):
            continue
        ns = str(obj.get("namespace") or obj.get("CatalogNamespace") or "").strip()
        cid = str(obj.get("catalogItemId") or obj.get("CatalogItemId") or "").strip()
        launch_rel = str(obj.get("launchExecutable") or obj.get("LaunchExecutable") or "").strip()
        if ns and cid:
            uri = f"com.epicgames.launcher://apps/{ns}%3A{cid}%3A{app_name}?action=launch&silent=true"
        else:
            uri = f"com.epicgames.launcher://apps/{app_name}?action=launch&silent=true"
        items.append({
            "name": display_name,
            "install_dir": os.path.normpath(install_loc),
            "launch_executable": launch_rel,
            "app_name": app_name,
            "launch_uri": uri,
        })
    return items


def _discover_epic_manifest_paths() -> tuple:
    """Return (item_dirs, jsonl_files) discovered from Windows Registry and standard Epic paths."""
    item_dirs = []
    jsonl_files = []
    seen_d = set()
    seen_j = set()

    def _add_dir(p: Path):
        k = norm_path_key(str(p))
        if k and k not in seen_d and p.is_dir():
            seen_d.add(k)
            item_dirs.append(p)

    def _add_jsonl(p: Path):
        k = norm_path_key(str(p))
        if k and k not in seen_j and p.is_file():
            seen_j.add(k)
            jsonl_files.append(p)

    if winreg is not None:
        for hive, sub in (
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Epic Games\EpicGamesLauncher"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Epic Games\EpicGamesLauncher"),
            (winreg.HKEY_CURRENT_USER, r"Software\Epic Games\EpicGamesLauncher"),
        ):
            try:
                with winreg.OpenKey(hive, sub, 0, winreg.KEY_READ) as key:
                    val, _ = winreg.QueryValueEx(key, "AppDataPath")
                if val:
                    ap = Path(str(val).strip().strip('"'))
                    _add_dir(ap / "Manifests")
                    _add_jsonl(ap / "installations.jsonl")
            except OSError:
                pass

    p_data = Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData"))
    _add_dir(p_data / "Epic" / "EpicGamesLauncher" / "Data" / "Manifests")
    loc_app = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    _add_jsonl(loc_app / "com.epicgames.eglv2" / "installations.jsonl")
    return item_dirs, jsonl_files


def scan_epic_games(manifests_dir: Path = None, v2_jsonl_path: Path = None) -> list:
    """Scan installed Epic Games titles from legacy .item manifests and Epic Launcher v2 installations.jsonl."""
    raw_entries = []
    if manifests_dir is not None or v2_jsonl_path is not None:
        item_dirs = [Path(manifests_dir)] if (manifests_dir and Path(manifests_dir).is_dir()) else []
        jsonl_files = [Path(v2_jsonl_path)] if (v2_jsonl_path and Path(v2_jsonl_path).is_file()) else []
    else:
        item_dirs, jsonl_files = _discover_epic_manifest_paths()

    for mdir in item_dirs:
        try:
            for item_f in sorted(mdir.glob("*.item"), key=lambda p: p.name.lower()):
                try:
                    parsed = parse_epic_item_manifest(item_f.read_text(encoding="utf-8", errors="ignore"))
                    if parsed:
                        raw_entries.append(parsed)
                except OSError:
                    continue
        except OSError:
            continue

    for jf in jsonl_files:
        try:
            raw_entries.extend(parse_epic_v2_installations_jsonl(jf.read_text(encoding="utf-8", errors="ignore")))
        except OSError:
            continue

    records = []
    for ent in raw_entries:
        idir = ent["install_dir"]
        if not os.path.isdir(idir):
            continue
        exe_path = ""
        rel = ent.get("launch_executable", "")
        if rel:
            cand = Path(idir) / Path(rel.replace("\\", "/"))
            if cand.is_file():
                exe_path = os.path.normpath(str(cand))
        if not exe_path:
            exe_path = find_main_exe(Path(idir))
        rec = make_game_record(
            name=ent["name"],
            exe_path=exe_path,
            source="epic",
            install_dir=idir,
        )
        rec["launch_uri"] = ent["launch_uri"]
        if exe_path:
            rec["watch_exe"] = os.path.basename(exe_path)
        enrich_new_game_record(rec)
        if not is_duplicate_game(records, rec["exe_path"], launch_uri=rec["launch_uri"]):
            rec["_platform_tag"] = "Epic Games"
            records.append(rec)
    return records


def _read_gog_registry_entries() -> list:
    r"""Enumerate installed GOG games from HKLM\SOFTWARE\(WOW6432Node\)GOG.com\Games."""
    out = []
    if winreg is None:
        return out
    seen_ids = set()
    for sub in (r"SOFTWARE\WOW6432Node\GOG.com\Games", r"SOFTWARE\GOG.com\Games"):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, sub, 0, winreg.KEY_READ) as root_k:
                idx = 0
                while True:
                    try:
                        gid_name = winreg.EnumKey(root_k, idx)
                        idx += 1
                    except OSError:
                        break
                    if gid_name in seen_ids:
                        continue
                    try:
                        with winreg.OpenKey(root_k, gid_name, 0, winreg.KEY_READ) as gk:
                            row = {"game_id": gid_name}
                            for kname in ("gameName", "path", "exe", "launchParam", "dependsOn"):
                                try:
                                    val, _ = winreg.QueryValueEx(gk, kname)
                                    row[kname] = str(val or "").strip()
                                except OSError:
                                    row[kname] = ""
                            seen_ids.add(gid_name)
                            out.append(row)
                    except OSError:
                        continue
        except OSError:
            continue
    return out


def scan_gog_games(reg_entries: list = None) -> list:
    """Scan installed DRM-free GOG / GOG Galaxy games from Windows Registry."""
    entries = list(reg_entries) if reg_entries is not None else _read_gog_registry_entries()
    records = []
    for row in entries:
        if (row.get("dependsOn") or "").strip():
            continue  # Skip GOG DLC packages
        name = (row.get("gameName") or "").strip()
        idir = (row.get("path") or "").strip()
        exe_p = (row.get("exe") or "").strip()
        args = (row.get("launchParam") or "").strip()
        if idir and not os.path.isdir(idir):
            continue
        if exe_p and not os.path.isfile(exe_p):
            cand = Path(idir) / exe_p if idir else Path(exe_p)
            exe_p = str(cand) if cand.is_file() else ""
        if not exe_p and idir:
            exe_p = find_main_exe(Path(idir))
        if not exe_p or not os.path.isfile(exe_p):
            continue
        rec = make_game_record(
            name=name or pretty_name_from_exe(exe_p),
            exe_path=exe_p,
            source="gog",
            install_dir=idir or os.path.dirname(exe_p),
        )
        if args:
            rec["launch_args"] = args
        enrich_new_game_record(rec)
        if not is_duplicate_game(records, rec["exe_path"]):
            rec["_platform_tag"] = "GOG"
            records.append(rec)
    return records


def scan_riot_games(programdata_dir: Path = None, riot_client_override: str = "") -> list:
    r"""Scan installed Riot Games titles from %PROGRAMDATA%\Riot Games\Metadata\*.product_settings.yaml."""
    pdir = Path(programdata_dir) if programdata_dir is not None else Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData"))
    meta_dir = pdir / "Riot Games" / "Metadata"
    if not meta_dir.is_dir():
        return []
    riot_exe = riot_client_override or find_riot_client_exe(programdata_dir=pdir)
    if not riot_exe or not os.path.isfile(riot_exe):
        return []

    records = []
    try:
        subdirs = sorted(meta_dir.iterdir(), key=lambda p: p.name.lower())
    except OSError:
        return []

    for sub in subdirs:
        if not sub.is_dir():
            continue
        yaml_file = sub / f"{sub.name}.product_settings.yaml"
        if not yaml_file.is_file():
            yamls = list(sub.glob("*.product_settings.yaml"))
            if not yamls:
                continue
            yaml_file = yamls[0]
        try:
            txt = yaml_file.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        m_path = re.search(r'product_install_full_path:\s*"?([^"\r\n]+)"?', txt)
        if not m_path:
            continue  # Uninstalled / leftover metadata folder
        install_dir = os.path.normpath(m_path.group(1).strip())
        if not os.path.isdir(install_dir):
            continue
        parts = sub.name.split(".", 1)
        prod = parts[0].strip().lower()
        patchline = parts[1].strip().lower() if len(parts) > 1 and parts[1].strip() else "live"
        if not prod or prod in ("riot_client", "riotclient"):
            continue
        nice_name, watch_exe = RIOT_PRODUCT_WATCH_MAP.get(prod, (prod.replace("_", " ").title(), ""))
        args = f"--launch-product={prod} --launch-patchline={patchline}"
        rec = make_game_record(
            name=nice_name,
            exe_path=riot_exe,
            source="riot",
            install_dir=install_dir,
        )
        rec["launch_args"] = args
        rec["riot_product"] = prod
        if watch_exe:
            rec["watch_exe"] = watch_exe
        enrich_new_game_record(rec, riot_client_override=riot_exe, programdata_dir=pdir)
        if not is_duplicate_game(records, rec["exe_path"], launch_args=rec["launch_args"], riot_product=prod):
            rec["_platform_tag"] = "Riot Games"
            records.append(rec)
    return records


def parse_xbox_gaming_root(raw_bytes: bytes, drive_root: str) -> str:
    """Parse a Windows .GamingRoot marker file (RGBX header + UTF-16LE folder path) into an install root path."""
    if not raw_bytes or len(raw_bytes) < 10:
        return ""
    body = raw_bytes[8:] if raw_bytes.startswith(b"RGBX") else raw_bytes
    try:
        decoded = body.decode("utf-16-le", errors="ignore")
    except Exception:
        return ""
    cleaned = decoded.replace("\x00", "").strip().strip("\\/")
    if not cleaned:
        return ""
    return os.path.normpath(os.path.join(drive_root, cleaned))


def parse_xbox_game_manifest(xml_text: str) -> dict:
    """Extract display name, executable relative path, identity name, and app id from MicrosoftGame.config or AppxManifest.xml."""
    out = {"name": "", "executable": "", "identity_name": "", "app_id": ""}
    if not xml_text:
        return out
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return out

    def _local(tag: str) -> str:
        return tag.split("}", 1)[-1] if "}" in tag else tag

    for elem in root.iter():
        ltag = _local(elem.tag)
        if ltag == "Identity":
            if not out["identity_name"]:
                out["identity_name"] = (elem.attrib.get("Name") or "").strip()
        elif ltag == "ShellVisuals":
            dn = (elem.attrib.get("DefaultDisplayName") or "").strip()
            if dn and not dn.lower().startswith("ms-resource:"):
                out["name"] = dn
        elif ltag == "DisplayName" and not out["name"]:
            dn = (elem.text or "").strip()
            if dn and not dn.lower().startswith("ms-resource:"):
                out["name"] = dn
        elif ltag == "Executable" and not out["executable"]:
            ex = (elem.attrib.get("Name") or "").strip()
            if ex:
                out["executable"] = ex
            aid = (elem.attrib.get("Id") or "").strip()
            if aid and not out["app_id"]:
                out["app_id"] = aid
        elif ltag == "Application":
            aid = (elem.attrib.get("Id") or "").strip()
            if aid and not out["app_id"]:
                out["app_id"] = aid
            ex = (elem.attrib.get("Executable") or "").strip()
            if ex and not out["executable"]:
                out["executable"] = ex
    return out


def _get_windows_appx_family_map() -> dict:
    """Query {IdentityName_lower: PackageFamilyName} once via PowerShell on Windows for Xbox shell:AppsFolder URIs."""
    if sys.platform != "win32":
        return {}
    try:
        out = subprocess.check_output(
            [
                "powershell", "-NoProfile", "-Command",
                "Get-AppxPackage | Select-Object Name,PackageFamilyName | ConvertTo-Json -Compress",
            ],
            text=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
            timeout=6,
        ).strip()
        if not out:
            return {}
        rows = json.loads(out)
        if isinstance(rows, dict):
            rows = [rows]
        return {
            str(r.get("Name") or "").strip().lower(): str(r.get("PackageFamilyName") or "").strip()
            for r in rows
            if r.get("Name") and r.get("PackageFamilyName")
        }
    except Exception:
        return {}


def _discover_xbox_roots() -> list:
    roots = []
    seen = set()
    if sys.platform != "win32":
        return roots
    for drv_letter in "CDEFGHIJKLMNOPQRSTUVWXYZ":
        drv = f"{drv_letter}:\\"
        if not os.path.isdir(drv):
            continue
        gr = Path(drv) / ".GamingRoot"
        if gr.is_file():
            try:
                parsed_root = parse_xbox_gaming_root(gr.read_bytes(), drv)
                if parsed_root and os.path.isdir(parsed_root):
                    k = norm_path_key(parsed_root)
                    if k not in seen:
                        seen.add(k)
                        roots.append(Path(parsed_root))
            except OSError:
                pass
        default_xb = Path(drv) / "XboxGames"
        if default_xb.is_dir():
            k = norm_path_key(str(default_xb))
            if k not in seen:
                seen.add(k)
                roots.append(default_xb)
    return roots


def scan_xbox_games(xbox_roots: list = None, appx_family_map: dict = None) -> list:
    """Scan installed Xbox / Microsoft Store PC games from .GamingRoot / XboxGames folders."""
    roots = [Path(r) for r in xbox_roots] if xbox_roots is not None else _discover_xbox_roots()
    if not roots:
        return []
    pfn_map = (
        {k.lower(): v for k, v in appx_family_map.items()}
        if appx_family_map is not None
        else _get_windows_appx_family_map()
    )
    records = []
    for root in roots:
        if not root.is_dir():
            continue
        try:
            game_dirs = sorted(root.iterdir(), key=lambda p: p.name.lower())
        except OSError:
            continue
        for gdir in game_dirs:
            if not gdir.is_dir():
                continue
            content_dir = gdir / "Content" if (gdir / "Content").is_dir() else gdir
            meta = {"name": "", "executable": "", "identity_name": "", "app_id": ""}
            for mf_name in ("MicrosoftGame.config", "AppxManifest.xml"):
                mf = content_dir / mf_name
                if mf.is_file():
                    try:
                        parsed = parse_xbox_game_manifest(mf.read_text(encoding="utf-8", errors="ignore"))
                        for k, v in parsed.items():
                            if v and not meta[k]:
                                meta[k] = v
                    except OSError:
                        pass
            if not meta["executable"] and not meta["identity_name"]:
                continue
            exe_path = ""
            if meta["executable"]:
                cand = content_dir / Path(meta["executable"].replace("\\", "/"))
                if cand.is_file():
                    exe_path = os.path.normpath(str(cand))
            if not exe_path:
                exe_path = find_main_exe(content_dir)

            pfn = pfn_map.get(meta["identity_name"].lower(), "") if meta["identity_name"] else ""
            launch_uri = f"shell:AppsFolder\\{pfn}!{meta['app_id'] or 'App'}" if pfn else ""
            if not launch_uri and not exe_path:
                continue

            rec = make_game_record(
                name=meta["name"] or gdir.name,
                exe_path=exe_path,
                source="xbox",
                install_dir=str(content_dir),
            )
            if launch_uri:
                rec["launch_uri"] = launch_uri
            if exe_path:
                rec["watch_exe"] = os.path.basename(exe_path)
            enrich_new_game_record(rec)
            if not is_duplicate_game(records, rec["exe_path"], launch_uri=rec["launch_uri"]):
                rec["_platform_tag"] = "Xbox"
                records.append(rec)
    return records


def _read_ubisoft_registry_entries() -> list:
    r"""Enumerate installed Ubisoft Connect games from HKLM\SOFTWARE\(WOW6432Node\)Ubisoft\Launcher\Installs."""
    out = []
    if winreg is None:
        return out
    seen_ids = set()
    for sub in (r"SOFTWARE\WOW6432Node\Ubisoft\Launcher\Installs", r"SOFTWARE\Ubisoft\Launcher\Installs"):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, sub, 0, winreg.KEY_READ) as root_k:
                idx = 0
                while True:
                    try:
                        uid = winreg.EnumKey(root_k, idx)
                        idx += 1
                    except OSError:
                        break
                    if uid in seen_ids:
                        continue
                    try:
                        with winreg.OpenKey(root_k, uid, 0, winreg.KEY_READ) as gk:
                            idir, _ = winreg.QueryValueEx(gk, "InstallDir")
                        idir_s = str(idir or "").strip().strip('"')
                        if idir_s:
                            seen_ids.add(uid)
                            out.append({"install_id": uid, "install_dir": idir_s, "name": ""})
                    except OSError:
                        continue
        except OSError:
            continue
    return out


def scan_ubisoft_games(reg_entries: list = None) -> list:
    """Scan installed Ubisoft Connect PC games from local Windows Registry entries (zero login)."""
    entries = list(reg_entries) if reg_entries is not None else _read_ubisoft_registry_entries()
    records = []
    for row in entries:
        uid = str(row.get("install_id") or "").strip()
        idir = os.path.normpath(str(row.get("install_dir") or "").strip().strip('"'))
        if not idir or not os.path.isdir(idir):
            continue
        exe_p = find_main_exe(Path(idir))
        name = (row.get("name") or "").strip() or Path(idir).name
        if not name:
            continue
        rec = make_game_record(name=name, exe_path=exe_p, source="ubisoft", install_dir=idir)
        if uid.isdigit():
            rec["launch_uri"] = f"uplay://launch/{uid}/0"
        if exe_p:
            rec["watch_exe"] = os.path.basename(exe_p)
        enrich_new_game_record(rec)
        if not is_duplicate_game(records, rec["exe_path"], launch_uri=rec["launch_uri"]):
            rec["_platform_tag"] = "Ubisoft"
            records.append(rec)
    return records


def _read_ea_registry_entries() -> list:
    r"""Enumerate installed EA App / Origin games from HKLM\SOFTWARE\(WOW6432Node\)EA Games & Uninstall keys."""
    out = []
    if winreg is None:
        return out
    seen_dirs = set()
    for sub in (r"SOFTWARE\WOW6432Node\EA Games", r"SOFTWARE\EA Games", r"SOFTWARE\WOW6432Node\Origin Games", r"SOFTWARE\Origin Games"):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, sub, 0, winreg.KEY_READ) as root_k:
                idx = 0
                while True:
                    try:
                        gkey = winreg.EnumKey(root_k, idx)
                        idx += 1
                    except OSError:
                        break
                    try:
                        with winreg.OpenKey(root_k, gkey, 0, winreg.KEY_READ) as gk:
                            idir = ""
                            dname = gkey
                            for vname in ("Install Dir", "InstallLocation", "InstallDir"):
                                try:
                                    v, _ = winreg.QueryValueEx(gk, vname)
                                    if v:
                                        idir = str(v).strip().strip('"')
                                        break
                                except OSError:
                                    pass
                            try:
                                dn, _ = winreg.QueryValueEx(gk, "DisplayName")
                                if dn:
                                    dname = str(dn).strip()
                            except OSError:
                                pass
                            if idir:
                                dk = norm_path_key(idir)
                                if dk and dk not in seen_dirs:
                                    seen_dirs.add(dk)
                                    out.append({"name": dname, "install_dir": idir})
                    except OSError:
                        continue
        except OSError:
            continue
    return out


def scan_ea_games(reg_entries: list = None) -> list:
    """Scan installed EA App / Origin games from local Windows Registry entries (zero login)."""
    entries = list(reg_entries) if reg_entries is not None else _read_ea_registry_entries()
    records = []
    for row in entries:
        idir = os.path.normpath(str(row.get("install_dir") or "").strip().strip('"'))
        if not idir or not os.path.isdir(idir):
            continue
        exe_p = find_main_exe(Path(idir))
        if not exe_p or not os.path.isfile(exe_p):
            continue
        name = (row.get("name") or "").strip() or Path(idir).name
        if "ea app" in name.lower() or name.lower() == "origin":
            continue
        rec = make_game_record(name=name, exe_path=exe_p, source="ea", install_dir=idir)
        rec["watch_exe"] = os.path.basename(exe_p)
        enrich_new_game_record(rec)
        if not is_duplicate_game(records, rec["exe_path"]):
            rec["_platform_tag"] = "EA App"
            records.append(rec)
    return records


def _read_battlenet_uninstall_entries() -> list:
    """Enumerate installed Battle.net / Blizzard games from Windows Uninstall Registry entries."""
    out = []
    if winreg is None:
        return out
    seen_dirs = set()
    for hive, sub in (
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
    ):
        try:
            with winreg.OpenKey(hive, sub, 0, winreg.KEY_READ) as root_k:
                idx = 0
                while True:
                    try:
                        kname = winreg.EnumKey(root_k, idx)
                        idx += 1
                    except OSError:
                        break
                    try:
                        with winreg.OpenKey(root_k, kname, 0, winreg.KEY_READ) as gk:
                            pub = ""
                            dname = ""
                            iloc = ""
                            unins = ""
                            for rn, attr in (("Publisher", "pub"), ("DisplayName", "dname"), ("InstallLocation", "iloc"), ("UninstallString", "unins")):
                                try:
                                    v, _ = winreg.QueryValueEx(gk, rn)
                                    val_s = str(v or "").strip()
                                    if attr == "pub": pub = val_s
                                    elif attr == "dname": dname = val_s
                                    elif attr == "iloc": iloc = val_s.strip('"')
                                    elif attr == "unins": unins = val_s
                                except OSError:
                                    pass
                            is_bnet = ("blizzard" in pub.lower()) or ("battle.net" in unins.lower() and "--uid=" in unins.lower())
                            if not is_bnet or not iloc or not dname or dname.lower() == "battle.net":
                                continue
                            uid_m = re.search(r"--uid=([a-zA-Z0-9_]+)", unins)
                            dk = norm_path_key(iloc)
                            if dk and dk not in seen_dirs:
                                seen_dirs.add(dk)
                                out.append({
                                    "name": dname,
                                    "install_dir": iloc,
                                    "product_code": uid_m.group(1) if uid_m else "",
                                })
                    except OSError:
                        continue
        except OSError:
            continue
    return out


def scan_battlenet_games(uninstall_entries: list = None) -> list:
    """Scan installed Battle.net / Blizzard PC games from local Registry entries (zero login)."""
    entries = list(uninstall_entries) if uninstall_entries is not None else _read_battlenet_uninstall_entries()
    records = []
    for row in entries:
        idir = os.path.normpath(str(row.get("install_dir") or "").strip().strip('"'))
        if not idir or not os.path.isdir(idir):
            continue
        exe_p = find_main_exe(Path(idir))
        if not exe_p or not os.path.isfile(exe_p):
            continue
        name = (row.get("name") or "").strip() or Path(idir).name
        if name.lower() == "battle.net":
            continue
        rec = make_game_record(name=name, exe_path=exe_p, source="battlenet", install_dir=idir)
        pcode = str(row.get("product_code") or "").strip()
        if pcode:
            rec["launch_uri"] = f"battlenet://{pcode}"
        rec["watch_exe"] = os.path.basename(exe_p)
        enrich_new_game_record(rec)
        if not is_duplicate_game(records, rec["exe_path"], launch_uri=rec["launch_uri"]):
            rec["_platform_tag"] = "Battle.net"
            records.append(rec)
    return records


def scan_all_storefront_games(
    stores=("epic", "gog", "riot", "xbox", "ubisoft", "ea", "battlenet"),
    epic_manifests_dir: Path = None,
    epic_v2_jsonl: Path = None,
    gog_reg_entries: list = None,
    riot_programdata_dir: Path = None,
    riot_client_override: str = "",
    xbox_roots: list = None,
    xbox_appx_map: dict = None,
    ubisoft_reg_entries: list = None,
    ea_reg_entries: list = None,
    battlenet_entries: list = None,
) -> list:
    """Run all selected native zero-login storefront scanners and return a deduplicated list of game records."""
    wanted = {s.lower() for s in (stores or ())}
    combined = []

    def _extend_unique(items: list):
        for rec in items:
            if not is_duplicate_game(
                combined,
                rec.get("exe_path", ""),
                rec.get("steam_appid"),
                launch_args=rec.get("launch_args", ""),
                launch_uri=rec.get("launch_uri", ""),
                riot_product=rec.get("riot_product", ""),
            ):
                combined.append(rec)

    if "epic" in wanted:
        _extend_unique(scan_epic_games(manifests_dir=epic_manifests_dir, v2_jsonl_path=epic_v2_jsonl))
    if "gog" in wanted:
        _extend_unique(scan_gog_games(reg_entries=gog_reg_entries))
    if "riot" in wanted:
        _extend_unique(scan_riot_games(programdata_dir=riot_programdata_dir, riot_client_override=riot_client_override))
    if "xbox" in wanted:
        _extend_unique(scan_xbox_games(xbox_roots=xbox_roots, appx_family_map=xbox_appx_map))
    if "ubisoft" in wanted:
        _extend_unique(scan_ubisoft_games(reg_entries=ubisoft_reg_entries))
    if "ea" in wanted:
        _extend_unique(scan_ea_games(reg_entries=ea_reg_entries))
    if "battlenet" in wanted:
        _extend_unique(scan_battlenet_games(uninstall_entries=battlenet_entries))
    return combined


# =============================================================================
# Steam Historical Playtime Importer (localconfig.vdf)
# =============================================================================


def parse_steam_localconfig_playtime(vdf_text: str) -> dict:
    """Parse Steam userdata/<id>/config/localconfig.vdf to extract {appid: {'playtime_sec', 'last_played'}}."""
    if not vdf_text:
        return {}
    tokens = re.findall(r'"([^"]*)"|(\{)|(\})', vdf_text)
    stack = []
    pending_key = None
    out = {}
    apps_depth = None
    cur_appid = ""
    cur_pt_sec = 0
    cur_last = 0

    for qstr, lbrace, rbrace in tokens:
        if lbrace:
            blk_name = (pending_key or "").strip()
            stack.append(blk_name)
            depth = len(stack)
            if apps_depth is None and blk_name.lower() == "apps":
                # Guard: localconfig.vdf nests Software -> Valve -> Steam -> apps
                if any(s.lower() == "steam" for s in stack[:-1]):
                    apps_depth = depth
            elif apps_depth is not None and depth == apps_depth + 1 and blk_name.isdigit():
                cur_appid = blk_name
                cur_pt_sec = 0
                cur_last = 0
            pending_key = None
        elif rbrace:
            depth = len(stack)
            if apps_depth is not None and depth == apps_depth + 1 and cur_appid:
                if cur_pt_sec > 0 or cur_last > 0:
                    prev = out.get(cur_appid)
                    if prev is None:
                        out[cur_appid] = {"playtime_sec": cur_pt_sec, "last_played": cur_last}
                    else:
                        prev["playtime_sec"] = max(prev["playtime_sec"], cur_pt_sec)
                        prev["last_played"] = max(prev["last_played"], cur_last)
                cur_appid = ""
                cur_pt_sec = 0
                cur_last = 0
            elif apps_depth is not None and depth == apps_depth:
                apps_depth = None
            if stack:
                stack.pop()
            pending_key = None
        else:
            if apps_depth is not None and len(stack) == apps_depth + 1 and cur_appid:
                if pending_key is None:
                    pending_key = qstr
                else:
                    kl = pending_key.lower()
                    val_s = qstr.strip()
                    if kl == "playtime" and val_s.isdigit():
                        cur_pt_sec = max(cur_pt_sec, int(val_s) * 60)
                    elif kl == "lastplayed" and val_s.isdigit():
                        cur_last = max(cur_last, int(val_s))
                    pending_key = None
            else:
                pending_key = qstr
    return out


def read_steam_local_playtimes(steam_dir: Path = None) -> dict:
    """Read and merge Steam historical playtime from all local userdata/*/config/localconfig.vdf files."""
    sdir = steam_dir if steam_dir is not None else get_steam_path()
    if not sdir:
        return {}
    udir = Path(sdir) / "userdata"
    if not udir.is_dir():
        return {}
    merged = {}
    try:
        for cfg in udir.glob("*/config/localconfig.vdf"):
            try:
                parsed = parse_steam_localconfig_playtime(cfg.read_text(encoding="utf-8", errors="ignore"))
            except OSError:
                continue
            for appid, info in parsed.items():
                prev = merged.get(appid)
                if prev is None:
                    merged[appid] = dict(info)
                else:
                    prev["playtime_sec"] = max(prev["playtime_sec"], info["playtime_sec"])
                    prev["last_played"] = max(prev["last_played"], info["last_played"])
    except OSError:
        pass
    return merged


def apply_steam_playtime_map(games: list, playtime_map: dict) -> int:
    """Apply Steam historical playtime & last_played to matching Steam games without lowering local values."""
    if not games or not playtime_map:
        return 0
    updated = 0
    for g in games:
        sid = str(g.get("steam_appid") or "").strip()
        if not sid or sid not in playtime_map:
            continue
        info = playtime_map[sid]
        changed = False
        st_sec = int(info.get("playtime_sec") or 0)
        if st_sec > int(g.get("playtime_sec") or 0):
            g["playtime_sec"] = st_sec
            changed = True
        st_lp = int(info.get("last_played") or 0)
        if st_lp > int(g.get("last_played") or 0):
            g["last_played"] = st_lp
            changed = True
        if changed:
            updated += 1
    return updated


# =============================================================================
# 1-Click Library Backup & Restore (.zip) + Per-Game Save Folder Backups
# =============================================================================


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
    save_dir = (game.get("save_dir") or "").strip() if isinstance(game, dict) else ""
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


def find_missing_games(games: list, steam_libs: list = None) -> list:
    """Return all games whose executable or install folder is currently missing on disk."""
    if not games:
        return []
    return [g for g in games if is_game_missing(g, steam_libs=steam_libs)]

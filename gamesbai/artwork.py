"""Artwork utilities: persistent disk thumbnail cache, image validation, dominant color, and Visual Cover Picker search."""
import hashlib
import json
import math
import os
import re
import struct
import threading
import urllib.parse
from pathlib import Path

from .constants import (
    APP_NAME,
    APP_VERSION,
    MAX_IMAGE_DOWNLOAD_MB,
    SGDB_API_BASE,
    THUMB_CACHE_DIR,
)
from .win32_api import get_steam_path, norm_path_key


class _HttpKeepAlivePool:
    """Thread-local HTTP/HTTPS keep-alive connection pool for fast SteamGridDB & Steam CDN fetches."""

    def __init__(self, max_conns_per_thread: int = 6):
        self._local = threading.local()
        self._max_conns = max(2, int(max_conns_per_thread))
        self._ssl_ctx = None
        self._all_lock = threading.Lock()
        self._all_conns = []

    def _get_ssl_ctx(self):
        ctx = self._ssl_ctx
        if ctx is not None:
            return ctx
        with self._all_lock:
            if self._ssl_ctx is None:
                import ssl
                self._ssl_ctx = ssl.create_default_context()
            return self._ssl_ctx

    def _thread_map(self) -> dict:
        m = getattr(self._local, "conns", None)
        if m is None:
            m = {}
            self._local.conns = m
        return m

    def _get_conn(self, scheme: str, host: str, port: int, timeout: float):
        cmap = self._thread_map()
        key = (scheme, host.lower(), int(port))
        conn = cmap.get(key)
        if conn is not None:
            cmap[key] = cmap.pop(key)
            conn.timeout = timeout
            return conn
        if len(cmap) >= self._max_conns:
            lru_key = next(iter(cmap))
            old_c = cmap.pop(lru_key)
            try:
                old_c.close()
            except Exception:
                pass
            with self._all_lock:
                try:
                    self._all_conns.remove(old_c)
                except ValueError:
                    pass
        import http.client
        if scheme == "https":
            conn = http.client.HTTPSConnection(host, port, timeout=timeout, context=self._get_ssl_ctx())
        else:
            conn = http.client.HTTPConnection(host, port, timeout=timeout)
        cmap[key] = conn
        trimmed = ()
        with self._all_lock:
            self._all_conns.append(conn)
            if len(self._all_conns) > 64:
                trimmed = tuple(self._all_conns[:-64])
                self._all_conns = self._all_conns[-64:]
        for tc in trimmed:
            try:
                tc.close()
            except Exception:
                pass
        return conn

    def _drop_conn(self, scheme: str, host: str, port: int):
        cmap = self._thread_map()
        conn = cmap.pop((scheme, host.lower(), int(port)), None)
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
            with self._all_lock:
                try:
                    self._all_conns.remove(conn)
                except ValueError:
                    pass

    def get(self, url: str, headers: dict = None, timeout: float = 10.0, max_bytes: int = 0, max_redirects: int = 5) -> tuple:
        """Perform a GET with persistent keep-alive connections and redirect support.
        Returns (status_code, headers_dict_lower, body_bytes).
        """
        import http.client
        cur_url = str(url or "").strip()
        req_headers = dict(headers or {})
        req_headers.setdefault("Connection", "keep-alive")
        lim = int(max_bytes or 0)

        for _hop in range(max_redirects + 1):
            parsed = urllib.parse.urlparse(cur_url)
            scheme = (parsed.scheme or "https").lower()
            host = parsed.hostname or ""
            if not host or scheme not in ("http", "https"):
                raise ValueError("Unsupported URL scheme or host.")
            port = parsed.port or (443 if scheme == "https" else 80)
            path_q = parsed.path or "/"
            if parsed.query:
                path_q += "?" + parsed.query

            last_exc = None
            for attempt in range(2):
                conn = self._get_conn(scheme, host, port, timeout)
                try:
                    conn.request("GET", path_q, headers=req_headers)
                    resp = conn.getresponse()
                    status = int(resp.status)
                    resp_hdrs = {k.lower(): v for k, v in resp.getheaders()}
                    if status in (301, 302, 303, 307, 308) and resp_hdrs.get("location"):
                        try:
                            resp.read(4096)
                        except Exception:
                            self._drop_conn(scheme, host, port)
                        cur_url = urllib.parse.urljoin(cur_url, resp_hdrs["location"])
                        break
                    cl_s = (resp_hdrs.get("content-length") or "").strip()
                    if lim > 0 and cl_s.isdigit() and int(cl_s) > lim:
                        self._drop_conn(scheme, host, port)
                        raise ValueError(f"Response exceeds {lim // (1024 * 1024) or 1} MB limit.")
                    chunks = []
                    total = 0
                    while True:
                        chunk = resp.read(65536)
                        if not chunk:
                            break
                        total += len(chunk)
                        if lim > 0 and total > lim:
                            self._drop_conn(scheme, host, port)
                            raise ValueError(f"Response exceeds {lim // (1024 * 1024) or 1} MB limit.")
                        chunks.append(chunk)
                    if resp.will_close or (resp_hdrs.get("connection") or "").lower() == "close":
                        self._drop_conn(scheme, host, port)
                    return status, resp_hdrs, b"".join(chunks)
                except ValueError:
                    raise
                except (http.client.HTTPException, OSError) as exc:
                    self._drop_conn(scheme, host, port)
                    last_exc = exc
                    if attempt == 0:
                        continue
                    raise
            else:
                if last_exc is not None:
                    raise last_exc
        raise RuntimeError("Too many HTTP redirects.")

    def close_all(self):
        with self._all_lock:
            conns = list(self._all_conns)
            self._all_conns.clear()
        for c in conns:
            try:
                c.close()
            except Exception:
                pass
        cmap = getattr(self._local, "conns", None)
        if isinstance(cmap, dict):
            cmap.clear()


_HTTP_KEEPALIVE_POOL = _HttpKeepAlivePool()


def http_pool_get(url: str, headers: dict = None, timeout: float = 10.0, max_bytes: int = 0) -> tuple:
    """Issue a keep-alive HTTP/HTTPS GET request via the shared connection pool."""
    return _HTTP_KEEPALIVE_POOL.get(url, headers=headers, timeout=timeout, max_bytes=max_bytes)


def close_http_pool():
    """Close idle pooled keep-alive sockets (called on app shutdown/tray trim)."""
    _HTTP_KEEPALIVE_POOL.close_all()


_RE_ART_TM = re.compile(r"[™®©]")
_RE_ART_NON_ALNUM = re.compile(r"[^a-zA-Z0-9]+")
_RE_ART_MULTI_SPACE = re.compile(r"\s+")
_RE_SGDB_CLEAN = re.compile(r"[^\w\s\-'&:]")


def _norm_title_simple(name: str) -> str:
    cleaned = _RE_ART_TM.sub("", (name or ""))
    cleaned = _RE_ART_NON_ALNUM.sub(" ", cleaned).strip().lower()
    return _RE_ART_MULTI_SPACE.sub(" ", cleaned)


def thumb_cache_path(
    cover_path: str,
    mtime_ns: int,
    target_w: int,
    target_h: int,
    is_missing: bool = False,
    cache_dir: Path = THUMB_CACHE_DIR,
    dpr: float = 1.0,
    baked: bool = False,
) -> Path:
    """Return deterministic persistent disk thumbnail cache path keyed by source path, mtime_ns, dimensions, DPR, baked style, and missing flag."""
    nk = norm_path_key(cover_path or "")
    path_tag = hashlib.sha1(nk.encode("utf-8", errors="ignore")).hexdigest()[:10]
    dpr_q = int(round(max(1.0, min(4.0, float(dpr or 1.0))) * 100))
    sig = f"{nk}|{int(mtime_ns)}|{int(target_w)}x{int(target_h)}|{1 if is_missing else 0}|d{dpr_q}|b{1 if baked else 0}"
    full_tag = hashlib.sha1(sig.encode("utf-8", errors="ignore")).hexdigest()[:16]
    return Path(cache_dir) / f"th_{path_tag}_{full_tag}.png"


def evict_disk_thumb_cache(cover_path: str, cache_dir: Path = THUMB_CACHE_DIR) -> int:
    """Remove persisted thumbnail files belonging to `cover_path`."""
    cdir = Path(cache_dir)
    if not cover_path or not cdir.is_dir():
        return 0
    nk = norm_path_key(cover_path)
    path_tag = hashlib.sha1(nk.encode("utf-8", errors="ignore")).hexdigest()[:10]
    removed = 0
    try:
        for item in cdir.glob(f"th_{path_tag}_*.png"):
            try:
                item.unlink()
                removed += 1
            except OSError:
                pass
    except OSError:
        pass
    return removed


def prune_thumb_cache(
    cache_dir: Path = THUMB_CACHE_DIR,
    max_files: int = 400,
    max_bytes: int = 64 * 1024 * 1024,
) -> int:
    """LRU-prune oldest disk thumbnails when count or total bytes exceed bounds."""
    cdir = Path(cache_dir)
    if not cdir.is_dir():
        return 0
    entries = []
    total_b = 0
    try:
        with os.scandir(cdir) as it:
            for ent in it:
                if ent.is_file(follow_symlinks=False) and ent.name.startswith("th_") and ent.name.endswith(".png"):
                    try:
                        st = ent.stat(follow_symlinks=False)
                        entries.append((st.st_mtime_ns, st.st_size, ent.path))
                        total_b += st.st_size
                    except OSError:
                        continue
    except OSError:
        return 0
    if len(entries) <= max_files and total_b <= max_bytes:
        return 0
    entries.sort(key=lambda x: x[0])  # Oldest first
    removed = 0
    count = len(entries)
    for _mt, sz, ep in entries:
        if count <= max_files and total_b <= max_bytes:
            break
        try:
            os.unlink(ep)
            removed += 1
            count -= 1
            total_b -= sz
        except OSError:
            continue
    return removed


_ANIM_IMAGE_CACHE = {}
_ANIM_IMAGE_LOCK = threading.Lock()


def clear_anim_image_cache():
    """Clear memoized animated-image header inspection results."""
    with _ANIM_IMAGE_LOCK:
        _ANIM_IMAGE_CACHE.clear()


def _detect_animated_header(head: bytes) -> bool:
    if len(head) < 16:
        return False
    if head.startswith((b"GIF87a", b"GIF89a")):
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


def is_animated_image_file(file_path: str) -> bool:
    """Fast memoized header check for animated GIF, animated WebP (ANIM chunk), or APNG (acTL chunk)."""
    if not file_path:
        return False
    low = file_path.lower()
    if not low.endswith((".gif", ".webp", ".png", ".apng")):
        return False
    try:
        st = os.stat(file_path)
    except OSError:
        return False
    if st.st_size < 16:
        return False
    ckey = (file_path, st.st_mtime_ns, st.st_size)
    with _ANIM_IMAGE_LOCK:
        hit = _ANIM_IMAGE_CACHE.get(ckey)
        if hit is not None:
            _ANIM_IMAGE_CACHE[ckey] = _ANIM_IMAGE_CACHE.pop(ckey)
            return hit
    try:
        with open(file_path, "rb") as fh:
            head = fh.read(65536)
    except OSError:
        return False
    res = _detect_animated_header(head)
    with _ANIM_IMAGE_LOCK:
        if len(_ANIM_IMAGE_CACHE) >= 512:
            _ANIM_IMAGE_CACHE.pop(next(iter(_ANIM_IMAGE_CACHE)))
        _ANIM_IMAGE_CACHE[ckey] = res
    return res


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
    hdrs = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept": "image/*,*/*;q=0.8",
    }
    try:
        status, _rh, raw = http_pool_get(cleaned, headers=hdrs, timeout=timeout, max_bytes=limit_bytes)
    except ValueError:
        raise ValueError(f"Image is larger than {limit_mb} MB.")
    if status >= 400:
        import urllib.error
        raise urllib.error.HTTPError(cleaned, status, f"HTTP {status}", None, None)
    ext = detect_image_extension(raw)
    if not ext:
        raise ValueError("The link did not return a valid image (PNG, JPG, WebP, GIF, BMP, or ICO).")
    return raw, ext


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
    clean = _RE_ART_MULTI_SPACE.sub(" ", _RE_ART_TM.sub("", (game_name or "")).strip())
    if len(clean) < 2:
        return None
    q = urllib.parse.quote(clean)
    sep = "&" if "?" in search_base_url else "?"
    url = f"{search_base_url}{sep}term={q}&l=english&cc=US"
    try:
        status, _rh, raw = http_pool_get(
            url,
            headers={
                "User-Agent": f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) {APP_NAME}/{APP_VERSION}",
                "Accept": "application/json",
            },
            timeout=timeout,
            max_bytes=256 * 1024,
        )
        if status >= 400:
            return None
        payload = json.loads(raw.decode("utf-8", errors="ignore"))
    except Exception:
        return None
    items = payload.get("items") if isinstance(payload, dict) else None
    if not items:
        return None
    target_norm = _norm_title_simple(clean)
    best_id = None
    best_score = -1
    for item in items[:8]:
        aid = item.get("id")
        iname = str(item.get("name") or "").strip()
        if not aid or not iname:
            continue
        inorm = _norm_title_simple(iname)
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


def sgdb_api_get(endpoint: str, api_key: str, base_url: str = SGDB_API_BASE, timeout: int = 10) -> dict:
    key = (api_key or "").strip()
    if not key:
        raise ValueError("SteamGridDB API key is empty.")
    url = f"{base_url.rstrip('/')}/{endpoint.lstrip('/')}"
    status, _rh, raw = http_pool_get(
        url,
        headers={
            "Authorization": f"Bearer {key}",
            "User-Agent": f"{APP_NAME}/{APP_VERSION}",
            "Accept": "application/json",
        },
        timeout=timeout,
        max_bytes=2 * 1024 * 1024,
    )
    if status >= 400:
        import urllib.error
        raise urllib.error.HTTPError(url, status, f"HTTP {status}", None, None)
    payload = json.loads(raw.decode("utf-8", errors="ignore"))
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

    clean = _RE_SGDB_CLEAN.sub(" ", (name or "")).strip()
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



def search_cover_candidates(
    query_or_game,
    sgdb_api_key: str = "",
    steam_appid=None,
    search_base_url: str = "https://store.steampowered.com/api/storesearch/",
    sgdb_base_url: str = SGDB_API_BASE,
    cdn_bases: tuple = None,
    limit: int = 9,
    timeout: int = 8,
) -> list:
    """Return up to `limit` deduplicated cover art candidates for the Visual Cover Picker.
    Combines SteamGridDB v2 grids (animated + static portrait) when an API key is provided
    with zero-API-key Steam Store portrait/header artwork candidates.
    """
    if isinstance(query_or_game, dict):
        query = str(query_or_game.get("name") or "").strip()
        if steam_appid is None:
            steam_appid = query_or_game.get("steam_appid")
        known_sgdb_id = query_or_game.get("sgdb_id")
    else:
        query = str(query_or_game or "").strip()
        known_sgdb_id = None

    max_n = max(1, min(18, int(limit or 9)))
    results = []
    seen_urls = set()

    def _push(url: str, thumb_url: str, source: str, label: str, animated: bool = False, w: int = 0, h: int = 0):
        u = (url or "").strip()
        if not u.startswith(("http://", "https://")) or u in seen_urls or len(results) >= max_n:
            return
        seen_urls.add(u)
        tu = (thumb_url or "").strip()
        results.append({
            "url": u,
            "thumb_url": tu if tu.startswith(("http://", "https://")) else u,
            "source": source,
            "label": label,
            "animated": bool(animated),
            "width": int(w or 0),
            "height": int(h or 0),
        })

    # 1) SteamGridDB v2 animated + static portrait grids (when API key is set)
    key = (sgdb_api_key or "").strip()
    if key and (query or steam_appid or known_sgdb_id):
        try:
            sg_id = known_sgdb_id
            if not sg_id:
                sg_id = sgdb_find_game_id(query, key, steam_appid=steam_appid, base_url=sgdb_base_url, timeout=timeout)
            if sg_id:
                for ep, is_anim_ep in (
                    (f"grids/game/{int(sg_id)}?dimensions=600x900&types=animated", True),
                    (f"grids/game/{int(sg_id)}?dimensions=600x900&types=static", False),
                    (f"grids/game/{int(sg_id)}?types=static,animated", False),
                ):
                    if len(results) >= max_n:
                        break
                    try:
                        res = sgdb_api_get(ep, key, base_url=sgdb_base_url, timeout=timeout)
                        for row in (res.get("data") or [])[:6]:
                            u = row.get("url") or ""
                            tu = row.get("thumb") or u
                            mime = str(row.get("mime") or "").lower()
                            low_u = u.lower()
                            anim_flag = bool(
                                is_anim_ep
                                or row.get("animated")
                                or low_u.endswith((".gif", ".apng"))
                                or ("animated" in ep and ("webp" in mime or low_u.endswith(".webp")))
                            )
                            w = int(row.get("width") or 0)
                            h = int(row.get("height") or 0)
                            dim_lbl = f"{w}x{h}" if (w and h) else "Grid"
                            _push(u, tu, "SteamGridDB", dim_lbl, animated=anim_flag, w=w, h=h)
                    except Exception:
                        continue
        except Exception:
            pass

    # 2) Steam CDN candidates (known AppID first, then Steam Store Search matches — zero API key)
    app_entries = []
    seen_appids = set()
    if steam_appid:
        sid = str(steam_appid).strip()
        if sid:
            seen_appids.add(sid)
            app_entries.append((sid, query or f"App {sid}"))

    clean_q = _RE_ART_MULTI_SPACE.sub(" ", _RE_ART_TM.sub("", query).strip())
    if len(clean_q) >= 2 and len(results) < max_n:
        try:
            q_enc = urllib.parse.quote(clean_q)
            sep = "&" if "?" in search_base_url else "?"
            s_url = f"{search_base_url}{sep}term={q_enc}&l=english&cc=US"
            status_s, _rh_s, raw_s = http_pool_get(
                s_url,
                headers={
                    "User-Agent": f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) {APP_NAME}/{APP_VERSION}",
                    "Accept": "application/json",
                },
                timeout=timeout,
                max_bytes=256 * 1024,
            )
            payload = json.loads(raw_s.decode("utf-8", errors="ignore")) if status_s < 400 else {}
            for item in (payload.get("items") or [])[:6]:
                aid = str(item.get("id") or "").strip()
                iname = str(item.get("name") or "").strip()
                if aid and aid not in seen_appids:
                    seen_appids.add(aid)
                    app_entries.append((aid, iname or f"App {aid}"))
        except Exception:
            pass

    for aid, title in app_entries:
        if len(results) >= max_n:
            break
        bases = cdn_bases if cdn_bases is not None else (
            f"https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/{aid}",
        )
        b0 = bases[0].rstrip("/")
        short_t = title[:24]
        _push(f"{b0}/library_600x900_2x.jpg", f"{b0}/library_600x900.jpg", "Steam", f"{short_t} (Portrait)", False, 600, 900)
        if len(app_entries) <= 3:
            _push(f"{b0}/header.jpg", f"{b0}/header.jpg", "Steam", f"{short_t} (Wide)", False, 460, 215)

    return results[:max_n]

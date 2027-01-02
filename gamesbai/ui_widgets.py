"""Reusable PySide6 Qt6 widgets, animation frame clock, and pixmap/icon caches."""
from concurrent.futures import ThreadPoolExecutor
import ctypes
import datetime
import math
import os
import sys
import threading
import time
from pathlib import Path

from .constants import (
    APP_DISPLAY_NAME,
    CPU_AFFINITY_PRESETS,
    CPU_PRIORITY_LABELS,
    HOTKEY_ID_TOGGLE,
    SMOOTH_INTERVAL_MS,
    SVG_ICONS,
    THEMES,
    THUMB_CACHE_DIR,
    ANIMATED_COVER_MODES,
    TILE_ASPECT_MODES,
    WM_HOTKEY,
)
from .win32_api import (
    extract_windows_exe_icon_rgba,
    format_cpu_affinity_summary,
    get_app_graphics_prefs,
    norm_path_key,
    normalize_watch_exe,
    open_path_in_os,
    set_app_graphics_pref,
)
from .core import (
    build_scrollbar_qss,
    compute_center_crop_rect,
    compute_movie_scaled_size,
    compute_tile_dimensions,
    compute_virtual_grid_layout,
    compute_virtual_list_layout,
    evict_disk_thumb_cache,
    ease_out_back,
    ease_out_cubic,
    exp_damp,
    extract_best_ico_frame,
    extract_dominant_hex_from_rgb_samples,
    fmt_bytes,
    fmt_last_played,
    fmt_playtime,
    get_game_save_backup_summary,
    get_motion_profile,
    is_animated_image_file,
    is_game_missing,
    make_variant_label,
    resolve_graphics_target_exe,
    resource_path,
    prune_thumb_cache,
    should_supersede_toast,
    spring_step,
    thumb_cache_path,
)

_PYSIDE6_IMPORT_ERR = ""
try:
    from PySide6.QtCore import (
        QAbstractNativeEventFilter,
        QByteArray,
        QEvent,
        QFileInfo,
        QFileSystemWatcher,
        QMimeData,
        QObject,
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
        QImageReader,
        QKeySequence,
        QLinearGradient,
        QMovie,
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
        QLineEdit,
        QListWidget,
        QMainWindow,
        QMenu,
        QPlainTextEdit,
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
            _SVG_PIXMAP_CACHE[key] = _SVG_PIXMAP_CACHE.pop(key)
            return cached
        raw = SVG_ICONS[name].replace("{c}", color).encode("utf-8")
        renderer = QSvgRenderer(QByteArray(raw))
        pm = QPixmap(w, h)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        renderer.render(p)
        p.end()
        if len(_SVG_PIXMAP_CACHE) >= 160:
            _SVG_PIXMAP_CACHE.pop(next(iter(_SVG_PIXMAP_CACHE)))
        _SVG_PIXMAP_CACHE[key] = pm
        return pm

    def svg_icon(name: str, color: str = "#9ea0b8", size: int = 18) -> QIcon:
        key = (name, color, int(size))
        cached = _SVG_ICON_CACHE.get(key)
        if cached is not None:
            _SVG_ICON_CACHE[key] = _SVG_ICON_CACHE.pop(key)
            return cached
        ic = QIcon(svg_pixmap(name, color, size, size))
        if len(_SVG_ICON_CACHE) >= 160:
            _SVG_ICON_CACHE.pop(next(iter(_SVG_ICON_CACHE)))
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
            mt_ic = _safe_mtime_ns(icon_path)
            if mt_ic <= 0:
                return None, None
            cache_key = ("exe_ic" if is_exe_icon else "img", icon_path, mt_ic, bool(is_missing))
            if cache_key in _TILE_ICON_CACHE:
                val = _TILE_ICON_CACHE.pop(cache_key)
                _TILE_ICON_CACHE[cache_key] = val
                return val
            pm = _load_highres_exe_pixmap(icon_path) if is_exe_icon else load_best_pixmap(icon_path)
            if pm is not None and not pm.isNull():
                raw_pm = to_grayscale(pm) if is_missing else pm
        elif not has_cover and exe_path and os.path.isfile(exe_path):
            cache_key = ("exe", exe_path, _safe_mtime_ns(exe_path), bool(is_missing))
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

    _COVER_ART_CACHE = {}

    _COVER_DOM_COLOR_CACHE = {}
    _DOM_COLOR_LOCK = threading.Lock()

    def _extract_dom_hex_from_qimage(src_img) -> str:
        """Fast 12x12 RGB888 buffer sampling for dominant hex color (zero per-pixel Python Qt calls)."""
        if src_img is None or src_img.isNull():
            return ""
        tiny = src_img.scaled(
            12, 12, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.FastTransformation
        ).convertToFormat(QImage.Format.Format_RGB888)
        tw_i, th_i = tiny.width(), tiny.height()
        if tw_i <= 0 or th_i <= 0:
            return ""
        samples = []
        try:
            bpl = int(tiny.bytesPerLine())
            buf = bytes(tiny.constBits())
            row_len = tw_i * 3
            for y in range(th_i):
                off = y * bpl
                row = buf[off : off + row_len]
                for i in range(0, len(row) - 2, 3):
                    samples.append((row[i], row[i + 1], row[i + 2]))
        except Exception:
            for y in range(th_i):
                for x in range(tw_i):
                    c = tiny.pixelColor(x, y)
                    samples.append((c.red(), c.green(), c.blue()))
        return extract_dominant_hex_from_rgb_samples(samples)

    def _cache_dom_hex_from_qimage(cover_path: str, mt: int, src_img):
        if not cover_path or mt <= 0 or src_img is None or src_img.isNull():
            return
        ckey = (cover_path, mt)
        with _DOM_COLOR_LOCK:
            if ckey in _COVER_DOM_COLOR_CACHE:
                return
        dom = _extract_dom_hex_from_qimage(src_img)
        if not dom:
            return
        with _DOM_COLOR_LOCK:
            if len(_COVER_DOM_COLOR_CACHE) >= 128:
                _COVER_DOM_COLOR_CACHE.pop(next(iter(_COVER_DOM_COLOR_CACHE)))
            _COVER_DOM_COLOR_CACHE[ckey] = dom

    def get_cover_dominant_hex_cached(cover_path: str, pm=None) -> str:
        """Non-blocking dominant hex lookup (uses background-populated cache or in-memory pixmap, zero disk reads)."""
        if not cover_path and pm is None:
            return ""
        mt = _safe_mtime_ns(cover_path) if cover_path else 0
        ckey = (cover_path or "", mt)
        if cover_path:
            with _DOM_COLOR_LOCK:
                hit = _COVER_DOM_COLOR_CACHE.get(ckey)
                if hit is not None:
                    return hit
        if pm is None or pm.isNull():
            return ""
        dom = _extract_dom_hex_from_qimage(pm.toImage())
        if cover_path and dom:
            with _DOM_COLOR_LOCK:
                if len(_COVER_DOM_COLOR_CACHE) >= 128:
                    _COVER_DOM_COLOR_CACHE.pop(next(iter(_COVER_DOM_COLOR_CACHE)))
                _COVER_DOM_COLOR_CACHE[ckey] = dom
        return dom

    def get_cover_dominant_hex(cover_path: str, pm=None) -> str:
        """Extract and cache a vibrant dominant hex color from a tiny 12x12 RGB888 sample of a cover."""
        hit = get_cover_dominant_hex_cached(cover_path, pm=pm)
        if hit:
            return hit
        if pm is None and cover_path and os.path.isfile(cover_path):
            src_pm = load_best_pixmap(cover_path)
            if src_pm is not None and not src_pm.isNull():
                return get_cover_dominant_hex_cached(cover_path, pm=src_pm)
        return ""

    def _safe_mtime_ns(path: str) -> int:
        if not path:
            return 0
        try:
            return os.stat(path).st_mtime_ns
        except OSError:
            return 0

    def evict_cached_cover_path(path: str):
        if not path:
            return
        nk = norm_path_key(path)
        for k in [k for k in _COVER_ART_CACHE if k[0] == path or norm_path_key(k[0]) == nk]:
            _COVER_ART_CACHE.pop(k, None)
        for k in [k for k in _COVER_DOM_COLOR_CACHE if k[0] == path or norm_path_key(k[0]) == nk]:
            _COVER_DOM_COLOR_CACHE.pop(k, None)
        evict_disk_thumb_cache(path)

    def evict_cached_icon_path(path: str):
        if not path:
            return
        nk = norm_path_key(path)
        for k in [k for k in _TILE_ICON_CACHE if k[1] == path or norm_path_key(k[1]) == nk]:
            _TILE_ICON_CACHE.pop(k, None)

    _THUMB_WRITE_COUNTER = [0]

    _MOVIE_DIM_CACHE = {}  # (cover_path, mtime_ns) -> (w, h)

    def _get_cached_movie_dimensions(cover_path: str, mt: int = 0) -> tuple:
        if not cover_path or not os.path.isfile(cover_path):
            return 0, 0
        eff_mt = mt if mt > 0 else _safe_mtime_ns(cover_path)
        ckey = (cover_path, eff_mt)
        hit = _MOVIE_DIM_CACHE.get(ckey)
        if hit is not None:
            return hit
        try:
            sz = QImageReader(cover_path).size()
            dims = (int(sz.width()), int(sz.height())) if (sz.isValid() and sz.width() > 0 and sz.height() > 0) else (0, 0)
        except Exception:
            dims = (0, 0)
        if len(_MOVIE_DIM_CACHE) >= 128:
            _MOVIE_DIM_CACHE.pop(next(iter(_MOVIE_DIM_CACHE)))
        _MOVIE_DIM_CACHE[ckey] = dims
        return dims

    def _get_effective_dpr(widget=None) -> float:
        try:
            if widget is not None and hasattr(widget, "devicePixelRatioF"):
                d = float(widget.devicePixelRatioF())
                if 1.0 <= d <= 4.0:
                    return round(d * 4.0) / 4.0
            app = QApplication.instance()
            if app is not None and app.primaryScreen() is not None:
                d = float(app.primaryScreen().devicePixelRatio())
                if 1.0 <= d <= 4.0:
                    return round(d * 4.0) / 4.0
        except Exception:
            pass
        return 1.0

    def _bake_tile_cover_qimage(src_img, pw: int, ph: int, dpr: float = 1.0):
        """Composite rounded corners + static bottom contrast gradient once into a premultiplied ARGB32 QImage."""
        out = QImage(pw, ph, QImage.Format.Format_ARGB32_Premultiplied)
        out.fill(Qt.GlobalColor.transparent)
        p = QPainter(out)
        try:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            rad = 14.0 * max(1.0, float(dpr))
            clip = QPainterPath()
            clip.addRoundedRect(QRectF(0.0, 0.0, float(pw), float(ph)), rad, rad)
            p.setClipPath(clip)
            p.drawImage(QRectF(0.0, 0.0, float(pw), float(ph)), src_img)
            dark_grad = QLinearGradient(0.0, float(ph) * 0.34, 0.0, float(ph))
            dark_grad.setColorAt(0.0, QColor(8, 8, 15, 0))
            dark_grad.setColorAt(0.55, QColor(8, 8, 15, 185))
            dark_grad.setColorAt(1.0, QColor(8, 8, 15, 245))
            p.fillRect(QRectF(0.0, 0.0, float(pw), float(ph)), QBrush(dark_grad))
        finally:
            p.end()
        return out

    def _decode_tile_icon_qimage(icon_path: str, exe_path: str, is_missing: bool = False):
        """Thread-safe icon QImage decoder for worker threads (Win32 PrivateExtractIconsW + .ico + image files)."""
        target = ""
        is_exe = False
        if icon_path and os.path.isfile(icon_path):
            target = icon_path
            is_exe = icon_path.lower().endswith(".exe")
        elif exe_path and os.path.isfile(exe_path):
            target = exe_path
            is_exe = True
        if not target:
            return None

        im = None
        if is_exe:
            res = extract_windows_exe_icon_rgba(target)
            if res is not None:
                bw, bh, raw = res
                cand = QImage(raw, bw, bh, bw * 4, QImage.Format.Format_ARGB32).copy()
                if not cand.isNull():
                    im = cand
        elif target.lower().endswith(".ico"):
            try:
                raw = Path(target).read_bytes()
                frame_bytes, _, _ = extract_best_ico_frame(raw)
                cand = QImage()
                if cand.loadFromData(QByteArray(frame_bytes)) and not cand.isNull():
                    im = cand
            except Exception:
                im = None
        else:
            cand = QImage(target)
            if not cand.isNull():
                im = cand

        if im is None or im.isNull():
            return None
        if is_missing:
            im = im.convertToFormat(QImage.Format.Format_Grayscale8)
        if im.width() > 128 or im.height() > 128:
            im = im.scaled(128, 128, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        return im.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)

    def _decode_cover_qimage(
        cover_path: str,
        mt: int,
        tw: int,
        th: int,
        is_missing: bool = False,
        dpr: float = 1.0,
        baked: bool = False,
    ):
        """Thread-safe DPI-aware cover QImage decoder with persistent disk thumbnail cache & optional baked rounded/gradient pass."""
        if not cover_path or not os.path.isfile(cover_path):
            return None
        eff_dpr = max(1.0, min(4.0, float(dpr or 1.0)))
        pw = max(48, int(round(tw * eff_dpr)))
        ph = max(48, int(round(th * eff_dpr)))
        disk_p = thumb_cache_path(
            cover_path, mt, tw, th, is_missing=is_missing, cache_dir=THUMB_CACHE_DIR, dpr=eff_dpr, baked=baked
        )
        if disk_p.is_file():
            cached_im = QImage(str(disk_p))
            if not cached_im.isNull():
                if not is_missing:
                    _cache_dom_hex_from_qimage(cover_path, mt, cached_im)
                return cached_im.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)

        img = None
        if not cover_path.lower().endswith(".ico"):
            try:
                reader = QImageReader(cover_path)
                reader.setAutoTransform(True)
                src_sz = reader.size()
                if src_sz.isValid() and src_sz.width() > 0 and src_sz.height() > 0:
                    sw, sh = compute_movie_scaled_size(src_sz.width(), src_sz.height(), pw, ph)
                    if sw < src_sz.width() or sh < src_sz.height():
                        reader.setScaledSize(QSize(sw, sh))
                    cand_im = reader.read()
                    if not cand_im.isNull():
                        img = cand_im
            except Exception:
                img = None
        else:
            try:
                raw = Path(cover_path).read_bytes()
                frame_bytes, _, _ = extract_best_ico_frame(raw)
                cand_im = QImage()
                if cand_im.loadFromData(QByteArray(frame_bytes)) and not cand_im.isNull():
                    img = cand_im
            except Exception:
                img = None
        if img is None or img.isNull():
            cand_im = QImage(cover_path)
            if cand_im.isNull():
                return None
            img = cand_im
        if is_missing:
            img = img.convertToFormat(QImage.Format.Format_Grayscale8)
        if img.width() != pw or img.height() != ph:
            if not (img.width() >= pw and img.height() >= ph and (img.width() == pw or img.height() == ph)):
                img = img.scaled(pw, ph, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
            cx0 = max(0, (img.width() - pw) // 2)
            cy0 = max(0, (img.height() - ph) // 2)
            img = img.copy(cx0, cy0, min(pw, img.width()), min(ph, img.height()))
        if not is_missing:
            _cache_dom_hex_from_qimage(cover_path, mt, img)
        img = img.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
        if baked:
            img = _bake_tile_cover_qimage(img, pw, ph, dpr=eff_dpr)
        tmp_p = None
        try:
            THUMB_CACHE_DIR.mkdir(parents=True, exist_ok=True)
            tmp_p = disk_p.with_suffix(f".tmp.{os.getpid()}.{threading.get_ident()}.png")
            if img.save(str(tmp_p), "PNG"):
                os.replace(tmp_p, disk_p)
                _THUMB_WRITE_COUNTER[0] += 1
                if (_THUMB_WRITE_COUNTER[0] % 40) == 0:
                    prune_thumb_cache(THUMB_CACHE_DIR)
            else:
                tmp_p.unlink(missing_ok=True)
        except Exception:
            if tmp_p is not None:
                try:
                    tmp_p.unlink(missing_ok=True)
                except OSError:
                    pass
        return img

    class _AsyncThumbBridge(QObject):
        """Priority LIFO background QImage decoder for covers and .exe icons with direct QPixmap.fromImageReader fast path."""
        cover_decoded = Signal(tuple, object)
        icon_decoded = Signal(tuple, object)

        def __init__(self):
            super().__init__()
            self._pool = None
            self._max_workers = 3
            self._cache_limit = 192
            self._queue_lock = threading.Lock()
            self._cover_stack = []   # LIFO stack of (ckey, cover_path, mt, tw_i, th_i, is_missing, eff_dpr, baked)
            self._icon_stack = []    # LIFO stack of (cache_key, icon_path, exe_path, is_missing)
            self._active_workers = 0
            self._pool_gen = 0
            self._sync_fast_window_ts = 0.0
            self._sync_fast_count = 0
            self._sync_fast_limit = 2
            self._pending = {}       # ckey -> [callbacks]
            self._pending_icons = {} # ikey -> [callbacks]
            self.cover_decoded.connect(self._on_cover_decoded)
            self.icon_decoded.connect(self._on_icon_decoded)

        def _ensure_pool(self):
            if self._pool is None:
                self._pool = ThreadPoolExecutor(max_workers=self._max_workers, thread_name_prefix="gb_thumb")
            return self._pool

        def _kick_worker(self):
            with self._queue_lock:
                if self._active_workers >= self._max_workers:
                    return
                if not self._cover_stack and not self._icon_stack:
                    return
                self._active_workers += 1
                gen = self._pool_gen
            try:
                self._ensure_pool().submit(self._drain_loop, gen)
            except RuntimeError:
                with self._queue_lock:
                    if self._pool_gen == gen:
                        self._active_workers = max(0, self._active_workers - 1)

        def _drain_loop(self, gen: int):
            try:
                while True:
                    job = None
                    kind = ""
                    with self._queue_lock:
                        if self._pool_gen != gen:
                            return
                        if self._cover_stack:
                            job = self._cover_stack.pop()
                            kind = "cover"
                        elif self._icon_stack:
                            job = self._icon_stack.pop()
                            kind = "icon"
                        else:
                            return
                    if kind == "cover":
                        ckey, cover_path, mt, tw_i, th_i, is_missing, eff_dpr, baked = job
                        try:
                            im = _decode_cover_qimage(cover_path, mt, tw_i, th_i, is_missing=is_missing, dpr=eff_dpr, baked=baked)
                        except Exception:
                            im = None
                        try:
                            self.cover_decoded.emit(ckey, im)
                        except RuntimeError:
                            return
                    elif kind == "icon":
                        cache_key, icon_path, exe_path, is_missing = job
                        try:
                            im = _decode_tile_icon_qimage(icon_path, exe_path, is_missing=is_missing)
                        except Exception:
                            im = None
                        try:
                            self.icon_decoded.emit(cache_key, im)
                        except RuntimeError:
                            return
            finally:
                with self._queue_lock:
                    if self._pool_gen == gen:
                        self._active_workers = max(0, self._active_workers - 1)

        def request_cover(
            self,
            cover_path: str,
            tw: int,
            th: int,
            is_missing: bool,
            callback,
            dpr: float = 1.0,
            baked: bool = False,
        ):
            if not cover_path or not os.path.isfile(cover_path):
                return None
            mt = _safe_mtime_ns(cover_path)
            if mt <= 0:
                return None
            tw_i, th_i = max(48, int(tw)), max(48, int(th))
            eff_dpr = max(1.0, min(4.0, float(dpr or 1.0)))
            dpr_q = int(round(eff_dpr * 100))
            ckey = (cover_path, mt, tw_i, th_i, bool(is_missing), dpr_q, bool(baked))
            if ckey in _COVER_ART_CACHE:
                val = _COVER_ART_CACHE.pop(ckey)
                _COVER_ART_CACHE[ckey] = val
                return val

            # Budgeted direct QPixmap.fromImageReader() fast path (max 2 sync disk reads per 16ms scroll frame)
            now_mono = time.monotonic()
            if (now_mono - self._sync_fast_window_ts) >= 0.016:
                self._sync_fast_window_ts = now_mono
                self._sync_fast_count = 0
            if self._sync_fast_count < self._sync_fast_limit:
                disk_p = thumb_cache_path(
                    cover_path, mt, tw_i, th_i, is_missing=is_missing, cache_dir=THUMB_CACHE_DIR, dpr=eff_dpr, baked=baked
                )
                if disk_p.is_file():
                    self._sync_fast_count += 1
                    try:
                        reader = QImageReader(str(disk_p))
                        pm_fast = QPixmap.fromImageReader(reader)
                        if not pm_fast.isNull():
                            if eff_dpr > 1.01:
                                pm_fast.setDevicePixelRatio(eff_dpr)
                            if len(_COVER_ART_CACHE) >= self._cache_limit:
                                _COVER_ART_CACHE.pop(next(iter(_COVER_ART_CACHE)))
                            _COVER_ART_CACHE[ckey] = pm_fast
                            return pm_fast
                    except Exception:
                        pass

            cbs = self._pending.get(ckey)
            if cbs is not None:
                cbs.append(callback)
                return None
            self._pending[ckey] = [callback]
            with self._queue_lock:
                self._cover_stack.append((ckey, cover_path, mt, tw_i, th_i, is_missing, eff_dpr, baked))
                if len(self._cover_stack) > 128:
                    dropped = self._cover_stack.pop(0)
                    self._pending.pop(dropped[0], None)
            self._kick_worker()
            return None

        def _on_cover_decoded(self, ckey: tuple, img):
            cbs = self._pending.pop(ckey, ())
            pm = None
            eff_dpr = float(ckey[5]) / 100.0 if len(ckey) >= 6 else 1.0
            if img is not None and hasattr(img, "isNull") and not img.isNull():
                pm = QPixmap.fromImage(img)
                if pm.isNull():
                    pm = None
                elif eff_dpr > 1.01:
                    pm.setDevicePixelRatio(eff_dpr)
            if pm is not None:
                if len(_COVER_ART_CACHE) >= self._cache_limit:
                    _COVER_ART_CACHE.pop(next(iter(_COVER_ART_CACHE)))
                _COVER_ART_CACHE[ckey] = pm
            for cb in cbs:
                try:
                    cb(ckey, pm)
                except RuntimeError:
                    pass

        def request_icon(self, icon_path: str, exe_path: str, is_missing: bool, callback):
            """Non-blocking icon extraction (returns cached QPixmap immediately or decodes on priority worker thread)."""
            target = ""
            kind = ""
            if icon_path and os.path.isfile(icon_path):
                target = icon_path
                kind = "exe_ic" if icon_path.lower().endswith(".exe") else "img"
            elif exe_path and os.path.isfile(exe_path):
                target = exe_path
                kind = "exe"
            if not target:
                return None
            mt = _safe_mtime_ns(target)
            if mt <= 0:
                return None
            cache_key = (kind, target, mt, bool(is_missing))
            if cache_key in _TILE_ICON_CACHE:
                val = _TILE_ICON_CACHE.pop(cache_key)
                _TILE_ICON_CACHE[cache_key] = val
                return val[0]
            cbs = self._pending_icons.get(cache_key)
            if cbs is not None:
                cbs.append(callback)
                return None
            self._pending_icons[cache_key] = [callback]
            with self._queue_lock:
                self._icon_stack.append((cache_key, icon_path, exe_path, is_missing))
                if len(self._icon_stack) > 128:
                    dropped = self._icon_stack.pop(0)
                    self._pending_icons.pop(dropped[0], None)
            self._kick_worker()
            return None

        def _on_icon_decoded(self, cache_key: tuple, img):
            cbs = self._pending_icons.pop(cache_key, ())
            pm = None
            if img is not None and hasattr(img, "isNull") and not img.isNull():
                pm = QPixmap.fromImage(img)
                if pm.isNull():
                    pm = None
            # UI-thread fallback to QFileIconProvider if Win32 PrivateExtractIconsW returned nothing
            if pm is None and cache_key[0] in ("exe", "exe_ic") and os.path.isfile(cache_key[1]):
                try:
                    global _FILE_ICON_PROVIDER
                    if _FILE_ICON_PROVIDER is None:
                        _FILE_ICON_PROVIDER = QFileIconProvider()
                    ic = _FILE_ICON_PROVIDER.icon(QFileInfo(cache_key[1]))
                    if not ic.isNull():
                        cand = ic.pixmap(128, 128)
                        if not cand.isNull():
                            pm = to_grayscale(cand) if cache_key[3] else cand
                except Exception:
                    pm = None
            if len(_TILE_ICON_CACHE) >= self._cache_limit:
                _TILE_ICON_CACHE.pop(next(iter(_TILE_ICON_CACHE)))
            _TILE_ICON_CACHE[cache_key] = (pm, None)
            for cb in cbs:
                try:
                    cb(cache_key, pm)
                except RuntimeError:
                    pass

        def shutdown(self):
            with self._queue_lock:
                self._pool_gen += 1
                self._active_workers = 0
                self._cover_stack.clear()
                self._icon_stack.clear()
            self._pending.clear()
            self._pending_icons.clear()
            if self._pool is not None:
                try:
                    self._pool.shutdown(wait=False, cancel_futures=True)
                except Exception:
                    pass
                self._pool = None

    _ASYNC_THUMB_BRIDGE = None

    def _get_async_thumb_bridge():
        global _ASYNC_THUMB_BRIDGE
        if _ASYNC_THUMB_BRIDGE is None:
            _ASYNC_THUMB_BRIDGE = _AsyncThumbBridge()
        return _ASYNC_THUMB_BRIDGE

    def request_async_cover_pixmap(
        cover_path: str,
        target_w: int,
        target_h: int,
        is_missing: bool,
        callback,
        dpr: float = 1.0,
        baked: bool = False,
    ):
        return _get_async_thumb_bridge().request_cover(
            cover_path, target_w, target_h, is_missing, callback, dpr=dpr, baked=baked
        )

    def request_async_tile_icon(icon_path: str, exe_path: str, is_missing: bool, callback):
        return _get_async_thumb_bridge().request_icon(icon_path, exe_path, is_missing, callback)

    def shutdown_async_thumb_pool(only_if_idle: bool = False):
        if _ASYNC_THUMB_BRIDGE is not None:
            if only_if_idle and (_ASYNC_THUMB_BRIDGE._pending or _ASYNC_THUMB_BRIDGE._pending_icons):
                return
            _ASYNC_THUMB_BRIDGE.shutdown()

    def get_cached_cover_pixmap(cover_path: str, target_w: int, target_h: int, is_missing: bool = False):
        """Load, center-crop-scale, and LRU-cache full-bleed cover art pixmaps with persistent disk thumbnail cache."""
        if not cover_path or not os.path.isfile(cover_path):
            return None
        mt = _safe_mtime_ns(cover_path)
        if mt <= 0:
            return None
        tw = max(48, int(target_w))
        th = max(48, int(target_h))
        ckey = (cover_path, mt, tw, th, bool(is_missing))
        if ckey in _COVER_ART_CACHE:
            val = _COVER_ART_CACHE.pop(ckey)
            _COVER_ART_CACHE[ckey] = val
            return val
        img = _decode_cover_qimage(cover_path, mt, tw, th, is_missing=is_missing)
        if img is None or img.isNull():
            pm = load_best_pixmap(cover_path)
            if pm is None or pm.isNull():
                return None
            if is_missing:
                pm = to_grayscale(pm)
            scaled = pm.scaled(tw, th, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
            cx0 = max(0, (scaled.width() - tw) // 2)
            cy0 = max(0, (scaled.height() - th) // 2)
            cropped = scaled.copy(cx0, cy0, min(tw, scaled.width()), min(th, scaled.height()))
        else:
            cropped = QPixmap.fromImage(img)
            if cropped.isNull():
                return None
        if len(_COVER_ART_CACHE) >= 192:
            _COVER_ART_CACHE.pop(next(iter(_COVER_ART_CACHE)))
        _COVER_ART_CACHE[ckey] = cropped
        return cropped

    class _SmoothFrameClock:
        """Single shared 60+ FPS (16ms) frame clock for all interactive UI transitions.
        Auto-starts when any widget animates and auto-stops the moment all animations settle.
        """
        def __init__(self):
            self._tasks = {}
            self._timer = None
            self._last_ts = time.perf_counter()

        def _stop_timer_safe(self):
            t = self._timer
            if t is None:
                return
            try:
                if t.isActive():
                    t.stop()
            except RuntimeError:
                self._timer = None

        def _ensure_timer(self):
            if self._timer is not None:
                try:
                    self._timer.isActive()
                    return
                except RuntimeError:
                    self._timer = None
            self._timer = QTimer()
            self._timer.setTimerType(Qt.TimerType.PreciseTimer)
            self._timer.setInterval(SMOOTH_INTERVAL_MS)
            self._timer.timeout.connect(self._tick)

        def add(self, key, step_fn):
            self._ensure_timer()
            was_empty = not self._tasks
            self._tasks[key] = step_fn
            try:
                if was_empty or not self._timer.isActive():
                    self._last_ts = time.perf_counter()
                    self._timer.start()
            except RuntimeError:
                self._timer = None

        def remove(self, key):
            self._tasks.pop(key, None)
            if not self._tasks:
                self._stop_timer_safe()

        def clear(self):
            self._tasks.clear()
            self._stop_timer_safe()

        def shutdown(self):
            self._tasks.clear()
            self._stop_timer_safe()
            self._timer = None

        def is_active(self) -> bool:
            t = self._timer
            if t is None:
                return False
            try:
                return bool(t.isActive())
            except RuntimeError:
                self._timer = None
                return False

        def _tick(self):
            if not self._tasks:
                self._stop_timer_safe()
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
            if not self._tasks:
                self._stop_timer_safe()

    _SMOOTH_CLOCK = _SmoothFrameClock()

    _ACTIVE_MOTION_PROFILE = get_motion_profile("balanced")

    def set_active_motion_preset(preset: str) -> dict:
        """Update global active motion profile used by interactive widgets."""
        global _ACTIVE_MOTION_PROFILE
        _ACTIVE_MOTION_PROFILE = get_motion_profile(preset)
        return _ACTIVE_MOTION_PROFILE

    class RippleButton(QPushButton):
        """Lightweight QPushButton with on-demand 60 FPS tactile click ripple (0% idle CPU)."""
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self._ripple_t = 1.0
            self._ripple_pos = QPointF(0.0, 0.0)
            self._ripple_clip_size = None
            self._ripple_clip_path = None
            self._anim_key = ("ripple_btn", id(self))
            self.destroyed.connect(lambda _o=None, k=self._anim_key: _SMOOTH_CLOCK.remove(k))

        def hideEvent(self, event):
            _SMOOTH_CLOCK.remove(self._anim_key)
            self._ripple_t = 1.0
            super().hideEvent(event)

        def mousePressEvent(self, event):
            if event.button() == Qt.MouseButton.LeftButton and not _ACTIVE_MOTION_PROFILE["reduced"]:
                self._ripple_pos = event.position()
                self._ripple_t = 0.0
                _SMOOTH_CLOCK.add(self._anim_key, self._step_ripple)
                self.update()
            super().mousePressEvent(event)

        def _step_ripple(self, dt: float) -> bool:
            dur = max(0.10, float(_ACTIVE_MOTION_PROFILE["ripple_dur"]))
            self._ripple_t = min(1.0, self._ripple_t + dt / dur)
            self.update()
            return self._ripple_t < 1.0

        def paintEvent(self, event):
            super().paintEvent(event)
            if self._ripple_t < 1.0 and not _ACTIVE_MOTION_PROFILE["reduced"]:
                p = QPainter(self)
                p.setRenderHint(QPainter.RenderHint.Antialiasing)
                sz_k = (self.width(), self.height())
                if self._ripple_clip_size != sz_k or self._ripple_clip_path is None:
                    clip = QPainterPath()
                    clip.addRoundedRect(QRectF(0.0, 0.0, float(sz_k[0]), float(sz_k[1])), 10.0, 10.0)
                    self._ripple_clip_size = sz_k
                    self._ripple_clip_path = clip
                p.setClipPath(self._ripple_clip_path)
                prog = ease_out_cubic(self._ripple_t)
                max_r = math.hypot(self.width(), self.height()) * 0.72
                alpha = int(_ACTIVE_MOTION_PROFILE["ripple_alpha"] * (1.0 - prog))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(255, 255, 255, max(0, alpha)))
                p.drawEllipse(self._ripple_pos, max_r * prog, max_r * prog)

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
            self._min_duration = 0.42
            self._shockwaves = []
            self._fired_entry_wave = False
            self._fired_ready_wave = False

            self._logo_pm = svg_pixmap("brand_pad", "#ffffff", 54, 36)
            self._font_title = QFont("Segoe UI", 22, QFont.Weight.ExtraBold)

            self._timer = QTimer(self)
            self._timer.setTimerType(Qt.TimerType.PreciseTimer)
            self._timer.setInterval(SMOOTH_INTERVAL_MS)  # Smooth 60+ FPS for brief intro only
            self._timer.timeout.connect(self._step)
            self._timer.start()

        def set_progress(self, val: int, text: str = "", flush: bool = False):
            if self._closing or self._finish_emitted:
                return
            self._target_progress = max(self._target_progress, min(100.0, float(val)))
            if flush:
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

            self._display_progress = exp_damp(self._display_progress, self._target_progress, 12.0, dt)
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
                self._fade_out += dt * 6.0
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

    class MomentumScrollArea(QScrollArea):
        """Silky 60+ FPS sub-pixel momentum scrolling with precision touchpad support, zero idle CPU & Ctrl+Wheel tile zoom."""
        zoom_requested = Signal(int)
        scrolling_changed = Signal(bool)

        def __init__(self, parent=None):
            super().__init__(parent)
            self._velocity = 0.0
            self._scroll_pos = 0.0
            self._internal_scroll_guard = False
            self._gliding = False
            self._anim_key = ("scroll", id(self))
            self.destroyed.connect(lambda _o=None, k=self._anim_key: _SMOOTH_CLOCK.remove(k))
            sb = self.verticalScrollBar()
            if hasattr(sb, "sliderPressed"):
                sb.sliderPressed.connect(self.stop_glide)
            if hasattr(sb, "valueChanged"):
                sb.valueChanged.connect(self._on_sb_value_changed)

        def _on_sb_value_changed(self, _val: int):
            if not self._internal_scroll_guard and abs(self._velocity) > 0.0:
                self.stop_glide()

        def _set_gliding(self, active: bool):
            val = bool(active)
            if self._gliding != val:
                self._gliding = val
                self.scrolling_changed.emit(val)

        def stop_glide(self):
            self._velocity = 0.0
            _SMOOTH_CLOCK.remove(self._anim_key)
            self._set_gliding(False)

        def wheelEvent(self, event):
            angle_y = event.angleDelta().y()
            pixel_y = event.pixelDelta().y() if hasattr(event, "pixelDelta") else 0
            if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
                d = angle_y if angle_y != 0 else pixel_y
                if d != 0:
                    self.zoom_requested.emit(6 if d > 0 else -6)
                    event.accept()
                    return
            sb = self.verticalScrollBar()
            if sb.maximum() <= sb.minimum():
                super().wheelEvent(event)
                return
            if pixel_y != 0:
                self.stop_glide()
                new_val = max(sb.minimum(), min(sb.maximum(), sb.value() - int(pixel_y)))
                self._scroll_pos = float(new_val)
                self._internal_scroll_guard = True
                try:
                    sb.setValue(new_val)
                finally:
                    self._internal_scroll_guard = False
                event.accept()
                return
            if angle_y == 0:
                super().wheelEvent(event)
                return
            impulse = -angle_y * 7.2
            if abs(self._velocity) < 1.0 or (self._velocity * impulse < 0.0):
                self._scroll_pos = float(sb.value())
                self._velocity = 0.0
            self._velocity = max(-4200.0, min(4200.0, self._velocity + impulse))
            self._set_gliding(True)
            _SMOOTH_CLOCK.add(self._anim_key, self._step_glide)
            event.accept()

        def _step_glide(self, dt: float) -> bool:
            sb = self.verticalScrollBar()
            if abs(self._velocity) < 8.0:
                self._velocity = 0.0
                self._set_gliding(False)
                return False
            self._scroll_pos += self._velocity * dt
            lo, hi = float(sb.minimum()), float(sb.maximum())
            if self._scroll_pos < lo:
                self._scroll_pos = lo
                self._velocity = 0.0
            elif self._scroll_pos > hi:
                self._scroll_pos = hi
                self._velocity = 0.0
            self._internal_scroll_guard = True
            try:
                sb.setValue(int(round(self._scroll_pos)))
            finally:
                self._internal_scroll_guard = False
            self._velocity *= math.exp(-float(_ACTIVE_MOTION_PROFILE["scroll_drag"]) * dt)
            keep = abs(self._velocity) >= 8.0
            if not keep:
                self._set_gliding(False)
            return keep

    class AnimatedParticleCanvas(QWidget):
        """Static cached gradient backdrop with zero background timers and zero live dots."""
        def __init__(self, parent=None):
            super().__init__(parent)
            self.bg_color = "#0b0b13"
            self.glow_color = "#7c3aed"
            self.backdrop_translucent = False
            self._bg_cache_pm = None
            self._bg_cache_key = None
            self._cur_glow_rgb = [124.0, 58.0, 237.0]
            self._tgt_glow_rgb = [124.0, 58.0, 237.0]
            self._glow_boost = 0.0
            self._tgt_glow_boost = 0.0
            self._glow_paint_accum = 0.0
            self._anim_key = ("ambient_glow", id(self))
            self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)
            self.destroyed.connect(lambda _o=None, k=self._anim_key: _SMOOTH_CLOCK.remove(k))

        def set_backdrop_translucent(self, translucent: bool):
            val = bool(translucent)
            if self.backdrop_translucent != val:
                self.backdrop_translucent = val
                self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, not val)

        def set_ambient_glow_boost(self, boost: bool):
            self._tgt_glow_boost = 1.0 if boost else 0.0
            if not self.isVisible() or _ACTIVE_MOTION_PROFILE["reduced"]:
                self._glow_boost = self._tgt_glow_boost
                self.update()
                return
            _SMOOTH_CLOCK.add(self._anim_key, self._step_glow)

        def set_ambient_glow_hex(self, hex_color: str, animate: bool = True):
            """Smoothly glide the canvas ambient glow toward a hovered game's dominant cover color (0% idle CPU)."""
            c = QColor(hex_color or self.glow_color)
            if not c.isValid():
                return
            tgt = [float(c.red()), float(c.green()), float(c.blue())]
            self._tgt_glow_rgb = tgt
            if not animate or not self.isVisible() or _ACTIVE_MOTION_PROFILE["reduced"]:
                self._cur_glow_rgb = list(tgt)
                self._glow_boost = self._tgt_glow_boost
                self.glow_color = c.name()
                _SMOOTH_CLOCK.remove(self._anim_key)
                self.update()
                return
            _SMOOTH_CLOCK.add(self._anim_key, self._step_glow)

        def _step_glow(self, dt: float) -> bool:
            speed = float(_ACTIVE_MOTION_PROFILE["glow_speed"])
            done = True
            for i in range(3):
                nxt = exp_damp(self._cur_glow_rgb[i], self._tgt_glow_rgb[i], speed, dt)
                if abs(self._tgt_glow_rgb[i] - nxt) >= 0.8:
                    self._cur_glow_rgb[i] = nxt
                    done = False
                else:
                    self._cur_glow_rgb[i] = self._tgt_glow_rgb[i]
            nxt_b = exp_damp(self._glow_boost, self._tgt_glow_boost, speed, dt)
            if abs(self._tgt_glow_boost - nxt_b) >= 0.015:
                self._glow_boost = nxt_b
                done = False
            else:
                self._glow_boost = self._tgt_glow_boost
            r, g, b = (max(0, min(255, int(round(x)))) for x in self._cur_glow_rgb)
            new_hex = f"#{r:02x}{g:02x}{b:02x}"
            self._glow_paint_accum += dt
            if done or self._glow_paint_accum >= 0.032:
                self._glow_paint_accum = 0.0
                if new_hex != self.glow_color or not done:
                    self.glow_color = new_hex
                    self.update()
            return not done

        def set_power_interval(self, ms: int):
            if ms <= 0:
                _SMOOTH_CLOCK.remove(self._anim_key)
                self.release_cache()

        def release_cache(self):
            """Free cached backdrop framebuffer QPixmap when minimized to tray."""
            self._bg_cache_pm = None
            self._bg_cache_key = None

        def _get_cached_bg(self, w: int, h: int) -> QPixmap:
            bw = max(1, w // 4)
            bh = max(1, h // 4)
            boost_q = int(round(self._glow_boost * 20))
            key = (bw, bh, self.bg_color, self.glow_color, self.backdrop_translucent, boost_q)
            if self._bg_cache_key == key and self._bg_cache_pm is not None:
                return self._bg_cache_pm

            pm = self._bg_cache_pm
            if pm is None or pm.width() != bw or pm.height() != bh:
                pm = QPixmap(bw, bh)
            pm.fill(Qt.GlobalColor.transparent)
            bp = QPainter(pm)

            bg_c = QColor(self.bg_color)
            if self.backdrop_translucent:
                bg_c.setAlpha(212)
            bp.fillRect(0, 0, bw, bh, bg_c)

            gc = QColor(self.glow_color)
            g1 = QRadialGradient(QPointF(bw * 0.35, bh * 0.16), max(bw, bh) * 0.58)
            g1.setColorAt(0.0, QColor(gc.red(), gc.green(), gc.blue(), 46 + int(round(20 * self._glow_boost))))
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

    class VirtualizedTileGrid(QWidget):
        """Viewport-virtualized tile grid that only materializes visible + overscan FullCoverTile widgets.
        Keeps RAM flat and scrolling instant even for libraries with 500-2,000+ games.
        """
        def __init__(self, scroll_area, tile_w: int, tile_h: int, h_spacing: int = 14, v_spacing: int = 14, overscan_rows: int = 2, parent=None):
            super().__init__(parent)
            self._scroll_area = scroll_area
            self._tile_w = max(1, int(tile_w))
            self._tile_h = max(1, int(tile_h))
            self._h_spacing = max(0, int(h_spacing))
            self._v_spacing = max(0, int(v_spacing))
            self._overscan_rows = max(1, int(overscan_rows))
            self._games = []
            self._gid_to_idx = {}
            self._tile_factory = None
            self._tile_rebinder = None
            self._on_materialize = None
            self._on_release = None
            self._active_tiles = {}  # gid -> FullCoverTile
            self._tile_pool = []     # recycled off-screen FullCoverTile widgets
            self._anim_tiles = set() # gids of currently active animated-cover tiles
            self._motion_paused = False
            self._last_sync_sig = None
            self._max_pool = 24
            self._max_anim_covers = 8
            self._last_layout = {"cols": 1, "rows": 0, "total_height": 0, "start_idx": 0, "end_idx": 0}
            self._motion_resume_timer = QTimer(self)
            self._motion_resume_timer.setSingleShot(True)
            self._motion_resume_timer.timeout.connect(self._resume_motion_covers)
            self.setStyleSheet("background: transparent;")
            if self._scroll_area is not None:
                self._scroll_area.verticalScrollBar().valueChanged.connect(self._on_scroll_changed)
                if hasattr(self._scroll_area, "scrolling_changed"):
                    self._scroll_area.scrolling_changed.connect(self.set_motion_paused)

        def _resume_motion_covers(self):
            if not self._motion_paused:
                return
            self._motion_paused = False
            for gid in list(self._anim_tiles):
                tile = self._active_tiles.get(gid)
                if tile is not None and hasattr(tile, "set_motion_paused"):
                    tile.set_motion_paused(False)

        def set_motion_paused(self, paused: bool):
            """Pause animated QMovie covers during active scroll glide or live zoom; resume ~120ms after settling."""
            if paused:
                self._motion_resume_timer.stop()
                if not self._motion_paused:
                    self._motion_paused = True
                    for gid in list(self._anim_tiles):
                        tile = self._active_tiles.get(gid)
                        if tile is not None and hasattr(tile, "set_motion_paused"):
                            tile.set_motion_paused(True)
            elif self._motion_paused:
                self._motion_resume_timer.start(120)

        def set_items(self, games: list, tile_factory, on_materialize=None, on_release=None, tile_rebinder=None, preserve_pool: bool = True):
            new_games = list(games or ())
            can_reuse = bool(preserve_pool and callable(tile_rebinder) and (self._active_tiles or self._tile_pool))
            self._last_sync_sig = None
            self._games = new_games
            self._gid_to_idx = {g["id"]: i for i, g in enumerate(self._games)}
            self._tile_factory = tile_factory
            self._tile_rebinder = tile_rebinder
            self._on_materialize = on_materialize
            self._on_release = on_release
            if not can_reuse:
                self.clear_tiles()
                self.sync_viewport()
                return
            self.sync_viewport(rebind_existing=True)

        def set_tile_dimensions(self, tw: int, th: int, rescale_cover: bool = True):
            ntw, nth = max(1, int(tw)), max(1, int(th))
            if ntw == self._tile_w and nth == self._tile_h:
                if rescale_cover:
                    self.refresh_tile_covers()
                return
            self._tile_w = ntw
            self._tile_h = nth
            self._last_sync_sig = None
            self.setUpdatesEnabled(False)
            try:
                for tile in self._active_tiles.values():
                    tile.set_tile_dimensions(ntw, nth, rescale_cover=rescale_cover)
                self.sync_viewport()
            finally:
                self.setUpdatesEnabled(True)
                self.update()

        def refresh_tile_covers(self):
            for tile in self._active_tiles.values():
                if hasattr(tile, "refresh_cover_pixmap"):
                    tile.refresh_cover_pixmap()

        def get_gid_y_range(self, gid: str):
            idx = self._gid_to_idx.get(gid)
            if idx is None:
                return None
            cols = max(1, int(self._last_layout.get("cols", 1)))
            row = idx // cols
            y = row * (self._tile_h + self._v_spacing)
            return y, y + self._tile_h

        def _on_scroll_changed(self, _val: int):
            if self._games and self.isVisible():
                self.sync_viewport()

        def resizeEvent(self, event):
            super().resizeEvent(event)
            if self._games:
                self.sync_viewport()

        def _viewport_metrics(self) -> tuple:
            vw = self.width()
            vh = 720
            sy = 0
            if self._scroll_area is not None:
                vp = self._scroll_area.viewport()
                if vp is not None:
                    if vw <= 0:
                        vw = max(self._tile_w, vp.width() - 48)
                    vh = max(self._tile_h, vp.height())
                bar_y = self._scroll_area.verticalScrollBar().value()
                content_w = self._scroll_area.widget()
                top_off = self.mapTo(content_w, QPoint(0, 0)).y() if content_w is not None else 0
                sy = max(0, bar_y - top_off)
            if vw <= 0:
                vw = max(self._tile_w, 960)
            return vw, vh, sy

        def sync_viewport(self, rebind_existing: bool = False):
            n = len(self._games)
            vw, vh, sy = self._viewport_metrics()
            lay = compute_virtual_grid_layout(
                item_count=n,
                viewport_width=vw,
                viewport_height=vh,
                scroll_y=sy,
                tile_w=self._tile_w,
                tile_h=self._tile_h,
                h_spacing=self._h_spacing,
                v_spacing=self._v_spacing,
                overscan_rows=self._overscan_rows,
            )
            self._last_layout = lay
            tot_h = max(0, int(lay["total_height"]))
            if self.minimumHeight() != tot_h or self.maximumHeight() != tot_h:
                self.setFixedHeight(tot_h)

            if n == 0 or self._tile_factory is None:
                self._last_sync_sig = None
                for old_gid in list(self._active_tiles.keys()):
                    tile = self._active_tiles.pop(old_gid)
                    if callable(self._on_release):
                        self._on_release(old_gid)
                    if hasattr(tile, "stop_timers"):
                        try:
                            tile.stop_timers()
                        except Exception:
                            pass
                    tile.hide()
                    if callable(self._tile_rebinder) and len(self._tile_pool) < self._max_pool:
                        self._tile_pool.append(tile)
                    else:
                        tile.deleteLater()
                return

            cols = lay["cols"]
            start_idx = lay["start_idx"]
            end_idx = lay["end_idx"]
            sync_sig = (cols, start_idx, end_idx, vw, self._tile_w, self._tile_h, n)
            if not rebind_existing and sync_sig == self._last_sync_sig and len(self._active_tiles) == (end_idx - start_idx):
                if self._anim_tiles:
                    for gid in list(self._anim_tiles):
                        tile = self._active_tiles.get(gid)
                        if tile is not None and hasattr(tile, "set_in_viewport"):
                            ty = tile.y()
                            tile.set_in_viewport((ty + self._tile_h > sy) and (ty < sy + vh))
                    self.rebalance_anim_budget()
                return
            self._last_sync_sig = sync_sig

            want_gids = {self._games[i]["id"] for i in range(start_idx, end_idx)}

            # Release off-screen tiles into recycle pool (preserve any tile currently undergoing inline rename)
            for old_gid in list(self._active_tiles.keys()):
                if old_gid not in want_gids:
                    tile = self._active_tiles[old_gid]
                    if getattr(getattr(tile, "title_w", None), "_editing", False):
                        continue
                    self._active_tiles.pop(old_gid, None)
                    self._anim_tiles.discard(old_gid)
                    if callable(self._on_release):
                        self._on_release(old_gid)
                    if hasattr(tile, "stop_timers"):
                        try:
                            tile.stop_timers()
                        except Exception:
                            pass
                    tile.hide()
                    if callable(self._tile_rebinder) and len(self._tile_pool) < self._max_pool:
                        self._tile_pool.append(tile)
                    else:
                        tile.deleteLater()

            # Materialize (or recycle from pool) & position visible + overscan tiles
            eff_hs = float(lay.get("h_gap", self._h_spacing))
            x_off = float(lay.get("x_offset", 0.0))
            col_step = float(self._tile_w) + eff_hs
            row_step = self._tile_h + self._v_spacing
            for i in range(start_idx, end_idx):
                g = self._games[i]
                gid = g["id"]
                tile = self._active_tiles.get(gid)
                if tile is None:
                    if self._tile_pool and callable(self._tile_rebinder):
                        tile = self._tile_pool.pop()
                        if tile.width() != self._tile_w or tile.height() != self._tile_h:
                            tile.set_tile_dimensions(self._tile_w, self._tile_h, rescale_cover=False)
                        self._tile_rebinder(tile, g)
                    else:
                        tile = self._tile_factory(g)
                        tile.setParent(self)
                    self._active_tiles[gid] = tile
                    if callable(self._on_materialize):
                        self._on_materialize(gid, tile)
                    tile.show()
                elif rebind_existing and callable(self._tile_rebinder):
                    if tile.width() != self._tile_w or tile.height() != self._tile_h:
                        tile.set_tile_dimensions(self._tile_w, self._tile_h, rescale_cover=False)
                    self._tile_rebinder(tile, g)
                    if callable(self._on_materialize):
                        self._on_materialize(gid, tile)
                    if not tile.isVisible():
                        tile.show()
                if getattr(tile, "_is_anim_cover", False):
                    self._anim_tiles.add(gid)
                else:
                    self._anim_tiles.discard(gid)
                if hasattr(tile, "set_motion_paused"):
                    tile.set_motion_paused(self._motion_paused)
                r = i // cols
                c = i % cols
                tx = int(round(x_off + c * col_step))
                ty = r * row_step
                if tile.x() != tx or tile.y() != ty or tile.width() != self._tile_w or tile.height() != self._tile_h:
                    tile.setGeometry(tx, ty, self._tile_w, self._tile_h)
                in_vp = (ty + self._tile_h > sy) and (ty < sy + vh)
                if hasattr(tile, "set_in_viewport"):
                    tile.set_in_viewport(in_vp)

            self.rebalance_anim_budget()

        def rebalance_anim_budget(self, hovered_gid: str = ""):
            """Prioritize hovered + viewport-center animated covers within the 8-tile concurrency cap (O(1) skip when none)."""
            if not self._anim_tiles or not self._active_tiles:
                return
            if len(self._anim_tiles) <= self._max_anim_covers:
                for gid in list(self._anim_tiles):
                    a_tile = self._active_tiles.get(gid)
                    if a_tile is not None and hasattr(a_tile, "set_anim_budget_allowed"):
                        a_tile.set_anim_budget_allowed(True)
                return
            _vw, vh, sy = self._viewport_metrics()
            vp_center_y = float(sy) + float(vh) * 0.5
            anim_candidates = []
            for gid in list(self._anim_tiles):
                tile = self._active_tiles.get(gid)
                if tile is None or not getattr(tile, "_is_anim_cover", False) or not getattr(tile, "_in_viewport", False):
                    continue
                is_hov = (bool(hovered_gid) and gid == hovered_gid) or getattr(tile, "_hovered", False)
                dist = abs((float(tile.y()) + float(self._tile_h) * 0.5) - vp_center_y)
                anim_candidates.append((0 if is_hov else 1, dist, tile))
            if not anim_candidates:
                return
            anim_candidates.sort(key=lambda x: (x[0], x[1]))
            for rank, (_pri, _dist, a_tile) in enumerate(anim_candidates):
                if hasattr(a_tile, "set_anim_budget_allowed"):
                    a_tile.set_anim_budget_allowed(rank < self._max_anim_covers)

        def trim_recycle_pool(self):
            """Free off-screen recycled tile widgets when minimized to tray while keeping active tiles intact."""
            while self._tile_pool:
                pt = self._tile_pool.pop()
                pt.hide()
                pt.deleteLater()

        def clear_tiles(self):
            for gid, tile in list(self._active_tiles.items()):
                if callable(self._on_release):
                    self._on_release(gid)
                if hasattr(tile, "stop_timers"):
                    try:
                        tile.stop_timers()
                    except Exception:
                        pass
                tile.hide()
                tile.deleteLater()
            self._active_tiles.clear()
            self._anim_tiles.clear()
            self._last_sync_sig = None
            while self._tile_pool:
                pt = self._tile_pool.pop()
                pt.hide()
                pt.deleteLater()

        def trigger_reveal(self):
            """Gently fade and lift only the currently visible materialized tiles (zero cost for off-screen items)."""
            for idx, tile in enumerate(self._active_tiles.values()):
                if hasattr(tile, "start_reveal_fade"):
                    tile.start_reveal_fade(delay_sec=min(0.06, idx * 0.008))

        def stop_timers(self):
            if hasattr(self, "_motion_resume_timer"):
                self._motion_resume_timer.stop()
            if self._scroll_area is not None:
                try:
                    self._scroll_area.verticalScrollBar().valueChanged.disconnect(self._on_scroll_changed)
                except Exception:
                    pass
                if hasattr(self._scroll_area, "scrolling_changed"):
                    try:
                        self._scroll_area.scrolling_changed.disconnect(self.set_motion_paused)
                    except Exception:
                        pass
            self.clear_tiles()

    class VirtualizedListView(QWidget):
        """Viewport-virtualized List View that only materializes visible + overscan GameListRow widgets."""
        def __init__(self, scroll_area, row_h: int = 76, v_spacing: int = 10, overscan_rows: int = 3, parent=None):
            super().__init__(parent)
            self._scroll_area = scroll_area
            self._row_h = max(48, int(row_h))
            self._v_spacing = max(0, int(v_spacing))
            self._overscan_rows = max(1, int(overscan_rows))
            self._games = []
            self._gid_to_idx = {}
            self._row_factory = None
            self._row_rebinder = None
            self._on_materialize = None
            self._on_release = None
            self._active_rows = {}  # gid -> GameListRow
            self._row_pool = []     # recycled off-screen GameListRow widgets
            self._last_sync_sig = None
            self._max_pool = 24
            self.setStyleSheet("background: transparent;")
            if self._scroll_area is not None:
                self._scroll_area.verticalScrollBar().valueChanged.connect(self._on_scroll_changed)

        def set_items(self, games: list, row_factory, on_materialize=None, on_release=None, row_rebinder=None, preserve_pool: bool = True):
            new_games = list(games or ())
            can_reuse = bool(preserve_pool and callable(row_rebinder) and (self._active_rows or self._row_pool))
            self._last_sync_sig = None
            self._games = new_games
            self._gid_to_idx = {g["id"]: i for i, g in enumerate(self._games)}
            self._row_factory = row_factory
            self._row_rebinder = row_rebinder
            self._on_materialize = on_materialize
            self._on_release = on_release
            if not can_reuse:
                self.clear_rows()
                self.sync_viewport()
                return
            self.sync_viewport(rebind_existing=True)

        def get_gid_y_range(self, gid: str):
            idx = self._gid_to_idx.get(gid)
            if idx is None:
                return None
            y = idx * (self._row_h + self._v_spacing)
            return y, y + self._row_h

        def _on_scroll_changed(self, _val: int):
            if self._games and self.isVisible():
                self.sync_viewport()

        def resizeEvent(self, event):
            super().resizeEvent(event)
            if self._games:
                self.sync_viewport()

        def _viewport_metrics(self) -> tuple:
            vw = self.width()
            vh = 720
            sy = 0
            if self._scroll_area is not None:
                vp = self._scroll_area.viewport()
                if vp is not None:
                    if vw <= 0:
                        vw = max(320, vp.width() - 48)
                    vh = max(self._row_h, vp.height())
                bar_y = self._scroll_area.verticalScrollBar().value()
                content_w = self._scroll_area.widget()
                top_off = self.mapTo(content_w, QPoint(0, 0)).y() if content_w is not None else 0
                sy = max(0, bar_y - top_off)
            if vw <= 0:
                vw = 820
            return vw, vh, sy

        def sync_viewport(self, rebind_existing: bool = False):
            n = len(self._games)
            vw, vh, sy = self._viewport_metrics()
            lay = compute_virtual_list_layout(
                item_count=n,
                viewport_height=vh,
                scroll_y=sy,
                row_h=self._row_h,
                v_spacing=self._v_spacing,
                overscan_rows=self._overscan_rows,
            )
            tot_h = max(0, int(lay["total_height"]))
            if self.minimumHeight() != tot_h or self.maximumHeight() != tot_h:
                self.setFixedHeight(tot_h)
            if n == 0 or self._row_factory is None:
                self._last_sync_sig = None
                for old_gid in list(self._active_rows.keys()):
                    row_w = self._active_rows.pop(old_gid)
                    if callable(self._on_release):
                        self._on_release(old_gid)
                    if hasattr(row_w, "stop_timers"):
                        try:
                            row_w.stop_timers()
                        except Exception:
                            pass
                    row_w.hide()
                    if callable(self._row_rebinder) and len(self._row_pool) < self._max_pool:
                        self._row_pool.append(row_w)
                    else:
                        row_w.deleteLater()
                return
            start_idx = lay["start_idx"]
            end_idx = lay["end_idx"]
            row_step = lay["row_step"]
            sync_sig = (start_idx, end_idx, vw, self._row_h, n)
            if not rebind_existing and sync_sig == self._last_sync_sig and len(self._active_rows) == (end_idx - start_idx):
                return
            self._last_sync_sig = sync_sig
            want_gids = {self._games[i]["id"] for i in range(start_idx, end_idx)}

            for old_gid in list(self._active_rows.keys()):
                if old_gid not in want_gids:
                    row_w = self._active_rows[old_gid]
                    if getattr(getattr(row_w, "title_w", None), "_editing", False):
                        continue
                    self._active_rows.pop(old_gid, None)
                    if callable(self._on_release):
                        self._on_release(old_gid)
                    if hasattr(row_w, "stop_timers"):
                        try:
                            row_w.stop_timers()
                        except Exception:
                            pass
                    row_w.hide()
                    if callable(self._row_rebinder) and len(self._row_pool) < self._max_pool:
                        self._row_pool.append(row_w)
                    else:
                        row_w.deleteLater()

            for i in range(start_idx, end_idx):
                g = self._games[i]
                gid = g["id"]
                row_w = self._active_rows.get(gid)
                if row_w is None:
                    if self._row_pool and callable(self._row_rebinder):
                        row_w = self._row_pool.pop()
                        self._row_rebinder(row_w, g)
                    else:
                        row_w = self._row_factory(g)
                        row_w.setParent(self)
                    self._active_rows[gid] = row_w
                    if callable(self._on_materialize):
                        self._on_materialize(gid, row_w)
                    row_w.show()
                elif rebind_existing and callable(self._row_rebinder):
                    self._row_rebinder(row_w, g)
                    if callable(self._on_materialize):
                        self._on_materialize(gid, row_w)
                    if not row_w.isVisible():
                        row_w.show()
                ty = i * row_step
                if row_w.x() != 0 or row_w.y() != ty or row_w.width() != vw or row_w.height() != self._row_h:
                    row_w.setGeometry(0, ty, vw, self._row_h)

        def trim_recycle_pool(self):
            """Free off-screen recycled row widgets when minimized to tray while keeping active rows intact."""
            while self._row_pool:
                pr = self._row_pool.pop()
                pr.hide()
                pr.deleteLater()

        def clear_rows(self):
            for gid, row_w in list(self._active_rows.items()):
                if callable(self._on_release):
                    self._on_release(gid)
                if hasattr(row_w, "stop_timers"):
                    try:
                        row_w.stop_timers()
                    except Exception:
                        pass
                row_w.hide()
                row_w.deleteLater()
            self._active_rows.clear()
            self._last_sync_sig = None
            while self._row_pool:
                pr = self._row_pool.pop()
                pr.hide()
                pr.deleteLater()

        def stop_timers(self):
            if self._scroll_area is not None:
                try:
                    self._scroll_area.verticalScrollBar().valueChanged.disconnect(self._on_scroll_changed)
                except Exception:
                    pass
            self.clear_rows()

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

    class InlineTitleWidget(QWidget):
        renamed = Signal(str)
        edit_finished = Signal()
        _FONT_CACHE = {}
        _FM_CACHE = {}

        @classmethod
        def _get_font_and_fm(cls, family: str):
            f = cls._FONT_CACHE.get(family)
            if f is None:
                f = QFont(family)
                f.setPixelSize(15)
                f.setWeight(QFont.Weight.ExtraBold)
                cls._FONT_CACHE[family] = f
                cls._FM_CACHE[family] = QFontMetrics(f)
            return f, cls._FM_CACHE[family]

        def __init__(self, full_title: str, max_px: int = 236, muted: bool = False, font_family: str = "Default", accent: str = "#a855f7", centered: bool = False, parent=None):
            super().__init__(parent)
            self.full_title = full_title
            self.max_px = max_px
            self._centered = bool(centered)
            self._editing = False
            self._guard = False
            self._last_elided_sig = None

            self._lay = QHBoxLayout(self)
            self._lay.setContentsMargins(0, 0, 0, 0)
            self._lay.setSpacing(0)

            self._font_family = font_family if (font_family and font_family != "Default") else "Segoe UI"
            self._muted = bool(muted)
            self._accent = accent
            self._title_font, self._title_fm = self._get_font_and_fm(self._font_family)
            self.lbl = QLabel()
            self.lbl.setFont(self._title_font)
            self.lbl.setMinimumWidth(0)
            self.lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            if self._centered:
                self.lbl.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter)
            self.lbl.setToolTip(full_title)
            col = "#cbd5e1" if muted else "#ffffff"
            self.lbl.setStyleSheet(
                f"color: {col}; background: transparent; border: none;"
            )
            self._apply_elided()
            self._lay.addWidget(self.lbl)
            self.edit = None  # Lazily created on first start_edit() to cut per-tile widget count & RAM

        def _ensure_edit(self):
            if self.edit is not None:
                return self.edit
            ed = QLineEdit(self.full_title)
            ed.setFixedHeight(25)
            if self._centered:
                ed.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            ed.setStyleSheet(
                f"QLineEdit {{ background: #0d0c16; color: #ffffff; border: 1.5px solid {self._accent}; border-radius: 6px; padding: 0 6px; font-size: 13.5px; font-weight: 600; }}"
            )
            ed.hide()
            ed.returnPressed.connect(self._commit)
            ed.editingFinished.connect(self._commit)
            ed.installEventFilter(self)
            self._lay.addWidget(ed)
            self.edit = ed
            return ed

        def eventFilter(self, obj, event):
            if self.edit is not None and obj is self.edit and self._editing and event.type() == QEvent.Type.KeyPress:
                if event.key() == Qt.Key.Key_Escape:
                    self._cancel()
                    return True
            return super().eventFilter(obj, event)

        def set_appearance(self, font_family: str = None, muted: bool = None, accent: str = None):
            changed_font = False
            if font_family is not None:
                eff_fam = font_family if (font_family and font_family != "Default") else "Segoe UI"
                if eff_fam != getattr(self, "_font_family", "Segoe UI"):
                    self._font_family = eff_fam
                    self._title_font, self._title_fm = self._get_font_and_fm(eff_fam)
                    self.lbl.setFont(self._title_font)
                    changed_font = True
            if muted is not None and bool(muted) != getattr(self, "_muted", False):
                self._muted = bool(muted)
                col = "#cbd5e1" if self._muted else "#ffffff"
                self.lbl.setStyleSheet(f"color: {col}; background: transparent; border: none;")
            if accent is not None and accent != getattr(self, "_accent", "#a855f7"):
                self._accent = accent
                if self.edit is not None:
                    self.edit.setStyleSheet(
                        f"QLineEdit {{ background: #0d0c16; color: #ffffff; border: 1.5px solid {accent}; border-radius: 6px; padding: 0 6px; font-size: 13.5px; font-weight: 600; }}"
                    )
            if changed_font and not self._editing:
                self._last_elided_sig = None
                self._apply_elided()

        def _apply_elided(self):
            live_w = self.width() - 2 if self.width() > 40 else self.max_px
            eff_w = max(40, min(self.max_px, live_w))
            sig = (self.full_title, eff_w, self._font_family)
            if self._last_elided_sig == sig:
                return
            self._last_elided_sig = sig
            self.lbl.setText(self._title_fm.elidedText(self.full_title, Qt.TextElideMode.ElideRight, eff_w))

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
            ed = self._ensure_edit()
            self._editing = True
            self._guard = False
            ed.setText(self.full_title)
            self.lbl.hide()
            ed.show()
            ed.setFocus()
            ed.selectAll()

        def _commit(self):
            if not self._editing or self._guard:
                return
            self._guard = True
            self._editing = False
            new_name = self.edit.text().strip() if self.edit is not None else ""
            if self.edit is not None:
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
            if self.edit is not None:
                self.edit.hide()
            self.lbl.show()
            self.edit_finished.emit()

    class FullCoverTile(QFrame):
        """Ultra-light icon-focused glass tile with on-demand hover transitions."""
        tile_clicked = Signal(str, object)
        tile_reordered = Signal(str, str)
        inspect_requested = Signal(str)
        tile_hovered = Signal(str)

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
            tile_scale: int = 100,
            tile_aspect: str = "portrait",
            anim_cover_mode: str = "always",
            window_active: bool = True,
            parent=None,
        ):
            super().__init__(parent)
            self.game = game
            self.gid = game["id"]
            self.theme = theme
            self.is_running = is_running
            self.is_missing = is_missing
            self.is_selected = is_selected
            self.is_focused = False
            self.allow_reorder = allow_reorder
            self.glass_blur = int(glass_blur)
            self.tile_font = tile_font
            self.tile_aspect = tile_aspect if tile_aspect in TILE_ASPECT_MODES else "portrait"
            self.anim_cover_mode = anim_cover_mode if anim_cover_mode in ANIMATED_COVER_MODES else "always"
            self._win_anim_active = bool(window_active)
            self._in_viewport = True
            self._anim_budget_ok = True
            self._motion_paused = False

            tw, th = compute_tile_dimensions(tile_scale, self.tile_aspect)
            self.setFixedSize(tw, th)
            self.setAcceptDrops(allow_reorder)
            self.setCursor(Qt.CursorShape.OpenHandCursor if allow_reorder else Qt.CursorShape.PointingHandCursor)

            self._hovered = False
            self._hover_t = 0.0
            self._glint_t = 1.0
            self._pressed = False
            self._press_t = 0.0
            self._launch_pulse_t = 0.0
            self._ripple_t = 1.0
            self._ripple_pos = QPointF(0.0, 0.0)
            self._fav_pop_t = 1.0
            self._cover_fade_t = 1.0
            self._reveal_t = 1.0
            self._reveal_delay = 0.0
            self._play_pulse_phase = 0.0
            self._play_pulse_accum = 0.0
            self._is_alive = True
            self._movie = None
            self._movie_src_size = (0, 0)
            self._movie_last_paint_ts = 0.0
            self._anim_key = ("tile", id(self))
            self.destroyed.connect(lambda _o=None, k=self._anim_key: _SMOOTH_CLOCK.remove(k))
            self._press_pos = None
            self._clip_cache_key = None
            self._clip_cache_path = None
            self._dark_grad_h = -1.0
            self._dark_grad_brush = None
            self._card_grad_key = None
            self._card_grad_brush = None

            self._dpr = _get_effective_dpr(self)
            _cov0 = game.get("cover_path", "")
            _cov0_mt = _safe_mtime_ns(_cov0)
            self._cover_baked = True
            self._cover_sig = (_cov0, tw, th, bool(is_missing), _cov0_mt, int(round(self._dpr * 100)), True)
            self.cover_pm = (
                request_async_cover_pixmap(
                    _cov0, tw, th, bool(is_missing), self._on_async_cover_loaded, dpr=self._dpr, baked=True
                )
                if _cov0_mt > 0
                else None
            )
            self._is_anim_cover = bool(not self.is_missing and _cov0_mt > 0 and is_animated_image_file(_cov0))
            self._icon_sig = (game.get("icon_path", ""), game.get("exe_path", ""), bool(is_missing))
            self.icon_large = None
            if self.cover_pm is None and _cov0_mt <= 0:
                self.icon_large = request_async_tile_icon(
                    self._icon_sig[0], self._icon_sig[1], self._icon_sig[2], self._on_async_icon_loaded
                )
            self._initials = "".join(word[0] for word in self.game["name"].split()[:2]).upper() or "G"
            if not hasattr(FullCoverTile, "_SHARED_FONT_INITIALS"):
                FullCoverTile._SHARED_FONT_INITIALS = QFont("Segoe UI", 30, QFont.Weight.Bold)
                FullCoverTile._SHARED_FONT_PILL = QFont("Segoe UI", 8, QFont.Weight.Bold)
                FullCoverTile._SHARED_FM_PILL = QFontMetrics(FullCoverTile._SHARED_FONT_PILL)
                FullCoverTile._SHARED_PEN_IDLE_BORDER = QPen(QColor(255, 255, 255, 40), 1.0)
                FullCoverTile._SHARED_PEN_FOCUS_BORDER = QPen(QColor("#38bdf8"), 2.1)
                FullCoverTile._SHARED_COL_INITIALS = QColor(255, 255, 255, 130)
                FullCoverTile._SHARED_SRC_PILLS = {
                    "steam": ("Steam", QColor(37, 99, 235, 205), QColor("#e2e8f0"), FullCoverTile._SHARED_FM_PILL.horizontalAdvance("Steam") + 14),
                    "epic": ("Epic", QColor(51, 65, 85, 225), QColor("#f1f5f9"), FullCoverTile._SHARED_FM_PILL.horizontalAdvance("Epic") + 14),
                    "gog": ("GOG", QColor(126, 34, 206, 215), QColor("#f3e8ff"), FullCoverTile._SHARED_FM_PILL.horizontalAdvance("GOG") + 14),
                    "riot": ("Riot", QColor(185, 28, 28, 220), QColor("#fee2e2"), FullCoverTile._SHARED_FM_PILL.horizontalAdvance("Riot") + 14),
                    "xbox": ("Xbox", QColor(21, 128, 61, 220), QColor("#dcfce7"), FullCoverTile._SHARED_FM_PILL.horizontalAdvance("Xbox") + 14),
                    "ubisoft": ("Ubisoft", QColor(14, 116, 144, 220), QColor("#cffafe"), FullCoverTile._SHARED_FM_PILL.horizontalAdvance("Ubisoft") + 14),
                    "ea": ("EA", QColor(220, 38, 38, 220), QColor("#fee2e2"), FullCoverTile._SHARED_FM_PILL.horizontalAdvance("EA") + 14),
                    "battlenet": ("Battle.net", QColor(29, 78, 216, 220), QColor("#dbeafe"), FullCoverTile._SHARED_FM_PILL.horizontalAdvance("Battle.net") + 14),
                }
            self._font_initials = FullCoverTile._SHARED_FONT_INITIALS
            self._font_pill = FullCoverTile._SHARED_FONT_PILL
            self._star_pm = svg_pixmap("star_fill", "#facc15", 14, 14)
            self._cached_pills = []
            self._accent_qcolor = QColor(self.theme["accent"])
            self._btn_qcolor = QColor(self.theme["btn"])
            self._rebuild_paint_cache()

            self._build_overlay_controls()

        def _want_cover_movie(self) -> bool:
            if not self._is_anim_cover or self.is_missing or self.anim_cover_mode == "off":
                return False
            if self._motion_paused or not self._in_viewport or not self.isVisible():
                return False
            if not self._anim_budget_ok and not self._hovered:
                return False
            if self.anim_cover_mode == "always":
                return self._win_anim_active
            return self._hovered

        def set_motion_paused(self, paused: bool):
            val = bool(paused)
            if self._motion_paused == val:
                return
            self._motion_paused = val
            if self._want_cover_movie():
                self._start_cover_movie()
            elif self._movie is not None:
                try:
                    self._movie.setPaused(True)
                except Exception:
                    pass

        def set_anim_budget_allowed(self, allowed: bool):
            val = bool(allowed)
            if self._anim_budget_ok == val:
                return
            self._anim_budget_ok = val
            if self._want_cover_movie():
                self._start_cover_movie()
            elif self._movie is not None:
                try:
                    self._movie.setPaused(True)
                except Exception:
                    pass

        def _apply_movie_scaled_size(self, mv=None):
            target_mv = mv if mv is not None else self._movie
            if target_mv is None:
                return
            if self._movie_src_size[0] <= 0 or self._movie_src_size[1] <= 0:
                return
            sw, sh = compute_movie_scaled_size(
                self._movie_src_size[0], self._movie_src_size[1], self.width(), self.height()
            )
            try:
                target_mv.setScaledSize(QSize(sw, sh))
            except Exception:
                pass

        def _on_movie_frame(self, _frame_num: int = 0):
            if not self.isVisible():
                return
            now = time.monotonic()
            # Cap animated cover repaints to ~30 FPS per tile so high-tick GIFs/WebPs stay lightweight
            if (now - self._movie_last_paint_ts) < 0.032:
                return
            self._movie_last_paint_ts = now
            self.update()

        def _start_cover_movie(self):
            if not self._is_anim_cover or self.is_missing or self.anim_cover_mode == "off":
                return
            if self._movie is not None:
                try:
                    if self._movie.state() == QMovie.MovieState.Paused:
                        self._movie.setPaused(False)
                    elif self._movie.state() != QMovie.MovieState.Running:
                        self._movie.start()
                except Exception:
                    pass
                return
            cov_p = self._cover_sig[0]
            if not cov_p or not os.path.isfile(cov_p):
                return
            self._movie_src_size = _get_cached_movie_dimensions(cov_p, self._cover_sig[4])
            try:
                mv = QMovie(cov_p, parent=self)
                if not mv.isValid():
                    mv.deleteLater()
                    return
                mv.setCacheMode(QMovie.CacheMode.CacheNone)
                self._apply_movie_scaled_size(mv)
                mv.frameChanged.connect(self._on_movie_frame)
                mv.error.connect(self._on_movie_error)
                mv.start()
                self._movie = mv
            except Exception:
                self._movie = None

        def _on_movie_error(self, _err=None):
            self._is_anim_cover = False
            self._stop_cover_movie()
            self.update()

        def _stop_cover_movie(self):
            mv = self._movie
            self._movie = None
            if mv is not None:
                for _sig, _fn in ((mv.frameChanged, self._on_movie_frame), (mv.error, self._on_movie_error)):
                    try:
                        _sig.disconnect(_fn)
                    except Exception:
                        pass
                try:
                    mv.stop()
                    mv.deleteLater()
                except Exception:
                    pass

        def set_in_viewport(self, in_viewport: bool):
            """Pause off-screen overscan animated covers and resume as soon as scrolled into view."""
            val = bool(in_viewport)
            if self._in_viewport == val:
                return
            self._in_viewport = val
            if self._want_cover_movie():
                self._start_cover_movie()
            elif self._movie is not None:
                try:
                    self._movie.setPaused(True)
                except Exception:
                    self._stop_cover_movie()

        def set_window_anim_state(self, visible: bool, active: bool):
            """Pause animated covers when window loses focus and stop/free decoders when hidden to tray."""
            self._win_anim_active = bool(visible and active)
            if not visible:
                self._stop_cover_movie()
                return
            if self._want_cover_movie():
                self._start_cover_movie()
            elif self._movie is not None:
                try:
                    self._movie.setPaused(True)
                except Exception:
                    self._stop_cover_movie()

        def stop_timers(self):
            self._is_alive = False
            self._stop_cover_movie()
            _SMOOTH_CLOCK.remove(self._anim_key)

        def hideEvent(self, event):
            self._stop_cover_movie()
            _SMOOTH_CLOCK.remove(self._anim_key)
            self._hovered = False
            self._hover_t = 0.0
            self._pressed = False
            self._press_t = 0.0
            self._glint_t = 1.0
            self._ripple_t = 1.0
            self._launch_pulse_t = 0.0
            super().hideEvent(event)

        def showEvent(self, event):
            super().showEvent(event)
            if self.is_running:
                _SMOOTH_CLOCK.add(self._anim_key, self._step_hover)
            if self._want_cover_movie():
                QTimer.singleShot(0, self._deferred_start_movie)

        def _deferred_start_movie(self):
            if not getattr(self, "_is_alive", False):
                return
            try:
                if self._want_cover_movie():
                    self._start_cover_movie()
            except RuntimeError:
                pass

        def start_reveal_fade(self, delay_sec: float = 0.0):
            self._reveal_t = 0.0
            self._reveal_delay = max(0.0, float(delay_sec))
            _SMOOTH_CLOCK.add(self._anim_key, self._step_hover)

        def trigger_launch_pulse(self):
            self._launch_pulse_t = 1.0
            _SMOOTH_CLOCK.add(self._anim_key, self._step_hover)

        def _step_hover(self, dt: float) -> bool:
            keep = False
            visual_changed = False
            prof = _ACTIVE_MOTION_PROFILE
            target = 1.0 if self._hovered else 0.0
            if abs(target - self._hover_t) >= 0.008:
                visual_changed = True
                if prof["hover_speed"] == 26.0:
                    self._hover_t = exp_damp(self._hover_t, target, 26.0, dt)
                else:
                    self._hover_t = exp_damp(self._hover_t, target, float(prof["hover_speed"]), dt)
                if abs(target - self._hover_t) < 0.008:
                    self._hover_t = target
                else:
                    keep = True
            elif self._hover_t != target:
                self._hover_t = target
                visual_changed = True

            if self._glint_t < 1.0:
                visual_changed = True
                gdur = float(prof["glint_dur"])
                if gdur <= 0.0:
                    self._glint_t = 1.0
                else:
                    self._glint_t = min(1.0, self._glint_t + dt / gdur)
                    if self._glint_t < 1.0:
                        keep = True

            p_target = 1.0 if self._pressed else 0.0
            if abs(p_target - self._press_t) >= 0.01:
                visual_changed = True
                self._press_t = exp_damp(self._press_t, p_target, float(prof["press_speed"]), dt)
                if abs(p_target - self._press_t) < 0.01:
                    self._press_t = p_target
                else:
                    keep = True
            elif self._press_t != p_target:
                self._press_t = p_target
                visual_changed = True

            if self._launch_pulse_t > 0.0:
                visual_changed = True
                self._launch_pulse_t = max(0.0, self._launch_pulse_t - dt / 0.40)
                if self._launch_pulse_t > 0.0:
                    keep = True

            if self._ripple_t < 1.0:
                visual_changed = True
                rdur = max(0.10, float(prof["ripple_dur"]))
                self._ripple_t = min(1.0, self._ripple_t + dt / rdur)
                if self._ripple_t < 1.0:
                    keep = True

            if self._fav_pop_t < 1.0:
                visual_changed = True
                self._fav_pop_t = min(1.0, self._fav_pop_t + dt / 0.28)
                if self._fav_pop_t < 1.0:
                    keep = True

            if self._cover_fade_t < 1.0:
                visual_changed = True
                self._cover_fade_t = min(1.0, self._cover_fade_t + dt / 0.18)
                if self._cover_fade_t < 1.0:
                    keep = True

            if self._reveal_t < 1.0:
                if self._reveal_delay > 0.0:
                    self._reveal_delay = max(0.0, self._reveal_delay - dt)
                    keep = True
                else:
                    visual_changed = True
                    self._reveal_t = min(1.0, self._reveal_t + dt / 0.15)
                    if self._reveal_t < 1.0:
                        keep = True

            if self.is_running and self.isVisible():
                self._play_pulse_phase = (self._play_pulse_phase + dt * 3.2) % (2.0 * math.pi)
                if not visual_changed:
                    self._play_pulse_accum += dt
                    if self._play_pulse_accum >= 0.06:
                        self._play_pulse_accum = 0.0
                        self.update(QRect(0, 0, self.width(), 38))
                    return True
                keep = True

            if visual_changed or not keep:
                self.update()
            return keep

        def _on_async_icon_loaded(self, cache_key: tuple, pm):
            if not getattr(self, "_is_alive", False) or pm is None:
                return
            if self.cover_pm is not None and not self.cover_pm.isNull():
                return
            target = self._icon_sig[0] if (self._icon_sig[0] and os.path.isfile(self._icon_sig[0])) else self._icon_sig[1]
            if cache_key[1] != target or bool(cache_key[3]) != bool(self._icon_sig[2]):
                return
            self.icon_large = pm
            try:
                self.update()
            except RuntimeError:
                pass

        def _on_async_cover_loaded(self, ckey: tuple, pm):
            if not getattr(self, "_is_alive", False):
                return
            cov_p, mt, tw, th, is_m = ckey[:5]
            dpr_q = ckey[5] if len(ckey) >= 6 else 100
            baked_f = bool(ckey[6]) if len(ckey) >= 7 else False
            if self._cover_sig != (cov_p, tw, th, is_m, mt, dpr_q, baked_f):
                return
            if pm is None:
                if self.icon_large is None:
                    self.icon_large = request_async_tile_icon(
                        self._icon_sig[0], self._icon_sig[1], self._icon_sig[2], self._on_async_icon_loaded
                    )
                    self.update()
                return
            self.cover_pm = pm
            self._cover_baked = baked_f
            self._cover_fade_t = 0.0
            _SMOOTH_CLOCK.add(self._anim_key, self._step_hover)
            self.update()

        def _rebuild_paint_cache(self):
            """Precompute static pill metadata & QColor objects outside paintEvent()."""
            custom_col = (self.game.get("custom_color") or "").strip()
            self._accent_qcolor = QColor(custom_col or self.theme["accent"])
            self._btn_qcolor = QColor(self.theme["btn"])
            fm_pill = FullCoverTile._SHARED_FM_PILL
            pills = []
            if self.is_missing:
                pills.append(("MISSING", QColor(234, 88, 12, 240), QColor("#fff7ed"), False, fm_pill.horizontalAdvance("MISSING") + 14))
            elif self.is_running:
                pills.append(("● PLAYING", QColor(22, 101, 52, 230), QColor("#bbf7d0"), True, fm_pill.horizontalAdvance("● PLAYING") + 14))
            elif self.is_selected:
                pills.append(("✓ Selected", QColor(126, 34, 206, 240), QColor("#ffffff"), False, fm_pill.horizontalAdvance("✓ Selected") + 14))
            else:
                _src = (self.game.get("source") or "").lower()
                _sp = FullCoverTile._SHARED_SRC_PILLS.get(_src)
                if _sp is not None:
                    pills.append((_sp[0], _sp[1], _sp[2], False, _sp[3]))
            v_cnt = len(self.game.get("variants") or [])
            if v_cnt > 0:
                v_lbl = f"{v_cnt + 1}v" if self.width() < 205 else f"{v_cnt + 1} versions"
                pills.append((v_lbl, QColor(15, 118, 110, 225), QColor("#ccfbf1"), False, fm_pill.horizontalAdvance(v_lbl) + 14))
            self._cached_pills = pills

        def set_selected(self, selected: bool):
            val = bool(selected)
            if self.is_selected == val:
                return
            self.is_selected = val
            self._rebuild_paint_cache()
            self.update()

        def set_focused(self, focused: bool):
            val = bool(focused)
            if self.is_focused == val:
                return
            self.is_focused = val
            self.update()

        def rebind_game(
            self,
            game: dict,
            is_running: bool,
            is_missing: bool,
            is_selected: bool,
            allow_reorder: bool = False,
            is_focused: bool = False,
            theme: dict = None,
            glass_blur: int = None,
            anim_cover_mode: str = None,
            window_active: bool = None,
            tile_font: str = None,
        ):
            """Recycle an off-screen FullCoverTile for a different game record with zero widget allocation."""
            self._is_alive = True
            self._hovered = False
            self._hover_t = 0.0
            self._pressed = False
            self._press_t = 0.0
            self._press_pos = None
            self._ripple_t = 1.0
            self._glint_t = 1.0
            self._fav_pop_t = 1.0
            self._reveal_t = 1.0
            self._reveal_delay = 0.0
            self._anim_budget_ok = True
            self.gid = game["id"]
            if theme is not None:
                self.theme = theme
            if tile_font is not None:
                self.tile_font = tile_font
            if glass_blur is not None:
                self.glass_blur = int(glass_blur)
            if hasattr(self, "title_w"):
                self.title_w.set_appearance(
                    font_family=self.tile_font,
                    muted=bool(is_missing),
                    accent=self.theme["accent"],
                )
            if anim_cover_mode is not None and anim_cover_mode in ANIMATED_COVER_MODES:
                self.anim_cover_mode = anim_cover_mode
            if window_active is not None:
                self._win_anim_active = bool(window_active)
            self.allow_reorder = bool(allow_reorder)
            self.setAcceptDrops(self.allow_reorder)
            self.setCursor(Qt.CursorShape.OpenHandCursor if self.allow_reorder else Qt.CursorShape.PointingHandCursor)
            self.is_focused = bool(is_focused)
            self.game = game  # Avoid triggering favorite pop on recycle
            self.refresh_state(game, is_running, is_missing, is_selected)

        def refresh_state(self, game: dict, is_running: bool, is_missing: bool, is_selected: bool):
            """Update tile metadata, badges, star icon, and playing status in place without rebuilding the widget."""
            self._is_alive = True
            prev_fav = bool(self.game.get("favorite"))
            prev_gid = self.gid
            prev_had_cov = self.cover_pm is not None and not self.cover_pm.isNull()
            self.game = game
            self.gid = game["id"]
            self.is_running = bool(is_running)
            self.is_missing = bool(is_missing)
            self.is_selected = bool(is_selected)
            need_anim = False
            if prev_gid == self.gid and bool(game.get("favorite")) and not prev_fav:
                self._fav_pop_t = 0.0
                need_anim = True
            if self.is_running and self.isVisible():
                need_anim = True
            self._dpr = _get_effective_dpr(self)
            dpr_q = int(round(self._dpr * 100))
            _cov_p = game.get("cover_path", "")
            _cov_mt = _safe_mtime_ns(_cov_p)
            new_cov_sig = (_cov_p, self.width(), self.height(), self.is_missing, _cov_mt, dpr_q, True)
            if new_cov_sig != self._cover_sig:
                self._stop_cover_movie()
                self._cover_sig = new_cov_sig
                self._cover_baked = True
                self.cover_pm = (
                    request_async_cover_pixmap(
                        new_cov_sig[0],
                        new_cov_sig[1],
                        new_cov_sig[2],
                        new_cov_sig[3],
                        self._on_async_cover_loaded,
                        dpr=self._dpr,
                        baked=True,
                    )
                    if _cov_mt > 0
                    else None
                )
                self._is_anim_cover = bool(not self.is_missing and _cov_mt > 0 and is_animated_image_file(new_cov_sig[0]))
                if self.cover_pm is not None and not self.cover_pm.isNull() and (not prev_had_cov or new_cov_sig[0]):
                    self._cover_fade_t = 0.0 if prev_gid == self.gid else 1.0
                    if self._cover_fade_t < 1.0:
                        need_anim = True
                if self._want_cover_movie():
                    self._start_cover_movie()
            if need_anim:
                _SMOOTH_CLOCK.add(self._anim_key, self._step_hover)
            new_ic_sig = (game.get("icon_path", ""), game.get("exe_path", ""), self.is_missing)
            if self.cover_pm is None and self._cover_sig[4] <= 0 and (new_ic_sig != self._icon_sig or self.icon_large is None):
                self._icon_sig = new_ic_sig
                self.icon_large = request_async_tile_icon(
                    new_ic_sig[0], new_ic_sig[1], new_ic_sig[2], self._on_async_icon_loaded
                )
            new_name = game.get("name", "Untitled Game")
            self._initials = "".join(word[0] for word in new_name.split()[:2]).upper() or "G"
            if hasattr(self, "title_w") and self.title_w.full_title != new_name:
                self.title_w.full_title = new_name
                self.title_w.lbl.setToolTip(new_name)
                self.title_w._apply_elided()
            if hasattr(self, "meta_lbl"):
                pt_sec = int(game.get("playtime_sec", 0))
                lp = game.get("last_played")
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
                if getattr(self, "_meta_text_cache", None) != meta_txt:
                    self._meta_text_cache = meta_txt
                    self.meta_lbl.setText(meta_txt)
                    self.meta_lbl.setVisible(bool(meta_txt))
                if getattr(self, "_meta_missing_cache", None) != self.is_missing:
                    self._meta_missing_cache = self.is_missing
                    self.meta_lbl.setStyleSheet(
                        f"color: {'#fdba74' if self.is_missing else '#cbd5e1'}; font-size: 11px; font-weight: 600; background: transparent; border: none;"
                    )
            self._card_grad_key = None
            self._rebuild_paint_cache()
            self.update()

        def _apply_responsive_chrome(self, tw: int):
            compact = tw < 205
            side_m = 10 if compact else 14
            if hasattr(self, "_main_lay"):
                self._main_lay.setContentsMargins(side_m, 10 if compact else 12, side_m, 9 if compact else 13)
                self._main_lay.setSpacing(3 if compact else 5)
            if hasattr(self, "title_w"):
                new_max = max(96, tw - (side_m * 2 + 4))
                if self.title_w.max_px != new_max:
                    self.title_w.max_px = new_max
                    self.title_w._apply_elided()

        def set_tile_dimensions(self, tw: int, th: int, rescale_cover: bool = True):
            if self.width() == tw and self.height() == th:
                if rescale_cover:
                    self.refresh_cover_pixmap()
                return
            self.setFixedSize(tw, th)
            if rescale_cover:
                self.refresh_cover_pixmap()
            self._apply_responsive_chrome(tw)

        def refresh_cover_pixmap(self):
            tw, th = self.width(), self.height()
            self._dpr = _get_effective_dpr(self)
            dpr_q = int(round(self._dpr * 100))
            cov_p = self.game.get("cover_path", "")
            cov_mt = _safe_mtime_ns(cov_p)
            new_cov_sig = (cov_p, tw, th, self.is_missing, cov_mt, dpr_q, True)
            if new_cov_sig != self._cover_sig:
                self._cover_sig = new_cov_sig
                self._cover_baked = True
                pm_hit = (
                    request_async_cover_pixmap(
                        cov_p, tw, th, self.is_missing, self._on_async_cover_loaded, dpr=self._dpr, baked=True
                    )
                    if cov_mt > 0
                    else None
                )
                if pm_hit is not None or cov_mt <= 0:
                    self.cover_pm = pm_hit
            self._rebuild_paint_cache()
            if self._movie is not None:
                self._apply_movie_scaled_size()
            self.update()

        def _build_overlay_controls(self):
            lay = QVBoxLayout(self)
            self._main_lay = lay
            lay.setContentsMargins(15, 13, 15, 15)
            lay.setSpacing(6)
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
            self._glint_t = 0.0
            self.tile_hovered.emit(self.gid)
            if self._want_cover_movie():
                self._start_cover_movie()
            _SMOOTH_CLOCK.add(self._anim_key, self._step_hover)
            self.update()
            super().enterEvent(event)

        def _sync_hover_after_edit(self):
            if not self.underMouse():
                self._hovered = False
                if self.anim_cover_mode == "hover":
                    self._stop_cover_movie()
                _SMOOTH_CLOCK.add(self._anim_key, self._step_hover)
                self.update()

        def leaveEvent(self, event):
            self._hovered = False
            self._pressed = False
            self.tile_hovered.emit("")
            if self.anim_cover_mode == "hover":
                self._stop_cover_movie()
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
                self._ripple_pos = event.position()
                self._ripple_t = 0.0
                self._pressed = True
                _SMOOTH_CLOCK.add(self._anim_key, self._step_hover)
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
                self._pressed = False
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
            if self._pressed:
                self._pressed = False
                _SMOOTH_CLOCK.add(self._anim_key, self._step_hover)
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
            if self._reveal_t < 1.0:
                rv = ease_out_cubic(self._reveal_t)
                p.setOpacity(max(0.05, rv))
                p.translate(0.0, 8.0 * (1.0 - rv))
            if self._press_t > 0.005:
                sc = 1.0 - 0.03 * self._press_t
                p.translate(w * 0.5, h * 0.5)
                p.scale(sc, sc)
                p.translate(-w * 0.5, -h * 0.5)
            ht = ease_out_cubic(self._hover_t)
            lift_max = max(0.0, min(2.4, float(_ACTIVE_MOTION_PROFILE["lift_px"])))
            inset_x = 3.0 - 1.4 * ht
            base_top = 1.6 + lift_max if lift_max > 0.01 else 2.6
            base_bot = 2.6
            if lift_max > 0.01 and ht > 0.005:
                p.translate(0.0, -lift_max * ht)
            rect = QRectF(inset_x, base_top, w - inset_x * 2.0, h - base_top - base_bot)
            movie_frame = None
            if self._movie is not None and self._movie.state() in (QMovie.MovieState.Running, QMovie.MovieState.Paused):
                cur_fr = self._movie.currentPixmap()
                if not cur_fr.isNull():
                    movie_frame = cur_fr

            has_static_baked_cover = bool(
                movie_frame is None
                and self.cover_pm is not None
                and not self.cover_pm.isNull()
                and getattr(self, "_cover_baked", False)
            )
            need_clip = not (
                has_static_baked_cover
                and self._cover_fade_t >= 1.0
                and ht <= 0.02
                and not (0.0 < self._glint_t < 1.0)
                and self.glass_blur <= 0
                and self._ripple_t >= 1.0
                and self._launch_pulse_t <= 0.01
            )
            if need_clip:
                ckey = (w, h, round(inset_x, 1), round(base_top, 1))
                if self._clip_cache_key != ckey or self._clip_cache_path is None:
                    clip = QPainterPath()
                    clip.addRoundedRect(rect, 14, 14)
                    self._clip_cache_key = ckey
                    self._clip_cache_path = clip
                p.setClipPath(self._clip_cache_path)

            custom_col = (self.game.get("custom_color") or "").strip()
            accent_hex = custom_col or self.theme["accent"]

            # 1) Cached gradient card background (skipped when opaque pre-baked cover fills card)
            if not (has_static_baked_cover and self._cover_fade_t >= 1.0):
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

            if self.cover_pm is not None and not self.cover_pm.isNull():
                draw_pm = self.cover_pm
                src_rect = QRectF(0.0, 0.0, float(draw_pm.width()), float(draw_pm.height()))
                if movie_frame is not None:
                    draw_pm = movie_frame
                    sx, sy, sw, sh = compute_center_crop_rect(
                        movie_frame.width(), movie_frame.height(), rect.width(), rect.height()
                    )
                    src_rect = QRectF(sx, sy, sw, sh)
                if self._cover_fade_t < 1.0:
                    p.save()
                    p.setOpacity(p.opacity() * ease_out_cubic(self._cover_fade_t))
                    p.drawPixmap(rect, draw_pm, src_rect)
                    p.restore()
                else:
                    p.drawPixmap(rect, draw_pm, src_rect)
                if ht > 0.02:
                    p.fillRect(rect, QColor(255, 255, 255, int(14 * ht)))
                if 0.0 < self._glint_t < 1.0:
                    gx = rect.x() - rect.width() * 0.45 + (rect.width() * 1.9) * ease_out_cubic(self._glint_t)
                    glint_g = QLinearGradient(gx - 32.0, rect.y(), gx + 32.0, rect.bottom())
                    ga = int(52 * math.sin(math.pi * self._glint_t))
                    glint_g.setColorAt(0.0, QColor(255, 255, 255, 0))
                    glint_g.setColorAt(0.5, QColor(255, 255, 255, ga))
                    glint_g.setColorAt(1.0, QColor(255, 255, 255, 0))
                    p.fillRect(rect, QBrush(glint_g))
            elif self.icon_large is not None:
                ic_cx = rect.x() + rect.width() * 0.5
                ic_cy = rect.y() + rect.height() * 0.37
                ipw, iph = float(max(1, self.icon_large.width())), float(max(1, self.icon_large.height()))
                max_ic = max(48.0, min(82.0, min(rect.width(), rect.height()) * 0.36))
                ratio = min(max_ic / ipw, max_ic / iph)
                if max(ipw, iph) <= 32.0:
                    ratio = min(ratio, 2.0)
                dw, dh = ipw * ratio, iph * ratio
                pad = max(4.0, min(6.0, max(dw, dh) * 0.075))
                ped_w, ped_h = dw + pad * 2.0, dh + pad * 2.0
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
                p.setPen(FullCoverTile._SHARED_COL_INITIALS)
                p.drawText(QRectF(rect.x(), rect.y() + 14, rect.width(), rect.height() * 0.55), Qt.AlignmentFlag.AlignCenter, self._initials)

            # 2) Subtle glass tint (0% = completely off)
            if self.glass_blur > 0:
                glass_alpha = int((self.glass_blur / 100.0) * 46)
                if glass_alpha > 0:
                    p.fillRect(rect, QColor(255, 255, 255, glass_alpha))

            # 3) Dark bottom gradient for crisp white title contrast (skipped when pre-baked into cover pixmap)
            if not has_static_baked_cover:
                if self._dark_grad_h != h or self._dark_grad_brush is None:
                    dark_grad = QLinearGradient(0, h * 0.34, 0, h)
                    dark_grad.setColorAt(0.0, QColor(8, 8, 15, 0))
                    dark_grad.setColorAt(0.55, QColor(8, 8, 15, 185))
                    dark_grad.setColorAt(1.0, QColor(8, 8, 15, 245))
                    self._dark_grad_h = h
                    self._dark_grad_brush = QBrush(dark_grad)
                p.fillRect(rect, self._dark_grad_brush)

            # 5) Top-left status pill & subtle favorite star indicator (pre-cached)
            x_cur, y_cur = int(rect.x()) + 10, int(rect.y()) + 10
            is_fav = bool(self.game.get("favorite"))
            max_pill_x = int(rect.right()) - (28 if is_fav else 10)
            p.setFont(self._font_pill)
            for p_txt, p_bg, p_fg, is_pulse, pw_need in self._cached_pills:
                if x_cur + pw_need > max_pill_x:
                    break
                if is_pulse:
                    p_bg.setAlpha(int(205 + 45 * (0.5 + 0.5 * math.sin(self._play_pulse_phase))))
                x_cur += self._draw_pill(p, x_cur, y_cur, p_txt, p_bg, p_fg, pw_need) + 5
            if is_fav:
                sx, sy = int(rect.right()) - 23, int(rect.y()) + 12
                if self._fav_pop_t < 1.0:
                    fsc = max(0.2, ease_out_back(self._fav_pop_t, overshoot=2.2))
                    p.save()
                    p.translate(sx + 7.0, sy + 7.0)
                    p.scale(fsc, fsc)
                    p.drawPixmap(-7, -7, self._star_pm)
                    p.restore()
                else:
                    p.drawPixmap(sx, sy, self._star_pm)

            # 6) Smoothly interpolated hover/selected/focused border + crisp top highlight
            p.setClipping(False)
            if self.is_selected:
                p.setPen(QPen(self._btn_qcolor, 2.2))
            elif self.is_focused:
                p.setPen(FullCoverTile._SHARED_PEN_FOCUS_BORDER)
            elif ht > 0.02:
                ac = self._accent_qcolor
                c_b = QColor(
                    int(255 + (ac.red() - 255) * ht),
                    int(255 + (ac.green() - 255) * ht),
                    int(255 + (ac.blue() - 255) * ht),
                    int(40 + 215 * ht),
                )
                p.setPen(QPen(c_b, 1.0 + 0.9 * ht))
            else:
                p.setPen(FullCoverTile._SHARED_PEN_IDLE_BORDER)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(rect, 14, 14)

            if self._ripple_t < 1.0 and not _ACTIVE_MOTION_PROFILE["reduced"]:
                p.save()
                p.setClipPath(self._clip_cache_path)
                rp = ease_out_cubic(self._ripple_t)
                r_max = math.hypot(rect.width(), rect.height()) * 0.78
                rc = QColor(self.theme["btn"])
                rc.setAlpha(max(0, int(_ACTIVE_MOTION_PROFILE["ripple_alpha"] * (1.0 - rp))))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(rc)
                p.drawEllipse(self._ripple_pos, r_max * rp, r_max * rp)
                p.restore()

            if self._launch_pulse_t > 0.01:
                lpc = QColor(self.theme["btn"])
                lpc.setAlpha(int(235 * self._launch_pulse_t))
                p.setPen(QPen(lpc, 2.4 + 2.2 * (1.0 - self._launch_pulse_t)))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(rect, 14, 14)
                halo = rect.adjusted(-2.5 * (1.0 - self._launch_pulse_t), -2.5 * (1.0 - self._launch_pulse_t), 2.5 * (1.0 - self._launch_pulse_t), 2.5 * (1.0 - self._launch_pulse_t))
                lpc.setAlpha(int(115 * self._launch_pulse_t))
                p.setPen(QPen(lpc, 1.4))
                p.drawRoundedRect(halo, 15, 15)
            p.setPen(QPen(QColor(255, 255, 255, int(42 + 62 * ht)), 1.1))
            p.drawLine(QPointF(rect.x() + 16, rect.y() + 0.8), QPointF(rect.right() - 16, rect.y() + 0.8))

        def _draw_pill(self, p: QPainter, x: int, y: int, text: str, bg: QColor, fg: QColor, pw: int = 0) -> int:
            if pw <= 0:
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
        tile_hovered = Signal(str)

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
            self._focused = False
            self._hovered = False
            self._press_pos = None
            self._ripple_t = 1.0
            self._ripple_pos = QPointF(0.0, 0.0)
            if not hasattr(GameListRow, "_SHARED_PEN_FOCUS"):
                GameListRow._SHARED_PEN_FOCUS = QPen(QColor("#38bdf8"), 2.0)
                GameListRow._SHARED_PEN_MISS_HOV = QPen(QColor("#ea580c"), 1.4)
                GameListRow._SHARED_PEN_MISS = QPen(QColor("#4a3525"), 1.0)
                GameListRow._SHARED_PEN_IDLE = QPen(QColor(255, 255, 255, 28), 1.0)
                GameListRow._SHARED_PEN_TOP_IDLE = QPen(QColor(255, 255, 255, 20), 1.0)
                GameListRow._SHARED_PEN_TOP_HOV = QPen(QColor(255, 255, 255, 36), 1.0)
                GameListRow._SHARED_BRUSH_HOV = QColor(255, 255, 255, 11)
            self._bg_qcolor = QColor(bg_hex)
            self._btn_qcolor = QColor(theme_btn)
            self._accent_qcolor = QColor(theme_accent)
            self._btn_pen = QPen(self._btn_qcolor, 2.0)
            self._accent_pen = QPen(self._accent_qcolor, 1.4)
            self._clip_key = None
            self._clip_path = None
            self._anim_key = ("list_row", id(self))
            self.destroyed.connect(lambda _o=None, k=self._anim_key: _SMOOTH_CLOCK.remove(k))
            self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
            self.setAutoFillBackground(False)
            self.setAcceptDrops(allow_reorder)
            self.setCursor(Qt.CursorShape.OpenHandCursor if allow_reorder else Qt.CursorShape.PointingHandCursor)
            self.set_selected(selected)

        def enterEvent(self, event):
            self._hovered = True
            self.tile_hovered.emit(self.gid)
            self.update()
            super().enterEvent(event)

        def leaveEvent(self, event):
            self._hovered = False
            self.tile_hovered.emit("")
            self.update()
            super().leaveEvent(event)

        def stop_timers(self):
            _SMOOTH_CLOCK.remove(self._anim_key)
            self._hovered = False
            self._ripple_t = 1.0
            for ch in self.findChildren(RoundedThumb):
                ch.stop_timers()

        def hideEvent(self, event):
            _SMOOTH_CLOCK.remove(self._anim_key)
            self._hovered = False
            self._ripple_t = 1.0
            super().hideEvent(event)

        def _step_row_ripple(self, dt: float) -> bool:
            dur = max(0.10, float(_ACTIVE_MOTION_PROFILE["ripple_dur"]))
            self._ripple_t = min(1.0, self._ripple_t + dt / dur)
            self.update()
            return self._ripple_t < 1.0

        def paintEvent(self, event):
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            w_i, h_i = self.width(), self.height()
            rect = QRectF(1.0, 1.0, max(1.0, float(w_i) - 2.0), max(1.0, float(h_i) - 2.0))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(self._bg_qcolor)
            p.drawRoundedRect(rect, 12.0, 12.0)
            if self._hovered:
                p.setBrush(GameListRow._SHARED_BRUSH_HOV)
                p.drawRoundedRect(rect, 12.0, 12.0)
            if self._ripple_t < 1.0 and not _ACTIVE_MOTION_PROFILE["reduced"]:
                p.save()
                ckey = (w_i, h_i)
                if self._clip_key != ckey or self._clip_path is None:
                    clip = QPainterPath()
                    clip.addRoundedRect(rect, 12.0, 12.0)
                    self._clip_key = ckey
                    self._clip_path = clip
                p.setClipPath(self._clip_path)
                prog = ease_out_cubic(self._ripple_t)
                r_max = math.hypot(w_i, h_i) * 0.55
                rc = QColor(self._btn_qcolor)
                rc.setAlpha(max(0, int((_ACTIVE_MOTION_PROFILE["ripple_alpha"] * 0.65) * (1.0 - prog))))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(rc)
                p.drawEllipse(self._ripple_pos, r_max * prog, r_max * prog)
                p.restore()
            if self._selected:
                p.setPen(self._btn_pen)
            elif self._focused:
                p.setPen(GameListRow._SHARED_PEN_FOCUS)
            elif self._hovered:
                p.setPen(GameListRow._SHARED_PEN_MISS_HOV if self._missing else self._accent_pen)
            elif self._missing:
                p.setPen(GameListRow._SHARED_PEN_MISS)
            else:
                p.setPen(GameListRow._SHARED_PEN_IDLE)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(rect, 12.0, 12.0)
            p.setPen(GameListRow._SHARED_PEN_TOP_HOV if self._hovered else GameListRow._SHARED_PEN_TOP_IDLE)
            p.drawLine(QPointF(rect.x() + 14.0, rect.y() + 0.8), QPointF(rect.right() - 14.0, rect.y() + 0.8))

        def _refresh_row_border(self):
            self._bg_qcolor = QColor(self._bg_hex)
            self._btn_qcolor = QColor(self._theme_btn)
            self._accent_qcolor = QColor(self._theme_accent)
            self._btn_pen = QPen(self._btn_qcolor, 2.0)
            self._accent_pen = QPen(self._accent_qcolor, 1.4)
            self.update()

        def set_selected(self, selected: bool):
            val = bool(selected)
            if self._selected == val:
                return
            self._selected = val
            self._refresh_row_border()

        def set_focused(self, focused: bool):
            val = bool(focused)
            if self._focused == val:
                return
            self._focused = val
            self._refresh_row_border()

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
                if not _ACTIVE_MOTION_PROFILE["reduced"]:
                    self._ripple_pos = event.position()
                    self._ripple_t = 0.0
                    _SMOOTH_CLOCK.add(self._anim_key, self._step_row_ripple)
                    self.update()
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
        """Compact rounded cover/icon thumbnail for List View rows (async cover decode + cached painter objects)."""
        def __init__(self, icon_path: str, exe_path: str, title: str, accent: str, is_missing: bool, cover_path: str = "", parent=None):
            super().__init__(parent)
            self.setFixedSize(112, 54)
            self.title = title
            self.accent = accent
            self.is_missing = is_missing
            self._is_alive = True
            self._icon_args = (icon_path, exe_path, bool(is_missing))
            self._initials = "".join(word[0] for word in self.title.split()[:2]).upper() or "G"
            self._clip_path = QPainterPath()
            self._clip_path.addRoundedRect(QRectF(0, 0, 112, 54), 9, 9)
            grad = QLinearGradient(0, 0, 112, 54)
            if self.is_missing:
                grad.setColorAt(0.0, QColor("#2a2a30"))
                grad.setColorAt(1.0, QColor("#18181d"))
            else:
                c1 = QColor(self.accent)
                c1.setAlpha(90)
                grad.setColorAt(0.0, c1)
                grad.setColorAt(1.0, QColor("#141322"))
            self._bg_brush = QBrush(grad)
            self._dpr = _get_effective_dpr(self)
            mt = _safe_mtime_ns(cover_path) if cover_path else 0
            self._cov_sig = (cover_path, mt, bool(is_missing))
            self.cov_pm = (
                request_async_cover_pixmap(cover_path, 112, 54, bool(is_missing), self._on_cover_ready, dpr=self._dpr)
                if mt > 0
                else None
            )
            self.ic_pm = None
            if self.cov_pm is None and mt <= 0:
                self.ic_pm = request_async_tile_icon(icon_path, exe_path, bool(is_missing), self._on_icon_ready)
            if not hasattr(RoundedThumb, "_SHARED_FONT_INIT"):
                RoundedThumb._SHARED_FONT_INIT = QFont("Segoe UI", 13, QFont.Weight.Bold)

        def rebind(self, icon_path: str, exe_path: str, title: str, accent: str, is_missing: bool, cover_path: str = ""):
            self._is_alive = True
            miss_b = bool(is_missing)
            if self.accent != accent or self.is_missing != miss_b:
                self.accent = accent
                self.is_missing = miss_b
                grad = QLinearGradient(0, 0, 112, 54)
                if self.is_missing:
                    grad.setColorAt(0.0, QColor("#2a2a30"))
                    grad.setColorAt(1.0, QColor("#18181d"))
                else:
                    c1 = QColor(self.accent)
                    c1.setAlpha(90)
                    grad.setColorAt(0.0, c1)
                    grad.setColorAt(1.0, QColor("#141322"))
                self._bg_brush = QBrush(grad)
            if self.title != title:
                self.title = title
                self._initials = "".join(word[0] for word in self.title.split()[:2]).upper() or "G"
            new_dpr = _get_effective_dpr(self)
            mt = _safe_mtime_ns(cover_path) if cover_path else 0
            new_cov_sig = (cover_path, mt, miss_b)
            new_ic_args = (icon_path, exe_path, miss_b)
            if new_cov_sig != self._cov_sig or abs(new_dpr - self._dpr) > 0.01:
                self._dpr = new_dpr
                self._cov_sig = new_cov_sig
                self.cov_pm = (
                    request_async_cover_pixmap(cover_path, 112, 54, miss_b, self._on_cover_ready, dpr=self._dpr)
                    if mt > 0
                    else None
                )
            if new_ic_args != self._icon_args or (self.cov_pm is None and mt <= 0 and self.ic_pm is None):
                self._icon_args = new_ic_args
                self.ic_pm = (
                    request_async_tile_icon(icon_path, exe_path, miss_b, self._on_icon_ready)
                    if (self.cov_pm is None and mt <= 0)
                    else None
                )
            self.update()

        def stop_timers(self):
            self._is_alive = False

        def _on_icon_ready(self, cache_key: tuple, pm):
            if not getattr(self, "_is_alive", False) or pm is None:
                return
            if self.cov_pm is not None and not self.cov_pm.isNull():
                return
            target = self._icon_args[0] if (self._icon_args[0] and os.path.isfile(self._icon_args[0])) else self._icon_args[1]
            if cache_key[1] != target or bool(cache_key[3]) != bool(self._icon_args[2]):
                return
            self.ic_pm = pm
            try:
                self.update()
            except RuntimeError:
                pass

        def _on_cover_ready(self, _ckey: tuple, pm):
            if not getattr(self, "_is_alive", False):
                return
            if _ckey[0] != self._cov_sig[0] or _ckey[1] != self._cov_sig[1] or bool(_ckey[4]) != self._cov_sig[2]:
                return
            if pm is not None and not pm.isNull():
                self.cov_pm = pm
            elif self.ic_pm is None:
                self.ic_pm = request_async_tile_icon(
                    self._icon_args[0], self._icon_args[1], self._icon_args[2], self._on_icon_ready
                )
            try:
                self.update()
            except RuntimeError:
                pass

        def paintEvent(self, event):
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            w, h = self.width(), self.height()
            p.setClipPath(self._clip_path)
            p.fillRect(0, 0, w, h, self._bg_brush)
            if self.cov_pm is not None and not self.cov_pm.isNull():
                p.drawPixmap(QRectF(0.0, 0.0, float(w), float(h)), self.cov_pm, QRectF(0.0, 0.0, float(self.cov_pm.width()), float(self.cov_pm.height())))
            elif self.ic_pm is not None:
                iw, ih = float(max(1, self.ic_pm.width())), float(max(1, self.ic_pm.height()))
                sc_r = min(40.0 / iw, 40.0 / ih)
                dw, dh = iw * sc_r, ih * sc_r
                p.drawPixmap(QRectF((w - dw) * 0.5, (h - dh) * 0.5, dw, dh), self.ic_pm, QRectF(0.0, 0.0, iw, ih))
            else:
                p.setFont(RoundedThumb._SHARED_FONT_INIT)
                p.setPen(QColor(255, 255, 255, 130))
                p.drawText(QRectF(0, 0, w, h), Qt.AlignmentFlag.AlignCenter, self._initials)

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
            val = int(n)
            if getattr(self, "_last_count", None) == val:
                return
            self._last_count = val
            self.cnt_lbl.setText(str(val))

        def set_state(self, active: bool, accent: str, soft_bg: str):
            sig = (bool(active), accent, soft_bg)
            if getattr(self, "_state_sig", None) == sig:
                return
            self._state_sig = sig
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

    class StorePillRailOverlay(QWidget):
        """Smooth 60+ FPS spring-gliding accent capsule behind the active Store Filter Pill (0 idle CPU)."""
        def __init__(self, parent=None):
            super().__init__(parent)
            self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            self.btn_color = "#b482ff"
            self._x = 0.0
            self._vx = 0.0
            self._w = 38.0
            self._vw = 0.0
            self._tx = 0.0
            self._tw = 38.0
            self._y = 2.0
            self._h = 30.0
            self._ready = False
            self._anim_key = ("store_rail", id(self))
            self.destroyed.connect(lambda _o=None, k=self._anim_key: _SMOOTH_CLOCK.remove(k))

        def move_to_widget(self, target_w: QWidget, animate: bool = True):
            if target_w is None or self.parentWidget() is None:
                return
            pos = target_w.mapTo(self.parentWidget(), QPoint(0, 0))
            self._tx = float(pos.x())
            self._tw = float(max(24, target_w.width()))
            self._y = float(pos.y())
            self._h = float(max(22, target_w.height()))
            if not self._ready or not animate:
                self._x = self._tx
                self._w = self._tw
                self._vx = 0.0
                self._vw = 0.0
                self._ready = True
                _SMOOTH_CLOCK.remove(self._anim_key)
                self.update()
                return
            _SMOOTH_CLOCK.add(self._anim_key, self._step)

        def _step(self, dt: float) -> bool:
            stiff = float(_ACTIVE_MOTION_PROFILE["rail_stiffness"])
            damp = float(_ACTIVE_MOTION_PROFILE["rail_damping"])
            self._x, self._vx = spring_step(self._x, self._vx, self._tx, stiffness=stiff, damping=damp, dt=dt)
            self._w, self._vw = spring_step(self._w, self._vw, self._tw, stiffness=stiff, damping=damp, dt=dt)
            if abs(self._tx - self._x) < 0.35 and abs(self._vx) < 1.5 and abs(self._tw - self._w) < 0.35:
                self._x = self._tx
                self._w = self._tw
                self._vx = 0.0
                self._vw = 0.0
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
            p.setBrush(QColor(self.btn_color))
            p.drawRoundedRect(QRectF(self._x, self._y, self._w, self._h), self._h * 0.5, self._h * 0.5)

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
            self.destroyed.connect(lambda _o=None, k=self._anim_key: _SMOOTH_CLOCK.remove(k))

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
            stiff = float(_ACTIVE_MOTION_PROFILE["rail_stiffness"])
            damp = float(_ACTIVE_MOTION_PROFILE["rail_damping"])
            self._y, self._vel = spring_step(self._y, self._vel, self._target_y, stiffness=stiff, damping=damp, dt=dt)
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

    class ToastOverlay(QWidget):
        """Bottom-right 60+ FPS floating glass toast stack via shared clock (0 idle CPU)."""
        def __init__(self, parent=None):
            super().__init__(parent)
            self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            self.accent = "#a855f7"
            self._toasts = []
            self._anim_key = ("toast", id(self))
            self.destroyed.connect(lambda _o=None, k=self._anim_key: _SMOOTH_CLOCK.remove(k))
            self._font_toast = QFont("Segoe UI", 9, QFont.Weight.DemiBold)
            self._fm_toast = QFontMetrics(self._font_toast)
            self._pen_border = QPen(QColor(255, 255, 255, 52), 1.1)
            self._brush_bg = QColor(16, 15, 28, 236)
            self._col_text = QColor("#f3f4f6")
            self._bar_accum = 0.0
            self.hide()

        def clear(self):
            self._toasts.clear()
            self._bar_accum = 0.0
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
            col_s = color or self.accent
            self._toasts.append({
                "msg": txt,
                "color": col_s,
                "qcolor": QColor(col_s),
                "txt_w": float(self._fm_toast.horizontalAdvance(txt)),
                "elided_w": -1,
                "elided_txt": txt,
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
            sliding = False
            for t in self._toasts:
                t["age"] = max(0.0, now - t["created"])
                target_slide = 0.0 if t["age"] < (t["dur"] - 0.28) else 1.0
                nxt_slide = exp_damp(t["slide"], target_slide, 16.0, dt)
                if abs(nxt_slide - target_slide) < 0.004:
                    nxt_slide = target_slide
                else:
                    sliding = True
                t["slide"] = nxt_slide
                if t["age"] < t["dur"]:
                    alive.append(t)
            self._toasts = alive
            if not self._toasts:
                self._bar_accum = 0.0
                self.hide()
                return False
            if sliding:
                self._bar_accum = 0.0
                self.update()
            else:
                self._bar_accum += dt
                if self._bar_accum >= 0.05:
                    self._bar_accum = 0.0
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
            fm = self._fm_toast
            max_tw = max(240.0, min(480.0, w - 36.0))
            for t in reversed(self._toasts):
                tw = min(max_tw, max(190.0, t["txt_w"] + 54.0))
                th = 40.0
                ox = t["slide"] * (tw + 32.0)
                rx = w - tw - 18.0 + ox
                ry = y_cur - th
                rect = QRectF(rx, ry, tw, th)
                t["rect"] = rect

                p.save()
                p.setOpacity(max(0.0, min(1.0, 1.0 - t["slide"])))
                p.setPen(self._pen_border)
                p.setBrush(self._brush_bg)
                p.drawRoundedRect(rect, 11, 11)

                # Accent status dot
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(t["qcolor"])
                p.drawEllipse(QPointF(rx + 17.0, ry + th / 2.0 - 1.0), 4.2, 4.2)

                # Elided message text (cached per pill width)
                p.setPen(self._col_text)
                ew = int(tw - 42)
                if t["elided_w"] != ew:
                    t["elided_w"] = ew
                    t["elided_txt"] = fm.elidedText(t["msg"], Qt.TextElideMode.ElideRight, ew)
                p.drawText(QRectF(rx + 30.0, ry, tw - 42.0, th - 4.0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, t["elided_txt"])

                # Draining auto-dismiss bar
                rem = max(0.0, 1.0 - (t["age"] / t["dur"]))
                p.setBrush(t["qcolor"])
                p.drawRoundedRect(QRectF(rx + 10.0, ry + th - 4.0, (tw - 20.0) * rem, 2.5), 1.2, 1.2)
                p.restore()
                y_cur -= th + 8.0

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
            self.destroyed.connect(lambda _o=None, k=self._anim_key: _SMOOTH_CLOCK.remove(k))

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

            # Working Directory Override
            cwd_lbl = QLabel("Working directory override (optional)")
            cwd_lbl.setStyleSheet("color: #cbd5e1; font-size: 11.5px; font-weight: 600; background: transparent;")
            lay.addWidget(cwd_lbl)
            cwd_row = QHBoxLayout()
            cwd_row.setSpacing(6)
            self._cwd_edit = QLineEdit()
            self._cwd_edit.setPlaceholderText("Default: game executable folder")
            self._cwd_edit.setToolTip("Optional custom working directory passed when launching local games")
            self._cwd_edit.setStyleSheet(edit_ss)
            self._cwd_edit.editingFinished.connect(self._save_args)
            b_cwd = QPushButton("...")
            b_cwd.setFixedSize(32, 30)
            b_cwd.setToolTip("Browse working directory")
            b_cwd.setCursor(Qt.CursorShape.PointingHandCursor)
            b_cwd.setStyleSheet(browse_ss)
            b_cwd.clicked.connect(self._browse_working_dir)
            cwd_row.addWidget(self._cwd_edit, 1)
            cwd_row.addWidget(b_cwd)
            lay.addLayout(cwd_row)

            # Per-game Environment Variables
            env_lbl = QLabel("Environment variables (KEY=VALUE; ...)")
            env_lbl.setStyleSheet("color: #cbd5e1; font-size: 11.5px; font-weight: 600; background: transparent;")
            lay.addWidget(env_lbl)
            self._env_edit = QLineEdit()
            self._env_edit.setPlaceholderText("e.g. DXVK_HUD=fps; SDL_VIDEODRIVER=windows")
            self._env_edit.setToolTip("Optional semicolon-separated KEY=VALUE overrides injected into clean game env")
            self._env_edit.setStyleSheet(edit_ss)
            self._env_edit.editingFinished.connect(self._save_args)
            lay.addWidget(self._env_edit)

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

            # Save Folder Backup (per-game)
            save_lbl = QLabel("Save folder backup (optional)")
            save_lbl.setStyleSheet("color: #cbd5e1; font-size: 11.5px; font-weight: 600; background: transparent;")
            lay.addWidget(save_lbl)
            save_row = QHBoxLayout()
            save_row.setSpacing(6)
            self._save_dir_edit = QLineEdit()
            self._save_dir_edit.setPlaceholderText(r"e.g. %APPDATA%\MyGame\Saves")
            self._save_dir_edit.setStyleSheet(edit_ss)
            self._save_dir_edit.editingFinished.connect(self._save_args)
            b_save_dir = QPushButton("...")
            b_save_dir.setFixedSize(32, 30)
            b_save_dir.setToolTip("Browse game save folder")
            b_save_dir.setCursor(Qt.CursorShape.PointingHandCursor)
            b_save_dir.setStyleSheet(browse_ss)
            b_save_dir.clicked.connect(self._browse_save_dir)
            save_row.addWidget(self._save_dir_edit, 1)
            save_row.addWidget(b_save_dir)
            lay.addLayout(save_row)

            save_btn_row = QHBoxLayout()
            save_btn_row.setSpacing(6)
            b_open_save = QPushButton("Open Saves")
            b_open_save.setFixedHeight(28)
            b_open_save.setCursor(Qt.CursorShape.PointingHandCursor)
            b_open_save.setStyleSheet(browse_ss)
            b_open_save.clicked.connect(self._open_save_folder)
            b_bak_now = QPushButton("Backup Now")
            b_bak_now.setFixedHeight(28)
            b_bak_now.setCursor(Qt.CursorShape.PointingHandCursor)
            b_bak_now.setStyleSheet(browse_ss)
            b_bak_now.clicked.connect(self._backup_saves_now)
            b_rest_bak = QPushButton("Restore...")
            b_rest_bak.setFixedHeight(28)
            b_rest_bak.setToolTip("Restore a previous timestamped save backup (auto-snapshots current saves first)")
            b_rest_bak.setCursor(Qt.CursorShape.PointingHandCursor)
            b_rest_bak.setStyleSheet(browse_ss)
            b_rest_bak.clicked.connect(self._restore_saves_dialog)
            save_btn_row.addWidget(b_open_save, 1)
            save_btn_row.addWidget(b_bak_now, 1)
            save_btn_row.addWidget(b_rest_bak, 1)
            lay.addLayout(save_btn_row)

            self._save_meta_lbl = QLabel("No save backups yet")
            self._save_meta_lbl.setWordWrap(True)
            self._save_meta_lbl.setStyleSheet("color: #8b8ca6; font-size: 10.5px; background: transparent;")
            lay.addWidget(self._save_meta_lbl)

            r_sbak = QHBoxLayout()
            self._l_sbak = QLabel("Auto-backup saves on game exit")
            self._l_sbak.setToolTip("Automatically zips this game's save folder on exit (keeps latest 5 backups)")
            self._l_sbak.setStyleSheet("color: #d5d7e6; font-size: 12px; background: transparent;")
            self._sw_sbak = ToggleSwitch(False)
            self._sw_sbak.toggled.connect(self._on_auto_save_bak_toggled)
            r_sbak.addWidget(self._l_sbak)
            r_sbak.addStretch()
            r_sbak.addWidget(self._sw_sbak)
            lay.addLayout(r_sbak)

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
                ("Pick Cover...", lambda: (self._win.show_cover_picker_dialog(self._gid), self.refresh_content())),
                ("Change Cover", lambda: (self._win.change_local_artwork(self._gid, "cover"), self.refresh_content())),
                ("Change Icon", lambda: (self._win.change_local_artwork(self._gid, "icon"), self.refresh_content())),
                ("Auto-Detect Icon", lambda: (self._win.auto_detect_icon_for_game(self._gid), self.refresh_content())),
                ("Edit Playtime...", lambda: (self._win.edit_game_playtime_dialog(self._gid), self.refresh_content())),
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
                    grid.addWidget(b, idx // 2, idx % 2, 1, 2)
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

        def _get_game(self):
            if not self._gid:
                return None
            if hasattr(self._win, "_get_game_by_id"):
                return self._win._get_game_by_id(self._gid)
            return next((x for x in self._win.data.get("games", []) if x["id"] == self._gid), None)

        def refresh_content(self):
            g = self._get_game()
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
            is_miss = is_game_missing(g)
            art = g.get("hero_path", "") if (g.get("hero_path") and os.path.isfile(g["hero_path"])) else g.get("cover_path", "")
            art_mt = _safe_mtime_ns(art) if art else 0
            art_sig = (self._gid, art, art_mt, g.get("icon_path", ""), g.get("exe_path", ""), is_miss)
            if getattr(self, "_art_sig", None) != art_sig:
                self._art_sig = art_sig
                shown_art = False
                if art and art_mt > 0:
                    pm = get_cached_cover_pixmap(art, 318, 146, is_missing=False)
                    if pm is not None and not pm.isNull():
                        self._art_lbl.setPixmap(pm)
                        shown_art = True
                if not shown_art:
                    ic_pm, _ = get_cached_tile_icon(g.get("icon_path", ""), g.get("exe_path", ""), has_cover=False, is_missing=is_miss)
                    if ic_pm is not None and not ic_pm.isNull():
                        self._art_lbl.setPixmap(ic_pm.scaled(96, 96, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
                        shown_art = True
                if not shown_art:
                    self._art_lbl.setPixmap(QPixmap())
                    self._art_lbl.setText("No artwork")

            is_running = self._gid in self._win.running_sessions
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
            self._cwd_edit.blockSignals(True)
            self._cwd_edit.setText(g.get("working_dir", ""))
            self._cwd_edit.blockSignals(False)
            self._env_edit.blockSignals(True)
            self._env_edit.setText(g.get("env_vars", ""))
            self._env_edit.blockSignals(False)
            self._watch_edit.blockSignals(True)
            self._watch_edit.setText(g.get("watch_exe", ""))
            self._watch_edit.blockSignals(False)
            self._pre_edit.blockSignals(True)
            self._pre_edit.setText(g.get("pre_launch_cmd", ""))
            self._pre_edit.blockSignals(False)
            self._post_edit.blockSignals(True)
            self._post_edit.setText(g.get("post_exit_cmd", ""))
            self._post_edit.blockSignals(False)
            self._save_dir_edit.blockSignals(True)
            self._save_dir_edit.setText(g.get("save_dir", ""))
            self._save_dir_edit.blockSignals(False)
            self._sw_sbak.accent = t["accent"]
            self._sw_sbak.setChecked(bool(g.get("auto_backup_saves", False)))
            bsum = get_game_save_backup_summary(g)
            if bsum["count"] > 0:
                latest_s = (
                    datetime.datetime.fromtimestamp(bsum["latest_ts"]).strftime("%b %d, %H:%M")
                    if bsum["latest_ts"] > 0
                    else "Available"
                )
                self._save_meta_lbl.setText(
                    f"{bsum['count']} backup{'s' if bsum['count'] != 1 else ''}  •  {fmt_bytes(bsum['total_bytes'])}  •  Latest: {latest_s}"
                )
                self._save_meta_lbl.setStyleSheet("color: #86efac; font-size: 10.5px; font-weight: 600; background: transparent;")
            else:
                self._save_meta_lbl.setText("No save backups yet")
                self._save_meta_lbl.setStyleSheet("color: #8b8ca6; font-size: 10.5px; background: transparent;")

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
            is_uri_store = g.get("source") in ("steam", "epic", "xbox", "ubisoft", "ea", "battlenet")
            self._sw_adm.accent = t["accent"]
            self._sw_adm.setChecked(False if is_uri_store else bool(g.get("run_as_admin", False)))
            self._sw_adm.setEnabled(not is_uri_store)
            self._sw_adm.setCursor(Qt.CursorShape.ArrowCursor if is_uri_store else Qt.CursorShape.PointingHandCursor)
            self._l_adm.setText("Run as administrator (N/A for URI store)" if is_uri_store else "Run as administrator")
            self._sw_wrap.accent = t["accent"]
            self._sw_wrap.setChecked(bool(g.get("close_wrapper_on_exit", False)))
            self._sw_wrap.setEnabled(not is_uri_store)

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

        def _browse_save_dir(self):
            folder = QFileDialog.getExistingDirectory(self, "Select Game Save Folder")
            if folder:
                self._save_dir_edit.setText(os.path.normpath(folder))
                self._save_args()

        def _open_save_folder(self):
            sdir = os.path.expandvars(self._save_dir_edit.text().strip())
            if sdir and os.path.isdir(sdir):
                open_path_in_os(sdir)
            else:
                self._win.notify("Set an existing save folder path first", "#ea580c")

        def _backup_saves_now(self):
            self._save_args()
            if self._gid:
                self._win.backup_save_for_game(self._gid, auto=False)

        def _restore_saves_dialog(self):
            self._save_args()
            if self._gid:
                self._win.show_save_restore_dialog(self._gid)
                self.refresh_content()

        def _on_auto_save_bak_toggled(self, val: bool):
            g = self._get_game()
            if g:
                g["auto_backup_saves"] = bool(val)
                self._win._save_data_async()
                self._win.notify(f"Auto-backup saves {'enabled' if val else 'disabled'} for {g['name']}")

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

        def _browse_working_dir(self):
            start_dir = os.path.expandvars(self._cwd_edit.text().strip())
            if not start_dir or not os.path.isdir(start_dir):
                g = self._get_game()
                start_dir = (g.get("install_dir") or os.path.dirname(g.get("exe_path", ""))) if g else ""
            folder = QFileDialog.getExistingDirectory(self, "Select Working Directory", start_dir or "")
            if folder:
                self._cwd_edit.setText(os.path.normpath(folder))
                self._save_args()

        def _save_args(self):
            if not self._gid:
                return
            txt = self._args_edit.text().strip()
            cwd_val = os.path.expandvars(self._cwd_edit.text().strip())
            env_val = self._env_edit.text().strip()
            watch_val = normalize_watch_exe(self._watch_edit.text())
            if watch_val != self._watch_edit.text().strip():
                self._watch_edit.blockSignals(True)
                self._watch_edit.setText(watch_val)
                self._watch_edit.blockSignals(False)
            pre_txt = self._pre_edit.text().strip()
            post_txt = self._post_edit.text().strip()
            save_dir_txt = os.path.expandvars(self._save_dir_edit.text().strip())
            prio_val = str(self._prio_combo.currentData() or "above_normal")
            aff_val = self._current_affinity_spec()
            self._aff_hint_lbl.setText(f"Active affinity: {format_cpu_affinity_summary(aff_val)}")
            g = self._get_game()
            if g is not None:
                changed = (
                    g.get("launch_args", "") != txt
                    or g.get("working_dir", "") != cwd_val
                    or g.get("env_vars", "") != env_val
                    or g.get("watch_exe", "") != watch_val
                    or g.get("pre_launch_cmd", "") != pre_txt
                    or g.get("post_exit_cmd", "") != post_txt
                    or g.get("save_dir", "") != save_dir_txt
                    or g.get("cpu_priority", "above_normal") != prio_val
                    or (g.get("cpu_affinity") or "") != aff_val
                )
                if changed:
                    g["launch_args"] = txt
                    g["working_dir"] = cwd_val
                    g["env_vars"] = env_val
                    g["watch_exe"] = watch_val
                    g["pre_launch_cmd"] = pre_txt
                    g["post_exit_cmd"] = post_txt
                    g["save_dir"] = save_dir_txt
                    g["cpu_priority"] = prio_val
                    g["cpu_affinity"] = aff_val
                    self._win._save_data_async()
                    self._win.notify("Saved launch & CPU settings")

        def _on_gpu_toggled(self, val: bool):
            g = self._get_game()
            gfx_exe = resolve_graphics_target_exe(g) if g else ""
            if g and gfx_exe:
                set_app_graphics_pref(gfx_exe, "high_perf_gpu", val)
                self._win.notify(f"High-Perf GPU {'enabled' if val else 'disabled'} for {g['name']}")

        def _on_hdr_toggled(self, val: bool):
            g = self._get_game()
            gfx_exe = resolve_graphics_target_exe(g) if g else ""
            if g and gfx_exe:
                set_app_graphics_pref(gfx_exe, "auto_hdr", val)
                if val:
                    self._sw_wopt.setChecked(True)
                self._win.notify(f"Win11 Auto HDR {'enabled' if val else 'disabled'} for {g['name']}")

        def _on_wopt_toggled(self, val: bool):
            g = self._get_game()
            gfx_exe = resolve_graphics_target_exe(g) if g else ""
            if g and gfx_exe:
                set_app_graphics_pref(gfx_exe, "windowed_opt", val)
                self._win.notify(f"Windowed Game Optimizations {'enabled' if val else 'disabled'} for {g['name']}")

        def _on_adm_toggled(self, val: bool):
            if self._gid:
                self._win.toggle_run_as_admin(self._gid, val)

        def _on_wrap_toggled(self, val: bool):
            g = self._get_game()
            if g:
                g["close_wrapper_on_exit"] = bool(val)
                self._win._save_data_async()
                self._win.notify(f"Close launcher on exit {'enabled' if val else 'disabled'} for {g['name']}")

        def _open_folder(self):
            g = self._get_game()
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

    class ThemedDialog(QDialog):
        """Frameless dialog with a draggable theme-matched header bar (no white Windows titlebar)."""
        def __init__(self, parent=None, title: str = "", theme: dict = None, min_w: int = 520):
            super().__init__(parent)
            t = theme or THEMES["purple"]
            self._theme = t
            self._drag_pos = None
            self._dlg_anim_key = ("themed_dlg", id(self))
            self.destroyed.connect(lambda _o=None, k=self._dlg_anim_key: _SMOOTH_CLOCK.remove(k))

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
                        _SMOOTH_CLOCK.remove(self._dlg_anim_key)
                        self.setWindowOpacity(1.0)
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
                    self.setWindowOpacity(0.12)
                    self.move(nx, ny + 8)
                    el_box = [0.0]

                    def _step_pop(dt: float) -> bool:
                        if not self.isVisible():
                            self.setWindowOpacity(1.0)
                            return False
                        el_box[0] += dt
                        prog = min(1.0, el_box[0] / 0.14)
                        e = ease_out_cubic(prog)
                        self.setWindowOpacity(0.12 + 0.88 * e)
                        cy = int(round(ny + 8.0 * (1.0 - e)))
                        if self.y() != cy:
                            self.move(nx, cy)
                        if prog >= 1.0:
                            self.setWindowOpacity(1.0)
                            if self.y() != ny:
                                self.move(nx, ny)
                            return False
                        return True

                    _SMOOTH_CLOCK.add(self._dlg_anim_key, _step_pop)
            except Exception:
                pass

        def hideEvent(self, event):
            ak = getattr(self, "_dlg_anim_key", None)
            if ak is not None:
                _SMOOTH_CLOCK.remove(ak)
            super().hideEvent(event)

        def mouseReleaseEvent(self, event):
            self._drag_pos = None
            super().mouseReleaseEvent(event)

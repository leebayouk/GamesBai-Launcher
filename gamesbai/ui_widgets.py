"""Reusable PySide6 Qt6 widgets, animation frame clock, and pixmap/icon caches."""
import ctypes
import math
import os
import sys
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
    TILE_ASPECT_MODES,
    WM_HOTKEY,
)
from .win32_api import (
    extract_windows_exe_icon_rgba,
    format_cpu_affinity_summary,
    get_app_graphics_prefs,
    normalize_watch_exe,
    open_path_in_os,
    set_app_graphics_pref,
)
from .core import (
    build_scrollbar_qss,
    compute_tile_dimensions,
    compute_virtual_grid_layout,
    ease_out_back,
    ease_out_cubic,
    exp_damp,
    extract_best_ico_frame,
    fmt_bytes,
    fmt_last_played,
    fmt_playtime,
    is_game_missing,
    make_variant_label,
    resolve_graphics_target_exe,
    resource_path,
    save_data,
    should_supersede_toast,
    spring_step,
)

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

    _COVER_ART_CACHE = {}

    def get_cached_cover_pixmap(cover_path: str, target_w: int, target_h: int, is_missing: bool = False):
        """Load, center-crop-scale, and LRU-cache full-bleed cover art pixmaps for tiles and Continue Playing."""
        if not cover_path or not os.path.isfile(cover_path):
            return None
        try:
            mt = os.path.getmtime(cover_path)
        except OSError:
            return None
        tw = max(48, int(target_w))
        th = max(48, int(target_h))
        ckey = (cover_path, mt, tw, th, bool(is_missing))
        if ckey in _COVER_ART_CACHE:
            val = _COVER_ART_CACHE.pop(ckey)
            _COVER_ART_CACHE[ckey] = val
            return val
        pm = load_best_pixmap(cover_path)
        if pm is None or pm.isNull():
            return None
        if is_missing:
            pm = to_grayscale(pm)
        scaled = pm.scaled(tw, th, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
        cx0 = max(0, (scaled.width() - tw) // 2)
        cy0 = max(0, (scaled.height() - th) // 2)
        cropped = scaled.copy(cx0, cy0, min(tw, scaled.width()), min(th, scaled.height()))
        if len(_COVER_ART_CACHE) >= 96:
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

    class RippleButton(QPushButton):
        """Lightweight QPushButton with zero background timers."""
        pass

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

    class MomentumScrollArea(QScrollArea):
        """Silky 60+ FPS sub-pixel momentum scrolling with zero idle CPU & Ctrl+Wheel tile zoom."""
        zoom_requested = Signal(int)

        def __init__(self, parent=None):
            super().__init__(parent)
            self._velocity = 0.0
            self._scroll_pos = 0.0
            self._anim_key = ("scroll", id(self))
            self.destroyed.connect(lambda _o=None, k=self._anim_key: _SMOOTH_CLOCK.remove(k))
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

    class AnimatedParticleCanvas(QWidget):
        """Static cached gradient backdrop with zero background timers and zero live dots."""
        def __init__(self, parent=None):
            super().__init__(parent)
            self.bg_color = "#0b0b13"
            self.glow_color = "#7c3aed"
            self.backdrop_translucent = False
            self._bg_cache_pm = None
            self._bg_cache_key = None

        def set_power_interval(self, ms: int):
            if ms <= 0:
                self.release_cache()

        def release_cache(self):
            """Free cached backdrop framebuffer QPixmap when minimized to tray."""
            self._bg_cache_pm = None
            self._bg_cache_key = None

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
            self._on_materialize = None
            self._on_release = None
            self._active_tiles = {}  # gid -> FullCoverTile
            self._last_layout = {"cols": 1, "rows": 0, "total_height": 0, "start_idx": 0, "end_idx": 0}
            self.setStyleSheet("background: transparent;")
            if self._scroll_area is not None:
                self._scroll_area.verticalScrollBar().valueChanged.connect(self._on_scroll_changed)

        def set_items(self, games: list, tile_factory, on_materialize=None, on_release=None):
            self.clear_tiles()
            self._games = list(games or ())
            self._gid_to_idx = {g["id"]: i for i, g in enumerate(self._games)}
            self._tile_factory = tile_factory
            self._on_materialize = on_materialize
            self._on_release = on_release
            self.sync_viewport()

        def set_tile_dimensions(self, tw: int, th: int):
            ntw, nth = max(1, int(tw)), max(1, int(th))
            if ntw == self._tile_w and nth == self._tile_h:
                return
            self._tile_w = ntw
            self._tile_h = nth
            self.setUpdatesEnabled(False)
            try:
                for tile in self._active_tiles.values():
                    tile.set_tile_dimensions(ntw, nth)
                self.sync_viewport()
            finally:
                self.setUpdatesEnabled(True)
                self.update()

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

        def sync_viewport(self):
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
                self.clear_tiles()
                return

            cols = lay["cols"]
            start_idx = lay["start_idx"]
            end_idx = lay["end_idx"]
            want_gids = {self._games[i]["id"] for i in range(start_idx, end_idx)}

            # Release off-screen tiles (preserve any tile currently undergoing inline rename)
            for old_gid in list(self._active_tiles.keys()):
                if old_gid not in want_gids:
                    tile = self._active_tiles[old_gid]
                    if getattr(getattr(tile, "title_w", None), "_editing", False):
                        continue
                    self._active_tiles.pop(old_gid, None)
                    if callable(self._on_release):
                        self._on_release(old_gid)
                    if hasattr(tile, "stop_timers"):
                        try:
                            tile.stop_timers()
                        except Exception:
                            pass
                    tile.hide()
                    tile.deleteLater()

            # Materialize & position visible + overscan tiles
            col_step = self._tile_w + self._h_spacing
            row_step = self._tile_h + self._v_spacing
            for i in range(start_idx, end_idx):
                g = self._games[i]
                gid = g["id"]
                tile = self._active_tiles.get(gid)
                if tile is None:
                    tile = self._tile_factory(g)
                    tile.setParent(self)
                    self._active_tiles[gid] = tile
                    if callable(self._on_materialize):
                        self._on_materialize(gid, tile)
                    tile.show()
                r = i // cols
                c = i % cols
                tx = c * col_step
                ty = r * row_step
                if tile.x() != tx or tile.y() != ty or tile.width() != self._tile_w or tile.height() != self._tile_h:
                    tile.setGeometry(tx, ty, self._tile_w, self._tile_h)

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

        def stop_timers(self):
            if self._scroll_area is not None:
                try:
                    self._scroll_area.verticalScrollBar().valueChanged.disconnect(self._on_scroll_changed)
                except Exception:
                    pass
            self.clear_tiles()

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

    class FeaturedHeroWidget(QFrame):
        launch_requested = Signal(str)

        def __init__(self, parent=None):
            super().__init__(parent)
            self.setObjectName("FeaturedHero")
            self.setFixedHeight(216)
            self.games = []
            self.idx = 0
            self.accent = "#a855f7"
            self.btn_color = "#b482ff"
            self.running_ids = set()
            self._hovered = False
            self._prev_pm = None
            self._fade_t = 1.0
            self._arrow_alpha = 0.0
            self._anim_key = ("hero", id(self))
            self.destroyed.connect(lambda _o=None, k=self._anim_key: _SMOOTH_CLOCK.remove(k))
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

    class ContinuePlayingStrip(QFrame):
        """Compact zero-timer top strip: Continue Playing recent quick-launch cards + Quick Actions panel."""
        launch_requested = Signal(str)
        clean_ram_requested = Signal()
        surprise_requested = Signal()

        def __init__(self, parent=None):
            super().__init__(parent)
            self.setObjectName("ContinuePlayingStrip")
            self.games = []
            self.running_ids = set()
            self.accent = "#10b981"
            self.btn_color = "#34d399"
            self._card_play_btns = {}

            outer = QHBoxLayout(self)
            outer.setContentsMargins(0, 0, 0, 0)
            outer.setSpacing(14)

            # Left: Continue Playing panel
            self._left_box = QFrame()
            self._left_box.setObjectName("ContinuePanel")
            self._left_box.setStyleSheet(
                "QFrame#ContinuePanel { background: rgba(18, 22, 34, 225); border: 1px solid #262940; border-radius: 14px; }"
            )
            l_lay = QVBoxLayout(self._left_box)
            l_lay.setContentsMargins(16, 12, 16, 14)
            l_lay.setSpacing(10)

            hdr = QHBoxLayout()
            hdr.setSpacing(8)
            h_lbl = QLabel("CONTINUE PLAYING")
            h_lbl.setStyleSheet("color: #f3f4f6; font-size: 11.5px; font-weight: 800; letter-spacing: 0.9px; background: transparent; border: none;")
            self._rec_pill = QLabel("Recent Activity")
            self._rec_pill.setStyleSheet("background: #23273d; color: #9ca3af; font-size: 10.5px; font-weight: 600; padding: 2px 8px; border-radius: 6px;")
            hdr.addWidget(h_lbl)
            hdr.addWidget(self._rec_pill)
            hdr.addStretch()
            l_lay.addLayout(hdr)

            self._cards_row = QHBoxLayout()
            self._cards_row.setSpacing(10)
            l_lay.addLayout(self._cards_row)
            outer.addWidget(self._left_box, 1)

            # Right: Compact Quick Actions / RAM Booster panel
            self._right_box = QFrame()
            self._right_box.setObjectName("QuickActionsPanel")
            self._right_box.setFixedWidth(218)
            self._right_box.setStyleSheet(
                "QFrame#QuickActionsPanel { background: rgba(18, 22, 34, 225); border: 1px solid #262940; border-radius: 14px; }"
            )
            r_lay = QVBoxLayout(self._right_box)
            r_lay.setContentsMargins(14, 12, 14, 12)
            r_lay.setSpacing(8)

            self._boost_lbl = QLabel("⚡  Quick Actions")
            self._boost_lbl.setStyleSheet("color: #34d399; font-size: 11.5px; font-weight: 800; background: transparent; border: none;")
            r_lay.addWidget(self._boost_lbl)

            act_row = QHBoxLayout()
            act_row.setSpacing(8)
            q_ss = (
                "QPushButton { background: #1e2235; color: #e5e7eb; border: 1px solid #2e334d; border-radius: 9px; "
                "padding: 8px 6px; font-size: 11.5px; font-weight: 600; }"
                "QPushButton:hover { background: #292e47; border-color: #454c73; color: #ffffff; }"
            )
            self._btn_ram = QPushButton("Clean RAM")
            self._btn_ram.setFixedHeight(52)
            self._btn_ram.setCursor(Qt.CursorShape.PointingHandCursor)
            self._btn_ram.setStyleSheet(q_ss)
            self._btn_ram.clicked.connect(self.clean_ram_requested.emit)

            self._btn_surp = QPushButton("Surprise Me")
            self._btn_surp.setFixedHeight(52)
            self._btn_surp.setCursor(Qt.CursorShape.PointingHandCursor)
            self._btn_surp.setStyleSheet(q_ss)
            self._btn_surp.clicked.connect(self.surprise_requested.emit)

            act_row.addWidget(self._btn_ram, 1)
            act_row.addWidget(self._btn_surp, 1)
            r_lay.addLayout(act_row)
            r_lay.addStretch()
            outer.addWidget(self._right_box)

        def set_theme(self, accent: str, btn_color: str):
            self.accent = accent
            self.btn_color = btn_color
            self._boost_lbl.setStyleSheet(f"color: {btn_color}; font-size: 11.5px; font-weight: 800; background: transparent; border: none;")
            self._sync_labels()

        def set_power_interval(self, ms: int):
            pass  # Zero background timers (0% idle CPU)

        def clear_caches(self):
            pass

        def _clear_cards(self):
            self._card_play_btns.clear()
            while self._cards_row.count():
                it = self._cards_row.takeAt(0)
                if it.widget() is not None:
                    it.widget().hide()
                    it.widget().deleteLater()

        def set_games(self, games: list, running_ids: set):
            self.games = list(games or ())[:4]
            self.running_ids = set(running_ids or ())
            self.setVisible(bool(self.games))
            self._clear_cards()
            if not self.games:
                return

            for g in self.games:
                gid = g["id"]
                card = QFrame()
                card.setObjectName("ContinueCard")
                card.setFixedHeight(74)
                card.setStyleSheet(
                    "QFrame#ContinueCard { background: #141724; border: 1px solid #262a40; border-radius: 11px; }"
                    f"QFrame#ContinueCard:hover {{ border-color: {self.accent}; }}"
                )
                cl = QHBoxLayout(card)
                cl.setContentsMargins(8, 8, 10, 8)
                cl.setSpacing(10)

                thumb = QLabel()
                thumb.setFixedSize(44, 58)
                thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
                thumb.setStyleSheet("background: #0d0f18; border-radius: 7px; border: 1px solid rgba(255,255,255,24);")
                cov_pm = get_cached_cover_pixmap(g.get("cover_path", ""), 44, 58, is_missing=False)
                if cov_pm is not None and not cov_pm.isNull():
                    thumb.setPixmap(cov_pm)
                else:
                    ic_pm, _ = get_cached_tile_icon(g.get("icon_path", ""), g.get("exe_path", ""), has_cover=False, is_missing=False)
                    if ic_pm is not None and not ic_pm.isNull():
                        thumb.setPixmap(ic_pm.scaled(30, 30, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
                    else:
                        thumb.setPixmap(svg_pixmap("gamepad", self.btn_color, 24, 16))
                cl.addWidget(thumb)

                meta_col = QVBoxLayout()
                meta_col.setContentsMargins(0, 0, 0, 0)
                meta_col.setSpacing(2)
                t_lbl = QLabel(g.get("name", "Game"))
                t_lbl.setStyleSheet("color: #ffffff; font-size: 12.5px; font-weight: 700; background: transparent; border: none;")
                lp_txt = fmt_last_played(g.get("last_played"))
                sub_lbl = QLabel(f"Last played: {lp_txt}" if g.get("last_played") else "Ready to play")
                sub_lbl.setStyleSheet("color: #8b8ca6; font-size: 10.5px; background: transparent; border: none;")

                b_play = QPushButton("▶ PLAY")
                b_play.setFixedSize(78, 22)
                b_play.setCursor(Qt.CursorShape.PointingHandCursor)
                b_play.clicked.connect(lambda _, g_id=gid: self.launch_requested.emit(g_id))
                self._card_play_btns[gid] = b_play

                meta_col.addWidget(t_lbl)
                meta_col.addWidget(sub_lbl)
                meta_col.addSpacing(2)
                meta_col.addWidget(b_play)
                cl.addLayout(meta_col, 1)
                self._cards_row.addWidget(card, 1)

            self._sync_labels()

        def _sync_labels(self):
            for gid, btn in self._card_play_btns.items():
                if gid in self.running_ids:
                    btn.setText("● PLAYING")
                    btn.setStyleSheet(
                        "QPushButton { background: #166534; color: #bbf7d0; border: none; border-radius: 6px; font-size: 10px; font-weight: 800; }"
                    )
                else:
                    btn.setText("▶ PLAY")
                    btn.setStyleSheet(
                        f"QPushButton {{ background: {self.btn_color}; color: #0e0b16; border: none; border-radius: 6px; font-size: 10px; font-weight: 800; }}"
                        f"QPushButton:hover {{ background: {self.accent}; color: #ffffff; }}"
                    )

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
        """Ultra-light icon-focused glass tile with on-demand hover transitions."""
        tile_clicked = Signal(str, object)
        tile_reordered = Signal(str, str)
        inspect_requested = Signal(str)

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
            tile_aspect: str = "landscape",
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

            self._cover_sig = (game.get("cover_path", ""), tw, th, bool(is_missing))
            self.cover_pm = get_cached_cover_pixmap(self._cover_sig[0], tw, th, is_missing=self._cover_sig[3])
            self._icon_sig = (game.get("icon_path", ""), game.get("exe_path", ""), bool(is_missing))
            self.icon_large = None
            if self.cover_pm is None:
                self.icon_large, _ = get_cached_tile_icon(
                    self._icon_sig[0],
                    self._icon_sig[1],
                    has_cover=False,
                    is_missing=self._icon_sig[2],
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

        def refresh_state(self, game: dict, is_running: bool, is_missing: bool, is_selected: bool):
            """Update tile metadata, badges, star icon, and playing status in place without rebuilding the widget."""
            self.game = game
            self.is_running = bool(is_running)
            self.is_missing = bool(is_missing)
            self.is_selected = bool(is_selected)
            new_cov_sig = (game.get("cover_path", ""), self.width(), self.height(), self.is_missing)
            if new_cov_sig != self._cover_sig:
                self._cover_sig = new_cov_sig
                self.cover_pm = get_cached_cover_pixmap(
                    new_cov_sig[0], new_cov_sig[1], new_cov_sig[2], is_missing=new_cov_sig[3]
                )
            new_ic_sig = (game.get("icon_path", ""), game.get("exe_path", ""), self.is_missing)
            if self.cover_pm is None and (new_ic_sig != self._icon_sig or self.icon_large is None):
                self._icon_sig = new_ic_sig
                self.icon_large, _ = get_cached_tile_icon(
                    new_ic_sig[0], new_ic_sig[1], has_cover=False, is_missing=new_ic_sig[2]
                )
            new_name = game.get("name", "Untitled Game")
            self._initials = "".join(word[0] for word in new_name.split()[:2]).upper() or "G"
            if hasattr(self, "title_w") and self.title_w.full_title != new_name:
                self.title_w.full_title = new_name
                self.title_w.lbl.setToolTip(new_name)
                self.title_w._apply_elided()
            fav = bool(game.get("favorite"))
            hidden = bool(game.get("hidden"))
            if hasattr(self, "btn_fav"):
                self.btn_fav.setIcon(svg_icon("star_fill" if fav else "star", "#facc15" if fav else "#e5e7eb", 12))
                if not self._hovered:
                    self.btn_fav.setVisible(fav)
            if hasattr(self, "btn_hid"):
                self.btn_hid.setToolTip("Unhide" if hidden else "Hide")
                self.btn_hid.setIcon(svg_icon("eye" if hidden else "eye_off", "#e5e7eb", 12))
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
                self.meta_lbl.setText(meta_txt)
                self.meta_lbl.setStyleSheet(
                    f"color: {'#fdba74' if self.is_missing else '#cbd5e1'}; font-size: 11px; font-weight: 600; background: transparent; border: none;"
                )
                self.meta_lbl.setVisible(bool(meta_txt))
            self._card_grad_key = None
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
            new_cov_sig = (self.game.get("cover_path", ""), tw, th, self.is_missing)
            if new_cov_sig != self._cover_sig:
                self._cover_sig = new_cov_sig
                self.cover_pm = get_cached_cover_pixmap(
                    new_cov_sig[0], tw, th, is_missing=self.is_missing
                )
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

            # 1) Cached gradient card background & centered icon pedestal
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
                p.drawPixmap(rect, self.cover_pm, QRectF(0.0, 0.0, float(self.cover_pm.width()), float(self.cover_pm.height())))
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
                p.setPen(QColor(255, 255, 255, 130))
                p.drawText(QRectF(rect.x(), rect.y() + 14, rect.width(), rect.height() * 0.55), Qt.AlignmentFlag.AlignCenter, self._initials)

            # 2) Subtle glass tint (0% = completely off)
            if self.glass_blur > 0:
                glass_alpha = int((self.glass_blur / 100.0) * 46)
                if glass_alpha > 0:
                    p.fillRect(rect, QColor(255, 255, 255, glass_alpha))

            # 3) Dark bottom gradient for crisp white title contrast (cached per height)
            if self._dark_grad_h != h or self._dark_grad_brush is None:
                dark_grad = QLinearGradient(0, h * 0.34, 0, h)
                dark_grad.setColorAt(0.0, QColor(8, 8, 15, 0))
                dark_grad.setColorAt(0.55, QColor(8, 8, 15, 185))
                dark_grad.setColorAt(1.0, QColor(8, 8, 15, 245))
                self._dark_grad_h = h
                self._dark_grad_brush = QBrush(dark_grad)
            p.fillRect(rect, self._dark_grad_brush)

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
                else:
                    _src = (self.game.get("source") or "").lower()
                    if _src == "steam":
                        pills.append(("Steam", QColor(37, 99, 235, 205), QColor("#e2e8f0")))
                    elif _src == "epic":
                        pills.append(("Epic", QColor(51, 65, 85, 225), QColor("#f1f5f9")))
                    elif _src == "gog":
                        pills.append(("GOG", QColor(126, 34, 206, 215), QColor("#f3e8ff")))
                    elif _src == "riot":
                        pills.append(("Riot", QColor(185, 28, 28, 220), QColor("#fee2e2")))
                    elif _src == "xbox":
                        pills.append(("Xbox", QColor(21, 128, 61, 220), QColor("#dcfce7")))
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
        def __init__(self, icon_path: str, exe_path: str, title: str, accent: str, is_missing: bool, cover_path: str = "", parent=None):
            super().__init__(parent)
            self.setFixedSize(112, 54)
            self.title = title
            self.accent = accent
            self.is_missing = is_missing
            self.cov_pm = get_cached_cover_pixmap(cover_path, 112, 54, is_missing=is_missing) if cover_path else None
            self.ic_pm = None
            if self.cov_pm is None:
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
            grad = QLinearGradient(0, 0, w, h)
            if self.is_missing:
                grad.setColorAt(0.0, QColor("#2a2a30"))
                grad.setColorAt(1.0, QColor("#18181d"))
            else:
                c1 = QColor(self.accent)
                c1.setAlpha(90)
                grad.setColorAt(0.0, c1)
                grad.setColorAt(1.0, QColor("#141322"))
            p.fillRect(0, 0, w, h, QBrush(grad))
            if self.cov_pm is not None and not self.cov_pm.isNull():
                p.drawPixmap(QRectF(0.0, 0.0, float(w), float(h)), self.cov_pm, QRectF(0.0, 0.0, float(self.cov_pm.width()), float(self.cov_pm.height())))
            elif self.ic_pm is not None:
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
            is_uri_store = g.get("source") in ("steam", "epic", "xbox")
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

"""MainWindow GUI, single-instance socket signaling, and application entrypoint."""
from concurrent.futures import ThreadPoolExecutor
import ctypes
import datetime
import gc
import html
import json
import os
import random
import shlex
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

from .constants import *  # noqa: F401,F403
from .win32_api import *  # noqa: F401,F403
from .core import *  # noqa: F401,F403
from .win32_api import (
    _get_win32_api,
    _unquote_win_token,
    _win32_find_pids_by_name,
    _win32_is_pid_running,
    _win32_snapshot_processes,
)
from .ui_widgets import *  # noqa: F401,F403
from .ui_widgets import _PYSIDE6_IMPORT_ERR

if HAS_PYSIDE6:
    from .ui_widgets import (
        _SMOOTH_CLOCK,
        _TILE_COVER_CACHE,
        _TILE_ICON_CACHE,
        _load_highres_exe_pixmap,
    )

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
        steam_import_done = Signal(list, str)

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
            self._importing_steam = False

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
            self.steam_import_done.connect(self._on_steam_import_done)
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
            self._cover_boot_timer = QTimer(self)
            self._cover_boot_timer.setTimerType(Qt.TimerType.CoarseTimer)
            self._cover_boot_timer.setSingleShot(True)
            self._cover_boot_timer.timeout.connect(self._queue_missing_covers)
            self._cover_boot_timer.start(350)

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
                if self._is_inspector_open():
                    self.inspector.close_drawer()
                else:
                    self.show_settings_dialog()
            elif act == "back":
                if self._is_inspector_open():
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
                if self.inspector is not None:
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
            for t_obj in (
                getattr(self, "_cover_boot_timer", None),
                getattr(self, "_clock_timer", None),
                getattr(self, "_play_timer", None),
                getattr(self, "_pad_timer", None),
                getattr(getattr(self, "hero_widget", None), "_cycle_timer", None),
                getattr(self, "_zoom_save_timer", None),
                getattr(self, "_win_geo_save_timer", None),
                getattr(self, "_search_timer", None),
                getattr(self, "_art_render_timer", None),
                getattr(self, "_status_clear_timer", None),
                getattr(self, "_update_check_timer", None),
                getattr(self, "_desktop_scan_timer", None),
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
            if self._is_inspector_open() and self.inspector._gid:
                self.inspector._save_args()
            if hasattr(self, "discord_rpc"):
                self.discord_rpc.clear_and_disconnect()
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
                    u32 = _get_win32_api("user32_win")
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
                if self._hotkey_registered or self._rescue_hotkey_registered:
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
            sc_ref = QShortcut(QKeySequence("Ctrl+R"), self)
            sc_ref.activated.connect(self._on_manual_refresh)
            sc_f5 = QShortcut(QKeySequence("F5"), self)
            sc_f5.activated.connect(self._on_manual_refresh)
            sc_set = QShortcut(QKeySequence("Ctrl+,"), self)
            sc_set.activated.connect(self.show_settings_dialog)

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
            dismissed = self.data["settings"].get("dismissed_desktop_keys", [])

            def _accept_dropped_rec(rec_item: dict):
                nonlocal added, skipped
                if add_game_if_unique(self.data, rec_item):
                    if force_gpu:
                        self._apply_high_gpu_for_game(rec_item)
                    dk = make_desktop_game_key(rec_item)
                    if dk in dismissed:
                        dismissed.remove(dk)
                    added += 1
                else:
                    skipped += 1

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
                    _accept_dropped_rec(rec)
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
                    _accept_dropped_rec(rec)
                elif p.is_dir():
                    for gname, gexe, gdir in scan_folder_for_games(p):
                        rec = make_game_record(gname, gexe, "folder", install_dir=gdir)
                        enrich_new_game_record(rec, steam_dir=steam_root)
                        _accept_dropped_rec(rec)

            if added > 0:
                save_data(self.data, self.reg_path)
            msg = f"Dropped: added {added} game(s)"
            if skipped:
                msg += f", skipped {skipped} duplicate(s)"
            self.refresh_ui(msg)
            if added > 0:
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
            self.inspector = None  # Lazily instantiated on first open_game_inspector() to save boot RAM & time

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
            for sw in (self.sw_gpu, self.sw_startup, self.sw_start_tray):
                sw.accent = t["accent"]
                sw.update()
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
            if self.inspector is not None and hasattr(self.inspector, "_scroll"):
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
            if self._is_inspector_open():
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

        def _ensure_inspector(self):
            if self.inspector is None and hasattr(self, "canvas"):
                self.inspector = GameInspectorDrawer(self, self.canvas)
                self.inspector.setGeometry(self.canvas.rect())
                t = self._cur_theme()
                if hasattr(self.inspector, "_scroll"):
                    style_transparent_scroll_area(self.inspector._scroll, t["accent"], t["btn"])
            return self.inspector

        def _is_inspector_open(self) -> bool:
            return self.inspector is not None and self.inspector.isVisible()

        def open_game_inspector(self, gid: str):
            ins = self._ensure_inspector()
            if ins is not None:
                ins.open_for_game(gid)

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
            if self._is_inspector_open() and self.inspector._gid:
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
            if self._is_inspector_open() and self.inspector._gid in self.selected_ids:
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
            if self._quitting or self._active_update_dlg is not None:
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
            if self._quitting:
                return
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
                    if self._is_inspector_open() and self.inspector._gid == gid:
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

        def _update_sidebar_counts(self, all_games: list = None, now_ts: float = None):
            games = all_games if all_games is not None else self.data.get("games", [])
            ts = now_ts if now_ts is not None else time.time()
            vis_cnt = hid_cnt = fav_cnt = rec_cnt = fgt_cnt = 0
            for g in games:
                if g.get("hidden"):
                    hid_cnt += 1
                else:
                    vis_cnt += 1
                    if g.get("favorite"):
                        fav_cnt += 1
                    if g.get("last_played"):
                        rec_cnt += 1
                    if is_game_forgotten(g, now_ts=ts):
                        fgt_cnt += 1
            self.nav_all.set_count(vis_cnt)
            self.nav_fav.set_count(fav_cnt)
            self.nav_rec.set_count(rec_cnt)
            self.nav_fgt.set_count(fgt_cnt)
            self.nav_hid.set_count(hid_cnt)
            self.footer_count_lbl.setText(f"{vis_cnt} game{'' if vis_cnt == 1 else 's'}")

        def update_tile_in_place(self, gid: str) -> bool:
            """Update a single game's Grid tile, sidebar counts, and hero banner in place with zero rebuilds.
            Returns True if updated incrementally, or False when visible membership/order changed and a full render is needed.
            """
            if self.current_view != "grid" or gid not in self._tile_widgets:
                return False
            all_games = self.data.get("games", [])
            game = next((g for g in all_games if g["id"] == gid), None)
            if game is None:
                return False
            sort_idx = self.sort_combo.currentIndex()
            filtered = filter_and_sort_games(
                all_games, self.current_filter, self.search_input.text(), sort_idx
            )
            new_order = [g["id"] for g in filtered]
            if new_order != self._visible_order_ids:
                return False
            self._update_sidebar_counts(all_games)
            tile = self._tile_widgets[gid]
            tile.refresh_state(
                game=game,
                is_running=(gid in self.running_sessions),
                is_missing=is_game_missing(game),
                is_selected=(gid in self.selected_ids),
            )
            if hasattr(self, "hero_widget"):
                self.hero_widget.running_ids = set(self.running_sessions.keys())
                self.hero_widget._sync_labels()
            return True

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
            self._update_sidebar_counts(all_games)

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
            self._sync_discord_rpc_async()
            if not self.update_tile_in_place(gid):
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
                            if cpu_priority != "normal" or cpu_affinity:
                                apply_process_cpu_tuning(pid=cpid, priority_key=cpu_priority, affinity_spec=cpu_affinity)
                            elapsed_child = _wait_child_exit(cpid, cname)
                            if close_wrapper_on_exit and not self._is_session_stopped(gid):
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
                    if use_watch and not self._is_session_stopped(gid):
                        found, w_el = self._wait_for_watch_exe(gid, watch_exe, cpu_priority, cpu_affinity)
                        if found:
                            if close_wrapper_on_exit and launched_pid[0] > 0 and not self._is_session_stopped(gid):
                                terminate_wrapper_pid_gracefully(launched_pid[0], exe_path)
                            if gid in self.running_sessions:
                                self.game_finished.emit(gid, gname, w_el, self._is_session_rescued(gid))
                            return
                        wrapper_name = os.path.basename(exe_path)
                        while wrapper_name and is_process_running_by_name(wrapper_name):
                            if self._is_session_stopped(gid):
                                break
                            time.sleep(0.35)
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
                for _ in range(6):
                    if self._is_session_stopped(gid):
                        break
                    time.sleep(0.5)
                if not self._quitting and gid in self.running_sessions:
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
            self._sync_discord_rpc_async()
            self._update_now_playing_bar()
            if not self.running_sessions and self.data["settings"].get("hide_on_play", True) and not self._quitting:
                self.restore_from_tray()
            msg = f"Rescued {gname}" if was_rescued else f"Finished playing {gname}"
            self._sync_inspector_after_mutation()
            self.set_status(msg)
            if not self.update_tile_in_place(gid):
                self.render_games()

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
                if added > 0:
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
            """Scan Steam libraries asynchronously off the UI thread so large libraries never stall the UI."""
            if self._importing_steam:
                self.set_status("Already scanning Steam libraries...")
                return
            self._importing_steam = True
            self.set_status("Scanning Steam libraries...", auto_clear_ms=0)

            def _worker():
                try:
                    steam_root = get_steam_path()
                    libs = parse_steam_libraries(steam_root) if steam_root else []
                    if not libs:
                        self.steam_import_done.emit([], "Steam installation not found")
                        return
                    records = []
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
                            records.append(rec)
                    self.steam_import_done.emit(records, "")
                except Exception as exc:
                    self.steam_import_done.emit([], f"Steam import failed: {exc}")

            threading.Thread(target=_worker, name="GamesBai_SteamScan", daemon=True).start()

        def _on_steam_import_done(self, records: list, err_msg: str):
            self._importing_steam = False
            if self._quitting:
                return
            if err_msg:
                self.set_status(err_msg)
                return
            force_gpu = self.data["settings"].get("force_high_gpu", True)
            added, skipped = 0, 0
            for rec in records:
                if add_game_if_unique(self.data, rec):
                    if rec.get("exe_path") and force_gpu:
                        self._apply_high_gpu_for_game(rec)
                    added += 1
                else:
                    skipped += 1
            if added > 0:
                save_data(self.data, self.reg_path)
            msg = f"Imported {added} Steam game(s)"
            if skipped:
                msg += f", skipped {skipped} duplicate(s)"
            self.refresh_ui(msg)
            if added > 0:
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
            if self._is_inspector_open() and self.inspector._gid == gid:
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
            if not self.update_tile_in_place(gid):
                self.render_games()

        def delete_game(self, gid: str):
            if gid in self.running_sessions:
                self.stop_tracking_game(gid)
            if self._is_inspector_open() and self.inspector._gid == gid:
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
                    f"<b>Library Store:</b> {html.escape(str(get_storage_file_path(self.reg_path)))} (Atomic JSON)<br>"
                    f"<b>Renderer:</b> Native Lightweight Rasterizer (60+ FPS On-Demand, Zero Idle CPU)<br>"
                    f"<b>Xbox Controller:</b> {'Enabled' if self.data['settings'].get('controller_nav', False) else 'Off (enable in Settings)'}<br>"
                    f"<b>Global Hotkeys:</b> Summon Ctrl+Alt+G ({'Active' if self._hotkey_registered else 'Unavailable'})  •  Rescue Ctrl+Alt+Backspace ({'Active' if self._rescue_hotkey_registered else 'Off'})<br>"
                    f"<b>Active Power Plan:</b> {html.escape(pp_name)}  (Auto on play: {html.escape(pp_mode.capitalize())})<br>"
                    f"<b>Windows Game Mode:</b> {gm_txt}  •  <b>Win11 HAGS:</b> {html.escape(hags_txt)}<br>"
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
                    "Ctrl+Alt+G: Summon/hide launcher  •  Ctrl+Alt+Backspace: Frozen-Game Rescue  •  Ctrl+F: Search  •  Ctrl+R / F5: Refresh  •  Ctrl+,: Settings  •  Ctrl+Scroll: Zoom tiles  •  Middle-Click: Game Inspector  •  Double-Click Title: Rename."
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
        from .selftest import run_self_tests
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

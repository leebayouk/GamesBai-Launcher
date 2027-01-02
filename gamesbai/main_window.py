"""MainWindow GUI, single-instance socket signaling, and application entrypoint."""
from concurrent.futures import ThreadPoolExecutor
import ctypes
import datetime
import gc
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

from .constants import (
    APP_DISPLAY_NAME,
    APP_REG_PATH,
    APP_VERSION,
    COVERS_DIR,
    DEFAULT_BOOSTER_APPS,
    DEFAULT_STOREFRONT_CLIENTS,
    GITHUB_REPO,
    HOTKEY_ID_RESCUE,
    HOTKEY_ID_TOGGLE,
    ICONS_DIR,
    MOD_ALT,
    MOD_CONTROL,
    MOD_NOREPEAT,
    RIOT_CLIENT_EXE_NAME,
    SINGLE_INSTANCE_KEY,
    THEMES,
    TILE_ASPECT_LABELS,
    TILE_ASPECT_MODES,
    VK_BACK,
    VK_G,
)
from .win32_api import (
    DiscordRPCClient,
    XboxControllerPoller,
    _get_win32_api,
    apply_windows_backdrop,
    build_clean_game_env,
    choose_target_power_plan,
    clean_win32_dll_search_dir,
    create_win32_stop_event,
    ensure_ultimate_power_plan,
    force_terminate_game_process,
    get_active_power_plan,
    get_gpu_preference,
    get_steam_path,
    get_windows_game_mode,
    get_windows_memory_status,
    is_process_running_by_name,
    list_windows_power_plans,
    open_path_in_os,
    purge_windows_standby_ram,
    resolve_windows_lnk,
    resolve_windows_lnk_info,
    set_active_power_plan,
    set_display_keep_awake,
    set_gpu_preference,
    set_launcher_gaming_eco_mode,
    set_startup_registry,
    set_windows_game_mode,
    trim_windows_working_set,
    validate_discord_client_id,
)
from .core import (
    AsyncDataSaver,
    DEFAULT_WINDOW_H,
    DEFAULT_WINDOW_W,
    SoundEffectsManager,
    add_game_if_unique,
    apply_riot_shortcut_metadata,
    apply_steam_playtime_map,
    backup_game_save_folder,
    auto_detect_game_icon,
    boost_close_apps,
    boost_restore_apps,
    build_launch_plan,
    build_scrollbar_qss,
    check_break_reminder,
    check_github_latest_release,
    clamp_window_geometry,
    clear_anim_image_cache,
    close_http_pool,
    close_storefront_clients,
    compute_store_filter_counts,
    compute_store_manifest_fingerprint,
    compute_tile_dimensions,
    compute_window_popup_frame,
    configure_gacha_launcher_record,
    configure_valorant_record,
    default_data,
    detect_resize_edges,
    download_update_installer,
    enrich_new_game_record,
    ensure_data_dirs,
    exp_damp,
    export_library_backup_zip,
    fetch_online_cover_for_game,
    filter_and_sort_games,
    find_duplicate_game,
    find_local_steam_cover,
    find_main_exe,
    fmt_bytes,
    fmt_elapsed,
    fmt_last_played,
    fmt_playtime,
    get_steam_libraries,
    get_store_watch_dirs,
    get_storage_file_path,
    install_crash_log_hooks,
    is_game_forgotten,
    is_game_missing,
    launch_silent_update_installer,
    load_data,
    log_event,
    make_desktop_game_key,
    make_game_record,
    make_variant_label,
    parse_process_list,
    parse_steam_acf,
    parse_steam_libraries,
    parse_storefront_list,
    parse_windows_url_shortcut,
    pretty_name_from_exe,
    read_steam_local_playtimes,
    record_play_session,
    reorder_games_custom,
    resolve_graphics_target_exe,
    resolve_known_steam_exe,
    resolve_steam_acf_details,
    resolve_theme_palette,
    restore_library_backup_zip,
    run_action_command,
    scan_desktop_for_games,
    scan_folder_for_games,
    select_tray_recent_games,
    sgdb_fetch_and_save_game_art,
    switch_game_variant,
    sync_installed_store_games,
    unmerge_game_variants,
    write_artwork_file_safe,
)
from .ui_widgets import (
    HAS_PYSIDE6,
    _PYSIDE6_IMPORT_ERR,
)

if HAS_PYSIDE6:
    from .ui_widgets import (
        AnimatedParticleCanvas,
        BrandLogo,
        DraggableTopBar,
        EmptyHeroCircle,
        VirtualizedListView,
        VirtualizedTileGrid,
        FullCoverTile,
        GameInspectorDrawer,
        GameListRow,
        GlobalHotkeyFilter,
        InlineTitleWidget,
        ModernComboBox,
        MomentumScrollArea,
        NavRow,
        QAction,
        QActionGroup,
        QApplication,
        QEvent,
        QFileDialog,
        QFileSystemWatcher,
        QFont,
        QFrame,
        QImageReader,
        QHBoxLayout,
        QKeySequence,
        QLabel,
        QLineEdit,
        QLocalServer,
        QLocalSocket,
        QMainWindow,
        QMenu,
        QPixmapCache,
        QPoint,
        QPushButton,
        QRect,
        QScrollArea,
        QShortcut,
        QSize,
        QSizeGrip,
        QSizePolicy,
        QSlider,
        QSystemTrayIcon,
        QTimer,
        QVBoxLayout,
        QWidget,
        Qt,
        RippleButton,
        RoundedThumb,
        SidebarRailOverlay,
        Signal,
        StorePillRailOverlay,
        StartupSplash,
        TILE_MIME,
        ThemeDot,
        ToastOverlay,
        ToggleSwitch,
        _SMOOTH_CLOCK,
        _COVER_ART_CACHE,
        _COVER_DOM_COLOR_CACHE,
        _TILE_ICON_CACHE,
        _load_highres_exe_pixmap,
        app_brand_icon,
        evict_cached_cover_path,
        evict_cached_icon_path,
        get_cover_dominant_hex,
        get_cover_dominant_hex_cached,
        set_active_motion_preset,
        shutdown_async_thumb_pool,
        style_transparent_scroll_area,
        svg_icon,
        svg_pixmap,
    )
    from .dialogs import DialogsMixin
    from .session_tracker import SessionTrackerMixin


    class MainWindow(SessionTrackerMixin, DialogsMixin, QMainWindow):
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
        steam_import_done = Signal(list, dict, str)
        store_scan_done = Signal(list)
        save_backup_done = Signal(str, dict, bool)
        cover_picker_results = Signal(int, list, str)
        cover_thumb_ready = Signal(str, bytes)
        store_sync_done = Signal(dict, bool)
        play_tick = Signal()
        _EDGE_EVENT_TYPES = frozenset((
            QEvent.Type.MouseMove,
            QEvent.Type.MouseButtonPress,
            QEvent.Type.MouseButtonRelease,
            QEvent.Type.Leave,
        ))

        def __init__(self, reg_path: str = APP_REG_PATH, enable_system_integrations: bool = True, initial_data: dict = None):
            super().__init__()
            ensure_data_dirs()
            self.reg_path = reg_path
            self._integrations = enable_system_integrations
            self._quitting = False
            self._first_render_done = False
            self._deferred_render = False

            self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
            self.setWindowTitle(APP_DISPLAY_NAME)
            self.setMinimumSize(820, 560)
            self.setWindowIcon(app_brand_icon())
            self.setAcceptDrops(True)

            self.data = initial_data if isinstance(initial_data, dict) else load_data(self.reg_path)
            self._games_by_id = {}
            self._rebuild_game_index()
            self._syncing_stores = False
            self._store_watcher = None
            self.sfx = SoundEffectsManager(
                muted=bool(self.data["settings"].get("sound_muted", False)),
                volume=int(self.data["settings"].get("sfx_volume", 85)),
            )
            self.xbox = XboxControllerPoller()
            self.discord_rpc = DiscordRPCClient()
            self._importing_steam = False

            self.current_filter = "all"
            self.store_filter = "all"
            saved_view = self.data["settings"].get("view_mode", "grid")
            self.current_view = saved_view if saved_view in ("grid", "list") else "grid"
            self.running_sessions = {}
            self.selected_ids = set()
            self._last_selected_gid = None
            self._visible_order_ids = []
            self._focused_idx = -1
            self._focused_gid = ""
            self._data_saver = AsyncDataSaver(delay_sec=0.18)
            self._fetching_covers = set()
            self._title_widgets = {}
            self._tile_widgets = {}
            self._list_row_widgets = {}
            self._missing_cache_ts = 0.0
            self._missing_cache_map = {}
            self._cleaned_up = False
            self._animating_reveal = False
            self._reveal_target_pos = None
            self._virtual_grid = None
            self._virtual_list = None
            self._cur_tile_scale = float(self.data["settings"].get("tile_scale", 80))
            self._target_tile_scale = self._cur_tile_scale
            self._last_applied_tile_dim = compute_tile_dimensions(
                self._cur_tile_scale, self.data["settings"].get("tile_aspect", "portrait")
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
            self._art_dirty_gids = set()
            self._art_pool = None
            self._power_lock = threading.Lock()
            self._cached_gpus = None
            self._status_clear_timer = QTimer(self)
            self._status_clear_timer.setTimerType(Qt.TimerType.CoarseTimer)
            self._status_clear_timer.setSingleShot(True)
            self._status_clear_timer.timeout.connect(lambda: self.status_lbl.setText("") if hasattr(self, "status_lbl") else None)
            self._hover_leave_timer = QTimer(self)
            self._hover_leave_timer.setSingleShot(True)
            self._hover_leave_timer.timeout.connect(self._flush_hover_leave)
            self._cap_btns = ()
            self._hotkey_registered = False
            self._rescue_hotkey_registered = False
            self._single_server = None
            self.tray = None
            self._saved_power_plan_guid = ""
            self._saved_power_plan_name = ""
            self._boosted_apps = []
            self._booster_lock = threading.Lock()
            self._checking_updates = False
            self._downloading_update = False
            self._latest_update_info = None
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
            self.save_backup_done.connect(self._on_save_backup_done)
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
            self.sfx.prewarm_async()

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
            self._play_hb_stop = None
            self._play_hb_thread = None
            self._play_last_tick_mono = 0.0
            self.play_tick.connect(self._tick_second, Qt.ConnectionType.QueuedConnection)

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

            self.store_sync_done.connect(self._on_store_sync_done)
            self._store_sync_timer = QTimer(self)
            self._store_sync_timer.setTimerType(Qt.TimerType.CoarseTimer)
            self._store_sync_timer.setSingleShot(True)
            self._store_sync_timer.timeout.connect(lambda: self._start_store_sync(force=False, manual=False))
            self._store_watch_debounce = QTimer(self)
            self._store_watch_debounce.setTimerType(Qt.TimerType.CoarseTimer)
            self._store_watch_debounce.setSingleShot(True)
            self._store_watch_debounce.timeout.connect(lambda: self._start_store_sync(force=True, manual=False))
            if self._integrations and self.data["settings"].get("auto_sync_stores", True):
                self._store_sync_timer.start(2800)
                self._setup_store_watcher()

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

        def _purge_memory_caches(self):
            """Release cached hero/backdrop pixmaps and trim process RAM when hidden to tray."""
            if hasattr(self, "toast_overlay"):
                self.toast_overlay.clear()
            _SMOOTH_CLOCK.clear()
            _COVER_ART_CACHE.clear()
            _COVER_DOM_COLOR_CACHE.clear()
            while len(_TILE_ICON_CACHE) > 32:
                _TILE_ICON_CACHE.pop(next(iter(_TILE_ICON_CACHE)))
            clear_anim_image_cache()
            if self._virtual_grid is not None and hasattr(self._virtual_grid, "trim_recycle_pool"):
                self._virtual_grid.trim_recycle_pool()
            if self._virtual_list is not None and hasattr(self._virtual_list, "trim_recycle_pool"):
                self._virtual_list.trim_recycle_pool()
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
            shutdown_async_thumb_pool(only_if_idle=True)
            close_http_pool()
            gc.collect()
            trim_windows_working_set()

        def _sync_power_state(self):
            """Pause all optional timers when hidden/inactive to guarantee 0% idle CPU."""
            visible = self.isVisible() and not self.isMinimized() and not self._quitting
            active = visible and self.isActiveWindow()
            ms = 33 if active else (60 if visible else 0)

            if hasattr(self, "canvas"):
                self.canvas.set_power_interval(ms)
            for _tile_w in list(self._tile_widgets.values()):
                if hasattr(_tile_w, "set_window_anim_state"):
                    _tile_w.set_window_anim_state(visible, active)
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
                    if hasattr(self, "_hover_leave_timer") and self._hover_leave_timer.isActive():
                        self._hover_leave_timer.stop()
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
            if self.running_sessions and not self._quitting and self.data["settings"].get("gaming_eco_mode", True):
                # Lift EcoQoS while window is visible so Windows 11 never throttles the live 1s timer; re-engage when hidden
                want_eco = not visible
                if getattr(self, "_eco_throttled", None) != want_eco:
                    self._eco_throttled = want_eco
                    set_launcher_gaming_eco_mode(want_eco)
            if hasattr(self, "_play_timer"):
                if not self.running_sessions or self._quitting:
                    if self._play_timer.isActive():
                        self._play_timer.stop()
                    self._stop_play_heartbeat()
                elif visible:
                    need_restart = (
                        not self._play_timer.isActive()
                        or self._play_timer.interval() != 1000
                        or self._play_timer.timerType() != Qt.TimerType.PreciseTimer
                    )
                    if need_restart:
                        if self._play_timer.isActive():
                            self._play_timer.stop()
                        self._play_timer.setTimerType(Qt.TimerType.PreciseTimer)
                        self._play_timer.start(1000)
                    self._start_play_heartbeat()
                    self._update_now_playing_bar()
                else:
                    # Minimized to tray while playing: CoarseTimer every 15s for break reminders & 60s playtime checkpoints
                    need_restart = (
                        not self._play_timer.isActive()
                        or self._play_timer.interval() != 15000
                        or self._play_timer.timerType() != Qt.TimerType.CoarseTimer
                    )
                    if need_restart:
                        if self._play_timer.isActive():
                            self._play_timer.stop()
                        self._play_timer.setTimerType(Qt.TimerType.CoarseTimer)
                        self._play_timer.start(15000)
                    self._start_play_heartbeat()

        def eventFilter(self, obj, event):
            # Fast-path exit on non-mouse events or when maximized/hidden (only needed for frameless edge resize)
            et = event.type()
            if et not in self._EDGE_EVENT_TYPES:
                return False
            if not self.isVisible() or self.isMaximized():
                return False
            if et == QEvent.Type.MouseMove:
                gp = event.globalPosition().toPoint()
                if self._manual_resize_edge:
                    self._apply_manual_resize(gp)
                    return True
                if isinstance(obj, QWidget) and (obj is self or obj.window() is self):
                    lp = self.mapFromGlobal(gp)
                    lx, ly = lp.x(), lp.y()
                    w, h = self.width(), self.height()
                    if 12 < lx < (w - 12) and 12 < ly < (h - 12):
                        if self._resize_cursor_shape is not None:
                            self._clear_resize_cursor()
                        return False
                    m_edge = 3 if obj in self._cap_btns else 7
                    edge = detect_resize_edges(lx, ly, w, h, margin=m_edge)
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
                    m_edge = 3 if obj in self._cap_btns else 7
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

        def _nav_row_step(self) -> int:
            if self.current_view == "grid" and self._virtual_grid is not None:
                return max(1, int(self._virtual_grid._last_layout.get("cols", 1)))
            return 1

        def keyPressEvent(self, event):
            k = event.key()
            if not isinstance(QApplication.focusWidget(), QLineEdit) and k == Qt.Key.Key_Slash:
                self.search_input.setFocus()
                self.search_input.selectAll()
                event.accept()
                return
            if not isinstance(QApplication.focusWidget(), QLineEdit) and self._visible_order_ids:
                if k == Qt.Key.Key_Right:
                    self._move_selection_cursor(1)
                    event.accept()
                    return
                if k == Qt.Key.Key_Left:
                    self._move_selection_cursor(-1)
                    event.accept()
                    return
                if k == Qt.Key.Key_Down:
                    self._move_selection_cursor(self._nav_row_step())
                    event.accept()
                    return
                if k == Qt.Key.Key_Up:
                    self._move_selection_cursor(-self._nav_row_step())
                    event.accept()
                    return
                if k == Qt.Key.Key_Home:
                    self._focus_visible_index(0)
                    event.accept()
                    return
                if k == Qt.Key.Key_End:
                    self._focus_visible_index(len(self._visible_order_ids) - 1)
                    event.accept()
                    return
                if k == Qt.Key.Key_PageDown:
                    self._move_selection_cursor(self._nav_row_step() * 3)
                    event.accept()
                    return
                if k == Qt.Key.Key_PageUp:
                    self._move_selection_cursor(-self._nav_row_step() * 3)
                    event.accept()
                    return
                if k in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self._focused_gid:
                    self.launch_game(self._focused_gid)
                    event.accept()
                    return
                if (
                    k in (Qt.Key.Key_I, Qt.Key.Key_Space)
                    and not (event.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier))
                    and self._focused_gid
                ):
                    self.open_game_inspector(self._focused_gid)
                    event.accept()
                    return
                if (
                    k == Qt.Key.Key_F
                    and not (event.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier))
                    and self._focused_gid
                ):
                    self.toggle_favorite(self._focused_gid)
                    event.accept()
                    return
                if k == Qt.Key.Key_Escape and (self.selected_ids or self._focused_gid):
                    if self.selected_ids:
                        self.clear_selection()
                    else:
                        self._focused_gid = ""
                        self._focused_idx = -1
                        self._sync_tile_selection_ui()
                    event.accept()
                    return
            super().keyPressEvent(event)

        def _focus_visible_index(self, idx: int):
            if not self._visible_order_ids:
                return
            self._focused_idx = max(0, min(len(self._visible_order_ids) - 1, int(idx)))
            gid = self._visible_order_ids[self._focused_idx]
            self._focused_gid = gid
            self._last_selected_gid = gid
            self.sfx.play_async("nav")
            self._sync_tile_selection_ui(scroll_to_gid=gid)

        def _move_selection_cursor(self, step: int):
            if not self._visible_order_ids:
                return
            if self._focused_idx < 0:
                self._focused_idx = 0 if step >= 0 else (len(self._visible_order_ids) - 1)
            else:
                self._focused_idx = (self._focused_idx + step) % len(self._visible_order_ids)
            gid = self._visible_order_ids[self._focused_idx]
            self._focused_gid = gid
            self._last_selected_gid = gid
            self.sfx.play_async("nav")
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
            if act == "right":
                self._move_selection_cursor(1)
            elif act == "left":
                self._move_selection_cursor(-1)
            elif act == "down":
                self._move_selection_cursor(self._nav_row_step())
            elif act == "up":
                self._move_selection_cursor(-self._nav_row_step())
            elif act == "launch" and self._focused_gid:
                self.launch_game(self._focused_gid)
            elif act == "fav" and self._focused_gid:
                self.toggle_favorite(self._focused_gid)
            elif act == "inspect" and self._focused_gid:
                self.open_game_inspector(self._focused_gid)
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
                elif self.selected_ids:
                    self.clear_selection()
                elif self._focused_gid:
                    self._focused_gid = ""
                    self._focused_idx = -1
                    self._sync_tile_selection_ui()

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

        def _rebuild_game_index(self):
            """Maintain an O(1) gid -> game dict lookup map alongside self.data['games']."""
            self._games_by_id = {g["id"]: g for g in self.data.get("games", ()) if isinstance(g, dict) and g.get("id")}

        def _get_game_by_id(self, gid: str):
            """Constant-time O(1) game lookup with automatic self-healing if games list changed externally."""
            if not gid:
                return None
            games = self.data.get("games", ())
            if len(self._games_by_id) != len(games):
                self._rebuild_game_index()
            hit = self._games_by_id.get(gid)
            if hit is not None:
                return hit
            self._rebuild_game_index()
            return self._games_by_id.get(gid)

        def _save_data_async(self, immediate: bool = False, dirty_telemetry: bool = False):
            """Debounced background persistence (only serializes telemetry.json when dirty_telemetry=True)."""
            if immediate:
                self._data_saver.schedule(self.data, self.reg_path, dirty_telemetry=dirty_telemetry)
                self._data_saver.flush()
            else:
                self._data_saver.schedule(self.data, self.reg_path, dirty_telemetry=dirty_telemetry)

        def _save_window_state(self, immediate: bool = False):
            is_max = self.isMaximized()
            win_cfg = self.data["settings"].setdefault("window", {})
            prev = (win_cfg.get("x"), win_cfg.get("y"), win_cfg.get("w"), win_cfg.get("h"), bool(win_cfg.get("maximized")))
            win_cfg["maximized"] = is_max
            if not is_max and self.isVisible():
                g = self.geometry()
                win_cfg["x"], win_cfg["y"], win_cfg["w"], win_cfg["h"] = g.x(), g.y(), g.width(), g.height()
            cur = (win_cfg.get("x"), win_cfg.get("y"), win_cfg.get("w"), win_cfg.get("h"), bool(win_cfg.get("maximized")))
            if cur == prev and not immediate:
                return
            self._save_data_async(immediate=immediate)

        def _update_shell_rounding(self):
            is_max = self.isMaximized()
            backdrop_mode = self.data["settings"].get("win11_backdrop", "off")
            win11_glass = (backdrop_mode != "off")
            shell_bg = "transparent" if win11_glass else self._cur_theme()["bg"]
            sig = (is_max, win11_glass, shell_bg)
            if getattr(self, "_shell_rounding_sig", None) == sig:
                return
            self._shell_rounding_sig = sig
            radius = 0 if is_max else 14
            border = "none" if is_max else "1px solid #26253d"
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

        def showEvent(self, event):
            super().showEvent(event)
            self._sync_power_state()
            self._update_now_playing_bar()

        def enterEvent(self, event):
            super().enterEvent(event)
            if self.running_sessions and not self._quitting:
                self._start_play_heartbeat()
                if not self._play_timer.isActive() or self._play_timer.interval() != 1000:
                    if self._play_timer.isActive():
                        self._play_timer.stop()
                    self._play_timer.setTimerType(Qt.TimerType.PreciseTimer)
                    self._play_timer.start(1000)
                self._update_now_playing_bar()

        def changeEvent(self, event):
            super().changeEvent(event)
            et = event.type()
            if et == QEvent.Type.WindowStateChange:
                self._clear_resize_cursor()
                self._update_shell_rounding()
                if self._virtual_grid is not None or self._virtual_list is not None:
                    QTimer.singleShot(0, self._sync_virtual_grid_deferred)
                self._sync_power_state()
            elif et == QEvent.Type.ActivationChange:
                self._clear_resize_cursor()
                self._sync_power_state()

        def _sync_virtual_grid_deferred(self):
            if self._quitting:
                return
            for vw in (getattr(self, "_virtual_grid", None), getattr(self, "_virtual_list", None)):
                if vw is None:
                    continue
                try:
                    if vw.isVisible():
                        vw.sync_viewport()
                except RuntimeError:
                    pass

        def _schedule_window_state_save(self):
            if (
                self._first_render_done
                and not self._quitting
                and not getattr(self, "_animating_reveal", False)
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
            if hasattr(self, "store_pill_rail") and hasattr(self, "store_bar"):
                self.store_pill_rail.setGeometry(self.store_bar.rect())
                self._sync_store_pill_rail(animate=False)
            self._sync_topbar_responsive()
            self._schedule_window_state_save()

        def _sync_topbar_responsive(self):
            """Keep Search & Filter cleanly spaced without squeezing or clipping on narrow windows."""
            if not hasattr(self, "topbar") or not hasattr(self, "density_slider"):
                return
            tb_w = self.topbar.width()
            want_slider = (self.current_view == "grid") and (tb_w >= 760)
            if (not self.density_slider.isHidden()) != want_slider:
                self.density_slider.setVisible(want_slider)

        def _start_play_heartbeat(self):
            """Dedicated 1s background heartbeat thread active ONLY while a game is running (0% idle CPU).
            Guarantees the Now Playing timer advances every second even if OS/Qt WM_TIMER or WinMM timers stall.
            """
            if self._quitting or not self.running_sessions:
                return
            thr = getattr(self, "_play_hb_thread", None)
            if thr is not None and thr.is_alive():
                return
            stop_ev = threading.Event()
            self._play_hb_stop = stop_ev

            def _hb_loop():
                while not stop_ev.is_set() and not self._quitting and self.running_sessions:
                    step_s = 1.0 if (self.isVisible() and not self.isMinimized()) else 5.0
                    if stop_ev.wait(step_s):
                        break
                    if self._quitting or not self.running_sessions:
                        break
                    try:
                        self.play_tick.emit()
                    except RuntimeError:
                        break

            t_hb = threading.Thread(target=_hb_loop, name="GamesBai_PlayHeartbeat", daemon=True)
            self._play_hb_thread = t_hb
            t_hb.start()

        def _stop_play_heartbeat(self):
            ev = getattr(self, "_play_hb_stop", None)
            if ev is not None:
                ev.set()
            self._play_hb_stop = None
            self._play_hb_thread = None

        def _stop_all_timers(self):
            self._stop_play_heartbeat()
            _SMOOTH_CLOCK.clear()
            if hasattr(self, "sfx"):
                self.sfx.stop()
            for t_obj in (
                getattr(self, "_cover_boot_timer", None),
                getattr(self, "_clock_timer", None),
                getattr(self, "_play_timer", None),
                getattr(self, "_pad_timer", None),
                getattr(self, "_zoom_save_timer", None),
                getattr(self, "_win_geo_save_timer", None),
                getattr(self, "_search_timer", None),
                getattr(self, "_art_render_timer", None),
                getattr(self, "_status_clear_timer", None),
                getattr(self, "_hover_leave_timer", None),
                getattr(self, "_update_check_timer", None),
                getattr(self, "_desktop_scan_timer", None),
                getattr(self, "_store_sync_timer", None),
                getattr(self, "_store_watch_debounce", None),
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
            # Flush any uncheckpointed playtime from active sessions before exiting
            self._checkpoint_active_sessions(force=True)
            for _sgid in list(self.running_sessions.keys()):
                self._signal_session_stop(_sgid)
                self._cleanup_session_handles(_sgid)
            self.running_sessions.clear()
            if getattr(self, "_session_monitor", None) is not None:
                try:
                    self._session_monitor.shutdown()
                except Exception:
                    pass
            if getattr(self, "_store_watcher", None) is not None:
                try:
                    self._store_watcher.deleteLater()
                    self._store_watcher = None
                except Exception:
                    pass
            close_http_pool()
            self._clear_resize_cursor()
            self._stop_all_timers()
            _SMOOTH_CLOCK.shutdown()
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
            self._leave_gaming_mode()
            self._restore_power_profile()
            self._restore_boosted_apps(async_mode=False)
            self._save_window_state(immediate=True)
            self._data_saver.flush()
            shutdown_async_thumb_pool()
            self._unregister_global_hotkey()
            if self._single_server:
                self._single_server.close()
            if self.tray:
                self.tray.hide()

        def closeEvent(self, event):
            self._cleanup_before_exit()
            event.accept()
            QApplication.quit()

        def _cancel_reveal_animation(self, restore_pos: bool = True):
            """Stop any in-flight 60 FPS reveal animation and snap back to target position to prevent drift."""
            _SMOOTH_CLOCK.remove(("win_reveal", id(self)))
            was_anim = bool(getattr(self, "_animating_reveal", False))
            target_pos = getattr(self, "_reveal_target_pos", None)
            self._animating_reveal = False
            self._reveal_target_pos = None
            self.setWindowOpacity(1.0)
            if restore_pos and was_anim and target_pos is not None and not self.isMaximized():
                tx, ty = target_pos
                if self.x() != tx or self.y() != ty:
                    self.move(tx, ty)

        def reveal_animated(self, smooth_popup: bool = False):
            """Reveal launcher window, optionally with a silky 60 FPS fade + slide-up pop-up via _SMOOTH_CLOCK."""
            anim_key = ("win_reveal", id(self))
            self._cancel_reveal_animation(restore_pos=True)

            want_max = bool(self.data["settings"].get("window", {}).get("maximized"))
            if smooth_popup and not self._quitting:
                self.setWindowOpacity(0.08)
            else:
                self.setWindowOpacity(1.0)

            if want_max:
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
            if hasattr(self, "store_pill_rail") and hasattr(self, "store_bar"):
                self.store_pill_rail.setGeometry(self.store_bar.rect())
                self._sync_store_pill_rail(animate=False)
            self._sync_power_state()

            if smooth_popup and not self._quitting:
                is_max = self.isMaximized()
                target_x = self.x()
                target_y = self.y()
                slide_px = 0 if is_max else 20
                duration = 0.22
                elapsed_box = [0.0]
                self._animating_reveal = True
                self._reveal_target_pos = (target_x, target_y)
                if slide_px > 0:
                    self.move(target_x, target_y + slide_px)

                def _step_reveal(dt: float) -> bool:
                    if self._quitting or not self.isVisible():
                        self._animating_reveal = False
                        self._reveal_target_pos = None
                        self.setWindowOpacity(1.0)
                        return False
                    elapsed_box[0] += dt
                    prog = min(1.0, elapsed_box[0] / duration)
                    op, cur_y = compute_window_popup_frame(prog, target_y, slide_px=slide_px, is_maximized=is_max)
                    self.setWindowOpacity(op)
                    if not is_max and self.y() != cur_y:
                        self.move(target_x, cur_y)
                    if prog >= 1.0:
                        self._animating_reveal = False
                        self._reveal_target_pos = None
                        self.setWindowOpacity(1.0)
                        if not is_max and self.y() != target_y:
                            self.move(target_x, target_y)
                        return False
                    return True

                _SMOOTH_CLOCK.add(anim_key, _step_reveal)

        def toggle_maximize(self):
            if self.isMaximized():
                self.showNormal()
            else:
                self.showMaximized()
            self._update_shell_rounding()
            self._save_window_state()

        def minimize_to_tray(self):
            self._cancel_reveal_animation(restore_pos=True)
            self._clear_resize_cursor()
            self._save_window_state()
            if self.tray and QSystemTrayIcon.isSystemTrayAvailable():
                self.hide()
                self._sync_power_state()
                self._purge_memory_caches()
            else:
                self.showMinimized()
                self._sync_power_state()

        def restore_from_tray(self, smooth_popup: bool = True):
            self.reveal_animated(smooth_popup=smooth_popup)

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
            a_open.triggered.connect(lambda _=False: self.restore_from_tray(smooth_popup=True))
            menu.addAction(a_open)

            self._tray_recent_menu = menu.addMenu("Recent games")
            self._tray_recent_menu.aboutToShow.connect(self._populate_tray_recent_games)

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
            self._save_data_async()
            self.status_lbl.setText("Sounds muted" if muted else "Sounds unmuted")

        def _populate_tray_recent_games(self):
            rmenu = getattr(self, "_tray_recent_menu", None)
            if rmenu is None:
                return
            rmenu.clear()
            recent = select_tray_recent_games(self.data.get("games", []), limit=5)
            if not recent:
                empty_a = QAction("No recently played games", self)
                empty_a.setEnabled(False)
                rmenu.addAction(empty_a)
                return
            for g in recent:
                gid = g["id"]
                lbl = f"▶  {g['name']}"
                if gid in self.running_sessions:
                    lbl = f"●  {g['name']} (Playing)"
                act = QAction(lbl, self)
                act.triggered.connect(lambda _=False, g_id=gid: self.launch_game(g_id))
                rmenu.addAction(act)

        def _on_tray_activated(self, reason):
            if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
                self.restore_from_tray()

        def _set_break_reminder(self, hours: int):
            self.data["settings"]["break_reminder_hours"] = int(hours)
            self._save_data_async()
            self.status_lbl.setText(f"Break reminder set to {f'every {hours}h' if hours else 'off'}")

        def _toggle_hide_on_play(self, checked: bool):
            self.data["settings"]["hide_on_play"] = bool(checked)
            self._save_data_async()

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
                self._signal_session_stop(gid)
                gname_r = sess.get("name", "Game")
                names.append(gname_r)
                exe_cands = []
                if sess.get("watch_exe"):
                    exe_cands.append(sess["watch_exe"])
                if sess.get("exe_name"):
                    exe_cands.append(sess["exe_name"])
                el_r = max(0, int(now_r - float(sess.get("start", now_r))))
                targets.append((gid, gname_r, el_r, int(sess.get("pid", 0)), exe_cands, sess.get("job_tracker")))

            def _worker():
                any_killed = False
                for r_gid, r_name, r_el, pid, exes, jt in targets:
                    if jt is not None and jt.terminate_tree():
                        any_killed = True
                    if force_terminate_game_process(pid=pid, exe_names=exes):
                        any_killed = True
                    # Idempotent finish emit ensures PLAYING clears immediately even if watcher had no exe/PID
                    if not self._quitting and r_gid in self.running_sessions:
                        self.game_finished.emit(r_gid, r_name, r_el, True)
                if not self._quitting:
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
            sc_k = QShortcut(QKeySequence("Ctrl+K"), self)
            sc_k.activated.connect(lambda: (self.search_input.setFocus(), self.search_input.selectAll()))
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
            added, skipped, unhid = 0, 0, 0
            force_gpu = self.data["settings"].get("force_high_gpu", True)

            steam_root = get_steam_path()
            steam_libs = parse_steam_libraries(steam_root) if steam_root else []
            dismissed = self.data["settings"].get("dismissed_desktop_keys", [])

            def _accept_dropped_rec(rec_item: dict):
                nonlocal added, skipped, unhid
                if add_game_if_unique(self.data, rec_item):
                    if force_gpu:
                        self._apply_high_gpu_for_game(rec_item)
                    dk = make_desktop_game_key(rec_item)
                    if dk in dismissed:
                        dismissed.remove(dk)
                    added += 1
                else:
                    dup = find_duplicate_game(
                        self.data["games"],
                        rec_item.get("exe_path", ""),
                        rec_item.get("steam_appid"),
                        launch_args=rec_item.get("launch_args", ""),
                        launch_uri=rec_item.get("launch_uri", ""),
                        riot_product=rec_item.get("riot_product", ""),
                        gacha_profile=rec_item.get("gacha_profile", ""),
                    )
                    if dup is not None and dup.get("hidden"):
                        dup["hidden"] = False
                        unhid += 1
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

            if added > 0 or unhid > 0:
                self._save_data_async()
            parts = []
            if added:
                parts.append(f"added {added} game(s)")
            if unhid:
                parts.append(f"unhid {unhid} hidden game(s)")
            if skipped or not parts:
                parts.append(f"skipped {skipped} duplicate(s)")
            msg = "Dropped: " + ", ".join(parts)
            self.refresh_ui(msg)
            if added > 0 or unhid > 0:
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
            self.brand_title_btn = t1
            t1.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            t1.setCursor(Qt.CursorShape.PointingHandCursor)
            t1.setToolTip(f"About {APP_DISPLAY_NAME} & Credits")
            t1.setStyleSheet(
                "QPushButton { color: #ffffff; font-size: 15px; font-weight: 700; border: none; background: transparent; text-align: left; padding: 0; outline: none; }"
                "QPushButton:hover { color: #cbd5e1; }"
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
                ("plus", "Add game", self.add_game, "Add a local game .exe, .lnk, or .url shortcut (auto-detects icons, VALORANT & Gacha launchers)"),
                ("steam", "Steam games", self.import_steam, "Scan all Steam library folders across your drives and import installed games"),
                ("store", "Import stores", self.show_store_import_dialog, "Scan installed Epic, GOG, Riot, Xbox, Ubisoft Connect, EA App, and Battle.net games (zero login)"),
                ("user", "Steam account", self.show_steam_account_switcher, "Quickly switch between saved local Steam accounts without re-typing passwords"),
                ("folder", "Game folders", self.manage_folders_dialog, "Add custom folders to scan automatically for installed game executables"),
                ("desktop", "Scan desktop", self.show_desktop_scan_dialog, "Detect games on your User & Public Desktop (.lnk, .url, .exe) and add them with icons"),
                ("merge", "Merge duplicates", self.show_duplicate_merger_dialog, "Combine duplicate multi-store copies of the same game into one tile with a version switcher"),
                ("storage", "Storage analyzer", self.show_storage_analyzer_dialog, "Measure disk space used by each game and check free space across all drives"),
                ("chart", "Play time", self.show_playtime, "View your 30-day play activity chart, session log, and unlocked achievements"),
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
                "QFrame#SearchBox:focus-within { border-color: #52527a; }"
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

            self._cap_btns = (self.btn_win_min, self.btn_win_max, self.btn_win_close)
            tb_lay.addWidget(self.btn_win_min)
            tb_lay.addWidget(self.btn_win_max)
            tb_lay.addWidget(self.btn_win_close)
            right_lay.addWidget(topbar)

            # ---- Gradient Canvas + Momentum ScrollArea ----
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
            self.content_lay.setContentsMargins(22, 14, 22, 22)
            self.content_lay.setSpacing(12)

            # Library section header + crisp icon Store Filter Pills (aligned flush with grid)
            self.store_bar = QWidget()
            self.store_bar.setStyleSheet("background: transparent;")
            self.store_pill_rail = StorePillRailOverlay(self.store_bar)
            sb_row = QHBoxLayout(self.store_bar)
            sb_row.setContentsMargins(3, 2, 3, 0)
            sb_row.setSpacing(7)
            self.grid_hdr_lbl = QLabel("ALL GAMES (0)")
            self.grid_hdr_lbl.setStyleSheet("color: #f3f4f6; font-size: 13px; font-weight: 800; letter-spacing: 0.6px; background: transparent; border: none;")
            sb_row.addWidget(self.grid_hdr_lbl)
            self.running_hdr_pill = QLabel("")
            self.running_hdr_pill.setFixedHeight(22)
            self.running_hdr_pill.setStyleSheet(
                "background: rgba(22, 101, 52, 215); color: #bbf7d0; border: 1px solid rgba(74, 222, 128, 120); border-radius: 11px; padding: 0 9px; font-size: 10.5px; font-weight: 800;"
            )
            self.running_hdr_pill.hide()
            sb_row.addWidget(self.running_hdr_pill)
            sb_row.addStretch()
            self._store_pill_btns = {}
            self._store_pill_meta = {
                "all": ("grid", "All Games", "#ffffff"),
                "steam": ("store_steam", "Steam", "#60a5fa"),
                "epic": ("store_epic", "Epic Games", "#e2e8f0"),
                "gog": ("store_gog", "GOG", "#c084fc"),
                "riot": ("store_riot", "Riot Games", "#f87171"),
                "xbox": ("store_xbox", "Xbox", "#4ade80"),
                "ubisoft": ("store_ubisoft", "Ubisoft Connect", "#22d3ee"),
                "ea": ("store_ea", "EA App", "#fb7185"),
                "battlenet": ("store_battlenet", "Battle.net", "#60a5fa"),
                "local": ("store_local", "Local / PC", "#cbd5e1"),
            }
            for skey in ("all", "steam", "epic", "gog", "riot", "xbox", "ubisoft", "ea", "battlenet", "local"):
                _ic_name, _tip, _tint = self._store_pill_meta[skey]
                pb = QPushButton(" All" if skey == "all" else "")
                pb.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                pb.setToolTip(_tip)
                if skey == "all":
                    pb.setFixedHeight(30)
                    pb.setIconSize(QSize(15, 15))
                else:
                    pb.setFixedSize(38, 30)
                    pb.setIconSize(QSize(18, 18))
                pb.setCursor(Qt.CursorShape.PointingHandCursor)
                pb.clicked.connect(lambda _, sk=skey: self.set_store_filter(sk))
                sb_row.addWidget(pb)
                self._store_pill_btns[skey] = pb
            self.content_lay.addWidget(self.store_bar)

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
                "QFrame#BatchBar { background: #161524; border-top: 1px solid #2d2c44; }"
            )
            bb_lay = QHBoxLayout(self.batch_bar)
            bb_lay.setContentsMargins(18, 0, 18, 0)
            bb_lay.setSpacing(8)
            self.batch_lbl = QLabel("0 games selected")
            self.batch_lbl.setStyleSheet("color: #f3f4f6; font-size: 13px; font-weight: 700; background: transparent; border: none;")
            bb_lay.addWidget(self.batch_lbl)
            bb_lay.addStretch()

            self._batch_btns = []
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
                self._batch_btns.append(btn)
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
            self.np_dot = np_dot
            self._np_pulse_phase = 0.0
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
            self.ram_lbl = QLabel("")
            self.ram_lbl.setStyleSheet("color: #7c7e99; font-size: 11.5px; border: none; background: transparent;")
            self.ram_lbl.hide()
            self.clock_lbl = QLabel("")
            self.clock_lbl.setStyleSheet("color: #8b8ca6; font-size: 12px; border: none; background: transparent;")
            self.footer_count_lbl = QLabel("0 games")
            self.footer_count_lbl.setStyleSheet("color: #8b8ca6; font-size: 12px; border: none; background: transparent;")
            self.size_grip = QSizeGrip(self)
            self.size_grip.setFixedSize(16, 16)
            self.size_grip.setStyleSheet("background: transparent;")

            st_lay.addWidget(self.status_lbl)
            st_lay.addStretch()
            st_lay.addWidget(self.ram_lbl)
            st_lay.addSpacing(10)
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
                self._save_data_async()
            t = self._cur_theme()
            set_active_motion_preset(self.data["settings"].get("motion_preset", "balanced"))

            ui_font = self.data["settings"].get("ui_font", "Segoe UI")
            if getattr(self, "_applied_ui_font", None) != ui_font:
                self._applied_ui_font = ui_font
                QApplication.instance().setFont(QFont(ui_font, 10))

            self.brand_logo.accent = t["accent"]
            self.brand_logo.update()
            if hasattr(self, "brand_title_btn"):
                self.brand_title_btn.setStyleSheet(
                    "QPushButton { color: #ffffff; font-size: 15px; font-weight: 700; border: none; background: transparent; text-align: left; padding: 0; outline: none; }"
                    f"QPushButton:hover {{ color: {t['btn']}; }}"
                )
            backdrop_mode = self.data["settings"].get("win11_backdrop", "off")
            win11_glass = (backdrop_mode != "off")
            if sys.platform == "win32":
                try:
                    apply_windows_backdrop(int(self.winId()), backdrop_mode)
                except Exception:
                    pass
            self.canvas.bg_color = t["bg"]
            self.canvas.set_ambient_glow_boost(False)
            self.canvas.set_ambient_glow_hex(t["glow"], animate=False)
            self.canvas.set_backdrop_translucent(win11_glass)
            self.canvas.update()
            self._update_shell_rounding()
            if hasattr(self, "sidebar_rail"):
                self.sidebar_rail.accent = t["accent"]
                self.sidebar_rail.update()
            if hasattr(self, "store_pill_rail"):
                self.store_pill_rail.btn_color = t["btn"]
                self.store_pill_rail.update()
            if hasattr(self, "toast_overlay"):
                self.toast_overlay.accent = t["accent"]
            for sw in (self.sw_gpu, self.sw_startup, self.sw_start_tray):
                sw.accent = t["accent"]
                sw.update()
            for k, dot in self.theme_dots.items():
                dot.setActive(k == key)

            self.btn_add_top.setStyleSheet(f"""
                QPushButton {{ background: {t['btn']}; color: #0e0b16; border: none; border-radius: 10px; padding: 0 15px; font-size: 13px; font-weight: 700; outline: none; }}
                QPushButton:hover {{ background: {t['accent']}; color: #ffffff; }}
            """)
            if hasattr(self, "search_frame"):
                self.search_frame.setStyleSheet(
                    "QFrame#SearchBox { background: #141422; border: 1px solid #26253b; border-radius: 10px; }"
                    f"QFrame#SearchBox:focus-within {{ border-color: {t['accent']}; }}"
                )
            if hasattr(self, "density_slider"):
                self.density_slider.setStyleSheet(f"""
                    QSlider::groove:horizontal {{ height: 4px; background: #26253b; border-radius: 2px; }}
                    QSlider::sub-page:horizontal {{ height: 4px; background: {t['accent']}; border-radius: 2px; }}
                    QSlider::handle:horizontal {{ background: {t['btn']}; width: 12px; height: 12px; margin: -4px 0; border-radius: 6px; }}
                    QSlider::handle:horizontal:hover {{ background: #ffffff; }}
                """)
            if hasattr(self, "batch_bar"):
                self.batch_bar.setStyleSheet(
                    f"QFrame#BatchBar {{ background: {t['card']}; border-top: 1px solid {t['accent']}; }}"
                )
                self.batch_lbl.setStyleSheet(
                    f"color: {t['btn']}; font-size: 13px; font-weight: 700; background: transparent; border: none;"
                )
                b_css = (
                    "QPushButton { background: rgba(255,255,255,14); color: #f3f4f6; border: 1px solid rgba(255,255,255,28); border-radius: 8px; padding: 0 12px; font-size: 12px; font-weight: 600; height: 28px; }"
                    f"QPushButton:hover {{ background: {t['soft']}; border-color: {t['accent']}; color: #ffffff; }}"
                )
                for _bb in getattr(self, "_batch_btns", ()):
                    _bb.setStyleSheet(b_css)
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
            self._update_store_pills()
            self._update_view_buttons()
            if rerender:
                self.render_games()
                QTimer.singleShot(0, self._sync_power_state)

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
                asp = self.data["settings"].get("tile_aspect", "portrait")
                if asp not in TILE_ASPECT_MODES:
                    asp = "portrait"
                self.btn_aspect.setStyleSheet(idle_ss)
                self.btn_aspect.setIcon(svg_icon(f"aspect_{asp}", t["btn"] if asp != "landscape" else "#b4b6cc", 16))
                self.btn_aspect.setToolTip(f"Tile shape: {TILE_ASPECT_LABELS[asp]} (click to cycle)")
                self.btn_aspect.setVisible(self.current_view == "grid")

        def _on_sort_changed(self, idx: int):
            self.data["settings"]["sort_index"] = int(idx)
            self._save_data_async()
            if idx == 5:
                self.status_lbl.setText("Custom order active — drag any tile onto another to reorder")
            self.render_games()

        def _on_escape_pressed(self):
            if self._is_inspector_open():
                self.inspector.close_drawer()
                return
            if self.selected_ids:
                self.clear_selection()
            elif self._focused_gid:
                self._focused_gid = ""
                self._focused_idx = -1
                self._sync_tile_selection_ui()
            elif self.search_input.text().strip():
                self.search_input.clear()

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

        def _on_wheel_zoom(self, delta_pct: int):
            if self.current_view != "grid":
                return
            cur = int(round(self._target_tile_scale))
            nxt = max(80, min(125, cur + delta_pct))
            if nxt != cur:
                self.density_slider.setValue(nxt)

        def cycle_tile_aspect(self):
            cur = self.data["settings"].get("tile_aspect", "portrait")
            idx = TILE_ASPECT_MODES.index(cur) if cur in TILE_ASPECT_MODES else 1
            nxt = TILE_ASPECT_MODES[(idx + 1) % len(TILE_ASPECT_MODES)]
            self.set_tile_aspect(nxt)

        def set_tile_aspect(self, mode: str, persist: bool = True):
            if mode not in TILE_ASPECT_MODES:
                mode = "portrait"
            if self.data["settings"].get("tile_aspect") == mode:
                return
            self.sfx.play("click")
            self.data["settings"]["tile_aspect"] = mode
            if persist:
                self._save_data_async()
            self._update_view_buttons()
            self.render_games()
            self.notify(f"Tile layout: {TILE_ASPECT_LABELS[mode]}")

        def _step_tile_zoom(self, dt: float) -> bool:
            if self._quitting or self.current_view != "grid" or self._virtual_grid is None:
                return False
            self._cur_tile_scale = exp_damp(self._cur_tile_scale, self._target_tile_scale, 22.0, dt)
            done = abs(self._target_tile_scale - self._cur_tile_scale) < 0.35
            if done:
                self._cur_tile_scale = self._target_tile_scale
            tw, th = compute_tile_dimensions(
                self._cur_tile_scale, self.data["settings"].get("tile_aspect", "portrait")
            )
            if (tw, th) != self._last_applied_tile_dim:
                self._last_applied_tile_dim = (tw, th)
                self._virtual_grid.set_tile_dimensions(tw, th, rescale_cover=done)
            elif done:
                self._virtual_grid.refresh_tile_covers()
            if done:
                self._virtual_grid.set_motion_paused(False)
            return not done

        def _on_tile_scale_changed(self, val: int):
            v = max(80, min(125, int(val)))
            self.data["settings"]["tile_scale"] = v
            self._target_tile_scale = float(v)
            self._zoom_save_timer.start(350)
            if self.current_view == "grid" and self._virtual_grid is not None:
                self._virtual_grid.set_motion_paused(True)
                _step_zoom = self._step_tile_zoom
                _SMOOTH_CLOCK.add(("tile_zoom", id(self)), _step_zoom)

        def _persist_tile_scale(self):
            self._save_data_async()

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

        def _sync_store_pill_rail(self, animate: bool = True):
            if not hasattr(self, "store_pill_rail") or not hasattr(self, "_store_pill_btns"):
                return
            target = self._store_pill_btns.get(self.store_filter)
            if target is not None:
                self.store_pill_rail.setGeometry(self.store_bar.rect())
                self.store_pill_rail.lower()
                self.store_pill_rail.move_to_widget(target, animate=animate)

        def _update_store_pills(self, animate_rail: bool = False, all_games: list = None):
            if not hasattr(self, "_store_pill_btns"):
                return
            t = self._cur_theme()
            accent_hex = t["accent"]
            games = all_games if all_games is not None else self.data.get("games", [])
            counts = compute_store_filter_counts(games, self.current_filter)
            if not hasattr(self, "_store_pill_style_state"):
                self._store_pill_style_state = {}
                self._store_pill_tip_state = {}
                self._store_rail_filter = None
            vis_changed = False
            for skey, pb in self._store_pill_btns.items():
                cnt = int(counts.get(skey, 0))
                active = (self.store_filter == skey)
                if not pb.isVisible():
                    pb.setVisible(True)
                    vis_changed = True
                ic_name, _tip, tint = self._store_pill_meta[skey]
                tip_txt = f"{_tip} ({cnt})"
                if self._store_pill_tip_state.get(skey) != tip_txt:
                    self._store_pill_tip_state[skey] = tip_txt
                    pb.setToolTip(tip_txt)
                st_sig = (active, accent_hex)
                if self._store_pill_style_state.get(skey) != st_sig:
                    self._store_pill_style_state[skey] = st_sig
                    ic_sz = 15 if skey == "all" else 18
                    pb.setIcon(svg_icon(ic_name, "#0e0b16" if active else tint, ic_sz))
                    pad = "0 12px" if skey == "all" else "0"
                    if active:
                        pb.setStyleSheet(
                            f"QPushButton {{ background: transparent; color: #0e0b16; border: none; border-radius: 15px; padding: {pad}; font-size: 11.5px; font-weight: 800; }}"
                        )
                    else:
                        pb.setStyleSheet(
                            f"QPushButton {{ background: rgba(22, 24, 38, 195); color: #b4b6cc; border: 1px solid #262940; border-radius: 15px; padding: {pad}; font-size: 11.5px; font-weight: 600; }}"
                            f"QPushButton:hover {{ background: #22253a; border-color: {accent_hex}; color: #ffffff; }}"
                        )
            filter_changed = (self._store_rail_filter != self.store_filter)
            self._store_rail_filter = self.store_filter
            if vis_changed:
                QTimer.singleShot(0, lambda anim=animate_rail: self._sync_store_pill_rail(animate=anim))
            elif animate_rail or filter_changed or not getattr(self.store_pill_rail, "_ready", False):
                self._sync_store_pill_rail(animate=animate_rail)

        def reset_library_filters(self):
            self.sfx.play("click")
            self.search_input.blockSignals(True)
            self.search_input.clear()
            self.search_input.blockSignals(False)
            self.store_filter = "all"
            self.current_filter = "all"
            self.clear_selection(rerender=False)
            self._update_nav_styles()
            self._sync_sidebar_rail(animate=True)
            self._update_store_pills(animate_rail=True)
            self.render_games()
            if self._virtual_grid is not None:
                self._virtual_grid.trigger_reveal()

        def set_store_filter(self, sf: str):
            if self.store_filter == sf:
                return
            self.sfx.play("click")
            self.store_filter = sf
            self.clear_selection(rerender=False)
            self._update_store_pills(animate_rail=True)
            self.render_games()
            if self._virtual_grid is not None:
                self._virtual_grid.trigger_reveal()

        def set_filter(self, f: str):
            if self.current_filter != f:
                self.sfx.play("nav")
            self.current_filter = f
            self.clear_selection(rerender=False)
            if hasattr(self, "scroll"):
                self.scroll.stop_glide()
                self.scroll.verticalScrollBar().setValue(0)
            self._update_nav_styles()
            self._sync_sidebar_rail(animate=True)
            self.render_games()
            if self._virtual_grid is not None:
                self._virtual_grid.trigger_reveal()

        def set_view(self, v: str):
            if v not in ("grid", "list"):
                return
            if self.current_view != v:
                self.sfx.play("click")
                self.current_view = v
                self.data["settings"]["view_mode"] = v
                self._save_data_async()
                if hasattr(self, "scroll"):
                    self.scroll.stop_glide()
                    self.scroll.verticalScrollBar().setValue(0)
                self._update_view_buttons()
                self._sync_topbar_responsive()
                self.render_games()
                if self._virtual_grid is not None:
                    self._virtual_grid.trigger_reveal()

        def _on_search_changed(self, text: str):
            if not text.strip():
                if self._search_timer.isActive():
                    self._search_timer.stop()
                self.render_games()
            else:
                self._search_timer.start(50)

        def _on_manual_refresh(self):
            _TILE_ICON_CACHE.clear()
            _COVER_ART_CACHE.clear()
            _COVER_DOM_COLOR_CACHE.clear()
            clear_anim_image_cache()
            try:
                QPixmapCache.clear()
            except Exception:
                pass
            self.refresh_ui("Library refreshed", reload_disk=True)
            self._queue_missing_covers()

        def _sync_inspector_after_mutation(self):
            if self._is_inspector_open() and self.inspector._gid:
                still_exists = self._get_game_by_id(self.inspector._gid) is not None
                if not still_exists:
                    self.inspector._gid = ""
                    self.inspector.close_drawer()
                else:
                    self.inspector.refresh_content()

        def _invalidate_missing_cache(self):
            self._missing_cache_ts = 0.0
            self._missing_cache_map.clear()

        def refresh_ui(self, status_msg: str = "", reload_disk: bool = False):
            self._invalidate_missing_cache()
            if reload_disk:
                self._data_saver.flush()
                self.data = load_data(self.reg_path)
            self._rebuild_game_index()
            valid_ids = set(self._games_by_id.keys())
            self.selected_ids &= valid_ids
            self._sync_inspector_after_mutation()
            if status_msg:
                self.set_status(status_msg)
            self.render_games()

        def _sync_tile_selection_ui(self, scroll_to_gid: str = ""):
            """Update selection & keyboard-focus rings in place with zero widget rebuilds in both Grid & List View."""
            self._update_batch_bar()
            if self.current_view == "grid" and self._virtual_grid is not None:
                if scroll_to_gid and scroll_to_gid not in self._tile_widgets:
                    yr = self._virtual_grid.get_gid_y_range(scroll_to_gid)
                    if yr is not None and hasattr(self, "scroll"):
                        content_w = self.scroll.widget()
                        top_off = self._virtual_grid.mapTo(content_w, QPoint(0, 0)).y() if content_w is not None else 0
                        self.scroll.verticalScrollBar().setValue(max(0, top_off + yr[0] - 24))
                        self._virtual_grid.sync_viewport()
                for t_gid, tile in self._tile_widgets.items():
                    tile.set_selected(t_gid in self.selected_ids)
                    tile.set_focused(t_gid == self._focused_gid)
                if scroll_to_gid and scroll_to_gid in self._tile_widgets and hasattr(self.scroll, "ensureWidgetVisible"):
                    self.scroll.ensureWidgetVisible(self._tile_widgets[scroll_to_gid], 24, 24)
            elif self.current_view == "list" and self._virtual_list is not None:
                if scroll_to_gid and scroll_to_gid not in self._list_row_widgets:
                    yr = self._virtual_list.get_gid_y_range(scroll_to_gid)
                    if yr is not None and hasattr(self, "scroll"):
                        content_w = self.scroll.widget()
                        top_off = self._virtual_list.mapTo(content_w, QPoint(0, 0)).y() if content_w is not None else 0
                        self.scroll.verticalScrollBar().setValue(max(0, top_off + yr[0] - 24))
                        self._virtual_list.sync_viewport()
                for r_gid, row_w in self._list_row_widgets.items():
                    row_w.set_selected(r_gid in self.selected_ids)
                    row_w.set_focused(r_gid == self._focused_gid)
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
            if self._focused_gid:
                self._focused_gid = ""
                self._focused_idx = -1
                self._sync_tile_selection_ui()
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
            self._save_data_async()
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
            self._save_data_async()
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
            self._save_data_async()
            self.refresh_ui(f"Removed {removed} selected game(s)")

        def switch_variant_for_game(self, gid: str, variant_idx: int):
            game = self._get_game_by_id(gid)
            if not game:
                return
            if switch_game_variant(game, variant_idx):
                self.sfx.play("click")
                self._invalidate_missing_cache()
                self._save_data_async()
                self.render_games()
                self.notify(f"{game['name']}: switched to {game.get('variant_label', game.get('source', 'local'))}")

        def unmerge_game(self, gid: str):
            created = unmerge_game_variants(self.data["games"], gid)
            if created:
                self.sfx.play("click")
                self._save_data_async()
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
            if self._quitting:
                return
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

        def start_update_download(self, url: str, asset_name: str, checksums_url: str = ""):
            if self._downloading_update:
                self.notify("Update download already in progress...")
                return
            self._downloading_update = True
            self.set_status(f"Downloading {asset_name}...", auto_clear_ms=0)
            def _on_prog(done_b: int, total_b: int):
                self.update_download_progress.emit(int(done_b), int(total_b))
            def _worker():
                try:
                    saved = download_update_installer(
                        url, asset_name=asset_name, on_progress=_on_prog, checksums_url=checksums_url
                    )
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

        def _flush_hover_leave(self):
            if self._quitting:
                return
            if self._virtual_grid is not None:
                self._virtual_grid.rebalance_anim_budget(hovered_gid="")
            if hasattr(self, "canvas") and self.data["settings"].get("adaptive_glow", True):
                t = self._cur_theme()
                self.canvas.set_ambient_glow_boost(False)
                self.canvas.set_ambient_glow_hex(t["glow"], animate=True)

        def _on_tile_hovered(self, gid: str):
            if not gid:
                if hasattr(self, "_hover_leave_timer"):
                    self._hover_leave_timer.start(35)
                else:
                    self._flush_hover_leave()
                return
            if hasattr(self, "_hover_leave_timer") and self._hover_leave_timer.isActive():
                self._hover_leave_timer.stop()
            if self._virtual_grid is not None:
                self._virtual_grid.rebalance_anim_budget(hovered_gid=gid)
            if not hasattr(self, "canvas") or not self.data["settings"].get("adaptive_glow", True):
                return
            t = self._cur_theme()
            tile = self._tile_widgets.get(gid)
            game = tile.game if tile is not None else self._get_game_by_id(gid)
            if not game:
                return
            dom_hex = (game.get("custom_color") or "").strip()
            if not dom_hex:
                cov_p = game.get("cover_path", "")
                pm = tile.cover_pm if (tile is not None and tile.cover_pm is not None and not tile.cover_pm.isNull()) else None
                dom_hex = get_cover_dominant_hex_cached(cov_p, pm=pm)
            self.canvas.set_ambient_glow_boost(True)
            self.canvas.set_ambient_glow_hex(dom_hex or t["glow"], animate=True)

        def _on_tile_reordered(self, src_gid: str, dst_gid: str):
            if reorder_games_custom(self.data["games"], src_gid, dst_gid):
                self._save_data_async()
                self.status_lbl.setText("Saved custom tile order")
                self.render_games()

        # ---- Background Steam Cover & Web Art Downloads ----

        def _flush_art_updates(self):
            if self._art_dirty_save:
                self._art_dirty_save = False
                self._save_data_async()
            dirty_gids = list(self._art_dirty_gids)
            self._art_dirty_gids.clear()
            if dirty_gids and self.current_view == "grid" and self._virtual_grid is not None:
                need_full = False
                for d_gid in dirty_gids:
                    if not self.update_tile_in_place(d_gid):
                        need_full = True
                        break
                if need_full:
                    self.render_games()
            else:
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
            steam_dir = None
            steam_dir_loaded = False

            for g in self.data.get("games", []):
                gid = g["id"]
                has_cover = bool(g.get("cover_path") and os.path.isfile(g["cover_path"]))
                has_hero = bool(g.get("hero_path") and os.path.isfile(g["hero_path"]))
                appid = g.get("steam_appid")

                # 1) Fast local Steam librarycache (prefers 600x900 portrait box art)
                if not has_cover and appid and gid not in self._fetching_covers:
                    if not steam_dir_loaded:
                        steam_dir = get_steam_path()
                        steam_dir_loaded = True
                    local_art = find_local_steam_cover(appid, steam_dir=steam_dir)
                    if local_art:
                        g["cover_path"] = local_art
                        local_updated = True
                        has_cover = True

                # 2) SteamGridDB v2 auto-art (when user configured an API key)
                if sgdb_key and (sgdb_auto or force_sgdb) and gid not in self._fetching_covers:
                    if force_sgdb or not has_cover or not has_hero:
                        self._fetching_covers.add(gid)
                        self._submit_art_task(self._fetch_sgdb_worker, dict(g), sgdb_key, force_sgdb)
                        continue

                # 3) Zero-API-key automatic online portrait cover fetcher (works for Steam, Epic, GOG, Riot, Xbox & Local)
                if not has_cover and gid not in self._fetching_covers:
                    self._fetching_covers.add(gid)
                    self._submit_art_task(self._download_online_cover, dict(g), False)

            if local_updated:
                self._save_data_async()
                self.render_games()

        def auto_fetch_cover_for_game(self, gid: str):
            game = self._get_game_by_id(gid)
            if not game:
                return
            self.set_status(f"Searching online cover for {game['name']}...")
            self._fetching_covers.add(gid)
            self._submit_art_task(self._download_online_cover, dict(game), True)

        def _fetch_sgdb_worker(self, game_snap: dict, api_key: str, force: bool):
            gid = game_snap["id"]
            try:
                res = sgdb_fetch_and_save_game_art(game_snap, api_key, force=force)
                self.sgdb_art_ready.emit(gid, res, "")
            except Exception as exc:
                self.sgdb_art_ready.emit(gid, {}, str(exc))

        def _on_sgdb_art_ready(self, gid: str, res: dict, err: str):
            self._fetching_covers.discard(gid)
            if self._quitting:
                return
            if err:
                self.notify(f"SteamGridDB: {err}", "#ea580c")
                return
            if not res:
                return
            changed = False
            gname = ""
            old_paths = []
            g = self._get_game_by_id(gid)
            if g is not None:
                gname = g["name"]
                if res.get("sgdb_id"):
                    g["sgdb_id"] = res["sgdb_id"]
                if res.get("cover_path"):
                    self._release_tile_cover_handle(gid)
                for k in ("cover_path", "hero_path", "icon_path"):
                    if res.get(k):
                        old_v = g.get(k, "")
                        if old_v and old_v != res[k]:
                            old_paths.append(old_v)
                        g[k] = res[k]
                        changed = True
            if changed:
                for p_ev in old_paths:
                    evict_cached_cover_path(p_ev)
                    evict_cached_icon_path(p_ev)
                for k in ("cover_path", "icon_path"):
                    if res.get(k):
                        evict_cached_cover_path(res[k])
                        evict_cached_icon_path(res[k])
                self._art_dirty_save = True
                self._art_dirty_gids.add(gid)
                self._art_render_timer.start(80)
                self.notify(f"Updated SteamGridDB artwork for {gname}")

        def _download_online_cover(self, game_snap: dict, force: bool = False):
            gid = game_snap.get("id", "")
            try:
                saved = fetch_online_cover_for_game(game_snap, covers_dir=COVERS_DIR, force=force)
            except Exception:
                saved = ""
            self.cover_ready.emit(gid, saved)

        def _on_cover_ready(self, gid: str, path: str):
            self._fetching_covers.discard(gid)
            if self._quitting or not path:
                return
            evict_cached_cover_path(path)
            g = self._get_game_by_id(gid)
            if g is not None:
                old_p = g.get("cover_path", "")
                if old_p and old_p != path:
                    self._release_tile_cover_handle(gid)
                    evict_cached_cover_path(old_p)
                g["cover_path"] = path
                self._art_dirty_save = True
                self._art_dirty_gids.add(gid)
                self._art_render_timer.start(80)

        def _release_tile_cover_handle(self, gid: str):
            tile = self._tile_widgets.get(gid)
            if tile is not None and hasattr(tile, "_stop_cover_movie"):
                tile._stop_cover_movie()

        def _on_web_art_result(self, gid: str, kind: str, saved_path: str, error_msg: str):
            if self._quitting:
                return
            if error_msg:
                self.notify(error_msg, "#ea580c")
                return
            key = "icon_path" if kind == "icon" else "cover_path"
            g = self._get_game_by_id(gid)
            if g is not None:
                old_p = g.get(key, "")
                if kind != "icon":
                    self._release_tile_cover_handle(gid)
                g[key] = saved_path
                evict_cached_cover_path(old_p)
                evict_cached_cover_path(saved_path)
                evict_cached_icon_path(old_p)
                evict_cached_icon_path(saved_path)
                self._save_data_async()
                if not self.update_tile_in_place(gid):
                    self.refresh_ui(f"Downloaded {kind} for {g['name']}")
                else:
                    self.set_status(f"Downloaded {kind} for {g['name']}")
                QTimer.singleShot(0, self._sync_power_state)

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
            """Update a single game's Grid tile or List row and sidebar counts in place with zero rebuilds.
            Returns True if updated incrementally, or False when visible membership/order changed and a full render is needed.
            """
            if gid not in self._tile_widgets and gid not in self._list_row_widgets and gid not in self._visible_order_ids:
                return False
            all_games = self.data.get("games", [])
            game = self._get_game_by_id(gid)
            if game is None:
                return False
            sort_idx = self.sort_combo.currentIndex()
            filtered = filter_and_sort_games(
                all_games, self.current_filter, self.search_input.text(), sort_idx, store_filter=self.store_filter
            )
            new_order = [g["id"] for g in filtered]
            if new_order != self._visible_order_ids:
                return False
            self._update_sidebar_counts(all_games)
            self._update_store_pills(animate_rail=False, all_games=all_games)
            if self.current_view == "grid":
                tile = self._tile_widgets.get(gid)
                if tile is not None:
                    tile.refresh_state(
                        game=game,
                        is_running=(gid in self.running_sessions),
                        is_missing=is_game_missing(game),
                        is_selected=(gid in self.selected_ids),
                    )
            else:
                row = self._list_row_widgets.get(gid)
                if row is not None:
                    self._rebind_list_row(
                        row,
                        game,
                        self._cur_theme(),
                        allow_reorder=(sort_idx == 5),
                        missing_override=is_game_missing(game),
                    )
            if self._is_inspector_open() and self.inspector._gid == gid:
                self.inspector.refresh_content()
            return True

        def _reset_library_view_widgets(self):
            for _tw in self._tile_widgets.values():
                if hasattr(_tw, "stop_timers"):
                    try:
                        _tw.stop_timers()
                    except Exception:
                        pass
            self._title_widgets.clear()
            self._tile_widgets.clear()
            self._list_row_widgets.clear()
            self._virtual_grid = None
            self._virtual_list = None
            self._clear_layout(self.library_lay)

        def render_games(self):
            if any(getattr(tw, "_editing", False) for tw in self._title_widgets.values()):
                self._deferred_render = True
                return
            self._deferred_render = False
            all_games = self.data.get("games", [])
            self._rebuild_game_index()
            self._update_sidebar_counts(all_games)
            self._update_store_pills(animate_rail=False, all_games=all_games)

            # Cached single-pass missing-file evaluation (0 disk stats during rapid search/filter clicks)
            now_mono = time.monotonic()
            if (now_mono - self._missing_cache_ts) < 5.0 and len(self._missing_cache_map) == len(all_games) and all(g["id"] in self._missing_cache_map for g in all_games):
                missing_map = self._missing_cache_map
            else:
                needs_steam_libs = any(
                    g.get("source") == "steam" and not (g.get("exe_path") or "").strip() and not (g.get("install_dir") or "").strip()
                    for g in all_games
                )
                cached_steam_libs = get_steam_libraries() if needs_steam_libs else []
                missing_map = {g["id"]: is_game_missing(g, steam_libs=cached_steam_libs) for g in all_games}
                self._missing_cache_map = missing_map
                self._missing_cache_ts = now_mono

            saved_scroll_y = self.scroll.verticalScrollBar().value() if hasattr(self, "scroll") else 0
            self.library_container.setUpdatesEnabled(False)
            try:
                self._render_games_body(all_games, missing_map)
            finally:
                self.library_container.setUpdatesEnabled(True)
            if not self._visible_order_ids:
                self._focused_idx = -1
                self._focused_gid = ""
            elif self._focused_gid and self._focused_gid in self._visible_order_ids:
                self._focused_idx = self._visible_order_ids.index(self._focused_gid)
            else:
                self._focused_gid = ""
                self._focused_idx = -1
            if saved_scroll_y > 0 and hasattr(self, "scroll"):
                sb = self.scroll.verticalScrollBar()
                target_sy = min(saved_scroll_y, sb.maximum())
                if sb.value() != target_sy:
                    sb.setValue(target_sy)

        def _render_games_body(self, all_games: list, missing_map: dict):
            t = self._cur_theme()

            if not all_games:
                self._reset_library_view_widgets()
                self._visible_order_ids = []
                if hasattr(self, "store_bar"):
                    self.store_bar.hide()
                self._render_empty_state(t)
                return

            if hasattr(self, "store_bar"):
                self.store_bar.show()
            sort_idx = self.sort_combo.currentIndex()
            is_custom_sort = (sort_idx == 5)
            filtered = filter_and_sort_games(
                all_games, self.current_filter, self.search_input.text(), sort_idx, store_filter=self.store_filter
            )
            self._visible_order_ids = [g["id"] for g in filtered]
            if hasattr(self, "grid_hdr_lbl"):
                hdr_names = {
                    "all": "ALL GAMES",
                    "favorites": "FAVORITES",
                    "recent": "RECENTLY PLAYED",
                    "forgotten": "FORGOTTEN",
                    "hidden": "HIDDEN",
                }
                self.grid_hdr_lbl.setText(f"{hdr_names.get(self.current_filter, 'ALL GAMES')} ({len(filtered)})")
            self._update_batch_bar()

            if not filtered:
                self._reset_library_view_widgets()
                self.library_lay.addStretch()
                lbl = QLabel("No games match this view.")
                lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
                lbl.setStyleSheet("color: #9ea0b8; font-size: 16px; font-weight: 600;")
                self.library_lay.addWidget(lbl)
                if self.search_input.text().strip() or self.store_filter != "all" or self.current_filter != "all":
                    rst_row = QHBoxLayout()
                    rst_row.addStretch()
                    b_rst = RippleButton("Reset Filters")
                    b_rst.setFixedHeight(34)
                    b_rst.setCursor(Qt.CursorShape.PointingHandCursor)
                    b_rst.setStyleSheet(
                        f"QPushButton {{ background: {t['btn']}; color: #0e0b16; border: none; border-radius: 17px; padding: 0 18px; font-size: 12.5px; font-weight: 700; }}"
                        f"QPushButton:hover {{ background: {t['accent']}; color: #ffffff; }}"
                    )
                    b_rst.clicked.connect(self.reset_library_filters)
                    rst_row.addWidget(b_rst)
                    rst_row.addStretch()
                    self.library_lay.addLayout(rst_row)
                self.library_lay.addStretch()
                return

            glass_blur = int(self.data["settings"].get("glass_blur", 0))
            tile_font = self.data["settings"].get("tile_font", "Default")
            self._first_render_done = True

            if self.current_view == "grid":
                self._cur_tile_scale = float(self.data["settings"].get("tile_scale", 80))
                self._target_tile_scale = self._cur_tile_scale
                cur_aspect = self.data["settings"].get("tile_aspect", "portrait")
                tw, th = compute_tile_dimensions(self._cur_tile_scale, cur_aspect)
                self._last_applied_tile_dim = (tw, th)
                vgrid = self._virtual_grid
                if vgrid is None:
                    self._reset_library_view_widgets()
                    vgrid = VirtualizedTileGrid(
                        scroll_area=self.scroll,
                        tile_w=tw,
                        tile_h=th,
                        h_spacing=14,
                        v_spacing=14,
                        overscan_rows=2,
                    )
                    self._virtual_grid = vgrid
                    self.library_lay.addWidget(vgrid)
                    self.library_lay.addStretch()
                else:
                    vgrid._tile_w = max(1, int(tw))
                    vgrid._tile_h = max(1, int(th))

                def _make_tile(g_item: dict) -> FullCoverTile:
                    gid_i = g_item["id"]
                    is_miss_i = missing_map.get(gid_i, False)
                    tile = FullCoverTile(
                        game=g_item,
                        theme=t,
                        is_running=(gid_i in self.running_sessions),
                        is_missing=is_miss_i,
                        is_selected=(gid_i in self.selected_ids),
                        allow_reorder=is_custom_sort,
                        glass_blur=glass_blur,
                        tile_font=tile_font,
                        tile_scale=int(self.data["settings"].get("tile_scale", 80)),
                        tile_aspect=cur_aspect,
                        anim_cover_mode=self.data["settings"].get("animated_covers_mode", "always"),
                        window_active=(self.isVisible() and self.isActiveWindow()),
                    )
                    tile.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
                    tile.customContextMenuRequested.connect(
                        lambda pos, w=tile: self._show_card_menu(w.gid, w.mapToGlobal(pos))
                    )
                    tile.tile_clicked.connect(self._on_tile_clicked)
                    tile.tile_hovered.connect(self._on_tile_hovered)
                    tile.tile_reordered.connect(self._on_tile_reordered)
                    tile.inspect_requested.connect(self.open_game_inspector)
                    tile.set_focused(gid_i == self._focused_gid)
                    tile.title_w.renamed.connect(lambda new_name, w=tile: self.rename_game(w.gid, new_name))
                    tile.title_w.edit_finished.connect(self._on_inline_edit_finished)
                    return tile

                def _rebind_tile(tile_w: FullCoverTile, g_item: dict):
                    gid_i = g_item["id"]
                    tile_w.rebind_game(
                        game=g_item,
                        is_running=(gid_i in self.running_sessions),
                        is_missing=missing_map.get(gid_i, False),
                        is_selected=(gid_i in self.selected_ids),
                        allow_reorder=is_custom_sort,
                        is_focused=(gid_i == self._focused_gid),
                        theme=t,
                        glass_blur=glass_blur,
                        anim_cover_mode=self.data["settings"].get("animated_covers_mode", "always"),
                        window_active=(self.isVisible() and self.isActiveWindow()),
                        tile_font=tile_font,
                    )

                def _on_mat(g_id: str, tile_w: FullCoverTile):
                    self._tile_widgets[g_id] = tile_w
                    self._title_widgets[g_id] = tile_w.title_w

                def _on_rel(g_id: str):
                    self._tile_widgets.pop(g_id, None)
                    self._title_widgets.pop(g_id, None)

                vgrid.set_items(
                    filtered, _make_tile, on_materialize=_on_mat, on_release=_on_rel, tile_rebinder=_rebind_tile, preserve_pool=True
                )
            else:
                vlist = self._virtual_list
                if vlist is None:
                    self._reset_library_view_widgets()
                    vlist = VirtualizedListView(
                        scroll_area=self.scroll,
                        row_h=76,
                        v_spacing=10,
                        overscan_rows=3,
                    )
                    self._virtual_list = vlist
                    self.library_lay.addWidget(vlist)
                    self.library_lay.addStretch()

                def _make_row(g_item: dict) -> QFrame:
                    return self._build_list_row(
                        g_item, t, allow_reorder=is_custom_sort, missing_override=missing_map.get(g_item["id"])
                    )

                def _rebind_row(row_w: GameListRow, g_item: dict):
                    self._rebind_list_row(
                        row_w, g_item, t, allow_reorder=is_custom_sort, missing_override=missing_map.get(g_item["id"])
                    )

                def _on_row_mat(g_id: str, row_w: GameListRow):
                    self._list_row_widgets[g_id] = row_w
                    if hasattr(row_w, "title_w"):
                        self._title_widgets[g_id] = row_w.title_w

                def _on_row_rel(g_id: str):
                    self._list_row_widgets.pop(g_id, None)
                    self._title_widgets.pop(g_id, None)

                vlist.set_items(
                    filtered, _make_row, on_materialize=_on_row_mat, on_release=_on_row_rel, row_rebinder=_rebind_row, preserve_pool=True
                )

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
            row.set_focused(gid == self._focused_gid)
            row.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            row.customContextMenuRequested.connect(
                lambda pos, w=row: self._show_card_menu(w.gid, w.mapToGlobal(pos))
            )
            row.tile_clicked.connect(self._on_tile_clicked)
            row.tile_hovered.connect(self._on_tile_hovered)
            row.tile_reordered.connect(self._on_tile_reordered)
            row.inspect_requested.connect(self.open_game_inspector)

            lay = QHBoxLayout(row)
            lay.setContentsMargins(10, 10, 14, 10)
            lay.setSpacing(12)

            thumb = RoundedThumb(
                g.get("icon_path", ""), g.get("exe_path", ""),
                g["name"], custom_col or t["accent"], missing,
                cover_path=g.get("cover_path", ""),
            )
            row._thumb = thumb
            lay.addWidget(thumb)

            info = QVBoxLayout()
            info.setSpacing(4)
            title_w = InlineTitleWidget(g["name"], max_px=340, muted=missing, font_family=tile_font, accent=t["accent"])
            title_w.renamed.connect(lambda new_name, w=row: self.rename_game(w.gid, new_name))
            title_w.edit_finished.connect(self._on_inline_edit_finished)
            row.title_w = title_w
            info.addWidget(title_w)

            sub = QHBoxLayout()
            sub.setSpacing(6)
            row._src_badge = QLabel()
            row._src_badge.setFixedHeight(19)
            sub.addWidget(row._src_badge)
            row._adm_badge = QLabel("Admin")
            row._adm_badge.setFixedHeight(19)
            row._adm_badge.setStyleSheet("background: rgba(120,53,15,205); color: #fde68a; font-size: 10px; font-weight: 700; padding: 0 7px; border-radius: 7px;")
            sub.addWidget(row._adm_badge)
            row._var_badge = QLabel()
            row._var_badge.setFixedHeight(19)
            row._var_badge.setStyleSheet("background: rgba(15,118,110,210); color: #ccfbf1; font-size: 10px; font-weight: 700; padding: 0 7px; border-radius: 7px;")
            sub.addWidget(row._var_badge)

            meta = QLabel()
            row._meta_lbl = meta
            sub.addWidget(meta)
            sub.addStretch()
            info.addLayout(sub)
            lay.addLayout(info, 1)

            rem_btn = QPushButton("Locate")
            rem_btn.setFixedSize(82, 30)
            rem_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            rem_btn.setStyleSheet("QPushButton { background: #c2410c; color: #fff7ed; border: none; border-radius: 8px; font-size: 12px; font-weight: 700; }")
            rem_btn.clicked.connect(lambda _, w=row: self.prompt_missing_game(w.gid))
            row._rem_btn = rem_btn
            lay.addWidget(rem_btn)

            run_pill = QPushButton("● PLAYING")
            run_pill.setFixedSize(96, 30)
            run_pill.setToolTip("Click to stop tracking this session")
            run_pill.setCursor(Qt.CursorShape.PointingHandCursor)
            run_pill.setStyleSheet(
                "QPushButton { background: #166534; color: #bbf7d0; border: none; border-radius: 8px; font-size: 11.5px; font-weight: 800; }"
                "QPushButton:hover { background: #b91c1c; color: #ffffff; }"
            )
            run_pill.clicked.connect(lambda _, w=row: self.stop_tracking_game(w.gid))
            row._run_pill = run_pill
            lay.addWidget(run_pill)

            fav_ic = QLabel()
            fav_ic.setFixedSize(18, 18)
            fav_ic.setPixmap(svg_pixmap("star_fill", "#facc15", 14, 14))
            fav_ic.setToolTip("Favorite")
            fav_ic.setStyleSheet("background: transparent; border: none;")
            row._fav_ic = fav_ic
            lay.addWidget(fav_ic)

            self._apply_list_row_state(row, g, t, missing, is_running, is_selected, allow_reorder, rebind_thumb=False)
            return row

        def _rebind_list_row(self, row: GameListRow, g: dict, t: dict, allow_reorder: bool = False, missing_override=None):
            missing = is_game_missing(g) if missing_override is None else bool(missing_override)
            is_running = g["id"] in self.running_sessions
            is_selected = g["id"] in self.selected_ids
            self._apply_list_row_state(row, g, t, missing, is_running, is_selected, allow_reorder, rebind_thumb=True)

        _LIST_BADGE_STYLES = {
            "missing": ("MISSING", "background: #ea580c; color: #fff7ed; font-size: 10px; font-weight: 800; padding: 0 7px; border-radius: 7px;"),
            "steam": ("Steam", "background: rgba(59,130,246,45); color: #93c5fd; font-size: 10px; font-weight: 700; padding: 0 7px; border-radius: 7px;"),
            "epic": ("Epic", "background: rgba(51,65,85,180); color: #f1f5f9; font-size: 10px; font-weight: 700; padding: 0 7px; border-radius: 7px;"),
            "gog": ("GOG", "background: rgba(126,34,206,155); color: #f3e8ff; font-size: 10px; font-weight: 700; padding: 0 7px; border-radius: 7px;"),
            "riot": ("Riot", "background: rgba(185,28,28,165); color: #fee2e2; font-size: 10px; font-weight: 700; padding: 0 7px; border-radius: 7px;"),
            "xbox": ("Xbox", "background: rgba(21,128,61,165); color: #dcfce7; font-size: 10px; font-weight: 700; padding: 0 7px; border-radius: 7px;"),
            "ubisoft": ("Ubisoft", "background: rgba(14,116,144,175); color: #cffafe; font-size: 10px; font-weight: 700; padding: 0 7px; border-radius: 7px;"),
            "ea": ("EA", "background: rgba(220,38,38,175); color: #fee2e2; font-size: 10px; font-weight: 700; padding: 0 7px; border-radius: 7px;"),
            "battlenet": ("Battle.net", "background: rgba(29,78,216,175); color: #dbeafe; font-size: 10px; font-weight: 700; padding: 0 7px; border-radius: 7px;"),
        }

        def _apply_list_row_state(
            self,
            row: GameListRow,
            g: dict,
            t: dict,
            missing: bool,
            is_running: bool,
            is_selected: bool,
            allow_reorder: bool,
            rebind_thumb: bool = True,
        ):
            gid = g["id"]
            custom_col = (g.get("custom_color") or "").strip()
            bg_hex = custom_col if custom_col else ("#19191e" if missing else t["card"])
            row.gid = gid
            allow_b = bool(allow_reorder)
            if row.allow_reorder != allow_b:
                row.allow_reorder = allow_b
                row.setAcceptDrops(allow_b)
                row.setCursor(Qt.CursorShape.OpenHandCursor if allow_b else Qt.CursorShape.PointingHandCursor)
            row._bg_hex = bg_hex
            row._missing = bool(missing)
            row._theme_btn = t["btn"]
            row._theme_accent = t["accent"]
            row._selected = bool(is_selected)
            row._focused = (gid == self._focused_gid)
            row._refresh_row_border()

            if rebind_thumb and hasattr(row, "_thumb"):
                row._thumb.rebind(
                    g.get("icon_path", ""), g.get("exe_path", ""),
                    g["name"], custom_col or t["accent"], missing,
                    cover_path=g.get("cover_path", ""),
                )

            if hasattr(row, "title_w"):
                tw = row.title_w
                tw.set_appearance(
                    font_family=self.data["settings"].get("tile_font", "Default"),
                    muted=bool(missing),
                    accent=t["accent"],
                )
                if tw.full_title != g["name"]:
                    tw.full_title = g["name"]
                    tw.lbl.setToolTip(g["name"])
                    tw._apply_elided()

            _src_b = (g.get("source") or "").lower()
            badge_key = "missing" if missing else (_src_b if _src_b in self._LIST_BADGE_STYLES else "")
            if getattr(row, "_badge_key_cache", None) != badge_key:
                row._badge_key_cache = badge_key
                if badge_key:
                    _blbl, _bcss = self._LIST_BADGE_STYLES[badge_key]
                    row._src_badge.setText(_blbl)
                    row._src_badge.setStyleSheet(_bcss)
                    row._src_badge.show()
                else:
                    row._src_badge.hide()
            if missing:
                row._adm_badge.hide()
                row._var_badge.hide()
            else:
                show_adm = bool(g.get("run_as_admin") and _src_b not in ("steam", "epic", "xbox", "ubisoft", "ea", "battlenet"))
                row._adm_badge.setVisible(show_adm)
                v_cnt = len(g.get("variants") or [])
                if v_cnt > 0:
                    v_txt = f"{v_cnt + 1} versions"
                    if row._var_badge.text() != v_txt:
                        row._var_badge.setText(v_txt)
                    row._var_badge.show()
                else:
                    row._var_badge.hide()

            sz_b = int(g.get("install_size_bytes") or 0)
            sz_s = f"  •  {fmt_bytes(sz_b)}" if sz_b > 0 else ""
            meta_txt = f"{fmt_playtime(g.get('playtime_sec', 0))}  •  {fmt_last_played(g.get('last_played'))}{sz_s}"
            if getattr(row, "_meta_txt_cache", None) != meta_txt:
                row._meta_txt_cache = meta_txt
                row._meta_lbl.setText(meta_txt)
            if getattr(row, "_meta_miss_cache", None) != bool(missing):
                row._meta_miss_cache = bool(missing)
                row._meta_lbl.setStyleSheet(
                    f"color: {'#fb923c' if missing else '#8b8ca6'}; font-size: 11.5px; background: transparent; border: none;"
                )
            row._rem_btn.setVisible(bool(missing))
            row._run_pill.setVisible(bool(not missing and is_running))
            row._fav_ic.setVisible(bool(g.get("favorite")))

        # ---- Right-Click Menu ----

        def _show_card_menu(self, gid: str, global_pos: QPoint):
            game = self._get_game_by_id(gid)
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
                QMenu { background: #171626; color: #e5e7eb; border: 1px solid #2e2c48; border-radius: 8px; padding: 4px; }
                QMenu::item { padding: 4px 14px; border-radius: 5px; font-size: 12px; }
                QMenu::item:selected { background: #292642; color: #ffffff; }
                QMenu::item:disabled { color: #5b5d76; }
                QMenu::separator { height: 1px; background: #26253b; margin: 3px 6px; }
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

            a_pt = QAction("Edit playtime...", self)
            a_pt.triggered.connect(lambda: self.edit_game_playtime_dialog(gid))
            menu.addAction(a_pt)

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

            art_menu = menu.addMenu("Artwork")
            art_menu.setStyleSheet(menu.styleSheet())

            a_icon = QAction("Change icon...", self)
            a_icon.triggered.connect(lambda: self.change_local_artwork(gid, "icon"))
            art_menu.addAction(a_icon)

            a_auto_ic = QAction("Auto-detect icon", self)
            a_auto_ic.triggered.connect(lambda: self.auto_detect_icon_for_game(gid))
            art_menu.addAction(a_auto_ic)

            art_menu.addSeparator()

            a_pick_cov = QAction("Pick cover visually...", self)
            a_pick_cov.triggered.connect(lambda: self.show_cover_picker_dialog(gid))
            art_menu.addAction(a_pick_cov)

            a_cov = QAction("Change cover...", self)
            a_cov.triggered.connect(lambda: self.change_local_artwork(gid, "cover"))
            art_menu.addAction(a_cov)

            a_auto_cov = QAction("Auto-fetch cover online", self)
            a_auto_cov.triggered.connect(lambda: self.auto_fetch_cover_for_game(gid))
            art_menu.addAction(a_auto_cov)

            art_menu.addSeparator()

            a_web = QAction("Download cover / icon from web...", self)
            a_web.triggered.connect(lambda: self.download_artwork_dialog(gid))
            art_menu.addAction(a_web)

            if game.get("cover_path"):
                a_rst_cov = QAction("Reset cover", self)
                a_rst_cov.triggered.connect(lambda: self.reset_cover_for_game(gid))
                art_menu.addAction(a_rst_cov)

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

        # ---- Launch, Swoosh Sound, Hide-to-Tray, Now Playing & Break Reminders ----

        def toggle_run_as_admin(self, gid: str, enable: bool):
            g = self._get_game_by_id(gid)
            if g is not None and g.get("source") != "steam":
                g["run_as_admin"] = bool(enable)
                self._save_data_async()
                self.refresh_ui(f"Run as administrator {'enabled' if enable else 'disabled'} for {g['name']}")

        def launch_game(self, gid: str):
            game = self._get_game_by_id(gid)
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

            if self.data["settings"].get("force_high_gpu", True):
                self._apply_high_gpu_for_game(game)

            is_first_session = not self.running_sessions
            if is_first_session:
                self._enter_gaming_mode()
                self._activate_gaming_power_profile_async()
                self._activate_app_booster()
                if self.data["settings"].get("pre_launch_ram_cleaner", False):
                    self._run_standby_ram_cleaner_async(manual=False)
            self._run_pre_launch_actions(game)

            record_play_session(self.data, gid, elapsed_sec=0, count_session=True)
            self._save_data_async(dirty_telemetry=True)
            log_event("INFO", f"Launching {game['name']} ({plan['action']})")

            gname = game["name"]
            watch_exe = plan.get("watch_exe", "")
            base_exe_name = os.path.basename(plan["exe_path"]) if plan.get("exe_path") else ""
            self.running_sessions[gid] = {
                "name": gname,
                "start": time.time(),
                "start_mono": time.monotonic(),
                "recorded_sec": 0,
                "alerts_sent": 0,
                "pid": 0,
                "exe_name": base_exe_name,
                "watch_exe": watch_exe,
                "rescued": False,
                "process_seen": False,
                "stop_event": create_win32_stop_event(),
                "job_tracker": None,
            }
            if self._play_timer.isActive():
                self._play_timer.stop()
            self._play_timer.setTimerType(Qt.TimerType.PreciseTimer)
            self._play_timer.start(1000)
            self._start_play_heartbeat()
            self._update_now_playing_bar()
            self._sync_discord_rpc_async()
            if not self.update_tile_in_place(gid):
                self.render_games()
            t_launch = self._tile_widgets.get(gid)
            if t_launch is not None and hasattr(t_launch, "trigger_launch_pulse"):
                t_launch.trigger_launch_pulse()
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
                    self._cleanup_session_handles(gid)
                    self.running_sessions.pop(gid, None)
                    if not self.running_sessions:
                        self._play_timer.stop()
                        self._stop_play_heartbeat()
                        self._leave_gaming_mode()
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
                        self._save_data_async()
                if hide_on_play and exe_name and self.tray:
                    self.minimize_to_tray()
                watch_cands = list(plan.get("watch_candidates") or ())
                if exe_name and exe_name not in watch_cands:
                    watch_cands.insert(0, exe_name)
                self.running_sessions[gid]["watch_candidates"] = watch_cands
                threading.Thread(
                    target=self._watch_steam_game,
                    args=(gid, gname, exe_name, plan["cpu_priority"], plan["cpu_affinity"], watch_cands),
                    daemon=True,
                ).start()
                return

            if plan["action"] == "uri":
                try:
                    with clean_win32_dll_search_dir():
                        if not open_path_in_os(plan["uri"]):
                            raise RuntimeError("Windows could not open the game URI")
                except Exception as exc:
                    self._cleanup_session_handles(gid)
                    self.running_sessions.pop(gid, None)
                    if not self.running_sessions:
                        self._play_timer.stop()
                        self._stop_play_heartbeat()
                        self._leave_gaming_mode()
                        self._restore_power_profile_async()
                        self._restore_boosted_apps(async_mode=True)
                    self._sync_discord_rpc_async()
                    self._update_now_playing_bar()
                    self.render_games()
                    self.status_lbl.setText(f"Could not launch game URI: {exc}")
                    return
                uri_watch = watch_exe or base_exe_name
                uri_cands = list(plan.get("watch_candidates") or ())
                if uri_watch and uri_watch not in uri_cands:
                    uri_cands.insert(0, uri_watch)
                self.running_sessions[gid]["watch_candidates"] = uri_cands
                if hide_on_play and uri_watch and self.tray:
                    self.minimize_to_tray()
                threading.Thread(
                    target=self._watch_steam_game,
                    args=(gid, gname, uri_watch, plan["cpu_priority"], plan["cpu_affinity"], uri_cands),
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
                    plan.get("working_dir", ""), plan.get("env_vars"),
                ),
                daemon=True,
            ).start()

        def _stop_tracking_active_game(self):
            if not self.running_sessions:
                self._update_now_playing_bar()
                return
            first_gid = next(iter(self.running_sessions.keys()))
            self.stop_tracking_game(first_gid)

        def _get_session_elapsed_sec(self, sess: dict) -> int:
            if not isinstance(sess, dict):
                return 0
            sm = sess.get("start_mono")
            if sm is not None:
                return max(0, int(time.monotonic() - float(sm)))
            return max(0, int(time.time() - float(sess.get("start", time.time()))))

        def _checkpoint_active_sessions(self, force: bool = False):
            """Persist elapsed playtime periodically (every 60s) so live playtime stays accurate while gaming."""
            dirty = False
            updated_gids = []
            for gid, sess in list(self.running_sessions.items()):
                if not sess.get("process_seen"):
                    continue
                el = self._get_session_elapsed_sec(sess)
                already = int(sess.get("recorded_sec", 0))
                delta = el - already
                if delta >= 60 or (force and delta > 0):
                    record_play_session(self.data, gid, elapsed_sec=delta, count_session=False, log_session=False)
                    sess["recorded_sec"] = already + delta
                    dirty = True
                    updated_gids.append(gid)
            if dirty:
                self._save_data_async(dirty_telemetry=True)
                if not force and self.isVisible() and not self.isMinimized():
                    for u_gid in updated_gids:
                        self.update_tile_in_place(u_gid)
                    self._sync_inspector_after_mutation()

        def stop_tracking_game(self, gid: str):
            """Manually end session tracking (clears PLAYING status without closing any open launcher)."""
            sess = self.running_sessions.get(gid)
            if not sess:
                return
            gname = sess.get("name", "Game")
            elapsed = self._get_session_elapsed_sec(sess)
            sess["rescued"] = True
            sess["manual_stop"] = True
            self._signal_session_stop(gid)
            self._on_game_finished(gid, gname, elapsed, rescued=False)
            self.notify(f"Stopped tracking {gname}", "#9ea0b8")

        def _on_game_finished(self, gid: str, gname: str, elapsed_sec: int, rescued: bool = False):
            if gid not in self.running_sessions:
                return
            self._cleanup_session_handles(gid)
            sess = self.running_sessions.pop(gid, None)
            was_rescued = bool(rescued or (sess and sess.get("rescued") and not sess.get("manual_stop")))
            already_rec = int(sess.get("recorded_sec", 0)) if sess else 0
            total_el = max(int(elapsed_sec or 0), already_rec)
            rem_sec = max(0, total_el - already_rec)
            if total_el > 0:
                record_play_session(
                    self.data,
                    gid,
                    elapsed_sec=rem_sec,
                    count_session=False,
                    log_session=True,
                    log_elapsed_sec=total_el,
                )
                self._save_data_async(dirty_telemetry=True)
            log_event("INFO", f"Session ended: {gname} ({total_el}s, rescued={was_rescued})")
            self._run_post_exit_actions(gid, is_last_game=(not self.running_sessions))
            fin_g = self._get_game_by_id(gid)
            if fin_g and fin_g.get("auto_backup_saves") and (fin_g.get("save_dir") or "").strip():
                self.backup_save_for_game(gid, auto=True)
            if not self.running_sessions:
                self._play_timer.stop()
                self._stop_play_heartbeat()
                self._leave_gaming_mode()
                self._restore_power_profile_async()
                self._restore_boosted_apps(async_mode=True)
                if sess and sess.get("process_seen") and not sess.get("manual_stop"):
                    guard_exes = [
                        x for x in (
                            [sess.get("watch_exe", ""), sess.get("exe_name", "")]
                            + list(sess.get("watch_candidates") or ())
                        ) if x
                    ]
                    self._auto_close_storefronts_async(guard_exes=guard_exes)
            self._sync_discord_rpc_async()
            self._update_now_playing_bar()
            if not self.running_sessions and self.data["settings"].get("hide_on_play", True) and not self._quitting:
                self.restore_from_tray(smooth_popup=True)
            msg = f"Rescued {gname}" if was_rescued else f"Finished playing {gname}"
            self._sync_inspector_after_mutation()
            self.set_status(msg)
            if not self.update_tile_in_place(gid):
                self.render_games()

        def _enter_gaming_mode(self):
            """Optimize launcher process footprint (EcoQoS + Below Normal + keep display awake + RAM trim) while gaming."""
            if not self.data["settings"].get("gaming_eco_mode", True):
                return
            will_hide = bool(self.data["settings"].get("hide_on_play", True) and self.tray)
            self._eco_throttled = will_hide
            if will_hide:
                set_launcher_gaming_eco_mode(True)
            else:
                trim_windows_working_set()
            set_display_keep_awake(True)

        def _leave_gaming_mode(self):
            """Restore normal launcher responsiveness and normal display sleep policy after gaming."""
            self._eco_throttled = False
            set_launcher_gaming_eco_mode(False)
            set_display_keep_awake(False)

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

        def _auto_close_storefronts_async(self, guard_exes: list = None):
            """Gracefully close storefront clients (with a brief Steam Cloud sync grace period) after last game exits."""
            s = self.data["settings"]
            if not s.get("auto_close_storefronts", False) or sys.platform != "win32":
                return
            clients = parse_storefront_list(s.get("storefront_clients", DEFAULT_STOREFRONT_CLIENTS))
            if not clients:
                return
            watch_guards = list(guard_exes or ())

            def _worker():
                # Brief grace window so Steam Cloud / launcher sync starts before graceful shutdown
                time.sleep(2.5)
                if self.running_sessions or self._quitting:
                    return
                if any(is_process_running_by_name(ex) for ex in watch_guards):
                    return
                closed = close_storefront_clients(clients)
                if closed:
                    self.booster_done.emit(f"Closed storefront client(s): {', '.join(closed)}")

            threading.Thread(target=_worker, daemon=True).start()

        def _on_ram_clean_done(self, res: dict):
            if self._quitting or not res:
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
            game_rec = self._get_game_by_id(gid)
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

        def _run_pre_launch_actions(self, game: dict):
            g_cmd = (self.data["settings"].get("global_pre_launch_cmd") or "").strip()
            p_cmd = (game.get("pre_launch_cmd") or "").strip()
            for cmd in (g_cmd, p_cmd):
                if cmd:
                    threading.Thread(target=run_action_command, args=(cmd, False, 12), daemon=True).start()

        def _run_post_exit_actions(self, gid: str, is_last_game: bool):
            game = self._get_game_by_id(gid)
            p_cmd = (game.get("post_exit_cmd") or "").strip() if game else ""
            g_cmd = (self.data["settings"].get("global_post_exit_cmd") or "").strip() if is_last_game else ""
            for cmd in (p_cmd, g_cmd):
                if cmd:
                    threading.Thread(target=run_action_command, args=(cmd, False, 12), daemon=True).start()

        def _update_now_playing_bar(self):
            cnt = len(self.running_sessions)
            if hasattr(self, "running_hdr_pill"):
                if cnt > 0:
                    pill_txt = f"● {cnt} RUNNING"
                    if self.running_hdr_pill.text() != pill_txt:
                        self.running_hdr_pill.setText(pill_txt)
                    if self.running_hdr_pill.isHidden():
                        self.running_hdr_pill.show()
                elif not self.running_hdr_pill.isHidden():
                    self.running_hdr_pill.hide()
            if not self.running_sessions:
                if not self.now_playing_bar.isHidden():
                    self.now_playing_bar.hide()
                return
            first = next(iter(self.running_sessions.values()))
            extra = f" (+{cnt - 1} more)" if cnt > 1 else ""
            np_txt = f"Now Playing:  {first['name']}{extra}"
            if self.np_name_lbl.text() != np_txt:
                self.np_name_lbl.setText(np_txt)
            el_txt = fmt_elapsed(self._get_session_elapsed_sec(first))
            if self.np_timer_lbl.text() != el_txt:
                self.np_timer_lbl.setText(el_txt)
                self.np_timer_lbl.update()
                self.now_playing_bar.update()
            if self.now_playing_bar.isHidden():
                self.now_playing_bar.show()
            if hasattr(self, "np_dot") and self.isVisible():
                self._np_pulse_phase = (self._np_pulse_phase + 1.0) % 2.0
                dot_idx = 0 if self._np_pulse_phase < 1.0 else 1
                if getattr(self, "_np_dot_state", -1) != dot_idx:
                    self._np_dot_state = dot_idx
                    self.np_dot.setStyleSheet(
                        "color: #4ade80; font-size: 14px; background: transparent; border: none;"
                        if dot_idx == 0
                        else "color: #22c55e; font-size: 14px; background: transparent; border: none;"
                    )

        def _tick_second(self):
            if not self.running_sessions:
                self._play_timer.stop()
                self._stop_play_heartbeat()
                return
            now_m = time.monotonic()
            if (now_m - getattr(self, "_play_last_tick_mono", 0.0)) < 0.25:
                return
            self._play_last_tick_mono = now_m
            try:
                self._checkpoint_active_sessions(force=False)
                if self.isVisible() and not self.isMinimized():
                    self._update_now_playing_bar()
                interval_hrs = int(self.data["settings"].get("break_reminder_hours", 2))
                for sess in list(self.running_sessions.values()):
                    elapsed = self._get_session_elapsed_sec(sess)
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
            except Exception as exc:
                log_event("WARN", f"Play timer tick error: {exc}")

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
                dup = find_duplicate_game(
                    self.data["games"],
                    rec.get("exe_path", ""),
                    rec.get("steam_appid"),
                    launch_args=rec.get("launch_args", ""),
                    launch_uri=rec.get("launch_uri", ""),
                    riot_product=rec.get("riot_product", ""),
                    gacha_profile=rec.get("gacha_profile", ""),
                )
                if dup is not None and dup.get("hidden"):
                    dup["hidden"] = False
                    self._save_data_async()
                    msg = f"Restored {dup['name']} from Hidden"
                    self.refresh_ui(msg)
                    self.notify(msg, "#22c55e")
                    return
                self.status_lbl.setText("Skipped duplicate: game is already in your library")
                return
            dkey = make_desktop_game_key(rec)
            dismissed = self.data["settings"].get("dismissed_desktop_keys", [])
            if dkey in dismissed:
                dismissed.remove(dkey)
            if self.data["settings"].get("force_high_gpu", True):
                self._apply_high_gpu_for_game(rec)
            self._save_data_async()
            if is_val_redirected:
                msg = "Added VALORANT (configured to launch via Riot Client)"
            elif rec.get("riot_product") == "valorant":
                msg = "Added VALORANT (install Riot Client so it can launch)"
            elif rec.get("gacha_profile"):
                l_base = os.path.basename((rec.get("exe_path") or "").replace("\\", "/"))
                w_base = rec.get("watch_exe", "")
                if l_base and w_base and l_base.lower() != w_base.lower():
                    msg = f"Added {rec['name']} (via {l_base}, tracking {w_base})"
                else:
                    msg = f"Added {rec['name']}"
            else:
                msg = f"Added {rec['name']}"
            self.refresh_ui(msg)
            self.notify(msg)
            self._queue_missing_covers()

        def auto_detect_icon_for_game(self, gid: str):
            game = self._get_game_by_id(gid)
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
                self._save_data_async()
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
                except Exception as exc:
                    log_event("WARN", f"Desktop scan error: {exc}")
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
                rec = {k: v for k, v in raw_rec.items() if not k.startswith("_") or k == "_search_key"}
                if make_desktop_game_key(rec) in dismissed:
                    continue
                if add_game_if_unique(self.data, rec):
                    if force_gpu:
                        self._apply_high_gpu_for_game(rec)
                    added_names.append(rec["name"])
            if added_names:
                self._save_data_async()
                preview = ", ".join(added_names[:3]) + ("..." if len(added_names) > 3 else "")
                msg = f"Desktop auto-detect added {len(added_names)} game(s): {preview}"
                self.refresh_ui(msg)
                self.notify(msg, "#22c55e")
                self._queue_missing_covers()

        def show_desktop_scan_dialog(self):
            self.sfx.play("click")
            self._start_desktop_scan(auto_mode=False)

        def _setup_store_watcher(self):
            """Attach a zero-polling QFileSystemWatcher to Steam steamapps and Epic Manifests folders."""
            if not self._integrations:
                return
            if not self.data["settings"].get("auto_sync_stores", True):
                if getattr(self, "_store_watcher", None) is not None:
                    try:
                        self._store_watcher.deleteLater()
                    except Exception:
                        pass
                    self._store_watcher = None
                return
            watch_dirs = get_store_watch_dirs()
            if not watch_dirs:
                return
            if getattr(self, "_store_watcher", None) is None:
                w = QFileSystemWatcher(self)
                w.directoryChanged.connect(self._on_store_dir_changed)
                self._store_watcher = w
            cur = set(self._store_watcher.directories())
            to_add = [d for d in watch_dirs if d not in cur]
            if to_add:
                self._store_watcher.addPaths(to_add)

        def _on_store_dir_changed(self, _path: str = ""):
            if self._quitting or not self.data["settings"].get("auto_sync_stores", True):
                return
            if hasattr(self, "_store_watch_debounce"):
                self._store_watch_debounce.start(1500)

        def _start_store_sync(self, force: bool = False, manual: bool = False):
            """Background fast mtime-fingerprint check + install/uninstall sync for Steam and Epic."""
            if getattr(self, "_syncing_stores", False) or self._quitting:
                return
            self._syncing_stores = True
            prev_fp = "" if force else str(self.data["settings"].get("store_sync_fingerprint") or "")
            existing_snap = list(self.data.get("games", []))
            dismissed_snap = set(self.data["settings"].get("dismissed_desktop_keys", []))

            def _worker():
                try:
                    cur_fp = compute_store_manifest_fingerprint()
                    if not force and prev_fp and cur_fp == prev_fp:
                        self.store_sync_done.emit({"skipped": True, "fingerprint": cur_fp}, manual)
                        return
                    res = sync_installed_store_games(existing_snap, dismissed_keys=dismissed_snap)
                    self.store_sync_done.emit(res, manual)
                except Exception as exc:
                    log_event("ERROR", f"Store manifest sync failed: {exc}")
                    self.store_sync_done.emit({"error": str(exc)}, manual)

            threading.Thread(target=_worker, name="GamesBai_StoreSync", daemon=True).start()

        def _on_store_sync_done(self, result: dict, manual: bool):
            self._syncing_stores = False
            if self._quitting or not isinstance(result, dict):
                return
            if result.get("error"):
                if manual:
                    self.notify(f"Store sync failed: {result['error']}", "#ea580c")
                return
            fp = result.get("fingerprint", "")
            if fp and fp != self.data["settings"].get("store_sync_fingerprint", ""):
                self.data["settings"]["store_sync_fingerprint"] = fp
                self._save_data_async()
            if result.get("skipped"):
                if manual:
                    self.notify("Store libraries are already up to date")
                return

            force_gpu = bool(self.data["settings"].get("force_high_gpu", True))
            added_names = []
            for raw_rec in (result.get("new_records") or ()):
                rec = {k: v for k, v in raw_rec.items() if not k.startswith("_") or k == "_search_key"}
                if add_game_if_unique(self.data, rec):
                    if force_gpu:
                        self._apply_high_gpu_for_game(rec)
                    added_names.append(rec["name"])

            uninstalled_ids = list(result.get("uninstalled_ids") or ())
            if added_names:
                self._missing_cache_ts = 0.0
                self._save_data_async()
                preview = ", ".join(added_names[:3]) + ("..." if len(added_names) > 3 else "")
                msg = f"Store sync added {len(added_names)} new game(s): {preview}"
                log_event("INFO", msg)
                self.refresh_ui(msg)
                self.notify(msg, "#22c55e")
                self._queue_missing_covers()
            elif uninstalled_ids:
                self._missing_cache_ts = 0.0
                self.render_games()
                msg = f"Store sync flagged {len(uninstalled_ids)} uninstalled game(s) as missing"
                log_event("INFO", msg)
                if manual:
                    self.notify(msg, "#fb923c")
            elif manual:
                self.notify("Store sync complete — no new or uninstalled games")

        def import_steam(self):
            """Scan Steam libraries & localconfig.vdf playtimes asynchronously off the UI thread."""
            if self._importing_steam:
                self.set_status("Already scanning Steam libraries...")
                return
            self._importing_steam = True
            self.set_status("Scanning Steam libraries & playtime...", auto_clear_ms=0)

            def _worker():
                try:
                    steam_root = get_steam_path()
                    libs = parse_steam_libraries(steam_root) if steam_root else []
                    if not libs:
                        self.steam_import_done.emit([], {}, "Steam installation not found")
                        return
                    playtimes = read_steam_local_playtimes(steam_root)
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
                            known_exe, _ = resolve_known_steam_exe(appid, str(install_path) if install_path else "")
                            exe_path = known_exe or (find_main_exe(install_path) if (install_path and install_path.exists()) else "")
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
                    apply_steam_playtime_map(records, playtimes)
                    self.steam_import_done.emit(records, playtimes, "")
                except Exception as exc:
                    self.steam_import_done.emit([], {}, f"Steam import failed: {exc}")

            threading.Thread(target=_worker, name="GamesBai_SteamScan", daemon=True).start()

        def _on_steam_import_done(self, records: list, playtimes: dict, err_msg: str):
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
            synced_pt = apply_steam_playtime_map(self.data.get("games", []), playtimes)
            if added > 0 or synced_pt > 0:
                self._save_data_async()
            msg = f"Imported {added} Steam game(s)"
            if synced_pt:
                msg += f" • synced playtime for {synced_pt}"
            if skipped:
                msg += f" ({skipped} already in library)"
            self.refresh_ui(msg)
            if added > 0:
                self._queue_missing_covers()

        def backup_save_for_game(self, gid: str, auto: bool = False):
            game = self._get_game_by_id(gid)
            if not game:
                return
            gname = game.get("name", "Game")
            snap = dict(game)
            if not auto:
                self.set_status(f"Backing up saves for {gname}...")
            def _worker():
                res = backup_game_save_folder(snap)
                self.save_backup_done.emit(gname, res, bool(auto))
            threading.Thread(target=_worker, daemon=True).start()

        def _on_save_backup_done(self, gname: str, res: dict, auto: bool):
            if self._quitting or not res:
                return
            if res.get("ok"):
                msg = f"Backed up {gname} saves ({res.get('files', 0)} files, {fmt_bytes(res.get('bytes', 0))})"
                self.notify(msg, "#22c55e")
                if self._is_inspector_open():
                    self.inspector.refresh_content()
            elif not auto:
                self.notify(f"Save backup failed for {gname}: {res.get('error', 'unknown error')}", "#ea580c")

        def export_library_backup_dialog(self):
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M")
            default_name = str(Path.home() / f"GamesBai_Backup_{stamp}.zip")
            dest, _ = QFileDialog.getSaveFileName(
                self, "Export Library Backup", default_name, "GamesBai Backup (*.zip)"
            )
            if not dest:
                return
            try:
                self._data_saver.flush()
                res = export_library_backup_zip(self.data, Path(dest))
                self.notify(
                    f"Backup exported: {res['files']} files ({fmt_bytes(res['bytes'])})", "#22c55e"
                )
            except Exception as exc:
                self.notify(f"Backup export failed: {exc}", "#ea580c")

        def restore_library_backup_dialog(self):
            src, _ = QFileDialog.getOpenFileName(
                self, "Restore Library Backup", str(Path.home()), "GamesBai Backup (*.zip)"
            )
            if not src:
                return
            try:
                self._data_saver.flush()
                res = restore_library_backup_zip(Path(src), reg_path=self.reg_path)
                self.data = res["data"]
                self._invalidate_missing_cache()
                self._rebuild_game_index()
                _TILE_ICON_CACHE.clear()
                _COVER_ART_CACHE.clear()
                _COVER_DOM_COLOR_CACHE.clear()
                clear_anim_image_cache()
                self.apply_theme(self.data["settings"].get("theme", "purple"), persist=False, rerender=True)
                self.notify(
                    f"Restored {res['games_count']} games & {res['restored_assets']} custom assets", "#22c55e"
                )
            except Exception as exc:
                self.notify(f"Backup restore failed: {exc}", "#ea580c")

        def _start_inline_rename(self, gid: str):
            w = self._title_widgets.get(gid)
            if w is not None:
                w.start_edit()

        def rename_game(self, gid: str, new_name: str):
            cleaned = (new_name or "").strip()
            g = self._get_game_by_id(gid)
            if g is None or not cleaned or g.get("name") == cleaned:
                return
            g["name"] = cleaned
            g["_search_key"] = cleaned.lower()
            initials = "".join(word[0] for word in cleaned.split()[:2]).upper() or "G"
            tw = self._tile_widgets.get(gid)
            if tw is not None:
                tw._initials = initials
                tw.update()
            row_w = self._list_row_widgets.get(gid)
            if row_w is not None and hasattr(row_w, "_thumb"):
                row_w._thumb.title = cleaned
                row_w._thumb._initials = initials
                row_w._thumb.update()
            self._save_data_async()
            if self.sort_combo.currentIndex() in (0, 1, 2):
                if not self.update_tile_in_place(gid):
                    self.render_games()
            elif self._is_inspector_open() and self.inspector._gid == gid:
                self.inspector.refresh_content()
            self.set_status(f"Renamed to {cleaned}")

        def toggle_hidden(self, gid: str):
            g = self._get_game_by_id(gid)
            if g is not None:
                g["hidden"] = not g.get("hidden", False)
                self._save_data_async()
                self.refresh_ui(f"{'Hidden' if g['hidden'] else 'Unhidden'} {g['name']}")

        def relocate_game_exe(self, gid: str):
            exe_path, _ = QFileDialog.getOpenFileName(
                self, "Locate Game Executable", "", "Executable Files (*.exe);;All Files (*.*)"
            )
            if not exe_path:
                return
            g = self._get_game_by_id(gid)
            if g is not None:
                g["exe_path"] = os.path.normpath(exe_path)
                g["install_dir"] = os.path.dirname(exe_path)
                g["install_size_bytes"] = 0
                if not configure_valorant_record(g):
                    configure_gacha_launcher_record(g)
                if self.data["settings"].get("force_high_gpu", True):
                    self._apply_high_gpu_for_game(g)
                _TILE_ICON_CACHE.clear()
                self._save_data_async()
                self.refresh_ui(f"Relocated {g['name']}")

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
                dlg_filter = "Images & Animated Covers (*.png *.jpg *.jpeg *.webp *.gif *.apng *.ico *.bmp)"
            img_path, _ = QFileDialog.getOpenFileName(self, dlg_title, "", dlg_filter)
            if not img_path:
                return
            ext = Path(img_path).suffix.lower() or ".png"
            target_dir = ICONS_DIR if kind == "icon" else COVERS_DIR
            target_dir.mkdir(parents=True, exist_ok=True)
            if kind != "icon":
                self._release_tile_cover_handle(gid)
            if kind == "icon" and ext == ".exe":
                dest = target_dir / f"icon_{gid}.png"
                extracted_pm = _load_highres_exe_pixmap(img_path)
                if extracted_pm is not None and not extracted_pm.isNull() and extracted_pm.save(str(dest), "PNG"):
                    saved_art = str(dest)
                else:
                    saved_art = os.path.normpath(img_path)
            else:
                try:
                    saved_art = write_artwork_file_safe(target_dir, f"{kind}_{gid}", ext, src_path=img_path)
                except Exception:
                    saved_art = os.path.normpath(img_path)
            key = "icon_path" if kind == "icon" else "cover_path"
            g = self._get_game_by_id(gid)
            if g is not None:
                old_p = g.get(key, "")
                g[key] = saved_art
                evict_cached_cover_path(old_p)
                evict_cached_cover_path(saved_art)
                evict_cached_icon_path(old_p)
                evict_cached_icon_path(saved_art)
                self._save_data_async()
                if not self.update_tile_in_place(gid):
                    self.refresh_ui(f"Updated {kind} for {g['name']}")
                else:
                    self.set_status(f"Updated {kind} for {g['name']}")
                QTimer.singleShot(0, self._sync_power_state)

        def reset_cover_for_game(self, gid: str):
            """Clear a game's custom/cached cover art, stop any cover movie, and refresh the tile in place."""
            g = self._get_game_by_id(gid)
            if g is not None:
                old_p = g.get("cover_path", "")
                if not old_p:
                    return
                self._release_tile_cover_handle(gid)
                g["cover_path"] = ""
                evict_cached_cover_path(old_p)
                self._save_data_async()
                if not self.update_tile_in_place(gid):
                    self.refresh_ui(f"Reset cover for {g['name']}")
                else:
                    self.set_status(f"Reset cover for {g['name']}")

        def toggle_favorite(self, gid: str):
            self.sfx.play("click")
            g = self._get_game_by_id(gid)
            if g is None:
                return
            g["favorite"] = not g.get("favorite", False)
            self._save_data_async()
            if not self.update_tile_in_place(gid):
                self.render_games()

        def delete_game(self, gid: str):
            if gid in self.running_sessions:
                self.stop_tracking_game(gid)
            if self._is_inspector_open() and self.inspector._gid == gid:
                self.inspector._gid = ""
                self.inspector.close_drawer()
            removed_g = self._get_game_by_id(gid)
            if removed_g is not None:
                dkey = make_desktop_game_key(removed_g)
                dismissed = self.data["settings"].setdefault("dismissed_desktop_keys", [])
                if dkey and dkey not in dismissed:
                    dismissed.append(dkey)
            self.data["games"] = [g for g in self.data["games"] if g["id"] != gid]
            self.selected_ids.discard(gid)
            self._save_data_async()
            self.refresh_ui("Removed game from library")

        def toggle_startup(self, enable: bool):
            self.sfx.play("click")
            in_tray = bool(self.data["settings"].get("start_in_tray", False))
            ok = set_startup_registry(enable, start_in_tray=in_tray)
            self.data["settings"]["start_with_windows"] = enable if ok else False
            self.sw_startup.setChecked(self.data["settings"]["start_with_windows"])
            self._save_data_async()
            self.status_lbl.setText("Start with Windows updated")

        def toggle_start_in_tray(self, enable: bool):
            self.sfx.play("click")
            self.data["settings"]["start_in_tray"] = bool(enable)
            if self.data["settings"].get("start_with_windows"):
                set_startup_registry(True, start_in_tray=bool(enable))
            self._save_data_async()
            self.status_lbl.setText(f"Start in tray {'enabled' if enable else 'disabled'}")

        def toggle_gpu(self, enable: bool):
            self.sfx.play("click")
            self.data["settings"]["force_high_gpu"] = bool(enable)
            self._save_data_async()
            self.status_lbl.setText(f"Auto High-Performance GPU {'enabled' if enable else 'disabled'}")

        # ---- Settings Dialog (Glass Blur, UI Font, Accent, Custom Theme, Tile Font, Sound) ----

        # ---- Play Time Stats, Surprise Me, Diagnose ----

        def _update_clock(self):
            now = datetime.datetime.now()
            fmt = "%a %#d %b  %H:%M" if sys.platform == "win32" else "%a %-d %b  %H:%M"
            clk_txt = now.strftime(fmt)
            if self.clock_lbl.text() != clk_txt:
                self.clock_lbl.setText(clk_txt)
            if hasattr(self, "ram_lbl"):
                mem = get_windows_memory_status()
                if mem.get("ok"):
                    ram_txt = f"RAM {int(mem['used_pct'])}%"
                    if self.ram_lbl.text() != ram_txt:
                        self.ram_lbl.setText(ram_txt)
                    ram_tip = f"{fmt_bytes(mem['avail_bytes'])} free of {fmt_bytes(mem['total_bytes'])}"
                    if self.ram_lbl.toolTip() != ram_tip:
                        self.ram_lbl.setToolTip(ram_tip)
                    if self.ram_lbl.isHidden():
                        self.ram_lbl.show()
                elif not self.ram_lbl.isHidden():
                    self.ram_lbl.hide()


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


def run_gui_smoke_test() -> int:
    """Real PySide6 offscreen GUI smoke test (run with QT_QPA_PLATFORM=offscreen in CI)."""
    if not HAS_PYSIDE6:
        detail = f" ({_PYSIDE6_IMPORT_ERR})" if _PYSIDE6_IMPORT_ERR else ""
        raise RuntimeError(f"PySide6 failed to load{detail}.")
    import tempfile as _tf

    app = QApplication.instance() or QApplication(["GamesBaiLauncher", "--gui-smoke-test"])
    QPixmapCache.setCacheLimit(4096)
    with _tf.TemporaryDirectory() as tmp:
        tdir = Path(tmp)
        e1 = tdir / "SmokeAlpha.exe"
        e2 = tdir / "SmokeBeta.exe"
        e1.write_bytes(b"MZ" + b"\x00" * 512)
        e2.write_bytes(b"MZ" + b"\x00" * 512)
        data = default_data()
        g1 = make_game_record("Smoke Alpha", str(e1), "local", install_dir=str(tdir))
        g2 = make_game_record("Smoke Beta", str(e2), "local", install_dir=str(tdir))
        g3 = make_game_record("Smoke Steam", "", "steam", steam_appid="550")
        for rec in (g1, g2, g3):
            add_game_if_unique(data, rec)

        test_reg = r"Software\GamesBaiLauncher_GuiSmoke"
        win = MainWindow(reg_path=test_reg, enable_system_integrations=False, initial_data=data)
        try:
            win.show()
            app.processEvents()
            assert len(win._tile_widgets) == 3, f"Expected 3 grid tiles, got {len(win._tile_widgets)}"
            win.toggle_favorite(g1["id"])
            app.processEvents()
            assert g1["favorite"] is True and win.nav_fav.cnt_lbl.text() == "1"
            win._move_selection_cursor(1)
            app.processEvents()
            assert win._focused_gid == g1["id"] and not win.selected_ids and not win.batch_bar.isVisible()
            win._on_escape_pressed()
            assert win._focused_gid == "" and win._focused_idx == -1
            win._move_selection_cursor(1)
            app.processEvents()
            win.set_view("list")
            app.processEvents()
            assert win._virtual_list is not None and len(win._list_row_widgets) == 3
            win._move_selection_cursor(1)
            app.processEvents()
            assert win._focused_gid == g2["id"] and not win.batch_bar.isVisible()
            win.selected_ids = {g1["id"], g2["id"]}
            win._sync_tile_selection_ui()
            assert win.batch_bar.isVisible()
            win.clear_selection()
            win.set_view("grid")
            win.cycle_tile_aspect()
            win._on_tile_scale_changed(100)
            win._on_tile_hovered(g1["id"])
            win._on_tile_hovered("")
            vgrid_before = win._virtual_grid
            win.set_store_filter("steam")
            app.processEvents()
            assert len(win._visible_order_ids) == 1
            assert win._virtual_grid is vgrid_before, "Expected persistent VirtualizedTileGrid across filter changes"
            assert win._store_pill_btns["steam"].isVisible() and win._store_pill_btns["epic"].isVisible()
            win.reset_library_filters()
            app.processEvents()
            assert len(win._visible_order_ids) == 3
            win.set_view("list")
            app.processEvents()
            assert win.update_tile_in_place(g1["id"]) is True
            win.rename_game(g1["id"], "   ")
            assert g1["name"] == "Smoke Alpha"
            win.rename_game(g1["id"], "Smoke Alpha Prime")
            assert g1["name"] == "Smoke Alpha Prime" and g1["_search_key"] == "smoke alpha prime"
            win.rename_game(g1["id"], "Smoke Alpha")
            win.set_view("grid")
            app.processEvents()
            set_active_motion_preset("fluid")
            set_active_motion_preset("balanced")
            win.open_game_inspector(g1["id"])
            app.processEvents()
            assert win._is_inspector_open() and win.inspector._gid == g1["id"]
            assert "No save backups yet" in win.inspector._save_meta_lbl.text()
            win.inspector.close_drawer()
            win._data_saver.flush()
            win.notify("Offscreen GUI smoke test OK")
            dlg = win._dark_dialog("Smoke Dialog", 420)
            dlg.close()
            splash = StartupSplash()
            splash.skip_intro()
            splash.close()
            app.processEvents()
        finally:
            win._cleanup_before_exit()
            win.close()
            app.processEvents()
            smoke_store = get_storage_file_path(test_reg)
            for p_cln in (smoke_store, smoke_store.with_suffix(".bak")):
                try:
                    p_cln.unlink(missing_ok=True)
                except OSError:
                    pass
    print("REAL PYSIDE6 OFFSCREEN GUI SMOKE TEST PASSED!")
    return 0


def main():
    if "--self-test" in sys.argv:
        from .selftest import run_self_tests
        sys.exit(run_self_tests())
    if "--gui-smoke-test" in sys.argv:
        sys.exit(run_gui_smoke_test())
    if not HAS_PYSIDE6:
        detail = f" ({_PYSIDE6_IMPORT_ERR})" if _PYSIDE6_IMPORT_ERR else ""
        raise RuntimeError(f"PySide6 failed to load{detail}. Install with: pip install PySide6")

    ensure_data_dirs()
    install_crash_log_hooks()
    log_event("INFO", f"Starting {APP_DISPLAY_NAME} v{APP_VERSION}")
    app = QApplication(sys.argv)
    QPixmapCache.setCacheLimit(4096)  # Cap Qt internal raster cache to 4 MB (custom LRU caches cover tiles/icons)
    QImageReader.setAllocationLimit(256)  # Safe headroom for high-res & animated covers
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
    show_splash = bool(preview_data["settings"].get("show_startup_splash", True))
    splash = None
    if not start_hidden and show_splash:
        splash = StartupSplash(accent=pal["accent"], btn_color=pal["btn"])
        splash.show()
        splash.set_progress(35, flush=True)

    win = MainWindow(initial_data=preview_data)
    app.aboutToQuit.connect(win._cleanup_before_exit)
    # Freeze permanent startup objects out of cyclic GC scans and raise gen0 threshold to prevent 60 FPS micro-stutters
    try:
        gc.collect()
        if hasattr(gc, "freeze"):
            gc.freeze()
        gc.set_threshold(30000, 15, 15)
    except Exception:
        pass
    if splash:
        win.sfx.play_async("intro")
        splash.set_progress(74, flush=True)
        splash.schedule_stage(120, 92)
        splash.schedule_finish(240)
        splash.intro_finished.connect(win.reveal_animated)
    elif start_hidden and win.tray:
        win.hide()
    else:
        win.reveal_animated(smooth_popup=True)

    sys.exit(app.exec())

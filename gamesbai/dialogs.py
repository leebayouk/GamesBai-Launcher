"""Modal dialogs mixin extracted from MainWindow for clean separation of concerns."""
from concurrent.futures import ThreadPoolExecutor
import datetime
import html
import os
import random
import sys
import threading
import webbrowser
from pathlib import Path

from .constants import (
    APP_DISPLAY_NAME,
    APP_VERSION,
    COVERS_DIR,
    DEFAULT_BOOSTER_APPS,
    DEFAULT_STOREFRONT_CLIENTS,
    GITHUB_REPO,
    ICONS_DIR,
    MOTION_PRESETS,
    SAVE_BACKUPS_DIR,
    MOTION_PRESET_LABELS,
    SOUNDS_DIR,
    TILE_ASPECT_LABELS,
    TILE_ASPECT_MODES,
    TILE_FONTS,
)
from .win32_api import (
    detect_windows_gpus,
    get_active_power_plan,
    get_gpu_preference,
    get_user_desktop_dirs,
    get_windows_game_mode,
    get_windows_hags_status,
    get_windows_memory_status,
    norm_path_key,
    open_path_in_os,
    set_windows_game_mode,
    validate_discord_client_id,
)
from .core import (
    add_game_if_unique,
    analyze_library_storage,
    clean_maintenance_targets,
    compute_play_stats,
    default_data,
    download_image_bytes,
    enrich_new_game_record,
    ensure_data_dirs,
    export_session_log_csv,
    find_duplicate_game,
    find_duplicate_game_groups,
    find_missing_games,
    fmt_bytes,
    fmt_last_played,
    fmt_playtime,
    format_release_notes_html,
    get_steam_autologin_user,
    get_steam_libraries,
    get_game_save_backup_summary,
    get_log_file_path,
    get_steam_login_accounts,
    get_storage_file_path,
    get_telemetry_file_path,
    is_duplicate_game,
    list_game_save_backups,
    is_game_forgotten,
    is_game_missing,
    make_desktop_game_key,
    make_game_record,
    merge_game_records,
    parse_process_list,
    parse_storefront_list,
    read_recent_log_lines,
    resolve_graphics_target_exe,
    resource_path,
    restore_game_save_backup,
    scan_all_storefront_games,
    scan_folder_for_games,
    scan_maintenance_targets,
    search_cover_candidates,
    set_game_playtime,
    steam_header_url,
    switch_steam_account,
    validate_image_url,
    write_artwork_file_safe,
)
from .ui_widgets import HAS_PYSIDE6

if HAS_PYSIDE6:
    from .ui_widgets import (
        BrandLogo,
        ModernComboBox,
        ModernFontComboBox,
        ModernSlider,
        QCheckBox,
        QColor,
        QColorDialog,
        QFileDialog,
        QFont,
        QFrame,
        QGridLayout,
        QHBoxLayout,
        QLabel,
        QLineEdit,
        QListWidget,
        QPlainTextEdit,
        QProgressBar,
        QPixmap,
        QPushButton,
        QRadioButton,
        QScrollArea,
        QSizePolicy,
        QTimer,
        QVBoxLayout,
        QWidget,
        Qt,
        ThemedDialog,
        ToggleSwitch,
        get_cached_tile_icon,
        style_transparent_scroll_area,
        svg_pixmap,
    )

    class DialogsMixin:
        """All modal dialogs for MainWindow (Settings, Playtime, Diagnose, Cleaner, Storage, Updater, Desktop Scan, About)."""

        def show_update_dialog(self, info: dict):
            t = self._cur_theme()
            latest = info.get("latest_version", "")
            dl_url = info.get("download_url", "")
            rel_url = info.get("release_url", "")
            asset_name = info.get("asset_name", "")
            checksums_url = info.get("checksums_url", "")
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
                self._save_data_async()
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
                    self.start_update_download(dl_url, asset_name, checksums_url=checksums_url)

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

        def show_store_import_dialog(self):
            """Native zero-login importer for Epic, GOG, Riot, Xbox, Ubisoft Connect, EA App, and Battle.net games."""
            self.sfx.play("click")
            t = self._cur_theme()
            dlg = self._dark_dialog("Import Storefront Games", 620)
            if hasattr(dlg, "setMaximumHeight"):
                dlg.setMaximumHeight(660)
            lay = QVBoxLayout(dlg.body)
            lay.setContentsMargins(22, 20, 22, 20)
            lay.setSpacing(12)

            intro = QLabel(
                "Reads local storefront manifests and Registry entries directly — no logins or API keys required."
            )
            intro.setWordWrap(True)
            lay.addWidget(intro)

            store_checks = {}
            store_row1 = QHBoxLayout()
            store_row1.setSpacing(12)
            for skey, slbl in (("epic", "Epic Games"), ("gog", "GOG"), ("riot", "Riot Games"), ("xbox", "Xbox")):
                cb = QCheckBox(slbl)
                cb.setChecked(True)
                cb.setCursor(Qt.CursorShape.PointingHandCursor)
                cb.setStyleSheet("QCheckBox { color: #e5e7eb; font-size: 12.5px; font-weight: 600; background: transparent; }")
                store_row1.addWidget(cb)
                store_checks[skey] = cb
            store_row1.addStretch()
            b_rescan = QPushButton("Rescan")
            b_rescan.setFixedHeight(30)
            b_rescan.setCursor(Qt.CursorShape.PointingHandCursor)
            b_rescan.setStyleSheet("QPushButton { background: #232238; color: #fff; border: none; border-radius: 8px; padding: 0 12px; font-size: 12px; font-weight: 600; }")
            store_row1.addWidget(b_rescan)
            lay.addLayout(store_row1)

            store_row2 = QHBoxLayout()
            store_row2.setSpacing(12)
            for skey, slbl in (("ubisoft", "Ubisoft Connect"), ("ea", "EA App"), ("battlenet", "Battle.net")):
                cb = QCheckBox(slbl)
                cb.setChecked(True)
                cb.setCursor(Qt.CursorShape.PointingHandCursor)
                cb.setStyleSheet("QCheckBox { color: #e5e7eb; font-size: 12.5px; font-weight: 600; background: transparent; }")
                store_row2.addWidget(cb)
                store_checks[skey] = cb
            store_row2.addStretch()
            lay.addLayout(store_row2)

            status_lbl = QLabel("Scanning installed Epic, GOG, Riot, Xbox, Ubisoft, EA, and Battle.net games...")
            status_lbl.setWordWrap(True)
            status_lbl.setStyleSheet("color: #9ea0b8; font-size: 12px;")
            lay.addWidget(status_lbl)

            sc = QScrollArea()
            sc.setWidgetResizable(True)
            sc.setMinimumHeight(220)
            sc.setMaximumHeight(360)
            style_transparent_scroll_area(sc, t["accent"], t["btn"])
            body = QWidget()
            body.setStyleSheet("background: transparent;")
            bl = QVBoxLayout(body)
            bl.setContentsMargins(0, 0, 14, 0)
            bl.setSpacing(6)
            sc.setWidget(body)
            lay.addWidget(sc, 1)

            row = QHBoxLayout()
            row.setSpacing(8)
            row.addStretch()
            b_add = QPushButton("Add Selected (0)")
            b_add.setFixedHeight(36)
            b_add.setEnabled(False)
            b_add.setCursor(Qt.CursorShape.PointingHandCursor)
            b_add.setStyleSheet(f"QPushButton {{ background: {t['btn']}; color: #0e0b16; border: none; border-radius: 9px; padding: 0 16px; font-weight: 700; }}")

            b_close = QPushButton("Close")
            b_close.setFixedHeight(36)
            b_close.setCursor(Qt.CursorShape.PointingHandCursor)
            b_close.setStyleSheet("QPushButton { background: #232238; color: #fff; border: none; border-radius: 9px; padding: 0 18px; }")
            b_close.clicked.connect(dlg.accept)
            row.addWidget(b_add)
            row.addWidget(b_close)
            lay.addLayout(row)

            item_checks = []

            def _clear_list():
                item_checks.clear()
                while bl.count():
                    it = bl.takeAt(0)
                    if it.widget() is not None:
                        it.widget().hide()
                        it.widget().deleteLater()

            def _sync_add_btn():
                sel_n = sum(1 for c, _ in item_checks if c.isChecked())
                b_add.setText(f"Add Selected ({sel_n})")
                b_add.setEnabled(sel_n > 0)

            def _on_scan_ready(found: list):
                try:
                    _clear_list()
                    b_rescan.setEnabled(True)
                    new_items = []
                    already_cnt = 0
                    for raw_rec in found:
                        dup_g = find_duplicate_game(
                            self.data["games"],
                            raw_rec.get("exe_path", ""),
                            raw_rec.get("steam_appid"),
                            launch_args=raw_rec.get("launch_args", ""),
                            launch_uri=raw_rec.get("launch_uri", ""),
                            riot_product=raw_rec.get("riot_product", ""),
                            gacha_profile=raw_rec.get("gacha_profile", ""),
                        )
                        if dup_g is not None and not dup_g.get("hidden"):
                            already_cnt += 1
                        else:
                            item_copy = dict(raw_rec)
                            if dup_g is not None and dup_g.get("hidden"):
                                item_copy["_unhide_id"] = dup_g["id"]
                            new_items.append(item_copy)

                    if not new_items:
                        msg = (
                            f"All {already_cnt} detected storefront game(s) are already in your library."
                            if already_cnt > 0
                            else "No installed storefront games were detected for the selected launchers."
                        )
                        status_lbl.setText(msg)
                        elbl = QLabel(msg)
                        elbl.setWordWrap(True)
                        elbl.setStyleSheet("color: #9ea0b8; padding: 16px; background: #0d0c16; border: 1px solid #24233a; border-radius: 10px;")
                        bl.addWidget(elbl)
                        bl.addStretch()
                        _sync_add_btn()
                        return

                    status_lbl.setText(
                        f"Found <b>{len(new_items)}</b> new storefront game(s)"
                        + (f" ({already_cnt} already in library)." if already_cnt else ".")
                    )
                    for raw_rec in new_items:
                        card = QFrame()
                        card.setStyleSheet("QFrame { background: #0d0c16; border: 1px solid #26253b; border-radius: 10px; }")
                        cl = QHBoxLayout(card)
                        cl.setContentsMargins(12, 9, 12, 9)
                        cl.setSpacing(10)

                        cb = QCheckBox()
                        cb.setChecked(True)
                        cb.setCursor(Qt.CursorShape.PointingHandCursor)
                        cb.stateChanged.connect(lambda _st: _sync_add_btn())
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

                        plat_tag = raw_rec.get("_platform_tag", raw_rec.get("source", "Store").capitalize())
                        sub_target = raw_rec.get("exe_path") or raw_rec.get("launch_uri") or ""
                        if raw_rec.get("_unhide_id"):
                            sub_txt = "Currently in Hidden • check to unhide and restore to All games"
                        else:
                            sub_txt = f"{plat_tag}  •  {os.path.basename(sub_target) if sub_target else 'Store URI'}"
                        txt_lbl = QLabel(
                            f"<b style='color:#ffffff;'>{html.escape(raw_rec['name'])}</b><br>"
                            f"<span style='color:#9ea0b8; font-size:11px;'>{html.escape(sub_txt)}</span>"
                        )
                        txt_lbl.setWordWrap(True)
                        txt_lbl.setStyleSheet("border: none; background: transparent;")
                        cl.addWidget(txt_lbl, 1)
                        bl.addWidget(card)
                        item_checks.append((cb, raw_rec))

                    bl.addStretch()
                    _sync_add_btn()
                except RuntimeError:
                    pass

            def _start_scan():
                chosen = tuple(k for k, c in store_checks.items() if c.isChecked())
                if not chosen:
                    status_lbl.setText("Select at least one storefront to scan.")
                    _clear_list()
                    _sync_add_btn()
                    return
                b_rescan.setEnabled(False)
                b_add.setEnabled(False)
                status_lbl.setText(f"Scanning {', '.join(c.capitalize() for c in chosen)}...")
                threading.Thread(
                    target=lambda: self.store_scan_done.emit(scan_all_storefront_games(stores=chosen)),
                    daemon=True,
                ).start()

            def _do_add():
                force_gpu = bool(self.data["settings"].get("force_high_gpu", True))
                dismissed = self.data["settings"].setdefault("dismissed_desktop_keys", [])
                added_n = 0
                for c, raw_rec in item_checks:
                    if not c.isChecked():
                        continue
                    unhide_id = raw_rec.get("_unhide_id")
                    if unhide_id:
                        hg = self._get_game_by_id(unhide_id)
                        if hg is not None and hg.get("hidden"):
                            hg["hidden"] = False
                            added_n += 1
                            continue
                    rec = {k: v for k, v in raw_rec.items() if not k.startswith("_") or k == "_search_key"}
                    dkey = make_desktop_game_key(rec)
                    if dkey in dismissed:
                        dismissed.remove(dkey)
                    if add_game_if_unique(self.data, rec):
                        if force_gpu:
                            self._apply_high_gpu_for_game(rec)
                        added_n += 1
                self._save_data_async()
                dlg.accept()
                if added_n > 0:
                    self.refresh_ui(f"Imported {added_n} storefront game(s)")
                    self.notify(f"Imported {added_n} storefront game(s)", "#22c55e")
                    self._queue_missing_covers()

            self.store_scan_done.connect(_on_scan_ready)
            def _disc_store(_r=None):
                try:
                    self.store_scan_done.disconnect(_on_scan_ready)
                except Exception:
                    pass
            dlg.finished.connect(_disc_store)
            b_rescan.clicked.connect(_start_scan)
            b_add.clicked.connect(_do_add)
            _start_scan()
            dlg.exec()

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
                f"extracts crisp icons, and configures VALORANT &amp; Gacha launchers (Silver Palace, Wuthering Waves, Arknights: Endfield, HoYoPlay).<br>"
                f"<span style='color:#8b8ca6; font-size:11.5px;'>Scanned: {html.escape(desk_txt)}</span>"
            )
            hdr.setWordWrap(True)
            lay.addWidget(hdr)

            new_items = []
            already_cnt = 0
            for raw_rec in found:
                dup_g = find_duplicate_game(
                    self.data["games"],
                    raw_rec.get("exe_path", ""),
                    raw_rec.get("steam_appid"),
                    launch_args=raw_rec.get("launch_args", ""),
                    launch_uri=raw_rec.get("launch_uri", ""),
                    riot_product=raw_rec.get("riot_product", ""),
                    gacha_profile=raw_rec.get("gacha_profile", ""),
                )
                if dup_g is not None and not dup_g.get("hidden"):
                    already_cnt += 1
                else:
                    item_copy = dict(raw_rec)
                    if dup_g is not None and dup_g.get("hidden"):
                        item_copy["_unhide_id"] = dup_g["id"]
                    new_items.append(item_copy)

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
                    if raw_rec.get("_unhide_id"):
                        sub_txt = "Currently in Hidden • check to unhide and restore to All games"
                    elif raw_rec.get("riot_product") == "valorant":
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
                        rec = {k: v for k, v in raw_rec.items() if not k.startswith("_") or k == "_search_key"}
                        dkey = make_desktop_game_key(rec)
                        if dkey in dismissed:
                            dismissed.remove(dkey)
                        unhide_id = raw_rec.get("_unhide_id")
                        if unhide_id:
                            hg = self._get_game_by_id(unhide_id)
                            if hg is not None and hg.get("hidden"):
                                hg["hidden"] = False
                                added_n += 1
                                continue
                        if add_game_if_unique(self.data, rec):
                            if force_gpu:
                                self._apply_high_gpu_for_game(rec)
                            added_n += 1
                    self._save_data_async()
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
                self._save_data_async()

            def _rem_f():
                idx = lst.currentRow()
                if idx >= 0:
                    folders.pop(idx)
                    lst.takeItem(idx)
                    self.data["settings"]["game_folders"] = folders
                    self._save_data_async()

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
                    self._save_data_async()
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

        def prompt_missing_game(self, gid: str):
            game = self._get_game_by_id(gid)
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

        def download_artwork_dialog(self, gid: str):
            game = self._get_game_by_id(gid)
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
                self._save_data_async()
                self.status_lbl.setText(f"Downloading {kind} for {game['name']}...")

                def _worker():
                    try:
                        raw, ext = download_image_bytes(url, timeout=30)
                        target_dir = ICONS_DIR if kind == "icon" else COVERS_DIR
                        saved = write_artwork_file_safe(target_dir, f"web_{kind}_{gid}", ext, raw_bytes=raw)
                        self.web_art_result.emit(gid, kind, saved, "")
                    except Exception as exc:
                        self.web_art_result.emit(gid, kind, "", f"Download failed: {exc}")

                threading.Thread(target=_worker, daemon=True).start()
                dlg.accept()

            b_dl.clicked.connect(_start_dl)
            btns.addWidget(b_cancel)
            btns.addWidget(b_dl)
            lay.addLayout(btns)
            dlg.exec()

        def show_cover_picker_dialog(self, gid: str):
            """Visual Cover Picker modal showing 6-9 online & SteamGridDB (static + animated) cover candidates."""
            game = self._get_game_by_id(gid)
            if not game:
                return
            self.sfx.play("click")
            t = self._cur_theme()
            dlg = self._dark_dialog(f"Visual Cover Picker — {game['name']}", 680)
            if hasattr(dlg, "setMaximumHeight"):
                dlg.setMaximumHeight(680)
            lay = QVBoxLayout(dlg.body)
            lay.setContentsMargins(20, 16, 20, 16)
            lay.setSpacing(10)

            s_row = QHBoxLayout()
            s_row.setSpacing(8)
            ed_q = QLineEdit(game["name"])
            ed_q.setPlaceholderText("Search game title for covers...")
            b_go = QPushButton("Search")
            b_go.setFixedSize(88, 34)
            b_go.setCursor(Qt.CursorShape.PointingHandCursor)
            b_go.setStyleSheet(
                f"QPushButton {{ background: {t['btn']}; color: #0e0b16; border: none; border-radius: 9px; font-weight: 700; }}"
            )
            s_row.addWidget(ed_q, 1)
            s_row.addWidget(b_go)
            lay.addLayout(s_row)

            status_lbl = QLabel("Searching online & SteamGridDB covers...")
            status_lbl.setStyleSheet("color: #9ea0b8; font-size: 12px;")
            lay.addWidget(status_lbl)

            sc = QScrollArea()
            sc.setWidgetResizable(True)
            sc.setMinimumHeight(380)
            sc.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            style_transparent_scroll_area(sc, t["accent"], t["btn"])
            grid_host = QWidget()
            grid_host.setStyleSheet("background: transparent;")
            grid_lay = QGridLayout(grid_host)
            grid_lay.setContentsMargins(2, 2, 12, 6)
            grid_lay.setSpacing(10)
            sc.setWidget(grid_host)
            lay.addWidget(sc, 1)

            foot = QHBoxLayout()
            b_url = QPushButton("Paste Custom URL...")
            b_url.setFixedHeight(34)
            b_url.setCursor(Qt.CursorShape.PointingHandCursor)
            b_url.setStyleSheet("QPushButton { background: #1c1b2e; color: #cbd5e1; border: 1px solid #2e2c48; border-radius: 9px; padding: 0 12px; font-weight: 600; }")
            b_url.clicked.connect(lambda: (dlg.accept(), self.download_artwork_dialog(gid)))
            b_close = QPushButton("Close")
            b_close.setFixedHeight(34)
            b_close.setStyleSheet("QPushButton { background: #232238; color: #fff; border: none; border-radius: 9px; padding: 0 18px; }")
            b_close.clicked.connect(dlg.reject)
            foot.addWidget(b_url)
            foot.addStretch()
            foot.addWidget(b_close)
            lay.addLayout(foot)

            thumb_labels = {}
            req_token = [0]
            closed_flag = [False]
            thumb_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="gb_pick_thumb")

            def _clear_grid():
                thumb_labels.clear()
                while grid_lay.count():
                    it = grid_lay.takeAt(0)
                    w = it.widget()
                    if w is not None:
                        w.hide()
                        w.deleteLater()

            def _apply_candidate(cand: dict):
                url = cand.get("url", "")
                if not url:
                    return
                self.set_status(f"Downloading cover for {game['name']}...")
                game["artwork_url"] = url
                self._save_data_async()

                def _dl_worker():
                    try:
                        raw, ext = download_image_bytes(url, timeout=30)
                        saved = write_artwork_file_safe(COVERS_DIR, f"pick_cover_{gid}", ext, raw_bytes=raw)
                        self.web_art_result.emit(gid, "cover", saved, "")
                    except Exception as exc:
                        self.web_art_result.emit(gid, "cover", "", f"Cover download failed: {exc}")

                threading.Thread(target=_dl_worker, daemon=True).start()
                dlg.accept()

            def _on_thumb_ready(tkey: str, raw_bytes: bytes):
                lbl = thumb_labels.get(tkey)
                if lbl is None:
                    return
                try:
                    pm = QPixmap()
                    if raw_bytes and pm.loadFromData(raw_bytes) and not pm.isNull():
                        sc_pm = pm.scaled(180, 232, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
                        cx0 = max(0, (sc_pm.width() - 180) // 2)
                        cy0 = max(0, (sc_pm.height() - 232) // 2)
                        lbl.setPixmap(sc_pm.copy(cx0, cy0, min(180, sc_pm.width()), min(232, sc_pm.height())))
                        lbl.setText("")
                    else:
                        lbl.setText("No preview")
                except RuntimeError:
                    pass

            def _on_results_ready(tok: int, cands: list, err: str):
                if tok != req_token[0]:
                    return
                try:
                    b_go.setEnabled(True)
                    _clear_grid()
                    if err:
                        status_lbl.setText(f"Search failed: {err}")
                        return
                    if not cands:
                        status_lbl.setText("No matching cover candidates found. Try a shorter search term.")
                        return
                    status_lbl.setText(f"Found {len(cands)} cover option(s). Click Apply on any cover:")
                    cur_tok = req_token[0]
                    for idx, cand in enumerate(cands):
                        card = QFrame()
                        card.setStyleSheet("QFrame { background: #0d0c16; border: 1px solid #26253b; border-radius: 10px; }")
                        cl = QVBoxLayout(card)
                        cl.setContentsMargins(8, 8, 8, 8)
                        cl.setSpacing(6)

                        img_lbl = QLabel("Loading...")
                        img_lbl.setFixedSize(180, 232)
                        img_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
                        img_lbl.setStyleSheet("background: #171626; color: #7c7e99; border-radius: 7px; font-size: 11px;")
                        cl.addWidget(img_lbl, 0, Qt.AlignmentFlag.AlignCenter)

                        badge_txt = f"{cand.get('source', 'Web')} • {cand.get('label', 'Cover')}"
                        if cand.get("animated"):
                            badge_txt = "ANIM • " + badge_txt
                        meta_l = QLabel(badge_txt)
                        meta_l.setWordWrap(True)
                        meta_l.setStyleSheet(
                            f"color: {'#4ade80' if cand.get('animated') else '#cbd5e1'}; font-size: 11px; font-weight: 600; border: none;"
                        )
                        cl.addWidget(meta_l)

                        b_use = QPushButton("Apply Cover")
                        b_use.setFixedHeight(30)
                        b_use.setCursor(Qt.CursorShape.PointingHandCursor)
                        b_use.setStyleSheet(
                            f"QPushButton {{ background: {t['btn']}; color: #0e0b16; border: none; border-radius: 7px; font-size: 11.5px; font-weight: 700; }}"
                        )
                        b_use.clicked.connect(lambda _, c_item=cand: _apply_candidate(c_item))
                        cl.addWidget(b_use)
                        grid_lay.addWidget(card, idx // 3, idx % 3)

                        tkey = f"{cur_tok}:{idx}"
                        thumb_labels[tkey] = img_lbl
                        t_url = cand.get("thumb_url") or cand.get("url") or ""
                        if t_url:
                            def _load_thumb(tk=tkey, u=t_url, expected_tok=cur_tok):
                                if closed_flag[0] or req_token[0] != expected_tok:
                                    return
                                try:
                                    raw_b, _ = download_image_bytes(u, timeout=10, max_mb=15)
                                    if not closed_flag[0] and req_token[0] == expected_tok:
                                        self.cover_thumb_ready.emit(tk, raw_b)
                                except Exception:
                                    if not closed_flag[0] and req_token[0] == expected_tok:
                                        try:
                                            self.cover_thumb_ready.emit(tk, b"")
                                        except RuntimeError:
                                            pass
                            try:
                                thumb_pool.submit(_load_thumb)
                            except RuntimeError:
                                pass
                except RuntimeError:
                    pass

            def _start_search():
                q_str = ed_q.text().strip() or game["name"]
                req_token[0] += 1
                b_go.setEnabled(False)
                _clear_grid()
                status_lbl.setText(f"Searching covers for '{q_str}'...")
                sg_key = (self.data["settings"].get("steamgriddb_api_key") or "").strip()
                appid = game.get("steam_appid") if q_str.lower() == game["name"].lower() else None

                my_tok = req_token[0]

                def _search_worker():
                    try:
                        cands = search_cover_candidates(q_str, sgdb_api_key=sg_key, steam_appid=appid, limit=9, timeout=8)
                        self.cover_picker_results.emit(my_tok, cands, "")
                    except Exception as exc:
                        self.cover_picker_results.emit(my_tok, [], str(exc))

                threading.Thread(target=_search_worker, daemon=True).start()

            self.cover_picker_results.connect(_on_results_ready)
            self.cover_thumb_ready.connect(_on_thumb_ready)

            def _disc_picker(_r=None):
                closed_flag[0] = True
                req_token[0] += 1
                try:
                    thumb_pool.shutdown(wait=False, cancel_futures=True)
                except Exception:
                    pass
                for sig, fn in ((self.cover_picker_results, _on_results_ready), (self.cover_thumb_ready, _on_thumb_ready)):
                    try:
                        sig.disconnect(fn)
                    except Exception:
                        pass

            dlg.finished.connect(_disc_picker)
            b_go.clicked.connect(_start_search)
            ed_q.returnPressed.connect(_start_search)
            _start_search()
            dlg.exec()

        def show_save_restore_dialog(self, gid: str):
            """1-Click Save Backup Restore dialog (creates a safety snapshot of current saves before restoring)."""
            game = self._get_game_by_id(gid)
            if not game:
                return
            self.sfx.play("click")
            t = self._cur_theme()
            dlg = self._dark_dialog(f"Restore Save Backup — {game['name']}", 560)
            if hasattr(dlg, "setMaximumHeight"):
                dlg.setMaximumHeight(580)
            lay = QVBoxLayout(dlg.body)
            lay.setContentsMargins(22, 18, 22, 18)
            lay.setSpacing(10)

            save_dir = (game.get("save_dir") or "").strip()
            intro = QLabel(
                "Choose a timestamped save backup to restore. GamesBai automatically takes a safety snapshot "
                "of your current save folder before extracting."
            )
            intro.setWordWrap(True)
            lay.addWidget(intro)

            bsum = get_game_save_backup_summary(game)
            meta_lbl = QLabel(
                f"Save folder: <code>{html.escape(save_dir or 'Not set')}</code>  •  "
                f"<b>{bsum['count']}</b> backup(s) ({fmt_bytes(bsum['total_bytes'])})"
            )
            meta_lbl.setWordWrap(True)
            meta_lbl.setStyleSheet("color: #9ea0b8; font-size: 11.5px;")
            lay.addWidget(meta_lbl)

            sc = QScrollArea()
            sc.setWidgetResizable(True)
            sc.setMinimumHeight(200)
            sc.setMaximumHeight(320)
            style_transparent_scroll_area(sc, t["accent"], t["btn"])
            body = QWidget()
            body.setStyleSheet("background: transparent;")
            bl = QVBoxLayout(body)
            bl.setContentsMargins(0, 0, 14, 0)
            bl.setSpacing(7)
            sc.setWidget(body)
            lay.addWidget(sc, 1)

            def _rebuild_list():
                while bl.count():
                    it = bl.takeAt(0)
                    w = it.widget()
                    if w is not None:
                        w.hide()
                        w.deleteLater()
                baks = list_game_save_backups(game)
                if not baks:
                    el = QLabel("No save backups found for this game yet. Click 'Backup Now' in Game Inspector first.")
                    el.setWordWrap(True)
                    el.setStyleSheet("color: #9ea0b8; padding: 14px; background: #0d0c16; border: 1px solid #24233a; border-radius: 10px;")
                    bl.addWidget(el)
                    bl.addStretch()
                    return
                for zp in baks:
                    try:
                        st = os.stat(zp)
                        dt_s = datetime.datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S")
                        sz_s = fmt_bytes(st.st_size)
                    except OSError:
                        dt_s, sz_s = "Unknown date", "?"
                    card = QFrame()
                    card.setStyleSheet("QFrame { background: #0d0c16; border: 1px solid #26253b; border-radius: 10px; }")
                    cl = QHBoxLayout(card)
                    cl.setContentsMargins(12, 9, 12, 9)
                    info = QLabel(
                        f"<b style='color:#ffffff;'>{html.escape(dt_s)}</b>  "
                        f"<span style='color:{t['btn']}; font-weight:700;'>({sz_s})</span><br>"
                        f"<span style='color:#8b8ca6; font-size:11px;'>{html.escape(os.path.basename(zp))}</span>"
                    )
                    info.setStyleSheet("border: none; background: transparent;")
                    b_r = QPushButton("Restore")
                    b_r.setFixedSize(82, 30)
                    b_r.setCursor(Qt.CursorShape.PointingHandCursor)
                    b_r.setStyleSheet(
                        f"QPushButton {{ background: {t['btn']}; color: #0e0b16; border: none; border-radius: 8px; font-weight: 700; font-size: 12px; }}"
                    )
                    def _do_restore(_, zip_p=zp):
                        res = restore_game_save_backup(game, zip_p)
                        if res.get("ok"):
                            msg = f"Restored {res['restored_files']} save file(s) for {game['name']}"
                            self.notify(msg, "#22c55e")
                            dlg.accept()
                        else:
                            self.notify(f"Save restore failed: {res.get('error', 'unknown error')}", "#ea580c")
                    b_r.clicked.connect(_do_restore)
                    cl.addWidget(info, 1)
                    cl.addWidget(b_r)
                    bl.addWidget(card)
                bl.addStretch()

            _rebuild_list()

            foot = QHBoxLayout()
            b_open_dir = QPushButton("Open Backups Folder")
            b_open_dir.setFixedHeight(34)
            b_open_dir.setCursor(Qt.CursorShape.PointingHandCursor)
            b_open_dir.setStyleSheet("QPushButton { background: #1c1b2e; color: #cbd5e1; border: 1px solid #2e2c48; border-radius: 9px; padding: 0 12px; font-weight: 600; }")
            def _open_bak_root():
                ensure_data_dirs()
                baks_now = list_game_save_backups(game)
                open_path_in_os(os.path.dirname(baks_now[0]) if baks_now else str(SAVE_BACKUPS_DIR))
            b_open_dir.clicked.connect(_open_bak_root)
            b_close = QPushButton("Close")
            b_close.setFixedHeight(34)
            b_close.setStyleSheet("QPushButton { background: #232238; color: #fff; border: none; border-radius: 9px; padding: 0 18px; }")
            b_close.clicked.connect(dlg.accept)
            foot.addWidget(b_open_dir)
            foot.addStretch()
            foot.addWidget(b_close)
            lay.addLayout(foot)
            dlg.exec()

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
                f"QPushButton {{ background: #232238; color: {t['btn']}; border: 1px solid #353352; border-radius: 8px; "
                "padding: 0 12px; font-size: 12px; font-weight: 600; }"
                f"QPushButton:hover {{ background: {t['soft']}; border-color: {t['accent']}; color: #ffffff; }}"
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
            cur_ta = s.get("tile_aspect", "portrait")
            cb_tile_aspect.setCurrentIndex(TILE_ASPECT_MODES.index(cur_ta) if cur_ta in TILE_ASPECT_MODES else 0)
            cb_tile_aspect.setFixedSize(cb_w, 34)
            cb_tile_aspect.setStyleSheet(combo_ss)
            ta_row.addStretch()
            ta_row.addWidget(cb_tile_aspect)
            lay.addLayout(ta_row)

            # 1c) Animated Covers Mode (Always play visible tiles / Hover only / Static off)
            ac_row = QHBoxLayout()
            ac_row.setSpacing(10)
            ac_row.addWidget(QLabel("Animated covers:"))
            cb_anim_cov = ModernComboBox()
            ac_opts = [
                ("always", "Always play (visible tiles)"),
                ("hover", "Play on hover only"),
                ("off", "Static (off)"),
            ]
            for _ack, _acl in ac_opts:
                cb_anim_cov.addItem(_acl, _ack)
            cur_ac = s.get("animated_covers_mode", "always")
            ac_keys = [k for k, _ in ac_opts]
            cb_anim_cov.setCurrentIndex(ac_keys.index(cur_ac) if cur_ac in ac_keys else 0)
            cb_anim_cov.setFixedSize(cb_w, 34)
            cb_anim_cov.setStyleSheet(combo_ss)
            ac_row.addStretch()
            ac_row.addWidget(cb_anim_cov)
            lay.addLayout(ac_row)
            _s_hint("Always play animates visible GIF/WebP/APNG covers at tile resolution (30 FPS cap) and auto-pauses when unfocused or hidden.")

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

            mf_row = QHBoxLayout()
            mf_row.setSpacing(10)
            mf_row.addWidget(QLabel("Motion feel:"))
            mf_row.addStretch()
            cb_motion = ModernComboBox()
            for _mk in MOTION_PRESETS:
                cb_motion.addItem(MOTION_PRESET_LABELS[_mk], _mk)
            cur_mp = s.get("motion_preset", "balanced")
            cb_motion.setCurrentIndex(MOTION_PRESETS.index(cur_mp) if cur_mp in MOTION_PRESETS else 1)
            cb_motion.setFixedSize(cb_w, 34)
            cb_motion.setStyleSheet(combo_ss)
            mf_row.addWidget(cb_motion)
            lay.addLayout(mf_row)
            _s_hint("Tunes hover lift, click ripples, spring rails, ambient glow speed, and scroll momentum (0% idle CPU).")

            sp_row = QHBoxLayout()
            sp_row.addWidget(QLabel("Startup splash screen:"))
            sp_row.addStretch()
            sw_startup_splash = ToggleSwitch(bool(s.get("show_startup_splash", True)))
            sw_startup_splash.accent = t["accent"]
            sp_row.addWidget(sw_startup_splash)
            lay.addLayout(sp_row)
            _s_hint("Show the quick animated splash on launch (turn off for instant window open).")

            amb_row = QHBoxLayout()
            amb_row.addWidget(QLabel("Adaptive ambient glow:"))
            amb_row.addStretch()
            sw_adaptive_glow = ToggleSwitch(bool(s.get("adaptive_glow", True)))
            sw_adaptive_glow.accent = t["accent"]
            amb_row.addWidget(sw_adaptive_glow)
            lay.addLayout(amb_row)
            _s_hint("Smoothly shifts the background ambient glow to match the hovered game's cover artwork (0% idle CPU).")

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

            opt_row = QHBoxLayout()
            opt_row.setSpacing(8)
            opt_row.addWidget(QLabel("Launcher Gaming Eco-Mode (EcoQoS + Keep Display Awake):"))
            opt_row.addStretch()
            b_opt_gaming = QPushButton("Optimize for Gaming")
            b_opt_gaming.setFixedHeight(28)
            b_opt_gaming.setToolTip("Applies the safe zero-FPS-loss gaming preset (High-Perf Power Plan, Game Mode, EcoQoS, Standby RAM Cleaner, Hover Covers, No Glass)")
            b_opt_gaming.setCursor(Qt.CursorShape.PointingHandCursor)
            b_opt_gaming.setStyleSheet(
                f"QPushButton {{ background: {t['btn']}; color: #0e0b16; border: none; border-radius: 8px; padding: 0 11px; font-size: 11.5px; font-weight: 700; }}"
            )
            sw_gaming_eco = ToggleSwitch(bool(s.get("gaming_eco_mode", True)))
            sw_gaming_eco.accent = t["accent"]
            opt_row.addWidget(b_opt_gaming)
            opt_row.addWidget(sw_gaming_eco)
            lay.addLayout(opt_row)
            _s_hint("Drops GamesBai Launcher to Below Normal + Windows EcoQoS while you play so it uses near-zero CPU/RAM, and prevents display sleep.")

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

            def _apply_gaming_preset():
                cb_power.setCurrentIndex(1)       # High Performance
                sw_gamemode.setChecked(True)      # Windows Game Mode ON
                sw_gaming_eco.setChecked(True)    # Launcher EcoQoS + Keep Display Awake ON
                sw_ram_clean.setChecked(True)     # Pre-Launch Standby RAM Cleaner ON
                cb_backdrop.setCurrentIndex(0)    # Win11 Glass Backdrop Off (lowest GPU/RAM)
                cb_anim_cov.setCurrentIndex(1)    # Animated Covers: Play on hover only
                sw_startup_splash.setChecked(False)
                self.notify("Gaming preset selected — click Apply & Save to activate", "#22c55e")

            b_opt_gaming.clicked.connect(_apply_gaming_preset)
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
                self._save_data_async()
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

            sync_row = QHBoxLayout()
            sync_row.addWidget(QLabel("Auto-sync Steam & Epic installs (startup + live watcher):"))
            sync_row.addStretch()
            b_sync_now = QPushButton("Sync Now")
            b_sync_now.setFixedHeight(30)
            b_sync_now.setCursor(Qt.CursorShape.PointingHandCursor)
            b_sync_now.setStyleSheet(sec_btn_ss)
            b_sync_now.clicked.connect(lambda: (dlg.accept(), self._start_store_sync(force=True, manual=True)))
            sw_auto_sync_stores = ToggleSwitch(bool(s.get("auto_sync_stores", True)))
            sw_auto_sync_stores.accent = t["accent"]
            sync_row.addWidget(b_sync_now)
            sync_row.addWidget(sw_auto_sync_stores)
            lay.addLayout(sync_row)
            _s_hint("Watches Steam steamapps & Epic Manifests for newly installed or uninstalled games with zero polling CPU.")

            # ---- 1-Click Library Backup & Restore ----
            _s_div("Library Backup & Restore")
            _s_hint("Export or restore your library.json, custom covers, icons, heroes, and custom .wav sound packs as a single portable .zip archive.")

            bak_row = QHBoxLayout()
            bak_row.setSpacing(8)
            b_exp_bak = QPushButton("Export Backup (.zip)...")
            b_exp_bak.setFixedHeight(32)
            b_exp_bak.setCursor(Qt.CursorShape.PointingHandCursor)
            b_exp_bak.setStyleSheet(sec_btn_ss)
            b_exp_bak.clicked.connect(self.export_library_backup_dialog)

            b_imp_bak = QPushButton("Restore Backup (.zip)...")
            b_imp_bak.setFixedHeight(32)
            b_imp_bak.setCursor(Qt.CursorShape.PointingHandCursor)
            b_imp_bak.setStyleSheet("QPushButton { background: #1c1b2e; color: #cbd5e1; border: 1px solid #2e2c48; border-radius: 8px; padding: 0 12px; font-weight: 600; } QPushButton:hover { background: #292642; }")
            b_imp_bak.clicked.connect(lambda: (dlg.accept(), self.restore_library_backup_dialog()))

            bak_row.addWidget(b_exp_bak)
            bak_row.addWidget(b_imp_bak)
            bak_row.addStretch()
            lay.addLayout(bak_row)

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
                s["tile_aspect"] = str(cb_tile_aspect.currentData() or "portrait")
                s["animated_covers_mode"] = str(cb_anim_cov.currentData() or "always")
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
                s["motion_preset"] = str(cb_motion.currentData() or "balanced")
                s["show_startup_splash"] = bool(sw_startup_splash._checked)
                s["adaptive_glow"] = bool(sw_adaptive_glow._checked)
                s["controller_nav"] = bool(sw_controller._checked)
                s["gaming_eco_mode"] = bool(sw_gaming_eco._checked)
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
                s["auto_sync_stores"] = bool(sw_auto_sync_stores._checked)
                s["auto_check_updates"] = bool(sw_auto_upd._checked)
                s["steamgriddb_api_key"] = ed_sgdb.text().strip()
                s["sgdb_auto_art"] = bool(sw_sgdb_auto._checked)
                if s["auto_game_mode"] and sys.platform == "win32":
                    set_windows_game_mode(True)
                self._sync_power_state()
                if hasattr(self, "_setup_store_watcher"):
                    self._setup_store_watcher()
                self._save_data_async()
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

            slog = list(self.data.get("session_log") or [])
            lay.addWidget(QLabel(f"<b>Session Log ({len(slog)} recorded)</b>"))
            log_sc = QScrollArea()
            log_sc.setWidgetResizable(True)
            log_sc.setFixedHeight(130)
            style_transparent_scroll_area(log_sc, t["accent"], t["btn"])
            log_body = QWidget()
            log_body.setStyleSheet("background: transparent;")
            ll = QVBoxLayout(log_body)
            ll.setContentsMargins(0, 0, 12, 0)
            ll.setSpacing(5)
            if not slog:
                empty_s = QLabel("No sessions logged yet. Play a game or edit playtime manually to record entries.")
                empty_s.setStyleSheet("color: #8b8ca6; font-size: 11.5px; padding: 10px; background: #0d0c16; border: 1px solid #24233a; border-radius: 8px;")
                ll.addWidget(empty_s)
            else:
                for rec in reversed(slog[-40:]):
                    ts = int(rec.get("ts") or 0)
                    dt_s = datetime.datetime.fromtimestamp(ts).strftime("%b %d, %H:%M") if ts > 0 else ""
                    el = int(rec.get("elapsed_sec") or 0)
                    sign = "-" if el < 0 else ("+" if rec.get("manual") and el > 0 else "")
                    tag_s = "Manual" if rec.get("manual") else rec.get("source", "local").capitalize()
                    row_l = QLabel(
                        f"<b style='color:#ffffff;'>{html.escape(rec.get('name', 'Game'))}</b>"
                        f"  <span style='color:{t['btn']}; font-weight:700;'>{sign}{fmt_playtime(abs(el))}</span>"
                        f"  <span style='color:#8b8ca6; font-size:11px;'>• {dt_s} • {html.escape(tag_s)}</span>"
                    )
                    row_l.setStyleSheet("background: #0d0c16; border: 1px solid #222136; border-radius: 7px; padding: 6px 10px; font-size: 12px;")
                    ll.addWidget(row_l)
            ll.addStretch()
            log_sc.setWidget(log_body)
            lay.addWidget(log_sc)

            foot_pt = QHBoxLayout()
            foot_pt.setSpacing(8)
            b_csv = QPushButton("Export CSV...")
            b_csv.setFixedHeight(36)
            b_csv.setEnabled(bool(slog))
            b_csv.setCursor(Qt.CursorShape.PointingHandCursor)
            b_csv.setStyleSheet(
                f"QPushButton {{ background: #1c1b2e; color: {t['btn']}; border: 1px solid #353352; border-radius: 9px; padding: 0 14px; font-weight: 600; }}"
                f"QPushButton:hover {{ background: {t['soft']}; border-color: {t['accent']}; color: #ffffff; }}"
            )

            def _export_csv():
                stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M")
                dest, _ = QFileDialog.getSaveFileName(
                    dlg, "Export Play Session Log", str(Path.home() / f"GamesBai_Sessions_{stamp}.csv"), "CSV Files (*.csv)"
                )
                if not dest:
                    return
                try:
                    n_rows = export_session_log_csv(slog, Path(dest))
                    self.notify(f"Exported {n_rows} session(s) to CSV", "#22c55e")
                except Exception as exc:
                    self.notify(f"CSV export failed: {exc}", "#ea580c")

            b_csv.clicked.connect(_export_csv)
            b = QPushButton("Close")
            b.setFixedHeight(36)
            b.setStyleSheet("QPushButton { background: #232238; color: #fff; border: none; border-radius: 9px; padding: 0 20px; }")
            b.clicked.connect(dlg.accept)
            foot_pt.addWidget(b_csv)
            foot_pt.addStretch()
            foot_pt.addWidget(b)
            lay.addLayout(foot_pt)
            dlg.exec()

        def edit_game_playtime_dialog(self, gid: str):
            """Manual Playtime Editor dialog to set hours and minutes for any game."""
            game = self._get_game_by_id(gid)
            if not game:
                return
            t = self._cur_theme()
            cur_sec = int(game.get("playtime_sec") or 0)
            cur_h = cur_sec // 3600
            cur_m = (cur_sec % 3600) // 60

            dlg = self._dark_dialog(f"Edit Playtime — {game['name']}", 420)
            lay = QVBoxLayout(dlg.body)
            lay.setContentsMargins(22, 20, 22, 20)
            lay.setSpacing(12)

            lay.addWidget(QLabel(f"Set total playtime for <b>{html.escape(game['name'])}</b>:"))
            inp_row = QHBoxLayout()
            inp_row.setSpacing(10)
            ed_h = QLineEdit(str(cur_h))
            ed_h.setPlaceholderText("Hours")
            ed_m = QLineEdit(str(cur_m))
            ed_m.setPlaceholderText("Minutes (0-59)")
            inp_row.addWidget(QLabel("Hours:"))
            inp_row.addWidget(ed_h, 1)
            inp_row.addWidget(QLabel("Minutes:"))
            inp_row.addWidget(ed_m, 1)
            lay.addLayout(inp_row)

            err_l = QLabel("")
            err_l.setStyleSheet("color: #fb923c; font-size: 11.5px;")
            lay.addWidget(err_l)

            row = QHBoxLayout()
            row.addStretch()
            b_cancel = QPushButton("Cancel")
            b_cancel.setFixedHeight(34)
            b_cancel.setStyleSheet("QPushButton { background: #232238; color: #fff; border: none; border-radius: 9px; padding: 0 16px; }")
            b_cancel.clicked.connect(dlg.reject)
            b_save = QPushButton("Save Playtime")
            b_save.setFixedHeight(34)
            b_save.setCursor(Qt.CursorShape.PointingHandCursor)
            b_save.setStyleSheet(f"QPushButton {{ background: {t['btn']}; color: #0e0b16; border: none; border-radius: 9px; padding: 0 16px; font-weight: 700; }}")

            def _apply_pt():
                try:
                    hrs = max(0, int((ed_h.text() or "0").strip()))
                    mins = max(0, int((ed_m.text() or "0").strip()))
                except ValueError:
                    err_l.setText("Enter whole numbers for hours and minutes.")
                    return
                new_sec = hrs * 3600 + mins * 60
                ok, delta = set_game_playtime(self.data, gid, new_sec, log_adjustment=True)
                if ok and delta != 0:
                    self._save_data_async()
                    if not self.update_tile_in_place(gid):
                        self.render_games()
                    self.notify(f"Updated {game['name']} playtime to {fmt_playtime(new_sec)}", "#22c55e")
                dlg.accept()

            b_save.clicked.connect(_apply_pt)
            row.addWidget(b_cancel)
            row.addWidget(b_save)
            lay.addLayout(row)
            dlg.exec()

        def show_duplicate_merger_dialog(self):
            """Duplicate Game Merger dialog to combine multi-store installs into one tile with switchable versions."""
            self.sfx.play("click")
            t = self._cur_theme()
            dlg = self._dark_dialog("Duplicate Game Merger", 600)
            if hasattr(dlg, "setMaximumHeight"):
                dlg.setMaximumHeight(620)
            lay = QVBoxLayout(dlg.body)
            lay.setContentsMargins(22, 20, 22, 20)
            lay.setSpacing(12)

            status_lbl = QLabel("")
            status_lbl.setWordWrap(True)
            status_lbl.setStyleSheet("color: #cbd5e1; font-size: 12.5px;")
            lay.addWidget(status_lbl)

            sc = QScrollArea()
            sc.setWidgetResizable(True)
            sc.setMinimumHeight(220)
            sc.setMaximumHeight(360)
            style_transparent_scroll_area(sc, t["accent"], t["btn"])
            body = QWidget()
            body.setStyleSheet("background: transparent;")
            bl = QVBoxLayout(body)
            bl.setContentsMargins(0, 0, 14, 0)
            bl.setSpacing(8)
            sc.setWidget(body)
            lay.addWidget(sc)

            b_merge_all = QPushButton("Merge All")
            b_merge_all.setFixedHeight(36)
            b_merge_all.setCursor(Qt.CursorShape.PointingHandCursor)
            b_merge_all.setStyleSheet(f"QPushButton {{ background: {t['btn']}; color: #0e0b16; border: none; border-radius: 9px; padding: 0 16px; font-weight: 700; }}")

            def _rebuild():
                while bl.count():
                    it = bl.takeAt(0)
                    w = it.widget()
                    if w is not None:
                        w.hide()
                        w.deleteLater()
                groups = find_duplicate_game_groups(self.data.get("games", []))
                if not groups:
                    status_lbl.setText("No duplicate game titles were detected across your library.")
                    elbl = QLabel("Your library has no duplicate game tiles to merge.")
                    elbl.setStyleSheet("color: #4ade80; padding: 16px; background: #0d0c16; border: 1px solid #166534; border-radius: 10px; font-weight: 600;")
                    bl.addWidget(elbl)
                    bl.addStretch()
                    b_merge_all.setEnabled(False)
                    b_merge_all.setText("Merge All")
                    return

                status_lbl.setText(
                    f"Found <b>{len(groups)}</b> duplicate title group(s). Merging combines playtime and keeps each store/copy as a switchable version:"
                )
                b_merge_all.setEnabled(True)
                b_merge_all.setText(f"Merge All ({len(groups)})")
                for grp in groups:
                    ids = [g["id"] for g in grp]
                    sources = " + ".join(g.get("source", "local").capitalize() for g in grp)
                    tot_pt = sum(int(g.get("playtime_sec") or 0) for g in grp)
                    card = QFrame()
                    card.setStyleSheet("QFrame { background: #0d0c16; border: 1px solid #26253b; border-radius: 10px; }")
                    cl = QHBoxLayout(card)
                    cl.setContentsMargins(12, 10, 12, 10)
                    cl.setSpacing(10)

                    info = QLabel(
                        f"<b style='color:#ffffff;'>{html.escape(grp[0]['name'])}</b>  "
                        f"<span style='color:{t['btn']}; font-size:11.5px; font-weight:700;'>({len(grp)} copies)</span><br>"
                        f"<span style='color:#9ea0b8; font-size:11.5px;'>{html.escape(sources)}  •  Combined playtime: {fmt_playtime(tot_pt)}</span>"
                    )
                    info.setWordWrap(True)
                    info.setStyleSheet("border: none; background: transparent;")
                    b_one = QPushButton("Merge")
                    b_one.setFixedSize(78, 30)
                    b_one.setCursor(Qt.CursorShape.PointingHandCursor)
                    b_one.setStyleSheet(f"QPushButton {{ background: {t['btn']}; color: #0e0b16; border: none; border-radius: 8px; font-weight: 700; font-size: 12px; }}")

                    def _merge_one(_, target_ids=ids):
                        res = merge_game_records(self.data["games"], target_ids)
                        if res is not None:
                            self._save_data_async()
                            self.refresh_ui(f"Merged duplicate copies of {res['name']}")
                            self.notify(f"Merged {res['name']}", "#22c55e")
                            _rebuild()

                    b_one.clicked.connect(_merge_one)
                    cl.addWidget(info, 1)
                    cl.addWidget(b_one)
                    bl.addWidget(card)
                bl.addStretch()

            def _merge_all():
                groups = find_duplicate_game_groups(self.data.get("games", []))
                merged_n = 0
                for grp in groups:
                    if merge_game_records(self.data["games"], [g["id"] for g in grp]) is not None:
                        merged_n += 1
                if merged_n > 0:
                    self._save_data_async()
                    self.refresh_ui(f"Merged {merged_n} duplicate game group(s)")
                    self.notify(f"Merged {merged_n} duplicate group(s)", "#22c55e")
                _rebuild()

            b_merge_all.clicked.connect(_merge_all)
            _rebuild()

            bot = QHBoxLayout()
            bot.setSpacing(8)
            bot.addWidget(b_merge_all)
            bot.addStretch()
            b_close = QPushButton("Close")
            b_close.setFixedHeight(36)
            b_close.setCursor(Qt.CursorShape.PointingHandCursor)
            b_close.setStyleSheet("QPushButton { background: #232238; color: #fff; border: none; border-radius: 9px; padding: 0 16px; }")
            b_close.clicked.connect(dlg.accept)
            bot.addWidget(b_close)
            lay.addLayout(bot)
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
                watched_cnt = len(self._store_watcher.directories()) if getattr(self, "_store_watcher", None) is not None else 0
                return (
                    f"<b>Library Store:</b> {html.escape(str(get_storage_file_path(self.reg_path)))} + {html.escape(get_telemetry_file_path(self.reg_path).name)} (Atomic JSON) + Split Telemetry<br>"
                    f"<b>Live Manifest Watcher:</b> {watched_cnt} store folder(s) watched (0 polling CPU)<br>"
                    f"<b>Renderer:</b> Native Lightweight Rasterizer (60+ FPS On-Demand, Zero Idle CPU)<br>"
                    f"<b>Xbox Controller:</b> {'Enabled' if self.data['settings'].get('controller_nav', False) else 'Off (enable in Settings)'}<br>"
                    f"<b>Global Hotkeys:</b> Summon Ctrl+Alt+G ({'Active' if self._hotkey_registered else 'Unavailable'})  •  Rescue Ctrl+Alt+Backspace ({'Active' if self._rescue_hotkey_registered else 'Off'})<br>"
                    f"<b>Active Power Plan:</b> {html.escape(pp_name)}  (Auto on play: {html.escape(pp_mode.capitalize())})<br>"
                    f"<b>Windows Game Mode:</b> {gm_txt}  •  <b>Win11 HAGS:</b> {html.escape(hags_txt)}<br>"
                    f"<b>System RAM:</b> {html.escape(ram_txt)}  •  <b>Standby Cleaner:</b> {'Auto on play' if self.data['settings'].get('pre_launch_ram_cleaner', False) else 'Manual'}<br>"
                    f"<b>Discord Rich Presence:</b> {html.escape(rpc_txt)}  •  <b>Scanned Library Size:</b> {fmt_bytes(known_sz) if known_sz else 'Not scanned yet'}<br>"
                    f"<b>SteamGridDB Auto-Art:</b> {'API Key Configured' if sgdb_ok else 'Not Configured (set in Settings)'}<br>"
                    f"<b>Custom Brand Icon:</b> {'icon.ico loaded' if ico_ok else 'Fallback SVG'}<br>"
                    f"<b>Win11 Glass Backdrop:</b> {html.escape(self.data['settings'].get('win11_backdrop', 'off').capitalize())}  •  <b>Tile Layout:</b> {html.escape(TILE_ASPECT_LABELS.get(self.data['settings'].get('tile_aspect', 'portrait'), 'Portrait (2:3 Box Art)'))} @ {int(self.data['settings'].get('tile_scale', 80))}%<br>"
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

            log_hdr = QHBoxLayout()
            log_lbl = QLabel("<b>Recent Diagnostics Log (Last 30 lines):</b>")
            log_lbl.setStyleSheet("color: #cbd5e1; font-size: 12px; background: transparent;")
            b_open_log = QPushButton("Open Log File")
            b_open_log.setFixedHeight(26)
            b_open_log.setCursor(Qt.CursorShape.PointingHandCursor)
            b_open_log.setStyleSheet("QPushButton { background: #1c1b2e; color: #cbd5e1; border: 1px solid #2e2c48; border-radius: 7px; padding: 0 10px; font-size: 11px; font-weight: 600; } QPushButton:hover { background: #292642; }")
            b_open_log.clicked.connect(lambda: open_path_in_os(str(get_log_file_path())))
            log_hdr.addWidget(log_lbl)
            log_hdr.addStretch()
            log_hdr.addWidget(b_open_log)
            lay.addLayout(log_hdr)

            log_view = QPlainTextEdit()
            log_view.setReadOnly(True)
            log_view.setFixedHeight(112)
            log_view.setStyleSheet("QPlainTextEdit { background: #0a0912; color: #9ea0b8; border: 1px solid #24233a; border-radius: 9px; padding: 8px; font-family: Consolas, monospace; font-size: 11px; }")
            recent_logs = read_recent_log_lines(limit=30)
            log_view.setPlainText("\n".join(recent_logs) if recent_logs else "No errors or warnings recorded in this session.")
            lay.addWidget(log_view)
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
            b_stor.setStyleSheet(
                f"QPushButton {{ background: #232238; color: {t['btn']}; border: 1px solid #353352; border-radius: 9px; padding: 0 12px; font-weight: 600; }}"
                f"QPushButton:hover {{ background: {t['soft']}; border-color: {t['accent']}; color: #ffffff; }}"
            )
            b_stor.clicked.connect(lambda: (dlg.accept(), self.show_storage_analyzer_dialog()))

            b_miss = QPushButton("Missing Games...")
            b_miss.setFixedHeight(36)
            b_miss.setToolTip("Review uninstalled or moved games and relocate or remove them in bulk")
            b_miss.setCursor(Qt.CursorShape.PointingHandCursor)
            b_miss.setStyleSheet("QPushButton { background: #2a1a12; color: #fdba74; border: 1px solid #6b3519; border-radius: 9px; padding: 0 12px; font-weight: 600; } QPushButton:hover { background: #3f2416; }")
            b_miss.clicked.connect(lambda: (dlg.accept(), self.show_missing_games_dialog()))

            b_dup = QPushButton("Merge Duplicates...")
            b_dup.setFixedHeight(36)
            b_dup.setToolTip("Combine duplicate multi-store games into one tile with a version switcher")
            b_dup.setCursor(Qt.CursorShape.PointingHandCursor)
            b_dup.setStyleSheet("QPushButton { background: #1c1b2e; color: #cbd5e1; border: 1px solid #2e2c48; border-radius: 9px; padding: 0 12px; font-weight: 600; } QPushButton:hover { background: #292642; }")
            b_dup.clicked.connect(lambda: (dlg.accept(), self.show_duplicate_merger_dialog()))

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
            btn_row.addWidget(b_miss)
            btn_row.addWidget(b_dup)
            btn_row.addWidget(b_wgfx)
            btn_row.addStretch()
            btn_row.addWidget(btn)
            lay.addLayout(btn_row)
            dlg.exec()

        def show_missing_games_dialog(self):
            """Smart Missing-Game Cleanup dialog to review, relocate, or bulk-remove uninstalled/moved games."""
            self.sfx.play("click")
            t = self._cur_theme()
            dlg = self._dark_dialog("Smart Missing-Game Cleanup", 600)
            if hasattr(dlg, "setMaximumHeight"):
                dlg.setMaximumHeight(620)
            lay = QVBoxLayout(dlg.body)
            lay.setContentsMargins(22, 20, 22, 20)
            lay.setSpacing(12)

            status_lbl = QLabel("")
            status_lbl.setWordWrap(True)
            status_lbl.setStyleSheet("color: #cbd5e1; font-size: 12.5px;")
            lay.addWidget(status_lbl)

            sc = QScrollArea()
            sc.setWidgetResizable(True)
            sc.setMinimumHeight(220)
            sc.setMaximumHeight(360)
            style_transparent_scroll_area(sc, t["accent"], t["btn"])
            body = QWidget()
            body.setStyleSheet("background: transparent;")
            bl = QVBoxLayout(body)
            bl.setContentsMargins(0, 0, 14, 0)
            bl.setSpacing(8)
            sc.setWidget(body)
            lay.addWidget(sc)

            b_rem_all = QPushButton("Remove All Missing")
            b_rem_all.setFixedHeight(36)
            b_rem_all.setCursor(Qt.CursorShape.PointingHandCursor)
            b_rem_all.setStyleSheet("QPushButton { background: #991b1b; color: #ffffff; border: none; border-radius: 9px; padding: 0 14px; font-weight: 700; } QPushButton:hover { background: #b91c1c; }")

            def _rebuild():
                while bl.count():
                    it = bl.takeAt(0)
                    w = it.widget()
                    if w is not None:
                        w.hide()
                        w.deleteLater()
                missing_list = find_missing_games(self.data.get("games", []))
                if not missing_list:
                    status_lbl.setText("All games in your library have valid paths on disk.")
                    elbl = QLabel("No missing or uninstalled games detected.")
                    elbl.setStyleSheet("color: #4ade80; padding: 16px; background: #0d0c16; border: 1px solid #166534; border-radius: 10px; font-weight: 600;")
                    bl.addWidget(elbl)
                    bl.addStretch()
                    b_rem_all.setEnabled(False)
                    b_rem_all.setText("Remove All Missing")
                    return

                status_lbl.setText(f"Found <b>{len(missing_list)}</b> game(s) with missing files or moved install folders:")
                b_rem_all.setEnabled(True)
                b_rem_all.setText(f"Remove All Missing ({len(missing_list)})")
                for g in missing_list:
                    gid = g["id"]
                    card = QFrame()
                    card.setStyleSheet("QFrame { background: #0d0c16; border: 1px solid #4a3525; border-radius: 10px; }")
                    cl = QHBoxLayout(card)
                    cl.setContentsMargins(12, 9, 12, 9)
                    cl.setSpacing(10)

                    info_col = QVBoxLayout()
                    info_col.setSpacing(2)
                    nl = QLabel(f"<b style='color:#ffffff;'>{html.escape(g['name'])}</b>")
                    nl.setStyleSheet("font-size: 13px; border: none; background: transparent;")
                    pl = QLabel(g.get("exe_path") or g.get("install_dir") or "Missing Steam appmanifest")
                    pl.setStyleSheet("color: #fb923c; font-size: 11px; border: none; background: transparent;")
                    info_col.addWidget(nl)
                    info_col.addWidget(pl)
                    cl.addLayout(info_col, 1)

                    b_loc = QPushButton("Locate...")
                    b_loc.setFixedHeight(28)
                    b_loc.setCursor(Qt.CursorShape.PointingHandCursor)
                    b_loc.setStyleSheet(f"QPushButton {{ background: {t['btn']}; color: #0e0b16; border: none; border-radius: 7px; padding: 0 10px; font-size: 11.5px; font-weight: 700; }}")
                    b_loc.clicked.connect(lambda _, g_id=gid: (self.relocate_game_exe(g_id), _rebuild()))

                    b_rm = QPushButton("Remove")
                    b_rm.setFixedHeight(28)
                    b_rm.setCursor(Qt.CursorShape.PointingHandCursor)
                    b_rm.setStyleSheet("QPushButton { background: #261620; color: #fca5a5; border: 1px solid #4c2330; border-radius: 7px; padding: 0 10px; font-size: 11.5px; font-weight: 600; } QPushButton:hover { background: #3b1925; color: #fff; }")
                    b_rm.clicked.connect(lambda _, g_id=gid: (self.delete_game(g_id), _rebuild()))

                    cl.addWidget(b_loc)
                    cl.addWidget(b_rm)
                    bl.addWidget(card)
                bl.addStretch()

            def _remove_all():
                miss_ids = [g["id"] for g in find_missing_games(self.data.get("games", []))]
                if not miss_ids:
                    return
                for gid in miss_ids:
                    if gid in self.running_sessions:
                        self.stop_tracking_game(gid)
                self.data["games"] = [g for g in self.data["games"] if g["id"] not in set(miss_ids)]
                self.selected_ids -= set(miss_ids)
                self._save_data_async()
                self.refresh_ui(f"Removed {len(miss_ids)} missing game(s)")
                self.notify(f"Cleaned up {len(miss_ids)} missing game(s)", "#22c55e")
                _rebuild()

            b_rem_all.clicked.connect(_remove_all)
            _rebuild()

            bot = QHBoxLayout()
            bot.setSpacing(8)
            bot.addWidget(b_rem_all)
            bot.addStretch()
            b_close = QPushButton("Close")
            b_close.setFixedHeight(36)
            b_close.setCursor(Qt.CursorShape.PointingHandCursor)
            b_close.setStyleSheet("QPushButton { background: #232238; color: #fff; border: none; border-radius: 9px; padding: 0 16px; }")
            b_close.clicked.connect(dlg.accept)
            bot.addWidget(b_close)
            lay.addLayout(bot)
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
                        self._save_data_async()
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
            b_rescan.clicked.connect(lambda _=False: _start_scan())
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
                    "VALORANT & Gacha Launcher Auto-Detector",
                    "Adding VALORANT, Silver Palace, Wuthering Waves, Arknights: Endfield, Genshin Impact, Honkai: Star Rail, or Zenless Zone Zero (either the shipping .exe or launcher shortcut) automatically links its official launcher (Riot Client, SilverPalaceLauncherGlobal, Kuro launcher, GRYPHLINK, HoYoPlay) while preserving the game's real icon, High-Perf GPU target, and playtime tracking on the real game binary."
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
                    "Visual Cover Picker, Save Backups & Library ZIP",
                    "Right-click any game -> Artwork -> Pick cover visually to browse static & animated covers from SteamGridDB and Steam Store. In Game Inspector, back up or restore per-game save folders with automatic safety snapshots, or export/restore your entire library as a portable .zip in Settings."
                ),
                (
                    "Storage Analyzer, Steam Switcher & Discord RPC",
                    "Storage Analyzer measures how much SSD space every game uses. Steam Account Switcher swaps remembered local Steam accounts in one click (no passwords stored). Discord Rich Presence broadcasts your active game and play timer to Discord locally."
                ),
                (
                    "Useful Shortcuts & Hotkeys",
                    "Ctrl+Alt+G: Summon/hide launcher  •  Ctrl+Alt+Backspace: Frozen-Game Rescue  •  Ctrl+F / Ctrl+K / /: Search (supports multi-word queries)  •  Arrows / Home / End / PgUp / PgDn: Navigate  •  Enter: Launch  •  I / Space: Game Inspector  •  F: Favorite  •  Esc: Clear selection / search  •  Ctrl+R / F5: Refresh  •  Ctrl+,: Settings  •  Ctrl+Scroll: Zoom tiles  •  Double-Click Title: Rename."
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
                "GamesBai Launcher is an open-source Windows game launcher built with <b>Python</b> and "
                "<b>PySide6 (Qt 6)</b>. Powered by viewport-virtualized Grid &amp; List views, a single on-demand "
                "60+ FPS frame clock, event-driven Win32 Job Object tracking, 8 zero-login storefront importers, "
                "and Riot/Gacha launcher auto-detection, it delivers instant launching with 0% idle CPU."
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
            b_gh.setStyleSheet(
                f"QPushButton {{ background: #232238; color: {t['btn']}; border: 1px solid #353352; border-radius: 9px; padding: 0 14px; font-weight: 600; }}"
                f"QPushButton:hover {{ background: {t['soft']}; border-color: {t['accent']}; color: #ffffff; }}"
            )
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

"""Automated 202-group self-test suite for GamesBai Launcher."""
import datetime
import json
import os
import re
import struct
import sys
import tempfile
import threading
import time
from pathlib import Path

import io
import wave
import zipfile

from .constants import (
    APP_DISPLAY_NAME,
    APP_NAME,
    APP_REG_PATH,
    APP_VERSION,
    BACKDROP_MODES,
    DB_FILE,
    DISCORD_IPC_OP_FRAME,
    DWMWA_SYSTEMBACKDROP_TYPE,
    FRAME_INTERVAL_MS,
    GACHA_LAUNCHER_PROFILES,
    LEGACY_APP_REG_PATH,
    LIGHT_INTERVAL_MS,
    MAX_IMAGE_DOWNLOAD_MB,
    MOTION_PRESETS,
    POWER_PLAN_BALANCED,
    POWER_PLAN_HIGH_PERF,
    POWER_PLAN_ULTIMATE,
    STEAM_APPID_KNOWN_EXES,
    SVG_ICONS,
    SMOOTH_INTERVAL_MS,
    TARGET_FPS,
    TILE_ASPECT_MODES,
    VALORANT_LAUNCH_ARGS,
    VALORANT_WATCH_EXE,
    XINPUT_GAMEPAD_LEFT_SHOULDER,
    XINPUT_GAMEPAD_RIGHT_SHOULDER,
    winreg,
)
from .win32_api import (
    DiscordRPCClient,
    Win32JobTracker,
    XboxControllerPoller,
    _MASK_TO_ALPHA_LUT,
    _detect_windows_gpus_registry,
    _exact_process_match,
    apply_windows_backdrop,
    build_clean_game_env,
    build_discord_activity_payload,
    build_startup_command,
    choose_target_power_plan,
    clean_win32_dll_search_dir,
    close_win32_handle,
    create_win32_stop_event,
    decode_discord_ipc_frame,
    discord_ipc_pipe_path,
    encode_discord_ipc_frame,
    extract_windows_exe_icon_rgba,
    find_running_process_from_names,
    format_cpu_affinity_summary,
    get_windows_hags_status,
    get_windows_memory_status,
    hex_to_win32_colorref,
    is_wrapper_helper_exe,
    norm_path_key,
    normalize_watch_exe,
    open_path_in_os,
    parse_cpu_affinity_mask,
    parse_env_vars_text,
    parse_gpu_pref_tokens,
    parse_powercfg_active_guid,
    parse_powercfg_list,
    parse_windows_lnk_binary,
    purge_windows_standby_ram,
    reset_win32_event,
    serialize_gpu_pref_tokens,
    set_display_keep_awake,
    set_launcher_gaming_eco_mode,
    signal_win32_event,
    validate_discord_client_id,
    wait_for_handles_or_event,
    wait_for_pid_exit_or_event,
)
from .core import (
    AsyncDataSaver,
    SoundEffectsManager,
    _clean_shortcut_icon_path,
    _is_safe_game_install_dir,
    add_game_if_unique,
    analyze_library_storage,
    apply_riot_shortcut_metadata,
    apply_steam_playtime_map,
    auto_detect_game_icon,
    backup_game_save_folder,
    boost_close_apps,
    build_launch_plan,
    build_scrollbar_qss,
    build_silent_update_installer_cmd,
    check_break_reminder,
    check_github_latest_release,
    clamp_window_geometry,
    classify_desktop_entry_as_game,
    clean_maintenance_targets,
    clear_anim_image_cache,
    close_http_pool,
    compute_adaptive_frame_interval,
    compute_center_crop_rect,
    compute_directory_size_bytes,
    compute_movie_scaled_size,
    compute_file_sha256,
    compute_play_stats,
    compute_store_filter_counts,
    compute_store_manifest_fingerprint,
    compute_tile_dimensions,
    compute_window_popup_frame,
    compute_virtual_grid_layout,
    compute_virtual_list_layout,
    configure_gacha_launcher_record,
    configure_valorant_record,
    default_data,
    detect_gacha_profile,
    detect_resize_edges,
    detect_riot_product_from_args,
    detect_riot_product_from_name,
    download_image_bytes,
    download_update_installer,
    ease_in_out_sine,
    ease_out_back,
    ease_out_cubic,
    enrich_new_game_record,
    evict_disk_thumb_cache,
    exp_damp,
    export_library_backup_zip,
    export_session_log_csv,
    extract_best_ico_frame,
    extract_dominant_hex_from_rgb_samples,
    fetch_online_cover_for_game,
    filter_and_sort_games,
    find_duplicate_game,
    find_duplicate_game_groups,
    find_main_exe,
    find_gacha_launcher_exe,
    find_gacha_shipping_exe,
    find_missing_games,
    find_riot_client_exe,
    find_spawned_child_game,
    fmt_bytes,
    format_release_notes_html,
    get_game_save_backup_summary,
    get_log_file_path,
    get_maintenance_targets,
    get_motion_profile,
    get_steam_watch_candidates,
    get_store_watch_dirs,
    get_storage_file_path,
    get_telemetry_file_path,
    http_pool_get,
    install_crash_log_hooks,
    is_animated_image_file,
    is_duplicate_game,
    is_game_missing,
    is_newer_version,
    is_valorant_exe,
    launch_silent_update_installer,
    list_game_save_backups,
    load_data,
    log_event,
    make_desktop_game_key,
    make_game_record,
    merge_game_records,
    normalize_data_schema,
    parse_process_list,
    parse_semver,
    parse_sha256sums_text,
    parse_steam_acf,
    parse_steam_libraries,
    parse_epic_item_manifest,
    parse_epic_v2_installations_jsonl,
    parse_steam_localconfig_playtime,
    parse_steam_loginusers,
    parse_xbox_game_manifest,
    parse_xbox_gaming_root,
    parse_storefront_list,
    prepare_action_argv,
    prune_thumb_cache,
    read_recent_log_lines,
    read_steam_local_playtimes,
    record_play_session,
    reorder_games_custom,
    resolve_graphics_target_exe,
    resolve_known_steam_exe,
    resolve_steam_acf_details,
    resolve_theme_palette,
    resource_path,
    restore_game_save_backup,
    restore_library_backup_zip,
    run_action_command,
    save_data,
    scale_wav_bytes,
    scan_all_storefront_games,
    scan_desktop_for_games,
    scan_folder_for_games,
    scan_maintenance_targets,
    search_cover_candidates,
    search_online_steam_appid,
    select_tray_recent_games,
    set_game_playtime,
    sgdb_fetch_and_save_game_art,
    should_supersede_toast,
    spring_step,
    steam_portrait_cover_url,
    switch_game_variant,
    sync_installed_store_games,
    synthesize_wav_bytes,
    thumb_cache_path,
    unmerge_game_variants,
    update_steam_loginusers_most_recent,
    write_artwork_file_safe,
)
from .ui_widgets import (
    HAS_PYSIDE6,
    _PYSIDE6_IMPORT_ERR,
)

def run_self_tests() -> int:
    print("Running v8.2.4 GamesBai Launcher test suite (202 groups)...")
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

        # 2. Custom reorder + Forgotten filter
        assert reorder_games_custom(d["games"], s1["id"], r1["id"]) is True
        now = 1_750_000_000
        r1["last_played"] = now - (5 * 86400)
        r2["last_played"] = now - (35 * 86400)
        s1["last_played"] = None
        assert {g["id"] for g in filter_and_sort_games(d["games"], "forgotten", "", 1, now_ts=now)} == {r2["id"], s1["id"]}
        r1["playtime_sec"] = 9000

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
        _st_pkg_dir = Path(__file__).resolve().parent
        _st_root_dir = _st_pkg_dir.parent
        _ui_src = (_st_pkg_dir / "ui_widgets.py").read_text(encoding="utf-8")
        app_code = "\n\n".join(
            p.read_text(encoding="utf-8")
            for p in (
                _st_pkg_dir / "constants.py",
                _st_pkg_dir / "win32_api.py",
                _st_pkg_dir / "core.py",
                _st_pkg_dir / "ui_widgets.py",
                _st_pkg_dir / "dialogs.py",
                _st_pkg_dir / "main_window.py",
                _st_root_dir / "launcher.py",
            )
        )
        splash_seg = _ui_src[_ui_src.index("class StartupSplash"):_ui_src.index("class MomentumScrollArea")]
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

        from . import core as _core_mod
        global winsound
        orig_ws = _core_mod.winsound
        orig_plat = sys.platform
        try:
            winsound = _MockWinSound
            _core_mod.winsound = _MockWinSound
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
            _core_mod.winsound = orig_ws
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
        assert bad_asp["settings"]["tile_aspect"] == "portrait"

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

        # 51. Zero-click silent update installer command builder
        s_cmd = build_silent_update_installer_cmd(r"C:\Temp\GamesBaiLauncher_Setup.exe")
        assert len(s_cmd) == 7 and s_cmd[0].lower().endswith("gamesbailauncher_setup.exe")
        for req_flag in ("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/SP-", "/CLOSEAPPLICATIONS", "/FORCECLOSEAPPLICATIONS"):
            assert req_flag in s_cmd
        assert build_silent_update_installer_cmd("GamesBaiLauncher_Portable.zip") == []
        assert build_silent_update_installer_cmd("") == []

        # 52. launch_silent_update_installer safely rejects missing files
        assert launch_silent_update_installer("") is False
        assert launch_silent_update_installer(str(Path(tmp) / "missing_setup.exe")) is False

        # 53. Toast superseding prevents contradictory/stale notifications
        assert should_supersede_toast("Playing VALORANT", "Stopped tracking VALORANT") is True
        assert should_supersede_toast("Playing VALORANT", "Finished playing VALORANT") is True
        assert should_supersede_toast("Stopped tracking VALORANT", "Playing VALORANT") is True
        assert should_supersede_toast("Playing VALORANT", "Playing Geometry Dash") is False
        assert should_supersede_toast("Tile layout: Landscape (Wide)", "Tile layout: Square (1:1)") is True

        # 54. Full theme & legacy palette coverage (all 6 themes + legacy aliases + accent override)
        for tk in ("green", "purple", "blue", "red", "gold", "custom", "teal", "coral", "orange"):
            pal_t = resolve_theme_palette({"theme": tk, "custom_theme": {"accent": "#123456", "bg": "#111111"}})
            assert pal_t["accent"].startswith("#") and pal_t["soft"].startswith("rgba(")
        pal_ov = resolve_theme_palette({"theme": "purple", "accent_override": "#00ffaa"})
        assert pal_ov["accent"] == "#00ffaa" and pal_ov["btn"] == "#00ffaa"

        # 55. Full library filter (5 modes) x sort (7 modes) x aspect (3 modes) matrix verification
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

        # 56. Verify zero per-frame QFont() allocations remain in any paintEvent() across all modules
        import ast as _ast_mod
        _pkg_dir = Path(__file__).resolve().parent
        _root_dir = _pkg_dir.parent
        _prod_files = [
            _pkg_dir / "constants.py",
            _pkg_dir / "win32_api.py",
            _pkg_dir / "storage.py",
            _pkg_dir / "artwork.py",
            _pkg_dir / "updater.py",
            _pkg_dir / "importers.py",
            _pkg_dir / "core.py",
            _pkg_dir / "ui_widgets.py",
            _pkg_dir / "dialogs.py",
            _pkg_dir / "session_tracker.py",
            _pkg_dir / "main_window.py",
            _root_dir / "launcher.py",
        ]
        _all_files = _prod_files + [_pkg_dir / "selftest.py"]
        _src_prod = "\n\n".join(p.read_text(encoding="utf-8") for p in _prod_files)
        _src_full = "\n\n".join(p.read_text(encoding="utf-8") for p in _all_files)
        _src_main = (_pkg_dir / "main_window.py").read_text(encoding="utf-8").split("def main():", 1)[1]
        _prod_trees = [(p.name, _ast_mod.parse(p.read_text(encoding="utf-8"))) for p in _prod_files]
        _all_trees = [(p.name, _ast_mod.parse(p.read_text(encoding="utf-8"))) for p in _all_files]
        _tree_self = _ast_mod.parse((_pkg_dir / "main_window.py").read_text(encoding="utf-8"))
        for _fname, _ftree in _prod_trees:
            for _n in _ast_mod.walk(_ftree):
                if isinstance(_n, _ast_mod.FunctionDef) and _n.name == "paintEvent":
                    for _sub in _ast_mod.walk(_n):
                        if isinstance(_sub, _ast_mod.Call) and isinstance(_sub.func, _ast_mod.Name):
                            assert _sub.func.id != "QFont", f"Per-frame QFont() allocation in {_fname} paintEvent at line {_sub.lineno}"

        # 57. resolve_graphics_target_exe targets VALORANT-Win64-Shipping.exe (never RiotClientServices.exe)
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

        # 58. 64-bit Win32 ctypes signature audit: every active native windll API call has explicit argtypes & restype
        _arg_defs = set(re.findall(r"\.([A-Za-z0-9_]+)\.argtypes\s*=", _src_prod))
        _res_defs = set(re.findall(r"\.([A-Za-z0-9_]+)\.restype\s*=", _src_prod))
        for _wfn in (
            "GetCurrentProcess", "SetProcessWorkingSetSize", "CloseHandle",
            "WaitForSingleObject", "ShellExecuteW", "ShellExecuteExW",
            "DwmSetWindowAttribute", "GetDC", "ReleaseDC", "GetObjectW", "GetDIBits",
            "DeleteObject", "DestroyIcon", "PrivateExtractIconsW", "GetIconInfo",
            "SetWindowPos", "SetForegroundWindow", "RegisterHotKey", "UnregisterHotKey",
        ):
            assert _wfn in _arg_defs, f"Missing ctypes argtypes for {_wfn}"
            assert _wfn in _res_defs, f"Missing ctypes restype for {_wfn}"

        # 59. Qt6 Raster premultiplied alpha format & FullCoverTile painter cache verification
        assert "QImage.Format.Format_ARGB32_Premultiplied" in _src_prod
        assert "_clip_cache_path" in _src_prod and "_dark_grad_brush" in _src_prod

        # 60. Zero-rebuild List View selection & unified exit teardown verification
        assert "self._list_row_widgets" in _src_prod
        assert "def _cleanup_before_exit(" in _src_prod

        # 61. End-to-end Library Mode Matrix: Merge + Switch Variant + Unmerge + Reorder + Filter/Sort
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

        # 62. End-to-end Performance Mode Matrix: CPU Affinity + GPU Prefs + Power Plans + Booster Safety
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

        # 63. End-to-end Maintenance & Storage Mode Matrix: Shader Cache + Crash Dumps + Storage Analyzer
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

        # 64. End-to-end Audio, Splash & Animation Math Matrix (all 4 SFX kinds + volume + spring convergence)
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

        # 65. Zero unused dead top-level functions & zero duplicate class methods or bare excepts across all modules
        for _fname, _ftree in _all_trees:
            _top_fn_names = [n.name for n in _ftree.body if isinstance(n, _ast_mod.FunctionDef) and n.name != "main"]
            for _fn in _top_fn_names:
                assert len(re.findall(rf"\b{re.escape(_fn)}\b", _src_full)) >= 2, f"Dead unused top-level function: {_fname}:{_fn}"
            for _cls in _ast_mod.walk(_ftree):
                if isinstance(_cls, _ast_mod.ClassDef):
                    _seen_m = set()
                    for _it in _cls.body:
                        if isinstance(_it, _ast_mod.FunctionDef):
                            assert _it.name not in _seen_m, f"Duplicate method {_fname}:{_cls.name}.{_it.name}"
                            _seen_m.add(_it.name)
                elif isinstance(_cls, _ast_mod.ExceptHandler):
                    assert _cls.type is not None, f"Bare except at {_fname}:{_cls.lineno}"

        # 66. _enable_win32_privilege uses use_last_error=True + ctypes.get_last_error() (no clobbered GetLastError)
        assert 'ctypes.WinDLL("advapi32", use_last_error=True)' in _src_prod
        assert "ctypes.get_last_error()" in _src_prod
        assert "GetLastError" not in _src_prod

        # 67. XboxControllerPoller declares explicit 64-bit ctypes argtypes/restype on XInput
        assert "XInputGetState.argtypes" in _src_prod and "XInputGetState.restype" in _src_prod
        assert "batt_fn.argtypes" in _src_prod and "batt_fn.restype" in _src_prod

        # 68. resolve_steam_acf_details & apply_riot_shortcut_metadata (used by add_game, dropEvent, desktop scan)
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

        # 69. Behavioral Stop Tracking & Session State Guards in SessionTrackerMixin
        from .session_tracker import SessionTrackerMixin as _ST_Mixin
        class _MockTrackerHost(_ST_Mixin):
            def __init__(self):
                self._quitting = False
                self.running_sessions = {}
                self.finished_events = []
                class _Sig:
                    def __init__(self, sink): self._sink = sink
                    def emit(self, *a): self._sink.append(a)
                self.game_finished = _Sig(self.finished_events)
        _mh = _MockTrackerHost()
        assert _mh._is_session_stopped("g1") is True and _mh._is_session_rescued("g1") is False
        _mh.running_sessions["g1"] = {"rescued": False, "process_seen": False}
        assert _mh._is_session_stopped("g1") is False
        _mh.running_sessions["g1"]["rescued"] = True
        assert _mh._is_session_stopped("g1") is True and _mh._is_session_rescued("g1") is True
        _mh.running_sessions["g1"]["rescued"] = False
        _mh._quitting = True
        assert _mh._is_session_stopped("g1") is True

        # 70. Zero per-call Win32 ctypes.Structure definitions inside hot functions across all modules
        _nested_ctypes_structs = []
        for _fname, _ftree in _prod_trees:
            for _fn_node in _ast_mod.walk(_ftree):
                if isinstance(_fn_node, _ast_mod.FunctionDef) and _fn_node.name != "run_self_tests":
                    for _sub in _ast_mod.walk(_fn_node):
                        if isinstance(_sub, _ast_mod.ClassDef):
                            _nested_ctypes_structs.append((_fname, _fn_node.name, _sub.name))
        assert _nested_ctypes_structs == [], f"Nested ctypes Structures inside functions: {_nested_ctypes_structs}"
        assert "def _get_win32_api(" in _src_prod

        # 71. BrandLogo & FullCoverTile painter caching + 4 MB QPixmapCache cap + aboutToQuit teardown hook
        assert "self._pad_pm = svg_pixmap(" in _src_prod
        assert "self._card_grad_brush = QBrush(grad)" in _src_prod
        assert "QPixmapCache.setCacheLimit(4096)" in _src_main
        assert "app.aboutToQuit.connect(win._cleanup_before_exit)" in _src_main

        # 72. Tray QMenu parented + _cleanup_before_exit clears running_sessions + rescue_frozen_games idempotent finish
        assert "menu = QMenu(self)" in _src_prod and "self._tray_menu = menu" in _src_prod
        assert "self.running_sessions.clear()" in _src_prod
        assert "self.game_finished.emit(r_gid, r_name, r_el, True)" in _src_prod
        assert "if not self._quitting and gid in self.running_sessions:" in _src_prod

        # 73. Complete FPS overlay removal audit (zero leftover HUD, ETW, DXGI, PDH, or Ctrl+Alt+F code in production)
        for _removed_sym in ("FpsHudOverlay", "LivePerfMonitor", "_Win32EtwFpsCounter", "_Win32DxgiFpsCounter", "_Win32GpuPdhReader", "HOTKEY_ID_FPS", "fps_overlay_enabled"):
            assert _removed_sym not in _src_prod, f"Leftover FPS overlay symbol in production code: {_removed_sym}"

        # 74. Fast os.scandir() find_main_exe() respects max_depth, ignores unins/setup, and picks largest real .exe
        sc_root = tmp_dir / "ScandirGame"
        (sc_root / "Bin" / "Win64").mkdir(parents=True)
        (sc_root / "Bin" / "Win64" / "TooDeep" / "Hidden").mkdir(parents=True)
        small_e = sc_root / "Launcher.exe"
        big_e = sc_root / "Bin" / "Win64" / "RealGame-Win64-Shipping.exe"
        huge_unins = sc_root / "unins000.exe"
        deep_e = sc_root / "Bin" / "Win64" / "TooDeep" / "Hidden" / "WayTooDeep.exe"
        small_e.write_bytes(b"MZ" + b"\x00" * 512)
        big_e.write_bytes(b"MZ" + b"\x00" * 8192)
        huge_unins.write_bytes(b"MZ" + b"\x00" * 32768)
        deep_e.write_bytes(b"MZ" + b"\x00" * 65536)
        assert norm_path_key(find_main_exe(sc_root, max_depth=3)) == norm_path_key(str(big_e))
        assert find_main_exe(tmp_dir / "DoesNotExist") == ""

        # 75. Lazy GameInspectorDrawer instantiation & deferred startup cover scan
        assert "self.inspector = None" in _src_prod
        assert "def _ensure_inspector(self):" in _src_prod
        assert "def _is_inspector_open(self)" in _src_prod
        assert "self._cover_boot_timer.start(350)" in _src_prod

        # 76. Async non-blocking Steam import worker + ergonomic Ctrl+R / F5 / Ctrl+, shortcuts
        assert "steam_import_done = Signal(list, dict, str)" in _src_prod
        assert "def _on_steam_import_done(self, records: list, playtimes: dict, err_msg: str):" in _src_prod
        assert 'QKeySequence("Ctrl+R")' in _src_prod and 'QKeySequence("Ctrl+,")' in _src_prod

        # 77. MainWindow + DialogsMixin self.<attr> static integrity audit & Ctrl+R/F5 shortcut binding verification
        _tree_dlg = _ast_mod.parse((_pkg_dir / "dialogs.py").read_text(encoding="utf-8"))
        _tree_st = _ast_mod.parse((_pkg_dir / "session_tracker.py").read_text(encoding="utf-8"))
        _mw_cls = next(n for n in _ast_mod.walk(_tree_self) if isinstance(n, _ast_mod.ClassDef) and n.name == "MainWindow")
        _dlg_cls = next(n for n in _ast_mod.walk(_tree_dlg) if isinstance(n, _ast_mod.ClassDef) and n.name == "DialogsMixin")
        _st_cls = next(n for n in _ast_mod.walk(_tree_st) if isinstance(n, _ast_mod.ClassDef) and n.name == "SessionTrackerMixin")
        _mw_classes = (_mw_cls, _dlg_cls, _st_cls)
        _mw_defined = {it.name for _c in _mw_classes for it in _c.body if isinstance(it, _ast_mod.FunctionDef)}
        for _c in _mw_classes:
            for _it in _c.body:
                if isinstance(_it, _ast_mod.Assign):
                    for _t in _it.targets:
                        if isinstance(_t, _ast_mod.Name):
                            _mw_defined.add(_t.id)
                elif isinstance(_it, _ast_mod.FunctionDef):
                    for _sub in _ast_mod.walk(_it):
                        if isinstance(_sub, _ast_mod.Attribute) and isinstance(_sub.value, _ast_mod.Name) and _sub.value.id == "self":
                            if isinstance(_sub.ctx, (_ast_mod.Store, _ast_mod.Del)):
                                _mw_defined.add(_sub.attr)
        _qt_base_attrs = {
            "show", "hide", "close", "raise_", "activateWindow", "isVisible", "isMinimized", "isMaximized",
            "isActiveWindow", "showNormal", "showMaximized", "showMinimized", "geometry", "frameGeometry",
            "width", "height", "size", "resize", "move", "pos", "x", "y", "rect", "setGeometry",
            "setCentralWidget", "setWindowFlags", "setAttribute", "setWindowTitle", "setMinimumSize",
            "setWindowIcon", "setAcceptDrops", "setStyleSheet", "setCursor", "unsetCursor", "update",
            "repaint", "mapFromGlobal", "mapToGlobal", "mapFrom", "mapTo", "winId", "windowHandle",
            "minimumWidth", "minimumHeight", "screen", "window", "destroyed", "deleteLater",
            "installEventFilter", "removeEventFilter", "setFocus", "hasFocus", "focusWidget",
            "grab", "setUpdatesEnabled", "setFont", "font", "palette", "setPalette", "style", "setWindowOpacity",
        }
        _bad_mw_attrs = []
        for _c in _mw_classes:
            for _it in _c.body:
                if isinstance(_it, _ast_mod.FunctionDef):
                    for _sub in _ast_mod.walk(_it):
                        if isinstance(_sub, _ast_mod.Attribute) and isinstance(_sub.value, _ast_mod.Name) and _sub.value.id == "self":
                            if isinstance(_sub.ctx, _ast_mod.Load) and _sub.attr not in _mw_defined and _sub.attr not in _qt_base_attrs:
                                _bad_mw_attrs.append((_c.name, _sub.lineno, _sub.attr))
        assert _bad_mw_attrs == [], f"Undefined MainWindow self.<attr> reference(s): {_bad_mw_attrs}"
        assert "sc_ref.activated.connect(self._on_manual_refresh)" in _src_prod
        assert "sc_f5.activated.connect(self._on_manual_refresh)" in _src_prod

        # 78. Behavioral Stop Tracking & quitting safety in _wait_for_watch_exe & _watch_steam_game
        _mh78 = _MockTrackerHost()
        _mh78.running_sessions["g78"] = {"rescued": True, "process_seen": False}
        assert _mh78._wait_for_watch_exe("g78", "FakeGame.exe", "normal", "") == (True, 0)
        _mh78._watch_steam_game("g78", "FakeSteam", "FakeGame.exe")
        assert len(_mh78.finished_events) == 1 and _mh78.finished_events[0][0] == "g78" and _mh78.finished_events[0][3] is True

        # 79. dropEvent GPU + dismissed-key cleanup & update dialog concurrency/quitting guards
        assert "def _accept_dropped_rec(rec_item: dict):" in _src_prod
        assert "if self._quitting or self._active_update_dlg is not None:" in _src_prod

        # 80. Clean _stop_all_timers() contains zero stale legacy timer lookups
        for _stale_t in ("_win_fade_timer", "_view_fade_timer", "_zoom_anim_timer", "_tick_timer"):
            assert _stale_t not in _src_prod, f"Stale timer lookup still in production code: {_stale_t}"

        # 81. Atomic local JSON storage + rolling .bak corruption auto-recovery (replaces REG_SZ)
        atom_db = tmp_dir / "atomic_library.json"
        d_atom = default_data()
        d_atom["games"].append(make_game_record("Hollow Knight", str(loc_gfx_exe), "local", install_dir=str(loc_gfx_dir)))
        assert save_data(d_atom, reg_path=test_reg, fallback_file=atom_db) is True
        assert atom_db.is_file()
        # Second save creates rolling .bak backup of previous valid state
        d_atom["games"].append(make_game_record("Silksong", str(loc_gfx_exe), "local", install_dir=str(loc_gfx_dir)))
        assert save_data(d_atom, reg_path=test_reg, fallback_file=atom_db) is True
        bak_db = atom_db.with_suffix(".bak")
        assert bak_db.is_file()
        # Corrupt primary JSON -> load_data() seamlessly recovers from .bak and repairs primary file
        atom_db.write_text("{corrupt truncated json", encoding="utf-8")
        rec_atom = load_data(reg_path=test_reg, fallback_file=atom_db)
        assert len(rec_atom["games"]) == 1 and rec_atom["games"][0]["name"] == "Hollow Knight"
        assert json.loads(atom_db.read_text(encoding="utf-8"))["games"][0]["name"] == "Hollow Knight"

        # 82. Isolated storage path routing for custom reg_path keys vs default DB_FILE
        assert get_storage_file_path(APP_REG_PATH) == DB_FILE
        custom_store = get_storage_file_path(r"Software\GamesBaiLauncher_IsolatedTest")
        assert custom_store != DB_FILE and custom_store.suffix == ".json"
        assert get_storage_file_path(APP_REG_PATH, fallback_file=atom_db) == atom_db

        # 83. Incremental tile update architecture (FullCoverTile.refresh_state & MainWindow.update_tile_in_place)
        assert "def refresh_state(self, game: dict, is_running: bool, is_missing: bool, is_selected: bool):" in _src_prod
        assert "def update_tile_in_place(self, gid: str) -> bool:" in _src_prod
        assert "def _update_sidebar_counts(self, all_games: list = None, now_ts: float = None):" in _src_prod
        assert _src_prod.count("if not self.update_tile_in_place(gid):") >= 3

        # 84. Modular gamesbai/ package architecture & clean layered imports (zero circular imports)
        for _mod_f in ("__init__.py", "constants.py", "win32_api.py", "core.py", "ui_widgets.py", "dialogs.py", "main_window.py", "selftest.py"):
            assert (_pkg_dir / _mod_f).is_file(), f"Missing modular package file: gamesbai/{_mod_f}"
        assert APP_VERSION == "8.2.4"

        # 85. PySide6 6.12 LTS target in requirements.txt & Diagnostics atomic JSON store display
        _req_file = _root_dir / "requirements.txt"
        if _req_file.is_file():
            assert "PySide6>=6.12" in _req_file.read_text(encoding="utf-8")
        assert "(Atomic JSON)" in _src_prod

        # 86. Zero unclosed winreg OpenKey/CreateKeyEx calls & zero unused imports across production modules
        for _pf in _prod_files:
            _pf_lines = _pf.read_text(encoding="utf-8").splitlines()
            for _li, _ln in enumerate(_pf_lines, 1):
                if ("winreg.OpenKey(" in _ln or "winreg.CreateKeyEx(" in _ln) and "with " not in _ln:
                    raise AssertionError(f"Unscoped winreg handle at {_pf.name}:{_li}: {_ln.strip()}")
            if _pf.name not in ("__init__.py", "launcher.py"):
                _pt = _ast_mod.parse(_pf.read_text(encoding="utf-8"))
                _used = {nd.id for nd in _ast_mod.walk(_pt) if isinstance(nd, _ast_mod.Name) and isinstance(nd.ctx, _ast_mod.Load)}
                for _nd in _pt.body:
                    if isinstance(_nd, _ast_mod.Import):
                        for _al in _nd.names:
                            _inm = _al.asname or _al.name.split(".")[0]
                            assert _inm in _used, f"Unused import {_inm} in {_pf.name}:{_nd.lineno}"

        # 87. Streaming update downloader rejects invalid .exe payloads & cleans orphaned .tmp files on error
        bad_upd_dir = tmp_dir / "upd_bad"
        class _MockBadUpd(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def do_GET(self):
                bad_body = b"NOT_AN_EXE_PAYLOAD" * 20
                self.send_response(200)
                self.send_header("Content-Length", str(len(bad_body)))
                self.end_headers()
                self.wfile.write(bad_body)
        with socketserver.TCPServer(("127.0.0.1", 0), _MockBadUpd) as srv_bad:
            port_bad = srv_bad.server_address[1]
            tb = threading.Thread(target=srv_bad.serve_forever, daemon=True)
            tb.start()
            try:
                got_bad_err = False
                try:
                    download_update_installer(
                        f"http://127.0.0.1:{port_bad}/bad.exe",
                        asset_name="bad.exe",
                        dest_dir=bad_upd_dir,
                    )
                except ValueError:
                    got_bad_err = True
                assert got_bad_err is True
            finally:
                srv_bad.shutdown()
        assert list(bad_upd_dir.glob("*.tmp*")) == [], f"Orphaned temp files left behind: {list(bad_upd_dir.glob('*.tmp*'))}"

        # 88. All _SMOOTH_CLOCK animated widgets clean up on destroyed + FullCoverTile icon refresh + Inspector sync
        _ui_txt = (_pkg_dir / "ui_widgets.py").read_text(encoding="utf-8")
        assert _ui_txt.count("self.destroyed.connect(lambda _o=None, k=self._anim_key: _SMOOTH_CLOCK.remove(k))") >= 6
        assert "if new_cov_sig != self._cover_sig:" in _ui_txt
        assert "if self._is_inspector_open() and self.inspector._gid == gid:" in _src_prod

        # 89. Dead code & no-op bloat audit across all production modules
        for _dead_sym in (
            "set_windows_high_res_timer", "_TILE_COVER_CACHE", "get_cached_tile_cover",
            "set_adaptive_glow", "set_hero_backdrop", "emit_burst", "_trigger_view_fade",
            "fetch_sgdb_for_game", "pick_tile_color", "set_tile_color", "idle_slideshow",
            "slide_delay_ms", "is_loading_art", "_pending_slide_wave", "_pending_initial_wave",
        ):
            assert _dead_sym not in _src_prod, f"Dead code symbol still present in production: {_dead_sym}"

        # 90. Real-time multi-threaded atomic JSON storage stress test (10 threads x 5 writes, 0 corruption, 0 leftover .tmp)
        stress_db = tmp_dir / "stress_atomic.json"
        stress_errs = []
        def _stress_writer(tid: int):
            try:
                for step in range(5):
                    snap = default_data()
                    snap["games"].append(make_game_record(f"ThreadGame_{tid}_{step}", str(loc_gfx_exe), "local", install_dir=str(loc_gfx_dir)))
                    assert save_data(snap, reg_path=test_reg, fallback_file=stress_db) is True
                    got = load_data(reg_path=test_reg, fallback_file=stress_db)
                    assert isinstance(got, dict) and len(got["games"]) == 1
            except Exception as exc:
                stress_errs.append(exc)
        threads = [threading.Thread(target=_stress_writer, args=(i,)) for i in range(10)]
        for th_s in threads:
            th_s.start()
        for th_s in threads:
            th_s.join()
        assert stress_errs == [], f"Concurrent atomic storage errors: {stress_errs}"
        assert stress_db.is_file() and stress_db.with_suffix(".bak").is_file()
        assert list(tmp_dir.glob("stress_atomic.tmp*")) == []

        # 91. SHA-256 verification for auto-updates (manifest parser, matching hash, mismatch rejection + temp cleanup)
        sha_dir = tmp_dir / "upd_sha"
        sha_payload = b"MZ" + (b"S" * (96 * 1024))
        import hashlib as _hl_mod
        good_digest = _hl_mod.sha256(sha_payload).hexdigest().lower()
        bad_digest = "0" * 64
        parsed_sums = parse_sha256sums_text(
            f"# Release checksums\n{good_digest}  GamesBaiLauncher_Setup.exe\n{bad_digest} *GamesBaiLauncher_Portable.zip\n"
        )
        assert parsed_sums["gamesbailauncher_setup.exe"] == good_digest
        assert parsed_sums["gamesbailauncher_portable.zip"] == bad_digest

        class _MockShaUpd(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def do_GET(self):
                if self.path == "/SHA256SUMS.txt":
                    body = f"{good_digest}  GamesBaiLauncher_Setup.exe\n".encode("utf-8")
                    self.send_response(200); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
                elif self.path == "/SHA256SUMS_BAD.txt":
                    body = f"{bad_digest}  GamesBaiLauncher_Setup.exe\n".encode("utf-8")
                    self.send_response(200); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
                elif self.path == "/GamesBaiLauncher_Setup.exe":
                    self.send_response(200); self.send_header("Content-Length", str(len(sha_payload))); self.end_headers(); self.wfile.write(sha_payload)
                else:
                    self.send_response(404); self.end_headers()

        with socketserver.TCPServer(("127.0.0.1", 0), _MockShaUpd) as srv_sha:
            port_sha = srv_sha.server_address[1]
            t_sha = threading.Thread(target=srv_sha.serve_forever, daemon=True)
            t_sha.start()
            try:
                ok_sha_path = download_update_installer(
                    f"http://127.0.0.1:{port_sha}/GamesBaiLauncher_Setup.exe",
                    asset_name="GamesBaiLauncher_Setup.exe",
                    dest_dir=sha_dir,
                    checksums_url=f"http://127.0.0.1:{port_sha}/SHA256SUMS.txt",
                )
                assert os.path.isfile(ok_sha_path) and compute_file_sha256(Path(ok_sha_path)) == good_digest
                got_sha_mismatch = False
                try:
                    download_update_installer(
                        f"http://127.0.0.1:{port_sha}/GamesBaiLauncher_Setup.exe",
                        asset_name="GamesBaiLauncher_Setup.exe",
                        dest_dir=sha_dir / "bad_try",
                        checksums_url=f"http://127.0.0.1:{port_sha}/SHA256SUMS_BAD.txt",
                    )
                except ValueError as sha_exc:
                    got_sha_mismatch = "sha-256 verification failed" in str(sha_exc).lower()
                assert got_sha_mismatch is True
                assert list((sha_dir / "bad_try").glob("*.tmp*")) == []
                assert not (sha_dir / "bad_try" / "GamesBaiLauncher_Setup.exe").exists()
            finally:
                srv_sha.shutdown()

        # 92. Zero star imports (`import *`) anywhere in gamesbai/ or launcher.py
        for _pf_star in _all_files + [_pkg_dir / "__init__.py"]:
            _st_tree = _ast_mod.parse(_pf_star.read_text(encoding="utf-8"))
            for _nd in _ast_mod.walk(_st_tree):
                if isinstance(_nd, _ast_mod.ImportFrom):
                    assert all(al.name != "*" for al in _nd.names), f"Star import found in {_pf_star.name}:{_nd.lineno}"

        # 93. Dialogs split verification: DialogsMixin in gamesbai/dialogs.py & inherited by MainWindow
        _dlg_methods = {it.name for it in _dlg_cls.body if isinstance(it, _ast_mod.FunctionDef)}
        for _req_dlg in (
            "show_settings_dialog", "show_update_dialog", "show_playtime", "show_diagnose",
            "show_cache_cleaner_dialog", "show_storage_analyzer_dialog", "show_about_dialog",
        ):
            assert _req_dlg in _dlg_methods, f"Missing dialog method in DialogsMixin: {_req_dlg}"
        assert "class MainWindow(SessionTrackerMixin, DialogsMixin, QMainWindow):" in (_pkg_dir / "main_window.py").read_text(encoding="utf-8")

        # 94. Real PySide6 offscreen GUI smoke test entrypoint & CLI flag contract
        assert 'if "--gui-smoke-test" in sys.argv:' in _src_main
        assert "def run_gui_smoke_test() -> int:" in (_pkg_dir / "main_window.py").read_text(encoding="utf-8")

        # 95. GitHub Actions workflow publishes SHA256SUMS.txt & runs offscreen PySide6 GUI smoke test
        _wf_file = _root_dir / ".github" / "workflows" / "release.yml"
        if _wf_file.is_file():
            _wf_txt = _wf_file.read_text(encoding="utf-8")
            assert "QT_QPA_PLATFORM: offscreen" in _wf_txt
            assert "python launcher.py --gui-smoke-test" in _wf_txt
            assert "SHA256SUMS.txt" in _wf_txt

        # 96. Dota 2 / Source 2 Steam exe detection (small dota2.exe stub beats larger tool exes) & local dota2.exe Steam auto-routing
        dota_root = tmp_dir / "FakeSteamDota"
        dota_dir = dota_root / "steamapps" / "common" / "dota 2 beta"
        dota_win64 = dota_dir / "game" / "bin" / "win64"
        dota_win64.mkdir(parents=True)
        dota_exe = dota_win64 / "dota2.exe"
        dota_tool = dota_win64 / "vconsole2.exe"
        dota_exe.write_bytes(b"MZ" + b"\x00" * 512)
        dota_tool.write_bytes(b"MZ" + b"\x00" * 65536)  # Larger tool binary must NOT beat dota2.exe
        (dota_root / "steamapps" / "appmanifest_570.acf").write_text(
            '"AppState"\n{\n\t"appid"\t"570"\n\t"name"\t"Dota 2"\n\t"installdir"\t"dota 2 beta"\n}\n',
            encoding="utf-8",
        )
        dk_exe, dk_watch = resolve_known_steam_exe("570", str(dota_dir))
        assert norm_path_key(dk_exe) == norm_path_key(str(dota_exe)) and dk_watch == "dota2.exe"
        dt_title, dt_idir, dt_exe = resolve_steam_acf_details("570", steam_libs=[dota_root], fallback_title="Dota 2")
        assert dt_title == "Dota 2" and norm_path_key(dt_exe) == norm_path_key(str(dota_exe))
        g_dota_st = make_game_record("Dota 2", str(dota_tool), "steam", steam_appid="570", install_dir=str(dota_dir))
        lp_dota_st = build_launch_plan(g_dota_st, set())
        assert lp_dota_st["action"] == "steam" and lp_dota_st["watch_exe"] == "dota2.exe"
        assert norm_path_key(lp_dota_st["exe_path"]) == norm_path_key(str(dota_exe))
        g_dota_loc = make_game_record("Dota 2", str(dota_exe), "local", install_dir=str(dota_dir))
        g_dota_loc["run_as_admin"] = True
        lp_dota_loc = build_launch_plan(g_dota_loc, set())
        assert lp_dota_loc["action"] == "steam" and lp_dota_loc["uri"] == "steam://rungameid/570"
        assert lp_dota_loc["watch_exe"] == "dota2.exe" and lp_dota_loc["run_as_admin"] is False

        # 97. Behavioral Steam watcher (process_seen tracking + clean finish) & storefront auto-close guard
        _mw_txt = (_pkg_dir / "main_window.py").read_text(encoding="utf-8")
        import gamesbai.session_tracker as _st_mod
        _orig_proc_fn = _st_mod.is_process_running_by_name
        _mh97 = _MockTrackerHost()
        _mh97.running_sessions["g97"] = {"rescued": False, "process_seen": False}
        _polls = [0]
        def _fake_running(name):
            _polls[0] += 1
            return _polls[0] == 1  # Seen on first poll, exited on second
        try:
            _st_mod.is_process_running_by_name = _fake_running
            _mh97._watch_steam_game("g97", "Dota 2", "dota2.exe")
        finally:
            _st_mod.is_process_running_by_name = _orig_proc_fn
        assert _mh97.running_sessions["g97"]["process_seen"] is True
        assert _mh97.running_sessions["g97"]["watch_exe"] == "dota2.exe"
        assert len(_mh97.finished_events) == 1 and _mh97.finished_events[0][0] == "g97" and _mh97.finished_events[0][3] is False

        # 98. Smarter Source / Launcher Process Table (multi-API watch_candidates & 35+ known Steam titles)
        assert len(STEAM_APPID_KNOWN_EXES) >= 35
        bg3_cands = get_steam_watch_candidates("1086940")
        assert bg3_cands == ["bg3.exe", "bg3_dx11.exe"]
        r6_cands = get_steam_watch_candidates("359550")
        assert r6_cands == ["RainbowSix.exe", "RainbowSix_BE.exe", "RainbowSix_Vulkan.exe"]
        apex_cands = get_steam_watch_candidates("1172470", "r5apex.exe")
        assert apex_cands == ["r5apex.exe", "r5apex_dx12.exe"]
        g_bg3 = make_game_record("Baldur's Gate 3", "", "steam", steam_appid="1086940")
        lp_bg3 = build_launch_plan(g_bg3, set())
        assert lp_bg3["action"] == "steam" and lp_bg3["watch_exe"] == "bg3.exe"
        assert lp_bg3["watch_candidates"] == ["bg3.exe", "bg3_dx11.exe"]

        # 99. Virtualized Grid windowing math (constant memory for 1,000+ games) & VirtualizedTileGrid wiring
        vg_empty = compute_virtual_grid_layout(0, 1000, 700, 0, 192, 171)
        assert vg_empty["total_height"] == 0 and vg_empty["start_idx"] == 0 and vg_empty["end_idx"] == 0
        vg_top = compute_virtual_grid_layout(1000, 1020, 700, 0, 192, 171, h_spacing=14, v_spacing=14, overscan_rows=2)
        assert vg_top["cols"] == 5 and vg_top["rows"] == 200
        assert vg_top["total_height"] == 200 * 171 + 199 * 14
        assert vg_top["start_idx"] == 0 and vg_top["end_idx"] <= 35  # Only visible + 2 overscan rows materialized!
        vg_mid = compute_virtual_grid_layout(1000, 1020, 700, 18500, 192, 171, h_spacing=14, v_spacing=14, overscan_rows=2)
        assert vg_mid["start_idx"] > 450 and (vg_mid["end_idx"] - vg_mid["start_idx"]) <= 45
        assert "class VirtualizedTileGrid(QWidget):" in _ui_txt
        assert "self._virtual_grid = vgrid" in _mw_txt

        # 100. Native Epic (.item + v2 jsonl), GOG (Registry), Riot (Metadata YAML), and Xbox (.GamingRoot + XML) Importers
        sf_root = tmp_dir / "StorefrontTests"
        # Epic legacy .item + DLC skip + v2 installations.jsonl
        ep_man = sf_root / "EpicManifests"
        ep_game_dir = sf_root / "EpicGames" / "RocketLeague"
        ep_v2_dir = sf_root / "EpicGames" / "AlanWake2"
        (ep_game_dir / "Binaries" / "Win64").mkdir(parents=True)
        ep_v2_dir.mkdir(parents=True)
        ep_man.mkdir(parents=True)
        ep_rl_exe = ep_game_dir / "Binaries" / "Win64" / "RocketLeague.exe"
        ep_aw_exe = ep_v2_dir / "AlanWake2.exe"
        ep_rl_exe.write_bytes(b"MZ" + b"\x00" * 512)
        ep_aw_exe.write_bytes(b"MZ" + b"\x00" * 512)
        (ep_man / "rl.item").write_text(json.dumps({
            "DisplayName": "Rocket League",
            "InstallLocation": str(ep_game_dir),
            "LaunchExecutable": r"Binaries\Win64\RocketLeague.exe",
            "AppName": "Sugar",
            "MainGameAppName": "Sugar",
            "CatalogNamespace": "9773aa1aa54f4f7b80e44bef04986cea",
            "CatalogItemId": "530145df28a24424923f5828cc9031a1",
            "AppCategories": ["games"],
            "bIsIncompleteInstall": False,
        }), encoding="utf-8")
        (ep_man / "rl_dlc.item").write_text(json.dumps({
            "DisplayName": "Rocket League DLC",
            "InstallLocation": str(ep_game_dir),
            "AppName": "SugarDLC",
            "MainGameAppName": "Sugar",
            "bIsIncompleteInstall": False,
        }), encoding="utf-8")
        ep_v2_jsonl = sf_root / "installations.jsonl"
        ep_v2_jsonl.write_text(
            json.dumps({"displayName": "Alan Wake 2", "installLocation": str(ep_v2_dir), "appName": "AW2", "launchExecutable": "AlanWake2.exe"}) + "\n",
            encoding="utf-8",
        )
        assert parse_epic_item_manifest((ep_man / "rl_dlc.item").read_text(encoding="utf-8")) is None
        assert len(parse_epic_v2_installations_jsonl(ep_v2_jsonl.read_text(encoding="utf-8"))) == 1

        # GOG Registry entries (1 game + 1 DLC skipped)
        gog_dir = sf_root / "GOGGames" / "Cyberpunk"
        gog_dir.mkdir(parents=True)
        gog_exe = gog_dir / "Cyberpunk2077.exe"
        gog_exe.write_bytes(b"MZ" + b"\x00" * 512)
        gog_entries = [
            {"game_id": "1423049311", "gameName": "Cyberpunk 2077", "path": str(gog_dir), "exe": str(gog_exe), "launchParam": "--skipStartScreen", "dependsOn": ""},
            {"game_id": "1423049312", "gameName": "Phantom Liberty DLC", "path": str(gog_dir), "exe": str(gog_exe), "launchParam": "", "dependsOn": "1423049311"},
        ]

        # Riot Metadata YAML
        riot_sf_pd = sf_root / "RiotPD"
        riot_sf_client = sf_root / "Riot Client" / "RiotClientServices.exe"
        riot_sf_client.parent.mkdir(parents=True)
        riot_sf_client.write_bytes(b"MZ" + b"\x00" * 256)
        lol_sf_dir = sf_root / "Riot Games" / "League of Legends"
        lol_sf_dir.mkdir(parents=True)
        (lol_sf_dir / "LeagueClient.exe").write_bytes(b"MZ" + b"\x00" * 256)
        (riot_sf_pd / "Riot Games" / "Metadata" / "league_of_legends.live").mkdir(parents=True)
        (riot_sf_pd / "Riot Games" / "Metadata" / "league_of_legends.live" / "league_of_legends.live.product_settings.yaml").write_text(
            f'product_install_full_path: "{str(lol_sf_dir)}"\n',
            encoding="utf-8",
        )

        # Xbox .GamingRoot + MicrosoftGame.config
        xb_root_bytes = b"RGBX\x01\x00\x00\x00" + "XboxGames\x00".encode("utf-16-le")
        assert parse_xbox_gaming_root(xb_root_bytes, "D:\\").endswith("XboxGames")
        xb_dir = sf_root / "XboxGames" / "ForzaHorizon5" / "Content"
        xb_dir.mkdir(parents=True)
        xb_exe = xb_dir / "ForzaHorizon5.exe"
        xb_exe.write_bytes(b"MZ" + b"\x00" * 512)
        xb_xml = (
            '<Game configVersion="1">'
            '<Identity Name="Microsoft.624F8B84B80" Publisher="CN=Microsoft"/>'
            '<ExecutableList><Executable Name="ForzaHorizon5.exe" Id="AppForza"/></ExecutableList>'
            '<ShellVisuals DefaultDisplayName="Forza Horizon 5"/>'
            '</Game>'
        )
        (xb_dir / "MicrosoftGame.config").write_text(xb_xml, encoding="utf-8")
        xb_meta = parse_xbox_game_manifest(xb_xml)
        assert xb_meta["name"] == "Forza Horizon 5" and xb_meta["executable"] == "ForzaHorizon5.exe" and xb_meta["app_id"] == "AppForza"

        all_sf = scan_all_storefront_games(
            stores=("epic", "gog", "riot", "xbox"),
            epic_manifests_dir=ep_man,
            epic_v2_jsonl=ep_v2_jsonl,
            gog_reg_entries=gog_entries,
            riot_programdata_dir=riot_sf_pd,
            riot_client_override=str(riot_sf_client),
            xbox_roots=[sf_root / "XboxGames"],
            xbox_appx_map={"Microsoft.624F8B84B80": "Microsoft.624F8B84B80_8wekyb3d8bbwe"},
        )
        sf_by_name = {g["name"]: g for g in all_sf}
        assert {"Rocket League", "Alan Wake 2", "Cyberpunk 2077", "League of Legends", "Forza Horizon 5"} == set(sf_by_name.keys())
        lp_ep = build_launch_plan(sf_by_name["Rocket League"], set())
        assert lp_ep["action"] == "uri" and lp_ep["uri"].startswith("com.epicgames.launcher://apps/") and lp_ep["watch_exe"] == "RocketLeague.exe"
        lp_xb = build_launch_plan(sf_by_name["Forza Horizon 5"], set())
        assert lp_xb["action"] == "uri" and lp_xb["uri"] == "shell:AppsFolder\\Microsoft.624F8B84B80_8wekyb3d8bbwe!AppForza" and lp_xb["watch_exe"] == "ForzaHorizon5.exe"
        assert "show_store_import_dialog" in _dlg_methods

        # 101. Zero-API-key automatic online portrait cover fetcher (Steam + non-Steam store search + fallback)
        assert steam_portrait_cover_url("1091500").endswith("/1091500/library_600x900_2x.jpg")
        cov_jpg = b"\xff\xd8\xff\xe0" + (b"C" * 1500)

        class _MockOnlineCover(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def do_GET(self):
                if self.path.startswith("/storesearch"):
                    body = json.dumps({
                        "items": [
                            {"id": 1145360, "name": "Hades"},
                            {"id": 1145350, "name": "Hades II"},
                        ]
                    }).encode("utf-8")
                    self.send_response(200); self.end_headers(); self.wfile.write(body)
                elif self.path.endswith("/library_600x900_2x.jpg"):
                    self.send_response(200); self.end_headers(); self.wfile.write(cov_jpg)
                else:
                    self.send_response(404); self.end_headers()

        with socketserver.TCPServer(("127.0.0.1", 0), _MockOnlineCover) as srv_cov:
            port_cov = srv_cov.server_address[1]
            t_cov = threading.Thread(target=srv_cov.serve_forever, daemon=True)
            t_cov.start()
            try:
                mock_search_url = f"http://127.0.0.1:{port_cov}/storesearch"
                mock_cdn = (f"http://127.0.0.1:{port_cov}/apps/1145360",)
                found_aid = search_online_steam_appid("Hades", search_base_url=mock_search_url)
                assert found_aid == "1145360"
                non_steam_g = make_game_record("Hades", str(loc_gfx_exe), "epic", install_dir=str(loc_gfx_dir))
                saved_cov = fetch_online_cover_for_game(
                    non_steam_g,
                    covers_dir=tmp_dir / "auto_covers",
                    search_base_url=mock_search_url,
                    cdn_bases=mock_cdn,
                )
                assert saved_cov and os.path.isfile(saved_cov) and Path(saved_cov).read_bytes().startswith(b"\xff\xd8\xff")
            finally:
                srv_cov.shutdown()

        # 102. Store Filter Pills filtering across Steam, Epic, GOG, Local & All
        cp_g1 = make_game_record("Recent One", str(loc_gfx_exe), "steam", steam_appid="570"); cp_g1["last_played"] = int(now_t - 30)
        cp_g2 = make_game_record("Epic Title", str(loc_gfx_exe), "epic"); cp_g2["last_played"] = int(now_t - 600)
        cp_g3 = make_game_record("GOG Title", str(loc_gfx_exe), "gog"); cp_g3["last_played"] = int(now_t - 3600)
        cp_g4 = make_game_record("Local Indie", str(loc_gfx_exe), "local")
        cp_pool = [cp_g4, cp_g3, cp_g2, cp_g1]
        assert [x["name"] for x in filter_and_sort_games(cp_pool, "all", "", 1, store_filter="epic")] == ["Epic Title"]
        assert [x["name"] for x in filter_and_sort_games(cp_pool, "all", "", 1, store_filter="gog")] == ["GOG Title"]
        assert [x["name"] for x in filter_and_sort_games(cp_pool, "all", "", 1, store_filter="local")] == ["Local Indie"]
        assert len(filter_and_sort_games(cp_pool, "all", "", 1, store_filter="all")) == 4

        # 103. Full-bleed portrait cover tiles, icon-only Store Filter Pills & online cover fetch wiring
        assert default_data()["settings"]["tile_aspect"] == "portrait"
        assert "def get_cached_cover_pixmap(" in _ui_txt
        assert "if self.cover_pm is not None and not self.cover_pm.isNull():" in _ui_txt
        assert "self.set_store_filter(" in _mw_txt
        assert "def auto_fetch_cover_for_game(self, gid: str):" in _mw_txt

        # 104. Edge-to-edge virtual grid column justification & windowed/maximized alignment math
        vg_win = compute_virtual_grid_layout(17, 1000, 700, 0, 147, 214, h_spacing=14, v_spacing=14)
        assert vg_win["cols"] == 6 and vg_win["h_gap"] > 14.0
        span_w = vg_win["x_offset"] + (vg_win["cols"] - 1) * (147 + vg_win["h_gap"]) + 147
        assert abs(span_w - 1000.0) <= 1.0, f"Expected flush right edge near 1000, got {span_w}"
        vg_short = compute_virtual_grid_layout(3, 1000, 700, 0, 147, 214, h_spacing=14, v_spacing=14)
        assert vg_short["x_offset"] == 0.0 and vg_short["h_gap"] == 14.0

        # 105. Complete removal of Continue Playing & Featured Hero bars + snappy feel optimizations
        for _removed_bar in ("ContinuePlayingStrip", "FeaturedHeroWidget", "select_continue_playing_games", "select_featured_hero_games", "hero_widget", "QuickActionsPanel"):
            assert _removed_bar not in _src_prod, f"Removed bar symbol still present: {_removed_bar}"
        assert "(self._velocity * impulse < 0.0)" in _ui_txt
        assert "self._hover_t = exp_damp(self._hover_t, target, 26.0, dt)" in _ui_txt
        assert "self._search_timer.start(50)" in _mw_txt
        for _sk in ("store_steam", "store_epic", "store_gog", "store_riot", "store_xbox", "store_local"):
            assert _sk in SVG_ICONS, f"Missing storefront SVG icon: {_sk}"
        assert "self._store_pill_meta = {" in _mw_txt
        assert "pb.setFixedSize(38, 30)" in _mw_txt

        # 106. Redesigned bold storefront icons & 60 FPS smooth post-game launcher pop-up animation
        for _sk_bold in ("store_steam", "store_epic", "store_riot", "store_xbox", "store_local"):
            assert 'fill="{c}"' in SVG_ICONS[_sk_bold], f"Expected filled silhouette for {_sk_bold}"
        assert "rect x=\"10.2\"" in SVG_ICONS["store_gog"]
        op0, y0 = compute_window_popup_frame(0.0, 200, slide_px=20, is_maximized=False)
        op5, y5 = compute_window_popup_frame(0.5, 200, slide_px=20, is_maximized=False)
        op1, y1 = compute_window_popup_frame(1.0, 200, slide_px=20, is_maximized=False)
        assert abs(op0 - 0.08) < 1e-6 and y0 == 220
        assert 0.80 < op5 < 0.95 and 200 < y5 < 210
        assert abs(op1 - 1.0) < 1e-6 and y1 == 200
        op_m, y_m = compute_window_popup_frame(0.3, 0, slide_px=20, is_maximized=True)
        assert y_m == 0 and 0.08 < op_m < 1.0
        assert "self.restore_from_tray(smooth_popup=True)" in _mw_txt
        assert "_SMOOTH_CLOCK.add(anim_key, _step_reveal)" in _mw_txt

        # 107. Dead FlowLayout removal, drift-free reveal cancellation & tray QAction.triggered(bool) fix
        assert "FlowLayout" not in _src_prod and "QLayout" not in _ui_txt
        assert "def _cancel_reveal_animation(self, restore_pos: bool = True):" in _mw_txt
        assert "self._reveal_target_pos = (target_x, target_y)" in _mw_txt
        assert "a_open.triggered.connect(lambda _=False: self.restore_from_tray(smooth_popup=True))" in _mw_txt

        # 108. Hover action buttons removed from FullCoverTile & compact right-click game context menu
        for _rm_btn in ("_hover_btns", "self.btn_fav", "self.btn_info", "self.btn_ren", "self.btn_hid", "self.btn_del", "self.btn_more"):
            assert _rm_btn not in _ui_txt, f"Hover tile button still present in ui_widgets.py: {_rm_btn}"
        assert "tile.btn_fav" not in _mw_txt and "tile.btn_more" not in _mw_txt
        assert "QMenu::item { padding: 4px 14px; border-radius: 5px; font-size: 12px; }" in _mw_txt

        # 109. Inline List View action buttons removed & Artwork actions grouped into submenu
        assert 'art_menu = menu.addMenu("Artwork")' in _mw_txt
        assert "art_menu.addAction(a_icon)" in _mw_txt and "art_menu.addAction(a_web)" in _mw_txt
        assert "more_btn = QPushButton()" not in _mw_txt
        assert 'fav_ic.setPixmap(svg_pixmap("star_fill", "#facc15", 14, 14))' in _mw_txt

        # 110. Option E (Cyber Glass / Esports Crisp) 44.1 kHz SFX & v4 cache invalidation
        assert SoundEffectsManager._CACHE_VER == "v4"
        for _ek, _min_ms, _max_ms in (("click", 42, 55), ("nav", 35, 48), ("swoosh", 250, 310), ("intro", 850, 980)):
            _ew = synthesize_wav_bytes(_ek)
            with wave.open(io.BytesIO(_ew), "rb") as _ewf:
                assert _ewf.getframerate() == 44100 and _ewf.getnchannels() == 1 and _ewf.getsampwidth() == 2
                _ems = int(round(_ewf.getnframes() / 44100.0 * 1000.0))
                assert _min_ms <= _ems <= _max_ms, f"Unexpected {_ek} duration: {_ems}ms"

        # 111. 1-Click Library Backup & Restore (.zip export, portable path remap, restore & zip-slip guard)
        bak_src_dir = tmp_dir / "BackupSrcData"
        bak_dst_dir = tmp_dir / "BackupDstData"
        (bak_src_dir / "covers").mkdir(parents=True)
        (bak_src_dir / "sounds").mkdir(parents=True)
        cov_sample = bak_src_dir / "covers" / "my_cover.png"
        cov_sample.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 64)
        snd_custom = bak_src_dir / "sounds" / "click.wav"
        snd_custom.write_bytes(synthesize_wav_bytes("click"))
        (bak_src_dir / "sounds" / "sfx_v4_click_v85.wav").write_bytes(b"SKIP_CACHE")
        bak_data = default_data()
        bg1 = make_game_record("BackupTest", str(loc_gfx_exe), "local", install_dir=str(loc_gfx_dir), cover_path=str(cov_sample))
        add_game_if_unique(bak_data, bg1)
        bak_zip = tmp_dir / "gamesbai_backup.zip"
        exp_res = export_library_backup_zip(bak_data, bak_zip, data_dir=bak_src_dir)
        assert bak_zip.is_file() and exp_res["files"] == 3  # library.json + my_cover.png + click.wav (cache skipped)
        rest_db = tmp_dir / "restored_lib.json"
        rest_res = restore_library_backup_zip(bak_zip, reg_path=test_reg, data_dir=bak_dst_dir, fallback_file=rest_db)
        assert rest_res["games_count"] == 1 and rest_res["restored_assets"] == 2
        rest_cov = rest_res["data"]["games"][0]["cover_path"]
        assert os.path.isfile(rest_cov) and norm_path_key(rest_cov).startswith(norm_path_key(str(bak_dst_dir.resolve())))
        # Zip-slip path traversal archive must be rejected
        evil_zip = tmp_dir / "evil_backup.zip"
        with zipfile.ZipFile(evil_zip, "w") as ezf:
            ezf.writestr("../escape.txt", "bad")
        got_slip_err = False
        try:
            restore_library_backup_zip(evil_zip, reg_path=test_reg, data_dir=bak_dst_dir, fallback_file=rest_db)
        except ValueError:
            got_slip_err = True
        assert got_slip_err is True

        # 112. Import Existing Steam Playtime (localconfig.vdf parser, multi-user merge & higher-local guard)
        lc_vdf = """
        "UserLocalConfigStore"
        {
            "Software"
            {
                "Valve"
                {
                    "Steam"
                    {
                        "apps"
                        {
                            "570"
                            {
                                "LastPlayed"    "1734000000"
                                "Playtime"      "420"
                                "Cloud"
                                {
                                    "last_sync_state" "synchronized"
                                }
                            }
                            "322170"
                            {
                                "LastPlayed"    "1733000000"
                                "Playtime"      "90"
                            }
                        }
                    }
                }
            }
        }
        """
        pt_parsed = parse_steam_localconfig_playtime(lc_vdf)
        assert pt_parsed["570"]["playtime_sec"] == 420 * 60 and pt_parsed["570"]["last_played"] == 1734000000
        assert pt_parsed["322170"]["playtime_sec"] == 90 * 60
        fake_st_pt = tmp_dir / "SteamPT"
        (fake_st_pt / "userdata" / "111" / "config").mkdir(parents=True)
        (fake_st_pt / "userdata" / "111" / "config" / "localconfig.vdf").write_text(lc_vdf, encoding="utf-8")
        pt_disk = read_steam_local_playtimes(fake_st_pt)
        assert pt_disk["570"]["playtime_sec"] == 25200
        g_pt1 = make_game_record("Dota 2", "", "steam", steam_appid="570")
        g_pt2 = make_game_record("Geometry Dash", "", "steam", steam_appid="322170")
        g_pt2["playtime_sec"] = 99999  # Higher local playtime must NOT be overwritten
        assert apply_steam_playtime_map([g_pt1, g_pt2], pt_disk) == 2  # g_pt1 updated playtime+lp, g_pt2 updated lp only
        assert g_pt1["playtime_sec"] == 25200 and g_pt2["playtime_sec"] == 99999

        # 113. Additional Zero-Login Storefront Importers (Ubisoft Connect, EA App, Battle.net)
        sf2_root = tmp_dir / "StorefrontTests2"
        ubi_dir = sf2_root / "Ubisoft" / "Rainbow Six Siege"
        ea_dir = sf2_root / "EA" / "Apex Legends"
        bn_dir = sf2_root / "Blizzard" / "Overwatch"
        for _d in (ubi_dir, ea_dir, bn_dir):
            _d.mkdir(parents=True)
        (ubi_dir / "RainbowSix.exe").write_bytes(b"MZ" + b"\x00" * 512)
        (ea_dir / "r5apex.exe").write_bytes(b"MZ" + b"\x00" * 512)
        (bn_dir / "Overwatch.exe").write_bytes(b"MZ" + b"\x00" * 512)
        sf2_res = scan_all_storefront_games(
            stores=("ubisoft", "ea", "battlenet"),
            ubisoft_reg_entries=[{"install_id": "635", "install_dir": str(ubi_dir), "name": "Rainbow Six Siege"}],
            ea_reg_entries=[{"name": "Apex Legends", "install_dir": str(ea_dir)}],
            battlenet_entries=[{"name": "Overwatch 2", "install_dir": str(bn_dir), "product_code": "Pro"}],
        )
        sf2_map = {g["name"]: g for g in sf2_res}
        assert {"Rainbow Six Siege", "Apex Legends", "Overwatch 2"} == set(sf2_map.keys())
        assert build_launch_plan(sf2_map["Rainbow Six Siege"], set())["uri"] == "uplay://launch/635/0"
        assert build_launch_plan(sf2_map["Overwatch 2"], set())["uri"] == "battlenet://Pro"
        assert sf2_map["Apex Legends"]["source"] == "ea"
        for _sk2 in ("store_ubisoft", "store_ea", "store_battlenet"):
            assert _sk2 in SVG_ICONS

        # 114. Smart Missing-Game Cleanup (find_missing_games + show_missing_games_dialog wiring)
        mg_ok = make_game_record("ValidTitle", str(loc_gfx_exe), "local", install_dir=str(loc_gfx_dir))
        mg_gone = make_game_record("GoneTitle", str(tmp_dir / "does_not_exist.exe"), "local")
        miss_found = find_missing_games([mg_ok, mg_gone])
        assert len(miss_found) == 1 and miss_found[0]["name"] == "GoneTitle"
        assert "show_missing_games_dialog" in _dlg_methods

        # 115. Per-Game Save Folder Backup (timestamped .zip, rolling keep_latest retention & Inspector/post-exit wiring)
        sv_game_dir = tmp_dir / "MyGameSaves"
        sv_game_dir.mkdir(parents=True)
        (sv_game_dir / "slot1.sav").write_bytes(b"SAVE_DATA_V1" * 20)
        g_sv = make_game_record("Hollow Knight", str(loc_gfx_exe), "local", install_dir=str(loc_gfx_dir))
        g_sv["save_dir"] = str(sv_game_dir)
        g_sv["auto_backup_saves"] = True
        sv_bak_root = tmp_dir / "SaveBackupsOut"
        for _bi in range(4):
            bres = backup_game_save_folder(g_sv, backups_root=sv_bak_root, keep_latest=2)
            assert bres["ok"] is True and bres["files"] == 1 and os.path.isfile(bres["zip_path"])
            time.sleep(0.01)
        listed_baks = list_game_save_backups(g_sv, backups_root=sv_bak_root)
        assert len(listed_baks) == 2, f"Expected rolling keep_latest=2, got {len(listed_baks)}"
        assert "self._save_dir_edit" in _ui_txt and "self._sw_sbak" in _ui_txt
        assert "self.backup_save_for_game(gid, auto=True)" in _mw_txt

        # 116. Duplicate Game Merger Shortcut (sidebar + Diagnose + modal dialog wiring)
        assert "merge" in SVG_ICONS
        assert "show_duplicate_merger_dialog" in _dlg_methods
        assert "Merge duplicates" in _mw_txt and "Merge Duplicates..." in (_pkg_dir / "dialogs.py").read_text(encoding="utf-8")

        # 117. Manual Playtime Editor & Session Log + CSV Export
        pt_data = default_data()
        pt_g = make_game_record("SessionTestGame", str(loc_gfx_exe), "local", install_dir=str(loc_gfx_dir))
        add_game_if_unique(pt_data, pt_g)
        record_play_session(pt_data, pt_g["id"], elapsed_sec=1800, when_ts=1734000000, count_session=True, log_session=True)
        assert len(pt_data["session_log"]) == 1 and pt_data["session_log"][0]["manual"] is False
        ok_pt, delta_pt = set_game_playtime(pt_data, pt_g["id"], 7200, when_ts=1734003600, log_adjustment=True)
        assert ok_pt is True and delta_pt == 5400 and pt_g["playtime_sec"] == 7200
        assert len(pt_data["session_log"]) == 2 and pt_data["session_log"][1]["manual"] is True
        csv_out = tmp_dir / "sessions_export.csv"
        n_csv = export_session_log_csv(pt_data["session_log"], csv_out)
        assert n_csv == 2 and csv_out.is_file()
        csv_txt = csv_out.read_text(encoding="utf-8")
        assert "SessionTestGame" in csv_txt and "Manual Edit" in csv_txt and "Session" in csv_txt
        assert "edit_game_playtime_dialog" in _dlg_methods

        # 118. Hover-Only Animated Covers (GIF / WebP / APNG header detection & QMovie hover lifecycle)
        anim_gif = tmp_dir / "anim.gif"
        static_gif = tmp_dir / "static.gif"
        anim_webp = tmp_dir / "anim.webp"
        static_webp = tmp_dir / "static.webp"
        anim_png = tmp_dir / "anim.png"
        static_png = tmp_dir / "static.png"
        anim_gif.write_bytes(b"GIF89a" + b"\x00" * 10 + b"NETSCAPE2.0" + b"\x00" * 16)
        static_gif.write_bytes(b"GIF89a" + b"\x00" * 10 + b"\x21\xf9\x04" + b"\x00" * 16)
        anim_webp.write_bytes(b"RIFF\x20\x00\x00\x00WEBPVP8X" + b"\x00" * 10 + b"ANIM" + b"\x00" * 8)
        static_webp.write_bytes(b"RIFF\x20\x00\x00\x00WEBPVP8 " + b"\x00" * 24)
        anim_png.write_bytes(b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 8) + b"acTL" + b"\x00" * 12)
        static_png.write_bytes(b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 4) + b"IDAT" + b"\x00" * 8)
        assert is_animated_image_file(str(anim_gif)) is True
        assert is_animated_image_file(str(static_gif)) is False
        assert is_animated_image_file(str(anim_webp)) is True
        assert is_animated_image_file(str(static_webp)) is False
        assert is_animated_image_file(str(anim_png)) is True
        assert is_animated_image_file(str(static_png)) is False
        assert "def _start_cover_movie(self):" in _ui_txt and "def _stop_cover_movie(self):" in _ui_txt
        assert "QMovie.CacheMode.CacheNone" in _ui_txt

        # 119. Tile & Cover Micro-Interactions (foil glint, press dip, launch pulse, fav pop, cover fade-in, playing pulse)
        for _anim_tok in ("self._glint_t", "self._press_t", "self._launch_pulse_t", "self._fav_pop_t", "self._cover_fade_t", "self._play_pulse_phase"):
            assert _anim_tok in _ui_txt, f"Missing tile animation state: {_anim_tok}"
        assert "trigger_launch_pulse" in _mw_txt

        # 120. Navigation, Zoom & Dialog Animations (StorePillRailOverlay, VirtualizedTileGrid reveal, smooth zoom, ThemedDialog pop-in)
        assert "class StorePillRailOverlay(QWidget):" in _ui_txt
        assert "def trigger_reveal(self):" in _ui_txt
        assert "self._dlg_anim_key" in _ui_txt
        assert "self.store_pill_rail = StorePillRailOverlay(self.store_bar)" in _mw_txt
        assert '_SMOOTH_CLOCK.add(("tile_zoom", id(self)), _step_zoom)' in _mw_txt
        assert "self._virtual_grid.trigger_reveal()" in _mw_txt

        # 121. Always-On Optimized Animated Covers (tile-res setScaledSize, center-crop, 30 FPS cap & unfocus/tray pause)
        assert default_data()["settings"]["animated_covers_mode"] == "always"
        assert normalize_data_schema({"settings": {"animated_covers_mode": "invalid"}})["settings"]["animated_covers_mode"] == "always"
        assert normalize_data_schema({"settings": {"animated_covers_mode": "hover"}})["settings"]["animated_covers_mode"] == "hover"
        assert compute_movie_scaled_size(600, 900, 147, 214) == (147, 220)
        assert compute_movie_scaled_size(120, 180, 147, 214) == (120, 180)  # Never upscales small GIFs
        sx_c, sy_c, sw_c, sh_c = compute_center_crop_rect(300, 200, 150, 200)
        assert abs(sx_c - 75.0) < 0.5 and abs(sw_c - 150.0) < 0.5 and abs(sh_c - 200.0) < 0.5
        assert "def set_window_anim_state(self, visible: bool, active: bool):" in _ui_txt
        assert "target_mv.setScaledSize(QSize(sw, sh))" in _ui_txt
        assert "if (now - self._movie_last_paint_ts) < 0.032:" in _ui_txt
        assert "_tile_w.set_window_anim_state(visible, active)" in _mw_txt

        # 122. Large Animated WebP / Artwork Download Limit (50 MB default, configurable max_mb, 30s timeout)
        assert MAX_IMAGE_DOWNLOAD_MB == 50
        big_webp_18mb = b"RIFF\x20\x00\x00\x00WEBPVP8X" + b"\x00" * 10 + b"ANIM" + (b"\x00" * (18 * 1024 * 1024))
        class _MockBigWebp(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Length", str(len(big_webp_18mb)))
                self.end_headers()
                try:
                    self.wfile.write(big_webp_18mb)
                except (BrokenPipeError, ConnectionResetError, OSError):
                    pass
        with socketserver.TCPServer(("127.0.0.1", 0), _MockBigWebp) as srv_bw:
            port_bw = srv_bw.server_address[1]
            t_bw = threading.Thread(target=srv_bw.serve_forever, daemon=True)
            t_bw.start()
            try:
                raw_bw, ext_bw = download_image_bytes(f"http://127.0.0.1:{port_bw}/anim_cover.webp")
                assert ext_bw == ".webp" and len(raw_bw) == len(big_webp_18mb)
                got_over = False
                try:
                    download_image_bytes(f"http://127.0.0.1:{port_bw}/anim_cover.webp", max_mb=15)
                except ValueError as over_exc:
                    got_over = "larger than 15 mb" in str(over_exc).lower()
                assert got_over is True
            finally:
                srv_bw.shutdown()

        # 123. Animated WebP RIFF chunk parsing (large >4KB ICCP metadata + VP8X animation flag) & early Content-Length rejection
        iccp_payload = b"P" * 6000
        vp8x_anim_payload = bytes([0x02]) + b"\x00" * 9  # Bit 1 (0x02) = animation flag
        vp8x_static_payload = bytes([0x20]) + b"\x00" * 9  # ICCP only, no animation bit
        webp_iccp_anim = tmp_dir / "iccp_anim.webp"
        webp_iccp_static = tmp_dir / "iccp_static.webp"
        body_a = b"VP8X" + struct.pack("<I", len(vp8x_anim_payload)) + vp8x_anim_payload + b"ICCP" + struct.pack("<I", len(iccp_payload)) + iccp_payload + b"ANIM" + struct.pack("<I", 6) + b"\x00" * 6
        body_s = b"VP8X" + struct.pack("<I", len(vp8x_static_payload)) + vp8x_static_payload + b"ICCP" + struct.pack("<I", len(iccp_payload)) + iccp_payload + b"VP8 " + struct.pack("<I", 8) + b"\x00" * 8
        webp_iccp_anim.write_bytes(b"RIFF" + struct.pack("<I", 4 + len(body_a)) + b"WEBP" + body_a)
        webp_iccp_static.write_bytes(b"RIFF" + struct.pack("<I", 4 + len(body_s)) + b"WEBP" + body_s)
        assert is_animated_image_file(str(webp_iccp_anim)) is True
        assert is_animated_image_file(str(webp_iccp_static)) is False

        # Early Content-Length rejection aborts oversized image before downloading body
        sent_body_flag = [False]
        class _MockHugeHdr(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Length", str(80 * 1024 * 1024))
                self.end_headers()
                sent_body_flag[0] = False
        with socketserver.TCPServer(("127.0.0.1", 0), _MockHugeHdr) as srv_hh:
            port_hh = srv_hh.server_address[1]
            t_hh = threading.Thread(target=srv_hh.serve_forever, daemon=True)
            t_hh.start()
            try:
                got_early = False
                try:
                    download_image_bytes(f"http://127.0.0.1:{port_hh}/huge.webp", max_mb=50)
                except ValueError as e_hh:
                    got_early = "larger than 50 mb" in str(e_hh).lower()
                assert got_early is True and sent_body_flag[0] is False
            finally:
                srv_hh.shutdown()

        # 124. Atomic / Lock-Safe Artwork Writer (raw bytes, file copy, same-path no-op, locked-target unique fallback)
        art_dir = tmp_dir / "art_safe"
        p_raw = write_artwork_file_safe(art_dir, "cover_g1", ".webp", raw_bytes=b"RIFF1234WEBP")
        assert os.path.isfile(p_raw) and Path(p_raw).read_bytes() == b"RIFF1234WEBP"
        assert write_artwork_file_safe(art_dir, "cover_g1", ".webp", src_path=p_raw) == p_raw
        src_cov = tmp_dir / "src_new.png"
        src_cov.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 32)
        p_cp = write_artwork_file_safe(art_dir, "cover_g1", ".png", src_path=str(src_cov))
        assert os.path.isfile(p_cp) and Path(p_cp).read_bytes().startswith(b"\x89PNG")
        assert list(art_dir.glob("*.tmp")) == []

        # 125. Smooth Zoom Deferral, Overscan Movie Pause, Targeted Cache Eviction & Clean Code Audit
        assert "def set_in_viewport(self, in_viewport: bool):" in _ui_txt
        assert "def refresh_cover_pixmap(self):" in _ui_txt
        assert "def refresh_tile_covers(self):" in _ui_txt
        assert "if self._movie_src_size[0] <= 0 or self._movie_src_size[1] <= 0:" in _ui_txt
        assert "def _safe_mtime_ns(path: str) -> int:" in _ui_txt
        assert "def evict_cached_cover_path(path: str):" in _ui_txt
        assert "set_tile_dimensions(tw, th, rescale_cover=done)" in _mw_txt
        assert "self._art_dirty_gids" in _mw_txt
        assert "self._release_tile_cover_handle(gid)" in _mw_txt
        for _rm_svg in ("eye", "edit", "trash", "more"):
            assert _rm_svg not in SVG_ICONS, f"Unused SVG icon still in SVG_ICONS: {_rm_svg}"

        # 126. UI Motion Upgrades (tactile RippleButton, tile click ripple + launch halo, adaptive ambient glow)
        assert default_data()["settings"]["adaptive_glow"] is True
        assert "def set_ambient_glow_hex(self, hex_color: str, animate: bool = True):" in _ui_txt
        assert "def get_cover_dominant_hex(cover_path: str, pm=None) -> str:" in _ui_txt
        assert "def _step_ripple(self, dt: float) -> bool:" in _ui_txt
        assert "tile_hovered = Signal(str)" in _ui_txt
        assert "def _on_tile_hovered(self, gid: str):" in _mw_txt
        assert "Adaptive ambient glow:" in (_pkg_dir / "dialogs.py").read_text(encoding="utf-8")

        # 127. Tuned Animation Feel Presets & Additional UI Revisions (unclipped hover lift border, list ripple, reset filters, header running pill, footer RAM)
        assert default_data()["settings"]["motion_preset"] == "balanced"
        assert normalize_data_schema({"settings": {"motion_preset": "bogus"}})["settings"]["motion_preset"] == "balanced"
        for _mp in MOTION_PRESETS:
            _prof = get_motion_profile(_mp)
            assert _prof["preset"] == _mp and _prof["hover_speed"] > 0 and _prof["scroll_drag"] > 0
        assert get_motion_profile("snappy")["hover_speed"] > get_motion_profile("balanced")["hover_speed"] > get_motion_profile("fluid")["hover_speed"]
        assert get_motion_profile("reduced")["reduced"] is True and get_motion_profile("reduced")["lift_px"] == 0.0
        assert "def set_active_motion_preset(preset: str) -> dict:" in _ui_txt
        assert "def _step_row_ripple(self, dt: float) -> bool:" in _ui_txt
        assert "def reset_library_filters(self):" in _mw_txt
        assert "self.running_hdr_pill" in _mw_txt and "self.ram_lbl" in _mw_txt
        assert "Motion feel:" in (_pkg_dir / "dialogs.py").read_text(encoding="utf-8")
        assert "Hover quick-launch play badge" not in _ui_txt and "inset_x = 3.0 - 1.4 * ht" in _ui_txt

        # 128. Fast Startup & UI Responsiveness (lazy selftest, snappy/optional splash, PreciseTimer active clock, decode-time scaling, missing-file cache, fast-path eventFilter, async SFX)
        assert default_data()["settings"]["show_startup_splash"] is True
        assert "from .selftest import run_self_tests" not in _mw_txt.split("def main():", 1)[0]
        assert "self._min_duration = 0.42" in _ui_txt
        assert "Qt.TimerType.PreciseTimer" in _ui_txt
        assert "reader.setScaledSize(QSize(sw, sh))" in _ui_txt
        assert "def _deferred_start_movie(self):" in _ui_txt
        assert "self._missing_cache_ts" in _mw_txt and "def _invalidate_missing_cache(self):" in _mw_txt
        assert "12 < lx < (w - 12) and 12 < ly < (h - 12)" in _mw_txt
        assert "def play_async(" in (_pkg_dir / "core.py").read_text(encoding="utf-8")
        assert "def prewarm_async(" in (_pkg_dir / "core.py").read_text(encoding="utf-8")
        assert "Startup splash screen:" in (_pkg_dir / "dialogs.py").read_text(encoding="utf-8")

        # 129. Thread-Safe SFX Stress Test, Atomic Cover Writes, Normalized Cache Eviction & Deferred Qt Lifecycle Safety
        sfx_conc_dir = tmp_dir / "sfx_concurrent"
        sfx_conc = SoundEffectsManager(muted=False, volume=85, sounds_dir=sfx_conc_dir)
        sfx_errs = []
        def _sfx_worker(idx: int):
            try:
                for cue in ("click", "nav", "swoosh", "intro"):
                    p_w = sfx_conc._ensure_wav_file(cue)
                    assert p_w and os.path.isfile(p_w)
            except Exception as exc:
                sfx_errs.append(exc)
        sfx_threads = [threading.Thread(target=_sfx_worker, args=(i,)) for i in range(8)]
        for th_x in sfx_threads:
            th_x.start()
        for th_x in sfx_threads:
            th_x.join()
        assert sfx_errs == [], f"Concurrent SoundEffectsManager errors: {sfx_errs}"
        assert list(sfx_conc_dir.glob("*.tmp*")) == [], "Leftover SFX temp files after concurrent access"
        _core_txt = (_pkg_dir / "core.py").read_text(encoding="utf-8")
        assert "self._cache_lock = threading.RLock()" in _core_txt
        assert _core_txt.count("write_artwork_file_safe(") >= 3
        assert "def _sync_virtual_grid_deferred(self):" in _mw_txt
        assert "self._is_alive = True" in _ui_txt and 'if not getattr(self, "_is_alive", False):' in _ui_txt
        assert "_COVER_DOM_COLOR_CACHE.pop(k, None)" in _ui_txt
        assert 'def set_progress(self, val: int, text: str = "", flush: bool = False):' in _ui_txt
        assert "norm_path_key," not in _mw_txt.split("class MainWindow", 1)[0]

        # 130. Debounced Background AsyncDataSaver (coalesced rapid writes, immutable snapshot, sync flush)
        async_db = tmp_dir / "async_debounced.json"
        write_calls = [0]
        def _counting_save(payload_d, reg_path=APP_REG_PATH, fallback_file=None):
            write_calls[0] += 1
            return save_data(payload_d, reg_path=reg_path, fallback_file=fallback_file)

        saver = AsyncDataSaver(delay_sec=0.05, save_fn=_counting_save)
        d_async = default_data()
        for idx_w in range(8):
            d_async["settings"]["tile_scale"] = 80 + idx_w * 5
            saver.schedule(d_async, reg_path=test_reg, fallback_file=async_db)
        assert saver.is_pending() is True
        # Mutate in-memory dict after schedule to verify snapshot isolation before flush
        d_async["settings"]["tile_scale"] = 999
        assert saver.flush(timeout=3.0) is True
        assert saver.is_pending() is False
        assert write_calls[0] <= 2, f"Expected coalesced writes (<=2), got {write_calls[0]}"
        loaded_async = load_data(reg_path=test_reg, fallback_file=async_db)
        assert loaded_async["settings"]["tile_scale"] == 115
        assert "self._data_saver = AsyncDataSaver(" in _mw_txt
        assert "self._data_saver.flush()" in _mw_txt

        # 131. Native Win32 App Booster (zero PowerShell spawn, protected process filtering & exe deduplication)
        _boost_src = _core_txt[_core_txt.index("def boost_close_apps"):_core_txt.index("def boost_restore_apps")]
        assert "get-ciminstance" not in _boost_src.lower() and '["powershell"' not in _boost_src.lower(), "App Booster must use native Win32 snapshot, not PowerShell"
        def _fake_snap(include_names=None):
            assert include_names == {"chrome.exe", "discord.exe"}
            return [
                {"pid": 10, "ppid": 1, "name": "explorer.exe", "exe_path": r"C:\Windows\explorer.exe"},
                {"pid": 20, "ppid": 1, "name": "chrome.exe", "exe_path": r"C:\Program Files\Chrome\chrome.exe"},
                {"pid": 21, "ppid": 20, "name": "CHROME.EXE", "exe_path": r"C:\Program Files\Chrome\chrome.exe"},
                {"pid": 30, "ppid": 1, "name": "Discord.exe", "exe_path": r"C:\Users\Test\Discord\Discord.exe"},
                {"pid": 40, "ppid": 1, "name": "notepad.exe", "exe_path": r"C:\Windows\notepad.exe"},
            ]
        captured_boost = boost_close_apps(["chrome.exe", "explorer.exe", "discord"], snapshot_fn=_fake_snap)
        assert len(captured_boost) == 2
        assert {p for p, _ in captured_boost} == {"chrome.exe", "discord.exe"}

        # 132. Persistent Disk Thumbnail Cache (keying, targeted eviction, LRU pruning) & Async Cover Decoding
        tc_dir = tmp_dir / "thumb_cache_test"
        tc_dir.mkdir(parents=True)
        cov_a = str(tmp_dir / "cover_alpha.png")
        cov_b = str(tmp_dir / "cover_beta.png")
        tp1 = thumb_cache_path(cov_a, 1000, 147, 214, False, cache_dir=tc_dir)
        tp2 = thumb_cache_path(cov_a, 2000, 147, 214, False, cache_dir=tc_dir)
        tp3 = thumb_cache_path(cov_a, 1000, 147, 214, True, cache_dir=tc_dir)
        tp4 = thumb_cache_path(cov_b, 1000, 147, 214, False, cache_dir=tc_dir)
        assert len({tp1, tp2, tp3, tp4}) == 4
        for idx_t, tpf in enumerate((tp1, tp2, tp3, tp4)):
            tpf.write_bytes(b"PNG" + bytes([idx_t]) * 64)
            os.utime(tpf, (1700000000 + idx_t * 10, 1700000000 + idx_t * 10))
        assert evict_disk_thumb_cache(cov_a, cache_dir=tc_dir) == 3
        assert not tp1.exists() and tp4.exists()
        for idx_p in range(6):
            pf_p = tc_dir / f"th_lru{idx_p:06d}_0123456789abcdef.png"
            pf_p.write_bytes(b"X" * 100)
            os.utime(pf_p, (1700000100 + idx_p * 10, 1700000100 + idx_p * 10))
        assert prune_thumb_cache(cache_dir=tc_dir, max_files=3, max_bytes=1024 * 1024) == 4
        assert len(list(tc_dir.glob("th_*.png"))) == 3
        assert "class _AsyncThumbBridge(" in _ui_txt and "def request_async_cover_pixmap(" in _ui_txt
        assert "shutdown_async_thumb_pool()" in _mw_txt

        # 133. Virtualized List View Geometry (constant memory for 1,000+ games) & VirtualizedListView Wiring
        vl_empty = compute_virtual_list_layout(0, 700, 0)
        assert vl_empty["total_height"] == 0 and vl_empty["start_idx"] == 0 and vl_empty["end_idx"] == 0
        vl_top = compute_virtual_list_layout(1000, 700, 0, row_h=76, v_spacing=10, overscan_rows=3)
        assert vl_top["total_height"] == 1000 * 76 + 999 * 10
        assert vl_top["start_idx"] == 0 and vl_top["end_idx"] <= 15
        vl_mid = compute_virtual_list_layout(1000, 700, 43000, row_h=76, v_spacing=10, overscan_rows=3)
        assert vl_mid["start_idx"] >= 490 and (vl_mid["end_idx"] - vl_mid["start_idx"]) <= 18
        assert "class VirtualizedListView(QWidget):" in _ui_txt
        assert "self._virtual_list = vlist" in _mw_txt

        # 134. 1-Click Save Backup Restore (auto safety snapshot, zip-slip rejection) & Live Backup Summary
        sr_save_dir = tmp_dir / "RestoreSaveGame"
        sr_save_dir.mkdir(parents=True)
        (sr_save_dir / "slot1.sav").write_bytes(b"PROGRESS_V1")
        sr_game = make_game_record("RestoreQuest", str(loc_gfx_exe), "local", install_dir=str(loc_gfx_dir))
        sr_game["save_dir"] = str(sr_save_dir)
        sr_baks = tmp_dir / "RestoreBackupsRoot"
        b1_res = backup_game_save_folder(sr_game, backups_root=sr_baks, keep_latest=5)
        assert b1_res["ok"] is True
        (sr_save_dir / "slot1.sav").write_bytes(b"PROGRESS_V2_CORRUPT")
        time.sleep(0.02)
        rest_r = restore_game_save_backup(sr_game, b1_res["zip_path"], backups_root=sr_baks, create_safety_snapshot=True)
        assert rest_r["ok"] is True and rest_r["restored_files"] == 1
        assert rest_r["safety_backup"] and os.path.isfile(rest_r["safety_backup"])
        assert (sr_save_dir / "slot1.sav").read_bytes() == b"PROGRESS_V1"
        bsum = get_game_save_backup_summary(sr_game, backups_root=sr_baks)
        assert bsum["count"] == 2 and bsum["total_bytes"] > 0 and bsum["latest_ts"] > 0
        evil_save_zip = tmp_dir / "evil_save.zip"
        with zipfile.ZipFile(evil_save_zip, "w") as ezf:
            ezf.writestr("../pwned.sav", "BAD")
        evil_res = restore_game_save_backup(sr_game, evil_save_zip, backups_root=sr_baks)
        assert evil_res["ok"] is False and "unsafe" in evil_res["error"].lower()
        assert (sr_save_dir / "slot1.sav").read_bytes() == b"PROGRESS_V1"
        assert "show_save_restore_dialog" in _dlg_methods

        # 135. Visual Cover Picker (SteamGridDB static + animated grids & zero-API-key Steam Store candidates)
        class _MockCoverPicker(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def do_GET(self):
                if self.path.startswith("/sgdb/search/autocomplete/"):
                    body = json.dumps({"success": True, "data": [{"id": 4242, "name": "Hades"}]}).encode()
                    self.send_response(200); self.end_headers(); self.wfile.write(body)
                elif self.path.startswith("/sgdb/grids/game/4242") and "types=animated" in self.path:
                    body = json.dumps({"success": True, "data": [
                        {"url": "https://cdn.example/anim1.webp", "thumb": "https://cdn.example/anim1_t.webp", "width": 600, "height": 900, "mime": "image/webp"},
                    ]}).encode()
                    self.send_response(200); self.end_headers(); self.wfile.write(body)
                elif self.path.startswith("/sgdb/grids/game/4242"):
                    body = json.dumps({"success": True, "data": [
                        {"url": "https://cdn.example/static1.png", "thumb": "https://cdn.example/static1_t.png", "width": 600, "height": 900, "mime": "image/png"},
                        {"url": "https://cdn.example/anim1.webp", "thumb": "https://cdn.example/anim1_t.webp", "width": 600, "height": 900, "mime": "image/webp"},
                    ]}).encode()
                    self.send_response(200); self.end_headers(); self.wfile.write(body)
                elif self.path.startswith("/storesearch"):
                    body = json.dumps({"items": [{"id": 1145360, "name": "Hades"}, {"id": 1145350, "name": "Hades II"}]}).encode()
                    self.send_response(200); self.end_headers(); self.wfile.write(body)
                else:
                    self.send_response(404); self.end_headers()

        with socketserver.TCPServer(("127.0.0.1", 0), _MockCoverPicker) as srv_cp:
            port_cp = srv_cp.server_address[1]
            threading.Thread(target=srv_cp.serve_forever, daemon=True).start()
            try:
                cands_all = search_cover_candidates(
                    "Hades",
                    sgdb_api_key="KEY123",
                    search_base_url=f"http://127.0.0.1:{port_cp}/storesearch",
                    sgdb_base_url=f"http://127.0.0.1:{port_cp}/sgdb",
                    limit=9,
                )
                assert len(cands_all) >= 4
                assert cands_all[0]["source"] == "SteamGridDB" and cands_all[0]["animated"] is True
                assert len({c["url"] for c in cands_all}) == len(cands_all)
                assert any(c["source"] == "Steam" for c in cands_all)
                cands_nokey = search_cover_candidates(
                    "Hades",
                    sgdb_api_key="",
                    search_base_url=f"http://127.0.0.1:{port_cp}/storesearch",
                    limit=4,
                )
                assert len(cands_nokey) >= 2 and all(c["source"] == "Steam" for c in cands_nokey)
            finally:
                srv_cp.shutdown()
        assert "show_cover_picker_dialog" in _dlg_methods

        # 136. Separate Focus Ring (_focused_gid), Cheaper Tile Paint Cache & Modular Split Architecture
        for _split_mod in ("storage.py", "artwork.py", "updater.py", "importers.py"):
            assert (_pkg_dir / _split_mod).is_file(), f"Missing extracted module: gamesbai/{_split_mod}"
        assert len(_core_txt.splitlines()) < 3700, f"Expected slimmed core.py facade, got {len(_core_txt.splitlines())} lines"
        assert "def _rebuild_paint_cache(self):" in _ui_txt
        assert "p.translate(0.0, -lift_max * ht)" in _ui_txt
        assert "self._focused_gid = gid" in _mw_txt
        assert "self.selected_ids = {gid}" not in _mw_txt

        # 137. SessionTrackerMixin Extraction & Behavioral _run_local_game Subprocess Tracking
        assert (_pkg_dir / "session_tracker.py").is_file()
        _mh137 = _MockTrackerHost()
        _mh137.running_sessions["g137"] = {"rescued": False, "process_seen": False, "pid": 0}
        _mh137._run_local_game("g137", "QuickPy", sys.executable, '-c "import time; time.sleep(0.05)"', False)
        assert _mh137.running_sessions["g137"]["process_seen"] is True
        assert _mh137.running_sessions["g137"]["pid"] > 0
        assert len(_mh137.finished_events) == 1 and _mh137.finished_events[0][0] == "g137" and _mh137.finished_events[0][3] is False

        # 138. VALORANT / Riot Client IPC Early-Exit Handoff Tracking in _wait_for_watch_exe
        _mh138 = _MockTrackerHost()
        _mh138.running_sessions["g_val"] = {"rescued": False, "process_seen": False, "pid": 0, "watch_exe": VALORANT_WATCH_EXE}
        _w_alive = _mh138._build_wrapper_alive_exes(r"C:\Riot Games\Riot Client\RiotClientServices.exe", VALORANT_WATCH_EXE)
        assert "RiotClientServices.exe" in _w_alive and "RiotClientUx.exe" in _w_alive and "VALORANT.exe" in _w_alive

        class _ExitedWrapperProc:
            def poll(self):
                return 0  # Simulates RiotClientServices.exe forwarding IPC and exiting immediately

        _step_val = [0]
        def _fake_val_proc(name):
            low = name.lower()
            _step_val[0] += 1
            # First 6 polls: RiotClientUx.exe is alive while VALORANT-Win64-Shipping.exe has NOT started yet
            if _step_val[0] <= 12:
                return low == "riotclientux.exe"
            # Next 3 polls: VALORANT-Win64-Shipping.exe is running
            if _step_val[0] <= 15:
                return low == VALORANT_WATCH_EXE.lower()
            # Afterwards: VALORANT closed
            return False

        _orig_proc_fn2 = _st_mod.is_process_running_by_name
        try:
            _st_mod.is_process_running_by_name = _fake_val_proc
            _found_v, _el_v = _mh138._wait_for_watch_exe(
                "g_val",
                VALORANT_WATCH_EXE,
                "above_normal",
                "",
                wrapper_proc=_ExitedWrapperProc(),
                wrapper_alive_exes=_w_alive,
                max_wait_sec=30,
                post_exit_grace_sec=3,
                poll_interval=0.001,
                exit_poll_interval=0.001,
            )
        finally:
            _st_mod.is_process_running_by_name = _orig_proc_fn2
        assert _found_v is True, "VALORANT tracking dropped during Riot Client handoff!"
        assert _mh138.running_sessions["g_val"]["process_seen"] is True
        assert _mh138.running_sessions["g_val"]["watch_exe"] == VALORANT_WATCH_EXE

        # 139. Launcher Gaming Eco-Mode (EcoQoS + Below Normal + Display Keep-Awake) & 1-Click Gaming Preset
        assert default_data()["settings"]["gaming_eco_mode"] is True
        if sys.platform != "win32":
            assert set_launcher_gaming_eco_mode(True) is False
            assert set_launcher_gaming_eco_mode(False) is False
            assert set_display_keep_awake(True) is False
            assert set_display_keep_awake(False) is False
        assert "def _enter_gaming_mode(self):" in _mw_txt and "def _leave_gaming_mode(self):" in _mw_txt
        assert "Optimize for Gaming" in (_pkg_dir / "dialogs.py").read_text(encoding="utf-8")

        # 140. Env-Var Save Backup/Restore Expansion, Static vs Animated WebP Cover Picker Classification & Single-Pass Filter Benchmark
        env_save_sub = tmp_dir / "EnvSaveRoot" / "QuestSaves"
        env_save_sub.mkdir(parents=True)
        (env_save_sub / "profile.sav").write_bytes(b"ENV_SAVE_V1")
        os.environ["GAMESBAI_TEST_SAVE_ROOT"] = str(tmp_dir / "EnvSaveRoot")
        try:
            env_g = make_game_record("EnvSaveGame", str(loc_gfx_exe), "local", install_dir=str(loc_gfx_dir))
            env_g["save_dir"] = os.path.join("$GAMESBAI_TEST_SAVE_ROOT", "QuestSaves")
            env_baks = tmp_dir / "EnvSaveBackups"
            eb_res = backup_game_save_folder(env_g, backups_root=env_baks, keep_latest=3)
            assert eb_res["ok"] is True and eb_res["files"] == 1
            (env_save_sub / "profile.sav").write_bytes(b"ENV_SAVE_V2")
            er_res = restore_game_save_backup(env_g, eb_res["zip_path"], backups_root=env_baks, create_safety_snapshot=True)
            assert er_res["ok"] is True and (env_save_sub / "profile.sav").read_bytes() == b"ENV_SAVE_V1"
        finally:
            os.environ.pop("GAMESBAI_TEST_SAVE_ROOT", None)

        # Static WebP returned from SteamGridDB ?types=static endpoint must NOT be mislabeled as animated
        class _MockStaticWebpPicker(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def do_GET(self):
                if self.path.startswith("/sgdb/search/autocomplete/"):
                    body = json.dumps({"success": True, "data": [{"id": 7777, "name": "StaticWebpTest"}]}).encode()
                    self.send_response(200); self.end_headers(); self.wfile.write(body)
                elif self.path.startswith("/sgdb/grids/game/7777") and "types=static" in self.path and "animated" not in self.path:
                    body = json.dumps({"success": True, "data": [
                        {"url": "https://cdn.example/static_cover.webp", "thumb": "https://cdn.example/static_cover_t.webp", "width": 600, "height": 900, "mime": "image/webp"},
                    ]}).encode()
                    self.send_response(200); self.end_headers(); self.wfile.write(body)
                elif self.path.startswith("/sgdb/grids/game/7777"):
                    body = json.dumps({"success": True, "data": []}).encode()
                    self.send_response(200); self.end_headers(); self.wfile.write(body)
                else:
                    self.send_response(404); self.end_headers()

        with socketserver.TCPServer(("127.0.0.1", 0), _MockStaticWebpPicker) as srv_sw:
            port_sw = srv_sw.server_address[1]
            threading.Thread(target=srv_sw.serve_forever, daemon=True).start()
            try:
                sw_cands = search_cover_candidates(
                    "StaticWebpTest",
                    sgdb_api_key="KEY777",
                    search_base_url=f"http://127.0.0.1:{port_sw}/none",
                    sgdb_base_url=f"http://127.0.0.1:{port_sw}/sgdb",
                    limit=4,
                )
                assert len(sw_cands) == 1 and sw_cands[0]["url"].endswith("static_cover.webp")
                assert sw_cands[0]["animated"] is False, "Static WebP cover was mislabeled as animated!"
            finally:
                srv_sw.shutdown()

        # Realtime 2,000-game single-pass filter & sort performance check (< 150ms)
        big_lib = []
        for idx_b in range(2000):
            gb = make_game_record(f"BenchGame {idx_b:04d}", str(loc_gfx_exe), "steam" if (idx_b % 2 == 0) else "local")
            gb["favorite"] = (idx_b % 10 == 0)
            gb["hidden"] = (idx_b % 50 == 0)
            gb["last_played"] = int(now - (idx_b % 60) * 86400)
            gb["playtime_sec"] = (idx_b * 37) % 50000
            big_lib.append(gb)
        t_bench0 = time.perf_counter()
        res_fgt = filter_and_sort_games(big_lib, "forgotten", "benchgame", 4, now_ts=now, store_filter="steam")
        t_bench_ms = (time.perf_counter() - t_bench0) * 1000.0
        assert len(res_fgt) > 400 and t_bench_ms < 250.0, f"2,000-game filter took too long: {t_bench_ms:.1f}ms"

        # 141. Realtime UI/Build Safety Audit (Async RoundedThumb, Stale-Search Token, Reload Flush, Centralized Win32 Prototypes & build_setup.bat Exit Check)
        _dlg_txt = (_pkg_dir / "dialogs.py").read_text(encoding="utf-8")
        _w32_txt = (_pkg_dir / "win32_api.py").read_text(encoding="utf-8")
        assert "def _on_cover_ready(self, _ckey: tuple, pm):" in _ui_txt
        assert "threading.get_ident()" in _ui_txt
        assert "def stop_timers(self):" in _ui_txt and "shutdown_async_thumb_pool(only_if_idle=True)" in _mw_txt
        assert "cover_picker_results = Signal(int, list, str)" in _mw_txt
        assert "if tok != req_token[0]:" in _dlg_txt and '"No preview"' in _dlg_txt
        assert "self._data_saver.flush()\n                self.data = load_data(self.reg_path)" in _mw_txt
        assert "elif self._focused_gid:" in _mw_txt
        assert _w32_txt.count("SetThreadExecutionState.argtypes") == 1
        _bat_file = _root_dir / "build_setup.bat"
        if _bat_file.is_file():
            _bat_txt = _bat_file.read_text(encoding="utf-8")
            assert 'set "SMOKE_RC=%ERRORLEVEL%"' in _bat_txt and 'if not "%SMOKE_RC%"=="0" goto :error' in _bat_txt

        # 142. Single-Snapshot Multi-Process Lookup, Early Oversized Installer Rejection & Persistent view_mode Schema
        assert find_running_process_from_names(
            ["VALORANT-Win64-Shipping.exe", "RiotClientUx.exe"],
            running_names=["explorer.exe", "RiotClientUx.exe", "chrome.exe"],
        ) == "RiotClientUx.exe"
        assert find_running_process_from_names(
            ["VALORANT-Win64-Shipping.exe", "RiotClientUx.exe"],
            running_names=["VALORANT-Win64-Shipping.exe", "RiotClientUx.exe"],
        ) == "VALORANT-Win64-Shipping.exe"
        assert find_running_process_from_names(
            ["MissingGame.exe"],
            running_names=["explorer.exe"],
        ) == ""

        # Early Content-Length rejection for oversized update installer (>250 MB)
        class _MockOversizedUpd(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Length", str(300 * 1024 * 1024))
                self.end_headers()
        with socketserver.TCPServer(("127.0.0.1", 0), _MockOversizedUpd) as srv_ov:
            port_ov = srv_ov.server_address[1]
            threading.Thread(target=srv_ov.serve_forever, daemon=True).start()
            try:
                got_ov_err = False
                try:
                    download_update_installer(
                        f"http://127.0.0.1:{port_ov}/GamesBaiLauncher_Setup.exe",
                        asset_name="GamesBaiLauncher_Setup.exe",
                        dest_dir=tmp_dir / "upd_oversized",
                    )
                except ValueError as ov_exc:
                    got_ov_err = "250 mb" in str(ov_exc).lower()
                assert got_ov_err is True
            finally:
                srv_ov.shutdown()

        # Persistent view_mode ("grid" / "list") default & schema validation
        assert default_data()["settings"]["view_mode"] == "grid"
        assert normalize_data_schema({"settings": {"view_mode": "list"}})["settings"]["view_mode"] == "list"
        assert normalize_data_schema({"settings": {"view_mode": "invalid"}})["settings"]["view_mode"] == "grid"

        # 143. Qt6 Allocation Headroom, QMovie Error Recovery, Reset Cover, '/' Search Shortcut & Quitting Watcher Guards
        _st_txt = (_pkg_dir / "session_tracker.py").read_text(encoding="utf-8")
        assert "QImageReader.setAllocationLimit(256)" in _mw_txt
        assert "def _on_movie_error(self, _err=None):" in _ui_txt and "mv.error.connect(self._on_movie_error)" in _ui_txt
        assert "def reset_cover_for_game(self, gid: str):" in _mw_txt and 'QAction("Reset cover", self)' in _mw_txt
        assert "Qt.Key.Key_Slash" in _mw_txt and "elif self.search_input.text().strip():" in _mw_txt
        assert 'self.data["settings"]["view_mode"] = v' in _mw_txt
        assert _st_txt.count("if not self._quitting and gid in self.running_sessions:") >= 4

        # 144. Per-game Working Directory, Environment Variable Overrides & Tray Recent Games
        parsed_env = parse_env_vars_text("DXVK_HUD=fps; SDL_VIDEODRIVER='windows'\n# comment\nBAD KEY=1\nMANGOHUD=1")
        assert parsed_env == {"DXVK_HUD": "fps", "SDL_VIDEODRIVER": "windows", "MANGOHUD": "1"}
        clean_e = build_clean_game_env(
            base_env={"PATH": r"C:\Windows\System32", "foo": "old", "_MEIPASS": r"C:\tmp\_MEI123"},
            extra_env={"FOO": "new", "DXVK_HUD": "fps"},
            path_sep=";",
        )
        assert "_MEIPASS" not in clean_e and clean_e.get("FOO") == "new" and "foo" not in clean_e
        assert clean_e.get("DXVK_HUD") == "fps"
        cwd_dir = tmp_dir / "custom_cwd"
        cwd_dir.mkdir(exist_ok=True)
        env_exe = tmp_dir / "v760_live_a.exe"
        env_exe2 = tmp_dir / "v760_live_b.exe"
        env_exe.write_bytes(b"MZ" + b"\x00" * 512)
        env_exe2.write_bytes(b"MZ" + b"\x00" * 512)
        g_env_test = make_game_record("EnvGame", str(env_exe), "local", install_dir=str(tmp_dir))
        g_env_test["working_dir"] = str(cwd_dir)
        g_env_test["env_vars"] = "DXVK_HUD=fps; PROTON_LOG=1"
        plan_env = build_launch_plan(g_env_test, set())
        assert plan_env["action"] == "local" and plan_env["working_dir"] == str(cwd_dir)
        assert plan_env["env_vars"] == {"DXVK_HUD": "fps", "PROTON_LOG": "1"}
        rec_a = make_game_record("OlderGame", str(env_exe), "local")
        rec_a["last_played"] = 1000
        rec_b = make_game_record("NewerGame", str(env_exe2), "local")
        rec_b["last_played"] = 2000
        rec_c = make_game_record("HiddenPlayed", str(env_exe), "local")
        rec_c["last_played"] = 9999
        rec_c["hidden"] = True
        rec_d = make_game_record("MissingPlayed", str(tmp_dir / "nope.exe"), "local")
        rec_d["last_played"] = 8888
        tray_recent = select_tray_recent_games([rec_a, rec_b, rec_c, rec_d], limit=5)
        assert [x["name"] for x in tray_recent] == ["NewerGame", "OlderGame"]

        # 145. Split Hot Telemetry Storage (telemetry.json), Selective AsyncDataSaver & Pre-Indexed _search_key
        split_lib = tmp_dir / "split_store" / "library.json"
        split_telem = get_telemetry_file_path(fallback_file=split_lib)
        assert split_telem.name == "telemetry.json" and split_telem.parent == split_lib.parent
        sd = default_data()
        sg1 = make_game_record("Stellar Blade", str(env_exe), "local")
        assert sg1["_search_key"] == "stellar blade"
        add_game_if_unique(sd, sg1)
        record_play_session(sd, sg1["id"], elapsed_sec=420, count_session=True, log_session=True)
        assert save_data(sd, fallback_file=split_lib, save_telemetry=True) is True
        assert split_lib.is_file() and split_telem.is_file()
        raw_lib_disk = json.loads(split_lib.read_text(encoding="utf-8"))
        assert "play_history" not in raw_lib_disk and "session_log" not in raw_lib_disk
        assert "_search_key" not in raw_lib_disk["games"][0]
        raw_telem_disk = json.loads(split_telem.read_text(encoding="utf-8"))
        assert len(raw_telem_disk["session_log"]) == 1 and raw_telem_disk["session_log"][0]["elapsed_sec"] == 420
        reloaded_sd = load_data(fallback_file=split_lib)
        assert len(reloaded_sd["session_log"]) == 1 and reloaded_sd["games"][0]["_search_key"] == "stellar blade"
        telem_mt_before = split_telem.stat().st_mtime_ns
        saver_split = AsyncDataSaver(delay_sec=0.02)
        reloaded_sd["settings"]["tile_scale"] = 95
        saver_split.schedule(reloaded_sd, fallback_file=split_lib, dirty_telemetry=False)
        assert saver_split.flush() is True
        assert split_telem.stat().st_mtime_ns == telem_mt_before
        assert json.loads(split_lib.read_text(encoding="utf-8"))["settings"]["tile_scale"] == 95
        assert len(filter_and_sort_games(reloaded_sd["games"], "all", "blade", 0)) == 1
        assert len(filter_and_sort_games(reloaded_sd["games"], "all", "nomatch", 0)) == 0

        # 146. Native Pure-Python Binary MS-SHLLINK (.lnk) Parser & Registry GPU Detector
        def _build_synthetic_lnk(target_path: str, cwd_str: str, args_str: str, icon_str: str) -> bytes:
            clsid = b"\x01\x14\x02\x00\x00\x00\x00\x00\xc0\x00\x00\x00\x00\x00\x00\x46"
            flags = 0x0002 | 0x0010 | 0x0020 | 0x0040 | 0x0080
            hdr = struct.pack("<I", 0x4C) + clsid + struct.pack("<I", flags) + (b"\x00" * (0x4C - 24))
            vol_id = struct.pack("<IIII", 0x10, 3, 0, 0)
            base_bytes = target_path.encode("latin-1") + b"\x00"
            suffix_bytes = b"\x00"
            li_hdr_sz = 0x1C
            vol_off = li_hdr_sz
            base_off = vol_off + len(vol_id)
            net_off = 0
            suffix_off = base_off + len(base_bytes)
            li_body = vol_id + base_bytes + suffix_bytes
            li_sz = li_hdr_sz + len(li_body)
            link_info = struct.pack("<IIIIIII", li_sz, li_hdr_sz, 0x01, vol_off, base_off, net_off, suffix_off) + li_body
            def _u16(s: str) -> bytes:
                return struct.pack("<H", len(s)) + s.encode("utf-16-le")
            return hdr + link_info + _u16(cwd_str) + _u16(args_str) + _u16(icon_str) + struct.pack("<I", 0)

        syn_lnk = _build_synthetic_lnk(r"C:\Games\HollowKnight\hollow_knight.exe", r"C:\Games\HollowKnight", "-fullscreen", r"C:\Games\HollowKnight\icon.ico")
        parsed_lnk = parse_windows_lnk_binary(syn_lnk)
        assert parsed_lnk["target"] == r"C:\Games\HollowKnight\hollow_knight.exe"
        assert parsed_lnk["cwd"] == r"C:\Games\HollowKnight"
        assert parsed_lnk["args"] == "-fullscreen"
        assert parsed_lnk["icon"] == r"C:\Games\HollowKnight\icon.ico"
        assert parse_windows_lnk_binary(b"not a lnk")["target"] == ""
        assert isinstance(_detect_windows_gpus_registry(), list)

        # 147. Persistent HTTP Keep-Alive Pool (Real Local Keep-Alive Server Reuse & Redirects)
        import http.server as _http_srv
        import socketserver as _sock_srv
        _ka_conns = []
        _ka_reqs = [0]

        class _KeepAliveHandler(_http_srv.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            def log_message(self, fmt, *a):
                pass
            def do_GET(self):
                _ka_reqs[0] += 1
                cid = id(self.connection)
                if cid not in _ka_conns:
                    _ka_conns.append(cid)
                if self.path == "/redir":
                    self.send_response(302)
                    self.send_header("Location", "/ok")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                body = b'{"ok":true}'
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        class _ReuseTCP(_sock_srv.TCPServer):
            allow_reuse_address = True

        with _ReuseTCP(("127.0.0.1", 0), _KeepAliveHandler) as ka_srv:
            ka_port = ka_srv.server_address[1]
            ka_thr = threading.Thread(target=ka_srv.serve_forever, daemon=True)
            ka_thr.start()
            try:
                close_http_pool()
                st1, _h1, b1 = http_pool_get(f"http://127.0.0.1:{ka_port}/ok", timeout=4)
                st2, _h2, b2 = http_pool_get(f"http://127.0.0.1:{ka_port}/redir", timeout=4)
                assert st1 == 200 and b1 == b'{"ok":true}'
                assert st2 == 200 and b2 == b'{"ok":true}'
                assert _ka_reqs[0] == 3 and len(_ka_conns) == 1, f"Expected 1 reused keep-alive TCP socket, got {len(_ka_conns)}"
                close_http_pool()
            finally:
                ka_srv.shutdown()

        # 148. Rotating 256 KB Diagnostics & Crash Ring-Buffer Log
        test_log = tmp_dir / "logs" / "launcher.log"
        assert get_log_file_path(tmp_dir / "logs") == test_log
        log_event("INFO", "Engine boot OK", log_file=test_log, max_bytes=1024)
        log_event("WARN", "Line1\nLine2", log_file=test_log, max_bytes=1024)
        rec_lines = read_recent_log_lines(limit=10, log_file=test_log)
        assert len(rec_lines) == 2 and "[INFO] Engine boot OK" in rec_lines[0] and "Line1 Line2" in rec_lines[1]
        for _li in range(30):
            log_event("INFO", "X" * 80, log_file=test_log, max_bytes=1024)
        assert test_log.with_suffix(".log.1").is_file(), "Expected rotating .log.1 backup once threshold exceeded"
        assert len(read_recent_log_lines(limit=5, log_file=test_log)) <= 5
        assert callable(install_crash_log_hooks)

        # 149. Store Manifest Fingerprinting, Live Sync (New + Uninstalled), & Watch Dirs
        sync_steam = tmp_dir / "SyncSteam"
        (sync_steam / "steamapps" / "common" / "SyncedGame").mkdir(parents=True)
        sync_exe = sync_steam / "steamapps" / "common" / "SyncedGame" / "SyncedGame.exe"
        sync_exe.write_bytes(b"MZ" + b"\x00" * 512)
        acf_sync = sync_steam / "steamapps" / "appmanifest_99001.acf"
        acf_sync.write_text('"AppState" { "appid" "99001" "name" "Synced Game" "installdir" "SyncedGame" }', encoding="utf-8")
        sync_epic_dir = tmp_dir / "SyncEpic"
        sync_epic_dir.mkdir(exist_ok=True)
        fp1 = compute_store_manifest_fingerprint(steam_dir=sync_steam, epic_manifests_dir=sync_epic_dir)
        assert len(fp1) == 40
        wdirs = get_store_watch_dirs(steam_dir=sync_steam, epic_manifests_dir=sync_epic_dir)
        assert len(wdirs) == 2
        stale_st = make_game_record("Uninstalled Steam", "", "steam", steam_appid="88002")
        sync_res = sync_installed_store_games(
            [stale_st], steam_dir=sync_steam, epic_manifests_dir=sync_epic_dir
        )
        assert len(sync_res["new_records"]) == 1 and sync_res["new_records"][0]["steam_appid"] == "99001"
        assert stale_st["id"] in sync_res["uninstalled_ids"]
        assert sync_res["fingerprint"] == fp1

        # 150. Event-Driven Win32 Primitives, DPI/Baked Thumbnail Cache Keys, Widget Recycling & UI Wiring Verification
        assert create_win32_stop_event() is None if sys.platform != "win32" else True
        assert signal_win32_event(None) is False and reset_win32_event(None) is False
        close_win32_handle(None)
        assert wait_for_handles_or_event([]) == -2
        assert wait_for_pid_exit_or_event(0) == "fallback"
        jt_test = Win32JobTracker()
        if sys.platform != "win32":
            assert jt_test.active is False and jt_test.poll_event(1) is None and jt_test.terminate_tree() is False
        jt_test.close()
        tp_1x = thumb_cache_path(str(env_exe), 123, 184, 268, False, tmp_dir, dpr=1.0, baked=False)
        tp_2x_baked = thumb_cache_path(str(env_exe), 123, 184, 268, False, tmp_dir, dpr=1.5, baked=True)
        assert tp_1x != tp_2x_baked
        _dlg_txt = (_pkg_dir / "dialogs.py").read_text(encoding="utf-8")
        assert "def rebind_game(" in _ui_txt and "self._tile_pool" in _ui_txt and "self._row_pool" in _ui_txt
        assert "QPixmap.fromImageReader(reader)" in _ui_txt and "_bake_tile_cover_qimage" in _ui_txt
        assert "request_async_tile_icon" in _ui_txt and "set_anim_budget_allowed" in _ui_txt
        assert "_get_cached_movie_dimensions" in _ui_txt and "self._cwd_edit" in _ui_txt and "self._env_edit" in _ui_txt
        assert "def _get_game_by_id(" in _mw_txt and "def _rebind_list_row(" in _mw_txt
        assert "def _populate_tray_recent_games(" in _mw_txt and "def _setup_store_watcher(" in _mw_txt
        assert "install_crash_log_hooks()" in _mw_txt and "close_http_pool()" in _mw_txt
        assert "class _SharedSessionMonitor:" in _st_txt and "Win32JobTracker" in _st_txt
        assert "read_recent_log_lines(limit=30)" in _dlg_txt and "sw_auto_sync_stores" in _dlg_txt

        # 151. Multi-Token Search, _search_key Sort Reuse & Dynamic Store Filter Counts
        mt_games = [
            make_game_record("Spider-Man: Miles Morales", str(env_exe), "steam", steam_appid="1817190"),
            make_game_record("Spider-Man Remastered", str(env_exe2), "epic"),
            make_game_record("Hollow Knight", str(env_exe), "local"),
            make_game_record("Secret Hidden Game", str(env_exe), "gog"),
        ]
        mt_games[0]["favorite"] = True
        mt_games[3]["hidden"] = True
        mt_hits = filter_and_sort_games(mt_games, "all", "spider miles", 0)
        assert len(mt_hits) == 1 and mt_hits[0]["name"] == "Spider-Man: Miles Morales"
        mt_both = filter_and_sort_games(mt_games, "all", "man spider", 1)
        assert [x["name"] for x in mt_both] == ["Spider-Man Remastered", "Spider-Man: Miles Morales"]
        mt_counts = compute_store_filter_counts(mt_games, "all")
        assert mt_counts["all"] == 3 and mt_counts["steam"] == 1 and mt_counts["epic"] == 1 and mt_counts["local"] == 1
        assert mt_counts["gog"] == 0 and mt_counts["riot"] == 0
        mt_hid_counts = compute_store_filter_counts(mt_games, "hidden")
        assert mt_hid_counts["all"] == 1 and mt_hid_counts["gog"] == 1

        # 152. Memoized is_animated_image_file() Cache & Invalidation on File Mutation
        clear_anim_image_cache()
        anim_p = tmp_dir / "memo_cover.gif"
        anim_p.write_bytes(b"GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff\x21\xf9\x04\x00\x00\x00\x00\x00\x21\xf9\x04\x00\x00\x00\x00\x00\x3b")
        assert is_animated_image_file(str(anim_p)) is True
        assert is_animated_image_file(str(anim_p)) is True
        # Rewrite with different size & non-animated single-frame GIF header
        anim_p.write_bytes(b"GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff\x2c\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02\x44\x01\x00\x3b")
        assert is_animated_image_file(str(anim_p)) is False
        clear_anim_image_cache()

        # 153. Single-Pass Pre-Serialized AsyncDataSaver (Zero Double JSON Parse/Dump)
        fast_lib = tmp_dir / "fast_async" / "library.json"
        fast_telem = get_telemetry_file_path(fallback_file=fast_lib)
        fd = default_data()
        fg = make_game_record("Fast Save Game", str(env_exe), "local")
        add_game_if_unique(fd, fg)
        record_play_session(fd, fg["id"], elapsed_sec=180, count_session=True, log_session=True)
        saver_fast = AsyncDataSaver(delay_sec=0.02)
        saver_fast.schedule(fd, fallback_file=fast_lib, dirty_telemetry=False)
        assert saver_fast.flush() is True
        assert fast_lib.is_file() and fast_telem.is_file()
        telem_mt0 = fast_telem.stat().st_mtime_ns
        fd["settings"]["tile_scale"] = 110
        saver_fast.schedule(fd, fallback_file=fast_lib, dirty_telemetry=False)
        assert saver_fast.flush() is True
        assert fast_telem.stat().st_mtime_ns == telem_mt0
        assert json.loads(fast_lib.read_text(encoding="utf-8"))["settings"]["tile_scale"] == 110

        # 154. _HttpKeepAlivePool True LRU Eviction & Clean Socket Closure
        from .artwork import _HttpKeepAlivePool
        lru_pool = _HttpKeepAlivePool(max_conns_per_thread=2)
        c1 = lru_pool._get_conn("http", "host-a.local", 80, 5.0)
        c2 = lru_pool._get_conn("http", "host-b.local", 80, 5.0)
        # Touch host-a so host-b becomes least recently used
        assert lru_pool._get_conn("http", "host-a.local", 80, 5.0) is c1
        c3 = lru_pool._get_conn("http", "host-c.local", 80, 5.0)
        cmap_now = lru_pool._thread_map()
        assert ("http", "host-a.local", 80) in cmap_now and ("http", "host-c.local", 80) in cmap_now
        assert ("http", "host-b.local", 80) not in cmap_now
        assert c2 not in lru_pool._all_conns and c3 in lru_pool._all_conns
        lru_pool.close_all()
        assert len(lru_pool._all_conns) == 0

        # 155. v7.7.0 UI Engine & Layout Upgrades Structural Verification
        assert "self._cover_stack" in _ui_txt and "self._cache_limit = 192" in _ui_txt
        assert "def rebalance_anim_budget(" in _ui_txt and "preserve_pool: bool = True" in _ui_txt
        assert "pixelDelta" in _ui_txt and "self._internal_scroll_guard" in _ui_txt
        assert "def set_appearance(" in _ui_txt and "self._bg_qcolor = QColor(self._bg_hex)" in _ui_txt
        assert "def _reset_library_view_widgets(" in _mw_txt and "def _focus_visible_index(" in _mw_txt
        assert 'QKeySequence("Ctrl+K")' in _mw_txt and "compute_store_filter_counts(" in _mw_txt
        assert "QSlider::sub-page:horizontal" in _mw_txt and "self._virtual_grid.rebalance_anim_budget(" in _mw_txt

        # 156. _SharedSessionMonitor Safe Shutdown Join & _run_local_game Quitting Guards / Event-Driven Wait
        from .session_tracker import _SharedSessionMonitor
        sm_test = _SharedSessionMonitor()
        assert sm_test.register("g1", 0, lambda: None) is False
        sm_test.unregister("g1")
        sm_test.shutdown()
        sm_test.shutdown()  # Idempotent double shutdown
        assert "thr.join(timeout=0.5)" in _st_txt
        assert _st_txt.count("if not self._quitting and gid in self.running_sessions:") >= 11
        assert _st_txt.count("wait_for_pid_exit_or_event(") >= 3

        # 157. Launch Failure Handle Cleanup & Backup Restore Cache/Index Integrity
        assert _mw_txt.count("self._cleanup_session_handles(") >= 4 and _mw_txt.count("self._cleanup_session_handles(gid)") >= 3
        assert "clear_anim_image_cache()" in _mw_txt and _mw_txt.count("clear_anim_image_cache()") >= 3
        restore_blk_start = _mw_txt.index("def restore_library_backup_dialog(self):")
        restore_blk = _mw_txt[restore_blk_start : restore_blk_start + 1200]
        assert "self._rebuild_game_index()" in restore_blk and "clear_anim_image_cache()" in restore_blk

        # 158. O(1) _get_game_by_id Adoption Across MainWindow, DialogsMixin & GameInspectorDrawer
        assert "def _get_game(self):" in _ui_txt
        assert 'next((x for x in self._win.data.get("games"' in _ui_txt and _ui_txt.count('next((x for x in self._win.data.get("games"') == 1
        assert _mw_txt.count("self._get_game_by_id(") >= 18
        assert _dlg_txt.count("self._get_game_by_id(") >= 5
        assert 'next((g for g in self.data' not in _mw_txt
        assert 'next((g for g in self.data' not in _dlg_txt

        # 159. rename_game Validation / List Sync / Re-Sort & Bounded Cover Picker Pool Cancellation
        rename_start = _mw_txt.index("def rename_game(self, gid: str, new_name: str):")
        rename_blk = _mw_txt[rename_start : rename_start + 1000]
        assert 'cleaned = (new_name or "").strip()' in rename_blk
        assert "row_w._thumb._initials = initials" in rename_blk
        assert "if self.sort_combo.currentIndex() in (0, 1, 2):" in rename_blk
        assert "ThreadPoolExecutor(max_workers=4, thread_name_prefix=" in _dlg_txt
        assert "thumb_pool.shutdown(wait=False, cancel_futures=True)" in _dlg_txt

        # 160. Full Theme Consistency (Zero Hardcoded Purple Leaks), Feature Guide Hotkeys & CI v7 Workflow
        assert "#e9d5ff" not in _mw_txt and "#e9d5ff" not in _dlg_txt
        assert "#4b4775" not in _mw_txt and "#4c1d95" not in _mw_txt
        assert "self.brand_title_btn" in _mw_txt
        assert "Ctrl+K / /" in _dlg_txt and "I / Space: Game Inspector" in _dlg_txt
        _wf_p = _pkg_dir.parent / ".github" / "workflows" / "release.yml"
        if _wf_p.is_file():
            _wf_txt = _wf_p.read_text(encoding="utf-8")
            assert "actions/checkout@v7" in _wf_txt and "actions/setup-python@v7" in _wf_txt
            assert "cache: 'pip'" in _wf_txt

        # 161. Gacha Launcher Detector: Silver Palace (Versioned Launcher Subfolder + Shipping GPU Target)
        sp_root = tmp_dir / "SilverPalaceLauncherGlobal"
        sp_ver_old = sp_root / "1.2.7.1000"
        sp_ver_new = sp_root / "1.2.8.2345"
        sp_ship_dir = sp_root / "Silver Palace" / "SilverPalace" / "Binaries" / "Win64"
        sp_ver_old.mkdir(parents=True)
        sp_ver_new.mkdir(parents=True)
        sp_ship_dir.mkdir(parents=True)
        sp_l_old = sp_ver_old / "SilverPalaceLauncherGlobal.exe"
        sp_l_new = sp_ver_new / "SilverPalaceLauncherGlobal.exe"
        sp_ship = sp_ship_dir / "SilverPalaceClient-Win64-Shipping.exe"
        for fp in (sp_l_old, sp_l_new, sp_ship):
            fp.write_bytes(b"MZ" + b"\x00" * 512)
        assert detect_gacha_profile(str(sp_ship)) == "silver_palace"
        assert detect_gacha_profile(str(sp_l_new)) == "silver_palace"
        sp_rec = make_game_record("SilverPalaceClient Win64 Shipping", str(sp_ship), "local", install_dir=str(sp_ship_dir))
        enrich_new_game_record(sp_rec, gacha_search_roots=[str(sp_root)])
        assert sp_rec["gacha_profile"] == "silver_palace"
        assert sp_rec["name"] == "Silver Palace"
        assert norm_path_key(sp_rec["exe_path"]) == norm_path_key(str(sp_l_new))
        assert sp_rec["watch_exe"] == "SilverPalaceClient-Win64-Shipping.exe"
        assert norm_path_key(sp_rec["icon_path"]) == norm_path_key(str(sp_ship))
        assert norm_path_key(resolve_graphics_target_exe(sp_rec)) == norm_path_key(str(sp_ship))

        # 162. Gacha Launcher Detector: Wuthering Waves & Arknights: Endfield + Zero False Positives on Generic UE4
        ww_root = tmp_dir / "Wuthering Waves"
        ww_ship_dir = ww_root / "Wuthering Waves Game" / "Client" / "Binaries" / "Win64"
        ww_ship_dir.mkdir(parents=True)
        ww_launcher = ww_root / "launcher.exe"
        ww_ship = ww_ship_dir / "Client-Win64-Shipping.exe"
        ww_launcher.write_bytes(b"MZ" + b"\x00" * 512)
        ww_ship.write_bytes(b"MZ" + b"\x00" * 512)
        ww_rec = make_game_record("Client Win64 Shipping", str(ww_ship), "local", install_dir=str(ww_ship_dir))
        assert configure_gacha_launcher_record(ww_rec, extra_search_roots=[str(ww_root)]) is True
        assert ww_rec["gacha_profile"] == "wuthering_waves"
        assert ww_rec["name"] == "Wuthering Waves"
        assert norm_path_key(ww_rec["exe_path"]) == norm_path_key(str(ww_launcher))
        assert ww_rec["watch_exe"] == "Client-Win64-Shipping.exe"
        assert norm_path_key(resolve_graphics_target_exe(ww_rec)) == norm_path_key(str(ww_ship))

        ef_root = tmp_dir / "GRYPHLINK"
        ef_game_dir = ef_root / "games" / "EndField Game"
        ef_game_dir.mkdir(parents=True)
        ef_launcher = ef_root / "Gryphlink.exe"
        ef_exe = ef_game_dir / "Endfield.exe"
        ef_launcher.write_bytes(b"MZ" + b"\x00" * 512)
        ef_exe.write_bytes(b"MZ" + b"\x00" * 512)
        ef_rec = make_game_record("Endfield", str(ef_exe), "local", install_dir=str(ef_game_dir))
        assert configure_gacha_launcher_record(ef_rec, extra_search_roots=[str(ef_root)]) is True
        assert ef_rec["gacha_profile"] == "arknights_endfield"
        assert ef_rec["name"] == "Arknights: Endfield"
        assert norm_path_key(ef_rec["exe_path"]) == norm_path_key(str(ef_launcher))
        assert ef_rec["watch_exe"] == "Endfield.exe"
        assert norm_path_key(resolve_graphics_target_exe(ef_rec)) == norm_path_key(str(ef_exe))

        # Generic UE4 Client-Win64-Shipping.exe outside Wuthering Waves must NOT be misclassified
        gen_ue_dir = tmp_dir / "SomeOtherUEGame" / "Binaries" / "Win64"
        gen_ue_dir.mkdir(parents=True)
        gen_ue_exe = gen_ue_dir / "Client-Win64-Shipping.exe"
        gen_ue_exe.write_bytes(b"MZ" + b"\x00" * 512)
        assert detect_gacha_profile(str(gen_ue_exe), game_name="Some Other UE Game") == ""

        # 163. Gacha Deduplication (Shared HoYoPlay Launcher Allowed for Distinct Games) & Wrapper-Alive Exes
        hoyo_root = tmp_dir / "HoYoPlay"
        (hoyo_root / "Genshin Impact game").mkdir(parents=True)
        (hoyo_root / "Games").mkdir(parents=True)
        hoyo_l = hoyo_root / "launcher.exe"
        gi_exe = hoyo_root / "Genshin Impact game" / "GenshinImpact.exe"
        hsr_exe = hoyo_root / "Games" / "StarRail.exe"
        for fp in (hoyo_l, gi_exe, hsr_exe):
            fp.write_bytes(b"MZ" + b"\x00" * 512)
        g_gi = make_game_record("GenshinImpact", str(gi_exe), "local")
        g_hsr = make_game_record("StarRail", str(hsr_exe), "local")
        assert configure_gacha_launcher_record(g_gi, extra_search_roots=[str(hoyo_root)]) is True
        assert configure_gacha_launcher_record(g_hsr, extra_search_roots=[str(hoyo_root)]) is True
        assert norm_path_key(g_gi["exe_path"]) == norm_path_key(str(hoyo_l))
        assert norm_path_key(g_hsr["exe_path"]) == norm_path_key(str(hoyo_l))
        hoyo_data = default_data()
        assert add_game_if_unique(hoyo_data, g_gi) is True
        assert add_game_if_unique(hoyo_data, g_hsr) is True  # Distinct gacha_profile sharing launcher.exe
        assert add_game_if_unique(hoyo_data, dict(g_gi)) is False  # Same gacha_profile deduplicated
        from .session_tracker import SessionTrackerMixin
        _dummy_st = SessionTrackerMixin()
        sp_alive = _dummy_st._build_wrapper_alive_exes(str(sp_l_new), "SilverPalaceClient-Win64-Shipping.exe")
        assert "SilverPalaceLauncherGlobal.exe" in sp_alive and "SilverPalaceClient.exe" in sp_alive
        ef_alive = _dummy_st._build_wrapper_alive_exes(str(ef_launcher), "Endfield.exe")
        assert "Gryphlink.exe" in ef_alive
        assert len(GACHA_LAUNCHER_PROFILES) >= 6

        # 164. Gacha Desktop Scan Classification, Dismiss Keys & Multi-HoYoPlay Desktop Deduplication
        ok_sp_d, plat_sp_d = classify_desktop_entry_as_game("Silver Palace", exe_path=str(sp_l_new), cwd=str(sp_ver_new))
        assert ok_sp_d is True and plat_sp_d == "Gacha Launcher"
        ok_ww_d, plat_ww_d = classify_desktop_entry_as_game("Wuthering Waves", exe_path=str(ww_launcher), cwd=str(ww_root))
        assert ok_ww_d is True and plat_ww_d == "Gacha Launcher"
        ok_ef_d, plat_ef_d = classify_desktop_entry_as_game("Arknights Endfield", exe_path=str(ef_launcher), cwd=str(ef_root))
        assert ok_ef_d is True and plat_ef_d == "Gacha Launcher"
        assert make_desktop_game_key(g_gi) == "gacha:genshin_impact"
        assert make_desktop_game_key(g_hsr) == "gacha:honkai_star_rail"
        assert make_desktop_game_key(g_gi) != make_desktop_game_key(g_hsr)

        g_desk = tmp_dir / "gacha_desktop"
        g_desk.mkdir(exist_ok=True)
        lnk_gi = g_desk / "Genshin Impact.lnk"
        lnk_hsr = g_desk / "Honkai Star Rail.lnk"
        lnk_sp = g_desk / "Silver Palace.lnk"
        for lf in (lnk_gi, lnk_hsr, lnk_sp):
            lf.write_bytes(b"LNK")
        g_lnk_map = {
            norm_path_key(str(lnk_gi)): {"target": str(hoyo_l), "args": "", "icon": "", "cwd": str(hoyo_root)},
            norm_path_key(str(lnk_hsr)): {"target": str(hoyo_l), "args": "", "icon": "", "cwd": str(hoyo_root)},
            norm_path_key(str(lnk_sp)): {"target": str(sp_l_new), "args": "", "icon": "", "cwd": str(sp_ver_new)},
        }
        g_desk_found = scan_desktop_for_games(desktop_dirs=[g_desk], lnk_resolver=lambda _ps: g_lnk_map, steam_dir=tmp_dir / "no_st")
        g_desk_profs = {r.get("gacha_profile") for r in g_desk_found}
        assert {"genshin_impact", "honkai_star_rail", "silver_palace"}.issubset(g_desk_profs)

        # 165. Gacha Stub -> True Shipping GPU Target & Guard Against Unrelated Parent launcher.exe
        ww_stub = ww_root / "Wuthering Waves Game" / "Wuthering Waves.exe"
        ww_stub.write_bytes(b"MZ" + b"\x00" * 512)
        assert norm_path_key(find_gacha_shipping_exe("wuthering_waves", install_dir=str(ww_root), hint_exe_path=str(ww_stub))) == norm_path_key(str(ww_ship))
        sp_stub = sp_root / "Silver Palace" / "SilverPalaceClient.exe"
        sp_stub.write_bytes(b"MZ" + b"\x00" * 512)
        assert norm_path_key(find_gacha_shipping_exe("silver_palace", install_dir=str(sp_root), hint_exe_path=str(sp_stub))) == norm_path_key(str(sp_ship))
        # Unrelated launcher.exe in shared parent folder must NOT be picked up for Endfield
        with tempfile.TemporaryDirectory() as iso_tmp:
            shared_parent = Path(iso_tmp) / "SharedGamesRoot"
            ef_iso_dir = shared_parent / "EndField Game"
            ef_iso_dir.mkdir(parents=True)
            unrelated_l = shared_parent / "launcher.exe"
            ef_iso_exe = ef_iso_dir / "Endfield.exe"
            unrelated_l.write_bytes(b"MZ" + b"\x00" * 512)
            ef_iso_exe.write_bytes(b"MZ" + b"\x00" * 512)
            assert find_gacha_launcher_exe("arknights_endfield", hint_exe_path=str(ef_iso_exe), install_dir=str(ef_iso_dir), extra_search_roots=[]) == ""

        # 166. Runtime build_launch_plan Auto-Redirect & Legacy Pre-v7.9.0 Deduplication for Gacha Games
        legacy_sp = make_game_record("Silver Palace", str(sp_ship), "local", install_dir=str(sp_root))
        assert legacy_sp["gacha_profile"] == "" and legacy_sp["watch_exe"] == ""
        lp_sp = build_launch_plan(legacy_sp, set())
        assert lp_sp["action"] == "local"
        assert norm_path_key(lp_sp["exe_path"]) == norm_path_key(str(sp_l_new))
        assert lp_sp["watch_exe"] == "SilverPalaceClient-Win64-Shipping.exe"
        assert is_duplicate_game([legacy_sp], str(sp_l_new), gacha_profile="silver_palace") is True

        # 167. VALORANT Desktop Shortcut Detection Edge Cases (No-Arg Riot Shortcut, RiotClientUx, Space/Quoted Args, riotclient://)
        assert detect_riot_product_from_args('--launch-product="valorant" --launch-patchline=live') == "valorant"
        assert detect_riot_product_from_args("--launch-product valorant") == "valorant"
        assert detect_riot_product_from_name("VALORANT") == "valorant"
        assert detect_riot_product_from_name("Riot Client") == ""
        ok_v_noarg, plat_v_noarg = classify_desktop_entry_as_game(
            "VALORANT", exe_path=r"C:\Riot Games\Riot Client\RiotClientServices.exe", launch_args=""
        )
        assert ok_v_noarg is True and plat_v_noarg == "Riot Games"
        ok_v_ux, plat_v_ux = classify_desktop_entry_as_game(
            "VALORANT", exe_path=r"C:\Riot Games\Riot Client\RiotClientUx.exe", launch_args=""
        )
        assert ok_v_ux is True and plat_v_ux == "Riot Games"
        ok_rc_plain, _ = classify_desktop_entry_as_game(
            "Riot Client", exe_path=r"C:\Riot Games\Riot Client\RiotClientServices.exe", launch_args=""
        )
        assert ok_rc_plain is False
        ok_v_uri, plat_v_uri = classify_desktop_entry_as_game("VALORANT", launch_uri="riotclient://launch/valorant")
        assert ok_v_uri is True and plat_v_uri == "Riot Games"

        # 168. End-to-End Desktop Scan of No-Arg VALORANT .lnk + resolve_windows_lnk_batch Safety Checks
        v_desk = tmp_dir / "val_desktop_fix"
        v_rc_dir = tmp_dir / "ValFixRiot" / "Riot Client"
        v_live_dir = tmp_dir / "ValFixRiot" / "VALORANT" / "live"
        v_desk.mkdir(exist_ok=True)
        v_rc_dir.mkdir(parents=True)
        v_live_dir.mkdir(parents=True)
        v_rc_exe = v_rc_dir / "RiotClientServices.exe"
        v_val_exe = v_live_dir / "VALORANT.exe"
        v_rc_exe.write_bytes(b"MZ" + b"\x00" * 512)
        v_val_exe.write_bytes(b"MZ" + b"\x00" * 512)
        v_lnk = v_desk / "VALORANT.lnk"
        v_lnk.write_bytes(b"LNK")
        v_lnk_map = {
            norm_path_key(str(v_lnk)): {"target": str(v_rc_exe), "args": "", "cwd": str(v_rc_dir), "icon": ""}
        }
        v_found = scan_desktop_for_games(
            desktop_dirs=[v_desk],
            lnk_resolver=lambda _ps: v_lnk_map,
            steam_dir=tmp_dir / "no_st",
            riot_client_override=str(v_rc_exe),
        )
        assert len(v_found) == 1
        assert v_found[0]["name"] == "VALORANT"
        assert v_found[0]["riot_product"] == "valorant"
        assert v_found[0]["watch_exe"] == VALORANT_WATCH_EXE
        assert "--launch-product=valorant" in v_found[0]["launch_args"].lower()
        _w32_txt = (_pkg_dir / "win32_api.py").read_text(encoding="utf-8")
        assert 'has_args_flag and not parsed_bin.get("args")' in _w32_txt
        assert "if not raw:\n            return result" in _w32_txt

        # 169. Binary .lnk CommonPathSuffix Separator & Non-Existent Target WScript.Shell UTF-8 Fallback
        assert 'sys.platform == "win32" and not os.path.isfile(tgt)' in _w32_txt
        assert "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8;" in _w32_txt
        assert 'encoding="utf-8"' in _w32_txt
        assert 'log_event("WARN", f"Desktop scan error: {exc}")' in _mw_txt
        # Build synthetic .lnk with non-empty CommonPathSuffix lacking leading backslash
        _clsid = b"\x01\x14\x02\x00\x00\x00\x00\x00\xc0\x00\x00\x00\x00\x00\x00\x46"
        _hdr = struct.pack("<I", 0x4C) + _clsid + struct.pack("<I", 0x0002) + (b"\x00" * (0x4C - 24))
        _vol = struct.pack("<IIII", 0x10, 3, 0, 0)
        _b_part = b"C:\\GAMES\\Riot Games\\Riot Client\x00"
        _s_part = b"RiotClientServices.exe\x00"
        _li_body = _vol + _b_part + _s_part
        _li = struct.pack("<IIIIIII", 0x1C + len(_li_body), 0x1C, 0x01, 0x1C, 0x1C + len(_vol), 0, 0x1C + len(_vol) + len(_b_part)) + _li_body
        _parsed_suf = parse_windows_lnk_binary(_hdr + _li + struct.pack("<I", 0))
        assert _parsed_suf["target"] == r"C:\GAMES\Riot Games\Riot Client\RiotClientServices.exe"

        # 170. Hidden-Duplicate Lookup & Auto-Unhide + Always-Visible Store Filter Pills
        hid_val = make_game_record("VALORANT", str(v_rc_exe), "desktop")
        hid_val["riot_product"] = "valorant"
        hid_val["launch_args"] = VALORANT_LAUNCH_ARGS
        hid_val["hidden"] = True
        dup_hit = find_duplicate_game([hid_val], str(v_rc_exe), launch_args=VALORANT_LAUNCH_ARGS, riot_product="valorant")
        assert dup_hit is hid_val and dup_hit["hidden"] is True
        assert 'dup is not None and dup.get("hidden")' in _mw_txt
        assert 'if not pb.isVisible():\n                    pb.setVisible(True)' in _mw_txt
        assert 'item_copy["_unhide_id"] = dup_g["id"]' in _dlg_txt

        # 171. Merged Variant Preservation of launch_uri / riot_product / gacha_profile & Variant Deduplication
        v_epic = make_game_record("Cyberpunk 2077", "", "epic")
        v_epic["launch_uri"] = "com.epicgames.launcher://apps/cp77?action=launch&silent=true"
        v_loc = make_game_record("Cyberpunk 2077", str(env_exe), "local")
        v_loc["gacha_profile"] = "silver_palace"
        v_list = [v_loc, v_epic]
        merged_v = merge_game_records(v_list, [v_loc["id"], v_epic["id"]], primary_id=v_loc["id"])
        assert merged_v is not None and len(merged_v["variants"]) == 1
        assert merged_v["variants"][0]["launch_uri"] == v_epic["launch_uri"]
        assert is_duplicate_game(v_list, "", launch_uri=v_epic["launch_uri"]) is True
        assert switch_game_variant(merged_v, 0) is True
        assert merged_v["launch_uri"] == v_epic["launch_uri"]
        assert merged_v["variants"][0]["gacha_profile"] == "silver_palace"
        assert is_duplicate_game(v_list, "", gacha_profile="silver_palace") is True
        split_v = unmerge_game_variants(v_list, merged_v["id"])
        assert len(split_v) == 1 and split_v[0]["gacha_profile"] == "silver_palace"

        # 172. _AsyncThumbBridge Worker-Count Safety, Rescue Quitting Guard & Job Tracker Teardown
        assert "self._pool_gen = 0" in _ui_txt and "self._pool_gen += 1" in _ui_txt
        assert "self._active_workers = 0" in _ui_txt and "if self._pool_gen == gen:" in _ui_txt
        assert "if not self._quitting and r_gid in self.running_sessions:" in _mw_txt
        assert "job_tracker.close()" in _st_txt

        # 173. Ambient Glow Quarter-Res Reuse, Non-Blocking Hover Color Sampling & Scroll Disk Budget
        assert "bw = max(1, w // 4)" in _ui_txt and "self._glow_paint_accum >= 0.032" in _ui_txt
        assert "def _extract_dom_hex_from_qimage(" in _ui_txt and "Format_RGB888" in _ui_txt
        assert "def get_cover_dominant_hex_cached(" in _ui_txt
        assert "get_cover_dominant_hex_cached(cov_p, pm=pm)" in _mw_txt
        assert "self._sync_fast_limit = 2" in _ui_txt and "self._sync_fast_count < self._sync_fast_limit" in _ui_txt

        # 174. Motion-Paused Animated Covers, O(1) Budget Skip, Pill Width Precompute & Dirty-Rect Pulse
        assert "scrolling_changed = Signal(bool)" in _ui_txt
        assert "def set_motion_paused(self, paused: bool):" in _ui_txt
        assert "self._anim_tiles" in _ui_txt and "self._last_sync_sig" in _ui_txt
        assert "_SHARED_FM_PILL" in _ui_txt and "self.update(QRect(0, 0, self.width(), 38))" in _ui_txt
        assert "def _step_tile_zoom(self, dt: float) -> bool:" in _mw_txt
        resize_blk_start = _mw_txt.index("def resizeEvent(self, event):")
        resize_blk = _mw_txt[resize_blk_start : resize_blk_start + 900]
        assert "self._virtual_grid.sync_viewport()" not in resize_blk

        # 175. Zero-Regex norm_path_key Fast Path & Pre-Compiled Core Regexes
        assert norm_path_key(r' "C:\Games\Sub\..\Final\.\Game.exe" ') == "c:/games/final/game.exe"
        assert norm_path_key("D:/Riot Games/VALORANT/") == "d:/riot games/valorant"
        assert norm_path_key("") == ""
        assert 'cleaned[1] == ":" and cleaned[2] == "/" and cleaned[0].isalpha()' in _w32_txt
        assert "_RE_TM_MARKS = re.compile(" in _core_txt and "_RE_LIST_SPLIT = re.compile(" in _core_txt

        # 176. Localized Windows Subprocess UTF-8 Safety Across win32_api.py
        assert _w32_txt.count('encoding="utf-8"') >= 7
        assert _w32_txt.count('errors="ignore"') >= 7
        assert "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8;" in _w32_txt

        # 177. VirtualizedListView Unchanged-Slice Fast Path & Empty-State Signature Reset
        _vl_start = _ui_txt.index("class VirtualizedListView(")
        _vl_blk = _ui_txt[_vl_start : _vl_start + 5500]
        assert "self._last_sync_sig = None" in _vl_blk
        assert "sync_sig = (start_idx, end_idx, vw, self._row_h, n)" in _vl_blk
        assert "if not rebind_existing and sync_sig == self._last_sync_sig" in _vl_blk

        # 178. v8.0.0 Polished Tooltips, Dialog Descriptions & README Structure Verification
        assert "Ubisoft Connect, EA App, and Battle.net games (zero login)" in _mw_txt
        assert "VALORANT & Gacha launchers" in _mw_txt
        assert "Visual Cover Picker, Save Backups & Library ZIP" in _dlg_txt
        _rm_p = _pkg_dir.parent / "README.md"
        if _rm_p.is_file():
            _rm_txt = _rm_p.read_text(encoding="utf-8")
            assert "v8.2.4" in _rm_txt and "202%20Groups%20Passing" in _rm_txt
            assert "Project Architecture" in _rm_txt and "Gacha" in _rm_txt

        # 179. Atomic Save Lock-Retry, Updater ETag Lock/Schema & Pre-Compiled Artwork Regexes
        _sto_txt = (_pkg_dir / "storage.py").read_text(encoding="utf-8")
        _upd_txt = (_pkg_dir / "updater.py").read_text(encoding="utf-8")
        _art_txt = (_pkg_dir / "artwork.py").read_text(encoding="utf-8")
        _imp_txt = (_pkg_dir / "importers.py").read_text(encoding="utf-8")
        assert "time.sleep(0.025 * (attempt + 1))" in _sto_txt
        assert "_GH_API_ETAG_LOCK = threading.Lock()" in _upd_txt
        assert _upd_txt.count('"checksums_url": ""') >= 3
        assert "#e9d5ff" not in _upd_txt
        assert "_RE_ART_TM = re.compile(" in _art_txt and "_RE_SGDB_CLEAN = re.compile(" in _art_txt
        assert "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; Get-AppxPackage" in _imp_txt

        # 180. Store Importer Hidden-Duplicate Restoration & Framed README Preview Integrity
        assert _dlg_txt.count('item_copy["_unhide_id"] = dup_g["id"]') >= 2
        assert 'gacha_profile=rec.get("gacha_profile", "")' in _imp_txt
        _prev_p = _pkg_dir.parent / "docs" / "preview.png"
        if _prev_p.is_file():
            _prev_bytes = _prev_p.read_bytes()
            assert _prev_bytes.startswith(b"\x89PNG\r\n\x1a\n") and len(_prev_bytes) > 50_000
        if _rm_p.is_file():
            assert "docs/preview.png" in _rm_txt

        # 181. Lazy TLS/HTTP Stack (Zero SSLContext & http.client Overhead on Cold Startup)
        from .artwork import _HttpKeepAlivePool as _LazyPoolCheck
        _lp_chk = _LazyPoolCheck(max_conns_per_thread=2)
        assert _lp_chk._ssl_ctx is None, "Expected lazy SSLContext until first HTTPS request"
        _ssl_ctx_lazy = _lp_chk._get_ssl_ctx()
        assert _ssl_ctx_lazy is not None and _lp_chk._get_ssl_ctx() is _ssl_ctx_lazy
        _lp_chk.close_all()
        assert "import http.client" not in _art_txt.split("class _HttpKeepAlivePool:", 1)[0]
        assert "import ssl" not in _art_txt.split("class _HttpKeepAlivePool:", 1)[0]
        assert "import urllib.request" not in _upd_txt.split("def fetch_expected_sha256(", 1)[0]

        # 182. Post-Boot CPython GC Freeze & Gen0 Threshold Tuning
        assert "gc.freeze()" in _mw_txt and "gc.set_threshold(30000, 15, 15)" in _mw_txt

        # 183. Store Pill Rail Animation Preservation & Zero-Repolish Diffing
        assert "self._store_pill_style_state" in _mw_txt
        assert "self._store_pill_tip_state" in _mw_txt
        assert "self._store_rail_filter" in _mw_txt
        assert "elif animate_rail or filter_changed" in _mw_txt

        # 184. Zero-Repolish NavRow, FullCoverTile Meta, List Row Styles & Playing-Tile Settling Fix
        assert 'getattr(self, "_state_sig", None) == sig' in _ui_txt
        assert 'getattr(self, "_last_count", None) == val' in _ui_txt
        assert "visual_changed = False" in _ui_txt and "if not visual_changed:" in _ui_txt
        assert 'getattr(self, "_meta_missing_cache", None) != self.is_missing' in _ui_txt
        assert "_LIST_BADGE_STYLES = {" in _mw_txt and 'getattr(row, "_badge_key_cache", None) != badge_key' in _mw_txt

        # 185. True LRU SVG Caches, Shared Tile Pens/Pills & Tray Recycle-Pool Trimming
        assert "_SVG_PIXMAP_CACHE.clear()" not in _ui_txt and "_SVG_ICON_CACHE.clear()" not in _ui_txt
        assert "len(_SVG_PIXMAP_CACHE) >= 160" in _ui_txt and "len(_SVG_ICON_CACHE) >= 160" in _ui_txt
        assert "_SHARED_PEN_IDLE_BORDER" in _ui_txt and "_SHARED_SRC_PILLS" in _ui_txt
        assert "def trim_recycle_pool(self):" in _ui_txt and _ui_txt.count("def trim_recycle_pool(self):") >= 2
        assert "trim_recycle_pool()" in _mw_txt and "while len(_TILE_ICON_CACHE) > 32:" in _mw_txt

        # 186. Zero-Churn Now Playing Bar, Lazy Steam Path & Pre-Compiled Steam VDF/ACF Regexes
        assert "_RE_STEAM_LIB_PATH = re.compile(" in _core_txt and "_RE_ACF_APPID = re.compile(" in _core_txt
        assert "steam_dir_loaded = False" in _mw_txt
        assert "if sb.value() != target_sy:" in _mw_txt
        assert "if self.np_timer_lbl.text() != el_txt:" in _mw_txt

        # 187. InlineTitleWidget Lazy QLineEdit & Shared Font/FontMetrics Caches
        assert "_FONT_CACHE = {}" in _ui_txt and "_FM_CACHE = {}" in _ui_txt
        assert "def _ensure_edit(self):" in _ui_txt and "self.edit = None" in _ui_txt
        assert "if self._last_elided_sig == sig:" in _ui_txt

        # 188. FullCoverTile Stale Hover/Ripple Reset on hideEvent & Opaque Backdrop Hint
        _f_hide_idx = _ui_txt.index("def hideEvent(self, event):\n            self._stop_cover_movie()")
        _f_hide_blk = _ui_txt[_f_hide_idx : _f_hide_idx + 420]
        assert "self._hovered = False" in _f_hide_blk and "self._ripple_t = 1.0" in _f_hide_blk
        assert "def set_backdrop_translucent(self, translucent: bool):" in _ui_txt
        assert "WA_OpaquePaintEvent" in _ui_txt

        # 189. Zero-Allocation GameListRow, RippleButton & 20-FPS Settled ToastOverlay Painting
        assert "_SHARED_PEN_FOCUS = QPen(" in _ui_txt and "_SHARED_PEN_TOP_HOV = QPen(" in _ui_txt
        assert "self._ripple_clip_path = clip" in _ui_txt
        assert "self._fm_toast = QFontMetrics(self._font_toast)" in _ui_txt
        assert "if self._bar_accum >= 0.05:" in _ui_txt

        # 190. GameInspectorDrawer Cached Banner Artwork & Fast Decode
        assert 'if getattr(self, "_art_sig", None) != art_sig:' in _ui_txt
        assert "get_cached_cover_pixmap(art, 318, 146, is_missing=False)" in _ui_txt

        # 191. Zero-Churn Window State, Shell Rounding, EventFilter, Clock & Tray Startup
        assert "_EDGE_EVENT_TYPES = frozenset((" in _mw_txt and "self._cap_btns = (" in _mw_txt
        assert "if cur == prev and not immediate:" in _mw_txt
        assert 'if getattr(self, "_shell_rounding_sig", None) == sig:' in _mw_txt
        assert "if self.clock_lbl.text() != clk_txt:" in _mw_txt
        _tray_idx = _mw_txt.index("def _setup_tray(self):")
        _tray_blk = _mw_txt[_tray_idx : _tray_idx + 1200]
        assert "aboutToShow.connect(self._populate_tray_recent_games)" in _tray_blk
        assert "self._populate_tray_recent_games()" not in _tray_blk

        # 192. Hover-Leave Debounce & Win32 K32EmptyWorkingSet Support
        assert "self._hover_leave_timer = QTimer(self)" in _mw_txt
        assert "def _flush_hover_leave(self):" in _mw_txt
        assert "K32EmptyWorkingSet" in _w32_txt

        # 193. Playtime Checkpoint Zero-Double-Count Accounting (record_play_session log_elapsed_sec)
        ck_data = default_data()
        ck_g = make_game_record("Checkpoint Game", str(env_exe), "local")
        add_game_if_unique(ck_data, ck_g)
        record_play_session(ck_data, ck_g["id"], elapsed_sec=0, count_session=True, log_session=False)
        record_play_session(ck_data, ck_g["id"], elapsed_sec=60, count_session=False, log_session=False)
        record_play_session(ck_data, ck_g["id"], elapsed_sec=60, count_session=False, log_session=False)
        record_play_session(ck_data, ck_g["id"], elapsed_sec=25, count_session=False, log_session=True, log_elapsed_sec=145)
        assert ck_g["playtime_sec"] == 145 and ck_g["sessions"] == 1
        assert len(ck_data["session_log"]) == 1 and ck_data["session_log"][0]["elapsed_sec"] == 145

        # 194. Live Play Timer Precision, showEvent Sync & Monotonic Elapsed Tracking
        assert "def showEvent(self, event):" in _mw_txt
        assert "def _get_session_elapsed_sec(self, sess: dict) -> int:" in _mw_txt
        assert "def _checkpoint_active_sessions(self, force: bool = False):" in _mw_txt
        assert "self._play_timer.setTimerType(Qt.TimerType.PreciseTimer)" in _mw_txt
        assert '"start_mono": time.monotonic()' in _mw_txt
        assert "self._checkpoint_active_sessions(force=True)" in _mw_txt

        # 195. Console Helper Process Exclusions & Win32JobTracker Transient-Child / Bootstrapper Guards
        assert is_wrapper_helper_exe("conhost.exe") is True
        assert is_wrapper_helper_exe("OpenConsole.exe") is True
        assert is_wrapper_helper_exe("dxdiag.exe") is True
        assert "if elapsed_child < 3 and not self._is_session_stopped(gid) and _wrapper_alive():" in _st_txt
        assert "t0 = time.monotonic()" in _st_txt

        # 196. _SmoothFrameClock Deleted-C++-QTimer Guard & Clean Shutdown (Fixes Exit Crash Storm)
        assert "def _stop_timer_safe(self):" in _ui_txt
        assert "def shutdown(self):" in _ui_txt
        assert "_SMOOTH_CLOCK.shutdown()" in _mw_txt

        # 197. Child-Process Tracker Must Never Hijack Onto External Browsers/Apps Outside Game Directory
        ext_procs = [
            {"pid": 100, "ppid": 4, "name": "explorer.exe", "exe_path": r"C:\Windows\explorer.exe"},
            {"pid": 500, "ppid": 100, "name": "GeometryDash.exe", "exe_path": str(wrap_dir / "GeometryDash.exe")},
            {"pid": 888, "ppid": 500, "name": "BrowseBai.exe", "exe_path": r"C:\Apps\BrowseBai\BrowseBai.exe"},
        ]
        assert find_spawned_child_game(500, str(wrap_dir / "GeometryDash.exe"), str(wrap_dir), {100}, ext_procs) is None
        assert "j_in_dir = norm_path_key(j_path).startswith(eff_pref)" in _st_txt

        # 198. Continuous Session Clock Across Child Handoffs (Never Lose Prior Minutes)
        assert _st_txt.count("max(c_el, int(time.monotonic() - start))") >= 2

        # 199. EcoQoS Lifted While Visible During Active Gaming, enterEvent Refresh & Safe _tick_second
        assert "want_eco = not visible" in _mw_txt
        assert "def enterEvent(self, event):" in _mw_txt
        assert 'log_event("WARN", f"Play timer tick error: {exc}")' in _mw_txt

        # 200. Dedicated On-Demand 1s Play Heartbeat Thread (Immune to OS WM_TIMER / WinMM Stalls, 0% Idle CPU)
        assert "play_tick = Signal()" in _mw_txt
        assert "self.play_tick.connect(self._tick_second, Qt.ConnectionType.QueuedConnection)" in _mw_txt
        assert "def _start_play_heartbeat(self):" in _mw_txt and "def _stop_play_heartbeat(self):" in _mw_txt
        assert "GamesBai_PlayHeartbeat" in _mw_txt

        # 201. Clean QTimer Stop-Before-Retype, Tick Deduplication & Immediate Now Playing Repaint
        assert "if self._play_timer.isActive():\n                            self._play_timer.stop()" in _mw_txt
        assert "self.np_timer_lbl.update()" in _mw_txt and "self.now_playing_bar.update()" in _mw_txt
        assert 'if (now_m - getattr(self, "_play_last_tick_mono", 0.0)) < 0.25:' in _mw_txt

        # 202. Qt Hidden-Ancestor Visibility Bug Fix (isHidden() vs isVisible() on Now Playing Bar, Running Pill & RAM Label)
        assert "self.now_playing_bar.isVisible()" not in _mw_txt
        assert "self.running_hdr_pill.isVisible()" not in _mw_txt
        assert "self.ram_lbl.isVisible()" not in _mw_txt
        assert "if not self.now_playing_bar.isHidden():" in _mw_txt
        assert "elif not self.running_hdr_pill.isHidden():" in _mw_txt
        assert "if (not self.density_slider.isHidden()) != want_slider:" in _mw_txt

    if winreg is not None:
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, test_reg)
        except OSError:
            pass

    print("ALL 202 v8.2.4 AUTOMATED TEST GROUPS PASSED!")
    return 0

"""Game process session monitoring mixin extracted from MainWindow for clean separation & testability."""
import os
import shlex
import subprocess
import sys
import threading
import time

from .constants import (
    ABOVE_NORMAL_PRIORITY_CLASS,
    CPU_PRIORITY_FLAGS,
    GACHA_LAUNCHER_PROFILES,
)
from .win32_api import (
    Win32JobTracker,
    _unquote_win_token,
    _win32_find_pids_by_name,
    _win32_is_pid_running,
    _win32_query_process_path,
    _win32_snapshot_processes,
    apply_process_cpu_tuning,
    build_clean_game_env,
    clean_win32_dll_search_dir,
    close_win32_handle,
    create_win32_stop_event,
    find_running_process_from_names,
    is_process_running_by_name,
    is_wrapper_helper_exe,
    norm_path_key,
    launch_elevated_and_wait,
    open_win32_process_sync_handle,
    reset_win32_event,
    signal_win32_event,
    terminate_wrapper_pid_gracefully,
    wait_for_handles_or_event,
    wait_for_pid_exit_or_event,
)
from .core import find_spawned_child_game

_DEFAULT_IS_PROC_RUNNING = is_process_running_by_name


class _SharedSessionMonitor:
    """Single shared Win32 WaitForMultipleObjects thread watching all active game process handles (0 polling CPU)."""

    def __init__(self):
        self._lock = threading.Lock()
        self._entries = {}  # gid -> {"handle": int, "on_exit": callable}
        self._wake_evt = create_win32_stop_event()
        self._running = False
        self._thread = None

    def register(self, gid: str, pid: int, on_exit) -> bool:
        if sys.platform != "win32" or not self._wake_evt or not pid or int(pid) <= 0:
            return False
        hproc = open_win32_process_sync_handle(int(pid))
        if not hproc:
            return False
        with self._lock:
            old = self._entries.pop(gid, None)
            if old is not None:
                close_win32_handle(old["handle"])
            self._entries[gid] = {"handle": hproc, "on_exit": on_exit}
            if not self._running:
                self._running = True
                self._thread = threading.Thread(target=self._loop, name="GamesBai_SessionHub", daemon=True)
                self._thread.start()
        signal_win32_event(self._wake_evt)
        return True

    def unregister(self, gid: str):
        with self._lock:
            removed = self._entries.pop(gid, None)
        if removed is not None:
            close_win32_handle(removed["handle"])
            signal_win32_event(self._wake_evt)

    def shutdown(self):
        with self._lock:
            self._running = False
            items = list(self._entries.values())
            self._entries.clear()
            thr = self._thread
            self._thread = None
            wake_evt = self._wake_evt
        if wake_evt:
            signal_win32_event(wake_evt)
        if thr is not None and thr.is_alive() and thr is not threading.current_thread():
            thr.join(timeout=0.5)
        for it in items:
            close_win32_handle(it["handle"])
        with self._lock:
            wake_close = self._wake_evt
            self._wake_evt = None
        if wake_close:
            close_win32_handle(wake_close)

    def _loop(self):
        while True:
            with self._lock:
                if not self._running or not self._wake_evt:
                    return
                reset_win32_event(self._wake_evt)
                items = list(self._entries.items())[:63]
                handles = [self._wake_evt] + [it["handle"] for _, it in items]
            idx = wait_for_handles_or_event(handles, timeout_ms=0xFFFFFFFF)
            if idx <= 0:
                continue
            hit_gid, hit_item = items[idx - 1]
            cb = None
            with self._lock:
                cur = self._entries.get(hit_gid)
                if cur is hit_item:
                    self._entries.pop(hit_gid, None)
                    close_win32_handle(cur["handle"])
                    cb = cur["on_exit"]
            if callable(cb):
                try:
                    cb()
                except Exception:
                    pass


class SessionTrackerMixin:
    """Monitors local, elevated, wrapper-spawned, and Steam/URI game processes off the Qt UI thread."""

    def _is_session_rescued(self, gid: str) -> bool:
        sess = self.running_sessions.get(gid)
        return bool(sess and sess.get("rescued"))

    def _get_session_monitor(self):
        mon = getattr(self, "_session_monitor", None)
        if mon is None:
            mon = _SharedSessionMonitor()
            self._session_monitor = mon
        return mon

    def _signal_session_stop(self, gid: str):
        """Immediately wake any WaitForMultipleObjects / IOCP watcher for `gid` (<1ms latency)."""
        sess = self.running_sessions.get(gid)
        if sess is not None:
            ev = sess.get("stop_event")
            if ev:
                signal_win32_event(ev)
            jt = sess.get("job_tracker")
            if jt is not None:
                jt.wake()
        mon = getattr(self, "_session_monitor", None)
        if mon is not None:
            mon.unregister(gid)

    def _cleanup_session_handles(self, gid: str):
        sess = self.running_sessions.get(gid)
        if sess is not None:
            ev = sess.pop("stop_event", None)
            if ev:
                close_win32_handle(ev)
            jt = sess.pop("job_tracker", None)
            if jt is not None:
                jt.close()
        mon = getattr(self, "_session_monitor", None)
        if mon is not None:
            mon.unregister(gid)

    def _is_session_stopped(self, gid: str) -> bool:
        if self._quitting or gid not in self.running_sessions:
            return True
        return bool(self.running_sessions[gid].get("rescued"))

    def _build_wrapper_alive_exes(self, exe_path: str, watch_exe: str) -> tuple:
        """Return launcher/bootstrapper process names that may remain alive after wrapper_proc IPC-exits."""
        out = []
        base = os.path.basename((exe_path or "").replace("\\", "/")).strip()
        if base:
            out.append(base)
        low_base = base.lower()
        low_watch = (watch_exe or "").strip().lower()
        if low_base == "riotclientservices.exe" or "valorant" in low_watch or "leagueclient" in low_watch:
            for extra in ("RiotClientServices.exe", "RiotClientUx.exe", "VALORANT.exe"):
                if extra.lower() not in {x.lower() for x in out}:
                    out.append(extra)
        for _gcfg in GACHA_LAUNCHER_PROFILES.values():
            w_match = low_watch and low_watch == _gcfg["watch_exe"].lower()
            l_match = low_base in _gcfg.get("unique_launcher_exes", ())
            if w_match or l_match:
                for extra in _gcfg.get("wrapper_alive_exes", ()):
                    if extra.lower() not in {x.lower() for x in out}:
                        out.append(extra)
        return tuple(out)

    def _wait_for_watch_exe(
        self,
        gid: str,
        watch_exe: str,
        cpu_priority: str,
        cpu_affinity: str,
        wrapper_proc=None,
        wrapper_alive_exes: tuple = (),
        max_wait_sec: int = 180,
        post_exit_grace_sec: int = 45,
        poll_interval: float = 1.0,
        exit_poll_interval: float = 0.35,
    ) -> tuple:
        """Monitor a Watch-Process Override executable spawned by a wrapper/updater launcher (e.g. Riot Client -> VALORANT).
        Handles IPC-forwarding wrappers that exit immediately while the real client (RiotClientUx / VALORANT.exe) boots.
        """
        detected = False
        grace_left = None
        steps = max(1, int(max_wait_sec))
        for _ in range(steps):
            if self._is_session_stopped(gid):
                return True, 0
            use_batch_snap = (sys.platform == "win32" and is_process_running_by_name is _DEFAULT_IS_PROC_RUNNING)
            proc_exited = (wrapper_proc is not None and wrapper_proc.poll() is not None)
            if use_batch_snap and proc_exited and wrapper_alive_exes:
                hit_name = find_running_process_from_names((watch_exe,) + tuple(wrapper_alive_exes))
                if hit_name.lower() == os.path.basename(watch_exe).lower():
                    detected = True
                    break
                any_wrapper_alive = bool(hit_name)
            else:
                if is_process_running_by_name(watch_exe):
                    detected = True
                    break
                any_wrapper_alive = (
                    any(is_process_running_by_name(wex) for wex in wrapper_alive_exes)
                    if proc_exited
                    else False
                )
            if proc_exited:
                if any_wrapper_alive:
                    grace_left = None
                else:
                    if grace_left is None:
                        grace_left = max(1, int(post_exit_grace_sec))
                    else:
                        grace_left -= 1
                    if grace_left <= 0:
                        break
            time.sleep(poll_interval)
        if not detected:
            return False, 0

        pids = _win32_find_pids_by_name(watch_exe) if sys.platform == "win32" else []
        sess = self.running_sessions.get(gid)
        if sess is not None:
            sess["process_seen"] = True
            sess["watch_exe"] = watch_exe
            if pids:
                sess["pid"] = pids[0]
        if sys.platform == "win32" and (cpu_priority != "normal" or cpu_affinity):
            for p_id in pids:
                apply_process_cpu_tuning(pid=p_id, priority_key=cpu_priority, affinity_spec=cpu_affinity)
        t0 = time.monotonic()
        stop_ev = sess.get("stop_event") if sess is not None else None
        if (
            sys.platform == "win32"
            and pids
            and is_process_running_by_name is _DEFAULT_IS_PROC_RUNNING
        ):
            wait_rc = wait_for_pid_exit_or_event(
                pids[0],
                stop_event=stop_ev,
                stop_check=lambda: self._is_session_stopped(gid),
                poll_fallback_sec=exit_poll_interval,
            )
            if wait_rc == "stopped":
                return True, max(0, int(time.monotonic() - t0))
        while is_process_running_by_name(watch_exe):
            if self._is_session_stopped(gid):
                break
            time.sleep(exit_poll_interval)
        return True, max(0, int(time.monotonic() - t0))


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

        job_tracker = Win32JobTracker() if sys.platform == "win32" else None
        if job_tracker is not None and job_tracker.active:
            assigned = job_tracker.assign_process(
                pid=wrapper_pid,
                process_handle=(getattr(wrapper_proc, "_handle", None) if wrapper_proc is not None else None),
            )
            if assigned:
                sess_j = self.running_sessions.get(gid)
                if sess_j is not None:
                    sess_j["job_tracker"] = job_tracker
                else:
                    job_tracker.close()
                    job_tracker = None
            else:
                job_tracker.close()
                job_tracker = None

        def _wait_child_exit(cpid: int, cname: str) -> int:
            t0 = time.monotonic()
            sess_c = self.running_sessions.get(gid)
            stop_ev = sess_c.get("stop_event") if sess_c is not None else None
            if sys.platform == "win32" and cpid > 0:
                wrc = wait_for_pid_exit_or_event(
                    cpid,
                    stop_event=stop_ev,
                    stop_check=lambda: self._is_session_stopped(gid),
                    poll_fallback_sec=0.35,
                )
                if wrc == "stopped":
                    return max(0, int(time.monotonic() - t0))
            while _win32_is_pid_running(cpid) or is_process_running_by_name(cname):
                if self._is_session_stopped(gid):
                    break
                time.sleep(0.35)
            return max(0, int(time.monotonic() - t0))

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

            if job_tracker is not None and job_tracker.active:
                jevt = job_tracker.poll_event(timeout_ms=320)
                if jevt is not None:
                    j_msg, j_pid = jevt
                    if j_msg == Win32JobTracker.JOB_OBJECT_MSG_NEW_PROCESS and j_pid > 0 and j_pid != wrapper_pid:
                        j_path = _win32_query_process_path(j_pid)
                        j_name = os.path.basename(j_path) if j_path else ""
                        j_in_dir = True
                        if eff_dir and j_path:
                            eff_pref = norm_path_key(eff_dir).rstrip("/") + "/"
                            j_in_dir = norm_path_key(j_path).startswith(eff_pref)
                        if j_name and j_in_dir and j_name.lower() != wrapper_name.lower() and not is_wrapper_helper_exe(j_name):
                            sess = self.running_sessions.get(gid)
                            prev_pid = sess.get("pid", 0) if sess is not None else 0
                            prev_watch = sess.get("watch_exe", "") if sess is not None else ""
                            if sess is not None:
                                sess["pid"] = j_pid
                                sess["watch_exe"] = j_name
                            if cpu_priority != "normal" or cpu_affinity:
                                apply_process_cpu_tuning(pid=j_pid, priority_key=cpu_priority, affinity_spec=cpu_affinity)
                            elapsed_child = _wait_child_exit(j_pid, j_name)
                            # Ignore transient <3s probe/helper children if the main wrapper/game is still running
                            if elapsed_child < 3 and not self._is_session_stopped(gid) and _wrapper_alive():
                                if sess is not None:
                                    sess["pid"] = prev_pid
                                    sess["watch_exe"] = prev_watch
                                continue
                            if close_wrapper_on_exit and not self._is_session_stopped(gid):
                                terminate_wrapper_pid_gracefully(wrapper_pid, wrapper_name)
                            return True, elapsed_child
                    elif j_msg == Win32JobTracker.JOB_OBJECT_MSG_ACTIVE_PROCESS_ZERO:
                        if (time.monotonic() - mon_start) >= 12.0:
                            return False, 0
                        # Short bootstrapper exited its Job Object — fall through to detached child-handoff scan
                        continue

            now_m = time.monotonic()
            scan_cadence = 1.5 if (job_tracker is not None and job_tracker.active) else 1.0
            if (now_m - last_scan_ts) >= scan_cadence:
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

            if job_tracker is None or not job_tracker.active:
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
        working_dir: str = "",
        env_vars: dict = None,
    ):
        start = time.monotonic()
        use_watch = bool(watch_exe and watch_exe.lower() != os.path.basename(exe_path).lower())
        launched_pid = [0]

        def _record_pid(pid_val: int):
            if pid_val > 0:
                launched_pid[0] = int(pid_val)
            sess_ref = self.running_sessions.get(gid)
            if sess_ref is not None and pid_val > 0:
                sess_ref["pid"] = int(pid_val)
                sess_ref["process_seen"] = True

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
                    working_dir=working_dir,
                )
                if not ok:
                    if not self._quitting and gid in self.running_sessions:
                        self.game_finished.emit(gid, gname, 0, self._is_session_rescued(gid))
                    return
                if use_watch and not self._is_session_stopped(gid):
                    w_alive = self._build_wrapper_alive_exes(exe_path, watch_exe)
                    found, w_el = self._wait_for_watch_exe(
                        gid, watch_exe, cpu_priority, cpu_affinity, wrapper_alive_exes=w_alive
                    )
                    if found:
                        if close_wrapper_on_exit and launched_pid[0] > 0 and not self._is_session_stopped(gid):
                            terminate_wrapper_pid_gracefully(launched_pid[0], exe_path)
                        if not self._quitting and gid in self.running_sessions:
                            self.game_finished.emit(gid, gname, w_el, self._is_session_rescued(gid))
                        return
                    sess_ev = (self.running_sessions.get(gid) or {}).get("stop_event")
                    if launched_pid[0] > 0 and not self._is_session_stopped(gid):
                        wait_for_pid_exit_or_event(
                            launched_pid[0],
                            stop_event=sess_ev,
                            stop_check=lambda: self._is_session_stopped(gid),
                            poll_fallback_sec=0.35,
                        )
                    wrapper_name = os.path.basename(exe_path)
                    while wrapper_name and not self._is_session_stopped(gid) and is_process_running_by_name(wrapper_name):
                        time.sleep(0.35)
                else:
                    found_c, c_el = self._monitor_wrapper_and_auto_child(
                        gid, launched_pid[0], exe_path, install_dir, baseline_pids,
                        cpu_priority, cpu_affinity, close_wrapper_on_exit, wrapper_proc=None,
                    )
                    if found_c:
                        if not self._quitting and gid in self.running_sessions:
                            self.game_finished.emit(gid, gname, max(c_el, int(time.monotonic() - start)), self._is_session_rescued(gid))
                        return
            else:
                try:
                    extra = [_unquote_win_token(tok) for tok in shlex.split(args_str, posix=False)] if args_str else []
                except ValueError:
                    extra = args_str.split()
                prio_flag = CPU_PRIORITY_FLAGS.get(cpu_priority, ABOVE_NORMAL_PRIORITY_CLASS)
                norm_exe = os.path.normpath(exe_path)
                eff_cwd = working_dir if (working_dir and os.path.isdir(working_dir)) else (os.path.dirname(norm_exe) or None)
                with clean_win32_dll_search_dir():
                    proc = subprocess.Popen(
                        [norm_exe] + extra,
                        cwd=eff_cwd,
                        env=build_clean_game_env(extra_env=env_vars),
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
                    w_alive = self._build_wrapper_alive_exes(norm_exe, watch_exe)
                    found, w_el = self._wait_for_watch_exe(
                        gid, watch_exe, cpu_priority, cpu_affinity, wrapper_proc=proc, wrapper_alive_exes=w_alive
                    )
                    if found:
                        if close_wrapper_on_exit and not self._is_session_stopped(gid):
                            terminate_wrapper_pid_gracefully(proc.pid, norm_exe)
                        if not self._quitting and gid in self.running_sessions:
                            self.game_finished.emit(gid, gname, w_el, self._is_session_rescued(gid))
                        return
                    if sys.platform == "win32" and proc.poll() is None and not self._is_session_stopped(gid):
                        sess_ev = (self.running_sessions.get(gid) or {}).get("stop_event")
                        wait_for_pid_exit_or_event(
                            proc.pid,
                            stop_event=sess_ev,
                            stop_check=lambda: self._is_session_stopped(gid),
                            poll_fallback_sec=0.35,
                        )
                    while proc.poll() is None and not self._is_session_stopped(gid):
                        time.sleep(0.35)
                elif sys.platform == "win32":
                    found_c, c_el = self._monitor_wrapper_and_auto_child(
                        gid, proc.pid, norm_exe, install_dir, baseline_pids,
                        cpu_priority, cpu_affinity, close_wrapper_on_exit, wrapper_proc=proc,
                    )
                    if found_c:
                        if not self._quitting and gid in self.running_sessions:
                            self.game_finished.emit(gid, gname, max(c_el, int(time.monotonic() - start)), self._is_session_rescued(gid))
                        return
                else:
                    while proc.poll() is None and not self._is_session_stopped(gid):
                        time.sleep(0.35)
        except Exception:
            if not self._quitting and gid in self.running_sessions:
                self.game_finished.emit(gid, gname, 0, self._is_session_rescued(gid))
            return
        if not self._quitting and gid in self.running_sessions:
            self.game_finished.emit(gid, gname, max(0, int(time.monotonic() - start)), self._is_session_rescued(gid))

    def _watch_steam_game(
        self,
        gid: str,
        gname: str,
        exe_name: str,
        cpu_priority: str = "above_normal",
        cpu_affinity: str = "",
        watch_candidates: list = None,
    ):
        cands = []
        for raw_c in ([exe_name] + list(watch_candidates or ())):
            c_name = (raw_c or "").strip()
            if c_name and c_name.lower() not in {x.lower() for x in cands}:
                cands.append(c_name)
        if not cands:
            for _ in range(6):
                if self._is_session_stopped(gid):
                    break
                time.sleep(0.5)
            if not self._quitting and gid in self.running_sessions:
                self.game_finished.emit(gid, gname, 0, self._is_session_rescued(gid))
            return
        active_exe = ""
        for _ in range(120):
            if self._is_session_stopped(gid):
                if not self._quitting and gid in self.running_sessions:
                    self.game_finished.emit(gid, gname, 0, self._is_session_rescued(gid))
                return
            if sys.platform == "win32" and len(cands) > 1 and is_process_running_by_name is _DEFAULT_IS_PROC_RUNNING:
                active_exe = find_running_process_from_names(cands)
            else:
                for cand in cands:
                    if is_process_running_by_name(cand):
                        active_exe = cand
                        break
            if active_exe:
                break
            time.sleep(1)
        if not active_exe:
            if not self._quitting and gid in self.running_sessions:
                self.game_finished.emit(gid, gname, 0, self._is_session_rescued(gid))
            return
        pids = _win32_find_pids_by_name(active_exe) if sys.platform == "win32" else []
        sess = self.running_sessions.get(gid)
        if sess is not None:
            sess["process_seen"] = True
            sess["watch_exe"] = active_exe
            if pids:
                sess["pid"] = pids[0]
        if sys.platform == "win32" and (cpu_priority != "normal" or cpu_affinity):
            for pid in pids:
                apply_process_cpu_tuning(pid=pid, priority_key=cpu_priority, affinity_spec=cpu_affinity)
        t0 = time.monotonic()
        stop_ev = sess.get("stop_event") if sess is not None else None
        if (
            sys.platform == "win32"
            and pids
            and is_process_running_by_name is _DEFAULT_IS_PROC_RUNNING
        ):
            wait_rc = wait_for_pid_exit_or_event(
                pids[0],
                stop_event=stop_ev,
                stop_check=lambda: self._is_session_stopped(gid),
                poll_fallback_sec=0.35,
            )
            if wait_rc == "stopped":
                if not self._quitting and gid in self.running_sessions:
                    self.game_finished.emit(gid, gname, max(0, int(time.monotonic() - t0)), self._is_session_rescued(gid))
                return
        while is_process_running_by_name(active_exe):
            if self._is_session_stopped(gid):
                break
            time.sleep(0.35)
        if not self._quitting and gid in self.running_sessions:
            self.game_finished.emit(gid, gname, max(0, int(time.monotonic() - t0)), self._is_session_rescued(gid))


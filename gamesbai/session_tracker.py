"""Game process session monitoring mixin extracted from MainWindow for clean separation & testability."""
import os
import shlex
import subprocess
import sys
import time

from .constants import (
    ABOVE_NORMAL_PRIORITY_CLASS,
    CPU_PRIORITY_FLAGS,
)
from .win32_api import (
    _unquote_win_token,
    _win32_find_pids_by_name,
    _win32_is_pid_running,
    _win32_snapshot_processes,
    apply_process_cpu_tuning,
    build_clean_game_env,
    clean_win32_dll_search_dir,
    find_running_process_from_names,
    is_process_running_by_name,
    launch_elevated_and_wait,
    terminate_wrapper_pid_gracefully,
)
from .core import find_spawned_child_game

_DEFAULT_IS_PROC_RUNNING = is_process_running_by_name


class SessionTrackerMixin:
    """Monitors local, elevated, wrapper-spawned, and Steam/URI game processes off the Qt UI thread."""

    def _is_session_rescued(self, gid: str) -> bool:
        sess = self.running_sessions.get(gid)
        return bool(sess and sess.get("rescued"))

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
        t0 = time.time()
        while is_process_running_by_name(watch_exe):
            if self._is_session_stopped(gid):
                break
            time.sleep(exit_poll_interval)
        return True, max(0, int(time.time() - t0))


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
                )
                if not ok:
                    if gid in self.running_sessions:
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
                    w_alive = self._build_wrapper_alive_exes(norm_exe, watch_exe)
                    found, w_el = self._wait_for_watch_exe(
                        gid, watch_exe, cpu_priority, cpu_affinity, wrapper_proc=proc, wrapper_alive_exes=w_alive
                    )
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
        t0 = time.time()
        while is_process_running_by_name(active_exe):
            if self._is_session_stopped(gid):
                break
            time.sleep(0.35)
        if not self._quitting and gid in self.running_sessions:
            self.game_finished.emit(gid, gname, max(0, int(time.time() - t0)), self._is_session_rescued(gid))


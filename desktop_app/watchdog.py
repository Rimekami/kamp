"""
Sınav Haftası — Watchdog (Bekçi Süreci)
STUDY modunda ve aktif kamp sırasında ana uygulama Görev Yöneticisi'nden zorla kapatılırsa
2 saniye içinde yeniden başlatır ve ihlal kaydı düşer.
"""
from __future__ import annotations

import argparse
import ctypes
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

THIS_DIR = Path(__file__).resolve().parent
VENV_PYTHONW = THIS_DIR / ".venv" / "Scripts" / "pythonw.exe"
VENV_PYTHON = THIS_DIR / ".venv" / "Scripts" / "python.exe"
if VENV_PYTHON.exists() and Path(sys.prefix).resolve() != (THIS_DIR / ".venv").resolve():
    target_py = (
        VENV_PYTHONW
        if sys.executable.lower().endswith("pythonw.exe") and VENV_PYTHONW.exists()
        else VENV_PYTHON
    )
    os.execv(str(target_py), [str(target_py), str(Path(__file__).resolve()), *sys.argv[1:]])

import psutil

from config import DESKTOP_DIR
from database import CampDatabase
from system_enforcer import get_python_executable


def _acquire_single_watchdog_mutex() -> int | None:
    kernel32 = ctypes.windll.kernel32
    mutex = kernel32.CreateMutexW(None, False, "Local\\SinavHaftasi_Watchdog_Mutex")
    if kernel32.GetLastError() == 183:
        return None
    return mutex


def _is_pid_running_main(pid: int) -> bool:
    if pid <= 0 or not psutil.pid_exists(pid):
        return False
    try:
        p = psutil.Process(pid)
        if p.status() == psutil.STATUS_ZOMBIE:
            return False
        cmdline = " ".join(p.cmdline()).lower()
        return "main.py" in cmdline or "python" in (p.name() or "").lower()
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        return psutil.pid_exists(pid)


def _find_existing_main_pid() -> int:
    my_pid = os.getpid()
    target_dir = str(DESKTOP_DIR).lower()
    for p in psutil.process_iter(["pid", "name", "cmdline"]):
        try:
            if p.info["pid"] == my_pid:
                continue
            cmd = " ".join(p.info.get("cmdline") or []).lower()
            if "main.py" not in cmd:
                continue
            if target_dir in cmd:
                return int(p.info["pid"])
            try:
                if p.cwd().lower() == target_dir:
                    return int(p.info["pid"])
            except Exception:
                pass
        except Exception:
            continue
    return 0


def _should_enforce_restart(db: CampDatabase) -> tuple[bool, str]:
    prof = db.get_camp_profile()
    now = datetime.now()
    if prof.configured and now >= prof.camp_end_dt:
        return False, "POST_CAMP"
    if db.get_setting("camp_finished_processed", "0") == "1":
        return False, "CAMP_FINISHED"
    if db.is_graceful_exit_active():
        return False, "GRACEFUL_EXIT"

    watchdog_mode = db.get_setting("watchdog_active_mode", "PRE_CAMP")
    if watchdog_mode == "STUDY":
        return True, "STUDY_MODE"

    if prof.configured and prof.camp_start_dt <= now < prof.camp_end_dt:
        return True, f"CAMP_ACTIVE_{watchdog_mode}"

    return False, "PRE_CAMP_IDLE"


def run_watchdog(initial_main_pid: int) -> None:
    mutex = _acquire_single_watchdog_mutex()
    if mutex is None:
        return

    db = CampDatabase()
    db.set_setting("watchdog_pid", str(os.getpid()))
    tracked_pid = initial_main_pid

    main_script = DESKTOP_DIR / "main.py"
    pythonw = get_python_executable(windowless=True)

    while True:
        prof = db.get_camp_profile()
        now = datetime.now()
        if prof.configured and now >= prof.camp_end_dt and db.get_setting("camp_finished_processed", "0") == "1":
            break
        if db.get_setting("safe_exit_latched", "0") == "1":
            break

        if tracked_pid <= 0 or not _is_pid_running_main(tracked_pid):
            existing = _find_existing_main_pid()
            if existing > 0:
                tracked_pid = existing
            else:
                enforce, reason = _should_enforce_restart(db)
                if not enforce:
                    break

                active_block = int(db.get_setting("watchdog_active_block", "0") or "0")
                db.log_violation(
                    source="WATCHDOG",
                    category="FORCE_KILL_RESTART",
                    detail=f"Ana uygulama ({reason}) sırasında dışarıdan zorla kapatıldı; Watchdog 2 sn içinde yeniden başlattı.",
                    camp_date=now.date().isoformat(),
                    block_index=active_block,
                )
                creation_flags = getattr(subprocess, "DETACHED_PROCESS", 0x00000008) | getattr(
                    subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200
                )
                proc = subprocess.Popen(
                    [str(pythonw), str(main_script), "--restored-by-watchdog"],
                    cwd=str(DESKTOP_DIR),
                    creationflags=creation_flags,
                )
                tracked_pid = proc.pid
                time.sleep(1.5)

        time.sleep(0.8)


def main() -> None:
    parser = argparse.ArgumentParser(description="Sınav Haftası Watchdog Bekçi Süreci")
    parser.add_argument("--main-pid", type=int, default=0)
    args = parser.parse_args()
    run_watchdog(args.main_pid)


if __name__ == "__main__":
    main()

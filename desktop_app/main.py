"""
Sınav Haftası — Masaüstü Uygulaması Ana Giriş Noktası
"""
from __future__ import annotations

import argparse
import ctypes
import logging
import os
import subprocess
import sys
from pathlib import Path

THIS_DIR = Path(__file__).resolve().parent
VENV_DIR = THIS_DIR / ".venv"
VENV_PY = VENV_DIR / "Scripts" / "python.exe"
VENV_PYW = VENV_DIR / "Scripts" / "pythonw.exe"
if VENV_PY.exists() and Path(sys.prefix).resolve() != VENV_DIR.resolve():
    target_exe = (
        VENV_PYW
        if sys.executable.lower().endswith("pythonw.exe") and VENV_PYW.exists()
        else VENV_PY
    )
    os.execv(str(target_exe), [str(target_exe), str(Path(__file__).resolve()), *sys.argv[1:]])

import psutil
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from api_server import LocalNetworkServices
from camp_engine import CampEngine
from config import API_PORT, DATA_DIR, DESKTOP_DIR, UDP_DISCOVERY_PORT
from database import CampDatabase
from system_enforcer import get_python_executable
from ui.main_window import MainWindow
from ui.theme import build_global_stylesheet


def _setup_logging() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    log_file = DATA_DIR / "sinav_haftasi.log"
    if sys.stdout is None:
        sys.stdout = open(log_file, "a", encoding="utf-8", buffering=1)
    if sys.stderr is None:
        sys.stderr = open(log_file, "a", encoding="utf-8", buffering=1)

    handlers: list[logging.Handler] = [logging.FileHandler(str(log_file), encoding="utf-8")]
    if sys.stdout is not None:
        handlers.append(logging.StreamHandler(sys.stdout))

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=handlers,
    )


def _acquire_single_app_mutex() -> int | None:
    kernel32 = ctypes.windll.kernel32
    mutex = kernel32.CreateMutexW(None, False, "Local\\SinavHaftasi_MainApp_Mutex")
    if kernel32.GetLastError() == 183:
        return None
    return mutex


def _spawn_watchdog_if_needed(db: CampDatabase) -> int:
    try:
        existing_pid = int(db.get_setting("watchdog_pid", "0") or "0")
        if existing_pid > 0 and psutil.pid_exists(existing_pid):
            p = psutil.Process(existing_pid)
            if "watchdog.py" in " ".join(p.cmdline()).lower():
                return existing_pid
    except Exception:
        pass

    pythonw = get_python_executable(windowless=True)
    watchdog_script = DESKTOP_DIR / "watchdog.py"
    flags = getattr(subprocess, "DETACHED_PROCESS", 0x00000008) | getattr(
        subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200
    )
    proc = subprocess.Popen(
        [str(pythonw), str(watchdog_script), "--main-pid", str(os.getpid())],
        cwd=str(DESKTOP_DIR),
        creationflags=flags,
    )
    db.set_setting("watchdog_pid", str(proc.pid))
    return proc.pid


def main() -> int:
    parser = argparse.ArgumentParser(description="Sınav Haftası Masaüstü Uygulaması")
    parser.add_argument("--wake-trigger", action="store_true")
    parser.add_argument("--autostart", action="store_true")
    parser.add_argument("--restored-by-watchdog", action="store_true")
    parser.add_argument("--smoke-test", action="store_true")
    parser.add_argument("--api-port", type=int, default=API_PORT)
    parser.add_argument("--udp-port", type=int, default=UDP_DISCOVERY_PORT)
    args = parser.parse_args()

    _setup_logging()
    logger = logging.getLogger("sinav_haftasi.main")

    mutex = _acquire_single_app_mutex()
    if mutex is None:
        logger.info("Sınav Haftası zaten çalışıyor.")
        return 0

    db = CampDatabase()
    today_iso = __import__("datetime").date.today().isoformat()
    latched = db.get_setting("safe_exit_latched", "0") == "1"
    latched_date = db.get_setting("safe_exit_latched_date", "")
    if args.restored_by_watchdog and latched:
        logger.info("Acil güvenli çıkış aktif olduğu için Watchdog yeniden başlatması iptal edildi.")
        return 0
    if args.autostart and latched and latched_date == today_iso:
        logger.info("Bugün acil güvenli çıkış yapıldığı için otomatik başlangıç atlandı.")
        return 0
    if not args.restored_by_watchdog:
        db.clear_safe_exit_latch()

    engine = CampEngine(db)
    net_services = LocalNetworkServices(
        engine, api_port=args.api_port, udp_port=args.udp_port
    )

    if args.wake_trigger:
        engine.audio.force_internal_speaker_and_max_volume(set_max_volume=True)

    engine.start()
    net_services.start()

    if not args.smoke_test:
        _spawn_watchdog_if_needed(db)

    app = QApplication(sys.argv)
    app.setApplicationName("Sınav Haftası")
    app.setStyleSheet(build_global_stylesheet())

    def clean_shutdown() -> None:
        if db.get_setting("safe_exit_latched", "0") == "1":
            try:
                wd_pid = int(db.get_setting("watchdog_pid", "0") or "0")
                if wd_pid > 0 and psutil.pid_exists(wd_pid):
                    psutil.Process(wd_pid).terminate()
            except Exception:
                pass
        net_services.stop()
        engine.stop()
        app.quit()

    window = MainWindow(
        engine,
        on_clean_quit=clean_shutdown,
        auto_prompt_wizard=not args.smoke_test,
    )
    window.show()

    def monitor_watchdog() -> None:
        if args.smoke_test:
            return
        if engine.mode == "STUDY" or engine.lifecycle_phase == "CAMP_ACTIVE":
            wd_pid = int(db.get_setting("watchdog_pid", "0") or "0")
            alive = False
            if wd_pid > 0 and psutil.pid_exists(wd_pid):
                try:
                    alive = "watchdog.py" in " ".join(psutil.Process(wd_pid).cmdline()).lower()
                except Exception:
                    alive = True
            if not alive and not db.is_graceful_exit_active():
                _spawn_watchdog_if_needed(db)
                if engine.mode == "STUDY":
                    db.log_violation(
                        source="WATCHDOG",
                        category="WATCHDOG_KILLED",
                        detail="Bekçi süreci (watchdog.py) dışarıdan kapatıldı; ana uygulama anında yeniden başlattı.",
                        camp_date=engine.active_camp_date,
                        block_index=engine.active_block_index,
                    )

    wd_timer = QTimer()
    wd_timer.setInterval(2500)
    wd_timer.timeout.connect(monitor_watchdog)
    wd_timer.start()

    if args.smoke_test:
        def finish_smoke() -> None:
            db.set_graceful_exit_window(15)
            window._allow_direct_close = True
            clean_shutdown()

        QTimer.singleShot(2000, finish_smoke)

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())

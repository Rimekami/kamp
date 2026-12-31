"""
Sınav Haftası — Windows Sistem Denetçisi (psutil, win32, Task Scheduler, Startup, S3 Uyku)
"""
from __future__ import annotations

import ctypes
import logging
import os
import socket
import subprocess
import sys
import tempfile
import winreg
from datetime import date, datetime
from pathlib import Path
from typing import Any

import psutil

from config import (
    BLACKLISTED_PROCESSES,
    DESKTOP_DIR,
    STARTUP_REG_NAME,
    SUPPORTED_EXTENSION_BROWSERS,
    TASK_WAKE_NAME,
)

logger = logging.getLogger("sinav_haftasi.system")


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.c_uint),
        ("dwTime", ctypes.c_uint),
    ]


def get_python_executable(windowless: bool = False) -> Path:
    venv_scripts = DESKTOP_DIR / ".venv" / "Scripts"
    exe_name = "pythonw.exe" if windowless else "python.exe"
    candidate = venv_scripts / exe_name
    if candidate.exists():
        return candidate
    fallback = Path(sys.executable)
    if windowless and fallback.name.lower() == "python.exe":
        pw = fallback.with_name("pythonw.exe")
        if pw.exists():
            return pw
    return fallback


def get_idle_seconds() -> float:
    try:
        lii = LASTINPUTINFO()
        lii.cbSize = ctypes.sizeof(LASTINPUTINFO)
        if ctypes.windll.user32.GetLastInputInfo(ctypes.byref(lii)):
            millis = (ctypes.windll.kernel32.GetTickCount() - lii.dwTime) & 0xFFFFFFFF
            return millis / 1000.0
    except Exception:
        pass
    return 0.0


def is_workstation_locked() -> bool:
    try:
        user32 = ctypes.windll.user32
        h_desktop = user32.OpenInputDesktop(0, False, 0x0100)
        if not h_desktop:
            return True
        buf = ctypes.create_unicode_buffer(256)
        needed = ctypes.c_ulong()
        ok = user32.GetUserObjectInformationW(
            h_desktop, 2, buf, ctypes.sizeof(buf), ctypes.byref(needed)
        )
        user32.CloseDesktop(h_desktop)
        if ok and buf.value.lower() == "winlogon":
            return True
        return False
    except Exception:
        return False


def get_local_lan_ips() -> list[str]:
    ips: list[str] = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            primary = s.getsockname()[0]
            if primary and not primary.startswith("127."):
                ips.append(primary)
    except Exception:
        pass

    try:
        for _, snics in psutil.net_if_addrs().items():
            for snic in snics:
                if snic.family == socket.AF_INET:
                    addr = snic.address
                    if (
                        addr
                        and not addr.startswith("127.")
                        and not addr.startswith("169.254.")
                        and addr not in ips
                    ):
                        ips.append(addr)
    except Exception:
        pass

    return ips or ["127.0.0.1"]


def get_running_supported_browsers() -> set[str]:
    """Şu an sistemde açık olan eklenti destekli tarayıcıların .exe isimlerini döndürür."""
    running: set[str] = set()
    try:
        for proc in psutil.process_iter(["name"]):
            low = (proc.info.get("name") or "").lower()
            if low in SUPPORTED_EXTENSION_BROWSERS:
                running.add(low)
    except Exception:
        pass
    return running


def resolve_localhost_client_exe(client_port: int, server_port: int) -> str:
    """
    127.0.0.1 üzerinden heartbeat gönderen tarayıcı eklentisinin gerçek işletim sistemi sürecini
    (chrome.exe, msedge.exe, brave.exe, opera.exe, vivaldi.exe, firefox.exe vb.) tespit eder.
    """
    if client_port <= 0:
        return ""
    try:
        for conn in psutil.net_connections(kind="tcp4"):
            if (
                conn.laddr
                and conn.laddr.port == client_port
                and conn.raddr
                and conn.raddr.port == server_port
                and conn.pid
            ):
                exe = (psutil.Process(conn.pid).name() or "").lower()
                if exe in SUPPORTED_EXTENSION_BROWSERS:
                    return exe
    except Exception:
        pass
    return ""


def terminate_browser_process(exe_name: str) -> int:
    """Eklentisiz açılan tarayıcı sürecini kapatır ve kapatılan süreç sayısını döndürür."""
    target = exe_name.lower()
    count = 0
    for proc in psutil.process_iter(["pid", "name"]):
        try:
            if (proc.info.get("name") or "").lower() == target:
                proc.terminate()
                count += 1
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue
    return count


def enforce_process_blacklist() -> list[dict[str, Any]]:
    """STUDY modundayken kara listedeki süreçleri anında sonlandırır ve listesini döndürür."""
    killed: list[dict[str, Any]] = []
    my_pid = os.getpid()

    for proc in psutil.process_iter(["pid", "name"]):
        try:
            pid = proc.info.get("pid")
            if not pid or pid == my_pid:
                continue
            raw_name = proc.info.get("name") or ""
            low_name = raw_name.lower()
            if low_name in BLACKLISTED_PROCESSES:
                label = BLACKLISTED_PROCESSES[low_name]
                proc.terminate()
                try:
                    proc.wait(timeout=0.5)
                except psutil.TimeoutExpired:
                    proc.kill()
                killed.append({"pid": pid, "exe": raw_name, "label": label})
                logger.warning("Kara liste uygulaması kapatıldı: %s (%s)", raw_name, label)
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue
        except Exception as exc:
            logger.debug("Süreç kontrol hatası: %s", exc)

    return killed


def build_wake_task_xml(wake_dt: datetime, pythonw_path: Path, main_script: Path) -> str:
    start_boundary = wake_dt.strftime("%Y-%m-%dT%H:%M:%S")
    working_dir = str(main_script.parent)
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Description>Sınav Haftası Odak Kampı Otomatik Sabah Uyandırma Görevi</Description>
  </RegistrationInfo>
  <Triggers>
    <TimeTrigger>
      <StartBoundary>{start_boundary}</StartBoundary>
      <Enabled>true</Enabled>
    </TimeTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author">
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <AllowHardTerminate>true</AllowHardTerminate>
    <StartWhenAvailable>true</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable>
    <IdleSettings>
      <StopOnIdleEnd>false</StopOnIdleEnd>
      <RestartOnIdle>false</RestartOnIdle>
    </IdleSettings>
    <AllowStartOnDemand>true</AllowStartOnDemand>
    <Enabled>true</Enabled>
    <Hidden>false</Hidden>
    <RunOnlyIfIdle>false</RunOnlyIfIdle>
    <WakeToRun>true</WakeToRun>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <Priority>4</Priority>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>"{pythonw_path}"</Command>
      <Arguments>"{main_script}" --wake-trigger</Arguments>
      <WorkingDirectory>{working_dir}</WorkingDirectory>
    </Exec>
  </Actions>
</Task>
"""


def schedule_wake_task(wake_dt: datetime, camp_last_date: date) -> tuple[bool, str]:
    if wake_dt.date() > camp_last_date:
        return False, "Kamp bitiş tarihi geçildiği için yeni uyanış görevi kurulmadı."

    pythonw = get_python_executable(windowless=True)
    main_py = DESKTOP_DIR / "main.py"
    xml_content = build_wake_task_xml(wake_dt, pythonw, main_py)

    tmp_file = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-16", suffix=".xml", delete=False
        ) as f:
            f.write(xml_content)
            tmp_file = f.name

        proc = subprocess.run(
            ["schtasks", "/Create", "/TN", TASK_WAKE_NAME, "/XML", tmp_file, "/F"],
            capture_output=True,
            text=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if proc.returncode == 0:
            return True, f"WakeToRun görevi ayarlandı: {wake_dt.strftime('%d.%m.%Y %H:%M')}"
        return False, (proc.stderr or proc.stdout or "schtasks hatası").strip()
    except Exception as exc:
        return False, str(exc)
    finally:
        if tmp_file and os.path.exists(tmp_file):
            try:
                os.remove(tmp_file)
            except OSError:
                pass


def register_windows_startup() -> tuple[bool, str]:
    try:
        pythonw = get_python_executable(windowless=True)
        main_py = DESKTOP_DIR / "main.py"
        cmd = f'"{pythonw}" "{main_py}" --autostart'
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Run",
            0,
            winreg.KEY_SET_VALUE,
        ) as key:
            winreg.SetValueEx(key, STARTUP_REG_NAME, 0, winreg.REG_SZ, cmd)
        return True, "Windows başlangıç (Startup) kaydı eklendi."
    except Exception as exc:
        return False, str(exc)


def remove_all_camp_persistence() -> dict[str, str]:
    results: dict[str, str] = {}
    try:
        proc = subprocess.run(
            ["schtasks", "/Delete", "/TN", TASK_WAKE_NAME, "/F"],
            capture_output=True,
            text=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        results["wake_task"] = "Silindi" if proc.returncode == 0 else "Zaten temiz"
    except Exception as exc:
        results["wake_task"] = f"Hata: {exc}"

    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Run",
            0,
            winreg.KEY_SET_VALUE,
        ) as key:
            try:
                winreg.DeleteValue(key, STARTUP_REG_NAME)
                results["startup_registry"] = "Silindi"
            except FileNotFoundError:
                results["startup_registry"] = "Zaten temiz"
    except Exception as exc:
        results["startup_registry"] = f"Hata: {exc}"

    return results


def enter_sleep_mode() -> bool:
    """bWakeupEventsDisabled=0 ile S3 Uyku/Hibernate tetikler (WakeToRun zamanlayıcısı aktif kalır)."""
    try:
        res = ctypes.windll.PowrProf.SetSuspendState(0, 0, 0)
        return bool(res)
    except Exception as exc:
        logger.error("Uyku moduna geçiş hatası: %s", exc)
        return False

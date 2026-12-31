"""
Sınav Haftası — Tek Tıkla Windows Sistem Kurulum Aracı (setup_windows.py)
- powercfg ile Uyandırma Zamanlayıcılarına (Wake Timers) izin verir.
- Güvenlik duvarında TCP 8765 (FastAPI) ve UDP 8766 (Otomatik Cihaz Keşfi) portlarını açar.
- Windows Startup kaydını ve seçili kamp profiline göre sabah WakeToRun görevini kurar.
"""
from __future__ import annotations

import argparse
import ctypes
import os
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

THIS_DIR = Path(__file__).resolve().parent
VENV_DIR = THIS_DIR / ".venv"
VENV_PY = VENV_DIR / "Scripts" / "python.exe"
if VENV_PY.exists() and Path(sys.prefix).resolve() != VENV_DIR.resolve():
    os.execv(str(VENV_PY), [str(VENV_PY), str(Path(__file__).resolve()), *sys.argv[1:]])

from config import (
    API_PORT,
    FIREWALL_RULE_TCP,
    FIREWALL_RULE_UDP,
    UDP_DISCOVERY_PORT,
)
from database import CampDatabase
from system_enforcer import (
    register_windows_startup,
    remove_all_camp_persistence,
    schedule_wake_task,
)


def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def run_cmd(args: list[str]) -> tuple[int, str]:
    proc = subprocess.run(
        args,
        capture_output=True,
        text=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    out = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
    return proc.returncode, out


def enable_windows_wake_timers() -> list[tuple[str, bool, str]]:
    sub_sleep = "238c9fa8-0aad-41ed-83f4-97be242c8f20"
    rtcwake = "bd3b718a-0680-4d9d-8ab2-e1d2b4ac806d"
    code_ac, out_ac = run_cmd(["powercfg", "/SETACVALUEINDEX", "SCHEME_CURRENT", sub_sleep, rtcwake, "1"])
    run_cmd(["powercfg", "/SETDCVALUEINDEX", "SCHEME_CURRENT", sub_sleep, rtcwake, "1"])
    code_act, out_act = run_cmd(["powercfg", "/SETACTIVE", "SCHEME_CURRENT"])
    ok = (code_ac == 0 and code_act == 0)
    msg = "AC/DC Uyandırma Zamanlayıcıları (RTCWAKE=1) etkinleştirildi." if ok else f"{out_ac} {out_act}"
    return [("Güç Planı Uyandırma Zamanlayıcıları (powercfg)", ok, msg)]


def configure_firewall_rules() -> list[tuple[str, bool, str]]:
    if not is_admin():
        return [
            (
                f"Windows Güvenlik Duvarı (TCP {API_PORT} & UDP {UDP_DISCOVERY_PORT})",
                False,
                "Yönetici yetkisi gerekli — KURULUM_WINDOWS_YONETICI.bat ile çalıştırın.",
            )
        ]

    run_cmd(["netsh", "advfirewall", "firewall", "delete", "rule", f"name={FIREWALL_RULE_TCP}"])
    run_cmd(["netsh", "advfirewall", "firewall", "delete", "rule", f"name={FIREWALL_RULE_UDP}"])

    c_tcp, out_tcp = run_cmd([
        "netsh", "advfirewall", "firewall", "add", "rule",
        f"name={FIREWALL_RULE_TCP}", "dir=in", "action=allow", "protocol=TCP",
        f"localport={API_PORT}", "profile=private,domain,public",
    ])
    c_udp, out_udp = run_cmd([
        "netsh", "advfirewall", "firewall", "add", "rule",
        f"name={FIREWALL_RULE_UDP}", "dir=in", "action=allow", "protocol=UDP",
        f"localport={UDP_DISCOVERY_PORT}", "profile=private,domain,public",
    ])
    return [
        (f"Güvenlik Duvarı TCP {API_PORT} (FastAPI)", c_tcp == 0, "Eklendi" if c_tcp == 0 else out_tcp),
        (f"Güvenlik Duvarı UDP {UDP_DISCOVERY_PORT} (Otomatik Keşif)", c_udp == 0, "Eklendi" if c_udp == 0 else out_udp),
    ]


def uninstall_all() -> int:
    print("=== Sınav Haftası Windows Görev & Güvenlik Duvarı Temizliği ===")
    for k, v in remove_all_camp_persistence().items():
        print(f"  - {k}: {v}")
    if is_admin():
        run_cmd(["netsh", "advfirewall", "firewall", "delete", "rule", f"name={FIREWALL_RULE_TCP}"])
        run_cmd(["netsh", "advfirewall", "firewall", "delete", "rule", f"name={FIREWALL_RULE_UDP}"])
        print("  - Güvenlik duvarı kuralları silindi.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Sınav Haftası Windows Kurulum Aracı")
    parser.add_argument("--elevate", action="store_true")
    parser.add_argument("--uninstall", action="store_true")
    parser.add_argument("--no-pause", action="store_true")
    args = parser.parse_args()

    if args.elevate and not is_admin():
        params = " ".join([f'"{Path(__file__).resolve()}"'] + [a for a in sys.argv[1:] if a != "--elevate"])
        ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, params, str(THIS_DIR), 1)
        return 0

    if args.uninstall:
        return uninstall_all()

    print("================================================================")
    print("  SINAV HAFTASI — WINDOWS SİSTEM VE AĞ KURULUM ARACI")
    print("================================================================")

    db = CampDatabase()
    prof = db.get_camp_profile()
    checks: list[tuple[str, bool, str]] = []
    checks.extend(enable_windows_wake_timers())
    checks.extend(configure_firewall_rules())

    ok_st, msg_st = register_windows_startup()
    checks.append(("Windows Başlangıç (Startup) Kaydı", ok_st, msg_st))

    now = datetime.now()
    if prof.configured and prof.morning_alarm_enabled and now < prof.camp_end_dt:
        target_day = max(prof.start_date, now.date())
        wake_dt = datetime.combine(target_day, prof.wake_time)
        if wake_dt <= now:
            wake_dt += timedelta(days=1)
        if wake_dt.date() <= prof.end_date:
            ok_w, msg_w = schedule_wake_task(wake_dt, prof.end_date)
            checks.append(("Task Scheduler Sabah WakeToRun Görevi", ok_w, msg_w))
    else:
        checks.append((
            "Task Scheduler Sabah WakeToRun Görevi",
            True,
            "Uygulama içinden Kamp Tarih & Stil ayarlarını kaydettiğinizde otomatik kurulur.",
        ))

    for title, ok, detail in checks:
        print(f"  {'[OK]' if ok else '[!]'} {title}: {detail}")

    if not args.no_pause and sys.stdin and sys.stdin.isatty():
        input("\nKapatmak için Enter tuşuna basın...")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

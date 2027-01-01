"""
Sınav Haftası — Dinamik SQLite Veritabanı Katmanı
Kullanıcının seçtiği tarih aralığına ve çalışma stiline göre kamp profilini,
dinamik N-Gün x M-Blok matrisini, dersleri, ihlalleri ve joker haklarını yönetir.
"""
from __future__ import annotations

import contextlib
import json
import sqlite3
import threading
from datetime import date, datetime, time as dtime, timedelta
from pathlib import Path
from typing import Any, Iterator

from config import (
    CampProfile,
    DATA_DIR,
    DB_PATH,
    DEFAULT_SUBJECTS,
    build_daily_schedule,
    default_camp_profile,
)


def _parse_hhmm(val: str, fallback: dtime) -> dtime:
    try:
        hh, mm = map(int, val.strip().split(":")[:2])
        return dtime(hh, mm, 0)
    except Exception:
        return fallback


class CampDatabase:
    def __init__(self, db_path: Path = DB_PATH) -> None:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        self.db_path = db_path
        self._lock = threading.RLock()
        self._init_schema()
        self._seed_defaults()

    @contextlib.contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), timeout=15.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS subjects (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT UNIQUE NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS camp_blocks (
                    camp_date TEXT NOT NULL,
                    day_number INTEGER NOT NULL,
                    block_index INTEGER NOT NULL,
                    scheduled_start TEXT NOT NULL,
                    scheduled_end TEXT NOT NULL,
                    target_seconds INTEGER NOT NULL,
                    focused_seconds INTEGER NOT NULL DEFAULT 0,
                    subject_name TEXT NOT NULL DEFAULT 'Genel Tekrar',
                    status TEXT NOT NULL DEFAULT 'PENDING',
                    violation_count INTEGER NOT NULL DEFAULT 0,
                    joker_used INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (camp_date, block_index)
                );

                CREATE TABLE IF NOT EXISTS subject_time_logs (
                    camp_date TEXT NOT NULL,
                    subject_name TEXT NOT NULL,
                    focused_seconds INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (camp_date, subject_name)
                );

                CREATE TABLE IF NOT EXISTS violations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    camp_date TEXT NOT NULL,
                    block_index INTEGER NOT NULL DEFAULT 0,
                    source TEXT NOT NULL,
                    category TEXT NOT NULL,
                    detail TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS emergency_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    duration_sec INTEGER NOT NULL DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS daily_flags (
                    camp_date TEXT PRIMARY KEY,
                    alarm_dismissed_at TEXT,
                    routine_completed_at TEXT,
                    daily_report_shown INTEGER NOT NULL DEFAULT 0
                );
                """
            )

    def _seed_defaults(self) -> None:
        now_iso = datetime.now().isoformat(timespec="seconds")
        def_prof = default_camp_profile()

        with self._lock, self._connect() as conn:
            existing_subjs = conn.execute("SELECT COUNT(*) AS c FROM subjects").fetchone()["c"]
            if int(existing_subjs) == 0:
                for subj in DEFAULT_SUBJECTS:
                    conn.execute(
                        "INSERT OR IGNORE INTO subjects (name, created_at) VALUES (?, ?)",
                        (subj, now_iso),
                    )

            defaults = {
                "selected_subject": DEFAULT_SUBJECTS[0],
                "remaining_jokers": str(def_prof.total_jokers),
                "joker_active_until_epoch": "0",
                "graceful_exit_until_epoch": "0",
                "camp_finished_processed": "0",
                "spotify_auto_play": "0",
                "spotify_pause_on_break": "1",
                "spotify_uri": "spotify:playlist:37i9dQZF1DWWEJlAGA9gs0",
                "spotify_client_id": "",
                "spotify_client_secret": "",
                "paired_phone_ip": "",
                "paired_phone_model": "",
                "paired_phone_last_seen": "",
            }
            for k, v in defaults.items():
                conn.execute(
                    "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)",
                    (k, v),
                )

        # İlk açılışta varsayılan profil henüz kaydedilmemişse oluştur
        if not self.get_setting("camp_profile_json", ""):
            self.save_camp_profile(def_prof, rebuild_matrix=True)

    # --- Camp Profile (Tarih Aralığı & Çalışma Stili) ---

    def get_camp_profile(self) -> CampProfile:
        raw = self.get_setting("camp_profile_json", "")
        fallback = default_camp_profile()
        if not raw:
            return fallback
        try:
            d = json.loads(raw)
            return CampProfile(
                camp_name=str(d.get("camp_name") or fallback.camp_name),
                start_date=date.fromisoformat(d["start_date"]),
                end_date=date.fromisoformat(d["end_date"]),
                style_key=str(d.get("style_key") or "hardcore_90_15"),
                focus_minutes=int(d.get("focus_minutes", 90)),
                break_minutes=int(d.get("break_minutes", 15)),
                day_start_time=_parse_hhmm(d.get("day_start_time", "07:00"), dtime(7, 0)),
                day_end_time=_parse_hhmm(d.get("day_end_time", "19:00"), dtime(19, 0)),
                lunch_enabled=bool(d.get("lunch_enabled", True)),
                lunch_start_time=_parse_hhmm(d.get("lunch_start_time", "12:00"), dtime(12, 0)),
                lunch_minutes=int(d.get("lunch_minutes", 60)),
                morning_alarm_enabled=bool(d.get("morning_alarm_enabled", True)),
                alarm_time=_parse_hhmm(d.get("alarm_time", "06:00"), dtime(6, 0)),
                morning_routine_enabled=bool(d.get("morning_routine_enabled", True)),
                mandatory_sleep_enabled=bool(d.get("mandatory_sleep_enabled", True)),
                sleep_time=_parse_hhmm(d.get("sleep_time", "23:00"), dtime(23, 0)),
                total_jokers=max(0, int(d.get("total_jokers", 2))),
                configured=bool(d.get("configured", False)),
            )
        except Exception:
            return fallback

    def save_camp_profile(self, profile: CampProfile, rebuild_matrix: bool = True) -> None:
        payload = {
            "camp_name": profile.camp_name,
            "start_date": profile.start_date.isoformat(),
            "end_date": profile.end_date.isoformat(),
            "style_key": profile.style_key,
            "focus_minutes": profile.focus_minutes,
            "break_minutes": profile.break_minutes,
            "day_start_time": profile.day_start_time.strftime("%H:%M"),
            "day_end_time": profile.day_end_time.strftime("%H:%M"),
            "lunch_enabled": profile.lunch_enabled,
            "lunch_start_time": profile.lunch_start_time.strftime("%H:%M"),
            "lunch_minutes": profile.lunch_minutes,
            "morning_alarm_enabled": profile.morning_alarm_enabled,
            "alarm_time": profile.alarm_time.strftime("%H:%M"),
            "morning_routine_enabled": profile.morning_routine_enabled,
            "mandatory_sleep_enabled": profile.mandatory_sleep_enabled,
            "sleep_time": profile.sleep_time.strftime("%H:%M"),
            "total_jokers": profile.total_jokers,
            "configured": profile.configured,
        }
        with self._lock:
            self.set_setting("camp_profile_json", json.dumps(payload, ensure_ascii=False))
            self.set_setting("remaining_jokers", str(profile.total_jokers))
            self.set_setting("joker_active_until_epoch", "0")
            self.set_setting("camp_finished_processed", "0")
            self.set_setting("graceful_exit_until_epoch", "0")
            if rebuild_matrix:
                self._rebuild_blocks_for_profile(profile)

    def _rebuild_blocks_for_profile(self, profile: CampProfile) -> None:
        now_iso = datetime.now().isoformat(timespec="seconds")
        schedule = build_daily_schedule(profile)
        study_slots = [s for s in schedule if s.slot_type == "STUDY"]
        default_subj = self.get_selected_subject()

        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM camp_blocks")
            conn.execute("DELETE FROM daily_flags")
            conn.execute("DELETE FROM violations")
            conn.execute("DELETE FROM emergency_events")
            conn.execute("DELETE FROM subject_time_logs")

            for day_offset in range(profile.total_days):
                d = profile.start_date + timedelta(days=day_offset)
                d_str = d.isoformat()
                conn.execute(
                    "INSERT OR IGNORE INTO daily_flags (camp_date) VALUES (?)",
                    (d_str,),
                )
                for slot in study_slots:
                    conn.execute(
                        """
                        INSERT INTO camp_blocks (
                            camp_date, day_number, block_index,
                            scheduled_start, scheduled_end, target_seconds,
                            focused_seconds, subject_name, status, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, 0, ?, 'PENDING', ?)
                        """,
                        (
                            d_str,
                            day_offset + 1,
                            slot.block_index,
                            slot.start_time.strftime("%H:%M"),
                            slot.end_time.strftime("%H:%M"),
                            slot.duration_min * 60,
                            default_subj,
                            now_iso,
                        ),
                    )

    # --- Settings ---
    def get_setting(self, key: str, default: str = "") -> str:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
            return row["value"] if row else default

    def set_setting(self, key: str, value: str) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, str(value)),
            )

    # --- Subjects ---
    def list_subjects(self) -> list[str]:
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT name FROM subjects ORDER BY id ASC").fetchall()
            return [r["name"] for r in rows]

    def replace_subjects(self, names: list[str]) -> None:
        cleaned = [n.strip() for n in names if n.strip()]
        if not cleaned:
            cleaned = ["Genel Çalışma"]
        now_iso = datetime.now().isoformat(timespec="seconds")
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM subjects")
            for subj in cleaned:
                conn.execute(
                    "INSERT OR IGNORE INTO subjects (name, created_at) VALUES (?, ?)",
                    (subj, now_iso),
                )
        self.set_setting("selected_subject", cleaned[0])

    def add_subject(self, name: str) -> str:
        clean = name.strip()
        if not clean:
            return self.get_selected_subject()
        now_iso = datetime.now().isoformat(timespec="seconds")
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO subjects (name, created_at) VALUES (?, ?)",
                (clean, now_iso),
            )
        return clean

    def get_selected_subject(self) -> str:
        subjs = self.list_subjects()
        fallback = subjs[0] if subjs else "Genel Çalışma"
        cur = self.get_setting("selected_subject", fallback)
        return cur if cur in subjs else fallback

    def set_selected_subject(
        self, subject_name: str, active_camp_date: str | None = None, active_block_index: int = 0
    ) -> str:
        clean = self.add_subject(subject_name)
        self.set_setting("selected_subject", clean)
        if active_camp_date and active_block_index > 0:
            now_iso = datetime.now().isoformat(timespec="seconds")
            with self._lock, self._connect() as conn:
                conn.execute(
                    "UPDATE camp_blocks SET subject_name = ?, updated_at = ? "
                    "WHERE camp_date = ? AND block_index = ?",
                    (clean, now_iso, active_camp_date, active_block_index),
                )
        return clean

    # --- Block & Focus Time Tracking ---
    def record_focus_tick(
        self, camp_date: str, block_index: int, subject_name: str, seconds: int = 1
    ) -> None:
        now_iso = datetime.now().isoformat(timespec="seconds")
        with self._lock, self._connect() as conn:
            if block_index > 0:
                conn.execute(
                    """
                    UPDATE camp_blocks
                    SET focused_seconds = MIN(target_seconds, focused_seconds + ?),
                        subject_name = ?,
                        status = CASE WHEN status = 'PENDING' THEN 'IN_PROGRESS' ELSE status END,
                        updated_at = ?
                    WHERE camp_date = ? AND block_index = ?
                    """,
                    (seconds, subject_name, now_iso, camp_date, block_index),
                )
            conn.execute(
                """
                INSERT INTO subject_time_logs (camp_date, subject_name, focused_seconds)
                VALUES (?, ?, ?)
                ON CONFLICT(camp_date, subject_name)
                DO UPDATE SET focused_seconds = focused_seconds + excluded.focused_seconds
                """,
                (camp_date, subject_name, seconds),
            )

    def finalize_past_blocks(self, current_dt: datetime, camp_start_dt: datetime) -> None:
        now_iso = current_dt.isoformat(timespec="seconds")
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT camp_date, block_index, scheduled_end, target_seconds, focused_seconds, "
                "status, violation_count, joker_used FROM camp_blocks "
                "WHERE status IN ('PENDING', 'IN_PROGRESS')"
            ).fetchall()
            for r in rows:
                b_date = date.fromisoformat(r["camp_date"])
                hh, mm = map(int, r["scheduled_end"].split(":"))
                end_dt = datetime(b_date.year, b_date.month, b_date.day, hh, mm, 0)
                if current_dt >= end_dt:
                    target = max(1, int(r["target_seconds"]))
                    focused = int(r["focused_seconds"])
                    v_count = int(r["violation_count"])
                    joker = int(r["joker_used"])
                    ratio = focused / target

                    if focused == 0 and v_count == 0:
                        new_status = "VIOLATION" if end_dt > camp_start_dt else "PENDING"
                    elif v_count >= 2 or ratio < 0.75:
                        new_status = "VIOLATION"
                    elif v_count == 1 or joker > 0 or ratio < 0.90:
                        new_status = "WARNING"
                    else:
                        new_status = "COMPLETED"

                    if new_status != r["status"]:
                        conn.execute(
                            "UPDATE camp_blocks SET status = ?, updated_at = ? "
                            "WHERE camp_date = ? AND block_index = ?",
                            (new_status, now_iso, r["camp_date"], r["block_index"]),
                        )

    def mark_block_in_progress(self, camp_date: str, block_index: int, subject_name: str) -> None:
        if block_index <= 0:
            return
        now_iso = datetime.now().isoformat(timespec="seconds")
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                UPDATE camp_blocks
                SET status = CASE WHEN status = 'PENDING' THEN 'IN_PROGRESS' ELSE status END,
                    subject_name = ?,
                    updated_at = ?
                WHERE camp_date = ? AND block_index = ?
                """,
                (subject_name, now_iso, camp_date, block_index),
            )

    def get_all_blocks(self) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM camp_blocks ORDER BY camp_date ASC, block_index ASC"
            ).fetchall()
            return [dict(r) for r in rows]

    def get_day_blocks(self, camp_date: str) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM camp_blocks WHERE camp_date = ? ORDER BY block_index ASC",
                (camp_date,),
            ).fetchall()
            return [dict(r) for r in rows]

    # --- Violations ---
    def log_violation(
        self,
        source: str,
        category: str,
        detail: str,
        camp_date: str | None = None,
        block_index: int = 0,
    ) -> int:
        now = datetime.now()
        c_date = camp_date or now.date().isoformat()
        now_iso = now.isoformat(timespec="seconds")
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO violations (timestamp, camp_date, block_index, source, category, detail)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (now_iso, c_date, block_index, source, category, detail),
            )
            if block_index > 0:
                conn.execute(
                    """
                    UPDATE camp_blocks
                    SET violation_count = violation_count + 1,
                        updated_at = ?
                    WHERE camp_date = ? AND block_index = ?
                    """,
                    (now_iso, c_date, block_index),
                )
            return int(cur.lastrowid)

    def get_violations(self, camp_date: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            if camp_date:
                rows = conn.execute(
                    "SELECT * FROM violations WHERE camp_date = ? ORDER BY id DESC LIMIT ?",
                    (camp_date, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM violations ORDER BY id DESC LIMIT ?",
                    (limit,),
                ).fetchall()
            return [dict(r) for r in rows]

    def get_violation_counts(self) -> dict[str, int]:
        today_str = datetime.now().date().isoformat()
        with self._lock, self._connect() as conn:
            total = conn.execute("SELECT COUNT(*) AS c FROM violations").fetchone()["c"]
            today = conn.execute(
                "SELECT COUNT(*) AS c FROM violations WHERE camp_date = ?", (today_str,)
            ).fetchone()["c"]
            return {"today": int(today), "total": int(total)}

    def reset_precamp_test_data(self) -> None:
        prof = self.get_camp_profile()
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM violations")
            conn.execute("DELETE FROM emergency_events")
            conn.execute("DELETE FROM subject_time_logs")
            conn.execute(
                "UPDATE camp_blocks SET focused_seconds = 0, status = 'PENDING', "
                "violation_count = 0, joker_used = 0"
            )
        self.set_setting("remaining_jokers", str(prof.total_jokers))
        self.set_setting("joker_active_until_epoch", "0")

    # --- Emergency Jokers & Safe Exit ---
    def get_remaining_jokers(self) -> int:
        prof = self.get_camp_profile()
        try:
            return max(0, int(self.get_setting("remaining_jokers", str(prof.total_jokers))))
        except ValueError:
            return 0

    def consume_emergency_joker(
        self, reason: str, duration_sec: int, camp_date: str | None = None, block_index: int = 0
    ) -> tuple[bool, int]:
        with self._lock:
            rem = self.get_remaining_jokers()
            if rem <= 0:
                return False, 0
            new_rem = rem - 1
            until_epoch = int(datetime.now().timestamp()) + duration_sec
            self.set_setting("remaining_jokers", str(new_rem))
            self.set_setting("joker_active_until_epoch", str(until_epoch))
            now_iso = datetime.now().isoformat(timespec="seconds")
            with self._connect() as conn:
                conn.execute(
                    "INSERT INTO emergency_events (timestamp, event_type, reason, duration_sec) "
                    "VALUES (?, 'JOKER_15MIN', ?, ?)",
                    (now_iso, reason or "Acil Durum Jokeri", duration_sec),
                )
                if camp_date and block_index > 0:
                    conn.execute(
                        "UPDATE camp_blocks SET joker_used = joker_used + 1, updated_at = ? "
                        "WHERE camp_date = ? AND block_index = ?",
                        (now_iso, camp_date, block_index),
                    )
            return True, new_rem

    def record_safe_exit(self, reason: str, grace_seconds: int = 3600) -> None:
        now = datetime.now()
        now_epoch = int(now.timestamp())
        self.set_setting("safe_exit_latched", "1")
        self.set_setting("safe_exit_latched_date", now.date().isoformat())
        self.set_setting("watchdog_active_mode", "FREE")
        self.set_setting("graceful_exit_until_epoch", str(now_epoch + grace_seconds))
        now_iso = now.isoformat(timespec="seconds")
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO emergency_events (timestamp, event_type, reason, duration_sec) "
                "VALUES (?, 'SAFE_EXIT_20SEC', ?, ?)",
                (now_iso, reason, grace_seconds),
            )

    def clear_safe_exit_latch(self) -> None:
        self.set_setting("safe_exit_latched", "0")
        self.set_setting("graceful_exit_until_epoch", "0")

    def set_graceful_exit_window(self, grace_seconds: int = 20) -> None:
        now_epoch = int(datetime.now().timestamp())
        self.set_setting("graceful_exit_until_epoch", str(now_epoch + grace_seconds))

    def is_graceful_exit_active(self) -> bool:
        if self.get_setting("safe_exit_latched", "0") == "1":
            return True
        try:
            until_ep = int(self.get_setting("graceful_exit_until_epoch", "0"))
            return int(datetime.now().timestamp()) <= until_ep
        except ValueError:
            return False

    # --- Daily Flags ---
    def get_daily_flags(self, camp_date: str) -> dict[str, Any]:
        with self._lock, self._connect() as conn:
            conn.execute("INSERT OR IGNORE INTO daily_flags (camp_date) VALUES (?)", (camp_date,))
            row = conn.execute(
                "SELECT * FROM daily_flags WHERE camp_date = ?", (camp_date,)
            ).fetchone()
            return dict(row)

    def set_alarm_dismissed(self, camp_date: str) -> None:
        now_iso = datetime.now().isoformat(timespec="seconds")
        with self._lock, self._connect() as conn:
            conn.execute("INSERT OR IGNORE INTO daily_flags (camp_date) VALUES (?)", (camp_date,))
            conn.execute(
                "UPDATE daily_flags SET alarm_dismissed_at = ? WHERE camp_date = ?",
                (now_iso, camp_date),
            )

    def set_routine_completed(self, camp_date: str) -> None:
        now_iso = datetime.now().isoformat(timespec="seconds")
        with self._lock, self._connect() as conn:
            conn.execute("INSERT OR IGNORE INTO daily_flags (camp_date) VALUES (?)", (camp_date,))
            conn.execute(
                "UPDATE daily_flags SET routine_completed_at = ? WHERE camp_date = ?",
                (now_iso, camp_date),
            )

    def set_daily_report_shown(self, camp_date: str) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("INSERT OR IGNORE INTO daily_flags (camp_date) VALUES (?)", (camp_date,))
            conn.execute(
                "UPDATE daily_flags SET daily_report_shown = 1 WHERE camp_date = ?",
                (camp_date,),
            )

    # --- Analytics ---
    def get_subject_breakdown(self, camp_date: str | None = None) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            if camp_date:
                rows = conn.execute(
                    """
                    SELECT subject_name, SUM(focused_seconds) AS total_seconds
                    FROM subject_time_logs
                    WHERE camp_date = ?
                    GROUP BY subject_name
                    ORDER BY total_seconds DESC
                    """,
                    (camp_date,),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT subject_name, SUM(focused_seconds) AS total_seconds
                    FROM subject_time_logs
                    GROUP BY subject_name
                    ORDER BY total_seconds DESC
                    """
                ).fetchall()
            return [
                {
                    "subject": r["subject_name"],
                    "seconds": int(r["total_seconds"] or 0),
                    "minutes": round(int(r["total_seconds"] or 0) / 60.0, 1),
                    "hours": round(int(r["total_seconds"] or 0) / 3600.0, 2),
                }
                for r in rows
            ]

    def get_camp_progress_summary(self) -> dict[str, Any]:
        with self._lock, self._connect() as conn:
            total_focused_row = conn.execute(
                "SELECT COALESCE(SUM(focused_seconds), 0) AS s FROM subject_time_logs"
            ).fetchone()
            blocks_rows = conn.execute("SELECT * FROM camp_blocks").fetchall()
            total_focused_sec = int(total_focused_row["s"] or 0)
            target_total_sec = max(1, sum(int(r["target_seconds"]) for r in blocks_rows))
            completed_blocks = sum(1 for r in blocks_rows if r["status"] == "COMPLETED")
            warning_blocks = sum(1 for r in blocks_rows if r["status"] == "WARNING")
            violation_blocks = sum(1 for r in blocks_rows if r["status"] == "VIOLATION")
            pct = min(100.0, round((total_focused_sec / target_total_sec) * 100.0, 1))
            return {
                "focused_seconds": total_focused_sec,
                "focused_hours": round(total_focused_sec / 3600.0, 1),
                "target_seconds": target_total_sec,
                "target_hours": round(target_total_sec / 3600.0, 1),
                "percentage": pct,
                "total_blocks": len(blocks_rows),
                "completed_blocks": completed_blocks,
                "warning_blocks": warning_blocks,
                "violation_blocks": violation_blocks,
            }

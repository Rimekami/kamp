"""
Sınav Haftası — Dinamik Tarih Aralığı & Çalışma Stili Destekli Ana Durum Makinesi
(PRE_CAMP -> CAMP_ACTIVE -> POST_CAMP)
"""
from __future__ import annotations

import logging
import random
import threading
import time
from datetime import datetime, time as dtime, timedelta
from typing import Any

from audio_controller import AudioAlarmController
from config import (
    ALARM_MATH_QUESTION_COUNT,
    ALARM_TYPING_TEXTS,
    CHECKIN_MAX_INTERVAL_SEC,
    CHECKIN_MIN_INTERVAL_SEC,
    CHECKIN_RESPONSE_TIMEOUT_SEC,
    CampProfile,
    EMERGENCY_JOKER_DURATION_SEC,
    FIREFOX_HEARTBEAT_TIMEOUT_SEC,
    IDLE_TRIGGER_SEC,
    MANDATORY_SLEEP_GRACE_SEC,
    MORNING_ROUTINE_STEPS,
    STUDY_STYLE_PRESETS,
    SUPPORTED_EXTENSION_BROWSERS,
    ScheduledSlot,
    build_daily_schedule,
)
from database import CampDatabase
from report_generator import build_daily_summary, generate_final_camp_reports
from spotify_controller import SpotifyController
from system_enforcer import (
    enforce_process_blacklist,
    enter_sleep_mode,
    get_idle_seconds,
    get_local_lan_ips,
    get_running_supported_browsers,
    is_workstation_locked,
    remove_all_camp_persistence,
    schedule_wake_task,
    terminate_browser_process,
)

logger = logging.getLogger("sinav_haftasi.engine")


def generate_math_challenges(count: int = ALARM_MATH_QUESTION_COUNT) -> list[dict[str, Any]]:
    questions: list[dict[str, Any]] = []
    for i in range(count):
        kind = i % 3
        if kind == 0:
            a, b, c = random.randint(14, 49), random.randint(13, 48), random.randint(7, 25)
            expr, ans = f"({a} + {b}) - {c}", (a + b) - c
        elif kind == 1:
            a, b, c = random.randint(6, 14), random.randint(7, 13), random.randint(11, 35)
            expr, ans = f"({a} × {b}) + {c}", (a * b) + c
        else:
            a, b, c = random.randint(8, 16), random.randint(6, 12), random.randint(5, 19)
            expr, ans = f"({a} × {b}) - {c}", (a * b) - c
        questions.append({"index": i + 1, "question": expr, "answer": ans})
    return questions


class CampEngine:
    def __init__(self, db: CampDatabase) -> None:
        self.db = db
        self.audio = AudioAlarmController()
        self.spotify = SpotifyController(db)
        self._lock = threading.RLock()

        self.profile: CampProfile = self.db.get_camp_profile()
        self.daily_schedule: list[ScheduledSlot] = build_daily_schedule(self.profile)

        self.lifecycle_phase: str = "PRE_CAMP"
        self.mode: str = "PRE_CAMP"
        self.sub_mode: str = "COUNTDOWN"
        self.status_label: str = "Kamp Beklemede"
        self.remaining_seconds: int = 0
        self.block_end_epoch_ms: int = 0
        self.active_camp_date: str = datetime.now().date().isoformat()
        self.active_day_number: int = 0
        self.active_block_index: int = 0
        self.active_slot_label: str = ""

        # PRE-CAMP Test Simülasyonu
        self.is_test_simulation: bool = False
        self._test_mode: str | None = None
        self._test_end_epoch: float = 0.0
        self._test_remaining_sec_float: float = 0.0

        # Sayaç Dondurma Takibi
        self._last_tick_mono: float = time.monotonic()
        self._active_study_slot_key: tuple[str, int] = ("", 0)
        self._slot_paused_accum_sec: float = 0.0
        self._frozen_study_remaining_sec: int | None = None

        # Alarm & Sabah Rutini
        self.alarm_active: bool = False
        self.alarm_math_questions: list[dict[str, Any]] = []
        self.alarm_typing_text: str = ""
        self._routine_started_epoch: float = 0.0
        self._routine_step_index: int = 0
        self._routine_step_started_epoch: float = 0.0
        self._camp_start_sound_played_date: str = ""

        # Periyodik "Çalışıyor musun?" Kontrolü
        self.checkin_pending: bool = False
        self.checkin_deadline_epoch: float = 0.0
        self.checkin_paused: bool = False
        self._next_checkin_epoch: float = 0.0
        self._last_idle_triggered_epoch: float = 0.0
        self._last_warning_beep_epoch: float = 0.0

        # Çoklu Tarayıcı Web Eklentisi Heartbeat Takibi (Chrome, Edge, Brave, Opera, Vivaldi, Firefox)
        self.last_firefox_heartbeat_epoch: float = 0.0
        self.firefox_incognito_allowed: bool | None = None
        self.firefox_heartbeat_missing: bool = False
        self.connected_browser_names: list[str] = []
        self._browser_hb_by_exe: dict[str, float] = {}
        self._browser_hb_by_slug: dict[str, float] = {}
        self._browser_seen_running_since: dict[str, float] = {}
        self._firefox_violation_logged_for_outage: bool = False

        # Android Telefon Bağlantısı
        self.last_phone_poll_epoch: float = 0.0
        self.last_phone_ip: str = self.db.get_setting("paired_phone_ip", "")
        self.last_phone_model: str = self.db.get_setting("paired_phone_model", "")

        # Gece Uykusu Takibi
        self.sleep_warning_active: bool = False
        self.mandatory_sleep_countdown: int = -1
        self._mandatory_sleep_started_epoch: float = 0.0
        self._last_sleep_executed_date: str = ""
        self._wake_task_scheduled_for_date: str = ""

        self.pending_daily_summary: dict[str, Any] | None = None
        self.pending_final_report: dict[str, Any] | None = None
        self.recent_killed_alert: str = ""
        self._recent_killed_alert_until: float = 0.0
        self.safe_exit_releasing: bool = False

        self._prev_effective_mode: str = ""
        self._running = False
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        with self._lock:
            if self._running:
                return
            self._running = True
            self.tick()
            self._thread = threading.Thread(target=self._loop, name="CampEngineLoop", daemon=True)
            self._thread.start()

    def stop(self) -> None:
        with self._lock:
            self._running = False
        self.audio.stop_alarm()

    def _loop(self) -> None:
        while self._running:
            try:
                self.tick()
            except Exception as exc:
                logger.exception("CampEngine döngü hatası: %s", exc)
            time.sleep(1.0)

    # --- Kamp Profili & Stil Güncelleme ---

    def can_edit_camp_profile(self) -> bool:
        """Aktif başlamış bir kampın ortasında kuralları gevşetmeyi önler; PRE_CAMP veya POST_CAMP'te serbesttir."""
        with self._lock:
            if not self.profile.configured:
                return True
            now = datetime.now()
            return now < self.profile.camp_start_dt or now >= self.profile.camp_end_dt

    def apply_new_profile(
        self, new_profile: CampProfile, custom_subjects: list[str] | None = None
    ) -> tuple[bool, str]:
        with self._lock:
            if not self.can_edit_camp_profile():
                return False, "Aktif kamp devam ederken tarih ve kilit kuralları değiştirilemez!"

            self.stop_test_mode()
            if custom_subjects is not None:
                self.db.replace_subjects(custom_subjects)

            self.db.save_camp_profile(new_profile, rebuild_matrix=True)
            self.profile = self.db.get_camp_profile()
            self.daily_schedule = build_daily_schedule(self.profile)
            self._active_study_slot_key = ("", 0)
            self._slot_paused_accum_sec = 0.0
            self._frozen_study_remaining_sec = None
            self._wake_task_scheduled_for_date = ""

            now = datetime.now()
            # Kullanıcı kampı BUGÜN başlattıysa ve sabah alarm saati zaten geçmişse, geçmiş alarmı tetikleme
            if self.profile.start_date == now.date() and now.time() >= self.profile.day_start_time:
                self.db.set_alarm_dismissed(now.date().isoformat())
                self.db.set_routine_completed(now.date().isoformat())

            if self.profile.morning_alarm_enabled and now < self.profile.camp_end_dt:
                first_wake_day = max(self.profile.start_date, now.date())
                wake_dt = datetime.combine(first_wake_day, self.profile.wake_time)
                if wake_dt <= now:
                    wake_dt += timedelta(days=1)
                if wake_dt.date() <= self.profile.end_date:
                    schedule_wake_task(wake_dt, self.profile.end_date)

            self.tick()
            return True, f"'{self.profile.camp_name}' ({self.profile.total_days} gün) başarıyla yapılandırıldı."

    # --- Dış Tetikleyiciler ---

    def record_extension_heartbeat(
        self,
        browser_slug: str = "chrome",
        browser_exe: str = "",
        incognito_allowed: bool | None = None,
    ) -> None:
        with self._lock:
            now_ep = time.time()
            self.last_firefox_heartbeat_epoch = now_ep
            slug = (browser_slug or "chrome").lower().strip()
            self._browser_hb_by_slug[slug] = now_ep
            if browser_exe:
                self._browser_hb_by_exe[browser_exe.lower()] = now_ep

            if incognito_allowed is not None:
                self.firefox_incognito_allowed = incognito_allowed
            if self.firefox_heartbeat_missing:
                self.firefox_heartbeat_missing = False
                self._firefox_violation_logged_for_outage = False

    def record_firefox_heartbeat(self, incognito_allowed: bool | None = None) -> None:
        self.record_extension_heartbeat(
            browser_slug="firefox",
            browser_exe="firefox.exe",
            incognito_allowed=incognito_allowed,
        )

    def record_phone_heartbeat(self, client_ip: str, device_model: str = "Android Telefon") -> None:
        with self._lock:
            self.last_phone_poll_epoch = time.time()
            if client_ip and not client_ip.startswith("127."):
                self.last_phone_ip = client_ip
                self.db.set_setting("paired_phone_ip", client_ip)
            if device_model:
                self.last_phone_model = device_model
                self.db.set_setting("paired_phone_model", device_model)
            self.db.set_setting(
                "paired_phone_last_seen", datetime.now().isoformat(timespec="seconds")
            )

    def select_subject(self, subject_name: str) -> str:
        with self._lock:
            return self.db.set_selected_subject(
                subject_name,
                active_camp_date=self.active_camp_date,
                active_block_index=self.active_block_index,
            )

    # --- PRE-CAMP Test Araçları ---

    def is_precamp_testing_allowed(self) -> bool:
        with self._lock:
            return (not self.profile.configured) or (datetime.now() < self.profile.camp_start_dt)

    def trigger_test_mode(self, target: str) -> tuple[bool, str]:
        if not self.is_precamp_testing_allowed():
            return False, "Kamp aktif olduğu için test butonları devre dışıdır."

        with self._lock:
            now_ep = time.time()
            self.is_test_simulation = True
            self.checkin_pending = False
            self.checkin_paused = False
            self.firefox_heartbeat_missing = False
            self._last_tick_mono = time.monotonic()

            if target == "ALARM":
                self._test_mode = "ALARM"
                self._test_remaining_sec_float = 1800.0
                self._test_end_epoch = now_ep + 1800.0
                self._prepare_and_start_alarm()
                return True, "Alarm testi başlatıldı (Hoparlör %100 + 2 Aşamalı Kapatma)."
            elif target == "STUDY":
                self.audio.stop_alarm()
                self.alarm_active = False
                self._test_mode = "STUDY"
                dur_sec = float(self.profile.focus_minutes * 60)
                self._test_remaining_sec_float = dur_sec
                self._test_end_epoch = now_ep + dur_sec
                self.remaining_seconds = int(dur_sec)
                self._schedule_next_random_checkin(now_ep)
                self._browser_seen_running_since.clear()
                self.spotify.on_study_block_started()
                return True, "Ders Modu testi başlatıldı (PC, Firefox ve Android Telefon Kilidi devrede)."
            elif target == "BREAK":
                self.audio.stop_alarm()
                self.alarm_active = False
                self._test_mode = "BREAK"
                dur_sec = float(self.profile.break_minutes * 60)
                self._test_remaining_sec_float = dur_sec
                self._test_end_epoch = now_ep + dur_sec
                self.remaining_seconds = int(dur_sec)
                self.spotify.on_break_started()
                return True, "Mola Modu testi başlatıldı."
            return False, f"Bilinmeyen test modu: {target}"

    def stop_test_mode(self) -> tuple[bool, str]:
        with self._lock:
            self.is_test_simulation = False
            self._test_mode = None
            self._test_end_epoch = 0.0
            self._test_remaining_sec_float = 0.0
            self.alarm_active = False
            self.checkin_pending = False
            self.checkin_paused = False
            self.firefox_heartbeat_missing = False
            self.audio.stop_alarm()
            return True, "Test simülasyonu durduruldu."

    def reset_precamp_test_records(self) -> tuple[bool, str]:
        if not self.is_precamp_testing_allowed():
            return False, "Kamp aktifken veriler sıfırlanamaz."
        with self._lock:
            self.db.reset_precamp_test_data()
            return True, "Test kaynaklı deneme ihlalleri ve acil joker hakları sıfırlandı."

    # --- Alarm İşlemleri ---

    def _prepare_and_start_alarm(self) -> None:
        if not self.alarm_active:
            self.alarm_math_questions = generate_math_challenges(ALARM_MATH_QUESTION_COUNT)
            self.alarm_typing_text = random.choice(ALARM_TYPING_TEXTS)
            self.alarm_active = True
        self.audio.start_alarm()

    def mute_alarm_90s(self) -> int:
        return self.audio.mute_temporarily_90s()

    def verify_and_dismiss_alarm_math(self, answers: list[int]) -> tuple[bool, str]:
        with self._lock:
            if not self.alarm_active:
                return True, "Alarm zaten kapalı."
            if len(answers) != len(self.alarm_math_questions):
                return False, "Tüm matematik sorularını yanıtlayın."
            for q, user_ans in zip(self.alarm_math_questions, answers):
                if int(user_ans) != int(q["answer"]):
                    return False, f"{q['index']}. sorunun cevabı hatalı!"
            self._complete_alarm_dismissal()
            return True, "Alarm kapatıldı."

    def verify_and_dismiss_alarm_typing(self, typed_text: str) -> tuple[bool, str]:
        with self._lock:
            if not self.alarm_active:
                return True, "Alarm zaten kapalı."
            if typed_text.strip() != self.alarm_typing_text.strip():
                return False, "Metin birebir eşleşmiyor."
            self._complete_alarm_dismissal()
            return True, "Alarm kapatıldı."

    def _complete_alarm_dismissal(self) -> None:
        self.alarm_active = False
        self.audio.stop_alarm()
        now = datetime.now()
        if self.is_test_simulation and self._test_mode == "ALARM":
            self.is_test_simulation = False
            self._test_mode = None
            return
        today_str = now.date().isoformat()
        self.db.set_alarm_dismissed(today_str)
        if self.profile.morning_routine_enabled and now.time() < self.profile.day_start_time:
            self._routine_started_epoch = time.time()
            self._routine_step_index = 0
            self._routine_step_started_epoch = time.time()

    # --- Periyodik Kontrol ---

    def _schedule_next_random_checkin(self, base_epoch: float | None = None) -> None:
        b = base_epoch or time.time()
        self._next_checkin_epoch = b + random.randint(
            CHECKIN_MIN_INTERVAL_SEC, CHECKIN_MAX_INTERVAL_SEC
        )

    def confirm_checkin(self) -> None:
        with self._lock:
            self.checkin_pending = False
            self.checkin_paused = False
            self._schedule_next_random_checkin(time.time())

    def resume_after_missed_checkin(self) -> None:
        with self._lock:
            self.checkin_pending = False
            self.checkin_paused = False
            self._schedule_next_random_checkin(time.time())

    def trigger_checkin_now_for_test(self) -> bool:
        with self._lock:
            if self.mode != "STUDY":
                return False
            self.checkin_pending = True
            self.checkin_deadline_epoch = time.time() + CHECKIN_RESPONSE_TIMEOUT_SEC
            self.audio.play_checkin_chime()
            return True

    # --- Acil Durum Jokeri ---

    def activate_emergency_joker(self, reason: str = "Acil Durum Molası") -> tuple[bool, str]:
        with self._lock:
            if self.mode != "STUDY":
                return False, "Acil Joker yalnızca STUDY modundayken kullanılabilir."
            ok, remaining = self.db.consume_emergency_joker(
                reason=reason,
                duration_sec=EMERGENCY_JOKER_DURATION_SEC,
                camp_date=self.active_camp_date,
                block_index=self.active_block_index,
            )
            if not ok:
                return False, "Tanımlanan tüm Acil Joker haklarınız tükenmiştir!"
            self.checkin_pending = False
            self.checkin_paused = False
            self.firefox_heartbeat_missing = False
            self.spotify.on_break_started()
            return True, f"15 dakikalık Acil Durum Molası başlatıldı. Kalan: {remaining}/{self.profile.total_jokers}"

    def begin_safe_exit_release(self, reason: str) -> float:
        """
        20 saniyelik Acil Güvenli Kurtarma tamamlandığında uygulamayı kapatmadan ÖNCE
        telefon kilidini ve tüm tarayıcı eklentilerini FREE + block_end_epoch_ms=0 ile serbest bırakır.
        """
        with self._lock:
            release_ep = time.time()
            self.db.log_violation(
                source="SAFE_EXIT",
                category="EMERGENCY_FORCE_EXIT",
                detail=f"20 sn basılı tutmalı acil kurtarma kullanıldı. Gerekçe: {reason}",
                camp_date=self.active_camp_date,
                block_index=self.active_block_index,
            )
            self.db.record_safe_exit(reason=reason, grace_seconds=3600)
            self.safe_exit_releasing = True
            self.is_test_simulation = False
            self._test_mode = None
            self.mode = "FREE"
            self.sub_mode = "SAFE_EXIT_RELEASE"
            self.status_label = "Acil Güvenli Kurtarma — Cihaz Kilitleri Açıldı"
            self.active_slot_label = "Güvenli Kapanış"
            self.remaining_seconds = 0
            self.block_end_epoch_ms = 0
            self.alarm_active = False
            self.checkin_pending = False
            self.checkin_paused = False
            self.firefox_heartbeat_missing = False
            self.sleep_warning_active = False
            self.mandatory_sleep_countdown = -1
            self.audio.stop_alarm()
            return release_ep

    # --- Ana Saniyelik Döngü ---

    def tick(self) -> None:
        now = datetime.now()
        now_ep = time.time()
        now_mono = time.monotonic()

        with self._lock:
            if self.safe_exit_releasing:
                self.mode = "FREE"
                self.sub_mode = "SAFE_EXIT_RELEASE"
                self.remaining_seconds = 0
                self.block_end_epoch_ms = 0
                self.alarm_active = False
                return

            dt = max(0.0, min(5.0, now_mono - self._last_tick_mono))
            self._last_tick_mono = now_mono

            if self.mode == "STUDY" and self.checkin_pending and now_ep >= self.checkin_deadline_epoch:
                self._trigger_checkin_timeout_pause(now_ep)

            # Henüz kullanıcı kurulum sihirbazını onaylamadıysa veya başlangıç tarihinden önceyse: PRE_CAMP
            if (not self.profile.configured) or (now < self.profile.camp_start_dt):
                self.lifecycle_phase = "PRE_CAMP"
                if self.is_test_simulation and self._test_mode:
                    self._tick_precamp_simulation(now, now_ep, dt)
                else:
                    self._tick_precamp_idle(now)
            elif now >= self.profile.camp_end_dt:
                if self.is_test_simulation:
                    self.is_test_simulation = False
                    self._test_mode = None
                self.lifecycle_phase = "POST_CAMP"
                self._tick_post_camp(now)
            else:
                if self.is_test_simulation:
                    self.is_test_simulation = False
                    self._test_mode = None
                self.lifecycle_phase = "CAMP_ACTIVE"
                self._tick_camp_active(now, now_ep, dt)

            if self.mode != self._prev_effective_mode:
                if self.mode == "STUDY":
                    self._schedule_next_random_checkin(now_ep)
                    self._browser_seen_running_since.clear()
                    self.spotify.on_study_block_started()
                elif self._prev_effective_mode == "STUDY" and self.mode in ("BREAK", "FREE", "CAMP_FINISHED"):
                    self.checkin_pending = False
                    self.checkin_paused = False
                    self.firefox_heartbeat_missing = False
                    self._frozen_study_remaining_sec = None
                    self.spotify.on_break_started()
                self._prev_effective_mode = self.mode

            if self.mode == "STUDY":
                self._enforce_study_guards(now, now_ep)

    def _tick_precamp_idle(self, now: datetime) -> None:
        self.mode = "PRE_CAMP"
        self.sub_mode = "COUNTDOWN"
        start_str = self.profile.camp_start_dt.strftime("%d.%m.%Y %H:%M")
        if not self.profile.configured:
            self.status_label = "Kamp Kurulumu Bekleniyor ('Kamp Tarih & Stil Ayarları'ndan başlatın)"
        else:
            self.status_label = f"{self.profile.camp_name} — {start_str}'de Başlıyor"
        self.remaining_seconds = max(0, int((self.profile.camp_start_dt - now).total_seconds()))
        self.block_end_epoch_ms = 0
        self.active_block_index = 0
        self.active_day_number = 0
        self.active_slot_label = "Hazırlık & Test Modu"
        self.sleep_warning_active = False
        self.mandatory_sleep_countdown = -1

    def _tick_precamp_simulation(self, now: datetime, now_ep: float, dt: float) -> None:
        is_paused = (self._test_mode == "STUDY") and (
            self.checkin_paused or self.firefox_heartbeat_missing
        )
        if not is_paused:
            self._test_remaining_sec_float = max(0.0, self._test_remaining_sec_float - dt)

        rem = int(round(self._test_remaining_sec_float))
        if rem <= 0 and not is_paused:
            self.stop_test_mode()
            self._tick_precamp_idle(now)
            return

        self._test_end_epoch = now_ep + self._test_remaining_sec_float
        self.remaining_seconds = rem
        self.active_camp_date = self.profile.start_date.isoformat()
        self.active_day_number = 1

        if self._test_mode == "ALARM":
            self.mode = "FREE"
            self.sub_mode = "ALARM_TEST"
            self.status_label = "PRE-CAMP Alarm Testi Aktif"
            self.active_slot_label = "Sabah Alarmı Simülasyonu"
            self.block_end_epoch_ms = 0
        elif self._test_mode == "STUDY":
            self.mode = "STUDY"
            self.sub_mode = "STUDY_TEST"
            self.status_label = (
                "SAYAÇ DURDURULDU (Onay Bekleniyor)" if is_paused else "PRE-CAMP Ders Modu Testi"
            )
            self.active_block_index = 1
            self.active_slot_label = f"Test Bloğu ({self.profile.focus_minutes} dk Odak)"
            self.block_end_epoch_ms = int(self._test_end_epoch * 1000)
        elif self._test_mode == "BREAK":
            self.mode = "BREAK"
            self.sub_mode = "BREAK_TEST"
            self.status_label = "PRE-CAMP Mola Modu Testi"
            self.active_block_index = 0
            self.active_slot_label = f"Test Molası ({self.profile.break_minutes} dk)"
            self.block_end_epoch_ms = int(self._test_end_epoch * 1000)

    def _tick_camp_active(self, now: datetime, now_ep: float, dt: float) -> None:
        p = self.profile
        today = now.date()
        today_str = today.isoformat()
        cur_time = now.time()
        self.active_camp_date = today_str
        self.active_day_number = (today - p.start_date).days + 1

        self.db.finalize_past_blocks(now, p.camp_start_dt)
        flags = self.db.get_daily_flags(today_str)

        if p.morning_alarm_enabled:
            next_day = today + timedelta(days=1)
            if next_day <= p.end_date and self._wake_task_scheduled_for_date != next_day.isoformat():
                schedule_wake_task(datetime.combine(next_day, p.wake_time), p.end_date)
                self._wake_task_scheduled_for_date = next_day.isoformat()

        # Sabah Alarmı ve Uyanış
        if p.morning_alarm_enabled:
            if cur_time < p.wake_time:
                self.mode = "FREE"
                self.sub_mode = "NIGHT_SLEEP"
                self.status_label = f"Gece Uyku Zamanı ({p.wake_time.strftime('%H:%M')} Uyanış)"
                wake_today = datetime.combine(today, p.wake_time)
                self.remaining_seconds = max(0, int((wake_today - now).total_seconds()))
                self.block_end_epoch_ms = 0
                self.active_block_index = 0
                return

            if p.wake_time <= cur_time < p.alarm_time:
                self.mode = "FREE"
                self.sub_mode = "WAKE_PREP"
                self.status_label = f"Sistem Uyandı — {p.alarm_time.strftime('%H:%M')} Alarmına Hazırlanıyor"
                alarm_dt = datetime.combine(today, p.alarm_time)
                self.remaining_seconds = max(0, int((alarm_dt - now).total_seconds()))
                self.block_end_epoch_ms = 0
                self.active_block_index = 0
                if int(now_ep) % 10 == 0:
                    self.audio.force_internal_speaker_and_max_volume(set_max_volume=True)
                return

            if cur_time < p.day_end_time and not flags.get("alarm_dismissed_at"):
                self.mode = "FREE"
                self.sub_mode = "MORNING_ALARM"
                self.status_label = "SABAH ALARMI — Kapatmak İçin Doğrulamayı Çözün"
                self.active_slot_label = "Sabah Alarmı Aktif"
                self.remaining_seconds = 0
                self.block_end_epoch_ms = 0
                self.active_block_index = 0
                if not self.alarm_active:
                    self._prepare_and_start_alarm()
                return

        # Sabah Rutini Fazı
        if cur_time < p.day_start_time:
            self.mode = "FREE"
            self.active_block_index = 0
            self.block_end_epoch_ms = 0
            if p.morning_routine_enabled:
                self.sub_mode = "MORNING_ROUTINE"
                self._update_morning_routine_state(now, now_ep)
            else:
                self.sub_mode = "MORNING_PREP"
                start_dt = datetime.combine(today, p.day_start_time)
                self.remaining_seconds = max(0, int((start_dt - now).total_seconds()))
                self.status_label = f"Ders Başlangıcına ({p.day_start_time.strftime('%H:%M')}) Hazırlık"
                self.active_slot_label = "Serbest Sabah Hazırlığı"
            return

        if cur_time >= p.day_start_time and self._camp_start_sound_played_date != today_str:
            self._camp_start_sound_played_date = today_str
            self.db.set_routine_completed(today_str)
            start_plus_2m = (datetime.combine(today, p.day_start_time) + timedelta(minutes=2)).time()
            if cur_time < start_plus_2m:
                self.audio.play_camp_started_sound()

        # Günlük Çalışma Saatleri
        if p.day_start_time <= cur_time < p.day_end_time:
            self.sleep_warning_active = False
            self.mandatory_sleep_countdown = -1

            joker_until = int(self.db.get_setting("joker_active_until_epoch", "0") or "0")
            if now_ep < joker_until:
                self.mode = "BREAK"
                self.sub_mode = "JOKER_BREAK"
                self.status_label = "Acil Durum Jokeri Aktif (15 Dk Mola)"
                self.active_slot_label = "Acil Durum Molası"
                self.remaining_seconds = max(0, int(joker_until - now_ep))
                self.block_end_epoch_ms = joker_until * 1000
                return

            slot, hard_cap_dt = self._resolve_active_camp_slot(today, now, cur_time)
            if slot is not None:
                self.active_slot_label = slot.label
                if slot.slot_type == "STUDY":
                    slot_key = (today_str, slot.block_index)
                    if slot_key != self._active_study_slot_key:
                        self._active_study_slot_key = slot_key
                        self._slot_paused_accum_sec = 0.0
                        self._frozen_study_remaining_sec = None

                    is_paused = self.checkin_paused or self.firefox_heartbeat_missing
                    base_end_dt = datetime.combine(today, slot.end_time)

                    if is_paused:
                        self._slot_paused_accum_sec += dt
                        if self._frozen_study_remaining_sec is None:
                            eff_end = min(
                                hard_cap_dt,
                                base_end_dt + timedelta(seconds=self._slot_paused_accum_sec),
                            )
                            self._frozen_study_remaining_sec = max(
                                0, int(round((eff_end - now).total_seconds()))
                            )
                        self.remaining_seconds = self._frozen_study_remaining_sec
                        self.block_end_epoch_ms = int((now_ep + self.remaining_seconds) * 1000)
                    else:
                        self._frozen_study_remaining_sec = None
                        eff_end = min(
                            hard_cap_dt,
                            base_end_dt + timedelta(seconds=self._slot_paused_accum_sec),
                        )
                        self.remaining_seconds = max(0, int(round((eff_end - now).total_seconds())))
                        self.block_end_epoch_ms = int(eff_end.timestamp() * 1000)

                    self.mode = "STUDY"
                    self.sub_mode = "DEEP_FOCUS"
                    self.active_block_index = slot.block_index
                    self.status_label = (
                        f"SAYAÇ DURDURULDU • Gün {self.active_day_number}/{p.total_days} • {slot.label}"
                        if is_paused
                        else f"Gün {self.active_day_number}/{p.total_days} • {slot.label}"
                    )
                    subj = self.db.get_selected_subject()
                    self.db.mark_block_in_progress(today_str, slot.block_index, subj)
                else:
                    self._frozen_study_remaining_sec = None
                    end_dt = datetime.combine(today, slot.end_time)
                    self.remaining_seconds = max(0, int((end_dt - now).total_seconds()))
                    self.block_end_epoch_ms = int(end_dt.timestamp() * 1000)
                    self.mode = "BREAK"
                    self.sub_mode = slot.slot_type
                    self.active_block_index = 0
                    self.status_label = f"Gün {self.active_day_number}/{p.total_days} • {slot.label}"
                return

        # Gün Sonu Dinlenme & Zorunlu Uyku
        self.mode = "FREE"
        self.active_block_index = 0
        self.block_end_epoch_ms = 0

        if not flags.get("daily_report_shown"):
            self.db.set_daily_report_shown(today_str)
            self.pending_daily_summary = build_daily_summary(self.db, today_str)

        if not p.mandatory_sleep_enabled:
            self.sub_mode = "EVENING_REST"
            self.status_label = "Günlük Çalışma Tamamlandı — Serbest Akşam Dinlenmesi"
            self.sleep_warning_active = False
            self.mandatory_sleep_countdown = -1
            self.remaining_seconds = 0
            return

        warn_time = p.sleep_warning_time
        sleep_time = p.sleep_time

        if cur_time < warn_time:
            self.sub_mode = "EVENING_REST"
            self.status_label = f"Günlük Kamp Tamamlandı — Serbest Dinlenme ({warn_time.strftime('%H:%M')} Uyku Uyarısı)"
            self.sleep_warning_active = False
            self.mandatory_sleep_countdown = -1
            warn_dt = datetime.combine(today, warn_time)
            self.remaining_seconds = max(0, int((warn_dt - now).total_seconds()))
        elif warn_time <= cur_time < sleep_time:
            self.sub_mode = "SLEEP_WARNING_30M"
            self.status_label = f"Yarın {p.alarm_time.strftime('%H:%M')} için son 30 dakika!"
            self.sleep_warning_active = True
            self.mandatory_sleep_countdown = -1
            sleep_dt = datetime.combine(today, sleep_time)
            self.remaining_seconds = max(0, int((sleep_dt - now).total_seconds()))
        else:
            self.sub_mode = "MANDATORY_SLEEP_60S"
            self.sleep_warning_active = True
            if self._last_sleep_executed_date != today_str:
                if self._mandatory_sleep_started_epoch <= 0:
                    self._mandatory_sleep_started_epoch = now_ep
                    tomorrow = today + timedelta(days=1)
                    if p.morning_alarm_enabled and tomorrow <= p.end_date:
                        schedule_wake_task(datetime.combine(tomorrow, p.wake_time), p.end_date)
                elapsed = int(now_ep - self._mandatory_sleep_started_epoch)
                rem_grace = max(0, MANDATORY_SLEEP_GRACE_SEC - elapsed)
                self.mandatory_sleep_countdown = rem_grace
                self.remaining_seconds = rem_grace
                self.status_label = f"ZORUNLU UYKU: {rem_grace} sn içinde bilgisayar Uyku moduna geçiyor!"
                if rem_grace <= 0:
                    self._last_sleep_executed_date = today_str
                    self._mandatory_sleep_started_epoch = 0.0
                    self.mandatory_sleep_countdown = -1
                    enter_sleep_mode()
            else:
                self.status_label = "Zorunlu Uyku Saati"
                self.remaining_seconds = 0

    def _update_morning_routine_state(self, now: datetime, now_ep: float) -> None:
        if self._routine_started_epoch <= 0:
            self._routine_started_epoch = now_ep
            self._routine_step_index = 0
            self._routine_step_started_epoch = now_ep

        start_dt = datetime.combine(now.date(), self.profile.day_start_time)
        total_to_start = max(0, int((start_dt - now).total_seconds()))

        idx = min(self._routine_step_index, len(MORNING_ROUTINE_STEPS) - 1)
        step = MORNING_ROUTINE_STEPS[idx]

        if step["id"] == "buffer":
            step_rem = total_to_start
        else:
            elapsed = int(now_ep - self._routine_step_started_epoch)
            step_rem = min(total_to_start, max(0, step["duration_sec"] - elapsed))
            if step_rem <= 0 and idx < len(MORNING_ROUTINE_STEPS) - 1:
                self._routine_step_index += 1
                self._routine_step_started_epoch = now_ep
                idx = self._routine_step_index
                step = MORNING_ROUTINE_STEPS[idx]
                step_rem = (
                    total_to_start
                    if step["id"] == "buffer"
                    else min(total_to_start, step["duration_sec"])
                )

        self.active_slot_label = step["title"]
        self.status_label = f"Sabah Rutini ({idx + 1}/4): {step['title']}"
        self.remaining_seconds = step_rem

    def get_morning_routine_info(self) -> dict[str, Any]:
        with self._lock:
            idx = min(self._routine_step_index, len(MORNING_ROUTINE_STEPS) - 1)
            step = MORNING_ROUTINE_STEPS[idx]
            return {
                "active": self.sub_mode == "MORNING_ROUTINE",
                "step_index": idx,
                "total_steps": len(MORNING_ROUTINE_STEPS),
                "step_id": step["id"],
                "title": step["title"],
                "minimal_only": bool(step["minimal_only"]),
                "remaining_seconds": self.remaining_seconds,
                "day_start_str": self.profile.day_start_time.strftime("%H:%M"),
            }

    def _enforce_study_guards(self, now: datetime, now_ep: float) -> None:
        killed = enforce_process_blacklist()
        for item in killed:
            detail = f"{item['label']} ({item['exe']}) STUDY modunda açıldığı için kapatıldı."
            self.db.log_violation(
                source="PC_PROCESS",
                category="BLACKLIST_APP",
                detail=detail,
                camp_date=self.active_camp_date,
                block_index=self.active_block_index,
            )
            self.recent_killed_alert = detail
            self._recent_killed_alert_until = now_ep + 8.0
            self.audio.play_warning_beep()

        if now_ep > self._recent_killed_alert_until:
            self.recent_killed_alert = ""

        # 2) Çoklu Tarayıcı Eklenti Koruması (Chrome, Edge, Brave, Opera, Vivaldi, Firefox)
        # - Eklenti yüklü ve aktif heartbeat gönderen tarayıcılara izin verir.
        # - Eklentisiz açılan ikincil tarayıcıları kapatır ve ihlal yazar.
        # - Açık tarayıcıda eklenti devre dışı bırakılırsa 15 sn sonra kırmızı uyarı açar ve sayacı dondurur.
        running_browsers = get_running_supported_browsers()
        for dead_exe in list(self._browser_seen_running_since.keys()):
            if dead_exe not in running_browsers:
                self._browser_seen_running_since.pop(dead_exe, None)

        if running_browsers:
            protected_exes: set[str] = set()
            unprotected_overdue_exes: list[str] = []

            for exe in running_browsers:
                if exe not in self._browser_seen_running_since:
                    self._browser_seen_running_since[exe] = now_ep
                slug, _label = SUPPORTED_EXTENSION_BROWSERS[exe]
                hb_exe = self._browser_hb_by_exe.get(exe, 0.0)
                hb_slug = self._browser_hb_by_slug.get(slug, 0.0)
                # Tek bir Chromium tarayıcı açıksa ve genel "chrome" slug'ı heartbeat yolluyorsa eşleştir
                if hb_exe <= 0 and hb_slug <= 0 and slug != "firefox" and len(running_browsers) == 1:
                    hb_slug = self._browser_hb_by_slug.get("chrome", 0.0)
                last_hb = max(hb_exe, hb_slug)

                if (now_ep - last_hb) <= FIREFOX_HEARTBEAT_TIMEOUT_SEC:
                    protected_exes.add(exe)
                else:
                    ref_time = max(self._browser_seen_running_since[exe], last_hb)
                    if (now_ep - ref_time) > FIREFOX_HEARTBEAT_TIMEOUT_SEC:
                        unprotected_overdue_exes.append(exe)

            if unprotected_overdue_exes:
                if protected_exes:
                    # Bir tarayıcıda eklenti aktifken başka bir eklentisiz tarayıcı açılmış -> eklentisiz olanı kapat!
                    for bad_exe in unprotected_overdue_exes:
                        _slug, b_label = SUPPORTED_EXTENSION_BROWSERS[bad_exe]
                        terminate_browser_process(bad_exe)
                        self._browser_seen_running_since.pop(bad_exe, None)
                        detail = f"Eklentisiz tarayıcı ({b_label} - {bad_exe}) STUDY modunda açıldığı için kapatıldı."
                        self.db.log_violation(
                            source="PC_PROCESS",
                            category="UNPROTECTED_BROWSER",
                            detail=detail,
                            camp_date=self.active_camp_date,
                            block_index=self.active_block_index,
                        )
                        self.recent_killed_alert = detail
                        self._recent_killed_alert_until = now_ep + 8.0
                        self.audio.play_warning_beep()
                    self.firefox_heartbeat_missing = False
                else:
                    # Açık tarayıcıların hiçbirinden 15 sn boyunca eklenti sinyali gelmiyor -> Kırmızı Uyarı + Sayaç Dondur!
                    self.firefox_heartbeat_missing = True
                    if not self._firefox_violation_logged_for_outage:
                        self._firefox_violation_logged_for_outage = True
                        names = ", ".join(SUPPORTED_EXTENSION_BROWSERS[e][1] for e in unprotected_overdue_exes)
                        self.db.log_violation(
                            source="BROWSER_EXT",
                            category="HEARTBEAT_LOST",
                            detail=f"STUDY modunda tarayıcı ({names}) çalışırken 15 sn boyunca Kamp Web Eklentisi sinyali alınamadı.",
                            camp_date=self.active_camp_date,
                            block_index=self.active_block_index,
                        )
                        self.audio.play_warning_beep()
            else:
                self.firefox_heartbeat_missing = False
                self._firefox_violation_logged_for_outage = False
        else:
            self._browser_seen_running_since.clear()
            self.firefox_heartbeat_missing = False
            self._firefox_violation_logged_for_outage = False

        idle_sec = get_idle_seconds()
        if not self.checkin_pending and not self.checkin_paused:
            random_due = self._next_checkin_epoch > 0 and now_ep >= self._next_checkin_epoch
            idle_due = (
                idle_sec >= IDLE_TRIGGER_SEC
                and (now_ep - self._last_idle_triggered_epoch) > IDLE_TRIGGER_SEC
            )
            if random_due or idle_due:
                if idle_due:
                    self._last_idle_triggered_epoch = now_ep
                self.checkin_pending = True
                self.checkin_deadline_epoch = now_ep + CHECKIN_RESPONSE_TIMEOUT_SEC
                self.audio.play_checkin_chime()
        elif self.checkin_pending:
            if now_ep >= self.checkin_deadline_epoch:
                self._trigger_checkin_timeout_pause(now_ep)

        if self.checkin_paused and (now_ep - self._last_warning_beep_epoch) >= 3.5:
            self._last_warning_beep_epoch = now_ep
            self.audio.play_warning_beep()

        is_paused = self.checkin_paused or self.firefox_heartbeat_missing
        if not is_paused and not self.is_test_simulation:
            subj = self.db.get_selected_subject()
            self.db.record_focus_tick(
                camp_date=self.active_camp_date,
                block_index=self.active_block_index,
                subject_name=subj,
                seconds=1,
            )

    def _trigger_checkin_timeout_pause(self, now_ep: float) -> None:
        if not self.checkin_pending:
            return
        self.checkin_pending = False
        self.checkin_paused = True
        self.db.log_violation(
            source="CHECKIN_TIMEOUT",
            category="UNATTENDED_STUDY",
            detail="'Hâlâ çalışıyor musun?' kontrolüne 45 saniye içinde yanıt verilmedi; blok sayacı durduruldu.",
            camp_date=self.active_camp_date,
            block_index=self.active_block_index,
        )
        self.audio.play_warning_beep()
        self._last_warning_beep_epoch = now_ep

    def _tick_post_camp(self, now: datetime) -> None:
        self.mode = "CAMP_FINISHED"
        self.sub_mode = "POST_CAMP"
        self.status_label = f"{self.profile.camp_name} Başarıyla Tamamlandı!"
        self.remaining_seconds = 0
        self.block_end_epoch_ms = 0
        self.active_block_index = 0
        self.sleep_warning_active = False
        self.mandatory_sleep_countdown = -1
        self.audio.stop_alarm()

        if self.db.get_setting("camp_finished_processed", "0") != "1":
            self.db.finalize_past_blocks(now, self.profile.camp_start_dt)
            self.db.set_setting("graceful_exit_until_epoch", "4102444800")
            report = generate_final_camp_reports(self.db)
            cleanup_info = remove_all_camp_persistence()
            report["persistence_cleanup"] = cleanup_info
            self.db.set_setting("camp_finished_processed", "1")
            self.pending_final_report = report
            logger.info("POST-CAMP tamamlandı: %s", cleanup_info)

    def _resolve_active_camp_slot(self, today, now: datetime, cur_time: dtime):
        day_end = self.profile.day_end_time
        for idx, slot in enumerate(self.daily_schedule):
            hard_cap_time = day_end
            for nxt in self.daily_schedule[idx + 1 :]:
                if nxt.slot_type in ("STUDY", "LUNCH_BREAK"):
                    hard_cap_time = nxt.start_time
                    break
            hard_cap_dt = datetime.combine(today, hard_cap_time)

            if slot.start_time <= cur_time < slot.end_time:
                return slot, hard_cap_dt

            if (
                slot.slot_type == "STUDY"
                and self._active_study_slot_key == (today.isoformat(), slot.block_index)
                and self._slot_paused_accum_sec > 0
            ):
                base_end_dt = datetime.combine(today, slot.end_time)
                ext_end_dt = min(hard_cap_dt, base_end_dt + timedelta(seconds=self._slot_paused_accum_sec))
                if base_end_dt <= now < ext_end_dt:
                    return slot, hard_cap_dt

        return None, datetime.combine(today, day_end)

    def get_status_payload(self) -> dict[str, Any]:
        with self._lock:
            now_ep = time.time()
            p = self.profile
            progress = self.db.get_camp_progress_summary()
            viol_counts = self.db.get_violation_counts()
            ff_connected = (now_ep - self.last_firefox_heartbeat_epoch) <= FIREFOX_HEARTBEAT_TIMEOUT_SEC
            active_browsers = [
                slug.capitalize()
                for slug, ts in self._browser_hb_by_slug.items()
                if (now_ep - ts) <= FIREFOX_HEARTBEAT_TIMEOUT_SEC
            ]
            phone_connected = (now_ep - self.last_phone_poll_epoch) <= 12.0
            checkin_rem = (
                max(0, int(round(self.checkin_deadline_epoch - now_ep)))
                if self.checkin_pending
                else 0
            )
            blocks_per_day = sum(1 for s in self.daily_schedule if s.slot_type == "STUDY")
            style_label = STUDY_STYLE_PRESETS.get(p.style_key, {}).get(
                "label", f"{p.focus_minutes} dk Odak / {p.break_minutes} dk Mola"
            )
            return {
                "mode": self.mode,
                "lifecycle_phase": self.lifecycle_phase,
                "sub_mode": self.sub_mode,
                "camp_name": p.camp_name,
                "camp_configured": p.configured,
                "can_edit_profile": self.can_edit_camp_profile(),
                "start_date": p.start_date.isoformat(),
                "end_date": p.end_date.isoformat(),
                "camp_end_epoch_ms": int(p.camp_end_dt.timestamp() * 1000),
                "total_days": p.total_days,
                "blocks_per_day": blocks_per_day,
                "style_label": style_label,
                "focus_minutes": p.focus_minutes,
                "break_minutes": p.break_minutes,
                "status_label": self.status_label,
                "slot_label": self.active_slot_label,
                "selected_subject": self.db.get_selected_subject(),
                "remaining_seconds": self.remaining_seconds,
                "block_end_epoch_ms": self.block_end_epoch_ms,
                "camp_date": self.active_camp_date,
                "day_number": self.active_day_number,
                "block_index": self.active_block_index,
                "is_test_simulation": self.is_test_simulation,
                "precamp_testing_allowed": self.is_precamp_testing_allowed(),
                "alarm_active": False if self.safe_exit_releasing else self.alarm_active,
                "safe_exit_released": self.safe_exit_releasing,
                "alarm_mute_remaining_sec": self.audio.get_mute_remaining_seconds(),
                "workstation_locked": is_workstation_locked(),
                "block_paused": bool(self.checkin_paused or self.firefox_heartbeat_missing),
                "checkin_pending": self.checkin_pending,
                "checkin_remaining_sec": checkin_rem,
                "checkin_paused": self.checkin_paused,
                "firefox_connected": ff_connected,
                "extension_connected": ff_connected,
                "connected_browsers": active_browsers,
                "firefox_incognito_allowed": self.firefox_incognito_allowed,
                "firefox_heartbeat_missing": self.firefox_heartbeat_missing,
                "phone_connected": phone_connected,
                "phone_ip": self.last_phone_ip,
                "phone_model": self.last_phone_model or "Android Cihaz",
                "remaining_jokers": self.db.get_remaining_jokers(),
                "total_jokers": p.total_jokers,
                "sleep_warning_active": self.sleep_warning_active,
                "mandatory_sleep_countdown": self.mandatory_sleep_countdown,
                "recent_killed_alert": self.recent_killed_alert,
                "progress": progress,
                "violations": viol_counts,
                "lan_ips": get_local_lan_ips(),
                "server_time": datetime.now().isoformat(timespec="seconds"),
            }

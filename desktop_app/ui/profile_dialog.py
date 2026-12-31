"""
Sınav Haftası — Kamp Tarih Aralığı & Çalışma Stili Kurulum Sihirbazı (CampProfileDialog)
İhtiyacı olan herkesin kendi sınav tarihine, çalışma/mola döngüsüne, uyku saatine ve derslerine
göre kampını özelleştirmesini sağlar.
"""
from __future__ import annotations

from datetime import date, time as dtime, timedelta

from PySide6.QtCore import QDate, QTime, Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTimeEdit,
    QVBoxLayout,
    QWidget,
)

from camp_engine import CampEngine
from config import (
    CampProfile,
    STUDY_STYLE_PRESETS,
    THEME_COLORS,
    build_daily_schedule,
)


def _to_qdate(d: date) -> QDate:
    return QDate(d.year, d.month, d.day)


def _from_qdate(qd: QDate) -> date:
    return date(qd.year(), qd.month(), qd.day())


def _to_qtime(t: dtime) -> QTime:
    return QTime(t.hour, t.minute)


def _from_qtime(qt: QTime) -> dtime:
    return dtime(qt.hour(), qt.minute(), 0)


class CampProfileDialog(QDialog):
    def __init__(self, engine: CampEngine, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.engine = engine
        self.setWindowTitle("Sınav Haftası — Kamp Tarih Aralığı & Çalışma Stili Kurulumu")
        self.setMinimumWidth(680)

        self._updating_preset = False
        self._build_ui()
        self._load_from_profile(engine.profile, engine.db.list_subjects())
        self._update_preview()

    def _build_ui(self) -> None:
        c = THEME_COLORS
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(12)

        title = QLabel("Kendi Sınav / Odak Kampını Yapılandır")
        title.setStyleSheet("font-size: 20px; font-weight: 800;")
        root.addWidget(title)

        sub = QLabel(
            "Tarih aralığını, çalışma stilini (Pomodoro / Akademik / Hardcore 90 dk), uyku disiplinini ve derslerini seç. "
            "Kamp başladığında kurallar kilitlenir ve masaüstü, Firefox ve Android telefonun tek merkezden senkron çalışır."
        )
        sub.setWordWrap(True)
        sub.setObjectName("MutedLabel")
        root.addWidget(sub)

        # 1. Bölüm: Kamp Adı ve Tarih Aralığı
        sec1 = QFrame()
        sec1.setObjectName("CardPanel")
        g1 = QGridLayout(sec1)
        g1.setContentsMargins(16, 14, 16, 14)
        g1.setHorizontalSpacing(14)
        g1.setVerticalSpacing(10)

        g1.addWidget(QLabel("Kamp Adı:"), 0, 0)
        self.name_inp = QLineEdit()
        self.name_inp.setPlaceholderText("Örn: Vize Haftası, Final Kampı, Büt Kampı, YKS Maratonu...")
        g1.addWidget(self.name_inp, 0, 1, 1, 3)

        g1.addWidget(QLabel("Başlangıç Tarihi:"), 1, 0)
        self.start_date_edit = QDateEdit()
        self.start_date_edit.setCalendarPopup(True)
        self.start_date_edit.setDisplayFormat("dd.MM.yyyy")
        self.start_date_edit.dateChanged.connect(self._update_preview)
        g1.addWidget(self.start_date_edit, 1, 1)

        g1.addWidget(QLabel("Bitiş Tarihi:"), 1, 2)
        self.end_date_edit = QDateEdit()
        self.end_date_edit.setCalendarPopup(True)
        self.end_date_edit.setDisplayFormat("dd.MM.yyyy")
        self.end_date_edit.dateChanged.connect(self._update_preview)
        g1.addWidget(self.end_date_edit, 1, 3)

        quick_row = QHBoxLayout()
        q_lbl = QLabel("Hızlı Tarih:")
        q_lbl.setObjectName("MutedLabel")
        quick_row.addWidget(q_lbl)
        for label, offset_start, days_len in [
            ("Hemen Bugün Başlat (7 Gün)", 0, 7),
            ("Yarın Başlat (7 Gün)", 1, 7),
            ("Yarın Başlat (10 Gün)", 1, 10),
            ("14 Günlük Final Kampı", 1, 14),
        ]:
            b = QPushButton(label)
            b.setStyleSheet("padding: 5px 10px; font-size: 11px;")
            b.clicked.connect(
                lambda _c=False, os_d=offset_start, dl=days_len: self._apply_quick_dates(os_d, dl)
            )
            quick_row.addWidget(b)
        quick_row.addStretch()
        g1.addLayout(quick_row, 2, 0, 1, 4)
        root.addWidget(sec1)

        # 2. Bölüm: Çalışma Stili & Günlük Saatler
        sec2 = QFrame()
        sec2.setObjectName("CardPanel")
        g2 = QGridLayout(sec2)
        g2.setContentsMargins(16, 14, 16, 14)
        g2.setHorizontalSpacing(14)
        g2.setVerticalSpacing(10)

        g2.addWidget(QLabel("Çalışma Stili:"), 0, 0)
        self.style_combo = QComboBox()
        for key, info in STUDY_STYLE_PRESETS.items():
            self.style_combo.addItem(info["label"], key)
        self.style_combo.currentIndexChanged.connect(self._on_style_changed)
        g2.addWidget(self.style_combo, 0, 1, 1, 3)

        g2.addWidget(QLabel("Odak Bloğu (dk):"), 1, 0)
        self.focus_spin = QSpinBox()
        self.focus_spin.setRange(15, 180)
        self.focus_spin.setSingleStep(5)
        self.focus_spin.valueChanged.connect(self._on_manual_duration_changed)
        g2.addWidget(self.focus_spin, 1, 1)

        g2.addWidget(QLabel("Kısa Mola (dk):"), 1, 2)
        self.break_spin = QSpinBox()
        self.break_spin.setRange(5, 45)
        self.break_spin.setSingleStep(5)
        self.break_spin.valueChanged.connect(self._on_manual_duration_changed)
        g2.addWidget(self.break_spin, 1, 3)

        g2.addWidget(QLabel("Ders Başlangıç Saati:"), 2, 0)
        self.day_start_edit = QTimeEdit()
        self.day_start_edit.setDisplayFormat("HH:mm")
        self.day_start_edit.timeChanged.connect(self._update_preview)
        g2.addWidget(self.day_start_edit, 2, 1)

        g2.addWidget(QLabel("Ders Bitiş Saati:"), 2, 2)
        self.day_end_edit = QTimeEdit()
        self.day_end_edit.setDisplayFormat("HH:mm")
        self.day_end_edit.timeChanged.connect(self._update_preview)
        g2.addWidget(self.day_end_edit, 2, 3)

        self.lunch_chk = QCheckBox("Öğle / Yemek Molası Ekle")
        self.lunch_chk.toggled.connect(self._update_preview)
        g2.addWidget(self.lunch_chk, 3, 0, 1, 2)

        lunch_box = QHBoxLayout()
        self.lunch_time_edit = QTimeEdit()
        self.lunch_time_edit.setDisplayFormat("HH:mm")
        self.lunch_time_edit.timeChanged.connect(self._update_preview)
        self.lunch_dur_spin = QSpinBox()
        self.lunch_dur_spin.setRange(20, 120)
        self.lunch_dur_spin.setSuffix(" dk")
        self.lunch_dur_spin.valueChanged.connect(self._update_preview)
        lunch_box.addWidget(QLabel("Saat:"))
        lunch_box.addWidget(self.lunch_time_edit)
        lunch_box.addWidget(QLabel("Süre:"))
        lunch_box.addWidget(self.lunch_dur_spin)
        g2.addLayout(lunch_box, 3, 2, 1, 2)

        root.addWidget(sec2)

        # 3. Bölüm: Uyku Disiplini, Alarm, Joker & Dersler
        sec3 = QFrame()
        sec3.setObjectName("CardPanel")
        g3 = QGridLayout(sec3)
        g3.setContentsMargins(16, 14, 16, 14)
        g3.setHorizontalSpacing(14)
        g3.setVerticalSpacing(10)

        self.alarm_chk = QCheckBox("Sabah %100 Hoparlör Alarmı + WakeToRun PC Uyandırma")
        g3.addWidget(self.alarm_chk, 0, 0, 1, 2)
        g3.addWidget(QLabel("Alarm Saati:"), 0, 2)
        self.alarm_time_edit = QTimeEdit()
        self.alarm_time_edit.setDisplayFormat("HH:mm")
        g3.addWidget(self.alarm_time_edit, 0, 3)

        self.routine_chk = QCheckBox("Alarm Sonrası Kilitli Sabah Rutini (Su/Yüz, Kısa Spor, Masa Hazırlığı)")
        g3.addWidget(self.routine_chk, 1, 0, 1, 4)

        self.sleep_chk = QCheckBox("Zorunlu Gece Uykusu (30 dk önce uyarı + otomatik Uyku modu)")
        g3.addWidget(self.sleep_chk, 2, 0, 1, 2)
        g3.addWidget(QLabel("Uyku Saati:"), 2, 2)
        self.sleep_time_edit = QTimeEdit()
        self.sleep_time_edit.setDisplayFormat("HH:mm")
        g3.addWidget(self.sleep_time_edit, 2, 3)

        g3.addWidget(QLabel("Acil Joker Hakkı (15 dk):"), 3, 0)
        self.joker_spin = QSpinBox()
        self.joker_spin.setRange(0, 10)
        self.joker_spin.setSuffix(" adet")
        g3.addWidget(self.joker_spin, 3, 1)

        g3.addWidget(QLabel("Ders Listesi (virgülle):"), 4, 0)
        self.subjects_inp = QLineEdit()
        self.subjects_inp.setPlaceholderText("Örn: Analiz, Lineer Cebir, Fizik, Veri Yapıları...")
        g3.addWidget(self.subjects_inp, 4, 1, 1, 3)

        root.addWidget(sec3)

        # Canlı Önizleme Çubuğu
        self.preview_lbl = QLabel("")
        self.preview_lbl.setAlignment(Qt.AlignCenter)
        self.preview_lbl.setStyleSheet(
            f"background-color: #14281E; color: #FFFFFF; border: 1px solid {c['emerald']}; "
            f"border-radius: 8px; padding: 10px; font-weight: 700;"
        )
        root.addWidget(self.preview_lbl)

        # Alt Butonlar
        btn_row = QHBoxLayout()
        cancel_btn = QPushButton("İptal")
        cancel_btn.clicked.connect(self.reject)
        self.save_btn = QPushButton("Kamp Planını Kaydet ve Etkinleştir")
        self.save_btn.setObjectName("EmeraldBtn")
        self.save_btn.setMinimumHeight(42)
        self.save_btn.clicked.connect(self._on_save)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(self.save_btn, 1)
        root.addLayout(btn_row)

    def _load_from_profile(self, p: CampProfile, subjects: list[str]) -> None:
        self._updating_preset = True
        self.name_inp.setText(p.camp_name)
        self.start_date_edit.setDate(_to_qdate(p.start_date))
        self.end_date_edit.setDate(_to_qdate(p.end_date))

        idx = self.style_combo.findData(p.style_key)
        self.style_combo.setCurrentIndex(max(0, idx))

        self.focus_spin.setValue(p.focus_minutes)
        self.break_spin.setValue(p.break_minutes)
        self.day_start_edit.setTime(_to_qtime(p.day_start_time))
        self.day_end_edit.setTime(_to_qtime(p.day_end_time))
        self.lunch_chk.setChecked(p.lunch_enabled)
        self.lunch_time_edit.setTime(_to_qtime(p.lunch_start_time))
        self.lunch_dur_spin.setValue(p.lunch_minutes)
        self.alarm_chk.setChecked(p.morning_alarm_enabled)
        self.alarm_time_edit.setTime(_to_qtime(p.alarm_time))
        self.routine_chk.setChecked(p.morning_routine_enabled)
        self.sleep_chk.setChecked(p.mandatory_sleep_enabled)
        self.sleep_time_edit.setTime(_to_qtime(p.sleep_time))
        self.joker_spin.setValue(p.total_jokers)
        self.subjects_inp.setText(", ".join(subjects))
        self._updating_preset = False

    def _apply_quick_dates(self, start_offset_days: int, duration_days: int) -> None:
        s = date.today() + timedelta(days=start_offset_days)
        e = s + timedelta(days=max(0, duration_days - 1))
        self.start_date_edit.setDate(_to_qdate(s))
        self.end_date_edit.setDate(_to_qdate(e))
        self._update_preview()

    def _on_style_changed(self, idx: int) -> None:
        if self._updating_preset:
            return
        key = str(self.style_combo.itemData(idx) or "custom")
        preset = STUDY_STYLE_PRESETS.get(key)
        if not preset or key == "custom":
            self._update_preview()
            return
        self._updating_preset = True
        self.focus_spin.setValue(int(preset["focus_min"]))
        self.break_spin.setValue(int(preset["break_min"]))
        self.lunch_chk.setChecked(bool(preset["lunch_enabled"]))
        hh, mm = map(int, str(preset["lunch_start"]).split(":"))
        self.lunch_time_edit.setTime(QTime(hh, mm))
        self.lunch_dur_spin.setValue(int(preset["lunch_min"]))
        self._updating_preset = False
        self._update_preview()

    def _on_manual_duration_changed(self) -> None:
        if self._updating_preset:
            return
        custom_idx = self.style_combo.findData("custom")
        if custom_idx >= 0 and self.style_combo.currentIndex() != custom_idx:
            self._updating_preset = True
            self.style_combo.setCurrentIndex(custom_idx)
            self._updating_preset = False
        self._update_preview()

    def _collect_draft_profile(self) -> CampProfile:
        s_date = _from_qdate(self.start_date_edit.date())
        e_date = _from_qdate(self.end_date_edit.date())
        if e_date < s_date:
            e_date = s_date
        return CampProfile(
            camp_name=self.name_inp.text().strip() or "Sınav Haftası Odak Kampı",
            start_date=s_date,
            end_date=e_date,
            style_key=str(self.style_combo.currentData() or "custom"),
            focus_minutes=int(self.focus_spin.value()),
            break_minutes=int(self.break_spin.value()),
            day_start_time=_from_qtime(self.day_start_edit.time()),
            day_end_time=_from_qtime(self.day_end_edit.time()),
            lunch_enabled=self.lunch_chk.isChecked(),
            lunch_start_time=_from_qtime(self.lunch_time_edit.time()),
            lunch_minutes=int(self.lunch_dur_spin.value()),
            morning_alarm_enabled=self.alarm_chk.isChecked(),
            alarm_time=_from_qtime(self.alarm_time_edit.time()),
            morning_routine_enabled=self.routine_chk.isChecked(),
            mandatory_sleep_enabled=self.sleep_chk.isChecked(),
            sleep_time=_from_qtime(self.sleep_time_edit.time()),
            total_jokers=int(self.joker_spin.value()),
            configured=True,
        )

    def _update_preview(self) -> None:
        draft = self._collect_draft_profile()
        sched = build_daily_schedule(draft)
        study_slots = [s for s in sched if s.slot_type == "STUDY"]
        daily_min = sum(s.duration_min for s in study_slots)
        daily_hrs = round(daily_min / 60.0, 1)
        total_hrs = round((daily_min * draft.total_days) / 60.0, 1)
        self.preview_lbl.setText(
            f"Plan Özeti: {draft.total_days} Gün  •  Günde {len(study_slots)} Odak Bloğu ({daily_hrs} Saat/Gün)  •  "
            f"Toplam Hedef: {len(study_slots) * draft.total_days} Blok / {total_hrs} Saat Derin Odak"
        )

    def _on_save(self) -> None:
        s_date = _from_qdate(self.start_date_edit.date())
        e_date = _from_qdate(self.end_date_edit.date())
        if e_date < s_date:
            QMessageBox.warning(self, "Geçersiz Tarih", "Bitiş tarihi başlangıç tarihinden önce olamaz.")
            return
        if (e_date - s_date).days > 90:
            QMessageBox.warning(self, "Çok Uzun Aralık", "Tek seferde en fazla 90 günlük bir kamp planlayabilirsiniz.")
            return

        d_start = _from_qtime(self.day_start_edit.time())
        d_end = _from_qtime(self.day_end_edit.time())
        if d_end <= d_start:
            QMessageBox.warning(self, "Geçersiz Saat", "Günlük ders bitiş saati başlangıç saatinden sonra olmalıdır.")
            return

        profile = self._collect_draft_profile()
        sched = build_daily_schedule(profile)
        if not any(s.slot_type == "STUDY" for s in sched):
            QMessageBox.warning(self, "Blok Oluşturulamadı", "Seçilen saat aralığına en az 1 ders bloğu sığmalıdır.")
            return

        subjects = [x.strip() for x in self.subjects_inp.text().split(",") if x.strip()]
        ok, msg = self.engine.apply_new_profile(profile, custom_subjects=subjects)
        if ok:
            self.accept()
        else:
            QMessageBox.warning(self, "Profil Güncellenemedi", msg)

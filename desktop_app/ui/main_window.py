"""
Sınav Haftası — Ana Kamp Panosu (MainWindow)
- İstediğin tarih aralığı ve çalışma stilini seçebilme (CampProfileDialog)
- Tüm Android markalarıyla (Samsung, Xiaomi, Pixel, Oppo, Vivo, Huawei...) QR ve UDP eşleşme
- Dinamik N Gün x M Blok GitHub tarzı matris
"""
from __future__ import annotations

import io
from typing import Callable

import qrcode
from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QCloseEvent, QImage, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from camp_engine import CampEngine
from config import API_PORT, SPOTIFY_FOCUS_PRESETS, THEME_COLORS
from report_generator import build_daily_summary, generate_final_camp_reports
from ui.alarm_window import FullScreenAlarmWindow
from ui.block_matrix import BlockMatrixWidget, SubjectDistributionWidget
from ui.check_dialog import PeriodicCheckDialog
from ui.emergency_dialogs import (
    EmergencyJokerDialog,
    FirefoxHeartbeatAlertOverlay,
    HighFrictionSafeExitDialog,
    MandatorySleepOverlay,
    SummaryReportDialog,
)
from ui.mini_bar import AlwaysOnTopMiniBar
from ui.morning_routine_widget import MorningRoutineWidget
from ui.profile_dialog import CampProfileDialog
from ui.theme import format_countdown_days, format_seconds


def _generate_qr_pixmap(url: str, box_size: int = 3) -> QPixmap:
    qr = qrcode.QRCode(version=1, box_size=box_size, border=2)
    qr.add_data(url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#E4E6EB", back_color="#16181E")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return QPixmap.fromImage(QImage.fromData(buf.getvalue(), "PNG"))


class MainWindow(QMainWindow):
    def __init__(
        self,
        engine: CampEngine,
        on_clean_quit: Callable[[], None],
        auto_prompt_wizard: bool = True,
    ) -> None:
        super().__init__()
        self.engine = engine
        self._on_clean_quit = on_clean_quit
        self._allow_direct_close = False
        self._subject_buttons: dict[str, QPushButton] = {}
        self._last_qr_url = ""

        self.setWindowTitle("Sınav Haftası — Odak, Uyku Disiplini & Çoklu Cihaz Kilit Sistemi")
        self.resize(1240, 840)
        self.setMinimumSize(1020, 700)

        self.alarm_window = FullScreenAlarmWindow(engine, self)
        self.check_dialog = PeriodicCheckDialog(engine, self)
        self.ff_alert_overlay = FirefoxHeartbeatAlertOverlay(self)
        self.sleep_overlay = MandatorySleepOverlay(self)
        self.mini_bar = AlwaysOnTopMiniBar(
            on_spotify_toggle=self._on_spotify_toggle,
            on_focus_main=self._bring_to_front,
        )

        self._build_ui()
        self._refresh_subject_pills()

        self._ui_timer = QTimer(self)
        self._ui_timer.setInterval(500)
        self._ui_timer.timeout.connect(self._refresh_ui)
        self._ui_timer.start()
        self._refresh_ui()

        # İlk kurulumda kullanıcıya kendi tarih aralığını ve çalışma stilini seçmesi için sihirbazı aç
        if auto_prompt_wizard and not self.engine.profile.configured:
            QTimer.singleShot(250, self._open_profile_wizard)

    def _build_ui(self) -> None:
        c = THEME_COLORS
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self.setCentralWidget(scroll)

        container = QWidget()
        scroll.setWidget(container)
        root = QVBoxLayout(container)
        root.setContentsMargins(22, 18, 22, 22)
        root.setSpacing(14)

        # 1) ÜST BAR: Dinamik Kamp Başlığı, Kamp Ayarları Butonu, Mod Rozeti ve Toplam İlerleme
        top_card = QFrame()
        top_card.setObjectName("CardPanel")
        top_layout = QVBoxLayout(top_card)
        top_layout.setContentsMargins(20, 16, 20, 16)
        top_layout.setSpacing(10)

        header_row = QHBoxLayout()
        title_box = QVBoxLayout()
        self.app_title_lbl = QLabel("SINAV HAFTASI ODAK KAMPI")
        self.app_title_lbl.setStyleSheet("font-size: 20px; font-weight: 800; letter-spacing: 0.6px;")
        self.subtitle_lbl = QLabel("Esnek Tarih & Stil Destekli Çoklu Cihaz Disiplin Sistemi")
        self.subtitle_lbl.setObjectName("MutedLabel")
        title_box.addWidget(self.app_title_lbl)
        title_box.addWidget(self.subtitle_lbl)
        header_row.addLayout(title_box)
        header_row.addStretch()

        self.config_camp_btn = QPushButton("⚙ Kamp Tarih & Stil Ayarları")
        self.config_camp_btn.setObjectName("EmeraldBtn")
        self.config_camp_btn.clicked.connect(self._open_profile_wizard)
        header_row.addWidget(self.config_camp_btn)

        self.mode_badge = QLabel("PRE_CAMP")
        self.mode_badge.setAlignment(Qt.AlignCenter)
        self.mode_badge.setMinimumWidth(155)
        header_row.addWidget(self.mode_badge)
        top_layout.addLayout(header_row)

        prog_row = QHBoxLayout()
        self.progress_text_lbl = QLabel("Kamp İlerlemesi: %0.0")
        self.progress_text_lbl.setStyleSheet("font-weight: 700; font-size: 13px;")
        self.violation_summary_lbl = QLabel("Bugün İhlal: 0 • Toplam İhlal: 0")
        self.violation_summary_lbl.setObjectName("MutedLabel")
        prog_row.addWidget(self.progress_text_lbl)
        prog_row.addStretch()
        prog_row.addWidget(self.violation_summary_lbl)
        top_layout.addLayout(prog_row)

        self.camp_progress_bar = QProgressBar()
        self.camp_progress_bar.setRange(0, 1000)
        self.camp_progress_bar.setValue(0)
        self.camp_progress_bar.setTextVisible(False)
        self.camp_progress_bar.setFixedHeight(12)
        top_layout.addWidget(self.camp_progress_bar)
        root.addWidget(top_card)

        # Kara liste kapatma anlık uyarı şeridi
        self.killed_banner = QFrame()
        self.killed_banner.setObjectName("AlertBannerCrimson")
        kb_layout = QHBoxLayout(self.killed_banner)
        kb_layout.setContentsMargins(16, 10, 16, 10)
        self.killed_banner_lbl = QLabel("")
        self.killed_banner_lbl.setStyleSheet("font-weight: 700; color: #FFD7D4;")
        kb_layout.addWidget(self.killed_banner_lbl)
        self.killed_banner.setVisible(False)
        root.addWidget(self.killed_banner)

        # 2) PRE-CAMP KARTI (Kamp başlangıç saati geldiğinde otomatik gizlenir!)
        self.precamp_card = QFrame()
        self.precamp_card.setObjectName("PreCampCard")
        pc_layout = QVBoxLayout(self.precamp_card)
        pc_layout.setContentsMargins(20, 16, 20, 16)
        pc_layout.setSpacing(10)

        pc_top = QHBoxLayout()
        self.pc_title_lbl = QLabel("BEKLEME MODU (PRE-CAMP)")
        self.pc_title_lbl.setStyleSheet(f"color: {c['emerald']}; font-size: 15px; font-weight: 800;")
        self.precamp_countdown_lbl = QLabel("00 Gün : 00 Saat : 00 Dk : 00 Sn")
        self.precamp_countdown_lbl.setStyleSheet(
            "font-family: 'Consolas', monospace; font-size: 17px; font-weight: 800;"
        )
        pc_top.addWidget(self.pc_title_lbl)
        pc_top.addStretch()
        pc_top.addWidget(self.precamp_countdown_lbl)
        pc_layout.addLayout(pc_top)

        pc_desc = QLabel(
            "Kamp başlangıç anına kadar otomatik kilitler ve zorunlu uyku çalışmaz. "
            "İstediğiniz tarih aralığını ve çalışma stilini sağ üstteki 'Kamp Tarih & Stil Ayarları' butonundan değiştirebilir, "
            "aşağıdaki araçlarla PC + Firefox + Android telefon kilidini hemen test edebilirsiniz."
        )
        pc_desc.setWordWrap(True)
        pc_desc.setObjectName("MutedLabel")
        pc_layout.addWidget(pc_desc)

        test_btns = QHBoxLayout()
        self.btn_test_alarm = QPushButton("Alarmı Şimdi Test Et")
        self.btn_test_alarm.setObjectName("CrimsonBtn")
        self.btn_test_alarm.clicked.connect(lambda: self._run_test("ALARM"))

        self.btn_test_study = QPushButton("Ders Modunu Test Et (PC + Telefon Kilidi)")
        self.btn_test_study.setObjectName("EmeraldBtn")
        self.btn_test_study.clicked.connect(lambda: self._run_test("STUDY"))

        self.btn_test_break = QPushButton("Mola Modunu Test Et")
        self.btn_test_break.setObjectName("AmberBtn")
        self.btn_test_break.clicked.connect(lambda: self._run_test("BREAK"))

        self.btn_test_checkin = QPushButton("'Çalışıyor musun?' Testi")
        self.btn_test_checkin.clicked.connect(self._on_test_checkin)

        self.btn_test_stop = QPushButton("Test Modunu Durdur")
        self.btn_test_stop.clicked.connect(self._on_stop_test)

        self.btn_test_reset = QPushButton("Test İhlallerini Sıfırla")
        self.btn_test_reset.clicked.connect(self._on_reset_test_records)

        for b in (
            self.btn_test_alarm,
            self.btn_test_study,
            self.btn_test_break,
            self.btn_test_checkin,
            self.btn_test_stop,
            self.btn_test_reset,
        ):
            test_btns.addWidget(b)
        pc_layout.addLayout(test_btns)
        root.addWidget(self.precamp_card)

        # 3) ANA İÇERİK STACK
        self.main_stack = QStackedWidget()
        self.routine_widget = MorningRoutineWidget()

        dashboard_page = QWidget()
        dash_layout = QVBoxLayout(dashboard_page)
        dash_layout.setContentsMargins(0, 0, 0, 0)
        dash_layout.setSpacing(14)

        upper_row = QHBoxLayout()
        upper_row.setSpacing(14)

        # SOL KART: Aktif Sayaç + Tek Tıkla Ders Seçimi
        focus_card = QFrame()
        focus_card.setObjectName("CardPanel")
        fc_layout = QVBoxLayout(focus_card)
        fc_layout.setContentsMargins(20, 18, 20, 18)
        fc_layout.setSpacing(12)

        self.slot_heading_lbl = QLabel("Kamp Durumu")
        self.slot_heading_lbl.setStyleSheet(f"color: {c['text_secondary']}; font-weight: 700;")
        fc_layout.addWidget(self.slot_heading_lbl)

        timer_row = QHBoxLayout()
        self.big_timer_lbl = QLabel("00:00")
        self.big_timer_lbl.setStyleSheet(
            "font-family: 'Consolas', monospace; font-size: 46px; font-weight: 800;"
        )
        timer_row.addWidget(self.big_timer_lbl)
        timer_row.addStretch()

        self.active_subject_badge = QLabel("Ders: —")
        self.active_subject_badge.setStyleSheet(
            f"background-color: #1A2F24; color: #FFFFFF; border: 1px solid {c['emerald']}; "
            f"border-radius: 8px; padding: 8px 14px; font-weight: 700; font-size: 14px;"
        )
        timer_row.addWidget(self.active_subject_badge)
        fc_layout.addLayout(timer_row)

        subj_title = QLabel("Tek Tıkla Ders Seçimi:")
        subj_title.setObjectName("MutedLabel")
        fc_layout.addWidget(subj_title)

        self.subject_pills_container = QWidget()
        self.subject_pills_layout = QHBoxLayout(self.subject_pills_container)
        self.subject_pills_layout.setContentsMargins(0, 0, 0, 0)
        self.subject_pills_layout.setSpacing(6)
        fc_layout.addWidget(self.subject_pills_container)

        add_subj_row = QHBoxLayout()
        self.new_subj_input = QLineEdit()
        self.new_subj_input.setPlaceholderText("Yeni ders adı yaz ve tek tıkla seç...")
        self.new_subj_input.returnPressed.connect(self._on_add_subject)
        add_subj_btn = QPushButton("Seç / Ekle")
        add_subj_btn.clicked.connect(self._on_add_subject)
        add_subj_row.addWidget(self.new_subj_input, 1)
        add_subj_row.addWidget(add_subj_btn)
        fc_layout.addLayout(add_subj_row)
        fc_layout.addStretch()

        emergency_row = QHBoxLayout()
        self.joker_btn = QPushButton("Acil Durum Molası (15 Dk)")
        self.joker_btn.setObjectName("AmberBtn")
        self.joker_btn.clicked.connect(self._open_joker_dialog)

        self.safe_recovery_btn = QPushButton("Güvenli Kurtarma (20 Sn Basılı Tut)")
        self.safe_recovery_btn.clicked.connect(self._open_safe_exit_dialog)

        self.daily_summary_btn = QPushButton("Günün / Kampın Raporu")
        self.daily_summary_btn.clicked.connect(self._show_on_demand_report)

        emergency_row.addWidget(self.joker_btn)
        emergency_row.addWidget(self.safe_recovery_btn)
        emergency_row.addWidget(self.daily_summary_btn)
        fc_layout.addLayout(emergency_row)
        upper_row.addWidget(focus_card, 3)

        # SAĞ KART: Firefox + Evrensel Android QR & Spotify
        side_card = QFrame()
        side_card.setObjectName("CardPanel")
        sc_layout = QVBoxLayout(side_card)
        sc_layout.setContentsMargins(18, 16, 18, 16)
        sc_layout.setSpacing(10)

        dev_title = QLabel("Çoklu Cihaz Senkronu (Tüm Tarayıcılar & Tüm Android Telefonlar)")
        dev_title.setStyleSheet("font-size: 14px; font-weight: 800;")
        sc_layout.addWidget(dev_title)

        self.ff_status_lbl = QLabel("Tarayıcı Eklentisi: Bekleniyor")
        self.ff_status_lbl.setWordWrap(True)
        sc_layout.addWidget(self.ff_status_lbl)

        self.phone_status_lbl = QLabel("Android Telefon: Otomatik keşif (UDP 8766) bekleniyor")
        self.phone_status_lbl.setWordWrap(True)
        sc_layout.addWidget(self.phone_status_lbl)

        qr_row = QHBoxLayout()
        self.qr_lbl = QLabel()
        self.qr_lbl.setFixedSize(116, 116)
        self.qr_lbl.setAlignment(Qt.AlignCenter)
        qr_info_box = QVBoxLayout()
        self.lan_ip_lbl = QLabel("PC Ağ Adresi: —")
        self.lan_ip_lbl.setStyleSheet(f"color: {c['emerald']}; font-weight: 700; font-size: 12px;")
        qr_help = QLabel(
            "Herhangi bir Android telefon (Samsung, Xiaomi, Pixel, Oppo, Vivo, Huawei vb.) ile "
            "QR kodu okutarak evrensel APK'yı doğrudan indirebilir ve eşleştirebilirsiniz."
        )
        qr_help.setWordWrap(True)
        qr_help.setObjectName("MutedLabel")
        qr_help.setStyleSheet("font-size: 11px;")
        qr_info_box.addWidget(self.lan_ip_lbl)
        qr_info_box.addWidget(qr_help)
        qr_row.addWidget(self.qr_lbl)
        qr_row.addLayout(qr_info_box, 1)
        sc_layout.addLayout(qr_row)

        sp_sep = QLabel("Spotify Odak Müziği")
        sp_sep.setStyleSheet("font-weight: 700; margin-top: 4px;")
        sc_layout.addWidget(sp_sep)

        sp_combo_row = QHBoxLayout()
        self.spotify_preset_combo = QComboBox()
        current_uri = self.engine.db.get_setting("spotify_uri", SPOTIFY_FOCUS_PRESETS[0][1])
        selected_idx = 0
        for idx, (label, uri) in enumerate(SPOTIFY_FOCUS_PRESETS):
            self.spotify_preset_combo.addItem(label, uri)
            if uri == current_uri:
                selected_idx = idx
        self.spotify_preset_combo.setCurrentIndex(selected_idx)
        self.spotify_preset_combo.currentIndexChanged.connect(self._on_spotify_preset_changed)

        sp_start_btn = QPushButton("Listeyi Aç")
        sp_start_btn.clicked.connect(self._on_spotify_start_list)
        sp_toggle_btn = QPushButton("▶ / ⏸")
        sp_toggle_btn.clicked.connect(self._on_spotify_toggle)
        sp_combo_row.addWidget(self.spotify_preset_combo, 1)
        sp_combo_row.addWidget(sp_start_btn)
        sp_combo_row.addWidget(sp_toggle_btn)
        sc_layout.addLayout(sp_combo_row)

        self.spotify_auto_chk = QCheckBox("STUDY bloğu başladığında odak müziğini otomatik başlat")
        self.spotify_auto_chk.setChecked(self.engine.db.get_setting("spotify_auto_play", "0") == "1")
        self.spotify_auto_chk.toggled.connect(
            lambda checked: self.engine.db.set_setting("spotify_auto_play", "1" if checked else "0")
        )
        sc_layout.addWidget(self.spotify_auto_chk)

        upper_row.addWidget(side_card, 2)
        dash_layout.addLayout(upper_row)

        # Alt İkili Satır: Dinamik Blok Matrisi & Ders Süresi Dağılımı
        lower_row = QHBoxLayout()
        lower_row.setSpacing(14)

        matrix_card = QFrame()
        matrix_card.setObjectName("CardPanel")
        mc_layout = QVBoxLayout(matrix_card)
        mc_layout.setContentsMargins(20, 16, 20, 16)
        mc_layout.setSpacing(10)
        self.mc_title_lbl = QLabel("Kamp Blok Matrisi")
        self.mc_title_lbl.setStyleSheet("font-size: 15px; font-weight: 800;")
        self.mc_sub_lbl = QLabel("")
        self.mc_sub_lbl.setObjectName("MutedLabel")
        mc_layout.addWidget(self.mc_title_lbl)
        mc_layout.addWidget(self.mc_sub_lbl)
        self.block_matrix = BlockMatrixWidget()
        mc_layout.addWidget(self.block_matrix)
        lower_row.addWidget(matrix_card, 3)

        dist_card = QFrame()
        dist_card.setObjectName("CardPanel")
        dc_layout = QVBoxLayout(dist_card)
        dc_layout.setContentsMargins(18, 16, 18, 16)
        dc_layout.setSpacing(10)
        dc_title = QLabel("Derslere Göre Çalışma Süresi Dağılımı")
        dc_title.setStyleSheet("font-size: 15px; font-weight: 800;")
        dc_layout.addWidget(dc_title)
        self.subject_dist = SubjectDistributionWidget()
        dc_layout.addWidget(self.subject_dist)
        dc_layout.addStretch()
        lower_row.addWidget(dist_card, 2)

        dash_layout.addLayout(lower_row)

        self.main_stack.addWidget(dashboard_page)
        self.main_stack.addWidget(self.routine_widget)
        root.addWidget(self.main_stack)

    def _open_profile_wizard(self) -> None:
        if not self.engine.can_edit_camp_profile():
            QMessageBox.information(
                self,
                "Kamp Aktif",
                "Aktif kamp süresi devam ederken disiplin kuralları ve tarih aralığı değiştirilemez.",
            )
            return
        dlg = CampProfileDialog(self.engine, self)
        if dlg.exec():
            self._refresh_subject_pills()
            self._refresh_ui()

    def _refresh_subject_pills(self) -> None:
        while self.subject_pills_layout.count():
            item = self.subject_pills_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self._subject_buttons.clear()

        selected = self.engine.db.get_selected_subject()
        subjects = self.engine.db.list_subjects()
        visible = subjects[:6]
        if selected not in visible:
            visible = [selected] + visible[:5]

        for subj in visible:
            btn = QPushButton(subj)
            btn.setObjectName("SubjectPill")
            btn.setProperty("selected", "true" if subj == selected else "false")
            btn.clicked.connect(lambda _c=False, s=subj: self._on_select_subject(s))
            self.subject_pills_layout.addWidget(btn)
            self._subject_buttons[subj] = btn
        self.subject_pills_layout.addStretch()

    def _on_select_subject(self, subject_name: str) -> None:
        self.engine.select_subject(subject_name)
        self._refresh_subject_pills()
        self._refresh_ui()

    def _on_add_subject(self) -> None:
        txt = self.new_subj_input.text().strip()
        if not txt:
            return
        self.engine.select_subject(txt)
        self.new_subj_input.clear()
        self._refresh_subject_pills()
        self._refresh_ui()

    def _run_test(self, mode_target: str) -> None:
        ok, msg = self.engine.trigger_test_mode(mode_target)
        if not ok:
            QMessageBox.warning(self, "Test Devre Dışı", msg)
        self._refresh_ui()

    def _on_stop_test(self) -> None:
        self.engine.stop_test_mode()
        self._refresh_ui()

    def _on_reset_test_records(self) -> None:
        ok, msg = self.engine.reset_precamp_test_records()
        if ok:
            QMessageBox.information(self, "Test Verileri Sıfırlandı", msg)
        else:
            QMessageBox.warning(self, "İşlem Reddedildi", msg)
        self._refresh_ui()

    def _on_test_checkin(self) -> None:
        if not self.engine.trigger_checkin_now_for_test():
            QMessageBox.information(
                self,
                "Bilgi",
                "Önce 'Ders Modunu Test Et' butonuyla STUDY modunu başlatın.",
            )

    def _on_spotify_preset_changed(self, idx: int) -> None:
        uri = self.spotify_preset_combo.itemData(idx)
        if uri:
            self.engine.db.set_setting("spotify_uri", str(uri))

    def _on_spotify_start_list(self) -> None:
        uri = self.spotify_preset_combo.currentData()
        self.engine.spotify.start_focus_playlist(str(uri) if uri else None)

    def _on_spotify_toggle(self) -> None:
        self.engine.spotify.toggle_play_pause()

    def _open_joker_dialog(self) -> None:
        EmergencyJokerDialog(self.engine, self).exec()
        self._refresh_ui()

    def _open_safe_exit_dialog(self) -> None:
        HighFrictionSafeExitDialog(self.engine, self._execute_authorized_quit, self).exec()

    def _execute_authorized_quit(self) -> None:
        self._allow_direct_close = True
        self.mini_bar.close()
        self._on_clean_quit()

    def _bring_to_front(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _show_on_demand_report(self) -> None:
        status = self.engine.get_status_payload()
        rep = generate_final_camp_reports(self.engine.db)
        if status["mode"] == "CAMP_FINISHED":
            s = rep["summary"]
            html_body = (
                f"<b>Toplam Derin Odak:</b> {s['focused_hours']} / {s['target_hours']} Saat (%{s['percentage']})<br>"
                f"<b>Tamamlanan Bloklar:</b> {s['completed_blocks']} / {s['total_blocks']}<br>"
                f"<b>Uyarı / Jokerli Bloklar:</b> {s['warning_blocks']}<br>"
                f"<b>Toplam İhlal Sayısı:</b> {s['total_violations']}<br><br>"
                f"Rapor dosyaları kaydedildi:<br>• <code>{rep['json_path']}</code><br>• <code>{rep['html_path']}</code>"
            )
            SummaryReportDialog(f"{status['camp_name']} — Final Raporu", html_body, rep["html_path"], self).exec()
        else:
            d_sum = build_daily_summary(self.engine.db, status["camp_date"])
            subj_lines = "<br>".join(
                f"• {x['subject']}: {x['minutes']} dk ({x['hours']} saat)"
                for x in d_sum["subjects"]
            ) or "• Henüz ders süresi kaydedilmedi."
            html_body = (
                f"<b>Tarih:</b> {d_sum['camp_date']}<br>"
                f"<b>Bugün Tamamlanan Bloklar:</b> {d_sum['completed_blocks']} / {d_sum['total_blocks']}<br>"
                f"<b>Bugün Odak Süresi:</b> {d_sum['focused_hours']} / {d_sum['target_hours']} Saat<br>"
                f"<b>Bugün İhlal Sayısı:</b> {d_sum['violation_count']}<br><br>"
                f"<b>Ders Dağılımı:</b><br>{subj_lines}"
            )
            SummaryReportDialog("Günlük Kamp Özeti & Anlık Rapor", html_body, rep["html_path"], self).exec()

    def _refresh_ui(self) -> None:
        c = THEME_COLORS
        status = self.engine.get_status_payload()
        p = self.engine.profile

        self.engine.db.set_setting("watchdog_active_mode", status["mode"])
        self.engine.db.set_setting("watchdog_active_block", str(status["block_index"]))

        mode = status["mode"]
        sub_mode = status["sub_mode"]
        prog = status["progress"]
        viols = status["violations"]
        block_paused = bool(status.get("block_paused", False))

        # Üst Başlık ve Kamp Özeti
        self.app_title_lbl.setText(
            f"{p.camp_name.upper()} • {p.start_date.strftime('%d.%m.%Y')} – {p.end_date.strftime('%d.%m.%Y')}"
        )
        self.subtitle_lbl.setText(
            f"{p.total_days} Günlük Plan • {p.focus_minutes} dk Odak / {p.break_minutes} dk Mola • "
            f"Günlük Çalışma: {p.day_start_time.strftime('%H:%M')}–{p.day_end_time.strftime('%H:%M')}"
        )

        can_edit = bool(status.get("can_edit_profile", True))
        self.config_camp_btn.setVisible(can_edit)
        if mode == "CAMP_FINISHED":
            self.config_camp_btn.setText("⚙ Yeni Kamp Planla")
        else:
            self.config_camp_btn.setText("⚙ Kamp Tarih & Stil Ayarları")

        if mode == "STUDY" and block_paused:
            badge_bg, badge_txt = c["crimson"], "SAYAÇ DURDURULDU!"
        elif mode == "STUDY":
            badge_bg, badge_txt = c["emerald"], "ODAK MODU (STUDY)"
        elif mode == "BREAK":
            badge_bg, badge_txt = c["amber"], "MOLA (BREAK)"
        elif mode == "CAMP_FINISHED":
            badge_bg, badge_txt = c["emerald"], "KAMP BİTTİ"
        elif mode == "PRE_CAMP":
            badge_bg, badge_txt = "#202532", "BEKLEME (PRE-CAMP)"
        else:
            badge_bg, badge_txt = "#252936", f"SERBEST ({sub_mode})"

        self.mode_badge.setText(badge_txt)
        self.mode_badge.setStyleSheet(
            f"background-color: {badge_bg}; color: #FFFFFF; border: 1px solid {c['border']}; "
            f"border-radius: 7px; padding: 8px 14px; font-weight: 800; font-size: 12px;"
        )

        self.progress_text_lbl.setText(
            f"Kamp İlerlemesi: %{prog['percentage']} — {prog['focused_hours']} / {prog['target_hours']} Saat Tamamlandı "
            f"({prog['completed_blocks']}/{prog['total_blocks']} Blok)"
        )
        self.camp_progress_bar.setValue(int(prog["percentage"] * 10))
        rem_jokers = status["remaining_jokers"]
        tot_jokers = status["total_jokers"]
        self.violation_summary_lbl.setText(
            f"Bugün İhlal: {viols['today']}  •  Toplam İhlal: {viols['total']}  •  Kalan Acil Joker: {rem_jokers}/{tot_jokers}"
        )

        killed_msg = status.get("recent_killed_alert", "")
        self.killed_banner.setVisible(bool(killed_msg))
        if killed_msg:
            self.killed_banner_lbl.setText(f"ENGEL: {killed_msg}")

        precamp_allowed = bool(status["precamp_testing_allowed"])
        self.precamp_card.setVisible(precamp_allowed)
        if precamp_allowed:
            self.pc_title_lbl.setText(
                f"BEKLEME MODU (PRE-CAMP) — {p.camp_start_dt.strftime('%d.%m.%Y %H:%M')} Başlangıç"
            )
            if not status["is_test_simulation"]:
                self.precamp_countdown_lbl.setText(format_countdown_days(status["remaining_seconds"]))
            else:
                self.precamp_countdown_lbl.setText(f"TEST AKTİF: {status['status_label']}")
            self.btn_test_stop.setEnabled(bool(status["is_test_simulation"]))

        if sub_mode == "MORNING_ROUTINE":
            self.main_stack.setCurrentIndex(1)
            self.routine_widget.update_routine(self.engine.get_morning_routine_info())
        else:
            self.main_stack.setCurrentIndex(0)

        if mode == "STUDY" and block_paused:
            self.slot_heading_lbl.setText(
                "BLOK SAYACI DURDURULDU — Devam etmek için kontrol penceresinden onay verin!"
            )
            self.slot_heading_lbl.setStyleSheet(f"color: {c['crimson']}; font-weight: 800;")
            self.big_timer_lbl.setText(f"{format_seconds(status['remaining_seconds'])}  [DURDU]")
            self.big_timer_lbl.setStyleSheet(
                f"font-family: 'Consolas', monospace; font-size: 42px; font-weight: 800; color: {c['crimson']};"
            )
        else:
            self.slot_heading_lbl.setText(f"{status['status_label']}  •  {status['slot_label']}")
            self.slot_heading_lbl.setStyleSheet(f"color: {c['text_secondary']}; font-weight: 700;")
            self.big_timer_lbl.setText(format_seconds(status["remaining_seconds"]))
            self.big_timer_lbl.setStyleSheet(
                f"font-family: 'Consolas', monospace; font-size: 46px; font-weight: 800; color: {c['text_primary']};"
            )

        self.active_subject_badge.setText(f"Ders: {status['selected_subject']}")
        self.joker_btn.setText(f"Acil Durum Molası ({rem_jokers}/{tot_jokers} Joker • 15 Dk)")
        self.joker_btn.setEnabled(mode == "STUDY" and rem_jokers > 0)

        if status["firefox_connected"]:
            browsers_str = ", ".join(status.get("connected_browsers") or ["Tarayıcı"])
            if status.get("firefox_incognito_allowed") is False:
                self.ff_status_lbl.setText(
                    f"Web Eklentisi ({browsers_str}): BAĞLI — DİKKAT: 'Gizli Modda / InPrivate İzin Ver' KAPALI!"
                )
                self.ff_status_lbl.setStyleSheet(f"color: {c['amber']}; font-weight: 700; font-size: 12px;")
            else:
                self.ff_status_lbl.setText(f"Web Eklentisi ({browsers_str}): BAĞLI & AKTİF (2 sn Heartbeat)")
                self.ff_status_lbl.setStyleSheet(f"color: {c['emerald']}; font-weight: 700; font-size: 12px;")
        else:
            self.ff_status_lbl.setText(
                "Web Eklentisi: Bekleniyor (Chrome, Edge, Brave, Opera, Vivaldi veya Firefox açıkken bağlanır)"
            )
            self.ff_status_lbl.setStyleSheet(f"color: {c['text_secondary']}; font-size: 12px;")

        if status["phone_connected"]:
            self.phone_status_lbl.setText(
                f"{status['phone_model']}: BAĞLI ({status['phone_ip']}) • Canlı Kilit Senkron"
            )
            self.phone_status_lbl.setStyleSheet(f"color: {c['emerald']}; font-weight: 700; font-size: 12px;")
        elif status["phone_ip"]:
            self.phone_status_lbl.setText(
                f"{status['phone_model']}: Son IP {status['phone_ip']} (Bağlantı kopsa da blok bitene dek kilitli kalır)"
            )
            self.phone_status_lbl.setStyleSheet(f"color: {c['amber']}; font-size: 12px;")
        else:
            self.phone_status_lbl.setText("Android Telefon: Eşleşme bekleniyor (UDP 8766 otomatik bulur veya QR okutun)")
            self.phone_status_lbl.setStyleSheet(f"color: {c['text_secondary']}; font-size: 12px;")

        primary_ip = (status.get("lan_ips") or ["127.0.0.1"])[0]
        pair_url = f"http://{primary_ip}:{API_PORT}/pair"
        self.lan_ip_lbl.setText(f"PC Ağ Adresi: {primary_ip}:{API_PORT}")
        if pair_url != self._last_qr_url:
            self._last_qr_url = pair_url
            self.qr_lbl.setPixmap(_generate_qr_pixmap(pair_url, box_size=3))

        self.mc_title_lbl.setText(
            f"{p.total_days} Günlük Kamp Blok Matrisi ({prog['total_blocks']} Blok)"
        )
        lunch_info = (
            f" + {p.lunch_start_time.strftime('%H:%M')} ({p.lunch_minutes} dk Yemek Arası)"
            if p.lunch_enabled
            else ""
        )
        self.mc_sub_lbl.setText(
            f"Her gün {p.day_start_time.strftime('%H:%M')}–{p.day_end_time.strftime('%H:%M')} arası "
            f"{p.focus_minutes} dk Odak / {p.break_minutes} dk Mola{lunch_info}"
        )

        blocks = self.engine.db.get_all_blocks()
        self.block_matrix.update_blocks(
            blocks,
            active_date=status["camp_date"] if mode == "STUDY" else "",
            active_block=status["block_index"] if mode == "STUDY" else 0,
        )
        self.subject_dist.update_distribution(
            self.engine.db.get_subject_breakdown(status["camp_date"]),
            self.engine.db.get_subject_breakdown(None),
        )

        if status["alarm_active"] and not status["workstation_locked"]:
            self.alarm_window.refresh_from_engine()
            if not self.alarm_window.isVisible():
                self.alarm_window.showFullScreen()
                self.alarm_window.raise_()
                self.alarm_window.activateWindow()
        elif not status["alarm_active"] and self.alarm_window.isVisible():
            self.alarm_window.hide()

        self.mini_bar.update_from_status(status)
        self.check_dialog.sync_with_status(status)
        self.ff_alert_overlay.sync_with_status(status)
        self.sleep_overlay.sync_with_status(status)

        if self.engine.pending_daily_summary is not None:
            d_sum = self.engine.pending_daily_summary
            self.engine.pending_daily_summary = None
            subj_lines = "<br>".join(
                f"• {x['subject']}: {x['minutes']} dk ({x['hours']} saat)"
                for x in d_sum["subjects"]
            ) or "• Bugün ders kaydı oluşmadı."
            html_body = (
                f"<b>Gün Sonu Özeti ({d_sum['camp_date']})</b><br><br>"
                f"<b>Bugün Tamamlanan Bloklar:</b> {d_sum['completed_blocks']} / {d_sum['total_blocks']}<br>"
                f"<b>Toplam Çalışma:</b> {d_sum['focused_hours']} Saat<br>"
                f"<b>İhlal Sayısı:</b> {d_sum['violation_count']}<br><br>"
                f"<b>Ders Dağılımı:</b><br>{subj_lines}"
            )
            SummaryReportDialog("Günlük Kamp Özeti", html_body, None, self).show()

        if self.engine.pending_final_report is not None:
            rep = self.engine.pending_final_report
            self.engine.pending_final_report = None
            s = rep["summary"]
            html_body = (
                f"<b>{p.camp_name} Tamamlandı!</b><br><br>"
                f"• <b>Toplam Derin Odak:</b> {s['focused_hours']} / {s['target_hours']} Saat (%{s['percentage']})<br>"
                f"• <b>Tamamlanan Bloklar:</b> {s['completed_blocks']} / {s['total_blocks']}<br>"
                f"• <b>Toplam İhlal:</b> {s['total_violations']}<br><br>"
                f"<b>Otomatik Sonlandırma Yapıldı:</b><br>"
                f"1. Raporlar kaydedildi: <code>{rep.get('html_path', '')}</code><br>"
                f"2. Task Scheduler uyandırma görevi ve Startup kaydı otomatik silindi.<br>"
                f"3. Zorunlu gece uykusu devre dışı bırakıldı.<br>"
                f"4. Android telefon ve Firefox kilitleri kalıcı olarak açıldı."
            )
            SummaryReportDialog(
                f"{p.camp_name} — Final Özet Raporu",
                html_body,
                rep.get("html_path"),
                self,
            ).show()

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._allow_direct_close:
            event.accept()
            return

        status = self.engine.get_status_payload()
        if (status["lifecycle_phase"] == "PRE_CAMP" and not status["is_test_simulation"]) or status["mode"] == "CAMP_FINISHED":
            self.engine.db.set_graceful_exit_window(25)
            self.mini_bar.close()
            self._on_clean_quit()
            event.accept()
            return

        event.ignore()
        self.showMinimized()

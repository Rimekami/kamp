"""
Sınav Haftası — Acil Joker, 20 Sn Basılı Tutmalı Güvenli Kurtarma, Firefox Kırmızı Uyarı,
Uyku Uyarıları ve Günlük / Final Rapor Pencereleri.
"""
from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any, Callable

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from camp_engine import CampEngine
from config import SAFE_EXIT_HOLD_SECONDS, THEME_COLORS
from ui.theme import format_seconds


class EmergencyJokerDialog(QDialog):
    def __init__(self, engine: CampEngine, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.engine = engine
        self.setWindowTitle("Acil Durum Jokeri (15 Dakika)")
        self.setFixedWidth(460)

        c = THEME_COLORS
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(14)

        rem = self.engine.db.get_remaining_jokers()
        tot = self.engine.profile.total_jokers
        title = QLabel(f"Acil Durum Molası Hakkı: {rem} / {tot}")
        title.setStyleSheet(f"font-size: 19px; font-weight: 800; color: {c['amber']};")
        layout.addWidget(title)

        desc = QLabel(
            f"Bu kamp boyunca toplam {tot} adet 15 dakikalık acil durum hakkınız vardır. "
            "Kullanıldığında bilgisayar, Firefox ve Android telefon kilidi 15 dakikalığına açılır ve "
            "süre sonunda otomatik olarak tekrar kilitlenir."
        )
        desc.setWordWrap(True)
        desc.setObjectName("MutedLabel")
        layout.addWidget(desc)

        self.reason_inp = QLineEdit()
        self.reason_inp.setPlaceholderText("Kısa acil durum notu (opsiyonel)...")
        layout.addWidget(self.reason_inp)

        btns = QHBoxLayout()
        cancel_btn = QPushButton("Vazgeç")
        cancel_btn.clicked.connect(self.reject)
        self.use_btn = QPushButton("1 Joker Hakkımı Kullan (15 Dk Mola)")
        self.use_btn.setObjectName("AmberBtn")
        self.use_btn.setEnabled(rem > 0 and self.engine.mode == "STUDY")
        self.use_btn.clicked.connect(self._on_use)
        btns.addWidget(cancel_btn)
        btns.addWidget(self.use_btn)
        layout.addLayout(btns)

    def _on_use(self) -> None:
        ok, msg = self.engine.activate_emergency_joker(
            self.reason_inp.text().strip() or "Acil Durum Jokeri"
        )
        if ok:
            QMessageBox.information(self, "Acil Joker Aktif", msg)
            self.accept()
        else:
            QMessageBox.warning(self, "Acil Joker Kullanılamadı", msg)


class HighFrictionSafeExitDialog(QDialog):
    def __init__(
        self,
        engine: CampEngine,
        on_authorized_exit: Callable[[], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.engine = engine
        self._on_authorized_exit = on_authorized_exit
        self.setWindowTitle("Yüksek Sürtünmeli Güvenli Kurtarma")
        self.setFixedWidth(500)

        self._hold_started_at: float | None = None
        self._hold_timer = QTimer(self)
        self._hold_timer.setInterval(50)
        self._hold_timer.timeout.connect(self._on_hold_tick)

        self._releasing_devices = False
        self._release_started_ep: float = 0.0
        self._both_acked_since_ep: float = 0.0
        self._wait_for_phone = False
        self._wait_for_ext = False
        self._release_timer = QTimer(self)
        self._release_timer.setInterval(100)
        self._release_timer.timeout.connect(self._on_release_sync_tick)

        c = THEME_COLORS
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(14)

        title = QLabel("Acil Güvenli Kurtarma & Kapatma")
        title.setStyleSheet(f"font-size: 19px; font-weight: 800; color: {c['crimson']};")
        layout.addWidget(title)

        desc = QLabel(
            "Normal kaçış butonu yoktur. Yalnızca kritik teknik arıza veya gerçek acil durumlarda "
            "uygulamayı ve Watchdog sürecini kapatmak için geçerli bir gerekçe yazmalı ve "
            "aşağıdaki butona kesintisiz 20 saniye boyunca basılı tutmalısınız."
        )
        desc.setWordWrap(True)
        desc.setObjectName("MutedLabel")
        layout.addWidget(desc)

        self.reason_input = QLineEdit()
        self.reason_input.setPlaceholderText("Acil kapatma gerekçesini yazın (en az 10 karakter)...")
        layout.addWidget(self.reason_input)

        self.hold_bar = QProgressBar()
        self.hold_bar.setRange(0, SAFE_EXIT_HOLD_SECONDS * 1000)
        self.hold_bar.setValue(0)
        self.hold_bar.setFormat("0.0 / 20.0 saniye")
        self.hold_bar.setFixedHeight(22)
        layout.addWidget(self.hold_bar)

        self.status_lbl = QLabel("")
        self.status_lbl.setStyleSheet(f"color: {c['amber']}; font-size: 12px; font-weight: 600;")
        layout.addWidget(self.status_lbl)

        btns = QHBoxLayout()
        self.cancel_btn = QPushButton("İptal — Derse Dön")
        self.cancel_btn.clicked.connect(self.reject)

        self.hold_btn = QPushButton("20 SANİYE KESİNTİSİZ BASILI TUTUN")
        self.hold_btn.setObjectName("CrimsonBtn")
        self.hold_btn.setMinimumHeight(46)
        self.hold_btn.pressed.connect(self._on_press_start)
        self.hold_btn.released.connect(self._on_press_release)

        btns.addWidget(self.cancel_btn)
        btns.addWidget(self.hold_btn, 1)
        layout.addLayout(btns)

    def _on_press_start(self) -> None:
        if self._releasing_devices:
            return
        reason = self.reason_input.text().strip()
        if len(reason) < 10:
            self.status_lbl.setText("Önce en az 10 karakterlik geçerli bir gerekçe yazmalısınız!")
            self._hold_started_at = None
            return
        self.status_lbl.setText("Basılı tutmaya devam edin... Bırakırsanız sayaç sıfırlanır.")
        self._hold_started_at = time.monotonic()
        self._hold_timer.start()

    def _on_press_release(self) -> None:
        if self._releasing_devices:
            return
        if self._hold_started_at is not None:
            self._hold_timer.stop()
            self._hold_started_at = None
            self.hold_bar.setValue(0)
            self.hold_bar.setFormat("0.0 / 20.0 saniye")
            self.status_lbl.setText("Erken bırakıldı — 20 saniye sayacı sıfırlandı.")

    def _on_hold_tick(self) -> None:
        if self._hold_started_at is None or self._releasing_devices:
            return
        elapsed_ms = int((time.monotonic() - self._hold_started_at) * 1000)
        target_ms = SAFE_EXIT_HOLD_SECONDS * 1000
        clamped = min(target_ms, elapsed_ms)
        self.hold_bar.setValue(clamped)
        self.hold_bar.setFormat(f"{clamped / 1000.0:.1f} / {SAFE_EXIT_HOLD_SECONDS:.1f} saniye")

        if elapsed_ms >= target_ms:
            self._hold_timer.stop()
            self._hold_started_at = None
            self._start_device_release_phase()

    def _start_device_release_phase(self) -> None:
        self._releasing_devices = True
        now_before = time.time()
        self._wait_for_phone = (now_before - self.engine.last_phone_poll_epoch) <= 30.0 or bool(
            self.engine.last_phone_ip
        )
        self._wait_for_ext = (now_before - self.engine.last_firefox_heartbeat_epoch) <= 30.0

        reason = self.reason_input.text().strip()
        self._release_started_ep = self.engine.begin_safe_exit_release(reason)
        self._both_acked_since_ep = 0.0

        self.reason_input.setEnabled(False)
        self.cancel_btn.setEnabled(False)
        self.hold_btn.setEnabled(False)
        self.hold_btn.setText("TELEFON VE WEB EKLENTİSİ SERBEST BIRAKILIYOR...")
        self.hold_bar.setFormat("Kilit açma sinyali gönderiliyor...")
        self._release_timer.start()
        self._on_release_sync_tick()

    def _on_release_sync_tick(self) -> None:
        now_ep = time.time()
        elapsed = now_ep - self._release_started_ep

        phone_acked = self.engine.last_phone_poll_epoch >= self._release_started_ep
        ext_acked = self.engine.last_firefox_heartbeat_epoch >= self._release_started_ep

        p_txt = "✓ Açıldı" if phone_acked else ("⏳ Bekleniyor" if self._wait_for_phone else "Bağlı Değil")
        e_txt = "✓ Açıldı" if ext_acked else ("⏳ Bekleniyor" if self._wait_for_ext else "Bağlı Değil")
        self.status_lbl.setText(
            f"Kapanış öncesi kilitler açılıyor: Telefon [{p_txt}]  •  Web Eklentisi [{e_txt}]"
        )

        phone_done = (not self._wait_for_phone) or phone_acked
        ext_done = (not self._wait_for_ext) or ext_acked

        phone_recently_live = (self._release_started_ep - self.engine.last_phone_poll_epoch) <= 15.0
        if not phone_recently_live and elapsed >= 4.2:
            phone_done = True

        ext_recently_live = (self._release_started_ep - self.engine.last_firefox_heartbeat_epoch) <= 15.0
        if not ext_recently_live and elapsed >= 3.2:
            ext_done = True

        if phone_done and ext_done:
            if self._both_acked_since_ep <= 0.0:
                self._both_acked_since_ep = now_ep
            min_window = 0.6 if (phone_acked or ext_acked) else 3.6
            if (now_ep - self._both_acked_since_ep) >= 0.6 and elapsed >= min_window:
                self._finalize_safe_exit()
                return

        if elapsed >= 8.0:
            self._finalize_safe_exit()

    def _finalize_safe_exit(self) -> None:
        self._release_timer.stop()
        self.accept()
        self._on_authorized_exit()


class FirefoxHeartbeatAlertOverlay(QDialog):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Firefox Eklenti Uyarısı")
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setFixedWidth(540)

        c = THEME_COLORS
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        card = QFrame()
        card.setStyleSheet(
            f"QFrame {{ background-color: #280F12; border: 2px solid {c['crimson']}; border-radius: 12px; }}"
        )
        layout = QVBoxLayout(card)
        layout.setContentsMargins(26, 22, 26, 22)
        layout.setSpacing(10)

        badge = QLabel("KRİTİK İHLAL UYARISI • BLOK SAYACI DURDURULDU")
        badge.setAlignment(Qt.AlignCenter)
        badge.setStyleSheet(
            f"background-color: {c['crimson']}; color: #FFFFFF; font-weight: 800; padding: 6px 12px; border-radius: 6px; border: none;"
        )
        layout.addWidget(badge)

        title = QLabel("Tarayıcı Odak Eklentisinden 15 Saniyedir Sinyal Alınamıyor!")
        title.setAlignment(Qt.AlignCenter)
        title.setWordWrap(True)
        title.setStyleSheet("font-size: 18px; font-weight: 800; color: #FFFFFF; border: none;")
        layout.addWidget(title)

        desc = QLabel(
            "STUDY modunda tarayıcılar (Chrome, Edge, Brave, Opera, Vivaldi, Firefox) yalnızca Kamp Web Eklentisi aktifken kullanılabilir.\n"
            "Sayacın devam etmesi için tarayıcınızın eklentiler sayfasından eklentiyi etkinleştirin "
            "ve 'Gizli Modda / InPrivate Çalıştır' izninin açık olduğundan emin olun."
        )
        desc.setAlignment(Qt.AlignCenter)
        desc.setWordWrap(True)
        desc.setStyleSheet("color: #F0C4C0; font-size: 13px; border: none;")
        layout.addWidget(desc)

        outer.addWidget(card)

    def sync_with_status(self, status: dict[str, Any]) -> None:
        missing = bool(status.get("firefox_heartbeat_missing", False)) and status.get("mode") == "STUDY"
        if missing:
            if not self.isVisible():
                self.show()
                self.raise_()
        else:
            if self.isVisible():
                self.hide()

    def closeEvent(self, event: QCloseEvent) -> None:
        event.ignore()


class MandatorySleepOverlay(QDialog):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowFlags(Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setFixedWidth(480)
        self._dismissed_30m_once = False

        c = THEME_COLORS
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        self.card = QFrame()
        self.card.setStyleSheet(
            f"QFrame {{ background-color: #241A0B; border: 2px solid {c['amber']}; border-radius: 12px; }}"
        )
        layout = QVBoxLayout(self.card)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(8)

        self.title_lbl = QLabel("Uyku vaktine son 30 dakika")
        self.title_lbl.setAlignment(Qt.AlignCenter)
        self.title_lbl.setStyleSheet("font-size: 18px; font-weight: 800; border: none;")
        layout.addWidget(self.title_lbl)

        self.timer_lbl = QLabel("30:00")
        self.timer_lbl.setAlignment(Qt.AlignCenter)
        self.timer_lbl.setStyleSheet(
            f"font-size: 28px; font-weight: 800; color: {c['amber']}; border: none;"
        )
        layout.addWidget(self.timer_lbl)

        self.desc_lbl = QLabel("Uyku saatinde bilgisayar otomatik Uyku moduna alınacaktır.")
        self.desc_lbl.setAlignment(Qt.AlignCenter)
        self.desc_lbl.setWordWrap(True)
        self.desc_lbl.setStyleSheet(f"color: {c['text_secondary']}; font-size: 12px; border: none;")
        layout.addWidget(self.desc_lbl)

        self.ack_btn = QPushButton("Anladım (Köşede Küçült)")
        self.ack_btn.clicked.connect(self._on_ack_30m)
        layout.addWidget(self.ack_btn)

        outer.addWidget(self.card)

    def _on_ack_30m(self) -> None:
        self._dismissed_30m_once = True
        self.hide()

    def sync_with_status(self, status: dict[str, Any]) -> None:
        c = THEME_COLORS
        sub = status.get("sub_mode", "")
        grace = int(status.get("mandatory_sleep_countdown", -1))
        rem = int(status.get("remaining_seconds", 0))

        if sub == "MANDATORY_SLEEP_60S" and grace >= 0:
            self.card.setStyleSheet(
                f"QFrame {{ background-color: #290E11; border: 2px solid {c['crimson']}; border-radius: 12px; }}"
            )
            self.title_lbl.setText("ZORUNLU UYKU — DOSYALARINIZI KAYDEDİN!")
            self.timer_lbl.setText(f"{grace} saniye")
            self.timer_lbl.setStyleSheet(
                f"font-size: 34px; font-weight: 800; color: {c['crimson']}; border: none;"
            )
            self.desc_lbl.setText("Süre bittiğinde bilgisayar otomatik Uyku moduna geçecek.")
            self.ack_btn.setVisible(False)
            if not self.isVisible():
                self.show()
                self.raise_()
        elif sub == "SLEEP_WARNING_30M":
            self.card.setStyleSheet(
                f"QFrame {{ background-color: #241A0B; border: 2px solid {c['amber']}; border-radius: 12px; }}"
            )
            self.title_lbl.setText(status.get("status_label", "Uyku vaktine son 30 dakika"))
            self.timer_lbl.setText(format_seconds(rem))
            self.timer_lbl.setStyleSheet(
                f"font-size: 28px; font-weight: 800; color: {c['amber']}; border: none;"
            )
            self.desc_lbl.setText("Açık çalışmalarınızı toparlayın; zorunlu uyku saati yaklaşıyor.")
            self.ack_btn.setVisible(True)
            if not self._dismissed_30m_once and not self.isVisible():
                self.show()
                self.raise_()
        else:
            self._dismissed_30m_once = False
            if self.isVisible():
                self.hide()


class SummaryReportDialog(QDialog):
    def __init__(
        self,
        title_text: str,
        summary_html: str,
        html_report_path: str | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(title_text)
        self.setMinimumWidth(560)
        self._html_report_path = html_report_path

        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 24, 26, 24)
        layout.setSpacing(16)

        head = QLabel(title_text)
        head.setStyleSheet("font-size: 21px; font-weight: 800;")
        layout.addWidget(head)

        body = QLabel(summary_html)
        body.setWordWrap(True)
        body.setTextFormat(Qt.RichText)
        body.setStyleSheet("font-size: 13px; line-height: 1.5;")
        layout.addWidget(body)

        btns = QHBoxLayout()
        if html_report_path and Path(html_report_path).exists():
            open_btn = QPushButton("Tam HTML Raporunu Tarayıcıda Aç")
            open_btn.setObjectName("EmeraldBtn")
            open_btn.clicked.connect(self._open_html_report)
            btns.addWidget(open_btn)

        close_btn = QPushButton("Kapat")
        close_btn.clicked.connect(self.accept)
        btns.addWidget(close_btn)
        layout.addLayout(btns)

    def _open_html_report(self) -> None:
        if self._html_report_path and Path(self._html_report_path).exists():
            os.startfile(self._html_report_path)

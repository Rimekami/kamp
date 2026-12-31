"""
Sınav Haftası — Periyodik "Hâlâ çalışıyor musun?" Onay Penceresi
"""
from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import QDialog, QFrame, QLabel, QPushButton, QVBoxLayout, QWidget

from camp_engine import CampEngine
from config import THEME_COLORS


class PeriodicCheckDialog(QDialog):
    def __init__(self, engine: CampEngine, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.engine = engine
        self.setWindowTitle("Odak Kontrolü")
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setFixedWidth(430)

        c = THEME_COLORS
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        self.card = QFrame()
        self.card.setStyleSheet(
            f"QFrame {{ background-color: {c['bg_card']}; border: 2px solid {c['amber']}; border-radius: 12px; }}"
        )
        layout = QVBoxLayout(self.card)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(12)

        self.title_lbl = QLabel("Hâlâ çalışıyor musun?")
        self.title_lbl.setAlignment(Qt.AlignCenter)
        self.title_lbl.setStyleSheet("font-size: 20px; font-weight: 800; border: none;")
        layout.addWidget(self.title_lbl)

        self.desc_lbl = QLabel("Blok sayacının kesintisiz devam etmesi için masada olduğunu onayla.")
        self.desc_lbl.setAlignment(Qt.AlignCenter)
        self.desc_lbl.setWordWrap(True)
        self.desc_lbl.setStyleSheet(f"color: {c['text_secondary']}; font-size: 13px; border: none;")
        layout.addWidget(self.desc_lbl)

        self.countdown_lbl = QLabel("45 sn")
        self.countdown_lbl.setAlignment(Qt.AlignCenter)
        self.countdown_lbl.setStyleSheet(
            f"color: {c['amber']}; font-size: 30px; font-weight: 800; border: none;"
        )
        layout.addWidget(self.countdown_lbl)

        self.confirm_btn = QPushButton("Evet, Masadayım ve Çalışıyorum")
        self.confirm_btn.setObjectName("EmeraldBtn")
        self.confirm_btn.setMinimumHeight(44)
        self.confirm_btn.setStyleSheet("font-size: 14px; font-weight: 800;")
        self.confirm_btn.clicked.connect(self._on_confirm)
        layout.addWidget(self.confirm_btn)

        outer.addWidget(self.card)

    def sync_with_status(self, status: dict[str, Any]) -> None:
        c = THEME_COLORS
        pending = bool(status.get("checkin_pending", False))
        paused = bool(status.get("checkin_paused", False))
        mode = status.get("mode", "")

        if mode != "STUDY" or (not pending and not paused):
            if self.isVisible():
                self.hide()
            return

        if pending:
            rem = int(status.get("checkin_remaining_sec", 0))
            self.card.setStyleSheet(
                f"QFrame {{ background-color: {c['bg_card']}; border: 2px solid {c['amber']}; border-radius: 12px; }}"
            )
            self.title_lbl.setText("Hâlâ çalışıyor musun?")
            self.desc_lbl.setText(
                f"Seçili Ders: {status.get('selected_subject', '')} • Süre dolmadan onay verin:"
            )
            self.countdown_lbl.setText(f"{rem} saniye")
            self.countdown_lbl.setStyleSheet(
                f"color: {c['amber']}; font-size: 30px; font-weight: 800; border: none;"
            )
            self.confirm_btn.setText("Evet, Masadayım ve Çalışıyorum")
            self.confirm_btn.setObjectName("EmeraldBtn")
        else:
            self.card.setStyleSheet(
                f"QFrame {{ background-color: #241012; border: 2px solid {c['crimson']}; border-radius: 12px; }}"
            )
            self.title_lbl.setText("BLOK SAYACI DURDURULDU!")
            self.desc_lbl.setText(
                "45 saniye içinde onay verilmediği için durum İHLAL olarak kaydedildi ve ders sayacı donduruldu."
            )
            self.countdown_lbl.setText("DURAKLATILDI")
            self.countdown_lbl.setStyleSheet(
                f"color: {c['crimson']}; font-size: 26px; font-weight: 800; border: none;"
            )
            self.confirm_btn.setText("Masaya Döndüm — Sayacı Yeniden Başlat")
            self.confirm_btn.setObjectName("CrimsonBtn")

        self.confirm_btn.style().unpolish(self.confirm_btn)
        self.confirm_btn.style().polish(self.confirm_btn)

        if not self.isVisible():
            self.show()
            self.raise_()

    def _on_confirm(self) -> None:
        if self.engine.checkin_pending:
            self.engine.confirm_checkin()
        elif self.engine.checkin_paused:
            self.engine.resume_after_missed_checkin()
        self.hide()

    def closeEvent(self, event: QCloseEvent) -> None:
        if self.engine.mode == "STUDY" and (self.engine.checkin_pending or self.engine.checkin_paused):
            event.ignore()
            return
        super().closeEvent(event)

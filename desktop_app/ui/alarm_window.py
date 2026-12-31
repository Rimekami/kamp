"""
Sınav Haftası — Tam Ekran İki Aşamalı Sabah Alarmı Arayüzü
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QCloseEvent, QKeyEvent
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from camp_engine import CampEngine
from config import THEME_COLORS


class NoPasteLineEdit(QLineEdit):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setContextMenuPolicy(Qt.NoContextMenu)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.modifiers() & Qt.ControlModifier and event.key() in (Qt.Key_V, Qt.Key_Insert):
            return
        if event.modifiers() & Qt.ShiftModifier and event.key() == Qt.Key_Insert:
            return
        super().keyPressEvent(event)


class FullScreenAlarmWindow(QDialog):
    def __init__(self, engine: CampEngine, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.engine = engine
        self.setWindowTitle("Sınav Haftası — Sabah Alarmı")
        self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setModal(True)

        self._math_inputs: list[QLineEdit] = []
        self._loaded_questions_sig: str = ""
        self._build_ui()

    def _build_ui(self) -> None:
        c = THEME_COLORS
        root = QVBoxLayout(self)
        root.setContentsMargins(48, 36, 48, 36)
        root.setSpacing(18)
        root.addStretch(1)

        card = QFrame()
        card.setObjectName("CardPanel")
        card.setMaximumWidth(780)
        card.setMinimumWidth(680)
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(36, 32, 36, 32)
        card_layout.setSpacing(18)

        self.badge_lbl = QLabel("SABAH UYANIŞ ALARMI • HOPARLÖR %100 KİLİTLİ")
        self.badge_lbl.setAlignment(Qt.AlignCenter)
        self.badge_lbl.setStyleSheet(
            f"color: #FFFFFF; background-color: {c['crimson']}; border-radius: 6px; "
            f"padding: 7px 14px; font-weight: 800; font-size: 13px; letter-spacing: 1px;"
        )
        card_layout.addWidget(self.badge_lbl)

        title = QLabel("Günaydın! Kalk ve Zihnini Aç")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet("font-size: 28px; font-weight: 800;")
        card_layout.addWidget(title)

        sub = QLabel(
            "Alarmı tamamen susturmak için 5 matematik sorusunu doğru çözmeli "
            "veya disiplin metnini eksiksiz yazmalısın."
        )
        sub.setAlignment(Qt.AlignCenter)
        sub.setWordWrap(True)
        sub.setObjectName("MutedLabel")
        card_layout.addWidget(sub)

        self.mute_btn = QPushButton("1. Aşama: Sesi 90 Saniyeliğine Sustur (Erteleme Değil)")
        self.mute_btn.setObjectName("AmberBtn")
        self.mute_btn.setMinimumHeight(42)
        self.mute_btn.clicked.connect(self._on_mute_clicked)
        card_layout.addWidget(self.mute_btn)

        self.mute_status_lbl = QLabel("")
        self.mute_status_lbl.setAlignment(Qt.AlignCenter)
        self.mute_status_lbl.setStyleSheet(f"color: {c['amber']}; font-weight: 700; font-size: 13px;")
        card_layout.addWidget(self.mute_status_lbl)

        mode_switch = QHBoxLayout()
        self.tab_math_btn = QPushButton("Yöntem A: 5 Matematik Sorusu Çöz")
        self.tab_typing_btn = QPushButton("Yöntem B: Disiplin Metnini Hatasız Yaz")
        self.tab_math_btn.clicked.connect(lambda: self._switch_challenge_tab(0))
        self.tab_typing_btn.clicked.connect(lambda: self._switch_challenge_tab(1))
        mode_switch.addWidget(self.tab_math_btn)
        mode_switch.addWidget(self.tab_typing_btn)
        card_layout.addLayout(mode_switch)

        self.stack = QStackedWidget()
        math_page = QWidget()
        self.math_grid = QGridLayout(math_page)
        self.math_grid.setContentsMargins(6, 10, 6, 10)
        self.math_grid.setHorizontalSpacing(16)
        self.math_grid.setVerticalSpacing(12)
        self.stack.addWidget(math_page)

        typing_page = QWidget()
        tp_layout = QVBoxLayout(typing_page)
        tp_layout.setContentsMargins(4, 10, 4, 10)
        tp_layout.setSpacing(12)
        tp_hint = QLabel("Aşağıdaki metni büyük/küçük harf ve noktalama işaretleriyle birebir yazın (Yapıştırma kapalıdır):")
        tp_hint.setObjectName("MutedLabel")
        self.target_text_lbl = QLabel("")
        self.target_text_lbl.setWordWrap(True)
        self.target_text_lbl.setStyleSheet(
            f"background-color: {c['bg_main']}; border: 1px solid {c['border']}; "
            f"border-radius: 8px; padding: 14px; font-size: 15px; font-weight: 600;"
        )
        self.typing_input = NoPasteLineEdit()
        self.typing_input.setPlaceholderText("Metni buraya eksiksiz yazın...")
        self.typing_input.setMinimumHeight(42)
        self.typing_input.returnPressed.connect(self._on_submit_challenge)
        tp_layout.addWidget(tp_hint)
        tp_layout.addWidget(self.target_text_lbl)
        tp_layout.addWidget(self.typing_input)
        self.stack.addWidget(typing_page)
        card_layout.addWidget(self.stack)

        self.error_lbl = QLabel("")
        self.error_lbl.setAlignment(Qt.AlignCenter)
        self.error_lbl.setStyleSheet(f"color: {c['crimson']}; font-weight: 700; font-size: 13px;")
        card_layout.addWidget(self.error_lbl)

        self.submit_btn = QPushButton("2. Aşama: Doğrula ve Alarmı Tamamen Kapat")
        self.submit_btn.setObjectName("EmeraldBtn")
        self.submit_btn.setMinimumHeight(46)
        self.submit_btn.setStyleSheet("font-size: 15px; font-weight: 800;")
        self.submit_btn.clicked.connect(self._on_submit_challenge)
        card_layout.addWidget(self.submit_btn)

        self.precamp_abort_btn = QPushButton("Test Alarmını Sonlandır")
        self.precamp_abort_btn.clicked.connect(self._on_abort_precamp_test)
        card_layout.addWidget(self.precamp_abort_btn)

        center_row = QHBoxLayout()
        center_row.addStretch()
        center_row.addWidget(card)
        center_row.addStretch()
        root.addLayout(center_row)
        root.addStretch(1)

        self._switch_challenge_tab(0)

    def _switch_challenge_tab(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        self.error_lbl.setText("")
        self.tab_math_btn.setObjectName("EmeraldBtn" if index == 0 else "")
        self.tab_typing_btn.setObjectName("EmeraldBtn" if index == 1 else "")
        self.tab_math_btn.style().unpolish(self.tab_math_btn)
        self.tab_math_btn.style().polish(self.tab_math_btn)
        self.tab_typing_btn.style().unpolish(self.tab_typing_btn)
        self.tab_typing_btn.style().polish(self.tab_typing_btn)

    def refresh_from_engine(self) -> None:
        alarm_hm = self.engine.profile.alarm_time.strftime("%H:%M")
        self.badge_lbl.setText(f"{alarm_hm} ZORUNLU UYANIŞ ALARMI • HOPARLÖR %100 KİLİTLİ")

        sig = repr((self.engine.alarm_math_questions, self.engine.alarm_typing_text))
        if sig != self._loaded_questions_sig:
            self._loaded_questions_sig = sig
            self._rebuild_math_fields()
            self.target_text_lbl.setText(self.engine.alarm_typing_text)
            self.typing_input.clear()
            self.error_lbl.setText("")

        mute_rem = self.engine.audio.get_mute_remaining_seconds()
        if mute_rem > 0:
            self.mute_status_lbl.setText(
                f"Geçici sessiz mod aktif: {mute_rem} saniye sonra %100 alarm sesi otomatik dönecek!"
            )
            self.mute_btn.setEnabled(False)
        else:
            self.mute_status_lbl.setText("Hoparlör çıkışı zorlandı • Sistem sesi %100 kilitli")
            self.mute_btn.setEnabled(True)

        self.precamp_abort_btn.setVisible(
            self.engine.is_precamp_testing_allowed() and self.engine.is_test_simulation
        )

    def _rebuild_math_fields(self) -> None:
        while self.math_grid.count():
            item = self.math_grid.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self._math_inputs.clear()

        for row, q in enumerate(self.engine.alarm_math_questions):
            qlbl = QLabel(f"Soru {q['index']}/5:    {q['question']}  =")
            qlbl.setStyleSheet("font-size: 17px; font-weight: 700;")
            inp = QLineEdit()
            inp.setPlaceholderText("Sonuç")
            inp.setMinimumHeight(38)
            inp.setMaximumWidth(160)
            inp.setStyleSheet("font-size: 16px; font-weight: 700;")
            inp.returnPressed.connect(self._on_submit_challenge)
            self.math_grid.addWidget(qlbl, row, 0)
            self.math_grid.addWidget(inp, row, 1)
            self._math_inputs.append(inp)

    def _on_mute_clicked(self) -> None:
        self.engine.mute_alarm_90s()
        self.refresh_from_engine()

    def _on_submit_challenge(self) -> None:
        if self.stack.currentIndex() == 0:
            parsed: list[int] = []
            for idx, inp in enumerate(self._math_inputs, start=1):
                try:
                    parsed.append(int(inp.text().strip()))
                except ValueError:
                    self.error_lbl.setText(f"Lütfen {idx}. soru için geçerli bir tam sayı girin.")
                    return
            ok, msg = self.engine.verify_and_dismiss_alarm_math(parsed)
        else:
            ok, msg = self.engine.verify_and_dismiss_alarm_typing(self.typing_input.text())

        if ok:
            self.hide()
        else:
            self.error_lbl.setText(msg)

    def _on_abort_precamp_test(self) -> None:
        if self.engine.is_precamp_testing_allowed():
            self.engine.stop_test_mode()
            self.hide()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key_Escape and self.engine.alarm_active:
            event.ignore()
            return
        super().keyPressEvent(event)

    def closeEvent(self, event: QCloseEvent) -> None:
        if self.engine.alarm_active:
            event.ignore()
            return
        super().closeEvent(event)

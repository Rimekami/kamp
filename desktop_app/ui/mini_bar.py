"""
Sınav Haftası — Her Zaman Üstte (Always-on-Top) Mat Siyah Mini Bar
"""
from __future__ import annotations

from typing import Any, Callable

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QGuiApplication, QMouseEvent
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QWidget

from config import THEME_COLORS
from ui.theme import format_seconds


class AlwaysOnTopMiniBar(QWidget):
    def __init__(
        self,
        on_spotify_toggle: Callable[[], None],
        on_focus_main: Callable[[], None],
    ) -> None:
        super().__init__(None)
        self._on_spotify_toggle = on_spotify_toggle
        self._on_focus_main = on_focus_main
        self._drag_offset: QPoint | None = None
        self._positioned = False

        self.setWindowTitle("Sınav Haftası Mini Bar")
        self.setWindowFlags(Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)

        c = THEME_COLORS
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        self.frame = QFrame()
        self.frame.setStyleSheet(
            f"QFrame {{ background-color: {c['bg_main']}; border: 1px solid {c['border']}; border-radius: 8px; }}"
        )
        bar = QHBoxLayout(self.frame)
        bar.setContentsMargins(12, 6, 10, 6)
        bar.setSpacing(10)

        self.dot_lbl = QLabel("●")
        self.dot_lbl.setStyleSheet(f"color: {c['emerald']}; font-size: 11px; border: none;")
        bar.addWidget(self.dot_lbl)

        self.timer_lbl = QLabel("90:00")
        self.timer_lbl.setStyleSheet(
            f"color: {c['text_primary']}; font-family: 'Consolas', monospace; font-size: 15px; font-weight: 800; border: none;"
        )
        bar.addWidget(self.timer_lbl)

        sep1 = QLabel("│")
        sep1.setStyleSheet(f"color: {c['border']}; border: none;")
        bar.addWidget(sep1)

        self.subject_btn = QPushButton("Analiz")
        self.subject_btn.setToolTip("Ana Kamp Panosunu Aç / Dersi Değiştir")
        self.subject_btn.setStyleSheet(
            f"QPushButton {{ background: transparent; color: {c['text_primary']}; border: none; padding: 2px 4px; font-size: 12px; font-weight: 700; }}"
            f"QPushButton:hover {{ color: {c['emerald']}; }}"
        )
        self.subject_btn.clicked.connect(self._on_focus_main)
        bar.addWidget(self.subject_btn)

        sep2 = QLabel("│")
        sep2.setStyleSheet(f"color: {c['border']}; border: none;")
        bar.addWidget(sep2)

        self.pct_lbl = QLabel("Kamp %0.0")
        self.pct_lbl.setStyleSheet(
            f"color: {c['text_secondary']}; font-size: 11px; font-weight: 600; border: none;"
        )
        bar.addWidget(self.pct_lbl)

        self.spotify_btn = QPushButton("♫ ▶/⏸")
        self.spotify_btn.setToolTip("Spotify Odak Müziği Çal / Duraklat")
        self.spotify_btn.setFixedHeight(24)
        self.spotify_btn.setStyleSheet(
            f"QPushButton {{ background-color: {c['bg_card']}; color: {c['text_primary']}; border: 1px solid {c['border']}; border-radius: 5px; padding: 2px 8px; font-size: 11px; font-weight: 700; }}"
            f"QPushButton:hover {{ border-color: {c['emerald']}; }}"
        )
        self.spotify_btn.clicked.connect(self._on_spotify_toggle)
        bar.addWidget(self.spotify_btn)

        root.addWidget(self.frame)

    def position_top_right(self) -> None:
        screen = QGuiApplication.primaryScreen()
        if not screen:
            return
        avail = screen.availableGeometry()
        self.adjustSize()
        self.move(max(10, avail.right() - self.width() - 18), max(10, avail.top() + 14))
        self._positioned = True

    def update_from_status(self, status: dict[str, Any]) -> None:
        c = THEME_COLORS
        if status.get("mode") != "STUDY":
            if self.isVisible():
                self.hide()
            return

        paused = bool(status.get("block_paused", False))
        rem = int(status.get("remaining_seconds", 0))
        subj = status.get("selected_subject", "Ders")
        pct = status.get("progress", {}).get("percentage", 0.0)

        if paused:
            self.dot_lbl.setStyleSheet(f"color: {c['crimson']}; font-size: 11px; border: none;")
            self.timer_lbl.setText(f"DURDU ({format_seconds(rem)})")
            self.timer_lbl.setStyleSheet(
                f"color: {c['crimson']}; font-family: 'Consolas', monospace; font-size: 14px; font-weight: 800; border: none;"
            )
        else:
            self.dot_lbl.setStyleSheet(f"color: {c['emerald']}; font-size: 11px; border: none;")
            self.timer_lbl.setText(format_seconds(rem))
            self.timer_lbl.setStyleSheet(
                f"color: {c['text_primary']}; font-family: 'Consolas', monospace; font-size: 15px; font-weight: 800; border: none;"
            )

        self.subject_btn.setText(subj[:22])
        self.pct_lbl.setText(f"Kamp %{pct}")

        if not self.isVisible():
            self.show()
            if not self._positioned:
                self.position_top_right()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._drag_offset is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self._drag_offset = None
        super().mouseReleaseEvent(event)

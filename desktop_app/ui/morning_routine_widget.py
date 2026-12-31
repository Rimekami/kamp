"""
Sınav Haftası — Sabah Rutini Fazı Ekranı
"""
from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from config import MORNING_ROUTINE_STEPS, THEME_COLORS
from ui.theme import format_seconds


class MorningRoutineWidget(QFrame):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("CardPanel")
        self._build_ui()

    def _build_ui(self) -> None:
        c = THEME_COLORS
        root = QVBoxLayout(self)
        root.setContentsMargins(36, 36, 36, 36)
        root.setSpacing(18)
        root.addStretch(1)

        self.phase_badge = QLabel("SABAH RUTİNİ FAZI • SÜRE KİLİTLİ")
        self.phase_badge.setAlignment(Qt.AlignCenter)
        self.phase_badge.setStyleSheet(
            f"color: {c['emerald']}; font-weight: 800; font-size: 13px; letter-spacing: 1.2px;"
        )
        root.addWidget(self.phase_badge)

        self.step_title_lbl = QLabel("Su içme, tuvalet ve yüz yıkama")
        self.step_title_lbl.setAlignment(Qt.AlignCenter)
        self.step_title_lbl.setStyleSheet("font-size: 32px; font-weight: 800;")
        root.addWidget(self.step_title_lbl)

        self.timer_lbl = QLabel("10:00")
        self.timer_lbl.setAlignment(Qt.AlignCenter)
        self.timer_lbl.setStyleSheet(
            f"font-size: 74px; font-weight: 800; color: {c['text_primary']}; "
            f"font-family: 'Consolas', 'Segoe UI', monospace;"
        )
        root.addWidget(self.timer_lbl)

        self.steps_container = QWidget()
        steps_row = QHBoxLayout(self.steps_container)
        steps_row.setContentsMargins(0, 12, 0, 0)
        steps_row.setSpacing(12)
        self._step_pills: list[QLabel] = []
        for idx, st in enumerate(MORNING_ROUTINE_STEPS, start=1):
            pill = QLabel(f"{idx}. {st['title']}")
            pill.setAlignment(Qt.AlignCenter)
            pill.setWordWrap(True)
            pill.setMinimumHeight(44)
            steps_row.addWidget(pill)
            self._step_pills.append(pill)
        root.addWidget(self.steps_container)

        self.footer_note = QLabel("Ders başlangıç saatinde 1. Derin Odak Bloğu otomatik başlayacak.")
        self.footer_note.setAlignment(Qt.AlignCenter)
        self.footer_note.setObjectName("MutedLabel")
        root.addWidget(self.footer_note)
        root.addStretch(1)

    def update_routine(self, info: dict[str, Any]) -> None:
        c = THEME_COLORS
        minimal = bool(info.get("minimal_only", False))
        title = info.get("title", "")
        rem = int(info.get("remaining_seconds", 0))
        cur_idx = int(info.get("step_index", 0))
        day_start_str = info.get("day_start_str", "07:00")

        self.step_title_lbl.setText(title)
        self.timer_lbl.setText(format_seconds(rem))
        self.footer_note.setText(
            f"{day_start_str} itibarıyla 'Kamp Başladı' sesiyle birlikte 1. Odak Bloğu otomatik başlayacak."
        )

        # Kısa Spor adımında ekranda yalnızca sayaç ve "Kısa Spor" başlığı görünür
        self.phase_badge.setVisible(not minimal)
        self.steps_container.setVisible(not minimal)
        self.footer_note.setVisible(not minimal)

        if not minimal:
            for idx, pill in enumerate(self._step_pills):
                if idx < cur_idx:
                    pill.setStyleSheet(
                        f"background-color: {c['emerald']}; color: #FFFFFF; border-radius: 8px; "
                        f"padding: 6px 10px; font-weight: 700; font-size: 12px;"
                    )
                elif idx == cur_idx:
                    pill.setStyleSheet(
                        f"background-color: #1D3529; color: #FFFFFF; border: 2px solid {c['emerald']}; "
                        f"border-radius: 8px; padding: 6px 10px; font-weight: 700; font-size: 12px;"
                    )
                else:
                    pill.setStyleSheet(
                        f"background-color: {c['bg_main']}; color: {c['text_secondary']}; "
                        f"border: 1px solid {c['border']}; border-radius: 8px; padding: 6px 10px; font-size: 12px;"
                    )

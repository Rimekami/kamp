"""
Sınav Haftası — Dinamik Boyutlu (N Gün x M Blok) GitHub Katkı Grafiği Matrisi & Ders Dağılımı
Kullanıcının seçtiği herhangi bir gün aralığına ve günlük blok sayısına otomatik uyum sağlar.
"""
from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from config import THEME_COLORS

TR_MONTHS_SHORT = {
    1: "Oca", 2: "Şub", 3: "Mar", 4: "Nis", 5: "May", 6: "Haz",
    7: "Tem", 8: "Ağu", 9: "Eyl", 10: "Eki", 11: "Kas", 12: "Ara",
}


def _short_tr_date(iso_date: str) -> str:
    try:
        _, m, d = iso_date.split("-")
        return f"{int(d)} {TR_MONTHS_SHORT.get(int(m), m)}"
    except Exception:
        return iso_date


class BlockMatrixWidget(QWidget):
    """Dinamik N Gün x M Blok matrisi (uzun kamplar için yatay kaydırma destekli)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._cells: dict[tuple[str, int], QLabel] = {}
        self._matrix_shape_sig: tuple[tuple[str, ...], int] = ((), 0)

        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(10)

        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setMinimumHeight(230)
        self._grid_host = QWidget()
        self._grid = QGridLayout(self._grid_host)
        self._grid.setContentsMargins(2, 2, 2, 6)
        self._grid.setHorizontalSpacing(6)
        self._grid.setVerticalSpacing(6)
        self._scroll.setWidget(self._grid_host)
        self._layout.addWidget(self._scroll)

        c = THEME_COLORS
        legend_row = QHBoxLayout()
        legend_row.setSpacing(16)
        for color, text in [
            (c["emerald"], "Tamamlandı"),
            ("#1A3528", "Şu An Çalışılıyor"),
            (c["amber"], "Uyarı / Joker"),
            (c["crimson"], "İhlal / Eksik"),
            ("#1D2029", "Beklemede"),
        ]:
            dot = QLabel()
            dot.setFixedSize(12, 12)
            border_c = c["emerald"] if text == "Şu An Çalışılıyor" else c["border"]
            dot.setStyleSheet(
                f"background-color: {color}; border: 1px solid {border_c}; border-radius: 3px;"
            )
            lbl = QLabel(text)
            lbl.setStyleSheet(f"color: {c['text_secondary']}; font-size: 11px;")
            item_box = QHBoxLayout()
            item_box.setSpacing(5)
            item_box.addWidget(dot)
            item_box.addWidget(lbl)
            legend_row.addLayout(item_box)
        legend_row.addStretch()
        self._layout.addLayout(legend_row)

    def _clear_grid(self) -> None:
        while self._grid.count():
            item = self._grid.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self._cells.clear()

    def update_blocks(
        self, blocks: list[dict[str, Any]], active_date: str = "", active_block: int = 0
    ) -> None:
        c = THEME_COLORS
        days_ordered: list[str] = []
        by_key: dict[tuple[str, int], dict[str, Any]] = {}
        max_block_idx = 0

        for b in blocks:
            d = b["camp_date"]
            if d not in days_ordered:
                days_ordered.append(d)
            b_idx = int(b["block_index"])
            max_block_idx = max(max_block_idx, b_idx)
            by_key[(d, b_idx)] = b

        shape_sig = (tuple(days_ordered), max_block_idx)
        if shape_sig != self._matrix_shape_sig:
            self._matrix_shape_sig = shape_sig
            self._clear_grid()
            if days_ordered and max_block_idx > 0:
                self._grid.addWidget(QLabel(""), 0, 0)
                for col_idx, d_str in enumerate(days_ordered, start=1):
                    dl = QLabel(f"G{col_idx}\n{_short_tr_date(d_str)}")
                    dl.setAlignment(Qt.AlignCenter)
                    dl.setStyleSheet(f"color: {c['text_secondary']}; font-size: 11px; font-weight: 600;")
                    self._grid.addWidget(dl, 0, col_idx)

                for row_idx in range(1, max_block_idx + 1):
                    bl = QLabel(f"Blok {row_idx}")
                    bl.setStyleSheet(
                        f"color: {c['text_secondary']}; font-size: 11px; font-weight: 600; padding-right: 6px;"
                    )
                    self._grid.addWidget(bl, row_idx, 0)
                    for col_idx, d_str in enumerate(days_ordered, start=1):
                        cell = QLabel()
                        cell.setMinimumSize(44, 28)
                        cell.setAlignment(Qt.AlignCenter)
                        self._grid.addWidget(cell, row_idx, col_idx)
                        self._cells[(d_str, row_idx)] = cell

        for (d_str, b_idx), cell in self._cells.items():
            b = by_key.get((d_str, b_idx))
            if not b:
                cell.setVisible(False)
                continue
            cell.setVisible(True)
            status = b["status"]
            is_live = (d_str == active_date and b_idx == active_block)
            focused_min = int(round(int(b["focused_seconds"]) / 60.0))
            target_min = int(round(int(b["target_seconds"]) / 60.0))
            subj = b["subject_name"]

            if is_live:
                bg, border, txt, fg = "#1B3B2B", f"2px solid {c['emerald']}", f"{focused_min}dk", "#FFFFFF"
            elif status == "COMPLETED":
                bg, border, txt, fg = c["emerald"], "1px solid #3AA86B", "✓", "#FFFFFF"
            elif status == "WARNING":
                bg, border, txt, fg = c["amber"], "1px solid #E59819", "!", "#FFFFFF"
            elif status == "VIOLATION":
                bg, border, txt, fg = c["crimson"], "1px solid #D64839", "✕", "#FFFFFF"
            elif status == "IN_PROGRESS":
                bg, border, txt, fg = "#192D24", f"1px solid {c['emerald']}", f"{focused_min}dk", c["text_primary"]
            else:
                bg, border, txt, fg = "#1D2029", f"1px solid {c['border']}", "", c["text_secondary"]

            cell.setText(txt)
            cell.setStyleSheet(
                f"background-color: {bg}; border: {border}; border-radius: 6px; "
                f"color: {fg}; font-size: 11px; font-weight: 700;"
            )
            cell.setToolTip(
                f"Gün {b['day_number']} ({_short_tr_date(d_str)}) — Blok {b_idx} "
                f"({b['scheduled_start']}–{b['scheduled_end']})\n"
                f"Ders: {subj}\n"
                f"Odak Süresi: {focused_min} / {target_min} dk\n"
                f"İhlal Sayısı: {b['violation_count']} | Durum: {status}"
            )


class SubjectDistributionWidget(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(8)
        self._last_signature: str = ""

    def update_distribution(
        self, today_items: list[dict[str, Any]], total_items: list[dict[str, Any]]
    ) -> None:
        sig = repr((today_items, total_items))
        if sig == self._last_signature:
            return
        self._last_signature = sig

        while self._layout.count():
            child = self._layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()

        c = THEME_COLORS
        today_map = {x["subject"]: x for x in today_items}

        if not total_items:
            empty = QLabel("Henüz tamamlanan çalışma kaydı yok. Ders bloğu başladığında süreler burada birikir.")
            empty.setObjectName("MutedLabel")
            empty.setWordWrap(True)
            self._layout.addWidget(empty)
            return

        max_sec = max((x["seconds"] for x in total_items), default=1) or 1

        for item in total_items[:8]:
            subj = item["subject"]
            tot_hrs = item["hours"]
            tot_min = int(round(item["minutes"]))
            td = today_map.get(subj)
            td_min = int(round(td["minutes"])) if td else 0

            row_frame = QFrame()
            row_layout = QVBoxLayout(row_frame)
            row_layout.setContentsMargins(0, 2, 0, 2)
            row_layout.setSpacing(4)

            head = QHBoxLayout()
            name_lbl = QLabel(subj)
            name_lbl.setStyleSheet("font-weight: 600; font-size: 12px;")
            time_lbl = QLabel(f"Bugün: {td_min} dk  •  Toplam: {tot_hrs} sa ({tot_min} dk)")
            time_lbl.setStyleSheet(f"color: {c['text_secondary']}; font-size: 11px;")
            head.addWidget(name_lbl)
            head.addStretch()
            head.addWidget(time_lbl)

            bar = QProgressBar()
            bar.setRange(0, 1000)
            bar.setValue(min(1000, int((item["seconds"] / max_sec) * 1000)))
            bar.setTextVisible(False)
            bar.setFixedHeight(8)

            row_layout.addLayout(head)
            row_layout.addWidget(bar)
            self._layout.addWidget(row_frame)

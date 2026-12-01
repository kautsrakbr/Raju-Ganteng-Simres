"""Reusable Impeccable plain UI primitives for SIMRES."""
from __future__ import annotations

from typing import List, Optional, Tuple

from PyQt6.QtCore import QEvent, QObject, Qt
from PyQt6.QtGui import QValidator
from PyQt6.QtWidgets import (
    QAbstractSpinBox,
    QComboBox,
    QDoubleSpinBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from simres_app.ui.theme import (
    BG_RAISED,
    BORDER_SUBTLE,
    COLOR_ERROR,
    COLOR_INFO,
    COLOR_SUCCESS,
    COLOR_WARNING,
    RAINBOW_COLORS,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    mono_font,
)


class WheelBlocker(QObject):
    """Prevent accidental scroll-wheel changes on spinboxes and comboboxes inside scroll areas."""

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.Wheel and isinstance(obj, (QAbstractSpinBox, QComboBox)):
            event.ignore()
            return True
        return super().eventFilter(obj, event)


_GLOBAL_WHEEL_BLOCKER = WheelBlocker()


def guard_wheel(*widgets: QWidget) -> None:
    for w in widgets:
        w.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        w.installEventFilter(_GLOBAL_WHEEL_BLOCKER)


class ScientificDoubleSpinBox(QDoubleSpinBox):
    """DoubleSpinBox supporting scientific notation like 1e-7, 3e-6, 1e-10."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setDecimals(14)
        self.setRange(0.0, 1e12)
        guard_wheel(self)

    def textFromValue(self, value: float) -> str:
        if value == 0.0:
            return "0"
        if abs(value) < 1e-3 or abs(value) >= 1e5:
            return f"{value:.3e}".replace("e-0", "e-").replace("e+0", "e+")
        return f"{value:.6g}"

    def valueFromText(self, text: str) -> float:
        try:
            return float(text.strip())
        except ValueError:
            return self.value()

    def validate(self, text: str, pos: int):
        t = text.strip()
        if t in ("", "-", "+", ".", "-.", "+."):
            return QValidator.State.Intermediate, text, pos
        if t.lower().endswith(("e", "e-", "e+")):
            try:
                float(t.lower().split("e")[0])
                return QValidator.State.Intermediate, text, pos
            except ValueError:
                return QValidator.State.Invalid, text, pos
        try:
            float(t)
            return QValidator.State.Acceptable, text, pos
        except ValueError:
            return QValidator.State.Invalid, text, pos

    def stepBy(self, steps: int) -> None:
        val = self.value()
        if val == 0.0:
            self.setValue(1e-6 * steps)
        else:
            factor = 10.0 ** (0.25 * steps)
            self.setValue(max(self.minimum(), min(self.maximum(), val * factor)))


class PageHeader(QFrame):
    """Plain flat page header with title, concise subtitle, and optional right action slot."""

    def __init__(self, title: str, subtitle: str = "", parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("pageHeader")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(24, 16, 24, 14)
        layout.setSpacing(16)

        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.setSpacing(3)
        self.title_lbl = QLabel(title, self)
        self.title_lbl.setObjectName("pageTitle")
        text_col.addWidget(self.title_lbl)

        self.sub_lbl = QLabel(subtitle, self)
        self.sub_lbl.setObjectName("pageSubtitle")
        self.sub_lbl.setVisible(bool(subtitle))
        text_col.addWidget(self.sub_lbl)

        layout.addLayout(text_col, 1)

        self.actions_layout = QHBoxLayout()
        self.actions_layout.setContentsMargins(0, 0, 0, 0)
        self.actions_layout.setSpacing(8)
        layout.addLayout(self.actions_layout)

    def add_action_widget(self, w: QWidget) -> None:
        self.actions_layout.addWidget(w)


class SectionPanel(QFrame):
    """Flat surface container with 1px hairline border and optional header."""

    def __init__(
        self,
        title: str = "",
        subtitle: str = "",
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("sectionPanel")
        self._root = QVBoxLayout(self)
        self._root.setContentsMargins(16, 14, 16, 14)
        self._root.setSpacing(10)

        if title:
            hdr = QHBoxLayout()
            hdr.setContentsMargins(0, 0, 0, 0)
            hdr.setSpacing(8)
            tcol = QVBoxLayout()
            tcol.setContentsMargins(0, 0, 0, 0)
            tcol.setSpacing(2)
            self.title_lbl = QLabel(title, self)
            self.title_lbl.setObjectName("sectionTitle")
            tcol.addWidget(self.title_lbl)
            if subtitle:
                self.sub_lbl = QLabel(subtitle, self)
                self.sub_lbl.setObjectName("sectionSub")
                tcol.addWidget(self.sub_lbl)
            hdr.addLayout(tcol, 1)
            self.header_right = QHBoxLayout()
            self.header_right.setContentsMargins(0, 0, 0, 0)
            self.header_right.setSpacing(6)
            hdr.addLayout(self.header_right)
            self._root.addLayout(hdr)

            line = QFrame(self)
            line.setObjectName("hDivider")
            line.setFrameShape(QFrame.Shape.HLine)
            self._root.addWidget(line)

        self.body = QVBoxLayout()
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setSpacing(10)
        self._root.addLayout(self.body, 1)


class MetricStrip(QFrame):
    """Single horizontal strip of hairline-divided KPI cells (avoids identical SaaS card grids)."""

    def __init__(self, specs: List[Tuple[str, str, str]], parent: Optional[QWidget] = None) -> None:
        """specs: list of (key, label, initial_note)."""
        super().__init__(parent)
        self.setObjectName("metricStrip")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)

        self._value_labels: dict[str, QLabel] = {}
        self._note_labels: dict[str, QLabel] = {}

        for idx, (key, label, note) in enumerate(specs):
            if idx > 0:
                div = QFrame(self)
                div.setObjectName("vDivider")
                div.setFrameShape(QFrame.Shape.VLine)
                row.addWidget(div)
            cell = QWidget(self)
            cell.setStyleSheet("background: transparent;")
            col = QVBoxLayout(cell)
            col.setContentsMargins(16, 12, 16, 12)
            col.setSpacing(3)

            lbl = QLabel(label.upper(), cell)
            lbl.setObjectName("metricLabel")
            lbl.setStyleSheet(f"color: {RAINBOW_COLORS[idx % len(RAINBOW_COLORS)]}; background: transparent;")
            val = QLabel("—", cell)
            val.setObjectName("metricValue")
            val.setText("-")
            nt = QLabel(note, cell)
            nt.setObjectName("metricNote")

            col.addWidget(lbl)
            col.addWidget(val)
            col.addWidget(nt)
            row.addWidget(cell, 1)

            self._value_labels[key] = val
            self._note_labels[key] = nt

    def set_metric(self, key: str, value: str, note: Optional[str] = None, color: Optional[str] = None) -> None:
        if key in self._value_labels:
            lbl = self._value_labels[key]
            lbl.setText(value)
            if color:
                lbl.setStyleSheet(f"color: {color}; background: transparent;")
            else:
                lbl.setStyleSheet(f"color: {TEXT_PRIMARY}; background: transparent;")
        if note is not None and key in self._note_labels:
            self._note_labels[key].setText(note)


class StatusPill(QLabel):
    """Quiet semantic status pill."""

    _TONES = {
        "neutral": (BG_RAISED, TEXT_SECONDARY, BORDER_SUBTLE),
        "ok": ("#13221A", COLOR_SUCCESS, "#264B37"),
        "warn": ("#241D13", COLOR_WARNING, "#544125"),
        "error": ("#261614", COLOR_ERROR, "#59332D"),
        "info": ("#151E28", COLOR_INFO, "#2A3E54"),
    }

    def __init__(self, text: str = "READY", tone: str = "neutral", parent: Optional[QWidget] = None) -> None:
        super().__init__(text, parent)
        self.setFont(mono_font(8.0, bold=True))
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.set_tone(text, tone)

    def set_tone(self, text: str, tone: str = "neutral") -> None:
        bg, fg, bd = self._TONES.get(tone, self._TONES["neutral"])
        self.setText(text)
        self.setStyleSheet(
            f"background-color: {bg}; color: {fg}; border: 1px solid {bd}; "
            f"border-radius: 3px; padding: 3px 9px;"
        )


def make_form_label(text: str) -> QLabel:
    lbl = QLabel(text)
    lbl.setStyleSheet(f"color: {TEXT_SECONDARY}; font-size: 9.2pt; background: transparent;")
    return lbl


def make_hint_label(text: str) -> QLabel:
    lbl = QLabel(text)
    lbl.setWordWrap(True)
    lbl.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 8.5pt; background: transparent;")
    return lbl

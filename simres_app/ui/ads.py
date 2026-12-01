"""Fictional, deliberately intrusive promo overlays for the desktop demo."""
from __future__ import annotations

import random
from dataclasses import dataclass

from PyQt6.QtCore import QEasingCurve, QElapsedTimer, QPoint, QPointF, QRectF, Qt, QPropertyAnimation, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPolygonF, QRadialGradient
from PyQt6.QtWidgets import QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout, QWidget


@dataclass(frozen=True)
class Promo:
    name: str
    tagline: str
    badge: str
    motif: str
    accent: str
    dark_a: str
    dark_b: str


PROMOS = (
    Promo("Naga Emas", "Naga besar, hadiahnya cuma dongeng.", "KUPON KHAYALAN", "dragon", "#FFE16B", "#85231F", "#27102A"),
    Promo("Juragan 99", "Sultan angka fiktif sejak tadi pagi.", "LEVEL SULTAN", "crown", "#C69BFF", "#642C85", "#1A1547"),
    Promo("Bebek Sultan", "Kwek kwek, bonusnya cuma efek suara.", "BEBEK BERKILAU", "duck", "#B5FF76", "#387840", "#123633"),
    Promo("Bakso Meteor", "Bakso dari langit, kuahnya imajinasi.", "PROMO ANTARIKSA", "meteor", "#FF9A63", "#A84425", "#361726"),
    Promo("Kucing Kosmik", "Mengeong dari galaksi tanpa kasir.", "MEONG MAXIMAL", "cat", "#72EDFF", "#267B94", "#172849"),
    Promo("Pelangi Pak RT", "Disetujui oleh RT di alam fantasi.", "SPEKTRUM RAME", "rainbow", "#FF83DF", "#91387D", "#271B57"),
    Promo("Mie Kilat 88", "Mienya ngebut, promonya ngaco.", "KUAH KEJUTAN", "noodles", "#FFF07E", "#9A5A28", "#391D2B"),
    Promo("Sandal Sakti", "Sandal hilang sebelah, bonus dua-duanya.", "SANDAL SUPER", "bolt", "#91C9FF", "#355AA5", "#17214D"),
)


class PromoArtwork(QWidget):
    """Small vector illustrations with a different motif for each promo."""

    def __init__(self, promo: Promo, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.promo = promo
        self.setFixedSize(108, 108)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.scale(self.width() / 100.0, self.height() / 100.0)
        accent = QColor(self.promo.accent)
        glow = QRadialGradient(50, 50, 50)
        glow.setColorAt(0, QColor(accent.red(), accent.green(), accent.blue(), 160))
        glow.setColorAt(1, QColor(accent.red(), accent.green(), accent.blue(), 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(glow)
        painter.drawEllipse(QRectF(1, 1, 98, 98))

        motif = self.promo.motif
        painter.setPen(QPen(accent, 5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.setBrush(accent)
        if motif == "crown":
            painter.drawPolygon(QPolygonF([QPointF(17, 34), QPointF(32, 57), QPointF(49, 25), QPointF(68, 57), QPointF(83, 33), QPointF(76, 74), QPointF(24, 74)]))
            painter.setBrush(QColor("#FFF3B0"))
            for x, y in ((17, 34), (49, 25), (83, 33)):
                painter.drawEllipse(QPointF(x, y), 5, 5)
            painter.drawRoundedRect(QRectF(23, 69, 54, 10), 3, 3)
        elif motif == "dragon":
            painter.setBrush(Qt.BrushStyle.NoBrush)
            path = QPainterPath(QPointF(25, 70))
            path.cubicTo(4, 49, 35, 46, 35, 63)
            path.cubicTo(34, 84, 69, 82, 70, 60)
            path.cubicTo(74, 39, 49, 40, 55, 28)
            painter.drawPath(path)
            painter.setBrush(accent)
            painter.drawPolygon(QPolygonF([QPointF(55, 30), QPointF(76, 25), QPointF(66, 42)]))
            painter.drawPolygon(QPolygonF([QPointF(62, 29), QPointF(64, 15), QPointF(70, 27)]))
            painter.setBrush(QColor("#1A1233"))
            painter.drawEllipse(QPointF(64, 31), 2, 2)
        elif motif == "duck":
            painter.drawEllipse(QRectF(18, 48, 56, 32))
            painter.drawEllipse(QRectF(43, 23, 34, 35))
            painter.setBrush(QColor("#FFB259"))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawPolygon(QPolygonF([QPointF(75, 40), QPointF(92, 45), QPointF(75, 50)]))
            painter.setBrush(QColor("#182636"))
            painter.drawEllipse(QPointF(64, 36), 3, 3)
        elif motif == "meteor":
            painter.setPen(Qt.PenStyle.NoPen)
            trail = QLinearGradient(8, 15, 70, 70)
            trail.setColorAt(0, QColor("#FFED94"))
            trail.setColorAt(1, accent)
            painter.setBrush(trail)
            painter.drawPolygon(QPolygonF([QPointF(8, 16), QPointF(58, 35), QPointF(73, 61), QPointF(22, 39)]))
            painter.drawEllipse(QRectF(55, 45, 31, 31))
            painter.setPen(QPen(QColor("#FFF8C8"), 3))
            painter.drawArc(QRectF(60, 50, 20, 20), 15 * 16, 170 * 16)
        elif motif == "cat":
            painter.drawPolygon(QPolygonF([QPointF(23, 42), QPointF(24, 17), QPointF(43, 32)]))
            painter.drawPolygon(QPolygonF([QPointF(57, 32), QPointF(77, 17), QPointF(77, 43)]))
            painter.drawEllipse(QRectF(21, 29, 58, 54))
            painter.setBrush(QColor("#13253B"))
            painter.drawEllipse(QPointF(39, 54), 3, 4)
            painter.drawEllipse(QPointF(61, 54), 3, 4)
            painter.drawPolygon(QPolygonF([QPointF(47, 64), QPointF(53, 64), QPointF(50, 68)]))
            painter.setPen(QPen(QColor("#E9FFFF"), 2))
            for y in (64, 70):
                painter.drawLine(QPointF(20, y), QPointF(41, 68))
                painter.drawLine(QPointF(59, 68), QPointF(80, y))
        elif motif == "rainbow":
            colors = ("#FF82D8", "#FF9172", "#FFE877", "#A4FF73", "#5DEBFF", "#B796FF")
            painter.setBrush(Qt.BrushStyle.NoBrush)
            for index, color in enumerate(colors):
                inset = 11 + index * 6
                painter.setPen(QPen(QColor(color), 5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                painter.drawArc(QRectF(inset, inset + 11, 100 - 2 * inset, 100 - 2 * inset), 0, 180 * 16)
        elif motif == "noodles":
            painter.setBrush(Qt.BrushStyle.NoBrush)
            for x in (36, 50, 64):
                path = QPainterPath(QPointF(x, 25))
                path.cubicTo(x - 13, 37, x + 12, 41, x, 53)
                painter.drawPath(path)
            painter.setBrush(accent)
            painter.drawPolygon(QPolygonF([QPointF(20, 58), QPointF(80, 58), QPointF(70, 82), QPointF(30, 82)]))
            painter.setBrush(QColor("#FFF5AB"))
            painter.drawEllipse(QRectF(20, 55, 60, 9))
        else:
            painter.drawPolygon(QPolygonF([QPointF(56, 10), QPointF(27, 52), QPointF(48, 52), QPointF(39, 89), QPointF(78, 42), QPointF(56, 42)]))
            painter.setPen(QPen(QColor("#E8F9FF"), 3))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawLine(QPointF(18, 31), QPointF(8, 22))
            painter.drawLine(QPointF(80, 70), QPointF(92, 81))
        painter.end()


class DodgeCloseButton(QPushButton):
    """Move across the popup three times, then allow a normal click."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__("×", parent)
        self.setObjectName("adCloseButton")
        self.setFixedSize(32, 30)
        self.setToolTip("Tangkap tiga kali dulu")
        self.dodges = 0
        self._animation = QPropertyAnimation(self, b"pos", self)
        self._animation.setDuration(210)
        self._animation.setEasingCurve(QEasingCurve.Type.OutCubic)

    def enterEvent(self, event) -> None:  # noqa: N802
        if self.dodges < 3:
            if self.dodges == 1:
                # The second jump goes back to the right instead of always fleeing left.
                x = random.randint(210, 295)
            else:
                x = random.randint(25, 125)
            target = QPoint(x, random.randint(14, 95))
            self.dodges += 1
            self._animation.stop()
            self._animation.setStartValue(self.pos())
            self._animation.setEndValue(target)
            self._animation.start()
        super().enterEvent(event)


class AdPopup(QFrame):
    """A dashboard-covering parody ad with its own five-second grace period."""

    ignored = pyqtSignal()
    closed = pyqtSignal(object)

    def __init__(self, promo: Promo, parent: QWidget, grace_ms: int = 5000) -> None:
        super().__init__(parent)
        self.promo = promo
        self.grace_ms = grace_ms
        self.setObjectName("adPopup")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setFixedSize(350, 310)
        self.setStyleSheet(
            f"QFrame#adPopup {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:1, "
            f"stop:0 {promo.dark_a}, stop:1 {promo.dark_b}); "
            f"border: 3px solid {promo.accent}; border-radius: 17px; }}"
            f"QLabel {{ background: transparent; border: none; }}"
            f"QProgressBar {{ background: #130F27; border: 1px solid {promo.accent}; border-radius: 4px; }}"
            f"QProgressBar::chunk {{ background: {promo.accent}; border-radius: 3px; }}"
            f"QPushButton#adCloseButton {{ background: #1B1536; color: #FFFFFF; "
            f"border: 1px solid {promo.accent}; border-radius: 6px; font-size: 16pt; padding: 0; }}"
        )
        self._clock = QElapsedTimer()
        self._clock.start()
        self._expired = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 13, 16, 13)
        layout.setSpacing(7)
        top = QLabel("IKLAN DUMMY  •  PARODI", self)
        top.setStyleSheet(f"color: {promo.accent}; font-size: 8pt; font-weight: 700; letter-spacing: 1px; background: transparent;")
        layout.addWidget(top)

        feature = QHBoxLayout()
        feature.setSpacing(10)
        feature.addWidget(PromoArtwork(promo, self))
        title_col = QVBoxLayout()
        title_col.setSpacing(4)
        title = QLabel(promo.name.upper(), self)
        title.setFont(QFont("Impact", 23))
        title.setWordWrap(True)
        title.setStyleSheet(f"color: {promo.accent}; background: transparent; font-family: Impact; font-size: 23pt;")
        glow = QGraphicsDropShadowEffect(title)
        glow.setBlurRadius(19)
        glow.setOffset(0, 0)
        glow.setColor(QColor(promo.accent))
        title.setGraphicsEffect(glow)
        title_col.addWidget(title)
        badge = QLabel(promo.badge, self)
        badge.setStyleSheet(f"color: #FFFFFF; background: {promo.dark_b}; border: 1px solid {promo.accent}; border-radius: 5px; padding: 4px 6px; font-size: 7.5pt; font-weight: 700;")
        title_col.addWidget(badge)
        title_col.addStretch(1)
        feature.addLayout(title_col, 1)
        layout.addLayout(feature)

        subtitle = QLabel(promo.tagline, self)
        subtitle.setWordWrap(True)
        subtitle.setStyleSheet("color: #FFF5E9; font-size: 10pt; background: transparent;")
        layout.addWidget(subtitle)
        fake_button = QLabel("BONUS PALSU, TOMBOL TIDAK KE MANA-MANA", self)
        fake_button.setAlignment(Qt.AlignmentFlag.AlignCenter)
        fake_button.setFont(QFont("Impact", 11))
        fake_button.setStyleSheet(f"color: #151326; background: {promo.accent}; border-radius: 6px; padding: 7px 5px; font-family: Impact; font-size: 11pt;")
        layout.addWidget(fake_button)

        self.countdown = QLabel("Tutup dalam 5 detik agar iklan tidak bertambah", self)
        self.countdown.setStyleSheet("color: #E8E8FF; font-size: 8pt; background: transparent;")
        layout.addWidget(self.countdown)
        self.progress = QProgressBar(self)
        self.progress.setRange(0, 100)
        self.progress.setValue(100)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(8)
        layout.addWidget(self.progress)
        note = QLabel("TANPA TARUHAN  •  TANPA UANG  •  CUMA CONTOH", self)
        note.setAlignment(Qt.AlignmentFlag.AlignCenter)
        note.setStyleSheet("color: #DFD7EA; font-size: 7pt; background: transparent;")
        layout.addWidget(note)

        self.close_button = DodgeCloseButton(self)
        self.close_button.move(298, 9)
        self.close_button.clicked.connect(self._try_close)
        self.close_button.raise_()

        self._tick_timer = QTimer(self)
        self._tick_timer.setInterval(100)
        self._tick_timer.timeout.connect(self._tick)
        self._tick_timer.start()

    def _tick(self) -> None:
        remaining = max(0, self.grace_ms - self._clock.elapsed())
        self.progress.setValue(round(100 * remaining / self.grace_ms))
        if remaining == 0 and not self._expired:
            self._expired = True
            self._tick_timer.stop()
            self.countdown.setText("Terlambat! Iklan baru datang 5 detik lagi.")
            self.ignored.emit()

    def _try_close(self) -> None:
        if self.close_button.dodges >= 3:
            self.close()

    def closeEvent(self, event) -> None:  # noqa: N802
        self._tick_timer.stop()
        self.closed.emit(self)
        super().closeEvent(event)

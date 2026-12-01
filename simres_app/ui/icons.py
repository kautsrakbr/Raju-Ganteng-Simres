"""Crisp geometric monoline vector icons drawn via QPainter (zero external icon dependencies)."""
from __future__ import annotations

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap


def make_icon(name: str, color: str = "#A4A4AE", size: int = 18) -> QIcon:
    """Render a crisp monoline icon onto a high-DPI QPixmap."""
    scale = 2
    px = QPixmap(size * scale, size * scale)
    px.fill(Qt.GlobalColor.transparent)
    px.setDevicePixelRatio(scale)

    p = QPainter(px)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    pen = QPen(QColor(color), 1.45, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)

    s = float(size)
    m = 2.5

    if name == "overview":
        p.drawRect(QRectF(m, m, 5.5, 5.5))
        p.drawRect(QRectF(m + 7.5, m, 5.5, 5.5))
        p.drawRect(QRectF(m, m + 7.5, 5.5, 5.5))
        p.drawRect(QRectF(m + 7.5, m + 7.5, 5.5, 5.5))
    elif name == "grid":
        p.drawRect(QRectF(m, m, s - 2 * m, s - 2 * m))
        step = (s - 2 * m) / 3.0
        for i in (1, 2):
            p.drawLine(QPointF(m + i * step, m), QPointF(m + i * step, s - m))
            p.drawLine(QPointF(m, m + i * step), QPointF(s - m, m + i * step))
    elif name == "pvt":
        path = QPainterPath()
        path.moveTo(s / 2, m)
        path.cubicTo(s - m, s * 0.52, s - m, s - m, s / 2, s - m)
        path.cubicTo(m, s - m, m, s * 0.52, s / 2, m)
        p.drawPath(path)
    elif name == "rock":
        # Two crossing curves (relative permeability)
        p.drawLine(QPointF(m, s - m), QPointF(s - m, s - m))
        p.drawLine(QPointF(m, m), QPointF(m, s - m))
        c1 = QPainterPath()
        c1.moveTo(m + 1, s - m - 1)
        c1.quadTo(s * 0.55, s - m - 1, s - m - 1, m + 2)
        p.drawPath(c1)
        c2 = QPainterPath()
        c2.moveTo(m + 1, m + 2)
        c2.quadTo(s * 0.45, s - m - 1, s - m - 1, s - m - 1)
        p.drawPath(c2)
    elif name == "cube3d":
        cx, cy = s / 2, s / 2
        r = s * 0.36
        top = QPointF(cx, cy - r)
        tr = QPointF(cx + r * 0.9, cy - r * 0.45)
        br = QPointF(cx + r * 0.9, cy + r * 0.45)
        bot = QPointF(cx, cy + r)
        bl = QPointF(cx - r * 0.9, cy + r * 0.45)
        tl = QPointF(cx - r * 0.9, cy - r * 0.45)
        p.drawPolygon([top, tr, br, bot, bl, tl])
        p.drawLine(tl, QPointF(cx, cy))
        p.drawLine(tr, QPointF(cx, cy))
        p.drawLine(QPointF(cx, cy), bot)
    elif name == "solver":
        # Sliders / numeric controls
        for y, xdot in ((4.5, 11.5), (9.0, 6.5), (13.5, 12.5)):
            p.drawLine(QPointF(m, y), QPointF(s - m, y))
            p.setBrush(QColor(color))
            p.drawEllipse(QPointF(xdot, y), 1.8, 1.8)
            p.setBrush(Qt.BrushStyle.NoBrush)
    elif name == "run":
        path = QPainterPath()
        path.moveTo(5.0, 3.5)
        path.lineTo(14.5, 9.0)
        path.lineTo(5.0, 14.5)
        path.closeSubpath()
        p.drawPath(path)
    elif name == "results":
        p.drawLine(QPointF(m, s - m), QPointF(s - m, s - m))
        p.drawLine(QPointF(m, m), QPointF(m, s - m))
        pts = [QPointF(4.5, 12.5), QPointF(7.5, 8.5), QPointF(10.5, 10.2), QPointF(14.5, 4.5)]
        for a, b in zip(pts, pts[1:]):
            p.drawLine(a, b)
    elif name == "validate":
        p.drawRect(QRectF(m, m, s - 2 * m, s - 2 * m))
        p.drawLine(QPointF(5.5, 9.3), QPointF(8.0, 11.8))
        p.drawLine(QPointF(8.0, 11.8), QPointF(12.8, 6.2))
    elif name == "guide":
        p.drawRect(QRectF(3.5, 2.5, 11.0, 13.0))
        p.drawLine(QPointF(6.2, 6.2), QPointF(11.8, 6.2))
        p.drawLine(QPointF(6.2, 9.2), QPointF(11.8, 9.2))
        p.drawLine(QPointF(6.2, 12.2), QPointF(9.8, 12.2))
    elif name == "new":
        p.drawLine(QPointF(s / 2, m + 1), QPointF(s / 2, s - m - 1))
        p.drawLine(QPointF(m + 1, s / 2), QPointF(s - m - 1, s / 2))
    elif name == "open":
        path = QPainterPath()
        path.moveTo(2.5, 5.0)
        path.lineTo(7.2, 5.0)
        path.lineTo(8.8, 6.8)
        path.lineTo(15.5, 6.8)
        path.lineTo(15.5, 14.2)
        path.lineTo(2.5, 14.2)
        path.closeSubpath()
        p.drawPath(path)
    elif name == "save":
        p.drawRect(QRectF(3.0, 3.0, 12.0, 12.0))
        p.drawRect(QRectF(5.8, 3.0, 6.4, 4.2))
        p.drawRect(QRectF(5.5, 10.0, 7.0, 5.0))
    else:
        p.drawEllipse(QRectF(m, m, s - 2 * m, s - 2 * m))

    p.end()
    return QIcon(px)

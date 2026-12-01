"""Launch entry point for SIMRES (PyQt6 3-Phase Black-Oil Reservoir Simulator)."""
from __future__ import annotations

import sys

from PyQt6.QtWidgets import QApplication

from simres_app.ui.main_window import MainWindow
from simres_app.ui.theme import build_palette, build_stylesheet, init_typography


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("SIMRES")
    app.setOrganizationName("TM6110")
    app.setStyle("Fusion")

    init_typography(app)
    app.setPalette(build_palette())
    app.setStyleSheet(build_stylesheet())

    win = MainWindow()
    win.show()
    win.raise_()
    win.activateWindow()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())

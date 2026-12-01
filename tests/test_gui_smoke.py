"""Headless PyQt6 GUI smoke & 50x50 3D rendering benchmark test."""
from __future__ import annotations

import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication

from simres_app.core.models import ProjectConfig, make_preset_50x50
from simres_app.core.solver import run_simulation
from simres_app.ui.main_window import MainWindow
from simres_app.ui.theme import build_palette, build_stylesheet, init_typography


class TestSimresGUI(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication(sys.argv)
        cls.app.setStyle("Fusion")
        cls.ui_font, cls.mono_font = init_typography(cls.app)
        cls.app.setPalette(build_palette())
        cls.app.setStyleSheet(build_stylesheet())

    def test_all_pages_and_50x50_3d_render(self) -> None:
        win = MainWindow()
        win.resize(1360, 820)
        win.show()
        self.app.processEvents()

        # Cycle through every rail page
        for key in ("overview", "grid", "pvt", "rock", "wells", "solver", "run", "results", "validation", "guide"):
            win._switch_page(key)
            self.app.processEvents()

        # Test rail collapse / expand
        win._toggle_rail()
        self.app.processEvents()
        win._toggle_rail()
        self.app.processEvents()

        # Test loading original PRD JSON directly
        prd_json = Path("Simulator_Baru/Simulator_Baru/data/input.json")
        if prd_json.exists():
            cfg_prd = ProjectConfig.load_json(prd_json)
            self.assertEqual(cfg_prd.grid.nx, 5)
            self.assertEqual(cfg_prd.wells[0].qo_stb_day, -300.0)

        # Test 50x50 preset + simulation + 3D rendering frame time
        win._load_preset("50x50")
        self.app.processEvents()
        res_nr = run_simulation(win.project, method_override="newton_raphson", compute_jacobian_diag=True)
        res_qn = run_simulation(win.project, method_override="quasi_newton", compute_jacobian_diag=False)
        win._on_simulation_finished(res_nr, res_qn)

        # Switch to results and render 50x50 in 3D Box, 3D Relief, and 2D Plan
        win._switch_page("results")
        self.app.processEvents()

        t0 = time.perf_counter()
        for mode in ("3d_box", "3d_relief", "2d_plan"):
            win.results_page._set_view_mode(mode)
            pix = win.results_page.viewer.grab()
            self.assertFalse(pix.isNull())
        render_ms = (time.perf_counter() - t0) * 1000.0 / 3.0
        print(f"50x50 3D/2D average render time: {render_ms:.1f} ms | UI font: {self.ui_font} | Mono: {self.mono_font}")

        # Open validation tabs (MBE, Newton, Jacobian 7500x7500, Comparison, Benchmarks)
        win._switch_page("validation")
        for idx in range(win.validation_page.tabs.count()):
            win.validation_page.tabs.setCurrentIndex(idx)
            self.app.processEvents()
        win.validation_page._run_benchmarks()
        self.app.processEvents()

        # Test save/load roundtrip
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "case_50x50.json"
            win.project.save_json(p)
            loaded = ProjectConfig.load_json(p)
            self.assertEqual(loaded.grid.nx, 50)
            self.assertEqual(loaded.grid.ny, 50)
            self.assertEqual(len(loaded.wells), 3)

        win.close()


if __name__ == "__main__":
    unittest.main()

"""Results Page: 3D/2D Animated Field Explorer (50x50 Smooth) & Production Forecast."""
from __future__ import annotations

import csv
from pathlib import Path
from typing import List, Optional

import numpy as np
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QSlider,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from simres_app.core.models import ProjectConfig
from simres_app.core.solver import SimulationResult
from simres_app.ui.theme import (
    BG_RAIL,
    BORDER_SUBTLE,
    COLOR_GAS,
    COLOR_OIL,
    COLOR_PRESSURE,
    COLOR_SUCCESS,
    COLOR_WARNING,
    COLOR_WATER,
    TEXT_MUTED,
    TEXT_PRIMARY,
    mono_font,
)
from simres_app.ui.widgets.grid_viewer_3d import ReservoirGrid3DWidget
from simres_app.ui.widgets.primitives import MetricStrip, PageHeader, SectionPanel, guard_wheel, make_form_label
from simres_app.ui.widgets.scientific_plot import ScientificChart, SeriesSpec


class ResultsPage(QWidget):
    """3D/2D reservoir map playback with block history + well production & cumulative forecast."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._cfg: Optional[ProjectConfig] = None
        self._res: Optional[SimulationResult] = None
        self._selected_ij: tuple[int, int] = (1, 1)
        self._play_progress: float = 0.0  # continuous index in [0, n_states - 1]
        self._var_ranges: dict[str, tuple[float, float]] = {}

        self._play_timer = QTimer(self)
        self._play_timer.setInterval(40)  # 25 fps smooth playback interpolation
        self._play_timer.timeout.connect(self._on_play_tick)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.header = PageHeader(
            "Results, 3D Field Map & Forecast",
            "Distribusi tekanan & saturasi 3D/2D sepanjang waktu (skala terkunci & interpolasi animasi halus) serta profil produksi sumur.",
        )
        self.btn_export = QPushButton("Export History CSV")
        self.btn_export.setEnabled(False)
        self.btn_export.clicked.connect(self._export_csv)
        self.header.add_action_widget(self.btn_export)
        root.addWidget(self.header)

        body = QVBoxLayout()
        body.setContentsMargins(20, 12, 20, 14)
        body.setSpacing(10)

        self.strip = MetricStrip([
            ("ooip", "INITIAL OOIP", "STB"),
            ("np", "CUMULATIVE OIL Np", "STB produced"),
            ("p_end", "FINAL WELL P", "psia"),
            ("dp_max", "MAX DRAWDOWN", "psi at final t"),
            ("mbe", "OIL MBE ERROR", "rel. error"),
        ])
        body.addWidget(self.strip)

        self.tabs = QTabWidget()

        # ── Tab 1: 3D / 2D Field Map Explorer ──────────────────────────────────
        map_tab = QWidget()
        ml = QVBoxLayout(map_tab)
        ml.setContentsMargins(10, 10, 10, 10)
        ml.setSpacing(10)

        # Toolbar row
        ctrl = QHBoxLayout()
        ctrl.setSpacing(8)
        ctrl.addWidget(make_form_label("Variable:"))
        self.cb_var = QComboBox()
        self.cb_var.addItem("Absolute Pressure p (psia)", "p")
        self.cb_var.addItem("Pressure Drop dp (psi)", "dp")
        self.cb_var.addItem("Oil Saturation So (frac)", "so")
        self.cb_var.addItem("Water Saturation Sw (frac)", "sw")
        self.cb_var.addItem("Gas Saturation Sg (frac)", "sg")
        guard_wheel(self.cb_var)
        self.cb_var.currentIndexChanged.connect(self._render_current_frame)
        ctrl.addWidget(self.cb_var)

        self.btn_3d_box = QPushButton("3D Box")
        self.btn_3d_rel = QPushButton("3D Relief")
        self.btn_2d_map = QPushButton("2D Map")
        for b, mode in ((self.btn_3d_box, "3d_box"), (self.btn_3d_rel, "3d_relief"), (self.btn_2d_map, "2d_plan")):
            b.setCheckable(True)
            b.setProperty("variant", "segment")
            b.clicked.connect(lambda _=False, m=mode: self._set_view_mode(m))
            ctrl.addWidget(b)
        self.btn_3d_box.setChecked(True)

        self.chk_contrast = QCheckBox("Auto-Contrast (Current Time)")
        self.chk_contrast.toggled.connect(self._render_current_frame)
        self.chk_grid = QCheckBox("Gridlines")
        self.chk_grid.setChecked(True)
        self.chk_grid.toggled.connect(lambda v: self.viewer.set_show_gridlines(v))
        btn_reset = QPushButton("Reset Cam")
        btn_reset.clicked.connect(lambda: self.viewer.reset_camera())

        ctrl.addWidget(self.chk_contrast)
        ctrl.addWidget(self.chk_grid)
        ctrl.addStretch(1)
        ctrl.addWidget(btn_reset)
        ml.addLayout(ctrl)

        # Playback bar
        play_row = QHBoxLayout()
        play_row.setSpacing(10)
        self.btn_play = QPushButton("Play")
        self.btn_play.setProperty("variant", "primary")
        self.btn_play.setFixedWidth(74)
        self.btn_play.clicked.connect(self._toggle_play)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, 0)
        self.slider.valueChanged.connect(self._on_slider_changed)
        self.lbl_time = QLabel("t = 0.000 / 0.000 d  [Snapshot 0/0]")
        self.lbl_time.setFont(mono_font(8.8, bold=True))
        self.lbl_time.setStyleSheet(f"color: {TEXT_PRIMARY}; background: transparent;")
        self.lbl_time.setMinimumWidth(260)
        play_row.addWidget(self.btn_play)
        play_row.addWidget(self.slider, 1)
        play_row.addWidget(self.lbl_time)
        ml.addLayout(play_row)

        # Map + Block History Splitter
        msplit = QSplitter(Qt.Orientation.Horizontal)
        self.viewer = ReservoirGrid3DWidget()
        self.viewer.cellClicked.connect(self._on_cell_clicked)
        msplit.addWidget(self.viewer)

        right_w = QWidget()
        rl = QVBoxLayout(right_w)
        rl.setContentsMargins(8, 0, 0, 0)
        rl.setSpacing(8)
        self.lbl_block = QLabel("Klik blok pada peta 3D/2D untuk memeriksa riwayat tekanan dan saturasi.")
        self.lbl_block.setFont(mono_font(8.5))
        self.lbl_block.setStyleSheet(f"color: {TEXT_PRIMARY}; background: {BG_RAIL}; border: 1px solid {BORDER_SUBTLE}; border-radius: 8px; padding: 8px 10px;")
        self.lbl_block.setWordWrap(True)
        rl.addWidget(self.lbl_block)

        self.chart_blk_p = ScientificChart("Selected Block Pressure History", "Time (days)", "Pressure (psia)")
        self.chart_blk_s = ScientificChart("Selected Block Saturations", "Time (days)", "Saturation (frac)")
        rl.addWidget(self.chart_blk_p, 1)
        rl.addWidget(self.chart_blk_s, 1)
        msplit.addWidget(right_w)
        msplit.setSizes([720, 440])
        ml.addWidget(msplit, 1)

        self.tabs.addTab(map_tab, "3D / 2D Field Map")

        # ── Tab 2: Production & Forecast ───────────────────────────────────────
        prod_tab = QWidget()
        pl = QVBoxLayout(prod_tab)
        pl.setContentsMargins(10, 10, 10, 10)
        pl.setSpacing(10)

        pcharts = QHBoxLayout()
        pcharts.setSpacing(10)
        self.chart_pwell = ScientificChart("Well Block Pressure vs Time", "Time (days)", "P_well (psia)")
        self.chart_cum = ScientificChart("Cumulative Oil Production (Np)", "Time (days)", "Cumulative Oil (STB)")
        self.chart_rates = ScientificChart("Net Oil & Water Rate", "Time (days)", "Rate (STB/day)")
        pcharts.addWidget(self.chart_pwell, 1)
        pcharts.addWidget(self.chart_cum, 1)
        pcharts.addWidget(self.chart_rates, 1)
        pl.addLayout(pcharts, 1)

        self.prod_table = QTableWidget(0, 9)
        self.prod_table.setHorizontalHeaderLabels([
            "Step", "t (day)", "dt (day)", "P_well (psia)", "qo (STB/d)",
            "qw (STB/d)", "qg (scf/d)", "Cum Oil (STB)", "Newton Iters",
        ])
        self.prod_table.verticalHeader().setVisible(False)
        self.prod_table.setAlternatingRowColors(True)
        self.prod_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.prod_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        pl.addWidget(self.prod_table, 1)

        self.tabs.addTab(prod_tab, "Production && Forecast")

        body.addWidget(self.tabs, 1)
        root.addLayout(body, 1)

    def _set_view_mode(self, mode: str) -> None:
        self.btn_3d_box.setChecked(mode == "3d_box")
        self.btn_3d_rel.setChecked(mode == "3d_relief")
        self.btn_2d_map.setChecked(mode == "2d_plan")
        self.viewer.set_view_mode(mode)

    def set_project(self, cfg: ProjectConfig) -> None:
        self._cfg = cfg
        self.viewer.set_grid_geometry(cfg.grid.nx, cfg.grid.ny, cfg.grid.dx_ft, cfg.grid.dy_ft, cfg.grid.h_ft)
        self.viewer.set_wells(cfg.wells)

    def set_result(self, res: Optional[SimulationResult], cfg: ProjectConfig) -> None:
        self._play_timer.stop()
        self.btn_play.setText("Play")
        self._cfg = cfg
        self._res = res
        self.btn_export.setEnabled(res is not None and len(res.diterima) > 0)

        if res is None or not res.states:
            self.slider.setRange(0, 0)
            self.viewer.set_field(None)
            return

        # Precompute fixed global ranges across the entire run (PRD Requirement)
        p0 = res.states[0][1][0::3]
        p_all = np.array([s[1][0::3] for s in res.states])
        dp_all = p0[None, :] - p_all
        sw_all = np.array([s[1][1::3] for s in res.states])
        sg_all = np.array([s[1][2::3] for s in res.states])
        so_all = 1.0 - sw_all - sg_all

        self._var_ranges = {
            "p": (float(np.min(p_all)), float(np.max(p_all))),
            "dp": (float(np.min(dp_all)), float(np.max(dp_all))),
            "so": (float(np.min(so_all)), float(np.max(so_all))),
            "sw": (float(np.min(sw_all)), float(np.max(sw_all))),
            "sg": (float(np.min(sg_all)), float(np.max(sg_all))),
        }

        # Summary KPI strip
        ooip = res.neraca_kumulatif["o"]["inventori_awal"]
        mbe_o = res.neraca_kumulatif["o"]["galat_relatif"]
        cum_o = float(res.diterima[-1]["prod_kum_o"]) if res.diterima else 0.0
        p_end = float(res.diterima[-1]["p_sumur"]) if res.diterima else float(p0[0])
        dp_max = float(np.max(dp_all[-1]))
        self.strip.set_metric("ooip", f"{ooip:,.1f}", "STB initial", COLOR_OIL)
        self.strip.set_metric("np", f"{cum_o:,.1f}", f"{100.0 * cum_o / max(ooip, 1.0):.2f}% RF", COLOR_OIL)
        self.strip.set_metric("p_end", f"{p_end:.2f}", f"t = {res.t_terakhir:.2f} d", COLOR_PRESSURE)
        self.strip.set_metric("dp_max", f"{dp_max:.2f}", "psi max drop", COLOR_GAS)
        self.strip.set_metric("mbe", f"{mbe_o:.2e}", "oil mass balance", COLOR_SUCCESS if mbe_o < 1e-6 else COLOR_WARNING)

        # Configure viewer & default selected block (well block)
        wb = res.residual_obj.monitor_well_block
        self._selected_ij = res.grid.ij_dari_indeks(wb)
        self.viewer.set_grid_geometry(res.grid.nx, res.grid.ny, res.grid.dx_ft, res.grid.dy_ft, res.grid.h_ft)
        self.viewer.set_wells(cfg.wells)
        self.viewer.set_selected_cell(*self._selected_ij)

        # Set slider to final state by default so pressure drawdown is immediately visible!
        n_s = len(res.states) - 1
        self.slider.blockSignals(True)
        self.slider.setRange(0, n_s)
        self.slider.setValue(n_s)
        self.slider.blockSignals(False)
        self._play_progress = float(n_s)

        self._render_current_frame()
        self._populate_production_tab()

    def _toggle_play(self) -> None:
        if self._res is None or len(self._res.states) < 2:
            return
        if self._play_timer.isActive():
            self._play_timer.stop()
            self.btn_play.setText("Play")
        else:
            if self._play_progress >= len(self._res.states) - 1 - 1e-6:
                self._play_progress = 0.0
            self.btn_play.setText("Pause")
            self._play_timer.start()

    def _on_play_tick(self) -> None:
        if self._res is None:
            self._play_timer.stop()
            return
        n_max = len(self._res.states) - 1
        self._play_progress += 0.14
        if self._play_progress >= n_max:
            self._play_progress = float(n_max)
            self._play_timer.stop()
            self.btn_play.setText("Play")
        self.slider.blockSignals(True)
        self.slider.setValue(int(round(self._play_progress)))
        self.slider.blockSignals(False)
        self._render_interpolated_frame(self._play_progress)

    def _on_slider_changed(self, val: int) -> None:
        if self._play_timer.isActive():
            self._play_timer.stop()
            self.btn_play.setText("Play")
        self._play_progress = float(val)
        self._render_interpolated_frame(self._play_progress)

    def _on_cell_clicked(self, i: int, j: int) -> None:
        self._selected_ij = (i, j)
        self._update_block_history()

    def _render_current_frame(self) -> None:
        self._render_interpolated_frame(self._play_progress)

    def _render_interpolated_frame(self, prog: float) -> None:
        if self._res is None or not self._res.states:
            return
        n_max = len(self._res.states) - 1
        prog = max(0.0, min(float(n_max), prog))
        i0 = int(np.floor(prog))
        i1 = min(n_max, i0 + 1)
        frac = prog - i0

        t0, x0 = self._res.states[i0]
        t1, x1 = self._res.states[i1]
        t_cur = t0 + frac * (t1 - t0)
        x_cur = x0 if frac < 1e-9 else (x0 + frac * (x1 - x0))
        x_init = self._res.states[0][1]

        var_key = str(self.cb_var.currentData())
        p = x_cur[0::3]
        sw = x_cur[1::3]
        sg = x_cur[2::3]
        so = 1.0 - sw - sg
        dp = x_init[0::3] - p

        meta = {
            "p": (p, "Pressure", "psia", "rainbow"),
            "dp": (dp, "Pressure Drop", "psi", "rainbow"),
            "so": (so, "Oil Sat So", "frac", "rainbow"),
            "sw": (sw, "Water Sat Sw", "frac", "rainbow"),
            "sg": (sg, "Gas Sat Sg", "frac", "rainbow"),
        }
        arr, label, unit, cmap = meta[var_key]
        ny, nx = self._res.grid.ny, self._res.grid.nx
        if self.chk_contrast.isChecked():
            vmin, vmax = float(np.min(arr)), float(np.max(arr))
        else:
            vmin, vmax = self._var_ranges.get(var_key, (float(np.min(arr)), float(np.max(arr))))

        self.viewer.set_field(arr.reshape(ny, nx), vmin=vmin, vmax=vmax, label=label, unit=unit, cmap=cmap)

        interp_tag = " [interp]" if (0.01 < frac < 0.99) else f" [snap {i0}/{n_max}]"
        self.lbl_time.setText(f"t = {t_cur:6.3f} / {self._res.t_terakhir:g} d{interp_tag}")
        self._update_block_history(t_cursor=t_cur, x_cur=x_cur)

    def _update_block_history(self, t_cursor: Optional[float] = None, x_cur: Optional[np.ndarray] = None) -> None:
        if self._res is None or not self._res.states:
            return
        si, sj = self._selected_ij
        b = self._res.grid.indeks(si, sj)
        ts = np.array([s[0] for s in self._res.states], dtype=float)
        ps = np.array([s[1][3 * b] for s in self._res.states], dtype=float)
        sws = np.array([s[1][3 * b + 1] for s in self._res.states], dtype=float)
        sgs = np.array([s[1][3 * b + 2] for s in self._res.states], dtype=float)
        sos = 1.0 - sws - sgs

        if x_cur is None:
            idx = int(round(self._play_progress))
            t_cursor, x_cur = self._res.states[min(idx, len(self._res.states) - 1)]

        p_now = float(x_cur[3 * b])
        sw_now = float(x_cur[3 * b + 1])
        sg_now = float(x_cur[3 * b + 2])
        so_now = 1.0 - sw_now - sg_now
        p_init = float(ps[0])

        self.lbl_block.setText(
            f"Block #{b + 1} (i={si}, j={sj}) at t = {t_cursor:.3f} d\n"
            f"p_init = {p_init:.2f} psia  ->  p_now = {p_now:.2f} psia  (dp = {p_init - p_now:.2f} psi)\n"
            f"So = {so_now:.4f}   |   Sw = {sw_now:.4f}   |   Sg = {sg_now:.4f}"
        )
        self.chart_blk_p.set_series([SeriesSpec("p (psia)", ts, ps, COLOR_PRESSURE)])
        self.chart_blk_p.set_cursor_x(t_cursor)
        self.chart_blk_s.set_series([
            SeriesSpec("So", ts, sos, COLOR_OIL),
            SeriesSpec("Sw", ts, sws, COLOR_WATER),
            SeriesSpec("Sg", ts, sgs, COLOR_GAS),
        ])
        self.chart_blk_s.set_cursor_x(t_cursor)

    def _populate_production_tab(self) -> None:
        if self._res is None:
            return
        acc = self._res.diterima
        ts = np.array([0.0] + [float(r["t_akhir_step"]) for r in acc])
        p0 = float(self._res.states[0][1][3 * self._res.residual_obj.monitor_well_block])
        pw = np.array([p0] + [float(r["p_sumur"]) for r in acc])
        cum_o = np.array([0.0] + [float(r["prod_kum_o"]) for r in acc])
        t_step = np.array([float(r["t_akhir_step"]) for r in acc])
        qo = np.array([-float(r["q_o"]) for r in acc])  # positive = production rate
        qw = np.array([float(r["q_w"]) for r in acc])

        self.chart_pwell.set_series([SeriesSpec("P_well (psia)", ts, pw, COLOR_PRESSURE)])
        self.chart_cum.set_series([SeriesSpec("Cum Oil (STB)", ts, cum_o, COLOR_OIL)])
        self.chart_rates.set_series([
            SeriesSpec("Oil Prod (-qo)", t_step, qo, COLOR_OIL),
            SeriesSpec("Net Water (qw)", t_step, qw, COLOR_WATER),
        ])

        self.prod_table.setRowCount(len(acc))
        for i, r in enumerate(acc):
            vals = [
                str(r["no"]),
                f"{float(r['t_akhir_step']):.4f}",
                f"{float(r['dt']):.4f}",
                f"{float(r['p_sumur']):.2f}",
                f"{float(r['q_o']):.2f}",
                f"{float(r['q_w']):.2f}",
                f"{float(r['q_g']):.2f}",
                f"{float(r['prod_kum_o']):.2f}",
                str(r["iterasi"]),
            ]
            for c, txt in enumerate(vals):
                self.prod_table.setItem(i, c, QTableWidgetItem(txt))

    def _export_csv(self) -> None:
        if self._res is None:
            return
        fp, _ = QFileDialog.getSaveFileName(self, "Export Production History CSV", "simres_history.csv", "CSV Files (*.csv)")
        if not fp:
            return
        cols = ["no", "t_awal", "dt", "t_akhir_step", "status", "alasan", "iterasi", "p_sumur", "q_o", "q_w", "q_g", "prod_kum_o", "e_o", "e_w", "e_g"]
        try:
            with Path(fp).open("w", encoding="utf-8", newline="") as f:
                w = csv.writer(f)
                w.writerow(cols)
                for r in self._res.langkah:
                    w.writerow([r.get(c, "") for c in cols])
        except Exception as exc:
            QMessageBox.warning(self, "Export CSV", f"Gagal mengekspor: {exc}")

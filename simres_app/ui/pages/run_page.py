"""Simulation Execution Page with QThread Non-Blocking Worker, Live Log, and Live Convergence Charts."""
from __future__ import annotations

import copy
from typing import Dict, List, Optional

import numpy as np
from PyQt6.QtCore import QObject, Qt, QThread, pyqtSignal
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from simres_app.core.models import ProjectConfig, validate_project_config
from simres_app.core.solver import SimulationResult, run_simulation
from simres_app.ui.theme import (
    COLOR_INFO,
    COLOR_ERROR,
    COLOR_OIL,
    COLOR_PRESSURE,
    COLOR_SUCCESS,
    COLOR_WARNING,
    mono_font,
)
from simres_app.ui.widgets.primitives import MetricStrip, PageHeader, SectionPanel, StatusPill
from simres_app.ui.widgets.scientific_plot import ScientificChart, SeriesSpec


class SimulationWorker(QObject):
    """Background simulation worker executing inside a QThread."""

    progress = pyqtSignal(float, str, object)  # pct, message, step_record_or_None
    finished = pyqtSignal(object, object)      # primary_result, comparison_result_or_None
    failed = pyqtSignal(str)

    def __init__(self, cfg: ProjectConfig, run_both_methods: bool = False) -> None:
        super().__init__()
        self._cfg = copy.deepcopy(cfg)
        self._run_both = run_both_methods
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True

    def run(self) -> None:
        try:
            if not self._run_both:
                res = run_simulation(
                    self._cfg,
                    compute_jacobian_diag=True,
                    progress_cb=lambda pct, msg, rec: self.progress.emit(pct, msg, rec),
                    cancel_check=lambda: self._cancelled,
                )
                self.finished.emit(res, None)
            else:
                self.progress.emit(0.0, "=== [1/2] Running Full Newton-Raphson ===", None)
                res_nr = run_simulation(
                    self._cfg,
                    method_override="newton_raphson",
                    compute_jacobian_diag=True,
                    progress_cb=lambda pct, msg, rec: self.progress.emit(pct * 0.5, msg, rec),
                    cancel_check=lambda: self._cancelled,
                )
                if self._cancelled:
                    self.finished.emit(res_nr, None)
                    return
                self.progress.emit(50.0, "=== [2/2] Running Quasi-Newton (LU Reuse) ===", None)
                res_qn = run_simulation(
                    self._cfg,
                    method_override="quasi_newton",
                    compute_jacobian_diag=False,
                    progress_cb=lambda pct, msg, rec: self.progress.emit(50.0 + pct * 0.5, msg, None),
                    cancel_check=lambda: self._cancelled,
                )
                primary = res_nr if self._cfg.numerics.nonlinear_method == "newton_raphson" else res_qn
                other = res_qn if primary is res_nr else res_nr
                self.finished.emit(primary, other)
        except Exception as exc:
            self.failed.emit(str(exc))


class RunPage(QWidget):
    """Execute simulation, monitor live progress/residuals, and jump to results."""

    simulationFinished = pyqtSignal(object, object)  # primary SimulationResult, secondary SimulationResult | None
    viewResultsRequested = pyqtSignal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._cfg: Optional[ProjectConfig] = None
        self._thread: Optional[QThread] = None
        self._worker: Optional[SimulationWorker] = None
        self._live_t: List[float] = []
        self._live_p: List[float] = []
        self._live_step: List[float] = []
        self._live_res: List[float] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.header = PageHeader(
            "Simulation Run",
            "Eksekusi solver fully implicit di background thread dengan pemantauan tekanan sumur & residual secara langsung.",
        )
        self.status_pill = StatusPill("IDLE", "neutral")
        self.btn_run = QPushButton("Run Simulation")
        self.btn_run.setProperty("variant", "primary")
        self.btn_run_both = QPushButton("Run && Compare NR vs QN")
        self.btn_cancel = QPushButton("Cancel")
        self.btn_cancel.setProperty("variant", "danger")
        self.btn_cancel.setEnabled(False)
        self.btn_view = QPushButton("Open Results 3D")
        self.btn_view.setEnabled(False)

        self.btn_run.clicked.connect(lambda: self._start_run(False))
        self.btn_run_both.clicked.connect(lambda: self._start_run(True))
        self.btn_cancel.clicked.connect(self._cancel_run)
        self.btn_view.clicked.connect(self.viewResultsRequested.emit)

        for w in (self.status_pill, self.btn_run, self.btn_run_both, self.btn_cancel, self.btn_view):
            self.header.add_action_widget(w)
        root.addWidget(self.header)

        body = QVBoxLayout()
        body.setContentsMargins(24, 16, 24, 18)
        body.setSpacing(14)

        self.strip = MetricStrip([
            ("case", "ACTIVE CASE", "grid"),
            ("time", "SIM TIME", "days"),
            ("steps", "STEPS (ACC / REJ)", "Newton iters"),
            ("pwell", "WELL BLOCK P", "psia"),
            ("elapsed", "ELAPSED", "wall clock"),
        ])
        body.addWidget(self.strip)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 1000)
        self.progress_bar.setValue(0)
        self.progress_bar.setFormat("%p%")
        body.addWidget(self.progress_bar)

        # Live charts + console log splitter
        splitter = QSplitter(Qt.Orientation.Vertical)

        charts_w = QWidget()
        cl = QHBoxLayout(charts_w)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(12)
        self.chart_p = ScientificChart("Live Well Block Pressure", "Time (days)", "Pressure (psia)")
        self.chart_r = ScientificChart("Live Step Final Residual (log10)", "Accepted Step #", "max |r_hat|", log_y=True)
        cl.addWidget(self.chart_p, 1)
        cl.addWidget(self.chart_r, 1)
        splitter.addWidget(charts_w)

        log_panel = SectionPanel("Solver Execution Log", "Catatan konvergensi setiap time step, jumlah evaluasi Jacobian, dan status neraca massa.")
        self.log_box = QPlainTextEdit()
        self.log_box.setReadOnly(True)
        self.log_box.setFont(mono_font(8.5))
        log_panel.body.addWidget(self.log_box, 1)
        splitter.addWidget(log_panel)
        splitter.setSizes([320, 240])

        body.addWidget(splitter, 1)
        root.addLayout(body, 1)

    def set_project(self, cfg: ProjectConfig) -> None:
        self._cfg = cfg
        n_blk = cfg.grid.nx * cfg.grid.ny
        meth = "Full NR" if cfg.numerics.nonlinear_method == "newton_raphson" else "Quasi-NR"
        self.strip.set_metric("case", f"{cfg.grid.nx}x{cfg.grid.ny} ({meth})", f"{n_blk:,} blk | {3 * n_blk:,} eqs")
        errors = [e for e in validate_project_config(cfg) if e["level"] == "error"]
        if errors and self._thread is None:
            self.status_pill.set_tone(f"{len(errors)} INPUT ERR", "error")
        elif self._thread is None:
            self.status_pill.set_tone("READY", "ok")

    def _start_run(self, run_both: bool) -> None:
        if self._cfg is None or self._thread is not None:
            return
        errors = [e for e in validate_project_config(self._cfg) if e["level"] == "error"]
        if errors:
            self.log_box.clear()
            self.log_box.appendPlainText("Simulasi dibatalkan karena kesalahan validasi input:")
            for e in errors:
                self.log_box.appendPlainText(f"  [ERROR] {e['section']}: {e['message']}")
            self.status_pill.set_tone("VALIDATION ERR", "error")
            return

        self._live_t = [0.0]
        self._live_p = [self._cfg.initial.p0_psia]
        self._live_step = []
        self._live_res = []
        self.log_box.clear()
        self.progress_bar.setValue(0)
        self.chart_p.set_series([])
        self.chart_r.set_series([])

        self._set_running(True)
        self.status_pill.set_tone("RUNNING", "info")

        self._thread = QThread(self)
        self._worker = SimulationWorker(self._cfg, run_both_methods=run_both)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.progress.connect(self._on_progress)
        self._worker.finished.connect(self._on_finished)
        self._worker.failed.connect(self._on_failed)
        self._worker.finished.connect(self._thread.quit)
        self._worker.failed.connect(self._thread.quit)
        self._thread.finished.connect(self._cleanup_thread)
        self._thread.start()

    def _cancel_run(self) -> None:
        if self._worker is not None:
            self._worker.cancel()
            self.log_box.appendPlainText("Meminta pembatalan simulasi...")
            self.btn_cancel.setEnabled(False)

    def _set_running(self, running: bool) -> None:
        self.btn_run.setEnabled(not running)
        self.btn_run_both.setEnabled(not running)
        self.btn_cancel.setEnabled(running)

    def _on_progress(self, pct: float, msg: str, rec: Optional[Dict[str, object]]) -> None:
        self.progress_bar.setValue(int(max(0, min(1000, pct * 10))))
        if msg:
            self.log_box.appendPlainText(msg)
        if rec is not None and rec.get("status") == "diterima":
            t_v = float(rec["t_akhir_step"])
            p_v = float(rec["p_sumur"])
            r_v = max(float(rec["r_maks_akhir"]), 1e-16)
            self._live_t.append(t_v)
            self._live_p.append(p_v)
            self._live_step.append(float(len(self._live_step) + 1))
            self._live_res.append(r_v)

            self.strip.set_metric("time", f"{t_v:.3f} d", f"of {self._cfg.time.t_akhir_hari:g} d" if self._cfg else "")
            self.strip.set_metric("pwell", f"{p_v:.2f}", "psia", COLOR_PRESSURE)
            self.chart_p.set_series([
                SeriesSpec("P_well (psia)", np.array(self._live_t), np.array(self._live_p), COLOR_OIL)
            ])
            self.chart_r.set_series([
                SeriesSpec("max |r_hat|", np.array(self._live_step), np.array(self._live_res), COLOR_INFO, markers=True)
            ])

    def _on_finished(self, primary: SimulationResult, secondary: Optional[SimulationResult]) -> None:
        self._set_running(False)
        self.btn_view.setEnabled(len(primary.states) > 1)
        if primary.status == "selesai":
            self.status_pill.set_tone("CONVERGED", "ok")
        elif primary.status == "dibatalkan":
            self.status_pill.set_tone("CANCELLED", "warn")
        else:
            self.status_pill.set_tone("STOPPED DT_MIN", "error")

        self.strip.set_metric("time", f"{primary.t_terakhir:.3f} d", primary.status)
        self.strip.set_metric(
            "steps",
            f"{len(primary.diterima)} / {len(primary.ditolak)}",
            f"{primary.total_newton_iters} iters | {primary.total_jacobian_evals} J",
        )
        if primary.diterima:
            self.strip.set_metric("pwell", f"{float(primary.diterima[-1]['p_sumur']):.2f}", "psia final", COLOR_OIL)
        self.strip.set_metric("elapsed", f"{primary.elapsed_sec:.2f} s", primary.method_name, COLOR_SUCCESS)

        if secondary is not None:
            self.log_box.appendPlainText(
                f"\n[COMPARE] {primary.method_name}: {primary.elapsed_sec:.2f}s ({primary.total_newton_iters} iters, {primary.total_jacobian_evals} J) "
                f"vs {secondary.method_name}: {secondary.elapsed_sec:.2f}s ({secondary.total_newton_iters} iters, {secondary.total_jacobian_evals} J)"
            )

        self.simulationFinished.emit(primary, secondary)

    def _on_failed(self, err: str) -> None:
        self._set_running(False)
        self.status_pill.set_tone("ERROR", "error")
        self.log_box.appendPlainText(f"[FATAL ERROR] {err}")

    def _cleanup_thread(self) -> None:
        if self._worker is not None:
            self._worker.deleteLater()
            self._worker = None
        if self._thread is not None:
            self._thread.deleteLater()
            self._thread = None

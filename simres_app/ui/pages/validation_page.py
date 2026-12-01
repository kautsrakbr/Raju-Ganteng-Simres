"""Validation, Diagnostics, Jacobian Symmetry (B2), Newton Comparison, and Analytical Benchmarks (B1/IMPES)."""
from __future__ import annotations

from typing import Optional

import numpy as np
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from simres_app.core.benchmarks import run_impes_crosscheck, run_theis_thiem_benchmark
from simres_app.core.models import ProjectConfig
from simres_app.core.solver import SimulationResult
from simres_app.ui.theme import (
    COLOR_ERROR,
    COLOR_GAS,
    COLOR_OIL,
    COLOR_PRESSURE,
    COLOR_SUCCESS,
    COLOR_WATER,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    mono_font,
)
from simres_app.ui.widgets.primitives import MetricStrip, PageHeader, SectionPanel, guard_wheel, make_form_label
from simres_app.ui.widgets.scientific_plot import RasterHeatmapWidget, ScientificChart, SeriesSpec


class ValidationPage(QWidget):
    """Comprehensive verification suite matching all PRD TM6110 & SIMRES APP diagnostic features."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._cfg: Optional[ProjectConfig] = None
        self._primary: Optional[SimulationResult] = None
        self._secondary: Optional[SimulationResult] = None

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.header = PageHeader(
            "Validation, Diagnostics & Benchmarks",
            "Verifikasi neraca massa (M20), konvergensi Newton (M16/M17), struktur & simetri Jacobian (B2), komparasi metode, dan benchmark Theis/Thiem/IMPES.",
        )
        root.addWidget(self.header)

        self.tabs = QTabWidget()
        self.tabs.setContentsMargins(16, 12, 16, 16)

        self._build_mass_balance_tab()
        self._build_newton_residual_tab()
        self._build_jacobian_tab()
        self._build_comparison_tab()
        self._build_benchmarks_tab()

        wrap = QVBoxLayout()
        wrap.setContentsMargins(20, 12, 20, 16)
        wrap.addWidget(self.tabs, 1)
        root.addLayout(wrap, 1)

    # ── Tab 1: Mass Balance & Time Steps ───────────────────────────────────────
    def _build_mass_balance_tab(self) -> None:
        tab = QWidget()
        l = QVBoxLayout(tab)
        l.setContentsMargins(12, 12, 12, 12)
        l.setSpacing(12)

        inv_panel = SectionPanel("Cumulative Material Balance (M20)", "Inventori awal, akhir, sumber kumulatif, dan galat relatif tiap fasa.")
        self.mbe_table = QTableWidget(3, 6)
        self.mbe_table.setHorizontalHeaderLabels([
            "Phase", "Initial Inventory", "Final Inventory", "Cum. Net Source", "Abs. Error", "Rel. Error",
        ])
        self.mbe_table.verticalHeader().setVisible(False)
        self.mbe_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.mbe_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.mbe_table.setMaximumHeight(132)
        inv_panel.body.addWidget(self.mbe_table)
        l.addWidget(inv_panel)

        self.chart_dt = ScientificChart("Adaptive Time Step Evolution (dt)", "Trial Step #", "dt (days)")
        self.chart_dt.setMaximumHeight(200)
        l.addWidget(self.chart_dt)

        step_panel = SectionPanel("All Time-Step Trials (Accepted & Rejected)", "Riwayat lengkap setiap percobaan time step, iterasi Newton, dan galat neraca massa per step.")
        self.step_table = QTableWidget(0, 10)
        self.step_table.setHorizontalHeaderLabels([
            "Trial", "t_start", "dt", "t_end", "Status", "Reason", "Iters", "J Evals", "e_o (MBE)", "max |r_hat|",
        ])
        self.step_table.verticalHeader().setVisible(False)
        self.step_table.setAlternatingRowColors(True)
        self.step_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.step_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        step_panel.body.addWidget(self.step_table, 1)
        l.addWidget(step_panel, 1)

        self.tabs.addTab(tab, "Summary && MBE")

    # ── Tab 2: Residual & Newton Inspector ─────────────────────────────────────
    def _build_newton_residual_tab(self) -> None:
        tab = QWidget()
        l = QVBoxLayout(tab)
        l.setContentsMargins(12, 12, 12, 12)
        l.setSpacing(10)

        split = QSplitter(Qt.Orientation.Horizontal)

        left = SectionPanel("Select Time-Step Trial", "Klik baris untuk memeriksa kurva konvergensi iterasi Newton.")
        self.trial_list = QTableWidget(0, 5)
        self.trial_list.setHorizontalHeaderLabels(["#", "t (d)", "dt (d)", "Status", "Iters"])
        self.trial_list.verticalHeader().setVisible(False)
        self.trial_list.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.trial_list.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.trial_list.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.trial_list.itemSelectionChanged.connect(self._on_trial_selected)
        left.body.addWidget(self.trial_list, 1)
        split.addWidget(left)

        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(8, 0, 0, 0)
        rl.setSpacing(10)
        self.chart_res = ScientificChart("Normalized Phase Residuals (log10)", "Newton Iteration k", "max |r_hat|", log_y=True)
        self.chart_corr = ScientificChart("Raw Pressure Update |dP| per Iteration", "Newton Iteration k", "max |dP| (psi)", log_y=True)
        ch_row = QHBoxLayout()
        ch_row.addWidget(self.chart_res, 1)
        ch_row.addWidget(self.chart_corr, 1)
        rl.addLayout(ch_row, 1)

        self.newton_table = QTableWidget(0, 10)
        self.newton_table.setHorizontalHeaderLabels([
            "k", "r_o", "r_w", "r_g", "r_max", "dP_raw (psi)", "dS_raw", "alpha", "lin_res", "LU_reused",
        ])
        self.newton_table.verticalHeader().setVisible(False)
        self.newton_table.setAlternatingRowColors(True)
        self.newton_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.newton_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        rl.addWidget(self.newton_table, 1)
        split.addWidget(right)
        split.setSizes([340, 820])

        l.addWidget(split, 1)
        self.tabs.addTab(tab, "Residual && Newton")

    # ── Tab 3: Jacobian Inspector & B2 Symmetry ────────────────────────────────
    def _build_jacobian_tab(self) -> None:
        tab = QWidget()
        l = QVBoxLayout(tab)
        l.setContentsMargins(12, 12, 12, 12)
        l.setSpacing(10)

        self.jac_strip = MetricStrip([
            ("size", "MATRIX SIZE", "3N x 3N"),
            ("nnz", "ACTIVE NNZ", "structural"),
            ("blk_sym", "BLOCK PATTERN ASYM", "0 = symmetric"),
            ("frob", "NORM FROBENIUS ASYM", "||Jn - Jn^T|| / ||Jn||"),
            ("mirror", "MAX MIRROR ERROR", "x / y / transpose"),
        ])
        l.addWidget(self.jac_strip)

        split = QSplitter(Qt.Orientation.Horizontal)
        self.jac_canvas = RasterHeatmapWidget("Normalized Sparse Jacobian Sparsity Pattern (Jn)")
        split.addWidget(self.jac_canvas)

        right = SectionPanel("3x3 Diagonal Block & Neighbor Submatrix Inspector", "Periksa entri dR_m / dx_k pada blok tertentu (satuan ternormalisasi).")
        sel_row = QHBoxLayout()
        sel_row.addWidget(make_form_label("Block # (1-based):"))
        self.sp_jblk = QSpinBox()
        self.sp_jblk.setRange(1, 2500)
        guard_wheel(self.sp_jblk)
        self.sp_jblk.valueChanged.connect(self._update_submatrix)
        sel_row.addWidget(self.sp_jblk)
        sel_row.addStretch(1)
        right.body.addLayout(sel_row)

        self.lbl_jac_note = QLabel("Jalankan simulasi untuk mengisi diagnostik Jacobian B2.")
        self.lbl_jac_note.setFont(mono_font(8.3))
        self.lbl_jac_note.setStyleSheet(f"color: {TEXT_SECONDARY}; background: transparent;")
        self.lbl_jac_note.setWordWrap(True)
        right.body.addWidget(self.lbl_jac_note)

        self.submat_table = QTableWidget(3, 4)
        self.submat_table.setHorizontalHeaderLabels(["Residual Row", "d/dp", "d/dSw", "d/dSg"])
        self.submat_table.verticalHeader().setVisible(False)
        self.submat_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.submat_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.submat_table.setMaximumHeight(135)
        right.body.addWidget(self.submat_table)
        right.body.addStretch(1)
        split.addWidget(right)
        split.setSizes([560, 560])

        l.addWidget(split, 1)
        self.tabs.addTab(tab, "Jacobian && B2")

    # ── Tab 4: Newton vs Quasi-Newton Comparison ───────────────────────────────
    def _build_comparison_tab(self) -> None:
        tab = QWidget()
        l = QVBoxLayout(tab)
        l.setContentsMargins(12, 12, 12, 12)
        l.setSpacing(12)

        self.lbl_cmp_hint = QLabel(
            "Gunakan tombol 'Run & Compare NR vs QN' di halaman Simulation Run untuk membandingkan Full Newton-Raphson vs Quasi-Newton pada kasus aktif."
        )
        self.lbl_cmp_hint.setStyleSheet(f"color: {TEXT_SECONDARY}; background: transparent;")
        self.lbl_cmp_hint.setWordWrap(True)
        l.addWidget(self.lbl_cmp_hint)

        self.cmp_table = QTableWidget(0, 4)
        self.cmp_table.setHorizontalHeaderLabels(["Metric", "Full Newton-Raphson", "Quasi-Newton (LU Reuse)", "Delta / Speedup"])
        self.cmp_table.verticalHeader().setVisible(False)
        self.cmp_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.cmp_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.cmp_table.setMaximumHeight(240)
        l.addWidget(self.cmp_table)

        ch_row = QHBoxLayout()
        self.chart_cmp_p = ScientificChart("Well Pressure Overlay (NR vs QN)", "Time (days)", "P_well (psia)")
        self.chart_cmp_it = ScientificChart("Newton Iterations per Accepted Step", "Accepted Step #", "Iterations")
        ch_row.addWidget(self.chart_cmp_p, 1)
        ch_row.addWidget(self.chart_cmp_it, 1)
        l.addLayout(ch_row, 1)

        self.tabs.addTab(tab, "Newton Comparison")

    # ── Tab 5: Analytical Benchmarks (B1 Theis / Thiem & IMPES) ────────────────
    def _build_benchmarks_tab(self) -> None:
        tab = QWidget()
        l = QVBoxLayout(tab)
        l.setContentsMargins(12, 12, 12, 12)
        l.setSpacing(10)

        top = QHBoxLayout()
        btn_run_b = QPushButton("Run B1 (Theis / Thiem) + IMPES Cross-Check")
        btn_run_b.setProperty("variant", "primary")
        btn_run_b.clicked.connect(self._run_benchmarks)
        self.lbl_bench = QLabel("Klik tombol untuk menjalankan verifikasi analitik M12 (Theis & Thiem) dan cek independen IMPES.")
        self.lbl_bench.setFont(mono_font(8.5))
        self.lbl_bench.setStyleSheet(f"color: {TEXT_SECONDARY}; background: transparent;")
        top.addWidget(btn_run_b)
        top.addWidget(self.lbl_bench, 1)
        l.addLayout(top)

        self.bench_strip = MetricStrip([
            ("eta", "DIFFUSIVITY eta", "ft2/day"),
            ("theis", "THEIS MAX ERR", "transient radial"),
            ("thiem", "THIEM MAX ERR", "steady radial"),
            ("impes_dp", "IMPES vs FI |dP|", "1-step dt=0.01 d"),
            ("impes_cl", "IMPES CLOSURE", "|So+Sw+Sg-1|"),
        ])
        l.addWidget(self.bench_strip)

        ch_row = QHBoxLayout()
        ch_row.setSpacing(12)
        self.chart_theis = ScientificChart("B1 Theis Transient Drawdown (t = 10 d)", "Radius r (ft, log10)", "Drawdown p0 - p (psi)", log_x=True)
        self.chart_thiem = ScientificChart("B1 Thiem Steady-State Drawdown", "Radius r (ft, log10)", "Drawdown pe - p (psi)", log_x=True)
        ch_row.addWidget(self.chart_theis, 1)
        ch_row.addWidget(self.chart_thiem, 1)
        l.addLayout(ch_row, 1)

        self.tabs.addTab(tab, "Benchmarks (B1 && IMPES)")

    # ── Population Methods ─────────────────────────────────────────────────────
    def set_project(self, cfg: ProjectConfig) -> None:
        self._cfg = cfg

    def set_results(self, primary: Optional[SimulationResult], secondary: Optional[SimulationResult] = None) -> None:
        self._primary = primary
        self._secondary = secondary
        if primary is None:
            return
        self._populate_mbe(primary)
        self._populate_trials(primary)
        self._populate_jacobian(primary)
        self._populate_comparison(primary, secondary)

    def _populate_mbe(self, res: SimulationResult) -> None:
        phase_meta = [("o", "Oil (STB)"), ("w", "Water (STB)"), ("g", "Gas (scf)")]
        for r_i, (k, lbl) in enumerate(phase_meta):
            d = res.neraca_kumulatif[k]
            vals = [
                lbl,
                f"{d['inventori_awal']:,.2f}",
                f"{d['inventori_akhir']:,.2f}",
                f"{d['sumber_kumulatif']:,.2f}",
                f"{d['galat']:.3e}",
                f"{d['galat_relatif']:.3e}",
            ]
            for c_i, txt in enumerate(vals):
                self.mbe_table.setItem(r_i, c_i, QTableWidgetItem(txt))

        # dt chart
        xs = np.array([float(r["no"]) for r in res.langkah])
        dts = np.array([float(r["dt"]) for r in res.langkah])
        self.chart_dt.set_series([SeriesSpec("dt (day)", xs, dts, COLOR_PRESSURE, markers=True)])

        # step table
        self.step_table.setRowCount(len(res.langkah))
        for i, r in enumerate(res.langkah):
            eo = r["e_o"]
            eo_s = f"{float(eo):.2e}" if np.isfinite(float(eo)) else "-"
            rm = r["r_maks_akhir"]
            rm_s = f"{float(rm):.2e}" if np.isfinite(float(rm)) else "-"
            vals = [
                str(r["no"]),
                f"{float(r['t_awal']):.4f}",
                f"{float(r['dt']):.4f}",
                f"{float(r['t_akhir_step']):.4f}",
                str(r["status"]),
                str(r["alasan"]),
                str(r["iterasi"]),
                str(r["jac_evals"]),
                eo_s,
                rm_s,
            ]
            for c, txt in enumerate(vals):
                self.step_table.setItem(i, c, QTableWidgetItem(txt))

    def _populate_trials(self, res: SimulationResult) -> None:
        self.trial_list.setRowCount(len(res.langkah))
        for i, r in enumerate(res.langkah):
            vals = [str(r["no"]), f"{float(r['t_akhir_step']):.3f}", f"{float(r['dt']):.3g}", str(r["status"]), str(r["iterasi"])]
            for c, txt in enumerate(vals):
                self.trial_list.setItem(i, c, QTableWidgetItem(txt))
        if res.langkah:
            self.trial_list.selectRow(len(res.langkah) - 1)

    def _on_trial_selected(self) -> None:
        if self._primary is None:
            return
        row = self.trial_list.currentRow()
        if not (0 <= row < len(self._primary.langkah)):
            return
        hist = self._primary.langkah[row]["newton"]
        ks = np.array([float(h["k"]) for h in hist])
        ro = np.maximum([float(h["r_o"]) for h in hist], 1e-16)
        rw = np.maximum([float(h["r_w"]) for h in hist], 1e-16)
        rg = np.maximum([float(h["r_g"]) for h in hist], 1e-16)
        rm = np.maximum([float(h["r_maks"]) for h in hist], 1e-16)

        self.chart_res.set_series([
            SeriesSpec("r_max", ks, rm, COLOR_PRESSURE, markers=True),
            SeriesSpec("r_o", ks, ro, COLOR_OIL),
            SeriesSpec("r_w", ks, rw, COLOR_WATER),
            SeriesSpec("r_g", ks, rg, COLOR_GAS),
        ])

        dps = np.array([float(h["dp_mentah"]) for h in hist])
        valid = np.isfinite(dps) & (dps > 0)
        if np.any(valid):
            self.chart_corr.set_series([SeriesSpec("max |dP|", ks[valid], dps[valid], COLOR_OIL, markers=True)])
        else:
            self.chart_corr.set_series([])

        self.newton_table.setRowCount(len(hist))
        for i, h in enumerate(hist):
            def fmt(v: float) -> str:
                return "-" if not np.isfinite(v) else f"{v:.3e}"
            vals = [
                str(h["k"]),
                fmt(float(h["r_o"])),
                fmt(float(h["r_w"])),
                fmt(float(h["r_g"])),
                fmt(float(h["r_maks"])),
                fmt(float(h["dp_mentah"])),
                fmt(float(h["ds_mentah"])),
                "-" if not np.isfinite(float(h["alpha"])) else f"{float(h['alpha']):.3g}",
                fmt(float(h["res_linear"])),
                "Yes" if h.get("reused_jac") else "No",
            ]
            for c, txt in enumerate(vals):
                self.newton_table.setItem(i, c, QTableWidgetItem(txt))

    def _populate_jacobian(self, res: SimulationResult) -> None:
        self.sp_jblk.setRange(1, res.grid.n_blok)
        self.sp_jblk.setValue(res.residual_obj.monitor_well_block + 1)
        self.jac_canvas.set_sparse_jacobian(res.last_jacobian_norm)

        diag = res.jacobian_diag
        if diag is None:
            self.lbl_jac_note.setText("Diagnostik Jacobian tidak dihitung untuk run ini.")
            return

        self.jac_strip.set_metric("size", f"{diag['n_unknown']:,} x {diag['n_unknown']:,}", f"Grid {res.grid.nx}x{res.grid.ny}")
        self.jac_strip.set_metric("nnz", f"{diag['nnz_active']:,}", f"of {diag['nnz_structural']:,} struct")
        self.jac_strip.set_metric(
            "blk_sym",
            str(diag["pola_blok_tidak_simetris"]),
            f"scalar asym: {diag['pola_skalar_tidak_simetris']}",
            COLOR_SUCCESS if diag["pola_blok_tidak_simetris"] == 0 else COLOR_ERROR,
        )
        self.jac_strip.set_metric(
            "frob",
            f"{diag['asimetri_relatif_ternormalisasi']:.4f}",
            f"raw: {diag['asimetri_relatif_mentah']:.4f}",
        )
        mirrors = diag["galat_cermin_per_arah"]
        m_max = max(mirrors.values()) if mirrors else 0.0
        m_str = " | ".join(f"{k}:{v:.2e}" for k, v in mirrors.items())
        self.jac_strip.set_metric("mirror", f"{m_max:.2e}", m_str)
        self.lbl_jac_note.setText(
            f"Mirror Errors: {m_str}\n"
            f"Catatan B2: Struktur blok 5-titik simetris (pola blok tidak simetris = {diag['pola_blok_tidak_simetris']}); "
            f"nilai entri tak simetris karena upstream weighting mobilitas dan kopel 3 fasa."
        )
        self._update_submatrix()

    def _update_submatrix(self) -> None:
        if self._primary is None or self._primary.last_jacobian_norm is None:
            return
        b = self.sp_jblk.value() - 1
        Jn = self._primary.last_jacobian_norm
        r0 = 3 * b
        sub = Jn[r0 : r0 + 3, r0 : r0 + 3].toarray()
        row_names = ["R_oil", "R_water", "R_gas"]
        for m in range(3):
            self.submat_table.setItem(m, 0, QTableWidgetItem(f"{row_names[m]} (blk #{b + 1})"))
            for k in range(3):
                self.submat_table.setItem(m, k + 1, QTableWidgetItem(f"{sub[m, k]:+.4e}"))

    def _populate_comparison(self, primary: SimulationResult, secondary: Optional[SimulationResult]) -> None:
        if secondary is None:
            self.cmp_table.setRowCount(0)
            self.chart_cmp_p.set_series([])
            self.chart_cmp_it.set_series([])
            return

        nr = primary if primary.method_name == "newton_raphson" else secondary
        qn = secondary if nr is primary else primary
        speedup = nr.elapsed_sec / max(qn.elapsed_sec, 1e-6)
        p_nr = float(nr.diterima[-1]["p_sumur"]) if nr.diterima else 0.0
        p_qn = float(qn.diterima[-1]["p_sumur"]) if qn.diterima else 0.0
        max_state_diff = float(np.max(np.abs(nr.x_akhir[0::3] - qn.x_akhir[0::3])))

        rows = [
            ("Wall-Clock Runtime (s)", f"{nr.elapsed_sec:.3f} s", f"{qn.elapsed_sec:.3f} s", f"{speedup:.2f}x speedup"),
            ("Accepted / Rejected Steps", f"{len(nr.diterima)} / {len(nr.ditolak)}", f"{len(qn.diterima)} / {len(qn.ditolak)}", "-"),
            ("Total Newton Iterations", str(nr.total_newton_iters), str(qn.total_newton_iters), f"{qn.total_newton_iters - nr.total_newton_iters:+d}"),
            ("Jacobian Assemblies (J)", str(nr.total_jacobian_evals), str(qn.total_jacobian_evals), f"{100.0 * (1.0 - qn.total_jacobian_evals / max(nr.total_jacobian_evals, 1)):.1f}% saved"),
            ("Final Well Pressure (psia)", f"{p_nr:.4f}", f"{p_qn:.4f}", f"{abs(p_nr - p_qn):.3e} psi"),
            ("Max Field |dP| Diff (psia)", "-", "-", f"{max_state_diff:.3e} psi"),
        ]
        self.cmp_table.setRowCount(len(rows))
        for i, row in enumerate(rows):
            for c, txt in enumerate(row):
                self.cmp_table.setItem(i, c, QTableWidgetItem(txt))

        t_nr = np.array([float(r["t_akhir_step"]) for r in nr.diterima])
        pw_nr = np.array([float(r["p_sumur"]) for r in nr.diterima])
        t_qn = np.array([float(r["t_akhir_step"]) for r in qn.diterima])
        pw_qn = np.array([float(r["p_sumur"]) for r in qn.diterima])
        self.chart_cmp_p.set_series([
            SeriesSpec("Full NR", t_nr, pw_nr, COLOR_OIL, markers=True),
            SeriesSpec("Quasi-Newton", t_qn, pw_qn, COLOR_WATER, dashed=True, markers=True),
        ])
        self.chart_cmp_it.set_series([
            SeriesSpec("Full NR iters", np.arange(1, len(nr.diterima) + 1), np.array([r["iterasi"] for r in nr.diterima], float), COLOR_OIL, markers=True),
            SeriesSpec("Quasi-N iters", np.arange(1, len(qn.diterima) + 1), np.array([r["iterasi"] for r in qn.diterima], float), COLOR_WATER, dashed=True, markers=True),
        ])

    def _run_benchmarks(self) -> None:
        if self._cfg is None:
            return
        try:
            b1 = run_theis_thiem_benchmark(
                k_md=self._cfg.rock.kx_md,
                phi=self._cfg.rock.porositas,
                h_ft=self._cfg.grid.h_ft,
                p0=self._cfg.initial.p0_psia,
            )
            imp = run_impes_crosscheck(self._cfg, dt=0.01)

            self.bench_strip.set_metric("eta", f"{b1['eta_ft2_day']:,.1f}", "ft2/day")
            self.bench_strip.set_metric("theis", f"{b1['theis']['max_err_pct']:.3f}%", f"mean {b1['theis']['mean_err_pct']:.3f}%", COLOR_SUCCESS)
            self.bench_strip.set_metric("thiem", f"{b1['thiem']['max_err_pct']:.2e}%", "exact radial match", COLOR_SUCCESS)
            self.bench_strip.set_metric("impes_dp", f"{imp['max_dp_diff_psi']:.4f} psi", f"FI={imp['fi_well_p']:.2f} vs IMPES={imp['impes_well_p']:.2f}")
            self.bench_strip.set_metric("impes_cl", f"{imp['impes_closure_err']:.2e}", f"dSw={imp['max_dsw_diff']:.2e}")

            th = b1["theis"]
            self.chart_theis.set_series([
                SeriesSpec("Analytical Theis", th["r_ft"], th["dp_ana"], COLOR_PRESSURE),
                SeriesSpec("Implicit Numerical", th["r_ft"], th["dp_num"], COLOR_OIL, dashed=True, markers=True),
            ])
            tm = b1["thiem"]
            self.chart_thiem.set_series([
                SeriesSpec("Analytical Thiem", tm["r_ft"], tm["dp_ana"], COLOR_PRESSURE),
                SeriesSpec("Steady Numerical", tm["r_ft"], tm["dp_num"], COLOR_WATER, dashed=True, markers=True),
            ])
            self.lbl_bench.setText("Verifikasi B1 (Theis & Thiem) dan IMPES 1-step selesai.")
        except Exception as exc:
            self.lbl_bench.setText(f"Benchmark error: {exc}")

"""Solver Numerics, Time-Stepping Control (M19), and Nonlinear Methods (Full Newton vs Quasi-Newton)."""
from __future__ import annotations

from typing import Optional

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from simres_app.core.models import NumericsConfig, ProjectConfig, TimeConfig
from simres_app.ui.theme import BG_ACTIVE, BG_SURFACE, BORDER_FOCUS, BORDER_STRONG, BORDER_SUBTLE, TEXT_MUTED, TEXT_PRIMARY, TEXT_SECONDARY, mono_font
from simres_app.ui.widgets.primitives import (
    PageHeader,
    ScientificDoubleSpinBox,
    SectionPanel,
    guard_wheel,
    make_form_label,
)


class _MethodOptionCard(QFrame):
    """Plain selectable card comparing Full Newton-Raphson vs Quasi-Newton (LU Reuse)."""

    clicked = pyqtSignal(str)

    def __init__(self, key: str, title: str, badge: str, bullets: list[str], parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.key = key
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(6)

        hdr = QHBoxLayout()
        self.lbl_title = QLabel(title)
        self.lbl_title.setStyleSheet("font-size: 10.5pt; font-weight: 600; background: transparent; border: none;")
        self.lbl_badge = QLabel(badge)
        self.lbl_badge.setFont(mono_font(7.8, bold=True))
        self.lbl_badge.setStyleSheet(f"color: {TEXT_MUTED}; background: transparent; border: none;")
        hdr.addWidget(self.lbl_title)
        hdr.addStretch(1)
        hdr.addWidget(self.lbl_badge)
        layout.addLayout(hdr)

        for b in bullets:
            lbl = QLabel(f"- {b}")
            lbl.setWordWrap(True)
            lbl.setStyleSheet(f"color: {TEXT_SECONDARY}; font-size: 8.8pt; background: transparent; border: none;")
            layout.addWidget(lbl)

        self.set_selected(False)

    def set_selected(self, selected: bool) -> None:
        if selected:
            self.setStyleSheet(
                f"QFrame {{ background: {BG_ACTIVE}; border: 1px solid {BORDER_FOCUS}; border-radius: 8px; }}"
            )
            self.lbl_badge.setStyleSheet(f"color: {TEXT_PRIMARY}; background: transparent; border: none;")
        else:
            self.setStyleSheet(
                f"QFrame {{ background: {BG_SURFACE}; border: 1px solid {BORDER_SUBTLE}; border-radius: 8px; }}"
                f"QFrame:hover {{ border-color: {BORDER_STRONG}; }}"
            )
            self.lbl_badge.setStyleSheet(f"color: {TEXT_MUTED}; background: transparent; border: none;")

    def mousePressEvent(self, event) -> None:  # noqa: N802
        self.clicked.emit(self.key)
        super().mousePressEvent(event)


class SolverMethodsPage(QWidget):
    """Configure M15-M20 numerics, time stepping, and nonlinear method selection."""

    solverChanged = pyqtSignal(object, object)  # TimeConfig, NumericsConfig

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._block = False
        self._selected_method = "newton_raphson"

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.header = PageHeader(
            "Solver, Numerics & Methods (M15 - M20)",
            "Pemilihan metode nonlinear (Full Newton-Raphson vs Quasi-Newton), kontrol time step adaptif, dan toleransi konvergensi.",
        )
        self.btn_reset = QPushButton("Reset PRD Numerics")
        self.btn_apply = QPushButton("Apply Solver Config")
        self.btn_apply.setProperty("variant", "primary")
        self.btn_reset.clicked.connect(self._reset_defaults)
        self.btn_apply.clicked.connect(self._emit_changes)
        self.header.add_action_widget(self.btn_reset)
        self.header.add_action_widget(self.btn_apply)
        root.addWidget(self.header)

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        w = QWidget()
        body = QVBoxLayout(w)
        body.setContentsMargins(24, 18, 24, 24)
        body.setSpacing(16)

        # ── 1. Nonlinear Method Selection ──────────────────────────────────────
        meth_panel = SectionPanel("Nonlinear Solution Strategy", "Pilih solver utama untuk simulasi. Kedua metode dapat dibandingkan langsung di halaman Validation.")
        mrow = QHBoxLayout()
        mrow.setSpacing(12)

        self.card_nr = _MethodOptionCard(
            "newton_raphson",
            "Full Newton-Raphson (PRD Standard)",
            "QUADRATIC CONVERGENCE",
            [
                "Merakit ulang matriks Jacobian sparse 5-warna pada setiap iterasi Newton.",
                "Konvergensi kuadratik, paling tangguh pada nonlinearitas kuat (transisi saturasi/BHP).",
                "Menghasilkan referensi eksak sesuai PRD TM6110 Tahap 14-17.",
            ],
        )
        self.card_qn = _MethodOptionCard(
            "quasi_newton",
            "Quasi-Newton / Chord-LU Reuse",
            "FAST LARGE-GRID (50x50)",
            [
                "Menggunakan kembali faktorisasi SuperLU Jacobian saat residual menurun cepat.",
                "Mengurangi jumlah perakitan Jacobian dan faktorisasi LU hingga 40-65% pada grid 50x50.",
                "Otomatis menyegarkan Jacobian bila kontraksi residual melambat agar akurasi tetap terjaga.",
            ],
        )
        self.card_nr.clicked.connect(self._select_method)
        self.card_qn.clicked.connect(self._select_method)
        mrow.addWidget(self.card_nr, 1)
        mrow.addWidget(self.card_qn, 1)
        meth_panel.body.addLayout(mrow)
        body.addWidget(meth_panel)

        # ── 2. Time Stepping & Newton Tolerances ───────────────────────────────
        split = QHBoxLayout()
        split.setSpacing(16)

        time_panel = SectionPanel("Adaptive Time Step Control (M19)", "Pengaturan jendela waktu simulasi (hari) dan faktor growth/cut.")
        tg = QGridLayout()
        tg.setSpacing(10)

        self.sp_t_end = QDoubleSpinBox(); self.sp_t_end.setRange(0.1, 36500.0); self.sp_t_end.setDecimals(2); self.sp_t_end.setSuffix(" day")
        self.sp_dt0 = ScientificDoubleSpinBox(); self.sp_dt0.setRange(1e-6, 1000.0)
        self.sp_dtmin = ScientificDoubleSpinBox(); self.sp_dtmin.setRange(1e-8, 100.0)
        self.sp_dtmax = QDoubleSpinBox(); self.sp_dtmax.setRange(1e-4, 1000.0); self.sp_dtmax.setDecimals(3); self.sp_dtmax.setSuffix(" day")
        self.sp_growth = QDoubleSpinBox(); self.sp_growth.setRange(1.0, 5.0); self.sp_growth.setDecimals(2); self.sp_growth.setSingleStep(0.1)
        self.sp_cut = QDoubleSpinBox(); self.sp_cut.setRange(0.05, 0.95); self.sp_cut.setDecimals(2); self.sp_cut.setSingleStep(0.05)
        self.chk_growth_every = QCheckBox("Apply growth factor every accepted step (PRD Sec. 2.2)")
        guard_wheel(self.sp_t_end, self.sp_dt0, self.sp_dtmin, self.sp_dtmax, self.sp_growth, self.sp_cut)

        tg.addWidget(make_form_label("Simulation End t_akhir"), 0, 0); tg.addWidget(self.sp_t_end, 0, 1)
        tg.addWidget(make_form_label("Initial Step dt0 (day)"), 1, 0); tg.addWidget(self.sp_dt0, 1, 1)
        tg.addWidget(make_form_label("Min Step dt_min (day)"), 2, 0); tg.addWidget(self.sp_dtmin, 2, 1)
        tg.addWidget(make_form_label("Max Step dt_max"), 3, 0); tg.addWidget(self.sp_dtmax, 3, 1)
        tg.addWidget(make_form_label("Growth Factor f_grow"), 4, 0); tg.addWidget(self.sp_growth, 4, 1)
        tg.addWidget(make_form_label("Cut Factor f_cut"), 5, 0); tg.addWidget(self.sp_cut, 5, 1)
        tg.addWidget(self.chk_growth_every, 6, 0, 1, 2)
        time_panel.body.addLayout(tg)
        time_panel.body.addStretch(1)
        split.addWidget(time_panel, 1)

        num_panel = SectionPanel("Newton, Jacobian & Mass Balance Tolerances (M15-M20)", "Toleransi konvergensi tak berdimensi, damping, dan perturbasi selisih hingga.")
        ng = QGridLayout()
        ng.setSpacing(9)

        self.sp_kmaks = QSpinBox(); self.sp_kmaks.setRange(2, 50)
        self.sp_tol_res = ScientificDoubleSpinBox()
        self.sp_tol_dp = ScientificDoubleSpinBox()
        self.sp_tol_ds = ScientificDoubleSpinBox()
        self.sp_maks_dp = QDoubleSpinBox(); self.sp_maks_dp.setRange(1.0, 5000.0); self.sp_maks_dp.setDecimals(1); self.sp_maks_dp.setSuffix(" psi")
        self.sp_maks_ds = QDoubleSpinBox(); self.sp_maks_ds.setRange(0.005, 0.5); self.sp_maks_ds.setDecimals(3); self.sp_maks_ds.setSingleStep(0.01)
        self.sp_eps_p = ScientificDoubleSpinBox()
        self.sp_eps_s = ScientificDoubleSpinBox()
        self.sp_tol_lin = ScientificDoubleSpinBox()
        self.sp_tol_mbe = ScientificDoubleSpinBox()
        self.cb_jac = QComboBox()
        self.cb_jac.addItem("5-Color Vectorized Sparse (Recommended)", "warna")
        self.cb_jac.addItem("Full Column Perturbation (Small Grid Verification)", "penuh")
        self.sp_qreuse = QDoubleSpinBox(); self.sp_qreuse.setRange(0.05, 0.95); self.sp_qreuse.setDecimals(2); self.sp_qreuse.setSingleStep(0.05)
        guard_wheel(self.sp_kmaks, self.sp_maks_dp, self.sp_maks_ds, self.cb_jac, self.sp_qreuse)

        items = [
            ("Max Newton Iterations k_maks", self.sp_kmaks),
            ("Normalized Residual Tol (r_hat)", self.sp_tol_res),
            ("Pressure Update Tol (psi)", self.sp_tol_dp),
            ("Saturation Update Tol (frac)", self.sp_tol_ds),
            ("Max Damped dP per Iter", self.sp_maks_dp),
            ("Max Damped dS per Iter", self.sp_maks_ds),
            ("Perturbation eps_p (psi)", self.sp_eps_p),
            ("Perturbation eps_s (frac)", self.sp_eps_s),
            ("Linear Solver Tol (SuperLU)", self.sp_tol_lin),
            ("Mass Balance Tol (tol_mbe)", self.sp_tol_mbe),
            ("Jacobian Assembly Mode", self.cb_jac),
            ("Quasi-Newton Reuse Ratio", self.sp_qreuse),
        ]
        for r_i, (lbl, sp) in enumerate(items):
            ng.addWidget(make_form_label(lbl), r_i, 0)
            ng.addWidget(sp, r_i, 1)
        num_panel.body.addLayout(ng)
        split.addWidget(num_panel, 1)

        body.addLayout(split)
        body.addStretch(1)
        scroll.setWidget(w)
        root.addWidget(scroll, 1)

    def _select_method(self, key: str) -> None:
        self._selected_method = key
        self.card_nr.set_selected(key == "newton_raphson")
        self.card_qn.set_selected(key == "quasi_newton")
        self.sp_qreuse.setEnabled(key == "quasi_newton")
        if not self._block:
            self._emit_changes()

    def _reset_defaults(self) -> None:
        self._load_configs(TimeConfig(), NumericsConfig())
        self._emit_changes()

    def _load_configs(self, t: TimeConfig, n: NumericsConfig) -> None:
        self._block = True
        self.sp_t_end.setValue(t.t_akhir_hari)
        self.sp_dt0.setValue(t.dt0_hari)
        self.sp_dtmin.setValue(t.dt_min_hari)
        self.sp_dtmax.setValue(t.dt_maks_hari)
        self.sp_growth.setValue(t.growth)
        self.sp_cut.setValue(t.cut)
        self.chk_growth_every.setChecked(t.growth_setiap_step)

        self.sp_kmaks.setValue(n.k_maks)
        self.sp_tol_res.setValue(n.tol_residual)
        self.sp_tol_dp.setValue(n.tol_dp_psi)
        self.sp_tol_ds.setValue(n.tol_ds)
        self.sp_maks_dp.setValue(n.maks_dp_psi)
        self.sp_maks_ds.setValue(n.maks_ds)
        self.sp_eps_p.setValue(n.eps_p_psi)
        self.sp_eps_s.setValue(n.eps_s)
        self.sp_tol_lin.setValue(n.tol_linear)
        self.sp_tol_mbe.setValue(n.tol_mbe)
        self.cb_jac.setCurrentIndex(max(0, self.cb_jac.findData(n.jacobian_method)))
        self.sp_qreuse.setValue(n.quasi_reuse_ratio)
        self._select_method(n.nonlinear_method)
        self._block = False

    def set_project(self, cfg: ProjectConfig) -> None:
        self._load_configs(cfg.time, cfg.numerics)

    def _emit_changes(self) -> None:
        t = TimeConfig(
            dt0_hari=self.sp_dt0.value(),
            dt_min_hari=self.sp_dtmin.value(),
            dt_maks_hari=self.sp_dtmax.value(),
            t_akhir_hari=self.sp_t_end.value(),
            growth=self.sp_growth.value(),
            cut=self.sp_cut.value(),
            growth_setiap_step=self.chk_growth_every.isChecked(),
        )
        n = NumericsConfig(
            k_maks=self.sp_kmaks.value(),
            tol_residual=self.sp_tol_res.value(),
            tol_dp_psi=self.sp_tol_dp.value(),
            tol_ds=self.sp_tol_ds.value(),
            maks_dp_psi=self.sp_maks_dp.value(),
            maks_ds=self.sp_maks_ds.value(),
            eps_p_psi=self.sp_eps_p.value(),
            eps_s=self.sp_eps_s.value(),
            tol_linear=self.sp_tol_lin.value(),
            tol_mbe=self.sp_tol_mbe.value(),
            nonlinear_method=self._selected_method,
            jacobian_method=str(self.cb_jac.currentData()),
            quasi_reuse_ratio=self.sp_qreuse.value(),
        )
        self.solverChanged.emit(t, n)

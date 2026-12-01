"""Grid Geometry, Rock Properties, Initial Conditions, and Boundary Conditions Page."""
from __future__ import annotations

from typing import Optional

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from simres_app.core.grid import FT3_PER_RB, jumlah_koneksi_teori
from simres_app.core.models import BoundaryConfig, GridConfig, InitialConfig, ProjectConfig, RockConfig
from simres_app.ui.theme import COLOR_GAS, COLOR_OIL, COLOR_WATER, TEXT_MUTED, TEXT_PRIMARY, mono_font
from simres_app.ui.widgets.primitives import (
    MetricStrip,
    PageHeader,
    ScientificDoubleSpinBox,
    SectionPanel,
    guard_wheel,
    make_form_label,
    make_hint_label,
)


class GridInitialPage(QWidget):
    """Configure grid dimensions (up to 50x50+), rock properties, initial state, and boundary conditions."""

    configChanged = pyqtSignal(object, object, object, object)  # GridConfig, RockConfig, InitialConfig, BoundaryConfig

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._block = False

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.header = PageHeader(
            "Grid, Rock & Initial State",
            "Definisi domain reservoir terstruktur (mendukung hingga 50x50+ blok), batuan, kondisi awal, dan batas.",
        )
        self.btn_apply = QPushButton("Apply Changes")
        self.btn_apply.setProperty("variant", "primary")
        self.btn_apply.clicked.connect(self._emit_changes)
        self.header.add_action_widget(self.btn_apply)
        root.addWidget(self.header)

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        w = QWidget()
        body = QVBoxLayout(w)
        body.setContentsMargins(24, 18, 24, 24)
        body.setSpacing(16)

        # Computed summary strip
        self.strip = MetricStrip([
            ("blocks", "TOTAL BLOCKS", "nx x ny"),
            ("unknowns", "SYSTEM SIZE (3N)", "p, Sw, Sg per block"),
            ("conns", "CONNECTIONS", "5-point stencil"),
            ("vp", "TOTAL PORE VOL", "rb (at p_ref)"),
            ("so0", "INITIAL OIL SAT So0", "1 - Sw0 - Sg0"),
        ])
        body.addWidget(self.strip)

        # Row 1: Grid + Rock
        row1 = QHBoxLayout()
        row1.setSpacing(16)

        # ── Grid Panel ─────────────────────────────────────────────────────────
        grid_panel = SectionPanel("Grid Geometry (M2)", "Ukuran blok seragam Cartesian 2D (ft).")
        qrow = QHBoxLayout()
        qrow.setSpacing(6)
        qrow.addWidget(make_form_label("Quick Size:"))
        for sz in (5, 15, 25, 49, 50):
            b = QPushButton(f"{sz}x{sz}")
            b.clicked.connect(lambda _=False, s=sz: self._set_quick_grid(s))
            qrow.addWidget(b)
        qrow.addStretch(1)
        grid_panel.body.addLayout(qrow)

        gg = QGridLayout()
        gg.setSpacing(10)
        self.sp_nx = QSpinBox(); self.sp_nx.setRange(3, 80)
        self.sp_ny = QSpinBox(); self.sp_ny.setRange(3, 80)
        self.sp_dx = QDoubleSpinBox(); self.sp_dx.setRange(1.0, 10000.0); self.sp_dx.setDecimals(2); self.sp_dx.setSuffix(" ft")
        self.sp_dy = QDoubleSpinBox(); self.sp_dy.setRange(1.0, 10000.0); self.sp_dy.setDecimals(2); self.sp_dy.setSuffix(" ft")
        self.sp_h = QDoubleSpinBox(); self.sp_h.setRange(0.5, 2000.0); self.sp_h.setDecimals(2); self.sp_h.setSuffix(" ft")
        guard_wheel(self.sp_nx, self.sp_ny, self.sp_dx, self.sp_dy, self.sp_h)

        gg.addWidget(make_form_label("Blocks X (nx)"), 0, 0); gg.addWidget(self.sp_nx, 0, 1)
        gg.addWidget(make_form_label("Blocks Y (ny)"), 1, 0); gg.addWidget(self.sp_ny, 1, 1)
        gg.addWidget(make_form_label("Cell Width dx"), 2, 0); gg.addWidget(self.sp_dx, 2, 1)
        gg.addWidget(make_form_label("Cell Length dy"), 3, 0); gg.addWidget(self.sp_dy, 3, 1)
        gg.addWidget(make_form_label("Pay Thickness h"), 4, 0); gg.addWidget(self.sp_h, 4, 1)
        grid_panel.body.addLayout(gg)
        grid_panel.body.addWidget(make_hint_label("Tip: Grid ganjil (5x5, 25x25, 49x49) menempatkan sumur tepat di tengah simetris sesuai PRD; grid 50x50 didukung penuh."))
        row1.addWidget(grid_panel, 1)

        # ── Rock Panel ─────────────────────────────────────────────────────────
        rock_panel = SectionPanel("Rock Properties (M4)", "Porositas, permeabilitas, dan kompresibilitas batuan.")
        rg = QGridLayout()
        rg.setSpacing(10)
        self.sp_phi = QDoubleSpinBox(); self.sp_phi.setRange(0.01, 0.50); self.sp_phi.setDecimals(4); self.sp_phi.setSingleStep(0.01)
        self.sp_kx = QDoubleSpinBox(); self.sp_kx.setRange(0.01, 100000.0); self.sp_kx.setDecimals(2); self.sp_kx.setSuffix(" mD")
        self.sp_ky = QDoubleSpinBox(); self.sp_ky.setRange(0.01, 100000.0); self.sp_ky.setDecimals(2); self.sp_ky.setSuffix(" mD")
        self.sp_cr = ScientificDoubleSpinBox(); self.sp_cr.setRange(0.0, 1e-2)
        self.sp_pref = QDoubleSpinBox(); self.sp_pref.setRange(100.0, 15000.0); self.sp_pref.setDecimals(1); self.sp_pref.setSuffix(" psia")
        self.cb_het = QComboBox()
        self.cb_het.addItem("Homogeneous (PRD Default)", "homogeneous")
        self.cb_het.addItem("Fluvial Channel (Heterogeneous)", "channel")
        self.cb_het.addItem("Radial Gradient (Near-Well Damage)", "radial_damage")
        guard_wheel(self.sp_phi, self.sp_kx, self.sp_ky, self.sp_cr, self.sp_pref, self.cb_het)

        rg.addWidget(make_form_label("Porosity phi (frac)"), 0, 0); rg.addWidget(self.sp_phi, 0, 1)
        rg.addWidget(make_form_label("Permeability kx"), 1, 0); rg.addWidget(self.sp_kx, 1, 1)
        rg.addWidget(make_form_label("Permeability ky"), 2, 0); rg.addWidget(self.sp_ky, 2, 1)
        rg.addWidget(make_form_label("Rock Comp. cr (1/psi)"), 3, 0); rg.addWidget(self.sp_cr, 3, 1)
        rg.addWidget(make_form_label("Ref. Pressure p_ref"), 4, 0); rg.addWidget(self.sp_pref, 4, 1)
        rg.addWidget(make_form_label("Spatial Field Mode"), 5, 0); rg.addWidget(self.cb_het, 5, 1)
        rock_panel.body.addLayout(rg)
        row1.addWidget(rock_panel, 1)

        body.addLayout(row1)

        # Row 2: Initial + Boundary
        row2 = QHBoxLayout()
        row2.setSpacing(16)

        init_panel = SectionPanel("Initial Equilibrium State (M11)", "Tekanan dan saturasi awal seragam; So = 1 - Sw - Sg.")
        ig = QGridLayout()
        ig.setSpacing(10)
        self.sp_p0 = QDoubleSpinBox(); self.sp_p0.setRange(100.0, 15000.0); self.sp_p0.setDecimals(2); self.sp_p0.setSuffix(" psia")
        self.sp_sw0 = QDoubleSpinBox(); self.sp_sw0.setRange(0.0, 1.0); self.sp_sw0.setDecimals(4); self.sp_sw0.setSingleStep(0.01)
        self.sp_sg0 = QDoubleSpinBox(); self.sp_sg0.setRange(0.0, 1.0); self.sp_sg0.setDecimals(4); self.sp_sg0.setSingleStep(0.01)
        self.lbl_so0 = QLabel("0.7000")
        self.lbl_so0.setFont(mono_font(10.0, bold=True))
        self.lbl_so0.setStyleSheet(f"color: {COLOR_OIL}; background: transparent;")
        guard_wheel(self.sp_p0, self.sp_sw0, self.sp_sg0)

        ig.addWidget(make_form_label("Initial Pressure p0"), 0, 0); ig.addWidget(self.sp_p0, 0, 1)
        ig.addWidget(make_form_label("Initial Water Sat Sw0"), 1, 0); ig.addWidget(self.sp_sw0, 1, 1)
        ig.addWidget(make_form_label("Initial Gas Sat Sg0"), 2, 0); ig.addWidget(self.sp_sg0, 2, 1)
        ig.addWidget(make_form_label("Computed Oil Sat So0"), 3, 0); ig.addWidget(self.lbl_so0, 3, 1)
        init_panel.body.addLayout(ig)
        row2.addWidget(init_panel, 1)

        bc_panel = SectionPanel("Outer Boundary Condition", "Batas tertutup (no-flow) atau tekanan konstan (Dirichlet setengah blok).")
        bg = QGridLayout()
        bg.setSpacing(10)
        self.cb_bc = QComboBox()
        self.cb_bc.addItem("No-Flow / Closed Reservoir (PRD Default)", "no_flow")
        self.cb_bc.addItem("Constant Pressure Boundary (Dirichlet)", "constant_pressure")
        self.sp_pb = QDoubleSpinBox(); self.sp_pb.setRange(100.0, 15000.0); self.sp_pb.setDecimals(2); self.sp_pb.setSuffix(" psia")
        self.sp_swb = QDoubleSpinBox(); self.sp_swb.setRange(0.0, 1.0); self.sp_swb.setDecimals(4); self.sp_swb.setSingleStep(0.01)
        self.sp_sgb = QDoubleSpinBox(); self.sp_sgb.setRange(0.0, 1.0); self.sp_sgb.setDecimals(4); self.sp_sgb.setSingleStep(0.01)
        guard_wheel(self.cb_bc, self.sp_pb, self.sp_swb, self.sp_sgb)

        bg.addWidget(make_form_label("Boundary Mode"), 0, 0); bg.addWidget(self.cb_bc, 0, 1)
        bg.addWidget(make_form_label("Boundary Pressure pb"), 1, 0); bg.addWidget(self.sp_pb, 1, 1)
        bg.addWidget(make_form_label("Boundary Water Sw_b"), 2, 0); bg.addWidget(self.sp_swb, 2, 1)
        bg.addWidget(make_form_label("Boundary Gas Sg_b"), 3, 0); bg.addWidget(self.sp_sgb, 3, 1)
        bc_panel.body.addLayout(bg)
        row2.addWidget(bc_panel, 1)

        body.addLayout(row2)
        body.addStretch(1)

        scroll.setWidget(w)
        root.addWidget(scroll, 1)

        # Live preview signals
        for sp in (self.sp_nx, self.sp_ny, self.sp_dx, self.sp_dy, self.sp_h, self.sp_phi, self.sp_sw0, self.sp_sg0):
            sp.valueChanged.connect(self._update_preview)
        self.cb_bc.currentIndexChanged.connect(self._sync_bc_enabled)

    def _set_quick_grid(self, size: int) -> None:
        self.sp_nx.setValue(size)
        self.sp_ny.setValue(size)
        self._emit_changes()

    def _sync_bc_enabled(self) -> None:
        en = self.cb_bc.currentData() == "constant_pressure"
        self.sp_pb.setEnabled(en)
        self.sp_swb.setEnabled(en)
        self.sp_sgb.setEnabled(en)

    def _update_preview(self) -> None:
        nx, ny = self.sp_nx.value(), self.sp_ny.value()
        n = nx * ny
        vp_tot = n * self.sp_dx.value() * self.sp_dy.value() * self.sp_h.value() * self.sp_phi.value() / FT3_PER_RB
        so0 = 1.0 - self.sp_sw0.value() - self.sp_sg0.value()
        self.lbl_so0.setText(f"{so0:.4f}" + ("  [INVALID < 0]" if so0 < 0 else ""))
        self.strip.set_metric("blocks", f"{n:,}", f"{nx} x {ny} x 1")
        self.strip.set_metric("unknowns", f"{3 * n:,}", "3N sparse system")
        self.strip.set_metric("conns", f"{jumlah_koneksi_teori(nx, ny):,}", "internal faces")
        self.strip.set_metric("vp", f"{vp_tot:,.1f}", "rb pore volume")
        self.strip.set_metric("so0", f"{so0:.4f}", f"Sw={self.sp_sw0.value():.2f} | Sg={self.sp_sg0.value():.2f}", COLOR_OIL if so0 >= 0 else COLOR_GAS)

    def set_project(self, cfg: ProjectConfig) -> None:
        self._block = True
        g, r, a, b = cfg.grid, cfg.rock, cfg.initial, cfg.boundary
        self.sp_nx.setValue(g.nx)
        self.sp_ny.setValue(g.ny)
        self.sp_dx.setValue(g.dx_ft)
        self.sp_dy.setValue(g.dy_ft)
        self.sp_h.setValue(g.h_ft)

        self.sp_phi.setValue(r.porositas)
        self.sp_kx.setValue(r.kx_md)
        self.sp_ky.setValue(r.ky_md)
        self.sp_cr.setValue(r.cr_per_psi)
        self.sp_pref.setValue(r.p_ref_porositas_psia)
        idx_h = self.cb_het.findData(r.heterogeneity_mode)
        self.cb_het.setCurrentIndex(max(0, idx_h))

        self.sp_p0.setValue(a.p0_psia)
        self.sp_sw0.setValue(a.sw0)
        self.sp_sg0.setValue(a.sg0)

        idx_bc = self.cb_bc.findData(b.tipe)
        self.cb_bc.setCurrentIndex(max(0, idx_bc))
        self.sp_pb.setValue(float(b.p_batas_psia if b.p_batas_psia is not None else a.p0_psia))
        self.sp_swb.setValue(float(b.sw_batas if b.sw_batas is not None else a.sw0))
        self.sp_sgb.setValue(float(b.sg_batas if b.sg_batas is not None else a.sg0))
        self._sync_bc_enabled()
        self._update_preview()
        self._block = False

    def _emit_changes(self) -> None:
        if self._block:
            return
        g = GridConfig(
            nx=self.sp_nx.value(),
            ny=self.sp_ny.value(),
            nz=1,
            dx_ft=self.sp_dx.value(),
            dy_ft=self.sp_dy.value(),
            h_ft=self.sp_h.value(),
        )
        r = RockConfig(
            porositas=self.sp_phi.value(),
            kx_md=self.sp_kx.value(),
            ky_md=self.sp_ky.value(),
            cr_per_psi=self.sp_cr.value(),
            p_ref_porositas_psia=self.sp_pref.value(),
            heterogeneity_mode=str(self.cb_het.currentData()),
        )
        a = InitialConfig(
            p0_psia=self.sp_p0.value(),
            sw0=self.sp_sw0.value(),
            sg0=self.sp_sg0.value(),
        )
        bc_mode = str(self.cb_bc.currentData())
        b = BoundaryConfig(
            tipe=bc_mode,
            p_batas_psia=self.sp_pb.value() if bc_mode == "constant_pressure" else None,
            sw_batas=self.sp_swb.value() if bc_mode == "constant_pressure" else None,
            sg_batas=self.sp_sgb.value() if bc_mode == "constant_pressure" else None,
        )
        self.configChanged.emit(g, r, a, b)

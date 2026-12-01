"""Overview & Project Dashboard Page."""
from __future__ import annotations

from typing import Optional

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QFrame,
    QGraphicsDropShadowEffect,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
    QHeaderView,
)

from simres_app.core.grid import Connectivity, Grid, Rock, jumlah_koneksi_teori
from simres_app.core.models import ProjectConfig, validate_project_config
from simres_app.core.physics import initial_state, inventori
from simres_app.core.pvt import PVT
from simres_app.ui.theme import (
    ACCENT_PRIMARY,
    BG_RAIL,
    BORDER_STRONG,
    BORDER_SUBTLE,
    COLOR_ERROR,
    COLOR_GAS,
    COLOR_OIL,
    COLOR_SUCCESS,
    COLOR_WARNING,
    COLOR_WATER,
    NEON_CORAL,
    NEON_LIME,
    NEON_VIOLET,
    TEXT_MUTED,
    TEXT_SECONDARY,
    mono_font,
)
from simres_app.ui.widgets.primitives import (
    MetricStrip,
    PageHeader,
    SectionPanel,
    StatusPill,
    make_form_label,
)


class OverviewPage(QWidget):
    """Project summary, initial fluid inventory, quick presets, and pre-run readiness."""

    presetRequested = pyqtSignal(str)  # "5x5" | "25x25" | "50x50"
    projectMetaChanged = pyqtSignal(str, str)
    goToRunRequested = pyqtSignal()
    goToPageRequested = pyqtSignal(str)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._block = False
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.header = PageHeader(
            "Overview",
            "Ringkasan model black-oil 3 fasa, inventori fluida awal, preset grid hingga 50x50, dan kesiapan simulasi.",
        )
        self.status_pill = StatusPill("READY", "ok")
        self.btn_run_now = QPushButton("Run Simulation")
        self.btn_run_now.setProperty("variant", "primary")
        run_glow = QGraphicsDropShadowEffect(self.btn_run_now)
        run_glow.setBlurRadius(22)
        run_glow.setOffset(0, 0)
        run_glow.setColor(QColor(ACCENT_PRIMARY))
        self.btn_run_now.setGraphicsEffect(run_glow)
        self.btn_run_now.clicked.connect(self.goToRunRequested.emit)
        self.header.add_action_widget(self.status_pill)
        self.header.add_action_widget(self.btn_run_now)
        root.addWidget(self.header)

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        body_w = QWidget()
        body = QVBoxLayout(body_w)
        body.setContentsMargins(24, 18, 24, 24)
        body.setSpacing(16)

        # ── 1. Initial Fluid Inventory & Domain Metric Strip ───────────────────
        self.metric_strip = MetricStrip([
            ("ooip", "OOIP (INITIAL OIL)", "STB"),
            ("wip", "WIP (INITIAL WATER)", "STB"),
            ("gip", "GIP (INITIAL GAS)", "scf"),
            ("domain", "GRID / UNKNOWNS", "blocks | 3N eqs"),
            ("wells", "ACTIVE WELLS", "method"),
        ])
        body.addWidget(self.metric_strip)

        # ── 2. Quick Presets Bar ───────────────────────────────────────────────
        preset_panel = SectionPanel(
            "Quick Case Presets",
            "Muat kasus acuan PRD TM6110 (5x5, 25x25) atau kasus resolusi tinggi 50x50 (2.500 blok, 7.500 unknowns).",
        )
        p_row = QHBoxLayout()
        p_row.setSpacing(10)

        preset_colors = (NEON_CORAL, NEON_LIME, NEON_VIOLET)
        for idx, (key, title, desc) in enumerate((
            ("5x5", "PRD Base Case 5x5", "25 blok | 1 sumur -300 STB/d | 30 hari"),
            ("25x25", "PRD Medium 25x25", "625 blok | 1 sumur -300 STB/d | 30 hari"),
            ("50x50", "High-Res Field 50x50", "2.500 blok | 1 prod + 2 inj | 30 hari"),
        )):
            preset_color = preset_colors[idx]
            box = QFrame()
            box.setStyleSheet(
                f"QFrame {{ background: {BG_RAIL}; border: 1px solid {BORDER_SUBTLE}; "
                f"border-top: 2px solid {preset_color}; border-radius: 8px; }}"
                f"QFrame:hover {{ border-color: {preset_color}; }}"
            )
            bl = QVBoxLayout(box)
            bl.setContentsMargins(14, 12, 14, 12)
            bl.setSpacing(6)
            tl = QLabel(title)
            tl.setStyleSheet(f"color: {preset_color}; font-weight: 600; font-size: 10pt; background: transparent; border: none;")
            dl = QLabel(desc)
            dl.setFont(mono_font(8.2))
            dl.setStyleSheet(f"color: {TEXT_MUTED}; background: transparent; border: none;")
            btn = QPushButton(f"Load {key}")
            btn.clicked.connect(lambda _=False, k=key: self.presetRequested.emit(k))
            bl.addWidget(tl)
            bl.addWidget(dl)
            bl.addWidget(btn)
            p_row.addWidget(box, 1)

        preset_panel.body.addLayout(p_row)
        body.addWidget(preset_panel)

        # ── 3. Split Row: Project Identity + Model Snapshot ────────────────────
        mid_row = QHBoxLayout()
        mid_row.setSpacing(16)

        meta_panel = SectionPanel("Project Metadata", "Identitas kasus yang tersimpan di berkas JSON.")
        m_grid = QGridLayout()
        m_grid.setSpacing(10)
        self.ed_name = QLineEdit()
        self.ed_desc = QLineEdit()
        self.ed_name.editingFinished.connect(self._emit_meta)
        self.ed_desc.editingFinished.connect(self._emit_meta)
        m_grid.addWidget(make_form_label("Case Name"), 0, 0)
        m_grid.addWidget(self.ed_name, 0, 1)
        m_grid.addWidget(make_form_label("Description"), 1, 0)
        m_grid.addWidget(self.ed_desc, 1, 1)
        meta_panel.body.addLayout(m_grid)

        # Quick navigation shortcuts
        nav_row = QHBoxLayout()
        nav_row.setSpacing(8)
        for label, key in (
            ("Edit Grid", "grid"),
            ("Edit PVT", "pvt"),
            ("3D Wells", "wells"),
            ("Solver Config", "solver"),
        ):
            b = QPushButton(label)
            b.clicked.connect(lambda _=False, k=key: self.goToPageRequested.emit(k))
            nav_row.addWidget(b)
        nav_row.addStretch(1)
        meta_panel.body.addLayout(nav_row)
        mid_row.addWidget(meta_panel, 3)

        spec_panel = SectionPanel("Model Physics Summary", "Formulasi aktif pada engine numerik.")
        self.lbl_specs = QLabel()
        self.lbl_specs.setFont(mono_font(8.6))
        self.lbl_specs.setStyleSheet(f"color: {TEXT_SECONDARY}; background: transparent;")
        self.lbl_specs.setWordWrap(True)
        spec_panel.body.addWidget(self.lbl_specs)
        mid_row.addWidget(spec_panel, 2)

        body.addLayout(mid_row)

        # ── 4. Pre-Run Validation Checklist ────────────────────────────────────
        val_panel = SectionPanel("Pre-Run Validation Checks", "Verifikasi konsistensi fisik, PVT, relperm, sumur, dan numerik sebelum simulasi.")
        self.val_table = QTableWidget(0, 3)
        self.val_table.setHorizontalHeaderLabels(["Level", "Module", "Message"])
        self.val_table.verticalHeader().setVisible(False)
        self.val_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.val_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.val_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.val_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.val_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.val_table.setMinimumHeight(140)
        val_panel.body.addWidget(self.val_table)
        body.addWidget(val_panel)

        body.addStretch(1)
        scroll.setWidget(body_w)
        root.addWidget(scroll, 1)

    def _emit_meta(self) -> None:
        if not self._block:
            self.projectMetaChanged.emit(self.ed_name.text().strip(), self.ed_desc.text().strip())

    def set_project(self, cfg: ProjectConfig) -> None:
        self._block = True
        self.ed_name.setText(cfg.name)
        self.ed_desc.setText(cfg.description)
        self._block = False

        issues = validate_project_config(cfg)
        errors = [x for x in issues if x["level"] == "error"]
        warns = [x for x in issues if x["level"] == "warning"]

        if errors:
            self.status_pill.set_tone(f"{len(errors)} ERROR", "error")
        elif warns:
            self.status_pill.set_tone(f"{len(warns)} WARNING", "warn")
        else:
            self.status_pill.set_tone("VALIDATED", "ok")

        # Compute initial inventory safely
        try:
            grid = Grid.from_config(cfg.grid)
            rock = Rock(grid, cfg.rock)
            pvt = PVT(cfg.pvt_rows)
            _, p, sw, sg, _ = initial_state(grid, cfg)
            inv = inventori(rock, pvt, p, sw, sg)
            self.metric_strip.set_metric("ooip", f"{inv['OIP'][1]:,.1f}", "STB at std cond", COLOR_OIL)
            self.metric_strip.set_metric("wip", f"{inv['WIP'][1]:,.1f}", "STB at std cond", COLOR_WATER)
            self.metric_strip.set_metric("gip", f"{inv['GIP'][1]:,.1f}", "scf (free + diss.)", COLOR_GAS)
        except Exception as exc:
            self.metric_strip.set_metric("ooip", "ERR", str(exc)[:28], COLOR_ERROR)
            self.metric_strip.set_metric("wip", "-", "Check PVT / Grid")
            self.metric_strip.set_metric("gip", "-", "Check PVT / Grid")

        n_blk = cfg.grid.nx * cfg.grid.ny
        n_conn = jumlah_koneksi_teori(cfg.grid.nx, cfg.grid.ny)
        self.metric_strip.set_metric(
            "domain",
            f"{cfg.grid.nx}x{cfg.grid.ny} ({n_blk:,})",
            f"{3 * n_blk:,} unknowns | {n_conn:,} conns",
        )
        active_w = [w for w in cfg.wells if w.active]
        meth = "Full Newton" if cfg.numerics.nonlinear_method == "newton_raphson" else "Quasi-Newton"
        self.metric_strip.set_metric("wells", f"{len(active_w)} active", f"{meth} | {cfg.time.t_akhir_hari:g} d")

        # Physics summary
        bc_txt = "No-Flow (Closed)" if cfg.boundary.tipe == "no_flow" else f"Const-P ({cfg.boundary.p_batas_psia} psia)"
        pc_txt = "Active" if (cfg.relperm.pcow_max_psi > 0 or cfg.relperm.pcog_max_psi > 0) else "Zero (PRD)"
        rso_max = max((float(r["Rso_scf_STB"]) for r in cfg.pvt_rows), default=0.0)
        self.lbl_specs.setText(
            f"Formulation : 3-Phase Black-Oil Fully Implicit [p, Sw, Sg]\n"
            f"RelPerm     : Corey 2-Phase + Stone Model II (3-Phase)\n"
            f"PVT Source  : {cfg.pvt_source} ({len(cfg.pvt_rows)} pts, Rso_max={rso_max:g})\n"
            f"Boundary    : {bc_txt}\n"
            f"Capillary   : {pc_txt}  |  Rock cr = {cfg.rock.cr_per_psi:.2e} 1/psi\n"
            f"Jacobian    : Vectorized 5-Color Sparse + SuperLU Direct\n"
            f"Time Window : t = 0 -> {cfg.time.t_akhir_hari:g} d (dt0={cfg.time.dt0_hari:g}, max={cfg.time.dt_maks_hari:g})"
        )

        # Populate validation table
        self.val_table.setRowCount(0)
        if not issues:
            self.val_table.insertRow(0)
            i0 = QTableWidgetItem("OK")
            i0.setForeground(self.palette().text())
            i0.setData(Qt.ItemDataRole.ForegroundRole, None)
            self.val_table.setItem(0, 0, i0)
            self.val_table.setItem(0, 1, QTableWidgetItem("All Modules"))
            self.val_table.setItem(0, 2, QTableWidgetItem("Semua parameter valid dan siap dijalankan."))
        else:
            for row_idx, item in enumerate(issues):
                self.val_table.insertRow(row_idx)
                lvl = item["level"].upper()
                c0 = QTableWidgetItem(lvl)
                self.val_table.setItem(row_idx, 0, c0)
                self.val_table.setItem(row_idx, 1, QTableWidgetItem(item["section"]))
                self.val_table.setItem(row_idx, 2, QTableWidgetItem(item["message"]))

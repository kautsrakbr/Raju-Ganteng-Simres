"""Interactive 3D Grid Viewer, Well Placement (Rate & Peaceman BHP), and Connectivity Inspector."""
from __future__ import annotations

from typing import List, Optional

import numpy as np
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from simres_app.core.grid import NAMA_ARAH, TIDAK_ADA, Connectivity, Grid, Rock
from simres_app.core.models import ProjectConfig, WellSpec
from simres_app.core.physics import FlowModel, initial_state, peaceman_well_index
from simres_app.core.pvt import PVT
from simres_app.core.relperm import RelPerm
from simres_app.ui.theme import COLOR_OIL, COLOR_WATER, TEXT_MUTED, TEXT_PRIMARY, TEXT_SECONDARY, mono_font
from simres_app.ui.widgets.grid_viewer_3d import ReservoirGrid3DWidget
from simres_app.ui.widgets.primitives import PageHeader, SectionPanel, guard_wheel, make_form_label


class Wells3DPage(QWidget):
    """3D Grid Viewport (up to 50x50) + Interactive Well Placement + 5-Point Connectivity & Transmissibility Inspector."""

    wellsChanged = pyqtSignal(list)  # list[WellSpec]

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._cfg: Optional[ProjectConfig] = None
        self._wells: List[WellSpec] = []
        self._selected_ij: tuple[int, int] = (3, 3)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.header = PageHeader(
            "3D Grid, Wells & Connectivity (M3 / M8-M10)",
            "Penampil grid 3D responsif (mendukung 50x50), penempatan sumur klik-langsung, dan inspektor konektivitas 5-titik.",
        )
        self.btn_3d = QPushButton("3D Box")
        self.btn_2d = QPushButton("2D Plan")
        self.btn_3d.setCheckable(True); self.btn_3d.setChecked(True); self.btn_3d.setProperty("variant", "segment")
        self.btn_2d.setCheckable(True); self.btn_2d.setProperty("variant", "segment")
        self.chk_grid = QCheckBox("Gridlines"); self.chk_grid.setChecked(True)
        self.chk_conn = QCheckBox("Highlight Connectivity")
        self.btn_reset_cam = QPushButton("Reset Camera")

        self.btn_3d.clicked.connect(lambda: self._set_view("3d_box"))
        self.btn_2d.clicked.connect(lambda: self._set_view("2d_plan"))
        self.chk_grid.toggled.connect(lambda v: self.viewer.set_show_gridlines(v))
        self.chk_conn.toggled.connect(lambda v: self.viewer.set_connectivity_mode(v))
        self.btn_reset_cam.clicked.connect(lambda: self.viewer.reset_camera())

        for w in (self.btn_3d, self.btn_2d, self.chk_grid, self.chk_conn, self.btn_reset_cam):
            self.header.add_action_widget(w)
        root.addWidget(self.header)

        splitter = QSplitter(Qt.Orientation.Horizontal, self)
        splitter.setContentsMargins(16, 14, 16, 16)

        # ── Left: High-Performance 3D Viewport ─────────────────────────────────
        vp_panel = SectionPanel("Interactive Reservoir Viewport", "Klik blok untuk memilih lokasi sumur atau memeriksa koneksi E/W/N/S.")
        self.viewer = ReservoirGrid3DWidget()
        self.viewer.cellClicked.connect(self._on_cell_clicked)
        vp_panel.body.addWidget(self.viewer, 1)
        splitter.addWidget(vp_panel)

        # ── Right: Tabs for Well Placement & Connectivity Inspector ────────────
        tabs = QTabWidget()
        tabs.setMinimumWidth(380)

        # Tab 1: Well Placement
        well_tab = QWidget()
        wl = QVBoxLayout(well_tab)
        wl.setContentsMargins(12, 12, 12, 12)
        wl.setSpacing(10)

        self.well_table = QTableWidget(0, 6)
        self.well_table.setHorizontalHeaderLabels(["Name", "(i, j)", "Type", "Control", "Target", "Active"])
        self.well_table.verticalHeader().setVisible(False)
        self.well_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.well_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.well_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.well_table.itemSelectionChanged.connect(self._on_well_row_selected)
        self.well_table.setMaximumHeight(175)
        wl.addWidget(self.well_table)

        form_panel = SectionPanel("Well Editor", "Klik sel pada grid 3D/2D untuk mengisi koordinat (i, j) otomatis.")
        fg = QGridLayout()
        fg.setSpacing(8)

        self.ed_wname = QLineEdit("PROD-1")
        self.sp_wi = QSpinBox(); self.sp_wi.setRange(1, 80)
        self.sp_wj = QSpinBox(); self.sp_wj.setRange(1, 80)
        self.cb_wtype = QComboBox()
        self.cb_wtype.addItem("Producer (q < 0)", "producer")
        self.cb_wtype.addItem("Injector (q > 0)", "injector")
        self.cb_wctrl = QComboBox()
        self.cb_wctrl.addItem("Fixed Rate (PRD Standard)", "fixed_rate")
        self.cb_wctrl.addItem("BHP Controlled (Peaceman WI)", "bhp")
        self.sp_qo = QDoubleSpinBox(); self.sp_qo.setRange(-50000, 50000); self.sp_qo.setDecimals(1); self.sp_qo.setSuffix(" STB/d")
        self.sp_qw = QDoubleSpinBox(); self.sp_qw.setRange(-50000, 50000); self.sp_qw.setDecimals(1); self.sp_qw.setSuffix(" STB/d")
        self.sp_qg = QDoubleSpinBox(); self.sp_qg.setRange(-1e7, 1e7); self.sp_qg.setDecimals(1); self.sp_qg.setSuffix(" scf/d")
        self.sp_bhp = QDoubleSpinBox(); self.sp_bhp.setRange(100, 12000); self.sp_bhp.setDecimals(1); self.sp_bhp.setSuffix(" psia")
        self.sp_rw = QDoubleSpinBox(); self.sp_rw.setRange(0.05, 5.0); self.sp_rw.setDecimals(3); self.sp_rw.setValue(0.35); self.sp_rw.setSuffix(" ft")
        self.sp_skin = QDoubleSpinBox(); self.sp_skin.setRange(-5.0, 50.0); self.sp_skin.setDecimals(2); self.sp_skin.setValue(0.0)
        self.chk_active = QCheckBox("Well Active"); self.chk_active.setChecked(True)
        guard_wheel(self.sp_wi, self.sp_wj, self.cb_wtype, self.cb_wctrl, self.sp_qo, self.sp_qw, self.sp_qg, self.sp_bhp, self.sp_rw, self.sp_skin)
        self.cb_wctrl.currentIndexChanged.connect(self._sync_well_mode_fields)

        fg.addWidget(make_form_label("Name"), 0, 0); fg.addWidget(self.ed_wname, 0, 1)
        ij_row = QHBoxLayout()
        ij_row.addWidget(self.sp_wi); ij_row.addWidget(self.sp_wj)
        fg.addWidget(make_form_label("Cell (i, j)"), 1, 0); fg.addLayout(ij_row, 1, 1)
        fg.addWidget(make_form_label("Well Type"), 2, 0); fg.addWidget(self.cb_wtype, 2, 1)
        fg.addWidget(make_form_label("Control Mode"), 3, 0); fg.addWidget(self.cb_wctrl, 3, 1)
        fg.addWidget(make_form_label("Oil Rate qo"), 4, 0); fg.addWidget(self.sp_qo, 4, 1)
        fg.addWidget(make_form_label("Water Rate qw"), 5, 0); fg.addWidget(self.sp_qw, 5, 1)
        fg.addWidget(make_form_label("Gas Rate qg"), 6, 0); fg.addWidget(self.sp_qg, 6, 1)
        fg.addWidget(make_form_label("Target BHP pwf"), 7, 0); fg.addWidget(self.sp_bhp, 7, 1)
        fg.addWidget(make_form_label("Wellbore rw"), 8, 0); fg.addWidget(self.sp_rw, 8, 1)
        fg.addWidget(make_form_label("Skin Factor s"), 9, 0); fg.addWidget(self.sp_skin, 9, 1)
        fg.addWidget(self.chk_active, 10, 1)
        form_panel.body.addLayout(fg)

        brow = QHBoxLayout()
        brow.setSpacing(6)
        btn_add = QPushButton("Add Well")
        btn_add.setProperty("variant", "primary")
        btn_upd = QPushButton("Update Selected")
        btn_del = QPushButton("Remove")
        btn_del.setProperty("variant", "danger")
        btn_center = QPushButton("Place Center")
        btn_add.clicked.connect(self._add_well)
        btn_upd.clicked.connect(self._update_selected_well)
        btn_del.clicked.connect(self._delete_selected_well)
        btn_center.clicked.connect(self._place_center)
        for b in (btn_add, btn_upd, btn_center, btn_del):
            brow.addWidget(b)
        form_panel.body.addLayout(brow)

        wl.addWidget(form_panel)
        wl.addStretch(1)
        tabs.addTab(well_tab, "Well Placement")

        # Tab 2: Connectivity & Transmissibility Inspector
        conn_tab = QWidget()
        cl = QVBoxLayout(conn_tab)
        cl.setContentsMargins(12, 12, 12, 12)
        cl.setSpacing(10)

        self.lbl_cell_info = QLabel("Klik blok pada viewport 3D untuk melihat detail blok & konektivitas.")
        self.lbl_cell_info.setFont(mono_font(8.6))
        self.lbl_cell_info.setStyleSheet(f"color: {TEXT_PRIMARY}; background: transparent;")
        self.lbl_cell_info.setWordWrap(True)
        cl.addWidget(self.lbl_cell_info)

        self.conn_table = QTableWidget(0, 6)
        self.conn_table.setHorizontalHeaderLabels(["Dir", "Neighbor", "G (rb.cP/d/psi)", "To", "Tw", "Tg"])
        self.conn_table.verticalHeader().setVisible(False)
        self.conn_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.conn_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        cl.addWidget(self.conn_table, 1)
        tabs.addTab(conn_tab, "Connectivity && T")

        tabs.currentChanged.connect(self._on_tab_changed)

        splitter.addWidget(tabs)
        splitter.setSizes([760, 440])
        root.addWidget(splitter, 1)
        self._sync_well_mode_fields()

    def _set_view(self, mode: str) -> None:
        self.btn_3d.setChecked(mode == "3d_box")
        self.btn_2d.setChecked(mode == "2d_plan")
        self.viewer.set_view_mode(mode)

    def _on_tab_changed(self, idx: int) -> None:
        if idx == 1:
            self.chk_conn.setChecked(True)
            self._inspect_cell(*self._selected_ij)

    def _sync_well_mode_fields(self) -> None:
        is_bhp = self.cb_wctrl.currentData() == "bhp"
        self.sp_qo.setEnabled(not is_bhp)
        self.sp_qw.setEnabled(not is_bhp)
        self.sp_qg.setEnabled(not is_bhp)
        self.sp_bhp.setEnabled(is_bhp)
        self.sp_rw.setEnabled(is_bhp)
        self.sp_skin.setEnabled(is_bhp)

    def set_project(self, cfg: ProjectConfig) -> None:
        self._cfg = cfg
        self._wells = [WellSpec(**w.__dict__) for w in cfg.wells]
        self.sp_wi.setRange(1, cfg.grid.nx)
        self.sp_wj.setRange(1, cfg.grid.ny)
        self.viewer.set_grid_geometry(cfg.grid.nx, cfg.grid.ny, cfg.grid.dx_ft, cfg.grid.dy_ft, cfg.grid.h_ft)
        self.viewer.set_wells(self._wells)

        # Show permeability field if heterogeneous, otherwise clean neutral grid
        grid = Grid.from_config(cfg.grid)
        rock = Rock(grid, cfg.rock)
        if cfg.rock.heterogeneity_mode != "homogeneous":
            self.viewer.set_field(
                rock.kx.reshape(cfg.grid.ny, cfg.grid.nx),
                label="Permeability kx",
                unit="mD",
                cmap="viridis",
            )
        else:
            self.viewer.set_field(None)

        ci, cj = cfg.center_ij()
        self._selected_ij = (ci, cj)
        self.viewer.set_selected_cell(ci, cj)
        self._refresh_well_table()
        if self._wells:
            self.well_table.selectRow(0)
        self._inspect_cell(ci, cj)

    def _refresh_well_table(self) -> None:
        self.well_table.setRowCount(len(self._wells))
        for r, w in enumerate(self._wells):
            target = f"BHP {w.bhp_psia:g}" if w.control_mode == "bhp" else f"qo={w.qo_stb_day:g}, qw={w.qw_stb_day:g}"
            vals = [w.name, f"({w.i}, {w.j})", w.well_type, w.control_mode, target, "Yes" if w.active else "No"]
            for c, txt in enumerate(vals):
                self.well_table.setItem(r, c, QTableWidgetItem(txt))

    def _on_well_row_selected(self) -> None:
        row = self.well_table.currentRow()
        if 0 <= row < len(self._wells):
            w = self._wells[row]
            self.ed_wname.setText(w.name)
            self.sp_wi.setValue(w.i)
            self.sp_wj.setValue(w.j)
            self.cb_wtype.setCurrentIndex(max(0, self.cb_wtype.findData(w.well_type)))
            self.cb_wctrl.setCurrentIndex(max(0, self.cb_wctrl.findData(w.control_mode)))
            self.sp_qo.setValue(w.qo_stb_day)
            self.sp_qw.setValue(w.qw_stb_day)
            self.sp_qg.setValue(w.qg_scf_day)
            self.sp_bhp.setValue(w.bhp_psia)
            self.sp_rw.setValue(w.rw_ft)
            self.sp_skin.setValue(w.skin)
            self.chk_active.setChecked(w.active)
            self._selected_ij = (w.i, w.j)
            self.viewer.set_selected_cell(w.i, w.j)
            self._inspect_cell(w.i, w.j)

    def _on_cell_clicked(self, i: int, j: int) -> None:
        self._selected_ij = (i, j)
        self.sp_wi.setValue(i)
        self.sp_wj.setValue(j)
        self._inspect_cell(i, j)

    def _well_from_form(self) -> WellSpec:
        return WellSpec(
            name=self.ed_wname.text().strip() or f"WELL-{len(self._wells) + 1}",
            i=self.sp_wi.value(),
            j=self.sp_wj.value(),
            k=1,
            well_type=str(self.cb_wtype.currentData()),
            control_mode=str(self.cb_wctrl.currentData()),
            qo_stb_day=self.sp_qo.value(),
            qw_stb_day=self.sp_qw.value(),
            qg_scf_day=self.sp_qg.value(),
            bhp_psia=self.sp_bhp.value(),
            rw_ft=self.sp_rw.value(),
            skin=self.sp_skin.value(),
            active=self.chk_active.isChecked(),
        )

    def _add_well(self) -> None:
        w = self._well_from_form()
        # Avoid duplicate default name
        existing = {x.name for x in self._wells}
        if w.name in existing:
            w.name = f"{w.name}_{len(self._wells) + 1}"
        self._wells.append(w)
        self._commit_wells()

    def _update_selected_well(self) -> None:
        row = self.well_table.currentRow()
        if 0 <= row < len(self._wells):
            self._wells[row] = self._well_from_form()
            self._commit_wells()

    def _delete_selected_well(self) -> None:
        row = self.well_table.currentRow()
        if 0 <= row < len(self._wells):
            self._wells.pop(row)
            self._commit_wells()

    def _place_center(self) -> None:
        if self._cfg is None:
            return
        ci, cj = self._cfg.center_ij()
        self.sp_wi.setValue(ci)
        self.sp_wj.setValue(cj)
        self.viewer.set_selected_cell(ci, cj)
        self._inspect_cell(ci, cj)

    def _commit_wells(self) -> None:
        self._refresh_well_table()
        self.viewer.set_wells(self._wells)
        self.wellsChanged.emit([WellSpec(**w.__dict__) for w in self._wells])

    def _inspect_cell(self, i: int, j: int) -> None:
        if self._cfg is None:
            return
        try:
            grid = Grid.from_config(self._cfg.grid)
            conn = Connectivity(grid)
            rock = Rock(grid, self._cfg.rock)
            pvt = PVT(self._cfg.pvt_rows)
            rp = RelPerm(self._cfg.relperm)
            flow = FlowModel(grid, conn, rock, pvt, rp)
            _, p, sw, sg, _ = initial_state(grid, self._cfg)
            T = flow.transmissibility(p, sw, sg)
            b = grid.indeks(i, j)
            vp_b = float(rock.vp(p)[b])
            wi_est = peaceman_well_index(grid, rock, WellSpec(i=i, j=j, rw_ft=self.sp_rw.value(), skin=self.sp_skin.value()))

            n_nb = int(conn.jumlah_tetangga()[b])
            self.lbl_cell_info.setText(
                f"Block #{b + 1}  (i={i}, j={j})   |   Neighbors: {n_nb}/4\n"
                f"phi = {rock.phi[b]:.4f}   kx = {rock.kx[b]:.2f} mD   ky = {rock.ky[b]:.2f} mD\n"
                f"Vp(p0) = {vp_b:,.2f} rb   |   Peaceman WI = {wi_est:.4f} rb.cP/(d.psi)"
            )

            # Build connection lookup
            conn_map = {}
            for k_idx in range(conn.n_koneksi):
                a1, a2 = int(conn.k_blok1[k_idx]), int(conn.k_blok2[k_idx])
                conn_map[(a1, a2)] = k_idx
                conn_map[(a2, a1)] = k_idx

            self.conn_table.setRowCount(4)
            for d_idx, d_name in enumerate(NAMA_ARAH):
                nb = int(conn.tetangga[b, d_idx])
                self.conn_table.setItem(d_idx, 0, QTableWidgetItem(d_name))
                if nb == TIDAK_ADA:
                    self.conn_table.setItem(d_idx, 1, QTableWidgetItem("Boundary"))
                    for c_i in range(2, 6):
                        self.conn_table.setItem(d_idx, c_i, QTableWidgetItem("-"))
                else:
                    ni, nj = grid.ij_dari_indeks(nb)
                    k_idx = conn_map[(b, nb)]
                    self.conn_table.setItem(d_idx, 1, QTableWidgetItem(f"#{nb + 1} ({ni},{nj})"))
                    self.conn_table.setItem(d_idx, 2, QTableWidgetItem(f"{flow.geom[k_idx]:.4f}"))
                    self.conn_table.setItem(d_idx, 3, QTableWidgetItem(f"{T['o'][k_idx]:.4f}"))
                    self.conn_table.setItem(d_idx, 4, QTableWidgetItem(f"{T['w'][k_idx]:.4f}"))
                    self.conn_table.setItem(d_idx, 5, QTableWidgetItem(f"{T['g'][k_idx]:.4f}"))
        except Exception as exc:
            self.lbl_cell_info.setText(f"Inspector unavailable: {exc}")

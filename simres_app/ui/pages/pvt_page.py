"""Fluid PVT Table, Synthetic Generator (PRD Appendix C), Plots, and Live Interpolator."""
from __future__ import annotations

from typing import Dict, List, Optional

import numpy as np
from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import (
    QDoubleSpinBox,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)
from PyQt6.QtCore import Qt

from simres_app.core.models import ProjectConfig
from simres_app.core.pvt import (
    CSV_HEADER,
    PVT,
    PvtRangeError,
    generate_synthetic_pvt_rows,
    load_pvt_csv,
    save_pvt_csv,
    validate_pvt_rows,
)
from simres_app.ui.theme import (
    COLOR_ERROR,
    COLOR_GAS,
    COLOR_OIL,
    COLOR_SUCCESS,
    COLOR_WATER,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    mono_font,
)
from simres_app.ui.widgets.primitives import PageHeader, SectionPanel, StatusPill, guard_wheel, make_form_label
from simres_app.ui.widgets.scientific_plot import ScientificChart, SeriesSpec


class PVTPage(QWidget):
    """Editable 3-phase PVT table with CSV I/O, synthetic generator, plots, and interpolation probe."""

    pvtChanged = pyqtSignal(list, str)  # rows, source_label

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._block = False
        self._rows: List[Dict[str, float]] = generate_synthetic_pvt_rows()
        self._source: str = "PRD Appendix C Synthetic PVT"

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.header = PageHeader(
            "Fluid PVT Properties (M5 / M6)",
            "Tabel PVT 3 fasa dengan interpolasi linear ketat (tanpa ekstrapolasi diam-diam) dan generator sintetik Lampiran C PRD.",
        )
        self.pill = StatusPill("10 POINTS", "ok")
        self.btn_import = QPushButton("Import CSV")
        self.btn_export = QPushButton("Export CSV")
        self.btn_reset_prd = QPushButton("PRD Synthetic")
        self.btn_rso_demo = QPushButton("With Rso > 0")
        self.btn_apply = QPushButton("Apply PVT")
        self.btn_apply.setProperty("variant", "primary")

        self.btn_import.clicked.connect(self._import_csv)
        self.btn_export.clicked.connect(self._export_csv)
        self.btn_reset_prd.clicked.connect(lambda: self._load_synthetic(rso_max=0.0, label="PRD Appendix C Synthetic PVT"))
        self.btn_rso_demo.clicked.connect(lambda: self._load_synthetic(rso_max=450.0, label="Synthetic PVT with Dissolved Gas (Rso)"))
        self.btn_apply.clicked.connect(self._apply_table)

        for w in (self.pill, self.btn_import, self.btn_export, self.btn_reset_prd, self.btn_rso_demo, self.btn_apply):
            self.header.add_action_widget(w)
        root.addWidget(self.header)

        # Main splitter: Left table + probe, Right 3 scientific charts
        splitter = QSplitter(Qt.Orientation.Horizontal, self)
        splitter.setContentsMargins(16, 14, 16, 16)

        # ── Left side: Table + Row controls + Live Interpolator ────────────────
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(8, 0, 8, 0)
        ll.setSpacing(12)

        tbl_panel = SectionPanel("Tabulated PVT Data", "Edit langsung nilai pada sel; tekanan harus naik monoton.")
        btn_row = QHBoxLayout()
        btn_add = QPushButton("+ Add Row")
        btn_del = QPushButton("- Remove Selected")
        btn_add.clicked.connect(self._add_row)
        btn_del.clicked.connect(self._remove_row)
        btn_row.addWidget(btn_add)
        btn_row.addWidget(btn_del)
        btn_row.addStretch(1)
        tbl_panel.body.addLayout(btn_row)

        self.table = QTableWidget(0, len(CSV_HEADER))
        self.table.setHorizontalHeaderLabels([
            "p (psia)", "Bo (rb/STB)", "Bw (rb/STB)", "Bg (rb/scf)",
            "mu_o (cP)", "mu_w (cP)", "mu_g (cP)", "Rso (scf/STB)",
        ])
        self.table.verticalHeader().setVisible(False)
        self.table.setAlternatingRowColors(True)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        tbl_panel.body.addWidget(self.table, 1)
        ll.addWidget(tbl_panel, 3)

        # Interpolation probe
        probe_panel = SectionPanel("M6 Live Linear Interpolation Evaluator", "Uji evaluasi get_pvt(p) dan deteksi PvtRangeError di luar rentang tabel.")
        pg = QHBoxLayout()
        pg.setSpacing(10)
        pg.addWidget(make_form_label("Query p:"))
        self.sp_probe = QDoubleSpinBox()
        self.sp_probe.setRange(0.0, 15000.0)
        self.sp_probe.setDecimals(1)
        self.sp_probe.setValue(2750.0)
        self.sp_probe.setSuffix(" psia")
        self.sp_probe.setSingleStep(50.0)
        guard_wheel(self.sp_probe)
        self.sp_probe.valueChanged.connect(self._update_probe)
        pg.addWidget(self.sp_probe)
        pg.addStretch(1)
        probe_panel.body.addLayout(pg)

        self.lbl_probe = QLabel()
        self.lbl_probe.setFont(mono_font(8.6))
        self.lbl_probe.setStyleSheet(f"color: {TEXT_SECONDARY}; background: transparent;")
        self.lbl_probe.setWordWrap(True)
        probe_panel.body.addWidget(self.lbl_probe)
        ll.addWidget(probe_panel, 1)

        splitter.addWidget(left)

        # ── Right side: 3 Interactive Charts ───────────────────────────────────
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(8, 0, 8, 0)
        rl.setSpacing(10)

        self.chart_bo_bw = ScientificChart("Oil & Water FVF (Bo, Bw)", "Pressure (psia)", "FVF (rb/STB)")
        self.chart_bg = ScientificChart("Gas Formation Volume Factor (Bg)", "Pressure (psia)", "Bg (rb/scf)")
        self.chart_mu_rso = ScientificChart("Phase Viscosities & Solution Gas (Rso)", "Pressure (psia)", "mu (cP) / Rso")
        rl.addWidget(self.chart_bo_bw, 1)
        rl.addWidget(self.chart_bg, 1)
        rl.addWidget(self.chart_mu_rso, 1)
        splitter.addWidget(right)
        splitter.setSizes([640, 560])

        root.addWidget(splitter, 1)

    def set_project(self, cfg: ProjectConfig) -> None:
        self._rows = [dict(r) for r in cfg.pvt_rows]
        self._source = cfg.pvt_source
        self._populate_table()
        self._refresh_plots_and_probe()

    def _populate_table(self) -> None:
        self._block = True
        self.table.setRowCount(len(self._rows))
        for r_i, row in enumerate(self._rows):
            for c_i, col in enumerate(CSV_HEADER):
                val = float(row[col])
                txt = f"{val:.6g}" if abs(val) >= 1e-3 or val == 0 else f"{val:.6e}"
                self.table.setItem(r_i, c_i, QTableWidgetItem(txt))
        self._block = False

    def _read_table_rows(self) -> List[Dict[str, float]]:
        rows: List[Dict[str, float]] = []
        for r_i in range(self.table.rowCount()):
            d: Dict[str, float] = {}
            for c_i, col in enumerate(CSV_HEADER):
                item = self.table.item(r_i, c_i)
                if item is None or not item.text().strip():
                    raise ValueError(f"Sel kosong pada baris {r_i + 1}, kolom {col}.")
                d[col] = float(item.text().strip())
            rows.append(d)
        return rows

    def _apply_table(self) -> None:
        try:
            rows = self._read_table_rows()
        except ValueError as exc:
            QMessageBox.warning(self, "PVT Error", str(exc))
            return
        errs = validate_pvt_rows(rows)
        if errs:
            QMessageBox.warning(self, "PVT Validation Failed", "\n".join(errs[:8]))
            return
        self._rows = rows
        self._refresh_plots_and_probe()
        self.pvtChanged.emit(self._rows, self._source)

    def _add_row(self) -> None:
        r = self.table.rowCount()
        self.table.insertRow(r)
        last_p = 5000.0
        if r > 0 and self.table.item(r - 1, 0):
            try:
                last_p = float(self.table.item(r - 1, 0).text()) + 500.0
            except ValueError:
                pass
        defaults = [last_p, 1.18, 0.99, 0.0006, 0.8, 0.5, 0.02, 0.0]
        for c_i, v in enumerate(defaults):
            self.table.setItem(r, c_i, QTableWidgetItem(f"{v:.6g}"))

    def _remove_row(self) -> None:
        row = self.table.currentRow()
        if row >= 0 and self.table.rowCount() > 2:
            self.table.removeRow(row)

    def _load_synthetic(self, rso_max: float, label: str) -> None:
        self._rows = generate_synthetic_pvt_rows(rso_max=rso_max)
        self._source = label
        self._populate_table()
        self._refresh_plots_and_probe()
        self.pvtChanged.emit(self._rows, self._source)

    def _import_csv(self) -> None:
        fp, _ = QFileDialog.getOpenFileName(self, "Import PVT CSV", "", "CSV Files (*.csv)")
        if not fp:
            return
        try:
            rows = load_pvt_csv(fp)
            errs = validate_pvt_rows(rows)
            if errs:
                raise ValueError("\n".join(errs[:6]))
        except Exception as exc:
            QMessageBox.warning(self, "Import PVT CSV", f"Gagal memuat CSV: {exc}")
            return
        self._rows = rows
        self._source = fp.split("/")[-1].split("\\")[-1]
        self._populate_table()
        self._refresh_plots_and_probe()
        self.pvtChanged.emit(self._rows, self._source)

    def _export_csv(self) -> None:
        fp, _ = QFileDialog.getSaveFileName(self, "Export PVT CSV", "pvt_table.csv", "CSV Files (*.csv)")
        if not fp:
            return
        try:
            rows = self._read_table_rows()
            save_pvt_csv(rows, fp)
        except Exception as exc:
            QMessageBox.warning(self, "Export PVT CSV", f"Gagal menyimpan CSV: {exc}")

    def _refresh_plots_and_probe(self) -> None:
        errs = validate_pvt_rows(self._rows)
        if errs:
            self.pill.set_tone("INVALID", "error")
            return
        pvt = PVT(self._rows)
        self.pill.set_tone(f"{len(self._rows)} PTS | [{pvt.p_min:g}-{pvt.p_maks:g}]", "ok")

        p_dense = np.linspace(pvt.p_min, pvt.p_maks, 120)
        self.chart_bo_bw.set_series([
            SeriesSpec("Bo (rb/STB)", pvt.p, pvt.y["Bo"], COLOR_OIL, markers=True),
            SeriesSpec("Bw (rb/STB)", pvt.p, pvt.y["Bw"], COLOR_WATER, markers=True),
        ])
        self.chart_bg.set_series([
            SeriesSpec("Bg (rb/scf)", p_dense, pvt.Bg(p_dense), COLOR_GAS, markers=False),
            SeriesSpec("Table Pts", pvt.p, pvt.y["Bg"], TEXT_PRIMARY, dashed=True, markers=True, line_width=1.0),
        ])
        mu_series = [
            SeriesSpec("mu_o (cP)", pvt.p, pvt.y["muo"], COLOR_OIL, markers=True),
            SeriesSpec("mu_w (cP)", pvt.p, pvt.y["muw"], COLOR_WATER, markers=True),
            SeriesSpec("mu_g (cP)", pvt.p, pvt.y["mug"], COLOR_GAS, markers=True),
        ]
        if float(np.max(pvt.y["Rso"])) > 0.0:
            mu_series.append(SeriesSpec("Rso/1000", pvt.p, pvt.y["Rso"] / 1000.0, "#B8A4E3", dashed=True, markers=True))
        self.chart_mu_rso.set_series(mu_series)
        self._update_probe()

    def _update_probe(self) -> None:
        try:
            pvt = PVT(self._rows)
            p_q = self.sp_probe.value()
            props = pvt.semua(p_q)
            self.chart_bo_bw.set_cursor_x(p_q)
            self.chart_bg.set_cursor_x(p_q)
            self.chart_mu_rso.set_cursor_x(p_q)
            self.lbl_probe.setStyleSheet(f"color: {TEXT_PRIMARY}; background: transparent;")
            self.lbl_probe.setText(
                f"Bo = {props['Bo']:.6f} rb/STB   (dBo/dp = {pvt.dBo(p_q):.3e})\n"
                f"Bw = {props['Bw']:.6f} rb/STB   (dBw/dp = {pvt.dBw(p_q):.3e})\n"
                f"Bg = {props['Bg']:.6e} rb/scf  (dBg/dp = {pvt.dBg(p_q):.3e})\n"
                f"mu_o = {props['muo']:.4f} cP  |  mu_w = {props['muw']:.4f} cP  |  mu_g = {props['mug']:.4f} cP  |  Rso = {props['Rso']:.2f} scf/STB"
            )
        except PvtRangeError as exc:
            self.lbl_probe.setStyleSheet(f"color: {COLOR_ERROR}; background: transparent;")
            self.lbl_probe.setText(f"PvtRangeError (Rejected per PRD M6): {exc}")
        except Exception as exc:
            self.lbl_probe.setStyleSheet(f"color: {COLOR_ERROR}; background: transparent;")
            self.lbl_probe.setText(str(exc))

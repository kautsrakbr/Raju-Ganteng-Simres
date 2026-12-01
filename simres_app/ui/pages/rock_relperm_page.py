"""Rock & 3-Phase Relative Permeability Page (Corey 2-Phase + Stone Model II)."""
from __future__ import annotations

from typing import Optional

import numpy as np
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QDoubleSpinBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from simres_app.core.models import ProjectConfig
from simres_app.core.relperm import RelPerm, RelPermParams
from simres_app.ui.theme import COLOR_ERROR, COLOR_GAS, COLOR_OIL, COLOR_WATER, TEXT_PRIMARY, TEXT_SECONDARY, mono_font
from simres_app.ui.widgets.primitives import PageHeader, SectionPanel, guard_wheel, make_form_label
from simres_app.ui.widgets.scientific_plot import RasterHeatmapWidget, ScientificChart, SeriesSpec


class RockRelPermPage(QWidget):
    """Corey 2-phase curves, Stone Model II 3-phase map, capillary pressure option, and point probe."""

    relpermChanged = pyqtSignal(object)  # RelPermParams

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._block = True

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.header = PageHeader(
            "Relative Permeability (M7: Corey + Stone II)",
            "Kurva 2-fasa Corey (Oil-Water, Gas-Oil) dan interpolasi 3-fasa Stone Model II untuk kro(Sw, Sg).",
        )
        self.btn_reset = QPushButton("Reset PRD Defaults")
        self.btn_apply = QPushButton("Apply RelPerm")
        self.btn_apply.setProperty("variant", "primary")
        self.btn_reset.clicked.connect(self._reset_defaults)
        self.btn_apply.clicked.connect(self._emit_changes)
        self.header.add_action_widget(self.btn_reset)
        self.header.add_action_widget(self.btn_apply)
        root.addWidget(self.header)

        splitter = QSplitter(Qt.Orientation.Horizontal, self)
        splitter.setContentsMargins(16, 14, 16, 16)

        # ── Left: Parameters & Point Evaluator ─────────────────────────────────
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(8, 0, 8, 0)
        ll.setSpacing(12)

        p_panel = SectionPanel("Corey Endpoint & Exponent Parameters", "Saturasi residual/kritis, maksimum kr, dan eksponen.")
        g = QGridLayout()
        g.setSpacing(8)

        def mk_spin(lo: float, hi: float, step: float, dec: int = 3) -> QDoubleSpinBox:
            s = QDoubleSpinBox()
            s.setRange(lo, hi)
            s.setSingleStep(step)
            s.setDecimals(dec)
            guard_wheel(s)
            s.valueChanged.connect(self._refresh_visuals)
            return s

        self.sp_swc = mk_spin(0.0, 0.8, 0.01)
        self.sp_sorw = mk_spin(0.0, 0.8, 0.01)
        self.sp_sorg = mk_spin(0.0, 0.8, 0.01)
        self.sp_sgc = mk_spin(0.0, 0.8, 0.01)
        self.sp_krwmax = mk_spin(0.01, 1.0, 0.05)
        self.sp_krgmax = mk_spin(0.01, 1.0, 0.05)
        self.sp_kromax = mk_spin(0.01, 1.0, 0.05)
        self.sp_nw = mk_spin(0.2, 8.0, 0.1, 2)
        self.sp_ng = mk_spin(0.2, 8.0, 0.1, 2)
        self.sp_no = mk_spin(0.2, 8.0, 0.1, 2)
        self.sp_pcow = mk_spin(0.0, 200.0, 1.0, 2); self.sp_pcow.setSuffix(" psi")
        self.sp_pcog = mk_spin(0.0, 200.0, 1.0, 2); self.sp_pcog.setSuffix(" psi")

        fields = [
            ("Swc (connate water)", self.sp_swc),
            ("Sorw (residual oil-water)", self.sp_sorw),
            ("Sorg (residual oil-gas)", self.sp_sorg),
            ("Sgc (critical gas)", self.sp_sgc),
            ("krw_max", self.sp_krwmax),
            ("krg_max", self.sp_krgmax),
            ("kro_max (krocw)", self.sp_kromax),
            ("Exponent n_w", self.sp_nw),
            ("Exponent n_g", self.sp_ng),
            ("Exponent n_o", self.sp_no),
            ("Pc_ow max (0 = PRD)", self.sp_pcow),
            ("Pc_og max (0 = PRD)", self.sp_pcog),
        ]
        for idx, (lbl, sp) in enumerate(fields):
            g.addWidget(make_form_label(lbl), idx, 0)
            g.addWidget(sp, idx, 1)
        p_panel.body.addLayout(g)
        ll.addWidget(p_panel)

        # Stone II point probe
        probe_panel = SectionPanel("Stone Model II Point Evaluator", "Evaluasi krw, kro, krg pada titik saturasi (Sw, Sg).")
        pg = QGridLayout()
        pg.setSpacing(8)
        self.sp_qsw = mk_spin(0.0, 1.0, 0.02); self.sp_qsw.setValue(0.25)
        self.sp_qsg = mk_spin(0.0, 1.0, 0.02); self.sp_qsg.setValue(0.05)
        pg.addWidget(make_form_label("Query Sw"), 0, 0); pg.addWidget(self.sp_qsw, 0, 1)
        pg.addWidget(make_form_label("Query Sg"), 1, 0); pg.addWidget(self.sp_qsg, 1, 1)
        probe_panel.body.addLayout(pg)

        self.lbl_probe = QLabel()
        self.lbl_probe.setFont(mono_font(8.6))
        self.lbl_probe.setStyleSheet(f"color: {TEXT_PRIMARY}; background: transparent;")
        self.lbl_probe.setWordWrap(True)
        probe_panel.body.addWidget(self.lbl_probe)
        ll.addWidget(probe_panel)
        ll.addStretch(1)

        splitter.addWidget(left)

        # ── Right: 2-Phase Corey Curves + Stone II Contour Map ─────────────────
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(8, 0, 8, 0)
        rl.setSpacing(10)

        top_charts = QHBoxLayout()
        top_charts.setSpacing(10)
        self.chart_ow = ScientificChart("Oil-Water System (Corey)", "Water Saturation Sw (frac)", "kr (frac)")
        self.chart_og = ScientificChart("Gas-Oil System (Corey)", "Gas Saturation Sg (frac)", "kr (frac)")
        top_charts.addWidget(self.chart_ow, 1)
        top_charts.addWidget(self.chart_og, 1)
        rl.addLayout(top_charts, 1)

        self.stone_map = RasterHeatmapWidget(
            "3-Phase Stone Model II Map: kro(Sw, Sg)  [X: Sw 0..1, Y: Sg 0..1, triangle Sw + Sg <= 1]",
        )
        rl.addWidget(self.stone_map, 1)

        splitter.addWidget(right)
        splitter.setSizes([380, 820])
        root.addWidget(splitter, 1)
        self._block = False

    def _current_params(self) -> RelPermParams:
        return RelPermParams(
            swc=self.sp_swc.value(),
            sorw=self.sp_sorw.value(),
            sorg=self.sp_sorg.value(),
            sgc=self.sp_sgc.value(),
            krw_maks=self.sp_krwmax.value(),
            krg_maks=self.sp_krgmax.value(),
            kro_maks=self.sp_kromax.value(),
            n_w=self.sp_nw.value(),
            n_g=self.sp_ng.value(),
            n_o=self.sp_no.value(),
            pcow_max_psi=self.sp_pcow.value(),
            pcog_max_psi=self.sp_pcog.value(),
        )

    def _reset_defaults(self) -> None:
        p = RelPermParams()
        self._load_params(p)
        self.relpermChanged.emit(p)

    def _load_params(self, p: RelPermParams) -> None:
        self._block = True
        self.sp_swc.setValue(p.swc)
        self.sp_sorw.setValue(p.sorw)
        self.sp_sorg.setValue(p.sorg)
        self.sp_sgc.setValue(p.sgc)
        self.sp_krwmax.setValue(p.krw_maks)
        self.sp_krgmax.setValue(p.krg_maks)
        self.sp_kromax.setValue(p.kro_maks)
        self.sp_nw.setValue(p.n_w)
        self.sp_ng.setValue(p.n_g)
        self.sp_no.setValue(p.n_o)
        self.sp_pcow.setValue(p.pcow_max_psi)
        self.sp_pcog.setValue(p.pcog_max_psi)
        self._block = False
        self._refresh_visuals()

    def set_project(self, cfg: ProjectConfig) -> None:
        self._load_params(cfg.relperm)

    def _emit_changes(self) -> None:
        p = self._current_params()
        errs = p.validate()
        if errs:
            self.lbl_probe.setStyleSheet(f"color: {COLOR_ERROR}; background: transparent;")
            self.lbl_probe.setText("Error: " + "; ".join(errs))
            return
        self.relpermChanged.emit(p)

    def _refresh_visuals(self) -> None:
        if self._block:
            return
        p = self._current_params()
        errs = p.validate()
        if errs:
            self.lbl_probe.setStyleSheet(f"color: {COLOR_ERROR}; background: transparent;")
            self.lbl_probe.setText("Invalid parameters: " + "; ".join(errs))
            return
        rp = RelPerm(p)

        # 2-phase plots
        s = np.linspace(0.0, 1.0, 121)
        self.chart_ow.set_series([
            SeriesSpec("krw(Sw)", s, rp.krw(s), COLOR_WATER),
            SeriesSpec("krow(Sw)", s, rp.krow(s), COLOR_OIL),
        ])
        self.chart_og.set_series([
            SeriesSpec("krg(Sg)", s, rp.krg(s), COLOR_GAS),
            SeriesSpec("krog(Sg)", s, rp.krog(s), COLOR_OIL),
        ])

        # Stone II 2D triangular map (Sw along X, Sg along Y)
        n_g = 120
        sw_g = np.linspace(0.0, 1.0, n_g)
        sg_g = np.linspace(0.0, 1.0, n_g)
        SW, SG = np.meshgrid(sw_g, sg_g)
        mask = (SW + SG) <= 1.0001
        KRO = rp.kro(SW, SG)
        self.stone_map.set_matrix_2d(
            KRO,
            mask=mask,
            cmap="oil",
            vmin=0.0,
            vmax=p.kro_maks,
            info=f"Swc={p.swc:.2f} | Sorw={p.sorw:.2f} | Sorg={p.sorg:.2f} | Sgc={p.sgc:.2f} | krocw={p.kro_maks:.2f}",
        )

        # Point probe
        qsw, qsg = self.sp_qsw.value(), self.sp_qsg.value()
        qso = 1.0 - qsw - qsg
        if qso < 0:
            self.lbl_probe.setStyleSheet(f"color: {COLOR_ERROR}; background: transparent;")
            self.lbl_probe.setText(f"Sw + Sg = {qsw + qsg:.3f} > 1.0 (unphysical)")
        else:
            krw, kro, krg = rp.hitung(qsw, qsg)
            self.lbl_probe.setStyleSheet(f"color: {TEXT_PRIMARY}; background: transparent;")
            self.lbl_probe.setText(
                f"So = {qso:.4f}   |   Sw = {qsw:.4f}   |   Sg = {qsg:.4f}\n"
                f"krw  = {float(krw):.6f}   krow = {float(rp.krow(qsw)):.6f}\n"
                f"krg  = {float(krg):.6f}   krog = {float(rp.krog(qsg)):.6f}\n"
                f"kro (Stone II) = {float(kro):.6f}"
            )

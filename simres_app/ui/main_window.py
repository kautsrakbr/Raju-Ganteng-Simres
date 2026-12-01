"""MainWindow with Collapsible Left Navigation Rail and Unified Project State."""
from __future__ import annotations

import random
from pathlib import Path
from typing import Dict, List, Optional

from PyQt6.QtCore import QEasingCurve, QSize, Qt, QTimer, QVariantAnimation
from PyQt6.QtGui import QAction, QColor, QFont
from PyQt6.QtWidgets import (
    QFileDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from simres_app.core.models import (
    ProjectConfig,
    make_preset_5x5,
    make_preset_25x25,
    make_preset_50x50,
)
from simres_app.core.solver import SimulationResult
from simres_app.ui.ads import PROMOS, AdPopup
from simres_app.ui.icons import make_icon
from simres_app.ui.pages.grid_initial_page import GridInitialPage
from simres_app.ui.pages.guide_page import GuidePage
from simres_app.ui.pages.overview_page import OverviewPage
from simres_app.ui.pages.pvt_page import PVTPage
from simres_app.ui.pages.results_page import ResultsPage
from simres_app.ui.pages.rock_relperm_page import RockRelPermPage
from simres_app.ui.pages.run_page import RunPage
from simres_app.ui.pages.solver_methods_page import SolverMethodsPage
from simres_app.ui.pages.validation_page import ValidationPage
from simres_app.ui.pages.wells_3d_page import Wells3DPage
from simres_app.ui.theme import (
    ACCENT_PRIMARY,
    NEON_CYAN,
    NEON_LIME,
    NEON_PINK,
    NEON_VIOLET,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
)


class MainWindow(QMainWindow):
    """Desktop Black-Oil Reservoir Simulator with Left Navigation Rail."""

    _RAIL_EXPANDED = 216
    _RAIL_COLLAPSED = 58

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("SIMRES  |  3-Phase Black-Oil Reservoir Simulator")
        self.resize(1380, 820)
        self.setMinimumSize(1040, 660)

        self.project: ProjectConfig = make_preset_5x5()
        self.project_path: Optional[Path] = None
        self.primary_result: Optional[SimulationResult] = None
        self.secondary_result: Optional[SimulationResult] = None

        self._rail_expanded = True
        self._rail_buttons: Dict[str, QPushButton] = {}
        self._rail_labels: List[QLabel] = []
        self._page_indices: Dict[str, int] = {}
        self._active_ads: List[AdPopup] = []
        self._ad_repeat_timers: List[QTimer] = []
        self._peace_active = False
        self._peace_timer = QTimer(self)
        self._peace_timer.setSingleShot(True)
        self._peace_timer.timeout.connect(self._end_peace)
        self._promo_index = 0
        self._ticker_index = 0

        self._build_chrome()
        self._build_pages_and_rail()
        self._connect_signals()
        self._build_menu()

        self._switch_page("overview")
        self._sync_all_pages()
        self.statusBar().showMessage("SIMRES ready. Loaded PRD TM6110 Base Case (5x5).")
        self._first_ad_timer = QTimer(self)
        self._first_ad_timer.setSingleShot(True)
        self._first_ad_timer.timeout.connect(self._spawn_ad)
        self._first_ad_timer.start(850)

    # ── Top Bar & Main Shell ───────────────────────────────────────────────────
    def _build_chrome(self) -> None:
        central = QWidget(self)
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Top Chrome Bar
        self.top_bar = QFrame(central)
        self.top_bar.setObjectName("topBar")
        self.top_bar.setFixedHeight(44)
        tb = QHBoxLayout(self.top_bar)
        tb.setContentsMargins(14, 0, 14, 0)
        tb.setSpacing(12)

        self.btn_rail_toggle = QPushButton("||")
        self.btn_rail_toggle.setObjectName("railToggle")
        self.btn_rail_toggle.setFixedSize(30, 26)
        self.btn_rail_toggle.setToolTip("Toggle left navigation rail")
        self.btn_rail_toggle.clicked.connect(self._toggle_rail)
        tb.addWidget(self.btn_rail_toggle)

        brand = QLabel("SIMRES")
        brand.setObjectName("brandTitle")
        brand_glow = QGraphicsDropShadowEffect(brand)
        brand_glow.setBlurRadius(18)
        brand_glow.setOffset(0, 0)
        brand_glow.setColor(QColor(ACCENT_PRIMARY))
        brand.setGraphicsEffect(brand_glow)
        tb.addWidget(brand)

        self.lbl_meta = QLabel("PRD Base Case 5x5  |  25 blocks")
        self.lbl_meta.setObjectName("brandMeta")
        tb.addWidget(self.lbl_meta)
        tb.addStretch(1)

        # Plain Ghost File Actions
        for lbl, icon_name, slot in (
            ("New", "new", self._new_project),
            ("Open JSON", "open", self._open_project),
            ("Save", "save", self._save_project),
        ):
            btn = QPushButton(lbl)
            btn.setProperty("variant", "ghost")
            btn.setIcon(make_icon(icon_name, TEXT_SECONDARY, 15))
            btn.setIconSize(QSize(15, 15))
            btn.clicked.connect(slot)
            tb.addWidget(btn)

        root.addWidget(self.top_bar)
        rainbow_stripe = QFrame(central)
        rainbow_stripe.setObjectName("rainbowStripe")
        rainbow_stripe.setFixedHeight(5)
        root.addWidget(rainbow_stripe)

        self.ad_ticker = QFrame(central)
        self.ad_ticker.setObjectName("adTicker")
        self.ad_ticker.setFixedHeight(38)
        self._ticker_opacity = QGraphicsOpacityEffect(self.ad_ticker)
        self._ticker_opacity.setOpacity(1.0)
        self.ad_ticker.setGraphicsEffect(self._ticker_opacity)
        ticker_row = QHBoxLayout(self.ad_ticker)
        ticker_row.setContentsMargins(16, 0, 16, 0)
        ticker_row.setSpacing(12)
        ticker_badge = QLabel("IKLAN DUMMY", self.ad_ticker)
        ticker_badge.setObjectName("adTickerBadge")
        ticker_row.addWidget(ticker_badge)
        self.lbl_ad_name = QLabel(PROMOS[0].name.upper(), self.ad_ticker)
        self.lbl_ad_name.setFont(QFont("Impact", 12))
        ticker_row.addWidget(self.lbl_ad_name)
        self.lbl_ad_copy = QLabel(PROMOS[0].tagline, self.ad_ticker)
        self.lbl_ad_copy.setObjectName("adTickerCopy")
        ticker_row.addWidget(self.lbl_ad_copy, 1)
        ticker_button = QPushButton("LIHAT PROMO PALSU", self.ad_ticker)
        ticker_button.setObjectName("adTickerButton")
        ticker_button.clicked.connect(self._spawn_ad)
        ticker_row.addWidget(ticker_button)
        root.addWidget(self.ad_ticker)
        self._rotate_ticker()
        self._ticker_timer = QTimer(self)
        self._ticker_timer.setInterval(3200)
        self._ticker_timer.timeout.connect(self._rotate_ticker)
        self._ticker_timer.start()

        # Body: Left Navigation Rail + Page Stack
        body = QWidget(central)
        bl = QHBoxLayout(body)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(0)

        self.nav_rail = QFrame(body)
        self.nav_rail.setObjectName("navRail")
        self.nav_rail.setFixedWidth(self._RAIL_EXPANDED)
        rail_outer = QVBoxLayout(self.nav_rail)
        rail_outer.setContentsMargins(0, 6, 0, 8)
        rail_outer.setSpacing(0)

        scroll = QScrollArea(self.nav_rail)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._rail_inner = QWidget()
        self._rail_inner.setStyleSheet("background: transparent;")
        self._rail_layout = QVBoxLayout(self._rail_inner)
        self._rail_layout.setContentsMargins(0, 0, 0, 0)
        self._rail_layout.setSpacing(2)
        scroll.setWidget(self._rail_inner)
        rail_outer.addWidget(scroll, 1)

        self.page_stack = QStackedWidget(body)

        bl.addWidget(self.nav_rail)
        bl.addWidget(self.page_stack, 1)
        root.addWidget(body, 1)

        self.setCentralWidget(central)

        # Smooth rail collapse/expand animation
        self._rail_anim = QVariantAnimation(self)
        self._rail_anim.setDuration(180)
        self._rail_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._rail_anim.valueChanged.connect(lambda v: self.nav_rail.setFixedWidth(int(v)))

    def _build_pages_and_rail(self) -> None:
        self.overview_page = OverviewPage()
        self.grid_page = GridInitialPage()
        self.pvt_page = PVTPage()
        self.rock_page = RockRelPermPage()
        self.wells_page = Wells3DPage()
        self.solver_page = SolverMethodsPage()
        self.run_page = RunPage()
        self.results_page = ResultsPage()
        self.validation_page = ValidationPage()
        self.guide_page = GuidePage()

        nav_groups = [
            (
                "PROJECT",
                [
                    ("overview", "Overview", "overview", self.overview_page),
                ],
            ),
            (
                "MODEL SETUP",
                [
                    ("grid", "Grid && Initial", "grid", self.grid_page),
                    ("pvt", "Fluid PVT", "pvt", self.pvt_page),
                    ("rock", "Rock && RelPerm", "rock", self.rock_page),
                    ("wells", "3D Grid && Wells", "cube3d", self.wells_page),
                    ("solver", "Solver && Methods", "solver", self.solver_page),
                ],
            ),
            (
                "SIMULATION",
                [
                    ("run", "Simulation Run", "run", self.run_page),
                    ("results", "Results 3D && Forecast", "results", self.results_page),
                    ("validation", "Validation && Jacobian", "validate", self.validation_page),
                ],
            ),
            (
                "REFERENCE",
                [
                    ("guide", "Guide && Formulas", "guide", self.guide_page),
                ],
            ),
        ]

        group_colors = {
            "PROJECT": NEON_PINK,
            "MODEL SETUP": NEON_CYAN,
            "SIMULATION": NEON_LIME,
            "REFERENCE": NEON_VIOLET,
        }
        for group_title, items in nav_groups:
            group_color = group_colors[group_title]
            glbl = QLabel(group_title)
            glbl.setObjectName("railGroupLabel")
            glbl.setStyleSheet(f"color: {group_color}; background: transparent;")
            self._rail_layout.addWidget(glbl)
            self._rail_labels.append(glbl)

            for key, label, icon_name, page in items:
                idx = self.page_stack.addWidget(page)
                self._page_indices[key] = idx

                btn = QPushButton(f"  {label}")
                btn.setObjectName("railItem")
                btn.setStyleSheet(
                    f"QPushButton#railItem:hover, QPushButton#railItem:checked {{ "
                    f"color: {group_color}; border-color: {group_color}; }}"
                )
                btn.setCheckable(True)
                btn.setToolTip(label.replace("&&", "&"))
                btn.setProperty("fullLabel", f"  {label}")
                btn.setIcon(make_icon(icon_name, TEXT_PRIMARY, 17))
                btn.setIconSize(QSize(17, 17))
                btn.setCursor(Qt.CursorShape.PointingHandCursor)
                btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
                btn.clicked.connect(lambda _=False, k=key: self._switch_page(k))
                self._rail_layout.addWidget(btn)
                self._rail_buttons[key] = btn

        self._rail_layout.addStretch(1)

    def _rotate_ticker(self) -> None:
        promo = PROMOS[self._ticker_index % len(PROMOS)]
        self._ticker_index += 1
        self.lbl_ad_name.setText(promo.name.upper())
        self.lbl_ad_name.setStyleSheet(f"color: {promo.accent}; background: transparent; font-family: Impact; font-size: 12pt;")
        self.lbl_ad_copy.setText(promo.tagline)

    def _spawn_ad(self) -> None:
        if self._peace_active:
            return
        promo = PROMOS[self._promo_index % len(PROMOS)]
        self._promo_index += 1
        popup = AdPopup(promo, self)
        popup.ignored.connect(self._schedule_next_ad)
        popup.closed.connect(self._remove_ad)
        left = self.nav_rail.width() + 24
        right = max(left, self.width() - popup.width() - 18)
        top = 95
        bottom = max(top, self.height() - popup.height() - 45)
        popup.move(random.randint(left, right), random.randint(top, bottom))
        self._active_ads.append(popup)
        popup.show()
        popup.raise_()

    def _schedule_next_ad(self) -> None:
        if self._peace_active:
            return
        timer = QTimer(self)
        timer.setSingleShot(True)
        timer.timeout.connect(lambda: self._repeat_ad(timer))
        self._ad_repeat_timers.append(timer)
        timer.start(5000)

    def _repeat_ad(self, timer: QTimer) -> None:
        if timer in self._ad_repeat_timers:
            self._ad_repeat_timers.remove(timer)
        timer.deleteLater()
        self._spawn_ad()

    def _remove_ad(self, popup: AdPopup) -> None:
        if popup in self._active_ads:
            self._active_ads.remove(popup)
        if not popup._expired and not self._peace_active:
            self._begin_peace()

    def _begin_peace(self) -> None:
        self._peace_active = True
        self._first_ad_timer.stop()
        for timer in self._ad_repeat_timers:
            timer.stop()
            timer.deleteLater()
        self._ad_repeat_timers.clear()
        for popup in list(self._active_ads):
            popup.close()
        self._ticker_opacity.setOpacity(0.0)
        self._peace_timer.start(10000)

    def _end_peace(self) -> None:
        self._peace_active = False
        self._ticker_opacity.setOpacity(1.0)
        self._spawn_ad()

    def _build_menu(self) -> None:
        m_file = self.menuBar().addMenu("Project")
        for text, slot in (
            ("New (PRD 5x5)", self._new_project),
            ("Load Preset 25x25", lambda: self._load_preset("25x25")),
            ("Load Preset 50x50 (High-Res)", lambda: self._load_preset("50x50")),
            (None, None),
            ("Open JSON...", self._open_project),
            ("Save", self._save_project),
            ("Save As JSON...", self._save_project_as),
        ):
            if text is None:
                m_file.addSeparator()
            else:
                act = QAction(text, self)
                act.triggered.connect(slot)
                m_file.addAction(act)

    def _connect_signals(self) -> None:
        self.overview_page.presetRequested.connect(self._load_preset)
        self.overview_page.projectMetaChanged.connect(self._on_meta_changed)
        self.overview_page.goToRunRequested.connect(lambda: self._switch_page("run"))
        self.overview_page.goToPageRequested.connect(self._switch_page)

        self.grid_page.configChanged.connect(self._on_grid_rock_init_changed)
        self.pvt_page.pvtChanged.connect(self._on_pvt_changed)
        self.rock_page.relpermChanged.connect(self._on_relperm_changed)
        self.wells_page.wellsChanged.connect(self._on_wells_changed)
        self.solver_page.solverChanged.connect(self._on_solver_changed)

        self.run_page.simulationFinished.connect(self._on_simulation_finished)
        self.run_page.viewResultsRequested.connect(lambda: self._switch_page("results"))

    # ── Navigation ─────────────────────────────────────────────────────────────
    def _toggle_rail(self) -> None:
        self._rail_expanded = not self._rail_expanded
        start_w = self.nav_rail.width()
        end_w = self._RAIL_EXPANDED if self._rail_expanded else self._RAIL_COLLAPSED
        for lbl in self._rail_labels:
            lbl.setVisible(self._rail_expanded)
        for btn in self._rail_buttons.values():
            btn.setText(btn.property("fullLabel") if self._rail_expanded else "")
        self._rail_anim.stop()
        self._rail_anim.setStartValue(start_w)
        self._rail_anim.setEndValue(end_w)
        self._rail_anim.start()

    def _switch_page(self, key: str) -> None:
        if key not in self._page_indices:
            return
        self.page_stack.setCurrentIndex(self._page_indices[key])
        for k, btn in self._rail_buttons.items():
            btn.setChecked(k == key)

    # ── State Sync & Handlers ──────────────────────────────────────────────────
    def _sync_all_pages(self) -> None:
        cfg = self.project
        cfg.ensure_wells_in_bounds()
        n_blk = cfg.grid.nx * cfg.grid.ny
        meth = "Full NR" if cfg.numerics.nonlinear_method == "newton_raphson" else "Quasi-NR"
        self.lbl_meta.setText(f"{cfg.name}  |  {cfg.grid.nx}x{cfg.grid.ny} ({n_blk:,} blocks)  |  {meth}")

        self.overview_page.set_project(cfg)
        self.grid_page.set_project(cfg)
        self.pvt_page.set_project(cfg)
        self.rock_page.set_project(cfg)
        self.wells_page.set_project(cfg)
        self.solver_page.set_project(cfg)
        self.run_page.set_project(cfg)
        self.results_page.set_project(cfg)
        self.validation_page.set_project(cfg)

    def _load_preset(self, key: str) -> None:
        if key == "25x25":
            self.project = make_preset_25x25()
        elif key == "50x50":
            self.project = make_preset_50x50()
        else:
            self.project = make_preset_5x5()
        self.project_path = None
        self.primary_result = None
        self.secondary_result = None
        self._sync_all_pages()
        self.results_page.set_result(None, self.project)
        self.statusBar().showMessage(f"Loaded preset: {self.project.name}", 5000)

    def _on_meta_changed(self, name: str, desc: str) -> None:
        self.project.name = name or "Untitled Project"
        self.project.description = desc
        self._sync_all_pages()

    def _on_grid_rock_init_changed(self, g, r, a, b) -> None:
        old_nx, old_ny = self.project.grid.nx, self.project.grid.ny
        self.project.grid = g
        self.project.rock = r
        self.project.initial = a
        self.project.boundary = b
        # Keep single center well centered when resizing grid
        if (old_nx != g.nx or old_ny != g.ny) and len(self.project.wells) == 1:
            ci, cj = self.project.center_ij()
            self.project.wells[0].i = ci
            self.project.wells[0].j = cj
        self.project.ensure_wells_in_bounds()
        self._sync_all_pages()
        self.statusBar().showMessage(f"Updated grid ({g.nx}x{g.ny}), rock, initial, and boundary parameters.", 4000)

    def _on_pvt_changed(self, rows: list, source: str) -> None:
        self.project.pvt_rows = rows
        self.project.pvt_source = source
        self._sync_all_pages()
        self.statusBar().showMessage(f"PVT table updated ({len(rows)} points).", 4000)

    def _on_relperm_changed(self, rp) -> None:
        self.project.relperm = rp
        self._sync_all_pages()
        self.statusBar().showMessage("Relative permeability (Corey + Stone II) updated.", 4000)

    def _on_wells_changed(self, wells: list) -> None:
        self.project.wells = wells
        self._sync_all_pages()
        self.statusBar().showMessage(f"Wells updated ({len([w for w in wells if w.active])} active).", 4000)

    def _on_solver_changed(self, t_cfg, n_cfg) -> None:
        self.project.time = t_cfg
        self.project.numerics = n_cfg
        self._sync_all_pages()
        self.statusBar().showMessage(f"Solver config updated ({n_cfg.nonlinear_method}).", 4000)

    def _on_simulation_finished(self, primary: SimulationResult, secondary: Optional[SimulationResult]) -> None:
        self.primary_result = primary
        self.secondary_result = secondary
        self.results_page.set_result(primary, self.project)
        self.validation_page.set_results(primary, secondary)
        self.statusBar().showMessage(f"Simulation finished: {primary.pesan} ({primary.elapsed_sec:.2f}s)", 8000)

    # ── File I/O ───────────────────────────────────────────────────────────────
    def _new_project(self) -> None:
        self._load_preset("5x5")

    def _open_project(self) -> None:
        fp, _ = QFileDialog.getOpenFileName(self, "Open Project JSON (Native or PRD)", "", "JSON Files (*.json)")
        if not fp:
            return
        try:
            self.project = ProjectConfig.load_json(fp)
            self.project_path = Path(fp)
            self.primary_result = None
            self.secondary_result = None
            self._sync_all_pages()
            self.results_page.set_result(None, self.project)
            self.statusBar().showMessage(f"Opened project: {self.project_path.name}", 5000)
        except Exception as exc:
            QMessageBox.warning(self, "Open Project", f"Gagal membuka JSON: {exc}")

    def _save_project(self) -> None:
        if self.project_path is None:
            self._save_project_as()
            return
        try:
            self.project.save_json(self.project_path)
            self.statusBar().showMessage(f"Saved: {self.project_path.name}", 5000)
        except Exception as exc:
            QMessageBox.warning(self, "Save Project", f"Gagal menyimpan JSON: {exc}")

    def _save_project_as(self) -> None:
        fp, _ = QFileDialog.getSaveFileName(self, "Save Project JSON", f"{self.project.name}.json", "JSON Files (*.json)")
        if not fp:
            return
        if not fp.lower().endswith(".json"):
            fp += ".json"
        self.project_path = Path(fp)
        self._save_project()

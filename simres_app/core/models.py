"""Domain models, presets, JSON serialization, and validation for SIMRES."""
from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from simres_app.core.pvt import (
    PVT,
    generate_synthetic_pvt_rows,
    load_pvt_csv,
    validate_pvt_rows,
)
from simres_app.core.relperm import RelPermParams


@dataclass
class GridConfig:
    nx: int = 5
    ny: int = 5
    nz: int = 1
    dx_ft: float = 100.0
    dy_ft: float = 100.0
    h_ft: float = 20.0

    @property
    def n_blocks(self) -> int:
        return self.nx * self.ny * self.nz


@dataclass
class RockConfig:
    porositas: float = 0.20
    kx_md: float = 50.0
    ky_md: float = 50.0
    kz_md: float = 5.0
    cr_per_psi: float = 0.0
    p_ref_porositas_psia: float = 3000.0
    heterogeneity_mode: str = "homogeneous"  # homogeneous | channel | radial_damage


@dataclass
class InitialConfig:
    p0_psia: float = 3000.0
    sw0: float = 0.25
    sg0: float = 0.05

    @property
    def so0(self) -> float:
        return max(0.0, 1.0 - self.sw0 - self.sg0)


@dataclass
class BoundaryConfig:
    tipe: str = "no_flow"  # no_flow | constant_pressure
    p_batas_psia: Optional[float] = 3000.0
    sw_batas: Optional[float] = 0.25
    sg_batas: Optional[float] = 0.05


@dataclass
class WellSpec:
    """Single well specification (1-based i, j).

    Sign convention (PRD §1.11 / M10):
      rate < 0 : production (fluid leaving reservoir)
      rate > 0 : injection  (fluid entering reservoir)
    Modes:
      fixed_rate : constant oil/water/gas rates (PRD default)
      bhp        : Peaceman well index BHP control
    """
    name: str = "PROD-1"
    i: int = 3
    j: int = 3
    k: int = 1
    well_type: str = "producer"     # producer | injector
    control_mode: str = "fixed_rate"  # fixed_rate | bhp
    qo_stb_day: float = -300.0
    qw_stb_day: float = 0.0
    qg_scf_day: float = 0.0
    bhp_psia: float = 1500.0
    rw_ft: float = 0.35
    skin: float = 0.0
    active: bool = True


@dataclass
class TimeConfig:
    dt0_hari: float = 0.1
    dt_min_hari: float = 1.0e-4
    dt_maks_hari: float = 5.0
    t_akhir_hari: float = 30.0
    growth: float = 1.5
    cut: float = 0.5
    growth_setiap_step: bool = True


@dataclass
class NumericsConfig:
    k_maks: int = 10
    tol_residual: float = 1.0e-7
    tol_dp_psi: float = 0.01
    tol_ds: float = 1.0e-6
    maks_dp_psi: float = 500.0
    maks_ds: float = 0.1
    eps_p_psi: float = 1.0e-3
    eps_s: float = 1.0e-6
    tol_linear: float = 1.0e-10
    tol_mbe: float = 1.0e-3
    nonlinear_method: str = "newton_raphson"  # newton_raphson | quasi_newton
    jacobian_method: str = "warna"            # warna (5-color) | penuh
    quasi_reuse_ratio: float = 0.35           # reuse LU when ||r|| drops faster than this


@dataclass
class ProjectConfig:
    name: str = "TM6110 Base Case (5x5)"
    description: str = "3-Phase Black-Oil Fully Implicit Reservoir Simulation"
    grid: GridConfig = field(default_factory=GridConfig)
    rock: RockConfig = field(default_factory=RockConfig)
    relperm: RelPermParams = field(default_factory=RelPermParams)
    initial: InitialConfig = field(default_factory=InitialConfig)
    boundary: BoundaryConfig = field(default_factory=BoundaryConfig)
    wells: List[WellSpec] = field(default_factory=lambda: [WellSpec()])
    time: TimeConfig = field(default_factory=TimeConfig)
    numerics: NumericsConfig = field(default_factory=NumericsConfig)
    pvt_rows: List[Dict[str, float]] = field(default_factory=generate_synthetic_pvt_rows)
    pvt_source: str = "PRD Appendix C Synthetic PVT"

    def ensure_wells_in_bounds(self) -> None:
        for w in self.wells:
            w.i = max(1, min(self.grid.nx, int(w.i)))
            w.j = max(1, min(self.grid.ny, int(w.j)))
            w.k = max(1, min(self.grid.nz, int(w.k)))

    def center_ij(self) -> tuple[int, int]:
        return (self.grid.nx + 1) // 2, (self.grid.ny + 1) // 2

    def to_dict(self) -> Dict[str, Any]:
        return {
            "format": "simres-qt-project",
            "version": 2,
            "name": self.name,
            "description": self.description,
            "grid": asdict(self.grid),
            "rock": asdict(self.rock),
            "relperm": asdict(self.relperm),
            "initial": asdict(self.initial),
            "boundary": asdict(self.boundary),
            "wells": [asdict(w) for w in self.wells],
            "time": asdict(self.time),
            "numerics": asdict(self.numerics),
            "pvt_source": self.pvt_source,
            "pvt_rows": list(self.pvt_rows),
        }

    def save_json(self, path: str | Path) -> None:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")

    @classmethod
    def from_dict(cls, raw: Dict[str, Any], base_dir: Optional[Path] = None) -> "ProjectConfig":
        """Load either native simres-qt JSON or original PRD Simulator_Baru JSON."""
        # Original PRD format detection
        if "batuan" in raw or "sumur" in raw or "waktu" in raw:
            return cls._from_prd_dict(raw, base_dir)

        cfg = cls(
            name=str(raw.get("name", "Untitled Project")),
            description=str(raw.get("description", "")),
            grid=GridConfig(**raw.get("grid", {})),
            rock=RockConfig(**raw.get("rock", {})),
            relperm=RelPermParams(**raw.get("relperm", {})),
            initial=InitialConfig(**{
                k: v for k, v in raw.get("initial", {}).items()
                if k in ("p0_psia", "sw0", "sg0")
            }),
            boundary=BoundaryConfig(**raw.get("boundary", {})),
            wells=[WellSpec(**w) for w in raw.get("wells", [])] or [WellSpec()],
            time=TimeConfig(**raw.get("time", {})),
            numerics=NumericsConfig(**raw.get("numerics", {})),
            pvt_rows=raw.get("pvt_rows") or generate_synthetic_pvt_rows(),
            pvt_source=str(raw.get("pvt_source", "Embedded PVT")),
        )
        cfg.ensure_wells_in_bounds()
        return cfg

    @classmethod
    def _from_prd_dict(cls, raw: Dict[str, Any], base_dir: Optional[Path] = None) -> "ProjectConfig":
        g = raw.get("grid", {})
        b = raw.get("batuan", {})
        k = raw.get("kr", {})
        a = raw.get("awal", {})
        bt = raw.get("batas", {})
        s = raw.get("sumur", {})
        w = raw.get("waktu", {})
        nu = raw.get("numerik", {})

        nx = int(g.get("nx", 5))
        ny = int(g.get("ny", 5))
        grid = GridConfig(
            nx=nx, ny=ny, nz=int(g.get("nz", 1)),
            dx_ft=float(g.get("dx_ft", 100.0)),
            dy_ft=float(g.get("dy_ft", 100.0)),
            h_ft=float(g.get("h_ft", 20.0)),
        )
        rock = RockConfig(
            porositas=float(b.get("porositas", 0.20)),
            kx_md=float(b.get("kx_md", 50.0)),
            ky_md=float(b.get("ky_md", 50.0)),
            cr_per_psi=float(b.get("cr_per_psi", 0.0)),
            p_ref_porositas_psia=float(b.get("p_ref_porositas_psia", 3000.0)),
        )
        relperm = RelPermParams(
            swc=float(k.get("swc", 0.20)),
            sorw=float(k.get("sorw", 0.15)),
            sorg=float(k.get("sorg", 0.15)),
            sgc=float(k.get("sgc", 0.02)),
            krw_maks=float(k.get("krw_maks", 1.0)),
            krg_maks=float(k.get("krg_maks", 1.0)),
            kro_maks=float(k.get("kro_maks", 1.0)),
            n_w=float(k.get("n_w", 2.0)),
            n_g=float(k.get("n_g", 2.0)),
            n_o=float(k.get("n_o", 2.0)),
        )
        initial = InitialConfig(
            p0_psia=float(a.get("p0_psia", 3000.0)),
            sw0=float(a.get("sw0", 0.25)),
            sg0=float(a.get("sg0", 0.05)),
        )
        boundary = BoundaryConfig(
            tipe=str(bt.get("tipe", "no_flow")),
            p_batas_psia=bt.get("p_batas_psia"),
            sw_batas=bt.get("sw_batas"),
            sg_batas=bt.get("sg_batas"),
        )
        ic, jc = (nx + 1) // 2, (ny + 1) // 2
        well = WellSpec(
            name="PROD-CENTER",
            i=ic, j=jc, k=1,
            well_type="producer" if float(s.get("laju_oil_STB_hari", -300.0)) <= 0 else "injector",
            control_mode="fixed_rate",
            qo_stb_day=float(s.get("laju_oil_STB_hari", -300.0)),
            qw_stb_day=float(s.get("laju_water_STB_hari", 0.0)),
            qg_scf_day=float(s.get("laju_gas_scf_hari", 0.0)),
        )
        time_cfg = TimeConfig(
            dt0_hari=float(w.get("dt0_hari", 0.1)),
            dt_min_hari=float(w.get("dt_min_hari", 1e-4)),
            dt_maks_hari=float(w.get("dt_maks_hari", 5.0)),
            t_akhir_hari=float(w.get("t_akhir_hari", 30.0)),
            growth=float(w.get("growth", 1.5)),
            cut=float(w.get("cut", 0.5)),
            growth_setiap_step=True,
        )
        numerics = NumericsConfig(
            k_maks=int(nu.get("k_maks", 10)),
            tol_residual=float(nu.get("tol_residual", 1e-7)),
            tol_dp_psi=float(nu.get("tol_dp_psi", 0.01)),
            tol_ds=float(nu.get("tol_ds", 1e-6)),
            maks_dp_psi=float(nu.get("maks_dp_psi", 500.0)),
            maks_ds=float(nu.get("maks_ds", 0.1)),
            eps_p_psi=float(nu.get("eps_p_psi", 1e-3)),
            eps_s=float(nu.get("eps_s", 1e-6)),
            tol_linear=float(nu.get("tol_linear", 1e-10)),
            tol_mbe=float(nu.get("tol_mbe", 1e-3)),
        )

        pvt_rows = generate_synthetic_pvt_rows()
        pvt_source = "PRD Appendix C Synthetic PVT"
        pvt_info = raw.get("pvt", {})
        if isinstance(pvt_info, dict) and pvt_info.get("csv") and base_dir is not None:
            cand = base_dir / pvt_info["csv"]
            if cand.exists():
                pvt_rows = load_pvt_csv(cand)
                pvt_source = str(cand.name)

        return cls(
            name=str(raw.get("kasus", f"PRD Case ({nx}x{ny})")),
            description="Imported from PRD TM6110 JSON",
            grid=grid,
            rock=rock,
            relperm=relperm,
            initial=initial,
            boundary=boundary,
            wells=[well],
            time=time_cfg,
            numerics=numerics,
            pvt_rows=pvt_rows,
            pvt_source=pvt_source,
        )

    @classmethod
    def load_json(cls, path: str | Path) -> "ProjectConfig":
        p = Path(path)
        raw = json.loads(p.read_text(encoding="utf-8"))
        return cls.from_dict(raw, base_dir=p.parent)


def make_preset_5x5() -> ProjectConfig:
    """Exact PRD TM6110 5x5 base case."""
    cfg = ProjectConfig(
        name="PRD Base Case 5x5",
        description="Kasus dasar PRD TM6110: grid 5x5 homogen, batas tertutup, 1 sumur produksi -300 STB/hari di tengah.",
        grid=GridConfig(nx=5, ny=5, nz=1, dx_ft=100.0, dy_ft=100.0, h_ft=20.0),
        wells=[WellSpec(name="PROD-1", i=3, j=3, qo_stb_day=-300.0, qw_stb_day=0.0, qg_scf_day=0.0)],
    )
    return cfg


def make_preset_25x25() -> ProjectConfig:
    """Exact PRD TM6110 25x25 case."""
    return ProjectConfig(
        name="PRD Medium Grid 25x25",
        description="Kasus PRD 25x25 (625 blok, 1.875 unknowns): grid homogen, batas tertutup, sumur di (13, 13).",
        grid=GridConfig(nx=25, ny=25, nz=1, dx_ft=100.0, dy_ft=100.0, h_ft=20.0),
        wells=[WellSpec(name="PROD-1", i=13, j=13, qo_stb_day=-300.0, qw_stb_day=0.0, qg_scf_day=0.0)],
    )


def make_preset_50x50() -> ProjectConfig:
    """High-resolution 50x50 field-scale 5-spot / central producer case (2,500 blocks, 7,500 unknowns)."""
    return ProjectConfig(
        name="High-Res Field 50x50",
        description="Grid resolusi tinggi 50x50 (2.500 blok, 7.500 unknowns) dengan produksi minyak dan injeksi air 5-spot.",
        grid=GridConfig(nx=50, ny=50, nz=1, dx_ft=80.0, dy_ft=80.0, h_ft=25.0),
        rock=RockConfig(porositas=0.22, kx_md=75.0, ky_md=75.0, cr_per_psi=3.0e-6),
        wells=[
            WellSpec(name="PROD-C1", i=25, j=25, well_type="producer", control_mode="fixed_rate", qo_stb_day=-600.0),
            WellSpec(name="INJ-NW", i=10, j=10, well_type="injector", control_mode="fixed_rate", qo_stb_day=0.0, qw_stb_day=250.0),
            WellSpec(name="INJ-SE", i=40, j=40, well_type="injector", control_mode="fixed_rate", qo_stb_day=0.0, qw_stb_day=250.0),
        ],
        time=TimeConfig(dt0_hari=0.2, dt_min_hari=1e-4, dt_maks_hari=5.0, t_akhir_hari=30.0, growth=1.5, cut=0.5),
    )


def validate_project_config(cfg: ProjectConfig) -> List[Dict[str, str]]:
    """Run comprehensive pre-run checks; return list of {level, section, message}."""
    issues: List[Dict[str, str]] = []

    def err(sec: str, msg: str) -> None:
        issues.append({"level": "error", "section": sec, "message": msg})

    def warn(sec: str, msg: str) -> None:
        issues.append({"level": "warning", "section": sec, "message": msg})

    g = cfg.grid
    if g.nx < 3 or g.ny < 3:
        err("Grid", f"Ukuran grid minimal 3x3 (saat ini {g.nx}x{g.ny}).")
    if g.nx > 80 or g.ny > 80:
        warn("Grid", f"Grid {g.nx}x{g.ny} sangat besar ({g.n_blocks:,} blok); simulasi akan membutuhkan memori dan waktu lebih lama.")
    if g.dx_ft <= 0 or g.dy_ft <= 0 or g.h_ft <= 0:
        err("Grid", "Dimensi blok dx, dy, dan ketebalan h harus > 0 ft.")

    r = cfg.rock
    if not (0.0 < r.porositas < 1.0):
        err("Rock", f"Porositas harus di dalam (0, 1), bukan {r.porositas}.")
    if r.kx_md <= 0 or r.ky_md <= 0:
        err("Rock", "Permeabilitas kx dan ky harus > 0 mD.")
    if r.cr_per_psi < 0:
        err("Rock", "Kompresibilitas batuan cr harus >= 0 psi^-1.")

    for m in cfg.relperm.validate():
        err("RelPerm", m)

    pvt_errs = validate_pvt_rows(cfg.pvt_rows)
    for m in pvt_errs:
        err("PVT", m)

    a = cfg.initial
    if not (0.0 <= a.sw0 <= 1.0 and 0.0 <= a.sg0 <= 1.0 and a.sw0 + a.sg0 <= 1.0):
        err("Initial", f"Saturasi awal tidak valid: Sw0={a.sw0}, Sg0={a.sg0}, So0={1.0 - a.sw0 - a.sg0:.4f}.")
    if not pvt_errs:
        pvt = PVT(cfg.pvt_rows)
        if not (pvt.p_min <= a.p0_psia <= pvt.p_maks):
            err("Initial", f"Tekanan awal {a.p0_psia} psia di luar rentang tabel PVT [{pvt.p_min}, {pvt.p_maks}].")
        if cfg.boundary.tipe == "constant_pressure":
            pb = cfg.boundary.p_batas_psia
            swb = cfg.boundary.sw_batas
            sgb = cfg.boundary.sg_batas
            if pb is None or not (pvt.p_min <= pb <= pvt.p_maks):
                err("Boundary", "Tekanan batas constant_pressure harus berada dalam rentang tabel PVT.")
            if swb is None or sgb is None or swb < 0 or sgb < 0 or swb + sgb > 1.0:
                err("Boundary", "Saturasi batas constant_pressure tidak valid.")

    active_wells = [w for w in cfg.wells if w.active]
    if not active_wells:
        warn("Wells", "Tidak ada sumur aktif. Reservoir akan tetap pada kesetimbangan awal.")
    seen_cells = set()
    for w in active_wells:
        if not (1 <= w.i <= g.nx and 1 <= w.j <= g.ny):
            err("Wells", f"Sumur {w.name} pada ({w.i}, {w.j}) berada di luar grid {g.nx}x{g.ny}.")
        if (w.i, w.j) in seen_cells:
            warn("Wells", f"Beberapa sumur menempati blok yang sama ({w.i}, {w.j}). Laju akan dijumlahkan.")
        seen_cells.add((w.i, w.j))
        if w.control_mode == "bhp":
            if not pvt_errs:
                pvt = PVT(cfg.pvt_rows)
                if not (pvt.p_min <= w.bhp_psia <= pvt.p_maks):
                    err("Wells", f"BHP sumur {w.name} ({w.bhp_psia} psia) di luar rentang PVT.")
            if w.rw_ft <= 0:
                err("Wells", f"Jari-jari sumur rw pada {w.name} harus > 0 ft.")

    t = cfg.time
    if t.dt0_hari <= 0 or t.dt_min_hari <= 0 or t.dt_maks_hari <= 0 or t.t_akhir_hari <= 0:
        err("Time", "Semua parameter waktu (dt0, dt_min, dt_maks, t_akhir) harus > 0 hari.")
    if t.dt_min_hari > t.dt0_hari or t.dt0_hari > t.dt_maks_hari:
        err("Time", "Harus memenuhi dt_min <= dt0 <= dt_maks.")
    if t.growth < 1.0:
        err("Time", "Growth factor harus >= 1.0.")
    if not (0.0 < t.cut < 1.0):
        err("Time", "Cut factor harus di dalam (0, 1).")

    nu = cfg.numerics
    if nu.k_maks < 1:
        err("Numerics", "Batas iterasi Newton k_maks harus >= 1.")
    for fld in ("tol_residual", "tol_dp_psi", "tol_ds", "maks_dp_psi", "maks_ds", "eps_p_psi", "eps_s", "tol_linear", "tol_mbe"):
        val = getattr(nu, fld)
        if not math.isfinite(val) or val <= 0:
            err("Numerics", f"{fld} harus bernilai positif.")

    return issues

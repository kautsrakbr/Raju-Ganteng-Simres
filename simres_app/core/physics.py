"""M8-M14: Transmissibility, Upstream Mobility, Multi-Well Sources, Inventory, and 3-Phase Residual.

Fully implicit 3-phase black-oil conservation residuals (PRD TM6110 & Aziz/Ertekin Eq. 11.54-11.56):
    R_o,n = sum_l T_o,ln (p_l - p_n) + q_o,n - [(Vp So / Bo)^k - (Vp So / Bo)^n] / dt
    R_w,n = sum_l T_w,ln (p_w,l - p_w,n) + q_w,n - [(Vp Sw / Bw)^k - (Vp Sw / Bw)^n] / dt
    R_g,n = sum_l (T_g,ln (p_g,l - p_g,n) + (T_o Rso)_ln (p_l - p_n)) + q_g,n + Rso_n q_o,n
            - [(Vp (Sg/Bg + Rso So/Bo))^k - (...)^n] / dt

When Pc = 0 (PRD default), p_w = p_g = p_o = p and upstream direction is identical for all phases.
Supports both PRD fixed-rate wells and Peaceman BHP-controlled wells.
"""
from __future__ import annotations

import math
from typing import Dict, List, Tuple

import numpy as np

from simres_app.core.grid import ARAH_X, E, N, S, TIDAK_ADA, W, Connectivity, Grid, Rock
from simres_app.core.models import ProjectConfig, WellSpec
from simres_app.core.pvt import PVT
from simres_app.core.relperm import RelPerm

C_TRANSMISSIBILITY = 0.001127  # Field unit conversion factor [rb.cP/(day.psi.mD.ft)]
PHASE_NAMES = ("o", "w", "g")


def faktor_geometri(grid: Grid, conn: Connectivity, rock: Rock) -> np.ndarray:
    """Harmonic geometric transmissibility factor G [rb.cP/(day.psi)] per connection."""
    b1, b2, arah = conn.k_blok1, conn.k_blok2, conn.k_arah
    is_x = arah == ARAH_X
    L = np.where(is_x, grid.dx_ft, grid.dy_ft)
    A = np.where(is_x, grid.dy_ft * grid.h_ft, grid.dx_ft * grid.h_ft)
    k1 = np.where(is_x, rock.kx[b1], rock.ky[b1])
    k2 = np.where(is_x, rock.kx[b2], rock.ky[b2])
    return 2.0 * C_TRANSMISSIBILITY / (L / (A * k1) + L / (A * k2))


def geom_batas(grid: Grid, conn: Connectivity, rock: Rock) -> np.ndarray:
    """Half-block boundary geometric conductance per block [rb.cP/(day.psi)]."""
    gb = np.zeros(grid.n_blok, dtype=float)
    faces = (
        (E, rock.kx, grid.dy_ft, grid.dx_ft),
        (W, rock.kx, grid.dy_ft, grid.dx_ft),
        (N, rock.ky, grid.dx_ft, grid.dy_ft),
        (S, rock.ky, grid.dx_ft, grid.dy_ft),
    )
    for arah, kk, width, dist in faces:
        mask = conn.tetangga[:, arah] == TIDAK_ADA
        gb[mask] += C_TRANSMISSIBILITY * kk[mask] * width * grid.h_ft / (dist * 0.5)
    return gb


def peaceman_well_index(grid: Grid, rock: Rock, well: WellSpec) -> float:
    """Peaceman equivalent radius & geometric Well Index WI [rb.cP/(day.psi)]."""
    b = grid.indeks(well.i, well.j)
    kx = float(rock.kx[b])
    ky = float(rock.ky[b])
    dx, dy, h = grid.dx_ft, grid.dy_ft, grid.h_ft
    ratio_yx = math.sqrt(ky / kx)
    ratio_xy = math.sqrt(kx / ky)
    r0 = 0.28 * math.sqrt(ratio_yx * dx * dx + ratio_xy * dy * dy) / (
        (ky / kx) ** 0.25 + (kx / ky) ** 0.25
    )
    denom = max(math.log(max(r0 / max(well.rw_ft, 1e-3), 1.05)) + well.skin, 0.05)
    return 2.0 * math.pi * C_TRANSMISSIBILITY * math.sqrt(kx * ky) * h / denom


def initial_state(grid: Grid, cfg: ProjectConfig) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Build initial state vector x0 (3N: [p, Sw, Sg] per block) and phase arrays."""
    n = grid.n_blok
    p = np.full(n, float(cfg.initial.p0_psia), dtype=float)
    sw = np.full(n, float(cfg.initial.sw0), dtype=float)
    sg = np.full(n, float(cfg.initial.sg0), dtype=float)
    so = 1.0 - sw - sg
    x = np.empty(3 * n, dtype=float)
    x[0::3], x[1::3], x[2::3] = p, sw, sg
    return x, p, sw, sg, so


def unpack_state(x: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    arr = np.asarray(x, dtype=float)
    return arr[0::3].copy(), arr[1::3].copy(), arr[2::3].copy()


def inventori(rock: Rock, pvt: PVT, p: np.ndarray, sw: np.ndarray, sg: np.ndarray) -> Dict[str, Tuple[np.ndarray, float]]:
    """Fluids in place at standard conditions: OIP (STB), WIP (STB), GIP (scf)."""
    so = 1.0 - sw - sg
    vp = rock.vp(p)
    bo = pvt.Bo(p)
    bw = pvt.Bw(p)
    bg = pvt.Bg(p)
    rso = pvt.Rso(p)
    oip = vp * so / bo
    wip = vp * sw / bw
    gip = vp * (sg / bg + so * rso / bo)
    return {
        "OIP": (oip, float(oip.sum())),
        "WIP": (wip, float(wip.sum())),
        "GIP": (gip, float(gip.sum())),
    }


class FlowModel:
    """M8 & M9: Geometric factors, block phase mobilities, and upstream transmissibility."""

    def __init__(self, grid: Grid, conn: Connectivity, rock: Rock, pvt: PVT, relperm: RelPerm):
        self.grid = grid
        self.conn = conn
        self.rock = rock
        self.pvt = pvt
        self.relperm = relperm
        self.geom = faktor_geometri(grid, conn, rock)

    def mobilitas_blok(self, p: np.ndarray, sw: np.ndarray, sg: np.ndarray) -> Dict[str, np.ndarray]:
        krw, kro, krg = self.relperm.hitung(sw, sg)
        props = self.pvt.semua(p)
        return {
            "o": kro / (props["muo"] * props["Bo"]),
            "w": krw / (props["muw"] * props["Bw"]),
            "g": krg / (props["mug"] * props["Bg"]),
        }

    def hulu_potensial(self, pot: np.ndarray) -> np.ndarray:
        p1 = pot[self.conn.k_blok1]
        p2 = pot[self.conn.k_blok2]
        return np.where(p2 > p1, self.conn.k_blok2, self.conn.k_blok1)

    def hulu(self, p: np.ndarray) -> np.ndarray:
        return self.hulu_potensial(np.asarray(p, dtype=float))

    def transmissibility(self, p: np.ndarray, sw: np.ndarray, sg: np.ndarray) -> Dict[str, np.ndarray]:
        lam = self.mobilitas_blok(p, sw, sg)
        use_pc = (self.relperm.params.pcow_max_psi > 0.0) or (self.relperm.params.pcog_max_psi > 0.0)
        if not use_pc:
            h = self.hulu(p)
            return {f: self.geom * lam[f][h] for f in PHASE_NAMES}
        pw = p - self.relperm.pcow(sw)
        pg = p + self.relperm.pcog(sg)
        return {
            "o": self.geom * lam["o"][self.hulu_potensial(p)],
            "w": self.geom * lam["w"][self.hulu_potensial(pw)],
            "g": self.geom * lam["g"][self.hulu_potensial(pg)],
        }


class Residual:
    """M13 & M14: 3-phase black-oil fully implicit residual assembly."""

    def __init__(
        self,
        grid: Grid,
        conn: Connectivity,
        rock: Rock,
        pvt: PVT,
        relperm: RelPerm,
        cfg: ProjectConfig,
    ):
        self.grid = grid
        self.conn = conn
        self.rock = rock
        self.pvt = pvt
        self.relperm = relperm
        self.cfg = cfg
        self.aliran = FlowModel(grid, conn, rock, pvt, relperm)

        # Boundary setup
        self.constant_pressure = cfg.boundary.tipe == "constant_pressure"
        if self.constant_pressure:
            self.p_b = float(cfg.boundary.p_batas_psia if cfg.boundary.p_batas_psia is not None else cfg.initial.p0_psia)
            self.sw_b = float(cfg.boundary.sw_batas if cfg.boundary.sw_batas is not None else cfg.initial.sw0)
            self.sg_b = float(cfg.boundary.sg_batas if cfg.boundary.sg_batas is not None else cfg.initial.sg0)
            self.gb = geom_batas(grid, conn, rock)
            pb_arr = np.array([self.p_b], dtype=float)
            self._lam_batas_scalar = {
                f: float(v[0])
                for f, v in self.aliran.mobilitas_blok(
                    pb_arr, np.array([self.sw_b]), np.array([self.sg_b])
                ).items()
            }
            self._rso_batas = float(self.pvt.Rso(self.p_b))
        else:
            self.gb = np.zeros(grid.n_blok, dtype=float)
            self._lam_batas_scalar = {"o": 0.0, "w": 0.0, "g": 0.0}
            self._rso_batas = 0.0

        # Wells setup: split fixed-rate vs BHP-controlled
        self.active_wells: List[WellSpec] = [w for w in cfg.wells if w.active]
        self.fixed_q = {f: np.zeros(grid.n_blok, dtype=float) for f in PHASE_NAMES}
        self.bhp_wells: List[Tuple[int, WellSpec, float]] = []
        for w in self.active_wells:
            b = grid.indeks(w.i, w.j)
            if w.control_mode == "bhp":
                wi = peaceman_well_index(grid, rock, w)
                self.bhp_wells.append((b, w, wi))
            else:
                self.fixed_q["o"][b] += float(w.qo_stb_day)
                self.fixed_q["w"][b] += float(w.qw_stb_day)
                self.fixed_q["g"][b] += float(w.qg_scf_day)

        # Primary monitoring well index (first active well or center block)
        if self.active_wells:
            w0 = self.active_wells[0]
            self.monitor_well_block = grid.indeks(w0.i, w0.j)
        else:
            self.monitor_well_block = grid.indeks_sumur

    def _aliran_antarblok(
        self, p: np.ndarray, sw: np.ndarray, sg: np.ndarray, lam: Dict[str, np.ndarray], rso: np.ndarray
    ) -> Dict[str, np.ndarray]:
        c = self.conn
        use_pc = (self.relperm.params.pcow_max_psi > 0.0) or (self.relperm.params.pcog_max_psi > 0.0)
        dp_o = p[c.k_blok2] - p[c.k_blok1]
        h_o = np.where(dp_o > 0.0, c.k_blok2, c.k_blok1)
        To = self.aliran.geom * lam["o"][h_o]

        if not use_pc:
            Tw = self.aliran.geom * lam["w"][h_o]
            Tg = self.aliran.geom * lam["g"][h_o]
            dp_w = dp_o
            dp_g = dp_o
        else:
            pw = p - self.relperm.pcow(sw)
            pg = p + self.relperm.pcog(sg)
            dp_w = pw[c.k_blok2] - pw[c.k_blok1]
            dp_g = pg[c.k_blok2] - pg[c.k_blok1]
            h_w = np.where(dp_w > 0.0, c.k_blok2, c.k_blok1)
            h_g = np.where(dp_g > 0.0, c.k_blok2, c.k_blok1)
            Tw = self.aliran.geom * lam["w"][h_w]
            Tg = self.aliran.geom * lam["g"][h_g]

        flux_o = To * dp_o
        flux_w = Tw * dp_w
        flux_g = Tg * dp_g + To * rso[h_o] * dp_o

        n = self.grid.n_blok
        masuk = {}
        for f, fl in (("o", flux_o), ("w", flux_w), ("g", flux_g)):
            m = np.zeros(n, dtype=float)
            np.add.at(m, c.k_blok1, fl)
            np.add.at(m, c.k_blok2, -fl)
            masuk[f] = m
        return masuk

    def _aliran_batas(
        self, p: np.ndarray, lam_blok: Dict[str, np.ndarray], rso_blok: np.ndarray
    ) -> Dict[str, np.ndarray]:
        n = self.grid.n_blok
        if not self.constant_pressure:
            return {f: np.zeros(n, dtype=float) for f in PHASE_NAMES}
        inflow = self.p_b > p
        dp = self.p_b - p
        rso_up = np.where(inflow, self._rso_batas, rso_blok)
        out: Dict[str, np.ndarray] = {}
        for f in PHASE_NAMES:
            lam_up = np.where(inflow, self._lam_batas_scalar[f], lam_blok[f])
            out[f] = self.gb * lam_up * dp
        lam_o_up = np.where(inflow, self._lam_batas_scalar["o"], lam_blok["o"])
        out["g"] = out["g"] + self.gb * lam_o_up * rso_up * dp
        return out

    def sumber(
        self, p: np.ndarray, sw: np.ndarray | None = None, sg: np.ndarray | None = None,
        lam_blok: Dict[str, np.ndarray] | None = None, rso_blok: np.ndarray | None = None,
    ) -> Dict[str, np.ndarray]:
        """Well source terms per block [STB/day or scf/day], including Rso*q_o."""
        rso = self.pvt.Rso(p) if rso_blok is None else rso_blok
        s = {f: self.fixed_q[f].copy() for f in PHASE_NAMES}
        if self.bhp_wells:
            if lam_blok is None:
                if sw is None or sg is None:
                    raise ValueError("sw and sg required for BHP wells.")
                lam_blok = self.aliran.mobilitas_blok(p, sw, sg)
            for b, w, wi in self.bhp_wells:
                dp = float(w.bhp_psia - p[b])  # < 0 producer, > 0 injector
                if w.well_type == "producer":
                    if dp < 0.0:
                        qo = wi * float(lam_blok["o"][b]) * dp
                        qw = wi * float(lam_blok["w"][b]) * dp
                        qg = wi * float(lam_blok["g"][b]) * dp
                        s["o"][b] += qo
                        s["w"][b] += qw
                        s["g"][b] += qg
                else:
                    if dp > 0.0:
                        # Water injector using total mobility
                        lam_tot = float(lam_blok["o"][b] + lam_blok["w"][b] + lam_blok["g"][b])
                        s["w"][b] += wi * max(lam_tot, 1e-6) * dp
        s["g"] = s["g"] + rso * s["o"]
        return s

    def akumulasi(self, p: np.ndarray, sw: np.ndarray, sg: np.ndarray) -> Dict[str, np.ndarray]:
        inv = inventori(self.rock, self.pvt, p, sw, sg)
        return {"o": inv["OIP"][0], "w": inv["WIP"][0], "g": inv["GIP"][0]}

    def hitung(self, x_baru: np.ndarray, x_lama: np.ndarray, dt: float) -> np.ndarray:
        """Assemble 3N residual vector [R_o, R_w, R_g] per block."""
        xb = np.asarray(x_baru, dtype=float)
        xl = np.asarray(x_lama, dtype=float)
        p, sw, sg = xb[0::3], xb[1::3], xb[2::3]
        pn, swn, sgn = xl[0::3], xl[1::3], xl[2::3]

        # Single PVT & RelPerm evaluation per call for performance
        props = self.pvt.semua(p)
        krw, kro, krg = self.relperm.hitung(sw, sg)
        lam = {
            "o": kro / (props["muo"] * props["Bo"]),
            "w": krw / (props["muw"] * props["Bw"]),
            "g": krg / (props["mug"] * props["Bg"]),
        }
        rso = props["Rso"]

        masuk = self._aliran_antarblok(p, sw, sg, lam, rso)
        batas = self._aliran_batas(p, lam, rso)
        src = self.sumber(p, sw, sg, lam_blok=lam, rso_blok=rso)

        so = 1.0 - sw - sg
        vp = self.rock.vp(p)
        baru = {
            "o": vp * so / props["Bo"],
            "w": vp * sw / props["Bw"],
            "g": vp * (sg / props["Bg"] + so * rso / props["Bo"]),
        }
        lama = self.akumulasi(pn, swn, sgn)

        R = np.empty(3 * self.grid.n_blok, dtype=float)
        inv_dt = 1.0 / dt
        for k, f in enumerate(PHASE_NAMES):
            R[k::3] = masuk[f] + batas[f] + src[f] - (baru[f] - lama[f]) * inv_dt
        return R

    def hitung_dengan_akumulasi_lama(
        self, x_baru: np.ndarray, lama: Dict[str, np.ndarray], dt: float
    ) -> np.ndarray:
        """Fast residual assembly reusing precomputed old-timestep accumulation."""
        xb = np.asarray(x_baru, dtype=float)
        p, sw, sg = xb[0::3], xb[1::3], xb[2::3]

        props = self.pvt.semua(p)
        krw, kro, krg = self.relperm.hitung(sw, sg)
        lam = {
            "o": kro / (props["muo"] * props["Bo"]),
            "w": krw / (props["muw"] * props["Bw"]),
            "g": krg / (props["mug"] * props["Bg"]),
        }
        rso = props["Rso"]

        masuk = self._aliran_antarblok(p, sw, sg, lam, rso)
        batas = self._aliran_batas(p, lam, rso)
        src = self.sumber(p, sw, sg, lam_blok=lam, rso_blok=rso)

        so = 1.0 - sw - sg
        vp = self.rock.vp(p)
        baru = {
            "o": vp * so / props["Bo"],
            "w": vp * sw / props["Bw"],
            "g": vp * (sg / props["Bg"] + so * rso / props["Bo"]),
        }

        R = np.empty(3 * self.grid.n_blok, dtype=float)
        inv_dt = 1.0 / dt
        for k, f in enumerate(PHASE_NAMES):
            R[k::3] = masuk[f] + batas[f] + src[f] - (baru[f] - lama[f]) * inv_dt
        return R

    def skala_normalisasi(self, x_lama: np.ndarray) -> np.ndarray:
        """3N normalization denominator [Vp/Bo, Vp/Bw, Vp/Bg] at level n."""
        xl = np.asarray(x_lama, dtype=float)
        pn = xl[0::3]
        vp = self.rock.vp(pn)
        s = np.empty(3 * self.grid.n_blok, dtype=float)
        s[0::3] = vp / self.pvt.Bo(pn)
        s[1::3] = vp / self.pvt.Bw(pn)
        s[2::3] = vp / self.pvt.Bg(pn)
        return s

    def ternormalisasi(self, R: np.ndarray, x_lama: np.ndarray, dt: float) -> np.ndarray:
        return np.asarray(R, dtype=float) * dt / self.skala_normalisasi(x_lama)

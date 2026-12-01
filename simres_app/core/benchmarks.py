"""M12 & Independent Verification Benchmarks: Theis (Transient), Thiem (Steady-State), and IMPES Cross-Check."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Tuple

import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spl
from scipy.special import exp1

from simres_app.core.grid import FT3_PER_RB, Connectivity, Grid, Rock
from simres_app.core.models import ProjectConfig
from simres_app.core.physics import C_TRANSMISSIBILITY, PHASE_NAMES, Residual, initial_state
from simres_app.core.pvt import PVT
from simres_app.core.relperm import RelPerm
from simres_app.core.solver import NewtonSolver

KONSTANTA_ETA = C_TRANSMISSIBILITY * FT3_PER_RB  # 0.006328105


@dataclass(frozen=True)
class Liquid:
    k_md: float = 50.0
    phi: float = 0.20
    mu_cp: float = 0.8
    B: float = 1.2
    ct: float = 1.0e-5
    h_ft: float = 20.0

    @property
    def eta(self) -> float:
        return KONSTANTA_ETA * self.k_md / (self.phi * self.mu_cp * self.ct)


@dataclass
class RadialSystem:
    K: np.ndarray
    b1: np.ndarray
    b2: np.ndarray
    C: np.ndarray
    q: np.ndarray
    G_e: np.ndarray
    p_e: float = 0.0

    @property
    def n(self) -> int:
        return len(self.K)


def _assemble_matrix(sis: RadialSystem, dt: float | None = None) -> sp.csc_matrix:
    n = sis.n
    diag = sis.G_e.astype(float).copy()
    np.add.at(diag, sis.b1, sis.C)
    np.add.at(diag, sis.b2, sis.C)
    if dt is not None:
        diag += sis.K / dt
    r = np.concatenate([np.arange(n), sis.b1, sis.b2])
    c = np.concatenate([np.arange(n), sis.b2, sis.b1])
    v = np.concatenate([diag, -sis.C, -sis.C])
    return sp.csc_matrix((v, (r, c)), shape=(n, n))


def build_radial_grid(
    liq: Liquid, rw: float, re: float, n: int, q_stb_day: float, p_boundary: float | None = None
) -> Tuple[RadialSystem, np.ndarray]:
    faces = rw * (re / rw) ** (np.linspace(0.0, 1.0, n + 1))
    r = np.sqrt(faces[:-1] * faces[1:])
    vp = np.pi * (faces[1:] ** 2 - faces[:-1] ** 2) * liq.h_ft * liq.phi / FT3_PER_RB
    K = vp * liq.ct
    width = 2.0 * np.pi * C_TRANSMISSIBILITY * liq.k_md * liq.h_ft / liq.mu_cp
    C = width / np.log(r[1:] / r[:-1])
    q = np.zeros(n, dtype=float)
    q[0] = q_stb_day * liq.B
    G_e = np.zeros(n, dtype=float)
    if p_boundary is not None:
        G_e[-1] = width / np.log(re / r[-1])
    return RadialSystem(K, np.arange(n - 1), np.arange(1, n), C, q, G_e, 0.0 if p_boundary is None else float(p_boundary)), r


def theis_drawdown(liq: Liquid, r: np.ndarray | float, t: np.ndarray | float, q_prod: float) -> np.ndarray:
    r_a = np.asarray(r, dtype=float)
    t_a = np.asarray(t, dtype=float)
    u = r_a ** 2 / (4.0 * liq.eta * t_a)
    scale = q_prod * liq.B * liq.mu_cp / (4.0 * np.pi * C_TRANSMISSIBILITY * liq.k_md * liq.h_ft)
    return scale * exp1(u)


def thiem_drawdown(liq: Liquid, r: np.ndarray | float, re: float, q_prod: float) -> np.ndarray:
    r_a = np.asarray(r, dtype=float)
    scale = q_prod * liq.B * liq.mu_cp / (2.0 * np.pi * C_TRANSMISSIBILITY * liq.k_md * liq.h_ft)
    return scale * np.log(re / r_a)


def run_theis_thiem_benchmark(
    k_md: float = 50.0,
    phi: float = 0.20,
    mu_cp: float = 0.8,
    B: float = 1.2,
    ct: float = 1.0e-5,
    h_ft: float = 20.0,
    q_prod: float = 300.0,
    p0: float = 3000.0,
) -> Dict[str, object]:
    """Run B1 analytical verification (Theis transient & Thiem steady-state)."""
    liq = Liquid(k_md=k_md, phi=phi, mu_cp=mu_cp, B=B, ct=ct, h_ft=h_ft)

    # 1. Theis transient (radial 200 rings, rw=0.35, re=20000 ft)
    rw, re_theis = 0.35, 20000.0
    sis, r = build_radial_grid(liq, rw, re_theis, 220, -q_prod, p_boundary=None)
    times = np.geomspace(1e-2, 10.0, 45)
    p = np.full(sis.n, p0, dtype=float)
    t_cur = 0.0
    p_hist = []
    for tk in times:
        dt = (tk - t_cur) / 3.0
        A = _assemble_matrix(sis, dt)
        lu = spl.splu(A)
        for _ in range(3):
            p = lu.solve(sis.K / dt * p + sis.q)
        t_cur = tk
        p_hist.append(p.copy())
    p_hist = np.array(p_hist)

    # Extract profile at t=10 d for r in [5, 1000] ft
    mask_r = (r >= 5.0) & (r <= 1000.0)
    r_prof = r[mask_r]
    num_theis = p0 - p_hist[-1, mask_r]
    ana_theis = theis_drawdown(liq, r_prof, times[-1], q_prod)
    err_theis_pct = 100.0 * np.abs(num_theis - ana_theis) / np.maximum(np.abs(ana_theis), 1e-12)

    # 2. Thiem steady-state (re=2000 ft, constant pressure p0)
    re_thiem = 2000.0
    sis_d, r_d = build_radial_grid(liq, rw, re_thiem, 120, -q_prod, p_boundary=p0)
    p_ss = spl.spsolve(_assemble_matrix(sis_d, None), sis_d.q + sis_d.G_e * sis_d.p_e)
    num_thiem = p0 - p_ss
    ana_thiem = thiem_drawdown(liq, r_d, re_thiem, q_prod)
    err_thiem_pct = 100.0 * np.abs(num_thiem - ana_thiem) / np.maximum(np.abs(ana_thiem), 1e-12)

    return {
        "eta_ft2_day": liq.eta,
        "theis": {
            "r_ft": r_prof,
            "t_day": float(times[-1]),
            "dp_num": num_theis,
            "dp_ana": ana_theis,
            "err_pct": err_theis_pct,
            "max_err_pct": float(np.max(err_theis_pct)),
            "mean_err_pct": float(np.mean(err_theis_pct)),
        },
        "thiem": {
            "r_ft": r_d,
            "re_ft": re_thiem,
            "dp_num": num_thiem,
            "dp_ana": ana_thiem,
            "err_pct": err_thiem_pct,
            "max_err_pct": float(np.max(err_thiem_pct)),
        },
    }


def run_impes_crosscheck(cfg: ProjectConfig, dt: float = 0.025) -> Dict[str, object]:
    """Independent 1-step IMPES vs Fully Implicit Newton cross-check (PRD Stage 11).

    Advances a short warmup step first so pressure is non-uniform and inside an interior
    PVT table segment (matching PRD test_tahap11_impes.py).
    """
    grid = Grid.from_config(cfg.grid)
    conn = Connectivity(grid)
    rock = Rock(grid, cfg.rock)
    pvt = PVT(cfg.pvt_rows)
    relperm = RelPerm(cfg.relperm)
    res = Residual(grid, conn, rock, pvt, relperm, cfg)
    x0, _, _, _, _ = initial_state(grid, cfg)

    newton = NewtonSolver(res, cfg)
    # Warmup step so p is non-uniform and interior to PVT segment
    h_warm = newton.langkah(x0, 0.25)
    x_base = h_warm.x if h_warm.konvergen else x0
    p, sw, sg = x_base[0::3], x_base[1::3], x_base[2::3]

    # 1. Fully implicit step via Newton
    h_fi = newton.langkah(x_base, dt)
    if not h_fi.konvergen:
        raise RuntimeError(f"Fully implicit step failed: {h_fi.alasan}")

    # 2. Independent IMPES step (explicit T at level n, implicit p, explicit S)
    T = res.aliran.transmissibility(p, sw, sg)
    n = grid.n_blok
    L = {}
    for m in PHASE_NAMES:
        diag = np.zeros(n, dtype=float)
        np.add.at(diag, conn.k_blok1, -T[m])
        np.add.at(diag, conn.k_blok2, -T[m])
        rows = np.concatenate([np.arange(n), conn.k_blok1, conn.k_blok2])
        cols = np.concatenate([np.arange(n), conn.k_blok2, conn.k_blok1])
        vals = np.concatenate([diag, T[m], T[m]])
        L[m] = sp.csc_matrix((vals, (rows, cols)), shape=(n, n))

    N_old = res.akumulasi(p, sw, sg)
    B = {"o": pvt.Bo(p), "w": pvt.Bw(p), "g": pvt.Bg(p)}
    dB = {"o": pvt.dBo(p), "w": pvt.dBw(p), "g": pvt.dBg(p)}
    src = res.sumber(p, sw, sg)
    F = {m: L[m] @ p + src[m] for m in PHASE_NAMES}

    A = sum(dt * sp.diags(B[m]) @ L[m] for m in PHASE_NAMES) + sp.diags(
        sum(dB[m] * N_old[m] for m in PHASE_NAMES)
    )
    rhs = -dt * sum(B[m] * F[m] for m in PHASE_NAMES)
    dp_impes = spl.spsolve(sp.csc_matrix(A), rhs)
    p_impes = p + dp_impes

    vp_new = rock.vp(p_impes)
    Bn = {"o": pvt.Bo(p_impes), "w": pvt.Bw(p_impes), "g": pvt.Bg(p_impes)}
    S_impes = {}
    for m in PHASE_NAMES:
        N_new = N_old[m] + dt * (L[m] @ p_impes + src[m])
        S_impes[m] = N_new * Bn[m] / vp_new

    p_fi, sw_fi, sg_fi = h_fi.x[0::3], h_fi.x[1::3], h_fi.x[2::3]
    so_fi = 1.0 - sw_fi - sg_fi

    return {
        "dt_day": dt,
        "max_dp_diff_psi": float(np.max(np.abs(p_fi - p_impes))),
        "max_dsw_diff": float(np.max(np.abs(sw_fi - S_impes["w"]))),
        "max_dsg_diff": float(np.max(np.abs(sg_fi - S_impes["g"]))),
        "max_dso_diff": float(np.max(np.abs(so_fi - S_impes["o"]))),
        "impes_closure_err": float(np.max(np.abs(S_impes["o"] + S_impes["w"] + S_impes["g"] - 1.0))),
        "fi_well_p": float(p_fi[res.monitor_well_block]),
        "impes_well_p": float(p_impes[res.monitor_well_block]),
        "fi_iters": h_fi.iterasi,
    }

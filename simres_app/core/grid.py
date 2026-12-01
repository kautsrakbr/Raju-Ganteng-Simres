"""M2, M3, M4: Structured Reservoir Grid (up to 50x50+), 5-Point Connectivity, and Rock Properties.

Conventions (PRD TM6110):
    i = column index along x, 1..nx (West to East)
    j = row index along y,    1..ny (North to South)
    Report 1-based block number : n = (j - 1) * nx + i      (1..N)
    Internal 0-based index      : b = n - 1                 (0..N-1)
    Unknown ordering per block  : [p, Sw, Sg] at [3b, 3b+1, 3b+2], So = 1 - Sw - Sg
    1 rb = 5.615 ft^3
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict

import numpy as np

from simres_app.core.models import GridConfig, RockConfig

FT3_PER_RB = 5.615
TIDAK_ADA = -1
E, W, N, S = 0, 1, 2, 3
NAMA_ARAH = ("E", "W", "N", "S")
ARAH_X, ARAH_Y = 0, 1


@dataclass(frozen=True)
class Grid:
    nx: int
    ny: int
    dx_ft: float
    dy_ft: float
    h_ft: float
    nz: int = 1

    def __post_init__(self) -> None:
        if self.nx < 3 or self.ny < 3:
            raise ValueError(f"Grid minimal 3x3, bukan {self.nx}x{self.ny}")
        if self.dx_ft <= 0 or self.dy_ft <= 0 or self.h_ft <= 0:
            raise ValueError("dx_ft, dy_ft, h_ft harus > 0")

    @classmethod
    def from_config(cls, cfg: GridConfig) -> "Grid":
        return cls(cfg.nx, cfg.ny, cfg.dx_ft, cfg.dy_ft, cfg.h_ft, cfg.nz)

    @property
    def n_blok(self) -> int:
        return self.nx * self.ny

    @property
    def n_unknown(self) -> int:
        return 3 * self.n_blok

    def nomor(self, i: int, j: int) -> int:
        if not (1 <= i <= self.nx and 1 <= j <= self.ny):
            raise IndexError(f"(i={i}, j={j}) di luar grid {self.nx} x {self.ny}")
        return (j - 1) * self.nx + i

    def ij(self, n: int) -> tuple[int, int]:
        if not (1 <= n <= self.n_blok):
            raise IndexError(f"nomor blok {n} di luar 1..{self.n_blok}")
        return (n - 1) % self.nx + 1, (n - 1) // self.nx + 1

    def indeks(self, i: int, j: int) -> int:
        return self.nomor(i, j) - 1

    def ij_dari_indeks(self, b: int) -> tuple[int, int]:
        return self.ij(b + 1)

    @property
    def ij_sumur(self) -> tuple[int, int]:
        return (self.nx + 1) // 2, (self.ny + 1) // 2

    @property
    def nomor_sumur(self) -> int:
        return self.nomor(*self.ij_sumur)

    @property
    def indeks_sumur(self) -> int:
        return self.nomor_sumur - 1

    def indeks_unknown(self, b: int, k: int) -> int:
        return 3 * b + k


class Connectivity:
    """Vectorized 5-point stencil connectivity for 2D structured grid."""

    def __init__(self, grid: Grid):
        self.grid = grid
        nx, ny = grid.nx, grid.ny
        n = grid.n_blok

        idx = np.arange(n, dtype=np.int64).reshape(ny, nx)
        tetangga = np.full((n, 4), TIDAK_ADA, dtype=np.int64)

        # East (i < nx)
        tetangga[idx[:, :-1].ravel(), E] = idx[:, 1:].ravel()
        # West (i > 1)
        tetangga[idx[:, 1:].ravel(), W] = idx[:, :-1].ravel()
        # North (j > 1)
        tetangga[idx[1:, :].ravel(), N] = idx[:-1, :].ravel()
        # South (j < ny)
        tetangga[idx[:-1, :].ravel(), S] = idx[1:, :].ravel()

        self.tetangga = tetangga

        # Unique connections: b1 -> East (x), b1 -> South (y)
        b1_x = idx[:, :-1].ravel()
        b2_x = idx[:, 1:].ravel()
        b1_y = idx[:-1, :].ravel()
        b2_y = idx[1:, :].ravel()

        self.k_blok1 = np.concatenate([b1_x, b1_y])
        self.k_blok2 = np.concatenate([b2_x, b2_y])
        self.k_arah = np.concatenate([
            np.full(len(b1_x), ARAH_X, dtype=np.int64),
            np.full(len(b1_y), ARAH_Y, dtype=np.int64),
        ])

    @property
    def n_koneksi(self) -> int:
        return len(self.k_blok1)

    def jumlah_tetangga(self) -> np.ndarray:
        return (self.tetangga != TIDAK_ADA).sum(axis=1)

    def daftar_tetangga(self, b: int) -> Dict[str, int]:
        return {
            NAMA_ARAH[k]: int(self.tetangga[b, k])
            for k in range(4)
            if self.tetangga[b, k] != TIDAK_ADA
        }


def jumlah_koneksi_teori(nx: int, ny: int) -> int:
    return (nx - 1) * ny + (ny - 1) * nx


class Rock:
    """M4: Rock properties and pressure-dependent pore volume Vp(p)."""

    def __init__(self, grid: Grid, cfg: RockConfig):
        self.grid = grid
        self.cfg = cfg
        n = grid.n_blok
        self.phi = np.full(n, float(cfg.porositas), dtype=float)
        self.kx = np.full(n, float(cfg.kx_md), dtype=float)
        self.ky = np.full(n, float(cfg.ky_md), dtype=float)
        self.cr = float(cfg.cr_per_psi)
        self.p_ref = float(cfg.p_ref_porositas_psia)

        if cfg.heterogeneity_mode == "channel":
            # Deterministic high-perm fluvial channel along diagonal
            jj, ii = np.meshgrid(np.arange(grid.ny), np.arange(grid.nx), indexing="ij")
            dist = np.abs(ii / max(grid.nx - 1, 1) - jj / max(grid.ny - 1, 1))
            factor = 0.5 + 1.8 * np.exp(-((dist / 0.18) ** 2))
            self.kx = (cfg.kx_md * factor).ravel()
            self.ky = (cfg.ky_md * factor).ravel()
            self.phi = np.clip((cfg.porositas * (0.88 + 0.22 * np.exp(-((dist / 0.25) ** 2)))).ravel(), 0.05, 0.45)
        elif cfg.heterogeneity_mode == "radial_damage":
            # Deterministic radial permeability gradient from center
            jj, ii = np.meshgrid(np.arange(grid.ny), np.arange(grid.nx), indexing="ij")
            ic, jc = (grid.nx - 1) / 2.0, (grid.ny - 1) / 2.0
            r = np.hypot((ii - ic) / max(grid.nx / 2.0, 1.0), (jj - jc) / max(grid.ny / 2.0, 1.0))
            factor = 0.65 + 0.70 * np.clip(r, 0.0, 1.0)
            self.kx = (cfg.kx_md * factor).ravel()
            self.ky = (cfg.ky_md * factor).ravel()

        self.vb_ft3 = np.full(n, grid.dx_ft * grid.dy_ft * grid.h_ft, dtype=float)
        self.vp_ref_rb = self.vb_ft3 * self.phi / FT3_PER_RB

    def vp(self, p: np.ndarray | float) -> np.ndarray:
        """Pore volume [rb] per block at pressure p."""
        if self.cr == 0.0:
            return self.vp_ref_rb.copy()
        return self.vp_ref_rb * np.exp(self.cr * (np.asarray(p, dtype=float) - self.p_ref))

    def dvp_dp(self, p: np.ndarray | float) -> np.ndarray:
        """dVp/dp [rb/psi]."""
        if self.cr == 0.0:
            return np.zeros(self.grid.n_blok, dtype=float)
        return self.cr * self.vp(p)

"""M15-M20: Vectorized 5-Color Sparse Jacobian, Full/Quasi-Newton Solver, Symmetry Diagnostics, and Time Stepping.

Major backend improvements over baseline:
  1. Fully vectorized NumPy CSC Jacobian assembly with 5-color graph coloring
     (i + 2j) mod 5 — eliminates Python nested loops so 50x50 grids (2,500 blocks,
     7,500 unknowns) assemble in milliseconds.
  2. Reuses precomputed old-timestep accumulation during all 30 coloring evaluations.
  3. Supports both Full Newton-Raphson (re-assembles J every iteration) and
     Quasi-Newton / Chord-Newton (reuses LU factorization when residual contracts
     smoothly, dramatically accelerating large 50x50 runs).
  4. Built-in Jacobian symmetry diagnostics (B2: scalar/block pattern asymmetry,
     Frobenius relative asymmetry, mirror error x/y/transpose).
  5. Progress, log, and cancellation callbacks for responsive PyQt6 worker threads.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Tuple

import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spl

from simres_app.core.grid import TIDAK_ADA, Connectivity, Grid, Rock
from simres_app.core.models import ProjectConfig
from simres_app.core.physics import PHASE_NAMES, Residual, initial_state, inventori
from simres_app.core.pvt import PVT, PvtRangeError
from simres_app.core.relperm import RelPerm

BATAS_CEPAT = 0.6
NAMA_INV = {"o": "OIP", "w": "WIP", "g": "GIP"}


class VectorizedJacobian:
    """M15: Vectorized sparse 3N x 3N numerical Jacobian via 5-color graph coloring."""

    def __init__(
        self,
        res: Residual,
        eps_p: float = 1.0e-3,
        eps_s: float = 1.0e-6,
    ):
        self.res = res
        self.grid = res.grid
        self.conn = res.conn
        self.eps_p = float(eps_p)
        self.eps_s = float(eps_s)
        self.p_min = res.pvt.p_min
        self.p_maks = res.pvt.p_maks

        n = self.grid.n_blok
        idx = np.arange(n, dtype=np.int64)
        ii = idx % self.grid.nx + 1
        jj = idx // self.grid.nx + 1
        self.warna = (ii + 2 * jj) % 5

        # Build vectorized structural (row_block, col_block) pairs: self + valid neighbors
        tet = self.conn.tetangga  # (n, 4)
        r_parts = [idx]
        c_parts = [idx]
        for d in range(4):
            valid = tet[:, d] != TIDAK_ADA
            r_parts.append(tet[valid, d])
            c_parts.append(idx[valid])
        self._blk_r = np.concatenate(r_parts)  # length M (approx 5N)
        self._blk_c = np.concatenate(c_parts)
        self._n_blk_pairs = len(self._blk_r)

        # Precompute scalar COO indices for all 3x3 entries of every block pair:
        # Ordering: for each block pair p, for m in 0..2 (row phase), for k in 0..2 (col var)
        # Layout as shape (M, 3, 3) -> flat size 9*M
        m_off = np.arange(3, dtype=np.int64)[None, :, None]
        k_off = np.arange(3, dtype=np.int64)[None, None, :]
        rows_3d = 3 * self._blk_r[:, None, None] + m_off + 0 * k_off
        cols_3d = 3 * self._blk_c[:, None, None] + 0 * m_off + k_off
        self._rows_flat = rows_3d.ravel()
        self._cols_flat = cols_3d.ravel()

        # Precompute per-color masks over block pairs (for 5-color vectorized assembly)
        self._color_cells: List[np.ndarray] = []
        self._color_pair_idx: List[np.ndarray] = []
        self._color_pair_r: List[np.ndarray] = []
        self._color_pair_c: List[np.ndarray] = []
        for w in range(5):
            cells_w = np.flatnonzero(self.warna == w)
            pair_mask = self.warna[self._blk_c] == w
            p_idx = np.flatnonzero(pair_mask)
            self._color_cells.append(cells_w)
            self._color_pair_idx.append(p_idx)
            self._color_pair_r.append(self._blk_r[p_idx])
            self._color_pair_c.append(self._blk_c[p_idx])

        # Precompute CSC structure permutation once so every assembly is a pure data fill!
        dummy = sp.coo_matrix(
            (np.arange(1, len(self._rows_flat) + 1, dtype=np.int64), (self._rows_flat, self._cols_flat)),
            shape=(3 * n, 3 * n),
        ).tocsc()
        self._csc_indptr = dummy.indptr
        self._csc_indices = dummy.indices
        self._csc_perm = dummy.data - 1  # maps flat COO values -> CSC data order
        self._shape = (3 * n, 3 * n)

    @property
    def nnz_struktural(self) -> int:
        return len(self._rows_flat)

    def _skema(self, x: np.ndarray, k: int, sel: np.ndarray) -> Tuple[np.ndarray, np.ndarray, float]:
        h = self.eps_p if k == 0 else self.eps_s
        v = x[3 * sel + k]
        if k == 0:
            lo = np.full(len(v), self.p_min, dtype=float)
            up = np.full(len(v), self.p_maks, dtype=float)
        elif k == 1:
            lo = np.zeros(len(v), dtype=float)
            up = 1.0 - x[3 * sel + 2]
        else:
            lo = np.zeros(len(v), dtype=float)
            up = 1.0 - x[3 * sel + 1]
        a = (v + h <= up).astype(float)
        b = (v - h >= lo).astype(float)
        if np.any(a + b == 0.0):
            raise ValueError("Rentang valid terlalu sempit untuk perturbasi h.")
        return a, b, h

    def hitung(
        self,
        x: np.ndarray,
        x_lama: np.ndarray,
        dt: float,
        metode: str = "warna",
        lama_cache: Optional[Dict[str, np.ndarray]] = None,
    ) -> sp.csc_matrix:
        """Assemble 3N x 3N sparse CSC Jacobian at state x."""
        x = np.asarray(x, dtype=float)
        if lama_cache is None:
            xl = np.asarray(x_lama, dtype=float)
            lama_cache = self.res.akumulasi(xl[0::3], xl[1::3], xl[2::3])

        vals = np.empty((self._n_blk_pairs, 3, 3), dtype=float)
        n = self.grid.n_blok

        if metode == "warna":
            den_per_cell = np.empty(n, dtype=float)
            for w in range(5):
                cells = self._color_cells[w]
                if len(cells) == 0:
                    continue
                p_idx = self._color_pair_idx[w]
                pr = self._color_pair_r[w]
                pc = self._color_pair_c[w]
                for k in range(3):
                    a, b, h = self._skema(x, k, cells)
                    xp = x.copy()
                    xm = x.copy()
                    idx_u = 3 * cells + k
                    xp[idx_u] += a * h
                    xm[idx_u] -= b * h
                    Rp = self.res.hitung_dengan_akumulasi_lama(xp, lama_cache, dt)
                    Rm = self.res.hitung_dengan_akumulasi_lama(xm, lama_cache, dt)
                    dR = (Rp - Rm).reshape(n, 3)
                    den_per_cell[cells] = (a + b) * h
                    vals[p_idx, :, k] = dR[pr, :] / den_per_cell[pc, None]
        elif metode == "penuh":
            # Full column-by-column verification mode (for small grids / testing)
            pair_by_c = [np.flatnonzero(self._blk_c == c) for c in range(n)]
            for c in range(n):
                sel = np.array([c], dtype=np.int64)
                p_idx = pair_by_c[c]
                pr = self._blk_r[p_idx]
                for k in range(3):
                    a, b, h = self._skema(x, k, sel)
                    xp = x.copy()
                    xm = x.copy()
                    xp[3 * c + k] += a[0] * h
                    xm[3 * c + k] -= b[0] * h
                    Rp = self.res.hitung_dengan_akumulasi_lama(xp, lama_cache, dt)
                    Rm = self.res.hitung_dengan_akumulasi_lama(xm, lama_cache, dt)
                    dR = (Rp - Rm).reshape(n, 3)
                    vals[p_idx, :, k] = dR[pr, :] / ((a[0] + b[0]) * h)
        else:
            raise ValueError(f"Metode Jacobian tidak dikenal: {metode!r}")

        data = vals.ravel()[self._csc_perm]
        return sp.csc_matrix((data, self._csc_indices.copy(), self._csc_indptr.copy()), shape=self._shape)


# --------------------------------------------------------------- Symmetry & Scaling Diagnostics (B2)
def skala_tak_berdimensi(res: Residual, x_lama: np.ndarray, dt: float) -> Tuple[np.ndarray, np.ndarray]:
    baris = res.skala_normalisasi(x_lama) / dt
    kolom = np.tile([1000.0, 1.0, 1.0], res.grid.n_blok)
    return baris, kolom


def asimetri_relatif(J: sp.spmatrix | np.ndarray) -> float:
    if sp.issparse(J):
        norm = spl.norm
    else:
        J = np.asarray(J, dtype=float)
        norm = np.linalg.norm
    denom = float(norm(J))
    return float(norm(J - J.T) / denom) if denom > 0 else 0.0


def permutasi_cermin(grid: Grid, mode: str) -> np.ndarray:
    idx = np.arange(grid.n_blok, dtype=np.int64)
    i = idx % grid.nx + 1
    j = idx // grid.nx + 1
    if mode == "x":
        i2, j2 = grid.nx + 1 - i, j
    elif mode == "y":
        i2, j2 = i, grid.ny + 1 - j
    elif mode == "transpos":
        if grid.nx != grid.ny:
            raise ValueError("Transpos hanya untuk grid persegi.")
        i2, j2 = j, i
    else:
        raise ValueError(mode)
    return (j2 - 1) * grid.nx + (i2 - 1)


def galat_cermin(Jn: sp.spmatrix, grid: Grid, mode: str, abaikan: float = 1e-12) -> float:
    sigma = permutasi_cermin(grid, mode)
    mat = sp.bsr_matrix(Jn, blocksize=(3, 3))
    blok = {
        (r, int(mat.indices[i])): mat.data[i]
        for r in range(grid.n_blok)
        for i in range(mat.indptr[r], mat.indptr[r + 1])
    }
    besar = float(np.abs(mat.data).max(initial=0.0))
    nol = np.zeros((3, 3))
    maks = 0.0
    for (r, c), asli in blok.items():
        cermin = blok.get((int(sigma[r]), int(sigma[c])), nol)
        skala = max(float(np.abs(asli).max()), float(np.abs(cermin).max()))
        if skala and skala >= abaikan * besar:
            maks = max(maks, float(np.abs(asli - cermin).max()) / skala)
    return maks


def diagnostik_simetri(
    res: Residual, cfg: ProjectConfig, x: np.ndarray, x_lama: np.ndarray, dt: float
) -> Tuple[Dict[str, object], sp.csc_matrix, sp.csc_matrix]:
    """Compute B2 Jacobian symmetry diagnostics and return (summary_dict, J_raw, J_norm)."""
    jac = VectorizedJacobian(res, cfg.numerics.eps_p_psi, cfg.numerics.eps_s)
    J = jac.hitung(x, x_lama, dt, metode="warna")
    sb, sk = skala_tak_berdimensi(res, x_lama, dt)
    Jn = sp.diags(1.0 / sb) @ J @ sp.diags(sk)
    Jn = Jn.tocsc()

    pola = Jn.copy()
    ambang = 1e-9 * float(np.abs(pola.data).max(initial=0.0))
    pola.data = (np.abs(pola.data) > ambang).astype(np.int8)
    pola.eliminate_zeros()
    skalar = pola.tocoo()
    grid = res.grid
    blok = sp.coo_matrix(
        (np.ones_like(skalar.data), (skalar.row // 3, skalar.col // 3)),
        shape=(grid.n_blok, grid.n_blok),
    ).tocsc()
    blok.data[:] = 1

    modes = ("x", "y", "transpos") if grid.nx == grid.ny else ("x", "y")
    info = {
        "n_unknown": 3 * grid.n_blok,
        "nnz_structural": int(J.nnz),
        "nnz_active": int(pola.nnz),
        "pola_skalar_tidak_simetris": int((pola != pola.T).nnz),
        "pola_blok_tidak_simetris": int((blok != blok.T).nnz),
        "asimetri_relatif_mentah": asimetri_relatif(J),
        "asimetri_relatif_ternormalisasi": asimetri_relatif(Jn),
        "galat_cermin_per_arah": {m: float(galat_cermin(Jn, grid, m)) for m in modes},
    }
    return info, J, Jn


# --------------------------------------------------------------- M16-M18: Nonlinear & Linear Solver
@dataclass
class HasilNewton:
    konvergen: bool
    x: np.ndarray
    alasan: str
    iterasi: int
    riwayat: List[Dict[str, float]] = field(default_factory=list)
    jacobian_evals: int = 0


class NewtonSolver:
    """M16-M18: Full Newton-Raphson and Quasi-Newton (LU reuse) with scaled SuperLU."""

    def __init__(self, res: Residual, cfg: ProjectConfig):
        self.res = res
        self.cfg = cfg
        nu = cfg.numerics
        self.jac = VectorizedJacobian(res, nu.eps_p_psi, nu.eps_s)
        self.k_maks = int(nu.k_maks)
        self.tol_res = float(nu.tol_residual)
        self.tol_dp = float(nu.tol_dp_psi)
        self.tol_ds = float(nu.tol_ds)
        self.maks_dp = float(nu.maks_dp_psi)
        self.maks_ds = float(nu.maks_ds)
        self.tol_lin = float(nu.tol_linear)
        self.nonlinear_method = str(nu.nonlinear_method)
        self.jacobian_method = str(nu.jacobian_method)
        self.quasi_reuse_ratio = float(nu.quasi_reuse_ratio)
        self.p_min = res.pvt.p_min
        self.p_maks = res.pvt.p_maks

    def dalam_rentang(self, x: np.ndarray) -> bool:
        p, sw, sg = x[0::3], x[1::3], x[2::3]
        return bool(
            np.all(
                (p >= self.p_min)
                & (p <= self.p_maks)
                & (sw >= 0.0)
                & (sg >= 0.0)
                & (1.0 - sw - sg >= 0.0)
            )
        )

    def faktor_damping(self, delta: np.ndarray) -> float:
        dp = float(np.abs(delta[0::3]).max())
        ds = float(max(np.abs(delta[1::3]).max(), np.abs(delta[2::3]).max()))
        a = 1.0
        if dp > self.maks_dp:
            a = min(a, self.maks_dp / dp)
        if ds > self.maks_ds:
            a = min(a, self.maks_ds / ds)
        return a

    def langkah(self, x_lama: np.ndarray, dt: float) -> HasilNewton:
        """Solve one implicit time step x^n -> x^{n+1}. x_lama is never mutated."""
        x_lama = np.asarray(x_lama, dtype=float)
        if not self.dalam_rentang(x_lama):
            raise ValueError("State level n berada di luar rentang fisik/PVT valid.")

        x = x_lama.copy()
        riwayat: List[Dict[str, float]] = []
        d_prev_ok = False
        jac_evals = 0

        # Precompute old-level accumulation and scaling factors once per step
        pn, swn, sgn = x_lama[0::3], x_lama[1::3], x_lama[2::3]
        lama_cache = self.res.akumulasi(pn, swn, sgn)
        skala_norm = self.res.skala_normalisasi(x_lama)
        sb = skala_norm / dt
        sk = np.tile([1000.0, 1.0, 1.0], self.res.grid.n_blok)
        inv_sb_diag = sp.diags(1.0 / sb)
        sk_diag = sp.diags(sk)

        cached_lu = None
        cached_Js = None
        prev_rmax = float("inf")

        def make_res(ok: bool, alasan: str, k: int) -> HasilNewton:
            return HasilNewton(ok, x.copy() if ok else x_lama.copy(), alasan, k, riwayat, jac_evals)

        for k in range(self.k_maks + 1):
            try:
                R = self.res.hitung_dengan_akumulasi_lama(x, lama_cache, dt)
            except PvtRangeError:
                return make_res(False, "di_luar_rentang", k)

            r_hat = R * dt / skala_norm
            if not np.all(np.isfinite(r_hat)):
                return make_res(False, "tidak_hingga", k)

            rmax = float(np.abs(r_hat).max())
            rec: Dict[str, float] = {
                "k": k,
                "r_o": float(np.abs(r_hat[0::3]).max()),
                "r_w": float(np.abs(r_hat[1::3]).max()),
                "r_g": float(np.abs(r_hat[2::3]).max()),
                "r_maks": rmax,
                "dp_mentah": float("nan"),
                "ds_mentah": float("nan"),
                "alpha": float("nan"),
                "res_linear": float("nan"),
                "iter_linear": 0,
                "reused_jac": 0,
            }
            riwayat.append(rec)

            if k >= 1 and d_prev_ok and rmax <= self.tol_res and self.dalam_rentang(x):
                return make_res(True, "konvergen", k)
            if k == self.k_maks:
                break

            # Decide whether to reuse LU factorization in Quasi-Newton mode
            can_reuse = (
                self.nonlinear_method == "quasi_newton"
                and cached_lu is not None
                and k >= 1
                and rmax < self.quasi_reuse_ratio * prev_rmax
            )

            try:
                if can_reuse:
                    y = cached_lu.solve(-r_hat)
                    nr = float(np.linalg.norm(-r_hat))
                    rl = 0.0 if nr == 0 else float(np.linalg.norm(cached_Js @ y + r_hat) / nr)
                    rec["reused_jac"] = 1
                else:
                    J = self.jac.hitung(x, x_lama, dt, metode=self.jacobian_method, lama_cache=lama_cache)
                    jac_evals += 1
                    Js = (inv_sb_diag @ J @ sk_diag).tocsc()
                    lu = spl.splu(Js)
                    y = lu.solve(-r_hat)
                    nr = float(np.linalg.norm(-r_hat))
                    rl = 0.0 if nr == 0 else float(np.linalg.norm(Js @ y + r_hat) / nr)
                    cached_lu = lu
                    cached_Js = Js
                    rec["reused_jac"] = 0
                delta = sk * y
            except (RuntimeError, ValueError, PvtRangeError):
                # If Quasi-Newton failed on reused LU, try refreshing Jacobian once
                if can_reuse:
                    try:
                        J = self.jac.hitung(x, x_lama, dt, metode=self.jacobian_method, lama_cache=lama_cache)
                        jac_evals += 1
                        Js = (inv_sb_diag @ J @ sk_diag).tocsc()
                        lu = spl.splu(Js)
                        y = lu.solve(-r_hat)
                        nr = float(np.linalg.norm(-r_hat))
                        rl = 0.0 if nr == 0 else float(np.linalg.norm(Js @ y + r_hat) / nr)
                        cached_lu = lu
                        cached_Js = Js
                        delta = sk * y
                        rec["reused_jac"] = 0
                    except (RuntimeError, ValueError, PvtRangeError):
                        return make_res(False, "linear_gagal", k)
                else:
                    return make_res(False, "linear_gagal", k)

            rec["res_linear"] = rl
            rec["iter_linear"] = 1
            if not np.all(np.isfinite(delta)):
                return make_res(False, "tidak_hingga", k)
            if rl > self.tol_lin:
                return make_res(False, "linear_gagal", k)

            dp = float(np.abs(delta[0::3]).max())
            ds = float(max(np.abs(delta[1::3]).max(), np.abs(delta[2::3]).max()))
            rec["dp_mentah"] = dp
            rec["ds_mentah"] = ds
            d_ok = (dp <= self.tol_dp) and (ds <= self.tol_ds)

            if k == 0 and rmax <= self.tol_res and d_ok:
                rec["alpha"] = 0.0
                return make_res(True, "konvergen", 0)

            a = self.faktor_damping(delta)
            for _ in range(12):
                x_coba = x + a * delta
                if self.dalam_rentang(x_coba):
                    break
                a *= 0.5
            else:
                return make_res(False, "di_luar_rentang", k)

            rec["alpha"] = a
            prev_rmax = rmax
            x = x_coba
            d_prev_ok = d_ok

        return make_res(False, "batas_iterasi", self.k_maks)


# --------------------------------------------------------------- M19-M20: Mass Balance & Time Loop
class MassBalance:
    def __init__(self, res: Residual):
        self.res = res

    def inventori(self, x: np.ndarray) -> Dict[str, float]:
        p, sw, sg = x[0::3], x[1::3], x[2::3]
        inv = inventori(self.res.rock, self.res.pvt, p, sw, sg)
        return {f: inv[NAMA_INV[f]][1] for f in PHASE_NAMES}

    def laju_masuk(self, x: np.ndarray) -> Dict[str, float]:
        p, sw, sg = x[0::3], x[1::3], x[2::3]
        lam = self.res.aliran.mobilitas_blok(p, sw, sg)
        rso = self.res.pvt.Rso(p)
        src = self.res.sumber(p, sw, sg, lam_blok=lam, rso_blok=rso)
        bat = self.res._aliran_batas(p, lam, rso)
        return {f: float(src[f].sum() + bat[f].sum()) for f in PHASE_NAMES}

    def galat_step(self, x_lama: np.ndarray, x_baru: np.ndarray, dt: float) -> Dict[str, float]:
        a = self.inventori(x_lama)
        b = self.inventori(x_baru)
        q = self.laju_masuk(x_baru)
        return {f: b[f] - a[f] - dt * q[f] for f in PHASE_NAMES}


@dataclass
class SimulationResult:
    status: str  # selesai | berhenti_dt_min | dibatalkan
    pesan: str
    method_name: str
    elapsed_sec: float
    t_terakhir: float
    x_akhir: np.ndarray
    grid: Grid
    conn: Connectivity
    rock: Rock
    pvt: PVT
    relperm: RelPerm
    residual_obj: Residual
    states: List[Tuple[float, np.ndarray]] = field(default_factory=list)
    langkah: List[Dict[str, object]] = field(default_factory=list)
    neraca_kumulatif: Dict[str, Dict[str, float]] = field(default_factory=dict)
    jacobian_diag: Optional[Dict[str, object]] = None
    last_jacobian_raw: Optional[sp.csc_matrix] = None
    last_jacobian_norm: Optional[sp.csc_matrix] = None
    total_jacobian_evals: int = 0

    @property
    def diterima(self) -> List[Dict[str, object]]:
        return [r for r in self.langkah if r["status"] == "diterima"]

    @property
    def ditolak(self) -> List[Dict[str, object]]:
        return [r for r in self.langkah if r["status"] == "ditolak"]

    @property
    def total_newton_iters(self) -> int:
        return sum(int(r["iterasi"]) for r in self.langkah)


def run_simulation(
    cfg: ProjectConfig,
    *,
    method_override: Optional[str] = None,
    compute_jacobian_diag: bool = True,
    progress_cb: Optional[Callable[[float, str, Optional[Dict[str, object]]], None]] = None,
    cancel_check: Optional[Callable[[], bool]] = None,
) -> SimulationResult:
    """Execute full 3-phase black-oil simulation from t=0 to t_akhir."""
    t_start = time.perf_counter()

    # Build model objects
    grid = Grid.from_config(cfg.grid)
    conn = Connectivity(grid)
    rock = Rock(grid, cfg.rock)
    pvt = PVT(cfg.pvt_rows)
    relperm = RelPerm(cfg.relperm)
    res = Residual(grid, conn, rock, pvt, relperm, cfg)

    # Optionally override nonlinear method (e.g. for Newton vs Quasi-Newton comparison)
    orig_method = cfg.numerics.nonlinear_method
    if method_override is not None:
        cfg.numerics.nonlinear_method = method_override
    try:
        newton = NewtonSolver(res, cfg)
    finally:
        cfg.numerics.nonlinear_method = orig_method

    method_used = method_override or orig_method
    nm = MassBalance(res)
    x0, _, _, _, _ = initial_state(grid, cfg)
    x = x0.copy()
    x_prev_accepted = x0.copy()
    dt_last_accepted = cfg.time.dt0_hari

    inv0 = nm.inventori(x)
    inv_awal = dict(inv0)
    sum_q = {f: 0.0 for f in PHASE_NAMES}

    w = cfg.time
    nu = cfg.numerics
    dt0, dt_min, dt_maks = w.dt0_hari, w.dt_min_hari, w.dt_maks_hari
    t_akhir, growth, cut = w.t_akhir_hari, w.growth, w.cut
    tol_mbe = nu.tol_mbe
    growth_setiap_step = bool(w.growth_setiap_step)

    t = 0.0
    dt = dt0
    nomor = 0
    total_jac_evals = 0

    states: List[Tuple[float, np.ndarray]] = [(0.0, x.copy())]
    langkah: List[Dict[str, object]] = []
    status = "selesai"
    pesan = ""
    selesai_tol = 1e-12 * t_akhir

    if progress_cb:
        progress_cb(0.0, f"Inisialisasi grid {grid.nx}x{grid.ny} ({grid.n_blok:,} blok, {grid.n_unknown:,} unknowns) | {method_used}", None)

    while t_akhir - t > selesai_tol:
        if cancel_check and cancel_check():
            status = "dibatalkan"
            pesan = f"Simulasi dibatalkan pengguna pada t = {t:.4g} hari."
            break

        dt_coba = min(dt, dt_maks)
        if growth_setiap_step:
            dt_coba = min(dt_coba, t_akhir - t)
            if dt_coba < dt_min and not np.isclose(dt_coba, dt_min, rtol=1e-12, atol=0.0):
                status = "berhenti_dt_min"
                pesan = (
                    f"BERHENTI: dt = {dt_coba:.3e} hari < dt_min = {dt_min:.3e} hari "
                    f"pada t = {t:.6g} hari (sisa waktu di bawah langkah minimum)."
                )
                break
        elif t + dt_coba >= t_akhir - dt_min:
            dt_coba = t_akhir - t

        nomor += 1
        h = newton.langkah(x.copy(), dt_coba)
        total_jac_evals += h.jacobian_evals

        rek: Dict[str, object] = {
            "no": nomor,
            "t_awal": t,
            "dt": dt_coba,
            "iterasi": h.iterasi,
            "jac_evals": h.jacobian_evals,
            "alasan": h.alasan,
            "status": "ditolak",
            "e_o": float("nan"),
            "e_w": float("nan"),
            "e_g": float("nan"),
            "p_sumur": float("nan"),
            "t_akhir_step": t,
            "q_o": float("nan"),
            "q_w": float("nan"),
            "q_g": float("nan"),
            "prod_kum_o": float("nan"),
            "prod_kum_w": float("nan"),
            "prod_kum_g": float("nan"),
            "r_maks_akhir": float(h.riwayat[-1]["r_maks"]) if h.riwayat else float("nan"),
            "newton": h.riwayat,
        }

        lolos = False
        if h.konvergen:
            E = nm.galat_step(x, h.x, dt_coba)
            for f in PHASE_NAMES:
                denom = inv0[f] if inv0[f] > 0.0 else 1.0
                rek["e_" + f] = abs(E[f]) / denom
            lolos = all(float(rek["e_" + f]) <= tol_mbe for f in PHASE_NAMES)
            if not lolos:
                rek["alasan"] = "neraca_massa"

        if lolos:
            q = nm.laju_masuk(h.x)
            for f in PHASE_NAMES:
                sum_q[f] += dt_coba * q[f]
            x_prev_accepted = x.copy()
            dt_last_accepted = dt_coba
            x = h.x
            t += dt_coba
            p_w = float(x[3 * res.monitor_well_block])
            rek.update(
                status="diterima",
                t_akhir_step=t,
                p_sumur=p_w,
                q_o=q["o"],
                q_w=q["w"],
                q_g=q["g"],
                prod_kum_o=-sum_q["o"],
                prod_kum_w=-sum_q["w"],
                prod_kum_g=-sum_q["g"],
            )
            states.append((t, x.copy()))
            cepat = h.iterasi <= BATAS_CEPAT * newton.k_maks
            dt = min(growth * dt_coba, dt_maks) if (growth_setiap_step or cepat) else dt_coba
            if progress_cb:
                pct = min(100.0, 100.0 * t / max(t_akhir, 1e-12))
                msg = (
                    f"Step #{nomor:02d} ACCEPTED | t={t:6.3f}/{t_akhir:g} d | dt={dt_coba:.3g} d | "
                    f"iter={h.iterasi} (J={h.jacobian_evals}) | P_well={p_w:.2f} psia | "
                    f"|r|_max={rek['r_maks_akhir']:.2e}"
                )
                progress_cb(pct, msg, rek)
        else:
            dt = cut * dt_coba
            if progress_cb:
                pct = min(100.0, 100.0 * t / max(t_akhir, 1e-12))
                msg = (
                    f"Step #{nomor:02d} REJECTED ({rek['alasan']}) | dt={dt_coba:.3g} -> {dt:.3g} d | "
                    f"iter={h.iterasi}"
                )
                progress_cb(pct, msg, rek)
            if dt < dt_min:
                langkah.append(rek)
                status = "berhenti_dt_min"
                pesan = (
                    f"BERHENTI: dt = {dt:.3e} hari < dt_min = {dt_min:.3e} hari "
                    f"pada t = {t:.6g} hari (alasan: {rek['alasan']})."
                )
                break
        langkah.append(rek)

    akhir = nm.inventori(x)
    neraca_kum = {
        f: {
            "inventori_awal": inv_awal[f],
            "inventori_akhir": akhir[f],
            "sumber_kumulatif": sum_q[f],
            "galat": akhir[f] - inv_awal[f] - sum_q[f],
            "galat_relatif": abs(akhir[f] - inv_awal[f] - sum_q[f]) / (inv_awal[f] if inv_awal[f] > 0 else 1.0),
        }
        for f in PHASE_NAMES
    }

    if status == "selesai":
        pesan = f"Selesai sampai t = {t:.6g} hari ({len([r for r in langkah if r['status']=='diterima'])} step diterima)."

    jac_diag = None
    last_J = None
    last_Jn = None
    if compute_jacobian_diag and len(states) >= 2:
        try:
            jac_diag, last_J, last_Jn = diagnostik_simetri(res, cfg, x, x_prev_accepted, dt_last_accepted)
        except Exception:
            jac_diag = None

    elapsed = time.perf_counter() - t_start
    if progress_cb:
        progress_cb(100.0 if status == "selesai" else min(99.0, 100.0 * t / max(t_akhir, 1e-12)), f"{pesan} ({elapsed:.2f}s)", None)

    return SimulationResult(
        status=status,
        pesan=pesan,
        method_name=method_used,
        elapsed_sec=elapsed,
        t_terakhir=t,
        x_akhir=x.copy(),
        grid=grid,
        conn=conn,
        rock=rock,
        pvt=pvt,
        relperm=relperm,
        residual_obj=res,
        states=states,
        langkah=langkah,
        neraca_kumulatif=neraca_kum,
        jacobian_diag=jac_diag,
        last_jacobian_raw=last_J,
        last_jacobian_norm=last_Jn,
        total_jacobian_evals=total_jac_evals,
    )

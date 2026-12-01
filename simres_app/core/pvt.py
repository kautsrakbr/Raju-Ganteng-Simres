"""M5 & M6: 3-Phase Black-Oil PVT Table, Linear Interpolation, and Synthetic Generator.

Implements PRD TM6110 Appendix C synthetic PVT equations and strict linear
interpolation without silent extrapolation (raises PvtRangeError outside table bounds).
Units:
  p   : psia
  Bo  : rb/STB
  Bw  : rb/STB
  Bg  : rb/scf
  mu  : cP
  Rso : scf/STB
"""
from __future__ import annotations

import csv
import math
from pathlib import Path
from typing import Dict, List, Mapping, Sequence

import numpy as np

PVT_NAMES = ("Bo", "Bw", "Bg", "muo", "muw", "mug", "Rso")
PVT_COLUMNS = {
    "p": "p_psia",
    "Bo": "Bo_rb_STB",
    "Bw": "Bw_rb_STB",
    "Bg": "Bg_rb_scf",
    "muo": "muo_cp",
    "muw": "muw_cp",
    "mug": "mug_cp",
    "Rso": "Rso_scf_STB",
}
CSV_HEADER = [
    "p_psia",
    "Bo_rb_STB",
    "Bw_rb_STB",
    "Bg_rb_scf",
    "muo_cp",
    "muw_cp",
    "mug_cp",
    "Rso_scf_STB",
]


class PvtRangeError(ValueError):
    """Raised when pressure falls outside the tabulated PVT domain."""


def generate_synthetic_pvt_rows(
    p_min: float = 500.0,
    p_max: float = 5000.0,
    step: float = 500.0,
    p_ref: float = 3000.0,
    bo_ref: float = 1.20,
    co: float = 1.0e-5,
    bw_ref: float = 1.00,
    cw: float = 3.0e-6,
    z_factor: float = 0.9,
    temp_rankine: float = 640.0,
    muo: float = 0.8,
    muw: float = 0.5,
    mug: float = 0.02,
    rso_max: float = 0.0,
    p_bubble: float = 3000.0,
) -> List[Dict[str, float]]:
    """Generate synthetic PVT rows per PRD Appendix C.

    Default parameters reproduce data/pvt_table.csv verbatim:
        Bo(p) = 1.20 * exp(-1e-5 * (p - 3000))
        Bw(p) = 1.00 * exp(-3e-6 * (p - 3000))
        Bg(p) = 0.00504 * z * T / p
        mu_o = 0.8 cP, mu_w = 0.5 cP, mu_g = 0.02 cP, Rso = 0 scf/STB
    When rso_max > 0, linear dissolved gas up to p_bubble is generated.
    """
    if step <= 0 or p_max <= p_min or p_min <= 0:
        raise ValueError("Invalid pressure grid for synthetic PVT generation.")
    n_pts = int(round((p_max - p_min) / step)) + 1
    pressures = [p_min + k * step for k in range(n_pts)]
    if pressures[-1] < p_max - 1e-9:
        pressures.append(p_max)

    rows: List[Dict[str, float]] = []
    for p in pressures:
        bo = bo_ref * math.exp(-co * (p - p_ref))
        bw = bw_ref * math.exp(-cw * (p - p_ref))
        bg = 0.00504 * z_factor * temp_rankine / p
        if rso_max > 0.0:
            rso = rso_max * min(p / max(p_bubble, 1.0), 1.0)
        else:
            rso = 0.0
        rows.append({
            "p_psia": float(p),
            "Bo_rb_STB": float(bo),
            "Bw_rb_STB": float(bw),
            "Bg_rb_scf": float(bg),
            "muo_cp": float(muo),
            "muw_cp": float(muw),
            "mug_cp": float(mug),
            "Rso_scf_STB": float(rso),
        })
    return rows


def rows_to_table(rows: Sequence[Mapping[str, float]]) -> Dict[str, np.ndarray]:
    """Convert list of row dicts into column-oriented NumPy arrays."""
    if len(rows) < 2:
        raise ValueError("PVT table must contain at least 2 pressure rows.")
    table: Dict[str, np.ndarray] = {}
    for col in CSV_HEADER:
        vals = [float(r[col]) for r in rows]
        table[col] = np.asarray(vals, dtype=float)
    return table


def table_to_rows(table: Mapping[str, Sequence[float]]) -> List[Dict[str, float]]:
    """Convert column-oriented PVT table to list of row dicts."""
    n = len(table["p_psia"])
    rows: List[Dict[str, float]] = []
    for i in range(n):
        rows.append({col: float(table[col][i]) for col in CSV_HEADER})
    return rows


def load_pvt_csv(path: str | Path) -> List[Dict[str, float]]:
    """Load PVT table from CSV file and validate required columns."""
    p = Path(path)
    with p.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None:
            raise ValueError(f"Empty PVT CSV file: {p}")
        missing = [c for c in CSV_HEADER if c not in reader.fieldnames]
        if missing:
            raise ValueError(f"Missing PVT columns in {p.name}: {', '.join(missing)}")
        rows: List[Dict[str, float]] = []
        for row in reader:
            if not row or not str(row.get("p_psia", "")).strip():
                continue
            rows.append({c: float(row[c]) for c in CSV_HEADER})
    if len(rows) < 2:
        raise ValueError("PVT CSV must have at least 2 pressure rows.")
    return rows


def save_pvt_csv(rows: Sequence[Mapping[str, float]], path: str | Path) -> None:
    """Save PVT table rows to CSV file."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(CSV_HEADER)
        for r in rows:
            writer.writerow([repr(float(r[c])) for c in CSV_HEADER])


def validate_pvt_rows(rows: Sequence[Mapping[str, float]]) -> List[str]:
    """Return list of validation errors for PVT rows (empty if valid)."""
    errors: List[str] = []
    if len(rows) < 2:
        return ["Tabel PVT harus memiliki minimal 2 baris tekanan."]
    p_vals = [float(r["p_psia"]) for r in rows]
    for i, p in enumerate(p_vals):
        if not math.isfinite(p) or p <= 0:
            errors.append(f"Baris PVT {i + 1}: tekanan harus positif dan hingga.")
        if i > 0 and p <= p_vals[i - 1]:
            errors.append(f"Baris PVT {i + 1}: tekanan harus naik monoton ({p} <= {p_vals[i - 1]}).")
    for i, r in enumerate(rows):
        for col in ("Bo_rb_STB", "Bw_rb_STB", "Bg_rb_scf", "muo_cp", "muw_cp", "mug_cp"):
            v = float(r[col])
            if not math.isfinite(v) or v <= 0:
                errors.append(f"Baris PVT {i + 1}: {col} harus > 0.")
        rso = float(r["Rso_scf_STB"])
        if not math.isfinite(rso) or rso < 0:
            errors.append(f"Baris PVT {i + 1}: Rso_scf_STB harus >= 0.")
    return errors


class PVT:
    """Tabulated 3-phase black-oil PVT with strict linear interpolation."""

    def __init__(self, table_or_rows: Mapping[str, Sequence[float]] | Sequence[Mapping[str, float]]):
        if isinstance(table_or_rows, Mapping):
            table = {col: np.asarray(table_or_rows[col], dtype=float) for col in CSV_HEADER}
        else:
            table = rows_to_table(table_or_rows)

        self.p = np.asarray(table["p_psia"], dtype=float)
        if len(self.p) < 2 or np.any(np.diff(self.p) <= 0):
            raise ValueError("PVT pressure array must have >= 2 strictly increasing points.")

        self.y: Dict[str, np.ndarray] = {
            name: np.asarray(table[PVT_COLUMNS[name]], dtype=float) for name in PVT_NAMES
        }
        self.p_min = float(self.p[0])
        self.p_maks = float(self.p[-1])
        # Precompute segment slopes for fast derivative lookup
        dp = np.diff(self.p)
        self.slopes: Dict[str, np.ndarray] = {
            name: np.diff(self.y[name]) / dp for name in PVT_NAMES
        }

    def _check_pressure(self, p: float | np.ndarray) -> np.ndarray:
        arr = np.asarray(p, dtype=float)
        if not np.all(np.isfinite(arr)):
            raise PvtRangeError("Tekanan tidak hingga (NaN atau Inf).")
        if np.any(arr < self.p_min) or np.any(arr > self.p_maks):
            mask = (arr < self.p_min) | (arr > self.p_maks)
            bad = float(arr[mask].flat[0]) if arr.ndim else float(arr)
            raise PvtRangeError(
                f"Tekanan {bad:.4g} psia di luar rentang tabel PVT [{self.p_min:.4g}, {self.p_maks:.4g}]"
            )
        return arr

    def nilai(self, nama: str, p: float | np.ndarray) -> np.ndarray | float:
        arr = self._check_pressure(p)
        res = np.interp(arr, self.p, self.y[nama])
        return float(res) if arr.ndim == 0 else res

    def turunan(self, nama: str, p: float | np.ndarray) -> np.ndarray | float:
        """dy/dp segment slope (right segment at interior nodes, left at top node)."""
        arr = self._check_pressure(p)
        idx = np.searchsorted(self.p, arr, side="right") - 1
        idx = np.clip(idx, 0, len(self.p) - 2)
        res = self.slopes[nama][idx]
        return float(res) if arr.ndim == 0 else res

    def semua(self, p: float | np.ndarray) -> Dict[str, np.ndarray | float]:
        arr = self._check_pressure(p)
        if arr.ndim == 0:
            return {n: float(np.interp(arr, self.p, self.y[n])) for n in PVT_NAMES}
        return {n: np.interp(arr, self.p, self.y[n]) for n in PVT_NAMES}

    def Bo(self, p): return self.nilai("Bo", p)
    def Bw(self, p): return self.nilai("Bw", p)
    def Bg(self, p): return self.nilai("Bg", p)
    def muo(self, p): return self.nilai("muo", p)
    def muw(self, p): return self.nilai("muw", p)
    def mug(self, p): return self.nilai("mug", p)
    def Rso(self, p): return self.nilai("Rso", p)

    def dBo(self, p): return self.turunan("Bo", p)
    def dBw(self, p): return self.turunan("Bw", p)
    def dBg(self, p): return self.turunan("Bg", p)
    def dmuo(self, p): return self.turunan("muo", p)
    def dmuw(self, p): return self.turunan("muw", p)
    def dmug(self, p): return self.turunan("mug", p)
    def dRso(self, p): return self.turunan("Rso", p)

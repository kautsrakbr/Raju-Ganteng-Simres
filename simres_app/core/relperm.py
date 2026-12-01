"""M7: 3-Phase Relative Permeability (Corey 2-Phase + Stone Model II).

Equations (PRD TM6110 & Petroleum Reservoir Simulation Ch. 11.2.2 Eq. 11.9):
    krw(Sw)  = krw_maks * clip((Sw - Swc) / (1 - Swc - Sorw), 0, 1)^n_w
    krow(Sw) = kro_maks * clip((1 - Sw - Sorw) / (1 - Swc - Sorw), 0, 1)^n_o
    krg(Sg)  = krg_maks * clip((Sg - Sgc) / (1 - Swc - Sorg - Sgc), 0, 1)^n_g
    krog(Sg) = kro_maks * clip((1 - Swc - Sg - Sorg) / (1 - Swc - Sorg), 0, 1)^n_o

    Stone Model II:
        kro = max(0, krocw * [(krow/krocw + krw) * (krog/krocw + krg) - (krw + krg)])
    with krocw = kro_maks and closure So = 1 - Sw - Sg.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Tuple

import numpy as np


def stone2(
    krow: np.ndarray | float,
    krog: np.ndarray | float,
    krw: np.ndarray | float,
    krg: np.ndarray | float,
    krocw: float,
) -> np.ndarray:
    """Stone Model II 3-phase oil relative permeability, clipped >= 0."""
    kro = krocw * ((krow / krocw + krw) * (krog / krocw + krg) - (krw + krg))
    return np.maximum(kro, 0.0)


def _norm(x: np.ndarray, denom: float) -> np.ndarray:
    return np.clip(x / denom, 0.0, 1.0)


@dataclass
class RelPermParams:
    swc: float = 0.20
    sorw: float = 0.15
    sorg: float = 0.15
    sgc: float = 0.02
    krw_maks: float = 1.0
    krg_maks: float = 1.0
    kro_maks: float = 1.0
    n_w: float = 2.0
    n_g: float = 2.0
    n_o: float = 2.0
    # Optional capillary pressure parameters (0.0 by default per PRD)
    pcow_max_psi: float = 0.0
    pcog_max_psi: float = 0.0

    def validate(self) -> list[str]:
        errs: list[str] = []
        for name in ("swc", "sorw", "sorg", "sgc"):
            val = getattr(self, name)
            if not (0.0 <= val < 1.0):
                errs.append(f"{name} harus di dalam [0, 1).")
        if self.swc + self.sorw >= 1.0:
            errs.append("Swc + Sorw harus < 1.0.")
        if self.swc + self.sorg + self.sgc >= 1.0:
            errs.append("Swc + Sorg + Sgc harus < 1.0.")
        for name in ("krw_maks", "krg_maks", "kro_maks"):
            val = getattr(self, name)
            if not (0.0 < val <= 1.0):
                errs.append(f"{name} harus di dalam (0, 1].")
        for name in ("n_w", "n_g", "n_o"):
            if getattr(self, name) <= 0.0:
                errs.append(f"{name} harus > 0.")
        return errs


class RelPerm:
    """Vectorized 3-phase Corey + Stone II relative permeability model."""

    def __init__(self, params: RelPermParams | dict):
        if isinstance(params, dict):
            k = params["kr"] if "kr" in params else params
            self.params = RelPermParams(
                swc=float(k["swc"]),
                sorw=float(k["sorw"]),
                sorg=float(k["sorg"]),
                sgc=float(k["sgc"]),
                krw_maks=float(k["krw_maks"]),
                krg_maks=float(k["krg_maks"]),
                kro_maks=float(k["kro_maks"]),
                n_w=float(k["n_w"]),
                n_g=float(k["n_g"]),
                n_o=float(k["n_o"]),
                pcow_max_psi=float(k.get("pcow_max_psi", 0.0)),
                pcog_max_psi=float(k.get("pcog_max_psi", 0.0)),
            )
        else:
            self.params = params

        p = self.params
        self.swc, self.sorw = p.swc, p.sorw
        self.sorg, self.sgc = p.sorg, p.sgc
        self.krw_maks, self.krg_maks, self.kro_maks = p.krw_maks, p.krg_maks, p.kro_maks
        self.n_w, self.n_g, self.n_o = p.n_w, p.n_g, p.n_o
        self.krocw = p.kro_maks
        self._den_ow = 1.0 - self.swc - self.sorw
        self._den_g = 1.0 - self.swc - self.sorg - self.sgc
        self._den_og = 1.0 - self.swc - self.sorg

    def krw(self, sw: np.ndarray | float) -> np.ndarray:
        sw_a = np.asarray(sw, dtype=float)
        return self.krw_maks * _norm(sw_a - self.swc, self._den_ow) ** self.n_w

    def krow(self, sw: np.ndarray | float) -> np.ndarray:
        sw_a = np.asarray(sw, dtype=float)
        return self.kro_maks * _norm(1.0 - sw_a - self.sorw, self._den_ow) ** self.n_o

    def krg(self, sg: np.ndarray | float) -> np.ndarray:
        sg_a = np.asarray(sg, dtype=float)
        return self.krg_maks * _norm(sg_a - self.sgc, self._den_g) ** self.n_g

    def krog(self, sg: np.ndarray | float) -> np.ndarray:
        sg_a = np.asarray(sg, dtype=float)
        return self.kro_maks * _norm(1.0 - self.swc - sg_a - self.sorg, self._den_og) ** self.n_o

    def kro(self, sw: np.ndarray | float, sg: np.ndarray | float) -> np.ndarray:
        return stone2(self.krow(sw), self.krog(sg), self.krw(sw), self.krg(sg), self.krocw)

    def pcow(self, sw: np.ndarray | float) -> np.ndarray:
        sw_a = np.asarray(sw, dtype=float)
        if self.params.pcow_max_psi <= 0.0:
            return np.zeros_like(sw_a, dtype=float)
        s_eff = _norm(1.0 - sw_a - self.sorw, self._den_ow)
        return self.params.pcow_max_psi * (s_eff ** 2)

    def pcog(self, sg: np.ndarray | float) -> np.ndarray:
        sg_a = np.asarray(sg, dtype=float)
        if self.params.pcog_max_psi <= 0.0:
            return np.zeros_like(sg_a, dtype=float)
        s_eff = _norm(sg_a - self.sgc, self._den_g)
        return self.params.pcog_max_psi * (s_eff ** 2)

    def hitung(
        self, sw: np.ndarray | float, sg: np.ndarray | float
    ) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Return (krw, kro, krg) at (Sw, Sg)."""
        krw_v = self.krw(sw)
        krg_v = self.krg(sg)
        kro_v = stone2(self.krow(sw), self.krog(sg), krw_v, krg_v, self.krocw)
        return krw_v, kro_v, krg_v

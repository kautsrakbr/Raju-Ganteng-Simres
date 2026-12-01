"""Verification test suite for SIMRES backend (PRD 5x5, 25x25, 50x50, Quasi-Newton, B1/B2/IMPES)."""
from __future__ import annotations

import unittest

import numpy as np

from simres_app.core.benchmarks import run_impes_crosscheck, run_theis_thiem_benchmark
from simres_app.core.models import (
    ProjectConfig,
    WellSpec,
    make_preset_5x5,
    make_preset_25x25,
    make_preset_50x50,
    validate_project_config,
)
from simres_app.core.solver import VectorizedJacobian, run_simulation


class TestSimresEngine(unittest.TestCase):
    def test_prd_5x5_exact_match(self):
        cfg = make_preset_5x5()
        self.assertEqual([e for e in validate_project_config(cfg) if e["level"] == "error"], [])
        res = run_simulation(cfg)
        self.assertEqual(res.status, "selesai")
        self.assertEqual(len(res.diterima), 14)
        self.assertEqual(len(res.ditolak), 0)
        self.assertEqual(res.total_newton_iters, 48)
        self.assertAlmostEqual(float(res.diterima[-1]["p_sumur"]), 1458.00, places=2)
        self.assertLess(res.neraca_kumulatif["o"]["galat_relatif"], 1e-12)
        self.assertIsNotNone(res.jacobian_diag)
        self.assertEqual(res.jacobian_diag["pola_blok_tidak_simetris"], 0)

    def test_prd_25x25_exact_match(self):
        cfg = make_preset_25x25()
        res = run_simulation(cfg, compute_jacobian_diag=False)
        self.assertEqual(res.status, "selesai")
        self.assertEqual(len(res.diterima), 14)
        self.assertEqual(len(res.ditolak), 0)
        self.assertEqual(res.total_newton_iters, 42)
        self.assertAlmostEqual(float(res.diterima[-1]["p_sumur"]), 2742.35, places=2)

    def test_50x50_newton_and_quasi_newton(self):
        cfg = make_preset_50x50()
        res_nr = run_simulation(cfg, method_override="newton_raphson", compute_jacobian_diag=False)
        res_qn = run_simulation(cfg, method_override="quasi_newton", compute_jacobian_diag=False)
        self.assertEqual(res_nr.status, "selesai")
        self.assertEqual(res_qn.status, "selesai")
        p_nr = float(res_nr.diterima[-1]["p_sumur"])
        p_qn = float(res_qn.diterima[-1]["p_sumur"])
        self.assertAlmostEqual(p_nr, p_qn, places=3)
        self.assertLess(res_qn.total_jacobian_evals, res_nr.total_jacobian_evals)

    def test_vectorized_jacobian_matches_full(self):
        cfg = make_preset_5x5()
        res = run_simulation(cfg, compute_jacobian_diag=False)
        jac = VectorizedJacobian(res.residual_obj, cfg.numerics.eps_p_psi, cfg.numerics.eps_s)
        x0 = res.states[0][1]
        x1 = res.states[1][1]
        J_color = jac.hitung(x1, x0, 0.1, metode="warna").toarray()
        J_full = jac.hitung(x1, x0, 0.1, metode="penuh").toarray()
        np.testing.assert_allclose(J_color, J_full, rtol=1e-12, atol=1e-12)

    def test_bhp_peaceman_well(self):
        cfg = make_preset_5x5()
        cfg.wells = [
            WellSpec(name="PROD-BHP", i=3, j=3, well_type="producer", control_mode="bhp", bhp_psia=2000.0)
        ]
        res = run_simulation(cfg, compute_jacobian_diag=False)
        self.assertEqual(res.status, "selesai")
        self.assertLess(float(res.diterima[-1]["p_sumur"]), 3000.0)
        self.assertGreater(float(res.diterima[-1]["p_sumur"]), 2000.0)

    def test_benchmarks_theis_thiem_impes(self):
        b1 = run_theis_thiem_benchmark()
        self.assertLess(b1["theis"]["max_err_pct"], 1.5)
        self.assertLess(b1["thiem"]["max_err_pct"], 1e-6)
        imp = run_impes_crosscheck(make_preset_5x5(), dt=0.005)
        self.assertLess(imp["max_dp_diff_psi"], 0.1)
        self.assertLess(imp["impes_closure_err"], 1e-5)


if __name__ == "__main__":
    unittest.main()

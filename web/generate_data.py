"""Export real SIMRES solver results for the browser demo."""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from simres_app.core.models import (  # noqa: E402
    make_preset_5x5,
    make_preset_25x25,
    make_preset_50x50,
)
from simres_app.core.solver import run_simulation  # noqa: E402


def export_case(make_config) -> dict:
    cfg = make_config()
    result = run_simulation(cfg, compute_jacobian_diag=False)
    if result.status != "selesai":
        raise RuntimeError(f"{cfg.name}: {result.pesan}")

    states = []
    for day, state in result.states:
        states.append(
            {
                "day": round(float(day), 6),
                "pressure": np.round(state[0::3], 3).tolist(),
                "sw": np.round(state[1::3], 6).tolist(),
                "sg": np.round(state[2::3], 6).tolist(),
            }
        )

    steps = [
        {
            "day": round(float(row["t_akhir_step"]), 6),
            "well_pressure": round(float(row["p_sumur"]), 3),
            "cum_oil": round(float(row["prod_kum_o"]), 3),
            "iterations": int(row["iterasi"]),
        }
        for row in result.diterima
    ]
    return {
        "name": cfg.name,
        "description": cfg.description,
        "nx": cfg.grid.nx,
        "ny": cfg.grid.ny,
        "blocks": cfg.grid.n_blocks,
        "unknowns": cfg.grid.n_blocks * 3,
        "method": result.method_name,
        "status": result.status,
        "wells": [
            {"name": well.name, "i": well.i, "j": well.j, "type": well.well_type}
            for well in cfg.wells
        ],
        "states": states,
        "steps": steps,
        "mass_balance_oil": result.neraca_kumulatif["o"]["galat_relatif"],
    }


def main() -> None:
    presets = {}
    for key, maker in (("5x5", make_preset_5x5), ("25x25", make_preset_25x25), ("50x50", make_preset_50x50)):
        print(f"Computing {key}...", flush=True)
        presets[key] = export_case(maker)
        print(f"  {len(presets[key]['states'])} states, {presets[key]['blocks']} blocks", flush=True)
    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source": "SIMRES Python fully implicit black-oil solver",
        "presets": presets,
    }
    target = ROOT / "web" / "dist" / "simdata.json"
    target.write_text(json.dumps(payload, separators=(",", ":"), allow_nan=False), encoding="utf-8")
    print(f"Wrote {target} ({target.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()

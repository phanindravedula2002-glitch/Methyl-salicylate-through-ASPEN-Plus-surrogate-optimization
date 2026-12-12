"""Replay selected Pareto points in the rigorous simulator and report the error.

This is the step that makes the project an engineering result rather than a
regression exercise. A surrogate optimum that nobody re-simulated is a guess.
"""

import argparse
from pathlib import Path

import pandas as pd

import _bootstrap  # noqa: F401

from mesa_ml.economics import Economics, sa_conversion
from mesa_ml.mock_backend import MockBackend
from mesa_ml.optimize import select_representatives


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--pareto", default="results/pareto.csv")
    ap.add_argument("--backend", choices=["mock", "aspen"], default="mock")
    ap.add_argument("--flowsheet", default="config/flowsheet_closed.yaml")
    ap.add_argument("--economics", default="config/economics.yaml")
    ap.add_argument("--n", type=int, default=10)
    ap.add_argument("--out", default="results/validation.csv")
    args = ap.parse_args()

    front = pd.read_csv(args.pareto)
    picks = select_representatives(front, args.n)

    if args.backend == "mock":
        backend = MockBackend(seed=99)
        print("MOCK BACKEND: validation is only meaningful against real Aspen.")
    else:
        from mesa_ml.aspen import AspenBackend

        backend = AspenBackend(args.flowsheet)

    econ = Economics(args.economics)
    rows = []
    with backend:
        for _, point in picks.iterrows():
            case = point.to_dict()
            case.setdefault("case_id", int(point.get("pareto_id", 0)))
            result = backend.run_case(case)
            rows.append({**case, **{f"sim_{k}": v for k, v in result.items()}})

    val = pd.DataFrame(rows)
    solved = val[val["sim_converged"].astype(bool)].copy()

    if len(solved):
        # Build the economics frame from the SIMULATED responses only. Renaming
        # sim_* back onto the bare names while the surrogate predictions are still
        # present would produce duplicate columns, and every lookup would then
        # return a Series instead of a scalar.
        design_cols = ["n_stages", "sa_flow", "meoh_flow"]
        sim_cols = {c: c[4:] for c in solved.columns if c.startswith("sim_")}
        econ_frame = pd.concat(
            [
                solved[[c for c in design_cols if c in solved]].reset_index(drop=True),
                solved[list(sim_cols)].rename(columns=sim_cols).reset_index(drop=True),
            ],
            axis=1,
        )
        econ_frame = econ_frame.loc[:, ~econ_frame.columns.duplicated()]

        solved["sim_conversion"] = sa_conversion(econ_frame).values
        econ_frame["conversion"] = solved["sim_conversion"].values
        solved["sim_tac"] = econ.evaluate_frame(econ_frame)["tac"].values

        print(f"\n{len(solved)}/{len(val)} Pareto points re-converged rigorously.\n")
        print(f"{'target':<14}{'surrogate':>12}{'rigorous':>12}{'abs err':>12}{'rel %':>10}")
        print("-" * 60)
        for target in ("ms_mass_purity", "rd_reb_duty", "ms_purity",
                       "conversion", "tac"):
            if target in solved and f"sim_{target}" in solved:
                pred, true = solved[target], solved[f"sim_{target}"]
                err = (pred - true).abs()
                rel = 100 * (err / true.abs().replace(0, float("nan"))).mean()
                print(f"{target:<14}{pred.mean():>12.4g}{true.mean():>12.4g}"
                      f"{err.mean():>12.4g}{rel:>10.2f}")
    else:
        print("No Pareto point converged rigorously. The surrogate is extrapolating "
              "outside the region the DOE actually covered. Widen the DOE and retrain.")

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    val.to_csv(out, index=False)
    print(f"\nfull table -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

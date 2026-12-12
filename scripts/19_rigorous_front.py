"""Pareto front computed from rigorous Aspen results only, with no surrogate
involved.

Two rounds of surrogate optimisation and validation established that the surrogate
is a good screening tool and a bad oracle. Round 1 was 22% off on purity and 33%
off on duty at its own optimum. Round 2 improved the purity error to 8% but got
worse on duty, 53%, because the duty prediction had pinned itself to the clipping
floor.

The reason is dimensional and tuning will not fix it. With 2,300 points in a
10-dimensional box, the median distance to a point's five nearest neighbours is
1.5 standard deviations. There is no dense neighbourhood anywhere, so a
density-based trust region cannot separate interpolating from guessing.

What is trustworthy is the simulator. Every case in `data/raw/*.csv` is a
converged Aspen solution with a verified mass balance, so the non-dominated set
among them is a Pareto front with zero model error by construction. It is coarser
than the surrogate's, since it can only contain designs that were actually run,
but every point on it is real.

That leaves the surrogate doing the job it is suited to, which is proposing
candidates worth simulating. That is what produced the best point on this
front.
"""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

import _bootstrap  # noqa: F401

from mesa_ml.economics import Economics, sa_conversion
from mesa_ml.models import FEATURES


def non_dominated(values: np.ndarray) -> np.ndarray:
    """Boolean mask of the non-dominated rows. Every column is minimised."""
    keep = np.ones(len(values), dtype=bool)
    for i in range(len(values)):
        if not keep[i]:
            continue
        # j dominates i if it is no worse everywhere and better somewhere
        dominates = np.all(values <= values[i], axis=1) & np.any(values < values[i], axis=1)
        if dominates.any():
            keep[i] = False
    return keep


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--runs", nargs="+",
                    default=["data/raw/runs_aspen.csv", "data/raw/runs_infill.csv",
                             "results/validation.csv", "results/validation_round2.csv"])
    ap.add_argument("--economics", default="config/economics.yaml")
    ap.add_argument("--min-purity", type=float, default=0.80,
                    help="ignore designs that do not make sellable product")
    ap.add_argument("--out", default="results/pareto_rigorous.csv")
    args = ap.parse_args()

    frames = []
    for path in args.runs:
        p = Path(path)
        if not p.exists():
            print(f"  (skipping {path}, not present)")
            continue
        part = pd.read_csv(p)
        # validation files carry their rigorous responses under a sim_ prefix
        if "sim_converged" in part.columns:
            sim = {c: c[4:] for c in part.columns if c.startswith("sim_")}
            keep = [c for c in FEATURES if c in part.columns]
            part = pd.concat(
                [part[keep].reset_index(drop=True),
                 part[list(sim)].rename(columns=sim).reset_index(drop=True)],
                axis=1,
            )
            part = part.loc[:, ~part.columns.duplicated()]
        part["source"] = p.stem
        frames.append(part)
        print(f"{len(part):5d} rigorous cases from {path}")

    df = pd.concat(frames, ignore_index=True)
    df = df[df["converged"].astype(bool)]
    needed = ["ms_mass_purity", "rd_reb_duty"]
    df = df.dropna(subset=needed)
    df = df[df["ms_mass_purity"] >= args.min_purity].reset_index(drop=True)
    print(f"\n{len(df)} converged cases at or above {args.min_purity} purity")

    # minimise: negative purity, and duty
    values = np.column_stack([-df["ms_mass_purity"].to_numpy(float),
                              df["rd_reb_duty"].to_numpy(float)])
    front = df[non_dominated(values)].copy()
    front = front.sort_values("rd_reb_duty").reset_index(drop=True)

    econ = Economics(args.economics)
    if "sa_flow" in front.columns:
        front["conversion"] = sa_conversion(front)
        front = econ.evaluate_frame(front)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    front.to_csv(out, index=False)

    cols = [c for c in ("ms_mass_purity", "rd_reb_duty", "conversion", "tac",
                        "n_stages", "reac_start", "reac_end", "feed_sa_stage",
                        "reflux_ratio", "distillate_rate", "meoh_sa_ratio",
                        "pressure", "holdup", "source") if c in front.columns]
    print(f"\n{len(front)} rigorously-simulated Pareto points -> {out}\n")
    print(front[cols].round(3).to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

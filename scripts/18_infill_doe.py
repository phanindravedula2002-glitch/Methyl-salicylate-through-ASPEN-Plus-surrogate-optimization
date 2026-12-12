"""Generate an infill design concentrated around the Pareto region.

Round 1 produced a front that NSGA-II believed and Aspen did not. Rigorous purity
was 22% off and reboiler duty 34% off at the ten validated points, even though the
surrogate scored 0.85 and 0.98 hold-out R^2 over the DOE as a whole. My reading is
that the gap is sparsity rather than model capacity. A space-filling LHS spends
its budget evenly over a ten-dimensional box, so the thin slice the optimiser
actually cares about (low reflux, low distillate, 38-39 stages, reactive zone
ending around stage 29-31) holds very few of the 2,000 cases.

So resample locally. Pick a Pareto design at random, jitter it with a Gaussian in
unit-cube space, clip back into the box, then decode through the same derive and
constraint machinery the global DOE uses. That densifies the corner the optimiser
chose without throwing away the global data, which stays in the training set.
"""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

import _bootstrap  # noqa: F401

from mesa_ml.doe import DesignSpace


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--space", default="config/design_space.yaml")
    ap.add_argument("--pareto", default="results/pareto.csv")
    ap.add_argument("--n", type=int, default=300)
    ap.add_argument("--sigma", type=float, default=0.06,
                    help="jitter as a fraction of each variable's full range")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--id-offset", type=int, default=100000,
                    help="keeps infill case_ids from colliding with the sweep")
    ap.add_argument("--out", default="data/doe/infill.csv")
    args = ap.parse_args()

    space = DesignSpace.from_yaml(args.space)
    front = pd.read_csv(args.pareto)

    missing = [n for n in space.names if n not in front.columns]
    if missing:
        raise SystemExit(f"Pareto file is missing design variables: {missing}")

    low, high = space.bounds
    span = np.where(high - low == 0, 1.0, high - low)
    centres = (front[space.names].to_numpy(dtype=float) - low) / span

    rng = np.random.default_rng(args.seed)
    frames: list[pd.DataFrame] = []
    collected = 0
    for _ in range(40):
        if collected >= args.n:
            break
        draw = int((args.n - collected) * 1.4) + 16
        pick = centres[rng.integers(0, len(centres), size=draw)]
        u = np.clip(pick + rng.normal(0.0, args.sigma, size=pick.shape), 0.0, 1.0)
        df = space.apply_constraints(space.derive(space.unit_to_raw(u)))
        frames.append(df)
        collected += len(df)

    out_df = pd.concat(frames, ignore_index=True).head(args.n)
    out_df.insert(0, "case_id", np.arange(len(out_df)) + args.id_offset)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out_df.to_csv(out, index=False)

    print(f"{len(out_df)} infill samples around {len(front)} Pareto points -> {out}")
    print(f"jitter sigma {args.sigma} of range, seed {args.seed}\n")
    cols = [c for c in space.names if c in out_df]
    print(out_df[cols].describe().T[["min", "mean", "max"]].round(3).to_string())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

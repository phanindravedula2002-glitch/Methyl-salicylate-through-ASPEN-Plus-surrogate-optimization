"""Generate the Latin Hypercube design of experiments."""

import argparse
from pathlib import Path

import _bootstrap  # noqa: F401

from mesa_ml.doe import DesignSpace, sample


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--space", default="config/design_space.yaml")
    ap.add_argument("--n", type=int, default=600)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", default="data/doe/samples.csv")
    args = ap.parse_args()

    space = DesignSpace.from_yaml(args.space)
    df = sample(space, args.n, seed=args.seed)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out, index=False)

    print(f"{len(df)} samples over {len(space.names)} variables -> {out}")
    print(df.describe().T[["min", "mean", "max"]].round(3))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

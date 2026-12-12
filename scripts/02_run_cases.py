"""Run the DOE through Aspen Plus, or through the mock backend for a dry run."""

import argparse
import logging

import pandas as pd

import _bootstrap  # noqa: F401

from mesa_ml.mock_backend import MockBackend
from mesa_ml.runner import run_sweep


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--backend", choices=["mock", "aspen"], default="mock")
    ap.add_argument("--flowsheet", default="config/flowsheet_closed.yaml")
    ap.add_argument("--samples", default="data/doe/samples.csv")
    ap.add_argument("--out", default="data/raw/runs.csv")
    ap.add_argument("--checkpoint-every", type=int, default=10)
    ap.add_argument("--limit", type=int, default=None, help="run only the first N cases")
    ap.add_argument("--no-resume", action="store_true")
    args = ap.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    samples = pd.read_csv(args.samples)
    if args.limit:
        samples = samples.head(args.limit)

    if args.backend == "mock":
        backend = MockBackend()
        print("MOCK BACKEND -- results are for pipeline development only.")
    else:
        from mesa_ml.aspen import AspenBackend

        backend = AspenBackend(args.flowsheet)

    with backend:
        df = run_sweep(
            backend, samples, args.out,
            checkpoint_every=args.checkpoint_every,
            resume=not args.no_resume,
        )

    ok = df["converged"].astype(bool)
    print(f"\n{len(df)} cases, {ok.sum()} converged ({100 * ok.mean():.1f}%) -> {args.out}")
    if (~ok).any():
        print("\nmost common failure modes:")
        print(df.loc[~ok, "error"].str.slice(0, 70).value_counts().head(6).to_string())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

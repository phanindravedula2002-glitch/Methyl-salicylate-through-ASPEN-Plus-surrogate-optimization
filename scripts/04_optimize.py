"""Run NSGA-II on the surrogate and write the Pareto front."""

import argparse
from pathlib import Path

import _bootstrap  # noqa: F401

from mesa_ml import plots
from mesa_ml.doe import DesignSpace
from mesa_ml.models import SurrogateBundle
from mesa_ml.optimize import DEFAULT_OBJECTIVES, run_nsga2, select_representatives


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--space", default="config/design_space.yaml")
    ap.add_argument("--models", default="models/")
    ap.add_argument("--out", default="results/pareto.csv")
    ap.add_argument("--pop", type=int, default=120)
    ap.add_argument("--gen", type=int, default=200)
    ap.add_argument("--validate-n", type=int, default=10)
    ap.add_argument("--threshold", type=float, default=0.5,
                    help="minimum predicted probability of feasibility")
    ap.add_argument("--max-novelty", type=float, default=3.0,
                    help="trust region: max distance from training data, in "
                         "multiples of the median nearest-neighbour distance")
    ap.add_argument("--objectives", nargs="+", default=list(DEFAULT_OBJECTIVES),
                    help="targets to optimise; default purity and reboiler duty")
    args = ap.parse_args()

    space = DesignSpace.from_yaml(args.space)
    bundle = SurrogateBundle.load(args.models)

    front = run_nsga2(space, bundle, pop_size=args.pop, n_gen=args.gen,
                      feasibility_threshold=args.threshold,
                      objectives=args.objectives,
                      max_novelty=args.max_novelty)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    front.to_csv(out, index=False)

    picks = select_representatives(front, args.validate_n, args.objectives)
    picks.to_csv(out.with_name("pareto_validation_set.csv"), index=False)

    plots.pareto(front, Path("results/figures") / "pareto.png")

    print(f"{len(front)} Pareto points -> {out}")
    print(f"{len(picks)} selected for Aspen validation -> {out.with_name('pareto_validation_set.csv')}")
    reported = ("ms_mass_purity", "rd_reb_duty", "conversion", "ms_purity",
                "tac", "p_feasible", "novelty")
    cols = list(dict.fromkeys([*args.objectives, *reported]))
    cols = [c for c in cols if c in front]
    print("\nfront extremes:")
    print(front[cols].describe().T[["min", "mean", "max"]].round(4).to_string())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

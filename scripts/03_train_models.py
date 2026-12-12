"""Attach economics, train the surrogates, and write the diagnostic figures."""

import argparse
import json
from pathlib import Path

import pandas as pd

import _bootstrap  # noqa: F401

from mesa_ml import plots
from mesa_ml.economics import Economics, sa_conversion
from mesa_ml.models import FEATURES, shap_importance, train


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--runs", nargs="+", default=["data/raw/runs.csv"],
                    help="one or more case files; later files are appended, so "
                         "an infill batch trains alongside the global sweep "
                         "rather than replacing it")
    ap.add_argument("--economics", default="config/economics.yaml")
    ap.add_argument("--out", default="models/")
    ap.add_argument("--figures", default="results/figures")
    args = ap.parse_args()

    frames = []
    for path in args.runs:
        part = pd.read_csv(path)
        part["source"] = Path(path).stem
        frames.append(part)
        print(f"{len(part):5d} cases from {path}")
    df = pd.concat(frames, ignore_index=True)
    # case_id is only unique within a file; the infill generator offsets its
    # ids, but drop any genuine duplicate design that slipped through.
    df = df.drop_duplicates(subset=["case_id"], keep="last").reset_index(drop=True)
    df["converged"] = df["converged"].astype(bool)
    print(f"{len(df):5d} cases total, {int(df['converged'].sum())} converged\n")

    # Economics only make sense for cases that actually solved.
    econ = Economics(args.economics)
    ok = df[df["converged"]].copy()
    ok["conversion"] = sa_conversion(ok)
    ok = econ.evaluate_frame(ok)

    derived = ["conversion", "tac", "capex", "utility_cost", "revenue", "gross_profit"]
    # Drop any same-named column the backend already returned, otherwise the merge
    # silently produces conversion_x / conversion_y and the target disappears.
    df = df.drop(columns=[c for c in derived if c in df.columns])
    df = df.merge(ok[["case_id", *derived]], on="case_id", how="left")

    bundle = train(df)
    bundle.save(args.out)

    print(json.dumps(bundle.metrics, indent=2))

    figdir = Path(args.figures)
    for target in bundle.regressors:
        subset = df.dropna(subset=[target])
        pred = bundle.regressors[target].predict(subset[bundle.features])
        plots.parity(subset[target], pred, target, figdir / f"parity_{target}.png")

        imp = shap_importance(bundle, subset, target)
        if imp is not None:
            plots.importance(imp, f"Drivers of {target}", figdir / f"shap_{target}.png")

    plots.feasibility_map(df, "reflux_ratio", "distillate_rate",
                          figdir / "feasibility_rr_d.png")

    (Path(args.out) / "metrics.json").write_text(
        json.dumps(bundle.metrics, indent=2), encoding="utf-8"
    )
    df.to_csv(Path(args.runs[0]).with_name("runs_enriched.csv"), index=False)

    print(f"\nmodels -> {args.out}\nfigures -> {figdir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

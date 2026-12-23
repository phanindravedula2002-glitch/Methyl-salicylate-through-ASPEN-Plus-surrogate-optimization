"""Cheapest rigorous design for a given product purity specification.

The Pareto front answers "what does purity cost in energy". A customer asks a
different question: "I need at least X% purity, what is the cheapest way to make
it". That is a constrained single-objective problem (the epsilon-constraint
method): minimise cost per kg of product subject to purity >= spec.

Cost per kg rather than TAC, because TAC is a yearly total and ignores how much
product each design makes. A design can have a low TAC and still be expensive
per kg if it converts less of the acid.

Only converged Aspen results are used, so every answer here carries zero model
error. The surrogate is not involved.

    python scripts/20_purity_spec.py
    python scripts/20_purity_spec.py --specs 0.95 0.98 --runs data/raw/runs_enriched.csv
"""

from __future__ import annotations

import argparse

import _bootstrap  # noqa: F401
import pandas as pd

MW_MS = 152.15          # kg/kmol
HOURS = 8766.0          # h/yr, matches config/economics.yaml


def load(path: str) -> pd.DataFrame:
    df = pd.read_csv(path)
    df = df[df["converged"].astype(bool)].copy()
    df["ms_kg_yr"] = df["ms_mole_flow"] * MW_MS * HOURS
    df["cost_per_kg"] = df["tac"] / df["ms_kg_yr"]
    return df


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--runs", default="data/raw/runs_enriched.csv")
    ap.add_argument("--specs", type=float, nargs="+", default=[0.95, 0.97, 0.99])
    ap.add_argument("--floor", type=float, default=0.80,
                    help="lower purity bound for the band table")
    args = ap.parse_args()

    df = load(args.runs)
    ok = df[df["ms_mass_purity"] >= args.floor]
    print(f"{len(df)} converged runs, {len(ok)} at purity >= {args.floor}\n")

    print("What drives cost per kg (correlation, purity >= floor):")
    for col in ("conversion", "ms_mass_purity", "rd_reb_duty"):
        print(f"  {col:16s} {ok[col].corr(ok['cost_per_kg']):+.3f}")
    print(f"  utility cost range  ${ok.utility_cost.min()/1e6:.1f}M - ${ok.utility_cost.max()/1e6:.1f}M /yr")
    print(f"  TAC range           ${ok.tac.min()/1e6:.1f}M - ${ok.tac.max()/1e6:.1f}M /yr\n")

    bands = pd.cut(ok["ms_mass_purity"], [args.floor, 0.85, 0.90, 0.92, 0.95, 0.97, 0.99, 1.0])
    table = ok.groupby(bands, observed=True).agg(
        n=("cost_per_kg", "size"),
        best_cost_per_kg=("cost_per_kg", "min"),
        median_cost_per_kg=("cost_per_kg", "median"),
        best_profit_musd=("gross_profit", lambda s: s.max() / 1e6),
        min_duty=("rd_reb_duty", "min"),
    )
    print("By purity band:")
    print(table.to_string(float_format=lambda x: f"{x:,.3f}"), "\n")

    cols = ["case_id", "ms_mass_purity", "conversion", "rd_reb_duty", "cost_per_kg",
            "gross_profit", "n_stages", "reflux_ratio", "distillate_rate",
            "meoh_sa_ratio", "pressure", "holdup"]
    for spec in args.specs:
        s = df[df["ms_mass_purity"] >= spec]
        print(f"--- spec >= {spec:.2f}: {len(s)} qualifying designs")
        if s.empty:
            continue
        picks = {
            "min cost/kg": s.loc[s["cost_per_kg"].idxmin()],
            "min duty": s.loc[s["rd_reb_duty"].idxmin()],
            "min TAC": s.loc[s["tac"].idxmin()],
            "max profit": s.loc[s["gross_profit"].idxmax()],
        }
        print(pd.DataFrame(picks).T[[c for c in cols if c in df]]
              .to_string(float_format=lambda x: f"{x:,.4g}"), "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

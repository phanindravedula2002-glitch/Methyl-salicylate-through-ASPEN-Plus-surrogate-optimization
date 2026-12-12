"""Multi-objective optimisation on the surrogate.

NSGA-II over the design space, with the feasibility classifier entering as an
inequality constraint.

Objectives: maximise MS mass purity, minimise RD reboiler duty.

TAC was the original second objective and it turned out to be the wrong one.
Measured on the 2000-case Aspen sweep, TAC correlates 0.966 with the methanol/SA
feed ratio and only 0.05 with reboiler duty. Raw materials are an order of
magnitude larger than every other cost term, so TAC is mostly a restatement of
how much methanol was bought, and the column geometry has almost no say in that.
Pairing it with purity gives a front strung out along a single axis. Gross profit
correlates 0.9993 with conversion and 0.983 with purity, so the two objectives
were very nearly the same objective.

Reboiler duty is what the column actually controls. SHAP puts reflux ratio and
distillate rate at the top for duty and near the bottom for purity, while
reac_end and feed_sa_stage dominate purity and barely move duty. Those are two
genuinely different mechanisms, which is what makes the front worth drawing. TAC
and the rest are still predicted and carried on the front as reported columns, so
the economics stay visible without steering the search.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from pymoo.algorithms.moo.nsga2 import NSGA2
from pymoo.core.problem import Problem
from pymoo.operators.crossover.sbx import SBX
from pymoo.operators.mutation.pm import PM
from pymoo.operators.sampling.lhs import LHS
from pymoo.optimize import minimize

from .doe import DesignSpace
from .models import SurrogateBundle

DEFAULT_OBJECTIVES = ("ms_mass_purity", "rd_reb_duty")

# Everything else is minimised.
MAXIMISE = {"ms_mass_purity", "ms_purity", "conversion", "revenue", "gross_profit"}


class RDProblem(Problem):
    """Surrogate-evaluated RD design problem."""

    def __init__(
        self,
        space: DesignSpace,
        bundle: SurrogateBundle,
        feasibility_threshold: float = 0.5,
        objectives: "tuple[str, ...] | list[str] | None" = None,
        max_novelty: float = 3.0,
    ):
        self.space = space
        self.bundle = bundle
        self.threshold = feasibility_threshold
        self.max_novelty = max_novelty
        wanted = tuple(objectives or DEFAULT_OBJECTIVES)
        self.objectives = [t for t in wanted if t in bundle.regressors]
        missing = [t for t in wanted if t not in bundle.regressors]
        if missing:
            raise ValueError(
                f"no trained regressor for {missing}; trained targets are "
                f"{sorted(bundle.regressors)}"
            )
        if not self.objectives:
            raise ValueError("no trained regressors available to optimise")

        super().__init__(
            n_var=len(space.names),
            n_obj=len(self.objectives),
            n_ieq_constr=2,
            xl=np.zeros(len(space.names)),
            xu=np.ones(len(space.names)),
        )

    def _decode(self, x: np.ndarray) -> pd.DataFrame:
        raw = self.space.unit_to_raw(np.atleast_2d(x))
        return self.space.apply_constraints(self.space.derive(raw))

    def _evaluate(self, x, out, *args, **kwargs):
        df = self._decode(x)
        # apply_constraints can drop rows; realign so pymoo gets one row per individual
        df = df.reindex(range(len(x))).ffill().bfill()

        pred = self.bundle.predict(df)

        objectives = []
        for name in self.objectives:
            column = pred[name].to_numpy()
            # pymoo minimises; negate the ones we want large
            objectives.append(-column if name in MAXIMISE else column)

        out["F"] = np.column_stack(objectives)
        # g(x) <= 0 is feasible
        g_feasible = self.threshold - pred["p_feasible"].to_numpy()
        # Trust region. Without it NSGA-II is free to wander into corners the
        # sweep never visited, where an additive tree ensemble will happily
        # report a reboiler duty below anything physically possible, and the
        # whole front collapses onto that artefact. Keeping candidates near
        # observed data is what makes the front mean something.
        g_novel = self.bundle.novelty(df) - self.max_novelty
        out["G"] = np.column_stack([g_feasible, g_novel])


def run_nsga2(
    space: DesignSpace,
    bundle: SurrogateBundle,
    pop_size: int = 120,
    n_gen: int = 200,
    seed: int = 0,
    feasibility_threshold: float = 0.5,
    objectives: "tuple[str, ...] | list[str] | None" = None,
    max_novelty: float = 3.0,
) -> pd.DataFrame:
    problem = RDProblem(space, bundle, feasibility_threshold, objectives, max_novelty)

    algorithm = NSGA2(
        pop_size=pop_size,
        sampling=LHS(),
        crossover=SBX(prob=0.9, eta=15),
        mutation=PM(eta=20),
        eliminate_duplicates=True,
    )

    res = minimize(problem, algorithm, ("n_gen", n_gen), seed=seed, verbose=True)
    if res.X is None:
        raise RuntimeError(
            "NSGA-II found no feasible solution. Lower feasibility_threshold, "
            "or widen the design space. The classifier may be rejecting everything."
        )

    designs = problem._decode(np.atleast_2d(res.X))
    designs = designs.reindex(range(len(np.atleast_2d(res.X)))).ffill().bfill()

    predictions = bundle.predict(designs)
    predictions["novelty"] = bundle.novelty(designs)
    front = pd.concat([designs.reset_index(drop=True),
                       predictions.reset_index(drop=True)], axis=1)
    front.insert(0, "pareto_id", np.arange(len(front)))
    front.attrs["objectives"] = list(problem.objectives)
    return front


def select_representatives(
    front: pd.DataFrame,
    n: int = 10,
    objectives: "tuple[str, ...] | list[str] | None" = None,
) -> pd.DataFrame:
    """Pick n spread-out points off the front for rigorous Aspen validation.

    Always keeps the extremes of each objective, then fills the interior by
    maximin distance in normalised objective space.
    """
    wanted = objectives or front.attrs.get("objectives") or DEFAULT_OBJECTIVES
    cols = [c for c in wanted if c in front.columns]
    if not cols or len(front) <= n:
        return front.copy()

    values = front[cols].to_numpy(dtype=float)
    span = values.max(axis=0) - values.min(axis=0)
    norm = (values - values.min(axis=0)) / np.where(span == 0, 1.0, span)

    chosen: list[int] = []
    for j in range(norm.shape[1]):
        chosen += [int(norm[:, j].argmin()), int(norm[:, j].argmax())]
    chosen = list(dict.fromkeys(chosen))[:n]

    while len(chosen) < n:
        distances = np.min(
            np.linalg.norm(norm[:, None, :] - norm[None, chosen, :], axis=2), axis=1
        )
        distances[chosen] = -1
        chosen.append(int(distances.argmax()))

    return front.iloc[sorted(chosen)].reset_index(drop=True)

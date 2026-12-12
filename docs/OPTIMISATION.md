# Optimisation round 1: surrogate, NSGA-II, rigorous validation

Dataset: 2,000 Aspen cases, of which 1,965 converged (98.2%).

## Feasibility label

"Did Aspen converge" turns out to be a useless label here. 1,965 of the 2,000 cases
converged, so a classifier gets 98% accuracy by always answering yes and learning
nothing at all. The label I use instead is converged AND ms_mass_purity >= 0.1, which
covers 84.7% of the DOE.

The 0.1 threshold is not a spec I picked out of the air. The purity histogram is bimodal
with an empty gap in it: 272 cases below 0.1, then 1, 1, 4 and 11 cases spread across
the whole 0.1 to 0.5 range, then the main body of the data from 0.5 upwards. Any cut
placed inside that gap gives the same partition. Either the column establishes a
reactive regime or it does not, and the classifier is learning where that cliff sits.

Classifier performance: ROC-AUC 0.970, accuracy 0.968.

## Regressors

One gradient-boosted tree ensemble per target, fitted on the converged subset only.
`_make_regressor()` prefers `xgboost.XGBRegressor` and falls back to scikit-learn's
`GradientBoostingRegressor(n_estimators=500, max_depth=4, learning_rate=0.05)` when
xgboost is not importable. xgboost is not installed in the environment that produced
these numbers, so every regressor below is the scikit-learn fallback. I confirmed that
by loading the saved models back out of `models/`.

| target | R² hold-out | R² 5-fold CV | MAE |
|---|---|---|---|
| ms_mass_purity | 0.851 | 0.848 ± 0.016 | 0.062 |
| ms_purity | 0.884 | 0.841 ± 0.027 | 0.055 |
| conversion | 0.862 | 0.871 ± 0.019 | 0.063 |
| rd_reb_duty | 0.984 | 0.979 ± 0.005 | 43,362 cal/s |
| tac | 0.991 | 0.988 ± 0.002 | $0.61 M |

## Why I changed the objectives

I started with purity and TAC, which is the obvious pair. On the real sweep data TAC
correlates 0.966 with the methanol/SA feed ratio and only 0.05 with reboiler duty. Raw
materials are an order of magnitude bigger than every other cost term, so TAC is mostly
a restatement of how much methanol was bought, and column geometry has almost no say in
that. Gross profit correlates 0.9993 with conversion and 0.983 with purity. The two
objectives I had chosen were very nearly the same objective.

SHAP pulls two genuinely separate mechanisms out of the data:

* purity and conversion are driven by `reac_end` and `feed_sa_stage`, i.e. where the
  reactive zone ends and where the acid enters;
* reboiler duty is driven by `reflux_ratio` and `distillate_rate`, which barely touch
  purity at all.

So the objectives are now maximise ms_mass_purity and minimise rd_reb_duty. TAC and the
rest are still predicted and carried on the front as reported columns.

## Two guards that had to go in before the front meant anything

Training-range clipping. Gradient-boosted trees are additive, so although no single tree
can leave the training range, a sum of 500 of them can. The duty model predicted
-2,386 cal/s at one corner of the space against a training minimum of 101,746, and
NSGA-II promptly parked its entire 120-point front on that one impossible design. A
physical bound of (0, inf) will not catch a negative-free artefact sitting inside the
feasible orthant. The observed data range does catch it.

Trust region. A second inequality constraint keeps candidates within 3x the median
nearest-neighbour distance of the training data, measured in standardised feature space.
Without it, the search is free to go and mine whichever corner the surrogate happens to
be most wrong about.

## The front

120 points, novelty 1.19 to 1.54 against a limit of 3.0:

| | min | mean | max |
|---|---|---|---|
| ms_mass_purity | 0.937 | 0.977 | 0.999 |
| rd_reb_duty (cal/s) | 101,746 | 121,745 | 137,490 |

A monotone trade-off: 6 percentage points of purity cost 35% more reboiler duty.

Four of the ten variables sit on their lower bounds here, with reflux ratio at 0.5,
distillate rate at about 60 kmol/h, pressure at 1.0 bar and holdup near 0.5 kmol. So the
minimum duty being reported is set by where I drew the box rather than by the process.
Widening those bounds needs a new sweep, because the trust region is correctly refusing
to extrapolate past them.

## Rigorous validation, which the surrogate does not survive

I took ten spread points off the front and re-ran them in Aspen. All ten converged with
mass closure better than 0.0001%, so the simulations themselves are sound.

| target | surrogate | rigorous | rel. error |
|---|---|---|---|
| ms_mass_purity | 0.973 | 0.799 | 21.8% |
| rd_reb_duty | 119,745 | 179,779 | 33.5% |
| conversion | 0.939 | 0.869 | 8.3% |
| tac | $519.2 M | $519.3 M | 0.03% |

This is the result that matters and it is a negative one. Rigorous purity for all ten
points lands between 0.755 and 0.829. The surrogate's claimed spread of 0.937 to 0.999
simply does not exist, and rigorous purity does not even increase along the predicted
front. Duty is underestimated by 50 to 70% throughout.

So a surrogate with 0.85 hold-out R² is accurate on average over the DOE and inaccurate
exactly where the optimiser decided to stand, which is a sparse corner of it. For this
purpose a random-split R² is measuring the wrong thing. The honest accuracy metric for
an optimisation surrogate is the rigorous error at the optimum, and that is 22% and 34%.

The front as drawn should not be presented as a set of recommended designs.

---

# Round 2: infill, and what it settled

## Infill design

I drew 300 new cases around the round-1 front. The recipe is to pick a Pareto design at
random, jitter it with a Gaussian of 6% of each variable's range in unit-cube space,
clip back into the box, then decode through the same `derive` and constraint machinery
the global DOE uses. The code is `scripts/18_infill_doe.py`. 294 of the 300 converged
(98.0%).

The real responses in that local region contradicted round 1 straight away:

| | purity min / med / max | duty min (cal/s) |
|---|---|---|
| global sweep | 0.000 / 0.825 / 0.999 | 101,746 |
| infill region | 0.696 / 0.889 / 0.956 | 165,021 |

Nothing in that corner reaches 0.99 purity and nothing there runs below 165,021 cal/s.
The round-1 front's claim of 0.999 purity at 101,746 cal/s was fiction.

## The trust region needed k neighbours, not one

Retrained on 2,300 cases, NSGA-II produced a front sitting 1.8 to 2.7 units away from
the nearest infill point while still scoring 0.83 to 1.36 on novelty overall. A handful
of isolated sweep cases were close enough to satisfy a nearest-neighbour constraint.
Novelty is now the mean distance to the five nearest training points, which asks for a
populated neighbourhood instead of a lucky one.

With k=5 and the limit tightened to 1.5, the front collapsed onto a single design
predicting purity 0.9986 and duty 101,746. Both of those are exactly the clipping
bounds. Clipping stops the model producing nonsense, but it also creates a plateau, and
an optimiser will find a plateau every time.

That design's eight nearest real neighbours have duties between 169,793 and 754,594. The
lowest of them is 1.7 times the claim.

## Round-2 validation

Six points, run in Aspen, all converged:

| target | surrogate | rigorous | rel. error | round 1 |
|---|---|---|---|---|
| ms_mass_purity | 0.9986 | 0.9235 | 8.1% | 21.8% |
| rd_reb_duty | 101,746 | 216,100 | 52.9% | 33.5% |
| conversion | 1.000 | 0.9296 | 7.6% | 8.3% |

Purity error more than halved, and the design really is better: 0.9235 rigorous against
0.799 in round 1. Duty error got worse, because the duty prediction had pinned itself to
the clipping floor.

## The conclusion, which is about dimensionality rather than tuning

With 2,300 points in a 10-dimensional box, the median distance to a point's five nearest
neighbours is 1.5 standard deviations. There is no dense neighbourhood anywhere in this
design space, which means no density-based trust region can separate interpolating from
guessing. Closing the gap by sampling alone would need orders of magnitude more cases
than 2,300.

So the surrogate is a screening tool and not an oracle. That is what it is in practice
anyway, and the round-2 result shows screening working properly: the design it proposed
is Pareto-optimal once you simulate it rigorously.

## The deliverable front

`scripts/19_rigorous_front.py` takes the non-dominated set over every converged Aspen
case (the sweep, the infill and both validation batches, 2,300 runs in total), filtered
to purity >= 0.80. That gives 31 points with zero model error by construction.

| | |
|---|---|
| purity range | 0.816 -> 0.999 |
| duty range | 165,021 -> 3,489,606 cal/s |
| from infill | 21 points |
| from the global sweep | 8 points |
| from surrogate-screened validation | 2 points |

The infill supplies two thirds of the front, and all of the part between 0.82 and 0.956
purity. The global LHS had never looked there. The trade-off is steep at the top: 0.956
purity costs 264,796 cal/s and 0.999 costs 3,489,606, which is a 13x energy penalty for
the last 4 percentage points.

A sensible operating choice is the knee near 0.92 purity at around 211,000 cal/s. Two of
the three designs sitting there came from surrogate screening.

This is the front to present. The surrogate fronts should be presented for what they
are: the search that turned up the candidates, and a worked example of why an
unvalidated surrogate optimum is not a result.

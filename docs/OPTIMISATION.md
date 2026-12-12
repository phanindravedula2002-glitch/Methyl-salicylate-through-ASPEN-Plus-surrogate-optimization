# Optimisation round 1 — surrogate, NSGA-II, rigorous validation

Dataset: 2,000 Aspen cases, 1,965 converged (98.2%).

## Feasibility label

"Did Aspen converge" is not a useful label here: 1,965 of 2,000 converged, so a
classifier scores 98% by always answering yes. The label is now **converged AND
ms_mass_purity >= 0.1**, which is 84.7% of the DOE.

The threshold is not a specification I chose. The purity histogram is bimodal
with an empty gap: 272 cases below 0.1, then 1, 1, 4 and 11 cases across the
whole 0.1–0.5 range, then the main mass from 0.5 up. Any cut inside that gap
gives the same partition. The column either establishes a reactive regime or it
does not, and the classifier learns where that cliff sits.

Classifier: ROC-AUC 0.970, accuracy 0.968.

## Regressors

| target | R² hold-out | R² 5-fold CV | MAE |
|---|---|---|---|
| ms_mass_purity | 0.851 | 0.848 ± 0.016 | 0.062 |
| ms_purity | 0.884 | 0.841 ± 0.027 | 0.055 |
| conversion | 0.862 | 0.871 ± 0.019 | 0.063 |
| rd_reb_duty | 0.984 | 0.979 ± 0.005 | 43,362 cal/s |
| tac | 0.991 | 0.988 ± 0.002 | $0.61 M |

## Why the objectives changed

The original pair was purity and TAC. On the real data TAC correlates **0.966
with the methanol/SA feed ratio** and only **0.05 with reboiler duty**: raw
materials are an order of magnitude larger than every other cost term, so TAC
mostly restates how much methanol was bought, which the column geometry cannot
influence. Gross profit correlates 0.9993 with conversion and 0.983 with
purity. The two objectives were very nearly one.

SHAP separates two real mechanisms:

* purity and conversion are driven by `reac_end` and `feed_sa_stage` — where
  the reactive zone ends and where the acid enters;
* reboiler duty is driven by `reflux_ratio` and `distillate_rate`, which barely
  touch purity.

So the objectives are now **maximise ms_mass_purity, minimise rd_reb_duty**.
TAC and the rest are still predicted and carried on the front as reported
columns.

## Two guards added before the front meant anything

**Training-range clipping.** Gradient-boosted trees are additive: no single
tree leaves the training range, but a sum of 600 can. The duty model predicted
**−2,386 cal/s** at one corner against a training minimum of 101,746, and
NSGA-II parked its entire 120-point front on that single impossible design. A
physical bound of (0, ∞) does not catch a negative-free artefact inside the
feasible orthant; the observed data range does.

**Trust region.** A second inequality constraint keeps candidates within 3×
the median nearest-neighbour distance of the training data, measured in
standardised feature space. Without it the search is free to mine whichever
corner the surrogate happens to be most wrong about.

## The front

120 points, novelty 1.19–1.54 (limit 3.0):

| | min | mean | max |
|---|---|---|---|
| ms_mass_purity | 0.937 | 0.977 | 0.999 |
| rd_reb_duty (cal/s) | 101,746 | 121,745 | 137,490 |

A monotone trade-off: +6 percentage points of purity costs +35% reboiler duty.

**Four of ten variables sit on their lower bounds** — reflux ratio at 0.5,
distillate rate at ~60 kmol/h, pressure at 1.0 bar, holdup near 0.5 kmol. The
reported minimum duty is therefore set by where the box was drawn, not by the
process. Widening those bounds requires a new sweep, since the trust region
correctly refuses to extrapolate past them.

## Rigorous validation — the surrogate does not survive it

Ten spread points off the front, re-run in Aspen. All ten converged with mass
closure better than 0.0001%, so the simulations are sound.

| target | surrogate | rigorous | rel. error |
|---|---|---|---|
| ms_mass_purity | 0.973 | 0.799 | 21.8% |
| rd_reb_duty | 119,745 | 179,779 | 33.5% |
| conversion | 0.939 | 0.869 | 8.3% |
| tac | $519.2 M | $519.3 M | 0.03% |

This is the result that matters, and it is negative. Rigorous purity for all
ten points lies between 0.755 and 0.829 — the surrogate's claimed 0.937–0.999
**spread does not exist**, and rigorous purity does not increase along the
predicted front. Duty is underestimated by 50–70% throughout.

A surrogate with 0.85 hold-out R² is accurate on average over the DOE and
inaccurate exactly where the optimiser chose to stand, which is a sparse corner
of it. Random-split R² measures the wrong thing for this purpose; the honest
accuracy metric for an optimisation surrogate is the rigorous error at the
optimum, and it is 22% and 34%.

The front as drawn should not be presented as a set of recommended designs.

---

# Round 2 — infill, and what it settled

## Infill design

300 cases drawn around the round-1 front: pick a Pareto design at random,
jitter it by a Gaussian of 6% of each variable's range in unit-cube space, clip
into the box, decode through the same `derive` and constraint machinery the
global DOE uses (`scripts/18_infill_doe.py`). 294 converged (98.0%).

The local region's real responses immediately contradicted round 1:

| | purity min / med / max | duty min (cal/s) |
|---|---|---|
| global sweep | 0.000 / 0.825 / 0.999 | 101,746 |
| infill region | 0.696 / 0.889 / 0.956 | 165,021 |

Nothing in that corner reaches 0.99 purity, and nothing there runs below
165,021 cal/s. The round-1 front's claim of 0.999 purity at 101,746 was
fiction.

## The trust region needed k, not 1

Retrained on 2,300 cases, NSGA-II produced a front sitting **1.8–2.7 units from
the nearest infill point** while scoring 0.83–1.36 novelty overall: a handful
of isolated sweep cases were close enough to satisfy a nearest-neighbour
constraint. Novelty is now the mean distance to the **five** nearest training
points, which asks for a populated neighbourhood rather than a lucky one.

With k=5 and the limit tightened to 1.5, the front collapsed onto a single
design predicting purity 0.9986 and duty 101,746 — both exactly the clipping
bounds. Clipping prevents nonsense but creates a plateau, and an optimiser will
find it.

That design's eight nearest real neighbours have duties of 169,793 to 754,594.
The lowest is 1.7× the claim.

## Round-2 validation

Six points, Aspen, all converged:

| target | surrogate | rigorous | rel. error | round 1 |
|---|---|---|---|---|
| ms_mass_purity | 0.9986 | 0.9235 | 8.1% | 21.8% |
| rd_reb_duty | 101,746 | 216,100 | 52.9% | 33.5% |
| conversion | 1.000 | 0.9296 | 7.6% | 8.3% |

Purity error more than halved and the design is genuinely better — 0.9235
rigorous against 0.799 in round 1. Duty error got worse, because the duty
prediction had pinned itself to the clipping floor.

## The conclusion, which is dimensional and not a tuning problem

With 2,300 points in a 10-dimensional box, the median distance to a point's
five nearest neighbours is **1.5 standard deviations**. There is no dense
neighbourhood anywhere in this design space, so no density-based trust region
can separate "interpolating" from "guessing". Closing the gap by sampling would
need orders of magnitude more cases than 2,300.

So the surrogate is a **screening** tool, not an oracle — which is what it is
in practice, and the round-2 result shows screening working: the design it
proposed is Pareto-optimal when simulated rigorously.

## The deliverable front

`scripts/19_rigorous_front.py` takes the non-dominated set over every converged
Aspen case — sweep, infill and both validation batches, 2,300 runs — filtered
to purity ≥ 0.80. **31 points, zero model error by construction.**

| | |
|---|---|
| purity range | 0.816 → 0.999 |
| duty range | 165,021 → 3,489,606 cal/s |
| from infill | 21 points |
| from the global sweep | 8 points |
| from surrogate-screened validation | 2 points |

The infill supplies two thirds of the front, and all of it between 0.82 and
0.956 purity — the global LHS had simply never looked there. The trade-off is
steep at the top: 0.956 purity costs 264,796 cal/s, 0.999 costs 3,489,606, a
**13× energy penalty for the last 4 percentage points**.

A reasonable operating choice is the knee near 0.92 purity at ~211,000 cal/s.
Two of the three designs there came from surrogate screening.

This front is what should be presented. The surrogate fronts should be
presented as what they are: the search that found candidates, and a worked
example of why an unvalidated surrogate optimum is not a result.

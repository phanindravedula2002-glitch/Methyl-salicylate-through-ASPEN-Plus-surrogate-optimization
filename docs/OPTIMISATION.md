# Surrogate-Assisted Multi-Objective Optimization of the Reactive Distillation Column: Methods, Two Optimization Rounds, and Rigorous Validation

**Vedula Sairama Srinivasa Phanindra**
Supporting document to the main study. See the repository README for process background
and the overall result.

---

## Abstract

This document records the optimization campaign in full, including the results that did
not work. Surrogate models were fitted to 2,000 rigorous Aspen Plus cases and optimized
with NSGA-II under feasibility and trust-region constraints. The resulting Pareto front
predicted 0.937 to 0.999 MS mass purity at 101,746 to 137,490 cal/s of reboiler duty.
Rigorous re-simulation of ten points on that front returned purities of 0.755 to 0.829
and duties 50 to 70% higher than predicted: a mean relative error of 21.8% in purity and
33.5% in duty, and no monotone trend at all along the predicted front. A second round
added 300 locally resampled cases, tightened the trust region from one neighbour to five,
and reduced the purity error to 8.1% while finding a genuinely better design (0.9235
rigorous against 0.799). The duty error worsened to 52.9%, because the duty prediction
had pinned itself to the training-range clipping floor. The residual gap is attributed to
dimensionality: with 2,300 points in ten dimensions the median distance to a point's five
nearest neighbours is 1.5 standard deviations, so no density-based trust region can
distinguish interpolation from extrapolation. The deliverable is therefore a Pareto front
computed only from converged Aspen results, containing 31 non-dominated designs with zero
model error by construction.

---

## 1. Purpose and scope

The optimization layer has to answer one question: across the ten-dimensional design
space of the reactive distillation column, what is the achievable trade-off between
product purity and energy consumption, and which designs sit on it?

A surrogate is used because the rigorous simulator costs seconds to minutes per case and
fails over large parts of the space, so a direct evolutionary search on Aspen is not
affordable. The surrogate's job is to make thousands of evaluations cheap. Whether it is
accurate enough to be believed is the question this document answers, and the answer is
qualified.

This document covers the surrogate design, the two optimization rounds, the rigorous
validation of each, and the construction of the final front. The dataset, the model
corrections that preceded it and the economic basis are covered in
`docs/REALISM_FIXES.md`, `docs/SIMULATION_AUDIT.md` and the README.

---

## 2. Methodology

### 2.1 Dataset

Round 1 used 2,000 Latin Hypercube cases, of which 1,965 converged (98.2%). Round 2 added
300 locally resampled cases, of which 294 converged (98.0%), for a combined 2,259
converged cases out of 2,300.

### 2.2 Feasibility label

The label definition is a methodological choice that matters more than it appears to.

"Did Aspen converge" is not usable. 1,965 of 2,000 cases converged in round 1, so a
classifier scores 98% accuracy by answering yes every time and learning nothing about the
design space. The label used instead is **converged AND `ms_mass_purity` >= 0.1**, which
covers 84.7% of the round-1 DOE and 86.4% of the combined set.

The 0.1 threshold is empirical rather than a specification I selected. The purity
histogram is bimodal with an empty gap: 272 cases below 0.1, then 1, 1, 4 and 11 cases
spread across the whole 0.1 to 0.5 range, then the main body of the data from 0.5
upwards. Any cut placed inside that gap produces the same partition. Physically, the
column either establishes a reactive regime or it does not, and the classifier is
learning where that cliff sits. That is the question an optimizer needs answered before
it spends a function evaluation.

Classifier performance in round 1: ROC-AUC 0.970, accuracy 0.968.

### 2.3 Regressors

One gradient-boosted tree ensemble per target, fitted on the converged subset only.
`_make_regressor()` prefers `xgboost.XGBRegressor` and falls back to scikit-learn's
`GradientBoostingRegressor(n_estimators=500, max_depth=4, learning_rate=0.05)` when
xgboost is not importable. xgboost is not installed in the environment that produced
these numbers, so every regressor below is the scikit-learn fallback. I confirmed that by
loading the saved models back out of `models/`.

Round 1, trained on 1,965 converged cases:

| target | R² hold-out | R² 5-fold CV | MAE |
|---|---|---|---|
| ms_mass_purity | 0.851 | 0.848 ± 0.016 | 0.062 |
| ms_purity | 0.884 | 0.841 ± 0.027 | 0.055 |
| conversion | 0.862 | 0.871 ± 0.019 | 0.063 |
| rd_reb_duty | 0.984 | 0.979 ± 0.005 | 43,362 cal/s |
| tac | 0.991 | 0.988 ± 0.002 | $0.61 M |

Fitting the regressors on the full dataset including failures would be a mistake: failed
cases have no responses, and imputing them would teach the surrogate physics that does
not exist.

### 2.4 Choice of objectives

The original objective pair was purity and total annualised cost, which is the
conventional choice for a process design study. Measured on the sweep data it is the
wrong one.

TAC correlates **0.966 with the methanol/SA feed ratio** and only **0.05 with reboiler
duty**. Raw materials are an order of magnitude larger than every other cost term, so TAC
is largely a restatement of how much methanol was purchased, which the column geometry
cannot influence. Gross profit correlates 0.9993 with conversion and 0.983 with purity.
Pairing TAC with purity therefore gives a front strung out along a single axis, because
the two objectives were very nearly the same objective.

SHAP attribution separates two genuinely distinct mechanisms:

* purity and conversion are driven by `reac_end` and `feed_sa_stage`, that is, where the
  reactive zone ends and where the acid enters the column;
* reboiler duty is driven by `reflux_ratio` and `distillate_rate`, which barely touch
  purity.

The objectives are therefore to **maximise `ms_mass_purity` and minimise `rd_reb_duty`**.
TAC and the remaining responses are still predicted and carried on the front as reported
columns, so the economics stay visible without steering the search.

### 2.5 Two guards on the surrogate

Both of these were added after the first front turned out to be an artefact, and both are
necessary.

**Training-range clipping.** Gradient-boosted trees are additive. No single tree can
leave the training range, but a sum of 500 of them can. The duty model predicted
**-2,386 cal/s** at one corner of the design space against a training minimum of 101,746,
and NSGA-II parked its entire 120-point front on that single impossible design. A
physical bound of (0, inf) does not catch a negative-free artefact sitting inside the
feasible orthant. The observed data range does. Predictions are now clipped to the
intersection of the physical bounds with the per-target training range.

**Trust region.** A second inequality constraint keeps candidates within a multiple of
the median nearest-neighbour distance of the training data, measured in standardised
feature space. Without it the search is free to mine whichever corner the surrogate
happens to be most wrong about, and it will.

### 2.6 Optimizer configuration

NSGA-II from `pymoo`, over the unit cube, with candidates decoded through the same
`unit_to_raw` to `derive` to `apply_constraints` chain the DOE uses:

```python
NSGA2(pop_size=120, sampling=LHS(),
      crossover=SBX(prob=0.9, eta=15), mutation=PM(eta=20),
      eliminate_duplicates=True)
minimize(problem, algorithm, ("n_gen", 200), seed=0)
```

Two inequality constraints, expressed as g(x) <= 0: `feasibility_threshold - p_feasible`
and `novelty - max_novelty`.

---

## 3. Round 1 results

### 3.1 The surrogate front

120 points, novelty 1.19 to 1.54 against a limit of 3.0, mean 1.34:

| | min | mean | max |
|---|---|---|---|
| ms_mass_purity | 0.937 | 0.977 | 0.999 |
| rd_reb_duty (cal/s) | 101,746 | 121,745 | 137,490 |

A clean monotone trade-off in which 6 percentage points of purity cost 35% more reboiler
duty. Taken at face value this is a publishable result.

![round-1 surrogate front](../results/figures/pareto.png)

Four of the ten variables sit at their lower bounds: reflux ratio 0.5, distillate rate
about 60 kmol/h, pressure 1.0 bar and holdup near 0.5 kmol. The reported minimum duty is
therefore bounded by where the design space was drawn rather than by the process.
Widening those bounds requires a new sweep, because the trust region correctly refuses to
extrapolate past them.

### 3.2 Rigorous validation, which the front does not survive

Ten spread points were selected off the front and re-simulated in Aspen. All ten
converged, with mass closure better than 0.00011%, so the simulations themselves are
sound and the comparison is fair.

| target | surrogate | rigorous | rel. error |
|---|---|---|---|
| ms_mass_purity | 0.9727 | 0.7994 | **21.75%** |
| rd_reb_duty | 119,728 | 179,783 | **33.47%** |
| conversion | 0.9391 | 0.8687 | 8.31% |
| ms_purity | 0.5973 | 0.5920 | 7.10% |
| tac | $519.19 M | $519.28 M | 0.03% |

Relative error is the mean of per-row relative errors, as computed in
`scripts/05_validate.py`.

This is a negative result and it is the most informative finding in the study. Three
things are worth drawing out.

**The predicted spread does not exist.** Rigorous purity for all ten points lies between
0.7549 and 0.8294. The surrogate claimed 0.937 to 0.999. Worse than the offset, rigorous
purity does not increase along the predicted front, so the ordering the optimizer
produced carries no information either.

**Duty is underestimated throughout**, by 50 to 70% at every point, which means the
energy axis of the trade-off is as unreliable as the purity axis.

**Accuracy is response-dependent in the same design region.** TAC was predicted to 0.03%
while purity was 22% out. A single aggregate accuracy figure for a surrogate is therefore
not meaningful. Note also the `ms_purity` row: the surrogate and rigorous *means* agree to
within 1% (0.5973 against 0.5920), yet the mean per-row error is 7.10%, because the
individual errors cancel. Reporting aggregate means instead of per-case errors would have
hidden this.

### 3.3 Interpretation

A surrogate with 0.85 hold-out R², confirmed by 5-fold cross-validation, is accurate on
average over the DOE and inaccurate exactly where the optimizer chose to stand. That is
not a contradiction, it is a selection effect: the optimizer deliberately seeks the
extremes of the predicted response surface, and the extremes are where the training data
is thinnest and the model is least constrained.

The practical consequence is that **a random-split R² measures the wrong thing for an
optimization surrogate.** The honest accuracy metric is the rigorous error at the proposed
optimum, which must be measured rather than assumed, and here it is 22% and 33%.

The round-1 front should not be presented as a set of recommended designs.

---

## 4. Round 2: infill resampling

### 4.1 Design of the infill

My diagnosis after round 1 was that the problem was data sparsity rather than model
capacity. A space-filling LHS spends its budget evenly across a ten-dimensional box, so
the thin slice the optimizer actually selects (low reflux, low distillate, 38 to 39
stages, reactive zone ending near stage 29 to 31) contains very few of the 2,000 cases.

`scripts/18_infill_doe.py` therefore resamples locally. A Pareto design is drawn at
random, jittered by a Gaussian of 6% of each variable's range in unit-cube space, clipped
back into the box, and decoded through the same `derive` and constraint machinery the
global DOE uses. 300 cases were generated and 294 converged (98.0%). The global data is
retained in the training set.

### 4.2 The infill data immediately contradicts round 1

| | purity min / median / max | duty min (cal/s) |
|---|---|---|
| global sweep | 0.000 / 0.825 / 0.999 | 101,746 |
| infill region | 0.696 / 0.889 / 0.956 | 165,021 |

Nothing in that corner of the design space reaches 0.99 purity, and nothing there runs
below 165,021 cal/s. The round-1 front's claim of 0.999 purity at 101,746 cal/s was
fiction, and 294 rigorous simulations in the region it pointed at establish that
independently of any model.

### 4.3 The trust region needed k neighbours, not one

Retrained on all 2,300 cases, NSGA-II produced a front sitting 1.8 to 2.7 units away from
the nearest *infill* point while still scoring 0.83 to 1.36 on novelty overall. A handful
of isolated sweep cases were close enough to satisfy a nearest-neighbour test, so the
constraint was being satisfied by luck rather than by data density.

Novelty is therefore now the mean distance to the **five** nearest training points, which
asks for a populated neighbourhood instead of a single convenient one.

### 4.4 Clipping creates a plateau

With k = 5 and the novelty limit tightened to 1.5, the front collapsed. All 120
individuals converged to the same point in objective space, predicting purity 0.9986 and
duty 101,746 cal/s. Both values are exactly the clipping bounds introduced in section
2.5.

Clipping prevents nonsense, but it replaces an unbounded artefact with a flat plateau at
the bound, and an optimizer will find a plateau every time. This is a real limitation of
range clipping as a guard, not an implementation error.

The design selected has 20 stages, reactive zone 6 to 19, SA feed at stage 17, reflux
0.50, distillate 61.2 kmol/h, pressure 1.07 bar and holdup 4.85 kmol. Its eight nearest
real neighbours in the training set have duties between 169,793 and 754,594 cal/s. The
lowest of them is 1.7 times the claimed value.

### 4.5 Round-2 validation

Six points re-simulated in Aspen, all converged, mass closure better than 0.00008%:

| target | surrogate | rigorous | round 2 | round 1 |
|---|---|---|---|---|
| ms_mass_purity | 0.9986 | 0.9235 | **8.14%** | 21.75% |
| rd_reb_duty | 101,746 | 216,122 | **52.91%** | 33.47% |
| conversion | 1.0000 | 0.9296 | 7.58% | 8.31% |
| ms_purity | 0.8893 | 0.8740 | 1.75% | 7.10% |
| tac | $512.13 M | $511.78 M | 0.07% | 0.03% |

Two things happened at once, and they point in opposite directions.

**The purity error more than halved and the design is genuinely better.** 0.9235 rigorous
against 0.799 in round 1 is a large real improvement, and rigorous purity across the six
points spans only 0.9220 to 0.9244, so the result is reproducible.

**The duty error worsened**, from 33% to 53%, precisely because the duty prediction had
pinned itself to the clipping floor at 101,746 while the real duty in that region is
above 165,000. Tightening the trust region fixed the purity extrapolation and left the
duty artefact untouched.

### 4.6 Why the gap does not close

With 2,300 points in a ten-dimensional box, the median distance to a point's five nearest
neighbours is **1.5 standard deviations**, recorded in `models/metrics.json` as
`median_knn_distance`.

That number settles the question. There is no dense neighbourhood anywhere in this design
space, so a density-based trust region cannot separate interpolating from guessing,
because by this measure every candidate is an extrapolation. The limitation is a
consequence of dimensionality, not of model capacity, hyperparameters or the choice of
learner. Closing it by sampling alone would require orders of magnitude more than 2,300
rigorous cases, which at 4 s per case is not a small ask but is not the binding
constraint either: the Aspen licence and the sequential nature of the runs are.

I should record that I got this wrong before running the infill. I expected it to close
most of the gap, on the reasoning that the error was sparsity rather than capacity. The
sparsity diagnosis was right. The inference that more local data would therefore fix it
was not, because the sparsity is a property of the dimension and not of where the samples
happened to be placed.

---

## 5. The deliverable front

Given sections 3 and 4, presenting any surrogate front as a set of recommended designs
would be indefensible. `scripts/19_rigorous_front.py` instead takes the non-dominated set
over every converged Aspen case from the sweep, the infill and both validation batches,
2,300 runs in total, filtered to purity >= 0.80. The result is **31 points with zero
model error by construction**.

![rigorous Pareto front](../results/figures/pareto_rigorous.png)

| | |
|---|---|
| purity range | 0.816 to 0.999 |
| duty range | 165,021 to 3,489,606 cal/s |
| from the infill round | 21 points |
| from the global sweep | 8 points |
| from surrogate-screened validation | 2 points |

Three readings follow.

**The infill supplies two thirds of the front**, and all of the segment between 0.82 and
0.956 purity. The global LHS had never sampled there. This is a methodological result in
its own right: space-filling designs are poorly suited to locating optima in ten
dimensions, and a two-stage global-then-local strategy found designs the global stage
could not.

**The trade-off is steep at the top.** 0.956 purity costs 264,796 cal/s and 0.999 purity
costs 3,489,606, a **13-fold energy penalty for the last four percentage points**. That is
an energy statement only; utilities are about 1% of total annual cost.

**There is an energy knee near 0.92 purity at about 211,000 cal/s**, and two of the three
designs sitting there came from surrogate screening. That is the surrogate performing the
role it is actually suited to.

**The energy knee is not the economic optimum.** Cost per kilogram of product falls as
purity rises, because cost is driven by acid conversion and the high-purity designs convert
more acid. The cheapest converged design meeting a 0.95 purity specification is case 1130
at 0.9961 purity and $3.84/kg, against $4.00/kg for the minimum-duty design that just meets
0.95. `scripts/20_purity_spec.py` produces this analysis; README section 4.9 gives the full
tables.

---

## 6. Conclusions

1. **The feasibility label has to encode usefulness, not solver success.** Labelling on
   convergence alone would have given a 98%-accurate classifier that had learned nothing.
   The bimodal purity histogram supplies an empirical cut that the process itself defines.

2. **The objective pair must be chosen from the data.** Purity and TAC, the obvious
   choice, turned out to be very nearly a single objective, because raw materials dominate
   the cost by an order of magnitude and TAC therefore tracks the feed ratio. Purity and
   reboiler duty are separable mechanisms, which SHAP confirms, and only that pair produces
   a front worth drawing.

3. **Unguarded tree-ensemble surrogates will be mined by an optimizer.** An additive
   ensemble predicted a negative reboiler duty inside the physically feasible orthant, and
   NSGA-II put its entire front on it. Training-range clipping and a trust region are both
   necessary, and clipping alone creates a plateau the optimizer will then find.

4. **Trust-region density must be measured over several neighbours.** With k = 1 the
   constraint was satisfied by isolated stray points. k = 5 asks for a populated
   neighbourhood.

5. **Conventional accuracy metrics mislead for optimization.** R² of 0.85 to 0.99,
   confirmed by cross-validation, coexisted with 22% and 33% error at the proposed optimum.
   The honest metric is the rigorous error at the optimum.

6. **The residual limitation is dimensional.** At 1.5 standard deviations median
   5-nearest-neighbour distance, every point in this space is an extrapolation by a
   density measure, and local infill cannot change that.

7. **The surrogate works as a screening tool.** It halved its own purity error when given
   better data, it directed 300 rigorous simulations into a region that supplied two thirds
   of the final front, and two of the three knee designs came from it.

The overall methodological conclusion is that a surrogate-based optimization study is
only as credible as its rigorous validation step. Had this work stopped at the round-1
front, it would have reported designs achieving 0.999 purity at 101,746 cal/s. Those
designs do not exist, and nothing in the surrogate's own diagnostics would have revealed
it.

---

## 7. Reproduction

```bash
python scripts/03_train_models.py --runs data/raw/runs_aspen.csv --out models/
python scripts/04_optimize.py --out results/pareto.csv
python scripts/05_validate.py --backend aspen --pareto results/pareto.csv --n 10

python scripts/18_infill_doe.py --n 300
python scripts/02_run_cases.py --backend aspen --flowsheet config/flowsheet_closed.yaml \
    --samples data/doe/infill.csv --out data/raw/runs_infill.csv --checkpoint-every 10
python scripts/03_train_models.py --runs data/raw/runs_aspen.csv data/raw/runs_infill.csv --out models/
python scripts/04_optimize.py --max-novelty 1.5 --out results/pareto_round2.csv
python scripts/05_validate.py --backend aspen --pareto results/pareto_round2.csv --n 6 \
    --out results/validation_round2.csv

python scripts/19_rigorous_front.py
```

Result files referenced in this document: `results/pareto.csv`,
`results/validation.csv`, `results/pareto_round2.csv`,
`results/validation_round2.csv`, `results/pareto_rigorous.csv`, and
`models/metrics.json`.

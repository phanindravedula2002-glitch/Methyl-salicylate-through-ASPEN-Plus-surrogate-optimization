# Surrogate-Based Multi-Objective Optimization of a Reactive Distillation Process for Methyl Salicylate Production

**Vedula Sairama Srinivasa Phanindra**
M.Tech, Department of Chemical Engineering, Indian Institute of Technology Hyderabad

---

## Abstract

Reactive distillation (RD) is an attractive route to methyl salicylate because the
esterification of salicylic acid with methanol is equilibrium-limited, and removing water
inside the column shifts the equilibrium towards the ester. Designing such a column is
difficult: the reactive zone, the feed locations, the reflux policy and the catalyst
holdup all interact, and each candidate design costs a rigorous simulation to evaluate.
This work wraps an Aspen Plus V14 closed-loop RD flowsheet in an automated pipeline that
samples the design space, runs every case through the rigorous simulator by COM
automation, fits surrogate models to the results, performs constrained multi-objective
optimization on the surrogates, and then re-simulates the proposed optima rigorously.

2,300 rigorous cases were executed, of which 2,259 converged with a verified mass balance.
The surrogates reach a hold-out R2 of 0.85 for product purity and 0.99 for reboiler duty.
However, rigorous re-simulation of the surrogate optima showed errors of 22% in purity and
33% in duty in the first round, improving to 8% in purity after local infill resampling but
degrading to 53% in duty. The cause is identified as dimensionality rather than model
capacity: in a ten-dimensional design space populated with 2,300 points, the median
distance to a point's five nearest neighbours is 1.5 standard deviations, so no
density-based trust region can distinguish interpolation from extrapolation. The study
therefore reports a Pareto front computed exclusively from rigorous simulation results (31
non-dominated designs, zero model error by construction), and positions the surrogate as a
screening tool that proposes candidates worth simulating. Two of the three designs at the
knee of the delivered front originated from surrogate screening, which demonstrates the
screening role working as intended. The energy knee is not the economic optimum, however:
because raw materials dominate cost, cost per kilogram of product falls as purity rises, and
the cheapest converged design that meets a 95% purity specification is a 99.6% design at
$3.84/kg (section 4.9).

**Keywords:** reactive distillation, methyl salicylate, Aspen Plus automation, surrogate
modelling, NSGA-II, design of experiments, techno-economic analysis.

---

## 1. Introduction and problem statement

### 1.1 Industrial context

Methyl salicylate (MS, oil of wintergreen) is produced by Fischer esterification of
salicylic acid (SA) with methanol:

```
SA + MeOH  <-->  MS + H2O
```

It is used as a topical analgesic, as a flavour and fragrance ingredient, and as a chemical
intermediate. The pharmaceutical and flavour grades carry tight specifications on residual
free acid and on colour.

The reaction is reversible and equilibrium-limited. In a conventional batch or
stirred-tank route, conversion stalls once the water produced accumulates, and the plant
has to use a large methanol excess, a downstream dehydration step, or both. Both responses
cost money: excess methanol has to be bought, recovered and recycled, and each additional
separation adds capital and energy.

Reactive distillation addresses this directly. If the reaction is carried out on the trays
of a distillation column, the water formed is continuously stripped away from the reaction
zone and the equilibrium is displaced towards the ester. The approach promises higher
conversion, fewer unit operations and lower energy consumption than the conventional route.

### 1.2 The engineering difficulty

The promise is real but the design problem is hard, for three reasons.

**The variables interact strongly.** Where the reactive zone starts and ends, where each
feed enters, how much catalyst sits on each tray, the reflux ratio, the distillate rate,
the operating pressure and the methanol-to-acid ratio all affect both the reaction and the
separation at the same time. Raising reflux improves separation but dilutes the reactive
holdup and increases reboiler duty. Moving the acid feed up the column lengthens the
reaction path but shortens the stripping section. There is no decoupled design procedure.

**Each evaluation is expensive.** A rigorous closed-loop RD simulation with two recycles
takes seconds to minutes to converge, and fails to converge over substantial parts of the
design space. Exhaustive search is not available.

**The objectives genuinely conflict.** Higher product purity is achievable, but the last
few percentage points are bought with disproportionate energy. Quantifying that trade-off
is the question a designer actually needs answered, and a single-objective optimization
cannot express it.

### 1.3 The gap in the original project

This repository builds on an earlier Aspen Plus study of the same process. That study
compared a small number of hand-constructed cases and reported a product of approximately
95% MS with a 3.6-year payback. Two problems motivated the present work.

First, a handful of hand-built cases cannot establish that a design is good. They can only
establish that it is better than the other cases that happened to be built. There was no
systematic exploration and no trade-off curve.

Second, and more seriously, an audit of the flowsheet against physical requirements
(documented in `docs/SIMULATION_AUDIT.md`) found that the model as supplied was not
buildable. Catalyst was specified on the total condenser and in the kettle reboiler.
Salicylic acid was fed as a liquid 96 degC below its melting point. The column was
isobaric. The dissolved sulphuric acid catalyst did not appear in the rate expression and
drained to the bottom of the column, so it catalysed nothing. The product column cooked its
recycled acid at 254.8 degC, above the temperature at which salicylic acid decarboxylates.
The two water-removal separators were ideal splitters with no stages, no energy and no
capital, which meant the entire closed-loop advantage rested on equipment that cannot be
built.

Optimizing an unphysical model produces a well-executed study of a fiction. Correcting the
model was therefore a prerequisite, not an optional refinement.

### 1.4 Objectives of this work

1. Correct the Aspen flowsheet so that every swept case describes a process that could
   physically be built, and quantify the cost of each correction.
2. Automate the rigorous simulator so that thousands of designs can be evaluated without
   manual intervention, with convergence and mass-balance integrity checked on every case.
3. Build surrogate models of the simulator's responses and characterise their accuracy
   honestly, including where they fail.
4. Perform constrained multi-objective optimization to produce a purity-versus-energy
   trade-off curve rather than a single recommended design.
5. Validate every proposed optimum by rigorous re-simulation, and report the result
   whichever way it comes out.

---

## 2. Process description and base case

### 2.1 Flowsheet

The closed-loop flowsheet (`Paaji.apwz`) contains eight blocks:

| Block | Type | Key specification |
|---|---|---|
| `COL-RD` | RadFrac | 36 stages, reactive zone 2-35 after correction, liquid holdup 2 kmol/stage, total condenser, 2 bar with 0.0068 bar/stage, RR = 2.2, D = 90 kmol/h |
| `COL2` | RadFrac | 15 stages, feed stage 12, 2 bar, RR = 0.36, D:F = 0.228 |
| `COL4` | RadFrac | 12 stages, feed stage 10, 0.1 bar after correction, RR = 3.0, D:F = 0.94 |
| `SEP`, `SEP2` | Sep2 | component splitters performing water removal and methanol recovery |
| `COOLER` | Heater | 152 degC, 2 bar |
| `PUMP1`, `PUMP2` | Pump | pressure recovery on the recycle paths |

Fresh feeds are 100 kmol/h methanol and 100 kmol/h salicylic acid. Two recycles close the
loop: `PMP2` returns the COL4 bottoms (unconverted acid) to stage 35, and `SEPT-C` returns
cooled light ends (recovered methanol) to stage 36. The light recycle carries 70.7 kmol/h,
which is why the fresh methanol requirement is 100 kmol/h here against 110 kmol/h in the
once-through variants.

The product stream is `COL4T`. `COL4B` is recycled and is not sold. Identifying this
correctly matters, because reading purity off the bottoms would report the recycle
composition. The reasoning that establishes which of the ten archive files is the
closed-loop case, and which stream is the product, is recorded in `docs/BASECASE.md`.

### 2.2 Chemistry and thermodynamics

Reaction set `R-1`, type REAC-DIST, power-law kinetics on the liquid phase:

| Reaction | Direction | Pre-exponential | Ea (kJ/mol) | Rate basis |
|---|---|---|---|---|
| 1 | Esterification | 1.28e16 | 135 | first order in MeOH and SA |
| 2 | Hydrolysis | 1.25e9 | 95.09 | first order in MS and H2O |

Property method UNIQUAC. Components: MEOH, SA, MS, WATER, SULFU-01.

An early finding was that every binary pair involving the product had no UNIQUAC
interaction parameters. Aspen retrieved only MEOH/WATER, MEOH/SA and WATER/SA from the
APV150 databanks and silently defaulted the rest to zero interaction. Enabling UNIFAC
estimation changed MS mass purity by only 0.43%, because this is a wide-boiling separation
(MS boils at 222 degC against methanol at 65 degC) where vapour-pressure differences
dominate and activity coefficients barely perturb the splits. The impurity flows moved by
9-10%, which is what a purity specification is sensitive to, so the correction was
retained. The measurement is in `docs/SIMULATION_AUDIT.md`, item 1.1.

### 2.3 Corrections applied before any sweep

Six corrections were applied, each measured individually by re-running the base case. They
are held in `fixed_inputs` in `config/flowsheet_closed.yaml` so they apply to every swept
case, and none of the original Aspen files was modified.

| Step | MS mass frac | MS kmol/h | SA to product | RD reboiler |
|---|---|---|---|---|
| As shipped | 0.9476 | 95.34 | 4.66 | 958,908 |
| Reactive zone confined to 2..35 | 0.7956 | 81.35 | 18.65 | 909,088 |
| + 0.0068 bar/stage pressure drop | 0.8199 | 83.62 | 16.38 | 926,281 |
| + feeds and recycles repressured | 0.8199 | 83.62 | 16.38 | 926,276 |
| + dissolved H2SO4 removed | 0.8593 | 87.25 | 12.75 | 936,936 |
| + SA fed molten at 165 degC | 0.8597 | 87.27 | 12.73 | 738,879 |
| + COL4 under vacuum at 0.1 bar | 0.8601 | 87.31 | 12.72 | 748,741 |

**The headline consequence: the base case does not make 95% methyl salicylate. It makes
86%.** Overall yield falls from 95.3% to 87.3%, and 12.7 kmol/h of unconverted salicylic
acid leaves with the product.

A single item, confining the reactive zone to the column interior, accounts for 15 of the
16 points of lost purity. Stage 1 is a total condenser with no liquid inventory and stage
36 is a kettle reboiler. Neither can hold catalyst, so the original headline result rested
on catalyst sitting where catalyst cannot be.

Removing the dissolved sulphuric acid actually raised purity, from 0.820 to 0.859.
Measuring the liquid-phase mole fraction of SULFU-01 across the reactive zone gave values
from 0 to 1.6e-09 on stages 2 to 33, because the acid is the heaviest component and drains
to the bottom. Since it never appeared in the rate expression, it was contributing nothing
but bottoms dilution and a neutralisation duty. The physically coherent reading is a solid
acid catalyst on the reactive trays, with Aspen's per-stage liquid holdup representing the
catalyst loading, which is how commercial RD esterification is done. Each correction is
documented with its measurement in `docs/REALISM_FIXES.md`.

---

## 3. Methodology

### 3.1 Software stack

| Library | Version used | Where | Why |
|---|---|---|---|
| `pywin32` (`win32com.client`) | 306+ | `src/mesa_ml/aspen.py` | COM automation of Aspen Plus; the only Windows-dependent component |
| `scipy` (`scipy.stats.qmc`) | 1.18.1 | `src/mesa_ml/doe.py` | `qmc.LatinHypercube` for space-filling design generation |
| `numpy` | 2.5.5 | throughout | array arithmetic, distance matrices for the trust region |
| `pandas` | 3.1.2 | throughout | case tables, checkpointed CSV I/O, result joins |
| `scikit-learn` | 1.10.0 | `src/mesa_ml/models.py` | `RandomForestClassifier`, `GradientBoostingRegressor`, `StandardScaler`, `Pipeline`, `train_test_split`, `KFold`, metrics |
| `xgboost` | not installed | `src/mesa_ml/models.py` | preferred regressor when importable; see the note below |
| `pymoo` | 0.6.2 | `src/mesa_ml/optimize.py` | `NSGA2`, `SBX`, `PM`, `LHS`, `minimize`, `Problem` |
| `shap` | 0.54.1 | `src/mesa_ml/models.py` | `TreeExplainer` for feature attribution |
| `matplotlib` | 3.8+ | `src/mesa_ml/plots.py` | parity plots, Pareto fronts, SHAP bars, feasibility maps |
| `joblib` | ships with sklearn | `src/mesa_ml/models.py` | model serialisation |
| `pyyaml` | 6.0+ | config loading | design space, flowsheet maps, economic basis |
| `pytest` | 8.0+ | `tests/` | 23 tests, no Aspen required |

**Note on the regressor backend.** `_make_regressor()` in `src/mesa_ml/models.py` tries to
import `xgboost.XGBRegressor` (600 trees, depth 5, learning rate 0.045, subsample 0.85) and
falls back to scikit-learn's `GradientBoostingRegressor` (500 trees, depth 4, learning rate
0.05) on `ImportError`. XGBoost is not installed in the environment that produced the
committed results, so every regressor reported here is a scikit-learn
`GradientBoostingRegressor` with 500 trees. This was confirmed by inspecting the serialised
models in `models/`. The fallback is deliberate, so that the pipeline runs on a minimal
environment, but it means the results correspond to the fallback path.

### 3.2 Aspen Plus automation

`src/mesa_ml/aspen.py` wraps the `Apwn.Document` COM server. The entry points are
`AspenBackend.open()`, `.set(path, value)`, `.get(path)`, `.run_case(case)`, `.probe()` and
`.close()`, with context-manager support.

Every variable is addressed through the Aspen variable tree, for example
`\Data\Blocks\COL-RD\Input\BASIS_RR`. The critical property of `Tree.FindNode` is that it
returns `None` for a non-existent path rather than raising. A typo in an input path
therefore fails silently: the variable is never written, and the sweep returns the base
case thousands of times over. `scripts/00_probe_variables.py` exists to catch exactly this,
and reports 34/34 paths resolved against the live model. It found four wrong paths before
the sweep, all of them indexed collections, where the `.bkp` keyword (`REAC-STAGES`)
differs from the tree node name (`REAC_STAGE1`) and indices are `#0`-based with a literal
`#`. The full path reference is in `docs/ASPEN_AUTOMATION.md`.

Three design choices in the backend matter for data quality:

- **`Reinit()` before every case.** Each case starts cold rather than warm-starting from
  the previous solution. This costs runtime but makes results independent of the order the
  cases were executed in, which is essential for a training set.
- **Ordered writes.** `NSTAGE` is written first, because every stage-indexed value (feed
  stages, reactive-zone bounds, recycle returns) is validated against the current stage
  count. Shrinking the column after setting them makes Aspen reject the ones now past the
  bottom.
- **Crash recovery.** Aspen leaks memory and wedges somewhere in the low thousands of
  sequential runs, and the SLM licence can drop out mid-sweep. `restart_every: 150` tears
  the session down and reopens it on a schedule, and any COM exception triggers
  `_recover()`, which restarts with backoff up to ten minutes.

`src/mesa_ml/runner.py` (`run_sweep`, `completed_ids`) appends results to disk as they
arrive and skips cases already present on restart, so an interrupted multi-day sweep
resumes rather than restarting.

### 3.3 Feasibility measured, not asserted

Rather than trusting Aspen's `BLKSTAT` flag, `AspenBackend._mass_closure()` computes the
overall mass balance from the boundary streams declared in the flowsheet config:

```yaml
accept_status: [0, 2]        # warnings recorded, not treated as fatal
mass_balance:
  feeds:    [MEOH, SA]
  products: [COL4T, SEPB, SEP2T]
  tolerance_pct: 0.5
```

`mass_closure_pct` is written to every row, converged or not, so it is available both as a
diagnostic and as a potential model feature. This asks whether the flowsheet conserves
mass, which is the property that actually matters, rather than whether a vendor status code
happened to be zero.

This mattered concretely. Four defects were found before the sweep that would each have
silently corrupted the DOE while Aspen reported success (`docs/SWEEP_READINESS.md`):

1. Tear tolerance shipped at 1e-3, ten times looser than Aspen's default, causing `COL2` to
   report `BLKSTAT = 2` on every re-run. With `accept_status: [0]`, the entire sweep would
   have returned 0% feasible and the classifier would have had one class.
2. Recycle return stages hard-coded at 35 and 36 while `n_stages` varies from 20 to 50,
   killing every case with a shorter column via a `VASetV` COM fault.
3. `NSTAGEMAX = 37` capping the column, which would have rejected roughly a third of the
   design space.
4. The catalyst holdup stage range (`HOLD_STAGE1`/`HOLD_STAGE2`, stored as 1-36) left
   unchanged while the column height varied. Below 36 stages the range fell outside the
   column, so there was no catalyst anywhere: no reaction, zero product, and no error from
   Aspen. The only symptom was `ms_purity = 0.0000` on every case.

The fourth is the one worth remembering. It produced plausible-looking output that was
entirely wrong, and it is easy to misread as a badly chosen design space.

### 3.4 Design of experiments

`src/mesa_ml/doe.py` defines `DesignSpace` (loaded from `config/design_space.yaml`) and
`sample()`, which uses `scipy.stats.qmc.LatinHypercube(d=10, scramble=True)` followed by
`qmc.scale` into the declared bounds.

Ten design variables:

| # | Variable | Type | Range | Aspen target |
|---|---|---|---|---|
| 1 | `n_stages` | int | 20 - 50 | `COL-RD` NSTAGE |
| 2 | `reac_start` | int | 1 - 10 | `COL-RD` REAC_STAGE1 |
| 3 | `reac_end_frac` | float | 0.60 - 1.00 of `n_stages` | `COL-RD` REAC_STAGE2 |
| 4 | `feed_meoh_frac` | float | 0.50 - 1.00 of `n_stages` | FEED_STAGE MEOH |
| 5 | `feed_sa_frac` | float | 0.40 - 0.98 of `n_stages` | FEED_STAGE SA |
| 6 | `reflux_ratio` | float | 0.5 - 8.0 | `COL-RD` BASIS_RR |
| 7 | `distillate_rate` | float | 60 - 130 kmol/h | `COL-RD` BASIS_D |
| 8 | `meoh_sa_ratio` | float | 0.9 - 2.5 | `MEOH` TOTFLOW |
| 9 | `pressure` | float | 1.0 - 4.0 bar | `COL-RD` PRES1 |
| 10 | `holdup` | float | 0.5 - 6.0 kmol | `COL-RD` LHLDP |

Three variables are declared `relative_to: n_stages` and sampled as a fraction of the
column height rather than as an absolute stage number. `DesignSpace.derive()` converts them
to integer stages. This guarantees that feed and reactive stages always land inside the
column whatever height the sampler draws, which removes an entire class of invalid designs
rather than rejecting them after the fact.

`DesignSpace.apply_constraints()` then repairs the remaining orderings. The reactive zone
is clamped to the column interior (stages 2 to n-1, since neither the condenser nor the
reboiler can hold catalyst), feed stages are kept inside the column, and the holdup stage
range and recycle return stages are derived per case from the reactive zone and the stage
count. Per-case feed pressures are computed from the swept column pressure and stage count,
because both vary.

### 3.5 Techno-economic evaluation

`src/mesa_ml/economics.py` implements the `Economics` class, configured from
`config/economics.yaml`. Stream prices are taken from the Aspen costing scenario (MeOH 0.5,
SA 4.0, MS 5.0 per kg) so that the machine-learning objective shares a basis with the
original study.

- `column_cost(diameter, n_stages)` and `exchanger_cost(duty, kind)` apply Guthrie-style
  bare-module correlations, CEPCI-adjusted from 397 to 800, with an installation factor of
  4.07.
- `estimate_diameter(row)` is needed because tray sizing was never configured in these
  models and every `DIAM*` node reads 0. Without an estimate, capital cost would be
  independent of throughput and every design would cost the same. Diameter is estimated
  from the vapour load at a 1.2 m/s flooding velocity, giving 1.27 m at the base case. The
  method defers to the Aspen value whenever one is present and non-zero.
- `melter_duty_kw(row)` costs the SA melter. Feeding the acid molten cut the RD reboiler
  duty by 21%, but that heat did not disappear. It moved to a melter that is not on the
  flowsheet, and counting the saving without the melter would be claiming free energy.
- `vacuum_system_cost(row)` costs the capital and motive steam for holding COL4 at 0.1 bar.
- `separator_column_cost(row)` charges analytically for the two idealised splitters, sized
  as a 20-stage methanol/water column at reflux 1.2.
- `capital_cost`, `utility_cost`, `raw_material_cost`, `product_revenue` and `evaluate`
  assemble total annualised cost, revenue and gross profit over 8,766 h/yr with a 3-year
  capital annualisation.

Two bugs in this module were found and fixed, both of which had flattered the result.

**Revenue overstatement.** `product_revenue` was priced on the total molar flow of `COL4T`
rather than on the MS component flow. At the base case these differ by 112.9 against 87.3
kmol/h, a 29% overstatement of revenue. It now reads `ms_mole_flow`.

**Separators free where they work hardest.** `separator_column_cost` originally sized the
units on `water_out_flow`, which reads WATER on `COL4T`, the product stream, not the water
the separators remove. A well-run case drives that to essentially zero; the best sweep case
reports 2.1e-09 kmol/h. The separators therefore came out free in exactly the cases where
they do the most work. Sizing is now based on stoichiometry: the water the reaction makes
(one per ester) less the water that leaves with the product. On that case the charge went
from $103 k capex and zero utilities to $1.10 M capex and $0.50 M/yr.

**Duty units.** `scripts/16_check_duty_units.py` established that every duty node reports
`UnitString = 'cal/sec'`, so `duty_to_kw = 4.184e-3`. Attempting to switch the global output
unit set to SI through `\Data\Setup\Global\Input\OUTUSET` raises `AspenError`, so the node
unit strings are the evidence. Cross-check: the RD condenser reads 719,139 cal/s, i.e.
3,009 kW, against a hand latent-heat estimate of about 2,800 kW for the same vapour load.
Before this correction, costing the raw numbers as kilowatts produced a $985 M/yr utility
bill on a plant with $0.6 bn of revenue. It is now $7.4 M/yr.

### 3.6 Surrogate models

`src/mesa_ml/models.py` trains two heads on the sweep results.

**Feasibility classifier.** A `Pipeline` of `StandardScaler` followed by
`RandomForestClassifier(n_estimators=500, min_samples_leaf=2, class_weight='balanced')`,
trained on the whole DOE including failures, with an 80/20 stratified split.

The label is the methodological point here. "Did Aspen converge" is useless: 2,259 of 2,300
cases converged, so a classifier scores 98% by always answering yes and learning nothing.
The label used is instead converged AND `ms_mass_purity` >= 0.1 (`feasible_label()`), which
covers 86.4% of the DOE.

The 0.1 threshold is not an arbitrary specification. The purity histogram is bimodal with an
empty gap: 272 cases below 0.1, then 1, 1, 4 and 11 cases spread across the whole 0.1-0.5
range, then the main body of data from 0.5 upwards. Any cut placed inside that gap produces
the same partition. The column either establishes a reactive regime or it does not, and the
classifier learns where that cliff lies in the design space. That is the question an
optimizer actually needs answered.

**Regressors.** One `GradientBoostingRegressor(n_estimators=500, max_depth=4,
learning_rate=0.05)` per target, fitted on the converged subset only, with an 80/20 hold-out
split and an independent 5-fold `KFold` cross-validation. Targets: `ms_mass_purity`,
`ms_purity`, `conversion`, `rd_reb_duty`, `tac`.

Fitting the regressors on the full set would be a mistake, because failed cases have no
responses and imputing them would teach the surrogate physics that does not exist.

**Attribution.** `shap_importance()` applies `shap.TreeExplainer` to an 800-row sample and
returns mean absolute SHAP values per feature.

Both heads, the trust-region data and the metrics are persisted through
`SurrogateBundle.save()` and `.load()` as joblib artifacts plus `metadata.json`.

### 3.7 Two guards, added after the first front turned out to be an artefact

**Training-range clipping (`SurrogateBundle.predict`).** Gradient-boosted trees are
additive. No single tree can leave the training range, but a sum of 500 of them can. The
duty regressor predicted -2,386 cal/s at one corner of the design space against a training
minimum of 101,746, and NSGA-II parked its entire 120-point front on that one impossible
design. A physical bound of (0, inf) does not catch a negative-free artefact sitting inside
the feasible orthant, but the observed data range does. Predictions are now clipped to the
intersection of `PHYSICAL_BOUNDS` with the per-target training range stored in
`train_ranges`.

**Trust region (`SurrogateBundle.novelty`).** Novelty is the mean Euclidean distance to the
k nearest training points in standardised feature space, normalised by the median such
distance within the training set. A value of 1.0 means "as densely surrounded as a typical
training point"; large values mean the surrogate is guessing. This enters NSGA-II as a
second inequality constraint.

k matters, and the first implementation used k = 1. In round 2, NSGA-II exploited that
directly: its front sat 1.8 to 2.7 units from the nearest infill point while scoring 0.83 to
1.36 on novelty overall, because a handful of isolated sweep cases were close enough to
satisfy a nearest-neighbour test. Averaging over k = 5 asks for a populated neighbourhood
rather than a lucky one.

### 3.8 Multi-objective optimization

`src/mesa_ml/optimize.py` defines `RDProblem`, a `pymoo` `Problem` over the unit cube with
`n_var = 10`, `n_obj = 2` and `n_ieq_constr = 2`. Each candidate is decoded through the same
`unit_to_raw` to `derive` to `apply_constraints` chain the DOE uses, so the optimizer cannot
propose a design the sampler could not have drawn.

`run_nsga2()` configures:

```python
NSGA2(pop_size=120,
      sampling=LHS(),
      crossover=SBX(prob=0.9, eta=15),
      mutation=PM(eta=20),
      eliminate_duplicates=True)
minimize(problem, algorithm, ("n_gen", 200), seed=0)
```

The two constraints, expressed as g(x) <= 0, are `feasibility_threshold - p_feasible` and
`novelty - max_novelty`.

**Choice of objectives, and why they were changed.** The original pair was purity and total
annualised cost, which is the obvious choice. Measured on the sweep data it is the wrong
one. TAC correlates 0.966 with the methanol/SA feed ratio and only 0.05 with reboiler duty,
because raw materials ($498 M/yr) exceed every other cost term by an order of magnitude. TAC
is therefore mostly a restatement of how much methanol was bought, which column geometry
cannot influence. Gross profit correlates 0.9993 with conversion and 0.983 with purity.
Pairing TAC with purity gives a front strung out along a single axis, because the two
objectives were very nearly the same objective.

SHAP separates two genuinely distinct mechanisms:

- purity and conversion are driven by `reac_end` (0.164) and `feed_sa_stage` (0.145), that
  is, where the reactive zone ends and where the acid enters;
- reboiler duty is driven by `reflux_ratio` (391,336) and `distillate_rate` (213,028), which
  barely touch purity.

The objectives are therefore to maximise `ms_mass_purity` and minimise `rd_reb_duty`. TAC
and the remaining responses are still predicted and carried on the front as reported
columns, so the economics stay visible without steering the search.

### 3.9 Infill resampling

`scripts/18_infill_doe.py` densifies the region the optimizer actually cares about. A Pareto
design is chosen at random, jittered by a Gaussian of sigma = 6% of each variable's range in
unit-cube space, clipped back into the box, and decoded through the same `derive` and
`apply_constraints` machinery. 300 such designs were generated and simulated.

The rationale is that a space-filling LHS spends its budget evenly over a ten-dimensional
box, so the thin slice the optimizer selects (low reflux, low distillate, 38-39 stages,
reactive zone ending near stage 29-31) contains very few of the 2,000 original cases. The
global data is retained in the training set.

### 3.10 Rigorous front construction

`scripts/19_rigorous_front.py` computes the deliverable result. It takes every converged
Aspen case from the sweep, the infill round and both validation batches, filters to purity
>= 0.80, and computes the non-dominated set over (-`ms_mass_purity`, `rd_reb_duty`) by
pairwise domination. Because every point is a converged Aspen solution with a verified mass
balance, this front carries zero model error by construction.

### 3.11 Testing and development practice

The entire pipeline runs end to end against `src/mesa_ml/mock_backend.py`, a reduced
physics-flavoured stand-in that reproduces the qualitative trends of the real flowsheet. It
exists so the DOE, training, optimization and plotting code could be written and debugged
before any Aspen licence time was spent. It is explicitly not a validated process model, and
no number produced by it appears in the results below.

`tests/` contains 23 `pytest` tests covering the mock backend, the economics correlations,
DOE constraint repair, and the two surrogate guards. All 23 pass.

---

## 4. Results and discussion

### 4.1 Campaign summary

| | cases | converged | rate |
|---|---|---|---|
| Global LHS sweep | 2,000 | 1,965 | 98.2% |
| Local infill | 300 | 294 | 98.0% |
| **Total** | **2,300** | **2,259** | **98.2%** |

The 41 failures were predominantly mass-balance rejections, with closure errors of +6.1%,
+33.1%, +48.2% and +63.5%. That is the closure guard of section 3.3 doing its job: these
cases converged as far as Aspen was concerned.

The converged purity distribution is strongly bimodal, which is the empirical basis for the
feasibility label of section 3.6:

| purity band | 0.0-0.1 | 0.1-0.5 | 0.5-0.7 | 0.7-0.8 | 0.8-0.9 | 0.9-1.0 |
|---|---|---|---|---|---|---|
| cases | 272 | 17 | 82 | 445 | 663 | 486 |

### 4.2 Surrogate accuracy

Trained on 2,259 converged cases, 1,807 per regressor after the hold-out split:

| Target | R2 hold-out | R2 5-fold CV | MAE |
|---|---|---|---|
| Feasibility classifier | ROC-AUC 0.976 | | accuracy 0.974 |
| `ms_mass_purity` | 0.849 | 0.856 +/- 0.025 | 0.062 |
| `ms_purity` | 0.832 | 0.846 +/- 0.026 | 0.060 |
| `conversion` | 0.861 | 0.872 +/- 0.023 | 0.062 |
| `rd_reb_duty` | 0.993 | 0.983 +/- 0.007 | 37,288 cal/s |
| `tac` | 0.990 | 0.991 +/- 0.001 | $0.62 M |

Hold-out and cross-validated scores agree closely, so there is no evident overfitting in the
conventional sense. Duty and TAC are predicted well. The purity and conversion models are
noticeably weaker, which turns out to matter a great deal.

![parity, MS mass purity](results/figures/parity_ms_mass_purity.png)

### 4.3 Sensitivity analysis

SHAP attribution over an 800-case sample, mean absolute value:

| Response | 1st driver | 2nd driver | 3rd driver |
|---|---|---|---|
| `ms_mass_purity` | `reac_end` 0.164 | `feed_sa_stage` 0.145 | `meoh_sa_ratio` 0.050 |
| `conversion` | `reac_end` 0.177 | `feed_sa_stage` 0.165 | |
| `rd_reb_duty` | `reflux_ratio` 391,336 | `distillate_rate` 213,028 | |
| `tac` | `meoh_sa_ratio` 7.26e6 | `reflux_ratio` 1.07e6 | |

This is the quantitative result that justified changing the optimization objectives (section
3.8). It also has a direct design reading: product quality is controlled by the geometry of
the reaction zone, while energy consumption is controlled by the operating policy. The two
are largely separable, which is precisely what makes a trade-off front meaningful rather
than degenerate.

![SHAP, MS mass purity](results/figures/shap_ms_mass_purity.png)

### 4.4 Round 1: the surrogate optimum fails rigorous validation

NSGA-II on the round-1 surrogate produced a 120-point front with novelty 1.19-1.54 against a
limit of 3.0, predicting purity 0.937-0.999 and duty 101,746-137,490 cal/s, a monotone
trade-off in which 6 percentage points of purity cost 35% more reboiler duty.

Ten spread points were re-simulated in Aspen. All ten converged with mass closure better
than 0.0001%, so the simulations themselves are sound.

| Target | Surrogate | Rigorous | Relative error |
|---|---|---|---|
| `ms_mass_purity` | 0.973 | 0.799 | **21.8%** |
| `rd_reb_duty` | 119,745 | 179,779 | **33.5%** |
| `conversion` | 0.939 | 0.869 | 8.3% |
| `tac` | $519.2 M | $519.3 M | 0.03% |

This is a negative result and it is the most informative finding in the study. Rigorous
purity for all ten points lies between 0.755 and 0.829, so the predicted spread of
0.937-0.999 does not exist, and rigorous purity does not even increase along the predicted
front. Duty is underestimated by 50-70% throughout.

The interpretation is that a surrogate with 0.85 hold-out R2 is accurate on average over the
DOE and inaccurate exactly where the optimizer chose to stand, which is by construction a
sparse corner of it. For optimization purposes a random-split R2 measures the wrong thing.
The honest accuracy metric for an optimization surrogate is the rigorous error at the
proposed optimum, and here it is 22% and 34%.

Note that TAC was predicted to 0.03%. A surrogate can be nearly exact on one response and
badly wrong on another in the same design region, which is a further argument against
reporting a single aggregate accuracy figure.

### 4.5 Round 2: infill halves the purity error but does not close the gap

The 300 infill cases immediately contradicted the round-1 front:

| | purity min / median / max | duty min (cal/s) |
|---|---|---|
| Global sweep | 0.000 / 0.825 / 0.999 | 101,746 |
| Infill region | 0.696 / 0.889 / 0.956 | 165,021 |

Nothing in that region reaches 0.99 purity, and nothing runs below 165,021 cal/s. The
round-1 claim of 0.999 purity at 101,746 cal/s was an artefact.

Retraining on all 2,300 cases and tightening the trust region to k = 5 with
`max_novelty = 1.5` collapsed the front onto a single design predicting purity 0.9986 and
duty 101,746, both of which are exactly the clipping bounds of section 3.7. Clipping
prevents nonsense but creates a plateau, and an optimizer will find a plateau. That design's
eight nearest real neighbours have duties between 169,793 and 754,594, so the lowest is 1.7
times the claim.

Six points re-simulated in Aspen, all converged:

| Target | Surrogate | Rigorous | Round 2 error | Round 1 error |
|---|---|---|---|---|
| `ms_mass_purity` | 0.9986 | 0.9235 | **8.1%** | 21.8% |
| `rd_reb_duty` | 101,746 | 216,100 | **52.9%** | 33.5% |
| `conversion` | 1.000 | 0.9296 | 7.6% | 8.3% |

Purity error more than halved and the design is genuinely better in absolute terms, 0.9235
rigorous against 0.799 in round 1. Duty error worsened, because the duty prediction had
pinned itself to the clipping floor.

**Why the gap does not close.** With 2,300 points in a ten-dimensional box, the median
distance to a point's five nearest neighbours is 1.5 standard deviations, recorded in
`models/metrics.json` as `median_knn_distance`. There is no dense neighbourhood anywhere in
this design space. A density-based trust region therefore cannot distinguish interpolation
from extrapolation, because by this measure every point is an extrapolation. This is a
consequence of dimensionality, not of model capacity or hyperparameter choice, and closing
it by sampling alone would require orders of magnitude more than 2,300 rigorous cases.

I had predicted before running the infill that it would close most of the gap, on the
reasoning that the error was sparsity rather than capacity. The sparsity diagnosis was
correct; the conclusion that more local data would fix it was not.

### 4.6 The delivered Pareto front

Given sections 4.4 and 4.5, presenting a surrogate front as a set of recommended designs
would be indefensible. The deliverable is instead the non-dominated set over all 2,259
converged rigorous cases filtered to purity >= 0.80: 31 designs, zero model error by
construction.

![Rigorous Pareto front](results/figures/pareto_rigorous.png)

| | |
|---|---|
| Purity range | 0.816 to 0.999 |
| Duty range | 165,021 to 3,489,606 cal/s |
| Points from the infill round | 21 of 31 |
| Points from the global sweep | 8 of 31 |
| Points from surrogate-screened validation | 2 of 31 |

Selected points across the front:

| MS mass purity | RD reboiler duty (cal/s) | Conversion | Stages | Reactive zone | SA feed | RR | D (kmol/h) | Source |
|---|---|---|---|---|---|---|---|---|
| 0.816 | 165,021 | 0.916 | 41 | 3-34 | 23 | 0.50 | 61.5 | infill |
| 0.889 | 194,700 | 0.970 | 36 | 3-28 | 18 | 0.50 | 60.0 | infill |
| 0.921 | 210,600 | 0.950 | 40 | 4-32 | 21 | 0.50 | 60.0 | infill |
| 0.922 | 211,400 | | 20 | 7-19 | 17 | 0.50 | 60.1 | surrogate |
| 0.923 | 212,900 | | 20 | 7-19 | 17 | 0.50 | 60.1 | surrogate |
| 0.956 | 264,800 | 0.968 | 39 | 3-29 | 19 | 0.50 | 69.3 | infill |
| 0.988 | 481,100 | 0.990 | 26 | 7-24 | 13 | 0.87 | 88.3 | sweep |
| 0.999 | 3,489,606 | 0.999 | 28 | 5-27 | 18 | 7.87 | 115.4 | sweep |

Three observations follow.

**The trade-off is extremely steep at the top.** Moving from 0.956 to 0.999 purity raises
the reboiler duty from 264,796 to 3,489,606 cal/s, a 13-fold energy penalty for the final
four percentage points. This is an energy statement only. Section 4.9 shows that in money
terms the extra steam is small, because utilities are about 1% of total annual cost.

**There is a clear energy knee near 0.92 purity at approximately 211,000 cal/s.** Below it,
purity costs little extra steam; above it, each point costs progressively more steam. It is
the right operating point only if energy is the sole concern. It is not the economic
optimum, and section 4.9 explains why.

**The infill round supplies two thirds of the front**, and all of the segment between 0.82
and 0.956 purity. The global LHS had never sampled there. This is a methodological result in
its own right: space-filling designs are poorly suited to locating optima in ten dimensions,
and a two-stage global-then-local strategy found designs the global stage could not.

**Two of the three designs at the knee came from surrogate screening.** Despite failing as
an oracle, the surrogate successfully directed rigorous simulation effort to a region
containing Pareto-optimal designs. That is the role it is suited to, and it is the role it
performed.

### 4.7 Structural reading of the front

Every infill-derived point on the front sits at `reflux_ratio` = 0.5 and `distillate_rate`
of about 60 kmol/h, both at their lower bounds, with `pressure` = 1.0 bar. This is
consistent with the SHAP result. Duty is driven by reflux and distillate, so the
energy-efficient end of the front drives both to the minimum the design space allows and
recovers purity through reaction-zone geometry instead.

The implication is that the minimum duty reported here is set by where the box was drawn,
not by the process. A lower bound on reflux below 0.5 might yield better designs.
Establishing that requires a new sweep, because the trust region correctly refuses to
extrapolate past the sampled range.

### 4.8 Economics

Best converged case, MS mass fraction 0.9986:

| | |
|---|---|
| Capital | $35.5 M |
| Annualised capital | $11.8 M/yr |
| Utilities | $7.4 M/yr |
| Raw materials | $498 M/yr |
| Revenue | $666 M/yr |
| Gross profit | $148 M/yr |

Across all 1,965 converged sweep cases gross profit ranges from -$549 M to +$155 M, with
1,620 positive. Raw materials dominate every other term by an order of magnitude, which is
the honest economic shape of this process. The optimization problem is really about
salicylic acid conversion, and column design matters mainly through how much acid it wastes.
This is consistent with the 0.9993 correlation between gross profit and conversion reported
in section 3.8, and it is why TAC was unsuitable as an optimization objective.

### 4.9 Economic optimum and purity specifications

The Pareto front answers the question "what is the least steam needed for each purity?". A
customer specification asks a different question: "what is the cheapest way to deliver at
least X purity?". To answer it, `scripts/20_purity_spec.py` reads all 2,259 converged cases
in `data/raw/runs_enriched.csv`, computes the cost per kilogram of methyl salicylate
(TAC divided by annual product mass, at 152.15 kg/kmol and 8,766 h/yr), and picks the
cheapest case that meets each specification.

Correlation with cost per kilogram, over the 1,413 cases at or above 0.80 purity:
conversion -0.911, purity -0.455, reboiler duty -0.025. Utilities run between $3.8M and
$8.9M per year while TAC runs between $510M and $538M, so steam is about 1% of the bill.
Cost is driven by how much salicylic acid is converted, and the designs that convert more
acid are also the designs that reach higher purity.

| Purity band | Cases | Best $/kg | Median $/kg | Best gross profit ($M/yr) | Min duty (cal/s) |
|---|---|---|---|---|---|
| 0.80-0.85 | 387 | 3.964 | 4.056 | 138.2 | 165,021 |
| 0.85-0.90 | 436 | 3.911 | 4.031 | 145.3 | 186,909 |
| 0.90-0.92 | 210 | 3.908 | 4.010 | 145.6 | 201,090 |
| 0.92-0.95 | 234 | 3.889 | 3.986 | 148.2 | 210,617 |
| 0.95-0.97 | 101 | 3.869 | 3.963 | 150.9 | 232,983 |
| 0.97-0.99 | 35 | 3.848 | 3.901 | 153.7 | 370,382 |
| 0.99-1.00 | 10 | 3.840 | 3.865 | 154.7 | 532,948 |

Both the best and the median cost per kilogram fall monotonically with purity. For a
specification of at least 0.95 purity, 146 cases qualify, and the three natural choices
differ:

| Choice | Case | Purity | Duty (cal/s) | $/kg | Gross profit ($M/yr) |
|---|---|---|---|---|---|
| Minimum cost per kg (also maximum profit) | 1130 | 0.9961 | 661,200 | 3.840 | 154.7 |
| Minimum TAC | 306 | 0.9847 | 562,782 | 3.893 | 145.2 |
| Minimum duty | 100100 | 0.9501 | 233,000 | 4.003 | 127.6 |

Case 1130 (29 stages, reflux ratio 0.98, distillate 109.8 kmol/h, MeOH/SA ratio 1.02,
3.14 bar, holdup 2.72) is also the cheapest design for the 0.97 and 0.99 specifications.
Choosing it over the minimum-duty design costs about 430,000 cal/s more steam and earns about
$27M per year more gross profit. For comparison, a design at the 0.92 energy knee
(purity 0.9171, 205,425 cal/s) costs $4.04/kg and earns $122M per year.

One check matters here. 178 converged cases reach complete conversion, and a reader could
suspect they distort the result. Removing them leaves the picture unchanged: cost per kg
still falls in every band, and the cheapest design meeting 0.95 becomes case 38 (purity
0.9917, conversion 0.997, $3.855/kg).

Two caveats bound this conclusion. It holds because raw materials dominate cost, and it
uses one flat product price of $5/kg; a market that pays no premium for purity, or much
cheaper acid, would change the balance. And it is a selection from simulated cases, so the
chosen design is a rigorous Aspen result, not a surrogate prediction. The practical rule for
a customer specification is therefore: filter rigorous cases by the specification, rank by
cost per kilogram, and re-simulate the winner with a small safety margin before committing.

---

## 5. Conclusions

1. **The original flowsheet was not physically buildable, and correcting it reduced the
   headline purity from 0.9476 to 0.8601 by mass.** A single correction, removing catalyst
   from the total condenser and the kettle reboiler, accounts for 15 of the 16 points lost.
   Any optimization performed on the uncorrected model would have been optimizing a fiction.

2. **Rigorous automation of Aspen Plus is feasible and its failure modes are silent.** 2,300
   cases ran at a 98.2% convergence rate, but four separate defects were found beforehand
   that would each have corrupted the entire dataset while Aspen reported success. Verifying
   variable paths before a sweep, and gating feasibility on a measured mass balance rather
   than a vendor status flag, were both essential.

3. **Conventional surrogate accuracy metrics are misleading for optimization.** Models with
   0.85-0.99 hold-out R2, confirmed by cross-validation, produced optima that were 22% and
   33% wrong on rigorous re-simulation. The honest metric is the rigorous error at the
   proposed optimum, and it must be measured rather than assumed.

4. **The limitation is dimensional.** With 2,300 points in ten dimensions the median
   5-nearest-neighbour distance is 1.5 standard deviations, so no density-based trust region
   can separate interpolation from guessing. Local infill halved the purity error, from 22%
   to 8%, and found a genuinely better design, but could not close the gap.

5. **The defensible deliverable is a front computed from rigorous results only.** 31
   non-dominated designs spanning 0.816 to 0.999 purity, with an energy knee near 0.92
   purity at approximately 211,000 cal/s, and a 13-fold energy penalty for the last four
   percentage points of purity.

6. **The surrogate's correct role is screening, and in that role it worked.** Two of the
   three designs at the knee of the delivered front were located by surrogate-guided search,
   and the infill round it motivated supplied two thirds of the entire front.

7. **The energy knee is not the economic optimum.** Because raw materials dominate cost and
   higher purity comes with higher conversion, cost per kilogram falls as purity rises. The
   cheapest design that meets a 95% specification is a 99.6% design at $3.84/kg, against
   $4.00/kg for the minimum-energy design that just meets 95%. Energy-only fronts should not
   be read as operating recommendations without this economic check.

The broader methodological conclusion is that a surrogate-based optimization study is only
as credible as its rigorous validation step. Had this work stopped at the round-1 Pareto
front, it would have reported a set of designs achieving 0.999 purity at 101,746 cal/s.
Those designs do not exist.

---

## 6. Limitations

- **The separators are costed analytically, not simulated.** `SEP` and `SEP2` remain Aspen
  `Sep` blocks with no stages, energy or capital. Replacing them with real RadFrac columns
  requires creating blocks, which the COM variable tree refuses: `Elements.Add` rejects every
  documented signature (`scripts/14_test_block_creation.py`). This requires the Aspen GUI. It
  is the single largest remaining distortion, and it flatters the closed-loop economics
  specifically.
- **Plant scale is a basis decision, not a result.** At 100 kmol/h of SA the plant produces
  roughly 116,000 t/yr of MS, against a global pharmaceutical-grade market on the order of
  40,000 t/yr. Rescaling requires a decision about what plant is being claimed, followed by a
  DOE regeneration.
- **Four of ten variables sit on their lower bounds** on the energy-efficient end of the
  front. The reported minimum duty is bounded by the design space, not by the process.
- **The kinetics are assumed transferable.** The rate constants were presumably fitted to a
  homogeneous H2SO4-catalysed system and are reused here for a solid-acid interpretation. The
  sweep is internally consistent and relative comparisons are sound, but absolute conversions
  would need resin kinetics from the literature.
- **No tray sizing or hydraulics.** Diameters are shortcut estimates from vapour load.
  Flooding and weeping are not checked.
- **Side reactions are absent**, namely decarboxylation, methanol dehydration to DME and ring
  sulfonation, as are catalyst neutralisation, wastewater treatment and product finishing.
  The measured RD bottoms temperature of 128.9 degC justifies neglecting decarboxylation in
  the reactive column specifically.
- **Product is not sale-grade.** 12.7 kmol/h of salicylic acid leaves with the product at the
  corrected base case.
- **Claims about relative performance across the design space are sound**, because every case
  carries identical distortions. Claims about absolute economics inherit all of the above.

---

## 7. Reproduction

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
pytest tests/          # 23 tests, no Aspen required
```

The pipeline runs end to end without Aspen against the mock backend:

```bash
python scripts/01_generate_doe.py --n 600 --out data/doe/samples.csv
python scripts/02_run_cases.py  --backend mock --samples data/doe/samples.csv --out data/raw/runs.csv
python scripts/03_train_models.py --runs data/raw/runs.csv --out models/
python scripts/04_optimize.py   --models models/ --out results/pareto.csv
```

With Aspen Plus V14, verify the variable paths first:

```bash
python scripts/00_probe_variables.py --flowsheet config/flowsheet_closed.yaml
python scripts/06_basecase_report.py --flowsheet config/flowsheet_closed.yaml
```

Then the full campaign. All intermediate CSVs are committed, so any later step can be run
directly:

```bash
python scripts/01_generate_doe.py --n 2000 --out data/doe/sweep2000.csv
python scripts/02_run_cases.py --backend aspen --flowsheet config/flowsheet_closed.yaml \
    --samples data/doe/sweep2000.csv --out data/raw/runs_aspen.csv --checkpoint-every 10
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
python scripts/20_purity_spec.py --specs 0.95 0.97 0.99
```

Runtime is roughly 4 s per converged case, more in the hard corners. The 2,000-case sweep
took about 7 hours and the 300-case infill about 45 minutes.

Scripts `07` through `17` are diagnostic and repair tools, each written to answer one
question: binary parameters, convergence, duty units, catalyst concentration, block
creation, separator idealisation. They are retained because they constitute the record of
how the model was checked.

---

## 8. Repository layout

```
config/           design space, flowsheet variable maps, economic basis
src/mesa_ml/
  aspen.py        Aspen Plus COM backend, crash recovery, mass-balance closure
  mock_backend.py reduced stand-in for Aspen, development only
  doe.py          design space, Latin Hypercube sampling, constraint repair
  runner.py       checkpointed batch execution
  economics.py    Guthrie capital correlations, utilities, TAC, auxiliaries
  models.py       feasibility classifier, regressors, trust region, SHAP
  optimize.py     NSGA-II problem definition and front extraction
  plots.py        parity, Pareto, SHAP and feasibility figures
scripts/          00-06 pipeline, 07-17 diagnostics, 18-20 infill, final front, purity spec
data/doe/         sampled designs (committed)
data/raw/         Aspen results (committed, expensive to regenerate)
models/           trained surrogates (binaries gitignored, metrics committed)
results/          Pareto fronts, validation tables, figures
docs/             audit, base case, realism fixes, sweep readiness, optimisation
tests/            23 pytest tests
```

## 9. Supporting documentation

| Document | Contents |
|---|---|
| `docs/SIMULATION_AUDIT.md` | Physical validity audit of the supplied model, prioritised, with measured outcomes |
| `docs/BASECASE.md` | Identification of the closed-loop archive, topology, specifications, feeds |
| `docs/BASECASE_RESULTS.md` | Measured base-case results and the resolution of the "95% purity" claim |
| `docs/REALISM_FIXES.md` | The six corrections, each measured, plus the economics round |
| `docs/SWEEP_READINESS.md` | Four silent defects found before the sweep and their fixes |
| `docs/OPTIMISATION.md` | Full optimization record, both rounds, including the negative results |
| `docs/ASPEN_AUTOMATION.md` | COM reference, verified variable paths, stability over long sweeps |

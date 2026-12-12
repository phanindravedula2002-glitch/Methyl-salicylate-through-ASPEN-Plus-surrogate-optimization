# Surrogate-Based Optimization of Reactive Distillation for Methyl Salicylate

Machine-learning-assisted design optimization of a reactive distillation (RD) process for
methyl salicylate (MS) synthesis, built on top of a rigorous Aspen Plus V14 flowsheet.

The Aspen model answers *"what does this design do?"* for one point at a time. This repo
wraps it in an automated design-of-experiments loop, fits surrogate models to the result,
and runs multi-objective optimization on the surrogate — turning a two-case comparison
into a Pareto front over the whole design space.

The honest short version of the result: **the surrogate works as a screening tool and
fails as an oracle.** Every design reported here was re-simulated rigorously, and the
delivered Pareto front contains only real Aspen solutions. See
[docs/OPTIMISATION.md](docs/OPTIMISATION.md) for the evidence, and section 7 below.

---

## 1. Process background

Esterification of salicylic acid with methanol, carried out in a reactive distillation
column:

```
SA + MeOH  <-->  MS + H2O
```

Kinetics as implemented in the Aspen `R-1` reaction set (REAC-DIST, power-law):

| Reaction | Direction | Pre-exponential | Activation energy | Rate basis |
|---|---|---|---|---|
| 1 | Forward (esterification) | 1.28e16 | 135 | first order in MeOH and SA |
| 2 | Reverse (hydrolysis) | 1.25e9 | 95.09 | first order in MS and H2O |

Property method: **UNIQUAC**. Components: MEOH, SA, MS, WATER, SULFU-01.

### Base-case flowsheet (as built in Aspen)

| Block | Type | Key specification |
|---|---|---|
| `COL-RD` | RadFrac | 36 stages, reactive zone 2–35 (see below), liquid holdup 2 kmol/stage, total condenser, 2 bar + 0.0068 bar/stage, RR = 2.2, D = 90 kmol/h |
| `COL2` | RadFrac | 15 stages, feed stage 12, 2 bar, RR = 0.36, D:F = 0.228 |
| `COL4` | RadFrac | 12 stages, feed stage 10, 1 bar, RR = 3.0, D:F = 0.94 |
| `SEP`, `SEP2` | Sep2 | component splits (99% MeOH to top in SEP2) |
| `COOLER` | Heater | 152 degC, 2 bar |
| `PUMP1` | Pump | to 1 bar |

Feeds in the closed loop (`Paaji.apwz`): fresh MeOH 100 kmol/h (+ 0.05 kmol/h H2SO4)
and SA 100 kmol/h, both at 63 degC / 2 bar, at stages 36 and 35. Two recycles also
return to `COL-RD` — `PMP2` (COL4 bottoms, heavy) at stage 35 and `SEPT-C` (cooled
light ends) at stage 36 — which is why fresh methanol here is 100 rather than the
110 kmol/h of the once-through variants.

**The product stream is `COL4T`**, priced at 5.0 in the costing scenario. `COL4B` is
recycled, not sold.

### Six corrections to the shipped model

The flowsheet as received was not buildable. `docs/REALISM_FIXES.md` records each change
and its measured cost; the headline is that MS mass purity at the base case falls from
the shipped **0.9476 to 0.8601** once the model is made physical:

1. Reactive zone clamped to stages 2..n-1 — the shipped model put catalyst on the total
   condenser and in the kettle reboiler, where no catalyst can sit. Worth 0.15 purity.
2. Stage pressure drop of 0.0068 bar/stage added; feed and pump pressures then have to be
   computed per case, since both top pressure and stage count are swept.
3. H2SO4 removed from the methanol feed. Measured liquid-phase mole fraction of
   SULFU-01 across the reactive zone is ~0 — it drains to the bottom and never catalyses
   anything. The physical reading is a solid acid catalyst on the trays, with Aspen's
   liquid holdup as the loading.
4. SA fed molten at 165 degC. Salicylic acid melts at 158.6 degC; feeding it at 63 degC
   as a liquid is not a feed anyone can pump. The melter is costed.
5. COL4 under vacuum at 0.1 bar — at 1 bar its bottoms sit at 254.8 degC and methyl
   salicylate decarboxylates.
6. Separators de-idealised: the shipped `Sep` blocks removed 100% of the water for free.

Stream prices carried in the Aspen costing scenario: MeOH 0.5, SA 4.0, MS product 5.0
(currency units per the `InvestmentAnalysis.xlsm` basis). These are used directly by
`mesa_ml.economics` so the ML objective matches the original techno-economic analysis.

---

## 2. What this repo does

```
          config/*.yaml
                |
                v
  [doe.py]  Latin Hypercube over 9 design variables
                |
                v
  [runner.py] -> [aspen.py] --COM--> Aspen Plus   (or mock_backend.py for dry runs)
                |
                v        checkpointed CSV, convergence flags retained
          data/raw/runs.csv
                |
                v
  [models.py]  regressors (purity, conversion, duties, TAC)
               + feasibility classifier (will this converge?)
                |
                v
  [optimize.py] NSGA-II on the surrogate, constrained to predicted-feasible space
                |
                v
  [05_validate.py] Pareto points replayed in rigorous Aspen -> surrogate error report
```

The feasibility classifier matters more than it looks. Closed-loop RD flowsheets fail to
converge over large parts of the design space; a classifier that predicts failure before
spending a simulation is what makes the search tractable.

---

## 3. Design variables

Ranges are set in `config/design_space.yaml` and can be edited without touching code.

| # | Variable | Type | Default range | Aspen target |
|---|---|---|---|---|
| 1 | RD total stages | int | 20 – 50 | `COL-RD` NSTAGE |
| 2 | Reactive-zone top stage | int | 2 – 10 | `COL-RD` REAC-STAGE1 |
| 3 | Reactive-zone bottom stage | int | fraction of NSTAGE | `COL-RD` REAC-STAGE2 |
| 4 | MeOH feed stage | int | fraction of NSTAGE | `COL-RD` FEED-STAGE MEOH |
| 5 | SA feed stage | int | fraction of NSTAGE | `COL-RD` FEED-STAGE SA |
| 6 | RD reflux ratio | float | 0.5 – 8.0 | `COL-RD` BASIS-RR |
| 7 | RD distillate rate | float | 60 – 130 kmol/h | `COL-RD` BASIS-D |
| 8 | Fresh MeOH : SA molar feed ratio | float | 0.9 – 2.5 | `MEOH` TOTFLOW |
| 9 | RD pressure | float | 1.0 – 4.0 bar | `COL-RD` PRES1 |
| 10 | Liquid holdup per reactive stage | float | 0.5 – 6.0 kmol | `COL-RD` LHLDP |

## 4. Objectives and responses

Recorded for every run: MS purity (mole and mass), SA conversion, RD reboiler and
condenser duty, downstream column duties, total annualized cost, a convergence status
flag, any Aspen error text, and a **mass-balance closure check** — a case that converges
but does not conserve mass is rejected.

Optimization objectives: **maximize MS mass purity**, **minimize RD reboiler duty**.

This is not the obvious pair, and the reason is measured rather than assumed. TAC
correlates 0.966 with the methanol/SA feed ratio and only 0.05 with reboiler duty: raw
materials are an order of magnitude larger than every other cost term, so TAC mostly
restates how much methanol was bought, which the column geometry cannot influence. Gross
profit correlates 0.9993 with conversion. Paired with purity, TAC gives a front along a
single axis. Reboiler duty is what the column actually controls. TAC and the rest are
still predicted and carried on the front as reported columns.

Duties are in **cal/s** — verified against the live model, not assumed
(`scripts/16_check_duty_units.py`). 1 cal/s = 4.184e-3 kW.

---

## 5. Quick start

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
pytest tests/          # 23 tests, no Aspen needed
```

The pipeline runs end to end without Aspen against the mock backend, so it can be
developed and tested before burning simulation time:

```bash
python scripts/01_generate_doe.py --n 600 --out data/doe/samples.csv
python scripts/02_run_cases.py  --backend mock --samples data/doe/samples.csv --out data/raw/runs.csv
python scripts/03_train_models.py --runs data/raw/runs.csv --out models/
python scripts/04_optimize.py   --models models/ --out results/pareto.csv
```

### Reproducing the real result

With Aspen Plus V14 installed. Confirm every variable path resolves first — this takes
seconds and saves a sweep:

```bash
python scripts/00_probe_variables.py --flowsheet config/flowsheet_closed.yaml
python scripts/06_basecase_report.py --flowsheet config/flowsheet_closed.yaml
```

Then the sweep, the infill round, and the fronts. The committed CSVs let you skip
straight to any later step:

```bash
python scripts/01_generate_doe.py --n 2000 --out data/doe/sweep2000.csv
python scripts/02_run_cases.py --backend aspen --flowsheet config/flowsheet_closed.yaml \
    --samples data/doe/sweep2000.csv --out data/raw/runs_aspen.csv --checkpoint-every 10
python scripts/03_train_models.py --runs data/raw/runs_aspen.csv --out models/
python scripts/04_optimize.py --out results/pareto.csv
python scripts/05_validate.py --backend aspen --pareto results/pareto.csv --n 10

python scripts/18_infill_doe.py --n 300                 # resample around the front
python scripts/02_run_cases.py --backend aspen --flowsheet config/flowsheet_closed.yaml \
    --samples data/doe/infill.csv --out data/raw/runs_infill.csv --checkpoint-every 10
python scripts/03_train_models.py --runs data/raw/runs_aspen.csv data/raw/runs_infill.csv --out models/
python scripts/04_optimize.py --max-novelty 1.5 --out results/pareto_round2.csv
python scripts/05_validate.py --backend aspen --pareto results/pareto_round2.csv --n 6 \
    --out results/validation_round2.csv

python scripts/19_rigorous_front.py                     # the deliverable front
```

Budget roughly 4 s per converged case, more for the hard corners: the 2,000-case sweep
took about 7 hours, the 300-case infill 45 minutes.

Scripts `07`–`17` are diagnostic and repair tools, each written for one question —
binary parameters, convergence, duty units, catalyst concentration, separator
idealisation. They are kept because they document how the model was checked.

---

## 6. Repository layout

```
config/           design space, flowsheet variable maps, economics basis
src/mesa_ml/      library code (aspen COM, DOE, models, optimizer, economics, plots)
scripts/          numbered pipeline entry points, plus 07-17 diagnostics
data/doe/         the sampled designs (committed, so runs are reproducible)
data/raw/         Aspen results (committed -- expensive to regenerate)
models/           trained surrogates (binaries gitignored; metrics.json committed)
results/          Pareto fronts, validation tables, figures
docs/             base case, realism fixes, optimisation write-up, Aspen path reference
tests/            23 tests: mock backend, economics, DOE, surrogate guards
```

---

## 7. Results

2,000 LHS cases + 300 infill cases, 2,259 converged (98.2%), every one mass-balance
checked.

**Surrogate accuracy** (hold-out, 5-fold CV in agreement):

| target | R2 | MAE |
|---|---|---|
| feasibility classifier | ROC-AUC 0.976 | accuracy 0.974 |
| MS mass purity | 0.849 | 0.062 |
| SA conversion | 0.861 | 0.062 |
| RD reboiler duty | 0.993 | 37,288 cal/s |
| TAC | 0.990 | $0.57 M |

Feasibility is labelled **converged AND purity >= 0.1**, not "Aspen converged". Only 41
of 2,300 cases failed to converge, so a convergence classifier scores 98% by always
answering yes. The purity histogram is bimodal with an empty gap — 272 cases below 0.1,
then 17 across the whole 0.1-0.5 range — so the cut is a real feature of the process,
not a specification someone picked.

**Surrogate optimum vs. rigorous simulation.** This is the result that matters:

| | round 1 | round 2 (after infill) |
|---|---|---|
| MS mass purity error | 21.8% | 8.1% |
| RD reboiler duty error | 33.5% | 52.9% |
| rigorous purity achieved | 0.799 | 0.924 |

Infill more than halved the purity error and found a genuinely better design, but the
gap does not close. With 2,300 points in a 10-dimensional box the median distance to a
point's five nearest neighbours is 1.5 standard deviations: there is no dense
neighbourhood anywhere, so no density-based trust region can separate interpolation from
guessing. That is dimensional, not a tuning problem.

**The delivered front is therefore computed from rigorous results only**
(`scripts/19_rigorous_front.py`): the non-dominated set over all 2,300 converged Aspen
cases, 31 points, zero model error by construction.

![rigorous Pareto front](results/figures/pareto_rigorous.png)

| | |
|---|---|
| purity range | 0.816 -> 0.999 |
| duty range | 165,021 -> 3,489,606 cal/s |
| points contributed by the infill round | 21 of 31 |
| points contributed by surrogate screening | 2 of 31 |

The trade-off is steep at the top: 0.956 purity costs 264,796 cal/s and 0.999 costs
3,489,606 — a **13x energy penalty for the last four percentage points**. A reasonable
operating choice is the knee near 0.92 purity at ~211,000 cal/s, and two of the three
designs sitting there came from surrogate screening. That is the surrogate doing the job
it is actually good at.

---

## 8. Honest caveats

- **The mock backend is a development stand-in, not a validated process model.** Every
  number reported as a result comes from the Aspen backend.
- **Plant scale is a basis decision, not a result.** `sa_feed_rate` is 100 kmol/h, which
  is ~116,000 t/yr of MS. `config/design_space.yaml` carries the arithmetic for choosing
  another scale; it is one number plus a DOE regeneration.
- **Four of ten variables sit on their lower bounds** on the surrogate fronts — reflux
  0.5, distillate 60 kmol/h, pressure 1.0 bar, holdup near 0.5 kmol. The minimum duty
  reported is set by where the box was drawn, not by the process. Widening those bounds
  needs a new sweep.
- **The separators are costed analytically, not simulated.** `SEP` and `SEP2` are Aspen
  `Sep` blocks, which have no stages, no energy and no capital. Replacing them with real
  RadFrac columns requires creating blocks, which the COM variable tree refuses —
  `Elements.Add` rejects every documented signature. That needs the Aspen GUI.
- **No tray sizing or hydraulics.** Column diameters are shortcut estimates from vapour
  load; flooding and weeping are not checked.
- **The open-loop model carries mass-balance warnings** and is not swept. See
  `docs/BASECASE.md`.
- **Closed-loop sweeps are slower and fail more often** — two recycles must converge on
  every case. The case timeout is 600 s.

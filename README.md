# Surrogate-Based Optimization of Reactive Distillation for Methyl Salicylate

This repository takes a rigorous Aspen Plus V14 flowsheet for methyl salicylate (MS)
synthesis by reactive distillation and builds an automated design study around it:
sample the design space, run every case in Aspen, fit surrogate models to the results,
optimize on the surrogates, then re-simulate the answers rigorously.

The Aspen model tells you what one design does. On its own that gives you a handful of
hand-built cases to compare. The point of the code here is to turn that into a Pareto
front over the whole design space without hand-running thousands of simulations.

One result is worth putting up front, because it shapes how everything else should be
read. The surrogate is good enough to screen designs and not good enough to trust as an
answer. Every design quoted in this README was re-run in Aspen, and the front that gets
delivered at the end contains only real simulation results. The evidence for that is in
[docs/OPTIMISATION.md](docs/OPTIMISATION.md) and in section 7.

---

## 1. Process background

Esterification of salicylic acid with methanol, carried out inside a reactive
distillation column:

```
SA + MeOH  <-->  MS + H2O
```

Kinetics as implemented in the Aspen `R-1` reaction set (REAC-DIST, power-law):

| Reaction | Direction | Pre-exponential | Activation energy | Rate basis |
|---|---|---|---|---|
| 1 | Forward (esterification) | 1.28e16 | 135 | first order in MeOH and SA |
| 2 | Reverse (hydrolysis) | 1.25e9 | 95.09 | first order in MS and H2O |

Property method: UNIQUAC. Components: MEOH, SA, MS, WATER, SULFU-01.

### Base-case flowsheet (as built in Aspen)

| Block | Type | Key specification |
|---|---|---|
| `COL-RD` | RadFrac | 36 stages, reactive zone 2-35 (see below), liquid holdup 2 kmol/stage, total condenser, 2 bar + 0.0068 bar/stage, RR = 2.2, D = 90 kmol/h |
| `COL2` | RadFrac | 15 stages, feed stage 12, 2 bar, RR = 0.36, D:F = 0.228 |
| `COL4` | RadFrac | 12 stages, feed stage 10, 1 bar, RR = 3.0, D:F = 0.94 |
| `SEP`, `SEP2` | Sep2 | component splits (99% MeOH to top in SEP2) |
| `COOLER` | Heater | 152 degC, 2 bar |
| `PUMP1` | Pump | to 1 bar |

In the closed loop (`Paaji.apwz`) the fresh feeds are MeOH 100 kmol/h (plus 0.05 kmol/h
H2SO4) and SA 100 kmol/h, both at 63 degC and 2 bar, entering at stages 36 and 35. Two
recycles also come back into `COL-RD`: `PMP2` carries the COL4 bottoms to stage 35, and
`SEPT-C` brings the cooled light ends to stage 36. That is why fresh methanol is 100
kmol/h here rather than the 110 kmol/h used in the once-through variants.

The product stream is `COL4T`, priced at 5.0 in the costing scenario. `COL4B` goes back
round the loop and is not sold.

### Six corrections to the shipped model

The flowsheet as I received it was not buildable. `docs/REALISM_FIXES.md` records each
change and what it cost. The short version is that MS mass purity at the base case drops
from the shipped 0.9476 to 0.8601 once the model is made physical.

1. Reactive zone clamped to stages 2..n-1. The shipped model put catalyst on the total
   condenser and in the kettle reboiler, where no catalyst can sit. Worth 0.15 purity.
2. Stage pressure drop of 0.0068 bar/stage added. Feed and pump pressures then have to
   be computed per case, since both the top pressure and the stage count are swept.
3. H2SO4 removed from the methanol feed. The measured liquid-phase mole fraction of
   SULFU-01 across the reactive zone is about zero. It drains to the bottom and never
   catalyses anything. The physical reading is a solid acid catalyst on the trays, with
   Aspen's liquid holdup standing in for the loading.
4. SA fed molten at 165 degC. Salicylic acid melts at 158.6 degC, so feeding it at
   63 degC as a liquid is not something anyone can pump. The melter is costed.
5. COL4 put under vacuum at 0.1 bar. At 1 bar its bottoms sit at 254.8 degC and methyl
   salicylate decarboxylates.
6. Separators de-idealised. The shipped `Sep` blocks removed 100% of the water for free.

Stream prices carried in the Aspen costing scenario are MeOH 0.5, SA 4.0 and MS product
5.0 (currency units per the `InvestmentAnalysis.xlsm` basis). `mesa_ml.economics` uses
these directly, so the ML objective sits on the same basis as the original
techno-economic analysis.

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

The feasibility classifier does more work than it looks like it does. Closed-loop RD
flowsheets fail to converge over large parts of the design space, and being able to
predict a failure before paying for the simulation is what keeps the search affordable.

---

## 3. Design variables

Ranges live in `config/design_space.yaml` and can be edited without touching code.

| # | Variable | Type | Default range | Aspen target |
|---|---|---|---|---|
| 1 | RD total stages | int | 20 - 50 | `COL-RD` NSTAGE |
| 2 | Reactive-zone top stage | int | 2 - 10 | `COL-RD` REAC-STAGE1 |
| 3 | Reactive-zone bottom stage | int | fraction of NSTAGE | `COL-RD` REAC-STAGE2 |
| 4 | MeOH feed stage | int | fraction of NSTAGE | `COL-RD` FEED-STAGE MEOH |
| 5 | SA feed stage | int | fraction of NSTAGE | `COL-RD` FEED-STAGE SA |
| 6 | RD reflux ratio | float | 0.5 - 8.0 | `COL-RD` BASIS-RR |
| 7 | RD distillate rate | float | 60 - 130 kmol/h | `COL-RD` BASIS-D |
| 8 | Fresh MeOH : SA molar feed ratio | float | 0.9 - 2.5 | `MEOH` TOTFLOW |
| 9 | RD pressure | float | 1.0 - 4.0 bar | `COL-RD` PRES1 |
| 10 | Liquid holdup per reactive stage | float | 0.5 - 6.0 kmol | `COL-RD` LHLDP |

## 4. Objectives and responses

Every run records MS purity on both a mole and a mass basis, SA conversion, the RD
reboiler and condenser duties, the downstream column duties, total annualized cost, a
convergence status flag, any Aspen error text, and a mass-balance closure check. A case
that converges but does not conserve mass gets rejected.

The optimization objectives are to maximize MS mass purity and minimize RD reboiler
duty.

That is not the obvious pair, and I did not pick it on principle. I picked it after
looking at the sweep data. TAC correlates 0.966 with the methanol/SA feed ratio and only
0.05 with reboiler duty, because raw materials are an order of magnitude larger than
every other cost term. So TAC is mostly a restatement of how much methanol was bought,
and the column geometry has very little say in that. Gross profit correlates 0.9993 with
conversion. Pairing TAC with purity gives you a front strung out along a single axis.
Reboiler duty is the thing the column actually controls. TAC and the other responses are
still predicted and carried on the front as reported columns.

Duties are in cal/s. I checked that against the live model rather than assuming it, in
`scripts/16_check_duty_units.py`. 1 cal/s = 4.184e-3 kW.

---

## 5. Quick start

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
pytest tests/          # 23 tests, no Aspen needed
```

The whole pipeline runs end to end without Aspen against the mock backend, which is how
it was developed and tested before spending any simulation time:

```bash
python scripts/01_generate_doe.py --n 600 --out data/doe/samples.csv
python scripts/02_run_cases.py  --backend mock --samples data/doe/samples.csv --out data/raw/runs.csv
python scripts/03_train_models.py --runs data/raw/runs.csv --out models/
python scripts/04_optimize.py   --models models/ --out results/pareto.csv
```

### Reproducing the real result

You need Aspen Plus V14. Confirm every variable path resolves first. It takes seconds
and it can save you a whole sweep:

```bash
python scripts/00_probe_variables.py --flowsheet config/flowsheet_closed.yaml
python scripts/06_basecase_report.py --flowsheet config/flowsheet_closed.yaml
```

Then the sweep, the infill round and the fronts. The CSVs are committed, so you can skip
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

Budget roughly 4 s per converged case and more for the hard corners. The 2,000-case
sweep took about 7 hours and the 300-case infill took 45 minutes.

Scripts `07` to `17` are diagnostic and repair tools. Each one was written to answer a
single question: binary parameters, convergence, duty units, catalyst concentration,
separator idealisation. They are kept in the repo because they are the record of how the
model was checked.

---

## 6. Repository layout

```
config/           design space, flowsheet variable maps, economics basis
src/mesa_ml/      library code (aspen COM, DOE, models, optimizer, economics, plots)
scripts/          numbered pipeline entry points, plus 07-17 diagnostics
data/doe/         the sampled designs (committed, so runs are reproducible)
data/raw/         Aspen results (committed, expensive to regenerate)
models/           trained surrogates (binaries gitignored; metrics.json committed)
results/          Pareto fronts, validation tables, figures
docs/             base case, realism fixes, optimisation write-up, Aspen path reference
tests/            23 tests: mock backend, economics, DOE, surrogate guards
```

---

## 7. Results

2,000 LHS cases plus 300 infill cases, of which 2,259 converged (98.2%), each one
mass-balance checked.

Surrogate accuracy on the hold-out set, with 5-fold CV in agreement:

| target | R2 | MAE |
|---|---|---|
| feasibility classifier | ROC-AUC 0.976 | accuracy 0.974 |
| MS mass purity | 0.849 | 0.062 |
| SA conversion | 0.861 | 0.062 |
| RD reboiler duty | 0.993 | 37,288 cal/s |
| TAC | 0.990 | $0.57 M |

Feasibility is labelled as converged AND purity >= 0.1, rather than just "Aspen
converged". Only 41 of the 2,300 cases failed to converge, so a convergence classifier
can score 98% by answering yes every time and learning nothing. The purity histogram is
bimodal with an empty gap in the middle: 272 cases below 0.1, then 17 cases spread over
the whole 0.1 to 0.5 range. The cut is a feature of the process, not a spec I invented.

The comparison that actually matters is the surrogate optimum against the rigorous
simulation of the same design:

| | round 1 | round 2 (after infill) |
|---|---|---|
| MS mass purity error | 21.8% | 8.1% |
| RD reboiler duty error | 33.5% | 52.9% |
| rigorous purity achieved | 0.799 | 0.924 |

Infill more than halved the purity error and found a genuinely better design, but the
gap never closes. With 2,300 points sitting in a 10-dimensional box, the median distance
to a point's five nearest neighbours is 1.5 standard deviations. There is no dense
neighbourhood anywhere in this space, so no density-based trust region can tell
interpolation apart from guessing. That is a dimensionality problem, not something more
tuning would fix.

The front that gets delivered is therefore computed from rigorous results only, in
`scripts/19_rigorous_front.py`. It is the non-dominated set over all 2,300 converged
Aspen cases: 31 points, with zero model error by construction.

![rigorous Pareto front](results/figures/pareto_rigorous.png)

| | |
|---|---|
| purity range | 0.816 -> 0.999 |
| duty range | 165,021 -> 3,489,606 cal/s |
| points contributed by the infill round | 21 of 31 |
| points contributed by surrogate screening | 2 of 31 |

The trade-off goes very steep at the top end. 0.956 purity costs 264,796 cal/s and 0.999
purity costs 3,489,606, which is a 13x energy penalty for the last four percentage
points. A sensible operating choice is the knee near 0.92 purity at around 211,000
cal/s, and two of the three designs sitting there came out of surrogate screening. That
is the surrogate doing the job it is good at.

---

## 8. Caveats

- The mock backend is a development stand-in and not a validated process model. Every
  number reported as a result came from the Aspen backend.
- Plant scale is a basis decision, not a result. `sa_feed_rate` is 100 kmol/h, which
  works out to about 116,000 t/yr of MS. `config/design_space.yaml` carries the
  arithmetic for choosing a different scale. It is one number plus a DOE regeneration.
- Four of the ten variables sit on their lower bounds on the surrogate fronts: reflux
  0.5, distillate 60 kmol/h, pressure 1.0 bar, holdup near 0.5 kmol. The minimum duty
  reported is therefore set by where I drew the box, not by the process. Widening those
  bounds needs a new sweep.
- The separators are costed analytically rather than simulated. `SEP` and `SEP2` are
  Aspen `Sep` blocks, with no stages, no energy and no capital. Replacing them with real
  RadFrac columns means creating blocks, and the COM variable tree will not do it:
  `Elements.Add` rejects every signature I tried. That needs the Aspen GUI.
- No tray sizing or hydraulics. Column diameters are shortcut estimates from the vapour
  load, and flooding and weeping are not checked.
- The open-loop model carries mass-balance warnings and is not swept. See
  `docs/BASECASE.md`.
- Closed-loop sweeps are slower and fail more often, because two recycles have to
  converge on every case. The case timeout is 600 s.

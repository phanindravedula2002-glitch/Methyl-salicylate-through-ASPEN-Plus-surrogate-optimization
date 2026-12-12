# Restoring Physical Validity to the Reactive Distillation Flowsheet: Six Corrections and Their Measured Cost

**Vedula Sairama Srinivasa Phanindra**
Supporting document to the main study. Applied 2026-12-11, on top of the
binary-parameter and convergence fixes recorded in `docs/SIMULATION_AUDIT.md`.

---

## Abstract

The Aspen Plus flowsheet supplied with the original project converged cleanly and
reported a product of 0.9476 MS by mass, but it described a process that could not be
built. Catalyst was specified on the total condenser and in the kettle reboiler, the
column was isobaric, salicylic acid was fed as a liquid 96 degC below its melting point,
the dissolved sulphuric acid catalyst was absent from the rate expression and physically
absent from the reactive stages, and the product column held its recycled acid above its
decarboxylation temperature. Six corrections were applied and each was measured
individually by re-running the base case. Product purity falls from 0.9476 to 0.8601 by
mass and overall yield from 95.3% to 87.3%. A single correction, confining the reactive
zone to the column interior, accounts for 15 of the 16 points lost. Two further errors
were found in the project's own analysis code, both of which had flattered the result: a
29% overstatement of revenue, and a separator sizing basis that charged nothing in
exactly the cases where the separators work hardest. The corrected model is the basis for
the entire optimization campaign, and none of the original Aspen files was modified.

---

## 1. Purpose

A surrogate built over a flowsheet that cannot be built is a well-executed study of a
fiction, and that is precisely the criticism such projects attract. Before any design of
experiments was run, the model had to describe a process that a plant could operate.

This document records what was changed, what each change cost in product terms, and what
remains wrong and why it was not fixed. Every number here was measured by re-running the
base case in Aspen Plus V14, not estimated.

Reproduce with:

```
python scripts/11_realism_fixes.py --flowsheet config/flowsheet_closed.yaml \
    --only zone,pressure,feedpres,catalyst,safeed
python scripts/15_col4_vacuum.py --flowsheet config/flowsheet_closed.yaml
python scripts/06_basecase_report.py --flowsheet config/flowsheet_closed.yaml
```

All six fixes live in `fixed_inputs` in `config/flowsheet_closed.yaml`, so they apply to
every swept case.

---

## 2. Method

Each fix was applied on top of the previous one and the base case re-run, so that the
individual contribution of each is visible. Applying them together would have given the
combined effect without attributing it, and if one of them had broken convergence there
would have been no way to tell which.

`scripts/11_realism_fixes.py` performs this sequence and writes nothing back to any file.
The fixes that survived the check were then promoted into the flowsheet YAML's
`fixed_inputs`, which is how the sweep picks them up. All work was carried out on an
unpacked copy of the model under TEMP.

---

## 3. Results: the corrections and their cost

| Step | MS mass frac | MS kmol/h | SA to product | RD reboiler |
|---|---|---|---|---|
| As shipped (what the original study swept) | 0.9476 | 95.34 | 4.66 | 958,908 |
| Reactive zone confined to 2..35 | 0.7956 | 81.35 | 18.65 | 909,088 |
| + 0.0068 bar/stage pressure drop | 0.8199 | 83.62 | 16.38 | 926,281 |
| + feeds and recycles repressured | 0.8199 | 83.62 | 16.38 | 926,276 |
| + dissolved H2SO4 removed | 0.8593 | 87.25 | 12.75 | 936,936 |
| + SA fed molten at 165 degC | 0.8597 | 87.27 | 12.73 | 738,879 |
| + COL4 under vacuum at 0.1 bar | 0.8601 | 87.31 | 12.72 | 748,741 |

**The headline result: the base case does not make 95% methyl salicylate. It makes 86%.**

Overall yield falls from 95.3% to 87.3%, and the product leaves carrying 12.7 kmol/h of
unconverted salicylic acid, which is not a sale-grade product.

### 3.1 The reactive zone included the condenser and the reboiler

`REAC_STAGE1 = 1` and `REAC_STAGE2 = 36` on a 36-stage column. Stage 1 is a total
condenser and stage 36 is a kettle reboiler. Neither one can hold catalyst: there is no
liquid inventory on a total condenser, and a kettle is not a catalyst basket.

**This single item accounts for 15 of the 16 points of lost purity.** The headline result
of the original project rests on it entirely.

Confining the zone to stages 2 to 35 is done in `fixed_inputs`, and `doe.py` clamps every
swept case the same way, so no case in the campaign can claim the credit back.

### 3.2 The column was isobaric

There was no pressure-drop specification at all and the whole column sat at 2 bar.
0.0068 bar/stage is roughly 0.1 psi/tray, a standard sieve-tray figure. It raises the
bottoms temperature from 119.4 to 123.6 degC, which matters because the bottoms
temperature is what decides whether SA decarboxylation is a risk.

### 3.3 Feeds entered below their stage pressure

A direct consequence of the previous fix. Aspen returned `FEED PRESSURE IS LOWER THAN
STAGE PRESSURE` on COL-RD. The feeds and both recycles are now pumped to the bottom stage
pressure plus 0.25 bar. Because both column pressure and stage count are swept variables,
`doe.py` derives this per case rather than fixing it.

There is no effect on the physics. It clears a warning that would otherwise have been
raised on every swept case, which matters because warnings feed the feasibility gate.

### 3.4 The catalyst was not where the reaction is

Measured liquid mole fraction of SULFU-01 across the reactive zone:

| stage | 2 | 3 | 6 | 33 | 34 | 35 |
|---|---|---|---|---|---|---|
| x(H2SO4) | 0 | 1.4e-21 | 1e-33 | 1.6e-09 | 3.7e-06 | 0.0188 |

Sulphuric acid is the heaviest component in the system. It drains to the bottom and is
simply not present on the stages where the reaction is supposed to happen. A homogeneous
acid cannot catalyse this column as drawn, and because SULFU-01 never appeared in the
rate expression, the model never noticed the contradiction.

The physically coherent reading is a solid acid catalyst on the reactive trays, an
ion-exchange resin, which is how commercial reactive-distillation esterification is
actually done. Aspen's per-stage liquid holdup then is the catalyst loading, and it is
already a design variable in the sweep.

That makes the dissolved acid useless. It was doing nothing except diluting the bottoms
and creating a neutralisation duty, so it is out of the feed. Removing it raised purity
from 0.820 to 0.859.

One caveat belongs in any report using this model. The kinetics (A1 = 1.28e16, Ea = 135
kJ/mol; A2 = 1.25e9, Ea = 95.09) were presumably fitted to a homogeneous H2SO4-catalysed
system. Reusing them for a resin-catalysed column is an assumption, not a measurement.
The sweep is internally consistent and the optimisation is valid relative to this kinetic
model, but absolute conversions would need resin kinetics from the literature.

### 3.5 Salicylic acid was fed as a liquid 96 degrees below its melting point

SA melts at 158.6 degC and was being fed at 63 degC. A `CONVEN` stream class does not
complain; Aspen treats it as a subcooled liquid when in reality it is a solid powder.

Dissolving it in methanol is the textbook answer, but at roughly 0.4 kg SA per kg
methanol it would take about 1100 kmol/h of methanol to carry 100 kmol/h of SA. That is
ten times the design feed, so **the dissolved route is incompatible with this column's
feed ratio.** Worth establishing before anyone proposes it.

The buildable option is a molten feed held just above the melting point and well below
the ~200 degC where decarboxylation sets in, so 165 degC.

This cut the RD reboiler duty by 21%, from 936,936 to 738,879. But that heat did not
disappear. It moved to an SA melter which is not on the flowsheet and is not costed, so
treating it as a saving would be wrong. `Economics.melter_duty_kw` now charges for it.

### 3.6 The product column was cooking the recycled acid

Once the bottoms temperature was being read correctly (see section 4), COL4 at 1 bar
turned out to put its bottoms at 254.8 degC, and COL4B is about 99% salicylic acid on its
way back round the PUMP2 recycle. SA decarboxylates to phenol and CO2 above roughly
200 degC. That reaction is not in R-1, so the model was recycling acid through a
temperature that would have destroyed it and reporting no loss whatsoever.

Methyl salicylate boils at 222 degC at atmospheric pressure, which is why this separation
is done under vacuum in practice.

| COL4 pressure, bar | 1.00 | 0.50 | 0.25 | 0.10 | 0.05 |
|---|---|---|---|---|---|
| bottoms, degC | 254.8 | 231.7 | 211.1 | 187.1 | 171.1 |
| MS mass frac | 0.8597 | 0.8600 | 0.8601 | 0.8601 | 0.8601 |

0.1 bar buys the entire decarboxylation margin at no cost in separation. A vacuum system
is real capital and real motive steam, and `Economics.vacuum_system_cost` charges for it.

---

## 4. Two errors found in the project's own analysis code

Both of these had flattered the result, and both were found by checking numbers that
looked plausible.

`06_basecase_report.py` was reading bottoms temperature from `B_TEMP`, which is the
per-stage temperature collection. Reading its root returns 1.0, so the decarboxylation
check had been comparing 1.0 against 200 degC and **could never have fired.** It now
reads `BOTTOM_TEMP` and checks every column rather than just COL-RD. Fixing that is what
surfaced section 3.6.

The same script was counting `COL2T` as a product. COL2T is the COL2 overhead feeding SEP
alongside TOPP, so it is an internal stream. Treating it as a boundary double-counted
SEPB and reported a 6.93% mass imbalance on a flowsheet that in fact closes to 2e-6. The
boundary list now comes from the config and is shared with `run_case`.

---

## 5. Economics, measured 2026-12-11

### 5.1 Duty units: settled

Every duty node in the model reports `UnitString = 'cal/sec'`, which is what
`scripts/16_check_duty_units.py` checks. Switching the global output unit set to SI
through `\Data\Setup\Global\Input\OUTUSET` raises `AspenError`; the node exists but will
not take a value over COM, so the unit strings on the nodes themselves are the evidence.

    1 cal/s = 4.184 W  ->  duty_to_kw = 4.184e-3

Cross-check: the RD condenser reads 719,139 cal/s, which is 3,009 kW, against a hand
latent-heat estimate of about 2,800 kW for the same vapour load.

This matters more than a unit conversion usually does. Costing the raw numbers as
kilowatts had produced a $985 M/yr utility bill on a plant with $0.6 bn of revenue. It is
now $7.4 M/yr.

### 5.2 Separators de-idealised

`scripts/17_deidealise_separators.py` compares the shipped split fractions (SEP: water
1.00, everything else 0.00) against an achievable 95% water recovery with 2% methanol
loss:

| | MS mass frac | MS kmol/h | SA to product | RD reboiler (cal/s) |
|---|---|---|---|---|
| ideal (as shipped) | 0.8601 | 87.31 | 12.69 | 748,741 |
| achievable | 0.8551 | 86.68 | 13.32 | 753,335 |

Perfect dehydration turned out to be worth 0.0050 in MS mass fraction, far less than I
expected. The reactive zone is already water-lean enough that the last 5% of water
recovery buys almost nothing. The idealisation was flattering the result, but only
slightly, so the 2000-case sweep run against the ideal splitters is not invalidated by
it. That was the question this test existed to answer.

### 5.3 A separator sizing error that hid itself

The first version of `separator_column_cost` sized the units on `water_out_flow`, which
reads WATER on COL4T. That is the product stream, not the water the separators remove. A
well-run case drives it to essentially zero; the best sweep case reports 2.1e-09 kmol/h.
So the separators came out free in exactly the cases where they work hardest, which is
the worst possible failure mode for a cost model being used as an optimization objective.

Sizing is now based on the water the reaction makes less the water that leaves with the
product, which is stoichiometry (one water per ester) rather than a correlation, and
needs no additional Aspen read. On the best case the separator charge went from $103 k
capex and zero utilities to $1.10 M capex and $0.50 M/yr.

### 5.4 Where the base economics sit

Best converged case of the 2000, at MS mass fraction 0.9986:

| | |
|---|---|
| capex | $35.5 M |
| annualised capex | $11.8 M/yr |
| utilities | $7.4 M/yr |
| raw materials | $498 M/yr |
| revenue | $666 M/yr |
| gross profit | $148 M/yr |

Across all 1,965 converged cases gross profit runs from -$549 M to +$155 M, with 1,620
cases positive.

Raw materials dominate by an order of magnitude over every other term, which is the
honest shape of this process. The optimisation problem is really about salicylic acid
conversion, and the column design matters mostly through how much SA it wastes. This is
the observation that later disqualified TAC as an optimization objective
(`docs/OPTIMISATION.md`, section 2.4).

---

## 6. Still wrong, and why it was not fixed

**SEP and SEP2 are ideal splitters doing the hardest job for free.** SEP sends 100% of
the water one way and 100% of everything else the other. SEP2 takes 99% of the water and
1% of the methanol. Zero stages, zero energy, zero capital. Pulling water out is the
thing that drives this equilibrium reaction, so the entire closed-loop advantage rests on
two blocks that cannot be built.

Correcting it properly means replacing them with real distillation columns. The Aspen COM
variable tree cannot create blocks: `Elements.Add` exists but rejects every model
specification I tried, which `scripts/14_test_block_creation.py` records. So it has to be
done in the Aspen GUI. This is the single largest remaining distortion and it flatters
the closed-loop economics specifically. The interim measure is section 5.3: charge for
them analytically from a shortcut column calculation, which picks up most of the economic
penalty without needing new blocks.

**The plant is about three times the world market.** Roughly 106,000 t/yr of methyl
salicylate against a global pharma-grade market around 40,000 t/yr. Rescaling is not just
dividing the feeds, because the column design would change with it, so it needs a
decision about what plant is being claimed before anything is rerun.

**Product is not sale-grade.** 12.7 kmol/h of salicylic acid leaves with the product and
real MS specifications are tight. This stream needs further purification that is not on
the flowsheet, and therefore not in the capital cost.

**Still absent:** side reactions (decarboxylation, methanol dehydration to DME, ring
sulfonation), catalyst neutralisation, wastewater treatment, tray sizing (all `DIAM*`
nodes read 0, so `economics.py` estimates diameter from vapour load at 1.2 m/s instead),
and the SA melter and vacuum system noted above.

---

## 7. Conclusions

1. **A converging flowsheet is not a valid flowsheet.** Every defect in section 3 was
   present in a model that solved cleanly and reported a plausible answer. Convergence
   tests the solver, not the physics.

2. **The original headline purity does not survive.** 0.9476 becomes 0.8601 by mass, and
   a single item, catalyst on the condenser and reboiler, accounts for 15 of the 16 points.

3. **Two corrections improved the result rather than degrading it.** Removing the
   dissolved sulphuric acid raised purity from 0.820 to 0.859, and de-idealising the
   separators cost only 0.0050. Correcting a model is not the same as penalising it, and
   neither outcome should be assumed in advance.

4. **Apparent energy savings have to be traced.** Feeding SA molten cut the RD reboiler
   duty by 21%, but the heat moved to an uncosted melter. Reporting that as a saving would
   have been claiming free energy.

5. **Analysis code needs the same scrutiny as the simulation.** Two errors in the
   project's own scripts, a 29% revenue overstatement and a separator sizing basis that
   zeroed itself under the best conditions, both pushed the result in the flattering
   direction.

6. **The consequences for the ML work are bounded and specific.** The pipeline is
   unaffected: the sweep, the surrogate, the optimiser and the validation loop all work
   the same way. What changes is the honesty of the conclusion. Any claim about absolute
   economics inherits the free separators, the uncosted auxiliaries and the
   three-times-market scale. Claims about relative performance across the design space,
   which variables matter, where the Pareto front lies, how purity trades against duty,
   are sound, because every case carries identical distortions. The report should be
   written around the second kind of claim and state the first kind as a limitation.

One further consequence is worth stating positively. The corrected base case leaves 12.7
kmol/h of acid unconverted, so the optimiser now has real headroom to find rather than a
near-optimal starting point to nudge. Correcting the model made the optimization problem
more interesting, not less.

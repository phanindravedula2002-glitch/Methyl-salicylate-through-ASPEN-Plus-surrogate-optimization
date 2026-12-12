# Realism fixes: what I changed, what it cost, and what is still wrong

Applied 2026-12-11, on top of the binary-parameter and convergence fixes already
recorded in `docs/SIMULATION_AUDIT.md`. Every number in here was measured by re-running
the base case rather than estimated.

Reproduce with:

```
python scripts/11_realism_fixes.py --flowsheet config/flowsheet_closed.yaml \
    --only zone,pressure,feedpres,catalyst,safeed
python scripts/15_col4_vacuum.py --flowsheet config/flowsheet_closed.yaml
python scripts/06_basecase_report.py --flowsheet config/flowsheet_closed.yaml
```

All six fixes live in `fixed_inputs` in `config/flowsheet_closed.yaml`, so they apply to
every swept case. None of the original Aspen files were edited.

## The headline

The base case does not make 95% methyl salicylate. It makes 86%.

| step | MS mass frac | MS kmol/h | SA to product | RD reboiler kW |
|---|---|---|---|---|
| as shipped (what was swept) | 0.9476 | 95.34 | 4.66 | 958,908 |
| reactive zone confined to 2..35 | 0.7956 | 81.35 | 18.65 | 909,088 |
| + 0.0068 bar/stage pressure drop | 0.8199 | 83.62 | 16.38 | 926,281 |
| + feeds and recycles repressured | 0.8199 | 83.62 | 16.38 | 926,276 |
| + dissolved H2SO4 removed | 0.8593 | 87.25 | 12.75 | 936,936 |
| + SA fed molten at 165 C | 0.8597 | 87.27 | 12.73 | 738,879 |
| + COL4 under vacuum at 0.1 bar | 0.8601 | 87.31 | 12.72 | 748,741 |

Overall yield falls from 95.3% to 87.3%, and the product leaves carrying 12.7 kmol/h of
unconverted salicylic acid, which is not a sale-grade product.

## 1. The reactive zone included the condenser and the reboiler

`REAC_STAGE1 = 1` and `REAC_STAGE2 = 36` on a 36-stage column. Stage 1 is a total
condenser and stage 36 is a kettle reboiler. Neither one can hold catalyst. There is no
liquid inventory on a total condenser, and a kettle is not a catalyst basket.

This single item accounts for 15 of the 16 points of lost purity, so the headline result
of the original project rests on it.

Confining the zone to 2..35 is done in `fixed_inputs`, and `doe.py` now clamps every
swept case the same way, so no case can claim the credit back.

## 2. The column was isobaric

There was no pressure drop at all, and the whole column sat at 2 bar. 0.0068 bar/stage
is roughly 0.1 psi/tray, which is a standard sieve-tray figure. It raises the bottoms
from 119.4 to 123.6 C. That matters, because bottoms temperature is what decides whether
SA decarboxylation is a risk.

## 3. Feeds entered below their stage pressure

This fell out of fix 2. Aspen came back with `FEED PRESSURE IS LOWER THAN STAGE
PRESSURE` on COL-RD. The feeds and both recycles are now pumped to the bottom stage
pressure plus 0.25 bar. Since both column pressure and stage count are swept, `doe.py`
derives this per case instead of fixing it.

There is no effect on the physics. It clears a warning that would otherwise have been
raised on every swept case.

## 4. The catalyst was not where the reaction is

Measured liquid mole fraction of SULFU-01 across the reactive zone:

| stage | 2 | 3 | 6 | 33 | 34 | 35 |
|---|---|---|---|---|---|---|
| x(H2SO4) | 0 | 1.4e-21 | 1e-33 | 1.6e-09 | 3.7e-06 | 0.0188 |

Sulphuric acid is the heaviest component in the system. It drains to the bottom and is
simply not present on the stages where the reaction is supposed to be happening. A
homogeneous acid cannot catalyse this column as drawn, and because SULFU-01 never
appeared in the rate expression, the model never noticed.

The physically coherent reading is a solid acid catalyst sitting on the reactive trays,
an ion-exchange resin, which is how commercial reactive-distillation esterification is
actually done. Aspen's per-stage liquid holdup then is the catalyst loading, and it is
already a design variable in the sweep.

That makes the dissolved acid useless. It was doing nothing except diluting the bottoms
and creating a neutralisation duty, so it is out of the feed. Removing it actually
raised purity from 0.820 to 0.859.

One caveat worth putting in the report: the kinetics (A1 = 1.28e16, Ea = 135 kJ/mol;
A2 = 1.25e9, Ea = 95.09) were presumably fitted to a homogeneous H2SO4-catalysed system.
Reusing them for a resin-catalysed column is an assumption and not a measurement. The
sweep is internally consistent and the optimisation is valid relative to this kinetic
model, but absolute conversions would need resin kinetics from the literature.

## 5. Salicylic acid was fed as a liquid 96 degrees below its melting point

SA melts at 158.6 C and it was being fed at 63 C. A `CONVEN` stream class will not
complain. Aspen just treats it as a subcooled liquid, when in reality it is a solid
powder.

Dissolving it in methanol is the textbook answer, but at roughly 0.4 kg SA per kg
methanol you would need about 1100 kmol/h of methanol to carry 100 kmol/h of SA. That is
ten times the design feed, so the dissolved route is incompatible with this column's
feed ratio. Worth knowing before anyone proposes it.

The buildable option is a molten feed held just above the melting point and well below
the ~200 C where decarboxylation sets in, so 165 C.

This cut the RD reboiler duty by 21%, from 936,936 to 738,879 kW. But that heat did not
disappear. It moved to an SA melter which is not on the flowsheet and is not costed, so
treating it as a saving would be wrong.

## 6. The product column was cooking the recycled acid

Once the bottoms temperature was finally being read correctly (see below), COL4 at 1 bar
turned out to put its bottoms at 254.8 C, and COL4B is about 99% salicylic acid on its
way back round the PUMP2 recycle. SA decarboxylates to phenol and CO2 above roughly
200 C. That reaction is not in R-1, so the model was recycling acid through a
temperature that would have destroyed it and reporting no loss at all.

Methyl salicylate boils at 222 C at atmospheric pressure, which is why this separation
is done under vacuum in practice.

| COL4 pressure, bar | 1.00 | 0.50 | 0.25 | 0.10 | 0.05 |
|---|---|---|---|---|---|
| bottoms, C | 254.8 | 231.7 | 211.1 | 187.1 | 171.1 |
| MS mass frac | 0.8597 | 0.8600 | 0.8601 | 0.8601 | 0.8601 |

0.1 bar buys the whole decarboxylation margin at no cost in separation. Not costed: a
vacuum system is real capital and real motive steam.

## Two bugs I found in my own code

- `06_basecase_report.py` was reading bottoms temperature from `B_TEMP`, which is the
  per-stage temperature collection. Reading its root returns 1.0, so the
  decarboxylation check was comparing 1.0 against 200 C and could never have fired. It
  now reads `BOTTOM_TEMP` and checks every column rather than just COL-RD. Fixing that
  is what surfaced item 6 above.
- The same script was counting `COL2T` as a product. COL2T is the COL2 overhead feeding
  SEP alongside TOPP, so it is an internal stream. That double-counted SEPB and reported
  a 6.93% mass imbalance on a flowsheet that closes to 2e-6. The boundary list now comes
  from the config and is shared with `run_case`.

## Still wrong, and why I did not fix it

SEP and SEP2 are ideal splitters doing the hardest job for free. SEP sends 100% of the
water one way and 100% of everything else the other. SEP2 takes 99% of the water and 1%
of the methanol. Zero stages, zero energy, zero capital. Pulling water out is the thing
that drives this equilibrium reaction, so the entire closed-loop advantage rests on two
blocks that cannot be built.

Correcting it means replacing them with real distillation columns. The Aspen COM
variable tree cannot create blocks: `Elements.Add` exists but rejects every model
specification I tried, which is what `scripts/14_test_block_creation.py` records. So it
has to be done in the Aspen GUI. This is the single largest remaining distortion, and it
flatters the closed-loop economics specifically.

A cheaper interim, if the GUI work is not wanted, is to de-idealise the existing
splitters to realistic recoveries (say 95% water removal with 2% methanol loss) and
carry their duty and capital analytically from a shortcut column calculation. That picks
up most of the economic penalty without needing new blocks.

The plant is about three times the world market. 106,000 t/yr of methyl salicylate
against a global pharma-grade market around 40,000 t/yr. Rescaling is not just dividing
the feeds, since the column design would change with it, so it needs a decision about
what plant is being claimed before anything gets rerun.

Product is not sale-grade. 12.7 kmol/h of salicylic acid leaves with the product, and
real MS specifications are tight. This stream needs further purification that is not on
the flowsheet.

Still absent: side reactions (decarboxylation, methanol dehydration to DME, ring
sulfonation), catalyst neutralisation, wastewater treatment, tray sizing (all `DIAM*`
nodes read 0, so `economics.py` estimates diameter from vapour load at 1.2 m/s instead),
and the SA melter and vacuum system noted above.

## What this means for the ML work

The pipeline itself is unaffected. The sweep, the surrogate, the optimiser and the
validation loop all work the same way. What changes is how honest the conclusion can be:

- The optimiser now has real work to do. The base case leaves 12.7 kmol/h of acid
  unconverted, so there is genuine headroom to find, instead of a near-optimal starting
  point to nudge.
- Any claim about absolute economics inherits the free separators, the uncosted melter
  and vacuum system, and the three-times-market scale.
- Claims about relative performance across the design space (which variables matter,
  where the Pareto front lies, how purity trades against duty) are sound, because every
  case carries the same distortions.

The report should be written around the second kind of claim, with the first kind stated
as a limitation.

---

## Round 2: economics, measured 2026-12-11

### Duty units: settled

Every duty node in the model reports `UnitString = 'cal/sec'`, which is what
`scripts/16_check_duty_units.py` checks. I tried switching the global output unit set to
SI through `\Data\Setup\Global\Input\OUTUSET`, and it raises `AspenError`. The node
exists but will not take a value over COM, so the unit strings on the nodes themselves
are the evidence.

    1 cal/s = 4.184 W  ->  duty_to_kw = 4.184e-3

Cross-check: the RD condenser reads 719,139 cal/s, which is 3,009 kW, against a hand
latent-heat estimate of about 2,800 kW for the same vapour load. Costing the raw numbers
as kW had produced a $985 M/yr utility bill. It is now $7.4 M/yr.

### Separators de-idealised

`scripts/17_deidealise_separators.py` compares the shipped split fractions (SEP: water
1.00, everything else 0.00) against an achievable 95% water recovery with 2% methanol
loss:

| | MS mass frac | MS kmol/h | SA to product | RD reboiler (cal/s) |
|---|---|---|---|---|
| ideal (as shipped) | 0.8601 | 87.31 | 12.69 | 748,741 |
| achievable | 0.8551 | 86.68 | 13.32 | 753,335 |

Perfect dehydration turned out to be worth 0.0050 in MS mass fraction, far less than I
expected. The reactive zone is already water-lean enough that the last 5% of water
recovery buys almost nothing. So the idealisation was flattering the result, but only
slightly, and the 2000-case sweep run against the ideal splitters is not invalidated.

### Separator sizing bug, found and fixed

The first version of `separator_column_cost` sized the units on `water_out_flow`, which
reads WATER on COL4T. That is the product stream, not the water the separators remove. A
well-run case drives it to zero (the best sweep case reports 2.1e-09 kmol/h), so the
separators came out free in exactly the cases where they work hardest. Sizing is now
based on the water the reaction makes less the water that leaves with the product, which
is stoichiometry (one water per ester) rather than a correlation. On that case the
separator charge went from $103 k capex and $0 utilities to $1.10 M capex and
$0.50 M/yr.

### Where the base economics now sit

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
cases positive. Raw materials dominate by an order of magnitude over every other term,
which is the honest shape of this process. The optimisation problem is really about
salicylic acid conversion, and the column design matters mostly through how much SA it
wastes.

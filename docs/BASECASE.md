# Base case: what is actually in the Aspen files

Extracted directly from the `.bkp` definitions inside the `.apwz` archives, so this is
what the simulator holds and not what the report says it holds.

## Which archive is which

There are ten `.apwz` files in the project folder and their flowsheets differ:

| Archive | Blocks | Notes |
|---|---|---|
| `Simulation 1.apwz` | RCSTR, MIXER, HEATER, RadFrac | early conventional reactor + column route |
| `Project simulation.apwz` | single RadFrac (40 stages) | first RD attempt |
| `Aspen project.apwz` | COL-RD, COL2, COL1 | 35-stage RD, no recovery train |
| `Aspen_project[1][1].apwz` | + SEP, SEP2, COL3, COL4, B17 compressor, PUMP3, B21 | largest variant |
| `Aspen_project[1]_open_loop[1].apwz` | COL-RD, SEP, PUMP1, COL4, COL2, SEP2, COOLER | open loop |
| `Final project simulation.apwz`, `Final project simulation[1].apwz`, `PPaaaajii[1].apwz` | same 8 blocks with B1 heater and PUMP3 | intermediate |
| `Paaji.apwz` | COL-RD, SEP, PUMP1, COL4, PUMP2, COL2, SEP2, COOLER | closed loop |
| `phaaaaaaaaaaniii.apwz` | COL-RD, SEP, PUMP1, COL4, COL2, SEP2, COOLER | no PUMP2 |

### Which one is the closed loop

`rdc_data.xlsx` records the RD column's inlet streams as `MEOH`, `PMP2`, `SA` and
`SEPT-C`, where `PMP2` comes from a block called `PUMP2` and `SEPT-C` comes from
`COOLER`. That is the methanol recycle returning to the column.

`PUMP2` appears in exactly one archive, which is `Paaji.apwz`. The file named in the
original request, `phaaaaaaaaaaniii.apwz`, has only two inlets to `COL-RD` (`MEOH` and
`SA`) and no recycle back to it, so topologically it is the same as the open-loop file.

So `Paaji.apwz` is the closed-loop case that produced the recorded results, and it is
what `config/flowsheet_closed.yaml` points at.

### Paaji topology, verified

`COL-RD` takes four inlets: `MEOH` at stage 36, `SA` at 35, `PMP2` at 35 and `SEPT-C` at
36. Two recycles close the loop:

- Heavy recycle. `COL4B` (the COL4 bottoms) is pumped by `PUMP2` to `PMP2` and returns
  to stage 35, carrying unconverted salicylic acid back to the reaction.
- Light recycle. `TOPP` and `COL2T` meet at `SEP`; the `SEPT` cut is cooled by `COOLER`
  to `SEPT-C` and returns to stage 36. This is the methanol recovery.

Full loop:
`COL-RD -> BOTT -> COL2 -> COL2B -> PUMP1 -> SEP2 -> SEP2B -> COL4 -> COL4B -> PUMP2 -> COL-RD`.

### Two things this changes

The product is `COL4T`, not `COL4B`. The costing scenario prices `COL4T` at 5.0 with
`SOURCEBLK = COL4`, and COL4 runs at `D:F = 0.94`, so 94% of its feed leaves overhead as
product and the 6% bottoms is the recycle. Reading purity off the bottoms would report
the recycle composition instead of the product.

Fresh methanol is 100 kmol/h here, not 110. `STREAM MATERIAL MEOH` in `Paaji.bkp`
carries `TOTAL = 100.05` (100 MeOH plus 0.05 H2SO4), giving a fresh MeOH : SA ratio of
1.0 against 1.1 in the once-through variants. The recycles make up the rest, so the
excess methanol no longer has to be bought. That is a large part of why the closed loop
wins economically, and the design-space bounds now reflect it.

`COL-RD` in Paaji also carries `MAXOL = 75`, meaning the outer-loop limit was raised
from the default, which is usually a sign that the recycle was hard to converge. Expect
cases to be slow and expect a lower converged fraction than a once-through sweep.
`BLKSTAT` is `(0 0)` in the stored file, so the base case itself is converged.

## Chemistry

Reaction set `R-1`, type REAC-DIST, power-law kinetics on the liquid phase:

| # | Stoichiometry | Pre-exponential | Ea | Exponents |
|---|---|---|---|---|
| 1 | MEOH + SA -> MS + WATER | 1.28e16 | 135 | MEOH 1, SA 1 |
| 2 | MS + WATER -> MEOH + SA | 1.25e9 | 95.09 | MS 1, WATER 1 |

Property method UNIQUAC throughout (`GBASEOPSET = UNIQUAC`). Components: MEOH, SA, MS,
WATER, SULFU-01 (sulphuric acid catalyst).

## Unit specifications

```
COL-RD   RadFrac   NSTAGE 36, total condenser, PRES1 2 bar, MAXOL 75 (closed loop)
                   feeds: MEOH stage 36, SA stage 35 (both on-stage)
                          closed loop adds PMP2 stage 35, SEPT-C stage 36
                   products: TOPP stage 1 (L), BOTT stage 36 (L)
                   RR 2.2, D 90 kmol/h
                   reactive stages 1-36, holdup 2 kmol/stage (MOLE basis)
                   utilities: condenser COOL, reboiler HPSTEAM (closed) / HEAT (open)

COL2     RadFrac   NSTAGE 15, feed stage 12, PRES1 2 bar, RR 0.36, D:F 0.228

COL4     RadFrac   NSTAGE 12, feed stage 10, PRES1 1 bar, RR 3.0, D:F 0.94

SEP2     Sep2      99% of MEOH to the SEPT outlet
COOLER   Heater    152 degC, 2 bar
PUMP1    Pump      discharge 1 bar, 2-phase, MAXIT 50
```

## Feeds

| Model | Stream | T | P | Total | Composition |
|---|---|---|---|---|---|
| closed (`Paaji`) | MEOH | 63 degC | 2 bar | 100.05 kmol/h | 100 MEOH + 0.05 SULFU-01 |
| closed (`Paaji`) | SA | 63 degC | 2 bar | 100 kmol/h | 100 SA |
| open / others | MEOH | 63 degC | 2 bar | 110.05 kmol/h | 110 MEOH + 0.05 SULFU-01 |
| open / others | SA | 63 degC | 2 bar | 100 kmol/h | 100 SA |

Fresh methanol : SA molar ratio is 1.00 for the closed loop and 1.10 for the open loop.

## Stream prices in the costing scenario

| Stream | Price | Role |
|---|---|---|
| MEOH | 0.5 | feed |
| SA | 4.0 | feed |
| COL4T | 5.0 | product, from COL4 |

These are the figures `config/economics.yaml` uses, so the ML objective shares a basis
with the original techno-economic analysis.

## Open issue: mass balance on the open-loop model

The stored convergence history in `Aspen_project[1]_open_loop[1].bkp` contains:

```
BLOCK COL-RD IS NOT IN MASS BALANCE:
  MASS INLET FLOW = 0.47268056E+01, MASS OUTLET FLOW = 0.50500692E+01
  RELATIVE DIFFERENCE = 0.68389446E-01
```

and a second record with a relative difference of 0.159. A 7 to 16% mass-balance error
on the reactive column means those results are not converged.

This has to be resolved before the open-loop case is used to train anything. The likely
causes, in the order worth checking, are reactive-stage holdup specified on all 36
stages including the condenser and reboiler, the D = 90 kmol/h specification fighting
the reaction extent, and `SEP2` component splits removing mass that the balance never
sees. Until then, the closed-loop model (`Paaji.apwz`) is the only sound training
source.

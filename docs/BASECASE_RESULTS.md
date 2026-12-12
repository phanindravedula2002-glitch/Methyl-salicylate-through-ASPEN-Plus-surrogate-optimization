# Base-case results, measured

Converged run of `Paaji.bkp` (closed loop) on Aspen Plus V14, 2026-12-10. Reproduce with
`python scripts/07_fix_binary_parameters.py`.

## Product stream COL4T

| Quantity | As shipped | UNIFAC-estimated pairs |
|---|---|---|
| Total flow, kmol/h | 104.54 | 104.93 |
| MS, kmol/h | 95.71 | 95.33 |
| SA, kmol/h | 4.28 | 4.64 |
| MeOH, kmol/h | 4.16 | 4.59 |
| Water, kmol/h | 0.34 | 0.33 |
| MS mole fraction | 0.9155 | 0.9085 |
| MS mass fraction | 0.9519 | 0.9478 |

## The "95-96% purity" claim resolved

It is a mass fraction. On a mole basis the product is 91.6% MS. Both figures are
legitimate, but the report has to say which one it means, because the two differ by 3.6
percentage points. Methyl salicylate is the heaviest component in the mixture, which is
what flatters the mass basis.

## Yield

95.71 kmol/h of MS from 100 kmol/h of SA fed is a 95.7% overall yield, consistent with
the reported ~95% conversion. The recycles are doing their job.

## Column conditions

| | RD (`COL-RD`) | notes |
|---|---|---|
| Top temperature | 90.4 °C | methanol-rich overhead at 2 bar, plausible |
| Bottoms temperature | 128.9 °C | well below SA decarboxylation (~200 °C) |
| Reboiler duty | 967,601 | units as reported by Aspen, confirm before quoting |
| Condenser duty | −719,139 | |

Downstream reboiler duties are 183,836 for `COL2` and 1,778,121 for `COL4`. So `COL4`
dominates the energy bill at roughly 1.6 times the reactive column itself. Worth saying
in the report, since the obvious assumption is that the RD column is the energy hog.

## Recycle loads

| Stream | kmol/h | Role |
|---|---|---|
| `SEPT-C` | 70.70 | light recycle (methanol recovery) to stage 36 |
| `PMP2` | 6.67 | heavy recycle (COL4 bottoms, unconverted SA) to stage 35 |

The light recycle is 70% of the fresh methanol feed, which is why fresh MeOH is only 100
kmol/h here against 110 in the once-through variants.

## Open problems

`COL2` BLKSTAT = 2, diagnosed and resolved. See [SWEEP_READINESS.md](SWEEP_READINESS.md).
The message is `BLOCK IS IN MASS IMBALANCE`, on `COL2` (−0.013%) and `SEP` (−0.077%),
and it only appears on a re-run, never in the stored results. The cause is the tear
tolerance shipping at 1e-3, ten times looser than Aspen's default. Tightening it to 1e-5
closes every block to better than 0.0002% and clears all the warnings, with no effect on
purity (0.95193 to 0.95185).

Product purity is not sale-grade. 4.3 kmol/h of SA and 4.2 kmol/h of methanol remain in
the product. Methyl salicylate for pharmaceutical or flavour use needs considerably
better than 95% with free salicylic acid present. A finishing step is missing from the
flowsheet, and therefore from the capital cost.

Annual production is 127,650 t/yr at the model's 8766 h/yr, against a global
pharmaceutical-grade methyl salicylate market on the order of 40,000 t/yr. See audit
item 2.2.

Revenue does not reconcile. 127,650 t/yr at $5/kg is $638M/yr against the reported
$67.05M, a factor of 9.5. See audit item 2.3.

## Useful for the sweep

A converged closed-loop case takes about 8 seconds, not the 10 to 60 s I had assumed. A
2000-case sweep is therefore roughly 4 to 5 hours, and the 600 s per-case timeout in
`flowsheet_closed.yaml` is generous rather than tight.

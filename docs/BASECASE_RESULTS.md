# Measured Base-Case Performance of the Closed-Loop Flowsheet

**Vedula Sairama Srinivasa Phanindra**
Supporting document to the main study. Converged run of `Paaji.bkp` on Aspen Plus V14,
2026-12-10.

---

## Abstract

This document reports the first measured results from the closed-loop reactive
distillation flowsheet, obtained once the Aspen licence became available. The run
establishes the base-case product composition, column conditions and recycle loads, and
resolves four open questions carried over from the audit. The product contains 95.71
kmol/h of MS at 0.9519 mass fraction and 0.9155 mole fraction, which settles the
ambiguous "95-96% purity" claim in the original project as a mass basis. The RD column
bottoms runs at 128.9 degC, comfortably below the salicylic acid decarboxylation
threshold, which allows side reactions in the reactive column to be dismissed with a
measured justification rather than modelled. `COL4` rather than `COL-RD` dominates the
energy bill, at roughly 1.6 times the reactive column's reboiler duty. Two problems are
confirmed: the product is not sale-grade, carrying 4.3 kmol/h of free salicylic acid, and
the reported revenue disagrees with the measured production rate by a factor of 9.5.
Reproduce with `python scripts/07_fix_binary_parameters.py`.

---

## 1. Purpose

The audit in `docs/SIMULATION_AUDIT.md` was carried out without a licence, from the model
definition alone. Four of its findings could only be settled by running the model: the
real effect of the missing binary parameters, the actual bottoms temperature and
therefore the decarboxylation risk, the revenue discrepancy, and the per-case runtime
that determines whether a 2000-case sweep is feasible at all.

This document reports that run.

---

## 2. Results

### 2.1 Product stream COL4T

| Quantity | As shipped | UNIFAC-estimated pairs |
|---|---|---|
| Total flow, kmol/h | 104.54 | 104.93 |
| MS, kmol/h | 95.71 | 95.33 |
| SA, kmol/h | 4.28 | 4.64 |
| MeOH, kmol/h | 4.16 | 4.59 |
| Water, kmol/h | 0.34 | 0.33 |
| MS mole fraction | 0.9155 | 0.9085 |
| MS mass fraction | 0.9519 | 0.9478 |

### 2.2 The "95-96% purity" claim resolved

It is a **mass** fraction. On a mole basis the product is 91.6% MS.

Both figures are legitimate, but a report has to say which one it means, because the two
differ by 3.6 percentage points. Methyl salicylate is the heaviest component in the
mixture, which is what flatters the mass basis. This is the kind of ambiguity that
invites a question in a viva and has no good answer if it has not been checked.

### 2.3 Yield

95.71 kmol/h of MS from 100 kmol/h of SA fed is a 95.7% overall yield, consistent with
the reported ~95% conversion. The recycles are doing their job.

### 2.4 Column conditions

| | RD (`COL-RD`) | Notes |
|---|---|---|
| Top temperature | 90.4 degC | methanol-rich overhead at 2 bar, plausible |
| Bottoms temperature | 128.9 degC | well below SA decarboxylation (~200 degC) |
| Reboiler duty | 967,601 | units as reported by Aspen, confirm before quoting |
| Condenser duty | -719,139 | |

The bottoms temperature is the number that resolves audit item 4.1. At 128.9 degC,
decarboxylation to phenol and CO2 can be set aside with a one-line justification backed
by a measurement, rather than being added to the reaction set. Dimethyl ether formation
and sulfonation remain possible with H2SO4 present, but both are slow at this
temperature.

Reading it correctly required care. The `B_TEMP` node is a per-stage temperature
collection whose root returns 1.0; the bottoms temperature is `BOTTOM_TEMP`. The
base-case reporting script had been reading the wrong one, which meant its
decarboxylation check could never have fired. That defect, and what fixing it revealed
about `COL4`, are recorded in `docs/REALISM_FIXES.md` section 4.

### 2.5 Energy distribution

Downstream reboiler duties are 183,836 for `COL2` and 1,778,121 for `COL4`.

**`COL4` dominates the energy bill**, at roughly 1.6 times the reactive column itself.
This is worth stating explicitly in any report, because the intuitive assumption is that
the reactive column is the energy hog, and it is not. It also means that energy-reduction
effort directed at the RD column alone is aimed at the smaller of the two consumers.

### 2.6 Recycle loads

| Stream | kmol/h | Role |
|---|---|---|
| `SEPT-C` | 70.70 | light recycle (methanol recovery) to stage 36 |
| `PMP2` | 6.67 | heavy recycle (COL4 bottoms, unconverted SA) to stage 35 |

The light recycle is 70% of the fresh methanol feed, which is why fresh MeOH is only 100
kmol/h here against 110 in the once-through variants. The recycle is doing real work, and
it is also the reason the closed-loop case converges more slowly and less reliably than
the open-loop one.

---

## 3. Problems confirmed by the run

### 3.1 The COL2 warning, diagnosed and resolved

`COL2` reports `BLKSTAT = 2` with the message `BLOCK IS IN MASS IMBALANCE`, on `COL2`
(-0.013%) and `SEP` (-0.077%), and only on a re-run, never in the stored results.

The cause is the tear tolerance shipping at 1e-3, ten times looser than Aspen's default.
Tightening it to 1e-5 closes every block to better than 0.0002% and clears all the
warnings, with no effect on purity (0.95193 to 0.95185). Full treatment in
[SWEEP_READINESS.md](SWEEP_READINESS.md).

### 3.2 Product purity is not sale-grade

4.3 kmol/h of salicylic acid and 4.2 kmol/h of methanol remain in the product. Methyl
salicylate for pharmaceutical or flavour use needs considerably better than 95% with free
salicylic acid present. A finishing step is missing from the flowsheet, and therefore
from the capital cost.

This gets worse, not better, once the model is made physically valid: the corrected base
case leaves 12.7 kmol/h of SA in the product.

### 3.3 Production exceeds the world market

Annual production is 127,650 t/yr at the model's 8766 h/yr, against a global
pharmaceutical-grade methyl salicylate market on the order of 40,000 t/yr. See audit item
3.2.

### 3.4 Revenue does not reconcile

127,650 t/yr at $5/kg is $638M/yr against the reported $67.05M, a factor of 9.5. The
discrepancy is not explained by conversion or recovery, since the measured yield matches
the reported one. See audit item 3.3.

---

## 4. Implication for the sweep

A converged closed-loop case takes **about 8 seconds**, not the 10 to 60 s I had assumed
when estimating the campaign. A 2000-case sweep is therefore roughly 4 to 5 hours rather
than 6 to 30, and the 600 s per-case timeout in `flowsheet_closed.yaml` is generous
rather than tight.

This single measurement is what made the full campaign obviously affordable. It is worth
taking before planning any large sweep, because the estimate it replaces can easily be
wrong by a factor of five in either direction.

Off-design cases are slower than the base case; see `docs/SWEEP_READINESS.md` section 4
for measured runtimes across the design space.

---

## 5. Conclusions

1. **The reported purity is a mass fraction.** 0.9519 by mass, 0.9155 by mole. Both are
   defensible; only one is what the original report appears to have quoted.

2. **The reactive column runs cool enough to dismiss side reactions.** 128.9 degC bottoms
   against a ~200 degC decarboxylation threshold. This converts an open audit item into a
   closed one with a number behind it.

3. **The energy problem is downstream, not in the reactive column.** `COL4` consumes 1.6
   times the RD reboiler duty.

4. **Two of the original project's claims do not survive contact with the model.** The
   product is not sale-grade, and the reported revenue is out by a factor of 9.5 against
   the measured production rate.

5. **The campaign is affordable.** At 8 s per base case, a 2000-case sweep is a single
   overnight run rather than a week.

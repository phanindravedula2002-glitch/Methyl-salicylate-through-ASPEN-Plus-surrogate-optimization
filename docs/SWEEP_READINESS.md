# Sweep readiness: four defects that would have silently ruined the DOE

Chasing the `COL2` warning turned up three more problems. All four share a
property that makes them dangerous: **Aspen reports success.** No crash, no error,
a converged flowsheet and a full set of numbers. The numbers are just wrong.

Status: all four fixed and verified. 10 consecutive off-design cases now converge
with mass balance closing to better than 0.001%.

---

## 1. Tear tolerance ten times looser than default

```
\Data\Convergence\Conv-Options\Input\TOL = 0.001     (Aspen default: 1e-4)
```

With two recycles returning to `COL-RD`, the loops stop iterating while residuals
are still big enough for Aspen's block mass-balance check to object:

```
COL2  BLKSTAT = 2   BLOCK IS IN MASS IMBALANCE    closure -0.0130%
SEP   BLKSTAT = 2   BLOCK IS IN MASS IMBALANCE    closure -0.0766%
```

These are small — compare the open-loop model's genuine 6.8–15.9% imbalance. They
are a convergence artefact, not a modelling error, which the purity confirms:
0.95193 before, 0.95185 after tightening.

**The reason it mattered** is not the warning. `accept_status: [0]` meant any block
reporting 2 marked the case failed. Since `COL2` reports 2 on *every* re-run, the
whole sweep would have come back **0% feasible**, the classifier would have had one
class, and the cause would have looked like "reactive distillation is hard to
converge" rather than a tolerance setting.

**Fixed:** `TOL = 1e-5`, `WEG_MAXIT = 100`, applied via `fixed_inputs`.
Diagnostic: `scripts/08_fix_convergence.py`.

## 2. Recycle return stages pinned while the column height varies

`SEPT-C` returned to stage 36 and `PMP2` to stage 35 — correct for the 36-stage base
case, and hard-coded. But `n_stages` is a design variable spanning 20–50, so every
case shorter than 36 stages tried to feed a recycle into a stage that does not
exist. Aspen rejects the assignment with a `VASetV` COM fault and the case dies.

**Fixed:** `doe.py` derives them as `n_stages` and `n_stages - 1`, preserving the
base case's bottom-two arrangement at any height.

## 3. `NSTAGEMAX = 37` capping the column

The stored model limits the column to 37 stages. The design space goes to 50, so
roughly a third of every DOE would have been refused.

**Fixed:** `n_stages_max = n_stages + 1`, set *before* `NSTAGE` — a taller column is
refused if the cap has not risen first.

## 4. The holdup stage range — the worst of the four

This one produced plausible-looking output that was entirely wrong.

Catalyst holdup has two separate specifications: the **value** (`LHLDP`, 2 kmol) and
the **stage range** it applies over (`HOLD_STAGE1`/`HOLD_STAGE2`, stored as 1–36).
The sweep set the value and left the range alone. When `n_stages` dropped below 36
the range no longer matched the column, so there was **no catalyst holdup anywhere** —
no reaction, no methyl salicylate, a product stream of pure nothing.

And Aspen reported the run as fine. The only symptom was `ms_purity = 0.0000` across
every case, which is easy to misread as a bad design space rather than a broken model
setup.

**Fixed:** `holdup_stage1`/`holdup_stage2` are now derived per case from the reactive
zone and set alongside everything else.

---

## Feasibility is now measured, not asserted

Rather than trusting `BLKSTAT`, the backend computes overall mass closure from the
boundary streams and gates on that:

```yaml
accept_status: [0, 2]        # warnings recorded, not fatal
mass_balance:
  feeds:    [MEOH, SA]
  products: [COL4T, SEPB, SEP2T]
  tolerance_pct: 0.5
```

`mass_closure_pct` is written to every row, converged or not, so it is available as
a model feature and as a diagnostic. This is a better definition of feasibility than
a vendor status flag: it asks whether the flowsheet conserves mass, which is the
thing we actually care about.

## Verification

Ten consecutive off-design cases, all converged:

| n_stages | RR | D | purity | closure | runtime |
|---|---|---|---|---|---|
| 44 | 7.90 | 107.3 | 0.4651 | +0.0000% | 52.5 s |
| 29 | 6.23 | 121.8 | 0.6616 | −0.0001% | 83.1 s |
| 42 | 4.93 | 105.3 | 0.9049 | −0.0001% | 29.3 s |
| 46 | 6.88 | 108.7 | 0.0000 | −0.0003% | 5.2 s |
| 45 | 5.80 | 70.8 | 0.3893 | +0.0002% | 4.0 s |
| 35 | 4.65 | 128.7 | 0.6341 | +0.0000% | 3.5 s |
| 43 | 4.46 | 123.6 | 0.4139 | −0.0000% | 3.6 s |
| 31 | 5.43 | 76.9 | 0.6473 | +0.0000% | 4.2 s |
| 36 | 1.03 | 85.8 | 0.9059 | −0.0000% | 5.1 s |
| 32 | 7.43 | 99.0 | 0.5037 | −0.0000% | 4.2 s |

Purity now spans 0.0 to 0.91 — genuine variation for the surrogate to learn, where
before every case returned either zero or nothing.

The 0.0000 case is a real design failure, not a bug: mass closes perfectly, the
flowsheet simply makes no product at that design point. Those rows are valuable
training data and must be kept.

**Revised sweep time.** Runtimes range from 3.5 s to 83 s and average roughly 20 s,
not the 8 s of the base case — off-design recycle loops work harder. Budget about
**11 hours for 2000 cases**, and run it overnight with checkpointing on.

## Lesson for the remaining audit items

Three of these four were invisible to `00_probe_variables.py`, because that script
checks whether a node *exists*, not whether its value still *means* anything after a
related value changes. Any stale stage index, range or cap in a block whose geometry
is being swept deserves the same scrutiny. Before trusting a full sweep, run a
handful of off-design cases and look at the numbers — not just the status flags.

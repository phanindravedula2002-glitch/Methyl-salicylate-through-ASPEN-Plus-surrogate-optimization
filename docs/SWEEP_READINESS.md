# Four Silent Failure Modes in an Automated Aspen Plus Sweep, and How They Were Caught

**Vedula Sairama Srinivasa Phanindra**
Supporting document to the main study. Pre-sweep verification of the closed-loop model.

---

## Abstract

Automating a rigorous process simulator over a varying column geometry introduces a class
of defect that is invisible to the simulator itself. This document records four such
defects found in the closed-loop reactive distillation model before the 2000-case
campaign was launched. All four share the property that makes them dangerous: Aspen
reports success. There is no crash, no error message, a converged flowsheet and a full
set of numbers, and the numbers are wrong. Investigation began with a single
mass-imbalance warning on `COL2` and uncovered three further problems, the worst of which
removed all catalyst from the column on any case shorter than 36 stages, producing zero
product while the solver reported normal termination. Three of the four were invisible to
the variable-path probe, because that script checks whether a node exists and not whether
its value still means anything after a related value changes. All four are fixed, and ten
consecutive off-design cases now converge with mass balance closing to better than
0.001%. Feasibility is now gated on a measured mass balance rather than on the vendor's
status flag.

---

## 1. Motivation

A sweep of two thousand rigorous cases is a multi-day commitment of licence time. If the
cases are wrong, the error is not discovered until a surrogate has been fitted to them,
and possibly not then, because a surrogate will happily fit nonsense.

The question this document answers is therefore: what can go wrong in a parameterised
Aspen sweep that the simulator will not tell you about?

The investigation started from one observable symptom, a `BLKSTAT = 2` warning on `COL2`
that appeared on every re-run but never in the stored results. Chasing it turned up three
more problems that had nothing to do with it.

---

## 2. The four defects

### 2.1 Tear tolerance ten times looser than the default

```
\Data\Convergence\Conv-Options\Input\TOL = 0.001     (Aspen default: 1e-4)
```

With two recycles returning to `COL-RD`, the loops stop iterating while the residuals are
still large enough for Aspen's block mass-balance check to object:

```
COL2  BLKSTAT = 2   BLOCK IS IN MASS IMBALANCE    closure -0.0130%
SEP   BLKSTAT = 2   BLOCK IS IN MASS IMBALANCE    closure -0.0766%
```

These are small, especially next to the open-loop model's genuine 6.8 to 15.9% imbalance.
They are a convergence artefact rather than a modelling error, and the purity confirms
it: 0.95193 before tightening, 0.95185 after.

**The reason it mattered is not the warning.** `accept_status: [0]` meant any block
reporting 2 marked the case as failed. Since `COL2` reports 2 on every single re-run, the
whole sweep would have come back 0% feasible, the classifier would have had one class,
and the cause would have looked like "reactive distillation is hard to converge" rather
than a tolerance setting. The misdiagnosis is the expensive part.

Fixed with `TOL = 1e-5` and `WEG_MAXIT = 100`, applied via `fixed_inputs`. Diagnostic:
`scripts/08_fix_convergence.py`.

### 2.2 Recycle return stages pinned while the column height varies

`SEPT-C` returned to stage 36 and `PMP2` to stage 35, correct for the 36-stage base case
and hard-coded. But `n_stages` is a design variable spanning 20 to 50, so every case
shorter than 36 stages tried to feed a recycle into a stage that does not exist. Aspen
rejects the assignment with a `VASetV` COM fault and the case dies.

This one at least fails loudly. It is in the list because it is the same underlying
mistake as the other three: a value that was correct for one geometry, left behind when
the geometry became a variable.

Fixed: `doe.py` derives them as `n_stages` and `n_stages - 1`, preserving the base case's
bottom-two arrangement at any height.

### 2.3 `NSTAGEMAX = 37` capping the column

The stored model limits the column to 37 stages. The design space goes to 50, so roughly
a third of every DOE would have been refused.

Fixed: `n_stages_max = n_stages + 1`, set *before* `NSTAGE`. A taller column is refused if
the cap has not gone up first, so the write order is part of the fix.

### 2.4 The holdup stage range, which was the worst of the four

This one produced plausible-looking output that was completely wrong.

Catalyst holdup has two separate specifications: the value (`LHLDP`, 2 kmol) and the stage
range it applies over (`HOLD_STAGE1` / `HOLD_STAGE2`, stored as 1 to 36). The sweep was
setting the value and leaving the range alone. When `n_stages` dropped below 36 the range
no longer matched the column, so **there was no catalyst holdup anywhere**. No reaction,
no methyl salicylate, a product stream of pure nothing.

And Aspen reported the run as fine. The only symptom was `ms_purity = 0.0000` across every
case, which is easy to misread as a badly chosen design space rather than a broken model
setup. Had the sweep run in that state, it would have produced two thousand converged
cases of zero product, and the most likely interpretation would have been that the design
space needed moving.

Fixed: `holdup_stage1` and `holdup_stage2` are now derived per case from the reactive zone
and set alongside everything else.

---

## 3. Feasibility measured rather than asserted

The common thread above is that `BLKSTAT` is not a measure of whether the answer is
right. The backend therefore computes overall mass closure from the boundary streams and
gates on that instead:

```yaml
accept_status: [0, 2]        # warnings recorded, not fatal
mass_balance:
  feeds:    [MEOH, SA]
  products: [COL4T, SEPB, SEP2T]
  tolerance_pct: 0.5
```

`mass_closure_pct` is written to every row whether it converged or not, so it is available
both as a model feature and as a diagnostic.

This is a better definition of feasibility than a vendor status flag, because it asks
whether the flowsheet conserves mass, which is the thing that actually matters. It is also
the check that caught the real failures during the campaign itself: of the 41
non-converged cases in the final 2,300, most were mass-balance rejections with closure
errors between 6% and 63%, every one of which Aspen had reported as converged.

---

## 4. Verification

Ten consecutive off-design cases, all converged:

| n_stages | RR | D | purity | closure | runtime |
|---|---|---|---|---|---|
| 44 | 7.90 | 107.3 | 0.4651 | +0.0000% | 52.5 s |
| 29 | 6.23 | 121.8 | 0.6616 | -0.0001% | 83.1 s |
| 42 | 4.93 | 105.3 | 0.9049 | -0.0001% | 29.3 s |
| 46 | 6.88 | 108.7 | 0.0000 | -0.0003% | 5.2 s |
| 45 | 5.80 | 70.8 | 0.3893 | +0.0002% | 4.0 s |
| 35 | 4.65 | 128.7 | 0.6341 | +0.0000% | 3.5 s |
| 43 | 4.46 | 123.6 | 0.4139 | -0.0000% | 3.6 s |
| 31 | 5.43 | 76.9 | 0.6473 | +0.0000% | 4.2 s |
| 36 | 1.03 | 85.8 | 0.9059 | -0.0000% | 5.1 s |
| 32 | 7.43 | 99.0 | 0.5037 | -0.0000% | 4.2 s |

Purity now spans 0.0 to 0.91, which is genuine variation for the surrogate to learn.
Before the fixes, every case returned either zero or nothing.

The 0.0000 case is a real design failure rather than a bug. Mass closes perfectly; the
flowsheet simply makes no product at that design point. Those rows are valuable training
data and have to be kept, which is exactly why the feasibility label used later is defined
on purity rather than on convergence (`docs/OPTIMISATION.md`, section 2.2).

**Revised sweep time.** Runtimes range from 3.5 s to 83 s and average roughly 20 s, not
the 8 s of the base case, because off-design recycle loops work harder. Budget about 11
hours for 2000 cases and run it overnight with checkpointing on. In the event the full
campaign averaged closer to 4 s per converged case once the solver settings were
tightened.

---

## 5. Conclusions

1. **The dangerous failures are the ones that converge.** Three of these four produced a
   complete, plausible set of numbers with no error of any kind. Only the recycle-stage
   fault announced itself.

2. **Existence checks are not sufficient.** Three of the four were invisible to
   `scripts/00_probe_variables.py`, because that script verifies that a node exists, not
   that its value still means anything after a related value changes. Any stale stage
   index, range or cap in a block whose geometry is being swept deserves the same scrutiny.

3. **A parameterised model has internal consistency requirements the simulator does not
   enforce.** Stage ranges, caps and return locations all have to move together with the
   stage count. Deriving them in `doe.py` rather than storing them is what makes that
   reliable.

4. **Write order is part of the specification.** `NSTAGE` must be set before anything
   indexed by it, and the stage cap before `NSTAGE`.

5. **Gate on a physical invariant, not a status code.** Mass closure is checkable,
   meaningful, and independent of the vendor's conventions. It caught both the pre-sweep
   defects and the genuine failures during the campaign.

6. **Run a handful of off-design cases before committing to a full sweep, and read the
   numbers rather than the status flags.** Ten cases took minutes and saved a multi-day
   run that would have produced a uniformly zero dataset.

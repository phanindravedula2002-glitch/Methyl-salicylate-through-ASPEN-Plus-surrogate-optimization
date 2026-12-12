# A Physical-Validity Audit of the Supplied Reactive Distillation Model

**Vedula Sairama Srinivasa Phanindra**
Supporting document to the main study. Audit of `Paaji.bkp` (closed loop) against
real-process requirements, 2026-12-10.

---

## Abstract

Before committing simulation time to a design-of-experiments campaign, the supplied Aspen
Plus flowsheet was audited against the requirements of a process that could actually be
operated. Nine findings are reported across three priority levels. Every one was read
directly out of the model definition and none required a converged run to establish,
which is the central observation of the audit: a flowsheet can converge cleanly, satisfy
every solver tolerance, and still describe something that cannot be built. The Priority 1
findings, missing binary interaction parameters for every pair involving the product, a
solid fed as a liquid, an inert catalyst, and a reactive zone spanning the condenser and
the reboiler, invalidate the model physically. The Priority 2 findings undermine the
economic conclusion, including two separators that perform the process's hardest
separation for free and a plant scale roughly three times the world market. Once the
licence became available the model was run, and four findings were revised against
measured data. Two of them were wrong as first written, and both revisions are recorded
here rather than silently corrected.

---

## 1. Scope and method

The audit was performed by reading the model definition directly, without running it, at
a point when the Aspen licence was not available. That constraint turned out to be
useful: it forced the question of what can be established from the specification alone,
and the answer is almost everything that matters about physical validity.

Each finding is stated with the relevant specification quoted from the model, the
physical objection, and a proposed fix. Findings are grouped by what they threaten:
physical validity, the economic conclusion, or completeness of the chemistry.

**Status.** The licence subsequently became available and the model was run. Base-case
results are in [BASECASE_RESULTS.md](BASECASE_RESULTS.md), and items 2.1, 3.3, 4.1 and
4.3 have been updated with measured data. Two of them were wrong as first written. A
converged closed-loop case takes about 8 seconds, which puts a 2000-case sweep at roughly
4 to 5 hours rather than the 6 to 30 I had estimated.

---

## 2. Priority 1: the model is not physically valid as written

### 2.1 Every binary pair involving the product has no UNIQUAC parameters (fixed, impact measured)

**Corrected from the first draft of this audit.** I originally wrote "nine of ten pairs
missing", going off the single `BPVAL` entry stored in the backup file. The live model
actually retrieves four entries from the databanks:

```
MEOH WATER    APV150 VLE-IG
MEOH SA       APV150 LLE-ASPEN
WATER SA      APV150 LLE-ASPEN
WATER WATER   APV150 VLE-IG      (self-pair, carries nothing)
```

So three real pairs, not one. The substance of the finding survives and is in fact
sharper than before: every pair involving MS, the product, is missing. No MEOH/MS, no
WATER/MS, no SA/MS. Those are exactly the pairs that set the product purity, and Aspen
was defaulting them to zero interaction, leaving only the combinatorial size-and-shape
term.

The switch that controls this is:

```
\Data\Properties\Parameters\Binary Interaction\UNIQ-1\Input\ESTIMATE\UNIQ = 'NO'
```

Fixed by `scripts/07_fix_binary_parameters.py`, which flips it to `'YES'`, runs the
flowsheet before and after, and prints both. The corrected model is saved as
`Paaji_UNIFAC_estimated.bkp`; the original `.apwz` was never touched.

The measured effect is small:

| | as shipped | UNIFAC-estimated | change |
|---|---|---|---|
| MS mass purity | 0.9519 | 0.9478 | -0.43% |
| MS mole purity | 0.9155 | 0.9085 | -0.76% |
| MS product, kmol/h | 95.71 | 95.33 | -0.40% |
| SA in product, kmol/h | 4.28 | 4.64 | +8.6% |
| MeOH in product, kmol/h | 4.16 | 4.59 | +10.2% |
| RD bottoms T, degC | 129.1 | 125.5 | -2.8% |
| COL4 reboiler duty | 1,778,121 | 1,812,839 | +2.0% |

**I predicted this would move the purity substantially and it did not**, 95.19% to 94.78%
by mass. The likely reason is that this is a wide-boiling separation: methyl salicylate
boils at 222 degC against methanol at 65 degC and water at 100 degC, so the splits are
driven by vapour-pressure differences that activity coefficients barely perturb.
Activity-coefficient models matter most for close-boiling and azeotropic systems, and
this is neither.

It was still worth doing, for two reasons. The impurity flows move by 9 to 10%, which is
what a purity specification is actually sensitive to. And the result converts an
unexamined gap into a quantified statement that can be defended: pairs involving methyl
salicylate are UNIFAC-estimated, the remainder come from APV150, and the effect on
product purity is 0.4 percentage points. That is a far stronger position than having the
question asked in a viva and not knowing.

Still worth doing if time allows: find experimental VLE data for methanol / methyl
salicylate and regress against it, rather than relying on UNIFAC estimation.

### 2.2 The salicylic acid feed is specified as a liquid at a temperature where it is a solid

```
STREAM MATERIAL SA   TEMP = 63 C   PRES = 2 bar   TOTAL = 100 kmol/h   (100% SA)
DEF-STREAMS  SCLASS = CONVEN
```

Salicylic acid melts at 158.6 degC, so a pure SA stream at 63 degC is a crystalline
solid. The stream class is `CONVEN`, which has no solid substream, so Aspen models it as
a liquid without complaint and the flowsheet converges happily.

Fixes, in order of preference:

1. **Feed SA dissolved in methanol.** This is what the real process does, and it solves
   the problem physically rather than numerically: combine the two feeds into one solution
   stream entering the reactive zone. It also gives a genuine engineering reason for the
   methanol excess, which strengthens the design narrative.
2. **Feed SA as a melt above 160 degC** and account for the heater duty. Honest, though a
   melt feed of an acid that decarboxylates near 200 degC is an operability problem in
   itself.
3. **Switch the stream class to `MIXCISLD`** and model dissolution explicitly. Most
   rigorous, most work, and probably more than the project needs.

Whichever is chosen, the solubility limit of SA in methanol at the feed temperature has
to be stated and the stream checked against it.

*Outcome: option 2 was adopted, at 165 degC, after option 1 was found to be incompatible
with the column's feed ratio. See `docs/REALISM_FIXES.md` section 3.5.*

### 2.3 The catalyst has no effect on the reaction

```
REAC-DATA R-D-REACNO = 1  REACTYPE = KINETIC  PRE-EXP = 1.28E16  ACT-ENERGY = 135
  exponents: MEOH 1, SA 1
REAC-DATA R-D-REACNO = 2  REACTYPE = KINETIC  PRE-EXP = 1.25E9   ACT-ENERGY = 95.09
  exponents: MS 1, WATER 1
```

Neither rate expression contains a catalyst concentration term. The 0.05 kmol/h of
`SULFU-01` fed with the methanol is inert decoration; delete it and nothing changes.

This matters for the ML project specifically, because it means **catalyst loading cannot
be a design variable**: the model is structurally incapable of responding to it. Sweep it
and you get a flat SHAP bar and a misleading conclusion.

Fix: either add `SULFU-01` to the rate expression with exponent 1 and refit the
pre-exponential to preserve the base-case rate, or move to a solid catalyst (see 2.4),
where Aspen's catalyst-weight basis handles loading properly.

*Outcome: the solid-catalyst reading was adopted, with per-stage liquid holdup
representing catalyst loading, which makes holdup a meaningful design variable.*

### 2.4 The reactive zone spans the condenser and the reboiler

```
REAC-STAGES  REAC-STAGE1 = 1  REAC-STAGE2 = 36
HOLD-UP      HOLD-STAGE1 = 1  HOLD-STAGE2 = 36  LHLDP = 2 kmol/stage
```

Stage 1 is the total condenser and stage 36 is the reboiler. Neither holds catalyst in
any real column, and a uniform 2 kmol liquid holdup across all 36 stages including both
of those is not a physical specification.

Fix: confine the reactive zone to interior stages, with a rectifying section above, a
catalytic middle and a stripping section below. Something like reactive stages 5 to 30 of
36. This also makes the reactive-zone boundaries meaningful design variables, which the
ML study needs them to be.

*Outcome: this proved to be the single most consequential finding in the audit. Confining
the zone to stages 2 to 35 costs 15 percentage points of product purity.*

---

## 3. Priority 2: the economic conclusion does not hold up

### 3.1 Both separators are black boxes that do the hardest job for free

```
BLOCK SEP2 SEP2 : PARAM-STREAM = SEPT  COMPS = MEOH  FRACS = 0.99
```

`SEP` and `SEP2` are `Sep2` component splitters. They are not equipment. They take a
specified split, 99% of the methanol recovered, with no energy consumption, no capital
cost, no driving force and no separation mechanism.

The entire closed-loop advantage, and therefore the 3.6-year payback the project
concludes with, rests on recovering methanol for free. Replace those blocks with real
units and the recycle costs real duty and real capital, and the open-versus-closed
comparison has to be redone.

Fix: replace each `Sep2` with the unit that would actually do the job. For the
methanol/water split that is a distillation column; they do not form an azeotrope, so it
is a straightforward separation, just not a free one. Size it, cost it, and let the TEA
see it. This is the single change that most affects whether the project's headline
economic claim survives.

*Outcome: not fully fixable. The COM variable tree cannot create blocks, so the
separators are charged for analytically instead. This remains the largest open
distortion. See `docs/REALISM_FIXES.md` section 6.*

### 3.2 The plant is larger than the world market

Salicylic acid feed is 100 kmol/h. Even at 100% conversion and 100% recovery, methyl
salicylate output is bounded by:

```
100 kmol/h x 152.15 kg/kmol x 8000 h/yr  =  121,720 t/yr
```

Against that, the best figure I could find for the global pharmaceutical-grade methyl
salicylate market is roughly 40,000 t/yr. That is a single market-research vendor
estimate from 2025, so it should be treated as indicative rather than authoritative. The
plant as specified would produce around three times the world market, and consume a
quantity of salicylic acid comparable to global production, most of which goes to
aspirin.

Fix: scale the basis to something defensible. 5,000 to 15,000 t/yr of MS is a plausible
single-plant size, implying roughly 5 to 12 kmol/h of SA rather than 100. The flowsheet
structure does not change, only the basis does. The target market share should then be
stated explicitly in the report.

This one is worth taking seriously because it is the kind of question that gets asked
first in a viva and has no good answer if it has not been thought about.

### 3.3 The reported revenue and the reported conversion contradict each other

**Now confirmed by running the model.** The measured product rate is 95.71 kmol/h of MS
in `COL4T` from 100 kmol/h of SA, a 95.7% overall yield, which matches the reported
conversion. With the model's own `OPER_YEAR = 8766 h`:

```
95.71 kmol/h x 152.15 kg/kmol x 8766 h/yr  =  127,650 t/yr
127,650 t/yr x $5/kg                        =  $638 million/yr
```

The project reports $67.05M/yr. The discrepancy is a factor of 9.5, and it is not
explained by conversion or recovery, since those check out. Something in the APEA costing
run used a different basis: a different price, a different operating time, or `COL4T` not
being the stream it was told to price.

Fix: open the Aspen Process Economic Analyzer scenario and check which stream it prices,
at what rate, and over how many hours. One of those three is the culprit. Until it is
found, neither the $67.05M nor the 3.6-year payback can be quoted.

Note also that the model's `OPER_YEAR` is 8766 h/yr, which is continuous operation with
no downtime at all. A real plant runs 8000 to 8400 h. `config/economics.yaml` uses 8766
to match the model, but the report should justify or reduce it.

### 3.4 No pressure drop in the reactive column

`COL-RD` has `PRES1 = 2 bar` and no pressure-drop specification. Only `COL4` carries
`STATIC-DP = YES`. A 36-stage column operates with a real pressure gradient, which raises
the bottoms temperature, and the bottoms is where the thermal-degradation risk lives
(see 4.1).

Fix: specify a per-stage pressure drop, 0.3 to 0.7 kPa/tray being typical, or turn on the
rating-based calculation.

*Outcome: 0.0068 bar/stage applied, which also forced the feed-pressure correction.*

---

## 4. Priority 3: missing chemistry and missing unit operations

### 4.1 Side reactions absent from the model

Only the forward and reverse esterification are included. At the temperatures and acid
concentrations in this column, at least three others are real:

| Reaction | Condition | Consequence |
|---|---|---|
| SA decarboxylation to phenol + CO2 | significant above ~200 degC | yield loss, phenol contaminates product, CO2 in overhead |
| Methanol dehydration to dimethyl ether | strong acid, elevated T | methanol loss, non-condensable in overhead |
| Sulfonation of the aromatic ring | H2SO4, high T | coloured impurities, product off-spec |

**Measured, and this concern does not apply to the reactive column.** `COL-RD` bottoms
runs at 128.9 degC, read from `BOTTOM_TEMP`. The `B_TEMP` node returns 1 and is not the
bottoms temperature, which is a trap worth knowing about. 128.9 degC is comfortably below
the ~200 degC where decarboxylation becomes significant, so phenol formation can be set
aside with a one-line justification rather than modelled.

Dimethyl ether formation and sulfonation remain possible with H2SO4 present, but both are
slow at 129 degC. The honest position is to state the bottoms temperature and argue the
side reactions are negligible at it, which is now a defensible claim backed by a number.

*Note: this finding applies to COL-RD only. COL4 was later found to run its bottoms at
254.8 degC, well above the decarboxylation threshold, which is a genuine instance of the
same concern. See `docs/REALISM_FIXES.md` section 3.6.*

### 4.2 No catalyst removal, no product finishing, no wastewater

Homogeneous H2SO4 travels with the liquid and leaves in the product streams. Methyl
salicylate for pharmaceutical or flavour use has tight acid and colour specs. A real
plant needs neutralisation and a water wash, and then has a salt-laden aqueous effluent
to deal with. None of this is in the flowsheet, so none of it is in the capital or
operating cost.

Fix: at minimum, acknowledge it in the report with an order-of-magnitude cost allowance.
Better, add a neutralisation and wash section. Best, and this is the genuinely
interesting option, switch to a solid acid catalyst such as Amberlyst-15 in catalytic
structured packing. That removes the neutralisation section entirely, eliminates the
corrosion problem, eliminates sulfonation, and makes catalyst loading a real design
variable with a proper catalyst-weight basis. It is also what modern
reactive-distillation practice actually does.

The trade-off is worth stating: a solid catalyst means a maximum operating temperature
around 120 degC for Amberlyst-15, which constrains column pressure and may require more
stages or more holdup to hit the same conversion. That constraint is itself a good thing
for the ML study, because it makes the optimisation non-trivial.

### 4.3 Tray sizing not configured

Every `DIAM*` node in `COL-RD` reads 0, so no column diameter exists and capital cost
cannot respond to throughput. Already worked around in `Economics.estimate_diameter`, but
configuring Blocks > COL-RD > Tray Sizing in Aspen supersedes the estimate and should be
done before final numbers.

---

## 5. Suggested order of work

Each step is independently checkable, and the first three are quick.

| # | Change | Effort | What it affects |
|---|---|---|---|
| 1 | Estimate missing binary parameters with UNIFAC | 10 min | everything, so do this first |
| 2 | Confine reactive stages to the column interior | 10 min | conversion, makes zone a real variable |
| 3 | Add column pressure drop | 10 min | bottoms temperature, degradation risk |
| 4 | Run `06_basecase_report.py`, reconcile revenue vs conversion | 30 min | resolves 3.3 |
| 5 | Fix the SA feed | half day | physical validity |
| 6 | Put the catalyst into the rate expression, or switch to solid acid | half day | makes loading a real variable |
| 7 | Rescale the basis to 5,000-15,000 t/yr | half day | economic credibility |
| 8 | Replace `SEP`/`SEP2` with real columns | 1-2 days | the open-vs-closed conclusion |
| 9 | Add decarboxylation if bottoms runs hot | 1 day | yield realism |
| 10 | Tray sizing | 1 hour | capital cost accuracy |

Steps 1 to 4 are worth doing before anything else. They are cheap, and step 1 might have
moved the purity result enough to change what the rest of the work should target. In the
event it did not, which is itself a result.

---

## 6. Conclusions

1. **Physical validity can be audited without running the model.** Every finding here was
   established from the specification alone, at a point when no licence was available.
   Convergence tests the solver; it says nothing about whether the process exists.

2. **The most consequential defects were the least conspicuous.** Catalyst on the
   condenser and reboiler is a single line of specification and it carries 15 percentage
   points of the headline purity.

3. **Two of my own findings were wrong and are corrected in place.** The binary-parameter
   count was overstated from reading the backup file rather than the live model, and I
   predicted a substantial purity effect that did not materialise. Both are recorded here
   rather than quietly fixed, because the revised versions are stronger claims than the
   originals.

4. **The economic conclusion of the original project cannot be quoted as it stands.** The
   reported revenue disagrees with the reported conversion by a factor of 9.5, the
   closed-loop advantage rests on two unbuildable blocks, and the plant is roughly three
   times the world market.

5. **The audit improves the ML project rather than threatening it.** A surrogate over a
   model with no interaction parameters, an inert catalyst and free separation would be a
   well-executed study of a fiction. Fixing items 2.1, 2.3, 2.4 and 3.3 also gives the
   optimisation something real to work on: with the reactive zone confined to the interior
   its boundaries become meaningful integer design variables, and with holdup standing in
   for catalyst loading it becomes a variable the model can respond to. The Pareto front
   gets more interesting, not less.

6. **None of the automation work is invalidated.** The COM wrapper, the DOE, the surrogate
   and the optimiser are all independent of these changes. Only
   `config/flowsheet_closed.yaml` needs updating, and only if block or stream names change.

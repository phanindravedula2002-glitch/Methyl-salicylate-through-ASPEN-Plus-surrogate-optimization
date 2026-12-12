# Simulation audit: what had to be fixed before the ML layer

Audit of `Paaji.bkp` (closed loop) against real-process requirements, 2026-12-10.

Every finding below was read straight out of the model definition. None of them needs a
converged run to establish, which is rather the point. A flowsheet can converge
beautifully and still be describing something that cannot be built.

Status: the licence came back and the model has now been run. Base-case results are in
[BASECASE_RESULTS.md](BASECASE_RESULTS.md), and items 1.1, 2.3, 3.1 and 3.3 below have
been updated with measured data. Two of them were wrong as first written. A converged
closed-loop case takes about 8 seconds, which puts a 2000-case sweep at roughly 4 to 5
hours rather than the 6 to 30 I had estimated.

---

## Priority 1: the model is not physically valid as written

### 1.1 Every binary pair involving the product has no UNIQUAC parameters (fixed, impact measured)

Corrected from the first draft of this audit. I originally wrote "nine of ten pairs
missing", going off the single `BPVAL` entry stored in the backup file. The live model
actually retrieves four entries from the databanks:

```
MEOH WATER    APV150 VLE-IG
MEOH SA       APV150 LLE-ASPEN
WATER SA      APV150 LLE-ASPEN
WATER WATER   APV150 VLE-IG      (self-pair, carries nothing)
```

So three real pairs, not one. The substance of the finding survives and is actually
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
| MS mass purity | 0.9519 | 0.9478 | −0.43% |
| MS mole purity | 0.9155 | 0.9085 | −0.76% |
| MS product, kmol/h | 95.71 | 95.33 | −0.40% |
| SA in product, kmol/h | 4.28 | 4.64 | +8.6% |
| MeOH in product, kmol/h | 4.16 | 4.59 | +10.2% |
| RD bottoms T, °C | 129.1 | 125.5 | −2.8% |
| COL4 reboiler duty | 1,778,121 | 1,812,839 | +2.0% |

I predicted this would move the purity substantially and it did not: 95.19% to 94.78% by
mass. The likely reason is that this is a wide-boiling separation. Methyl salicylate
boils at 222 °C against methanol at 65 °C and water at 100 °C, so the splits are driven
by vapour pressure differences that activity coefficients barely perturb.
Activity-coefficient models matter most for close-boiling and azeotropic systems, and
this is neither.

It was still worth doing, for two reasons. The impurity flows move by 9 to 10%, which is
what a purity spec is actually sensitive to, and the result turns an unexamined gap into
a quantified statement I can defend. The report can now say that pairs involving methyl
salicylate are UNIFAC-estimated with the remainder from APV150, and that the effect on
product purity is 0.4 percentage points. That is a much better position than having the
question asked in a viva and not knowing.

Still worth doing if time allows: find experimental VLE data for methanol / methyl
salicylate and regress against it, rather than relying on UNIFAC estimation.

### 1.2 The salicylic acid feed is specified as a liquid at a temperature where it is a solid

```
STREAM MATERIAL SA   TEMP = 63 C   PRES = 2 bar   TOTAL = 100 kmol/h   (100% SA)
DEF-STREAMS  SCLASS = CONVEN
```

Salicylic acid melts at 158.6 °C, so a pure SA stream at 63 °C is a crystalline solid.
The stream class is `CONVEN`, which has no solid substream, so Aspen models it as a
liquid without complaint and the flowsheet converges happily.

Fixes, in order of preference:

1. Feed SA dissolved in methanol. This is what the real process does, and it solves the
   problem physically rather than numerically: combine the two feeds into one solution
   stream entering the reactive zone. It also gives a genuine engineering reason for the
   methanol excess, which strengthens the design narrative.
2. Feed SA as a melt above 160 °C and account for the heater duty. Honest, though a melt
   feed of an acid that decarboxylates near 200 °C is an operability problem in itself.
3. Switch the stream class to `MIXCISLD` and model dissolution explicitly. Most
   rigorous, most work, and probably more than the project needs.

Whichever you choose, state the solubility limit of SA in methanol at the feed
temperature and check your stream is below it.

### 1.3 The catalyst has no effect on the reaction

```
REAC-DATA R-D-REACNO = 1  REACTYPE = KINETIC  PRE-EXP = 1.28E16  ACT-ENERGY = 135
  exponents: MEOH 1, SA 1
REAC-DATA R-D-REACNO = 2  REACTYPE = KINETIC  PRE-EXP = 1.25E9   ACT-ENERGY = 95.09
  exponents: MS 1, WATER 1
```

Neither rate expression contains a catalyst concentration term. The 0.05 kmol/h of
`SULFU-01` fed with the methanol is inert decoration. Delete it and nothing changes.

This matters for the ML project specifically, because it means catalyst loading cannot
be a design variable: the model is structurally incapable of responding to it. Sweep it
and you get a flat SHAP bar and a misleading conclusion.

Fix: either add `SULFU-01` to the rate expression with exponent 1 and refit the
pre-exponential to preserve the base-case rate, or move to a solid catalyst (see 1.4),
where Aspen's catalyst-weight basis handles loading properly.

### 1.4 The reactive zone spans the condenser and the reboiler

```
REAC-STAGES  REAC-STAGE1 = 1  REAC-STAGE2 = 36
HOLD-UP      HOLD-STAGE1 = 1  HOLD-STAGE2 = 36  LHLDP = 2 kmol/stage
```

Stage 1 is the total condenser and stage 36 is the reboiler. Neither one holds catalyst
in any real column, and a uniform 2 kmol liquid holdup on all 36 stages including both
of those is not a physical specification.

Fix: confine the reactive zone to interior stages, with a rectifying section above, a
catalytic middle and a stripping section below. Something like reactive stages 5 to 30
of 36. This also makes the reactive-zone boundaries meaningful design variables, which
the ML study needs them to be.

---

## Priority 2: the economic conclusion does not currently hold up

### 2.1 Both separators are black boxes that do the hardest job for free

```
BLOCK SEP2 SEP2 : PARAM-STREAM = SEPT  COMPS = MEOH  FRACS = 0.99
```

`SEP` and `SEP2` are `Sep2` component splitters. They are not equipment. They take a
specified split (99% of the methanol recovered) with no energy consumption, no capital
cost, no driving force and no separation mechanism.

The entire closed-loop advantage, and so the 3.6-year payback the project concludes
with, rests on recovering methanol for free. Replace those blocks with real units and
the recycle costs real duty and real capital, and the open-versus-closed comparison has
to be redone.

Fix: replace each `Sep2` with the unit that would actually do the job. For the
methanol/water split that is a distillation column. They do not form an azeotrope, so it
is a straightforward separation, just not a free one. Size it, cost it, and let the TEA
see it. This is the single change that most affects whether the project's headline
economic claim survives.

### 2.2 The plant is larger than the world market

Salicylic acid feed is 100 kmol/h. Even at 100% conversion and 100% recovery, methyl
salicylate output is bounded by:

```
100 kmol/h x 152.15 kg/kmol x 8000 h/yr  =  121,720 t/yr
```

Against that, the best figure I could find for the global pharmaceutical-grade methyl
salicylate market is roughly 40,000 t/yr (a single market-research vendor estimate from
2025, so treat it as indicative rather than authoritative). The plant as specified would
produce around three times the world market, and consume a quantity of salicylic acid
comparable to global production, most of which goes to aspirin.

Fix: scale the basis to something defensible. 5,000 to 15,000 t/yr of MS is a plausible
single-plant size, implying roughly 5 to 12 kmol/h of SA rather than 100. The flowsheet
structure does not change, only the basis does. Then state the target market share
explicitly in the report.

This one is worth taking seriously because it is the kind of question that gets asked
first in a viva and has no good answer if it has not been thought about.

### 2.3 The reported revenue and the reported conversion contradict each other

Now confirmed by running the model. The measured product rate is 95.71 kmol/h of MS in
`COL4T` from 100 kmol/h of SA, a 95.7% overall yield, which matches the reported
conversion. With the model's own `OPER_YEAR = 8766 h`:

```
95.71 kmol/h x 152.15 kg/kmol x 8766 h/yr  =  127,650 t/yr
127,650 t/yr x $5/kg                        =  $638 million/yr
```

The project reports $67.05M/yr. The discrepancy is a factor of 9.5, and it is not
explained by conversion or recovery, since those check out. Something in the APEA
costing run used a different basis: a different price, a different operating time, or
`COL4T` not being the stream it was told to price.

Fix: open the Aspen Process Economic Analyzer scenario and check which stream it prices,
at what rate, and over how many hours. One of those three is the culprit. Until it is
found, neither the $67.05M nor the 3.6-year payback can be quoted.

Note also that the model's `OPER_YEAR` is 8766 h/yr, which is continuous operation with
no downtime at all. A real plant runs 8000 to 8400 h. `config/economics.yaml` now uses
8766 to match the model, but the report should justify or reduce it.

### 2.4 No pressure drop in the reactive column

`COL-RD` has `PRES1 = 2 bar` and no pressure-drop specification. Only `COL4` carries
`STATIC-DP = YES`. A 36-stage column operates with a real pressure gradient, which
raises the bottoms temperature, and the bottoms is where the thermal-degradation risk
lives (see 3.1).

Fix: specify a per-stage pressure drop (0.3 to 0.7 kPa/tray is typical) or turn on the
rating-based calculation.

---

## Priority 3: missing chemistry and missing unit operations

### 3.1 Side reactions absent from the model

Only the forward and reverse esterification are included. At the temperatures and acid
concentrations in this column, at least three others are real:

| Reaction | Condition | Consequence |
|---|---|---|
| SA decarboxylation to phenol + CO2 | significant above ~200 °C | yield loss, phenol contaminates product, CO2 in overhead |
| Methanol dehydration to dimethyl ether | strong acid, elevated T | methanol loss, non-condensable in overhead |
| Sulfonation of the aromatic ring | H2SO4, high T | coloured impurities, product off-spec |

Measured, and this concern does not apply. `COL-RD` bottoms runs at 128.9 °C, read from
`BOTTOM_TEMP`. (The `B_TEMP` node returns 1 and is not the bottoms temperature, which is
a trap worth knowing about.) That is comfortably below the ~200 °C where decarboxylation
becomes significant, so phenol formation can be set aside with a one-line justification
rather than modelled.

Dimethyl ether formation and sulfonation remain possible with H2SO4 present, but both
are slow at 129 °C. The honest position is to state the bottoms temperature and argue
the side reactions are negligible at it, which is now a defensible claim backed by a
number.

### 3.2 No catalyst removal, no product finishing, no wastewater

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
around 120 °C for Amberlyst-15, which constrains column pressure and may require more
stages or more holdup to hit the same conversion. That constraint is itself a good thing
for the ML study, because it makes the optimisation non-trivial.

### 3.3 Tray sizing not configured

Every `DIAM*` node in `COL-RD` reads 0, so no column diameter exists and capital cost
cannot respond to throughput. Already worked around in `Economics.estimate_diameter`,
but configuring Blocks > COL-RD > Tray Sizing in Aspen supersedes the estimate and
should be done before final numbers.

---

## Suggested order of work

Each step is independently checkable, and the first three are quick.

| # | Change | Effort | What it affects |
|---|---|---|---|
| 1 | Estimate missing binary parameters with UNIFAC | 10 min | everything, so do this first |
| 2 | Confine reactive stages to the column interior | 10 min | conversion, makes zone a real variable |
| 3 | Add column pressure drop | 10 min | bottoms temperature, degradation risk |
| 4 | Run `06_basecase_report.py`, reconcile revenue vs conversion | 30 min | resolves 2.3 |
| 5 | Fix the SA feed (dissolve in methanol) | half day | physical validity |
| 6 | Put the catalyst into the rate expression, or switch to solid acid | half day | makes loading a real variable |
| 7 | Rescale the basis to 5,000-15,000 t/yr | half day | economic credibility |
| 8 | Replace `SEP`/`SEP2` with real columns | 1-2 days | the open-vs-closed conclusion |
| 9 | Add decarboxylation if bottoms runs hot | 1 day | yield realism |
| 10 | Tray sizing | 1 hour | capital cost accuracy |

Steps 1 to 4 are worth doing before anything else. They are cheap, and step 1 might move
the purity result enough to change what the rest of the work should target.

## What this does to the ML project

It improves it. A surrogate built over a model with no interaction parameters, an inert
catalyst and free separation would be a well-executed study of a fiction, and that is
exactly the criticism these projects attract.

Fixing items 1, 2, 4 and 6 also gives the optimisation something real to chew on. With a
solid catalyst there is a genuine temperature ceiling fighting against conversion, with
real separators there is a real energy cost to recycling, and with the reactive zone
confined to the interior its boundaries become meaningful integer design variables. The
Pareto front gets more interesting, not less.

None of the automation work is wasted either. The COM wrapper, the DOE, the surrogate
and the optimiser are all independent of these changes. Only
`config/flowsheet_closed.yaml` needs updating, and only if block or stream names change.

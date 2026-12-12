# Driving Aspen Plus from Python

## The connection

```python
import win32com.client as win32
app = win32.Dispatch("Apwn.Document")      # version-agnostic ProgID
app.InitFromArchive2(r"C:\path\to\model.bkp")
app.Visible = 0
app.SuppressDialogs = 1
```

`Apwn.Document` binds to whatever Aspen Plus version is registered. To pin a version,
use the explicit ProgID, for example `Apwn.Document.38.0` for V12.

`.apwz` is a zip archive and the COM server cannot open it. `mesa_ml.aspen.unpack_apwz`
extracts the `.bkp` first, and the backend does this automatically.

## Reading and writing variables

Everything is addressed through the variable tree:

```python
node = app.Tree.FindNode(r"\Data\Blocks\COL-RD\Input\BASIS_RR")
node.Value = 2.6
```

`FindNode` returns `None` for a path that does not exist. It does not raise. This is the
single biggest source of silent failure in Aspen automation: a typo in an input path
means the variable never changes, and the sweep hands you the base case a thousand times
over. `scripts/00_probe_variables.py` exists to catch exactly that, and it should be run
once against your own file before any sweep.

To find the real path for a variable, open the flowsheet in Aspen, go to Customize >
Variable Explorer, navigate to the field and read the path off the status bar. Or
right-click the field in the form and choose Variable path.

## Paths used here

Verified 2026-12-10 against `Paaji.bkp` on Aspen Plus V14 (`Apwn.Document.41.0`).
`scripts/00_probe_variables.py` reports 34/34 resolved.

| Purpose | Path |
|---|---|
| RD stage count | `\Data\Blocks\COL-RD\Input\NSTAGE` |
| Reflux ratio | `\Data\Blocks\COL-RD\Input\BASIS_RR` |
| Distillate rate | `\Data\Blocks\COL-RD\Input\BASIS_D` |
| Stage-1 pressure | `\Data\Blocks\COL-RD\Input\PRES1` |
| Feed stage | `\Data\Blocks\COL-RD\Input\FEED_STAGE\MEOH` |
| Reactive zone | `\Data\Blocks\COL-RD\Input\REAC_STAGE1\#0`, `...\REAC_STAGE2\#0` |
| Reaction set id | `\Data\Blocks\COL-RD\Input\REACID\#0` (= `R-1`) |
| Stage holdup | `\Data\Blocks\COL-RD\Input\LHLDP\#0` |
| Outer-loop limit | `\Data\Blocks\COL-RD\Input\MAXOL` |
| Stream total flow | `\Data\Streams\MEOH\Input\TOTFLOW\MIXED` |
| Product mole fraction | `\Data\Streams\COL4T\Output\MOLEFRAC\MIXED\MS` |
| Reboiler duty | `\Data\Blocks\COL-RD\Output\REB_DUTY` |
| Block status | `\Data\Blocks\COL-RD\Output\BLKSTAT` |
| Global run status | `\Data\Results Summary\Run-Status\Output\UOSSTAT2` |

### What the probe actually caught

Four of the paths I had written out of the `.bkp` text were wrong, and all four were
indexed collections, which is exactly the category worth distrusting:

| Guessed | Correct |
|---|---|
| `...\Input\RXN_STAGE1\1` | `...\Input\REAC_STAGE1\#0` |
| `...\Input\RXN_STAGE2\1` | `...\Input\REAC_STAGE2\#0` |
| `...\Input\LHLDP\1` | `...\Input\LHLDP\#0` |
| `...\Output\DIAM4\1` | `...\Output\DIAM4` (scalar, not indexed) |

Two lessons worth keeping. The keyword in the `.bkp` file (`REAC-STAGES`) is not the
node name in the variable tree, and collection indices are `#0`-based with a literal
`#`, not `1`-based. Use `scripts/00b_explore_tree.py` to walk the tree when the probe
reports something missing:

```bash
python scripts/00b_explore_tree.py --node "\Data\Blocks\COL-RD\Input" --match REAC
python scripts/00b_explore_tree.py --node "\Data\Blocks\COL-RD\Input\LHLDP" --depth 2
```

### Tray sizing is not configured

Every `DIAM*` node in `COL-RD` reads 0, because tray sizing was never set up in these
models. So column diameter cannot be read from Aspen, and capital cost would otherwise
be independent of throughput, with every design costed as the same column.
`Economics.estimate_diameter` fills the gap from the vapour load at a 1.2 m/s flooding
velocity, giving 1.27 m for the base case. It defers to the Aspen value whenever that is
present and non-zero, so configuring Blocks > COL-RD > Tray Sizing in Aspen and
re-sweeping supersedes the estimate automatically. Worth doing before the final numbers
go into a report.

## Running a case

```python
app.Reinit()          # discard the previous solution
app.Engine.Run2()     # non-blocking
while app.Engine.IsRunning == 1:
    time.sleep(0.2)
```

`Reinit()` makes results reproducible and independent of run order. It costs time,
because every case then starts cold rather than from the previous converged solution. If
your sweep is too slow, setting `reinit_each_case: false` in the flowsheet YAML lets
Aspen warm-start, which is faster, but results then depend on the order the cases were
run in. That is a real problem for a training set, so keep it on unless you have a
reason not to.

## Convergence status

`BLKSTAT` follows the Aspen convention: 0 is normal, negative values are errors and
positive values are warnings. Treating warnings as success is a judgement call, and
`accept_status` in the YAML makes that explicit instead of burying it in code.

Always check the outputs as well. A block can report status 0 while a downstream node
returns `None`, because the result was never written.

## Stability over a long sweep

Aspen leaks memory and eventually wedges, somewhere in the low thousands of sequential
runs. There are two defences built in:

- `restart_every: 150` tears the session down and reopens it on a schedule;
- any COM exception triggers `_recover()`, which restarts and continues.

Combined with the checkpointing in `runner.py`, a crash costs at most `checkpoint_every`
cases, and a resumed run skips everything already on disk.

## Expect this to be the slow part

A rigorous RD case with a recycle takes on the order of 10 to 60 seconds, so two
thousand cases is roughly 6 to 30 hours of wall clock. Launch it overnight with the
machine's sleep settings disabled.

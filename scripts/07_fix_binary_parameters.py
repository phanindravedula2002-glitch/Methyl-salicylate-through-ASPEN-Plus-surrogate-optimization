"""Turn on UNIFAC estimation for the missing UNIQUAC pairs, and measure what it changes.

The model ships with
    \\Data\\Properties\\Parameters\\Binary Interaction\\UNIQ-1\\Input\\ESTIMATE\\UNIQ = NO
so Aspen uses only the pairs it found in the APV150 databanks and silently treats
every other pair as having zero interaction parameters. Every pair involving the
product, methyl salicylate, falls in that second group -- which means the reported
product purity is computed with essentially ideal-solution thermodynamics for the
separations that produce it.

This script runs the flowsheet before and after flipping that switch and prints the
two side by side, so the effect is measured rather than assumed.

It works on the unpacked copy under TEMP, never on the original .apwz. Pass
--save-as to write the corrected model somewhere you choose.
"""

import argparse
import shutil
import time
from pathlib import Path

import _bootstrap  # noqa: F401

from mesa_ml.aspen import AspenBackend

B = chr(92)
UNIQ = B + r"Data\Properties\Parameters\Binary Interaction\UNIQ-1\Input"
ESTIMATE_SWITCH = UNIQ + B + r"ESTIMATE\UNIQ"
BDBANK2 = UNIQ + B + r"BDBANK2\UNIQ"

PROBES = [
    ("MS mole purity",      rf"\Data\Streams\COL4T\Output\MOLEFRAC\MIXED\MS", 4),
    ("MS mass purity",      rf"\Data\Streams\COL4T\Output\MASSFRAC\MIXED\MS", 4),
    ("MS product kmol/h",   rf"\Data\Streams\COL4T\Output\MOLEFLOW\MIXED\MS", 3),
    ("SA in product kmol/h", rf"\Data\Streams\COL4T\Output\MOLEFLOW\MIXED\SA", 3),
    ("MeOH in prod kmol/h", rf"\Data\Streams\COL4T\Output\MOLEFLOW\MIXED\MEOH", 3),
    ("H2O in prod kmol/h",  rf"\Data\Streams\COL4T\Output\MOLEFLOW\MIXED\WATER", 3),
    ("product total kmol/h", rf"\Data\Streams\COL4T\Output\MOLEFLMX\MIXED", 3),
    ("RD bottoms T, C",     rf"\Data\Blocks\COL-RD\Output\BOTTOM_TEMP", 2),
    ("RD top T, C",         rf"\Data\Blocks\COL-RD\Output\TOP_TEMP", 2),
    ("RD reboiler duty",    rf"\Data\Blocks\COL-RD\Output\REB_DUTY", 1),
    ("COL2 reboiler duty",  rf"\Data\Blocks\COL2\Output\REB_DUTY", 1),
    ("COL4 reboiler duty",  rf"\Data\Blocks\COL4\Output\REB_DUTY", 1),
    ("PMP2 recycle kmol/h", rf"\Data\Streams\PMP2\Output\MOLEFLMX\MIXED", 3),
    ("SEPT-C recyc kmol/h", rf"\Data\Streams\SEPT-C\Output\MOLEFLMX\MIXED", 3),
    ("RD BLKSTAT",          rf"\Data\Blocks\COL-RD\Output\BLKSTAT", 0),
    ("COL2 BLKSTAT",        rf"\Data\Blocks\COL2\Output\BLKSTAT", 0),
    ("COL4 BLKSTAT",        rf"\Data\Blocks\COL4\Output\BLKSTAT", 0),
]


def run(app, timeout=900):
    t0 = time.time()
    app.Engine.Run2()
    while app.Engine.IsRunning == 1:
        if time.time() - t0 > timeout:
            app.Engine.Stop()
            raise TimeoutError(f"run exceeded {timeout} s")
        time.sleep(0.5)
    return time.time() - t0


def snapshot(backend) -> dict:
    out = {}
    for label, path, _ in PROBES:
        v = backend.get(path)
        try:
            out[label] = float(v)
        except (TypeError, ValueError):
            out[label] = None
    return out


def pairs_in_databank(app) -> list:
    node = app.Tree.FindNode(BDBANK2)
    if node is None:
        return []
    try:
        return [(k.Name, k.Value) for k in node.Elements]
    except Exception:  # noqa: BLE001
        return []


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--flowsheet", default="config/flowsheet_closed.yaml")
    ap.add_argument("--save-as", default=None,
                    help="write the corrected model to this path (.bkp)")
    ap.add_argument("--timeout", type=int, default=900)
    args = ap.parse_args()

    backend = AspenBackend(args.flowsheet)
    with backend:
        app = backend._app

        print("UNIQUAC pairs retrieved from the databanks, as shipped:")
        before_pairs = pairs_in_databank(app)
        for name, source in before_pairs:
            print(f"    {name:<16} {source}")
        print(f"  -> {len(before_pairs)} pair entries\n")

        print("--- run 1: as shipped (ESTIMATE = NO) ---")
        secs = run(app, args.timeout)
        before = snapshot(backend)
        print(f"    converged in {secs:.0f} s\n")

        switch = app.Tree.FindNode(ESTIMATE_SWITCH)
        if switch is None:
            print("ESTIMATE switch not found -- cannot continue")
            return 2
        print(f"flipping ESTIMATE\\UNIQ: {switch.Value!r} -> 'YES'")
        switch.Value = "YES"

        print("\n--- run 2: UNIFAC-estimated missing pairs (ESTIMATE = YES) ---")
        app.Reinit()
        secs = run(app, args.timeout)
        after = snapshot(backend)
        print(f"    converged in {secs:.0f} s\n")

        after_pairs = pairs_in_databank(app)

        # ------------------------------------------------------------ report
        width = max(len(p[0]) for p in PROBES) + 2
        print("=" * (width + 40))
        print(f"{'quantity'.ljust(width)}{'as shipped':>13}{'estimated':>13}{'change':>13}")
        print("=" * (width + 40))
        for label, _, digits in PROBES:
            b, a = before.get(label), after.get(label)
            if b is None or a is None:
                print(f"{label.ljust(width)}{str(b):>13}{str(a):>13}{'':>13}")
                continue
            delta = a - b
            if abs(b) > 1e-12:
                change = f"{100 * delta / abs(b):+.2f}%"
            else:
                change = f"{delta:+.4g}"
            print(f"{label.ljust(width)}{round(b, digits):>13}"
                  f"{round(a, digits):>13}{change:>13}")
        print("=" * (width + 40))

        if len(after_pairs) != len(before_pairs):
            print(f"\npair entries: {len(before_pairs)} -> {len(after_pairs)}")

        mb, ma = before.get("MS mass purity"), after.get("MS mass purity")
        if mb and ma:
            print(f"\nThe project reports 95-96% purity. As shipped this model gives "
                  f"{100 * mb:.2f}% MS by mass;\nwith the missing pairs estimated it gives "
                  f"{100 * ma:.2f}%.")
            if abs(ma - mb) < 0.005:
                print("The two agree closely, so the missing parameters were not "
                      "distorting the\nheadline result -- worth stating explicitly in "
                      "the report rather than leaving\nthe gap unexplained.")
            else:
                print("The difference is material. The estimated-parameter figure is "
                      "the defensible\none, and the report should quote it.")

        if args.save_as:
            dest = Path(args.save_as).resolve()
            dest.parent.mkdir(parents=True, exist_ok=True)
            app.SaveAs(str(dest))
            print(f"\ncorrected model saved to {dest}")
            print("The original .apwz was never modified.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

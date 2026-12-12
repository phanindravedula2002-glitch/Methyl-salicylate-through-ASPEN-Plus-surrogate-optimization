"""Can a new unit-operation block be created through the COM variable tree?

Replacing the SEP/SEP2 ideal splitters with real distillation columns means
adding blocks and rewiring streams. The variable tree is built for editing
values of things that already exist; whether it can create a block is the
question that decides if this fix is scriptable or has to be done in the GUI.

Nothing here is saved -- the session is closed without writing.
"""

import argparse

import _bootstrap  # noqa: F401

from mesa_ml.aspen import AspenBackend

B = chr(92)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--flowsheet", required=True)
    args = ap.parse_args()

    be = AspenBackend(args.flowsheet)
    be.open()
    try:
        blocks = be._node(B + "Data" + B + "Blocks")
        print("Elements collection type:", type(blocks.Elements))
        print("Methods/attrs on Elements:")
        print(" ", [a for a in dir(blocks.Elements) if not a.startswith("_")])

        for method, sig in (
            ("Add", ("TESTCOL",)),
            ("Add", ("TESTCOL", "RadFrac")),
            ("AddEx", ("TESTCOL", "RadFrac")),
        ):
            try:
                fn = getattr(blocks.Elements, method)
            except AttributeError:
                print(f"  no .{method}")
                continue
            try:
                fn(*sig)
                print(f"  .{method}{sig} SUCCEEDED")
                names = [c.Name for c in blocks.Elements]
                print("   blocks now:", names)
                break
            except Exception as exc:  # noqa: BLE001
                print(f"  .{method}{sig} failed: {exc}")
    finally:
        be.close()


if __name__ == "__main__":
    main()

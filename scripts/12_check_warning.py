"""Read the block messages after applying the zone + pressure fixes.

BLKSTAT = 2 on COL-RD only appeared once the pressure drop was added, so the
message text is the thing that tells me whether it is a real design problem
(flooding, a dried-out stage) or just a convergence grumble.
"""

import argparse

import _bootstrap  # noqa: F401

from mesa_ml.aspen import AspenBackend

B = chr(92)


def p(*parts):
    return B + B.join(parts)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--flowsheet", required=True)
    ap.add_argument("--dp-stage", type=float, default=0.0068)
    args = ap.parse_args()

    be = AspenBackend(args.flowsheet)
    be.open()
    try:
        n = int(be.get(p("Data", "Blocks", "COL-RD", "Input", "NSTAGE")))
        be.set(p("Data", "Blocks", "COL-RD", "Input", "REAC_STAGE1", "#0"), 2)
        be.set(p("Data", "Blocks", "COL-RD", "Input", "REAC_STAGE2", "#0"), n - 1)
        be.set(p("Data", "Blocks", "COL-RD", "Input", "HOLD_STAGE1", "#0"), 2)
        be.set(p("Data", "Blocks", "COL-RD", "Input", "HOLD_STAGE2", "#0"), n - 1)
        be.set(p("Data", "Blocks", "COL-RD", "Input", "DP_STAGE"), args.dp_stage)

        be._app.Reinit()
        be._app.Engine.Run2()

        for blk in ("COL-RD", "COL2", "COL4"):
            print(f"--- {blk} ---")
            print("  BLKSTAT:", be.get(p("Data", "Blocks", blk, "Output", "BLKSTAT")))
            try:
                node = be._node(p("Data", "Blocks", blk, "Output", "BLKMSG"))
                print("  BLKMSG:", repr(node.Value))
            except Exception as exc:  # noqa: BLE001
                print("  BLKMSG unreadable:", exc)

        print("\n--- pressure / temperature profile, COL-RD ---")
        print(f"{'stage':>6s}{'P bar':>10s}{'T C':>10s}")
        for s in range(1, n + 1):
            try:
                pr = be.get(p("Data", "Blocks", "COL-RD", "Output", "PRES_OUT", str(s)))
                t = be.get(p("Data", "Blocks", "COL-RD", "Output", "B_TEMP", str(s)))
                print(f"{s:>6d}{pr:>10.4f}{t:>10.2f}")
            except Exception:  # noqa: BLE001
                pass
    finally:
        be.close()


if __name__ == "__main__":
    main()

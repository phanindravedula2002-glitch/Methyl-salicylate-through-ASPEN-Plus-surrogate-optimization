"""Dump every spec the realism fixes need, from one Aspen session.

Reading these through the COM tree rather than the .bkp text avoids guessing at
Aspen's file format, and one session is far cheaper than one per question.

    python scripts/09_inspect_model.py --flowsheet config/flowsheet_closed.yaml
"""

import argparse

import _bootstrap  # noqa: F401

from mesa_ml.aspen import AspenBackend


def show(be, label, path):
    try:
        print(f"  {label:34s} {be.get(path)!r}")
    except Exception as exc:  # noqa: BLE001
        print(f"  {label:34s} <unreadable: {type(exc).__name__}>")


def children(be, path, depth=1, indent="    "):
    """Print the names (and values) directly under a node."""
    try:
        node = be._node(path)
    except Exception as exc:  # noqa: BLE001
        print(f"{indent}<no node {path}: {exc}>")
        return
    try:
        elems = list(node.Elements)
    except Exception:  # noqa: BLE001
        print(f"{indent}<leaf>")
        return
    for child in elems:
        try:
            name = child.Name
        except Exception:  # noqa: BLE001
            continue
        try:
            val = child.Value
        except Exception:  # noqa: BLE001
            val = None
        print(f"{indent}{name:30s} {val!r}")
        if depth > 1:
            children(be, f"{path}\\{name}", depth - 1, indent + "  ")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--flowsheet", required=True)
    args = ap.parse_args()

    be = AspenBackend(args.flowsheet)
    be.open()
    try:
        print("\n=== COMPONENTS ===")
        children(be, r"\Data\Components\Specifications\Input\TYPE")

        print("\n=== COL-RD: column geometry and pressure ===")
        for label, path in [
            ("NSTAGE", r"\Data\Blocks\COL-RD\Input\NSTAGE"),
            ("NSTAGEMAX", r"\Data\Blocks\COL-RD\Input\NSTAGEMAX"),
            ("REAC_STAGE1", "\\Data\\Blocks\\COL-RD\\Input\\REAC_STAGE1\\#0"),
            ("REAC_STAGE2", "\\Data\\Blocks\\COL-RD\\Input\\REAC_STAGE2\\#0"),
            ("PRES1 (condenser P)", r"\Data\Blocks\COL-RD\Input\PRES1"),
            ("PRES2", r"\Data\Blocks\COL-RD\Input\PRES2"),
            ("DP_COL", r"\Data\Blocks\COL-RD\Input\DP_COL"),
            ("DP_STAGE", r"\Data\Blocks\COL-RD\Input\DP_STAGE"),
            ("DPTOT", r"\Data\Blocks\COL-RD\Input\DPTOT"),
            ("CONDENSER", r"\Data\Blocks\COL-RD\Input\CONDENSER"),
            ("REBOILER", r"\Data\Blocks\COL-RD\Input\REBOILER"),
            ("BASIS_RR", r"\Data\Blocks\COL-RD\Input\BASIS_RR"),
            ("D:F", r"\Data\Blocks\COL-RD\Input\BASIS_D:F"),
        ]:
            show(be, label, path)

        print("\n  -- all COL-RD Input node names (pressure/reaction/sizing) --")
        try:
            node = be._node(r"\Data\Blocks\COL-RD\Input")
            names = sorted(c.Name for c in node.Elements)
            for kw in ("PRES", "DP", "P_", "REAC", "RXN", "HOLD", "LHLDP", "DIAM", "SIZ", "TRAY", "PACK"):
                hit = [n for n in names if kw in n.upper()]
                if hit:
                    print(f"    {kw:6s} -> {hit}")
        except Exception as exc:  # noqa: BLE001
            print(f"    <could not list: {exc}>")

        print("\n=== REACTIONS ===")
        children(be, r"\Data\Reactions\Reactions", depth=2)

        print("\n=== FEED STREAMS ===")
        for stream in ("SA", "MEOH"):
            print(f"  -- {stream} --")
            for label, sub in [
                ("TEMP", "TEMP\\MIXED"),
                ("PRES", "PRES\\MIXED"),
                ("TOTFLOW", "TOTFLOW\\MIXED"),
                ("VFRAC", "VFRAC\\MIXED"),
            ]:
                show(be, f"{stream}.{label}", f"\\Data\\Streams\\{stream}\\Input\\{sub}")
            children(be, f"\\Data\\Streams\\{stream}\\Input\\FLOW\\MIXED", indent="      ")

        print("\n=== SEPARATOR BLOCKS ===")
        for blk in ("SEP", "SEP2"):
            print(f"  -- {blk} --")
            children(be, f"\\Data\\Blocks\\{blk}\\Input", indent="      ")

        print("\n=== BLOCK INVENTORY ===")
        children(be, r"\Data\Blocks")

        print("\n=== STREAM INVENTORY ===")
        children(be, r"\Data\Streams")
    finally:
        be.close()


if __name__ == "__main__":
    main()

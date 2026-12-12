"""Second-pass inspection: reaction kinetics and separator split fractions.

The first pass (09) showed FRACS and the reaction set exist but printed only their
root nodes. These are indexed collections, so they need walking.
"""

import argparse

import _bootstrap  # noqa: F401

from mesa_ml.aspen import AspenBackend


def walk(be, path, depth=4, indent="  "):
    try:
        node = be._node(path)
    except Exception as exc:  # noqa: BLE001
        print(f"{indent}<no node {path}: {exc}>")
        return
    try:
        elems = list(node.Elements)
    except Exception:  # noqa: BLE001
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
        if val is not None or depth > 1:
            print(f"{indent}{name:28s} {val!r}")
        if depth > 1:
            walk(be, f"{path}\\{name}", depth - 1, indent + "  ")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--flowsheet", required=True)
    args = ap.parse_args()

    be = AspenBackend(args.flowsheet)
    be.open()
    try:
        print("=== REACTION R-1 INPUT ===")
        walk(be, r"\Data\Reactions\Reactions\R-1\Input", depth=4)

        print("\n=== SEP split fractions ===")
        walk(be, r"\Data\Blocks\SEP\Input\FRACS", depth=3)
        print("\n=== SEP2 split fractions ===")
        walk(be, r"\Data\Blocks\SEP2\Input\FRACS", depth=3)

        print("\n=== Block types ===")
        for blk in ("SEP", "SEP2", "COL2", "COL4", "COOLER"):
            for attr in ("BLKTYPE", "MODELTYPE"):
                try:
                    print(f"  {blk}.{attr} = {be.get(chr(92) + 'Data' + chr(92) + 'Blocks' + chr(92) + blk + chr(92) + attr)!r}")
                except Exception:  # noqa: BLE001
                    pass

        print("\n=== COL2 / COL4 key specs ===")
        for blk in ("COL2", "COL4"):
            for v in ("NSTAGE", "PRES1", "BASIS_RR", "BASIS_D:F", "D:F", "CONDENSER", "REBOILER"):
                try:
                    print(f"  {blk}.{v:12s} {be.get(f'{chr(92)}Data{chr(92)}Blocks{chr(92)}{blk}{chr(92)}Input{chr(92)}{v}')!r}")
                except Exception:  # noqa: BLE001
                    pass
    finally:
        be.close()


if __name__ == "__main__":
    main()

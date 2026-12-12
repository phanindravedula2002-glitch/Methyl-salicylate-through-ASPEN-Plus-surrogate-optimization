"""Walk the Aspen variable tree to find the real path for a variable.

Use this when 00_probe_variables.py reports something missing. Indexed collections
are the usual offenders: reactive-stage ranges, per-stage holdup, sizing results.
The node name is right, but the index structure underneath it differs by build.

    python scripts/00b_explore_tree.py --node "\\Data\\Blocks\\COL-RD\\Input" --match RXN
    python scripts/00b_explore_tree.py --node "\\Data\\Blocks\\COL-RD\\Output" --match DIAM --depth 3
"""

import argparse

import _bootstrap  # noqa: F401

from mesa_ml.aspen import AspenBackend


def walk(node, depth: int, max_depth: int, match: str, out: list, path: str = "") -> None:
    if depth > max_depth:
        return
    try:
        children = list(node.Elements)
    except Exception:  # noqa: BLE001 - leaf nodes have no Elements
        return
    for child in children:
        try:
            name = child.Name
        except Exception:  # noqa: BLE001
            continue
        child_path = f"{path}\\{name}"
        value = None
        try:
            value = child.Value
        except Exception:  # noqa: BLE001
            pass
        if not match or match.upper() in name.upper():
            out.append((child_path, value))
        walk(child, depth + 1, max_depth, match, out, child_path)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--flowsheet", default="config/flowsheet_closed.yaml")
    ap.add_argument("--node", required=True, help="tree path to start from")
    ap.add_argument("--match", default="", help="only report names containing this")
    ap.add_argument("--depth", type=int, default=2)
    args = ap.parse_args()

    backend = AspenBackend(args.flowsheet)
    with backend:
        root = backend._app.Tree.FindNode(args.node)
        if root is None:
            print(f"start node not found: {args.node}")
            return 2
        found: list = []
        walk(root, 1, args.depth, args.match, found, args.node)

    if not found:
        print(f"nothing under {args.node} matching {args.match!r} within depth {args.depth}")
        return 1
    for path, value in found:
        shown = "" if value is None else f"  = {value!r}"
        print(f"{path}{shown}")
    print(f"\n{len(found)} nodes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

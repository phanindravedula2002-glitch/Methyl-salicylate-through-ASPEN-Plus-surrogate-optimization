"""Verify that every configured Aspen variable path exists in the real flowsheet.

Run this ONCE before launching a sweep. A wrong input path fails silently -- Aspen
simply does not change the variable, and you get a few thousand identical results
before anyone notices.
"""

import argparse
import logging

import _bootstrap  # noqa: F401

from mesa_ml.aspen import AspenBackend, AspenError


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--flowsheet", default="config/flowsheet_closed.yaml")
    ap.add_argument("--visible", action="store_true",
                    help="show the Aspen GUI so you can cross-check in Variable Explorer")
    args = ap.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    backend = AspenBackend(args.flowsheet)
    if args.visible:
        backend.run_cfg["visible"] = True

    try:
        with backend:
            found = backend.probe()
    except AspenError as exc:
        print(f"could not open the flowsheet: {exc}")
        return 2

    missing = [k for k, ok in found.items() if not ok]
    width = max(len(k) for k in found) + 2

    print(f"\n{'variable'.ljust(width)}status")
    print("-" * (width + 8))
    for name, ok in sorted(found.items()):
        print(f"{name.ljust(width)}{'ok' if ok else 'MISSING'}")

    print(f"\n{len(found) - len(missing)}/{len(found)} paths resolved.")
    if missing:
        print("\nFix these in the flowsheet YAML before sweeping:")
        for name in missing:
            print(f"  - {name}")
        print("\nOpen Aspen, use Customize > Variable Explorer, and copy the exact node path.")
        return 1

    print("All paths resolved. Safe to sweep.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

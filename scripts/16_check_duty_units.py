"""What unit are the duties actually in?

economics.py has been treating every reported duty as kilowatts. The numbers
do not support that: the RD condenser reads ~724,000 while the vapour load it
condenses carries roughly 2,800 kW of latent heat, and costing it as kW gives a
utility bill near $1 billion a year on a plant with $0.6 billion of revenue.

Utility cost scales linearly with this factor, so no absolute cost figure means
anything until it is settled. This asks Aspen directly rather than inferring it,
by reading the unit string attached to the node and by re-reading the same duty
after switching the global unit set to SI, where it must be watts.
"""

import argparse

import _bootstrap  # noqa: F401

from mesa_ml.aspen import AspenBackend

B = chr(92)


def p(*parts):
    return B + B.join(parts)


DUTIES = {
    "rd_reb": p("Data", "Blocks", "COL-RD", "Output", "REB_DUTY"),
    "rd_cond": p("Data", "Blocks", "COL-RD", "Output", "COND_DUTY"),
    "col4_reb": p("Data", "Blocks", "COL4", "Output", "REB_DUTY"),
    "col4_cond": p("Data", "Blocks", "COL4", "Output", "COND_DUTY"),
}

# What one unit of each candidate is worth in kW, for the arithmetic at the end.
CANDIDATES = {
    "kW": 1.0,
    "W": 1e-3,
    "kcal/h": 1.163e-3,
    "cal/s": 4.184e-3,
    "kJ/h": 2.778e-4,
    "Gcal/h": 1163.0,
    "Btu/h": 2.931e-4,
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--flowsheet", required=True)
    args = ap.parse_args()

    be = AspenBackend(args.flowsheet)
    be.open()
    try:
        print("=== unit strings reported by the nodes ===")
        for name, path in DUTIES.items():
            try:
                node = be._node(path)
            except Exception as exc:  # noqa: BLE001
                print(f"  {name:10s} <no node: {exc}>")
                continue
            bits = {}
            for attr in ("UnitString", "Units", "UnitOfMeasure", "Dimension",
                         "DimensionName", "Value"):
                try:
                    bits[attr] = getattr(node, attr)
                except Exception:  # noqa: BLE001
                    pass
            print(f"  {name:10s} {bits}")

        print("\n=== global unit set ===")
        for path in (p("Data", "Setup", "Global", "Input", "OUTUSET"),
                     p("Data", "Setup", "Global", "Input", "INUSET"),
                     p("Data", "Setup", "Sim-Options", "Input", "OUTUSET")):
            try:
                print(f"  {path} = {be.get(path)!r}")
            except Exception:  # noqa: BLE001
                pass

        print("\n=== same duty read under SI ===")
        before = {k: be.get(v) for k, v in DUTIES.items()}
        switched = False
        for path in (p("Data", "Setup", "Global", "Input", "OUTUSET"),
                     p("Data", "Setup", "Sim-Options", "Input", "OUTUSET")):
            try:
                be.set(path, "SI")
                switched = True
                print(f"  switched {path} -> SI")
                break
            except Exception as exc:  # noqa: BLE001
                print(f"  could not switch {path}: {type(exc).__name__}")

        if not switched:
            print("  could not switch unit set; relying on the strings above")
            return

        be._app.Reinit()
        be._app.Engine.Run2()
        after = {k: be.get(v) for k, v in DUTIES.items()}

        print(f"\n{'duty':>10s}{'METCBAR':>16s}{'SI (W)':>16s}{'ratio':>12s}")
        ratios = []
        for k in DUTIES:
            b, a = before[k], after[k]
            if not b or not a:
                continue
            r = float(a) / float(b)
            ratios.append(r)
            print(f"{k:>10s}{float(b):>16.1f}{float(a):>16.1f}{r:>12.4f}")

        if ratios:
            mean_r = sum(ratios) / len(ratios)
            kw_factor = mean_r / 1000.0  # SI duty is W; we want kW per reported unit
            print(f"\nmean ratio SI/METCBAR = {mean_r:.4f}")
            print(f"=> duty_to_kw = {kw_factor:.6g}")
            best = min(CANDIDATES.items(), key=lambda kv: abs(kv[1] - kw_factor))
            print(f"   closest named unit: {best[0]} ({best[1]:.6g} kW each)")
            print(f"\nPut duty_to_kw: {kw_factor:.6g} in config/economics.yaml")
    finally:
        be.close()


if __name__ == "__main__":
    main()

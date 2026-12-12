"""Measure the sulphuric acid concentration on the reactive stages.

Making catalyst loading a real design variable means putting SULFU-01 into the
rate expression. The rate basis is MOLARITY, so adding it at order 1 multiplies
every rate by C_cat in kmol/m3. That means the pre-exponential has to be divided
by whatever C_cat is at the base case, otherwise the kinetics shift by orders of
magnitude for no physical reason. This script measures that number.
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
    args = ap.parse_args()

    be = AspenBackend(args.flowsheet)
    be.open()
    try:
        n = int(be.get(p("Data", "Blocks", "COL-RD", "Input", "NSTAGE")))
        # same corrected state as fixes 1-3
        be.set(p("Data", "Blocks", "COL-RD", "Input", "REAC_STAGE1", "#0"), 2)
        be.set(p("Data", "Blocks", "COL-RD", "Input", "REAC_STAGE2", "#0"), n - 1)
        be.set(p("Data", "Blocks", "COL-RD", "Input", "HOLD_STAGE1", "#0"), 2)
        be.set(p("Data", "Blocks", "COL-RD", "Input", "HOLD_STAGE2", "#0"), n - 1)
        be.set(p("Data", "Blocks", "COL-RD", "Input", "DP_STAGE"), 0.0068)
        fp = round(2.0 + 0.0068 * (n - 1) + 0.25, 3)
        for s in ("SA", "MEOH"):
            be.set(p("Data", "Streams", s, "Input", "PRES", "MIXED"), fp)
        for blk in ("PUMP1", "PUMP2", "COOLER"):
            try:
                be.set(p("Data", "Blocks", blk, "Input", "PRES"), fp)
            except Exception:  # noqa: BLE001
                pass

        be._app.Reinit()
        be._app.Engine.Run2()

        print("Searching COL-RD Output for liquid composition / density nodes...")
        node = be._node(p("Data", "Blocks", "COL-RD", "Output"))
        names = sorted(c.Name for c in node.Elements)
        for kw in ("X", "RHO", "VOL", "CONC", "HOLD", "MW"):
            hit = [m for m in names if kw in m.upper()][:14]
            print(f"  {kw:6s} -> {hit}")

        print("\nPer-stage liquid mole fraction of SULFU-01 and molar density:")
        print(f"{'stage':>6s}{'x_cat':>14s}{'rho_mol':>14s}{'C_cat':>14s}")
        vals = []
        for s in range(2, n):
            x = rho = None
            for cand in ("X", "X_L", "XLIQ"):
                try:
                    x = be.get(p("Data", "Blocks", "COL-RD", "Output", cand, str(s), "SULFU-01"))
                    break
                except Exception:  # noqa: BLE001
                    continue
            for cand in ("RHOLMX", "RHOL", "MOLEDENL"):
                try:
                    rho = be.get(p("Data", "Blocks", "COL-RD", "Output", cand, str(s)))
                    break
                except Exception:  # noqa: BLE001
                    continue
            if x is None:
                continue
            c = x * rho if (rho is not None) else None
            vals.append((s, x, rho, c))
            if s <= 6 or s >= n - 3:
                print(f"{s:>6d}{x:>14.6g}"
                      f"{(f'{rho:.4f}' if rho is not None else 'n/a'):>14s}"
                      f"{(f'{c:.6g}' if c is not None else 'n/a'):>14s}")

        cs = [v[3] for v in vals if v[3] is not None]
        if cs:
            print(f"\nreactive-zone mean C_cat = {sum(cs)/len(cs):.6g} kmol/m3")
            print(f"min {min(cs):.6g}   max {max(cs):.6g}")
        else:
            xs = [v[1] for v in vals]
            if xs:
                print(f"\nmean x_cat over reactive zone = {sum(xs)/len(xs):.6g}")
                print("molar density node not found, see the node list above")
    finally:
        be.close()


if __name__ == "__main__":
    main()

"""Does running the product column under vacuum keep salicylic acid intact?

COL4 bottoms sits at 254.8 C and that stream is about 99% SA on its way back
round the recycle. Salicylic acid decarboxylates to phenol and CO2 above roughly
200 C, and that reaction is not in the model, so the flowsheet quietly recycles
acid through a temperature that would destroy it. Methyl salicylate boils at 222 C
at 1 atm, which is why a real plant distils it under vacuum. This sweeps COL4's
pressure to find where the bottoms drops below the decarboxylation threshold.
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
    ap.add_argument("--pressures", default="1.0,0.5,0.25,0.1,0.05")
    args = ap.parse_args()

    be = AspenBackend(args.flowsheet)
    be.open()
    try:
        n = int(be.get(p("Data", "Blocks", "COL-RD", "Input", "NSTAGE")))
        case = {}
        for name, path in be.inputs.items():
            try:
                case[name] = be.get(path)
            except Exception:  # noqa: BLE001
                pass
        case.update({
            "reac_start": 2, "reac_end": n - 1,
            "holdup_stage1": 2, "holdup_stage2": n - 1,
            "n_stages_max": n + 1,
            "recycle_septc_stage": n, "recycle_pmp2_stage": n - 1,
        })
        feed_p = round(float(case.get("pressure") or 2.0) + 0.0068 * (n - 1) + 0.25, 3)
        for tag in ("sa", "meoh", "pump1", "pump2", "cooler"):
            case[f"feed_pressure_{tag}"] = feed_p

        hdr = f"{'COL4 P bar':>12s}{'bot T C':>10s}{'top T C':>10s}{'MS mass':>10s}" \
              f"{'MS kmol/h':>11s}{'reb duty':>13s}{'conv':>7s}"
        print(hdr)
        print("-" * len(hdr))
        for ps in args.pressures.split(","):
            pv = float(ps)
            be.set(p("Data", "Blocks", "COL4", "Input", "PRES1"), pv)
            res = be.run_case(case)
            bot = be.get(p("Data", "Blocks", "COL4", "Output", "BOTTOM_TEMP"))
            top = be.get(p("Data", "Blocks", "COL4", "Output", "TOP_TEMP"))
            duty = be.get(p("Data", "Blocks", "COL4", "Output", "REB_DUTY"))

            def f(x, w, d=1):
                return f"{float(x):>{w}.{d}f}" if x is not None else f"{'n/a':>{w}s}"

            print(f"{pv:>12.3f}{f(bot,10)}{f(top,10)}"
                  f"{f(res.get('ms_mass_purity'),10,4)}"
                  f"{f(res.get('ms_mole_flow'),11,2)}"
                  f"{f(duty,13,0)}"
                  f"{str(res.get('converged')):>7s}")
    finally:
        be.close()


if __name__ == "__main__":
    main()

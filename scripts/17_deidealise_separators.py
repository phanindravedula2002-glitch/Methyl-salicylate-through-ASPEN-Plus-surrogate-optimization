"""Make the water-removal separators achievable, and measure what it costs.

SEP and SEP2 are Aspen `Sep` blocks. You type in a split fraction and they
deliver it, with no stages, no energy and no capital. As shipped, SEP sends 100%
of the water one way and 100% of everything else the other, which is a perfect
dehydration for free.

Removing water is what drives this equilibrium past its natural stopping point,
so the closed loop's whole advantage rests on those two blocks. About 10% of
swept cases sit pinned at complete conversion because of them.

The proper fix is real distillation columns, and the COM variable tree will not
create them (see scripts/14_test_block_creation.py). The next best thing is to
stop the splitters being perfect: dial the recoveries back to what a 20-stage
methanol/water column would actually achieve, and let economics.py charge for the
duty and capital separately. Methanol/water is an easy split, fully miscible, no
azeotrope, 65 C against 100 C, so these are not harsh numbers.

    python scripts/17_deidealise_separators.py --flowsheet config/flowsheet_closed.yaml
"""

import argparse

import _bootstrap  # noqa: F401

from mesa_ml.aspen import AspenBackend

B = chr(92)


def p(*parts):
    return B + B.join(parts)


def frac(block, outlet, comp):
    return p("Data", "Blocks", block, "Input", "FRACS", "MIXED", outlet, comp)


# As shipped (measured by scripts/10_inspect_detail.py):
#   SEP  -> SEPB : WATER 1.00, everything else 0.00
#   SEP2 -> SEP2T: WATER 0.99, MEOH 0.01, everything else 0.00
IDEAL = {
    ("SEP", "SEPB", "WATER"): 1.00,
    ("SEP", "SEPB", "MEOH"): 0.00,
    ("SEP2", "SEP2T", "WATER"): 0.99,
    ("SEP2", "SEP2T", "MEOH"): 0.01,
}

# What a real 20-stage methanol/water column gets you. Water recovery short of
# perfect, and some methanol inevitably leaves with it.
REAL = {
    ("SEP", "SEPB", "WATER"): 0.95,
    ("SEP", "SEPB", "MEOH"): 0.02,
    ("SEP2", "SEP2T", "WATER"): 0.95,
    ("SEP2", "SEP2T", "MEOH"): 0.03,
}

PROBES = {
    "ms_mass_purity": p("Data", "Streams", "COL4T", "Output", "MASSFRAC", "MIXED", "MS"),
    "ms_kmol_h": p("Data", "Streams", "COL4T", "Output", "MOLEFLOW", "MIXED", "MS"),
    "sa_out": p("Data", "Streams", "COL4T", "Output", "MOLEFLOW", "MIXED", "SA"),
    "rd_reb": p("Data", "Blocks", "COL-RD", "Output", "REB_DUTY"),
}


def base_case(be):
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
    fp = round(float(case.get("pressure") or 2.0) + 0.0068 * (n - 1) + 0.25, 3)
    for tag in ("sa", "meoh", "pump1", "pump2", "cooler"):
        case[f"feed_pressure_{tag}"] = fp
    return case


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--flowsheet", required=True)
    args = ap.parse_args()

    be = AspenBackend(args.flowsheet)
    be.open()
    try:
        case = base_case(be)
        rows = []
        for label, spec in (("ideal (as shipped)", IDEAL), ("achievable", REAL)):
            for (blk, out, comp), value in spec.items():
                be.set(frac(blk, out, comp), value)
            res = be.run_case(case)
            row = {"case": label, "converged": res.get("converged"),
                   "closure": res.get("mass_closure_pct")}
            for k, path in PROBES.items():
                try:
                    row[k] = be.get(path)
                except Exception:  # noqa: BLE001
                    row[k] = None
            rows.append(row)

        keys = ["ms_mass_purity", "ms_kmol_h", "sa_out", "rd_reb", "converged", "closure"]
        w = max(len(r["case"]) for r in rows) + 2
        print()
        print(f"{'':{w}}" + "".join(f"{k[:13]:>15s}" for k in keys))
        for r in rows:
            print(f"{r['case']:{w}s}" + "".join(
                f"{r[k]:>15.4f}" if isinstance(r[k], float) else f"{str(r[k]):>15s}"
                for k in keys))

        a, b = rows[0], rows[1]
        if isinstance(a.get("ms_mass_purity"), float) and isinstance(b.get("ms_mass_purity"), float):
            d = b["ms_mass_purity"] - a["ms_mass_purity"]
            print(f"\nperfect dehydration was worth {d:+.4f} in MS mass fraction")
            print("(negative means the idealisation was flattering the result)")
    finally:
        be.close()


if __name__ == "__main__":
    main()

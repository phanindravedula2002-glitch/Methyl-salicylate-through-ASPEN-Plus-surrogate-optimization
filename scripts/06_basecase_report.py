"""Run the stored base case and report what the flowsheet actually does.

Ground truth before any optimisation: real flows, purities, duties and stage
temperatures, plus the physical-feasibility checks that a converged Aspen run will
not raise on its own -- a solid fed as a liquid converges perfectly happily.
"""

import argparse

import _bootstrap  # noqa: F401

from mesa_ml.aspen import AspenBackend

MW = {"MEOH": 32.04, "SA": 138.12, "MS": 152.15, "WATER": 18.02, "SULFU-01": 98.08}
COMPONENTS = ["MEOH", "SA", "MS", "WATER", "SULFU-01"]

STREAMS = ["MEOH", "SA", "TOPP", "BOTT", "COL2T", "COL2B", "SEPT", "SEPT-C",
           "SEPB", "PMP1", "SEP2T", "SEP2B", "COL4T", "COL4B", "PMP2"]
BLOCKS = ["COL-RD", "COL2", "COL4"]

# Physical constants that decide whether the base case is realisable at all.
SA_MELTING_C = 158.6      # salicylic acid melts here; below it, it is a solid
SA_DECARBOX_C = 200.0     # decarboxylation to phenol becomes significant above this
MS_BOILING_C = 222.2      # methyl salicylate normal boiling point


def num(value, digits=4):
    try:
        return round(float(value), digits)
    except (TypeError, ValueError):
        return None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--flowsheet", default="config/flowsheet_closed.yaml")
    ap.add_argument("--no-run", action="store_true",
                    help="read the stored results without re-running")
    args = ap.parse_args()

    backend = AspenBackend(args.flowsheet)
    with backend:
        app = backend._app
        if not args.no_run:
            # Run the base case through the SAME input path a swept case takes.
            # Running the stored model instead leaves the per-case inputs at
            # whatever the file holds, which since the realism fixes means a
            # half-corrected state: reactive zone starting at 2 but still
            # ending on the reboiler, and feeds below their stage pressure.
            # That reports a purity no buildable column reaches.
            print("running the base case through the swept input path ...")
            case = {}
            for name, path in backend.inputs.items():
                try:
                    case[name] = backend.get(path)
                except Exception:  # noqa: BLE001
                    pass

            n = int(case.get("n_stages") or 36)
            case["reac_start"] = max(int(case.get("reac_start") or 2), 2)
            case["reac_end"] = min(int(case.get("reac_end") or (n - 1)), n - 1)
            case["holdup_stage1"] = case["reac_start"]
            case["holdup_stage2"] = case["reac_end"]
            case["n_stages_max"] = n + 1
            case["recycle_septc_stage"] = n
            case["recycle_pmp2_stage"] = max(n - 1, 1)

            top_p = float(case.get("pressure") or 2.0)
            feed_p = round(top_p + 0.0068 * (n - 1) + 0.25, 3)
            for tag in ("sa", "meoh", "pump1", "pump2", "cooler"):
                case[f"feed_pressure_{tag}"] = feed_p

            print(f"  stages {n}, reactive {case['reac_start']}..{case['reac_end']}, "
                  f"top {top_p} bar, feeds {feed_p} bar")
            res = backend.run_case(case)
            print(f"  converged={res['converged']} "
                  f"closure={res.get('mass_closure_pct')} {res.get('error','')}")
            print("done\n")

        def g(path):
            return backend.get(path)

        # ---------------------------------------------------------- streams
        print("=" * 78)
        print("STREAM TABLE  (kmol/h, mole fractions)")
        print("=" * 78)
        header = f"{'stream':<9}{'total':>9}{'T,C':>8}" + "".join(
            f"{c:>10}" for c in COMPONENTS
        )
        print(header)
        print("-" * len(header))

        totals = {}
        for s in STREAMS:
            total = g(rf"\Data\Streams\{s}\Output\MOLEFLMX\MIXED")
            temp = g(rf"\Data\Streams\{s}\Output\TEMP_OUT\MIXED")
            if total is None:
                continue
            totals[s] = float(total)
            row = f"{s:<9}{num(total, 2):>9}{num(temp, 1) or '':>8}"
            for c in COMPONENTS:
                frac = g(rf"\Data\Streams\{s}\Output\MOLEFRAC\MIXED\{c}")
                row += f"{num(frac, 4) if frac is not None else '':>10}"
            print(row)

        # ---------------------------------------------------- key performance
        print("\n" + "=" * 78)
        print("PERFORMANCE")
        print("=" * 78)

        sa_in = g(r"\Data\Streams\SA\Output\MOLEFLOW\MIXED\SA")
        ms_out = g(r"\Data\Streams\COL4T\Output\MOLEFLOW\MIXED\MS")
        ms_purity = g(r"\Data\Streams\COL4T\Output\MOLEFRAC\MIXED\MS")
        ms_mass_pur = g(r"\Data\Streams\COL4T\Output\MASSFRAC\MIXED\MS")
        sa_slip = g(r"\Data\Streams\COL4T\Output\MOLEFLOW\MIXED\SA")

        print(f"  SA fed                 {num(sa_in, 2)} kmol/h")
        print(f"  MS in product (COL4T)  {num(ms_out, 2)} kmol/h")
        print(f"  MS mole purity         {num(ms_purity, 4)}")
        print(f"  MS mass purity         {num(ms_mass_pur, 4)}")
        print(f"  SA slipping to product {num(sa_slip, 4)} kmol/h")
        if sa_in and ms_out:
            print(f"  Overall SA -> MS yield  {num(100 * float(ms_out) / float(sa_in), 2)} %")

        if ms_out:
            tpy = float(ms_out) * MW["MS"] * 8000 / 1000.0
            print(f"\n  Annual MS production   {tpy:,.0f} t/yr  (8000 h)")
            print(f"  Revenue at $5/kg       ${tpy * 1000 * 5 / 1e6:,.1f} million/yr")

        # ------------------------------------------------------------ duties
        print("\n" + "=" * 78)
        print("DUTIES (kW) and COLUMN TEMPERATURES (C)")
        print("=" * 78)
        for b in BLOCKS:
            reb = g(rf"\Data\Blocks\{b}\Output\REB_DUTY")
            cond = g(rf"\Data\Blocks\{b}\Output\COND_DUTY")
            btemp = g(rf"\Data\Blocks\{b}\Output\BOTTOM_TEMP")
            ttemp = g(rf"\Data\Blocks\{b}\Output\TOP_TEMP")
            print(f"  {b:<8} reboiler {num(reb, 1):>12}   condenser {num(cond, 1):>12}"
                  f"   top {num(ttemp, 1):>8}   bottoms {num(btemp, 1):>8}")

        # --------------------------------------------- feasibility checks
        print("\n" + "=" * 78)
        print("PHYSICAL FEASIBILITY CHECKS")
        print("=" * 78)

        issues = []

        sa_feed_t = g(r"\Data\Streams\SA\Output\TEMP_OUT\MIXED")
        sa_frac = g(r"\Data\Streams\SA\Output\MOLEFRAC\MIXED\SA")
        if sa_feed_t is not None and float(sa_feed_t) < SA_MELTING_C and \
                sa_frac is not None and float(sa_frac) > 0.9:
            issues.append(
                f"SA feed is {num(sa_feed_t, 1)} C and ~pure, but salicylic acid melts at "
                f"{SA_MELTING_C} C. As specified this stream is a SOLID, not a liquid. "
                "Aspen models it as liquid because the stream class is CONVEN."
            )

        # Check every column, not just COL-RD. COL4 is the one that runs hot:
        # its bottoms is the SA-rich stream recycled through PUMP2, so if any
        # column cooks the acid it is that one.
        for b in BLOCKS:
            bot = g(rf"\Data\Blocks\{b}\Output\BOTTOM_TEMP")
            if bot is None or float(bot) <= SA_DECARBOX_C:
                continue
            sa_frac = g(rf"\Data\Blocks\{b}\Output\B_MOLEFRAC\SA")
            detail = f", and its bottoms is {float(sa_frac):.0%} SA" if sa_frac else ""
            issues.append(
                f"{b} bottoms at {num(bot, 1)} C exceeds {SA_DECARBOX_C} C{detail}. "
                "Salicylic acid decarboxylates to phenol + CO2 above roughly this "
                "temperature and that reaction is not in R-1, so the model cannot "
                "show the yield loss or the phenol contamination it would cause."
            )

        for b in BLOCKS:
            stat = g(rf"\Data\Blocks\{b}\Output\BLKSTAT")
            if stat is not None and int(stat) != 0:
                issues.append(f"{b} BLKSTAT = {int(stat)} (nonzero -- inspect)")

        # Overall mass balance around the flowsheet
        # Take the boundary from the flowsheet config, which run_case also uses.
        # Hardcoding it here had COL2T in the product list, but COL2T is the
        # COL2 overhead feeding SEP alongside TOPP -- an internal stream. It
        # double-counted SEPB and reported a 6.93% imbalance on a flowsheet
        # that in fact closes to 2e-6.
        mb = backend.cfg.get("mass_balance") or {}
        feeds = mb.get("feeds") or ["MEOH", "SA"]
        products = mb.get("products") or ["COL4T", "SEPB", "SEP2T"]
        fresh = sum(
            float(g(rf"\Data\Streams\{s}\Output\MASSFLMX\MIXED") or 0.0)
            for s in feeds
        )
        out = sum(
            float(g(rf"\Data\Streams\{s}\Output\MASSFLMX\MIXED") or 0.0)
            for s in products
        )
        if fresh > 0:
            closure = 100 * (out - fresh) / fresh
            print(f"  fresh feed in  {fresh:,.1f} kg/h")
            print(f"  products out   {out:,.1f} kg/h   (closure {closure:+.2f} %)")
            if abs(closure) > 2.0:
                issues.append(f"overall mass balance closes to only {closure:+.2f} %")

        print()
        if issues:
            for n, issue in enumerate(issues, 1):
                print(f"  [{n}] {issue}\n")
        else:
            print("  no automated check tripped (this is not proof the model is sound)")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

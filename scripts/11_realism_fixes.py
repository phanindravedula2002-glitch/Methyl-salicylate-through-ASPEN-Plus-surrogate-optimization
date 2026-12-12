"""Apply the scriptable realism fixes one at a time and measure each one.

Each fix is applied on top of the previous one, the base case is re-run, and the
product state is reported. Applying them all together would give the combined
effect but not tell me which change caused what, and if one of them broke
convergence I would not know which one.

    python scripts/11_realism_fixes.py --flowsheet config/flowsheet_closed.yaml
    python scripts/11_realism_fixes.py --flowsheet ... --only zone,pressure

Nothing is written back to any file. The fixes that survive this check get
promoted into the flowsheet YAML's fixed_inputs, which is how the sweep picks
them up.
"""

import argparse

import _bootstrap  # noqa: F401

from mesa_ml.aspen import AspenBackend

B = chr(92)  # backslash, to keep these paths readable


def p(*parts):
    return B + B.join(parts)


COLRD = ("Data", "Blocks", "COL-RD", "Input")
RXN = ("Data", "Reactions", "Reactions", "R-1", "Input")

PROBES = {
    "ms_mass_purity": p("Data", "Streams", "COL4T", "Output", "MASSFRAC", "MIXED", "MS"),
    "ms_mole_purity": p("Data", "Streams", "COL4T", "Output", "MOLEFRAC", "MIXED", "MS"),
    "ms_kmol_h": p("Data", "Streams", "COL4T", "Output", "MOLEFLOW", "MIXED", "MS"),
    "sa_out_kmol_h": p("Data", "Streams", "COL4T", "Output", "MOLEFLOW", "MIXED", "SA"),
    "rd_reb_duty": p("Data", "Blocks", "COL-RD", "Output", "REB_DUTY"),
    "bottoms_T_C": p("Data", "Blocks", "COL-RD", "Output", "BOTTOM_TEMP"),
    "top_T_C": p("Data", "Blocks", "COL-RD", "Output", "TOP_TEMP"),
}


def run_and_probe(be, label):
    be._app.Reinit()
    be._app.Engine.Run2()
    row = {"case": label}
    for name, path in PROBES.items():
        try:
            row[name] = be.get(path)
        except Exception:  # noqa: BLE001
            row[name] = None
    for blk in ("COL-RD", "COL2", "COL4"):
        try:
            row[f"status_{blk}"] = be.get(p("Data", "Blocks", blk, "Output", "BLKSTAT"))
        except Exception:  # noqa: BLE001
            row[f"status_{blk}"] = None
    return row


def report(rows):
    keys = ["ms_mass_purity", "ms_mole_purity", "ms_kmol_h", "sa_out_kmol_h",
            "rd_reb_duty", "top_T_C", "bottoms_T_C",
            "status_COL-RD", "status_COL2", "status_COL4"]
    width = max(len(r["case"]) for r in rows) + 2
    print("\n" + "=" * 100)
    print(f"{'':{width}}" + "".join(f"{k[:13]:>15s}" for k in keys[:5]))
    for r in rows:
        print(f"{r['case']:{width}s}" + "".join(
            f"{r[k]:>15.4f}" if isinstance(r[k], float) else f"{str(r[k]):>15s}"
            for k in keys[:5]))
    print()
    print(f"{'':{width}}" + "".join(f"{k[:13]:>15s}" for k in keys[5:]))
    for r in rows:
        print(f"{r['case']:{width}s}" + "".join(
            f"{r[k]:>15.4f}" if isinstance(r[k], float) else f"{str(r[k]):>15s}"
            for k in keys[5:]))
    print("=" * 100)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--flowsheet", required=True)
    ap.add_argument("--only", default="zone,pressure",
                    help="comma list of fixes to apply in order")
    ap.add_argument("--sa-temp", type=float, default=165.0,
                    help="molten SA feed temperature, C; melting point is 158.6")
    ap.add_argument("--dp-stage", type=float, default=0.0068,
                    help="bar per stage; 0.0068 bar ~ 0.1 psi/tray, typical sieve tray")
    args = ap.parse_args()
    wanted = [s.strip() for s in args.only.split(",") if s.strip()]

    be = AspenBackend(args.flowsheet)
    be.open()
    rows = []
    try:
        n = be.get(p(*COLRD, "NSTAGE"))
        print(f"NSTAGE = {n}")
        print(f"reactive zone as shipped = "
              f"{be.get(p(*COLRD, 'REAC_STAGE1', '#0'))} .. "
              f"{be.get(p(*COLRD, 'REAC_STAGE2', '#0'))}")

        rows.append(run_and_probe(be, "0 baseline (as swept)"))
        print("  baseline done")

        if "zone" in wanted:
            # Stage 1 is the condenser and stage NSTAGE the reboiler. Catalyst
            # sitting in either is not something you can build: there is no
            # liquid holdup on a total condenser and a kettle reboiler is not a
            # catalyst basket. Confine the zone, and the holdup with it.
            be.set(p(*COLRD, "REAC_STAGE1", "#0"), 2)
            be.set(p(*COLRD, "REAC_STAGE2", "#0"), int(n) - 1)
            be.set(p(*COLRD, "HOLD_STAGE1", "#0"), 2)
            be.set(p(*COLRD, "HOLD_STAGE2", "#0"), int(n) - 1)
            rows.append(run_and_probe(be, f"1 reactive zone 2..{int(n)-1}"))
            print("  zone done")

        if "pressure" in wanted:
            # The column runs isobaric at 2 bar as shipped. A real trayed column
            # drops pressure down its height, which raises the bottoms
            # temperature, the number that decides whether SA decarboxylation
            # matters at all.
            be.set(p(*COLRD, "DP_STAGE"), args.dp_stage)
            rows.append(run_and_probe(be, f"2 + dP {args.dp_stage} bar/stage"))
            print("  pressure done")

        if "feedpres" in wanted:
            # With a pressure drop the lower stages sit above the 2 bar the
            # feeds are specified at, and Aspen says so: "FEED PRESSURE IS
            # LOWER THAN STAGE PRESSURE". You cannot feed a column against its
            # own pressure, so the feeds have to be pumped above the bottom
            # stage. PUMP1 and PUMP2 already exist to do it.
            bottom_p = 2.0 + args.dp_stage * (int(n) - 1)
            feed_p = round(bottom_p + 0.25, 3)
            for stream in ("SA", "MEOH"):
                be.set(p("Data", "Streams", stream, "Input", "PRES", "MIXED"), feed_p)
            # The recycles are feeds too: SEPT-C arrives via COOLER and PMP2
            # via PUMP2, and both land mid-column where the pressure is higher.
            for blk, node in (("PUMP1", "PRES"), ("PUMP2", "PRES"),
                              ("COOLER", "PRES")):
                try:
                    be.set(p("Data", "Blocks", blk, "Input", node), feed_p)
                    print(f"    {blk}.{node} -> {feed_p}")
                except Exception as exc:  # noqa: BLE001
                    print(f"    note: {blk}.{node} not settable ({type(exc).__name__})")
            rows.append(run_and_probe(be, f"3 + feeds at {feed_p} bar"))
            print("  feed pressure done")

        if "catalyst" in wanted:
            # Measured: sulphuric acid's liquid mole fraction over the reactive
            # zone is ~1e-21 to 1e-6, reaching 0.019 only on stage 35. It is the
            # heaviest component, so it runs straight to the bottom and is not
            # present where the reaction is supposed to happen. A homogeneous
            # acid cannot catalyse this column as drawn. The physical reading is
            # a solid acid on the reactive trays, where Aspen's liquid holdup is
            # the catalyst loading, which is already a design variable. The
            # dissolved acid is then just an inert that contaminates the bottoms
            # and would need neutralising, so it comes out of the feed.
            be.set(p("Data", "Streams", "MEOH", "Input", "FLOW", "MIXED", "SULFU-01"), 0.0)
            rows.append(run_and_probe(be, "4 + H2SO4 out of feed"))
            print("  catalyst done")

        if "safeed" in wanted:
            # Salicylic acid melts at 158.6 C. The model feeds it as a pure
            # liquid at 63 C, which is a solid in a CONVEN stream class that
            # will not complain. Dissolving it in methanol is the usual answer,
            # but at ~0.4 kg SA per kg methanol it would take roughly 1100
            # kmol/h of methanol to carry 100 kmol/h of SA, ten times the
            # design feed, so the dissolved route is incompatible with this
            # column's feed ratio. The buildable option is a molten feed: hold
            # it just above the melting point, below the ~200 C where
            # decarboxylation sets in.
            be.set(p("Data", "Streams", "SA", "Input", "TEMP", "MIXED"), args.sa_temp)
            rows.append(run_and_probe(be, f"5 + SA molten at {args.sa_temp} C"))
            print("  SA feed done")

        report(rows)
    finally:
        be.close()


if __name__ == "__main__":
    main()

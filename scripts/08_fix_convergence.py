"""Diagnose and fix the COL2 / SEP mass-imbalance warnings.

Symptom
-------
On a re-run (not on the stored results), `COL2` and `SEP` both report
`BLKSTAT = 2` with `BLKMSG = "BLOCK IS IN MASS IMBALANCE"`.

Diagnosis
---------
The imbalances are tiny -- about -0.01% on COL2 and -0.08% on SEP -- which is the
signature of an unconverged recycle loop, not a modelling error. (For contrast, the
open-loop model's genuine COL-RD imbalance is 6.8-15.9%.)

The flowsheet's tear-stream tolerance is set to

    \\Data\\Convergence\\Conv-Options\\Input\\TOL = 0.001

which is ten times looser than Aspen's 1e-4 default. With two recycles returning to
COL-RD, the loops stop closing while residuals are still large enough for Aspen's
block mass-balance check to flag them.

Why this matters more than the warning itself
---------------------------------------------
`flowsheet_closed.yaml` gates feasibility on `accept_status: [0]`. Since COL2 reports
2 on every re-run, **every case in a sweep would have been recorded as failed** --
the DOE would have returned 0% feasible and the classifier would have had nothing to
learn from. This warning had to be resolved before any sweep, not after.
"""

import argparse
import time

import _bootstrap  # noqa: F401

from mesa_ml.aspen import AspenBackend

B = chr(92)
CONV = B + r"Data\Convergence\Conv-Options\Input"
TOL = CONV + B + "TOL"
WEG_MAXIT = CONV + B + "WEG_MAXIT"

BLOCKS = ["COL-RD", "COL2", "COL4", "SEP", "SEP2", "COOLER", "PUMP1", "PUMP2"]

TOPOLOGY = {
    "COL-RD": (["MEOH", "SA", "PMP2", "SEPT-C"], ["TOPP", "BOTT"]),
    "COL2":   (["BOTT"], ["COL2T", "COL2B"]),
    "COL4":   (["SEP2B"], ["COL4T", "COL4B"]),
    "SEP":    (["COL2T", "TOPP"], ["SEPB", "SEPT"]),
    "SEP2":   (["PMP1"], ["SEP2T", "SEP2B"]),
}


def solve(app, timeout=900):
    app.Reinit()
    t0 = time.time()
    app.Engine.Run2()
    while app.Engine.IsRunning == 1:
        if time.time() - t0 > timeout:
            app.Engine.Stop()
            raise TimeoutError
        time.sleep(0.5)
    return time.time() - t0


def status(backend):
    out = {}
    for b in BLOCKS:
        st = backend.get(rf"\Data\Blocks\{b}\Output\BLKSTAT")
        msg = backend.get(rf"\Data\Blocks\{b}\Output\BLKMSG")
        out[b] = (int(st) if st is not None else None, (msg or "").strip())
    return out


def imbalances(backend):
    def mass(s):
        v = backend.get(rf"\Data\Streams\{s}\Output\MASSFLMX\MIXED")
        try:
            return float(v)
        except (TypeError, ValueError):
            return 0.0

    out = {}
    for b, (ins, outs) in TOPOLOGY.items():
        mi = sum(mass(s) for s in ins)
        mo = sum(mass(s) for s in outs)
        out[b] = 100 * (mo - mi) / mi if mi else float("nan")
    return out


def report(label, st, imb, purity, secs):
    print(f"\n--- {label}  ({secs:.0f} s) ---")
    bad = [b for b, (s, _) in st.items() if s not in (0, None)]
    print(f"  blocks with nonzero BLKSTAT: {bad if bad else 'none'}")
    for b, (s, m) in st.items():
        if s not in (0, None):
            print(f"      {b}: BLKSTAT={s}  {m}")
    print("  mass-balance closure, %:")
    for b, v in imb.items():
        mark = "  <--" if abs(v) > 0.005 else ""
        print(f"      {b:<8}{v:+.4f}{mark}")
    print(f"  MS mass purity: {purity:.5f}" if purity else "  MS purity unavailable")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--flowsheet", default="config/flowsheet_closed.yaml")
    ap.add_argument("--tol", type=float, default=1e-5)
    ap.add_argument("--maxit", type=int, default=100)
    ap.add_argument("--save-as", default=None)
    args = ap.parse_args()

    backend = AspenBackend(args.flowsheet)
    with backend:
        app = backend._app

        def purity():
            v = backend.get(r"\Data\Streams\COL4T\Output\MASSFRAC\MIXED\MS")
            try:
                return float(v)
            except (TypeError, ValueError):
                return None

        tol0 = backend.get(TOL)
        maxit0 = backend.get(WEG_MAXIT)
        print(f"as shipped: TOL = {tol0}   WEG_MAXIT = {maxit0}")
        print("(Aspen's default TOL is 1e-4; this model is 10x looser.)")

        secs = solve(app)
        report("BEFORE", status(backend), imbalances(backend), purity(), secs)

        print(f"\ntightening: TOL -> {args.tol},  WEG_MAXIT -> {args.maxit}")
        backend.set(TOL, args.tol)
        backend.set(WEG_MAXIT, args.maxit)

        secs = solve(app)
        st, imb, pur = status(backend), imbalances(backend), purity()
        report("AFTER", st, imb, pur, secs)

        clean = all(s in (0, None) for s, _ in st.values())
        print()
        if clean:
            print("All blocks now report BLKSTAT = 0. The sweep can gate on "
                  "accept_status: [0].")
        else:
            still = [b for b, (s, _) in st.items() if s not in (0, None)]
            print(f"Still warning: {still}. Either tighten further, or widen "
                  "accept_status\nto [0, 2] and record the status so the classifier "
                  "can use it as a feature.")

        if args.save_as:
            app.SaveAs(str(args.save_as))
            print(f"\nsaved to {args.save_as}")

    return 0 if clean else 1


if __name__ == "__main__":
    raise SystemExit(main())

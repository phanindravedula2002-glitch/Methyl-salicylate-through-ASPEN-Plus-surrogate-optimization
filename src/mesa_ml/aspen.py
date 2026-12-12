"""Aspen Plus automation over COM.

Wraps the ``Apwn.Document`` COM server so a flowsheet can be driven from Python:
set input nodes, run, read output nodes, detect non-convergence, and recover from
the crashes that a few thousand sequential runs will produce sooner or later.

Only this module needs Windows and a licensed Aspen Plus install. Everything else
in the package works against :class:`mesa_ml.mock_backend.MockBackend`.
"""

from __future__ import annotations

import logging
import os
import time
import zipfile
from contextlib import suppress
from pathlib import Path
from typing import Any

import yaml

log = logging.getLogger(__name__)


class AspenError(RuntimeError):
    """Raised when the simulator cannot be driven, as distinct from a case that
    simply failed to converge (which is data, not an error)."""


def unpack_apwz(apwz: str | Path, dest: str | Path) -> Path:
    """Extract the .bkp from an .apwz archive and return its path.

    Aspen's COM server will not open .apwz directly.
    """
    apwz, dest = Path(apwz), Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(apwz) as z:
        names = [n for n in z.namelist() if n.lower().endswith((".bkp", ".apw"))]
        if not names:
            raise AspenError(f"no .bkp or .apw inside {apwz}")
        z.extractall(dest)
        return dest / names[0]


class AspenBackend:
    """A single Aspen Plus session, reused across many cases."""

    def __init__(self, config: str | Path):
        cfg_path = Path(config)
        self.cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
        self.root = cfg_path.parent

        self.inputs: dict[str, str] = self.cfg["inputs"]
        # Applied once per case but never varied: recycle return stages, solver
        # limits. Kept out of `inputs` so they cannot be mistaken for design
        # variables, and out of the surrogate's feature list.
        self.fixed_inputs: dict[str, dict] = self.cfg.get("fixed_inputs", {}) or {}
        self.outputs: dict[str, str] = self.cfg["outputs"]
        self.status_nodes: dict[str, str] = self.cfg.get("status", {})
        self.accept_status = set(self.cfg.get("accept_status", [0]))
        self.required = self.cfg.get("required_outputs", [])
        self.run_cfg = self.cfg.get("run", {})

        mb = self.cfg.get("mass_balance") or {}
        self.mb_feeds: list[str] = mb.get("feeds", [])
        self.mb_products: list[str] = mb.get("products", [])
        self.mb_tolerance = mb.get("tolerance_pct")

        self._app = None
        self._cases_since_restart = 0
        self._file = self._resolve_file()

    # ------------------------------------------------------------------ setup

    def _resolve_file(self) -> Path:
        raw = (self.root / self.cfg["file"]).resolve()
        if not raw.exists():
            raise AspenError(f"flowsheet not found: {raw}")
        if raw.suffix.lower() == ".apwz":
            work = Path(os.environ.get("TEMP", ".")) / "mesa_ml_work" / raw.stem
            return unpack_apwz(raw, work)
        return raw

    def open(self) -> None:
        try:
            import win32com.client as win32
        except ImportError as exc:  # pragma: no cover - platform dependent
            raise AspenError(
                "pywin32 is required for the Aspen backend. "
                "Use --backend mock to develop without Aspen."
            ) from exc

        log.info("starting Aspen Plus on %s", self._file)
        self._app = win32.Dispatch("Apwn.Document")
        self._app.InitFromArchive2(str(self._file))
        self._app.Visible = bool(self.run_cfg.get("visible", False))
        self._app.SuppressDialogs = 1 if self.run_cfg.get("dialog_suppression", True) else 0
        self._cases_since_restart = 0

        # Flowsheet-level corrections, applied once per session rather than per
        # case: they do not vary with the design point, and re-applying a property
        # setting like the UNIFAC estimation switch on every case is wasteful.
        for name, spec in self.fixed_inputs.items():
            try:
                self.set(spec["path"], spec["value"])
            except AspenError:
                log.warning("fixed input %s could not be applied (%s)", name, spec["path"])

    def close(self) -> None:
        if self._app is not None:
            with suppress(Exception):
                self._app.Close()
            with suppress(Exception):
                self._app.Quit()
        self._app = None

    def __enter__(self) -> "AspenBackend":
        self.open()
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # ------------------------------------------------------- node level access

    def _node(self, path: str):
        node = self._app.Tree.FindNode(path)
        if node is None:
            raise AspenError(f"variable node not found: {path}")
        return node

    def get(self, path: str) -> Any:
        node = self._app.Tree.FindNode(path)
        return None if node is None else node.Value

    def set(self, path: str, value: Any) -> None:
        self._node(path).Value = value

    def probe(self) -> dict[str, bool]:
        """Report which configured node paths actually exist in this flowsheet.

        Run this once before a sweep. A missing input path silently does nothing;
        a missing output path silently yields None. Both are worse than a crash.
        """
        if self._app is None:
            self.open()
        found: dict[str, bool] = {}
        for group in (self.inputs, self.outputs, self.status_nodes):
            for name, path in group.items():
                found[name] = self._app.Tree.FindNode(path) is not None
        for name, spec in self.fixed_inputs.items():
            found[name] = self._app.Tree.FindNode(spec["path"]) is not None
        return found

    # --------------------------------------------------------------- one case

    def run_case(self, case: dict[str, Any]) -> dict[str, Any]:
        """Apply one design point, run, and return the responses.

        Never raises on a failed simulation: a non-converged case is recorded with
        ``converged=False`` because that outcome is exactly what the feasibility
        classifier is trained on.
        """
        result: dict[str, Any] = {"converged": False, "error": ""}
        started = time.time()

        try:
            if self._app is None:
                # Inside the try: a failed reopen must mark this case failed and
                # let the sweep continue, not abort the whole run.
                self.open()

            if self.run_cfg.get("reinit_each_case", True):
                self._app.Reinit()

            # NSTAGE first. Every stage-indexed value (feed stages, reactive-zone
            # bounds, recycle returns) is validated against the current stage
            # count, so shrinking the column after setting them makes Aspen reject
            # the ones now past the bottom. Order is not cosmetic here.
            # NSTAGEMAX must rise before NSTAGE, or a taller column is refused.
            priority = {"n_stages_max": 0, "n_stages": 1}
            ordered = sorted(
                self.inputs.items(), key=lambda kv: priority.get(kv[0], 2)
            )
            for name, path in ordered:
                if name in case and case[name] is not None:
                    value = case[name]
                    if isinstance(value, bool):
                        value = int(value)
                    elif hasattr(value, "item"):
                        value = value.item()   # numpy scalar -> native Python
                    self.set(path, value)

            self._app.Engine.Run2()

            timeout = float(self.run_cfg.get("timeout_s", 300))
            while self._app.Engine.IsRunning == 1:
                if time.time() - started > timeout:
                    with suppress(Exception):
                        self._app.Engine.Stop()
                    result["error"] = f"timeout after {timeout:.0f}s"
                    return result
                time.sleep(0.2)

            statuses = {k: self.get(p) for k, p in self.status_nodes.items()}
            result.update({f"status_{k}": v for k, v in statuses.items()})

            for name, path in self.outputs.items():
                result[name] = self.get(path)

            ok_status = all(
                s is not None and int(s) in self.accept_status for s in statuses.values()
            )
            ok_outputs = all(result.get(k) is not None for k in self.required)

            # Measured overall mass balance, rather than trusting a block flag.
            # Aspen raises BLKSTAT = 2 "BLOCK IS IN MASS IMBALANCE" on a recycle
            # flowsheet for residuals far smaller than anything that matters, so
            # the flag alone rejects good cases. Closure computed from the stream
            # table is the honest test, and it is recorded either way.
            closure = self._mass_closure()
            result["mass_closure_pct"] = closure
            ok_balance = True
            if closure is not None and self.mb_tolerance is not None:
                ok_balance = abs(closure) <= self.mb_tolerance

            result["converged"] = bool(ok_status and ok_outputs and ok_balance)
            if not result["converged"] and not result["error"]:
                if not ok_balance:
                    result["error"] = f"mass balance off by {closure:+.3f}%"
                elif not ok_outputs:
                    missing = [k for k in self.required if result.get(k) is None]
                    result["error"] = f"missing outputs: {missing}"
                else:
                    result["error"] = f"status={statuses}"

        except Exception as exc:  # noqa: BLE001 - any COM fault is a failed case
            result["error"] = f"{type(exc).__name__}: {exc}"
            self._recover()

        result["runtime_s"] = round(time.time() - started, 2)
        self._cases_since_restart += 1

        every = int(self.run_cfg.get("restart_every", 0) or 0)
        if every and self._cases_since_restart >= every:
            log.info("restarting Aspen after %d cases", self._cases_since_restart)
            self.close()
            self.open()

        return result

    def _mass_closure(self) -> float | None:
        """Overall mass balance around the flowsheet, percent of feed.

        Positive means more mass leaving than entering. Returns None if the
        config does not declare the boundary streams.
        """
        if not self.mb_feeds or not self.mb_products:
            return None

        def mass(stream: str) -> float | None:
            v = self.get(rf"\Data\Streams\{stream}\Output\MASSFLMX\MIXED")
            try:
                return float(v)
            except (TypeError, ValueError):
                return None

        feeds = [mass(s) for s in self.mb_feeds]
        products = [mass(s) for s in self.mb_products]
        if any(v is None for v in feeds + products):
            return None

        total_in = sum(feeds)
        if total_in <= 0:
            return None
        return 100.0 * (sum(products) - total_in) / total_in

    def _recover(self) -> None:
        """Tear the session down and bring it back.

        Aspen leaks and eventually wedges, and the SLM licence can drop out from
        under a long run. It did that once during development, for about twenty
        minutes, for no reason visible on this machine. A sweep of several
        thousand cases must survive that rather than dying at case 400 and
        wasting the night, so the retries back off up to ten minutes.
        """
        log.warning("Aspen fault, restarting session")
        self.close()

        delays = [2, 5, 15, 30, 60, 120, 300, 600, 600, 600]
        for attempt, delay in enumerate(delays, start=1):
            time.sleep(delay)
            try:
                self.open()
                log.info("session recovered on attempt %d", attempt)
                return
            except Exception as exc:  # noqa: BLE001
                log.warning("restart attempt %d/%d failed: %s",
                            attempt, len(delays), exc)
        log.error("could not restart Aspen after %d attempts; "
                  "results so far are checkpointed on disk", len(delays))

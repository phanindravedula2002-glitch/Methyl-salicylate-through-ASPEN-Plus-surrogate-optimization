"""Design-of-experiments sampling over the RD design space.

Latin Hypercube sampling with constraint repair. Variables declared with
``relative_to`` are sampled as a fraction of another variable and converted to an
absolute integer stage number, which guarantees feed and reactive stages always land
inside the column whatever NSTAGE the sampler draws.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import yaml
from scipy.stats import qmc


@dataclass
class DesignSpace:
    variables: dict[str, dict[str, Any]]
    basis: dict[str, float]

    @classmethod
    def from_yaml(cls, path: str | Path) -> "DesignSpace":
        cfg = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
        return cls(variables=cfg["variables"], basis=cfg.get("basis", {}))

    @property
    def names(self) -> list[str]:
        return list(self.variables)

    @property
    def bounds(self) -> tuple[np.ndarray, np.ndarray]:
        low = np.array([v["low"] for v in self.variables.values()], dtype=float)
        high = np.array([v["high"] for v in self.variables.values()], dtype=float)
        return low, high

    def unit_to_raw(self, u: np.ndarray) -> pd.DataFrame:
        """Map points from the unit hypercube to raw variable values."""
        low, high = self.bounds
        raw = low + u * (high - low)
        df = pd.DataFrame(raw, columns=self.names)
        for name, spec in self.variables.items():
            if spec.get("type") == "int" and "relative_to" not in spec:
                df[name] = np.rint(df[name]).astype(int)
        return df

    def derive(self, df: pd.DataFrame) -> pd.DataFrame:
        """Turn fractional stage variables into absolute stage numbers and add
        the derived quantities the simulator actually needs."""
        out = df.copy()

        for name, spec in self.variables.items():
            ref = spec.get("relative_to")
            if ref is None:
                continue
            stage = np.rint(out[name] * out[ref]).astype(int)
            target = name.replace("_frac", "_stage") if name.endswith("_frac") else name + "_abs"
            if name == "reac_end_frac":
                target = "reac_end"
            out[target] = np.clip(stage, 1, out[ref].astype(int))

        sa = float(self.basis.get("sa_feed_rate", 100.0))
        out["sa_flow"] = sa
        out["meoh_flow"] = out["meoh_sa_ratio"] * sa
        out["total_feed_rate"] = out["sa_flow"] + out["meoh_flow"]

        # Recycle return stages must track n_stages. In the base case (36 stages)
        # SEPT-C returns to stage 36 and PMP2 to stage 35, i.e. the bottom two.
        # Pinning them at 35/36 while n_stages varies from 20 to 50 puts them
        # outside the column on every case with fewer than 36 stages, and Aspen
        # rejects the assignment -- which silently kills the run.
        n = out["n_stages"].astype(int)
        out["recycle_septc_stage"] = n
        out["recycle_pmp2_stage"] = np.maximum(n - 1, 1)

        # The stored model caps the column at NSTAGEMAX = 37. Any case above that
        # is rejected, so raise the cap with the stage count.
        out["n_stages_max"] = n + 1

        # The catalyst holdup STAGE RANGE is separate from the holdup value. The
        # model stores 1..36; left alone while n_stages varies, the range no longer
        # matches the reactive zone -- and when it falls outside the column there
        # is no holdup at all, so no reaction, and the product comes out as zero
        # MS from a run that otherwise looks fine. Tie it to the reactive zone.
        # Stage 1 is the total condenser and stage n the kettle reboiler. Neither
        # can hold catalyst -- there is no basket in a reboiler and no liquid
        # inventory on a total condenser -- so the reactive zone has to live in
        # the column interior. Allowing it to touch either end is what let the
        # shipped base case report 0.948 MS mass fraction where the buildable
        # column gives 0.860. Clamp here so no swept case can claim that credit.
        out["reac_start"] = np.maximum(out["reac_start"].astype(int), 2)
        out["reac_end"] = np.minimum(out["reac_end"].astype(int), n - 1)
        out["reac_end"] = np.maximum(out["reac_end"], out["reac_start"])

        out["holdup_stage1"] = out["reac_start"].astype(int)
        out["holdup_stage2"] = out["reac_end"].astype(int)

        # With a stage pressure drop the bottom of the column sits above the
        # specified top pressure, and Aspen refuses a feed below its stage
        # pressure. Both the top pressure and the stage count are swept, so the
        # feed pressure has to be computed per case, not fixed.
        dp_stage = float(self.basis.get("stage_pressure_drop", 0.0068))
        margin = float(self.basis.get("feed_pressure_margin", 0.25))
        feed_p = out["pressure"] + dp_stage * (n - 1) + margin
        for tag in ("sa", "meoh", "pump1", "pump2", "cooler"):
            out[f"feed_pressure_{tag}"] = feed_p
        return out

    def apply_constraints(self, df: pd.DataFrame) -> pd.DataFrame:
        """Repair what can be repaired, drop the rest.

        Repairs are deliberately mild: swapping two feed stages or clipping a
        distillate rate preserves the space-filling property of the LHS far better
        than rejecting and resampling, which biases the design toward the interior.
        """
        out = df.copy()

        # Heavy reactant (SA) must enter at or above the light one (MeOH).
        swap = out["feed_sa_stage"] > out["feed_meoh_stage"]
        out.loc[swap, ["feed_sa_stage", "feed_meoh_stage"]] = out.loc[
            swap, ["feed_meoh_stage", "feed_sa_stage"]
        ].values

        # Reactive zone must be a non-empty, in-column interval.
        out["reac_start"] = np.minimum(out["reac_start"], out["n_stages"] - 1)
        out["reac_end"] = np.clip(out["reac_end"], out["reac_start"] + 1, out["n_stages"])

        # Cannot distil more than is fed.
        out["distillate_rate"] = np.minimum(
            out["distillate_rate"], 0.95 * out["total_feed_rate"]
        )

        valid = (out["reac_end"] > out["reac_start"]) & (out["distillate_rate"] > 0)
        return out.loc[valid].reset_index(drop=True)


def sample(space: DesignSpace, n: int, seed: int = 0) -> pd.DataFrame:
    """Draw ``n`` constraint-satisfying samples by scrambled Latin Hypercube."""
    sampler = qmc.LatinHypercube(d=len(space.names), scramble=True, seed=seed)

    frames: list[pd.DataFrame] = []
    collected = 0
    attempt = 0
    while collected < n and attempt < 20:
        draw = sampler.random(n=int((n - collected) * 1.3) + 16)
        df = space.apply_constraints(space.derive(space.unit_to_raw(draw)))
        frames.append(df)
        collected += len(df)
        attempt += 1

    result = pd.concat(frames, ignore_index=True).head(n)
    result.insert(0, "case_id", np.arange(len(result)))
    return result

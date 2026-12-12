"""A physics-flavoured stand-in for Aspen Plus.

WHAT THIS IS: a reduced model that reproduces the qualitative trends of the real
flowsheet -- equilibrium-limited conversion rising with Damkoehler number, purity
rising with reflux and stripping stages then saturating, duty rising linearly with
reflux, and convergence failures clustering in the corners of the design space.

WHAT THIS IS NOT: a validated process model. It exists so the DOE, training,
optimisation and plotting code can be written, tested and debugged before any
Aspen licence time is spent. No number produced here belongs in a report.

The kinetic constants are the real ones from the Aspen ``R-1`` reaction set, so the
conversion trends are at least anchored to the right chemistry.
"""

from __future__ import annotations

import numpy as np

R_GAS = 8.314e-3  # kJ/mol/K

# From the Aspen REAC-DIST R-1 definition.
A1, EA1 = 1.28e16, 135.00   # forward esterification, kJ/mol
A2, EA2 = 1.25e9, 95.09     # reverse hydrolysis, kJ/mol

DH_VAP_MEOH = 35.2          # kJ/mol
DH_VAP_MS = 52.0            # kJ/mol

# Lumped catalyst-activity / holdup-efficiency factor.
# The Aspen rate constants are per second and on a concentration basis, while the
# holdup is molar and flows are per hour. Rather than pretend to a rigorous volume
# and catalyst-loading model, this single constant is calibrated so the base case
# (holdup 2 kmol, 36 reactive stages, 100 kmol/h SA) sits at Da ~ 3, i.e. close to
# but not exactly at the equilibrium ceiling -- which is where the real column sits.
# It is a fitting constant in a stand-in model, nothing more.
CATALYST_FACTOR = 0.047
SECONDS_PER_HOUR = 3600.0


class MockBackend:
    """Duck-type compatible with :class:`mesa_ml.aspen.AspenBackend`."""

    def __init__(
        self,
        config: str | None = None,
        seed: int = 0,
        noise: float = 0.004,
        random_failure_rate: float = 0.03,
    ):
        self.rng = np.random.default_rng(seed)
        self.noise = noise
        # Real sweeps always contain failures nothing in the inputs explains.
        # Set to 0.0 for deterministic trend tests.
        self.random_failure_rate = random_failure_rate

    def open(self) -> None:  # pragma: no cover - nothing to open
        pass

    def close(self) -> None:  # pragma: no cover
        pass

    def __enter__(self) -> "MockBackend":
        return self

    def __exit__(self, *exc: object) -> None:
        pass

    def probe(self) -> dict[str, bool]:
        return {}

    # ------------------------------------------------------------------ model

    @staticmethod
    def _column_temperature(pressure_bar: float) -> float:
        """Representative reactive-zone temperature, K.

        Crude Clausius-Clapeyron style pressure dependence anchored near the
        base-case bottoms temperature of ~152 degC at 2 bar.
        """
        return 398.0 + 34.0 * np.log(max(pressure_bar, 0.2) / 2.0)

    def run_case(self, case: dict) -> dict:
        n_stages = float(case["n_stages"])
        reac_start = float(case["reac_start"])
        reac_end = float(case["reac_end"])
        feed_sa = float(case["feed_sa_stage"])
        rr = float(case["reflux_ratio"])
        dist = float(case["distillate_rate"])
        ratio = float(case["meoh_sa_ratio"])
        pressure = float(case["pressure"])
        holdup = float(case["holdup"])
        sa_flow = float(case.get("sa_flow", 100.0))
        meoh_flow = float(case.get("meoh_flow", ratio * sa_flow))
        total_feed = sa_flow + meoh_flow

        result: dict[str, object] = {"converged": False, "error": ""}

        temp = self._column_temperature(pressure)
        k1 = A1 * np.exp(-EA1 / (R_GAS * temp))
        k2 = A2 * np.exp(-EA2 / (R_GAS * temp))
        k_eq = k1 / k2

        # --- conversion: equilibrium ceiling approached at a rate set by Damkoehler
        n_reactive = max(reac_end - reac_start + 1.0, 1.0)
        damkoehler = (
            k1 * SECONDS_PER_HOUR * CATALYST_FACTOR * holdup * n_reactive
            / max(sa_flow, 1e-6)
        )

        # Equilibrium conversion for SA + MeOH <-> MS + H2O with excess methanol,
        # solving K = x(1+ (x/(r-x)))... reduced to the standard quadratic form.
        x_eq = self._equilibrium_conversion(k_eq, ratio)

        # Reactive distillation pulls water overhead, pushing past the batch
        # equilibrium ceiling. Reflux strengthens that effect, with diminishing
        # returns -- this is the central RD advantage the model must show.
        rd_boost = 1.0 + 0.22 * (1.0 - np.exp(-rr / 2.4))
        conversion = min(0.995, x_eq * rd_boost * (1.0 - np.exp(-damkoehler)))

        # --- purity: separation power available to pull water and methanol overhead
        # Dedicated stripping stages below the reactive zone count fully; reactive
        # stages still separate, just less effectively, hence the 0.25 weight.
        # In the base case the reactive zone spans the whole column, so without that
        # second term the model would predict a separation that cannot happen.
        stripping_stages = max(n_stages - reac_end, 0.0)
        effective_stages = stripping_stages + 0.25 * n_reactive
        sep_capacity = 0.55 * np.log1p(rr) + 0.09 * effective_stages
        water_removal = 1.0 - np.exp(-1.8 * sep_capacity)
        feed_penalty = 0.04 * abs(feed_sa - reac_start) / max(n_stages, 1.0)

        purity = conversion * water_removal * (1.0 - feed_penalty)
        purity = float(np.clip(purity, 0.0, 0.999))

        # --- duties
        vapour = dist * (1.0 + rr)                       # kmol/h up the column
        reb_duty = vapour * DH_VAP_MS * 1000.0 / 3600.0  # kW
        reb_duty *= 1.0 + 0.10 * (pressure - 2.0)
        cond_duty = -0.92 * reb_duty

        ms_flow = sa_flow * conversion
        sa_out = sa_flow * (1.0 - conversion)

        # --- feasibility: where real RD columns actually fail
        fail = self._failure_reason(
            rr=rr, dist=dist, total_feed=total_feed, n_stages=n_stages,
            reac_end=reac_end, stripping_stages=stripping_stages,
            damkoehler=damkoehler, purity=purity,
        )
        if fail:
            result["error"] = fail
            result["runtime_s"] = round(float(self.rng.uniform(4, 25)), 2)
            return result

        eps = self.noise
        result.update(
            converged=True,
            ms_purity=float(np.clip(purity * (1 + self.rng.normal(0, eps)), 0, 1)),
            ms_mass_purity=float(np.clip(purity * 1.004, 0, 1)),
            ms_flow=float(ms_flow * (1 + self.rng.normal(0, eps))),
            sa_out_flow=float(max(sa_out, 0.0)),
            conversion=float(conversion),
            rd_reb_duty=float(reb_duty * (1 + self.rng.normal(0, eps))),
            rd_cond_duty=float(cond_duty),
            col2_reb_duty=float(0.32 * reb_duty),
            col2_cond_duty=float(-0.30 * reb_duty),
            col4_reb_duty=float(0.18 * reb_duty),
            col4_cond_duty=float(-0.17 * reb_duty),
            rd_diameter=float(0.35 * np.sqrt(max(vapour, 1.0))),
            bottoms_temp=float(temp - 273.15),
            status_rd=0, status_col2=0, status_col4=0,
            runtime_s=round(float(self.rng.uniform(8, 60)), 2),
            error="",
        )
        return result

    @staticmethod
    def _equilibrium_conversion(k_eq: float, ratio: float) -> float:
        """Conversion of the limiting reactant at chemical equilibrium.

        For A + B <-> C + D with 1 mol A and `ratio` mol B:
            K = x^2 / ((1-x)(ratio-x))
        """
        a = k_eq - 1.0
        b = -(k_eq * (1.0 + ratio))
        c = k_eq * ratio
        if abs(a) < 1e-9:
            return float(np.clip(c / -b if b else 0.0, 0.0, 0.999))
        disc = max(b * b - 4 * a * c, 0.0)
        roots = [(-b - np.sqrt(disc)) / (2 * a), (-b + np.sqrt(disc)) / (2 * a)]
        valid = [r for r in roots if 0.0 <= r <= min(1.0, ratio)]
        return float(np.clip(min(valid) if valid else 0.0, 0.0, 0.999))

    def _failure_reason(self, **kw) -> str:
        """Mimic the places a rigorous RadFrac actually gives up."""
        if kw["dist"] >= 0.98 * kw["total_feed"]:
            return "material balance infeasible: D approaches total feed"
        if kw["rr"] < 0.8 and kw["dist"] > 0.6 * kw["total_feed"]:
            return "RADFRAC did not converge: insufficient reflux for specified D"
        if kw["n_stages"] < 8:
            return "RADFRAC did not converge: too few stages to meet the D specification"
        if kw["damkoehler"] < 0.01:
            return "RADFRAC did not converge: negligible reaction, trivial solution"
        if kw["n_stages"] > 44 and kw["rr"] > 6.5:
            return "RADFRAC did not converge: maximum iterations exceeded"
        # Stochastic tail -- real sweeps always have unexplained failures.
        if self.random_failure_rate and self.rng.random() < self.random_failure_rate:
            return "RADFRAC did not converge: maximum iterations exceeded"
        return ""

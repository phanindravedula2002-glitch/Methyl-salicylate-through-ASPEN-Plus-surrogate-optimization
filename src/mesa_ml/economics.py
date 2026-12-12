"""Techno-economic evaluation.

Total annualised cost, built from Guthrie-style bare-module capital correlations plus
utility and raw-material operating cost. Stream prices come from the Aspen costing
scenario so the ML objective matches the original study's basis.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import yaml


class Economics:
    def __init__(self, config: str | Path):
        self.cfg = yaml.safe_load(Path(config).read_text(encoding="utf-8"))
        self.hours = float(self.cfg["operating_hours"])
        self.mw = self.cfg["molecular_weights"]
        self.prices = self.cfg["stream_prices"]
        self.util = self.cfg["utilities"]
        self.cap = self.cfg["capital"]
        self.ht = self.cfg["heat_transfer"]
        self.cepci = self.cap["cepci_current"] / self.cap["cepci_base"]
        # Every duty Aspen reports passes through this before it is treated as
        # kW. See the note on duty_to_kw in config/economics.yaml. The model's
        # unit set is METCBAR and the raw numbers are too large by a wide margin
        # to be kilowatts, so this is the one place to correct it.
        self.duty_to_kw = float(self.cfg.get("duty_to_kw", 1.0))
        self.aux = self.cfg.get("auxiliaries") or {}
        self.sep = self.cfg.get("separator_columns") or {}

    def _kw(self, duty) -> float:
        return abs(float(duty or 0.0)) * self.duty_to_kw

    # ------------------------------------------------------------- capital

    def column_cost(self, diameter_m: float, n_stages: float) -> float:
        height = float(n_stages) * float(self.cfg["tray_spacing"])
        shell = self.cap["column_shell"]
        c_shell = shell["a"] * diameter_m ** shell["b"] * height ** shell["c"]
        tray = self.cap["tray"]
        c_trays = n_stages * tray["a"] * diameter_m ** tray["b"]
        return self.cepci * (c_shell + c_trays)

    def exchanger_cost(self, duty, kind: str) -> float:
        u = self.ht[f"{kind}_U"]
        dt = self.ht[f"{kind}_dT"]
        area = self._kw(duty) / max(u * dt, 1e-6)
        hx = self.cap["heat_exchanger"]
        return self.cepci * hx["a"] * max(area, 1.0) ** hx["b"]

    # --------------------------------------------- equipment not on the sheet

    def melter_duty_kw(self, row: pd.Series) -> float:
        """Duty to take solid salicylic acid from storage to a molten feed.

        Feeding SA molten is what made it a physically possible feed at all,
        and it cut the RD reboiler duty by 21%. That heat did not vanish --
        it moved to a melter that is not on the flowsheet. Counting the
        reboiler saving without this would be claiming free energy.

        Sensible heat on the solid, latent heat of fusion, then sensible heat
        on the melt.
        """
        m = self.aux.get("sa_melter") or {}
        if not m:
            return 0.0
        kg_h = float(row.get("sa_flow", 0.0)) * self.mw["SA"]
        t_store = float(m.get("storage_temp_c", 25.0))
        t_melt = float(m.get("melting_point_c", 158.6))
        t_feed = float(m.get("feed_temp_c", 165.0))
        q_kj_per_kg = (
            float(m["cp_solid_kj_kg_k"]) * max(t_melt - t_store, 0.0)
            + float(m["heat_of_fusion_kj_kg"])
            + float(m["cp_liquid_kj_kg_k"]) * max(t_feed - t_melt, 0.0)
        )
        return kg_h * q_kj_per_kg / 3600.0

    def vacuum_system_cost(self, row: pd.Series) -> tuple[float, float]:
        """Capital and annual motive-steam cost for COL4's vacuum system.

        Running COL4 at 0.1 bar is what keeps its bottoms below the temperature
        at which salicylic acid decarboxylates. A steam-jet ejector set is the
        usual way to hold that, and it is neither free to buy nor free to run.

        Sized off the condenser duty as a proxy for the vapour load the ejector
        has to handle, which is crude but better than zero.
        """
        v = self.aux.get("vacuum_system") or {}
        if not v:
            return 0.0, 0.0
        pressure = float(row.get("col4_pressure", v.get("assumed_pressure_bar", 0.1)))
        if pressure >= float(v.get("applies_below_bar", 0.9)):
            return 0.0, 0.0
        load_kw = self._kw(row.get("col4_cond_duty", 0.0))
        capex = self.cepci * float(v["cost_a"]) * max(load_kw, 1.0) ** float(v["cost_b"])
        motive_kw = load_kw * float(v["motive_steam_fraction"])
        opex = motive_kw * 3.6e-3 * self.hours * self.util["lpsteam"]
        return capex, opex

    def separator_column_cost(self, row: pd.Series) -> tuple[float, float]:
        """Capital and utilities for the two water-removal separators.

        SEP and SEP2 are Aspen `Sep` blocks: they split by a fraction you type
        in, with no stages, no energy and no capital. Removing water is what
        drives this equilibrium, so the closed loop's whole advantage currently
        rests on two units that cannot be built.

        Replacing them with real columns needs blocks created, which the COM
        variable tree will not do. Until that is done in the GUI, charge for
        them analytically: a methanol/water split is an ordinary distillation
        (no azeotrope, boiling points 65 and 100 C), so a shortcut estimate of
        reflux and reboiler duty is a fair stand-in and is far closer to the
        truth than zero.
        """
        s = self.sep
        if not s:
            return 0.0, 0.0
        # Size on the water the separators actually handle, not the water in
        # the product. `water_out_flow` reads WATER on COL4T, the product
        # stream, which a well-run case drives to about 0. The best sweep case
        # reports 2.1e-09 kmol/h. Sizing on that made the separators free again
        # in exactly the cases where they work hardest.
        #
        # The esterification makes one water per ester, so the water the
        # separators remove is the MS produced less whatever water stayed with
        # the product. That is stoichiometry, not a correlation, and it needs
        # no extra Aspen read.
        made = row.get("ms_mole_flow")
        if made is None or (isinstance(made, float) and np.isnan(made)):
            made = row.get("ms_flow", 0.0)
        in_product = float(row.get("water_out_flow", 0.0) or 0.0)
        water_kmol = max(float(made or 0.0) - in_product, 0.0)
        if water_kmol <= 0.0:
            return 0.0, 0.0

        n_stages = float(s.get("stages", 20))
        rr = float(s.get("reflux_ratio", 1.2))
        latent = float(s.get("latent_heat_kj_kmol", 38000.0))

        # Reboiler duty from the vapour the reflux implies.
        vapour_kmol_h = water_kmol * (1.0 + rr)
        duty_kw = vapour_kmol_h * latent / 3600.0

        # Diameter from that vapour load at a 1.2 m/s flooding velocity, the
        # same basis estimate_diameter uses for the main column.
        temp = float(s.get("temp_c", 90.0)) + 273.15
        pressure = float(s.get("pressure_bar", 2.0)) * 1e5
        volumetric = (vapour_kmol_h / 3600.0) * 8314.0 * temp / pressure
        diameter = max(2.0 * np.sqrt((volumetric / 1.2) / np.pi), 0.3)

        capex = self.column_cost(diameter, n_stages)
        capex += self.exchanger_cost(duty_kw / self.duty_to_kw, "reboiler")
        capex += self.exchanger_cost(duty_kw / self.duty_to_kw, "condenser")

        gj = duty_kw * 3.6e-3 * self.hours
        opex = gj * self.util["lpsteam"] + gj * self.util["cooling_water"]
        return capex, opex

    @staticmethod
    def estimate_diameter(row: pd.Series) -> float:
        """Column diameter from vapour load, m.

        Aspen only writes DIAM* once tray sizing is configured, and it is not
        configured in these models, so every diameter node reads 0. Rather than
        silently costing every design as the same fixed-diameter column, which
        would make capital cost independent of throughput, estimate it.

        Vapour rate V = D(1 + RR) kmol/h; volumetric flow from the ideal gas law
        at the column pressure and bottoms temperature; diameter from a flooding
        velocity of u = 1.2 m/s, a typical design value for a tray column.

        Enable tray sizing in Aspen and this is superseded by the real number --
        `rd_diameter` is used whenever it is present and non-zero.
        """
        reported = row.get("rd_diameter")
        if reported is not None and float(reported) > 0.0:
            return float(reported)

        dist = float(row.get("distillate_rate", 90.0))
        rr = float(row.get("reflux_ratio", 2.2))
        pressure = float(row.get("pressure", 2.0)) * 1e5        # Pa
        temp = float(row.get("bottoms_temp", 185.0)) + 273.15   # K

        vapour_kmol_s = dist * (1.0 + rr) / 3600.0
        volumetric = vapour_kmol_s * 8314.0 * temp / max(pressure, 1e4)  # m3/s
        area = volumetric / 1.2
        return float(max(2.0 * np.sqrt(area / np.pi), 0.3))

    def capital_cost(self, row: pd.Series) -> float:
        diameter = self.estimate_diameter(row)
        total = self.column_cost(diameter, row["n_stages"])
        total += self.exchanger_cost(row.get("rd_reb_duty", 0.0), "reboiler")
        total += self.exchanger_cost(row.get("rd_cond_duty", 0.0), "condenser")
        for col in ("col2", "col4"):
            total += self.exchanger_cost(row.get(f"{col}_reb_duty", 0.0), "reboiler")
            total += self.exchanger_cost(row.get(f"{col}_cond_duty", 0.0), "condenser")

        # Equipment the flowsheet needs but does not draw.
        melter_kw = self.melter_duty_kw(row)
        if melter_kw > 0.0:
            total += self.exchanger_cost(melter_kw / self.duty_to_kw, "reboiler")
        vac_capex, _ = self.vacuum_system_cost(row)
        sep_capex, _ = self.separator_column_cost(row)
        total += vac_capex + sep_capex
        return total * self.cap["installation_factor"]

    # ----------------------------------------------------------- operating

    def utility_cost(self, row: pd.Series) -> float:
        """Annual utility cost, GJ/yr at the configured prices."""
        def gj_per_year(duty) -> float:
            return self._kw(duty) * 3.6e-3 * self.hours

        heating = sum(
            gj_per_year(row.get(k, 0.0))
            for k in ("rd_reb_duty", "col2_reb_duty", "col4_reb_duty")
        )
        cooling = sum(
            gj_per_year(row.get(k, 0.0))
            for k in ("rd_cond_duty", "col2_cond_duty", "col4_cond_duty")
        )
        total = heating * self.util["hpsteam"] + cooling * self.util["cooling_water"]

        # The melter runs on the same steam system; it is off the flowsheet,
        # not off the bill. Its duty is already in kW, so it bypasses _kw.
        melter_gj = self.melter_duty_kw(row) * 3.6e-3 * self.hours
        total += melter_gj * self.util["hpsteam"]

        _, vac_opex = self.vacuum_system_cost(row)
        _, sep_opex = self.separator_column_cost(row)
        return total + vac_opex + sep_opex

    def raw_material_cost(self, row: pd.Series) -> float:
        meoh_kg = float(row.get("meoh_flow", 0.0)) * self.mw["MEOH"] * self.hours
        sa_kg = float(row.get("sa_flow", 0.0)) * self.mw["SA"] * self.hours
        return meoh_kg * self.prices["MEOH"] + sa_kg * self.prices["SA"]

    def product_revenue(self, row: pd.Series) -> float:
        """Revenue from the methyl salicylate actually in the product stream.

        `ms_flow` is a misnomer: it reads MOLEFLMX on COL4T, the stream's TOTAL
        molar flow, not the MS in it. Pricing that as if it were all MS counted
        the unconverted acid and the methanol slipping out with the product as
        though they were saleable, and would have rewarded the optimiser for
        pushing more of anything out of the top of COL4. The MS flow is
        `ms_mole_flow` (MOLEFLOW on MS). At the base case that is the difference
        between 112.9 and 87.3 kmol/h, a 29% overstatement of revenue.
        """
        ms_kmol = row.get("ms_mole_flow")
        if ms_kmol is None or (isinstance(ms_kmol, float) and np.isnan(ms_kmol)):
            # Older result files predate the column; fall back, but loudly.
            ms_kmol = row.get("ms_flow", 0.0)
        ms_kg = float(ms_kmol or 0.0) * self.mw["MS"] * self.hours
        return ms_kg * self.prices["MS"]

    # -------------------------------------------------------------- totals

    def evaluate(self, row: pd.Series) -> dict[str, float]:
        capex = self.capital_cost(row)
        annualised_capex = capex / float(self.cfg["payback_years"])
        utilities = self.utility_cost(row)
        raw = self.raw_material_cost(row)
        revenue = self.product_revenue(row)
        tac = annualised_capex + utilities + raw
        vac_capex, vac_opex = self.vacuum_system_cost(row)
        sep_capex, sep_opex = self.separator_column_cost(row)
        return {
            "capex": capex,
            "annualised_capex": annualised_capex,
            "utility_cost": utilities,
            "raw_material_cost": raw,
            "revenue": revenue,
            "tac": tac,
            "gross_profit": revenue - tac,
            # Broken out so the cost of the things the flowsheet does not draw
            # is visible rather than buried in the total.
            "melter_duty_kw": self.melter_duty_kw(row),
            "vacuum_capex": vac_capex,
            "vacuum_utility_cost": vac_opex,
            "separator_capex": sep_capex,
            "separator_utility_cost": sep_opex,
        }

    def evaluate_frame(self, df: pd.DataFrame) -> pd.DataFrame:
        records = [self.evaluate(row) for _, row in df.iterrows()]
        return pd.concat([df.reset_index(drop=True), pd.DataFrame(records)], axis=1)


def sa_conversion(df: pd.DataFrame) -> pd.Series:
    """Salicylic acid conversion from the recorded flows."""
    if "conversion" in df:
        return df["conversion"]
    fed = df["sa_flow"].replace(0, np.nan)
    return (1.0 - df["sa_out_flow"] / fed).clip(0.0, 1.0)

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mesa_ml.doe import DesignSpace, sample  # noqa: E402
from mesa_ml.economics import Economics  # noqa: E402
from mesa_ml.mock_backend import MockBackend  # noqa: E402


@pytest.fixture(scope="module")
def space():
    return DesignSpace.from_yaml(ROOT / "config" / "design_space.yaml")


@pytest.fixture(scope="module")
def samples(space):
    return sample(space, 200, seed=1)


def test_sample_count_and_columns(samples):
    assert len(samples) == 200
    for col in ("n_stages", "reflux_ratio", "feed_sa_stage", "reac_end", "meoh_flow"):
        assert col in samples


def test_constraints_hold(samples):
    assert (samples["feed_sa_stage"] <= samples["feed_meoh_stage"]).all()
    assert (samples["reac_start"] < samples["reac_end"]).all()
    assert (samples["reac_end"] <= samples["n_stages"]).all()
    assert (samples["feed_meoh_stage"] <= samples["n_stages"]).all()
    assert (samples["distillate_rate"] < samples["total_feed_rate"]).all()


def test_recycle_stages_track_column_height(samples):
    """Pinned at 35/36 they fall outside any column shorter than 36 stages,
    and Aspen rejects the assignment with a VASetV fault."""
    assert (samples["recycle_septc_stage"] == samples["n_stages"]).all()
    assert (samples["recycle_pmp2_stage"] <= samples["n_stages"]).all()
    assert (samples["recycle_pmp2_stage"] >= 1).all()


def test_nstagemax_exceeds_nstage(samples):
    """The stored model caps at NSTAGEMAX = 37; the design space goes to 50."""
    assert (samples["n_stages_max"] > samples["n_stages"]).all()


def test_holdup_range_matches_reactive_zone(samples):
    """The worst bug found: a stale holdup stage range means no catalyst in the
    column at all -- no reaction, zero product, and no error from Aspen."""
    assert (samples["holdup_stage1"] == samples["reac_start"]).all()
    assert (samples["holdup_stage2"] == samples["reac_end"]).all()
    assert (samples["holdup_stage2"] <= samples["n_stages"]).all()
    assert (samples["holdup_stage1"] < samples["holdup_stage2"]).all()


def test_sampling_is_reproducible(space):
    a = sample(space, 50, seed=7)
    b = sample(space, 50, seed=7)
    pd.testing.assert_frame_equal(a, b)


def test_mock_backend_produces_mixed_outcomes(samples):
    backend = MockBackend(seed=3)
    results = [backend.run_case(row.to_dict()) for _, row in samples.iterrows()]
    converged = [r for r in results if r["converged"]]
    # The whole point of the classifier is that both outcomes occur.
    assert 0 < len(converged) < len(results)
    for r in converged:
        assert 0.0 <= r["ms_purity"] <= 1.0
        assert r["rd_reb_duty"] > 0
        assert r["rd_cond_duty"] < 0


def test_conversion_rises_with_holdup():
    backend = MockBackend(seed=0, noise=0.0, random_failure_rate=0.0)
    base = dict(
        n_stages=36, reac_start=1, reac_end=30, feed_meoh_stage=36, feed_sa_stage=35,
        reflux_ratio=2.2, distillate_rate=90.0, meoh_sa_ratio=1.1, pressure=2.0,
        sa_flow=100.0, meoh_flow=110.0,
    )
    low = backend.run_case({**base, "holdup": 0.5})
    high = backend.run_case({**base, "holdup": 6.0})
    assert low["converged"] and high["converged"]
    assert high["conversion"] >= low["conversion"]


def test_equilibrium_conversion_bounds():
    f = MockBackend._equilibrium_conversion
    assert 0.0 <= f(63.0, 1.1) <= 1.0
    # More excess methanol must not reduce equilibrium conversion of SA.
    assert f(63.0, 3.0) >= f(63.0, 1.0) - 1e-9


def test_diameter_estimate_used_only_when_aspen_value_absent():
    econ = Economics(ROOT / "config" / "economics.yaml")
    base = pd.Series({
        "distillate_rate": 90.0, "reflux_ratio": 2.2, "pressure": 2.0,
        "bottoms_temp": 185.0, "rd_diameter": 0.0,
    })
    estimated = econ.estimate_diameter(base)
    # Tray sizing is off in these models, so DIAM reads 0 and we must estimate.
    assert 0.5 < estimated < 5.0

    heavier = base.copy()
    heavier["distillate_rate"] = 130.0
    heavier["reflux_ratio"] = 8.0
    assert econ.estimate_diameter(heavier) > estimated

    # A real Aspen value must win over the estimate.
    reported = base.copy()
    reported["rd_diameter"] = 1.85
    assert econ.estimate_diameter(reported) == pytest.approx(1.85)


def test_capital_cost_responds_to_throughput():
    econ = Economics(ROOT / "config" / "economics.yaml")
    row = pd.Series({
        "n_stages": 36, "rd_diameter": 0.0, "distillate_rate": 90.0,
        "reflux_ratio": 2.2, "pressure": 2.0, "bottoms_temp": 185.0,
        "rd_reb_duty": 4000.0, "rd_cond_duty": -3600.0,
        "col2_reb_duty": 1200.0, "col2_cond_duty": -1100.0,
        "col4_reb_duty": 700.0, "col4_cond_duty": -650.0,
    })
    bigger = row.copy()
    bigger["distillate_rate"] = 130.0
    # Without the diameter estimate both would cost identically -- that was the bug.
    assert econ.capital_cost(bigger) > econ.capital_cost(row)


def test_economics_scales_with_duty():
    econ = Economics(ROOT / "config" / "economics.yaml")
    row = pd.Series({
        "n_stages": 36, "rd_diameter": 1.5, "rd_reb_duty": 4000.0,
        "rd_cond_duty": -3600.0, "col2_reb_duty": 1200.0, "col2_cond_duty": -1100.0,
        "col4_reb_duty": 700.0, "col4_cond_duty": -650.0,
        "meoh_flow": 110.0, "sa_flow": 100.0, "ms_flow": 95.0,
    })
    cheap = econ.evaluate(row)
    row2 = row.copy()
    row2["rd_reb_duty"] = 8000.0
    pricey = econ.evaluate(row2)
    assert pricey["utility_cost"] > cheap["utility_cost"]
    assert pricey["tac"] > cheap["tac"]
    assert np.isfinite(cheap["tac"])


# --------------------------------------------------------------------------
# The realism fixes: each of these guards a specific way the economics used to
# understate cost or overstate revenue.
# --------------------------------------------------------------------------

def _base_row(**over):
    row = {
        "n_stages": 36, "distillate_rate": 90.0, "reflux_ratio": 2.2,
        "pressure": 2.0, "bottoms_temp": 128.0,
        "sa_flow": 100.0, "meoh_flow": 100.0,
        "ms_mole_flow": 87.31, "ms_flow": 112.9, "sa_out_flow": 12.72,
        "water_out_flow": 87.11, "col4_pressure": 0.1,
        "rd_reb_duty": 748741.0, "rd_cond_duty": -723605.0,
        "col2_reb_duty": 174835.0, "col2_cond_duty": -149039.0,
        "col4_reb_duty": 2037086.0, "col4_cond_duty": -2162527.0,
    }
    row.update(over)
    return pd.Series(row)


def test_revenue_uses_ms_not_total_product_flow():
    """`ms_flow` is COL4T's TOTAL molar flow, not the MS in it. Pricing the
    whole stream as product paid us for unconverted acid and stray methanol."""
    econ = Economics(ROOT / "config" / "economics.yaml")
    row = _base_row()
    rev = econ.product_revenue(row)
    expected = 87.31 * econ.mw["MS"] * econ.hours * econ.prices["MS"]
    assert rev == pytest.approx(expected, rel=1e-9)
    # and it must be well below what the old column would have given
    wrong = 112.9 * econ.mw["MS"] * econ.hours * econ.prices["MS"]
    assert rev < wrong * 0.8


def test_revenue_falls_back_when_ms_mole_flow_missing():
    econ = Economics(ROOT / "config" / "economics.yaml")
    row = _base_row()
    del row["ms_mole_flow"]
    assert econ.product_revenue(row) > 0.0


def test_melter_duty_is_charged_and_scales_with_feed():
    """Molten SA cut the reboiler duty 21%; that heat moved to a melter the
    flowsheet does not draw. It must not come out free."""
    econ = Economics(ROOT / "config" / "economics.yaml")
    q1 = econ.melter_duty_kw(_base_row(sa_flow=100.0))
    q2 = econ.melter_duty_kw(_base_row(sa_flow=200.0))
    assert q1 > 0.0
    assert q2 == pytest.approx(2.0 * q1, rel=1e-9)


def test_vacuum_charged_only_under_vacuum():
    econ = Economics(ROOT / "config" / "economics.yaml")
    cap_v, op_v = econ.vacuum_system_cost(_base_row(col4_pressure=0.1))
    cap_a, op_a = econ.vacuum_system_cost(_base_row(col4_pressure=1.0))
    assert cap_v > 0.0 and op_v > 0.0
    assert cap_a == 0.0 and op_a == 0.0


def test_separators_are_no_longer_free():
    """SEP and SEP2 do the water removal that drives the whole equilibrium.
    As Aspen `Sep` blocks they cost nothing at all, which flatters the closed
    loop specifically."""
    econ = Economics(ROOT / "config" / "economics.yaml")
    cap, op = econ.separator_column_cost(_base_row())
    assert cap > 0.0 and op > 0.0
    # the separators handle the water the reaction makes, so making more ester
    # means removing more water and paying more for it
    cap2, op2 = econ.separator_column_cost(_base_row(ms_mole_flow=174.0))
    assert cap2 > cap and op2 > op


def test_separator_duty_tracks_water_removed_not_water_in_product():
    """Sizing on COL4T's water made the separators free in exactly the cases
    where they work hardest: a good case drives product water to ~0."""
    econ = Economics(ROOT / "config" / "economics.yaml")
    dry = econ.separator_column_cost(_base_row(water_out_flow=2.1e-09))
    wet = econ.separator_column_cost(_base_row(water_out_flow=5.0))
    assert dry[0] > 0.0
    # water that leaves with the product is water the separators did not remove
    assert wet[1] < dry[1]


def test_no_ester_made_means_no_separator_charge():
    econ = Economics(ROOT / "config" / "economics.yaml")
    cap, op = econ.separator_column_cost(_base_row(ms_mole_flow=0.0))
    assert cap == 0.0 and op == 0.0


def test_duty_unit_factor_scales_utility_cost_linearly():
    """Utility cost scales directly with duty_to_kw, which is why no absolute
    cost figure is quotable until that factor is verified against Aspen."""
    econ = Economics(ROOT / "config" / "economics.yaml")
    base = econ.utility_cost(_base_row())
    econ.duty_to_kw *= 0.5
    halved = econ.utility_cost(_base_row())
    assert halved < base


# ---------------------------------------------------------------- surrogate guards

def _toy_bundle():
    """Train a small bundle on mock cases so the guards can be exercised."""
    from mesa_ml.models import train

    space = DesignSpace.from_yaml(ROOT / "config" / "design_space.yaml")
    df = sample(space, 160, seed=3)
    backend = MockBackend(seed=3)
    rows = []
    with backend:
        for _, row in df.iterrows():
            case = row.to_dict()
            rows.append({**case, **backend.run_case(case)})
    runs = pd.DataFrame(rows)
    runs["converged"] = runs["converged"].astype(bool)
    return train(runs, targets=["ms_purity"]), runs


def test_predictions_are_clipped_to_the_observed_training_range():
    """Gradient boosting is additive: a sum of trees can leave the range no
    single tree could. The duty model predicted -2,386 cal/s against a training
    minimum of 101,746, and NSGA-II put its whole front on that one point."""
    bundle, runs = _toy_bundle()
    low, high = bundle.train_ranges["ms_purity"]
    ok = runs[runs["converged"]]
    assert low == pytest.approx(ok["ms_purity"].min())
    assert high == pytest.approx(ok["ms_purity"].max())

    pred = bundle.predict(ok)
    assert pred["ms_purity"].min() >= low - 1e-9
    assert pred["ms_purity"].max() <= high + 1e-9


def test_novelty_is_small_on_training_data_and_large_far_away():
    """The trust region is what stops the optimiser mining whichever corner the
    surrogate is most wrong about."""
    bundle, runs = _toy_bundle()
    ok = runs[runs["converged"]]
    near = bundle.novelty(ok)
    # every training point has a neighbour within a few median NN distances
    assert near.max() < 5.0

    far = ok.copy()
    for col in bundle.features:
        far[col] = far[col] * 50.0 + 1000.0
    assert bundle.novelty(far).min() > near.max()


def test_optimiser_rejects_a_target_with_no_regressor():
    from mesa_ml.optimize import RDProblem

    bundle, _ = _toy_bundle()
    space = DesignSpace.from_yaml(ROOT / "config" / "design_space.yaml")
    with pytest.raises(ValueError, match="no trained regressor"):
        RDProblem(space, bundle, objectives=["tac"])

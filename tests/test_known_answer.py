"""Known-answer test: in a made-up region whose true street-level NO2 we wrote ourselves, the
model must recover the 100 m detail from the satellite's blurry view. See scripts/model_known_answer.py.

The limits below sit well inside what the model achieves (shown in brackets), so a real
regression trips them but random wobble doesn't.
"""
import pytest

TOTAL = 0.005          # the map must keep the satellite's total NO2 within 0.5%


def test_a_assumptions_right_recovers_the_street_map(known_answer):
    r = known_answer["A"]
    assert r["blur_found"] == (5, 20, 6)                  # measures the true blur exactly
    assert r["r2_model"] >= 0.95                          # (0.975)
    assert r["r2_model"] - r["r2_satellite"] >= 0.3       # (0.975 vs 0.41)
    assert r["rho_model"] >= 0.95                         # ranks the 'schools' right (0.99)
    assert abs(r["roadside_model"]) <= 0.10               # right level on major roads (+2%)
    assert r["roadside_satellite"] <= -0.2                # while the satellite misses it (-32%)
    assert abs(r["total_bias"]) <= TOTAL
    assert r["agreement_typical"] <= 0.01


def test_b_still_beats_the_satellite_when_assumptions_are_wrong(known_answer):
    r = known_answer["B"]                                 # NO2 spreads 300 m, 25 hidden kilns, noisier
    assert r["r2_model"] >= 0.85                          # (0.92)
    assert r["r2_model"] - r["r2_satellite"] >= 0.3       # (0.92 vs 0.42)
    assert r["rho_model"] - r["rho_satellite"] >= 0.2     # (0.96 vs 0.61)
    assert r["roadside_model"] <= 0.30                    # overstates roadside a little (+15%)
    assert abs(r["total_bias"]) <= TOTAL
    assert r["agreement_typical"] <= 0.02                 # noisier satellite: the truth itself is 2.2% off


def test_c_does_not_paint_roads_where_roads_add_nothing(known_answer):
    r = known_answer["C"]
    assert r["road_uplift"] <= 0.10                       # (+3%, against +56% in world A)
    assert known_answer["A"]["road_uplift"] >= 0.3
    assert r["r2_model"] >= r["r2_satellite"]             # no worse than the satellite (0.91 vs 0.85)
    assert abs(r["total_bias"]) <= TOTAL
    assert r["agreement_typical"] <= 0.01


@pytest.mark.parametrize("key", ["A", "B", "C"])
def test_the_map_never_goes_below_zero(known_answer, key):
    assert known_answer[key]["maps"]["model"].min() > 0

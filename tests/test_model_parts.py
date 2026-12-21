"""Small checks of the model's building blocks. Each test says, in its name, what must be true."""
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

import model_common as mc
from grids import Grid, block_mean
from model_map import Sharpener, screen, sensor_problem

WIND = (0.96, -0.28)


def test_spreading_moves_no2_around_without_creating_or_losing_any():
    k = mc.spread_kernel(150)
    assert k.sum() == pytest.approx(1.0)
    a = np.zeros((101, 101))
    a[50, 50] = 7.0                                       # one source in the middle
    out = mc.spread(a, 150)
    assert out.sum() == pytest.approx(7.0, rel=1e-9)
    assert out[50, 50] == out.max()                       # strongest at the source
    assert out[50, 53] < out[50, 51]                      # fades with distance


def test_blurring_a_sum_equals_summing_the_blurs():
    """Why a plain-sum recipe can be learned from a blurry satellite and applied to sharp maps."""
    rng = np.random.default_rng(0)
    a, b = rng.random((60, 60)), rng.random((60, 60))
    left = mc.satellite_view(2 * a + 3 * b, 4, 6, WIND)
    right = 2 * mc.satellite_view(a, 4, 6, WIND) + 3 * mc.satellite_view(b, 4, 6, WIND)
    assert np.allclose(left, right)
    # Same for averaging 100 m squares up to 1 km
    assert np.allclose(block_mean(2 * a + 3 * b, 10), 2 * block_mean(a, 10) + 3 * block_mean(b, 10))


def test_the_satellite_sees_no2_downwind():
    a = np.zeros((81, 81))
    a[40, 40] = 1.0
    seen = mc.satellite_view(a, 2, 6, WIND)
    r, c = np.unravel_index(np.argmax(seen), seen.shape)
    assert c - 40 == pytest.approx(6 * WIND[0], abs=1)       # moved east
    assert 40 - r == pytest.approx(6 * WIND[1], abs=1)       # and a little south (rows run south)


def test_fit_finds_a_known_recipe_and_never_goes_below_zero():
    rng = np.random.default_rng(1)
    X = np.column_stack([np.ones(5000), rng.random((5000, 3))])
    y = X @ np.array([20.0, 3.0, 0.0, 5.0]) + rng.normal(0, 0.1, 5000)
    assert mc.fit_nonneg(X, y) == pytest.approx([20.0, 3.0, 0.0, 5.0], abs=0.05)
    y_neg = X @ np.array([20.0, 3.0, -4.0, 5.0])             # "cleaner air from more traffic"
    assert (mc.fit_nonneg(X, y_neg) >= 0).all()


def test_ridge_makes_look_alike_clues_share_the_credit():
    rng = np.random.default_rng(2)
    clue = rng.random(4000)
    X = np.column_stack([np.ones(4000), clue, clue])         # two identical clues
    y = 10 + 6 * clue
    coef = mc.fit_nonneg(X, y, ridge=0.1)
    assert coef[1] == pytest.approx(coef[2], rel=1e-3)
    assert coef[1] + coef[2] == pytest.approx(6, rel=0.1)


def test_training_leaves_out_edges_hills_and_land_beyond_the_road_map():
    n = 60
    layers = {"osm_covered": np.ones((n, n)), "elev": np.full((n, n), 200.0), "no2_col": np.ones((n, n))}
    layers["osm_covered"][:, 50:] = 0                        # "across the border"
    layers["elev"][30, 30] = 900                             # a hill
    m = mc.training_mask(layers, buffer_km=10)
    assert not m[:10].any() and not m[:, :10].any()          # less than 10 km from the edge
    assert not m[:, 41:].any()                               # less than 10 km from the uncovered strip
    assert m[25, 40]                                         # exactly 10 km away is kept
    assert not m[30, 30]
    assert m[25, 25]


def test_a_flat_satellite_with_no_local_sources_gives_a_flat_map():
    coarse = Grid(0, 40_000, 1000, 40, 40)
    fine = Grid(10_000, 30_000, 100, 200, 200)
    P = {s: np.zeros((40, 40)) for s in mc.SOURCES}
    P["no2_col"] = np.full((40, 40), 50.0)
    L = {s: np.zeros((200, 200)) for s in mc.SOURCES}
    names = ["background"] + [f"{p}:{s}" for p in ("local", "regional") for s in mc.SOURCES]
    fit = {"blur": {"local_km": 5, "regional_km": 20, "shift_km": 6, "wind_towards": list(WIND)},
           "names": names, "coef": [20.0] + [1.0] * 12}
    m = Sharpener(fit, coarse=(P, coarse), fine=(L, fine)).make(fit["coef"], 150)[0]
    assert np.allclose(m, 50.0)


START = datetime(2026, 12, 10, 17, tzinfo=timezone.utc)
WORKING = [12.0, 25.5, 41.0, 33.2, 18.7, 9.4, 15.8, 38.1, 52.6, 29.9, 21.3, 14.0]   # rises and falls


def hourly(values, start=START, every_hours=1.0):
    return [(start + timedelta(hours=i * every_hours), v) for i, v in enumerate(values)]


def check(readings):
    kept, stuck, zeros = screen(readings)
    return kept, sensor_problem(len(kept), stuck, zeros)


def test_a_working_sensor_keeps_every_reading():
    kept, problem = check(hourly(WORKING))
    assert kept == WORKING and problem is None


def test_a_stuck_sensor_is_left_out_even_after_one_jump():
    """Barki Road: flat at 22.8, one jump to 24.0, flat again. Over the whole archive it moves by 1.2."""
    flat = [22.8 + 0.1 * (i % 3) for i in range(20)] + [24.0 + 0.1 * (i % 3) for i in range(20)]
    kept, problem = check(hourly(flat))
    assert kept == [] and "stuck" in problem


def test_a_sensor_that_gets_stuck_keeps_its_good_readings():
    """GT Road: worked until 14 December, then stuck at one value."""
    kept, problem = check(hourly(WORKING + [7.1, 7.2, 7.0] * 8))
    assert kept == WORKING and problem is None


def test_a_quiet_morning_is_not_mistaken_for_a_stuck_sensor():
    """Six flat readings over 6 hours happen at clean sites. Stuck means flat for 12 hours or more."""
    quiet = WORKING[:4] + [6.6, 6.7, 7.0, 6.7, 6.9, 6.6] + WORKING[4:]
    kept, problem = check(hourly(quiet))
    assert kept == quiet and problem is None
    kept, _ = check(hourly(quiet, every_hours=2.5))                    # the same flat six, over 12.5 hours
    assert kept == WORKING


def test_flat_readings_count_across_hours_the_pc_missed():
    """Six readings over two days, all within 0.5: the PC was asleep in between, but the sensor is stuck."""
    gappy = hourly([23.9, 24.0], START) + hourly([24.1, 23.9], START + timedelta(days=1)) + \
        hourly([24.0, 24.1], START + timedelta(days=2))
    assert check(gappy)[1].startswith("stuck")


def test_readings_of_exactly_zero_are_left_out():
    kept, problem = check(hourly(WORKING[:6] + [0.0] + WORKING[6:]))       # Multan Road, 13 December
    assert kept == WORKING and problem is None
    assert check(hourly([0.0, 0.0, 0.0, 0.0]))[1].startswith("reads 0")    # Muzaffargarh


def test_one_real_looking_reading_does_not_rescue_a_dead_sensor():
    """Gujrat: zero at every saved hour for 11 days, then one reading of 28."""
    dead = hourly([0.0, 0.0, 0.06, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0], every_hours=24) + \
        hourly([28.0], START + timedelta(days=11))
    kept, problem = check(dead)
    assert kept == [28.0] and "stuck" in problem


def test_too_few_readings_to_compare():
    assert check(hourly(WORKING[:3]))[1] == "only 3 readings"

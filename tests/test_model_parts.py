"""Small checks of the model's building blocks. Each test says, in its name, what must be true."""
import numpy as np
import pytest

import model_common as mc
from grids import Grid, block_mean
from model_map import Sharpener, sensor_problem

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


@pytest.mark.parametrize("mean,n,spread,problem", [
    (23.0, 13, 0.1, "stuck"),
    (0.0, 13, 0.0, "always zero"),
    (30.0, 3, 8.0, "only 3 readings"),
    (30.0, 13, 8.0, None),
])
def test_broken_sensors_are_recognised(mean, n, spread, problem):
    got = sensor_problem(mean, n, spread)
    assert (got is None) if problem is None else (problem in got)

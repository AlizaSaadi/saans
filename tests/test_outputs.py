"""Checks on the real Lahore results (outputs/model/). Skipped where they haven't been built,
for example on GitHub, which doesn't have the input data."""
import csv
import json
import math
from pathlib import Path

import pytest

OUT = Path(__file__).resolve().parent.parent / "outputs" / "model"
needs = pytest.mark.skipif(not (OUT / "map_check.json").exists() or not (OUT / "fit.json").exists(),
                           reason="model outputs not built here (run scripts/model_fit.py and model_map.py)")


def load(name):
    return json.loads((OUT / name).read_text(encoding="utf-8"))


@needs
def test_recipe_numbers_are_never_negative():
    assert all(c >= 0 for c in load("fit.json")["coef"])


@needs
def test_fair_test_beats_the_shortcut_and_the_random_forest():
    pooled = load("fit.json")["fair_test"]["pooled"]
    assert pooled["model+fill"]["r2"] >= pooled["fill"]["r2"] + 0.5
    assert pooled["model+fill"]["r2"] > pooled["forest"]["r2"]


@needs
def test_map_keeps_the_satellites_total_and_stays_close_to_it():
    a = load("map_check.json")["satellite_agreement"]
    assert a["passed"]
    assert abs(a["total_rel_error"]) <= 0.005
    assert a["mean_rel_error"] <= 0.01


@needs
def test_map_covers_pakistan_side_and_stays_positive():
    c = load("map_check.json")["coverage"]
    assert c["nodata_in_pakistan"] == 0
    assert c["min_value"] > 0


@needs
def test_every_school_has_an_estimate_inside_its_range():
    s = load("map_check.json")["schools"]
    assert s["with_estimate"] == s["total"]
    with open(OUT / "schools_no2.csv", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            low, mid, high = float(row["no2_low"]), float(row["no2"]), float(row["no2_high"])
            assert all(math.isfinite(v) for v in (low, mid, high)), row["id"]
            assert low <= mid <= high, row["id"]


@needs
def test_street_map_ranks_stations_better_than_the_satellite():
    st = load("map_check.json")["stations_first_look"]
    if not st:
        pytest.skip("no station archive on this machine")
    assert st["rho_map"] > st["rho_satellite"]

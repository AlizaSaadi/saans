"""Checks on the street map files the website loads (space/static/data/model/, made by
scripts/web_export.py). These files are in the repository, so the checks also run on GitHub."""
import csv
import json
import struct
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "space" / "static" / "data" / "model"
CSV = ROOT / "outputs" / "model" / "schools_no2.csv"


@pytest.fixture(scope="module")
def meta():
    return json.loads((WEB / "model.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def schools():
    data = json.loads((WEB / "schools.json").read_text(encoding="utf-8"))
    return [dict(zip(data["fields"], row)) for row in data["rows"]]


def png_size(path):
    head = path.read_bytes()[:24]
    assert head[:8] == b"\x89PNG\r\n\x1a\n", f"{path.name} isn't a PNG"
    return list(struct.unpack(">II", head[16:24]))


def test_pictures_match_their_description_and_sit_over_lahore(meta):
    assert png_size(WEB / meta["street"]) == meta["size"]
    assert png_size(WEB / meta["satellite"]) == meta["size"]
    (west, north), (east, _), (_, south), _ = meta["corners"]
    assert 74.0 < west < 74.4 < east < 74.8
    assert 31.2 < south < 31.55 < north < 31.9
    assert meta["share_beyond_scale"] < 0.05                 # the colour scale fits almost all of the map


def test_every_school_has_a_sensible_estimate(meta, schools):
    assert len(schools) == meta["schools"]
    (west, north), (east, _), (_, south), _ = meta["corners"]
    for s in schools:
        assert s["low"] <= s["no2"] <= s["high"], s["name"]
        assert s["tier"] in (0, 1, 2, 3) and s["sure"] in (-1, 0, 1), s["name"]
        assert west < s["lon"] < east and south < s["lat"] < north, s["name"]
        assert 0 <= s["percentile"] <= 100


def test_tier_counts_on_the_site_match_the_schools(meta, schools):
    for k, tier in enumerate(meta["tiers"]):
        assert tier["schools"] == sum(s["tier"] == k for s in schools)
        assert tier["sure"] == sum(s["tier"] == k and s["sure"] != 0 for s in schools)
    # The extreme tiers are always clear-cut; "clearly above" never lands in a below-typical tier.
    assert all(s["sure"] != 0 for s in schools if s["tier"] in (0, 3))
    assert not any(s["sure"] > 0 for s in schools if s["tier"] <= 1)


@pytest.mark.skipif(not CSV.exists(), reason="model outputs not built here")
def test_site_files_are_up_to_date_with_the_model(schools):
    with open(CSV, encoding="utf-8") as f:
        model = {(r["name"], round(float(r["lon"]), 5), round(float(r["lat"]), 5)): round(float(r["no2"])) for r in csv.DictReader(f)}
    site = {(s["name"], s["lon"], s["lat"]): s["no2"] for s in schools}
    assert site == model, "run python scripts/web_export.py after changing the model"

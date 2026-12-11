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


@pytest.fixture(scope="module")
def monthly():
    return json.loads((WEB / "schools_monthly.json").read_text(encoding="utf-8"))


def test_monthly_values_line_up_with_the_schools(meta, schools, monthly):
    months = meta["monthly"]["months"]
    assert [m["month"] for m in months] == monthly["months"]
    assert len(monthly["months"]) >= 12                       # a full year for the chart
    assert len(monthly["rows"]) == len(schools)
    for s, row in zip(schools, monthly["rows"]):
        assert len(row) == len(months), s["name"]
        assert all(v is None or 0 < v < 2000 for v in row), s["name"]
    # Winter months (Nov-Feb) average out close to the winter map at each school: the same method
    # on the same days, so a big gap would mean the rows were shuffled.
    winter = [k for k, m in enumerate(monthly["months"]) if m[5:] in ("11", "12", "01", "02")][:4]
    gaps = sorted(abs(sum(row[k] for k in winter) / len(winter) - s["no2"]) / s["no2"]
                  for s, row in zip(schools, monthly["rows"]))
    assert gaps[len(gaps) // 2] < 0.08


def test_typical_school_is_highest_in_winter(meta):
    typical = {m["month"][5:]: m["typical"] for m in meta["monthly"]["months"]}
    assert min(typical[k] for k in ("12", "01")) > max(typical[k] for k in ("06", "07", "08"))


MONTHLY = ROOT / "outputs" / "model" / "monthly.json"


@pytest.mark.skipif(not MONTHLY.exists(), reason="model outputs not built here")
def test_monthly_file_is_up_to_date_with_the_model(monthly):
    model = json.loads(MONTHLY.read_text(encoding="utf-8"))
    assert sorted(map(tuple, monthly["rows"])) == sorted(map(tuple, model["schools"].values())), \
        "run python scripts/web_export.py after model_monthly.py"


@pytest.mark.skipif(not MONTHLY.exists(), reason="model outputs not built here")
def test_every_month_keeps_the_satellite_total():
    for m in json.loads(MONTHLY.read_text(encoding="utf-8"))["months"]:
        assert abs(m["total_kept"]) < 0.005, m["month"]       # same rule as the winter map


def test_glow_fades_out_around_the_street_map(meta):
    """The soft edge (halo.png) must surround the street map and fade to nothing at its own edge."""
    import warnings
    import rasterio
    halo = meta["halo"]
    assert png_size(WEB / halo["file"]) == halo["size"]
    (west, north), (east, _), (_, south), _ = meta["corners"]
    (hw, hn), (he, _), (_, hs), _ = halo["corners"]
    assert hw < west and he > east and hs < south and hn > north
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")                       # a plain picture has no map position
        with rasterio.open(WEB / halo["file"]) as src:
            assert src.count == 4                             # colour + see-through
            alpha = src.read(4)
    frame = [alpha[0], alpha[-1], alpha[:, 0], alpha[:, -1]]
    assert max(int(f.max()) for f in frame) <= 3             # gone by the outer edge
    h, w = alpha.shape
    assert alpha[h // 2, w // 2] == 255                       # solid under the middle of the map

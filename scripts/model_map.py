"""Draw Lahore's NO2 at 100 m and score every school. docs/MODEL.md explains it in plain words.

Usage:
    python scripts/model_map.py            (run scripts/model_fit.py first)

For each 100 m square:

    street map = local NO2 made within a few hundred metres     (sharp: recipe x 100 m clues)
               + everything else the satellite saw              (smooth: satellite minus its
                                                                 blurry view of the local part)

so the satellite, looking at our map, would see what it really saw. The map is made 100
times, each with a recipe refitted on resampled land (model_fit.py) and a spreading distance
between 75 and 300 m; the spread between them is the uncertainty.

Writes to outputs/model/:
    no2_lahore_100m.tif   middle estimate, 5% and 95% bounds, and the raw satellite (µmol/m²)
    schools_no2.csv/.geojson   every school with its estimate, range and rank
    map_check.json        checks: agreement with the satellite, coverage, station comparison
"""
from __future__ import annotations

import csv
import json
import time
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import rasterio
from scipy import ndimage
from scipy.stats import rankdata, spearmanr

import model_common as mc
from grids import CRS, block_mean

MEMBERS = 100
LENGTHS_M = [75, 106, 150, 212, 300]          # how far street-level NO2 spreads (central: 150 m)
CENTRAL_M = 150
# Correction rounds when filling in the smooth part. The known-answer test (model_known_answer.py)
# showed that each round copies more of the satellite's noise onto the map and moves it away from
# the truth, so none are used.
FILL_ROUNDS = 0
TOTAL_LIMIT, TYPICAL_LIMIT = 0.005, 0.01      # satellite agreement: whole-area total, typical 1 km cell
NODATA = -9999.0
ARCHIVE = mc.ROOT / "archive" / "stations"     # git worktree of the station-archive branch


class Sharpener:
    """Turns a recipe into a 100 m Lahore map that still agrees with the satellite."""

    def __init__(self, fit: dict, coarse=None, fine=None):
        """coarse/fine: (layers, grid) for the 1 km region and the 100 m city.
        They default to central Punjab and Lahore; the known-answer test passes a made-up world."""
        self.P, self.pg = coarse or mc.punjab()
        self.L, self.lg = fine or mc.lahore()
        b = fit["blur"]
        self.blur = mc.Blur(b["local_km"], b["regional_km"], b["shift_km"], tuple(b["wind_towards"]))
        self.local_idx = [fit["names"].index(f"local:{s}") for s in mc.SOURCES]
        self.r0, self.c0 = self.lg.at_scale(1000).offset_in(self.pg)
        self.h1, self.w1 = self.lg.h // 10, self.lg.w // 10
        # The 100 m clues, spread over each distance once (reused by every map version)
        self.spread = {m: np.stack([mc.spread(self.L[s], m).astype(np.float32) for s in mc.SOURCES])
                       for m in LENGTHS_M}
        # Where each 100 m centre falls on the 1 km Punjab grid, for smooth (bilinear) filling
        xs = self.lg.x0 + (np.arange(self.lg.w) + 0.5) * self.lg.scale
        ys = self.lg.y1 - (np.arange(self.lg.h) + 0.5) * self.lg.scale
        cols = (xs - self.pg.x0) / self.pg.scale - 0.5
        rows = (self.pg.y1 - ys) / self.pg.scale - 0.5
        self.coords = np.meshgrid(rows, cols, indexing="ij")

    def lahore_1km(self, arr: np.ndarray) -> np.ndarray:
        return arr[self.r0:self.r0 + self.h1, self.c0:self.c0 + self.w1]

    def fill_smooth(self, smooth1: np.ndarray, rounds: int) -> np.ndarray:
        """Fill the smooth 1 km part in smoothly at 100 m, keeping each 1 km block's average.

        A straight-line (bilinear) fill alone doesn't keep block averages exactly. Each round
        measures what each block is still missing and fills that in too.
        """
        smooth100 = ndimage.map_coordinates(smooth1, self.coords, order=1, mode="nearest")
        for _ in range(rounds):
            missing = np.zeros_like(smooth1)
            self.lahore_1km(missing)[:] = self.lahore_1km(smooth1) - block_mean(smooth100, 10)
            smooth100 += ndimage.map_coordinates(missing, self.coords, order=1, mode="nearest")
        return smooth100

    def make(self, coef, length_m: float, rounds: int | None = None):
        """(map at 100 m, local part at 100 m, smooth part at 1 km, local part at 1 km) for one recipe."""
        c = np.asarray(coef)[self.local_idx]
        local100 = np.tensordot(c, self.spread[length_m], axes=1)
        local1 = sum(ci * self.P[s] for ci, s in zip(c, mc.SOURCES))
        self.lahore_1km(local1)[:] = block_mean(local100, 10)          # same numbers at both scales
        seen = mc.satellite_view(local1, self.blur.local_km, self.blur.shift_km, self.blur.wind)
        smooth1 = self.P["no2_col"] - seen
        smooth100 = self.fill_smooth(smooth1, FILL_ROUNDS if rounds is None else rounds)
        return local100 + smooth100, local100, smooth1, local1


MIN_READINGS = 6          # usable readings a station needs before it is compared with the map
# A stuck sensor: STUCK_READINGS or more readings in a row, spanning STUCK_HOURS or more, that all
# stay within STUCK_RANGE of each other. Real NO2 rises and falls through the day. A working sensor
# can be this flat for 6 hours on a quiet morning (seen at Jhelum and Bahawalpur), but not for 12.
STUCK_RANGE = 0.5         # µg/m³
STUCK_READINGS = 6
STUCK_HOURS = 12

Readings = list[tuple[datetime, float]]


def station_readings(path: Path) -> dict[str, Readings]:
    """Every NO2 reading per station, oldest first, one per hour. Readings the EPA flagged are left out.

    The archive keeps every raw reading. Screening for broken sensors happens here, when the
    readings are used (see screen).
    """
    by_station: dict[str, dict[datetime, float]] = {}
    for f in sorted(path.rglob("*.csv")):
        with open(f, encoding="utf-8", newline="") as fh:
            for r in csv.DictReader(fh):
                flags = (r.get("pollutant_flags") or "") + (r.get("qa_removed") or "")
                try:
                    v = float(r["no2"])
                    at = datetime.fromisoformat(r["timestamp"].replace("Z", "+00:00"))
                except (TypeError, ValueError):
                    continue
                if "no2" in flags.lower() or v < 0:
                    continue
                by_station.setdefault(r["station_id"], {})[at] = v
    return {k: sorted(v.items()) for k, v in by_station.items()}


def stuck_readings(readings: Readings) -> list[bool]:
    """For each reading, whether it is part of a stuck stretch (see STUCK_RANGE).

    "In a row" counts the saved readings, so a stretch can run across hours the PC missed.
    The sensor is judged stretch by stretch, not over the whole archive: one jump (Barki Road on
    14 December) or one odd reading (Gujrat on 21 December) can't hide weeks of stuck readings,
    and a sensor that worked before it got stuck (GT Road) keeps its good readings.
    """
    stuck = [False] * len(readings)
    for i, (start, first) in enumerate(readings):
        lo = hi = first
        j = i
        while j + 1 < len(readings):
            nxt = readings[j + 1][1]
            if max(hi, nxt) - min(lo, nxt) >= STUCK_RANGE:
                break
            j += 1
            lo, hi = min(lo, nxt), max(hi, nxt)
        if j - i + 1 >= STUCK_READINGS and readings[j][0] - start >= timedelta(hours=STUCK_HOURS):
            stuck[i:j + 1] = [True] * (j + 1 - i)
    return stuck


def screen(readings: Readings) -> tuple[list[float], int, int]:
    """(readings kept, readings left out as stuck, readings left out for being exactly 0).

    A reading of exactly 0 isn't a measurement: the air in a Punjab town always has some NO2.
    """
    stuck = stuck_readings(readings)
    kept = [v for (_, v), s in zip(readings, stuck) if not s and v != 0]
    zeros = sum(1 for (_, v), s in zip(readings, stuck) if not s and v == 0)
    return kept, sum(stuck), zeros


def sensor_problem(kept: int, stuck: int, zeros: int) -> str | None:
    """Why a station can't be compared, or None if enough of its readings look like a working sensor."""
    if kept >= MIN_READINGS:
        return None
    total = kept + stuck + zeros
    if stuck and stuck >= zeros:
        return f"stuck: {stuck} of {total} readings barely moved for {STUCK_HOURS} hours or more"
    if zeros:
        return f"reads 0: {zeros} of {total} readings are exactly 0"
    return f"only {kept} readings"


def write_tif(path: Path, grid, bands: dict[str, np.ndarray]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(path, "w", driver="GTiff", width=grid.w, height=grid.h, count=len(bands),
                       dtype="float32", crs=CRS, transform=grid.affine(), nodata=NODATA,
                       compress="deflate", predictor=3, tiled=True) as ds:
        for i, (name, arr) in enumerate(bands.items(), 1):
            ds.write(np.where(np.isfinite(arr), arr, NODATA).astype(np.float32), i)
            ds.set_band_description(i, name)


def main() -> None:
    t0 = time.time()
    fit = json.loads((mc.OUT / "fit.json").read_text(encoding="utf-8"))
    sh = Sharpener(fit)
    L, lg = sh.L, sh.lg
    pakistan = L["osm_covered"] >= 0.5                        # the road map stops at the border
    print(f"Lahore grid {lg.w} x {lg.h} at 100 m; {pakistan.mean():.0%} of the box is on the Pakistan side.")

    # Central map, and the check that the satellite would see what it really saw
    central, local100, smooth1, local1 = sh.make(fit["coef"], CENTRAL_M)
    seen = sh.lahore_1km(mc.satellite_view(local1, sh.blur.local_km, sh.blur.shift_km, sh.blur.wind))
    seen = seen + block_mean(central - local100, 10)
    sat1 = sh.lahore_1km(sh.P["no2_col"])
    inside = (block_mean(L["osm_covered"], 10) >= 0.99)
    err = np.abs(seen - sat1)[inside] / sat1[inside]
    total = float(seen[inside].sum() / sat1[inside].sum() - 1)
    naive = np.abs(block_mean(central, 10) - sat1)[inside] / sat1[inside]
    agree_ok = abs(total) <= TOTAL_LIMIT and err.mean() <= TYPICAL_LIMIT
    print(f"\nCheck 1. Seen like the satellite, over {inside.sum()} 1 km cells: total NO2 kept within {total:+.3%} "
          f"(limit ±{TOTAL_LIMIT:.1%}), typical cell {err.mean():.2%} (limit {TYPICAL_LIMIT:.0%}), "
          f"worst cell {err.max():.2%}. {'PASS' if agree_ok else 'FAIL'}")
    print(f"         (The worst cell isn't a pass/fail rule: the satellite's own noise moves single cells by a few %;\n"
          f"          in the known-answer test even the true map is 5–10% off in its worst cell.)")
    print(f"         (A plain 1 km average of the map differs from the satellite cell by {naive.mean():.0%} "
          f"on average, max {naive.max():.0%}: expected, the satellite cell is a ~5 km blur.)")

    # 100 versions of the map
    rng = np.random.default_rng(7)
    boot = np.asarray(fit["coef_boot"])
    cube = np.empty((MEMBERS, lg.h, lg.w), dtype=np.float32)
    lengths = rng.choice(LENGTHS_M, MEMBERS)
    for i in range(MEMBERS):
        cube[i] = sh.make(boot[i % len(boot)], int(lengths[i]))[0]
    p5, p50, p95 = np.percentile(cube, [5, 50, 95], axis=0)
    del cube
    for a in (p5, p50, p95, central):
        a[~pakistan] = np.nan
    sat100 = np.where(pakistan, L["no2_col"], np.nan)
    print(f"\nMade {MEMBERS} versions of the map in {time.time() - t0:.0f} s so far.")
    lo, hi = np.nanpercentile(p50, [1, 99])
    slo, shi = np.nanpercentile(sat100, [1, 99])
    print(f"   street map: 1st–99th percentile {lo:.0f}–{hi:.0f} µmol/m² (satellite alone: {slo:.0f}–{shi:.0f})")
    width = (p95 - p5) / p50
    print(f"   typical 5–95% range: ±{np.nanmedian(width) / 2:.0%} of the value (widest 1%: ±{np.nanpercentile(width, 99) / 2:.0%})")
    near = pakistan & (L["dist_major"] <= 50)
    far = pakistan & (L["dist_major"] >= 1000)
    ratio = p50 / sat100
    print(f"   on major roads the map is {np.nanmean(ratio[near]) - 1:+.0%} vs the satellite; "
          f"over 1 km from one, {np.nanmean(ratio[far]) - 1:+.0%}")
    print(f"   lowest value anywhere: {np.nanmin(p5):.1f} (must stay above 0)")

    # Schools
    schools = list(csv.DictReader(open(mc.ROOT / "data/schools/schools_lahore.csv", encoding="utf-8")))
    r, c = mc.lonlat_to_cells(lg, [float(s["lon"]) for s in schools], [float(s["lat"]) for s in schools])
    ok = (r >= 0) & (r < lg.h) & (c >= 0) & (c < lg.w)
    r, c = np.where(ok, r, 0), np.where(ok, c, 0)
    v50, v5, v95, vsat = p50[r, c], p5[r, c], p95[r, c], sat100[r, c]
    has = ok & np.isfinite(v50)
    typical = float(np.median(v50[has]))
    pct = np.full(len(schools), np.nan)
    pct[has] = (rankdata(v50[has]) - 0.5) / has.sum() * 100
    rows_out = []
    for i, s in enumerate(schools):
        if not has[i]:
            continue
        tier = ("Highest 10%" if pct[i] >= 90 else "Above typical" if pct[i] >= 50
                else "Lowest 10%" if pct[i] < 10 else "Below typical")
        rows_out.append({
            "id": s["id"], "name": s["name"], "sector": s["sector"], "type": s["type"], "gender": s["gender"],
            "location": s["location"], "lat": s["lat"], "lon": s["lon"],
            "no2": round(float(v50[i]), 1), "no2_low": round(float(v5[i]), 1), "no2_high": round(float(v95[i]), 1),
            "satellite": round(float(vsat[i]), 1),
            "vs_typical": round(float(v50[i] / typical), 2), "percentile": round(float(pct[i]), 1), "tier": tier,
            "clearly_above_typical": bool(v5[i] > typical), "clearly_below_typical": bool(v95[i] < typical),
            "major_road_m": round(float(L["dist_major"][r[i], c[i]])),
        })
    print(f"\nSchools: {has.sum():,} of {len(schools):,} have an estimate "
          f"({(~ok).sum()} outside the box, {(ok & ~has).sum()} on the far side of the border).")
    print(f"   typical school: {typical:.0f} µmol/m²; highest {max(x['no2'] for x in rows_out):.0f}, "
          f"lowest {min(x['no2'] for x in rows_out):.0f}")
    above = sum(x["clearly_above_typical"] for x in rows_out)
    below = sum(x["clearly_below_typical"] for x in rows_out)
    print(f"   clearly above typical (even the low end of the range): {above:,}; clearly below: {below:,}")
    by_road = [x for x in rows_out if x["location"] != "approximate"]
    near_s = [x["no2"] for x in by_road if x["major_road_m"] <= 100]
    far_s = [x["no2"] for x in by_road if x["major_road_m"] >= 500]
    print(f"   schools within 100 m of a major road: {len(near_s)}, average {np.mean(near_s):.0f}; "
          f"500 m or more away: {len(far_s)}, average {np.mean(far_s):.0f}")
    for sector in ["government", "government_unlisted", "private_or_unknown"]:
        vals = [x["no2"] for x in by_road if x["sector"] == sector]
        if vals:
            print(f"   {sector:<20} {len(vals):>5} schools, median {np.median(vals):.0f}")

    # Station check (early: days of readings, from this winter, against last winter's satellite)
    station_check = None
    if ARCHIVE.exists():
        readings = station_readings(ARCHIVE)
        stations = list(csv.DictReader(open(mc.EE / "stations.csv", encoding="utf-8")))
        sr, scc = mc.lonlat_to_cells(lg, [float(s["lon"]) for s in stations], [float(s["lat"]) for s in stations])
        pts, left_out = [], {}
        for s, rr, cc in zip(stations, sr, scc):
            if not (0 <= rr < lg.h and 0 <= cc < lg.w and np.isfinite(p50[rr, cc])):
                continue
            if s["station_id"] not in readings:
                left_out[s["name"]] = "no readings"
                continue
            kept, stuck, zeros = screen(readings[s["station_id"]])
            problem = sensor_problem(len(kept), stuck, zeros)
            if problem:
                left_out[s["name"]] = problem
                continue
            pts.append((s["name"], float(np.mean(kept)), len(kept), stuck + zeros,
                        float(p50[rr, cc]), float(sat100[rr, cc])))
        if len(pts) >= 5:
            obs = [p[1] for p in pts]
            rho_map = spearmanr(obs, [p[4] for p in pts]).statistic
            rho_sat = spearmanr(obs, [p[5] for p in pts]).statistic
            hours = int(np.median([p[2] for p in pts]))
            print(f"\nStation check ({len(pts)} Lahore stations, about {hours} hourly readings each, "
                  f"this winter vs last winter's satellite):")
            print(f"   rank agreement with stations: street map ρ = {rho_map:.2f}; satellite alone ρ = {rho_sat:.2f}")
            for p in sorted(pts, key=lambda t: -t[1]):
                dropped = f"   ({p[3]} stuck or zero readings left out)" if p[3] else ""
                print(f"   {p[0]:<34} station {p[1]:5.1f}   map {p[4]:5.0f}   satellite {p[5]:5.0f}{dropped}")
            for name, why in left_out.items():
                print(f"   left out: {name} ({why})")
            station_check = {"stations": len(pts), "hours_median": hours, "rho_map": round(float(rho_map), 3),
                             "rho_satellite": round(float(rho_sat), 3), "left_out": left_out,
                             "points": [{"name": p[0], "station_no2": round(p[1], 1), "readings": p[2],
                                         "readings_left_out": p[3], "map": round(p[4], 1),
                                         "satellite": round(p[5], 1)} for p in pts]}

    # Save
    write_tif(mc.OUT / "no2_lahore_100m.tif", lg, {"no2": p50, "no2_low": p5, "no2_high": p95, "satellite": sat100})
    with open(mc.OUT / "schools_no2.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows_out[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows_out)
    feats = [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [float(x["lon"]), float(x["lat"])]},
              "properties": {k: v for k, v in x.items() if k not in ("lat", "lon")}} for x in rows_out]
    (mc.OUT / "schools_no2.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": feats},
                                                           ensure_ascii=False), encoding="utf-8")
    nodata_pk = float(np.mean(~np.isfinite(p50[pakistan])))
    mc.save_json(mc.OUT / "map_check.json", {
        "members": MEMBERS, "spread_lengths_m": LENGTHS_M, "central_spread_m": CENTRAL_M,
        "satellite_agreement": {"cells_1km": int(inside.sum()), "total_rel_error": round(total, 5),
                                "mean_rel_error": round(float(err.mean()), 4), "max_rel_error": round(float(err.max()), 4),
                                "gate": f"|total| <= {TOTAL_LIMIT:.1%} and typical cell <= {TYPICAL_LIMIT:.0%}",
                                "passed": bool(agree_ok)},
        "coverage": {"box_share_pakistan": round(float(pakistan.mean()), 3), "nodata_in_pakistan": round(nodata_pk, 4),
                     "min_value": round(float(np.nanmin(p5)), 2)},
        "schools": {"with_estimate": len(rows_out), "total": len(schools), "typical": round(typical, 1),
                    "clearly_above_typical": above, "clearly_below_typical": below},
        "stations_first_look": station_check,
    })
    print(f"\nSaved outputs/model/ (map, schools, checks) in {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()

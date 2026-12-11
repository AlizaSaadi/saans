"""Shared pieces of the Saans NO2 model. docs/MODEL.md explains the idea in plain words.

The model in one line:

    NO2 at a place = background + a x (major roads nearby) + b x (other roads nearby) + ...

with every number (background, a, b, ...) zero or more. It is learned from the satellite's
blurry ~5 km view and then applied to sharp 100 m data. That works because the recipe is
a plain sum: blurring the sum gives the same answer as summing the blurred pieces.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import rasterio
from scipy import ndimage
from scipy.optimize import nnls
from scipy.signal import fftconvolve

from grids import CRS, Grid

ROOT = Path(__file__).resolve().parent.parent
EE, OSM = ROOT / "data" / "ee", ROOT / "data" / "osm"
OUT = ROOT / "outputs" / "model"

# Things that make NO2. Each one may only push NO2 up (its number is >= 0).
SOURCES = ["road_major", "road_secondary", "road_local", "built", "pop", "ntl"]
LABELS = {
    "background": "Background (air that arrives from elsewhere)",
    "road_major": "Major roads (motorways, trunk, primary)",
    "road_secondary": "Secondary and tertiary roads",
    "road_local": "Local streets",
    "built": "Built-up land",
    "pop": "Residents",
    "ntl": "Night-time light (activity, industry)",
}

# Towns used for the fair test: each is hidden in turn and predicted from the rest.
CITIES = {
    "Lahore": (74.34, 31.55), "Faisalabad": (73.08, 31.42), "Gujranwala": (74.19, 32.16),
    "Sialkot": (74.53, 32.49), "Sheikhupura": (73.98, 31.71), "Kasur": (74.45, 31.12),
    "Okara": (73.45, 30.81), "Sahiwal": (73.10, 30.66), "Hafizabad": (73.69, 32.07),
    "Chiniot": (72.98, 31.72), "Sargodha": (72.67, 32.08),
}


def read_stack(*paths: Path) -> tuple[dict[str, np.ndarray], Grid]:
    """All bands of one or more GeoTIFFs on the same grid, as float arrays with NaN for no data."""
    layers, grid = {}, None
    for path in paths:
        with rasterio.open(path) as ds:
            t = ds.transform
            g = Grid(x0=t.c, y1=t.f, scale=int(round(t.a)), w=ds.width, h=ds.height)
            if grid is not None and g != grid:
                raise ValueError(f"{path.name} is on a different grid from the files before it")
            grid = g
            for i, name in enumerate(ds.descriptions, 1):
                a = ds.read(i).astype(np.float64)
                if ds.nodata is not None:
                    a[a == ds.nodata] = np.nan
                layers[name] = a
    return layers, grid


def punjab() -> tuple[dict[str, np.ndarray], Grid]:
    return read_stack(EE / "punjab_1km.tif", OSM / "roads_punjab_1km.tif")


def lahore() -> tuple[dict[str, np.ndarray], Grid]:
    return read_stack(EE / "lahore_100m.tif", OSM / "roads_lahore_100m.tif")


def wind_direction(layers: dict[str, np.ndarray]) -> tuple[float, float]:
    """Unit vector (east, north) the average midday wind blows towards."""
    u, v = np.nanmean(layers["wind_u"]), np.nanmean(layers["wind_v"])
    n = math.hypot(u, v)
    return u / n, v / n


def satellite_view(arr: np.ndarray, sigma_km: float, shift_km: float, wind: tuple[float, float],
                   scale_m: int = 1000) -> np.ndarray:
    """What the satellite would see of a map: blurred by sigma_km, and moved shift_km downwind.

    The blur stands for the satellite's large footprint (about 3.5 x 5.5 km) plus the mixing of
    the air. The shift stands for the wind carrying NO2 away from where it was made.
    """
    px = 1000 / scale_m
    out = ndimage.gaussian_filter(arr, sigma_km * px, mode="nearest") if sigma_km else arr.copy()
    if shift_km:
        east, north = wind[0] * shift_km * px, wind[1] * shift_km * px
        out = ndimage.shift(out, (-north, east), order=1, mode="nearest")   # rows run south
    return out


def spread_kernel(length_m: float, scale_m: int = 100) -> np.ndarray:
    """How NO2 made in one cell spreads to its neighbours: falls off as exp(-distance / length).

    It adds up to 1, so spreading moves NO2 around without creating or losing any.
    """
    r = max(1, math.ceil(5 * length_m / scale_m))
    yy, xx = np.mgrid[-r:r + 1, -r:r + 1] * float(scale_m)
    k = np.exp(-np.hypot(xx, yy) / length_m)
    return k / k.sum()


def spread(arr: np.ndarray, length_m: float, scale_m: int = 100) -> np.ndarray:
    """Spread a 100 m source map the way street-level NO2 spreads (a few hundred metres)."""
    k = spread_kernel(length_m, scale_m)
    r = k.shape[0] // 2
    padded = np.pad(arr, r, mode="edge")
    return fftconvolve(padded, k, mode="same")[r:-r, r:-r]


@dataclass(frozen=True)
class Blur:
    """How the satellite sees the ground, measured in model_fit.py.

    local_km:    blur of NO2 made nearby (the satellite's footprint plus a little mixing)
    regional_km: blur of the haze that builds up over the whole region
    shift_km:    how far downwind the satellite sees NO2 from where it was made
    """
    local_km: float
    regional_km: float
    shift_km: float
    wind: tuple[float, float]


def features(layers: dict[str, np.ndarray], blur: Blur) -> tuple[np.ndarray, list[str]]:
    """Every source seen through the satellite twice (local and regional), plus a constant.

    Returns an array of shape (cells, 1 + 2 x sources) and the column names.
    """
    cols, names = [np.ones(layers[SOURCES[0]].size)], ["background"]
    for part, km in (("local", blur.local_km), ("regional", blur.regional_km)):
        for s in SOURCES:
            cols.append(satellite_view(layers[s], km, blur.shift_km, blur.wind).ravel())
            names.append(f"{part}:{s}")
    return np.column_stack(cols), names


def fit_nonneg(X: np.ndarray, y: np.ndarray, ridge: float = 0.0) -> np.ndarray:
    """Least-squares fit with every number >= 0.

    Columns are rescaled first so none dominates. ridge > 0 makes clues that say the same
    thing share the credit instead of one taking all of it (the constant is not affected).
    """
    scale = X.std(axis=0)
    scale[scale == 0] = 1.0
    scale[0] = 1.0                       # the constant column stays as it is
    Xs, ys = X / scale, y
    if ridge:
        n, p = Xs.shape
        Xs = np.vstack([Xs, math.sqrt(ridge * n) * np.eye(p)[1:]])
        ys = np.concatenate([y, np.zeros(p - 1)])
    coef, _ = nnls(Xs, ys, maxiter=50 * X.shape[1])
    return coef / scale


def r2(y: np.ndarray, pred: np.ndarray) -> float:
    return float(1 - np.sum((y - pred) ** 2) / np.sum((y - y.mean()) ** 2))


def lonlat_to_cells(grid: Grid, lon, lat) -> tuple[np.ndarray, np.ndarray]:
    from rasterio.warp import transform
    xs, ys = transform("EPSG:4326", CRS, list(np.atleast_1d(lon)), list(np.atleast_1d(lat)))
    return grid.cell_of(np.asarray(xs), np.asarray(ys))


def distance_km(grid: Grid, lon: float, lat: float) -> np.ndarray:
    """Distance of every cell centre from a point, in km."""
    from rasterio.warp import transform
    (x,), (y,) = transform("EPSG:4326", CRS, [lon], [lat])
    cx = grid.x0 + (np.arange(grid.w) + 0.5) * grid.scale
    cy = grid.y1 - (np.arange(grid.h) + 0.5) * grid.scale
    return np.hypot(cx[None, :] - x, cy[:, None] - y) / 1000


def training_mask(layers: dict[str, np.ndarray], buffer_km: float = 15) -> np.ndarray:
    """1 km cells safe to learn from.

    Leaves out cells within buffer_km of the box edge or of land outside our road map
    (OpenStreetMap's Pakistan extract stops at the border, so a blur there would see
    India as road-free), and hills above 400 m, which are unlike the plains.
    """
    outside = layers["osm_covered"] < 0.99
    edge = np.zeros_like(outside)
    edge[[0, -1], :] = True
    edge[:, [0, -1]] = True
    return ((ndimage.distance_transform_edt(~outside) >= buffer_km)
            & (ndimage.distance_transform_edt(~edge) >= buffer_km)
            & (layers["elev"] < 400) & np.isfinite(layers["no2_col"]))


def save_json(path: Path, obj) -> None:
    def plain(o):
        if isinstance(o, np.generic):
            return o.item()
        raise TypeError(f"can't save {type(o).__name__}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False, default=plain) + "\n", encoding="utf-8")

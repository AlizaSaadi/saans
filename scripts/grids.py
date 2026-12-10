"""The map grids every Saans script shares, so all layers line up cell for cell.

All grids are in UTM zone 43N (metres) and snapped to whole kilometres, so a 100 m
grid and a 1 km grid over the same area nest exactly: each 1 km cell holds 10 x 10
cells of 100 m.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, replace

import numpy as np
from rasterio.transform import Affine
from rasterio.warp import transform_bounds

CRS = "EPSG:32643"                          # UTM zone 43N: metres, covers 72–78°E
LAHORE_BOX = [74.10, 31.25, 74.65, 31.75]   # greater Lahore, including all 11 EPA stations
PUNJAB_BOX = [72.5, 30.3, 75.6, 32.6]       # Lahore, Faisalabad, Gujranwala, Sialkot, Sheikhupura, Kasur, Amritsar


@dataclass(frozen=True)
class Grid:
    x0: float      # west edge, UTM metres
    y1: float      # north edge
    scale: int     # cell size, metres
    w: int
    h: int

    @classmethod
    def covering(cls, box: list[float], scale: int) -> "Grid":
        """Grid over a lon/lat box, snapped outward to whole kilometres so 100 m and 1 km grids nest."""
        x0, y0, x1, y1 = transform_bounds("EPSG:4326", CRS, *box, densify_pts=21)
        x0, y0 = math.floor(x0 / 1000) * 1000, math.floor(y0 / 1000) * 1000
        x1, y1 = math.ceil(x1 / 1000) * 1000, math.ceil(y1 / 1000) * 1000
        return cls(x0, y1, scale, int((x1 - x0) / scale), int((y1 - y0) / scale))

    @property
    def x1(self) -> float:
        return self.x0 + self.w * self.scale

    @property
    def y0(self) -> float:
        return self.y1 - self.h * self.scale

    def at_scale(self, scale: int) -> "Grid":
        """The same area on a different cell size (the extent must divide evenly)."""
        return replace(self, scale=scale, w=round(self.w * self.scale / scale), h=round(self.h * self.scale / scale))

    def tiles(self, size: int):
        """(row, col, sub-grid) pieces of at most size x size cells."""
        for r in range(0, self.h, size):
            for c in range(0, self.w, size):
                yield r, c, replace(self, x0=self.x0 + c * self.scale, y1=self.y1 - r * self.scale,
                                    w=min(size, self.w - c), h=min(size, self.h - r))

    def offset_in(self, outer: "Grid") -> tuple[int, int]:
        """(row, col) of this grid's top-left cell inside a larger grid with the same cell size."""
        return round((outer.y1 - self.y1) / self.scale), round((self.x0 - outer.x0) / self.scale)

    def cell_of(self, x: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """(row, col) of the cells holding UTM points; may fall outside the grid."""
        return (np.floor((self.y1 - y) / self.scale).astype(np.int64),
                np.floor((x - self.x0) / self.scale).astype(np.int64))

    def affine(self) -> Affine:
        return Affine(self.scale, 0, self.x0, 0, -self.scale, self.y1)


def block_mean(arr: np.ndarray, k: int) -> np.ndarray:
    """Average k x k blocks of the last two axes (100 m to 1 km is k = 10)."""
    *lead, h, w = arr.shape
    return arr.reshape(*lead, h // k, k, w // k, k).mean(axis=(-3, -1))

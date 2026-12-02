"""Meridian tile matrices (GEO-0006 / M4, Workstream D).

Two matrix families:

- ``webmerc`` — standard Web Mercator XYZ (EPSG:3857), latitude limited
  to ±85.05112878°. Features outside are NOT clamped; they route to the
  polar matrices.
- ``arctic`` / ``antarctic`` — custom polar stereographic matrices on
  EPSG:3413 (WGS84 Arctic Polar Stereographic) / EPSG:3031 (WGS84
  Antarctic Polar Stereographic). OGC publishes polar TileMatrixSets but
  none cover both poles with a single simple addressing scheme; these
  custom matrices use standard XYZ addressing over the projected bounds
  so existing tile tooling (PMTiles, XYZ URLs) works unchanged.

All matrices share: 256px tiles, MVT extent 4096, origin top-left in
projected units, resolutions[z] = span / (256 * 2**z).
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import pyproj

WEBMERC_MAX_LAT = 85.05112878
WEBMERC_BOUND = 20037508.342789244  # half-circumference in meters

# polar stereographic projected bounds (meters). EPSG:3413/3031 map the
# pole to origin; the valid disk extends ~20,000km. We bound at ±20.5e6 m
# which comfortably contains all land + sea-ice extent.
POLAR_BOUND = 20_500_000.0


@dataclass(frozen=True)
class TileMatrix:
    matrix_id: str
    crs: str                    # EPSG code for the projected space
    proj_crs: pyproj.CRS
    lonlat_crs: pyproj.CRS
    bounds: tuple[float, float, float, float]  # minx,miny,maxx,maxy proj units
    min_zoom: int
    max_zoom: int
    tile_px: int = 256
    extent: int = 4096
    polar: bool = False
    description: str = ""

    @property
    def span(self) -> float:
        return self.bounds[2] - self.bounds[0]

    def resolution(self, z: int) -> float:
        """Projected meters per tile *pixel* at zoom z."""
        return self.span / (self.tile_px * (2 ** z))

    def origin(self):
        """Top-left corner of tile (0,0,0) in projected units."""
        return (self.bounds[0], self.bounds[3])

    def tile_bounds(self, z: int, x: int, y: int):
        """(minx, miny, maxx, maxy) of tile in projected units."""
        res = self.resolution(z)
        n = self.tile_px * (2 ** z)
        minx = self.bounds[0] + x * res * self.tile_px
        maxy = self.bounds[3] - y * res * self.tile_px
        return (minx, maxy - res * self.tile_px, minx + res * self.tile_px,
                maxy)

    def lonlat_to_proj(self, lon: float, lat: float):
        t = pyproj.Transformer.from_crs(self.lonlat_crs, self.proj_crs,
                                        always_xy=True)
        return t.transform(lon, lat)

    def contains_latlon(self, lon: float, lat: float) -> bool:
        if self.matrix_id == "webmerc":
            return -WEBMERC_MAX_LAT <= lat <= WEBMERC_MAX_LAT
        if self.matrix_id == "arctic":
            return lat >= 60.0
        if self.matrix_id == "antarctic":
            return lat <= -60.0
        return True

    def tile_range_for_bbox(self, z: int, bbox) -> tuple[int, int, int, int]:
        """Tile x/y range covering a projected bbox; clamps to matrix."""
        minx, miny, maxx, maxy = bbox
        n = 2 ** z
        res = self.resolution(z)
        x0 = max(0, min(n - 1, int((minx - self.bounds[0])
                                  / (res * self.tile_px))))
        x1 = max(0, min(n - 1, int((maxx - self.bounds[0])
                                  / (res * self.tile_px))))
        # y measured from top (maxy)
        y0 = max(0, min(n - 1, int((self.bounds[3] - maxy)
                                  / (res * self.tile_px))))
        y1 = max(0, min(n - 1, int((self.bounds[3] - miny)
                                  / (res * self.tile_px))))
        return x0, y0, x1, y1


WEBMERC = TileMatrix(
    matrix_id="webmerc",
    crs="EPSG:3857",
    proj_crs=pyproj.CRS("EPSG:3857"),
    lonlat_crs=pyproj.CRS("OGC:CRS84"),
    bounds=(-WEBMERC_BOUND, -WEBMERC_BOUND, WEBMERC_BOUND, WEBMERC_BOUND),
    min_zoom=0, max_zoom=14,
    description="Web Mercator XYZ, |lat| <= 85.05112878")

ARCTIC = TileMatrix(
    matrix_id="arctic",
    crs="EPSG:3413",
    proj_crs=pyproj.CRS("EPSG:3413"),
    lonlat_crs=pyproj.CRS("OGC:CRS84"),
    bounds=(-POLAR_BOUND, -POLAR_BOUND, POLAR_BOUND, POLAR_BOUND),
    min_zoom=0, max_zoom=12, polar=True,
    description="WGS84 Arctic Polar Stereographic (EPSG:3413), custom XYZ")

ANTARCTIC = TileMatrix(
    matrix_id="antarctic",
    crs="EPSG:3031",
    proj_crs=pyproj.CRS("EPSG:3031"),
    lonlat_crs=pyproj.CRS("OGC:CRS84"),
    bounds=(-POLAR_BOUND, -POLAR_BOUND, POLAR_BOUND, POLAR_BOUND),
    min_zoom=0, max_zoom=12, polar=True,
    description="WGS84 Antarctic Polar Stereographic (EPSG:3031), custom XYZ")

MATRICES = {"webmerc": WEBMERC, "arctic": ARCTIC, "antarctic": ANTARCTIC}


def matrix_for_feature(lat: float) -> TileMatrix:
    """Route a feature to its matrix by latitude — never clamps."""
    if lat > WEBMERC_MAX_LAT:
        return ARCTIC
    if lat < -WEBMERC_MAX_LAT:
        return ANTARCTIC
    return WEBMERC

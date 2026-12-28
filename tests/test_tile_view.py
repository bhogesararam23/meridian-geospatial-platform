"""Opening view derived from an archive index (no database)."""
import io
import unittest

from pmtiles.reader import MemorySource
from pmtiles.tile import Compression, TileType, zxy_to_tileid
from pmtiles.writer import Writer

from meridian.tile.view import data_view, tile_sizes


def tile_of(lon, lat, z):
    import math
    n = 2 ** z
    y = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2
    return int((lon + 180) / 360 * n), int(y * n)


def opening_view(tiles):
    return data_view(tiles)[0]


class DataExtentTest(unittest.TestCase):
    def test_one_stray_tile_does_not_stretch_the_extent(self):
        body = [(8, x, y, 5000) for x in range(200, 206)
                for y in range(110, 118)]
        got = data_view([*body, (8, *tile_of(-104.97, 19.41, 8), 120)])[1]
        self.assertEqual(got, data_view(body)[1])
        west, south, east, north = got
        self.assertAlmostEqual(west, 200 / 256 * 360 - 180, places=4)
        self.assertAlmostEqual(east, 206 / 256 * 360 - 180, places=4)
        self.assertEqual(tile_of(west + .01, north - .01, 8), (200, 110))
        self.assertEqual(tile_of(east - .01, south + .01, 8), (205, 117))

    def test_extent_across_the_antimeridian_has_west_above_east(self):
        west, _, east, _ = data_view(
            [(5, 31, 18, 800), (5, 30, 18, 700), (5, 0, 18, 750)])[1]
        self.assertEqual((west, east), (157.5, -168.75))

    def test_edges_of_the_world(self):
        self.assertEqual(data_view([(0, 0, 0, 5)])[1],
                         [-180.0, -85.05113, 180.0, 85.05113])
        self.assertEqual(data_view([(3, 7, 2, 5)])[1][::2], [135.0, 180.0])


class OpeningViewTest(unittest.TestCase):
    def test_no_tiles_has_no_view(self):
        self.assertIsNone(data_view([]))

    def test_one_stray_tile_does_not_move_the_view(self):
        body = [(8, x, y, 5000) for x in range(200, 206)
                for y in range(110, 118)]
        clean = opening_view(body)
        # a VN-coded record that lies in Mexico
        self.assertEqual(
            opening_view([*body, (8, *tile_of(-104.97, 19.41, 8), 120)]),
            clean)
        self.assertAlmostEqual(clean[0], 203 / 256 * 360 - 180, places=3)

    def test_coarser_zooms_are_ignored(self):
        fine = [(6, 40, 20, 900)]
        self.assertEqual(opening_view([(0, 0, 0, 90000), *fine])[:2],
                         opening_view(fine)[:2])

    def test_data_across_the_antimeridian_stays_together(self):
        lon, _lat, zoom = opening_view(
            [(5, 31, 18, 800), (5, 30, 18, 700), (5, 0, 18, 750)])
        self.assertGreater(abs(lon), 165)
        self.assertGreaterEqual(zoom, 4)

    def test_zoom_stays_inside_the_archive(self):
        self.assertEqual(opening_view([(2, 1, 1, 10), (3, 2, 2, 10)])[2], 3)
        world = [(z, x, y, 10) for z in range(4)
                 for x in range(2 ** z) for y in range(2 ** z)]
        self.assertEqual(opening_view(world), [0.0, 0.0, 1])

    def test_sizes_match_every_stored_tile(self):
        want = {(z, x, y): 10 + x + y for z in range(5)
                for x in range(2 ** z) for y in range(2 ** z)}
        buf = io.BytesIO()
        w = Writer(buf)
        for (z, x, y) in sorted(want, key=lambda t: zxy_to_tileid(*t)):
            w.write_tile(zxy_to_tileid(z, x, y),
                         bytes([z, x, y]) + b"x" * (want[z, x, y] - 3))
        w.finalize({"version": 3, "tile_compression": Compression.NONE,
                    "tile_type": TileType.MVT, "min_zoom": 0, "max_zoom": 4,
                    "min_lon_e7": 0, "min_lat_e7": 0, "max_lon_e7": 0,
                    "max_lat_e7": 0, "center_zoom": 0, "center_lon_e7": 0,
                    "center_lat_e7": 0}, {})
        got = {(z, x, y): n
               for z, x, y, n in tile_sizes(MemorySource(buf.getvalue()))}
        self.assertEqual(got, want)


class RecordedBoundsTest(unittest.TestCase):
    def test_recorded_extent_is_used_and_bad_values_are_not(self):
        from meridian.tile.matrix import MATRICES
        from meridian.tile.server import _recorded_bounds
        m = MATRICES["webmerc"]
        good = {"west": 3, "south": 50, "east": 8, "north": 54, "zoom": 8}
        self.assertEqual(_recorded_bounds(m, {"bounds": good}),
                         [3.0, 50.0, 8.0, 54.0])
        for bad in (None, {}, {"bounds": None}, {"bounds": [1, 2, 3, 4]},
                    {"bounds": {**good, "west": 9}},
                    {"bounds": {**good, "north": None}},
                    {"bounds": {**good, "east": float("nan")}}):
            self.assertIsNone(_recorded_bounds(m, bad))
        self.assertIsNone(_recorded_bounds(MATRICES["arctic"],
                                           {"bounds": good}))


if __name__ == "__main__":
    unittest.main()

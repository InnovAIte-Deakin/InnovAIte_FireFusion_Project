"""Synthetic transport tests; these do not verify live source provenance."""
from datetime import datetime, timedelta, timezone
import unittest
from unittest.mock import patch

import numpy as np
from shared import convlstm_transport as transport


class TransportTests(unittest.TestCase):
    def setUp(self):
        self.end = datetime(2026, 12, 20, 12, tzinfo=timezone.utc)
        self.start = self.end - timedelta(hours=348)

    def test_window_and_stale(self):
        now = self.end + timedelta(hours=13)
        self.assertEqual(transport.expected_window(now), (self.start, self.end))
        transport.validate_window(self.end, now)
        for stale in (self.end - timedelta(hours=12), self.end + timedelta(hours=12), self.end.replace(tzinfo=None)):
            with self.assertRaises(ValueError):
                transport.validate_window(stale, now)

    def test_binary_roundtrip(self):
        x = np.zeros(transport.SHAPE, dtype=np.float32)
        x[-1, -1, -1, -1] = 1
        encoded = transport.encode(x)
        self.assertEqual(len(encoded), 27264000)
        np.testing.assert_array_equal(transport.decode(encoded), x)
        with self.assertRaises(ValueError):
            transport.decode(encoded[:-1])

    def test_invalid_array(self):
        with self.assertRaises(ValueError):
            transport.encode(np.zeros((1, 2)))
        x = np.zeros(transport.SHAPE, dtype=np.float32)
        x[0, 0, 0, 7] = 0.5
        with self.assertRaises(ValueError):
            transport.encode(x)

    def test_grid_assembly_and_rejections(self):
        # Keep 30 timestamps but use a tiny grid to exercise the same logic.
        with patch.object(transport, "SHAPE", (30, 2, 2, 8)):
            lats, lons = [-38, -37], [144, 145]
            rows = [
                (self.start + timedelta(hours=12*t), r, c, lats[r], lons[c],
                 20, 10, 0, 2, 3, 4, 21, int(t == 29 and r == c == 1))
                for t in range(30) for r in range(2) for c in range(2)
            ]
            grid = transport.assemble(rows, self.start, self.end, lats, lons)
            self.assertEqual(grid[..., 7].sum(), 1)
            self.assertEqual(grid[29, 1, 1, 7], 1)
            for bad in (rows[:-1], rows + [rows[0]], [(*rows[0][:-1], None)] + rows[1:],
                        [(rows[0][0], 0, 0, 0, 0, *rows[0][5:])] + rows[1:]):
                with self.assertRaises(ValueError):
                    transport.assemble(bad, self.start, self.end, lats, lons)

    def test_verified_coverage_maps_detections_and_zeros(self):
        with patch.object(transport, "SHAPE", (30, 2, 2, 8)):
            lats, lons = [-38., -37.], [144., 145.]
            times = [self.start + timedelta(hours=12*t) for t in range(30)]
            weather = [(stamp, lat, lon, 20, 10, 0, 2, 3, 4, 21)
                       for stamp in times for lat in lats for lon in lons]
            detections = [(times[-1], -36.5, 145.5), (times[0], -39, 144.5)]
            result = transport.assemble_verified_source(times, detections, weather, self.start, self.end, lats, lons)
            self.assertEqual(result[...,7].sum(), 1)
            self.assertEqual(result[-1,1,1,7], 1)
            for bad in (times[:-1], times + [times[0]]):
                with self.assertRaises(ValueError):
                    transport.assemble_verified_source(bad, detections, weather, self.start, self.end, lats, lons)
            with self.assertRaises(ValueError):
                transport.assemble_verified_source(times, detections, weather[:-1], self.start, self.end, lats, lons)
            with self.assertRaises(ValueError):
                transport.assemble_verified_source(times, detections, [(*weather[0][:-1], None)] + weather[1:], self.start, self.end, lats, lons)

    def test_explicit_spatial_mask_keeps_required_cells_strict(self):
        with patch.object(transport, "SHAPE", (30, 2, 2, 8)), patch.object(transport, "BYTES", 30*2*2*8*4):
            lats, lons = [-38., -37.], [144., 145.]
            times = [self.start + timedelta(hours=12*t) for t in range(30)]
            mask = np.array([[True, False], [False, True]])
            weather = [(stamp, lats[r], lons[c], 20, 10, 0, 2, 3, 4, 21)
                       for stamp in times for r, c in [(0, 0), (1, 1)]]
            detections = [(times[0], -37.5, 145.5)]
            grid = transport.assemble_verified_source(times, detections, weather, self.start, self.end, lats, lons, mask)
            self.assertTrue(np.isnan(grid[..., :7][:, ~mask]).all())
            self.assertEqual(grid[0, 0, 1, 7], 1)
            np.testing.assert_array_equal(transport.decode(transport.encode(grid, mask), mask), grid)
            with self.assertRaises(ValueError):
                transport.encode(grid)
            with self.assertRaises(ValueError):
                transport.decode(transport.encode(grid, mask))
            for invalid in (weather[:-1], [(*weather[0][:-1], None)] + weather[1:], weather + [weather[0]]):
                with self.assertRaises(ValueError):
                    transport.assemble_verified_source(times, detections, invalid, self.start, self.end, lats, lons, mask)
            with self.assertRaises(ValueError):
                transport.assemble_verified_source(times[:-1], detections, weather, self.start, self.end, lats, lons, mask)

    def test_postgres_real_coordinate_precision(self):
        # The local legacy schema stores coordinates as float32. The query
        # casts them to float64 before transmission to avoid decimal text
        # rounding in PostgreSQL's REAL output.
        with patch.object(transport, "SHAPE", (30, 2, 2, 8)):
            lats = [-39.12783907, -39.09298750]
            lons = [149.83898939, 149.88390516]
            times = [self.start + timedelta(hours=12*t) for t in range(30)]
            weather = [(stamp, float(np.float32(lat)), float(np.float32(lon)),
                        20, 10, 0, 2, 3, 4, 21)
                       for stamp in times for lat in lats for lon in lons]
            grid = transport.assemble_verified_source(times, [], weather, self.start, self.end, lats, lons)
            self.assertEqual(grid.shape, (30, 2, 2, 8))
            off_grid = [(weather[0][0], weather[0][1], weather[0][2]+.001, *weather[0][3:])] + weather[1:]
            with self.assertRaises(ValueError):
                transport.assemble_verified_source(times, [], off_grid, self.start, self.end, lats, lons)


if __name__ == "__main__":
    unittest.main()

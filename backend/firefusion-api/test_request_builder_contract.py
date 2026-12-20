"""Pure request validation regressions; run without a database or broker."""
import datetime
import importlib.util
from pathlib import Path
import unittest

path = Path(__file__).parent / "app/internal/services/ai_request_builder.py"
spec = importlib.util.spec_from_file_location("request_builder", path)
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)

class RequestTests(unittest.TestCase):
    def records(self):
        start = datetime.datetime(2026, 12, 1)
        return [
            dict(location_id=1, datetime_record=start+datetime.timedelta(hours=12*i),
                 grid_latitude=-37.5, grid_longitude=144.5, grid_row=0, grid_col=0,
                 is_burning=int(i==29), **{f'f{j}': float(j) for j in range(7)})
            for i in range(30)
        ]

    def build(self, records):
        names = [f'f{j}' for j in range(7)]
        return builder.AIRequestBuilder().build(records, names, {n:n for n in names})

    def test_valid(self):
        feature = self.build(self.records())["features"][0]["properties"]
        self.assertEqual(len(feature["observations"]), 30)
        self.assertEqual(feature["observations"][0][-1], 0)
        self.assertEqual(feature["observations"][-1][-1], 1)
        self.assertTrue(feature["timestamps"][0].endswith("+00:00"))

    def test_reject_invalid_values(self):
        for field, value in [("is_burning", None), ("is_burning", .5),
                             ("f0", float("nan")), ("f0", None)]:
            with self.subTest(field=field, value=value):
                records = self.records()
                records[-1][field] = value
                with self.assertRaises(ValueError):
                    self.build(records)

    def test_reject_time_gap_and_duplicate(self):
        for offset in [-12, 12]:
            with self.subTest(offset=offset):
                records = self.records()
                records[-1]["datetime_record"] += datetime.timedelta(hours=offset)
                with self.assertRaises(ValueError):
                    self.build(records)

if __name__ == "__main__":
    unittest.main()

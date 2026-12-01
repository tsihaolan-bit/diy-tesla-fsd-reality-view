from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from cfsd.enhance.observed_view import evaluate


class ObservedDepthTests(unittest.TestCase):
    def test_ray_order_and_missing_reference(self):
        depth = np.array([[0.0, 1.0, 2.0, 3.0, 1.0]])
        reference = np.array([[5.0, 0.0, 1.0, 3.0, 2.0]])
        with TemporaryDirectory() as tmp:
            result = evaluate(depth, None, reference, None, Path(tmp))
        counts = result["counts"]
        self.assertEqual(
            [
                counts[k]
                for k in (
                    "valid_reference",
                    "support",
                    "intersection",
                    "agreement",
                    "occluded",
                    "foreground_conflict",
                )
            ],
            [4, 4, 3, 1, 1, 1],
        )
        self.assertAlmostEqual(result["groups"]["intersection"]["median_m"], 1.0)
        self.assertAlmostEqual(result["intersection_over_valid_ref"], 0.75)

    def test_empty_sparse_intersection(self):
        with TemporaryDirectory() as tmp:
            result = evaluate(
                np.array([[1.0, 0.0]]), None, np.array([[0.0, 2.0]]), None, Path(tmp)
            )
        self.assertIsNone(result["groups"]["intersection"]["p95_m"])
        self.assertEqual(result["counts"]["occluded"], 0)

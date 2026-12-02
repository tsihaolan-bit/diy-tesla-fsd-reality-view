import unittest
import numpy as np
from cfsd.geometry.cloud import reduce_voxels


class VoxelKeysTest(unittest.TestCase):
    def test_key_order_and_overflow_fallback(self):
        rng = np.random.default_rng(12)
        for scale in [1, 2**34]:
            xyz = np.repeat(rng.normal(size=(100, 3)), 2, axis=0) * scale
            color = rng.integers(0, 256, (len(xyz), 3), dtype=np.uint8)
            weights = rng.uniform(0.25, 1, len(xyz))
            baseline = reduce_voxels(xyz, color, weights, 0.25)
            packed = reduce_voxels(xyz, color, weights, 0.25, packed=True)
            for left, right in zip(baseline, packed):
                np.testing.assert_array_equal(left, right)

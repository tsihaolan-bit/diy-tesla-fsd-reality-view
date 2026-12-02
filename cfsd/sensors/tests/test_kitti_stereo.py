import unittest

import numpy as np

from cfsd.sensors.kitti_stereo import _visibility


class KittiVisibilityTest(unittest.TestCase):
    def test_separates_measured_visibility_and_unknown(self):
        k = np.array([[10., 0., 2.], [0., 10., 1.], [0., 0., 1.]])
        left = np.eye(4)
        right = np.eye(4)
        right[0, 3] = -.8
        xyz = np.array([
            [0., 0., 2.],       # projects out of the right image
            [0., 0., 10.],      # behind the first return in the left image
            [2., 0., 4.],       # inside only the right image
            [.8, .45, 4.],      # visible from both cameras
            [.1, -.5, 5.],      # collision within the ambiguity threshold
            [-.2, -.5, 4.9],
        ])
        left_depth, right_depth, classes = _visibility(
            xyz, (k, (6, 3), left, None, None), (k, (6, 3), right, None, None))
        self.assertEqual(left_depth[1, 2], 2)
        self.assertEqual(right_depth[1, 1], 10)
        self.assertEqual(classes[1, 1], 3)
        self.assertEqual(classes[1, 5], 2)
        self.assertEqual(classes[2, 2], 1)
        self.assertEqual(right_depth[0, 1], 5)
        self.assertEqual(classes[0, 1], 0)
        self.assertEqual(classes[2, 5], 0)
        self.assertEqual(right_depth[2, 5], 0)


if __name__ == "__main__":
    unittest.main()

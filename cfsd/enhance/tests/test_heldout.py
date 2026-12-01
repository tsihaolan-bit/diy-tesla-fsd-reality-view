import unittest

import numpy as np

from cfsd.enhance.heldout import aligned, boundary, interior, scores


class HeldoutTest(unittest.TestCase):
    def test_unknown_empty_range_and_empty_intersection(self):
        state = np.array([[0, 2, 2, 1]])
        pred = np.array([[2., 20., 3., 0.]])
        truth = np.array([[0., 0., 0., 1.]])
        keep = pred > 0
        m = scores(keep, state, pred, truth, boundary(state, truth), 16)
        self.assertEqual([m[k] for k in ("truth_unknown","known_empty","false_surface","beyond_empty_range",
                                         "abstained","missing_surface","intersection")], [1,2,1,1,1,1,0])
        self.assertIsNone(m["median_m"])
        self.assertIsNone(m["boundary"]["p95_m"])

    def test_support_only_policy_and_fixed_pixel_errors(self):
        support = np.ones((3,3), bool)
        strict = interior(support)
        self.assertEqual(np.argwhere(strict).tolist(), [[1,1]])
        truth = np.ones((3,3))
        pred = np.full_like(truth, 3)
        pred[1,1] = 1
        edges = boundary(truth, truth)
        self.assertFalse(edges.any())
        self.assertEqual(scores(support,truth,pred,truth,edges,16)["median_m"], 2)
        self.assertEqual(scores(strict,truth,pred,truth,edges,16)["median_m"], 0)

    def test_unaligned_time_pose_and_missing_are_qualitative(self):
        row = dict(view="side", cutoff_ns="9", clock="sim")
        ref = dict(exposure_ns="9", K=np.eye(3), T_source_world_camera=np.eye(4))
        d = dict(K=[[1,0,.5],[0,1,.5],[0,0,1]],T_world_camera=np.eye(4),size=[4,3])
        src = dict(T_source_world_local=np.eye(4), views=dict(side=d))
        geom = dict(K=np.eye(3), T_cw=np.eye(4))
        def check(r):
            return aligned(row, r, {"clock":"sim"}, src, geom, (3,4))
        self.assertIsNone(check(ref))
        self.assertEqual(check(None), "no_reference")
        self.assertEqual(check(dict(ref, exposure_ns="8")), "exposure_or_clock_mismatch")
        self.assertEqual(check(dict(ref, K=d["K"])), "projection_mismatch")

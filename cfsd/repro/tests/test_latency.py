import unittest

from cfsd.repro.latency_metrics import align_arrivals


class LatencyTests(unittest.TestCase):
    def sample(self):
        arrival = {"sequence": 0, "sent_ns": "1000000000", "planned_receive_ns": "3000000000",
                   "arrival_ns": "3001000000", "observation_cutoff_ns": "50", "source_frame_ids": ["front-0"]}
        snapshot = {"snapshot": {"snapshot_id": "current"}, "cutoff_ns": "50",
                    "packet_arrival_ns": "3001000000", "host_ns": "3500000000"}
        proof = {"type": "view_drawn", "geometry_id": "current", "rendered_snapshot_id": "current",
                 "host_observed_ns": "4000000000", "changed_pixels": 45, "frame_id": "front-0",
                 "captured_at_ns": "50"}
        return arrival, snapshot, proof

    def test_matches_actual_pixels_to_the_same_immutable_batch(self):
        arrival, snapshot, proof = self.sample()
        result = align_arrivals([arrival], [proof, proof], [snapshot], 2000)
        self.assertEqual(result["send_to_receive_all_batches"]["median_ms"], 2001)
        self.assertEqual(result["receive_to_draw_visible"]["samples"], 1)
        self.assertEqual(result["receive_to_draw_visible"]["median_ms"], 999)
        self.assertEqual(result["send_to_draw_visible"]["p95_ms"], 3000)

    def test_rejects_early_transport_and_old_pixels(self):
        arrival, snapshot, proof = self.sample()
        with self.assertRaisesRegex(ValueError, "specified delay"):
            align_arrivals([{**arrival, "arrival_ns": "2999000000"}], [proof], [snapshot], 2000)
        with self.assertRaisesRegex(ValueError, "visible final"):
            align_arrivals([arrival], [{**proof, "rendered_snapshot_id": "old"}], [snapshot], 2000)

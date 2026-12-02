"""Replay ORV's recorded KITTI group-availability clock with a fixed added link latency."""

from contextlib import contextmanager
from pathlib import Path
import subprocess
import tempfile

import av
import cv2
import numpy as np


class DelayComparison:
    def __init__(self, ticks, rows, baseline, delay_s):
        self.ticks = ticks
        # OXTS is local. The camera group and LiDAR acquire the simulated latency.
        self.sensor_ns = np.asarray([
            max(int(row["velodyne_timestamp_ns"]), *(int(cam["timestamp_ns"]) for cam in row["cameras"].values()))
            for row in rows
        ], dtype=np.int64)
        self.arrivals = np.maximum(self.sensor_ns + round(delay_s * 1e9),
                                   [int(row["oxts_timestamp_ns"]) for row in rows])
        if not np.all(np.diff(self.arrivals) > 0):
            raise ValueError("Sensor bundles must arrive in acquisition order")
        indices = np.searchsorted(self.arrivals, ticks, side="right") - 1
        self.first = int(np.count_nonzero(indices < 0))
        self.count = len(ticks) - self.first
        if not self.count or not np.array_equal(indices[self.first:], np.arange(self.count)):
            raise ValueError("This native-cadence comparison expects one new bundle per display tick after startup")
        self.baseline = av.open(str(baseline))
        self.frames = iter(self.baseline.decode(video=0))
        self.delay_s = delay_s

    def display_time(self, source_index):
        return int(self.ticks[self.first + source_index])

    def panel(self, display_index, right=None):
        display_ns = int(self.ticks[display_index])
        seconds = (display_ns - int(self.ticks[0])) * 1e-9
        frame = next(self.frames)
        if abs(float(frame.pts * frame.time_base) - seconds) > .000002:
            raise ValueError(f"Baseline frame {display_index} belongs to a different display time")
        left = frame.to_ndarray(format="bgr24")
        if left.shape != (540, 960, 3):
            raise ValueError("Expected the native 960x540 reference clip")
        age_ms = (display_ns - self.sensor_ns[display_index]) * 1e-6
        left_label = f"Original arrival   |   latest sensor age {age_ms:.0f} ms"
        if right is None:
            right = np.zeros_like(left)
            cv2.putText(right, "Waiting for first sensor group", (235, 280),
                        cv2.FONT_HERSHEY_SIMPLEX, .92, (185, 185, 185), 2, cv2.LINE_AA)
            right_label = f"+{self.delay_s:g} s link delay   |   no observations"
        else:
            age_ms = (display_ns - self.sensor_ns[display_index - self.first]) * 1e-6
            right_label = f"+{self.delay_s:g} s link delay   |   latest sensor age {age_ms:.0f} ms"
        joined = np.concatenate((left, right), axis=1)
        labels = np.full((48, 1920, 3), 26, dtype=np.uint8)
        for x, label in [(16, left_label), (976, right_label)]:
            cv2.putText(labels, f"t={seconds:.2f} s   |   {label}", (x, 31),
                        cv2.FONT_HERSHEY_SIMPLEX, .72, (239, 239, 239), 1, cv2.LINE_AA)
        return np.concatenate((labels, joined), axis=0)

    @contextmanager
    def render_entry(self, upstream):
        """Apply two display-clock hooks to a temporary copy; keep geometry on its observation clock."""
        original = upstream / "scripts/run_live.py"
        with tempfile.TemporaryDirectory() as tmp:
            entry = Path(tmp) / "run_live.py"
            subprocess.run(["patch", "-s", "-o", str(entry), str(original),
                            str(Path(__file__).with_name("kitti_display_clock.patch"))], check=True)
            yield entry

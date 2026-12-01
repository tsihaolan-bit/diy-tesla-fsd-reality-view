"""Causal transform and simulation-clock handling for offline captures."""

from bisect import bisect_right
from collections import defaultdict

import numpy as np

from .common import identifier, int_ns, pose, require


def wall_and_clock(trace, pause_ns):
    """Summarize /clock ordered by independent recorder timestamps."""
    trace = list(trace)
    require(trace, "No source /clock messages in the recording")
    stalls = []
    for (wall1, sim1), (wall2, sim2) in zip(trace, trace[1:]):
        require(wall2 >= wall1, "/clock recorder timestamps are out of order")
        require(sim2 >= sim1, f"Source /clock reset: {sim1} -> {sim2} at receipt {wall2}. Record a new episode.")
        if wall2 - wall1 >= pause_ns:
            stalls.append({"previous_receipt_ns": str(wall1), "receipt_ns": str(wall2),
                           "wall_gap_ns": str(wall2-wall1), "sim_advance_ns": str(sim2-sim1)})
    return {
        "messages": len(trace), "first_ns": str(trace[0][1]), "last_ns": str(trace[-1][1]),
        "equal_consecutive_ticks": sum(a[1] == b[1] for a, b in zip(trace, trace[1:])),
        "large_receipt_gaps": stalls, "pause_candidate_gap_ns": str(pause_ns),
        "policy": "nondecreasing simulation clock; any backward reset rejects the episode",
    }


class TransformTree:
    """A single-parent right-handed tree with fixed or timestamped transforms."""

    def __init__(self):
        self.parents = {}
        self.static = {}
        self.samples = defaultdict(dict)
        self.times = {}

    def add(self, parent, child, matrix, timestamp=None):
        identifier(parent, "TF parent")
        identifier(child, "TF child")
        require(parent != child, "TF self edge")
        matrix = pose(matrix, "TF edge")
        require(self.parents.get(child, parent) == parent, f"TF frame {child} changes parent")
        self.parents[child] = parent
        if timestamp is None:
            require(child not in self.samples and (child not in self.static or
                    np.allclose(self.static[child], matrix, atol=1e-8, rtol=0)), f"Conflicting static TF for {child}")
            self.static[child] = matrix
            return
        require(child not in self.static, f"TF edge {child} is both static and dynamic")
        stamp = int_ns(timestamp, "TF timestamp")
        values = self.samples[child]
        require(stamp not in values or np.allclose(values[stamp], matrix, atol=1e-8, rtol=0),
                f"Conflicting TF at {stamp} for {child}")
        values[stamp] = matrix

    def finish(self):
        for node in self.parents:
            seen = set()
            cursor = node
            while cursor in self.parents:
                require(cursor not in seen, f"TF cycle at {cursor}")
                seen.add(cursor)
                cursor = self.parents[cursor]
        self.times = {child: sorted(rows) for child, rows in self.samples.items()}

    def _ancestors(self, child, timestamp, max_age):
        result = {child: (np.eye(4), [])}
        current, T, used = child, np.eye(4), []
        while current in self.parents:
            if current in self.static:
                edge = self.static[current]
            else:
                if timestamp is None:
                    break
                times = self.times.get(current, [])
                index = bisect_right(times, timestamp) - 1
                if index < 0 or timestamp - times[index] > max_age:
                    break
                used = [*used, times[index]]
                edge = self.samples[current][times[index]]
            T = edge @ T
            current = self.parents[current]
            result[current] = (T, used)
        return result

    def transform(self, parent, child, timestamp=None, max_age=0):
        left = self._ancestors(parent, timestamp, max_age)
        right = self._ancestors(child, timestamp, max_age)
        for name, (T_common_child, child_used) in right.items():
            if name in left:
                T_common_parent, parent_used = left[name]
                return np.linalg.inv(T_common_parent) @ T_common_child, sorted(set(parent_used + child_used))
        return None

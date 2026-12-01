"""Lookup persisted geometry or camera exposures at a historical capture time."""

from bisect import bisect_right
from .inputs import ns, check, read


class ReplayIndex:
    def __init__(self, directory):
        self.rows = read(directory / "index.json")["snapshots"]
        self.cutoffs = [ns(r["observation_cutoff_ns"]) for r in self.rows]
        check(
            self.cutoffs == sorted(set(self.cutoffs)),
            "unordered or duplicate snapshot times",
        )

    def lookup(self, at_ns):
        i = bisect_right(self.cutoffs, ns(at_ns)) - 1
        return self.rows[i] if i >= 0 else None

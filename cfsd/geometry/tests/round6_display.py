"""Correlate the fixed B/A browser witness with the B receipt and D ACK on this host."""

import argparse
import json
from pathlib import Path
from cfsd.geometry.inputs import read, write
from cfsd.geometry.session import digest


def measure(run):
    report = read(run / "browser.json")
    result = dict(
        status=report["status"],
        interactions=report["interactions"],
        probe_sha256=digest(run / "browser.json"),
    )
    if report["status"] != "passed":
        return dict(result, error=report.get("error"))
    final = report["final_paint"]
    ack = json.loads((run / "live/ack.jsonl").read_text().splitlines()[-1])
    d_end = int(ack["completed_monotonic_ns"])
    received = int(ack["received_monotonic_ns"])
    assert (
        ack["cutoff_ns"]
        == report["expected_final_cutoff_ns"]
        == final["geometry_cutoff_ns"]
    )
    assert final["changed_pixels"] > 0 and final["frame_id"] in ack["source_frame_ids"]
    anchor = report["after_anchor"]
    painted = int(anchor["host_monotonic_ns_at_browser_zero"]) + round(
        final["elapsed_ms"] * 1e6
    )
    start = int(read(run / "feed/feed.json")["replay_start_monotonic_ns"])
    result.update(
        source_sha=read(run / "feed/complete.json")["source_index_sha256"],
        host_replay_start=str(start),
        last_readable=str(received),
        D_complete=str(d_end),
        painted_host_ns=str(painted),
        anchor_rtt_ms=anchor["rtt_ns"] / 1e6,
        replay_to_paint_s=(painted - start) / 1e9,
        drain_s=(d_end - received) / 1e9,
        d_to_paint_s=(painted - d_end) / 1e9,
        cutoff_ns=ack["cutoff_ns"],
        frame=final["frame_id"],
        snapshot=final["geometry_id"],
        changed_pixels=final["changed_pixels"],
        rgba_sha256=report["rgba_sha256"],
        browser=report["chromium"],
    )
    for filename, field in [
        ("launch-monotonic-ns", "command_to_paint_s"),
        ("producer-launch-ns", "producer_to_paint_s"),
    ]:
        if (run / filename).exists():
            result[field] = (painted - int((run / filename).read_text())) / 1e9
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("runs", nargs="+", type=Path)
    a = p.parse_args()
    write(a.out, {r.name: measure(r) for r in a.runs})

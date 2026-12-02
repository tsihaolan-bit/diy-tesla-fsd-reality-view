"""Join simulated sensor transport and proven drawing by immutable observation cutoff."""

import bisect
import json
import math
import statistics
from pathlib import Path

from .e2e import delta

HISTORY_SOURCE_SECONDS = 16
RESUME_SOURCE_SECONDS = 23


def distribution(values):
    values = sorted(values)
    if not values:
        return {"samples": 0, "median_ms": None, "p95_ms": None, "max_ms": None}
    return {"samples": len(values), "median_ms": round(statistics.median(values), 3),
            "p95_ms": values[math.ceil(.95 * len(values)) - 1], "max_ms": values[-1]}


def align_arrivals(arrivals, paints, snapshots, delay):
    initial = int(arrivals[0]["sent_ns"])
    source_origin = int(arrivals[0]["observation_cutoff_ns"])
    sent_times = [int(row["sent_ns"]) for row in arrivals]
    if sent_times != sorted(sent_times):
        raise ValueError("Sender events are out of order")
    if len({row["observation_cutoff_ns"] for row in arrivals}) != len(arrivals):
        raise ValueError("Fixed-delay comparison requires unique sensor cutoffs")
    by_cutoff = {row["observation_cutoff_ns"]: row for row in arrivals}
    for arrival in arrivals:
        due = int(arrival["sent_ns"]) + delay * 1_000_000
        if int(arrival["planned_receive_ns"]) != due or int(arrival["arrival_ns"]) < due:
            raise ValueError("Transport receipt violates the specified delay")
    published = {row["snapshot"]["snapshot_id"]: row for row in snapshots}
    rendered = {}
    for proof in paints:
        identity = proof.get("geometry_id")
        if (proof["type"] != "view_drawn" or identity in rendered or identity not in published
                or proof.get("rendered_snapshot_id") != identity or proof.get("changed_pixels", 0) <= 0):
            continue
        source = published[identity]
        batch = by_cutoff[source["cutoff_ns"]]
        received, drawn = int(batch["arrival_ns"]), int(proof["host_observed_ns"])
        if received != int(source["packet_arrival_ns"]) or not received <= int(source["host_ns"]) <= drawn:
            raise ValueError("Draw receipt does not identify a causally published sensor batch")
        latest = arrivals[max(0, bisect.bisect_right(sent_times, drawn) - 1)]
        rendered[identity] = {
            "geometry_id": identity, "batch_sequence": batch["sequence"], "source_frame_ids": batch["source_frame_ids"],
            "displayed_rgb_id": proof["frame_id"], "displayed_rgb_ns": proof["captured_at_ns"],
            "geometry_cutoff_ns": source["cutoff_ns"], "sent_host_ns": batch["sent_ns"],
            "received_host_ns": batch["arrival_ns"], "drawn_host_ns": proof["host_observed_ns"],
            "drawn_since_start_ms": delta(initial, drawn),
            "geometry_source_relative_ms": delta(source_origin, source["cutoff_ns"]),
            "send_to_receive_ms": delta(batch["sent_ns"], received),
            "receive_to_draw_ms": delta(received, drawn),
            "send_to_draw_ms": delta(batch["sent_ns"], drawn),
            "source_head_minus_geometry_ms": delta(source["cutoff_ns"], latest["observation_cutoff_ns"]),
            "changed_pixels": proof["changed_pixels"], "viewer_stages": proof.get("stages"),
        }
    rows = list(rendered.values())
    final_id = snapshots[-1]["snapshot"]["snapshot_id"]
    if not rows or final_id not in rendered:
        raise ValueError("No visible final snapshot has a transport receipt")
    arrivals_ns = sorted(int(row["arrival_ns"]) for row in arrivals)
    pending = max(i + 1 - bisect.bisect_right(arrivals_ns, sent) for i, sent in enumerate(sent_times))
    return {
        "added_delay_ms": delay, "sender_origin_ns": str(initial), "source_origin_ns": str(source_origin),
        "last_send_ns": arrivals[-1]["sent_ns"], "last_receive_ns": arrivals[-1]["arrival_ns"],
        "sender_schedule_span_ms": delta(initial, arrivals[-1]["sent_ns"]),
        "transport_peak_in_flight": pending, "transport_batch_count": len(arrivals),
        "send_to_receive_all_batches": distribution([delta(row["sent_ns"], row["arrival_ns"]) for row in arrivals]),
        "receive_to_draw_visible": distribution([row["receive_to_draw_ms"] for row in rows]),
        "send_to_draw_visible": distribution([row["send_to_draw_ms"] for row in rows]),
        "first_draw_since_send_origin_ms": rows[0]["drawn_since_start_ms"],
        "last_draw_since_send_origin_ms": rendered[final_id]["drawn_since_start_ms"],
        "tail_since_last_receive_ms": delta(arrivals[-1]["arrival_ns"], rendered[final_id]["drawn_host_ns"]),
        "tail_since_last_send_ms": delta(arrivals[-1]["sent_ns"], rendered[final_id]["drawn_host_ns"]),
        "rendered": rows,
    }


def source_anchor(case):
    path = Path(case) / "packets/sends.jsonl"
    if path.is_file():
        with path.open() as stream:
            line = stream.readline()
        if line.endswith("\n"):
            return int(json.loads(line)["sent_monotonic_ns"])
    return None

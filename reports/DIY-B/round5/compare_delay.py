"""Verify the sensor queue comparison and join browser paint with B and D clocks."""

import argparse
from bisect import bisect_right
import hashlib
import json
from pathlib import Path
import statistics


def read(path):
    return json.loads(path.read_bytes())


def lines(path):
    return [json.loads(row) for row in path.read_text().splitlines()]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def distribution(values):
    values = sorted(values)
    return {"min_ms": values[0] / 1e6, "median_ms": statistics.median(values) / 1e6,
            "p95_ms": values[round((len(values) - 1) * .95)] / 1e6, "max_ms": values[-1] / 1e6}


def inspect(root, delay):
    feed = root / "feed"
    meta = read(feed / "feed.json")
    assert meta["case"] == "normal" and meta["rate"] == 1
    start = int(meta["replay_start_monotonic_ns"])
    sends = lines(feed / "sends.jsonl")
    receipts = lines(feed / "receipts.jsonl")
    d = lines(root / "d-events.jsonl")
    e = read(root / "browser.json")
    viewer = read(root / "e-final.json")
    assert e["status"] == "passed" and viewer["discarded"] == 0 and viewer["status"] == "live"
    assert len(sends) == len(receipts) == len(d) == 198
    payload = []
    for idx, (sent, receipt, applied) in enumerate(zip(sends, receipts, d)):
        assert sent["send_sequence"] == receipt["delivery_sequence"] == applied["d"]["sequence"] == idx
        assert (receipt["source_frame_ids"] == applied["source_frame_ids"] == sent["source_frame_ids"])
        assert int(receipt["received_monotonic_ns"]) >= int(sent["planned_arrival_monotonic_ns"])
        assert int(sent["planned_arrival_monotonic_ns"]) - int(sent["sent_monotonic_ns"]) == delay * 1_000_000
        assert int(receipt["scheduled_send_monotonic_ns"]) - start == int(
            receipt["capture_ready_ns"]) - int(meta["first_capture_ns"])
        payload.append([receipt["source_frame_ids"], receipt["capture_ready_ns"], receipt["chunk_sha256"]])
    by_cutoff = {r["capture_ready_ns"]: r for r in receipts}
    applied_by_cutoff = {r["capture_ready_ns"]: r for r in d}
    sent_times = [int(r["sent_monotonic_ns"]) for r in sends]
    before, after = (e[f"anchor_{moment}"] for moment in ("before", "after"))
    zero = int(before["browser_zero_host_monotonic_ns"])
    paints = []
    for event in e["events"]:
        if event["type"] not in {"view_drawn", "final_snapshot_interaction_ready"}:
            continue
        if not event.get("changed_pixels"):
            continue
        stamp = event["geometry_cutoff_ns"]
        receipt, applied = by_cutoff[stamp], applied_by_cutoff[stamp]
        paint = round(event["elapsed_ms"] * 1e6) + zero
        sent_time, receive = (int(receipt[k + "_monotonic_ns"]) for k in ("sent", "received"))
        d_ready = int(applied["d_applied_monotonic_ns"])
        latest_at_paint = sends[bisect_right(sent_times, paint) - 1]
        assert paint >= d_ready >= receive
        paints.append({
            "type": event["type"], "view": event["view"], "snapshot_id": event["geometry_id"],
            "geometry_cutoff_ns": stamp, "geometry_frame_ids": receipt["source_frame_ids"],
            "displayed_original_frame_id": event.get("frame_id"), "changed_pixels": event["changed_pixels"],
            "send_to_receive_ms": (receive - sent_time) / 1e6, "receive_to_d_ms": (d_ready - receive) / 1e6,
            "d_ready_to_paint_ms": (paint - d_ready) / 1e6, "receive_to_paint_ms": (paint - receive) / 1e6,
            "send_to_paint_ms": (paint - sent_time) / 1e6, "paint_since_replay_start_ms": (paint - start) / 1e6,
            "latest_sent_exposure_cutoff_ns": latest_at_paint["capture_ready_ns"],
            "source_clock_age_ms": (int(latest_at_paint["capture_ready_ns"]) - int(stamp)) / 1e6,
            "viewer_stages_ms": event.get("stages"),
        })
    first = next(row for row in paints if row["type"] == "view_drawn")
    final = next(row for row in paints if row["type"] == "final_snapshot_interaction_ready")
    summary = read(root / "b.json")
    assert summary["sends_sha256"] == sha(feed / "sends.jsonl")
    assert summary["receipts_sha256"] == sha(feed / "receipts.jsonl")
    return payload, {
        "sender": summary, "configured_ms": delay, "planned_order_and_assets_identical": True,
        "send_to_receive_ms": distribution([int(r["send_to_receive_ns"]) for r in receipts]),
        "sender_lateness_ms": distribution([int(s["sent_monotonic_ns"]) - int(s["scheduled_send_monotonic_ns"])
                                             for s in sends]),
        "receive_to_d_done_ms": distribution([int(a["d_applied_monotonic_ns"]) - int(r["received_monotonic_ns"])
                                               for a, r in zip(d, receipts)]),
        "first_paint": first, "final_side": final, "all_paints": paints,
        "last_geometry_points": d[-1]["d"]["static_points"], "last_sequence": viewer["sequence"],
        "snapshot_count": len(viewer["scene"]["snapshots"]),
        "peak_rss_d_kib": max(row["process_peak_rss_kib"] for row in d),
        "first_spz_sha256": sha(root / "d/web/s00000/static.spz"),
        "final_spz_sha256": sha(root / "d/web/s00197/static.spz"),
        "final_rgba_sha256": e["display_rgba_sha256"],
        "browser_anchor_rtt_before_ms": before["rtt_ns"] / 1e6,
        "browser_anchor_rtt_after_ms": after["rtt_ns"] / 1e6,
        "browser_anchor_drift_ms": abs(int(after["browser_zero_host_monotonic_ns"]) - zero) / 1e6,
        "viewer_discarded_updates": viewer["discarded"],
    }


def compare(root):
    ordinary, result_ordinary = inspect(root / "0", 0)
    delayed, result_delayed = inspect(root / "2000", 2000)
    assert ordinary == delayed
    assert result_ordinary["sender"]["source_index_sha256"] == result_delayed["sender"]["source_index_sha256"]
    for key in ("first_spz_sha256", "final_spz_sha256", "final_rgba_sha256"):
        assert result_ordinary[key] == result_delayed[key]
    return {"0": result_ordinary, "2000": result_delayed}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_text(json.dumps(compare(args.root), indent=2) + "\n", encoding="utf-8")

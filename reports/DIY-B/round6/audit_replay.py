"""Validate same-source transport replays and join automatic last-paint evidence."""

import argparse
from bisect import bisect_right
from collections import Counter
import hashlib
import json
from pathlib import Path
import statistics


def read(path):
    return json.loads(path.read_bytes())


def lines(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def ms(ns):
    return ns / 1e6


def distribution(values):
    values = sorted(values)
    return {"median_ms": ms(statistics.median(values)), "p95_ms": ms(values[round((len(values) - 1) * .95)]),
            "max_ms": ms(values[-1])}


def audit_feed(feed):
    start = read(feed / "feed.json")
    complete = read(feed / "complete.json")
    assert start["rate"] == 1 and start["case"] == "normal"
    assert complete["sends_sha256"] == sha(feed / "sends.jsonl")
    assert complete["receipts_sha256"] == sha(feed / "receipts.jsonl")
    sent = lines(feed / "sends.jsonl")
    received = lines(feed / "receipts.jsonl")
    ids = lambda events: [tuple(row["source_frame_ids"]) for row in events]
    expected, actual = Counter(ids(sent)), Counter(ids(received))
    assert len(sent) == len(received) == complete["delivery_count"] == complete["source_slots"]
    assert len(expected) == len(sent) and expected == actual and ids(sent) == ids(received)
    rows = []
    start_host, start_source = int(start["replay_start_monotonic_ns"]), int(start["first_capture_ns"])
    lag = int(start["one_way_delay_ns"])
    source_seq = []
    for idx, (source, sink) in enumerate(zip(sent, received)):
        assert source["send_sequence"] == sink["delivery_sequence"] == idx
        queued, due, ready = [int(sink[key]) for key in ("sent_monotonic_ns", "planned_arrival_monotonic_ns",
                                                         "received_monotonic_ns")]
        assert queued >= int(source["scheduled_send_monotonic_ns"]) and ready >= due == queued + lag
        assert int(source["scheduled_send_monotonic_ns"]) - start_host == int(source["capture_ready_ns"]) - start_source
        manifest = feed / sink["path"]
        assert sha(manifest) == sink["chunk_sha256"]
        chunk = read(manifest)
        assert chunk["delivery_sequence"] == idx and chunk["source_frame_ids"] == sink["source_frame_ids"]
        for path, expected_hash in chunk["assets_sha256"].items():
            assert sha(manifest.parent / path) == expected_hash
        rows.append((sink["source_frame_ids"], sink["capture_ready_ns"], sink["chunk_sha256"]))
        source_seq.append(queued)
    sink_seq = [int(row["received_monotonic_ns"]) for row in received]
    backlog = max(i - bisect_right(sink_seq, t) + 1 for i, t in enumerate(source_seq))
    return rows, {
        "source_index_sha256": complete["source_index_sha256"], "receipt_sha256": complete["receipts_sha256"],
        "sends_sha256": complete["sends_sha256"], "configured_delay_ms": ms(lag),
        "batches": len(sent), "lost": sum((expected-actual).values()), "duplicates": sum((actual-expected).values()),
        "recorded_peak_in_flight": complete["peak_in_flight"], "observable_max_backlog": backlog,
        "actual_send_to_readable": distribution([b-a for a, b in zip(source_seq, sink_seq)]),
        "sender_schedule_late": distribution([int(row["sent_monotonic_ns"])-int(row["scheduled_send_monotonic_ns"])
                                               for row in sent]),
        "playback_and_drain_ms": ms(int(complete["elapsed_monotonic_ns"])),
        "last_readable_since_start_ms": ms(sink_seq[-1]-start_host),
        "last_frame_ids": received[-1]["source_frame_ids"], "last_capture_ready_ns": received[-1]["capture_ready_ns"],
        "final_drain_confirmed": True,
    }


def audit_browser(trial):
    report = read(trial / "browser.json")
    if report["status"] != "passed":
        return {"status": report["status"], "error": report.get("error"), "events": len(report.get("events", []))}
    feed = trial / "feed"
    payload, network = audit_feed(feed)
    browser_zero = int(report["before_anchor"]["host_monotonic_ns_at_browser_zero"])
    start = int(read(feed / "feed.json")["replay_start_monotonic_ns"])
    receipt_by_cutoff = {r["capture_ready_ns"]: r for r in lines(feed / "receipts.jsonl")}
    d_by_cutoff = {row["d"]["cutoff_ns"]: row for row in lines(trial / "d.jsonl")}

    def join(event):
        cutoff = event["geometry_cutoff_ns"]
        stage = d_by_cutoff[cutoff]
        sent = receipt_by_cutoff[stage["cutoff_ns"]]
        paint = browser_zero + round(event["elapsed_ms"] * 1e6)
        released = int(sent["received_monotonic_ns"])
        d_start, d_end = (int(stage[key]) for key in ("started_ns", "completed_ns"))
        assert paint >= d_end >= d_start >= released
        return {
            "cutoff_ns": cutoff, "frame_ids": stage["frame_ids"], "displayed_original_frame_id": event.get("frame_id"),
            "replay_start_to_paint_ms": ms(paint-start),
            "send_to_paint_ms": ms(paint-int(sent["sent_monotonic_ns"])), "readable_to_paint_ms": ms(paint-released),
            "d_queue_ms": ms(d_start-released), "d_apply_and_export_ms": ms(d_end-d_start),
            "d_ready_to_paint_ms": ms(paint-d_end), "pixel_changes": event["changed_pixels"],
        }

    first, last = (join(report[key]) for key in ("first_paint", "final_paint"))
    assert report["interactions"] == 0 and last["frame_ids"] == network["last_frame_ids"]
    assert not report["errors"] and not report["request_failures"] and not report["external_requests"]
    return {"status": "passed", "first_paint": first, "last_automatic_paint": last,
            "b": network, "final_rgba_sha256": report["rgba_sha256"],
            "final_spz_sha256": sha(trial / "d/web/s00197/static.spz"),
            "e_checkpoint": report["latest"]}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("transport_trials", type=Path)
    p.add_argument("browser_trials", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    result = {}
    for clip in ("az3", "sim", "az3-prefix", "sim-prefix"):
        feeds = [args.transport_trials / f"{clip}-{delay}" for delay in (0, 2000)]
        left, right = [audit_feed(feed) for feed in feeds]
        assert left[0] == right[0] and left[1]["source_index_sha256"] == right[1]["source_index_sha256"]
        result[clip] = {"payload_and_order_identical": True, "0": left[1], "2000": right[1]}
    result["browser"] = {folder.name: audit_browser(folder)
                         for folder in sorted(args.browser_trials.glob("*-*"))
                         if (folder / "browser.json").is_file()}
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")

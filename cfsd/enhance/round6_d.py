"""Replay R5 at D6's actual publications; audit D6 from its native 1x acknowledgement log."""

import argparse
import json
from pathlib import Path
from time import perf_counter

from cfsd.geometry.session import apply

from .d_export import digest
from .frames import read_json, write_json
from .round6_maps import BUDGETS, ledger, score
from .round6_split import ready


def run(root, delivered, out, published=None):
    out.mkdir(parents=True, exist_ok=False)
    sources, _ = ledger(root)
    old = out / "r5"
    new = out / "d6"
    old.mkdir()
    new.mkdir()
    live = delivered / "live" if (delivered / "live").exists() else delivered / "d"
    (new / "session").symlink_to(
        live.resolve(), target_is_directory=True
    )
    feed = delivered / "feed"
    acks = [
        json.loads(x) for x in (live / "ack.jsonl").read_text().splitlines()
    ]
    receipts = [
        json.loads(x) for x in (feed / "receipts.jsonl").read_text().splitlines()
    ]
    if (
        len(acks) != len(sources)
        or digest(root / "observed/SHA256SUMS")
        != read_json(feed / "complete.json")["source_index_sha256"]
    ):
        raise ValueError("incomplete or unrelated D run")
    old_events, new_events, bindings = [], [], []
    seen = []
    for i, (ack, receipt) in enumerate(zip(acks, receipts, strict=True)):
        chunk = feed / receipt["path"]
        doc = read_json(chunk)
        original = chunk.parent / doc["d_geometry_packet"]
        pkt = read_json(original)
        ids = [r["frame_id"] for r in pkt["frames"]]
        if (
            digest(chunk) != receipt["chunk_sha256"]
            or digest(original) != doc["assets_sha256"][original.name]
            or i != ack["sequence"]
            or ids != receipt["source_frame_ids"]
            or ids != ack["source_frame_ids"]
        ):
            raise ValueError("packet differs from D's acknowledged prefix")
        seen.extend(ids)
        realized = max(ready(sources[f]) for f in seen)
        if int(ack["cutoff_ns"]) != realized or realized != int(
            receipt["capture_ready_ns"]
        ):
            raise ValueError("published cutoff differs from joint sensor horizon")
        pkt["keyframe"] = bool(ack["snapshot"])
        trial = chunk.parent / "r5-matched.json"
        write_json(trial, pkt)
        start = perf_counter()
        prior = apply(
            old / "session",
            trial,
            voxel=0.055,
            samples=16000,
            points=65000,
            packed=True,
        )
        old_wall = perf_counter() - start
        if int(prior["cutoff_ns"]) > realized or bool(prior["snapshot"]) != bool(
            ack["snapshot"]
        ):
            raise ValueError(
                "R5 source exceeds D6 budgeted time or publication differs"
            )
        if ack["snapshot"]:
            name = ack["snapshot"]["path"]
            if name != prior["snapshot"]["path"]:
                raise ValueError("snapshot ordinal differs")
            for local in (old, new):
                meta = read_json(local / "session/build" / name / "source.json")
                if [r["frame_id"] for r in meta["source_frames"]] != seen:
                    raise ValueError("map history differs")
                for r in meta["source_frames"]:
                    src = sources[r["frame_id"]]
                    if any(
                        r["resources"][k]["sha256"]
                        != digest(root / "observed" / src[k + "_path"])
                        for k in ("rgb", "depth")
                    ):
                        raise ValueError("snapshot uses different measurements")
            bindings.append(
                {
                    "snapshot": ack["snapshot"]["snapshot_id"],
                    "cutoff_ns": ack["cutoff_ns"],
                    "source_frame": ids[-1],
                    "source_sha256": digest(
                        root / "observed" / sources[ids[-1]]["rgb_path"]
                    ),
                    "points": ack["static_points"],
                    "spz_sha256": digest(new / "session/web" / name / "static.spz"),
                    "r5_spz_sha256": digest(old / "session/web" / name / "static.spz"),
                    "r5_native_cutoff_ns": prior["cutoff_ns"],
                    "source_count": len(seen),
                }
            )
        # R5 predates OXTS-aware metadata. Compare the *same* B prefix only after
        # all source measurements became available; keep native labels in bindings.
        lock = {
            "sequence": i,
            "ids": ids,
            "source_sha": digest(original),
            "packet_sha": digest(trial),
            "cutoff_ns": str(realized),
            "snapshot": ack["snapshot"],
        }
        for rec, time_s, events in (
            (prior, old_wall, old_events),
            (
                ack,
                (int(ack["completed_monotonic_ns"]) - int(ack["started_monotonic_ns"]))
                / 1e9,
                new_events,
            ),
        ):
            events.append(
                dict(
                    lock,
                    wall_s=time_s,
                    export_ms=rec["build_export_ms"],
                    fusion_ms=rec["fusion_ms"],
                    params=BUDGETS["b6"],
                )
            )
    if len(seen) != len(set(seen)) or set(seen) != set(sources):
        raise ValueError("wrong final ledger")
    if published:
        advertised = read_json(published)["snapshots"]
        for ours, theirs in zip(bindings, advertised, strict=True):
            if any(
                ours[k] != theirs[k]
                for k in (
                    "snapshot",
                    "cutoff_ns",
                    "source_frame",
                    "source_sha256",
                    "points",
                    "spz_sha256",
                )
            ):
                raise ValueError("D published artifact mismatch")
    write_json(old / "events.json", old_events)
    write_json(new / "events.json", new_events)
    score(root, old, new, out / "scores.json", "d6")
    write_json(
        out / "bindings.json",
        {
            "official_sha": digest(published) if published else None,
            "snapshots": bindings,
            "real_feed_to_final_geometry_s": (
                int(acks[-1]["completed_monotonic_ns"])
                - int(read_json(feed / "feed.json")["replay_start_monotonic_ns"])
            )
            / 1e9,
        },
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "delivered", "out"):
        p.add_argument(name, type=Path)
    p.add_argument("--published", type=Path)
    run(**vars(p.parse_args()))

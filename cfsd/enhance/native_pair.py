"""Submit the actual B round-four packet stream to D. Score only after capture and fusion."""

import argparse
import json
from pathlib import Path
from time import perf_counter

import numpy as np

from .d_export import digest
from .frames import read_json, write_json
from .heldout import quantiles
from .score_snapshot import score


def run(work):
    from cfsd.geometry.session import apply

    output = work / "native-results"
    output.mkdir()
    records = []
    shared_front = {}
    common_rasters = {}
    for layout in ("front", "front-side"):
        capture = work / f"native-{layout}"
        evaluation = work / f"truth-{layout}" / "reference.json"
        ledger = read_json(capture / "capture.json")
        refs = read_json(evaluation)
        assert (
            refs["reconstruction_input"] is False
            and refs["snapshot_id"] == ledger["snapshot_id"]
            and refs["clock_domain"] == ledger["clock_domain"]
        )
        assert all(f["camera_id"] == "evaluation" for f in refs["frames"])
        for f in ledger["frames"]:
            if f["camera_id"] == "front":
                identity = (
                    digest(capture / f["rgb_path"]),
                    digest(capture / f["depth_path"]),
                    f["T_source_world_camera"],
                    f["timestamp_ns"],
                )
                if layout == "front":
                    shared_front[f["frame_id"]] = identity
                else:
                    assert shared_front[f["frame_id"]] == identity
        for density in (0.12, 0.20):
            arm = f"{layout}-{density:.2f}"
            session = work / f"native-session-{arm}"
            start = perf_counter()
            events = []
            with (output / f"{arm}.jsonl").open("w") as log:
                for packet in sorted(
                    (work / f"feed-{layout}").glob("chunk-*/packet.json")
                ):
                    ev = apply(session, packet, voxel=density)
                    events.append(ev)
                    log.write(json.dumps(ev) + "\n")
            assert len(events) == 300
            wall = perf_counter() - start
            rows = []
            for ev in events:
                if not ev["snapshot"]:
                    continue
                seq = ev["sequence"]
                f = refs["frames"][seq]
                assert f["timestamp_ns"] == str(
                    int(ledger["frames"][0]["timestamp_ns"])
                    + seq * 100000000
                    + 12000000
                )
                snap = session / "build" / ev["snapshot"]["path"]
                dest = work / f"native-view-{arm}-{seq}"
                score(snap, evaluation, dest, frame_id=f["frame_id"])
                d = read_json(dest / "score.json")
                z = np.load(dest / "predicted-z.npy")
                common_rasters.setdefault((density, seq), {})[layout] = z
                rows.append(
                    dict(
                        sequence=seq,
                        exposure_ns=f["timestamp_ns"],
                        mapping_cutoff_ns=ev["cutoff_ns"],
                        reference_depth_sha256=d["hash"]["depth"],
                        support=d["counts"]["support"],
                        intersection=d["counts"]["intersection"],
                        **{
                            k: d["groups"]["intersection"][k]
                            for k in ("median_m", "p95_m")
                        },
                    )
                )
            records.append(
                dict(
                    arm=arm,
                    mapping_sha256=digest(capture / "SHA256SUMS"),
                    evaluation_sha256=digest(evaluation.parent / "SHA256SUMS"),
                    wall_s=wall,
                    peak_rss_kib=max(e["peak_rss_kib"] for e in events),
                    views=rows,
                )
            )
    from PIL import Image

    pairs = []
    for (density, seq), pred in common_rasters.items():
        f = refs["frames"][seq]
        with Image.open(evaluation.parent / f["depth_path"]) as im:
            truth = np.array(im, dtype=float) * 0.001
        common = (pred["front"] > 0) & (pred["front-side"] > 0)
        valid = common & (truth > 0)
        assert digest(work / "truth-front" / f["depth_path"]) == digest(
            evaluation.parent / f["depth_path"]
        )
        pairs.append(
            dict(
                density=density,
                sequence=seq,
                known=int((truth > 0).sum()),
                common=int(common.sum()),
                intersection=int(valid.sum()),
                **{k: quantiles(np.abs(z - truth)[valid]) for k, z in pred.items()},
            )
        )
    write_json(
        output / "index.json",
        dict(front_frames_matched=len(shared_front), arms=records, pairs=pairs),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("work", type=Path)
    run(p.parse_args().work)
